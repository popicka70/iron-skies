#!/usr/bin/env python3
"""Build Heinkel He 111 H-16 Wave 1.15 hero showcase cockpit (`he111-h16_cockpit.glb`).

Generates the Split He 111 cockpit aligned to `He 111 H-16 Flugzeug-Handbuch Teil 9A`:
- Stepped port `PilotHatchBrow` windscreen (`ArmourPane`) + `QuarterPanes` + `HoodPane`
  aligned to elevated hero eye datum `(-0.285, 2.260, 0.715)` (`[-0.285, 0.715, -2.260]`
  Godot, ~90-115 mm headroom, ~0.46 m forward windscreen distance, 0 mm mount gap).
- Continuous vertical port A-pillar switch trunk & plump tan-leather overhead crash roll.
- Cantilevered port `Führergerätetafel` (`Teil 9A` Abb. 10) carrying `Airspeed` (`80-550 km/h`),
  `Altitude` (`0.1-0.9 km`), rectangular `Fernkurs` drum, `Horizon`, `Direction`, `ElHeight`,
  `Climb` (`+-15 m/s`), `Zielflug`, `NotWende`, `Kurszeiger`, `KursLamps`, and `Fahrwerk`.
- Separate slanted starboard `Motorengerätetafel` (`ref_dl_he111_panel_13.jpg`) with twin
  Jumo 211F-2 `Rpm` (`6-30`), `Boost` (`0.6-1.8 ata`), `OilTemp` (`0-160 C`), `Coolant`
  (`0-120 C` + white `Höchst zuläss. Temper.` arc plates), `Oat`, and proud-faced compass.
- Starboard-right overhead fuel console + open glazed `Bugkanzel` well exposing `Lotfe 7C`,
  prone bombardier mattress, and offset port `Kugellafette` MG.
- Throw-over `Schwenksäule` control column with hub-mounted `Bo-Uk 1` clock + animated pedals,
  twin levers, and trim wheels; warm neutral `RLM 66 Schwarzgrau` PBR maps and 7x7 atlas.

Protected under ADR-0015 (`LICENSE-ASSETS.md`).
"""

from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

