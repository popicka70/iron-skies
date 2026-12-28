"""Build the showcase North American B-25J Mitchell / RAF Mitchell Mk III flight-deck cockpit.

Fitted directly to `b25j_lod0.glb` exterior BVHs (`ExteriorStatic`: airframe, twin V-pane
windscreen, greenhouse canopy) so the side-by-side medium-bomber flight deck — port pilot
station (`X = -0.270 m`) & starboard co-pilot station (`X = +0.270 m`), USAAF ANA 611
Interior Green sidewalls, Zinc Chromate Yellow-Green (ANA 603) structural ribs & floor
channels, recessed matte-black crinkle instrument shroud & panel with shock-mounted 6-pack
and central paired twin Wright R-2600-29 Cyclone engine bank, dead-center N-6 / Mk VIII
reflector gunsight (`0.00 mm` lateral & vertical offset), dual North American open-top
crescent control yokes & cast rudder pedals, cantilevered Center Pedestal (twin throttle /
prop / mixture / carb-air quadrants with Vernier knobs, 3-axis trim wheels, landing gear &
flap levers, cowl-flap quadrant), port hydraulic/fuel cross-feed valves & SCR-522 VHF radio,
starboard BC-348-Q HF receiver & guarded electrical circuit-breaker panel, overhead magneto /
starter / breaker strip & magnetic compass pod, twin green-framed V-pane laminated windscreens
& sliding side windows, forward bombardier crawlway tunnel hint, and aft olive-green armoured
seat/turret bulkhead — seals cleanly with zero exterior skin penetration and zero floating
parts while preserving every live node and material contract expected by `FighterCockpit.cs`
(`Fit.Mitchell`).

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
    from mathutils import Matrix, Vector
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
# Authoritative North American B-25J Mitchell Flight-Deck Coordinates (Blender)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG.
# ---------------------------------------------------------------------------

PILOT_X = -0.270
COPILOT_X = 0.270
PILOT_EYE = (-0.270, 2.550, 1.135)
FLOOR_Z = 0.280
PANEL_Y = 3.175
BLIND_Y = 3.155
AFT_BULKHEAD_Y = 2.085
FWD_FIREWALL_Y = 3.410


# ---------------------------------------------------------------------------
# 2048x2048 Showcase B-25J Twin Wright R-2600-29 Cyclone Dial & Placard Atlas
# Calibrated 1:1 to FighterCockpit.cs Fit.Mitchell sweeps (MPH, FT, FPM, RPM,
# MAP inHg, CHT °C, Oil °C, 3-axis trim).
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "b25j"
ART_PX = 512

# Exact UsClimbMarks & ClimbAngles from FighterCockpit.cs (1000 ft/min)
US_CLIMB_MARKS = ("6", "4", "2", "1", "0", "1", "2", "4", "6")
US_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# (title, unit, marks, angles_cw_from_12, minor_divisions)
B25_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.Mitchell: Linear(mph, 0, 400, -144, 144)
    "Airspeed": ("AIR SPEED", "M.P.H.", (0, 50, 100, 150, 200, 250, 300, 350, 400),
                 tuple(-144 + 288 * i / 8 for i in range(9)), 5),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("RATE OF CLIMB", "1000 FT/MIN", US_CLIMB_MARKS, US_CLIMB_ANGLES, 2),
    "Altitude": ("ALTIMETER", "FEET x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "x1000", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("GYRO COMPASS", "USAAF", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("TURN & BANK", "AN 5820-1", (), (), 1),
    "Clock": ("ELAPSED TIME", "8 DAYS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    # FighterCockpit.cs Fit.Mitchell: Linear(rpm, 0, 3500, -135, 135) — R-2600-29
    "RpmLeft": ("TACHOMETER", "L / R  RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "RpmRight": ("TACHOMETER R", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                 tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    # FighterCockpit.cs Fit.Mitchell: Linear(map, 10, 60, -135, 135) — R-2600-29 (max 44.3 inHg)
    "BoostLeft": ("MANIFOLD PRESS", "L / R  IN. HG", (10, 20, 30, 40, 50, 60),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "BoostRight": ("MAN PRESS R", "IN. HG", (10, 20, 30, 40, 50, 60),
                   tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    # FighterCockpit.cs Fit.Mitchell: Linear(chtC, 0, 300, -135, 135)
    "CoolantLeft": ("CYL HEAD TEMP", "L / R  °C", (0, 50, 100, 150, 200, 250, 300),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "CoolantRight": ("CYL HEAD R", "°C", (0, 50, 100, 150, 200, 250, 300),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    # FighterCockpit.cs Fit.Mitchell: Linear(oilC, 0, 120, -135, 135)
    "OilTempLeft": ("OIL TEMP", "L / R  °C", (0, 20, 40, 60, 80, 100, 120),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTempRight": ("OIL TEMP R", "°C", (0, 20, 40, 60, 80, 100, 120),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilPressLeft": ("OIL PRESS", "L / R  P.S.I.", (0, 25, 50, 75, 100),
                     (-135, -67.5, 0, 67.5, 135), 5),
    "OilPressRight": ("OIL PRESS R", "P.S.I.", (0, 25, 50, 75, 100),
                      (-135, -67.5, 0, 67.5, 135), 5),
    "FuelQty": ("MAIN TANKS", "U.S. GAL", (0, 250, 500, 750, 1000),
                (-135, -67.5, 0, 67.5, 135), 5),
    # AN 01-60GE-1 Fig. 18 fuel/brake/temperature/director/flap/radio items
    "FuelFront": ("FRONT MAIN", "U.S. GAL", (0, 50, 100, 150, 200, 250),
                  (-135, -81, -27, 27, 81, 135), 5),
    "FuelRear": ("REAR MAIN", "U.S. GAL", (0, 50, 100, 150, 200, 250),
                 (-135, -81, -27, 27, 81, 135), 5),
    "FuelAux": ("AUX TANKS", "U.S. GAL", (0, 150, 300, 450, 600),
                (-135, -67.5, 0, 67.5, 135), 5),
    "FuelPressLeft": ("FUEL PRESS", "L / R  P.S.I.", (0, 5, 10, 15, 20, 25),
                      (-135, -81, -27, 27, 81, 135), 5),
    "FuelPressRight": ("FUEL PRESS R", "P.S.I.", (0, 5, 10, 15, 20, 25),
                       (-135, -81, -27, 27, 81, 135), 5),
    "BrakePress": ("BRAKE PRESS", "P.S.I.", (0, 250, 500, 750, 1000),
                   (-135, -67.5, 0, 67.5, 135), 5),
    "FreeAir": ("FREE AIR TEMP", "°C", (-40, -20, 0, 20, 40, 60),
                (-135, -81, -27, 27, 81, 135), 5),
    "CarbAir": ("CARB AIR TEMP", "°C", (-40, -20, 0, 20, 40, 60),
                (-135, -81, -27, 27, 81, 135), 5),
    "PDI": ("PILOT DIRECTOR", "L / R", ("L", "", "0", "", "R"), (-90, -45, 0, 45, 90), 2),
    "FlapPos": ("GEAR & FLAPS", "UP / DN", ("UP", "1/4", "1/2", "3/4", "DN"),
                (-135, -67.5, 0, 67.5, 135), 5),
    "SightRheostat": ("GUN SIGHT", "RHEOSTAT", (0, 2, 4, 6, 8, 10),
                      (-135, -81, -27, 27, 81, 135), 5),
    "Suction": ("SUCTION", "IN. HG", (0, 2, 4, 6, 8, 10),
                tuple(-135 + 270 * i / 5 for i in range(6)), 4),
    "Hydraulic": ("HYD PRESS", "P.S.I.", (0, 500, 1000, 1500),
                  (-135, -45, 45, 135), 5),
    "PitchTrim": ("ELEV TRIM", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AIL TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUD TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "RadioDial": ("SCR-269-G", "KC / COMPASS", (200, 400, 700, 1000, 1400, 1750),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 4),
    "RadioCompass": ("RADIO COMPASS", "AN 5730", (0, 3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33),
                     tuple(range(0, 360, 30)), 3),
}

B25_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # Airspeed 0-400 mph: green 110-275 (-65..+54), yellow 275-340 (+54..+101), red 340-400 (+101..+144)
    "Airspeed": [(-65, 54, (58, 152, 68)), (54, 101, (218, 172, 42)), (101, 144, (202, 46, 36))],
    # R-2600-29 RPM 0-3500: green 1600-2300 (-12..+42), yellow 2300-2600 (+42..+66), red 2600-3500 (+66..+135)
    "RpmLeft": [(-12, 42, (58, 152, 68)), (42, 66, (218, 172, 42)), (66, 135, (202, 46, 36))],
    "RpmRight": [(-12, 42, (58, 152, 68)), (42, 66, (218, 172, 42)), (66, 135, (202, 46, 36))],
    # R-2600-29 MAP 10-60 inHg: green 24-38 (-59..+16), yellow 38-44.3 (+16..+50), red 44.3-60 (+50..+135)
    "BoostLeft": [(-59, 16, (58, 152, 68)), (16, 50, (218, 172, 42)), (50, 135, (202, 46, 36))],
    "BoostRight": [(-59, 16, (58, 152, 68)), (16, 50, (218, 172, 42)), (50, 135, (202, 46, 36))],
    # CHT 0-300 C: green 120-230 (-27..+72), yellow 230-260 (+72..+99), red 260-300 (+99..+135)
    "CoolantLeft": [(-27, 72, (58, 152, 68)), (72, 99, (218, 172, 42)), (99, 135, (202, 46, 36))],
    "CoolantRight": [(-27, 72, (58, 152, 68)), (72, 99, (218, 172, 42)), (99, 135, (202, 46, 36))],
    # Oil Temp 0-120 C: green 40-80 (-45..+45), yellow 80-95 (+45..+79), red 95-120 (+79..+135)
    "OilTempLeft": [(-45, 45, (58, 152, 68)), (45, 79, (218, 172, 42)), (79, 135, (202, 46, 36))],
    "OilTempRight": [(-45, 45, (58, 152, 68)), (45, 79, (218, 172, 42)), (79, 135, (202, 46, 36))],
    "OilPressLeft": [(-135, -54, (202, 46, 36)), (27, 108, (58, 152, 68))],
    "OilPressRight": [(-135, -54, (202, 46, 36)), (27, 108, (58, 152, 68))],
    "FuelQty": [(-135, -100, (202, 46, 36))],
    "FuelFront": [(-135, -95, (202, 46, 36))],
    "FuelRear": [(-135, -95, (202, 46, 36))],
    "FuelAux": [(-135, -100, (202, 46, 36))],
    "FuelPressLeft": [(-135, -54, (202, 46, 36)), (-5, 81, (58, 152, 68))],
    "FuelPressRight": [(-135, -54, (202, 46, 36)), (-5, 81, (58, 152, 68))],
    "BrakePress": [(-18, 63, (58, 152, 68))],
    "FreeAir": [(-45, 45, (58, 152, 68))],
    "CarbAir": [(-27, 27, (58, 152, 68))],
    "Suction": [(-34, -20, (58, 152, 68))],
    "Hydraulic": [(9, 63, (58, 152, 68))],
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
    "OilTempLeft": "AN 5795-6",
    "OilTempRight": "AN 5795-6",
    "OilPressLeft": "AN 5772-2",
    "OilPressRight": "AN 5772-2",
    "FuelQty": "AN 5772-4",
    "Suction": "AN 5771-1",
    "Hydraulic": "AN 5771-4",
    "RadioDial": "SC BC-348-Q",
}

# Authentic North American B-25J Mitchell (AN 01-60GE-1) etched placards: (line1, line2, aspect, style)
B25_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ("NORTH AMERICAN B-25J MITCHELL", "VNE 340 MPH · FLAPS 175 · GEAR 195", 7.31, "yellow"),
    "Pedestal": ("ENGINE CONTROL PEDESTAL", "THROTTLE · PROP · MIXTURE · IGNITION", 4.11, "dark"),
    "Trim": ("3-AXIS TRIM CONTROLS", "ELEVATOR · RUDDER · AILERON", 4.67, "dark"),
    "GearFlap": ("LANDING GEAR · WING FLAPS", "GEAR LEVER · FLAP LEVER · COWL FLAPS", 5.62, "dark"),
    "GearLamps": ("GEAR & NOSE WHEEL", "L · NOSE · R", 3.60, "dark"),
    "SwitchPanel": ("PILOT'S SWITCH PANEL", "BATT · GEN · PITOT · LIGHTS · DE-ICER", 3.20, "dark"),
    "GunsPanel": ("GUNS", "MASTER · NOSE · PACKAGE", 2.80, "dark"),
    "BombPanel": ("BOMB CONTROL", "SELECT · SALVO · DOORS", 3.10, "dark"),
    "CheckList": ("PILOT'S CHECK LIST", "TAKEOFF · CRUISE · LANDING", 2.60, "dark"),
    "DeviationCard": ("COMPASS DEVIATION CARD", "N  000 · E  090 · S  180 · W  270", 1.80, "light"),
    "BombLamps": ("BOMB RELEASE · DOORS", "RELEASE · DOORS OPEN", 4.40, "red"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(B25_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(B25_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_b25j_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase North American B-25J Twin R-2600-29 dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 22))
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
        "Direction", "Compass", "TurnBank", "Clock",
        "RpmLeft", "RpmRight", "BoostLeft", "BoostRight",
    }

    for idx, (name, spec) in enumerate(B25_DIALS.items()):
        rng = random.Random(idx * 191 + 2525)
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
                if name == "RadioDial":
                    tpx[xx, yy] = (max(14, v + 6), max(18, v + 10), max(12, v - 2))
                else:
                    tpx[xx, yy] = (max(12, v), max(13, v + 1), max(12, v))

        draw = ImageDraw.Draw(tile)
        if name in luminous_dials:
            ink = (236, 240, 200)
            muted = (172, 176, 148)
        else:
            ink = (228, 228, 212)
            muted = (164, 166, 152)

        label, unit, marks, angles, divisions = spec
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 52), width=2)

        for a0, a1, col in B25_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                if name == "RadioDial":
                    fsize, rad_txt = 20, 150
                elif len(marks) >= 9:
                    fsize, rad_txt = 24, 152
                elif len(marks) >= 8:
                    fsize, rad_txt = 28, 152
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
            y_lbl = 196 if name in {"PitchTrim", "RollTrim", "YawTrim"} else 186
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
            for tx in (c - 72, c, c + 72):
                draw.rectangle((tx - 7, 68, tx + 7, 102), fill=ink)
            draw.text((c - 116, 122), "L", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c + 116, 122), "R", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c, 180), "TURN & BANK", font=fonts[24], fill=ink, anchor="mm")
            draw.arc((100, 220, 412, 362), 34, 146, fill=(44, 48, 44), width=36)
            draw.arc((108, 228, 404, 354), 36, 144, fill=(148, 154, 140), width=24)
            for cx_l in (c - 22, c + 22):
                draw.line((cx_l, 326, cx_l, 364), fill=(24, 24, 22), width=5)
            draw.line((c, c + 18, c, 94), fill=ink, width=10)
            draw.ellipse((c - 20, c - 20, c + 20, c + 20), fill=(36, 38, 36), outline=ink, width=4)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 54, c - 26, c + 146, c + 26), radius=8,
                                   fill=(28, 32, 30), outline=muted, width=3)
            draw.text((c + 100, c), "29.92", font=fonts[20], fill=ink, anchor="mm")

        elif name == "RadioDial":
            draw.ellipse((c - 170, c - 170, c + 170, c + 170), outline=(196, 174, 78), width=4)
            draw.ellipse((c - 115, c - 115, c + 115, c + 115), outline=(112, 138, 96), width=3)
            for deg in range(-135, 136, 15):
                draw.line((dial_pt(deg, 170), dial_pt(deg, 150)), fill=(224, 198, 98), width=3)
            draw.line((c, 58, c, 240), fill=(214, 58, 42), width=5)
            draw.ellipse((c - 24, c - 24, c + 24, c + 24), fill=(42, 46, 44), outline=ink, width=3)

        elif name == "PDI":
            draw.line((c - 118, c, c + 118, c), fill=muted, width=4)
            draw.line((c, c - 118, c, c + 118), fill=muted, width=4)
            draw.polygon([(c - 132, c), (c - 98, c - 14), (c - 98, c + 14)], fill=ink)
            draw.polygon([(c + 132, c), (c + 98, c - 14), (c + 98, c + 14)], fill=ink)
            draw.ellipse((c - 12, c - 12, c + 12, c + 12), fill=(228, 178, 52))

        elif name in {"OilPressLeft", "OilPressRight", "FuelFront", "FuelRear", "FuelAux",
                      "FuelPressLeft", "FuelPressRight", "BrakePress", "FreeAir", "CarbAir",
                      "Suction", "Hydraulic", "Clock", "SightRheostat", "RadioCompass"}:
            if name == "Clock":
                draw.text((c, 168), "USAAF", font=fonts[20], fill=muted, anchor="mm")
                draw.ellipse((c - 48, c + 44, c + 48, c + 140), outline=muted, width=3)
                draw.line((c, c + 92, c + 20, c + 68), fill=ink, width=4)
                for ang_c, rad_c, wid_c in ((302.0, 124, 10), (58.0, 174, 7)):
                    x1, y1 = dial_pt(ang_c, rad_c)
                    x0, y0 = dial_pt(ang_c + 180, 26)
                    draw.line((x0, y0, x1, y1), fill=ink, width=wid_c)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)
            elif name == "RadioCompass":
                draw.ellipse((c - 110, c - 110, c + 110, c + 110), outline=muted, width=2)
                px1, py1 = dial_pt(12.0, 182)
                px0, py0 = dial_pt(192.0, 48)
                draw.line((px0, py0, px1, py1), fill=(236, 232, 198), width=8)
                draw.polygon([dial_pt(12.0, 190), dial_pt(7.0, 152), dial_pt(17.0, 152)], fill=(236, 232, 198))
                draw.ellipse((c - 16, c - 16, c + 16, c + 16), fill=(36, 38, 36), outline=ink, width=3)
            else:
                ang_park = {
                    "OilPressLeft": 56.0, "OilPressRight": 58.0,
                    "FuelFront": 70.0, "FuelRear": 72.0, "FuelAux": 78.0,
                    "FuelPressLeft": 26.0, "FuelPressRight": 28.0, "BrakePress": 42.0,
                    "FreeAir": 0.0, "CarbAir": -6.0, "Suction": -27.0, "Hydraulic": 45.0,
                    "SightRheostat": 18.0,
                }[name]
                if name in {"OilPressLeft", "FuelPressLeft"}:
                    px1, py1 = dial_pt(ang_park - 8.0, 174)
                    px0, py0 = dial_pt(ang_park + 172.0, 36)
                    draw.line((px0, py0, px1, py1), fill=ink, width=8)
                    rx1, ry1 = dial_pt(ang_park + 6.0, 154)
                    rx0, ry0 = dial_pt(ang_park + 186.0, 30)
                    draw.line((rx0, ry0, rx1, ry1), fill=muted, width=6)
                else:
                    px1, py1 = dial_pt(ang_park, 174)
                    px0, py0 = dial_pt(ang_park + 180, 36)
                    draw.line((px0, py0, px1, py1), fill=ink, width=8)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip


    for name, (l1, l2, aspect, style) in B25_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (24, 26, 24),
            "red": (96, 28, 24),
            "yellow": (152, 122, 32),
            "blue": (30, 64, 94),
            "light": (214, 206, 184),
        }
        fg_map = {
            "dark": ((236, 234, 214), (186, 188, 176), (154, 156, 148)),
            "red": ((248, 242, 230), (228, 212, 200), (206, 190, 178)),
            "yellow": ((20, 22, 20), (38, 36, 24), (52, 46, 28)),
            "blue": ((238, 242, 246), (194, 214, 230), (168, 194, 214)),
            "light": ((26, 28, 24), (52, 54, 48), (82, 82, 74)),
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
    """Synthesize seamless 512x512 procedural USAAF ANA 611 Interior Green, Zinc Chromate Yellow-Green,
    matte black crinkle, Dull Dark Green frame, brushed aluminum/steel, dark leather, and ribbed rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19440625)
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

    # 1. USAAF Matte Black Crinkle Instrument Shroud/Panel (#202221)
    crinkle_h = 0.56 * _tile_noise(168) + 0.32 * _tile_noise(96) + 0.18 * _tile_noise(32)
    crinkle_alb = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_alb[..., 0] = np.clip(32 + crinkle_h * 20, 16, 56)
    crinkle_alb[..., 1] = np.clip(34 + crinkle_h * 20, 18, 58)
    crinkle_alb[..., 2] = np.clip(33 + crinkle_h * 20, 18, 56)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.4)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(178 + crinkle_h * 30, 134, 228)
    crinkle_orm[..., 2] = 16

    # 2. USAAF ANA 611 Interior Green matte paint (#54693e)
    grain_x = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    ig_h = 0.28 * grain_x + 0.42 * _tile_noise(64) + 0.30 * _tile_noise(16)
    ig_alb = np.zeros((n, n, 3), dtype=np.uint8)
    ig_alb[..., 0] = np.clip(84 + ig_h * 20, 56, 116)
    ig_alb[..., 1] = np.clip(105 + ig_h * 24, 72, 138)
    ig_alb[..., 2] = np.clip(62 + ig_h * 16, 42, 90)
    ig_nrm = _height_to_normal(ig_h, 1.25)
    ig_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ig_orm[..., 0] = 255
    ig_orm[..., 1] = np.clip(154 + ig_h * 28, 116, 200)
    ig_orm[..., 2] = 36

    # 3. USAAF Dull Dark Green (ANA 606) windscreen & greenhouse framing (#3b4e32)
    ddg_h = 0.25 * _tile_noise(96) + 0.45 * _tile_noise(28) + 0.30 * _tile_noise(12)
    ddg_alb = np.zeros((n, n, 3), dtype=np.uint8)
    ddg_alb[..., 0] = np.clip(59 + ddg_h * 18, 38, 86)
    ddg_alb[..., 1] = np.clip(78 + ddg_h * 20, 52, 106)
    ddg_alb[..., 2] = np.clip(50 + ddg_h * 14, 34, 74)
    ddg_nrm = _height_to_normal(ddg_h, 1.15)
    ddg_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ddg_orm[..., 0] = 255
    ddg_orm[..., 1] = np.clip(124 + ddg_h * 26, 90, 170)
    ddg_orm[..., 2] = 58

    # 4. Muted Zinc Chromate primer (olive-tinted ANA 603/611 blend, not neon lemon)
    zc_h = 0.35 * _tile_noise(72) + 0.40 * _tile_noise(24) + 0.25 * _tile_noise(10)
    zc_alb = np.zeros((n, n, 3), dtype=np.uint8)
    zc_alb[..., 0] = np.clip(102 + zc_h * 18, 72, 134)
    zc_alb[..., 1] = np.clip(114 + zc_h * 18, 82, 146)
    zc_alb[..., 2] = np.clip(56 + zc_h * 12, 38, 80)
    zc_nrm = _height_to_normal(zc_h, 1.25)
    zc_orm = np.zeros((n, n, 3), dtype=np.uint8)
    zc_orm[..., 0] = 255
    zc_orm[..., 1] = np.clip(158 + zc_h * 24, 122, 198)
    zc_orm[..., 2] = 32

    # 4b. Diamond-quilted olive-drab acoustic sidewall blanket (#47523a matte)
    xx, _ = np.mgrid[0:n, 0:n]
    d1 = np.abs(np.sin((xx + yy) * (math.tau * 5.0 / n))) ** 0.45
    d2 = np.abs(np.sin((xx - yy) * (math.tau * 5.0 / n))) ** 0.45
    quilt_seam = np.minimum(d1, d2).astype(np.float32)
    quilt_h = 0.72 * (quilt_seam - 0.5) + 0.18 * _tile_noise(96) + 0.10 * _tile_noise(32)
    quilt_alb = np.zeros((n, n, 3), dtype=np.uint8)
    quilt_alb[..., 0] = np.clip(69 + quilt_h * 34, 34, 108)
    quilt_alb[..., 1] = np.clip(80 + quilt_h * 36, 42, 120)
    quilt_alb[..., 2] = np.clip(56 + quilt_h * 28, 28, 88)
    quilt_nrm = _height_to_normal(quilt_h, 5.2)
    quilt_orm = np.zeros((n, n, 3), dtype=np.uint8)
    quilt_orm[..., 0] = np.clip(200 + quilt_h * 55, 130, 255)
    quilt_orm[..., 1] = np.clip(226 - quilt_h * 14, 196, 248)
    quilt_orm[..., 2] = 0

    # 4c. Dark Bronze-Olive floor metal (#343c2a)
    flr_h = 0.40 * _tile_noise(72) + 0.35 * _tile_noise(28) + 0.25 * _tile_noise(12)
    flr_alb = np.zeros((n, n, 3), dtype=np.uint8)
    flr_alb[..., 0] = np.clip(52 + flr_h * 16, 34, 76)
    flr_alb[..., 1] = np.clip(60 + flr_h * 18, 40, 86)
    flr_alb[..., 2] = np.clip(42 + flr_h * 14, 28, 64)
    flr_nrm = _height_to_normal(flr_h, 1.3)
    flr_orm = np.zeros((n, n, 3), dtype=np.uint8)
    flr_orm[..., 0] = 255
    flr_orm[..., 1] = np.clip(154 + flr_h * 24, 118, 196)
    flr_orm[..., 2] = 44

    # 5. Brushed 24S-T Alclad Aluminium / Steel (yokes, pedals, pedestal gates, linkages)
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    alloy_h = 0.60 * streak + 0.30 * _tile_noise(128) + 0.10 * _tile_noise(24)
    alloy_alb = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_alb[..., 0] = np.clip(168 + alloy_h * 28, 120, 208)
    alloy_alb[..., 1] = np.clip(172 + alloy_h * 28, 124, 212)
    alloy_alb[..., 2] = np.clip(169 + alloy_h * 28, 120, 209)
    alloy_nrm = _height_to_normal(alloy_h, 1.45)
    alloy_orm = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_orm[..., 0] = 255
    alloy_orm[..., 1] = np.clip(82 + alloy_h * 28, 52, 128)
    alloy_orm[..., 2] = 218

    # 6. Dark Pebbled Leather (seat cushions, headrests, glare-shield crash brow)
    leather_h = 0.55 * _tile_noise(128) + 0.30 * _tile_noise(48) + 0.15 * _tile_noise(16)
    leather_alb = np.zeros((n, n, 3), dtype=np.uint8)
    leather_alb[..., 0] = np.clip(50 + leather_h * 18, 28, 76)
    leather_alb[..., 1] = np.clip(36 + leather_h * 14, 18, 58)
    leather_alb[..., 2] = np.clip(27 + leather_h * 12, 14, 46)
    leather_nrm = _height_to_normal(leather_h, 2.5)
    leather_orm = np.zeros((n, n, 3), dtype=np.uint8)
    leather_orm[..., 0] = 255
    leather_orm[..., 1] = np.clip(182 + leather_h * 28, 142, 224)
    leather_orm[..., 2] = 6

    # 7. Ribbed Vulcanized Dark Rubber (floor mat, yoke bellows boots, seals, oxygen hoses)
    rib = 0.40 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.40 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_alb = np.zeros((n, n, 3), dtype=np.uint8)
    rub_alb[..., 0] = np.clip(30 + rub_h * 11, 16, 48)
    rub_alb[..., 1] = np.clip(32 + rub_h * 11, 18, 50)
    rub_alb[..., 2] = np.clip(31 + rub_h * 11, 18, 49)
    rub_nrm = _height_to_normal(rub_h, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(210 - rub_h * 20, 174, 242)
    rub_orm[..., 2] = 6

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_alb, crinkle_nrm, crinkle_orm),
        ("green", ig_alb, ig_nrm, ig_orm),
        ("frame", ddg_alb, ddg_nrm, ddg_orm),
        ("zinc", zc_alb, zc_nrm, zc_orm),
        ("quilt", quilt_alb, quilt_nrm, quilt_orm),
        ("floor", flr_alb, flr_nrm, flr_orm),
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
# Exterior LOD0 BVH & Stepped 5x7 Greenhouse Extraction (`ExteriorStatic`)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import b25j_lod0.glb once to extract airframe, glass, and full hull BVHs + 5x7 greenhouse grid."""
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

    # Extract 5x7 stepped greenhouse vertex grid directly from ExteriorStatic (glass + frame verts)
    gf_indices = {
        mats.index(m) for m in ("glass", "frame") if m in mats
    }
    gf_verts: list[Vector] = []
    for p in obj.data.polygons:
        if p.material_index not in gf_indices:
            continue
        for vi in p.vertices:
            v = wverts[vi]
            if 2.00 <= v.y <= 3.55 and v.z >= 0.96:
                gf_verts.append(v)

    targets = [
        [(+0.626, 3.060, 0.995), (+0.548, 3.205, 1.005), (+0.395, 3.330, 1.015),
         (0.000, 3.450, 1.040),
         (-0.395, 3.330, 1.015), (-0.548, 3.205, 1.005), (-0.626, 3.060, 0.995)],
        [(+0.630, 3.040, 0.995), (+0.575, 3.040, 1.385), (+0.365, 3.120, 1.418),
         (0.000, 3.190, 1.440),
         (-0.365, 3.120, 1.418), (-0.575, 3.040, 1.385), (-0.630, 3.040, 0.995)],
        [(+0.635, 2.720, 0.995), (+0.575, 2.720, 1.385), (+0.335, 2.720, 1.425),
         (0.000, 2.720, 1.445),
         (-0.335, 2.720, 1.425), (-0.575, 2.720, 1.385), (-0.635, 2.720, 0.995)],
        [(+0.640, 2.380, 0.995), (+0.575, 2.380, 1.385), (+0.335, 2.380, 1.425),
         (0.000, 2.380, 1.442),
         (-0.335, 2.380, 1.425), (-0.575, 2.380, 1.385), (-0.640, 2.380, 0.995)],
        [(+0.634, 2.060, 0.995), (+0.560, 2.060, 1.382), (+0.330, 2.060, 1.418),
         (0.000, 2.060, 1.430),
         (-0.330, 2.060, 1.418), (-0.560, 2.060, 1.382), (-0.634, 2.060, 0.995)],
    ]
    deck_grid: list[list[tuple[float, float, float]]] = []
    for r_i, t_row in enumerate(targets):
        row = []
        for c_i, t_pt in enumerate(t_row):
            tv = Vector(t_pt)
            best = min(gf_verts, key=lambda v: (v - tv).length_squared)
            if (best - tv).length > 0.045:
                raise RuntimeError(f"ExteriorStatic grid vertex missing near ({r_i},{c_i}) {t_pt}, nearest={tuple(best)}")
            row.append((float(best.x), float(best.y), float(best.z)))
        # Enforce clean left/right symmetry from exterior sample
        sym = [None] * 7
        for j in range(3):
            a, b = row[j], row[6 - j]
            sx = 0.5 * (abs(a[0]) + abs(b[0]))
            sy = 0.5 * (a[1] + b[1])
            sz = 0.5 * (a[2] + b[2])
            sym[j] = (sx, sy, sz)
            sym[6 - j] = (-sx, sy, sz)
        sym[3] = (0.0, row[3][1], row[3][2])
        deck_grid.append(sym)

    return {
        "air_bvh": bvh_for({"airframe"}),
        "glass_bvh": bvh_for({"glass"}),
        "hull_bvh": bvh_for(None),
        "deck_grid": deck_grid,
    }


