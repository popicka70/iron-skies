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
FWD_FIREWALL_Y = 5.075
AFT_BULKHEAD_Y = 3.600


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
    # AP 1719C Fig. 1/Fig. 3: pilot oxygen/brake/temp/autopilot gauges and engineer oil-pressure face
    "OxygenFlow": ("OXYGEN FLOW", "FLOW", (), (), 1),
    "BrakePress": ("BRAKES & SUPPLY", "P.S.I.", (0, 250, 500, 750, 1000),
                   (-135, -67.5, 0, 67.5, 135), 5),
    "AirTemp": ("AIR TEMP", "°C", (-40, -20, 0, 20, 40),
                (-135, -67.5, 0, 67.5, 135), 5),
    "AutopilotPress": ("AUTO PILOT", "PRESS / TRIM", (-10, -5, 0, 5, 10),
                       (-135, -67.5, 0, 67.5, 135), 5),
    "OilPress": ("OIL PRESS", "P.S.I.", (0, 25, 50, 75, 100),
                 (-135, -67.5, 0, 67.5, 135), 5),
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
    "Limits": ('HANDLEY PAGE HALIFAX B.III · LV907 "NP-F"', "4× BRISTOL HERCULES XVI · 158 SQN RAF · VNE 330 MPH", 8.91, "yellow"),
    "Quadrant": ("HANDLEY PAGE 4-HERCULES QUADRANT", "THROTTLES 1-4 · C.S. PROP RPM · FEATHER · GRAVINER FIRE", 6.69, "dark"),
    "Undercarriage": ("UNDERCARRIAGE & FLAP INDICATOR", "PORT  ·  UP / UNSAFE  ·  STBD", 4.6, "dark"),
    "Engineer": ("FLIGHT ENGINEER · FUEL & 24V BUS", "WING TANKS 1-6 · X-FEED · MASTER COCKS", 3.8, "dark"),
    "Overhead": ("DE-ICER · BOMB DOORS · JETTISON", "MAGNETOS 1-4 · STARTER · COOLING GILLS · WIPER", 17.5, "red"),
    "Radio": ("R1155 / T1154 WIRELESS · OXYGEN · BRAKES", "PILOT · F/ENG · NAV · BOMB · W/OP · TURRETS", 3.25, "blue"),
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

        elif name in {"FuelQty", "FlapInd", "VoltsAmps", "BrakePress", "AirTemp", "AutopilotPress", "OilPress"}:
            ang_park = {"FuelQty": 74.0, "FlapInd": -118.0, "VoltsAmps": 68.0,
                        "BrakePress": 42.0, "AirTemp": 0.0, "AutopilotPress": 12.0, "OilPress": 26.0}[name]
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

    # 4. Handley Page Doped Interior Grey-Silver Structural Primer (#7d877e)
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


