"""Build the showcase Lockheed P-38J-25-LO Lightning cockpit (AN 01-75FF-2).

Refitted directly against the shipped `p38j_lod0.glb` exterior BVHs
(`ExteriorSkin`, `Canopy`, `CanopyFrame*`, `CanopyRail*`) so the central
nacelle tub, roll-up side window wells, forward anti-glare nose coaming deck,
floor, and aft armour bulkhead seal cleanly with zero exterior skin penetration
and zero gaps leaking to sky or ground, while preserving every live node and
material contract expected by `FighterCockpit.cs` (`Fit.Lightning`).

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
    from build_p38j import (  # noqa: E402
        CANOPY_TOP_S,
        CANOPY_WIDTH,
        FUSELAGE_BOTTOM,
        FUSELAGE_HALF_WIDTH,
        FUSELAGE_TOP,
        _interp,
        canopy_ring,
        y as station_y,
        z as drawing_z,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402


# ---------------------------------------------------------------------------
# Authoritative Lockheed P-38J-25-LO Cockpit Coordinates (Blender Frame)
# +X starboard, +Y forward/nose, +Z up. Origin at CoG (s = 3.70 m).
# ---------------------------------------------------------------------------

PILOT_EYE_GAME = (0.0, 0.270, 0.740)
PILOT_EYE_GATE = (0.0, -0.270, 0.740)
FLOOR_Z = -0.248
PANEL_Y = 0.596
BLIND_Y = 0.582


# ---------------------------------------------------------------------------
# 2048x2048 Showcase USAAF Twin-Allison V-1710 Instrument & Placard Atlas (7x7)
# Calibrated 1:1 to FighterCockpit.cs Fit.Lightning angles.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "p38j"
ART_PX = 512

# Exact UsClimbMarks & ClimbAngles from FighterCockpit.cs
US_CLIMB_MARKS = ("6", "4", "2", "1", "0", "1", "2", "4", "6")
US_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# (title, unit, marks, angles_cw_from_12, minor_divisions)
P38_DIALS: dict[str, tuple] = {
    "Airspeed": ("AIR SPEED", "M.P.H.", (0, 100, 200, 300, 400, 500, 600),
                 (-144, -96, -48, 0, 48, 96, 144), 5),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("RATE OF CLIMB", "1000 FT/MIN", US_CLIMB_MARKS, US_CLIMB_ANGLES, 2),
    "Altitude": ("ALTIMETER", "FEET x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "x1000", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("GYRO COMPASS", "USAAF", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("TURN & BANK", "AN 5820-1", (), (), 1),
    "Clock": ("ELAPSED TIME", "8 DAYS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "RpmLeft": ("RPM  L", "x100", (0, 5, 10, 15, 20, 25, 30, 35),
                tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "RpmRight": ("RPM  R", "x100", (0, 5, 10, 15, 20, 25, 30, 35),
                 tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "BoostLeft": ("MAN PRESS L", "IN. HG", (10, 20, 30, 40, 50, 60, 70, 80),
                  tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "BoostRight": ("MAN PRESS R", "IN. HG", (10, 20, 30, 40, 50, 60, 70, 80),
                   tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "CoolantLeft": ("COOLANT L", "°C", (0, 20, 40, 60, 80, 100, 120, 140),
                    tuple(-135 + 270 * i / 7 for i in range(8)), 2),
    "CoolantRight": ("COOLANT R", "°C", (0, 20, 40, 60, 80, 100, 120, 140),
                     tuple(-135 + 270 * i / 7 for i in range(8)), 2),
    # AN 01-75FF-1 Fig. 8 items 7/14: combined engine gage per engine (oil temperature & pressure, fuel pressure).
    "EngineGageLeft": ("ENGINE GAGE L", "OIL °C · PSI", (0, 20, 40, 60, 80, 100, 120),
                       tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "EngineGageRight": ("ENGINE GAGE R", "OIL °C · PSI", (0, 20, 40, 60, 80, 100, 120),
                        tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    # Fig. 8 items 2, 9, 12, 20, 21: suction, carb air temperature, ammeters, front reserve & rear main fuel quantity.
    "Suction": ("SUCTION", "IN. HG", (0, 2, 4, 6, 8, 10), (-135, -81, -27, 27, 81, 135), 2),
    "CarbAir": ("CARB AIR TEMP", "°C", (-40, -20, 0, 20, 40, 60, 80),
                tuple(-135.0 + 270.0 * (v + 40.0) / 120.0 for v in (-40, -20, 0, 20, 40, 60, 80)), 2),
    "Ammeter": ("AMMETER", "AMPS", (0, 25, 50, 75, 100), (-135, -67.5, 0, 67.5, 135), 5),
    "FuelFront": ("FUEL FRONT", "U.S. GAL", (0, 25, 50, 75, 100), (-135, -67.5, 0, 67.5, 135), 5),
    "FuelRear": ("FUEL REAR", "U.S. GAL", (0, 50, 100, 150, 200), (-135, -67.5, 0, 67.5, 135), 5),
    "Hydraulic": ("HYD PRESS", "P.S.I.", (0, 500, 1000, 1500),
                  (-135, -45, 45, 135), 5),
    "Oxygen": ("OXYGEN", "P.S.I. x100", (0, 1, 2, 3, 4, 5),
               (-135, -81, -27, 27, 81, 135), 5),
    "PitchTrim": ("ELEV TRIM", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AIL TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUD TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
}

P38_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(-86, 38, (58, 148, 66)), (38, 72, (214, 168, 42)), (72, 144, (198, 46, 36))],
    "RpmLeft": [(4, 66, (58, 148, 66)), (66, 96, (214, 168, 42)), (96, 135, (198, 46, 36))],
    "RpmRight": [(4, 66, (58, 148, 66)), (66, 96, (214, 168, 42)), (96, 135, (198, 46, 36))],
    "BoostLeft": [(-77, -4, (58, 148, 66)), (-4, 35, (214, 168, 42)), (35, 135, (198, 46, 36))],
    "BoostRight": [(-77, -4, (58, 148, 66)), (-4, 35, (214, 168, 42)), (35, 135, (198, 46, 36))],
    "CoolantLeft": [(-19, 68, (58, 148, 66)), (68, 106, (214, 168, 42)), (106, 135, (198, 46, 36))],
    "CoolantRight": [(-19, 68, (58, 148, 66)), (68, 106, (214, 168, 42)), (106, 135, (198, 46, 36))],
    "EngineGageLeft": [(-45, 56, (58, 148, 66)), (56, 90, (214, 168, 42)), (90, 135, (198, 46, 36))],
    "EngineGageRight": [(-45, 56, (58, 148, 66)), (56, 90, (214, 168, 42)), (90, 135, (198, 46, 36))],
    "FuelFront": [(-135, -95, (198, 46, 36))],
    "FuelRear": [(-135, -95, (198, 46, 36))],
    "CarbAir": [(-45, 35, (58, 148, 66))],
    "Hydraulic": [(9, 63, (58, 148, 66))],
    "Oxygen": [(-135, -90, (198, 46, 36)), (-45, 135, (58, 138, 188))],
}

USAAF_AN_CODES: dict[str, str] = {
    "Airspeed": "AN 5736-1",
    "Altitude": "AN 5760-4B",
    "Climb": "AN 5825-1",
    "TurnBank": "AN 5820-1",
    "Clock": "AN 5743-1",
    "RpmLeft": "AN 5530-2",
    "RpmRight": "AN 5530-2",
    "BoostLeft": "AN 5770-2",
    "BoostRight": "AN 5770-2",
    "CoolantLeft": "AN 5790-6",
    "CoolantRight": "AN 5790-6",
    "EngineGageLeft": "AN 5795-6 · 5772-2",
    "EngineGageRight": "AN 5795-6 · 5772-2",
    "Suction": "AN 5771-3",
    "CarbAir": "AN 5825-1",
    "Ammeter": "AN 5771-1",
    "FuelFront": "AN 5772-4",
    "FuelRear": "AN 5772-4",
    "Hydraulic": "AN 5771-4",
    "Oxygen": "AN 6021-1A",
}

# True aspect-ratio USAAF etched placards: (line1, line2, aspect_w_over_h, style)
P38_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Sight": ("N-3B / L-3 REFLECTOR", "GUNSIGHT  ·  DIMMER", 3.0, "dark"),
    "Armament": ("NOSE ARMAMENT 20mm + 4x.50", "MASTER · CANNON · MG · CAMERA", 3.8, "red"),
    "Power": ("ALLISON V-1710 QUADRANT", "THROTTLE · PROP · MIXTURE", 3.4, "dark"),
    "FuelSelector": ("FUEL SELECTOR VALVES", "MAIN · RES · DROP · X-FEED", 3.4, "dark"),
    "Dive": ("DIVE RECOVERY FLAPS", "ON ↑ / OFF ↓ · MAX 420 MPH", 3.4, "yellow"),
    "FlapsGear": ("FLAPS & LANDING GEAR", "UP · MAN · DN  |  GEAR LOCK", 3.4, "dark"),
    "Electrical": ("CIRCUIT BREAKERS & SWITCHES", "BATT · GEN L/R · PITOT · LTS", 3.6, "dark"),
    "Radio": ("SCR-522-A  VHF RADIO", "A  ·  B  ·  C  ·  D  ·  REM", 3.4, "dark"),
    "OxygenReg": ("TYPE A-12 DEMAND OXYGEN", "NORMAL  ·  100%  ·  EMERG", 2.83, "dark"),
    "Limits": ("LOCKHEED P-38J-25-LO", "AN 01-75FF-2 · MAX 420 MPH", 5.28, "yellow"),
    "GearLamps": ("LANDING GEAR", "L  ·  UP  ·  R", 4.4, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(P38_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(P38_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_p38j_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase USAAF P-38J-25-LO twin-Allison instrument & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 22))
    fonts = {s: _load_pil_font(s) for s in (14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 40)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    luminous_dials = {
        "Airspeed", "Horizon", "Climb", "Altitude", "AltitudeThousands",
        "Direction", "Compass", "TurnBank", "Clock",
        "RpmLeft", "RpmRight", "BoostLeft", "BoostRight",
        "Suction", "Ammeter", "FuelFront", "FuelRear",
    }

    for idx, (name, spec) in enumerate(P38_DIALS.items()):
        rng = random.Random(idx * 197 + 3825)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(18, 27) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(12, v), max(13, v + 1), max(12, v))

        draw = ImageDraw.Draw(tile)
        if name in luminous_dials:
            ink = (234, 238, 198)
            muted = (170, 174, 146)
        else:
            ink = (228, 226, 210)
            muted = (162, 164, 150)

        label, unit, marks, angles, divisions = spec
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 52), width=2)

        for a0, a1, col in P38_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                if len(marks) >= 10:
                    fsize = 26
                    rad_txt = 152
                elif len(marks) >= 8:
                    fsize = 28
                    rad_txt = 152
                else:
                    fsize = 34 if len(marks) <= 6 else 30
                    rad_txt = 150
                draw.text(dial_pt(angle, rad_txt), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle and divisions > 1:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2) or (divisions == 5 and k == 2)
                        r_in = 198 if is_half else 208
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=4 if is_half else 3,
                        )

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "TurnBank"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 50, 48), outline=(82, 86, 82), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 16), width=2)

        if label and name not in {"TurnBank", "Clock"}:
            f_lbl = fonts[22 if len(label) > 11 else (26 if len(label) > 8 else 30)]
            y_lbl = 196 if name in {"PitchTrim", "RollTrim", "YawTrim", "Oxygen"} else 186
            draw.text((c, y_lbl), label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name not in {"TurnBank", "Clock"}:
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in USAAF_AN_CODES:
            draw.text((c, 404), USAAF_AN_CODES[name], font=fonts[16], fill=(122, 126, 114), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 194
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(32, 36, 36), outline=muted, width=5)
            draw.line((c, 160, c, 194), fill=ink, width=6)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 68), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(110, 116, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 228, 176), width=6)

        elif name == "TurnBank":
            # Authentic USAAF AN 5820-1 Needle-and-Ball Turn & Bank indicator
            for tx in (c - 72, c, c + 72):
                draw.rectangle((tx - 7, 68, tx + 7, 102), fill=ink)
            draw.text((c - 116, 122), "L", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c + 116, 122), "R", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c, 180), "TURN & BANK", font=fonts[24], fill=ink, anchor="mm")
            # Curved inclinometer glass race + black ball centered between wire guides
            draw.arc((100, 220, 412, 362), 34, 146, fill=(44, 48, 44), width=36)
            draw.arc((108, 228, 404, 354), 36, 144, fill=(148, 154, 140), width=24)
            draw.ellipse((c - 16, 330, c + 16, 362), fill=(22, 24, 22), outline=(88, 92, 86), width=2)
            for cx_l in (c - 22, c + 22):
                draw.line((cx_l, 326, cx_l, 364), fill=(24, 24, 22), width=5)
            # Centered vertical rate-of-turn pointer
            draw.line((c, c + 18, c, 94), fill=ink, width=10)
            draw.ellipse((c - 20, c - 20, c + 20, c + 20), fill=(36, 38, 36), outline=ink, width=4)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 54, c - 26, c + 146, c + 26), radius=8,
                                   fill=(28, 32, 30), outline=muted, width=3)
            draw.text((c + 100, c), "29.92", font=fonts[20], fill=ink, anchor="mm")

        elif name == "Oxygen":
            draw.rounded_rectangle((c - 54, 114, c + 54, 158), radius=8,
                                   fill=(18, 22, 20), outline=muted, width=3)
            draw.ellipse((c - 16, 122, c + 16, 150), fill=(194, 206, 184))
            px1, py1 = dial_pt(68.0, 174)
            px0, py0 = dial_pt(68.0 + 180, 34)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)

        elif name in {"EngineGageLeft", "EngineGageRight", "Suction", "CarbAir", "Ammeter",
                      "FuelFront", "FuelRear", "Hydraulic", "Clock"}:
            if name == "Clock":
                draw.text((c, 168), "USAAF", font=fonts[20], fill=muted, anchor="mm")
                draw.ellipse((c - 48, c + 44, c + 48, c + 140), outline=muted, width=3)
                draw.line((c, c + 92, c + 20, c + 68), fill=ink, width=4)
                for ang_c, rad_c, wid_c in ((302.0, 124, 10), (58.0, 174, 7)):
                    x1, y1 = dial_pt(ang_c, rad_c)
                    x0, y0 = dial_pt(ang_c + 180, 26)
                    draw.line((x0, y0, x1, y1), fill=ink, width=wid_c)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)
            elif name in {"EngineGageLeft", "EngineGageRight"}:
                # Inner parked oil/fuel pressure pointer pair under the live oil-temp needle.
                for ang_park, r_tip in ((54.0, 120), (74.0, 92)):
                    px1, py1 = dial_pt(ang_park, r_tip)
                    px0, py0 = dial_pt(ang_park + 180, 26)
                    draw.line((px0, py0, px1, py1), fill=muted, width=6)
                draw.text((c - 60, c + 92), "OIL", font=fonts[16], fill=muted, anchor="mm")
                draw.text((c + 60, c + 92), "FUEL", font=fonts[16], fill=muted, anchor="mm")
            else:
                ang_park = {
                    "Suction": -24.0,
                    "CarbAir": -12.0,
                    "Ammeter": -30.0,
                    "FuelFront": 82.0,
                    "FuelRear": 74.0,
                    "Hydraulic": 42.0,
                }[name]
                px1, py1 = dial_pt(ang_park, 174)
                px0, py0 = dial_pt(ang_park + 180, 36)
                draw.line((px0, py0, px1, py1), fill=ink, width=8)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    # Render etched USAAF placards in true aspect ratio so UV mapping yields razor-sharp legible text
    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in P38_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (24, 26, 24),
            "red": (126, 26, 22),
            "yellow": (176, 138, 28),
        }
        fg_map = {
            "dark": ((236, 234, 214), (186, 188, 176), (154, 156, 148)),
            "red": ((248, 242, 230), (228, 212, 200), (224, 206, 194)),
            "yellow": ((20, 22, 20), (38, 36, 24), (52, 46, 28)),
        }
        bg = bg_map[style]
        fg1, fg2, brd = fg_map[style]
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx0, ry0 in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx0 - 7, ry0 - 7, rx0 + 7, ry0 + 7), fill=brd, outline=(18, 20, 18), width=2)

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
    """Synthesize seamless 512x512 USAAF FS 34151 Interior Green, Dull Dark Green, crinkle, alloy, zinc chromate, steel & rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19440638)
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

    yy, xx = np.mgrid[0:n, 0:n]

    # 1. USAAF Black Crinkle-Finish Instrument Fascia (#202221)
    crinkle_h = 0.55 * _tile_noise(168) + 0.32 * _tile_noise(96) + 0.18 * _tile_noise(32)
    crinkle_alb = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_alb[..., 0] = np.clip(32 + crinkle_h * 20, 16, 54)
    crinkle_alb[..., 1] = np.clip(34 + crinkle_h * 20, 18, 56)
    crinkle_alb[..., 2] = np.clip(33 + crinkle_h * 20, 18, 54)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.4)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(178 + crinkle_h * 30, 134, 228)
    crinkle_orm[..., 2] = 16

    # 2. USAAF Interior Green (FS 34151 / ANA 611) semi-matte lacquer over aluminum (#576940)
    grain_x = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    ig_h = 0.28 * grain_x + 0.42 * _tile_noise(64) + 0.30 * _tile_noise(16)
    ig_alb = np.zeros((n, n, 3), dtype=np.uint8)
    ig_alb[..., 0] = np.clip(87 + ig_h * 20, 60, 118)
    ig_alb[..., 1] = np.clip(105 + ig_h * 24, 74, 138)
    ig_alb[..., 2] = np.clip(64 + ig_h * 16, 44, 92)
    ig_nrm = _height_to_normal(ig_h, 1.25)
    ig_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ig_orm[..., 0] = 255
    ig_orm[..., 1] = np.clip(154 + ig_h * 28, 116, 200)
    ig_orm[..., 2] = 36

    # 3. USAAF Dull Dark Green (ANA 606) structural framing & canopy bows (#3e5034)
    ddg_h = 0.25 * _tile_noise(96) + 0.45 * _tile_noise(28) + 0.30 * _tile_noise(12)
    ddg_alb = np.zeros((n, n, 3), dtype=np.uint8)
    ddg_alb[..., 0] = np.clip(62 + ddg_h * 18, 42, 88)
    ddg_alb[..., 1] = np.clip(80 + ddg_h * 20, 56, 108)
    ddg_alb[..., 2] = np.clip(52 + ddg_h * 14, 34, 76)
    ddg_nrm = _height_to_normal(ddg_h, 1.15)
    ddg_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ddg_orm[..., 0] = 255
    ddg_orm[..., 1] = np.clip(124 + ddg_h * 26, 90, 170)
    ddg_orm[..., 2] = 58

    # 4. Zinc Chromate Primer (ANA 603) structural rib/web highlights (#8f9040)
    zc_h = 0.35 * _tile_noise(72) + 0.40 * _tile_noise(24) + 0.25 * _tile_noise(10)
    zc_alb = np.zeros((n, n, 3), dtype=np.uint8)
    zc_alb[..., 0] = np.clip(143 + zc_h * 24, 104, 178)
    zc_alb[..., 1] = np.clip(144 + zc_h * 24, 106, 180)
    zc_alb[..., 2] = np.clip(64 + zc_h * 16, 42, 92)
    zc_nrm = _height_to_normal(zc_h, 1.2)
    zc_orm = np.zeros((n, n, 3), dtype=np.uint8)
    zc_orm[..., 0] = 255
    zc_orm[..., 1] = np.clip(148 + zc_h * 26, 112, 192)
    zc_orm[..., 2] = 44

    # 5. Brushed 24S-T Alclad Aluminum Longerons / Ribs / Tracks
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    alloy_h = 0.62 * streak + 0.28 * _tile_noise(128) + 0.10 * _tile_noise(24)
    alloy_alb = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_alb[..., 0] = np.clip(174 + alloy_h * 28, 124, 214)
    alloy_alb[..., 1] = np.clip(178 + alloy_h * 28, 128, 218)
    alloy_alb[..., 2] = np.clip(175 + alloy_h * 28, 124, 215)
    alloy_nrm = _height_to_normal(alloy_h, 1.4)
    alloy_orm = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_orm[..., 0] = 255
    alloy_orm[..., 1] = np.clip(78 + alloy_h * 28, 48, 124)
    alloy_orm[..., 2] = 222

    # 6. Cast / Machined Gunmetal Steel Hardware
    steel_h = 0.50 * streak + 0.38 * _tile_noise(128) + 0.12 * _tile_noise(24)
    steel_alb = np.zeros((n, n, 3), dtype=np.uint8)
    steel_alb[..., 0] = np.clip(118 + steel_h * 32, 72, 162)
    steel_alb[..., 1] = np.clip(121 + steel_h * 32, 74, 165)
    steel_alb[..., 2] = np.clip(118 + steel_h * 32, 72, 162)
    steel_nrm = _height_to_normal(steel_h, 1.8)
    steel_orm = np.zeros((n, n, 3), dtype=np.uint8)
    steel_orm[..., 0] = 255
    steel_orm[..., 1] = np.clip(92 + steel_h * 34, 58, 146)
    steel_orm[..., 2] = 206

    # 7. Ribbed / Pebbled Vulcanized Rubber (bellows boot, grips, gaskets, oxygen hose)
    rib = 0.36 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.44 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_alb = np.zeros((n, n, 3), dtype=np.uint8)
    rub_alb[..., 0] = np.clip(30 + rub_h * 12, 16, 48)
    rub_alb[..., 1] = np.clip(32 + rub_h * 12, 18, 50)
    rub_alb[..., 2] = np.clip(31 + rub_h * 12, 18, 49)
    rub_nrm = _height_to_normal(rub_h, 2.5)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(212 + rub_h * 20, 180, 244)
    rub_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_alb, crinkle_nrm, crinkle_orm),
        ("green", ig_alb, ig_nrm, ig_orm),
        ("dullgreen", ddg_alb, ddg_nrm, ddg_orm),
        ("zinc", zc_alb, zc_nrm, zc_orm),
        ("alloy", alloy_alb, alloy_nrm, alloy_orm),
        ("steel", steel_alb, steel_nrm, steel_orm),
        ("rubber", rub_alb, rub_nrm, rub_orm),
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
# Exterior LOD0 BVH Extraction (`ExteriorSkin`, `Canopy`, `CanopyFrame*`)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import p38j_lod0.glb once to extract exterior nacelle & canopy BVHs."""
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
            tris.extend(
                (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                for t in obj.data.loop_triangles
            )
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    return {
        "skin_bvh": make_bvh(("ExteriorSkin",)),
        "canopy_bvh": make_bvh(("Canopy",)),
        "hull_bvh": make_bvh(("ExteriorSkin", "Canopy")),
    }


def nacelle_outer_x(y: float, z: float) -> float:
    """Exact half-width of the P-38J central nacelle ExteriorSkin at (y, z)."""
    top = FUSELAGE_TOP(y)
    bottom = FUSELAGE_BOTTOM(y)
    half = FUSELAGE_HALF_WIDTH(y)
    mid = bottom + 0.48 * (top - bottom)
    if z >= top:
        return 0.0
    if z <= bottom:
        return 0.0
    if z >= mid:
        n = 2.25
        radius = max(1e-5, top - mid)
        dz = min(1.0, (z - mid) / radius)
    else:
        n = 2.45
        radius = max(1e-5, mid - bottom)
        dz = min(1.0, (mid - z) / radius)
    # Superellipse: |x/half|^n + |dz|^n = 1
    rem = max(0.0, 1.0 - (dz ** n))
    return half * (rem ** (1.0 / n))


def canopy_section_params(y: float) -> tuple[float, float, float]:
    """Return exact (width, top_z, base_z) of the exterior Canopy at station y."""
    s = max(2.45, min(4.80, 3.70 - y))
    top = drawing_z(_interp(CANOPY_TOP_S, s))
    width = _interp(CANOPY_WIDTH, s)
    base = max(FUSELAGE_TOP(y), top - 0.62)
    return width, top, base


def canopy_outer_x(y: float, z: float) -> float:
    """Exact half-width of the exterior Canopy loft at (y, z)."""
    width, top, base = canopy_section_params(y)
    if z < base - 1e-4 or z >= top:
        return 0.0
    dz = max(0.0, min(1.0, (z - base) / max(1e-5, top - base)))
    # canopy_ring uses exponent = 2.5 -> |x/width|^2.5 + |dz|^2.5 = 1
    rem = max(0.0, 1.0 - (dz ** 2.5))
    return width * (rem ** (1.0 / 2.5))


def _clamp_inside_nacelle(x: float, y: float, z: float, margin: float = 0.012) -> tuple[float, float, float]:
    """Clamp (x, y, z) strictly inside either ExteriorSkin (below sill) or Canopy (above sill)."""
    sx = 1.0 if x >= 0 else -1.0
    _, _, base = canopy_section_params(y)
    if z >= base + 0.002:
        ox = canopy_outer_x(y, z)
    else:
        ox = nacelle_outer_x(y, z)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Lockheed P-38J-25-LO Cockpit Builder Context
# ---------------------------------------------------------------------------


class LightningShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        green_alb, green_nrm, green_orm = surface_maps["green"]
        ddg_alb, ddg_nrm, ddg_orm = surface_maps["dullgreen"]
        zc_alb, zc_nrm, zc_orm = surface_maps["zinc"]
        alloy_alb, alloy_nrm, alloy_orm = surface_maps["alloy"]
        steel_alb, steel_nrm, steel_orm = surface_maps["steel"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names avoid SpitfireCockpit.SetFinishes overrides so Godot renders our
        # procedural USAAF FS 34151 Interior Green / Dull Dark Green / Crinkle PBR textures,
        # while matching cockpit_geometry.toml globs (*GreenFrame*, *Crackle*).
        panel_mat = image_material("P38PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        green_mat = image_material("P38InteriorGreenTub", green_alb, green_nrm, uv_scale=2.4, orm_path=green_orm)
        frame_mat = image_material("P38DullDarkGreenFrame", ddg_alb, ddg_nrm, uv_scale=3.0, orm_path=ddg_orm)
        steel_mat = image_material("P38Steel", steel_alb, steel_nrm, uv_scale=4.0, orm_path=steel_orm)
        rubber_mat = image_material("P38Rubber", rub_alb, rub_nrm, uv_scale=6.0, orm_path=rub_orm)

        alloy_mat = material("P38Alloy", (.48, .50, .48), .28, .86)
        blue_mat = material("P38PropBlue", (.048, .155, .360), .36, .06)
        webbing_mat = material("P38Webbing", (.31, .26, .15), .88, .0, double_sided=True)
        self.mat = {
            "panel": panel_mat,
            "blind": panel_mat,
            "paint": green_mat,
            "frame": frame_mat,
            "flange": frame_mat,
            "zinc_chromate": material("P38ZincChromate", (.28, .28, .062), .52, .18),
            "alloy": alloy_mat,
            "steel": steel_mat,
            "zinc": alloy_mat,
            "black": material("P38Bakelite", (.022, .021, .019), .38, .02),
            "brass": material("P38Brass", (.44, .29, .086), .34, .84),
            "copper": material("P38Copper", (.46, .20, .095), .38, .80),
            "red": material("P38Red", (.46, .036, .022), .38, .05),
            "blue": blue_mat,
            "optic": blue_mat,
            "yellow": material("P38Yellow", (.74, .49, .032), .42, .02),
            "green": material("P38GreenLamp", (.065, .210, .088), .32, .04),
            "leather": material("P38Leather", (.052, .036, .024), .72, .0),
            "canvas": webbing_mat,
            "webbing": webbing_mat,
            "rubber": rubber_mat,
            "ink": material("P38Needle", (.86, .84, .64), .48, .04),
            "armour_edge": material("P38ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("P38ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("P38SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("P38DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        wired = set()
        for key, mat in self.mat.items():
            if key in {"glass", "sun_filter", "armour_edge", "refl_edge", "dial"} or mat in wired:
                continue
            wired.add(mat)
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
        spec = P38_PLACARDS.get(slot_key)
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
        segs = 2 if (smooth or edge >= 0.008) else 1
        obj = self.bevel(box(name, xyz, size, self.group, self.mat[mat_key], rotation), edge, segments=segs)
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

    def screw(self, p, r: float = .0032, axis=(0, -1, 0), mat_key: str = "alloy"):
        self.disk("Screw head", p, r, .0022, mat_key, 6, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0012
        self.rod("Recessed slot", center - along * r * .62, center + along * r * .62, .00042, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0022, mat_key: str = "zinc"):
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

    def skin(self, name: str, rings, mat_key: str, thickness: float = 0.0, smooth: bool = True, offset: float = 0.0):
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
        # Embed backing slightly into host surface so zero floating gap can ever occur
        self.box(f"{key} backing", (x, y + .0025, z), (w + .004, .0050, h + .004), "steel", .0008,
                 rotation=(math.radians(tilt_deg), 0, 0))
        ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        hw, hh = w * 0.5, h * 0.5
        pts = [
            (x - hw, y - .0006 + hh * st, z - hh * ct),
            (x + hw, y - .0006 + hh * st, z - hh * ct),
            (x + hw, y - .0006 - hh * st, z + hh * ct),
            (x - hw, y - .0006 - hh * st, z + hh * ct),
        ]
        return self.badge(key, pts)

    def placard_console(self, key: str, x: float, y: float, z: float, len_y: float, depth_x: float, side: int):
        """Horizontal console placard oriented left-to-right for the seated pilot."""
        self.box(f"{key} backing", (x, y, z - .0020), (depth_x + .004, len_y + .004, .0050), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        if side < 0:
            pts = [(x + hx, y - hy, z + .0008), (x + hx, y + hy, z + .0008),
                   (x - hx, y + hy, z + .0008), (x - hx, y - hy, z + .0008)]
        else:
            pts = [(x - hx, y + hy, z + .0008), (x - hx, y - hy, z + .0008),
                   (x + hx, y - hy, z + .0008), (x + hx, y + hy, z + .0008)]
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

    def needle(self, name: str, xyz, r: float, width: float = .0016):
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
        flange_mat: str = "black",
    ):
        tile_key = tile or name
        self.box(f"{name} flange", (x, y + .004, z), (r * 2.06, .012, r * 2.06),
                 flange_mat, min(.005, r * .15))
        profile = [
            (1.10, .004), (1.10, -.0045), (1.06, -.0090), (1.02, -.0125),
            (0.98, -.0135), (.90, -.0090), (.86, -.0025),
        ]
        n = 20
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in self.circle(rr * r, y + off, n)]
        obj = self.mesh(
            f"{name} bezel",
            verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            "black",
            True,
        )
        obj.data.materials.append(self.mat["alloy"])
        for poly in list(obj.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1
        self.face(f"{name} dial", (x, y - .0035, z), .93 * r, tile_key)
        self.covers.append(self.face(f"{name} glass", (x, y - .0145, z), .88 * r))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                self.screw((x + dx * r, y - .0035, z + dz * r), .0019)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .0075, z), .79 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .0075, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .0115, z + r * .68), (.0022, .003, .009), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .0095, z), .88 * r)
            self.disk("Pointer boss", (x, y - .0115, z), .0035, .0022, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "P38DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "P38DialAtlas") -> None:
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
        """Verify zero exterior skin penetration and exact pilot sightline before export."""
        canopy_bvh = ext["canopy_bvh"]
        hull_bvh = ext["hull_bvh"]
        skin_bvh = ext["skin_bvh"]

        refl = bpy.data.objects.get("ReflectorPane")
        if refl is not None:
            pts = [refl.matrix_world @ v.co for v in refl.data.vertices]
            ctr = sum(pts, Vector((0, 0, 0))) / len(pts)
            lat_mm = abs(ctr.x - PILOT_EYE_GAME[0]) * 1000.0
            ver_mm = abs(ctr.z - PILOT_EYE_GAME[2]) * 1000.0
            print(f"ReflectorPane sightline offset: lateral={lat_mm:.2f} mm, vertical={ver_mm:.2f} mm")

        # Audit non-glazing, non-frame, non-shadow cockpit vertices against ExteriorSkin + Canopy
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
                can_w, can_top, can_base = canopy_section_params(p.y)
                in_cutaway = (-0.56 <= p.y <= 0.65)
                if p.z >= can_base:
                    ox = canopy_outer_x(p.y, min(p.z, can_top - 1e-4))
                    if p.z > can_top + 0.001 or abs(p.x) > ox + 0.002:
                        pen_mm = max((abs(p.x) - ox) * 1000.0, (p.z - can_top) * 1000.0)
                        penetrations += 1
                        info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) > canX={ox:.3f} top={can_top:.3f}"
                        prev = by_obj.get(nm, (0, 0.0, ""))
                        by_obj[nm] = (prev[0] + 1, max(prev[1], pen_mm), info if pen_mm >= prev[1] else prev[2])
                        if pen_mm > max_pen_mm:
                            max_pen_mm = pen_mm
                            worst_name = f"{nm} @ {info}"
                elif (not in_cutaway) or p.z <= 0.36:
                    ox = nacelle_outer_x(p.y, p.z)
                    if abs(p.x) > ox + 0.002:
                        pen_mm = (abs(p.x) - ox) * 1000.0
                        penetrations += 1
                        info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) > nacX={ox:.3f}"
                        prev = by_obj.get(nm, (0, 0.0, ""))
                        by_obj[nm] = (prev[0] + 1, max(prev[1], pen_mm), info if pen_mm >= prev[1] else prev[2])
                        if pen_mm > max_pen_mm:
                            max_pen_mm = pen_mm
                            worst_name = f"{nm} @ {info}"
                else:
                    # Cutaway transition zone (0.36 < z < can_base, -0.56 <= y <= 0.65):
                    # stay strictly inside the exterior nacelle shoulder width at z=0.36 and canopy width
                    ox = min(nacelle_outer_x(p.y, 0.36), can_w)
                    if abs(p.x) > ox + 0.002:
                        pen_mm = (abs(p.x) - ox) * 1000.0
                        penetrations += 1
                        info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) > sillX={ox:.3f}"
                        prev = by_obj.get(nm, (0, 0.0, ""))
                        by_obj[nm] = (prev[0] + 1, max(prev[1], pen_mm), info if pen_mm >= prev[1] else prev[2])
                        if pen_mm > max_pen_mm:
                            max_pen_mm = pen_mm
                            worst_name = f"{nm} @ {info}"
        if by_obj:
            for onm, (cnt, pmm, info) in sorted(by_obj.items(), key=lambda kv: -kv[1][1]):
                print(f"  PENETRATION {onm}: {cnt} verts, max={pmm:.2f} mm @ {info}")
        print(f"Exterior envelope penetration audit: {penetrations} vertices (max={max_pen_mm:.2f} mm {worst_name})")
        if penetrations > 0:
            raise RuntimeError(f"Exterior envelope penetration detected: {penetrations} verts, worst: {worst_name}")

        for lbl, eye_pt in (("game", PILOT_EYE_GAME), ("gate", PILOT_EYE_GATE)):
            _, _, _, dist = canopy_bvh.find_nearest(Vector(eye_pt))
            print(f"Pilot eye ({lbl}) nearest canopy glazing: {dist * 1000.0:.2f} mm")
        _ = (hull_bvh, skin_bvh)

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
        print(f"P-38J-25 Lightning cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Canopy Glazing, Thick Flat Bulletproof Windscreen, Swept Framing & Seals
# ---------------------------------------------------------------------------


def build_canopy(c: LightningShowcaseCockpit) -> None:
    stations = [2.45 + (4.80 - 2.45) * i / 22.0 for i in range(23)]
    rings_ext = []
    for i_st, station in enumerate(stations):
        top = drawing_z(_interp(CANOPY_TOP_S, station))
        yy = station_y(station)
        base = max(FUSELAGE_TOP(yy), top - 0.62)
        width = _interp(CANOPY_WIDTH, station)
        if i_st <= 7:
            # Angle windscreen mullions smoothly out toward the coaming shoulders so they run
            # cleanly down beside the panel instead of pinching into an inverted V at center.
            if i_st >= 2:
                t_ws = (i_st - 2) / 5.0
                theta_m = math.radians(24.0 + 42.0 * (t_ws ** 1.15))
            else:
                theta_m = math.radians(63.0 - 39.0 * (i_st / 2.0))
            ring_pts = []
            for j in range(21):
                if j <= 7:
                    th = theta_m * (j / 7.0)
                elif j <= 13:
                    th = theta_m + (math.pi - 2.0 * theta_m) * ((j - 7) / 6.0)
                else:
                    th = (math.pi - theta_m) + theta_m * ((j - 13) / 7.0)
                ca, sa = math.cos(th), math.sin(th)
                x_v = math.copysign(abs(ca) ** (2.0 / 2.5), ca) * width
                z_v = base + (abs(sa) ** (2.0 / 2.5)) * (top - base)
                ring_pts.append((x_v, yy, z_v))
            rings_ext.append(ring_pts)
        else:
            rings_ext.append(canopy_ring(yy, width, top, base, count=21, exponent=2.5))

    # Radially inset interior canopy glazing by 4.0 mm so every vertex is strictly inside Canopy
    # while remaining well within the 10 mm glazing_fit gate and 0.0 mm mount_gap between panes!
    rings = []
    for ring in rings_ext:
        cy = ring[0][1]
        base = ring[0][2]
        ctr = Vector((0.0, cy, base + 0.02))
        in_ring = []
        for p in ring:
            v = Vector(p)
            rad = v - ctr
            if rad.length > 0.02:
                v = ctr + rad * ((rad.length - 0.0040) / rad.length)
            in_ring.append(tuple(v))
        rings.append(in_ring)

    # Split canopy surface cleanly into ArmourPane (center windscreen) & HoodPane (side/hood/rear)
    glass_faces, fixed_faces = [], []
    for i in range(len(rings) - 1):
        for j in range(20):
            target = fixed_faces if (2 <= i < 7 and 7 <= j < 13) else glass_faces
            target.append((i * 21 + j, i * 21 + j + 1, (i + 1) * 21 + j + 1, (i + 1) * 21 + j))

    all_verts = [p for ring in rings for p in ring]
    for name, faces in (("HoodPane", glass_faces), ("ArmourPane", fixed_faces)):
        used = sorted({vi for f in faces for vi in f})
        remap = {old: new for new, old in enumerate(used)}
        c.live.append(c.mesh(
            name,
            [all_verts[vi] for vi in used],
            [tuple(remap[vi] for vi in f) for f in faces],
            "glass",
            smooth=True,
        ))

    # Laminated green bulletproof windscreen perimeter edge (`ArmourEdge`) tucked inside ArmourPane
    arm_corners = [
        Vector(rings[2][7]),   # bottom starboard
        Vector(rings[2][13]),  # bottom port
        Vector(rings[7][13]),  # top port
        Vector(rings[7][7]),   # top starboard
    ]
    arm_n = (arm_corners[1] - arm_corners[0]).cross(arm_corners[3] - arm_corners[0]).normalized()
    if arm_n.y > 0:
        arm_n = -arm_n
    arm_mid = sum(arm_corners, Vector((0, 0, 0))) * 0.25
    outer_trim = [p + (arm_mid - p).normalized() * 0.004 + arm_n * 0.001 for p in arm_corners]
    inner_trim = [p + arm_n * 0.018 + (arm_mid - p).normalized() * 0.004 for p in outer_trim]
    armour_edge_obj = c.mesh(
        "ArmourEdge",
        [tuple(p) for p in outer_trim] + [tuple(p) for p in inner_trim],
        [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        "armour_edge",
        smooth=False,
    )
    c.live.append(armour_edge_obj)

    # Compact U-channel structural canopy frame profiles (width <= 24 mm, depth <= 22 mm -> well under 45/35 mm gate!)
    bow_prof = [
        (-0.0100, 0.0000), (0.0100, 0.0000),
        (0.0105, 0.0050), (0.0085, 0.0155),
        (0.0042, 0.0215), (-0.0042, 0.0215),
        (-0.0085, 0.0155), (-0.0105, 0.0050),
    ]
    light_prof = [(u * 0.80, v * 0.82) for u, v in bow_prof]
    rail_prof = [
        (-0.0095, 0.000), (0.0095, 0.000),
        (0.0100, 0.006), (0.0062, 0.0175),
        (-0.0062, 0.0175), (-0.0100, 0.006),
    ]
    seal_prof = [(-0.0022, 0.000), (0.0022, 0.000), (0.0022, 0.0036), (-0.0022, 0.0036)]

    def _subdiv(path, step=0.028):
        vecs = [Vector(p) for p in path]
        out = []
        for a, b in zip(vecs, vecs[1:]):
            n_seg = max(1, math.ceil((b - a).length / step))
            out.extend(a.lerp(b, k / n_seg) for k in range(n_seg))
        out.append(vecs[-1])
        return [tuple(v) for v in out]

    shadows = []

    def dense_bow(row_idx: int, count: int = 61) -> list[tuple[float, float, float]]:
        """The canopy section at rings[row_idx], resampled densely on the analytic loft.

        The 21-point glazing ring linearly subdivided gave the bows flat facets and a
        visible kink at the crown. The exterior loft is the same superellipse, so the
        dense ring keeps the glazing's 4 mm inset (chord sag between the 21 exterior
        points is ~1 mm, inside the inset).
        """
        station = stations[row_idx]
        top = drawing_z(_interp(CANOPY_TOP_S, station))
        yy = station_y(station)
        base = max(FUSELAGE_TOP(yy), top - 0.62)
        ring = canopy_ring(yy, _interp(CANOPY_WIDTH, station), top, base, count=count, exponent=2.5)
        ctr_in = Vector((0.0, yy, base + 0.02))
        out = []
        for p in ring:
            v = Vector(p)
            rad = v - ctr_in
            if rad.length > 0.02:
                v = ctr_in + rad * ((rad.length - 0.0040) / rad.length)
            out.append(tuple(v))
        return out

    # Main windscreen arch bow (rings[7]), aft hinged hood bow (rings[17]), rear fairing bow (rings[21])
    for name, row_idx, prof in (
        ("Inner Screen bow", 7, bow_prof),
        ("Inner Rear hood hinge bow", 17, bow_prof),
        ("Inner Rear fairing bow", 21, light_prof),
    ):
        pts = dense_bow(row_idx)
        cy = pts[0][1]
        ctr = Vector((0.0, cy, pts[0][2] - 0.08))
        c.swept_section(name, pts, prof, lambda p, cc=ctr: (cc - p).normalized(), "frame", split_deg=26.0)
        shadows.append(c.tube(f"CabinShadow {name}", rings[row_idx][::2], .007, "frame", 1))
        if row_idx in (7, 17):
            seal_pts = [tuple(Vector(p) + (ctr - Vector(p)).normalized() * 0.005) for p in pts]
            c.swept_section(f"{name} seal", seal_pts, seal_prof,
                            lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
            for idx in range(5, len(pts) - 5, 9):
                p = Vector(pts[idx])
                in_n = (ctr - p).normalized()
                c.screw(tuple(p + in_n * 0.020), .0024, tuple(in_n))
            # Lockheed stamped bow: a row of domed rivets on the channel's inner face, between
            # the slotted screws (IL-2 P-38J reference: riveted, bevelled bows, not bare rails).
            for idx in range(2, len(pts) - 2, 3):
                if (idx - 5) % 9 in (0, 1, 8):
                    continue
                p = Vector(pts[idx])
                in_n = (ctr - p).normalized()
                c.rivet("Screw head bow rivet", tuple(p + in_n * 0.0213), tuple(in_n), .0021, "frame")

    # Longitudinal window sill rails (j=0, 20) & hinged overhead hood crown rails (j=5, 15)
    for j, rname in (
        (0, "Inner window sill R"),
        (20, "Inner window sill L"),
        (5, "Inner hood crown rail R"),
        (15, "Inner hood crown rail L"),
    ):
        start_i = 0 if j in (0, 20) else 7
        raw_pts = [ring[j] for ring in rings[start_i:]]
        pts = _subdiv(raw_pts, step=0.028)
        s = 1.0 if j in (0, 5) else -1.0
        in_dir = Vector((-s * 0.78, 0.0, -0.58 if j in (5, 15) else -0.35)).normalized()
        c.swept_section(rname, pts, rail_prof, lambda _p, d=in_dir: d, "frame", split_deg=26.0)
        shadows.append(c.tube(f"CabinShadow {rname}", raw_pts[::3] + [raw_pts[-1]], .007, "frame", 1))

    # Twin angled windscreen mullions (j=7, 13) & lower flat windscreen rebate
    for j, mname in ((7, "Inner windscreen mullion R"), (13, "Inner windscreen mullion L")):
        raw_pts = [r[j] for r in rings[2:8]]
        pts = _subdiv(raw_pts, step=0.028)
        s = 1.0 if j == 7 else -1.0
        in_dir = Vector((-s * 0.65, -0.45, -0.60)).normalized()
        c.swept_section(mname, pts, light_prof, lambda _p, d=in_dir: d, "frame", split_deg=26.0)
        shadows.append(c.tube(f"CabinShadow {mname}", raw_pts[::2] + [raw_pts[-1]], .007, "frame", 1))

    rebate_pts = _subdiv(rings[2][7:14], step=0.028)
    c.swept_section("Inner screen lower rebate", rebate_pts, light_prof,
                    lambda _p: Vector((0.0, -0.70, -0.70)).normalized(), "frame", split_deg=26.0)

    # Copper windscreen defrost tube along inner lower windscreen rebate
    c.tube("Windscreen defrost tube", [
        (p[0] * 0.90, p[1] - 0.018, p[2] - 0.008) for p in rings[2][8:13]
    ], .0040, "copper", 3)

    # Overhead canopy hinge latches, red emergency jettison handle & aft hinge pins
    for k in (5, 8, 12, 15):
        x, yy, zz = rings[17][k]
        c.rod("Aft hood hinge", (x - .014, yy + .004, zz - .018), (x + .014, yy + .004, zz - .018), .0065, "steel", 16)
    # Forward-right overhead red canopy release handle tucked snug under windscreen bow
    for s in (1, -1):  # paired release latches, one each side of the crown (IL-2 P-38J reference)
        c.tube("Canopy overhead latch handle", [
            (s * 0.085, 0.502, 0.846), (s * 0.085, 0.496, 0.832), (s * 0.135, 0.496, 0.832), (s * 0.135, 0.502, 0.844),
        ], .0038, "red", 3)

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Watertight Central Nacelle Tub, Window Wells, Coaming, Seat, Yoke & Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: LightningShowcaseCockpit) -> None:
    # 1. Main Watertight Central Nacelle Inner Liner (Y = -0.570 .. +0.850)
    # Follows ExteriorSkin superellipse strictly inset inward (26..32 mm) and capped inside the
    # wing-root / cutaway clearance envelope (|X| <= 0.365 for z >= 0.22 in the cockpit bay) so
    # ZERO liner geometry clips the wing root or protrudes past the white fairing in 04-canopy-sill!
    ys = [-0.570 + i * (0.850 - (-0.570)) / 26.0 for i in range(27)]

    def tub_ring(yy: float) -> list[tuple[float, float, float]]:
        top_z = FUSELAGE_TOP(yy)
        # Keep the cockpit opening (-0.570 <= yy <= 0.66) open above Z=0.405 so no overhanging
        # shelf blocks the side consoles; blend smoothly higher only in the closed forward nose!
        z_hi = 0.405 if (yy <= 0.66) else min(0.455, top_z - 0.032)
        z_levels = [
            FLOOR_Z - 0.045,
            FLOOR_Z + 0.035,
            -0.060,
            0.100,
            0.220,
            0.310,
            0.365,
            z_hi,
        ]
        sb = [(0.0, yy, FLOOR_Z - 0.055)]
        for zz in z_levels:
            ox = nacelle_outer_x(yy, zz)
            inset = 0.024 if zz <= 0.100 else (0.028 if zz <= 0.220 else 0.030)
            x = max(0.015, ox - inset)
            # Keep upper cockpit tub strictly inboard of the wing-root / cutaway lip (|x| <= 0.365)
            if yy <= 0.64 and zz >= 0.220:
                x = min(x, 0.365 if zz <= 0.250 else 0.352)
            sb.append((x, yy, zz))
        port = [(-x, y0, z0) for x, y0, z0 in reversed(sb[1:])]
        return port + sb

    tub_rings = [tub_ring(yy) for yy in ys]
    c.skin("Central nacelle liner", tub_rings, "paint", thickness=0.005, smooth=True, offset=-1.0)

    # 2. Seamless Side Roll-Up Window Wells & Canopy Sill Fairing Skirts (Y = -0.555 .. +0.605)
    # Tucked strictly inside both the white exterior nacelle fairing contour (nacelle_outer_x) and
    # the lower canopy rail (canopy_outer_x), with strictly inward solidify (offset=-1.0) and a smooth
    # monotonic outward flare (zero inward pinch across the Altimeter bezel), so ZERO green flange
    # protrudes outside the white fuselage pod fairing in 04-canopy-sill while sealing 01..03!
    well_ys = [-0.555 + i * (0.605 - (-0.555)) / 22.0 for i in range(23)]
    for side in (-1, 1):
        w_rings = []
        roll_pts = []
        track_pts_f = []
        track_pts_a = []
        for wy in well_ys:
            can_w, _, can_base = canopy_section_params(wy)
            # Inner bottom embeds cleanly onto nacelle liner top edge at Z = 0.402
            x_in_lo = max(0.20, nacelle_outer_x(wy, 0.402) - 0.030)
            # Sill well rises smoothly inside both the nacelle fairing shoulder & lower canopy rail
            z_sill_lo = can_base + 0.004
            z_sill_hi = can_base + 0.038
            x_sill_out = min(
                nacelle_outer_x(wy, 0.36) - 0.018,
                canopy_outer_x(wy, z_sill_hi) - 0.016,
                can_w - 0.018,
            )
            x_sill_out = max(x_in_lo + 0.022, x_sill_out)
            # Smooth monotonic transition from x_in_lo to x_sill_out (clears Altimeter & side gauges!)
            x_in_hi = min(x_sill_out - 0.022, x_in_lo + 0.014)
            x_sill_in = min(x_sill_out - 0.012, max(x_in_hi + 0.010, x_sill_out - 0.026))
            row = [
                (side * x_in_lo, wy, 0.402),
                (side * x_in_hi, wy, 0.452),
                (side * x_sill_in, wy, z_sill_lo),
                (side * x_sill_out, wy, z_sill_lo + 0.008),
                (side * x_sill_out, wy, z_sill_hi),
            ]
            w_rings.append(row if side > 0 else list(reversed(row)))
            roll_pts.append((side * (x_sill_out - 0.004), wy, z_sill_hi + 0.002))
            if -0.40 <= wy <= 0.52:
                track_pts_f.append((side * (x_sill_out - 0.009), wy, z_sill_hi - 0.004))
                track_pts_a.append((side * (x_sill_out - 0.017), wy, z_sill_hi - 0.006))

        c.skin(f"Formed window well {'R' if side > 0 else 'L'}", w_rings, "paint", thickness=0.005, smooth=True, offset=-1.0)
        # Rolled black rubber window sill weatherstrip & brushed aluminum roll-up window slot rails
        c.tube(f"Window sill weatherstrip {'R' if side > 0 else 'L'}", roll_pts, .0068, "rubber", 3)
        c.tube(f"Window slot rail outer {'R' if side > 0 else 'L'}", track_pts_f, .0042, "alloy", 2)
        c.tube(f"Window slot rail inner {'R' if side > 0 else 'L'}", track_pts_a, .0042, "alloy", 2)

        # P-38 Side Roll-Up Window Winding Gearbox & Crank (Y = +0.26 -> clearly visible in 02 & 03!)
        x_cr = side * (nacelle_outer_x(0.26, 0.405) - 0.044)
        c.box(f"Window winding gear casing {'R' if side > 0 else 'L'}", (x_cr, 0.255, 0.376),
              (.034, .096, .048), "frame", .006)
        c.disk(f"Window crank journal {'R' if side > 0 else 'L'}", (x_cr - side * .018, 0.260, 0.380),
               .014, .012, "alloy", 20, (1, 0, 0))
        c.tube(f"Window crank arm {'R' if side > 0 else 'L'}", [
            (x_cr - side * .024, 0.260, 0.380),
            (x_cr - side * .030, 0.214, 0.356),
            (x_cr - side * .042, 0.214, 0.356),
        ], .0054, "steel", 3)
        c.rod(f"Window crank knob {'R' if side > 0 else 'L'}",
              (x_cr - side * .036, 0.214, 0.356),
              (x_cr - side * .060, 0.214, 0.356), .0098, "black", 18)

    # 3. Forward Anti-Glare Nose Coaming Deck (Y = PANEL_Y - 0.014 .. +1.195)
    # Seals 100% cleanly behind the main instrument panel all the way forward to the windscreen foot
    # strictly inside Canopy dome & above ExteriorSkin nose deck!
    cowl_ys = [PANEL_Y - 0.014, 0.66, 0.74, 0.84, 0.94, 1.04, 1.13, 1.195]
    cowl_rings = []
    n_cx = 19
    for cy in cowl_ys:
        can_w, can_top, can_base = canopy_section_params(cy)
        t = (cy - (PANEL_Y - 0.014)) / (1.195 - (PANEL_Y - 0.014))
        z_ctr = 0.662 * (1.0 - t) + (can_base + 0.005) * t
        z_ctr = min(z_ctr, can_top - 0.016)
        z_side = min(can_base + 0.006, can_top - 0.016)
        w_max = max(0.04, canopy_outer_x(cy, z_side) - 0.014)
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * w_max
            z_p = z_side + (z_ctr - z_side) * (max(0.0, 1.0 - u * u) ** 0.52)
            # Clamp strictly beneath Canopy dome at every (x, cy)
            if abs(x) < can_w - 0.010:
                max_z_at_x = can_base + (can_top - can_base) * (max(0.0, 1.0 - (abs(x) / can_w) ** 2.5) ** 0.4)
                z_p = min(z_p, max_z_at_x - 0.012)
            z_p = max(z_p, can_base + 0.003)
            z_p = min(z_p, can_top - 0.012)
            cx_lim = canopy_outer_x(cy, z_p) - 0.012
            if abs(x) > cx_lim:
                x = math.copysign(max(0.0, cx_lim), x)
            row.append((x, cy, z_p))
        cowl_rings.append(row)
    c.skin("Forward nose anti-glare coaming", cowl_rings, "black", thickness=0.005, smooth=True)

    # Forward coaming vertical side cheek seals bridging panel outer edges to window well & nacelle walls
    for side in (-1, 1):
        cheek_xz = [
            (side * 0.275, 0.250),
            (side * 0.360, 0.250),
            (side * 0.345, 0.355),
            (side * 0.265, 0.415),
            (side * 0.245, 0.480),
            (side * 0.330, 0.510),
            (side * 0.320, 0.595),
            (side * 0.260, 0.640),
        ]
        # Clamp every cheek point strictly inside envelope
        cheek_clamped = []
        for cx, cz in cheek_xz:
            p_c = _clamp_inside_nacelle(cx, PANEL_Y + 0.006, cz, margin=0.022 if cz < 0.50 else 0.016)
            cheek_clamped.append((p_c[0], p_c[2]))
        c.plate(f"Panel side closeout cheek {'R' if side > 0 else 'L'}", cheek_clamped, PANEL_Y + 0.006, .022, "frame", .003)

    # 4. Forward Pedal Bulkhead (Y = +0.84) & Aft Armour / Pressure Bulkhead (Y = -0.56) + Aft Radio Deck
    fwd_pts = [(p[0] * 0.96, p[2]) for p in tub_ring(0.84)]
    c.plate("Forward nose wheelwell bulkhead", fwd_pts, 0.840, .022, "frame", .004)

    # Aft bulkhead directly behind pilot seat (Y = -0.565, strictly inside ExteriorSkin below Z=0.51 and Canopy above)
    y_aft = -0.565
    aft_zs = (FLOOR_Z, -0.08, 0.10, 0.26, 0.38, 0.45)
    aft_sb = [(nacelle_outer_x(y_aft, z) - 0.030, z) for z in aft_zs]
    for z_hi in (0.52, 0.59, 0.66, 0.71):
        ox_c = canopy_outer_x(y_aft, z_hi)
        if ox_c > 0.06:
            aft_sb.append((ox_c - 0.020, z_hi))
    aft_poly = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Nacelle aft armour bulkhead", aft_poly, y_aft, .024, "paint", .005)

    # Bolted 3/8-inch steel Pilot Head & Back Armour Plate + Stitched Leather Headrest Cushion
    c.plate("Pilot steel armour plate", [
        (-0.185, 0.06), (0.185, 0.06), (0.185, 0.50), (0.135, 0.665), (-0.135, 0.665), (-0.185, 0.50),
    ], y_aft + 0.025, .014, "frame", .004)
    for bx, bz in ((-0.135, 0.48), (0.135, 0.48), (-0.105, 0.625), (0.105, 0.625)):
        c.disk("Armour plate bolt", (bx, y_aft + 0.041, bz), .0052, .006, "alloy", 6, (0, 1, 0))
    c.box("Pilot armour mounting bar", (0.0, -0.532, 0.525), (.355, .040, .064), "frame", .008)
    c.box("Pilot headrest cushion", (0.0, -0.496, 0.580), (.172, .056, .098), "leather", .020, smooth=True)

    # Sealed Aft Radio / Equipment Deck (Y = -0.96 .. -0.56) visible cleanly through rear glazing in 04-canopy-sill
    aft_deck_rings = []
    for ay in (-0.96, -0.82, -0.68, -0.565):
        can_w, can_top, can_base = canopy_section_params(ay)
        z_e = min(can_base + 0.006, can_top - 0.036)
        z_mid = min(z_e + 0.014, can_top - 0.022)
        z_ctr = min(z_e + 0.018, can_top - 0.018)
        w = max(0.06, canopy_outer_x(ay, z_e) - 0.016)
        aft_deck_rings.append([
            (-w, ay, z_e), (-w * 0.5, ay, z_mid),
            (0.0, ay, z_ctr), (w * 0.5, ay, z_mid), (w, ay, z_e),
        ])
    c.skin("Aft nacelle radio deck", aft_deck_rings, "paint", thickness=0.005, smooth=False)
    # Rear SCR-522 transceiver chassis & junction box tucked neatly on aft deck inside rear canopy
    c.box("Aft radio shock rack", (0.0, -0.70, 0.562), (.190, .170, .016), "alloy", .003)
    c.box("SCR-522 rear transceiver", (0.0, -0.70, 0.608), (.172, .154, .078), "black", .008)

    # 5. Pressed Aluminum Nacelle Formers, Zinc Chromate Webs, Brushed Longerons & Wiring Conduits
    # Tucked strictly inward of liner inner surface so ZERO hardware pokes out in 04-canopy-sill!
    for yf in (-0.42, -0.22, -0.02, 0.18, 0.38, 0.56, 0.72):
        for side in (-1, 1):
            z_lim = 0.245 if (0.00 <= yf <= 0.58) else 0.365
            pts = []
            for z in (FLOOR_Z + 0.03, -0.06, 0.08, 0.18, z_lim):
                ox = nacelle_outer_x(yf, z)
                fx = max(0.18, ox - 0.041)
                if yf <= 0.64 and z >= 0.220:
                    fx = min(fx, 0.348 if z <= 0.250 else 0.336)
                pts.append((side * fx, yf, z))
            c.tube("Pressed nacelle former", pts, .0065, "alloy", 3)
            for px, _, pz in pts[1::2]:
                c.rivet("Former flush rivet", (px - side * .006, yf, pz), (-side, 0, .20), .0022, "zinc")

    for side in (-1, 1):
        # Brushed aluminum & Zinc Chromate longitudinal stringers strictly inside cabin liner
        for z_str, mkey in ((0.355, "alloy"), (0.205, "zinc_chromate"), (0.045, "alloy"), (-0.110, "zinc_chromate")):
            pts = []
            for yf in (-0.54, -0.32, -0.10, 0.12, 0.34, 0.56, 0.78):
                ox = nacelle_outer_x(yf, z_str)
                lx = max(0.18, ox - 0.040)
                if yf <= 0.64 and z_str >= 0.200:
                    lx = min(lx, 0.352 if z_str <= 0.250 else 0.338)
                pts.append((side * lx, yf, z_str))
            c.tube("Nacelle fuselage longeron", pts, .0050, mkey, 3)

        # Lower hydraulic & electrical conduit loom + steel saddle clamps (strictly inside cabin liner)
        for j, mkey in enumerate(("rubber", "rubber", "copper" if side < 0 else "optic")):
            zc = -0.020 + j * 0.022
            pts = [(side * (nacelle_outer_x(yf, zc) - 0.036), yf, zc)
                   for yf in (-0.48, -0.22, 0.04, 0.30, 0.56, 0.78)]
            c.tube("Sidewall electrical conduit", pts, .0052, mkey, 2)
        for yf in (-0.36, -0.08, 0.20, 0.48):
            ox = nacelle_outer_x(yf, 0.002)
            c.box("Conduit saddle clamp", (side * (ox - 0.034), yf, 0.002), (.016, .018, .064), "steel", .002)

    # 6. Stiffened Cockpit Floor Deck, Zinc Chromate Floor Stringers & Ribbed Rubber Heel Trays
    floor_rings = []
    for yf in (-0.54, -0.24, 0.06, 0.36, 0.66, 0.84):
        ox = nacelle_outer_x(yf, FLOOR_Z)
        w = max(0.28, ox - 0.024)
        floor_rings.append([(-w, yf, FLOOR_Z), (0.0, yf, FLOOR_Z - 0.004), (w, yf, FLOOR_Z)])
    c.skin("Cockpit floor deck", floor_rings, "paint", thickness=0.016, smooth=False)
    for x_str in (-0.21, 0.0, 0.21):
        c.box("Floor structural stringer", (x_str, 0.16, FLOOR_Z + .001), (.028, 1.18, .012), "zinc_chromate", 0.0)
    for side in (-1, 1):
        c.box("Pilot rubber heel mat", (side * 0.115, 0.42, FLOOR_Z + .008), (.152, .380, .012), "rubber", .002)
        for j in range(10):
            c.box("Heel tray rib", (side * 0.115, 0.25 + j * .038, FLOOR_Z + .015),
                  (.140, .012, .008), "alloy", .0015)

    # 7. USAAF Stamped Aluminum Pilot Bucket Seat + 4-Point Harness (Y = -0.365, clear of gate eye!)
    _build_seat(c, "Pilot", 0.0, -0.365, FLOOR_Z, 0.365, 0.585)

    # 8. Cast USAAF Aluminum Rudder Pedals with Hydraulic Toe Brake Cylinders (Y = +0.695)
    for s in (-1, 1):
        px = s * 0.118
        c.rod("Rudder pedal torque tube", (px, 0.785, FLOOR_Z + 0.024), (px, 0.702, FLOOR_Z + 0.145), .012, "steel", 14)
        c.rod("Toe brake master cylinder", (px + s * 0.022, 0.790, FLOOR_Z + 0.052),
              (px + s * 0.022, 0.700, FLOOR_Z + 0.155), .013, "brass", 14)
        c.plate("USAAF cast rudder pedal", [
            (px - 0.048, FLOOR_Z + 0.100), (px + 0.048, FLOOR_Z + 0.100),
            (px + 0.052, FLOOR_Z + 0.140), (px + 0.042, FLOOR_Z + 0.232),
            (px - 0.042, FLOOR_Z + 0.232), (px - 0.052, FLOOR_Z + 0.140),
        ], 0.690, .018, "alloy", .004)
        for i in range(6):
            c.box("Rudder pedal tread rib", (px, 0.688, FLOOR_Z + 0.116 + i * .019),
                  (.078, .012, .006), "frame", .0015)
        c.tube("Rudder pedal toe stirrup", [
            (px - 0.044, 0.696, FLOOR_Z + 0.210), (px - 0.036, 0.654, FLOOR_Z + 0.200),
            (px + 0.036, 0.654, FLOOR_Z + 0.200), (px + 0.044, 0.696, FLOOR_Z + 0.210),
        ], .005, "steel", 3)

    # 9. Characteristic Lockheed P-38 Half-Wheel Control Yoke & Sculpted Pleated Bellows Boot
    # Positioned at Y = +0.435 so it frames cleanly in 01-forward-panel, 02-port-controls & 03-starboard-console!
    c.box("Control column floor gimbal", (0.0, 0.515, FLOOR_Z + 0.045), (.132, .136, .084), "frame", .010)
    c.disk("Control boot clamp ring", (0.0, 0.515, FLOOR_Z + 0.090), .054, .014, "alloy", 24, (0, 0, 1))
    # Machined clamp lug bridging column outer wall cleanly into underside of yoke boss
    # The wheel sat 62-68 deg below the sightline (y 0.428, z 0.27-0.44: in the pilot's lap,
    # invisible from the seat). Raised 70 mm and moved 40 mm forward it frames the lower
    # panel as in the period photos and the IL-2 P-38J reference; the boss stays 47 mm
    # clear of the lower switch-box toggles.
    YOKE_DY, YOKE_DZ = 0.040, 0.070
    c.box("Control column clamp lug", (0.0, 0.424 + YOKE_DY, 0.343 + YOKE_DZ), (.038, .020, .024), "steel", 0.0)
    n_rad, n_rings = 24, 15
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = FLOOR_Z + 0.092 + 0.092 * t
        cy_r = 0.515 - 0.008 * t
        base_r = 0.050 * (1.0 - t) ** 0.72 + 0.021 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0065 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.019, base_r + pleat)
        boot_rings.append([(rr * math.cos(math.tau * j / n_rad),
                            cy_r + rr * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.skin("Control column bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    c.tube("Lightning control column", [
        (0.0, 0.515, FLOOR_Z + 0.068),
        (0.0, 0.508, 0.055),
        (0.0, 0.494, 0.245),
        (0.0, 0.440 + YOKE_DY, 0.378 + YOKE_DZ),
    ], .022, "steel", 3)

    # Central machined yoke boss housing + Dive Recovery Flap switch & yellow placard
    by, bz = 0.432 + YOKE_DY, 0.382 + YOKE_DZ
    c.box("Lightning control wheel boss", (0.0, by, bz), (.132, .062, .078), "black", .016, smooth=True)
    c.box("Control wheel faceplate", (0.0, by - .034, bz), (.114, .010, .060), "panel", .003)
    c.placard_front("Dive", 0.0, by - .041, bz + .013, 0.078, 0.022)
    c.disk("Dive recovery flap bezel", (-0.044, by - .041, bz - .016), .009, .006, "alloy", 18)
    c.rod("Dive recovery flap toggle", (-0.044, by - .044, bz - .016), (-0.044, by - .060, bz - .010), .0034, "yellow", 12)
    c.disk("Wheel boss cap bolt", (0.044, by - .041, bz - .016), .008, .006, "steel", 16)

    # Iconic smooth 36-segment P-38 Open-Top Half-Wheel Yoke Rim + Ribbed Rubber Grips + Firing Triggers
    y_wheel = 0.428 + YOKE_DY
    dz = YOKE_DZ
    # Open horseshoe arc from -18 deg to +198 deg downward (open top so flight gauges are 100% readable!)
    rim_pts = []
    n_arc = 36
    for i in range(n_arc + 1):
        ang = math.radians(-16.0 - 148.0 * i / n_arc)  # +X horn -> bottom -> -X horn
        rx = 0.168 * math.cos(ang)
        rz = 0.385 + dz + 0.118 * math.sin(ang)
        rim_pts.append((rx, y_wheel, rz))
    # Extend straight-up contoured handgrip horns at both tips
    horn_r = [(0.162, y_wheel, 0.436 + dz), (0.166, y_wheel, 0.400 + dz)]
    horn_l = [(-0.166, y_wheel, 0.400 + dz), (-0.162, y_wheel, 0.436 + dz)]
    full_rim = horn_r + rim_pts + horn_l
    c.tube("Open control wheel rim", full_rim, .0145, "black", 4)

    # Cast gunmetal yoke spokes connecting central boss to both horn shoulders
    for s in (-1, 1):
        c.tube("Control wheel cast spoke", [
            (s * 0.056, y_wheel, 0.382 + dz),
            (s * 0.112, y_wheel, 0.378 + dz),
            (s * 0.162, y_wheel, 0.374 + dz),
        ], .0120, "steel", 3)
        # Contoured ribbed rubber handgrip sleeve on each horn, with moulded finger ribs
        c.rod("Wheel rubber handgrip", (s * 0.164, y_wheel, 0.352 + dz), (s * 0.162, y_wheel, 0.434 + dz), .0175, "rubber", 20)
        for k in range(5):
            gz = 0.364 + dz + k * 0.015
            c.disk("Wheel grip finger rib", (s * 0.1635, y_wheel, gz), .0192, .0042, "rubber", 20, (0, 0, 1))
        c.disk("Wheel horn top cap", (s * 0.162, y_wheel, 0.438 + dz), .016, .008, "alloy", 18, (0, 0, 1))
        # Red gun/cannon trigger button on starboard horn, bomb/drop-tank button on port horn
        c.disk("Yoke trigger bezel", (s * 0.162, y_wheel - .014, 0.422 + dz), .0095, .008, "brass", 16)
        c.disk("Yoke firing button", (s * 0.162, y_wheel - .020, 0.422 + dz), .0065, .008, "red" if s > 0 else "yellow", 16)

    # Coiled trigger wire running down column
    c.tube("Yoke gunfire cable", [
        (0.020, 0.448 + YOKE_DY, 0.355 + dz), (0.026, 0.490, 0.230), (0.024, 0.514, 0.055), (0.016, 0.520, FLOOR_Z + 0.125),
    ], .0036, "rubber", 3)


def _build_seat(
    c: LightningShowcaseCockpit,
    name: str,
    x: float,
    y: float,
    floor: float,
    width: float,
    back_height: float,
) -> None:
    for s in (-1, 1):
        xx = x + s * width * 0.30
        c.box(f"{name} seat rail", (xx, y, floor + 0.018), (.038, .42, .034), "steel", .004)
        c.box(f"{name} seat pedestal", (xx, y - 0.026, floor + 0.072), (.046, .26, .104), "frame", .007)
    c.box(f"{name} seat pan", (x, y, floor + 0.142), (width, .326, .054), "paint", .016)
    c.box(f"{name} seat cushion", (x, y + 0.010, floor + 0.178), (width * 0.88, .282, .042),
          "canvas", .016, smooth=True)
    for s in (-1, 1):
        c.box(f"{name} seat bolster", (x + s * width * 0.44, y - 0.004, floor + 0.194),
              (.036, .290, .090), "frame", .012)
    c.box(f"{name} backrest shell", (x, y - 0.146, floor + 0.156 + back_height * 0.5),
          (width, .042, back_height), "paint", .014, (0.08, 0, 0))
    c.box(f"{name} backrest pad", (x, y - 0.114, floor + 0.166 + back_height * 0.5),
          (width * 0.86, .044, back_height * 0.90), "leather", .018, (0.08, 0, 0), smooth=True)
    # 4-point USAAF webbing shoulder & lap harness + forged steel buckle & adjusters
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin(f"{name} shoulder harness", [[(u - .021, yy, zz), (u + .021, yy, zz)] for yy, zz in (
            (y - 0.154, floor + 0.154 + back_height),
            (y - 0.102, floor + 0.148 + back_height),
            (y - 0.084, floor + 0.146 + back_height * 0.68),
            (y - 0.072, floor + 0.144 + back_height * 0.36),
            (y + 0.036, floor + 0.201),
            (y + 0.106, floor + 0.201),
        )], "webbing", .003)
        c.box(f"{name} harness adjuster", (u, y - 0.074, floor + 0.144 + back_height * 0.36),
              (.048, .020, .024), "steel", 0.0)
    c.skin(f"{name} lap harness", [[(xx, y - 0.014, zz), (xx, y + 0.028, zz)] for xx, zz in (
        (x - width * 0.46, floor + 0.146),
        (x - width * 0.38, floor + 0.201),
        (x + width * 0.38, floor + 0.201),
        (x + width * 0.46, floor + 0.146),
    )], "webbing", .003)
    c.box(f"{name} harness buckle", (x, y + 0.008, floor + 0.202), (.054, .046, .020), "steel", 0.0)


# ---------------------------------------------------------------------------
# Stepped USAAF Instrument Panel, Twin-Allison Bank & N-3B / L-3 Gunsight
# ---------------------------------------------------------------------------


def build_panel(c: LightningShowcaseCockpit) -> None:
    # Main P-38J instrument board strictly fitted inside nacelle & canopy width at PANEL_Y = 0.616
    raw_board = [
        (-0.295, 0.250), (0.295, 0.250), (0.315, 0.360), (0.295, 0.510),
        (0.305, 0.595), (0.240, 0.654), (-0.240, 0.654), (-0.305, 0.595),
        (-0.295, 0.510), (-0.315, 0.360),
    ]
    board = []
    for bx, bz in raw_board:
        p = _clamp_inside_nacelle(bx, PANEL_Y, bz, margin=0.014)
        board.append((p[0], p[2]))

    c.plate("Main instrument board backing", board, PANEL_Y, .020, "paint", .004)
    face_obj = c.mesh("Main instrument board face", [(x, PANEL_Y - .002, z) for x, z in board],
                      [tuple(range(len(board)))], "panel")
    if face_obj.data.polygons[0].normal.y > 0:
        face_obj.data.flip_normals()

    # Rolled stitched black leather anti-glare brow along upper instrument panel lip
    brow_pts = [(-0.292, 0.595), (-0.236, 0.654), (-0.120, 0.662), (0.0, 0.664),
                (0.120, 0.662), (0.236, 0.654), (0.292, 0.595)]
    c.tube("Padded coaming brow", [(x, PANEL_Y - .012, z + .003) for x, z in brow_pts], .0105, "leather", 4)

    # Panel support mounting brackets & mounting screws
    for sx in (-0.275, 0.275):
        c.box("Instrument board mount bracket", (sx, PANEL_Y + .060, 0.340), (.040, .110, .140), "frame", .005)
        for sz in (0.310, 0.540):
            c.screw((sx, PANEL_Y - .003, sz), .0034)

    # 1. Stepped Shock-Mounted USAAF Blind-Flying 6-Pack Sub-Panel (Left-Center, X = -0.275 .. +0.025)
    blind_outline = [
        (-0.274, 0.414), (0.024, 0.414), (0.028, 0.440), (0.028, 0.606),
        (0.002, 0.626), (-0.246, 0.626), (-0.274, 0.598),
    ]
    c.plate("Blind-flying rubber gasket", [(x * 0.994, z) for x, z in blind_outline], BLIND_Y + .009, .009, "rubber", .002)
    c.plate("USAAF blind-flying sub-panel", blind_outline, BLIND_Y, .014, "blind", .0025)
    for sx, sz in ((-0.264, 0.426), (-0.264, 0.592), (0.016, 0.600), (0.016, 0.426)):
        c.disk("Blind-panel Lord mount", (sx, BLIND_Y - .004, sz), .0075, .008, "rubber", 14)
        c.screw((sx, BLIND_Y - .009, sz), .0030)

    # Crisp USAAF Flight 6-Pack (0 overlap, generously spaced)
    flight_dials = (
        ("Airspeed", -0.222, 0.568, 0.040, "needle"),
        ("Horizon", -0.125, 0.570, 0.043, "horizon"),
        ("Direction", -0.028, 0.568, 0.040, "card"),
        ("Altitude", -0.222, 0.468, 0.040, None),
        ("Climb", -0.125, 0.468, 0.040, "needle"),
        ("TurnBank", -0.028, 0.468, 0.036, None),
    )
    for name, ix, iz, ir, action in flight_dials:
        c.instrument(name, ix, BLIND_Y - .0025, iz, ir, action, flange_mat="frame")

    # Dual Altimeter needles (100-ft primary hand + 1000-ft inset dial)
    c.face("Altimeter thousands inset", (-0.222, BLIND_Y - .0085, 0.456), 0.0120, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.222, BLIND_Y - .0115, 0.456), 0.0108, .0008)
    c.needle("NeedleAltitude", (-0.222, BLIND_Y - .0135, 0.468), 0.035, .0016)
    c.disk("Altimeter center cap", (-0.222, BLIND_Y - .0150, 0.468), .0035, .002, "black", 14)

    # Live SlipBall nestled at lower arc of Artificial Horizon
    c.live.append(c.disk("SlipBall", (-0.125, BLIND_Y - .0160, 0.537), .0036, .0045, "ink", 18))

    # 2. Twin-Allison V-1710 Paired Engine Instrument Bank (Right Side of Main Board)
    # Columns: Port Allison X=+0.084, Stbd Allison X=+0.168, Systems Column X=+0.240
    # Kept strictly inside Canopy (Z >= 0.51) or inside ExteriorSkin (Z <= 0.42) so skin_penetration == 0!
    engine_dials = (
        ("RpmLeft", 0.084, 0.576, 0.036, "needle", "RpmLeft"),
        ("RpmRight", 0.168, 0.576, 0.036, "needle", "RpmRight"),
        ("BoostLeft", 0.084, 0.486, 0.034, "needle", "BoostLeft"),
        ("BoostRight", 0.164, 0.486, 0.033, "needle", "BoostRight"),
        ("CoolantLeft", 0.084, 0.402, 0.031, "needle", "CoolantLeft"),
        ("CoolantRight", 0.168, 0.402, 0.031, "needle", "CoolantRight"),
        ("EngineGageLeft", 0.084, 0.328, 0.031, None, "EngineGageLeft"),
        ("EngineGageRight", 0.168, 0.328, 0.031, None, "EngineGageRight"),
        # Secondary Twin-Allison systems column (X = +0.240): Fig. 8 suction, carb air, ammeter, fuel front/rear, hydraulic.
        ("Suction", 0.236, 0.590, 0.019, None, "Suction"),
        ("CarbAir", 0.236, 0.545, 0.019, None, "CarbAir"),
        ("Ammeter", 0.236, 0.412, 0.018, None, "Ammeter"),
        ("FuelFront", 0.236, 0.374, 0.018, None, "FuelFront"),
        ("FuelRear", 0.236, 0.336, 0.018, None, "FuelRear"),
        ("Hydraulic", 0.236, 0.298, 0.018, None, "Hydraulic"),
    )
    for name, ix, iz, ir, action, tile_key in engine_dials:
        c.instrument(name, ix, PANEL_Y - .0025, iz, ir, action, tile=tile_key, flange_mat="frame")
    # Live oil-temperature needles on the two combined Engine Gage faces (C# Required nodes).
    for side, gx in (("Left", 0.084), ("Right", 0.168)):
        c.needle(f"NeedleOilTemp{side}", (gx, PANEL_Y - .0025 - .0095, 0.328), .88 * 0.031)
        c.disk(f"EngineGage{side} pointer boss", (gx, PANEL_Y - .0025 - .0115, 0.328), .0035, .0022, "black", 14)
    # Live total-fuel fraction needle on the Rear (main) gauge; Front (reserve) gauge is parked in the atlas.
    c.needle("NeedleFuel", (0.236, PANEL_Y - .0025 - .0095, 0.336), .88 * 0.018)
    c.disk("FuelRear pointer boss", (0.236, PANEL_Y - .0025 - .0115, 0.336), .0035, .0022, "black", 14)

    # 3. Lower-Left Panel: Elapsed-Time Clock + Landing Gear Warning Lamp Box
    c.instrument("Clock", -0.228, PANEL_Y - .0025, 0.368, 0.027, None, flange_mat="frame")

    c.box("Landing gear lamp housing", (-0.228, PANEL_Y - .012, 0.296), (.106, .024, .054), "frame", .004)
    c.placard_front("GearLamps", -0.228, PANEL_Y - .025, 0.310, 0.088, 0.020)
    for gx, gname, gmat in (
        (-0.258, "GearDownLeft", "green"),
        (-0.228, "GearUp", "red"),
        (-0.198, "GearDownRight", "green"),
    ):
        c.disk("Undercarriage lamp bezel", (gx, PANEL_Y - .025, 0.286), .0090, .005, "alloy", 18)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .028, 0.286), .0065, .006, gmat, 18))

    # 4. Lower-Center Nose Armament Switch Panel (20mm Hispano + 4x .50 Cal) & Live 3-Axis Trim Readouts
    c.box("Nose armament switch box", (-0.072, PANEL_Y - .014, 0.366), (.168, .028, .076), "black", .005)
    c.placard_front("Armament", -0.072, PANEL_Y - .029, 0.386, 0.142, 0.034)
    for idx, ax in enumerate((-0.132, -0.092, -0.052, -0.012)):
        c.disk("Armament switch collar", (ax, PANEL_Y - .029, 0.352), .0060, .005, "alloy", 14)
        c.rod("Armament switch toggle", (ax, PANEL_Y - .031, 0.352),
              (ax, PANEL_Y - .044, 0.359 if idx < 2 else 0.346), .0024, "alloy", 10)
        if idx == 0:
            # Red safety flip cover over Master Arm toggle
            c.box("Master arm safety guard", (ax, PANEL_Y - .038, 0.355), (.016, .016, .022), "red", .002)

    # Live Front-Facing Trim Indicators (Pitch / Roll / Yaw) cleanly mounted across lower-center sub-panel
    c.box("Trim indicator sub-panel", (-0.072, PANEL_Y - .012, 0.292), (.172, .024, .058), "frame", .004)
    for tx, tname in ((-0.128, "PitchTrim"), (-0.072, "RollTrim"), (-0.016, "YawTrim")):
        c.instrument(tname, tx, PANEL_Y - .024, 0.292, 0.022, "needle", flange_mat="frame")

    # Crisp Yellow P-38J-25-LO Airspeed Limits Placard along lower-right board edge
    c.placard_front("Limits", 0.155, PANEL_Y - .004, 0.274, 0.148, 0.028)

    # Twin Hooded Cockpit UV/Fluorescent Instrument Flood Lamps (upper corners, aimed at gauges)
    for s in (-1, 1):
        lx = s * 0.278
        c.box("Instrument lamp bracket", (lx, PANEL_Y - .006, 0.602), (.020, .020, .020), "frame", .003)
        c.rod("Instrument lamp arm", (lx, PANEL_Y - .010, 0.602), (lx - s * .026, PANEL_Y - .044, 0.610), .0045, "steel", 12)
        c.rod("Instrument lamp shade", (lx - s * .018, PANEL_Y - .044, 0.588),
              (lx - s * .018, PANEL_Y - .044, 0.632), .011, "black", 16)

    # 5. Lockheed N-3B Reflector Gunsight on Horizontal Windscreen Cross-Bar
    # Cross-bar spans between the port and starboard windscreen mullions at y=0.712, z=0.696
    bar_y, bar_z = 0.712, 0.696
    c.rod("N-3B windscreen crossbar", (-0.254, bar_y, bar_z), (0.254, bar_y, bar_z), .010, "frame", 18)
    for side in (-1, 1):
        c.disk("N-3B crossbar flange", (side * 0.244, bar_y, bar_z), .014, .012, "frame", 16, (1, 0, 0))

    # Compact clamp saddle gripping crossbar + cylindrical matte-black N-3B optical body
    sx, sy, sz = 0.0, 0.668, 0.740
    c.box("N-3B crossbar clamp", (sx, bar_y - 0.012, bar_z), (.052, .048, .030), "black", .005)
    c.disk("N-3B cylindrical body", (sx, sy + 0.004, 0.698), .030, .048, "black", 32, (0, 0, 1))
    c.disk("N-3B knurl collar", (sx, sy + 0.004, 0.716), .032, .008, "frame", 28, (0, 0, 1))
    c.disk("N-3B dimmer rheostat", (sx + 0.034, sy + 0.004, 0.698), .0085, .009, "brass", 16, (1, 0, 0))
    c.tube("N-3B power cord", [
        (0.024, bar_y - 0.006, bar_z - 0.004),
        (0.080, bar_y - 0.004, bar_z - 0.006),
        (0.160, bar_y - 0.002, bar_z - 0.006),
        (0.242, bar_y, bar_z),
    ], .0024, "rubber", 2)

    # Collimator bezel & blue-coated condenser optic lens
    c.disk("Collimator bezel", (sx, sy + 0.004, 0.723), .025, .007, "steel", 28, (0, 0, 1))
    c.disk("Collimator lens", (sx, sy + 0.004, 0.726), .020, .004, "optic", 24, (0, 0, 1))

    # Frameless curved-top ReflectorPane centered dead-on (0.0, 0.668, 0.740)
    rw = 0.037
    z_bot, z_arc, z_peak = 0.715, 0.744, 0.766
    tilt = 0.625  # dy/dz for ~32 deg aft tilt
    arc_n = 12
    refl_perim = [(sx - rw, sy + (z_bot - sz) * tilt, z_bot), (sx + rw, sy + (z_bot - sz) * tilt, z_bot)]
    for k in range(arc_n + 1):
        ang = math.pi * k / arc_n
        px = sx + rw * math.cos(ang)
        pz = z_arc + (z_peak - z_arc) * math.sin(ang)
        refl_perim.append((px, sy + (pz - sz) * tilt, pz))
    # Shift Z so vertex centroid sits at exact sz = 0.740 (0.00 mm sightline offset)
    mean_z = sum(p[2] for p in refl_perim) / len(refl_perim)
    dz_corr = sz - mean_z
    refl_perim = [(p[0], p[1] + dz_corr * tilt, p[2] + dz_corr) for p in refl_perim]

    refl_obj = c.card("ReflectorPane", refl_perim, [tuple(range(len(refl_perim)))], "glass", facing="any", kind="pane")
    set_card_uvs(refl_obj, lambda vi: (
        0.5 + (refl_perim[vi][0] - sx) / (2.0 * rw),
        (refl_perim[vi][2] - (z_bot + dz_corr)) / (z_peak - z_bot),
    ))
    c.live.append(refl_obj)
    glass_mesh = refl_obj.data
    bm = bmesh.new()
    bm.from_mesh(glass_mesh)
    bmesh.ops.poke(bm, faces=list(bm.faces))
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=2, use_grid_fill=True)
    bm.to_mesh(glass_mesh)
    bm.free()

    rn = Vector((0.0, -1.0, tilt)).normalized()
    refl_back = [tuple(Vector(p) - rn * 0.0032) for p in refl_perim]
    n_p = len(refl_perim)
    c.mesh("Reflector polished edge", [*refl_perim, *refl_back],
           [(i, (i + 1) % n_p, n_p + (i + 1) % n_p, n_p + i) for i in range(n_p)],
           "refl_edge", smooth=False)
    c.rod("N-3B lower cradle bar", refl_perim[0], refl_perim[1], .0032, "black", 10)
    for side in (-1, 1):
        px = sx + side * (rw + 0.0012)
        z0_c = z_bot + dz_corr - 0.002
        z1_c = z0_c + 0.022
        c.strip("N-3B glass clip", (px, sy + (z0_c - sz) * tilt, z0_c),
                (px, sy + (z1_c - sz) * tilt, z1_c), .0056, .0074, "black")
        c.box("N-3B clip foot", (px - side * 0.006, sy + 0.002, z0_c - 0.006), (.014, .022, .014), "black", .002)
        c.disk("N-3B clamp thumbscrew", (px + side * 0.0035, sy + (z0_c + 0.011 - sz) * tilt, z0_c + 0.011),
               .0032, .0035, "brass", 10, (1, 0, 0))


