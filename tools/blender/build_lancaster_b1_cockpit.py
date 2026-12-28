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
# Spec 0138 unstretched canopy drop: exterior canopy lowered -0.175 m (roof 1.815 -> 1.640 m),
# moving PILOT_EYE Z from 1.620 -> 1.445 m in lockstep with SpitfireCockpitMotionModel.cs.
COCKPIT_DZ = -0.175
PILOT_EYE = (-0.340, 3.860, 1.445)
FLOOR_Z = 0.800  # build-frame datum; shifted by COCKPIT_DZ (-0.175 m -> 0.625 m) in export()
PANEL_Y = 4.500
BLIND_Y = 4.480
FWD_FIREWALL_Y = 4.820
AFT_BULKHEAD_Y = 1.460


def _y(s: float) -> float:
    return COG_S - s


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Avro Lancaster B Mk I 4× Rolls-Royce Merlin XX Atlas
# 7x7 Grid (48/49 slots): calibrated 1:1 to FighterCockpit.cs Fit.Lancaster
# sweeps + AP 2062A p22/24 front pilot & starboard Flight Engineer dials.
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
    "Rpm1": ("ENG 1 RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35, 40),
             tuple(-135 + 270 * i / 8 for i in range(9)), 5),
    "Rpm2": ("ENG 2 RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35, 40),
             tuple(-135 + 270 * i / 8 for i in range(9)), 5),
    "Rpm3": ("ENG 3 RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35, 40),
             tuple(-135 + 270 * i / 8 for i in range(9)), 5),
    "Rpm4": ("ENG 4 RPM", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35, 40),
             tuple(-135 + 270 * i / 8 for i in range(9)), 5),
    "Boost1": ("BOOST 1", "LB/SQ.IN.", (-4, 0, "+4", "+8", "+12", "+16", "+20"),
               tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "Boost2": ("BOOST 2", "LB/SQ.IN.", (-4, 0, "+4", "+8", "+12", "+16", "+20"),
               tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "Boost3": ("BOOST 3", "LB/SQ.IN.", (-4, 0, "+4", "+8", "+12", "+16", "+20"),
               tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "Boost4": ("BOOST 4", "LB/SQ.IN.", (-4, 0, "+4", "+8", "+12", "+16", "+20"),
               tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "Coolant1": ("RAD TEMP 1", "°C", (0, 30, 60, 90, 120, 150),
                 tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "Coolant2": ("RAD TEMP 2", "°C", (0, 30, 60, 90, 120, 150),
                 tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "Coolant3": ("RAD TEMP 3", "°C", (0, 30, 60, 90, 120, 150),
                 tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "Coolant4": ("RAD TEMP 4", "°C", (0, 30, 60, 90, 120, 150),
                 tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "OilTemp1": ("OIL TEMP 1", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTemp2": ("OIL TEMP 2", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTemp3": ("OIL TEMP 3", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTemp4": ("OIL TEMP 4", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilPress": ("OIL PRESS", "P.S.I.", (0, 25, 50, 75, 100),
                 (-135, -67.5, 0, 67.5, 135), 5),
    "Ammeter": ("AMMETER", "AMPERES", (-50, 0, 50, 100), (-135, -45, 45, 135), 5),
    "FuelQty": ("FUEL CONTENTS", "IMP. GAL", (0, 100, 200, 300, 400, 500),
                tuple(-135 + 270 * i / 5 for i in range(6)), 4),
    "FlapInd": ("FLAPS", "DEGREES", (0, 15, 30, 45, 60),
                (-135, -67.5, 0, 67.5, 135), 3),
    "VoltsAmps": ("24V D.C. BUS", "VOLTS", (0, 6, 12, 18, 24, 30),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "PitchTrim": ("ELEV TRIM", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AIL TRIM", "P / S", ("P", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUD TRIM", "P / S", ("P", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "BeamApproach": ("BEAM", "MK IA", (), (), 1),
    "UndercarriageDial": ("UNDERCARRIAGE", "PORT / STBD", ("UP", "MID", "DN"), (-65, 0, 65), 2),
    "DfIndicator": ("D.F. IND.", "VISUAL", ("L", "0", "R"), (-60, 0, 60), 2),
    "TriplePress": ("TRIPLE PRESS", "LB/SQ.IN.", (0, 50, 100, 150, 200),
                    tuple(-135 + 270 * i / 4 for i in range(5)), 4),
    "Suction": ("SUCTION", "IN. Hg", (0, 2, 4, 6, 8, 10),
                tuple(-135 + 270 * i / 5 for i in range(6)), 2),
    "OxygenAlt": ("OXYGEN", "x1000 FT", (0, 10, 20, 30, 40),
                  (-135, -67.5, 0, 67.5, 135), 2),
    "OxygenFlow": ("OXY FLOW", "ALT.", (), (), 1),
    "Watch": ("8 DAY", "MK IIIA", (12, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
              tuple(range(0, 360, 30)), 5),
}

_RPM_ARCS = [(0, 44, (58, 152, 68)), (44, 68, (218, 172, 42)), (68, 135, (202, 46, 36))]
_BOOST_ARCS = [(-45, 11, (58, 152, 68)), (11, 68, (218, 172, 42)), (68, 135, (202, 46, 36))]
_COOL_ARCS = [(-9, 54, (58, 152, 68)), (54, 90, (218, 172, 42)), (90, 135, (202, 46, 36))]
_OIL_ARCS = [(-22, 56, (58, 152, 68)), (56, 79, (218, 172, 42)), (79, 135, (202, 46, 36))]

LANCASTER_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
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
    "BeamApproach": "A.M. 6A/1025",
    "UndercarriageDial": "A.M. 6A/1164",
    "TriplePress": "A.M. 6A/1572",
    "Rpm1": "A.M. 6A/1085", "Rpm2": "A.M. 6A/1085", "Rpm3": "A.M. 6A/1085", "Rpm4": "A.M. 6A/1085",
    "Boost1": "A.M. 6A/1202", "Boost2": "A.M. 6A/1202", "Boost3": "A.M. 6A/1202", "Boost4": "A.M. 6A/1202",
    "Coolant1": "A.M. 6A/1141", "Coolant2": "A.M. 6A/1141", "Coolant3": "A.M. 6A/1141", "Coolant4": "A.M. 6A/1141",
    "OilTemp1": "A.M. 6A/1142", "OilTemp2": "A.M. 6A/1142", "OilTemp3": "A.M. 6A/1142", "OilTemp4": "A.M. 6A/1142",
    "FuelQty": "A.M. 6A/1271",
    "FlapInd": "A.M. 6A/1318",
    "VoltsAmps": "A.M. 5C/864",
}

# Authentic matte dark-anodised engraved plates (AP 2062A)
LANCASTER_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ('LANCASTER B.I · R5868', "MERLIN XX · MAX 360 MPH", 4.6, "dark"),
    "Quadrant": ("THROTTLES · INCREASE REVS", "AIRSCREWS · MASTER COCKS", 4.2, "dark"),
    "Undercarriage": ("UNDERCARRIAGE", "PORT · UP · STBD", 4.45, "dark"),
    "Engineer": ("FLIGHT ENGINEER · OIL / COOLANT", "24V BUS · BOOSTERS · DILUTION", 4.5, "dark"),
    "Fuel": ("FUEL CONTENTS & SELECTOR COCKS", "TANKS 1-3 PORT · X-FEED · STBD", 4.5, "dark"),
    "Ignition": ("IGNITION · STARTER · FEATHER", "BOMB JETTISON · SUPERCHARGER", 4.8, "dark"),
    "Radio": ("R1155 / T1154 · BEAM · AUTO", "BOMB DOORS · OXYGEN · BRAKES", 3.6, "dark"),
    "Trim": ("TRIMMERS", "ELEV · AIL · RUD", 3.6, "dark"),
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

        elif name in {"FuelQty", "FlapInd", "VoltsAmps", "OilPress", "Ammeter",
                      "TriplePress", "Suction", "OxygenAlt"}:
            ang_park = {
                "FuelQty": 74.0, "FlapInd": -118.0, "VoltsAmps": 68.0,
                "OilPress": 26.0, "Ammeter": 24.0,
                "TriplePress": 18.0, "Suction": -32.0, "OxygenAlt": 28.0,
            }[name]
            px1, py1 = dial_pt(ang_park, 174)
            px0, py0 = dial_pt(ang_park + 180, 36)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 36, 36), outline=ink, width=3)

        elif name in {"BeamApproach", "DfIndicator", "UndercarriageDial"}:
            draw.line((c - 135, c, c + 135, c), fill=muted, width=4)
            draw.line((c, c - 135, c, c + 135), fill=muted, width=4)
            draw.line((c - 8, c - 125, c + 12, c + 125), fill=ink, width=8)
            if name == "BeamApproach":
                draw.line((c - 125, c - 10, c + 125, c + 6), fill=ink, width=7)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 36, 36), outline=ink, width=3)

        elif name == "OxygenFlow":
            draw.ellipse((c - 84, c - 84, c + 84, c + 84), fill=(26, 28, 30), outline=(92, 134, 168), width=6)
            draw.rectangle((c - 44, c - 14, c + 44, c + 14), fill=(220, 218, 192))

        elif name == "Watch":
            for ang_c, rad_c, wid_c in ((308.0, 128, 10), (66.0, 176, 7)):
                x1, y1 = dial_pt(ang_c, rad_c)
                x0, y0 = dial_pt(ang_c + 180, 28)
                draw.line((x0, y0, x1, y1), fill=ink, width=wid_c)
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
        nx, ny = -dx, dy  # OpenGL: green points up, array rows run down
        inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        rgb = np.stack([(nx * inv * 0.5 + 0.5), (ny * inv * 0.5 + 0.5), (nz * inv * 0.5 + 0.5)], axis=-1)
        return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)

    yy, _ = np.mgrid[0:n, 0:n]

    # 1. RAF Night Matte Black Crinkle Instrument Shroud/Panel (#262829)
    crinkle_h = 0.56 * _tile_noise(168) + 0.32 * _tile_noise(96) + 0.18 * _tile_noise(32)
    crinkle_alb = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_alb[..., 0] = np.clip(38 + crinkle_h * 18, 22, 60)
    crinkle_alb[..., 1] = np.clip(40 + crinkle_h * 18, 24, 62)
    crinkle_alb[..., 2] = np.clip(41 + crinkle_h * 18, 25, 63)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.4)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(174 + crinkle_h * 28, 134, 222)
    crinkle_orm[..., 2] = 16

    # 2. Darker Warm Olive RAF Interior Grey-Green (BS 283 #4e5644)
    grain_x = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    gg_h = 0.28 * grain_x + 0.42 * _tile_noise(64) + 0.30 * _tile_noise(16)
    gg_alb = np.zeros((n, n, 3), dtype=np.uint8)
    gg_alb[..., 0] = np.clip(76 + gg_h * 18, 52, 102)
    gg_alb[..., 1] = np.clip(84 + gg_h * 18, 58, 112)
    gg_alb[..., 2] = np.clip(66 + gg_h * 16, 46, 90)
    gg_nrm = _height_to_normal(gg_h, 1.25)
    gg_orm = np.zeros((n, n, 3), dtype=np.uint8)
    gg_orm[..., 0] = 255
    gg_orm[..., 1] = np.clip(172 + gg_h * 24, 136, 214)
    gg_orm[..., 2] = 28

    # 3. RAF Night / Dark Anti-Glare Greenhouse Framing & Forward Kickboards (#222424)
    frm_h = 0.25 * _tile_noise(96) + 0.45 * _tile_noise(28) + 0.30 * _tile_noise(12)
    frm_alb = np.zeros((n, n, 3), dtype=np.uint8)
    frm_alb[..., 0] = np.clip(34 + frm_h * 14, 20, 54)
    frm_alb[..., 1] = np.clip(36 + frm_h * 14, 22, 56)
    frm_alb[..., 2] = np.clip(36 + frm_h * 14, 22, 56)
    frm_nrm = _height_to_normal(frm_h, 1.2)
    frm_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frm_orm[..., 0] = 255
    frm_orm[..., 1] = np.clip(154 + frm_h * 24, 116, 198)
    frm_orm[..., 2] = 38

    # 4. Matte Dark Olive-Charcoal Structural Floorboards (#343832)
    pr_h = 0.35 * _tile_noise(72) + 0.40 * _tile_noise(24) + 0.25 * _tile_noise(10)
    pr_alb = np.zeros((n, n, 3), dtype=np.uint8)
    pr_alb[..., 0] = np.clip(52 + pr_h * 16, 36, 74)
    pr_alb[..., 1] = np.clip(56 + pr_h * 16, 38, 78)
    pr_alb[..., 2] = np.clip(50 + pr_h * 14, 34, 70)
    pr_nrm = _height_to_normal(pr_h, 1.4)
    pr_orm = np.zeros((n, n, 3), dtype=np.uint8)
    pr_orm[..., 0] = 255
    pr_orm[..., 1] = np.clip(196 + pr_h * 22, 162, 232)
    pr_orm[..., 2] = 20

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

    # Keep only flight-deck greenhouse & blown side blisters (Y in [1.24, 4.95], Z >= 0.975).
    # Excludes FN.5 nose turret (Y >= 5.69), bomb-aimer blister (Y >= 6.60), astrodome (Y <= 1.17),
    # dorsal turret (Y <= -5.93), and tail turret (Y <= -12.87).
    fd_faces = []
    for f in bm.faces:
        c = sum((mw @ v.co for v in f.verts), Vector()) / len(f.verts)
        if 1.24 <= c.y <= 4.95 and c.z >= 1.15 + COCKPIT_DZ:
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

    def bvh_for(objs: list[bpy.types.Object | None], z_shift: float = 0.0) -> BVHTree:
        verts: list[Vector] = []
        tris: list[tuple[int, int, int]] = []
        off = 0
        dz_v = Vector((0.0, 0.0, z_shift))
        for obj in objs:
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            verts.extend((mw @ v.co) + dz_v for v in obj.data.vertices)
            tris.extend(
                (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                for t in obj.data.loop_triangles
            )
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    canopy_parts = _extract_canopy_components(glass_obj)

    def _shift_comp(cp: dict, dz_val: float) -> dict:
        if dz_val == 0.0:
            return cp
        dz_v = Vector((0.0, 0.0, dz_val))
        vs = [v + dz_v for v in cp["verts"]]
        x0, x1, y0, y1, z0, z1 = cp["bounds"]
        return {"verts": vs, "faces": cp["faces"], "bounds": (x0, x1, y0, y1, z0 + dz_val, z1 + dz_val)}

    up = -COCKPIT_DZ
    return {
        "skin_bvh": bvh_for([skin_obj], 0.0),
        "glass_bvh": bvh_for([glass_obj], 0.0),
        "hull_bvh": bvh_for([skin_obj, glass_obj], 0.0),
        "full_bvh": bvh_for([skin_obj, glass_obj, frame_obj], 0.0),
        "build": {
            "skin_bvh": bvh_for([skin_obj], up),
            "glass_bvh": bvh_for([glass_obj], up),
            "hull_bvh": bvh_for([skin_obj, glass_obj], up),
            "full_bvh": bvh_for([skin_obj, glass_obj, frame_obj], up),
            "main_canopy": _shift_comp(canopy_parts["main_canopy"], up),
            "blister_l": _shift_comp(canopy_parts["blister_l"], up),
            "blister_r": _shift_comp(canopy_parts["blister_r"], up),
        },
        **canopy_parts,
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree, skin_bvh: BVHTree | None = None,
                 skin_z_cap: float = 1.38) -> float:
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
    if skin_bvh is not None and z < skin_z_cap:
        hs, _, _, _ = skin_bvh.ray_cast(Vector((1.35, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.33)
        if hs is not None and 0.04 < abs(hs.x) < 1.25:
            res = min(res, abs(hs.x))
    return res


def hull_top_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    """Measure exact exterior greenhouse canopy/fuselage top Z at (x, y)."""
    y_q = max(1.30, min(4.88, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 2.80)), Vector((0.0, 0.0, -1.0)), 2.40)
    if hit is not None and hit.z > 0.55:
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
            "red": material("LancasterRed", (.38, .042, .026), .42, .05),
            "amber": material("LancasterAmberLamp", (.64, .36, .035), .32, .04),
            "yellow": material("LancasterYellow", (.56, .38, .042), .48, .02),
            "green": material("LancasterGreenLamp", (.065, .215, .085), .30, .04),
            "blue": material("LancasterBlue", (.040, .088, .165), .44, .08),
            "oxygen_blue": material("LancasterOxygenSlate", (.038, .062, .086), .48, .18),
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

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, side_x: float = -1.0):
        """Vertical sidewall placard facing -X (port, starboard board) or +X (starboard, port board)."""
        sgn = -1.0 if side_x < 0.0 else 1.0
        self.box(f"{key} backing", (x - sgn * 0.0022, y, z), (.0035, len_y + .004, h_z + .004), "steel", .0008)
        hy, hz = len_y * 0.5, h_z * 0.5
        if sgn < 0.0:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        else:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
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
        """Gauge mounted on a vertical -X/+X sidewall board (Flight Engineer's station).

        Rotates `Needle<name>` by Rz(-pi/2) when facing_x < 0 so local -Y matches
        world -X (passes `cockpit_card_audit` axis check and `FighterCockpit._tiltedRest`).
        """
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
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "QuarterPanes", "ArmourEdge", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                ox = hull_outer_x(p.y, p.z, hull_bvh, skin_bvh, skin_z_cap=1.38 + COCKPIT_DZ)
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
        if COCKPIT_DZ != 0.0:
            # Shift built cockpit geometry & animated pivots from build datum to lowered world datum
            live_set = set(self.live)
            for obj in self.group.objects:
                if obj in live_set and obj.location.length < 1e-6 and obj.type == "MESH":
                    for v in obj.data.vertices:
                        v.co.z += COCKPIT_DZ
                    obj.data.update()
                else:
                    obj.location.z += COCKPIT_DZ
            self.animated_specs = [
                (nm, parts, (pv[0], pv[1], pv[2] + COCKPIT_DZ), par)
                for nm, parts, pv, par in self.animated_specs
            ]
            bpy.context.view_layer.update()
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
        bpy.context.view_layer.update()

        ao_targets = [structure, *animated_nodes.values()]
        bvh_verts, bvh_tris = [], []
        vert_offset = 0
        for ao_obj in ao_targets:
            ao_data = ao_obj.data
            ao_data.calc_loop_triangles()
            mw = ao_obj.matrix_world
            bvh_verts.extend(mw @ v.co for v in ao_data.vertices)
            bvh_tris.extend(tuple(idx + vert_offset for idx in t.vertices) for t in ao_data.loop_triangles)
            vert_offset += len(ao_data.vertices)
        combined_bvh = BVHTree.FromPolygons(bvh_verts, bvh_tris, all_triangles=True)
        for ao_obj in ao_targets:
            bake_contact_ao(ao_obj, combined_bvh)
            self._bake_vertex_ao(ao_obj)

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
        # Canopy lower sill sits at Z = 1.225 (1.050 exported); raise tub rim to Z = 1.242 tucked behind sill rail!
        z_hi = 1.242 if y < 4.64 else max(1.220, 1.242 - (y - 4.64) * 0.14)
        z_levels = [
            FLOOR_Z - 0.018,
            FLOOR_Z + 0.070,
            0.960,
            1.075,
            z_hi,
        ]
        pts = [(0.0, y, FLOOR_Z - 0.022)]
        for idx_z, z in enumerate(z_levels):
            inset = 0.022 if idx_z == len(z_levels) - 1 else 0.032
            ox = min(
                hull_outer_x(y, min(1.220, z), hull_bvh, skin_bvh),
                hull_outer_x(y, min(1.220, z + 0.020), hull_bvh, skin_bvh),
            )
            x_lim = max(0.56, min(0.765 if y >= 4.55 else 0.900, ox - inset))
            pts.append(_clamp_inside_hull(x_lim, y, z, hull_bvh, skin_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Flight deck cockpit tub shell", rings, "paint", thickness=0.006, smooth=False)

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
    c.box("Aft companionway doorway frame", (0.0, y_aft + .026, 1.185), (.440, .024, .740), "primer", .005)
    c.box("Aft companionway dark recess", (0.0, y_aft + .035, 1.185), (.382, .010, .700), "doorway", .002)
    c.rod("Blackout curtain rail", (-0.340, y_aft + .056, 1.555), (0.340, y_aft + .056, 1.555), .008, "brass", 12)
    for side, sfx in ((-1, "L"), (1, "R")):
        c.rod(f"Blackout curtain bracket {sfx}", (side * 0.330, y_aft + .018, 1.555),
              (side * 0.330, y_aft + .058, 1.555), .007, "brass", 10)
    for side, sfx in ((-1, "L"), (1, "R")):
        curt_rings = []
        for kz in range(7):
            zz = 0.835 + kz * (1.548 - 0.835) / 6.0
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

    # 4. Forward Night Matte-Black Anti-Glare Coaming Deck (Y = PANEL_Y .. 4.765)
    # Matches arched panel top at PANEL_Y and meets flat windscreen foot sill cleanly (0 mm gap!)
    cowl_ys = [PANEL_Y + 0.004, 4.565, 4.630, 4.695, 4.760]
    cowl_rings = []
    n_cx = 15
    for cy in cowl_ys:
        t = (cy - (PANEL_Y + 0.004)) / (4.760 - (PANEL_Y + 0.004))
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            z_brow = 1.540 - 0.105 * (u * u)
            z_foot = 1.246 - 0.020 * (u * u)
            z_target = z_brow * (1.0 - t) + z_foot * t
            ox_c = hull_outer_x(cy, z_target, hull_bvh, skin_bvh) - 0.038
            x_lim = min(0.750 if t < 0.5 else 0.790, ox_c)
            x = u * x_lim
            tz = hull_top_z(x, cy, hull_bvh)
            z_p = min(z_target, tz - 0.022)
            row.append(_clamp_inside_hull(x, cy, z_p, hull_bvh, skin_bvh, margin=0.032))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)

    # Dark RAF Night Lower Kickboard & Starboard Crawlway Tunnel Arch (replaces open void!)
    c.box("Port pedal kickboard wall", (-0.420, 4.675, 1.005), (.620, .016, .395), "frame", .004)
    c.box("Port knee canvas apron", (-0.380, 4.495, 1.060), (.420, .014, .190), "frame", .004)
    c.box("Crawlway starboard frame L", (0.145, 4.660, 0.990), (.024, .036, .375), "frame", .003)
    c.box("Crawlway starboard frame R", (0.640, 4.660, 0.990), (.024, .036, .375), "frame", .003)
    c.box("Crawlway starboard header", (0.392, 4.660, 1.170), (.520, .036, .032), "frame", .003)
    c.box("Crawlway dark tunnel shroud", (0.392, 4.745, 0.990), (.470, .140, .350), "doorway", .004)

    # 5. Structural Avro Ring Formers, Sidewall Longerons, Rivets & Conduits (Y = 1.60..4.68)
    for side in (-1, 1):
        for yf in (1.75, 2.25, 2.75, 3.25, 3.75, 4.25, 4.58):
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.94, 1.06, 1.16):
                ox = min(
                    hull_outer_x(yf, z, hull_bvh, skin_bvh),
                    hull_outer_x(yf, min(1.20, z + 0.03), hull_bvh, skin_bvh),
                )
                rib_pts.append(_clamp_inside_hull(side * max(0.64, ox - 0.044), yf, z, hull_bvh, skin_bvh, margin=0.042))
            c.tube("Fuselage ring former", rib_pts, .0090, "primer", 3)
            for px, _, pz in rib_pts[1:]:
                c.rivet("Former rivet", (px - side * .008, yf, pz), (-side, 0, .12), .0024, "fastener")

        for z_str in (1.160, 1.030, 0.900):
            str_pts = []
            for yf in (1.52, 2.05, 2.65, 3.25, 3.85, 4.45, 4.70):
                ox = min(
                    hull_outer_x(yf, z_str, hull_bvh, skin_bvh),
                    hull_outer_x(yf, min(1.20, z_str + 0.02), hull_bvh, skin_bvh),
                )
                str_pts.append(_clamp_inside_hull(side * max(0.64, min(0.720 if yf >= 4.55 else 0.900, ox - 0.038)), yf, z_str, hull_bvh, skin_bvh, margin=0.036))
            c.tube("Fuselage sidewall longeron", str_pts, .0065, "frame", 3)

        # Hydraulic, pneumatic brake & oxygen conduit runs along lower sidewall + clamp saddles
        for j, mkey in enumerate(("rubber", "copper", "oxygen_blue" if side < 0 else "yellow")):
            pts = []
            zc = 0.855 + j * 0.020
            for yf in (1.55, 2.20, 2.95, 3.70, 4.45, 4.70):
                ox = min(
                    hull_outer_x(yf, zc, hull_bvh, skin_bvh),
                    hull_outer_x(yf, zc + 0.020, hull_bvh, skin_bvh),
                )
                pts.append(_clamp_inside_hull(side * (ox - 0.038), yf, zc, hull_bvh, skin_bvh, margin=0.036))
            c.tube("Sidewall hydraulic conduit", pts, .0048, mkey, 2)
        for yf in (2.00, 2.85, 3.65, 4.35):
            ox = hull_outer_x(yf, 0.875, hull_bvh, skin_bvh)
            c.box("Conduit clamp saddle", (side * (ox - 0.038), yf, 0.875), (.024, .016, .064), "steel", .002)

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
    """Twin cast dark-anodised RAF Rudder Pedals with heel trays & toe straps (Port Pilot ONLY)."""
    c.rod("Rudder torque crossbar", (sx - 0.195, py + 0.075, floor + 0.022),
          (sx + 0.195, py + 0.075, floor + 0.022), .012, "steel", 14)
    for s, slbl, node_name in ((-1, "L", "RudderPedalLeft"), (1, "R", "RudderPedalRight")):
        px = sx + s * 0.128
        c.box(f"Rudder pillow block {slbl}", (sx + s * 0.185, py + 0.075, floor + 0.022),
              (.026, .040, .034), "frame", .003)
        p_before = len(c.group.objects)
        c.rod(f"Rudder pedal arm {slbl}", (px, py + 0.075, floor + 0.022),
              (px, py, floor + 0.165), .011, "frame", 14)
        c.rod(f"Rudder return link {slbl}", (px + s * 0.024, py + 0.075, floor + 0.022),
              (px + s * 0.024, py + 0.008, floor + 0.152), .0065, "brass", 10)
        c.plate(f"Rudder pedal plate {slbl}", [
            (px - 0.050, floor + 0.112), (px + 0.050, floor + 0.112),
            (px + 0.054, floor + 0.160), (px + 0.042, floor + 0.246),
            (px - 0.042, floor + 0.246), (px - 0.054, floor + 0.160),
        ], py, .016, "frame", .004)
        c.box(f"Rudder heel tray {slbl}", (px, py - 0.044, floor + 0.112), (.102, .092, .014), "steel", .003)
        for i in range(5):
            c.box(f"Rudder pedal rib {slbl}", (px, py - 0.004, floor + 0.132 + i * .023),
                  (.078, .012, .005), "black", .0015)
        strap_pts = [
            (px - 0.046, py - 0.004, floor + 0.195),
            (px - 0.034, py - 0.040, floor + 0.205),
            (px, py - 0.052, floor + 0.210),
            (px + 0.034, py - 0.040, floor + 0.205),
            (px + 0.046, py - 0.004, floor + 0.195),
        ]
        c.tube(f"Rudder toe strap {slbl}", strap_pts, .0052, "webbing", 2)
        c.animated_specs.append((node_name, list(c.group.objects)[p_before:], (px, py + 0.075, floor + 0.022), None))


def _build_avro_spectacle_column(c: LancasterShowcaseCockpit, yx: float, yy: float, floor: float) -> None:
    """Slim cast Avro Lancaster Spectacle Control Column (`ControlColumn`) + Dunlop brake lever."""
    c.box("Avro column floor gimbal", (yx, yy, floor + 0.054), (.128, .128, .080), "frame", .010)
    c.disk("Avro column boot collar", (yx, yy, floor + 0.096), .050, .014, "steel", 22, (0, 0, 1))
    n_rad, n_rings = 22, 13
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = floor + 0.098 + 0.092 * t
        r = (0.042 - 0.015 * t) + 0.005 * math.sin(t * math.pi * 6.0)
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

    col_before = len(c.group.objects)
    top_y = yy - 0.092
    top_z = floor + 0.495
    c.tube("Avro column shaft", [
        (yx, yy, floor + 0.092),
        (yx, yy - 0.022, floor + 0.235),
        (yx, yy - 0.056, floor + 0.355),
        (yx, top_y, top_z),
    ], .018, "frame", 3)
    c.disk("Avro column boss", (yx, top_y - 0.008, top_z), .028, .038, "frame", 24, (0, 1, 0))
    c.disk("Avro medallion cap", (yx, top_y - 0.029, top_z), .020, .008, "brass", 22, (0, 1, 0))
    c.disk("Avro medallion rim", (yx, top_y - 0.032, top_z), .012, .005, "black", 18, (0, 1, 0))

    wy = top_y - 0.024
    horn_pts = []
    for k in range(25):
        ang = math.radians(-162.0 + 144.0 * k / 24.0)
        hx = yx + 0.160 * math.cos(ang)
        hz = top_z + 0.064 + 0.126 * math.sin(ang)
        horn_pts.append((hx, wy, hz))
    c.tube("Avro spectacle wheel rim", horn_pts, .0120, "black", 4)
    for side in (-1, 1):
        c.rod("Avro wheel spoke", (yx + side * 0.022, wy + 0.005, top_z - 0.004),
              (yx + side * 0.108, wy, top_z - 0.042), .0095, "frame", 14)
        grip_pts = [
            (yx + side * 0.150, wy, top_z + 0.008),
            (yx + side * 0.160, wy, top_z + 0.052),
            (yx + side * 0.154, wy, top_z + 0.098),
            (yx + side * 0.140, wy, top_z + 0.122),
        ]
        c.tube(f"Avro spectacle grip {'R' if side > 0 else 'L'}", grip_pts, .0148, "rubber", 4)
        c.disk(f"Avro grip cap {'R' if side > 0 else 'L'}",
               (yx + side * 0.140, wy, top_z + 0.128), .0135, .008, "black", 16, (0, 0, 1))
    c.box("Dunlop brake pivot bracket", (yx + 0.032, wy - 0.004, top_z - 0.030), (.020, .020, .020), "steel", .003)
    c.tube("Dunlop pneumatic brake lever", [
        (yx + 0.032, wy - 0.006, top_z - 0.030),
        (yx + 0.064, wy - 0.015, top_z - 0.054),
        (yx + 0.100, wy - 0.017, top_z - 0.064),
    ], .0055, "steel", 3)
    c.tube("Dunlop brake Bowden cable", [
        (yx + 0.022, top_y + 0.008, top_z - 0.032),
        (yx + 0.020, yy - 0.036, floor + 0.280),
        (yx + 0.018, yy + 0.004, floor + 0.100),
    ], .0040, "rubber", 3)
    c.animated_specs.append(("ControlColumn", list(c.group.objects)[col_before:], (yx, yy, floor + 0.088), None))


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

    # 1. Split main_canopy at s = 2.76 (Y = 4.4295 m) and |X| = 0.52 m:
    #    - Windscreen central flat panes (cy > 4.432 and abs(cx) <= 0.52 and cz > 1.225) -> ArmourPane
    #    - Windscreen outer quarter/cheek panes & foot bridge (remaining cy > 4.432)    -> QuarterPanes
    #    - Aft boxy greenhouse (cy <= 4.432) + blown side blisters                     -> HoodPane
    #    All share EXACT boundary vertices from mc_in -> 0.00 mm mount gap!
    mc_in = _compute_inward_inset(main_canopy["verts"], main_canopy["faces"], 0.0045)
    bl_in = _compute_inward_inset(blister_l["verts"], blister_l["faces"], 0.0045)
    br_in = _compute_inward_inset(blister_r["verts"], blister_r["faces"], 0.0045)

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
    y_split = _y(2.76)  # 4.4295 m
    for fi, f in enumerate(main_canopy["faces"]):
        cy = sum(main_canopy["verts"][vi].y for vi in f) / len(f)
        cx = sum(main_canopy["verts"][vi].x for vi in f) / len(f)
        cz = sum(main_canopy["verts"][vi].z for vi in f) / len(f)
        if cy > y_split + 0.002:
            if abs(cx) <= 0.52 and cz > 1.225:
                armour_f.append(fi)
            else:
                quarter_f.append(fi)
        else:
            hood_f.append(fi)

    av, af = _split_mesh(armour_f, mc_in, main_canopy["faces"])
    qv, qf = _split_mesh(quarter_f, mc_in, main_canopy["faces"])
    hv, hf = _split_mesh(hood_f, mc_in, main_canopy["faces"])
    for comp, in_vs in ((blister_l, bl_in), (blister_r, br_in)):
        base = len(hv)
        hv.extend(tuple(v) for v in in_vs)
        hf.extend(tuple(base + vi for vi in f) for f in comp["faces"])

    c.live.append(c.mesh("ArmourPane", av, af, "glass", smooth=False))
    c.live.append(c.mesh("QuarterPanes", qv, qf, "glass", smooth=False))
    c.live.append(c.mesh("HoodPane", hv, hf, "glass", smooth=True))

    # 2. Straight Structural RAF Night Multi-Pane Greenhouse Mullions (`Inner *`)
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
        return (Vector((0.0, min(4.45, p.y - 0.06), 1.15)) - p).normalized()

    def _glass_pt_exact(p_guess: tuple[float, float, float], inset: float = 0.0045) -> tuple[float, float, float]:
        pg = Vector(p_guess)
        loc, _, _, _ = glass_bvh.find_nearest(pg)
        p_hit = loc if loc is not None else pg
        return tuple(p_hit + _inward_fn(p_hit) * inset)

    # Match exterior straight windscreen foot sill & aft 7-pt greenhouse ring corners
    ws_foot_pts = [
        _glass_pt_exact((-0.820, _y(2.58), 1.225)),
        _glass_pt_exact((-0.540, _y(2.42), 1.245)),
        _glass_pt_exact((0.000, _y(2.42), 1.245)),
        _glass_pt_exact((0.540, _y(2.42), 1.245)),
        _glass_pt_exact((0.820, _y(2.58), 1.225)),
    ]

    def _inner_ring_7(s: float) -> list[tuple[float, float, float]]:
        y = _y(s)
        w = max(0.02, 0.90 if s <= 10.9 else 0.88) * 0.92 + 0.012
        sill_z = 1.225
        if s <= 4.85:
            roof_z = 1.815
        else:
            t_r = (s - 4.85) / (5.92 - 4.85)
            roof_z = 1.815 * (1.0 - t_r) + (1.350 - COCKPIT_DZ) * t_r
        sh_z = sill_z + (roof_z - sill_z) * 0.915
        return [
            _glass_pt_exact((-w, y, sill_z)),
            _glass_pt_exact((-w * 0.785, y, sh_z)),
            _glass_pt_exact((-w * 0.560, y, roof_z)),
            _glass_pt_exact((0.0, y, roof_z)),
            _glass_pt_exact((w * 0.560, y, roof_z)),
            _glass_pt_exact((w * 0.785, y, sh_z)),
            _glass_pt_exact((w, y, sill_z)),
        ]

    shadows = []
    bow_stations = (2.76, 3.35, 3.95, 4.55, 5.15, 5.60, 5.92)
    aft_in_rings = [_inner_ring_7(s) for s in bow_stations]
    ih = aft_in_rings[0]

    # Front windscreen sill, quarter-pane side sills & 3 authentic straight mullions (no V-truss diagonals)
    for k in range(4):
        c.swept_section(
            f"Inner ws_foot_{k}", [ws_foot_pts[k], ws_foot_pts[k + 1]], bow_prof, _inward_fn,
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"Canopy shadow ws_foot_{k}", [ws_foot_pts[k], ws_foot_pts[k + 1]], .0060, "frame", 2))
    for side_tag, p_fwd, p_aft in (
        ("L", ws_foot_pts[0], ih[0]),
        ("R", ws_foot_pts[4], ih[6]),
    ):
        c.swept_section(
            f"Inner ws_quarter_sill_{side_tag}", [p_fwd, p_aft], bow_prof, _inward_fn,
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"Canopy shadow ws_quarter_sill_{side_tag}", [p_fwd, p_aft], .0060, "frame", 2))
    for mi, (pf, ph) in enumerate((
        (ws_foot_pts[1], ih[2]),
        (ws_foot_pts[2], ih[3]),
        (ws_foot_pts[3], ih[4]),
    )):
        c.swept_section(
            f"Inner ws_mullion_{mi}", [pf, ph], rail_prof, _inward_fn,
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"Canopy shadow ws_mullion_{mi}", [pf, ph], .0055, "frame", 2))

    # Transverse straight-segmented canopy bows (header s=2.76 .. rear s=5.92)
    for bi, (s_bow, r_pts) in enumerate(zip(bow_stations, aft_in_rings)):
        prof = bow_prof if s_bow in (2.76, 5.92) else rail_prof
        for ai in range(6):
            seg = [r_pts[ai], r_pts[ai + 1]]
            c.swept_section(
                f"Inner bow_{bi}_{ai}", seg, prof, _inward_fn,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            shadows.append(c.tube(f"Canopy shadow bow_{bi}_{ai}", seg, .0058, "frame", 2))

    # Longitudinal greenhouse sills, shoulders, roof corners & center spine
    for li in range(7):
        for bi in range(len(aft_in_rings) - 1):
            seg = [aft_in_rings[bi][li], aft_in_rings[bi + 1][li]]
            c.swept_section(
                f"Inner long_{li}_{bi}", seg, rail_prof, _inward_fn,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            shadows.append(c.tube(f"Canopy shadow long_{li}_{bi}", seg, .0055, "frame", 2))

    # Iconic Blown Side Observation Blister inner oval trim rings (Port & Starboard)
    blister_prof = [(px * 0.65, py * 0.65) for px, py in rail_prof]
    for sign, side_tag in ((-1.0, "L"), (1.0, "R")):
        blis_ring = []
        for k in range(25):
            ka = math.tau * k / 24.0
            s_p = 3.48 + 0.295 * math.cos(ka)
            z_p = 1.48 + 0.155 * math.sin(ka)
            y_p = _y(s_p)
            loc, _, _, _ = glass_bvh.find_nearest(Vector((sign * 0.80, y_p, z_p)))
            blis_ring.append(tuple(loc + Vector((-sign, 0.0, 0.0)) * 0.0045))
        for q in range(4):
            seg = blis_ring[q * 6:(q + 1) * 6 + 1]
            c.swept_section(
                f"Inner blister_{side_tag}_{q}", seg, blister_prof,
                lambda p, sg=sign: Vector((-sg, 0.0, 0.0)),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )

    # Note: Lancaster port side bay (s=2.76..3.35) carries the unobstructed blown observation blister
    # with no mid-pane horizontal DV divider bar cutting across it (real BBMF PA474 & NX611 photos).

    # 3. Flush Watertight Canopy Sill Fairing Skirts & Rubber Weather Seals (Y = 4.74 back to 1.460)
    sill_ys = [4.740, 4.620, 4.430, 4.10, 3.70, 3.25, 2.70, 2.10, 1.460]
    for side, side_tag in ((-1, "L"), (1, "R")):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            z_ledge = 1.242
            ox_l = min(
                hull_outer_x(sy, 1.220, hull_bvh, skin_bvh),
                hull_outer_x(sy, 1.200, hull_bvh, skin_bvh),
            )
            x_out = min(0.780 if sy > 4.58 else 0.865, ox_l - 0.016)
            x_mid = x_out - 0.042
            z_sh = z_ledge - 0.028
            ox_sh = hull_outer_x(sy, z_sh, hull_bvh, skin_bvh)
            x_in = min(x_mid, max(0.50, ox_sh - 0.036))
            z_bot = z_ledge - 0.145
            ox_b = hull_outer_x(sy, z_bot, hull_bvh, skin_bvh)
            x_drop = min(x_in, max(0.56, ox_b - 0.036))
            s_out.append(_clamp_inside_hull(side * x_out, sy, z_ledge, hull_bvh, skin_bvh, margin=0.016))
            s_mid.append(_clamp_inside_hull(side * x_mid, sy, z_ledge, hull_bvh, skin_bvh, margin=0.022))
            s_in.append(_clamp_inside_hull(side * x_in, sy, z_sh, hull_bvh, skin_bvh, margin=0.028))
            s_drop.append(_clamp_inside_hull(side * x_drop, sy, z_bot, hull_bvh, skin_bvh, margin=0.028))
        rows_s = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {side_tag}", rows_s, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys[1:]:
            zp = 1.220
            ox_p = min(
                hull_outer_x(sy, zp, hull_bvh, skin_bvh),
                hull_outer_x(sy, zp - 0.014, hull_bvh, skin_bvh),
            )
            pad_pts.append(_clamp_inside_hull(side * min(0.790, ox_p - 0.038), sy, zp, hull_bvh, skin_bvh, margin=0.028))
        c.tube(f"Canopy sill seal rail {side_tag}", pad_pts, .0055, "rubber", 3)

    # 4. Heavy Bomber: NO Forward Reflector Gunsight!
    # Tiny 12x12 mm hidden eye-line reference quad flush on the inner port windscreen along PILOT_EYE (+Y)
    eye_build = Vector((PILOT_EYE[0], PILOT_EYE[1], PILOT_EYE[2] - COCKPIT_DZ))
    hit_g, _, _, _ = glass_bvh.ray_cast(eye_build, Vector((0.0, 1.0, 0.0)), 2.0)
    if hit_g is None:
        raise RuntimeError("Level 0-deg ray from PILOT_EYE missed ExteriorGlass windscreen!")
    y_ref = float(hit_g.y) - 0.025
    rw = 0.006
    sx, sz = eye_build.x, eye_build.z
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

    # 1. Arched AP 2062A Port Pilot Main Board & Right-Side Front Board (no Flight Engineer matrix here!)
    y_pb = PANEL_Y + 0.025
    ox_p0 = min(0.770, hull_outer_x(y_pb, 1.185, hull_bvh, skin_bvh) - 0.044)
    ox_p1 = min(0.755, hull_outer_x(y_pb, 1.335, hull_bvh, skin_bvh) - 0.044)
    ox_p2 = min(0.720, hull_outer_x(y_pb, 1.415, hull_bvh, skin_bvh) - 0.046)
    pilot_outline = [
        (-ox_p0, 1.185), (-0.092, 1.185), (-0.092, 1.540),
        (-0.180, 1.540), (-0.480, 1.495), (-ox_p2, 1.415), (-ox_p1, 1.335),
    ]
    c.plate("Pilot instrument board backing", pilot_outline, PANEL_Y, .022, "frame", .004)
    p_face = c.mesh("Pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in pilot_outline],
                    [tuple(range(len(pilot_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    stbd_outline = [
        (-0.094, 1.245), (0.094, 1.245), (0.115, 1.185), (ox_p0, 1.185),
        (ox_p1, 1.335), (ox_p2, 1.415), (0.480, 1.495), (0.160, 1.540), (-0.094, 1.540),
    ]
    c.plate("Engineer instrument board backing", stbd_outline, PANEL_Y, .022, "frame", .004)
    s_face = c.mesh("Engineer instrument board face", [(x, PANEL_Y - .002, z) for x, z in stbd_outline],
                    [tuple(range(len(stbd_outline)))], "subpanel")
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    # Thick 44 mm rolled oxblood leather crash brow arching over main panel dome (AP 2062A photos)
    brow_pts = [
        (-ox_p2, 1.418), (-0.480, 1.498), (-0.180, 1.544), (0.0, 1.546),
        (0.160, 1.544), (0.480, 1.498), (ox_p2, 1.418),
    ]
    c.tube("Glare shield leather brow", [(x, PANEL_Y - .022, z + .004) for x, z in brow_pts], .022, "leather", 4)
    visor_front = [(x, PANEL_Y - .020, z + .002) for x, z in brow_pts]
    visor_back = [(x, PANEL_Y + .022, z + .002) for x, z in brow_pts]
    c.skin("Glare shield visor hood", [visor_front, visor_back], "black", thickness=0.005, smooth=True)

    # Structural panel stanchions anchoring port pilot board cleanly down to floor
    for sx_s in (-0.640, -0.145, 0.125, 0.640):
        c.rod("Panel support strut", (sx_s, PANEL_Y + .020, 1.215),
              (sx_s, PANEL_Y + .020, FLOOR_Z + 0.015), .012, "frame", 12)
    c.box("Port lower switch apron", (-0.420, PANEL_Y + .016, 1.165), (.440, .020, .086),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))

    # 2. Shock-Mounted RAF Standard 6-Pack Blind-Flying Panel (centered dead-on PILOT_X = -0.340)
    blind_outline = [
        (-0.545, 1.288), (-0.135, 1.288), (-0.130, 1.316), (-0.130, 1.484),
        (-0.158, 1.496), (-0.520, 1.496), (-0.545, 1.472),
    ]
    c.plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .010, .010, "rubber", .002)
    c.plate("Blind-flying sub-panel backing", blind_outline, BLIND_Y, .016, "subpanel", .0025)
    b_face = c.mesh("Blind-flying sub-panel face", [(x, BLIND_Y - .0015, z) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    for sx, sz in ((-0.532, 1.302), (-0.524, 1.478), (-0.146, 1.478), (-0.146, 1.302)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - .005, sz), .0076, .010, "rubber", 14)
        c.screw((sx, BLIND_Y - .011, sz), .0028)

    blind_dials = (
        ("Airspeed", -0.446, 1.440, 0.038, "needle", "frame"),
        ("Horizon", -0.340, 1.442, 0.042, "horizon", "frame"),
        ("Climb", -0.234, 1.440, 0.036, "needle", "frame"),
        ("Altitude", -0.446, 1.342, 0.038, None, "frame"),
        ("Direction", -0.340, 1.342, 0.039, "card", "frame"),
        ("TurnBank", -0.234, 1.342, 0.036, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat)

    c.face("Altimeter thousands inset", (-0.446, BLIND_Y - .009, 1.328), 0.0118, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.446, BLIND_Y - .0125, 1.328), 0.0105, .0008)
    c.needle("NeedleAltitude", (-0.446, BLIND_Y - .0145, 1.342), 0.034, .0016)
    c.disk("Altimeter center cap", (-0.446, BLIND_Y - .016, 1.342), .0036, .002, "black", 14)
    c.live.append(c.disk("SlipBall", (-0.234, BLIND_Y - .017, 1.328), .0038, .005, "ink", 18))

    # Flush matte-black lower pilot trim gauges & dark limits placard (AP 2062A — zero protruding pod!)
    c.instrument("PitchTrim", -0.425, PANEL_Y - .003, 1.244, 0.019, "needle", flange_mat="frame")
    c.instrument("RollTrim", -0.355, PANEL_Y - .003, 1.244, 0.019, "needle", flange_mat="frame")
    c.instrument("YawTrim", -0.285, PANEL_Y - .003, 1.244, 0.019, "needle", flange_mat="frame")
    c.placard_front("Trim", -0.195, PANEL_Y - .005, 1.250, 0.072, 0.020)
    c.placard_front("Limits", -0.355, PANEL_Y - .005, 1.202, 0.148, 0.032)

    # Port Wing Side: Vertical column of Watch (#41), Beam Approach (#40), Undercarriage Dual Dial (#38)
    # per Avro_Lancaster_Instrument_Panel.jpg & AP 2062A Fig. 1, plus gear lamps and lower-port P.4 Bowl Compass (#37)
    c.instrument("Watch", -0.600, PANEL_Y - .002, 1.425, 0.018, None, flange_mat="frame")
    c.instrument("BeamApproach", -0.600, PANEL_Y - .002, 1.363, 0.022, None, flange_mat="frame")
    c.instrument("UndercarriageDial", -0.600, PANEL_Y - .002, 1.300, 0.022, None, flange_mat="frame")
    c.box("Undercarriage indicator box", (-0.678, PANEL_Y - .008, 1.334), (.072, .016, .036), "frame", .003)
    c.placard_front("Undercarriage", -0.678, PANEL_Y - .017, 1.344, 0.064, 0.015)
    for gx, gname, gmat in (
        (-0.698, "GearDownLeft", "green"),
        (-0.678, "GearUp", "red"),
        (-0.658, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .016, 1.326), .0068, .004, "steel", 16)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .019, 1.326), .0048, .005, gmat, 16))

    # AP 2062A #37 Lower-Port Recessed Bowl P.4 Magnetic Compass (face-up open glass bowl on port shelf cutout)
    p4_x, p4_y, p4_z = -0.625, 4.425, 1.200
    c.box("P4 compass bracket", (p4_x, p4_y + 0.048, p4_z - 0.024), (.118, .096, .016), "frame", .003)
    c.box("P4 compass riser", (p4_x, PANEL_Y - 0.008, p4_z - 0.006), (.100, .018, .042), "frame", .002)
    c.disk("P4 compass bowl", (p4_x, p4_y, p4_z), .054, .048, "frame", 24, (0, 0, 1))
    verge_pts = [
        (p4_x + 0.050 * math.cos(math.tau * i / 28), p4_y + 0.050 * math.sin(math.tau * i / 28), p4_z + 0.028)
        for i in range(29)
    ]
    c.tube("P4 compass verge ring", verge_pts, .0055, "brass", 3)
    for gx_w, wlbl in ((-0.014, "L"), (0.014, "R")):
        c.rod(f"P4 grid wire {wlbl}", (p4_x + gx_w, p4_y - 0.044, p4_z + 0.032),
              (p4_x + gx_w, p4_y + 0.044, p4_z + 0.032), .0014, "brass", 8)
    p4_r = 0.042
    p4_card = c.card("P4 compass card", [
        (p4_x - p4_r, p4_y - p4_r, p4_z + 0.0265), (p4_x + p4_r, p4_y - p4_r, p4_z + 0.0265),
        (p4_x + p4_r, p4_y + p4_r, p4_z + 0.0265), (p4_x - p4_r, p4_y + p4_r, p4_z + 0.0265),
    ], [(0, 1, 2, 3)], "dial", facing="up", kind="card")
    set_card_uvs(p4_card, lambda vi: c.uv("Compass", *((0, 0), (1, 0), (1, 1), (0, 1))[vi]))
    c.atlas_objects.add(p4_card)
    p4_glass = c.card(
        "P4 compass glass",
        [(p4_x + 0.046 * math.cos(math.tau * i / 28), p4_y + 0.046 * math.sin(math.tau * i / 28), p4_z + 0.0295)
         for i in range(28)],
        [tuple(range(28))],
        "glass",
        facing="up",
        kind="card",
    )
    c.covers.append(p4_glass)

    # Top Center: Small D.F. Visual Indicator (#2, above Climb) & Square D.R. Compass Repeater (#5, above 6-pack/Boost gap)
    c.box("DF indicator housing", (-0.225, 4.458, 1.568), (.054, .052, .052), "frame", .005)
    c.instrument("DfIndicator", -0.225, 4.430, 1.568, 0.020, None, flange_mat="frame")
    c.box("DR compass housing", (-0.115, 4.458, 1.572), (.072, .056, .072), "black", .005)
    c.face("DR compass dial", (-0.115, 4.428, 1.572), 0.027, "Compass")
    c.covers.append(c.face("DR compass glass", (-0.115, 4.425, 1.572), 0.026))

    # 3. Center-Right Front Board: 2×4 Merlin XX Boost (top, 17 mm below Horizon) & RPM (bottom, level with 6-pack)
    #    at 83 mm pitch per Avro_Lancaster_Instrument_Panel.jpg & AP 2062A Fig. 1 (#7, #8, #9, #10, #14)
    eng_xs = (-0.075, 0.008, 0.091, 0.174)
    for idx_e, ex in enumerate(eng_xs, start=1):
        c.instrument(f"Boost{idx_e}", ex, PANEL_Y - .002, 1.425, 0.028, "needle", tile=f"Boost{idx_e}", flange_mat="oxide")
        c.instrument(f"Rpm{idx_e}", ex, PANEL_Y - .002, 1.342, 0.028, "needle", tile=f"Rpm{idx_e}", flange_mat="frame")
    # Ignition, Starter & Booster Switches along upper brow (#7, #10, #14) + Dark Ignition Placard
    c.placard_front("Ignition", 0.050, PANEL_Y - .004, 1.515, 0.115, 0.024)
    for k in range(8):
        ix_s = -0.086 + k * 0.039
        c.disk("Ignition switch nut", (ix_s, PANEL_Y - .005, 1.488), .0052, .005, "steel", 12)
        c.rod("Ignition switch toggle", (ix_s, PANEL_Y - .007, 1.488),
              (ix_s, PANEL_Y - .020, 1.496 if k % 2 == 0 else 1.480), .0022, "alloy", 10)
    # Lower Starboard Flap Position Gauge (#26) & Supercharger Switches (#25)
    c.instrument("FlapInd", 0.220, PANEL_Y - .002, 1.270, 0.024, None, tile="FlapInd", flange_mat="frame")
    c.box("Supercharger switch plate", (0.115, PANEL_Y - .006, 1.275), (.098, .012, .034), "black", .003)
    for k in range(4):
        sx_sc = 0.082 + k * 0.022
        c.disk("Supercharger nut", (sx_sc, PANEL_Y - .013, 1.275), .0048, .005, "steel", 12)
        c.rod("Supercharger toggle", (sx_sc, PANEL_Y - .015, 1.275),
              (sx_sc, PANEL_Y - .027, 1.281), .0020, "alloy", 10)

    # 4. Far Starboard Front Board: Bomb Jettison (#16), Oxygen (#18), Suction (#23), TriplePress (#20),
    # & Iconic 4 Red Feathering Buttons (#19)
    c.box("Bomb jettison switch box", (0.340, PANEL_Y - .010, 1.448), (.072, .022, .042), "black", .004)
    c.disk("Bomb jettison button", (0.340, PANEL_Y - .022, 1.448), .011, .012, "red", 16)
    c.instrument("OxygenAlt", 0.390, PANEL_Y - .002, 1.390, 0.023, None, flange_mat="frame")
    c.instrument("OxygenFlow", 0.465, PANEL_Y - .002, 1.390, 0.022, None, flange_mat="frame")
    c.instrument("Suction", 0.560, PANEL_Y - .002, 1.390, 0.023, None, flange_mat="frame")
    c.instrument("TriplePress", 0.560, PANEL_Y - .002, 1.305, 0.025, None, flange_mat="frame")
    for k in range(4):
        fx_b = 0.305 + k * 0.044
        c.disk(f"Feather bezel {k}", (fx_b, PANEL_Y - .006, 1.305), .0115, .008, "steel", 16)
        c.disk(f"Feather red button {k}", (fx_b, PANEL_Y - .011, 1.305), .0085, .012, "red", 16)

    # Flush Port Windscreen Wiper Motor tucked cleanly aft of header transom inside greenhouse
    wx, wy = -0.340, 4.414
    c.box("Windscreen wiper motor", (wx, wy, 1.770), (.054, .036, .030), "black", .004)
    c.rod("Windscreen wiper drive shaft", (wx, wy + 0.008, 1.774), (wx, wy + 0.015, 1.784), .0048, "steel", 10)
    c.rod("Windscreen wiper bracket", (wx, wy - 0.006, 1.782), (wx, wy + 0.006, 1.795), .0052, "frame", 10)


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
    # 1. NARROW CURVED SEMICIRCULAR AVRO 4-MERLIN QUADRANT DRUM
    #    (X in [-0.072, +0.072], Y = 4.24..4.44, Z = 1.11..1.28 -> clears Rpm1-4!)
    # =========================================================================
    c.box("Avro quadrant stanchion", (0.0, 4.355, 0.960), (.118, .175, .310), "frame", .008)
    c.box("Quadrant floor mount flange", (0.0, 4.355, FLOOR_Z + 0.016), (.154, .210, .022), "primer", .003)
    c.disk("Merlin semicircular drum", (0.0, 4.335, 1.205), .088, .136, "frame", 28, (1, 0, 0))
    c.disk("Merlin drum endcap L", (-0.070, 4.335, 1.205), .092, .008, "black", 28, (1, 0, 0))
    c.disk("Merlin drum endcap R", (0.070, 4.335, 1.205), .092, .008, "black", 28, (1, 0, 0))
    c.placard_front("Quadrant", 0.0, 4.245, 1.215, 0.118, 0.028)

    # 1a. 4x Cranked Rolls-Royce Merlin XX Throttles on top arc -> animated `ThrottleLever`
    thr_before = len(c.group.objects)
    for idx_t, tx in enumerate((-0.045, -0.015, 0.015, 0.045), start=1):
        c.tube(f"Throttle lever {idx_t}", [
            (tx, 4.335, 1.255), (tx, 4.335, 1.318), (tx, 4.315, 1.334),
        ], .0048, "steel", 3)
        c.knob_sculpted(f"Throttle spherical knob {idx_t}", tx, 4.310, 1.338, .0115, .0115, .0115, "black")
    c.animated_specs.append(("ThrottleLever", list(c.group.objects)[thr_before:], (0.0, 4.335, 1.205), None))

    # 1b. 4x Forward/Downward Airscrew RPM Levers on front drum -> animated `PropLever`
    prop_before = len(c.group.objects)
    for idx_p, px_l in enumerate((-0.045, -0.015, 0.015, 0.045), start=1):
        c.rod(f"RPM pitch lever {idx_p}", (px_l, 4.270, 1.165), (px_l, 4.225, 1.105), .0040, "alloy", 12)
        c.knob_sculpted(f"RPM pitch knob {idx_p}", px_l, 4.218, 1.098, .0095, .0095, .0110, "black")
    c.animated_specs.append(("PropLever", list(c.group.objects)[prop_before:], (0.0, 4.335, 1.205), None))

    # Master Fuel Cut-Off Cocks flanking quadrant drum (#30 port / #24 stbd)
    for sx_c, tag_c in ((-0.092, "Port"), (0.092, "Stbd")):
        c.box(f"Master cock box {tag_c}", (sx_c, 4.355, 1.215), (.028, .088, .062), "black", .004)
        for k in range(2):
            zc = 1.228 - k * 0.028
            c.rod(f"Master cock lever {tag_c} {k}", (sx_c, 4.345, zc), (sx_c - 0.008 * (-1 if sx_c < 0 else 1), 4.310, zc), .0032, "red", 10)
    c.disk("Quadrant friction wheel", (-0.082, 4.335, 1.205), .022, .010, "black", 20, (1, 0, 0))

    # =========================================================================
    # 2. LOW HIP-HEIGHT HYDRAULIC & TRIM BOX BESIDE PILOT RIGHT ARMREST
    #    (X = -0.10..+0.02, Y = 3.80..4.08, Z = 0.88..1.05 per AP 2062A Fig. 2!)
    # =========================================================================
    c.box("Hip control console box", (-0.045, 3.940, 0.920), (.110, .280, .235), "frame", .008)
    # Red spoked ElevatorTrimWheel (#60) right at pilot's right hip
    ew_x, ew_y, ew_z = -0.112, 3.910, 0.975
    c.disk("Elevator trim hub", (ew_x + 0.014, ew_y, ew_z), .015, .028, "steel", 16, (1, 0, 0))
    ew_b = len(c.group.objects)
    ew_pts = [(ew_x, ew_y + 0.078 * math.cos(math.tau * i / 36),
               ew_z + 0.078 * math.sin(math.tau * i / 36)) for i in range(37)]
    c.tube("Elevator trim wheel", ew_pts, .0090, "red", 3)
    for idx in (0, 9, 18, 27):
        c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z), ew_pts[idx], .0050, "red", 10)
    c.animated_specs.append(("ElevatorTrimWheel", list(c.group.objects)[ew_b:], (ew_x, ew_y, ew_z), None))

    # Red RudderTrimWheel (#61) & Aileron Trim Wheel (#59) on top/aft face
    rw_x, rw_y, rw_z = -0.045, 3.845, 1.055
    c.disk("Rudder trim hub", (rw_x, rw_y, rw_z - 0.012), .012, .022, "brass", 16, (0, 0, 1))
    rw_b = len(c.group.objects)
    rw_pts = [(rw_x + 0.036 * math.cos(math.tau * i / 28),
               rw_y + 0.036 * math.sin(math.tau * i / 28), rw_z) for i in range(29)]
    c.tube("Rudder trim wheel", rw_pts, .0065, "black", 3)
    for idx in (0, 9, 18):
        c.rod("Rudder trim spoke", (rw_x, rw_y, rw_z), rw_pts[idx], .0038, "steel", 10)
    c.animated_specs.append(("RudderTrimWheel", list(c.group.objects)[rw_b:], (rw_x, rw_y, rw_z), None))

    # Animated Undercarriage (#62 + #63 safety gate) & Flaps (#58) levers at hip console front
    for sx_h, n_name, hcol, sy_tip in (
        (-0.075, "GearLever", "red", 4.045),
        (-0.025, "FlapLever", "black", 3.995),
    ):
        c.box(f"{n_name} gate slot", (sx_h, 4.020, 1.042), (.014, .092, .008), "black", .001)
        if n_name == "GearLever":
            c.box("Undercarriage safety gate", (sx_h, 4.025, 1.062), (.024, .028, .028), "red", .002)
        h_before = len(c.group.objects)
        c.rod(f"{n_name} shaft", (sx_h, 4.020, 1.036), (sx_h, sy_tip, 1.115), .0050, "steel", 12)
        c.knob_sculpted(f"{n_name} knob", sx_h, sy_tip, 1.122, .012, .012, .012, hcol)
        c.animated_specs.append((n_name, list(c.group.objects)[h_before:], (sx_h, 4.020, 1.036), None))

    # =========================================================================
    # 3. PORT PILOT SIDEWALL: Vertical Equipment Boxes (AP 2062A Fig. 2 — NO shelf!)
    # =========================================================================
    ox_pwall = min(hull_outer_x(3.90, 1.14, hull_bvh, skin_bvh) - 0.044, 0.775)
    c.box("Port sidewall control rail", (-ox_pwall, 3.880, 1.135), (.024, 1.060, .145), "frame", .004)
    for by, bh, bname in (
        (4.24, .115, "Auto controls attitude box"),
        (4.02, .110, "Beam approach control unit"),
        (3.80, .105, "Pilot mixer intercom box"),
        (3.56, .110, "Bomb doors control box"),
    ):
        c.box(bname, (-ox_pwall + 0.042, by, 1.142), (.072, .165, bh), "black", .005)
        c.disk(f"{bname} knob", (-ox_pwall + 0.082, by, 1.142), .013, .010, "steel", 14, (1, 0, 0))
    c.placard_side("Radio", -ox_pwall + 0.080, 3.920, 1.055, .145, .040, side_x=1.0)
    # Pneumatic wheel brake handle mounted vertically along port forward frame (#55)
    c.rod("Pneumatic brake arm", (-ox_pwall + 0.055, 4.350, 1.125), (-ox_pwall + 0.072, 4.310, 1.215), .0055, "steel", 10)
    c.knob_sculpted("Pneumatic brake knob", -ox_pwall + 0.074, 4.305, 1.222, .0095, .0095, .012, "black")
    # Corrugated Oxygen Hose running cleanly above port boxes along sill (#50)
    c.tube("Pilot corrugated oxygen hose", [
        (-ox_pwall + 0.028, 4.180, 1.210), (-ox_pwall + 0.028, 3.900, 1.210),
        (-ox_pwall + 0.028, 3.550, 1.205), (-ox_pwall + 0.028, 3.150, 1.185),
    ], .0090, "rubber", 4)

    # =========================================================================
    # 4. TALL VERTICAL STARBOARD FLIGHT ENGINEER'S PANEL (AP 2062A Fig. 3 / p.24)
    #    Live OilTemp1-4 + Coolant1-4 (instrument_side facing -X!), OilPress1-4,
    #    Ammeter, 6x FuelQty tanks, Fuel Warning Lamps & Rotary Fuel Tank Cocks!
    # =========================================================================
    ox_eng = min(hull_outer_x(3.75, 1.49, hull_bvh, skin_bvh) - 0.048, 0.700)
    c.box("Flight engineer vertical board", (ox_eng, 3.740, 1.245), (.026, 1.040, .490), "subpanel", .005)
    c.box("Flight engineer lower plinth", (ox_eng - 0.012, 3.740, 0.900), (.052, 1.020, .195), "frame", .005)
    c.box("Flight engineer board frame", (ox_eng + 0.014, 3.740, 1.245), (.014, 1.060, .506), "frame", .004)
    x_face = ox_eng - 0.014

    c.placard_side("Engineer", x_face - 0.002, 4.060, 1.472, .156, .034, side_x=-1.0)
    c.placard_side("Fuel", x_face - 0.002, 3.600, 1.025, .156, .034, side_x=-1.0)

    # 4x3 Merlin Engine Engineer Columns (Y = 4.185, 4.105, 4.025, 3.945 — 80 mm pitch >= 55 mm bezels!)
    eng_fe_ys = (4.185, 4.105, 4.025, 3.945)
    for idx_e, ey in enumerate(eng_fe_ys, start=1):
        c.instrument_side(f"EngineOilPress{idx_e}", x_face, ey, 1.428, 0.022, None, tile="OilPress", flange_mat="frame", facing_x=-1.0)
        c.instrument_side(f"OilTemp{idx_e}", x_face, ey, 1.356, 0.025, "needle", tile=f"OilTemp{idx_e}", flange_mat="frame", facing_x=-1.0)
        c.instrument_side(f"Coolant{idx_e}", x_face, ey, 1.284, 0.025, "needle", tile=f"Coolant{idx_e}", flange_mat="frame", facing_x=-1.0)

    # Ammeter (#64) + Voltmeter
    c.instrument_side("StbdAmmeter", x_face, 3.845, 1.428, 0.024, None, tile="Ammeter", flange_mat="frame", facing_x=-1.0)
    c.instrument_side("StbdVoltsAmps", x_face, 3.765, 1.428, 0.024, None, tile="VoltsAmps", flange_mat="frame", facing_x=-1.0)

    # 6x Tank Fuel Contents Gauges (#69 — outer, mid, inner L/R!)
    for idx_f, (fy, fz) in enumerate((
        (3.820, 1.228), (3.745, 1.228), (3.670, 1.228), (3.595, 1.228),
        (3.745, 1.158), (3.670, 1.158),
    ), start=1):
        c.instrument_side(f"FuelQty_{idx_f}", x_face, fy, fz, 0.022, None, tile="FuelQty", flange_mat="frame", facing_x=-1.0)

    # Fuel Pressure Warning Lamps (#74) + Fuel Pump Switches (#73)
    for ky in range(4):
        wy = 3.835 - ky * 0.052
        c.disk(f"Fuel warn bezel {ky}", (x_face - 0.004, wy, 1.352), .0080, .006, "steel", 14, (1, 0, 0))
        c.disk(f"Fuel warn lamp {ky}", (x_face - 0.008, wy, 1.352), .0055, .005, "amber", 14, (1, 0, 0))
        c.rod(f"Fuel pump toggle {ky}", (x_face - 0.004, wy, 1.302), (x_face - 0.018, wy, 1.307), .0022, "alloy", 10)

    # 4 Large Starboard Fuel Tank Selector Cocks (#72) along lower half
    for idx_v, (vy, vz, vcol) in enumerate((
        (3.820, 1.088, "red"), (3.730, 1.088, "red"),
        (3.640, 1.088, "yellow"), (3.550, 1.088, "red"),
    ), start=1):
        c.disk(f"Fuel tank cock boss {idx_v}", (x_face - 0.010, vy, vz), .017, .012, "brass", 18, (1, 0, 0))
        c.box(f"Fuel tank cock handle {idx_v}", (x_face - 0.020, vy, vz), (.010, .044, .012), vcol, .003)

    # Guarded 24V Electrical Breakers & Emergency Hand Pump (aft on board Y = 3.30..3.48)
    for rx_i, by in enumerate((3.42, 3.36, 3.30)):
        for rz_j, bz in enumerate((1.36, 1.31, 1.26, 1.21)):
            c.disk("Breaker collar", (x_face - 0.004, by, bz), .0065, .005, "steel", 12, (1, 0, 0))
            c.disk("Breaker plunger", (x_face - 0.009, by, bz), .0045, .008, "black", 12, (1, 0, 0))
    c.box("Engineer hydraulic hand pump", (ox_eng - 0.055, 3.340, 1.040), (.048, .105, .048), "alloy", .005)
    c.rod("Engineer hand pump handle", (ox_eng - 0.055, 3.340, 1.060), (ox_eng - 0.065, 3.300, 1.180), .0065, "steel", 12)
    c.knob_sculpted("Engineer hand pump grip", ox_eng - 0.065, 3.298, 1.188, .010, .010, .014, "yellow")

    c.box("Engineer oxygen regulator", (ox_eng - 0.055, 3.280, 1.415), (.065, .115, .075), "oxygen_blue", .006)
    c.disk("Engineer oxygen valve", (ox_eng - 0.090, 3.280, 1.415), .016, .012, "green", 16, (1, 0, 0))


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
        (-0.74, 1.20), (0.74, 1.20), (0.70, 1.44), (0.16, 1.53), (-0.18, 1.53), (-0.70, 1.44),
    ], PANEL_Y + 0.012, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.76, 1.22), (-0.76, FLOOR_Z), (0.76, FLOOR_Z), (0.76, 1.22),
        (0.48, 1.62), (-0.48, 1.62),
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
        ext_b = ext["build"]
        build_cabin(c, ext_b)
        build_canopy(c, ext_b)
        build_panel(c, ext_b)
        build_consoles(c, ext_b)
        build_shadow_proxy(c, ext_b)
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
