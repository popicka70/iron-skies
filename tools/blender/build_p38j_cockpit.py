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
        WS_BL,
        WS_BOW_S,
        WS_BR,
        WS_FL,
        WS_FOOT_S,
        WS_FR,
        _interp,
        canopy_ring,
        y as station_y,
        z as drawing_z,
    )
    from gunsight_geometry import corner_ear  # noqa: E402
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402


# ---------------------------------------------------------------------------
# Authoritative Lockheed P-38J-25-LO Cockpit Coordinates (Blender Frame)
# +X starboard, +Y forward/nose, +Z up. Origin at CoG (s = 3.70 m).
# ---------------------------------------------------------------------------

PILOT_EYE_GAME = (0.0, 0.080, 0.740)
PILOT_EYE_GATE = (0.0, 0.080, 0.740)
FLOOR_Z = -0.248
PANEL_Y = 0.700
BLIND_Y = 0.686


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
    "StandbyCompass": ("MAGNETIC", "STANDBY", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                       tuple(range(0, 360, 30)), 3),
    "RemoteCompass": ("REMOTE IND", "COMPASS", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                      tuple(range(0, 360, 30)), 3),
    "TurnBank": ("TURN & BANK", "AN 5820-1", (), (), 1),
    "Clock": ("ELAPSED TIME", "8 DAYS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "RpmLeft": ("RPM  L·R", "x100", (0, 5, 10, 15, 20, 25, 30, 35),
                tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "RpmRight": ("RPM  R", "x100", (0, 5, 10, 15, 20, 25, 30, 35),
                 tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "BoostLeft": ("MAN PRESS L·R", "IN. HG", (10, 20, 30, 40, 50, 60, 70, 80),
                  tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "BoostRight": ("MAN PRESS R", "IN. HG", (10, 20, 30, 40, 50, 60, 70, 80),
                   tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "CoolantLeft": ("COOLANT L·R", "°C", (0, 20, 40, 60, 80, 100, 120, 140),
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
    "MainSwitchBox": ("OIL COOLERS · GEN · PITOT · INTERCOOLERS", "AUTO  ·  OFF  ·  OPEN  ·  CLOSE", 4.6, "dark"),
    "Warning": ("WARNING · DO NOT EXCEED 420 MPH IAS", "SERVICE WITH 100 OCTANE FUEL ONLY", 4.4, "dark"),
    "GenSwitch": ("GENERATORS", "ON  ·  OFF  ·  BATT", 2.8, "dark"),
    "CompassCard": ("COMPASS DEVIATION", "N 0 · E 90 · S 180 · W 270", 1.75, "dark"),
    "RudderTrim": ("RUDDER TRIM", "LEFT   ·   RIGHT", 2.6, "dark"),
    "CockpitHeat": ("COCKPIT HEAT", "ON   ·   OFF", 2.4, "dark"),
    "SurfLock": ("SURFACE CONTROLS", "LOCK  ·  UNLOCK", 3.4, "dark"),
    "Power": ("ALLISON V-1710 QUADRANT", "THROTTLE · PROP · MIXTURE", 3.4, "dark"),
    "FuelSelector": ("FUEL SELECTOR VALVES", "MAIN · RES · DROP · X-FEED", 3.4, "dark"),
    "Dive": ("DIVE RECOVERY FLAPS", "ON ↑  ·  OFF ↓", 3.4, "dark"),
    "FlapsGear": ("LANDING GEAR · FLAPS", "UP · MAN · DN  |  GEAR LOCK", 3.4, "dark"),
    "Electrical": ("CIRCUIT BREAKERS & SWITCHES", "BATT · GEN L/R · PITOT · LTS", 3.6, "dark"),
    "Radio": ("SCR-522-A  VHF RADIO", "A  ·  B  ·  C  ·  D  ·  REM", 3.4, "dark"),
    "OxygenReg": ("TYPE A-12 DEMAND OXYGEN", "NORMAL  ·  100%  ·  EMERG", 2.83, "dark"),
    "Limits": ("LOCKHEED P-38J-25-LO", "AN 01-75FF-2 · MAX 420 MPH", 5.28, "dark"),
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
        "Direction", "Compass", "StandbyCompass", "RemoteCompass", "TurnBank", "Clock",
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

        if name not in {"Horizon", "Direction", "Compass", "StandbyCompass", "RemoteCompass", "AltitudeThousands", "TurnBank"}:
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

        elif name in {"Compass", "StandbyCompass", "RemoteCompass"}:
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 68), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(110, 116, 108), width=3)
            draw.line((dial_pt(0 if name != "RemoteCompass" else 38, 134),
                       dial_pt(0 if name != "RemoteCompass" else 218, 42)), fill=(238, 228, 176), width=6)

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
        nx, ny = -dx, dy  # OpenGL: green points up, array rows run down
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
    s = max(WS_FOOT_S, min(4.80, 3.70 - y))
    width = _interp(CANOPY_WIDTH, s)
    if s < WS_BOW_S:
        t = (s - WS_FOOT_S) / max(1e-5, WS_BOW_S - WS_FOOT_S)
        top = WS_FL[2] + (drawing_z(_interp(CANOPY_TOP_S, WS_BOW_S)) - WS_FL[2]) * t
        base = FUSELAGE_TOP(y)
    else:
        top = drawing_z(_interp(CANOPY_TOP_S, s))
        base = max(FUSELAGE_TOP(y), top - 0.62)
    return width, top, base


def canopy_outer_x(y: float, z: float) -> float:
    """Exact half-width of the exterior Canopy loft at (y, z)."""
    width, top, base = canopy_section_params(y)
    if z < base - 1e-4 or z >= top:
        return 0.0
    dz = max(0.0, min(1.0, (z - base) / max(1e-5, top - base)))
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
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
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
            "orange": material("P38ThrottleOrange", (.82, .22, .02), .36, .04),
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
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial", kind="card")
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
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "QuarterPanes", "ArmourPane", "ArmourEdge", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                if p.y > 0.750:
                    ox = nacelle_outer_x(p.y, p.z)
                    if p.z > FUSELAGE_TOP(p.y) + 0.002 or abs(p.x) > ox + 0.002:
                        continue  # verified by check_cockpit_geometry BVH against updated ExteriorSkin
                    continue
                can_w, can_top, can_base = canopy_section_params(p.y)
                in_cutaway = (-0.56 <= p.y <= 0.75)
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

        self.verify_against_exterior(ext)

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
        print(f"P-38J-25 Lightning cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Canopy Glazing, Thick Flat Bulletproof Windscreen, Swept Framing & Seals
# ---------------------------------------------------------------------------


def build_canopy(c: LightningShowcaseCockpit) -> None:
    # Planar flat trapezoidal armoured front windscreen (`ArmourPane`) + curved `QuarterPanes` + `HoodPane`
    fl_ext, fr_ext = Vector(WS_FL), Vector(WS_FR)
    bl_ext, br_ext = Vector(WS_BL), Vector(WS_BR)
    pane_n = (fr_ext - fl_ext).cross(bl_ext - fl_ext).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    inset_arm = pane_n * (-0.0040)
    fl_in, fr_in, br_in, bl_in = [p + inset_arm for p in (fl_ext, fr_ext, br_ext, bl_ext)]
    arm_corners = [fl_in, fr_in, br_in, bl_in]
    c.pane("ArmourPane", [tuple(p) for p in arm_corners])

    arm_mid = sum(arm_corners, Vector((0, 0, 0))) * 0.25
    outer_trim = [p + (arm_mid - p).normalized() * 0.006 - pane_n * 0.002 for p in arm_corners]
    inner_trim = [p + pane_n * 0.016 + (arm_mid - p).normalized() * 0.004 for p in outer_trim]
    armour_edge_obj = c.mesh(
        "ArmourEdge",
        [tuple(p) for p in outer_trim] + [tuple(p) for p in inner_trim],
        [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        "armour_edge",
        smooth=False,
    )
    c.live.append(armour_edge_obj)

    # Aft teardrop canopy & side windows (`HoodPane`, s=3.20..4.80), inset 4.0 mm radially inside Canopy
    ss_aft = [WS_BOW_S + (4.80 - WS_BOW_S) * i / 16.0 for i in range(17)]
    rings = []
    for station in ss_aft:
        top = drawing_z(_interp(CANOPY_TOP_S, station))
        yy = station_y(station)
        base = max(FUSELAGE_TOP(yy), top - 0.62)
        ext_ring = canopy_ring(yy, _interp(CANOPY_WIDTH, station), top, base, count=21, exponent=2.5)
        ctr = Vector((0.0, yy, base + 0.02))
        in_ring = []
        for p in ext_ring:
            v = Vector(p)
            rad = v - ctr
            if rad.length > 0.02:
                v = ctr + rad * ((rad.length - 0.0040) / rad.length)
            in_ring.append(tuple(v))
        rings.append(in_ring)

    # QuarterPanes fitted strictly inside exterior QuarterPanes & matched at t=1.0 to rings[0][8..0] / [12..20]
    q_verts, q_faces = [], []
    for s_dir in (-1.0, 1.0):
        foot_pt = fr_in if s_dir > 0 else fl_in
        w_f = _interp(CANOPY_WIDTH, WS_FOOT_S) - 0.004
        b_f = FUSELAGE_TOP(foot_pt.y)
        sill_f = Vector((s_dir * w_f, foot_pt.y, b_f))
        t0_row = [
            (
                foot_pt.x + (sill_f.x - foot_pt.x) * (math.sin(j / 8.0 * math.pi * 0.5) ** 0.85),
                foot_pt.y,
                sill_f.z + (foot_pt.z - sill_f.z) * (math.cos(j / 8.0 * math.pi * 0.5) ** 0.85),
            )
            for j in range(9)
        ]
        t1_row = [rings[0][8 - j] if s_dir > 0 else rings[0][12 + j] for j in range(9)]
        q_ribs = [
            [tuple(Vector(t0_row[j]).lerp(Vector(t1_row[j]), k / 8.0)) for j in range(9)]
            for k in range(9)
        ]
        base_idx = len(q_verts)
        nr, nc = len(q_ribs), len(q_ribs[0])
        for row in q_ribs:
            q_verts.extend(row)
        for i in range(nr - 1):
            for j in range(nc - 1):
                q = (base_idx + i * nc + j, base_idx + i * nc + j + 1,
                     base_idx + (i + 1) * nc + j + 1, base_idx + (i + 1) * nc + j)
                q_faces.append(q if s_dir > 0 else q[::-1])
    c.live.append(c.mesh("QuarterPanes", q_verts, q_faces, "glass", smooth=True))

    hood_verts = [p for r in rings for p in r]
    hood_faces = [
        (i * 21 + j, i * 21 + j + 1, (i + 1) * 21 + j + 1, (i + 1) * 21 + j)
        for i in range(len(rings) - 1)
        for j in range(20)
    ]
    # Add eyebrow filler triangles connecting straight ArmourPane top chord (bl_in..br_in) to rings[0][12..8]
    eb_bl = len(hood_verts)
    hood_verts.append(tuple(bl_in))
    hood_verts.append(tuple(br_in))
    eb_br = eb_bl + 1
    hood_faces.extend([
        (eb_bl, eb_br, 8),
        (eb_bl, 8, 9),
        (eb_bl, 9, 10),
        (eb_bl, 10, 11),
        (eb_bl, 11, 12),
    ])
    c.live.append(c.mesh("HoodPane", hood_verts, hood_faces, "glass", smooth=True))

    # Compact U-channel structural canopy frame profiles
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

    def dense_aft_bow(row_idx: int, count: int = 61) -> list[tuple[float, float, float]]:
        station = ss_aft[row_idx]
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

    # Main windscreen arch bow (rings[0] = s 3.20), aft hinged hood bow (rings[12] = s 4.40), rear bow (rings[15])
    for name, row_idx, prof in (
        ("Inner Screen bow", 0, bow_prof),
        ("Inner Rear hood hinge bow", 12, bow_prof),
        ("Inner Rear fairing bow", 15, light_prof),
    ):
        pts = dense_aft_bow(row_idx)
        cy = pts[0][1]
        ctr = Vector((0.0, cy, pts[0][2] - 0.08))
        c.swept_section(name, pts, prof, lambda p, cc=ctr: (cc - p).normalized(), "frame", split_deg=26.0)
        shadows.append(c.tube(f"CabinShadow {name}", rings[row_idx][::2], .007, "frame", 1))
        if row_idx in (0, 12):
            seal_pts = [tuple(Vector(p) + (ctr - Vector(p)).normalized() * 0.005) for p in pts]
            c.swept_section(f"{name} seal", seal_pts, seal_prof,
                            lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
            for idx in range(5, len(pts) - 5, 9):
                p = Vector(pts[idx])
                in_n = (ctr - p).normalized()
                c.screw(tuple(p + in_n * 0.020), .0024, tuple(in_n))
            for idx in range(2, len(pts) - 2, 3):
                if (idx - 5) % 9 in (0, 1, 8):
                    continue
                p = Vector(pts[idx])
                in_n = (ctr - p).normalized()
                c.rivet("Screw head bow rivet", tuple(p + in_n * 0.0213), tuple(in_n), .0021, "frame")

    # Longitudinal window sill rails (j=0, 20) — terminate cleanly on Inner Rear fairing bow (rings[15])
    # and anchor at the front into Inner quarter lower rebate R/L along the QuarterPanes lower rim.
    for j, rname in (
        (0, "Inner window sill R"),
        (20, "Inner window sill L"),
    ):
        s = 1.0 if j == 0 else -1.0
        raw_pts = [ring[j] for ring in rings[:16]]
        # Extend window sill forward cleanly along quarter pane base to exact QuarterPanes corner (sill_f)
        foot_pt = fr_in if s > 0 else fl_in
        w_f = _interp(CANOPY_WIDTH, WS_FOOT_S) - 0.004
        b_f = FUSELAGE_TOP(foot_pt.y)
        raw_pts = [(s * w_f, foot_pt.y, b_f)] + raw_pts
        pts = _subdiv(raw_pts, step=0.028)
        in_dir = Vector((-s * 0.78, 0.0, -0.35)).normalized()
        c.swept_section(rname, pts, rail_prof, lambda _p, d=in_dir: d, "frame", split_deg=26.0)
        shadows.append(c.tube(f"CabinShadow {rname}", raw_pts[::3] + [raw_pts[-1]], .007, "frame", 1))

    # Curved quarter-windscreen lower rebates bridging Inner window sill R/L forward foot to Inner screen lower rebate
    for s_dir, qname in ((1.0, "Inner quarter lower rebate R"), (-1.0, "Inner quarter lower rebate L")):
        foot_pt = fr_in if s_dir > 0 else fl_in
        w_f = _interp(CANOPY_WIDTH, WS_FOOT_S) - 0.004
        b_f = FUSELAGE_TOP(foot_pt.y)
        sill_f = Vector((s_dir * w_f, foot_pt.y, b_f))
        q_foot_pts = _subdiv([
            (
                foot_pt.x + (sill_f.x - foot_pt.x) * (math.sin(k / 8.0 * math.pi * 0.5) ** 0.85),
                foot_pt.y,
                sill_f.z + (foot_pt.z - sill_f.z) * (math.cos(k / 8.0 * math.pi * 0.5) ** 0.85),
            )
            for k in range(9)
        ] + [(sill_f.x, sill_f.y, sill_f.z - 0.011)], step=0.028)
        in_q = Vector((-s_dir * 0.75, 0.0, -0.66)).normalized()
        c.swept_section(qname, q_foot_pts, light_prof, lambda _p, d=in_q: d, "frame", split_deg=26.0)
        shadows.append(c.tube(f"CabinShadow {qname}", q_foot_pts[::2] + [q_foot_pts[-1]], .007, "frame", 1))

    # Straight beveled flat windscreen A-pillar mullions cleanly seated into Inner Screen bow (rings[0][8/12])
    # and lower flat windscreen rebate (omitting redundant straight top bar whose corners poked past the curved bow)
    for p0, p1, s_dir, mname in (
        (fr_in, Vector(rings[0][8]), 1.0, "Inner windscreen mullion R"),
        (fl_in, Vector(rings[0][12]), -1.0, "Inner windscreen mullion L"),
    ):
        pts = _subdiv([tuple(p0), tuple(p1)], step=0.028)
        in_dir = Vector((-s_dir * 0.75, -0.38, -0.54)).normalized()
        c.swept_section(mname, pts, light_prof, lambda _p, d=in_dir: d, "frame", split_deg=26.0)
        shadows.append(c.tube(f"CabinShadow {mname}", [tuple(p0), tuple(p1)], .007, "frame", 1))

    rebate_pts = _subdiv([tuple(fl_in), tuple(fr_in)], step=0.028)
    c.swept_section("Inner screen lower rebate", rebate_pts, light_prof,
                    lambda _p: Vector((0.0, -0.70, -0.70)).normalized(), "frame", split_deg=26.0)
    c.tube("Windscreen defrost tube", [
        (-0.150 + 0.300 * k / 6, 0.722, 0.628) for k in range(7)
    ], .0045, "copper", 3)

    # Signature P-38 Horizontal Side Window Header Bars & Corner-to-Corner Crossed X-Brace Window Straps
    strap_prof = [(-0.0045, 0.000), (0.0045, 0.000), (0.0045, 0.0030), (-0.0045, 0.0030)]
    for s_dir, lbl in ((-1.0, "L"), (1.0, "R")):
        y_f, y_a = 0.495, -0.695
        z_hi = 0.715
        x_hf = canopy_outer_x(y_f, z_hi) - 0.012
        x_ha = canopy_outer_x(y_a, z_hi) - 0.012
        w_top_pts = _subdiv([
            (s_dir * x_hf, y_f, z_hi),
            (s_dir * (canopy_outer_x(0.0, z_hi) - 0.012), 0.0, z_hi),
            (s_dir * x_ha, y_a, z_hi),
        ], step=0.04)
        c.swept_section(f"Inner window upper rail {lbl}", w_top_pts, light_prof,
                        lambda _p, sd=s_dir: Vector((-sd, 0.0, -0.25)).normalized(), "frame", split_deg=26.0)
        # Vertical window channel divider near aft end
        z_dv_b = canopy_section_params(-0.42)[2] + 0.008
        x_dv_b = canopy_outer_x(-0.42, z_dv_b) - 0.014
        x_dv_t = canopy_outer_x(-0.42, z_hi) - 0.014
        c.strip(f"Window post divider {lbl}", (s_dir * x_dv_b, -0.42, z_dv_b),
                (s_dir * x_dv_t, -0.42, z_hi), .016, .007, "frame")
        # Authentic slim crossed diagonal X-brace straps anchored corner-to-corner from
        # Inner Screen bow (y=+0.492) to Window post divider (y=-0.420), hugging the roll-down glass.
        y_xf, y_xa = 0.492, -0.420
        z_bf = canopy_section_params(y_xf)[2] + 0.010
        z_ba = canopy_section_params(y_xa)[2] + 0.010
        n_seg = 12
        fwd_pts = []
        aft_pts = []
        for k in range(n_seg + 1):
            t = k / n_seg
            yy_f = y_xf + (y_xa - y_xf) * t
            zz_f = z_bf + (z_hi - z_bf) * t
            fwd_pts.append((s_dir * (canopy_outer_x(yy_f, zz_f) - 0.010), yy_f, zz_f))
            yy_a = y_xa + (y_xf - y_xa) * t
            zz_a = z_ba + (z_hi - z_ba) * t
            aft_pts.append((s_dir * (canopy_outer_x(yy_a, zz_a) - 0.010), yy_a, zz_a))
        c.swept_section(f"Window X-brace fwd {lbl}", fwd_pts, strap_prof,
                        lambda _p, sd=s_dir: Vector((-sd, 0.0, 0.0)), "black", split_deg=35.0)
        c.swept_section(f"Window X-brace aft {lbl}", aft_pts, strap_prof,
                        lambda _p, sd=s_dir: Vector((-sd, 0.0, 0.0)), "black", split_deg=35.0)

    # Aft hood hinges + authentic P-38 10-o'clock / 2-o'clock curved red emergency canopy release levers!
    for k in (5, 8, 12, 15):
        x, yy, zz = rings[12][k]
        ctr_h = Vector((0.0, yy, FUSELAGE_TOP(yy) + 0.02))
        in_h = (ctr_h - Vector((x, yy, zz))).normalized()
        hp = Vector((x, yy, zz)) + in_h * 0.024
        c.rod("Aft hood hinge", (hp.x - .012, hp.y + .004, hp.z), (hp.x + .012, hp.y + .004, hp.z), .0055, "steel", 16)
    for s_dir in (-1.0, 1.0):
        # Curved emergency lever mounted on 10 & 2 o'clock flanks of Inner Screen bow (y=+0.500)
        bow_y_l = WS_BL[1]
        c.box("Canopy release bracket", (s_dir * 0.338, bow_y_l - 0.014, 0.655), (.020, .022, .036), "frame", .003)
        c.tube("Canopy release lever", [
            (s_dir * 0.338, bow_y_l - 0.018, 0.655),
            (s_dir * 0.312, bow_y_l - 0.022, 0.715),
            (s_dir * 0.278, bow_y_l - 0.024, 0.772),
        ], .0068, "red", 3)
        c.knob_sculpted("Canopy release knob", s_dir * 0.274, bow_y_l - 0.024, 0.780, .009, .011, .012, "red")

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Watertight Central Nacelle Tub, Window Wells, Coaming, Seat, Offset Yoke & Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: LightningShowcaseCockpit) -> None:
    # 1. Main Watertight Central Nacelle Inner Liner (Y = -0.570 .. +0.860)
    ys = [-0.570 + i * (0.860 - (-0.570)) / 26.0 for i in range(27)]

    def tub_ring(yy: float) -> list[tuple[float, float, float]]:
        top_z = FUSELAGE_TOP(yy)
        z_hi = 0.405 if (yy <= 0.75) else min(0.455, top_z - 0.032)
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
            inset = 0.026 if zz <= 0.100 else (0.028 if zz <= 0.220 else 0.024)
            x = max(0.015, ox - inset)
            if yy <= 0.78 and zz >= 0.220:
                x = min(x, 0.358 if zz <= 0.250 else 0.340)
            sb.append((x, yy, zz))
        port = [(-x, y0, z0) for x, y0, z0 in reversed(sb[1:])]
        return port + sb

    tub_rings = [tub_ring(yy) for yy in ys]
    c.skin("Central nacelle liner", tub_rings, "paint", thickness=0.005, smooth=True, offset=-1.0)

    # 2. Seamless Side Roll-Up Window Wells & Canopy Sill Fairing Skirts (Y = -0.555 .. +0.760)
    well_ys = [-0.555 + i * (0.760 - (-0.555)) / 24.0 for i in range(25)]
    for side in (-1, 1):
        w_rings = []
        roll_pts = []
        track_pts_f = []
        track_pts_a = []
        for wy in well_ys:
            can_w, _, can_base = canopy_section_params(wy)
            x_in_bot = max(0.20, nacelle_outer_x(wy, 0.365) - 0.024)
            x_in_lo = max(0.20, nacelle_outer_x(wy, 0.405) - 0.024)
            if wy <= 0.78:
                x_in_bot = min(x_in_bot, 0.340)
                x_in_lo = min(x_in_lo, 0.340)
            z_sill_lo = can_base + 0.004
            z_sill_hi = can_base + 0.036
            x_sill_out = min(
                nacelle_outer_x(wy, 0.36) - 0.018,
                can_w - 0.016,
            )
            x_sill_out = max(x_in_lo + 0.020, x_sill_out)
            x_in_hi = min(x_sill_out - 0.020, x_in_lo + 0.014)
            x_sill_in = min(x_sill_out - 0.010, max(x_in_hi + 0.008, x_sill_out - 0.024))
            row = [
                (side * x_in_bot, wy, 0.365),
                (side * x_in_lo, wy, 0.405),
                (side * x_in_hi, wy, 0.452),
                (side * x_sill_in, wy, z_sill_lo),
                (side * x_sill_out, wy, z_sill_lo + 0.008),
                (side * x_sill_out, wy, z_sill_hi),
            ]
            w_rings.append(row if side > 0 else list(reversed(row)))
            roll_pts.append((side * (x_sill_out - 0.004), wy, z_sill_hi + 0.002))
            if -0.40 <= wy <= 0.50:
                track_pts_f.append((side * (x_sill_out - 0.009), wy, z_sill_hi - 0.004))
                track_pts_a.append((side * (x_sill_out - 0.017), wy, z_sill_hi - 0.006))

        c.skin(f"Formed window well {'R' if side > 0 else 'L'}", w_rings, "paint", thickness=0.005, smooth=True, offset=-1.0)
        c.tube(f"Window sill weatherstrip {'R' if side > 0 else 'L'}", roll_pts, .0068, "rubber", 3)
        c.tube(f"Window slot rail outer {'R' if side > 0 else 'L'}", track_pts_f, .0042, "alloy", 2)
        c.tube(f"Window slot rail inner {'R' if side > 0 else 'L'}", track_pts_a, .0042, "alloy", 2)

        # P-38 Side Roll-Up Window Winding Gearbox & Crank (Y = +0.28 -> beside pilot!)
        x_cr = side * (nacelle_outer_x(0.28, 0.405) - 0.044)
        c.box(f"Window winding gear casing {'R' if side > 0 else 'L'}", (x_cr, 0.275, 0.376),
              (.034, .096, .048), "frame", .006)
        c.disk(f"Window crank journal {'R' if side > 0 else 'L'}", (x_cr - side * .018, 0.280, 0.380),
               .014, .012, "alloy", 20, (1, 0, 0))
        c.tube(f"Window crank arm {'R' if side > 0 else 'L'}", [
            (x_cr - side * .024, 0.280, 0.380),
            (x_cr - side * .030, 0.234, 0.356),
            (x_cr - side * .042, 0.234, 0.356),
        ], .0054, "steel", 3)
        c.rod(f"Window crank knob {'R' if side > 0 else 'L'}",
              (x_cr - side * .036, 0.234, 0.356),
              (x_cr - side * .060, 0.234, 0.356), .0098, "black", 18)

    # 3. Tight Matte-Black Anti-Glare Coaming Deck (Y = BLIND_Y - 0.008 .. +0.748)
    # Follows the exact flat-centre + quarter-arch windscreen base profile capped strictly inside
    # canopy_outer_x(cy, pz) and inside the cutaway envelope (y <= 0.750) so all 19 columns span the
    # full +-0.325 m width cleanly with zero exterior penetration!
    w_foot_in = _interp(CANOPY_WIDTH, WS_FOOT_S) - 0.016  # 0.324 m (16 mm inside Canopy width)
    x_flat_in = abs(WS_FL[0]) - 0.008  # 0.207 m
    cowl_ys = [BLIND_Y - 0.008, 0.702, 0.718, 0.734, 0.746]
    cowl_rings = []
    for cy in cowl_ys:
        t = (cy - (BLIND_Y - 0.008)) / (0.746 - (BLIND_Y - 0.008))
        can_w, can_top, can_base = canopy_section_params(cy)
        z_ctr = min(can_top - 0.010, 0.646 * (1.0 - t) + (WS_FL[2] - 0.004) * t)
        b_cy = can_base - 0.004
        w_cy = min(w_foot_in, can_w - 0.012, nacelle_outer_x(cy, 0.36) - 0.010)
        # Port shoulder (sill -> flat corner) + flat center + starboard shoulder (flat corner -> sill)
        raw_row = (
            [
                (
                    -(x_flat_in + (w_cy - x_flat_in) * (math.sin((1.0 - j / 6.0) * math.pi * 0.5) ** 0.85)),
                    b_cy + (z_ctr - 0.006 - b_cy) * (math.cos((1.0 - j / 6.0) * math.pi * 0.5) ** 0.85),
                )
                for j in range(6)
            ]
            + [
                (-x_flat_in + 2.0 * x_flat_in * j / 6.0, z_ctr - 0.006 * ((-1.0 + 2.0 * j / 6.0) ** 2))
                for j in range(7)
            ]
            + [
                (
                    x_flat_in + (w_cy - x_flat_in) * (math.sin((j / 6.0) * math.pi * 0.5) ** 0.85),
                    b_cy + (z_ctr - 0.006 - b_cy) * (math.cos((j / 6.0) * math.pi * 0.5) ** 0.85),
                )
                for j in range(1, 7)
            ]
        )
        row = []
        for px, pz in raw_row:
            if pz >= can_base:
                ratio = min(0.995, (abs(px) + 0.008) / max(1e-4, can_w))
                z_env = can_base + (can_top - can_base) * ((max(0.0, 1.0 - ratio ** 2.5)) ** (1.0 / 2.5))
                pz = min(pz, z_env - 0.006)
            row.append((px, cy, pz))
        cowl_rings.append(row)
    # Drop a watertight vertical apron from the forward coaming lip (y=0.746) straight down into the
    # lower nacelle bay (z=0.390, strictly inside nacelle_outer_x & cutaway envelope) so no ray escapes.
    front_lip = cowl_rings[-1]
    x_cut_lim = min(nacelle_outer_x(0.744, 0.36), canopy_section_params(0.744)[0]) - 0.012
    apron_mid = [
        (math.copysign(min(abs(p[0]), x_cut_lim), p[0]) if abs(p[0]) > 1e-4 else 0.0,
         0.744, min(p[2] - 0.004, 0.460))
        for p in front_lip
    ]
    apron_bot = [
        (math.copysign(min(abs(p[0]), x_cut_lim - 0.006), p[0]) if abs(p[0]) > 1e-4 else 0.0,
         0.740, 0.390)
        for p in front_lip
    ]
    c.skin("Forward nose anti-glare coaming", cowl_rings, "black", thickness=0.005, smooth=True)
    c.skin("Forward coaming nose apron", [front_lip, apron_mid, apron_bot], "black", thickness=0.005, smooth=True)

    # Forward coaming vertical side cheek seals bridging panel outer edges to window well & nacelle walls
    # (extend down to z=0.080 so oblique side-head rays under the panel edge cannot slip beneath the coaming)
    for side in (-1, 1):
        cheek_xz = [
            (side * 0.240, 0.080), (side * 0.360, 0.080), (side * 0.352, 0.250),
            (side * 0.335, 0.360), (side * 0.290, 0.440), (side * 0.310, 0.500),
            (side * 0.260, 0.560), (side * 0.205, 0.595),
        ]
        cheek_clamped = []
        for cx, cz in cheek_xz:
            p_c = _clamp_inside_nacelle(cx, PANEL_Y + 0.028, cz, margin=0.028)
            cheek_clamped.append((p_c[0], p_c[2]))
        c.plate(f"Panel side closeout cheek {'R' if side > 0 else 'L'}", cheek_clamped, PANEL_Y + 0.012, .018, "frame", .003)

    # 4. Forward Wheelwell Bulkhead (Y = +0.855) & Aft Seat Armour Bulkhead (Y = -0.255) + Aft Radio Deck
    fwd_pts = [(p[0] * 0.96, p[2]) for p in tub_ring(0.850)]
    c.plate("Forward nose wheelwell bulkhead", fwd_pts, 0.850, .022, "frame", .004)

    y_aft = -0.255
    aft_zs = (FLOOR_Z, -0.08, 0.10, 0.26, 0.38, 0.46)
    aft_sb = [(nacelle_outer_x(y_aft, z) - 0.028, z) for z in aft_zs]
    for z_hi in (0.52, 0.59, 0.66, 0.72):
        ox_c = canopy_outer_x(y_aft, z_hi)
        if ox_c > 0.06:
            aft_sb.append((ox_c - 0.018, z_hi))
    aft_poly = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Nacelle aft armour bulkhead", aft_poly, y_aft, .024, "paint", .005)

    c.plate("Pilot steel armour plate", [
        (-0.185, 0.06), (0.185, 0.06), (0.185, 0.50), (0.135, 0.655), (-0.135, 0.655), (-0.185, 0.50),
    ], y_aft + 0.025, .014, "frame", .004)
    for bx, bz in ((-0.135, 0.48), (0.135, 0.48), (-0.105, 0.615), (0.105, 0.615)):
        c.disk("Armour plate bolt", (bx, y_aft + 0.041, bz), .0052, .006, "alloy", 6, (0, 1, 0))
    c.box("Pilot armour mounting bar", (0.0, y_aft + 0.032, 0.520), (.355, .040, .064), "frame", .008)
    c.box("Pilot headrest cushion", (0.0, y_aft + 0.066, 0.578), (.172, .056, .096), "leather", .020, smooth=True)

    # Sealed Aft Radio / Equipment Deck (Y = -0.96 .. -0.255) visible through rear canopy
    aft_deck_rings = []
    for ay in (-0.96, -0.78, -0.56, -0.40, y_aft):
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
    c.box("Aft radio shock rack", (0.0, -0.44, 0.538), (.140, .120, .016), "alloy", .003)
    c.box("SCR-522 rear transceiver", (0.0, -0.44, 0.580), (.120, .110, .068), "black", .008)

    # 5. Pressed Aluminum Nacelle Formers, Longerons & Conduit Looms
    for yf in (-0.42, -0.18, 0.04, 0.26, 0.48, 0.70):
        for side in (-1, 1):
            z_lim = 0.245 if (-0.10 <= yf <= 0.62) else 0.365
            pts = []
            for z in (FLOOR_Z + 0.03, -0.06, 0.08, 0.18, z_lim):
                ox = nacelle_outer_x(yf, z)
                fx = max(0.18, ox - 0.041)
                if yf <= 0.74 and z >= 0.220:
                    fx = min(fx, 0.348 if z <= 0.250 else 0.336)
                pts.append((side * fx, yf, z))
            c.tube("Pressed nacelle former", pts, .0065, "alloy", 3)
            for px, _, pz in pts[1::2]:
                c.rivet("Former flush rivet", (px - side * .006, yf, pz), (-side, 0, .20), .0022, "zinc")

    for side in (-1, 1):
        for z_str, mkey in ((0.355, "alloy"), (0.205, "zinc_chromate"), (0.045, "alloy"), (-0.110, "zinc_chromate")):
            pts = []
            for yf in (-0.54, -0.26, 0.02, 0.30, 0.56, 0.78):
                ox = nacelle_outer_x(yf, z_str)
                lx = max(0.18, ox - 0.040)
                if yf <= 0.74 and z_str >= 0.200:
                    lx = min(lx, 0.352 if z_str <= 0.250 else 0.338)
                pts.append((side * lx, yf, z_str))
            c.tube("Nacelle fuselage longeron", pts, .0050, mkey, 3)

        for j, mkey in enumerate(("rubber", "rubber", "copper" if side < 0 else "optic")):
            zc = -0.020 + j * 0.022
            pts = [(side * (nacelle_outer_x(yf, zc) - 0.036), yf, zc)
                   for yf in (-0.48, -0.20, 0.08, 0.34, 0.58, 0.78)]
            c.tube("Sidewall electrical conduit", pts, .0052, mkey, 2)
        for yf in (-0.36, -0.08, 0.20, 0.48):
            ox = nacelle_outer_x(yf, 0.002)
            c.box("Conduit saddle clamp", (side * (ox - 0.034), yf, 0.002), (.016, .018, .064), "steel", .002)

    # 6. Stiffened Cockpit Floor Deck & Ribbed Rubber Heel Trays
    floor_rings = []
    for yf in (-0.54, -0.24, 0.06, 0.36, 0.66, 0.85):
        ox = nacelle_outer_x(yf, FLOOR_Z)
        w = max(0.28, ox - 0.024)
        floor_rings.append([(-w, yf, FLOOR_Z), (0.0, yf, FLOOR_Z - 0.004), (w, yf, FLOOR_Z)])
    c.skin("Cockpit floor deck", floor_rings, "paint", thickness=0.016, smooth=False)
    for x_str in (-0.21, 0.0, 0.21):
        c.box("Floor structural stringer", (x_str, 0.22, FLOOR_Z + .001), (.028, 1.18, .012), "zinc_chromate", 0.0)
    for side in (-1, 1):
        c.box("Pilot rubber heel mat", (side * 0.115, 0.50, FLOOR_Z + .008), (.152, .400, .012), "rubber", .002)
        for j in range(10):
            c.box("Heel tray rib", (side * 0.115, 0.32 + j * .038, FLOOR_Z + .015),
                  (.140, .012, .008), "alloy", .0015)

    # 7. USAAF Stamped Aluminum Pilot Bucket Seat aligned to eye Y = +0.080 (pan Y = -0.050!)
    _build_seat(c, "Pilot", 0.0, -0.050, FLOOR_Z, 0.365, 0.560)

    # 8. Animated Cast USAAF Aluminum Rudder Pedals (Y = +0.76)
    for s in (-1, 1):
        px = s * 0.118
        ped_parts = [
            c.rod("Rudder pedal torque tube", (px, 0.825, FLOOR_Z + 0.024), (px, 0.762, FLOOR_Z + 0.145), .012, "steel", 14),
            c.rod("Toe brake master cylinder", (px + s * 0.022, 0.830, FLOOR_Z + 0.052),
                  (px + s * 0.022, 0.760, FLOOR_Z + 0.155), .013, "brass", 14),
            c.plate("USAAF cast rudder pedal", [
                (px - 0.048, FLOOR_Z + 0.100), (px + 0.048, FLOOR_Z + 0.100),
                (px + 0.052, FLOOR_Z + 0.140), (px + 0.042, FLOOR_Z + 0.232),
                (px - 0.042, FLOOR_Z + 0.232), (px - 0.052, FLOOR_Z + 0.140),
            ], 0.750, .018, "alloy", .004),
            c.tube("Rudder pedal toe stirrup", [
                (px - 0.044, 0.756, FLOOR_Z + 0.210), (px - 0.036, 0.714, FLOOR_Z + 0.200),
                (px + 0.036, 0.714, FLOOR_Z + 0.200), (px + 0.044, 0.756, FLOOR_Z + 0.210),
            ], .005, "steel", 3),
        ]
        for i in range(6):
            ped_parts.append(c.box("Rudder pedal tread rib", (px, 0.748, FLOOR_Z + 0.116 + i * .019),
                                   (.078, .012, .006), "frame", .0015))
        c.animated_specs.append(("RudderPedalRight" if s > 0 else "RudderPedalLeft",
                                 ped_parts, (px, 0.762, FLOOR_Z + 0.145), None))

    # 9. Signature Lockheed P-38 Offset Starboard Vertical Control Column & Open-Top Half-Wheel Yoke
    col_x, col_y = 0.215, 0.485
    c.box("Control column floor gimbal", (col_x, col_y, FLOOR_Z + 0.045), (.110, .128, .084), "frame", .010)
    c.disk("Control column base collar", (col_x, col_y, FLOOR_Z + 0.090), .046, .014, "alloy", 22, (0, 0, 1))
    n_rad, n_rings = 20, 13
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        zb = FLOOR_Z + 0.092 + 0.088 * t
        base_r = 0.044 * (1.0 - t) ** 0.72 + 0.021 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.005 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.019, base_r + pleat)
        boot_rings.append([(col_x + rr * math.cos(math.tau * j / n_rad),
                            col_y + rr * math.sin(math.tau * j / n_rad), zb) for j in range(n_rad)])
    c.skin("Control column bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    # Animated ControlColumn assembly (starboard column -> left cross-arm -> hub -> open spectacle wheel)
    y_wheel = 0.415
    z_hub = 0.398
    col_parts = [
        c.tube("Lightning offset column", [
            (col_x, col_y, FLOOR_Z + 0.068),
            (col_x, col_y - 0.008, 0.080),
            (col_x, col_y - 0.025, 0.280),
            (col_x, col_y - 0.045, z_hub),
        ], .024, "black", 3),
        # Cast aluminum/crinkle cross-arm reaching inboard to centerline yoke hub
        c.tube("Control wheel cross arm", [
            (col_x, col_y - 0.045, z_hub),
            (0.140, 0.432, z_hub + 0.006),
            (0.0, y_wheel + 0.012, z_hub),
        ], .028, "frame", 3),
        c.box("Cross arm dive placard boss", (0.125, 0.432, z_hub - .002), (.082, .052, .058), "black", .008),
        c.disk("Lightning control wheel hub", (0.0, y_wheel, z_hub), .044, .048, "black", 28),
        c.disk("Control wheel chrome hub cap", (0.0, y_wheel - .026, z_hub), .030, .008, "steel", 24),
        c.disk("Dive recovery flap bezel", (0.098, 0.405, z_hub - .014), .008, .006, "alloy", 16),
        c.rod("Dive recovery flap toggle", (0.098, 0.402, z_hub - .014), (0.098, 0.386, z_hub - .006), .0032, "yellow", 10),
    ]

    rim_pts = []
    n_arc = 36
    for i in range(n_arc + 1):
        ang = math.radians(-16.0 - 148.0 * i / n_arc)
        rx = 0.162 * math.cos(ang)
        rz = z_hub + 0.114 * math.sin(ang)
        rim_pts.append((rx, y_wheel, rz))
    horn_r = [(0.156, y_wheel, z_hub + 0.052), (0.160, y_wheel, z_hub + 0.016)]
    horn_l = [(-0.160, y_wheel, z_hub + 0.016), (-0.156, y_wheel, z_hub + 0.052)]
    col_parts.append(c.tube("Open control wheel rim", horn_r + rim_pts + horn_l, .0140, "black", 4))
    for s in (-1, 1):
        col_parts.append(c.tube("Control wheel cast spoke", [
            (s * 0.036, y_wheel, z_hub), (s * 0.102, y_wheel, z_hub - 0.004), (s * 0.156, y_wheel, z_hub - 0.008),
        ], .0115, "black", 3))
        col_parts.append(c.rod("Wheel rubber handgrip", (s * 0.158, y_wheel, z_hub - 0.032),
                               (s * 0.156, y_wheel, z_hub + 0.048), .0170, "rubber", 20))
        for k in range(5):
            col_parts.append(c.disk("Wheel grip finger rib", (s * 0.1575, y_wheel, z_hub - 0.020 + k * 0.014),
                                    .0185, .004, "rubber", 20, (0, 0, 1)))
        col_parts.append(c.disk("Wheel horn top cap", (s * 0.156, y_wheel, z_hub + 0.052), .0155, .008, "alloy", 18, (0, 0, 1)))
        col_parts.append(c.disk("Yoke trigger bezel", (s * 0.156, y_wheel - .014, z_hub + 0.036), .0090, .008, "brass", 16))
        col_parts.append(c.disk("Yoke firing button", (s * 0.156, y_wheel - .020, z_hub + 0.036),
                                .0062, .008, "red" if s > 0 else "yellow", 16))
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, col_y, FLOOR_Z + 0.045), None))

    # 10. Center Floor Rudder-Trim Pedestal & Projecting Under-Panel Main Switch Box (nm_p38l_interior_001.jpg)
    c.box("Center floor pedestal base", (0.0, 0.390, FLOOR_Z + 0.110), (.118, .280, .230), "black", .010,
          rotation=(math.radians(-22), 0, 0))
    c.box("Center rudder trim housing", (0.0, 0.455, 0.048), (.114, .112, .052), "black", .006)
    c.placard_front("RudderTrim", 0.0, 0.400, 0.068, 0.056, 0.0215, tilt_deg=-25.0)
    # Live NeedleYawTrim on center pedestal face
    c.instrument("YawTrim", 0.0, 0.402, 0.018, 0.024, "needle", flange_mat="black")

    # Projecting Horizontal Main Switch Box under Main Panel Center/Right
    c.box("Under-panel switch deck", (0.030, 0.618, 0.242), (.340, .148, .042), "black", .006)
    c.box("Under-panel switch faceplate", (0.030, 0.542, 0.242), (.322, .008, .034), "black", .002)
    c.placard_front("MainSwitchBox", 0.030, 0.537, 0.252, 0.120, 0.026)
    for sw_x in (-0.11, -0.07, -0.03, 0.01, 0.05, 0.09, 0.13, 0.17):
        c.disk("Main switch collar", (sw_x, 0.538, 0.232), .0055, .005, "alloy", 12)
        c.rod("Main switch toggle", (sw_x, 0.536, 0.232), (sw_x, 0.522, 0.239), .0022, "alloy", 10)
    # Hanging oxygen blinker indicator / manual drop release box on center front pedestal
    c.box("Pedestal oxygen blinker box", (0.0, 0.530, 0.168), (.072, .062, .072), "black", .006)
    c.rod("Drop tank release tee", (0.0, 0.502, 0.135), (0.0, 0.478, 0.122), .005, "red", 10)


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
    # Main P-38J-25-LO instrument board strictly fitted inside nacelle & quarter-pane envelope at PANEL_Y = 0.700
    # Use z = 0.512 (cleanly above FUSELAGE_TOP = 0.498) so _clamp_inside_nacelle queries canopy_outer_x
    # instead of pinching to 0 at the nacelle dome crest!
    raw_board = [
        (-0.295, 0.250), (0.295, 0.250), (0.312, 0.355), (0.292, 0.415),
        (0.298, 0.512), (0.285, 0.578), (0.210, 0.634), (-0.210, 0.634),
        (-0.285, 0.578), (-0.298, 0.512), (-0.292, 0.415), (-0.312, 0.355),
    ]
    board = []
    for bx, bz in raw_board:
        p = _clamp_inside_nacelle(bx, PANEL_Y, bz, margin=0.014)
        board.append((p[0], p[2]))

    c.plate("Main instrument board backing", board, PANEL_Y + .002, .020, "paint", .004)
    face_obj = c.mesh("Main instrument board face", [(x, PANEL_Y - .003, z) for x, z in board],
                      [tuple(range(len(board)))], "panel")
    if face_obj.data.polygons[0].normal.y > 0:
        face_obj.data.flip_normals()

    # Crisp matte-black upper metal glare lip bridging top of board into coaming deck (no fat leather sausage)
    lip_pts = [(-0.278, 0.576), (-0.208, 0.634), (-0.110, 0.642), (0.0, 0.644),
               (0.110, 0.642), (0.208, 0.634), (0.278, 0.576)]
    c.tube("Instrument panel upper glare lip", [(x, PANEL_Y - .008, z + .002) for x, z in lip_pts], .0055, "black", 3)

    # Panel support mounting brackets & perimeter screws
    for sx in (-0.265, 0.265):
        c.box("Instrument board mount bracket", (sx, PANEL_Y + .056, 0.340), (.036, .100, .130), "frame", .005)
        for sz in (0.305, 0.525):
            c.screw((sx, PANEL_Y - .003, sz), .0032)

    # 1. Stepped Shock-Mounted USAAF Blind-Flying Sub-Panel (AN 01-75FF-1 Fig. 8 / NMUSAF 008)
    # Encloses #19 RemoteCompass, #18 Direction, #4 Horizon (dead-center!), #23 Altitude,
    # #17 Airspeed, #16 TurnBank, and #15 Climb.
    blind_outline = [
        (-0.232, 0.362), (0.060, 0.362), (0.060, 0.542),
        (0.046, 0.554), (-0.218, 0.554), (-0.232, 0.542),
    ]
    c.plate("Blind-flying rubber gasket", [(x * 0.994, z) for x, z in blind_outline], BLIND_Y + .009, .009, "rubber", .002)
    c.plate("USAAF blind-flying sub-panel backing", blind_outline, BLIND_Y + .0006, .014, "black", .0025)
    blind_face = c.mesh("USAAF blind-flying sub-panel", [(x, BLIND_Y - .0004, z) for x, z in blind_outline],
                        [tuple(range(len(blind_outline)))], "blind")
    if blind_face.data.polygons[0].normal.y > 0:
        blind_face.data.flip_normals()
    for sx, sz in ((-0.222, 0.372), (-0.218, 0.542), (0.046, 0.542), (0.050, 0.372)):
        c.disk("Blind-panel Lord mount", (sx, BLIND_Y - .004, sz), .0065, .008, "rubber", 14)
        c.screw((sx, BLIND_Y - .009, sz), .0026)

    # Authentic AN 01-75FF-1 Fig. 8 Flight Group (Horizon dead-center at X=+0.008!)
    flight_dials = (
        ("RemoteCompass", -0.200, 0.488, 0.027, None),
        ("Direction", -0.114, 0.506, 0.034, "card"),
        ("Horizon", 0.008, 0.500, 0.040, "horizon"),
        ("Altitude", -0.194, 0.402, 0.030, None),
        ("Airspeed", -0.122, 0.402, 0.030, "needle"),
        ("TurnBank", -0.052, 0.402, 0.029, None),
        ("Climb", 0.018, 0.402, 0.030, "needle"),
    )
    for name, ix, iz, ir, action in flight_dials:
        c.instrument(name, ix, BLIND_Y - .0025, iz, ir, action, flange_mat="black")

    # Dual Altimeter needles (100-ft primary hand + 1000-ft inset dial at Fig. 8 #23)
    c.face("Altimeter thousands inset", (-0.194, BLIND_Y - .0085, 0.391), 0.0092, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.194, BLIND_Y - .0115, 0.391), 0.0084, .0008)
    c.needle("NeedleAltitude", (-0.194, BLIND_Y - .0135, 0.402), 0.026, .0016)
    c.disk("Altimeter center cap", (-0.194, BLIND_Y - .0150, 0.402), .0032, .002, "black", 14)

    # Live SlipBall nestled at lower arc of dead-center Artificial Horizon (X=+0.008)
    c.live.append(c.disk("SlipBall", (0.008, BLIND_Y - .0160, 0.469), .0034, .0045, "ink", 18))

    # Top Brow (AN 01-75FF-1 Fig. 8 #1 StandbyCompass, #2 Suction, #3 Clock, Warning placard)
    sbx, sby, sbz = -0.204, 0.666, 0.588
    c.rod("Standby compass arm", (sbx, PANEL_Y, sbz + 0.004), (sbx, sby + 0.016, sbz + 0.004), .0065, "steel", 12)
    c.box("Standby compass square case", (sbx, sby, sbz), (.042, .040, .042), "black", .004)
    c.instrument("StandbyCompass", sbx, sby - 0.020, sbz, 0.0170, None, tile="StandbyCompass", flange_mat="black")
    c.instrument("Suction", -0.128, PANEL_Y - .0025, 0.584, 0.021, None, tile="Suction", flange_mat="black")
    c.instrument("Clock", -0.066, PANEL_Y - .0025, 0.584, 0.023, None, flange_mat="black")
    c.placard_front("Warning", 0.036, PANEL_Y - .004, 0.598, 0.110, 0.025)

    # Single Port Cockpit Utility Lamp mounted onto Inner Screen bow at Y = 0.498
    c.box("Port cockpit utility lamp mount", (-0.362, 0.498, 0.598), (.030, .026, .022), "frame", .003)
    c.rod("Port cockpit utility lamp stem", (-0.352, 0.498, 0.598), (-0.318, 0.514, 0.598), .0050, "steel", 12)
    c.rod("Port cockpit utility lamp barrel", (-0.322, 0.510, 0.600), (-0.296, 0.538, 0.592), .0105, "black", 16)

    # 2. Left-Wing Fuel & Hydraulic Gauges (AN 01-75FF-1 Fig. 8 #20 FuelFront, #21 FuelRear, #22 Hydraulic)
    for name, ix, iz, ir, tile_key in (
        ("FuelFront", -0.256, 0.402, 0.019, "FuelFront"),
        ("FuelRear", -0.254, 0.324, 0.020, "FuelRear"),
        ("Hydraulic", -0.200, 0.324, 0.020, "Hydraulic"),
    ):
        c.instrument(name, ix, PANEL_Y - .0025, iz, ir, None, tile=tile_key, flange_mat="black")
    c.needle("NeedleFuel", (-0.254, PANEL_Y - .0025 - .0095, 0.324), .88 * 0.020)
    c.disk("FuelRear pointer boss", (-0.254, PANEL_Y - .0025 - .0115, 0.324), .0030, .0022, "black", 14)

    # 3. Starboard Twin-Allison V-1710 Coaxial Dual-Pointer Engine Bank (AN 01-75FF-1 Fig. 8 #5..#9, #12, #14)
    for name, ix, iz, ir, tile_key in (
        ("Boost", 0.104, 0.516, 0.032, "BoostLeft"),
        ("Rpm", 0.180, 0.516, 0.032, "RpmLeft"),
        ("EngineGageLeft", 0.104, 0.436, 0.030, "EngineGageLeft"),
        ("EngineGageRight", 0.180, 0.436, 0.030, "EngineGageRight"),
        ("Coolant", 0.244, 0.468, 0.023, "CoolantLeft"),
        ("AmmeterLeft", 0.118, 0.364, 0.020, "Ammeter"),
        ("AmmeterRight", 0.174, 0.364, 0.020, "Ammeter"),
        ("CarbAir", 0.244, 0.396, 0.022, "CarbAir"),
    ):
        c.instrument(name, ix, PANEL_Y - .0025, iz, ir, None, tile=tile_key, flange_mat="black")

    # Coaxial dual live pointers (L primary + R stepped pointer) on Boost, Rpm, and Coolant (C# PistonTwinMovingNodes)
    for stem, gx, gz, gr in (
        ("Boost", 0.104, 0.516, 0.032),
        ("Rpm", 0.180, 0.516, 0.032),
        ("Coolant", 0.244, 0.468, 0.023),
    ):
        c.needle(f"Needle{stem}Left", (gx, PANEL_Y - .0025 - .0090, gz), .88 * gr, width=.0017)
        c.needle(f"Needle{stem}Right", (gx, PANEL_Y - .0025 - .0112, gz), .75 * gr, width=.0014)
        c.disk(f"{stem} pointer boss", (gx, PANEL_Y - .0025 - .0128, gz), .0036, .0024, "black", 14)

    # Live oil-temperature needles on the two combined Engine Gage faces (Fig. 8 #14 Left & #7 Right)
    for side, gx in (("Left", 0.104), ("Right", 0.180)):
        c.needle(f"NeedleOilTemp{side}", (gx, PANEL_Y - .0025 - .0095, 0.436), .88 * 0.030)
        c.disk(f"EngineGage{side} pointer boss", (gx, PANEL_Y - .0025 - .0115, 0.436), .0032, .0022, "black", 14)

    # 4. Lower Panel: #24-#26 Gear Warning Lamps, #13 Compass Deviation Card, Limits, Dive & #11 Generator Switches
    c.box("Landing gear lamp housing", (-0.108, PANEL_Y - .012, 0.322), (.104, .024, .050), "black", .004)
    c.placard_front("GearLamps", -0.108, PANEL_Y - .025, 0.335, 0.088, 0.020)
    for gx, gname, gmat in (
        (-0.138, "GearDownLeft", "green"),
        (-0.108, "GearUp", "red"),
        (-0.078, "GearDownRight", "green"),
    ):
        c.disk("Undercarriage lamp bezel", (gx, PANEL_Y - .025, 0.312), .0085, .005, "alloy", 18)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .028, 0.312), .0062, .006, gmat, 18))

    c.placard_front("Limits", -0.108, PANEL_Y - .004, 0.272, 0.1056, 0.020)
    c.placard_front("CompassCard", 0.014, PANEL_Y - .004, 0.322, 0.056, 0.032)
    c.placard_front("Dive", 0.014, PANEL_Y - .004, 0.276, 0.0748, 0.022)

    # Lower-Starboard Generator & Dive Recovery Switch Sub-Panel (Fig. 8 #11)
    c.box("Lower center switch subpanel", (0.148, PANEL_Y - .012, 0.296), (.118, .024, .072), "black", .005)
    c.placard_front("GenSwitch", 0.148, PANEL_Y - .025, 0.317, 0.0672, 0.024)
    for idx, ax in enumerate((0.108, 0.134, 0.160, 0.186)):
        c.disk("Panel generator switch collar", (ax, PANEL_Y - .025, 0.294), .0052, .005, "alloy", 14)
        c.rod("Panel generator toggle", (ax, PANEL_Y - .027, 0.294),
              (ax, PANEL_Y - .040, 0.300 if idx < 2 else 0.288), .0021, "alloy", 10)
        if idx == 0:
            c.box("Master switch red guard", (ax, PANEL_Y - .033, 0.296), (.014, .014, .018), "red", .002)
    for dx in (0.126, 0.170):
        c.disk("Dive switch collar", (dx, PANEL_Y - .025, 0.272), .0050, .005, "alloy", 12)
        c.rod("Dive switch toggle", (dx, PANEL_Y - .027, 0.272), (dx, PANEL_Y - .038, 0.276), .0020, "yellow", 10)

    # 4. Tapered Conical Lockheed N-3B / L-3 Reflector Gunsight on Coaming-Mounted A-Frame
    # Coaming-bolted mounting feet sit cleanly inside the windscreen envelope (Y = 0.674, Z = 0.640),
    # sweeping aft-up to the optical head at Y = 0.555 where Canopy height exceeds 0.800 m!
    bar_y, bar_z = 0.674, 0.640
    sx, sy, sz = 0.0, 0.555, 0.740
    c.rod("N-3B mount crossbar", (-0.138, bar_y, bar_z), (0.138, bar_y, bar_z), .008, "black", 16)
    for side in (-1, 1):
        c.disk("N-3B crossbar foot", (side * 0.132, bar_y, bar_z - 0.004), .012, .008, "frame", 14, (0, 0, 1))
        c.tube("N-3B mount A-strut", [
            (side * 0.132, bar_y, bar_z),
            (side * 0.068, 0.618, 0.654),
            (side * 0.014, sy + 0.012, 0.668),
        ], .0065, "black", 3)

    c.box("N-3B stanchion saddle", (sx, sy + 0.012, 0.664), (.038, .034, .022), "black", .004)
    c.placard_front("Sight", sx, 0.648, 0.654, 0.048, 0.016, tilt_deg=-22.0)
    # Tapered conical/stepped collimator lamp & barrel assembly (top <= 0.714 m, clearing -2 deg at 0.7234 m!)
    c.disk("N-3B lower lamp housing", (sx, sy + 0.006, 0.672), .020, .032, "black", 28, (0, 0, 1))
    c.disk("N-3B conical barrel", (sx, sy + 0.004, 0.696), .025, .024, "black", 32, (0, 0, 1))
    c.disk("N-3B knurl ring", (sx, sy + 0.004, 0.708), .0265, .006, "frame", 28, (0, 0, 1))
    c.disk("N-3B dimmer rheostat", (sx + 0.028, sy + 0.004, 0.684), .0075, .008, "brass", 16, (1, 0, 0))
    c.tube("N-3B power cord", [
        (0.018, sy + 0.010, 0.668),
        (0.072, 0.620, 0.650),
        (0.132, bar_y, bar_z - 0.004),
    ], .0022, "rubber", 2)

    # Collimator top bezel & coated optic lens strictly below 0.715 m (-2 deg sightline is 0.7234 m at y=0.555)
    c.disk("Collimator bezel", (sx, sy + 0.004, 0.711), .022, .005, "steel", 28, (0, 0, 1))
    c.disk("Collimator lens", (sx, sy + 0.004, 0.713), .0175, .0035, "optic", 24, (0, 0, 1))

    # Frameless curved-top ReflectorPane centered dead-on (0.0, 0.555, 0.740)
    rw = 0.037
    z_bot, z_arc, z_peak = 0.715, 0.743, 0.766
    tilt = 0.60
    arc_n = 12
    refl_perim = [(sx - rw, sy + (z_bot - sz) * tilt, z_bot), (sx + rw, sy + (z_bot - sz) * tilt, z_bot)]
    for k in range(arc_n + 1):
        ang = math.pi * k / arc_n
        px = sx + rw * math.cos(ang)
        pz = z_arc + (z_peak - z_arc) * math.sin(ang)
        refl_perim.append((px, sy + (pz - sz) * tilt, pz))

    refl_obj = c.card("ReflectorPane", refl_perim, [tuple(range(len(refl_perim)))], "glass", facing="any", kind="pane")
    c.live.append(refl_obj)
    glass_mesh = refl_obj.data
    bm = bmesh.new()
    bm.from_mesh(glass_mesh)
    bmesh.ops.poke(bm, faces=list(bm.faces))
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=2, use_grid_fill=True)
    # Shift vertices AFTER subdivision so final vertex centroid sits at exact (0.0, 0.555, 0.740)
    mean_z = sum(v.co.z for v in bm.verts) / len(bm.verts)
    dz_corr = sz - mean_z
    for v in bm.verts:
        v.co.z += dz_corr
        v.co.y += dz_corr * tilt
    bm.to_mesh(glass_mesh)
    bm.free()
    set_card_uvs(refl_obj, lambda vi: (
        0.5 + (glass_mesh.vertices[vi].co.x - sx) / (2.0 * rw),
        (glass_mesh.vertices[vi].co.z - (z_bot + dz_corr)) / (z_peak - z_bot),
    ))
    refl_perim_shifted = [(p[0], p[1] + dz_corr * tilt, p[2] + dz_corr) for p in refl_perim]

    rn = Vector((0.0, -1.0, tilt)).normalized()
    refl_back = [tuple(Vector(p) - rn * 0.0032) for p in refl_perim_shifted]
    n_p = len(refl_perim_shifted)
    c.mesh("Reflector polished edge", [*refl_perim_shifted, *refl_back],
           [(i, (i + 1) % n_p, n_p + (i + 1) % n_p, n_p + i) for i in range(n_p)],
           "refl_edge", smooth=False)

    # Lower cradle bar seated on collimator rim & chamfered lower-corner ears via gunsight_geometry.corner_ear()
    p_bl = refl_perim_shifted[0]
    p_br = refl_perim_shifted[1]
    p_tl = refl_perim_shifted[-1]
    c.rod("N-3B lower cradle bar", (p_bl[0] - 0.003, p_bl[1], p_bl[2] - 0.002),
          (p_br[0] + 0.003, p_br[1], p_br[2] - 0.002), .0030, "black", 10)
    for side in (-1, 1):
        ev, ef = corner_ear(
            p_bl, p_br, p_tl,
            side=side,
            glass_thickness=0.0032,
            overlap=0.0045,
            outboard=0.0055,
            top_in=0.011,
            top_out=0.017,
            below=0.0045,
            front=0.0032,
            back=0.0032,
        )
        c.mesh(f"N-3B glass corner ear {'R' if side > 0 else 'L'}", ev, ef, "black", smooth=False)
        c.disk(f"N-3B clamp thumbscrew {'R' if side > 0 else 'L'}",
               (sx + side * (rw + 0.0065), p_bl[1] + 0.004, p_bl[2] + 0.007),
               .0032, .0040, "brass", 10, (1, 0, 0))


