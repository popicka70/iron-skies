"""Build the showcase Messerschmitt Bf 110 G-4/R6 Zerstörer / Nachtjäger cockpit (W.Nr. 730301).

Fitted directly to `bf110-g4_lod0.glb` exterior BVHs (`ExteriorStatic`: airframe,
greenhouse glass, canopy frames) so the tandem pilot station — curved RLM 66
sidewalls, RLM 02 floor pan & structural pockets, forward anti-glare coaming,
canopy sill fairing skirts, angular multi-pane greenhouse framing, and aft
tandem partition / pilot armour bulkhead — seals cleanly with zero exterior skin
penetration and zero floating parts while preserving every live node and material
contract expected by `FighterCockpit.cs` (`Fit.Bf110`).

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

# Support --gen-maps-dir under system python3 (Pillow + numpy) before importing bpy.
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
        corrugated_hose,
        padded_roll,
    )
    from build_me262_cockpit import (  # noqa: E402
        TIER2_BEZEL_CODE,
        hinged_sun_filter,
        node_gusset,
        rivet_polyline,
        tier2_instrument,
    )


# ---------------------------------------------------------------------------
# Authoritative Messerschmitt Bf 110 G-4/R6 Cockpit Coordinates (Blender Frame)
# +X starboard, +Y nose/forward, +Z up. Origin at CoG.
# ---------------------------------------------------------------------------

PILOT_EYE = (0.0, 1.040, 0.905)
FLOOR_Z = 0.040
PANEL_Y = 1.640
BLIND_Y = 1.620
AFT_BULKHEAD_Y = 0.440
FWD_NOSE_Y = 2.135


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Luftwaffe Twin DB 605B Dial & Placard Atlas (6x6 = 36 tiles)
# Calibrated 1:1 to FighterCockpit.cs Fit.Bf110 sweeps (km/h, m, m/s, U/min, ata).
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 340
ATLAS_COLS = 6
CARD_AUDIT_ID = "bf110-g4"
ART_PX = 512

# Exact SpeedMarks & SpeedAngles from FighterCockpit.cs
GER_SPEED_MARKS = (100, 150, 200, 300, 400, 500, 600, 700, 750)
GER_SPEED_ANGLES = (-144, -132, -110, -60, -8, 44, 94, 132, 150)

# Exact ClimbMarks & ClimbAngles from FighterCockpit.cs (m/s)
GER_CLIMB_MARKS = (30, 20, 10, 5, 0, 5, 10, 20, 30)
GER_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# (title, unit, marks, angles_cw_from_12, minor_divisions)
BF110_DIALS: dict[str, tuple] = {
    "Airspeed": ("FAHRT", "km/h", GER_SPEED_MARKS, GER_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("STEIGT/SINKT", "m/s", GER_CLIMB_MARKS, GER_CLIMB_ANGLES, 2),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("TOCHTERKOMPASS", "FÜHRER", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "TurnSlip": ("WENDEZEIGER", "L             R", (), (), 1),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    # FighterCockpit.cs Fit.Bf110: Linear(rpm, 500, 3500, -135, 135)
    "RpmLeft": ("DREHZAHL L", "U/min ×100", (5, 10, 15, 20, 25, 30, 35), tuple(range(-135, 136, 45)), 5),
    "RpmRight": ("DREHZAHL R", "U/min ×100", (5, 10, 15, 20, 25, 30, 35), tuple(range(-135, 136, 45)), 5),
    # FighterCockpit.cs Fit.Bf110: Linear(ata, 0.6, 1.8, -135, 135)
    "BoostLeft": ("LADEDRUCK L", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"),
                  tuple(range(-135, 136, 45)), 4),
    "BoostRight": ("LADEDRUCK R", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"),
                   tuple(range(-135, 136, 45)), 4),
    # FighterCockpit.cs Fit.Bf110: Linear(coolantC, 40, 140, -135, 135)
    "CoolantLeft": ("KÜHLSTOFF L", "°C", (40, 60, 80, 100, 120, 140), tuple(range(-135, 136, 54)), 4),
    "CoolantRight": ("KÜHLSTOFF R", "°C", (40, 60, 80, 100, 120, 140), tuple(range(-135, 136, 54)), 4),
    # FighterCockpit.cs Fit.Bf110: Linear(oilC, 0, 120, -135, 135)
    "OilTempLeft": ("SCHMIERST. L", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "OilTempRight": ("SCHMIERST. R", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "Fuel": ("KRAFTSTOFF", "Liter ×100", (0, 2, 4, 6, 8, 10, 12), tuple(range(-135, 136, 45)), 4),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "PitchTrim": ("HÖHENTRIMM", "KOPF / SCHW", ("K", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("QUERTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("SEITENTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
}

BF110_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(110, 150, (202, 46, 36))],
    "RpmLeft": [(-25, 45, (64, 156, 74)), (45, 76, (210, 166, 52)), (76, 135, (202, 46, 36))],
    "RpmRight": [(-25, 45, (64, 156, 74)), (45, 76, (210, 166, 52)), (76, 135, (202, 46, 36))],
    "BoostLeft": [(-45, 45, (64, 156, 74)), (45, 90, (210, 166, 52)), (90, 135, (202, 46, 36))],
    "BoostRight": [(-45, 45, (64, 156, 74)), (45, 90, (210, 166, 52)), (90, 135, (202, 46, 36))],
    "CoolantLeft": [(-27, 48, (64, 156, 74)), (48, 81, (210, 166, 52)), (81, 135, (202, 46, 36))],
    "CoolantRight": [(-27, 48, (64, 156, 74)), (48, 81, (210, 166, 52)), (81, 135, (202, 46, 36))],
    "OilTempLeft": [(68, 95, (210, 166, 52)), (95, 135, (202, 46, 36))],
    "OilTempRight": [(68, 95, (210, 166, 52)), (95, 135, (202, 46, 36))],
    "Fuel": [(-135, -88, (202, 46, 36))],
    "Oxygen": [(-135, -80, (202, 46, 36)), (-45, 135, (56, 138, 188))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234",
    "Altitude": "Fl.22320",
    "Climb": "Fl.22382",
    "RpmLeft": "Fl.22266",
    "RpmRight": "Fl.22266",
    "BoostLeft": "Fl.22371",
    "BoostRight": "Fl.22371",
    "CoolantLeft": "Fl.20342",
    "CoolantRight": "Fl.20342",
    "OilTempLeft": "Fl.20345",
    "OilTempRight": "Fl.20345",
    "Fuel": "Fl.20723",
    "Oxygen": "Fl.30420",
}

# Authentic Messerschmitt Bf 110 G-4/R6 German stencils (zero swastikas): (line1, line2, aspect, style)
BF110_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Szkk": ("SZKK 4  —  SCHUSSZÄHLER", "2× MK 108 (30 mm)  ·  2× MG 151/20", 6.82, "dark"),
    "CounterMK": ("1 3 5", "MK 108", 2.86, "counter"),
    "CounterMG": ("3 5 0", "MG 151", 2.86, "counter"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 3.8, "dark"),
    "Sight": ("REVI 16 B", "Fl. 52955", 2.9, "dark"),
    "Power": ("DB 605 B LEISTUNGSHEBEL", "GAS  ·  DREHZAHL  ·  KÜHLER", 4.0, "dark"),
    "Trim": ("HÖHEN- / SEITENTRIMM", "KOPF · SCHWANZ · L/R", 4.54, "dark"),
    "Flap": ("LANDEKLAPPEN / FAHRWERK", "EIN  ·  START  ·  AUS", 3.36, "dark"),
    "Electrical": ("BORDNETZ — SELBSTSCHALTER", "ANLASSER · WAFFEN · FUNK · LICHT", 3.73, "dark"),
    "Radio": ("FuG 16 ZY  /  FuG 220 SN-2", "LICHTENSTEIN NACHTJAGD", 4.6, "dark"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF  AUF / ZU", 3.2, "blue"),
    "Magneto": ("ZÜNDUNG L / R", "0 · M1 · M2 · M1+2", 5, "dark"),
    "Warning": ("ACHTUNG — Vmax 660 km/h", "2× DB 605 B  ·  MAX 1.42 ata", 5, "yellow"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(BF110_DIALS)}
ATLAS_SLOTS["RadarScope"] = len(ATLAS_SLOTS)
ATLAS_SLOTS.update({k: i for i, k in enumerate(BF110_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, len(ATLAS_SLOTS)


def _load_pil_font(size: int):
    from cockpit_card_audit import load_font

    return load_font(size)


def _draw_radial_bezel_shadow(tile, c: float) -> None:
    px = tile.load()
    inv_c = 1.0 / c
    for yy in range(ART_PX):
        dy = (yy - c) * inv_c
        dy2 = dy * dy
        for xx in range(ART_PX):
            dx = (xx - c) * inv_c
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
            r0, g0, b0 = px[xx, yy]
            px[xx, yy] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_bf110_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Luftwaffe Bf 110 G-4 Twin DB 605B dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 26))
    fonts = {s: _load_pil_font(s) for s in (14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(BF110_DIALS.items()):
        rng = random.Random(idx * 131 + 1104)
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
                tpx[xx, yy] = (max(12, v - 1), max(14, v), max(16, v + 2))

        draw = ImageDraw.Draw(tile)
        ink = (236, 230, 186)
        muted = (166, 164, 140)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 60), width=2)

        for a0, a1, col in BF110_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                fsize = 32 if len(marks) <= 7 else (26 if len(marks) <= 10 else 24)
                draw.text(dial_pt(angle, 154), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 198 if is_half else 207
                        draw.line((dial_pt(sub, 223), dial_pt(sub, r_in)),
                                  fill=ink if is_half else muted, width=4 if is_half else 3)

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "TurnSlip"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 50, 54), outline=(82, 86, 90), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label and name not in {"TurnSlip", "Clock"}:
            f_lbl = fonts[22 if len(label) > 12 else (26 if len(label) > 9 else 30)]
            draw.text((c, 194 if name in {"PitchTrim", "RollTrim", "YawTrim"} else 188),
                      label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name not in {"TurnSlip", "Clock"}:
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in FL_CODES:
            draw.text((c, 392), FL_CODES[name], font=fonts[16], fill=(118, 122, 116), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 192
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "TurnSlip":
            draw.arc((88, 168, 424, 372), 38, 142, fill=(64, 68, 70), width=20)
            draw.arc((88, 168, 424, 372), 39, 141, fill=muted, width=7)
            for xx in (214, 298):
                draw.line((xx, 332, xx, 376), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                r_in = 190 if ang in (-45, 0, 45) else 204
                draw.line((dial_pt(ang, 222), dial_pt(ang, r_in)), fill=ink, width=5)
            draw.text((c - 104, 128), "L", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c + 104, 128), "R", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c, 226), "WENDEZEIGER", font=fonts[24], fill=ink, anchor="mm")
            draw.line((c, c + 36, c, 94), fill=ink, width=10)
            draw.ellipse((c - 18, c - 18, c + 18, c + 18), fill=(36, 38, 40), outline=ink, width=4)

        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(34, 38, 42), outline=muted, width=5)
            draw.line((c, 160, c, 194), fill=ink, width=6)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 74), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 114, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8,
                                   fill=(36, 40, 42), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name in {"Fuel", "Oxygen", "Clock"}:
            if name == "Clock":
                draw.text((c, 168), "Bo-Uk 1", font=fonts[20], fill=muted, anchor="mm")
                draw.ellipse((c - 52, c + 44, c + 52, c + 148), outline=muted, width=3)
                draw.line((c, c + 96, c + 22, c + 70), fill=ink, width=4)
                for ang_c, rad_c, wid_c in ((300.0, 126, 10), (60.0, 174, 7)):
                    x1, y1 = dial_pt(ang_c, rad_c)
                    x0, y0 = dial_pt(ang_c + 180, 28)
                    draw.line((x0, y0, x1, y1), fill=ink, width=wid_c)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
            else:
                ang_park = 64.0 if name == "Fuel" else 52.0
                px1, py1 = dial_pt(ang_park, 174)
                px0, py0 = dial_pt(ang_park + 180, 36)
                draw.line((px0, py0, px1, py1), fill=ink, width=8)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    # FuG 220 Lichtenstein SN-2 Nachtjäger CRT repeater display (dark green phosphor + range scale)
    crt = Image.new("RGB", (ART_PX, ART_PX), (14, 24, 18))
    cd = ImageDraw.Draw(crt)
    cd.ellipse((24, 24, ART_PX - 24, ART_PX - 24), fill=(18, 36, 24), outline=(54, 88, 62), width=6)
    # Central vertical range timebase trace + distance ticks (0.5 .. 4.0 km)
    cd.line((c, 58, c, ART_PX - 58), fill=(102, 224, 118), width=5)
    for k, km in enumerate((4, 3, 2, 1)):
        yy = 96 + k * 84
        cd.line((c - 44, yy, c + 44, yy), fill=(62, 134, 76), width=3)
        cd.text((c + 72, yy), f"{km} km", font=fonts[18], fill=(116, 198, 128), anchor="mm")
    # Classic SN-2 symmetrical target echo blips + ground return grass at base
    cd.polygon([(c, 224), (c - 64, 236), (c, 248)], fill=(128, 248, 138))
    cd.polygon([(c, 224), (c + 52, 236), (c, 248)], fill=(128, 248, 138))
    for k in range(5):
        gy = 382 + k * 14
        w_g = 28 + (k % 3) * 18
        cd.line((c - w_g, gy, c + w_g, gy), fill=(86, 188, 96), width=3)
    cd.text((c, 456), "FuG 220 SN-2", font=fonts[18], fill=(138, 206, 148), anchor="mm")
    _draw_radial_bezel_shadow(crt, c)
    paste_tile(ATLAS_SLOTS["RadarScope"], crt)

    # Render placards in true aspect ratio for crisp un-squashed German stencils
    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in BF110_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        if style == "counter":
            strip = Image.new("RGB", (w_px, h_px), (20, 22, 24))
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((12, 12, w_px - 12, h_px - 12), radius=14,
                                fill=(18, 20, 22), outline=(120, 124, 128), width=5)
            d.text((w_px * 0.5, h_px * 0.40), l1, font=_load_pil_font(int(h_px * 0.42)),
                   fill=(238, 236, 220), anchor="mm")
            d.text((w_px * 0.5, h_px * 0.80), l2, font=_load_pil_font(int(h_px * 0.18)),
                   fill=(166, 168, 162), anchor="mm")
        else:
            bg_map = {
                "dark": (28, 31, 34),
                "red": (118, 26, 22),
                "yellow": (152, 114, 26),
                "blue": (32, 66, 94),
            }
            fg_map = {
                "dark": ((234, 230, 210), (180, 182, 174), (144, 148, 152)),
                "red": ((244, 238, 226), (224, 204, 194), (218, 198, 188)),
                "yellow": ((22, 22, 20), (42, 38, 24), (60, 52, 30)),
                "blue": ((236, 240, 244), (192, 212, 228), (168, 194, 214)),
            }
            bg = bg_map[style]
            fg1, fg2, brd = fg_map[style]
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
            for rx0, ry0 in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
                d.ellipse((rx0 - 7, ry0 - 7, rx0 + 7, ry0 + 7), fill=brd, outline=(18, 20, 22), width=2)

            def _fit_font(text: str, start_px: int, max_w: float):
                sz = start_px
                while sz > 12:
                    f = _load_pil_font(sz)
                    bbox = d.textbbox((0, 0), text, font=f)
                    if (bbox[2] - bbox[0]) <= max_w:
                        return f
                    sz -= 2
                return _load_pil_font(12)

            f1 = _fit_font(l1, max(18, int(h_px * 0.30)), w_px - 96)
            f2 = _fit_font(l2, max(14, int(h_px * 0.21)), w_px - 96)
            d.text((w_px * 0.5, h_px * 0.34), l1, font=f1, fill=fg1, anchor="mm")
            d.line((44, h_px * 0.56, w_px - 44, h_px * 0.56), fill=brd, width=2)
            d.text((w_px * 0.5, h_px * 0.76), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 procedural RLM 66, RLM 02, brushed steel, leather & ribbed rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1944110)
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

    yy, _ = np.mgrid[0:n, 0:n]

    # 1. RLM 66 Schwarzgrau Matte Crinkle-Enamel Instrument Fascia
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(46 + crinkle_h * 22, 24, 72)
    crinkle_albedo[..., 1] = np.clip(51 + crinkle_h * 22, 28, 76)
    crinkle_albedo[..., 2] = np.clip(55 + crinkle_h * 24, 32, 82)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(176 + crinkle_h * 30, 132, 226)
    crinkle_orm[..., 2] = 18

    # 2. RLM 66 Schwarzgrau Sprayed Matte Enamel Sheet Metal (tub/sidewalls)
    metal_h = 0.25 * _tile_noise(128) + 0.45 * _tile_noise(32) + 0.30 * _tile_noise(12)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(50 + metal_h * 18, 30, 74)
    metal_albedo[..., 1] = np.clip(55 + metal_h * 18, 34, 78)
    metal_albedo[..., 2] = np.clip(60 + metal_h * 20, 38, 84)
    metal_nrm = _height_to_normal(metal_h, 1.35)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(148 + metal_h * 28, 110, 196)
    metal_orm[..., 2] = 36

    # 3. RLM 66 Satin Painted Canopy Framing & Structural Alloy
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(58 + frame_h * 20, 36, 86)
    frame_albedo[..., 1] = np.clip(63 + frame_h * 20, 40, 90)
    frame_albedo[..., 2] = np.clip(69 + frame_h * 22, 44, 96)
    frame_nrm = _height_to_normal(frame_h, 1.15)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(116 + frame_h * 26, 84, 165)
    frame_orm[..., 2] = 68

    # 4. RLM 02 Grau Structural Primer (floor pan, footwell pockets, ribs)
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

    # 5. Brushed Steel / Machined Alloy Linkage
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    steel_h = 0.55 * streak + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    steel_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    steel_albedo[..., 0] = np.clip(126 + steel_h * 34, 76, 174)
    steel_albedo[..., 1] = np.clip(128 + steel_h * 34, 78, 176)
    steel_albedo[..., 2] = np.clip(125 + steel_h * 34, 74, 172)
    steel_nrm = _height_to_normal(steel_h, 1.8)
    steel_orm = np.zeros((n, n, 3), dtype=np.uint8)
    steel_orm[..., 0] = 255
    steel_orm[..., 1] = np.clip(92 + steel_h * 34, 58, 146)
    steel_orm[..., 2] = 208

    # 6. Dark Pebbled Leather (headrest, seat cushion, coaming brow, Revi crash pad)
    leather_h = 0.55 * _tile_noise(128) + 0.30 * _tile_noise(48) + 0.15 * _tile_noise(16)
    leather_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    leather_albedo[..., 0] = np.clip(48 + leather_h * 18, 26, 72)
    leather_albedo[..., 1] = np.clip(36 + leather_h * 14, 18, 56)
    leather_albedo[..., 2] = np.clip(28 + leather_h * 12, 14, 46)
    leather_nrm = _height_to_normal(leather_h, 2.5)
    leather_orm = np.zeros((n, n, 3), dtype=np.uint8)
    leather_orm[..., 0] = 255
    leather_orm[..., 1] = np.clip(182 + leather_h * 28, 142, 224)
    leather_orm[..., 2] = 6

    # 7. Ribbed Vulcanized Dark Rubber (bellows boot, heel mat, seals, corrugated oxygen hose)
    rib = 0.40 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.40 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rub_albedo[..., 0] = np.clip(31 + rub_h * 11, 16, 48)
    rub_albedo[..., 1] = np.clip(33 + rub_h * 11, 18, 50)
    rub_albedo[..., 2] = np.clip(32 + rub_h * 11, 18, 49)
    rub_nrm = _height_to_normal(rub_h, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(210 - rub_h * 20, 174, 242)
    rub_orm[..., 2] = 6

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("rlm02", rlm02_albedo, rlm02_nrm, rlm02_orm),
        ("steel", steel_albedo, steel_nrm, steel_orm),
        ("leather", leather_albedo, leather_nrm, leather_orm),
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
# Exterior LOD0 BVH & Exact Greenhouse Ring Extraction (`ExteriorStatic`)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import bf110-g4_lod0.glb once to extract airframe, glass, and full hull BVHs + exact canopy rings."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    obj = bpy.data.objects.get("ExteriorStatic")
    if obj is None or obj.type != "MESH":
        raise RuntimeError(f"{exterior_path} is missing ExteriorStatic mesh")

    obj.data.calc_loop_triangles()
    mw = obj.matrix_world
    mats = [m.name if m else "" for m in obj.data.materials]
    wverts = [mw @ v.co for v in obj.data.vertices]

    def bvh_for(mat_names: set[str] | None) -> BVHTree:
        tris = []
        for t in obj.data.loop_triangles:
            m = mats[obj.data.polygons[t.polygon_index].material_index]
            if mat_names is None or m in mat_names:
                tris.append((t.vertices[0], t.vertices[1], t.vertices[2]))
        return BVHTree.FromPolygons(wverts, tris, all_triangles=True)

    # Extract exact exterior glass cross-section rings in the pilot station Y in [0.42, 2.15]
    glass_idx = mats.index("glass")
    by_y: dict[float, list[tuple[float, float, float]]] = {}
    seen: dict[float, set[tuple[int, int]]] = {}
    for p in obj.data.polygons:
        if p.material_index != glass_idx:
            continue
        for vi in p.vertices:
            v = wverts[vi]
            yk = round(v.y, 3)
            if not (0.41 <= yk <= 2.16):
                continue
            key_xz = (int(round(v.x * 10000)), int(round(v.z * 10000)))
            s = seen.setdefault(yk, set())
            if key_xz not in s:
                s.add(key_xz)
                by_y.setdefault(yk, []).append((float(v.x), float(v.y), float(v.z)))

    # Order each ring starboard (+X) -> crown -> port (-X) and enforce exact left/right symmetry
    glass_rings: list[list[tuple[float, float, float]]] = []
    for yk in sorted(by_y.keys(), reverse=True):
        pts = by_y[yk]
        if len(pts) < 11:
            continue
        z_min = min(p[2] for p in pts)
        pts.sort(key=lambda p: math.atan2(p[2] - (z_min - 0.05), p[0]))
        n = len(pts)
        sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * n
        half = n // 2
        y_avg = sum(p[1] for p in pts) / n
        for i in range(half):
            a, b = pts[i], pts[n - 1 - i]
            x = 0.5 * (abs(a[0]) + abs(b[0]))
            z = 0.5 * (a[2] + b[2])
            sym[i] = (x, y_avg, z)
            sym[n - 1 - i] = (-x, y_avg, z)
        sym[half] = (0.0, y_avg, pts[half][2])
        glass_rings.append(sym)

    return {
        "air_bvh": bvh_for({"airframe"}),
        "glass_bvh": bvh_for({"glass"}),
        "hull_bvh": bvh_for(None),
        "glass_rings": glass_rings,
    }


def fuselage_outer_x(y: float, z: float, air_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of the Bf 110 fuselage at (y, z), ignoring wing carry-through."""
    # Analytic egg-section cross-check from build_bf110.py + outward ray from outside wing root
    # Above wing (z > 0.58) or below wing (z < 0.05) inward ray from x=0.72 hits fuselage cleanly.
    if z > 0.60 or z < 0.02 or y > 1.85:
        hit, _, _, _ = air_bvh.ray_cast(Vector((0.72, y, z)), Vector((-1.0, 0.0, 0.0)), 0.70)
        if hit is not None and 0.16 < abs(hit.x) < 0.56:
            return abs(hit.x)
    # In the wing-root band (0.02 <= z <= 0.60, y <= 1.85), cast outward from x=0.05 if no wing hit,
    # or interpolate smoothly between z=0.00 and z=0.62 measurements.
    h_lo, _, _, _ = air_bvh.ray_cast(Vector((0.72, y, 0.00)), Vector((-1.0, 0.0, 0.0)), 0.70)
    h_hi, _, _, _ = air_bvh.ray_cast(Vector((0.72, y, 0.62)), Vector((-1.0, 0.0, 0.0)), 0.70)
    x_lo = abs(h_lo.x) if (h_lo is not None and 0.16 < abs(h_lo.x) < 0.56) else 0.49
    x_hi = abs(h_hi.x) if (h_hi is not None and 0.16 < abs(h_hi.x) < 0.56) else 0.42
    # Egg section bulges slightly at mid-height z ~ 0.18
    t = max(0.0, min(1.0, (z - 0.00) / 0.62))
    bulge = 0.025 * math.sin(math.pi * t)
    return x_lo * (1.0 - t) + x_hi * t + bulge


