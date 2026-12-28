"""Build the showcase Douglas A-20G-25 Havoc attack bomber cockpit (USAAF 9th AF, mid-1944).

Fitted directly to `a20g_lod0.glb` exterior BVHs (`ExteriorStatic`: airframe,
greenhouse glass, canopy frames) so the pilot station — curved USAAF Interior Green
(ANA 611) sidewalls, Zinc Chromate Yellow (ANA 603) structural pockets & floor ribs,
matte black crinkle flat-faced USAAF main instrument panel, dead-center N-3B/N-6
optical reflector gunsight, angled heavy-framed armoured windscreen & hinged
greenhouse canopy framing, Douglas twin-horn Y-yoke control wheel + cast USAAF
rudder pedals, port twin Wright R-2600-23 Cyclone power quadrant / cowl-flap /
gear & flap handles / 3-axis trim wheels / bomb-bay salvo box, starboard SCR-274N/522
VHF radio / guarded electrical breakers / A-12 demand oxygen regulator + corrugated
hose / emergency hydraulic hand-pump, and aft pilot armour bulkhead + leather headrest —
seals cleanly with zero exterior skin penetration and zero floating parts while
preserving every live node and material contract expected by `FighterCockpit.cs`
(`Fit.Havoc`).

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
        corrugated_hose,
        fairing_gusset_web,
        gated_quadrant_deck,
        hex_bolt,
        knurled_handwheel,
        padded_roll,
        quilted_diamond_panel,
        rivet_frame_strip,
        sculpted_headrest,
        smooth_path,
    )
    from gunsight_geometry import corner_ear  # noqa: E402


# ---------------------------------------------------------------------------
# Authoritative Douglas A-20G-25 Havoc Cockpit Coordinates (Blender Frame)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG.
# ---------------------------------------------------------------------------

PILOT_EYE = (0.0, 1.900, 1.120)
FLOOR_Z = 0.280
PANEL_Y = 2.500
BLIND_Y = 2.484
AFT_BULKHEAD_Y = 1.410
FWD_FIREWALL_Y = 2.840


# ---------------------------------------------------------------------------
# 2048x2048 Showcase USAAF Twin Wright R-2600-23 Cyclone Dial & Placard Atlas (6x6)
# Calibrated 1:1 to FighterCockpit.cs Fit.Havoc sweeps (mph, ft, fpm, RPM, inHg, CHT, Oil).
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "a20g"
ART_PX = 512

# Exact UsClimbMarks & ClimbAngles from FighterCockpit.cs (1000 ft/min)
US_CLIMB_MARKS = ("6", "4", "2", "1", "0", "1", "2", "4", "6")
US_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# (title, unit, marks, angles_cw_from_12, minor_divisions)
A20_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.Havoc: Linear(mph, 0, 450, -144, 144)
    "Airspeed": ("AIR SPEED", "M.P.H.", (0, 50, 100, 150, 200, 250, 300, 350, 400, 450),
                 tuple(-144 + 288 * i / 9 for i in range(10)), 5),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("RATE OF CLIMB", "1000 FT/MIN", US_CLIMB_MARKS, US_CLIMB_ANGLES, 2),
    "Altitude": ("ALTIMETER", "FEET x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "x1000", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("GYRO COMPASS", "USAAF", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("TURN & BANK", "AN 5820-1", (), (), 1),
    "Clock": ("ELAPSED TIME", "8 DAYS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    # FighterCockpit.cs Fit.Havoc: Linear(rpm, 0, 3500, -135, 135)
    "RpmLeft": ("TACHOMETER L", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "RpmRight": ("TACHOMETER R", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                 tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    # FighterCockpit.cs Fit.Havoc: Linear(map, 10, 60, -135, 135)
    "BoostLeft": ("MAN PRESS L", "IN. HG", (10, 20, 30, 40, 50, 60),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "BoostRight": ("MAN PRESS R", "IN. HG", (10, 20, 30, 40, 50, 60),
                   tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    # FighterCockpit.cs Fit.Havoc: Linear(chtC, 0, 300, -135, 135)
    "CoolantLeft": ("CYL HEAD L", "°C", (0, 50, 100, 150, 200, 250, 300),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "CoolantRight": ("CYL HEAD R", "°C", (0, 50, 100, 150, 200, 250, 300),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    # FighterCockpit.cs Fit.Havoc: Linear(oilC, 0, 120, -135, 135)
    "OilTempLeft": ("OIL TEMP L", "°C", (0, 20, 40, 60, 80, 100, 120),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTempRight": ("OIL TEMP R", "°C", (0, 20, 40, 60, 80, 100, 120),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilPressLeft": ("OIL PRESS L", "P.S.I.", (0, 25, 50, 75, 100),
                     (-135, -67.5, 0, 67.5, 135), 5),
    "OilPressRight": ("OIL PRESS R", "P.S.I.", (0, 25, 50, 75, 100),
                      (-135, -67.5, 0, 67.5, 135), 5),
    "FuelQty": ("FUEL QTY", "U.S. GAL", (0, 100, 200, 300, 400),
                (-135, -67.5, 0, 67.5, 135), 4),
    "FuelAux": ("AUX TANK", "U.S. GAL", (0, 50, 100, 150, 200),
                (-135, -67.5, 0, 67.5, 135), 5),
    "BrakePress": ("BRAKE PRESS", "P.S.I.", (0, 250, 500, 750, 1000),
                   (-135, -67.5, 0, 67.5, 135), 5),
    "FlapPos": ("FLAP POSITION", "UP / DOWN", ("UP", "1/4", "1/2", "3/4", "DN"),
                (-135, -67.5, 0, 67.5, 135), 5),
    "Hydraulic": ("HYD PRESS", "P.S.I.", (0, 500, 1000, 1500),
                  (-135, -45, 45, 135), 5),
    # Corrected function: the 0-5 x100 psi gauge is oxygen PRESSURE; add true flow blinker
    "OxygenPress": ("OXYGEN PRESS", "P.S.I. x100", (0, 1, 2, 3, 4, 5),
                    (-135, -81, -27, 27, 81, 135), 5),
    "OxygenFlow": ("OXYGEN FLOW", "BLINKER", (), (), 1),
    "PitchTrim": ("ELEV TRIM", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AIL TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUD TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
}

A20_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # Airspeed 0-450 mph: green 120-320 (-67..+61), yellow 320-385 (+61..+102), red 385-450 (+102..+144)
    "Airspeed": [(-67, 61, (58, 152, 68)), (61, 102, (218, 172, 42)), (102, 144, (202, 46, 36))],
    # R-2600-23 RPM 0-3500: green 1600-2300 (-12..+42), yellow 2300-2600 (+42..+66), red 2600-3500 (+66..+135)
    "RpmLeft": [(-12, 42, (58, 152, 68)), (42, 66, (218, 172, 42)), (66, 135, (202, 46, 36))],
    "RpmRight": [(-12, 42, (58, 152, 68)), (42, 66, (218, 172, 42)), (66, 135, (202, 46, 36))],
    # R-2600-23 MAP 10-60 inHg: green 24-38 (-59..+16), yellow 38-44 (+16..+49), red 44-60 (+49..+135)
    "BoostLeft": [(-59, 16, (58, 152, 68)), (16, 49, (218, 172, 42)), (49, 135, (202, 46, 36))],
    "BoostRight": [(-59, 16, (58, 152, 68)), (16, 49, (218, 172, 42)), (49, 135, (202, 46, 36))],
    # CHT 0-300 C: green 120-220 (-27..+63), yellow 220-260 (+63..+99), red 260-300 (+99..+135)
    "CoolantLeft": [(-27, 63, (58, 152, 68)), (63, 99, (218, 172, 42)), (99, 135, (202, 46, 36))],
    "CoolantRight": [(-27, 63, (58, 152, 68)), (63, 99, (218, 172, 42)), (99, 135, (202, 46, 36))],
    # Oil Temp 0-120 C: green 40-80 (-45..+45), yellow 80-95 (+45..+79), red 95-120 (+79..+135)
    "OilTempLeft": [(-45, 45, (58, 152, 68)), (45, 79, (218, 172, 42)), (79, 135, (202, 46, 36))],
    "OilTempRight": [(-45, 45, (58, 152, 68)), (45, 79, (218, 172, 42)), (79, 135, (202, 46, 36))],
    "OilPressLeft": [(-135, -54, (202, 46, 36)), (27, 108, (58, 152, 68))],
    "OilPressRight": [(-135, -54, (202, 46, 36)), (27, 108, (58, 152, 68))],
    "FuelQty": [(-135, -95, (202, 46, 36))],
    "FuelAux": [(-135, -90, (202, 46, 36))],
    "BrakePress": [(-18, 63, (58, 152, 68))],
    "Hydraulic": [(9, 63, (58, 152, 68))],
    "OxygenPress": [(-135, -90, (202, 46, 36)), (-45, 135, (58, 142, 192))],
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
    "Hydraulic": "AN 5771-4",
    "OxygenPress": "AN 6021-1A",
}

# Authentic USAAF Douglas A-20G-25 Havoc etched placards: (line1, line2, aspect, style)
A20_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Sight": ("TYPE N-3B / N-6 REFLECTOR", "GUNSIGHT  ·  DIMMER", 3.0, "dark"),
    "Armament": ("6x .50 CAL GUNS  ·  BOMB BAY", "MASTER · NOSE GUNS · BAY · SALVO", 4.82, "red"),
    "Power": ("WRIGHT R-2600-23 QUADRANT", "THROTTLE · PROP · MIXTURE", 3.4, "dark"),
    "CowlFlaps": ("COWL FLAPS · GEAR · FLAPS", "OPEN · TRAIL · CLSD  |  UP / DN", 3.6, "dark"),
    "Trim": ("3-AXIS TRIM CONTROLS", "ELEV · RUDDER · AILERON", 4.69, "dark"),
    "GearLamps": ("TRICYCLE GEAR", "L  ·  UP  ·  R", 4.7, "dark"),
    "Radio": ("SCR-274N / SCR-522 VHF", "COMMAND RADIO · A · B · C · D", 4.35, "dark"),
    "Electrical": ("ELECTRICAL & CIRCUIT BREAKERS", "BATT · GEN L/R · IGN · PITOT · LTS", 4.0, "dark"),
    "OxygenReg": ("TYPE A-12 DEMAND OXYGEN", "AUTO-MIX · 100% · EMERG", 3.4, "blue"),
    "HydPump": ("HYDRAULIC HAND PUMP", "EMERG GEAR · FLAPS · BOMB BAY", 3.4, "yellow"),
    "GunPanel": ("GUN SELECTOR SWITCH PANEL", "MASTER · NOSE GUNS · WING GUNS", 4.4, "dark"),
    "BombPanel": ("BOMB CONTROL PANEL", "RELEASE · DOORS · SALVO", 4.2, "red"),
    "FuelSelector": ("FUEL TANK SELECTOR", "MAIN · AUX · CROSSFEED", 4.2, "dark"),
    "UpperElec": ("UPPER ELECTRICAL PANEL", "BATT · GEN L/R · IGN · LIGHTS", 4.5, "dark"),
    "LowerElec": ("LOWER ELECTRICAL PANEL", "PITOT · INSTR · RADIO · NAV", 4.5, "dark"),
    "NoSmoking": ("NO SMOKING", "FASTEN SAFETY BELT", 3.6, "dark"),
    "Intercom": ("INTERPHONE", "CALL · RADIO · BOTH", 3.0, "light"),
    "Ignition": ("IGNITION SWITCHES", "LEFT · BOTH · RIGHT · OFF", 3.4, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(A20_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(A20_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_a20g_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase USAAF A-20G-25 Twin R-2600 Cyclone dial & placard atlas."""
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

    for idx, (name, spec) in enumerate(A20_DIALS.items()):
        rng = random.Random(idx * 173 + 2025)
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

        for a0, a1, col in A20_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                if len(marks) >= 10:
                    fsize = 24
                    rad_txt = 152
                elif len(marks) >= 8:
                    fsize = 28
                    rad_txt = 152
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
            y_lbl = 196 if name in {"PitchTrim", "RollTrim", "YawTrim", "OxygenPress"} else 186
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

        elif name == "OxygenFlow":
            draw.ellipse((c - 58, c - 52, c + 58, c + 64), fill=(20, 24, 20), outline=(84, 96, 86), width=5)
            draw.rectangle((c - 32, c - 14, c + 32, c + 28), fill=(194, 206, 184))
            draw.line((c - 72, c + 6, c - 58, c + 6), fill=muted, width=5)
            draw.line((c + 58, c + 6, c + 72, c + 6), fill=muted, width=5)

        elif name in {"OilPressLeft", "OilPressRight", "FuelAux", "BrakePress", "Hydraulic", "Clock", "OxygenPress"}:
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
                    "OilPressLeft": 54.0,
                    "OilPressRight": 58.0,
                    "FuelAux": 72.0,
                    "BrakePress": 42.0,
                    "Hydraulic": 44.0,
                    "OxygenPress": 68.0,
                }[name]
                px1, py1 = dial_pt(ang_park, 174)
                px0, py0 = dial_pt(ang_park + 180, 36)
                draw.line((px0, py0, px1, py1), fill=ink, width=8)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip


    for name, (l1, l2, aspect, style) in A20_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (24, 26, 24),
            "red": (126, 26, 22),
            "yellow": (176, 138, 28),
            "blue": (30, 64, 94),
            "light": (222, 224, 214),
        }
        fg_map = {
            "dark": ((236, 234, 214), (186, 188, 176), (154, 156, 148)),
            "red": ((248, 242, 230), (228, 212, 200), (224, 206, 194)),
            "yellow": ((20, 22, 20), (38, 36, 24), (52, 46, 28)),
            "blue": ((238, 242, 246), (194, 214, 230), (168, 194, 214)),
            "light": ((24, 26, 24), (58, 62, 56), (92, 96, 88)),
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
    """Synthesize seamless 512x512 procedural USAAF ANA 611 Interior Green, Zinc Chromate Yellow,
    matte black crinkle, Dull Dark Green frame, brushed aluminum alloy, dark leather, and ribbed rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19440620)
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

    # 1. USAAF Matte Black Crinkle Instrument Panel (#202221)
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

    # 2. USAAF Interior Green (ANA 611 / FS 34151) matte enamel over aluminum (#566a40)
    grain_x = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    ig_h = 0.28 * grain_x + 0.42 * _tile_noise(64) + 0.30 * _tile_noise(16)
    ig_alb = np.zeros((n, n, 3), dtype=np.uint8)
    ig_alb[..., 0] = np.clip(86 + ig_h * 20, 58, 118)
    ig_alb[..., 1] = np.clip(106 + ig_h * 24, 74, 140)
    ig_alb[..., 2] = np.clip(64 + ig_h * 16, 44, 92)
    ig_nrm = _height_to_normal(ig_h, 1.25)
    ig_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ig_orm[..., 0] = 255
    ig_orm[..., 1] = np.clip(154 + ig_h * 28, 116, 200)
    ig_orm[..., 2] = 36

    # 3. USAAF Dull Dark Green (ANA 606) canopy framing & structural channels (#3d4f33)
    ddg_h = 0.25 * _tile_noise(96) + 0.45 * _tile_noise(28) + 0.30 * _tile_noise(12)
    ddg_alb = np.zeros((n, n, 3), dtype=np.uint8)
    ddg_alb[..., 0] = np.clip(61 + ddg_h * 18, 40, 88)
    ddg_alb[..., 1] = np.clip(79 + ddg_h * 20, 54, 108)
    ddg_alb[..., 2] = np.clip(51 + ddg_h * 14, 34, 76)
    ddg_nrm = _height_to_normal(ddg_h, 1.15)
    ddg_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ddg_orm[..., 0] = 255
    ddg_orm[..., 1] = np.clip(124 + ddg_h * 26, 90, 170)
    ddg_orm[..., 2] = 58

    # 4. Zinc Chromate Yellow (ANA 603) structural pockets, floor ribs & footwell webs (#a6a036)
    zc_h = 0.35 * _tile_noise(72) + 0.40 * _tile_noise(24) + 0.25 * _tile_noise(10)
    zc_alb = np.zeros((n, n, 3), dtype=np.uint8)
    zc_alb[..., 0] = np.clip(164 + zc_h * 24, 122, 198)
    zc_alb[..., 1] = np.clip(158 + zc_h * 24, 118, 192)
    zc_alb[..., 2] = np.clip(54 + zc_h * 16, 34, 82)
    zc_nrm = _height_to_normal(zc_h, 1.3)
    zc_orm = np.zeros((n, n, 3), dtype=np.uint8)
    zc_orm[..., 0] = 255
    zc_orm[..., 1] = np.clip(152 + zc_h * 26, 114, 194)
    zc_orm[..., 2] = 40

    # 5. Brushed 24S-T Alclad Aluminum Alloy (yoke, pedals, quadrant gates, linkages)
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

    # 6. Dark Pebbled Leather (seat cushion, backrest pad, headrest, glare-shield crash pad)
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

    # 7. Ribbed Vulcanized Dark Rubber (floor mat, bellows boot, yoke grips, corrugated O2 hose)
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
# Exterior LOD0 BVH & Exact CanopyGlass Ring Extraction (`ExteriorStatic`)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import a20g_lod0.glb once to extract airframe, glass, and full hull BVHs + exact CanopyGlass rings."""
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

    # Extract exact CanopyGlass cross-section rings:
    # - ws_foot at Y=2.740 (4 verts: stbd sill, WS_FR, WS_FL, port sill)
    # - glass_rings at Y=2.440..1.398 (6 angular 7-point greenhouse rings)
    glass_idx = mats.index("glass")
    by_y: dict[float, list[tuple[float, float, float]]] = {}
    seen: dict[float, set[tuple[int, int]]] = {}
    for p in obj.data.polygons:
        if p.material_index != glass_idx:
            continue
        for vi in p.vertices:
            v = wverts[vi]
            yk = round(v.y, 3)
            if not (1.38 <= yk <= 2.76):
                continue
            key_xz = (int(round(v.x * 10000)), int(round(v.z * 10000)))
            s = seen.setdefault(yk, set())
            if key_xz not in s:
                s.add(key_xz)
                by_y.setdefault(yk, []).append((float(v.x), float(v.y), float(v.z)))

    def _symmetrise_ring(pts: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
        z_min = min(p[2] for p in pts)
        pts_sorted = sorted(pts, key=lambda p: math.atan2(p[2] - (z_min - 0.05), p[0]))
        n = len(pts_sorted)
        sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * n
        half = n // 2
        y_avg = sum(p[1] for p in pts_sorted) / n
        for i in range(half):
            a, b = pts_sorted[i], pts_sorted[n - 1 - i]
            x = 0.5 * (abs(a[0]) + abs(b[0]))
            z = 0.5 * (a[2] + b[2])
            sym[i] = (x, y_avg, z)
            sym[n - 1 - i] = (-x, y_avg, z)
        if n % 2 == 1:
            sym[half] = (0.0, y_avg, pts_sorted[half][2])
        return sym

    ws_foot: list[tuple[float, float, float]] | None = None
    glass_rings: list[list[tuple[float, float, float]]] = []
    for yk in sorted(by_y.keys(), reverse=True):
        pts = by_y[yk]
        if yk > 2.65 and len(pts) == 4:
            ws_foot = _symmetrise_ring(pts)
        elif 1.38 <= yk <= 2.53 and len(pts) == 7:
            glass_rings.append(_symmetrise_ring(pts))

    assert ws_foot is not None and len(ws_foot) == 4, f"expected 4-pt ws_foot at Y=2.74, got {ws_foot}"
    assert len(glass_rings) == 6, f"expected 6 CanopyGlass rings (Y=2.44..1.40), got {len(glass_rings)}"

    return {
        "air_bvh": bvh_for({"airframe"}),
        "glass_bvh": bvh_for({"glass"}),
        "hull_bvh": bvh_for(None),
        "ws_foot": ws_foot,
        "glass_rings": glass_rings,
    }


def fuselage_outer_x(y: float, z: float, air_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of the A-20G fuselage at (y, z)."""
    hit, _, _, _ = air_bvh.ray_cast(Vector((0.95, y, z)), Vector((-1.0, 0.0, 0.0)), 0.94)
    if hit is not None and 0.02 < abs(hit.x) < 0.78:
        return abs(hit.x)
    return 0.0


def canopy_sill_at(
    y: float,
    glass_rings: list[list[tuple[float, float, float]]],
    ws_foot: list[tuple[float, float, float]] | None = None,
) -> tuple[float, float]:
    """Interpolate exterior CanopyGlass bottom sill (x > 0, z) along extracted rings."""
    pts = [(r[0][1], abs(r[0][0]), r[0][2]) for r in glass_rings]
    if ws_foot is not None:
        pts.insert(0, (ws_foot[0][1], abs(ws_foot[0][0]), ws_foot[0][2]))
    if y >= pts[0][0]:
        return pts[0][1], pts[0][2]
    if y <= pts[-1][0]:
        return pts[-1][1], pts[-1][2]
    for (y0, x0, z0), (y1, x1, z1) in zip(pts, pts[1:]):
        if y0 >= y >= y1:
            t = (y0 - y) / max(1e-6, y0 - y1)
            return x0 * (1.0 - t) + x1 * t, z0 * (1.0 - t) + z1 * t
    return 0.520, 0.925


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
# Showcase Douglas A-20G-25 Havoc Cockpit Builder Context
# ---------------------------------------------------------------------------


class HavocShowcaseCockpit:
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
        zinc_alb, zinc_nrm, zinc_orm = surface_maps["zinc"]
        alloy_alb, alloy_nrm, alloy_orm = surface_maps["alloy"]
        leather_alb, leather_nrm, leather_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names avoid SpitfireCockpit.SetFinishes legacy overrides so Godot
        # preserves our procedural USAAF ANA 611 / Zinc Chromate / crinkle / alloy / leather / rubber PBR maps,
        # while matching cockpit_geometry.toml globs (*Frame*, *Crackle*, *Blind*).
        panel_mat = image_material("A20PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("A20BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        green_mat = image_material("A20InteriorGreenTub", green_alb, green_nrm, uv_scale=2.4, orm_path=green_orm)
        frame_mat = image_material("A20DullGreenFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        zinc_mat = image_material("A20ZincChromate", zinc_alb, zinc_nrm, uv_scale=2.8, orm_path=zinc_orm)
        alloy_mat = image_material("A20BrushedAlloy", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm)
        leather_mat = image_material("A20Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("A20Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": green_mat,
            "frame": frame_mat,
            "flange": material("A20FrameFlange", (.048, .064, .040), .44, .24),
            "zinc_chromate": zinc_mat,
            "alloy": alloy_mat,
            "steel": material("A20GunmetalSteel", (.24, .25, .24), .34, .82),
            "fastener": material("A20Fasteners", (.34, .35, .33), .36, .74),
            "black": material("A20Bakelite", (.020, .019, .018), .36, .03),
            "brass": material("A20Brass", (.44, .28, .084), .34, .84),
            "copper": material("A20Copper", (.46, .20, .092), .38, .80),
            "oxide": material("A20OxidePrimer", (.155, .068, .044), .54, .20),
            "red": material("A20Red", (.48, .036, .022), .38, .05),
            "yellow": material("A20Yellow", (.76, .50, .032), .42, .02),
            "green": material("A20GreenLamp", (.065, .210, .088), .32, .04),
            "blue": material("A20PropBlue", (.048, .148, .340), .38, .08),
            "oxygen_blue": material("A20OxygenBlue", (.048, .095, .148), .44, .18),
            "optic": material("A20BlueOptic", (.048, .096, .155), .16, .24),
            "leather": leather_mat,
            "quilt": material("A20QuiltPad", (.056, .080, .050), .86, .02),
            "webbing": material("A20Webbing", (.31, .26, .15), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("A20Needle", (.86, .84, .64), .48, .04),
            "armour_edge": material("A20ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("A20ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("A20SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("A20DialAtlas", atlas_path, roughness=.64, metallic=.04),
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
        spec = A20_PLACARDS.get(slot_key)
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
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial", kind="card")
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
            # side=0: text reads across the aircraft (+X), top forward (+Y)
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
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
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
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "A20DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "A20DialAtlas") -> None:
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
        glass_rings = ext["glass_rings"]
        ws_foot = ext["ws_foot"]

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
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "QuarterPanes", "ArmourPane",
                              "ArmourEdge", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                _, sill_z = canopy_sill_at(p.y, glass_rings, ws_foot)
                if p.z > sill_z - 0.005:
                    continue
                ox = fuselage_outer_x(p.y, p.z, air_bvh)
                if abs(p.x) > ox + 0.001:
                    pen_mm = (abs(p.x) - ox) * 1000.0
                    penetrations += 1
                    prev = by_obj.get(nm, (0, 0.0, ""))
                    info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) > ox={ox:.3f}"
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
        _, _, _, dist = glass_bvh.find_nearest(eye_v)
        print(f"Pilot eye nearest canopy glazing: {dist * 1000.0:.2f} mm")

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
        print(f"Douglas A-20G-25 Havoc cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Watertight USAAF Interior Green / Zinc Chromate Cabin Tub, Bulkheads,
# Armoured Bucket Seat, Douglas Twin-Horn Y-Yoke & Cast USAAF Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: HavocShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    glass_rings = ext["glass_rings"]
    ws_foot = ext["ws_foot"]

    # Watertight curved ANA 611 Interior Green tub spanning Y = 1.020 (aft bulkhead) to Y = 2.460 (forward firewall)
    # Inset strictly >= 22 mm inside ExteriorStatic fuselage airframe skin -> zero exterior penetration!
    ys = [AFT_BULKHEAD_Y - 0.010 + i * (FWD_FIREWALL_Y - (AFT_BULKHEAD_Y - 0.010)) / 24 for i in range(25)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        sx_sill, sz = canopy_sill_at(y, glass_rings, ws_foot)
        z_levels = [FLOOR_Z - 0.030, FLOOR_Z + 0.050, 0.450, 0.600, 0.740, 0.855]
        inset = 0.022
        pts = [(0.0, y, FLOOR_Z - 0.035)]
        for z in z_levels:
            if z >= sz - 0.012:
                continue
            ox = fuselage_outer_x(y, z, air_bvh)
            pts.append(_clamp_inside_skin(max(0.03, ox - inset), y, z, air_bvh, margin=inset))
        z_top = sz - 0.004
        ox_top = fuselage_outer_x(y, z_top, air_bvh)
        x_top = sx_sill - 0.014 if ox_top <= 0.02 else min(sx_sill - 0.014, ox_top - inset)
        pts.append(
            _clamp_inside_skin(max(0.03, x_top), y, z_top, air_bvh, margin=inset)
            if y > 2.740
            else (max(0.03, x_top), y, z_top)
        )
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Pilot cockpit tub shell", rings, "paint", thickness=0.006, smooth=True)

    # Forward nose-gun bay firewall sealing Y = FWD_FIREWALL_Y (2.460)
    fwd_zs = (FLOOR_Z - 0.02, 0.42, 0.58, 0.74, 0.84, 0.89)
    fwd_sb = [(max(0.06, fuselage_outer_x(FWD_FIREWALL_Y - 0.01, z, air_bvh) - 0.028), z) for z in fwd_zs]
    lip_fwd = [(-x, z) for x, z in reversed(fwd_sb)] + fwd_sb
    c.plate("Forward armament bay firewall", lip_fwd, FWD_FIREWALL_Y - 0.015, .018, "zinc_chromate", .003)

    # Aft pilot bulkhead & armoured seat backing at AFT_BULKHEAD_Y (1.030, ahead of Martin 250CE dorsal turret)
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.02, 0.44, 0.60, 0.76, 0.88, 0.95, 0.990)
    aft_sb = [(max(0.08, fuselage_outer_x(y_aft, z, air_bvh) - 0.030), z) for z in aft_zs]
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft cockpit partition bulkhead", lip_aft, y_aft, .024, "paint", .004)
    # Zinc Chromate structural stiffener webs & lightening channels on aft bulkhead
    for bx in (-0.34, -0.18, 0.18, 0.34):
        c.box("Aft bulkhead stiffener", (bx, y_aft + .026, 0.62), (.020, .018, .64), "zinc_chromate", .002)
    # Heavy 3/8-inch steel pilot back & head armour plate bolted onto aft bulkhead
    c.plate("Pilot head and back armour plate", [
        (-0.22, 0.42), (0.22, 0.42), (0.22, 0.94), (0.16, 1.120), (-0.16, 1.120), (-0.22, 0.94),
    ], y_aft + .028, .016, "frame", .005)
    for bx, bz in ((-0.15, 1.090), (0.15, 1.090), (-0.19, 0.880), (0.19, 0.880)):
        hex_bolt(c, "Armour plate bolt", (bx, y_aft + .046, bz), (0, 1, 0), .0048, "alloy")
    # Sculpted stitched dark leather headrest cushion behind pilot head
    sculpted_headrest(c, "Pilot leather headrest", 0.0, y_aft + .068, 1.075, .196, .058, .114, "leather", "fastener")
    # Tubular USAAF turnover crash pylon arch behind pilot seat (strictly inside aft canopy ring)
    c.tube("Pilot turnover crash arch", [
        (-0.28, y_aft + .022, 0.94), (-0.32, y_aft + .022, 1.03),
        (-0.24, y_aft + .022, 1.095), (-0.12, y_aft + .022, 1.128),
        (0.0, y_aft + .022, 1.138), (0.12, y_aft + .022, 1.128),
        (0.24, y_aft + .022, 1.095), (0.32, y_aft + .022, 1.03), (0.28, y_aft + .022, 0.94),
    ], .011, "frame", 3)

    # Forward matte black anti-glare coaming deck sealing cleanly from raised panel crown
    # across full sill-to-sill width down to the stepped windscreen & quarter-pane foot line
    cowl_ys = [PANEL_Y + 0.002, 2.580, 2.660, 2.734]
    cowl_rings = []
    n_cx = 17
    sx_f0, sz_f0 = canopy_sill_at(cowl_ys[0], glass_rings, ws_foot)
    sx_f1, sz_f1 = canopy_sill_at(cowl_ys[-1], glass_rings, ws_foot)
    for cy in cowl_ys:
        sx_sill, sz_sill = canopy_sill_at(cy, glass_rings, ws_foot)
        t = (cy - cowl_ys[0]) / (cowl_ys[-1] - cowl_ys[0])
        z_ws = 0.955 + 0.967 * (2.740 - cy)
        w = sx_sill - 0.010
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * w
            # Aft edge (t=0): arched panel crown 1.014 tapering to panel sill
            z_aft = (sz_f0 - 0.004) + (1.014 - (sz_f0 - 0.004)) * max(0.0, 1.0 - u * u) ** 0.55
            # Front edge (t=1): flat windscreen bottom bar Z=0.953 for |x|<=0.262, tapering to quarter sill
            ax = abs(x)
            if ax <= 0.262:
                z_fwd = 0.953
            else:
                q = min(1.0, (ax - 0.262) / max(1e-4, (sx_f1 - 0.010) - 0.262))
                z_fwd = 0.953 * (1.0 - q) + (sz_f1 - 0.002) * q
            z_p = z_aft * (1.0 - t) + z_fwd * t
            if ax <= 0.265:
                z_p = min(z_p, z_ws - 0.004)
            if z_p <= sz_sill - 0.003:
                row.append(_clamp_inside_skin(x, cy, z_p, air_bvh, margin=0.016))
            else:
                row.append((x, cy, z_p))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.0025, smooth=False)

    # Continuous floor-to-sill Structural Zinc Chromate & Interior Green ring formers, longerons & conduits
    for side in (-1, 1):
        for yf in (1.54, 1.74, 1.94, 2.14, 2.34, 2.54, 2.72):
            _, sz_rib = canopy_sill_at(yf, glass_rings, ws_foot)
            z_hi = min(sz_rib - 0.022, 0.915)
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.42, 0.58, 0.74, z_hi):
                ox = fuselage_outer_x(yf, z, air_bvh)
                rib_pts.append(_clamp_inside_skin(side * max(0.26, ox - 0.028), yf, z, air_bvh, margin=0.024))
            c.tube("Fuselage ring former", rib_pts, .009, "zinc_chromate", 3)
            for px, _, pz in rib_pts[1:]:
                c.rivet("Former rivet", (px - side * .008, yf, pz), (-side, 0, .15), .0024, "fastener")

        for z_str in (0.880, 0.780, 0.540, 0.410):
            str_pts = []
            for yf in (1.44, 1.70, 1.96, 2.22, 2.48, 2.72):
                ox = fuselage_outer_x(yf, z_str, air_bvh)
                if ox < 0.28:
                    continue
                str_pts.append(_clamp_inside_skin(side * max(0.24, ox - 0.028), yf, z_str, air_bvh, margin=0.026))
            if len(str_pts) >= 2:
                c.tube("Fuselage sidewall longeron", str_pts, .0068, "frame", 3)

        # Lower cable/hydraulic conduit bundles + aluminum clamp saddles
        for j, mkey in enumerate(("rubber", "rubber", "copper" if side < 0 else "oxygen_blue")):
            pts = []
            zc = 0.450 + j * 0.022
            for yf in (1.46, 1.74, 2.02, 2.30, 2.58, 2.78):
                ox = fuselage_outer_x(yf, zc, air_bvh)
                pts.append(_clamp_inside_skin(side * (ox - 0.033), yf, zc, air_bvh, margin=0.030))
            c.tube("Sidewall control conduit", pts, .0050, mkey, 2)
        for yf in (1.60, 1.94, 2.28, 2.62):
            ox = fuselage_outer_x(yf, 0.472, air_bvh)
            c.box("Conduit saddle bracket", (side * (ox - 0.034), yf, 0.472), (.030, .016, .072), "alloy", .002)

    # Red USAAF fire extinguisher clamped along starboard aft wall (IL-2 ref a20g/03)
    ox_fe = fuselage_outer_x(1.68, 0.785, air_bvh) - 0.084
    c.rod("Starboard fire extinguisher", (ox_fe, 1.56, 0.785), (ox_fe, 1.79, 0.785), .030, "red", 20)
    c.disk("Fire extinguisher valve", (ox_fe, 1.805, 0.785), .015, .026, "brass", 16, (0, 1, 0))
    for fy in (1.61, 1.73):
        ox_w = fuselage_outer_x(fy, 0.785, air_bvh)
        # Keep slim horizontal standoff below Z=0.798 so it embeds into inner liner while staying >=16 mm inside curved skin!
        x_out = ox_w - 0.024
        x_in = ox_fe - 0.018
        c.box("Fire extinguisher bracket", ((x_in + x_out) * 0.5, fy, 0.785),
              (x_out - x_in, .016, .024), "steel", .002)

    # Stiffened Matte ANA 611 Interior Green Cockpit Floorboard + Ribbed Rubber Floor Mat
    floor_rings = []
    n_fy, n_fx = 16, 11
    for iy in range(n_fy):
        yf = AFT_BULKHEAD_Y + (FWD_FIREWALL_Y - 0.02 - AFT_BULKHEAD_Y) * iy / (n_fy - 1)
        ox = fuselage_outer_x(yf, FLOOR_Z, air_bvh)
        w = max(0.36, ox - 0.026)
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.004 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("Interior green floor pan", floor_rings, "paint", thickness=0.014, smooth=False)
    for x_rib in (-0.28, -0.14, 0.14, 0.28):
        c.box("Floor stiffener channel", (x_rib, 2.12, FLOOR_Z + .006), (.024, 1.36, .016), "frame", 0.0)
    # Central control & hydraulic torque tunnel
    c.box("Central control tunnel", (0.0, 2.14, FLOOR_Z + .022), (.106, 1.34, .058), "paint", .006)
    # Ribbed rubber floor mat in pilot footwell
    c.box("Pilot rubber floor mat", (0.0, 2.50, FLOOR_Z + .012), (.420, .420, .008), "rubber", .002)
    for j in range(12):
        c.box("Floor mat rib", (0.0, 2.31 + j * .034, FLOOR_Z + .018), (.396, .011, .006), "rubber", .0015)

    # USAAF Aluminum Pilot Bucket Seat (X = 0, Y = 1.76) + 4-Point Harness
    _build_seat(c, 0.0, 1.76, FLOOR_Z, 0.410, 0.495)

    # Animated Cast USAAF Aluminum Twin-Bar Rudder Pedals + Hydraulic Toe-Brake Cylinders
    for s in (-1, 1):
        px = s * 0.165
        ped_parts = [
            c.rod("Rudder pedal torque tube", (px, 2.78, FLOOR_Z + 0.012), (px, 2.675, FLOOR_Z + 0.155), .013, "steel", 14),
            c.rod("Toe brake cylinder", (px + s * 0.022, 2.78, FLOOR_Z + 0.012),
                  (px + s * 0.022, 2.670, FLOOR_Z + 0.165), .014, "brass", 14),
            c.plate("USAAF cast rudder pedal", [
                (px - 0.052, FLOOR_Z + 0.105), (px + 0.052, FLOOR_Z + 0.105),
                (px + 0.056, FLOOR_Z + 0.145), (px + 0.046, FLOOR_Z + 0.245),
                (px - 0.046, FLOOR_Z + 0.245), (px - 0.056, FLOOR_Z + 0.145),
            ], 2.665, .016, "alloy", .004),
        ]
        for i in range(5):
            ped_parts.append(
                c.box("Pedal tread rib", (px, 2.662, FLOOR_Z + 0.125 + i * .022), (.082, .012, .005), "frame", .0015)
            )
        ped_parts.append(c.tube("Pedal toe bar", [
            (px - 0.048, 2.670, FLOOR_Z + 0.220), (px - 0.042, 2.632, FLOOR_Z + 0.210),
            (px + 0.042, 2.632, FLOOR_Z + 0.210), (px + 0.048, 2.670, FLOOR_Z + 0.220),
        ], .0055, "steel", 3))
        c.animated_specs.append((
            "RudderPedalRight" if s > 0 else "RudderPedalLeft",
            ped_parts,
            (px, 2.675, FLOOR_Z + 0.105),
            None,
        ))

    # Iconic Douglas A-20G Boxed ANA 611 Pedestal & Closed 3-Spoke Control Wheel (`ControlColumn`)
    c.box("Control column floor gimbal", (0.0, 2.305, FLOOR_Z + 0.052), (.138, .138, .084), "frame", .010)
    c.disk("Control boot collar", (0.0, 2.305, FLOOR_Z + 0.098), .058, .014, "alloy", 24, (0, 0, 1))
    n_rad, n_rings = 20, 12
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = FLOOR_Z + 0.100 + 0.075 * t
        cy_r = 2.305 - 0.008 * t
        rr = max(0.036, 0.054 * (1.0 - t) + 0.040 * t + 0.005 * math.sin(t * math.pi * 5.0))
        boot_rings.append([(rr * math.cos(math.tau * j / n_rad),
                            cy_r + rr * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    col_parts = [
        c.skin("Control column bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True),
    ]
    # Tapered sheet-metal boxed ANA 611 pedestal sloping slightly aft toward pilot
    ped_rings = []
    for pz, py_c, hw_p, hd_p in (
        (FLOOR_Z + 0.155, 2.300, 0.052, 0.048),
        (0.560, 2.266, 0.047, 0.044),
        (0.715, 2.232, 0.042, 0.039),
    ):
        ped_rings.append([
            (-hw_p, py_c - hd_p, pz), (hw_p, py_c - hd_p, pz),
            (hw_p, py_c + hd_p, pz), (-hw_p, py_c + hd_p, pz),
            (-hw_p, py_c - hd_p, pz),
        ])
    col_parts.append(c.skin("Control pedestal column housing", ped_rings, "paint", thickness=0.005, smooth=False))
    # Aft pedestal service plate & crisp white/light Intercom placard facing pilot
    col_parts.append(c.placard_front("Intercom", 0.0, 2.222, 0.560, 0.068, 0.068 / 3.0, tilt_deg=-12.0))
    col_parts.append(c.box("Pedestal sprocket head", (0.0, 2.226, 0.715), (.088, .062, .068), "paint", .010))
    col_parts.append(c.rod("Wheel hub spindle", (0.0, 2.226, 0.715), (0.0, 2.186, 0.715), .016, "steel", 18))

    # Closed 3-spoke circular matte black A-20G wheel tilted slightly aft (top closer to pilot)
    wc = Vector((0.0, 2.186, 0.715))
    tilt_w = math.radians(8.0)
    wx_axis = Vector((1.0, 0.0, 0.0))
    wz_axis = Vector((0.0, -math.sin(tilt_w), math.cos(tilt_w)))
    wy_norm = Vector((0.0, math.cos(tilt_w), math.sin(tilt_w)))  # forward wheel axis
    r_wheel = 0.148
    n_rim = 40
    rim_pts = [
        tuple(wc + wx_axis * (r_wheel * math.cos(math.tau * i / n_rim))
              + wz_axis * (r_wheel * math.sin(math.tau * i / n_rim)))
        for i in range(n_rim + 1)
    ]
    col_parts.append(c.tube("Control wheel closed rim", rim_pts, .0135, "black", 1))
    col_parts.append(c.disk("Control wheel hub", tuple(wc), .034, .022, "black", 24, tuple(wy_norm)))
    col_parts.append(c.disk("Control wheel center cap", tuple(wc - wy_norm * 0.012), .021, .006, "alloy", 20, tuple(wy_norm)))
    for ang_deg in (-90.0, 150.0, 30.0):
        ang = math.radians(ang_deg)
        u_dir = wx_axis * math.cos(ang) + wz_axis * math.sin(ang)
        col_parts.append(c.tube(
            f"Control wheel spoke {int(ang_deg)}",
            [tuple(wc + u_dir * 0.026), tuple(wc + u_dir * (r_wheel - 0.004))],
            .0110, "black", 3,
        ))
    # Prominent red trigger / firing button at 2 o'clock (+30 deg starboard upper rim)
    trig_dir = wx_axis * math.cos(math.radians(30.0)) + wz_axis * math.sin(math.radians(30.0))
    trig_pos = wc + trig_dir * (r_wheel - 0.004) - wy_norm * 0.012
    col_parts.append(c.disk("Wheel 2 oclock red trigger", tuple(trig_pos), .0095, .012, "red", 16, tuple(wy_norm)))
    col_parts.append(c.tube("Wheel firing cable", [
        (-0.018, 2.226, 0.712), (-0.024, 2.224, 0.560),
        (-0.022, 2.296, FLOOR_Z + 0.145), (-0.020, 2.302, FLOOR_Z + 0.080),
    ], .0045, "rubber", 3))
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, 2.305, FLOOR_Z + 0.085), None))


def _build_seat(
    c: HavocShowcaseCockpit,
    x: float,
    y: float,
    floor: float,
    width: float,
    back_height: float,
) -> None:
    for s in (-1, 1):
        xx = x + s * width * 0.31
        c.box("Pilot seat rail", (xx, y, floor + 0.018), (.040, .46, .034), "zinc_chromate", .004)
        c.box("Pilot seat pedestal", (xx, y - 0.028, floor + 0.072), (.048, .28, .106), "frame", .007)
    c.box("Pilot seat pan", (x, y, floor + 0.140), (width, .355, .054), "paint", .018)
    c.box("Pilot seat cushion", (x, y + 0.010, floor + 0.178), (width * 0.88, .310, .042),
          "leather", .016, smooth=True)
    for s in (-1, 1):
        c.box("Pilot seat bolster", (x + s * width * 0.44, y - 0.005, floor + 0.194),
              (.038, .315, .092), "frame", .012)
    c.box("Pilot seat backrest", (x, y - 0.160, floor + 0.158 + back_height * 0.5),
          (width, .044, back_height), "paint", .014, (0.12, 0, 0))
    c.box("Pilot seat back pad", (x, y - 0.126, floor + 0.168 + back_height * 0.5),
          (width * 0.86, .044, back_height * 0.88), "leather", .018, (0.12, 0, 0), smooth=True)
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin("Pilot shoulder harness", [[(u - .022, yy, zz), (u + .022, yy, zz)] for yy, zz in (
            (y - 0.168, floor + 0.155 + back_height),
            (y - 0.118, floor + 0.150 + back_height),
            (y - 0.106, floor + 0.148 + back_height * 0.68),
            (y - 0.095, floor + 0.146 + back_height * 0.36),
            (y + 0.036, floor + 0.200),
            (y + 0.112, floor + 0.200),
        )], "webbing", .003)
        c.box("Harness adjuster", (u, y - 0.098, floor + 0.146 + back_height * 0.36),
              (.050, .036, .028), "alloy", 0.0)
    c.skin("Pilot lap harness", [[(xx, y - 0.014, zz), (xx, y + 0.028, zz)] for xx, zz in (
        (x - width * 0.46, floor + 0.148),
        (x - width * 0.38, floor + 0.199),
        (x + width * 0.38, floor + 0.199),
        (x + width * 0.46, floor + 0.148),
    )], "webbing", .003)
    c.disk("Harness release buckle", (x, y + 0.010, floor + 0.201), .028, .016, "alloy", 20, (0, 0, 1))


# ---------------------------------------------------------------------------
# Greenhouse Canopy Glazing (`HoodPane`, `ArmourPane`, `ArmourEdge`),
# Heavy-Framed Armoured Windscreen (`Armour rebate`), Hinged Greenhouse
# Framing (`Inner *`), & Flush Watertight Sill Coaming Skirts
# ---------------------------------------------------------------------------


def build_canopy(c: HavocShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    rings_ext = ext["glass_rings"]
    ws_foot_ext = ext["ws_foot"]

    # Inset every point 4.5 mm radially toward centerline so interior glazing sits strictly inside
    # ExteriorStatic CanopyGlass / CanopyWindscreen (glazing_fit ~4.5 mm <= 10 mm).
    def _inset_ring(ring):
        cy = ring[0][1]
        z_sill = ring[0][2]
        ctr = Vector((0.0, cy, z_sill - 0.08))
        out = []
        for p in ring:
            v = Vector(p)
            rad = v - ctr
            if rad.length > 0.02:
                v = ctr + rad * ((rad.length - 0.0045) / rad.length)
            out.append(tuple(v))
        return out

    rings = [_inset_ring(r) for r in rings_ext]
    ws_foot = _inset_ring(ws_foot_ext)
    n_pts = len(rings[0])  # 7 angular points: j=0 (stbd sill) .. j=3 (crown) .. j=6 (port sill)

    c_sill_r_f, c_fr, c_fl, c_sill_l_f = [Vector(p) for p in ws_foot]
    c_br = Vector(rings[0][2])
    c_bl = Vector(rings[0][4])

    # 1. Angular 7-Point Greenhouse Canopy Glazing (`HoodPane`) from Y=2.060 aft to Y=1.018
    hood_verts = [v for ring in rings for v in ring]
    hood_faces = []
    for r_idx in range(len(rings) - 1):
        for j in range(n_pts - 1):
            a = r_idx * n_pts + j
            b = a + 1
            d = (r_idx + 1) * n_pts + j
            e = d + 1
            hood_faces.append((a, b, e, d))
    hood_obj = c.mesh("HoodPane", hood_verts, hood_faces, "glass", smooth=False)
    c.live.append(hood_obj)

    # 2. Flat Planar Raked Armoured Windscreen (`ArmourPane` + `ArmourEdge`, framed directly by A-pillars)
    arm_raw = [c_fl, c_fr, c_br, c_bl]
    pane_n = (c_fr - c_fl).cross(c_bl - c_fl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    inner_ws = [p + pane_n * 0.001 for p in arm_raw]
    edge_back = [p + pane_n * 0.022 for p in inner_ws]
    c.pane("ArmourPane", [tuple(p) for p in inner_ws])

    armour_edge_obj = c.mesh(
        "ArmourEdge",
        [tuple(p) for p in inner_ws] + [tuple(p) for p in edge_back],
        [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        "armour_edge",
        smooth=False,
    )
    c.live.append(armour_edge_obj)

    # 2b. Port & Starboard Forward QuarterPanes filling triangles between windscreen foot & bow ring
    qp_verts = [
        tuple(c_sill_r_f), tuple(rings[0][0]), tuple(rings[0][1]), tuple(c_br), tuple(c_fr),
        tuple(c_sill_l_f), tuple(c_fl), tuple(c_bl), tuple(rings[0][5]), tuple(rings[0][6]),
    ]
    qp_faces = [
        (0, 1, 2), (0, 2, 3, 4),
        (5, 6, 7, 8), (5, 8, 9),
    ]
    c.live.append(c.mesh("QuarterPanes", qp_verts, qp_faces, "glass", smooth=False))

    # 3. Authentic Douglas A-20G Angular Multi-Pane Greenhouse Canopy Framing (`Inner *`)
    bow_prof = [
        (-0.0105, 0.0000), (0.0105, 0.0000),
        (0.0115, 0.0038), (0.0105, 0.0125),
        (0.0072, 0.0155), (0.0055, 0.0195),
        (-0.0055, 0.0195), (-0.0072, 0.0155),
        (-0.0105, 0.0125), (-0.0115, 0.0038),
    ]
    light_prof = [(u * 0.82, v * 0.84) for u, v in bow_prof]
    rail_prof = [
        (-0.0095, 0.000), (0.0095, 0.000),
        (0.0105, 0.004), (0.0095, 0.014),
        (0.0062, 0.017), (-0.0062, 0.017),
        (-0.0095, 0.014), (-0.0105, 0.004),
    ]
    seal_prof = [(-0.0022, 0.000), (0.0022, 0.000), (0.0022, 0.0036), (-0.0022, 0.0036)]

    def _subdivide_poly(pts, step=0.05):
        out = []
        vecs = [Vector(p) for p in pts]
        for a, b in zip(vecs, vecs[1:]):
            n = max(2, math.ceil((b - a).length / step))
            out.extend(a.lerp(b, k / n) for k in range(n))
        out.append(vecs[-1])
        return [tuple(v) for v in out]

    shadows = []

    # Direct windscreen A-pillars, front foot bar & quarter sills (`Inner Windscreen*`)
    for pname, pa, pb, in_d in (
        ("Inner WindscreenPillarL", c_fl, c_bl, (pane_n + Vector((0.35, 0, -0.15))).normalized()),
        ("Inner WindscreenPillarR", c_fr, c_br, (pane_n + Vector((-0.35, 0, -0.15))).normalized()),
        ("Inner WindscreenQuarterSillR", c_sill_r_f, Vector(rings[0][0]), Vector((-0.75, 0.0, 0.65)).normalized()),
        ("Inner WindscreenQuarterSillL", c_sill_l_f, Vector(rings[0][6]), Vector((0.75, 0.0, 0.65)).normalized()),
    ):
        p_sub = _subdivide_poly([pa, pb], step=0.05)
        c.swept_section(pname, p_sub, rail_prof, lambda _p, d=in_d: d,
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
        shadows.append(c.tube(f"Canopy shadow {pname}", p_sub, .0065, "frame", 2))

    for bname, p0, p1 in (
        ("Inner WindscreenBottomBar", c_fr, c_fl),
        ("Inner WindscreenQuarterFrontR", c_sill_r_f, c_fr),
        ("Inner WindscreenQuarterFrontL", c_fl, c_sill_l_f),
    ):
        bpts = _subdivide_poly([p0, p1], step=0.045)
        c.swept_section(bname, bpts, rail_prof, lambda _p: pane_n,
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
        shadows.append(c.tube(f"Canopy shadow {bname}", bpts, .0065, "frame", 2))

    # Transverse angular bows (single clean Inner WindscreenArch at Y=2.060 + Fwd/Aft/Rear canopy bows)
    bow_specs = [
        ("Inner WindscreenArch", rings[0], bow_prof, False),
        ("Inner HoodBowFwd", rings[2], light_prof, True),
        ("Inner HoodBowAft", rings[4], bow_prof, True),
        ("Inner AftCanopyBow", rings[5], bow_prof, False),
    ]
    for b_idx, (name, ring_pts, prof, add_seal) in enumerate(bow_specs):
        cy = ring_pts[0][1]
        ctr = Vector((0.0, cy, 0.72))
        for seg_sfx, j0, j1 in (("R", 0, 3), ("Crown", 2, 5), ("L", 4, 7)):
            s_pts = _subdivide_poly(ring_pts[j0:j1], step=0.045)
            c.swept_section(f"{name}{seg_sfx}", s_pts, prof, lambda p, cc=ctr: (cc - p).normalized(),
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
            shadows.append(c.tube(f"Canopy shadow {b_idx}_{seg_sfx}", s_pts, .0065, "frame", 2))
        full_bow = _subdivide_poly(ring_pts, step=0.045)
        if b_idx in (0, 1):
            rivet_frame_strip(c, f"Canopy bow rivet {b_idx}", full_bow,
                              lambda p, cc=ctr: (cc - p).normalized(), step=0.072, offset=0.0170, mat_key="fastener")
        if add_seal:
            seal_pts = [tuple(Vector(p) + (ctr - Vector(p)).normalized() * 0.0012) for p in full_bow]
            c.swept_section(f"Bow rubber seal {b_idx}", seal_pts, seal_prof,
                            lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
            for k in range(3, len(full_bow) - 3, max(3, len(full_bow) // 7)):
                p = Vector(full_bow[k])
                in_n = (ctr - p).normalized()
                # Exact radial placement seated cleanly onto the inner bow face (no floating screws!)
                c.screw(tuple(p + in_n * 0.0175), .0024, tuple(in_n))

    # Longitudinal Greenhouse Rails including authentic A-20G overhead hatch center spine (j=3)
    rail_cols = (
        (0, "SillR", Vector((-0.88, 0.0, -0.45)).normalized()),
        (2, "HatchRailR", Vector((-0.65, 0.0, -0.76)).normalized()),
        (3, "CenterSpine", Vector((0.0, 0.0, -1.0)).normalized()),
        (4, "HatchRailL", Vector((0.65, 0.0, -0.76)).normalized()),
        (6, "SillL", Vector((0.88, 0.0, -0.45)).normalized()),
    )
    for j_idx, base_name, in_dir in rail_cols:
        for seg_name, seg_rings in (
            (f"Inner HoodFwd{base_name}", rings[:3]),
            (f"Inner HoodMid{base_name}", rings[2:5]),
            (f"Inner HoodAft{base_name}", rings[4:]),
        ):
            # Real A-20G forward overhead skylight above the pilot is unbroken glass
            # (no center spine forward of Inner HoodBowFwd at rings[2]).
            if j_idx == 3 and seg_name == "Inner HoodFwdCenterSpine":
                continue
            path_pts = _subdivide_poly([ring[j_idx] for ring in seg_rings], step=0.06)
            c.swept_section(seg_name, path_pts, rail_prof, lambda _p, d=in_dir: d,
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
            shadows.append(c.tube(f"Canopy shadow {seg_name}", path_pts, .0065, "frame", 2))
            if seg_name.startswith(("Inner HoodFwd", "Inner HoodMid")) and j_idx in (2, 3, 4):
                rivet_frame_strip(c, f"Canopy rail rivet {seg_name}", path_pts,
                                  lambda _p, d=in_dir: d, step=0.082, offset=0.0155, mat_key="fastener")

    # Extruded side-window hinge bars & knuckles along port & starboard sills
    # (Tucked cleanly inward along the straightened flat-sided A-20G sill)
    for side, j_sill in ((-1, 6), (1, 0)):
        for r_h in (1, 3):
            ph = Vector(rings[r_h][j_sill]) + Vector((-side * 0.026, 0.0, 0.008))
            c.box(f"Canopy sill hinge {'R' if side > 0 else 'L'}_{r_h}", tuple(ph), (.018, .056, .016), "frame", .003)
            c.rod(f"Canopy hinge bar {'R' if side > 0 else 'L'}_{r_h}",
                  (ph.x - side * .006, ph.y - .034, ph.z + .003),
                  (ph.x - side * .006, ph.y + .034, ph.z + .003), .0038, "steel", 10)

    # 4. Compact ~3.2 cm Flush Watertight Canopy Sill Gunwale Skirt & Acoustic Sidewall Pad
    for side in (-1, 1):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for r_i, ring in enumerate(rings):
            p_sill = ring[0] if side > 0 else ring[-1]
            sy = p_sill[1]
            cx = abs(p_sill[0])
            cz = p_sill[2]
            x_out = cx - 0.005
            z_ledge = cz + 0.002
            z_sh = cz - 0.036
            ox_sh = fuselage_outer_x(sy, z_sh, air_bvh)
            x_knee = max(0.35, min(cx - 0.032, ox_sh - 0.022))
            z_bot = cz - 0.135
            ox_b = fuselage_outer_x(sy, z_bot, air_bvh)
            x_drop = max(x_knee, ox_b - 0.024)
            s_out.append((side * x_out, sy, z_ledge))
            s_mid.append((side * x_knee, sy, z_ledge))
            s_in.append((side * x_knee, sy, z_sh))
            s_drop.append((side * x_drop, sy, z_bot))
        rows = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill gunwale skirt {'R' if side > 0 else 'L'}", rows, "paint", thickness=0.005, smooth=True)

        # Quilted acoustic sidewall pad spanning full cockpit bay (Y = 1.46..2.34) flush on tub wall
        q_ys = [1.46 + 0.88 * i / 20 for i in range(21)]
        q_rings = []
        for qy in q_ys:
            cx_q, cz_q = canopy_sill_at(qy, rings_ext, ws_foot_ext)
            z_hi_q = cz_q - 0.042
            z_lo_q = 0.695
            row_q = []
            for j in range(11):
                zq = z_lo_q + (z_hi_q - z_lo_q) * j / 10
                ox_q = fuselage_outer_x(qy, zq, air_bvh)
                x_wall = max(0.33, min(cx_q - 0.036, ox_q - 0.026))
                row_q.append(_clamp_inside_skin(side * x_wall, qy, zq, air_bvh, margin=0.024))
            q_rings.append(row_q)
        quilted_diamond_panel(
            c, f"Quilted sidewall pad {'R' if side > 0 else 'L'}", q_rings,
            mat_key="quilt", fastener_mat="fastener", amp=0.0038, freq_u=6.0, freq_v=2.2,
            inward_sign=-side,
        )
        trim_pts = [(q_rings[i][-1][0] - side * 0.004, q_rings[i][-1][1], q_rings[i][-1][2] - 0.002)
                    for i in range(0, len(q_rings), 3)]
        c.tube(f"Sidewall quilt trim rail {'R' if side > 0 else 'L'}", trim_pts, .0036, "frame", 2)

        pad_pts = []
        for ring in rings:
            p_sill = ring[0] if side > 0 else ring[-1]
            pad_pts.append((side * (abs(p_sill[0]) - 0.008), p_sill[1], p_sill[2] + 0.004))
        c.tube(f"Inner SillPad{'R' if side > 0 else 'L'}", pad_pts, .0055, "rubber", 3)

    # Matte black forward windscreen foot deck skirt sealing full sill-to-sill foot line (Y = 2.736)
    sx_f, sz_f = canopy_sill_at(2.736, rings_ext, ws_foot_ext)
    w_skirt = sx_f - 0.010
    skirt_xs = (-w_skirt, -0.354, -0.260, 0.0, 0.260, 0.354, w_skirt)
    fwd_top = []
    for x in skirt_xs:
        ax = abs(x)
        if ax <= 0.260:
            zt = 0.953
        else:
            q = min(1.0, (ax - 0.260) / max(1e-4, w_skirt - 0.260))
            zt = 0.953 * (1.0 - q) + (sz_f + 0.002) * q
        fwd_top.append(_clamp_inside_skin(x, 2.736, zt, air_bvh, margin=0.014) if zt <= sz_f - 0.002 else (x, 2.736, zt))
    fwd_bot = [_clamp_inside_skin(x, 2.724, sz_f - 0.095, air_bvh, margin=0.026) for x in skirt_xs]
    c.skin("Windscreen foot deck skirt", [fwd_top, fwd_bot], "black", thickness=0.005, smooth=False)

    # Rear painted metal cap sealing the aft canopy arch cleanly down past Z_sill (including outer corners!)
    aft_ring = rings[5]
    aft_z_base = min(aft_ring[0][2], aft_ring[-1][2]) - 0.020
    aft_cap_pts = [(p[0] * 0.992, max(aft_z_base + 0.004, p[2] - 0.002)) for p in aft_ring] + [
        (aft_ring[-1][0] * 0.992, aft_z_base), (aft_ring[0][0] * 0.992, aft_z_base),
    ]
    c.plate("Aft canopy arch closeout", aft_cap_pts, aft_ring[0][1] + 0.006, .018, "paint", .002)

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Flat-Faced USAAF Douglas A-20G Main Instrument Panel, Raised Left Ignition /
# Gun Lobe, 6-Pack Blind-Flying Sub-Panel, Paired R-2600-23 Engine Bank,
# Shoulder Compass & Compact Open-Top N-3B Optical Reflector Gunsight
# ---------------------------------------------------------------------------


def build_panel(c: HavocShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    sx_panel, sill_panel = canopy_sill_at(PANEL_Y, ext["glass_rings"], ext["ws_foot"])

    def _lim_x(x_req: float, z: float) -> float:
        if z > sill_panel - 0.005:
            return min(x_req, max(0.05, sx_panel - 0.014))
        ox = fuselage_outer_x(PANEL_Y, z, air_bvh)
        return min(x_req, max(0.05, ox - 0.020))

    # Full-width arched USAAF matte black crinkle instrument board (to +-0.475 m lower, sill-to-sill shoulder, crown Z=1.018)
    # Plus raised upper-left lobe carrying Gun Selector Switches & Ignition Rotary Switch
    w_bot = _lim_x(0.475, 0.655)
    w_low = _lim_x(0.468, 0.725)
    w_mid = _lim_x(0.455, 0.800)
    w_hi = _lim_x(0.442, 0.865)
    w_sill = max(0.380, sx_panel - 0.016)
    panel_outline = [
        (-w_bot, 0.655), (w_bot, 0.655), (w_low, 0.725), (w_mid, 0.800),
        (w_hi, 0.865), (w_sill, 0.916), (0.310, 0.922), (0.165, 0.985), (0.055, 1.018),
        (-0.055, 1.018), (-0.165, 0.985), (-0.235, 0.945),
        (-0.335, 0.945), (-0.395, 0.916), (-w_sill, 0.916), (-w_hi, 0.865), (-w_mid, 0.800), (-w_low, 0.725),
    ]
    c.plate("Main instrument board backing", panel_outline, PANEL_Y + 0.006, .012, "paint", .004)
    face_obj = c.mesh("Main instrument board face", [(x, PANEL_Y - .002, z) for x, z in panel_outline],
                      [tuple(range(len(panel_outline)))], "panel")
    if face_obj.data.polygons[0].normal.y > 0:
        face_obj.data.flip_normals()

    c.box("Lower angled sub-panel", (0.0, PANEL_Y + .016, 0.608), (.820, .022, .104),
          "frame", .004, rotation=(math.radians(-12.0), 0, 0))

    # Matte black curved full-span anti-glare upper panel brow tracing strictly along top panel edge
    brow_pts = [
        (-w_sill + 0.010, PANEL_Y - .008, 0.918), (-0.395, PANEL_Y - .010, 0.922),
        (-0.335, PANEL_Y - .010, 0.948), (-0.235, PANEL_Y - .010, 0.948),
        (-0.165, PANEL_Y - .010, 0.986), (-0.055, PANEL_Y - .010, 1.018),
        (0.055, PANEL_Y - .010, 1.018), (0.165, PANEL_Y - .010, 0.986),
        (0.310, PANEL_Y - .010, 0.924), (w_sill - 0.010, PANEL_Y - .008, 0.918),
    ]
    c.tube("Panel anti-glare black brow", brow_pts, .0090, "black", 3)

    # Sculpted tapered sheet-metal panel fairing webs tying board cleanly to consoles
    for side_g, stag in ((-1, "L"), (1, "R")):
        fairing_gusset_web(
            c, f"Panel side fairing web {stag}",
            (side_g * 0.365, PANEL_Y + .004, 0.725), (side_g * 0.318, 2.420, 0.695),
            (side_g * 0.318, 2.420, 0.560), (side_g * 0.388, PANEL_Y + .012, 0.565),
            thickness=0.006, mat_key="paint", flange_mat="frame", fastener_mat="fastener",
            holes=2, rivets=4, face_hint=(-side_g, -0.3, 0),
        )
    for side_g in (-1, 1):
        ox_g = fuselage_outer_x(PANEL_Y + 0.012, 0.680, air_bvh) - 0.024
        x_in_g = 0.390
        x_w_g = max(0.038, ox_g - x_in_g)
        gx_mid = side_g * 0.5 * (x_in_g + x_in_g + x_w_g)
        c.box("Panel side support gusset", (gx_mid, PANEL_Y + 0.012, 0.680), (x_w_g, .018, .092), "zinc_chromate", .004)
        for sz in (0.675, 0.725):
            c.screw((side_g * 0.388, PANEL_Y - .003, sz), .0034)

    # 1. Shock-Mounted USAAF 6-Pack Blind-Flying Sub-Panel (Port-Center, X in [-0.214, +0.044], Z in [0.730, 0.934])
    blind_outline = [
        (-0.214, 0.730), (0.038, 0.730), (0.044, 0.755), (0.044, 0.916),
        (0.020, 0.934), (-0.174, 0.934), (-0.214, 0.896),
    ]
    c.plate("Blind-flying rubber gasket", [(x * 0.994, z) for x, z in blind_outline], BLIND_Y + .010, .010, "rubber", .002)
    c.plate("Blind-flying sub-panel", blind_outline, BLIND_Y, .016, "blind", .0025)
    for sx, sz in ((-0.200, 0.744), (-0.172, 0.918), (0.030, 0.918), (0.030, 0.744)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - .005, sz), .0074, .010, "rubber", 14)
        c.screw((sx, BLIND_Y - .011, sz), .0028)

    # USAAF 6-pack aligned strictly to USAF NMUSAF A-20G-35-DO cockpit photo (Douglas_A-20G_Havoc_cockpit_3_USAF.jpg):
    # Top row: Airspeed (left), Artificial Horizon (center), Rate of Climb (right)
    # Bottom row: Altimeter (left), Turn & Bank + SlipBall (center), Directional Gyro (right)
    blind_dials = (
        ("Airspeed", -0.164, 0.878, 0.032, "needle", "frame"),
        ("Horizon", -0.084, 0.880, 0.036, "horizon", "frame"),
        ("Climb", -0.004, 0.878, 0.031, "needle", "frame"),
        ("Altitude", -0.164, 0.786, 0.032, None, "frame"),
        ("TurnBank", -0.084, 0.786, 0.031, None, "frame"),
        ("Direction", -0.004, 0.786, 0.035, "card", "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat)

    c.face("Altimeter thousands inset", (-0.164, BLIND_Y - .009, 0.774), 0.0105, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.164, BLIND_Y - .0125, 0.774), 0.0094, .0008)
    c.needle("NeedleAltitude", (-0.164, BLIND_Y - .0145, 0.786), 0.028, .0015)
    c.disk("Altimeter center cap", (-0.164, BLIND_Y - .016, 0.786), .0034, .002, "black", 14)
    c.live.append(c.disk("SlipBall", (-0.084, BLIND_Y - .017, 0.774), .0036, .005, "ink", 18))

    # 2. Paired Twin Wright R-2600-23 Cyclone Engine Bank (Starboard half)
    engine_dials = (
        ("RpmLeft", 0.080, 0.892, 0.029, "needle", "RpmLeft", "frame"),
        ("RpmRight", 0.148, 0.892, 0.029, "needle", "RpmRight", "frame"),
        ("BoostLeft", 0.080, 0.824, 0.029, "needle", "BoostLeft", "oxide"),
        ("BoostRight", 0.148, 0.824, 0.029, "needle", "BoostRight", "oxide"),
        ("CoolantLeft", 0.080, 0.758, 0.027, "needle", "CoolantLeft", "frame"),
        ("CoolantRight", 0.148, 0.758, 0.027, "needle", "CoolantRight", "frame"),
        ("OilTempLeft", 0.080, 0.696, 0.025, "needle", "OilTempLeft", "frame"),
        ("OilTempRight", 0.148, 0.696, 0.025, "needle", "OilTempRight", "frame"),
        ("OilPressLeft", 0.222, 0.822, 0.025, None, "OilPressLeft", "frame"),
        ("OilPressRight", 0.222, 0.758, 0.025, None, "OilPressRight", "frame"),
        ("Fuel", 0.222, 0.696, 0.025, "needle", "FuelQty", "frame"),
        ("Clock", 0.292, 0.764, 0.024, None, "Clock", "frame"),
        ("Hydraulic", 0.292, 0.700, 0.024, None, "Hydraulic", "frame"),
        ("OxygenPress", 0.360, 0.700, 0.023, None, "OxygenPress", "oxygen_blue"),
        ("FuelAux", 0.292, 0.828, 0.020, None, "FuelAux", "frame"),
        ("OxygenFlow", 0.355, 0.770, 0.019, None, "OxygenFlow", "oxygen_blue"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in engine_dials:
        c.instrument(name, ix, PANEL_Y - .003, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # 3. Port-Outboard Panel: Flap Position, Brake Pressure & Landing Gear Indicator Box
    c.instrument("Flap", -0.324, PANEL_Y - .003, 0.768, 0.022, "needle", tile="FlapPos", flange_mat="frame")
    c.instrument("BrakePress", -0.264, PANEL_Y - .003, 0.768, 0.022, None, tile="BrakePress", flange_mat="frame")

    c.box("Gear indicator box", (-0.310, PANEL_Y - .014, 0.696), (.110, .028, .054), "frame", .004)
    c.placard_front("GearLamps", -0.310, PANEL_Y - .030, 0.710, 0.094, 0.020)
    for gx, gname, gmat in (
        (-0.340, "GearDownLeft", "green"),
        (-0.310, "GearUp", "red"),
        (-0.280, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .029, 0.682), .0088, .005, "alloy", 18)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .032, 0.682), .0062, .006, gmat, 18))

    # 3b. Raised Upper-Left Lobe: Gun Selector Switch Panel & Rotary Ignition Switch (museum photo exact!)
    c.box("Gun selector switch panel", (-0.295, PANEL_Y - .012, 0.908), (.106, .026, .058), "black", .004)
    c.placard_front("GunPanel", -0.295, PANEL_Y - .026, 0.922, 0.092, 0.092 / 4.4)
    for k, gx in enumerate((-0.332, -0.313, -0.295, -0.277, -0.258)):
        c.disk("Gun selector switch nut", (gx, PANEL_Y - .026, 0.896), .0046, .005, "alloy", 14)
        c.rod("Gun selector switch toggle", (gx, PANEL_Y - .028, 0.896),
              (gx, PANEL_Y - .040, 0.903 if k % 2 == 0 else 0.889), .0022, "alloy", 10)
        if k in (0, 4):
            c.box("Gun selector red guard", (gx, PANEL_Y - .034, 0.900), (.013, .014, .018), "red", .002)

    c.box("Ignition rotary switch panel", (-0.305, PANEL_Y - .012, 0.844), (.094, .024, .048), "black", .004)
    c.placard_front("Ignition", -0.278, PANEL_Y - .025, 0.844, 0.054, 0.054 / 3.4)
    for ix_m in (-0.334, -0.312):
        c.disk("Ignition switch bezel", (ix_m, PANEL_Y - .025, 0.844), .0095, .006, "alloy", 18)
        c.disk("Ignition rotary knob", (ix_m, PANEL_Y - .030, 0.844), .0070, .012, "red", 16)
        c.box("Ignition rotary lever", (ix_m, PANEL_Y - .037, 0.844), (.015, .005, .004), "black", .001)

    # Lower-Center Starter / Primer / Feathering Toggle Strip (clean uncrowded lower apron)
    c.box("Lower engine starter strip", (0.118, PANEL_Y + .004, 0.612), (.154, .022, .054),
          "black", .004, rotation=(math.radians(-12.0), 0, 0))
    for k in range(4):
        sx_t = 0.068 + k * 0.032
        c.disk("Starter toggle nut", (sx_t, PANEL_Y - .009, 0.616), .0058, .005, "alloy", 14)
        c.rod("Starter toggle lever", (sx_t, PANEL_Y - .011, 0.616),
              (sx_t, PANEL_Y - .025, 0.624 if k % 2 == 0 else 0.608), .0024, "alloy", 10)
        if k in (0, 3):
            c.disk("Feather button", (sx_t, PANEL_Y - .015, 0.594), .0075, .010, "red", 14)

    # 4. Shoulder-Mounted USAAF Magnetic Compass perched cleanly on Starboard Eyebrow (0.275, 2.480, 0.968)
    cx_m, cy_m, cz_m = 0.275, 2.480, 0.968
    c.box("Coaming compass bracket", (cx_m, cy_m + .008, cz_m - .024), (.046, .042, .014), "frame", .003)
    c.rod("Coaming compass mount strut", (cx_m + .018, 2.494, 0.935), (cx_m + .014, cy_m + .004, cz_m - .020), .0060, "frame", 12)
    c.box("Coaming compass housing", (cx_m, cy_m, cz_m), (.054, .052, .054), "black", .009)
    c.tube("Coaming compass guard arch", [
        (cx_m - 0.030, cy_m, cz_m - 0.022), (cx_m - 0.030, cy_m, cz_m + 0.030),
        (cx_m + 0.030, cy_m, cz_m + 0.030), (cx_m + 0.030, cy_m, cz_m - 0.022),
    ], .0038, "frame", 3)
    c.face("Coaming compass card", (cx_m, cy_m - .027, cz_m), .019, "Compass")
    c.covers.append(c.face("Coaming compass glass", (cx_m, cy_m - .030, cz_m), .018))

    # 5. Compact Open-Top N-3B Optical Reflector Gunsight on Raised Crown Brow (0.0, 2.425, 1.120)
    # Zero leather forehead pad, unobstructed -2 deg aim ray, lower corner_ear() clips only!
    sx_s, sy_s, sz_s = 0.0, 2.425, PILOT_EYE[2]
    base_y_s, base_z_s = 2.486, 1.018
    body_z_s = sz_s - 0.048  # 1.072 -> collimator top <= 1.088 < 1.099 (-2 deg aim line!)
    c.box("N-3B base plate", (sx_s, base_y_s, base_z_s), (.082, .084, .010), "frame", .003)
    for bx in (-0.030, 0.030):
        for by in (base_y_s - 0.030, base_y_s + 0.030):
            hex_bolt(c, "N-3B base bolt", (sx_s + bx, by, base_z_s + 0.005), (0, 0, 1), .0028, "alloy")
    c.rod("N-3B pedestal neck", (sx_s, base_y_s + .004, base_z_s + .003),
          (sx_s, sy_s + .006, body_z_s - .010), .015, "frame", 16)
    c.disk("N-3B optical barrel", (sx_s, sy_s, body_z_s), .024, .054, "black", 24, (0, 1, 0))
    c.disk("N-3B top lens collar", (sx_s, sy_s, body_z_s + .012), .021, .006, "frame", 24, (0, 0, 1))
    c.disk("N-3B top optic", (sx_s, sy_s, body_z_s + .015), .018, .003, "optic", 24, (0, 0, 1))
    c.placard_front("Sight", sx_s, sy_s - .028, body_z_s - .002, 0.044, 0.044 / 3.0)
    knurled_handwheel(c, "N-3B dimmer rheostat", (sx_s - .028, sy_s, body_z_s), (1, 0, 0),
                      radius=.0075, rim_r=.0022, mat_key="brass", teeth=16, spokes=0, hub_r=.006, hub_len=.004)
    c.tube("N-3B power lead", [
        (sx_s + .014, sy_s + .008, body_z_s - .012),
        (sx_s + .022, base_y_s - .012, base_z_s + .016),
        (sx_s + .024, base_y_s + .010, base_z_s + .004),
    ], .0032, "rubber", 3)

    # Open-top angled ReflectorPane with post-subdivision centroid locked strictly to (sx_s, sy_s, sz_s)
    refl_pitch = math.radians(45.0)
    rw, rh = 0.040, 0.030
    dy_r = rh * math.cos(refl_pitch)
    dz_r = rh * math.sin(refl_pitch)
    refl_quad = [
        (sx_s - rw, sy_s - dy_r, sz_s - dz_r),
        (sx_s + rw, sy_s - dy_r, sz_s - dz_r),
        (sx_s + rw, sy_s + dy_r, sz_s + dz_r),
        (sx_s - rw, sy_s + dy_r, sz_s + dz_r),
    ]
    c.pane("ReflectorPane", refl_quad)
    refl_obj = c.live[-1]
    glass_mesh = refl_obj.data
    bm = bmesh.new()
    bm.from_mesh(glass_mesh)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=3, use_grid_fill=True)
    ctr_sub = sum((v.co for v in bm.verts), Vector((0.0, 0.0, 0.0))) / len(bm.verts)
    shift_r = Vector((sx_s, sy_s, sz_s)) - ctr_sub
    for v in bm.verts:
        v.co += shift_r
    bm.to_mesh(glass_mesh)
    bm.free()

    refl_shifted = [tuple(Vector(p) + shift_r) for p in refl_quad]
    rn = (Vector(refl_shifted[1]) - Vector(refl_shifted[0])).cross(
        Vector(refl_shifted[3]) - Vector(refl_shifted[0])
    ).normalized()
    if rn.y > 0:
        rn = -rn
    glass_thick = 0.0036
    refl_back = [tuple(Vector(p) - rn * glass_thick) for p in refl_shifted]
    c.mesh("Reflector polished edge", [*refl_shifted, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side_c in (-1, 1):
        ev, ef = corner_ear(
            refl_shifted[0], refl_shifted[1], refl_shifted[3],
            side_c, glass_thick,
            overlap=0.0050, outboard=0.0055, top_in=0.007, top_out=0.015,
            below=0.0045, front=0.0022, back=0.0022,
        )
        c.mesh(f"N-3B corner clip {'R' if side_c > 0 else 'L'}", ev, ef, "frame", smooth=False)
    c.rod("N-3B lower cradle bar", refl_shifted[0], refl_shifted[1], .0032, "steel", 12)


# ---------------------------------------------------------------------------
# AN 01-40AL-1 Fig. 18 & 19 Authentic Port & Starboard Side Consoles
# Port: R-2600 Throttles + NoSmoking, FuelSelector below, Upper/Lower Elec,
#       Gear/Flap Levers, Hydraulic Hand Pump
# Starboard: Bomb Control, Cowl Flaps, 3-Wheel Trim Box + Live -Y Dials,
#            SCR-522 VHF Radio, A-12 Demand Oxygen Regulator + Hose
# ---------------------------------------------------------------------------


def build_consoles(c: HavocShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    dy = 0.380

    z_top = 0.690
    z_bot = 0.465
    con_ys = [1.38 + dy, 1.64 + dy, 1.88 + dy, 2.08 + dy]
    ix = 0.315

    for side, sfx in ((-1, "Port"), (1, "Starboard")):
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
            ], cy, .009, "zinc_chromate", .0015)

    # =========================================================================
    # PORT CONSOLE (AN 01-40AL-1 Fig. 18):
    # =========================================================================
    # 1. Twin Wright R-2600-23 Power Quadrant + NoSmoking placard + FuelSelector below
    gated_quadrant_deck(
        c, "R-2600 quadrant", -0.376, 1.970 + dy, 0.718, .120, .210,
        [
            ("Throttle L", -0.346, .160), ("Throttle R", -0.330, .160),
            ("Prop pitch L", -0.380, .150), ("Prop pitch R", -0.364, .150),
            ("Mixture L", -0.414, .135), ("Mixture R", -0.398, .135),
        ],
        mat_housing="frame", mat_plate="alloy", fastener_mat="fastener", height=0.054,
    )

    thr_parts, prop_parts, mix_parts = [], [], []
    for tx, sfx in ((-0.346, "L"), (-0.330, "R")):
        thr_parts.append(c.tube(f"Throttle lever {sfx}", [(tx, 1.976 + dy, 0.749), (tx, 1.988 + dy, 0.796), (tx, 2.006 + dy, 0.828)], .0058, "alloy", 3))
        thr_parts.append(c.rod(f"Throttle grip {sfx}", (tx - 0.0085, 2.006 + dy, 0.828), (tx + 0.0085, 2.006 + dy, 0.828), .0115, "black", 20))
        thr_parts.append(c.disk(f"Throttle end cap {sfx}", (tx + 0.0095, 2.006 + dy, 0.828), .0054, .005, "red", 14, (1, 0, 0)))
    c.animated_specs.append(("ThrottleLever", thr_parts, (-0.338, 1.976 + dy, 0.749), None))

    for px, sfx in ((-0.380, "L"), (-0.364, "R")):
        prop_parts.append(c.tube(f"Prop pitch lever {sfx}", [(px, 1.946 + dy, 0.749), (px, 1.954 + dy, 0.786), (px, 1.966 + dy, 0.812)], .0050, "alloy", 3))
        prop_parts.append(c.knob_sculpted(f"Prop pitch knob {sfx}", px, 1.966 + dy, 0.819, .0090, .0090, .0090, "blue"))
    c.animated_specs.append(("PropLever", prop_parts, (-0.372, 1.946 + dy, 0.749), None))

    for mx, sfx in ((-0.414, "L"), (-0.398, "R")):
        mix_parts.append(c.rod(f"Mixture lever {sfx}", (mx, 1.918 + dy, 0.749), (mx, 1.926 + dy, 0.790), .0042, "steel", 12))
        mix_parts.append(c.knob_sculpted(f"Mixture knob {sfx}", mx, 1.928 + dy, 0.797, .0082, .0082, .0082, "red"))
    c.animated_specs.append(("MixtureLever", mix_parts, (-0.406, 1.918 + dy, 0.749), None))

    knurled_handwheel(c, "Quadrant friction wheel", (-0.310, 1.970 + dy, 0.718), (1, 0, 0),
                      radius=.022, rim_r=.0048, mat_key="black", teeth=24, spokes=4, spoke_mat="brass",
                      hub_r=.009, hub_len=.008)
    c.placard_console("Power", -0.378, 1.855 + dy, 0.696, 0.088, 0.026, side=-1)
    c.placard_side("NoSmoking", -0.312, 1.970 + dy, 0.718, 0.072, 0.020, normal_x=1.0)

    # Fuel Tank Selector & Crossfeed panel mounted below throttles on inboard port wall
    c.box("Fuel selector chassis", (-0.308, 1.950 + dy, 0.618), (.020, .106, .064), "frame", .004)
    c.placard_side("FuelSelector", -0.296, 1.950 + dy, 0.638, 0.082, 0.020, normal_x=1.0)
    for fy in (1.926 + dy, 1.974 + dy):
        c.disk("Fuel selector bezel", (-0.296, fy, 0.606), .010, .005, "alloy", 16, (1, 0, 0))
        c.disk("Fuel selector knob", (-0.292, fy, 0.606), .007, .008, "black", 16, (1, 0, 0))
        c.box("Fuel selector pointer", (-0.287, fy, 0.611), (.004, .003, .011), "alloy", .001)

    # 2. Upper & Lower Electrical Switch / Circuit Breaker Panels (Mid-Fwd Port Console)
    for panel_name, placard_key, cy_panel, py_plac, py_break in (
        ("Upper electrical panel", "UpperElec", 1.805 + dy, 1.780 + dy, 1.820 + dy),
        ("Lower electrical panel", "LowerElec", 1.720 + dy, 1.695 + dy, 1.735 + dy),
    ):
        c.box(f"{panel_name} chassis", (-0.388, cy_panel, 0.714), (.112, .076, .048), "frame", .007)
        c.box(f"{panel_name} face", (-0.388, cy_panel, 0.739), (.098, .066, .008), "black", .002)
        c.placard_console(placard_key, -0.388, py_plac, 0.745, 0.098 / 4.5, 0.098, side=0)
        for col_i, bx in enumerate((-0.428, -0.408, -0.388, -0.368, -0.348)):
            c.disk("Breaker collar", (bx, py_break, 0.744), .0068, .005, "alloy", 16, (0, 0, 1))
            c.disk("Breaker plunger", (bx, py_break, 0.750), .0046, .010, "black", 14, (0, 0, 1))
            c.disk("Breaker cap", (bx, py_break, 0.756), .0032, .003,
                   "red" if col_i in (0, 3) else "ink", 12, (0, 0, 1))
        c.tube(f"{panel_name} guard rail", [
            (-0.440, py_break - 0.012, 0.742), (-0.336, py_break - 0.012, 0.742),
            (-0.336, py_break - 0.012, 0.760), (-0.440, py_break - 0.012, 0.760),
        ], .0022, "alloy", 2)

    # 3. Animated Landing Gear & Wing Flap Handles (Port Console)
    c.box("Gear and flap quadrant box", (-0.376, 1.628 + dy, 0.710), (.096, .092, .042), "frame", .005)
    c.box("Gear handle slot", (-0.394, 1.628 + dy, 0.732), (.012, .076, .006), "steel", .001)
    gear_parts = [
        c.rod("Landing gear handle", (-0.394, 1.628 + dy, 0.730), (-0.394, 1.656 + dy, 0.786), .0052, "alloy", 12),
        c.disk("Gear handle wheel tyre", (-0.394, 1.658 + dy, 0.792), .0150, .010, "rubber", 20, (1, 0, 0)),
        c.disk("Gear handle wheel hub", (-0.394, 1.658 + dy, 0.792), .0076, .012, "alloy", 14, (1, 0, 0)),
    ]
    c.animated_specs.append(("GearLever", gear_parts, (-0.394, 1.628 + dy, 0.730), None))

    c.box("Flap handle slot", (-0.354, 1.628 + dy, 0.732), (.012, .076, .006), "steel", .001)
    flap_parts = [
        c.rod("Wing flap handle", (-0.354, 1.628 + dy, 0.730), (-0.354, 1.598 + dy, 0.782), .0048, "alloy", 12),
        c.box("Flap handle airfoil grip", (-0.354, 1.596 + dy, 0.788), (.024, .022, .008), "black", .003, (0.25, 0, 0)),
    ]
    c.animated_specs.append(("FlapLever", flap_parts, (-0.354, 1.628 + dy, 0.730), None))

    # 4. Emergency Hydraulic Hand-Pump (Port Aft Console)
    c.box("Hydraulic pump manifold", (-0.356, 1.480 + dy, 0.710), (.074, .096, .046), "frame", .006)
    c.placard_console("HydPump", -0.422, 1.480 + dy, 0.696, 0.088, 0.026, side=-1)
    c.disk("Hydraulic pump cylinder", (-0.352, 1.480 + dy, 0.740), .018, .060, "alloy", 20, (0, 0, 1))
    c.rod("Hydraulic hand pump handle", (-0.352, 1.480 + dy, 0.764), (-0.314, 1.522 + dy, 0.854), .0080, "alloy", 14)
    c.rod("Hydraulic pump grip", (-0.314, 1.522 + dy, 0.854), (-0.300, 1.542 + dy, 0.890), .0120, "red", 16)
    c.tube("Hydraulic pressure line", [
        (-0.376, 1.480 + dy, 0.720), (-0.400, 1.480 + dy, 0.708), (-0.424, 1.525 + dy, 0.698),
    ], .0045, "brass", 3)

    corrugated_hose(c, "Port console defroster hose", [
        (-0.304, 2.085 + dy, 0.560), (-0.304, 1.900 + dy, 0.545),
        (-0.304, 1.700 + dy, 0.535), (-0.304, 1.480 + dy, 0.550),
    ], r=.0135, mat_key="rubber", pitch=.011, depth=.20, per_seg=8)
    cable_loom(c, "Port console braided loom", [
        (-0.318, 2.070 + dy, 0.675), (-0.318, 1.850 + dy, 0.668), (-0.318, 1.600 + dy, 0.668), (-0.318, 1.410 + dy, 0.672),
    ], strands=4, r=.0025, mat_key="rubber", clip_every=3, clip_mat="alloy")
    cable_loom(c, "Center tunnel control loom", [
        (0.058, 2.090 + dy, FLOOR_Z + 0.036), (0.058, 1.860 + dy, FLOOR_Z + 0.036), (0.058, 1.560 + dy, FLOOR_Z + 0.036),
    ], strands=4, r=.0028, mat_key="rubber", clip_every=3, clip_mat="steel")

    # =========================================================================
    # STARBOARD CONSOLE (AN 01-40AL-1 Fig. 19):
    # =========================================================================
    # 1. Bomb Control Panel (Forward Starboard Console)
    c.box("Bomb control panel box", (0.386, 2.012 + dy, 0.710), (.092, .106, .042), "black", .005)
    c.placard_console("BombPanel", 0.386, 2.020 + dy, 0.733, 0.078, 0.078 / 4.2, side=1)
    for k, bx in enumerate((0.366, 0.386, 0.406)):
        c.disk("Bomb switch nut", (bx, 1.974 + dy, 0.733), .0054, .005, "alloy", 14, (0, 0, 1))
        c.rod("Bomb switch lever", (bx, 1.974 + dy, 0.735),
              (bx, 1.974 + dy + (.008 if k != 1 else -.008), 0.752), .0026, "alloy", 10)
        if k == 2:
            c.box("Bomb salvo red guard", (bx, 1.974 + dy, 0.746), (.015, .018, .020), "red", .002)
    for lx, lmat in ((0.352, "red"), (0.420, "yellow")):
        c.disk("Bomb warning lamp bezel", (lx, 1.974 + dy, 0.733), .0046, .004, "alloy", 14, (0, 0, 1))
        c.disk("Bomb warning lamp lens", (lx, 1.974 + dy, 0.737), .0030, .005, lmat, 14, (0, 0, 1))

    # 2. Paired L/R Cowl Flap Levers (Starboard Console)
    c.box("Cowl flap box", (0.396, 1.895 + dy, 0.710), (.084, .088, .040), "frame", .005)
    c.placard_console("CowlFlaps", 0.340, 1.895 + dy, 0.696, 0.074, 0.022, side=1)
    for cx, sfx in ((0.384, "L"), (0.408, "R")):
        c.box(f"Cowl flap slot {sfx}", (cx, 1.895 + dy, 0.732), (.008, .072, .006), "black", .001)
        c.rod(f"Cowl flap lever {sfx}", (cx, 1.895 + dy, 0.730), (cx, 1.912 + dy, 0.778), .0040, "alloy", 12)
        c.knob_sculpted(f"Cowl flap knob {sfx}", cx, 1.914 + dy, 0.784, .0072, .0072, .0072, "yellow")

    # 3. 3-Wheel Trim Tab Control Box + Live Vertical -Y Indicator Dials
    c.box("Trim wheel gearbox", (0.372, 1.768 + dy, 0.722), (.124, .112, .064), "frame", .005)
    c.placard_side("Trim", 0.308, 1.768 + dy, 0.742, 0.098, 0.020, normal_x=-1.0)
    # Front -Y vertical indicator shroud holding live PitchTrim / RollTrim / YawTrim gauges
    c.box("Trim indicator shroud", (0.372, 1.708 + dy, 0.724), (.122, .016, .046), "panel", .003)
    for tname, tx in (("PitchTrim", 0.332), ("RollTrim", 0.372), ("YawTrim", 0.412)):
        c.instrument(tname, tx, 1.699 + dy, 0.724, 0.0175, "needle", flange_mat="frame")

    # Animated ElevatorTrimWheel, RudderTrimWheel, AileronTrimWheel
    elev_parts = [c.rod("Trim axle E", (0.300, 1.768 + dy, 0.722), (0.328, 1.768 + dy, 0.722), .0055, "steel", 12)]
    elev_parts.extend(knurled_handwheel(
        c, "Elevator trim wheel", (0.306, 1.768 + dy, 0.722), (1, 0, 0),
        radius=.042, rim_r=.0060, mat_key="black", teeth=32, spokes=4, spoke_mat="alloy",
        hub_r=.010, hub_len=.010,
    ) if False else [])
    # Construct crisp animated trim handwheels via c helpers directly so parts list is returned cleanly
    elev_ring = [(0.306, 1.768 + dy + 0.042 * math.cos(math.tau * i / 28), 0.722 + 0.042 * math.sin(math.tau * i / 28))
                 for i in range(29)]
    elev_parts.append(c.tube("Elevator trim wheel", elev_ring, .0058, "black", 1))
    elev_parts.append(c.disk("Elevator trim boss", (0.306, 1.768 + dy, 0.722), .011, .012, "alloy", 16, (1, 0, 0)))
    for k_sp in range(4):
        ang = math.tau * k_sp / 4
        elev_parts.append(c.rod(f"Elevator trim spoke {k_sp}", (0.306, 1.768 + dy, 0.722),
                                (0.306, 1.768 + dy + 0.039 * math.cos(ang), 0.722 + 0.039 * math.sin(ang)), .0030, "alloy", 8))
    c.animated_specs.append(("ElevatorTrimWheel", elev_parts, (0.306, 1.768 + dy, 0.722), None))

    rud_ring = [(0.362 + 0.028 * math.cos(math.tau * i / 24), 1.768 + dy + 0.028 * math.sin(math.tau * i / 24), 0.764)
                for i in range(25)]
    rud_parts = [
        c.tube("Rudder trim wheel", rud_ring, .0050, "red", 1),
        c.disk("Rudder trim boss", (0.362, 1.768 + dy, 0.764), .009, .012, "alloy", 16, (0, 0, 1)),
    ]
    for k_sp in range(3):
        ang = math.tau * k_sp / 3
        rud_parts.append(c.rod(f"Rudder trim spoke {k_sp}", (0.362, 1.768 + dy, 0.764),
                               (0.362 + 0.025 * math.cos(ang), 1.768 + dy + 0.025 * math.sin(ang), 0.764), .0028, "alloy", 8))
    c.animated_specs.append(("RudderTrimWheel", rud_parts, (0.362, 1.768 + dy, 0.764), None))

    ail_ring = [(0.416 + 0.024 * math.cos(math.tau * i / 24), 1.768 + dy + 0.024 * math.sin(math.tau * i / 24), 0.764)
                for i in range(25)]
    ail_parts = [
        c.tube("Aileron trim wheel", ail_ring, .0048, "black", 1),
        c.disk("Aileron trim boss", (0.416, 1.768 + dy, 0.764), .008, .012, "alloy", 16, (0, 0, 1)),
    ]
    for k_sp in range(3):
        ang = math.tau * k_sp / 3
        ail_parts.append(c.rod(f"Aileron trim spoke {k_sp}", (0.416, 1.768 + dy, 0.764),
                               (0.416 + 0.021 * math.cos(ang), 1.768 + dy + 0.021 * math.sin(ang), 0.764), .0026, "alloy", 8))
    c.animated_specs.append(("AileronTrimWheel", ail_parts, (0.416, 1.768 + dy, 0.764), None))

    # 4. SCR-274N / SCR-522 VHF Command Radio Box (Mid-Aft Starboard Console)
    c.box("SCR-522 radio chassis", (0.386, 1.608 + dy, 0.734), (.106, .136, .088), "frame", .008)
    c.box("SCR-522 front bezel", (0.332, 1.608 + dy, 0.736), (.012, .122, .076), "black", .003)
    c.placard_console("Radio", 0.386, 1.608 + dy, 0.780, 0.118, 0.028, side=1)
    for idx_b, (by, bcol) in enumerate(((1.652 + dy, "red"), (1.628 + dy, "yellow"), (1.604 + dy, "blue"), (1.580 + dy, "green"))):
        c.box(f"SCR-522 channel button {idx_b}", (0.321, by, 0.754), (.014, .015, .015), bcol, .003)
    for ky, kz in ((1.556 + dy, 0.754), (1.556 + dy, 0.718), (1.638 + dy, 0.718), (1.596 + dy, 0.718)):
        c.disk("SCR-522 knob collar", (0.324, ky, kz), .0095, .005, "alloy", 18, (1, 0, 0))
        c.disk("SCR-522 vernier knob", (0.318, ky, kz), .0076, .012, "black", 16, (1, 0, 0))
    c.tube("SCR-522 coaxial lead", [
        (0.370, 1.540 + dy, 0.720), (0.366, 1.522 + dy, 0.704), (0.376, 1.500 + dy, 0.695),
    ], .0050, "rubber", 3)

    # 5. Type A-12 Demand Oxygen Regulator + Corrugated Hose (Aft Starboard Console)
    c.box("A-12 oxygen regulator body", (0.396, 1.458 + dy, 0.732), (.108, .122, .084), "oxygen_blue", .008)
    c.placard_console("OxygenReg", 0.396, 1.458 + dy, 0.776, 0.104, 0.032, side=1)
    c.disk("A-12 gauge bezel", (0.340, 1.474 + dy, 0.736), .021, .010, "black", 24, (1, 0, 0))
    oxy_face = c.card("A-12 oxygen dial", [
        (0.333, 1.492 + dy, 0.718), (0.333, 1.456 + dy, 0.718),
        (0.333, 1.456 + dy, 0.754), (0.333, 1.492 + dy, 0.754),
    ], [(0, 1, 2, 3)], "dial")
    set_card_uvs(oxy_face, lambda vi: c.uv("OxygenPress", *((0, 0), (1, 0), (1, 1), (0, 1))[vi]))
    c.atlas_objects.add(oxy_face)
    c.disk("A-12 auto-mix lever boss", (0.340, 1.420 + dy, 0.752), .010, .008, "brass", 18, (1, 0, 0))
    c.disk("A-12 emergency bypass knob", (0.336, 1.420 + dy, 0.716), .015, .011, "red", 20, (1, 0, 0))
    corrugated_hose(c, "Corrugated oxygen hose", [
        (0.370, 1.402 + dy, 0.706),
        (0.354, 1.355 + dy, 0.690),
        (0.346, 1.300 + dy, 0.704),
        (0.372, 1.255 + dy, 0.736),
        (0.422, 1.215 + dy, 0.764),
    ], r=.0105, mat_key="rubber", pitch=.009, depth=.18, per_seg=8)
    c.box("Oxygen hose bulkhead clip", (0.464, 1.215 + dy, 0.764), (.112, .024, .026), "frame", .003)
    cable_loom(c, "Starboard console braided loom", [
        (0.318, 2.060 + dy, 0.672), (0.318, 1.780 + dy, 0.668), (0.318, 1.440 + dy, 0.670),
    ], strands=3, r=.0024, mat_key="rubber", clip_every=3, clip_mat="alloy")


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: HavocShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    rings = []
    for yf in (1.43, 1.78, 2.13, 2.48, 2.80):
        ox_hi = fuselage_outer_x(yf, 0.90, air_bvh) - 0.024
        ox_lo = fuselage_outer_x(yf, FLOOR_Z + 0.04, air_bvh) - 0.024
        rings.append([
            (ox_hi, yf, 0.90), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.90),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.44, 0.62), (0.44, 0.62), (0.38, 0.86), (0.20, 1.00), (-0.20, 1.00), (-0.38, 0.86),
    ], PANEL_Y + 0.010, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.42, 0.94), (-0.52, FLOOR_Z), (0.52, FLOOR_Z), (0.42, 0.94), (0.20, 1.12), (-0.20, 1.12),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="a20g_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "a20g_cockpit_atlas.png")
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

        c = HavocShowcaseCockpit(atlas_path, surface_maps)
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
        generate_a20g_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/a20g/model/a20g_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/a20g/model/a20g_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