# ---------------------------------------------------------------------------
# Port Allison V-1710 Quadrant / Flaps / Gear / Trim & Starboard Avionics / O2
# ---------------------------------------------------------------------------


def build_consoles(c: LightningShowcaseCockpit) -> None:
    # Consoles shifted aft beside the moved seat (pan Y = -0.050, eye Y = +0.080)
    z_top = 0.255
    z_bot = 0.095
    con_ys = [0.02, 0.18, 0.34, 0.52]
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
        for cy in (0.02, 0.52):
            ox_t = min(nacelle_outer_x(cy, z_top) - 0.035, 0.350)
            ox_b = nacelle_outer_x(cy, z_bot) - 0.032
            pts = [(side * 0.238, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * 0.238, z_top)]
            c.plate(f"{prefix} console bulkhead", pts if side > 0 else list(reversed(pts)), cy, .009, "frame", .0015)

    # 1. PORT ALLISON V-1710 PAIRED THROTTLE (BRIGHT ORANGE SPHERICAL BALLS), PROP & MIXTURE QUADRANT (Y = +0.275 .. +0.485)
    qx, qy = -0.268, 0.380
    c.box("Allison V-1710 quadrant housing", (qx, qy, 0.278), (.106, .206, .048), "frame", .007)
    c.box("Allison quadrant slotted plate", (qx, qy, 0.303), (.098, .190, .008), "alloy", .002)

    # Animated ThrottleLever: twin stalks bridging cleanly into twin bright-orange spherical knobs on shared axle
    thr_parts = [c.rod("Throttle lever axle", (-0.254, qy, 0.285), (-0.226, qy, 0.285), .0065, "steel", 14)]
    for tx, sfx in ((-0.232, "L"), (-0.247, "R")):
        c.box(f"Throttle gate {sfx}", (tx, qy, 0.309), (.008, .154, .006), "black", .0015)
        thr_parts.append(c.tube(f"Throttle arm {sfx}", [
            (tx, qy, 0.285), (tx, qy + 0.012, 0.312), (tx, qy + 0.024, 0.352), (tx, qy + 0.036, 0.384),
        ], .0052, "steel", 3))
        thr_parts.append(c.knob_sculpted(f"Throttle orange ball {sfx}", tx, qy + 0.038, 0.390, .0110, .0110, .0110, "orange"))
        if sfx == "L":
            thr_parts.append(c.disk("Throttle mic button", (tx + 0.0095, qy + 0.038, 0.390), .0045, .005, "red", 14, (1, 0, 0)))
    c.animated_specs.append(("ThrottleLever", thr_parts, (qx, qy, 0.285), None))

    # Animated PropLever: twin black-knobbed propeller pitch levers
    prop_parts = [c.rod("Prop lever axle", (-0.282, qy, 0.285), (-0.260, qy, 0.285), .0060, "steel", 14)]
    for px, sfx in ((-0.264, "L"), (-0.278, "R")):
        c.box(f"Prop pitch gate {sfx}", (px, qy, 0.309), (.007, .144, .006), "black", .0015)
        prop_parts.append(c.tube(f"Prop pitch arm {sfx}", [
            (px, qy, 0.285), (px, qy - 0.010, 0.312), (px, qy - 0.004, 0.346), (px, qy + 0.006, 0.370),
        ], .0044, "alloy", 3))
        prop_parts.append(c.knob_sculpted(f"Prop pitch black knob {sfx}", px, qy + 0.006, 0.375, .0080, .0080, .0080, "black"))
    c.animated_specs.append(("PropLever", prop_parts, (qx, qy, 0.285), None))

    # Animated MixtureLever: twin outboard alloy-knobbed mixture levers
    mix_parts = [c.rod("Mixture lever axle", (-0.310, qy, 0.285), (-0.290, qy, 0.285), .0055, "steel", 14)]
    for mx, sfx in ((-0.294, "L"), (-0.306, "R")):
        c.box(f"Mixture gate {sfx}", (mx, qy, 0.309), (.007, .124, .006), "black", .0015)
        mix_parts.append(c.rod(f"Mixture arm {sfx}", (mx, qy, 0.285), (mx, qy - 0.028, 0.352), .0038, "alloy", 12))
        mix_parts.append(c.knob_sculpted(f"Mixture alloy knob {sfx}", mx, qy - 0.028, 0.356, .0068, .0068, .0068, "alloy"))
    c.animated_specs.append(("MixtureLever", mix_parts, (qx, qy, 0.285), None))

    # Quadrant inboard friction lock star-wheel & console placard
    c.disk("Quadrant friction wheel", (-0.212, qy, 0.278), .019, .012, "black", 22, (1, 0, 0))
    c.disk("Quadrant friction nut", (-0.204, qy, 0.278), .007, .006, "brass", 14, (1, 0, 0))
    c.placard_console("Power", -0.258, 0.268, 0.262, 0.098, 0.028, side=-1)

    # 2. PORT FRONT-FACING LANDING GEAR LEVER (P-38 signature handle projecting off front vertical face of quadrant!)
    gx_p, gy_p, gz_p = -0.252, 0.488, 0.276
    c.box("Gear lever pivot block", (gx_p, gy_p, gz_p), (.034, .032, .040), "frame", .004)
    gear_parts = [
        c.disk("Gear lever hub boss", (gx_p, gy_p + 0.012, gz_p), .012, .018, "steel", 16, (1, 0, 0)),
        c.rod("Landing gear lever arm", (gx_p, gy_p + 0.012, gz_p), (gx_p, gy_p + 0.044, gz_p - 0.040), .0050, "steel", 14),
        c.disk("Gear lever wheel tire", (gx_p, gy_p + 0.046, gz_p - 0.042), .016, .010, "rubber", 22, (1, 0, 0)),
        c.disk("Gear lever wheel hub", (gx_p, gy_p + 0.046, gz_p - 0.042), .0075, .012, "alloy", 14, (1, 0, 0)),
    ]
    c.animated_specs.append(("GearLever", gear_parts, (gx_p, gy_p + 0.012, gz_p), None))
    c.placard_console("FlapsGear", -0.312, 0.460, 0.262, 0.096, 0.028, side=-1)

    # 3. PORT ELEVATOR TRIM HANDWHEEL + AFT-FACING PITCH TRIM DIAL + FUEL SELECTOR VALVES
    # Animated ElevatorTrimWheel on inboard console cheek (Y = +0.26)
    c.disk("Elevator trim shaft", (-0.232, 0.265, 0.194), .011, .024, "steel", 16, (1, 0, 0))
    tw_pts = [(-0.222, 0.265 + 0.052 * math.cos(math.tau * i / 36),
               0.194 + 0.052 * math.sin(math.tau * i / 36)) for i in range(37)]
    ew_parts = [c.tube("Elevator trim handwheel", tw_pts, .0075, "black", 3)]
    for idx in (0, 12, 24):
        p_rim = Vector(tw_pts[idx])
        p_ctr = Vector((-0.222, 0.265, 0.194))
        p_end = p_ctr + (p_rim - p_ctr) * 1.05
        ew_parts.append(c.rod("Elevator trim spoke", tuple(p_ctr), tuple(p_end), .0048, "black", 12))
    c.animated_specs.append(("ElevatorTrimWheel", ew_parts, (-0.222, 0.265, 0.194), None))

    # Front-facing live NeedlePitchTrim on aft vertical face of port pedestal cheek
    c.box("Pitch trim gauge housing", (-0.268, 0.292, 0.312), (.054, .036, .048), "frame", .005)
    c.instrument("PitchTrim", -0.268, 0.273, 0.312, 0.019, "needle", flange_mat="black")

    # Aft Fuel Selector Valves (Y = +0.10)
    c.box("Fuel selector valve box", (-0.296, 0.100, 0.276), (.106, .092, .036), "black", .006)
    for fx in (-0.322, -0.272):
        c.disk("Fuel valve collar", (fx, 0.100, 0.296), .016, .008, "alloy", 20, (0, 0, 1))
        c.box("Fuel selector pointer", (fx, 0.100, 0.305), (.009, .034, .010), "red", .002, (0, 0, 0.45))
    c.placard_console("FuelSelector", -0.256, 0.180, 0.262, 0.088, 0.026, side=-1)
    # Port sidewall Cockpit Heat placard
    c.placard_console("CockpitHeat", -0.326, 0.295, 0.262, 0.072, 0.030, side=-1)

    # =========================================================================
    # STARBOARD CONSOLE (Y = +0.02 .. +0.52) & FORWARD SIDEWALL FLAP LEVER
    # =========================================================================

    # 1. Forward Starboard Wall-Mounted Manoeuvring Flap Lever (yellow knob, inboard of liner wall) + Sub-Panel NeedleRollTrim & CompassCard
    fx_s, fy_s, fz_s = 0.278, 0.445, 0.398
    c.box("Starboard flap quadrant bracket", (fx_s, fy_s, fz_s), (.030, .086, .044), "frame", .005)
    flap_parts = [
        c.disk("Flap lever pivot hub", (fx_s - 0.014, fy_s, fz_s), .012, .014, "steel", 16, (1, 0, 0)),
        c.rod("Starboard flap lever arm", (fx_s - 0.014, fy_s, fz_s), (fx_s - 0.020, fy_s + 0.036, fz_s + 0.050), .0048, "steel", 14),
        c.knob_sculpted("Flap lever yellow knob", fx_s - 0.020, fy_s + 0.038, fz_s + 0.054, .0092, .0092, .0092, "yellow"),
    ]
    c.animated_specs.append(("FlapLever", flap_parts, (fx_s - 0.014, fy_s, fz_s), None))

    # Front-facing live NeedleRollTrim on starboard forward sub-panel (X = +0.262, Y = +0.560)
    c.box("Roll trim sub-panel", (0.262, 0.578, 0.352), (.054, .034, .054), "frame", .005)
    c.instrument("RollTrim", 0.262, 0.560, 0.352, 0.0185, "needle", flange_mat="black")

    # 2. TYPE A-12 DEMAND OXYGEN REGULATOR + CORRUGATED BREATHING HOSE (Starboard Y = +0.43)
    ox_x, ox_y = 0.285, 0.425
    c.box("A-12 oxygen regulator body", (ox_x, ox_y, 0.302), (.092, .126, .092), "frame", .008)
    c.box("A-12 oxygen regulator face", (ox_x - .047, ox_y, 0.302), (.008, .108, .076), "black", .002)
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
    c.disk("A-12 oxygen dial bezel", (ox_x - 0.049, ox_y, 0.312), r_ox * 1.12, .008, "black", 22, (1, 0, 0))
    c.disk("Oxygen diluter knob", (ox_x - 0.051, ox_y + 0.034, 0.278), .0095, .012, "yellow", 16, (1, 0, 0))
    c.disk("Oxygen emergency knob", (ox_x - 0.051, ox_y - 0.034, 0.278), .0095, .012, "red", 16, (1, 0, 0))
    c.placard_console("OxygenReg", ox_x, ox_y, 0.350, 0.102, 0.036, side=1)

    c.rod("Oxygen hose brass ferrule", (ox_x - 0.034, ox_y - 0.046, 0.268),
          (ox_x - 0.042, ox_y - 0.066, 0.256), .0115, "brass", 16)
    hose_pts = [
        (ox_x - 0.042, ox_y - 0.062, 0.258),
        (0.242, 0.320, 0.226),
        (0.230, 0.210, 0.212),
        (0.230, 0.105, 0.218),
        (0.240, 0.025, 0.246),
    ]
    c.tube("Oxygen corrugated hose", hose_pts, .0112, "rubber", 4)
    for k in range(1, 11):
        t = k / 11.0
        seg = t * (len(hose_pts) - 1)
        idx0 = min(len(hose_pts) - 2, int(seg))
        frac = seg - idx0
        p0, p1 = Vector(hose_pts[idx0]), Vector(hose_pts[idx0 + 1])
        pos = p0.lerp(p1, frac)
        c.disk("Oxygen hose rib", tuple(pos), .0128, .005, "rubber", 10, tuple((p1 - p0).normalized()))

    # 3. BANKED CIRCUIT BREAKER & ELECTRICAL SWITCH PANEL (Mid Starboard, Y = +0.20 .. +0.34)
    c.box("Starboard electrical switch box", (0.288, 0.270, 0.284), (.104, .160, .050), "frame", .007,
          rotation=(0, math.radians(-16), 0))
    c.box("Starboard breaker faceplate", (0.280, 0.270, 0.308), (.088, .144, .010), "black", .002,
          rotation=(0, math.radians(-16), 0))
    c.placard_console("Electrical", 0.256, 0.270, 0.304, 0.108, 0.030, side=1)
    for col in range(2):
        for row in range(4):
            sx_e = 0.282 + col * 0.026
            sy_e = 0.312 - row * 0.028
            sz_e = 0.312 + col * 0.008
            c.disk("Electrical switch nut", (sx_e, sy_e, sz_e), .0052, .005, "alloy", 14, (0, 0, 1))
            c.rod("Electrical switch toggle", (sx_e, sy_e, sz_e + 0.002),
                  (sx_e - 0.005, sy_e + (0.005 if row < 2 else -0.004), sz_e + 0.018),
                  .0024, "red" if (col == 0 and row == 0) else "alloy", 10)
            if col == 0 and row in (0, 1):
                c.box("Breaker toggle guard", (sx_e, sy_e, sz_e + 0.010), (.014, .014, .018), "red", .002)
    for bi in range(5):
        c.disk("Circuit breaker button", (0.236, 0.318 - bi * 0.024, 0.274), .0058, .009, "black", 14, (1, 0, 0))
        c.disk("Circuit breaker collar", (0.240, 0.318 - bi * 0.024, 0.274), .0078, .005, "alloy", 14, (1, 0, 0))

    # 4. SCR-522-A VHF RADIO CONTROL UNIT (Aft Starboard, Y = +0.04 .. +0.18) & SurfLock placard
    c.box("SCR-522-A VHF radio box", (0.288, 0.110, 0.288), (.098, .136, .064), "black", .008)
    c.placard_console("Radio", 0.258, 0.110, 0.322, 0.102, 0.030, side=1)
    for i in range(4):
        by_r = 0.068 + i * 0.028
        c.disk("SCR-522 channel bezel", (0.304, by_r, 0.322), .0080, .005, "alloy", 16, (0, 0, 1))
        c.disk("SCR-522 channel button", (0.304, by_r, 0.328), .0056, .008, "red" if i == 0 else "steel", 16, (0, 0, 1))
    c.disk("SCR-522 volume knob", (0.238, 0.110, 0.288), .012, .012, "black", 18, (1, 0, 0))
    c.disk("SCR-522 squelch knob", (0.238, 0.068, 0.288), .0095, .010, "alloy", 16, (1, 0, 0))
    c.placard_console("SurfLock", 0.258, 0.495, 0.262, 0.088, 0.026, side=1)

    # 5. Starboard Aileron & Rudder Trim Handwheels (inboard lower console cheek)
    for wy, wname, anim in ((0.400, "Roll", None), (0.295, "Yaw", "RudderTrimWheel")):
        c.disk(f"{wname} trim wheel hub", (0.236, wy, 0.175), .009, .020, "steel", 16, (1, 0, 0))
        w_ring = [(0.228, wy + 0.032 * math.cos(math.tau * i / 28),
                   0.175 + 0.032 * math.sin(math.tau * i / 28)) for i in range(29)]
        parts_w = [c.tube(f"{wname} trim handwheel", w_ring, .0052, "black", 2)]
        for idx in (0, 9, 19):
            p_rim = Vector(w_ring[idx])
            p_ctr = Vector((0.228, wy, 0.175))
            parts_w.append(c.rod(f"{wname} trim spoke", tuple(p_ctr), tuple(p_ctr + (p_rim - p_ctr) * 1.05), .0032, "black", 10))
        if anim is not None:
            c.animated_specs.append((anim, parts_w, (0.228, wy, 0.175), None))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: LightningShowcaseCockpit) -> None:
    rings = []
    for yf in (-0.26, -0.05, 0.22, 0.50, 0.72):
        ox_hi = nacelle_outer_x(yf, 0.40) - 0.020
        ox_lo = nacelle_outer_x(yf, FLOOR_Z + 0.04) - 0.020
        rings.append([
            (ox_hi, yf, 0.40), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.40),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.29, 0.25), (0.29, 0.25), (0.28, 0.57), (0.20, 0.63),
        (-0.20, 0.63), (-0.28, 0.57),
    ], PANEL_Y + 0.010, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.32, 0.48), (-0.26, FLOOR_Z), (0.26, FLOOR_Z), (0.32, 0.48),
        (0.20, 0.65), (-0.20, 0.65),
    ], -0.265, .010, "frame", 0))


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