def fuselage_top_z(y: float, air_bvh: BVHTree) -> float:
    """Measure exact exterior fuselage top Z at centerline (x=0, y)."""
    hit, _, _, _ = air_bvh.ray_cast(Vector((0.0, y, 1.5)), Vector((0.0, 0.0, -1.0)), 1.6)
    if hit is not None and hit.z > 0.35:
        return float(hit.z)
    return 0.74


def canopy_sill_at(y: float, glass_rings: list[list[tuple[float, float, float]]]) -> tuple[float, float]:
    """Interpolate exterior canopy bottom sill (x > 0, z) along extracted glass_rings."""
    pts = [(r[0][1], abs(r[0][0]), r[0][2]) for r in glass_rings]
    # pts is descending in Y: 2.143 -> 0.424
    if y >= pts[0][0]:
        return pts[0][1], pts[0][2]
    if y <= pts[-1][0]:
        return pts[-1][1], pts[-1][2]
    for (y0, x0, z0), (y1, x1, z1) in zip(pts, pts[1:]):
        if y0 >= y >= y1:
            t = (y0 - y) / max(1e-6, y0 - y1)
            return x0 * (1.0 - t) + x1 * t, z0 * (1.0 - t) + z1 * t
    return 0.420, 0.720


def _clamp_inside_skin(
    x: float,
    y: float,
    z: float,
    air_bvh: BVHTree,
    margin: float = 0.014,
) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = fuselage_outer_x(y, z, air_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Bf 110 G-4/R6 Cockpit Builder Context
# ---------------------------------------------------------------------------


class Bf110ShowcaseCockpit:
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
        steel_alb, steel_nrm, steel_orm = surface_maps["steel"]
        leather_alb, leather_nrm, leather_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names avoid SpitfireCockpit.SetFinishes legacy overrides so Godot
        # preserves our procedural RLM 66 / RLM 02 / steel / leather / rubber PBR maps,
        # while matching cockpit_geometry.toml globs (*Frame*, *Crackle*, *Blind*).
        panel_mat = image_material("Bf110PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("Bf110BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        tub_mat = image_material("Bf110Rlm66Tub", metal_alb, metal_nrm, uv_scale=2.4, orm_path=metal_orm)
        frame_mat = image_material("Bf110Rlm66Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        rlm02_mat = image_material("Bf110Rlm02Primer", rlm02_alb, rlm02_nrm, uv_scale=2.6, orm_path=rlm02_orm)
        steel_mat = image_material("Bf110Steel", steel_alb, steel_nrm, uv_scale=4.0, orm_path=steel_orm)
        leather_mat = image_material("Bf110Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("Bf110Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "flange": material("Bf110Rlm66Flange", (.030, .034, .038), .44, .26),
            "rlm02": rlm02_mat,
            "black": material("Bf110Bakelite", (.020, .019, .018), .36, .03),
            "steel": steel_mat,
            "alloy": material("Bf110Alloy", (.44, .46, .44), .30, .86),
            "zinc": material("Bf110Fasteners", (.27, .28, .26), .40, .68),
            "brass": material("Bf110Brass", (.40, .25, .078), .35, .84),
            "copper": material("Bf110Copper", (.44, .19, .09), .38, .80),
            "oxide": material("Bf110BrownPrimer", (.155, .065, .042), .54, .22),
            "red": material("Bf110Red", (.44, .036, .022), .40, .05),
            "yellow": material("Bf110Yellow", (.74, .46, .030), .44, .02),
            "green": material("Bf110GreenLamp", (.065, .210, .088), .32, .04),
            "blue": material("Bf110SlateBlue", (.048, .090, .125), .46, .18),
            "optic": material("Bf110BlueOptic", (.048, .092, .145), .16, .24),
            "leather": leather_mat,
            "webbing": material("Bf110Webbing", (.29, .24, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("Bf110Needle", (.84, .80, .60), .50, .04),
            "armour_edge": material("Bf110ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("Bf110ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("Bf110SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Bf110DialAtlas", atlas_path, roughness=.64, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "sun_filter", "armour_edge", "refl_edge", "dial"}:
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
        spec = BF110_PLACARDS.get(slot_key)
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

    def screw(self, p, r: float = .0032, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0022, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0012
        self.rod("Recessed slot", center - along * r * .60, center + along * r * .60, .00040, "black", 4)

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
        self.box(f"{key} backing", (x, y + .0024, z), (w + .004, .0035, h + .004), "steel", .0008,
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

    def placard_side(self, key: str, x: float, y: float, z: float, w_y: float, h_z: float, normal_x: float):
        """Vertical sidewall stencil plate oriented left-to-right for the seated pilot."""
        self.box(f"{key} backing", (x - normal_x * .0022, y, z), (.0035, w_y + .004, h_z + .004), "steel", .0008)
        hy, hz = w_y * 0.5, h_z * 0.5
        if normal_x > 0:
            # Port wall facing +X (pilot looking left sees -Y on left, +Y on right)
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            # Starboard wall facing -X (pilot looking right sees +Y on left, -Y on right)
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(key, pts)

    def placard_console(self, key: str, x: float, y: float, z: float, len_y: float, depth_x: float, side: int):
        """Horizontal console placard oriented left-to-right for the seated pilot."""
        self.box(f"{key} backing", (x, y, z - .0022), (depth_x + .004, len_y + .004, .0035), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        if side < 0:
            pts = [(x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z), (x - hx, y - hy, z)]
        elif side > 0:
            pts = [(x - hx, y + hy, z), (x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z)]
        else:
            # side=0: text reads across the aircraft (+X), top forward (+Y)
            pts = [(x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z)]
        return self.badge(key, pts)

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
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vi = obj.data.loops[li].vertex_index
                vx, _, vz = obj.data.vertices[vi].co
                u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
                uv[li].uv = self.uv(tile, u, v) if tile else (u, v)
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
        n_u, n_v = 18, 9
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

    def instrument(
        self,
        name: str,
        x: float,
        y: float,
        z: float,
        r: float,
        action: str | None = None,
        tile: str | None = None,
        flange_mat: str = "frame",
    ):
        tier2_instrument(self, name, x, y, z, r, action, tile, flange_mat, .94,
                         TIER2_BEZEL_CODE.get(name), flange_frac=2.08, screw_r=.0020)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Bf110DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "Bf110DialAtlas") -> None:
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
                ao = 1.0 if is_dial else max(0.46, min(1.0, uv2_data[li].uv[0] * 1.06))
                base = li * 4
                rgba[base] = ao
                rgba[base + 1] = ao
                rgba[base + 2] = ao
                rgba[base + 3] = 1.0
        col_attr.data.foreach_set("color", rgba)

    def verify_against_exterior(self, ext: dict) -> None:
        """Audit zero exterior skin penetration and exact pilot sightline before export."""
        air_bvh = ext["air_bvh"]
        glass_bvh = ext["glass_bvh"]
        glass_rings = ext["glass_rings"]

        refl = bpy.data.objects.get("ReflectorPane")
        if refl is not None:
            pts = [refl.matrix_world @ v.co for v in refl.data.vertices]
            ctr = sum(pts, Vector((0, 0, 0))) / len(pts)
            lat_mm = abs(ctr.x - PILOT_EYE[0]) * 1000.0
            ver_mm = abs(ctr.z - PILOT_EYE[2]) * 1000.0
            print(f"ReflectorPane sightline offset: lateral={lat_mm:.2f} mm, vertical={ver_mm:.2f} mm")

        penetrations = 0
        max_pen_mm = 0.0
        worst_name = ""
        by_obj: dict[str, tuple[int, float, str]] = {}
        for obj in self.group.objects:
            if obj.type != "MESH":
                continue
            nm = obj.name
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "ArmourEdge", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                _, sill_z = canopy_sill_at(p.y, glass_rings)
                if p.z > sill_z - 0.005:
                    continue
                ox = fuselage_outer_x(p.y, p.z, air_bvh)
                if abs(p.x) > ox + 0.001:
                    pen_mm = (abs(p.x) - ox) * 1000.0
                    penetrations += 1
                    prev = by_obj.get(nm, (0, 0.0, ""))
                    info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) > ox={ox:.3f}"
                    by_obj[nm] = (prev[0] + 1, max(prev[1], pen_mm), info if pen_mm >= prev[1] else prev[2])
                    if pen_mm > max_pen_mm:
                        max_pen_mm = pen_mm
                        worst_name = f"{nm} @ {info}"
        if by_obj:
            for onm, (cnt, pmm, info) in sorted(by_obj.items(), key=lambda kv: -kv[1][1]):
                print(f"  PENETRATION {onm}: {cnt} verts, max={pmm:.2f} mm @ {info}")
        print(f"Exterior skin penetration audit: {penetrations} vertices (max={max_pen_mm:.2f} mm {worst_name})")
        if penetrations > 0:
            raise RuntimeError(f"Exterior skin penetration detected: {penetrations} verts, worst: {worst_name}")

        eye_v = Vector(PILOT_EYE)
        _, _, _, dist = glass_bvh.find_nearest(eye_v)
        print(f"Pilot eye nearest canopy glazing: {dist * 1000.0:.2f} mm")

    def export(self, output: Path, ext: dict) -> None:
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

        self.verify_against_exterior(ext)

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
        print(f"Bf 110 G-4/R6 cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Watertight RLM 66/02 Pilot Cabin Tub, Bulkheads, Seat, KG 13B & Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: Bf110ShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    glass_rings = ext["glass_rings"]

    # Watertight curved RLM 66 tub spanning Y = 0.43 (aft tandem partition) to Y = 2.13 (nose firewall)
    # Inset strictly 16-20 mm inside ExteriorStatic airframe skin -> zero exterior penetration!
    ys = [AFT_BULKHEAD_Y - 0.015 + i * (FWD_NOSE_Y - (AFT_BULKHEAD_Y - 0.015)) / 24 for i in range(25)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        sx, sz = canopy_sill_at(y, glass_rings)
        z_top = sz - 0.008
        z_levels = [FLOOR_Z - 0.03, FLOOR_Z + 0.04, 0.22, 0.38, 0.54, min(0.64, z_top - 0.035), z_top]
        inset = 0.018
        pts = [(0.0, y, FLOOR_Z - 0.04)]
        for z in z_levels:
            # The 2026-12-10 exterior has a sill ledge: the skin half-width drops by >20 mm
            # within a few mm of z below the canopy rail. Sample a +-15 mm window and keep
            # the narrowest so the 6 mm solidified shell never crosses the ledge.
            ox = min(fuselage_outer_x(y, z + dz, air_bvh) for dz in (-0.015, -0.0075, 0.0, 0.0075))
            x_lim = min(ox - inset, sx - 0.014 if z >= z_top - 0.02 else ox - inset)
            pts.append(_clamp_inside_skin(max(0.14, x_lim), y, z, air_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Pilot cockpit tub shell", rings, "paint", thickness=0.006, smooth=True)

    # Forward nose/armament firewall sealing Y = 2.125
    fwd_ring = rings[-1]
    c.plate("Forward firewall bulkhead", [(p[0] * 0.96, p[2] - 0.004) for p in fwd_ring],
            FWD_NOSE_Y - 0.015, .018, "rlm02", .003)

    # Aft tandem crew partition & pilot armour bulkhead at Y = 0.440
    # Lower structural RLM 66/02 bulkhead strictly inside air_x(y_aft, z) + upper armour plate inside canopy
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.02, 0.16, 0.34, 0.50, 0.62, 0.70, 0.74)
    aft_sb = [(max(0.18, fuselage_outer_x(y_aft, z, air_bvh) - 0.024), z) for z in aft_zs]
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft tandem partition bulkhead", lip_aft, y_aft, .024, "paint", .004)
    # Recessed RLM 02 stiffener ribs on aft bulkhead
    for bx in (-0.24, -0.12, 0.12, 0.24):
        c.box("Aft bulkhead stiffener", (bx, y_aft + .026, 0.36), (.018, .016, .58), "rlm02", .002)
    # Heavy 12 mm Luftwaffe pilot seat back & head armour plate bolted cleanly onto aft partition
    c.plate("Pilot head and back armour plate", [
        (-0.20, 0.20), (0.20, 0.20), (0.20, 0.72), (0.16, 0.91), (-0.16, 0.91), (-0.20, 0.72),
    ], y_aft + .028, .016, "frame", .005)
    for bx, bz in ((-0.13, 0.87), (0.13, 0.87), (-0.15, 0.66), (0.15, 0.66)):
        c.disk("Armour plate bolt", (bx, y_aft + .046, bz), .0060, .006, "alloy", 6, (0, 1, 0))
    c.box("Pilot leather headrest", (0.0, y_aft + .068, 0.855), (.172, .054, .098), "leather", .020, smooth=True)
    # Tubular crash turnover arch behind pilot head (strictly inside air_x at base & inside aft canopy bow above)
    c.tube("Pilot turnover crash arch", [
        (-0.22, y_aft + .020, 0.72), (-0.29, y_aft + .020, 0.82),
        (-0.26, y_aft + .020, 0.92), (-0.16, y_aft + .020, 0.97),
        (0.0, y_aft + .020, 0.99), (0.16, y_aft + .020, 0.97),
        (0.26, y_aft + .020, 0.92), (0.29, y_aft + .020, 0.82), (0.22, y_aft + .020, 0.72),
    ], .011, "frame", 3)

    # Forward glare-shield coaming deck sealing behind the main panel (Y = PANEL_Y+0.005 .. 2.125)
    # Strictly inside canopy glass above sill and inside fuselage skin below sill
    cowl_ys = [PANEL_Y + 0.005, 1.72, 1.82, 1.92, 2.02, 2.120]
    cowl_rings = []
    n_cx = 17
    for cy in cowl_ys:
        sx, sz = canopy_sill_at(cy, glass_rings)
        t = (cy - (PANEL_Y + 0.005)) / (2.120 - (PANEL_Y + 0.005))
        z_ctr = 0.802 * (1.0 - t) + 0.654 * t
        z_side = max(sz + 0.003, 0.715 * (1.0 - t) + 0.648 * t)
        w = max(0.26, sx - 0.022)
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * w
            z_p = z_side + (z_ctr - z_side) * max(0.0, 1.0 - u * u) ** 0.55
            row.append((x, cy, z_p))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)

    # Sidewall structural RLM 02/66 frames, longerons, rivets & wiring conduits
    for side in (-1, 1):
        for yf in (0.62, 0.86, 1.10, 1.34, 1.58, 1.82):
            _, sz = canopy_sill_at(yf, glass_rings)
            z_hi = min(0.68, sz - 0.025)
            # Keep port/starboard ribs neatly tucked under console deck where consoles sit
            if 0.88 <= yf <= 1.66:
                z_hi = 0.50
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.16, 0.32, z_hi):
                ox = fuselage_outer_x(yf, z, air_bvh)
                rib_pts.append(_clamp_inside_skin(side * max(0.24, ox - 0.026), yf, z, air_bvh, margin=0.024))
            c.tube("Fuselage ring former", rib_pts, .0085, "rlm02", 3)
            for px, _, pz in rib_pts[1:]:
                c.rivet("Former rivet", (px - side * .008, yf, pz), (-side, 0, .15), .0024, "zinc")

        for z_str in (0.655, 0.545, 0.340, 0.180):
            str_pts = []
            for yf in (0.46, 0.74, 1.02, 1.30, 1.58, 1.86, 2.06):
                _, sz = canopy_sill_at(yf, glass_rings)
                if z_str > sz - 0.024:
                    continue
                ox = fuselage_outer_x(yf, z_str, air_bvh)
                str_pts.append(_clamp_inside_skin(side * max(0.24, ox - 0.025), yf, z_str, air_bvh, margin=0.022))
            if len(str_pts) >= 2:
                c.tube("Fuselage sidewall longeron", str_pts, .0065, "frame", 3)

        # Lower cable/hydraulic conduit runs + steel clamp saddles
        for j, mkey in enumerate(("rubber", "rubber", "copper" if side < 0 else "blue")):
            pts = []
            zc = 0.215 + j * 0.022
            for yf in (0.50, 0.80, 1.12, 1.44, 1.74, 1.98):
                ox = fuselage_outer_x(yf, zc, air_bvh)
                pts.append(_clamp_inside_skin(side * (ox - 0.034), yf, zc, air_bvh, margin=0.030))
            c.tube("Sidewall control conduit", pts, .0048, mkey, 2)
        for yf in (0.66, 1.02, 1.38, 1.72):
            ox = fuselage_outer_x(yf, 0.237, air_bvh)
            c.box("Conduit saddle bracket", (side * (ox - 0.028), yf, 0.237), (.018, .016, .068), "steel", .002)

    # Stiffened RLM 02 Cockpit Floorboard (dense subdivided mesh so ribs & tunnel seat cleanly with 0 mm gap)
    floor_rings = []
    n_fy, n_fx = 16, 11
    for iy in range(n_fy):
        yf = 0.44 + (2.10 - 0.44) * iy / (n_fy - 1)
        ox = fuselage_outer_x(yf, FLOOR_Z, air_bvh)
        w = max(0.32, ox - 0.024)
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.004 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("RLM 02 floor pan", floor_rings, "rlm02", thickness=0.014, smooth=False)
    for x_rib in (-0.22, -0.11, 0.11, 0.22):
        c.box("Floor stiffener channel", (x_rib, 1.28, FLOOR_Z + .006), (.022, 1.54, .016), "frame", 0.0)
    # Central trim/control torque tunnel
    c.box("Central control tunnel", (0.0, 1.30, FLOOR_Z + .020), (.092, 1.48, .056), "frame", .006)
    # Ribbed rubber heel mat under pedals
    c.box("Pilot rubber heel mat", (0.0, 1.66, FLOOR_Z + .012), (.340, .340, .008), "rubber", .002)
    for j in range(10):
        c.box("Heel mat rib", (0.0, 1.51 + j * .032, FLOOR_Z + .018), (.320, .010, .006), "rubber", .0015)

    # Pilot Luftwaffe Metal Bucket Seat (X = 0, Y = 0.90) + 4-Point Harness
    _build_seat(c, 0.0, 0.88, FLOOR_Z, 0.420, 0.560)

    # Cast Luftwaffe Twin-Bar Rudder Pedals + Toe-Brake Cylinders + Canvas Toe Straps (X = +-0.135, Y = 1.86)
    for s in (-1, 1):
        px = s * 0.135
        c.rod("Rudder pedal torque tube", (px, 1.96, FLOOR_Z + 0.012), (px, 1.855, FLOOR_Z + 0.145), .012, "steel", 14)
        c.rod("Toe brake cylinder", (px + s * 0.020, 1.96, FLOOR_Z + 0.012),
              (px + s * 0.020, 1.850, FLOOR_Z + 0.155), .013, "brass", 14)
        c.plate("Luftwaffe cast rudder pedal", [
            (px - 0.048, FLOOR_Z + 0.105), (px + 0.048, FLOOR_Z + 0.105),
            (px + 0.052, FLOOR_Z + 0.142), (px + 0.042, FLOOR_Z + 0.232),
            (px - 0.042, FLOOR_Z + 0.232), (px - 0.052, FLOOR_Z + 0.142),
        ], 1.845, .016, "alloy", .004)
        for i in range(5):
            c.box("Pedal tread rib", (px, 1.842, FLOOR_Z + 0.122 + i * .020), (.076, .012, .005), "frame", .0015)
        c.tube("Pedal toe stirrup", [
            (px - 0.044, 1.850, FLOOR_Z + 0.208), (px - 0.038, 1.808, FLOOR_Z + 0.198),
            (px + 0.038, 1.808, FLOOR_Z + 0.198), (px + 0.044, 1.850, FLOOR_Z + 0.208),
        ], .005, "steel", 3)
        c.tube("Pedal canvas toe strap", [
            (px - 0.044, 1.842, FLOOR_Z + 0.180), (px - 0.022, 1.816, FLOOR_Z + 0.188),
            (px + 0.022, 1.816, FLOOR_Z + 0.188), (px + 0.044, 1.842, FLOOR_Z + 0.180),
        ], .006, "webbing", 3)

    # Authentic KG 13B Control Column + 15-Ring Ribbed Rubber Bellows Boot + Pistol Grip
    c.box("Stick floor gimbal", (0.0, 1.440, FLOOR_Z + 0.055), (.136, .136, .084), "frame", .010)
    c.disk("Stick boot collar", (0.0, 1.440, FLOOR_Z + 0.100), .054, .014, "steel", 24, (0, 0, 1))
    n_rad, n_rings = 24, 15
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = FLOOR_Z + 0.102 + 0.095 * t
        cy_r = 1.440 - 0.008 * t
        base_r = 0.050 * (1.0 - t) ** 0.72 + 0.019 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0065 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.017, base_r + pleat)
        boot_rings.append([(rr * math.cos(math.tau * j / n_rad),
                            cy_r + rr * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.skin("Stick bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    c.tube("KG 13B control column", [
        (0.0, 1.440, FLOOR_Z + 0.165),
        (0.0, 1.434, 0.300),
        (0.0, 1.410, 0.440),
        (0.0, 1.386, 0.515),
    ], .019, "steel", 3)
    # Authentic Luftwaffe KG 13B curved Bakelite pistol grip + hinged B1 cannon safety trigger + A/B2 buttons
    c.tube("KG 13B pistol grip", [
        (0.0, 1.386, 0.508), (0.0, 1.374, 0.556), (0.0, 1.384, 0.608), (0.0, 1.396, 0.632),
    ], .021, "black", 4)
    c.box("KG 13B grip head", (0.0, 1.394, 0.634), (.042, .052, .042), "black", .010)
    # Hinged flip-up B1 MK 108 cannon trigger guard (red anodized tip)
    c.box("KG 13B B1 cannon safety", (0.0, 1.380, 0.658), (.018, .028, .012), "red", .003, (0.28, 0, 0))
    # B2 secondary / bomb release button on top-right
    c.disk("KG 13B B2 button", (0.015, 1.380, 0.642), .0075, .010, "yellow", 14, (0, 1, 0))
    # Front-face MG 151/20 trigger lever (A)
    c.tube("KG 13B MG trigger", [
        (0.0, 1.412, 0.618), (0.0, 1.428, 0.600), (0.0, 1.420, 0.576), (0.0, 1.404, 0.580),
    ], .0045, "alloy", 3)
    # Firing cable running down aft face of stick
    c.tube("KG 13B firing cable", [
        (0.014, 1.384, 0.518), (0.020, 1.418, 0.400), (0.018, 1.448, 0.240), (0.012, 1.448, FLOOR_Z + 0.145),
    ], .0038, "rubber", 3)


def _build_seat(
    c: Bf110ShowcaseCockpit,
    x: float,
    y: float,
    floor: float,
    width: float,
    back_height: float,
) -> None:
    for s in (-1, 1):
        xx = x + s * width * 0.31
        c.box("Pilot seat rail", (xx, y, floor + 0.018), (.038, .44, .034), "steel", .004)
        c.box("Pilot seat pedestal", (xx, y - 0.028, floor + 0.072), (.046, .26, .104), "frame", .007)
    c.box("Pilot seat pan", (x, y, floor + 0.138), (width, .340, .054), "paint", .018)
    c.box("Pilot seat cushion", (x, y + 0.010, floor + 0.175), (width * 0.88, .295, .040),
          "leather", .016, smooth=True)
    for s in (-1, 1):
        c.box("Pilot seat bolster", (x + s * width * 0.44, y - 0.005, floor + 0.190),
              (.038, .300, .090), "frame", .012)
    c.box("Pilot seat backrest", (x, y - 0.155, floor + 0.155 + back_height * 0.5),
          (width, .044, back_height), "paint", .014, (0.12, 0, 0))
    c.box("Pilot seat back pad", (x, y - 0.122, floor + 0.165 + back_height * 0.5),
          (width * 0.86, .044, back_height * 0.88), "leather", .018, (0.12, 0, 0), smooth=True)
    # 4-point Luftwaffe webbing shoulder & lap harness + steel release buckle
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin("Pilot shoulder harness", [[(u - .021, yy, zz), (u + .021, yy, zz)] for yy, zz in (
            (y - 0.162, floor + 0.152 + back_height),
            (y - 0.114, floor + 0.148 + back_height),
            (y - 0.102, floor + 0.146 + back_height * 0.68),
            (y - 0.092, floor + 0.144 + back_height * 0.36),
            (y + 0.036, floor + 0.198),
            (y + 0.108, floor + 0.198),
        )], "webbing", .003)
        c.box("Harness adjuster", (u, y - 0.094, floor + 0.144 + back_height * 0.36),
              (.048, .036, .028), "steel", 0.0)
    c.skin("Pilot lap harness", [[(xx, y - 0.014, zz), (xx, y + 0.028, zz)] for xx, zz in (
        (x - width * 0.46, floor + 0.145),
        (x - width * 0.38, floor + 0.196),
        (x + width * 0.38, floor + 0.196),
        (x + width * 0.46, floor + 0.145),
    )], "webbing", .003)
    c.disk("Harness release buckle", (x, y + 0.010, floor + 0.198), .028, .016, "steel", 20, (0, 0, 1))


# ---------------------------------------------------------------------------
# Greenhouse Canopy Glazing (`HoodPane`, `ArmourPane`, `ArmourEdge`),
# Tubular Multi-Pane Framing (`Inner *`), & Watertight Sill Fairing Skirts
# ---------------------------------------------------------------------------


def build_canopy(c: Bf110ShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    rings_ext = ext["glass_rings"]
    # rings_ext runs from front (index 0: y=2.143) aft to rear of pilot station (index -1: y=0.424)
    # Inset every point 4.5 mm radially toward centerline (0, y, z_sill - 0.08) so interior glazing
    # sits strictly inside ExteriorStatic glass (glazing_fit ~4.5 mm <= 10 mm).
    rings: list[list[tuple[float, float, float]]] = []
    for ring in rings_ext:
        cy = ring[0][1]
        z_sill = ring[0][2]
        ctr = Vector((0.0, cy, z_sill - 0.08))
        in_ring = []
        for p in ring:
            v = Vector(p)
            rad = v - ctr
            if rad.length > 0.02:
                v = ctr + rad * ((rad.length - 0.0045) / rad.length)
            in_ring.append(tuple(v))
        rings.append(in_ring)

    # Identify windscreen upper arch ring index (first ring with z_top >= 0.985, around y=1.674)
    ws_top_idx = next((i for i, r in enumerate(rings) if r[len(r) // 2][2] >= 0.985), 3)
    n_pts = len(rings[0])  # 11 points: j=0 (stbd sill) .. j=5 (crown) .. j=10 (port sill)

    # 1. Front Armoured Windscreen (`ArmourPane`) covering j=3..7 from ring 0 to ws_top_idx
    # Shares exact boundary vertices with `HoodPane` -> 0.00 mm mount gap!
    armour_verts = []
    armour_faces = []
    j_lo, j_hi = 3, 7
    w_cols = j_hi - j_lo + 1
    for r_idx in range(ws_top_idx + 1):
        for j in range(j_lo, j_hi + 1):
            armour_verts.append(rings[r_idx][j])
    for r_idx in range(ws_top_idx):
        for k in range(w_cols - 1):
            a = r_idx * w_cols + k
            b = a + 1
            d = (r_idx + 1) * w_cols + k
            e = d + 1
            armour_faces.append((a, b, e, d))
    armour_obj = c.mesh("ArmourPane", armour_verts, armour_faces, "glass", smooth=False)
    c.live.append(armour_obj)

    # Laminated bulletproof green glass edge (`ArmourEdge`) along windscreen upper & side perimeter
    edge_loop = (
        [Vector(rings[0][j]) for j in range(j_lo, j_hi + 1)]
        + [Vector(rings[r][j_hi]) for r in range(1, ws_top_idx + 1)]
        + [Vector(rings[ws_top_idx][j]) for j in range(j_hi - 1, j_lo - 1, -1)]
        + [Vector(rings[r][j_lo]) for r in range(ws_top_idx - 1, 0, -1)]
    )
    e_ctr = Vector((0.0, 1.72, 0.78))
    edge_inner = [p + (e_ctr - p).normalized() * 0.018 for p in edge_loop]
    ne = len(edge_loop)
    armour_edge_obj = c.mesh(
        "ArmourEdge",
        [tuple(p) for p in edge_loop] + [tuple(p) for p in edge_inner],
        [(i, (i + 1) % ne, (i + 1) % ne + ne, i + ne) for i in range(ne)],
        "armour_edge",
        smooth=False,
    )
    c.live.append(armour_edge_obj)

    # 2. Side Windscreen Quarters & Pilot Greenhouse Glazing (`HoodPane`)
    hood_verts = [v for ring in rings for v in ring]
    hood_faces = []
    for r_idx in range(len(rings) - 1):
        for j in range(n_pts - 1):
            if r_idx < ws_top_idx and j_lo <= j < j_hi:
                continue  # Handled by ArmourPane
            a = r_idx * n_pts + j
            b = a + 1
            d = (r_idx + 1) * n_pts + j
            e = d + 1
            hood_faces.append((a, b, e, d))
    hood_obj = c.mesh("HoodPane", hood_verts, hood_faces, "glass", smooth=True)
    c.live.append(hood_obj)

    # 3. Authentic Bf 110 G-4 Multi-Pane Tubular Greenhouse Framing (`Inner *`)
    # Compact U-channel / tubular profile: width 21 mm <= 45 mm, depth 20 mm <= 35 mm, hugs glass within ~4.5 mm
    bow_prof = [
        (-0.0105, 0.0000), (0.0105, 0.0000),
        (0.0115, 0.0038), (0.0105, 0.0125),
        (0.0072, 0.0155), (0.0055, 0.0195),
        (-0.0055, 0.0195), (-0.0072, 0.0155),
        (-0.0105, 0.0125), (-0.0115, 0.0038),
    ]
    light_prof = [(u * 0.80, v * 0.82) for u, v in bow_prof]
    rail_prof = [
        (-0.0095, 0.000), (0.0095, 0.000),
        (0.0105, 0.004), (0.0095, 0.014),
        (0.0062, 0.017), (-0.0062, 0.017),
        (-0.0095, 0.014), (-0.0105, 0.004),
    ]
    seal_prof = [(-0.0022, 0.000), (0.0022, 0.000), (0.0022, 0.0036), (-0.0022, 0.0036)]

    def _rounded_bends(pts, frac=0.32, seg=6, step=0.045):
        """Flat-pane hoop with pressed, rounded bends: each interior corner becomes a quadratic
        Bezier fillet (inside the polygon, so inside the glazing); straights are subdivided."""
        vecs = [Vector(p) for p in pts]
        corners = [vecs[0]]
        for i in range(1, len(vecs) - 1):
            a, v, b = vecs[i - 1], vecs[i], vecs[i + 1]
            p1, p2 = v + (a - v) * frac, v + (b - v) * frac
            corners.append((p1, v, p2))
        corners.append(vecs[-1])
        out = [vecs[0]]
        prev = vecs[0]
        for item in corners[1:]:
            start = item[0] if isinstance(item, tuple) else item
            n = max(1, math.ceil((start - prev).length / step))
            out.extend(prev.lerp(start, k / n) for k in range(1, n + 1))
            if isinstance(item, tuple):
                p1, v, p2 = item
                for k in range(1, seg + 1):
                    t = k / seg
                    out.append(p1 * (1 - t) ** 2 + v * 2 * t * (1 - t) + p2 * t * t)
                prev = p2
            else:
                prev = item
        return [tuple(q) for q in out]

    def _subdivide_poly(pts, step=0.06):
        out = []
        vecs = [Vector(p) for p in pts]
        for a, b in zip(vecs, vecs[1:]):
            n = max(2, math.ceil((b - a).length / step))
            out.extend(a.lerp(b, k / n) for k in range(n))
        out.append(vecs[-1])
        return [tuple(v) for v in out]

    shadows = []
    # Place crisp transverse greenhouse bows clear of PILOT_EYE (y=1.120):
    # index 0 (y=2.143 WindscreenFoot), ws_top_idx (y=1.674 WindscreenArch),
    # index ws_top_idx+2 (y=1.362 FrontHoodBow), index ws_top_idx+5 (y=0.893 MidHoodBow),
    # index -1 (y=0.424 AftPartitionBow)
    bow_specs = [
        ("Inner WindscreenFoot", 0, light_prof),
        ("Inner WindscreenArch", ws_top_idx, bow_prof),
        ("Inner HoodBowFront", min(ws_top_idx + 2, len(rings) - 2), light_prof),
        ("Inner HoodBowAft", min(ws_top_idx + 5, len(rings) - 2), bow_prof),
        ("Inner AftPartitionBow", len(rings) - 1, bow_prof),
    ]
    for name, idx, prof in bow_specs:
        # IL-2 Pillar 1: rounded pressed bends (~50 stations) instead of 10 sharp chord kinks.
        bow_pts = _rounded_bends(rings[idx])
        cy = rings[idx][0][1]
        ctr = Vector((0.0, cy, 0.56))
        c.swept_section(name, bow_pts, prof, lambda p, cc=ctr: (cc - p).normalized(),
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
        depth = .0195 if prof is bow_prof else .0195 * .82
        rivet_polyline(c, f"Greenhouse {name[6:]} rivet", bow_pts, lambda p, cc=ctr: (cc - p).normalized(), depth, every=3,
                       radius=.0016, skip_ends=2)
        if 0 < idx < len(rings) - 1:  # not on the foot or the aft partition bow (hull seams)
            for j_node in (3, 7):
                gp = Vector(rings[idx][j_node])
                gn = (ctr - gp).normalized()
                along = Vector(rings[idx][j_node + 1]) - Vector(rings[idx][j_node - 1])
                node_gusset(c, f"Greenhouse {name[6:]} node gusset", gp + gn * (depth + .0004), gn, along, .030)
        shadows.append(c.tube(f"Canopy shadow {idx}", bow_pts, .0065, "frame", 2))
        if idx in (ws_top_idx, min(ws_top_idx + 2, len(rings) - 2), min(ws_top_idx + 5, len(rings) - 2)):
            seal_pts = [tuple(Vector(p) + (ctr - Vector(p)).normalized() * 0.005) for p in bow_pts]
            c.swept_section(f"Bow rubber seal {idx}", seal_pts, seal_prof,
                            lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
            for k in range(2, len(bow_pts) - 2, max(2, len(bow_pts) // 7)):
                p = Vector(bow_pts[k])
                in_n = (ctr - p).normalized()
                c.screw(tuple(p + in_n * 0.019), .0026, tuple(in_n))

    # Longitudinal Angular Greenhouse Rails split at windscreen arch & mid canopy bay so each
    # bay segment is straight with compact section depth (<= 22 mm << 35 mm limit).
    # NO centerline spine rail -> unobstructed Revi 16B sightline!
    mid_bay_idx = min(ws_top_idx + 4, len(rings) - 2)
    for j_idx, base_name in ((0, "SillR"), (3, "RoofCornerR"), (7, "RoofCornerL"), (10, "SillL")):
        s = 1.0 if j_idx < 5 else -1.0
        in_dir = Vector((-s * 0.78, 0.0, -0.58 if j_idx in (3, 7) else -0.45)).normalized()
        for seg_name, seg_rings in (
            (f"Inner Windscreen{base_name}", rings[:ws_top_idx + 1]),
            (f"Inner HoodFwd{base_name}", rings[ws_top_idx:mid_bay_idx + 1]),
            (f"Inner HoodAft{base_name}", rings[mid_bay_idx:]),
        ):
            path_pts = _subdivide_poly([ring[j_idx] for ring in seg_rings], step=0.07)
            c.swept_section(seg_name, path_pts, rail_prof, lambda _p, d=in_dir: d,
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
            if j_idx in (3, 7):  # roof corners; the sill rails sit on the sill fairing skirt
                rivet_polyline(c, f"Greenhouse {seg_name[6:]} rivet",
                               _subdivide_poly([ring[j_idx] for ring in seg_rings], step=0.035),
                               lambda _p, d=in_dir: d, .017, every=2, radius=.0015, skip_ends=1)
            shadows.append(c.tube(f"Canopy shadow {seg_name}", path_pts, .0065, "frame", 2))

    # Sleek hinged Bf 110 canopy locking latches tucked snug along roof corner rails (clear of sightline)
    for side, j_idx in ((-1, 7), (1, 3)):
        p_mid = rings[ws_top_idx + 2][j_idx]
        c.box("Canopy latch catch", (p_mid[0] - side * .014, p_mid[1], p_mid[2] - .014),
              (.014, .036, .012), "frame", .002)
    # Red emergency canopy jettison handle on port upper windscreen arch (clear of sightline)
    p_jet = rings[ws_top_idx][7]
    c.tube("Canopy jettison handle", [
        (p_jet[0] + .012, p_jet[1] - .010, p_jet[2] - .016),
        (p_jet[0] + .022, p_jet[1] - .040, p_jet[2] - .022),
        (p_jet[0] + .022, p_jet[1] - .085, p_jet[2] - .022),
        (p_jet[0] + .012, p_jet[1] - .095, p_jet[2] - .014),
    ], .0048, "red", 3)

    # 4. Sleek Watertight Inner Canopy Sill Coaming & Windscreen Foot Deck Skirt
    # Bridges cleanly AT z_sill + 0.002 from Inner SillL/R inward to the fuselage shoulder cut edge
    # with a sloped inner coaming cheek (compact, authentic Messerschmitt cockpit gunwale!).
    for side in (-1, 1):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for ring in rings:
            p_sill = ring[0] if side > 0 else ring[-1]
            sy = p_sill[1]
            cx = abs(p_sill[0])
            cz = p_sill[2]
            x_out = cx - 0.010
            z_ledge = cz + 0.002
            x_mid = cx - 0.056
            z_sh = cz - 0.036
            ox_sh = fuselage_outer_x(sy, z_sh, air_bvh)
            x_in = min(x_mid - 0.018, ox_sh - 0.018)
            z_bot = cz - 0.095
            ox_b = fuselage_outer_x(sy, z_bot, air_bvh)
            x_drop = min(x_in, ox_b - 0.018)
            s_out.append((side * x_out, sy, z_ledge))
            s_mid.append((side * x_mid, sy, z_ledge))
            s_in.append((side * x_in, sy, z_sh))
            s_drop.append((side * x_drop, sy, z_bot))
        rows = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {'R' if side > 0 else 'L'}", rows, "paint", thickness=0.006, smooth=True)

        # Padded dark rubber sill coaming rail tucked cleanly along inner sill gunwale
        pad_pts = []
        for ring in rings[ws_top_idx:]:
            p_sill = ring[0] if side > 0 else ring[-1]
            pad_pts.append((side * (abs(p_sill[0]) - 0.022), p_sill[1], p_sill[2] + 0.007))
        c.tube(f"Canopy sill pad {'R' if side > 0 else 'L'}", pad_pts, .0075, "rubber", 3)

    # Forward nose-deck sealing skirt tucked strictly inside nose fuselage below windscreen foot
    fwd_top = [(p[0] * 0.90, p[1] - 0.010, p[2] + 0.002) for p in rings[0]]
    fwd_bot = [_clamp_inside_skin(p[0] * 0.65, p[1] - 0.018, p[2] - 0.065, air_bvh, margin=0.020) for p in rings[0]]
    c.skin("Windscreen foot deck skirt", [fwd_top, fwd_bot], "paint", thickness=0.006, smooth=False)

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Angled Twin-DB 605B Gerätebrett, Blind-Flying Panel, SZKK 4 & Revi 16B
# ---------------------------------------------------------------------------


def build_panel(c: Bf110ShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    # Main upper vertical twin-engine Gerätebrett at PANEL_Y = 1.640:
    # Tapered cleanly inside ExteriorStatic egg-fuselage shoulders (z <= 0.70) and canopy glass (z > 0.70)!
    # Measured air_x at y=1.64: z=0.46 -> 0.43, z=0.54 -> 0.39, z=0.62 -> 0.325, z=0.68 -> 0.245, z>=0.71 -> glass 0.415
    panel_outline = [
        (-0.355, 0.470), (0.355, 0.470), (0.340, 0.540), (0.292, 0.615),
        (0.218, 0.680), (0.215, 0.735), (0.168, 0.798), (-0.168, 0.798),
        (-0.215, 0.735), (-0.218, 0.680), (-0.292, 0.615), (-0.340, 0.540),
    ]
    c.plate("Main instrument board backing", panel_outline, PANEL_Y, .020, "paint", .004)
    face_obj = c.mesh("Main instrument board face", [(x, PANEL_Y - .002, z) for x, z in panel_outline],
                      [tuple(range(len(panel_outline)))], "panel")
    if face_obj.data.polygons[0].normal.y > 0:
        face_obj.data.flip_normals()

    # Angled lower sub-panel apron (tilted 14 deg toward pilot eyes, Z = 0.370 .. 0.474)
    c.box("Lower angled sub-panel", (0.0, PANEL_Y + .016, 0.422), (.660, .022, .108),
          "panel", .004, rotation=(math.radians(-14.0), 0, 0))
    # Rolled dark leather glare-shield brow hugging upper crown (strictly inside canopy glass above z=0.79)
    brow_pts = [(-0.172, 0.794), (-0.095, 0.800), (0.0, 0.804), (0.095, 0.800), (0.172, 0.794)]
    padded_roll(c, "Glare shield leather brow", [(x, PANEL_Y - .009, z - .004) for x, z in brow_pts],
                .0100, .0080, lambda p: (0.0, -.35, 1.0))

    # Panel support gussets tying main board solidly to sidewalls (cleanly behind panel face)
    for sx in (-0.308, 0.308):
        c.box("Panel side support gusset", (sx, PANEL_Y + .062, 0.482), (.034, .084, .086), "frame", .005)
        for sz in (0.480, 0.530):
            c.screw((sx, PANEL_Y - .003, sz), .0034)

    # 1. Shock-Mounted Blind-Flying Sub-Panel (Geräteträger, Port-Center, X in [-0.214, +0.036], Z in [0.555, 0.775])
    blind_outline = [
        (-0.216, 0.555), (0.034, 0.555), (0.040, 0.580), (0.040, 0.752),
        (0.016, 0.778), (-0.194, 0.778), (-0.216, 0.742),
    ]
    c.plate("Blind-flying rubber gasket", [(x * 0.994, z) for x, z in blind_outline], BLIND_Y + .010, .010, "rubber", .002)
    c.plate("Blind-flying sub-panel", blind_outline, BLIND_Y, .016, "blind", .0025)
    for sx, sz in ((-0.204, 0.568), (-0.196, 0.752), (0.026, 0.754), (0.026, 0.568)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - .005, sz), .0078, .010, "rubber", 14)
        c.screw((sx, BLIND_Y - .011, sz), .0030)

    # Authentic Luftwaffe 6-pack layout (zero overlap, 100% inside fuselage/canopy envelope):
    # Top row: Fahrtmesser (-0.170), Wendehorizont (-0.088), Variometer (-0.006)
    # Bottom row: Höhenmesser (-0.170), Führer-Tochterkompaß (-0.088), Wendezeiger (-0.006)
    blind_dials = (
        ("Airspeed", -0.170, 0.722, 0.034, "needle", "black"),
        ("Horizon", -0.088, 0.724, 0.038, "horizon", "frame"),
        ("Climb", -0.006, 0.722, 0.032, "needle", "frame"),
        ("Altitude", -0.170, 0.624, 0.034, None, "black"),
        ("Direction", -0.088, 0.624, 0.036, "card", "frame"),
        ("TurnSlip", -0.006, 0.624, 0.032, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat)

    # Dual Altimeter needles (100 m main hand + km inner scale)
    c.face("Altimeter km inset", (-0.170, BLIND_Y - .009, 0.612), 0.0110, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.170, BLIND_Y - .0125, 0.612), 0.0098, .0008)
    c.needle("NeedleAltitude", (-0.170, BLIND_Y - .0145, 0.624), 0.030, .0015)
    c.disk("Altimeter center cap", (-0.170, BLIND_Y - .016, 0.624), .0034, .002, "black", 14)

    # Live SlipBall at lower arc of Wendehorizont
    c.live.append(c.disk("SlipBall", (-0.088, BLIND_Y - .017, 0.695), .0036, .005, "ink", 18))

    # Crisp German yellow ACHTUNG Vmax/ata placard directly below blind-flying panel
    c.placard_front("Warning", -0.088, PANEL_Y - .005, 0.526, 0.140, 0.028)

    # 2. Paired Twin DB 605B Engine Instrument Bank (Starboard half, strictly inside tapered shoulder!)
    engine_dials = (
        ("RpmLeft", 0.084, 0.736, 0.031, "needle", "RpmLeft", "frame"),
        ("RpmRight", 0.156, 0.736, 0.031, "needle", "RpmRight", "frame"),
        ("BoostLeft", 0.084, 0.664, 0.031, "needle", "BoostLeft", "black"),
        ("BoostRight", 0.156, 0.664, 0.031, "needle", "BoostRight", "black"),
        ("CoolantLeft", 0.084, 0.592, 0.028, "needle", "CoolantLeft", "frame"),
        ("CoolantRight", 0.156, 0.592, 0.028, "needle", "CoolantRight", "frame"),
        ("OilTempLeft", 0.084, 0.524, 0.026, "needle", "OilTempLeft", "frame"),
        ("OilTempRight", 0.156, 0.524, 0.026, "needle", "OilTempRight", "frame"),
        # Starboard outer systems gauges neatly tucked inside fuselage taper
        ("Fuel", 0.228, 0.606, 0.026, None, "Fuel", "frame"),
        ("Clock", 0.228, 0.532, 0.025, None, "Clock", "frame"),
        ("Oxygen", 0.296, 0.532, 0.024, None, "Oxygen", "blue"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in engine_dials:
        c.instrument(name, ix, PANEL_Y - .003, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # 3. Port-Outboard Panel: SZKK 4 (2x MK 108 + 2x MG 151/20) Ammo Counter Box + Fahrwerk Lamps
    # Positioned neatly inside fuselage taper (SZKK at upper-center-left above blind panel, Fahrwerk at port lower!)
    c.box("SZKK 4 armament box", (-0.118, PANEL_Y - .015, 0.808), (.132, .034, .048), "frame", .004)
    c.placard_front("Szkk", -0.118, PANEL_Y - .033, 0.822, 0.116, 0.017)
    for idx, (cx, ckey) in enumerate(((-0.148, "CounterMK"), (-0.088, "CounterMG"))):
        c.box("Ammo counter bezel", (cx, PANEL_Y - .032, 0.799), (.046, .009, .020), "black", .002)
        c.badge(f"Ammo counter drum {idx}", [
            (cx - .020, PANEL_Y - .0375, 0.792), (cx + .020, PANEL_Y - .0375, 0.792),
            (cx + .020, PANEL_Y - .0375, 0.806), (cx - .020, PANEL_Y - .0375, 0.806),
        ], key=ckey)
        c.covers.append(c.mesh("Ammo counter glass", [
            (cx - .021, PANEL_Y - .039, 0.791), (cx + .021, PANEL_Y - .039, 0.791),
            (cx + .021, PANEL_Y - .039, 0.807), (cx - .021, PANEL_Y - .039, 0.807),
        ], [(0, 1, 2, 3)], "glass"))

    # Fahrwerk (Undercarriage) Live Indicator Box (Port lower-outboard, X=-0.295, Z=0.528 -> well inside air_x=0.40!)
    c.box("Fahrwerk indicator box", (-0.295, PANEL_Y - .014, 0.528), (.102, .028, .054), "frame", .004)
    c.placard_front("Gear", -0.295, PANEL_Y - .030, 0.542, 0.088, 0.022)
    for gx, gname, gmat in (
        (-0.322, "GearDownLeft", "green"),
        (-0.295, "GearUp", "red"),
        (-0.268, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .029, 0.514), .0088, .005, "steel", 18)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .032, 0.514), .0062, .006, gmat, 18))

    # 4. Lower Vertical Trim Indicator Pod (PitchTrim, RollTrim, YawTrim — vertical so Z-needles stay flush!)
    c.box("Trim indicator pod", (-0.118, PANEL_Y - .020, 0.436), (.222, .054, .082), "frame", .005)
    c.instrument("PitchTrim", -0.184, PANEL_Y - .048, 0.440, 0.024, "needle", flange_mat="frame")
    c.instrument("RollTrim", -0.118, PANEL_Y - .048, 0.440, 0.024, "needle", flange_mat="frame")
    c.instrument("YawTrim", -0.052, PANEL_Y - .048, 0.440, 0.024, "needle", flange_mat="frame")

    # 5. Lower-Right Twin DB 605B Magneto & Starter Box (Zündung L / R, X=+0.265, Z=0.446 -> air_x=0.425!)
    c.box("Magneto selector box", (0.265, PANEL_Y - .012, 0.446), (.132, .030, .082), "black", .006)
    c.placard_front("Magneto", 0.265, PANEL_Y - .029, 0.474, 0.110, 0.022)
    for mx in (0.234, 0.296):
        c.disk("Magneto switch bezel", (mx, PANEL_Y - .029, 0.434), .014, .008, "steel", 20)
        c.disk("Magneto rotary knob", (mx, PANEL_Y - .036, 0.434), .010, .016, "red", 18)
        c.box("Magneto rotary bar", (mx, PANEL_Y - .045, 0.434), (.022, .008, .006), "black", .0015)

    # Lower-Center Armament & Starter Toggle Strip (angled 14 deg on lower sub-panel)
    c.box("Lower weapon switch strip", (0.102, PANEL_Y + .004, 0.428), (.166, .022, .058),
          "black", .004, rotation=(math.radians(-14.0), 0, 0))
    for k in range(5):
        sx = 0.044 + k * 0.029
        c.disk("Weapon toggle nut", (sx, PANEL_Y - .009, 0.432), .0058, .005, "steel", 14)
        c.rod("Weapon toggle dolly", (sx, PANEL_Y - .011, 0.432),
              (sx, PANEL_Y - .025, 0.440 if k % 2 == 0 else 0.424), .0022, "alloy", 10)
        if k == 0:
            c.box("Master arm safety guard", (sx, PANEL_Y - .018, 0.436), (.014, .016, .022), "red", .002)

    # 6. Dead-Center Revi 16B Reflector Gunsight (X = 0.0, Y = 1.560, Z_center = 0.905 -> 0.00 mm sightline offset!)
    sx = 0.0
    sy = 1.560
    sz = PILOT_EYE[2]  # 0.905
    c.box("Revi 16B base plate", (sx, 1.615, 0.802), (.096, .118, .016), "frame", .004)
    for bx in (-0.036, 0.036):
        for by in (1.570, 1.660):
            c.disk("Revi base bolt", (bx, by, 0.811), .0038, .005, "alloy", 6, (0, 0, 1))
    for side in (-1, 1):
        c.tube("Revi pedestal bracket", [
            (side * 0.028, 1.630, 0.806),
            (side * 0.025, 1.592, 0.822),
            (side * 0.022, sy, 0.838),
        ], .0085, "frame", 3)

    # Main Revi 16B optical body casting + cooling fins + placard + knurled drums + leather forehead crash pad
    c.box("Revi 16B optical casting", (sx, sy, 0.848), (.074, .084, .054), "black", .009)
    for rz in (0.836, 0.848, 0.860):
        c.box("Revi 16B cooling fin", (sx, sy, rz), (.078, .062, .0034), "frame", .0008)
    c.placard_front("Sight", sx, sy - 0.044, 0.844, 0.058, 0.020)
    padded_roll(c, "Revi forehead crash pad", [(sx - .038, sy - .042, 0.861), (sx, sy - .044, 0.861),
                                               (sx + .038, sy - .042, 0.861)],
                .0090, .0085, lambda p: (0.0, -.25, 1.0), stitch_pitch=.009, per_seg=8)
    c.disk("Revi dimmer knob", (-0.041, sy, 0.848), .0095, .010, "brass", 16, (1, 0, 0))
    c.disk("Revi range drum", (0.041, sy, 0.848), .0095, .010, "steel", 16, (1, 0, 0))
    coil_pts = [
        (0.036 + 0.011 * math.cos(k * math.tau / 12), sy + 0.016 + k * 0.005,
         0.838 - k * 0.0025 + 0.006 * math.sin(k * math.tau / 12))
        for k in range(12)
    ]
    c.tube("Revi power cable", coil_pts, .0024, "rubber", 3)

    # Collimator bezel & coated optic lens
    c.disk("Collimator bezel", (sx, sy, 0.876), .024, .008, "steel", 26, (0, 0, 1))
    c.disk("Collimator lens", (sx, sy, 0.881), .019, .004, "optic", 22, (0, 0, 1))

    # Single crisp ReflectorPane centered dead-on (0.0, 1.640, 0.905) — 0.00 mm lateral & vertical error!
    rw = 0.044
    reflector = [
        (sx - rw, sy - 0.022, sz - 0.030),
        (sx + rw, sy - 0.022, sz - 0.030),
        (sx + rw, sy + 0.022, sz + 0.030),
        (sx - rw, sy + 0.022, sz + 0.030),
    ]
    c.pane("ReflectorPane", reflector)
    glass_mesh = c.live[-1].data
    bm = bmesh.new()
    bm.from_mesh(glass_mesh)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=3, use_grid_fill=True)
    bm.to_mesh(glass_mesh)
    bm.free()

    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0036) for p in reflector]
    c.mesh("Reflector polished edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        px = sx + side * (rw + 0.0025)
        c.strip("Revi glass upright", (px, sy - 0.024, sz - 0.032),
                (px, sy + 0.024, sz + 0.032), .0065, .009, "frame")
        c.disk("Revi clamp thumbscrew", (px + side * 0.005, sy, sz), .0045, .0055, "brass", 12, (1, 0, 0))
    c.rod("Revi lower cradle bar", reflector[0], reflector[1], .0036, "steel", 12)

    # Folded tinted sun filter (Sonnenschutzglas) neatly tucked forward below windscreen roof
    sf_pts = [
        (sx - 0.038, sy + 0.023, sz + 0.031), (sx + 0.038, sy + 0.023, sz + 0.031),
        (sx + 0.038, sy + 0.050, sz + 0.022), (sx - 0.038, sy + 0.050, sz + 0.022),
    ]
    fold = Vector(sf_pts[3]) - Vector(sf_pts[0])
    hinged_sun_filter(c, "Revi sun filter", sf_pts[0], sf_pts[1], fold, fold.length)


# ---------------------------------------------------------------------------
# Port Console (Twin DB 605B Quadrant, Trim Wheels, Flap/Gear Selector)
# Starboard Console (Bordnetz Breakers, FuG 16ZY / FuG 220 SN-2, Höhenatemgerät)
# ---------------------------------------------------------------------------


def build_consoles(c: Bf110ShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]

    # Seated comfortably at z_top = 0.425 (where fuselage air_x = 0.45..0.50 -> 100% inside skin!)
    z_top = 0.425
    z_bot = 0.255
    con_ys = [0.88, 1.12, 1.36, 1.58]

    # Build matching port (-1) & starboard (+1) side console carcasses hugging inside fuselage walls
    for side, sfx in ((-1, "Port"), (1, "Starboard")):
        top_rings, front_rings = [], []
        ix = 0.275
        for cy in con_ys:
            ox_t = fuselage_outer_x(cy, z_top, air_bvh) - 0.024
            ox_b = fuselage_outer_x(cy, z_bot, air_bvh) - 0.024
            if side < 0:
                top_rings.append([(-ox_t, cy, z_top), (-ix, cy, z_top)])
                front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_b, cy, z_bot)])
            else:
                top_rings.append([(ix, cy, z_top), (ox_t, cy, z_top)])
                front_rings.append([(ox_b, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{sfx} console deck", top_rings, "black", thickness=0.008, smooth=False)
        c.skin(f"{sfx} console carcass", front_rings, "paint", thickness=0.008, smooth=False)
        for cy in (con_ys[0], con_ys[-1]):
            ox_t = fuselage_outer_x(cy, z_top, air_bvh) - 0.024
            ox_b = fuselage_outer_x(cy, z_bot, air_bvh) - 0.024
            c.plate(f"{sfx} console end bulkhead", [
                (side * ix, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * ix, z_top),
            ], cy, .009, "frame", .0015)

    # =========================================================================
    # PORT CONSOLE: Twin DB 605B Throttle/Prop/Mixture/Radiator Quadrant,
    # Spoked Trim Wheels, Hydraulic Flap/Gear Selector
    # =========================================================================
    # 1. Twin DB 605B Power Quadrant Housing (Y = 1.32 .. 1.56, Z = 0.425 .. 0.560 -> air_x >= 0.40!)
    c.box("DB 605B quadrant housing", (-0.332, 1.440, 0.451), (.112, .232, .052), "frame", .008)
    c.box("DB 605B quadrant gate plate", (-0.332, 1.440, 0.478), (.102, .214, .008), "steel", .002)

    # Paired Throttles (-0.304, -0.288), Prop Pitch (-0.336, -0.320), Mixture/Radiator (-0.366, -0.352)
    for tx, sfx in ((-0.304, "L"), (-0.288, "R")):
        c.box(f"Throttle slot {sfx}", (tx, 1.440, 0.483), (.008, .168, .006), "black", .0015)
        c.tube(f"Throttle lever {sfx}", [(tx, 1.445, 0.481), (tx, 1.455, 0.528), (tx, 1.474, 0.560)], .0056, "steel", 3)
        c.rod(f"Throttle grip {sfx}", (tx - 0.008, 1.474, 0.560), (tx + 0.008, 1.474, 0.560), .0110, "black", 20)
        c.disk(f"Throttle end cap {sfx}", (tx + 0.009, 1.474, 0.560), .0052, .005, "red", 14, (1, 0, 0))
    for px, sfx in ((-0.336, "L"), (-0.320, "R")):
        c.box(f"Prop pitch slot {sfx}", (px, 1.440, 0.483), (.008, .156, .006), "black", .0015)
        c.tube(f"Prop pitch lever {sfx}", [(px, 1.414, 0.481), (px, 1.420, 0.520), (px, 1.430, 0.545)], .0048, "alloy", 3)
        c.knob_sculpted(f"Prop pitch knob {sfx}", px, 1.430, 0.551, .0085, .0085, .0085, "yellow")
    for mx, sfx in ((-0.366, "L"), (-0.352, "R")):
        c.box(f"Radiator slot {sfx}", (mx, 1.440, 0.483), (.008, .136, .006), "black", .0015)
        c.rod(f"Radiator lever {sfx}", (mx, 1.388, 0.481), (mx, 1.394, 0.525), .0038, "steel", 12)
        c.knob_sculpted(f"Radiator knob {sfx}", mx, 1.396, 0.531, .0075, .0075, .0075, "red")

    # Friction lock wheel + crisp German console placards
    c.disk("Quadrant friction wheel", (-0.272, 1.440, 0.451), .020, .012, "black", 22, (1, 0, 0))
    c.disk("Quadrant friction nut", (-0.265, 1.440, 0.451), .0075, .006, "brass", 14, (1, 0, 0))
    c.placard_console("Power", -0.332, 1.300, 0.431, 0.088, 0.024, side=-1)

    # 2. Spoked Luftwaffe Elevator & Rudder Trim Handwheels (prominently visible in 02-port-controls at Y = 1.24)
    c.box("Trim wheel gearbox", (-0.314, 1.240, 0.384), (.076, .118, .096), "frame", .006)
    for wx, wr, wcol, wname in ((-0.260, 0.064, "black", "Elevator"), (-0.242, 0.044, "red", "Rudder")):
        c.disk(f"{wname} trim hub", (wx - 0.010, 1.240, 0.384), .011, .022, "steel", 16, (1, 0, 0))
        tw_pts = [(wx, 1.240 + wr * math.cos(math.tau * i / 36),
                   0.384 + wr * math.sin(math.tau * i / 36)) for i in range(37)]
        c.tube(f"{wname} trim wheel", tw_pts, .0075 if wr > 0.05 else .0058, wcol, 3)
        for idx in (0, 12, 24):
            c.rod(f"{wname} trim spoke", (wx, 1.240, 0.384), tw_pts[idx], .0042, "steel", 10)
    c.placard_side("Trim", -0.270, 1.240, 0.464, 0.118, 0.026, normal_x=1.0)

    # 3. Port Hydraulic Flap & Undercarriage Selector Box (Landeklappen / Fahrwerk, Y = 1.15)
    c.box("Flap and gear selector box", (-0.352, 1.145, 0.448), (.108, .132, .042), "black", .006)
    c.placard_console("Flap", -0.352, 1.052, 0.431, 0.074, 0.022, side=-1)
    for sx, sname, scol, sy_end in (
        (-0.328, "Fahrwerk selector", "red", 1.175),
        (-0.372, "Landeklappen selector", "yellow", 1.115),
    ):
        c.box(f"{sname} slot", (sx, 1.145, 0.470), (.012, .084, .006), "steel", .001)
        c.rod(f"{sname} lever", (sx, 1.145, 0.468), (sx, sy_end, 0.518), .0048, "steel", 12)
        c.knob_sculpted(f"{sname} grip", sx, sy_end, 0.524, .0095, .0095, .0095, scol)

    # =========================================================================
    # STARBOARD CONSOLE: Guarded Bordnetz Breakers, FuG 16ZY / FuG 220 SN-2
    # Night-Fighter Radar Switch/Indicator Unit, Höhenatemgerät + Corrugated Hose
    # =========================================================================
    # 1. Guarded Bordnetz-Selbstschalter Circuit Breaker Panel (Forward Starboard Console, Y = 1.40 .. 1.56)
    c.box("Bordnetz breaker chassis", (0.322, 1.478, 0.454), (.100, .164, .056), "frame", .008)
    c.box("Bordnetz Bakelite face", (0.322, 1.478, 0.483), (.086, .148, .008), "black", .002)
    c.placard_console("Electrical", 0.322, 1.546, 0.489, 0.022, 0.082, side=0)
    for row_i, rx in enumerate((0.300, 0.344)):
        for col_i in range(5):
            by = 1.412 + col_i * 0.029
            c.disk("Breaker nut", (rx, by, 0.488), .0078, .005, "steel", 16, (0, 0, 1))
            c.disk("Breaker plunger", (rx, by, 0.494), .0054, .010, "black", 14, (0, 0, 1))
            c.disk("Breaker indicator cap", (rx, by, 0.500), .0038, .003,
                   "red" if (row_i == 0 and col_i in (0, 3)) else "ink", 12, (0, 0, 1))
        c.tube("Breaker guard rail", [
            (rx - 0.012, 1.402, 0.485), (rx - 0.012, 1.406, 0.505),
            (rx - 0.012, 1.536, 0.505), (rx - 0.012, 1.540, 0.485),
        ], .0022, "steel", 2)

    # 2. FuG 16ZY Radio & FuG 220 Lichtenstein SN-2 Night-Fighter Radar Switch/Indicator Unit (Y = 1.21 .. 1.38)
    c.box("FuG 220 radar chassis", (0.332, 1.298, 0.476), (.106, .178, .100), "frame", .009)
    c.box("FuG 220 front bezel", (0.279, 1.298, 0.480), (.012, .162, .086), "black", .003)
    c.placard_console("Radio", 0.332, 1.298, 0.528, 0.148, 0.032, side=1)
    # Glowing green-phosphor FuG 220 SN-2 repeater CRT scope with HOLLOW rubber viewing ring (unobstructed!)
    r_crt = 0.031
    n_crt = 28
    verts_crt = [(0.271, 1.330 - r_crt * math.cos(math.tau * k / n_crt),
                  0.482 + r_crt * math.sin(math.tau * k / n_crt)) for k in range(n_crt)]
    crt_obj = c.card("FuG 220 SN-2 scope face", verts_crt, [tuple(range(n_crt))], "dial")
    uv_crt = crt_obj.data.uv_layers.new().data
    for poly in crt_obj.data.polygons:
        for li in poly.loop_indices:
            vi = crt_obj.data.loops[li].vertex_index
            co = crt_obj.data.vertices[vi].co
            u = 0.5 + 0.48 * (1.330 - co.y) / r_crt
            v = 0.5 + 0.48 * (co.z - 0.482) / r_crt
            uv_crt[li].uv = c.uv("RadarScope", u, v)
    c.atlas_objects.add(crt_obj)
    # Hollow rubber CRT bezel ring around the glowing scope face (never occludes the CRT!)
    crt_ring = [(0.268, 1.330 - (r_crt + 0.002) * math.cos(math.tau * k / 32),
                 0.482 + (r_crt + 0.002) * math.sin(math.tau * k / 32)) for k in range(33)]
    c.tube("FuG 220 scope rubber shroud", crt_ring, .0055, "rubber", 3)
    for ky, kz in ((1.262, 0.502), (1.262, 0.462), (1.230, 0.502), (1.230, 0.462)):
        c.disk("FuG knob collar", (0.271, ky, kz), .010, .005, "alloy", 18, (1, 0, 0))
        c.disk("FuG vernier knob", (0.265, ky, kz), .0080, .012, "black", 16, (1, 0, 0))
    c.tube("FuG coaxial feeder", [
        (0.312, 1.210, 0.466), (0.308, 1.175, 0.440), (0.320, 1.145, 0.428),
    ], .0050, "rubber", 3)

    # 3. Höhenatemgerät (Dräger/Auer Oxygen Regulator + Right-Way-Round Gauge + Corrugated Hose, Y = 1.04 .. 1.18)
    # Positioned prominently right behind FuG 220 so clearly visible in 03-starboard-console!
    c.box("Oxygen regulator body", (0.344, 1.115, 0.470), (.102, .138, .088), "blue", .009)
    c.placard_console("OxygenValve", 0.344, 1.115, 0.516, 0.112, 0.034, side=1)
    c.disk("Oxygen gauge bezel", (0.292, 1.132, 0.474), .022, .010, "black", 24, (1, 0, 0))
    oxy_face = c.card("Oxygen regulator dial", [
        (0.285, 1.151, 0.455), (0.285, 1.113, 0.455),
        (0.285, 1.113, 0.493), (0.285, 1.151, 0.493),
    ], [(0, 1, 2, 3)], "dial")
    set_card_uvs(oxy_face, lambda vi: c.uv("Oxygen", *((0, 0), (1, 0), (1, 1), (0, 1))[vi]))
    c.atlas_objects.add(oxy_face)
    c.disk("Oxygen flow blinker", (0.292, 1.078, 0.490), .012, .008, "brass", 18, (1, 0, 0))
    c.disk("Oxygen shutoff wheel", (0.288, 1.078, 0.452), .016, .011, "blue", 20, (1, 0, 0))
    corrugated_hose(c, "Corrugated oxygen hose", [
        (0.312, 1.066, 0.426),
        (0.292, 1.015, 0.410),
        (0.280, 0.935, 0.422),
        (0.288, 0.855, 0.458),
        (0.342, 0.780, 0.502),
    ], .0095)
    c.box("Oxygen hose clip", (0.380, 0.780, 0.502), (.076, .022, .024), "frame", .003)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Bf110ShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    rings = []
    for yf in (0.45, 0.86, 1.28, 1.70, 2.10):
        ox_hi = fuselage_outer_x(yf, 0.66, air_bvh) - 0.020
        ox_lo = fuselage_outer_x(yf, FLOOR_Z + 0.04, air_bvh) - 0.020
        rings.append([
            (ox_hi, yf, 0.66), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.66),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.38, 0.42), (0.38, 0.42), (0.36, 0.70), (0.18, 0.80), (-0.18, 0.80), (-0.36, 0.70),
    ], PANEL_Y + 0.010, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.36, 0.72), (-0.42, FLOOR_Z), (0.42, FLOOR_Z), (0.36, 0.72), (0.18, 0.90), (-0.18, 0.90),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="bf110_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "bf110_g4_cockpit_atlas.png")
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
            for key in ("crinkle", "metal", "frame", "rlm02", "steel", "leather", "rubber")
        }

        c = Bf110ShowcaseCockpit(atlas_path, surface_maps)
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
        generate_bf110_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/bf110-g4/model/bf110-g4_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/bf110-g4/model/bf110-g4_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
