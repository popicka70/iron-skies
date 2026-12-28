"""Build the showcase Vickers Wellington B Mk X ("Wimpy") dual flight-deck cockpit
(serial HE239, codes NA-Y, No. 428 Squadron RCAF, RAF Bomber Command;
2× Bristol Hercules VI/XVI 14-cylinder sleeve-valve air-cooled radial engines).

Fitted directly to `wellington-bx_lod0.glb` exterior BVHs (`FuselageFront`,
`FuselageCenter`, `FuselageRear`, `Canopy`, `CanopyHoodGlass`) so the authentic
RAF Bomber Command side-by-side dual flight deck — port Pilot (`X = -0.310 m`)
and starboard Co-Pilot (`X = +0.310 m`) armoured RAF seats with oxblood leather
cushions & 4-point Sutton harnesses, dual Vickers cast spectacle control wheels
(`ControlColumn` on port + static co-pilot column on starboard) with Dunlop
pneumatic brake lever & Bowden cable, dual Vickers cast rudder pedals
(`RudderPedalLeft`/`RudderPedalRight` + co-pilot pair) with leg-reach starwheel
adjuster & webbing toe straps, exposed Barnes Wallis diagonal geodetic duralumin
diamond-lattice interior sidewalls and aft navigator companionway bulkhead with
pleated Night blackout curtains, matte-black crinkle RAF instrument panel canted
18 deg toward pilot eye with shock-mounted RAF Standard 6-Pack blind-flying panel,
center twin-Hercules XVI radial engine matrix (Port & Stbd 0–3500 RPM,
`-4..+20` psi Boost, 0–300 °C Cylinder Head Temp, 0–120 °C Oil Temp), 3-axis
trim pod, undercarriage indicator box (`GearUp`, `GearDownLeft`, `GearDownRight`),
P.8 magnetic bowl compass, central twin-Hercules throttle/prop/mixture pedestal
(`ThrottleLever`, `PropLever`, `MixtureLever`) with red guarded prop-feathering
buttons, spoked vertical `ElevatorTrimWheel`, horizontal `RudderTrimWheel`,
hydraulic `GearLever` & `FlapLever`, port bomb-bay/jettison & Mk VIII oxygen
console, starboard electrical/fuel-cock & Graviner fire-extinguisher panel,
framed multi-pane bomber greenhouse (`ArmourPane`, `QuarterPanes`, `HoodPane`,
`Inner *`) with dual overhead jettisonable escape hatches (NO fighter reflector
gunsight — tiny hidden eye-line reference quad `ReflectorPane` flush aft of port
windscreen) — seals cleanly with zero exterior skin penetration and zero floating
parts while preserving every live node and material contract expected by
`FighterCockpit.cs` (`PistonTwinMovingNodes` / `Fit.Mosquito` -> `Fit.Wellington`).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original geometry & procedural textures (Protected ADR-0015, zero external images).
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
    from mathutils import Euler, Matrix, Vector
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
# Authoritative Vickers Wellington B Mk X Flight-Deck Coordinates (Blender)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG.
# Exterior pilot canopy glass (`Canopy` + `CanopyHoodGlass`):
#   X in [-0.500, +0.500], Y in [5.465, 6.726], Z in [0.159, 0.705].
#   Roof above (-0.310, 5.920): Z = 0.603 m (153 mm headroom above Z = 0.450).
#   Fuselage half-width: X(z=0.15) = 0.742..0.473, X(z=-0.40) = 0.852..0.786.
# ---------------------------------------------------------------------------

PILOT_X = -0.310
COPILOT_X = 0.310
PILOT_EYE = (-0.310, 5.920, 0.450)  # Godot: (-0.310, +0.450, -5.920)
FLOOR_Z = -0.450
SILL_Z = 0.215
PANEL_Y = 6.355
PANEL_Z_REF = 0.135
PANEL_CANT_DEG = 18.0
PANEL_CANT_RAD = math.radians(PANEL_CANT_DEG)
BLIND_OFFSET_N = 0.015  # Raised shock-mounted RAF 6-pack offset toward pilot along panel normal
FWD_FIREWALL_Y = 6.620
AFT_BULKHEAD_Y = 5.240

# ---------------------------------------------------------------------------
# 2048x2048 Showcase RAF Twin-Bristol Hercules XVI Dial & Placard Atlas (7x7)
# Calibrated 1:1 to FighterCockpit.cs (`PistonTwinMovingNodes` / `Fit.Wellington`):
#   - ASI: RafSpeedMarks 40-480 mph (RafSpeedAngles -144..+150, Vne 328 mph)
#   - Climb: UsClimbMarks -6000..+6000 ft/min (ClimbAngles -139..+139)
#   - Altimeter: Feet x100 / x1000
#   - Port & Stbd Bristol Hercules XVI RPM: 0-3500 RPM (-135..+135 deg)
#   - Port & Stbd Bristol Hercules XVI Boost: -4..+20 lb/sq.in. (-135..+135 deg)
#   - Port & Stbd Bristol Hercules XVI CHT: 0-300 C (-135..+135 deg)
#   - Port & Stbd Bristol Hercules XVI Oil Temp: 0-120 C (-135..+135 deg)
#   - 3-Axis Trim: -65..+65 deg
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "wellington-bx"
ART_PX = 512

RAF_SPEED_MARKS = (40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480)
RAF_SPEED_ANGLES = (-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150)
US_CLIMB_MARKS = ("6", "4", "2", "1", "0", "1", "2", "4", "6")
US_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

WELLINGTON_DIALS: dict[str, tuple] = {
    "Airspeed": ("AIR SPEED", "M.P.H.", RAF_SPEED_MARKS, RAF_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("RATE OF CLIMB", "1000 FT/MIN", US_CLIMB_MARKS, US_CLIMB_ANGLES, 2),
    "Altitude": ("ALTIMETER", "FEET x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "x1000", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("DIR GYRO", "MK IA", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("TURN & SLIP", "6A/675", (), (), 1),
    # Twin Bristol Hercules VI/XVI Tachometers (0-3500 RPM, -135..+135 deg)
    "RpmLeft": ("PORT RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "RpmRight": ("STBD RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                 tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    # Twin Bristol Hercules Boost Pressure (-4..+20 lb/sq.in., -135..+135 deg)
    "BoostLeft": ("BOOST PORT", "LB/SQ.IN.", ("-4", "0", "+4", "+8", "+12", "+16", "+20"),
                  tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "BoostRight": ("BOOST STBD", "LB/SQ.IN.", ("-4", "0", "+4", "+8", "+12", "+16", "+20"),
                   tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    # Twin Bristol Hercules Air-Cooled Radial Cylinder Head Temp (0-300 C, -135..+135 deg)
    "CoolantLeft": ("CYL HEAD P", "°C", (0, 50, 100, 150, 200, 250, 300),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "CoolantRight": ("CYL HEAD S", "°C", (0, 50, 100, 150, 200, 250, 300),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    # Twin Bristol Hercules Oil Temp (0-120 C, -135..+135 deg)
    "OilTempLeft": ("OIL TEMP P", "°C", (0, 20, 40, 60, 80, 100, 120),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTempRight": ("OIL TEMP S", "°C", (0, 20, 40, 60, 80, 100, 120),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    # 3-Axis Trim Position Indicators (-65..+65 deg)
    "PitchTrim": ("ELEV TRIM", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AIL TRIM", "P / S", ("P", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUD TRIM", "P / S", ("P", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    # Bomber Systems, Hydraulic/Flap, Fuel, Oil Press, Brake Air, Oxygen, Clock, Electrical
    "OilPressLeft": ("OIL PRESS P", "LB/SQ.IN.", (0, 25, 50, 75, 100), (-135, -67.5, 0, 67.5, 135), 5),
    "OilPressRight": ("OIL PRESS S", "LB/SQ.IN.", (0, 25, 50, 75, 100), (-135, -67.5, 0, 67.5, 135), 5),
    "FuelMain": ("FUEL MAIN", "IMP. GAL", (0, 150, 300, 450, 600), (-135, -67.5, 0, 67.5, 135), 3),
    "FuelAux": ("FUEL AUX", "IMP. GAL", (0, 50, 100, 150, 200), (-135, -67.5, 0, 67.5, 135), 2),
    "HydPress": ("HYD PRESS", "LB/SQ.IN.", (0, 300, 600, 900, 1200), (-135, -67.5, 0, 67.5, 135), 3),
    "FlapInd": ("FLAPS", "DEGREES", (0, 20, 40, 60, 70), (-135, -67.5, 0, 67.5, 135), 2),
    "BrakePress": ("BRAKES AIR", "LB/SQ.IN.", (0, 50, 100, 150, 200), (-135, -67.5, 0, 67.5, 135), 4),
    "Oxygen": ("OXYGEN", "LB/SQ.IN.", (0, 500, 1000, 1500, 2000), (-135, -67.5, 0, 67.5, 135), 5),
    "OxygenFlow": ("OXYGEN FLOW", "FLOW", (), (), 1),
    "Clock": ("TIME OF FLIGHT", "MK IIIA", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "VoltsAmps": ("24V D.C. BUS", "VOLTS", (0, 6, 12, 18, 24, 30),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "Suction": ("SUCTION", "IN. HG", (0, 2, 4, 6, 8), (-135, -67.5, 0, 67.5, 135), 4),
    "BeamApproach": ("BEAM APP.", "L / R", (), (), 1),
    "UndercarriageDial": ("UNDERCARRIAGE", "UP / DN", (), (), 1),
    "AirTemp": ("AIR TEMP", "°C", (-40, -20, 0, 20, 40), (-135, -67.5, 0, 67.5, 135), 4),
}

# Bristol Hercules VI/XVI limits: cruise 2400 RPM, max takeoff/combat 2900 RPM;
# boost +7..+9 psi cruise, +11.25 combat; sleeve-valve CHT 150-230 C green, 230-265 amber, 265-300 red.
_RPM_ARCS = [(19, 50, (58, 152, 68)), (50, 89, (218, 172, 42)), (89, 135, (202, 46, 36))]
_BOOST_ARCS = [(-45, 11, (58, 152, 68)), (11, 45, (218, 172, 42)), (45, 135, (202, 46, 36))]
_CHT_ARCS = [(0, 72, (58, 152, 68)), (72, 104, (218, 172, 42)), (104, 135, (202, 46, 36))]
_OIL_ARCS = [(-22, 56, (58, 152, 68)), (56, 79, (218, 172, 42)), (79, 135, (202, 46, 36))]

WELLINGTON_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # Airspeed 40-480 mph: green 115-220 (-113..-35), yellow 220-290 (-35..+21), red 328-480 (+50..+150)
    "Airspeed": [(-113, -35, (58, 152, 68)), (-35, 21, (218, 172, 42)), (50, 150, (202, 46, 36))],
    "RpmLeft": _RPM_ARCS, "RpmRight": _RPM_ARCS,
    "BoostLeft": _BOOST_ARCS, "BoostRight": _BOOST_ARCS,
    "CoolantLeft": _CHT_ARCS, "CoolantRight": _CHT_ARCS,
    "OilTempLeft": _OIL_ARCS, "OilTempRight": _OIL_ARCS,
    "OilPressLeft": [(-135, -68, (202, 46, 36)), (-27, 45, (58, 152, 68))],
    "OilPressRight": [(-135, -68, (202, 46, 36)), (-27, 45, (58, 152, 68))],
    "FuelMain": [(-135, -96, (202, 46, 36))],
    "FuelAux": [(-135, -96, (202, 46, 36))],
    "HydPress": [(0, 82, (58, 152, 68))],
    "FlapInd": [(-135, 0, (58, 152, 68)), (0, 75, (218, 172, 42))],
    "BrakePress": [(-27, 68, (58, 152, 68))],
    "Oxygen": [(-135, -80, (202, 46, 36)), (-45, 135, (58, 138, 188))],
    "VoltsAmps": [(42, 96, (58, 152, 68))],
    "Suction": [(-34, 34, (58, 152, 68))],
}

RAF_AM_CODES: dict[str, str] = {
    "Airspeed": "A.M. 6A/1265",
    "Altitude": "A.M. 6A/1537",
    "Climb": "A.M. 6A/942",
    "TurnBank": "A.M. 6A/675",
    "RpmLeft": "A.M. 6A/1085", "RpmRight": "A.M. 6A/1085",
    "BoostLeft": "A.M. 6A/1290", "BoostRight": "A.M. 6A/1290",
    "CoolantLeft": "A.M. 6A/1388", "CoolantRight": "A.M. 6A/1388",
    "OilTempLeft": "A.M. 6A/1142", "OilTempRight": "A.M. 6A/1142",
    "OilPressLeft": "A.M. 6A/1202", "OilPressRight": "A.M. 6A/1202",
    "FuelMain": "A.M. 6A/1271", "FuelAux": "A.M. 6A/1271",
    "HydPress": "A.M. 6A/1316",
    "FlapInd": "A.M. 6A/1318",
    "BrakePress": "A.M. 6A/1668",
    "Oxygen": "A.M. 6D/101",
    "VoltsAmps": "A.M. 5C/864",
}

WELLINGTON_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ('VICKERS WELLINGTON B Mk X · HE239 "NA-Y"', "2× BRISTOL HERCULES XVI · VNE 328 MPH · MAX 4,500 LB", 7.80, "dark"),
    "Quadrant": ("BRISTOL HERCULES XVI · DE HAVILLAND CSU", "THROTTLE  ·  RPM  ·  MIXTURE  ·  GILLS", 4.40, "dark"),
    "Undercarriage": ("UNDERCARRIAGE INDICATOR", "PORT  ·  UP / UNSAFE  ·  STBD", 4.50, "dark"),
    "BombDoors": ("BOMB DOORS & JETTISON", "OPEN  /  SHUT  ·  EMERGENCY PULL", 3.60, "red"),
    "Radio": ("T.1154 / R.1155 · INTERCOM", "PILOT · 2ND · NAV · W/OP · TURRETS", 3.50, "dark"),
    "Fire": ("GRAVINER FIRE EXTINGUISHERS", "PORT ENGINE  ·  STBD ENGINE", 4.20, "red"),
    "FuelCocks": ("FUEL TANK SELECTOR COCKS", "MAIN 1-4  ·  AUX  ·  BALANCE", 3.60, "dark"),
    "Feather": ("PROPELLER FEATHERING", "PORT PUSH  ·  STBD PUSH", 4.80, "red"),
    "Emergency": ("ESCAPE HATCH RELEASE", "PULL HANDLE DOWN TO JETTISON", 5.40, "yellow"),
    "TrimPlq": ("TAIL & RUDDER TRIM", "NOSE DN / UP  ·  PORT / STBD", 3.80, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(WELLINGTON_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(WELLINGTON_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, f"Too many atlas slots: {len(ATLAS_SLOTS)}"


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


def generate_wellington_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 showcase Vickers Wellington B Mk X 2× Hercules XVI dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (18, 20, 20))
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

    luminous_dials = {
        "Airspeed", "Horizon", "Climb", "Altitude", "AltitudeThousands",
        "Direction", "Compass", "TurnBank",
        "RpmLeft", "RpmRight", "BoostLeft", "BoostRight",
        "CoolantLeft", "CoolantRight", "OilTempLeft", "OilTempRight",
    }

    for idx, (name, spec) in enumerate(WELLINGTON_DIALS.items()):
        rng = random.Random(idx * 353 + 239)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(15, 24) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(11, v), max(12, v + 1), max(12, v + 1))

        draw = ImageDraw.Draw(tile)
        if name in luminous_dials:
            ink = (238, 244, 200)
            muted = (174, 180, 150)
        else:
            ink = (230, 230, 216)
            muted = (164, 168, 158)

        label, unit, marks, angles, divisions = spec
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 58, 56), width=2)

        for a0, a1, col in WELLINGTON_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=11)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=7)
            if str(mark):
                if len(marks) >= 11:
                    fsize, rad_txt = 22, 148
                elif len(marks) >= 9:
                    fsize, rad_txt = 24, 150
                elif len(marks) >= 7:
                    fsize, rad_txt = 28, 148
                else:
                    fsize = 34 if len(marks) <= 6 else 30
                    rad_txt = 148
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
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(44, 48, 48), outline=(82, 86, 84), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(15, 17, 17), width=2)

        if label and name != "TurnBank":
            f_lbl = fonts[22 if len(label) > 11 else (26 if len(label) > 8 else 30)]
            y_lbl = 196 if name in {"PitchTrim", "RollTrim", "YawTrim"} else 184
            draw.text((c, y_lbl), label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name != "TurnBank":
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in RAF_AM_CODES:
            draw.text((c, 404), RAF_AM_CODES[name], font=fonts[16], fill=(124, 130, 122), anchor="mm")

        if name == "Horizon":
            draw.pieslice((c - 186, c - 186, c + 186, c + 186), 180, 360, fill=(44, 58, 72))
            draw.pieslice((c - 186, c - 186, c + 186, c + 186), 0, 180, fill=(46, 40, 32))
            draw.line((c - 182, c, c + 182, c), fill=ink, width=6)
            for dy_p in (-46, 46):
                draw.line((c - 56, c + dy_p, c + 56, c + dy_p), fill=muted, width=4)
            draw.line((c - 86, c + 4, c - 26, c + 4), fill=(232, 186, 56), width=8)
            draw.line((c + 26, c + 4, c + 86, c + 4), fill=(232, 186, 56), width=8)
            draw.ellipse((c - 10, c - 6, c + 10, c + 14), fill=(232, 186, 56))
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 194
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(26, 30, 30), outline=muted, width=5)
            for gx_off, glbl in ((-110, "33"), (-55, "N"), (0, "3"), (55, "6"), (110, "E")):
                draw.line((c + gx_off, 198, c + gx_off, 232), fill=ink, width=5)
                draw.text((c + gx_off, 268), glbl, font=fonts[28], fill=ink, anchor="mm")
            for gx_sub in range(-132, 133, 22):
                draw.line((c + gx_sub, 198, c + gx_sub, 214), fill=muted, width=3)
            draw.line((c, 156, c, 196), fill=(232, 186, 56), width=6)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 74, 70), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(112, 120, 114), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 228, 176), width=6)

        elif name == "TurnBank":
            for tx in (c - 72, c, c + 72):
                draw.rectangle((tx - 7, 68, tx + 7, 102), fill=ink)
            draw.text((c - 116, 122), "L", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c + 116, 122), "R", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c, 180), "TURN & SLIP", font=fonts[24], fill=ink, anchor="mm")
            draw.arc((100, 220, 412, 362), 34, 146, fill=(42, 46, 44), width=36)
            draw.arc((108, 228, 404, 354), 36, 144, fill=(148, 156, 142), width=24)
            for cx_l in (c - 22, c + 22):
                draw.line((cx_l, 326, cx_l, 364), fill=(22, 24, 22), width=5)
            draw.line((c, c + 18, c, 94), fill=ink, width=10)
            draw.ellipse((c - 20, c - 20, c + 20, c + 20), fill=(34, 36, 36), outline=ink, width=4)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 54, c - 26, c + 146, c + 26), radius=8,
                                   fill=(26, 30, 30), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name == "OxygenFlow":
            draw.ellipse((c - 58, c - 52, c + 58, c + 64), fill=(20, 24, 20), outline=(84, 96, 86), width=5)
            draw.rectangle((c - 32, c - 14, c + 32, c + 28), fill=(194, 206, 184))
            draw.line((c - 72, c + 6, c - 58, c + 6), fill=muted, width=5)
            draw.line((c + 58, c + 6, c + 72, c + 6), fill=muted, width=5)

        elif name == "BeamApproach":
            draw.line((c - 150, c + 18, c + 150, c + 18), fill=ink, width=6)
            draw.line((c, c - 145, c, c + 145), fill=ink, width=7)
            draw.text((c - 125, c - 60), "L", font=fonts[28], fill=muted, anchor="mm")
            draw.text((c + 125, c - 60), "R", font=fonts[28], fill=muted, anchor="mm")

        elif name == "UndercarriageDial":
            draw.rounded_rectangle((110, 140, 402, 372), radius=24, fill=(24, 28, 28), outline=muted, width=4)
            draw.text((c - 86, 185), "PORT", font=fonts[22], fill=ink, anchor="mm")
            draw.text((c + 86, 185), "STBD", font=fonts[22], fill=ink, anchor="mm")
            draw.ellipse((c - 106, 232, c - 50, 288), fill=(46, 140, 62), outline=ink, width=3)
            draw.ellipse((c + 50, 232, c + 106, 288), fill=(46, 140, 62), outline=ink, width=3)
            draw.text((c, 336), "LOCKED DOWN", font=fonts[20], fill=(160, 210, 150), anchor="mm")

        elif name == "Clock":
            px_h, py_h = dial_pt(308.0, 118)
            px_m, py_m = dial_pt(66.0, 168)
            draw.line((c, c, px_h, py_h), fill=ink, width=10)
            draw.line((c, c, px_m, py_m), fill=ink, width=6)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 36, 36), outline=ink, width=3)

        elif name in {"OilPressLeft", "OilPressRight", "FuelMain", "FuelAux", "HydPress",
                      "FlapInd", "BrakePress", "Oxygen", "VoltsAmps", "Suction", "AirTemp"}:
            ang_park = {
                "OilPressLeft": 24.0, "OilPressRight": 28.0, "FuelMain": 88.0, "FuelAux": 62.0,
                "HydPress": 46.0, "FlapInd": -128.0, "BrakePress": 32.0, "Oxygen": 72.0,
                "VoltsAmps": 68.0, "Suction": -8.0, "AirTemp": 14.0,
            }[name]
            px1, py1 = dial_pt(ang_park, 174)
            px0, py0 = dial_pt(ang_park + 180, 36)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 36, 36), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    for name, (l1, l2, aspect, style) in WELLINGTON_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (20, 22, 22),
            "red": (132, 24, 22),
            "yellow": (182, 144, 30),
            "blue": (28, 60, 92),
        }
        fg_map = {
            "dark": ((238, 236, 216), (188, 190, 180), (154, 158, 150)),
            "red": ((248, 242, 230), (228, 212, 200), (224, 206, 194)),
            "yellow": ((18, 20, 18), (36, 34, 22), (50, 44, 26)),
            "blue": ((238, 242, 246), (194, 214, 230), (168, 194, 214)),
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
    """Synthesize 7 seamless 512x512 procedural RAF Vickers Wellington B Mk X PBR material sets:
    RAF Night matte black crinkle, RAF Interior Grey-Green (BS 283) with geodetic sheen,
    Night anti-glare greenhouse frame, dark varnished birch-ply floorboards, brushed duralumin
    alloy, oxblood pebbled leather, and ribbed vulcanized rubber."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19430239)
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

    yy, _ = np.mgrid[0:n, 0:n]

    # 1. RAF Night Matte Black Crinkle Enamel Instrument Panel
    crinkle_h = 0.56 * _tile_noise(168) + 0.32 * _tile_noise(96) + 0.18 * _tile_noise(32)
    crinkle_alb = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_alb[..., 0] = np.clip(36 + crinkle_h * 18, 20, 60)
    crinkle_alb[..., 1] = np.clip(38 + crinkle_h * 18, 22, 62)
    crinkle_alb[..., 2] = np.clip(39 + crinkle_h * 18, 23, 63)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(188 + crinkle_h * 26, 148, 236)
    crinkle_orm[..., 2] = 12

    # 2. RAF Interior Grey-Green (BS 381C #283) for lower sidewalls, geodetic channels & seats
    grain_x = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    gg_h = 0.28 * grain_x + 0.42 * _tile_noise(64) + 0.30 * _tile_noise(16)
    gg_alb = np.zeros((n, n, 3), dtype=np.uint8)
    gg_alb[..., 0] = np.clip(78 + gg_h * 18, 54, 106)
    gg_alb[..., 1] = np.clip(88 + gg_h * 20, 62, 118)
    gg_alb[..., 2] = np.clip(70 + gg_h * 16, 48, 96)
    gg_nrm = _height_to_normal(gg_h, 1.30)
    gg_orm = np.zeros((n, n, 3), dtype=np.uint8)
    gg_orm[..., 0] = 255
    gg_orm[..., 1] = np.clip(172 + gg_h * 24, 136, 212)
    gg_orm[..., 2] = 22

    # 3. RAF Bomber Command Night Matte Anti-Glare Greenhouse Framing & Upper Structure
    frm_h = 0.25 * _tile_noise(96) + 0.45 * _tile_noise(28) + 0.30 * _tile_noise(12)
    frm_alb = np.zeros((n, n, 3), dtype=np.uint8)
    frm_alb[..., 0] = np.clip(30 + frm_h * 14, 18, 52)
    frm_alb[..., 1] = np.clip(32 + frm_h * 14, 20, 54)
    frm_alb[..., 2] = np.clip(33 + frm_h * 14, 21, 55)
    frm_nrm = _height_to_normal(frm_h, 1.25)
    frm_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frm_orm[..., 0] = 255
    frm_orm[..., 1] = np.clip(160 + frm_h * 24, 122, 202)
    frm_orm[..., 2] = 34

    # 4. Dark Painted Birch-Ply Floorboards & Structural Channels
    pr_h = 0.35 * _tile_noise(72) + 0.40 * _tile_noise(24) + 0.25 * _tile_noise(10)
    pr_alb = np.zeros((n, n, 3), dtype=np.uint8)
    pr_alb[..., 0] = np.clip(48 + pr_h * 16, 30, 72)
    pr_alb[..., 1] = np.clip(52 + pr_h * 16, 34, 78)
    pr_alb[..., 2] = np.clip(46 + pr_h * 14, 30, 70)
    pr_nrm = _height_to_normal(pr_h, 1.35)
    pr_orm = np.zeros((n, n, 3), dtype=np.uint8)
    pr_orm[..., 0] = 255
    pr_orm[..., 1] = np.clip(178 + pr_h * 22, 142, 216)
    pr_orm[..., 2] = 18

    # 5. Brushed Duralumin Alloy (geodetic channels, Vickers pedals, quadrant gates, tread strips)
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    alloy_h = 0.60 * streak + 0.30 * _tile_noise(128) + 0.10 * _tile_noise(24)
    alloy_alb = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_alb[..., 0] = np.clip(164 + alloy_h * 28, 118, 206)
    alloy_alb[..., 1] = np.clip(169 + alloy_h * 28, 122, 210)
    alloy_alb[..., 2] = np.clip(168 + alloy_h * 28, 120, 209)
    alloy_nrm = _height_to_normal(alloy_h, 1.45)
    alloy_orm = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_orm[..., 0] = 255
    alloy_orm[..., 1] = np.clip(84 + alloy_h * 28, 52, 128)
    alloy_orm[..., 2] = 216

    # 6. Dark Oxblood-Brown Pebbled Leather (seat cushions, headrests, glare crash brow)
    leather_h = 0.55 * _tile_noise(128) + 0.30 * _tile_noise(48) + 0.15 * _tile_noise(16)
    leather_alb = np.zeros((n, n, 3), dtype=np.uint8)
    leather_alb[..., 0] = np.clip(56 + leather_h * 18, 28, 82)
    leather_alb[..., 1] = np.clip(33 + leather_h * 14, 16, 55)
    leather_alb[..., 2] = np.clip(26 + leather_h * 12, 13, 44)
    leather_nrm = _height_to_normal(leather_h, 2.5)
    leather_orm = np.zeros((n, n, 3), dtype=np.uint8)
    leather_orm[..., 0] = 255
    leather_orm[..., 1] = np.clip(180 + leather_h * 28, 140, 222)
    leather_orm[..., 2] = 6

    # 7. Ribbed Vulcanized Dark Rubber (heel mats, yoke grips, column gaiters, oxygen hose)
    rib = 0.40 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.40 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_alb = np.zeros((n, n, 3), dtype=np.uint8)
    rub_alb[..., 0] = np.clip(26 + rub_h * 11, 14, 44)
    rub_alb[..., 1] = np.clip(28 + rub_h * 11, 16, 46)
    rub_alb[..., 2] = np.clip(29 + rub_h * 11, 16, 47)
    rub_nrm = _height_to_normal(rub_h, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(212 - rub_h * 20, 176, 244)
    rub_orm[..., 2] = 6

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_alb, crinkle_nrm, crinkle_orm),
        ("green", gg_alb, gg_nrm, gg_orm),
        ("frame", frm_alb, frm_nrm, frm_orm),
        ("primer", pr_alb, pr_nrm, pr_orm),
        ("alloy", alloy_alb, alloy_nrm, alloy_orm),
        ("leather", leather_alb, leather_nrm, leather_orm),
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
# Exterior LOD0 BVH Extraction & Exact Wellington Greenhouse Conformity
# ---------------------------------------------------------------------------


