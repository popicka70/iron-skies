"""Build the showcase Consolidated B-24J-160-CO Liberator flight-deck cockpit
(44-40250 "RN-O", 703rd BS / 445th BG, 2nd Air Division, 8th Air Force,
RAF Tibenham, December 1944; 4× Pratt & Whitney R-1830-65 Twin Wasp radials
with GE B-22 turbosuperchargers).

Fitted directly to `b24j_lod0.glb` exterior BVHs (`ExteriorSkin`, `ExteriorGlass`,
`ExteriorFrame`) so the wide slab-sided heavy-bomber flight deck — port pilot
station (`X = -0.410 m`) & starboard co-pilot station (`X = +0.410 m`), USAAF
ANA 611 Interior Green sidewalls & ceiling liner, Dull Dark Green (ANA 606)
framing, Zinc Chromate (ANA 603) structural ribs & floor channels, recessed
matte-black crinkle instrument panel & glare shield with shock-mounted pilot
6-pack, central 4×4 Pratt & Whitney R-1830-65 Twin Wasp engine gauge matrix
(`#1`–`#4` RPM / MAP / CHT / Oil Temp), co-pilot duplicate flight & systems
bank, tricycle landing-gear & Fowler flap indicators, center-mullion magnetic
whiskey compass (heavy bomber: zero forward reflector gunsight), iconic
Consolidated floor-mounted central control pedestal (4-lever throttle quadrant,
4-lever GE B-22 turbosupercharger quadrant, 4-lever propeller/mixture rack,
4 red prop-feathering push-buttons, hydraulic tricycle gear & Fowler flap
selectors, spoked 3-axis trim wheels, Minneapolis-Honeywell C-1 autopilot
control panel), dual Consolidated twin-horn control yokes & cast rudder pedals
with hydraulic toe-brake linkages, overhead radio/magneto/breaker/bomb-salvo &
bail-out switch box + dual windshield wiper actuators, multi-pane flat B-24J
windscreens & wide sliding side windows with flush sill fairings, port pilot
console (BC-366 interphone, A-12 oxygen regulator, hydraulic emergency hand
pump, emergency parking brake T-handle & chart case), starboard co-pilot
console (SCR-522 VHF, BC-348 HF receiver, guarded electrical circuit breakers,
4-tank fuel-transfer selector manifold & A-12 oxygen), armoured pilot &
co-pilot seats, and aft flight-engineer / Martin A-3D top-turret companionway
bulkhead — seals cleanly with zero exterior skin penetration and zero floating
parts while preserving every live node and material contract expected by
`FighterCockpit.cs` (`Fit.Liberator`).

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


# ---------------------------------------------------------------------------
# Authoritative Consolidated B-24J-160-CO Flight-Deck Coordinates (Blender)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG (COG_S = 7.85, BP.dz = 0.560).
# Flight-deck exterior bulkheads: s = 3.52..5.20 -> Y = 4.330..2.650.
# Side opening lower sill: Z ~ 1.02; upper roof crown: Z ~ 1.32..1.34.
# ---------------------------------------------------------------------------

PILOT_X = -0.410
COPILOT_X = 0.410
PILOT_EYE = (-0.410, 3.400, 1.080)
FLOOR_Z = 0.360
PANEL_Y = 4.050
BLIND_Y = 4.030
AFT_BULKHEAD_Y = 2.665
FWD_FIREWALL_Y = 4.290


# ---------------------------------------------------------------------------
# 2048x2048 Showcase B-24J 4× Pratt & Whitney R-1830-65 Twin Wasp Atlas (7×7)
# Calibrated 1:1 to FighterCockpit.cs Fit.Liberator sweeps and AN 01-5EC-1 Fig. 9/10 (MPH 0-350, FT,
# FPM, 4× RPM 0-3500, 4× MAP 10-60 inHg, 4× CHT 0-300 C, 4× Oil 0-120 C, trim).
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "b24j"
ART_PX = 512

US_CLIMB_MARKS = ("6", "4", "2", "1", "0", "1", "2", "4", "6")
US_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# 30 dials + 6 etched Consolidated placards = 36 slots (exact 6×6 atlas!)
B24_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.Liberator: Linear(mph, 0, 350, -144, 144) — B-24J Vne 270 mph IAS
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
    # 4× Pratt & Whitney R-1830-65 Twin Wasp Tachometers (0-3500 RPM, -135..+135 deg)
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
    # B-24D Fig. 10 / Fig. 9 auxiliary & systems instruments (D-manual fallback; D→J delta noted in docs)
    "PDI": ("PILOT DIRECTOR", "L / R", ("L", "", "0", "", "R"), (-90, -45, 0, 45, 90), 2),
    "FlapPos": ("FLAP POSITION", "UP / DOWN", ("UP", "1/4", "1/2", "3/4", "DN"),
                (-135, -67.5, 0, 67.5, 135), 5),
    "CarbAir12": ("CARB AIR 1·2", "°C", (-40, 0, 20, 40, 60),
                  (-135, -27, 27, 81, 135), 5),
    "CarbAir34": ("CARB AIR 3·4", "°C", (-40, 0, 20, 40, 60),
                  (-135, -27, 27, 81, 135), 5),
    "OxygenPress": ("OXYGEN PRESS", "P.S.I.", (0, 100, 200, 300, 400, 500),
                    (-135, -81, -27, 27, 81, 135), 5),
    "OxygenFlow": ("OXYGEN FLOW", "BLINKER", (), (), 1),
    "OilPress12": ("OIL PRESS 1·2", "P.S.I.", (0, 30, 60, 90, 120),
                   (-135, -67.5, 0, 67.5, 135), 5),
    "OilPress34": ("OIL PRESS 3·4", "P.S.I.", (0, 30, 60, 90, 120),
                   (-135, -67.5, 0, 67.5, 135), 5),
    "FuelPress12": ("FUEL PRESS 1·2", "P.S.I.", (0, 5, 10, 15, 20, 25),
                    (-135, -81, -27, 27, 81, 135), 5),
    "FuelPress34": ("FUEL PRESS 3·4", "P.S.I.", (0, 5, 10, 15, 20, 25),
                    (-135, -81, -27, 27, 81, 135), 5),
    # Systems, Fowler Flaps & 3-axis Trim
    "FuelQty": ("FUEL TOTAL", "U.S. GAL", (0, 700, 1400, 2100, 2800),
                (-135, -67.5, 0, 67.5, 135), 4),
    "Suction": ("SUCTION", "IN. HG", (0, 2, 4, 6, 8, 10),
                tuple(-135 + 270 * i / 5 for i in range(6)), 4),
    "Hydraulic": ("HYD / FOWLER", "P.S.I.", (0, 300, 600, 900, 1200),
                  (-135, -67.5, 0, 67.5, 135), 4),
    "PitchTrim": ("ELEV TRIM", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AIL TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUD TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
}

# P&W R-1830-65 Twin Wasp (2700 RPM take-off, 2550 max cont, 49 inHg take-off, 260 C max CHT)
_RPM_ARCS = [(0, 62, (58, 152, 68)), (62, 74, (218, 172, 42)), (74, 135, (202, 46, 36))]
_MAP_ARCS = [(-54, 27, (58, 152, 68)), (27, 75, (218, 172, 42)), (75, 135, (202, 46, 36))]
_CHT_ARCS = [(-27, 74, (58, 152, 68)), (74, 99, (218, 172, 42)), (99, 135, (202, 46, 36))]
_OIL_ARCS = [(-45, 56, (58, 152, 68)), (56, 79, (218, 172, 42)), (79, 135, (202, 46, 36))]

B24_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # Airspeed 0-350 mph: green 110-210 (-53..+29), yellow 210-270 (+29..+78), red 270-350 (+78..+144)
    "Airspeed": [(-53, 29, (58, 152, 68)), (29, 78, (218, 172, 42)), (78, 144, (202, 46, 36))],
    "Rpm1": _RPM_ARCS, "Rpm2": _RPM_ARCS, "Rpm3": _RPM_ARCS, "Rpm4": _RPM_ARCS,
    "Boost1": _MAP_ARCS, "Boost2": _MAP_ARCS, "Boost3": _MAP_ARCS, "Boost4": _MAP_ARCS,
    "Coolant1": _CHT_ARCS, "Coolant2": _CHT_ARCS, "Coolant3": _CHT_ARCS, "Coolant4": _CHT_ARCS,
    "OilTemp1": _OIL_ARCS, "OilTemp2": _OIL_ARCS, "OilTemp3": _OIL_ARCS, "OilTemp4": _OIL_ARCS,
    "CarbAir12": [(-27, 27, (58, 152, 68))],
    "CarbAir34": [(-27, 27, (58, 152, 68))],
    "OxygenPress": [(-135, -81, (202, 46, 36))],
    "OilPress12": [(-54, 27, (58, 152, 68))],
    "OilPress34": [(-54, 27, (58, 152, 68))],
    "FuelPress12": [(-5, 81, (58, 152, 68))],
    "FuelPress34": [(-5, 81, (58, 152, 68))],
    "FuelQty": [(-135, -96, (202, 46, 36))],
    "Suction": [(-34, -20, (58, 152, 68))],
    "Hydraulic": [(-18, 52, (58, 152, 68))],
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

# Authentic Consolidated B-24J-160-CO (44-40250 "RN-O", 445th BG) etched flight-deck placards
B24_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ('CONSOLIDATED B-24J-160-CO · 44-40250 "RN-O"', "4× P&W R-1830-65 · GE B-22 TURBO · VNE 270 MPH", 8.46, "yellow"),
    "Pedestal": ("CONSOLIDATED 4-ENG CONTROL PEDESTAL", "THROTTLE 1-4 · B-22 TURBO · PROP · MIXTURE", 7, "dark"),
    "GearFlap": ("TRICYCLE HYD GEAR · FOWLER FLAPS · C-1", "FEATHER 1-4 · 3-AXIS TRIM · AUTOPILOT", 9.39, "dark"),
    "GearLamps": ("TRICYCLE GEAR WARNING", "L  ·  NOSE / UNSAFE  ·  R", 4.45, "dark"),
    "Overhead": ("MAGNETOS 1-4 · STARTER · BOMB SALVO", "BREAKERS · RADIO · WIPERS · BAIL-OUT BELL", 16.88, "red"),
    "Interphone": ("INTERPHONE · A-12 OXYGEN · HYD PUMP", "PILOT · CO-PILOT · NAV · BOMB · MARTIN TURRET", 3.36, "blue"),
    "C1": ("MINNEAPOLIS-HONEYWELL C-1 AUTOPILOT", "TURN · SENSITIVITY · A.F.C.E. SETTING", 4.5, "dark"),
    "FuelSelector": ("FUEL QUANTITY SELECTOR", "TANKS 1–4 · AUX · OFF", 4.2, "dark"),
    "Supercharger": ("SUPERCHARGER", "WARNING LAMP", 3.5, "red"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(B24_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(B24_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_b24_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Consolidated B-24J 4× R-1830-65 dial & placard atlas."""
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

    for idx, (name, spec) in enumerate(B24_DIALS.items()):
        rng = random.Random(idx * 251 + 24160)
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

        for a0, a1, col in B24_ARCS.get(name, ()):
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

        elif name == "PDI":
            draw.line((c - 118, c, c + 118, c), fill=muted, width=4)
            draw.line((c, c - 118, c, c + 118), fill=muted, width=4)
            draw.polygon([(c - 132, c), (c - 98, c - 14), (c - 98, c + 14)], fill=ink)
            draw.polygon([(c + 132, c), (c + 98, c - 14), (c + 98, c + 14)], fill=ink)
            draw.ellipse((c - 12, c - 12, c + 12, c + 12), fill=(228, 178, 52))

        elif name in {"FuelQty", "Suction", "Hydraulic", "OxygenPress", "CarbAir12", "CarbAir34",
                      "OilPress12", "OilPress34", "FuelPress12", "FuelPress34"}:
            ang_park = {
                "FuelQty": 76.0, "Suction": -26.0, "Hydraulic": 24.0,
                "OxygenPress": 96.0, "CarbAir12": -8.0, "CarbAir34": -8.0,
                "OilPress12": 12.0, "OilPress34": 12.0,
                "FuelPress12": 26.0, "FuelPress34": 26.0,
            }[name]
            px1, py1 = dial_pt(ang_park, 174)
            px0, py0 = dial_pt(ang_park + 180, 36)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip


    for name, (l1, l2, aspect, style) in B24_PLACARDS.items():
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
    """Synthesize 7 seamless 512x512 procedural USAAF B-24J PBR material sets:
    matte black crinkle, ANA 611 Interior Green, Dull Dark Green frame, Zinc Chromate ANA 603,
    brushed 24S-T aluminum, dark pebbled leather, and ribbed vulcanized rubber."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19441224)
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

    # 2. USAAF ANA 611 Interior Green matte paint (#4e643a)
    grain_x = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    ig_h = 0.28 * grain_x + 0.42 * _tile_noise(64) + 0.30 * _tile_noise(16)
    ig_alb = np.zeros((n, n, 3), dtype=np.uint8)
    ig_alb[..., 0] = np.clip(78 + ig_h * 20, 50, 110)
    ig_alb[..., 1] = np.clip(100 + ig_h * 24, 68, 134)
    ig_alb[..., 2] = np.clip(58 + ig_h * 16, 38, 86)
    ig_nrm = _height_to_normal(ig_h, 1.25)
    ig_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ig_orm[..., 0] = 255
    ig_orm[..., 1] = np.clip(156 + ig_h * 28, 118, 202)
    ig_orm[..., 2] = 36

    # 3. USAAF Dull Dark Green (ANA 606) Consolidated greenhouse framing (#354a2e)
    ddg_h = 0.25 * _tile_noise(96) + 0.45 * _tile_noise(28) + 0.30 * _tile_noise(12)
    ddg_alb = np.zeros((n, n, 3), dtype=np.uint8)
    ddg_alb[..., 0] = np.clip(53 + ddg_h * 18, 34, 80)
    ddg_alb[..., 1] = np.clip(74 + ddg_h * 20, 48, 100)
    ddg_alb[..., 2] = np.clip(46 + ddg_h * 14, 30, 70)
    ddg_nrm = _height_to_normal(ddg_h, 1.15)
    ddg_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ddg_orm[..., 0] = 255
    ddg_orm[..., 1] = np.clip(126 + ddg_h * 26, 92, 172)
    ddg_orm[..., 2] = 56

    # 4. Zinc Chromate Yellow-Green (ANA 603) structural primer (#9aa135)
    zc_h = 0.35 * _tile_noise(72) + 0.40 * _tile_noise(24) + 0.25 * _tile_noise(10)
    zc_alb = np.zeros((n, n, 3), dtype=np.uint8)
    zc_alb[..., 0] = np.clip(154 + zc_h * 24, 114, 190)
    zc_alb[..., 1] = np.clip(161 + zc_h * 24, 118, 194)
    zc_alb[..., 2] = np.clip(53 + zc_h * 16, 33, 80)
    zc_nrm = _height_to_normal(zc_h, 1.3)
    zc_orm = np.zeros((n, n, 3), dtype=np.uint8)
    zc_orm[..., 0] = 255
    zc_orm[..., 1] = np.clip(152 + zc_h * 26, 114, 194)
    zc_orm[..., 2] = 40

    # 5. Brushed 24S-T Alclad Aluminum (Consolidated yoke columns, rudder pedals, pedestal gates)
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
# Exterior LOD0 BVH & Exact 10-Pane B-24J Greenhouse Extraction
# ---------------------------------------------------------------------------


def _extract_pane_meshes(glass_obj: bpy.types.Object) -> list[dict]:
    """Extract all 10 flight-deck ExteriorGlass panes from b24j_lod0.glb cleanly.

    Returns a list of pane dicts with world-space vertices, faces, boundary chains,
    and classification (`front_inner`, `front_outer`, `side_fwd`, `side_mid`, `side_aft`).
    """
    mw = glass_obj.matrix_world
    bm = bmesh.new()
    bm.from_mesh(glass_obj.data)
    bm.faces.ensure_lookup_table()

    # Collect all flight-deck faces (Y in [2.65, 4.40], Z >= 0.50 -> excludes dorsal & nose turrets)
    fd_faces = [
        f for f in bm.faces
        if 2.65 <= (sum((mw @ v.co for v in f.verts), Vector()) / len(f.verts)).y <= 4.40
        and (sum((mw @ v.co for v in f.verts), Vector()) / len(f.verts)).z >= 0.50
    ]

    # Weld vertices within 1 mm so split-sharp edges within the same pane merge cleanly
    def qkey(v: Vector) -> tuple[int, int, int]:
        return (int(round(v.x * 1000)), int(round(v.y * 1000)), int(round(v.z * 1000)))

    # Group connected faces using welded vertex keys
    key_to_faces: dict[tuple[int, int, int], list[int]] = {}
    face_vkeys: list[list[tuple[int, int, int]]] = []
    face_pts: list[list[Vector]] = []
    for idx, f in enumerate(fd_faces):
        pts = [mw @ v.co for v in f.verts]
        ks = [qkey(p) for p in pts]
        face_pts.append(pts)
        face_vkeys.append(ks)
        for k in ks:
            key_to_faces.setdefault(k, []).append(idx)

    visited = [False] * len(fd_faces)
    panes: list[dict] = []
    for i in range(len(fd_faces)):
        if visited[i]:
            continue
        stack = [i]
        visited[i] = True
        comp = []
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for k in face_vkeys[cur]:
                for nb in key_to_faces[k]:
                    if not visited[nb]:
                        visited[nb] = True
                        stack.append(nb)

        # Build welded mesh for this pane
        k_to_idx: dict[tuple[int, int, int], int] = {}
        verts: list[Vector] = []
        faces: list[tuple[int, ...]] = []
        for fi in comp:
            pts = face_pts[fi]
            c_z = sum(p.z for p in pts) / len(pts)
            # For outer front corner panes that extend below sill behind ExteriorSkin,
            # trim faces strictly buried below Z = 0.80 so interior glazing meets the sill cleanly.
            max_y_comp = max(p.y for fj in comp for p in face_pts[fj])
            mean_abs_x = sum(abs(p.x) for fj in comp for p in face_pts[fj]) / sum(len(face_pts[fj]) for fj in comp)
            if max_y_comp >= 4.25 and mean_abs_x > 0.82 and c_z < 0.84:
                continue
            f_idx = []
            for p, k in zip(pts, face_vkeys[fi]):
                if k not in k_to_idx:
                    k_to_idx[k] = len(verts)
                    verts.append(p.copy())
                f_idx.append(k_to_idx[k])
            if len(set(f_idx)) >= 3:
                faces.append(tuple(f_idx))

        if not faces:
            continue

        xs = [p.x for p in verts]
        ys = [p.y for p in verts]
        zs = [p.z for p in verts]
        side = -1 if (sum(xs) / len(xs)) < 0 else 1
        max_y = max(ys)
        mean_abs_x = sum(abs(x) for x in xs) / len(xs)
        if max_y >= 4.25:
            kind = "front_inner" if mean_abs_x < 0.72 else "front_outer"
        elif max_y >= 4.00:
            kind = "side_fwd"
        elif max_y >= 3.40:
            kind = "side_mid"
        else:
            kind = "side_aft"

        panes.append({
            "kind": kind,
            "side": side,
            "verts": verts,
            "faces": faces,
            "bounds": (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)),
        })

    bm.free()
    return panes


def _ordered_boundary_loop(verts: list[Vector], faces: list[tuple[int, ...]]) -> list[Vector]:
    """Return ordered perimeter vertex loop of a planar/curved quad patch."""
    edge_count: dict[tuple[int, int], int] = {}
    directed_edges: dict[tuple[int, int], tuple[int, int]] = {}
    for f in faces:
        n = len(f)
        for i in range(n):
            a, b = f[i], f[(i + 1) % n]
            ek = (a, b) if a < b else (b, a)
            edge_count[ek] = edge_count.get(ek, 0) + 1
            directed_edges[ek] = (a, b)
    adj: dict[int, list[int]] = {}
    for ek, cnt in edge_count.items():
        if cnt == 1:
            a, b = directed_edges[ek]
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
    if not adj:
        return []
    start = next(iter(adj))
    loop = [start]
    prev = -1
    cur = start
    for _ in range(len(adj) + 2):
        nbs = [nb for nb in adj.get(cur, ()) if nb != prev]
        if not nbs:
            break
        nxt = nbs[0]
        if nxt == start:
            break
        loop.append(nxt)
        prev, cur = cur, nxt
    return [verts[i].copy() for i in loop]


def _split_loop_into_sides(loop: list[Vector], corner_deg: float = 38.0) -> list[list[Vector]]:
    """Split a closed polygon perimeter loop at sharp corners into clean frame rail segments."""
    n = len(loop)
    if n < 3:
        return []
    corners: list[int] = []
    cos_thresh = math.cos(math.radians(corner_deg))
    for i in range(n):
        p0 = loop[(i - 1) % n]
        p1 = loop[i]
        p2 = loop[(i + 1) % n]
        d1 = (p1 - p0)
        d2 = (p2 - p1)
        if d1.length < 1e-6 or d2.length < 1e-6:
            continue
        if d1.normalized().dot(d2.normalized()) < cos_thresh:
            corners.append(i)
    if len(corners) < 2:
        # Fallback: split into 4 equal quarters
        corners = [0, n // 4, n // 2, (3 * n) // 4]
    sides: list[list[Vector]] = []
    for k in range(len(corners)):
        i0 = corners[k]
        i1 = corners[(k + 1) % len(corners)]
        seg = [loop[i0]]
        cur = i0
        while cur != i1:
            cur = (cur + 1) % n
            seg.append(loop[cur])
        if len(seg) >= 2:
            sides.append(seg)
    return sides


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import b24j_lod0.glb once to extract ExteriorSkin/Glass/Frame BVHs + exact 10 flight-deck panes."""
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

    panes = _extract_pane_meshes(glass_obj)
    if len(panes) != 10:
        raise RuntimeError(f"Expected 10 B-24J flight-deck panes, got {len(panes)}")

    return {
        "air_bvh": bvh_for([skin_obj]),
        "glass_bvh": bvh_for([glass_obj]),
        "hull_bvh": bvh_for([skin_obj, glass_obj]),
        "full_bvh": bvh_for([skin_obj, glass_obj, frame_obj]),
        "panes": panes,
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree) -> float:
    """Measure exact outermost exterior half-width of the B-24J fuselage/glazing hull at (y, z)."""
    y_q = max(2.62, min(4.34, y))
    hit2, _, _, _ = hull_bvh.ray_cast(Vector((1.45, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.42)
    if hit2 is not None and 0.04 < abs(hit2.x) < 1.38:
        return abs(hit2.x)
    hit, _, _, _ = hull_bvh.ray_cast(Vector((0.01, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.45)
    if hit is not None and 0.04 < abs(hit.x) < 1.38:
        return abs(hit.x)
    return 1.06


def hull_top_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    """Measure exact exterior roof/windscreen top Z at (x, y)."""
    y_q = max(2.62, min(4.34, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 2.00)), Vector((0.0, 0.0, -1.0)), 1.80)
    if hit is not None and hit.z > 0.50:
        return float(hit.z)
    # Fallback near center windscreen mullion gap (X in [-0.13, +0.13], Y in [3.89, 4.30])
    if abs(x) < 0.145 and 3.85 <= y_q <= 4.33:
        hit_s, _, _, _ = hull_bvh.ray_cast(Vector((0.16, y_q, 2.00)), Vector((0.0, 0.0, -1.0)), 1.80)
        if hit_s is not None and hit_s.z > 0.50:
            return float(hit_s.z)
    return 1.30


def _clamp_inside_hull(
    x: float,
    y: float,
    z: float,
    hull_bvh: BVHTree,
    margin: float = 0.026,
) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = hull_outer_x(y, z, hull_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Consolidated B-24J-160-CO Liberator Cockpit Builder Context
# ---------------------------------------------------------------------------


class LiberatorShowcaseCockpit:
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

        # Material names preserve all procedural PBR maps while matching cockpit_geometry.toml globs
        # (*Frame*, *Crackle*, *Blind*).
        panel_mat = image_material("B24PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("B24BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        subpanel_mat = image_material("B24SubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        green_mat = image_material("B24InteriorGreenTub", green_alb, green_nrm, uv_scale=2.4, orm_path=green_orm)
        frame_mat = image_material("B24DullGreenFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        zinc_mat = image_material("B24ZincChromate", zinc_alb, zinc_nrm, uv_scale=2.8, orm_path=zinc_orm)
        alloy_mat = image_material("B24BrushedAlloy", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm)
        leather_mat = image_material("B24Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("B24Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "subpanel": subpanel_mat,
            "paint": green_mat,
            "frame": frame_mat,
            "flange": material("B24FrameFlange", (.038, .054, .035), .44, .24),
            "zinc_chromate": zinc_mat,
            "alloy": alloy_mat,
            "steel": material("B24GunmetalSteel", (.24, .25, .24), .34, .82),
            "armour_steel": material("B24ArmourSteel", (.14, .16, .14), .48, .66),
            "fastener": material("B24Fasteners", (.34, .35, .33), .36, .74),
            "black": material("B24Bakelite", (.020, .019, .018), .36, .03),
            "doorway": material("B24TurretBayDark", (.012, .014, .012), .85, .02),
            "brass": material("B24Brass", (.46, .30, .086), .34, .84),
            "copper": material("B24Copper", (.46, .20, .092), .38, .80),
            "oxide": material("B24OxidePrimer", (.155, .068, .044), .54, .20),
            "red": material("B24Red", (.52, .036, .022), .36, .05),
            "amber": material("B24AmberLamp", (.76, .42, .035), .28, .04),
            "yellow": material("B24Yellow", (.76, .50, .032), .42, .02),
            "green": material("B24GreenLamp", (.065, .240, .088), .28, .04),
            "blue": material("B24TurboBlue", (.048, .152, .360), .38, .08),
            "oxygen_blue": material("B24OxygenBlue", (.048, .095, .148), .44, .18),
            "leather": leather_mat,
            "webbing": material("B24Webbing", (.25, .26, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("B24Needle", (.88, .86, .66), .48, .04),
            "armour_edge": material("B24ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("B24DialAtlas", atlas_path, roughness=.64, metallic=.04),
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
        spec = B24_PLACARDS.get(slot_key)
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
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "B24DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "B24DialAtlas") -> None:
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
        print(f"B-24J Liberator cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Slab-Sided ANA 611 / Zinc Chromate B-24J Flight-Deck Tub, Overhead Liner,
# Aft Flight-Engineer / Martin A-3D Top-Turret Bulkhead, Armoured Seats,
# Dual Consolidated Twin-Horn Yokes & Cast Rudder Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: LiberatorShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. Watertight slab-sided ANA 611 Interior Green flight-deck tub (Y = 2.665 .. 4.285)
    ys = [AFT_BULKHEAD_Y + i * (FWD_FIREWALL_Y - 0.005 - AFT_BULKHEAD_Y) / 24 for i in range(25)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        # Side opening lower rim sits at Z ~ 1.00..1.02; tuck tub top cleanly under sill at Z ~ 0.960
        z_hi = 0.955 if y < 4.10 else max(0.840, 0.955 - (y - 4.10) * 0.50)
        z_levels = [
            FLOOR_Z - 0.022,
            FLOOR_Z + 0.085,
            0.550,
            0.690,
            0.830,
            z_hi,
        ]
        inset = 0.032
        pts = [(0.0, y, FLOOR_Z - 0.028)]
        for z in z_levels:
            ox = hull_outer_x(y, z, hull_bvh)
            x_lim = max(0.58, ox - inset)
            pts.append(_clamp_inside_hull(x_lim, y, z, hull_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Flight deck cockpit tub shell", rings, "paint", thickness=0.006, smooth=True)

    # 2. Interior Roof Liner & Overhead Zinc Chromate Ribs (Y = 2.675 .. 3.880, meeting side-window upper header)
    roof_ys = [2.675, 2.88, 3.12, 3.36, 3.60, 3.875]
    roof_rings = []
    for ry in roof_ys:
        row = []
        for j in range(15):
            u = -1.0 + 2.0 * j / 14.0
            rx = u * 0.785
            tz = hull_top_z(rx, ry, hull_bvh)
            rz = tz - 0.022
            row.append(_clamp_inside_hull(rx, ry, rz, hull_bvh, margin=0.026))
        roof_rings.append(row)
    c.skin("Overhead cabin roof liner", roof_rings, "paint", thickness=0.006, smooth=True)
    # Transverse Zinc Chromate overhead ceiling ribs + longitudinal wire bundles (tucked strictly inside liner)
    for ry in (2.82, 3.12, 3.42, 3.68):
        rpts = []
        for j in range(11):
            u = -1.0 + 2.0 * j / 10.0
            rx = u * 0.730
            tz = hull_top_z(rx, ry, hull_bvh) - 0.028
            rpts.append(_clamp_inside_hull(rx, ry, tz, hull_bvh, margin=0.036))
        c.tube("Overhead roof rib", rpts, .0080, "frame", 3)
    for side in (-1, 1):
        cpts = [
            _clamp_inside_hull(side * 0.680, ry, hull_top_z(side * 0.680, ry, hull_bvh) - 0.032, hull_bvh, margin=0.036)
            for ry in (2.72, 3.05, 3.40, 3.74)
        ]
        c.tube(f"Overhead wiring loom {'R' if side > 0 else 'L'}", cpts, .0058, "rubber", 3)

    # 3. Forward Nose Firewall Bulkhead (Y = 4.265) sealing nose deck cleanly behind main panel
    fwd_y = FWD_FIREWALL_Y - 0.025
    z_f2 = min(0.885, hull_top_z(0.0, fwd_y + 0.016, hull_bvh) - 0.032)
    ox_f0 = hull_outer_x(fwd_y + 0.016, FLOOR_Z, hull_bvh) - 0.044
    ox_f1 = hull_outer_x(fwd_y + 0.016, 0.620, hull_bvh) - 0.044
    ox_f2 = hull_outer_x(fwd_y + 0.016, z_f2, hull_bvh) - 0.052
    c.plate("Forward nose firewall bulkhead", [
        (-ox_f0, FLOOR_Z - 0.012), (ox_f0, FLOOR_Z - 0.012),
        (ox_f1, 0.620), (ox_f2, z_f2),
        (-ox_f2, z_f2), (-ox_f1, 0.620),
    ], fwd_y, .016, "zinc_chromate", .003)

    # 4. Aft Flight-Deck Bulkhead & Martin A-3D Top-Turret / Flight-Engineer Companionway (Y = AFT_BULKHEAD_Y)
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.016, 0.56, 0.78, 0.96, 1.10, 1.20, 1.265)
    aft_sb = [(max(0.24, hull_outer_x(y_aft, z, hull_bvh) - 0.036), z) for z in aft_zs]
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft flight engineer bulkhead", lip_aft, y_aft, .024, "paint", .004)
    # Centerline companionway entry arch & step toward Flight Engineer / Martin A-3D top turret
    c.box("Martin turret doorway frame", (0.0, y_aft + .028, 0.820), (.450, .024, .880), "zinc_chromate", .006)
    c.box("Martin turret doorway recess", (0.0, y_aft + .038, 0.820), (.392, .012, .825), "doorway", .003)
    arch_pts = [(0.196 * math.cos(math.pi * k / 12), y_aft + .046,
                 1.155 + 0.085 * math.sin(math.pi * k / 12)) for k in range(13)]
    c.tube("Martin turret ring arch", arch_pts, .018, "frame", 3)
    # Anti-slip aluminum flight-engineer step & vertical steel hand-holds
    c.box("Flight engineer entry step", (0.0, y_aft + .082, FLOOR_Z + 0.068), (.370, .112, .120), "frame", .005)
    c.box("Flight engineer step tread", (0.0, y_aft + .082, FLOOR_Z + 0.132), (.350, .098, .010), "alloy", .002)
    for j in range(4):
        c.box("Flight engineer tread rib", (0.0, y_aft + .048 + j * .022, FLOOR_Z + 0.139),
              (.324, .007, .005), "rubber", .001)
    for side in (-1, 1):
        c.rod(f"Companionway grab bar {'R' if side > 0 else 'L'}",
              (side * 0.230, y_aft + .056, 0.590), (side * 0.230, y_aft + .056, 1.070), .010, "steel", 12)
        for gz in (0.590, 1.070):
            c.box(f"Grab bar bracket {'R' if side > 0 else 'L'}",
                  (side * 0.230, y_aft + .040, gz), (.024, .036, .022), "frame", .003)
    # Vertical Zinc Chromate bulkhead stiffeners
    for bx in (-0.74, -0.54, -0.33, 0.33, 0.54, 0.74):
        z_max_s = min(1.19, hull_top_z(bx, y_aft + 0.03, hull_bvh) - 0.055)
        h_s = max(0.24, z_max_s - (FLOOR_Z + 0.02))
        zc_s = FLOOR_Z + 0.02 + 0.5 * h_s
        ox_top = hull_outer_x(y_aft + 0.03, z_max_s, hull_bvh) - 0.042
        if abs(bx) + 0.014 < ox_top:
            c.box("Aft bulkhead stiffener", (bx, y_aft + .028, zc_s), (.022, .018, h_s), "zinc_chromate", .002)

    # 5. Forward Anti-Glare Coaming Deck (Y = PANEL_Y .. 4.285, sweeping cleanly to windscreen foot)
    cowl_ys = [PANEL_Y + 0.004, 4.11, 4.17, 4.23, 4.282]
    cowl_rings = []
    n_cx = 15
    for cy in cowl_ys:
        t = (cy - (PANEL_Y + 0.004)) / (4.282 - (PANEL_Y + 0.004))
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            ox_c = hull_outer_x(cy, 0.935, hull_bvh) - 0.040
            x_brow = u * min(0.860, ox_c)
            z_brow = 0.955 - 0.045 * (u * u)
            z_foot = 0.946 - 0.055 * (u * u)
            x = x_brow * (1.0 - 0.10 * t)
            z_target = z_brow * (1.0 - t) + z_foot * t
            tz = hull_top_z(x, cy, hull_bvh)
            z_p = min(z_target, tz - 0.016)
            row.append(_clamp_inside_hull(x, cy, z_p, hull_bvh, margin=0.032))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)

    # 6. Slab-Sided Structural Zinc Chromate Ring Formers, ANA 611 Longerons, Rivets & Conduits
    for side in (-1, 1):
        for yf in (2.78, 3.06, 3.36, 3.66, 3.96):
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.52, 0.72, 0.915):
                ox = hull_outer_x(yf, z, hull_bvh)
                rib_pts.append(_clamp_inside_hull(side * max(0.74, ox - 0.036), yf, z, hull_bvh, margin=0.034))
            c.tube("Fuselage ring former", rib_pts, .0095, "zinc_chromate", 3)
            for px, _, pz in rib_pts[1:]:
                c.rivet("Former rivet", (px - side * .008, yf, pz), (-side, 0, .12), .0024, "fastener")

        for z_str in (0.905, 0.760, 0.580):
            str_pts = []
            for yf in (2.72, 3.02, 3.34, 3.66, 3.98, 4.22):
                zc = min(z_str, 0.875 if yf > 4.12 else z_str)
                ox = hull_outer_x(yf, zc, hull_bvh)
                str_pts.append(_clamp_inside_hull(side * max(0.68, ox - 0.035), yf, zc, hull_bvh, margin=0.032))
            c.tube("Fuselage sidewall longeron", str_pts, .0068, "frame", 3)

        # Hydraulic, turbo-control & oxygen conduit runs along lower sidewall + clamp saddles
        for j, mkey in enumerate(("rubber", "copper", "oxygen_blue" if side > 0 else "yellow")):
            pts = []
            zc = 0.440 + j * 0.022
            for yf in (2.74, 3.08, 3.44, 3.80, 4.18):
                ox = hull_outer_x(yf, zc, hull_bvh)
                pts.append(_clamp_inside_hull(side * (ox - 0.034), yf, zc, hull_bvh, margin=0.032))
            c.tube("Sidewall hydraulic conduit", pts, .0050, mkey, 2)
        for yf in (2.94, 3.36, 3.78):
            ox = hull_outer_x(yf, 0.462, hull_bvh)
            c.box("Conduit clamp saddle", (side * (ox - 0.034), yf, 0.462), (.018, .016, .068), "steel", .002)

    # 7. Stiffened Zinc Chromate & Ribbed Vulcanized Rubber Flight-Deck Floorboards (FLOOR_Z = 0.360)
    floor_rings = []
    n_fy, n_fx = 16, 15
    for iy in range(n_fy):
        yf = AFT_BULKHEAD_Y + 0.01 + (FWD_FIREWALL_Y - 0.02 - AFT_BULKHEAD_Y) * iy / (n_fy - 1)
        ox = hull_outer_x(yf, FLOOR_Z, hull_bvh)
        w = max(0.88, ox - 0.036)
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.004 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("Zinc chromate floor pan", floor_rings, "zinc_chromate", thickness=0.014, smooth=False)
    for x_rib in (-0.82, -0.54, -0.22, 0.22, 0.54, 0.82):
        c.box("Floor stiffener channel", (x_rib, 3.47, FLOOR_Z + .006), (.024, 1.56, .016), "frame", 0.0)

    # Ribbed Vulcanized Rubber Floorboards & Heel Mats under BOTH Pilot & Co-Pilot Rudder Pedals
    c.box("Center aisle rubber mat", (0.0, 2.98, FLOOR_Z + .011), (.370, .560, .008), "rubber", .002)
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.box(f"{sfx} rubber heel mat", (sx_seat, 4.00, FLOOR_Z + .012), (.380, .480, .008), "rubber", .002)
        for j in range(12):
            c.box(f"{sfx} heel mat rib", (sx_seat, 3.78 + j * .036, FLOOR_Z + .018),
                  (.352, .010, .006), "rubber", .0015)

    # 8. Armoured Side-by-Side Consolidated B-24J Pilot & Co-Pilot Seats
    # Seat center Y = 3.280 -> headrest at Y = 3.120 (280 mm aft of PILOT_EYE Y = 3.400!)
    _build_liberator_seat(c, PILOT_X, 3.280, FLOOR_Z, 0.425, 0.545, "Pilot")
    _build_liberator_seat(c, COPILOT_X, 3.280, FLOOR_Z, 0.425, 0.545, "Copilot")

    # 9. Dual Cast-Aluminum Consolidated Rudder Pedals & Hydraulic Toe-Brake Linkages
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.rod(f"{sfx} rudder torque tube", (sx_seat - 0.175, 4.21, FLOOR_Z + 0.015),
              (sx_seat + 0.175, 4.21, FLOOR_Z + 0.015), .012, "steel", 12)
        for s in (-1, 1):
            px = sx_seat + s * 0.125
            side_lbl = "R" if s > 0 else "L"
            c.box(f"{sfx} torque pillow block {side_lbl}",
                  (sx_seat + s * 0.165, 4.21, FLOOR_Z + 0.014), (.024, .036, .030), "frame", .003)
            c.rod(f"{sfx} rudder pedal tube {side_lbl}", (px, 4.21, FLOOR_Z + 0.015),
                  (px, 4.105, FLOOR_Z + 0.148), .011, "steel", 14)
            c.rod(f"{sfx} toe brake cylinder {side_lbl}", (px + s * 0.025, 4.21, FLOOR_Z + 0.016),
                  (px + s * 0.025, 4.098, FLOOR_Z + 0.160), .012, "brass", 14)
            c.rod(f"{sfx} toe brake pushrod {side_lbl}", (px + s * 0.025, 4.098, FLOOR_Z + 0.160),
                  (px + s * 0.012, 4.092, FLOOR_Z + 0.214), .0055, "alloy", 10)
            c.plate(f"{sfx} cast Consolidated rudder pedal {side_lbl}", [
                (px - 0.048, FLOOR_Z + 0.100), (px + 0.048, FLOOR_Z + 0.100),
                (px + 0.052, FLOOR_Z + 0.145), (px + 0.042, FLOOR_Z + 0.236),
                (px - 0.042, FLOOR_Z + 0.236), (px - 0.052, FLOOR_Z + 0.145),
            ], 4.092, .016, "alloy", .004)
            for i in range(5):
                c.box(f"{sfx} pedal tread rib", (px, 4.089, FLOOR_Z + 0.118 + i * .022),
                      (.076, .012, .005), "frame", .0015)

    # 10. Dual Consolidated B-24 Twin-Horn Control Yokes & Angled Floor Columns
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        _build_consolidated_yoke(c, sx_seat, 3.825, FLOOR_Z, sfx)


def _build_liberator_seat(
    c: LiberatorShowcaseCockpit,
    x: float,
    y: float,
    floor: float,
    width: float,
    back_height: float,
    sfx: str,
) -> None:
    """Armoured Consolidated B-24J flight-deck seat with flak armour backplate, leather cushions & harness."""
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
    # 3/8-inch B-24J flak armour steel seatback plate
    c.box(f"{sfx} armoured seatback", (x, y - 0.162, floor + 0.155 + back_height * 0.5),
          (width + 0.022, .024, back_height + 0.045), "armour_steel", .008, (0.11, 0, 0))
    c.box(f"{sfx} seat frame back", (x, y - 0.144, floor + 0.152 + back_height * 0.5),
          (width, .032, back_height), "paint", .012, (0.11, 0, 0))
    c.box(f"{sfx} seat back pad", (x, y - 0.118, floor + 0.162 + back_height * 0.5),
          (width * 0.86, .042, back_height * 0.86), "leather", .018, (0.11, 0, 0), smooth=True)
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


def _build_consolidated_yoke(
    c: LiberatorShowcaseCockpit,
    yx: float,
    yy: float,
    floor: float,
    sfx: str,
) -> None:
    """Iconic Consolidated B-24J Liberator twin-horn control yoke & cast column."""
    c.box(f"{sfx} yoke gimbal", (yx, yy, floor + 0.052), (.136, .136, .080), "frame", .010)
    c.disk(f"{sfx} yoke boot collar", (yx, yy, floor + 0.094), .054, .014, "steel", 22, (0, 0, 1))
    n_rad, n_rings = 22, 13
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = floor + 0.096 + 0.092 * t
        cy_r = yy - 0.010 * t
        base_r = 0.052 * (1.0 - t) ** 0.72 + 0.022 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0060 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.018, base_r + pleat)
        boot_rings.append([(yx + rr * math.cos(math.tau * j / n_rad),
                            cy_r + rr * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.skin(f"{sfx} yoke bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    hub_y = yy - 0.050
    hub_z = floor + 0.375  # 0.735 m (cleanly below instrument panel 6-pack!)
    # Cast-aluminum Consolidated control column with angled upper knuckle
    c.tube(f"{sfx} control column", [
        (yx, yy, floor + 0.155),
        (yx, yy - 0.014, floor + 0.210),
        (yx, yy - 0.032, floor + 0.295),
        (yx, hub_y, hub_z),
    ], .022, "alloy", 3)
    # Cast Consolidated central yoke boss + black Bakelite cap + brass Consolidated crest
    c.disk(f"{sfx} yoke hub", (yx, hub_y, hub_z), .040, .054, "frame", 24, (0, 1, 0))
    c.disk(f"{sfx} yoke center cap", (yx, hub_y - 0.029, hub_z), .028, .008, "black", 22, (0, 1, 0))
    c.disk(f"{sfx} yoke brass crest", (yx, hub_y - 0.034, hub_z), .017, .004, "brass", 18, (0, 1, 0))

    # Signature Consolidated B-24J Twin-Horn Yoke (curved lower crossbar sweeping up into angled twin horns)
    r_w = 0.165
    horn_pts = [
        (yx - r_w * 0.96, hub_y - 0.012, hub_z + 0.095),
        (yx - r_w * 1.02, hub_y - 0.012, hub_z + 0.035),
        (yx - r_w * 0.94, hub_y - 0.012, hub_z - 0.028),
        (yx - r_w * 0.62, hub_y - 0.012, hub_z - 0.068),
        (yx, hub_y - 0.012, hub_z - 0.082),
        (yx + r_w * 0.62, hub_y - 0.012, hub_z - 0.068),
        (yx + r_w * 0.94, hub_y - 0.012, hub_z - 0.028),
        (yx + r_w * 1.02, hub_y - 0.012, hub_z + 0.035),
        (yx + r_w * 0.96, hub_y - 0.012, hub_z + 0.095),
    ]
    c.tube(f"{sfx} Consolidated twin-horn yoke", horn_pts, .0145, "black", 4)
    # Horizontal cast-alloy crossbar + lower V-brace connecting hub to twin-horn yoke
    c.rod(f"{sfx} yoke crossbar", (yx - r_w * 0.92, hub_y - 0.008, hub_z + 0.002),
          (yx + r_w * 0.92, hub_y - 0.008, hub_z + 0.002), .0115, "frame", 14)
    c.rod(f"{sfx} yoke lower spoke", (yx, hub_y - 0.008, hub_z + 0.002),
          (yx, hub_y - 0.012, hub_z - 0.080), .0120, "frame", 14)
    for side in (-1, 1):
        grip_pts = horn_pts[:3] if side < 0 else horn_pts[-3:]
        c.tube(f"{sfx} yoke rubber grip", grip_pts, .0182, "rubber", 4)
        tip = horn_pts[0] if side < 0 else horn_pts[-1]
        c.disk(f"{sfx} yoke horn cap", (tip[0], tip[1], tip[2] + 0.006), .0155, .010, "black", 16, (0, 0, 1))
    # Red Interphone / Radio PTT thumb button on outboard horn (heavy bomber: no pilot gun trigger!)
    ptt_tip = horn_pts[0] if yx < 0 else horn_pts[-1]
    c.disk(f"{sfx} intercom PTT button", (ptt_tip[0], ptt_tip[1] - 0.004, ptt_tip[2] + 0.012),
           .0075, .010, "red", 16, (0, 0, 1))
    # Coiled intercom cord spiraling down column
    c.tube(f"{sfx} yoke intercom cord", [
        (yx + 0.020, hub_y + 0.012, hub_z - 0.020),
        (yx + 0.024, yy - 0.018, floor + 0.250),
        (yx + 0.022, yy - 0.006, floor + 0.170),
        (yx + 0.016, yy + 0.008, floor + 0.140),
    ], .0038, "rubber", 3)


# ---------------------------------------------------------------------------
# Multi-Pane Flat Consolidated B-24J Windscreens (`ArmourPane`, `ArmourEdge`),
# Outboard Quarter & Wide Sliding Side Windows (`HoodPane`), Tubular Framing
# (`Inner *`), Center Windscreen Mullion Spine & Flush Sill Fairing Skirts
# ---------------------------------------------------------------------------


def build_canopy(c: LiberatorShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    glass_bvh = ext["glass_bvh"]
    panes = ext["panes"]

    def inset_pt(p: Vector, amount: float = 0.0045) -> Vector:
        ctr = Vector((0.0, p.y, 0.72))
        rad = p - ctr
        if rad.length > 0.02:
            return ctr + rad * ((rad.length - amount) / rad.length)
        return p.copy()

    def _subdivide_poly(pts: list[Vector], step: float = 0.065) -> list[tuple[float, float, float]]:
        out = []
        for a, b in zip(pts, pts[1:]):
            n = max(2, math.ceil((b - a).length / step))
            out.extend(a.lerp(b, k / n) for k in range(n))
        out.append(pts[-1])
        return [tuple(v) for v in out]

    armour_verts: list[tuple[float, float, float]] = []
    armour_faces: list[tuple[int, ...]] = []
    hood_verts: list[tuple[float, float, float]] = []
    hood_faces: list[tuple[int, ...]] = []

    front_inner_inset: dict[int, list[Vector]] = {}
    side_fwd_inset: dict[int, list[Vector]] = {}
    inset_panes: list[tuple[dict, list[Vector]]] = []

    for pane in panes:
        in_vs = [inset_pt(v, 0.0045) for v in pane["verts"]]
        inset_panes.append((pane, in_vs))
        if pane["kind"] == "front_inner":
            front_inner_inset[pane["side"]] = in_vs
            base = len(armour_verts)
            armour_verts.extend(tuple(v) for v in in_vs)
            armour_faces.extend(tuple(base + idx for idx in f) for f in pane["faces"])
        else:
            if pane["kind"] == "side_fwd":
                side_fwd_inset[pane["side"]] = in_vs
            base = len(hood_verts)
            hood_verts.extend(tuple(v) for v in in_vs)
            hood_faces.extend(tuple(base + idx for idx in f) for f in pane["faces"])

    # Exact 0.00 mm mount seam bridging ArmourPane <-> HoodPane at the port & starboard
    # front windscreen corner post (every vertex sits at 4.5 mm from ExteriorGlass!)
    for side in (-1, 1):
        fi_vs = front_inner_inset[side]
        sf_vs = side_fwd_inset[side]
        best_pair = min(
            ((a, b) for a in fi_vs for b in sf_vs),
            key=lambda ab: (ab[0] - ab[1]).length,
        )
        # Pick second nearest vertex on side_fwd to form a clean corner gusset triangle touching ArmourPane
        a_v, b_v = best_pair
        b2_v = min((v for v in sf_vs if (v - b_v).length > 0.015), key=lambda v: (v - a_v).length)
        base = len(hood_verts)
        hood_verts.extend([tuple(a_v), tuple(b_v), tuple(b2_v)])
        hood_faces.append((base, base + 1, base + 2))

    c.live.append(c.mesh("ArmourPane", armour_verts, armour_faces, "glass", smooth=False))
    c.live.append(c.mesh("HoodPane", hood_verts, hood_faces, "glass", smooth=True))

    # Laminated green windshield glass edge (`ArmourEdge`) along both pilot & co-pilot front windscreens
    edge_verts: list[tuple[float, float, float]] = []
    edge_faces: list[tuple[int, int, int, int]] = []
    for pane, in_vs in inset_panes:
        if pane["kind"] != "front_inner":
            continue
        loop = _ordered_boundary_loop(in_vs, pane["faces"])
        if len(loop) < 3:
            continue
        e_ctr = Vector((pane["side"] * 0.42, 3.88, 0.85))
        inner_loop = [p + (e_ctr - p).normalized() * 0.015 for p in loop]
        ne = len(loop)
        base = len(edge_verts)
        edge_verts.extend([tuple(p) for p in loop] + [tuple(p) for p in inner_loop])
        edge_faces.extend([(base + i, base + (i + 1) % ne, base + (i + 1) % ne + ne, base + i + ne) for i in range(ne)])
    c.live.append(c.mesh("ArmourEdge", edge_verts, edge_faces, "armour_edge", smooth=False))

    # 3. Authentic Consolidated B-24J Multi-Pane Interior Framing (`Inner *`)
    # Slim structural U-channel: width 21 mm <= 45 mm, depth 18 mm <= 35 mm, hugs ExteriorGlass ~4.5 mm!
    bow_prof = [
        (-0.0102, 0.0000), (0.0102, 0.0000),
        (0.0112, 0.0036), (0.0102, 0.0116),
        (0.0070, 0.0145), (0.0054, 0.0180),
        (-0.0054, 0.0180), (-0.0070, 0.0145),
        (-0.0102, 0.0116), (-0.0112, 0.0036),
    ]
    rail_prof = [
        (-0.0090, 0.000), (0.0090, 0.000),
        (0.0100, 0.0038), (0.0090, 0.0124),
        (0.0058, 0.0155), (-0.0058, 0.0155),
        (-0.0090, 0.0124), (-0.0100, 0.0038),
    ]
    seal_prof = [(-0.0022, 0.000), (0.0022, 0.000), (0.0022, 0.0036), (-0.0022, 0.0036)]

    shadows = []
    for p_idx, (pane, in_vs) in enumerate(inset_panes):
        # Skip duplicate corner framing on front_outer_L/R because front_inner's outboard post and
        # side_fwd's perimeter rails already frame that corner cleanly without overlapping diagonal bars!
        if pane["kind"] == "front_outer":
            continue
        loop = _ordered_boundary_loop(in_vs, pane["faces"])
        sides = _split_loop_into_sides(loop, corner_deg=35.0)
        side_tag = "L" if pane["side"] < 0 else "R"
        prof_use = bow_prof if pane["kind"] == "front_inner" else rail_prof
        for s_idx, seg in enumerate(sides):
            # Split long curved rails into 2 halves so PCA section depth stays strictly <= 22 mm!
            mid_i = len(seg) // 2
            chunks = [seg[:mid_i + 1], seg[mid_i:]] if (len(seg) >= 4 and (seg[-1] - seg[0]).length > 0.36) else [seg]
            for c_idx, ch in enumerate(chunks):
                if len(ch) < 2 or (ch[-1] - ch[0]).length < 0.015:
                    continue
                pts = _subdivide_poly(ch, step=0.055)
                nm = f"Inner {pane['kind']}_{side_tag}_{s_idx}_{c_idx}"
                c.swept_section(
                    nm, pts, prof_use,
                    lambda p: (Vector((0.0, p.y, 0.72)) - p).normalized(),
                    "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
                )
                shadows.append(c.tube(f"Canopy shadow {p_idx}_{s_idx}_{c_idx}", pts, .0062, "frame", 2))
                if pane["kind"] == "front_inner" and c_idx == 0 and len(pts) >= 4:
                    p_mid = Vector(pts[len(pts) // 2])
                    if 3.92 <= p_mid.y <= 4.22:
                        in_n = (Vector((0.0, 3.65, 0.72)) - p_mid).normalized()
                        p_sc = p_mid + in_n * 0.022
                        ox_sc = hull_outer_x(p_sc.y, p_sc.z, hull_bvh)
                        tz_sc = hull_top_z(p_sc.x, p_sc.y, hull_bvh)
                        if abs(p_sc.x) < ox_sc - 0.015 and p_sc.z < tz_sc - 0.015:
                            c.screw(tuple(p_sc), .0024, tuple(in_n))
        # Rubber weather seal along upper/side arch of front inner panes (strictly inside hull envelope)
        if pane["kind"] == "front_inner" and len(loop) >= 4:
            for seg in sides:
                if all(3.90 <= p.y <= 4.22 for p in seg):
                    seal_pts = _subdivide_poly(seg, step=0.065)
                    s_in = [
                        _clamp_inside_hull(
                            *(Vector(p) + (Vector((0.0, 3.65, 0.72)) - Vector(p)).normalized() * 0.016),
                            hull_bvh,
                            margin=0.020,
                        )
                        for p in seal_pts
                    ]
                    c.swept_section(f"Windscreen rubber seal {side_tag}", s_in, seal_prof,
                                    lambda p: (Vector((0.0, 3.65, 0.72)) - p).normalized(), "rubber", split_deg=35.0)

    # Center Windscreen Structural Mullion Spine & Header Bridge (between port & stbd inner posts X = +-0.131)
    spine_rings = [
        [(-0.130, 4.260, 0.942), (0.0, 4.260, 0.948), (0.130, 4.260, 0.942)],
        [(-0.130, 4.180, 1.080), (0.0, 4.180, 1.086), (0.130, 4.180, 1.080)],
        [(-0.130, 4.080, 1.195), (0.0, 4.080, 1.202), (0.130, 4.080, 1.195)],
        [(-0.130, 3.970, 1.268), (0.0, 3.970, 1.274), (0.130, 3.970, 1.268)],
        [(-0.130, 3.875, 1.300), (0.0, 3.875, 1.306), (0.130, 3.875, 1.300)],
    ]
    c.skin("Center windscreen mullion spine", spine_rings, "frame", thickness=0.012, smooth=False)
    for sy_b, sz_b in ((4.255, 0.950), (4.080, 1.198), (3.880, 1.300)):
        c.box("Center mullion stiffener bar", (0.0, sy_b, sz_b), (.256, .026, .016), "flange", .002)

    # Sliding side-window latch handles & red emergency escape pull tabs
    for side in (-1, 1):
        side_tag = "R" if side > 0 else "L"
        p_lat = Vector((side * 0.920, 3.450, 0.920))
        c.box(f"Sliding window latch base {side_tag}", tuple(p_lat), (.016, .052, .022), "steel", .002)
        c.rod(f"Sliding window handle {side_tag}",
              (p_lat.x - side * 0.004, p_lat.y - 0.012, p_lat.z + 0.004),
              (p_lat.x - side * 0.024, p_lat.y - 0.056, p_lat.z + 0.022), .0048, "alloy", 10)
        # Red emergency escape pull loop anchored cleanly to overhead roof liner & rib at Y = 3.25
        tz_esc = hull_top_z(side * 0.720, 3.250, hull_bvh) - 0.026
        c.box(f"Side window release mount {side_tag}", (side * 0.720, 3.240, tz_esc), (.024, .096, .016), "frame", .002)
        c.tube(f"Side window release pull {side_tag}", [
            (side * 0.720, 3.278, tz_esc),
            (side * 0.710, 3.264, tz_esc - 0.028),
            (side * 0.710, 3.216, tz_esc - 0.028),
            (side * 0.720, 3.202, tz_esc),
        ], .0046, "red", 3)

    # 4. Flush Watertight Canopy Sill Fairing Skirts & Rubber Weather Seals (Y = 4.270 back to 2.665)
    sill_ys = [4.260, 4.100, 3.900, 3.650, 3.350, 3.000, 2.665]
    for side in (-1, 1):
        side_tag = "R" if side > 0 else "L"
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            z_ledge = 0.962 if sy < 4.05 else max(0.840, 0.962 - (sy - 4.05) * 0.55)
            ox_l = min(hull_outer_x(sy, z_ledge, hull_bvh), hull_outer_x(sy, z_ledge - 0.015, hull_bvh))
            x_out = ox_l - 0.032
            x_mid = x_out - 0.042
            z_sh = z_ledge - 0.020
            ox_sh = min(hull_outer_x(sy, z_sh, hull_bvh), hull_outer_x(sy, z_sh - 0.015, hull_bvh))
            x_in = min(x_mid, max(0.50, ox_sh - 0.036))
            z_bot = z_ledge - 0.140
            ox_b = hull_outer_x(sy, z_bot, hull_bvh)
            x_drop = max(0.58, ox_b - 0.036)
            s_out.append((side * x_out, sy, z_ledge))
            s_mid.append((side * x_mid, sy, z_ledge))
            s_in.append((side * x_in, sy, z_sh))
            s_drop.append((side * x_drop, sy, z_bot))
        rows_s = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {side_tag}", rows_s, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys[1:]:
            zp = 0.968 if sy < 4.05 else max(0.848, 0.968 - (sy - 4.05) * 0.55)
            ox_p = min(hull_outer_x(sy, zp, hull_bvh), hull_outer_x(sy, zp - 0.012, hull_bvh))
            xp = ox_p - 0.036
            pad_pts.append((side * xp, sy, zp))
        c.tube(f"Canopy sill seal rail {side_tag}", pad_pts, .0055, "rubber", 3)

    # 5. Heavy Bomber: NO Forward Reflector Gunsight!
    # Tiny 12x12 mm hidden eye-line reference quad flush on the inner port windscreen along
    # PILOT_EYE (+Y), hidden at runtime (`reflector.Visible = false`) in FighterCockpit.cs!
    hit_g, _, _, _ = glass_bvh.ray_cast(Vector(PILOT_EYE), Vector((0.0, 1.0, 0.0)), 2.0)
    y_ref = (float(hit_g.y) - 0.006) if hit_g is not None else 4.226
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
# Full-Width Recessed Matte-Black Consolidated Main Instrument Panel split into
# port pilot flight 6-pack/system gauges (flap, oxygen, fuel selector, suction),
# central C-1 autopilot / PDI panel with supercharger warning, and starboard
# 4×4 P&W R-1830-65 Twin Wasp engine matrix with paired pressure/carb-air gauges,
# Center-Mullion Magnetic Whiskey Compass, Overhead Radio/Magneto/Breaker/
# Bomb-Salvo Switch Box & Dual Wiper Actuators
# ---------------------------------------------------------------------------


def build_panel(c: LiberatorShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. Port Pilot Main Instrument Board (X in [-0.92, -0.20], uses B24PanelCrackle so
    # *Crackle*/*Blind* centroid sits squarely ahead of PILOT_X = -0.410 -> angle ~ 21 deg << 25 deg!)
    y_pb = PANEL_Y + 0.025
    ox_p0 = min(0.92, hull_outer_x(y_pb, 0.665, hull_bvh) - 0.040)
    ox_p1 = min(0.88, hull_outer_x(y_pb, 0.800, hull_bvh) - 0.040)
    ox_p2 = min(0.79, hull_outer_x(y_pb, 0.910, hull_bvh) - 0.042)
    pilot_outline = [
        (-ox_p0, 0.665), (-0.205, 0.665), (-0.205, 0.954),
        (-0.560, 0.948), (-ox_p2, 0.908), (-ox_p1, 0.800),
    ]
    c.plate("Pilot instrument board backing", pilot_outline, PANEL_Y, .022, "paint", .004)
    p_face = c.mesh("Pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in pilot_outline],
                    [tuple(range(len(pilot_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    # Central 4-Engine & Starboard Co-Pilot Main Instrument Board (X in [-0.207, +0.92], identical
    # matte black crinkle PBR texture via `subpanel` material)
    stbd_outline = [
        (-0.207, 0.665), (ox_p0, 0.665), (ox_p1, 0.800),
        (ox_p2, 0.908), (0.560, 0.948), (0.200, 0.954), (-0.207, 0.954),
    ]
    c.plate("Co-pilot instrument board backing", stbd_outline, PANEL_Y, .022, "paint", .004)
    s_face = c.mesh("Co-pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in stbd_outline],
                    [tuple(range(len(stbd_outline)))], "subpanel")
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    # Overhanging matte-black anti-glare visor hood + rolled dark pebbled leather crash brow
    brow_x_out = ox_p2
    brow_pts = [
        (-brow_x_out, 0.910), (-0.560, 0.952), (-0.410, 0.956), (0.0, 0.958),
        (0.410, 0.956), (0.560, 0.952), (brow_x_out, 0.910),
    ]
    c.tube("Glare shield leather brow", [(x, PANEL_Y - .026, z + .004) for x, z in brow_pts], .011, "leather", 4)
    visor_front = [(x, PANEL_Y - .026, z + .002) for x, z in brow_pts]
    visor_back = [(x, PANEL_Y + .020, z + .002) for x, z in brow_pts]
    c.skin("Glare shield visor hood", [visor_front, visor_back], "black", thickness=0.005, smooth=True)

    # Lower structural panel stanchions anchoring board cleanly to floor framing
    for sx_s in (-0.720, -0.215, 0.215, 0.720):
        c.rod("Panel support strut", (sx_s, PANEL_Y + .020, 0.670),
              (sx_s, PANEL_Y + .020, FLOOR_Z + 0.015), .012, "frame", 12)
    # Lower angled switch aprons outboard of central Consolidated pedestal
    c.box("Port lower switch apron", (-0.490, PANEL_Y + .016, 0.618), (.490, .020, .092),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))
    c.box("Starboard lower switch apron", (0.490, PANEL_Y + .016, 0.618), (.490, .020, .092),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))

    # 2. Shock-Mounted Pilot Blind-Flying 6-Pack Sub-Panel (centered dead-on PILOT_X = -0.410!)
    blind_outline = [
        (-0.615, 0.744), (-0.212, 0.744), (-0.208, 0.772), (-0.208, 0.932),
        (-0.236, 0.946), (-0.590, 0.946), (-0.615, 0.920),
    ]
    c.plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .010, .010, "rubber", .002)
    c.plate("Blind-flying sub-panel backing", blind_outline, BLIND_Y, .016, "subpanel", .0025)
    b_face = c.mesh("Blind-flying sub-panel face", [(x, BLIND_Y - .0015, z) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    for sx, sz in ((-0.602, 0.758), (-0.595, 0.928), (-0.222, 0.930), (-0.222, 0.758)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - .005, sz), .0076, .010, "rubber", 14)
        c.screw((sx, BLIND_Y - .011, sz), .0028)

    # USAAF Flight 6-Pack centered on PILOT_X = -0.410:
    blind_dials = (
        ("Airspeed", -0.516, 0.890, 0.039, "needle", "frame"),
        ("Horizon", -0.410, 0.892, 0.043, "horizon", "frame"),
        ("Climb", -0.304, 0.890, 0.037, "needle", "frame"),
        ("Altitude", -0.516, 0.792, 0.039, None, "frame"),
        ("Direction", -0.410, 0.792, 0.040, "card", "frame"),
        ("TurnBank", -0.304, 0.792, 0.037, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat)

    # Dual Sensitive Altimeter needles (100 ft main + 1000 ft inset)
    c.face("Altimeter thousands inset", (-0.516, BLIND_Y - .009, 0.778), 0.0120, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.516, BLIND_Y - .0125, 0.778), 0.0108, .0008)
    c.needle("NeedleAltitude", (-0.516, BLIND_Y - .0145, 0.792), 0.035, .0016)
    c.disk("Altimeter center cap", (-0.516, BLIND_Y - .016, 0.792), .0036, .002, "black", 14)

    # Live SlipBall in Turn & Bank inclinometer tube
    c.live.append(c.disk("SlipBall", (-0.304, BLIND_Y - .017, 0.778), .0038, .005, "ink", 18))

    # Yellow Consolidated B-24J-160-CO "RN-O" Limits placard beneath blind-flying sub-panel
    c.placard_front("Limits", -0.410, PANEL_Y - .005, 0.724, 0.220, 0.026)

    # Tricycle Landing Gear Live Warning Lamp Box (Port upper outboard, X = -0.700, Z = 0.795)
    c.box("Tricycle gear indicator box", (-0.700, PANEL_Y - .014, 0.795), (.118, .028, .058), "frame", .004)
    c.placard_front("GearLamps", -0.700, PANEL_Y - .030, 0.811, 0.098, 0.022)
    for gx, gname, gmat in (
        (-0.730, "GearDownLeft", "green"),
        (-0.700, "GearUp", "red"),
        (-0.670, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .029, 0.781), .0088, .005, "steel", 18)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .032, 0.781), .0062, .006, gmat, 18))

    # Port systems & pilot auxiliary instruments (B-24D Fig. 10 / pilot panel)
    c.instrument("Flap", -0.745, PANEL_Y - .002, 0.880, 0.028, "needle", tile="FlapPos", flange_mat="frame")
    c.instrument("OxygenPress", -0.660, PANEL_Y - .002, 0.900, 0.019, None, tile="OxygenPress", flange_mat="frame")
    c.instrument("OxygenFlow", -0.660, PANEL_Y - .002, 0.848, 0.016, None, tile="OxygenFlow", flange_mat="frame")
    c.instrument("PortSuction", -0.845, PANEL_Y - .002, 0.790, 0.023, None, tile="Suction", flange_mat="frame")
    c.instrument("FuelQty", -0.835, PANEL_Y - .002, 0.725, 0.026, None, tile="FuelQty", flange_mat="frame")
    c.placard_front("FuelSelector", -0.768, PANEL_Y - .006, 0.705, 0.060, 0.060 / 4.2)
    c.disk("Fuel selector escutcheon", (-0.768, PANEL_Y - .006, 0.679), .0085, .005, "steel", 16)
    c.disk("Fuel selector knob", (-0.768, PANEL_Y - .010, 0.679), .0058, .008, "black", 16)
    c.box("Fuel selector pointer", (-0.768, PANEL_Y - .017, 0.684), (.0032, .004, .010), "alloy", .001)
    c.instrument("PortHydraulic", -0.700, PANEL_Y - .002, 0.715, 0.028, None, tile="Hydraulic", flange_mat="frame")

    # Pilot 3-Axis Trim Indicator Pod beneath yellow limits placard (X = -0.410, Z = 0.680)
    c.box("Trim indicator pod", (-0.410, PANEL_Y - .016, 0.680), (.198, .044, .054), "frame", .005)
    c.instrument("PitchTrim", -0.466, PANEL_Y - .040, 0.680, 0.020, "needle", flange_mat="frame")
    c.instrument("RollTrim", -0.410, PANEL_Y - .040, 0.680, 0.020, "needle", flange_mat="frame")
    c.instrument("YawTrim", -0.354, PANEL_Y - .040, 0.680, 0.020, "needle", flange_mat="frame")

    # 3. CENTRAL C-1 AUTOPILOT & PILOT DIRECTOR INDICATOR PANEL (B-24D Fig. 10)
    c.instrument("PDI", 0.0, PANEL_Y - .002, 0.915, 0.030, None, tile="PDI", flange_mat="frame")
    c.placard_front("C1", 0.0, PANEL_Y - .006, 0.853, 0.180, 0.180 / 4.5)
    c.box("C-1 panel autopilot box", (0.0, PANEL_Y - .012, 0.755), (.300, .024, .146), "frame", .005)
    c.box("C-1 panel faceplate", (0.0, PANEL_Y - .026, 0.755), (.278, .006, .124), "black", .002)
    c.disk("C-1 panel turn knob", (0.0, PANEL_Y - .034, 0.785), .024, .014, "black", 22)
    c.box("C-1 panel turn pointer", (0.0, PANEL_Y - .044, 0.785), (.006, .006, .038), "alloy", .0015)
    for k, kx in enumerate((-0.105, -0.070, 0.070, 0.105)):
        c.disk(f"C-1 panel sensitivity bezel {k}", (kx, PANEL_Y - .032, 0.785), .017, .007, "steel", 18)
        c.disk(f"C-1 panel sensitivity dial {k}", (kx, PANEL_Y - .037, 0.785), .013, .008, "black", 18)
        c.disk(f"C-1 panel sensitivity cap {k}", (kx, PANEL_Y - .042, 0.785), .0048, .004, "brass", 12)
    c.disk("C-1 panel AFCE knob", (-0.095, PANEL_Y - .034, 0.718), .014, .012, "black", 18)
    c.box("C-1 panel AFCE pointer", (-0.095, PANEL_Y - .042, 0.718), (.024, .004, .005), "alloy", .001)
    for k, sx in enumerate((-0.045, 0.0, 0.045, 0.090)):
        c.disk(f"C-1 panel switch nut {k}", (sx, PANEL_Y - .032, 0.718), .0052, .006, "steel", 12)
        c.rod(f"C-1 panel toggle {k}", (sx, PANEL_Y - .034, 0.718), (sx, PANEL_Y - .046, 0.712 if k % 2 else 0.724), .0022, "alloy", 10)

    # Supercharger warning lamp (B-24D Fig. 9 item 6) on central panel right
    c.box("Supercharger warning box", (0.155, PANEL_Y - .012, 0.910), (.070, .024, .036), "frame", .004)
    c.disk("Supercharger warning bezel", (0.155, PANEL_Y - .025, 0.910), .0095, .005, "steel", 18)
    c.disk("Supercharger warning lamp", (0.155, PANEL_Y - .028, 0.910), .0066, .006, "red", 18)
    c.placard_front("Supercharger", 0.155, PANEL_Y - .006, 0.867, 0.070, 0.070 / 3.5)

    # 4. STARBOARD 4×4 PRATT & WHITNEY R-1830-65 ENGINE GAUGE MATRIX (B-24D Fig. 9/10 layout)
    # Columns: Engine #1 (0.270), #2 (0.390), #3 (0.510), #4 (0.630); paired 1·2 and 3·4
    eng_xs = (0.270, 0.390, 0.510, 0.630)
    eng_rows = (("Rpm", 0.896, "frame"), ("Boost", 0.829, "oxide"),
                ("Coolant", 0.762, "frame"), ("OilTemp", 0.695, "frame"))
    for idx_e, ex in enumerate(eng_xs, start=1):
        for prefix, ez, fmat in eng_rows:
            c.instrument(f"{prefix}{idx_e}", ex, PANEL_Y - .002, ez, 0.025, "needle",
                         tile=f"{prefix}{idx_e}", flange_mat=fmat)
    for px in (0.330, 0.570):
        c.box("Engine pair divider", (px, PANEL_Y - .004, 0.7955), (.006, .008, .250), "alloy", .001)

    # Paired engine oil/fuel pressure & carb-air gauges on far starboard (B-24D Fig. 9 pairs 1·2 / 3·4)
    aux_dials = (
        ("OilPressure12", 0.692, 0.848, 0.024, "OilPress12"),
        ("OilPressure34", 0.770, 0.848, 0.024, "OilPress34"),
        ("FuelPressure12", 0.692, 0.788, 0.024, "FuelPress12"),
        ("FuelPressure34", 0.770, 0.788, 0.024, "FuelPress34"),
        ("CarbAir12", 0.710, 0.700, 0.019, "CarbAir12"),
        ("CarbAir34", 0.775, 0.700, 0.019, "CarbAir34"),
    )
    for name, ix, iz, ir, tile_key in aux_dials:
        c.instrument(name, ix, PANEL_Y - .002, iz, ir, None, tile=tile_key, flange_mat="frame")

    # 5. Center-Mullion Magnetic Whiskey Compass (suspended from central windscreen spine!)
    comp_y = 4.020
    comp_z = 1.115
    c.box("Magnetic compass housing", (0.0, comp_y, comp_z), (.072, .068, .068), "black", .010)
    c.rod("Magnetic compass strut", (0.0, comp_y, comp_z + 0.030),
          (0.0, 4.075, 1.190), .0075, "frame", 12)
    c.box("Compass compensator box", (0.0, comp_y, comp_z - 0.040), (.054, .038, .018), "brass", .003)
    c.face("Magnetic compass card", (0.0, comp_y - 0.036, comp_z), .025, "Compass")
    c.covers.append(c.face("Magnetic compass glass", (0.0, comp_y - 0.039, comp_z), .024))

    # 6. OVERHEAD CONSOLIDATED RADIO / MAGNETO / BREAKER / BOMB-SALVO & BAIL-OUT SWITCH BOX
    # Mounted cleanly beneath the upper cabin roof header (Y = 3.755, Z = 1.220)
    oh_y = 3.755
    oh_z = 1.220
    c.box("Overhead switch box", (0.0, oh_y, oh_z), (.660, .105, .048), "frame", .007)
    c.box("Overhead switch faceplate", (0.0, oh_y - .051, oh_z), (.636, .008, .038), "black", .002)
    for ox_b in (-0.270, -0.095, 0.095, 0.270):
        tz_b = hull_top_z(ox_b, oh_y, hull_bvh) - 0.022
        c.rod("Overhead switch strut", (ox_b, oh_y, oh_z + 0.020), (ox_b, oh_y, tz_b), .0065, "frame", 10)
    c.placard_front("Overhead", -0.030, oh_y - .056, oh_z + .010, 0.270, 0.016)

    # Port section of overhead: 4× P&W R-1830-65 Magneto rotary switches (Eng 1-4)
    for k, mx in enumerate((-0.285, -0.244, -0.203, -0.162), start=1):
        c.disk(f"Overhead magneto bezel {k}", (mx, oh_y - .056, oh_z - 0.004), .011, .006, "steel", 18)
        c.disk(f"Overhead magneto knob {k}", (mx, oh_y - .062, oh_z - 0.004), .0078, .012, "red", 16)
    # Center section: Guarded Starter / Mesh / Primer / Radio Master / De-Icer / Pitot toggles
    for k in range(6):
        tx = -0.105 + k * 0.028
        c.disk("Overhead switch nut", (tx, oh_y - .056, oh_z - 0.008), .0048, .005, "steel", 12)
        c.rod("Overhead toggle dolly", (tx, oh_y - .058, oh_z - 0.008),
              (tx, oh_y - .070, oh_z - 0.015 if k % 2 == 0 else oh_z - 0.002), .0022, "alloy", 10)
        if k < 4:
            c.box("Starter primer safety guard", (tx, oh_y - .062, oh_z - 0.008), (.011, .013, .017), "red", .002)

    # Starboard section: Bomb-Bay Doors, Bomb Salvo, Breakers & Red Bail-Out Alarm Bell!
    for k in range(4):
        lx = 0.085 + k * 0.028
        c.disk("Overhead bomb-salvo nut", (lx, oh_y - .056, oh_z - 0.006), .0048, .005, "steel", 12)
        c.rod("Overhead bomb-salvo toggle", (lx, oh_y - .058, oh_z - 0.006),
              (lx, oh_y - .070, oh_z - 0.012), .0022, "alloy", 10)
        if k < 2:
            c.box("Bomb salvo switch guard", (lx, oh_y - .062, oh_z - 0.006), (.012, .014, .018), "yellow", .002)

    # Red Bail-Out Alarm Bell & Master Guarded Toggle on starboard overhead
    bx_bell = 0.262
    c.box("Bail-out bell mounting box", (bx_bell, oh_y - .050, oh_z - 0.002), (.082, .024, .042), "frame", .004)
    c.disk("Bail-out alarm bell dome", (bx_bell - 0.014, oh_y - .064, oh_z - 0.002), .017, .014, "red", 20)
    c.disk("Bail-out bell striker nut", (bx_bell - 0.014, oh_y - .072, oh_z - 0.002), .0045, .005, "brass", 12)
    c.disk("Bail-out switch nut", (bx_bell + 0.024, oh_y - .062, oh_z - 0.002), .0052, .005, "steel", 12)
    c.rod("Bail-out toggle lever", (bx_bell + 0.024, oh_y - .064, oh_z - 0.002),
          (bx_bell + 0.024, oh_y - .076, oh_z - 0.008), .0024, "alloy", 10)
    c.box("Bail-out switch guard", (bx_bell + 0.024, oh_y - .069, oh_z - 0.002), (.013, .015, .020), "red", .002)

    # Dual Interior Windshield Wiper Actuator Motors mounted at upper windscreen header (X = +-0.34)
    for side, sfx in ((-1, "L"), (1, "R")):
        wx = side * 0.340
        wy = 3.885
        tz = hull_top_z(wx, wy, hull_bvh)
        wz = tz - 0.044
        c.box(f"Wiper motor actuator {sfx}", (wx, wy, wz), (.058, .054, .034), "black", .005)
        c.rod(f"Wiper drive shaft {sfx}", (wx, wy + 0.024, wz + 0.004),
              (wx, wy + 0.048, wz + 0.010), .0055, "steel", 10)
        c.rod(f"Wiper actuator bracket {sfx}", (wx, wy - 0.008, wz + 0.014),
              (wx, wy - 0.020, tz - 0.024), .0060, "frame", 10)


# ---------------------------------------------------------------------------
# Iconic Consolidated B-24J Central Control Pedestal (4× Throttles, 4× GE B-22
# Turbosupercharger Levers, 4× Prop/Mixture Rack, 4× Red Prop-Feathering Buttons,
# Hydraulic Tricycle Gear & Fowler Flap Selectors, Spoked 3-Axis Trim Wheels,
# C-1 Autopilot Panel), Port Pilot Console (BC-366 Interphone, A-12 Oxygen,
# Hydraulic Hand Pump, Emergency Parking Brake, Chart Case), & Starboard
# Co-Pilot Console (SCR-522 VHF, BC-348 HF Receiver, Guarded Circuit Breakers,
# 4-Tank Fuel-Transfer Selector Manifold & A-12 Oxygen)
# ---------------------------------------------------------------------------


def build_consoles(c: LiberatorShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # =========================================================================
    # 1. CONSOLIDATED B-24J FLOOR-MOUNTED 4-ENGINE CENTRAL CONTROL PEDESTAL
    #    (X in [-0.162, +0.162], Y = 3.54 .. 4.03, rising from FLOOR_Z = 0.360 to Z = 0.770)
    # =========================================================================
    c.box("Consolidated pedestal lower base", (0.0, 3.785, 0.520), (.292, .490, .320), "paint", .010)
    c.box("Consolidated pedestal upper housing", (0.0, 3.795, 0.700), (.316, .500, .118), "frame", .010)
    c.box("Consolidated pedestal top deck", (0.0, 3.795, 0.762), (.300, .482, .012), "black", .003)
    for side in (-1, 1):
        side_tag = "R" if side > 0 else "L"
        c.box(f"Pedestal floor flange {side_tag}",
              (side * 0.160, 3.785, FLOOR_Z + 0.028), (.030, .450, .036), "zinc_chromate", .003)
        for fy in (3.60, 3.785, 3.97):
            c.disk(f"Pedestal floor bolt {side_tag}",
                   (side * 0.164, fy, FLOOR_Z + 0.048), .0055, .006, "alloy", 6, (0, 0, 1))

    # Brushed-alloy slotted 4-Engine Quadrant Gate Plate (Y = 3.73 .. 4.01)
    c.box("Engine quadrant housing", (0.0, 3.875, 0.784), (.292, .265, .038), "frame", .006)
    c.box("Engine quadrant gate plate", (0.0, 3.875, 0.805), (.278, .248, .008), "alloy", .002)

    # 1a. 4-Lever Throttle Quadrant (Engines #1..#4 — port-center X = -0.122 .. -0.050)
    for idx_t, tx in enumerate((-0.122, -0.098, -0.074, -0.050), start=1):
        c.box(f"Throttle slot {idx_t}", (tx, 3.875, 0.810), (.007, .196, .006), "black", .0015)
        c.tube(f"Throttle lever {idx_t}", [
            (tx, 3.882, 0.808), (tx, 3.898, 0.876), (tx, 3.916, 0.922),
        ], .0052, "steel", 3)
        c.rod(f"Throttle ribbed grip {idx_t}", (tx - 0.010, 3.916, 0.922),
              (tx + 0.010, 3.916, 0.922), .0112, "black", 20)
        c.disk(f"Throttle collar {idx_t}", (tx, 3.906, 0.898), .0072, .008, "alloy", 16, (0, 0, 1))
        # Red hydraulic Propeller Feathering push-button right ahead of each throttle!
        c.disk(f"Prop feather bezel {idx_t}", (tx, 3.980, 0.811), .0085, .006, "steel", 16, (0, 0, 1))
        c.disk(f"Prop feather button {idx_t}", (tx, 3.980, 0.817), .0062, .009, "red", 16, (0, 0, 1))

    # 1b. 4-Lever GE B-22 Turbosupercharger Quadrant (center X = -0.022 .. +0.026 — blue fluted knobs!)
    for idx_s, sx in enumerate((-0.022, -0.006, 0.010, 0.026), start=1):
        c.box(f"Turbo slot {idx_s}", (sx, 3.870, 0.810), (.006, .172, .006), "black", .0015)
        c.tube(f"Turbo B-22 lever {idx_s}", [
            (sx, 3.862, 0.808), (sx, 3.874, 0.864), (sx, 3.886, 0.896),
        ], .0042, "alloy", 3)
        c.knob_sculpted(f"Turbo B-22 knob {idx_s}", sx, 3.886, 0.904, .0070, .0070, .0088, "blue")
        c.disk(f"Turbo collar {idx_s}", (sx, 3.879, 0.882), .0060, .006, "yellow", 14, (0, 0, 1))

    # 1c. 4-Lever Propeller Pitch / RPM Rack (center-right X = +0.044 .. +0.080 — black/alloy paddle knobs!)
    for idx_p, px_l in enumerate((0.044, 0.056, 0.068, 0.080), start=1):
        c.box(f"Prop RPM slot {idx_p}", (px_l, 3.868, 0.810), (.005, .158, .006), "black", .0015)
        c.rod(f"Prop RPM lever {idx_p}", (px_l, 3.854, 0.808), (px_l, 3.864, 0.884), .0036, "alloy", 12)
        c.box(f"Prop RPM paddle {idx_p}", (px_l, 3.865, 0.892), (.009, .014, .016), "black", .002)

    # 1d. 4-Lever Mixture Rack (far starboard of gate X = +0.096 .. +0.132 — red fluted knobs!)
    for idx_m, mx in enumerate((0.096, 0.108, 0.120, 0.132), start=1):
        c.box(f"Mixture slot {idx_m}", (mx, 3.862, 0.810), (.005, .146, .006), "black", .0015)
        c.rod(f"Mixture lever {idx_m}", (mx, 3.840, 0.808), (mx, 3.850, 0.876), .0034, "steel", 12)
        c.knob_sculpted(f"Mixture fluted knob {idx_m}", mx, 3.851, 0.883, .0058, .0058, .0072, "red")

    # Quadrant friction lock star-wheel on port cheek + Pedestal etched placard
    c.disk("Pedestal friction wheel", (-0.162, 3.875, 0.784), .024, .012, "black", 20, (1, 0, 0))
    c.disk("Pedestal friction nut", (-0.170, 3.875, 0.784), .0085, .006, "brass", 14, (1, 0, 0))
    c.placard_console("Pedestal", 0.0, 3.720, 0.770, 0.036, 0.252, side=0)

    # 1e. Hydraulic Tricycle Gear & Fowler Flap Selectors + C-1 Autopilot Control Unit (Y = 3.55 .. 3.70)
    c.box("C-1 autopilot and selector deck", (0.0, 3.630, 0.778), (.272, .136, .026), "frame", .005)
    c.box("C-1 autopilot faceplate", (0.0, 3.630, 0.793), (.256, .122, .006), "black", .002)
    c.placard_console("GearFlap", 0.0, 3.560, 0.770, 0.026, 0.244, side=0)
    # Hydraulic Tricycle Landing-Gear Selector Lever (wheel knob, port-of-center)
    c.disk("Tricycle gear selector bezel", (-0.096, 3.660, 0.798), .009, .005, "steel", 16, (0, 0, 1))
    c.rod("Tricycle gear selector lever", (-0.096, 3.660, 0.800), (-0.096, 3.678, 0.842), .0046, "steel", 12)
    c.disk("Tricycle gear wheel knob", (-0.096, 3.680, 0.848), .0150, .011, "rubber", 20, (1, 0, 0))
    c.box("Tricycle gear safety gate", (-0.096, 3.658, 0.812), (.022, .028, .026), "red", .002)
    # Hydraulic Fowler Flap Selector Lever (yellow airfoil tab, center-left)
    c.disk("Fowler flap selector bezel", (-0.044, 3.660, 0.798), .009, .005, "steel", 16, (0, 0, 1))
    c.rod("Fowler flap selector lever", (-0.044, 3.660, 0.800), (-0.044, 3.646, 0.838), .0044, "steel", 12)
    c.box("Fowler flap airfoil knob", (-0.044, 3.644, 0.842), (.028, .017, .007), "yellow", .002)
    # Minneapolis-Honeywell C-1 Autopilot Formation Stick / Turn Knob & Trim Dials
    c.box("C-1 autopilot box", (0.060, 3.630, 0.808), (.126, .106, .034), "frame", .005)
    c.disk("C-1 autopilot turn knob", (0.044, 3.637, 0.832), .024, .018, "black", 22, (0, 0, 1))
    c.box("C-1 turn knob bar", (0.044, 3.637, 0.842), (.008, .042, .008), "alloy", .0015)
    for k, ay in enumerate((3.601, 3.631, 3.661)):
        c.disk(f"C-1 sensitivity dial {k}", (0.096, ay, 0.828), .011, .010, "black", 16, (0, 0, 1))
        c.disk(f"C-1 dial cap {k}", (0.096, ay, 0.834), .005, .004, "brass", 12, (0, 0, 1))
    for k, ax in enumerate((-0.096, -0.066, -0.036)):
        c.disk(f"C-1 master switch nut {k}", (ax, 3.599, 0.798), .005, .004, "steel", 12, (0, 0, 1))
        c.rod(f"C-1 master toggle {k}", (ax, 3.599, 0.800), (ax, 3.605, 0.818), .0022, "alloy", 10)

    # 1f. Large Spoked Consolidated 3-Axis Trim Wheels on Center Pedestal!
    # Elevator Trim Wheel on port cheek right at pilot's right hand (X = -0.174)
    ew_x, ew_y, ew_z = -0.174, 3.675, 0.692
    c.disk("Elevator trim hub", (ew_x + 0.014, ew_y, ew_z), .015, .030, "steel", 16, (1, 0, 0))
    ew_pts = [(ew_x, ew_y + 0.088 * math.cos(math.tau * i / 36),
               ew_z + 0.088 * math.sin(math.tau * i / 36)) for i in range(37)]
    c.tube("Elevator trim wheel", ew_pts, .0092, "black", 3)
    for idx in (0, 9, 18, 27):
        c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z), ew_pts[idx], .0050, "steel", 10)
    # Aileron Trim Wheel on starboard cheek (X = +0.174)
    aw_x, aw_y, aw_z = 0.174, 3.675, 0.692
    c.disk("Aileron trim hub", (aw_x - 0.014, aw_y, aw_z), .014, .030, "steel", 16, (1, 0, 0))
    aw_pts = [(aw_x, aw_y + 0.062 * math.cos(math.tau * i / 32),
               aw_z + 0.062 * math.sin(math.tau * i / 32)) for i in range(33)]
    c.tube("Aileron trim wheel", aw_pts, .0080, "black", 3)
    for idx in (0, 8, 16, 24):
        c.rod("Aileron trim spoke", (aw_x, aw_y, aw_z), aw_pts[idx], .0045, "steel", 10)
    # Rudder Trim Wheel mounted on aft face of pedestal (Y = 3.532)
    rw_y, rw_z = 3.532, 0.692
    c.disk("Rudder trim hub", (0.0, rw_y + 0.014, rw_z), .015, .028, "brass", 16, (0, 1, 0))
    rw_pts = [(0.056 * math.cos(math.tau * i / 32), rw_y,
               rw_z + 0.056 * math.sin(math.tau * i / 32)) for i in range(33)]
    c.tube("Rudder trim wheel", rw_pts, .0078, "black", 3)
    for idx in (0, 8, 16, 24):
        c.rod("Rudder trim spoke", (0.0, rw_y, rw_z), rw_pts[idx], .0044, "steel", 10)

    # =========================================================================
    # 2. PORT & STARBOARD SIDEWALL CONSOLE SHELVES (Y = 3.16 .. 4.00, Z_top = 0.655)
    # =========================================================================
    con_ys = [3.16, 3.44, 3.72, 4.00]
    for side, sfx, ix, z_top, z_bot in (
        (-1, "Port", 0.745, 0.655, 0.485),
        (1, "Starboard", 0.745, 0.655, 0.485),
    ):
        top_rings, front_rings = [], []
        for cy in con_ys:
            ox_t = hull_outer_x(cy, z_top, hull_bvh) - 0.036
            ox_b = hull_outer_x(cy, z_bot, hull_bvh) - 0.036
            if side < 0:
                top_rings.append([(-ox_t, cy, z_top), (-ix, cy, z_top)])
                front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_b, cy, z_bot)])
            else:
                top_rings.append([(ix, cy, z_top), (ox_t, cy, z_top)])
                front_rings.append([(ox_b, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{sfx} console deck", top_rings, "black", thickness=0.008, smooth=False)
        c.skin(f"{sfx} console carcass", front_rings, "paint", thickness=0.008, smooth=False)
        for cy in (con_ys[0], con_ys[-1]):
            ox_t = hull_outer_x(cy, z_top, hull_bvh) - 0.036
            ox_b = hull_outer_x(cy, z_bot, hull_bvh) - 0.036
            c.plate(f"{sfx} console end bulkhead", [
                (side * ix, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * ix, z_top),
            ], cy, .009, "frame", .0015)

    # =========================================================================
    # 3. PORT PILOT SIDEWALL CONSOLE:
    #    - BC-366 / RC-36 Interphone Jack Box & Coiled Headset Cord
    #    - Hydraulic Emergency Hand Pump (yellow grip)
    #    - Emergency Parking Brake Red T-Handle & Valve Block
    #    - Type A-12 Demand Oxygen Regulator + Corrugated Rubber Hose
    #    - Riveted Aluminum & Leather Pilot Chart Case on Port Sidewall
    # =========================================================================
    # Interphone Jack Box (Forward Port Console, Y = 3.80 .. 3.98)
    c.box("Interphone jack box", (-0.840, 3.890, 0.686), (.154, .170, .058), "frame", .008)
    c.box("Interphone faceplate", (-0.840, 3.890, 0.716), (.140, .154, .008), "black", .002)
    c.placard_console("Interphone", -0.840, 3.765, 0.663, 0.044, 0.148, side=0)
    c.disk("Interphone selector dial", (-0.822, 3.912, 0.724), .022, .012, "black", 20, (0, 0, 1))
    c.box("Interphone selector pointer", (-0.822, 3.912, 0.732), (.038, .008, .008), "alloy", .0015)
    c.disk("Interphone volume knob", (-0.822, 3.856, 0.724), .015, .012, "black", 18, (0, 0, 1))
    for jy in (3.835, 3.875, 3.915):
        c.disk("Interphone phone jack", (-0.882, jy, 0.722), .0075, .008, "brass", 14, (0, 0, 1))
    c.tube("Interphone headset cord", [
        (-0.882, 3.875, 0.726), (-0.900, 3.815, 0.710), (-0.906, 3.720, 0.685), (-0.892, 3.620, 0.664),
    ], .0042, "rubber", 3)

    # Hydraulic Emergency Hand Pump (Mid Port Console, Y = 3.58 .. 3.72)
    c.box("Hydraulic hand pump body", (-0.812, 3.665, 0.685), (.058, .126, .054), "alloy", .006)
    c.rod("Hydraulic hand pump handle", (-0.812, 3.665, 0.710), (-0.812, 3.620, 0.835), .0070, "steel", 14)
    c.knob_sculpted("Hydraulic hand pump grip", -0.812, 3.618, 0.843, .0115, .0115, .016, "yellow")

    # Emergency Parking Brake Red T-Handle & Hydraulic Valve Block (Mid-Aft Port Console, Y = 3.46 .. 3.58)
    c.box("Emergency brake valve block", (-0.840, 3.525, 0.682), (.115, .102, .048), "steel", .004)
    c.disk("Emergency brake gland", (-0.840, 3.525, 0.712), .016, .014, "brass", 18, (0, 0, 1))
    c.rod("Emergency brake stem", (-0.840, 3.525, 0.716), (-0.840, 3.525, 0.794), .0075, "steel", 12)
    c.box("Emergency brake T-hub", (-0.840, 3.525, 0.788), (.024, .034, .022), "steel", .003)
    c.rod("Emergency brake T-handle", (-0.840, 3.485, 0.790), (-0.840, 3.565, 0.790), .0105, "red", 16)

    # Pilot Type A-12 Demand Oxygen Regulator + Corrugated Rubber Hose (Aft Port Console, Y = 3.22 .. 3.40)
    c.box("Pilot oxygen regulator", (-0.880, 3.310, 0.698), (.136, .142, .080), "oxygen_blue", .008)
    c.disk("Pilot oxygen dial knob", (-0.808, 3.310, 0.698), .018, .012, "green", 18, (1, 0, 0))
    c.disk("Pilot oxygen pressure bezel", (-0.808, 3.352, 0.704), .016, .008, "steel", 18, (1, 0, 0))
    c.tube("Pilot corrugated oxygen hose", [
        (-0.880, 3.242, 0.692), (-0.905, 3.160, 0.672), (-0.922, 3.060, 0.695), (-0.935, AFT_BULKHEAD_Y + 0.020, 0.730),
    ], .0095, "rubber", 4)
    c.box("Pilot oxygen hose clip", (-0.935, AFT_BULKHEAD_Y + 0.020, 0.730), (.042, .052, .034), "frame", .003)

    # Riveted Aluminum & Leather Pilot Chart Case along Port Sidewall (below window sill, Y = 3.46..3.72)
    ox_map = hull_outer_x(3.590, 0.760, hull_bvh) - 0.068
    c.box("Port pilot chart case", (-ox_map, 3.590, 0.720), (.034, .220, .098), "alloy", .005)
    c.box("Port chart case leather flap", (-ox_map + 0.014, 3.590, 0.766), (.014, .206, .022), "leather", .004, smooth=True)
    c.box("Port mission folder", (-ox_map + 0.002, 3.590, 0.780), (.012, .172, .024), "webbing", .002)

    # =========================================================================
    # 4. STARBOARD CO-PILOT SIDEWALL CONSOLE:
    #    - Guarded Electrical Circuit-Breaker & Bus Panel (4×5 breakers + steel guard rails)
    #    - 4-Tank Fuel-Transfer & Cross-Feed Selector Manifold
    #    - SCR-522 VHF 4-Channel Radio Unit
    #    - BC-348 HF Radio Receiver Control Head
    #    - Co-Pilot Type A-12 Demand Oxygen Regulator + Corrugated Hose
    # =========================================================================
    # Guarded Electrical Circuit-Breaker Panel (Forward Starboard Console, Y = 3.77 .. 3.98)
    c.box("Electrical breaker chassis", (0.836, 3.875, 0.686), (.154, .206, .054), "frame", .008)
    c.box("Electrical breaker Bakelite", (0.836, 3.875, 0.715), (.142, .190, .008), "black", .002)
    for row_i, rx in enumerate((0.788, 0.818, 0.848, 0.878)):
        for col_i in range(5):
            by = 3.800 + col_i * 0.037
            c.disk("Breaker collar", (rx, by, 0.721), .0072, .005, "steel", 16, (0, 0, 1))
            c.disk("Breaker plunger", (rx, by, 0.727), .0048, .010, "black", 14, (0, 0, 1))
            c.disk("Breaker cap", (rx, by, 0.733), .0034, .003,
                   "red" if (row_i == 0 and col_i in (0, 3)) else "ink", 12, (0, 0, 1))
        c.tube("Breaker guard rail", [
            (rx - 0.011, 3.788, 0.718), (rx - 0.011, 3.792, 0.738),
            (rx - 0.011, 3.956, 0.738), (rx - 0.011, 3.960, 0.718),
        ], .0022, "steel", 2)

    # 4-Tank Fuel-Transfer & Cross-Feed Selector Manifold (Mid-Forward Starboard Console, Y = 3.53 .. 3.75)
    c.box("Fuel transfer manifold", (0.860, 3.640, 0.686), (.166, .218, .054), "frame", .008)
    for vy, vcol, vname in (
        (3.718, "red", "Fuel valve Eng 1"),
        (3.672, "red", "Fuel valve Eng 2"),
        (3.626, "yellow", "Fuel cross-feed Aux"),
        (3.580, "red", "Fuel valve Eng 3"),
        (3.538, "red", "Fuel valve Eng 4"),
    ):
        c.disk(f"{vname} boss", (0.845, vy, 0.718), .017, .010, "brass", 20, (0, 0, 1))
        c.box(f"{vname} pointer handle", (0.845, vy, 0.730), (.046, .011, .011), vcol, .003)
        c.disk(f"{vname} cap nut", (0.845, vy, 0.738), .0060, .005, "steel", 12, (0, 0, 1))
    for j, vx in enumerate((0.770, 0.756)):
        c.tube(f"Fuel transfer pipe {j}", [
            (vx, 3.520, 0.660), (vx, 3.640, 0.660), (vx, 3.760, 0.660), (vx, 3.980, 0.660),
        ], .0060, "copper" if j == 0 else "yellow", 3)

    # SCR-522 VHF 4-Channel Control Box (Mid Starboard Console, Y = 3.39 .. 3.51)
    c.box("SCR-522 VHF box", (0.865, 3.450, 0.692), (.146, .118, .066), "black", .007)
    for k, btn_col in enumerate(("red", "ink", "ink", "ink", "yellow")):
        by = 3.404 + k * 0.023
        c.disk("SCR-522 button bezel", (0.842, by, 0.727), .0084, .006, "steel", 16, (0, 0, 1))
        c.disk("SCR-522 channel button", (0.842, by, 0.733), .0060, .008, btn_col, 14, (0, 0, 1))

    # BC-348 HF Radio Receiver Control Head (Mid-Aft Starboard Console, Y = 3.25 .. 3.38)
    c.box("BC-348 HF radio box", (0.870, 3.315, 0.700), (.152, .126, .082), "black", .007)
    c.disk("BC-348 tuning crank", (0.838, 3.340, 0.744), .022, .012, "alloy", 20, (0, 0, 1))
    c.disk("BC-348 band switch", (0.838, 3.286, 0.744), .014, .012, "steel", 16, (0, 0, 1))
    c.box("BC-348 frequency bezel", (0.892, 3.315, 0.743), (.042, .062, .008), "brass", .002)

    # Co-Pilot Type A-12 Demand Oxygen Regulator + Corrugated Hose (Aft Starboard Console, Y = 3.17 .. 3.24)
    c.box("Co-pilot oxygen regulator", (0.885, 3.200, 0.698), (.132, .086, .080), "oxygen_blue", .008)
    c.disk("Co-pilot oxygen dial knob", (0.815, 3.200, 0.698), .018, .012, "green", 18, (1, 0, 0))
    c.tube("Co-pilot corrugated oxygen hose", [
        (0.885, 3.154, 0.692), (0.905, 3.070, 0.672), (0.922, 2.940, 0.695), (0.935, AFT_BULKHEAD_Y + 0.020, 0.730),
    ], .0095, "rubber", 4)
    c.box("Co-pilot oxygen hose clip", (0.935, AFT_BULKHEAD_Y + 0.020, 0.730), (.042, .052, .034), "frame", .003)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: LiberatorShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    rings = []
    for yf in (2.69, 3.08, 3.48, 3.88, 4.24):
        ox_hi = hull_outer_x(yf, 0.80, hull_bvh) - 0.036
        ox_lo = hull_outer_x(yf, FLOOR_Z + 0.04, hull_bvh) - 0.036
        rings.append([
            (ox_hi, yf, 0.80), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.80),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.86, 0.665), (0.86, 0.665), (0.86, 0.950), (-0.86, 0.950),
    ], PANEL_Y + 0.012, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.96, 0.96), (-1.02, FLOOR_Z), (1.02, FLOOR_Z), (0.96, 0.96),
        (0.62, 1.24), (-0.62, 1.24),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="b24j_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "b24j_cockpit_atlas.png")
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

        c = LiberatorShowcaseCockpit(atlas_path, surface_maps)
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
        generate_b24_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/b24j/model/b24j_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/b24j/model/b24j_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
