"""Build the showcase Douglas C-47A-15-DK Skytrain flight-deck cockpit
("THAT'S ALL, BROTHER", 3X-W, 42-92847, twin Pratt & Whitney R-1830-92 Twin Wasp, June 1944).

Fitted directly to `c47_lod0.glb` exterior BVHs (`ExteriorSkin`, `ExteriorGlass`, `ExteriorFrame`)
so the side-by-side troop-carrier flight deck — port pilot station (`X = -0.340 m`) & starboard
co-pilot station (`X = +0.340 m`), USAAF ANA 611 Interior Green sidewalls & roof headliner, Zinc
Chromate Yellow-Green (ANA 603) structural ribs & floor channels, recessed matte-black crinkle
instrument shroud & panel with shock-mounted pilot 6-pack, central paired twin Pratt & Whitney
R-1830-92 Twin Wasp engine bank, co-pilot duplicate flight & systems gauges, center-mullion
magnetic whiskey compass (unarmed transport: zero reflector gunsight), iconic Douglas floor-mounted
central control pedestal (paired throttles, prop-pitch/feathering, mixture & carb-air levers,
large spoked elevator/aileron/rudder trim wheels, hydraulic landing-gear & flap selectors, cowl-flap
controls), dual Douglas curved ram's-horn control yokes & cast-aluminum rudder pedals with toe-brake
linkages, iconic overhead C-47 eyebrow switch/radio panel (magnetos, starter/booster/primer, pitot/
de-icer/nav/landing lights, red/amber/green paratroop jump-signal switch & lamp box, windshield
wiper actuators), port pilot console (hydraulic hand pump, emergency brake T-handle, fuel selector,
A-12 oxygen regulator & sidewall map case), starboard co-pilot console (SCR-522 VHF + BC-348 HF
radio racks, guarded circuit-breaker panel & A-12 oxygen), stepped Douglas V-pane laminated
windscreens & sliding side windows with flush sill fairings, side-by-side padded leather seats with
armrests, and aft navigator/radio doorway bulkhead with rolled olive-drab cargo curtain — seals
cleanly with zero exterior skin penetration and zero floating parts while preserving every live
node and material contract expected by `FighterCockpit.cs` (`Fit.Skytrain`).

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
    from build_ju88_cockpit import (  # noqa: E402
        build_recessed_bezel,
        cable_loom,
        corner_gusset,
        corrugated_hose,
        fairing_gusset_web,
        gated_quadrant_deck,
        hex_bolt,
        knurled_handwheel,
        lathe,
        overhead_latch_assembly,
        padded_roll,
        quilted_diamond_panel,
        rivet_frame_strip,
        sculpted_headrest,
        sculpted_overhead_console,
    )


# ---------------------------------------------------------------------------
# Authoritative Douglas C-47A-15-DK Skytrain Flight-Deck Coordinates (Blender)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG (SPINNER_TIP_Y = 7.00).
# ---------------------------------------------------------------------------

PILOT_X = -0.340
COPILOT_X = 0.340
PILOT_EYE = (-0.340, 4.480, 1.220)
FLOOR_Z = 0.480
PANEL_Y = 5.180
BLIND_Y = 5.160
AFT_BULKHEAD_Y = 4.025
FWD_FIREWALL_Y = 5.505


# ---------------------------------------------------------------------------
# 2048x2048 Showcase C-47A Twin Pratt & Whitney R-1830-92 Dial & Placard Atlas
# Calibrated 1:1 to FighterCockpit.cs Fit.Skytrain sweeps (MPH 0-300, FT, FPM,
# RPM 0-3500, MAP 10-60 inHg, CHT 0-300 C, Oil 0-120 C, 3-axis trim).
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "c47"
ART_PX = 512

# Exact UsClimbMarks & ClimbAngles from FighterCockpit.cs (1000 ft/min)
US_CLIMB_MARKS = ("6", "4", "2", "1", "0", "1", "2", "4", "6")
US_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# (title, unit, marks, angles_cw_from_12, minor_divisions)
C47_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.Skytrain: Linear(mph, 0, 300, -144, 144) — C-47A Vne 255 mph
    "Airspeed": ("AIR SPEED", "M.P.H.", (0, 50, 100, 150, 200, 250, 300),
                 tuple(-144 + 288 * i / 6 for i in range(7)), 5),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("RATE OF CLIMB", "1000 FT/MIN", US_CLIMB_MARKS, US_CLIMB_ANGLES, 2),
    "Altitude": ("ALTIMETER", "FEET x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "x1000", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("DIR GYRO", "SPERRY", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("TURN & BANK", "AN 5820-1", (), (), 1),
    "Clock": ("ELAPSED TIME", "8 DAYS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    # FighterCockpit.cs Fit.Skytrain: Linear(rpm, 0, 3500, -135, 135) — R-1830-92 Twin Wasp
    "RpmLeft": ("TACHOMETER L", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "RpmRight": ("TACHOMETER R", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                 tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    # FighterCockpit.cs Fit.Skytrain: Linear(map, 10, 60, -135, 135) — R-1830-92 (max 44 inHg)
    "BoostLeft": ("MAN PRESS L", "IN. HG", (10, 20, 30, 40, 50, 60),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "BoostRight": ("MAN PRESS R", "IN. HG", (10, 20, 30, 40, 50, 60),
                   tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    # FighterCockpit.cs Fit.Skytrain: Linear(chtC, 0, 300, -135, 135)
    "CoolantLeft": ("CYL HEAD L", "°C", (0, 50, 100, 150, 200, 250, 300),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "CoolantRight": ("CYL HEAD R", "°C", (0, 50, 100, 150, 200, 250, 300),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    # FighterCockpit.cs Fit.Skytrain: Linear(oilC, 0, 120, -135, 135)
    "OilTempLeft": ("OIL TEMP L", "°C", (0, 20, 40, 60, 80, 100, 120),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTempRight": ("OIL TEMP R", "°C", (0, 20, 40, 60, 80, 100, 120),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilPressLeft": ("OIL PRESS L", "P.S.I.", (0, 25, 50, 75, 100),
                     (-135, -67.5, 0, 67.5, 135), 5),
    "OilPressRight": ("OIL PRESS R", "P.S.I.", (0, 25, 50, 75, 100),
                      (-135, -67.5, 0, 67.5, 135), 5),
    "FuelPress": ("FUEL PRESS L", "P.S.I.", (0, 5, 10, 15, 20, 25),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "FuelPressRight": ("FUEL PRESS R", "P.S.I.", (0, 5, 10, 15, 20, 25),
                       tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "FuelQty": ("FUEL QTY", "U.S. GAL", (0, 200, 400, 600, 800),
                (-135, -67.5, 0, 67.5, 135), 4),
    "FuelAux": ("AUX TANK", "U.S. GAL", (0, 50, 100, 150, 200),
                (-135, -67.5, 0, 67.5, 135), 5),
    # TO 1C-47-1 Fig. 1-11 / 1-12 additions: brake, temperatures, flap, RMI & autopilot indicators
    "BrakePress": ("BRAKE PRESS", "P.S.I.", (0, 250, 500, 750, 1000),
                   (-135, -67.5, 0, 67.5, 135), 5),
    "FreeAir": ("FREE AIR TEMP", "°C", (-40, -20, 0, 20, 40, 60),
                (-135, -81, -27, 27, 81, 135), 5),
    "CarbAir": ("CARB AIR TEMP", "°C", (-40, -20, 0, 20, 40, 60),
                (-135, -81, -27, 27, 81, 135), 5),
    "FlapPos": ("WING FLAPS", "UP / DOWN", ("UP", "1/4", "1/2", "3/4", "DN"),
                (-135, -67.5, 0, 67.5, 135), 5),
    "RMI": ("", "", (), (), 1),
    "AutopilotDir": ("", "", (), (), 1),
    "AutopilotAtt": ("", "", (), (), 1),
    "Suction": ("SUCTION", "IN. HG", (0, 2, 4, 6, 8, 10),
                tuple(-135 + 270 * i / 5 for i in range(6)), 4),
    "Hydraulic": ("HYD PRESS", "P.S.I.", (0, 500, 1000, 1500),
                  (-135, -45, 45, 135), 5),
    "PitchTrim": ("ELEV TRIM", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AIL TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUD TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "RadioDial": ("BC-348-N", "KC / MC", (200, 500, 1.5, 3.5, 6.0, 12.0, 18.0),
                  tuple(-135 + 270 * i / 6 for i in range(7)), 4),
}

C47_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # Airspeed 0-300 mph: green 85-195 (-62..+43), yellow 195-255 (+43..+101), red 255-300 (+101..+144)
    "Airspeed": [(-62, 43, (58, 152, 68)), (43, 101, (218, 172, 42)), (101, 144, (202, 46, 36))],
    # R-1830-92 RPM 0-3500: green 1650-2350 (-8..+46), yellow 2350-2700 (+46..+73), red 2700-3500 (+73..+135)
    "RpmLeft": [(-8, 46, (58, 152, 68)), (46, 73, (218, 172, 42)), (73, 135, (202, 46, 36))],
    "RpmRight": [(-8, 46, (58, 152, 68)), (46, 73, (218, 172, 42)), (73, 135, (202, 46, 36))],
    # R-1830-92 MAP 10-60 inHg: green 24-36 (-59..+5), yellow 36-44 (+5..+49), red 44-60 (+49..+135)
    "BoostLeft": [(-59, 5, (58, 152, 68)), (5, 49, (218, 172, 42)), (49, 135, (202, 46, 36))],
    "BoostRight": [(-59, 5, (58, 152, 68)), (5, 49, (218, 172, 42)), (49, 135, (202, 46, 36))],
    # CHT 0-300 C: green 120-230 (-27..+72), yellow 230-260 (+72..+99), red 260-300 (+99..+135)
    "CoolantLeft": [(-27, 72, (58, 152, 68)), (72, 99, (218, 172, 42)), (99, 135, (202, 46, 36))],
    "CoolantRight": [(-27, 72, (58, 152, 68)), (72, 99, (218, 172, 42)), (99, 135, (202, 46, 36))],
    # Oil Temp 0-120 C: green 40-80 (-45..+45), yellow 80-95 (+45..+79), red 95-120 (+79..+135)
    "OilTempLeft": [(-45, 45, (58, 152, 68)), (45, 79, (218, 172, 42)), (79, 135, (202, 46, 36))],
    "OilTempRight": [(-45, 45, (58, 152, 68)), (45, 79, (218, 172, 42)), (79, 135, (202, 46, 36))],
    "OilPressLeft": [(-135, -54, (202, 46, 36)), (27, 108, (58, 152, 68))],
    "OilPressRight": [(-135, -54, (202, 46, 36)), (27, 108, (58, 152, 68))],
    "FuelPress": [(-135, -70, (202, 46, 36)), (-16, 48, (58, 152, 68))],
    "FuelPressRight": [(-135, -70, (202, 46, 36)), (-16, 48, (58, 152, 68))],
    "FuelQty": [(-135, -96, (202, 46, 36))],
    "FuelAux": [(-135, -90, (202, 46, 36))],
    "BrakePress": [(-18, 63, (58, 152, 68))],
    "FreeAir": [(-45, 45, (58, 152, 68))],
    "CarbAir": [(-27, 27, (58, 152, 68))],
    "Suction": [(-34, -20, (58, 152, 68))],
    "Hydraulic": [(-18, 45, (58, 152, 68))],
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
    "FuelPress": "AN 5772-1",
    "FuelQty": "AN 5772-4",
    "Suction": "AN 5771-1",
    "Hydraulic": "AN 5771-4",
    "RadioDial": "SC BC-348-N",
}

# Authentic Douglas C-47A-15-DK Skytrain ("THAT'S ALL, BROTHER" 42-92847 3X-W) etched placards
C47_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ("DOUGLAS C-47A-15-DK · 42-92847", "2× R-1830-92 · VNE 255 MPH · 44 IN HG", 7.69, "yellow"),
    "Pedestal": ("DOUGLAS ENGINE PEDESTAL", "THROTTLE · PROP FEATHER · MIXTURE · CARB", 4.67, "dark"),
    "Trim": ("3-AXIS TRIM CONTROLS", "ELEVATOR · AILERON · RUDDER", 4.92, "dark"),
    "GearFlap": ("HYDRAULIC GEAR · WING FLAPS", "UP / NEUT / DN · 800 PSI HYD · COWL", 6.31, "dark"),
    "GearLamps": ("MAIN GEAR WARNING", "L  ·  UNSAFE  ·  R", 4.27, "dark"),
    "JumpSignal": ("PARATROOP JUMP SIGNAL", "RED STANDBY · AMBER HOOK UP · GREEN GO", 7.33, "red"),
    "Overhead": ("EYEBROW IGNITION · DE-ICE · LIGHTS", "MAG L/R · START · BOOST · PITOT · NAV", 13.44, "dark"),
    "FuelHyd": ("PORT HYDRAULIC & FUEL", "HAND PUMP · EMERG BRAKE · FUEL SEL", 3, "red"),
    "Radio": ("SCR-522 VHF  /  BC-348-N HF", "A · B · C · D · COMMAND · INTERPHONE", 4.42, "dark"),
    "Autopilot": ("C-1 AUTOPILOT CONTROL", "ENGAGE · TURN · SENSITIVITY · RELEASE", 4.8, "dark"),
    "FuelSelector": ("FUEL INDICATOR SELECTOR", "MAIN · AUX · OFF", 4.2, "dark"),
    "Warning": ("ENGINE FIRE · CHT · DOOR OPEN", "FIRE L/R · CRITICAL TEMP · DOOR", 4.6, "red"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(C47_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(C47_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_c47_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Douglas C-47A Twin R-1830-92 dial & placard atlas."""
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
        "RMI", "AutopilotDir", "AutopilotAtt",
    }

    for idx, (name, spec) in enumerate(C47_DIALS.items()):
        rng = random.Random(idx * 211 + 4747)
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

        for a0, a1, col in C47_ARCS.get(name, ()):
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

        if name in {"Horizon", "AutopilotAtt"}:
            # Static pitch horizon & miniature wings (covered by live HorizonBall on pilot gauge,
            # cleanly visible on co-pilot duplicate artificial horizon!)
            draw.pieslice((c - 186, c - 186, c + 186, c + 186), 180, 360, fill=(46, 62, 78))
            draw.pieslice((c - 186, c - 186, c + 186, c + 186), 0, 180, fill=(52, 42, 30))
            draw.line((c - 182, c, c + 182, c), fill=ink, width=6)
            for dy_p in (-46, 46):
                draw.line((c - 56, c + dy_p, c + 56, c + dy_p), fill=muted, width=4)
            draw.line((c - 86, c + 4, c - 26, c + 4), fill=(228, 178, 52), width=8)
            draw.line((c + 26, c + 4, c + 86, c + 4), fill=(228, 178, 52), width=8)
            draw.ellipse((c - 10, c - 6, c + 10, c + 14), fill=(228, 178, 52))
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 194
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)
            if name == "AutopilotAtt":
                draw.text((c, 366), "AUTOPILOT ATTITUDE", font=fonts[18], fill=muted, anchor="mm")

        elif name in {"Direction", "AutopilotDir"}:
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(28, 32, 32), outline=muted, width=5)
            # Crisp Sperry directional gyro drum tape marks (covered by live DirectionCard on pilot gauge,
            # cleanly visible on co-pilot duplicate directional gyro!)
            for gx_off, glbl in ((-110, "33"), (-55, "N"), (0, "3"), (55, "6"), (110, "E")):
                draw.line((c + gx_off, 198, c + gx_off, 232), fill=ink, width=5)
                draw.text((c + gx_off, 268), glbl, font=fonts[28], fill=ink, anchor="mm")
            for gx_sub in range(-132, 133, 22):
                draw.line((c + gx_sub, 198, c + gx_sub, 214), fill=muted, width=3)
            draw.line((c, 156, c, 196), fill=(228, 178, 52), width=6)
            if name == "AutopilotDir":
                draw.text((c, 366), "AUTOPILOT DIR", font=fonts[18], fill=muted, anchor="mm")

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 68), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(110, 116, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 228, 176), width=6)

        elif name == "RMI":
            draw.ellipse((c - 174, c - 174, c + 174, c + 174), outline=(66, 72, 68), width=3)
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=muted, width=2)
            for ang, glbl in ((0, "N"), (90, "E"), (180, "S"), (270, "W")):
                gx, gy = dial_pt(ang, 146)
                draw.text((gx, gy), glbl, font=fonts[30], fill=ink, anchor="mm")
            for deg in range(0, 360, 30):
                draw.line((dial_pt(deg, 174), dial_pt(deg, 156)), fill=muted, width=4)
            for ang, col in ((32, (232, 190, 64)), (212, (86, 186, 110))):
                draw.line((dial_pt(ang + 180, 34), dial_pt(ang, 132)), fill=col, width=7)
                draw.polygon([dial_pt(ang, 156), dial_pt(ang - 6, 124), dial_pt(ang + 6, 124)], fill=col)
            draw.text((c, 366), "RADIO MAG IND", font=fonts[18], fill=muted, anchor="mm")
            draw.ellipse((c - 13, c - 13, c + 13, c + 13), fill=(36, 38, 36), outline=ink, width=3)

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

        elif name in {"OilPressLeft", "OilPressRight", "FuelPress", "FuelPressRight", "FuelAux",
                      "BrakePress", "FreeAir", "CarbAir", "Suction", "Hydraulic", "Clock"}:
            if name == "Clock":
                draw.text((c, 168), "USAAF", font=fonts[20], fill=muted, anchor="mm")
                draw.ellipse((c - 48, c + 44, c + 48, c + 140), outline=muted, width=3)
                draw.line((c, c + 92, c + 20, c + 68), fill=ink, width=4)
                for ang_c, rad_c, wid_c in ((306.0, 124, 10), (42.0, 174, 7)):
                    x1, y1 = dial_pt(ang_c, rad_c)
                    x0, y0 = dial_pt(ang_c + 180, 26)
                    draw.line((x0, y0, x1, y1), fill=ink, width=wid_c)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)
            else:
                ang_park = {
                    "OilPressLeft": 56.0, "OilPressRight": 58.0,
                    "FuelPress": 22.0, "FuelPressRight": 22.0,
                    "FuelAux": 72.0, "BrakePress": 42.0,
                    "FreeAir": 0.0, "CarbAir": -6.0,
                    "Suction": -27.0, "Hydraulic": 18.0,
                }[name]
                px1, py1 = dial_pt(ang_park, 174)
                px0, py0 = dial_pt(ang_park + 180, 36)
                draw.line((px0, py0, px1, py1), fill=ink, width=8)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip


    for name, (l1, l2, aspect, style) in C47_PLACARDS.items():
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
    """Synthesize 7 seamless 512x512 procedural USAAF C-47A PBR material sets:
    matte black crinkle, ANA 611 Interior Green, Dull Dark Green frame, Zinc Chromate ANA 603,
    brushed 24S-T aluminum, dark pebbled leather, and ribbed vulcanized rubber."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19440606)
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

    # 3. USAAF Dull Dark Green (ANA 606) windscreen & side-window framing (#3b4e32)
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

    # 5. Brushed 24S-T Alclad Aluminum (yoke columns, rudder pedals, pedestal gates, framing)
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

    # 6. Dark Pebbled Leather (seat pads, armrests, headrests, glare-shield crash brow, map case)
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

    # 7. Ribbed Vulcanized Dark Rubber (floorboards, heel mats, yoke bellows boots, seals, oxygen hoses)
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
# Exterior LOD0 BVH & Exact 7x15 Douglas Windscreen / Roof-Cap Grid Extraction
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import c47_lod0.glb once to extract ExteriorSkin/Glass/Frame BVHs + exact 7x15 flight-deck grid."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    skin_obj = bpy.data.objects.get("ExteriorSkin")
    glass_obj = bpy.data.objects.get("ExteriorGlass")
    frame_obj = bpy.data.objects.get("ExteriorFrame")
    if skin_obj is None or glass_obj is None:
        raise RuntimeError(f"{exterior_path} is missing ExteriorSkin or ExteriorGlass")

    def bvh_for(objs: list[bpy.types.Object | None]) -> BVHTree:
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

    # Reconstruct exact 7x15 flight-deck surface grid (ws_sts = 1.48..2.98 -> Y_sill = 5.52..4.02)
    # from ExteriorGlass (windscreen + sliding side windows) + CockpitRoofCap in ExteriorSkin.
    all_pts: dict[tuple[int, int, int], tuple[float, float, float]] = {}

    mw_g = glass_obj.matrix_world
    for v in glass_obj.data.vertices:
        p = mw_g @ v.co
        if 3.95 <= p.y <= 5.60 and p.z >= 0.70:
            k = (int(round(p.x * 10000)), int(round(p.y * 10000)), int(round(p.z * 10000)))
            all_pts[k] = (float(p.x), float(p.y), float(p.z))

    mw_s = skin_obj.matrix_world
    for v in skin_obj.data.vertices:
        p = mw_s @ v.co
        if any(abs(p.y - yb) < 0.0025 for yb in (4.78, 4.52, 4.26, 4.02)) and abs(p.x) < 0.56 and p.z >= 1.30:
            k = (int(round(p.x * 10000)), int(round(p.y * 10000)), int(round(p.z * 10000)))
            all_pts[k] = (float(p.x), float(p.y), float(p.z))

    rows: list[list[tuple[float, float, float]]] = [[] for _ in range(7)]
    for p in all_pts.values():
        best_r = None
        if abs(p[1] - 5.52) < 0.006:
            best_r = 0
        elif 5.272 <= p[1] <= 5.345:
            best_r = 1
        elif 5.012 <= p[1] <= 5.085:
            best_r = 2
        elif abs(p[1] - 4.78) < 0.006:
            best_r = 3
        elif abs(p[1] - 4.52) < 0.006:
            best_r = 4
        elif abs(p[1] - 4.26) < 0.006:
            best_r = 5
        elif abs(p[1] - 4.02) < 0.006:
            best_r = 6
        if best_r is not None:
            rows[best_r].append(p)

    # Sort each row from port sill (j=0, -X) -> crown (j=7, X=0) -> starboard sill (j=14, +X)
    # and enforce exact bilateral symmetry
    deck_grid: list[list[tuple[float, float, float]]] = []
    for r, row in enumerate(rows):
        row.sort(key=lambda q: q[0])
        if len(row) != 15:
            raise RuntimeError(f"Expected 15 points on C-47A deck row {r}, got {len(row)}")
        sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * 15
        for j in range(7):
            a, b = row[j], row[14 - j]
            x = 0.5 * (abs(a[0]) + abs(b[0]))
            y = 0.5 * (a[1] + b[1])
            z = 0.5 * (a[2] + b[2])
            sym[j] = (-x, y, z)
            sym[14 - j] = (x, y, z)
        sym[7] = (0.0, row[7][1], row[7][2])
        deck_grid.append(sym)

    return {
        "air_bvh": bvh_for([skin_obj]),
        "glass_bvh": bvh_for([glass_obj]),
        "hull_bvh": bvh_for([skin_obj, glass_obj]),
        "full_bvh": bvh_for([skin_obj, glass_obj, frame_obj]),
        "deck_grid": deck_grid,
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of the C-47A fuselage/glazing hull at (y, z)."""
    y_q = max(3.96, min(5.58, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((0.01, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.25)
    if hit is not None and 0.04 < abs(hit.x) < 1.15:
        return abs(hit.x)
    hit2, _, _, _ = hull_bvh.ray_cast(Vector((1.20, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.18)
    if hit2 is not None and 0.04 < abs(hit2.x) < 1.15:
        return abs(hit2.x)
    return 0.72


def hull_top_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    """Measure exact exterior roof/windscreen top Z at (x, y)."""
    y_q = max(3.96, min(5.58, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 2.20)), Vector((0.0, 0.0, -1.0)), 2.00)
    if hit is not None and hit.z > 0.50:
        return float(hit.z)
    return 1.45


def canopy_sill_at(y: float, deck_grid: list[list[tuple[float, float, float]]]) -> tuple[float, float]:
    """Interpolate exterior flight-deck lower glazing sill (|x|, z) along deck_grid."""
    pts = [(r[14][1], abs(r[14][0]), r[14][2]) for r in deck_grid]
    if y >= pts[0][0]:
        return pts[0][1], pts[0][2]
    if y <= pts[-1][0]:
        return pts[-1][1], pts[-1][2]
    for (y0, x0, z0), (y1, x1, z1) in zip(pts, pts[1:]):
        if y0 >= y >= y1:
            t = (y0 - y) / max(1e-6, y0 - y1)
            return x0 * (1.0 - t) + x1 * t, z0 * (1.0 - t) + z1 * t
    return 0.780, 0.890


def _clamp_inside_hull(
    x: float,
    y: float,
    z: float,
    hull_bvh: BVHTree,
    margin: float = 0.022,
) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = hull_outer_x(y, z, hull_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Douglas C-47A-15-DK Skytrain Cockpit Builder Context
# ---------------------------------------------------------------------------


class SkytrainShowcaseCockpit:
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

        # Material names avoid SpitfireCockpit.SetFinishes legacy overrides so Godot preserves
        # our procedural USAAF ANA 611 / Zinc Chromate / crinkle / alloy / leather / rubber PBR maps,
        # while matching cockpit_geometry.toml globs (*Frame*, *Crackle*, *Blind*).
        panel_mat = image_material("C47PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("C47BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        subpanel_mat = image_material("C47SubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        green_mat = image_material("C47InteriorGreenTub", green_alb, green_nrm, uv_scale=2.4, orm_path=green_orm)
        frame_mat = image_material("C47DullGreenFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        zinc_mat = image_material("C47ZincChromate", zinc_alb, zinc_nrm, uv_scale=2.8, orm_path=zinc_orm)
        alloy_mat = image_material("C47BrushedAlloy", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm)
        leather_mat = image_material("C47Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("C47Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "subpanel": subpanel_mat,
            "paint": green_mat,
            "frame": frame_mat,
            "flange": material("C47FrameFlange", (.044, .060, .038), .44, .24),
            "zinc_chromate": zinc_mat,
            "alloy": alloy_mat,
            "steel": material("C47GunmetalSteel", (.24, .25, .24), .34, .82),
            "fastener": material("C47Fasteners", (.34, .35, .33), .36, .74),
            "black": material("C47Bakelite", (.020, .019, .018), .36, .03),
            "doorway": material("C47DoorwayDark", (.012, .014, .012), .85, .02),
            "curtain": material("C47OliveCurtain", (.115, .130, .072), .88, .02),
            "quilt": material("C47QuiltInsulation", (.050, .076, .050), .86, .02),
            "duct_canvas": material("C47CanvasDuct", (.30, .28, .21), .84, .02),
            "brass": material("C47Brass", (.44, .28, .084), .34, .84),
            "copper": material("C47Copper", (.46, .20, .092), .38, .80),
            "oxide": material("C47OxidePrimer", (.155, .068, .044), .54, .20),
            "red": material("C47Red", (.48, .036, .022), .38, .05),
            "amber": material("C47AmberLamp", (.76, .42, .035), .28, .04),
            "yellow": material("C47Yellow", (.76, .50, .032), .42, .02),
            "green": material("C47GreenLamp", (.065, .240, .088), .28, .04),
            "blue": material("C47PropBlue", (.048, .148, .340), .38, .08),
            "oxygen_blue": material("C47OxygenBlue", (.048, .095, .148), .44, .18),
            "leather": leather_mat,
            "webbing": material("C47Webbing", (.25, .26, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("C47Needle", (.86, .84, .64), .48, .04),
            "armour_edge": material("C47ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("C47DialAtlas", atlas_path, roughness=.64, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "armour_edge", "dial"}:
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
        spec = C47_PLACARDS.get(slot_key)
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
        build_recessed_bezel(
            self, name, x, y, z, r, action=action, tile=tile,
            flange_mat=flange_mat, code_mat=None, screw_mat="fastener",
        )

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "C47DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "C47DialAtlas") -> None:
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
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "ArmourEdge", "ReflectorPane")):
                continue
            is_roof = nm.startswith(("Flight deck roof headliner", "Ceiling "))
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                ox = hull_outer_x(p.y, p.z, hull_bvh)
                tz = hull_top_z(p.x, p.y, hull_bvh)
                pen_mm = 0.0
                if not is_roof and abs(p.x) > ox + 0.001:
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
        print(f"C-47A Skytrain cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Watertight ANA 611 / Zinc Chromate Flight-Deck Tub, Aft Navigator/Radio
# Doorway Bulkhead + Rolled Cargo Curtain, Side-by-Side Troop-Carrier Seats,
# Dual Douglas Curved Ram's-Horn Control Yokes & Cast Rudder Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: SkytrainShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    deck_grid = ext["deck_grid"]

    # 1. Watertight curved ANA 611 Interior Green flight-deck tub (Y = 4.025 .. 5.500).
    # Every vertex stays strictly inset 22-26 mm inside the exterior skin!
    ys = [AFT_BULKHEAD_Y + i * (FWD_FIREWALL_Y - 0.005 - AFT_BULKHEAD_Y) / 24 for i in range(25)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        _, sill_z = canopy_sill_at(y, deck_grid)
        z_hi = sill_z - 0.010
        z_levels = [
            FLOOR_Z - 0.022,
            FLOOR_Z + 0.070,
            0.640,
            0.745,
            min(0.830, z_hi - 0.045),
            z_hi,
        ]
        inset = 0.024
        pts = [(0.0, y, FLOOR_Z - 0.028)]
        for z in z_levels:
            ox = hull_outer_x(y, z, hull_bvh)
            x_lim = max(0.36, ox - inset)
            pts.append(_clamp_inside_hull(x_lim, y, z, hull_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Flight deck cockpit tub shell", rings, "paint", thickness=0.006, smooth=True)

    # 2. Forward Nose Firewall Bulkhead (Y = 5.490) cleanly sealing the nose behind the panel
    fwd_y = FWD_FIREWALL_Y - 0.015
    _, fwd_sill_z = canopy_sill_at(fwd_y, deck_grid)
    ox_f0 = hull_outer_x(fwd_y, FLOOR_Z, hull_bvh) - 0.028
    ox_f1 = hull_outer_x(fwd_y, 0.640, hull_bvh) - 0.028
    ox_f2 = hull_outer_x(fwd_y, fwd_sill_z - 0.012, hull_bvh) - 0.028
    c.plate("Forward nose firewall bulkhead", [
        (-ox_f0, FLOOR_Z - 0.012), (ox_f0, FLOOR_Z - 0.012),
        (ox_f1, 0.640), (ox_f2, fwd_sill_z - 0.012),
        (-ox_f2, fwd_sill_z - 0.012), (-ox_f1, 0.640),
    ], fwd_y, .016, "zinc_chromate", .003)

    # 3. Aft Navigator / Radio Compartment Doorway Bulkhead (Y = AFT_BULKHEAD_Y = 4.025)
    # Iconic C-47A doorway opening into the navigator/radio compartment + rolled olive-drab cargo curtain!
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.018, 0.66, 0.88, 1.08, 1.24, 1.38, 1.48, 1.545)
    aft_sb = [(max(0.18, hull_outer_x(y_aft, z, hull_bvh) - 0.030), z) for z in aft_zs]
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft navigator bulkhead", lip_aft, y_aft, .024, "paint", .004)
    # Recessed navigator/radio companionway doorway on centerline (|X| <= 0.175, Z = 0.50 .. 1.40)
    c.box("Navigator doorway frame", (0.0, y_aft + .028, 0.945), (.390, .024, .910), "zinc_chromate", .006)
    c.box("Navigator doorway recess", (0.0, y_aft + .038, 0.945), (.340, .012, .855), "doorway", .003)
    # Rolled olive-drab blackout cargo curtain stowed across the top lintel of the navigator doorway
    curt_pts = [(-0.185 + 0.370 * k / 10, y_aft + .056, 1.372 + 0.004 * math.sin(k * 1.1)) for k in range(11)]
    c.tube("Rolled cargo curtain", curt_pts, .034, "curtain", 4)
    for sx_str in (-0.115, 0.0, 0.115):
        c.disk(f"Curtain tie strap {sx_str:+.2f}", (sx_str, y_aft + .056, 1.372), .038, .014, "leather", 18, (1, 0, 0))
        c.box(f"Curtain strap buckle {sx_str:+.2f}", (sx_str, y_aft + .092, 1.372), (.016, .008, .014), "brass", .0015)
    # Side curtain drapes pinned neatly to doorway jambs
    for side in (-1, 1):
        c.tube(f"Cargo curtain drape {'R' if side > 0 else 'L'}", [
            (side * 0.172, y_aft + .048, 1.360),
            (side * 0.176, y_aft + .050, 1.140),
            (side * 0.168, y_aft + .048, 0.920),
            (side * 0.175, y_aft + .046, 0.620),
        ], .020, "curtain", 3)
        c.box(f"Doorway grab rail {'R' if side > 0 else 'L'}",
              (side * 0.198, y_aft + .028, 1.010), (.020, .028, .260), "steel", .003)
    # Vertical Zinc Chromate bulkhead stiffeners (height clamped inside curved fuselage)
    for bx in (-0.58, -0.42, -0.24, 0.24, 0.42, 0.58):
        z_max_s = min(1.34, hull_top_z(bx, y_aft + 0.03, hull_bvh) - 0.055)
        h_s = max(0.25, z_max_s - (FLOOR_Z + 0.02))
        zc_s = FLOOR_Z + 0.02 + 0.5 * h_s
        ox_top = hull_outer_x(y_aft + 0.03, z_max_s, hull_bvh) - 0.036
        if abs(bx) + 0.014 < ox_top:
            c.box("Aft bulkhead stiffener", (bx, y_aft + .028, zc_s), (.022, .018, h_s), "zinc_chromate", .002)

    # 4. Forward Anti-Glare Coaming Deck (Y = PANEL_Y .. 5.515, rising smoothly to seal right
    # against the stepped V-pane windscreen base bow `grid_ext[0]` -> zero daylight gap!)
    cowl_ys = [PANEL_Y + 0.005, 5.27, 5.36, 5.44, 5.512]
    cowl_rings = []
    n_cx = 15
    for cy in cowl_ys:
        t = (cy - (PANEL_Y + 0.005)) / (5.512 - (PANEL_Y + 0.005))
        sx_g, sz_g = canopy_sill_at(cy, deck_grid)
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            # Interpolate smoothly from glare-shield brow (t=0) up to exact windscreen foot bow grid_ext[0][j] (t=1)
            foot_p = deck_grid[0][j]
            x_brow = u * min(0.640, sx_g - 0.022)
            z_brow = 1.072 - 0.088 * (u * u)
            x_foot = foot_p[0] * 0.94
            z_foot = foot_p[2] - 0.008
            x = x_brow * (1.0 - t) + x_foot * t
            z_target = z_brow * (1.0 - t) + z_foot * t
            tz = hull_top_z(x, cy, hull_bvh)
            z_p = min(z_target, tz - 0.012)
            row.append(_clamp_inside_hull(x, cy, z_p, hull_bvh, margin=0.016))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)

    # 5. Sidewall Structural Zinc Chromate Ring Formers, ANA 611 Longerons, Rivets & Conduits
    for side in (-1, 1):
        for yf in (4.16, 4.42, 4.68, 4.94, 5.22):
            _, z_sill = canopy_sill_at(yf, deck_grid)
            z_hi = z_sill - 0.022
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.62, 0.74, z_hi):
                if z > z_hi + 0.001:
                    continue
                ox = hull_outer_x(yf, z, hull_bvh)
                rib_pts.append(_clamp_inside_hull(side * max(0.50, ox - 0.030), yf, z, hull_bvh, margin=0.028))
            c.tube("Fuselage ring former", rib_pts, .0095, "zinc_chromate", 3)
            for px, _, pz in rib_pts[1:]:
                c.rivet("Former rivet", (px - side * .008, yf, pz), (-side, 0, .12), .0024, "fastener")

        for z_str in (0.82, 0.70, 0.58):
            str_pts = []
            for yf in (4.06, 4.34, 4.62, 4.90, 5.18, 5.44):
                _, z_sill = canopy_sill_at(yf, deck_grid)
                zc = min(z_str, z_sill - 0.026)
                ox = hull_outer_x(yf, zc, hull_bvh)
                str_pts.append(_clamp_inside_hull(side * max(0.46, ox - 0.029), yf, zc, hull_bvh, margin=0.026))
            c.tube("Fuselage sidewall longeron", str_pts, .0068, "frame", 3)

        # Hydraulic & electrical conduit runs along lower sidewall + clamp brackets
        for j, mkey in enumerate(("rubber", "copper", "oxygen_blue" if side > 0 else "yellow")):
            pts = []
            zc = 0.560 + j * 0.022
            for yf in (4.08, 4.42, 4.76, 5.10, 5.42):
                ox = hull_outer_x(yf, zc, hull_bvh)
                pts.append(_clamp_inside_hull(side * (ox - 0.028), yf, zc, hull_bvh, margin=0.026))
            c.tube("Sidewall hydraulic conduit", pts, .0050, mkey, 2)
        for yf in (4.28, 4.68, 5.08):
            ox = hull_outer_x(yf, 0.582, hull_bvh)
            c.box("Conduit clamp saddle", (side * (ox - 0.028), yf, 0.582), (.018, .016, .068), "steel", .002)

        # Iconic C-47A 3D Diamond-Quilted Acoustic Sidewall Insulation Panels (IL-2 ref c47/01 & 02!)
        q_ys = [4.14 + 0.96 * i / 20 for i in range(21)]
        q_rings = []
        for qy in q_ys:
            _, z_sill_q = canopy_sill_at(qy, deck_grid)
            z_hi_q = z_sill_q - 0.024
            z_lo_q = 0.748
            row_q = []
            for j in range(11):
                zq = z_lo_q + (z_hi_q - z_lo_q) * j / 10
                ox_q = hull_outer_x(qy, zq, hull_bvh)
                xq = max(0.54, ox_q - 0.032)
                p_cl = _clamp_inside_hull(side * xq, qy, zq, hull_bvh, margin=0.030)
                row_q.append(p_cl)
            q_rings.append(row_q)
        quilted_diamond_panel(
            c, f"Quilted sidewall insulation {'R' if side > 0 else 'L'}", q_rings,
            mat_key="quilt", fastener_mat="fastener", amp=0.0044, freq_u=6.5, freq_v=2.5,
            inward_sign=-side,
        )

    # 6. Stiffened Zinc Chromate & Ribbed Vulcanized Rubber Flight-Deck Floorboards (FLOOR_Z = 0.480)
    floor_rings = []
    n_fy, n_fx = 16, 15
    for iy in range(n_fy):
        yf = AFT_BULKHEAD_Y + 0.01 + (FWD_FIREWALL_Y - 0.02 - AFT_BULKHEAD_Y) * iy / (n_fy - 1)
        ox = hull_outer_x(yf, FLOOR_Z, hull_bvh)
        w = max(0.60, ox - 0.028)
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.004 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("Zinc chromate floor pan", floor_rings, "zinc_chromate", thickness=0.014, smooth=False)
    for x_rib in (-0.60, -0.38, -0.17, 0.17, 0.38, 0.60):
        c.box("Floor stiffener channel", (x_rib, 4.76, FLOOR_Z + .006), (.022, 1.42, .016), "frame", 0.0)

    # Ribbed Vulcanized Rubber Floorboards & Heel Mats under BOTH Pilot & Co-Pilot Rudder Pedals
    c.box("Center aisle rubber mat", (0.0, 4.34, FLOOR_Z + .011), (.310, .600, .008), "rubber", .002)
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.box(f"{sfx} rubber heel mat", (sx_seat, 5.10, FLOOR_Z + .012), (.340, .460, .008), "rubber", .002)
        for j in range(13):
            c.box(f"{sfx} heel mat rib", (sx_seat, 4.89 + j * .034, FLOOR_Z + .018),
                  (.316, .010, .006), "rubber", .0015)

    # 7. Side-by-Side USAAF Douglas Troop-Carrier Pilot & Co-Pilot Seats (with Armrests & Harnesses)
    _build_skytrain_seat(c, PILOT_X, 4.410, FLOOR_Z, 0.400, 0.540, "Pilot")
    _build_skytrain_seat(c, COPILOT_X, 4.410, FLOOR_Z, 0.400, 0.540, "Copilot")

    # 8. Dual Cast-Aluminum Douglas Rudder Pedals & Hydraulic Toe-Brake Linkages (Pilot & Co-Pilot)
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        # Horizontal rudder torque tube seated on pillow blocks bolted to the floorboard
        c.rod(f"{sfx} rudder torque tube", (sx_seat - 0.165, 5.37, FLOOR_Z + 0.015),
              (sx_seat + 0.165, 5.37, FLOOR_Z + 0.015), .012, "steel", 12)
        for s in (-1, 1):
            px = sx_seat + s * 0.120
            c.box(f"{sfx} torque pillow block {'R' if s > 0 else 'L'}",
                  (sx_seat + s * 0.155, 5.37, FLOOR_Z + 0.014), (.024, .036, .030), "frame", .003)
            c.rod(f"{sfx} rudder pedal tube", (px, 5.37, FLOOR_Z + 0.015),
                  (px, 5.275, FLOOR_Z + 0.145), .011, "steel", 14)
            c.rod(f"{sfx} toe brake cylinder", (px + s * 0.024, 5.37, FLOOR_Z + 0.016),
                  (px + s * 0.024, 5.268, FLOOR_Z + 0.158), .012, "brass", 14)
            c.rod(f"{sfx} toe brake pushrod", (px + s * 0.024, 5.268, FLOOR_Z + 0.158),
                  (px + s * 0.012, 5.262, FLOOR_Z + 0.210), .0055, "alloy", 10)
            c.plate(f"{sfx} cast rudder pedal", [
                (px - 0.046, FLOOR_Z + 0.100), (px + 0.046, FLOOR_Z + 0.100),
                (px + 0.050, FLOOR_Z + 0.142), (px + 0.040, FLOOR_Z + 0.232),
                (px - 0.040, FLOOR_Z + 0.232), (px - 0.050, FLOOR_Z + 0.142),
            ], 5.262, .016, "alloy", .004)
            for i in range(5):
                c.box(f"{sfx} pedal tread rib", (px, 5.259, FLOOR_Z + 0.118 + i * .022),
                      (.072, .012, .005), "frame", .0015)

    # 9. Dual Iconic Douglas Curved Ram's-Horn Control Yokes + Pleated Rubber Bellows Boots
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        _build_douglas_yoke(c, sx_seat, 4.940, FLOOR_Z, sfx)


def _build_skytrain_seat(
    c: SkytrainShowcaseCockpit,
    x: float,
    y: float,
    floor: float,
    width: float,
    back_height: float,
    sfx: str,
) -> None:
    for s in (-1, 1):
        xx = x + s * width * 0.31
        c.box(f"{sfx} seat rail", (xx, y, floor + 0.018), (.036, .44, .034), "steel", .004)
        c.box(f"{sfx} seat pedestal", (xx, y - 0.026, floor + 0.072), (.044, .25, .104), "frame", .007)
    c.box(f"{sfx} seat pan", (x, y, floor + 0.136), (width, .340, .052), "paint", .016)
    c.box(f"{sfx} seat cushion", (x, y + 0.010, floor + 0.172), (width * 0.88, .295, .042),
          "leather", .016, smooth=True)
    for s in (-1, 1):
        c.box(f"{sfx} seat bolster", (x + s * width * 0.44, y - 0.005, floor + 0.188),
              (.036, .300, .088), "frame", .012)
        c.box(f"{sfx} seat armrest", (x + s * width * 0.45, y - 0.005, floor + 0.310),
              (.048, .250, .038), "leather", .012, smooth=True)
        c.box(f"{sfx} armrest bracket", (x + s * width * 0.445, y - 0.005, floor + 0.252),
              (.028, .210, .088), "frame", .004)
    c.box(f"{sfx} seat backrest", (x, y - 0.154, floor + 0.152 + back_height * 0.5),
          (width, .042, back_height), "paint", .014, (0.12, 0, 0))
    c.box(f"{sfx} seat back pad", (x, y - 0.122, floor + 0.162 + back_height * 0.5),
          (width * 0.86, .044, back_height * 0.88), "leather", .018, (0.12, 0, 0), smooth=True)
    # Sculpted stitched dark leather headrest on upper tubular frame
    sculpted_headrest(c, f"{sfx} seat headrest", x, y - 0.152, floor + 0.180 + back_height,
                      .182, .056, .106, "leather", "fastener")
    for s in (-1, 1):
        c.rod(f"{sfx} headrest post", (x + s * 0.055, y - 0.164, floor + 0.130 + back_height),
              (x + s * 0.055, y - 0.156, floor + 0.185 + back_height), .008, "steel", 10)
    # 4-point olive USAAF webbing harness + quick-release steel buckle
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin(f"{sfx} shoulder harness", [[(u - .021, yy, zz), (u + .021, yy, zz)] for yy, zz in (
            (y - 0.160, floor + 0.150 + back_height),
            (y - 0.114, floor + 0.146 + back_height),
            (y - 0.102, floor + 0.144 + back_height * 0.68),
            (y - 0.092, floor + 0.142 + back_height * 0.36),
            (y + 0.036, floor + 0.196),
            (y + 0.104, floor + 0.196),
        )], "webbing", .003)
        c.box(f"{sfx} harness adjuster", (u, y - 0.094, floor + 0.142 + back_height * 0.36),
              (.046, .034, .026), "steel", 0.0)
    c.skin(f"{sfx} lap harness", [[(xx, y - 0.014, zz), (xx, y + 0.028, zz)] for xx, zz in (
        (x - width * 0.46, floor + 0.144),
        (x - width * 0.38, floor + 0.194),
        (x + width * 0.38, floor + 0.194),
        (x + width * 0.46, floor + 0.144),
    )], "webbing", .003)
    c.disk(f"{sfx} harness buckle", (x, y + 0.010, floor + 0.196), .026, .016, "steel", 20, (0, 0, 1))


def _build_douglas_yoke(
    c: SkytrainShowcaseCockpit,
    yx: float,
    yy: float,
    floor: float,
    sfx: str,
) -> None:
    """Iconic Douglas C-47A / DC-3 curved ram's-horn control yoke, cranked column & rubber boot."""
    c.box(f"{sfx} yoke gimbal", (yx, yy, floor + 0.052), (.132, .132, .080), "frame", .010)
    c.disk(f"{sfx} yoke boot collar", (yx, yy, floor + 0.094), .052, .014, "steel", 22, (0, 0, 1))
    n_rad, n_rings = 22, 13
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = floor + 0.096 + 0.092 * t
        cy_r = yy - 0.010 * t
        base_r = 0.050 * (1.0 - t) ** 0.72 + 0.021 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0060 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.018, base_r + pleat)
        boot_rings.append([(yx + rr * math.cos(math.tau * j / n_rad),
                            cy_r + rr * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.skin(f"{sfx} yoke bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    hub_y = yy - 0.045
    hub_z = 0.875
    # Swept Douglas control column angling slightly aft toward pilot
    c.tube(f"{sfx} control column", [
        (yx, yy, floor + 0.155),
        (yx, yy - 0.012, 0.695),
        (yx, yy - 0.030, 0.790),
        (yx, hub_y, hub_z),
    ], .021, "alloy", 3)
    # Sculpted cast Douglas central hub housing (lathe) + black Bakelite center cap + brass Douglas emblem bezel
    lathe(c, f"{sfx} yoke hub", (yx, hub_y, hub_z), (0, 1, 0), [
        (.022, -.030), (.038, -.026), (.042, -.010), (.040, .018), (.032, .028), (.022, .028),
    ], "frame", 28, smooth=True)
    c.disk(f"{sfx} yoke center cap", (yx, hub_y - 0.030, hub_z), .026, .008, "black", 24, (0, 1, 0))
    c.disk(f"{sfx} yoke brass ring", (yx, hub_y - 0.035, hub_z), .017, .004, "brass", 20, (0, 1, 0))
    for ang_b in (0, 120, 240):
        ra = math.radians(ang_b)
        c.rivet(f"{sfx} hub bolt", (yx + .031 * math.cos(ra), hub_y - .029, hub_z + .031 * math.sin(ra)),
                (0, -1, 0), .0022, "fastener")

    # Signature Douglas C-47A / DC-3 curved ram's-horn control wheel (M-shaped lower arch + molded finger-ribbed grips)
    horn_pts = [
        (yx - 0.146, hub_y - 0.010, hub_z + 0.098),
        (yx - 0.156, hub_y - 0.010, hub_z + 0.050),
        (yx - 0.148, hub_y - 0.010, hub_z - 0.010),
        (yx - 0.118, hub_y - 0.009, hub_z - 0.062),
        (yx - 0.064, hub_y - 0.008, hub_z - 0.076),
        (yx,         hub_y - 0.008, hub_z - 0.064),
        (yx + 0.064, hub_y - 0.008, hub_z - 0.076),
        (yx + 0.118, hub_y - 0.009, hub_z - 0.062),
        (yx + 0.148, hub_y - 0.010, hub_z - 0.010),
        (yx + 0.156, hub_y - 0.010, hub_z + 0.050),
        (yx + 0.146, hub_y - 0.010, hub_z + 0.098),
    ]
    c.tube(f"{sfx} rams-horn yoke rim", horn_pts, .0135, "frame", 4)
    # Central drop spoke + twin curved side spokes anchoring hub to ram's-horn arch
    c.rod(f"{sfx} yoke lower spoke", (yx, hub_y - 0.004, hub_z - 0.016),
          (yx, hub_y - 0.008, hub_z - 0.064), .012, "frame", 14)
    for side in (-1, 1):
        c.rod(f"{sfx} yoke side spoke", (yx + side * 0.024, hub_y - 0.005, hub_z - 0.002),
              (yx + side * 0.136, hub_y - 0.009, hub_z - 0.018), .0105, "frame", 12)
        grip_pts = horn_pts[:3] if side < 0 else horn_pts[-3:]
        c.tube(f"{sfx} yoke rubber grip", grip_pts, .0170, "rubber", 4)
        for gz_off in (0.008, 0.026, 0.044, 0.062, 0.080):
            gx_r = yx + side * (0.154 - 0.006 * abs(gz_off - 0.044) / 0.044)
            c.disk(f"{sfx} yoke grip rib", (gx_r, hub_y - 0.010, hub_z + gz_off), .0185, .0045, "black", 16, (0, 0, 1))
        # Flared top grip cap + brass collar
        tip = horn_pts[0] if side < 0 else horn_pts[-1]
        c.disk(f"{sfx} yoke horn collar", (tip[0], tip[1], tip[2] - 0.004), .0165, .006, "alloy", 16, (0, 0, 1))
        c.disk(f"{sfx} yoke horn cap", (tip[0], tip[1], tip[2] + 0.006), .0145, .010, "black", 16, (0, 0, 1))
    # Yellow intercom/radio PTT thumb button on outboard horn (unarmed transport: no gun trigger!)
    ptt_tip = horn_pts[0] if yx < 0 else horn_pts[-1]
    c.disk(f"{sfx} intercom PTT button", (ptt_tip[0], ptt_tip[1] - 0.003, ptt_tip[2] + 0.012),
           .0075, .010, "yellow", 16, (0, 0, 1))
    # Intercom cord spiralling down column
    c.tube(f"{sfx} yoke intercom cord", [
        (yx + 0.018, hub_y + 0.012, hub_z - 0.018),
        (yx + 0.022, yy - 0.018, 0.745),
        (yx + 0.020, yy - 0.006, 0.645),
        (yx + 0.015, yy + 0.008, floor + 0.145),
    ], .0038, "rubber", 3)


# ---------------------------------------------------------------------------
# Stepped Douglas V-Pane Laminated Windscreens (`ArmourPane`, `ArmourEdge`),
# Sliding Side Windows (`HoodPane`), Interior Roof Headliner, Tubular Framing
# (`Inner *`), & Flush Watertight Sill Fairing Skirts
# ---------------------------------------------------------------------------


def build_canopy(c: SkytrainShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    glass_bvh = ext["glass_bvh"]
    grid_ext = ext["deck_grid"]
    # grid_ext: 7 rows (s=1.48..2.98 -> Y_sill=5.52..4.02) x 15 cols (j=0 port sill .. j=7 crown .. j=14 stbd sill)
    # Inset every point 4.5 mm radially toward (0, y, 0.78) so glazing & frames hug
    # ExteriorGlass within ~4.5 mm (<< 10 mm glazing_fit gate) with zero penetration!
    grid: list[list[tuple[float, float, float]]] = []
    for row in grid_ext:
        in_row = []
        for p in row:
            v = Vector(p)
            ctr = Vector((0.0, v.y, 0.78))
            rad = v - ctr
            if rad.length > 0.02:
                v = ctr + rad * ((rad.length - 0.0045) / rad.length)
            in_row.append(tuple(v))
        grid.append(in_row)

    ws_top_idx = 3  # Row 3: s = 2.22, Y = 4.78 (stepped V-pane windscreen header bow)
    n_cols = 15

    # 1. Stepped Douglas V-Pane Laminated Front Windscreens (`ArmourPane`)
    # Covers rows 0..3 (s=1.48..2.22), cols j=2..12. Shares exact vertices with HoodPane -> 0.00 mm mount gap!
    j_lo, j_hi = 2, 12
    w_cols = j_hi - j_lo + 1
    armour_verts = [grid[r][j] for r in range(ws_top_idx + 1) for j in range(j_lo, j_hi + 1)]
    armour_faces = []
    for r in range(ws_top_idx):
        for k in range(w_cols - 1):
            a = r * w_cols + k
            b = a + 1
            d = (r + 1) * w_cols + k
            e = d + 1
            armour_faces.append((a, b, e, d))
    c.live.append(c.mesh("ArmourPane", armour_verts, armour_faces, "glass", smooth=False))

    # Laminated green windshield glass edge (`ArmourEdge`) along windscreen perimeter
    edge_loop = (
        [Vector(grid[0][j]) for j in range(j_lo, j_hi + 1)]
        + [Vector(grid[r][j_hi]) for r in range(1, ws_top_idx + 1)]
        + [Vector(grid[ws_top_idx][j]) for j in range(j_hi - 1, j_lo - 1, -1)]
        + [Vector(grid[r][j_lo]) for r in range(ws_top_idx - 1, 0, -1)]
    )
    e_ctr = Vector((0.0, 4.95, 0.92))
    edge_inner = [p + (e_ctr - p).normalized() * 0.015 for p in edge_loop]
    ne = len(edge_loop)
    c.live.append(c.mesh(
        "ArmourEdge",
        [tuple(p) for p in edge_loop] + [tuple(p) for p in edge_inner],
        [(i, (i + 1) % ne, (i + 1) % ne + ne, i + ne) for i in range(ne)],
        "armour_edge",
        smooth=False,
    ))

    # 2. Outboard Windscreen Quarter Panes & Port/Starboard Sliding Side Windows (`HoodPane`)
    # Covers ALL remaining ExteriorGlass quads (rows 0..3 outboard j=0..1, 12..13; rows 3..6 side windows j=0..3, 10..13)
    hood_verts = [v for row in grid for v in row]
    hood_faces = []
    for r in range(len(grid) - 1):
        for j in range(n_cols - 1):
            if r < ws_top_idx and j_lo <= j < j_hi:
                continue  # Handled by ArmourPane
            if r >= ws_top_idx and 4 <= j < 10:
                continue  # Opaque painted CockpitRoofCap (handled by interior roof headliner below)
            a = r * n_cols + j
            b = a + 1
            d = (r + 1) * n_cols + j
            e = d + 1
            hood_faces.append((a, b, e, d))
    c.live.append(c.mesh("HoodPane", hood_verts, hood_faces, "glass", smooth=True))

    # 3. Opaque ANA 611 Interior Green Cockpit Roof Headliner under CockpitRoofCap (rows 3..6, cols 4..10)
    # Hugs CockpitRoofCap cleanly at 3.8 mm inward (aft edge tucked cleanly at Y=4.038 onto aft bulkhead)
    # -> zero penetration & <= 5.0 mm exterior skin clearance!
    roof_rings = []
    for r in range(ws_top_idx, len(grid)):
        r_row = []
        for j in range(4, 11):
            v = Vector(grid_ext[r][j])
            y_use = max(AFT_BULKHEAD_Y + 0.013, v.y)
            ctr = Vector((0.0, y_use, 0.78))
            rad = Vector((v.x, y_use, v.z)) - ctr
            v_in = ctr + rad * ((rad.length - 0.0038) / rad.length)
            tz_r = hull_top_z(v_in.x, y_use, hull_bvh) - 0.0030
            r_row.append((v_in.x, y_use, min(v_in.z, tz_r)))
        roof_rings.append(r_row)
    c.skin("Flight deck roof headliner", roof_rings, "paint", thickness=0.0014, smooth=True)
    # Flush Zinc Chromate transverse ceiling ribs & center stringer hugging the roof headliner
    for r_idx, r_name in ((1, "Fwd"), (2, "Aft")):
        rib_pts = [tuple(Vector(p) + Vector((0.0, 0.0, -0.0018))) for p in roof_rings[r_idx]]
        c.tube(f"Ceiling roof rib {r_name}", rib_pts, .0030, "zinc_chromate", 3)
    c.tube("Ceiling center stringer",
           [tuple(Vector(r[3]) + Vector((0.0, 0.0, -0.0018))) for r in roof_rings],
           .0030, "zinc_chromate", 3)

    # 4. Authentic Douglas V-Pane & Sliding-Window Interior Framing (`Inner *`)
    # Slim structural U-channel: width 21 mm <= 45 mm, depth 18 mm <= 35 mm, hugs ExteriorGlass ~4.5 mm
    bow_prof = [
        (-0.0102, 0.0000), (0.0102, 0.0000),
        (0.0112, 0.0036), (0.0102, 0.0116),
        (0.0070, 0.0145), (0.0054, 0.0180),
        (-0.0054, 0.0180), (-0.0070, 0.0145),
        (-0.0102, 0.0116), (-0.0112, 0.0036),
    ]
    light_prof = [(u * 0.82, v * 0.82) for u, v in bow_prof]
    rail_prof = [
        (-0.0092, 0.000), (0.0092, 0.000),
        (0.0102, 0.0038), (0.0092, 0.0124),
        (0.0060, 0.0155), (-0.0060, 0.0155),
        (-0.0092, 0.0124), (-0.0102, 0.0038),
    ]
    seal_prof = [(-0.0022, 0.000), (0.0022, 0.000), (0.0022, 0.0036), (-0.0022, 0.0036)]

    def _subdivide_poly(pts, step=0.065):
        out = []
        vecs = [Vector(p) for p in pts]
        for a, b in zip(vecs, vecs[1:]):
            n = max(2, math.ceil((b - a).length / step))
            out.extend(a.lerp(b, k / n) for k in range(n))
        out.append(vecs[-1])
        return [tuple(v) for v in out]

    shadows = []

    # 4a. Full-width windscreen transverse bows (row 0 = base s=1.48, row 3 = header arch s=2.22)
    # Split into 6 compact segments so PCA width <= 24 mm and depth <= 22 mm!
    for r_idx, b_name, prof in (
        (0, "Inner WindscreenFoot", light_prof),
        (ws_top_idx, "Inner WindscreenArch", bow_prof),
    ):
        cy = grid[r_idx][0][1]
        ctr = Vector((0.0, cy, 0.78))
        for seg_sfx, j0, j1 in (
            ("SideL", 0, 2), ("CornerL", 2, 4), ("TopL", 4, 7),
            ("TopR", 7, 10), ("CornerR", 10, 12), ("SideR", 12, 14),
        ):
            seg_pts = _subdivide_poly(grid[r_idx][j0:j1 + 1], step=0.06)
            c.swept_section(f"{b_name}{seg_sfx}", seg_pts, prof, lambda p, cc=ctr: (cc - p).normalized(),
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
        bow_pts = _subdivide_poly(grid[r_idx], step=0.065)
        shadows.append(c.tube(f"Canopy shadow {r_idx}", bow_pts, .0065, "frame", 2))
        if r_idx == ws_top_idx:
            seal_pts = [tuple(Vector(p) + (ctr - Vector(p)).normalized() * 0.005) for p in bow_pts]
            c.swept_section("Bow rubber seal header", seal_pts, seal_prof,
                            lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
            for k in range(2, len(bow_pts) - 2, max(2, len(bow_pts) // 10)):
                p = Vector(bow_pts[k])
                in_n = (ctr - p).normalized()
                c.screw(tuple(p + in_n * 0.018), .0024, tuple(in_n))
            rivet_frame_strip(c, "Windscreen header rivet", bow_pts,
                              lambda p, cc=ctr: (cc - p).normalized(), step=0.072, offset=0.0165, mat_key="fastener")

    # 4b. Side-window vertical mullions (rows 4, 5, 6 — ONLY along glass cols 0..4 port & 10..14 stbd!)
    for r_idx, b_name, prof in (
        (4, "Inner SideWindowSashFwd", light_prof),
        (5, "Inner SideWindowSashAft", light_prof),
        (6, "Inner AftSideBow", bow_prof),
    ):
        cy = grid[r_idx][0][1]
        ctr = Vector((0.0, cy, 0.78))
        for seg_sfx, j0, j1 in (("L0", 0, 2), ("L1", 2, 4), ("R0", 10, 12), ("R1", 12, 14)):
            seg_pts = _subdivide_poly(grid[r_idx][j0:j1 + 1], step=0.06)
            c.swept_section(f"{b_name}{seg_sfx}", seg_pts, prof, lambda p, cc=ctr: (cc - p).normalized(),
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
            shadows.append(c.tube(f"Canopy shadow side {r_idx}_{seg_sfx}", seg_pts, .0060, "frame", 2))

    # 4c. Longitudinal Windscreen V-Pane Center Post, Corner Posts, Roof-Edge Rails & Lower Sills
    # Matches build_c47.py posts: j=0 (SillL), j=2 (WindscreenCornerL), j=4 (RoofEdgeL),
    # j=7 (CenterVPillar, rows 0..3 only), j=10 (RoofEdgeR), j=12 (WindscreenCornerR), j=14 (SillR)
    rail_specs = (
        (0, "SillL", Vector((0.88, 0.0, -0.34)).normalized(), True),
        (2, "CornerL", Vector((0.80, 0.0, -0.58)).normalized(), True),
        (4, "RoofEdgeL", Vector((0.62, 0.0, -0.78)).normalized(), True),
        (7, "CenterVPillar", Vector((0.0, -0.35, -0.94)).normalized(), False),
        (10, "RoofEdgeR", Vector((-0.62, 0.0, -0.78)).normalized(), True),
        (12, "CornerR", Vector((-0.80, 0.0, -0.58)).normalized(), True),
        (14, "SillR", Vector((-0.88, 0.0, -0.34)).normalized(), True),
    )
    for j_idx, base_name, in_dir, has_aft in rail_specs:
        prof_use = bow_prof if j_idx in (2, 7, 12) else rail_prof
        ws_path = _subdivide_poly([grid[r][j_idx] for r in range(ws_top_idx + 1)], step=0.06)
        c.swept_section(f"Inner Windscreen{base_name}", ws_path, prof_use, lambda _p, d=in_dir: d,
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
        shadows.append(c.tube(f"Canopy shadow ws_{base_name}", ws_path, .0065, "frame", 2))
        if j_idx in (2, 7, 12):
            rivet_frame_strip(c, f"Windscreen post rivet {base_name}", ws_path[2:],
                              lambda _p, d=in_dir: d, step=0.075, offset=0.0175, mat_key="fastener")
        if has_aft:
            aft_path = _subdivide_poly([grid[r][j_idx] for r in range(ws_top_idx, len(grid))], step=0.065)
            c.swept_section(f"Inner Side{base_name}", aft_path, rail_prof, lambda _p, d=in_dir: d,
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
            shadows.append(c.tube(f"Canopy shadow side_{base_name}", aft_path, .0060, "frame", 2))

    # Riveted triangular sheet-metal windscreen corner gussets with flanged lightening holes (IL-2 ref c47/01)
    hdr_ctr = Vector((0.0, grid[ws_top_idx][0][1], 0.78))
    for g_name, j_c, j_nb in (
        ("Windscreen gusset V-post L", 7, 6),
        ("Windscreen gusset V-post R", 7, 8),
        ("Windscreen gusset corner L", 2, 3),
        ("Windscreen gusset corner R", 12, 11),
        ("Windscreen gusset roof L", 4, 3),
        ("Windscreen gusset roof R", 10, 11),
    ):
        pc = Vector(grid[ws_top_idx][j_c])
        da = Vector(grid[ws_top_idx][j_nb]) - pc
        db = Vector(grid[ws_top_idx - 1][j_c]) - pc
        in_n = (hdr_ctr - pc).normalized()
        corner_gusset(c, g_name, pc, da, db, 0.076, 0.076, in_n,
                      mat_key="frame", flange_mat="flange", fastener_mat="fastener", inward_shift=0.011)

    # ICONIC C-47A CORRUGATED CANVAS OVERHEAD DEFROSTER & CABIN AIR DUCTS (IL-2 ref c47/01 & 02!)
    # Runs cleanly along upper port side-window header rail (rows 3..5, j=4), strictly inset & clear of windscreen!
    duct_pts = []
    for r_d in (3, 4, 5):
        pd = Vector(grid[r_d][4])
        ctr_d = Vector((0.0, pd.y, 0.78))
        in_d = (ctr_d - pd).normalized()
        p_in = pd + in_d * 0.058
        # Keep centerline <= 1.280 (strictly inside intrusion_box z<=1.32 with clamp rings!)
        z_cap = min(1.280, hull_top_z(p_in.x, p_in.y, hull_bvh) - 0.074)
        duct_pts.append(_clamp_inside_hull(p_in.x, p_in.y, min(p_in.z, z_cap),
                                           hull_bvh, margin=0.068))
    corrugated_hose(c, "Overhead canvas defroster duct", duct_pts, r=.022, mat_key="duct_canvas",
                    pitch=.015, depth=.16, per_seg=8)
    # Painted sheet-metal forward header nozzle boot capping the duct cleanly into the A-pillar roof header
    p_fwd_noz = Vector(duct_pts[0])
    p_fwd_hdr = Vector(grid[3][4])
    c.rod("Defroster forward header boot", tuple(p_fwd_noz), tuple(p_fwd_hdr + Vector((0.025, 0.0, -0.025))),
          .022, "frame", 16)
    # Steel mounting strap bands clamping the overhead canvas duct to the roof-edge rail
    for p_st, p_rail in ((duct_pts[0], grid[3][4]), (duct_pts[1], grid[4][4])):
        c.rod("Overhead duct strap", p_st, p_rail, .0055, "steel", 10)
    # Green painted vertical air-supply tee manifold & corrugated drop duct at aft port side window (IL-2 c47/02!)
    p_tee = Vector(duct_pts[-1])
    p_tee_bot = Vector(_clamp_inside_hull(p_tee.x - 0.030, p_tee.y, 0.755, hull_bvh, margin=0.048))
    c.rod("Defroster tee manifold", tuple(p_tee + Vector((0, 0, .022))), tuple(p_tee - Vector((0, 0, .095))),
          .025, "frame", 18)
    corrugated_hose(c, "Port vertical air supply duct", [
        tuple(p_tee - Vector((0, 0, .085))),
        tuple(p_tee.lerp(p_tee_bot, 0.52)),
        tuple(p_tee_bot),
    ], r=.023, mat_key="duct_canvas", pitch=.014, depth=.16, per_seg=8)

    # Sliding side-window machined latch assemblies & bracketed emergency escape pull tabs (port & starboard)
    for side, j_sill, j_mid in ((-1, 0, 2), (1, 14, 12)):
        p_lat = Vector(grid[4][j_sill]) + Vector((-side * 0.030, 0.0, 0.010))
        overhead_latch_assembly(c, f"Sliding window latch {'R' if side > 0 else 'L'}",
                                p_lat, (-side, 0.0, 0.25), (0.0, -1.0, 0.0),
                                mat_base="steel", mat_handle="alloy", mat_knob="black")
        p_esc = Vector(grid[4][j_mid])
        c.box(f"Side window release bracket {'R' if side > 0 else 'L'}",
              (p_esc.x - side * 0.010, p_esc.y - 0.046, p_esc.z - 0.008), (.014, .096, .016), "steel", .002)
        c.tube(f"Side window release pull {'R' if side > 0 else 'L'}", [
            (p_esc.x - side * 0.008, p_esc.y - 0.004, p_esc.z - 0.006),
            (p_esc.x - side * 0.024, p_esc.y - 0.028, p_esc.z - 0.014),
            (p_esc.x - side * 0.024, p_esc.y - 0.078, p_esc.z - 0.014),
            (p_esc.x - side * 0.008, p_esc.y - 0.088, p_esc.z - 0.006),
        ], .0046, "red", 3)

    # 5. Flush Watertight Canopy Sill Fairing Skirts & Rubber Weather Seals (Y = 5.515 back to 4.025)
    sill_ys = [r[14][1] for r in grid_ext]
    for side in (-1, 1):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            cx, cz = canopy_sill_at(sy, grid_ext)
            z_ledge = cz - 0.006
            ox_l = hull_outer_x(sy, z_ledge, hull_bvh)
            x_out = min(cx - 0.014, ox_l - 0.018)
            x_mid = min(cx - 0.058, x_out - 0.036)
            z_sh = cz - 0.020
            ox_sh = hull_outer_x(sy, z_sh, hull_bvh)
            x_in = min(x_mid, max(0.46, ox_sh - 0.028))
            z_bot = cz - 0.135
            ox_b = hull_outer_x(sy, z_bot, hull_bvh)
            x_drop = max(0.48, ox_b - 0.028)
            s_out.append((side * x_out, sy, z_ledge))
            s_mid.append((side * x_mid, sy, z_ledge))
            s_in.append((side * x_in, sy, z_sh))
            s_drop.append((side * x_drop, sy, z_bot))
        rows_s = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {'R' if side > 0 else 'L'}", rows_s, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys:
            cx, cz = canopy_sill_at(sy, grid_ext)
            zp = cz + 0.001
            ox_p = hull_outer_x(sy, zp, hull_bvh)
            xp = min(cx - 0.022, ox_p - 0.020)
            pad_pts.append((side * xp, sy, zp))
        c.tube(f"Canopy sill seal rail {'R' if side > 0 else 'L'}", pad_pts, .0055, "rubber", 3)

    # 6. Unarmed Transport: NO Reflector Gunsight!
    # Create only a tiny 12x12 mm hidden eye-line reference quad flush on the inner port windscreen
    # along PILOT_EYE (+Y), hidden at runtime (`reflector.Visible = false`) in FighterCockpit.cs!
    hit_g, _, _, _ = glass_bvh.ray_cast(Vector(PILOT_EYE), Vector((0.0, 1.0, 0.0)), 2.0)
    y_ref = (float(hit_g.y) - 0.006) if hit_g is not None else 5.350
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
# Full-Width Recessed Matte-Black Main Instrument Panel, Pilot 6-Pack,
# Central Paired Twin Pratt & Whitney R-1830-92 Engine Bank, Co-Pilot Duplicate
# Flight & Systems Bank, Center-Mullion Magnetic Whiskey Compass, and Iconic
# Overhead C-47 Eyebrow Switch/Radio Panel + Paratroop Jump-Signal Lamp Box
# ---------------------------------------------------------------------------


def build_panel(c: SkytrainShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    grid_ext = ext["deck_grid"]

    # 1. Port Pilot Main Instrument Board (X in [-0.67, -0.02], uses C47PanelCrackle so
    # *Crackle*/*Blind* centroid sits squarely ahead of PILOT_X = -0.340 -> angle ~ 21 deg << 25 deg!)
    ox_p0 = hull_outer_x(PANEL_Y, 0.770, hull_bvh) - 0.028
    ox_p1 = hull_outer_x(PANEL_Y, 0.890, hull_bvh) - 0.028
    ox_p2 = hull_outer_x(PANEL_Y, 1.010, hull_bvh) - 0.028
    pilot_outline = [
        (-ox_p0, 0.770), (-0.015, 0.770), (-0.015, 1.072),
        (-0.180, 1.072), (-0.480, 1.058), (-ox_p2, 1.002), (-ox_p1, 0.890),
    ]
    c.plate("Pilot instrument board backing", pilot_outline, PANEL_Y, .022, "paint", .004)
    p_face = c.mesh("Pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in pilot_outline],
                    [tuple(range(len(pilot_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    # Central Engine & Starboard Co-Pilot Main Instrument Board (X in [-0.017, +0.67], identical
    # matte black crinkle PBR texture via `subpanel` material)
    stbd_outline = [
        (-0.017, 0.770), (ox_p0, 0.770), (ox_p1, 0.890),
        (ox_p2, 1.002), (0.480, 1.058), (0.180, 1.072), (-0.017, 1.072),
    ]
    c.plate("Co-pilot instrument board backing", stbd_outline, PANEL_Y, .022, "paint", .004)
    s_face = c.mesh("Co-pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in stbd_outline],
                    [tuple(range(len(stbd_outline)))], "subpanel")
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    # Overhanging matte-black anti-glare visor lip + plump stitched leather crash brow
    brow_pts = [
        (-ox_p2, 1.004), (-0.480, 1.062), (-0.340, 1.074), (0.0, 1.078),
        (0.340, 1.074), (0.480, 1.062), (ox_p2, 1.004),
    ]
    padded_roll(c, "Glare shield leather brow",
                [(x, PANEL_Y - .025, z + .005) for x, z in brow_pts],
                w=0.0150, h=0.0125, up_fn=lambda _p: (0.0, -0.35, 0.94),
                mat_key="leather", seam_mat="black", stitch_pitch=0.016, per_seg=5)
    visor_front = [(x, PANEL_Y - .024, z + .002) for x, z in brow_pts]
    visor_back = [(x, PANEL_Y + .018, z + .002) for x, z in brow_pts]
    c.skin("Glare shield visor hood", [visor_front, visor_back], "black", thickness=0.005, smooth=True)

    # Lower coaming windshield wiper drive housings & linkage rods across V-coaming (strictly y <= 5.25 inside intrusion_box!)
    c.box("Coaming wiper gearbox center", (0.0, PANEL_Y + .050, 1.094), (.084, .042, .036), "alloy", .005)
    for side_w in (-1, 1):
        c.box(f"Coaming wiper block {'R' if side_w > 0 else 'L'}",
              (side_w * 0.280, PANEL_Y + .046, 1.076), (.072, .036, .038), "alloy", .005)
        c.rod(f"Coaming wiper linkage {'R' if side_w > 0 else 'L'}",
              (side_w * 0.038, PANEL_Y + .050, 1.094), (side_w * 0.278, PANEL_Y + .046, 1.080), .0055, "steel", 10)

    # Tapered sheet-metal panel stanchion fairings with flanged lightening holes anchoring board to floor
    for sx_s, stag in ((-0.540, "PortOut"), (-0.175, "PortIn"), (0.175, "StbdIn"), (0.540, "StbdOut")):
        fairing_gusset_web(
            c, f"Panel stanchion web {stag}",
            (sx_s - 0.024, PANEL_Y + .018, 0.775), (sx_s + 0.024, PANEL_Y + .018, 0.775),
            (sx_s + 0.020, PANEL_Y + .018, FLOOR_Z + 0.015), (sx_s - 0.020, PANEL_Y + .018, FLOOR_Z + 0.015),
            thickness=0.009, mat_key="paint", flange_mat="frame", fastener_mat="fastener",
            holes=2, rivets=3, face_hint=(0, -1, 0),
        )
    # Lower angled switch skirts outboard of center pedestal (port & starboard)
    c.box("Port lower switch apron", (-0.380, PANEL_Y + .016, 0.728), (.370, .020, .092),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))
    c.box("Starboard lower switch apron", (0.380, PANEL_Y + .016, 0.728), (.370, .020, .092),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))

    # 2. Shock-Mounted Pilot Blind-Flying 6-Pack Sub-Panel (centered dead-on PILOT_X = -0.340!)
    blind_outline = [
        (-0.542, 0.858), (-0.138, 0.858), (-0.132, 0.885), (-0.132, 1.048),
        (-0.158, 1.064), (-0.522, 1.064), (-0.542, 1.036),
    ]
    c.plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .010, .010, "rubber", .002)
    c.plate("Blind-flying sub-panel backing", blind_outline, BLIND_Y, .016, "subpanel", .0025)
    b_face = c.mesh("Blind-flying sub-panel face", [(x, BLIND_Y - .0015, z) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    for sx, sz in ((-0.530, 0.872), (-0.522, 1.044), (-0.146, 1.046), (-0.146, 0.872)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - .005, sz), .0076, .010, "rubber", 14)
        c.screw((sx, BLIND_Y - .011, sz), .0028)

    # USAAF Flight 6-Pack centered on PILOT_X = -0.340:
    # Top row: Airspeed (-0.448), Sperry Artificial Horizon (-0.340), Rate of Climb (-0.232)
    # Bottom row: Sensitive Altimeter (-0.448), Directional Gyro (-0.340), Turn & Bank (-0.232)
    blind_dials = (
        ("Airspeed", -0.448, 1.008, 0.039, "needle", "frame"),
        ("Horizon", -0.340, 1.010, 0.043, "horizon", "frame"),
        ("Climb", -0.232, 1.008, 0.037, "needle", "frame"),
        ("Altitude", -0.448, 0.908, 0.039, None, "frame"),
        ("Direction", -0.340, 0.908, 0.040, "card", "frame"),
        ("TurnBank", -0.232, 0.908, 0.037, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat)

    # Dual Sensitive Altimeter needles (100 ft main + 1000 ft inset)
    c.face("Altimeter thousands inset", (-0.448, BLIND_Y - .009, 0.894), 0.0120, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.448, BLIND_Y - .0125, 0.894), 0.0108, .0008)
    c.needle("NeedleAltitude", (-0.448, BLIND_Y - .0145, 0.908), 0.035, .0016)
    c.disk("Altimeter center cap", (-0.448, BLIND_Y - .016, 0.908), .0036, .002, "black", 14)

    # Live SlipBall in Turn & Bank inclinometer tube
    c.live.append(c.disk("SlipBall", (-0.232, BLIND_Y - .017, 0.894), .0038, .005, "ink", 18))

    # Yellow Douglas C-47A-15-DK Limits placard beneath blind-flying sub-panel
    c.placard_front("Limits", -0.340, PANEL_Y - .005, 0.838, 0.200, 0.026)

    # Main Landing Gear Live Warning Lamp Box (Port lower-outboard, X = -0.535, Z = 0.808)
    c.box("Main gear indicator box", (-0.535, PANEL_Y - .014, 0.808), (.112, .028, .056), "frame", .004)
    c.placard_front("GearLamps", -0.535, PANEL_Y - .030, 0.824, 0.094, 0.022)
    for gx, gname, gmat in (
        (-0.564, "GearDownLeft", "green"),
        (-0.535, "GearUp", "red"),
        (-0.506, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .029, 0.794), .0088, .005, "steel", 18)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .032, 0.794), .0062, .006, gmat, 18))

    # Pilot 3-Axis Trim Indicator Pod beneath yellow limits placard (X = -0.340, Z = 0.792)
    c.box("Trim indicator pod", (-0.340, PANEL_Y - .016, 0.792), (.196, .044, .054), "frame", .005)
    c.instrument("PitchTrim", -0.396, PANEL_Y - .040, 0.792, 0.020, "needle", flange_mat="frame")
    c.instrument("RollTrim", -0.340, PANEL_Y - .040, 0.792, 0.020, "needle", flange_mat="frame")
    c.instrument("YawTrim", -0.284, PANEL_Y - .040, 0.792, 0.020, "needle", flange_mat="frame")

    # 3. Central Paired Twin Pratt & Whitney R-1830-92 Twin Wasp Engine Instrument Bank (X in [-0.07, +0.11])
    # Prominently visible between Pilot and Co-Pilot cleanly above the Douglas Center Pedestal!
    engine_dials = (
        ("RpmLeft", -0.044, 1.030, 0.030, "needle", "RpmLeft", "frame"),
        ("RpmRight", 0.034, 1.030, 0.030, "needle", "RpmRight", "frame"),
        ("BoostLeft", -0.044, 0.964, 0.030, "needle", "BoostLeft", "oxide"),
        ("BoostRight", 0.034, 0.964, 0.030, "needle", "BoostRight", "oxide"),
        ("CoolantLeft", -0.044, 0.900, 0.028, "needle", "CoolantLeft", "frame"),
        ("CoolantRight", 0.034, 0.900, 0.028, "needle", "CoolantRight", "frame"),
        ("OilTempLeft", -0.044, 0.838, 0.027, "needle", "OilTempLeft", "frame"),
        ("OilTempRight", 0.034, 0.838, 0.027, "needle", "OilTempRight", "frame"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in engine_dials:
        c.instrument(name, ix, PANEL_Y - .002, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # Secondary twin-engine gauges, co-pilot flight instruments, RMI/autopilot indicators & fuel/brake/temps
    copilot_dials = (
        # Row 1
        ("OilPressLeft", 0.145, 1.015, 0.025, None, "OilPressLeft", "frame"),
        ("OilPressRight", 0.215, 1.015, 0.025, None, "OilPressRight", "frame"),
        ("CopilotAirspeed", 0.285, 1.015, 0.025, None, "Airspeed", "frame"),
        ("CopilotHorizon", 0.355, 1.015, 0.025, None, "Horizon", "frame"),
        ("CopilotClimb", 0.425, 1.015, 0.025, None, "Climb", "frame"),
        ("AutopilotAtt", 0.495, 1.015, 0.025, None, "AutopilotAtt", "frame"),
        # Row 2
        ("FuelPress", 0.145, 0.951, 0.025, None, "FuelPress", "frame"),
        ("FuelPressRight", 0.215, 0.951, 0.025, None, "FuelPressRight", "frame"),
        ("CopilotAltimeter", 0.285, 0.951, 0.025, None, "Altitude", "frame"),
        ("CopilotGyro", 0.355, 0.951, 0.025, None, "Direction", "frame"),
        ("CopilotTurnBank", 0.425, 0.951, 0.025, None, "TurnBank", "frame"),
        ("AutopilotDir", 0.495, 0.951, 0.025, None, "AutopilotDir", "frame"),
        # Row 3
        ("Fuel", 0.145, 0.887, 0.025, "needle", "FuelQty", "frame"),
        ("FuelAux", 0.215, 0.887, 0.025, None, "FuelAux", "frame"),
        ("Suction", 0.285, 0.887, 0.025, None, "Suction", "frame"),
        ("Hydraulic", 0.355, 0.887, 0.025, None, "Hydraulic", "frame"),
        ("RMI", 0.425, 0.887, 0.025, None, "RMI", "frame"),
        ("Flap", 0.495, 0.887, 0.025, "needle", "FlapPos", "frame"),
        # Row 4
        ("BrakePress", 0.145, 0.823, 0.025, None, "BrakePress", "frame"),
        ("FreeAir", 0.215, 0.823, 0.025, None, "FreeAir", "frame"),
        ("CarbAir", 0.285, 0.823, 0.025, None, "CarbAir", "frame"),
        ("Clock", 0.355, 0.823, 0.025, None, "Clock", "frame"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in copilot_dials:
        c.instrument(name, ix, PANEL_Y - .002, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # Engine fire / critical-temperature / door-open warning lamp box (row 4 right)
    c.box("Engine warning lamp box", (0.463, PANEL_Y - .014, 0.823), (.130, .028, .054), "frame", .004)
    c.placard_front("Warning", 0.463, PANEL_Y - .030, 0.833, 0.120, 0.120 / 4.6)
    for wx, wmat in ((0.412, "red"), (0.442, "red"), (0.472, "amber"), (0.502, "yellow")):
        c.disk("Warning lamp bezel", (wx, PANEL_Y - .029, 0.807), .0056, .004, "steel", 14)
        c.disk("Warning lamp lens", (wx, PANEL_Y - .032, 0.807), .0038, .004, wmat, 14)

    # Lower starboard apron: C-1 autopilot control panel; lower port apron: fuel indicator selector panel
    c.box("Autopilot control panel", (0.420, PANEL_Y - .012, 0.727), (.170, .030, .070), "frame", .005)
    c.placard_front("Autopilot", 0.420, PANEL_Y - .030, 0.744, 0.150, 0.150 / 4.8)
    for k, kx in enumerate((0.360, 0.420, 0.480)):
        c.disk("Autopilot knob bezel", (kx, PANEL_Y - .030, 0.708), .0082, .005, "steel", 16)
        c.disk("Autopilot control knob", (kx, PANEL_Y - .034, 0.708), .0058, .008, "black", 16)
        c.box("Autopilot knob pointer", (kx, PANEL_Y - .040, 0.713), (.0032, .004, .010), "alloy", .001)
    for k, tx in enumerate((0.384, 0.456)):
        c.disk("Autopilot toggle nut", (tx, PANEL_Y - .032, 0.708), .0048, .005, "steel", 12)
        c.rod("Autopilot toggle", (tx, PANEL_Y - .034, 0.708),
              (tx, PANEL_Y - .047, 0.715 if k == 0 else 0.701), .0022, "alloy", 10)

    c.box("Fuel selector and indicator panel", (-0.420, PANEL_Y - .012, 0.727), (.150, .030, .070), "frame", .005)
    c.placard_front("FuelSelector", -0.420, PANEL_Y - .030, 0.744, 0.132, 0.132 / 4.2)
    for k, fx in enumerate((-0.452, -0.388)):
        c.disk("Fuel selector bezel", (fx, PANEL_Y - .030, 0.708), .0082, .005, "steel", 16)
        c.disk("Fuel selector knob", (fx, PANEL_Y - .034, 0.708), .0058, .008, "black", 16)
        c.box("Fuel selector pointer", (fx, PANEL_Y - .040, 0.713), (.0032, .004, .010), "alloy", .001)

    # 4. Sculpted Center-Mullion Magnetic Whiskey Compass Housing & Cast Yoke Bracket (IL-2 ref c47/01!)
    v_post_mid = Vector(grid_ext[2][7])  # Midpoint of center V-pillar (X=0, Y~5.07, Z~1.44)
    v_post_lo = Vector(grid_ext[1][7])   # Lower center V-pillar right behind compass
    comp_y = v_post_mid.y - 0.025
    comp_z = 1.245
    # Cast tapered mounting bracket & V-stay struts anchoring compass directly to V-pillar & coaming
    c.box("Compass mounting saddle", (0.0, comp_y + 0.036, comp_z + 0.008), (.044, .014, .030), "frame", .003)
    c.rod("Compass saddle post", (0.0, comp_y + 0.036, comp_z + 0.008),
          (0.0, v_post_mid.y - 0.016, v_post_mid.z - 0.028), .0062, "frame", 10)
    c.tube("Magnetic compass U-yoke", [
        (-0.042, comp_y, comp_z), (-0.042, comp_y, comp_z + 0.042),
        (0.0, v_post_mid.y - 0.016, v_post_mid.z - 0.028),
        (0.042, comp_y, comp_z + 0.042), (0.042, comp_y, comp_z),
    ], .0058, "frame", 3)
    for side_c in (-1, 1):
        c.rod(f"Compass lower brace {'R' if side_c > 0 else 'L'}",
              (side_c * 0.036, comp_y, comp_z - 0.034),
              (side_c * 0.095, PANEL_Y + .068, 1.095), .0048, "frame", 10)
        hex_bolt(c, f"Compass pivot bolt {'R' if side_c > 0 else 'L'}",
                 (side_c * 0.044, comp_y, comp_z), (side_c, 0, 0), .0034, "brass")
    c.box("Magnetic compass housing", (0.0, comp_y, comp_z), (.076, .068, .072), "black", .011)
    c.disk("Compass front bezel", (0.0, comp_y - 0.034, comp_z), .029, .009, "steel", 24, (0, 1, 0))
    c.box("Compass compensator box", (0.0, comp_y, comp_z - 0.042), (.054, .038, .016), "brass", .003)
    c.face("Magnetic compass card", (0.0, comp_y - 0.039, comp_z), .025, "Compass")
    c.covers.append(c.face("Magnetic compass glass", (0.0, comp_y - 0.042, comp_z), .024))

    # 5. SCULPTED TAPERED OVERHEAD C-47A EYEBROW SWITCH / RADIO FAIRING & PARATROOP JUMP-SIGNAL LAMP BOX
    oh_y = 4.915
    oh_z = 1.372
    sculpted_overhead_console(
        c, "Overhead eyebrow console", 0.0, oh_y, oh_z, .544, .094, .048,
        lambda x_q: hull_top_z(x_q, oh_y, hull_bvh) - 0.016,
        mat_body="frame", mat_face="black", fastener_mat="fastener", n_rivets=11,
    )
    c.placard_front("Overhead", -0.068, oh_y - .051, oh_z + .009, 0.215, 0.016)
    loom_oh_pts = [
        _clamp_inside_hull(x, y, min(z, hull_top_z(x, y, hull_bvh) - 0.026), hull_bvh, margin=0.028)
        for x, y, z in ((-0.268, oh_y + .018, oh_z + .022), (-0.285, 4.860, 1.435), (-0.310, 4.780, 1.445))
    ]
    cable_loom(c, "Overhead eyebrow loom", loom_oh_pts, strands=3, r=.0024, mat_key="rubber",
               clip_every=2, clip_mat="steel")

    # Port section of eyebrow: Dual R-1830-92 Magneto rotary switches + Starter / Booster / Primer guarded toggles
    for mx, mlbl in ((-0.228, "L"), (-0.184, "R")):
        c.disk(f"Overhead magneto bezel {mlbl}", (mx, oh_y - .049, oh_z - 0.004), .012, .006, "steel", 18)
        c.disk(f"Overhead magneto knob {mlbl}", (mx, oh_y - .055, oh_z - 0.004), .0085, .012, "red", 16)
    for k in range(6):
        tx = -0.132 + k * 0.025
        c.disk("Overhead switch nut", (tx, oh_y - .049, oh_z - 0.008), .0048, .005, "steel", 12)
        c.rod("Overhead toggle dolly", (tx, oh_y - .051, oh_z - 0.008),
              (tx, oh_y - .063, oh_z - 0.015 if k % 2 == 0 else oh_z - 0.002), .0022, "alloy", 10)
        if k < 3:
            c.box("Starter primer safety guard", (tx, oh_y - .055, oh_z - 0.008), (.011, .013, .017), "red", .002)

    # Center-starboard section of eyebrow: Pitot heat, De-Icer boots, Nav / Passing / Landing light switches
    for k in range(4):
        lx = 0.030 + k * 0.023
        c.disk("Overhead light switch nut", (lx, oh_y - .049, oh_z - 0.006), .0048, .005, "steel", 12)
        c.rod("Overhead light toggle", (lx, oh_y - .051, oh_z - 0.006),
              (lx, oh_y - .063, oh_z - 0.012), .0022, "alloy", 10)

    # Iconic D-Day Paratroop Jump-Signal Switch & Red / Amber / Green Lamp Box ("THAT'S ALL, BROTHER"!)
    jp_x = 0.192
    c.box("Paratroop jump-signal box", (jp_x, oh_y - .044, oh_z - 0.002), (.124, .024, .042), "frame", .004)
    c.placard_front("JumpSignal", jp_x, oh_y - .057, oh_z + 0.009, 0.110, 0.015)
    for jx, jmat, jname in (
        (jp_x - 0.036, "red", "Paratroop red standby lamp"),
        (jp_x - 0.011, "amber", "Paratroop amber hookup lamp"),
        (jp_x + 0.014, "green", "Paratroop green jump lamp"),
    ):
        c.disk(f"{jname} bezel", (jx, oh_y - .056, oh_z - 0.010), .0088, .006, "steel", 16)
        c.disk(jname, (jx, oh_y - .060, oh_z - 0.010), .0064, .006, jmat, 16)
    # Guarded Paratroop Jump-Signal master toggle switch right beside the 3 lamps
    c.disk("Jump-signal switch nut", (jp_x + 0.040, oh_y - .056, oh_z - 0.010), .0052, .005, "steel", 12)
    c.rod("Jump-signal toggle lever", (jp_x + 0.040, oh_y - .058, oh_z - 0.010),
          (jp_x + 0.040, oh_y - .070, oh_z - 0.016), .0024, "alloy", 10)
    c.box("Jump-signal switch guard", (jp_x + 0.040, oh_y - .063, oh_z - 0.009), (.013, .015, .020), "red", .002)

    # Dual Interior Windshield Wiper Actuator Motors mounted at upper V-pane header (X = +-0.24)
    for side, sfx in ((-1, "L"), (1, "R")):
        wx = side * 0.240
        wp = Vector(grid_ext[3][5 if side < 0 else 9])
        wz = min(wp.z - 0.032, hull_top_z(wx, wp.y + 0.02, hull_bvh) - 0.026)
        c.box(f"Wiper motor actuator {sfx}", (wx, wp.y + 0.022, wz), (.056, .054, .034), "black", .005)
        c.rod(f"Wiper drive shaft {sfx}", (wx, wp.y + 0.046, wz + 0.004),
              (wx, wp.y + 0.068, wz + 0.012), .0055, "steel", 10)
        c.rod(f"Wiper actuator bracket {sfx}", (wx, wp.y + 0.012, wz + 0.014),
              (wx, wp.y - 0.006, wp.z - 0.012), .0060, "frame", 10)


# ---------------------------------------------------------------------------
# Iconic Douglas Floor-Mounted Central Control Pedestal (6 Levers: Paired
# Throttle/Prop-Pitch/Mixture + Feathering Buttons + Carb-Air, Spoked 3-Axis
# Trim Wheels, Hydraulic Gear & Flap Levers, Cowl-Flap Controls),
# Port Pilot Console (Hydraulic Hand Pump, Emergency Brake, Fuel Selector,
# A-12 Oxygen & Map Case), Starboard Console (SCR-522 VHF, BC-348 HF Radio,
# Guarded Circuit Breakers & Co-Pilot Oxygen)
# ---------------------------------------------------------------------------


def build_consoles(c: SkytrainShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # =========================================================================
    # 1. ICONIC DOUGLAS FLOOR-MOUNTED CENTRAL CONTROL PEDESTAL
    #    (X in [-0.118, +0.118], Y = 4.66 .. 5.16, rising solid from FLOOR_Z = 0.48 to Z = 0.86)
    # =========================================================================
    # Solid lower floor pedestal housing rising cleanly from Zinc Chromate floorboard
    c.box("Douglas pedestal lower base", (0.0, 4.910, 0.620), (.210, .480, .280), "paint", .010)
    c.box("Douglas pedestal upper housing", (0.0, 4.920, 0.780), (.226, .490, .112), "frame", .010)
    c.box("Douglas pedestal top deck", (0.0, 4.920, 0.840), (.214, .472, .012), "black", .003)
    # Side structural tapered fairing gussets with lightening holes bolting pedestal solidly to floor
    for side in (-1, 1):
        c.box(f"Pedestal floor flange {'R' if side > 0 else 'L'}",
              (side * 0.116, 4.910, FLOOR_Z + 0.028), (.028, .440, .036), "zinc_chromate", .003)
        fairing_gusset_web(
            c, f"Pedestal side cheek web {'R' if side > 0 else 'L'}",
            (side * 0.114, 5.135, 0.832), (side * 0.114, 4.690, 0.832),
            (side * 0.112, 4.720, FLOOR_Z + 0.044), (side * 0.112, 5.115, FLOOR_Z + 0.044),
            thickness=0.006, mat_key="paint", flange_mat="frame", fastener_mat="fastener",
            holes=3, rivets=6, face_hint=(side, 0, 0),
        )
        for fy in (4.73, 4.91, 5.09):
            hex_bolt(c, f"Pedestal floor bolt {'R' if side > 0 else 'L'}",
                     (side * 0.120, fy, FLOOR_Z + 0.048), (0, 0, 1), .0042, "alloy")

    # Machined gated twin Pratt & Whitney R-1830-92 quadrant with stepped side cheeks & chamfered slot lips
    gated_quadrant_deck(
        c, "Engine quadrant", 0.0, 4.995, 0.862, .200, .252,
        [
            ("PropPitch L", -0.068, .170), ("PropPitch R", -0.050, .170),
            ("Throttle L", -0.016, .186), ("Throttle R", 0.008, .186),
            ("Mixture L", 0.038, .156), ("Mixture R", 0.056, .156),
            ("Carb air L", 0.074, .136), ("Carb air R", 0.086, .136),
        ],
        mat_housing="frame", mat_plate="alloy", fastener_mat="fastener", height=0.040,
    )

    # Paired Twin Prop-Pitch Levers (outboard port: X = -0.068, -0.050 — blue fluted knobs, authentic DC-3/C-47 order!)
    for px, sfx in ((-0.068, "L"), (-0.050, "R")):
        c.tube(f"PropPitch lever {sfx}", [(px, 4.985, 0.886), (px, 4.996, 0.938), (px, 5.008, 0.972)], .0050, "alloy", 3)
        c.knob_sculpted(f"PropPitch fluted knob {sfx}", px, 5.008, 0.980, .0095, .0095, .0110, "blue")
        c.disk(f"Prop feather bezel {sfx}", (px, 5.095, 0.889), .0085, .006, "steel", 16, (0, 0, 1))
        c.disk(f"Prop feather button {sfx}", (px, 5.095, 0.895), .0062, .009, "red", 16, (0, 0, 1))

    # Paired Twin Throttles (center-left: X = -0.016, +0.008 — tall fluted black cylindrical grips)
    for tx, sfx in ((-0.016, "L"), (0.008, "R")):
        c.tube(f"Throttle lever {sfx}", [(tx, 5.000, 0.886), (tx, 5.016, 0.950), (tx, 5.034, 0.996)], .0058, "steel", 3)
        c.rod(f"Throttle fluted grip {sfx}", (tx - 0.009, 5.034, 0.996),
              (tx + 0.009, 5.034, 0.996), .0125, "black", 20)
        c.disk(f"Throttle collar {sfx}", (tx, 5.024, 0.974), .0080, .008, "alloy", 16, (0, 0, 1))

    # Paired Twin Mixture Levers (center-right: X = +0.038, +0.056 — fluted red knobs)
    for mx, sfx in ((0.038, "L"), (0.056, "R")):
        c.rod(f"Mixture lever {sfx}", (mx, 4.962, 0.886), (mx, 4.972, 0.952), .0045, "steel", 12)
        c.knob_sculpted(f"Mixture fluted knob {sfx}", mx, 4.974, 0.960, .0092, .0092, .0102, "red")

    # Paired Carburetor Air Heat Levers (outboard starboard: X = +0.074, +0.086 — yellow knobs)
    for cx, sfx in ((0.074, "L"), (0.086, "R")):
        c.rod(f"Carb air lever {sfx}", (cx, 4.950, 0.886), (cx, 4.958, 0.938), .0038, "steel", 10)
        c.knob_sculpted(f"Carb air knob {sfx}", cx, 4.959, 0.945, .0072, .0072, .0078, "yellow")

    # Knurled quadrant friction lock handwheel on port cheek + Pedestal etched placard
    knurled_handwheel(c, "Pedestal friction wheel", (-0.118, 4.995, 0.862), (1, 0, 0),
                      radius=.024, rim_r=.0052, mat_key="black", teeth=26, spokes=4, spoke_mat="brass",
                      hub_r=.009, hub_len=.009)
    c.placard_console("Pedestal", 0.0, 4.848, 0.848, 0.036, 0.168, side=0)

    # Hydraulic Landing-Gear Selector (rubber wheel knob), Wing-Flap Selector (yellow airfoil knob)
    # & Twin Cowl-Flap Levers on aft pedestal deck (Y = 4.70 .. 4.83)
    c.box("Gear and flap gate", (0.0, 4.762, 0.854), (.184, .122, .022), "frame", .004)
    c.placard_console("GearFlap", 0.0, 4.690, 0.848, 0.026, 0.164, side=0)
    # Hydraulic Landing Gear Lever (port-of-center X = -0.056) with safety latch & wheel knob
    c.rod("Landing gear lever", (-0.056, 4.768, 0.862), (-0.056, 4.798, 0.942), .0054, "steel", 12)
    c.disk("Landing gear wheel knob", (-0.056, 4.800, 0.946), .0165, .012, "rubber", 22, (1, 0, 0))
    c.disk("Landing gear wheel hub", (-0.056, 4.800, 0.946), .0075, .014, "alloy", 16, (1, 0, 0))
    # Wing Flap Selector Lever (center X = 0.0) with yellow airfoil blade knob
    c.rod("Wing flap lever", (0.0, 4.762, 0.862), (0.0, 4.742, 0.932), .0050, "steel", 12)
    c.box("Wing flap airfoil knob", (0.0, 4.738, 0.936), (.030, .018, .008), "yellow", .0025)
    # Twin Cowl-Flap Control Levers (starboard-of-center X = +0.048, +0.070)
    for cfx, sfx in ((0.048, "L"), (0.070, "R")):
        c.rod(f"Cowl flap lever {sfx}", (cfx, 4.772, 0.862), (cfx, 4.792, 0.922), .0042, "alloy", 10)
        c.knob_sculpted(f"Cowl flap knob {sfx}", cfx, 4.794, 0.928, .0074, .0074, .0074, "black")

    # Iconic Large Knurled Spoked Douglas 3-Axis Trim Wheels on Center Pedestal!
    knurled_handwheel(c, "Elevator trim wheel", (-0.130, 4.800, 0.770), (1, 0, 0),
                      radius=.082, rim_r=.0088, mat_key="black", teeth=48, spokes=4, spoke_mat="steel",
                      hub_r=.015, hub_len=.014)
    knurled_handwheel(c, "Aileron trim wheel", (0.130, 4.800, 0.770), (1, 0, 0),
                      radius=.056, rim_r=.0076, mat_key="black", teeth=36, spokes=4, spoke_mat="steel",
                      hub_r=.013, hub_len=.014)
    knurled_handwheel(c, "Rudder trim wheel", (0.0, 4.662, 0.770), (0, 1, 0),
                      radius=.052, rim_r=.0075, mat_key="black", teeth=34, spokes=4, spoke_mat="brass",
                      hub_r=.014, hub_len=.014)
    c.placard_side("Trim", -0.115, 4.800, 0.824, 0.118, 0.024, normal_x=-1.0)

    # =========================================================================
    # 2. PORT & STARBOARD SIDEWALL CONSOLE SHELVES (Y = 4.24 .. 5.10, Z_top = 0.745)
    # =========================================================================
    con_ys = [4.24, 4.52, 4.80, 5.08]
    for side, sfx, ix, z_top, z_bot in (
        (-1, "Port", 0.565, 0.745, 0.575),
        (1, "Starboard", 0.565, 0.745, 0.575),
    ):
        top_rings, front_rings = [], []
        for cy in con_ys:
            ox_t = hull_outer_x(cy, z_top, hull_bvh) - 0.028
            ox_b = hull_outer_x(cy, z_bot, hull_bvh) - 0.028
            if side < 0:
                top_rings.append([(-ox_t, cy, z_top), (-ix, cy, z_top)])
                front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_b, cy, z_bot)])
            else:
                top_rings.append([(ix, cy, z_top), (ox_t, cy, z_top)])
                front_rings.append([(ox_b, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{sfx} console deck", top_rings, "black", thickness=0.008, smooth=False)
        c.skin(f"{sfx} console carcass", front_rings, "paint", thickness=0.008, smooth=False)
        for cy in (con_ys[0], con_ys[-1]):
            ox_t = hull_outer_x(cy, z_top, hull_bvh) - 0.028
            ox_b = hull_outer_x(cy, z_bot, hull_bvh) - 0.028
            c.plate(f"{sfx} console end bulkhead", [
                (side * ix, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * ix, z_top),
            ], cy, .009, "frame", .0015)

    # =========================================================================
    # 3. PORT PILOT SIDEWALL CONSOLE:
    #    - Fuel Tank Selector Manifold (Main / Aux L & R)
    #    - Hydraulic Hand Pump & Lever
    #    - Emergency Parking Brake Red T-Handle
    #    - Type A-12 Demand Oxygen Regulator + Corrugated Hose
    #    - Riveted Aluminum & Leather Pilot Map Case on Port Sidewall
    # =========================================================================
    # Fuel Selector Valve Manifold (Forward Port Console, Y = 4.86 .. 5.06)
    c.box("Fuel selector manifold", (-0.648, 4.960, 0.774), (.138, .196, .052), "frame", .008)
    c.placard_console("FuelHyd", -0.648, 4.835, 0.753, 0.044, 0.132, side=0)
    for vy, vcol, vname in (
        (5.015, "red", "Fuel selector L"),
        (4.960, "yellow", "Fuel cross-feed valve"),
        (4.905, "red", "Fuel selector R"),
    ):
        c.disk(f"{vname} boss", (-0.638, vy, 0.806), .020, .010, "brass", 20, (0, 0, 1))
        c.box(f"{vname} pointer handle", (-0.638, vy, 0.818), (.050, .012, .012), vcol, .003)
        c.disk(f"{vname} cap nut", (-0.638, vy, 0.826), .0065, .005, "steel", 12, (0, 0, 1))
    for j, vx in enumerate((-0.685, -0.664)):
        c.tube(f"Fuel manifold pipe {j}", [
            (vx, 4.860, 0.753), (vx, 4.960, 0.753), (vx, 5.060, 0.753), (vx, 5.100, 0.753),
        ], .0060, "copper" if j == 0 else "yellow", 3)

    # Hydraulic Emergency Hand Pump & Lever (Mid Port Console, Y = 4.66 .. 4.78)
    c.box("Hydraulic hand pump body", (-0.600, 4.730, 0.775), (.052, .120, .054), "alloy", .006)
    c.rod("Hydraulic hand pump handle", (-0.600, 4.730, 0.800), (-0.600, 4.685, 0.920), .0070, "steel", 14)
    c.knob_sculpted("Hydraulic hand pump grip", -0.600, 4.682, 0.928, .0115, .0115, .016, "yellow")

    # Emergency Parking Brake Red T-Handle (Inboard Port Console, Y = 4.58)
    c.box("Emergency brake base plate", (-0.600, 4.590, 0.746), (.088, .104, .016), "steel", .002)
    c.box("Emergency brake housing", (-0.600, 4.590, 0.768), (.062, .076, .048), "black", .005)
    c.rod("Emergency brake shaft", (-0.600, 4.590, 0.782), (-0.600, 4.590, 0.854), .0060, "steel", 12)
    c.box("Emergency brake T-collar", (-0.600, 4.590, 0.848), (.022, .024, .022), "steel", .003)
    c.rod("Emergency brake T-handle", (-0.600, 4.556, 0.848), (-0.600, 4.624, 0.848), .0100, "red", 16)

    # Pilot Type A-12 Demand Oxygen Regulator + Corrugated Hose (Aft Port Console, Y = 4.30 .. 4.46)
    c.box("Pilot oxygen regulator", (-0.670, 4.380, 0.788), (.126, .134, .078), "oxygen_blue", .008)
    c.disk("Pilot oxygen dial knob", (-0.604, 4.380, 0.788), .018, .012, "green", 18, (1, 0, 0))
    corrugated_hose(c, "Pilot corrugated oxygen hose", [
        (-0.670, 4.318, 0.780), (-0.680, 4.240, 0.755), (-0.692, 4.160, 0.775), (-0.695, 4.055, 0.815),
    ], r=.0105, mat_key="rubber", pitch=.009, depth=.18, per_seg=8)
    c.box("Pilot oxygen hose clip", (-0.695, 4.050, 0.815), (.036, .048, .032), "frame", .003)
    cable_loom(c, "Port console braided loom", [
        (-0.562, 5.060, 0.730), (-0.562, 4.820, 0.725), (-0.562, 4.540, 0.725), (-0.562, 4.280, 0.728),
    ], strands=4, r=.0025, mat_key="rubber", clip_every=3, clip_mat="steel")

    # Riveted Aluminum & Leather Pilot Map Case mounted along Port Sidewall (below window sill, Y = 4.50..4.76)
    ox_map = hull_outer_x(4.630, 0.805, hull_bvh) - 0.044
    c.box("Port pilot map case", (-ox_map, 4.630, 0.795), (.036, .210, .096), "alloy", .005)
    c.box("Port map case leather flap", (-ox_map + 0.014, 4.630, 0.838), (.014, .196, .022), "leather", .004, smooth=True)
    c.box("Port flight chart folder", (-ox_map + 0.002, 4.630, 0.852), (.012, .165, .026), "webbing", .002)

    # =========================================================================
    # 4. STARBOARD CO-PILOT SIDEWALL CONSOLE:
    #    - Guarded Electrical Circuit-Breaker Panel (3x5 breakers + guard rails)
    #    - SCR-522 VHF 4-Channel Push-Button Radio Unit
    #    - BC-348-N HF Communications Receiver Rack with Tuning Dial
    #    - Co-Pilot Type A-12 Demand Oxygen Regulator + Corrugated Hose
    # =========================================================================
    # Guarded Electrical Circuit-Breaker Panel (Forward Starboard Console, Y = 4.86 .. 5.05)
    c.box("Electrical breaker chassis", (0.626, 4.955, 0.774), (.128, .190, .052), "frame", .008)
    c.box("Electrical breaker Bakelite", (0.626, 4.955, 0.802), (.114, .174, .008), "black", .002)
    for row_i, rx in enumerate((0.592, 0.626, 0.660)):
        for col_i in range(5):
            by = 4.885 + col_i * 0.035
            c.disk("Breaker collar", (rx, by, 0.808), .0072, .005, "steel", 16, (0, 0, 1))
            c.disk("Breaker plunger", (rx, by, 0.814), .0048, .010, "black", 14, (0, 0, 1))
            c.disk("Breaker cap", (rx, by, 0.820), .0034, .003,
                   "red" if (row_i == 0 and col_i in (0, 3)) else "ink", 12, (0, 0, 1))
        c.tube("Breaker guard rail", [
            (rx - 0.011, 4.873, 0.805), (rx - 0.011, 4.877, 0.825),
            (rx - 0.011, 5.033, 0.825), (rx - 0.011, 5.037, 0.805),
        ], .0022, "steel", 2)

    # SCR-522 VHF 4-Channel Control Box (Mid-Forward Starboard Console, Y = 4.70 .. 4.84)
    c.box("SCR-522 VHF box", (0.655, 4.770, 0.782), (.132, .134, .066), "black", .007)
    for k, btn_col in enumerate(("red", "ink", "ink", "ink", "yellow")):
        by = 4.718 + k * 0.026
        c.disk("SCR-522 button bezel", (0.635, by, 0.817), .0090, .006, "steel", 16, (0, 0, 1))
        c.disk("SCR-522 channel button", (0.635, by, 0.823), .0065, .008, btn_col, 14, (0, 0, 1))

    # Iconic BC-348-N HF Radio Receiver Rack (Mid-Aft Starboard Console, Y = 4.46 .. 4.68)
    c.box("BC-348 HF radio chassis", (0.662, 4.570, 0.805), (.142, .212, .112), "frame", .009)
    c.box("BC-348 HF front faceplate", (0.589, 4.570, 0.808), (.012, .196, .098), "black", .003)
    c.placard_console("Radio", 0.662, 4.570, 0.863, 0.168, 0.038, side=1)
    # Crisp circular BC-348-N frequency tuning dial on inboard face facing flight deck!
    r_rad = 0.034
    n_rad = 28
    verts_rad = [(0.581, 4.612 - r_rad * math.cos(math.tau * k / n_rad),
                  0.810 + r_rad * math.sin(math.tau * k / n_rad)) for k in range(n_rad)]
    rad_obj = c.card("BC-348 tuning dial", verts_rad, [tuple(range(n_rad))], "dial")
    uv_rad = rad_obj.data.uv_layers.new().data
    for poly in rad_obj.data.polygons:
        for li in poly.loop_indices:
            vi = rad_obj.data.loops[li].vertex_index
            co = rad_obj.data.vertices[vi].co
            u = 0.5 + 0.48 * (4.612 - co.y) / r_rad
            v = 0.5 + 0.48 * (co.z - 0.810) / r_rad
            uv_rad[li].uv = c.uv("RadioDial", u, v)
    c.atlas_objects.add(rad_obj)
    rad_ring = [(0.579, 4.612 - (r_rad + 0.002) * math.cos(math.tau * k / 32),
                 0.810 + (r_rad + 0.002) * math.sin(math.tau * k / 32)) for k in range(33)]
    c.tube("BC-348 dial bezel", rad_ring, .0048, "steel", 3)
    for ky, kz in ((4.534, 0.832), (4.534, 0.788), (4.496, 0.832), (4.496, 0.788)):
        c.disk("BC-348 knob collar", (0.582, ky, kz), .010, .005, "alloy", 18, (1, 0, 0))
        c.disk("BC-348 vernier knob", (0.575, ky, kz), .0080, .012, "black", 16, (1, 0, 0))
    c.tube("BC-348 coax cable", [
        (0.650, 4.462, 0.790), (0.650, 4.426, 0.760), (0.665, 4.400, 0.748),
    ], .0050, "rubber", 3)

    # Co-Pilot Type A-12 Demand Oxygen Regulator + Corrugated Hose (Aft Starboard Console, Y = 4.28 .. 4.42)
    c.box("Co-pilot oxygen regulator", (0.672, 4.350, 0.788), (.124, .128, .078), "oxygen_blue", .008)
    c.disk("Co-pilot oxygen dial knob", (0.606, 4.350, 0.788), .018, .012, "green", 18, (1, 0, 0))
    corrugated_hose(c, "Co-pilot corrugated oxygen hose", [
        (0.672, 4.290, 0.780), (0.682, 4.215, 0.755), (0.694, 4.140, 0.775), (0.696, 4.055, 0.815),
    ], r=.0105, mat_key="rubber", pitch=.009, depth=.18, per_seg=8)
    c.box("Co-pilot oxygen hose clip", (0.696, 4.050, 0.815), (.036, .048, .032), "frame", .003)
    cable_loom(c, "Starboard console braided loom", [
        (0.562, 5.040, 0.730), (0.562, 4.780, 0.725), (0.562, 4.460, 0.725),
    ], strands=3, r=.0025, mat_key="rubber", clip_every=3, clip_mat="steel")


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: SkytrainShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    rings = []
    for yf in (4.05, 4.42, 4.80, 5.18, 5.48):
        ox_hi = hull_outer_x(yf, 0.88, hull_bvh) - 0.028
        ox_lo = hull_outer_x(yf, FLOOR_Z + 0.04, hull_bvh) - 0.028
        rings.append([
            (ox_hi, yf, 0.88), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.88),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.60, 0.77), (0.60, 0.77), (0.60, 1.07), (-0.60, 1.07),
    ], PANEL_Y + 0.012, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.68, 1.12), (-0.78, FLOOR_Z), (0.78, FLOOR_Z), (0.68, 1.12),
        (0.38, 1.48), (-0.38, 1.48),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="c47_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "c47_cockpit_atlas.png")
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

        c = SkytrainShowcaseCockpit(atlas_path, surface_maps)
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
        generate_c47_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/c47/model/c47_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/c47/model/c47_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