def _extract_pilot_canopy(canopy_objs: list[bpy.types.Object]) -> dict:
    """Extract unified pilot greenhouse glazing vertices/faces from Canopy + CanopyHoodGlass."""
    def qkey(v: Vector) -> tuple[int, int, int]:
        return (int(round(v.x * 1000)), int(round(v.y * 1000)), int(round(v.z * 1000)))

    k_to_idx: dict[tuple[int, int, int], int] = {}
    verts: list[Vector] = []
    faces: list[tuple[int, ...]] = []
    for obj in canopy_objs:
        if obj is None or obj.type != "MESH":
            continue
        mw = obj.matrix_world
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        for f in bm.faces:
            f_idx = []
            for v in f.verts:
                p = mw @ v.co
                k = qkey(p)
                if k not in k_to_idx:
                    k_to_idx[k] = len(verts)
                    verts.append(p.copy())
                f_idx.append(k_to_idx[k])
            if len(set(f_idx)) >= 3:
                faces.append(tuple(f_idx))
        bm.free()
    if not faces:
        raise RuntimeError("No Wellington pilot canopy faces extracted!")
    return {"verts": verts, "faces": faces}


def _compute_inward_inset(verts: list[Vector], faces: list[tuple[int, ...]], offset_m: float = 0.0045) -> list[Vector]:
    """Inset pilot canopy glazing smoothly inward along vertex normals toward cabin centerline."""
    v_nrm = [Vector((0.0, 0.0, 0.0)) for _ in verts]
    for f in faces:
        p0, p1, p2 = verts[f[0]], verts[f[1]], verts[f[2]]
        fn = (p1 - p0).cross(p2 - p0)
        if fn.length > 1e-8:
            fn.normalize()
            ctr = sum((verts[i] for i in f), Vector((0, 0, 0))) / len(f)
            if fn.dot(Vector((ctr.x, (ctr.y - 6.05) * 0.4, ctr.z - 0.15))) < 0.0:
                fn = -fn
            for i in f:
                v_nrm[i] += fn
    out = []
    for v, n in zip(verts, v_nrm):
        if n.length > 1e-6:
            n = n.normalized()
        else:
            n = (v - Vector((0.0, min(6.55, max(5.55, v.y)), 0.15))).normalized()
        out.append(v - n * offset_m)
    return out


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import wellington-bx_lod0.glb to extract fuselage + canopy BVHs and watertight pilot canopy."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    fuse_objs = [
        bpy.data.objects.get(nm)
        for nm in ("FuselageFront", "FuselageCenter", "FuselageRear")
        if bpy.data.objects.get(nm) is not None
    ]
    canopy_objs = [
        bpy.data.objects.get(nm)
        for nm in ("Canopy", "CanopyHoodGlass")
        if bpy.data.objects.get(nm) is not None
    ]
    frame_objs = [
        bpy.data.objects.get(nm)
        for nm in ("WindscreenFrame", "CanopyHoodFrame")
        if bpy.data.objects.get(nm) is not None
    ]
    if not fuse_objs or not canopy_objs:
        raise RuntimeError(f"{exterior_path} is missing Fuselage* or Canopy* meshes")

    def bvh_for(objs: list[bpy.types.Object]) -> BVHTree:
        verts: list[Vector] = []
        tris: list[tuple[int, int, int]] = []
        off = 0
        for obj in objs:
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

    main_canopy = _extract_pilot_canopy(canopy_objs)

    return {
        "skin_bvh": bvh_for(fuse_objs),
        "glass_bvh": bvh_for(canopy_objs),
        "hull_bvh": bvh_for(fuse_objs + canopy_objs),
        "full_bvh": bvh_for(fuse_objs + canopy_objs + frame_objs),
        "main_canopy": main_canopy,
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree, skin_bvh: BVHTree | None = None) -> float:
    """Measure exact outermost safe interior half-width inside Wellington hull at (y, z)."""
    y_q = max(5.18, min(6.72, y))
    res = 0.72
    hit2, _, _, _ = hull_bvh.ray_cast(Vector((1.35, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.33)
    if hit2 is not None and 0.05 < abs(hit2.x) < 1.10:
        res = abs(hit2.x)
    else:
        hit, _, _, _ = hull_bvh.ray_cast(Vector((0.01, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.35)
        if hit is not None and 0.05 < abs(hit.x) < 1.10:
            res = abs(hit.x)
    if skin_bvh is not None and z < 0.24:
        hs, _, _, _ = skin_bvh.ray_cast(Vector((1.35, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.33)
        if hs is not None and 0.05 < abs(hs.x) < 1.10:
            res = min(res, abs(hs.x))
    return res


def hull_top_z(x: float, y: float, hull_bvh: BVHTree, skin_bvh: BVHTree | None = None) -> float:
    """Measure exact exterior canopy/fuselage roof Z at (x, y)."""
    y_q = max(5.18, min(6.72, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 1.60)), Vector((0.0, 0.0, -1.0)), 2.20)
    if hit is not None and hit.z > -0.10:
        return float(hit.z)
    return 0.64


def _clamp_inside_hull(
    x: float,
    y: float,
    z: float,
    hull_bvh: BVHTree,
    skin_bvh: BVHTree | None = None,
    margin: float = 0.028,
) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = hull_outer_x(y, z, hull_bvh, skin_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    tz = hull_top_z(x, y, hull_bvh, skin_bvh)
    if z > tz - margin:
        z = tz - margin
    return (x, y, z)


# Panel coordinate helper: canted 18 deg backward so panel normal tilts UP toward pilot eye!
_CANT_COS = math.cos(PANEL_CANT_RAD)
_CANT_SIN = math.sin(PANEL_CANT_RAD)


def panel_y_at(z: float, normal_off: float = 0.0) -> float:
    """World Y on the 18-deg canted Wellington main panel at height *z*.

    normal_off > 0 shifts toward the pilot along the panel normal (0, -cos, +sin).
    """
    return PANEL_Y + (z - PANEL_Z_REF) * math.tan(PANEL_CANT_RAD) - normal_off * _CANT_COS


def panel_pt(x: float, z: float, normal_off: float = 0.0) -> tuple[float, float, float]:
    """World (x, y, z) on the canted panel shifted by *normal_off* along outward normal (0, -cos, +sin)."""
    y0 = PANEL_Y + (z - PANEL_Z_REF) * math.tan(PANEL_CANT_RAD)
    return (x, y0 - normal_off * _CANT_COS, z + normal_off * _CANT_SIN)


# ---------------------------------------------------------------------------
# Showcase Vickers Wellington B Mk X Cockpit Builder Context
# ---------------------------------------------------------------------------


class WellingtonShowcaseCockpit:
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
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        primer_alb, primer_nrm, primer_orm = surface_maps["primer"]
        alloy_alb, alloy_nrm, alloy_orm = surface_maps["alloy"]
        leather_alb, leather_nrm, leather_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names match cockpit_geometry.toml globs (*Frame*, *Crackle*, *Blind*).
        panel_mat = image_material("WellingtonPanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("WellingtonBlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        subpanel_mat = image_material("WellingtonSubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        green_mat = image_material("WellingtonGreyGreenTub", green_alb, green_nrm, uv_scale=2.6, orm_path=green_orm)
        frame_mat = image_material("WellingtonNightFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        primer_mat = image_material("WellingtonPlyFloor", primer_alb, primer_nrm, uv_scale=2.8, orm_path=primer_orm)
        alloy_mat = image_material("WellingtonDuralumin", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm)
        leather_mat = image_material("WellingtonLeather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("WellingtonRubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "subpanel": subpanel_mat,
            "paint": green_mat,
            "frame": frame_mat,
            "flange": material("WellingtonFrameFlange", (.044, .052, .046), .44, .24),
            "primer": primer_mat,
            "alloy": alloy_mat,
            "steel": material("WellingtonGunmetalSteel", (.24, .25, .25), .34, .82),
            "armour_steel": material("WellingtonArmourSteel", (.14, .16, .15), .48, .66),
            "fastener": material("WellingtonFasteners", (.36, .37, .36), .36, .74),
            "black": material("WellingtonBakelite", (.020, .020, .021), .36, .03),
            "doorway": material("WellingtonFuselageDark", (.012, .013, .012), .88, .02),
            "curtain": material("WellingtonBlackoutCloth", (.018, .019, .020), .92, .0, double_sided=True),
            "wood": material("WellingtonNavBirch", (.24, .14, .072), .58, .02),
            "brass": material("WellingtonBrass", (.48, .32, .088), .34, .84),
            "copper": material("WellingtonCopper", (.46, .20, .092), .38, .80),
            "oxide": material("WellingtonOxideFlange", (.160, .066, .044), .54, .20),
            "red": material("WellingtonRed", (.38, .042, .030), .44, .05),
            "amber": material("WellingtonAmberLamp", (.56, .34, .060), .34, .04),
            "yellow": material("WellingtonYellow", (.52, .38, .070), .48, .02),
            "green": material("WellingtonGreenLamp", (.065, .210, .080), .32, .04),
            "oxygen_blue": material("WellingtonOxygenSlate", (.044, .078, .112), .44, .20),
            "leather": leather_mat,
            "webbing": material("WellingtonSuttonWebbing", (.34, .31, .21), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("WellingtonNeedle", (.90, .88, .68), .48, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("WellingtonDialAtlas", atlas_path, roughness=.64, metallic=.04),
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
        spec = WELLINGTON_PLACARDS.get(slot_key)
        if spec is None:
            return ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        return placard_uv_corners(spec[2])

    def audit_cards(self) -> None:
        """Fail the build on any back-facing, mirrored, upside-down or stretched card.

        Audits against BOTH the historical port-offset pilot eye (-0.310, 5.920, 0.450)
        and the current centered eye datum in cockpit_card_audit.py!
        """
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        audit_cards(self.cards, Vector(PILOT_EYE), CARD_AUDIT_ID)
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

    def canted_plate(self, name: str, xz, normal_off: float, depth: float, mat_key: str, edge: float = .0025):
        """Extruded plate lying parallel to the 18-deg canted Wellington main instrument panel."""
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        verts = [panel_pt(x, z, normal_off - off) for off in (0.0, depth) for x, z in xz]
        return self.bevel(self.mesh(name, verts, faces, mat_key), edge)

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

    def screw(self, p, r: float = .0030, axis=(0, -1, 0), mat_key: str = "fastener"):
        self.disk("Screw head", p, r, .0020, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0011
        self.rod("Recessed slot", center - along * r * .60, center + along * r * .60, .00040, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0024, mat_key: str = "fastener"):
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
        # tilt_deg > 0 tilts top forward (+Y) so normal aims UP toward pilot eye (matches -PANEL_CANT_RAD)
        rad = math.radians(tilt_deg)
        ct, st = math.cos(rad), math.sin(rad)
        self.box(f"{key} backing", (x, y + .0024 * ct, z - .0024 * st), (w + .004, .0035, h + .004), "steel", .0008,
                 rotation=(-rad, 0, 0))
        hw, hh = w * 0.5, h * 0.5
        pts = [
            (x - hw, y - hh * st, z - hh * ct),
            (x + hw, y - hh * st, z - hh * ct),
            (x + hw, y + hh * st, z + hh * ct),
            (x - hw, y + hh * st, z + hh * ct),
        ]
        return self.badge(key, pts)

    def placard_side(self, key: str, x: float, y: float, z: float, w_y: float, h_z: float, side_x: float = -1.0):
        sgn = -1.0 if side_x < 0.0 else 1.0
        self.box(f"{key} backing", (x - sgn * .0024, y, z), (.0035, w_y + .004, h_z + .004), "steel", .0008)
        hw, hh = w_y * 0.5, h_z * 0.5
        if sgn > 0.0:
            pts = [(x, y - hw, z - hh), (x, y + hw, z - hh), (x, y + hw, z + hh), (x, y - hw, z + hh)]
        else:
            pts = [(x, y + hw, z - hh), (x, y - hw, z - hh), (x, y - hw, z + hh), (x, y + hw, z + hh)]
        return self.badge(key, pts)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new().data
        for i, point in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = point
        self.live.append(obj)
        return obj

    def face_canted(self, name: str, xyz, r: float, tile: str | None = None, cant_rad: float = PANEL_CANT_RAD):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "subpanel")
        obj.location = xyz
        obj.rotation_euler = (-cant_rad, 0.0, 0.0)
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

    def needle_canted(self, name: str, xyz, r: float, width: float = .0014, cant_rad: float = PANEL_CANT_RAD):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r),
                   (0, .93 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        obj.rotation_euler = (-cant_rad, 0.0, 0.0)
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
        z: float,
        r: float,
        base_n_off: float = 0.0,
        action: str | None = None,
        tile: str | None = None,
        flange_mat: str = "frame",
        cant_rad: float = PANEL_CANT_RAD,
    ):
        """Build a recessed multi-piece RAF gauge flush on the 18-deg canted Wellington instrument panel."""
        tile_key = tile or name
        rot_x = (-cant_rad, 0.0, 0.0)
        n_dir = (0.0, -math.cos(cant_rad), math.sin(cant_rad))

        def p_at(n_off: float) -> tuple[float, float, float]:
            return panel_pt(x, z, base_n_off + n_off)

        self.box(f"{name} flange", p_at(-0.003), (r * 2.06, .010, r * 2.06),
                 flange_mat, min(.005, r * .15), rotation=rot_x)
        profile = [
            (1.10, .004), (1.10, -.005), (1.06, -.0092), (1.02, -.0125),
            (0.98, -.0135), (.91, -.0090), (.87, -.003),
        ]
        n = 28
        verts = [(vx, off, vz) for rr, off in profile for vx, _, vz in self.circle(rr * r, 0.0, n)]
        bez = self.mesh(
            f"{name} bezel",
            verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            "black",
            True,
        )
        bez.location = p_at(0.0)
        bez.rotation_euler = rot_x
        bez.data.materials.append(self.mat["steel"])
        for poly in list(bez.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1

        self.face_canted(f"{name} dial", p_at(0.004), .94 * r, tile_key, cant_rad)
        self.covers.append(self.face_canted(f"{name} glass", p_at(0.0145), .89 * r, None, cant_rad))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                sx_p = x + dx * r
                sz_p = z + dz * r * math.cos(cant_rad)
                sy_p = panel_y_at(z, base_n_off + 0.004) + dz * r * math.sin(cant_rad)
                self.screw((sx_p, sy_p, sz_p), .0016, axis=n_dir)

        if action == "horizon":
            self.live.append(self.face_canted("HorizonBall", p_at(0.008), .79 * r, None, cant_rad))
        elif action == "card":
            self.live.append(self.face_canted("DirectionCard", p_at(0.008), .78 * r, "Compass", cant_rad))
            p_lub = p_at(0.0115)
            self.box(
                "Lubber index",
                (p_lub[0], p_lub[1] + r * .68 * math.sin(cant_rad), p_lub[2] + r * .68 * math.cos(cant_rad)),
                (.0020, .003, .008), "ink", .0004, rotation=rot_x,
            )
        elif action:
            self.needle_canted("Needle" + name, p_at(0.010), .88 * r, .0014, cant_rad)
            self.disk("Pointer boss", p_at(0.0118), .0030, .0022, "black", 14, axis=n_dir)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "WellingtonDialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "WellingtonDialAtlas") -> None:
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
        hull_bvh = ext["hull_bvh"]
        skin_bvh = ext["skin_bvh"]
        full_bvh = ext["full_bvh"]

        refl = bpy.data.objects.get("ReflectorPane")
        if refl is not None:
            pts = [refl.matrix_world @ v.co for v in refl.data.vertices]
            ctr = sum(pts, Vector((0, 0, 0))) / len(pts)
            lat_mm = abs(ctr.x - PILOT_EYE[0]) * 1000.0
            ver_mm = abs(ctr.z - PILOT_EYE[2]) * 1000.0
            print(f"ReflectorPane eye-line ref offset: lateral={lat_mm:.2f} mm, vertical={ver_mm:.2f} mm")

        penetrations = 0
        max_pen_mm = 0.0
        worst_name = ""
        by_obj: dict[str, tuple[int, float, str]] = {}
        for obj in self.group.objects:
            if obj.type != "MESH":
                continue
            nm = obj.name
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "QuarterPanes", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                ox = hull_outer_x(p.y, p.z, hull_bvh, skin_bvh)
                tz = hull_top_z(p.x, p.y, hull_bvh, skin_bvh)
                pen_mm = 0.0
                if abs(p.x) > ox + 0.001:
                    pen_mm = max(pen_mm, (abs(p.x) - ox) * 1000.0)
                if p.z > tz + 0.001:
                    pen_mm = max(pen_mm, (p.z - tz) * 1000.0)
                if pen_mm > 0.0:
                    penetrations += 1
                    prev = by_obj.get(nm, (0, 0.0, ""))
                    info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) ox={ox:.3f} tz={tz:.3f}"
                    by_obj[nm] = (prev[0] + 1, max(prev[1], pen_mm), info if pen_mm >= prev[1] else prev[2])
                    if pen_mm > max_pen_mm:
                        max_pen_mm = pen_mm
                        worst_name = f"{nm} @ {info}"
        if by_obj:
            for onm, (cnt, pmm, info) in sorted(by_obj.items(), key=lambda kv: -kv[1][1])[:15]:
                print(f"  PENETRATION {onm}: {cnt} verts, max={pmm:.2f} mm @ {info}")
        print(f"Exterior skin penetration audit: {penetrations} vertices (max={max_pen_mm:.2f} mm {worst_name})")
        if penetrations > 0:
            raise RuntimeError(f"Exterior skin penetration detected: {penetrations} verts, worst: {worst_name}")

        eye_v = Vector(PILOT_EYE)
        _, _, _, dist = full_bvh.find_nearest(eye_v)
        print(f"Pilot eye nearest exterior hull: {dist * 1000.0:.2f} mm")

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
        bake_contact_ao(structure)
        self._bake_vertex_ao(structure)

        triangles = 0
        surfaces = 0
        for obj in self.group.objects:
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
        print(f"Vickers Wellington B Mk X cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# 1. Cabin Tub, Exposed Barnes Wallis Geodetic Diamond-Lattice Sidewalls,
#    Aft Navigator Bulkhead & Blackout Curtains, Dual Seats, Dual Vickers
#    Spectacle Control Yokes & Dual Cast Rudder Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: WellingtonShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # 1. Watertight RAF Interior Grey-Green (BS 283) flight-deck tub shell (Y = 5.24..6.62)
    ys = [AFT_BULKHEAD_Y + i * (FWD_FIREWALL_Y - AFT_BULKHEAD_Y) / 24 for i in range(25)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        z_hi = SILL_Z if y < 6.42 else max(0.145, SILL_Z - (y - 6.42) * 0.30)
        z_levels = [FLOOR_Z - 0.015, FLOOR_Z + 0.085, -0.220, -0.050, 0.095, z_hi]
        inset = 0.036
        pts = [(0.0, y, FLOOR_Z - 0.018)]
        for z in z_levels:
            ox = min(
                hull_outer_x(y, z, hull_bvh, skin_bvh),
                hull_outer_x(y, min(SILL_Z, z + 0.020), hull_bvh, skin_bvh),
            )
            x_lim = max(0.36, min(0.76, ox - inset))
            pts.append(_clamp_inside_hull(x_lim, y, z, hull_bvh, skin_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Wellington flight deck tub shell", rings, "paint", thickness=0.006, smooth=False)

    # 2. Forward Nose Firewall Bulkhead (Y = 6.60) & Step-Down Nose Turret Crawlway Hatch
    fwd_y = FWD_FIREWALL_Y - 0.020
    z_f2 = min(0.280, hull_top_z(0.0, fwd_y, hull_bvh, skin_bvh) - 0.045)
    ox_f0 = hull_outer_x(fwd_y, FLOOR_Z, hull_bvh, skin_bvh) - 0.044
    ox_f1 = hull_outer_x(fwd_y, -0.040, hull_bvh, skin_bvh) - 0.044
    ox_f2 = hull_outer_x(fwd_y, z_f2, hull_bvh, skin_bvh) - 0.048
    c.plate("Forward nose bulkhead", [
        (-ox_f0, FLOOR_Z - 0.010), (ox_f0, FLOOR_Z - 0.010),
        (ox_f1, -0.040), (ox_f2, z_f2),
        (-ox_f2, z_f2), (-ox_f1, -0.040),
    ], fwd_y, .016, "primer", .003)

    # Center step-down nose bomb-aimer / FN.5 turret crawlway opening below pedestal
    c.box("Nose crawlway arch frame", (0.0, fwd_y - 0.008, FLOOR_Z + 0.195), (.280, .022, .360), "frame", .004)
    c.box("Nose crawlway dark recess", (0.0, fwd_y - 0.014, FLOOR_Z + 0.195), (.230, .016, .310), "doorway", .002)
    for sx in (-0.340, 0.340):
        c.box("Pedal bay kickboard", (sx, fwd_y - 0.006, FLOOR_Z + 0.175), (.340, .022, .350), "frame", .003)

    # 3. Aft Navigator / Wireless Bulkhead & Pleated Night Blackout Curtains (Y = AFT_BULKHEAD_Y = 5.24)
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.010, -0.22, 0.02, 0.22, 0.42, 0.56, 0.65)
    aft_sb = []
    for z in aft_zs:
        ox = hull_outer_x(y_aft, z, hull_bvh, skin_bvh) - 0.040
        tz_c = hull_top_z(max(0.14, ox * 0.45), y_aft, hull_bvh, skin_bvh) - 0.036
        if z <= tz_c:
            aft_sb.append((max(0.16, ox), z))
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft navigator bulkhead", lip_aft, y_aft, .022, "paint", .004)

    # Companionway doorway recess to Navigator / Radio Operator & Astrodome bay
    c.box("Aft companionway doorway frame", (0.0, y_aft + .026, 0.060), (.380, .024, .920), "primer", .005)
    c.box("Aft companionway dark recess", (0.0, y_aft + .035, 0.060), (.320, .010, .860), "doorway", .002)
    c.rod("Blackout curtain rail", (-0.280, y_aft + .052, 0.520), (0.280, y_aft + .052, 0.520), .0070, "brass", 12)
    for side, sfx in ((-1, "L"), (1, "R")):
        c.rod(f"Blackout curtain bracket {sfx}", (side * 0.270, y_aft + .018, 0.520),
              (side * 0.270, y_aft + .054, 0.520), .0060, "brass", 10)
        curt_rings = []
        for kz in range(7):
            zz = FLOOR_Z + 0.040 + kz * (0.512 - (FLOOR_Z + 0.040)) / 6.0
            row = []
            for kx in range(9):
                u = kx / 8.0
                x_base = side * (0.105 + u * 0.175)
                pleat_y = y_aft + 0.052 + 0.014 * math.sin(u * math.pi * 5.0)
                row.append((x_base, pleat_y, zz))
            curt_rings.append(row if side > 0 else list(reversed(row)))
        c.skin(f"Aft blackout curtain {sfx}", curt_rings, "curtain", thickness=0.005, smooth=True)
        c.box(f"Blackout curtain tieback {sfx}", (side * 0.195, y_aft + .060, 0.020), (.135, .022, .024), "webbing", .003)

    # Exposed Barnes Wallis diagonal geodetic lattice ribs on aft bulkhead!
    for side in (-1, 1):
        for k in range(3):
            z0 = FLOOR_Z + 0.04 + k * 0.28
            z1 = min(0.52, z0 + 0.30)
            x_in = side * 0.21
            x_out = side * min(0.62, hull_outer_x(y_aft + 0.03, z1, hull_bvh, skin_bvh) - 0.060)
            c.rod(f"Aft geodetic diag A {side}_{k}", (x_in, y_aft + 0.028, z0), (x_out, y_aft + 0.028, z1), .0072, "alloy", 8)
            c.rod(f"Aft geodetic diag B {side}_{k}", (x_out, y_aft + 0.028, z0), (x_in, y_aft + 0.028, z1), .0072, "alloy", 8)
            c.rivet("Geodetic gusset rivet", (0.5 * (x_in + x_out), y_aft + 0.035, 0.5 * (z0 + z1)), (0, 1, 0), .0028)

    # 4. Forward Night Matte-Black Anti-Glare Coaming Deck (Y = 6.365..6.722, cleanly under windscreen!)
    # Extends to the windscreen foot rim (narrowing along the nose contour so outer corners stay inside skin)
    # and closes outboard under-coaming side cheeks down to the tub sill (0.0/0.0 deg2 see-through).
    cowl_ys = [6.365, 6.430, 6.495, 6.560, 6.620, 6.670, 6.722]
    cowl_rings = []
    n_cx = 15
    for cy in cowl_ys:
        t = min(1.0, (cy - 6.365) / (6.620 - 6.365))
        t_tip = max(0.0, (cy - 6.620) / (6.722 - 6.620))
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            z_brow = 0.290 - 0.045 * (u * u)
            z_foot = 0.230 - 0.048 * (u * u)
            z_target = z_brow * (1.0 - t) + z_foot * t + 0.105 * t_tip * (1.0 - 0.15 * u * u)
            cy_q = min(6.725, cy + 0.006) if cy > 6.620 else cy
            hit_x, _, _, _ = hull_bvh.ray_cast(Vector((1.40, cy_q, min(z_target, 0.24))), Vector((-1.0, 0.0, 0.0)), 1.38)
            ox_raw = abs(hit_x.x) if (hit_x is not None and 0.05 < abs(hit_x.x) < 1.10) else hull_outer_x(min(6.68, cy), min(z_target, 0.22), hull_bvh, skin_bvh)
            if skin_bvh is not None:
                for z_chk in (z_target, min(z_target, 0.20)):
                    hs, _, _, _ = skin_bvh.ray_cast(Vector((1.40, cy_q, z_chk)), Vector((-1.0, 0.0, 0.0)), 1.38)
                    if hs is not None and 0.05 < abs(hs.x) < 1.10:
                        ox_raw = min(ox_raw, abs(hs.x))
            ox_c = max(0.16, ox_raw - (0.036 if cy > 6.620 else 0.042))
            x = u * min(0.430 if t < 0.5 else (0.415 * (1.0 - 0.36 * t_tip)), ox_c)
            hit_z, _, _, _ = hull_bvh.ray_cast(Vector((x, cy, 1.50)), Vector((0.0, 0.0, -1.0)), 1.80)
            tz = float(hit_z.z) if (hit_z is not None and hit_z.z > -0.20) else hull_top_z(x, min(6.68, cy), hull_bvh, skin_bvh)
            z_clr = (0.004 if abs(u) <= 0.80 else 0.008) if cy > 6.620 else 0.026
            z_p = min(z_target, tz - z_clr)
            margin = 0.036 if cy > 6.620 else 0.034
            if abs(x) > ox_raw - margin:
                x = math.copysign(max(0.0, ox_raw - margin), x)
            row.append((x, cy, z_p))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)

    # Closed matte-black side cheeks under the outboard edges of Forward anti-glare coaming (Y = 6.35..6.62)
    for side, sfx in ((-1, "L"), (1, "R")):
        idx_e = 0 if side < 0 else -1
        top_edge = [cowl_rings[k][idx_e] for k in range(5)]
        p_rear0 = top_edge[0]
        rear_y_top = min(p_rear0[1], panel_y_at(p_rear0[2]) - 0.006)
        rear_y_bot = min(p_rear0[1], panel_y_at(SILL_Z - 0.035) - 0.006)
        raw_top = [(p_rear0[0], rear_y_top, p_rear0[2])] + top_edge
        cheek_top = [_clamp_inside_hull(px, py, pz, hull_bvh, skin_bvh, margin=0.038) for px, py, pz in raw_top]
        cheek_bot = []
        for idx_c, (px, py, _pz) in enumerate(cheek_top):
            by = rear_y_bot if idx_c == 0 else py
            bz = SILL_Z - 0.038 if by < 6.42 else max(0.135, SILL_Z - 0.038 - (by - 6.42) * 0.30)
            cheek_bot.append(_clamp_inside_hull(px, by, bz, hull_bvh, skin_bvh, margin=0.040))
        rows_c = [cheek_top, cheek_bot] if side > 0 else [cheek_bot, cheek_top]
        c.skin(f"Forward coaming side cheek {sfx}", rows_c, "black", thickness=0.006, smooth=False)
    # Front drop apron beneath the forward coaming lip closing down to Forward nose bulkhead
    fwd_lip_top = cowl_rings[-1]
    fwd_lip_bot = [(p[0] * 0.92, min(p[1], fwd_y + 0.004), min(p[2] - 0.02, z_f2 - 0.030)) for p in fwd_lip_top]
    c.skin("Forward coaming nose apron", [fwd_lip_bot, fwd_lip_top], "black", thickness=0.006, smooth=False)

    # 5. ICONIC EXPOSED BARNES WALLIS GEODETIC DIAMOND-LATTICE SIDEWALLS + LONGERONS + CONDUITS!
    for side in (-1, 1):
        # Primary horizontal fuselage longerons (Y = 5.26..6.56)
        for z_str in (0.185, -0.020, -0.230, -0.410):
            str_pts = []
            for yf in (5.26, 5.56, 5.88, 6.20, 6.54):
                ox = min(
                    hull_outer_x(yf, z_str, hull_bvh, skin_bvh),
                    hull_outer_x(yf, min(0.20, z_str + 0.025), hull_bvh, skin_bvh),
                )
                str_pts.append(_clamp_inside_hull(side * (ox - 0.044), yf, z_str, hull_bvh, skin_bvh, margin=0.040))
            c.tube("Geodetic longeron channel", str_pts, .0068, "frame", 3)

        # Crisscrossing diagonal geodetic duralumin diamond lattice along both inner cabin walls!
        y_nodes = [5.28 + i * 0.21 for i in range(7)]
        z_nodes = [-0.40, -0.21, -0.01, 0.18]
        for iy in range(len(y_nodes) - 1):
            for iz in range(len(z_nodes) - 1):
                y0, y1 = y_nodes[iy], y_nodes[iy + 1]
                z0, z1 = z_nodes[iz], z_nodes[iz + 1]
                p00 = _clamp_inside_hull(side * (hull_outer_x(y0, z0, hull_bvh, skin_bvh) - 0.048), y0, z0, hull_bvh, skin_bvh, 0.044)
                p11 = _clamp_inside_hull(side * (hull_outer_x(y1, z1, hull_bvh, skin_bvh) - 0.048), y1, z1, hull_bvh, skin_bvh, 0.044)
                p10 = _clamp_inside_hull(side * (hull_outer_x(y1, z0, hull_bvh, skin_bvh) - 0.048), y1, z0, hull_bvh, skin_bvh, 0.044)
                p01 = _clamp_inside_hull(side * (hull_outer_x(y0, z1, hull_bvh, skin_bvh) - 0.048), y0, z1, hull_bvh, skin_bvh, 0.044)
                c.rod(f"Geodetic lattice A {side}_{iy}_{iz}", p00, p11, .0052, "alloy", 8)
                c.rod(f"Geodetic lattice B {side}_{iy}_{iz}", p10, p01, .0052, "alloy", 8)
                # Riveted diamond crossing node plate
                pm = ((p00[0] + p11[0]) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5)
                c.rivet("Geodetic crossing rivet", (pm[0] - side * 0.005, pm[1], pm[2]), (-side, 0, 0), .0026)

        # Hydraulic, brake & oxygen conduit bundles along lower sidewall + steel clamp saddles
        for j, mkey in enumerate(("rubber", "copper", "oxygen_blue" if side < 0 else "yellow")):
            pts = []
            zc = -0.355 + j * 0.020
            for yf in (5.26, 5.60, 5.95, 6.30, 6.56):
                ox = hull_outer_x(yf, zc, hull_bvh, skin_bvh)
                xc = min(0.748, ox - 0.052)
                pts.append(_clamp_inside_hull(side * xc, yf, zc, hull_bvh, skin_bvh, margin=0.046))
            c.tube("Sidewall hydraulic conduit", pts, .0046, mkey, 2)
        for yf in (5.46, 5.88, 6.30):
            ox = hull_outer_x(yf, -0.335, hull_bvh, skin_bvh)
            xc = min(0.752, ox - 0.046)
            c.box("Conduit clamp saddle", (side * xc, yf, -0.335), (.036, .018, .068), "steel", .002)

    # 6. Dark Varnished Birch-Ply Floorboards, Alloy Anti-Slip Tread Strips & Rubber Heel Mats
    floor_rings = []
    n_fy, n_fx = 16, 15
    for iy in range(n_fy):
        yf = AFT_BULKHEAD_Y + 0.01 + (FWD_FIREWALL_Y - 0.02 - AFT_BULKHEAD_Y) * iy / (n_fy - 1)
        ox = hull_outer_x(yf, FLOOR_Z, hull_bvh, skin_bvh)
        w = max(0.56, min(0.75, ox - 0.044))
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.004 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("Wellington flight deck floor pan", floor_rings, "primer", thickness=0.014, smooth=False)

    for x_rib in (-0.54, -0.34, -0.14, 0.14, 0.34, 0.54):
        c.box("Floor alloy tread strip", (x_rib, 5.92, FLOOR_Z + .007), (.022, 1.30, .012), "alloy", 0.0)
    c.box("Center walkway grating", (0.0, 5.82, FLOOR_Z + .010), (.240, 1.06, .008), "rubber", .002)
    for sx_m, slbl in ((PILOT_X, "Port"), (COPILOT_X, "Stbd")):
        c.box(f"{slbl} rubber heel mat", (sx_m, 6.28, FLOOR_Z + .011), (.310, .400, .008), "rubber", .002)
        for j in range(9):
            c.box(f"{slbl} heel mat rib", (sx_m, 6.10 + j * .038, FLOOR_Z + .017),
                  (.280, .010, .005), "rubber", .0015)

    # 7. Dual Pilot (Port X=-0.310) & Co-Pilot (Starboard X=+0.310) Armoured RAF Seats
    #    Seats placed at Y = 5.72 -> backrest at Y = 5.58 (340 mm aft of PILOT_EYE Y = 5.92 -> generous eye clearance!)
    _build_wellington_seat(c, PILOT_X, 5.700, FLOOR_Z, width=0.355, back_height=0.460, armoured=True, tag="Pilot")
    _build_wellington_seat(c, COPILOT_X, 5.700, FLOOR_Z, width=0.345, back_height=0.440, armoured=False, tag="Copilot")

    # 8. Dual Vickers Rudder Pedals with Leg-Reach Starwheel Adjusters & Toe Straps
    #    Port Pilot pedals animated (`RudderPedalLeft`/`RudderPedalRight`), Starboard Co-Pilot pedals static
    _build_wellington_rudder_pedals(c, PILOT_X, 6.470, FLOOR_Z, animated=True, tag="Pilot")
    _build_wellington_rudder_pedals(c, COPILOT_X, 6.470, FLOOR_Z, animated=False, tag="Copilot")

    # 9. Dual Vickers Wellington Spectacle Control Columns & Twin-Horn Wheels
    #    Port Pilot column animated (`ControlColumn`), Starboard Co-Pilot column static
    _build_wellington_spectacle_yoke(c, PILOT_X, 6.120, FLOOR_Z, animated=True, tag="Pilot")
    _build_wellington_spectacle_yoke(c, COPILOT_X, 6.120, FLOOR_Z, animated=False, tag="Copilot")


def _build_wellington_seat(
    c: WellingtonShowcaseCockpit,
    x: float,
    y: float,
    floor: float,
    width: float,
    back_height: float,
    armoured: bool,
    tag: str,
) -> None:
    """RAF Bomber Command seat on tubular frame with oxblood leather pads & 4-point Sutton harness."""
    c.box(f"{tag} seat plinth", (x, y, floor + 0.032), (width + 0.030, .400, .056), "paint", .007)
    base_z = floor + 0.060
    for s in (-1, 1):
        xx = x + s * width * 0.32
        c.box(f"{tag} seat rail", (xx, y, base_z + 0.012), (.028, .36, .022), "steel", .004)
        c.box(f"{tag} seat pedestal", (xx, y - 0.020, base_z + 0.052), (.034, .20, .074), "frame", .005)
    c.box(f"{tag} seat pan", (x, y, base_z + 0.096), (width, .300, .038), "paint", .010)
    c.box(f"{tag} seat cushion", (x, y + 0.008, base_z + 0.124), (width * 0.88, .265, .034),
          "leather", .012, smooth=True)
    for s in (-1, 1):
        c.box(f"{tag} seat bolster", (x + s * width * 0.44, y - 0.004, base_z + 0.140),
              (.028, .265, .068), "frame", .008)
        c.box(f"{tag} seat armrest", (x + s * width * 0.44, y - 0.004, base_z + 0.242),
              (.038, .210, .028), "leather", .009, smooth=True)
        c.box(f"{tag} armrest bracket", (x + s * width * 0.44, y - 0.004, base_z + 0.192),
              (.026, .190, .106), "frame", .004)
    if armoured:
        c.box(f"{tag} armoured seatback", (x, y - 0.146, base_z + 0.118 + back_height * 0.5),
              (width + 0.018, .018, back_height + 0.032), "armour_steel", .006, (0.10, 0, 0))
    c.box(f"{tag} seat frame back", (x, y - 0.130, base_z + 0.116 + back_height * 0.5),
          (width, .024, back_height), "paint", .009, (0.10, 0, 0))
    c.box(f"{tag} seat back pad", (x, y - 0.110, base_z + 0.124 + back_height * 0.5),
          (width * 0.86, .034, back_height * 0.86), "leather", .012, (0.10, 0, 0), smooth=True)
    if armoured:
        c.box(f"{tag} headrest armour", (x, y - 0.152, base_z + 0.138 + back_height),
              (.185, .015, .098), "armour_steel", .005)
    c.box(f"{tag} seat headrest", (x, y - 0.134, base_z + 0.138 + back_height),
          (.160, .038, .084), "leather", .014, smooth=True)
    for s in (-1, 1):
        c.rod(f"{tag} headrest post", (x + s * 0.048, y - 0.144, base_z + 0.098 + back_height),
              (x + s * 0.048, y - 0.140, base_z + 0.144 + back_height), .0070, "steel", 10)
    # 4-point RAF Sutton buff webbing harness + circular brass quick-release buckle
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin(f"{tag} shoulder harness", [[(u - .017, yy, zz), (u + .017, yy, zz)] for yy, zz in (
            (y - 0.138, base_z + 0.112 + back_height),
            (y - 0.102, base_z + 0.108 + back_height),
            (y - 0.092, base_z + 0.106 + back_height * 0.66),
            (y - 0.082, base_z + 0.104 + back_height * 0.34),
            (y + 0.025, base_z + 0.146),
            (y + 0.084, base_z + 0.146),
        )], "webbing", .003)
        c.box(f"{tag} harness adjuster", (u, y - 0.084, base_z + 0.104 + back_height * 0.34),
              (.036, .024, .020), "brass", 0.0)
    c.skin(f"{tag} lap harness", [[(xx, y - 0.012, zz), (xx, y + 0.022, zz)] for xx, zz in (
        (x - width * 0.45, base_z + 0.104),
        (x - width * 0.37, base_z + 0.144),
        (x + width * 0.37, base_z + 0.144),
        (x + width * 0.45, base_z + 0.104),
    )], "webbing", .003)
    c.disk(f"{tag} Sutton buckle", (x, y + 0.008, base_z + 0.148), .024, .012, "brass", 20, (0, 0, 1))


def _build_wellington_rudder_pedals(
    c: WellingtonShowcaseCockpit,
    sx: float,
    py: float,
    floor: float,
    animated: bool,
    tag: str,
) -> None:
    """Vickers cast duralumin rudder pedals with central reach starwheel adjuster & toe straps."""
    c.rod(f"{tag} rudder torque crossbar", (sx - 0.165, py + 0.062, floor + 0.022),
          (sx + 0.165, py + 0.062, floor + 0.022), .010, "steel", 14)
    # Iconic Vickers central leg-reach starwheel adjuster between the pedals
    c.rod(f"{tag} rudder starwheel shaft", (sx, py + 0.062, floor + 0.022),
          (sx, py + 0.015, floor + 0.135), .0070, "steel", 12)
    c.disk(f"{tag} rudder starwheel", (sx, py + 0.010, floor + 0.142), .024, .012, "black", 16, (0, 1, 0))
    for k in range(5):
        ang = math.tau * k / 5.0
        c.rod(f"{tag} starwheel lobe {k}", (sx, py + 0.010, floor + 0.142),
              (sx + 0.032 * math.cos(ang), py + 0.010, floor + 0.142 + 0.032 * math.sin(ang)), .0045, "black", 8)

    for s, slbl, node_name in ((-1, "L", "RudderPedalLeft"), (1, "R", "RudderPedalRight")):
        px = sx + s * 0.108
        c.box(f"{tag} rudder pillow block {slbl}", (sx + s * 0.158, py + 0.062, floor + 0.022),
              (.022, .034, .028), "frame", .003)
        p_before = len(c.group.objects)
        c.rod(f"{tag} rudder pedal arm {slbl}", (px, py + 0.062, floor + 0.022),
              (px, py, floor + 0.145), .0095, "steel", 14)
        c.rod(f"{tag} rudder return link {slbl}", (px + s * 0.020, py + 0.062, floor + 0.022),
              (px + s * 0.020, py + 0.008, floor + 0.132), .0055, "brass", 10)
        c.plate(f"{tag} rudder pedal plate {slbl}", [
            (px - 0.044, floor + 0.098), (px + 0.044, floor + 0.098),
            (px + 0.048, floor + 0.140), (px + 0.036, floor + 0.215),
            (px - 0.036, floor + 0.215), (px - 0.048, floor + 0.140),
        ], py, .014, "alloy", .0035)
        c.box(f"{tag} rudder heel tray {slbl}", (px, py - 0.038, floor + 0.098), (.090, .080, .012), "alloy", .003)
        for i in range(5):
            c.box(f"{tag} rudder pedal rib {slbl}", (px, py - 0.004, floor + 0.116 + i * .020),
                  (.068, .010, .0042), "frame", .0015)
        strap_pts = [
            (px - 0.040, py - 0.004, floor + 0.170),
            (px - 0.028, py - 0.032, floor + 0.178),
            (px, py - 0.044, floor + 0.182),
            (px + 0.028, py - 0.032, floor + 0.178),
            (px + 0.040, py - 0.004, floor + 0.170),
        ]
        c.tube(f"{tag} rudder toe strap {slbl}", strap_pts, .0046, "webbing", 2)
        if animated:
            c.animated_specs.append((node_name, list(c.group.objects)[p_before:], (px, py + 0.062, floor + 0.022), None))


def _build_wellington_spectacle_yoke(
    c: WellingtonShowcaseCockpit,
    yx: float,
    yy: float,
    floor: float,
    animated: bool,
    tag: str,
) -> None:
    """Vickers Wellington central floor-mounted pillar with half-spectacle / twin-horn wheel."""
    c.box(f"{tag} column floor gimbal", (yx, yy, floor + 0.044), (.112, .112, .064), "frame", .008)
    c.disk(f"{tag} column boot collar", (yx, yy, floor + 0.078), .044, .010, "steel", 22, (0, 0, 1))
    n_rad, n_rings = 20, 12
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = floor + 0.080 + 0.074 * t
        r = (0.036 - 0.013 * t) + 0.0040 * math.sin(t * math.pi * 6.0)
        boot_rings.append([(yx + r * math.cos(math.tau * j / n_rad),
                            yy + r * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.mesh(
        f"{tag} column rubber gaiter",
        [p for ring in boot_rings for p in ring],
        [(i * n_rad + j, i * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + j)
         for i in range(n_rings - 1) for j in range(n_rad)],
        "rubber",
        smooth=True,
    )

    col_before = len(c.group.objects)
    top_y = yy - 0.078
    top_z = floor + 0.435  # Z = -0.015 -> spectacle top Z = +0.075, well below main blind-flying 6-pack & eye (0.450)!
    c.tube(f"{tag} column shaft", [
        (yx, yy, floor + 0.084),
        (yx, yy - 0.018, floor + 0.200),
        (yx, yy - 0.048, floor + 0.320),
        (yx, top_y, top_z),
    ], .0155, "frame", 3)
    c.disk(f"{tag} column boss", (yx, top_y - 0.006, top_z), .024, .032, "frame", 24, (0, 1, 0))
    c.disk(f"{tag} Vickers medallion", (yx, top_y - 0.023, top_z), .017, .006, "brass", 22, (0, 1, 0))
    c.disk(f"{tag} medallion center", (yx, top_y - 0.026, top_z), .010, .004, "black", 18, (0, 1, 0))

    # Vickers half-spectacle / twin-horn bomber wheel
    wy = top_y - 0.016
    horn_pts = []
    for k in range(25):
        ang = math.radians(-168.0 + 156.0 * k / 24.0)
        hx = yx + 0.132 * math.cos(ang)
        hz = top_z + 0.036 + 0.064 * math.sin(ang)
        horn_pts.append((hx, wy, hz))
    c.tube(f"{tag} spectacle wheel rim", horn_pts, .0108, "black", 4)
    for side in (-1, 1):
        c.rod(f"{tag} wheel spoke", (yx + side * 0.018, wy + 0.005, top_z - 0.004),
              (yx + side * 0.094, wy, top_z - 0.020), .0084, "steel", 14)
        grip_pts = [
            (yx + side * 0.126, wy, top_z + 0.002),
            (yx + side * 0.132, wy, top_z + 0.032),
            (yx + side * 0.126, wy, top_z + 0.062),
            (yx + side * 0.114, wy, top_z + 0.080),
        ]
        c.tube(f"{tag} spectacle grip {'R' if side > 0 else 'L'}", grip_pts, .0134, "rubber", 4)
        c.disk(f"{tag} grip cap {'R' if side > 0 else 'L'}",
               (yx + side * 0.114, wy, top_z + 0.086), .0122, .007, "black", 16, (0, 0, 1))
    # RAF Dunlop pneumatic wheel-brake squeeze lever + intercom PTT thumb switch
    c.box(f"{tag} Dunlop brake bracket", (yx + 0.025, wy - 0.004, top_z - 0.020), (.018, .016, .016), "steel", .0025)
    c.tube(f"{tag} Dunlop brake lever", [
        (yx + 0.025, wy - 0.006, top_z - 0.020),
        (yx + 0.052, wy - 0.013, top_z - 0.038),
        (yx + 0.082, wy - 0.015, top_z - 0.046),
    ], .0048, "alloy", 3)
    c.disk(f"{tag} PTT switch", (yx - 0.116, wy - 0.011, top_z + 0.064), .0056, .007, "brass", 12, (0, 1, 0))
    if animated:
        c.animated_specs.append(("ControlColumn", list(c.group.objects)[col_before:], (yx, yy, floor + 0.044), None))
    c.tube(f"{tag} brake Bowden cable", [
        (yx + 0.018, top_y + 0.008, top_z - 0.022),
        (yx + 0.018, yy - 0.028, floor + 0.230),
        (yx + 0.018, yy + 0.006, floor + 0.090),
    ], .0038, "rubber", 3)


# ---------------------------------------------------------------------------
# 2. Multi-Pane Framed Wellington Bomber Greenhouse (`ArmourPane`,
#    `QuarterPanes`, `HoodPane`), Internal RAF Night Framing (`Inner *`),
#    Dual Overhead Escape Hatches, Sill Fairings & Hidden Eye-Line Reference
# ---------------------------------------------------------------------------


def build_canopy(c: WellingtonShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]
    glass_bvh = ext["glass_bvh"]
    main_canopy = ext["main_canopy"]

    # 1. Split exact exterior canopy manifold at Y = 6.26 and |X| = 0.39 into ArmourPane, QuarterPanes, HoodPane
    #    Shared vertices from mc_in guarantee 0.00 mm mount gaps!
    mc_in = _compute_inward_inset(main_canopy["verts"], main_canopy["faces"], 0.0045)

    def _split_mesh(face_indices: list[int], base_verts: list[Vector], all_faces: list[tuple[int, ...]]):
        vmap: dict[int, int] = {}
        vs: list[tuple[float, float, float]] = []
        fs: list[tuple[int, ...]] = []
        for fi in face_indices:
            f = all_faces[fi]
            nf = []
            for vi in f:
                if vi not in vmap:
                    vmap[vi] = len(vs)
                    vs.append(tuple(base_verts[vi]))
                nf.append(vmap[vi])
            fs.append(tuple(nf))
        return vs, fs

    armour_f, quarter_f, hood_f = [], [], []
    y_split = 6.260
    for fi, f in enumerate(main_canopy["faces"]):
        cy = sum(main_canopy["verts"][vi].y for vi in f) / len(f)
        cx = sum(main_canopy["verts"][vi].x for vi in f) / len(f)
        if cy > y_split:
            if abs(cx) <= 0.395:
                armour_f.append(fi)
            else:
                quarter_f.append(fi)
        else:
            hood_f.append(fi)

    av, af = _split_mesh(armour_f, mc_in, main_canopy["faces"])
    qv, qf = _split_mesh(quarter_f, mc_in, main_canopy["faces"])
    hv, hf = _split_mesh(hood_f, mc_in, main_canopy["faces"])

    c.live.append(c.mesh("ArmourPane", av, af, "glass", smooth=False))
    c.live.append(c.mesh("QuarterPanes", qv, qf, "glass", smooth=False))
    c.live.append(c.mesh("HoodPane", hv, hf, "glass", smooth=False))

    # 2. Structural RAF Night Multi-Pane Wellington Greenhouse Framing (`Inner *`)
    #    Every point projected cleanly onto exterior glass_bvh (gap <= 5 mm << 10 mm, width ~20 mm << 45 mm)!
    bow_prof = [
        (-0.0095, 0.0000), (0.0095, 0.0000),
        (0.0105, 0.0034), (0.0095, 0.0110),
        (0.0066, 0.0140), (0.0050, 0.0170),
        (-0.0050, 0.0170), (-0.0066, 0.0140),
        (-0.0095, 0.0110), (-0.0105, 0.0034),
    ]
    rail_prof = [
        (-0.0082, 0.000), (0.0082, 0.000),
        (0.0092, 0.0034), (0.0082, 0.0114),
        (0.0052, 0.0142), (-0.0052, 0.0142),
        (-0.0082, 0.0114), (-0.0092, 0.0034),
    ]

    def _inward_fn(p: Vector) -> Vector:
        return (Vector((0.0, min(6.48, max(5.55, p.y)), 0.16)) - p).normalized()

    def _glass_pt_exact(p_guess: tuple[float, float, float], inset: float = 0.0045) -> tuple[float, float, float]:
        pg = Vector(p_guess)
        loc, _, _, _ = glass_bvh.find_nearest(pg)
        p_hit = loc if loc is not None else pg
        return tuple(p_hit + _inward_fn(p_hit) * inset)

    def _ring_7(y: float) -> list[tuple[float, float, float]]:
        """Sample a 7-point arch ring across the Wellington canopy glass at station *y*."""
        # Probe top Z at center and widths across the arch
        z_top = hull_top_z(0.0, y, glass_bvh)
        sill_z = max(0.175, 0.215 if y < 6.42 else 0.175)
        w_sill = 0.495 if y < 6.10 else (0.470 if y < 6.45 else 0.425)
        w_sh = w_sill * 0.84
        w_roof = w_sill * 0.72
        z_sh = sill_z + (z_top - sill_z) * 0.62
        z_rf = z_top - 0.032
        return [
            _glass_pt_exact((-w_sill, y, sill_z)),
            _glass_pt_exact((-w_sh, y, z_sh)),
            _glass_pt_exact((-w_roof, y, z_rf)),
            _glass_pt_exact((0.0, y, z_top)),
            _glass_pt_exact((w_roof, y, z_rf)),
            _glass_pt_exact((w_sh, y, z_sh)),
            _glass_pt_exact((w_sill, y, sill_z)),
        ]

    shadows = []
    # Forward windscreen foot bar along the base of the steeply raked twin front windscreens
    ws_foot_pts = [
        _glass_pt_exact((-0.445, 6.550, 0.185)),
        _glass_pt_exact((-0.395, 6.625, 0.202)),
        _glass_pt_exact((0.000, 6.705, 0.245)),
        _glass_pt_exact((0.395, 6.625, 0.202)),
        _glass_pt_exact((0.445, 6.550, 0.185)),
    ]
    # Place front greenhouse arch bow directly on the Canopy/CanopyHoodGlass seam (Y=6.262)
    bow_ys = (6.262, 5.990, 5.710, 5.490)
    rings_in = [_ring_7(y) for y in bow_ys]
    r0 = rings_in[0]

    # Front windscreen foot frame & 3 heavy raked mullions (port corner, center X=0 post, starboard corner)
    for k in range(4):
        mid_f = _glass_pt_exact(tuple(0.5 * (Vector(ws_foot_pts[k]) + Vector(ws_foot_pts[k + 1]))))
        seg_f = [ws_foot_pts[k], mid_f, ws_foot_pts[k + 1]]
        c.swept_section(
            f"Inner ws_foot_{k}", seg_f, bow_prof, _inward_fn,
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"Canopy shadow ws_foot_{k}", seg_f, .0050, "frame", 2))

    for mi, (pf, ph) in enumerate((
        (ws_foot_pts[0], r0[0]),
        (ws_foot_pts[1], r0[2]),
        (ws_foot_pts[2], r0[3]),
        (ws_foot_pts[3], r0[4]),
        (ws_foot_pts[4], r0[6]),
    )):
        mid_p = _glass_pt_exact(tuple(0.5 * (Vector(pf) + Vector(ph))))
        c.swept_section(
            f"Inner ws_mullion_{mi}", [pf, mid_p, ph], bow_prof if mi == 2 else rail_prof, _inward_fn,
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"Canopy shadow ws_mullion_{mi}", [pf, mid_p, ph], .0050, "frame", 2))

    # Transverse greenhouse arch bows (front windscreen header, mid hatch frame, aft hatch frame, rear bow)
    for bi, (by, r_pts) in enumerate(zip(bow_ys, rings_in)):
        prof = bow_prof if bi in (0, 3) else rail_prof
        for ai in range(6):
            mid_a = _glass_pt_exact(tuple(0.5 * (Vector(r_pts[ai]) + Vector(r_pts[ai + 1]))))
            seg = [r_pts[ai], mid_a, r_pts[ai + 1]]
            c.swept_section(
                f"Inner bow_{bi}_{ai}", seg, prof, _inward_fn,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            shadows.append(c.tube(f"Canopy shadow bow_{bi}_{ai}", seg, .0050, "frame", 2))

    # Longitudinal greenhouse roof stringers, escape-hatch side rails, and side window sill rails
    for li in range(7):
        for bi in range(len(rings_in) - 1):
            mid_l = _glass_pt_exact(tuple(0.5 * (Vector(rings_in[bi][li]) + Vector(rings_in[bi + 1][li]))))
            seg = [rings_in[bi][li], mid_l, rings_in[bi + 1][li]]
            c.swept_section(
                f"Inner long_{li}_{bi}", seg, rail_prof, _inward_fn,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            shadows.append(c.tube(f"Canopy shadow long_{li}_{bi}", seg, .0048, "frame", 2))

    # Dual overhead jettisonable escape hatches: yellow/black striped emergency release handles & toggle latches
    for side, sfx in ((-1, "L"), (1, "R")):
        hx = side * 0.145
        hy = 6.020
        tz_h = hull_top_z(hx, hy, glass_bvh) - 0.022
        c.box(f"Escape hatch latch bar {sfx}", (hx, hy, tz_h), (.092, .020, .014), "frame", .0025)
        c.rod(f"Escape hatch pull handle {sfx}", (hx - 0.032, hy, tz_h - 0.008),
              (hx + 0.032, hy, tz_h - 0.008), .0042, "yellow", 10)
        c.box(f"Escape hatch stripe {sfx}", (hx, hy, tz_h - 0.008), (.016, .010, .010), "black", .001)
    tz_em = hull_top_z(0.0, 6.220, glass_bvh) - 0.028
    c.box("Overhead escape placard mount", (0.0, 6.235, tz_em + 0.006), (.140, .022, .018), "frame", .002)
    c.placard_front("Emergency", 0.0, 6.222, tz_em, 0.128, 0.024, tilt_deg=-32.0)

    # Port Direct-Vision (DV) clear-vision hinged side window frame & brass latch
    t_dv = 0.42
    dv_p0 = tuple(Vector(rings_in[0][0]).lerp(Vector(rings_in[0][1]), t_dv))
    dv_p1 = tuple(Vector(rings_in[1][0]).lerp(Vector(rings_in[1][1]), t_dv))
    dv_mid = _glass_pt_exact(tuple(0.5 * (Vector(dv_p0) + Vector(dv_p1))))
    c.swept_section("Inner dv_bar", [dv_p0, dv_mid, dv_p1], rail_prof, _inward_fn,
                    "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
    x_dv = rings_in[1][0][0] + 0.012
    c.box("DV window latch base", (x_dv, 6.135, SILL_Z + 0.016), (.018, .048, .020), "steel", .002)
    c.rod("DV window latch handle", (x_dv + 0.004, 6.125, SILL_Z + 0.020),
          (x_dv + 0.022, 6.088, SILL_Z + 0.034), .0040, "brass", 10)

    # 3. Watertight Canopy Sill Fairing Skirts & Rubber Weather Seals (Y = 6.50 back to 5.25)
    sill_ys = [6.480, 6.300, 6.050, 5.780, 5.520, 5.255]
    for side, side_tag in ((-1, "L"), (1, "R")):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            z_ledge = SILL_Z - 0.004 if sy < 6.36 else SILL_Z - 0.025
            ox_l = min(
                hull_outer_x(sy, z_ledge, hull_bvh, skin_bvh),
                hull_outer_x(sy, z_ledge - 0.018, hull_bvh, skin_bvh),
            )
            x_out = max(0.38, ox_l - 0.034)
            x_mid = x_out - 0.034
            z_sh = z_ledge - 0.020
            x_in = min(x_mid, max(0.36, hull_outer_x(sy, z_sh, hull_bvh, skin_bvh) - 0.044))
            z_bot = z_ledge - 0.110
            x_drop = min(x_in, max(0.38, hull_outer_x(sy, z_bot, hull_bvh, skin_bvh) - 0.044))
            s_out.append(_clamp_inside_hull(side * x_out, sy, z_ledge, hull_bvh, skin_bvh, margin=0.032))
            s_mid.append(_clamp_inside_hull(side * x_mid, sy, z_ledge, hull_bvh, skin_bvh, margin=0.032))
            s_in.append(_clamp_inside_hull(side * x_in, sy, z_sh, hull_bvh, skin_bvh, margin=0.032))
            s_drop.append(_clamp_inside_hull(side * x_drop, sy, z_bot, hull_bvh, skin_bvh, margin=0.032))
        rows_s = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {side_tag}", rows_s, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys[1:]:
            zp = SILL_Z
            ox_p = hull_outer_x(sy, zp, hull_bvh, skin_bvh)
            pad_pts.append(_clamp_inside_hull(side * (ox_p - 0.040), sy, zp, hull_bvh, skin_bvh, margin=0.032))
        c.tube(f"Canopy sill seal rail {side_tag}", pad_pts, .0048, "rubber", 3)

    # 4. Heavy Bomber: NO Forward Fighter Reflector Gunsight!
    #    Tiny 12x12 mm hidden eye-line reference quad cleanly aft of ArmourPane along PILOT_EYE (+Y).
    #    Satisfies FighterCockpit.cs node contract + check_pilot + check_sight_armour_clearance with
    #    zero visual obstruction (and hidden completely once C# Fit.Wellington lands).
    hit_g, _, _, _ = glass_bvh.ray_cast(Vector(PILOT_EYE), Vector((0.0, 1.0, 0.0)), 2.0)
    if hit_g is None:
        raise RuntimeError("Level 0-deg ray from PILOT_EYE missed exterior windscreen!")
    y_ref = float(hit_g.y) - 0.025
    rw = 0.006
    sx, sz = PILOT_EYE[0], PILOT_EYE[2]
    c.pane("ReflectorPane", [
        (sx - rw, y_ref, sz - rw),
        (sx + rw, y_ref, sz - rw),
        (sx + rw, y_ref, sz + rw),
        (sx - rw, y_ref, sz + rw),
    ])

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# 3. Night Matte-Black RAF Main Instrument Panel (Canted 18 deg Toward Eye):
#    Port Shock-Mounted RAF Standard 6-Pack Blind-Flying Panel, Center Twin-
#    Hercules XVI Radial Engine Matrix (RPM/Boost/CHT 0-300C/Oil Temp),
#    3-Axis Trim Pod, Undercarriage Lamps, Starboard Co-Pilot Systems Board,
#    P.8 Magnetic Bowl Compass & Overhead Feathering / Wiper Header
# ---------------------------------------------------------------------------


def build_panel(c: WellingtonShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # Compute exact safe panel X outline inside the narrowing Wellington nose at Y = panel_y_at(z)
    ox_lo = min(0.515, hull_outer_x(panel_y_at(-0.015), -0.015, hull_bvh, skin_bvh) - 0.052)
    ox_md = min(0.470, hull_outer_x(panel_y_at(0.135), 0.135, hull_bvh, skin_bvh) - 0.050)
    ox_hi = min(0.415, hull_outer_x(panel_y_at(0.258), 0.258, hull_bvh, skin_bvh) - 0.048)

    # Port Pilot Main Board (`*Crackle*` — centered on pilot side so `check_pilot` panel angle <= 18 deg!)
    pilot_outline = [
        (-ox_lo, -0.015), (-0.115, -0.015), (-0.115, 0.278),
        (-0.270, 0.272), (-ox_hi, 0.248), (-ox_md, 0.135),
    ]
    # Backing lies strictly BEHIND the canted crinkle face (normal_off = -0.002 .. -0.022) — NEVER buries face!
    c.canted_plate("Pilot instrument board backing", pilot_outline, -0.002, 0.020, "frame", .0035)
    p_face = c.mesh("Pilot instrument board face", [panel_pt(x, z, 0.0) for x, z in pilot_outline],
                    [tuple(range(len(pilot_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    # Center Vertical Engine Column + Starboard Co-Pilot Board (`subpanel` matte black enamel; arched top for AP 1578 #7/#11/#13)
    stbd_outline = [
        (-0.117, -0.015), (ox_lo, -0.015), (ox_md, 0.135),
        (ox_hi, 0.248), (0.270, 0.272), (0.115, 0.285), (-0.117, 0.285),
    ]
    c.canted_plate("Copilot instrument board backing", stbd_outline, -0.002, 0.020, "frame", .0035)
    s_face = c.mesh("Copilot instrument board face", [panel_pt(x, z, 0.0) for x, z in stbd_outline],
                    [tuple(range(len(stbd_outline)))], "subpanel")
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    # Overhanging Night matte-black glare-shield visor hood + rolled oxblood leather crash brow
    brow_xz = [
        (-ox_hi, 0.256), (-0.270, 0.280), (-0.115, 0.292), (0.0, 0.294),
        (0.115, 0.292), (0.270, 0.280), (ox_hi, 0.256),
    ]
    brow_front = [panel_pt(x, z, 0.018) for x, z in brow_xz]
    brow_mid = [panel_pt(x, z + 0.004, 0.012) for x, z in brow_xz]
    brow_back = [panel_pt(x, z + 0.002, -0.026) for x, z in brow_xz]
    c.tube("Glare shield leather brow", brow_front, .0105, "leather", 4)
    c.skin("Glare shield visor hood", [brow_mid, brow_back], "black", thickness=0.005, smooth=True)

    # Structural panel stanchions anchoring canted board solidly to floorboards
    for sx_s in (-0.450, -0.145, 0.145, 0.450):
        top_p = panel_pt(sx_s, 0.020, -0.018)
        c.rod("Panel support strut", top_p, (sx_s, top_p[1], FLOOR_Z + 0.015), .0105, "frame", 12)
    c.box("Port lower switch apron", panel_pt(-0.310, -0.042, -0.008), (.340, .018, .056),
          "subpanel", .0035, rotation=(-PANEL_CANT_RAD, 0, 0))
    c.box("Starboard lower switch apron", panel_pt(0.310, -0.042, -0.008), (.340, .018, .056),
          "subpanel", .0035, rotation=(-PANEL_CANT_RAD, 0, 0))

    # 1. Shock-Mounted RAF Standard 6-Pack Blind-Flying Panel (AP 1578 Fig. 1 #4, centered on Port Pilot!)
    blind_outline = [
        (-0.442, 0.088), (-0.160, 0.088), (-0.156, 0.106), (-0.156, 0.242),
        (-0.178, 0.254), (-0.424, 0.254), (-0.442, 0.236),
    ]
    c.canted_plate("Blind-flying rubber gasket", blind_outline, 0.008, 0.008, "rubber", .002)
    c.canted_plate("Blind-flying sub-panel backing", blind_outline, BLIND_OFFSET_N - 0.002, 0.014, "subpanel", .0025)
    b_face = c.mesh("Blind-flying sub-panel face", [panel_pt(x, z, BLIND_OFFSET_N) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    n_dir = (0.0, -_CANT_COS, _CANT_SIN)
    for sx, sz in ((-0.430, 0.098), (-0.424, 0.242), (-0.168, 0.242), (-0.168, 0.098)):
        c.disk("Shock mount grommet", panel_pt(sx, sz, BLIND_OFFSET_N + 0.004), .0060, .008, "rubber", 14, axis=n_dir)
        c.screw(panel_pt(sx, sz, BLIND_OFFSET_N + 0.009), .0024, axis=n_dir)

    # Standard RAF 6-Pack layout (zero bezel overlap: 82 mm center spacing > 2 * 33 mm = 66 mm!)
    blind_dials = (
        ("Airspeed", -0.384, 0.212, 0.031, "needle", "frame"),
        ("Horizon", -0.302, 0.213, 0.033, "horizon", "frame"),
        ("Climb", -0.220, 0.212, 0.030, "needle", "frame"),
        ("Altitude", -0.384, 0.134, 0.031, None, "frame"),
        ("Direction", -0.302, 0.134, 0.032, "card", "frame"),
        ("TurnBank", -0.220, 0.134, 0.030, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, iz, ir, base_n_off=BLIND_OFFSET_N + 0.002, action=action, flange_mat=fmat)

    # Dual-hand Sensitive Altimeter (`NeedleAltitude` + `NeedleAltitudeThousands`) + live `SlipBall`
    c.face_canted("Altimeter thousands inset", panel_pt(-0.384, 0.123, BLIND_OFFSET_N + 0.008), 0.0095, "AltitudeThousands")
    c.needle_canted("NeedleAltitudeThousands", panel_pt(-0.384, 0.123, BLIND_OFFSET_N + 0.0115), 0.0088, .0008)
    c.needle_canted("NeedleAltitude", panel_pt(-0.384, 0.134, BLIND_OFFSET_N + 0.0135), 0.027, .0014)
    c.disk("Altimeter center cap", panel_pt(-0.384, 0.134, BLIND_OFFSET_N + 0.0150), .0030, .002, "black", 14, axis=n_dir)
    c.live.append(c.disk("SlipBall", panel_pt(-0.220, 0.122, BLIND_OFFSET_N + 0.0155), .0032, .005, "ink", 18, axis=n_dir))

    # Port Lower Row under 6-Pack (AP 1578 Fig. 1 #36 FlapInd + 3-Axis Trim Pod + Limits Placard)
    c.instrument("FlapInd", -0.365, 0.042, 0.022, base_n_off=0.002, action=None, flange_mat="frame")
    c.instrument("PitchTrim", -0.295, 0.042, 0.019, base_n_off=0.003, action="needle", flange_mat="frame")
    c.instrument("RollTrim", -0.242, 0.042, 0.019, base_n_off=0.003, action="needle", flange_mat="frame")
    c.instrument("YawTrim", -0.189, 0.042, 0.019, base_n_off=0.003, action="needle", flange_mat="frame")
    tr_p = panel_pt(-0.242, -0.003, 0.005)
    c.placard_front("TrimPlq", tr_p[0], tr_p[1], tr_p[2], 0.080, 0.020, tilt_deg=PANEL_CANT_DEG)
    lim_p = panel_pt(-0.372, -0.003, 0.005)
    c.placard_front("Limits", lim_p[0], lim_p[1], lim_p[2], 0.145, 0.020, tilt_deg=PANEL_CANT_DEG)

    # 2. Authentic AP 1578 Fig. 1 Center Vertical Twin-Hercules Engine Column (X = -0.105..+0.105)
    #    Row 1 (Z = 0.244): #7 Port RPM, #11 UndercarriageDial, #13 Stbd RPM
    #    Row 2 (Z = 0.190): #6 Port Feather, #12 Port/Stbd Boost, #15 Stbd Feather
    #    Row 3 (Z = 0.136): #14 Port/Stbd Cylinder Head Temp (0-300 C)
    #    Row 4 (Z = 0.082): #25 Suction + #26 Port/Stbd Oil Pressure
    #    Row 5 (Z = 0.028): #34 Port Oil Temp, Undercarriage Lamps Box, #27 Stbd Oil Temp
    center_dials = (
        ("RpmLeft", -0.082, 0.244, 0.023, "needle", "frame"),
        ("UndercarriageDial", 0.000, 0.244, 0.022, None, "frame"),
        ("RpmRight", 0.082, 0.244, 0.023, "needle", "frame"),
        ("BoostLeft", -0.034, 0.190, 0.022, "needle", "oxide"),
        ("BoostRight", 0.034, 0.190, 0.022, "needle", "oxide"),
        ("CoolantLeft", -0.034, 0.136, 0.022, "needle", "frame"),
        ("CoolantRight", 0.034, 0.136, 0.022, "needle", "frame"),
        ("Suction", -0.062, 0.082, 0.020, None, "frame"),
        ("OilPressLeft", 0.008, 0.082, 0.020, None, "frame"),
        ("OilPressRight", 0.066, 0.082, 0.020, None, "frame"),
        ("OilTempLeft", -0.062, 0.028, 0.021, "needle", "oxide"),
        ("OilTempRight", 0.062, 0.028, 0.021, "needle", "oxide"),
    )
    for name, ix, iz, ir, action, fmat in center_dials:
        c.instrument(name, ix, iz, ir, base_n_off=0.002, action=action, flange_mat=fmat)

    # Guarded Red Prop Feathering Push-Buttons flanking Boost gauges (AP 1578 Fig. 1 #6 Port & #15 Stbd)
    for fx, flbl in ((-0.088, "L"), (0.088, "R")):
        c.box(f"Feathering switch box {flbl}", panel_pt(fx, 0.190, 0.007), (.028, .016, .028),
              "frame", .0025, rotation=(-PANEL_CANT_RAD, 0, 0))
        c.disk(f"Feather guard {flbl}", panel_pt(fx, 0.190, 0.016), .0092, .005, "steel", 16, axis=n_dir)
        c.disk(f"Feather button {flbl}", panel_pt(fx, 0.190, 0.020), .0070, .007, "red", 16, axis=n_dir)

    # Compact Undercarriage Status Lamp Box centered between OilTempLeft/Right (`GearUp`, `GearDownLeft`, `GearDownRight`)
    c.box("Undercarriage indicator box", panel_pt(0.000, 0.028, 0.006), (.068, .016, .036),
          "frame", .003, rotation=(-PANEL_CANT_RAD, 0, 0))
    u_plq = panel_pt(0.000, 0.037, 0.015)
    c.placard_front("Undercarriage", u_plq[0], u_plq[1], u_plq[2], 0.060, 0.014, tilt_deg=PANEL_CANT_DEG)
    for gx, gname, gmat in (
        (-0.020, "GearDownLeft", "green"),
        (0.000, "GearUp", "red"),
        (0.020, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", panel_pt(gx, 0.020, 0.014), .0060, .004, "steel", 16, axis=n_dir)
        c.live.append(c.disk(gname, panel_pt(gx, 0.020, 0.017), .0044, .005, gmat, 16, axis=n_dir))

    # 3. Starboard Systems Sub-Panel (AP 1578 Fig. 1 #18 BrakePress, #19 Fire Extinguisher Pushbuttons,
    #    #21 BeamApproach/DF Indicator, #20 AirTemp, plus Fuel Main/Aux, HydPress, Clock, Oxygen, VoltsAmps)
    stbd_dials = (
        ("BrakePress", 0.220, 0.195, 0.024, None, "frame"),
        ("BeamApproach", 0.220, 0.128, 0.024, None, "frame"),
        ("AirTemp", 0.308, 0.128, 0.023, None, "frame"),
        ("Clock", 0.376, 0.195, 0.020, None, "frame"),
        ("Oxygen", 0.376, 0.128, 0.020, None, "oxygen_blue"),
        ("FuelMain", 0.195, 0.060, 0.022, None, "frame"),
        ("FuelAux", 0.260, 0.060, 0.022, None, "frame"),
        ("HydPress", 0.324, 0.060, 0.021, None, "frame"),
        ("VoltsAmps", 0.384, 0.060, 0.020, None, "frame"),
        ("OxygenFlow", 0.195, 0.008, 0.017, None, "oxygen_blue"),
    )
    for name, ix, iz, ir, action, fmat in stbd_dials:
        c.instrument(name, ix, iz, ir, base_n_off=0.002, action=action, flange_mat=fmat)

    # Twin Graviner Engine Fire Extinguisher Pushbuttons on Starboard Panel (`AP 1578 Fig. 1 #19`)
    c.box("Fire extinguisher box", panel_pt(0.308, 0.195, 0.006), (.082, .016, .042),
          "frame", .003, rotation=(-PANEL_CANT_RAD, 0, 0))
    for k, fx in enumerate((0.288, 0.328)):
        c.disk(f"Fire button bezel {k}", panel_pt(fx, 0.198, 0.015), .0105, .005, "steel", 16, axis=n_dir)
        c.disk(f"Fire button {k}", panel_pt(fx, 0.198, 0.020), .0080, .008, "red", 16, axis=n_dir)
    fp_p = panel_pt(0.308, 0.178, 0.015)
    c.placard_front("Fire", fp_p[0], fp_p[1], fp_p[2], 0.068, 0.016, tilt_deg=PANEL_CANT_DEG)

    # 4x Twin-Hercules Magneto Toggle Switches & Starter / Booster Push-Buttons on Starboard Lower Board
    c.box("Magneto switch plate", panel_pt(0.320, 0.008, 0.004), (.165, .012, .038),
          "black", .0025, rotation=(-PANEL_CANT_RAD, 0, 0))
    for k in range(4):
        mx = 0.256 + k * 0.030
        p0 = panel_pt(mx, 0.012, 0.011)
        p1 = panel_pt(mx, 0.018, 0.022)
        c.disk(f"Magneto nut {k}", p0, .0045, .005, "steel", 12, axis=n_dir)
        c.rod(f"Magneto toggle {k}", p0, p1, .0020, "alloy", 10)
    for k in range(2):
        bx = 0.372 + k * 0.024
        c.disk(f"Starter button {k}", panel_pt(bx, 0.010, 0.014), .0068, .007, "brass", 14, axis=n_dir)

    # 4. P.8 Magnetic Bowl Compass (`AP 1578 Fig. 1 #30` & Fig. 3) DEAD CENTERLINE under Center Engine Column!
    comp_x, comp_y, comp_z = 0.000, 6.245, -0.155
    c.disk("P8 compass floor base", (comp_x, comp_y, FLOOR_Z + 0.005), .026, .014, "frame", 16, (0, 0, 1))
    c.rod("P8 compass stanchion", (comp_x, comp_y, FLOOR_Z), (comp_x, comp_y, comp_z - 0.006), .011, "frame", 14)
    c.disk("P8 compass housing", (comp_x, comp_y, comp_z), .044, .040, "frame", 24, (0, 0, 1))
    p8_verge = [
        (comp_x + 0.040 * math.cos(math.tau * i / 28), comp_y + 0.040 * math.sin(math.tau * i / 28), comp_z + 0.022)
        for i in range(29)
    ]
    c.tube("P8 compass verge ring", p8_verge, .0046, "brass", 3)
    for gx_p, wlbl in ((-0.011, "L"), (0.011, "R")):
        c.rod(f"P8 grid wire {wlbl}", (comp_x + gx_p, comp_y - 0.035, comp_z + 0.026),
              (comp_x + gx_p, comp_y + 0.035, comp_z + 0.026), .0012, "brass", 8)
    p8_r = 0.034
    p8_card = c.card("P8 compass card", [
        (comp_x - p8_r, comp_y - p8_r, comp_z + 0.021), (comp_x + p8_r, comp_y - p8_r, comp_z + 0.021),
        (comp_x + p8_r, comp_y + p8_r, comp_z + 0.021), (comp_x - p8_r, comp_y + p8_r, comp_z + 0.021),
    ], [(0, 1, 2, 3)], "dial", facing="up", kind="card")
    set_card_uvs(p8_card, lambda vi: c.uv("Compass", *((0, 0), (1, 0), (1, 1), (0, 1))[vi]))
    c.atlas_objects.add(p8_card)
    p8_glass = c.card(
        "P8 compass glass",
        [(comp_x + 0.037 * math.cos(math.tau * i / 28), comp_y + 0.037 * math.sin(math.tau * i / 28), comp_z + 0.024)
         for i in range(28)],
        [tuple(range(28))],
        "glass",
        facing="up",
        kind="card",
    )
    c.covers.append(p8_glass)

    # 5. Compact Overhead Eyebrow Lighting & Feathering Placard Header + Port Windscreen Wiper Motor
    oh_y = 6.290
    tz_oh = hull_top_z(0.0, oh_y, ext["glass_bvh"]) - 0.040
    c.box("Overhead switch header", (0.0, oh_y, tz_oh), (.185, .062, .036), "frame", .004)
    for ox_b in (-0.068, 0.068):
        tz_b = hull_top_z(ox_b, oh_y, ext["glass_bvh"]) - 0.015
        c.rod("Overhead header strut", (ox_b, oh_y, tz_oh + 0.015), (ox_b, oh_y, tz_b), .0055, "frame", 10)
    c.placard_front("Feather", 0.0, oh_y - .033, tz_oh, 0.115, 0.024, tilt_deg=-18.0)

    wx, wy = PILOT_X, 6.295
    tz_w = hull_top_z(wx, wy, ext["glass_bvh"])
    wz = tz_w - 0.036
    c.box("Windscreen wiper motor", (wx, wy, wz), (.046, .032, .024), "black", .0035)
    c.rod("Windscreen wiper bracket", (wx, wy, wz + 0.010), (wx, wy + 0.004, tz_w - 0.016), .0045, "frame", 10)


# ---------------------------------------------------------------------------
# 4. Central Twin-Hercules Throttle/Prop/Mixture/Trim Pedestal, Port Bomb-Bay
#    & Oxygen Side Console, and Starboard Electrical / Fuel-Cock / Fire Panel
# ---------------------------------------------------------------------------


def build_consoles(c: WellingtonShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # =========================================================================
    # 1. SLIM CENTERLINE HYDRAULIC SELECTOR BOX DIRECTLY UNDER CENTER PANEL
    #    (`AP 1578 Fig. 1 #29 FlapLever, #31 GearLever` directly above #30 P.8 Compass!)
    # =========================================================================
    hy_y, hy_z = 6.308, -0.072
    c.box("Center hydraulic selector housing", (0.000, hy_y, hy_z), (.112, .078, .092), "frame", .006)
    c.rod("Center hydraulic hanger L", (-0.044, hy_y + 0.008, hy_z + 0.040), (-0.044, hy_y + 0.014, -0.012), .0065, "frame", 10)
    c.rod("Center hydraulic hanger R", (0.044, hy_y + 0.008, hy_z + 0.040), (0.044, hy_y + 0.014, -0.012), .0065, "frame", 10)
    c.rod("Center hydraulic brace to compass", (0.000, hy_y - 0.010, hy_z - 0.044), (0.000, 6.245, -0.160), .0080, "frame", 12)
    for sx_h, n_name, hcol in (
        (-0.032, "GearLever", "red"),
        (0.024, "FlapLever", "black"),
    ):
        c.box(f"{n_name} gate slot", (sx_h, hy_y - 0.038, hy_z + 0.005), (.014, .010, .064), "black", .001)
        if n_name == "GearLever":
            c.box("Undercarriage safety latch", (sx_h, hy_y - 0.042, hy_z + 0.034), (.020, .018, .018), "red", .002)
        h_before = len(c.group.objects)
        c.rod(f"{n_name} shaft", (sx_h, hy_y - 0.026, hy_z - 0.004), (sx_h, 6.280, -0.046), .0044, "steel", 12)
        c.knob_sculpted(f"{n_name} knob", sx_h, 6.280, -0.040, .0105, .0105, .0105, hcol)
        c.animated_specs.append((n_name, list(c.group.objects)[h_before:], (sx_h, hy_y - 0.026, hy_z - 0.004), None))

    # =========================================================================
    # 2. AUTHENTIC WELLINGTON PORT SIDEWALL CONSOLE (`AP 1578 Fig. 2 #53-#60`):
    #    Twin-Hercules Throttle/Prop/Mixture Quadrant (`#53-#55`) + Large Spoked
    #    Vertical Elevator Trim Wheel (`#60`) + Horizontal Rudder Trim Wheel (`#59`),
    #    plus Aft Radio/Bomb-Doors/Oxygen Equipment Boxes!
    # =========================================================================
    ox_p = min(hull_outer_x(6.24, 0.05, hull_bvh, skin_bvh) - 0.068, 0.545)
    c.box("Port sidewall equipment rail", (-ox_p, 5.860, -0.015), (.024, .920, .145), "frame", .004)
    # Forward port-sidewall throttle quadrant housing anchored to wall rail + floor stanchions
    qx, qy = -0.430, 6.168
    c.box("Port quadrant housing", (qx, qy, -0.058), (.142, .220, .136), "frame", .007)
    c.box("Port quadrant wall mount", (0.5 * (qx - 0.068 - ox_p), qy, -0.058), (abs(qx - 0.068 + ox_p) + 0.025, .190, .112), "frame", .005)
    c.rod("Port quadrant floor strut fwd", (qx, qy + 0.060, -0.120), (qx, qy + 0.060, FLOOR_Z + 0.012), .010, "frame", 12)
    c.rod("Port quadrant floor strut aft", (qx, qy - 0.060, -0.120), (qx, qy - 0.060, FLOOR_Z + 0.012), .010, "frame", 12)
    c.box("Quadrant top gate plate", (qx, qy, 0.012), (.132, .165, .012), "alloy", .002)
    for sx_s in (-0.040, -0.014, 0.004, 0.022, 0.036):
        c.box("Quadrant lever slot", (qx + sx_s, qy, 0.019), (.0065, .120, .005), "black", .0008)
    c.placard_side("Quadrant", qx + 0.072, qy, -0.058, .132, .030, side_x=1.0)

    # Twin Bristol Hercules Throttle Levers (`ThrottleLever`, AP 1578 Fig. 2 #55)
    piv_q = (qx, qy, -0.038)
    thr_before = len(c.group.objects)
    for idx_t, tx in enumerate((-0.470, -0.440), start=1):
        c.tube(f"Throttle lever {idx_t}", [
            (tx, qy, -0.020), (tx, qy + 0.016, 0.046), (tx, 6.185, 0.066),
        ], .0044, "steel", 3)
        c.disk(f"Throttle cylindrical grip {idx_t}", (tx, 6.185, 0.070), .0092, .020, "black", 16, (1, 0, 0))
    c.animated_specs.append(("ThrottleLever", list(c.group.objects)[thr_before:], piv_q, None))

    # Twin De Havilland Constant-Speed Prop Pitch Levers (`PropLever`, AP 1578 Fig. 2 #53)
    prop_before = len(c.group.objects)
    for idx_p, px_l in enumerate((-0.432, -0.412), start=1):
        c.tube(f"Prop pitch lever {idx_p}", [
            (px_l, qy, -0.020), (px_l, qy - 0.002, 0.038), (px_l, 6.165, 0.056),
        ], .0038, "alloy", 3)
        c.knob_sculpted(f"Prop pitch knob {idx_p}", px_l, 6.165, 0.062, .0088, .0088, .0105, "brass")
    c.animated_specs.append(("PropLever", list(c.group.objects)[prop_before:], piv_q, None))

    # Twin Mixture / Slow-Running Cut-Off Levers (`MixtureLever`, AP 1578 Fig. 2 #54)
    mix_before = len(c.group.objects)
    for idx_m, mx in enumerate((-0.402, -0.388), start=1):
        c.rod(f"Mixture lever {idx_m}", (mx, qy, -0.020), (mx, 6.145, 0.040), .0034, "steel", 10)
        c.knob_sculpted(f"Mixture knob {idx_m}", mx, 6.145, 0.046, .0076, .0076, .0092, "red")
    c.animated_specs.append(("MixtureLever", list(c.group.objects)[mix_before:], piv_q, None))

    # Quadrant friction lock wheel + Hercules cowling-gill controls (#57)
    c.disk("Quadrant friction wheel", (qx + 0.078, qy, -0.038), .020, .010, "black", 20, (1, 0, 0))
    c.disk("Quadrant friction nut", (qx + 0.084, qy, -0.038), .011, .008, "brass", 14, (1, 0, 0))
    for k, gy in enumerate((6.070, 6.030)):
        c.disk(f"Cooling gill dial {k}", (-ox_p + 0.052, gy, -0.035), .014, .008, "frame", 16, (1, 0, 0))
        c.box(f"Cooling gill lever {k}", (-ox_p + 0.060, gy, -0.035), (.010, .008, .024), "black", .002)

    # Port-Sidewall Trim Box directly aft of Quadrant (`AP 1578 Fig. 2 #59 Rudder & #60 Elevator Trim Wheels`)
    c.box("Port trim mounting box", (-ox_p + 0.044, 5.950, -0.095), (.088, .175, .140), "frame", .006)
    c.rod("Port trim floor strut", (-ox_p + 0.044, 5.950, -0.162), (-ox_p + 0.044, 5.950, FLOOR_Z + 0.012), .009, "frame", 10)
    ew_x, ew_y, ew_z = -0.460, 5.950, -0.115
    c.disk("Elevator trim hub", (ew_x - 0.018, ew_y, ew_z), .014, .036, "steel", 16, (1, 0, 0))
    ew_b = len(c.group.objects)
    ew_pts = [(ew_x, ew_y + 0.068 * math.cos(math.tau * i / 36),
               ew_z + 0.068 * math.sin(math.tau * i / 36)) for i in range(37)]
    c.tube("Elevator trim wheel", ew_pts, .0080, "red", 3)
    for idx in (0, 9, 18, 27):
        c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z), ew_pts[idx], .0044, "red", 10)
    c.animated_specs.append(("ElevatorTrimWheel", list(c.group.objects)[ew_b:], (ew_x, ew_y, ew_z), None))

    rw_x, rw_y, rw_z = -0.460, 5.945, -0.015
    c.disk("Rudder trim hub", (rw_x, rw_y, rw_z - 0.012), .011, .024, "brass", 16, (0, 0, 1))
    rw_b = len(c.group.objects)
    rw_pts = [(rw_x + 0.034 * math.cos(math.tau * i / 28),
               rw_y + 0.034 * math.sin(math.tau * i / 28), rw_z) for i in range(29)]
    c.tube("Rudder trim wheel", rw_pts, .0056, "black", 3)
    for idx in (0, 9, 18):
        c.rod("Rudder trim spoke", (rw_x, rw_y, rw_z), rw_pts[idx], .0034, "steel", 10)
    c.animated_specs.append(("RudderTrimWheel", list(c.group.objects)[rw_b:], (rw_x, rw_y, rw_z), None))

    # Aft Port Sidewall Boxes (Bomb doors, Radio/Intercom, UV Floodlight, Mk VIII Oxygen Regulator)
    for by, bh, bname in (
        (5.780, .092, "Bomb doors switch box"),
        (5.630, .098, "R1155 intercom box"),
        (5.480, .092, "UV floodlight dimmer box"),
        (5.340, .096, "Mk VIII oxygen regulator"),
    ):
        m_box = "oxygen_blue" if "oxygen" in bname else "black"
        c.box(bname, (-ox_p + 0.036, by, 0.030), (.060, .122, bh), m_box, .005)
        c.disk(f"{bname} dial", (-ox_p + 0.068, by, 0.030), .011, .009, "steel", 14, (1, 0, 0))
    # Red emergency bomb-jettison T-handle
    c.rod("Bomb jettison stem", (-ox_p + 0.048, 5.790, 0.076), (-ox_p + 0.062, 5.790, 0.130), .0050, "red", 10)
    c.rod("Bomb jettison T-bar", (-ox_p + 0.062, 5.764, 0.130), (-ox_p + 0.062, 5.816, 0.130), .0065, "red", 10)
    c.placard_side("BombDoors", -ox_p + 0.068, 5.780, -0.040, .112, .031, side_x=1.0)
    c.placard_side("Radio", -ox_p + 0.068, 5.630, -0.040, .115, .033, side_x=1.0)
    # Corrugated black rubber pilot oxygen hose running aft from regulator
    c.tube("Pilot corrugated oxygen hose", [
        (-ox_p + 0.032, 5.340, 0.080),
        (-ox_p + 0.030, 5.300, 0.095),
        (-ox_p + 0.028, 5.260, 0.082),
    ], .0085, "rubber", 4)

    # =========================================================================
    # 3. STARBOARD SIDEWALL CONSOLE (`AP 1578 Fig. 3 #70-#88`):
    #    Fuel Tank Selector Cocks, 24V Circuit Breaker Board & Hydraulic Hand Pump
    # =========================================================================
    ox_s = min(hull_outer_x(6.24, 0.10, hull_bvh, skin_bvh) - 0.068, 0.545)
    c.box("Starboard sidewall console rail", (ox_s, 5.830, 0.025), (.022, .760, .124), "frame", .004)
    # 6-Tank Wellington Fuel Selector Cock Manifold
    c.box("Fuel selector manifold", (ox_s - 0.034, 6.050, 0.030), (.054, .265, .106), "frame", .004)
    for k in range(4):
        fy = 6.132 - k * 0.054
        c.disk(f"Fuel cock boss {k}", (ox_s - 0.064, fy, 0.036), .015, .010, "brass", 16, (1, 0, 0))
        c.box(f"Fuel cock handle {k}", (ox_s - 0.074, fy, 0.036), (.010, .034, .010), "yellow" if k == 3 else "red", .0025)
    c.placard_side("FuelCocks", ox_s - 0.064, 6.050, -0.042, .122, .034, side_x=-1.0)

    # 24V Electrical Circuit-Breaker & Fuse Box + Emergency Hydraulic Hand Wobble Pump (`AP 1578 Fig. 3 #85`)
    c.box("Circuit breaker box", (ox_s - 0.034, 5.640, 0.038), (.054, .240, .110), "black", .004)
    for row_z in (0.062, 0.014):
        for k in range(6):
            c.disk(f"Circuit breaker {row_z:.2f}_{k}", (ox_s - 0.064, 5.730 - k * 0.036, row_z),
                   .0055, .008, "alloy", 12, (1, 0, 0))
    c.box("Emergency hydraulic pump body", (ox_s - 0.044, 5.580, -0.175), (.044, .092, .044), "alloy", .005)
    c.rod("Emergency pump lever", (ox_s - 0.044, 5.580, -0.155), (ox_s - 0.056, 5.545, -0.045), .0058, "steel", 12)
    c.knob_sculpted("Emergency pump knob", ox_s - 0.056, 5.543, -0.038, .0092, .0092, .0125, "yellow")


# ---------------------------------------------------------------------------
# 5. Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: WellingtonShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]
    rings = []
    for yf in (5.25, 5.58, 5.92, 6.26, 6.60):
        ox_hi = hull_outer_x(yf, SILL_Z - 0.01, hull_bvh, skin_bvh) - 0.040
        ox_lo = hull_outer_x(yf, FLOOR_Z + 0.03, hull_bvh, skin_bvh) - 0.040
        rings.append([
            (ox_hi, yf, SILL_Z - 0.01), (ox_lo, yf, FLOOR_Z + 0.03),
            (-ox_lo, yf, FLOOR_Z + 0.03), (-ox_hi, yf, SILL_Z - 0.01),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.canted_plate("CabinShadowPanel", [
        (-0.48, -0.02), (0.48, -0.02), (0.42, 0.25), (0.27, 0.27), (0.115, 0.285), (-0.115, 0.285), (-0.27, 0.27), (-0.42, 0.25),
    ], -0.010, 0.010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.66, 0.22), (-0.66, FLOOR_Z), (0.66, FLOOR_Z), (0.66, 0.22),
        (0.42, 0.67), (-0.42, 0.67),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="wellington_bx_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "wellington_bx_cockpit_atlas.png")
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
            for key in ("crinkle", "green", "frame", "primer", "alloy", "leather", "rubber")
        }

        c = WellingtonShowcaseCockpit(atlas_path, surface_maps)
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
        generate_wellington_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/wellington-bx/model/wellington-bx_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/wellington-bx/model/wellington-bx_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