def fuselage_outer_x(y: float, z: float, bvh: BVHTree, default_x: float = 0.60) -> float:
    """Measure exact exterior half-width of ExteriorStatic at (y, z) by casting inward from X=+1.02."""
    y_q = max(2.05, min(3.55, y))
    hit2, _, _, _ = bvh.ray_cast(Vector((1.02, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.01)
    if hit2 is not None and 0.04 < abs(hit2.x) < 0.92:
        return abs(hit2.x)
    hit, _, _, _ = bvh.ray_cast(Vector((0.02, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.00)
    if hit is not None and 0.04 < abs(hit.x) < 0.92:
        return abs(hit.x)
    return default_x


def fuselage_top_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    """Measure exact exterior hull/greenhouse top Z at (x, y)."""
    y_q = max(2.05, min(3.55, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 2.2)), Vector((0.0, 0.0, -1.0)), 2.5)
    if hit is not None and hit.z > 0.30:
        return float(hit.z)
    return 1.02


def canopy_sill_at(y: float, deck_grid: list[list[tuple[float, float, float]]]) -> tuple[float, float]:
    """Interpolate exterior flight-deck window sill (x > 0, z) along deck_grid[r][0]."""
    pts = [(r[0][1], abs(r[0][0]), r[0][2]) for r in deck_grid]
    if y >= pts[0][0]:
        return pts[0][1], pts[0][2]
    if y <= pts[-1][0]:
        return pts[-1][1], pts[-1][2]
    for (y0, x0, z0), (y1, x1, z1) in zip(pts, pts[1:]):
        if y0 >= y >= y1:
            t = (y0 - y) / max(1e-6, y0 - y1)
            return x0 * (1.0 - t) + x1 * t, z0 * (1.0 - t) + z1 * t
    return 0.630, 0.995


def _clamp_inside_skin(
    x: float,
    y: float,
    z: float,
    air_bvh: BVHTree,
    hull_bvh: BVHTree | None = None,
    margin: float = 0.018,
) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = fuselage_outer_x(y, z, air_bvh)
    if hull_bvh is not None:
        ox = min(ox, fuselage_outer_x(y, z, hull_bvh))
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase North American B-25J Mitchell Cockpit Builder Context
# ---------------------------------------------------------------------------


class MitchellShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.animated_specs: list[tuple[str, list, tuple[float, float, float], tuple[float, float, float] | None]] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        green_alb, green_nrm, green_orm = surface_maps["green"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        zinc_alb, zinc_nrm, zinc_orm = surface_maps["zinc"]
        quilt_alb, quilt_nrm, quilt_orm = surface_maps["quilt"]
        flr_alb, flr_nrm, flr_orm = surface_maps["floor"]
        alloy_alb, alloy_nrm, alloy_orm = surface_maps["alloy"]
        leather_alb, leather_nrm, leather_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names avoid SpitfireCockpit.SetFinishes legacy overrides so Godot
        # preserves our procedural USAAF ANA 611 / Zinc Chromate / crinkle / alloy / leather / rubber PBR maps,
        # while matching cockpit_geometry.toml globs (*Frame*, *Crackle*, *Blind*).
        panel_mat = image_material("B25PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("B25BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        subpanel_mat = image_material("B25SubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        green_mat = image_material("B25InteriorGreenTub", green_alb, green_nrm, uv_scale=2.4, orm_path=green_orm)
        frame_mat = image_material("B25DullGreenFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        zinc_mat = image_material("B25ZincChromate", zinc_alb, zinc_nrm, uv_scale=2.8, orm_path=zinc_orm)
        quilt_mat = image_material("B25QuiltedBlanket", quilt_alb, quilt_nrm, uv_scale=3.4, orm_path=quilt_orm)
        floor_mat = image_material("B25FloorMetal", flr_alb, flr_nrm, uv_scale=2.4, orm_path=flr_orm)
        alloy_mat = image_material("B25BrushedAlloy", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm)
        leather_mat = image_material("B25Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("B25Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "subpanel": subpanel_mat,
            "paint": green_mat,
            "frame": frame_mat,
            "flange": material("B25FrameFlange", (.044, .060, .038), .44, .24),
            "zinc_chromate": zinc_mat,
            "quilt": quilt_mat,
            "floor": floor_mat,
            "alloy": alloy_mat,
            "steel": material("B25GunmetalSteel", (.24, .25, .24), .34, .82),
            "fastener": material("B25Fasteners", (.34, .35, .33), .36, .74),
            "black": material("B25Bakelite", (.020, .019, .018), .36, .03),
            "crawlway": material("B25CrawlwayDark", (.012, .014, .012), .85, .02),
            "ivory": material("B25YokeIvory", (.84, .82, .74), .34, .02),
            "canvas": material("B25KhakiCanvas", (.42, .38, .27), .88, .0),
            "wood": material("B25PlywoodTable", (.54, .41, .25), .62, .02),
            "brass": material("B25Brass", (.44, .28, .084), .34, .84),
            "copper": material("B25Copper", (.46, .20, .092), .38, .80),
            "oxide": material("B25OxidePrimer", (.155, .068, .044), .54, .20),
            "red": material("B25Red", (.34, .042, .030), .44, .05),
            "yellow": material("B25Yellow", (.58, .42, .055), .46, .02),
            "green": material("B25GreenLamp", (.065, .210, .088), .32, .04),
            "blue": material("B25PropBlue", (.048, .148, .340), .38, .08),
            "oxygen_blue": material("B25OxygenBlue", (.048, .095, .148), .44, .18),
            "optic": material("B25BlueOptic", (.048, .096, .155), .16, .24),
            "leather": leather_mat,
            "webbing": material("B25Webbing", (.25, .26, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("B25Needle", (.86, .84, .64), .48, .04),
            "needle_r": material("B25NeedleR", (.76, .74, .56), .48, .04),
            "armour_edge": material("B25ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("B25ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("B25SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("B25DialAtlas", atlas_path, roughness=.64, metallic=.04),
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
        spec = B25_PLACARDS.get(slot_key)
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

    def screw(self, p, r: float = .0032, axis=(0, -1, 0), mat_key: str = "fastener"):
        self.disk("Screw head", p, r, .0022, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0012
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
        self.box(f"{key} backing", (x - normal_x * .0022, y, z), (.0035, w_y + .004, h_z + .004), "steel", .0008)
        hy, hz = w_y * 0.5, h_z * 0.5
        if normal_x > 0:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(key, pts)

    def placard_console(self, key: str, x: float, y: float, z: float, len_y: float, depth_x: float, side: int):
        self.box(f"{key} backing", (x, y, z - .0022), (depth_x + .004, len_y + .004, .0035), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        if side < 0:
            pts = [(x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z), (x - hx, y - hy, z)]
        elif side > 0:
            pts = [(x - hx, y + hy, z), (x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z)]
        else:
            # Horizontal placard readable from behind (-Y looking +Y)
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
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "subpanel")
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

    def needle(self, name: str, xyz, r: float, width: float = .0015, mat_key: str = "ink"):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r),
                   (0, .93 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], mat_key)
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
        square: bool = False,
        dual_needles: tuple[str, str] | None = None,
    ):
        tile_key = tile or name
        if square:
            self.box(f"{name} flange", (x, y + .002, z), (r * 2.26, .010, r * 2.26), flange_mat, .003)
        else:
            self.box(f"{name} flange", (x, y + .003, z), (r * 2.08, .010, r * 2.08),
                     flange_mat, min(.006, r * .16))
        profile = [
            (1.11, .004), (1.11, -.005), (1.07, -.0095), (1.03, -.013),
            (0.99, -.014), (.91, -.0095), (.87, -.003),
        ]
        n = 28
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in self.circle(rr * r, y + off, n)]
        obj = self.mesh(
            f"{name} bezel",
            verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            "black",
            True,
        )
        obj.data.materials.append(self.mat["steel"])
        for poly in list(obj.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1
        self.face(f"{name} dial", (x, y - .004, z), .94 * r, tile_key)
        self.covers.append(self.face(f"{name} glass", (x, y - .0155, z), .89 * r))
        sc = .86 if square else .79
        for dx in (-sc, sc):
            for dz in (-sc, sc):
                self.screw((x + dx * r, y - .004, z + dz * r), .0019)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .79 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .012, z + r * .68), (.0022, .003, .009), "ink", .0004)
        elif action == "dual" and dual_needles is not None:
            nl, nr = dual_needles
            self.needle(nl, (x, y - .0095, z), .88 * r, .0016, "ink")
            self.needle(nr, (x, y - .0115, z), .76 * r, .0013, "needle_r")
            self.disk("Pointer boss", (x, y - .0135, z), .0036, .0024, "black", 14)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .88 * r)
            self.disk("Pointer boss", (x, y - .012, z), .0034, .0022, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "B25DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "B25DialAtlas") -> None:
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
        hull_bvh = ext["hull_bvh"]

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
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "QuarterPanes", "ArmourEdge", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                ox = fuselage_outer_x(p.y, p.z, air_bvh if p.z < 0.990 else glass_bvh, default_x=0.64)
                tz = fuselage_top_z(p.x, p.y, hull_bvh)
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
            for onm, (cnt, pmm, info) in sorted(by_obj.items(), key=lambda kv: -kv[1][1]):
                print(f"  PENETRATION {onm}: {cnt} verts, max={pmm:.2f} mm @ {info}")
        print(f"Exterior skin penetration audit: {penetrations} vertices (max={max_pen_mm:.2f} mm {worst_name})")
        if penetrations > 0:
            raise RuntimeError(f"Exterior skin penetration detected: {penetrations} verts, worst: {worst_name}")

        eye_v = Vector(PILOT_EYE)
        _, _, _, dist = hull_bvh.find_nearest(eye_v)
        print(f"Pilot eye nearest exterior hull: {dist * 1000.0:.2f} mm")

    def export(self, output: Path, ext: dict) -> None:
        self.audit_cards()
        for obj in self.covers:
            obj.data.materials[0] = self.mat["glass"]
        self.live.append(join_cockpit_meshes("GaugeGlazing", self.covers, self.group))
        bpy.context.view_layer.update()
        animated_sources: set[bpy.types.Object] = set()
        for node_name, parts, pivot, rot in self.animated_specs:
            valid = [o for o in parts if o is not None and o.name in bpy.data.objects]
            for o in valid:
                animated_sources.add(o)
                bpy.context.view_layer.objects.active = o
                for mod in list(o.modifiers):
                    bpy.ops.object.modifier_apply(modifier=mod.name)
                self._assign_cubic_uvs(o)
                o.data.transform(o.matrix_world)
                o.matrix_world = Matrix.Identity(4)
            joined = join_cockpit_meshes(node_name, valid, self.group)
            joined.data.name = node_name
            pv = Vector(pivot)
            joined.data.transform(Matrix.Translation(-pv) @ joined.matrix_world)
            joined.matrix_world = Matrix.Identity(4)
            joined.location = pv
            if rot is not None:
                joined.rotation_euler = rot
            self.live.append(joined)
        for obj in list(self.group.objects):
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if obj not in self.live and obj not in animated_sources:
                self._assign_cubic_uvs(obj)

        self.verify_against_exterior(ext)

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o not in self.live and o not in animated_sources],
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
        print(f"B-25J Mitchell cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Watertight ANA 611 / Quilted Olive-Drab Flight Deck Tub, Bulkheads,
# Crawlway, Canvas-Cushion Bomber Seats, Ivory-Horn Crescent Yokes & Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: MitchellShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    hull_bvh = ext["hull_bvh"]
    deck_grid = ext["deck_grid"]

    # Watertight curved ANA 611 Interior Green flight-deck tub (Y = 2.085 .. 3.405).
    ys = [AFT_BULKHEAD_Y + i * (FWD_FIREWALL_Y - 0.005 - AFT_BULKHEAD_Y) / 24 for i in range(25)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        _, sill_z = canopy_sill_at(y, deck_grid)
        z_hi = sill_z - 0.008
        z_levels = [
            FLOOR_Z - 0.025,
            FLOOR_Z + 0.06,
            0.46,
            0.60,
            min(0.76, z_hi - 0.06),
            z_hi,
        ]
        inset = 0.028
        pts = [(0.0, y, FLOOR_Z - 0.032)]
        for z in z_levels:
            ox = min(fuselage_outer_x(y, z, air_bvh), fuselage_outer_x(y, z, hull_bvh))
            x_lim = max(0.32, ox - inset)
            tz = fuselage_top_z(x_lim, y, hull_bvh)
            z_c = min(z, tz - 0.022)
            pts.append(_clamp_inside_skin(x_lim, y, z_c, air_bvh, hull_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Flight deck cockpit tub shell", rings, "paint", thickness=0.006, smooth=True)

    # Diamond-quilted olive-drab acoustic sidewall blankets (nm_b25b_cockpit_040/041.jpg)
    q_ys = [2.095 + i * (3.165 - 2.095) / 14 for i in range(15)]
    for side, sfx in ((-1, "Port"), (1, "Starboard")):
        q_rings = []
        for qy in q_ys:
            _, sz = canopy_sill_at(qy, deck_grid)
            z_top_q = sz - 0.018
            q_zs = [0.35, 0.50, 0.66, 0.82, z_top_q]
            col = []
            for qz in q_zs:
                pt = _clamp_inside_skin(side * 0.72, qy, qz, air_bvh, hull_bvh, margin=0.028)
                col.append(pt)
            if side < 0:
                col.reverse()
            q_rings.append(col)
        c.skin(f"{sfx} quilted sidewall blanket", q_rings, "quilt", thickness=0.004, smooth=True)

    # Forward Nose Bulkhead (Y = 3.390, strictly forward of PANEL_Y = 3.175!) with central crawlway
    # Spans cleanly out to the lower/mid tub walls (inset=0.026) and down to the tub bottom (FLOOR_Z-0.034)
    # while keeping upper crown inset safely inside the sloping nose glazing (zero skin penetration).
    fwd_y = FWD_FIREWALL_Y - 0.010
    _, fwd_sill_z = canopy_sill_at(fwd_y, deck_grid)
    fwd_hi = min(fwd_sill_z - 0.055, fuselage_top_z(0.16, fwd_y + 0.015, hull_bvh) - 0.032)
    fwd_zs = (FLOOR_Z - 0.034, 0.460, 0.620, 0.780, 0.880, fwd_hi)
    fwd_xs = [
        max(0.18, min(fuselage_outer_x(fwd_y + 0.015, z, air_bvh),
                      fuselage_outer_x(fwd_y + 0.015, z, hull_bvh)) - (0.026 if z <= 0.65 else 0.036))
        for z in fwd_zs
    ]
    for side in (-1, 1):
        outer = [(side * x, z) for x, z in zip(fwd_xs, fwd_zs)]
        if side > 0:
            pts_c = [(0.140, fwd_zs[0])] + outer + [(0.140, fwd_zs[-1])]
        else:
            pts_c = list(reversed(outer)) + [(-0.140, fwd_zs[0]), (-0.140, fwd_zs[-1])]
        c.plate(f"Forward firewall cheek {'R' if side > 0 else 'L'}", pts_c, fwd_y, .012, "frame", .003)
    c.plate("Crawlway upper bulkhead header", [
        (-0.155, 0.555), (0.155, 0.555), (0.155, fwd_hi), (-0.155, fwd_hi),
    ], fwd_y, .014, "paint", .003)
    c.box("Bombardier crawlway recess", (0.0, fwd_y - 0.008, 0.425), (.284, .022, .265), "crawlway", .002)
    c.box("Crawlway frame top", (0.0, fwd_y - 0.022, 0.555), (.308, .028, .020), "zinc_chromate", .003)
    c.box("Crawlway padded head bumper", (0.0, fwd_y - 0.032, 0.555), (.270, .020, .024), "leather", .008, smooth=True)
    for side in (-1, 1):
        c.box("Crawlway frame upright", (side * 0.146, fwd_y - 0.022, 0.422), (.020, .028, .275), "zinc_chromate", .003)
    c.box("Crawlway floor mat", (0.0, 3.280, FLOOR_Z + 0.010), (.260, .240, .008), "rubber", .002)

    # Aft Olive-Green Armoured Seat / Dorsal Turret Bulkhead at Y = AFT_BULKHEAD_Y (2.085)
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.02, 0.48, 0.72, 0.96, 1.16, 1.32, 1.385, 1.400)
    aft_sb = [
        (max(0.14, min(fuselage_outer_x(y_aft, z, air_bvh), fuselage_outer_x(y_aft, z, hull_bvh)) - 0.028), z)
        for z in aft_zs
    ]
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft turret bulkhead", lip_aft, y_aft, .022, "paint", .004)
    c.box("Aft turret access hatch", (0.0, y_aft + .026, 0.660), (.310, .022, .680), "zinc_chromate", .006)
    c.box("Aft turret hatch recess", (0.0, y_aft + .036, 0.660), (.265, .012, .625), "crawlway", .003)
    c.rod("Aft turret grab handle", (-0.115, y_aft + .046, 0.920), (0.115, y_aft + .046, 0.920), .007, "steel", 12)
    for bx in (-0.50, -0.34, -0.17, 0.17, 0.34, 0.50):
        ox_t = min(fuselage_outer_x(y_aft, 1.05, air_bvh), fuselage_outer_x(y_aft, 1.05, hull_bvh)) - 0.032
        if abs(bx) < ox_t:
            c.box("Aft bulkhead stiffener", (bx, y_aft + .026, 0.680), (.022, .018, .740), "zinc_chromate", .002)

    # Heavy USAAF Olive-Green Armoured Seat-Back Plates behind BOTH Pilot & Co-Pilot (Y = 2.220)
    arm_y = 2.220
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.plate(f"{sfx} back armour plate", [
            (sx_seat - 0.180, FLOOR_Z + 0.05), (sx_seat + 0.180, FLOOR_Z + 0.05),
            (sx_seat + 0.180, 0.980), (sx_seat + 0.145, 1.155),
            (sx_seat - 0.145, 1.155), (sx_seat - 0.180, 0.980),
        ], arm_y, .018, "frame", .005)
        for dx in (-0.130, 0.130):
            c.rod(f"{sfx} armour upper strut", (sx_seat + dx, arm_y, 0.960),
                  (sx_seat + dx, y_aft + 0.022, 0.960), .011, "frame", 12)
            c.rod(f"{sfx} armour lower strut", (sx_seat + dx, arm_y, 0.560),
                  (sx_seat + dx, y_aft + 0.022, 0.560), .011, "frame", 12)
        for bx, bz in ((sx_seat - 0.105, 1.115), (sx_seat + 0.105, 1.115),
                       (sx_seat - 0.125, 0.935), (sx_seat + 0.125, 0.935)):
            c.disk(f"{sfx} armour bolt", (bx, arm_y + .020, bz), .0058, .006, "alloy", 6, (0, 1, 0))
        c.box(f"{sfx} leather headrest", (sx_seat, arm_y + .046, 1.110), (.172, .054, .096),
              "leather", .020, smooth=True)

    # Forward Anti-Glare Coaming Deck (Y = PANEL_Y .. 3.38, strictly below exterior V-windscreen arch!)
    cowl_ys = [PANEL_Y + 0.005, 3.24, 3.30, 3.35, 3.39]
    cowl_rings = []
    n_cx = 15
    for cy in cowl_ys:
        t = (cy - (PANEL_Y + 0.005)) / (3.39 - (PANEL_Y + 0.005))
        sx_g, _ = canopy_sill_at(cy, deck_grid)
        ox_g = min(sx_g, fuselage_outer_x(cy, 0.98, air_bvh)) - 0.024
        x_lim = min(0.555, ox_g)
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * x_lim
            tz = fuselage_top_z(x, cy, hull_bvh)
            # Continuous semi-elliptical arched panel brow falling smoothly to nose top ahead
            z_arch = 1.072 - 0.105 * (u * u)
            z_fwd = 1.015 - 0.045 * (u * u)
            z_target = z_arch * (1.0 - t) + z_fwd * t
            z_p = min(z_target, tz - 0.022)
            row.append((x, cy, z_p))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)

    # Muted structural cable looms & horizontal sill stringer rails under quilted blankets
    for side in (-1, 1):
        for z_str, mkey, rad in ((0.915, "frame", .0085), (0.695, "frame", .0065), (0.455, "rubber", .0060)):
            str_pts = []
            for yf in (2.10, 2.38, 2.66, 2.94, 3.16):
                ox = min(fuselage_outer_x(yf, z_str, air_bvh), fuselage_outer_x(yf, z_str, hull_bvh))
                str_pts.append(_clamp_inside_skin(side * max(0.42, ox - 0.028), yf, z_str, air_bvh, hull_bvh, margin=0.026))
            c.tube(f"Sidewall sill rail {'R' if side > 0 else 'L'}", str_pts, rad, mkey, 3)

    # Dark Bronze-Olive Flight-Deck Floorboard (FLOOR_Z = 0.280)
    floor_rings = []
    n_fy, n_fx = 16, 15
    for iy in range(n_fy):
        yf = AFT_BULKHEAD_Y + 0.01 + (FWD_FIREWALL_Y - 0.02 - AFT_BULKHEAD_Y) * iy / (n_fy - 1)
        ox = fuselage_outer_x(yf, FLOOR_Z, air_bvh)
        w = max(0.52, ox - 0.026)
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.004 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("Dark olive floor pan", floor_rings, "floor", thickness=0.014, smooth=False)
    for x_rib in (-0.48, -0.32, -0.15, 0.15, 0.32, 0.48):
        c.box("Floor stiffener channel", (x_rib, 2.74, FLOOR_Z + .006), (.020, 1.24, .016), "frame", 0.0)

    # Ribbed Rubber Heel Mats under BOTH Pilot & Co-Pilot Rudder Pedals
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.box(f"{sfx} rubber heel mat", (sx_seat, 3.10, FLOOR_Z + .012), (.290, .340, .008), "rubber", .002)
        for j in range(10):
            c.box(f"{sfx} heel mat rib", (sx_seat, 2.95 + j * .032, FLOOR_Z + .018),
                  (.270, .010, .006), "rubber", .0015)

    # Side-by-Side Bomber Bucket Seats (Khaki canvas cushions per AN 01-60GE-1 Fig. 3/4 & Webbing Harnesses)
    _build_bomber_seat(c, PILOT_X, 2.430, FLOOR_Z, 0.365, 0.510, "Pilot")
    _build_bomber_seat(c, COPILOT_X, 2.430, FLOOR_Z, 0.365, 0.510, "Copilot")

    # Dual Cast Aluminum North American Rudder Pedals (Pilot L/R animated, Co-Pilot static)
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        for s, psfx in ((-1, "Left"), (1, "Right")):
            px = sx_seat + s * 0.115
            p_before = set(c.group.objects)
            c.rod(f"{sfx} rudder pedal tube", (px, 3.33, FLOOR_Z + 0.012),
                  (px, 3.245, FLOOR_Z + 0.140), .011, "steel", 14)
            c.rod(f"{sfx} toe brake cylinder", (px + s * 0.020, 3.33, FLOOR_Z + 0.012),
                  (px + s * 0.020, 3.240, FLOOR_Z + 0.150), .012, "brass", 14)
            c.plate(f"{sfx} cast rudder pedal", [
                (px - 0.044, FLOOR_Z + 0.100), (px + 0.044, FLOOR_Z + 0.100),
                (px + 0.048, FLOOR_Z + 0.138), (px + 0.038, FLOOR_Z + 0.228),
                (px - 0.038, FLOOR_Z + 0.228), (px - 0.048, FLOOR_Z + 0.138),
            ], 3.235, .016, "alloy", .004)
            for i in range(5):
                c.box(f"{sfx} pedal tread rib", (px, 3.232, FLOOR_Z + 0.118 + i * .020),
                      (.068, .012, .005), "frame", .0015)
            if sfx == "Pilot":
                c.animated_specs.append((f"RudderPedal{psfx}", [o for o in c.group.objects if o not in p_before],
                                         (px, 3.245, FLOOR_Z + 0.160), None))

    # Dual North American B-25J Yokes (Tall khaki canvas boots, black column, ivory horns)
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        _build_north_american_yoke(c, sx_seat, 2.950, FLOOR_Z, sfx)


def _build_bomber_seat(
    c: MitchellShowcaseCockpit,
    x: float,
    y: float,
    floor: float,
    width: float,
    back_height: float,
    sfx: str,
) -> None:
    for s in (-1, 1):
        xx = x + s * width * 0.31
        c.box(f"{sfx} seat rail", (xx, y, floor + 0.018), (.036, .40, .034), "steel", .004)
        c.box(f"{sfx} seat pedestal", (xx, y - 0.026, floor + 0.070), (.044, .22, .100), "frame", .007)
    c.box(f"{sfx} seat pan", (x, y, floor + 0.134), (width, .320, .052), "paint", .016)
    c.box(f"{sfx} seat cushion", (x, y + 0.010, floor + 0.172), (width * 0.88, .280, .048),
          "canvas", .018, smooth=True)
    for s in (-1, 1):
        c.box(f"{sfx} seat bolster", (x + s * width * 0.44, y - 0.005, floor + 0.186),
              (.034, .280, .086), "frame", .012)
        c.box(f"{sfx} seat armrest", (x + s * width * 0.45, y - 0.010, floor + 0.304),
              (.042, .220, .036), "leather", .012, smooth=True)
        c.box(f"{sfx} armrest bracket", (x + s * width * 0.445, y - 0.010, floor + 0.248),
              (.026, .190, .086), "frame", .004)
    c.box(f"{sfx} seat backrest", (x, y - 0.145, floor + 0.150 + back_height * 0.5),
          (width, .042, back_height), "paint", .014, (0.12, 0, 0))
    c.box(f"{sfx} seat back pad", (x, y - 0.115, floor + 0.160 + back_height * 0.5),
          (width * 0.86, .042, back_height * 0.88), "canvas", .018, (0.12, 0, 0), smooth=True)
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin(f"{sfx} shoulder harness", [[(u - .021, yy, zz), (u + .021, yy, zz)] for yy, zz in (
            (y - 0.150, floor + 0.148 + back_height),
            (y - 0.105, floor + 0.144 + back_height),
            (y - 0.095, floor + 0.142 + back_height * 0.68),
            (y - 0.085, floor + 0.140 + back_height * 0.36),
            (y + 0.036, floor + 0.194),
            (y + 0.104, floor + 0.194),
        )], "webbing", .003)
        c.box(f"{sfx} harness adjuster", (u, y - 0.088, floor + 0.140 + back_height * 0.36),
              (.046, .034, .026), "steel", 0.0)
    c.skin(f"{sfx} lap harness", [[(xx, y - 0.014, zz), (xx, y + 0.028, zz)] for xx, zz in (
        (x - width * 0.46, floor + 0.142),
        (x - width * 0.38, floor + 0.192),
        (x + width * 0.38, floor + 0.192),
        (x + width * 0.46, floor + 0.142),
    )], "webbing", .003)
    c.disk(f"{sfx} harness buckle", (x, y + 0.010, floor + 0.194), .026, .016, "steel", 20, (0, 0, 1))


def _build_north_american_yoke(
    c: MitchellShowcaseCockpit,
    yx: float,
    yy: float,
    floor: float,
    sfx: str,
) -> None:
    """Authentic B-25J thick black column in tall khaki canvas boot + ivory-horned 3-spoke wheel."""
    # Static base gimbal & tall khaki canvas boot (z = FLOOR_Z + 0.04 .. 0.48)
    c.box(f"{sfx} yoke gimbal", (yx, yy, floor + 0.052), (.136, .136, .080), "frame", .010)
    c.disk(f"{sfx} yoke boot collar", (yx, yy, floor + 0.094), .062, .014, "steel", 22, (0, 0, 1))
    n_rad, n_rings = 22, 13
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = floor + 0.096 + 0.165 * t
        cy_r = yy - 0.012 * t
        base_r = 0.062 * (1.0 - t) ** 0.65 + 0.036 * (1.0 - (1.0 - t) ** 0.65)
        pleat = 0.0045 * math.sin(t * math.pi * 5.0) * math.sin(t * math.pi)
        rr = max(0.032, base_r + pleat)
        boot_rings.append([(yx + rr * math.cos(math.tau * j / n_rad),
                            cy_r + rr * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.skin(f"{sfx} yoke canvas boot", [r + [r[0]] for r in boot_rings], "canvas", thickness=0.003, smooth=True)

    y_before = set(c.group.objects)
    hub_y = yy - 0.035
    hub_z = 0.745
    # Thick tapered black ribbed column rising from tall canvas boot
    n_c = 20
    col_rings = []
    for i in range(6):
        t = i / 5.0
        zc = (floor + 0.240) * (1.0 - t) + hub_z * t
        yc = (yy - 0.010) * (1.0 - t) + hub_y * t
        rc = 0.037 * (1.0 - t) + 0.030 * t
        col_rings.append([(yx + rc * math.cos(math.tau * k / n_c),
                           yc + rc * math.sin(math.tau * k / n_c), zc) for k in range(n_c)])
    c.skin(f"{sfx} control column", [r + [r[0]] for r in col_rings], "black", thickness=0.003, smooth=True)

    # Center cast boss & chrome cap
    c.disk(f"{sfx} yoke hub", (yx, hub_y, hub_z), .040, .054, "black", 24, (0, 1, 0))
    c.disk(f"{sfx} yoke center cap", (yx, hub_y - 0.028, hub_z), .024, .008, "alloy", 22, (0, 1, 0))

    # Larger open-top 3-spoke B-25J wheel (r = 0.155 m) with white/ivory upper grip horns!
    c_pts = []
    for k in range(27):
        ang = math.radians(-144.0 + 288.0 * k / 26.0)
        rx = 0.155 * math.sin(ang)
        rz = -0.130 * math.cos(ang)
        c_pts.append((yx + rx, hub_y - 0.012, hub_z + 0.028 + rz))
    c.tube(f"{sfx} crescent yoke rim", c_pts, .0135, "black", 4)
    c.rod(f"{sfx} yoke lower spoke", (yx, hub_y - 0.006, hub_z - 0.018),
          (yx, hub_y - 0.012, hub_z - 0.102), .012, "black", 14)
    for side in (-1, 1):
        c.rod(f"{sfx} yoke side spoke", (yx + side * 0.024, hub_y - 0.006, hub_z),
              (yx + side * 0.146, hub_y - 0.012, hub_z + 0.008), .011, "black", 12)
        # Signature North American white/ivory upper horn handgrips
        grip_pts = [c_pts[k] for k in (range(0, 6) if side < 0 else range(21, 27))]
        c.tube(f"{sfx} yoke ivory grip", grip_pts, .0175, "ivory", 4)
    c.disk(f"{sfx} gun trigger button", (c_pts[-1][0], hub_y - 0.016, c_pts[-1][2] + 0.008),
           .0075, .010, "steel", 16, (0, 0, 1))
    # Heavy coiled black mic cord beneath wheel down column
    c.tube(f"{sfx} yoke mic cord", [
        (yx + 0.032, hub_y + 0.006, hub_z - 0.030),
        (yx + 0.044, yy - 0.026, 0.625),
        (yx + 0.046, yy - 0.014, 0.545),
        (yx + 0.036, yy - 0.008, floor + 0.250),
    ], .0042, "rubber", 3)
    if sfx == "Pilot":
        c.animated_specs.append(("ControlColumn", [o for o in c.group.objects if o not in y_before],
                                 (yx, yy - 0.008, floor + 0.155), None))


# ---------------------------------------------------------------------------
# Stepped Twin V-Pane Laminated Windscreen (`ArmourPane`, `ArmourEdge`),
# Angled Forward Quarter Panes (`QuarterPanes`), Full-Height Vertical-Mullion
# Side Windows & Twin Overhead Skylights (`HoodPane`), Structural Frames (`Inner *`)
# ---------------------------------------------------------------------------


def build_canopy(c: MitchellShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    hull_bvh = ext["hull_bvh"]
    grid_ext = ext["deck_grid"]
    # grid_ext: 5 rows x 7 cols (j=0 stbd sill, 1 stbd roof, 2 stbd V-post, 3 spine,
    # 4 port V-post, 5 port roof, 6 port sill). Inset 3.8 mm toward (0, y, 0.85) so
    # glazing & frames hug ExteriorStatic cleanly within < 5 mm (<< 10 mm glazing_fit)!
    grid: list[list[tuple[float, float, float]]] = []
    for row_e in grid_ext:
        cy = row_e[3][1]
        ctr = Vector((0.0, cy, 0.85))
        in_row = []
        for p in row_e:
            v = Vector(p)
            rad = v - ctr
            if rad.length > 0.02:
                v = ctr + rad * ((rad.length - 0.0038) / rad.length)
            in_row.append(tuple(v))
        grid.append(in_row)

    # 1. Flat Twin V-Pane Armoured Windscreen (`ArmourPane`, Row 0..1, j = 2..4)
    a_verts = [grid[r][j] for r in (0, 1) for j in (2, 3, 4)]
    a_faces = [(0, 1, 4, 3), (1, 2, 5, 4)]
    c.live.append(c.mesh("ArmourPane", a_verts, a_faces, "glass", smooth=False))

    # Laminated green bulletproof glass perimeter (`ArmourEdge`)
    edge_loop = [
        Vector(grid[0][2]), Vector(grid[0][3]), Vector(grid[0][4]),
        Vector(grid[1][4]), Vector(grid[1][3]), Vector(grid[1][2]),
    ]
    e_ctr = Vector((0.0, 3.16, 1.08))
    edge_inner = [p + (e_ctr - p).normalized() * 0.015 for p in edge_loop]
    ne = len(edge_loop)
    c.live.append(c.mesh(
        "ArmourEdge",
        [tuple(p) for p in edge_loop] + [tuple(p) for p in edge_inner],
        [(i, (i + 1) % ne, (i + 1) % ne + ne, i + ne) for i in range(ne)],
        "armour_edge",
        smooth=False,
    ))

    # 2. Angled Forward Quarter Panes (`QuarterPanes`, Row 0..1, j=0..2 and j=4..6, smooth across coplanar seam)
    q_verts = [grid[r][j] for r in (0, 1) for j in range(7)]
    q_faces = [
        (0, 1, 8, 7), (1, 2, 9, 8),
        (4, 5, 12, 11), (5, 6, 13, 12),
    ]
    c.live.append(c.mesh("QuarterPanes", q_verts, q_faces, "glass", smooth=True, split_deg=35.0))

    # 3. Full-Height Sliding Side Windows (`Row 1..4`, j=0..1 & 5..6) + Overhead Skylights (`Row 1..3`, j=1..5)
    h_verts = [p for row in grid[1:] for p in row]
    h_faces = []
    for r_i in range(len(grid) - 2):  # r_i = 0 (Row 1->2), 1 (Row 2->3), 2 (Row 3->4)
        for j in range(6):
            if r_i == 2 and 1 <= j < 5:
                continue  # Row 3..4 ceiling is solid painted deck!
            a = r_i * 7 + j
            b = a + 1
            d = (r_i + 1) * 7 + j
            e = d + 1
            h_faces.append((a, b, e, d))
    c.live.append(c.mesh("HoodPane", h_verts, h_faces, "glass", smooth=False))

    # Solid interior aft ceiling liner (`Row 3..4, j=1..5`, stopped cleanly inside AFT_BULKHEAD_Y) & center roof spine
    aft_liner_verts = []
    for r in (3, 4):
        yr = max(AFT_BULKHEAD_Y + 0.004, grid[r][1][1])
        for j in range(1, 6):
            p = grid[r][j]
            aft_liner_verts.append((p[0] * 0.985, yr, p[2] - 0.008))
    aft_liner_faces = [(i, i + 1, i + 6, i + 5) for i in range(4)]
    c.mesh("Interior aft roof liner", aft_liner_verts, aft_liner_faces, "frame", smooth=False)

    spine_rows = [
        [(grid[r][3][0] + 0.050, grid[r][3][1], grid[r][3][2] - 0.008),
         (grid[r][3][0], grid[r][3][1], grid[r][3][2] - 0.007),
         (grid[r][3][0] - 0.050, grid[r][3][1], grid[r][3][2] - 0.008)]
        for r in (1, 2, 3)
    ]
    c.skin("Interior roof center spine", spine_rows, "frame", thickness=0.004, smooth=False)

    # 4. Crisp B-25J Green-Framed U-Channel Mullions (`Inner *`) — ZERO horizontal mid-window rail!
    bow_prof = [
        (-0.0105, 0.0000), (0.0105, 0.0000),
        (0.0115, 0.0038), (0.0105, 0.0120),
        (0.0072, 0.0150), (0.0055, 0.0185),
        (-0.0055, 0.0185), (-0.0072, 0.0150),
        (-0.0105, 0.0120), (-0.0115, 0.0038),
    ]
    light_prof = [(u * 0.80, v * 0.82) for u, v in bow_prof]
    rail_prof = [
        (-0.0095, 0.000), (0.0095, 0.000),
        (0.0105, 0.004), (0.0095, 0.013),
        (0.0062, 0.016), (-0.0062, 0.016),
        (-0.0095, 0.013), (-0.0105, 0.004),
    ]
    seal_prof = [(-0.0022, 0.000), (0.0022, 0.000), (0.0022, 0.0036), (-0.0022, 0.0036)]

    def _subdivide_poly(pts, step=0.06):
        out = []
        vecs = [Vector(p) for p in pts]
        for a, b in zip(vecs, vecs[1:]):
            n = max(2, math.ceil((b - a).length / step))
            out.extend(a.lerp(b, k / n) for k in range(n))
        out.append(vecs[-1])
        return [tuple(v) for v in out]

    shadows = []
    # Transverse bows (split cleanly at roof corners) + strictly VERTICAL side window mullions (Rows 2 & 3)!
    bow_specs = [
        ("Inner WindscreenFoot", 0, light_prof),
        ("Inner WindscreenArch", 1, bow_prof),
        ("Inner SideMullionFwd", 2, light_prof),
        ("Inner SideMullionAft", 3, light_prof),
        ("Inner AftPartitionBow", 4, bow_prof),
    ]
    for name, idx, prof in bow_specs:
        cy = grid[idx][3][1]
        ctr = Vector((0.0, cy, 0.85))
        for seg_sfx, j0, j1 in (("SideR", 0, 1), ("TopR", 1, 3), ("TopL", 3, 5), ("SideL", 5, 6)):
            seg_pts = _subdivide_poly(grid[idx][j0:j1 + 1], step=0.065)
            c.swept_section(f"{name}{seg_sfx}", seg_pts, prof, lambda p, cc=ctr: (cc - p).normalized(),
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
        bow_pts = _subdivide_poly(grid[idx], step=0.065)
        shadows.append(c.tube(f"Canopy shadow {idx}", bow_pts, .0065, "frame", 2))
        if idx in (1, 2):
            seal_pts = [tuple(Vector(p) + (ctr - Vector(p)).normalized() * 0.005) for p in bow_pts]
            c.swept_section(f"Bow rubber seal {idx}", seal_pts, seal_prof,
                            lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
            for k in range(2, len(bow_pts) - 2, max(2, len(bow_pts) // 8)):
                p = Vector(bow_pts[k])
                in_n = (ctr - p).normalized()
                c.screw(tuple(p + in_n * 0.018), .0024, tuple(in_n))

    # Longitudinal rails: j=0 (SillR), j=1 (RoofCornerR), j=3 (CenterSpine), j=5 (RoofCornerL), j=6 (SillL)
    rail_specs = (
        (0, "SillR", Vector((-0.90, 0.0, -0.30)).normalized()),
        (1, "RoofCornerR", Vector((-0.68, 0.0, -0.73)).normalized()),
        (3, "CenterSpine", Vector((0.0, 0.0, -1.0)).normalized()),
        (5, "RoofCornerL", Vector((0.68, 0.0, -0.73)).normalized()),
        (6, "SillL", Vector((0.90, 0.0, -0.30)).normalized()),
    )
    for j_idx, base_name, in_dir in rail_specs:
        # RoofCornerR/L (j=1/5) run strictly aft from Row 1 top corner (no bogus diagonal bar across quarter panes!)
        seg_list = (
            (f"Inner HoodFwd{base_name}", grid[1:3]),
            (f"Inner HoodAft{base_name}", grid[2:]),
        ) if j_idx in (1, 5) else (
            (f"Inner Windscreen{base_name}", grid[:2]),
            (f"Inner HoodFwd{base_name}", grid[1:3]),
            (f"Inner HoodAft{base_name}", grid[2:]),
        )
        for seg_name, seg_rows in seg_list:
            path_pts = _subdivide_poly([row[j_idx] for row in seg_rows], step=0.07)
            c.swept_section(seg_name, path_pts, rail_prof, lambda _p, d=in_dir: d,
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
            shadows.append(c.tube(f"Canopy shadow {seg_name}", path_pts, .0065, "frame", 2))

    # Heavy V-pane outboard windscreen posts (j=2 stbd, j=4 port, Row 0..1)
    for j_idx, sfx, in_dir in (
        (2, "WindscreenCornerR", Vector((-0.78, 0.0, -0.60)).normalized()),
        (4, "WindscreenCornerL", Vector((0.78, 0.0, -0.60)).normalized()),
    ):
        path_pts = _subdivide_poly([grid[r][j_idx] for r in (0, 1)], step=0.06)
        c.swept_section(f"Inner {sfx}", path_pts, bow_prof, lambda _p, d=in_dir: d,
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
        shadows.append(c.tube(f"Canopy shadow {sfx}", path_pts, .0065, "frame", 2))

    # Chrome sliding window latch handles (AN 01-60GE-1 Fig. 3 #30) & overhead escape pull handles
    for side, j_sill, j_roof in ((-1, 6, 5), (1, 0, 1)):
        p_lat = Vector(grid[2][j_sill]) + Vector((-side * 0.036, -0.020, 0.020))
        c.box(f"Sliding window latch base {'R' if side > 0 else 'L'}", tuple(p_lat), (.012, .040, .016), "steel", .002)
        c.rod(f"Sliding window handle {'R' if side > 0 else 'L'}",
              (p_lat.x - side * 0.004, p_lat.y - 0.010, p_lat.z),
              (p_lat.x - side * 0.022, p_lat.y - 0.044, p_lat.z + 0.028), .0045, "alloy", 10)
        p_esc = Vector(grid[2][j_roof])
        c.tube(f"Escape hatch pull {'R' if side > 0 else 'L'}", [
            (p_esc.x - side * 0.014, p_esc.y - 0.004, p_esc.z - 0.012),
            (p_esc.x - side * 0.028, p_esc.y - 0.036, p_esc.z - 0.024),
            (p_esc.x - side * 0.028, p_esc.y - 0.080, p_esc.z - 0.024),
            (p_esc.x - side * 0.014, p_esc.y - 0.088, p_esc.z - 0.012),
        ], .0045, "red", 3)

    # Flush Watertight Canopy Sill Fairing Skirts sealing grid Row 0..4 outer edges into tub walls
    sill_ys = [r[0][1] for r in grid_ext]
    for side in (-1, 1):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            cx, cz = canopy_sill_at(sy, grid_ext)
            z_ledge = cz - 0.005
            ox_ledge = fuselage_outer_x(sy, z_ledge, air_bvh)
            x_out = min(cx - 0.022, ox_ledge - 0.008)
            x_mid = min(cx - 0.052, x_out - 0.020)
            z_sh = cz - 0.018
            ox_sh = fuselage_outer_x(sy, z_sh, air_bvh)
            x_in = min(x_mid, max(0.42, ox_sh - 0.026))
            z_bot = cz - 0.115
            ox_b = fuselage_outer_x(sy, z_bot, air_bvh)
            x_drop = max(0.45, ox_b - 0.026)
            s_out.append((side * x_out, sy, z_ledge))
            s_mid.append((side * x_mid, sy, z_ledge))
            s_in.append((side * x_in, sy, z_sh))
            s_drop.append((side * x_drop, sy, z_bot))
        rows = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {'R' if side > 0 else 'L'}", rows, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys:
            cx, cz = canopy_sill_at(sy, grid_ext)
            ox_pad = fuselage_outer_x(sy, cz + 0.002, ext["glass_bvh"], default_x=cx)
            pad_pts.append((side * min(cx - 0.026, ox_pad - 0.012), sy, cz + 0.002))
        c.tube(f"Canopy sill seal rail {'R' if side > 0 else 'L'}", pad_pts, .0055, "rubber", 3)

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# AN 01-60GE-1 (Fig. 2 / Fig. 18 Late Airplanes) Arched Instrument Board,
# Shock-Mounted Square DG & Horizon, Dual-Needle Concentric Engine Bank,
# Center-Post Compass & Compact Type N-3B / Wire Ring Sight
# ---------------------------------------------------------------------------


def build_panel(c: MitchellShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    hull_bvh = ext["hull_bvh"]

    # 1. Smooth Continuous Semi-Elliptical Arched Instrument Board + Bottom Pedestal Recess
    # Pilot half (X <= +0.015) uses B25PanelCrackle (*Crackle* centroid centered ahead of PILOT_X=-0.270)
    def _arch_z(x: float, x_max: float = 0.560) -> float:
        u = min(1.0, abs(x) / x_max)
        return 1.072 - 0.105 * (u * u)

    ox_edge = min(0.560, fuselage_outer_x(PANEL_Y, 0.94, air_bvh) - 0.028)
    ox_bot = min(0.555, fuselage_outer_x(PANEL_Y, 0.72, air_bvh) - 0.028)
    xs_l = [-ox_edge + (0.015 + ox_edge) * i / 12.0 for i in range(13)]
    pilot_outline = (
        [(-ox_bot, 0.720), (-0.115, 0.720), (-0.115, 0.775), (0.015, 0.775)]
        + [(x, _arch_z(x, ox_edge)) for x in reversed(xs_l)]
    )
    c.plate("Pilot instrument board backing", pilot_outline, PANEL_Y, .022, "paint", .004)
    p_face = c.mesh("Pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in pilot_outline],
                    [tuple(range(len(pilot_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    xs_r = [0.013 + (ox_edge - 0.013) * i / 12.0 for i in range(13)]
    stbd_outline = (
        [(0.013, 0.775), (0.115, 0.775), (0.115, 0.720), (ox_bot, 0.720)]
        + [(x, _arch_z(x, ox_edge)) for x in reversed(xs_r)]
    )
    c.plate("Co-pilot instrument board backing", stbd_outline, PANEL_Y, .022, "paint", .004)
    s_face = c.mesh("Co-pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in stbd_outline],
                    [tuple(range(len(stbd_outline)))], "subpanel")
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    # Signature B-25J Thick Curved Dark-Leather Tubular Crash Brow wrapping the arch
    brow_xs = [-ox_edge + 2.0 * ox_edge * i / 20.0 for i in range(21)]
    brow_pts = [(x, PANEL_Y - .022, _arch_z(x, ox_edge) + .004) for x in brow_xs]
    c.tube("Glare shield leather brow", brow_pts, .0145, "leather", 4)
    visor_front = [(x, PANEL_Y - .022, _arch_z(x, ox_edge) + .001) for x in brow_xs]
    visor_back = [(x, PANEL_Y + .020, _arch_z(x, ox_edge) + .001) for x in brow_xs]
    c.skin("Glare shield visor hood", [visor_front, visor_back], "black", thickness=0.005, smooth=True)

    # Panel support struts & AN 01-60GE-1 Fig. 2 Lower Sub-Panels (#13 Switch Panel L, #15-#20 R)
    for sx_s in (-0.475, -0.140, 0.140, 0.475):
        c.rod("Panel support strut", (sx_s, PANEL_Y + .020, 0.725),
              (sx_s, PANEL_Y + .020, FLOOR_Z + 0.015), .011, "frame", 12)

    # Port Lower #13 Pilot's Switch Panel (X = -0.340, Z = 0.655)
    c.box("Pilot switch panel", (-0.340, PANEL_Y + .004, 0.655), (.285, .022, .124), "subpanel", .003)
    c.placard_front("SwitchPanel", -0.340, PANEL_Y - .007, 0.694, 0.180, 0.180 / 3.20)
    for row_z in (0.664, 0.624):
        for k in range(6):
            tx = -0.440 + k * 0.036
            c.disk("Switch nut", (tx, PANEL_Y - .006, row_z), .0048, .004, "steel", 12)
            c.rod("Switch toggle", (tx, PANEL_Y - .008, row_z),
                  (tx, PANEL_Y - .022, row_z + 0.004), .0022, "alloy", 10)
    c.disk("De-icer rheostat", (-0.222, PANEL_Y - .008, 0.642), .012, .012, "black", 16)

    # Starboard Lower Sub-Panel (#15 Parking Brake, #16 Defroster, #19 Fire Extinguisher, #20 Check List)
    c.box("Starboard lower switch panel", (0.340, PANEL_Y + .004, 0.655), (.285, .018, .120), "subpanel", .003)
    c.placard_front("CheckList", 0.390, PANEL_Y - .007, 0.655, 0.130, 0.130 / 2.60)
    c.rod("Parking brake shaft", (0.235, PANEL_Y - .006, 0.678), (0.235, PANEL_Y - .034, 0.678), .0045, "steel", 12)
    c.box("Parking brake T-handle", (0.235, PANEL_Y - .036, 0.678), (.038, .012, .014), "black", .003)
    for fx, fname in ((0.278, "Fire ext L"), (0.308, "Fire ext R")):
        c.disk(f"{fname} bezel", (fx, PANEL_Y - .006, 0.630), .009, .005, "steel", 14)
        c.rod(f"{fname} shaft", (fx, PANEL_Y + .004, 0.630), (fx, PANEL_Y - .022, 0.630), .0035, "steel", 10)
        c.box(f"{fname} pull ring", (fx, PANEL_Y - .022, 0.630), (.020, .014, .018), "red", .003)

    # 2. Port Pilot Shock-Mounted Blind-Flying Sub-Panel & Square DG/Horizon (Fig. 18 #1..#8, #17..#24)
    blind_outline = [
        (-0.500, 0.755), (-0.188, 0.755), (-0.188, 0.992),
        (-0.215, 1.032), (-0.285, 1.036), (-0.425, 0.985), (-0.500, 0.945),
    ]
    c.plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .010, .010, "rubber", .002)
    c.plate("Blind-flying sub-panel backing", blind_outline, BLIND_Y, .016, "subpanel", .0025)
    b_face = c.mesh("Blind-flying sub-panel face", [(x, BLIND_Y - .0015, z) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    for sx, sz in ((-0.490, 0.768), (-0.486, 0.935), (-0.198, 0.998), (-0.198, 0.768)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - .005, sz), .0068, .009, "rubber", 14)
        c.screw((sx, BLIND_Y - .010, sz), .0024)

    # Fig. 18 #1 Static Pressure Selector Valve & #17 Bank-and-Turn Needle Valve (far left wing)
    c.disk("Static valve plate", (-0.525, PANEL_Y - .004, 0.875), .016, .006, "black", 18)
    c.box("Static valve pointer", (-0.525, PANEL_Y - .011, 0.875), (.007, .010, .024), "steel", .002)
    c.disk("Needle valve knob", (-0.525, PANEL_Y - .008, 0.785), .012, .012, "brass", 16)

    # Flight 6-Pack centered around (-0.345): Square-bezel #3 Directional Gyro & #4 Horizon + #5 PDI above!
    blind_dials = (
        ("Airspeed", -0.445, 0.912, 0.034, "needle", "frame", False),
        ("Direction", -0.345, 0.915, 0.035, "card", "frame", True),
        ("Horizon", -0.242, 0.915, 0.036, "horizon", "frame", True),
        ("PDI", -0.242, 0.998, 0.019, None, "frame", False),
        ("Altitude", -0.445, 0.805, 0.034, None, "frame", False),
        ("TurnBank", -0.345, 0.805, 0.033, None, "frame", False),
        ("Climb", -0.242, 0.805, 0.033, "needle", "frame", False),
    )
    for name, ix, iz, ir, action, fmat, sq in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat, square=sq)

    c.face("Altimeter thousands inset", (-0.445, BLIND_Y - .009, 0.793), 0.0105, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.445, BLIND_Y - .0125, 0.793), 0.0095, .0007)
    c.needle("NeedleAltitude", (-0.445, BLIND_Y - .0145, 0.805), 0.031, .0015)
    c.disk("Altimeter center cap", (-0.445, BLIND_Y - .016, 0.805), .0034, .002, "black", 14)
    c.live.append(c.disk("SlipBall", (-0.345, BLIND_Y - .017, 0.793), .0036, .005, "ink", 18))

    # Center Nav, Suction, Bomb Lamps, Card Holder & Radio Compass (#6, #7, #8, #21-#24, #34)
    c.instrument("Clock", -0.155, PANEL_Y - .002, 0.988, 0.021, None, "Clock", "frame")
    c.instrument("Suction", -0.155, PANEL_Y - .002, 0.922, 0.020, None, "Suction", "frame")
    # Flush Fig. 18 #21 Bomb Release & #22 Bomb Door Open lamps (NO bulky green box!)
    c.placard_front("BombLamps", -0.155, PANEL_Y - .004, 0.842, 0.068, 0.068 / 4.40)
    for bx_w, bmat in ((-0.172, "red"), (-0.138, "yellow")):
        c.disk("Bomb lamp bezel", (bx_w, PANEL_Y - .005, 0.812), .0075, .005, "steel", 16)
        c.disk("Bomb lamp lens", (bx_w, PANEL_Y - .008, 0.812), .0052, .006, bmat, 16)

    c.instrument("Compass", -0.078, PANEL_Y - .002, 1.005, 0.025, None, "Compass", "frame")
    c.placard_front("DeviationCard", -0.078, PANEL_Y - .004, 0.918, 0.042, 0.042 / 1.80)
    c.instrument("RadioCompass", -0.078, PANEL_Y - .002, 0.828, 0.025, None, "RadioCompass", "frame")
    c.instrument("SightRheostat", -0.005, PANEL_Y - .002, 1.022, 0.016, None, "SightRheostat", "frame")
    # Compact Limits plate along upper arch brow + Flush 3-Axis Trim Strip above pedestal!
    c.placard_front("Limits", 0.015, PANEL_Y - .004, 1.052, 0.145, 0.145 / 7.31)
    c.box("Trim strip backing", (-0.012, PANEL_Y - .002, 0.744), (.114, .008, .036), "black", .002)
    c.instrument("PitchTrim", -0.050, PANEL_Y - .005, 0.744, 0.014, "needle", flange_mat="frame")
    c.instrument("RollTrim", -0.012, PANEL_Y - .005, 0.744, 0.014, "needle", flange_mat="frame")
    c.instrument("YawTrim", 0.026, PANEL_Y - .005, 0.744, 0.014, "needle", flange_mat="frame")

    # 3. Dual-Needle Concentric R-2600-29 Engine & Fuel/Systems Bank (Fig. 18 #9..#16, #25..#33)
    # ZERO co-pilot duplicate flight six-pack!
    # Concentric dual live needles carry every L/R twin channel on a single Fig. 18 dial case!
    dual_specs = (
        ("Boost", "NeedleBoostLeft", "NeedleBoostRight", "BoostLeft", 0.068, 0.996, 0.028),
        ("OilPress", None, None, "OilPressLeft", 0.068, 0.922, 0.027),
        ("Coolant", "NeedleCoolantLeft", "NeedleCoolantRight", "CoolantLeft", 0.068, 0.854, 0.026),
        ("OilTemp", "NeedleOilTempLeft", "NeedleOilTempRight", "OilTempLeft", 0.068, 0.788, 0.025),
        ("Rpm", "NeedleRpmLeft", "NeedleRpmRight", "RpmLeft", 0.152, 0.996, 0.028),
        ("FuelPress", None, None, "FuelPressLeft", 0.152, 0.922, 0.027),
    )
    for base, nl, nr, face_tile, ix, iz, ir in dual_specs:
        if nl and nr:
            c.instrument(base, ix, PANEL_Y - .002, iz, ir, "dual", tile=face_tile, flange_mat="frame",
                         dual_needles=(nl, nr))
        else:
            c.instrument(base, ix, PANEL_Y - .002, iz, ir, None, tile=face_tile, flange_mat="frame")

    # Right Fuel, Temperature, Gear/Flap Position & Brake/Hyd Gauges (#13-#16, #27-#33)
    right_dials = (
        ("CarbAir", 0.152, 0.854, 0.025, None, "CarbAir"),
        ("FreeAir", 0.152, 0.788, 0.025, None, "FreeAir"),
        ("FuelAux", 0.238, 0.968, 0.024, None, "FuelAux"),
        ("Fuel", 0.238, 0.892, 0.026, "needle", "FuelRear"),
        ("FuelFront", 0.238, 0.816, 0.026, None, "FuelFront"),
        ("Flap", 0.332, 0.848, 0.029, "needle", "FlapPos"),
        ("Hydraulic", 0.424, 0.892, 0.025, None, "Hydraulic"),
        ("BrakePress", 0.424, 0.816, 0.025, None, "BrakePress"),
    )
    for name, ix, iz, ir, action, tile_key in right_dials:
        c.instrument(name, ix, PANEL_Y - .002, iz, ir, action, tile=tile_key, flange_mat="frame")

    # Flush Upper-Right #14/#15 Landing Gear Warning & Position Lights (NO protruding green box!)
    c.placard_front("GearLamps", 0.336, PANEL_Y - .004, 0.972, 0.092, 0.092 / 3.60)
    for gx, gz, gname, gmat in (
        (0.304, 0.938, "GearDownLeft", "green"),
        (0.336, 0.938, "GearUp", "red"),
        (0.368, 0.938, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .005, gz), .0082, .005, "steel", 18)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .008, gz), .0058, .006, gmat, 18))

    # 4. Compact Standby Compass on Center Windscreen Divider Post (nm_b25c_cockpit.jpg)
    # Completely clear of pilot boreline (X=0.0 vs PILOT_X=-0.270) and zero overhead electrical box!
    c.box("Magnetic compass housing", (0.0, 3.245, 1.132), (.058, .054, .054), "black", .008)
    c.rod("Magnetic compass bracket", (0.0, 3.245, 1.104), (0.0, 3.235, 1.072), .0065, "frame", 12)
    c.face("Magnetic compass card", (0.0, 3.216, 1.132), .020, "Compass")
    c.covers.append(c.face("Magnetic compass glass", (0.0, 3.213, 1.132), .019))

    # 5. Compact USAAF Type N-3B/N-3C Optical Reflector Sight (#4) + Wire Ring Sight (#3)
    # Opaque housing strictly <= Z = 1.100 (35 mm / -3.5 deg below PILOT_EYE.z=1.135 -> 0 ring warnings!)
    sx = PILOT_X
    sy = 3.120
    sz = PILOT_EYE[2]  # 1.135
    c.box("N-3B sight brow bracket", (sx, 3.165, 1.054), (.054, .084, .012), "frame", .003)
    c.box("N-3B optical housing", (sx, sy, 1.080), (.042, .056, .034), "black", .006)
    c.disk("Collimator bezel", (sx, sy, 1.097), .017, .005, "steel", 22, (0, 0, 1))
    c.disk("Collimator lens", (sx, sy, 1.099), .014, .003, "optic", 20, (0, 0, 1))
    c.disk("N-3B brightness knob", (sx + 0.025, sy, 1.080), .007, .008, "brass", 14, (1, 0, 0))

    rw = 0.028
    reflector = [
        (sx - rw, sy - 0.015, sz - 0.022),
        (sx + rw, sy - 0.015, sz - 0.022),
        (sx + rw, sy + 0.015, sz + 0.022),
        (sx - rw, sy + 0.015, sz + 0.022),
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
    refl_back = [tuple(Vector(p) - rn * 0.0028) for p in reflector]
    c.mesh("Reflector polished edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        px = sx + side * (rw + 0.0025)
        c.strip("N-3B glass clip arm", (px, sy - 0.016, sz - 0.022),
                (px, sy + 0.014, sz + 0.020), .0045, .0065, "black")
    c.rod("N-3B lower cradle bar", reflector[0], reflector[1], .0030, "black", 12)

    # Wire Ring Sight (`AN 01-60GE-1 Fig. 2 #3`) to right of N-3B on brow (clear of boreline!)
    rx_ring, ry_ring, rz_ring = -0.175, 3.155, 1.112
    c.rod("Ring sight post", (rx_ring, ry_ring, 1.052), (rx_ring, ry_ring, rz_ring - 0.020), .0030, "frame", 10)
    r_pts = [(rx_ring + 0.019 * math.cos(math.tau * i / 24), ry_ring,
              rz_ring + 0.019 * math.sin(math.tau * i / 24)) for i in range(25)]
    c.tube("Wire ring sight", r_pts, .0014, "steel", 2)


# ---------------------------------------------------------------------------
# Authentic B-25J Curved Center Control Pedestal (Animated T/P/M Levers,
# Trim Wheels, Gear/Flap Levers, Top Starter/Feathering Deck) &
# AN 01-60GE-1 Fig. 3/4 Quilted Sidewall Radios, Guns/Bombs & Folding Wood Table
# ---------------------------------------------------------------------------


def build_consoles(c: MitchellShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    hull_bvh = ext["hull_bvh"]

    # =========================================================================
    # 1. NARROW CURVED-TOP B-25J CENTER CONTROL PEDESTAL
    #    (AN 01-60GE-1 Fig. 2 #14, Fig. 3 #31, Heavenly Body / nm_b25b_040)
    # =========================================================================
    c.box("Center pedestal carcass", (0.0, 2.950, 0.625), (.154, .340, .148), "frame", .010)
    # Slanted top Ignition / Starter / Dual Red Prop-Feathering Switch Plate (Y = 2.86 .. 2.96)
    c.box("Pedestal ignition deck", (0.0, 2.905, 0.706), (.146, .118, .018), "black", .003,
          rotation=(math.radians(-14.0), 0, 0))
    for pfx in (-0.048, 0.048):
        c.disk("Prop feather bezel", (pfx, 2.905, 0.720), .012, .008, "steel", 16, (0, 0, 1))
        c.disk("Prop feather button", (pfx, 2.905, 0.725), .0085, .008, "red", 14, (0, 0, 1))
    c.disk("Master ignition dial", (0.0, 2.905, 0.718), .018, .006, "black", 18, (0, 0, 1))
    c.box("Master ignition lever", (0.0, 2.905, 0.725), (.007, .028, .009), "steel", .002)

    for side in (-1, 1):
        c.box(f"Pedestal floor gusset {'R' if side > 0 else 'L'}",
              (side * 0.092, 2.930, 0.425), (.024, .320, .280), "frame", .004)
        c.rod(f"Pedestal front strut {'R' if side > 0 else 'L'}",
              (side * 0.092, 3.095, 0.560), (side * 0.125, 3.145, FLOOR_Z + 0.015), .010, "frame", 12)

    # Slotted Quadrant Housing (Y = 2.96 .. 3.11) + Animated T/T Throttle, P/P Prop, M/M Mixture Levers
    c.box("Engine quadrant housing", (0.0, 3.035, 0.715), (.142, .160, .036), "frame", .006)
    c.box("Engine quadrant gate plate", (0.0, 3.035, 0.734), (.132, .148, .008), "alloy", .002)
    q_piv = (0.0, 3.035, 0.695)

    for x0, x1 in ((-0.044, -0.022), (0.000, 0.018), (0.040, 0.056)):
        for xx in (x0, x1):
            c.box("Quadrant lever slot", (xx, 3.035, 0.739), (.006, .128, .005), "black", .001)

    t_before = set(c.group.objects)
    for tx, sfx in ((-0.044, "L"), (-0.022, "R")):
        c.tube(f"Throttle lever {sfx}", [(tx, 3.035, 0.735), (tx, 3.048, 0.790), (tx, 3.065, 0.835)], .0048, "alloy", 3)
        c.box(f"Throttle T head {sfx}", (tx, 3.068, 0.840), (.017, .022, .016), "black", .004)
    c.animated_specs.append(("ThrottleLever", [o for o in c.group.objects if o not in t_before], q_piv, None))

    p_before = set(c.group.objects)
    for px, sfx in ((0.000, "L"), (0.018, "R")):
        c.tube(f"Prop lever {sfx}", [(px, 3.020, 0.735), (px, 3.028, 0.785), (px, 3.040, 0.822)], .0044, "alloy", 3)
        c.box(f"Prop P head {sfx}", (px, 3.042, 0.827), (.015, .020, .015), "black", .004)
    c.animated_specs.append(("PropLever", [o for o in c.group.objects if o not in p_before], q_piv, None))

    m_before = set(c.group.objects)
    for mx, sfx in ((0.040, "L"), (0.056, "R")):
        c.rod(f"Mixture lever {sfx}", (mx, 3.000, 0.735), (mx, 3.012, 0.802), .0040, "steel", 12)
        c.knob_sculpted(f"Mixture grip {sfx}", mx, 3.014, 0.809, .0072, .0095, .0085, "red")
    c.animated_specs.append(("MixtureLever", [o for o in c.group.objects if o not in m_before], q_piv, None))

    c.placard_console("Pedestal", 0.0, 2.820, 0.692, 0.030, 0.128, side=0)

    # Stepped Lower Aft Landing Gear & Wing Flap Quadrant (Y = 2.62 .. 2.80, Z = 0.56 .. 0.64)
    c.box("Aft gear flap housing", (0.0, 2.710, 0.592), (.138, .175, .092), "frame", .008)
    c.box("Gear and flap gate", (0.0, 2.710, 0.640), (.128, .155, .012), "black", .003)
    c.placard_console("GearFlap", 0.0, 2.652, 0.647, 0.022, 0.124, side=0)

    g_before = set(c.group.objects)
    c.rod("Landing gear lever", (-0.036, 2.715, 0.645), (-0.036, 2.742, 0.728), .0048, "steel", 12)
    c.disk("Landing gear wheel knob", (-0.036, 2.744, 0.732), .0150, .011, "rubber", 22, (1, 0, 0))
    c.disk("Landing gear wheel hub", (-0.036, 2.744, 0.732), .0065, .013, "alloy", 16, (1, 0, 0))
    c.animated_specs.append(("GearLever", [o for o in c.group.objects if o not in g_before], (-0.036, 2.715, 0.635), None))

    f_before = set(c.group.objects)
    c.rod("Wing flap lever", (0.036, 2.710, 0.645), (0.036, 2.690, 0.718), .0048, "steel", 12)
    c.box("Wing flap airfoil knob", (0.036, 2.687, 0.722), (.026, .018, .008), "black", .0025)
    c.animated_specs.append(("FlapLever", [o for o in c.group.objects if o not in f_before], (0.036, 2.710, 0.635), None))

    # Large Iconic B-25J Spoked ELEV. TRIM Wheels on Both Cheeks (port wheel animated) + Rudder Trim Wheel
    for side in (-1, 1):
        ew_x, ew_y, ew_z = side * 0.094, 2.865, 0.615
        ew_before = set(c.group.objects)
        c.disk(f"Elevator trim hub {'R' if side > 0 else 'L'}",
               (ew_x - side * 0.010, ew_y, ew_z), .012, .022, "steel", 16, (1, 0, 0))
        ew_pts = [(ew_x, ew_y + 0.084 * math.cos(math.tau * i / 36),
                   ew_z + 0.084 * math.sin(math.tau * i / 36)) for i in range(37)]
        c.tube(f"Elevator trim wheel {'R' if side > 0 else 'L'}", ew_pts, .0085, "black", 3)
        for idx in (0, 9, 18, 27):
            c.rod(f"Elevator trim spoke {'R' if side > 0 else 'L'}", (ew_x, ew_y, ew_z), ew_pts[idx], .0045, "steel", 10)
        if side < 0:
            c.animated_specs.append(("ElevatorTrimWheel", [o for o in c.group.objects if o not in ew_before],
                                     (ew_x, ew_y, ew_z), None))

    r_before = set(c.group.objects)
    c.disk("Rudder trim wheel", (0.0, 2.785, 0.678), .032, .012, "black", 24, (0, 1, 0))
    c.disk("Rudder trim boss", (0.0, 2.778, 0.678), .012, .008, "brass", 16, (0, 1, 0))
    c.animated_specs.append(("RudderTrimWheel", [o for o in c.group.objects if o not in r_before], (0.0, 2.785, 0.678), None))
    c.placard_side("Trim", -0.079, 2.865, 0.688, 0.102, 0.022, normal_x=-1.0)

    # =========================================================================
    # 2. AN 01-60GE-1 FIG. 3 PORT SIDEWALL CONTROLS ON QUILTED BLANKET
    #    (#23 SCR-595 IFF, #24 Cmd Xmtr, #25 Demo, #26 Cmd Rcvr, #28 GUNS, #33 Bomb, #34 Emer Fuel)
    # =========================================================================
    def _wall_x(y: float, z: float, side: int, depth: float) -> float:
        ox = min(fuselage_outer_x(y, z, air_bvh), fuselage_outer_x(y, z, hull_bvh))
        return side * max(0.38, ox - 0.032 - depth * 0.5)

    # #23 SCR-595 IFF Control Box (Y=2.36, Z=0.77)
    wx = _wall_x(2.36, 0.77, -1, 0.078)
    c.box("SCR-595 IFF box", (wx, 2.360, 0.770), (.078, .124, .168), "black", .006)
    c.disk("SCR-595 switch dial", (wx + .041, 2.360, 0.745), .015, .008, "steel", 16, (1, 0, 0))
    # #24 Command Radio Transmitter (Y=2.52, Z=0.79)
    wx = _wall_x(2.52, 0.79, -1, 0.072)
    c.box("Command transmitter box", (wx, 2.520, 0.790), (.072, .112, .118), "black", .005)
    c.disk("Transmitter tuning dial", (wx + .038, 2.520, 0.780), .020, .008, "alloy", 18, (1, 0, 0))
    # #25 Radio Demolition Guards (Y=2.64, Z=0.81)
    wx = _wall_x(2.64, 0.81, -1, 0.038)
    c.box("Demolition switch box", (wx, 2.640, 0.810), (.038, .052, .104), "frame", .004)
    # #26 Command Radio Receiver 3-Dial Box (Y=2.81, Z=0.78)
    wx = _wall_x(2.81, 0.78, -1, 0.076)
    c.box("Command receiver box", (wx, 2.810, 0.780), (.076, .206, .128), "black", .006)
    for dy in (-0.064, 0.0, 0.064):
        c.disk("Receiver tuning knob", (wx + .040, 2.810 + dy, 0.780), .018, .010, "steel", 18, (1, 0, 0))
    # #28 Vertical GUNS Control Panel (Y=2.96, Z=0.80)
    wx = _wall_x(2.96, 0.80, -1, 0.034)
    c.box("Guns switch chassis", (wx, 2.960, 0.800), (.034, .062, .148), "black", .004)
    c.placard_side("GunsPanel", wx + .019, 2.960, 0.835, 0.054, 0.054 / 2.80, normal_x=1.0)
    # Lower #33 Bomb Control Panel + #34 Emergency Fuel T-Handles
    wx_b = _wall_x(2.74, 0.54, -1, 0.064)
    c.box("Bomb control panel", (wx_b, 2.740, 0.540), (.064, .210, .142), "black", .006)
    c.placard_side("BombPanel", wx_b + .034, 2.740, 0.568, 0.145, 0.145 / 3.10, normal_x=1.0)
    for ty in (2.520, 2.575):
        wx_t = _wall_x(ty, 0.57, -1, 0.048)
        c.rod("Emer fuel shaft", (wx_t, ty, 0.560), (wx_t + .036, ty, 0.635), .0045, "steel", 10)
        c.box("Emer fuel T handle", (wx_t + .036, ty, 0.638), (.014, .034, .010), "black", .002)

    # =========================================================================
    # 3. AN 01-60GE-1 FIG. 4 STARBOARD SIDEWALL CONTROLS & FOLDING WOOD TABLE
    #    (#37 Radio Compass Control Box, #38 Interphone, #40 Folding Wood Table, #43 Map Case)
    # =========================================================================
    wx_r = _wall_x(2.90, 0.77, 1, 0.074)
    c.box("Radio compass box", (wx_r, 2.900, 0.770), (.074, .185, .158), "black", .006)
    r_rad = 0.028
    n_rad = 24
    verts_rad = [(wx_r - 0.039, 2.930 - r_rad * math.cos(math.tau * k / n_rad),
                  0.785 + r_rad * math.sin(math.tau * k / n_rad)) for k in range(n_rad)]
    rad_obj = c.card("Radio compass control dial", verts_rad, [tuple(range(n_rad))], "dial")
    uv_rad = rad_obj.data.uv_layers.new().data
    for poly in rad_obj.data.polygons:
        for li in poly.loop_indices:
            co = rad_obj.data.vertices[rad_obj.data.loops[li].vertex_index].co
            uv_rad[li].uv = c.uv("RadioDial", 0.5 + 0.48 * (2.930 - co.y) / r_rad,
                                 0.5 + 0.48 * (co.z - 0.785) / r_rad)
    c.atlas_objects.add(rad_obj)
    for ky in (2.852, 2.930):
        c.disk("Radio compass knob", (wx_r - 0.042, ky, 0.725), .010, .010, "steel", 16, (1, 0, 0))

    wx_i = _wall_x(2.75, 0.79, 1, 0.042)
    c.box("Interphone jack box", (wx_i, 2.750, 0.790), (.042, .072, .112), "frame", .004)

    # #40 Birch Plywood Folding Table hinged horizontally below starboard window sill!
    wx_t = _wall_x(2.44, 0.785, 1, 0.130)
    wx_wall_bot = min(fuselage_outer_x(2.44, 0.675, air_bvh), fuselage_outer_x(2.44, 0.675, hull_bvh)) - 0.030
    c.box("Co-pilot folding wood table", (wx_t + 0.008, 2.440, 0.785), (.145, .420, .016), "wood", .003)
    c.rod("Folding table hinge brace", (wx_wall_bot, 2.440, 0.675), (wx_t - 0.015, 2.440, 0.784), .0060, "steel", 10)
    # #43 Starboard Map Case
    wx_m = _wall_x(2.50, 0.56, 1, 0.056)
    c.box("Starboard map case", (wx_m, 2.500, 0.560), (.056, .240, .165), "frame", .006)
    # Pilot/Copilot Type A-12 Oxygen Regulator tucked low aft starboard wall
    wx_o = _wall_x(2.22, 0.58, 1, 0.068)
    c.box("Oxygen regulator box", (wx_o, 2.220, 0.580), (.068, .112, .084), "oxygen_blue", .006)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: MitchellShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    rings = []
    for yf in (2.12, 2.46, 2.80, 3.14, 3.38):
        ox_hi = fuselage_outer_x(yf, 0.90, air_bvh) - 0.025
        ox_lo = fuselage_outer_x(yf, FLOOR_Z + 0.04, air_bvh) - 0.025
        rings.append([
            (ox_hi, yf, 0.90), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.90),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.52, 0.72), (0.52, 0.72), (0.52, 1.04), (-0.52, 1.04),
    ], PANEL_Y + 0.012, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.58, 0.98), (-0.64, FLOOR_Z), (0.64, FLOOR_Z), (0.58, 0.98),
        (0.32, 1.38), (-0.32, 1.38),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="b25j_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "b25j_cockpit_atlas.png")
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
            for key in ("crinkle", "green", "frame", "zinc", "quilt", "floor", "alloy", "leather", "rubber")
        }

        c = MitchellShowcaseCockpit(atlas_path, surface_maps)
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
        generate_b25j_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/b25j/model/b25j_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/b25j/model/b25j_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
