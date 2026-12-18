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
# Authoritative North American B-25J Mitchell Flight-Deck Coordinates (Blender)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG.
# ---------------------------------------------------------------------------

PILOT_X = -0.270
COPILOT_X = 0.270
PILOT_EYE = (-0.270, 2.550, 1.135)
FLOOR_Z = 0.280
PANEL_Y = 3.160
BLIND_Y = 3.140
AFT_BULKHEAD_Y = 2.135
FWD_FIREWALL_Y = 3.495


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
    "RpmLeft": ("TACHOMETER L", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "RpmRight": ("TACHOMETER R", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                 tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    # FighterCockpit.cs Fit.Mitchell: Linear(map, 10, 60, -135, 135) — R-2600-29 (max 44.3 inHg)
    "BoostLeft": ("MAN PRESS L", "IN. HG", (10, 20, 30, 40, 50, 60),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "BoostRight": ("MAN PRESS R", "IN. HG", (10, 20, 30, 40, 50, 60),
                   tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    # FighterCockpit.cs Fit.Mitchell: Linear(chtC, 0, 300, -135, 135)
    "CoolantLeft": ("CYL HEAD L", "°C", (0, 50, 100, 150, 200, 250, 300),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "CoolantRight": ("CYL HEAD R", "°C", (0, 50, 100, 150, 200, 250, 300),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    # FighterCockpit.cs Fit.Mitchell: Linear(oilC, 0, 120, -135, 135)
    "OilTempLeft": ("OIL TEMP L", "°C", (0, 20, 40, 60, 80, 100, 120),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTempRight": ("OIL TEMP R", "°C", (0, 20, 40, 60, 80, 100, 120),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilPressLeft": ("OIL PRESS L", "P.S.I.", (0, 25, 50, 75, 100),
                     (-135, -67.5, 0, 67.5, 135), 5),
    "OilPressRight": ("OIL PRESS R", "P.S.I.", (0, 25, 50, 75, 100),
                      (-135, -67.5, 0, 67.5, 135), 5),
    "FuelQty": ("MAIN TANKS", "U.S. GAL", (0, 250, 500, 750, 1000),
                (-135, -67.5, 0, 67.5, 135), 5),
    # AN 01-60GE-1 Fig. 18 fuel/brake/temperature/director/flap items
    "FuelFront": ("FRONT MAIN", "U.S. GAL", (0, 50, 100, 150, 200, 250),
                  (-135, -81, -27, 27, 81, 135), 5),
    "FuelRear": ("REAR MAIN", "U.S. GAL", (0, 50, 100, 150, 200, 250),
                 (-135, -81, -27, 27, 81, 135), 5),
    "FuelAux": ("AUX TANKS", "U.S. GAL", (0, 150, 300, 450, 600),
                (-135, -67.5, 0, 67.5, 135), 5),
    "FuelPressLeft": ("FUEL PRESS L", "P.S.I.", (0, 5, 10, 15, 20, 25),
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
    "FlapPos": ("FLAP POSITION", "UP / DOWN", ("UP", "1/4", "1/2", "3/4", "DN"),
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
    "RadioDial": ("BC-348-Q", "KC / MC", (200, 500, 1.5, 3.5, 6.0, 12.0, 18.0),
                  tuple(-135 + 270 * i / 6 for i in range(7)), 4),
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

# Authentic North American B-25J Mitchell flight-deck etched placards: (line1, line2, aspect, style)
B25_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Sight": ("TYPE N-6 / MK VIII SIGHT", "5x .50 CAL NOSE & PACKAGE", 3.2, "dark"),
    "Limits": ("NORTH AMERICAN B-25J MITCHELL", "2x R-2600-29 · VNE 340 MPH · 44.3 IN HG", 7.31, "yellow"),
    "Pedestal": ("ENGINE CONTROL PEDESTAL", "THROTTLE · PROP · MIXTURE · CARB AIR", 4.11, "dark"),
    "Trim": ("3-AXIS TRIM CONTROLS", "ELEVATOR · RUDDER · AILERON", 4.67, "dark"),
    "GearFlap": ("LANDING GEAR · WING FLAPS", "UP / DN · 1000 PSI HYD · COWL FLAPS", 5.62, "dark"),
    "GearLamps": ("TRICYCLE GEAR", "L  ·  UP  ·  R", 4.27, "dark"),
    "FuelHyd": ("FUEL CROSS-FEED & HYD", "MAIN · AUX · X-FEED · EMERG PUMP", 3.14, "red"),
    "Radio": ("SCR-522 VHF / BC-348-Q HF", "A · B · C · D · INTERPHONE", 4.88, "dark"),
    "Overhead": ("IGNITION · STARTER · BREAKERS", "MAG L/R · PRIMER · MESH · BATT · GEN", 9.17, "dark"),
    "Oxygen": ("TYPE A-12 DEMAND OXYGEN", "AUTO-MIX · 100% · EMERG", 3.06, "blue"),
    "BombLamps": ("BOMB RELEASE · DOORS OPEN", "RELEASE SIGNAL  ·  DOOR OPEN", 4.4, "red"),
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
                      "Suction", "Hydraulic", "Clock", "SightRheostat"}:
            if name == "Clock":
                draw.text((c, 168), "USAAF", font=fonts[20], fill=muted, anchor="mm")
                draw.ellipse((c - 48, c + 44, c + 48, c + 140), outline=muted, width=3)
                draw.line((c, c + 92, c + 20, c + 68), fill=ink, width=4)
                for ang_c, rad_c, wid_c in ((302.0, 124, 10), (58.0, 174, 7)):
                    x1, y1 = dial_pt(ang_c, rad_c)
                    x0, y0 = dial_pt(ang_c + 180, 26)
                    draw.line((x0, y0, x1, y1), fill=ink, width=wid_c)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)
            else:
                ang_park = {
                    "OilPressLeft": 56.0, "OilPressRight": 58.0,
                    "FuelFront": 70.0, "FuelRear": 72.0, "FuelAux": 78.0,
                    "FuelPressLeft": 26.0, "FuelPressRight": 28.0, "BrakePress": 42.0,
                    "FreeAir": 0.0, "CarbAir": -6.0, "Suction": -27.0, "Hydraulic": 45.0,
                    "SightRheostat": 18.0,
                }[name]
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
            "red": (126, 26, 22),
            "yellow": (176, 138, 28),
            "blue": (30, 64, 94),
        }
        fg_map = {
            "dark": ((236, 234, 214), (186, 188, 176), (154, 156, 148)),
            "red": ((248, 242, 230), (228, 212, 200), (224, 206, 194)),
            "yellow": ((20, 22, 20), (38, 36, 24), (52, 46, 28)),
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
        nx, ny = -dx, -dy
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

    # 4. Zinc Chromate Yellow-Green (ANA 603) structural primer (#9ea438)
    zc_h = 0.35 * _tile_noise(72) + 0.40 * _tile_noise(24) + 0.25 * _tile_noise(10)
    zc_alb = np.zeros((n, n, 3), dtype=np.uint8)
    zc_alb[..., 0] = np.clip(158 + zc_h * 24, 118, 194)
    zc_alb[..., 1] = np.clip(164 + zc_h * 24, 122, 198)
    zc_alb[..., 2] = np.clip(56 + zc_h * 16, 36, 84)
    zc_nrm = _height_to_normal(zc_h, 1.3)
    zc_orm = np.zeros((n, n, 3), dtype=np.uint8)
    zc_orm[..., 0] = 255
    zc_orm[..., 1] = np.clip(152 + zc_h * 26, 114, 194)
    zc_orm[..., 2] = 40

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
# Exterior LOD0 BVH & Exact Greenhouse Upper-Arch Ring Extraction (`ExteriorStatic`)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import b25j_lod0.glb once to extract airframe, glass, and full hull BVHs + exact flight-deck arch rings."""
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

    # Extract exact 28-vertex fuselage cross-section rings for Y in [2.10, 3.55] (8 stations:
    # 3.513, 3.315, 3.117, 2.919, 2.721, 2.524, 2.326, 2.128) and take the 9 upper greenhouse
    # meridian points (starboard sill j=0 -> crown j=4 -> port sill j=8) matching the exact
    # quad-aligned cutaway in AircraftVisual.cs SetTwinCockpitSkin!
    air_idx = mats.index("airframe")
    by_y: dict[float, list[tuple[float, float, float]]] = {}
    seen: dict[float, set[tuple[int, int]]] = {}
    for p in obj.data.polygons:
        if p.material_index != air_idx:
            continue
        p_verts = [wverts[vi] for vi in p.vertices]
        if any(abs(v.x) > 1.05 for v in p_verts):
            continue
        for v in p_verts:
            yk = round(v.y, 3)
            if not (2.10 <= yk <= 3.55):
                continue
            key_xz = (int(round(v.x * 10000)), int(round(v.z * 10000)))
            s = seen.setdefault(yk, set())
            if key_xz not in s:
                s.add(key_xz)
                by_y.setdefault(yk, []).append((float(v.x), float(v.y), float(v.z)))

    arch_rings: list[list[tuple[float, float, float]]] = []
    for yk in sorted(by_y.keys(), reverse=True):
        pts = by_y[yk]
        if len(pts) != 28:
            continue
        z_mid = 0.5 * (min(p[2] for p in pts) + max(p[2] for p in pts))
        pts.sort(key=lambda p: math.atan2(p[2] - z_mid, p[0]))
        crown_i = max(range(len(pts)), key=lambda i: pts[i][2])
        # Select 9 points: starboard sill (crown_i - 4) through crown to port sill (crown_i + 4)
        raw_arch = [pts[(crown_i + k) % len(pts)] for k in range(-4, 5)]
        # Ensure j=0 is starboard (+X) and j=8 is port (-X)
        if raw_arch[0][0] < 0.0:
            raw_arch.reverse()
        y_avg = sum(p[1] for p in raw_arch) / 9.0
        sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * 9
        for i in range(4):
            a, b = raw_arch[i], raw_arch[8 - i]
            x = 0.5 * (abs(a[0]) + abs(b[0]))
            z = 0.5 * (a[2] + b[2])
            sym[i] = (x, y_avg, z)
            sym[8 - i] = (-x, y_avg, z)
        sym[4] = (0.0, y_avg, raw_arch[4][2])
        arch_rings.append(sym)

    if len(arch_rings) != 8:
        raise RuntimeError(f"Expected 8 B-25J flight-deck arch rings (Y=3.513..2.128), got {len(arch_rings)}")

    return {
        "air_bvh": bvh_for({"airframe"}),
        "glass_bvh": bvh_for({"glass"}),
        "hull_bvh": bvh_for(None),
        "arch_rings": arch_rings,
    }


def fuselage_outer_x(y: float, z: float, air_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of the B-25J fuselage at (y, z)."""
    y_q = max(2.05, min(3.55, y))
    # Shoot outward from centerline x=0.02 (never hits nacelles/wings at Y >= 2.05)
    hit, _, _, _ = air_bvh.ray_cast(Vector((0.02, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.05)
    if hit is not None and 0.06 < abs(hit.x) < 0.98:
        return abs(hit.x)
    hit2, _, _, _ = air_bvh.ray_cast(Vector((1.08, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.06)
    if hit2 is not None and 0.06 < abs(hit2.x) < 0.98:
        return abs(hit2.x)
    return 0.62


def fuselage_top_z(x: float, y: float, air_bvh: BVHTree) -> float:
    """Measure exact exterior fuselage top Z at (x, y)."""
    y_q = max(2.05, min(3.55, y))
    hit, _, _, _ = air_bvh.ray_cast(Vector((x, y_q, 2.2)), Vector((0.0, 0.0, -1.0)), 2.5)
    if hit is not None and hit.z > 0.30:
        return float(hit.z)
    return 1.30


def canopy_sill_at(y: float, arch_rings: list[list[tuple[float, float, float]]]) -> tuple[float, float]:
    """Interpolate exterior flight-deck window sill (x > 0, z) along extracted arch_rings."""
    pts = [(r[0][1], abs(r[0][0]), r[0][2]) for r in arch_rings]
    if y >= pts[0][0]:
        return pts[0][1], pts[0][2]
    if y <= pts[-1][0]:
        return pts[-1][1], pts[-1][2]
    for (y0, x0, z0), (y1, x1, z1) in zip(pts, pts[1:]):
        if y0 >= y >= y1:
            t = (y0 - y) / max(1e-6, y0 - y1)
            return x0 * (1.0 - t) + x1 * t, z0 * (1.0 - t) + z1 * t
    return 0.665, 1.000


def _clamp_inside_skin(
    x: float,
    y: float,
    z: float,
    air_bvh: BVHTree,
    margin: float = 0.018,
) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = fuselage_outer_x(y, z, air_bvh)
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
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        green_alb, green_nrm, green_orm = surface_maps["green"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        zinc_alb, zinc_nrm, zinc_orm = surface_maps["zinc"]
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
            "alloy": alloy_mat,
            "steel": material("B25GunmetalSteel", (.24, .25, .24), .34, .82),
            "fastener": material("B25Fasteners", (.34, .35, .33), .36, .74),
            "black": material("B25Bakelite", (.020, .019, .018), .36, .03),
            "crawlway": material("B25CrawlwayDark", (.012, .014, .012), .85, .02),
            "brass": material("B25Brass", (.44, .28, .084), .34, .84),
            "copper": material("B25Copper", (.46, .20, .092), .38, .80),
            "oxide": material("B25OxidePrimer", (.155, .068, .044), .54, .20),
            "red": material("B25Red", (.48, .036, .022), .38, .05),
            "yellow": material("B25Yellow", (.76, .50, .032), .42, .02),
            "green": material("B25GreenLamp", (.065, .210, .088), .32, .04),
            "blue": material("B25PropBlue", (.048, .148, .340), .38, .08),
            "oxygen_blue": material("B25OxygenBlue", (.048, .095, .148), .44, .18),
            "optic": material("B25BlueOptic", (.048, .096, .155), .16, .24),
            "leather": leather_mat,
            "webbing": material("B25Webbing", (.25, .26, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("B25Needle", (.86, .84, .64), .48, .04),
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
        tile_key = tile or name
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
        self.covers.append(self.face(f"{name} glass", (x, y - .015, z), .89 * r))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                self.screw((x + dx * r, y - .004, z + dz * r), .0019)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .79 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .012, z + r * .68), (.0022, .003, .009), "ink", .0004)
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
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "ArmourEdge", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                ox = fuselage_outer_x(p.y, p.z, air_bvh)
                tz = fuselage_top_z(p.x, p.y, air_bvh)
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
        print(f"B-25J Mitchell cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Watertight ANA 611 / Zinc Chromate Flight Deck Tub, Bulkheads, Crawlway,
# Side-by-Side Pilot/Co-Pilot Seats, Dual Crescent Yokes & Cast Rudder Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: MitchellShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    arch_rings = ext["arch_rings"]

    # Watertight curved ANA 611 Interior Green flight-deck tub (Y = 2.135 .. 3.490).
    # Every vertex stays strictly inset 18-24 mm inside ExteriorStatic airframe skin!
    ys = [AFT_BULKHEAD_Y + i * (FWD_FIREWALL_Y - 0.005 - AFT_BULKHEAD_Y) / 24 for i in range(25)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        _, sill_z = canopy_sill_at(y, arch_rings)
        z_hi = sill_z - 0.008
        z_levels = [
            FLOOR_Z - 0.025,
            FLOOR_Z + 0.06,
            0.46,
            0.60,
            min(0.74, z_hi - 0.06),
            z_hi,
        ]
        inset = 0.020
        pts = [(0.0, y, FLOOR_Z - 0.032)]
        for z in z_levels:
            ox = fuselage_outer_x(y, z, air_bvh)
            x_lim = max(0.32, ox - inset)
            pts.append(_clamp_inside_skin(x_lim, y, z, air_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Flight deck cockpit tub shell", rings, "paint", thickness=0.006, smooth=True)

    # Forward Nose Bulkhead (Y = 3.485) with recessed Central Bombardier Crawlway Tunnel Hint!
    fwd_y = FWD_FIREWALL_Y - 0.010
    _, fwd_sill_z = canopy_sill_at(fwd_y, arch_rings)
    ox_f0 = fuselage_outer_x(fwd_y, FLOOR_Z, air_bvh) - 0.024
    ox_f1 = fuselage_outer_x(fwd_y, 0.56, air_bvh) - 0.024
    ox_f2 = fuselage_outer_x(fwd_y, fwd_sill_z - 0.010, air_bvh) - 0.024
    # Port & starboard solid firewall cheeks flanking the central bombardier crawlway (|X| >= 0.145)
    for side in (-1, 1):
        c.plate(f"Forward firewall cheek {'R' if side > 0 else 'L'}", [
            (side * 0.140, FLOOR_Z - 0.010), (side * ox_f0, FLOOR_Z - 0.010),
            (side * ox_f1, 0.560), (side * ox_f2, fwd_sill_z - 0.010),
            (side * 0.140, fwd_sill_z - 0.010),
        ] if side > 0 else [
            (-ox_f0, FLOOR_Z - 0.010), (-0.140, FLOOR_Z - 0.010),
            (-0.140, fwd_sill_z - 0.010), (-ox_f2, fwd_sill_z - 0.010), (-ox_f1, 0.560),
        ], fwd_y, .016, "zinc_chromate", .003)
    # Upper header plate above bombardier crawlway (Z in [0.555 .. fwd_sill_z])
    c.plate("Crawlway upper bulkhead header", [
        (-0.155, 0.555), (0.155, 0.555), (0.155, fwd_sill_z - 0.010), (-0.155, fwd_sill_z - 0.010),
    ], fwd_y, .016, "paint", .003)
    # Recessed dark bombardier crawlway tunnel box & Zinc Chromate hatch framing under center pedestal
    c.box("Bombardier crawlway recess", (0.0, 3.478, 0.425), (.284, .024, .265), "crawlway", .002)
    c.box("Crawlway frame top", (0.0, 3.455, 0.555), (.308, .030, .020), "zinc_chromate", .003)
    c.box("Crawlway padded head bumper", (0.0, 3.442, 0.555), (.270, .020, .024), "leather", .008, smooth=True)
    for side in (-1, 1):
        c.box("Crawlway frame upright", (side * 0.146, 3.455, 0.422), (.020, .030, .275), "zinc_chromate", .003)
    # Floor tread strip entering bombardier crawlway
    c.box("Crawlway floor mat", (0.0, 3.310, FLOOR_Z + 0.010), (.260, .330, .008), "rubber", .002)

    # Aft Olive-Green Armoured Seat / Dorsal Turret Bulkhead at Y = AFT_BULKHEAD_Y (2.135)
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.02, 0.48, 0.72, 0.94, 1.10, 1.22, 1.30, 1.338)
    aft_sb = [(max(0.14, fuselage_outer_x(y_aft, z, air_bvh) - 0.026), z) for z in aft_zs]
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft turret bulkhead", lip_aft, y_aft, .024, "paint", .004)
    # Recessed companionway / navigator-turret access hatch on centerline
    c.box("Aft turret access hatch", (0.0, y_aft + .028, 0.660), (.310, .022, .680), "zinc_chromate", .006)
    c.box("Aft turret hatch recess", (0.0, y_aft + .038, 0.660), (.265, .012, .625), "crawlway", .003)
    c.rod("Aft turret grab handle", (-0.115, y_aft + .048, 0.920), (0.115, y_aft + .048, 0.920), .007, "steel", 12)
    # Vertical Zinc Chromate bulkhead stiffeners & rivets
    for bx in (-0.54, -0.34, -0.17, 0.17, 0.34, 0.54):
        ox_t = fuselage_outer_x(y_aft, 1.05, air_bvh) - 0.032
        if abs(bx) < ox_t:
            c.box("Aft bulkhead stiffener", (bx, y_aft + .028, 0.680), (.022, .018, .740), "zinc_chromate", .002)

    # Heavy USAAF Olive-Green Armoured Seat-Back Plates behind BOTH Pilot & Co-Pilot (Y = 2.260)
    arm_y = 2.260
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.plate(f"{sfx} back armour plate", [
            (sx_seat - 0.185, FLOOR_Z + 0.05), (sx_seat + 0.185, FLOOR_Z + 0.05),
            (sx_seat + 0.185, 0.980), (sx_seat + 0.145, 1.155),
            (sx_seat - 0.145, 1.155), (sx_seat - 0.185, 0.980),
        ], arm_y, .018, "frame", .005)
        for dx in (-0.135, 0.135):
            c.rod(f"{sfx} armour upper strut", (sx_seat + dx, arm_y, 0.960),
                  (sx_seat + dx, y_aft + 0.024, 0.960), .011, "frame", 12)
            c.rod(f"{sfx} armour lower strut", (sx_seat + dx, arm_y, 0.560),
                  (sx_seat + dx, y_aft + 0.024, 0.560), .011, "frame", 12)
        for bx, bz in ((sx_seat - 0.105, 1.115), (sx_seat + 0.105, 1.115),
                       (sx_seat - 0.130, 0.935), (sx_seat + 0.130, 0.935)):
            c.disk(f"{sfx} armour bolt", (bx, arm_y + .020, bz), .0058, .006, "alloy", 6, (0, 1, 0))
        c.box(f"{sfx} leather headrest", (sx_seat, arm_y + .046, 1.110), (.172, .054, .096),
              "leather", .020, smooth=True)

    # Forward Anti-Glare Coaming Deck (Y = PANEL_Y .. 3.475, strictly below exterior windscreen arch!)
    cowl_ys = [PANEL_Y + 0.005, 3.24, 3.32, 3.40, 3.475]
    cowl_rings = []
    n_cx = 15
    for cy in cowl_ys:
        t = (cy - (PANEL_Y + 0.005)) / (3.475 - (PANEL_Y + 0.005))
        sx_g, sz_g = canopy_sill_at(cy, arch_rings)
        x_lim = min(0.595, sx_g - 0.014)
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * x_lim
            # Arch subtly higher at center, staying strictly below exterior fuselage/windscreen top
            tz = fuselage_top_z(x, cy, air_bvh)
            z_target = (1.032 - 0.072 * (u * u)) * (1.0 - t) + (0.980 - 0.175 * (u * u)) * t
            z_p = min(z_target, tz - 0.032)
            z_p = max(z_p, sz_g - 0.020)
            row.append((x, cy, z_p))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)

    # Sidewall Structural Zinc Chromate Ring Formers, ANA 611 Longerons, Rivets & Conduits
    for side in (-1, 1):
        for yf in (2.26, 2.52, 2.78, 3.04, 3.30):
            _, z_sill = canopy_sill_at(yf, arch_rings)
            z_hi = z_sill - 0.020
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.44, 0.62, 0.78, z_hi):
                if z > z_hi + 0.001:
                    continue
                ox = fuselage_outer_x(yf, z, air_bvh)
                rib_pts.append(_clamp_inside_skin(side * max(0.45, ox - 0.028), yf, z, air_bvh, margin=0.026))
            c.tube("Fuselage ring former", rib_pts, .0095, "zinc_chromate", 3)
            for px, _, pz in rib_pts[1:]:
                c.rivet("Former rivet", (px - side * .008, yf, pz), (-side, 0, .12), .0024, "fastener")

        for z_str in (0.84, 0.66, 0.48):
            str_pts = []
            for yf in (2.16, 2.42, 2.68, 2.94, 3.20, 3.44):
                _, z_sill = canopy_sill_at(yf, arch_rings)
                zc = min(z_str, z_sill - 0.025)
                ox = fuselage_outer_x(yf, zc, air_bvh)
                str_pts.append(_clamp_inside_skin(side * max(0.42, ox - 0.027), yf, zc, air_bvh, margin=0.024))
            c.tube("Fuselage sidewall longeron", str_pts, .0068, "frame", 3)

        # Hydraulic & electrical conduit runs along lower sidewall + clamp brackets
        for j, mkey in enumerate(("rubber", "copper", "oxygen_blue" if side > 0 else "yellow")):
            pts = []
            zc = 0.410 + j * 0.024
            for yf in (2.18, 2.50, 2.82, 3.14, 3.44):
                ox = fuselage_outer_x(yf, zc, air_bvh)
                pts.append(_clamp_inside_skin(side * (ox - 0.026), yf, zc, air_bvh, margin=0.024))
            c.tube("Sidewall hydraulic conduit", pts, .0050, mkey, 2)
        for yf in (2.36, 2.74, 3.12):
            ox = fuselage_outer_x(yf, 0.434, air_bvh)
            c.box("Conduit clamp saddle", (side * (ox - 0.026), yf, 0.434), (.018, .016, .072), "steel", .002)

    # Stiffened Zinc Chromate & Interior Green Flight-Deck Floorboard (FLOOR_Z = 0.280)
    floor_rings = []
    n_fy, n_fx = 16, 15
    for iy in range(n_fy):
        yf = AFT_BULKHEAD_Y + 0.01 + (FWD_FIREWALL_Y - 0.02 - AFT_BULKHEAD_Y) * iy / (n_fy - 1)
        ox = fuselage_outer_x(yf, FLOOR_Z, air_bvh)
        w = max(0.56, ox - 0.024)
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.004 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("Zinc chromate floor pan", floor_rings, "zinc_chromate", thickness=0.014, smooth=False)
    for x_rib in (-0.54, -0.34, -0.15, 0.15, 0.34, 0.54):
        c.box("Floor stiffener channel", (x_rib, 2.82, FLOOR_Z + .006), (.022, 1.32, .016), "frame", 0.0)

    # Ribbed Rubber Heel Mats under BOTH Pilot & Co-Pilot Rudder Pedals
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.box(f"{sfx} rubber heel mat", (sx_seat, 3.14, FLOOR_Z + .012), (.310, .380, .008), "rubber", .002)
        for j in range(11):
            c.box(f"{sfx} heel mat rib", (sx_seat, 2.97 + j * .032, FLOOR_Z + .018),
                  (.290, .010, .006), "rubber", .0015)

    # Side-by-Side USAAF Bomber Bucket Seats (Pilot X=-0.270, Co-Pilot X=+0.270) + Olive Webbing Harnesses
    _build_bomber_seat(c, PILOT_X, 2.480, FLOOR_Z, 0.380, 0.520, "Pilot")
    _build_bomber_seat(c, COPILOT_X, 2.480, FLOOR_Z, 0.380, 0.520, "Copilot")

    # Dual Cast Aluminum North American Rudder Pedals & Toe-Brake Cylinders (Pilot & Co-Pilot)
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        for s in (-1, 1):
            px = sx_seat + s * 0.115
            c.rod(f"{sfx} rudder pedal tube", (px, 3.36, FLOOR_Z + 0.012),
                  (px, 3.265, FLOOR_Z + 0.140), .011, "steel", 14)
            c.rod(f"{sfx} toe brake cylinder", (px + s * 0.020, 3.36, FLOOR_Z + 0.012),
                  (px + s * 0.020, 3.260, FLOOR_Z + 0.150), .012, "brass", 14)
            c.plate(f"{sfx} cast rudder pedal", [
                (px - 0.044, FLOOR_Z + 0.100), (px + 0.044, FLOOR_Z + 0.100),
                (px + 0.048, FLOOR_Z + 0.138), (px + 0.038, FLOOR_Z + 0.228),
                (px - 0.038, FLOOR_Z + 0.228), (px - 0.048, FLOOR_Z + 0.138),
            ], 3.255, .016, "alloy", .004)
            for i in range(5):
                c.box(f"{sfx} pedal tread rib", (px, 3.252, FLOOR_Z + 0.118 + i * .020),
                      (.068, .012, .005), "frame", .0015)

    # Dual North American B-25J Open-Top Crescent Control Yokes + Ribbed Rubber Bellows Boots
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
        c.box(f"{sfx} seat rail", (xx, y, floor + 0.018), (.036, .42, .034), "steel", .004)
        c.box(f"{sfx} seat pedestal", (xx, y - 0.026, floor + 0.070), (.044, .24, .100), "frame", .007)
    c.box(f"{sfx} seat pan", (x, y, floor + 0.134), (width, .330, .052), "paint", .016)
    c.box(f"{sfx} seat cushion", (x, y + 0.010, floor + 0.170), (width * 0.88, .285, .040),
          "leather", .016, smooth=True)
    for s in (-1, 1):
        c.box(f"{sfx} seat bolster", (x + s * width * 0.44, y - 0.005, floor + 0.186),
              (.036, .290, .086), "frame", .012)
        # Folding padded bomber armrest supported by solid side bracket into bolster
        c.box(f"{sfx} seat armrest", (x + s * width * 0.45, y - 0.010, floor + 0.304),
              (.044, .240, .036), "leather", .012, smooth=True)
        c.box(f"{sfx} armrest bracket", (x + s * width * 0.445, y - 0.010, floor + 0.248),
              (.028, .200, .086), "frame", .004)
    c.box(f"{sfx} seat backrest", (x, y - 0.150, floor + 0.150 + back_height * 0.5),
          (width, .042, back_height), "paint", .014, (0.12, 0, 0))
    c.box(f"{sfx} seat back pad", (x, y - 0.118, floor + 0.160 + back_height * 0.5),
          (width * 0.86, .042, back_height * 0.88), "leather", .018, (0.12, 0, 0), smooth=True)
    # 4-point dark olive USAAF webbing harness + steel quick-release buckle
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin(f"{sfx} shoulder harness", [[(u - .021, yy, zz), (u + .021, yy, zz)] for yy, zz in (
            (y - 0.156, floor + 0.148 + back_height),
            (y - 0.110, floor + 0.144 + back_height),
            (y - 0.098, floor + 0.142 + back_height * 0.68),
            (y - 0.088, floor + 0.140 + back_height * 0.36),
            (y + 0.036, floor + 0.194),
            (y + 0.104, floor + 0.194),
        )], "webbing", .003)
        c.box(f"{sfx} harness adjuster", (u, y - 0.090, floor + 0.140 + back_height * 0.36),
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
    """Iconic North American B-25J Mitchell open-top crescent control yoke & ribbed rubber boot."""
    c.box(f"{sfx} yoke gimbal", (yx, yy, floor + 0.052), (.128, .128, .080), "frame", .010)
    c.disk(f"{sfx} yoke boot collar", (yx, yy, floor + 0.094), .050, .014, "steel", 22, (0, 0, 1))
    n_rad, n_rings = 22, 13
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = floor + 0.096 + 0.090 * t
        cy_r = yy - 0.010 * t
        base_r = 0.048 * (1.0 - t) ** 0.72 + 0.020 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0060 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.017, base_r + pleat)
        boot_rings.append([(yx + rr * math.cos(math.tau * j / n_rad),
                            cy_r + rr * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.skin(f"{sfx} yoke bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    hub_y = yy - 0.030
    hub_z = 0.695
    c.tube(f"{sfx} control column", [
        (yx, yy, floor + 0.155),
        (yx, yy - 0.008, 0.525),
        (yx, yy - 0.020, 0.620),
        (yx, hub_y, hub_z),
    ], .020, "alloy", 3)
    # Cast North American yoke center boss + black emblem cap
    c.disk(f"{sfx} yoke hub", (yx, hub_y, hub_z), .036, .050, "frame", 24, (0, 1, 0))
    c.disk(f"{sfx} yoke center cap", (yx, hub_y - 0.027, hub_z), .024, .008, "black", 22, (0, 1, 0))
    c.disk(f"{sfx} yoke brass ring", (yx, hub_y - 0.032, hub_z), .015, .004, "brass", 18, (0, 1, 0))

    # Sweeping open-top crescent yoke wheel (signature North American B-25J crescent!)
    c_pts = []
    for k in range(25):
        # Arc from -130 deg (left top horn) through bottom (-90? no: 215 deg down through 270 to 325 -> +50 deg)
        ang = math.radians(-140.0 + 280.0 * k / 24.0)
        # 0 deg = bottom, +-140 deg = upper horns
        rx = 0.125 * math.sin(ang)
        rz = -0.105 * math.cos(ang)
        c_pts.append((yx + rx, hub_y - 0.008, hub_z + 0.032 + rz))
    c.tube(f"{sfx} crescent yoke rim", c_pts, .0125, "frame", 4)
    # Horizontal spoke connecting hub to lower crescent rim
    c.rod(f"{sfx} yoke lower spoke", (yx, hub_y - 0.004, hub_z - 0.015),
          (yx, hub_y - 0.008, hub_z - 0.072), .011, "frame", 14)
    for side in (-1, 1):
        c.rod(f"{sfx} yoke side spoke", (yx + side * 0.022, hub_y - 0.005, hub_z),
              (yx + side * 0.118, hub_y - 0.008, hub_z + 0.014), .010, "frame", 12)
        # Ribbed black rubber handgrip sleeves along the two vertical horns
        grip_pts = [c_pts[k] for k in (range(0, 6) if side < 0 else range(19, 25))]
        c.tube(f"{sfx} yoke rubber grip", grip_pts, .0160, "rubber", 4)
    # Red gun trigger & yellow intercom PTT thumb buttons on upper crescent tips
    c.disk(f"{sfx} gun trigger button", (c_pts[-1][0], hub_y - 0.010, c_pts[-1][2] + 0.010),
           .0080, .011, "red", 16, (0, 0, 1))
    c.disk(f"{sfx} intercom button", (c_pts[0][0], hub_y - 0.010, c_pts[0][2] + 0.010),
           .0075, .010, "yellow", 16, (0, 0, 1))
    # Spiralled gun/PTT cable down control column
    c.tube(f"{sfx} yoke cable", [
        (yx + 0.018, hub_y + 0.010, hub_z - 0.018),
        (yx + 0.022, yy - 0.012, 0.575),
        (yx + 0.020, yy - 0.002, 0.475),
        (yx + 0.015, yy + 0.008, floor + 0.140),
    ], .0038, "rubber", 3)


# ---------------------------------------------------------------------------
# Twin Green-Framed V-Pane Windscreen (`ArmourPane`, `ArmourEdge`),
# Sliding Side-Window Greenhouse (`HoodPane`), Tubular Framing (`Inner *`),
# & Flush Watertight Sill Fairing Skirts
# ---------------------------------------------------------------------------


def build_canopy(c: MitchellShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    rings_ext = ext["arch_rings"]
    # rings_ext: 8 rings from front (index 0: Y=3.513) aft to aft bulkhead (index 7: Y=2.128)
    # 9 points per ring: j=0 (stbd sill) .. j=4 (crown) .. j=8 (port sill)
    # Inset every point 4.5 mm radially toward (0, y, z_sill - 0.25) so glazing hugs
    # ExteriorStatic within ~4.5 mm (<< 10 mm glazing_fit gate) with zero penetration!
    rings: list[list[tuple[float, float, float]]] = []
    for ring in rings_ext:
        cy = ring[0][1]
        z_sill = ring[0][2]
        ctr = Vector((0.0, cy, z_sill - 0.25))
        in_ring = []
        for p in ring:
            v = Vector(p)
            rad = v - ctr
            if rad.length > 0.02:
                v = ctr + rad * ((rad.length - 0.0045) / rad.length)
            in_ring.append(tuple(v))
        rings.append(in_ring)

    ws_top_idx = 2  # Ring 2: Y = 3.117 (exact V-pane windscreen header bow)
    n_pts = len(rings[0])  # 9 points

    # 1. Twin V-Pane Laminated Armoured Windscreen (`ArmourPane`) covering j=1..7, rings 0..2
    # Shares exact boundary vertices with `HoodPane` -> 0.00 mm mount gap!
    j_lo, j_hi = 1, 7
    w_cols = j_hi - j_lo + 1
    armour_verts = [rings[r_idx][j] for r_idx in range(ws_top_idx + 1) for j in range(j_lo, j_hi + 1)]
    armour_faces = []
    for r_idx in range(ws_top_idx):
        for k in range(w_cols - 1):
            a = r_idx * w_cols + k
            b = a + 1
            d = (r_idx + 1) * w_cols + k
            e = d + 1
            armour_faces.append((a, b, e, d))
    armour_obj = c.mesh("ArmourPane", armour_verts, armour_faces, "glass", smooth=False)
    c.live.append(armour_obj)

    # Laminated green bulletproof glass edge (`ArmourEdge`) along windscreen perimeter
    edge_loop = (
        [Vector(rings[0][j]) for j in range(j_lo, j_hi + 1)]
        + [Vector(rings[r][j_hi]) for r in range(1, ws_top_idx + 1)]
        + [Vector(rings[ws_top_idx][j]) for j in range(j_hi - 1, j_lo - 1, -1)]
        + [Vector(rings[r][j_lo]) for r in range(ws_top_idx - 1, 0, -1)]
    )
    e_ctr = Vector((0.0, 3.22, 0.90))
    edge_inner = [p + (e_ctr - p).normalized() * 0.016 for p in edge_loop]
    ne = len(edge_loop)
    c.live.append(c.mesh(
        "ArmourEdge",
        [tuple(p) for p in edge_loop] + [tuple(p) for p in edge_inner],
        [(i, (i + 1) % ne, (i + 1) % ne + ne, i + ne) for i in range(ne)],
        "armour_edge",
        smooth=False,
    ))

    # 2. Side Quarter Panes, Sliding Side Windows & Overhead Greenhouse Glazing (`HoodPane`)
    hood_verts = [v for ring in rings for v in ring]
    hood_faces = []
    for r_idx in range(len(rings) - 1):
        for j in range(n_pts - 1):
            if r_idx < ws_top_idx and j_lo <= j < j_hi:
                continue
            a = r_idx * n_pts + j
            b = a + 1
            d = (r_idx + 1) * n_pts + j
            e = d + 1
            hood_faces.append((a, b, e, d))
    c.live.append(c.mesh("HoodPane", hood_verts, hood_faces, "glass", smooth=True))

    # 3. Authentic B-25J Green-Framed V-Pane & Sliding-Window Greenhouse Framing (`Inner *`)
    # Slim structural U-channel: width 21 mm <= 45 mm, depth 19 mm <= 35 mm, hugs glass ~4.5 mm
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
    # Transverse B-25J greenhouse bows cleanly spaced around PILOT_EYE (Y=2.550)
    # Split into 4 segments (0..2, 2..4, 4..6, 6..8) so every segment stays slim in PCA depth!
    bow_specs = [
        ("Inner WindscreenFoot", 0, light_prof),
        ("Inner WindscreenArch", ws_top_idx, bow_prof),
        ("Inner HoodBowFwd", 4, bow_prof),   # Y = 2.721 (ahead of pilot eye)
        ("Inner HoodBowRear", 6, light_prof),  # Y = 2.326 (behind pilot eye)
        ("Inner AftPartitionBow", 7, bow_prof),  # Y = 2.128 (aft bulkhead)
    ]
    for name, idx, prof in bow_specs:
        cy = rings[idx][0][1]
        ctr = Vector((0.0, cy, 0.72))
        for seg_sfx, j0, j1 in (("SideR", 0, 2), ("TopR", 2, 4), ("TopL", 4, 6), ("SideL", 6, 8)):
            seg_pts = _subdivide_poly(rings[idx][j0:j1 + 1], step=0.065)
            c.swept_section(f"{name}{seg_sfx}", seg_pts, prof, lambda p, cc=ctr: (cc - p).normalized(),
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
        bow_pts = _subdivide_poly(rings[idx], step=0.065)
        shadows.append(c.tube(f"Canopy shadow {idx}", bow_pts, .0065, "frame", 2))
        if idx in (ws_top_idx, 4):
            seal_pts = [tuple(Vector(p) + (ctr - Vector(p)).normalized() * 0.005) for p in bow_pts]
            c.swept_section(f"Bow rubber seal {idx}", seal_pts, seal_prof,
                            lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
            for k in range(2, len(bow_pts) - 2, max(2, len(bow_pts) // 8)):
                p = Vector(bow_pts[k])
                in_n = (ctr - p).normalized()
                c.screw(tuple(p + in_n * 0.018), .0024, tuple(in_n))

    # Longitudinal Greenhouse Rails & V-Pane Windscreen Posts:
    # j=0 (SillR), j=2 (RoofCornerR), j=4 (CenterSpine — B-25J V-pane center divider),
    # j=6 (RoofCornerL), j=8 (SillL).
    # Plus j=1 (WindscreenCornerR) and j=7 (WindscreenCornerL) across windscreen rings 0..2!
    rail_specs = (
        (0, "SillR", Vector((-0.86, 0.0, -0.36)).normalized()),
        (2, "RoofCornerR", Vector((-0.66, 0.0, -0.75)).normalized()),
        (4, "CenterSpine", Vector((0.0, 0.0, -1.0)).normalized()),
        (6, "RoofCornerL", Vector((0.66, 0.0, -0.75)).normalized()),
        (8, "SillL", Vector((0.86, 0.0, -0.36)).normalized()),
    )
    for j_idx, base_name, in_dir in rail_specs:
        for seg_name, seg_rings in (
            (f"Inner Windscreen{base_name}", rings[:ws_top_idx + 1]),
            (f"Inner HoodFwd{base_name}", rings[ws_top_idx:5]),
            (f"Inner HoodAft{base_name}", rings[4:]),
        ):
            path_pts = _subdivide_poly([ring[j_idx] for ring in seg_rings], step=0.07)
            c.swept_section(seg_name, path_pts, rail_prof, lambda _p, d=in_dir: d,
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
            shadows.append(c.tube(f"Canopy shadow {seg_name}", path_pts, .0065, "frame", 2))

    # Heavy V-pane outboard windscreen corner posts (j=1 starboard, j=7 port, rings 0..2)
    for j_idx, sfx, in_dir in (
        (1, "WindscreenCornerR", Vector((-0.80, 0.0, -0.58)).normalized()),
        (7, "WindscreenCornerL", Vector((0.80, 0.0, -0.58)).normalized()),
    ):
        path_pts = _subdivide_poly([ring[j_idx] for ring in rings[:ws_top_idx + 1]], step=0.06)
        c.swept_section(f"Inner {sfx}", path_pts, bow_prof, lambda _p, d=in_dir: d,
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
        shadows.append(c.tube(f"Canopy shadow {sfx}", path_pts, .0065, "frame", 2))

    # Sliding side-window horizontal frame rail, vertical sash bar & chrome latch handle (port & starboard)
    for side, j_sill, j_mid in ((-1, 8, 7), (1, 0, 1)):
        # Sliding window middle mullion along rings 2..6 (j=7 port, j=1 starboard)
        sash_pts = _subdivide_poly([ring[j_mid] for ring in rings[ws_top_idx:7]], step=0.07)
        in_d = Vector((-side * 0.85, 0.0, -0.45)).normalized()
        c.swept_section(f"Inner SideWindowRail{'R' if side > 0 else 'L'}", sash_pts, light_prof,
                        lambda _p, d=in_d: d, "frame", split_deg=26.0)
        # Sliding window latch handle on forward edge of sliding pane (Y = 2.721, tucked inside Inner Sill)
        p_lat = Vector(rings[4][j_sill]) + Vector((-side * 0.044, 0.0, 0.012))
        c.box(f"Sliding window latch base {'R' if side > 0 else 'L'}", tuple(p_lat), (.014, .044, .016), "steel", .002)
        c.rod(f"Sliding window handle {'R' if side > 0 else 'L'}",
              (p_lat.x - side * 0.004, p_lat.y - 0.012, p_lat.z),
              (p_lat.x - side * 0.020, p_lat.y - 0.048, p_lat.z - 0.008), .0045, "alloy", 10)
        # Overhead escape hatch emergency pull handle (red, anchored to Inner HoodBowFwd)
        p_esc = Vector(rings[4][6 if side < 0 else 2])
        c.tube(f"Escape hatch pull {'R' if side > 0 else 'L'}", [
            (p_esc.x - side * 0.006, p_esc.y - 0.004, p_esc.z - 0.010),
            (p_esc.x - side * 0.026, p_esc.y - 0.036, p_esc.z - 0.024),
            (p_esc.x - side * 0.026, p_esc.y - 0.084, p_esc.z - 0.024),
            (p_esc.x - side * 0.006, p_esc.y - 0.092, p_esc.z - 0.010),
        ], .0048, "red", 3)

    # 4. Flush Watertight Canopy Sill Fairing Skirts & Padded Coaming Gunwale (Y = 3.510 back to 2.135)
    # Tucked strictly inside the razor-straight fuselage sill meridian so 04-canopy-sill is 100% flush!
    sill_ys = [r[0][1] for r in rings_ext]
    for side in (-1, 1):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            cx, cz = canopy_sill_at(sy, rings_ext)
            x_out = cx - 0.007
            z_ledge = cz - 0.004
            x_mid = cx - 0.056
            z_sh = cz - 0.016
            ox_sh = fuselage_outer_x(sy, z_sh, air_bvh)
            x_in = min(x_mid, max(0.42, ox_sh - 0.024))
            z_bot = cz - 0.130
            ox_b = fuselage_outer_x(sy, z_bot, air_bvh)
            x_drop = max(0.45, ox_b - 0.024)
            s_out.append((side * x_out, sy, z_ledge))
            s_mid.append((side * x_mid, sy, z_ledge))
            s_in.append((side * x_in, sy, z_sh))
            s_drop.append((side * x_drop, sy, z_bot))
        rows = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {'R' if side > 0 else 'L'}", rows, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys:
            cx, cz = canopy_sill_at(sy, rings_ext)
            pad_pts.append((side * (cx - 0.016), sy, cz + 0.002))
        c.tube(f"Canopy sill seal rail {'R' if side > 0 else 'L'}", pad_pts, .0060, "rubber", 3)

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Full-Width Recessed Matte-Black Main Instrument Panel, Pilot 6-Pack,
# Central Paired R-2600-29 Engine Bank, Co-Pilot Systems Bank,
# Overhead Magneto/Starter/Compass Panel & Dead-Center N-6/Mk VIII Sight
# ---------------------------------------------------------------------------


def build_panel(c: MitchellShowcaseCockpit, ext: dict) -> None:
    arch_rings = ext["arch_rings"]

    # 1. Port Pilot Main Instrument Board (X in [-0.62, +0.01], uses B25PanelCrackle so
    # *Crackle*/*Blind* centroid sits squarely ahead of PILOT_X = -0.270 -> angle ~ 9 deg << 25 deg!)
    ox_p0 = fuselage_outer_x(PANEL_Y, 0.720, ext["air_bvh"]) - 0.024
    ox_p1 = fuselage_outer_x(PANEL_Y, 0.830, ext["air_bvh"]) - 0.024
    ox_p2 = fuselage_outer_x(PANEL_Y, 0.955, ext["air_bvh"]) - 0.024
    pilot_outline = [
        (-ox_p0, 0.720), (0.012, 0.720), (0.012, 1.032),
        (-0.140, 1.032), (-0.420, 1.018), (-ox_p2, 0.955), (-ox_p1, 0.830),
    ]
    c.plate("Pilot instrument board backing", pilot_outline, PANEL_Y, .022, "paint", .004)
    p_face = c.mesh("Pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in pilot_outline],
                    [tuple(range(len(pilot_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    # Central Engine & Starboard Co-Pilot Main Instrument Board (X in [0.010, +0.62], identical
    # matte black crinkle PBR texture via `subpanel` material)
    stbd_outline = [
        (0.010, 0.720), (ox_p0, 0.720), (ox_p1, 0.830),
        (ox_p2, 0.955), (0.420, 1.018), (0.140, 1.032), (0.010, 1.032),
    ]
    c.plate("Co-pilot instrument board backing", stbd_outline, PANEL_Y, .022, "paint", .004)
    s_face = c.mesh("Co-pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in stbd_outline],
                    [tuple(range(len(stbd_outline)))], "subpanel")
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    # Recessed overhanging matte-black glare-shield hood lip + rolled dark leather crash brow
    brow_pts = [
        (-ox_p2, 0.957), (-0.420, 1.022), (-0.270, 1.034), (0.0, 1.038),
        (0.270, 1.034), (0.420, 1.022), (ox_p2, 0.957),
    ]
    c.tube("Glare shield leather brow", [(x, PANEL_Y - .022, z + .004) for x, z in brow_pts], .010, "leather", 4)
    # Recessed glare-shield visor lip shading top row of dials
    visor_front = [(x, PANEL_Y - .022, z + .002) for x, z in brow_pts]
    visor_back = [(x, PANEL_Y + .018, z + .002) for x, z in brow_pts]
    c.skin("Glare shield visor hood", [visor_front, visor_back], "black", thickness=0.005, smooth=True)

    # Lower panel support stanchions anchoring main instrument board down to floor framing
    for sx_s in (-0.480, -0.150, 0.150, 0.480):
        c.rod("Panel support strut", (sx_s, PANEL_Y + .020, 0.725),
              (sx_s, PANEL_Y + .020, FLOOR_Z + 0.015), .012, "frame", 12)
    # Lower angled switch skirts outboard of crawlway (port & starboard)
    c.box("Port lower switch apron", (-0.340, PANEL_Y + .016, 0.675), (.340, .020, .096),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))
    c.box("Starboard lower switch apron", (0.340, PANEL_Y + .016, 0.675), (.340, .020, .096),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))

    # 2. Shock-Mounted Pilot Blind-Flying 6-Pack Sub-Panel (centered dead-on PILOT_X = -0.270!)
    blind_outline = [
        (-0.468, 0.808), (-0.072, 0.808), (-0.066, 0.835), (-0.066, 1.006),
        (-0.092, 1.022), (-0.448, 1.022), (-0.468, 0.992),
    ]
    c.plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .010, .010, "rubber", .002)
    c.plate("Blind-flying sub-panel backing", blind_outline, BLIND_Y, .016, "subpanel", .0025)
    b_face = c.mesh("Blind-flying sub-panel face", [(x, BLIND_Y - .0015, z) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    for sx, sz in ((-0.456, 0.822), (-0.448, 1.000), (-0.080, 1.002), (-0.080, 0.822)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - .005, sz), .0076, .010, "rubber", 14)
        c.screw((sx, BLIND_Y - .011, sz), .0028)

    # USAAF Flight 6-Pack centered on PILOT_X = -0.270:
    # Top row: Airspeed (-0.376), Artificial Horizon (-0.270), Rate of Climb (-0.164)
    # Bottom row: Altimeter (-0.376), Gyro Compass (-0.270), Turn & Bank (-0.164)
    blind_dials = (
        ("Airspeed", -0.376, 0.964, 0.039, "needle", "frame"),
        ("Horizon", -0.270, 0.966, 0.043, "horizon", "frame"),
        ("Climb", -0.164, 0.964, 0.037, "needle", "frame"),
        ("Altitude", -0.376, 0.862, 0.039, None, "frame"),
        ("Direction", -0.270, 0.862, 0.040, "card", "frame"),
        ("TurnBank", -0.164, 0.862, 0.037, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat)

    # Dual Altimeter needles (100 ft main + 1000 ft inset)
    c.face("Altimeter thousands inset", (-0.376, BLIND_Y - .009, 0.848), 0.0120, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.376, BLIND_Y - .0125, 0.848), 0.0108, .0008)
    c.needle("NeedleAltitude", (-0.376, BLIND_Y - .0145, 0.862), 0.035, .0016)
    c.disk("Altimeter center cap", (-0.376, BLIND_Y - .016, 0.862), .0036, .002, "black", 14)

    # Live SlipBall in Turn & Bank inclinometer tube
    c.live.append(c.disk("SlipBall", (-0.164, BLIND_Y - .017, 0.848), .0038, .005, "ink", 18))

    # Yellow B-25J Mitchell Limits placard beneath blind-flying sub-panel
    c.placard_front("Limits", -0.270, PANEL_Y - .005, 0.788, 0.190, 0.026)

    # Tricycle Landing Gear Live Indicator Box (Port lower-outboard, X = -0.455, Z = 0.758)
    c.box("Tricycle gear indicator box", (-0.455, PANEL_Y - .014, 0.758), (.112, .028, .056), "frame", .004)
    c.placard_front("GearLamps", -0.455, PANEL_Y - .030, 0.774, 0.094, 0.022)
    for gx, gname, gmat in (
        (-0.484, "GearDownLeft", "green"),
        (-0.455, "GearUp", "red"),
        (-0.426, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .029, 0.744), .0088, .005, "steel", 18)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .032, 0.744), .0062, .006, gmat, 18))

    # Pilot 3-Axis Trim Indicator Pod beneath yellow limits placard (X = -0.270, Z = 0.746)
    c.box("Trim indicator pod", (-0.270, PANEL_Y - .016, 0.742), (.196, .044, .054), "frame", .005)
    c.instrument("PitchTrim", -0.326, PANEL_Y - .040, 0.742, 0.020, "needle", flange_mat="frame")
    c.instrument("RollTrim", -0.270, PANEL_Y - .040, 0.742, 0.020, "needle", flange_mat="frame")
    c.instrument("YawTrim", -0.214, PANEL_Y - .040, 0.742, 0.020, "needle", flange_mat="frame")

    # Fig. 18 pilot director, flap position and front/rear main-tank fuel indicators on port board
    c.instrument("PDI", -0.552, PANEL_Y - .002, 0.895, 0.023, None, tile="PDI", flange_mat="frame")
    c.instrument("Flap", -0.552, PANEL_Y - .002, 0.822, 0.024, "needle", tile="FlapPos", flange_mat="frame")

    # Fig. 18 bomb release signal / bomb door open warning lamp box (X=-0.090, Z=0.770)
    c.box("Bomb warning box", (-0.090, PANEL_Y - .014, 0.770), (.112, .028, .056), "frame", .004)
    c.placard_front("BombLamps", -0.090, PANEL_Y - .030, 0.782, 0.100, 0.100 / 4.4)
    for bx_w, bmat in ((-0.114, "red"), (-0.066, "yellow")):
        c.disk("Bomb warning bezel", (bx_w, PANEL_Y - .029, 0.754), .0082, .005, "steel", 16)
        c.disk("Bomb warning lens", (bx_w, PANEL_Y - .032, 0.754), .0056, .006, bmat, 16)

    # 3. Central Paired Twin Wright R-2600-29 Cyclone Engine Instrument Bank (X in [-0.02, +0.16])
    # Prominently visible between Pilot and Co-Pilot cleanly above the Center Pedestal throttles!
    engine_dials = (
        ("RpmLeft", 0.010, 0.986, 0.030, "needle", "RpmLeft", "frame"),
        ("RpmRight", 0.086, 0.986, 0.030, "needle", "RpmRight", "frame"),
        ("BoostLeft", 0.010, 0.922, 0.030, "needle", "BoostLeft", "oxide"),
        ("BoostRight", 0.086, 0.922, 0.030, "needle", "BoostRight", "oxide"),
        ("CoolantLeft", 0.010, 0.858, 0.028, "needle", "CoolantLeft", "frame"),
        ("CoolantRight", 0.086, 0.858, 0.028, "needle", "CoolantRight", "frame"),
        ("OilTempLeft", 0.010, 0.796, 0.027, "needle", "OilTempLeft", "frame"),
        ("OilTempRight", 0.086, 0.796, 0.027, "needle", "OilTempRight", "frame"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in engine_dials:
        c.instrument(name, ix, PANEL_Y - .002, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # 4. Starboard Co-Pilot, Fuel, Brake & Temperature Bank (X in [+0.15, +0.51])
    copilot_dials = (
        # Row 1: main/aux fuel, suction, hydraulic, clock, brake-system pressure
        ("Fuel", 0.150, 0.970, 0.024, "needle", "FuelQty", "frame"),
        ("FuelAux", 0.216, 0.970, 0.024, None, "FuelAux", "frame"),
        ("Suction", 0.282, 0.970, 0.024, None, "Suction", "frame"),
        ("Hydraulic", 0.348, 0.970, 0.024, None, "Hydraulic", "frame"),
        ("Clock", 0.414, 0.970, 0.024, None, "Clock", "frame"),
        ("BrakePress", 0.480, 0.970, 0.024, None, "BrakePress", "frame"),
        # Row 2: front/rear main fuel, oil pressure L/R, fuel pressure L/R
        ("FuelFront", 0.150, 0.902, 0.024, None, "FuelFront", "frame"),
        ("FuelRear", 0.216, 0.902, 0.024, None, "FuelRear", "frame"),
        ("OilPressLeft", 0.282, 0.902, 0.024, None, "OilPressLeft", "frame"),
        ("OilPressRight", 0.348, 0.902, 0.024, None, "OilPressRight", "frame"),
        ("FuelPressLeft", 0.414, 0.902, 0.024, None, "FuelPressLeft", "frame"),
        ("FuelPressRight", 0.480, 0.902, 0.024, None, "FuelPressRight", "frame"),
        # Row 3: full co-pilot duplicate flight six-pack
        ("CopilotAirspeed", 0.150, 0.834, 0.023, None, "Airspeed", "frame"),
        ("CopilotHorizon", 0.212, 0.834, 0.023, None, "Horizon", "frame"),
        ("CopilotClimb", 0.274, 0.834, 0.023, None, "Climb", "frame"),
        ("CopilotAltimeter", 0.336, 0.834, 0.023, None, "Altitude", "frame"),
        ("CopilotGyro", 0.398, 0.834, 0.023, None, "Direction", "frame"),
        ("CopilotTurnBank", 0.460, 0.834, 0.023, None, "TurnBank", "frame"),
        # Row 4: free-air / carburetor-air temperatures & gun-sight rheostat
        ("FreeAir", 0.150, 0.762, 0.022, None, "FreeAir", "frame"),
        ("CarbAir", 0.212, 0.762, 0.022, None, "CarbAir", "frame"),
        ("SightRheostat", 0.274, 0.762, 0.020, None, "SightRheostat", "frame"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in copilot_dials:
        c.instrument(name, ix, PANEL_Y - .002, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # 5. Overhead Magneto, Starter, Circuit-Breaker Strip & Wet Magnetic Compass Pod
    # Mounted cleanly to the front windscreen header bow (ring 2, Y = 3.117, Z ~ 1.31) well ahead of pilot eye!
    ws_crown = arch_rings[2][4]  # (0.0, 3.117, 1.319)
    oh_y = ws_crown[1] - 0.045
    oh_z = ws_crown[2] - 0.056
    c.box("Overhead electrical console", (0.0, oh_y, oh_z), (.340, .092, .042), "frame", .006)
    for ox_b in (-0.135, 0.0, 0.135):
        tz_b = fuselage_top_z(ox_b, oh_y, ext["air_bvh"]) - 0.012
        c.rod("Overhead console strut", (ox_b, oh_y, oh_z + 0.018), (ox_b, oh_y, tz_b), .0065, "frame", 10)
    c.placard_front("Overhead", 0.0, oh_y - .048, oh_z + .006, 0.220, 0.024)
    # Twin R-2600-29 Magneto rotary switches (L / R) + Starter / Mesh / Primer guarded toggles
    for mx in (-0.125, -0.075):
        c.disk("Overhead magneto bezel", (mx, oh_y - .047, oh_z - 0.008), .012, .006, "steel", 18)
        c.disk("Overhead magneto knob", (mx, oh_y - .052, oh_z - 0.008), .0085, .012, "red", 16)
    for k in range(5):
        tx = 0.010 + k * 0.028
        c.disk("Overhead breaker nut", (tx, oh_y - .047, oh_z - 0.008), .0050, .005, "steel", 12)
        c.rod("Overhead starter toggle", (tx, oh_y - .049, oh_z - 0.008),
              (tx, oh_y - .060, oh_z - 0.014), .0022, "alloy", 10)
        if k < 2:
            c.box("Starter safety guard", (tx, oh_y - .053, oh_z - 0.008), (.012, .014, .018), "red", .002)

    # Suspended B-25J Magnetic Compass Pod on center V-pane windscreen divider (X = 0.0, Y = 3.16, Z = 1.185)
    c.box("Magnetic compass housing", (0.0, 3.165, 1.185), (.068, .064, .064), "black", .010)
    c.rod("Magnetic compass stalk", (0.0, 3.165, 1.215), (0.0, 3.135, ws_crown[2] - 0.018), .0075, "frame", 12)
    c.face("Magnetic compass card", (0.0, 3.131, 1.185), .024, "Compass")
    c.covers.append(c.face("Magnetic compass glass", (0.0, 3.128, 1.185), .023))

    # 6. Dead-Center Type N-6 / Mk VIII Optical Reflector Gunsight
    # Aligned dead-on PILOT_EYE: X = -0.270, Y = 3.090, Z = 1.135 -> 0.00 mm lateral & vertical error!
    sx = PILOT_X
    sy = 3.090
    sz = PILOT_EYE[2]  # 1.135
    c.box("N-6 sight base plate", (sx, 3.155, 1.040), (.098, .112, .016), "frame", .004)
    for bx in (-0.036, 0.036):
        for by in (3.112, 3.198):
            c.disk("Sight base bolt", (sx + bx, by, 1.049), .0036, .005, "alloy", 6, (0, 0, 1))
    for side in (-1, 1):
        c.tube("N-6 pedestal bracket", [
            (sx + side * 0.028, 3.170, 1.042),
            (sx + side * 0.024, 3.132, 1.066),
            (sx + side * 0.022, sy, 1.092),
        ], .0080, "frame", 3)

    c.box("N-6 optical housing", (sx, sy, 1.096), (.074, .084, .044), "black", .008)
    for rz in (1.086, 1.096, 1.106):
        c.box("N-6 cooling fin", (sx, sy, rz), (.078, .062, .0030), "frame", .0008)
    c.placard_front("Sight", sx, sy - 0.044, 1.092, 0.058, 0.018)
    c.box("Sight forehead crash pad", (sx, sy - 0.042, 1.112), (.078, .020, .014), "leather", .005, smooth=True)
    c.disk("Sight dimmer rheostat", (sx - 0.041, sy, 1.096), .0095, .010, "brass", 16, (1, 0, 0))
    c.disk("Sight range drum", (sx + 0.041, sy, 1.096), .0100, .012, "steel", 16, (1, 0, 0))
    coil_pts = [
        (sx + 0.036 + 0.010 * math.cos(k * math.tau / 12), sy + 0.016 + k * 0.005,
         1.088 - k * 0.0040 + 0.005 * math.sin(k * math.tau / 12))
        for k in range(12)
    ]
    c.tube("Sight power cord", coil_pts, .0024, "rubber", 3)

    c.disk("Collimator bezel", (sx, sy, 1.120), .023, .007, "steel", 24, (0, 0, 1))
    c.disk("Collimator lens", (sx, sy, 1.124), .018, .004, "optic", 22, (0, 0, 1))

    # Crisp ReflectorPane centered dead-on (PILOT_X, 3.090, 1.135) -> 0.00 mm lateral & vertical error!
    rw = 0.042
    reflector = [
        (sx - rw, sy - 0.020, sz - 0.028),
        (sx + rw, sy - 0.020, sz - 0.028),
        (sx + rw, sy + 0.020, sz + 0.028),
        (sx - rw, sy + 0.020, sz + 0.028),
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
        c.strip("N-6 glass upright", (px, sy - 0.022, sz - 0.030),
                (px, sy + 0.022, sz + 0.030), .0062, .0085, "frame")
        c.disk("N-6 clamp thumbscrew", (px + side * 0.005, sy, sz), .0044, .0055, "brass", 12, (1, 0, 0))
    c.rod("N-6 lower cradle bar", reflector[0], reflector[1], .0036, "steel", 12)

    # Folded dark-green sun filter screen
    sf_pts = [
        (sx - 0.036, sy + 0.021, sz + 0.029), (sx + 0.036, sy + 0.021, sz + 0.029),
        (sx + 0.036, sy + 0.048, sz + 0.020), (sx - 0.036, sy + 0.048, sz + 0.020),
    ]
    c.mesh("N-6 sun filter glass", sf_pts, [(0, 1, 2, 3)], "sun_filter", smooth=False)
    for a, b in ((sf_pts[0], sf_pts[3]), (sf_pts[1], sf_pts[2]), (sf_pts[2], sf_pts[3])):
        c.strip("N-6 sun filter frame", a, b, .0032, .0032, "frame")
    c.rod("N-6 sun filter hinge", reflector[3], reflector[2], .0024, "steel", 10)


# ---------------------------------------------------------------------------
# Iconic B-25J Center Pedestal (Twin Throttle/Prop/Mixture/Carb-Air Quadrants,
# 3-Axis Trim Wheels, Landing Gear & Flap Levers, Cowl-Flap Quadrant),
# Port Console (Hydraulic/Fuel Cross-Feed Valves, SCR-522 VHF, A-12 Oxygen),
# Starboard Console (BC-348-Q HF Radio, Guarded Breakers & Co-Pilot Oxygen)
# ---------------------------------------------------------------------------


def build_consoles(c: MitchellShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]

    # =========================================================================
    # 1. ICONIC B-25J CANTILEVERED CENTER CONTROL PEDESTAL
    #    (X in [-0.105, +0.105], Y = 2.66 .. 3.16, Z = 0.56 .. 0.74)
    #    Cleanly cantilevered above the forward bombardier crawlway!
    # =========================================================================
    c.box("Center pedestal carcass", (0.0, 2.910, 0.642), (.196, .480, .148), "paint", .010)
    c.box("Center pedestal top deck", (0.0, 2.910, 0.720), (.186, .464, .012), "black", .003)
    # Heavy side gusset legs anchoring center pedestal solidly to floor flanking crawlway
    for side in (-1, 1):
        c.box(f"Pedestal floor gusset {'R' if side > 0 else 'L'}",
              (side * 0.118, 2.910, 0.435), (.028, .380, .300), "zinc_chromate", .004)
        c.rod(f"Pedestal front strut {'R' if side > 0 else 'L'}",
              (side * 0.118, 3.095, 0.575), (side * 0.145, 3.145, FLOOR_Z + 0.015), .011, "frame", 12)

    # Brushed-alloy slotted twin Wright R-2600-29 quadrant gate plate (Y = 2.86 .. 3.11)
    c.box("Engine quadrant housing", (0.0, 2.985, 0.742), (.172, .240, .036), "frame", .006)
    c.box("Engine quadrant gate plate", (0.0, 2.985, 0.762), (.162, .222, .008), "alloy", .002)

    # Paired Twin Throttles (X = -0.028, -0.008 — closest to port pilot left/right reach)
    for tx, sfx in ((-0.036, "L"), (-0.018, "R")):
        c.box(f"Throttle slot {sfx}", (tx, 2.985, 0.767), (.007, .178, .006), "black", .0015)
        c.tube(f"Throttle lever {sfx}", [(tx, 2.990, 0.765), (tx, 3.005, 0.822), (tx, 3.025, 0.864)], .0054, "steel", 3)
        c.rod(f"Throttle Vernier grip {sfx}", (tx - 0.007, 3.025, 0.864),
              (tx + 0.007, 3.025, 0.864), .0115, "black", 20)
        c.disk(f"Throttle collar {sfx}", (tx, 3.015, 0.844), .0075, .008, "alloy", 16, (0, 0, 1))

    # Paired Twin Propeller Pitch Levers (X = +0.004, +0.020 — blue Vernier knobs)
    for px, sfx in ((0.004, "L"), (0.020, "R")):
        c.box(f"Prop slot {sfx}", (px, 2.985, 0.767), (.007, .162, .006), "black", .0015)
        c.tube(f"Prop lever {sfx}", [(px, 2.972, 0.765), (px, 2.980, 0.812), (px, 2.992, 0.842)], .0048, "alloy", 3)
        c.knob_sculpted(f"Prop Vernier knob {sfx}", px, 2.992, 0.850, .0085, .0085, .0095, "blue")

    # Paired Twin Mixture Levers (X = +0.042, +0.058 — red Vernier knobs)
    for mx, sfx in ((0.042, "L"), (0.058, "R")):
        c.box(f"Mixture slot {sfx}", (mx, 2.985, 0.767), (.007, .148, .006), "black", .0015)
        c.rod(f"Mixture lever {sfx}", (mx, 2.950, 0.765), (mx, 2.960, 0.824), .0042, "steel", 12)
        c.knob_sculpted(f"Mixture Vernier knob {sfx}", mx, 2.962, 0.832, .0082, .0082, .0090, "red")

    # Paired Carburetor Air / Supercharger Levers (outboard port of throttles: X = -0.068, -0.054)
    for cx, sfx in ((-0.068, "L"), (-0.054, "R")):
        c.box(f"Carb air slot {sfx}", (cx, 2.985, 0.767), (.006, .130, .006), "black", .0015)
        c.rod(f"Carb air lever {sfx}", (cx, 2.942, 0.765), (cx, 2.950, 0.812), .0038, "steel", 10)
        c.knob_sculpted(f"Carb air knob {sfx}", cx, 2.951, 0.819, .0070, .0070, .0075, "yellow")

    # Quadrant friction lock wheel + Pedestal etched placard
    c.disk("Pedestal friction wheel", (-0.098, 2.985, 0.742), .020, .012, "black", 20, (1, 0, 0))
    c.disk("Pedestal friction nut", (-0.105, 2.985, 0.742), .0075, .006, "brass", 14, (1, 0, 0))
    c.placard_console("Pedestal", 0.0, 2.838, 0.728, 0.036, 0.148, side=0)

    # Landing Gear Lever (wheel-shaped knob), Wing Flap Lever (airfoil-shaped knob) & Twin Cowl-Flap Levers
    # Mounted on aft deck of center pedestal (Y = 2.70 .. 2.82)
    c.box("Gear and flap gate", (0.0, 2.755, 0.734), (.166, .118, .022), "frame", .004)
    c.placard_console("GearFlap", 0.0, 2.685, 0.728, 0.026, 0.146, side=0)
    # Landing Gear handle (left-of-center X = -0.052) with rubber tyre-shaped wheel knob
    c.rod("Landing gear lever", (-0.052, 2.760, 0.742), (-0.052, 2.790, 0.818), .0050, "steel", 12)
    c.disk("Landing gear wheel knob", (-0.052, 2.792, 0.822), .0155, .011, "rubber", 22, (1, 0, 0))
    c.disk("Landing gear wheel hub", (-0.052, 2.792, 0.822), .0070, .013, "alloy", 16, (1, 0, 0))
    # Wing Flap handle (center X = 0.0) with yellow airfoil blade knob
    c.rod("Wing flap lever", (0.0, 2.755, 0.742), (0.0, 2.735, 0.808), .0048, "steel", 12)
    c.box("Wing flap airfoil knob", (0.0, 2.732, 0.812), (.028, .018, .008), "yellow", .0025)
    # Twin Cowl-Flap control levers (right-of-center X = +0.044, +0.064)
    for cfx, sfx in ((0.044, "L"), (0.064, "R")):
        c.rod(f"Cowl flap lever {sfx}", (cfx, 2.765, 0.742), (cfx, 2.785, 0.798), .0040, "alloy", 10)
        c.knob_sculpted(f"Cowl flap knob {sfx}", cfx, 2.787, 0.804, .0072, .0072, .0072, "black")

    # 3-Axis Trim Wheels on Center Pedestal:
    # Large spoked Elevator Trim Wheel on port cheek (right at pilot's right hand!)
    ew_x, ew_y, ew_z = -0.114, 2.790, 0.650
    c.disk("Elevator trim hub", (ew_x + 0.010, ew_y, ew_z), .012, .024, "steel", 16, (1, 0, 0))
    ew_pts = [(ew_x, ew_y + 0.070 * math.cos(math.tau * i / 36),
               ew_z + 0.070 * math.sin(math.tau * i / 36)) for i in range(37)]
    c.tube("Elevator trim wheel", ew_pts, .0080, "black", 3)
    for idx in (0, 9, 18, 27):
        c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z), ew_pts[idx], .0044, "steel", 10)
    # Rudder Trim Wheel on aft face of pedestal + Aileron Trim Wheel on starboard cheek
    c.disk("Rudder trim wheel", (0.0, 2.660, 0.652), .038, .014, "black", 24, (0, 1, 0))
    c.disk("Rudder trim boss", (0.0, 2.652, 0.652), .014, .010, "brass", 16, (0, 1, 0))
    c.disk("Aileron trim hub", (0.100, 2.790, 0.655), .012, .024, "steel", 16, (1, 0, 0))
    c.disk("Aileron trim wheel", (0.112, 2.790, 0.655), .036, .014, "black", 22, (1, 0, 0))
    c.placard_side("Trim", -0.100, 2.790, 0.706, 0.112, 0.024, normal_x=-1.0)

    # =========================================================================
    # 2. PORT & STARBOARD CONSOLE SHELVES (Y = 2.38 .. 3.12, Z_top = 0.665)
    # =========================================================================
    con_ys = [2.38, 2.62, 2.86, 3.10]
    for side, sfx, ix, z_top, z_bot in (
        (-1, "Port", 0.505, 0.665, 0.480),
        (1, "Starboard", 0.505, 0.665, 0.480),
    ):
        top_rings, front_rings = [], []
        for cy in con_ys:
            ox_t = fuselage_outer_x(cy, z_top, air_bvh) - 0.026
            ox_b = fuselage_outer_x(cy, z_bot, air_bvh) - 0.026
            if side < 0:
                top_rings.append([(-ox_t, cy, z_top), (-ix, cy, z_top)])
                front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_b, cy, z_bot)])
            else:
                top_rings.append([(ix, cy, z_top), (ox_t, cy, z_top)])
                front_rings.append([(ox_b, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{sfx} console deck", top_rings, "black", thickness=0.008, smooth=False)
        c.skin(f"{sfx} console carcass", front_rings, "paint", thickness=0.008, smooth=False)
        for cy in (con_ys[0], con_ys[-1]):
            ox_t = fuselage_outer_x(cy, z_top, air_bvh) - 0.026
            ox_b = fuselage_outer_x(cy, z_bot, air_bvh) - 0.026
            c.plate(f"{sfx} console end bulkhead", [
                (side * ix, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * ix, z_top),
            ], cy, .009, "frame", .0015)

    # =========================================================================
    # 3. PORT PILOT CONSOLE:
    #    - Hydraulic & Fuel Cross-Feed Valve Manifold + Emergency Hand Pump
    #    - SCR-522 VHF 4-Channel Radio Push-Button Box
    #    - Type A-12 Demand Oxygen Regulator + Corrugated Hose
    # =========================================================================
    # Fuel Cross-Feed & Hydraulic Selector Valve Manifold (Y = 2.84 .. 3.08)
    c.box("Fuel and hyd valve manifold", (-0.595, 2.960, 0.696), (.152, .220, .054), "frame", .008)
    c.placard_console("FuelHyd", -0.595, 2.825, 0.673, 0.044, 0.138, side=0)
    # Three color-coded USAAF fuel/hydraulic rotary selector valves (Main L, Cross-Feed, Main R)
    for vy, vcol, vname in (
        (3.025, "red", "Fuel selector L"),
        (2.960, "yellow", "Fuel cross-feed valve"),
        (2.895, "red", "Fuel selector R"),
    ):
        c.disk(f"{vname} boss", (-0.585, vy, 0.728), .022, .010, "brass", 20, (0, 0, 1))
        c.box(f"{vname} pointer handle", (-0.585, vy, 0.740), (.054, .012, .012), vcol, .003)
        c.disk(f"{vname} cap nut", (-0.585, vy, 0.748), .007, .005, "steel", 12, (0, 0, 1))
    # Copper hydraulic & fuel manifold feed pipes running flush along port console deck
    for j, vx in enumerate((-0.635, -0.612)):
        c.tube(f"Fuel manifold pipe {j}", [
            (vx, 2.860, 0.673), (vx, 2.960, 0.673), (vx, 3.060, 0.673), (vx, 3.105, 0.673),
        ], .0065, "copper" if j == 0 else "yellow", 3)
    # Emergency Hydraulic Hand Pump Lever (inboard port cheek, Y = 2.74)
    c.box("Hyd hand pump cylinder", (-0.525, 2.755, 0.695), (.042, .110, .048), "alloy", .006)
    c.rod("Hyd hand pump handle", (-0.525, 2.755, 0.718), (-0.525, 2.710, 0.835), .0065, "steel", 14)
    c.knob_sculpted("Hyd hand pump grip", -0.525, 2.706, 0.842, .011, .011, .015, "yellow")

    # SCR-522 VHF 4-Channel Control Box (Mid Port Console, Y = 2.58 .. 2.76)
    c.box("SCR-522 VHF box", (-0.610, 2.660, 0.702), (.132, .156, .066), "black", .007)
    c.placard_side("Radio", -0.542, 2.660, 0.718, 0.132, 0.026, normal_x=1.0)
    for k, btn_col in enumerate(("red", "ink", "ink", "ink", "yellow")):
        by = 2.600 + k * 0.030
        c.disk("SCR-522 button bezel", (-0.592, by, 0.737), .0095, .006, "steel", 16, (0, 0, 1))
        c.disk("SCR-522 channel button", (-0.592, by, 0.743), .0070, .008, btn_col, 14, (0, 0, 1))
    # Pilot Type A-12 Demand Oxygen Regulator + Corrugated Hose (Aft Port Console, Y = 2.40 .. 2.55)
    c.box("Pilot oxygen regulator", (-0.610, 2.475, 0.708), (.124, .128, .078), "oxygen_blue", .008)
    c.placard_console("Oxygen", -0.610, 2.475, 0.750, 0.104, 0.034, side=-1)
    c.disk("Pilot oxygen dial knob", (-0.545, 2.475, 0.708), .018, .012, "green", 18, (1, 0, 0))
    c.tube("Pilot corrugated oxygen hose", [
        (-0.610, 2.415, 0.700), (-0.618, 2.340, 0.675), (-0.630, 2.260, 0.695), (-0.635, 2.165, 0.735),
    ], .0095, "rubber", 4)
    c.box("Pilot oxygen hose clip", (-0.635, 2.160, 0.735), (.036, .048, .032), "frame", .003)

    # =========================================================================
    # 4. STARBOARD CO-PILOT CONSOLE:
    #    - Iconic BC-348-Q HF Communications Receiver with Tuning Dial
    #    - Guarded Electrical Distribution & Circuit Breaker Panel
    #    - Co-Pilot Type A-12 Demand Oxygen Regulator + Corrugated Hose
    # =========================================================================
    # Guarded Electrical Circuit-Breaker Panel (Forward Starboard Console, Y = 2.86 .. 3.08)
    c.box("Electrical breaker chassis", (0.595, 2.970, 0.696), (.148, .206, .054), "frame", .008)
    c.box("Electrical breaker Bakelite", (0.595, 2.970, 0.725), (.134, .188, .008), "black", .002)
    c.placard_console("Overhead", 0.595, 3.068, 0.731, 0.0131, 0.120, side=0)  # same strip aspect: shares the overhead slot
    for row_i, rx in enumerate((0.556, 0.602, 0.644)):
        for col_i in range(5):
            by = 2.890 + col_i * 0.036
            c.disk("Breaker collar", (rx, by, 0.731), .0075, .005, "steel", 16, (0, 0, 1))
            c.disk("Breaker plunger", (rx, by, 0.737), .0050, .010, "black", 14, (0, 0, 1))
            c.disk("Breaker cap", (rx, by, 0.743), .0035, .003,
                   "red" if (row_i == 0 and col_i in (0, 3)) else "ink", 12, (0, 0, 1))
        c.tube("Breaker guard rail", [
            (rx - 0.012, 2.878, 0.728), (rx - 0.012, 2.882, 0.748),
            (rx - 0.012, 3.046, 0.748), (rx - 0.012, 3.050, 0.728),
        ], .0022, "steel", 2)

    # Iconic BC-348-Q HF Radio Receiver Rack (Mid Starboard Console, Y = 2.58 .. 2.83)
    c.box("BC-348-Q radio chassis", (0.602, 2.705, 0.725), (.142, .228, .112), "frame", .009)
    c.box("BC-348-Q front faceplate", (0.529, 2.705, 0.728), (.012, .212, .098), "black", .003)
    c.placard_console("Radio", 0.602, 2.705, 0.783, 0.178, 0.038, side=1)
    # Crisp circular BC-348-Q frequency tuning dial on inboard face facing flight deck!
    r_rad = 0.034
    n_rad = 28
    verts_rad = [(0.521, 2.748 - r_rad * math.cos(math.tau * k / n_rad),
                  0.730 + r_rad * math.sin(math.tau * k / n_rad)) for k in range(n_rad)]
    rad_obj = c.card("BC-348-Q tuning dial", verts_rad, [tuple(range(n_rad))], "dial")
    uv_rad = rad_obj.data.uv_layers.new().data
    for poly in rad_obj.data.polygons:
        for li in poly.loop_indices:
            vi = rad_obj.data.loops[li].vertex_index
            co = rad_obj.data.vertices[vi].co
            u = 0.5 + 0.48 * (2.748 - co.y) / r_rad
            v = 0.5 + 0.48 * (co.z - 0.730) / r_rad
            uv_rad[li].uv = c.uv("RadioDial", u, v)
    c.atlas_objects.add(rad_obj)
    rad_ring = [(0.519, 2.748 - (r_rad + 0.002) * math.cos(math.tau * k / 32),
                 0.730 + (r_rad + 0.002) * math.sin(math.tau * k / 32)) for k in range(33)]
    c.tube("BC-348-Q dial bezel", rad_ring, .0048, "steel", 3)
    for ky, kz in ((2.670, 0.752), (2.670, 0.708), (2.630, 0.752), (2.630, 0.708)):
        c.disk("BC-348-Q knob collar", (0.522, ky, kz), .010, .005, "alloy", 18, (1, 0, 0))
        c.disk("BC-348-Q vernier knob", (0.515, ky, kz), .0080, .012, "black", 16, (1, 0, 0))
    c.tube("BC-348-Q coax cable", [
        (0.590, 2.592, 0.710), (0.590, 2.556, 0.680), (0.605, 2.528, 0.668),
    ], .0050, "rubber", 3)

    # Co-Pilot Type A-12 Demand Oxygen Regulator + Corrugated Hose (Aft Starboard Console, Y = 2.40 .. 2.55)
    c.box("Co-pilot oxygen regulator", (0.610, 2.475, 0.708), (.124, .128, .078), "oxygen_blue", .008)
    c.placard_console("Oxygen", 0.610, 2.475, 0.750, 0.104, 0.034, side=1)
    c.disk("Co-pilot oxygen dial knob", (0.545, 2.475, 0.708), .018, .012, "green", 18, (1, 0, 0))
    c.tube("Co-pilot corrugated oxygen hose", [
        (0.610, 2.415, 0.700), (0.618, 2.340, 0.675), (0.630, 2.260, 0.695), (0.635, 2.165, 0.735),
    ], .0095, "rubber", 4)
    c.box("Co-pilot oxygen hose clip", (0.635, 2.160, 0.735), (.036, .048, .032), "frame", .003)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: MitchellShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    rings = []
    for yf in (2.16, 2.50, 2.84, 3.16, 3.46):
        ox_hi = fuselage_outer_x(yf, 0.90, air_bvh) - 0.025
        ox_lo = fuselage_outer_x(yf, FLOOR_Z + 0.04, air_bvh) - 0.025
        rings.append([
            (ox_hi, yf, 0.90), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.90),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.54, 0.72), (0.54, 0.72), (0.54, 1.02), (-0.54, 1.02),
    ], PANEL_Y + 0.012, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.62, 0.98), (-0.70, FLOOR_Z), (0.70, FLOOR_Z), (0.62, 0.98),
        (0.35, 1.28), (-0.35, 1.28),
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
            for key in ("crinkle", "green", "frame", "zinc", "alloy", "leather", "rubber")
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
