"""Build the showcase Handley Page Halifax B Mk III flight-deck cockpit
(serial LV907, codes NP-F, No. 158 Squadron, RAF Bomber Command, RAF Lissett,
mid-1944; 4× Bristol Hercules XVI 14-cylinder sleeve-valve radial engines).

Fitted directly to `halifax-b3_lod0.glb` exterior BVHs (`ExteriorSkin`,
`ExteriorGlass`, `ExteriorFrame`) so the authentic single-pilot offset RAF
Bomber Command flight deck — raised port pilot seat (`X = -0.300 m`) with cast
Handley Page spectacle control column (`Stick`), Dunlop pneumatic brake lever
& twin RAF rudder pedals with heel trays/toe straps, starboard folding Flight
Engineer jump seat (`X = +0.300 m`, no duplicate yoke) & starboard vertical
electrical/fuel-management tank-cock panel, RAF Interior Grey-Green (BS 283)
sidewalls, ceiling liner & bulkheads, RAF Night matte-black crinkle instrument
panel & glare shield with shock-mounted RAF Standard 6-Pack blind-flying panel,
center & starboard 4×4 Bristol Hercules XVI radial engine gauge matrix (`#1`–`#4`
0–3500 RPM / `-4..+20` psi Boost / 0–300 °C CHT / 0–120 °C Oil Temp),
undercarriage & flap indicators, 3-axis trim pod, forward P.4/P.8 bowl magnetic
compass (heavy bomber: zero forward reflector gunsight), central Handley Page
4-Hercules throttle & constant-speed prop RPM quadrant with spherical RAF knobs,
4 red prop-feathering & 4 Graviner fire-extinguisher pushbuttons, hydraulic
undercarriage/flap selectors, bomb-jettison & master fuel cut-off controls,
large spoked 3-axis trim handwheels, port pilot console (R1155/T1154 radio &
intercom switchbox, RAF Mk VIII oxygen regulator & corrugated hose, Dunlop
pneumatic brake lever, emergency flare chute, DV clear-vision latch & chart
pocket), overhead eyebrow switch & warning-lamp panel (`De-Icer`, `Bomb Doors`,
8× Hercules magnetos, cooling-gill switches, wiper actuator), internal multi-pane
greenhouse bows/rails flush against `halifax-b3_lod0.glb`, and aft Navigator's
station framing strictly inside `s <= 4.60` (`Y >= 3.60`) — seals cleanly with
zero exterior skin penetration and zero floating parts while preserving every
live node and material contract expected by `FighterCockpit.cs` (`Fit.Halifax`).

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
# Authoritative Handley Page Halifax B Mk III Flight-Deck Coordinates (Blender)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG (COG_S = 8.20 m).
# Y(s) = 8.20 - s.
# Exterior flight-deck band: s = 3.08..4.65 -> Y = 5.120..3.550.
# 4 front windscreen panes: s = 3.10..3.64 -> Y = 5.100..4.560, Z = 0.812..1.344.
# 4 side greenhouse panes:  s = 3.56..4.48 -> Y = 4.640..3.720, Z = 0.795..1.251.
# Exterior roof crown above cabin: Z ~ 1.335..1.354 m.
# Astrodome strictly aft/above: s = 4.48..5.24 -> Y = 3.720..2.960, Z = 1.325..1.575.
# ---------------------------------------------------------------------------

COG_S = 8.20
PILOT_X = -0.300
ENGINEER_X = 0.300
PILOT_EYE = (-0.300, 4.300, 1.120)
FLOOR_Z = 0.440
PANEL_Y = 4.825
BLIND_Y = 4.805
FWD_FIREWALL_Y = 5.055
AFT_BULKHEAD_Y = 3.780


def _y(s: float) -> float:
    return COG_S - s


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Handley Page Halifax B Mk III 4× Bristol Hercules XVI Atlas
# Calibrated 1:1 to FighterCockpit.cs Fit.Halifax sweeps:
#   - ASI: RafSpeedMarks 40-480 mph (RafSpeedAngles)
#   - Climb: UsClimbMarks -6000..+6000 ft/min (ClimbAngles)
#   - Altimeter: Feet x100 / x1000
#   - 4× Bristol Hercules XVI RPM: 0-3500 RPM (-135..+135 deg)
#   - 4× Bristol Hercules XVI Boost: -4..+20 lb/sq.in. (-135..+135 deg)
#   - 4× Bristol Hercules XVI CHT: 0-300 C (-135..+135 deg)
#   - 4× Bristol Hercules XVI Oil Temp: 0-120 C (-135..+135 deg)
#   - Trim: -65..+65 deg
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "halifax-b3"
ART_PX = 512

RAF_SPEED_MARKS = (40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480)
RAF_SPEED_ANGLES = (-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150)
US_CLIMB_MARKS = ("6", "4", "2", "1", "0", "1", "2", "4", "6")
US_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# 30 dials + 6 etched RAF Air Ministry / Handley Page placards = 36 slots (exact 6×6 atlas!)
HALIFAX_DIALS: dict[str, tuple] = {
    "Airspeed": ("AIR SPEED", "M.P.H.", RAF_SPEED_MARKS, RAF_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("RATE OF CLIMB", "1000 FT/MIN", US_CLIMB_MARKS, US_CLIMB_ANGLES, 2),
    "Altitude": ("ALTIMETER", "FEET x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "x1000", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("DIR GYRO", "MK IA", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("TURN & SLIP", "6A/675", (), (), 1),
    # 4× Bristol Hercules XVI Tachometers (0-3500 RPM, -135..+135 deg)
    "Rpm1": ("ENG 1 RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
             tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "Rpm2": ("ENG 2 RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
             tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "Rpm3": ("ENG 3 RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
             tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "Rpm4": ("ENG 4 RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
             tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    # 4× Bristol Hercules XVI Boost Pressure (-4..+20 lb/sq.in., -135..+135 deg)
    "Boost1": ("BOOST 1", "LB/SQ.IN.", (-4, 0, "+4", "+8", "+12", "+16", "+20"),
               tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "Boost2": ("BOOST 2", "LB/SQ.IN.", (-4, 0, "+4", "+8", "+12", "+16", "+20"),
               tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "Boost3": ("BOOST 3", "LB/SQ.IN.", (-4, 0, "+4", "+8", "+12", "+16", "+20"),
               tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "Boost4": ("BOOST 4", "LB/SQ.IN.", (-4, 0, "+4", "+8", "+12", "+16", "+20"),
               tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    # 4× Bristol Hercules XVI Cylinder Head Temp (0-300 C air-cooled sleeve-valve radial, -135..+135 deg)
    "Coolant1": ("CYL HEAD 1", "°C", (0, 50, 100, 150, 200, 250, 300),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "Coolant2": ("CYL HEAD 2", "°C", (0, 50, 100, 150, 200, 250, 300),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "Coolant3": ("CYL HEAD 3", "°C", (0, 50, 100, 150, 200, 250, 300),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "Coolant4": ("CYL HEAD 4", "°C", (0, 50, 100, 150, 200, 250, 300),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    # 4× Bristol Hercules XVI Oil Temp (0-120 C, -135..+135 deg)
    "OilTemp1": ("OIL TEMP 1", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTemp2": ("OIL TEMP 2", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTemp3": ("OIL TEMP 3", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTemp4": ("OIL TEMP 4", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    # Systems, Flap/Hydraulic, 24V Electrical & 3-axis Trim
    # AP 1719C Fig. 1/Fig. 3: pilot oxygen/brake/temp/autopilot/DF/suction/beam/gear and engineer oil-pressure strip
    "OxygenFlow": ("OXYGEN FLOW", "FLOW", (), (), 1),
    "BrakePress": ("BRAKES & SUPPLY", "P.S.I.", (0, 250, 500, 750, 1000),
                   (-135, -67.5, 0, 67.5, 135), 5),
    "AirTemp": ("AIR TEMP", "°C", (-40, -20, 0, 20, 40),
                (-135, -67.5, 0, 67.5, 135), 5),
    "AutopilotPress": ("AUTO PILOT", "PRESS / TRIM", (-10, -5, 0, 5, 10),
                       (-135, -67.5, 0, 67.5, 135), 5),
    "OilPress": ("OIL PRESS", "P.S.I.", (0, 25, 50, 75, 100),
                 (-135, -67.5, 0, 67.5, 135), 5),
    "OilPressBar": ("OIL PRESSURE", "LB/SQ.IN.", (), (), 1),
    "DfIndicator": ("D.F. VISUAL", "L / R", (), (), 1),
    "Suction": ("SUCTION", "IN. HG", (0, 2, 4, 6, 8), (-135, -67.5, 0, 67.5, 135), 4),
    "BeamApproach": ("BEAM APP.", "D / M", (), (), 1),
    "UndercarriageDial": ("UNDERCARRIAGE", "UP / DN", (), (), 1),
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

# Bristol Hercules XVI limits: cruise 2400 RPM, max combat/takeoff 2900 RPM; boost +7..+9 cruise, +11.25 combat;
# sleeve-valve CHT 150-230 C normal, 230-265 C amber, 265-300 C red; oil 50-85 C normal, 95 C max.
_RPM_ARCS = [(19, 50, (58, 152, 68)), (50, 89, (218, 172, 42)), (89, 135, (202, 46, 36))]
_BOOST_ARCS = [(-45, 11, (58, 152, 68)), (11, 45, (218, 172, 42)), (45, 135, (202, 46, 36))]
_CHT_ARCS = [(0, 72, (58, 152, 68)), (72, 104, (218, 172, 42)), (104, 135, (202, 46, 36))]
_OIL_ARCS = [(-22, 56, (58, 152, 68)), (56, 79, (218, 172, 42)), (79, 135, (202, 46, 36))]

HALIFAX_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # Airspeed 40-480 mph: green 135-225 (-99..-31), yellow 225-300 (-31..+29), red 330-480 (+52..+150)
    "Airspeed": [(-99, -31, (58, 152, 68)), (-31, 29, (218, 172, 42)), (52, 150, (202, 46, 36))],
    "Rpm1": _RPM_ARCS, "Rpm2": _RPM_ARCS, "Rpm3": _RPM_ARCS, "Rpm4": _RPM_ARCS,
    "Boost1": _BOOST_ARCS, "Boost2": _BOOST_ARCS, "Boost3": _BOOST_ARCS, "Boost4": _BOOST_ARCS,
    "Coolant1": _CHT_ARCS, "Coolant2": _CHT_ARCS, "Coolant3": _CHT_ARCS, "Coolant4": _CHT_ARCS,
    "OilTemp1": _OIL_ARCS, "OilTemp2": _OIL_ARCS, "OilTemp3": _OIL_ARCS, "OilTemp4": _OIL_ARCS,
    "BrakePress": [(-18, 63, (58, 152, 68))],
    "AirTemp": [(-27, 27, (58, 152, 68))],
    "AutopilotPress": [(-18, 18, (58, 152, 68))],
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
    "Coolant1": "A.M. 6A/1388", "Coolant2": "A.M. 6A/1388", "Coolant3": "A.M. 6A/1388", "Coolant4": "A.M. 6A/1388",
    "OilTemp1": "A.M. 6A/1142", "OilTemp2": "A.M. 6A/1142", "OilTemp3": "A.M. 6A/1142", "OilTemp4": "A.M. 6A/1142",
    "FuelQty": "A.M. 6A/1271",
    "FlapInd": "A.M. 6A/1318",
    "VoltsAmps": "A.M. 5C/864",
}

# Authentic Handley Page Halifax B Mk III (LV907, NP-F, No. 158 Sqn RAF Lissett) etched placards
HALIFAX_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ('HANDLEY PAGE HALIFAX B.III · LV907 "NP-F"', "4× BRISTOL HERCULES XVI · 158 SQN RAF · VNE 330 MPH", 8.91, "dark"),
    "Quadrant": ("DE HAVILLAND CONSTANT SPEED AIRSCREWS", "HIGH REVS  ↑   ·   THROTTLES 1-4   ·   ↓  LOW REVS", 4.5, "dark"),
    "Undercarriage": ("UNDERCARRIAGE INDICATOR", "PORT  ·  UP / UNSAFE  ·  STBD", 4.6, "dark"),
    "Engineer": ("FLIGHT ENGINEER · HERCULES XVI", "CYL HEAD · OIL TEMP/PRESS · FUEL · GILLS", 3.8, "dark"),
    "Overhead": ("FEATHERING · RECOGNITION · LIGHTS", "OUTER P · INNER P · INNER S · OUTER S", 6.2, "dark"),
    "Radio": ("T.R.1196 · BEAM APPROACH · OXYGEN", "PILOT · F/ENG · NAV · BOMB · W/OP · TURRETS", 3.25, "dark"),
    "Fire": ("ENGINE FIRE EXTINGUISHERS", "F   ·   I   ·   R   ·   E", 4.5, "red"),
    "Emergency": ("EMERGENCY ESCAPE HATCH", "RELEASE  →  PULL HANDLE DOWN", 6.2, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(HALIFAX_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(HALIFAX_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_halifax_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Handley Page Halifax B Mk III 4× Hercules XVI dial & placard atlas."""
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

    for idx, (name, spec) in enumerate(HALIFAX_DIALS.items()):
        rng = random.Random(idx * 313 + 907)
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

        for a0, a1, col in HALIFAX_ARCS.get(name, ()):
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

        elif name == "OxygenFlow":
            draw.ellipse((c - 58, c - 52, c + 58, c + 64), fill=(20, 24, 20), outline=(84, 96, 86), width=5)
            draw.rectangle((c - 32, c - 14, c + 32, c + 28), fill=(194, 206, 184))
            draw.line((c - 72, c + 6, c - 58, c + 6), fill=muted, width=5)
            draw.line((c + 58, c + 6, c + 72, c + 6), fill=muted, width=5)

        elif name == "DfIndicator":
            draw.line((c - 150, c, c + 150, c), fill=muted, width=4)
            draw.line((c, c - 150, c, c + 150), fill=ink, width=8)
            draw.text((c - 140, c - 46), "L", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c + 140, c - 46), "R", font=fonts[30], fill=ink, anchor="mm")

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

        elif name == "OilPressBar":
            draw.rounded_rectangle((46, 70, 466, 442), radius=14, fill=(26, 28, 28), outline=muted, width=4)
            draw.text((c, 102), "OIL PRESSURE  LB/SQ.IN.", font=fonts[20], fill=ink, anchor="mm")
            for col_i, col_lbl in enumerate(("1", "2", "3", "4")):
                cx_b = 104 + col_i * 101
                draw.rectangle((cx_b - 24, 136, cx_b + 24, 388), fill=(18, 20, 20), outline=muted, width=2)
                for y_tk in range(150, 380, 36):
                    draw.line((cx_b - 18, y_tk, cx_b + 18, y_tk), fill=muted, width=2)
                draw.rectangle((cx_b - 20, 224, cx_b + 20, 240), fill=ink)
                draw.text((cx_b, 414), col_lbl, font=fonts[22], fill=ink, anchor="mm")

        elif name in {"FuelQty", "FlapInd", "VoltsAmps", "BrakePress", "AirTemp", "AutopilotPress", "OilPress", "Suction"}:
            ang_park = {"FuelQty": 74.0, "FlapInd": -118.0, "VoltsAmps": 68.0,
                        "BrakePress": 42.0, "AirTemp": 0.0, "AutopilotPress": 12.0,
                        "OilPress": 26.0, "Suction": -12.0}[name]
            px1, py1 = dial_pt(ang_park, 174)
            px0, py0 = dial_pt(ang_park + 180, 36)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 36, 36), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip


    for name, (l1, l2, aspect, style) in HALIFAX_PLACARDS.items():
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
    """Synthesize 7 seamless 512x512 procedural RAF Handley Page Halifax B Mk III PBR material sets:
    RAF Night matte black crinkle, RAF Interior Grey-Green (BS 283), Night greenhouse frame,
    Handley Page doped grey-silver interior primer, brushed Hiduminium alloy, dark oxblood pebbled leather,
    and ribbed vulcanized rubber."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19440158)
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

    # 1. RAF Night Matte Black Crinkle Instrument Shroud/Panel (#262829)
    crinkle_h = 0.56 * _tile_noise(168) + 0.32 * _tile_noise(96) + 0.18 * _tile_noise(32)
    crinkle_alb = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_alb[..., 0] = np.clip(38 + crinkle_h * 18, 22, 62)
    crinkle_alb[..., 1] = np.clip(40 + crinkle_h * 18, 24, 64)
    crinkle_alb[..., 2] = np.clip(41 + crinkle_h * 18, 25, 65)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(186 + crinkle_h * 26, 146, 234)
    crinkle_orm[..., 2] = 12

    # 2. RAF Interior Grey-Green (BS 283 — warm matte olive drab #4c5442)
    grain_x = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    gg_h = 0.28 * grain_x + 0.42 * _tile_noise(64) + 0.30 * _tile_noise(16)
    gg_alb = np.zeros((n, n, 3), dtype=np.uint8)
    gg_alb[..., 0] = np.clip(76 + gg_h * 18, 52, 104)
    gg_alb[..., 1] = np.clip(84 + gg_h * 20, 60, 114)
    gg_alb[..., 2] = np.clip(66 + gg_h * 16, 46, 94)
    gg_nrm = _height_to_normal(gg_h, 1.25)
    gg_orm = np.zeros((n, n, 3), dtype=np.uint8)
    gg_orm[..., 0] = 255
    gg_orm[..., 1] = np.clip(174 + gg_h * 24, 138, 214)
    gg_orm[..., 2] = 20

    # 3. RAF Night / Dark Anti-Glare Greenhouse Framing (#222424)
    frm_h = 0.25 * _tile_noise(96) + 0.45 * _tile_noise(28) + 0.30 * _tile_noise(12)
    frm_alb = np.zeros((n, n, 3), dtype=np.uint8)
    frm_alb[..., 0] = np.clip(34 + frm_h * 14, 20, 56)
    frm_alb[..., 1] = np.clip(36 + frm_h * 14, 22, 58)
    frm_alb[..., 2] = np.clip(36 + frm_h * 14, 22, 58)
    frm_nrm = _height_to_normal(frm_h, 1.2)
    frm_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frm_orm[..., 0] = 255
    frm_orm[..., 1] = np.clip(154 + frm_h * 24, 116, 196)
    frm_orm[..., 2] = 36

    # 4. Matte Dark Wartime Slate-Green Cockpit Floorboard Paint (replaces shiny silver metallic=0.41)
    pr_h = 0.35 * _tile_noise(72) + 0.40 * _tile_noise(24) + 0.25 * _tile_noise(10)
    pr_alb = np.zeros((n, n, 3), dtype=np.uint8)
    pr_alb[..., 0] = np.clip(52 + pr_h * 16, 34, 76)
    pr_alb[..., 1] = np.clip(56 + pr_h * 16, 38, 82)
    pr_alb[..., 2] = np.clip(50 + pr_h * 14, 34, 74)
    pr_nrm = _height_to_normal(pr_h, 1.3)
    pr_orm = np.zeros((n, n, 3), dtype=np.uint8)
    pr_orm[..., 0] = 255
    pr_orm[..., 1] = np.clip(176 + pr_h * 22, 140, 214)
    pr_orm[..., 2] = 20

    # 5. Brushed Hiduminium / Duralumin Alloy (HP yoke column, rudder pedals, quadrant gates)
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
# Exterior LOD0 BVH & Exact Halifax B.III 8-Pane Flight-Deck Greenhouse
# ---------------------------------------------------------------------------


def _extract_main_canopy(glass_obj: bpy.types.Object) -> dict:
    """Extract the connected 7-point flight-deck `CanopyGlass` manifold from halifax-b3_lod0.glb.

    Excludes Perspex nose (Y >= 7.53), astrodome (Y <= 3.72), Boulton Paul dorsal/tail turrets.
    """
    mw = glass_obj.matrix_world
    bm = bmesh.new()
    bm.from_mesh(glass_obj.data)
    bm.faces.ensure_lookup_table()

    fd_faces = []
    for f in bm.faces:
        c = sum((mw @ v.co for v in f.verts), Vector()) / len(f.verts)
        if 3.72 <= c.y <= 5.14 and c.z >= 0.78:
            if c.y <= 3.75 and c.z >= 1.31:
                continue
            fd_faces.append(f)

    def qkey(v: Vector) -> tuple[int, int, int]:
        return (int(round(v.x * 1000)), int(round(v.y * 1000)), int(round(v.z * 1000)))

    k_to_idx: dict[tuple[int, int, int], int] = {}
    verts: list[Vector] = []
    faces: list[tuple[int, ...]] = []
    for f in fd_faces:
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
        raise RuntimeError("No Halifax flight-deck CanopyGlass faces extracted!")
    return {"verts": verts, "faces": faces}


def _compute_inward_inset(verts: list[Vector], faces: list[tuple[int, ...]], offset_m: float = 0.0045) -> list[Vector]:
    """Compute smooth vertex normals from faces and offset vertices inward along -normal."""
    v_nrm = [Vector((0.0, 0.0, 0.0)) for _ in verts]
    for f in faces:
        p0, p1, p2 = verts[f[0]], verts[f[1]], verts[f[2]]
        fn = (p1 - p0).cross(p2 - p0)
        if fn.length > 1e-8:
            fn.normalize()
            ctr = sum((verts[i] for i in f), Vector((0, 0, 0))) / len(f)
            if fn.dot(Vector((ctr.x, 0.0, ctr.z - 0.72))) < 0.0:
                fn = -fn
            for i in f:
                v_nrm[i] += fn
    out = []
    for v, n in zip(verts, v_nrm):
        if n.length > 1e-6:
            n = n.normalized()
        else:
            n = (v - Vector((0.0, min(4.65, max(3.80, v.y)), 0.72))).normalized()
        out.append(v - n * offset_m)
    return out


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import halifax-b3_lod0.glb once to extract ExteriorSkin/Glass/Frame BVHs + watertight CanopyGlass."""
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

    main_canopy = _extract_main_canopy(glass_obj)

    return {
        "skin_bvh": bvh_for([skin_obj]),
        "glass_bvh": bvh_for([glass_obj]),
        "hull_bvh": bvh_for([skin_obj, glass_obj]),
        "full_bvh": bvh_for([skin_obj, glass_obj, frame_obj]),
        "main_canopy": main_canopy,
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree, skin_bvh: BVHTree | None = None) -> float:
    """Measure exact outermost safe interior half-width inside Halifax B.III hull at (y, z)."""
    y_q = max(3.68, min(5.11, y))
    res = 0.78
    hit2, _, _, _ = hull_bvh.ray_cast(Vector((1.25, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.23)
    if hit2 is not None and 0.04 < abs(hit2.x) < 1.15:
        res = abs(hit2.x)
    else:
        hit, _, _, _ = hull_bvh.ray_cast(Vector((0.01, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.25)
        if hit is not None and 0.04 < abs(hit.x) < 1.15:
            res = abs(hit.x)
    if skin_bvh is not None and z < 0.84:
        hs, _, _, _ = skin_bvh.ray_cast(Vector((1.25, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.23)
        if hs is not None and 0.04 < abs(hs.x) < 1.15:
            res = min(res, abs(hs.x))
    return res


def hull_top_z(x: float, y: float, hull_bvh: BVHTree, skin_bvh: BVHTree | None = None) -> float:
    """Measure exact exterior roof/windscreen top Z at (x, y) (excluding astrodome above cabin roof)."""
    y_q = max(3.68, min(5.11, y))
    if skin_bvh is not None and y_q <= 3.74:
        hs, _, _, _ = skin_bvh.ray_cast(Vector((x, y_q, 2.00)), Vector((0.0, 0.0, -1.0)), 1.80)
        if hs is not None and hs.z > 0.60:
            return float(hs.z)
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 2.00)), Vector((0.0, 0.0, -1.0)), 1.80)
    if hit is not None and hit.z > 0.60:
        return min(float(hit.z), 1.42)
    return 1.38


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
    tz = hull_top_z(x, y, hull_bvh, skin_bvh)
    if z > tz - margin:
        z = tz - margin
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Handley Page Halifax B Mk III Cockpit Builder Context
# ---------------------------------------------------------------------------


class HalifaxShowcaseCockpit:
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
        panel_mat = image_material("HalifaxPanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("HalifaxBlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        subpanel_mat = image_material("HalifaxSubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        green_mat = image_material("HalifaxGreyGreenTub", green_alb, green_nrm, uv_scale=2.4, orm_path=green_orm)
        frame_mat = image_material("HalifaxNightFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        primer_mat = image_material("HalifaxInteriorPrimer", primer_alb, primer_nrm, uv_scale=2.8, orm_path=primer_orm)
        alloy_mat = image_material("HalifaxHiduminium", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm)
        leather_mat = image_material("HalifaxLeather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("HalifaxRubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "subpanel": subpanel_mat,
            "paint": green_mat,
            "frame": frame_mat,
            "flange": material("HalifaxFrameFlange", (.048, .056, .048), .44, .24),
            "primer": primer_mat,
            "alloy": alloy_mat,
            "steel": material("HalifaxGunmetalSteel", (.24, .25, .25), .34, .82),
            "armour_steel": material("HalifaxArmourSteel", (.14, .16, .15), .48, .66),
            "fastener": material("HalifaxFasteners", (.34, .35, .34), .36, .74),
            "black": material("HalifaxBakelite", (.020, .020, .021), .36, .03),
            "doorway": material("HalifaxFuselageDark", (.012, .013, .012), .88, .02),
            "curtain": material("HalifaxBlackoutCloth", (.018, .019, .020), .92, .0, double_sided=True),
            "wood": material("HalifaxNavMahogany", (.22, .12, .062), .58, .02),
            "chart": material("HalifaxMapSheet", (.74, .70, .58), .82, .0),
            "brass": material("HalifaxBrass", (.48, .32, .088), .34, .84),
            "copper": material("HalifaxCopper", (.46, .20, .092), .38, .80),
            "oxide": material("HalifaxOxideFlange", (.160, .066, .044), .54, .20),
            "red": material("HalifaxRed", (.38, .042, .030), .44, .05),
            "amber": material("HalifaxAmberLamp", (.56, .34, .060), .34, .04),
            "yellow": material("HalifaxYellow", (.48, .36, .080), .48, .02),
            "green": material("HalifaxGreenLamp", (.065, .210, .080), .32, .04),
            "blue": material("HalifaxBlue", (.080, .160, .280), .46, .06),
            "oxygen_blue": material("HalifaxOxygenSlate", (.044, .078, .112), .44, .20),
            "leather": leather_mat,
            "webbing": material("HalifaxSuttonWebbing", (.34, .31, .21), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("HalifaxNeedle", (.88, .86, .66), .48, .04),
            "armour_edge": material("HalifaxArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("HalifaxDialAtlas", atlas_path, roughness=.64, metallic=.04),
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
        spec = HALIFAX_PLACARDS.get(slot_key)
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

    def instrument_side(
        self,
        name: str,
        x: float,
        y: float,
        z: float,
        r: float,
        action: str | None = None,
        tile: str | None = None,
        flange_mat: str = "frame",
        facing_x: float = -1.0,
    ):
        """Gauge mounted on a vertical -X/+X sidewall board (Flight Engineer's station)."""
        tile_key = tile or name
        sgn = -1.0 if facing_x < 0.0 else 1.0
        rot_z = -math.pi * 0.5 if sgn < 0.0 else math.pi * 0.5
        self.box(f"{name} flange", (x - sgn * .003, y, z), (.010, r * 2.08, r * 2.08),
                 flange_mat, min(.006, r * .16))
        profile = [
            (1.11, .004), (1.11, -.005), (1.07, -.0095), (1.03, -.013),
            (0.99, -.014), (.91, -.0095), (.87, -.003),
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
        bez.location = (x, y, z)
        bez.rotation_euler = (0.0, 0.0, rot_z)
        bez.data.materials.append(self.mat["steel"])
        for poly in list(bez.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1
        self.face_side(f"{name} dial", (x + sgn * .004, y, z), .94 * r, tile_key, facing_x=sgn)
        glass_obj = self.card(
            f"{name} glass",
            [(0.0, sgn * .89 * r * math.cos(math.tau * i / 36), .89 * r * math.sin(math.tau * i / 36))
             for i in range(36)],
            [tuple(range(36))],
            "glass",
            facing="eye",
            kind="card",
        )
        glass_obj.location = (x + sgn * .015, y, z)
        self.covers.append(glass_obj)
        if action:
            ndl = self.needle("Needle" + name, (x + sgn * .010, y, z), .88 * r)
            ndl.rotation_euler = (0.0, 0.0, rot_z)
            self.disk("Pointer boss", (x + sgn * .012, y, z), .0030, .0022, "black", 12, (1, 0, 0))

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "HalifaxDialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "HalifaxDialAtlas") -> None:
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
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "QuarterPanes", "ArmourEdge", "ReflectorPane")):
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
        print(f"Handley Page Halifax B.III cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# RAF Interior Grey-Green (BS 283) Halifax Flight-Deck Tub, Overhead Roof
# Liner, Single-Pilot Armoured Seat, Folding Engineer Jump Seat, Cast Handley
# Page Spectacle Control Column (`Stick`), Twin RAF Rudder Pedals, & Aft
# Navigator's Station Bulkhead (strictly s <= 4.60 / Y >= 3.60)
# ---------------------------------------------------------------------------


def build_cabin(c: HalifaxShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # 1. Matte Watertight RAF Interior Grey-Green (BS 283) flight-deck tub (Y = 3.780 .. 5.050)
    ys = [AFT_BULKHEAD_Y + i * (FWD_FIREWALL_Y - 0.005 - AFT_BULKHEAD_Y) / 24 for i in range(25)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        # Side greenhouse lower sill sits at Z = 0.825..0.845; raise tub rim to Z = 0.848 tucked behind sill rail!
        z_hi = 0.848 if y < 4.80 else min(0.878, 0.848 + (y - 4.80) * 0.14)
        z_levels = [
            FLOOR_Z - 0.016,
            FLOOR_Z + 0.070,
            0.600,
            0.705,
            z_hi,
        ]
        pts = [(0.0, y, FLOOR_Z - 0.020)]
        for idx_z, z in enumerate(z_levels):
            inset = 0.020 if idx_z == len(z_levels) - 1 else 0.032
            ox = min(
                hull_outer_x(y, min(0.820, z), hull_bvh, skin_bvh),
                hull_outer_x(y, min(0.820, z + 0.020), hull_bvh, skin_bvh),
            )
            x_lim = max(0.50, min(0.735 if y >= 4.84 else 0.840, ox - inset))
            pts.append(_clamp_inside_hull(x_lim, y, z, hull_bvh, skin_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Flight deck cockpit tub shell", rings, "paint", thickness=0.006, smooth=False)

    # 2. Forward Nose Firewall Bulkhead (Y = 5.040) sealing step-down to Navigator & Bomb-Aimer nose bay
    fwd_y = FWD_FIREWALL_Y - 0.015
    z_f2 = min(0.955, hull_top_z(0.0, fwd_y, hull_bvh, skin_bvh) - 0.045)
    ox_f0 = hull_outer_x(fwd_y, FLOOR_Z, hull_bvh, skin_bvh) - 0.044
    ox_f1 = hull_outer_x(fwd_y, 0.720, hull_bvh, skin_bvh) - 0.044
    ox_f2 = hull_outer_x(fwd_y, z_f2, hull_bvh, skin_bvh) - 0.052
    c.plate("Forward nose firewall bulkhead", [
        (-ox_f0, FLOOR_Z - 0.010), (ox_f0, FLOOR_Z - 0.010),
        (ox_f1, 0.720), (ox_f2, z_f2),
        (-ox_f2, z_f2), (-ox_f1, 0.720),
    ], fwd_y, .016, "primer", .003)

    # Dark lower pedal kickboards + Starboard forward nose crawlway shroud (closes under-panel void!)
    c.box("Port pedal kickboard wall", (-0.380, fwd_y - 0.012, 0.600), (.560, .014, .320), "frame", .004)
    c.box("Port knee canvas apron", (-0.340, 4.825, 0.650), (.380, .014, .160), "frame", .004)
    c.box("Bomb-aimer crawlway hatch frame", (0.310, fwd_y - 0.008, FLOOR_Z + 0.165), (.360, .024, .320), "frame", .004)
    c.box("Bomb-aimer crawlway dark recess", (0.310, fwd_y - 0.016, FLOOR_Z + 0.165), (.310, .020, .270), "doorway", .002)

    # 3. Aft Navigator / Wireless Companionway Bulkhead & Blackout Curtain Frame (Y = AFT_BULKHEAD_Y = 3.780)
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.010, 0.62, 0.80, 0.98, 1.14, 1.23, 1.285)
    aft_sb = []
    for z in aft_zs:
        ox = min(
            hull_outer_x(y_aft, z, hull_bvh, skin_bvh),
            hull_outer_x(y_aft + 0.024, z, hull_bvh, skin_bvh),
        ) - 0.044
        tz_c = min(
            hull_top_z(max(0.16, ox), y_aft, hull_bvh, skin_bvh),
            hull_top_z(max(0.16, ox), y_aft + 0.024, hull_bvh, skin_bvh),
        ) - 0.030
        if z <= tz_c:
            aft_sb.append((max(0.20, ox), z))
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft navigator bulkhead", lip_aft, y_aft, .022, "paint", .004)

    # Companionway doorway recess & pleated matte-black RAF blackout curtain panels
    c.box("Aft companionway doorway frame", (0.0, y_aft + .026, 0.860), (.420, .024, .760), "primer", .005)
    c.box("Aft companionway dark recess", (0.0, y_aft + .035, 0.860), (.360, .010, .710), "doorway", .002)
    c.rod("Blackout curtain rail", (-0.310, y_aft + .054, 1.245), (0.310, y_aft + .054, 1.245), .0075, "brass", 12)
    for side, sfx in ((-1, "L"), (1, "R")):
        c.rod(f"Blackout curtain bracket {sfx}", (side * 0.300, y_aft + .018, 1.245),
              (side * 0.300, y_aft + .056, 1.245), .0065, "brass", 10)
        curt_rings = []
        for kz in range(7):
            zz = 0.480 + kz * (1.235 - 0.480) / 6.0
            row = []
            for kx in range(9):
                u = kx / 8.0
                x_base = side * (0.115 + u * 0.195)
                pleat_y = y_aft + 0.054 + 0.015 * math.sin(u * math.pi * 5.0)
                row.append((x_base, pleat_y, zz))
            curt_rings.append(row if side > 0 else list(reversed(row)))
        c.skin(f"Aft blackout curtain {sfx}", curt_rings, "curtain", thickness=0.005, smooth=True)
        c.box(f"Blackout curtain tieback {sfx}", (side * 0.215, y_aft + .062, 0.820), (.145, .024, .026), "webbing", .003)

    # Vertical Handley Page structural bulkhead stiffeners
    for bx in (-0.60, -0.40, 0.40, 0.60):
        z_max_s = min(1.25, hull_top_z(bx, y_aft + 0.03, hull_bvh, skin_bvh) - 0.055)
        h_s = max(0.24, z_max_s - (FLOOR_Z + 0.02))
        zc_s = FLOOR_Z + 0.02 + 0.5 * h_s
        ox_top = hull_outer_x(y_aft + 0.03, z_max_s, hull_bvh, skin_bvh) - 0.042
        if abs(bx) + 0.014 < ox_top:
            c.box("Aft bulkhead stiffener", (bx, y_aft + .026, zc_s), (.020, .016, h_s), "primer", .002)

    # 5. Forward Night Matte-Black Anti-Glare Coaming Deck (Y = PANEL_Y - 0.004 .. 5.075)
    cowl_ys = [PANEL_Y - 0.004, 4.895, 4.960, 5.025, 5.075]
    cowl_rings = []
    n_cx = 17
    for cy in cowl_ys:
        t = (cy - (PANEL_Y - 0.004)) / (5.075 - (PANEL_Y - 0.004))
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            z_brow = 1.032 - 0.090 * (u * u)
            z_foot = 1.032 - 0.195 * (u * u)
            z_target = z_brow * (1.0 - t) + z_foot * t
            ox_c = hull_outer_x(cy, min(z_target, 0.96), hull_bvh, skin_bvh) - 0.038
            x = u * min(0.610 if t < 0.5 else 0.650, ox_c)
            tz = hull_top_z(x, cy, hull_bvh, skin_bvh)
            z_p = min(z_target, tz - 0.022)
            row.append(_clamp_inside_hull(x, cy, z_p, hull_bvh, skin_bvh, margin=0.030))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)

    # 6. Structural Handley Page Ring Formers, Sidewall Longerons, Rivets & Conduits (Y = 3.82..4.98)
    for side in (-1, 1):
        for yf in (3.86, 4.18, 4.50, 4.82):
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.56, 0.68, 0.80):
                ox = min(
                    hull_outer_x(yf, z, hull_bvh, skin_bvh),
                    hull_outer_x(yf, min(0.81, z + 0.02), hull_bvh, skin_bvh),
                )
                rib_pts.append(_clamp_inside_hull(side * max(0.58, min(0.66 if yf >= 4.80 else 0.84, ox - 0.044)), yf, z, hull_bvh, skin_bvh, margin=0.042))
            c.tube("Fuselage ring former", rib_pts, .0085, "primer", 3)
            for px, _, pz in rib_pts[1:]:
                c.rivet("Former rivet", (px - side * .008, yf, pz), (-side, 0, .12), .0024, "fastener")

        for z_str in (0.790, 0.665, 0.540):
            str_pts = []
            for yf in (3.82, 4.10, 4.40, 4.70, 4.94):
                ox = min(
                    hull_outer_x(yf, z_str, hull_bvh, skin_bvh),
                    hull_outer_x(yf, min(0.81, z_str + 0.02), hull_bvh, skin_bvh),
                )
                str_pts.append(_clamp_inside_hull(side * max(0.56, min(0.65 if yf >= 4.84 else 0.84, ox - 0.038)), yf, z_str, hull_bvh, skin_bvh, margin=0.036))
            c.tube("Fuselage sidewall longeron", str_pts, .0062, "frame", 3)

        # Hydraulic, pneumatic brake & oxygen conduit runs along lower sidewall + clamp saddles
        for j, mkey in enumerate(("rubber", "copper", "oxygen_blue" if side < 0 else "yellow")):
            pts = []
            zc = 0.495 + j * 0.019
            for yf in (3.82, 4.12, 4.42, 4.72, 4.96):
                ox = min(
                    hull_outer_x(yf, zc, hull_bvh, skin_bvh),
                    hull_outer_x(yf, zc + 0.020, hull_bvh, skin_bvh),
                )
                pts.append(_clamp_inside_hull(side * (ox - 0.038), yf, zc, hull_bvh, skin_bvh, margin=0.036))
            c.tube("Sidewall hydraulic conduit", pts, .0046, mkey, 2)
        for yf in (3.96, 4.34, 4.72):
            ox = hull_outer_x(yf, 0.514, hull_bvh, skin_bvh)
            c.box("Conduit clamp saddle", (side * (ox - 0.038), yf, 0.514), (.024, .016, .062), "steel", .002)

    # 7. Stiffened Handley Page Floorboards, Channels & Ribbed Vulcanized Rubber Anti-Slip Mats
    floor_rings = []
    n_fy, n_fx = 16, 15
    for iy in range(n_fy):
        yf = AFT_BULKHEAD_Y + 0.01 + (FWD_FIREWALL_Y - 0.02 - AFT_BULKHEAD_Y) * iy / (n_fy - 1)
        ox = hull_outer_x(yf, FLOOR_Z, hull_bvh, skin_bvh)
        w = max(0.68, ox - 0.036)
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.004 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("Halifax flight deck floor pan", floor_rings, "primer", thickness=0.014, smooth=False)
    for x_rib in (-0.60, -0.38, -0.16, 0.16, 0.38, 0.60):
        c.box("Floor stiffener channel", (x_rib, 4.415, FLOOR_Z + .006), (.020, 1.24, .014), "frame", 0.0)

    # Ribbed Rubber Walkways & Pilot Heel Mat (under Port Pilot pedals ONLY!)
    c.box("Center aisle rubber mat", (0.0, 4.24, FLOOR_Z + .010), (.280, .860, .008), "rubber", .002)
    c.box("Pilot rubber heel mat", (PILOT_X, 4.74, FLOOR_Z + .011), (.350, .440, .008), "rubber", .002)
    for j in range(10):
        c.box("Pilot heel mat rib", (PILOT_X, 4.54 + j * .038, FLOOR_Z + .017),
              (.320, .010, .005), "rubber", .0015)

    # Raised Port Pilot Seat Plinth
    c.box("Pilot raised seat plinth", (PILOT_X, 4.18, FLOOR_Z + 0.036), (.420, .440, .068), "paint", .008)
    c.box("Pilot plinth tread lip", (PILOT_X, 4.40, FLOOR_Z + 0.070), (.400, .020, .009), "alloy", .002)

    # 8. Armoured Raised Port Pilot Seat (Y = 4.18 -> headrest at Y = 4.03, 270 mm aft of PILOT_EYE Y = 4.30!)
    _build_halifax_pilot_seat(c, PILOT_X, 4.180, FLOOR_Z + 0.068, 0.380, 0.460)

    # 9. Starboard Folding Flight Engineer Jump Seat (X = +0.300, Y = 4.02, compact & lower — NO yoke!)
    _build_engineer_jump_seat(c, ENGINEER_X, 4.020, FLOOR_Z)

    # 10. Twin Cast RAF Rudder Pedals with Heel Trays & Toe Straps (PORT PILOT ONLY!)
    _build_raf_rudder_pedals(c, PILOT_X, 4.915, FLOOR_Z)

    # 11. Iconic Cast Handley Page Single-Pilot Spectacle Control Column (`ControlColumn`) (PORT PILOT ONLY!)
    _build_handley_page_spectacle_column(c, PILOT_X, 4.560, FLOOR_Z)


def _build_halifax_pilot_seat(
    c: HalifaxShowcaseCockpit,
    x: float,
    y: float,
    base_z: float,
    width: float,
    back_height: float,
) -> None:
    """Raised RAF Bomber Command armoured pilot seat with oxblood leather pads & Sutton harness."""
    for s in (-1, 1):
        xx = x + s * width * 0.31
        c.box("Pilot seat rail", (xx, y, base_z + 0.014), (.030, .38, .026), "steel", .004)
        c.box("Pilot seat pedestal", (xx, y - 0.022, base_z + 0.056), (.038, .22, .080), "frame", .006)
    c.box("Pilot seat pan", (x, y, base_z + 0.104), (width, .320, .042), "paint", .012)
    c.box("Pilot seat cushion", (x, y + 0.010, base_z + 0.134), (width * 0.88, .275, .036),
          "leather", .014, smooth=True)
    for s in (-1, 1):
        c.box("Pilot seat bolster", (x + s * width * 0.44, y - 0.005, base_z + 0.150),
              (.030, .280, .074), "frame", .009)
        c.box("Pilot seat armrest", (x + s * width * 0.45, y - 0.005, base_z + 0.258),
              (.044, .225, .032), "leather", .010, smooth=True)
        c.box("Pilot armrest bracket", (x + s * width * 0.44, y - 0.005, base_z + 0.204),
              (.030, .205, .118), "frame", .004)
    # RAF Bomber Command 8 mm steel flak-armour seatback & headplate
    c.box("Pilot armoured seatback", (x, y - 0.150, base_z + 0.124 + back_height * 0.5),
          (width + 0.020, .020, back_height + 0.038), "armour_steel", .007, (0.10, 0, 0))
    c.box("Pilot seat frame back", (x, y - 0.134, base_z + 0.122 + back_height * 0.5),
          (width, .026, back_height), "paint", .010, (0.10, 0, 0))
    c.box("Pilot seat back pad", (x, y - 0.112, base_z + 0.130 + back_height * 0.5),
          (width * 0.86, .036, back_height * 0.86), "leather", .014, (0.10, 0, 0), smooth=True)
    c.box("Pilot headrest armour", (x, y - 0.156, base_z + 0.148 + back_height),
          (.205, .016, .112), "armour_steel", .005)
    c.box("Pilot seat headrest", (x, y - 0.136, base_z + 0.148 + back_height),
          (.172, .042, .094), "leather", .016, smooth=True)
    for s in (-1, 1):
        c.rod("Pilot headrest post", (x + s * 0.052, y - 0.148, base_z + 0.104 + back_height),
              (x + s * 0.052, y - 0.144, base_z + 0.154 + back_height), .0075, "steel", 10)
    # 4-point RAF Sutton buff webbing harness + circular brass quick-release box
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin("Pilot shoulder harness", [[(u - .019, yy, zz), (u + .019, yy, zz)] for yy, zz in (
            (y - 0.144, base_z + 0.120 + back_height),
            (y - 0.104, base_z + 0.116 + back_height),
            (y - 0.094, base_z + 0.114 + back_height * 0.68),
            (y - 0.084, base_z + 0.112 + back_height * 0.36),
            (y + 0.030, base_z + 0.156),
            (y + 0.092, base_z + 0.156),
        )], "webbing", .003)
        c.box("Pilot harness adjuster", (u, y - 0.086, base_z + 0.112 + back_height * 0.36),
              (.040, .028, .022), "brass", 0.0)
    c.skin("Pilot lap harness", [[(xx, y - 0.012, zz), (xx, y + 0.024, zz)] for xx, zz in (
        (x - width * 0.46, base_z + 0.112),
        (x - width * 0.38, base_z + 0.154),
        (x + width * 0.38, base_z + 0.154),
        (x + width * 0.46, base_z + 0.112),
    )], "webbing", .003)
    c.disk("Pilot Sutton buckle", (x, y + 0.010, base_z + 0.158), .026, .014, "brass", 20, (0, 0, 1))


def _build_engineer_jump_seat(c: HalifaxShowcaseCockpit, x: float, y: float, floor: float) -> None:
    """Compact starboard Flight Engineer folding jump seat (slightly aft & lower, NO control yoke)."""
    for s in (-1, 1):
        xx = x + s * 0.132
        c.rod("Engineer seat leg fwd", (xx, y + 0.100, floor + 0.008), (xx, y + 0.100, floor + 0.155), .0095, "steel", 12)
        c.rod("Engineer seat leg aft", (xx, y - 0.110, floor + 0.008), (xx, y - 0.110, floor + 0.155), .0095, "steel", 12)
        c.rod("Engineer seat brace", (xx, y - 0.110, floor + 0.036), (xx, y + 0.100, floor + 0.138), .0065, "steel", 10)
        c.disk("Engineer seat foot", (xx, y + 0.100, floor + 0.010), .016, .010, "frame", 12, (0, 0, 1))
        c.disk("Engineer seat foot aft", (xx, y - 0.110, floor + 0.010), .016, .010, "frame", 12, (0, 0, 1))
    c.box("Engineer jump seat pan", (x, y, floor + 0.162), (.330, .285, .030), "paint", .009)
    c.box("Engineer jump seat cushion", (x, y + 0.006, floor + 0.186), (.295, .252, .030),
          "leather", .011, smooth=True)
    for s in (-1, 1):
        c.rod("Engineer backrest tube", (x + s * 0.128, y - 0.132, floor + 0.160),
              (x + s * 0.128, y - 0.160, floor + 0.500), .0088, "steel", 12)
    c.box("Engineer backrest pad", (x, y - 0.140, floor + 0.375), (.285, .038, .215),
          "leather", .012, (0.08, 0, 0), smooth=True)


def _build_raf_rudder_pedals(c: HalifaxShowcaseCockpit, sx: float, py: float, floor: float) -> None:
    """Twin cast Hiduminium RAF Rudder Pedals with heel trays & toe straps (animated RudderPedalLeft/Right)."""
    c.rod("Rudder torque crossbar", (sx - 0.180, py + 0.070, floor + 0.020),
          (sx + 0.180, py + 0.070, floor + 0.020), .011, "steel", 14)
    for s, slbl, node_name in ((-1, "L", "RudderPedalLeft"), (1, "R", "RudderPedalRight")):
        px = sx + s * 0.118
        c.box(f"Rudder pillow block {slbl}", (sx + s * 0.172, py + 0.070, floor + 0.020),
              (.024, .038, .032), "frame", .003)
        p_before = len(c.group.objects)
        c.rod(f"Rudder pedal arm {slbl}", (px, py + 0.070, floor + 0.020),
              (px, py, floor + 0.150), .010, "steel", 14)
        c.rod(f"Rudder return link {slbl}", (px + s * 0.022, py + 0.070, floor + 0.020),
              (px + s * 0.022, py + 0.008, floor + 0.138), .0060, "brass", 10)
        c.plate(f"Rudder pedal plate {slbl}", [
            (px - 0.048, floor + 0.102), (px + 0.048, floor + 0.102),
            (px + 0.052, floor + 0.146), (px + 0.040, floor + 0.228),
            (px - 0.040, floor + 0.228), (px - 0.052, floor + 0.146),
        ], py, .015, "alloy", .004)
        c.box(f"Rudder heel tray {slbl}", (px, py - 0.042, floor + 0.102), (.098, .088, .013), "alloy", .003)
        for i in range(5):
            c.box(f"Rudder pedal rib {slbl}", (px, py - 0.004, floor + 0.120 + i * .022),
                  (.074, .011, .0045), "frame", .0015)
        strap_pts = [
            (px - 0.044, py - 0.004, floor + 0.178),
            (px - 0.032, py - 0.036, floor + 0.186),
            (px, py - 0.048, floor + 0.190),
            (px + 0.032, py - 0.036, floor + 0.186),
            (px + 0.044, py - 0.004, floor + 0.178),
        ]
        c.tube(f"Rudder toe strap {slbl}", strap_pts, .0050, "webbing", 2)
        c.animated_specs.append((node_name, list(c.group.objects)[p_before:], (px, py + 0.070, floor + 0.020), None))


def _build_handley_page_spectacle_column(c: HalifaxShowcaseCockpit, yx: float, yy: float, floor: float) -> None:
    """Slim cast Handley Page Halifax single-pilot wide flat-oval Spectacle Control Column (`ControlColumn`)."""
    c.box("HP column floor gimbal", (yx, yy, floor + 0.048), (.124, .124, .072), "frame", .009)
    c.disk("HP column boot collar", (yx, yy, floor + 0.086), .048, .012, "steel", 22, (0, 0, 1))
    n_rad, n_rings = 22, 13
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = floor + 0.088 + 0.082 * t
        r = (0.040 - 0.014 * t) + 0.0045 * math.sin(t * math.pi * 6.0)
        boot_rings.append([(yx + r * math.cos(math.tau * j / n_rad),
                            yy + r * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.mesh(
        "HP column rubber gaiter",
        [p for ring in boot_rings for p in ring],
        [(i * n_rad + j, i * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + j)
         for i in range(n_rings - 1) for j in range(n_rad)],
        "rubber",
        smooth=True,
    )

    col_before = len(c.group.objects)
    top_y = yy - 0.082
    top_z = floor + 0.410
    c.tube("HP column shaft", [
        (yx, yy, floor + 0.092),
        (yx, yy - 0.020, floor + 0.198),
        (yx, yy - 0.050, floor + 0.302),
        (yx, top_y, top_z),
    ], .017, "frame", 3)
    c.disk("HP column boss", (yx, top_y - 0.006, top_z), .026, .034, "frame", 24, (0, 1, 0))
    c.disk("HP medallion cap", (yx, top_y - 0.024, top_z), .019, .007, "brass", 22, (0, 1, 0))
    c.disk("HP medallion rim", (yx, top_y - 0.027, top_z), .011, .005, "black", 18, (0, 1, 0))

    # Wide flat-oval Handley Page spectacle horn wheel (AP 1719C Fig. 2 #35 & photo AWM_P01523.011)
    wy = top_y - 0.018
    horn_pts = []
    for k in range(25):
        ang = math.radians(-168.0 + 156.0 * k / 24.0)
        hx = yx + 0.148 * math.cos(ang)
        hz = top_z + 0.042 + 0.072 * math.sin(ang)
        horn_pts.append((hx, wy, hz))
    c.tube("HP spectacle wheel rim", horn_pts, .0115, "black", 4)
    for side in (-1, 1):
        c.rod("HP wheel spoke", (yx + side * 0.020, wy + 0.005, top_z - 0.004),
              (yx + side * 0.104, wy, top_z - 0.022), .0090, "steel", 14)
        grip_pts = [
            (yx + side * 0.142, wy, top_z + 0.002),
            (yx + side * 0.148, wy, top_z + 0.036),
            (yx + side * 0.142, wy, top_z + 0.068),
            (yx + side * 0.128, wy, top_z + 0.088),
        ]
        c.tube(f"HP spectacle grip {'R' if side > 0 else 'L'}", grip_pts, .0142, "rubber", 4)
        c.disk(f"HP grip cap {'R' if side > 0 else 'L'}",
               (yx + side * 0.128, wy, top_z + 0.094), .0130, .008, "black", 16, (0, 0, 1))
    # RAF Dunlop pneumatic wheel-brake squeeze lever (#35) + PTT button (#36)
    c.box("Dunlop brake pivot bracket", (yx + 0.028, wy - 0.004, top_z - 0.022), (.020, .018, .018), "steel", .003)
    c.tube("Dunlop pneumatic brake lever", [
        (yx + 0.028, wy - 0.006, top_z - 0.022),
        (yx + 0.058, wy - 0.014, top_z - 0.042),
        (yx + 0.092, wy - 0.016, top_z - 0.052),
    ], .0052, "alloy", 3)
    c.disk("HP PTT switch", (yx - 0.130, wy - 0.012, top_z + 0.072), .0060, .008, "brass", 12, (0, 1, 0))
    c.animated_specs.append(("ControlColumn", list(c.group.objects)[col_before:], (yx, yy, floor + 0.048), None))
    c.tube("Dunlop brake Bowden cable", [
        (yx + 0.020, top_y + 0.008, top_z - 0.024),
        (yx + 0.020, yy - 0.030, floor + 0.240),
        (yx + 0.020, yy + 0.006, floor + 0.095),
    ], .0040, "rubber", 3)


# ---------------------------------------------------------------------------
# Multi-Pane Halifax B.III Greenhouse Glazing (`ArmourPane`, `HoodPane`,
# `ArmourEdge`), Internal RAF Night Framing (`Inner *`), Center Windscreen
# Mullion Spine, Flush Sill Fairings & Eye Reference
# ---------------------------------------------------------------------------


def build_canopy(c: HalifaxShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]
    glass_bvh = ext["glass_bvh"]
    main_canopy = ext["main_canopy"]

    def _subdivide_poly(pts: list[Vector], step: float = 0.055) -> list[tuple[float, float, float]]:
        out = []
        for a, b in zip(pts, pts[1:]):
            n = max(2, math.ceil((b - a).length / step))
            out.extend(a.lerp(b, k / n) for k in range(n))
        out.append(pts[-1])
        return [tuple(v) for v in out]

    # 1. Split main_canopy at s = 3.48 (Y = 4.720 m) and |X| = 0.465 m:
    #    - Windscreen central flat panes (cy > 4.722 and abs(cx) <= 0.465 and cz > 0.825) -> ArmourPane
    #    - Windscreen outer quarter/cheek panes & foot bridge (remaining cy > 4.722)     -> QuarterPanes
    #    - Aft greenhouse & overhead glazed skylights (cy <= 4.722)                      -> HoodPane
    #    Shared boundary vertices from mc_in guarantee 0.00 mm mount gaps!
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
    y_split = _y(3.48)  # 4.720 m
    for fi, f in enumerate(main_canopy["faces"]):
        cy = sum(main_canopy["verts"][vi].y for vi in f) / len(f)
        cx = sum(main_canopy["verts"][vi].x for vi in f) / len(f)
        cz = sum(main_canopy["verts"][vi].z for vi in f) / len(f)
        if cy > y_split + 0.002:
            if abs(cx) <= 0.465 and cz > 0.825:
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

    # 2. Straight Structural RAF Night Multi-Pane Greenhouse Framing & Overhead EMERGENCY Bar (`Inner *`)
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

    def _inward_fn(p: Vector) -> Vector:
        return (Vector((0.0, min(4.65, max(3.82, p.y)), 0.78)) - p).normalized()

    def _glass_pt_exact(p_guess: tuple[float, float, float], inset: float = 0.0045) -> tuple[float, float, float]:
        pg = Vector(p_guess)
        loc, _, _, _ = glass_bvh.find_nearest(pg)
        p_hit = loc if loc is not None else pg
        return tuple(p_hit + _inward_fn(p_hit) * inset)

    ws_foot_pts = [
        _glass_pt_exact((-0.755, _y(3.38), 0.825)),
        _glass_pt_exact((-0.460, _y(3.14), 0.965)),
        _glass_pt_exact((0.000, _y(3.10), 1.035)),
        _glass_pt_exact((0.460, _y(3.14), 0.965)),
        _glass_pt_exact((0.755, _y(3.38), 0.825)),
    ]

    def _inner_ring_7(s: float) -> list[tuple[float, float, float]]:
        yy = _y(s)
        w = 0.81 if s <= 4.44 else 0.805
        sill_z = 0.825
        t_r = max(0.0, min(1.0, (s - 3.48) / (4.44 - 3.48)))
        roof_z = 1.330 * (1.0 - t_r) + 1.342 * t_r
        sh_z = 1.260
        w_sill = w * 0.96 + 0.010
        w_sh = w_sill * 0.82
        w_roof = w_sill * 0.54
        return [
            _glass_pt_exact((-w_sill, yy, sill_z)),
            _glass_pt_exact((-w_sh, yy, sh_z)),
            _glass_pt_exact((-w_roof, yy, roof_z - 0.012)),
            _glass_pt_exact((0.0, yy, roof_z)),
            _glass_pt_exact((w_roof, yy, roof_z - 0.012)),
            _glass_pt_exact((w_sh, yy, sh_z)),
            _glass_pt_exact((w_sill, yy, sill_z)),
        ]

    shadows = []
    bow_stations = (3.48, 3.80, 4.12, 4.44)
    aft_in_rings = [_inner_ring_7(s) for s in bow_stations]
    ih = aft_in_rings[0]

    for k in range(4):
        c.swept_section(
            f"Inner ws_foot_{k}", [ws_foot_pts[k], ws_foot_pts[k + 1]], bow_prof, _inward_fn,
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"Canopy shadow ws_foot_{k}", [ws_foot_pts[k], ws_foot_pts[k + 1]], .0055, "frame", 2))
    for mi, (pf, ph) in enumerate((
        (ws_foot_pts[1], ih[2]),
        (ws_foot_pts[2], ih[3]),
        (ws_foot_pts[3], ih[4]),
    )):
        c.swept_section(
            f"Inner ws_mullion_{mi}", [pf, ph], rail_prof, _inward_fn,
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"Canopy shadow ws_mullion_{mi}", [pf, ph], .0052, "frame", 2))

    for bi, (s_bow, r_pts) in enumerate(zip(bow_stations, aft_in_rings)):
        prof = bow_prof if s_bow in (3.48, 4.44) else rail_prof
        for ai in range(6):
            seg = [r_pts[ai], r_pts[ai + 1]]
            c.swept_section(
                f"Inner bow_{bi}_{ai}", seg, prof, _inward_fn,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            shadows.append(c.tube(f"Canopy shadow bow_{bi}_{ai}", seg, .0055, "frame", 2))

    for li in range(7):
        for bi in range(len(aft_in_rings) - 1):
            seg = [aft_in_rings[bi][li], aft_in_rings[bi + 1][li]]
            c.swept_section(
                f"Inner long_{li}_{bi}", seg, rail_prof, _inward_fn,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            shadows.append(c.tube(f"Canopy shadow long_{li}_{bi}", seg, .0052, "frame", 2))

    # Central overhead EMERGENCY roof escape hatch release handle & placard (photo IWM_D_6051; lowered with AP 1480A roof)
    c.box("Emergency escape latch bar", (0.0, 4.555, 1.307), (.160, .024, .016), "frame", .003)
    c.rod("Emergency escape handle", (-0.040, 4.555, 1.299), (0.040, 4.555, 1.299), .0045, "red", 10)
    c.placard_front("Emergency", 0.0, 4.535, 1.295, 0.145, 0.024, tilt_deg=-40.0)

    # Port Direct-Vision (DV) clear-vision sliding panel bar (lowered to t=0.36 matching BAPC544 replica) & sill latch
    t_dv = 0.36
    dv_p0 = (
        aft_in_rings[0][0][0] * (1.0 - t_dv) + aft_in_rings[0][1][0] * t_dv,
        aft_in_rings[0][0][1],
        aft_in_rings[0][0][2] * (1.0 - t_dv) + aft_in_rings[0][1][2] * t_dv,
    )
    dv_p1 = (
        aft_in_rings[1][0][0] * (1.0 - t_dv) + aft_in_rings[1][1][0] * t_dv,
        aft_in_rings[1][0][1],
        aft_in_rings[1][0][2] * (1.0 - t_dv) + aft_in_rings[1][1][2] * t_dv,
    )
    c.swept_section("Inner dv_bar", [dv_p0, dv_p1], rail_prof, _inward_fn,
                    "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
    x_dv_latch = 0.5 * (aft_in_rings[0][0][0] + aft_in_rings[0][1][0])
    c.box("DV window latch base", (x_dv_latch + 0.010, 4.560, 0.845), (.018, .052, .022), "steel", .002)
    c.rod("DV window sliding handle", (x_dv_latch + 0.014, 4.548, 0.850),
          (x_dv_latch + 0.034, 4.505, 0.868), .0045, "alloy", 10)

    # 3. Flush Watertight Canopy Sill Fairing Skirts & Rubber Weather Seals (Y = 4.96 back to 3.785)
    sill_ys = [4.960, 4.860, 4.720, 4.500, 4.220, 3.960, 3.785]
    for side, side_tag in ((-1, "L"), (1, "R")):
        s_wall, s_out, s_mid, s_in, s_drop = [], [], [], [], []
        for sy in sill_ys:
            z_ledge = 0.846 + 0.38 * max(0.0, sy - 4.78)
            ox_l = min(
                hull_outer_x(sy, min(0.820, z_ledge), hull_bvh, skin_bvh),
                hull_outer_x(sy, min(0.805, z_ledge - 0.015), hull_bvh, skin_bvh),
            )
            x_out = min(0.750 if sy > 4.82 else 0.790, ox_l - 0.016)
            x_mid = x_out - 0.044
            z_sh = z_ledge - 0.024
            ox_sh = hull_outer_x(sy, min(0.815, z_sh), hull_bvh, skin_bvh)
            x_in = min(x_mid, max(0.46, ox_sh - 0.036))
            z_bot = z_ledge - 0.130
            ox_b = hull_outer_x(sy, z_bot, hull_bvh, skin_bvh)
            x_drop = min(x_in, max(0.50, ox_b - 0.036))
            # Outer vertical seat lip down to Z=0.810 so Inner ws_foot_3 embeds cleanly (0 free bar ends)
            s_wall.append(_clamp_inside_hull(side * x_out, sy, z_ledge - 0.042, hull_bvh, skin_bvh, margin=0.016))
            s_out.append(_clamp_inside_hull(side * x_out, sy, z_ledge, hull_bvh, skin_bvh, margin=0.016))
            s_mid.append(_clamp_inside_hull(side * x_mid, sy, z_ledge, hull_bvh, skin_bvh, margin=0.022))
            s_in.append(_clamp_inside_hull(side * x_in, sy, z_sh, hull_bvh, skin_bvh, margin=0.028))
            s_drop.append(_clamp_inside_hull(side * x_drop, sy, z_bot, hull_bvh, skin_bvh, margin=0.028))
        rows_s = [s_wall, s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out, s_wall]
        c.skin(f"Canopy sill fairing skirt {side_tag}", rows_s, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys[1:]:
            zp = 0.822
            ox_p = min(
                hull_outer_x(sy, zp, hull_bvh, skin_bvh),
                hull_outer_x(sy, zp - 0.014, hull_bvh, skin_bvh),
            )
            pad_pts.append(_clamp_inside_hull(side * min(0.750, ox_p - 0.038), sy, zp, hull_bvh, skin_bvh, margin=0.028))
        c.tube(f"Canopy sill seal rail {side_tag}", pad_pts, .0052, "rubber", 3)

    # 4. Heavy Bomber: NO Forward Reflector Gunsight!
    # Tiny 12x12 mm hidden eye-line reference quad cleanly aft of ArmourPane along PILOT_EYE (+Y)
    hit_g, _, _, _ = glass_bvh.ray_cast(Vector(PILOT_EYE), Vector((0.0, 1.0, 0.0)), 2.0)
    if hit_g is None:
        raise RuntimeError("Level 0-deg ray from PILOT_EYE missed ExteriorGlass windscreen!")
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
# Night Matte-Black RAF Main Instrument Panel (`AP 1719C Fig. 1 & Fig. 2`):
# Pilot Blind 6-Pack, 4x Boost + Flaps Row Beneath 6-Pack, 2x2 Hercules RPM
# Cluster Starboard Above Throttle Quadrant, Hooded D.F. Visual Indicator,
# Floor-Mounted Open P.8 Bowl Compass & Compact Overhead Feathering Box
# ---------------------------------------------------------------------------


def build_panel(c: HalifaxShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # 1. Peaked-Gable Port Pilot Main Board & Starboard Front Board (AP 1719C Fig. 1)
    y_pb = PANEL_Y + 0.024
    ox_p0 = min(0.675, hull_outer_x(y_pb, 0.695, hull_bvh, skin_bvh) - 0.044)
    ox_p1 = min(0.655, hull_outer_x(y_pb, 0.855, hull_bvh, skin_bvh) - 0.044)
    ox_p2 = min(0.615, hull_outer_x(y_pb, 0.945, hull_bvh, skin_bvh) - 0.046)
    pilot_outline = [
        (-ox_p0, 0.695), (-0.074, 0.695), (-0.074, 1.032),
        (-0.300, 1.022), (-0.486, 1.005), (-ox_p2, 0.945), (-ox_p1, 0.855),
    ]
    c.plate("Pilot instrument board backing", pilot_outline, PANEL_Y, .022, "frame", .004)
    p_face = c.mesh("Pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in pilot_outline],
                    [tuple(range(len(pilot_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    stbd_outline = [
        (-0.076, 0.695), (ox_p0, 0.695), (ox_p1, 0.855),
        (ox_p2, 0.945), (0.440, 1.002), (0.074, 1.032), (-0.076, 1.032),
    ]
    c.plate("Engineer instrument board backing", stbd_outline, PANEL_Y, .022, "frame", .004)
    s_face = c.mesh("Engineer instrument board face", [(x, PANEL_Y - .002, z) for x, z in stbd_outline],
                    [tuple(range(len(stbd_outline)))], "subpanel")
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    # Overhanging Night matte-black glare-shield visor hood + rolled oxblood leather crash brow
    brow_pts = [
        (-ox_p2, 0.948), (-0.486, 1.008), (-0.300, 1.026), (-0.074, 1.035), (0.0, 1.036),
        (0.074, 1.035), (0.440, 1.005), (ox_p2, 0.948),
    ]
    c.tube("Glare shield leather brow", [(x, PANEL_Y - .020, z + .004) for x, z in brow_pts], .011, "leather", 4)
    visor_front = [(x, PANEL_Y - .020, z + .002) for x, z in brow_pts]
    visor_back = [(x, PANEL_Y + .020, z + .002) for x, z in brow_pts]
    c.skin("Glare shield visor hood", [visor_front, visor_back], "black", thickness=0.005, smooth=True)

    # Structural panel stanchions anchoring instrument board to floor
    for sx_s in (-0.560, -0.140, 0.140, 0.560):
        c.rod("Panel support strut", (sx_s, PANEL_Y + .020, 0.725),
              (sx_s, PANEL_Y + .020, FLOOR_Z + 0.015), .011, "frame", 12)
    c.box("Port lower switch apron", (-0.360, PANEL_Y + .015, 0.680), (.380, .020, .056),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))
    c.box("Starboard lower switch apron", (0.370, PANEL_Y + .015, 0.680), (.380, .020, .056),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))
    # Outboard cheek gussets closing the 3 cm vertical slit between panel edge and cockpit tub wall under coaming
    for side_g, stag in ((-1, "L"), (1, "R")):
        yg = PANEL_Y + 0.012
        ox_g0 = hull_outer_x(yg, FLOOR_Z + 0.04, hull_bvh, skin_bvh) - 0.028
        ox_g1 = hull_outer_x(yg, 0.695, hull_bvh, skin_bvh) - 0.026
        ox_g2 = hull_outer_x(yg, 0.855, hull_bvh, skin_bvh) - 0.024
        z_gtop = min(0.942, hull_top_z(side_g * ox_p2, yg, hull_bvh, skin_bvh) - 0.028)
        c.plate(f"Panel side closing gusset {stag}", [
            (side_g * 0.490, FLOOR_Z + 0.015), (side_g * ox_g0, FLOOR_Z + 0.015),
            (side_g * ox_g1, 0.695), (side_g * ox_g2, 0.855),
            (side_g * ox_p2, z_gtop), (side_g * 0.490, z_gtop),
        ], yg, .014, "frame", .002)

    # 2. Shock-Mounted RAF Standard 6-Pack Blind-Flying Panel (`#8`, centered on PILOT_X = -0.300)
    blind_outline = [
        (-0.484, 0.836), (-0.116, 0.836), (-0.112, 0.860), (-0.112, 1.004),
        (-0.138, 1.016), (-0.462, 1.016), (-0.484, 0.996),
    ]
    c.plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .010, .010, "rubber", .002)
    c.plate("Blind-flying sub-panel backing", blind_outline, BLIND_Y, .016, "subpanel", .0025)
    b_face = c.mesh("Blind-flying sub-panel face", [(x, BLIND_Y - .0015, z) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    for sx, sz in ((-0.472, 0.848), (-0.466, 1.004), (-0.126, 1.004), (-0.126, 0.848)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - .005, sz), .0070, .010, "rubber", 14)
        c.screw((sx, BLIND_Y - .011, sz), .0026)

    blind_dials = (
        ("Airspeed", -0.398, 0.968, 0.036, "needle", "frame"),
        ("Horizon", -0.300, 0.970, 0.039, "horizon", "frame"),
        ("Climb", -0.202, 0.968, 0.034, "needle", "frame"),
        ("Altitude", -0.398, 0.882, 0.036, None, "frame"),
        ("Direction", -0.300, 0.882, 0.037, "card", "frame"),
        ("TurnBank", -0.202, 0.882, 0.034, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat)

    c.face("Altimeter thousands inset", (-0.398, BLIND_Y - .009, 0.869), 0.0110, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.398, BLIND_Y - .0125, 0.869), 0.0100, .0008)
    c.needle("NeedleAltitude", (-0.398, BLIND_Y - .0145, 0.882), 0.032, .0015)
    c.disk("Altimeter center cap", (-0.398, BLIND_Y - .016, 0.882), .0034, .002, "black", 14)
    c.live.append(c.disk("SlipBall", (-0.202, BLIND_Y - .017, 0.869), .0036, .005, "ink", 18))

    # 3. AP 1719C Fig. 1 Horizontal Row DIRECTLY UNDER 6-Pack: #3 DRCompass, #4 FlapInd & #9 Boost1-4
    c.instrument("DRCompass", -0.440, PANEL_Y - .002, 0.785, 0.025, None, tile="Compass", flange_mat="frame")
    c.instrument("FlapInd", -0.352, PANEL_Y - .002, 0.795, 0.020, None, tile="FlapInd", flange_mat="frame")
    for idx_b, bx_p in enumerate((-0.288, -0.230, -0.172, -0.114), start=1):
        c.instrument(f"Boost{idx_b}", bx_p, PANEL_Y - .002, 0.795, 0.020, "needle", tile=f"Boost{idx_b}", flange_mat="oxide")

    # Bottom Pilot Row (Z = 0.728): #24 Ignition, Compact Lamps, Round #23 UndercarriageDial, 3-Axis Trims
    c.instrument("UndercarriageDial", -0.235, PANEL_Y - .002, 0.728, 0.020, None, flange_mat="frame")
    c.box("Undercarriage indicator box", (-0.312, PANEL_Y - .008, 0.728), (.072, .016, .034), "frame", .003)
    c.placard_front("Undercarriage", -0.312, PANEL_Y - .017, 0.737, 0.064, 0.013)
    for gx, gname, gmat in (
        (-0.332, "GearDownLeft", "green"),
        (-0.312, "GearUp", "red"),
        (-0.292, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .016, 0.721), .0065, .004, "steel", 16)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .019, 0.721), .0046, .005, gmat, 16))
    for kx_i in (-0.395, -0.375):
        c.disk("Ignition nut", (kx_i, PANEL_Y - .005, 0.728), .0048, .005, "steel", 12)
        c.rod("Ignition toggle", (kx_i, PANEL_Y - .007, 0.728), (kx_i, PANEL_Y - .019, 0.736), .0020, "alloy", 10)
    c.instrument("PitchTrim", -0.168, PANEL_Y - .003, 0.728, 0.016, "needle", flange_mat="frame")
    c.instrument("RollTrim", -0.125, PANEL_Y - .003, 0.728, 0.016, "needle", flange_mat="frame")
    c.instrument("YawTrim", -0.082, PANEL_Y - .003, 0.728, 0.016, "needle", flange_mat="frame")
    c.placard_front("Limits", -0.300, PANEL_Y - .005, 0.684, 0.175, 0.020)

    # Far-Port Panel (#6 BeamApproach, #5 ARI cover switch, #2 OxygenFlow, #28 AutopilotPress, #27 AirTemp)
    c.instrument("BeamApproach", -0.515, PANEL_Y - .002, 0.950, 0.021, None, flange_mat="frame")
    c.box("ARI destruction switch box", (-0.545, PANEL_Y - .009, 0.890), (.030, .016, .024), "red", .002)
    c.instrument("OxygenFlow", -0.555, PANEL_Y - .002, 0.790, 0.017, None, flange_mat="frame")
    c.instrument("AutopilotPress", -0.555, PANEL_Y - .002, 0.728, 0.018, None, flange_mat="frame")
    c.instrument("AirTemp", -0.495, PANEL_Y - .002, 0.728, 0.018, None, flange_mat="frame")

    # 4. Center-Top V-Apex (#10 Suction, Hooded Circular #12 D.F. Visual Indicator)
    c.instrument("Suction", -0.055, PANEL_Y - .002, 0.988, 0.019, None, flange_mat="frame")
    c.box("DF indicator housing", (-0.010, 4.805, 1.062), (.062, .054, .062), "frame", .005)
    c.instrument("DfIndicator", -0.010, 4.775, 1.062, 0.023, None, flange_mat="frame")

    # 5. Starboard Front Board: 2×2 Hercules Rpm1-4 Cluster (`#13`) Above Quadrant, Bomb Jettison (`#14`),
    #    Bomb Door Lamps (`#15`), Brake Pressure (`#19`) Beside Quadrant & Aux Fuel (`#56`)
    for idx_e, (rx_e, rz_e) in enumerate((
        (0.038, 0.985), (0.118, 0.985),
        (0.038, 0.912), (0.118, 0.912),
    ), start=1):
        c.instrument(f"Rpm{idx_e}", rx_e, PANEL_Y - .002, rz_e, 0.025, "needle", tile=f"Rpm{idx_e}", flange_mat="frame")
    c.box("Bomb jettison switch box", (0.245, PANEL_Y - .010, 0.975), (.068, .022, .040), "black", .004)
    c.disk("Bomb jettison button", (0.245, PANEL_Y - .022, 0.975), .011, .012, "red", 16)
    for k in range(3):
        lx_b = 0.225 + k * 0.036
        c.disk(f"Bomb door bezel {k}", (lx_b, PANEL_Y - .006, 0.920), .0080, .005, "steel", 14)
        c.disk(f"Bomb door lamp {k}", (lx_b, PANEL_Y - .010, 0.920), .0055, .006, "amber" if k != 1 else "green", 14)
    c.instrument("BrakePress", 0.235, PANEL_Y - .002, 0.785, 0.023, None, flange_mat="frame")
    c.instrument("AuxFuel", 0.355, PANEL_Y - .002, 0.855, 0.024, None, tile="FuelQty", flange_mat="frame")
    c.box("Front oxygen regulator", (0.355, PANEL_Y - .014, 0.765), (.072, .028, .054), "oxygen_blue", .005)

    # 6. AP 1719C Fig. 2 #34 Open P.8 Bowl Magnetic Compass on Low Pedestal Between Pilot Knees & Panel
    comp_x, comp_y, comp_z = -0.440, 4.695, 0.675
    c.disk("P8 compass base", (comp_x, comp_y, FLOOR_Z + 0.004), .028, .016, "frame", 16, (0, 0, 1))
    c.rod("Compass mounting post", (comp_x, comp_y, FLOOR_Z - 0.006), (comp_x, comp_y, comp_z - 0.006), .012, "frame", 14)
    c.disk("P8 compass housing", (comp_x, comp_y, comp_z), .048, .044, "frame", 24, (0, 0, 1))
    p8_verge = [
        (comp_x + 0.044 * math.cos(math.tau * i / 28), comp_y + 0.044 * math.sin(math.tau * i / 28), comp_z + 0.025)
        for i in range(29)
    ]
    c.tube("P8 compass verge ring", p8_verge, .0050, "brass", 3)
    for gx_p, wlbl in ((-0.012, "L"), (0.012, "R")):
        c.rod(f"P8 grid wire {wlbl}", (comp_x + gx_p, comp_y - 0.039, comp_z + 0.029),
              (comp_x + gx_p, comp_y + 0.039, comp_z + 0.029), .0013, "brass", 8)
    p8_r = 0.037
    p8_card = c.card("P8 compass card", [
        (comp_x - p8_r, comp_y - p8_r, comp_z + 0.0235), (comp_x + p8_r, comp_y - p8_r, comp_z + 0.0235),
        (comp_x + p8_r, comp_y + p8_r, comp_z + 0.0235), (comp_x - p8_r, comp_y + p8_r, comp_z + 0.0235),
    ], [(0, 1, 2, 3)], "dial", facing="up", kind="card")
    set_card_uvs(p8_card, lambda vi: c.uv("Compass", *((0, 0), (1, 0), (1, 1), (0, 1))[vi]))
    c.atlas_objects.add(p8_card)
    p8_glass = c.card(
        "P8 compass glass",
        [(comp_x + 0.040 * math.cos(math.tau * i / 28), comp_y + 0.040 * math.sin(math.tau * i / 28), comp_z + 0.0265)
         for i in range(28)],
        [tuple(range(28))],
        "glass",
        facing="up",
        kind="card",
    )
    c.covers.append(p8_glass)

    # 7. Compact Tall Overhead Feathering, Recognition & Lighting Box (`AP 1719C Fig. 2 #37-42`, width = 0.22 m; lowered with AP 1480A roof)
    oh_y, oh_z = 4.630, 1.262
    c.box("Overhead eyebrow switch box", (0.0, oh_y, oh_z), (.220, .092, .072), "frame", .006)
    c.box("Overhead eyebrow faceplate", (0.0, oh_y - .046, oh_z), (.204, .007, .060), "black", .002)
    for ox_b in (-0.075, 0.075):
        tz_b = hull_top_z(ox_b, oh_y, hull_bvh, skin_bvh) - 0.022
        c.rod("Overhead eyebrow strut", (ox_b, oh_y, oh_z + 0.032), (ox_b, oh_y, tz_b), .0065, "frame", 10)
    c.placard_front("Overhead", 0.0, oh_y - .051, oh_z + .004, 0.160, 0.026)
    for k in range(4):
        fx_o = -0.054 + k * 0.036
        c.disk(f"Overhead feather bezel {k}", (fx_o, oh_y - .051, oh_z - 0.018), .0090, .006, "steel", 14)
        c.disk(f"Overhead feather button {k}", (fx_o, oh_y - .055, oh_z - 0.018), .0068, .009, "red", 14)
    for k in range(4):
        sx_o = -0.060 + k * 0.040
        c.disk("Overhead light nut", (sx_o, oh_y - .051, oh_z + 0.020), .0042, .005, "steel", 12)
        c.rod("Overhead light toggle", (sx_o, oh_y - .053, oh_z + 0.020), (sx_o, oh_y - .065, oh_z + 0.026), .0020, "alloy", 10)

    # Flush Port Windscreen Wiper Motor tucked cleanly aft of windscreen header
    wx, wy = -0.300, 4.700
    tz_w = hull_top_z(wx, wy, hull_bvh, skin_bvh)
    wz = tz_w - 0.044
    c.box("Windscreen wiper motor", (wx, wy, wz), (.052, .036, .028), "black", .004)
    c.rod("Windscreen wiper drive shaft", (wx, wy + 0.008, wz + 0.004), (wx, wy + 0.015, wz + 0.014), .0045, "steel", 10)
    c.rod("Windscreen wiper bracket", (wx, wy - 0.006, wz + 0.010), (wx, wy + 0.004, tz_w - 0.022), .0050, "frame", 10)


# ---------------------------------------------------------------------------
# Narrow Central 4-Hercules Throttle & De Havilland Prop Quadrant (`AP 1719C Fig. 1/2`),
# Seat-Side Gear/Flaps/Elevator Trim Box (`#29-32`), Vertical Port Wall (`Fig. 4`),
# & Tall Starboard Flight Engineer Board (`Fig. 3 / Fig. 8`)
# ---------------------------------------------------------------------------


def build_consoles(c: HalifaxShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # =========================================================================
    # 1. NARROW VERTICAL 4-HERCULES THROTTLE & CONSTANT-SPEED PROP QUADRANT (`X = +0.055`, width 0.145)
    #    4 cranked throttles on top (`ThrottleLever`) below Rpm1-4, De Havilland Prop levers projecting
    #    forward below front plate (`PropLever`), Mixture & Supercharger beneath!
    # =========================================================================
    qx = 0.055
    c.box("Hercules quadrant pedestal", (qx, 4.720, 0.625), (.136, .165, .360), "frame", .008)
    c.box("Quadrant floor flange", (qx, 4.720, FLOOR_Z + 0.016), (.164, .195, .020), "primer", .003)
    c.disk("Hercules quadrant drum", (qx, 4.710, 0.790), .080, .142, "frame", 28, (1, 0, 0))
    c.disk("Hercules drum endcap L", (qx - 0.072, 4.710, 0.790), .084, .008, "black", 28, (1, 0, 0))
    c.disk("Hercules drum endcap R", (qx + 0.072, 4.710, 0.790), .084, .008, "black", 28, (1, 0, 0))
    c.placard_front("Quadrant", qx, 4.628, 0.795, 0.118, 0.026)

    thr_before = len(c.group.objects)
    for idx_t, tx in enumerate((qx - 0.045, qx - 0.015, qx + 0.015, qx + 0.045), start=1):
        c.tube(f"Throttle lever {idx_t}", [
            (tx, 4.715, 0.835), (tx, 4.700, 0.900), (tx, 4.685, 0.916),
        ], .0045, "steel", 3)
        c.knob_sculpted(f"Throttle spherical knob {idx_t}", tx, 4.680, 0.920, .0110, .0110, .0110, "black")
    c.animated_specs.append(("ThrottleLever", list(c.group.objects)[thr_before:], (qx, 4.710, 0.790), None))

    prop_before = len(c.group.objects)
    for idx_p, px_l in enumerate((qx - 0.045, qx - 0.015, qx + 0.015, qx + 0.045), start=1):
        c.rod(f"RPM pitch lever {idx_p}", (px_l, 4.645, 0.750), (px_l, 4.588, 0.742), .0038, "alloy", 12)
        c.knob_sculpted(f"RPM pitch knob {idx_p}", px_l, 4.582, 0.740, .0090, .0090, .0105, "black")
    c.animated_specs.append(("PropLever", list(c.group.objects)[prop_before:], (qx, 4.710, 0.790), None))
    c.disk("Quadrant friction wheel", (qx - 0.084, 4.710, 0.790), .020, .010, "black", 20, (1, 0, 0))

    # Mixture (#48) & Supercharger (#49) levers below quadrant drum
    for idx_m, mx in enumerate((qx - 0.038, qx - 0.012, qx + 0.014, qx + 0.040), start=1):
        c.rod(f"Mixture lever {idx_m}", (mx, 4.640, 0.675), (mx, 4.595, 0.645), .0032, "steel", 10)
        c.knob_sculpted(f"Mixture knob {idx_m}", mx, 4.590, 0.642, .0070, .0070, .0080, "red")

    # =========================================================================
    # 2. LOW SEAT-SIDE HYDRAULIC & TRIM BOX BESIDE PILOT RIGHT HIP (`AP 1719C Fig. 2 #29-32`)
    # =========================================================================
    c.box("Hip control console box", (-0.065, 4.355, 0.560), (.106, .260, .220), "frame", .008)
    ew_x, ew_y, ew_z = -0.128, 4.330, 0.615
    c.disk("Elevator trim hub", (ew_x + 0.013, ew_y, ew_z), .014, .026, "steel", 16, (1, 0, 0))
    ew_b = len(c.group.objects)
    ew_pts = [(ew_x, ew_y + 0.074 * math.cos(math.tau * i / 36),
               ew_z + 0.074 * math.sin(math.tau * i / 36)) for i in range(37)]
    c.tube("Elevator trim wheel", ew_pts, .0085, "red", 3)
    for idx in (0, 9, 18, 27):
        c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z), ew_pts[idx], .0046, "red", 10)
    c.animated_specs.append(("ElevatorTrimWheel", list(c.group.objects)[ew_b:], (ew_x, ew_y, ew_z), None))

    rw_x, rw_y, rw_z = -0.065, 4.265, 0.680
    c.disk("Rudder trim hub", (rw_x, rw_y, rw_z - 0.011), .011, .020, "brass", 16, (0, 0, 1))
    rw_b = len(c.group.objects)
    rw_pts = [(rw_x + 0.034 * math.cos(math.tau * i / 28),
               rw_y + 0.034 * math.sin(math.tau * i / 28), rw_z) for i in range(29)]
    c.tube("Rudder trim wheel", rw_pts, .0060, "black", 3)
    for idx in (0, 9, 18):
        c.rod("Rudder trim spoke", (rw_x, rw_y, rw_z), rw_pts[idx], .0036, "steel", 10)
    c.animated_specs.append(("RudderTrimWheel", list(c.group.objects)[rw_b:], (rw_x, rw_y, rw_z), None))

    for sx_h, n_name, hcol, sy_tip in (
        (-0.095, "GearLever", "red", 4.460),
        (-0.060, "FlapLever", "black", 4.415),
    ):
        c.box(f"{n_name} gate slot", (sx_h, 4.435, 0.674), (.014, .086, .008), "black", .001)
        if n_name == "GearLever":
            c.box("Undercarriage safety gate", (sx_h, 4.440, 0.692), (.022, .026, .026), "red", .002)
        h_before = len(c.group.objects)
        c.rod(f"{n_name} shaft", (sx_h, 4.435, 0.668), (sx_h, sy_tip, 0.745), .0048, "steel", 12)
        c.knob_sculpted(f"{n_name} knob", sx_h, sy_tip, 0.752, .0115, .0115, .0115, hcol)
        c.animated_specs.append((n_name, list(c.group.objects)[h_before:], (sx_h, 4.435, 0.668), None))
    c.rod("Bomb doors selector shaft", (-0.025, 4.435, 0.668), (-0.025, 4.455, 0.735), .0044, "steel", 10)
    c.knob_sculpted("Bomb doors knob", -0.025, 4.458, 0.742, .010, .010, .010, "yellow")

    # =========================================================================
    # 3. PORT PILOT VERTICAL SIDEWALL (`AP 1719C Fig. 4 #65-79` — NO wide shelf!)
    # =========================================================================
    ox_pwall = min(hull_outer_x(4.42, 0.74, hull_bvh, skin_bvh) - 0.044, 0.720)
    c.box("Port sidewall control rail", (-ox_pwall, 4.380, 0.745), (.022, .960, .135), "frame", .004)
    for by, bh, bname in (
        (4.70, .105, "Beam approach mixer box"),
        (4.48, .110, "TR1196 control box"),
        (4.24, .100, "Signal card holder"),
        (4.02, .105, "Autopilot attitude box"),
    ):
        c.box(bname, (-ox_pwall + 0.038, by, 0.752), (.066, .155, bh), "black", .005)
        c.disk(f"{bname} knob", (-ox_pwall + 0.074, by, 0.752), .012, .010, "steel", 14, (1, 0, 0))
    c.placard_side("Radio", -ox_pwall + 0.072, 4.480, 0.672, .136, .042, side_x=1.0)
    # 4 Fire-Extinguisher Pushbuttons (`F I R E`, `#65`) + Fire placard
    c.box("Fire extinguisher housing", (-ox_pwall + 0.038, 4.180, 0.625), (.048, .165, .044), "frame", .004)
    for k in range(4):
        c.disk(f"Fire push button {k}", (-ox_pwall + 0.064, 4.120 + k * 0.038, 0.625), .0085, .009, "red", 14, (1, 0, 0))
    c.placard_side("Fire", -ox_pwall + 0.064, 4.180, 0.664, .135, .030, side_x=1.0)
    # Pneumatic wheel brake handle & Oxygen corrugated hose (#67)
    c.rod("Pneumatic brake arm", (-ox_pwall + 0.050, 4.780, 0.735), (-ox_pwall + 0.068, 4.740, 0.815), .0052, "steel", 10)
    c.knob_sculpted("Pneumatic brake knob", -ox_pwall + 0.070, 4.736, 0.822, .0090, .0090, .011, "black")
    c.tube("Pilot corrugated oxygen hose", [
        (-ox_pwall + 0.026, 4.660, 0.805), (-ox_pwall + 0.026, 4.380, 0.805),
        (-ox_pwall + 0.026, 4.100, 0.802), (-ox_pwall + 0.026, 3.840, 0.790),
    ], .0085, "rubber", 4)

    # =========================================================================
    # 4. TALL ARCHED STARBOARD FLIGHT ENGINEER'S PANEL (`AP 1719C Fig. 3 / Fig. 8`)
    #    Live -X Coolant1-4 (CHT, `#59`), OilTemp1-4 (`#58`), 4-Column OilPressStrip (`#60`),
    #    6x FuelQty (`#56`), StbdVoltsAmps, Starter/Booster Rows (`#54-55`), Cooling Gill Knobs (`#52`)!
    # =========================================================================
    ox_eng = min(hull_outer_x(4.25, 1.15, hull_bvh, skin_bvh) - 0.048, 0.635)
    c.box("Flight engineer vertical board", (ox_eng, 4.250, 0.865), (.024, .780, .590), "subpanel", .005)
    c.box("Flight engineer lower plinth", (ox_eng - 0.010, 4.250, 0.510), (.046, .760, .125), "frame", .005)
    c.box("Flight engineer board frame", (ox_eng + 0.013, 4.250, 0.865), (.014, .796, .606), "frame", .004)
    x_face = ox_eng - 0.013

    c.placard_side("Engineer", x_face - 0.002, 4.460, 1.132, .144, .038, side_x=-1.0)

    # Top row (Z = 1.072): Live -X Coolant1-4 (CHT `#59`)
    for idx_e, ey in enumerate((4.500, 4.420, 4.340, 4.260), start=1):
        c.instrument_side(f"Coolant{idx_e}", x_face, ey, 1.072, 0.024, "needle", tile=f"Coolant{idx_e}", flange_mat="frame", facing_x=-1.0)

    # Middle row (Z = 0.985): Live -X OilTemp1-2, Central 4-Col Edgewise OilPressStrip (`#60`), OilTemp3-4 (`#58`)
    for idx_e, ey in ((1, 4.500), (2, 4.420), (3, 4.200), (4, 4.120)):
        c.instrument_side(f"OilTemp{idx_e}", x_face, ey, 0.985, 0.024, "needle", tile=f"OilTemp{idx_e}", flange_mat="frame", facing_x=-1.0)
    c.box("OilPressStrip housing", (x_face + 0.002, 4.310, 0.985), (.016, .076, .076), "frame", .003)
    op_x = x_face - 0.007
    op_s = 0.035
    c.badge("OilPressStrip", [
        (op_x, 4.310 + op_s, 0.985 - op_s), (op_x, 4.310 - op_s, 0.985 - op_s),
        (op_x, 4.310 - op_s, 0.985 + op_s), (op_x, 4.310 + op_s, 0.985 + op_s),
    ], key="OilPressBar")

    # Third row (Z = 0.900 / 0.835): Voltmeter + 6x Fuel Contents Gauges (`#56`)
    c.instrument_side("StbdVoltsAmps", x_face, 4.520, 0.900, 0.022, None, tile="VoltsAmps", flange_mat="frame", facing_x=-1.0)
    for idx_f, (fy, fz) in enumerate((
        (4.440, 0.900), (4.370, 0.900), (4.300, 0.900), (4.230, 0.900),
        (4.370, 0.835), (4.300, 0.835),
    ), start=1):
        c.instrument_side(f"FuelQty_{idx_f}", x_face, fy, fz, 0.022, None, tile="FuelQty", flange_mat="frame", facing_x=-1.0)

    # Starter (`#55`) + Booster Coil (`#54`) Buttons & Warning Lamps (`#61`)
    for ky in range(4):
        wy = 4.180 - ky * 0.044
        c.disk(f"Starter button {ky}", (x_face - 0.006, wy, 0.910), .0070, .008, "black", 14, (1, 0, 0))
        c.disk(f"Booster button {ky}", (x_face - 0.006, wy, 0.862), .0070, .008, "black", 14, (1, 0, 0))
        c.disk(f"Fuel warn lamp {ky}", (x_face - 0.006, wy, 0.822), .0050, .006, "amber", 12, (1, 0, 0))

    # Cooling Gill Rotary Knobs (`#52`) & Tank Selector Cocks along lower Engineer board
    for k in range(4):
        gy = 4.520 - k * 0.064
        c.disk(f"Cooling gill dial {k}", (x_face - 0.005, gy, 0.745), .016, .008, "frame", 16, (1, 0, 0))
        c.box(f"Cooling gill knob {k}", (x_face - 0.014, gy, 0.745), (.012, .008, .026), "black", .002)
        c.disk(f"Fuel tank cock boss {k}", (x_face - 0.008, gy, 0.655), .016, .010, "brass", 16, (1, 0, 0))
        c.box(f"Fuel tank cock handle {k}", (x_face - 0.018, gy, 0.655), (.010, .038, .010), "yellow" if k == 2 else "red", .003)

    # Immersed Pump Guards (`#64`), Hydraulic Hand Pump & Oxygen Regulator (aft on board Y = 3.92..4.15)
    for k in range(3):
        py_s = 4.180 - k * 0.036
        c.rod(f"Immersed pump toggle {k}", (x_face - 0.004, py_s, 0.745), (x_face - 0.016, py_s, 0.750), .0022, "alloy", 10)
    c.box("Engineer hydraulic hand pump", (ox_eng - 0.052, 3.960, 0.640), (.044, .096, .044), "alloy", .005)
    c.rod("Engineer hand pump handle", (ox_eng - 0.052, 3.960, 0.660), (ox_eng - 0.062, 3.925, 0.770), .0060, "steel", 12)
    c.knob_sculpted("Engineer hand pump grip", ox_eng - 0.062, 3.923, 0.778, .0095, .0095, .013, "yellow")
    c.box("Engineer oxygen regulator", (ox_eng - 0.052, 3.940, 1.030), (.058, .102, .068), "oxygen_blue", .006)
    c.disk("Engineer oxygen valve", (ox_eng - 0.084, 3.940, 1.030), .015, .011, "green", 16, (1, 0, 0))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: HalifaxShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]
    rings = []
    for yf in (3.79, 4.12, 4.44, 4.76, 5.04):
        ox_hi = hull_outer_x(yf, 0.81, hull_bvh, skin_bvh) - 0.036
        ox_lo = hull_outer_x(yf, FLOOR_Z + 0.04, hull_bvh, skin_bvh) - 0.036
        rings.append([
            (ox_hi, yf, 0.81), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.81),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.65, 0.70), (0.65, 0.70), (0.60, 0.94), (0.07, 1.03), (-0.07, 1.03), (-0.60, 0.94),
    ], PANEL_Y + 0.012, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.68, 0.82), (-0.68, FLOOR_Z), (0.68, FLOOR_Z), (0.68, 0.82),
        (0.46, 1.20), (-0.46, 1.20),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="halifax_b3_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "halifax_b3_cockpit_atlas.png")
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

        c = HalifaxShowcaseCockpit(atlas_path, surface_maps)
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
        generate_halifax_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/halifax-b3/model/halifax-b3_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/halifax-b3/model/halifax-b3_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