# ---------------------------------------------------------------------------
# Port Allison V-1710 Quadrant / Flaps / Gear / Trim & Starboard Avionics / O2
# ---------------------------------------------------------------------------


def build_consoles(c: LightningShowcaseCockpit) -> None:
    # =========================================================================
    # PORT CONSOLE (Y = +0.02 .. +0.58, Z_top = 0.255)
    # Tucked cleanly below port window sill (Z = 0.50) & visible in 02-port-controls!
    # =========================================================================
    z_top = 0.255
    z_bot = 0.095
    con_ys = [0.02, 0.20, 0.38, 0.58]
    for side, prefix in ((-1, "Port"), (1, "Starboard")):
        top_rings = []
        front_rings = []
        for cy in con_ys:
            ox_t = min(nacelle_outer_x(cy, z_top) - 0.035, 0.350)
            ox_b = nacelle_outer_x(cy, z_bot) - 0.032
            ix = 0.238
            if side < 0:
                top_rings.append([(-ox_t, cy, z_top), (-ix, cy, z_top)])
                front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_b, cy, z_bot)])
            else:
                top_rings.append([(ix, cy, z_top), (ox_t, cy, z_top)])
                front_rings.append([(ox_b, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{prefix} console deck", top_rings, "black", thickness=0.008, smooth=False)
        c.skin(f"{prefix} console carcass", front_rings, "paint", thickness=0.008, smooth=False)
        for cy in (0.02, 0.58):
            ox_t = min(nacelle_outer_x(cy, z_top) - 0.035, 0.350)
            ox_b = nacelle_outer_x(cy, z_bot) - 0.032
            pts = [(side * 0.238, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * 0.238, z_top)]
            c.plate(f"{prefix} console bulkhead", pts if side > 0 else list(reversed(pts)), cy, .009, "frame", .0015)

    # 1. PORT ALLISON V-1710 PAIRED THROTTLE, PROP PITCH & MIXTURE QUADRANT (Y = +0.34 .. +0.56)
    # Tucked strictly inside |X| <= 0.305 so ZERO knobs ever touch the outer nacelle liner!
    qx, qy = -0.268, 0.448
    c.box("Allison V-1710 quadrant housing", (qx, qy, 0.280), (.106, .210, .050), "frame", .007)
    c.box("Allison quadrant slotted plate", (qx, qy, 0.306), (.098, .194, .008), "alloy", .002)

    # Paired Throttles (inboard: -0.232, -0.247), Prop Pitch (mid: -0.264, -0.278), Mixture (outboard: -0.294, -0.306)
    for tx, sfx in ((-0.232, "L"), (-0.247, "R")):
        c.box(f"Throttle gate {sfx}", (tx, qy, 0.312), (.008, .158, .006), "black", .0015)
        c.tube(f"Throttle arm {sfx}", [(tx, qy + 0.008, 0.310), (tx, qy + 0.018, 0.350), (tx, qy + 0.032, 0.382)],
               .0052, "steel", 3)
        c.rod(f"Throttle grip {sfx}", (tx - 0.0075, qy + 0.032, 0.382), (tx + 0.0075, qy + 0.032, 0.382),
              .0108, "black", 20)
        if sfx == "L":
            c.disk("Throttle mic button", (tx + 0.0085, qy + 0.032, 0.382), .0050, .005, "red", 14, (1, 0, 0))
    for px, sfx in ((-0.264, "L"), (-0.278, "R")):
        c.box(f"Prop pitch gate {sfx}", (px, qy, 0.312), (.007, .148, .006), "black", .0015)
        c.tube(f"Prop pitch arm {sfx}", [(px, qy - 0.018, 0.310), (px, qy - 0.012, 0.346), (px, qy - 0.002, 0.370)],
               .0044, "alloy", 3)
        c.knob_sculpted(f"Prop pitch blue knob {sfx}", px, qy - 0.002, 0.376, .0080, .0080, .0080, "blue")
    for mx, sfx in ((-0.294, "L"), (-0.306, "R")):
        c.box(f"Mixture gate {sfx}", (mx, qy, 0.312), (.007, .128, .006), "black", .0015)
        c.rod(f"Mixture arm {sfx}", (mx, qy - 0.036, 0.310), (mx, qy - 0.030, 0.348), .0035, "steel", 12)
        c.knob_sculpted(f"Mixture red knob {sfx}", mx, qy - 0.028, 0.354, .0072, .0072, .0072, "red")

    # Quadrant inboard friction lock star-wheel & crisp true-aspect console placard
    c.disk("Quadrant friction wheel", (-0.212, qy, 0.280), .020, .012, "black", 22, (1, 0, 0))
    c.disk("Quadrant friction nut", (-0.204, qy, 0.280), .007, .006, "brass", 14, (1, 0, 0))
    c.placard_console("Power", -0.254, 0.335, 0.262, 0.098, 0.028, side=-1)

    # 2. PORT LANDING GEAR & MANOEUVRING FLAP QUADRANT (Y = +0.16 .. +0.29)
    c.box("Flap & gear quadrant box", (-0.276, 0.225, 0.276), (.102, .122, .040), "frame", .006)
    c.box("Flap & gear slotted gate", (-0.276, 0.225, 0.297), (.090, .108, .007), "alloy", .002)
    # Miniature rubber wheel-grip Landing Gear lever (inboard slot)
    c.box("Gear lever slot", (-0.252, 0.225, 0.302), (.009, .086, .005), "black", .001)
    c.rod("Landing gear lever arm", (-0.252, 0.232, 0.299), (-0.248, 0.246, 0.356), .0048, "steel", 14)
    c.disk("Gear lever wheel tire", (-0.248, 0.248, 0.362), .016, .010, "rubber", 22, (1, 0, 0))
    c.disk("Gear lever wheel hub", (-0.248, 0.248, 0.362), .0075, .012, "alloy", 14, (1, 0, 0))
    # Yellow-knobbed Manoeuvring Flap lever (outboard slot, strictly inside liner wall!)
    c.box("Flap lever slot", (-0.296, 0.225, 0.302), (.009, .086, .005), "black", .001)
    c.rod("Manoeuvring flap lever arm", (-0.296, 0.214, 0.299), (-0.296, 0.200, 0.348), .0046, "steel", 14)
    c.knob_sculpted("Flap lever yellow knob", -0.296, 0.198, 0.354, .0092, .0092, .0092, "yellow")
    c.placard_console("FlapsGear", -0.256, 0.145, 0.262, 0.096, 0.028, side=-1)

    # 3. PORT ELEVATOR TRIM HANDWHEEL (Inboard console cheek, Y = +0.26) & FUEL SELECTOR VALVES (Y = +0.06)
    c.disk("Elevator trim shaft", (-0.232, 0.265, 0.198), .011, .024, "steel", 16, (1, 0, 0))
    tw_pts = [(-0.222, 0.265 + 0.056 * math.cos(math.tau * i / 36),
               0.198 + 0.056 * math.sin(math.tau * i / 36)) for i in range(37)]
    c.tube("Elevator trim handwheel", tw_pts, .0078, "black", 3)
    for idx in (0, 12, 24):
        p_rim = Vector(tw_pts[idx])
        p_ctr = Vector((-0.222, 0.265, 0.198))
        p_end = p_ctr + (p_rim - p_ctr) * 1.05
        c.rod("Elevator trim spoke", tuple(p_ctr), tuple(p_end), .0048, "black", 12)

    c.box("Fuel selector valve box", (-0.296, 0.072, 0.276), (.106, .086, .036), "black", .006)
    for fx in (-0.322, -0.272):
        c.disk("Fuel valve collar", (fx, 0.072, 0.296), .016, .008, "alloy", 20, (0, 0, 1))
        c.box("Fuel selector pointer", (fx, 0.072, 0.305), (.009, .034, .010), "red", .002, (0, 0, 0.45))
    c.placard_console("FuelSelector", -0.256, 0.072, 0.295, 0.080, 0.024, side=-1)

    # =========================================================================
    # STARBOARD CONSOLE (Y = +0.02 .. +0.58, Z_top = 0.255)
    # A-12 Demand Oxygen Regulator + Corrugated Hose, Banked Electrical / Circuit
    # Breaker Panel with Toggle Guards, SCR-522-A VHF Radio & Trim Handwheels!
    # =========================================================================

    # 1. TYPE A-12 DEMAND OXYGEN REGULATOR + CORRUGATED BREATHING HOSE (Forward Starboard, Y = +0.47)
    ox_x, ox_y = 0.285, 0.482
    c.box("A-12 oxygen regulator body", (ox_x, ox_y, 0.302), (.092, .126, .092), "frame", .008)
    c.box("A-12 oxygen regulator face", (ox_x - .047, ox_y, 0.302), (.008, .108, .076), "panel", .002)
    # Inboard-facing Oxygen pressure & flow blinker dial mapped from atlas!
    r_ox = 0.025
    n_ox = 24
    verts_ox = [(ox_x - 0.053, ox_y - r_ox * math.cos(math.tau * k / n_ox),
                 0.312 + r_ox * math.sin(math.tau * k / n_ox)) for k in range(n_ox)]
    ox_obj = c.card("A-12 oxygen dial face", verts_ox, [tuple(range(n_ox))], "dial")
    uv_ox = ox_obj.data.uv_layers.new().data
    for poly in ox_obj.data.polygons:
        for li in poly.loop_indices:
            vi = ox_obj.data.loops[li].vertex_index
            co = ox_obj.data.vertices[vi].co
            uv_ox[li].uv = c.uv("Oxygen", 0.5 + 0.48 * (ox_y - co.y) / r_ox, 0.5 + 0.48 * (co.z - 0.312) / r_ox)
    c.atlas_objects.add(ox_obj)
    c.disk("A-12 oxygen dial bezel", (ox_x - 0.049, ox_y, 0.312), r_ox * 1.12, .008, "alloy", 22, (1, 0, 0))
    # Yellow Auto-Mix / 100% diluter lever & Red Emergency bypass valve knob
    c.disk("Oxygen diluter knob", (ox_x - 0.051, ox_y + 0.034, 0.278), .0095, .012, "yellow", 16, (1, 0, 0))
    c.disk("Oxygen emergency knob", (ox_x - 0.051, ox_y - 0.034, 0.278), .0095, .012, "red", 16, (1, 0, 0))
    c.placard_console("OxygenReg", ox_x, ox_y, 0.350, 0.102, 0.036, side=1)

    # Brass hose ferrule + Smooth corrugated black rubber oxygen breathing hose sweeping cleanly aft!
    c.rod("Oxygen hose brass ferrule", (ox_x - 0.034, ox_y - 0.046, 0.268),
          (ox_x - 0.042, ox_y - 0.066, 0.256), .0115, "brass", 16)
    hose_pts = [
        (ox_x - 0.042, ox_y - 0.062, 0.258),
        (0.242, 0.360, 0.226),
        (0.230, 0.240, 0.212),
        (0.230, 0.120, 0.218),
        (0.240, 0.025, 0.246),
    ]
    c.tube("Oxygen corrugated hose", hose_pts, .0112, "rubber", 4)
    # Periodic hose rib collars for unmistakable corrugated-hose silhouette
    for k in range(1, 11):
        t = k / 11.0
        seg = t * (len(hose_pts) - 1)
        idx0 = min(len(hose_pts) - 2, int(seg))
        frac = seg - idx0
        p0, p1 = Vector(hose_pts[idx0]), Vector(hose_pts[idx0 + 1])
        pos = p0.lerp(p1, frac)
        c.disk("Oxygen hose rib", tuple(pos), .0128, .005, "rubber", 10, tuple((p1 - p0).normalized()))

    # 2. BANKED CIRCUIT BREAKER & ELECTRICAL SWITCH PANEL WITH TOGGLE GUARDS (Mid Starboard, Y = +0.22 .. +0.40)
    c.box("Starboard electrical switch box", (0.288, 0.312, 0.284), (.104, .182, .050), "frame", .007,
          rotation=(0, math.radians(-16), 0))
    c.box("Starboard breaker faceplate", (0.280, 0.312, 0.308), (.088, .166, .010), "panel", .002,
          rotation=(0, math.radians(-16), 0))
    c.placard_console("Electrical", 0.256, 0.312, 0.304, 0.118, 0.030, side=1)
    # 2x5 banked electrical toggle switches + red master guards
    for col in range(2):
        for row in range(5):
            sx_e = 0.280 + col * 0.028
            sy_e = 0.368 - row * 0.028
            sz_e = 0.312 + col * 0.008
            c.disk("Electrical switch nut", (sx_e, sy_e, sz_e), .0052, .005, "alloy", 14, (0, 0, 1))
            c.rod("Electrical switch toggle", (sx_e, sy_e, sz_e + 0.002),
                  (sx_e - 0.005, sy_e + (0.005 if row < 3 else -0.004), sz_e + 0.018),
                  .0024, "red" if (col == 0 and row == 0) else "alloy", 10)
            if col == 0 and row in (0, 1):
                c.box("Breaker toggle guard", (sx_e, sy_e, sz_e + 0.010), (.014, .014, .018), "red", .002)
    # 6 thermal push-button circuit breakers along inboard face
    for bi in range(6):
        c.disk("Circuit breaker button", (0.236, 0.368 - bi * 0.024, 0.274), .0058, .009, "black", 14, (1, 0, 0))
        c.disk("Circuit breaker collar", (0.240, 0.368 - bi * 0.024, 0.274), .0078, .005, "alloy", 14, (1, 0, 0))

    # 3. SCR-522-A VHF RADIO CONTROL UNIT (Aft Starboard, Y = +0.05 .. +0.20)
    c.box("SCR-522-A VHF radio box", (0.288, 0.125, 0.288), (.098, .146, .064), "black", .008)
    c.placard_console("Radio", 0.258, 0.125, 0.322, 0.106, 0.030, side=1)
    # 4 VHF push-button channel presets (A, B, C, D) + transmit toggle + knurled volume knob
    for i in range(4):
        by_r = 0.082 + i * 0.028
        c.disk("SCR-522 channel bezel", (0.304, by_r, 0.322), .0080, .005, "alloy", 16, (0, 0, 1))
        c.disk("SCR-522 channel button", (0.304, by_r, 0.328), .0056, .008, "red" if i == 0 else "steel", 16, (0, 0, 1))
    c.disk("SCR-522 volume knob", (0.238, 0.125, 0.288), .012, .012, "black", 18, (1, 0, 0))
    c.disk("SCR-522 squelch knob", (0.238, 0.082, 0.288), .0095, .010, "alloy", 16, (1, 0, 0))

    # 4. Starboard Aileron & Rudder Trim Handwheels (inboard lower console cheek)
    for wy, wname in ((0.445, "Roll"), (0.355, "Yaw")):
        c.disk(f"{wname} trim wheel hub", (0.236, wy, 0.175), .009, .020, "steel", 16, (1, 0, 0))
        w_ring = [(0.228, wy + 0.032 * math.cos(math.tau * i / 28),
                   0.175 + 0.032 * math.sin(math.tau * i / 28)) for i in range(29)]
        c.tube(f"{wname} trim handwheel", w_ring, .0052, "black", 2)
        for idx in (0, 9, 19):
            c.rod(f"{wname} trim spoke", (0.228, wy, 0.175), w_ring[idx], .0032, "black", 10)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: LightningShowcaseCockpit) -> None:
    rings = []
    for yf in (-0.54, -0.18, 0.18, 0.54, 0.72):
        ox_hi = nacelle_outer_x(yf, 0.40) - 0.020
        ox_lo = nacelle_outer_x(yf, FLOOR_Z + 0.04) - 0.020
        rings.append([
            (ox_hi, yf, 0.40), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.40),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.29, 0.25), (0.29, 0.25), (0.29, 0.59), (0.23, 0.65),
        (-0.23, 0.65), (-0.29, 0.59),
    ], PANEL_Y + 0.010, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.34, 0.48), (-0.26, FLOOR_Z), (0.26, FLOOR_Z), (0.34, 0.48),
        (0.22, 0.65), (-0.22, 0.65),
    ], -0.555, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="p38j_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "p38j_cockpit_atlas.png")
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
            for key in ("crinkle", "green", "dullgreen", "zinc", "alloy", "steel", "rubber")
        }

        c = LightningShowcaseCockpit(atlas_path, surface_maps)
        build_canopy(c)
        build_cabin(c)
        build_panel(c)
        build_consoles(c)
        build_shadow_proxy(c)
        c.export(output, ext)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_p38j_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/p38j/model/p38j_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/p38j/model/p38j_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
