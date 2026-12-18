"""Build the showcase Martin B-26B Marauder flight-deck cockpit (USAAF 9th AF PN-O, June 1944).

Fitted directly to `b26b_lod0.glb` exterior BVHs (`ExteriorStatic`: airframe, bulbous
greenhouse canopy, stepped windscreen) so the side-by-side medium-bomber flight deck —
port pilot station (`X = -0.270 m`) & starboard co-pilot station (`X = +0.270 m`), USAAF
ANA 611 Interior Green sidewalls, Zinc Chromate Yellow-Green (ANA 603) structural ribs &
floor pans, canted matte-black crinkle instrument shroud & panel with shock-mounted 6-pack
and central paired twin Pratt & Whitney R-2800-43 Double Wasp engine bank, dead-center
N-3B / N-6 optical reflector gunsight (`0.00 mm` lateral & vertical offset), dual Martin
open-top control yokes & cast aluminium rudder pedals, cantilevered Center Pedestal (twin
throttle / Curtiss Electric prop / mixture / 2-speed supercharger blower quadrants, 3-axis
trim wheels, landing gear wheel & flap airfoil levers, twin cowl-flap controls), port
hydraulic/fuel cross-feed valves + SCR-522 VHF radio + emergency hand pump + A-12 oxygen,
starboard BC-348 HF receiver + guarded electrical circuit-breaker panel + A-12 oxygen,
overhead magneto / starter / breaker strip & magnetic compass pod, iconic bulbous curved
Martin laminated windscreen & overhead escape hatch framing, forward bombardier crawlway
tunnel hint (with forward bombardier nose glazing visible ahead), and aft olive-green
armoured seat/radio bulkhead — seals cleanly with zero exterior skin penetration and zero
floating parts while preserving every live node and material contract expected by
`FighterCockpit.cs` (`Fit.Marauder`).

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
# Authoritative Martin B-26B Marauder Flight-Deck Coordinates (Blender Frame)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG.
# ---------------------------------------------------------------------------

PILOT_X = -0.270
COPILOT_X = 0.270
PILOT_EYE = (-0.270, 1.750, 1.198)
FLOOR_Z = 0.300
PANEL_Y = 2.165
BLIND_Y = 2.148
PANEL_TILT_DEG = 14.0  # Tilted upward toward pilot eye for ergonomic reading & low parallax
PANEL_REF_Z = 0.900    # Pivot Z for panel tilt
AFT_BULKHEAD_Y = 1.380
FWD_FIREWALL_Y = 2.530


def _panel_y_at(z: float, base_y: float = PANEL_Y) -> float:
    """Return Y on the 12-deg canted instrument panel plane at height z (higher z leans aft -Y?
    No: tilting the face UPWARD (+Z) means the TOP leans FORWARD (+Y) and BOTTOM leans AFT (-Y),
    so the face normal is (0, -cos(t), +sin(t)) pointing directly toward PILOT_EYE!)."""
    return base_y + (z - PANEL_REF_Z) * math.tan(math.radians(PANEL_TILT_DEG))


# ---------------------------------------------------------------------------
# 2048x2048 Showcase B-26B Twin Pratt & Whitney R-2800-43 Double Wasp Atlas
# Calibrated 1:1 to FighterCockpit.cs Fit.Marauder sweeps (MPH, FT, FPM, RPM,
# MAP inHg, CHT °C, Oil °C, 3-axis trim).
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "b26b"
ART_PX = 512

# Exact UsClimbMarks & ClimbAngles from FighterCockpit.cs (1000 ft/min)
US_CLIMB_MARKS = ("6", "4", "2", "1", "0", "1", "2", "4", "6")
US_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# (title, unit, marks, angles_cw_from_12, minor_divisions)
B26_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.Marauder: Linear(mph, 0, 400, -144, 144)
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
    # FighterCockpit.cs Fit.Marauder: Linear(rpm, 0, 3500, -135, 135) — R-2800-43 Double Wasp
    "RpmLeft": ("TACHOMETER L", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "RpmRight": ("TACHOMETER R", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                 tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    # FighterCockpit.cs Fit.Marauder: Linear(map, 10, 60, -135, 135) — R-2800-43 (max 44 inHg)
    "BoostLeft": ("MAN PRESS L", "IN. HG", (10, 20, 30, 40, 50, 60),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "BoostRight": ("MAN PRESS R", "IN. HG", (10, 20, 30, 40, 50, 60),
                   tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    # FighterCockpit.cs Fit.Marauder: Linear(chtC, 0, 300, -135, 135)
    "CoolantLeft": ("CYL HEAD L", "°C", (0, 50, 100, 150, 200, 250, 300),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "CoolantRight": ("CYL HEAD R", "°C", (0, 50, 100, 150, 200, 250, 300),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    # FighterCockpit.cs Fit.Marauder: Linear(oilC, 0, 120, -135, 135)
    "OilTempLeft": ("OIL TEMP L", "°C", (0, 20, 40, 60, 80, 100, 120),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTempRight": ("OIL TEMP R", "°C", (0, 20, 40, 60, 80, 100, 120),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    # AN 01-35EB-1 Fig. 55 oil pressure gauge is 0-200 psi (not 0-100)
    "OilPressLeft": ("OIL PRESS L", "P.S.I.", (0, 50, 100, 150, 200),
                     (-135, -67.5, 0, 67.5, 135), 5),
    "OilPressRight": ("OIL PRESS R", "P.S.I.", (0, 50, 100, 150, 200),
                      (-135, -67.5, 0, 67.5, 135), 5),
    # Fig. 55 fuel pressure (0-25 psi) and cowl-flap gauge, plus Fig. 18-class auxiliary items
    "FuelPressLeft": ("FUEL PRESS L", "P.S.I.", (0, 5, 10, 15, 20, 25),
                      (-135, -81, -27, 27, 81, 135), 5),
    "FuelPressRight": ("FUEL PRESS R", "P.S.I.", (0, 5, 10, 15, 20, 25),
                       (-135, -81, -27, 27, 81, 135), 5),
    "CowlFlap": ("COWL FLAPS", "OPEN / CLOSED", ("OPEN", "1/4", "1/2", "3/4", "CLOSED"),
                 (-135, -67.5, 0, 67.5, 135), 5),
    "FuelFront": ("FRONT MAIN", "U.S. GAL", (0, 50, 100, 150, 200, 250),
                  (-135, -81, -27, 27, 81, 135), 5),
    "FuelRear": ("REAR MAIN", "U.S. GAL", (0, 50, 100, 150, 200, 250),
                 (-135, -81, -27, 27, 81, 135), 5),
    "FuelAux": ("AUX TANKS", "U.S. GAL", (0, 150, 300, 450, 600),
                (-135, -67.5, 0, 67.5, 135), 5),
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
    "FuelQty": ("FUEL QTY", "U.S. GAL", (0, 250, 500, 750, 1000),
                (-135, -67.5, 0, 67.5, 135), 5),
    "Suction": ("SUCTION", "IN. HG", (0, 2, 4, 6, 8, 10),
                tuple(-135 + 270 * i / 5 for i in range(6)), 4),
    "Hydraulic": ("HYD PRESS", "P.S.I.", (0, 500, 1000, 1500),
                  (-135, -45, 45, 135), 5),
    "PitchTrim": ("ELEV TRIM", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AIL TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUD TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "RadioDial": ("BC-348", "KC / MC", (200, 500, 1.5, 3.5, 6.0, 12.0, 18.0),
                  tuple(-135 + 270 * i / 6 for i in range(7)), 4),
}

B26_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # Airspeed 0-400 mph: green 114-282 (-62..+59), yellow 282-350 (+59..+108), red 350-400 (+108..+144)
    "Airspeed": [(-62, 59, (58, 152, 68)), (59, 108, (218, 172, 42)), (108, 144, (202, 46, 36))],
    # R-2800-43 RPM 0-3500: green 1600-2300 (-12..+42), yellow 2300-2600 (+42..+66), red 2600-3500 (+66..+135)
    "RpmLeft": [(-12, 42, (58, 152, 68)), (42, 66, (218, 172, 42)), (66, 135, (202, 46, 36))],
    "RpmRight": [(-12, 42, (58, 152, 68)), (42, 66, (218, 172, 42)), (66, 135, (202, 46, 36))],
    # R-2800-43 MAP 10-60 inHg: green 24-38 (-59..+16), yellow 38-44 (+16..+49), red 44-60 (+49..+135)
    "BoostLeft": [(-59, 16, (58, 152, 68)), (16, 49, (218, 172, 42)), (49, 135, (202, 46, 36))],
    "BoostRight": [(-59, 16, (58, 152, 68)), (16, 49, (218, 172, 42)), (49, 135, (202, 46, 36))],
    # CHT 0-300 C: green 120-232 (-27..+74), yellow 232-260 (+74..+99), red 260-300 (+99..+135)
    "CoolantLeft": [(-27, 74, (58, 152, 68)), (74, 99, (218, 172, 42)), (99, 135, (202, 46, 36))],
    "CoolantRight": [(-27, 74, (58, 152, 68)), (74, 99, (218, 172, 42)), (99, 135, (202, 46, 36))],
    # Oil Temp 0-120 C: green 40-80 (-45..+45), yellow 80-95 (+45..+79), red 95-120 (+79..+135)
    "OilTempLeft": [(-45, 45, (58, 152, 68)), (45, 79, (218, 172, 42)), (79, 135, (202, 46, 36))],
    "OilTempRight": [(-45, 45, (58, 152, 68)), (45, 79, (218, 172, 42)), (79, 135, (202, 46, 36))],
    "OilPressLeft": [(-135, -67.5, (202, 46, 36)), (-54, 27, (58, 152, 68))],
    "OilPressRight": [(-135, -67.5, (202, 46, 36)), (-54, 27, (58, 152, 68))],
    "FuelPressLeft": [(-135, -54, (202, 46, 36)), (-5, 81, (58, 152, 68))],
    "FuelPressRight": [(-135, -54, (202, 46, 36)), (-5, 81, (58, 152, 68))],
    "FuelFront": [(-135, -95, (202, 46, 36))],
    "FuelRear": [(-135, -95, (202, 46, 36))],
    "FuelAux": [(-135, -100, (202, 46, 36))],
    "BrakePress": [(-18, 63, (58, 152, 68))],
    "FreeAir": [(-45, 45, (58, 152, 68))],
    "CarbAir": [(-27, 27, (58, 152, 68))],
    "FuelQty": [(-135, -100, (202, 46, 36))],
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
    "RadioDial": "SC BC-348",
}

# Authentic Martin B-26B Marauder etched placards: (line1, line2, aspect, style)
B26_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Sight": ("TYPE N-3B / N-6 REFLECTOR", "4x .50 CAL M2 PACKAGE GUNS", 3.2, "dark"),
    "Limits": ("MARTIN B-26B MARAUDER · PN-O", "2x R-2800-43 · VNE 350 MPH · 44 IN HG", 7.31, "yellow"),
    "Pedestal": ("R-2800-43 ENGINE PEDESTAL", "THROTTLE · PROP · MIX · SUPERCHARGER", 4.63, "dark"),
    "Trim": ("3-AXIS TRIM CONTROLS", "ELEVATOR · RUDDER · AILERON", 4.67, "dark"),
    "GearFlap": ("TRICYCLE GEAR · WING FLAPS", "UP / DN · 1000 PSI HYD · COWL FLAPS", 6.08, "dark"),
    "GearLamps": ("TRICYCLE GEAR", "L  ·  UP  ·  R", 4.27, "dark"),
    "FuelHyd": ("FUEL CROSS-FEED & HYD", "MAIN · AUX · X-FEED · EMERG PUMP", 3.6, "red"),
    "Radio": ("SCR-522 VHF / BC-348 HF", "A · B · C · D · INTERPHONE", 4.6, "dark"),
    "Overhead": ("MAGNETO · STARTER · BREAKERS", "R-2800 L/R · PRIMER · MESH · BATT · GEN", 11.67, "dark"),
    "Oxygen": ("TYPE A-12 DEMAND OXYGEN", "AUTO-MIX · 100% · EMERG", 2.72, "blue"),
    "BombLamps": ("BOMB RELEASE · DOORS OPEN", "RELEASE SIGNAL  ·  DOOR OPEN", 4.4, "red"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(B26_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(B26_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_b26b_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Martin B-26B Twin R-2800-43 dial & placard atlas."""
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

    for idx, (name, spec) in enumerate(B26_DIALS.items()):
        rng = random.Random(idx * 197 + 2626)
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

        for a0, a1, col in B26_ARCS.get(name, ()):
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

        elif name in {"OilPressLeft", "OilPressRight", "FuelQty", "FuelFront", "FuelRear", "FuelAux",
                      "FuelPressLeft", "FuelPressRight", "CowlFlap", "BrakePress", "FreeAir", "CarbAir",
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
                    "OilPressLeft": 24.0, "OilPressRight": 26.0,
                    "FuelQty": 78.0, "FuelFront": 70.0, "FuelRear": 72.0, "FuelAux": 78.0,
                    "FuelPressLeft": 26.0, "FuelPressRight": 28.0, "CowlFlap": 45.0,
                    "BrakePress": 42.0, "FreeAir": 0.0, "CarbAir": -6.0,
                    "Suction": -27.0, "Hydraulic": 45.0, "SightRheostat": 18.0,
                }[name]
                px1, py1 = dial_pt(ang_park, 174)
                px0, py0 = dial_pt(ang_park + 180, 36)
                draw.line((px0, py0, px1, py1), fill=ink, width=8)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip


    for name, (l1, l2, aspect, style) in B26_PLACARDS.items():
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

    rng = np.random.default_rng(19440626)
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

    # 3. USAAF Dull Dark Green (ANA 606) windscreen & bulbous greenhouse framing (#3b4e32)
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
# Exterior LOD0 BVH & Exact Greenhouse Canopy Ring Extraction (`ExteriorStatic`)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import b26b_lod0.glb once to extract airframe, glass, and full hull BVHs + exact canopy glass rings."""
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

    # Extract exact 5-ring CanopyGlass upper arch (Y = 2.15, 1.95, 1.75, 1.55, 1.35),
    # 11 points per ring: j=0 starboard sill (+0.976) -> j=5 crown (0.0) -> j=10 port sill (-0.976).
    glass_idx = mats.index("glass")
    by_y: dict[float, list[tuple[float, float, float]]] = {}
    seen: dict[float, set[tuple[int, int]]] = {}
    for p in obj.data.polygons:
        if p.material_index != glass_idx:
            continue
        p_verts = [wverts[vi] for vi in p.vertices]
        if any(not (1.30 <= v.y <= 2.20) for v in p_verts):
            continue
        # Exclude Windscreen polys (whose verts have Z < 1.095 or |X| == 0.56)
        if any(v.z < 1.095 for v in p_verts):
            continue
        for v in p_verts:
            yk = round(v.y, 3)
            key_xz = (int(round(v.x * 10000)), int(round(v.z * 10000)))
            s = seen.setdefault(yk, set())
            if key_xz not in s:
                s.add(key_xz)
                by_y.setdefault(yk, []).append((float(v.x), float(v.y), float(v.z)))

    glass_rings: list[list[tuple[float, float, float]]] = []
    for yk in sorted(by_y.keys(), reverse=True):
        pts = by_y[yk]
        # Filter out any accidental windscreen point at Y=2.15 (x=0, z=1.112)
        if len(pts) > 11:
            z_sill_min = min(p[2] for p in pts)
            pts = [p for p in pts if not (abs(p[0]) < 0.02 and p[2] < z_sill_min + 0.05)]
        if len(pts) != 11:
            raise RuntimeError(f"Expected 11 CanopyGlass points at Y={yk}, got {len(pts)}: {pts}")
        # Sort starboard (+X, j=0) -> crown (0, j=5) -> port (-X, j=10)
        pts.sort(key=lambda p: -p[0])
        y_avg = sum(p[1] for p in pts) / 11.0
        sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * 11
        for i in range(5):
            a, b = pts[i], pts[10 - i]
            x = 0.5 * (abs(a[0]) + abs(b[0]))
            z = 0.5 * (a[2] + b[2])
            sym[i] = (x, y_avg, z)
            sym[10 - i] = (-x, y_avg, z)
        sym[5] = (0.0, y_avg, pts[5][2])
        glass_rings.append(sym)

    if len(glass_rings) != 5:
        raise RuntimeError(f"Expected 5 B-26B CanopyGlass rings (Y=2.15..1.35), got {len(glass_rings)}")

    # Extract exact 28-vertex fuselage airframe sill meridians for Y in [1.40, 2.55]
    # (stations Y = 2.528, 2.310, 2.091, 1.873, 1.654, 1.436).
    air_idx = mats.index("airframe")
    f_by_y: dict[float, list[tuple[float, float, float]]] = {}
    f_seen: dict[float, set[tuple[int, int]]] = {}
    for p in obj.data.polygons:
        if p.material_index != air_idx:
            continue
        p_verts = [wverts[vi] for vi in p.vertices]
        if any(abs(v.x) > 1.30 for v in p_verts):
            continue
        for v in p_verts:
            yk = round(v.y, 3)
            if not (1.40 <= yk <= 2.56):
                continue
            key_xz = (int(round(v.x * 10000)), int(round(v.z * 10000)))
            s = f_seen.setdefault(yk, set())
            if key_xz not in s:
                s.add(key_xz)
                f_by_y.setdefault(yk, []).append((float(v.x), float(v.y), float(v.z)))

    fuse_sill_pts: list[tuple[float, float, float]] = []  # (y, x_meridian_j19, z_meridian_j19)
    for yk in sorted(f_by_y.keys(), reverse=True):
        pts = f_by_y[yk]
        if len(pts) != 28:
            continue
        z_mid = 0.5 * (min(p[2] for p in pts) + max(p[2] for p in pts))
        pts.sort(key=lambda p: math.atan2(p[2] - z_mid, p[0]))
        ci = max(range(len(pts)), key=lambda i: pts[i][2])
        # j = ci - 3 / ci + 3 -> meridian j=18/24: X ~ +-0.823, Z ~ 0.874..0.902 (matches AircraftVisual.cs!)
        p_sb = pts[(ci - 3) % 28]
        p_pt = pts[(ci + 3) % 28]
        fuse_sill_pts.append((yk, 0.5 * (abs(p_sb[0]) + abs(p_pt[0])), 0.5 * (p_sb[2] + p_pt[2])))

    return {
        "air_bvh": bvh_for({"airframe"}),
        "glass_bvh": bvh_for({"glass"}),
        "hull_bvh": bvh_for(None),
        "glass_rings": glass_rings,
        "fuse_sill_pts": fuse_sill_pts,
    }