def _extract_pane_meshes(glass_obj: bpy.types.Object) -> list[dict]:
    """Extract all 8 flight-deck ExteriorGlass panes from halifax-b3_lod0.glb cleanly.

    Excludes Perspex nose (Y >= 7.53), astrodome (Y <= 3.72, Z >= 1.325),
    Boulton Paul dorsal turret (Y <= -2.79), and tail turret (Y <= -12.47).
    """
    mw = glass_obj.matrix_world
    bm = bmesh.new()
    bm.from_mesh(glass_obj.data)
    bm.faces.ensure_lookup_table()

    fd_faces = []
    for f in bm.faces:
        c = sum((mw @ v.co for v in f.verts), Vector()) / len(f.verts)
        if 3.70 <= c.y <= 5.15 and c.z >= 0.76:
            # Exclude astrodome (Y <= 3.73, Z >= 1.31)
            if c.y <= 3.75 and c.z >= 1.31:
                continue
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
        side = -1 if (sum(xs) / len(xs)) < 0 else 1
        max_y = max(ys)
        mean_abs_x = sum(abs(x) for x in xs) / len(xs)
        if max_y >= 4.95:
            kind = "front_inner" if mean_abs_x < 0.52 else "front_outer"
        elif max_y >= 4.30:
            kind = "side_fwd"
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
    """Return ordered perimeter vertex loop of a curved/planar quad patch."""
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
        d1 = p1 - p0
        d2 = p2 - p1
        if d1.length < 1e-6 or d2.length < 1e-6:
            continue
        if d1.normalized().dot(d2.normalized()) < cos_thresh:
            corners.append(i)
    if len(corners) < 2:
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
    """Import halifax-b3_lod0.glb once to extract ExteriorSkin/Glass/Frame BVHs + exact 8 flight-deck panes."""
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
    if len(panes) != 8:
        raise RuntimeError(f"Expected 8 Halifax B.III flight-deck panes, got {len(panes)}")

    return {
        "skin_bvh": bvh_for([skin_obj]),
        "glass_bvh": bvh_for([glass_obj]),
        "hull_bvh": bvh_for([skin_obj, glass_obj]),
        "full_bvh": bvh_for([skin_obj, glass_obj, frame_obj]),
        "panes": panes,
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree, skin_bvh: BVHTree | None = None) -> float:
    """Measure exact outermost safe interior half-width inside Halifax B.III hull at (y, z)."""
    y_q = max(3.56, min(5.11, y))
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
    y_q = max(3.56, min(5.11, y))
    # For aft cabin under astrodome (Y <= 3.74), query skin_bvh so we stay strictly inside cabin roof!
    if skin_bvh is not None and y_q <= 3.76:
        hs, _, _, _ = skin_bvh.ray_cast(Vector((x, y_q, 2.00)), Vector((0.0, 0.0, -1.0)), 1.80)
        if hs is not None and hs.z > 0.60:
            return float(hs.z)
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 2.00)), Vector((0.0, 0.0, -1.0)), 1.80)
    if hit is not None and hit.z > 0.60:
        return min(float(hit.z), 1.355)
    # Fallback near unglazed center windscreen mullion gap (|X| < 0.120, Y in [4.56, 5.10])
    if abs(x) < 0.130 and 4.55 <= y_q <= 5.11:
        hit_s, _, _, _ = hull_bvh.ray_cast(Vector((0.16, y_q, 2.00)), Vector((0.0, 0.0, -1.0)), 1.80)
        if hit_s is not None and hit_s.z > 0.60:
            return min(float(hit_s.z), 1.355)
    return 1.33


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
            "red": material("HalifaxRed", (.54, .036, .022), .36, .05),
            "amber": material("HalifaxAmberLamp", (.78, .44, .035), .28, .04),
            "yellow": material("HalifaxYellow", (.76, .52, .034), .42, .02),
            "green": material("HalifaxGreenLamp", (.065, .245, .090), .28, .04),
            "blue": material("HalifaxBlue", (.048, .152, .360), .38, .08),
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
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "ArmourEdge", "ReflectorPane")):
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

    # 1. Watertight RAF Interior Grey-Green (BS 283) flight-deck tub (Y = 3.600 .. 5.070)
    ys = [AFT_BULKHEAD_Y + i * (FWD_FIREWALL_Y - 0.005 - AFT_BULKHEAD_Y) / 24 for i in range(25)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        # Side greenhouse lower sill sits at Z ~ 0.795..0.821; tuck tub rim cleanly below sill at Z = 0.805
        z_hi = 0.805 if y < 4.90 else max(0.755, 0.805 - (y - 4.90) * 0.25)
        z_levels = [
            FLOOR_Z - 0.016,
            FLOOR_Z + 0.070,
            0.600,
            0.705,
            z_hi,
        ]
        inset = 0.032
        pts = [(0.0, y, FLOOR_Z - 0.020)]
        for z in z_levels:
            ox = hull_outer_x(y, z, hull_bvh, skin_bvh)
            x_lim = max(0.50, ox - inset)
            pts.append(_clamp_inside_hull(x_lim, y, z, hull_bvh, skin_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Flight deck cockpit tub shell", rings, "paint", thickness=0.006, smooth=True)

    # 2. Overhead RAF Interior Grey-Green Cabin Roof Liner & Transverse Roof Ribs (Y = 3.600 .. 4.555)
    # Halifax B.III has a solid metal roof crown above the side greenhouse windows (Z ~ 1.335..1.354 m).
    # Keep strictly inside the upper roof crown (Y <= 4.555, |X| <= 0.56) so it never pokes into the windscreen!
    roof_ys = [3.605, 3.74, 3.92, 4.10, 4.28, 4.44, 4.555]
    roof_rings = []
    n_rx = 15
    for ry in roof_ys:
        row = []
        for j in range(n_rx):
            u = -1.0 + 2.0 * j / (n_rx - 1)
            x_max = hull_outer_x(ry, 1.26, hull_bvh, skin_bvh) - 0.042
            x = u * min(0.555, x_max)
            tz = hull_top_z(x, ry, hull_bvh, skin_bvh)
            z_r = min(tz - 0.022, 1.326 - 0.048 * (u * u))
            row.append(_clamp_inside_hull(x, ry, z_r, hull_bvh, skin_bvh, margin=0.022))
        roof_rings.append(row)
    c.skin("Overhead cabin roof liner", roof_rings, "paint", thickness=0.006, smooth=True)

    # Structural transverse overhead roof ribs
    for ry in (3.76, 4.02, 4.28, 4.50):
        rib_pts = []
        for j in range(11):
            u = -1.0 + 2.0 * j / 10.0
            x_max = hull_outer_x(ry, 1.26, hull_bvh, skin_bvh) - 0.046
            x = u * min(0.540, x_max)
            tz = hull_top_z(x, ry, hull_bvh, skin_bvh)
            z_r = min(tz - 0.030, 1.318 - 0.048 * (u * u))
            rib_pts.append(_clamp_inside_hull(x, ry, z_r, hull_bvh, skin_bvh, margin=0.026))
        c.tube("Overhead cabin roof rib", rib_pts, .0070, "primer", 3)

    # 3. Forward Nose Firewall Bulkhead (Y = 5.060) sealing step-down to Navigator & Bomb-Aimer nose bay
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

    # Starboard forward step-down crawlway hatch leading to Halifax nose navigator/bomb-aimer station
    c.box("Bomb-aimer crawlway hatch frame", (0.290, fwd_y - 0.010, FLOOR_Z + 0.145), (.320, .022, .260), "frame", .004)
    c.box("Bomb-aimer crawlway dark recess", (0.290, fwd_y - 0.018, FLOOR_Z + 0.145), (.270, .010, .210), "doorway", .002)

    # 4. Aft Navigator / Wireless Companionway Bulkhead & Blackout Curtain Frame (Y = AFT_BULKHEAD_Y = 3.600)
    # Strictly inside s <= 4.60 so aft astrodome, dorsal turret, and fuselage exterior stay untouched!
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.010, 0.62, 0.80, 0.98, 1.14, 1.24, 1.30)
    aft_sb = []
    for z in aft_zs:
        ox = hull_outer_x(y_aft, z, hull_bvh, skin_bvh) - 0.036
        tz_c = hull_top_z(max(0.16, ox * 0.5), y_aft, hull_bvh, skin_bvh) - 0.036
        if z <= tz_c:
            aft_sb.append((max(0.20, ox), z))
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft navigator bulkhead", lip_aft, y_aft, .022, "paint", .004)

    # Companionway doorway recess & pleated matte-black RAF blackout curtain panels
    c.box("Aft companionway doorway frame", (0.0, y_aft + .026, 0.865), (.420, .024, .780), "primer", .005)
    c.box("Aft companionway dark recess", (0.0, y_aft + .035, 0.865), (.360, .010, .730), "doorway", .002)
    c.rod("Blackout curtain rail", (-0.310, y_aft + .054, 1.250), (0.310, y_aft + .054, 1.250), .0075, "brass", 12)
    for side, sfx in ((-1, "L"), (1, "R")):
        c.rod(f"Blackout curtain bracket {sfx}", (side * 0.300, y_aft + .018, 1.250),
              (side * 0.300, y_aft + .056, 1.250), .0065, "brass", 10)
        curt_rings = []
        for kz in range(7):
            zz = 0.480 + kz * (1.240 - 0.480) / 6.0
            row = []
            for kx in range(9):
                u = kx / 8.0
                x_base = side * (0.115 + u * 0.195)
                pleat_y = y_aft + 0.054 + 0.015 * math.sin(u * math.pi * 5.0)
                row.append((x_base, pleat_y, zz))
            curt_rings.append(row if side > 0 else list(reversed(row)))
        c.skin(f"Aft blackout curtain {sfx}", curt_rings, "curtain", thickness=0.005, smooth=True)
        c.box(f"Blackout curtain tieback {sfx}", (side * 0.215, y_aft + .062, 0.820), (.145, .024, .026), "webbing", .003)

    # Vertical Handley Page structural bulkhead stiffeners + Navigator station shelf & Marconi R1155 box on aft wall
    for bx in (-0.60, -0.40, 0.40, 0.60):
        z_max_s = min(1.24, hull_top_z(bx, y_aft + 0.03, hull_bvh, skin_bvh) - 0.055)
        h_s = max(0.24, z_max_s - (FLOOR_Z + 0.02))
        zc_s = FLOOR_Z + 0.02 + 0.5 * h_s
        ox_top = hull_outer_x(y_aft + 0.03, z_max_s, hull_bvh, skin_bvh) - 0.042
        if abs(bx) + 0.014 < ox_top:
            c.box("Aft bulkhead stiffener", (bx, y_aft + .026, zc_s), (.020, .016, h_s), "primer", .002)

    # Aft Navigator's Folding Chart Shelf & Anglepoise Lamp (Port aft wall, Y = 3.63..3.88)
    c.box("Navigator chart tabletop", (-0.500, 3.755, 0.780), (.360, .240, .022), "wood", .004)
    c.box("Navigator table fiddler rail", (-0.325, 3.755, 0.794), (.012, .240, .014), "wood", .002)
    c.rod("Navigator table leg", (-0.340, 3.845, FLOOR_Z + 0.008), (-0.340, 3.845, 0.772), .010, "primer", 12)
    c.box("Navigator plotting chart", (-0.495, 3.760, 0.793), (.280, .190, .004), "chart", 0.0)
    c.box("Navigator leather logbook", (-0.540, 3.690, 0.798), (.130, .095, .012), "leather", .003)
    c.disk("Navigator lamp base", (-0.650, 3.730, 0.798), .024, .014, "black", 16, (0, 0, 1))
    c.tube("Navigator lamp gooseneck", [
        (-0.650, 3.730, 0.804), (-0.640, 3.720, 0.920), (-0.575, 3.740, 0.975), (-0.512, 3.756, 0.936),
    ], .0060, "steel", 3)
    c.disk("Navigator lamp socket", (-0.516, 3.755, 0.946), .018, .022, "brass", 12, (0.3, 0.1, -1.0))
    c.disk("Navigator lamp shade", (-0.510, 3.757, 0.934), .024, .028, "black", 14, (0.3, 0.1, -1.0))

    # Aft Starboard Wireless Marconi R1155 Superhet Receiver & Brass Morse Key (Y = 3.63..3.88)
    c.box("Wireless desk tabletop", (0.500, 3.755, 0.775), (.350, .240, .022), "wood", .004)
    c.rod("Wireless desk leg", (0.340, 3.845, FLOOR_Z + 0.008), (0.340, 3.845, 0.768), .010, "primer", 12)
    c.box("Marconi R1155 receiver chassis", (0.520, 3.735, 0.915), (.230, .195, .250), "black", .007)
    c.disk("R1155 main tuning dial", (0.402, 3.755, 0.945), .046, .014, "alloy", 22, (1, 0, 0))
    c.disk("R1155 vernier knob", (0.402, 3.680, 0.885), .018, .014, "black", 16, (1, 0, 0))
    c.disk("R1155 band switch", (0.402, 3.790, 0.865), .016, .014, "brass", 14, (1, 0, 0))
    c.box("Morse key base", (0.365, 3.805, 0.794), (.058, .096, .014), "black", .003)
    c.rod("Morse key arm", (0.365, 3.765, 0.808), (0.365, 3.840, 0.815), .004, "brass", 10)
    c.disk("Morse key knob", (0.365, 3.844, 0.820), .012, .008, "black", 14, (0, 0, 1))

    # 5. Forward Night Matte-Black Anti-Glare Coaming Deck (Y = PANEL_Y .. 5.065)
    # Rises cleanly to meet the curved stepped windscreen foot so zero sky leaks under the windscreen sill!
    cowl_ys = [PANEL_Y + 0.004, 4.885, 4.945, 5.005, 5.055]
    cowl_rings = []
    n_cx = 17
    for cy in cowl_ys:
        t = (cy - (PANEL_Y + 0.004)) / (5.055 - (PANEL_Y + 0.004))
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            z_brow = 1.044 - 0.042 * (u * u)
            # Match windscreen foot arch: ~1.095 across center/pilot panes, tapering down at outer shoulders
            z_foot = 1.095 - 0.140 * (u * u)
            z_target = z_brow * (1.0 - t) + z_foot * t
            ox_c = hull_outer_x(cy, min(z_target, 1.02), hull_bvh, skin_bvh) - 0.036
            x = u * min(0.675, ox_c)
            tz = hull_top_z(x, cy, hull_bvh, skin_bvh)
            z_p = min(z_target, tz - 0.024)
            row.append(_clamp_inside_hull(x, cy, z_p, hull_bvh, skin_bvh, margin=0.030))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)

    # 6. Structural Handley Page Ring Formers, Sidewall Longerons, Rivets & Conduits (Y = 3.66..4.98)
    for side in (-1, 1):
        for yf in (3.72, 4.02, 4.32, 4.62, 4.92):
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.56, 0.68, 0.79):
                ox = hull_outer_x(yf, z, hull_bvh, skin_bvh)
                rib_pts.append(_clamp_inside_hull(side * max(0.58, ox - 0.036), yf, z, hull_bvh, skin_bvh, margin=0.034))
            c.tube("Fuselage ring former", rib_pts, .0085, "primer", 3)
            for px, _, pz in rib_pts[1:]:
                c.rivet("Former rivet", (px - side * .008, yf, pz), (-side, 0, .12), .0024, "fastener")

        for z_str in (0.780, 0.660, 0.540):
            str_pts = []
            for yf in (3.64, 3.92, 4.22, 4.52, 4.82, 5.02):
                ox = hull_outer_x(yf, z_str, hull_bvh, skin_bvh)
                str_pts.append(_clamp_inside_hull(side * max(0.56, ox - 0.035), yf, z_str, hull_bvh, skin_bvh, margin=0.032))
            c.tube("Fuselage sidewall longeron", str_pts, .0062, "frame", 3)

        # Hydraulic, pneumatic brake & oxygen conduit runs along lower sidewall + clamp saddles
        for j, mkey in enumerate(("rubber", "copper", "oxygen_blue" if side < 0 else "yellow")):
            pts = []
            zc = 0.495 + j * 0.019
            for yf in (3.65, 4.00, 4.35, 4.70, 5.00):
                ox = hull_outer_x(yf, zc, hull_bvh, skin_bvh)
                pts.append(_clamp_inside_hull(side * (ox - 0.034), yf, zc, hull_bvh, skin_bvh, margin=0.032))
            c.tube("Sidewall hydraulic conduit", pts, .0046, mkey, 2)
        for yf in (3.85, 4.30, 4.72):
            ox = hull_outer_x(yf, 0.514, hull_bvh, skin_bvh)
            c.box("Conduit clamp saddle", (side * (ox - 0.034), yf, 0.514), (.018, .016, .062), "steel", .002)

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
    for x_rib in (-0.62, -0.40, -0.16, 0.16, 0.40, 0.62):
        c.box("Floor stiffener channel", (x_rib, 4.335, FLOOR_Z + .006), (.020, 1.41, .014), "frame", 0.0)

    # Ribbed Rubber Walkways & Pilot Heel Mat (under Port Pilot pedals ONLY!)
    c.box("Center aisle rubber mat", (0.0, 4.10, FLOOR_Z + .010), (.280, .940, .008), "rubber", .002)
    c.box("Pilot rubber heel mat", (PILOT_X, 4.74, FLOOR_Z + .011), (.350, .460, .008), "rubber", .002)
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

    # 11. Iconic Cast Handley Page Single-Pilot Spectacle Control Column (`Stick`) (PORT PILOT ONLY!)
    _build_handley_page_spectacle_column(c, PILOT_X, 4.580, FLOOR_Z)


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
    """Twin cast Hiduminium RAF Rudder Pedals with heel trays & toe straps (Port Pilot ONLY)."""
    c.rod("Rudder torque crossbar", (sx - 0.180, py + 0.070, floor + 0.020),
          (sx + 0.180, py + 0.070, floor + 0.020), .011, "steel", 14)
    for s, slbl in ((-1, "L"), (1, "R")):
        px = sx + s * 0.118
        c.box(f"Rudder pillow block {slbl}", (sx + s * 0.172, py + 0.070, floor + 0.020),
              (.024, .038, .032), "frame", .003)
        c.rod(f"Rudder pedal arm {slbl}", (px, py + 0.070, floor + 0.020),
              (px, py, floor + 0.150), .010, "steel", 14)
        c.rod(f"Rudder return link {slbl}", (px + s * 0.022, py + 0.070, floor + 0.020),
              (px + s * 0.022, py + 0.008, floor + 0.138), .0060, "brass", 10)
        c.plate(f"RudderPedal{slbl}", [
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


def _build_handley_page_spectacle_column(c: HalifaxShowcaseCockpit, yx: float, yy: float, floor: float) -> None:
    """Iconic cast Handley Page Halifax single-pilot Spectacle Control Column (`Stick`) with
    Dunlop pneumatic hand-brake squeeze lever & central HP boss (Port side ONLY)."""
    c.box("HP column floor gimbal", (yx, yy, floor + 0.048), (.132, .132, .076), "frame", .009)
    c.disk("HP column boot collar", (yx, yy, floor + 0.088), .052, .013, "steel", 22, (0, 0, 1))
    n_rad, n_rings = 22, 13
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = floor + 0.090 + 0.084 * t
        r = (0.044 - 0.015 * t) + 0.0050 * math.sin(t * math.pi * 6.0)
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
    top_y = yy - 0.084
    top_z = floor + 0.415
    c.tube("Stick", [
        (yx, yy, floor + 0.096),
        (yx, yy - 0.020, floor + 0.200),
        (yx, yy - 0.052, floor + 0.305),
        (yx, top_y, top_z),
    ], .022, "alloy", 3)
    c.disk("HP column boss", (yx, top_y - 0.006, top_z), .042, .078, "frame", 24, (0, 1, 0))
    c.disk("HP medallion cap", (yx, top_y - 0.048, top_z), .027, .009, "brass", 22, (0, 1, 0))
    c.disk("HP medallion rim", (yx, top_y - 0.052, top_z), .016, .005, "black", 18, (0, 1, 0))

    # Handley Page open-top spectacle horn wheel (clear view of RAF Standard 6-Pack!)
    wy = top_y - 0.032
    horn_pts = []
    for k in range(25):
        ang = math.radians(-162.0 + 144.0 * k / 24.0)
        hx = yx + 0.154 * math.cos(ang)
        hz = top_z + 0.060 + 0.118 * math.sin(ang)
        horn_pts.append((hx, wy, hz))
    c.tube("HP spectacle wheel rim", horn_pts, .0135, "black", 4)
    for side in (-1, 1):
        c.rod("HP wheel spoke", (yx + side * 0.026, wy + 0.007, top_z - 0.005),
              (yx + side * 0.106, wy, top_z - 0.040), .011, "alloy", 14)
        grip_pts = [
            (yx + side * 0.145, wy, top_z + 0.006),
            (yx + side * 0.154, wy, top_z + 0.048),
            (yx + side * 0.147, wy, top_z + 0.092),
            (yx + side * 0.134, wy, top_z + 0.114),
        ]
        c.tube(f"HP spectacle grip {'R' if side > 0 else 'L'}", grip_pts, .0162, "rubber", 4)
        c.disk(f"HP grip cap {'R' if side > 0 else 'L'}",
               (yx + side * 0.134, wy, top_z + 0.120), .015, .009, "alloy", 16, (0, 0, 1))
    # RAF Dunlop pneumatic wheel-brake squeeze lever hinged beneath the Handley Page spoke + Bowden cable
    c.box("Dunlop brake pivot bracket", (yx + 0.032, wy - 0.004, top_z - 0.028), (.022, .020, .022), "steel", .003)
    c.tube("Dunlop pneumatic brake lever", [
        (yx + 0.032, wy - 0.006, top_z - 0.028),
        (yx + 0.062, wy - 0.015, top_z - 0.052),
        (yx + 0.096, wy - 0.017, top_z - 0.062),
    ], .0058, "alloy", 3)
    c.tube("Dunlop brake Bowden cable", [
        (yx + 0.022, top_y + 0.009, top_z - 0.030),
        (yx + 0.022, yy - 0.032, floor + 0.250),
        (yx + 0.020, yy + 0.006, floor + 0.100),
    ], .0042, "rubber", 3)


# ---------------------------------------------------------------------------
# Multi-Pane Halifax B.III Greenhouse Glazing (`ArmourPane`, `HoodPane`,
# `ArmourEdge`), Internal RAF Night Framing (`Inner *`), Center Windscreen
# Mullion Spine, Flush Sill Fairings & Eye Reference
# ---------------------------------------------------------------------------


def build_canopy(c: HalifaxShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]
    glass_bvh = ext["glass_bvh"]
    panes = ext["panes"]

    def inset_pt(p: Vector, amount: float = 0.0045) -> Vector:
        ctr = Vector((0.0, min(4.65, max(3.80, p.y)), 0.72))
        rad = p - ctr
        if rad.length > 0.02:
            return ctr + rad * ((rad.length - amount) / rad.length)
        return p.copy()

    def _subdivide_poly(pts: list[Vector], step: float = 0.055) -> list[tuple[float, float, float]]:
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
    front_outer_inset: dict[int, list[Vector]] = {}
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
            if pane["kind"] == "front_outer":
                front_outer_inset[pane["side"]] = in_vs
            base = len(hood_verts)
            hood_verts.extend(tuple(v) for v in in_vs)
            hood_faces.extend(tuple(base + idx for idx in f) for f in pane["faces"])

    # Exact 0.00 mm mount seam bridging ArmourPane <-> HoodPane at the port & starboard
    # windscreen corner post (every vertex sits at 4.5 mm from ExteriorGlass!)
    for side in (-1, 1):
        fi_vs = front_inner_inset[side]
        fo_vs = front_outer_inset[side]
        best_pair = min(
            ((a, b) for a in fi_vs for b in fo_vs),
            key=lambda ab: (ab[0] - ab[1]).length,
        )
        a_v, b_v = best_pair
        b2_v = min((v for v in fo_vs if (v - b_v).length > 0.015), key=lambda v: (v - a_v).length)
        base = len(hood_verts)
        hood_verts.extend([tuple(a_v), tuple(b_v), tuple(b2_v)])
        hood_faces.append((base, base + 1, base + 2))

    c.live.append(c.mesh("ArmourPane", armour_verts, armour_faces, "glass", smooth=False))
    c.live.append(c.mesh("HoodPane", hood_verts, hood_faces, "glass", smooth=True))

    # Laminated green windshield glass edge (`ArmourEdge`) along both front inner windscreens
    edge_verts: list[tuple[float, float, float]] = []
    edge_faces: list[tuple[int, int, int, int]] = []
    for pane, in_vs in inset_panes:
        if pane["kind"] != "front_inner":
            continue
        loop = _ordered_boundary_loop(in_vs, pane["faces"])
        if len(loop) < 3:
            continue
        e_ctr = Vector((pane["side"] * 0.30, 4.68, 0.90))
        inner_loop = [p + (e_ctr - p).normalized() * 0.014 for p in loop]
        ne = len(loop)
        base = len(edge_verts)
        edge_verts.extend([tuple(p) for p in loop] + [tuple(p) for p in inner_loop])
        edge_faces.extend([(base + i, base + (i + 1) % ne, base + (i + 1) % ne + ne, base + i + ne) for i in range(ne)])
    c.live.append(c.mesh("ArmourEdge", edge_verts, edge_faces, "armour_edge", smooth=False))

    # 2. Internal RAF Night Multi-Pane Greenhouse Framing (`Inner *`)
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
            # Split curved rails into halves so PCA section depth stays strictly <= 22 mm!
            mid_i = len(seg) // 2
            chunks = [seg[:mid_i + 1], seg[mid_i:]] if (len(seg) >= 4 and (seg[-1] - seg[0]).length > 0.30) else [seg]
            for c_idx, ch in enumerate(chunks):
                if len(ch) < 2 or (ch[-1] - ch[0]).length < 0.015:
                    continue
                pts = _subdivide_poly(ch, step=0.050)
                nm = f"Inner {pane['kind']}_{side_tag}_{s_idx}_{c_idx}"
                c.swept_section(
                    nm, pts, prof_use,
                    lambda p: (Vector((0.0, min(4.65, max(3.80, p.y)), 0.72)) - p).normalized(),
                    "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
                )
                shadows.append(c.tube(f"Canopy shadow {p_idx}_{s_idx}_{c_idx}", pts, .0058, "frame", 2))
                if pane["kind"] == "front_inner" and c_idx == 0 and len(pts) >= 4:
                    p_mid = Vector(pts[len(pts) // 2])
                    if 4.62 <= p_mid.y <= 5.02:
                        in_n = (Vector((0.0, 4.50, 0.72)) - p_mid).normalized()
                        p_sc = p_mid + in_n * 0.022
                        ox_sc = hull_outer_x(p_sc.y, p_sc.z, hull_bvh, skin_bvh)
                        tz_sc = hull_top_z(p_sc.x, p_sc.y, hull_bvh, skin_bvh)
                        if abs(p_sc.x) < ox_sc - 0.015 and p_sc.z < tz_sc - 0.015:
                            c.screw(tuple(p_sc), .0024, tuple(in_n))
        # Rubber weather seal along upper/side arch of front inner panes (strictly inside hull envelope)
        if pane["kind"] == "front_inner" and len(loop) >= 4:
            for seg in sides:
                if all(4.58 <= p.y <= 5.02 for p in seg):
                    seal_pts = _subdivide_poly(seg, step=0.060)
                    s_in = [
                        _clamp_inside_hull(
                            *(Vector(p) + (Vector((0.0, 4.50, 0.72)) - Vector(p)).normalized() * 0.016),
                            hull_bvh,
                            skin_bvh,
                            margin=0.020,
                        )
                        for p in seal_pts
                    ]
                    c.swept_section(f"Windscreen rubber seal {side_tag}", s_in, seal_prof,
                                    lambda p: (Vector((0.0, 4.50, 0.72)) - p).normalized(), "rubber", split_deg=35.0)

    # Center Windscreen Structural Mullion Spine & Header Bridge (between port & stbd inner posts X = +-0.115)
    # Runs all the way from roof header down into the forward anti-glare coaming behind the P.8 compass
    # so zero sky leaks through the exterior center windscreen post gap!
    spine_rings = []
    for k in range(15):
        sy_sp = 5.055 - k * (5.055 - 4.585) / 14.0
        tz_sp = hull_top_z(0.14, sy_sp, hull_bvh, skin_bvh) - 0.030
        if k == 0:
            tz_sp = min(tz_sp, 1.028)
        spine_rings.append([
            _clamp_inside_hull(-0.112, sy_sp, tz_sp - 0.005, hull_bvh, skin_bvh, margin=0.016),
            _clamp_inside_hull(0.0, sy_sp, tz_sp, hull_bvh, skin_bvh, margin=0.016),
            _clamp_inside_hull(0.112, sy_sp, tz_sp - 0.005, hull_bvh, skin_bvh, margin=0.016),
        ])
    c.skin("Center windscreen mullion spine", spine_rings, "frame", thickness=0.012, smooth=True)
    for sy_b in (4.920, 4.740):
        tz_b = hull_top_z(0.14, sy_b, hull_bvh, skin_bvh) - 0.036
        c.box("Center mullion stiffener bar", (0.0, sy_b, tz_b), (.210, .022, .016), "flange", 0.0)

    # Port Direct-Vision (DV) clear-vision sliding panel latch & rubber weather seal near pilot left shoulder
    ox_dv = hull_outer_x(4.420, 0.855, hull_bvh, skin_bvh) - 0.044
    c.box("DV window latch base", (-ox_dv, 4.420, 0.855), (.016, .052, .022), "steel", .002)
    c.rod("DV window sliding handle", (-ox_dv + 0.004, 4.408, 0.860),
          (-ox_dv + 0.026, 4.365, 0.878), .0045, "alloy", 10)

    # 3. Flush Watertight Canopy Sill Fairing Skirts & Rubber Weather Seals (Y = 5.060 back to 3.605)
    sill_ys = [5.055, 4.900, 4.700, 4.460, 4.180, 3.880, 3.605]
    for side, side_tag in ((-1, "L"), (1, "R")):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            z_ledge = 0.812 if sy < 4.90 else max(0.762, 0.812 - (sy - 4.90) * 0.25)
            ox_l = min(
                hull_outer_x(sy, z_ledge, hull_bvh, skin_bvh),
                hull_outer_x(sy, z_ledge - 0.015, hull_bvh, skin_bvh),
            )
            x_out = ox_l - 0.032
            x_mid = x_out - 0.040
            z_sh = z_ledge - 0.020
            ox_sh = hull_outer_x(sy, z_sh, hull_bvh, skin_bvh)
            x_in = min(x_mid, max(0.46, ox_sh - 0.036))
            z_bot = z_ledge - 0.120
            ox_b = hull_outer_x(sy, z_bot, hull_bvh, skin_bvh)
            x_drop = max(0.50, ox_b - 0.036)
            s_out.append((side * x_out, sy, z_ledge))
            s_mid.append((side * x_mid, sy, z_ledge))
            s_in.append((side * x_in, sy, z_sh))
            s_drop.append((side * x_drop, sy, z_bot))
        rows_s = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {side_tag}", rows_s, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys[1:]:
            zp = 0.818 if sy < 4.90 else max(0.768, 0.818 - (sy - 4.90) * 0.25)
            ox_p = min(
                hull_outer_x(sy, zp, hull_bvh, skin_bvh),
                hull_outer_x(sy, zp - 0.014, hull_bvh, skin_bvh),
            )
            pad_pts.append((side * (ox_p - 0.036), sy, zp))
        c.tube(f"Canopy sill seal rail {side_tag}", pad_pts, .0052, "rubber", 3)

    # 4. Heavy Bomber: NO Forward Reflector Gunsight!
    # Tiny 12x12 mm hidden eye-line reference quad flush on the inner port windscreen along
    # PILOT_EYE (+Y), hidden at runtime (`reflector.Visible = false`) in FighterCockpit.cs!
    hit_g, _, _, _ = glass_bvh.ray_cast(Vector(PILOT_EYE), Vector((0.0, 1.0, 0.0)), 2.0)
    y_ref = (float(hit_g.y) - 0.006) if hit_g is not None else 5.008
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
# Center & Starboard 4×4 Bristol Hercules XVI Radial Engine Matrix,
# Undercarriage & Flap Cluster, 3-Axis Trim Pod, P.4/P.8 Bowl Magnetic
# Compass & Overhead Eyebrow Switch / Warning-Lamp Panel
# ---------------------------------------------------------------------------


def build_panel(c: HalifaxShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # 1. Port Pilot Main Instrument Board (X in [-0.70, -0.075], uses HalifaxPanelCrackle so
    # *Crackle*/*Blind* centroid sits squarely ahead of PILOT_X = -0.300 -> angle ~ 20 deg << 25 deg!)
    y_pb = PANEL_Y + 0.024
    ox_p0 = min(0.700, hull_outer_x(y_pb, 0.755, hull_bvh, skin_bvh) - 0.044)
    ox_p1 = min(0.680, hull_outer_x(y_pb, 0.900, hull_bvh, skin_bvh) - 0.044)
    ox_p2 = min(0.625, hull_outer_x(y_pb, 1.010, hull_bvh, skin_bvh) - 0.046)
    pilot_outline = [
        (-ox_p0, 0.755), (-0.074, 0.755), (-0.074, 1.044),
        (-0.440, 1.038), (-ox_p2, 1.005), (-ox_p1, 0.900),
    ]
    c.plate("Pilot instrument board backing", pilot_outline, PANEL_Y, .022, "paint", .004)
    p_face = c.mesh("Pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in pilot_outline],
                    [tuple(range(len(pilot_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    # Center & Starboard Flight Engineer 4-Hercules Instrument Board (X in [-0.076, +0.70],
    # identical matte black crinkle PBR texture via `subpanel` material)
    stbd_outline = [
        (-0.076, 0.755), (ox_p0, 0.755), (ox_p1, 0.900),
        (ox_p2, 1.005), (0.440, 1.038), (0.110, 1.044), (-0.076, 1.044),
    ]
    c.plate("Engineer instrument board backing", stbd_outline, PANEL_Y, .022, "paint", .004)
    s_face = c.mesh("Engineer instrument board face", [(x, PANEL_Y - .002, z) for x, z in stbd_outline],
                    [tuple(range(len(stbd_outline)))], "subpanel")
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    # Overhanging Night matte-black glare-shield visor hood + rolled oxblood leather crash brow
    brow_pts = [
        (-ox_p2, 1.007), (-0.440, 1.042), (-0.300, 1.046), (0.0, 1.048),
        (0.300, 1.046), (0.440, 1.042), (ox_p2, 1.007),
    ]
    c.tube("Glare shield leather brow", [(x, PANEL_Y - .024, z + .004) for x, z in brow_pts], .010, "leather", 4)
    visor_front = [(x, PANEL_Y - .024, z + .002) for x, z in brow_pts]
    visor_back = [(x, PANEL_Y + .020, z + .002) for x, z in brow_pts]
    c.skin("Glare shield visor hood", [visor_front, visor_back], "black", thickness=0.005, smooth=True)

    # Structural panel stanchions anchoring instrument board to flight-deck floor
    for sx_s in (-0.580, -0.140, 0.140, 0.580):
        c.rod("Panel support strut", (sx_s, PANEL_Y + .020, 0.785),
              (sx_s, PANEL_Y + .020, FLOOR_Z + 0.015), .011, "frame", 12)
    c.box("Port lower switch apron", (-0.380, PANEL_Y + .015, 0.736), (.400, .020, .078),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))
    c.box("Starboard lower switch apron", (0.390, PANEL_Y + .015, 0.736), (.400, .020, .078),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))

    # 2. Shock-Mounted RAF Standard 6-Pack Blind-Flying Panel (centered dead-on PILOT_X = -0.300!)
    blind_outline = [
        (-0.486, 0.848), (-0.114, 0.848), (-0.110, 0.874), (-0.110, 1.018),
        (-0.136, 1.032), (-0.464, 1.032), (-0.486, 1.010),
    ]
    c.plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .010, .010, "rubber", .002)
    c.plate("Blind-flying sub-panel backing", blind_outline, BLIND_Y, .016, "subpanel", .0025)
    b_face = c.mesh("Blind-flying sub-panel face", [(x, BLIND_Y - .0015, z) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    for sx, sz in ((-0.474, 0.862), (-0.468, 1.018), (-0.124, 1.018), (-0.124, 0.862)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - .005, sz), .0070, .010, "rubber", 14)
        c.screw((sx, BLIND_Y - .011, sz), .0026)

    # RAF Standard 6-Pack centered on PILOT_X = -0.300:
    blind_dials = (
        ("Airspeed", -0.398, 0.982, 0.036, "needle", "frame"),
        ("Horizon", -0.300, 0.984, 0.039, "horizon", "frame"),
        ("Climb", -0.202, 0.982, 0.034, "needle", "frame"),
        ("Altitude", -0.398, 0.896, 0.036, None, "frame"),
        ("Direction", -0.300, 0.896, 0.037, "card", "frame"),
        ("TurnBank", -0.202, 0.896, 0.034, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat)

    # Dual RAF Sensitive Altimeter needles (100 ft main + 1000 ft inset)
    c.face("Altimeter thousands inset", (-0.398, BLIND_Y - .009, 0.883), 0.0110, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.398, BLIND_Y - .0125, 0.883), 0.0100, .0008)
    c.needle("NeedleAltitude", (-0.398, BLIND_Y - .0145, 0.896), 0.032, .0015)
    c.disk("Altimeter center cap", (-0.398, BLIND_Y - .016, 0.896), .0034, .002, "black", 14)

    # Live SlipBall in RAF Reid & Sigrist Turn & Slip inclinometer
    c.live.append(c.disk("SlipBall", (-0.202, BLIND_Y - .017, 0.883), .0036, .005, "ink", 18))

    # Yellow Handley Page Halifax B.III LV907 "NP-F" Limits placard beneath blind-flying sub-panel
    c.placard_front("Limits", -0.300, PANEL_Y - .005, 0.830, 0.205, 0.023)

    # Undercarriage Live Indicator Lamp Box (Port outboard, X = -0.570, Z = 0.940)
    c.box("Undercarriage indicator box", (-0.570, PANEL_Y - .013, 0.940), (.110, .026, .054), "frame", .004)
    c.placard_front("Undercarriage", -0.570, PANEL_Y - .028, 0.955, 0.092, 0.020)
    for gx, gname, gmat in (
        (-0.598, "GearDownLeft", "green"),
        (-0.570, "GearUp", "red"),
        (-0.542, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .027, 0.927), .0082, .005, "steel", 18)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .030, 0.927), .0058, .006, gmat, 18))

    # Port Flap & Hydraulic Indicator Gauge (X = -0.570, Z = 0.856)
    c.instrument("PortFlapInd", -0.570, PANEL_Y - .002, 0.856, 0.027, None, tile="FlapInd", flange_mat="frame")

    # AP 1719C Fig. 1 pilot oxygen-flow meter, brakes/supply, air-temp & auto-pilot pressure/trim
    pilot_new = (
        ("OxygenFlow", -0.625, 0.782, 0.017, None, "OxygenFlow", "frame"),
        ("BrakePress", -0.565, 0.782, 0.017, None, "BrakePress", "frame"),
        ("AirTemp", -0.505, 0.782, 0.017, None, "AirTemp", "frame"),
        ("AutopilotPress", -0.445, 0.782, 0.017, None, "AutopilotPress", "frame"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in pilot_new:
        c.instrument(name, ix, PANEL_Y - .002, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # Pilot 3-Axis Trim Indicator Pod beneath yellow limits placard (X = -0.300, Z = 0.788)
    c.box("Trim indicator pod", (-0.300, PANEL_Y - .015, 0.788), (.184, .042, .050), "frame", .005)
    c.instrument("PitchTrim", -0.352, PANEL_Y - .038, 0.788, 0.019, "needle", flange_mat="frame")
    c.instrument("RollTrim", -0.300, PANEL_Y - .038, 0.788, 0.019, "needle", flange_mat="frame")
    c.instrument("YawTrim", -0.248, PANEL_Y - .038, 0.788, 0.019, "needle", flange_mat="frame")

    # 3. CENTER & STARBOARD 4×4 BRISTOL HERCULES XVI RADIAL ENGINE GAUGE MATRIX (X in [-0.06, +0.34])
    # Columns: Hercules #1 (-0.012), Hercules #2 (+0.078), Hercules #3 (+0.168), Hercules #4 (+0.258)
    # Rows: RPM 0-3500 (1.002), Boost -4..+20 psi (0.942), CHT 0-300 C (0.882), Oil Temp 0-120 C (0.822)
    eng_xs = (-0.012, 0.078, 0.168, 0.258)
    for idx_e, ex in enumerate(eng_xs, start=1):
        c.instrument(f"Rpm{idx_e}", ex, PANEL_Y - .002, 0.998, 0.020, "needle", tile=f"Rpm{idx_e}", flange_mat="frame")
        c.instrument(f"Boost{idx_e}", ex, PANEL_Y - .002, 0.946, 0.020, "needle", tile=f"Boost{idx_e}", flange_mat="oxide")
        c.instrument(f"Coolant{idx_e}", ex, PANEL_Y - .002, 0.894, 0.020, "needle", tile=f"Coolant{idx_e}", flange_mat="frame")
        c.instrument(f"OilTemp{idx_e}", ex, PANEL_Y - .002, 0.842, 0.020, "needle", tile=f"OilTemp{idx_e}", flange_mat="frame")
        c.instrument(f"EngineOilPress{idx_e}", ex, PANEL_Y - .002, 0.790, 0.020, None, tile="OilPress", flange_mat="frame")
    c.box("Engine matrix divider L", (-0.064, PANEL_Y - .004, 0.894), (.007, .008, .276), "alloy", .001)
    c.box("Engine matrix divider R", (0.310, PANEL_Y - .004, 0.894), (.007, .008, .276), "alloy", .001)

    # 4. Starboard Flight Engineer Systems & Fuel Contents Panel Bank (X in [+0.35, +0.64])
    eng_dials = (
        # Four fuel-contents gauges (outboard/inboard port & starboard) on the Engineer panel (AP 1719C Fig. 3)
        ("FuelQtyPort", 0.375, 0.982, 0.022, None, "FuelQty", "frame"),
        ("FuelQtyPortIn", 0.455, 0.982, 0.022, None, "FuelQty", "frame"),
        ("FuelQtyStbd", 0.535, 0.982, 0.022, None, "FuelQty", "frame"),
        ("FuelQtyStbdIn", 0.615, 0.982, 0.022, None, "FuelQty", "frame"),
        ("StbdFlapInd", 0.375, 0.914, 0.022, None, "FlapInd", "frame"),
        ("StbdVoltsAmps", 0.455, 0.914, 0.022, None, "VoltsAmps", "frame"),
        ("AuxVolts", 0.535, 0.914, 0.022, None, "VoltsAmps", "frame"),
        ("AuxFuel", 0.615, 0.914, 0.022, None, "FuelQty", "frame"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in eng_dials:
        c.instrument(name, ix, PANEL_Y - .002, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # Flight Engineer lower Hercules cooling-gill, oil-dilution & fuel-booster switch strip
    c.box("Engineer panel switch plate", (0.468, PANEL_Y - .010, 0.816), (.260, .020, .050), "black", .004)
    for k in range(8):
        sx = 0.356 + k * 0.032
        c.disk("Engineer switch nut", (sx, PANEL_Y - .021, 0.816), .0050, .005, "steel", 14)
        c.rod("Engineer toggle dolly", (sx, PANEL_Y - .023, 0.816),
              (sx, PANEL_Y - .036, 0.824 if k % 2 == 0 else 0.808), .0020, "alloy", 10)
        if k < 4:
            c.box("Booster coil switch guard", (sx, PANEL_Y - .028, 0.820), (.013, .015, .020), "red", .002)

    # 5. Iconic RAF P.4 / P.8 Bowl Magnetic Compass on Forward Bracket (X = 0.0, clear of port pilot sightline!)
    comp_x, comp_y, comp_z = 0.0, 4.785, 1.096
    c.rod("Compass mounting post", (comp_x, comp_y + 0.010, 1.036), (comp_x, comp_y, comp_z - 0.030), .0085, "frame", 14)
    c.box("Compass anti-vibration tray", (comp_x, comp_y, comp_z - 0.032), (.076, .076, .013), "alloy", .003)
    c.disk("P8 compass bowl", (comp_x, comp_y, comp_z), .036, .050, "black", 24, (0, 0, 1))
    c.disk("P8 compass grid ring", (comp_x, comp_y, comp_z + 0.026), .038, .009, "brass", 24, (0, 0, 1))
    c.face("P8 compass card", (comp_x, comp_y - 0.035, comp_z), .022, "Compass")
    c.covers.append(c.face("P8 compass glass", (comp_x, comp_y - 0.038, comp_z), .021))

    # 6. OVERHEAD EYEBROW SWITCH & WARNING-LAMP PANEL (tucked neatly under windscreen roof header!)
    # Y = 4.620, Z = 1.278 -> 158 mm above PILOT_EYE (Z = 1.120) and 320 mm forward, cleanly inside roof (Z = 1.335)!
    oh_y = 4.610
    oh_z = 1.274
    c.box("Overhead eyebrow switch box", (0.0, oh_y, oh_z), (.560, .092, .042), "frame", .006)
    c.box("Overhead eyebrow faceplate", (0.0, oh_y - .045, oh_z), (.540, .007, .034), "black", .002)
    for ox_b in (-0.230, -0.080, 0.080, 0.230):
        tz_b = hull_top_z(ox_b, oh_y, hull_bvh, skin_bvh) - 0.024
        c.rod("Overhead eyebrow strut", (ox_b, oh_y, oh_z + 0.018), (ox_b, oh_y, tz_b), .0060, "frame", 10)
    c.placard_front("Overhead", 0.0, oh_y - .050, oh_z + .009, 0.245, 0.014)

    # Port overhead: 8× Bristol Hercules XVI Magneto switches (pairs for Engines 1-4)
    for k in range(8):
        mx = -0.252 + k * 0.021
        c.disk("Overhead magneto nut", (mx, oh_y - .050, oh_z - 0.005), .0042, .005, "steel", 12)
        c.rod("Overhead magneto toggle", (mx, oh_y - .052, oh_z - 0.005),
              (mx, oh_y - .063, oh_z - 0.012 if k % 2 == 0 else oh_z + 0.002), .0020, "alloy", 10)

    # Center overhead: Guarded Starter / Cooling Gills / De-Icer Warning Lamps
    for k, (lx, lcol) in enumerate((
        (-0.056, "amber"), (-0.019, "green"), (0.019, "red"), (0.056, "amber"),
    )):
        c.disk(f"Overhead warning lamp bezel {k}", (lx, oh_y - .050, oh_z - 0.006), .0084, .005, "steel", 16)
        c.disk(f"Overhead warning lamp {k}", (lx, oh_y - .054, oh_z - 0.006), .0060, .007, lcol, 16)

    # Starboard overhead: Bomb Doors, Emergency Jettison & Red Master Alarm Guarded Switches
    for k in range(6):
        tx = 0.106 + k * 0.028
        c.disk("Overhead bomb switch nut", (tx, oh_y - .050, oh_z - 0.005), .0044, .005, "steel", 12)
        c.rod("Overhead bomb toggle", (tx, oh_y - .052, oh_z - 0.005),
              (tx, oh_y - .063, oh_z - 0.011), .0020, "alloy", 10)
        if k in (0, 1, 4, 5):
            c.box("Overhead switch guard", (tx, oh_y - .056, oh_z - 0.005),
                  (.011, .013, .016), "red" if k >= 4 else "yellow", .002)

    # Port Windscreen Wiper Actuator Motor mounted cleanly under upper windscreen header
    wx, wy = -0.300, 4.700
    tz_w = hull_top_z(wx, wy, hull_bvh, skin_bvh)
    wz = tz_w - 0.048
    c.box("Windscreen wiper motor", (wx, wy, wz), (.056, .048, .032), "black", .005)
    c.rod("Windscreen wiper drive shaft", (wx, wy + 0.020, wz + 0.003),
          (wx, wy + 0.042, wz + 0.006), .0050, "steel", 10)
    c.rod("Windscreen wiper bracket", (wx, wy - 0.006, wz + 0.012),
          (wx, wy - 0.014, tz_w - 0.022), .0055, "frame", 10)


# ---------------------------------------------------------------------------
# Central Handley Page 4-Hercules Control Pedestal (4× Throttles with
# Spherical RAF Knobs, 4× Constant-Speed Prop RPM Levers, 4× Red Prop
# Feathering & 4× Graviner Fire-Extinguisher Buttons, Hydraulic Undercarriage
# & Flap Selectors, Bomb-Jettison & Master Fuel Cut-Off Controls, Large Spoked
# 3-Axis Trim Wheels), Port Pilot Console (R1155/T1154 Radio/Intercom, RAF Mk
# VIII Oxygen Regulator & Hose, Dunlop Pneumatic Brake Lever, Emergency Flare
# Chute & Chart Pocket), & Starboard Flight Engineer Electrical/Fuel-Management
# Vertical Panel (6× Tank Selector Cocks, 24V Bus Voltmeter/Ammeter, Guarded
# Circuit Breakers & Emergency Hydraulic Hand Pump)
# ---------------------------------------------------------------------------


def build_consoles(c: HalifaxShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # =========================================================================
    # 1. CENTRAL HANDLEY PAGE 4-HERCULES CONTROL PEDESTAL
    #    (X in [-0.132, +0.132], Y = 4.34 .. 4.79, rising from FLOOR_Z = 0.440 to Z = 0.810)
    # =========================================================================
    c.box("HP pedestal lower base", (0.0, 4.565, 0.595), (.242, .440, .310), "paint", .009)
    c.box("HP pedestal upper housing", (0.0, 4.575, 0.752), (.264, .448, .106), "frame", .009)
    c.box("HP pedestal top deck", (0.0, 4.575, 0.808), (.248, .432, .011), "black", .003)
    for side, side_tag in ((-1, "L"), (1, "R")):
        c.box(f"Pedestal floor flange {side_tag}",
              (side * 0.134, 4.565, FLOOR_Z + 0.024), (.026, .400, .032), "primer", .003)
        for fy in (4.39, 4.565, 4.74):
            c.disk(f"Pedestal floor bolt {side_tag}",
                   (side * 0.138, fy, FLOOR_Z + 0.042), .0050, .006, "alloy", 6, (0, 0, 1))

    # Brushed Hiduminium Slotted 4-Hercules Quadrant Gate Plate (Y = 4.52 .. 4.76)
    c.box("Hercules quadrant housing", (0.0, 4.645, 0.828), (.242, .236, .034), "frame", .006)
    c.box("Hercules quadrant gate plate", (0.0, 4.645, 0.847), (.228, .222, .008), "alloy", .002)

    # 1a. 4-Lever Bristol Hercules XVI Throttle Quadrant (Port side X = -0.096 .. -0.030 — spherical RAF knobs!)
    for idx_t, tx in enumerate((-0.096, -0.074, -0.052, -0.030), start=1):
        c.box(f"Throttle slot {idx_t}", (tx, 4.645, 0.852), (.0065, .174, .006), "black", .0015)
        c.tube(f"Throttle lever {idx_t}", [
            (tx, 4.648, 0.850), (tx, 4.664, 0.916), (tx, 4.678, 0.958),
        ], .0048, "steel", 3)
        c.knob_sculpted(f"Throttle spherical knob {idx_t}", tx, 4.680, 0.966, .0115, .0115, .0115, "black")
        c.disk(f"Throttle collar {idx_t}", (tx, 4.670, 0.934), .0066, .007, "brass", 16, (0, 0, 1))
        # Red hydraulic Propeller Feathering push-button right ahead of each Hercules throttle
        c.disk(f"Prop feather bezel {idx_t}", (tx, 4.736, 0.853), .0076, .005, "steel", 16, (0, 0, 1))
        c.disk(f"Prop feather button {idx_t}", (tx, 4.736, 0.858), .0056, .008, "red", 16, (0, 0, 1))

    # 1b. 4-Lever Constant-Speed Prop RPM Quadrant (Center X = -0.004 .. +0.050 — tapered RAF paddle grips!)
    for idx_p, px_l in enumerate((-0.004, 0.014, 0.032, 0.050), start=1):
        c.box(f"RPM pitch slot {idx_p}", (px_l, 4.640, 0.852), (.0055, .152, .006), "black", .0015)
        c.rod(f"RPM pitch lever {idx_p}", (px_l, 4.630, 0.850), (px_l, 4.642, 0.924), .0038, "alloy", 12)
        c.box(f"RPM pitch paddle {idx_p}", (px_l, 4.644, 0.932), (.010, .015, .016), "black", .002)
        # Red Graviner Engine Fire-Extinguisher push-button ahead of RPM levers
        c.disk(f"Fire extinguisher bezel {idx_p}", (px_l, 4.736, 0.853), .0072, .005, "brass", 16, (0, 0, 1))
        c.disk(f"Fire extinguisher button {idx_p}", (px_l, 4.736, 0.858), .0052, .008, "red", 16, (0, 0, 1))

    # 1c. 4× Master Fuel Cut-Off & Slow-Running Controls (Starboard edge of gate X = +0.072 .. +0.105)
    for idx_c, cx_l in enumerate((0.072, 0.083, 0.094, 0.105), start=1):
        c.box(f"Master cock slot {idx_c}", (cx_l, 4.636, 0.852), (.0046, .130, .006), "black", .0015)
        c.rod(f"Master cock lever {idx_c}", (cx_l, 4.616, 0.850), (cx_l, 4.624, 0.910), .0032, "steel", 10)
        c.knob_sculpted(f"Master cock knob {idx_c}", cx_l, 4.626, 0.916, .0052, .0052, .0065, "red")

    # Quadrant friction lock star-wheel on port cheek + Quadrant etched placard
    c.disk("Quadrant friction wheel", (-0.136, 4.645, 0.828), .022, .011, "black", 20, (1, 0, 0))
    c.disk("Quadrant friction nut", (-0.144, 4.645, 0.828), .0080, .005, "brass", 14, (1, 0, 0))
    c.placard_console("Quadrant", 0.0, 4.504, 0.816, 0.032, 0.214, side=0)

    # 1d. Undercarriage & Flap Hydraulic Selector Gate + Bomb-Jettison Red T-Handle (Y = 4.36 .. 4.49)
    c.box("Hydraulic selector deck", (0.0, 4.422, 0.822), (.226, .122, .024), "frame", .005)
    c.box("Hydraulic selector faceplate", (0.0, 4.422, 0.836), (.212, .108, .006), "black", .002)
    c.disk("Undercarriage selector bezel", (-0.070, 4.450, 0.841), .0085, .005, "steel", 16, (0, 0, 1))
    c.rod("Undercarriage selector lever", (-0.070, 4.450, 0.843), (-0.070, 4.466, 0.886), .0044, "steel", 12)
    c.disk("Undercarriage wheel knob", (-0.070, 4.468, 0.892), .0145, .010, "rubber", 20, (1, 0, 0))
    c.box("Undercarriage safety gate", (-0.070, 4.448, 0.854), (.020, .026, .024), "red", .002)
    c.disk("Flap selector bezel", (-0.015, 4.450, 0.841), .0085, .005, "steel", 16, (0, 0, 1))
    c.rod("Flap selector lever", (-0.015, 4.450, 0.843), (-0.015, 4.436, 0.880), .0042, "steel", 12)
    c.box("Flap airfoil knob", (-0.015, 4.434, 0.884), (.026, .016, .0065), "yellow", .002)
    c.box("Bomb jettison housing", (0.062, 4.422, 0.848), (.076, .086, .028), "yellow", .004)
    c.rod("Bomb jettison stem", (0.062, 4.422, 0.858), (0.062, 4.422, 0.908), .0056, "steel", 12)
    c.rod("Bomb jettison T-handle", (0.062, 4.392, 0.905), (0.062, 4.452, 0.905), .0085, "red", 16)
    for k, ax in enumerate((-0.070, -0.042, -0.014)):
        c.disk(f"Hydraulic master nut {k}", (ax, 4.394, 0.841), .0046, .004, "steel", 12, (0, 0, 1))
        c.rod(f"Hydraulic master toggle {k}", (ax, 4.394, 0.843), (ax, 4.400, 0.860), .0020, "alloy", 10)

    # 1e. Large Spoked RAF 3-Axis Trim Handwheels on Central Pedestal
    ew_x, ew_y, ew_z = -0.146, 4.460, 0.742
    c.disk("Elevator trim hub", (ew_x + 0.013, ew_y, ew_z), .014, .028, "steel", 16, (1, 0, 0))
    ew_pts = [(ew_x, ew_y + 0.080 * math.cos(math.tau * i / 36),
               ew_z + 0.080 * math.sin(math.tau * i / 36)) for i in range(37)]
    c.tube("Elevator trim wheel", ew_pts, .0085, "black", 3)
    for idx in (0, 9, 18, 27):
        c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z), ew_pts[idx], .0046, "steel", 10)
    aw_x, aw_y, aw_z = 0.146, 4.460, 0.742
    c.disk("Aileron trim hub", (aw_x - 0.013, aw_y, aw_z), .013, .028, "steel", 16, (1, 0, 0))
    aw_pts = [(aw_x, aw_y + 0.058 * math.cos(math.tau * i / 32),
               aw_z + 0.058 * math.sin(math.tau * i / 32)) for i in range(33)]
    c.tube("Aileron trim wheel", aw_pts, .0075, "black", 3)
    for idx in (0, 8, 16, 24):
        c.rod("Aileron trim spoke", (aw_x, aw_y, aw_z), aw_pts[idx], .0042, "steel", 10)
    rw_y, rw_z = 4.336, 0.742
    c.disk("Rudder trim hub", (0.0, rw_y + 0.013, rw_z), .014, .026, "brass", 16, (0, 1, 0))
    rw_pts = [(0.052 * math.cos(math.tau * i / 32), rw_y,
               rw_z + 0.052 * math.sin(math.tau * i / 32)) for i in range(33)]
    c.tube("Rudder trim wheel", rw_pts, .0072, "black", 3)
    for idx in (0, 8, 16, 24):
        c.rod("Rudder trim spoke", (0.0, rw_y, rw_z), rw_pts[idx], .0040, "steel", 10)

    # =========================================================================
    # 2. PORT & STARBOARD SIDEWALL CONSOLE SHELVES (Y = 3.92 .. 4.78, Z_top = 0.735)
    # =========================================================================
    con_ys = [3.92, 4.20, 4.49, 4.78]
    for side, sfx, ix, z_top, z_bot in (
        (-1, "Port", 0.575, 0.735, 0.570),
        (1, "Starboard", 0.555, 0.735, 0.570),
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
    #    - Dunlop Pneumatic Brake Parking Lever & Valve Block
    #    - Emergency Flare Chute & Signal Cartridge Rack
    #    - RAF Mk VIII Oxygen Regulator & Corrugated Rubber Hose
    #    - Riveted Alloy & Leather Pilot Chart Pocket
    # =========================================================================
    c.box("Radio intercom switchbox", (-0.655, 4.655, 0.764), (.132, .165, .050), "frame", .006)
    c.box("Radio intercom faceplate", (-0.655, 4.655, 0.791), (.118, .150, .007), "black", .002)
    c.placard_console("Radio", -0.655, 4.535, 0.742, 0.040, 0.130, side=0)
    c.disk("Intercom selector dial", (-0.638, 4.678, 0.798), .020, .011, "black", 20, (0, 0, 1))
    c.box("Intercom selector bar", (-0.638, 4.678, 0.805), (.034, .007, .007), "alloy", .0015)
    c.disk("Intercom volume knob", (-0.638, 4.626, 0.798), .014, .011, "black", 18, (0, 0, 1))
    for jy in (4.605, 4.642, 4.678):
        c.disk("Intercom headset jack", (-0.690, jy, 0.797), .0070, .007, "brass", 14, (0, 0, 1))
    c.tube("Intercom headset cord", [
        (-0.690, 4.642, 0.800), (-0.706, 4.575, 0.785), (-0.712, 4.480, 0.760), (-0.700, 4.380, 0.742),
    ], .0040, "rubber", 3)

    # Dunlop Pneumatic Brake Lever & Pressure Valve Block (Y = 4.37 .. 4.49)
    c.box("Pneumatic brake valve block", (-0.652, 4.430, 0.760), (.102, .104, .044), "steel", .004)
    c.disk("Pneumatic brake gland", (-0.652, 4.430, 0.786), .015, .013, "brass", 18, (0, 0, 1))
    c.rod("Pneumatic brake lever", (-0.652, 4.430, 0.790), (-0.652, 4.400, 0.875), .0062, "steel", 12)
    c.knob_sculpted("Pneumatic brake grip", -0.652, 4.396, 0.882, .0102, .0102, .014, "red")

    # Emergency Flare Chute & Signal Cartridge Rack (Y = 4.18 .. 4.34)
    c.box("Emergency flare chute base", (-0.660, 4.260, 0.754), (.114, .136, .044), "frame", .005)
    c.disk("Flare chute tube", (-0.674, 4.274, 0.802), .024, .056, "steel", 18, (0, 0, 1))
    c.disk("Flare chute cap", (-0.674, 4.274, 0.833), .026, .009, "yellow", 18, (0, 0, 1))
    for k, cy_f in enumerate((4.212, 4.234, 4.256)):
        c.disk(f"Signal cartridge {k}", (-0.620, cy_f, 0.795), .0092, .034,
               ("red", "green", "yellow")[k], 14, (0, 0, 1))

    # RAF Mk VIII Oxygen Regulator & Corrugated Rubber Hose (Y = 3.96 .. 4.14)
    c.box("Pilot oxygen regulator", (-0.665, 4.050, 0.774), (.122, .134, .072), "oxygen_blue", .007)
    c.disk("Pilot oxygen flow valve", (-0.600, 4.050, 0.774), .016, .011, "green", 18, (1, 0, 0))
    c.disk("Pilot oxygen gauge bezel", (-0.600, 4.090, 0.782), .015, .007, "steel", 18, (1, 0, 0))
    c.tube("Pilot corrugated oxygen hose", [
        (-0.665, 3.982, 0.768), (-0.688, 3.915, 0.752), (-0.704, 3.820, 0.754), (-0.708, 3.710, 0.768),
    ], .0088, "rubber", 4)
    c.box("Pilot oxygen hose clip", (-0.720, 3.710, 0.768), (.056, .042, .034), "frame", .003)

    # Riveted Hiduminium & Oxblood Leather Pilot Chart Pocket along Port Sidewall (Y = 4.35..4.55)
    ox_map = hull_outer_x(4.450, 0.785, hull_bvh, skin_bvh) - 0.068
    c.box("Port pilot chart pocket", (-ox_map, 4.450, 0.782), (.028, .185, .070), "alloy", .004)
    c.box("Port chart pocket flap", (-ox_map + 0.011, 4.450, 0.814), (.011, .172, .016), "leather", .003, smooth=True)

    # =========================================================================
    # 4. STARBOARD FLIGHT ENGINEER ELECTRICAL & FUEL-MANAGEMENT VERTICAL PANEL
    #    - 6× Colour-Coded Fuel Tank Selector Cocks (Wing Tanks 1-6 + X-Feed)
    #    - 24V Bus Voltmeter/Ammeter & Fuel/Hydraulic Dials facing port (-X)
    #    - Guarded 4×5 Electrical Circuit-Breaker Bank
    #    - Emergency Hydraulic Hand Pump & Flight Engineer Oxygen Regulator
    # =========================================================================
    ox_eng = min(hull_outer_x(4.65, 0.94, hull_bvh, skin_bvh) - 0.062, 0.672)
    c.box("Flight engineer vertical board", (ox_eng, 4.310, 0.844), (.022, .690, .188), "subpanel", .005)
    c.box("Flight engineer board frame", (ox_eng + 0.010, 4.310, 0.844), (.014, .706, .204), "frame", .004)
    c.placard_console("Engineer", 0.640, 4.715, 0.742, 0.040, 0.144, side=0)

    # 24V Bus Voltmeter/Ammeter & Fuel/Hydraulic Dials mounted facing port (-X) on Flight Engineer wall board
    for dy, tile_k, dname in (
        (4.590, "VoltsAmps", "Engineer voltmeter"),
        (4.490, "FuelQty", "Engineer fuel totaliser"),
        (4.390, "FlapInd", "Engineer hydraulic gauge"),
    ):
        c.disk(f"{dname} bezel", (ox_eng - 0.014, dy, 0.885), .031, .012, "black", 22, (1, 0, 0))
        c.face_side(f"{dname} dial", (ox_eng - 0.021, dy, 0.885), .026, tile_k, facing_x=-1.0)

    # 6× Authentic Halifax Red/Yellow Fuel Tank Selector Cocks (Wing Tanks 1-6 + Cross-Feed)
    for idx_v, (vy, vz, vcol) in enumerate((
        (4.265, 0.885, "red"), (4.170, 0.885, "red"), (4.075, 0.885, "red"),
        (4.265, 0.805, "red"), (4.170, 0.805, "yellow"), (4.075, 0.805, "red"),
    ), start=1):
        c.disk(f"Fuel tank cock boss {idx_v}", (ox_eng - 0.015, vy, vz), .015, .011, "brass", 18, (1, 0, 0))
        c.box(f"Fuel tank cock handle {idx_v}", (ox_eng - 0.026, vy, vz), (.010, .042, .010), vcol, .003)
        c.disk(f"Fuel tank cock nut {idx_v}", (ox_eng - 0.033, vy, vz), .0048, .005, "steel", 12, (1, 0, 0))

    # Copper & yellow fuel-manifold plumbing pipes along Flight Engineer panel base
    for j, vx in enumerate((0.585, 0.570)):
        c.tube(f"Engineer fuel pipe {j}", [
            (vx, 3.940, 0.742), (vx, 4.220, 0.742), (vx, 4.500, 0.742), (vx, 4.760, 0.742),
        ], .0056, "copper" if j == 0 else "yellow", 3)

    # Guarded Electrical 4×5 Circuit-Breaker & Fuse Panel on Forward Starboard Console (Y = 4.44 .. 4.66)
    c.box("Engineer breaker chassis", (0.640, 4.550, 0.764), (.132, .210, .048), "frame", .007)
    c.box("Engineer breaker Bakelite", (0.640, 4.550, 0.790), (.120, .196, .007), "black", .002)
    for row_i, rx in enumerate((0.600, 0.626, 0.652, 0.678)):
        for col_i in range(5):
            by = 4.472 + col_i * 0.039
            c.disk("Breaker collar", (rx, by, 0.796), .0062, .005, "steel", 14, (0, 0, 1))
            c.disk("Breaker plunger", (rx, by, 0.801), .0042, .009, "black", 12, (0, 0, 1))
            c.disk("Breaker cap", (rx, by, 0.807), .0030, .003,
                   "red" if (row_i == 0 and col_i in (0, 3)) else "ink", 10, (0, 0, 1))
        c.tube("Breaker guard rail", [
            (rx - 0.009, 4.460, 0.793), (rx - 0.009, 4.464, 0.812),
            (rx - 0.009, 4.636, 0.812), (rx - 0.009, 4.640, 0.793),
        ], .0019, "steel", 2)

    # Starboard Emergency Hydraulic Hand Pump & Flight Engineer Oxygen Regulator (Y = 3.96 .. 4.38)
    c.box("Engineer hydraulic hand pump", (0.620, 4.265, 0.762), (.054, .112, .048), "alloy", .005)
    c.rod("Engineer hand pump handle", (0.620, 4.265, 0.785), (0.620, 4.228, 0.892), .0062, "steel", 14)
    c.knob_sculpted("Engineer hand pump grip", 0.620, 4.226, 0.899, .0102, .0102, .014, "yellow")

    c.box("Engineer oxygen regulator", (0.655, 4.020, 0.774), (.118, .124, .072), "oxygen_blue", .007)
    c.disk("Engineer oxygen valve", (0.592, 4.020, 0.774), .016, .011, "green", 16, (1, 0, 0))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: HalifaxShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]
    rings = []
    for yf in (3.63, 3.98, 4.34, 4.70, 5.02):
        ox_hi = hull_outer_x(yf, 0.79, hull_bvh, skin_bvh) - 0.036
        ox_lo = hull_outer_x(yf, FLOOR_Z + 0.04, hull_bvh, skin_bvh) - 0.036
        rings.append([
            (ox_hi, yf, 0.79), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.79),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.68, 0.76), (0.68, 0.76), (0.68, 1.03), (-0.68, 1.03),
    ], PANEL_Y + 0.012, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.70, 0.80), (-0.70, FLOOR_Z), (0.70, FLOOR_Z), (0.70, 0.80),
        (0.52, 1.24), (-0.52, 1.24),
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