_GEN_MAPS_MODE = "--gen-maps-dir" in sys.argv
if not _GEN_MAPS_MODE:
    import bpy
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
if not _GEN_MAPS_MODE:
    from aircraft_common import (  # noqa: E402
        box, cylinder, cylinder_between, export_glb, image_material,
        join_cockpit_meshes, material, mesh_object, new_collection,
        reset_scene, tube_from_points,
    )
    from cockpit_card_audit import (  # noqa: E402
        CardRegistry, audit_cards, create_card, pilot_eye_blender,
        placard_uv_corners, set_card_uvs, unregistered_atlas_objects,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from build_bf109_cockpit import knurled_handwheel, padded_roll  # noqa: E402
    from cockpit_primitives import (  # noqa: E402
        build_recessed_bezel,
        corrugated_sidewall_sheet,
        gated_quadrant_deck,
        overhead_latch_assembly,
        sculpted_headrest,
        sculpted_overhead_console,
    )


# ---------------------------------------------------------------------------
# Authoritative Heinkel He 111 H-16 Coordinates (Blender +Y nose, +Z up)
# ---------------------------------------------------------------------------

PILOT_X = -0.285
PILOT_EYE = (-0.285, 2.260, 0.715)
OBSERVER_X = 0.290
FLOOR_Z = -0.660
PANEL_Y = 2.830
BLIND_Y = 2.812
AFT_BULKHEAD_Y = 0.760

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "he111-h16"
ART_PX = 512

# Synced 1:1 to FighterCockpit.cs Fit.He111 sweeps
HE111_SPEED_MARKS = (80, 100, 150, 200, 250, 300, 350, 400, 450, 500, 550)
HE111_SPEED_ANGLES = (-144, -130, -96, -62, -28, 6, 40, 74, 108, 134, 150)
HE111_CLIMB_MARKS = (15, 10, 5, 2.5, 0, 2.5, 5, 10, 15)
GER_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

HE111_DIALS: dict[str, tuple] = {
    "Airspeed": ("FAHRT", "km/h", HE111_SPEED_MARKS, HE111_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("STEIGT/SINKT", "m/s", HE111_CLIMB_MARKS, GER_CLIMB_ANGLES, 2),
    "Altitude": ("HÖHE", "km", (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0), tuple(range(36, 361, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("TOCHTERKOMPASS", "FÜHRER", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "TurnSlip": ("WENDEZEIGER", "L             R", (), (), 1),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "RpmLeft": ("DREHZAHL L", "U/min ×100", (6, 10, 15, 20, 25, 30), (-135, -90, -34, 23, 79, 135), 4),
    "RpmRight": ("DREHZAHL R", "U/min ×100", (6, 10, 15, 20, 25, 30), (-135, -90, -34, 23, 79, 135), 4),
    "BoostLeft": ("LADEDRUCK L", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"), tuple(range(-135, 136, 45)), 4),
    "BoostRight": ("LADEDRUCK R", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"), tuple(range(-135, 136, 45)), 4),
    "CoolantLeft": ("KÜHLSTOFF L", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "CoolantRight": ("KÜHLSTOFF R", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "OilTempLeft": ("SCHMIERST. L", "°C", (0, 40, 80, 120, 160), tuple(range(-135, 136, 67)), 4),
    "OilTempRight": ("SCHMIERST. R", "°C", (0, 40, 80, 120, 160), tuple(range(-135, 136, 67)), 4),
    "Fuel": ("KRAFTSTOFF", "Liter ×100", (0, 6, 12, 18, 24, 30), tuple(range(-135, 136, 54)), 4),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "Oat": ("AUSSENTEMP.", "°C", (-40, -20, 0, 20, 40), (-135, -68, 0, 68, 135), 4),
    "Fernkurs": ("FERNKURS", "KURSKREISEL", (), (), 1),
    "ElHeight": ("EL-HÖHENM.", "FuG 101 · m", (0, 300, 600, 900, 1200, 1500), tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "Zielflug": ("ZIELFLUG", "AFN-2 · F309", ("L", "", "0", "", "R"), (-90, -45, 0, 45, 90), 2),
    "NotWende": ("NOTWENDE", "L / R", (), (), 1),
    "Kurszeiger": ("KURSZEIGER", "KURS", ("-30", "-15", "0", "15", "30"), (-90, -45, 0, 45, 90), 2),
    "PitchTrim": ("HÖHENTRIMM", "KOPF / SCHW", ("K", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("QUERTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("SEITENTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "RadioDial": ("FuG 10 / PeilG", "kHz", (300, 400, 500, 600, 3000, 6000), tuple(range(-135, 136, 54)), 4),
    "LotfeDial": ("LOTFE 7C", "VORHALT °", (0, 10, 20, 30, 40, 50, 60), tuple(range(-135, 136, 45)), 5),
}

HE111_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(-62, 6, (64, 156, 74)), (6, 40, (210, 166, 52)), (40, 150, (202, 46, 36))],
    "RpmLeft": [(-12, 50, (64, 156, 74)), (50, 90, (210, 166, 52)), (90, 135, (202, 46, 36))],
    "RpmRight": [(-12, 50, (64, 156, 74)), (50, 90, (210, 166, 52)), (90, 135, (202, 46, 36))],
    "BoostLeft": [(-68, 12, (64, 156, 74)), (12, 50, (210, 166, 52)), (50, 135, (202, 46, 36))],
    "BoostRight": [(-68, 12, (64, 156, 74)), (12, 50, (210, 166, 52)), (50, 135, (202, 46, 36))],
    "CoolantLeft": [(0, 68, (64, 156, 74)), (68, 101, (210, 166, 52)), (101, 135, (202, 46, 36))],
    "CoolantRight": [(0, 68, (64, 156, 74)), (68, 101, (210, 166, 52)), (101, 135, (202, 46, 36))],
    "OilTempLeft": [(-68, 0, (64, 156, 74)), (0, 34, (210, 166, 52)), (34, 135, (202, 46, 36))],
    "OilTempRight": [(-68, 0, (64, 156, 74)), (0, 34, (210, 166, 52)), (34, 135, (202, 46, 36))],
    "Fuel": [(-135, -88, (202, 46, 36))],
    "Oxygen": [(-135, -80, (202, 46, 36)), (-45, 135, (56, 138, 188))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234", "Altitude": "Fl.22320", "Climb": "Fl.22382",
    "RpmLeft": "Fl.22266", "RpmRight": "Fl.22266", "BoostLeft": "Fl.22371", "BoostRight": "Fl.22371",
    "CoolantLeft": "Fl.20342", "CoolantRight": "Fl.20342", "OilTempLeft": "Fl.20345", "OilTempRight": "Fl.20345",
    "Fuel": "Fl.20723", "Oxygen": "Fl.30420", "Oat": "Fl.20312", "RadioDial": "Ln.21002", "LotfeDial": "Fl.52640",
}

HE111_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "BombSwitch": ("BOMBENABWURF · PVC 1006", "EINZEL · REIHE · NOTWURF", 6.0, "red"),
    "Lotfe": ("LOTFE 7C  /  PeilG V", "BOMBENZIELGERÄT · BUGKANZEL", 4.07, "dark"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 4.18, "dark"),
    "Power": ("2× JUMO 211 F-2 LEISTUNGSHEBEL", "GAS · DREHZAHL · KÜHLER", 3.75, "dark"),
    "Trim": ("HÖHEN- / SEITENTRIMM", "KOPF · SCHWANZ · L / R", 4.64, "dark"),
    "Flap": ("LANDEKLAPPEN / FAHRWERK", "EIN  ·  START  ·  AUS", 3.31, "dark"),
    "Electrical": ("SCHEINWERFER · KENNLICHT · STAUROHR", "BORDNETZ · RAUMBELEUCHTUNG", 4.4, "dark"),
    "Radio": ("FuG 10  /  PeilG V  /  FuG 25a", "LANGWELLE · KURZWELLE · EIGENVERST.", 4.6, "dark"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF  AUF / ZU", 3.2, "blue"),
    "Magneto": ("ZÜNDUNG JUMO 211 F-2", "0 · M1 · M2 · M1+2", 5.27, "dark"),
    "Warning": ("HEINKEL He 111 H-16 · A1+AF", "2× JUMO 211 F-2 · MAX 1.42 ata · 500 km/h", 6.77, "yellow"),
    "KursLamps": ("KURSSTEUERUNG · STAUROHRHEIZUNG", "K16  ·  D2  ·  WARNLAMPEN", 4.8, "red"),
    "FuelSelect": ("KRAFTSTOFF-UMSCHALTHAHN", "INNEN · AUSSEN · LINKER BEH.", 4.4, "dark"),
    "CoolantCap": ("HÖCHST ZULÄSS. TEMPER.", "IN km HÖHE · 6  4  2  0", 3.6, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(HE111_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(HE111_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, len(ATLAS_SLOTS)


# ---------------------------------------------------------------------------
# 2048x2048 7x7 Atlas & Calibrated Warm-Neutral RLM 66 Surface Maps
# ---------------------------------------------------------------------------


def generate_he111_atlas(path: str) -> None:
    from PIL import Image, ImageDraw
    from cockpit_card_audit import letterbox_square, load_font, strip_size, wide_strip

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (24, 24, 22))
    fonts = {sz: load_font(sz) for sz in (13, 15, 17, 19, 22, 26, 30, 36)}
    c = ART_PX / 2.0

    def dial_pt(deg_cw: float, rad: float) -> tuple[float, float]:
        r = math.radians(deg_cw - 90.0)
        return (c + rad * math.cos(r), c + rad * math.sin(r))

    def paste_tile(slot: int, tile: Image.Image) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    def _shade_dial(tile: Image.Image) -> None:
        px = tile.load()
        inv_c = 1.0 / c
        for yy in range(ART_PX):
            dy = (yy - c) * inv_c
            dy2 = dy * dy
            for xx in range(ART_PX):
                dx = (xx - c) * inv_c
                r = math.sqrt(dx * dx + dy2)
                shade = 1.0 - 0.48 * min(1.0, (r - 0.74) / 0.26) ** 2 if r > 0.74 else 1.0 + 0.04 * (1.0 - r / 0.74)
                if r > 0.80:
                    shade *= 1.0 - 0.22 * min(1.0, (r - 0.80) / 0.20) * max(0.0, (-dx * 0.35 - dy * 0.85))
                r0, g0, b0 = px[xx, yy]
                px[xx, yy] = (max(0, min(255, int(r0 * shade))), max(0, min(255, int(g0 * shade))), max(0, min(255, int(b0 * shade))))

    for name, (title, unit, marks, angles, minor) in HE111_DIALS.items():
        idx = ATLAS_SLOTS[name]
        tile = Image.new("RGB", (ART_PX, ART_PX), (25, 25, 23))
        draw = ImageDraw.Draw(tile)
        draw.ellipse((14, 14, ART_PX - 14, ART_PX - 14), fill=(26, 26, 24), outline=(56, 56, 52), width=3)
        ink, muted = (232, 224, 194), (174, 170, 152)

        for a0, a1, col in HE111_ARCS.get(name, ()):
            draw.arc((40, 40, ART_PX - 40, ART_PX - 40), a0 - 90.0, a1 - 90.0, fill=col, width=10)
        for mi in range(max(0, len(angles) - 1)):
            for sub in range(1, minor):
                sa = angles[mi] + (angles[mi + 1] - angles[mi]) * sub / minor
                draw.line((dial_pt(sa, 206), dial_pt(sa, 189)), fill=muted, width=4)
        for ang, lbl in zip(angles, marks):
            draw.line((dial_pt(ang, 208), dial_pt(ang, 176)), fill=ink, width=7)
            tx, ty = dial_pt(ang, 143)
            lstr = str(lbl)
            draw.text((tx, ty), lstr, font=fonts[22 if len(lstr) >= 4 else 26 if len(lstr) >= 3 else 30], fill=ink, anchor="mm")

        if name not in {"Horizon", "Fernkurs", "AltitudeThousands", "NotWende"}:
            draw.text((c, 128), title, font=fonts[22 if len(title) <= 10 else 17], fill=ink, anchor="mm")
            draw.text((c, 344), unit, font=fonts[19], fill=muted, anchor="mm")
        if fl := FL_CODES.get(name):
            draw.text((c, 396), fl, font=fonts[15], fill=(122, 122, 114), anchor="mm")

        if name == "Horizon":
            draw.ellipse((c - 174, c - 174, c + 174, c + 174), outline=muted, width=5)
            for bdeg in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                draw.line((dial_pt(bdeg, 174), dial_pt(bdeg, 154)), fill=ink, width=5)
            draw.line((c - 90, c, c - 26, c), fill=(214, 156, 62), width=8)
            draw.line((c + 26, c, c + 90, c), fill=(214, 156, 62), width=8)
        elif name == "TurnSlip":
            draw.rectangle((c - 7, 74, c + 7, 108), fill=ink)
            draw.line((c, c + 24, c, 94), fill=ink, width=11)
            draw.arc((98, 224, 414, 368), 34, 146, fill=(44, 44, 40), width=38)
            draw.arc((106, 232, 406, 360), 36, 144, fill=(148, 150, 140), width=24)
        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(36, 36, 34), outline=muted, width=5)
            draw.line((c, 160, c, 194), fill=ink, width=6)
        elif name == "Fernkurs":
            # Authentic rectangular/curved Fernkurskreisel heading repeater tape window (Teil 9A Abb. 10 #3)
            draw.rounded_rectangle((46, 56, ART_PX - 46, ART_PX - 56), radius=24, fill=(34, 34, 32), outline=(92, 92, 86), width=5)
            draw.rounded_rectangle((84, 150, ART_PX - 84, 316), radius=14, fill=(18, 20, 18), outline=muted, width=4)
            for dx_t, t_lbl in ((-110, "30"), (-55, "33"), (0, "0"), (55, "3"), (110, "6")):
                draw.line((c + dx_t, 162, c + dx_t, 194), fill=ink, width=4)
                draw.text((c + dx_t, 224), t_lbl, font=fonts[26], fill=ink, anchor="mm")
            draw.polygon([(c, 196), (c - 12, 162), (c + 12, 162)], fill=(214, 166, 62))
            draw.rounded_rectangle((c - 84, 340, c + 84, 384), radius=8, fill=(28, 30, 28), outline=muted, width=3)
            draw.text((c, 362), "FERNKURS", font=fonts[19], fill=ink, anchor="mm")
            draw.text((c, 424), "KURSKREISEL", font=fonts[17], fill=muted, anchor="mm")
        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(72, 72, 68), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 110, 102), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)
        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8, fill=(36, 38, 36), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[19], fill=ink, anchor="mm")
        elif name in {"RadioDial", "LotfeDial"}:
            p1, p0 = dial_pt(22.0, 166), dial_pt(202.0, 32)
            draw.line((p0, p1), fill=(224, 186, 84), width=7)
            draw.ellipse((c - 16, c - 16, c + 16, c + 16), fill=(36, 36, 34), outline=ink, width=3)
        elif name == "Clock":
            draw.text((c, 168), "Bo-Uk 1", font=fonts[19], fill=muted, anchor="mm")
            draw.ellipse((c - 52, c + 44, c + 52, c + 148), outline=muted, width=3)
            for ang_c, rad_c, wid_c in ((300.0, 126, 10), (60.0, 174, 7)):
                draw.line((dial_pt(ang_c + 180, 28), dial_pt(ang_c, rad_c)), fill=ink, width=wid_c)
        elif name in {"Fuel", "Oxygen", "Oat", "ElHeight", "Zielflug", "Kurszeiger", "NotWende"}:
            ang_park = {"Fuel": 64.0, "Oxygen": 56.0, "Oat": -22.0, "ElHeight": 42.0,
                        "Zielflug": 0.0, "Kurszeiger": 0.0, "NotWende": 0.0}[name]
            if name == "NotWende":
                draw.arc((100, 220, 412, 362), 34, 146, fill=(44, 44, 40), width=32)
                draw.arc((108, 228, 404, 354), 36, 144, fill=(148, 150, 140), width=22)
            draw.line((dial_pt(ang_park + 180, 36), dial_pt(ang_park, 174)), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 36, 34), outline=ink, width=3)

        _shade_dial(tile)
        paste_tile(idx, tile)

    bg_map = {"dark": (28, 28, 26), "red": (118, 28, 22), "yellow": (152, 114, 26), "blue": (32, 66, 94)}
    fg_map = {
        "dark": ((234, 230, 210), (182, 180, 170), (144, 144, 138)),
        "red": ((244, 238, 226), (224, 204, 194), (218, 198, 188)),
        "yellow": ((22, 22, 20), (42, 38, 24), (60, 52, 30)),
        "blue": ((236, 240, 244), (192, 212, 228), (168, 194, 214)),
    }
    for name, (l1, l2, aspect, style) in HE111_PLACARDS.items():
        w_px, h_px = strip_size(aspect)
        bg = bg_map[style]
        fg1, _, brd = fg_map[style]
        strip = wide_strip(load_font, (w_px, h_px), l1, l2, bg, fg1, brd)
        paste_tile(ATLAS_SLOTS[name], letterbox_square(strip, bg))

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize warm-neutral RLM 66 Schwarzgrau, RLM 02, leather, steel & rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1944111)
    n = 512

    def _tile(scale: int) -> np.ndarray:
        grid = rng.normal(0.0, 1.0, (scale, scale)).astype(np.float32)
        img = Image.fromarray(((grid - grid.min()) / max(1e-5, grid.max() - grid.min()) * 255).astype(np.uint8))
        up = np.asarray(img.resize((n, n), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        return up - up.mean()

    def _save(key: str, alb: np.ndarray, h: np.ndarray, strength: float, r_base: int, met: int) -> tuple[str, str, str]:
        dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * strength
        dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * strength
        nz = np.ones_like(h)
        inv = 1.0 / np.sqrt(dx * dx + dy * dy + nz * nz)
        # OpenGL: green points up, array rows run down
        nrm = np.clip(np.stack([-dx * inv * .5 + .5, dy * inv * .5 + .5, nz * inv * .5 + .5], axis=-1) * 255.0, 0, 255).astype(np.uint8)
        orm = np.stack([np.full((n, n), 255, dtype=np.uint8), np.clip(r_base + h * 28, 80, 232).astype(np.uint8), np.full((n, n), met, dtype=np.uint8)], axis=-1)
        paths = (str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png"))
        for arr, p in zip((alb, nrm, orm), paths):
            Image.fromarray(arr).save(p)
        return paths

    yy, _ = np.mgrid[0:n, 0:n]
    h_cr = 0.55 * _tile(160) + 0.35 * _tile(96) + 0.20 * _tile(32)
    h_mt = 0.30 * _tile(128) + 0.45 * _tile(32) + 0.25 * _tile(12)
    h_02 = 0.30 * _tile(128) + 0.42 * _tile(32) + 0.28 * _tile(16)
    h_lt = 0.45 * _tile(72) + 0.45 * _tile(24)
    h_rb = 0.40 * np.sin(yy * (math.tau * 22 / n)) + 0.30 * _tile(96)
    rgb = lambda specs: np.stack([np.clip(b + h * s, lo, hi) for h, b, s, lo, hi in specs], axis=-1).astype(np.uint8)
    return {
        "crinkle": _save("crinkle", rgb([(h_cr, 48, 20, 26, 72), (h_cr, 49, 20, 27, 73), (h_cr, 46, 20, 25, 70)]), h_cr, 3.0, 182, 16),
        "metal": _save("metal", rgb([(h_mt, 54, 18, 34, 78), (h_mt, 55, 18, 35, 79), (h_mt, 51, 18, 32, 74)]), h_mt, 1.35, 150, 32),
        "rlm02": _save("rlm02", rgb([(h_02, 110, 22, 82, 138), (h_02, 114, 22, 86, 142), (h_02, 98, 20, 72, 126)]), h_02, 1.45, 156, 30),
        "leather": _save("leather", rgb([(h_lt, 110, 24, 74, 146), (h_lt, 91, 20, 62, 124), (h_lt, 66, 16, 44, 92)]), h_lt, 2.2, 158, 4),
        "rubber": _save("rubber", rgb([(h_rb, 32, 10, 18, 50), (h_rb, 32, 10, 18, 50), (h_rb, 30, 10, 16, 48)]), h_rb, 2.5, 206, 0),
    }


# ---------------------------------------------------------------------------
# Exterior Reference Extraction & Hull Clamping Helpers
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Could not import {exterior_path}: {res}")

    skin_obj = bpy.data.objects.get("ExteriorSkin")
    glass_obj = bpy.data.objects.get("ExteriorGlass")
    frame_obj = bpy.data.objects.get("ExteriorFrame")
    if skin_obj is None or glass_obj is None:
        raise RuntimeError(f"{exterior_path} missing ExteriorSkin or ExteriorGlass")

    def _bvh(objs):
        verts, tris, off = [], [], 0
        for obj in objs:
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            verts.extend(mw @ v.co for v in obj.data.vertices)
            tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off) for t in obj.data.loop_triangles)
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    mw_g = glass_obj.matrix_world
    by_y: dict[float, list[tuple[float, float, float]]] = {}
    seen: dict[float, set[tuple[int, int]]] = {}
    for v in glass_obj.data.vertices:
        p = mw_g @ v.co
        yk = round(p.y, 3)
        if yk < 0.68:
            continue
        k_xz = (int(round(p.x * 10000)), int(round(p.z * 10000)))
        s = seen.setdefault(yk, set())
        if k_xz not in s:
            s.add(k_xz)
            by_y.setdefault(yk, []).append((float(p.x), float(p.y), float(p.z)))

    nose_rings: list[list[tuple[float, float, float]]] = []
    canopy_rings: list[list[tuple[float, float, float]]] = []
    for yk in sorted(by_y.keys(), reverse=True):
        pts = by_y[yk]
        if len(pts) == 28:
            z_mid = 0.5 * (min(p[2] for p in pts) + max(p[2] for p in pts))
            pts.sort(key=lambda p: math.atan2(p[2] - z_mid, p[0]) % math.tau)
            y_avg = sum(p[1] for p in pts) / 28.0
            nose_rings.append([(p[0], y_avg, p[2]) for p in pts])
        elif len(pts) == 17:
            z_min = min(p[2] for p in pts)
            pts.sort(key=lambda p: math.atan2(p[2] - (z_min - 0.15), p[0]))
            y_avg = sum(p[1] for p in pts) / 17.0
            canopy_rings.append([(p[0], y_avg, p[2]) for p in pts])

    if len(nose_rings) != 9:
        raise RuntimeError(f"Expected 9 BugkanzelGlass 28-pt rings, got {len(nose_rings)}")
    if len(canopy_rings) != 8:
        raise RuntimeError(f"Expected 8 CanopyGlass 17-pt rings, got {len(canopy_rings)}")

    return {
        "air_bvh": _bvh([skin_obj]),
        "glass_bvh": _bvh([glass_obj]),
        "hull_bvh": _bvh([skin_obj, glass_obj, frame_obj]),
        "nose_rings": nose_rings,
        "canopy_rings": canopy_rings,
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree, side: int = 0) -> float:
    y_q = max(0.72, min(4.40, y))
    probes = ((-1.10, 1.0),) if side < 0 else ((1.10, -1.0),) if side > 0 else ((1.10, -1.0), (-1.10, 1.0))
    xs = []
    for ox, dx in probes:
        cur = ox
        for _ in range(6):
            rem = abs(cur) - 0.04
            if rem <= 0.01:
                break
            hit, nrm, _, _ = hull_bvh.ray_cast(Vector((cur, y_q, z)), Vector((dx, 0.0, 0.0)), rem)
            if hit is None:
                break
            # Skip horizontal wing-root grazing hits (|n.x| <= 0.20) so sidewall queries hit the true fuselage skin
            if 0.04 < abs(hit.x) < 0.92 and abs(nrm.x) > 0.20:
                xs.append(abs(hit.x))
                break
            cur = hit.x + dx * 0.005
    return min(xs) if xs else 0.72


def hull_top_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    y_q = max(0.72, min(4.40, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 1.40)), Vector((0.0, 0.0, -1.0)), 2.20)
    return float(hit.z) if hit is not None and hit.z > -0.20 else 0.78


def hull_bot_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    y_q = max(0.72, min(4.40, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, -1.40)), Vector((0.0, 0.0, 1.0)), 2.20)
    return float(hit.z) if hit is not None and hit.z < 0.60 else -0.82


def _clamp_inside_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.026) -> tuple[float, float, float]:
    side = -1 if x < 0 else (1 if x > 0 else 0)
    tz = hull_top_z(x, y, hull_bvh) - margin
    zz = min(z, tz)
    ox = max(0.05, hull_outer_x(y, zz, hull_bvh, side=side) - margin)
    xx = math.copysign(min(abs(x), ox), x) if abs(x) > ox else x
    return (xx, y, zz)


# ---------------------------------------------------------------------------
# Cockpit Showcase Wrapper (reuses cockpit_primitives.py)
# ---------------------------------------------------------------------------


class He111ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("CockpitHe111")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
        self.cards = CardRegistry()
        self.atlas_objects: set[bpy.types.Object] = set()
        self.slots = ATLAS_SLOTS

        cr_alb, cr_nrm, cr_orm = surface_maps["crinkle"]
        mt_alb, mt_nrm, mt_orm = surface_maps["metal"]
        r02_alb, r02_nrm, r02_orm = surface_maps["rlm02"]
        lt_alb, lt_nrm, lt_orm = surface_maps["leather"]
        rb_alb, rb_nrm, rb_orm = surface_maps["rubber"]

        self.mat = {
            "panel": image_material("He111Rlm66Crackle", cr_alb, cr_nrm, uv_scale=4.2, orm_path=cr_orm),
            "subpanel": image_material("He111Rlm66Board", cr_alb, cr_nrm, uv_scale=4.2, orm_path=cr_orm),
            "paint": image_material("He111Rlm66Paint", mt_alb, mt_nrm, uv_scale=2.6, orm_path=mt_orm),
            "frame": material("He111Rlm66Frame", (.050, .051, .047), .58, .18),
            "flange": material("He111Rlm66Flange", (.036, .037, .034), .52, .22),
            "rlm02": image_material("He111Rlm02", r02_alb, r02_nrm, uv_scale=2.6, orm_path=r02_orm),
            "wellblech": image_material("He111Rlm02Wellblech", r02_alb, r02_nrm, uv_scale=3.0, orm_path=r02_orm),
            "wood": material("He111CabinWood", (.20, .14, .08), .62, .02),
            "alloy": material("He111Alloy", (.32, .33, .31), .32, .85),
            "steel": material("He111Steel", (.20, .21, .20), .36, .80),
            "fastener": material("He111Fastener", (.30, .31, .29), .38, .72),
            "zinc": material("He111Zinc", (.34, .35, .32), .40, .70),
            "black": material("He111Bakelite", (.018, .018, .017), .36, .03),
            "brass": material("He111Brass", (.42, .27, .082), .36, .80),
            "oxide": material("He111Oxide", (.28, .08, .04), .48, .12),
            "red": material("He111Red", (.46, .038, .024), .40, .05),
            "amber": material("He111Amber", (.72, .40, .035), .30, .04),
            "yellow": material("He111Yellow", (.48, .35, .05), .48, .02),
            "green": material("He111Green", (.065, .230, .085), .30, .04),
            "blue": material("He111Blue", (.052, .120, .220), .44, .10),
            "oxygen_blue": material("He111OxygenBlue", (.048, .095, .148), .44, .18),
            "leather": image_material("He111Leather", lt_alb, lt_nrm, uv_scale=4.5, orm_path=lt_orm),
            "rubber": image_material("He111Rubber", rb_alb, rb_nrm, uv_scale=5.5, orm_path=rb_orm),
            "ink": material("He111Needle", (.86, .84, .64), .48, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "armour_edge": material("He111ArmourEdge", (.08, .22, .17), .16, alpha=.50, double_sided=True),
            "dial": image_material("He111DialAtlas", atlas_path, roughness=.64, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key not in {"glass", "armour_edge", "dial"}:
                self._wire_vertex_ao(mat)

    @staticmethod
    def _wire_vertex_ao(mat: bpy.types.Material) -> None:
        if not mat.use_nodes:
            return
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        bsdf = nodes.get("Principled BSDF")
        if bsdf is None:
            return
        vcol = nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = "Color"
        mix = nodes.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        base_in = bsdf.inputs["Base Color"]
        if base_in.is_linked:
            src = base_in.links[0].from_socket
            links.remove(base_in.links[0])
            links.new(src, mix.inputs["A"])
        else:
            mix.inputs["A"].default_value = tuple(base_in.default_value)
        links.new(vcol.outputs["Color"], mix.inputs["B"])
        links.new(mix.outputs["Result"], base_in)

    def mesh(self, name: str, verts, faces, mat_key: str, smooth: bool = False, split_deg: float = 36.0):
        return mesh_object(name, verts, faces, self.group, self.mat[mat_key], smooth=smooth, split_angle_deg=split_deg)

    def card(self, name: str, verts, faces, mat_key: str, facing: str = "eye", kind: str | None = None):
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = ("needle" if name.startswith("Needle") else "rotor" if name == "DirectionCard" else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def bevel(self, obj: bpy.types.Object, width: float):
        if width > 0:
            mod = obj.modifiers.new("Bevel", "BEVEL")
            mod.width, mod.segments, mod.limit_method = width, 2, "ANGLE"
            mod.angle_limit = math.radians(35)
        return obj

    def box(self, name: str, center, size, mat_key: str, bvl: float = .003, rotation=(0, 0, 0), smooth: bool = False):
        obj = self.bevel(box(name, center, size, self.group, self.mat[mat_key], rotation=rotation), bvl)
        if smooth:
            for p in obj.data.polygons:
                p.use_smooth = True
        return obj

    def rod(self, name: str, a, b, radius: float, mat_key: str, sides: int = 12):
        return cylinder_between(name, a, b, radius, self.group, self.mat[mat_key], vertices=sides)

    def disk(self, name: str, center, r: float, depth: float, mat_key: str, sides: int = 24, axis=(0, 1, 0)):
        return cylinder(name, center, r, depth, self.group, self.mat[mat_key], axis=axis, vertices=sides)

    def tube(self, name: str, pts, radius: float, mat_key: str, resolution: int = 3):
        return tube_from_points(name, pts, radius, self.group, self.mat[mat_key], resolution=resolution)

    def plate(self, name: str, profile, y: float, thickness: float, mat_key: str, bvl: float = .004):
        n = len(profile)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        return self.bevel(self.mesh(name, [(x, y + off, z) for off in (0, thickness) for x, z in profile], faces, mat_key), bvl)

    def skin(self, name: str, rings, mat_key: str, thickness: float = 0.0, smooth: bool = False):
        n = len(rings[0])
        obj = self.mesh(name, [v for ring in rings for v in ring],
                        [(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j)
                         for i in range(len(rings) - 1) for j in range(n - 1)], mat_key, smooth)
        if thickness > 0:
            mod = obj.modifiers.new("Solid", "SOLIDIFY")
            mod.thickness, mod.offset = thickness, 1.0
        return obj

    def knob_sculpted(self, name: str, cx: float, cy: float, cz: float, rx: float, ry: float, rz: float, mat_key: str):
        nu, nv = 18, 9
        verts = [
            (cx + rx * (abs(math.cos(phi)) ** .72) * math.cos(th),
             cy + ry * math.copysign(abs(math.sin(phi)) ** .72, math.sin(phi)),
             cz + rz * (abs(math.cos(phi)) ** .72) * math.sin(th))
            for i in range(nv) for phi in (-math.pi * .5 + math.pi * i / (nv - 1),)
            for j in range(nu) for th in (math.tau * j / nu,)
        ]
        faces = [(i * nu + j, i * nu + (j + 1) % nu, (i + 1) * nu + (j + 1) % nu, (i + 1) * nu + j)
                 for i in range(nv - 1) for j in range(nu)]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def swept_section(self, name: str, pts, profile_uv, in_fn, mat_key: str, split_deg: float = 28.0,
                      flange_mat: str | None = None, flange_edges=()):
        n_pts, n_prof, verts = len(pts), len(profile_uv), []
        for idx, pt in enumerate(pts):
            p = Vector(pt)
            tang = ((Vector(pts[1]) - p) if idx == 0 else (p - Vector(pts[-2])) if idx == n_pts - 1
                    else (Vector(pts[idx + 1]) - Vector(pts[idx - 1]))).normalized()
            in_d = Vector(in_fn(p))
            in_d = (in_d - tang * in_d.dot(tang)).normalized()
            side = tang.cross(in_d).normalized()
            verts.extend(tuple(p + side * u + in_d * v) for u, v in profile_uv)
        faces = [(i * n_prof + k, i * n_prof + (k + 1) % n_prof, (i + 1) * n_prof + (k + 1) % n_prof, (i + 1) * n_prof + k)
                 for i in range(n_pts - 1) for k in range(n_prof)]
        faces += [tuple(range(n_prof - 1, -1, -1)), tuple((n_pts - 1) * n_prof + k for k in range(n_prof))]
        obj = self.mesh(name, verts, faces, mat_key, smooth=True, split_deg=split_deg)
        if flange_mat and flange_edges:
            obj.data.materials.append(self.mat[flange_mat])
            fset, n_strip = set(flange_edges), (n_pts - 1) * n_prof
            for idx, poly in enumerate(obj.data.polygons):
                if idx < n_strip and (idx % n_prof) in fset:
                    poly.material_index = 1
        return obj

    def screw(self, p, r: float = .0028, axis=(0, -1, 0), mat_key: str = "fastener"):
        self.disk("Screw head", p, r, .0020, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        ctr = Vector(p) + n * .0011
        self.rod("Recessed slot", ctr - along * r * .55, ctr + along * r * .55, .0004, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0020, mat_key: str = "fastener"):
        ax = Vector(normal).normalized()
        u = ax.cross(Vector((0, 1, 0)) if abs(ax.y) < .9 else Vector((1, 0, 0))).normalized()
        v = ax.cross(u)
        rings, n = ((1.0, 0.0), (.78, .35), (.32, .52)), 8
        verts = [Vector(p) + radius * (h * ax + rr * (math.cos(a) * u + math.sin(a) * v))
                 for rr, h in rings for a in (math.tau * i / n for i in range(n))]
        faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                 for i in range(len(rings) - 1) for j in range(n)] + [tuple((len(rings) - 1) * n + i for i in range(n))]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    @staticmethod
    def circle(r: float, y: float = 0.0, segments: int = 36):
        return [(r * math.cos(math.tau * i / segments), y, r * math.sin(math.tau * i / segments)) for i in range(segments)]

    def uv(self, name: str, u: float, v: float):
        i = self.slots[name]
        return (
            ((i % ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * u) / ATLAS_SIZE,
            1.0 - ((i // ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * (1.0 - v)) / ATLAS_SIZE,
        )

    def badge(self, name: str, corners, key: str | None = None, facing: str = "eye"):
        slot_key = key or name
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial", facing=facing)
        c_uvs = placard_uv_corners(HE111_PLACARDS[slot_key][2] if slot_key in HE111_PLACARDS else 1.0)
        set_card_uvs(obj, lambda vi: self.uv(slot_key, *c_uvs[vi]))
        self.atlas_objects.add(obj)
        return obj

    def placard_front(self, slot_key: str, x: float, y: float, z: float, w: float, h: float, forward_y: bool = False):
        hw, hh = w * 0.5, h * 0.5
        if forward_y:
            self.box(f"{slot_key} backing", (x, y - .0022, z), (w + .004, .0035, h + .004), "steel", .0008)
            return self.badge(slot_key, [(x + hw, y, z - hh), (x - hw, y, z - hh), (x - hw, y, z + hh), (x + hw, y, z + hh)], key=slot_key)
        self.box(f"{slot_key} backing", (x, y + .0022, z), (w + .004, .0035, h + .004), "steel", .0008)
        return self.badge(slot_key, [(x - hw, y, z - hh), (x + hw, y, z - hh), (x + hw, y, z + hh), (x - hw, y, z + hh)], key=slot_key)

    def placard_side(self, slot_key: str, x: float, y: float, z: float, w: float, h: float, normal_x: float = 1.0):
        self.box(f"{slot_key} backing", (x - normal_x * .0022, y, z), (.0035, w + .004, h + .004), "steel", .0008)
        hy, hz = w * 0.5, h * 0.5
        pts = ([(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
               if normal_x > 0 else
               [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)])
        return self.badge(slot_key, pts, key=slot_key)

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vx, _, vz = obj.data.vertices[obj.data.loops[li].vertex_index].co
                u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
                uv[li].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0014):
        outline = [(-width, -.19 * r), (width, -.19 * r), (width * .55, .90 * r), (-width * .55, .90 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def pane(self, name: str, corners, mat_key: str = "glass"):
        obj = self.card(name, corners, [(0, 1, 2, 3)], mat_key, facing="any", kind="pane")
        uv = obj.data.uv_layers.new().data
        for i, pt in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = pt
        self.live.append(obj)
        return obj

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action=None, tile: str | None = None,
                   flange_mat: str = "frame", code_mat: str | None = None):
        build_recessed_bezel(self, name, x, y, z, r, action=action, tile=tile or name,
                             flange_mat=flange_mat, code_mat=code_mat, screw_mat="zinc")

    def oriented_dial(self, name: str, center, eye, r: float, tile_key: str, code_mat: str | None = None,
                      tilt_override: Matrix | None = None, with_needle: bool = False, add_cover: bool = True) -> Matrix:
        c_vec = Vector(center)
        n = (Vector(eye) - c_vec).normalized()
        up_ref = Vector((0, 0, 1)) if abs(n.z) < 0.92 else Vector((0, 1, 0))
        right = up_ref.cross(n).normalized()
        up = n.cross(right).normalized()
        rot_m = (tilt_override.to_3x3().to_4x4() if tilt_override is not None else Matrix((
            (right.x, -n.x, up.x, 0.0), (right.y, -n.y, up.y, 0.0), (right.z, -n.z, up.z, 0.0), (0.0, 0.0, 0.0, 1.0),
        )))
        xf = Matrix.Translation(c_vec) @ rot_m
        bez_p = [(1.10, .004), (1.10, -.004), (1.04, -.011), (.96, -.013), (.89, -.004)]
        ns = 24
        b_verts = [tuple(xf @ Vector((vx, yy, vz))) for rr, yy in bez_p for vx, _, vz in self.circle(rr * r, 0.0, ns)]
        self.mesh(f"{name} bezel", b_verts,
                  [(i * ns + j, i * ns + (j + 1) % ns, (i + 1) * ns + (j + 1) % ns, (i + 1) * ns + j)
                   for i in range(len(bez_p) - 1) for j in range(ns)], "frame", True)
        if code_mat:
            c_verts = [tuple(xf @ Vector((vx, -.0128, vz))) for vx, _, vz in self.circle(1.02 * r, 0.0, 20)]
            c_verts += [tuple(xf @ Vector((vx, -.0128, vz))) for vx, _, vz in self.circle(0.95 * r, 0.0, 20)]
            self.mesh(f"{name} code ring", c_verts,
                      [(j, (j + 1) % 20, 20 + (j + 1) % 20, 20 + j) for j in range(20)], code_mat, True)
        face = self.face(f"{name} dial", (0, 0, 0), 0.94 * r, tile_key)
        face.matrix_world = xf @ Matrix.Translation((0.0, -.0055, 0.0))
        if with_needle:
            ndl = self.needle(f"Needle{name}", (0, 0, 0), r * 0.92, .0014)
            ndl.matrix_world = xf @ Matrix.Translation((0.0, -.0075, 0.0))
        if add_cover:
            cov = self.face(f"{name} glass", (0, 0, 0), 0.88 * r)
            cov.data.materials[0] = self.mat["glass"]
            cov.matrix_world = xf @ Matrix.Translation((0.0, -.0135, 0.0))
            self.covers.append(cov)
        return xf

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        report = audit_cards(self.cards, pilot_eye_blender(CARD_AUDIT_ID), CARD_AUDIT_ID)
        print(f"{CARD_AUDIT_ID} card audit: {len(self.cards)} cards, {len(report['problems'])} problems, {len(report['notes'])} notes")

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "He111DialAtlas"), -1)
        mw = obj.matrix_world
        for poly in mesh.polygons:
            if poly.material_index == dial_idx:
                continue
            ax, ay, az = abs(poly.normal.x), abs(poly.normal.y), abs(poly.normal.z)
            for li in poly.loop_indices:
                v = mw @ mesh.vertices[mesh.loops[li].vertex_index].co
                uv_data[li].uv = (v.x, v.y) if (az >= ax and az >= ay) else ((v.y, v.z) if ax >= ay else (v.x, v.z))

    def _bake_vertex_ao(self, obj: bpy.types.Object) -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "He111DialAtlas"), -1)
        col_attr = data.color_attributes.get("Color") or data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.46, min(1.0, uv2_data[li].uv[0] * 1.06))
                b = li * 4
                rgba[b:b + 4] = (ao, ao, ao, 1.0)
        col_attr.data.foreach_set("color", rgba)

    def verify_against_exterior(self, ext: dict) -> None:
        hull_bvh, glass_bvh = ext["hull_bvh"], ext["glass_bvh"]
        refl = bpy.data.objects.get("ReflectorPane")
        if refl is not None:
            pts = [refl.matrix_world @ v.co for v in refl.data.vertices]
            ctr = sum(pts, Vector((0, 0, 0))) / len(pts)
            print(f"ReflectorPane sightline offset: lateral={abs(ctr.x - PILOT_EYE[0]) * 1000:.2f} mm, vertical={abs(ctr.z - PILOT_EYE[2]) * 1000:.2f} mm")

        pen, max_mm, worst, by_obj = 0, 0.0, "", {}
        for obj in self.group.objects:
            if obj.type != "MESH" or obj.name.startswith(("Inner ", "CabinShadow", "Canopy shadow", "HoodPane", "ArmourPane", "QuarterPanes", "ArmourEdge", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                side = -1 if p.x < 0 else (1 if p.x > 0 else 0)
                ox, tz, bz = hull_outer_x(p.y, p.z, hull_bvh, side=side), hull_top_z(p.x, p.y, hull_bvh), hull_bot_z(p.x, p.y, hull_bvh)
                pmm = max(0.0, (abs(p.x) - ox - .001) * 1000.0, (p.z - tz - .001) * 1000.0, (bz - p.z - .001) * 1000.0)
                if pmm > 0.0:
                    pen += 1
                    prev = by_obj.get(obj.name, (0, 0.0, ""))
                    info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) ox={ox:.3f} z={bz:.3f}..{tz:.3f}"
                    by_obj[obj.name] = (prev[0] + 1, max(prev[1], pmm), info if pmm >= prev[1] else prev[2])
                    if pmm > max_mm:
                        max_mm, worst = pmm, f"{obj.name} @ {info}"
        for onm, (cnt, pmm, info) in sorted(by_obj.items(), key=lambda kv: -kv[1][1]):
            print(f"  PENETRATION {onm}: {cnt} verts, max={pmm:.2f} mm @ {info}")
        print(f"Exterior hull penetration audit: {pen} vertices (max={max_mm:.2f} mm {worst})")
        if pen > 0:
            raise RuntimeError(f"Exterior hull penetration detected: {pen} verts, worst: {worst}")
        _, _, _, dist = glass_bvh.find_nearest(Vector(PILOT_EYE))
        print(f"Pilot eye nearest canopy glazing: {dist * 1000:.2f} mm")

    def export(self, output: Path, ext: dict) -> None:
        self.audit_cards()
        for obj in self.covers:
            obj.data.materials[0] = self.mat["glass"]
        self.live.append(join_cockpit_meshes("GaugeGlazing", self.covers, self.group))
        for obj in list(self.group.objects):
            if obj.type != "MESH":
                continue
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if obj not in self.live:
                self._assign_cubic_uvs(obj)

        self.verify_against_exterior(ext)

        animated_parts: set[bpy.types.Object] = set()
        for node_name, parts, pivot, _ in self.animated_specs:
            pivot_vec = Vector(pivot)
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            mw = joined.matrix_world.copy()
            for v in joined.data.vertices:
                v.co = (mw @ v.co) - pivot_vec
            joined.matrix_world.identity()
            joined.location = pivot_vec
            self._assign_cubic_uvs(joined)
            animated_parts.add(joined)

        static_objs = [o for o in self.group.objects if o.type == "MESH" and o not in self.live and o not in animated_parts]
        structure = join_cockpit_meshes("CockpitStructure", static_objs, self.group)
        bake_contact_ao(structure)
        self._bake_vertex_ao(structure)

        tris = sum(len(o.data.loop_triangles) for o in self.group.objects if o.type == "MESH" and (o.data.calc_loop_triangles() or True))
        surfs = sum(len(o.data.materials) for o in self.group.objects if o.type == "MESH")
        print(f"He 111 H-16 Split cockpit geometry: {tris:,} triangles, {surfs} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Cabin Tub, Open Glazed Bugkanzel Floor Well, Seats, Pedals & Schwenksäule
# ---------------------------------------------------------------------------


def build_cabin(c: He111ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. Aft Bulkhead (Y = 0.772) with warm wooden double-door partition (02-cockpit-view.jpg)
    y_aft = AFT_BULKHEAD_Y + 0.012
    aft_sb = []
    for z in (FLOOR_Z - 0.02, -0.44, -0.20, 0.04, 0.24, 0.46, 0.66):
        xl = max(0.14, hull_outer_x(y_aft, z, hull_bvh) - 0.036)
        zl = min(z, hull_top_z(xl, y_aft, hull_bvh) - 0.036)
        aft_sb.append((min(xl, hull_outer_x(y_aft, zl, hull_bvh) - 0.036), zl))
    aft_sb.append((0.0, min(0.84, hull_top_z(0.0, y_aft, hull_bvh) - 0.038)))
    c.plate("Aft cabin bulkhead", [(-x, z) for x, z in reversed(aft_sb[:-1])] + aft_sb, y_aft, .018, "rlm02", .004)
    c.box("Aft cabin wooden door", (0.00, y_aft + .018, -0.10), (.42, .016, 1.02), "wood", .005)
    c.box("Aft door center stile", (0.00, y_aft + .026, -0.10), (.024, .010, 1.00), "frame", .002)
    for dx in (-0.095, 0.095):
        c.disk("Door porthole bezel", (dx, y_aft + .027, 0.24), .040, .006, "alloy", 16)
        c.disk("Door porthole glass", (dx, y_aft + .030, 0.24), .030, .004, "glass", 16)

    # 2. Cabin floor ending cleanly at Y = 2.755 (EXPOSES open glazed Bugkanzel nose well Y > 2.755!)
    fl_rings = []
    for fy in [0.76 + 2.00 * i / 10 for i in range(11)]:
        w = min(0.77, hull_outer_x(fy, FLOOR_Z, hull_bvh) - 0.024)
        fl_rings.append([(-w + 2.0 * w * ix / 10, fy, FLOOR_Z) for ix in range(11)])
    c.skin("Pilot floor deck", fl_rings, "rlm02", thickness=0.012, smooth=False)
    for xr in (-0.42, -0.22, -0.02, 0.22, 0.44):
        c.box("Floor longitudinal beam", (xr, 1.76, FLOOR_Z + .006), (.022, 1.92, .018), "frame", 0.0)
    c.rod("Forward floor edge crossbeam", (-0.64, 2.75, FLOOR_Z), (0.64, 2.75, FLOOR_Z), .015, "frame", 12)
    c.box("Pilot rubber heel mat", (PILOT_X, 2.52, FLOOR_Z + .012), (.34, .40, .008), "rubber", .002)

    # Corrugated RLM 02/66 sidewalls below sill (Y = 0.76..2.765) + ring formers (extend below FLOOR_Z to close footwell corners)
    for side in (-1, 1):
        corrugated_sidewall_sheet(
            c, f"Wellblech sidewall {'R' if side > 0 else 'L'}",
            [0.76 + 2.005 * i / 12 for i in range(13)],
            FLOOR_Z - 0.03, lambda _yy: 0.23,
            side, lambda yy, zz, sd=side: min(0.84, hull_outer_x(yy, zz, hull_bvh) - 0.028),
            mat_key="wellblech", n_z=21, amp=0.0040,
        )
        for yf in (1.06, 1.56, 2.06, 2.56):
            pts = [_clamp_inside_hull(side * (hull_outer_x(yf, z, hull_bvh) - 0.028), yf, z, hull_bvh, 0.028)
                   for z in (FLOOR_Z + 0.02, -0.34, -0.06, 0.22)]
            c.tube("Fuselage ring former", pts, .009, "frame", 3)

    # 3. Elevated Port Pilot Seat (eye at PILOT_EYE = -0.285, 2.260, 0.715) & Compact Starboard Jump Seat
    px, sy_s, sz = PILOT_X, 2.160, FLOOR_Z
    for s in (-1, 1):
        c.box("Pilot seat rail", (px + s * 0.135, sy_s + 0.04, sz + .018), (.030, .42, .030), "steel", .004)
        c.rod("Pilot seat riser", (px + s * 0.135, sy_s + 0.04, sz + .03), (px + s * 0.135, sy_s + 0.06, sz + .60), .012, "frame", 10)
    c.box("Pilot seat pan", (px, sy_s + 0.06, sz + .615), (.38, .34, .044), "paint", .012)
    c.box("Pilot seat cushion", (px, sy_s + 0.07, sz + .648), (.34, .30, .036), "leather", .012, smooth=True)
    c.box("Pilot armoured backrest", (px, sy_s - 0.115, sz + .880), (.35, .034, .480), "paint", .010, (0.14, 0, 0))
    sculpted_headrest(c, "Pilot seat headrest", px, sy_s - 0.142, sz + 1.160, .170, .052, .096, "leather", "fastener")
    c.box("Observer seat pan", (OBSERVER_X, 1.94, sz + .240), (.32, .28, .038), "paint", .010)
    c.box("Observer seat cushion", (OBSERVER_X, 1.95, sz + .268), (.28, .24, .028), "leather", .010, smooth=True)

    # 4. Open Cantilevered Luftwaffe Cast Pedals ahead of floor sill (Y = 2.86..2.98)
    c.rod("Pedal torque cross tube", (-0.48, 2.75, FLOOR_Z + 0.14), (-0.08, 2.75, FLOOR_Z + 0.14), .013, "steel", 10)
    c.rod("Pedal hanger L", (-0.48, 2.75, FLOOR_Z + 0.14), (-0.48, 2.75, FLOOR_Z + 0.01), .011, "frame", 10)
    c.rod("Pedal hanger R", (-0.08, 2.75, FLOOR_Z + 0.14), (-0.10, 2.75, FLOOR_Z + 0.01), .011, "frame", 10)
    for s, lr in ((-1, "Left"), (1, "Right")):
        rx = PILOT_X + s * 0.110
        p_s = len(c.group.objects)
        c.rod(f"Rudder truss arm {lr}", (rx, 2.75, FLOOR_Z + 0.14), (rx, 2.94, FLOOR_Z + 0.19), .012, "steel", 10)
        c.plate(f"Cast rudder pedal {lr}", [
            (rx - .044, FLOOR_Z + 0.12), (rx + .044, FLOOR_Z + 0.12), (rx + .046, FLOOR_Z + 0.20),
            (rx + .034, FLOOR_Z + 0.28), (rx - .034, FLOOR_Z + 0.28), (rx - .046, FLOOR_Z + 0.20),
        ], 2.935, .012, "alloy", .003)
        for j in range(3):
            c.box(f"Pedal tread {lr}", (rx, 2.932, FLOOR_Z + 0.15 + j * .036), (.064, .009, .006), "rubber", .001)
        c.animated_specs.append((f"RudderPedal{lr}", list(c.group.objects)[p_s:], (rx, 2.935, FLOOR_Z + 0.20), None))

    # 5. Authentic Heinkel Throw-Over Schwenksäule Control Column + Central Hub Bo-Uk 1 Clock (il2/01 & 03!)
    col_pivot = (-0.040, 2.580, FLOOR_Z + 0.040)
    c.disk("Schwenksaeule floor flange", (-0.040, 2.580, FLOOR_Z + 0.015), .054, .024, "frame", 18, (0, 0, 1))
    col_s = len(c.group.objects)
    c.rod("Schwenksaeule pedestal", col_pivot, (-0.040, 2.580, 0.180), .028, "frame", 18)
    c.disk("Schwenksaeule pivot drum", (-0.040, 2.580, 0.190), .046, .064, "alloy", 18, (0, 1, 0))
    c.rod("Schwenksaeule throw arm", (-0.040, 2.580, 0.190), (PILOT_X, 2.580, 0.195), .024, "frame", 16)
    c.box("Yoke hub boss", (PILOT_X, 2.575, 0.205), (.092, .052, .088), "frame", .012, smooth=True)
    # Hub-mounted Bo-Uk 1 clock face facing pilot (`add_cover=False` keeps GaugeGlazing static)
    c.oriented_dial("YokeHubClock", (PILOT_X, 2.548, 0.220), PILOT_EYE, 0.036, "Clock", add_cover=False)
    # Ribbed dark Heinkel U-yoke sweeping around center hub
    u_pts = [
        (PILOT_X - .145, 2.570, 0.355), (PILOT_X - .155, 2.570, 0.275), (PILOT_X - .120, 2.572, 0.185),
        (PILOT_X, 2.574, 0.145), (PILOT_X + .120, 2.572, 0.185), (PILOT_X + .155, 2.570, 0.275), (PILOT_X + .145, 2.570, 0.355),
    ]
    c.tube("Heinkel ribbed U-yoke", u_pts, .019, "rubber", 5)
    c.knob_sculpted("Yoke grip cap L", PILOT_X - .145, 2.570, 0.365, .020, .020, .018, "alloy")
    c.knob_sculpted("Yoke trim button R", PILOT_X + .145, 2.570, 0.365, .020, .020, .018, "red")
    c.animated_specs.append(("ControlColumn", list(c.group.objects)[col_s:], col_pivot, None))


# ---------------------------------------------------------------------------
# Stepped PilotHatchBrow Glazing, Plump Tan Crash Roll & A-Pillar Trunking
# ---------------------------------------------------------------------------


def build_canopy(c: He111ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    nose_ext = ext["nose_rings"]
    canopy_ext = ext["canopy_rings"]

    def _inset(ring, ctr):
        out = []
        for p in ring:
            v = Vector(p)
            rad = v - ctr
            if rad.length > 0.02:
                v = ctr + rad * ((rad.length - 0.0045) / rad.length)
            out.append(tuple(v))
        return out

    nose_rings = [_inset(r, Vector((0.0, r[0][1], 0.5 * (min(p[2] for p in r) + max(p[2] for p in r))))) for r in nose_ext]
    can_rings = [_inset(r, Vector((0.0, r[0][1], r[0][2] - 0.28))) for r in canopy_ext]

    # 1. Stepped Port PilotHatchBrow + Forward Pilot Nose Sightline Glazing (`ArmourPane`) + QuarterPanes + HoodPane
    # Includes can_rings[0..1] (s=2.04..2.26) + nose_rings[6..8] port arc (s=1.50..2.06) so level 0 deg & -2 deg
    # pilot sightlines pass cleanly through ArmourPane without requiring a bogus -48 mm downward bow dip.
    arm_v = [can_rings[ri][k] for ri in (0, 1) for k in range(9, 15)]
    arm_f = [(i, i + 1, i + 7, i + 6) for i in range(5)]
    off_an = len(arm_v)
    arm_v.extend(nose_rings[ri][k] for ri in (6, 7, 8) for k in range(7, 13))
    for r_loc in range(2):
        for k_loc in range(5):
            a = off_an + r_loc * 6 + k_loc
            arm_f.append((a, a + 1, a + 7, a + 6))
    c.live.append(c.mesh("ArmourPane", arm_v, arm_f, "glass", smooth=False))

    # QuarterPanes: lower port corner bay (r0..1, k=14..16) + port sliding side bay (r1..3, k=12..16)
    qp_verts = [v for ring in can_rings for v in ring]
    qp_faces = []
    for ki in range(14, 16):
        qp_faces.append((ki, ki + 1, 17 + ki + 1, 17 + ki))
    for ri in (1, 2):
        for ki in range(12, 16):
            a = ri * 17 + ki
            qp_faces.append((a, a + 1, a + 18, a + 17))
    qp_used = sorted({i for f in qp_faces for i in f})
    qp_map = {o: n for n, o in enumerate(qp_used)}
    c.live.append(c.mesh("QuarterPanes", [qp_verts[i] for i in qp_used],
                         [tuple(qp_map[i] for i in f) for f in qp_faces], "glass", smooth=False, split_deg=42.0))

    # HoodPane: BugkanzelGlass (nose_rings[0..8] minus port pilot sightline patch in ArmourPane) + remaining CanopyGlass quads
    hv = [v for ring in nose_rings for v in ring]
    hf = [tuple(range(27, -1, -1))]
    skip_n = {(ri, k) for ri in (6, 7) for k in range(7, 12)}
    for ri in range(8):
        for k in range(28):
            if (ri, k) in skip_n:
                continue
            k2 = (k + 1) % 28
            hf.append((ri * 28 + k, ri * 28 + k2, (ri + 1) * 28 + k2, (ri + 1) * 28 + k))
    off_c = len(hv)
    hv.extend(v for ring in can_rings for v in ring)
    skip_q = {(0, ki) for ki in list(range(9, 14)) + [14, 15]} | {(1, ki) for ki in range(12, 16)} | {(2, ki) for ki in range(12, 16)}
    for ri in range(7):
        for ki in range(16):
            if (ri, ki) in skip_q:
                continue
            a = off_c + ri * 17 + ki
            hf.append((a, a + 1, a + 18, a + 17))
    # Bridge the 20 mm Y-overlap / 2-4 mm radial step between CanopyGlass (can_rings[0], y=2.765) and
    # BugkanzelGlass (nose_rings[8], y=2.745) with a watertight transparent glass collar so forward-grazing
    # rays through ExteriorGlass never slip between the two open inset shells!
    z_mid8 = 0.5 * (min(p[2] for p in nose_rings[8]) + max(p[2] for p in nose_rings[8]))
    n8_ang = [math.atan2(p[2] - z_mid8, p[0]) % math.tau for p in nose_rings[8]]

    def _interp_n8(ang: float) -> tuple[float, float, float]:
        for idx_n in range(28):
            a0 = n8_ang[idx_n]
            a1 = n8_ang[(idx_n + 1) % 28]
            span = (a1 - a0) % math.tau
            rel = (ang - a0) % math.tau
            if rel <= span + 1e-6:
                t = rel / max(span, 1e-9)
                p0, p1 = nose_rings[8][idx_n], nose_rings[8][(idx_n + 1) % 28]
                return (
                    p0[0] + (p1[0] - p0[0]) * t,
                    p0[1] + (p1[1] - p0[1]) * t,
                    p0[2] + (p1[2] - p0[2]) * t,
                )
        return nose_rings[8][0]

    off_collar = len(hv)
    for ki in range(17):
        pc = can_rings[0][ki]
        ang_c = math.atan2(pc[2] - z_mid8, pc[0]) % math.tau
        hv.append(_interp_n8(ang_c))
    for ki in range(16):
        hf.append((off_c + ki, off_c + ki + 1, off_collar + ki + 1, off_collar + ki))
    c.live.append(c.mesh("HoodPane", hv, hf, "glass", smooth=False, split_deg=42.0))

    # 2. Inner Bugkanzel & Canopy Mullions (step = 0.028 so section_dimensions depth <= 35 mm!)
    prof = [(-0.009, 0.0), (0.009, 0.0), (0.0095, 0.004), (0.0085, 0.011), (0.005, 0.016), (-0.005, 0.016), (-0.0085, 0.011), (-0.0095, 0.004)]
    shadows = []

    def _sub(pts, step=0.028):
        out = []
        for idx in range(len(pts) - 1):
            a, b = Vector(pts[idx]), Vector(pts[idx + 1])
            n = max(2, math.ceil((b - a).length / step))
            for k in range(n + (1 if idx == len(pts) - 2 else 0)):
                out.append(tuple(a.lerp(b, k / n)))
        return out

    def _inward_center(p):
        return Vector((-p.x * 0.65, 0.0, 0.25 - p.z * 0.65)).normalized()

    # Transverse canopy bows starting cleanly at main pilot arch CanopyBow_1 (s=2.26; no doubled CanopyBow_0)
    for ri in range(1, len(can_rings)):
        pts = _sub(can_rings[ri])
        c.swept_section(f"Inner CanopyBow_{ri}", pts, prof, _inward_center, "frame", flange_mat="flange", flange_edges=(3, 4, 5))
        shadows.append(c.tube(f"Canopy shadow bow_{ri}", pts, .0055, "frame", 2))
    # Full-length canopy sill rails (0=stbd sill, 16=port sill)
    for idx_l in (0, 16):
        pts = _sub([can_rings[ri][idx_l] for ri in range(len(can_rings))])
        c.swept_section(f"Inner CanopyLong_{idx_l}", pts, prof, _inward_center, "frame", flange_mat="flange", flange_edges=(3, 4, 5))
        shadows.append(c.tube(f"Canopy shadow long_{idx_l}", pts, .0055, "frame", 2))
    # Overhead roof rails aft of main arch CanopyBow_1 ONLY (idx=11 sits high overhead Z>=0.83 / elev>=+20..+46 deg,
    # leaving both ArmourPane and the entire port side window 100% clear of horizontal bars)
    for idx_l in (6, 8, 11):
        pts = _sub([can_rings[ri][idx_l] for ri in range(1, len(can_rings))])
        c.swept_section(f"Inner CanopyLong_{idx_l}", pts, prof, _inward_center, "frame", flange_mat="flange", flange_edges=(3, 4, 5))
        shadows.append(c.tube(f"Canopy shadow long_{idx_l}", pts, .0055, "frame", 2))
    # Authentic Bugkanzel nose framing: 2 forward hoops (gun-ring ri=2 s=0.48 & mid-nose ri=5 s=1.20)
    # Split NoseHoop_2 cleanly at real NoseRib junctions (0, 6, 16) so every arc < 180 deg anchors on both ends!
    for seg_tag, idxs in (
        ("A", list(range(0, 7))),
        ("B", list(range(6, 17))),
        ("C", list(range(16, 28)) + [0]),
    ):
        pts = _sub([nose_rings[2][k] for k in idxs])
        c.swept_section(f"Inner NoseHoop_2_{seg_tag}", pts, prof,
                        lambda p, cy=nose_rings[2][0][1]: Vector((0.0, cy, -0.35)) - p, "frame")
    pts_h5 = _sub(nose_rings[5] + [nose_rings[5][0]])
    c.swept_section("Inner NoseHoop_5", pts_h5, prof,
                    lambda p, cy=nose_rings[5][0][1]: Vector((0.0, cy, -0.35)) - p, "frame")
    # Bugkanzel-to-fuselage lower junction ring at nose_rings[8] (Y=2.744, Z<=+0.11, below pilot sightline),
    # split cleanly into port/starboard quarter-arcs (< 110 deg each) meeting at keel NoseRib_20:
    # ties Inner CanopyLong_16 (port sill) -> NoseRib_16 -> NoseRib_20 -> NoseRib_24 -> NoseRib_0 -> CanopyLong_0!
    for j_tag, j_raw in (
        ("L", [can_rings[0][16]] + [nose_rings[8][k] for k in range(14, 21)]),
        ("R", [nose_rings[8][k] for k in range(20, 28)] + [nose_rings[8][0], can_rings[0][0]]),
    ):
        junc_pts = _sub(j_raw)
        c.swept_section(f"Inner NoseHoop_8_{j_tag}", junc_pts, prof,
                        lambda p, cy=nose_rings[8][0][1]: Vector((0.0, cy, -0.35)) - p, "frame")
    # Clean radiating nose ribs leaving pilot's direct forward view (77..154 deg) unobstructed;
    # upper ribs (3, 6, 12) terminate cleanly on Inner CanopyBow_1 with zero floating gap!
    for kn in (0, 3, 6, 12, 16, 20, 24):
        rib_pts = [nose_rings[r][kn] for r in range(2, 9)]
        if kn in (3, 6, 12):
            ang_deg = kn * 360.0 / 28.0
            u_bow = max(0.0, min(15.999, (ang_deg - 16.0) / 148.0 * 16.0))
            i0 = int(u_bow)
            frac = u_bow - i0
            p_bow = Vector(can_rings[1][i0]).lerp(Vector(can_rings[1][i0 + 1]), frac)
            rib_pts.append(tuple(p_bow))
        pts = _sub(rib_pts)
        c.swept_section(f"Inner NoseRib_{kn}", pts, prof, lambda p: Vector((0.0, 3.60, -0.35)) - p, "frame")

    # 3. Slim Tan-Leather Pilot Brow Crash Roll restricted strictly to high overhead arch (can_rings[1][8:13], Z>=0.82)
    # matching IL-2 01-forward-panel.jpg — frames top of pilot view without ever descending the side pillar!
    brow_pad_pts = []
    for raw_p in can_rings[1][8:13]:
        vp = Vector(raw_p)
        pt = vp + _inward_center(vp) * 0.013
        brow_pad_pts.append(_clamp_inside_hull(pt.x, pt.y - 0.006, pt.z, hull_bvh, margin=0.018))
    padded_roll(c, "He111 pilot tan crash roll", brow_pad_pts, w=0.013, h=0.010,
                up_fn=lambda p: tuple(_inward_center(Vector(p))), mat_key="leather", seam_mat="black", stitch_pitch=0.018, per_seg=4)

    # Continuous vertical riveted port A-pillar switch box (top anchored to CanopyBow, bottom anchored to Wellblech sill)
    ap_pt = min((r[15] for r in can_rings), key=lambda p: abs(p[1] - 2.580))
    ap_x = -hull_outer_x(2.58, 0.22, hull_bvh) + 0.082
    ap_z = 0.230
    ap_top = _clamp_inside_hull(ap_pt[0], ap_pt[1], ap_pt[2], hull_bvh, margin=0.012)
    ap_sill = _clamp_inside_hull(-hull_outer_x(2.58, 0.12, hull_bvh) + 0.018, 2.580, 0.115, hull_bvh, margin=0.018)
    c.box("Port cockpit switch box", (ap_x, 2.580, ap_z), (.044, .048, .240), "frame", .004, rotation=(0.0, math.radians(22), 0.0))
    c.rod("Port switch top stay", (ap_x + 0.032, 2.570, ap_z + 0.105), ap_top, .010, "frame", 8)
    c.rod("Port switch sill stay", (ap_x - 0.042, 2.580, ap_z - 0.105), ap_sill, .010, "frame", 8)
    for i_sw in range(4):
        sz_sw = 0.145 + i_sw * 0.062
        sx_sw = ap_x + (sz_sw - ap_z) * math.tan(math.radians(22))
        c.disk("Port switch toggle collar", (sx_sw + 0.023, 2.576, sz_sw), .0070, .006, "steel", 12, (1, 0, 0))
        c.disk("Port switch button red", (sx_sw + 0.026, 2.588, sz_sw - 0.014), .0042, .005, "red", 10, (1, 0, 0))
    c.placard_side("Electrical", ap_x + 0.044, 2.580, 0.275, .086, .086 / 4.4, normal_x=1.0)

    # Hidden unarmed-bomber optical sightline quad (`FighterCockpit.cs` sets Visible=false; 0.00/0.00 mm offset)
    c.pane("ReflectorPane", [
        (PILOT_X - .012, 2.580, PILOT_EYE[2] - .012),
        (PILOT_X + .012, 2.580, PILOT_EYE[2] - .012),
        (PILOT_X + .012, 2.580, PILOT_EYE[2] + .012),
        (PILOT_X - .012, 2.580, PILOT_EYE[2] + .012),
    ], mat_key="glass")

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Split Cockpit: Cantilevered Port Führergerätetafel + Starboard Motorengerätetafel
# ---------------------------------------------------------------------------


def build_panel(c: He111ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. Cantilevered Port-Only Führergerätetafel (`Teil 9A` Abb. 10, X = [-0.545, -0.105] -> open nose center!)
    fw_raw = [(-0.545, 0.245), (-0.105, 0.245), (-0.105, 0.565), (-0.215, 0.598), (-0.475, 0.575), (-0.545, 0.525)]
    fw_outline = [(_clamp_inside_hull(x, PANEL_Y + 0.020, z, hull_bvh, 0.020)[0],
                   _clamp_inside_hull(x, PANEL_Y + 0.020, z, hull_bvh, 0.020)[2]) for x, z in fw_raw]
    c.plate("Fuehrergeraetetafel backing", fw_outline, PANEL_Y, .018, "paint", .004)
    pface = c.mesh("Fuehrergeraetetafel face", [(x, PANEL_Y - .002, z) for x, z in fw_outline],
                   [tuple(range(len(fw_outline)))], "panel")
    if pface.data.polygons[0].normal.y > 0:
        pface.data.flip_normals()
    # Cantilever support struts tying port panel solidly into port sill rail (Inner CanopyLong_16) and Schwenksäule pedestal
    p_sill_raw = Vector(ext["canopy_rings"][0][16]) + Vector((0.014, -0.020, 0.004))
    p_sill = _clamp_inside_hull(p_sill_raw.x, p_sill_raw.y, p_sill_raw.z, hull_bvh, margin=0.018)
    c.rod("Fuehrergeraetetafel port brace", (-0.540, PANEL_Y + .008, 0.420), p_sill, .012, "frame", 10)
    c.rod("Fuehrergeraetetafel pedestal tie", (-0.115, PANEL_Y + .008, 0.255), (-0.045, 2.580, 0.165), .011, "frame", 10)
    c.placard_front("Warning", -0.320, PANEL_Y - .004, 0.575, 0.160, 0.160 / 6.77)

    # Abb. 10 3-Column Port Instrument Matrix (center distance >= dial bezel sum + 8 mm)
    # Left Col: #1 Fahrtmesser, #2 Feingrobhöhenmesser, #3 rectangular Fernkurskreisel drum
    c.instrument("Airspeed", -0.465, BLIND_Y, 0.498, 0.035, "needle", tile="Airspeed")
    c.instrument("Altitude", -0.465, BLIND_Y, 0.398, 0.035, None, tile="Altitude")
    c.face("Altimeter thousands inset", (-0.465, BLIND_Y - .009, 0.384), 0.0110, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.465, BLIND_Y - .0125, 0.384), 0.0100, .0008)
    c.needle("NeedleAltitude", (-0.465, BLIND_Y - .0145, 0.398), 0.031, .0015)
    c.box("Fernkurs drum bezel", (-0.465, BLIND_Y + .002, 0.295), (.080, .014, .080), "black", .004)
    c.placard_front("Fernkurs", -0.465, BLIND_Y - .007, 0.295, 0.066, 0.066)

    # Center Col: #4 Wendehorizont, #5 Führertochterkompass, #6 ElHeight (FuG 101)
    c.instrument("Horizon", -0.320, BLIND_Y, 0.498, 0.041, "horizon", tile="Horizon")
    c.instrument("Direction", -0.320, BLIND_Y, 0.385, 0.041, "card", tile="Direction")
    c.instrument("ElHeight", -0.320, BLIND_Y, 0.290, 0.024, None, tile="ElHeight")
    c.live.append(c.disk("SlipBall", (-0.320, BLIND_Y - .017, 0.482), .0036, .005, "ink", 16))

    # Right Col: #7 Variometer, #8 Zielflug (AFN-2), #9 Notwendezeiger, #10 Kurszeiger + #11/12 KursLamps
    for name, iz, ir, action, tile_k in (
        ("Climb", 0.506, 0.032, "needle", "Climb"),
        ("Zielflug", 0.422, 0.030, None, "Zielflug"),
        ("NotWende", 0.342, 0.027, None, "NotWende"),
        ("Kurszeiger", 0.276, 0.021, None, "Kurszeiger"),
    ):
        c.instrument(name, -0.178, BLIND_Y, iz, ir, action, tile=tile_k)

    # Compact Kurssteuerung warning flags & Fahrwerk lamp bezel cleanly below main panel
    c.box("Kurs warning bezel", (-0.210, PANEL_Y - .010, 0.174), (.115, .020, .044), "black", .003)
    c.placard_front("KursLamps", -0.210, PANEL_Y - .021, 0.185, 0.104, 0.104 / 4.8)
    c.disk("Kurs warning amber", (-0.232, PANEL_Y - .022, 0.164), .0055, .005, "amber", 12)
    c.disk("Kurs warning red", (-0.188, PANEL_Y - .022, 0.164), .0055, .005, "red", 12)
    c.rod("Kurs bezel hang", (-0.210, PANEL_Y - .005, 0.195), (-0.210, PANEL_Y + .005, 0.255), .007, "frame", 8)

    c.box("Fahrwerk lamp bezel", (-0.435, PANEL_Y - .010, 0.174), (.092, .020, .044), "black", .003)
    c.placard_front("Gear", -0.435, PANEL_Y - .021, 0.185, 0.078, 0.078 / 4.18)
    for gx, gnm, gm in ((-0.460, "GearDownLeft", "green"), (-0.435, "GearUp", "red"), (-0.410, "GearDownRight", "green")):
        c.live.append(c.disk(gnm, (gx, PANEL_Y - .022, 0.164), .0052, .005, gm, 12))
    c.rod("Fahrwerk bezel hang", (-0.435, PANEL_Y - .005, 0.195), (-0.435, PANEL_Y + .005, 0.255), .007, "frame", 8)

    # 2. Dedicated Starboard Sidewall Motorengerätetafel (`ref_dl_he111_panel_13.jpg`, il2/02 & 03)
    eng_center = Vector((min(0.600, hull_outer_x(2.58, 0.34, hull_bvh) - 0.145), 2.580, 0.210))
    n_eng = (Vector(PILOT_EYE) - eng_center).normalized()
    eng_rot = n_eng.to_track_quat("-Y", "Z").to_matrix().to_4x4()
    eng_xf = Matrix.Translation(eng_center) @ eng_rot
    eng_board = c.box("Motorengeraetetafel", (0, 0, 0), (.270, .022, .240), "subpanel", .006)
    eng_board.matrix_world = eng_xf
    c.rod("Motorengeraetetafel stay", tuple(eng_center + Vector((0.02, 0.04, 0.0))),
          _clamp_inside_hull(0.84, 2.58, 0.20, hull_bvh, 0.028), .012, "frame", 10)

    # 2x4 Jumo 211F-2 Engine Cluster (with brown OilTemp bezels, green Coolant bezels + Höchst zuläss. cap, + OAT)
    eng_grid = [
        ("RpmLeft", -.082, +.070, .029, None, True),
        ("RpmRight", -.004, +.070, .029, None, True),
        ("Oat", +.076, +.070, .026, None, False),
        ("BoostLeft", -.082, +.002, .029, None, True),
        ("BoostRight", -.004, +.002, .029, None, True),
        ("CoolantLeft", -.082, -.068, .028, "green", True),
        ("CoolantRight", -.004, -.068, .028, "green", True),
        ("OilTempLeft", +.076, +.002, .025, "oxide", True),
        ("OilTempRight", +.076, -.068, .025, "oxide", True),
    ]
    for dname, du, dv, dr, code_k, live_n in eng_grid:
        pos = eng_xf @ Vector((du, -.016, dv))
        c.oriented_dial(dname, pos, PILOT_EYE, dr, dname, code_mat=code_k, tilt_override=eng_rot, with_needle=live_n)
        if code_k == "green":
            cap = c.box(f"{dname} limit cap", (0, 0, 0), (.054, .006, .016), "black", .001)
            cap.matrix_world = eng_xf @ Matrix.Translation((du, -.024, dv + .028))
            c.badge(f"{dname} cap placard", [tuple(eng_xf @ Vector((du + ux * .025, -.028, dv + .028 + uz * .007)))
                                              for ux, uz in ((-1, -1), (1, -1), (1, 1), (-1, 1))], key="CoolantCap")

    # 3. Overhead Starboard-Right Fuel Console (CLEAR of pilot left forward boreline, il2/01)
    oh_ctr = _clamp_inside_hull(0.180, 2.500, 0.700, hull_bvh, margin=0.036)
    sculpted_overhead_console(
        c, "Overhead fuel console", *oh_ctr, .210, .120, .064,
        lambda xx: min(hull_top_z(xx, oh_ctr[1] - 0.040, hull_bvh), hull_top_z(xx, oh_ctr[1] + 0.055, hull_bvh)) - 0.034,
        mat_body="frame", mat_face="black", fastener_mat="zinc",
    )
    c.oriented_dial("Fuel", (oh_ctr[0] - 0.048, oh_ctr[1] - 0.062, oh_ctr[2] + 0.009),
                    PILOT_EYE, 0.020, "Fuel", code_mat="yellow", tilt_override=Matrix.Identity(4))
    c.oriented_dial("CompassRepeater", (oh_ctr[0] + 0.048, oh_ctr[1] - 0.062, oh_ctr[2] + 0.009),
                    PILOT_EYE, 0.020, "Compass", tilt_override=Matrix.Identity(4))
    c.placard_front("FuelSelect", oh_ctr[0], oh_ctr[1] - 0.064, oh_ctr[2] - 0.022, 0.140, 0.140 / 4.4)
    c.disk("Overhead fuel shutoff wheel", (oh_ctr[0] - 0.082, oh_ctr[1] - 0.048, oh_ctr[2] - 0.060), .020, .009, "yellow", 14, (0, 1, 0))
    c.rod("Overhead yellow wheel stem", (oh_ctr[0] - 0.082, oh_ctr[1] - 0.044, oh_ctr[2] - 0.028),
          (oh_ctr[0] - 0.082, oh_ctr[1] - 0.044, oh_ctr[2] - 0.060), .0055, "steel", 8)
    # Canopy emergency jettison handle anchored high overhead onto port roof rail (Inner CanopyLong_11 aft of CanopyBow_1)
    can_ext = ext["canopy_rings"]
    p_rail_mid = Vector(can_ext[2][11]).lerp(Vector(can_ext[3][11]), 0.5)
    in_rail = Vector((-p_rail_mid.x * 0.65, 0.0, 0.25 - p_rail_mid.z * 0.65)).normalized()
    p_oh = _clamp_inside_hull(*(p_rail_mid + in_rail * 0.024), hull_bvh, margin=0.024)
    overhead_latch_assembly(c, "Port canopy jettison", p_oh, tuple(in_rail), (0.0, 1.0, 0.0),
                            mat_base="frame", mat_handle="red", mat_knob="red")


# ---------------------------------------------------------------------------
# Port Jumo 211 Quadrant & Trims, Bugkanzel Lotfe 7C, Kugellafette & FuG 10
# ---------------------------------------------------------------------------


def build_consoles(c: He111ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. Tight Port Sill Quadrant (`X ~ -0.66..-0.54`, clamped cleanly inside narrowed hull)
    qx = -min(0.640, hull_outer_x(2.38, 0.05, hull_bvh) - 0.075)
    gated_quadrant_deck(c, "Port power quadrant", qx, 2.380, 0.050, .110, .340,
                        [("Throttle", qx - .016, .240), ("Prop", qx + .016, .240)],
                        mat_housing="frame", mat_plate="steel", fastener_mat="zinc", height=0.062)
    c.placard_side("Power", qx + .058, 2.380, 0.070, .180, .180 / 3.75, normal_x=1.0)
    c.rod("Port console hanger", (qx - .030, 2.380, 0.030), _clamp_inside_hull(-0.82, 2.38, -0.04, hull_bvh, 0.028), .012, "frame", 10)
    c.rod("Port console downstay", (qx, 2.380, 0.020), (qx + .040, 2.380, FLOOR_Z + 0.02), .011, "frame", 10)

    for lname, ly, kmat, dx_off in (("ThrottleLever", 2.460, "yellow", -.016), ("PropLever", 2.350, "alloy", +.016)):
        ls = len(c.group.objects)
        c.rod(f"{lname} stem", (qx + dx_off, ly, 0.075), (qx + dx_off, ly + .032, 0.215), .0055, "steel", 10)
        c.knob_sculpted(f"{lname} knob", qx + dx_off, ly + .034, 0.224, .016, .016, .014, kmat)
        c.animated_specs.append((lname, list(c.group.objects)[ls:], (qx + dx_off, ly, 0.075), None))

    for cname, cy_l, kmat in (("GearLever", 2.580, "black"), ("FlapLever", 2.150, "amber")):
        ls = len(c.group.objects)
        c.rod(f"{cname} arm", (qx + .028, cy_l, 0.030), (qx + .042, cy_l + .018, 0.145), .005, "steel", 10)
        c.knob_sculpted(f"{cname} grip", qx + .044, cy_l + .020, 0.154, .014, .014, .012, kmat)
        c.animated_specs.append((cname, list(c.group.objects)[ls:], (qx + .028, cy_l, 0.030), None))

    # Port Trim Console + Live Trim Dials
    tr_y = 2.000
    c.box("Port trim pedestal", (qx, tr_y, -0.140), (.110, .280, .140), "frame", .006)
    for wname, wy, wmat, wrad in (("ElevatorTrimWheel", tr_y + .065, "alloy", .068), ("RudderTrimWheel", tr_y - .065, "black", .034)):
        ws = len(c.group.objects)
        c.rod(f"{wname} shaft", (qx + .048, wy, -0.130), (qx + .078, wy, -0.130), .006, "steel", 10)
        knurled_handwheel(c, wname, (qx + .078, wy, -0.130), (1, 0, 0), radius=wrad, rim_r=.006, mat_key=wmat,
                          teeth=24, spokes=4, spoke_mat="alloy", hub_r=.014, hub_len=.012)
        c.animated_specs.append((wname, list(c.group.objects)[ws:], (qx + .078, wy, -0.130), None))

    c.box("Trim dial housing", (qx + .025, 2.200, -0.020), (.124, .120, .054), "black", .004)
    for tname, tdx in (("PitchTrim", -.038), ("RollTrim", .000), ("YawTrim", +.038)):
        rot_t = c.oriented_dial(tname, (qx + .025 + tdx, 2.138, -0.004), PILOT_EYE, 0.012, tname, with_needle=True)
    c.box("Magneto panel box", (qx + .020, 2.660, -0.060), (.090, .160, .085), "black", .004)
    c.placard_side("Magneto", qx + .067, 2.660, -0.042, .135, .135 / 5.27, normal_x=1.0)
    c.box("Bomb switch box", (qx + .020, 1.820, -0.040), (.088, .150, .082), "black", .004)
    c.placard_side("BombSwitch", qx + .066, 1.820, -0.024, .132, .132 / 6.0, normal_x=1.0)

    # 2. Open Glazed Bugkanzel Floor Well: Lotfe 7C Bombsight, Bombardier Mattress & Port Kugellafette
    c.box("Bombardier prone mattress", (0.260, 3.280, FLOOR_Z + 0.045), (.340, .580, .060), "leather", .020, smooth=True)
    c.box("Bombardier chest bolster", (0.260, 3.520, FLOOR_Z + 0.085), (.300, .130, .048), "leather", .018, smooth=True)
    for s in (-1, 1):
        c.rod("Bombardier rail", (0.260 + s * 0.17, 2.75, FLOOR_Z + 0.02), (0.260 + s * 0.17, 3.56, FLOOR_Z + 0.03), .010, "frame", 10)
    lx, ly, lz = 0.240, 3.840, -0.240
    c.rod("Lotfe truss L", (0.10, 3.56, FLOOR_Z + 0.03), (lx - 0.04, ly, lz - 0.08), .011, "frame", 10)
    c.rod("Lotfe truss R", (0.38, 3.56, FLOOR_Z + 0.03), (lx + 0.04, ly, lz - 0.08), .011, "frame", 10)
    c.box("Lotfe 7C head", (lx, ly, lz), (.145, .175, .210), "black", .008)
    c.disk("Lotfe vertical barrel", (lx, ly, lz - .130), .038, .085, "steel", 18, (0, 0, 1))
    c.oriented_dial("LotfeDial", (lx, ly - .092, lz + .022), PILOT_EYE, 0.028, "LotfeDial")
    c.placard_front("Lotfe", lx, ly - .092, lz - .046, 0.108, 0.108 / 4.07)

    # Offset port Bugkanzel Kugellafette ball mount & MG barrel (equatorial gimbal ring welds ball, sleeve & truss)
    kx, ky, kz = -0.200, 4.100, -0.320
    c.knob_sculpted("Kugellafette cradle ball", kx, ky, kz, .088, .088, .088, "steel")
    c.disk("Kugellafette gimbal ring", (kx, ky, kz), .092, .028, "frame", 20, (0, 1, 0))
    c.disk("Kugellafette barrel sleeve", (kx, ky - .088, kz + .010), .024, .040, "black", 14, (0, 1, 0))
    c.rod("Kugellafette gun barrel", (kx, ky - .22, kz + .03), (kx, ky + .22, kz - .05), .016, "frame", 12)
    c.rod("Kugellafette truss L", (kx, ky - .082, kz - .020), (0.09, 3.54, FLOOR_Z + 0.03), .011, "frame", 10)

    # 3. Aft Starboard Bulkhead FuG 10 Radio Rack & O2 Regulator (never clutters forward Bugkanzel wall!)
    ox_r = min(0.56, hull_outer_x(1.06, -0.04, hull_bvh) - 0.060)
    c.box("FuG 10 EK/SK/SL rack", (ox_r - 0.11, AFT_BULKHEAD_Y + .085, -0.020), (.240, .130, .380), "black", .006)
    c.placard_front("Radio", ox_r - 0.11, AFT_BULKHEAD_Y + .154, 0.130, 0.180, 0.180 / 4.6, forward_y=True)
    c.oriented_dial("RadioDial", (ox_r - 0.16, AFT_BULKHEAD_Y + .156, 0.010), PILOT_EYE, 0.036, "RadioDial")
    ox_o2 = hull_outer_x(1.66, -0.08, hull_bvh) - 0.042
    c.box("Hoehenatemgeraet box", (ox_o2 - .022, 1.660, -0.080), (.042, .125, .088), "oxygen_blue", .005)
    c.placard_side("OxygenValve", ox_o2 - .046, 1.660, -0.060, .105, .105 / 3.2, normal_x=-1.0)


# ---------------------------------------------------------------------------
# Shadow Proxies & Entry Point
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: He111ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    rings = []
    for yf in (0.80, 1.30, 1.80, 2.30, 2.74):
        ox_hi = hull_outer_x(yf, 0.16, hull_bvh) - 0.032
        ox_lo = hull_outer_x(yf, FLOOR_Z + 0.04, hull_bvh) - 0.032
        rings.append([(ox_hi, yf, 0.16), (ox_lo, yf, FLOOR_Z + 0.04), (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.16)])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [(-0.54, 0.25), (-0.11, 0.25), (-0.11, 0.57), (-0.54, 0.57)], PANEL_Y + 0.016, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [(-0.70, 0.14), (-0.64, FLOOR_Z), (0.64, FLOOR_Z), (0.70, 0.14), (0.40, 0.72), (-0.40, 0.72)], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="he111_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "he111_h16_cockpit_atlas.png")
        subprocess.run(["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path], check=True)
        surface_maps = {
            k: (str(tmp_dir / f"{k}_alb.png"), str(tmp_dir / f"{k}_nrm.png"), str(tmp_dir / f"{k}_orm.png"))
            for k in ("crinkle", "metal", "rlm02", "leather", "rubber")
        }
        c = He111ShowcaseCockpit(atlas_path, surface_maps)
        build_cabin(c, ext)
        build_canopy(c, ext)
        build_panel(c, ext)
        build_consoles(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output, ext)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_he111_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/he111-h16/model/he111-h16_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/he111-h16/model/he111-h16_cockpit.glb"))
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    build_all(args.output, args.exterior, args.atlas)
