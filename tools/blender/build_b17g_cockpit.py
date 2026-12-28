"""Build the showcase Boeing B-17G-30-BO Flying Fortress flight-deck cockpit
(42-31909 "Nine-O-Nine", OR-R, 4× Wright R-1820-97 Cyclone radials with GE B-22
turbosuperchargers, 91st BG, 323rd BS, 8th Air Force, 1944).

Fitted directly to `b17g_lod0.glb` exterior BVHs (`ExteriorSkin`, `ExteriorGlass`,
`ExteriorFrame`) so the wide side-by-side heavy-bomber flight deck — port pilot
station (`X = -0.420 m`) & starboard co-pilot station (`X = +0.420 m`), USAAF
ANA 611 Interior Green sidewalls, Dull Dark Green (ANA 606) framing, Zinc Chromate
(ANA 603) structural ribs & floor channels, recessed matte-black crinkle instrument
panel & glare shield split into Fig. 20 pilot/co-pilot panels: shock-mounted pilot
6-pack, warning panel, A.C. voltmeter, emergency oil pressure, hydraulic/suction,
pilot & co-pilot oxygen, central 4×6 Wright R-1820-97 Cyclone engine matrix (`#1`–`#4`
RPM / MAP / CHT / Oil Temp / Oil Press / Fuel Press), co-pilot duplicate flight 6-pack,
flap position, and six-position fuel tank selector, center-mullion magnetic whiskey compass (heavy
bomber: zero forward reflector gunsight), iconic Boeing central control pedestal
(4-lever throttle quadrant, 4-lever GE B-22 turbosupercharger quadrant, 4 red prop
feathering push-buttons, 4 mixture levers, large spoked elevator/aileron/rudder
trim wheels, landing-gear & flap switches, Minneapolis-Honeywell C-1 autopilot
control unit), dual iconic Boeing open-top spectacle/wheel control yokes & cast
Boeing rudder pedals with hydraulic toe-brake linkages, overhead eyebrow switch
panel (4× magnetos, starter/primer/de-icer/bomb-bay/salvo & bail-out alarm bell)
& windshield wiper actuators, stepped multi-pane B-17G windscreens & sliding side
windows with flush sill fairings, port pilot console (interphone box, A-12 oxygen
regulator, emergency manual gear hand crank, hydraulic hand pump & chart case),
starboard co-pilot console (guarded electrical circuit-breaker panel, 4-tank fuel-
transfer selector manifold, SCR-522 VHF radio & A-12 oxygen), armoured pilot &
co-pilot seats, and aft top-turret entry step & companionway bulkhead — seals
cleanly with zero exterior skin penetration and zero floating parts while preserving
every live node and material contract expected by `FighterCockpit.cs` (`Fit.Fortress`).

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
# Authoritative Boeing B-17G-30-BO Flight-Deck Coordinates (Blender)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG (SPINNER_TIP_Y = 6.197125).
# Flight-deck exterior glass spans s = 2.68..4.34 -> Y = 3.517..1.857.
# ---------------------------------------------------------------------------

PILOT_X = -0.420
COPILOT_X = 0.420
PILOT_EYE = (-0.420, 2.250, 0.345)
FLOOR_Z = -0.390
PANEL_Y = 2.860
BLIND_Y = 2.842
AFT_BULKHEAD_Y = 1.915
FWD_FIREWALL_Y = 2.872


# ---------------------------------------------------------------------------
# 2048x2048 Showcase B-17G 4× Wright R-1820-97 Cyclone Dial & Placard Atlas (7×7)
# Calibrated 1:1 to FighterCockpit.cs Fit.Fortress sweeps (MPH 0-350, FT, FPM,
# 4× RPM 0-3500, 4× MAP 10-60 inHg, 4× CHT 0-300 C, 4× Oil 0-120 C, 3-axis trim).
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "b17g"
ART_PX = 512

# Exact UsClimbMarks & ClimbAngles from FighterCockpit.cs (1000 ft/min)
US_CLIMB_MARKS = ("6", "4", "2", "1", "0", "1", "2", "4", "6")
US_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# 36 dials + 8 etched Boeing placards = 44 slots (7×7 atlas)
B17_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.Fortress: Linear(mph, 0, 350, -144, 144) — B-17G Vne 250 mph IAS
    "Airspeed": ("AIR SPEED", "M.P.H.", (0, 50, 100, 150, 200, 250, 300, 350),
                 tuple(-144 + 288 * i / 7 for i in range(8)), 5),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("RATE OF CLIMB", "1000 FT/MIN", US_CLIMB_MARKS, US_CLIMB_ANGLES, 2),
    "Altitude": ("ALTIMETER", "FEET x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "x1000", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("DIR GYRO", "SPERRY", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("TURN & BANK", "AN 5820-1", (), (), 1),
    # 4× Wright R-1820-97 Cyclone Tachometers (0-3500 RPM, -135..+135 deg)
    "Rpm1": ("TACH #1", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
             tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "Rpm2": ("TACH #2", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
             tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "Rpm3": ("TACH #3", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
             tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "Rpm4": ("TACH #4", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
             tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    # 4× GE B-22 Turbosupercharged Manifold Pressure (10-60 inHg, -135..+135 deg)
    "Boost1": ("MAN PRESS #1", "IN. HG", (10, 20, 30, 40, 50, 60),
               tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "Boost2": ("MAN PRESS #2", "IN. HG", (10, 20, 30, 40, 50, 60),
               tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "Boost3": ("MAN PRESS #3", "IN. HG", (10, 20, 30, 40, 50, 60),
               tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "Boost4": ("MAN PRESS #4", "IN. HG", (10, 20, 30, 40, 50, 60),
               tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    # 4× Cylinder Head Temp (0-300 C, -135..+135 deg)
    "Coolant1": ("CYL HEAD #1", "°C", (0, 50, 100, 150, 200, 250, 300),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "Coolant2": ("CYL HEAD #2", "°C", (0, 50, 100, 150, 200, 250, 300),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "Coolant3": ("CYL HEAD #3", "°C", (0, 50, 100, 150, 200, 250, 300),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "Coolant4": ("CYL HEAD #4", "°C", (0, 50, 100, 150, 200, 250, 300),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    # 4× Oil Temp (0-120 C, -135..+135 deg)
    "OilTemp1": ("OIL TEMP #1", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTemp2": ("OIL TEMP #2", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTemp3": ("OIL TEMP #3", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTemp4": ("OIL TEMP #4", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    # Systems & auxiliary instruments (AN 01-20EF-1 Fig. 20 / Fig. 20 co-pilot auxiliary panel)
    "ACVoltmeter": ("A.C. VOLTMETER", "VOLTS", (0, 30, 60, 90, 120, 150),
                    (-135, -81, -27, 27, 81, 135), 5),
    "OilPress": ("OIL PRESS", "P.S.I.", (0, 50, 100, 150, 200),
                 (-135, -67.5, 0, 67.5, 135), 5),
    "FuelPress": ("FUEL PRESS", "P.S.I.", (0, 5, 10, 15, 20, 25),
                  (-135, -81, -27, 27, 81, 135), 5),
    "OxygenPress": ("OXYGEN PRESS", "P.S.I.", (0, 100, 200, 300, 400, 500),
                    (-135, -81, -27, 27, 81, 135), 5),
    "OxygenFlow": ("OXYGEN FLOW", "BLINKER", (), (), 1),
    "FlapPos": ("WING FLAPS", "UP / DOWN", ("UP", "1/4", "1/2", "3/4", "DOWN"),
                (-135, -67.5, 0, 67.5, 135), 5),
    "FuelQty": ("FUEL TOTAL", "U.S. GAL", (0, 700, 1400, 2100, 2800),
                (-135, -67.5, 0, 67.5, 135), 4),
    "Suction": ("SUCTION", "IN. HG", (0, 2, 4, 6, 8, 10),
                tuple(-135 + 270 * i / 5 for i in range(6)), 4),
    "Hydraulic": ("HYD OIL PRESS", "P.S.I.", (0, 300, 600, 900, 1200),
                  (-135, -67.5, 0, 67.5, 135), 4),
    "PitchTrim": ("ELEV TRIM", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AIL TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUD TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "RadioCompass": ("RADIO COMP", "DEG", ("0", 3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33),
                     tuple(range(0, 360, 30)), 3),
    "PilotDirector": ("DIRECTOR", "L / R", (20, 10, 0, 10, 20), (-50, -25, 0, 25, 50), 2),
    "DeIcePress": ("DE-ICE", "P.S.I.", (0, 5, 10, 15, 20), (-135, -67.5, 0, 67.5, 135), 5),
    "CarbAirTemp": ("CARB AIR", "°C", (-30, -10, 10, 30, 50), (-135, -67.5, 0, 67.5, 135), 4),
}

_RPM_ARCS = [(-12, 42, (58, 152, 68)), (42, 58, (218, 172, 42)), (58, 135, (202, 46, 36))]
_MAP_ARCS = [(-59, 16, (58, 152, 68)), (16, 59, (218, 172, 42)), (59, 135, (202, 46, 36))]
_CHT_ARCS = [(-27, 74, (58, 152, 68)), (74, 99, (218, 172, 42)), (99, 135, (202, 46, 36))]
_OIL_ARCS = [(-45, 56, (58, 152, 68)), (56, 79, (218, 172, 42)), (79, 135, (202, 46, 36))]

B17_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # Airspeed 0-350 mph: green 105-200 (-58..+21), yellow 200-250 (+21..+62), red 250-350 (+62..+144)
    "Airspeed": [(-58, 21, (58, 152, 68)), (21, 62, (218, 172, 42)), (62, 144, (202, 46, 36))],
    "Rpm1": _RPM_ARCS, "Rpm2": _RPM_ARCS, "Rpm3": _RPM_ARCS, "Rpm4": _RPM_ARCS,
    "Boost1": _MAP_ARCS, "Boost2": _MAP_ARCS, "Boost3": _MAP_ARCS, "Boost4": _MAP_ARCS,
    "Coolant1": _CHT_ARCS, "Coolant2": _CHT_ARCS, "Coolant3": _CHT_ARCS, "Coolant4": _CHT_ARCS,
    "OilTemp1": _OIL_ARCS, "OilTemp2": _OIL_ARCS, "OilTemp3": _OIL_ARCS, "OilTemp4": _OIL_ARCS,
    "ACVoltmeter": [(45, 99, (58, 152, 68))],
    "OilPress": [(-54, 27, (58, 152, 68))],
    "FuelPress": [(-5, 81, (58, 152, 68))],
    "OxygenPress": [(-135, -81, (202, 46, 36))],
    "FuelQty": [(-135, -96, (202, 46, 36))],
    "Suction": [(-34, -20, (58, 152, 68))],
    "Hydraulic": [(-18, 52, (58, 152, 68))],
    "DeIcePress": [(-20, 68, (58, 152, 68))],
    "CarbAirTemp": [(-68, 34, (58, 152, 68)), (34, 135, (218, 172, 42))],
}

USAAF_AN_CODES: dict[str, str] = {
    "Airspeed": "AN 5736-1",
    "Altitude": "AN 5760-4B",
    "Climb": "AN 5825-1",
    "TurnBank": "AN 5820-1",
    "Rpm1": "AN 5530-2", "Rpm2": "AN 5530-2", "Rpm3": "AN 5530-2", "Rpm4": "AN 5530-2",
    "Boost1": "AN 5770-2", "Boost2": "AN 5770-2", "Boost3": "AN 5770-2", "Boost4": "AN 5770-2",
    "Coolant1": "AN 5790-6", "Coolant2": "AN 5790-6", "Coolant3": "AN 5790-6", "Coolant4": "AN 5790-6",
    "OilTemp1": "AN 5795-6", "OilTemp2": "AN 5795-6", "OilTemp3": "AN 5795-6", "OilTemp4": "AN 5795-6",
    "FuelQty": "AN 5772-4",
    "Suction": "AN 5771-1",
    "Hydraulic": "AN 5771-4",
}

# Authentic Boeing B-17G-30-BO ("Nine-O-Nine", 42-31909, OR-R) etched flight-deck placards
B17_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ('BOEING B-17G-30-BO · 42-31909 "NINE-O-NINE"', "4× R-1820-97 · GE B-22 TURBO · VNE 250 MPH", 8.46, "yellow"),
    "Pedestal": ("BOEING 4-ENG CONTROL STAND", "THROTTLE 1-2-3-4 · B-22 TURBO · MIXTURE", 6.67, "dark"),
    "GearFlap": ("GEAR · WING FLAPS · C-1 AUTOPILOT", "ELEC GEAR/FLAPS · FEATHER 1-4 · TRIM", 5.27, "dark"),
    "GearLamps": ("LANDING GEAR WARNING", "L  ·  UNSAFE  ·  R", 4.36, "dark"),
    "Overhead": ("MAGNETOS 1-4 · STARTER · DE-ICER · BOMB BAY", "PRIME · PITOT · SALVO · BAIL-OUT BELL", 16.25, "red"),
    "Interphone": ("INTERPHONE · FUEL X-FEED · OXYGEN", "CALL · PILOT · BOMB · NAV · TOP TURRET", 3.32, "blue"),
    "Warning": ("WARNING PANEL", "OXYGEN · FUEL · TURBO · GEAR", 4.2, "red"),
    "FuelSelector": ("FUEL TANK SELECTOR", "TANK 1–6 · MAIN / BOMB BAY", 4.2, "dark"),
    "Intercooler": ("INTERCOOLER TEMP FLAPS", "ENG 1 · ENG 2 · ENG 3 · ENG 4", 4.2, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(B17_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(B17_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_b17_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Boeing B-17G 4× R-1820-97 dial & placard atlas."""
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
        "Direction", "Compass", "TurnBank",
        "Rpm1", "Rpm2", "Rpm3", "Rpm4",
        "Boost1", "Boost2", "Boost3", "Boost4",
    }

    for idx, (name, spec) in enumerate(B17_DIALS.items()):
        rng = random.Random(idx * 239 + 1717)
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
            ink = (236, 240, 200)
            muted = (172, 176, 148)
        else:
            ink = (228, 228, 212)
            muted = (164, 166, 152)

        label, unit, marks, angles, divisions = spec
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 52), width=2)

        for a0, a1, col in B17_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                if len(marks) >= 9:
                    fsize, rad_txt = 24, 152
                elif len(marks) >= 8:
                    fsize, rad_txt = 28, 152
                else:
                    fsize = 34 if len(marks) <= 6 else 30
                    rad_txt = 150
                draw.text(dial_pt(angle, rad_txt), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass"}:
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

        if label and name != "TurnBank":
            f_lbl = fonts[22 if len(label) > 11 else (26 if len(label) > 8 else 30)]
            y_lbl = 196 if name in {"PitchTrim", "RollTrim", "YawTrim"} else 186
            draw.text((c, y_lbl), label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name != "TurnBank":
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in USAAF_AN_CODES:
            draw.text((c, 404), USAAF_AN_CODES[name], font=fonts[16], fill=(122, 126, 114), anchor="mm")

        if name == "Horizon":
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

        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(28, 32, 32), outline=muted, width=5)
            for gx_off, glbl in ((-110, "33"), (-55, "N"), (0, "3"), (55, "6"), (110, "E")):
                draw.line((c + gx_off, 198, c + gx_off, 232), fill=ink, width=5)
                draw.text((c + gx_off, 268), glbl, font=fonts[28], fill=ink, anchor="mm")
            for gx_sub in range(-132, 133, 22):
                draw.line((c + gx_sub, 198, c + gx_sub, 214), fill=muted, width=3)
            draw.line((c, 156, c, 196), fill=(228, 178, 52), width=6)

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

        elif name == "OxygenFlow":
            draw.ellipse((c - 58, c - 52, c + 58, c + 64), fill=(20, 24, 20), outline=(84, 96, 86), width=5)
            draw.rectangle((c - 32, c - 14, c + 32, c + 28), fill=(194, 206, 184))
            draw.line((c - 72, c + 6, c - 58, c + 6), fill=muted, width=5)
            draw.line((c + 58, c + 6, c + 72, c + 6), fill=muted, width=5)

        elif name == "RadioCompass":
            draw.ellipse((c - 122, c - 122, c + 122, c + 122), outline=(66, 72, 68), width=3)
            draw.polygon([(c, c - 56), (c + 12, c - 18), (c + 52, c - 4), (c + 12, c + 14),
                          (c + 20, c + 44), (c, c + 32), (c - 20, c + 44), (c - 12, c + 14),
                          (c - 52, c - 4), (c - 12, c - 18)], outline=(144, 154, 142), width=3)
            px1, py1 = dial_pt(14.0, 168)
            px0, py0 = dial_pt(194.0, 56)
            draw.line((px0, py0, px1, py1), fill=(238, 192, 64), width=8)
            draw.ellipse((c - 12, c - 12, c + 12, c + 12), fill=(36, 38, 36), outline=ink, width=3)

        elif name == "PilotDirector":
            draw.rounded_rectangle((c - 110, c - 110, c + 110, c + 110), radius=14,
                                   fill=(22, 26, 24), outline=muted, width=4)
            draw.line((c, c - 90, c, c + 90), fill=(238, 224, 118), width=9)
            draw.text((c - 72, c + 12), "L", font=fonts[28], fill=ink, anchor="mm")
            draw.text((c + 72, c + 12), "R", font=fonts[28], fill=ink, anchor="mm")

        elif name in {"FuelQty", "Suction", "Hydraulic", "ACVoltmeter", "OilPress", "FuelPress", "OxygenPress", "DeIcePress", "CarbAirTemp"}:
            ang_park = {
                "FuelQty": 76.0, "Suction": -26.0, "Hydraulic": 24.0,
                "ACVoltmeter": 72.0, "OilPress": -12.0, "FuelPress": 26.0, "OxygenPress": 96.0,
                "DeIcePress": 22.0, "CarbAirTemp": 18.0,
            }[name]
            px1, py1 = dial_pt(ang_park, 174)
            px0, py0 = dial_pt(ang_park + 180, 36)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip


    for name, (l1, l2, aspect, style) in B17_PLACARDS.items():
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
    """Synthesize 7 seamless 512x512 procedural USAAF B-17G PBR material sets:
    matte black crinkle, ANA 611 Interior Green, Dull Dark Green frame, Zinc Chromate ANA 603,
    brushed 24S-T aluminum, dark pebbled leather, and ribbed vulcanized rubber."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19440225)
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

    # 2. Boeing Cool Bronze-Green Interior Paint (#2a4436)
    grain_x = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    ig_h = 0.28 * grain_x + 0.42 * _tile_noise(64) + 0.30 * _tile_noise(16)
    ig_alb = np.zeros((n, n, 3), dtype=np.uint8)
    ig_alb[..., 0] = np.clip(42 + ig_h * 14, 24, 66)
    ig_alb[..., 1] = np.clip(68 + ig_h * 18, 44, 96)
    ig_alb[..., 2] = np.clip(54 + ig_h * 14, 34, 78)
    ig_nrm = _height_to_normal(ig_h, 1.25)
    ig_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ig_orm[..., 0] = 255
    ig_orm[..., 1] = np.clip(158 + ig_h * 26, 120, 204)
    ig_orm[..., 2] = 34

    # 3. USAAF Dull Dark Green (ANA 606) Boeing greenhouse framing (#2d402f)
    ddg_h = 0.25 * _tile_noise(96) + 0.45 * _tile_noise(28) + 0.30 * _tile_noise(12)
    ddg_alb = np.zeros((n, n, 3), dtype=np.uint8)
    ddg_alb[..., 0] = np.clip(45 + ddg_h * 16, 28, 70)
    ddg_alb[..., 1] = np.clip(64 + ddg_h * 18, 42, 92)
    ddg_alb[..., 2] = np.clip(47 + ddg_h * 14, 30, 70)
    ddg_nrm = _height_to_normal(ddg_h, 1.15)
    ddg_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ddg_orm[..., 0] = 255
    ddg_orm[..., 1] = np.clip(134 + ddg_h * 26, 98, 178)
    ddg_orm[..., 2] = 48

    # 3b. Dark Bronze-Olive Anti-Skid Floor Pan Paint (#2c342a)
    flr_h = 0.48 * _tile_noise(128) + 0.32 * _tile_noise(48) + 0.20 * _tile_noise(16)
    flr_alb = np.zeros((n, n, 3), dtype=np.uint8)
    flr_alb[..., 0] = np.clip(44 + flr_h * 16, 26, 68)
    flr_alb[..., 1] = np.clip(52 + flr_h * 18, 32, 78)
    flr_alb[..., 2] = np.clip(42 + flr_h * 14, 24, 64)
    flr_nrm = _height_to_normal(flr_h, 2.2)
    flr_orm = np.zeros((n, n, 3), dtype=np.uint8)
    flr_orm[..., 0] = 255
    flr_orm[..., 1] = np.clip(208 - flr_h * 22, 168, 240)
    flr_orm[..., 2] = 18

    # 3c. Diamond-Quilted Bronze-Green Acoustic Wall Padding (#2b3e30)
    du = (xx + yy) * (math.tau * 8.0 / n)
    dv = (xx - yy) * (math.tau * 8.0 / n)
    seam = np.exp(-16.0 * (np.sin(du) ** 2)) + np.exp(-16.0 * (np.sin(dv) ** 2))
    puff = np.sqrt(np.clip(np.abs(np.sin(du) * np.sin(dv)), 0.0, 1.0))
    quilt_h = 0.55 * puff - 0.38 * np.clip(seam, 0.0, 1.0) + 0.14 * _tile_noise(48)
    quilt_alb = np.zeros((n, n, 3), dtype=np.uint8)
    quilt_alb[..., 0] = np.clip(42 + quilt_h * 14 - seam * 10, 22, 66)
    quilt_alb[..., 1] = np.clip(62 + quilt_h * 18 - seam * 12, 34, 92)
    quilt_alb[..., 2] = np.clip(48 + quilt_h * 14 - seam * 10, 24, 74)
    quilt_nrm = _height_to_normal(quilt_h, 3.8)
    quilt_orm = np.zeros((n, n, 3), dtype=np.uint8)
    quilt_orm[..., 0] = np.clip(255 - seam * 48, 175, 255)
    quilt_orm[..., 1] = np.clip(218 - puff * 16, 180, 245)
    quilt_orm[..., 2] = 6

    # 4. Zinc Chromate Yellow-Green (ANA 603) structural primer (#9ba236)
    zc_h = 0.35 * _tile_noise(72) + 0.40 * _tile_noise(24) + 0.25 * _tile_noise(10)
    zc_alb = np.zeros((n, n, 3), dtype=np.uint8)
    zc_alb[..., 0] = np.clip(155 + zc_h * 24, 116, 192)
    zc_alb[..., 1] = np.clip(162 + zc_h * 24, 120, 196)
    zc_alb[..., 2] = np.clip(54 + zc_h * 16, 34, 82)
    zc_nrm = _height_to_normal(zc_h, 1.3)
    zc_orm = np.zeros((n, n, 3), dtype=np.uint8)
    zc_orm[..., 0] = 255
    zc_orm[..., 1] = np.clip(152 + zc_h * 26, 114, 194)
    zc_orm[..., 2] = 40

    # 5. Brushed 24S-T Alclad Aluminum (Boeing yoke columns, rudder pedals, pedestal gates)
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    alloy_h = 0.60 * streak + 0.30 * _tile_noise(128) + 0.10 * _tile_noise(24)
    alloy_alb = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_alb[..., 0] = np.clip(170 + alloy_h * 28, 122, 210)
    alloy_alb[..., 1] = np.clip(174 + alloy_h * 28, 126, 214)
    alloy_alb[..., 2] = np.clip(171 + alloy_h * 28, 122, 211)
    alloy_nrm = _height_to_normal(alloy_h, 1.45)
    alloy_orm = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_orm[..., 0] = 255
    alloy_orm[..., 1] = np.clip(80 + alloy_h * 28, 50, 126)
    alloy_orm[..., 2] = 220

    # 6. Dark Pebbled Leather (seat pads, armrests, headrests, glare-shield crash brow, chart case)
    leather_h = 0.55 * _tile_noise(128) + 0.30 * _tile_noise(48) + 0.15 * _tile_noise(16)
    leather_alb = np.zeros((n, n, 3), dtype=np.uint8)
    leather_alb[..., 0] = np.clip(48 + leather_h * 18, 26, 74)
    leather_alb[..., 1] = np.clip(34 + leather_h * 14, 16, 56)
    leather_alb[..., 2] = np.clip(26 + leather_h * 12, 13, 44)
    leather_nrm = _height_to_normal(leather_h, 2.5)
    leather_orm = np.zeros((n, n, 3), dtype=np.uint8)
    leather_orm[..., 0] = 255
    leather_orm[..., 1] = np.clip(182 + leather_h * 28, 142, 224)
    leather_orm[..., 2] = 6

    # 7. Ribbed Vulcanized Dark Rubber (floorboards, heel mats, yoke boots, seals, oxygen hoses)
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
        ("floor", flr_alb, flr_nrm, flr_orm),
        ("quilt", quilt_alb, quilt_nrm, quilt_orm),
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
# Exterior LOD0 BVH & Exact 7x15 Boeing B-17G Greenhouse Grid Extraction
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import b17g_lod0.glb once to extract ExteriorSkin/Glass/Frame BVHs + exact 7x15 greenhouse grid."""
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

    # Reconstruct exact 5x7 B-17G stepped flat-faceted canopy grid (Y = 1.877 .. 3.137)
    mw_g = glass_obj.matrix_world
    uniq: dict[tuple[int, int, int], tuple[float, float, float]] = {}
    for v in glass_obj.data.vertices:
        p = mw_g @ v.co
        if 1.84 <= p.y <= 3.18:
            k = (int(round(p.x * 10000)), int(round(p.y * 10000)), int(round(p.z * 10000)))
            uniq[k] = (float(p.x), float(p.y), float(p.z))

    cols: list[list[tuple[float, float, float]]] = [[] for _ in range(7)]
    for p in uniq.values():
        x = p[0]
        if x < -0.84:
            cols[0].append(p)
        elif x < -0.52:
            cols[1].append(p)
        elif x < -0.10:
            cols[2].append(p)
        elif abs(x) <= 0.10:
            cols[3].append(p)
        elif x <= 0.52:
            cols[4].append(p)
        elif x <= 0.84:
            cols[5].append(p)
        else:
            cols[6].append(p)

    for j, col in enumerate(cols):
        col.sort(key=lambda q: -q[1])
        if len(col) != 5:
            raise RuntimeError(f"Expected 5 rows on B-17G canopy col {j}, got {len(col)}: {col}")

    deck_grid: list[list[tuple[float, float, float]]] = []
    for r in range(5):
        sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * 7
        for j in range(3):
            a, b = cols[j][r], cols[6 - j][r]
            x = 0.5 * (abs(a[0]) + abs(b[0]))
            y = 0.5 * (a[1] + b[1])
            z = 0.5 * (a[2] + b[2])
            sym[j] = (-x, y, z)
            sym[6 - j] = (x, y, z)
        sym[3] = (0.0, cols[3][r][1], cols[3][r][2])
        deck_grid.append(sym)

    return {
        "air_bvh": bvh_for([skin_obj]),
        "glass_bvh": bvh_for([glass_obj]),
        "hull_bvh": bvh_for([skin_obj, glass_obj]),
        "full_bvh": bvh_for([skin_obj, glass_obj, frame_obj]),
        "deck_grid": deck_grid,
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree) -> float:
    """Measure exact outermost exterior half-width of the B-17G fuselage/glazing hull at (y, z)."""
    y_q = max(1.82, min(3.55, y))
    hit2, _, _, _ = hull_bvh.ray_cast(Vector((1.35, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.32)
    if hit2 is not None and 0.04 < abs(hit2.x) < 1.30:
        return abs(hit2.x)
    hit, _, _, _ = hull_bvh.ray_cast(Vector((0.01, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.45)
    if hit is not None and 0.04 < abs(hit.x) < 1.30:
        return abs(hit.x)
    return 1.02


def hull_top_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    """Measure exact exterior roof/windscreen top Z at (x, y)."""
    y_q = max(1.82, min(3.55, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 1.60)), Vector((0.0, 0.0, -1.0)), 2.20)
    if hit is not None and hit.z > -0.30:
        return float(hit.z)
    return 0.50


def canopy_sill_at(y: float, deck_grid: list[list[tuple[float, float, float]]]) -> tuple[float, float]:
    """Interpolate exterior flight-deck lower glazing sill (|x|, z) along deck_grid."""
    pts = [(r[6][1], abs(r[6][0]), r[6][2]) for r in deck_grid]
    if y >= pts[0][0]:
        return pts[0][1], pts[0][2]
    if y <= pts[-1][0]:
        return pts[-1][1], pts[-1][2]
    for (y0, x0, z0), (y1, x1, z1) in zip(pts, pts[1:]):
        if y0 >= y >= y1:
            t = (y0 - y) / max(1e-6, y0 - y1)
            return x0 * (1.0 - t) + x1 * t, z0 * (1.0 - t) + z1 * t
    return 1.000, 0.145


def _clamp_inside_hull(
    x: float,
    y: float,
    z: float,
    hull_bvh: BVHTree,
    margin: float = 0.024,
) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = hull_outer_x(y, z, hull_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Boeing B-17G-30-BO Flying Fortress Cockpit Builder Context
# ---------------------------------------------------------------------------


class FortressShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], tuple[float, float, float] | None]] = []
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        green_alb, green_nrm, green_orm = surface_maps["green"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        floor_alb, floor_nrm, floor_orm = surface_maps["floor"]
        quilt_alb, quilt_nrm, quilt_orm = surface_maps["quilt"]
        zinc_alb, zinc_nrm, zinc_orm = surface_maps["zinc"]
        alloy_alb, alloy_nrm, alloy_orm = surface_maps["alloy"]
        leather_alb, leather_nrm, leather_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names avoid SpitfireCockpit.SetFinishes overrides so Godot preserves
        # our procedural Boeing Bronze Green / Dull Dark Green / anti-skid floor / quilted
        # padding / crinkle / alloy / leather / rubber PBR maps, matching cockpit_geometry.toml globs.
        panel_mat = image_material("B17PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("B17BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        subpanel_mat = image_material("B17SubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        green_mat = image_material("B17InteriorGreenTub", green_alb, green_nrm, uv_scale=2.4, orm_path=green_orm)
        frame_mat = image_material("B17DullGreenFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        floor_mat = image_material("B17AntiSkidFloor", floor_alb, floor_nrm, uv_scale=3.2, orm_path=floor_orm)
        quilt_mat = image_material("B17QuiltedPadding", quilt_alb, quilt_nrm, uv_scale=3.6, orm_path=quilt_orm)
        zinc_mat = image_material("B17ZincChromate", zinc_alb, zinc_nrm, uv_scale=2.8, orm_path=zinc_orm)
        alloy_mat = image_material("B17BrushedAlloy", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm)
        leather_mat = image_material("B17Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("B17Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "subpanel": subpanel_mat,
            "paint": green_mat,
            "frame": frame_mat,
            "floor": floor_mat,
            "quilt": quilt_mat,
            "flange": material("B17FrameFlange", (.040, .056, .036), .44, .24),
            "zinc_chromate": zinc_mat,
            "alloy": alloy_mat,
            "steel": material("B17GunmetalSteel", (.24, .25, .24), .34, .82),
            "armour_steel": material("B17ArmourSteel", (.14, .16, .14), .48, .66),
            "fastener": material("B17Fasteners", (.34, .35, .33), .36, .74),
            "black": material("B17Bakelite", (.020, .019, .018), .36, .03),
            "doorway": material("B17TurretBayDark", (.012, .014, .012), .85, .02),
            "brass": material("B17Brass", (.46, .30, .086), .34, .84),
            "copper": material("B17Copper", (.46, .20, .092), .38, .80),
            "oxide": material("B17OxidePrimer", (.155, .068, .044), .54, .20),
            "red": material("B17Red", (.52, .036, .022), .36, .05),
            "amber": material("B17AmberLamp", (.76, .42, .035), .28, .04),
            "yellow": material("B17Yellow", (.76, .50, .032), .42, .02),
            "green": material("B17GreenLamp", (.065, .240, .088), .28, .04),
            "blue": material("B17TurboBlue", (.048, .152, .360), .38, .08),
            "oxygen_blue": material("B17OxygenBlue", (.048, .095, .148), .44, .18),
            "leather": leather_mat,
            "webbing": material("B17Webbing", (.25, .26, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("B17Needle", (.88, .86, .66), .48, .04),
            "armour_edge": material("B17ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("B17DialAtlas", atlas_path, roughness=.64, metallic=.04),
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
        spec = B17_PLACARDS.get(slot_key)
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

    def needle(self, name: str, xyz, r: float, width: float = .0014):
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
                self.screw((x + dx * r, y - .004, z + dz * r), .0018)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .79 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .012, z + r * .68), (.0022, .003, .009), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .88 * r)
            self.disk("Pointer boss", (x, y - .012, z), .0032, .0022, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "B17DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "B17DialAtlas") -> None:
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
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "ArmourEdge", "ReflectorPane", "QuarterPanes")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                ox = hull_outer_x(p.y, p.z, hull_bvh)
                tz = hull_top_z(p.x, p.y, hull_bvh)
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
        _, _, _, dist = full_bvh.find_nearest(eye_v)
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
        print(f"B-17G Flying Fortress cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Watertight ANA 611 / Zinc Chromate B-17G Flight-Deck Tub, Aft Top-Turret
# Entry Bulkhead & Step, Armoured Side-by-Side Seats, Dual Boeing Open-Top
# Spectacle Control Yokes & Cast Boeing Rudder Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: FortressShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    deck_grid = ext["deck_grid"]

    # 1. Watertight curved Boeing Bronze-Green flight-deck tub (Y = 1.915 .. 2.892, overlapping firewall)
    ys = [AFT_BULKHEAD_Y + i * (2.892 - AFT_BULKHEAD_Y) / 24 for i in range(25)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        _, sill_z = canopy_sill_at(y, deck_grid)
        z_hi = sill_z - 0.014
        z_levels = [
            FLOOR_Z - 0.022,
            FLOOR_Z + 0.075,
            -0.230,
            -0.120,
            min(-0.020, z_hi - 0.035),
            z_hi,
        ]
        inset = 0.032
        pts = [(0.0, y, FLOOR_Z - 0.028)]
        for z in z_levels:
            ox = hull_outer_x(y, z, hull_bvh)
            x_lim = max(0.55, ox - inset)
            z_c = min(z, hull_top_z(x_lim, y, hull_bvh) - 0.018)
            x_c = min(x_lim, hull_outer_x(y, z_c, hull_bvh) - inset)
            pts.append(_clamp_inside_hull(x_c, y, z_c, hull_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Flight deck cockpit tub shell", rings, "paint", thickness=0.006, smooth=True)

    # 2. Forward Nose Firewall Bulkhead (Y = 2.884, cleanly BEHIND main panel backing 2.860..2.882,
    #    spanning full hull interior width wall-to-wall and down to the tub bottom so zero terrain shows!)
    fwd_y = 2.884
    _, fwd_sill_z = canopy_sill_at(fwd_y, deck_grid)
    fwd_zs = (FLOOR_Z - 0.032, -0.340, -0.220, -0.100, 0.020, min(fwd_sill_z - 0.010, 0.135))
    fwd_sb = []
    for fz in fwd_zs:
        ox_f = min(hull_outer_x(fwd_y, fz, hull_bvh), hull_outer_x(fwd_y + 0.014, fz, hull_bvh)) - 0.032
        while ox_f > 0.30 and hull_top_z(ox_f, fwd_y + 0.014, hull_bvh) < fz + 0.020:
            ox_f -= 0.015
        fwd_sb.append((max(0.25, ox_f), fz))
    z_top_mid = min(fwd_sill_z - 0.008, hull_top_z(0.0, fwd_y + 0.014, hull_bvh) - 0.020, 0.155)
    fwd_poly = (
        [(-fwd_sb[0][0], fwd_sb[0][1])]
        + list(fwd_sb)
        + [(0.0, z_top_mid)]
        + [(-x, z) for x, z in reversed(fwd_sb[1:])]
    )
    c.plate("Forward nose firewall bulkhead", fwd_poly, fwd_y, .012, "frame", .003)

    # 3. Aft Flight-Deck Bulkhead & Sperry Top-Turret Entry Framing (Y = AFT_BULKHEAD_Y = 1.875)
    # Strictly inside [2.62..4.35] flight-deck envelope (Y >= 1.875 -> s <= 4.322)
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.016, -0.20, 0.02, 0.22, 0.38, 0.50, 0.585, 0.610)
    aft_sb = [(max(0.20, hull_outer_x(y_aft, z, hull_bvh) - 0.032), z) for z in aft_zs]
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft top-turret bulkhead", lip_aft, y_aft, .024, "paint", .004)
    # Centerline companionway entry step & framing toward the Sperry dorsal turret / engineer stand
    c.box("Top-turret doorway frame", (0.0, y_aft + .028, 0.110), (.440, .024, .960), "zinc_chromate", .006)
    c.box("Top-turret doorway recess", (0.0, y_aft + .038, 0.110), (.384, .012, .900), "doorway", .003)
    # Curved Sperry upper turret ring header arch inside companionway top
    arch_pts = [(0.190 * math.cos(math.pi * k / 12), y_aft + .046,
                 0.460 + 0.082 * math.sin(math.pi * k / 12)) for k in range(13)]
    c.tube("Top-turret ring header arch", arch_pts, .018, "frame", 3)
    # Anti-slip aluminum engineer entry step & vertical steel hand-holds flanking top-turret entry
    c.box("Top-turret entry step", (0.0, y_aft + .082, FLOOR_Z + 0.068), (.360, .110, .120), "frame", .005)
    c.box("Top-turret step tread", (0.0, y_aft + .082, FLOOR_Z + 0.132), (.340, .096, .010), "alloy", .002)
    for j in range(4):
        c.box("Top-turret tread rib", (0.0, y_aft + .048 + j * .022, FLOOR_Z + 0.139),
              (.316, .007, .005), "rubber", .001)
    for side in (-1, 1):
        c.rod(f"Top-turret grab bar {'R' if side > 0 else 'L'}",
              (side * 0.224, y_aft + .056, -0.140), (side * 0.224, y_aft + .056, 0.340), .010, "steel", 12)
        for gz in (-0.140, 0.340):
            c.box(f"Grab bar bracket {'R' if side > 0 else 'L'}",
                  (side * 0.224, y_aft + .040, gz), (.024, .036, .022), "frame", .003)
    # Vertical Zinc Chromate bulkhead stiffeners (clamped inside fuselage envelope)
    for bx in (-0.70, -0.52, -0.32, 0.32, 0.52, 0.70):
        z_max_s = min(0.48, hull_top_z(bx, y_aft + 0.03, hull_bvh) - 0.055)
        h_s = max(0.24, z_max_s - (FLOOR_Z + 0.02))
        zc_s = FLOOR_Z + 0.02 + 0.5 * h_s
        ox_top = hull_outer_x(y_aft + 0.03, z_max_s, hull_bvh) - 0.038
        if abs(bx) + 0.014 < ox_top:
            c.box("Aft bulkhead stiffener", (bx, y_aft + .028, zc_s), (.022, .018, h_s), "zinc_chromate", .002)

    # 4. Forward Anti-Glare Coaming Deck (Y = PANEL_Y .. Row 0 V-windscreen foot, clipped to brow_x_out = ±0.680 -> ZERO port/stbd spike!)
    cowl_rings = []
    n_cx = 15
    for iy in range(6):
        t = iy / 5.0
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x_brow = u * 0.680
            y_brow = PANEL_Y + 0.002
            z_brow = 0.194 - 0.050 * (u * u)
            # Interpolate exact Row 0 V-windscreen Y/Z at lateral u out to A-pillar feet (±0.780)
            x_foot = u * 0.780
            abs_u = abs(u)
            y_foot = (3.137 * (1.0 - abs_u) + 2.957 * abs_u) - 0.012
            z_foot = (0.205 * (1.0 - abs_u) + 0.165 * abs_u) - 0.008
            x = x_brow * (1.0 - t) + x_foot * t
            cy = y_brow * (1.0 - t) + y_foot * t
            z_target = z_brow * (1.0 - t) + z_foot * t
            tz = hull_top_z(x, cy, hull_bvh)
            z_p = min(z_target, tz - 0.016)
            row.append(_clamp_inside_hull(x, cy, z_p, hull_bvh, margin=0.024))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)

    # 5. Sidewall Structural Zinc Chromate Ring Formers, Longerons, Diamond-Quilted Walls & Conduits
    for side in (-1, 1):
        for yf in (1.98, 2.22, 2.46, 2.70):
            _, z_sill = canopy_sill_at(yf, deck_grid)
            z_hi = z_sill - 0.036
            rib_pts = []
            for z in (FLOOR_Z + 0.02, -0.24, -0.10, z_hi):
                if z > z_hi + 0.001:
                    continue
                ox = hull_outer_x(yf, z, hull_bvh)
                rib_pts.append(_clamp_inside_hull(side * max(0.70, ox - 0.032), yf, z, hull_bvh, margin=0.030))
            c.tube("Fuselage ring former", rib_pts, .0095, "frame", 3)
            for px, _, pz in rib_pts[1:]:
                c.rivet("Former rivet", (px - side * .008, yf, pz), (-side, 0, .12), .0024, "fastener")

        for z_str in (-0.04, -0.16, -0.28):
            str_pts = []
            for yf in (1.95, 2.20, 2.44, 2.68, 2.86):
                _, z_sill = canopy_sill_at(yf, deck_grid)
                zc = min(z_str, z_sill - 0.026)
                ox = hull_outer_x(yf, zc, hull_bvh)
                str_pts.append(_clamp_inside_hull(side * max(0.65, ox - 0.031), yf, zc, hull_bvh, margin=0.028))
            c.tube("Fuselage sidewall longeron", str_pts, .0068, "frame", 3)

        # Diamond-quilted Boeing Bronze-Green acoustic sidewall padding (Y = 1.94 .. 2.84, Z = -0.26 .. +0.115)
        q_ys = (1.94, 2.16, 2.38, 2.60, 2.83)
        q_zs = (-0.260, -0.140, -0.015, 0.112)
        q_rings = []
        for qy in q_ys:
            _, z_sill = canopy_sill_at(qy, deck_grid)
            ring = []
            for qz in q_zs:
                zc = min(qz, z_sill - 0.020)
                ox = hull_outer_x(qy, zc, hull_bvh)
                ring.append(_clamp_inside_hull(side * (ox - 0.036), qy, zc, hull_bvh, margin=0.032))
            q_rings.append(ring if side > 0 else list(reversed(ring)))
        c.skin(f"{'Starboard' if side > 0 else 'Port'} quilted acoustic wall", q_rings, "quilt", thickness=0.008, smooth=True)

        # Hydraulic, turbo-control & oxygen conduit runs along lower sidewall + clamp saddles
        for j, mkey in enumerate(("rubber", "copper", "oxygen_blue" if side > 0 else "yellow")):
            pts = []
            zc = -0.310 + j * 0.022
            for yf in (1.96, 2.20, 2.44, 2.68, 2.86):
                ox = hull_outer_x(yf, zc, hull_bvh)
                pts.append(_clamp_inside_hull(side * (ox - 0.032), yf, zc, hull_bvh, margin=0.030))
            c.tube("Sidewall hydraulic conduit", pts, .0050, mkey, 2)
        for yf in (2.14, 2.48, 2.76):
            ox = hull_outer_x(yf, -0.288, hull_bvh)
            c.box("Conduit clamp saddle", (side * (ox - 0.032), yf, -0.288), (.018, .016, .068), "steel", .002)

    # 6. Stiffened Dark Bronze-Olive Anti-Skid Flight-Deck Floorboards (FLOOR_Z = -0.390)
    floor_rings = []
    n_fy, n_fx = 16, 15
    for iy in range(n_fy):
        yf = AFT_BULKHEAD_Y + 0.01 + (2.888 - AFT_BULKHEAD_Y - 0.01) * iy / (n_fy - 1)
        ox = hull_outer_x(yf, FLOOR_Z, hull_bvh)
        w = max(0.84, ox - 0.034)
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.004 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("Anti-skid flight-deck floor", floor_rings, "floor", thickness=0.014, smooth=False)
    for x_rib in (-0.78, -0.52, -0.22, 0.22, 0.52, 0.78):
        c.box("Floor stiffener channel", (x_rib, 2.40, FLOOR_Z + .006), (.024, .92, .016), "frame", 0.0)

    # Ribbed Vulcanized Rubber Floorboards & Heel Mats under BOTH Pilot & Co-Pilot Rudder Pedals
    c.box("Center aisle rubber mat", (0.0, 2.18, FLOOR_Z + .011), (.360, .480, .008), "rubber", .002)
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.box(f"{sfx} rubber heel mat", (sx_seat, 2.68, FLOOR_Z + .012), (.380, .420, .008), "rubber", .002)
        for j in range(11):
            c.box(f"{sfx} heel mat rib", (sx_seat, 2.50 + j * .036, FLOOR_Z + .018),
                  (.352, .010, .006), "rubber", .0015)

    # 7. Armoured Side-by-Side USAAF Boeing B-17G Pilot & Co-Pilot Seats
    _build_fortress_seat(c, PILOT_X, 2.135, FLOOR_Z, 0.420, 0.545, "Pilot")
    _build_fortress_seat(c, COPILOT_X, 2.135, FLOOR_Z, 0.420, 0.545, "Copilot")

    # 8. Dual Cast-Aluminum Boeing Rudder Pedals & Hydraulic Toe-Brake Linkages (Y = 2.76..2.84)
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.rod(f"{sfx} rudder torque tube", (sx_seat - 0.175, 2.84, FLOOR_Z + 0.015),
              (sx_seat + 0.175, 2.84, FLOOR_Z + 0.015), .012, "steel", 12)
        for s in (-1, 1):
            px = sx_seat + s * 0.125
            c.box(f"{sfx} torque pillow block {'R' if s > 0 else 'L'}",
                  (sx_seat + s * 0.165, 2.84, FLOOR_Z + 0.014), (.024, .036, .030), "frame", .003)
            p_before = set(c.group.objects)
            c.rod(f"{sfx} rudder pedal tube", (px, 2.84, FLOOR_Z + 0.015),
                  (px, 2.755, FLOOR_Z + 0.148), .011, "steel", 14)
            c.rod(f"{sfx} toe brake cylinder", (px + s * 0.025, 2.84, FLOOR_Z + 0.016),
                  (px + s * 0.025, 2.748, FLOOR_Z + 0.160), .012, "brass", 14)
            c.rod(f"{sfx} toe brake pushrod", (px + s * 0.025, 2.748, FLOOR_Z + 0.160),
                  (px + s * 0.012, 2.742, FLOOR_Z + 0.214), .0055, "alloy", 10)
            c.plate(f"{sfx} cast Boeing rudder pedal", [
                (px - 0.048, FLOOR_Z + 0.100), (px + 0.048, FLOOR_Z + 0.100),
                (px + 0.052, FLOOR_Z + 0.145), (px + 0.042, FLOOR_Z + 0.236),
                (px - 0.042, FLOOR_Z + 0.236), (px - 0.052, FLOOR_Z + 0.145),
            ], 2.742, .016, "alloy", .004)
            for i in range(5):
                c.box(f"{sfx} pedal tread rib", (px, 2.739, FLOOR_Z + 0.118 + i * .022),
                      (.076, .012, .005), "frame", .0015)
            if sfx == "Pilot":
                node_nm = "RudderPedalLeft" if s < 0 else "RudderPedalRight"
                c.animated_specs.append((node_nm, [o for o in c.group.objects if o not in p_before],
                                         (px, 2.84, FLOOR_Z + 0.015), None))

    # 9. Dual Thick Boeing Control Columns (`r = 0.042 m` + Tall Canvas Boots + Open-Top Spectacle Yokes)
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        _build_boeing_yoke(c, sx_seat, 2.660, FLOOR_Z, sfx)


def _build_fortress_seat(
    c: FortressShowcaseCockpit,
    x: float,
    y: float,
    floor: float,
    width: float,
    back_height: float,
    sfx: str,
) -> None:
    """Armoured B-17G flight-deck seat with steel armour backplate, leather cushions, armrests & harness."""
    for s in (-1, 1):
        xx = x + s * width * 0.31
        c.box(f"{sfx} seat rail", (xx, y, floor + 0.018), (.036, .44, .034), "steel", .004)
        c.box(f"{sfx} seat pedestal", (xx, y - 0.026, floor + 0.072), (.046, .25, .104), "frame", .007)
    c.box(f"{sfx} seat pan", (x, y, floor + 0.136), (width, .345, .052), "paint", .016)
    c.box(f"{sfx} seat cushion", (x, y + 0.010, floor + 0.172), (width * 0.88, .300, .042),
          "leather", .016, smooth=True)
    for s in (-1, 1):
        c.box(f"{sfx} seat bolster", (x + s * width * 0.44, y - 0.005, floor + 0.188),
              (.036, .305, .088), "frame", .012)
        c.box(f"{sfx} seat armrest", (x + s * width * 0.45, y - 0.005, floor + 0.312),
              (.050, .255, .038), "leather", .012, smooth=True)
        c.box(f"{sfx} armrest bracket", (x + s * width * 0.445, y - 0.005, floor + 0.254),
              (.028, .210, .088), "frame", .004)
    # Heavy 3/8-inch B-17G flak armour steel seatback plate + bolted side wing shields
    c.box(f"{sfx} armoured seatback", (x, y - 0.162, floor + 0.155 + back_height * 0.5),
          (width + 0.020, .024, back_height + 0.045), "armour_steel", .008, (0.11, 0, 0))
    c.box(f"{sfx} seat frame back", (x, y - 0.144, floor + 0.152 + back_height * 0.5),
          (width, .032, back_height), "paint", .012, (0.11, 0, 0))
    c.box(f"{sfx} seat back pad", (x, y - 0.118, floor + 0.162 + back_height * 0.5),
          (width * 0.86, .042, back_height * 0.86), "leather", .018, (0.11, 0, 0), smooth=True)
    # Armoured headrest plate + dark pebbled leather pad
    c.box(f"{sfx} headrest armour", (x, y - 0.168, floor + 0.178 + back_height),
          (.220, .016, .128), "armour_steel", .005)
    c.box(f"{sfx} seat headrest", (x, y - 0.146, floor + 0.178 + back_height),
          (.184, .048, .106), "leather", .020, smooth=True)
    for s in (-1, 1):
        c.rod(f"{sfx} headrest post", (x + s * 0.058, y - 0.160, floor + 0.128 + back_height),
              (x + s * 0.058, y - 0.154, floor + 0.184 + back_height), .008, "steel", 10)
    # 4-point olive USAAF webbing shoulder & lap harness + quick-release steel buckle
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin(f"{sfx} shoulder harness", [[(u - .021, yy, zz), (u + .021, yy, zz)] for yy, zz in (
            (y - 0.156, floor + 0.148 + back_height),
            (y - 0.112, floor + 0.144 + back_height),
            (y - 0.100, floor + 0.142 + back_height * 0.68),
            (y - 0.090, floor + 0.140 + back_height * 0.36),
            (y + 0.036, floor + 0.196),
            (y + 0.106, floor + 0.196),
        )], "webbing", .003)
        c.box(f"{sfx} harness adjuster", (u, y - 0.092, floor + 0.140 + back_height * 0.36),
              (.046, .034, .026), "steel", 0.0)
    c.skin(f"{sfx} lap harness", [[(xx, y - 0.014, zz), (xx, y + 0.028, zz)] for xx, zz in (
        (x - width * 0.46, floor + 0.144),
        (x - width * 0.38, floor + 0.194),
        (x + width * 0.38, floor + 0.194),
        (x + width * 0.46, floor + 0.144),
    )], "webbing", .003)
    c.disk(f"{sfx} harness buckle", (x, y + 0.010, floor + 0.196), .026, .016, "steel", 20, (0, 0, 1))


def _build_boeing_yoke(
    c: FortressShowcaseCockpit,
    yx: float,
    yy: float,
    floor: float,
    sfx: str,
) -> None:
    """Iconic Boeing B-17G Flying Fortress thick green column (`r = 0.042 m`), tall canvas boot & spectacle yoke."""
    c.box(f"{sfx} yoke gimbal", (yx, yy, floor + 0.052), (.148, .148, .084), "frame", .010)
    c.disk(f"{sfx} yoke boot collar", (yx, yy, floor + 0.096), .066, .016, "steel", 22, (0, 0, 1))
    n_rad, n_rings = 22, 13
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = floor + 0.098 + 0.118 * t
        cy_r = yy - 0.008 * t
        base_r = 0.064 * (1.0 - t) ** 0.72 + 0.044 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0040 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.042, base_r + pleat)
        boot_rings.append([(yx + rr * math.cos(math.tau * j / n_rad),
                            cy_r + rr * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.skin(f"{sfx} yoke bellows boot", [r + [r[0]] for r in boot_rings], "webbing", thickness=0.004, smooth=True)
    # Brass canvas-boot front zipper seam
    c.rod(f"{sfx} boot zipper seam", (yx, yy - 0.058, floor + 0.104),
          (yx, yy - 0.050, floor + 0.212), .0038, "brass", 10)

    y_before = set(c.group.objects)
    hub_y = yy - 0.056
    hub_z = 0.032
    # Thick r=0.042 m Boeing Bronze-Green control column rising out of canvas boot to +0.032 m yoke hub
    c.tube(f"{sfx} control column", [
        (yx, yy - 0.004, floor + 0.165),
        (yx, yy - 0.022, -0.145),
        (yx, yy - 0.044, -0.045),
        (yx, hub_y, hub_z),
    ], .042, "paint", 4)
    c.disk(f"{sfx} yoke hub collar", (yx, hub_y + 0.012, hub_z - 0.010), .045, .016, "frame", 22, (0, 1, 0))
    # Cast Boeing central yoke boss + black Bakelite hub cap + brass Boeing wing crest bezel
    c.disk(f"{sfx} yoke hub", (yx, hub_y, hub_z), .042, .056, "frame", 24, (0, 1, 0))
    c.disk(f"{sfx} yoke center cap", (yx, hub_y - 0.030, hub_z), .029, .008, "black", 22, (0, 1, 0))
    c.disk(f"{sfx} yoke brass crest", (yx, hub_y - 0.035, hub_z), .018, .004, "brass", 18, (0, 1, 0))

    # Signature Boeing B-17G Open-Top Spectacle / Half-Wheel Yoke Rim
    r_wheel = 0.158
    spec_pts = []
    for k in range(17):
        ang = math.radians(150.0 + k * 240.0 / 16.0)
        px = yx + r_wheel * math.cos(ang)
        pz = hub_z + 0.016 + (r_wheel * 0.76) * math.sin(ang)
        spec_pts.append((px, hub_y - 0.012, pz))
    c.tube(f"{sfx} Boeing spectacle yoke rim", spec_pts, .0145, "black", 4)
    c.rod(f"{sfx} yoke crossbar", (yx - r_wheel * 0.94, hub_y - 0.008, hub_z + 0.004),
          (yx + r_wheel * 0.94, hub_y - 0.008, hub_z + 0.004), .0115, "frame", 14)
    c.rod(f"{sfx} yoke lower spoke", (yx, hub_y - 0.008, hub_z + 0.005),
          (yx, hub_y - 0.012, hub_z + 0.008 - r_wheel * 0.76), .0120, "frame", 14)
    for side in (-1, 1):
        grip_pts = spec_pts[:4] if side < 0 else spec_pts[-4:]
        c.tube(f"{sfx} yoke rubber grip", grip_pts, .0180, "rubber", 4)
        tip = spec_pts[0] if side < 0 else spec_pts[-1]
        c.disk(f"{sfx} yoke horn cap", (tip[0], tip[1], tip[2] + 0.006), .0155, .010, "black", 16, (0, 0, 1))
    ptt_tip = spec_pts[0] if yx < 0 else spec_pts[-1]
    c.disk(f"{sfx} intercom PTT button", (ptt_tip[0], ptt_tip[1] - 0.004, ptt_tip[2] + 0.012),
           .0075, .010, "red", 16, (0, 0, 1))
    # Coiled intercom cord spiraling down column (anchored cleanly inside gimbal & column)
    c.tube(f"{sfx} yoke intercom cord", [
        (yx + 0.036, hub_y + 0.012, hub_z - 0.020),
        (yx + 0.044, yy - 0.028, -0.095),
        (yx + 0.046, yy - 0.012, -0.195),
        (yx + 0.044, yy, floor + 0.165),
    ], .0038, "rubber", 3)
    if sfx == "Pilot":
        c.animated_specs.append(("ControlColumn", [o for o in c.group.objects if o not in y_before],
                                 (yx, yy - 0.004, floor + 0.165), None))


# ---------------------------------------------------------------------------
# Stepped Multi-Pane B-17G Flat V-Windscreens (`ArmourPane`, `ArmourEdge`),
# Flat Side Windows (`QuarterPanes`), Overhead Eyebrows (`HoodPane`),
# Solid Bronze-Green Interior Roof Liner & Slim U-Channel Framing (`Inner *`)
# ---------------------------------------------------------------------------


def build_canopy(c: FortressShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    glass_bvh = ext["glass_bvh"]
    grid_ext = ext["deck_grid"]
    # grid_ext: 5 rows x 7 cols (j=0 port sill, 1 port corner, 2 mid/eyebrow, 3 V-spine, 4 mid/eyebrow, 5 stbd corner, 6 stbd sill)
    # Inset every vertex 4.5 mm toward cabin interior (0, y, 0.08) so glazing & frames
    # hug ExteriorGlass within ~4.5 mm (<< 10 mm glazing_fit gate) with zero penetration.
    grid: list[list[tuple[float, float, float]]] = []
    for row in grid_ext:
        in_row = []
        for p in row:
            v = Vector(p)
            ctr = Vector((0.0, v.y, 0.08))
            rad = v - ctr
            if rad.length > 0.02:
                v = ctr + rad * ((rad.length - 0.0045) / rad.length)
            in_row.append(tuple(v))
        grid.append(in_row)

    ws_top_idx = 1  # Row 1: flat V-windscreen top header arch (Y = 2.757 center -> 2.617 corners)
    n_cols = 7

    # 1. Stepped Flat-Faceted B-17G V-Windscreens (`ArmourPane`, rows 0..1, cols j=1..5)
    j_lo, j_hi = 1, 5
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

    # Laminated green windshield glass edge (`ArmourEdge`) along V-windscreen perimeter
    edge_loop = (
        [Vector(grid[0][j]) for j in range(j_lo, j_hi + 1)]
        + [Vector(grid[1][j]) for j in range(j_hi, j_lo - 1, -1)]
    )
    e_ctr = Vector((0.0, 2.78, 0.24))
    edge_inner = [p + (e_ctr - p).normalized() * 0.015 for p in edge_loop]
    ne = len(edge_loop)
    c.live.append(c.mesh(
        "ArmourEdge",
        [tuple(p) for p in edge_loop] + [tuple(p) for p in edge_inner],
        [(i, (i + 1) % ne, (i + 1) % ne + ne, i + ne) for i in range(ne)],
        "armour_edge",
        smooth=False,
    ))

    # 2. Flat Port & Starboard Cockpit Side Windows (`QuarterPanes`, j=0..1 and j=5..6)
    qp_verts = [grid[r][j] for r in range(len(grid)) for j in (0, 1, 5, 6)]
    qp_faces = []
    for r in range(len(grid) - 1):
        base = r * 4
        nxt = (r + 1) * 4
        qp_faces.append((base + 0, base + 1, nxt + 1, nxt + 0))  # Port side window
        qp_faces.append((base + 2, base + 3, nxt + 3, nxt + 2))  # Starboard side window
    c.live.append(c.mesh("QuarterPanes", qp_verts, qp_faces, "glass", smooth=False))

    # 3. Overhead Eyebrow & Roof Glazing (`HoodPane`, rows 1..4, cols j=1..5)
    hood_verts = [grid[r][j] for r in range(ws_top_idx, len(grid)) for j in range(j_lo, j_hi + 1)]
    hood_faces = []
    for rr in range(len(grid) - 1 - ws_top_idx):
        for k in range(w_cols - 1):
            a = rr * w_cols + k
            b = a + 1
            d = (rr + 1) * w_cols + k
            e = d + 1
            hood_faces.append((a, b, e, d))
    c.live.append(c.mesh("HoodPane", hood_verts, hood_faces, "glass", smooth=False))

    # 3b. Solid Painted Boeing Bronze-Green Interior Roof Deck Liner leaving twin overhead eyebrow windows!
    def _liner_pt(p):
        y_c = max(AFT_BULKHEAD_Y + 0.004, p[1])
        z_c = min(p[2] - 0.014, hull_top_z(p[0], y_c, hull_bvh) - 0.016)
        x_lim = hull_outer_x(y_c, z_c, hull_bvh) - 0.028
        x_c = math.copysign(min(abs(p[0]), max(0.0, x_lim)), p[0]) if abs(p[0]) > 1e-6 else 0.0
        return (x_c, y_c, z_c)

    spine_liner = [[_liner_pt(grid[r][j]) for j in (2, 3, 4)] for r in (1, 2, 3, 4)]
    c.skin("Interior roof spine liner", spine_liner, "paint", thickness=0.008, smooth=False)
    aft_liner = [[_liner_pt(grid[r][j]) for j in range(1, 6)] for r in (2, 3, 4)]
    c.skin("Interior roof aft liner", aft_liner, "paint", thickness=0.008, smooth=False)

    # 4. Authentic Boeing B-17G Stepped Interior Framing (`Inner *`)
    # Compact U-channel: width 21 mm <= 45 mm, depth 18 mm <= 35 mm, hugs glass ~4.5 mm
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

    # 4a. Transverse bows along rows 0, 1, 2, 4 (split cleanly per facet so PCA section depth <= 22 mm!)
    # Row 1 (Inner WindscreenArch) spans ONLY j=1..5 (windscreen top header) — NO bogus SideL/SideR legs
    # dropping down behind the single A-pillar across the front side window!
    for r_idx, b_name, prof in (
        (0, "Inner WindscreenFoot", light_prof),
        (1, "Inner WindscreenArch", bow_prof),
        (2, "Inner EyebrowAftBow", bow_prof),
        (4, "Inner AftGreenhouseBow", bow_prof),
    ):
        cy = grid[r_idx][3][1]
        ctr = Vector((0.0, cy - 0.04, 0.08))
        segs = (("PaneL", 1, 3), ("PaneR", 3, 5)) if r_idx == 1 else (
            ("SideL", 0, 1), ("PaneL", 1, 3), ("PaneR", 3, 5), ("SideR", 5, 6)
        )
        for seg_sfx, j0, j1 in segs:
            seg_pts = _subdivide_poly(grid[r_idx][j0:j1 + 1], step=0.065)
            c.swept_section(f"{b_name}{seg_sfx}", seg_pts, prof, lambda p, cc=ctr: (cc - p).normalized(),
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
        bow_src = grid[r_idx][1:6] if r_idx == 1 else grid[r_idx]
        bow_pts = _subdivide_poly(bow_src, step=0.065)
        shadows.append(c.tube(f"Canopy shadow {r_idx}", bow_pts, .0065, "frame", 2))
        if r_idx in (1, 2):
            seal_pts = [tuple(Vector(p) + (ctr - Vector(p)).normalized() * 0.006) for p in bow_pts[1:-1]]
            c.swept_section(f"Bow rubber seal {r_idx}", seal_pts, seal_prof,
                            lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
            for k in range(2, len(bow_pts) - 2, max(2, len(bow_pts) // 9)):
                p = Vector(bow_pts[k])
                in_n = (ctr - p).normalized()
                c.screw(tuple(p + in_n * 0.018), .0024, tuple(in_n))

    # 4b. Longitudinal B-17G sills, A-pillars, center V-post & eyebrow border frames
    rail_specs = (
        (0, "SillL", Vector((0.92, 0.0, -0.20)).normalized()),
        (1, "CornerL", Vector((0.82, 0.0, -0.57)).normalized()),
        (3, "CenterPost", Vector((0.0, -0.28, -0.96)).normalized()),
        (5, "CornerR", Vector((-0.82, 0.0, -0.57)).normalized()),
        (6, "SillR", Vector((-0.92, 0.0, -0.20)).normalized()),
    )
    for j_idx, base_name, in_dir in rail_specs:
        prof_use = bow_prof if j_idx in (1, 3, 5) else rail_prof
        ws_pts = _subdivide_poly([grid[r][j_idx] for r in (0, 1)], step=0.060)
        c.swept_section(f"Inner Windscreen{base_name}", ws_pts, prof_use, lambda _p, d=in_dir: d,
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
        shadows.append(c.tube(f"Canopy shadow ws_{base_name}", ws_pts, .0065, "frame", 2))
        aft_pts = _subdivide_poly([grid[r][j_idx] for r in range(1, len(grid))], step=0.065)
        c.swept_section(f"Inner Side{base_name}", aft_pts, rail_prof, lambda _p, d=in_dir: d,
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
        shadows.append(c.tube(f"Canopy shadow side_{base_name}", aft_pts, .0060, "frame", 2))

    for j_idx, sfx_eb in ((2, "L"), (4, "R")):
        eb_pts = _subdivide_poly([grid[1][j_idx], grid[2][j_idx]], step=0.060)
        c.swept_section(f"Inner EyebrowInner{sfx_eb}", eb_pts, light_prof,
                        lambda _p: (0.0, 0.0, -1.0), "frame", split_deg=26.0)

    # Side-window latch handles & red emergency escape pull tabs (no unauthentic corner gusset rods!)
    for side, j_sill, j_mid in ((-1, 0, 1), (1, 6, 5)):
        c.box(f"Sliding window latch base {'R' if side > 0 else 'L'}",
              (side * 0.945, 2.240, 0.148), (.016, .052, .022), "steel", .002)
        c.rod(f"Sliding window handle {'R' if side > 0 else 'L'}",
              (side * 0.940, 2.228, 0.152),
              (side * 0.916, 2.186, 0.172), .0048, "alloy", 10)
        p_esc = Vector(grid[3][j_mid])
        c.tube(f"Side window release pull {'R' if side > 0 else 'L'}", [
            (p_esc.x - side * 0.012, p_esc.y - 0.004, p_esc.z - 0.008),
            (p_esc.x - side * 0.028, p_esc.y - 0.028, p_esc.z - 0.018),
            (p_esc.x - side * 0.028, p_esc.y - 0.078, p_esc.z - 0.018),
            (p_esc.x - side * 0.012, p_esc.y - 0.088, p_esc.z - 0.008),
        ], .0046, "red", 3)

    # 5. Flush Watertight Canopy Sill Fairing Skirts, Lower-Corner Seals & Rubber Weather Seals
    sill_ys = [2.875, 2.617, 2.357, 2.097, 1.915]
    for side in (-1, 1):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            cx, cz = canopy_sill_at(sy, grid_ext)
            z_ledge = min(cz - 0.008, hull_top_z(side * min(0.84, cx - 0.026), sy, hull_bvh) - 0.020)
            ox_l = min(hull_outer_x(sy, z_ledge, hull_bvh), hull_outer_x(sy, z_ledge - 0.015, hull_bvh))
            x_out = min(cx - 0.014, ox_l - 0.024)
            x_mid = min(cx - 0.056, x_out - 0.032)
            z_sh = z_ledge - 0.018
            ox_sh = min(hull_outer_x(sy, z_sh, hull_bvh), hull_outer_x(sy, z_sh - 0.015, hull_bvh))
            x_in = min(x_mid, max(0.50, ox_sh - 0.028))
            z_bot = z_ledge - 0.145
            ox_b = hull_outer_x(sy, z_bot, hull_bvh)
            x_drop = max(0.55, min(x_in, ox_b - 0.030))
            s_out.append(_clamp_inside_hull(side * x_out, sy, z_ledge, hull_bvh, margin=0.024))
            s_mid.append(_clamp_inside_hull(side * x_mid, sy, z_ledge, hull_bvh, margin=0.024))
            s_in.append(_clamp_inside_hull(side * x_in, sy, z_sh, hull_bvh, margin=0.024))
            s_drop.append(_clamp_inside_hull(side * x_drop, sy, z_bot, hull_bvh, margin=0.024))
        rows_s = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {'R' if side > 0 else 'L'}", rows_s, "frame", thickness=0.006, smooth=True)

        # Flush dark lower-corner sill deck & drop apron sealing grid[0][0]..grid[0][1] (and outer pane)
        # directly into Forward anti-glare coaming, Forward nose firewall bulkhead & Canopy sill fairing skirt
        p_cor = Vector(grid[0][0] if side < 0 else grid[0][6])
        p_ap = Vector(grid[0][1] if side < 0 else grid[0][5])
        p_mid = Vector(grid[0][2] if side < 0 else grid[0][4])
        p_in_end = p_ap.lerp(p_mid, 0.25)
        foot_chain = [
            p_cor,
            p_cor.lerp(p_ap, 0.5),
            p_ap,
            p_in_end,
        ]
        # Aft edge meets Canopy sill fairing skirt front (Y=2.870) and Forward anti-glare coaming (X=±0.66, Y=2.868)
        aft_targets = [
            Vector((side * min(abs(p_cor.x) - 0.022, 0.875), 2.865, p_cor.z - 0.012)),
            Vector((side * 0.805, 2.875, 0.140)),
            Vector((side * 0.725, 2.872, 0.144)),
            Vector((side * 0.650, 2.868, 0.148)),
        ]
        r_foot, r_aft, r_drop = [], [], []
        for pf, pa in zip(foot_chain, aft_targets):
            # Hug directly underneath Inner WindscreenFootSide/Pane channel, clamped inside hull_bvh
            inw_dir = Vector((-side * 0.55, -0.78, -0.30)).normalized()
            pf_s = pf + inw_dir * 0.012
            z_f_cl = min(pf_s.z, hull_top_z(pf_s.x, pf_s.y, hull_bvh) - 0.016)
            r_foot.append(_clamp_inside_hull(pf_s.x, pf_s.y, z_f_cl, hull_bvh, margin=0.018))
            z_a_cl = min(pa.z, hull_top_z(pa.x, pa.y, hull_bvh) - 0.018)
            r_aft.append(_clamp_inside_hull(pa.x, pa.y, z_a_cl, hull_bvh, margin=0.022))
            z_d = 0.015
            ox_d = hull_outer_x(pa.y, z_d, hull_bvh) - 0.032
            xd = side * min(abs(pa.x), max(0.55, ox_d))
            r_drop.append(_clamp_inside_hull(xd, pa.y, z_d, hull_bvh, margin=0.024))
        rows_c = [r_foot, r_aft, r_drop] if side > 0 else [r_drop, r_aft, r_foot]
        c.skin(f"Windscreen corner seal {'R' if side > 0 else 'L'}", rows_c, "black", thickness=0.006, smooth=False)

        pad_pts = []
        for sy in sill_ys:
            cx, cz = canopy_sill_at(sy, grid_ext)
            zp = cz - 0.012
            ox_p = min(hull_outer_x(sy, zp, hull_bvh), hull_outer_x(sy, zp - 0.012, hull_bvh))
            xp = min(cx - 0.020, ox_p - 0.026)
            pad_pts.append((side * xp, sy, zp))
        c.tube(f"Canopy sill seal rail {'R' if side > 0 else 'L'}", pad_pts, .0055, "rubber", 3)

    # 6. Heavy Bomber: NO Forward Reflector Gunsight!
    # Tiny 12x12 mm hidden eye-line reference quad flush on the inner port windscreen along PILOT_EYE (+Y)
    hit_g, _, _, _ = glass_bvh.ray_cast(Vector(PILOT_EYE), Vector((0.0, 1.0, 0.0)), 2.0)
    y_ref = (float(hit_g.y) - 0.018) if hit_g is not None else 2.803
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
# AN 01-20EF-1 Fig. 20 / p21 Split Pilot & Co-Pilot Main Instrument Panel,
# Glare-Shield Compass, Solid-Roof Overhead Switch Console & Wiper Actuators
# ---------------------------------------------------------------------------


def build_panel(c: FortressShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. Narrowed B-17G Main Instrument Panel (width ~1.48 m, top ~1.36 m, ZERO duplicate co-pilot 6-pack!)
    # Pilot board uses B17PanelCrackle (centroid near X = -0.39 -> angle <= 18 deg << 25 deg gate).
    y_pb = PANEL_Y + 0.020
    ox_p0 = min(0.750, hull_outer_x(y_pb, -0.095, hull_bvh) - 0.045)
    ox_p1 = min(0.730, hull_outer_x(y_pb, 0.040, hull_bvh) - 0.045)
    ox_p2 = 0.680  # Matches brow_x_out = 0.680 so glare coaming never juts past panel edge
    pilot_outline = [
        (-ox_p0, -0.095), (-0.008, -0.095), (-0.008, 0.194),
        (-0.540, 0.188), (-ox_p2, 0.144), (-ox_p1, 0.040),
    ]
    c.plate("Pilot instrument board backing", pilot_outline, PANEL_Y, .022, "paint", .004)
    p_face = c.mesh("Pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in pilot_outline],
                    [tuple(range(len(pilot_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    stbd_outline = [
        (-0.010, -0.095), (ox_p0, -0.095), (ox_p1, 0.040),
        (ox_p2, 0.144), (0.540, 0.188), (-0.010, 0.194),
    ]
    c.plate("Co-pilot instrument board backing", stbd_outline, PANEL_Y, .022, "paint", .004)
    s_face = c.mesh("Co-pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in stbd_outline],
                    [tuple(range(len(stbd_outline)))], "subpanel")
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    # Hairline panel division borders matching AN 01-20EF-1 photos (white primary engines, red copilot R-1820 cluster)
    c.box("Engine cluster white border L", (0.016, PANEL_Y - .003, 0.075), (.004, .003, .218), "ink", 0.0)
    c.box("Engine cluster white border R", (0.214, PANEL_Y - .003, 0.075), (.004, .003, .218), "ink", 0.0)
    c.box("Engine cluster white border T", (0.115, PANEL_Y - .003, 0.182), (.202, .003, .004), "ink", 0.0)
    c.box("Copilot engine red border L", (0.232, PANEL_Y - .003, 0.070), (.004, .003, .228), "red", 0.0)
    c.box("Copilot engine red border R", (0.484, PANEL_Y - .003, 0.070), (.004, .003, .228), "red", 0.0)
    c.box("Copilot engine red border T", (0.358, PANEL_Y - .003, 0.182), (.256, .003, .004), "red", 0.0)

    # Overhanging matte-black anti-glare visor hood + rolled dark pebbled leather crash brow (exact +-0.680 width!)
    brow_x_out = ox_p2
    brow_pts = [
        (-brow_x_out, 0.144), (-0.540, 0.190), (-0.360, 0.196), (0.0, 0.200),
        (0.360, 0.196), (0.540, 0.190), (brow_x_out, 0.144),
    ]
    c.tube("Glare shield leather brow", [(x, PANEL_Y - .024, z + .004) for x, z in brow_pts], .011, "leather", 4)
    visor_front = [(x, PANEL_Y - .024, z + .002) for x, z in brow_pts]
    visor_back = [(x, PANEL_Y + .020, z + .002) for x, z in brow_pts]
    c.skin("Glare shield visor hood", [visor_front, visor_back], "black", thickness=0.005, smooth=True)

    # Lower structural panel stanchions anchoring board cleanly to floor framing
    for sx_s in (-0.640, -0.215, 0.215, 0.640):
        c.rod("Panel support strut", (sx_s, PANEL_Y + .020, -0.090),
              (sx_s, PANEL_Y + .020, FLOOR_Z + 0.015), .012, "frame", 12)
    c.box("Port lower switch apron", (-0.430, PANEL_Y + .016, -0.140), (.450, .020, .088),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))
    c.box("Starboard lower switch apron", (0.430, PANEL_Y + .016, -0.140), (.450, .020, .088),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))

    # 2. Far-Port Pilot Systems & Warning Bank (AN 01-20EF-1 Fig. 20 Port Wing: X = -0.71 .. -0.44)
    c.box("Warning panel housing", (-0.625, PANEL_Y - .012, 0.125), (.090, .024, .034), "frame", .004)
    c.placard_front("Warning", -0.625, PANEL_Y - .025, 0.132, 0.072, 0.072 / 4.2)
    for wx, wmat in ((-0.655, "red"), (-0.635, "amber"), (-0.615, "amber"), (-0.595, "green")):
        c.disk("Warning lamp bezel", (wx, PANEL_Y - .024, 0.116), .0050, .004, "steel", 14)
        c.disk("Warning lamp lens", (wx, PANEL_Y - .027, 0.116), .0034, .004, wmat, 14)

    c.instrument("PilotDirector", -0.495, PANEL_Y - .002, 0.130, 0.024, None, flange_mat="frame")
    c.instrument("ACVoltmeter", -0.648, PANEL_Y - .002, 0.056, 0.019, None, flange_mat="frame")
    c.instrument("PilotOilPressure", -0.585, PANEL_Y - .002, 0.056, 0.019, None, tile="OilPress", flange_mat="frame")
    c.instrument("PortHydraulic", -0.520, PANEL_Y - .002, 0.056, 0.019, None, tile="Hydraulic", flange_mat="frame")
    c.instrument("Suction", -0.460, PANEL_Y - .002, 0.056, 0.018, None, tile="Suction", flange_mat="frame")

    # Four bottom-row Oxygen flow & pressure gauges (Pilot + Co-Pilot side-by-side per Fig. 20)
    for ox_g, gname, gtile, grad in (
        (-0.655, "PilotOxygenFlow", "OxygenFlow", 0.014),
        (-0.606, "PilotOxygenPress", "OxygenPress", 0.016),
        (-0.556, "CopilotOxygenFlow", "OxygenFlow", 0.014),
        (-0.506, "CopilotOxygenPress", "OxygenPress", 0.016),
    ):
        c.instrument(gname, ox_g, PANEL_Y - .002, -0.008, grad, None, tile=gtile, flange_mat="frame")

    # Compact Pilot 3-Axis Trim Indicator Pod (lower port below oxygen, X = -0.565, Z = -0.068)
    c.box("Trim indicator pod", (-0.565, PANEL_Y - .015, -0.068), (.168, .040, .046), "frame", .005)
    c.instrument("PitchTrim", -0.618, PANEL_Y - .036, -0.068, 0.018, "needle", flange_mat="frame")
    c.instrument("RollTrim", -0.565, PANEL_Y - .036, -0.068, 0.018, "needle", flange_mat="frame")
    c.instrument("YawTrim", -0.512, PANEL_Y - .036, -0.068, 0.018, "needle", flange_mat="frame")

    # 3. Shock-Mounted Center-Left Flight Panel (`B17BlindCrackle`, X = -0.422 .. -0.004)
    # Houses Radio Compass, Direction, Horizon, Altitude, Airspeed, Turn & Bank, Climb (all unobstructed!)
    blind_outline = [
        (-0.422, -0.010), (-0.004, -0.010), (-0.004, 0.172),
        (-0.032, 0.184), (-0.398, 0.184), (-0.422, 0.162),
    ]
    c.plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .010, .008, "rubber", .002)
    c.plate("Blind-flying sub-panel backing", blind_outline, BLIND_Y, .014, "subpanel", .0025)
    b_face = c.mesh("Blind-flying sub-panel face", [(x, BLIND_Y - .0015, z) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    for sx, sz in ((-0.410, 0.002), (-0.402, 0.168), (-0.016, 0.168), (-0.014, 0.002)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - .005, sz), .0070, .009, "rubber", 14)
        c.screw((sx, BLIND_Y - .010, sz), .0026)

    # AN 01-20EF-1 Fig. 20 & NMUSAF B-17G flight panel layout:
    # Top row (3 dials): RadioCompass, Directional Gyro, Gyro Horizon
    # Bottom row (4 dials across): Altimeter, Airspeed, Turn & Bank, Rate of Climb
    blind_dials = (
        ("RadioCompass", -0.368, 0.130, 0.035, None, "frame"),
        ("Direction", -0.258, 0.130, 0.038, "card", "frame"),
        ("Horizon", -0.145, 0.130, 0.040, "horizon", "frame"),
        ("Altitude", -0.368, 0.034, 0.036, None, "frame"),
        ("Airspeed", -0.268, 0.034, 0.036, "needle", "frame"),
        ("TurnBank", -0.162, 0.034, 0.036, None, "frame"),
        ("Climb", -0.058, 0.034, 0.036, "needle", "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat)

    # Dual Sensitive Altimeter needles (100 ft main + 1000 ft inset) on bottom-left Altitude dial (-0.368, 0.034)
    c.face("Altimeter thousands inset", (-0.368, BLIND_Y - .009, 0.022), 0.0110, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.368, BLIND_Y - .0125, 0.022), 0.0100, .0008)
    c.needle("NeedleAltitude", (-0.368, BLIND_Y - .0145, 0.034), 0.032, .0015)
    c.disk("Altimeter center cap", (-0.368, BLIND_Y - .016, 0.034), .0034, .002, "black", 14)

    # Live SlipBall in Turn & Bank inclinometer tube (-0.162, 0.034)
    c.live.append(c.disk("SlipBall", (-0.162, BLIND_Y - .017, 0.020), .0036, .005, "ink", 18))

    # Fig. 20 Panel-Mounted 4 Red Prop Feather Buttons (paired 1-2 / 3-4) + Gear/Bomber Call/Tail Wheel Lock Strip (Z = -0.034)
    for kf, fx in enumerate((-0.378, -0.340, -0.262, -0.224), start=1):
        c.disk(f"Prop feather bezel {kf}", (fx, PANEL_Y - .005, -0.034), .0085, .006, "steel", 16)
        c.disk(f"Prop feather button {kf}", (fx, PANEL_Y - .010, -0.034), .0062, .008, "red", 16)
    c.box("Main gear indicator box", (-0.106, PANEL_Y - .012, -0.034), (.172, .024, .036), "frame", .004)
    c.placard_front("GearLamps", -0.106, PANEL_Y - .026, -0.022, 0.082, 0.082 / 4.36)
    for gx, gname, gmat in (
        (-0.160, "BomberCallLamp", "amber"),
        (-0.130, "GearDownLeft", "green"),
        (-0.106, "GearUp", "red"),
        (-0.082, "GearDownRight", "green"),
        (-0.052, "TailWheelLockLamp", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .025, -0.041), .0064, .005, "steel", 16)
        obj_l = c.disk(gname, (gx, PANEL_Y - .028, -0.041), .0044, .005, gmat, 16)
        if gname in {"GearDownLeft", "GearUp", "GearDownRight"}:
            c.live.append(obj_l)

    # Yellow Boeing B-17G-30-BO "Nine-O-Nine" Limits placard along lower panel skirt
    c.placard_front("Limits", -0.220, PANEL_Y - .005, -0.072, 0.210, 0.025)

    # 4. Center-Right Primary Engine Core (X = +0.02..+0.21, completely clear above lowered throttle T-bars!)
    for idx_e, (bx, bz) in enumerate((
        (0.056, 0.146), (0.118, 0.146), (0.056, 0.092), (0.118, 0.092),
    ), start=1):
        c.instrument(f"Boost{idx_e}", bx, PANEL_Y - .002, bz, 0.020, "needle", tile=f"Boost{idx_e}", flange_mat="oxide")
    for idx_e, (rx, rz) in enumerate((
        (0.056, 0.038), (0.118, 0.038), (0.056, -0.016), (0.118, -0.016),
    ), start=1):
        c.instrument(f"Rpm{idx_e}", rx, PANEL_Y - .002, rz, 0.020, "needle", tile=f"Rpm{idx_e}", flange_mat="frame")

    c.instrument("DeIcePress", 0.178, PANEL_Y - .002, 0.146, 0.019, None, tile="DeIcePress", flange_mat="frame")
    c.instrument("FuelQty", 0.178, PANEL_Y - .002, 0.090, 0.020, None, tile="FuelQty", flange_mat="frame")
    c.instrument("Flap", 0.178, PANEL_Y - .002, 0.022, 0.021, "needle", tile="FlapPos", flange_mat="frame")
    c.placard_front("FuelSelector", 0.178, PANEL_Y - .006, -0.028, 0.072, 0.072 / 4.2)
    c.disk("Fuel selector escutcheon", (0.178, PANEL_Y - .006, -0.048), .0090, .005, "steel", 16)
    c.disk("Fuel selector knob", (0.178, PANEL_Y - .010, -0.048), .0062, .008, "black", 16)
    c.box("Fuel selector pointer", (0.178, PANEL_Y - .016, -0.042), (.0032, .004, .010), "alloy", .001)

    # 5. Starboard Co-Pilot R-1820 Engine Bank & Fig. 20 Auxiliary Switch Panel (ZERO duplicate co-pilot 6-pack!)
    for idx_e, ex in enumerate((0.268, 0.328, 0.388, 0.448), start=1):
        c.instrument(f"EngineFuelPressure{idx_e}", ex, PANEL_Y - .002, 0.146, 0.019, None, tile="FuelPress", flange_mat="frame")
        c.instrument(f"EngineOilPressure{idx_e}", ex, PANEL_Y - .002, 0.092, 0.019, None, tile="OilPress", flange_mat="frame")
        c.instrument(f"OilTemp{idx_e}", ex, PANEL_Y - .002, 0.038, 0.019, "needle", tile=f"OilTemp{idx_e}", flange_mat="frame")
        c.instrument(f"Coolant{idx_e}", ex, PANEL_Y - .002, -0.016, 0.019, "needle", tile=f"Coolant{idx_e}", flange_mat="frame")

    c.instrument("CarbAirTemp", 0.518, PANEL_Y - .002, 0.132, 0.020, None, tile="CarbAirTemp", flange_mat="frame")
    c.instrument("Hydraulic", 0.518, PANEL_Y - .002, 0.056, 0.021, None, tile="Hydraulic", flange_mat="frame")

    # Starboard Co-Pilot Carburetor Air Filter 8 Lamps (4 amber + 4 green), Oil Dilution & Engine Starters
    c.box("Carb air filter housing", (0.606, PANEL_Y - .010, 0.106), (.092, .020, .062), "frame", .003)
    for col_f in range(4):
        fx = 0.576 + col_f * 0.020
        c.disk("Carb filter lamp bezel", (fx, PANEL_Y - .021, 0.120), .0045, .004, "steel", 12)
        c.disk("Carb filter amber lens", (fx, PANEL_Y - .024, 0.120), .0032, .004, "amber", 12)
        c.disk("Carb filter lamp bezel lo", (fx, PANEL_Y - .021, 0.094), .0045, .004, "steel", 12)
        c.disk("Carb filter green lens", (fx, PANEL_Y - .024, 0.094), .0032, .004, "green", 12)

    c.box("Co-pilot starter oil dilution panel", (0.490, PANEL_Y - .010, -0.048), (.340, .020, .052), "black", .004)
    for k in range(8):
        sx = 0.344 + k * 0.042
        c.disk("Co-pilot switch nut", (sx, PANEL_Y - .021, -0.048), .0052, .005, "steel", 14)
        c.rod("Co-pilot toggle dolly", (sx, PANEL_Y - .023, -0.048),
              (sx, PANEL_Y - .037, -0.040 if k % 2 == 0 else -0.056), .0022, "alloy", 10)
        if k < 4:
            c.box("Starter switch guard", (sx, PANEL_Y - .029, -0.045), (.014, .016, .020), "red", .002)

    # 6. Glare-Shield Seated Magnetic Whiskey Compass (mounted cleanly on V-post base atop center brow!)
    c.box("Magnetic compass pedestal", (0.0, PANEL_Y - 0.012, 0.214), (.056, .052, .034), "frame", .004)
    c.box("Magnetic compass housing", (0.0, PANEL_Y - 0.012, 0.246), (.070, .064, .058), "black", .008)
    c.box("Compass compensator box", (0.0, PANEL_Y - 0.012, 0.282), (.046, .038, .016), "brass", .003)
    c.face("Magnetic compass card", (0.0, PANEL_Y - 0.045, 0.246), .023, "Compass")
    c.covers.append(c.face("Magnetic compass glass", (0.0, PANEL_Y - 0.048, 0.246), .022))

    # 7. BOEING B-17G OVERHEAD EYEBROW CONSOLE & WIPER MOTORS (Bolted directly to SOLID roof spine/header!)
    # Sits at Y = 2.500, Z = 0.504 -> firmly attached under solid Interior roof spine liner (zero glass float!)
    oh_y = 2.500
    oh_z = 0.504
    c.box("Overhead eyebrow console", (0.0, oh_y, oh_z), (.440, .102, .042), "frame", .007)
    c.box("Overhead eyebrow faceplate", (0.0, oh_y - .050, oh_z), (.420, .008, .034), "black", .002)
    for ox_b in (-0.175, -0.055, 0.055, 0.175):
        tz_b = hull_top_z(ox_b, oh_y, hull_bvh) - 0.014
        c.rod("Overhead eyebrow strut", (ox_b, oh_y, oh_z + 0.016), (ox_b, oh_y, tz_b), .0075, "frame", 10)
    c.placard_front("Overhead", -0.024, oh_y - .055, oh_z + .009, 0.240, 0.015)

    for k, mx in enumerate((-0.194, -0.162, -0.130, -0.098), start=1):
        c.disk(f"Overhead magneto bezel {k}", (mx, oh_y - .055, oh_z - 0.004), .010, .006, "steel", 16)
        c.disk(f"Overhead magneto knob {k}", (mx, oh_y - .061, oh_z - 0.004), .0072, .011, "red", 14)
    for k in range(5):
        tx = -0.058 + k * 0.024
        c.disk("Overhead switch nut", (tx, oh_y - .055, oh_z - 0.007), .0045, .005, "steel", 12)
        c.rod("Overhead toggle dolly", (tx, oh_y - .057, oh_z - 0.007),
              (tx, oh_y - .068, oh_z - 0.014 if k % 2 == 0 else oh_z - 0.001), .0020, "alloy", 10)
        if k < 3:
            c.box("Starter primer safety guard", (tx, oh_y - .060, oh_z - 0.007), (.010, .012, .016), "red", .002)

    for k in range(3):
        lx = 0.068 + k * 0.024
        c.disk("Overhead bomb-bay nut", (lx, oh_y - .055, oh_z - 0.006), .0045, .005, "steel", 12)
        c.rod("Overhead bomb-bay toggle", (lx, oh_y - .057, oh_z - 0.006),
              (lx, oh_y - .068, oh_z - 0.012), .0020, "alloy", 10)
        if k < 2:
            c.box("Bomb salvo switch guard", (lx, oh_y - .060, oh_z - 0.006), (.011, .013, .017), "yellow", .002)

    bx_bell = 0.172
    c.box("Bail-out bell mounting box", (bx_bell, oh_y - .046, oh_z - 0.002), (.072, .022, .038), "frame", .004)
    c.disk("Bail-out alarm bell dome", (bx_bell - 0.012, oh_y - .060, oh_z - 0.002), .015, .013, "red", 18)
    c.disk("Bail-out bell striker nut", (bx_bell - 0.012, oh_y - .067, oh_z - 0.002), .0042, .005, "brass", 12)
    c.disk("Bail-out switch nut", (bx_bell + 0.020, oh_y - .058, oh_z - 0.002), .0048, .005, "steel", 12)
    c.rod("Bail-out toggle lever", (bx_bell + 0.020, oh_y - .060, oh_z - 0.002),
          (bx_bell + 0.020, oh_y - .071, oh_z - 0.008), .0022, "alloy", 10)
    c.box("Bail-out switch guard", (bx_bell + 0.020, oh_y - .064, oh_z - 0.002), (.012, .014, .018), "red", .002)



# ---------------------------------------------------------------------------
# Authentic Two-Tier Boeing Central Control Stand (AN 01-20EF-1 Fig. 21),
# Fig. 22 Quilted Port Wall Controls, & Starboard Wall Intercooler Quadrant
# ---------------------------------------------------------------------------


def build_consoles(c: FortressShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # =========================================================================
    # 1. TWO-TIER BOEING B-17G CENTRAL CONTROL PEDESTAL (Fig. 21)
    #    - Lowered cleanly so ALL main panel gauges are 100% unoccluded from eye!
    #    - Forward flat sub-console (Y = 2.64 .. 2.83, Z_top = -0.055): Ignition, Boost, Shutoff, Cowl, Turbo, Mixture
    #    - Aft raised Boeing throttle housing (Y = 2.44 .. 2.64, Z_top = -0.014): 4 T-bar Throttles, 4 Prop Paddles, C-1, Trims
    # =========================================================================
    c.box("Boeing pedestal lower base", (0.0, 2.620, -0.255), (.260, .440, .270), "paint", .010)
    for side in (-1, 1):
        c.box(f"Pedestal floor flange {'R' if side > 0 else 'L'}",
              (side * 0.140, 2.620, FLOOR_Z + 0.028), (.028, .410, .036), "frame", .003)
        for fy in (2.46, 2.62, 2.78):
            c.disk(f"Pedestal floor bolt {'R' if side > 0 else 'L'}",
                   (side * 0.144, fy, FLOOR_Z + 0.048), .0055, .006, "alloy", 6, (0, 0, 1))

    # 1a. Forward Lower Console Shelf (Y = 2.64..2.83, Z = -0.095..-0.055)
    c.box("Forward pedestal lower shelf", (0.0, 2.735, -0.088), (.276, .196, .068), "frame", .008)
    c.box("Forward pedestal deck plate", (0.0, 2.735, -0.052), (.262, .184, .008), "black", .002)
    # Ignition / Fuel Boost / Fuel Shutoff toggle rows on forward flat shelf
    for ky, kcol in ((2.802, "red"), (2.776, "yellow"), (2.752, "alloy")):
        for kx in (-0.102, -0.072, -0.042, -0.012):
            c.disk("Console toggle nut", (kx, ky, -0.047), .0042, .004, "steel", 12, (0, 0, 1))
            c.rod("Console toggle dolly", (kx, ky, -0.045), (kx, ky + 0.004, -0.028), .0020, kcol, 8)
    # 4 Cowl-flap valve knobs along forward-starboard shelf
    for ky in (2.765, 2.798):
        for kx in (0.042, 0.084):
            c.disk("Cowl flap valve stem", (kx, ky, -0.044), .005, .012, "brass", 12, (0, 0, 1))
            c.disk("Cowl flap valve knob", (kx, ky, -0.036), .011, .007, "frame", 14, (0, 0, 1))

    # 4 GE B-22 Turbo levers (center-port X=-0.104..-0.032, Y=2.66..2.73) + 4 Mixture levers (stbd X=+0.022..+0.094)
    for lx in (-0.104, -0.080, -0.056, -0.032):
        c.box("Turbo slot track", (lx, 2.695, -0.048), (.007, .072, .005), "black", .001)
        c.rod("Turbo lower link", (lx, 2.695, -0.052), (lx, 2.698, -0.044), .0044, "alloy", 10)
        c.rod("Turbo B-22 lever", (lx, 2.698, -0.044), (lx, 2.708, 0.008), .0042, "alloy", 10)
        c.knob_sculpted("Turbo B-22 knob", lx, 2.709, 0.015, .0072, .0072, .0085, "blue")
    for mx in (0.022, 0.046, 0.070, 0.094):
        c.box("Mixture slot track", (mx, 2.695, -0.048), (.006, .072, .005), "black", .001)
        c.rod("Mixture lower link", (mx, 2.695, -0.052), (mx, 2.696, -0.044), .0040, "steel", 10)
        c.rod("Mixture lever", (mx, 2.696, -0.044), (mx, 2.704, 0.006), .0038, "steel", 10)
        c.knob_sculpted("Mixture knob", mx, 2.705, 0.012, .0065, .0065, .0075, "red")

    # 1b. Aft Raised Boeing Throttle Quadrant Housing (Y = 2.45..2.65, Z_top = -0.014)
    c.box("Boeing throttle upper housing", (0.0, 2.550, -0.068), (.276, .204, .112), "frame", .009)
    c.box("Boeing throttle gate plate", (-0.052, 2.575, -0.010), (.138, .128, .008), "alloy", .002)
    t_before = set(c.group.objects)
    for idx_t, tx in enumerate((-0.096, -0.068, -0.040, -0.012), start=1):
        c.rod(f"Throttle arm lower {idx_t}", (tx, 2.575, -0.024), (tx, 2.578, -0.006), .0052, "steel", 12)
        c.rod(f"Throttle lever {idx_t}", (tx, 2.578, -0.006), (tx, 2.592, 0.058), .0048, "steel", 12)
    # Iconic Paired Horizontal Red-Painted Boeing T-Bar Throttle Grips (T-1..T-2 & T-3..T-4)
    c.rod("Throttle T-bar left pair", (-0.112, 2.592, 0.058), (-0.024, 2.592, 0.058), .0105, "red", 18)
    c.rod("Throttle T-bar right pair", (-0.056, 2.592, 0.058), (0.004, 2.592, 0.058), .0105, "red", 18)
    for tx in (-0.096, -0.068, -0.040, -0.012):
        c.disk("Throttle grip collar", (tx, 2.590, 0.048), .0076, .006, "alloy", 14, (0, 0, 1))
    c.animated_specs.append(("ThrottleLever", [o for o in c.group.objects if o not in t_before],
                             (-0.054, 2.575, -0.020), None))
    for tx in (-0.096, -0.068, -0.040, -0.012):
        c.box("Throttle slot", (tx, 2.575, -0.005), (.007, .112, .005), "black", .001)

    # 4 Aft/Front-Mounted Boeing Propeller Pitch Control Paddle Switches (Fig. 21 item 10, facing pilot at Y = 2.442)
    c.box("Prop pitch switch housing", (-0.054, 2.446, -0.046), (.124, .022, .036), "frame", .004)
    for kp, px in enumerate((-0.096, -0.068, -0.040, -0.012), start=1):
        c.rod(f"Prop pitch switch stem {kp}", (px, 2.435, -0.046), (px, 2.415, -0.050), .0038, "steel", 10)
        c.box(f"Prop pitch paddle {kp}", (px, 2.412, -0.052), (.014, .010, .020), "alloy", .002)

    c.disk("Pedestal friction wheel", (-0.146, 2.580, -0.024), .022, .012, "black", 20, (1, 0, 0))
    c.disk("Pedestal friction nut", (-0.154, 2.580, -0.024), .0080, .006, "brass", 14, (1, 0, 0))
    c.placard_console("Pedestal", 0.0, 2.625, -0.048, 0.036, 0.240, side=0)

    # 1c. Minneapolis-Honeywell C-1 Autopilot Control Unit + Gear/Flap Switches (starboard aft housing)
    c.box("C-1 autopilot box", (0.068, 2.515, -0.002), (.118, .120, .026), "frame", .005)
    c.box("C-1 autopilot faceplate", (0.068, 2.515, 0.012), (.106, .106, .005), "black", .002)
    c.disk("C-1 autopilot turn knob", (0.054, 2.515, 0.024), .020, .016, "black", 20, (0, 0, 1))
    c.box("C-1 turn knob bar", (0.054, 2.515, 0.032), (.007, .036, .007), "alloy", .0015)
    for k, ay in enumerate((2.482, 2.515, 2.548)):
        c.disk(f"C-1 sensitivity dial {k}", (0.100, ay, 0.020), .009, .008, "black", 14, (0, 0, 1))
    c.placard_console("GearFlap", 0.068, 2.458, -0.010, 0.022, 0.116, side=0)

    # 1d. Spoked Boeing 3-Axis Trim Wheels (`ElevatorTrimWheel` animated on port cheek!)
    ew_x, ew_y, ew_z = -0.156, 2.500, -0.088
    c.disk("Elevator trim hub", (ew_x + 0.016, ew_y, ew_z), .015, .032, "steel", 16, (1, 0, 0))
    e_before = set(c.group.objects)
    ew_pts = [(ew_x, ew_y + 0.078 * math.cos(math.tau * i / 36),
               ew_z + 0.078 * math.sin(math.tau * i / 36)) for i in range(37)]
    c.tube("Elevator trim wheel rim", ew_pts, .0085, "black", 3)
    for idx in (0, 9, 18, 27):
        c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z), ew_pts[idx], .0048, "steel", 10)
    c.animated_specs.append(("ElevatorTrimWheel", [o for o in c.group.objects if o not in e_before],
                             (ew_x, ew_y, ew_z), None))

    aw_x, aw_y, aw_z = 0.156, 2.500, -0.088
    c.disk("Aileron trim hub", (aw_x - 0.016, aw_y, aw_z), .014, .032, "steel", 16, (1, 0, 0))
    aw_pts = [(aw_x, aw_y + 0.058 * math.cos(math.tau * i / 32),
               aw_z + 0.058 * math.sin(math.tau * i / 32)) for i in range(33)]
    c.tube("Aileron trim wheel", aw_pts, .0076, "black", 3)
    for idx in (0, 8, 16, 24):
        c.rod("Aileron trim spoke", (aw_x, aw_y, aw_z), aw_pts[idx], .0044, "steel", 10)

    rw_y, rw_z = 2.400, -0.088
    c.disk("Rudder trim hub", (0.0, rw_y + 0.016, rw_z), .015, .032, "brass", 16, (0, 1, 0))
    rw_pts = [(0.052 * math.cos(math.tau * i / 32), rw_y,
               rw_z + 0.052 * math.sin(math.tau * i / 32)) for i in range(33)]
    c.tube("Rudder trim wheel", rw_pts, .0072, "black", 3)
    for idx in (0, 8, 16, 24):
        c.rod("Rudder trim spoke", (0.0, rw_y, rw_z), rw_pts[idx], .0042, "steel", 10)

    # =========================================================================
    # 2. WALL-MOUNTED PORT PILOT CONTROLS (AN 01-20EF-1 Fig. 22 on quilted wall — NO desk console!)
    # =========================================================================
    def port_wx(y: float, z: float) -> float:
        ox_min = min(hull_outer_x(y - 0.08, z, hull_bvh), hull_outer_x(y, z, hull_bvh), hull_outer_x(y + 0.08, z, hull_bvh))
        return -(ox_min - 0.062)

    # Forward Filter / Prop Anti-Icer & Jackbox Panels (Fig. 22 items 4–6, Y = 2.52 .. 2.74)
    c.box("Port switch box body", (port_wx(2.68, -0.01), 2.680, -0.010), (.054, .118, .084), "frame", .006)
    for sy, sname in ((2.710, "Carb filter selector"), (2.652, "Prop anti-icer switch")):
        wx_s = port_wx(sy, -0.01) + 0.028
        c.disk(f"{sname} base", (wx_s, sy, -0.010), .016, .008, "black", 16, (1, 0, 0))
        c.box(f"{sname} pointer", (wx_s + 0.005, sy, -0.010), (.008, .011, .030), "alloy", .002)

    px_ip = port_wx(2.54, -0.02)
    c.box("Interphone jack box", (px_ip, 2.540, -0.020), (.054, .130, .092), "frame", .006)
    c.box("Interphone faceplate", (px_ip + 0.025, 2.540, -0.020), (.006, .116, .078), "black", .002)
    c.placard_side("Interphone", px_ip + 0.030, 2.540, 0.012, 0.110, 0.110 / 3.32, normal_x=1.0)
    c.disk("Interphone selector dial", (px_ip + 0.030, 2.560, -0.028), .018, .009, "black", 18, (1, 0, 0))
    c.disk("Interphone volume knob", (px_ip + 0.030, 2.515, -0.028), .014, .009, "black", 16, (1, 0, 0))

    # Port A-12 Demand Oxygen Regulator + Vacuum Selector + Emergency Bomb Release (Fig. 22 items 7, 19, 20)
    px_o2 = port_wx(2.26, 0.02)
    c.box("Pilot oxygen regulator", (px_o2, 2.260, 0.020), (.072, .116, .086), "oxygen_blue", .007)
    c.disk("Pilot oxygen dial knob", (px_o2 + 0.038, 2.260, 0.018), .018, .012, "green", 18, (1, 0, 0))
    c.tube("Pilot corrugated oxygen hose", [
        (px_o2, 2.202, 0.010), (px_o2 + 0.008, 2.110, -0.035), (px_o2 - 0.006, 2.010, -0.042),
    ], .0090, "rubber", 4)

    # Port Lower Aileron Trim Box & Riveted Chart Case (Fig. 22 items 14, 16)
    px_lt = port_wx(2.42, -0.14)
    c.box("Port trim and vacuum box", (px_lt, 2.420, -0.140), (.052, .165, .076), "frame", .006)
    c.disk("Aileron trim crank hub", (px_lt + 0.028, 2.455, -0.135), .015, .012, "steel", 16, (1, 0, 0))
    c.rod("Aileron trim crank arm", (px_lt + 0.032, 2.455, -0.135),
          (px_lt + 0.032, 2.415, -0.105), .0050, "alloy", 10)
    c.box("Emergency bomb release lever", (px_lt + 0.028, 2.360, -0.140), (.014, .042, .018), "red", .002)

    ox_map = -(hull_outer_x(2.260, -0.150, hull_bvh) - 0.056)
    c.box("Port pilot chart case", (ox_map, 2.260, -0.150), (.030, .196, .090), "paint", .005)
    c.box("Port chart case flap", (ox_map + 0.012, 2.260, -0.106), (.014, .184, .020), "leather", .004, smooth=True)

    # =========================================================================
    # 3. WALL-MOUNTED STARBOARD CO-PILOT EQUIPMENT (NMUSAF Photo: Intercooler Temp Quadrant + Breakers + Fire Ext)
    # =========================================================================
    def stbd_wx(y: float, z: float) -> float:
        ox_min = min(hull_outer_x(y - 0.08, z, hull_bvh), hull_outer_x(y, z, hull_bvh), hull_outer_x(y + 0.08, z, hull_bvh))
        return ox_min - 0.062

    # Iconic Brushed-Aluminum Angled 4-Lever INTERCOOLER TEMP Quadrant (starboard lower-forward wall, visible in Memphis Belle!)
    ix_q, iy_q, iz_q = stbd_wx(2.60, -0.22) - 0.032, 2.600, -0.220
    c.box("Intercooler quadrant chassis", (ix_q, iy_q, iz_q), (.092, .225, .118), "alloy", .008,
          rotation=(0.0, math.radians(-22.0), 0.0))
    c.placard_side("Intercooler", ix_q - 0.046, iy_q, iz_q + 0.042, 0.148, 0.148 / 4.2, normal_x=-1.0)
    for k_ic, cy_ic in enumerate((2.532, 2.578, 2.624, 2.670), start=1):
        c.box(f"Intercooler slot {k_ic}", (ix_q - 0.046, cy_ic, iz_q - 0.008), (.008, .010, .078), "black", .001)
        c.rod(f"Intercooler lever lower {k_ic}", (ix_q, cy_ic, iz_q - 0.012),
              (ix_q - 0.044, cy_ic, iz_q - 0.004), .0048, "steel", 10)
        c.rod(f"Intercooler lever {k_ic}", (ix_q - 0.044, cy_ic, iz_q - 0.004),
              (ix_q - 0.088, cy_ic + 0.008, iz_q + 0.022), .0046, "steel", 10)
        c.knob_sculpted(f"Intercooler knob {k_ic}", ix_q - 0.092, cy_ic + 0.009, iz_q + 0.024, .0076, .0076, .0076, "black")

    # Starboard Guarded Electrical Circuit-Breaker & Fire Extinguisher Wall Panels (wall-mounted, Y = 2.34..2.58)
    sx_b = stbd_wx(2.44, -0.02)
    c.box("Electrical breaker chassis", (sx_b, 2.440, -0.015), (.054, .195, .112), "frame", .006)
    c.box("Electrical breaker Bakelite", (sx_b - 0.026, 2.440, -0.015), (.008, .180, .098), "black", .002)
    for r_i, rz_b in enumerate((-0.044, -0.015, 0.014)):
        for c_i in range(4):
            by = 2.382 + c_i * 0.038
            c.disk("Breaker collar", (sx_b - 0.032, by, rz_b), .0065, .005, "steel", 14, (1, 0, 0))
            c.disk("Breaker plunger", (sx_b - 0.038, by, rz_b), .0044, .009,
                   "red" if (r_i == 0 and c_i in (0, 3)) else "black", 12, (1, 0, 0))

    sx_fe = stbd_wx(2.22, -0.02)
    c.box("Fire extinguisher control box", (sx_fe, 2.220, -0.020), (.050, .142, .086), "black", .005)
    for fy_fe in (2.185, 2.255):
        c.disk("Fire ext T-boss", (sx_fe - 0.026, fy_fe, -0.020), .012, .008, "brass", 16, (1, 0, 0))
        c.box("Fire ext pull T-handle", (sx_fe - 0.038, fy_fe, -0.020), (.010, .036, .012), "red", .002)

    # Co-Pilot Wall-Mounted Type A-12 Oxygen Regulator + Corrugated Hose (Y = 2.04)
    sx_o2 = stbd_wx(2.04, 0.02)
    c.box("Co-pilot oxygen regulator", (sx_o2, 2.040, 0.020), (.068, .112, .084), "oxygen_blue", .007)
    c.disk("Co-pilot oxygen dial knob", (sx_o2 - 0.036, 2.040, 0.018), .017, .012, "green", 18, (1, 0, 0))
    c.tube("Co-pilot corrugated oxygen hose", [
        (sx_o2, 1.984, 0.010), (sx_o2 - 0.008, 1.955, -0.032), (sx_o2 + 0.004, 1.930, -0.042),
    ], .0090, "rubber", 4)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: FortressShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    rings = []
    for yf in (1.94, 2.20, 2.46, 2.72, 2.88):
        ox_hi = hull_outer_x(yf, 0.02, hull_bvh) - 0.032
        ox_lo = hull_outer_x(yf, FLOOR_Z + 0.04, hull_bvh) - 0.032
        rings.append([
            (ox_hi, yf, 0.02), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.02),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.74, -0.095), (0.74, -0.095), (0.74, 0.190), (-0.74, 0.190),
    ], PANEL_Y + 0.012, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.92, 0.22), (-1.00, FLOOR_Z), (1.00, FLOOR_Z), (0.92, 0.22),
        (0.56, 0.60), (-0.56, 0.60),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="b17g_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "b17g_cockpit_atlas.png")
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
            for key in ("crinkle", "green", "frame", "floor", "quilt", "zinc", "alloy", "leather", "rubber")
        }

        c = FortressShowcaseCockpit(atlas_path, surface_maps)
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
        generate_b17_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/b17g/model/b17g_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/b17g/model/b17g_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