def fuselage_outer_x(y: float, z: float, air_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of the B-26B fuselage at (y, z)."""
    y_q = max(1.30, min(2.65, y))
    hit, _, _, _ = air_bvh.ray_cast(Vector((0.02, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.35)
    if hit is not None and 0.05 < abs(hit.x) < 1.28:
        return abs(hit.x)
    hit2, _, _, _ = air_bvh.ray_cast(Vector((1.35, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.33)
    if hit2 is not None and 0.05 < abs(hit2.x) < 1.28:
        return abs(hit2.x)
    return 0.60


def fuselage_top_z(x: float, y: float, air_bvh: BVHTree) -> float:
    """Measure exact exterior fuselage top Z at (x, y)."""
    y_q = max(1.30, min(2.65, y))
    hit, _, _, _ = air_bvh.ray_cast(Vector((x, y_q, 2.0)), Vector((0.0, 0.0, -1.0)), 2.5)
    if hit is not None and hit.z > 0.20:
        return float(hit.z)
    return 1.05


def canopy_sill_at(y: float, glass_rings: list[list[tuple[float, float, float]]]) -> tuple[float, float]:
    """Interpolate exterior CanopyGlass lower sill (x > 0, z) along extracted glass_rings."""
    pts = [(r[0][1], abs(r[0][0]), r[0][2]) for r in glass_rings]
    if y >= pts[0][0]:
        return pts[0][1], pts[0][2]
    if y <= pts[-1][0]:
        return pts[-1][1], pts[-1][2]
    for (y0, x0, z0), (y1, x1, z1) in zip(pts, pts[1:]):
        if y0 >= y >= y1:
            t = (y0 - y) / max(1e-6, y0 - y1)
            return x0 * (1.0 - t) + x1 * t, z0 * (1.0 - t) + z1 * t
    return 0.976, 1.112


def fuse_cut_sill_at(y: float, fuse_sill_pts: list[tuple[float, float, float]]) -> tuple[float, float]:
    """Interpolate the exact quad-aligned fuselage airframe sill meridian (x > 0, z) at Y."""
    if y >= fuse_sill_pts[0][0]:
        return fuse_sill_pts[0][1], fuse_sill_pts[0][2]
    if y <= fuse_sill_pts[-1][0]:
        return fuse_sill_pts[-1][1], fuse_sill_pts[-1][2]
    for (y0, x0, z0), (y1, x1, z1) in zip(fuse_sill_pts, fuse_sill_pts[1:]):
        if y0 >= y >= y1:
            t = (y0 - y) / max(1e-6, y0 - y1)
            return x0 * (1.0 - t) + x1 * t, z0 * (1.0 - t) + z1 * t
    return 0.608, 1.012


def _clamp_inside_skin(
    x: float,
    y: float,
    z: float,
    air_bvh: BVHTree,
    margin: float = 0.020,
) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = fuselage_outer_x(y, z, air_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Martin B-26B Marauder Cockpit Builder Context
# ---------------------------------------------------------------------------


class MarauderShowcaseCockpit:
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
        panel_mat = image_material("B26PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("B26BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        subpanel_mat = image_material("B26SubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        green_mat = image_material("B26InteriorGreenTub", green_alb, green_nrm, uv_scale=2.4, orm_path=green_orm)
        frame_mat = image_material("B26DullGreenFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        zinc_mat = image_material("B26ZincChromate", zinc_alb, zinc_nrm, uv_scale=2.8, orm_path=zinc_orm)
        alloy_mat = image_material("B26BrushedAlloy", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm)
        leather_mat = image_material("B26Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("B26Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "subpanel": subpanel_mat,
            "paint": green_mat,
            "frame": frame_mat,
            "flange": material("B26FrameFlange", (.044, .060, .038), .44, .24),
            "zinc_chromate": zinc_mat,
            "alloy": alloy_mat,
            "steel": material("B26GunmetalSteel", (.24, .25, .24), .34, .82),
            "fastener": material("B26Fasteners", (.34, .35, .33), .36, .74),
            "black": material("B26Bakelite", (.020, .019, .018), .36, .03),
            "crawlway": material("B26CrawlwayDark", (.012, .014, .012), .85, .02),
            "brass": material("B26Brass", (.44, .28, .084), .34, .84),
            "copper": material("B26Copper", (.46, .20, .092), .38, .80),
            "oxide": material("B26OxidePrimer", (.155, .068, .044), .54, .20),
            "red": material("B26Red", (.48, .036, .022), .38, .05),
            "yellow": material("B26Yellow", (.76, .50, .032), .42, .02),
            "green": material("B26GreenLamp", (.065, .210, .088), .32, .04),
            "blue": material("B26PropBlue", (.048, .148, .340), .38, .08),
            "oxygen_blue": material("B26OxygenBlue", (.048, .095, .148), .44, .18),
            "optic": material("B26BlueOptic", (.048, .096, .155), .16, .24),
            "leather": leather_mat,
            "webbing": material("B26Webbing", (.25, .26, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("B26Needle", (.86, .84, .64), .48, .04),
            "armour_edge": material("B26ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("B26ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("B26SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("B26DialAtlas", atlas_path, roughness=.64, metallic=.04),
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
        spec = B26_PLACARDS.get(slot_key)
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

    def canted_plate(
        self,
        name: str,
        xz,
        base_y: float,
        depth: float,
        mat_key: str,
        edge: float = .0025,
    ):
        """Extrude an XZ polygon along the tilted instrument panel plane (tilted PANEL_TILT_DEG upward)."""
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        rad = math.radians(PANEL_TILT_DEG)
        ny, nz = math.cos(rad), -math.sin(rad)
        verts = []
        for off in (0.0, depth):
            for x, z in xz:
                y0 = _panel_y_at(z, base_y)
                verts.append((x, y0 + off * ny, z + off * nz))
        return self.bevel(self.mesh(name, verts, faces, mat_key), edge)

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
        # Positive tilt_deg tilts top forward (+Y) so front face points slightly UP (+Z)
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
            pts = [(x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z)]
        return self.badge(key, pts)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new().data
        for i, point in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = point
        self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None, tilt_deg: float = 0.0):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "subpanel")
        obj.location = xyz
        if tilt_deg != 0.0:
            obj.rotation_euler = (-math.radians(tilt_deg), 0.0, 0.0)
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

    def needle(self, name: str, xyz, r: float, width: float = .0015, tilt_deg: float = 0.0):
        # Keep needle upright in its own local Z so FighterCockpit.cs SetAngle (Z-axis roll) rotates
        # cleanly in the gauge plane; for tilted gauges, rotate local vertices about X? No — FighterCockpit.cs
        # overwrites RotationDegrees = (0, 0, -angle), so live needles rotate around global Z (vertical panel plane).
        # Therefore gauges with live needles sit flush against a vertical-plane offset or inside the bezel recess!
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
        """Mount a crisp vertical-plane USAAF instrument in a stepped recessed bezel
        (live needles & DirectionCard rotate cleanly in XY/XZ plane via FighterCockpit.SetAngle)."""
        tile_key = tile or name
        self.box(f"{name} flange", (x, y + .007, z), (r * 2.08, .010, r * 2.08),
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
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "B26DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "B26DialAtlas") -> None:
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
            if nm.startswith(("Inner ", "Armour rebate", "CabinShadow", "Canopy shadow",
                              "HoodPane", "ArmourPane", "ArmourEdge", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                # Inside CanopyGlass dome (Y in [1.35, 2.15], Z >= 1.105): check against canopy dome width
                cx_can, cz_can = canopy_sill_at(p.y, glass_rings)
                if 1.35 <= p.y <= 2.15 and p.z >= cz_can - 0.005:
                    if abs(p.x) <= cx_can - 0.005 and p.z <= 1.305:
                        continue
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
        print(f"B-26B Marauder cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Watertight ANA 611 / Zinc Chromate Flight Deck Tub, Bulkheads, Crawlway,
# Side-by-Side Pilot/Co-Pilot Seats, Dual Martin Open-Top Yokes & Rudder Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: MarauderShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    fuse_sill_pts = ext["fuse_sill_pts"]

    # Watertight curved ANA 611 Interior Green flight-deck tub (Y = 1.380 .. 2.525).
    # Every vertex stays strictly inset 22 mm inside ExteriorStatic airframe skin!
    ys = [AFT_BULKHEAD_Y + i * (FWD_FIREWALL_Y - 0.005 - AFT_BULKHEAD_Y) / 22 for i in range(23)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        _, sill_z = fuse_cut_sill_at(y, fuse_sill_pts)
        z_hi = sill_z - 0.010
        z_levels = [
            FLOOR_Z - 0.024,
            FLOOR_Z + 0.06,
            0.50,
            0.66,
            0.82,
            z_hi,
        ]
        inset = 0.022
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

    # Forward Nose Bulkhead (Y = 2.520) with recessed Central Bombardier Crawlway Tunnel!
    fwd_y = FWD_FIREWALL_Y - 0.010
    _, fwd_sill_z = fuse_cut_sill_at(fwd_y, fuse_sill_pts)
    ox_f0 = fuselage_outer_x(fwd_y, FLOOR_Z, air_bvh) - 0.026
    ox_f1 = fuselage_outer_x(fwd_y, 0.58, air_bvh) - 0.026
    ox_f2 = fuselage_outer_x(fwd_y, fwd_sill_z - 0.014, air_bvh) - 0.026
    for side in (-1, 1):
        c.plate(f"Forward firewall cheek {'R' if side > 0 else 'L'}", [
            (side * 0.145, FLOOR_Z - 0.010), (side * ox_f0, FLOOR_Z - 0.010),
            (side * ox_f1, 0.580), (side * ox_f2, fwd_sill_z - 0.014),
            (side * 0.145, fwd_sill_z - 0.014),
        ] if side > 0 else [
            (-ox_f0, FLOOR_Z - 0.010), (-0.145, FLOOR_Z - 0.010),
            (-0.145, fwd_sill_z - 0.014), (-ox_f2, fwd_sill_z - 0.014), (-ox_f1, 0.580),
        ], fwd_y, .016, "zinc_chromate", .003)
    c.plate("Crawlway upper bulkhead header", [
        (-0.160, 0.580), (0.160, 0.580), (0.160, fwd_sill_z - 0.014), (-0.160, fwd_sill_z - 0.014),
    ], fwd_y, .016, "paint", .003)
    # Recessed dark bombardier crawlway tunnel box & Zinc Chromate hatch framing under center pedestal
    c.box("Bombardier crawlway recess", (0.0, fwd_y - 0.008, 0.440), (.292, .024, .275), "crawlway", .002)
    c.box("Crawlway frame top", (0.0, fwd_y - 0.030, 0.580), (.316, .030, .020), "zinc_chromate", .003)
    c.box("Crawlway padded head bumper", (0.0, fwd_y - 0.044, 0.580), (.276, .020, .024), "leather", .008, smooth=True)
    for side in (-1, 1):
        c.box("Crawlway frame upright", (side * 0.150, fwd_y - 0.030, 0.440), (.020, .030, .285), "zinc_chromate", .003)
    c.box("Crawlway floor mat", (0.0, 2.380, FLOOR_Z + 0.010), (.270, .280, .008), "rubber", .002)

    # Aft Olive-Green Armoured Seat / Radio Compartment Bulkhead at Y = AFT_BULKHEAD_Y (1.380)
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.02, 0.50, 0.72, 0.90, 1.00, 1.07)
    aft_sb = [(max(0.14, fuselage_outer_x(y_aft, z, air_bvh) - 0.028), z) for z in aft_zs]
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft radio bulkhead", lip_aft, y_aft, .024, "paint", .004)
    # Upper aft canopy dome partition wall flush at aft CanopyGlass bow (Y = 1.352, <= 4 mm from CanopyGlass)
    aft_dome = ext["glass_rings"][-1]  # Y = 1.350
    dome_pts = [(p[0] * 0.985, p[2] - 0.004) for p in aft_dome]
    dome_poly = [(dome_pts[0][0], 1.126), *dome_pts[1:-1], (dome_pts[-1][0], 1.126)]
    c.plate("Aft canopy dome bulkhead", dome_poly, 1.352, .006, "frame", .001)
    # Recessed companionway / radio-operator access hatch on centerline
    c.box("Aft radio access hatch", (0.0, y_aft + .028, 0.680), (.310, .022, .680), "zinc_chromate", .006)
    c.box("Aft radio hatch recess", (0.0, y_aft + .038, 0.680), (.265, .012, .625), "crawlway", .003)
    c.rod("Aft radio grab handle", (-0.115, y_aft + .048, 0.940), (0.115, y_aft + .048, 0.940), .007, "steel", 12)
    for bx in (-0.56, -0.34, -0.17, 0.17, 0.34, 0.56):
        ox_t = fuselage_outer_x(y_aft, 0.95, air_bvh) - 0.032
        if abs(bx) < ox_t:
            c.box("Aft bulkhead stiffener", (bx, y_aft + .028, 0.660), (.022, .018, .660), "zinc_chromate", .002)

    # Heavy USAAF Olive-Green Armoured Seat-Back Plates behind BOTH Pilot & Co-Pilot (Y = 1.485)
    arm_y = 1.485
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.plate(f"{sfx} back armour plate", [
            (sx_seat - 0.180, FLOOR_Z + 0.05), (sx_seat + 0.180, FLOOR_Z + 0.05),
            (sx_seat + 0.180, 0.960), (sx_seat + 0.145, 1.075),
            (sx_seat - 0.145, 1.075), (sx_seat - 0.180, 0.960),
        ], arm_y, .018, "frame", .005)
        for dx in (-0.130, 0.130):
            c.rod(f"{sfx} armour upper strut", (sx_seat + dx, arm_y, 0.930),
                  (sx_seat + dx, y_aft + 0.024, 0.930), .011, "frame", 12)
            c.rod(f"{sfx} armour lower strut", (sx_seat + dx, arm_y, 0.580),
                  (sx_seat + dx, y_aft + 0.024, 0.580), .011, "frame", 12)
        for bx, bz in ((sx_seat - 0.105, 1.035), (sx_seat + 0.105, 1.035),
                       (sx_seat - 0.125, 0.910), (sx_seat + 0.125, 0.910)):
            c.disk(f"{sfx} armour bolt", (bx, arm_y + .020, bz), .0058, .006, "alloy", 6, (0, 1, 0))
        c.box(f"{sfx} leather headrest", (sx_seat, arm_y + .046, 1.030), (.168, .054, .092),
              "leather", .020, smooth=True)

    # Forward Anti-Glare Coaming Deck (Y = 2.18 .. 2.51, strictly inside ExteriorStatic fuselage top!)
    cowl_ys = [2.185, 2.26, 2.34, 2.43, 2.515]
    cowl_rings = []
    n_cx = 15
    for cy in cowl_ys:
        sx_g, sz_g = fuse_cut_sill_at(cy, fuse_sill_pts)
        x_lim = min(0.580, sx_g - 0.020)
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * x_lim
            tz = fuselage_top_z(x, cy, air_bvh)
            z_p = min(1.062 - 0.075 * (u * u), tz - 0.020)
            z_p = max(z_p, sz_g - 0.028)
            row.append((x, cy, z_p))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)

    # Sidewall Structural Zinc Chromate Ring Formers, ANA 611 Longerons, Rivets & Conduits
    for side in (-1, 1):
        for yf in (1.50, 1.72, 1.94, 2.16, 2.38):
            _, z_sill = fuse_cut_sill_at(yf, fuse_sill_pts)
            z_hi = z_sill - 0.022
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.48, 0.66, 0.84, z_hi):
                if z > z_hi + 0.001:
                    continue
                ox = fuselage_outer_x(yf, z, air_bvh)
                rib_pts.append(_clamp_inside_skin(side * max(0.45, ox - 0.030), yf, z, air_bvh, margin=0.028))
            c.tube("Fuselage ring former", rib_pts, .0095, "zinc_chromate", 3)
            for px, _, pz in rib_pts[1:]:
                c.rivet("Former rivet", (px - side * .008, yf, pz), (-side, 0, .12), .0024, "fastener")

        for z_str in (0.86, 0.68, 0.50):
            str_pts = []
            for yf in (1.40, 1.62, 1.84, 2.06, 2.28, 2.50):
                _, z_sill = fuse_cut_sill_at(yf, fuse_sill_pts)
                zc = min(z_str, z_sill - 0.026)
                ox = fuselage_outer_x(yf, zc, air_bvh)
                str_pts.append(_clamp_inside_skin(side * max(0.42, ox - 0.028), yf, zc, air_bvh, margin=0.026))
            c.tube("Fuselage sidewall longeron", str_pts, .0068, "frame", 3)

        # Hydraulic & electrical conduit runs along lower sidewall + clamp brackets
        for j, mkey in enumerate(("rubber", "copper", "oxygen_blue" if side > 0 else "yellow")):
            pts = []
            zc = 0.425 + j * 0.024
            for yf in (1.42, 1.70, 1.98, 2.26, 2.50):
                ox = fuselage_outer_x(yf, zc, air_bvh)
                pts.append(_clamp_inside_skin(side * (ox - 0.028), yf, zc, air_bvh, margin=0.026))
            c.tube("Sidewall hydraulic conduit", pts, .0050, mkey, 2)
        for yf in (1.58, 1.92, 2.26):
            ox = fuselage_outer_x(yf, 0.449, air_bvh)
            c.box("Conduit clamp saddle", (side * (ox - 0.028), yf, 0.449), (.018, .016, .072), "steel", .002)

    # Stiffened Zinc Chromate & Interior Green Flight-Deck Floorboard (FLOOR_Z = 0.300)
    floor_rings = []
    n_fy, n_fx = 16, 15
    for iy in range(n_fy):
        yf = AFT_BULKHEAD_Y + 0.01 + (FWD_FIREWALL_Y - 0.02 - AFT_BULKHEAD_Y) * iy / (n_fy - 1)
        ox = fuselage_outer_x(yf, FLOOR_Z, air_bvh)
        w = max(0.65, ox - 0.026)
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.004 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("Zinc chromate floor pan", floor_rings, "zinc_chromate", thickness=0.014, smooth=False)
    for x_rib in (-0.64, -0.38, -0.15, 0.15, 0.38, 0.64):
        c.box("Floor stiffener channel", (x_rib, 1.955, FLOOR_Z + .006), (.022, 1.12, .016), "frame", 0.0)

    # Ribbed Rubber Heel Mats under BOTH Pilot & Co-Pilot Rudder Pedals
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.box(f"{sfx} rubber heel mat", (sx_seat, 2.24, FLOOR_Z + .012), (.310, .360, .008), "rubber", .002)
        for j in range(10):
            c.box(f"{sfx} heel mat rib", (sx_seat, 2.09 + j * .032, FLOOR_Z + .018),
                  (.290, .010, .006), "rubber", .0015)

    # Side-by-Side USAAF Marauder Bucket Seats (Pilot X=-0.270, Co-Pilot X=+0.270) + Olive Webbing Harnesses
    _build_bomber_seat(c, PILOT_X, 1.675, FLOOR_Z, 0.380, 0.500, "Pilot")
    _build_bomber_seat(c, COPILOT_X, 1.675, FLOOR_Z, 0.380, 0.500, "Copilot")

    # Dual Cast Aluminum Martin Rudder Pedals & Toe-Brake Cylinders (Pilot & Co-Pilot)
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        for s in (-1, 1):
            px = sx_seat + s * 0.115
            c.rod(f"{sfx} rudder pedal tube", (px, 2.38, FLOOR_Z + 0.012),
                  (px, 2.295, FLOOR_Z + 0.140), .011, "steel", 14)
            c.rod(f"{sfx} toe brake cylinder", (px + s * 0.020, 2.38, FLOOR_Z + 0.012),
                  (px + s * 0.020, 2.290, FLOOR_Z + 0.150), .012, "brass", 14)
            c.plate(f"{sfx} cast rudder pedal", [
                (px - 0.044, FLOOR_Z + 0.100), (px + 0.044, FLOOR_Z + 0.100),
                (px + 0.048, FLOOR_Z + 0.138), (px + 0.038, FLOOR_Z + 0.228),
                (px - 0.038, FLOOR_Z + 0.228), (px - 0.048, FLOOR_Z + 0.138),
            ], 2.285, .016, "alloy", .004)
            for i in range(5):
                c.box(f"{sfx} pedal tread rib", (px, 2.282, FLOOR_Z + 0.118 + i * .020),
                      (.068, .012, .005), "frame", .0015)

    # Dual Martin B-26B Open-Top Control Yokes + Ribbed Rubber Bellows Boots
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        _build_martin_yoke(c, sx_seat, 2.005, FLOOR_Z, sfx)


def _build_bomber_seat(
    c: MarauderShowcaseCockpit,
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
    c.box(f"{sfx} seat cushion", (x, y + 0.010, floor + 0.170), (width * 0.88, .275, .040),
          "leather", .016, smooth=True)
    for s in (-1, 1):
        c.box(f"{sfx} seat bolster", (x + s * width * 0.44, y - 0.005, floor + 0.186),
              (.036, .280, .086), "frame", .012)
        c.box(f"{sfx} seat armrest", (x + s * width * 0.45, y - 0.010, floor + 0.304),
              (.044, .230, .036), "leather", .012, smooth=True)
        c.box(f"{sfx} armrest bracket", (x + s * width * 0.445, y - 0.010, floor + 0.248),
              (.028, .190, .086), "frame", .004)
    c.box(f"{sfx} seat backrest", (x, y - 0.145, floor + 0.150 + back_height * 0.5),
          (width, .042, back_height), "paint", .014, (0.12, 0, 0))
    c.box(f"{sfx} seat back pad", (x, y - 0.114, floor + 0.160 + back_height * 0.5),
          (width * 0.86, .042, back_height * 0.88), "leather", .018, (0.12, 0, 0), smooth=True)
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin(f"{sfx} shoulder harness", [[(u - .021, yy, zz), (u + .021, yy, zz)] for yy, zz in (
            (y - 0.152, floor + 0.148 + back_height),
            (y - 0.106, floor + 0.144 + back_height),
            (y - 0.094, floor + 0.142 + back_height * 0.68),
            (y - 0.084, floor + 0.140 + back_height * 0.36),
            (y + 0.036, floor + 0.194),
            (y + 0.100, floor + 0.194),
        )], "webbing", .003)
        c.box(f"{sfx} harness adjuster", (u, y - 0.086, floor + 0.140 + back_height * 0.36),
              (.046, .034, .026), "steel", 0.0)
    c.skin(f"{sfx} lap harness", [[(xx, y - 0.014, zz), (xx, y + 0.028, zz)] for xx, zz in (
        (x - width * 0.46, floor + 0.142),
        (x - width * 0.38, floor + 0.192),
        (x + width * 0.38, floor + 0.192),
        (x + width * 0.46, floor + 0.142),
    )], "webbing", .003)
    c.disk(f"{sfx} harness buckle", (x, y + 0.010, floor + 0.194), .026, .016, "steel", 20, (0, 0, 1))


def _build_martin_yoke(
    c: MarauderShowcaseCockpit,
    yx: float,
    yy: float,
    floor: float,
    sfx: str,
) -> None:
    """Iconic Martin B-26B Marauder open-top twin-horn control yoke & ribbed rubber bellows boot."""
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

    hub_y = yy - 0.032
    hub_z = 0.715
    c.tube(f"{sfx} control column", [
        (yx, yy, floor + 0.155),
        (yx, yy - 0.008, 0.545),
        (yx, yy - 0.022, 0.640),
        (yx, hub_y, hub_z),
    ], .020, "alloy", 3)
    # Cast Martin yoke center boss + black emblem cap + brass bezel
    c.disk(f"{sfx} yoke hub", (yx, hub_y, hub_z), .036, .052, "frame", 24, (0, 1, 0))
    c.disk(f"{sfx} yoke center cap", (yx, hub_y - 0.028, hub_z), .024, .008, "black", 22, (0, 1, 0))
    c.disk(f"{sfx} yoke brass ring", (yx, hub_y - 0.033, hub_z), .015, .004, "brass", 18, (0, 1, 0))

    # Signature Martin B-26B open-top twin-horn yoke wheel (wide flat-bottomed U-horn with upright grips)
    c_pts = []
    for k in range(25):
        ang = math.radians(-136.0 + 272.0 * k / 24.0)
        rx = 0.128 * math.sin(ang)
        rz = -0.102 * math.cos(ang)
        c_pts.append((yx + rx, hub_y - 0.008, hub_z + 0.030 + rz))
    c.tube(f"{sfx} Martin yoke rim", c_pts, .0128, "frame", 4)
    c.rod(f"{sfx} yoke lower spoke", (yx, hub_y - 0.004, hub_z - 0.015),
          (yx, hub_y - 0.008, hub_z - 0.072), .011, "frame", 14)
    for side in (-1, 1):
        c.rod(f"{sfx} yoke side spoke", (yx + side * 0.022, hub_y - 0.005, hub_z),
              (yx + side * 0.120, hub_y - 0.008, hub_z + 0.012), .010, "frame", 12)
        grip_pts = [c_pts[k] for k in (range(0, 6) if side < 0 else range(19, 25))]
        c.tube(f"{sfx} yoke rubber grip", grip_pts, .0162, "rubber", 4)
    # Red 4x .50 package-gun trigger & yellow intercom PTT buttons on upper horn tips
    c.disk(f"{sfx} gun trigger button", (c_pts[-1][0], hub_y - 0.010, c_pts[-1][2] + 0.010),
           .0080, .011, "red", 16, (0, 0, 1))
    c.disk(f"{sfx} intercom button", (c_pts[0][0], hub_y - 0.010, c_pts[0][2] + 0.010),
           .0075, .010, "yellow", 16, (0, 0, 1))
    c.tube(f"{sfx} yoke cable", [
        (yx + 0.018, hub_y + 0.010, hub_z - 0.018),
        (yx + 0.022, yy - 0.012, 0.595),
        (yx + 0.020, yy - 0.002, 0.495),
        (yx + 0.015, yy + 0.008, floor + 0.140),
    ], .0038, "rubber", 3)


# ---------------------------------------------------------------------------
# Bulbous Curved Martin Laminated Windscreen (`ArmourPane`, `ArmourEdge`,
# `Armour rebate*`), Overhead Escape Hatch Greenhouse (`HoodPane`, `Inner *`),
# & Flush Watertight Sill Fairing Skirts
# ---------------------------------------------------------------------------


def build_canopy(c: MarauderShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    rings_ext = ext["glass_rings"]  # 5 rings: Y = 2.15, 1.95, 1.75, 1.55, 1.35 (11 pts each)
    fuse_sill_pts = ext["fuse_sill_pts"]

    # Inset every CanopyGlass point 3.5 mm radially toward (0, y, z_sill - 0.12) so:
    # - HoodPane hugs ExteriorStatic CanopyGlass at ~3.5 mm (<< 10 mm glazing_fit gate!)
    # - Directly above PILOT_EYE (-0.270, 1.780, 1.198), HoodPane sits at Z ~ 1.3005
    #   -> eye_clearance_mm >= 102 mm (>= 100 mm threshold)!
    rings: list[list[tuple[float, float, float]]] = []
    for ring in rings_ext:
        cy = ring[0][1]
        z_sill = ring[0][2]
        ctr = Vector((0.0, cy, z_sill - 0.12))
        in_ring = []
        for p in ring:
            v = Vector(p)
            rad = v - ctr
            if rad.length > 0.02:
                v = ctr + rad * ((rad.length - 0.0035) / rad.length)
            in_ring.append(tuple(v))
        rings.append(in_ring)

    n_pts = len(rings[0])  # 11 points: j=0 (stbd sill) .. j=5 (crown) .. j=10 (port sill)

    # Interpolated upper windscreen arch ring at Y = 2.055 (between ring 0 Y=2.150 and ring 1 Y=1.950)
    t_ws = (rings[0][0][1] - 2.055) / (rings[0][0][1] - rings[1][0][1])
    ws_top_ring = [
        tuple(Vector(a).lerp(Vector(b), t_ws))
        for a, b in zip(rings[0], rings[1])
    ]

    # 1. Bulbous Martin Greenhouse Canopy Glazing (`HoodPane`) covering ws_top_ring (Y=2.055) back to rings[4] (Y=1.350)
    # Shares exact curved front arch vertices along ws_top_ring with ArmourPane -> 0.00 mm mount_pairs gap!
    hood_rings = [ws_top_ring, *rings[1:]]
    hood_verts = [v for ring in hood_rings for v in ring]
    hood_faces = []
    for r_idx in range(len(hood_rings) - 1):
        for j in range(n_pts - 1):
            a = r_idx * n_pts + j
            b = a + 1
            d = (r_idx + 1) * n_pts + j
            e = d + 1
            hood_faces.append((a, b, e, d))
    c.live.append(c.mesh("HoodPane", hood_verts, hood_faces, "glass", smooth=True))

    # 2. Iconic Bulbous Curved Martin Laminated Windscreen (`ArmourPane` + `ArmourEdge` + `Armour rebate*`)
    # 2-row curved multi-pane wraparound windscreen strictly INSIDE CanopyGlass (Y in [2.055, 2.144]):
    # top row = ws_top_ring (Y = 2.055, j=0..10), bottom row raked forward onto front CanopyGlass sill
    # at Y = 2.144, Z = 1.106 (meeting outer sill corners at j=0, 10 seamlessly!).
    # Every vertex lies directly on the top or bottom `Armour rebate*` (<= 2 mm mount distance,
    # and shares exact top arch with `HoodPane` ws_top_ring -> <= 2 mm mount_pairs gap!).
    ws_top = [Vector(p) for p in ws_top_ring]  # 11 pts: j=0 (stbd sill) .. j=5 (crown) .. j=10 (port sill)
    ws_bot: list[Vector] = []
    for j in range(n_pts):
        p0 = Vector(rings[0][j])
        u = (j - 5) / 5.0  # -1 stbd .. 0 center .. +1 port
        if j == 0 or j == n_pts - 1:
            ws_bot.append(Vector((p0.x, 2.144, rings[0][0][2] + 0.002)))
        else:
            xb = p0.x * (0.95 + 0.05 * (u * u))
            yb = 2.144 - 0.008 * (u * u)
            zb = rings[0][0][2] + 0.004 + 0.004 * (1.0 - u * u)
            ws_bot.append(Vector((xb, yb, zb)))

    nw = len(ws_top)  # 11 points -> 10 sleek wraparound curved windscreen panes!
    armour_verts = [tuple(p) for p in ws_bot] + [tuple(p) for p in ws_top]
    armour_faces = [(j, j + 1, nw + j + 1, nw + j) for j in range(nw - 1)]
    c.live.append(c.mesh("ArmourPane", armour_verts, armour_faces, "glass", smooth=False))

    # Laminated green bulletproof glass edge (`ArmourEdge`) along windscreen perimeter (j=1..9)
    edge_loop = list(ws_bot[1:-1]) + list(reversed(ws_top[1:-1]))
    e_ctr = Vector((0.0, 1.95, 1.14))
    edge_inner = [p + (e_ctr - p).normalized() * 0.014 for p in edge_loop]
    ne = len(edge_loop)
    c.live.append(c.mesh(
        "ArmourEdge",
        [tuple(p) for p in edge_loop] + [tuple(p) for p in edge_inner],
        [(i, (i + 1) % ne, (i + 1) % ne + ne, i + ne) for i in range(ne)],
        "armour_edge",
        smooth=False,
    ))

    # Swept U-channel `Armour rebate*` framing along curved windscreen top arch, lower sill,
    # and signature Martin B-26B raked windscreen mullions (center post + outboard quarter posts)!
    rebate_prof = [
        (-0.0085, 0.0000), (0.0085, 0.0000),
        (0.0095, 0.0035), (0.0085, 0.0115),
        (0.0058, 0.0145), (-0.0058, 0.0145),
        (-0.0085, 0.0115), (-0.0095, 0.0035),
    ]
    bow_prof = [
        (-0.0100, 0.0000), (0.0100, 0.0000),
        (0.0110, 0.0038), (0.0100, 0.0120),
        (0.0068, 0.0150), (0.0052, 0.0185),
        (-0.0052, 0.0185), (-0.0068, 0.0150),
        (-0.0100, 0.0120), (-0.0110, 0.0038),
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

    # Curved windscreen lower sill rebate (split into 4 slim segments so PCA depth stays <= 22 mm!)
    ws_ctr = Vector((0.0, 1.92, 1.12))
    for seg_sfx, j0, j1 in (("SideR", 0, 2), ("FwdR", 2, 5), ("FwdL", 5, 8), ("SideL", 8, 10)):
        seg_b = _subdivide_poly([tuple(p) for p in ws_bot[j0:j1 + 1]], step=0.055)
        c.swept_section(f"Armour rebate Sill{seg_sfx}", seg_b, rebate_prof,
                        lambda p, cc=ws_ctr: (cc - p).normalized(), "frame",
                        split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6))
        shadows.append(c.tube(f"Canopy shadow ws_bot_{seg_sfx}", seg_b, .0060, "frame", 2))

    # Curved windscreen top arch rebate (ws_top_ring split into 4 slim segments — clean single bow!)
    top_ctr = Vector((0.0, 2.055, 0.72))
    for seg_sfx, j0, j1 in (("SideR", 0, 2), ("TopR", 2, 5), ("TopL", 5, 8), ("SideL", 8, 10)):
        seg_t = _subdivide_poly([tuple(p) for p in ws_top[j0:j1 + 1]], step=0.055)
        c.swept_section(f"Armour rebate Top{seg_sfx}", seg_t, rebate_prof,
                        lambda p, cc=top_ctr: (cc - p).normalized(), "frame",
                        split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6))
        shadows.append(c.tube(f"Canopy shadow ws_top_{seg_sfx}", seg_t, .0060, "frame", 2))

    # Raked Martin windscreen mullions: center divider (j=5) + outboard quarter posts (j=2, j=8)
    for j_post, sfx in ((5, "CenterPost"), (2, "QuarterPostR"), (8, "QuarterPostL")):
        a, b = ws_bot[j_post], ws_top[j_post]
        pts_p = [tuple(a.lerp(b, k / 6.0)) for k in range(7)]
        in_v = (Vector((0.0, 1.82, 1.15)) - (a + b) * 0.5).normalized()
        c.swept_section(f"Armour rebate {sfx}", pts_p, rebate_prof,
                        lambda _p, d=in_v: d, "frame",
                        split_deg=24.0, flange_mat="flange", flange_edges=(4, 5, 6))
        shadows.append(c.tube(f"Canopy shadow ws_{sfx}", pts_p, .0060, "frame", 2))
        for t in (0.22, 0.52, 0.80):
            bp = a.lerp(b, t) + in_v * 0.0148
            c.disk(f"Windscreen bolt {sfx}", bp, .0028, .0034, "alloy", 6, tuple(in_v))

    # 3. Authentic Martin B-26B Bulbous Greenhouse & Overhead Escape Hatch Framing (`Inner *`)
    bow_specs = [
        ("Inner EscapeHatchBow", 3, bow_prof),   # Y = 1.550 (behind pilot eye -> frames overhead escape hatch!)
        ("Inner AftCanopyBow", 4, bow_prof),     # Y = 1.350 (aft canopy bulkhead)
    ]
    for name, idx, prof in bow_specs:
        cy = rings[idx][0][1]
        ctr = Vector((0.0, cy, 0.72))
        for seg_sfx, j0, j1 in (("SideR", 0, 2), ("TopR", 2, 5), ("TopL", 5, 8), ("SideL", 8, 10)):
            seg_pts = _subdivide_poly(rings[idx][j0:j1 + 1], step=0.065)
            c.swept_section(f"{name}{seg_sfx}", seg_pts, prof, lambda p, cc=ctr: (cc - p).normalized(),
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
        bow_pts = _subdivide_poly(rings[idx], step=0.065)
        shadows.append(c.tube(f"Canopy shadow {idx}", bow_pts, .0065, "frame", 2))
        if idx == 3:
            seal_pts = [tuple(Vector(p) + (ctr - Vector(p)).normalized() * 0.005) for p in bow_pts]
            c.swept_section(f"Bow rubber seal {idx}", seal_pts, seal_prof,
                            lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)

    # Longitudinal Greenhouse Rails starting cleanly at ws_top_ring (Y = 2.055) — zero double-bar clutter!
    # Sill rails (j=0, 10) start at ws_bot (Y = 2.144) so the lower sill runs continuously from front to rear!
    rail_specs = (
        (0, "SillR", Vector((-0.86, 0.0, -0.36)).normalized()),
        (2, "RoofCornerR", Vector((-0.62, 0.0, -0.78)).normalized()),
        (5, "CenterSpine", Vector((0.0, 0.0, -1.0)).normalized()),
        (8, "RoofCornerL", Vector((0.62, 0.0, -0.78)).normalized()),
        (10, "SillL", Vector((0.86, 0.0, -0.36)).normalized()),
    )
    for j_idx, base_name, in_dir in rail_specs:
        fwd_rings = [rings[0], ws_top_ring, rings[1], rings[2], rings[3]] if j_idx in (0, 10) else [ws_top_ring, rings[1], rings[2], rings[3]]
        for seg_name, seg_rings in (
            (f"Inner HoodFwd{base_name}", fwd_rings),
            (f"Inner HoodAft{base_name}", rings[3:]),
        ):
            path_pts = _subdivide_poly([ring[j_idx] for ring in seg_rings], step=0.065)
            c.swept_section(seg_name, path_pts, rail_prof, lambda _p, d=in_dir: d,
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
            shadows.append(c.tube(f"Canopy shadow {seg_name}", path_pts, .0065, "frame", 2))

    # Side window vertical mullion at Y = 1.85 (cleanly framing port/stbd sliding side windows!)
    for side, j0, j1 in ((-1, 8, 10), (1, 0, 2)):
        cy = rings[2][0][1]  # Y = 1.750 (right beside pilot shoulder, clear of eye!)
        ctr = Vector((0.0, cy, 0.72))
        seg_pts = _subdivide_poly(rings[2][j0:j1 + 1], step=0.055)
        c.swept_section(f"Inner SideWindowMullion{'R' if side > 0 else 'L'}", seg_pts, light_prof,
                        lambda p, cc=ctr: (cc - p).normalized(), "frame", split_deg=26.0)
        j_sill = 10 if side < 0 else 0
        p_lat = Vector(rings[1][j_sill]) + Vector((-side * 0.036, 0.0, 0.012))
        c.box(f"Sliding window latch base {'R' if side > 0 else 'L'}", tuple(p_lat), (.014, .042, .016), "steel", .002)
        c.rod(f"Sliding window handle {'R' if side > 0 else 'L'}",
              (p_lat.x - side * 0.004, p_lat.y - 0.010, p_lat.z),
              (p_lat.x - side * 0.022, p_lat.y - 0.044, p_lat.z - 0.006), .0045, "alloy", 10)
        c.tube(f"Escape hatch pull {'R' if side > 0 else 'L'}", [
            (side * 0.540, 1.550, 1.256),
            (side * 0.525, 1.525, 1.242),
            (side * 0.525, 1.480, 1.242),
            (side * 0.540, 1.472, 1.256),
        ], .0045, "red", 3)

    # 4. Sleek Outboard Canopy Sill Gunwale Fairing & Watertight Forward Windscreen Apron
    # Upper sill lip sits strictly inside CanopyGlass (X = +-0.964 -> +-0.865, Z = cz_c + 0.0015),
    # sloping cleanly down to the meridian j=18/24 fuselage shoulder (X = +-0.800, Z = fz_s - 0.010 ~ 0.88)
    # -> wide, open flight deck with full view of consoles & 100% flush exterior shoulder!
    sill_ys = [2.144, 1.950, 1.750, 1.550, 1.385]
    for side in (-1, 1):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            cx_c, cz_c = canopy_sill_at(sy, rings_ext)
            fx_s, fz_s = fuse_cut_sill_at(sy, fuse_sill_pts)
            x_out = cx_c - 0.012
            z_ledge = cz_c + 0.0015
            x_mid = fx_s + 0.045    # ~0.868: slim 9.5 cm window sill lip inside CanopyGlass!
            z_in = fz_s - 0.010     # ~0.880: strictly inside Fuselage at meridian j=18/24!
            x_in = min(fx_s - 0.022, fuselage_outer_x(sy, z_in, air_bvh) - 0.022)
            z_bot = 0.720
            x_drop = fuselage_outer_x(sy, z_bot, air_bvh) - 0.024
            s_out.append((side * x_out, sy, z_ledge))
            s_mid.append((side * x_mid, sy, z_ledge))
            s_in.append((side * x_in, sy, z_in))
            s_drop.append((side * x_drop, sy, z_bot))
        rows = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {'R' if side > 0 else 'L'}", rows, "frame", thickness=0.003, smooth=True)

        pad_pts = []
        for sy in sill_ys:
            cx_c, cz_c = canopy_sill_at(sy, rings_ext)
            pad_pts.append((side * (cx_c - 0.018), sy, cz_c + 0.002))
        c.tube(f"Canopy sill seal rail {'R' if side > 0 else 'L'}", pad_pts, .0025, "rubber", 3)

    # Watertight Matte-Black Forward Windscreen-to-Coaming Apron (seals 100% of the gap between
    # ws_bot at Y=2.144, Z=1.102 and the glare-shield brow/fuselage shoulder at Y=2.18, Z=0.88..1.04!)
    apron_top = [
        (max(-0.962, min(0.962, p.x)), p.y - 0.002, rings[0][0][2] + 0.0015)
        for p in ws_bot
    ]
    apron_bot = []
    for j in range(n_pts):
        u = (j - 5) / 5.0  # -1 stbd .. 0 center .. +1 port
        if j == 0 or j == n_pts - 1:
            sx_s, sz_s = fuse_cut_sill_at(2.144, fuse_sill_pts)
            apron_bot.append((math.copysign(sx_s - 0.022, ws_bot[j].x), 2.144, sz_s - 0.012))
        else:
            yb = 2.185 - 0.040 * (u * u)
            zb = 1.036 - 0.145 * (u * u)
            ox = fuselage_outer_x(yb, zb, air_bvh) - 0.024
            xb = max(-ox, min(ox, ws_bot[j].x * (0.68 + 0.20 * (u * u))))
            tz = fuselage_top_z(xb, yb, air_bvh)
            zb = min(zb, tz - 0.018)
            apron_bot.append((xb, yb, zb))
    c.skin("Windscreen cowl apron", [apron_bot, apron_top], "black", thickness=0.004, smooth=True)

    # Forward cheek closure fairings sealing Y=2.144..2.28 between windscreen apron & tub
    for side in (-1, 1):
        cheek_ys = [2.280, 2.210, 2.144]
        c_top, c_bot = [], []
        for cy in cheek_ys:
            fx_s, fz_s = fuse_cut_sill_at(cy, fuse_sill_pts)
            x_t = fuselage_outer_x(cy, fz_s - 0.012, air_bvh) - 0.024
            x_b = fuselage_outer_x(cy, 0.720, air_bvh) - 0.024
            c_top.append((side * x_t, cy, fz_s - 0.012))
            c_bot.append((side * x_b, cy, 0.720))
        rows = [c_top, c_bot] if side > 0 else [c_bot, c_top]
        c.skin(f"Forward sill cheek {'R' if side > 0 else 'L'}", rows, "frame", thickness=0.004, smooth=True)

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Full-Width Canted Matte-Black Main Instrument Panel, Pilot 6-Pack,
# Central Paired R-2800-43 Engine Bank, Co-Pilot Systems Bank,
# Overhead Magneto/Starter/Compass Panel & Dead-Center N-3B/N-6 Sight
# ---------------------------------------------------------------------------


def build_panel(c: MarauderShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    glass_rings = ext["glass_rings"]

    # 1. Port Pilot Main Instrument Board (X in [-0.82, +0.01], canted 14 deg upward toward eye so
    # *Crackle*/*Blind* normal points squarely at PILOT_EYE (-0.270, 1.750, 1.198) -> angle ~21 deg << 25 deg!)
    # Extend panel backing snugly to the fuselage sidewall (ox - 0.024) so corners are 100% watertight.
    ox_p0 = fuselage_outer_x(_panel_y_at(0.710), 0.710, air_bvh) - 0.024
    ox_p1 = fuselage_outer_x(_panel_y_at(0.840), 0.840, air_bvh) - 0.024
    ox_p2 = fuselage_outer_x(_panel_y_at(0.955), 0.955, air_bvh) - 0.024
    pilot_outline = [
        (-ox_p0, 0.710), (0.012, 0.710), (0.012, 1.032),
        (-0.140, 1.032), (-0.420, 1.014), (-ox_p2, 0.955), (-ox_p1, 0.840),
    ]
    c.canted_plate("Pilot instrument board backing", pilot_outline, PANEL_Y, .022, "paint", .004)
    p_face = c.mesh(
        "Pilot instrument board face",
        [(x, _panel_y_at(z, PANEL_Y) - .002, z) for x, z in pilot_outline],
        [tuple(range(len(pilot_outline)))],
        "panel",
    )
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    # Central Engine & Starboard Co-Pilot Main Instrument Board (X in [0.010, +0.82])
    stbd_outline = [
        (0.010, 0.710), (ox_p0, 0.710), (ox_p1, 0.840),
        (ox_p2, 0.955), (0.420, 1.014), (0.140, 1.032), (0.010, 1.032),
    ]
    c.canted_plate("Co-pilot instrument board backing", stbd_outline, PANEL_Y, .022, "paint", .004)
    s_face = c.mesh(
        "Co-pilot instrument board face",
        [(x, _panel_y_at(z, PANEL_Y) - .002, z) for x, z in stbd_outline],
        [tuple(range(len(stbd_outline)))],
        "subpanel",
    )
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    # Recessed overhanging matte-black glare-shield hood lip + rolled dark leather crash brow
    ox_brow = ox_p2 - 0.042
    brow_xz = [
        (-ox_brow, 0.955), (-0.420, 1.018), (-0.270, 1.032), (0.0, 1.038),
        (0.270, 1.032), (0.420, 1.018), (ox_brow, 0.955),
    ]
    c.tube("Glare shield leather brow",
           [(x, _panel_y_at(z, PANEL_Y) - .026, z + .004) for x, z in brow_xz], .010, "leather", 4)
    visor_front = [(x, _panel_y_at(z, PANEL_Y) - .026, z + .002) for x, z in brow_xz]
    visor_back = [(x, _panel_y_at(z, PANEL_Y) + .020, z + .002) for x, z in brow_xz]
    c.skin("Glare shield visor hood", [visor_front, visor_back], "black", thickness=0.005, smooth=True)

    # Lower panel support stanchions anchoring main instrument board down to floor framing
    y_bot_p = _panel_y_at(0.715, PANEL_Y)
    for sx_s in (-0.500, -0.155, 0.155, 0.500):
        c.rod("Panel support strut", (sx_s, y_bot_p + .018, 0.720),
              (sx_s, y_bot_p + .018, FLOOR_Z + 0.015), .012, "frame", 12)
    c.box("Port lower switch apron", (-0.350, y_bot_p + .010, 0.668), (.340, .020, .092),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))
    c.box("Starboard lower switch apron", (0.350, y_bot_p + .010, 0.668), (.340, .020, .092),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))

    # 2. Shock-Mounted Pilot Blind-Flying 6-Pack Sub-Panel (centered dead-on PILOT_X = -0.270!)
    blind_outline = [
        (-0.466, 0.804), (-0.074, 0.804), (-0.068, 0.832), (-0.068, 1.000),
        (-0.094, 1.016), (-0.446, 1.016), (-0.466, 0.986),
    ]
    c.canted_plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .010, .010, "rubber", .002)
    c.canted_plate("Blind-flying sub-panel backing", blind_outline, BLIND_Y, .016, "subpanel", .0025)
    b_face = c.mesh(
        "Blind-flying sub-panel face",
        [(x, _panel_y_at(z, BLIND_Y) - .0015, z) for x, z in blind_outline],
        [tuple(range(len(blind_outline)))],
        "blind",
    )
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    for sx, sz in ((-0.454, 0.818), (-0.444, 0.996), (-0.082, 0.996), (-0.082, 0.818)):
        sy_s = _panel_y_at(sz, BLIND_Y)
        c.disk("Shock mount grommet", (sx, sy_s - .005, sz), .0076, .010, "rubber", 14)
        c.screw((sx, sy_s - .011, sz), .0028)

    # USAAF Flight 6-Pack centered on PILOT_X = -0.270 (seated into the canted board via _panel_y_at(iz)):
    blind_dials = (
        ("Airspeed", -0.376, 0.960, 0.039, "needle", "frame"),
        ("Horizon", -0.270, 0.962, 0.043, "horizon", "frame"),
        ("Climb", -0.164, 0.960, 0.037, "needle", "frame"),
        ("Altitude", -0.376, 0.858, 0.039, None, "frame"),
        ("Direction", -0.270, 0.858, 0.040, "card", "frame"),
        ("TurnBank", -0.164, 0.858, 0.037, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        iy = _panel_y_at(iz, BLIND_Y) - .007
        c.instrument(name, ix, iy, iz, ir, action, flange_mat=fmat)

    # Dual Altimeter needles (100 ft main + 1000 ft inset)
    ay_alt = _panel_y_at(0.858, BLIND_Y) - .007
    c.face("Altimeter thousands inset", (-0.376, ay_alt - .006, 0.844), 0.0120, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.376, ay_alt - .0095, 0.844), 0.0108, .0008)
    c.needle("NeedleAltitude", (-0.376, ay_alt - .0115, 0.858), 0.035, .0016)
    c.disk("Altimeter center cap", (-0.376, ay_alt - .013, 0.858), .0036, .002, "black", 14)

    # Live SlipBall in Turn & Bank inclinometer tube
    ay_tb = _panel_y_at(0.858, BLIND_Y) - .007
    c.live.append(c.disk("SlipBall", (-0.164, ay_tb - .014, 0.844), .0038, .005, "ink", 18))

    # Yellow/Black Martin B-26B Marauder Limits placard beneath blind-flying sub-panel
    c.placard_front("Limits", -0.270, _panel_y_at(0.784, PANEL_Y) - .008, 0.784, 0.190, 0.026, tilt_deg=PANEL_TILT_DEG)

    # Fig. 18-class port outboard cluster: fuel levels, PDI, flap, brake & temperatures
    port_new = (
        ("FuelFront", -0.570, 0.875, 0.022, None, "FuelFront", "frame"),
        ("FuelRear", -0.640, 0.875, 0.022, None, "FuelRear", "frame"),
        ("FuelAux", -0.710, 0.875, 0.022, None, "FuelAux", "frame"),
        ("PDI", -0.570, 0.810, 0.022, None, "PDI", "frame"),
        ("Flap", -0.640, 0.810, 0.022, "needle", "FlapPos", "frame"),
        ("BrakePress", -0.710, 0.810, 0.022, None, "BrakePress", "frame"),
        ("FreeAir", -0.570, 0.746, 0.022, None, "FreeAir", "frame"),
        ("CarbAir", -0.640, 0.746, 0.022, None, "CarbAir", "frame"),
        ("SightRheostat", -0.710, 0.746, 0.020, None, "SightRheostat", "frame"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in port_new:
        c.instrument(name, ix, _panel_y_at(iz, PANEL_Y) - .006, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # Tricycle Landing Gear Live Indicator Box (Port lower-outboard, X = -0.455, Z = 0.752)
    gy_box = _panel_y_at(0.752, PANEL_Y)
    c.box("Tricycle gear indicator box", (-0.455, gy_box - .016, 0.752), (.112, .034, .056), "frame", .004)
    c.placard_front("GearLamps", -0.455, gy_box - .034, 0.768, 0.094, 0.022)
    for gx, gname, gmat in (
        (-0.484, "GearDownLeft", "green"),
        (-0.455, "GearUp", "red"),
        (-0.426, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, gy_box - .033, 0.738), .0088, .005, "steel", 18)
        c.live.append(c.disk(gname, (gx, gy_box - .036, 0.738), .0062, .006, gmat, 18))

    # Pilot 3-Axis Trim Indicator Pod beneath yellow limits placard (X = -0.270, Z = 0.738)
    ty_pod = _panel_y_at(0.738, PANEL_Y)
    c.box("Trim indicator pod", (-0.270, ty_pod - .018, 0.738), (.196, .048, .054), "frame", .005)
    c.instrument("PitchTrim", -0.326, ty_pod - .044, 0.738, 0.020, "needle", flange_mat="frame")
    c.instrument("RollTrim", -0.270, ty_pod - .044, 0.738, 0.020, "needle", flange_mat="frame")
    c.instrument("YawTrim", -0.214, ty_pod - .044, 0.738, 0.020, "needle", flange_mat="frame")

    # 3. Central Paired Twin Pratt & Whitney R-2800-43 Double Wasp Engine Bank (X in [-0.02, +0.16])
    engine_dials = (
        ("RpmLeft", 0.010, 0.982, 0.030, "needle", "RpmLeft", "frame"),
        ("RpmRight", 0.086, 0.982, 0.030, "needle", "RpmRight", "frame"),
        ("BoostLeft", 0.010, 0.918, 0.030, "needle", "BoostLeft", "oxide"),
        ("BoostRight", 0.086, 0.918, 0.030, "needle", "BoostRight", "oxide"),
        ("CoolantLeft", 0.010, 0.854, 0.028, "needle", "CoolantLeft", "frame"),
        ("CoolantRight", 0.086, 0.854, 0.028, "needle", "CoolantRight", "frame"),
        ("OilTempLeft", 0.010, 0.792, 0.027, "needle", "OilTempLeft", "frame"),
        ("OilTempRight", 0.086, 0.792, 0.027, "needle", "OilTempRight", "frame"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in engine_dials:
        iy = _panel_y_at(iz, PANEL_Y) - .006
        c.instrument(name, ix, iy, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # 4. Starboard Co-Pilot, Fuel-Pressure & Cowl-Flap Bank (X in [+0.13, +0.47])
    copilot_dials = (
        # Row 1: main fuel (live), suction, hydraulic, clock, cowl-flap position
        ("Fuel", 0.150, 0.962, 0.024, "needle", "FuelQty", "frame"),
        ("Suction", 0.216, 0.962, 0.024, None, "Suction", "frame"),
        ("Hydraulic", 0.282, 0.962, 0.024, None, "Hydraulic", "frame"),
        ("Clock", 0.348, 0.962, 0.024, None, "Clock", "frame"),
        ("CowlFlap", 0.414, 0.962, 0.024, None, "CowlFlap", "frame"),
        # Row 2: oil pressure L/R (0-200 psi) and fuel pressure L/R (0-25 psi)
        ("OilPressLeft", 0.150, 0.892, 0.024, None, "OilPressLeft", "frame"),
        ("OilPressRight", 0.216, 0.892, 0.024, None, "OilPressRight", "frame"),
        ("FuelPressLeft", 0.282, 0.892, 0.024, None, "FuelPressLeft", "frame"),
        ("FuelPressRight", 0.348, 0.892, 0.024, None, "FuelPressRight", "frame"),
        # Row 3: full co-pilot duplicate flight six-pack
        ("CopilotAirspeed", 0.150, 0.824, 0.022, None, "Airspeed", "frame"),
        ("CopilotHorizon", 0.212, 0.824, 0.022, None, "Horizon", "frame"),
        ("CopilotClimb", 0.274, 0.824, 0.022, None, "Climb", "frame"),
        ("CopilotAltimeter", 0.336, 0.824, 0.022, None, "Altitude", "frame"),
        ("CopilotGyro", 0.398, 0.824, 0.022, None, "Direction", "frame"),
        ("CopilotTurnBank", 0.460, 0.824, 0.022, None, "TurnBank", "frame"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in copilot_dials:
        c.instrument(name, ix, _panel_y_at(iz, PANEL_Y) - .006, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # Bomb release / door-open warning lamps (starboard lower, replacing generic switch strip)
    bw_y = _panel_y_at(0.748, PANEL_Y)
    c.box("Bomb warning box", (0.310, bw_y - .016, 0.748), (.112, .032, .050), "frame", .004)
    c.placard_front("BombLamps", 0.310, bw_y - .032, 0.760, 0.100, 0.100 / 4.4, tilt_deg=PANEL_TILT_DEG)
    for bx_w, bmat in ((0.286, "red"), (0.334, "yellow")):
        c.disk("Bomb warning bezel", (bx_w, bw_y - .032, 0.734), .0078, .005, "steel", 16)
        c.disk("Bomb warning lens", (bx_w, bw_y - .035, 0.734), .0052, .006, bmat, 16)

    # 5. Overhead Magneto, Starter, Circuit-Breaker Strip & Wet Magnetic Compass Pod
    # Mounted cleanly to the windscreen upper header bow (Y=2.055, Z~1.304) well ahead of pilot eye!
    oh_y = 2.035                  # 285 mm ahead of PILOT_EYE!
    oh_z = 1.242
    c.box("Overhead electrical console", (0.0, oh_y, oh_z), (.300, .068, .030), "frame", .005)
    for ox_b, top_z in ((-0.115, 1.300), (0.0, 1.303), (0.115, 1.300)):
        c.rod("Overhead console strut", (ox_b, oh_y, oh_z + 0.012),
              (ox_b, oh_y, top_z), .0050, "frame", 10)
    c.placard_front("Overhead", 0.0, oh_y - .036, oh_z + .004, 0.210, 0.018)
    # Twin R-2800-43 Magneto rotary switches (L / R) + Starter / Mesh / Primer guarded toggles
    for mx in (-0.112, -0.068):
        c.disk("Overhead magneto bezel", (mx, oh_y - .035, oh_z - 0.006), .010, .005, "steel", 18)
        c.disk("Overhead magneto knob", (mx, oh_y - .040, oh_z - 0.006), .0075, .010, "red", 16)
    for k in range(5):
        tx = 0.008 + k * 0.025
        c.disk("Overhead breaker nut", (tx, oh_y - .035, oh_z - 0.006), .0045, .005, "steel", 12)
        c.rod("Overhead starter toggle", (tx, oh_y - .037, oh_z - 0.006),
              (tx, oh_y - .047, oh_z - 0.012), .0020, "alloy", 10)
        if k < 2:
            c.box("Starter safety guard", (tx, oh_y - .041, oh_z - 0.006), (.011, .013, .015), "red", .002)

    # Suspended Magnetic Compass Pod on center windscreen divider (X = 0.0, Y = 2.055, Z = 1.182)
    c.box("Magnetic compass housing", (0.0, 2.055, 1.182), (.062, .056, .058), "black", .009)
    c.rod("Magnetic compass stalk", (0.0, 2.055, 1.208), (0.0, 2.055, 1.298), .0060, "frame", 12)
    c.face("Magnetic compass card", (0.0, 2.025, 1.182), .022, "Compass")
    c.covers.append(c.face("Magnetic compass glass", (0.0, 2.022, 1.182), .021))

    # 6. Dead-Center Type N-3B / N-6 Optical Reflector Gunsight
    # Aligned dead-on PILOT_EYE: X = -0.270, Y = 2.045, Z = 1.198 -> 0.00 mm lateral & vertical error!
    sx = PILOT_X
    sy = 2.045
    sz = PILOT_EYE[2]  # 1.198
    y_sight_base = _panel_y_at(1.032, PANEL_Y) - 0.020
    # Sight pedestal bracket rises cleanly from the top of the panel backing/glare shield into CanopyGlass!
    c.box("N-6 sight base plate", (sx, y_sight_base, 1.042), (.094, .090, .016), "frame", .004)
    for bx in (-0.034, 0.034):
        for by in (y_sight_base - 0.030, y_sight_base + 0.030):
            c.disk("Sight base bolt", (sx + bx, by, 1.051), .0034, .005, "alloy", 6, (0, 0, 1))
    # Two-segment pedestal struts: bottom anchor at (y_sight_base, 1.044) -> top at (sy, 1.148)
    # (no intermediate vertices in the air gap between fuselage crown & CanopyGlass bottom!)
    for side in (-1, 1):
        c.rod(f"N-6 pedestal strut {'R' if side > 0 else 'L'}",
              (sx + side * 0.026, y_sight_base, 1.046),
              (sx + side * 0.022, sy, 1.146), .0078, "frame", 12)

    c.box("N-6 optical housing", (sx, sy, 1.158), (.072, .080, .042), "black", .008)
    for rz in (1.148, 1.158, 1.168):
        c.box("N-6 cooling fin", (sx, sy, rz), (.076, .060, .0030), "frame", .0008)
    c.placard_front("Sight", sx, sy - 0.042, 1.154, 0.056, 0.017)
    c.box("Sight forehead crash pad", (sx, sy - 0.040, 1.174), (.076, .020, .014), "leather", .005, smooth=True)
    c.disk("Sight dimmer rheostat", (sx - 0.040, sy, 1.158), .0092, .010, "brass", 16, (1, 0, 0))
    c.disk("Sight range drum", (sx + 0.040, sy, 1.158), .0096, .012, "steel", 16, (1, 0, 0))
    # Single-segment sight power cable from housing down to base plate (no mid-gap verts)
    c.rod("Sight power cord", (sx + 0.032, sy + 0.016, 1.142),
          (sx + 0.036, y_sight_base + 0.010, 1.048), .0032, "rubber", 10)

    c.disk("Collimator bezel", (sx, sy, 1.182), .022, .007, "steel", 24, (0, 0, 1))
    c.disk("Collimator lens", (sx, sy, 1.186), .017, .004, "optic", 22, (0, 0, 1))

    # Crisp ReflectorPane centered dead-on (PILOT_X, 2.110, 1.198) -> 0.00 mm lateral & vertical error!
    rw = 0.040
    reflector = [
        (sx - rw, sy - 0.018, sz - 0.026),
        (sx + rw, sy - 0.018, sz - 0.026),
        (sx + rw, sy + 0.018, sz + 0.026),
        (sx - rw, sy + 0.018, sz + 0.026),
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
        c.strip("N-6 glass upright", (px, sy - 0.020, sz - 0.028),
                (px, sy + 0.020, sz + 0.028), .0060, .0082, "frame")
        c.disk("N-6 clamp thumbscrew", (px + side * 0.005, sy, sz), .0042, .0055, "brass", 12, (1, 0, 0))
    c.rod("N-6 lower cradle bar", reflector[0], reflector[1], .0034, "steel", 12)

    # Folded dark-green sun filter screen
    sf_pts = [
        (sx - 0.034, sy + 0.019, sz + 0.027), (sx + 0.034, sy + 0.019, sz + 0.027),
        (sx + 0.034, sy + 0.044, sz + 0.018), (sx - 0.034, sy + 0.044, sz + 0.018),
    ]
    c.mesh("N-6 sun filter glass", sf_pts, [(0, 1, 2, 3)], "sun_filter", smooth=False)
    for a, b in ((sf_pts[0], sf_pts[3]), (sf_pts[1], sf_pts[2]), (sf_pts[2], sf_pts[3])):
        c.strip("N-6 sun filter frame", a, b, .0030, .0030, "frame")
    c.rod("N-6 sun filter hinge", reflector[3], reflector[2], .0024, "steel", 10)


# ---------------------------------------------------------------------------
# Iconic Martin B-26B Center Pedestal (Twin R-2800-43 Throttle/Prop/Mixture/
# Supercharger Quadrants, 3-Axis Trim Wheels, Gear Wheel & Flap Airfoil Levers,
# Cowl-Flap Controls), Port Console (Fuel Cross-Feed/Hyd Valves, SCR-522 VHF,
# A-12 Oxygen), Starboard Console (BC-348 HF Radio, Circuit Breakers & Oxygen)
# ---------------------------------------------------------------------------


def build_consoles(c: MarauderShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]

    # =========================================================================
    # 1. ICONIC MARTIN B-26B CANTILEVERED CENTER CONTROL PEDESTAL
    #    (X in [-0.105, +0.105], Y = 1.74 .. 2.16, Z = 0.58 .. 0.76)
    # =========================================================================
    c.box("Center pedestal carcass", (0.0, 1.955, 0.655), (.196, .420, .148), "paint", .010)
    c.box("Center pedestal top deck", (0.0, 1.955, 0.733), (.186, .404, .012), "black", .003)
    for side in (-1, 1):
        c.box(f"Pedestal floor gusset {'R' if side > 0 else 'L'}",
              (side * 0.118, 1.955, 0.450), (.028, .340, .300), "zinc_chromate", .004)
        c.rod(f"Pedestal front strut {'R' if side > 0 else 'L'}",
              (side * 0.118, 2.115, 0.590), (side * 0.145, 2.155, FLOOR_Z + 0.015), .011, "frame", 12)

    # Brushed-alloy slotted twin R-2800-43 Double Wasp quadrant gate plate (Y = 1.91 .. 2.13)
    c.box("Engine quadrant housing", (0.0, 2.020, 0.755), (.172, .212, .036), "frame", .006)
    c.box("Engine quadrant gate plate", (0.0, 2.020, 0.775), (.162, .196, .008), "alloy", .002)

    # Paired Twin Throttles (X = -0.036, -0.018 — closest to pilot right hand)
    for tx, sfx in ((-0.036, "L"), (-0.018, "R")):
        c.box(f"Throttle slot {sfx}", (tx, 2.020, 0.780), (.007, .160, .006), "black", .0015)
        c.tube(f"Throttle lever {sfx}", [(tx, 2.025, 0.778), (tx, 2.040, 0.835), (tx, 2.058, 0.876)], .0054, "steel", 3)
        c.rod(f"Throttle Vernier grip {sfx}", (tx - 0.007, 2.058, 0.876),
              (tx + 0.007, 2.058, 0.876), .0115, "black", 20)
        c.disk(f"Throttle collar {sfx}", (tx, 2.048, 0.856), .0075, .008, "alloy", 16, (0, 0, 1))

    # Paired Twin Curtiss Electric Propeller Levers (X = +0.004, +0.020 — blue Vernier knobs)
    for px, sfx in ((0.004, "L"), (0.020, "R")):
        c.box(f"Prop slot {sfx}", (px, 2.020, 0.780), (.007, .148, .006), "black", .0015)
        c.tube(f"Prop lever {sfx}", [(px, 2.008, 0.778), (px, 2.016, 0.825), (px, 2.028, 0.855)], .0048, "alloy", 3)
        c.knob_sculpted(f"Prop Vernier knob {sfx}", px, 2.028, 0.863, .0085, .0085, .0095, "blue")

    # Paired Twin Mixture Levers (X = +0.042, +0.058 — red Vernier knobs)
    for mx, sfx in ((0.042, "L"), (0.058, "R")):
        c.box(f"Mixture slot {sfx}", (mx, 2.020, 0.780), (.007, .134, .006), "black", .0015)
        c.rod(f"Mixture lever {sfx}", (mx, 1.988, 0.778), (mx, 1.998, 0.837), .0042, "steel", 12)
        c.knob_sculpted(f"Mixture Vernier knob {sfx}", mx, 2.000, 0.845, .0082, .0082, .0090, "red")

    # Paired 2-Speed Supercharger / Blower Levers (outboard port of throttles: X = -0.068, -0.054)
    for cx, sfx in ((-0.068, "L"), (-0.054, "R")):
        c.box(f"Supercharger slot {sfx}", (cx, 2.020, 0.780), (.006, .120, .006), "black", .0015)
        c.rod(f"Supercharger lever {sfx}", (cx, 1.980, 0.778), (cx, 1.988, 0.825), .0038, "steel", 10)
        c.knob_sculpted(f"Supercharger knob {sfx}", cx, 1.989, 0.832, .0070, .0070, .0075, "yellow")

    # Quadrant friction lock wheel + Pedestal etched placard
    c.disk("Pedestal friction wheel", (-0.098, 2.020, 0.755), .020, .012, "black", 20, (1, 0, 0))
    c.disk("Pedestal friction nut", (-0.105, 2.020, 0.755), .0075, .006, "brass", 14, (1, 0, 0))
    c.placard_console("Pedestal", 0.0, 1.892, 0.741, 0.032, 0.148, side=0)

    # Landing Gear Lever (rubber tyre wheel knob), Wing Flap Lever (yellow airfoil knob) & Twin Cowl-Flap Levers
    c.box("Gear and flap gate", (0.0, 1.820, 0.747), (.166, .106, .022), "frame", .004)
    gear_flap = c.placard_console("GearFlap", 0.0, 1.760, 0.741, 0.024, 0.146, side=0)
    # Shared centre pedestal level with the eye: read from aft by both pilots (top = forward).
    c.cards.set_up_ref(gear_flap, (0.0, 1.0, 0.0))
    c.rod("Landing gear lever", (-0.052, 1.825, 0.755), (-0.052, 1.855, 0.830), .0050, "steel", 12)
    c.disk("Landing gear wheel knob", (-0.052, 1.857, 0.834), .0155, .011, "rubber", 22, (1, 0, 0))
    c.disk("Landing gear wheel hub", (-0.052, 1.857, 0.834), .0070, .013, "alloy", 16, (1, 0, 0))
    c.rod("Wing flap lever", (0.0, 1.820, 0.755), (0.0, 1.800, 0.820), .0048, "steel", 12)
    c.box("Wing flap airfoil knob", (0.0, 1.797, 0.824), (.028, .018, .008), "yellow", .0025)
    for cfx, sfx in ((0.044, "L"), (0.064, "R")):
        c.rod(f"Cowl flap lever {sfx}", (cfx, 1.830, 0.755), (cfx, 1.850, 0.810), .0040, "alloy", 10)
        c.knob_sculpted(f"Cowl flap knob {sfx}", cfx, 1.852, 0.816, .0072, .0072, .0072, "black")

    # 3-Axis Trim Wheels on Center Pedestal
    ew_x, ew_y, ew_z = -0.114, 1.855, 0.665
    c.disk("Elevator trim hub", (ew_x + 0.010, ew_y, ew_z), .012, .024, "steel", 16, (1, 0, 0))
    ew_pts = [(ew_x, ew_y + 0.068 * math.cos(math.tau * i / 36),
               ew_z + 0.068 * math.sin(math.tau * i / 36)) for i in range(37)]
    c.tube("Elevator trim wheel", ew_pts, .0080, "black", 3)
    for idx in (0, 9, 18, 27):
        c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z), ew_pts[idx], .0044, "steel", 10)
    c.disk("Rudder trim wheel", (0.0, 1.742, 0.665), .038, .014, "black", 24, (0, 1, 0))
    c.disk("Rudder trim boss", (0.0, 1.734, 0.665), .014, .010, "brass", 16, (0, 1, 0))
    c.disk("Aileron trim hub", (0.100, 1.855, 0.668), .012, .024, "steel", 16, (1, 0, 0))
    c.disk("Aileron trim wheel", (0.112, 1.855, 0.668), .036, .014, "black", 22, (1, 0, 0))
    c.placard_side("Trim", -0.100, 1.855, 0.718, 0.112, 0.024, normal_x=-1.0)

    # =========================================================================
    # 2. WIDE PORT & STARBOARD CONSOLE SHELVES (Y = 1.56 .. 2.24, Z_top = 0.680)
    # =========================================================================
    con_ys = [1.56, 1.78, 2.00, 2.22]
    for side, sfx, ix, z_top, z_bot in (
        (-1, "Port", 0.525, 0.680, 0.490),
        (1, "Starboard", 0.525, 0.680, 0.490),
    ):
        top_rings, front_rings = [], []
        for cy in con_ys:
            ox_t = fuselage_outer_x(cy, z_top, air_bvh) - 0.028
            ox_b = fuselage_outer_x(cy, z_bot, air_bvh) - 0.028
            if side < 0:
                top_rings.append([(-ox_t, cy, z_top), (-ix, cy, z_top)])
                front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_b, cy, z_bot)])
            else:
                top_rings.append([(ix, cy, z_top), (ox_t, cy, z_top)])
                front_rings.append([(ox_b, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{sfx} console deck", top_rings, "black", thickness=0.008, smooth=False)
        c.skin(f"{sfx} console carcass", front_rings, "paint", thickness=0.008, smooth=False)
        for cy in (con_ys[0], con_ys[-1]):
            ox_t = fuselage_outer_x(cy, z_top, air_bvh) - 0.028
            ox_b = fuselage_outer_x(cy, z_bot, air_bvh) - 0.028
            c.plate(f"{sfx} console end bulkhead", [
                (side * ix, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * ix, z_top),
            ], cy, .009, "frame", .0015)

    # =========================================================================
    # 3. PORT PILOT CONSOLE:
    #    - Hydraulic & Fuel Cross-Feed Valve Manifold + Emergency Hand Pump
    #    - SCR-522 VHF 4-Channel Radio Push-Button Box
    #    - Type A-12 Demand Oxygen Regulator + Corrugated Hose
    # =========================================================================
    c.box("Fuel and hyd valve manifold", (-0.640, 2.085, 0.710), (.180, .210, .054), "frame", .008)
    c.placard_console("FuelHyd", -0.640, 1.958, 0.688, 0.042, 0.155, side=0)
    for vy, vcol, vname in (
        (2.148, "red", "Fuel selector L"),
        (2.085, "yellow", "Fuel cross-feed valve"),
        (2.022, "red", "Fuel selector R"),
    ):
        c.disk(f"{vname} boss", (-0.630, vy, 0.742), .022, .010, "brass", 20, (0, 0, 1))
        c.box(f"{vname} pointer handle", (-0.630, vy, 0.754), (.054, .012, .012), vcol, .003)
        c.disk(f"{vname} cap nut", (-0.630, vy, 0.762), .007, .005, "steel", 12, (0, 0, 1))
    for j, vx in enumerate((-0.700, -0.675)):
        c.tube(f"Fuel manifold pipe {j}", [
            (vx, 1.980, 0.688), (vx, 2.085, 0.688), (vx, 2.180, 0.688), (vx, 2.215, 0.688),
        ], .0065, "copper" if j == 0 else "yellow", 3)
    # Emergency Hydraulic Hand Pump Lever
    c.box("Hyd hand pump cylinder", (-0.550, 1.895, 0.710), (.042, .105, .048), "alloy", .006)
    c.rod("Hyd hand pump handle", (-0.550, 1.895, 0.732), (-0.550, 1.855, 0.845), .0065, "steel", 14)
    c.knob_sculpted("Hyd hand pump grip", -0.550, 1.851, 0.852, .011, .011, .015, "yellow")

    # SCR-522 VHF 4-Channel Control Box (Mid Port Console, Y = 1.74 .. 1.91)
    c.box("SCR-522 VHF box", (-0.665, 1.825, 0.716), (.150, .150, .066), "black", .007)
    c.placard_side("Radio", -0.588, 1.825, 0.732, 0.128, 0.026, normal_x=1.0)
    for k, btn_col in enumerate(("red", "ink", "ink", "ink", "yellow")):
        by = 1.768 + k * 0.028
        c.disk("SCR-522 button bezel", (-0.640, by, 0.751), .0095, .006, "steel", 16, (0, 0, 1))
        c.disk("SCR-522 channel button", (-0.640, by, 0.757), .0070, .008, btn_col, 14, (0, 0, 1))

    # Pilot Type A-12 Demand Oxygen Regulator + Corrugated Hose (Aft Port Console, Y = 1.58 .. 1.72)
    c.box("Pilot oxygen regulator", (-0.665, 1.645, 0.722), (.140, .122, .078), "oxygen_blue", .008)
    c.placard_console("Oxygen", -0.665, 1.645, 0.764, 0.098, 0.036, side=-1)
    c.disk("Pilot oxygen dial knob", (-0.592, 1.645, 0.722), .018, .012, "green", 18, (1, 0, 0))
    c.tube("Pilot corrugated oxygen hose", [
        (-0.665, 1.588, 0.714), (-0.675, 1.525, 0.692), (-0.690, 1.460, 0.712), (-0.695, 1.405, 0.745),
    ], .0095, "rubber", 4)
    c.box("Pilot oxygen hose clip", (-0.695, 1.402, 0.745), (.036, .042, .032), "frame", .003)

    # =========================================================================
    # 4. STARBOARD CO-PILOT CONSOLE:
    #    - Guarded Electrical Distribution & Circuit Breaker Panel
    #    - Iconic BC-348 HF Communications Receiver with Tuning Dial
    #    - Co-Pilot Type A-12 Demand Oxygen Regulator + Corrugated Hose
    # =========================================================================
    c.box("Electrical breaker chassis", (0.640, 2.095, 0.710), (.172, .198, .054), "frame", .008)
    c.box("Electrical breaker Bakelite", (0.640, 2.095, 0.739), (.154, .180, .008), "black", .002)
    c.placard_console("Overhead", 0.640, 2.190, 0.745, 0.0113, 0.132, side=0)  # same strip aspect: shares the overhead slot
    for row_i, rx in enumerate((0.592, 0.642, 0.692)):
        for col_i in range(5):
            by = 2.018 + col_i * 0.035
            c.disk("Breaker collar", (rx, by, 0.745), .0075, .005, "steel", 16, (0, 0, 1))
            c.disk("Breaker plunger", (rx, by, 0.751), .0050, .010, "black", 14, (0, 0, 1))
            c.disk("Breaker cap", (rx, by, 0.757), .0035, .003,
                   "red" if (row_i == 0 and col_i in (0, 3)) else "ink", 12, (0, 0, 1))
        c.tube("Breaker guard rail", [
            (rx - 0.012, 2.006, 0.742), (rx - 0.012, 2.010, 0.762),
            (rx - 0.012, 2.168, 0.762), (rx - 0.012, 2.172, 0.742),
        ], .0022, "steel", 2)

    # Iconic BC-348 HF Radio Receiver Rack (Mid Starboard Console, Y = 1.74 .. 1.97)
    c.box("BC-348 radio chassis", (0.655, 1.855, 0.740), (.165, .218, .112), "frame", .009)
    c.box("BC-348 front faceplate", (0.571, 1.855, 0.742), (.012, .204, .098), "black", .003)
    c.placard_console("Radio", 0.655, 1.855, 0.798, 0.172, 0.040, side=1)
    r_rad = 0.034
    n_rad = 28
    verts_rad = [(0.563, 1.896 - r_rad * math.cos(math.tau * k / n_rad),
                  0.744 + r_rad * math.sin(math.tau * k / n_rad)) for k in range(n_rad)]
    rad_obj = c.card("BC-348 tuning dial", verts_rad, [tuple(range(n_rad))], "dial")
    uv_rad = rad_obj.data.uv_layers.new().data
    for poly in rad_obj.data.polygons:
        for li in poly.loop_indices:
            vi = rad_obj.data.loops[li].vertex_index
            co = rad_obj.data.vertices[vi].co
            u = 0.5 + 0.48 * (1.896 - co.y) / r_rad
            v = 0.5 + 0.48 * (co.z - 0.744) / r_rad
            uv_rad[li].uv = c.uv("RadioDial", u, v)
    c.atlas_objects.add(rad_obj)
    rad_ring = [(0.561, 1.896 - (r_rad + 0.002) * math.cos(math.tau * k / 32),
                 0.744 + (r_rad + 0.002) * math.sin(math.tau * k / 32)) for k in range(33)]
    c.tube("BC-348 dial bezel", rad_ring, .0048, "steel", 3)
    for ky, kz in ((1.822, 0.766), (1.822, 0.722), (1.782, 0.766), (1.782, 0.722)):
        c.disk("BC-348 knob collar", (0.564, ky, kz), .010, .005, "alloy", 18, (1, 0, 0))
        c.disk("BC-348 vernier knob", (0.557, ky, kz), .0080, .012, "black", 16, (1, 0, 0))
    c.tube("BC-348 coax cable", [
        (0.640, 1.746, 0.725), (0.640, 1.716, 0.695), (0.655, 1.690, 0.683),
    ], .0050, "rubber", 3)

    # Co-Pilot Type A-12 Demand Oxygen Regulator + Corrugated Hose (Aft Starboard Console, Y = 1.58 .. 1.72)
    c.box("Co-pilot oxygen regulator", (0.665, 1.645, 0.722), (.140, .122, .078), "oxygen_blue", .008)
    c.placard_console("Oxygen", 0.665, 1.645, 0.764, 0.098, 0.036, side=1)
    c.disk("Co-pilot oxygen dial knob", (0.592, 1.645, 0.722), .018, .012, "green", 18, (1, 0, 0))
    c.tube("Co-pilot corrugated oxygen hose", [
        (0.665, 1.588, 0.714), (0.675, 1.525, 0.692), (0.690, 1.460, 0.712), (0.695, 1.405, 0.745),
    ], .0095, "rubber", 4)
    c.box("Co-pilot oxygen hose clip", (0.695, 1.402, 0.745), (.036, .042, .032), "frame", .003)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: MarauderShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    rings = []
    for yf in (1.40, 1.68, 1.96, 2.24, 2.50):
        ox_hi = fuselage_outer_x(yf, 0.88, air_bvh) - 0.028
        ox_lo = fuselage_outer_x(yf, FLOOR_Z + 0.04, air_bvh) - 0.028
        rings.append([
            (ox_hi, yf, 0.88), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.88),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.56, 0.71), (0.56, 0.71), (0.56, 1.02), (-0.56, 1.02),
    ], PANEL_Y + 0.020, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.76, 0.90), (-0.82, FLOOR_Z), (0.82, FLOOR_Z), (0.76, 0.90),
        (0.45, 1.08), (-0.45, 1.08),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="b26b_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "b26b_cockpit_atlas.png")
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

        c = MarauderShowcaseCockpit(atlas_path, surface_maps)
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
        generate_b26b_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/b26b/model/b26b_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/b26b/model/b26b_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
