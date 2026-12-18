"""Build the showcase Avro Lancaster B Mk I flight-deck cockpit
(serial R5868 "S for Sugar", codes PO-S, No. 467 Squadron RAAF, RAF Bomber
Command, RAF Waddington, mid-1944; 4× Rolls-Royce Merlin XX V12 engines).

Fitted directly to `lancaster-b1_lod0.glb` exterior BVHs (`ExteriorSkin`,
`ExteriorGlass`, `ExteriorFrame`) so the iconic single-pilot offset RAF Bomber
Command flight deck — raised port pilot seat (`X = -0.340 m`) with cast Avro
spectacle control column (`Stick`) & twin RAF rudder pedals, starboard folding
Flight Engineer jump seat (`X = +0.340 m`, no duplicate yoke) & starboard
electrical/fuel-management tank-cock panel, RAF Interior Grey-Green (BS 283)
sidewalls & bulkheads, RAF Night matte-black crinkle instrument panel & glare
shield with shock-mounted RAF Standard 6-Pack blind-flying panel, center &
starboard 4×4 Rolls-Royce Merlin XX engine gauge matrix (`#1`–`#4` RPM / Boost
/ Radiator Coolant / Oil Temp), undercarriage & flap indicators, 3-axis trim
pod, forward P.4/P.8 bowl magnetic compass (heavy bomber: zero forward
reflector gunsight), central Avro 4-Merlin throttle & airscrew RPM quadrant
with red prop-feathering & Graviner fire-extinguisher pushbuttons, hydraulic
undercarriage/flap selectors, bomb-jettison & master fuel cut-off controls,
large spoked 3-axis trim handwheels, port pilot console (R1155/T1154 radio &
intercom switchbox, RAF Mk VIII/X oxygen regulator & hose, pneumatic brake
catch, emergency flare chute, DV clear-vision window latch & chart pocket),
overhead eyebrow switch & warning-lamp panel (`Wing De-Icer`, `Bomb Doors`,
8× Merlin magnetos, starters, wiper actuator), internal multi-pane greenhouse
framing & blown side observation blister trim rings, and aft Navigator's chart
table, Wireless Operator's R1155/T1154 rack & blackout curtain bulkhead — seals
cleanly with zero exterior skin penetration and zero floating parts while
preserving every live node and material contract expected by `FighterCockpit.cs`
(`Fit.Lancaster`).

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
# Authoritative Avro Lancaster B Mk I Flight-Deck Coordinates (Blender)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG (COG_S = 7.1895 m).
# Y(s) = 7.1895 - s.
# Exterior greenhouse canopy: s = 2.30..5.92 -> Y = 4.890..1.270, Z = 1.18..2.06.
# Blown side observation blisters: s = 3.09..3.81 -> Y = 3.379..4.100, Z = 1.33..1.75.
# ExteriorSkin canopy cutout: s = 2.40..5.76 -> Y = 4.790..1.430, Z >= 1.32.
# ---------------------------------------------------------------------------

COG_S = 7.1895
PILOT_X = -0.340
ENGINEER_X = 0.340
PILOT_EYE = (-0.340, 3.860, 1.620)
FLOOR_Z = 0.800
PANEL_Y = 4.500
BLIND_Y = 4.480
FWD_FIREWALL_Y = 4.820
AFT_BULKHEAD_Y = 1.460


def _y(s: float) -> float:
    return COG_S - s


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Avro Lancaster B Mk I 4× Rolls-Royce Merlin XX Atlas
# Calibrated 1:1 to FighterCockpit.cs Fit.Lancaster sweeps:
#   - ASI: RafSpeedMarks 40-480 mph (RafSpeedAngles)
#   - Climb: UsClimbMarks -6000..+6000 ft/min (ClimbAngles)
#   - Altimeter: Feet x100 / x1000
#   - 4× Merlin XX RPM: 0-4000 RPM (-135..+135 deg)
#   - 4× Merlin XX Boost: -4..+20 lb/sq.in. (-135..+135 deg)
#   - 4× Merlin XX Coolant/Radiator: 0-150 C (-135..+135 deg)
#   - 4× Merlin XX Oil Temp: 0-120 C (-135..+135 deg)
#   - Trim: -65..+65 deg
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "lancaster-b1"
ART_PX = 512

RAF_SPEED_MARKS = (40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480)
RAF_SPEED_ANGLES = (-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150)
US_CLIMB_MARKS = ("6", "4", "2", "1", "0", "1", "2", "4", "6")
US_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# 30 dials + 6 etched RAF Air Ministry / Avro placards = 36 slots (exact 6×6 atlas!)
LANCASTER_DIALS: dict[str, tuple] = {
    "Airspeed": ("AIR SPEED", "M.P.H.", RAF_SPEED_MARKS, RAF_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("RATE OF CLIMB", "1000 FT/MIN", US_CLIMB_MARKS, US_CLIMB_ANGLES, 2),
    "Altitude": ("ALTIMETER", "FEET x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "x1000", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("DIR GYRO", "MK IA", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("TURN & SLIP", "6A/675", (), (), 1),
    # 4× Rolls-Royce Merlin XX Engine Tachometers (0-4000 RPM, -135..+135 deg)
    "Rpm1": ("ENG 1 RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35, 40),
             tuple(-135 + 270 * i / 8 for i in range(9)), 5),
    "Rpm2": ("ENG 2 RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35, 40),
             tuple(-135 + 270 * i / 8 for i in range(9)), 5),
    "Rpm3": ("ENG 3 RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35, 40),
             tuple(-135 + 270 * i / 8 for i in range(9)), 5),
    "Rpm4": ("ENG 4 RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35, 40),
             tuple(-135 + 270 * i / 8 for i in range(9)), 5),
    # 4× Rolls-Royce Merlin XX Boost Pressure (-4..+20 lb/sq.in., -135..+135 deg)
    "Boost1": ("BOOST 1", "LB/SQ.IN.", (-4, 0, "+4", "+8", "+12", "+16", "+20"),
               tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "Boost2": ("BOOST 2", "LB/SQ.IN.", (-4, 0, "+4", "+8", "+12", "+16", "+20"),
               tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "Boost3": ("BOOST 3", "LB/SQ.IN.", (-4, 0, "+4", "+8", "+12", "+16", "+20"),
               tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "Boost4": ("BOOST 4", "LB/SQ.IN.", (-4, 0, "+4", "+8", "+12", "+16", "+20"),
               tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    # 4× Rolls-Royce Merlin XX Radiator Coolant Temp (0-150 C, -135..+135 deg)
    "Coolant1": ("RAD TEMP 1", "°C", (0, 30, 60, 90, 120, 150),
                 tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "Coolant2": ("RAD TEMP 2", "°C", (0, 30, 60, 90, 120, 150),
                 tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "Coolant3": ("RAD TEMP 3", "°C", (0, 30, 60, 90, 120, 150),
                 tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "Coolant4": ("RAD TEMP 4", "°C", (0, 30, 60, 90, 120, 150),
                 tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    # 4× Rolls-Royce Merlin XX Oil Temp (0-120 C, -135..+135 deg)
    "OilTemp1": ("OIL TEMP 1", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTemp2": ("OIL TEMP 2", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTemp3": ("OIL TEMP 3", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTemp4": ("OIL TEMP 4", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    # Systems, Flap/Hydraulic, 24V Electrical & 3-axis Trim
    # AP 2062A Flight Engineer's Panel: oil-pressure gauges & ammeter
    "OilPress": ("OIL PRESS", "P.S.I.", (0, 25, 50, 75, 100),
                 (-135, -67.5, 0, 67.5, 135), 5),
    "Ammeter": ("AMMETER", "AMPERES", (-50, 0, 50, 100), (-135, -45, 45, 135), 5),
    "FuelQty": ("FUEL CONTENTS", "IMP. GAL", (0, 500, 1000, 1500, 2000),
                (-135, -67.5, 0, 67.5, 135), 5),
    "FlapInd": ("FLAPS / HYD", "DEG / PSI", (0, 15, 30, 45, 60),
                (-135, -67.5, 0, 67.5, 135), 3),
    "VoltsAmps": ("24V D.C. BUS", "VOLTS", (0, 6, 12, 18, 24, 30),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "PitchTrim": ("ELEV TRIM", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AIL TRIM", "P / S", ("P", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUD TRIM", "P / S", ("P", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
}

# Merlin XX limits: cruise 2650 RPM, max combat 3000 RPM; boost +7..+9 cruise, +12..+14 combat;
# glycol coolant 70-105 C normal, 125 C max; oil 50-85 C normal, 95 C max.
_RPM_ARCS = [(0, 44, (58, 152, 68)), (44, 68, (218, 172, 42)), (68, 135, (202, 46, 36))]
_BOOST_ARCS = [(-45, 11, (58, 152, 68)), (11, 68, (218, 172, 42)), (68, 135, (202, 46, 36))]
_COOL_ARCS = [(-9, 54, (58, 152, 68)), (54, 90, (218, 172, 42)), (90, 135, (202, 46, 36))]
_OIL_ARCS = [(-22, 56, (58, 152, 68)), (56, 79, (218, 172, 42)), (79, 135, (202, 46, 36))]

LANCASTER_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # Airspeed 40-480 mph: green 140-230 (-96..-27), yellow 230-320 (-27..+44), red 360-480 (+75..+150)
    "Airspeed": [(-96, -27, (58, 152, 68)), (-27, 44, (218, 172, 42)), (75, 150, (202, 46, 36))],
    "Rpm1": _RPM_ARCS, "Rpm2": _RPM_ARCS, "Rpm3": _RPM_ARCS, "Rpm4": _RPM_ARCS,
    "Boost1": _BOOST_ARCS, "Boost2": _BOOST_ARCS, "Boost3": _BOOST_ARCS, "Boost4": _BOOST_ARCS,
    "Coolant1": _COOL_ARCS, "Coolant2": _COOL_ARCS, "Coolant3": _COOL_ARCS, "Coolant4": _COOL_ARCS,
    "OilTemp1": _OIL_ARCS, "OilTemp2": _OIL_ARCS, "OilTemp3": _OIL_ARCS, "OilTemp4": _OIL_ARCS,
    "OilPress": [(-54, 27, (58, 152, 68))],
    "FuelQty": [(-135, -96, (202, 46, 36))],
    "FlapInd": [(-135, 0, (58, 152, 68)), (0, 68, (218, 172, 42))],
    "VoltsAmps": [(42, 96, (58, 152, 68))],
}

RAF_AM_CODES: dict[str, str] = {
    "Airspeed": "A.M. 6A/1296",
    "Altitude": "A.M. 6A/1537",
    "Climb": "A.M. 6A/942",
    "TurnBank": "A.M. 6A/675",
    "Rpm1": "A.M. 6A/1085", "Rpm2": "A.M. 6A/1085", "Rpm3": "A.M. 6A/1085", "Rpm4": "A.M. 6A/1085",
    "Boost1": "A.M. 6A/1202", "Boost2": "A.M. 6A/1202", "Boost3": "A.M. 6A/1202", "Boost4": "A.M. 6A/1202",
    "Coolant1": "A.M. 6A/1141", "Coolant2": "A.M. 6A/1141", "Coolant3": "A.M. 6A/1141", "Coolant4": "A.M. 6A/1141",
    "OilTemp1": "A.M. 6A/1142", "OilTemp2": "A.M. 6A/1142", "OilTemp3": "A.M. 6A/1142", "OilTemp4": "A.M. 6A/1142",
    "FuelQty": "A.M. 6A/1271",
    "FlapInd": "A.M. 6A/1318",
    "VoltsAmps": "A.M. 5C/864",
}

# Authentic Avro Lancaster B Mk I (R5868 "S for Sugar", PO-S, 467 Sqn RAAF) etched placards
LANCASTER_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ('AVRO LANCASTER B.I · R5868 "PO-S"', "4× ROLLS-ROYCE MERLIN XX · 467 SQN RAAF · VNE 360 MPH", 8.8, "yellow"),
    "Quadrant": ("AVRO 4-MERLIN CONTROL QUADRANT", "THROTTLES 1-4 · AIRSCREW RPM · FEATHER · GRAVINER FIRE", 6.56, "dark"),
    "Undercarriage": ("UNDERCARRIAGE & FLAP INDICATOR", "PORT  ·  UP / UNSAFE  ·  STBD", 4.45, "dark"),
    "Engineer": ("FLIGHT ENGINEER · FUEL & 24V BUS", "TANKS 1-3 PORT/STBD · X-FEED · MASTER COCKS", 3.8, "dark"),
    "Overhead": ("WING DE-ICER · BOMB DOORS · JETTISON", "MAGNETOS 1-4 · STARTER · BOOSTER · WIPER", 17.81, "red"),
    "Radio": ("R1155 / T1154 WIRELESS · OXYGEN · BRAKES", "PILOT · F/ENG · NAV · BOMB · W/OP · TURRETS", 3.23, "blue"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(LANCASTER_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(LANCASTER_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_lancaster_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Avro Lancaster B Mk I 4× Merlin XX dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (20, 22, 22))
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

    for idx, (name, spec) in enumerate(LANCASTER_DIALS.items()):
        rng = random.Random(idx * 277 + 5868)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(16, 25) for _ in range(48 * 48)])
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
            ink = (234, 240, 198)
            muted = (170, 176, 146)
        else:
            ink = (228, 228, 214)
            muted = (162, 166, 156)

        label, unit, marks, angles, divisions = spec
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(50, 56, 54), width=2)

        for a0, a1, col in LANCASTER_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                if len(marks) >= 11:
                    fsize, rad_txt = 22, 150
                elif len(marks) >= 9:
                    fsize, rad_txt = 24, 152
                elif len(marks) >= 7:
                    fsize, rad_txt = 28, 150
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
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(44, 48, 48), outline=(82, 86, 84), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(15, 17, 17), width=2)

        if label and name != "TurnBank":
            f_lbl = fonts[22 if len(label) > 11 else (26 if len(label) > 8 else 30)]
            y_lbl = 196 if name in {"PitchTrim", "RollTrim", "YawTrim"} else 186
            draw.text((c, y_lbl), label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name != "TurnBank":
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in RAF_AM_CODES:
            draw.text((c, 404), RAF_AM_CODES[name], font=fonts[16], fill=(120, 126, 118), anchor="mm")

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

        elif name in {"FuelQty", "FlapInd", "VoltsAmps", "OilPress", "Ammeter"}:
            ang_park = {"FuelQty": 74.0, "FlapInd": -118.0, "VoltsAmps": 68.0,
                        "OilPress": 26.0, "Ammeter": 24.0}[name]
            px1, py1 = dial_pt(ang_park, 174)
            px0, py0 = dial_pt(ang_park + 180, 36)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 36, 36), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip


    for name, (l1, l2, aspect, style) in LANCASTER_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (22, 24, 24),
            "red": (128, 24, 22),
            "yellow": (178, 140, 30),
            "blue": (28, 60, 92),
        }
        fg_map = {
            "dark": ((236, 234, 214), (186, 188, 178), (152, 156, 148)),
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
    """Synthesize 7 seamless 512x512 procedural RAF Avro Lancaster B Mk I PBR material sets:
    RAF Night matte black crinkle, RAF Interior Grey-Green (BS 283), Night greenhouse frame,
    Avro doped grey-silver interior primer, brushed Hiduminium alloy, dark oxblood pebbled leather,
    and ribbed vulcanized rubber."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19440467)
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

    # 1. RAF Night Matte Black Crinkle Instrument Shroud/Panel (#1c1e1f)
    crinkle_h = 0.56 * _tile_noise(168) + 0.32 * _tile_noise(96) + 0.18 * _tile_noise(32)
    crinkle_alb = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_alb[..., 0] = np.clip(28 + crinkle_h * 18, 14, 52)
    crinkle_alb[..., 1] = np.clip(30 + crinkle_h * 18, 16, 54)
    crinkle_alb[..., 2] = np.clip(31 + crinkle_h * 18, 17, 55)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.4)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(182 + crinkle_h * 28, 138, 230)
    crinkle_orm[..., 2] = 14

    # 2. RAF Interior Grey-Green (BS 283 / MAP Spec #667a63)
    grain_x = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    gg_h = 0.28 * grain_x + 0.42 * _tile_noise(64) + 0.30 * _tile_noise(16)
    gg_alb = np.zeros((n, n, 3), dtype=np.uint8)
    gg_alb[..., 0] = np.clip(102 + gg_h * 22, 70, 136)
    gg_alb[..., 1] = np.clip(122 + gg_h * 24, 86, 156)
    gg_alb[..., 2] = np.clip(99 + gg_h * 20, 68, 132)
    gg_nrm = _height_to_normal(gg_h, 1.25)
    gg_orm = np.zeros((n, n, 3), dtype=np.uint8)
    gg_orm[..., 0] = 255
    gg_orm[..., 1] = np.clip(164 + gg_h * 26, 124, 206)
    gg_orm[..., 2] = 32

    # 3. RAF Night / Dark Anti-Glare Greenhouse Framing (#262b28)
    frm_h = 0.25 * _tile_noise(96) + 0.45 * _tile_noise(28) + 0.30 * _tile_noise(12)
    frm_alb = np.zeros((n, n, 3), dtype=np.uint8)
    frm_alb[..., 0] = np.clip(38 + frm_h * 16, 22, 62)
    frm_alb[..., 1] = np.clip(43 + frm_h * 16, 26, 68)
    frm_alb[..., 2] = np.clip(40 + frm_h * 15, 24, 64)
    frm_nrm = _height_to_normal(frm_h, 1.2)
    frm_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frm_orm[..., 0] = 255
    frm_orm[..., 1] = np.clip(140 + frm_h * 26, 102, 184)
    frm_orm[..., 2] = 44

    # 4. Avro Doped Interior Grey-Silver Structural Primer (#7d877e)
    pr_h = 0.35 * _tile_noise(72) + 0.40 * _tile_noise(24) + 0.25 * _tile_noise(10)
    pr_alb = np.zeros((n, n, 3), dtype=np.uint8)
    pr_alb[..., 0] = np.clip(125 + pr_h * 22, 92, 160)
    pr_alb[..., 1] = np.clip(135 + pr_h * 22, 98, 168)
    pr_alb[..., 2] = np.clip(126 + pr_h * 20, 92, 160)
    pr_nrm = _height_to_normal(pr_h, 1.3)
    pr_orm = np.zeros((n, n, 3), dtype=np.uint8)
    pr_orm[..., 0] = 255
    pr_orm[..., 1] = np.clip(136 + pr_h * 24, 100, 178)
    pr_orm[..., 2] = 104

    # 5. Brushed Hiduminium / Duralumin Alloy (Avro yoke column, rudder pedals, quadrant gates)
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    alloy_h = 0.60 * streak + 0.30 * _tile_noise(128) + 0.10 * _tile_noise(24)
    alloy_alb = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_alb[..., 0] = np.clip(168 + alloy_h * 28, 120, 208)
    alloy_alb[..., 1] = np.clip(173 + alloy_h * 28, 124, 212)
    alloy_alb[..., 2] = np.clip(172 + alloy_h * 28, 122, 211)
    alloy_nrm = _height_to_normal(alloy_h, 1.45)
    alloy_orm = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_orm[..., 0] = 255
    alloy_orm[..., 1] = np.clip(82 + alloy_h * 28, 50, 126)
    alloy_orm[..., 2] = 218

    # 6. Dark Oxblood-Brown Pebbled Leather (seat pads, headrests, crash brow, chart case)
    leather_h = 0.55 * _tile_noise(128) + 0.30 * _tile_noise(48) + 0.15 * _tile_noise(16)
    leather_alb = np.zeros((n, n, 3), dtype=np.uint8)
    leather_alb[..., 0] = np.clip(54 + leather_h * 18, 28, 80)
    leather_alb[..., 1] = np.clip(32 + leather_h * 14, 16, 54)
    leather_alb[..., 2] = np.clip(26 + leather_h * 12, 13, 44)
    leather_nrm = _height_to_normal(leather_h, 2.5)
    leather_orm = np.zeros((n, n, 3), dtype=np.uint8)
    leather_orm[..., 0] = 255
    leather_orm[..., 1] = np.clip(180 + leather_h * 28, 140, 222)
    leather_orm[..., 2] = 6

    # 7. Ribbed Vulcanized Dark Rubber (floorboards, heel mats, yoke grips, seals, oxygen hose)
    rib = 0.40 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.40 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_alb = np.zeros((n, n, 3), dtype=np.uint8)
    rub_alb[..., 0] = np.clip(28 + rub_h * 11, 15, 46)
    rub_alb[..., 1] = np.clip(30 + rub_h * 11, 17, 48)
    rub_alb[..., 2] = np.clip(30 + rub_h * 11, 17, 48)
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
# Exterior LOD0 BVH & Exact Lancaster Greenhouse Canopy + Side Blisters
# ---------------------------------------------------------------------------


def _extract_canopy_components(glass_obj: bpy.types.Object) -> dict:
    """Extract main stepped greenhouse canopy + port/starboard blown side observation blisters
    from lancaster-b1_lod0.glb's ExteriorGlass mesh."""
    mw = glass_obj.matrix_world
    bm = bmesh.new()
    bm.from_mesh(glass_obj.data)
    bm.faces.ensure_lookup_table()

    # Keep only flight-deck greenhouse & blown side blisters (Y in [1.24, 4.95], Z >= 1.15).
    # Excludes FN.5 nose turret (Y >= 5.69), bomb-aimer blister (Y >= 6.21), astrodome (Y <= 1.17),
    # dorsal turret (Y <= -5.93), and tail turret (Y <= -12.87).
    fd_faces = []
    for f in bm.faces:
        c = sum((mw @ v.co for v in f.verts), Vector()) / len(f.verts)
        if 1.24 <= c.y <= 4.95 and c.z >= 1.15:
            fd_faces.append(f)

    def qkey(v: Vector) -> tuple[int, int, int]:
        return (int(round(v.x * 1000)), int(round(v.y * 1000)), int(round(v.z * 1000)))

    key_to_faces: dict[tuple[int, int, int], list[int]] = {}
    face_pts: list[list[Vector]] = []
    face_vkeys: list[list[tuple[int, int, int]]] = []
    for idx, f in enumerate(fd_faces):
        pts = [mw @ v.co for v in f.verts]
        ks = [qkey(p) for p in pts]
        face_pts.append(pts)
        face_vkeys.append(ks)
        for k in ks:
            key_to_faces.setdefault(k, []).append(idx)

    visited = [False] * len(fd_faces)
    comps: list[dict] = []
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

        k_to_idx: dict[tuple[int, int, int], int] = {}
        verts: list[Vector] = []
        faces: list[tuple[int, ...]] = []
        for fi in comp:
            f_idx = []
            for p, k in zip(face_pts[fi], face_vkeys[fi]):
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
        comps.append({
            "verts": verts,
            "faces": faces,
            "bounds": (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)),
        })

    bm.free()

    main_canopy = None
    blister_l = None
    blister_r = None
    for cp in comps:
        x0, x1, y0, y1, _, _ = cp["bounds"]
        if y1 - y0 > 2.5:
            main_canopy = cp
        elif x1 < 0.0:
            blister_l = cp
        elif x0 > 0.0:
            blister_r = cp

    if main_canopy is None or blister_l is None or blister_r is None:
        raise RuntimeError(f"Unexpected Lancaster flight-deck glass components: {len(comps)}")

    return {
        "main_canopy": main_canopy,
        "blister_l": blister_l,
        "blister_r": blister_r,
    }


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import lancaster-b1_lod0.glb once to extract ExteriorSkin/Glass/Frame BVHs + canopy meshes."""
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

    canopy_parts = _extract_canopy_components(glass_obj)

    return {
        "skin_bvh": bvh_for([skin_obj]),
        "glass_bvh": bvh_for([glass_obj]),
        "hull_bvh": bvh_for([skin_obj, glass_obj]),
        "full_bvh": bvh_for([skin_obj, glass_obj, frame_obj]),
        **canopy_parts,
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree, skin_bvh: BVHTree | None = None) -> float:
    """Measure exact outermost safe interior half-width inside Lancaster hull at (y, z)."""
    y_q = max(1.30, min(4.88, y))
    res = 0.84
    hit2, _, _, _ = hull_bvh.ray_cast(Vector((1.35, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.33)
    if hit2 is not None and 0.04 < abs(hit2.x) < 1.25:
        res = abs(hit2.x)
    else:
        hit, _, _, _ = hull_bvh.ray_cast(Vector((0.01, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.35)
        if hit is not None and 0.04 < abs(hit.x) < 1.25:
            res = abs(hit.x)
    if skin_bvh is not None and z < 1.38:
        hs, _, _, _ = skin_bvh.ray_cast(Vector((1.35, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.33)
        if hs is not None and 0.04 < abs(hs.x) < 1.25:
            res = min(res, abs(hs.x))
    return res


def hull_top_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    """Measure exact exterior greenhouse canopy/fuselage top Z at (x, y)."""
    y_q = max(1.30, min(4.88, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 2.80)), Vector((0.0, 0.0, -1.0)), 2.20)
    if hit is not None and hit.z > 0.80:
        return float(hit.z)
    return 1.95


def _clamp_inside_hull(
    x: float,
    y: float,
    z: float,
    hull_bvh: BVHTree,
    skin_bvh: BVHTree | None = None,
    margin: float = 0.026,
) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = hull_outer_x(y, z, hull_bvh, skin_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    tz = hull_top_z(x, y, hull_bvh)
    if z > tz - margin:
        z = tz - margin
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Avro Lancaster B Mk I Cockpit Builder Context
# ---------------------------------------------------------------------------


class LancasterShowcaseCockpit:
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
        primer_alb, primer_nrm, primer_orm = surface_maps["primer"]
        alloy_alb, alloy_nrm, alloy_orm = surface_maps["alloy"]
        leather_alb, leather_nrm, leather_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names match cockpit_geometry.toml globs (*Frame*, *Crackle*, *Blind*).
        panel_mat = image_material("LancasterPanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("LancasterBlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        subpanel_mat = image_material("LancasterSubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        green_mat = image_material("LancasterGreyGreenTub", green_alb, green_nrm, uv_scale=2.4, orm_path=green_orm)
        frame_mat = image_material("LancasterNightFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        primer_mat = image_material("LancasterAvroPrimer", primer_alb, primer_nrm, uv_scale=2.8, orm_path=primer_orm)
        alloy_mat = image_material("LancasterHiduminium", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm)
        leather_mat = image_material("LancasterLeather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("LancasterRubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "subpanel": subpanel_mat,
            "paint": green_mat,
            "frame": frame_mat,
            "flange": material("LancasterFrameFlange", (.048, .056, .048), .44, .24),
            "primer": primer_mat,
            "alloy": alloy_mat,
            "steel": material("LancasterGunmetalSteel", (.24, .25, .25), .34, .82),
            "armour_steel": material("LancasterArmourSteel", (.14, .16, .15), .48, .66),
            "fastener": material("LancasterFasteners", (.34, .35, .34), .36, .74),
            "black": material("LancasterBakelite", (.020, .020, .021), .36, .03),
            "doorway": material("LancasterFuselageDark", (.012, .013, .012), .88, .02),
            "curtain": material("LancasterBlackoutCloth", (.018, .019, .020), .92, .0, double_sided=True),
            "wood": material("LancasterNavMahogany", (.22, .12, .062), .58, .02),
            "chart": material("LancasterMapSheet", (.74, .70, .58), .82, .0),
            "brass": material("LancasterBrass", (.48, .32, .088), .34, .84),
            "copper": material("LancasterCopper", (.46, .20, .092), .38, .80),
            "oxide": material("LancasterOxideFlange", (.160, .066, .044), .54, .20),
            "red": material("LancasterRed", (.54, .036, .022), .36, .05),
            "amber": material("LancasterAmberLamp", (.78, .44, .035), .28, .04),
            "yellow": material("LancasterYellow", (.76, .52, .034), .42, .02),
            "green": material("LancasterGreenLamp", (.065, .245, .090), .28, .04),
            "blue": material("LancasterBlue", (.048, .152, .360), .38, .08),
            "oxygen_blue": material("LancasterOxygenSlate", (.044, .078, .112), .44, .20),
            "leather": leather_mat,
            "webbing": material("LancasterSuttonWebbing", (.34, .31, .21), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("LancasterNeedle", (.88, .86, .66), .48, .04),
            "armour_edge": material("LancasterArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("LancasterDialAtlas", atlas_path, roughness=.64, metallic=.04),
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
        spec = LANCASTER_PLACARDS.get(slot_key)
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

    def face_side(self, name: str, xyz, r: float, tile: str, facing_x: float = -1.0):
        """Circular dial facing -X (port) or +X (starboard) for Flight Engineer / Radio panels."""
        n = 32
        s = 1.0 if facing_x > 0 else -1.0
        verts = [(0.0, s * r * math.cos(math.tau * i / n), r * math.sin(math.tau * i / n)) for i in range(n)]
        obj = self.card(name, verts, [tuple(range(n))], "dial")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vi = obj.data.loops[li].vertex_index
                _, vy, vz = obj.data.vertices[vi].co
                u, v = .5 + .5 * s * vy / r, .5 + .5 * vz / r  # u = screen right seen from -s*X
                uv[li].uv = self.uv(tile, u, v)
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
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "LancasterDialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "LancasterDialAtlas") -> None:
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
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "ArmourEdge", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                ox = hull_outer_x(p.y, p.z, hull_bvh, skin_bvh)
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
        print(f"Avro Lancaster B.I cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# RAF Interior Grey-Green (BS 283) Lancaster Flight-Deck Tub, Single-Pilot
# Armoured Seat, Folding Engineer Jump Seat, Cast Avro Spectacle Yoke, RAF
# Rudder Pedals, Navigator Chart Table, Wireless R1155/T1154 Bay & Blackout
# Curtain Aft Bulkhead
# ---------------------------------------------------------------------------


def build_cabin(c: LancasterShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # 1. Watertight RAF Interior Grey-Green (BS 283) flight-deck tub (Y = 1.460 .. 4.815)
    ys = [AFT_BULKHEAD_Y + i * (FWD_FIREWALL_Y - 0.005 - AFT_BULKHEAD_Y) / 28 for i in range(29)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        # Canopy lower sill sits at Z = 1.18; tuck tub rim cleanly below sill at Z = 1.185
        z_hi = 1.185 if y < 4.66 else max(1.135, 1.185 - (y - 4.66) * 0.30)
        z_levels = [
            FLOOR_Z - 0.018,
            FLOOR_Z + 0.070,
            0.960,
            1.075,
            z_hi,
        ]
        inset = 0.032
        pts = [(0.0, y, FLOOR_Z - 0.022)]
        for z in z_levels:
            ox = hull_outer_x(y, z, hull_bvh, skin_bvh)
            x_lim = max(0.56, ox - inset)
            pts.append(_clamp_inside_hull(x_lim, y, z, hull_bvh, skin_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Flight deck cockpit tub shell", rings, "paint", thickness=0.006, smooth=True)

    # 2. Forward Nose Firewall Bulkhead (Y = 4.805) sealing nose bay behind main panel
    fwd_y = FWD_FIREWALL_Y - 0.015
    z_f2 = min(1.340, hull_top_z(0.0, fwd_y, hull_bvh) - 0.040)
    ox_f0 = hull_outer_x(fwd_y, FLOOR_Z, hull_bvh, skin_bvh) - 0.044
    ox_f1 = hull_outer_x(fwd_y, 1.060, hull_bvh, skin_bvh) - 0.044
    ox_f2 = hull_outer_x(fwd_y, z_f2, hull_bvh, skin_bvh) - 0.052
    c.plate("Forward nose firewall bulkhead", [
        (-ox_f0, FLOOR_Z - 0.010), (ox_f0, FLOOR_Z - 0.010),
        (ox_f1, 1.060), (ox_f2, z_f2),
        (-ox_f2, z_f2), (-ox_f1, 1.060),
    ], fwd_y, .016, "primer", .003)

    # Starboard forward crawlway hatch recess leading down to bomb-aimer's nose compartment
    c.box("Bomb-aimer crawlway hatch frame", (0.340, fwd_y - 0.010, FLOOR_Z + 0.160), (.360, .022, .300), "frame", .004)
    c.box("Bomb-aimer crawlway dark recess", (0.340, fwd_y - 0.018, FLOOR_Z + 0.160), (.310, .010, .250), "doorway", .002)

    # 3. Aft Navigator Bay Bulkhead & RAF Bomber Command Blackout Curtain Frame (Y = AFT_BULKHEAD_Y = 1.460)
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.012, 0.98, 1.16, 1.32, 1.48, 1.62, 1.72)
    aft_sb = []
    for z in aft_zs:
        ox = hull_outer_x(y_aft, z, hull_bvh, skin_bvh) - 0.036
        tz_c = hull_top_z(max(0.18, ox * 0.5), y_aft, hull_bvh) - 0.036
        if z <= tz_c:
            aft_sb.append((max(0.22, ox), z))
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft navigator bulkhead", lip_aft, y_aft, .022, "paint", .004)

    # Main spar companionway doorway & pleated matte-black RAF blackout curtain panels!
    c.box("Aft companionway doorway frame", (0.0, y_aft + .026, 1.240), (.440, .024, .820), "primer", .005)
    c.box("Aft companionway dark recess", (0.0, y_aft + .035, 1.240), (.382, .010, .770), "doorway", .002)
    c.rod("Blackout curtain rail", (-0.340, y_aft + .056, 1.650), (0.340, y_aft + .056, 1.650), .008, "brass", 12)
    for side, sfx in ((-1, "L"), (1, "R")):
        c.rod(f"Blackout curtain bracket {sfx}", (side * 0.330, y_aft + .018, 1.650),
              (side * 0.330, y_aft + .058, 1.650), .007, "brass", 10)
    for side, sfx in ((-1, "L"), (1, "R")):
        curt_rings = []
        for kz in range(7):
            zz = 0.840 + kz * (1.640 - 0.840) / 6.0
            row = []
            for kx in range(9):
                u = kx / 8.0
                x_base = side * (0.120 + u * 0.220)
                pleat_y = y_aft + 0.056 + 0.016 * math.sin(u * math.pi * 5.0)
                row.append((x_base, pleat_y, zz))
            curt_rings.append(row if side > 0 else list(reversed(row)))
        c.skin(f"Aft blackout curtain {sfx}", curt_rings, "curtain", thickness=0.005, smooth=True)
        c.box(f"Blackout curtain tieback {sfx}", (side * 0.240, y_aft + .064, 1.180), (.160, .026, .028), "webbing", .003)

    # Vertical Avro structural bulkhead stiffeners
    for bx in (-0.64, -0.44, 0.44, 0.64):
        z_max_s = min(1.60, hull_top_z(bx, y_aft + 0.03, hull_bvh) - 0.060)
        h_s = max(0.24, z_max_s - (FLOOR_Z + 0.02))
        zc_s = FLOOR_Z + 0.02 + 0.5 * h_s
        ox_top = hull_outer_x(y_aft + 0.03, z_max_s, hull_bvh, skin_bvh) - 0.042
        if abs(bx) + 0.014 < ox_top:
            c.box("Aft bulkhead stiffener", (bx, y_aft + .026, zc_s), (.020, .016, h_s), "primer", .002)

    # 4. Forward Night Matte-Black Anti-Glare Coaming Deck (Y = PANEL_Y .. 4.810)
    cowl_ys = [PANEL_Y + 0.004, 4.58, 4.66, 4.74, 4.805]
    cowl_rings = []
    n_cx = 15
    for cy in cowl_ys:
        t = (cy - (PANEL_Y + 0.004)) / (4.805 - (PANEL_Y + 0.004))
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            z_brow = 1.505 - 0.042 * (u * u)
            z_foot = 1.350 - 0.055 * (u * u)
            z_target = z_brow * (1.0 - t) + z_foot * t
            ox_c = hull_outer_x(cy, z_target, hull_bvh, skin_bvh) - 0.038
            x = u * min(0.760, ox_c)
            tz = hull_top_z(x, cy, hull_bvh)
            z_p = min(z_target, tz - 0.022)
            row.append(_clamp_inside_hull(x, cy, z_p, hull_bvh, skin_bvh, margin=0.032))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)

    # 5. Structural Avro Ring Formers, Sidewall Longerons, Rivets & Conduits (Y = 1.60..4.68)
    for side in (-1, 1):
        for yf in (1.75, 2.25, 2.75, 3.25, 3.75, 4.25, 4.65):
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.94, 1.06, 1.17):
                ox = hull_outer_x(yf, z, hull_bvh, skin_bvh)
                rib_pts.append(_clamp_inside_hull(side * max(0.66, ox - 0.036), yf, z, hull_bvh, skin_bvh, margin=0.034))
            c.tube("Fuselage ring former", rib_pts, .0090, "primer", 3)
            for px, _, pz in rib_pts[1:]:
                c.rivet("Former rivet", (px - side * .008, yf, pz), (-side, 0, .12), .0024, "fastener")

        for z_str in (1.160, 1.030, 0.900):
            str_pts = []
            for yf in (1.52, 2.05, 2.65, 3.25, 3.85, 4.45, 4.76):
                ox = hull_outer_x(yf, z_str, hull_bvh, skin_bvh)
                str_pts.append(_clamp_inside_hull(side * max(0.64, ox - 0.035), yf, z_str, hull_bvh, skin_bvh, margin=0.032))
            c.tube("Fuselage sidewall longeron", str_pts, .0065, "frame", 3)

        # Hydraulic, pneumatic brake & oxygen conduit runs along lower sidewall + clamp saddles
        for j, mkey in enumerate(("rubber", "copper", "oxygen_blue" if side < 0 else "yellow")):
            pts = []
            zc = 0.855 + j * 0.020
            for yf in (1.55, 2.20, 2.95, 3.70, 4.45, 4.74):
                ox = hull_outer_x(yf, zc, hull_bvh, skin_bvh)
                pts.append(_clamp_inside_hull(side * (ox - 0.034), yf, zc, hull_bvh, skin_bvh, margin=0.032))
            c.tube("Sidewall hydraulic conduit", pts, .0048, mkey, 2)
        for yf in (2.00, 2.85, 3.65, 4.35):
            ox = hull_outer_x(yf, 0.875, hull_bvh, skin_bvh)
            c.box("Conduit clamp saddle", (side * (ox - 0.034), yf, 0.875), (.018, .016, .064), "steel", .002)

    # 6. Stiffened Avro Floorboards, Channels & Ribbed Vulcanized Rubber Anti-Slip Mats (FLOOR_Z = 0.800)
    floor_rings = []
    n_fy, n_fx = 20, 15
    for iy in range(n_fy):
        yf = AFT_BULKHEAD_Y + 0.01 + (FWD_FIREWALL_Y - 0.02 - AFT_BULKHEAD_Y) * iy / (n_fy - 1)
        ox = hull_outer_x(yf, FLOOR_Z, hull_bvh, skin_bvh)
        w = max(0.74, ox - 0.036)
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.004 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("Avro flight deck floor pan", floor_rings, "primer", thickness=0.014, smooth=False)
    for x_rib in (-0.68, -0.44, -0.18, 0.18, 0.44, 0.68):
        c.box("Floor stiffener channel", (x_rib, 3.14, FLOOR_Z + .006), (.022, 3.24, .014), "frame", 0.0)

    # Ribbed Rubber Walkways & Pilot Heel Mat (under Port Pilot pedals ONLY!)
    c.box("Center aisle rubber mat", (0.0, 2.75, FLOOR_Z + .010), (.320, 2.25, .008), "rubber", .002)
    c.box("Pilot rubber heel mat", (PILOT_X, 4.44, FLOOR_Z + .011), (.380, .520, .008), "rubber", .002)
    for j in range(12):
        c.box("Pilot heel mat rib", (PILOT_X, 4.21 + j * .038, FLOOR_Z + .017),
              (.350, .010, .005), "rubber", .0015)

    # Raised Port Pilot Seat Plinth (iconic Lancaster raised port pilot deck for greenhouse visibility!)
    c.box("Pilot raised seat plinth", (PILOT_X, 3.74, FLOOR_Z + 0.048), (.460, .480, .088), "paint", .008)
    c.box("Pilot plinth tread lip", (PILOT_X, 3.98, FLOOR_Z + 0.092), (.440, .022, .010), "alloy", .002)

    # 7. Armoured Raised Port Pilot Seat (Y = 3.74 -> headrest at Y = 3.58, 280 mm aft of PILOT_EYE Y = 3.86!)
    _build_lancaster_pilot_seat(c, PILOT_X, 3.740, FLOOR_Z + 0.088, 0.420, 0.540)

    # 8. Starboard Folding Flight Engineer Jump Seat (X = +0.340, Y = 3.45, compact & lower — NO yoke!)
    _build_engineer_jump_seat(c, ENGINEER_X, 3.450, FLOOR_Z)

    # 9. Twin Cast RAF Rudder Pedals with Heel Trays & Toe Straps (PORT PILOT ONLY!)
    _build_raf_rudder_pedals(c, PILOT_X, 4.615, FLOOR_Z)

    # 10. Iconic Cast Avro Single-Pilot Spectacle Control Column (`Stick`) (PORT PILOT ONLY!)
    _build_avro_spectacle_column(c, PILOT_X, 4.215, FLOOR_Z)

    # 11. Aft Navigator's Mahogany Chart Table & Wireless Operator R1155/T1154 Bay (Y = 1.60..3.05)
    _build_navigator_and_wireless_bay(c, hull_bvh, skin_bvh)


def _build_lancaster_pilot_seat(
    c: LancasterShowcaseCockpit,
    x: float,
    y: float,
    base_z: float,
    width: float,
    back_height: float,
) -> None:
    """Raised RAF Bomber Command armoured pilot seat with oxblood leather pads & Sutton harness."""
    for s in (-1, 1):
        xx = x + s * width * 0.31
        c.box("Pilot seat rail", (xx, y, base_z + 0.016), (.034, .42, .030), "steel", .004)
        c.box("Pilot seat pedestal", (xx, y - 0.024, base_z + 0.068), (.042, .24, .098), "frame", .007)
    c.box("Pilot seat pan", (x, y, base_z + 0.128), (width, .340, .048), "paint", .014)
    c.box("Pilot seat cushion", (x, y + 0.010, base_z + 0.162), (width * 0.88, .295, .040),
          "leather", .015, smooth=True)
    for s in (-1, 1):
        c.box("Pilot seat bolster", (x + s * width * 0.44, y - 0.005, base_z + 0.178),
              (.034, .300, .084), "frame", .010)
        c.box("Pilot seat armrest", (x + s * width * 0.45, y - 0.005, base_z + 0.300),
              (.048, .245, .036), "leather", .012, smooth=True)
        c.box("Pilot armrest bracket", (x + s * width * 0.445, y - 0.005, base_z + 0.244),
              (.026, .200, .084), "frame", .004)
    # RAF Bomber Command 8 mm steel flak-armour seatback & headplate
    c.box("Pilot armoured seatback", (x, y - 0.160, base_z + 0.148 + back_height * 0.5),
          (width + 0.024, .022, back_height + 0.044), "armour_steel", .008, (0.11, 0, 0))
    c.box("Pilot seat frame back", (x, y - 0.142, base_z + 0.145 + back_height * 0.5),
          (width, .030, back_height), "paint", .012, (0.11, 0, 0))
    c.box("Pilot seat back pad", (x, y - 0.118, base_z + 0.155 + back_height * 0.5),
          (width * 0.86, .040, back_height * 0.86), "leather", .016, (0.11, 0, 0), smooth=True)
    c.box("Pilot headrest armour", (x, y - 0.166, base_z + 0.172 + back_height),
          (.220, .016, .125), "armour_steel", .005)
    c.box("Pilot seat headrest", (x, y - 0.144, base_z + 0.172 + back_height),
          (.184, .046, .104), "leather", .018, smooth=True)
    for s in (-1, 1):
        c.rod("Pilot headrest post", (x + s * 0.056, y - 0.158, base_z + 0.122 + back_height),
              (x + s * 0.056, y - 0.152, base_z + 0.178 + back_height), .008, "steel", 10)
    # 4-point RAF Sutton buff webbing harness + circular brass quick-release box
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin("Pilot shoulder harness", [[(u - .021, yy, zz), (u + .021, yy, zz)] for yy, zz in (
            (y - 0.154, base_z + 0.142 + back_height),
            (y - 0.110, base_z + 0.138 + back_height),
            (y - 0.098, base_z + 0.136 + back_height * 0.68),
            (y - 0.088, base_z + 0.134 + back_height * 0.36),
            (y + 0.034, base_z + 0.186),
            (y + 0.102, base_z + 0.186),
        )], "webbing", .003)
        c.box("Pilot harness adjuster", (u, y - 0.090, base_z + 0.134 + back_height * 0.36),
              (.044, .032, .024), "brass", 0.0)
    c.skin("Pilot lap harness", [[(xx, y - 0.014, zz), (xx, y + 0.026, zz)] for xx, zz in (
        (x - width * 0.46, base_z + 0.136),
        (x - width * 0.38, base_z + 0.184),
        (x + width * 0.38, base_z + 0.184),
        (x + width * 0.46, base_z + 0.136),
    )], "webbing", .003)
    c.disk("Pilot Sutton buckle", (x, y + 0.010, base_z + 0.188), .028, .016, "brass", 20, (0, 0, 1))


def _build_engineer_jump_seat(c: LancasterShowcaseCockpit, x: float, y: float, floor: float) -> None:
    """Compact starboard Flight Engineer folding jump seat (slightly aft & lower, NO control yoke)."""
    for s in (-1, 1):
        xx = x + s * 0.145
        c.rod("Engineer seat leg fwd", (xx, y + 0.110, floor + 0.008), (xx, y + 0.110, floor + 0.175), .010, "steel", 12)
        c.rod("Engineer seat leg aft", (xx, y - 0.120, floor + 0.008), (xx, y - 0.120, floor + 0.175), .010, "steel", 12)
        c.rod("Engineer seat brace", (xx, y - 0.120, floor + 0.040), (xx, y + 0.110, floor + 0.155), .007, "steel", 10)
        c.disk("Engineer seat foot", (xx, y + 0.110, floor + 0.010), .018, .012, "frame", 12, (0, 0, 1))
        c.disk("Engineer seat foot aft", (xx, y - 0.120, floor + 0.010), .018, .012, "frame", 12, (0, 0, 1))
    c.box("Engineer jump seat pan", (x, y, floor + 0.182), (.360, .310, .034), "paint", .010)
    c.box("Engineer jump seat cushion", (x, y + 0.008, floor + 0.210), (.320, .275, .034),
          "leather", .012, smooth=True)
    # Compact folding tubular backrest
    for s in (-1, 1):
        c.rod("Engineer backrest tube", (x + s * 0.140, y - 0.145, floor + 0.180),
              (x + s * 0.140, y - 0.175, floor + 0.560), .0095, "steel", 12)
    c.box("Engineer backrest pad", (x, y - 0.152, floor + 0.420), (.310, .042, .240),
          "leather", .014, (0.08, 0, 0), smooth=True)


def _build_raf_rudder_pedals(c: LancasterShowcaseCockpit, sx: float, py: float, floor: float) -> None:
    """Twin cast Hiduminium RAF Rudder Pedals with heel trays & toe straps (Port Pilot ONLY)."""
    c.rod("Rudder torque crossbar", (sx - 0.195, py + 0.075, floor + 0.022),
          (sx + 0.195, py + 0.075, floor + 0.022), .012, "steel", 14)
    for s, slbl in ((-1, "L"), (1, "R")):
        px = sx + s * 0.128
        c.box(f"Rudder pillow block {slbl}", (sx + s * 0.185, py + 0.075, floor + 0.022),
              (.026, .040, .034), "frame", .003)
        c.rod(f"Rudder pedal arm {slbl}", (px, py + 0.075, floor + 0.022),
              (px, py, floor + 0.165), .011, "steel", 14)
        c.rod(f"Rudder return link {slbl}", (px + s * 0.024, py + 0.075, floor + 0.022),
              (px + s * 0.024, py + 0.008, floor + 0.152), .0065, "brass", 10)
        # Cast Hiduminium RAF rudder pedal bar + curved heel tray
        c.plate(f"RudderPedal{slbl}", [
            (px - 0.052, floor + 0.112), (px + 0.052, floor + 0.112),
            (px + 0.056, floor + 0.160), (px + 0.044, floor + 0.252),
            (px - 0.044, floor + 0.252), (px - 0.056, floor + 0.160),
        ], py, .016, "alloy", .004)
        c.box(f"Rudder heel tray {slbl}", (px, py - 0.046, floor + 0.112), (.106, .096, .014), "alloy", .003)
        for i in range(5):
            c.box(f"Rudder pedal rib {slbl}", (px, py - 0.004, floor + 0.132 + i * .024),
                  (.080, .012, .005), "frame", .0015)
        # Buff webbing toe strap arch over pedal
        strap_pts = [
            (px - 0.048, py - 0.004, floor + 0.195),
            (px - 0.036, py - 0.040, floor + 0.205),
            (px, py - 0.052, floor + 0.210),
            (px + 0.036, py - 0.040, floor + 0.205),
            (px + 0.048, py - 0.004, floor + 0.195),
        ]
        c.tube(f"Rudder toe strap {slbl}", strap_pts, .0055, "webbing", 2)


def _build_avro_spectacle_column(c: LancasterShowcaseCockpit, yx: float, yy: float, floor: float) -> None:
    """Iconic cast Avro Lancaster single-pilot Spectacle Control Column (`Stick`) with
    Dunlop pneumatic hand-brake squeeze lever & central AVRO boss (Port side ONLY)."""
    c.box("Avro column floor gimbal", (yx, yy, floor + 0.054), (.142, .142, .084), "frame", .010)
    c.disk("Avro column boot collar", (yx, yy, floor + 0.098), .056, .014, "steel", 22, (0, 0, 1))
    # Pleated rubber floor gaiter boot
    n_rad, n_rings = 22, 13
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = floor + 0.100 + 0.096 * t
        r = (0.048 - 0.017 * t) + 0.0055 * math.sin(t * math.pi * 6.0)
        boot_rings.append([(yx + r * math.cos(math.tau * j / n_rad),
                            yy + r * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.mesh(
        "Avro column rubber gaiter",
        [p for ring in boot_rings for p in ring],
        [(i * n_rad + j, i * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + j)
         for i in range(n_rings - 1) for j in range(n_rad)],
        "rubber",
        smooth=True,
    )
    # Angled cast Hiduminium control column rising cleanly to pilot chest height
    top_y = yy - 0.092
    top_z = floor + 0.495
    c.tube("Stick", [
        (yx, yy, floor + 0.108),
        (yx, yy - 0.022, floor + 0.235),
        (yx, yy - 0.056, floor + 0.355),
        (yx, top_y, top_z),
    ], .024, "alloy", 3)
    c.disk("Avro column boss", (yx, top_y - 0.006, top_z), .046, .086, "frame", 24, (0, 1, 0))
    c.disk("Avro medallion cap", (yx, top_y - 0.052, top_z), .030, .010, "brass", 22, (0, 1, 0))
    c.disk("Avro medallion rim", (yx, top_y - 0.056, top_z), .018, .006, "black", 18, (0, 1, 0))

    # Iconic Avro semi-circular spectacle horn wheel (open top for clear blind-flying view!)
    wy = top_y - 0.036
    # Curved lower crossbar + rising swept spectacle horns (span +-0.168 m, Z up to top_z + 0.115 = 1.360)
    horn_pts = []
    for k in range(25):
        # Angle from -158 deg (port tip) through -90 (bottom) to -22 deg (starboard tip)
        ang = math.radians(-162.0 + 144.0 * k / 24.0)
        hx = yx + 0.168 * math.cos(ang)
        hz = top_z + 0.068 + 0.132 * math.sin(ang)
        horn_pts.append((hx, wy, hz))
    c.tube("Avro spectacle wheel rim", horn_pts, .0145, "black", 4)
    # Twin diagonal cast spokes from central boss to lower spectacle arc
    for side in (-1, 1):
        c.rod("Avro wheel spoke", (yx + side * 0.028, wy + 0.008, top_z - 0.006),
              (yx + side * 0.115, wy, top_z - 0.044), .012, "alloy", 14)
        # Ribbed vulcanized rubber palm grips along upper spectacle horns
        grip_pts = [
            (yx + side * 0.158, wy, top_z + 0.008),
            (yx + side * 0.168, wy, top_z + 0.054),
            (yx + side * 0.160, wy, top_z + 0.102),
            (yx + side * 0.146, wy, top_z + 0.128),
        ]
        c.tube(f"Avro spectacle grip {'R' if side > 0 else 'L'}", grip_pts, .0175, "rubber", 4)
        c.disk(f"Avro grip cap {'R' if side > 0 else 'L'}",
               (yx + side * 0.146, wy, top_z + 0.134), .016, .010, "alloy", 16, (0, 0, 1))
    # Iconic RAF Dunlop pneumatic wheel-brake squeeze lever hinged beneath the Avro spoke + Bowden cable!
    c.box("Dunlop brake pivot bracket", (yx + 0.036, wy - 0.004, top_z - 0.032), (.024, .022, .024), "steel", .003)
    c.tube("Dunlop pneumatic brake lever", [
        (yx + 0.036, wy - 0.006, top_z - 0.032),
        (yx + 0.068, wy - 0.016, top_z - 0.058),
        (yx + 0.105, wy - 0.018, top_z - 0.068),
    ], .0062, "alloy", 3)
    c.tube("Dunlop brake Bowden cable", [
        (yx + 0.024, top_y + 0.010, top_z - 0.034),
        (yx + 0.024, yy - 0.036, floor + 0.290),
        (yx + 0.022, yy + 0.006, floor + 0.112),
    ], .0045, "rubber", 3)


def _build_navigator_and_wireless_bay(c: LancasterShowcaseCockpit, hull_bvh: BVHTree, skin_bvh: BVHTree) -> None:
    """Aft Navigator's mahogany chart table (port, Y = 2.08..3.02) and Wireless Operator's
    Marconi R1155/T1154 radio rack (starboard, Y = 1.75..2.75), strictly inside s <= 5.75."""
    # 1. Port Navigator's Chart Table (X = -0.45, Y = 2.12..3.00, Z = 1.16)
    nx, ny0, ny1, nz = -0.460, 2.120, 2.980, 1.155
    ox_n = min(hull_outer_x(2.55, nz, hull_bvh, skin_bvh) - 0.044, 0.780)
    w_tab = ox_n - 0.190
    cx_tab = -(0.190 + 0.5 * w_tab)
    c.box("Navigator chart tabletop", (cx_tab, 0.5 * (ny0 + ny1), nz), (w_tab, ny1 - ny0, .026), "wood", .005)
    c.box("Navigator table fiddler rail", (-0.195, 0.5 * (ny0 + ny1), nz + 0.016), (.014, ny1 - ny0, .016), "wood", .002)
    c.box("Navigator chart drawer", (cx_tab, 2.550, nz - 0.052), (w_tab * 0.88, .540, .072), "paint", .005)
    c.rod("Navigator drawer pull", (-0.220, 2.490, nz - 0.052), (-0.220, 2.610, nz - 0.052), .005, "brass", 10)
    for ly in (ny0 + 0.06, ny1 - 0.06):
        c.rod("Navigator table leg", (-0.210, ly, FLOOR_Z + 0.008), (-0.210, ly, nz - 0.010), .012, "primer", 12)
        c.rod("Navigator table wall leg", (-(ox_n - 0.020), ly, FLOOR_Z + 0.008),
              (-(ox_n - 0.020), ly, nz - 0.010), .012, "primer", 12)
    # Navigation chart sheet, leather logbook, brass dividers & Anglepoise chart lamp
    c.box("Navigator plotting chart", (cx_tab + 0.030, 2.620, nz + 0.015), (.380, .520, .004), "chart", 0.0)
    c.box("Navigator leather logbook", (cx_tab + 0.040, 2.260, nz + 0.020), (.210, .160, .014), "leather", .003)
    c.box("Navigator parallel ruler", (cx_tab + 0.060, 2.680, nz + 0.020), (.240, .026, .006), "brass", .001, (0, 0, 0.25))
    # Bakelite Anglepoise chart lamp anchored to port sidewall rail
    lx_base = -(ox_n - 0.036)
    c.disk("Navigator lamp base", (lx_base, 2.860, nz + 0.018), .030, .016, "black", 16, (0, 0, 1))
    c.tube("Navigator lamp gooseneck", [
        (lx_base, 2.860, nz + 0.024),
        (lx_base + 0.020, 2.840, nz + 0.165),
        (lx_base + 0.095, 2.760, nz + 0.235),
        (lx_base + 0.165, 2.710, nz + 0.195),
    ], .0065, "steel", 3)
    c.disk("Navigator lamp shade", (lx_base + 0.175, 2.700, nz + 0.180), .034, .044, "black", 18, (0.3, -0.2, -1.0))

    # 2. Starboard Wireless Operator's Marconi R1155 Receiver & T1154 Transmitter Rack (Y = 1.78..2.78)
    ox_r = min(hull_outer_x(2.28, 1.15, hull_bvh, skin_bvh) - 0.044, 0.780)
    c.box("Wireless desk tabletop", (0.500, 2.280, 1.140), (ox_r - 0.220, .960, .026), "wood", .005)
    for ly in (1.84, 2.72):
        c.rod("Wireless desk leg", (0.240, ly, FLOOR_Z + 0.008), (0.240, ly, 1.132), .012, "primer", 12)
    # R1155 Superhet Receiver (forward unit, Y = 2.34..2.72)
    c.box("Marconi R1155 receiver chassis", (0.560, 2.530, 1.295), (.280, .360, .280), "black", .008)
    c.disk("R1155 main tuning dial", (0.415, 2.560, 1.325), .054, .016, "alloy", 24, (1, 0, 0))
    c.disk("R1155 vernier knob", (0.415, 2.455, 1.275), .022, .018, "black", 18, (1, 0, 0))
    c.disk("R1155 band switch", (0.415, 2.635, 1.250), .020, .018, "brass", 16, (1, 0, 0))
    # T1154 Transmitter (aft unit, Y = 1.88..2.28)
    c.box("Marconi T1154 transmitter chassis", (0.560, 2.080, 1.310), (.280, .370, .310), "black", .008)
    for ky in (1.96, 2.08, 2.20):
        c.disk("T1154 preset tuning dial", (0.415, ky, 1.360), .032, .014, "steel", 18, (1, 0, 0))
        c.disk("T1154 control knob", (0.415, ky, 1.250), .016, .016, "black", 14, (1, 0, 0))
    # Wireless Operator's Brass Morse Key on desk edge
    c.box("Morse key base", (0.310, 2.380, 1.162), (.072, .124, .018), "black", .003)
    c.rod("Morse key arm", (0.310, 2.330, 1.178), (0.310, 2.425, 1.186), .0045, "brass", 10)
    c.disk("Morse key knob", (0.310, 2.430, 1.192), .014, .010, "black", 14, (0, 0, 1))


# ---------------------------------------------------------------------------
# Multi-Pane Lancaster Greenhouse Glazing (`ArmourPane`, `HoodPane`,
# `ArmourEdge`), Internal RAF Night Canopy Bows & Longitudinal Rails (`Inner *`),
# Blown Side Observation Blister Trim Rings, Flush Sill Fairings & Eye Reference
# ---------------------------------------------------------------------------


def build_canopy(c: LancasterShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]
    glass_bvh = ext["glass_bvh"]
    main_canopy = ext["main_canopy"]
    blister_l = ext["blister_l"]
    blister_r = ext["blister_r"]

    def _compute_inward_inset(verts: list[Vector], faces: list[tuple[int, ...]], inset_m: float = 0.0045) -> list[Vector]:
        v_nrms = [Vector((0.0, 0.0, 0.0)) for _ in verts]
        for f in faces:
            if len(f) < 3:
                continue
            p0, p1, p2 = verts[f[0]], verts[f[1]], verts[f[2]]
            fn = (p1 - p0).cross(p2 - p0)
            if fn.length_squared > 1e-12:
                fn.normalize()
                for vi in f:
                    v_nrms[vi] += fn
        out = []
        for v, n in zip(verts, v_nrms):
            to_in = Vector((0.0, min(4.30, max(1.60, v.y)), 1.05)) - v
            if n.length_squared > 1e-10:
                n = n.normalized()
                if n.dot(to_in) < 0.0:
                    n = -n
            else:
                n = to_in.normalized()
            out.append(v + n * inset_m)
        return out

    # 1. Split main_canopy at exact transverse loft ring s = 2.72 (Y = 4.4695 m):
    #    - Faces with mean_y >= 4.470 -> ArmourPane (forward windscreen)
    #    - Faces with mean_y < 4.470  -> HoodPane (aft greenhouse + blown side blisters!)
    #    Both share the EXACT ring of inset vertices at Y = 4.4695 -> 0.00 mm mount gap!
    mc_in = _compute_inward_inset(main_canopy["verts"], main_canopy["faces"], 0.0045)
    bl_in = _compute_inward_inset(blister_l["verts"], blister_l["faces"], 0.0045)
    br_in = _compute_inward_inset(blister_r["verts"], blister_r["faces"], 0.0045)

    armour_map: dict[int, int] = {}
    armour_verts: list[tuple[float, float, float]] = []
    armour_faces: list[tuple[int, ...]] = []
    hood_map: dict[int, int] = {}
    hood_verts: list[tuple[float, float, float]] = []
    hood_faces: list[tuple[int, ...]] = []

    y_split = _y(2.72)  # 4.4695 m (exact loft ring in lancaster-b1_lod0.glb!)
    for f in main_canopy["faces"]:
        cy = sum(main_canopy["verts"][vi].y for vi in f) / len(f)
        if cy >= y_split:
            nf = []
            for vi in f:
                if vi not in armour_map:
                    armour_map[vi] = len(armour_verts)
                    armour_verts.append(tuple(mc_in[vi]))
                nf.append(armour_map[vi])
            armour_faces.append(tuple(nf))
        else:
            nf = []
            for vi in f:
                if vi not in hood_map:
                    hood_map[vi] = len(hood_verts)
                    hood_verts.append(tuple(mc_in[vi]))
                nf.append(hood_map[vi])
            hood_faces.append(tuple(nf))

    # Append 4.5 mm-inset blown side observation blisters directly into HoodPane
    for comp, in_vs in ((blister_l, bl_in), (blister_r, br_in)):
        base = len(hood_verts)
        hood_verts.extend(tuple(v) for v in in_vs)
        hood_faces.extend(tuple(base + vi for vi in f) for f in comp["faces"])

    c.live.append(c.mesh("ArmourPane", armour_verts, armour_faces, "glass", smooth=False))
    c.live.append(c.mesh("HoodPane", hood_verts, hood_faces, "glass", smooth=True))

    # Laminated green glass edge ribbon (`ArmourEdge`) along windscreen bow at s = 2.72
    bow_ring = sorted(
        [mc_in[vi] for vi in armour_map if abs(main_canopy["verts"][vi].y - y_split) < 0.025],
        key=lambda p: math.atan2(p.x, p.z - 1.18),
    )
    if len(bow_ring) >= 4:
        e_in = [p + (Vector((0.0, p.y - 0.12, 1.05)) - p).normalized() * 0.014 for p in bow_ring]
        ne = len(bow_ring)
        ev = [tuple(p) for p in bow_ring] + [tuple(p) for p in e_in]
        ef = [(i, i + 1, i + 1 + ne, i + ne) for i in range(ne - 1)]
        c.live.append(c.mesh("ArmourEdge", ev, ef, "armour_edge", smooth=False))

    # 2. Internal RAF Night Multi-Pane Greenhouse Framing (`Inner *`)
    # Project directly onto ExteriorGlass BVH and offset 4.5 mm inward so every bow/rail hugs the
    # glass <= 5 mm with slim section width 21 mm (<= 45 mm) & PCA depth <= 22 mm (<= 35 mm)!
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

    def _glass_pt_at(s: float, frac_ang: float, inset: float = 0.0045) -> Vector:
        """Ray-cast outward from interior centerline at station s & angular fraction [-1..+1]
        to hit ExteriorGlass cleanly, then step inward by `inset`."""
        y = _y(s)
        origin = Vector((0.0, y, 1.18))
        theta = frac_ang * (math.pi * 0.5)
        d = Vector((math.sin(theta), 0.0, max(0.02, math.cos(theta)))).normalized()
        # Cast inward from outside so we always hit the main greenhouse dome cleanly
        far = origin + d * 1.45
        hit, nrm, _, _ = glass_bvh.ray_cast(far, -d, 1.40)
        if hit is not None and hit.z >= 1.17:
            in_dir = (origin - hit).normalized()
            return hit + in_dir * inset
        # Fallback: nearest point on glass_bvh around expected canopy arch
        approx = Vector((0.84 * math.sin(theta), y, 1.18 + 0.86 * max(0.0, math.cos(theta))))
        loc, _, _, _ = glass_bvh.find_nearest(approx)
        in_dir = (origin - loc).normalized()
        return loc + in_dir * inset

    def _inward_fn(p: Vector) -> Vector:
        return (Vector((0.0, p.y, 1.12)) - p).normalized()

    shadows = []

    # Transverse greenhouse bows matching build_lancaster_b1.py (split into 6 shallow arcs so PCA depth <= 22 mm!)
    bow_stations = (2.32, 2.78, 3.35, 3.95, 4.55, 5.15, 5.60, 5.90)
    arc_spans = (
        (-0.98, -0.74), (-0.74, -0.42), (-0.42, 0.00),
        (0.00, 0.42), (0.42, 0.74), (0.74, 0.98),
    )
    for bi, s_bow in enumerate(bow_stations):
        prof = bow_prof if s_bow in (2.32, 2.78, 5.90) else rail_prof
        for ai, (a0, a1) in enumerate(arc_spans):
            pts = [tuple(_glass_pt_at(s_bow, a0 + (a1 - a0) * k / 6.0, 0.0045)) for k in range(7)]
            c.swept_section(
                f"Inner bow_{bi}_{ai}", pts, prof, _inward_fn,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            shadows.append(c.tube(f"Canopy shadow bow_{bi}_{ai}", pts, .0060, "frame", 2))

    # Longitudinal greenhouse sills, upper roof corner longerons & center windscreen mullion
    for li, a_long in enumerate((-0.97, -0.58, 0.0, 0.58, 0.97)):
        for bi in range(len(bow_stations) - 1):
            s0, s1 = bow_stations[bi], bow_stations[bi + 1]
            pts = [tuple(_glass_pt_at(s0 + (s1 - s0) * k / 5.0, a_long, 0.0045)) for k in range(6)]
            c.swept_section(
                f"Inner long_{li}_{bi}", pts, rail_prof, _inward_fn,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            shadows.append(c.tube(f"Canopy shadow long_{li}_{bi}", pts, .0055, "frame", 2))

    # Iconic Blown Side Observation Blister inner oval trim rings (Port & Starboard, 4 quadrant arcs each)
    for sign, side_tag in ((-1.0, "L"), (1.0, "R")):
        blis_ring = []
        for k in range(25):
            ka = math.tau * k / 24.0
            s_p = 3.45 + 0.355 * math.cos(ka)
            z_p = 1.54 + 0.205 * math.sin(ka)
            y_p = _y(s_p)
            loc, _, _, _ = glass_bvh.find_nearest(Vector((sign * 0.855, y_p, z_p)))
            in_v = Vector((-sign, 0.0, 0.0))
            blis_ring.append(tuple(loc + in_v * 0.0050))
        for q in range(4):
            seg = blis_ring[q * 6:(q + 1) * 6 + 1]
            c.swept_section(
                f"Inner blister_{side_tag}_{q}", seg, rail_prof,
                lambda p, sg=sign: Vector((-sg, 0.0, 0.0)),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )

    # Port Direct-Vision (DV) clear-vision sliding panel latch & rubber weather seal near pilot left shoulder
    c.box("DV window latch base", (-0.775, 4.180, 1.245), (.018, .056, .022), "steel", .002)
    c.rod("DV window sliding handle", (-0.770, 4.168, 1.250), (-0.748, 4.122, 1.268), .0048, "alloy", 10)

    # 3. Flush Watertight Canopy Sill Fairing Skirts & Rubber Weather Seals (Y = 4.805 back to 1.460)
    sill_ys = [4.805, 4.55, 4.20, 3.80, 3.30, 2.70, 2.10, 1.460]
    for side, side_tag in ((-1, "L"), (1, "R")):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            z_ledge = 1.190 if sy < 4.66 else max(1.140, 1.190 - (sy - 4.66) * 0.30)
            ox_l = min(
                hull_outer_x(sy, z_ledge, hull_bvh, skin_bvh),
                hull_outer_x(sy, z_ledge - 0.016, hull_bvh, skin_bvh),
            )
            x_out = ox_l - 0.032
            x_mid = x_out - 0.042
            z_sh = z_ledge - 0.022
            ox_sh = hull_outer_x(sy, z_sh, hull_bvh, skin_bvh)
            x_in = min(x_mid, max(0.50, ox_sh - 0.036))
            z_bot = z_ledge - 0.130
            ox_b = hull_outer_x(sy, z_bot, hull_bvh, skin_bvh)
            x_drop = max(0.56, ox_b - 0.036)
            s_out.append((side * x_out, sy, z_ledge))
            s_mid.append((side * x_mid, sy, z_ledge))
            s_in.append((side * x_in, sy, z_sh))
            s_drop.append((side * x_drop, sy, z_bot))
        rows_s = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {side_tag}", rows_s, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys[1:]:
            zp = 1.196 if sy < 4.66 else max(1.148, 1.196 - (sy - 4.66) * 0.30)
            ox_p = min(
                hull_outer_x(sy, zp, hull_bvh, skin_bvh),
                hull_outer_x(sy, zp - 0.014, hull_bvh, skin_bvh),
            )
            pad_pts.append((side * (ox_p - 0.036), sy, zp))
        c.tube(f"Canopy sill seal rail {side_tag}", pad_pts, .0055, "rubber", 3)

    # 4. Heavy Bomber: NO Forward Reflector Gunsight!
    # Tiny 12x12 mm hidden eye-line reference quad flush on the inner port windscreen along
    # PILOT_EYE (+Y), hidden at runtime (`reflector.Visible = false`) in FighterCockpit.cs!
    hit_g, _, _, _ = glass_bvh.ray_cast(Vector(PILOT_EYE), Vector((0.0, 1.0, 0.0)), 2.0)
    y_ref = (float(hit_g.y) - 0.006) if hit_g is not None else 4.835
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
# Night Matte-Black RAF Main Instrument Panel, Shock-Mounted RAF 6-Pack,
# Center & Starboard 4×4 Rolls-Royce Merlin XX Engine Matrix, Undercarriage &
# Flap Cluster, 3-Axis Trim Pod, P.4/P.8 Bowl Magnetic Compass & Overhead
# Eyebrow Switch / Warning-Lamp Panel
# ---------------------------------------------------------------------------


def build_panel(c: LancasterShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # 1. Port Pilot Main Instrument Board (X in [-0.79, -0.09], uses LancasterPanelCrackle so
    # *Crackle*/*Blind* centroid sits squarely ahead of PILOT_X = -0.340 -> angle ~ 20 deg << 25 deg!)
    y_pb = PANEL_Y + 0.025
    ox_p0 = min(0.790, hull_outer_x(y_pb, 1.185, hull_bvh, skin_bvh) - 0.042)
    ox_p1 = min(0.780, hull_outer_x(y_pb, 1.350, hull_bvh, skin_bvh) - 0.042)
    ox_p2 = min(0.740, hull_outer_x(y_pb, 1.470, hull_bvh, skin_bvh) - 0.044)
    pilot_outline = [
        (-ox_p0, 1.185), (-0.092, 1.185), (-0.092, 1.512),
        (-0.500, 1.506), (-ox_p2, 1.468), (-ox_p1, 1.350),
    ]
    c.plate("Pilot instrument board backing", pilot_outline, PANEL_Y, .022, "paint", .004)
    p_face = c.mesh("Pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in pilot_outline],
                    [tuple(range(len(pilot_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    # Center & Starboard Flight Engineer 4-Merlin Instrument Board (X in [-0.094, +0.79],
    # identical matte black crinkle PBR texture via `subpanel` material)
    stbd_outline = [
        (-0.094, 1.185), (ox_p0, 1.185), (ox_p1, 1.350),
        (ox_p2, 1.468), (0.500, 1.506), (0.120, 1.512), (-0.094, 1.512),
    ]
    c.plate("Engineer instrument board backing", stbd_outline, PANEL_Y, .022, "paint", .004)
    s_face = c.mesh("Engineer instrument board face", [(x, PANEL_Y - .002, z) for x, z in stbd_outline],
                    [tuple(range(len(stbd_outline)))], "subpanel")
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    # Overhanging Night matte-black glare-shield visor hood + rolled oxblood leather crash brow
    brow_pts = [
        (-ox_p2, 1.470), (-0.500, 1.510), (-0.340, 1.515), (0.0, 1.517),
        (0.340, 1.515), (0.500, 1.510), (ox_p2, 1.470),
    ]
    c.tube("Glare shield leather brow", [(x, PANEL_Y - .026, z + .004) for x, z in brow_pts], .011, "leather", 4)
    visor_front = [(x, PANEL_Y - .026, z + .002) for x, z in brow_pts]
    visor_back = [(x, PANEL_Y + .022, z + .002) for x, z in brow_pts]
    c.skin("Glare shield visor hood", [visor_front, visor_back], "black", thickness=0.005, smooth=True)

    # Structural panel stanchions anchoring instrument board to flight-deck floor
    for sx_s in (-0.640, -0.155, 0.155, 0.640):
        c.rod("Panel support strut", (sx_s, PANEL_Y + .020, 1.215),
              (sx_s, PANEL_Y + .020, FLOOR_Z + 0.015), .012, "frame", 12)
    c.box("Port lower switch apron", (-0.420, PANEL_Y + .016, 1.165), (.440, .020, .086),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))
    c.box("Starboard lower switch apron", (0.440, PANEL_Y + .016, 1.165), (.440, .020, .086),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))

    # 2. Shock-Mounted RAF Standard 6-Pack Blind-Flying Panel (centered dead-on PILOT_X = -0.340!)
    blind_outline = [
        (-0.545, 1.288), (-0.135, 1.288), (-0.130, 1.316), (-0.130, 1.484),
        (-0.158, 1.498), (-0.520, 1.498), (-0.545, 1.474),
    ]
    c.plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .010, .010, "rubber", .002)
    c.plate("Blind-flying sub-panel backing", blind_outline, BLIND_Y, .016, "subpanel", .0025)
    b_face = c.mesh("Blind-flying sub-panel face", [(x, BLIND_Y - .0015, z) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    for sx, sz in ((-0.532, 1.302), (-0.524, 1.482), (-0.146, 1.482), (-0.146, 1.302)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - .005, sz), .0076, .010, "rubber", 14)
        c.screw((sx, BLIND_Y - .011, sz), .0028)

    # RAF Standard 6-Pack centered on PILOT_X = -0.340:
    blind_dials = (
        ("Airspeed", -0.446, 1.442, 0.039, "needle", "frame"),
        ("Horizon", -0.340, 1.444, 0.043, "horizon", "frame"),
        ("Climb", -0.234, 1.442, 0.037, "needle", "frame"),
        ("Altitude", -0.446, 1.344, 0.039, None, "frame"),
        ("Direction", -0.340, 1.344, 0.040, "card", "frame"),
        ("TurnBank", -0.234, 1.344, 0.037, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat)

    # Dual RAF Sensitive Altimeter needles (100 ft main + 1000 ft inset)
    c.face("Altimeter thousands inset", (-0.446, BLIND_Y - .009, 1.330), 0.0120, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.446, BLIND_Y - .0125, 1.330), 0.0108, .0008)
    c.needle("NeedleAltitude", (-0.446, BLIND_Y - .0145, 1.344), 0.035, .0016)
    c.disk("Altimeter center cap", (-0.446, BLIND_Y - .016, 1.344), .0036, .002, "black", 14)

    # Live SlipBall in RAF Reid & Sigrist Turn & Slip inclinometer
    c.live.append(c.disk("SlipBall", (-0.234, BLIND_Y - .017, 1.330), .0038, .005, "ink", 18))

    # Yellow Avro Lancaster B.I R5868 "PO-S" Limits placard beneath blind-flying sub-panel
    c.placard_front("Limits", -0.340, PANEL_Y - .005, 1.268, 0.220, 0.025)

    # Undercarriage Live Indicator Lamp Box (Port outboard, X = -0.640, Z = 1.392)
    c.box("Undercarriage indicator box", (-0.640, PANEL_Y - .014, 1.392), (.118, .028, .058), "frame", .004)
    c.placard_front("Undercarriage", -0.640, PANEL_Y - .030, 1.408, 0.098, 0.022)
    for gx, gname, gmat in (
        (-0.670, "GearDownLeft", "green"),
        (-0.640, "GearUp", "red"),
        (-0.610, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .029, 1.378), .0088, .005, "steel", 18)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .032, 1.378), .0062, .006, gmat, 18))

    # Port Flap & Hydraulic Indicator Gauge (X = -0.640, Z = 1.300)
    c.instrument("PortFlapInd", -0.640, PANEL_Y - .002, 1.300, 0.029, None, tile="FlapInd", flange_mat="frame")

    # Pilot 3-Axis Trim Indicator Pod beneath yellow limits placard (X = -0.340, Z = 1.224)
    c.box("Trim indicator pod", (-0.340, PANEL_Y - .016, 1.224), (.196, .044, .054), "frame", .005)
    c.instrument("PitchTrim", -0.396, PANEL_Y - .040, 1.224, 0.020, "needle", flange_mat="frame")
    c.instrument("RollTrim", -0.340, PANEL_Y - .040, 1.224, 0.020, "needle", flange_mat="frame")
    c.instrument("YawTrim", -0.284, PANEL_Y - .040, 1.224, 0.020, "needle", flange_mat="frame")

    # 3. CENTER & STARBOARD 4×4 ROLLS-ROYCE MERLIN XX ENGINE GAUGE MATRIX (X in [-0.07, +0.39])
    # Columns: Merlin #1 (-0.018), Merlin #2 (+0.082), Merlin #3 (+0.182), Merlin #4 (+0.282)
    # Rows: RPM 0-4000 (1.466), Boost -4..+20 psi (1.400), Radiator Coolant 0-150 C (1.334), Oil Temp 0-120 C (1.268)
    eng_xs = (-0.018, 0.082, 0.182, 0.282)
    for idx_e, ex in enumerate(eng_xs, start=1):
        c.instrument(f"Rpm{idx_e}", ex, PANEL_Y - .002, 1.466, 0.027, "needle", tile=f"Rpm{idx_e}", flange_mat="frame")
        c.instrument(f"Boost{idx_e}", ex, PANEL_Y - .002, 1.400, 0.027, "needle", tile=f"Boost{idx_e}", flange_mat="oxide")
        c.instrument(f"Coolant{idx_e}", ex, PANEL_Y - .002, 1.334, 0.026, "needle", tile=f"Coolant{idx_e}", flange_mat="frame")
        c.instrument(f"OilTemp{idx_e}", ex, PANEL_Y - .002, 1.268, 0.026, "needle", tile=f"OilTemp{idx_e}", flange_mat="frame")
        c.instrument(f"EngineOilPress{idx_e}", ex, PANEL_Y - .002, 1.208, 0.019, None, tile="OilPress", flange_mat="frame")
    c.box("Engine matrix divider L", (-0.076, PANEL_Y - .004, 1.352), (.008, .008, .298), "alloy", .001)
    c.box("Engine matrix divider R", (0.340, PANEL_Y - .004, 1.352), (.008, .008, .298), "alloy", .001)

    # 4. Starboard Flight Engineer Systems & Fuel Contents Panel Bank (X in [+0.38, +0.72])
    eng_dials = (
        # Four tank contents gauges (outboard/inboard port & starboard) on the Engineer panel (AP 2062A p24)
        ("FuelQtyPort", 0.400, 1.452, 0.024, None, "FuelQty", "frame"),
        ("FuelQtyPortIn", 0.475, 1.452, 0.024, None, "FuelQty", "frame"),
        ("FuelQtyStbd", 0.550, 1.452, 0.024, None, "FuelQty", "frame"),
        ("FuelQtyStbdIn", 0.625, 1.452, 0.024, None, "FuelQty", "frame"),
        ("StbdFlapInd", 0.400, 1.386, 0.024, None, "FlapInd", "frame"),
        ("StbdVoltsAmps", 0.475, 1.386, 0.024, None, "VoltsAmps", "frame"),
        ("StbdAmmeter", 0.550, 1.386, 0.024, None, "Ammeter", "frame"),
        ("AuxVolts", 0.625, 1.386, 0.024, None, "VoltsAmps", "frame"),
        ("AuxFuel", 0.400, 1.320, 0.024, None, "FuelQty", "frame"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in eng_dials:
        c.instrument(name, ix, PANEL_Y - .002, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # Flight Engineer lower radiator-shutter, oil-dilution & fuel-booster switch strip
    c.box("Engineer panel switch plate", (0.520, PANEL_Y - .010, 1.258), (.290, .022, .054), "black", .004)
    for k in range(8):
        sx = 0.398 + k * 0.035
        c.disk("Engineer switch nut", (sx, PANEL_Y - .022, 1.258), .0054, .005, "steel", 14)
        c.rod("Engineer toggle dolly", (sx, PANEL_Y - .024, 1.258),
              (sx, PANEL_Y - .038, 1.266 if k % 2 == 0 else 1.250), .0022, "alloy", 10)
        if k < 4:
            c.box("Booster coil switch guard", (sx, PANEL_Y - .030, 1.262), (.014, .016, .022), "red", .002)

    # 5. Iconic RAF P.4 / P.8 Bowl Magnetic Compass on Forward Bracket (X = -0.05, clear of pilot sightline!)
    comp_x, comp_y, comp_z = -0.050, 4.460, 1.568
    c.rod("Compass mounting post", (comp_x, comp_y + 0.010, 1.505), (comp_x, comp_y, comp_z - 0.032), .009, "frame", 14)
    c.box("Compass anti-vibration tray", (comp_x, comp_y, comp_z - 0.034), (.082, .082, .014), "alloy", .003)
    c.disk("P8 compass bowl", (comp_x, comp_y, comp_z), .040, .054, "black", 24, (0, 0, 1))
    c.disk("P8 compass grid ring", (comp_x, comp_y, comp_z + 0.028), .042, .010, "brass", 24, (0, 0, 1))
    c.face("P8 compass card", (comp_x, comp_y - 0.039, comp_z), .024, "Compass")
    c.covers.append(c.face("P8 compass glass", (comp_x, comp_y - 0.042, comp_z), .023))

    # 6. OVERHEAD EYEBROW SWITCH & WARNING-LAMP PANEL (tucked under windscreen roof bow s = 2.78!)
    # Y = 4.330, Z = 1.875 -> 255+ mm above PILOT_EYE (Z = 1.620), cleanly inside roof (Z = 2.06)!
    oh_y = 4.330
    oh_z = 1.875
    c.box("Overhead eyebrow switch box", (0.0, oh_y, oh_z), (.660, .105, .052), "frame", .007)
    c.box("Overhead eyebrow faceplate", (0.0, oh_y - .051, oh_z), (.636, .008, .042), "black", .002)
    for ox_b in (-0.270, -0.095, 0.095, 0.270):
        tz_b = hull_top_z(ox_b, oh_y, hull_bvh) - 0.024
        c.rod("Overhead eyebrow strut", (ox_b, oh_y, oh_z + 0.022), (ox_b, oh_y, tz_b), .0065, "frame", 10)
    c.placard_front("Overhead", 0.0, oh_y - .056, oh_z + .012, 0.285, 0.016)

    # Port overhead: 8× Rolls-Royce Merlin XX Magneto switches (pairs for Engines 1-4)
    for k in range(8):
        mx = -0.295 + k * 0.024
        c.disk("Overhead magneto nut", (mx, oh_y - .056, oh_z - 0.006), .0048, .005, "steel", 12)
        c.rod("Overhead magneto toggle", (mx, oh_y - .058, oh_z - 0.006),
              (mx, oh_y - .070, oh_z - 0.014 if k % 2 == 0 else oh_z + 0.002), .0022, "alloy", 10)

    # Center overhead: Guarded Starter / Booster / Wing De-Icer switches + Amber/Green/Red Warning Lamps
    for k, (lx, lcol) in enumerate((
        (-0.065, "amber"), (-0.022, "green"), (0.022, "red"), (0.065, "amber"),
    )):
        c.disk(f"Overhead warning lamp bezel {k}", (lx, oh_y - .056, oh_z - 0.008), .0095, .006, "steel", 16)
        c.disk(f"Overhead warning lamp {k}", (lx, oh_y - .061, oh_z - 0.008), .0068, .008, lcol, 16)

    # Starboard overhead: Bomb Doors, Emergency Jettison & Red Master Alarm Guarded Switches
    for k in range(6):
        tx = 0.125 + k * 0.032
        c.disk("Overhead bomb switch nut", (tx, oh_y - .056, oh_z - 0.006), .0050, .005, "steel", 12)
        c.rod("Overhead bomb toggle", (tx, oh_y - .058, oh_z - 0.006),
              (tx, oh_y - .070, oh_z - 0.012), .0022, "alloy", 10)
        if k in (0, 1, 4, 5):
            c.box("Overhead switch guard", (tx, oh_y - .062, oh_z - 0.006),
                  (.012, .014, .018), "red" if k >= 4 else "yellow", .002)

    # Port Windscreen Wiper Actuator Motor mounted cleanly under upper windscreen header
    wx, wy = -0.340, 4.440
    tz_w = hull_top_z(wx, wy, hull_bvh)
    wz = tz_w - 0.052
    c.box("Windscreen wiper motor", (wx, wy, wz), (.062, .054, .036), "black", .005)
    c.rod("Windscreen wiper drive shaft", (wx, wy + 0.024, wz + 0.004),
          (wx, wy + 0.048, wz + 0.008), .0055, "steel", 10)
    c.rod("Windscreen wiper bracket", (wx, wy - 0.008, wz + 0.014),
          (wx, wy - 0.018, tz_w - 0.024), .0060, "frame", 10)


# ---------------------------------------------------------------------------
# Central Avro 4-Merlin Control Pedestal (4× Throttles with Spherical Knobs,
# 4× Airscrew RPM Levers, 4× Prop Feathering & 4× Fire-Extinguisher Buttons,
# Hydraulic Undercarriage & Flap Levers, Bomb-Jettison & Master Cocks, Large
# Spoked 3-Axis Trim Wheels), Port Pilot Console (R1155/T1154 Radio/Intercom,
# RAF Oxygen Regulator, Pneumatic Brake Catch, Flare Chute & Chart Pocket),
# & Starboard Flight Engineer Electrical/Fuel-Management Panel (Tank Cocks,
# 24V Bus Ammeter/Voltmeter & Guarded Circuit Breakers)
# ---------------------------------------------------------------------------


def build_consoles(c: LancasterShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # =========================================================================
    # 1. CENTRAL AVRO 4-MERLIN CONTROL PEDESTAL
    #    (X in [-0.145, +0.145], Y = 3.96 .. 4.46, rising from FLOOR_Z = 0.800 to Z = 1.240)
    # =========================================================================
    c.box("Avro pedestal lower base", (0.0, 4.210, 0.975), (.264, .480, .350), "paint", .010)
    c.box("Avro pedestal upper housing", (0.0, 4.220, 1.168), (.288, .490, .118), "frame", .010)
    c.box("Avro pedestal top deck", (0.0, 4.220, 1.230), (.272, .472, .012), "black", .003)
    for side, side_tag in ((-1, "L"), (1, "R")):
        c.box(f"Pedestal floor flange {side_tag}",
              (side * 0.146, 4.210, FLOOR_Z + 0.026), (.028, .440, .034), "primer", .003)
        for fy in (4.02, 4.21, 4.40):
            c.disk(f"Pedestal floor bolt {side_tag}",
                   (side * 0.150, fy, FLOOR_Z + 0.046), .0055, .006, "alloy", 6, (0, 0, 1))

    # Brushed Hiduminium Slotted 4-Merlin Quadrant Gate Plate (Y = 4.16 .. 4.43)
    c.box("Merlin quadrant housing", (0.0, 4.300, 1.252), (.264, .260, .038), "frame", .006)
    c.box("Merlin quadrant gate plate", (0.0, 4.300, 1.273), (.250, .244, .008), "alloy", .002)

    # 1a. 4-Lever Rolls-Royce Merlin XX Throttle Quadrant (Port side X = -0.106 .. -0.034 — spherical RAF knobs!)
    for idx_t, tx in enumerate((-0.106, -0.082, -0.058, -0.034), start=1):
        c.box(f"Throttle slot {idx_t}", (tx, 4.300, 1.278), (.007, .192, .006), "black", .0015)
        c.tube(f"Throttle lever {idx_t}", [
            (tx, 4.304, 1.276), (tx, 4.322, 1.348), (tx, 4.338, 1.394),
        ], .0052, "steel", 3)
        c.knob_sculpted(f"Throttle spherical knob {idx_t}", tx, 4.340, 1.402, .0125, .0125, .0125, "black")
        c.disk(f"Throttle collar {idx_t}", (tx, 4.328, 1.368), .0072, .008, "brass", 16, (0, 0, 1))
        # Red hydraulic Propeller Feathering push-button right ahead of each Merlin throttle!
        c.disk(f"Prop feather bezel {idx_t}", (tx, 4.402, 1.279), .0082, .006, "steel", 16, (0, 0, 1))
        c.disk(f"Prop feather button {idx_t}", (tx, 4.402, 1.285), .0060, .009, "red", 16, (0, 0, 1))

    # 1b. 4-Lever Airscrew RPM / Pitch Quadrant (Center X = -0.004 .. +0.056 — tapered RAF paddle grips!)
    for idx_p, px_l in enumerate((-0.004, 0.016, 0.036, 0.056), start=1):
        c.box(f"RPM pitch slot {idx_p}", (px_l, 4.294, 1.278), (.006, .168, .006), "black", .0015)
        c.rod(f"RPM pitch lever {idx_p}", (px_l, 4.282, 1.276), (px_l, 4.294, 1.358), .0040, "alloy", 12)
        c.box(f"RPM pitch paddle {idx_p}", (px_l, 4.296, 1.366), (.011, .016, .018), "black", .002)
        # Red Graviner Engine Fire-Extinguisher push-button ahead of RPM levers!
        c.disk(f"Fire extinguisher bezel {idx_p}", (px_l, 4.402, 1.279), .0078, .006, "brass", 16, (0, 0, 1))
        c.disk(f"Fire extinguisher button {idx_p}", (px_l, 4.402, 1.285), .0056, .009, "red", 16, (0, 0, 1))

    # 1c. 4× Master Fuel Cut-Off & Slow-Running Controls (Starboard edge of gate X = +0.080 .. +0.116)
    for idx_c, cx_l in enumerate((0.080, 0.092, 0.104, 0.116), start=1):
        c.box(f"Master cock slot {idx_c}", (cx_l, 4.290, 1.278), (.005, .142, .006), "black", .0015)
        c.rod(f"Master cock lever {idx_c}", (cx_l, 4.268, 1.276), (cx_l, 4.276, 1.342), .0034, "steel", 10)
        c.knob_sculpted(f"Master cock knob {idx_c}", cx_l, 4.278, 1.349, .0056, .0056, .0070, "red")

    # Quadrant friction lock star-wheel on port cheek + Quadrant etched placard
    c.disk("Quadrant friction wheel", (-0.148, 4.300, 1.252), .024, .012, "black", 20, (1, 0, 0))
    c.disk("Quadrant friction nut", (-0.156, 4.300, 1.252), .0085, .006, "brass", 14, (1, 0, 0))
    c.placard_console("Quadrant", 0.0, 4.145, 1.238, 0.036, 0.236, side=0)

    # 1d. Undercarriage & Flap Hydraulic Selector Gate + Bomb-Jettison Red T-Handle (Y = 3.98 .. 4.13)
    c.box("Hydraulic selector deck", (0.0, 4.055, 1.246), (.246, .134, .026), "frame", .005)
    c.box("Hydraulic selector faceplate", (0.0, 4.055, 1.261), (.232, .120, .006), "black", .002)
    # Undercarriage hydraulic selector lever (wheel knob, port-of-center)
    c.disk("Undercarriage selector bezel", (-0.076, 4.085, 1.266), .009, .005, "steel", 16, (0, 0, 1))
    c.rod("Undercarriage selector lever", (-0.076, 4.085, 1.268), (-0.076, 4.102, 1.314), .0048, "steel", 12)
    c.disk("Undercarriage wheel knob", (-0.076, 4.104, 1.320), .0155, .011, "rubber", 20, (1, 0, 0))
    c.box("Undercarriage safety gate", (-0.076, 4.083, 1.280), (.022, .028, .026), "red", .002)
    # Flap hydraulic selector lever (yellow airfoil tab, center)
    c.disk("Flap selector bezel", (-0.016, 4.085, 1.266), .009, .005, "steel", 16, (0, 0, 1))
    c.rod("Flap selector lever", (-0.016, 4.085, 1.268), (-0.016, 4.070, 1.308), .0046, "steel", 12)
    c.box("Flap airfoil knob", (-0.016, 4.068, 1.312), (.028, .018, .007), "yellow", .002)
    # Emergency Bomb-Jettison Red T-Handle & Bomb-Doors Selector (starboard of deck)
    c.box("Bomb jettison housing", (0.068, 4.055, 1.275), (.084, .096, .030), "yellow", .004)
    c.rod("Bomb jettison stem", (0.068, 4.055, 1.284), (0.068, 4.055, 1.340), .0060, "steel", 12)
    c.rod("Bomb jettison T-handle", (0.068, 4.022, 1.336), (0.068, 4.088, 1.336), .0092, "red", 16)
    for k, ax in enumerate((-0.076, -0.044, -0.012)):
        c.disk(f"Hydraulic master nut {k}", (ax, 4.024, 1.266), .005, .004, "steel", 12, (0, 0, 1))
        c.rod(f"Hydraulic master toggle {k}", (ax, 4.024, 1.268), (ax, 4.030, 1.286), .0022, "alloy", 10)

    # 1e. Large Spoked RAF 3-Axis Trim Handwheels on Central Pedestal!
    # Elevator Trim Wheel on port cheek right at pilot's right hand (X = -0.160)
    ew_x, ew_y, ew_z = -0.160, 4.100, 1.158
    c.disk("Elevator trim hub", (ew_x + 0.014, ew_y, ew_z), .015, .030, "steel", 16, (1, 0, 0))
    ew_pts = [(ew_x, ew_y + 0.088 * math.cos(math.tau * i / 36),
               ew_z + 0.088 * math.sin(math.tau * i / 36)) for i in range(37)]
    c.tube("Elevator trim wheel", ew_pts, .0092, "black", 3)
    for idx in (0, 9, 18, 27):
        c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z), ew_pts[idx], .0050, "steel", 10)
    # Aileron Trim Wheel on starboard cheek (X = +0.160)
    aw_x, aw_y, aw_z = 0.160, 4.100, 1.158
    c.disk("Aileron trim hub", (aw_x - 0.014, aw_y, aw_z), .014, .030, "steel", 16, (1, 0, 0))
    aw_pts = [(aw_x, aw_y + 0.062 * math.cos(math.tau * i / 32),
               aw_z + 0.062 * math.sin(math.tau * i / 32)) for i in range(33)]
    c.tube("Aileron trim wheel", aw_pts, .0080, "black", 3)
    for idx in (0, 8, 16, 24):
        c.rod("Aileron trim spoke", (aw_x, aw_y, aw_z), aw_pts[idx], .0045, "steel", 10)
    # Rudder Trim Wheel on aft face of pedestal (Y = 3.956)
    rw_y, rw_z = 3.956, 1.158
    c.disk("Rudder trim hub", (0.0, rw_y + 0.014, rw_z), .015, .028, "brass", 16, (0, 1, 0))
    rw_pts = [(0.056 * math.cos(math.tau * i / 32), rw_y,
               rw_z + 0.056 * math.sin(math.tau * i / 32)) for i in range(33)]
    c.tube("Rudder trim wheel", rw_pts, .0078, "black", 3)
    for idx in (0, 8, 16, 24):
        c.rod("Rudder trim spoke", (0.0, rw_y, rw_z), rw_pts[idx], .0044, "steel", 10)

    # =========================================================================
    # 2. PORT & STARBOARD SIDEWALL CONSOLE SHELVES (Y = 3.32 .. 4.44, Z_top = 1.105)
    # =========================================================================
    con_ys = [3.32, 3.68, 4.06, 4.44]
    for side, sfx, ix, z_top, z_bot in (
        (-1, "Port", 0.625, 1.105, 0.930),
        (1, "Starboard", 0.600, 1.105, 0.930),
    ):
        top_rings, front_rings = [], []
        for cy in con_ys:
            ox_t = hull_outer_x(cy, z_top, hull_bvh, skin_bvh) - 0.036
            ox_b = hull_outer_x(cy, z_bot, hull_bvh, skin_bvh) - 0.036
            if side < 0:
                top_rings.append([(-ox_t, cy, z_top), (-ix, cy, z_top)])
                front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_b, cy, z_bot)])
            else:
                top_rings.append([(ix, cy, z_top), (ox_t, cy, z_top)])
                front_rings.append([(ox_b, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{sfx} console deck", top_rings, "black", thickness=0.008, smooth=False)
        c.skin(f"{sfx} console carcass", front_rings, "paint", thickness=0.008, smooth=False)
        for cy in (con_ys[0], con_ys[-1]):
            ox_t = hull_outer_x(cy, z_top, hull_bvh, skin_bvh) - 0.036
            ox_b = hull_outer_x(cy, z_bot, hull_bvh, skin_bvh) - 0.036
            c.plate(f"{sfx} console end bulkhead", [
                (side * ix, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * ix, z_top),
            ], cy, .009, "frame", .0015)

    # =========================================================================
    # 3. PORT PILOT SIDEWALL CONSOLE:
    #    - R1155 / T1154 Wireless & Intercom Switchbox + Coiled Headset Cord
    #    - Pneumatic Wheel-Brake Parking Catch & Pressure Valve
    #    - Emergency Flare Chute & Signal Cartridge Rack
    #    - RAF Mk VIII/X Oxygen Regulator & Corrugated Hose
    #    - Riveted Alloy & Leather Pilot Chart Pocket
    # =========================================================================
    # R1155 / T1154 Radio & Intercom Switchbox (Forward Port Console, Y = 4.20 .. 4.40)
    c.box("Radio intercom switchbox", (-0.715, 4.300, 1.136), (.144, .180, .056), "frame", .007)
    c.box("Radio intercom faceplate", (-0.715, 4.300, 1.166), (.130, .164, .008), "black", .002)
    c.placard_console("Radio", -0.715, 4.170, 1.113, 0.044, 0.142, side=0)
    c.disk("Intercom selector dial", (-0.695, 4.325, 1.174), .022, .012, "black", 20, (0, 0, 1))
    c.box("Intercom selector bar", (-0.695, 4.325, 1.182), (.038, .008, .008), "alloy", .0015)
    c.disk("Intercom volume knob", (-0.695, 4.268, 1.174), .015, .012, "black", 18, (0, 0, 1))
    for jy in (4.245, 4.285, 4.325):
        c.disk("Intercom headset jack", (-0.752, jy, 1.172), .0075, .008, "brass", 14, (0, 0, 1))
    c.tube("Intercom headset cord", [
        (-0.752, 4.285, 1.176), (-0.770, 4.210, 1.160), (-0.776, 4.100, 1.132), (-0.764, 3.980, 1.114),
    ], .0042, "rubber", 3)

    # Pneumatic Brake Parking Catch & Pressure Valve Block (Mid-Forward Port Console, Y = 3.98 .. 4.12)
    c.box("Pneumatic brake valve block", (-0.710, 4.050, 1.132), (.110, .112, .048), "steel", .004)
    c.disk("Pneumatic brake gland", (-0.710, 4.050, 1.162), .016, .014, "brass", 18, (0, 0, 1))
    c.rod("Pneumatic brake lever", (-0.710, 4.050, 1.166), (-0.710, 4.018, 1.258), .0068, "steel", 12)
    c.knob_sculpted("Pneumatic brake grip", -0.710, 4.014, 1.265, .0110, .0110, .015, "red")

    # Emergency Flare Chute & Signal Cartridge Rack (Mid-Aft Port Console, Y = 3.74 .. 3.92)
    c.box("Emergency flare chute base", (-0.720, 3.830, 1.124), (.124, .148, .048), "frame", .005)
    c.disk("Flare chute tube", (-0.735, 3.845, 1.176), .026, .062, "steel", 18, (0, 0, 1))
    c.disk("Flare chute cap", (-0.735, 3.845, 1.210), .028, .010, "yellow", 18, (0, 0, 1))
    for k, cy_f in enumerate((3.778, 3.802, 3.826)):
        c.disk(f"Signal cartridge {k}", (-0.676, cy_f, 1.168), .010, .036,
               ("red", "green", "yellow")[k], 14, (0, 0, 1))

    # RAF Mk VIII/X Oxygen Regulator & Corrugated Rubber Hose (Aft Port Console, Y = 3.42 .. 3.68)
    c.box("Pilot oxygen regulator", (-0.725, 3.550, 1.148), (.132, .146, .080), "oxygen_blue", .008)
    c.disk("Pilot oxygen flow valve", (-0.654, 3.550, 1.148), .018, .012, "green", 18, (1, 0, 0))
    c.disk("Pilot oxygen gauge bezel", (-0.654, 3.595, 1.156), .016, .008, "steel", 18, (1, 0, 0))
    c.tube("Pilot corrugated oxygen hose", [
        (-0.725, 3.475, 1.142), (-0.750, 3.390, 1.122), (-0.768, 3.240, 1.125), (-0.770, 3.040, 1.145),
    ], .0095, "rubber", 4)
    c.box("Pilot oxygen hose clip", (-0.770, 3.040, 1.145), (.038, .048, .032), "frame", .003)

    # Riveted Hiduminium & Oxblood Leather Pilot Chart Pocket along Port Sidewall (Y = 3.92..4.16)
    ox_map = hull_outer_x(4.040, 1.160, hull_bvh, skin_bvh) - 0.068
    c.box("Port pilot chart pocket", (-ox_map, 4.040, 1.155), (.030, .200, .078), "alloy", .004)
    c.box("Port chart pocket flap", (-ox_map + 0.012, 4.040, 1.190), (.012, .186, .018), "leather", .003, smooth=True)

    # =========================================================================
    # 4. STARBOARD FLIGHT ENGINEER ELECTRICAL & FUEL-MANAGEMENT CONSOLE & WALL BOARD
    #    - Iconic Vertical/Angled Flight Engineer Fuel-Tank Cock & 24V Electrical Panel!
    #    - 6× Colour-Coded Fuel Tank Cocks (Port/Stbd Tanks 1, 2, 3) + Cross-Feed Cock
    #    - 24V Ammeter/Voltmeter Dials & Guarded 4×5 Electrical Circuit-Breaker Bank
    #    - Emergency Hydraulic Hand Pump
    # =========================================================================
    # Angled Starboard Flight Engineer Sidewall Board (Y = 3.44 .. 4.38, Z = 1.12 .. 1.38)
    ox_eng = min(hull_outer_x(3.90, 1.24, hull_bvh, skin_bvh) - 0.056, 0.770)
    c.box("Flight engineer vertical board", (ox_eng, 3.910, 1.242), (.026, .920, .240), "subpanel", .005)
    c.box("Flight engineer board frame", (ox_eng + 0.012, 3.910, 1.242), (.016, .940, .258), "frame", .004)
    c.placard_console("Engineer", 0.695, 4.355, 1.113, 0.044, 0.156, side=0)

    # 24V Electrical Ammeter & Voltmeter Dials mounted facing port (-X) on Flight Engineer wall board!
    for dy, tile_k, dname in (
        (4.260, "VoltsAmps", "Engineer voltmeter"),
        (4.140, "FuelQty", "Engineer fuel totaliser"),
        (4.020, "FlapInd", "Engineer hydraulic gauge"),
    ):
        c.disk(f"{dname} bezel", (ox_eng - 0.016, dy, 1.295), .036, .014, "black", 22, (1, 0, 0))
        c.face_side(f"{dname} dial", (ox_eng - 0.024, dy, 1.295), .031, tile_k, facing_x=-1.0)

    # 6× Iconic Lancaster Red/Yellow Fuel Tank Selector Cocks (Tanks 1-3 Port & Stbd + X-Feed)
    for idx_v, (vy, vz, vcol) in enumerate((
        (3.860, 1.295, "red"), (3.760, 1.295, "red"), (3.660, 1.295, "red"),
        (3.860, 1.200, "red"), (3.760, 1.200, "yellow"), (3.660, 1.200, "red"),
    ), start=1):
        c.disk(f"Fuel tank cock boss {idx_v}", (ox_eng - 0.018, vy, vz), .017, .012, "brass", 18, (1, 0, 0))
        c.box(f"Fuel tank cock handle {idx_v}", (ox_eng - 0.030, vy, vz), (.012, .048, .012), vcol, .003)
        c.disk(f"Fuel tank cock nut {idx_v}", (ox_eng - 0.038, vy, vz), .0055, .005, "steel", 12, (1, 0, 0))

    # Copper & yellow fuel-manifold plumbing pipes along Flight Engineer panel base
    for j, vx in enumerate((0.635, 0.620)):
        c.tube(f"Engineer fuel pipe {j}", [
            (vx, 3.360, 1.112), (vx, 3.720, 1.112), (vx, 4.080, 1.112), (vx, 4.420, 1.112),
        ], .0060, "copper" if j == 0 else "yellow", 3)

    # Guarded Electrical 4×5 Circuit-Breaker & Fuse Panel on Forward Starboard Console (Y = 4.02 .. 4.28)
    c.box("Engineer breaker chassis", (0.695, 4.150, 1.136), (.142, .230, .054), "frame", .008)
    c.box("Engineer breaker Bakelite", (0.695, 4.150, 1.165), (.130, .214, .008), "black", .002)
    for row_i, rx in enumerate((0.652, 0.680, 0.708, 0.736)):
        for col_i in range(5):
            by = 4.065 + col_i * 0.042
            c.disk("Breaker collar", (rx, by, 1.171), .0068, .005, "steel", 14, (0, 0, 1))
            c.disk("Breaker plunger", (rx, by, 1.177), .0046, .010, "black", 12, (0, 0, 1))
            c.disk("Breaker cap", (rx, by, 1.183), .0032, .003,
                   "red" if (row_i == 0 and col_i in (0, 3)) else "ink", 10, (0, 0, 1))
        c.tube("Breaker guard rail", [
            (rx - 0.010, 4.052, 1.168), (rx - 0.010, 4.056, 1.188),
            (rx - 0.010, 4.244, 1.188), (rx - 0.010, 4.248, 1.168),
        ], .0020, "steel", 2)

    # Starboard Emergency Hydraulic Hand Pump & Flight Engineer Oxygen Regulator (Y = 3.38 .. 3.92)
    c.box("Engineer hydraulic hand pump", (0.675, 3.820, 1.135), (.058, .124, .054), "alloy", .006)
    c.rod("Engineer hand pump handle", (0.675, 3.820, 1.160), (0.675, 3.778, 1.280), .0068, "steel", 14)
    c.knob_sculpted("Engineer hand pump grip", 0.675, 3.776, 1.288, .0112, .0112, .015, "yellow")

    c.box("Engineer oxygen regulator", (0.715, 3.500, 1.148), (.128, .136, .080), "oxygen_blue", .008)
    c.disk("Engineer oxygen valve", (0.646, 3.500, 1.148), .017, .012, "green", 16, (1, 0, 0))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: LancasterShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]
    rings = []
    for yf in (1.50, 2.25, 3.05, 3.85, 4.74):
        ox_hi = hull_outer_x(yf, 1.16, hull_bvh, skin_bvh) - 0.036
        ox_lo = hull_outer_x(yf, FLOOR_Z + 0.04, hull_bvh, skin_bvh) - 0.036
        rings.append([
            (ox_hi, yf, 1.16), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 1.16),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.76, 1.20), (0.76, 1.20), (0.76, 1.50), (-0.76, 1.50),
    ], PANEL_Y + 0.012, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.78, 1.20), (-0.78, FLOOR_Z), (0.78, FLOOR_Z), (0.78, 1.20),
        (0.56, 1.66), (-0.56, 1.66),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="lancaster_b1_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "lancaster_b1_cockpit_atlas.png")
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

        c = LancasterShowcaseCockpit(atlas_path, surface_maps)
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
        generate_lancaster_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/lancaster-b1/model/lancaster-b1_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/lancaster-b1/model/lancaster-b1_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
