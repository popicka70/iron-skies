"""Build the showcase Ilyushin Il-4 (DB-3F, 1943-44 VVS ADD White "15";
2× Tumansky M-88B 14-cylinder twin-row air-cooled radial engines) hero 3D bomber cockpit.

Fitted directly to `il4_lod0.glb` exterior BVHs (`FuselageFront`, `FuselageCenter`,
`FuselageRear`, `Canopy`, `CanopyHoodGlass`) so the authentic VVS ADD pilot station —
A-14 steel-grey interior sidewalls with structural frames & hydraulic/oxygen conduits,
armoured steel pilot bucket seat on tubular frame with brown leather pads & 4-point
webbing harness, center floor-mounted Il-4 bomber spectacle control column
(`ControlColumn`), VVS cast-alloy rudder pedals (`RudderPedalLeft`/`RudderPedalRight`),
matte-black crinkle VVS metric instrument panel canted 14 deg toward the pilot eye
(US-750 km/h ASI, AGP-2 artificial horizon, VR-30 ±30 m/s variometer, VD-12 metric
altimeter, GPK-48 gyrocompass, P-1 turn-and-slip, twin M-88B radial engine matrix:
TE-45 0-3500 RPM, MV-12 300-1200 mmHg boost, TCT-9 0-300 °C cylinder-head temperature,
TM-1 0-120 °C oil temperature, 3-axis trim pod, undercarriage lamps, ESBR-3P bomb-release
console), flat armoured stepped windscreen (`ArmourPane`, `QuarterPanes`, `HoodPane`,
`Inner *`) with hidden bomber eye-line reference quad (`ReflectorPane`, hidden at
runtime in `FighterCockpit.cs`), and port twin-M-88B throttle/prop/mixture/trim/gear/flap
quadrant — seals cleanly with zero exterior skin penetration and zero floating parts while
preserving every live node and material contract expected by `FighterCockpit.cs`
(`Fit.VvsTwin` + `CockpitLightingNation.Vvs`).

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
# Authoritative Ilyushin Il-4 Pilot Cockpit Coordinates (Blender Frame)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG.
# Exterior pilot canopy (`Canopy` + `CanopyHoodGlass` world space):
#   X in [-0.50, +0.50], Y in [+0.16, +1.68], Z in [+1.02, +1.53].
#   Roof above (0.000, 0.920): Z = 1.520 m (140 mm headroom above Z = 1.380).
#   Fuselage half-width at Y=0.20..1.66: X(z=0.56..0.96) = 0.72..0.62 m.
# ---------------------------------------------------------------------------

PILOT_X = 0.000
PILOT_EYE = (0.000, 0.920, 1.380)  # Godot: (0.000, +1.380, -0.920)
FLOOR_Z = 0.560
SILL_Z = 1.005
PANEL_Y = 1.425
PANEL_Z_REF = 1.060
PANEL_CANT_DEG = 14.0
PANEL_CANT_RAD = math.radians(PANEL_CANT_DEG)
BLIND_OFFSET_N = 0.012
FWD_FIREWALL_Y = 1.655
AFT_BULKHEAD_Y = 0.210

# ---------------------------------------------------------------------------
# 2048x2048 Showcase VVS Twin Tumansky M-88B Radial Dial & Placard Atlas (7x7)
# Calibrated 1:1 to FighterCockpit.cs (`Fit.VvsTwin`):
#   - ASI (US-750): SpeedMarks 100-750 km/h (Vne 465 km/h)
#   - Climb (VR-30): -30..+30 m/s
#   - Altimeter (VD-12): Metres x100 / km
#   - Port & Stbd M-88B RPM (TE-45): 0-3500 RPM (-135..+135 deg)
#   - Port & Stbd M-88B Boost (MV-12): 300-1200 mmHg (-135..+135 deg)
#   - Port & Stbd M-88B Cylinder Head Temp (TCT-9): 0-300 C (-135..+135 deg)
#   - Port & Stbd M-88B Oil Temp (TM-1): 0-120 C (-135..+135 deg)
#   - 3-Axis Trim: -65..+65 deg
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "il4"
ART_PX = 512

VVS_SPEED_MARKS = (100, 150, 200, 300, 400, 500, 600, 700, 750)
VVS_SPEED_ANGLES = (-144, -132, -110, -60, -8, 44, 94, 132, 150)
VVS_CLIMB_MARKS = ("30", "20", "10", "5", "0", "5", "10", "20", "30")
VVS_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

IL4_DIALS: dict[str, tuple] = {
    "Airspeed": ("SKOROST", "km/h", VVS_SPEED_MARKS, VVS_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("VARIOMETR", "m/s", VVS_CLIMB_MARKS, VVS_CLIMB_ANGLES, 2),
    "Altitude": ("VYSOTA", "m x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("GIROKOMPAS", "GPK-48", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("POVOROT", "P-1", (), (), 1),
    # Twin Tumansky M-88B Tachometers (0-3500 RPM, -135..+135 deg)
    "RpmLeft": ("OBOROTY L", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "RpmRight": ("OBOROTY R", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                 tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    # Twin M-88B Manifold Pressure MV-12 (300-1200 mmHg, -135..+135 deg)
    "BoostLeft": ("NADDUV L", "mmHg x100", (3, 4.5, 6, 7.5, 9, 10.5, 12),
                  tuple(-135 + 270 * i / 6 for i in range(7)), 3),
    "BoostRight": ("NADDUV R", "mmHg x100", (3, 4.5, 6, 7.5, 9, 10.5, 12),
                   tuple(-135 + 270 * i / 6 for i in range(7)), 3),
    # Twin M-88B Air-Cooled Cylinder Head Temp TCT-9 (0-300 C, -135..+135 deg)
    "CoolantLeft": ("GOLOVKI L", "°C", (0, 50, 100, 150, 200, 250, 300),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "CoolantRight": ("GOLOVKI R", "°C", (0, 50, 100, 150, 200, 250, 300),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    # Twin M-88B Oil Temp TM-1 (0-120 C, -135..+135 deg)
    "OilTempLeft": ("MASLO L", "°C", (0, 20, 40, 60, 80, 100, 120),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTempRight": ("MASLO R", "°C", (0, 20, 40, 60, 80, 100, 120),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    # 3-Axis Trim Position Indicators (-65..+65 deg)
    "PitchTrim": ("TRIM ELEV", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("TRIM AIL", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("TRIM RUD", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    # VVS Bomber Systems
    "OilPressLeft": ("DAVL MASL L", "kg/cm²", (0, 3, 6, 9, 12), (-135, -67.5, 0, 67.5, 135), 3),
    "OilPressRight": ("DAVL MASL R", "kg/cm²", (0, 3, 6, 9, 12), (-135, -67.5, 0, 67.5, 135), 3),
    "FuelMain": ("BENZIN", "L x100", (0, 6, 12, 18, 24, 30),
                 tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "CowlFlapInd": ("STVORKI", "OPEN %", (0, 25, 50, 75, 100), (-135, -67.5, 0, 67.5, 135), 2),
    "FlapInd": ("SHCHITKI", "DEG", (0, 15, 30, 45), (-135, -45, 45, 135), 3),
    "BrakePress": ("VOZDUKH", "atm", (0, 15, 30, 45, 60), (-135, -67.5, 0, 67.5, 135), 3),
    "Oxygen": ("KISLOROD", "atm", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "Clock": ("AChS-1", "TIME", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "VoltsAmps": ("24V BORT", "VOLTS", (0, 6, 12, 18, 24, 30),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "Suction": ("VAKUUM", "mmHg", (0, 40, 80, 120), (-135, -45, 45, 135), 4),
}

# Tumansky M-88B limits: cruise 2100 RPM, max continuous 2375 RPM, takeoff 2400 RPM;
# CHT 140-215 C green, 215-230 C amber, >230 C red; Vne 465 km/h.
_RPM_ARCS = [(4, 35, (58, 152, 68)), (35, 50, (218, 172, 42)), (50, 135, (202, 46, 36))]
_BOOST_ARCS = [(10, 55, (58, 152, 68)), (55, 76, (218, 172, 42)), (76, 135, (202, 46, 36))]
_CHT_ARCS = [(-9, 58, (58, 152, 68)), (58, 72, (218, 172, 42)), (72, 135, (202, 46, 36))]
_OIL_ARCS = [(-22, 60, (58, 152, 68)), (60, 86, (218, 172, 42)), (86, 135, (202, 46, 36))]

IL4_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(-125, -8, (58, 152, 68)), (-8, 26, (218, 172, 42)), (26, 150, (202, 46, 36))],
    "RpmLeft": _RPM_ARCS, "RpmRight": _RPM_ARCS,
    "BoostLeft": _BOOST_ARCS, "BoostRight": _BOOST_ARCS,
    "CoolantLeft": _CHT_ARCS, "CoolantRight": _CHT_ARCS,
    "OilTempLeft": _OIL_ARCS, "OilTempRight": _OIL_ARCS,
    "OilPressLeft": [(-135, -80, (202, 46, 36)), (-22, 68, (58, 152, 68))],
    "OilPressRight": [(-135, -80, (202, 46, 36)), (-22, 68, (58, 152, 68))],
    "FuelMain": [(-135, -96, (202, 46, 36))],
    "CowlFlapInd": [(-135, 0, (58, 152, 68)), (0, 135, (218, 172, 42))],
    "FlapInd": [(-135, 0, (58, 152, 68)), (0, 90, (218, 172, 42))],
    "BrakePress": [(-27, 68, (58, 152, 68))],
    "Oxygen": [(-135, -80, (202, 46, 36)), (-45, 135, (58, 138, 188))],
    "VoltsAmps": [(42, 96, (58, 152, 68))],
    "Suction": [(-34, 34, (58, 152, 68))],
}

VVS_CODES: dict[str, str] = {
    "Airspeed": "US-750",
    "Altitude": "VD-12",
    "Climb": "VR-30",
    "TurnBank": "P-1",
    "RpmLeft": "TE-45", "RpmRight": "TE-45",
    "BoostLeft": "MV-12", "BoostRight": "MV-12",
    "CoolantLeft": "TCT-9", "CoolantRight": "TCT-9",
    "OilTempLeft": "TM-1", "OilTempRight": "TM-1",
    "OilPressLeft": "EM-12", "OilPressRight": "EM-12",
    "FuelMain": "BE-22",
    "Oxygen": "KP-12",
    "VoltsAmps": "VA-240",
}

IL4_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ('ILYUSHIN Il-4 (DB-3F) · VVS ADD "15"', "2× TUMANSKY M-88B · VNE 465 KM/H · MAX 11,300 KG", 7.80, "dark"),
    "Quadrant": ("M-88B · VISh-23 QUADRANT", "GAZ  ·  SHAG VINTA  ·  KORREKTOR", 4.40, "dark"),
    "Undercarriage": ("SHASSI / UNDERCARRIAGE", "LEVO  ·  UBRANO  ·  PRAVO", 4.50, "dark"),
    "BombRelease": ("ESBR-3P BOMB RELEASE", "SALVO  ·  SERIES  ·  BAY DOORS", 3.60, "red"),
    "Radio": ("RSB-3BIS / RPK-10 RADIO", "PILOT  ·  NAVIGATOR  ·  GUNNERS", 3.60, "dark"),
    "CowlShutters": ("M-88B COWL SHUTTERS", "MAX CHT 230 C · 2ND GEAR 3,800 M", 4.20, "yellow"),
    "FuelCocks": ("FUEL & MAGNETOS L / R", "0 · M1 · M2 · M1+2 · CROSSFEED", 3.80, "dark"),
    "NavComms": ("SPU-3F INTERCOM", "NOSE OPB-1R  ·  UTK-1  ·  LU", 4.20, "dark"),
    "TrimPlq": ("TRIMMERY / 3-AXIS TRIM", "ELEV  ·  AIL  ·  RUDDER", 3.80, "dark"),
    "OxygenPlq": ("KP-12 OXYGEN SYSTEM", "OPEN ABOVE 4,000 M", 3.60, "blue"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(IL4_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(IL4_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, f"Too many atlas slots: {len(ATLAS_SLOTS)}"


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


def generate_il4_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 showcase VVS Il-4 2× M-88B radial dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (18, 20, 21))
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
        "RpmLeft", "RpmRight", "BoostLeft", "BoostRight",
        "CoolantLeft", "CoolantRight", "OilTempLeft", "OilTempRight",
    }

    for idx, (name, spec) in enumerate(IL4_DIALS.items()):
        rng = random.Random(idx * 419 + 414)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(15, 24) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(11, v), max(12, v + 1), max(13, v + 2))

        draw = ImageDraw.Draw(tile)
        if name in luminous_dials:
            ink = (232, 246, 206)
            muted = (168, 182, 156)
        else:
            ink = (228, 230, 222)
            muted = (162, 168, 162)

        label, unit, marks, angles, divisions = spec
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 58, 60), width=2)

        for a0, a1, col in IL4_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=11)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=7)
            if str(mark):
                if len(marks) >= 11:
                    fsize, rad_txt = 22, 148
                elif len(marks) >= 9:
                    fsize, rad_txt = 24, 150
                elif len(marks) >= 7:
                    fsize, rad_txt = 26, 148
                else:
                    fsize = 34 if len(marks) <= 6 else 30
                    rad_txt = 148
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
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(44, 48, 50), outline=(82, 86, 88), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(15, 17, 18), width=2)

        if label and name != "TurnBank":
            f_lbl = fonts[22 if len(label) > 10 else (26 if len(label) > 7 else 30)]
            y_lbl = 196 if name in {"PitchTrim", "RollTrim", "YawTrim"} else 184
            draw.text((c, y_lbl), label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name != "TurnBank":
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in VVS_CODES:
            draw.text((c, 404), VVS_CODES[name], font=fonts[16], fill=(124, 134, 128), anchor="mm")

        if name == "Horizon":
            draw.pieslice((c - 186, c - 186, c + 186, c + 186), 180, 360, fill=(44, 60, 76))
            draw.pieslice((c - 186, c - 186, c + 186, c + 186), 0, 180, fill=(52, 42, 34))
            draw.line((c - 182, c, c + 182, c), fill=ink, width=6)
            for dy_p in (-46, 46):
                draw.line((c - 56, c + dy_p, c + 56, c + dy_p), fill=muted, width=4)
            draw.line((c - 86, c + 4, c - 26, c + 4), fill=(236, 188, 56), width=8)
            draw.line((c + 26, c + 4, c + 86, c + 4), fill=(236, 188, 56), width=8)
            draw.ellipse((c - 10, c - 6, c + 10, c + 14), fill=(236, 188, 56))
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 194
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(26, 30, 32), outline=muted, width=5)
            for gx_off, glbl in ((-110, "33"), (-55, "N"), (0, "3"), (55, "6"), (110, "E")):
                draw.line((c + gx_off, 198, c + gx_off, 232), fill=ink, width=5)
                draw.text((c + gx_off, 268), glbl, font=fonts[28], fill=ink, anchor="mm")
            for gx_sub in range(-132, 133, 22):
                draw.line((c + gx_sub, 198, c + gx_sub, 214), fill=muted, width=3)
            draw.line((c, 156, c, 196), fill=(236, 188, 56), width=6)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 74, 72), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(112, 120, 118), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(232, 242, 184), width=6)

        elif name == "TurnBank":
            for tx in (c - 72, c, c + 72):
                draw.rectangle((tx - 7, 68, tx + 7, 102), fill=ink)
            draw.text((c - 116, 122), "L", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c + 116, 122), "R", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c, 180), "POVOROT P-1", font=fonts[24], fill=ink, anchor="mm")
            draw.arc((100, 220, 412, 362), 34, 146, fill=(42, 46, 46), width=36)
            draw.arc((108, 228, 404, 354), 36, 144, fill=(148, 158, 146), width=24)
            for cx_l in (c - 22, c + 22):
                draw.line((cx_l, 326, cx_l, 364), fill=(22, 24, 24), width=5)
            draw.line((c, c + 18, c, 94), fill=ink, width=10)
            draw.ellipse((c - 20, c - 20, c + 20, c + 20), fill=(34, 36, 38), outline=ink, width=4)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 54, c - 26, c + 146, c + 26), radius=8,
                                   fill=(26, 30, 32), outline=muted, width=3)
            draw.text((c + 100, c), "760", font=fonts[20], fill=ink, anchor="mm")

        elif name == "Clock":
            px_h, py_h = dial_pt(310.0, 118)
            px_m, py_m = dial_pt(62.0, 168)
            draw.line((c, c, px_h, py_h), fill=ink, width=10)
            draw.line((c, c, px_m, py_m), fill=ink, width=6)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 36, 38), outline=ink, width=3)

        elif name in {"OilPressLeft", "OilPressRight", "FuelMain", "CowlFlapInd",
                      "FlapInd", "BrakePress", "Oxygen", "VoltsAmps", "Suction"}:
            ang_park = {
                "OilPressLeft": 22.0, "OilPressRight": 26.0, "FuelMain": 84.0,
                "CowlFlapInd": -45.0, "FlapInd": -130.0, "BrakePress": 34.0,
                "Oxygen": 70.0, "VoltsAmps": 68.0, "Suction": -6.0,
            }[name]
            px1, py1 = dial_pt(ang_park, 174)
            px0, py0 = dial_pt(ang_park + 180, 36)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 36, 38), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    for name, (l1, l2, aspect, style) in IL4_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (20, 22, 24),
            "red": (134, 26, 22),
            "yellow": (184, 146, 32),
            "blue": (28, 62, 94),
        }
        fg_map = {
            "dark": ((238, 238, 220), (188, 192, 184), (154, 160, 156)),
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
            d.ellipse((rx0 - 7, ry0 - 7, rx0 + 7, ry0 + 7), fill=brd, outline=(18, 20, 20), width=2)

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
    """Synthesize 7 seamless 512x512 procedural VVS Il-4 PBR cockpit material sets."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19430414)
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

    crinkle_h = 0.56 * _tile_noise(168) + 0.32 * _tile_noise(96) + 0.18 * _tile_noise(32)
    crinkle_alb = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_alb[..., 0] = np.clip(34 + crinkle_h * 18, 18, 58)
    crinkle_alb[..., 1] = np.clip(37 + crinkle_h * 18, 20, 60)
    crinkle_alb[..., 2] = np.clip(39 + crinkle_h * 18, 22, 62)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(186 + crinkle_h * 26, 146, 234)
    crinkle_orm[..., 2] = 14

    grain_x = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    a14_h = 0.28 * grain_x + 0.42 * _tile_noise(64) + 0.30 * _tile_noise(16)
    a14_alb = np.zeros((n, n, 3), dtype=np.uint8)
    a14_alb[..., 0] = np.clip(82 + a14_h * 18, 56, 112)
    a14_alb[..., 1] = np.clip(90 + a14_h * 18, 62, 120)
    a14_alb[..., 2] = np.clip(95 + a14_h * 18, 66, 126)
    a14_nrm = _height_to_normal(a14_h, 1.30)
    a14_orm = np.zeros((n, n, 3), dtype=np.uint8)
    a14_orm[..., 0] = 255
    a14_orm[..., 1] = np.clip(164 + a14_h * 24, 128, 206)
    a14_orm[..., 2] = 28

    frm_h = 0.25 * _tile_noise(96) + 0.45 * _tile_noise(28) + 0.30 * _tile_noise(12)
    frm_alb = np.zeros((n, n, 3), dtype=np.uint8)
    frm_alb[..., 0] = np.clip(36 + frm_h * 14, 22, 58)
    frm_alb[..., 1] = np.clip(40 + frm_h * 14, 24, 62)
    frm_alb[..., 2] = np.clip(43 + frm_h * 14, 26, 66)
    frm_nrm = _height_to_normal(frm_h, 1.25)
    frm_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frm_orm[..., 0] = 255
    frm_orm[..., 1] = np.clip(158 + frm_h * 24, 120, 200)
    frm_orm[..., 2] = 36

    pr_h = 0.35 * _tile_noise(72) + 0.40 * _tile_noise(24) + 0.25 * _tile_noise(10)
    pr_alb = np.zeros((n, n, 3), dtype=np.uint8)
    pr_alb[..., 0] = np.clip(64 + pr_h * 16, 42, 88)
    pr_alb[..., 1] = np.clip(68 + pr_h * 16, 46, 94)
    pr_alb[..., 2] = np.clip(62 + pr_h * 14, 42, 86)
    pr_nrm = _height_to_normal(pr_h, 1.35)
    pr_orm = np.zeros((n, n, 3), dtype=np.uint8)
    pr_orm[..., 0] = 255
    pr_orm[..., 1] = np.clip(174 + pr_h * 22, 138, 212)
    pr_orm[..., 2] = 24

    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    alloy_h = 0.60 * streak + 0.30 * _tile_noise(128) + 0.10 * _tile_noise(24)
    alloy_alb = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_alb[..., 0] = np.clip(164 + alloy_h * 28, 118, 206)
    alloy_alb[..., 1] = np.clip(169 + alloy_h * 28, 122, 210)
    alloy_alb[..., 2] = np.clip(172 + alloy_h * 28, 124, 212)
    alloy_nrm = _height_to_normal(alloy_h, 1.45)
    alloy_orm = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_orm[..., 0] = 255
    alloy_orm[..., 1] = np.clip(84 + alloy_h * 28, 52, 128)
    alloy_orm[..., 2] = 216

    leather_h = 0.55 * _tile_noise(128) + 0.30 * _tile_noise(48) + 0.15 * _tile_noise(16)
    leather_alb = np.zeros((n, n, 3), dtype=np.uint8)
    leather_alb[..., 0] = np.clip(58 + leather_h * 18, 30, 86)
    leather_alb[..., 1] = np.clip(38 + leather_h * 14, 18, 60)
    leather_alb[..., 2] = np.clip(26 + leather_h * 12, 13, 44)
    leather_nrm = _height_to_normal(leather_h, 2.5)
    leather_orm = np.zeros((n, n, 3), dtype=np.uint8)
    leather_orm[..., 0] = 255
    leather_orm[..., 1] = np.clip(180 + leather_h * 28, 140, 222)
    leather_orm[..., 2] = 6

    rib = 0.40 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.40 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_alb = np.zeros((n, n, 3), dtype=np.uint8)
    rub_alb[..., 0] = np.clip(26 + rub_h * 11, 14, 44)
    rub_alb[..., 1] = np.clip(28 + rub_h * 11, 16, 46)
    rub_alb[..., 2] = np.clip(29 + rub_h * 11, 16, 47)
    rub_nrm = _height_to_normal(rub_h, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(212 - rub_h * 20, 176, 244)
    rub_orm[..., 2] = 6

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_alb, crinkle_nrm, crinkle_orm),
        ("a14", a14_alb, a14_nrm, a14_orm),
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
# Exterior LOD0 BVH Extraction & Exact Il-4 Greenhouse Conformity
# ---------------------------------------------------------------------------


def _extract_pilot_canopy(canopy_objs: list[bpy.types.Object]) -> dict:
    def qkey(v: Vector) -> tuple[int, int, int]:
        return (int(round(v.x * 1000)), int(round(v.y * 1000)), int(round(v.z * 1000)))

    k_to_idx: dict[tuple[int, int, int], int] = {}
    verts: list[Vector] = []
    faces: list[tuple[int, ...]] = []
    for obj in canopy_objs:
        if obj is None or obj.type != "MESH":
            continue
        mw = obj.matrix_world
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        for f in bm.faces:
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
        raise RuntimeError("No Il-4 pilot canopy faces extracted!")
    return {"verts": verts, "faces": faces}


def _compute_inward_inset(verts: list[Vector], faces: list[tuple[int, ...]], offset_m: float = 0.0045) -> list[Vector]:
    v_nrm = [Vector((0.0, 0.0, 0.0)) for _ in verts]
    for f in faces:
        p0, p1, p2 = verts[f[0]], verts[f[1]], verts[f[2]]
        fn = (p1 - p0).cross(p2 - p0)
        if fn.length > 1e-8:
            fn.normalize()
            ctr = sum((verts[i] for i in f), Vector((0, 0, 0))) / len(f)
            if fn.dot(Vector((ctr.x, (ctr.y - 0.90) * 0.4, ctr.z - 0.95))) < 0.0:
                fn = -fn
            for i in f:
                v_nrm[i] += fn
    out = []
    for v, n in zip(verts, v_nrm):
        if n.length > 1e-6:
            n = n.normalized()
        else:
            n = (v - Vector((0.0, min(1.60, max(0.20, v.y)), 0.95))).normalized()
        out.append(v - n * offset_m)
    return out


def extract_exterior_geometry(exterior_path: Path) -> dict:
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")
    bpy.context.view_layer.update()

    fuse_objs = [
        bpy.data.objects.get(nm)
        for nm in ("FuselageFront", "FuselageCenter", "FuselageRear")
        if bpy.data.objects.get(nm) is not None
    ]
    canopy_objs = [
        bpy.data.objects.get(nm)
        for nm in ("Canopy", "CanopyHoodGlass")
        if bpy.data.objects.get(nm) is not None
    ]
    frame_objs = [
        bpy.data.objects.get(nm)
        for nm in ("WindscreenFrame", "CanopyHoodFrame")
        if bpy.data.objects.get(nm) is not None
    ]
    if not fuse_objs or not canopy_objs:
        raise RuntimeError(f"{exterior_path} is missing Fuselage* or Canopy* meshes")

    def bvh_for(objs: list[bpy.types.Object]) -> BVHTree:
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

    main_canopy = _extract_pilot_canopy(canopy_objs)

    return {
        "skin_bvh": bvh_for(fuse_objs),
        "glass_bvh": bvh_for(canopy_objs),
        "hull_bvh": bvh_for(fuse_objs + canopy_objs),
        "full_bvh": bvh_for(fuse_objs + canopy_objs + frame_objs),
        "main_canopy": main_canopy,
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree, skin_bvh: BVHTree | None = None) -> float:
    y_q = max(0.16, min(1.68, y))
    res = 0.68
    hit2, _, _, _ = hull_bvh.ray_cast(Vector((1.30, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.28)
    if hit2 is not None and 0.05 < abs(hit2.x) < 1.00:
        res = abs(hit2.x)
    else:
        hit, _, _, _ = hull_bvh.ray_cast(Vector((0.01, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.30)
        if hit is not None and 0.05 < abs(hit.x) < 1.00:
            res = abs(hit.x)
    if skin_bvh is not None and z < 1.05:
        hs, _, _, _ = skin_bvh.ray_cast(Vector((1.30, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.28)
        if hs is not None and 0.05 < abs(hs.x) < 1.00:
            res = min(res, abs(hs.x))
    return res


def hull_top_z(x: float, y: float, hull_bvh: BVHTree, skin_bvh: BVHTree | None = None) -> float:
    y_q = max(0.16, min(1.68, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 2.40)), Vector((0.0, 0.0, -1.0)), 2.50)
    if hit is not None and hit.z > 0.60:
        return float(hit.z)
    return 1.50


def _clamp_inside_hull(
    x: float,
    y: float,
    z: float,
    hull_bvh: BVHTree,
    skin_bvh: BVHTree | None = None,
    margin: float = 0.030,
) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    for _ in range(3):
        ox = hull_outer_x(y, z, hull_bvh, skin_bvh)
        if abs(x) > ox - margin:
            x = sx * max(0.0, ox - margin)
        tz = hull_top_z(x, y, hull_bvh, skin_bvh)
        if z > tz - margin:
            z = tz - margin
    ox = hull_outer_x(y, z, hull_bvh, skin_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    return (x, y, z)


_CANT_COS = math.cos(PANEL_CANT_RAD)
_CANT_SIN = math.sin(PANEL_CANT_RAD)


def panel_y_at(z: float, normal_off: float = 0.0) -> float:
    return PANEL_Y + (z - PANEL_Z_REF) * math.tan(PANEL_CANT_RAD) - normal_off * _CANT_COS


def panel_pt(x: float, z: float, normal_off: float = 0.0) -> tuple[float, float, float]:
    y0 = PANEL_Y + (z - PANEL_Z_REF) * math.tan(PANEL_CANT_RAD)
    return (x, y0 - normal_off * _CANT_COS, z + normal_off * _CANT_SIN)


# ---------------------------------------------------------------------------
# Showcase Ilyushin Il-4 Cockpit Builder Context
# ---------------------------------------------------------------------------


class Il4ShowcaseCockpit:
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
        a14_alb, a14_nrm, a14_orm = surface_maps["a14"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        primer_alb, primer_nrm, primer_orm = surface_maps["primer"]
        alloy_alb, alloy_nrm, alloy_orm = surface_maps["alloy"]
        leather_alb, leather_nrm, leather_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        panel_mat = image_material("Il4PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("Il4BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        subpanel_mat = image_material("Il4SubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        a14_mat = image_material("Il4A14SteelGreyTub", a14_alb, a14_nrm, uv_scale=2.6, orm_path=a14_orm)
        frame_mat = image_material("Il4GreenhouseFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        primer_mat = image_material("Il4FloorPrimer", primer_alb, primer_nrm, uv_scale=2.8, orm_path=primer_orm)
        alloy_mat = image_material("Il4Duralumin", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm)
        leather_mat = image_material("Il4Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("Il4Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "subpanel": subpanel_mat,
            "paint": a14_mat,
            "frame": frame_mat,
            "flange": material("Il4FrameFlange", (.048, .054, .058), .44, .26),
            "primer": primer_mat,
            "alloy": alloy_mat,
            "steel": material("Il4GunmetalSteel", (.24, .25, .26), .34, .82),
            "armour_steel": material("Il4ArmourSteel", (.14, .16, .18), .48, .66),
            "fastener": material("Il4Fasteners", (.36, .37, .38), .36, .74),
            "black": material("Il4Bakelite", (.020, .021, .022), .36, .03),
            "doorway": material("Il4FuselageDark", (.012, .013, .014), .88, .02),
            "brass": material("Il4Brass", (.48, .32, .088), .34, .84),
            "copper": material("Il4Copper", (.46, .20, .092), .38, .80),
            "oxide": material("Il4OxideFlange", (.160, .066, .044), .54, .20),
            "red": material("Il4Red", (.40, .042, .030), .44, .05),
            "yellow": material("Il4Yellow", (.52, .38, .070), .48, .02),
            "green": material("Il4GreenLamp", (.065, .210, .080), .32, .04),
            "oxygen_blue": material("Il4OxygenBlue", (.048, .082, .122), .44, .20),
            "leather": leather_mat,
            "webbing": material("Il4Webbing", (.34, .31, .22), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("Il4Needle", (.88, .92, .72), .48, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Il4DialAtlas", atlas_path, roughness=.64, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "dial"}:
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
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = ("needle" if name.startswith("Needle")
                    else "rotor" if name in {"DirectionCard", "CompassCard"} else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        spec = IL4_PLACARDS.get(slot_key)
        if spec is None:
            return ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        return placard_uv_corners(spec[2])

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        audit_cards(self.cards, Vector(PILOT_EYE), CARD_AUDIT_ID)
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

    def canted_plate(self, name: str, xz, normal_off: float, depth: float, mat_key: str, edge: float = .0025):
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        verts = [panel_pt(x, z, normal_off - off) for off in (0.0, depth) for x, z in xz]
        return self.bevel(self.mesh(name, verts, faces, mat_key), edge)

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

    def screw(self, p, r: float = .0028, axis=(0, -1, 0), mat_key: str = "fastener"):
        self.disk("Screw head", p, r, .0018, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0010
        self.rod("Recessed slot", center - along * r * .60, center + along * r * .60, .00038, "black", 4)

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

    def face_canted(self, name: str, xyz, r: float, tile: str | None = None, cant_rad: float = PANEL_CANT_RAD):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "subpanel")
        obj.location = xyz
        obj.rotation_euler = (-cant_rad, 0.0, 0.0)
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

    def needle_canted(self, name: str, xyz, r: float, width: float = .0013, cant_rad: float = PANEL_CANT_RAD):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r),
                   (0, .93 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        obj.rotation_euler = (-cant_rad, 0.0, 0.0)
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
        z: float,
        r: float,
        base_n_off: float = 0.0,
        action: str | None = None,
        tile: str | None = None,
        flange_mat: str = "frame",
        cant_rad: float = PANEL_CANT_RAD,
    ):
        tile_key = tile or name
        rot_x = (-cant_rad, 0.0, 0.0)
        n_dir = (0.0, -math.cos(cant_rad), math.sin(cant_rad))

        def p_at(n_off: float) -> tuple[float, float, float]:
            return panel_pt(x, z, base_n_off + n_off)

        self.box(f"{name} flange", p_at(-0.003), (r * 2.06, .010, r * 2.06),
                 flange_mat, min(.005, r * .15), rotation=rot_x)
        profile = [
            (1.10, .004), (1.10, -.005), (1.06, -.0090), (1.02, -.0120),
            (0.98, -.0130), (.91, -.0088), (.87, -.003),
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
        bez.location = p_at(0.0)
        bez.rotation_euler = rot_x
        bez.data.materials.append(self.mat["steel"])
        for poly in list(bez.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1

        self.face_canted(f"{name} dial", p_at(0.004), .94 * r, tile_key, cant_rad)
        self.covers.append(self.face_canted(f"{name} glass", p_at(0.0140), .89 * r, None, cant_rad))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                sx_p = x + dx * r
                sz_p = z + dz * r * math.cos(cant_rad)
                sy_p = panel_y_at(z, base_n_off + 0.004) + dz * r * math.sin(cant_rad)
                self.screw((sx_p, sy_p, sz_p), .0015, axis=n_dir)

        if action == "horizon":
            self.live.append(self.face_canted("HorizonBall", p_at(0.008), .79 * r, None, cant_rad))
        elif action == "card":
            self.live.append(self.face_canted("DirectionCard", p_at(0.008), .78 * r, "Compass", cant_rad))
            p_lub = p_at(0.0115)
            self.box(
                "Lubber index",
                (p_lub[0], p_lub[1] + r * .68 * math.sin(cant_rad), p_lub[2] + r * .68 * math.cos(cant_rad)),
                (.0020, .003, .008), "ink", .0004, rotation=rot_x,
            )
        elif action:
            self.needle_canted("Needle" + name, p_at(0.010), .88 * r, .0013, cant_rad)
            self.disk("Pointer boss", p_at(0.0118), .0028, .0020, "black", 14, axis=n_dir)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Il4DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "Il4DialAtlas") -> None:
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
        hull_bvh = ext["hull_bvh"]
        skin_bvh = ext["skin_bvh"]
        full_bvh = ext["full_bvh"]

        refl = bpy.data.objects.get("ReflectorPane")
        if refl is not None:
            pts = [refl.matrix_world @ v.co for v in refl.data.vertices]
            ctr = sum(pts, Vector((0, 0, 0))) / len(pts)
            lat_mm = abs(ctr.x - PILOT_EYE[0]) * 1000.0
            ver_mm = abs(ctr.z - PILOT_EYE[2]) * 1000.0
            print(f"ReflectorPane boreline alignment: lateral={lat_mm:.2f} mm, vertical={ver_mm:.2f} mm")

        penetrations = 0
        max_pen_mm = 0.0
        worst_name = ""
        by_obj: dict[str, tuple[int, float, str]] = {}
        for obj in self.group.objects:
            if obj.type != "MESH":
                continue
            nm = obj.name
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "QuarterPanes", "ReflectorPane")):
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
            for onm, (cnt, pmm, info) in sorted(by_obj.items(), key=lambda kv: -kv[1][1])[:15]:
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
        print(f"Ilyushin Il-4 cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# 1. Cabin Tub, VVS A-14 Steel-Grey Ribs & Stringers, Bulkheads,
#    Armoured Pilot Seat, Il-4 Bomber Spectacle Column & VVS Rudder Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: Il4ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    ys = [AFT_BULKHEAD_Y - 0.040 + i * (FWD_FIREWALL_Y - (AFT_BULKHEAD_Y - 0.040)) / 24 for i in range(25)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        z_hi = SILL_Z + 0.045 if y < 1.50 else max(SILL_Z + 0.010, SILL_Z + 0.045 - (y - 1.50) * 0.20)
        z_levels = [FLOOR_Z - 0.012, FLOOR_Z + 0.080, 0.740, 0.870, z_hi]
        pts = [(0.0, y, FLOOR_Z - 0.016)]
        for idx_z, z in enumerate(z_levels):
            inset = 0.036 if idx_z == len(z_levels) - 1 else 0.044
            ox = min(
                hull_outer_x(y, min(SILL_Z, z), hull_bvh, skin_bvh),
                hull_outer_x(y, min(SILL_Z, z + 0.020), hull_bvh, skin_bvh),
            )
            x_lim = max(0.32, min(0.62, ox - inset))
            pts.append(_clamp_inside_hull(x_lim, y, z, hull_bvh, skin_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Il-4 cockpit tub shell", rings, "paint", thickness=0.006, smooth=False)

    # 2. Forward Navigator-Nose Crawlway Bulkhead (Y = 1.635..1.651)
    fwd_y = FWD_FIREWALL_Y - 0.020
    fwd_y_hi = fwd_y + 0.018
    ox_f0 = min(0.56, hull_outer_x(fwd_y_hi, FLOOR_Z, hull_bvh, skin_bvh) - 0.055,
                hull_outer_x(fwd_y, FLOOR_Z, hull_bvh, skin_bvh) - 0.055)
    ox_f1 = min(0.50, hull_outer_x(fwd_y_hi, 0.850, hull_bvh, skin_bvh) - 0.055,
                hull_outer_x(fwd_y, 0.850, hull_bvh, skin_bvh) - 0.055)
    z_f2_raw = min(1.060, hull_top_z(0.0, fwd_y_hi, hull_bvh, skin_bvh) - 0.060)
    ox_f2 = min(0.32, hull_outer_x(fwd_y_hi, z_f2_raw, hull_bvh, skin_bvh) - 0.060,
                hull_outer_x(fwd_y, z_f2_raw, hull_bvh, skin_bvh) - 0.060)
    z_f2 = min(z_f2_raw,
               hull_top_z(ox_f2, fwd_y_hi, hull_bvh, skin_bvh) - 0.055,
               hull_top_z(-ox_f2, fwd_y_hi, hull_bvh, skin_bvh) - 0.055)
    ox_f2 = min(ox_f2, hull_outer_x(fwd_y_hi, z_f2, hull_bvh, skin_bvh) - 0.055)
    c.plate("Forward nose crawlway bulkhead", [
        (-ox_f0, FLOOR_Z - 0.010), (ox_f0, FLOOR_Z - 0.010),
        (ox_f1, 0.850), (ox_f2, z_f2),
        (-ox_f2, z_f2), (-ox_f1, 0.850),
    ], fwd_y, .016, "primer", .003)
    c.box("Nose navigator crawlway frame", (0.0, fwd_y - 0.008, FLOOR_Z + 0.145), (.280, .020, .250), "frame", .004)
    c.box("Nose crawlway dark recess", (0.0, fwd_y - 0.014, FLOOR_Z + 0.145), (.230, .014, .210), "doorway", .002)

    # 3. Aft Dorsal-Spine & Radio-Op Partition Bulkhead (Y = AFT_BULKHEAD_Y = 0.210; full-width seal to canopy sill)
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.010, 0.72, 0.90, 1.04, 1.22, 1.38, 1.45)
    aft_sb = []
    for z in aft_zs:
        ox = min(0.58, hull_outer_x(y_aft, z, hull_bvh, skin_bvh) - 0.022)
        tz_c = hull_top_z(max(0.10, ox * 0.45), y_aft, hull_bvh, skin_bvh) - 0.024
        if z <= tz_c:
            aft_sb.append((max(0.16, ox), z))
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft cabin partition bulkhead", lip_aft, y_aft, .022, "paint", .004)
    c.box("Aft bulkhead fuselage tunnel frame", (0.0, y_aft + .024, 1.000), (.320, .020, .620), "frame", .004)
    c.box("Aft bulkhead dark recess", (0.0, y_aft + .032, 1.000), (.260, .010, .560), "doorway", .002)

    # 4. Forward Matte-Black Anti-Glare Coaming Deck (Y = 1.425..1.648, matched to panel width so never overhangs QuarterPanes!)
    cowl_ys = [1.425, 1.482, 1.538, 1.594, 1.648]
    cowl_rings = []
    n_cx = 15
    for cy in cowl_ys:
        t = (cy - 1.425) / (1.648 - 1.425)
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            z_brow = 1.234 - 0.034 * (u * u)
            z_foot = 1.214 - 0.044 * (u ** 4)
            z_target = z_brow * (1.0 - t) + z_foot * t
            ox_c = hull_outer_x(cy, min(z_target, 1.05), hull_bvh, skin_bvh) - 0.038
            w_cap = 0.322 * (1.0 - t) + 0.275 * t
            x = u * min(w_cap, ox_c)
            tz = hull_top_z(x, cy, hull_bvh, skin_bvh)
            z_p = min(z_target, tz - 0.014)
            row.append(_clamp_inside_hull(x, cy, z_p, hull_bvh, skin_bvh, margin=0.020))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)
    # Vertical matte-black forward coaming apron closing between coaming front edge and forward bulkhead
    fwd_lip_top = cowl_rings[-1]
    fwd_lip_bot = [_clamp_inside_hull(p[0] * 0.94, fwd_y + 0.002, max(FLOOR_Z + 0.15, min(z_f2 - 0.02, p[2] - 0.15)), hull_bvh, skin_bvh, margin=0.040)
                   for p in fwd_lip_top]
    c.skin("Forward coaming windscreen baffle", [fwd_lip_top, fwd_lip_bot], "black", thickness=0.005, smooth=False)
    # Lower outboard panel side cheeks below QuarterPanes (Z = FLOOR_Z..1.005) sealing footwell corners
    for side_g, stag in ((-1, "L"), (1, "R")):
        yg = 1.448
        ox_g0 = hull_outer_x(yg, FLOOR_Z + 0.04, hull_bvh, skin_bvh) - 0.042
        ox_g1 = hull_outer_x(yg, 0.850, hull_bvh, skin_bvh) - 0.042
        ox_g2 = hull_outer_x(yg, 1.005, hull_bvh, skin_bvh) - 0.042
        c.plate(f"Panel side closing cheek {stag}", [
            (side_g * 0.360, FLOOR_Z + 0.010), (side_g * ox_g0, FLOOR_Z + 0.010),
            (side_g * ox_g1, 0.850), (side_g * ox_g2, 1.005), (side_g * 0.360, 1.005),
        ], yg, .014, "frame", .002)

    # 5. Structural A-14 Sidewall Frames, Longerons & Hydraulic/Oxygen Conduits
    #    Match tub shell wall X (`ox - 0.044`, clamped to 0.62) so longerons, ribs,
    #    and conduits seat directly on the cockpit tub shell with zero floating gap.
    for side in (-1, 1):
        for z_str in (0.955, 0.810, 0.670):
            str_pts = []
            for yf in (0.24, 0.58, 0.94, 1.28, 1.60):
                ox = min(
                    hull_outer_x(yf, z_str, hull_bvh, skin_bvh),
                    hull_outer_x(yf, min(0.98, z_str + 0.020), hull_bvh, skin_bvh),
                )
                x_wall = max(0.36, min(0.618, ox - 0.045))
                str_pts.append(_clamp_inside_hull(side * x_wall, yf, z_str, hull_bvh, skin_bvh, margin=0.044))
            c.tube(f"Sidewall longeron {side}_{z_str:.2f}", str_pts, .0075, "frame", 3)

        for yf in (0.40, 0.76, 1.12, 1.46):
            rib_pts = []
            for zr in (FLOOR_Z + 0.015, 0.670, 0.810, 0.955):
                ox = min(
                    hull_outer_x(yf, zr, hull_bvh, skin_bvh),
                    hull_outer_x(yf, min(0.98, zr + 0.020), hull_bvh, skin_bvh),
                )
                x_wall = max(0.36, min(0.616, ox - 0.046))
                rib_pts.append(_clamp_inside_hull(side * x_wall, yf, zr, hull_bvh, skin_bvh, margin=0.045))
            c.tube(f"Sidewall fuselage rib {side}_{yf:.2f}", rib_pts, .0072, "alloy", 3)

        for j, mkey in enumerate(("rubber", "copper", "oxygen_blue" if side > 0 else "yellow")):
            pts = []
            zc = 0.630 + j * 0.018
            for yf in (0.24, 0.62, 1.00, 1.34, 1.60):
                ox = min(
                    hull_outer_x(yf, zc, hull_bvh, skin_bvh),
                    hull_outer_x(yf, min(0.98, zc + 0.020), hull_bvh, skin_bvh),
                )
                x_wall = max(0.36, min(0.616, ox - 0.046))
                pts.append(_clamp_inside_hull(side * x_wall, yf, zc, hull_bvh, skin_bvh, margin=0.045))
            c.tube(f"Sidewall conduit {side}_{j}", pts, .0058, mkey, 2)

    # 6. ALG-5 Primed Floor Deck, Alloy Anti-Slip Strips & Rubber Heel Mat
    floor_rings = []
    n_fy, n_fx = 14, 13
    for iy in range(n_fy):
        yf = AFT_BULKHEAD_Y + 0.01 + (FWD_FIREWALL_Y - 0.02 - AFT_BULKHEAD_Y) * iy / (n_fy - 1)
        ox = hull_outer_x(yf, FLOOR_Z, hull_bvh, skin_bvh)
        w = max(0.40, min(0.58, ox - 0.048))
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.003 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("Il-4 cockpit floor pan", floor_rings, "primer", thickness=0.012, smooth=False)

    for x_rib in (-0.36, -0.18, 0.18, 0.36):
        c.box("Floor alloy tread strip", (x_rib, 0.94, FLOOR_Z + .006), (.020, 1.32, .010), "alloy", 0.0)
    c.box("Pilot rubber heel mat", (0.0, 1.30, FLOOR_Z + .010), (.320, .380, .008), "rubber", .002)
    for j in range(8):
        c.box("Heel mat rib", (0.0, 1.14 + j * .040, FLOOR_Z + .016), (.290, .010, .005), "rubber", .0015)

    # 7. Armoured Soviet Bomber Pilot Seat (Y=0.70 -> backrest Y=0.55, 370 mm aft of PILOT_EYE Y=0.920!)
    _build_il4_seat(c, PILOT_X, 0.700, FLOOR_Z, width=0.400, back_height=0.470)

    # 8. VVS Cast-Alloy Rudder Pedals
    _build_il4_rudder_pedals(c, PILOT_X, 1.490, FLOOR_Z)

    # 9. Iconic Il-4 Bomber Spectacle Control Column (`ControlColumn`)
    _build_il4_control_column(c, PILOT_X, 1.130, FLOOR_Z)


def _build_il4_seat(c: Il4ShowcaseCockpit, x: float, y: float, floor: float, width: float, back_height: float) -> None:
    c.box("Pilot seat plinth", (x, y, floor + 0.030), (width + 0.030, .380, .052), "paint", .007)
    base_z = floor + 0.056
    for s in (-1, 1):
        xx = x + s * width * 0.32
        c.box("Pilot seat rail", (xx, y, base_z + 0.012), (.026, .34, .022), "steel", .004)
        c.box("Pilot seat pedestal", (xx, y - 0.020, base_z + 0.050), (.032, .19, .072), "frame", .005)
    c.box("Pilot seat pan", (x, y, base_z + 0.094), (width, .290, .036), "paint", .010)
    c.box("Pilot seat cushion", (x, y + 0.008, base_z + 0.120), (width * 0.88, .255, .034),
          "leather", .012, smooth=True)
    for s in (-1, 1):
        c.box("Pilot seat bolster", (x + s * width * 0.44, y - 0.004, base_z + 0.138),
              (.028, .255, .068), "frame", .008)
    c.box("Pilot armoured seatback", (x, y - 0.146, base_z + 0.116 + back_height * 0.5),
          (width + 0.020, .016, back_height + 0.034), "armour_steel", .006, (0.10, 0, 0))
    c.box("Pilot seat frame back", (x, y - 0.130, base_z + 0.114 + back_height * 0.5),
          (width, .024, back_height), "paint", .009, (0.10, 0, 0))
    c.box("Pilot seat back pad", (x, y - 0.110, base_z + 0.122 + back_height * 0.5),
          (width * 0.86, .034, back_height * 0.86), "leather", .012, (0.10, 0, 0), smooth=True)
    c.box("Pilot headrest armour", (x, y - 0.152, base_z + 0.136 + back_height),
          (.185, .015, .096), "armour_steel", .005)
    c.box("Pilot seat headrest", (x, y - 0.134, base_z + 0.136 + back_height),
          (.160, .038, .084), "leather", .014, smooth=True)
    for s in (-1, 1):
        c.rod("Pilot headrest post", (x + s * 0.048, y - 0.144, base_z + 0.096 + back_height),
              (x + s * 0.048, y - 0.140, base_z + 0.142 + back_height), .0070, "steel", 10)
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin("Pilot shoulder harness", [[(u - .017, yy, zz), (u + .017, yy, zz)] for yy, zz in (
            (y - 0.138, base_z + 0.110 + back_height),
            (y - 0.102, base_z + 0.106 + back_height),
            (y - 0.092, base_z + 0.104 + back_height * 0.66),
            (y - 0.082, base_z + 0.102 + back_height * 0.34),
            (y + 0.025, base_z + 0.142),
            (y + 0.080, base_z + 0.142),
        )], "webbing", .003)
        c.box("Pilot harness adjuster", (u, y - 0.084, base_z + 0.102 + back_height * 0.34),
              (.036, .024, .020), "brass", 0.0)
    c.skin("Pilot lap harness", [[(xx, y - 0.012, zz), (xx, y + 0.022, zz)] for xx, zz in (
        (x - width * 0.45, base_z + 0.102),
        (x - width * 0.37, base_z + 0.140),
        (x + width * 0.37, base_z + 0.140),
        (x + width * 0.45, base_z + 0.102),
    )], "webbing", .003)
    c.disk("Pilot harness buckle", (x, y + 0.008, base_z + 0.144), .024, .012, "brass", 20, (0, 0, 1))


def _build_il4_rudder_pedals(c: Il4ShowcaseCockpit, sx: float, py: float, floor: float) -> None:
    c.rod("Rudder torque crossbar", (sx - 0.215, py + 0.060, floor + 0.022),
          (sx + 0.215, py + 0.060, floor + 0.022), .010, "steel", 14)
    for s, slbl, node_name in ((-1, "L", "RudderPedalLeft"), (1, "R", "RudderPedalRight")):
        px = sx + s * 0.140
        c.box(f"Rudder pillow block {slbl}", (sx + s * 0.200, py + 0.060, floor + 0.022),
              (.022, .034, .028), "frame", .003)
        p_before = len(c.group.objects)
        c.rod(f"Rudder pedal arm {slbl}", (px, py + 0.060, floor + 0.022),
              (px, py, floor + 0.145), .0095, "steel", 14)
        c.plate(f"Rudder pedal plate {slbl}", [
            (px - 0.044, floor + 0.095), (px + 0.044, floor + 0.095),
            (px + 0.048, floor + 0.140), (px + 0.036, floor + 0.215),
            (px - 0.036, floor + 0.215), (px - 0.048, floor + 0.140),
        ], py, .014, "alloy", .0035)
        c.box(f"Rudder heel tray {slbl}", (px, py - 0.036, floor + 0.095), (.090, .076, .012), "alloy", .003)
        for i in range(5):
            c.box(f"Rudder pedal rib {slbl}", (px, py - 0.004, floor + 0.114 + i * .020),
                  (.068, .010, .0042), "frame", .0015)
        c.animated_specs.append((node_name, list(c.group.objects)[p_before:], (px, py + 0.060, floor + 0.022), None))


def _build_il4_control_column(c: Il4ShowcaseCockpit, yx: float, yy: float, floor: float) -> None:
    """Iconic Ilyushin Il-4 bomber control column with wide full-grip spectacle wheel."""
    c.box("Column floor gimbal", (yx, yy, floor + 0.044), (.114, .114, .062), "frame", .008)
    c.disk("Column boot collar", (yx, yy, floor + 0.078), .044, .010, "steel", 22, (0, 0, 1))
    n_rad, n_rings = 20, 10
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = floor + 0.080 + 0.072 * t
        r = (0.036 - 0.013 * t) + 0.0040 * math.sin(t * math.pi * 5.0)
        boot_rings.append([(yx + r * math.cos(math.tau * j / n_rad),
                            yy + r * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.mesh(
        "Column rubber gaiter",
        [p for ring in boot_rings for p in ring],
        [(i * n_rad + j, i * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + j)
         for i in range(n_rings - 1) for j in range(n_rad)],
        "rubber",
        smooth=True,
    )

    col_before = len(c.group.objects)
    top_y = yy - 0.075
    top_z = floor + 0.385  # Z = 0.945 -> spectacle top Z = 1.030, cleanly below 6-pack & eye (1.380)!
    c.tube("Column shaft", [
        (yx, yy, floor + 0.084),
        (yx, yy - 0.016, floor + 0.185),
        (yx, yy - 0.044, floor + 0.285),
        (yx, top_y, top_z),
    ], .0160, "frame", 3)
    c.disk("Column hub boss", (yx, top_y - 0.006, top_z), .026, .032, "frame", 24, (0, 1, 0))
    c.disk("Il-4 wheel medallion", (yx, top_y - 0.023, top_z), .017, .006, "steel", 22, (0, 1, 0))
    c.disk("Il-4 red star hub", (yx, top_y - 0.026, top_z), .010, .004, "red", 18, (0, 1, 0))

    wy = top_y - 0.016
    horn_pts = []
    for k in range(25):
        ang = math.radians(-170.0 + 160.0 * k / 24.0)
        hx = yx + 0.148 * math.cos(ang)
        hz = top_z + 0.032 + 0.064 * math.sin(ang)
        horn_pts.append((hx, wy, hz))
    c.tube("Spectacle wheel rim", horn_pts, .0110, "black", 4)
    for side in (-1, 1):
        c.rod("Wheel spoke", (yx + side * 0.020, wy + 0.004, top_z - 0.004),
              (yx + side * 0.105, wy, top_z - 0.020), .0085, "steel", 14)
        grip_pts = [
            (yx + side * 0.142, wy, top_z + 0.000),
            (yx + side * 0.148, wy, top_z + 0.032),
            (yx + side * 0.142, wy, top_z + 0.062),
            (yx + side * 0.128, wy, top_z + 0.080),
        ]
        c.tube(f"Spectacle grip {'R' if side > 0 else 'L'}", grip_pts, .0135, "rubber", 4)
        c.disk(f"Grip cap {'R' if side > 0 else 'L'}",
               (yx + side * 0.128, wy, top_z + 0.086), .0120, .007, "black", 16, (0, 0, 1))
    # Red bomb-salvo button (right horn) & intercom PTT button (left horn)
    c.disk("Bomb release thumb button", (yx + 0.130, wy - 0.011, top_z + 0.066), .0062, .008, "red", 14, (0, 1, 0))
    c.disk("Intercom PTT button", (yx - 0.130, wy - 0.011, top_z + 0.066), .0060, .008, "brass", 14, (0, 1, 0))
    # Pneumatic brake squeeze handle
    c.tube("Pneumatic brake lever", [
        (yx + 0.024, wy - 0.006, top_z - 0.018),
        (yx + 0.056, wy - 0.013, top_z - 0.036),
        (yx + 0.092, wy - 0.015, top_z - 0.044),
    ], .0048, "alloy", 3)
    c.animated_specs.append(("ControlColumn", list(c.group.objects)[col_before:], (yx, yy, floor + 0.044), None))


# ---------------------------------------------------------------------------
# 2. Stepped Multi-Pane Framed Il-4 Greenhouse (`ArmourPane`, `QuarterPanes`,
#    `HoodPane`), Internal Framing (`Inner *`), Sill Fairings & Eye-Line Quad
# ---------------------------------------------------------------------------


def build_canopy(c: Il4ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]
    glass_bvh = ext["glass_bvh"]
    main_canopy = ext["main_canopy"]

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
    y_split = 1.340
    for fi, f in enumerate(main_canopy["faces"]):
        cy = sum(main_canopy["verts"][vi].y for vi in f) / len(f)
        cx = sum(main_canopy["verts"][vi].x for vi in f) / len(f)
        if cy > y_split:
            if abs(cx) <= 0.245:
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

    # Structural Internal Il-4 Greenhouse Framing (`Inner *`)
    bow_prof = [
        (-0.0092, 0.0000), (0.0092, 0.0000),
        (0.0102, 0.0032), (0.0092, 0.0108),
        (0.0064, 0.0138), (0.0048, 0.0165),
        (-0.0048, 0.0165), (-0.0064, 0.0138),
        (-0.0092, 0.0108), (-0.0102, 0.0032),
    ]
    rail_prof = [
        (-0.0080, 0.000), (0.0080, 0.000),
        (0.0090, 0.0032), (0.0080, 0.0110),
        (0.0050, 0.0138), (-0.0050, 0.0138),
        (-0.0080, 0.0110), (-0.0090, 0.0032),
    ]

    def _inward_fn(p: Vector) -> Vector:
        return (Vector((0.0, min(1.60, max(0.20, p.y)), 0.98)) - p).normalized()

    def _glass_pt_exact(p_guess: tuple[float, float, float], inset: float = 0.0045) -> tuple[float, float, float]:
        pg = Vector(p_guess)
        loc, _, _, _ = glass_bvh.find_nearest(pg)
        p_hit = loc if loc is not None else pg
        return tuple(p_hit + _inward_fn(p_hit) * inset)

    def _ring_6(y: float) -> list[tuple[float, float, float]]:
        t = max(0.0, min(1.0, (1.34 - y) / (1.34 - 0.16)))
        z_top = 1.53 - 0.03 * t
        z_sh = 1.51 - 0.03 * t
        hw_sill = 0.50 - 0.02 * t
        hw_top = 0.36 - 0.02 * t
        z_sill = 1.02 + 0.02 * t
        return [
            _glass_pt_exact((-hw_sill, y, z_sill)),
            _glass_pt_exact((-hw_top, y, z_sh)),
            _glass_pt_exact((-0.24, y, z_top)),
            _glass_pt_exact((+0.24, y, z_top)),
            _glass_pt_exact((+hw_top, y, z_sh)),
            _glass_pt_exact((+hw_sill, y, z_sill)),
        ]

    shadows = []
    # Forward windscreen foot bar along the base of the flat armoured windscreen
    ws_foot_pts = [
        _glass_pt_exact((-0.50, 1.34, 1.02)),
        _glass_pt_exact((-0.48, 1.50, 1.04)),
        _glass_pt_exact((-0.24, 1.68, 1.18)),
        _glass_pt_exact((+0.24, 1.68, 1.18)),
        _glass_pt_exact((+0.48, 1.50, 1.04)),
        _glass_pt_exact((+0.50, 1.34, 1.02)),
    ]
    bow_ys = (1.340, 0.940, 0.540, 0.215)
    rings_in = [_ring_6(y) for y in bow_ys]
    r0 = rings_in[0]

    for k in range(len(ws_foot_pts) - 1):
        c.swept_section(
            f"Inner ws_foot_{k}", [ws_foot_pts[k], ws_foot_pts[k + 1]], bow_prof, _inward_fn,
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"Canopy shadow ws_foot_{k}", [ws_foot_pts[k], ws_foot_pts[k + 1]], .0050, "frame", 2))

    # Armoured windscreen A-pillars & quarter mullions (NO center mullion blocking 0 deg / -2 deg sightlines!)
    for mi, (pf, ph) in enumerate((
        (ws_foot_pts[1], r0[1]),
        (ws_foot_pts[2], r0[2]),
        (ws_foot_pts[3], r0[3]),
        (ws_foot_pts[4], r0[4]),
    )):
        mid_p = _glass_pt_exact(tuple(0.5 * (Vector(pf) + Vector(ph))))
        c.swept_section(
            f"Inner ws_mullion_{mi}", [pf, mid_p, ph], bow_prof if mi in (1, 2) else rail_prof, _inward_fn,
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"Canopy shadow ws_mullion_{mi}", [pf, mid_p, ph], .0050, "frame", 2))

    # Transverse greenhouse arch bows
    for bi, (by, r_pts) in enumerate(zip(bow_ys, rings_in)):
        prof = bow_prof if bi in (0, 3) else rail_prof
        for ai in range(len(r_pts) - 1):
            mid_a = _glass_pt_exact(tuple(0.5 * (Vector(r_pts[ai]) + Vector(r_pts[ai + 1]))))
            seg = [r_pts[ai], mid_a, r_pts[ai + 1]]
            c.swept_section(
                f"Inner bow_{bi}_{ai}", seg, prof, _inward_fn,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            shadows.append(c.tube(f"Canopy shadow bow_{bi}_{ai}", seg, .0050, "frame", 2))

    # Longitudinal greenhouse stringers & side sill rails
    for li in range(6):
        for bi in range(len(rings_in) - 1):
            mid_l = _glass_pt_exact(tuple(0.5 * (Vector(rings_in[bi][li]) + Vector(rings_in[bi + 1][li]))))
            seg = [rings_in[bi][li], mid_l, rings_in[bi + 1][li]]
            c.swept_section(
                f"Inner long_{li}_{bi}", seg, rail_prof, _inward_fn,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            shadows.append(c.tube(f"Canopy shadow long_{li}_{bi}", seg, .0048, "frame", 2))

    # Watertight Canopy Sill Fairing Skirts & Rubber Weather Seals (Y = 1.65 back to 0.168)
    sill_ys = [1.650, 1.500, 1.340, 1.060, 0.780, 0.500, 0.220, 0.168]
    for side, side_tag in ((-1, "L"), (1, "R")):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            z_ledge = SILL_Z + 0.050 + 0.35 * max(0.0, sy - 1.48)
            ox_l = min(
                hull_outer_x(sy, min(SILL_Z, z_ledge), hull_bvh, skin_bvh),
                hull_outer_x(sy, min(SILL_Z, z_ledge - 0.018), hull_bvh, skin_bvh),
            )
            x_out = max(0.36, min(0.56, ox_l - 0.022))
            x_mid = x_out - 0.042
            z_sh = z_ledge - 0.026
            x_in = min(x_mid, max(0.34, hull_outer_x(sy, min(SILL_Z, z_sh), hull_bvh, skin_bvh) - 0.044))
            z_bot = z_ledge - 0.110
            x_drop = min(x_in, max(0.34, hull_outer_x(sy, z_bot, hull_bvh, skin_bvh) - 0.048))
            s_out.append(_clamp_inside_hull(side * x_out, sy, z_ledge, hull_bvh, skin_bvh, margin=0.020))
            s_mid.append(_clamp_inside_hull(side * x_mid, sy, z_ledge, hull_bvh, skin_bvh, margin=0.026))
            s_in.append(_clamp_inside_hull(side * x_in, sy, z_sh, hull_bvh, skin_bvh, margin=0.036))
            s_drop.append(_clamp_inside_hull(side * x_drop, sy, z_bot, hull_bvh, skin_bvh, margin=0.042))
        rows_s = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {side_tag}", rows_s, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys[1:]:
            zp = SILL_Z - 0.020 if sy > 0.80 else SILL_Z - 0.006
            ox_p = hull_outer_x(sy, zp, hull_bvh, skin_bvh)
            pad_pts.append(_clamp_inside_hull(side * min(0.54, ox_p - 0.052), sy, zp, hull_bvh, skin_bvh, margin=0.046))
        c.tube(f"Canopy sill seal rail {side_tag}", pad_pts, .0048, "rubber", 3)

    # Hidden Bomber Eye-Line Reference Quad (`ReflectorPane` — hidden at runtime in FighterCockpit.cs!)
    hit_g, _, _, _ = glass_bvh.ray_cast(Vector(PILOT_EYE), Vector((0.0, 1.0, 0.0)), 2.0)
    if hit_g is None:
        raise RuntimeError("Level 0-deg ray from PILOT_EYE missed exterior windscreen!")
    y_ws = float(hit_g.y)
    y_sight = min(1.400, y_ws - 0.080)
    sx, sz = PILOT_EYE[0], PILOT_EYE[2]
    rw, rh = 0.018, 0.018
    dy_g = rh * 0.7071
    dz_g = rh * 0.7071
    c.pane("ReflectorPane", [
        (sx - rw, y_sight - dy_g, sz - dz_g),
        (sx + rw, y_sight - dy_g, sz - dz_g),
        (sx + rw, y_sight + dy_g, sz + dz_g),
        (sx - rw, y_sight + dy_g, sz + dz_g),
    ])

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# 3. Matte-Black Crinkle VVS Metric Main Instrument Panel (Canted 14 deg)
# ---------------------------------------------------------------------------


def build_panel(c: Il4ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    ox_lo = min(0.420, hull_outer_x(panel_y_at(0.830), 0.830, hull_bvh, skin_bvh) - 0.056)
    ox_md = min(0.400, hull_outer_x(panel_y_at(1.020), 1.020, hull_bvh, skin_bvh) - 0.054)
    ox_hi = min(0.350, hull_outer_x(panel_y_at(1.205), 1.205, hull_bvh, skin_bvh) - 0.052)

    main_outline = [
        (-ox_lo, 0.830), (ox_lo, 0.830), (ox_md, 1.020),
        (ox_hi, 1.202), (0.190, 1.224), (-0.190, 1.224), (-ox_hi, 1.202), (-ox_md, 1.020),
    ]
    c.canted_plate("Main instrument board backing", main_outline, -0.002, 0.020, "frame", .0035)
    p_face = c.mesh("Main instrument board face", [panel_pt(x, z, 0.0) for x, z in main_outline],
                    [tuple(range(len(main_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    brow_xz = [
        (-ox_hi, 1.208), (-0.190, 1.232), (0.0, 1.234), (0.190, 1.232), (ox_hi, 1.208),
    ]
    brow_front = [panel_pt(x, z, 0.016) for x, z in brow_xz]
    brow_mid = [panel_pt(x, z + 0.004, 0.010) for x, z in brow_xz]
    brow_back = [panel_pt(x, z + 0.002, -0.024) for x, z in brow_xz]
    c.tube("Glare shield leather brow", brow_front, .0095, "leather", 4)
    c.skin("Glare shield visor hood", [brow_mid, brow_back], "black", thickness=0.005, smooth=True)

    for sx_s in (-0.340, -0.145, 0.145, 0.340):
        top_p = panel_pt(sx_s, 0.855, -0.016)
        c.rod("Panel support strut", top_p, (sx_s, top_p[1], FLOOR_Z + 0.010), .0100, "frame", 12)

    # 1. Shock-Mounted VVS Primary Blind-Flying 6-Pack (Port-Center)
    blind_outline = [
        (-0.224, 1.018), (0.036, 1.018), (0.038, 1.034), (0.038, 1.188),
        (0.018, 1.200), (-0.206, 1.200), (-0.224, 1.184),
    ]
    c.canted_plate("Blind-flying rubber gasket", blind_outline, 0.006, 0.007, "rubber", .002)
    c.canted_plate("Blind-flying sub-panel backing", blind_outline, BLIND_OFFSET_N - 0.002, 0.012, "subpanel", .0025)
    b_face = c.mesh("Blind-flying sub-panel face", [panel_pt(x, z, BLIND_OFFSET_N) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    n_dir = (0.0, -_CANT_COS, _CANT_SIN)
    for sx, sz in ((-0.214, 1.028), (-0.208, 1.188), (0.026, 1.188), (0.026, 1.028)):
        c.disk("Shock mount grommet", panel_pt(sx, sz, BLIND_OFFSET_N + 0.003), .0055, .007, "rubber", 14, axis=n_dir)
        c.screw(panel_pt(sx, sz, BLIND_OFFSET_N + 0.008), .0022, axis=n_dir)

    blind_dials = (
        ("Airspeed", -0.174, 1.152, 0.032, "needle", "frame"),
        ("Horizon", -0.092, 1.153, 0.034, "horizon", "frame"),
        ("Climb", -0.010, 1.152, 0.031, "needle", "frame"),
        ("Altitude", -0.174, 1.068, 0.032, None, "frame"),
        ("Direction", -0.092, 1.068, 0.033, "card", "frame"),
        ("TurnBank", -0.010, 1.068, 0.031, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, iz, ir, base_n_off=BLIND_OFFSET_N + 0.002, action=action, flange_mat=fmat)

    c.face_canted("Altimeter thousands inset", panel_pt(-0.174, 1.057, BLIND_OFFSET_N + 0.008), 0.0095, "AltitudeThousands")
    c.needle_canted("NeedleAltitudeThousands", panel_pt(-0.174, 1.057, BLIND_OFFSET_N + 0.0115), 0.0088, .0008)
    c.needle_canted("NeedleAltitude", panel_pt(-0.174, 1.068, BLIND_OFFSET_N + 0.0135), 0.027, .0013)
    c.disk("Altimeter center cap", panel_pt(-0.174, 1.068, BLIND_OFFSET_N + 0.0150), .0028, .002, "black", 14, axis=n_dir)
    c.live.append(c.disk("SlipBall", panel_pt(-0.010, 1.056, BLIND_OFFSET_N + 0.0155), .0030, .005, "ink", 18, axis=n_dir))

    # 2. Twin Tumansky M-88B 14-Cyl Radial Engine Matrix (Starboard)
    engine_row1 = (
        ("RpmLeft", 0.084, 1.156, 0.025, "needle", "frame"),
        ("RpmRight", 0.146, 1.156, 0.025, "needle", "frame"),
        ("BoostLeft", 0.210, 1.156, 0.025, "needle", "oxide"),
        ("BoostRight", 0.272, 1.156, 0.025, "needle", "oxide"),
    )
    engine_row2 = (
        ("CoolantLeft", 0.084, 1.088, 0.025, "needle", "frame"),
        ("CoolantRight", 0.146, 1.088, 0.025, "needle", "frame"),
        ("OilTempLeft", 0.210, 1.088, 0.025, "needle", "oxide"),
        ("OilTempRight", 0.272, 1.088, 0.025, "needle", "oxide"),
    )
    engine_row3 = (
        ("OilPressLeft", 0.084, 1.020, 0.023, None, "frame"),
        ("OilPressRight", 0.146, 1.020, 0.023, None, "frame"),
        ("FuelMain", 0.210, 1.020, 0.024, None, "frame"),
        ("Clock", 0.272, 1.020, 0.024, None, "frame"),
    )
    for row in (engine_row1, engine_row2, engine_row3):
        for name, ix, iz, ir, action, fmat in row:
            c.instrument(name, ix, iz, ir, base_n_off=0.002, action=action, flange_mat=fmat)

    # 3. Port Auxiliary Strip
    port_dials = (
        ("CowlFlapInd", -0.284, 1.150, 0.024, None, "oxide"),
        ("FlapInd", -0.284, 1.084, 0.024, None, "frame"),
        ("BrakePress", -0.284, 1.018, 0.023, None, "frame"),
        ("Suction", -0.284, 0.952, 0.022, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in port_dials:
        c.instrument(name, ix, iz, ir, base_n_off=0.002, action=action, flange_mat=fmat)

    # 4. Lower Undercarriage Lamps, 3-Axis Trim Pod, Oxygen, Voltmeter & Magnetos
    c.box("Undercarriage indicator box", panel_pt(-0.180, 0.948, 0.006), (.082, .016, .040),
          "frame", .003, rotation=(-PANEL_CANT_RAD, 0, 0))
    u_plq = panel_pt(-0.180, 0.958, 0.015)
    c.placard_front("Undercarriage", u_plq[0], u_plq[1], u_plq[2], 0.072, 0.016, tilt_deg=PANEL_CANT_DEG)
    for gx, gname, gmat in (
        (-0.204, "GearDownLeft", "green"),
        (-0.180, "GearUp", "red"),
        (-0.156, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", panel_pt(gx, 0.940, 0.014), .0060, .004, "steel", 16, axis=n_dir)
        c.live.append(c.disk(gname, panel_pt(gx, 0.940, 0.017), .0045, .005, gmat, 16, axis=n_dir))

    c.instrument("PitchTrim", -0.074, 0.948, 0.021, base_n_off=0.003, action="needle", flange_mat="frame")
    c.instrument("RollTrim", -0.012, 0.948, 0.021, base_n_off=0.003, action="needle", flange_mat="frame")
    c.instrument("YawTrim", 0.050, 0.948, 0.021, base_n_off=0.003, action="needle", flange_mat="frame")

    c.instrument("Oxygen", 0.140, 0.948, 0.023, base_n_off=0.002, action=None, flange_mat="oxygen_blue")
    c.instrument("VoltsAmps", 0.210, 0.948, 0.023, base_n_off=0.002, action=None, flange_mat="frame")

    c.box("Magneto switch plate", panel_pt(0.290, 0.938, 0.004), (.082, .012, .058),
          "black", .0025, rotation=(-PANEL_CANT_RAD, 0, 0))
    for k in range(2):
        mx = 0.270 + k * 0.036
        p0 = panel_pt(mx, 0.950, 0.010)
        p1 = panel_pt(mx, 0.956, 0.023)
        c.disk(f"Magneto nut {k}", p0, .0046, .005, "steel", 12, axis=n_dir)
        c.rod(f"Magneto toggle {k}", p0, p1, .0020, "alloy", 10)
        c.disk(f"Starter button {k}", panel_pt(mx, 0.924, 0.014), .0068, .008, "brass", 14, axis=n_dir)

    lim_p = panel_pt(-0.155, 0.872, 0.005)
    c.placard_front("Limits", lim_p[0], lim_p[1], lim_p[2], 0.178, 0.023, tilt_deg=PANEL_CANT_DEG)
    tr_p = panel_pt(0.025, 0.872, 0.005)
    c.placard_front("TrimPlq", tr_p[0], tr_p[1], tr_p[2], 0.090, 0.023, tilt_deg=PANEL_CANT_DEG)
    nc_p = panel_pt(0.165, 0.872, 0.005)
    c.placard_front("NavComms", nc_p[0], nc_p[1], nc_p[2], 0.098, 0.023, tilt_deg=PANEL_CANT_DEG)


# ---------------------------------------------------------------------------
# 4. Port Twin M-88B Engine Quadrant / Trim / Gear / Flap Console
#    & Starboard ESBR-3P Bomb-Release / Cowl-Shutter / Radio / Oxygen Console
# ---------------------------------------------------------------------------


def build_consoles(c: Il4ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    ox_p = min(hull_outer_x(1.08, 0.88, hull_bvh, skin_bvh) - 0.072, 0.480)
    ox_p_top = hull_outer_x(1.10, 1.02, hull_bvh, skin_bvh)
    qx = max(-ox_p + 0.064, -(ox_p_top - 0.082))
    qy = 1.080
    qz = 0.840
    c.box("Port console sidewall rail", (-ox_p, 0.920, 0.820), (.022, .840, .140), "frame", .004)
    c.box("Port quadrant wall bracket", (0.5 * (-ox_p + qx), qy, qz), (abs(qx + ox_p) + 0.020, .240, .090), "frame", .004)
    c.box("Port quadrant pedestal housing", (qx, qy, qz), (.115, .280, .130), "frame", .006)
    c.rod("Port quadrant floor stanchion", (qx, qy, FLOOR_Z + 0.010), (qx, qy, qz - 0.060), .012, "frame", 12)
    c.box("Quadrant top gate plate", (qx, qy + 0.025, qz + 0.068), (.106, .160, .012), "alloy", .002)
    for sx_s in (-0.036, -0.014, 0.008, 0.028, 0.044):
        c.box("Quadrant lever slot", (qx + sx_s, qy + 0.025, qz + 0.075), (.006, .112, .004), "black", .0008)
    c.placard_side("Quadrant", qx + 0.060, qy, qz - 0.010, .128, .029, side_x=1.0)

    piv_q = (qx, qy + 0.025, qz + 0.030)
    thr_before = len(c.group.objects)
    for idx_t, tx in enumerate((qx - 0.034, qx - 0.012), start=1):
        c.tube(f"Throttle lever {idx_t}", [
            (tx, qy + 0.025, qz + 0.048), (tx, qy + 0.040, qz + 0.125), (tx, qy + 0.034, qz + 0.154),
        ], .0042, "steel", 3)
        c.disk(f"Throttle cylindrical grip {idx_t}", (tx, qy + 0.034, qz + 0.158), .0090, .020, "black", 16, (1, 0, 0))
    c.animated_specs.append(("ThrottleLever", list(c.group.objects)[thr_before:], piv_q, None))

    prop_before = len(c.group.objects)
    for idx_p, px_l in enumerate((qx + 0.008, qx + 0.026), start=1):
        c.tube(f"Prop pitch lever {idx_p}", [
            (px_l, qy + 0.025, qz + 0.048), (px_l, qy + 0.012, qz + 0.118), (px_l, qy + 0.008, qz + 0.144),
        ], .0038, "alloy", 3)
        c.knob_sculpted(f"Prop pitch knob {idx_p}", px_l, qy + 0.006, qz + 0.150, .0085, .0085, .0102, "oxygen_blue")
    c.animated_specs.append(("PropLever", list(c.group.objects)[prop_before:], piv_q, None))

    mix_before = len(c.group.objects)
    for idx_m, mx in enumerate((qx + 0.040, qx + 0.050), start=1):
        c.rod(f"Mixture lever {idx_m}", (mx, qy + 0.025, qz + 0.048), (mx, qy - 0.006, qz + 0.118), .0034, "steel", 10)
        c.knob_sculpted(f"Mixture knob {idx_m}", mx, qy - 0.008, qz + 0.124, .0076, .0076, .0090, "red")
    c.animated_specs.append(("MixtureLever", list(c.group.objects)[mix_before:], piv_q, None))

    ew_x, ew_y, ew_z = qx + 0.068, qy - 0.110, qz - 0.015
    c.disk("Elevator trim hub", (ew_x - 0.014, ew_y, ew_z), .014, .024, "steel", 16, (1, 0, 0))
    ew_b = len(c.group.objects)
    ew_pts = [(ew_x, ew_y + 0.062 * math.cos(math.tau * i / 32),
               ew_z + 0.062 * math.sin(math.tau * i / 32)) for i in range(33)]
    c.tube("Elevator trim wheel", ew_pts, .0076, "black", 3)
    for idx in (0, 8, 16, 24):
        c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z), ew_pts[idx], .0042, "steel", 10)
    c.animated_specs.append(("ElevatorTrimWheel", list(c.group.objects)[ew_b:], (ew_x, ew_y, ew_z), None))

    rw_x, rw_y, rw_z = qx + 0.010, qy - 0.180, qz + 0.066
    c.box("Aft trim box", (qx, qy - 0.180, qz), (.105, .160, .118), "frame", .005)
    c.disk("Rudder trim hub", (rw_x, rw_y, rw_z - 0.010), .010, .018, "brass", 16, (0, 0, 1))
    rw_b = len(c.group.objects)
    rw_pts = [(rw_x + 0.032 * math.cos(math.tau * i / 24),
               rw_y + 0.032 * math.sin(math.tau * i / 24), rw_z) for i in range(25)]
    c.tube("Rudder trim wheel", rw_pts, .0054, "black", 3)
    for idx in (0, 8, 16):
        c.rod("Rudder trim spoke", (rw_x, rw_y, rw_z), rw_pts[idx], .0034, "steel", 10)
    c.animated_specs.append(("RudderTrimWheel", list(c.group.objects)[rw_b:], (rw_x, rw_y, rw_z), None))

    for sx_h, n_name, hcol, sy_tip in (
        (qx - 0.026, "GearLever", "red", qy - 0.072),
        (qx + 0.016, "FlapLever", "yellow", qy - 0.098),
    ):
        c.box(f"{n_name} gate slot", (sx_h, qy - 0.085, qz + 0.065), (.014, .068, .008), "black", .001)
        h_before = len(c.group.objects)
        c.rod(f"{n_name} shaft", (sx_h, qy - 0.085, qz + 0.056), (sx_h, sy_tip, qz + 0.128), .0044, "steel", 12)
        c.knob_sculpted(f"{n_name} knob", sx_h, sy_tip, qz + 0.134, .0100, .0100, .0100, hcol)
        c.animated_specs.append((n_name, list(c.group.objects)[h_before:], (sx_h, qy - 0.085, qz + 0.056), None))

    # Starboard Sidewall Console
    ox_s = min(hull_outer_x(1.08, 0.88, hull_bvh, skin_bvh) - 0.072, 0.480)
    c.box("Starboard sidewall console rail", (ox_s, 0.920, 0.820), (.022, .840, .140), "frame", .004)
    for by, bh, bname, m_box in (
        (1.180, .105, "ESBR-3P bomb release box", "black"),
        (0.980, .096, "M-88B cowl shutter & fuel box", "frame"),
        (0.780, .102, "RSB-3bis radio control box", "black"),
        (0.580, .096, "KP-12 oxygen regulator", "oxygen_blue"),
    ):
        c.box(bname, (ox_s - 0.036, by, 0.825), (.058, .155, bh), m_box, .005)
        c.disk(f"{bname} knob", (ox_s - 0.068, by, 0.830), .013, .010, "steel", 14, (1, 0, 0))
    c.rod("Bomb salvo lever", (ox_s - 0.048, 1.190, 0.878), (ox_s - 0.062, 1.190, 0.932), .0048, "red", 10)
    c.rod("Bomb salvo T-bar", (ox_s - 0.062, 1.166, 0.932), (ox_s - 0.062, 1.214, 0.932), .0062, "red", 10)
    c.placard_side("BombRelease", ox_s - 0.068, 1.180, 0.755, .118, .033, side_x=-1.0)
    c.placard_side("CowlShutters", ox_s - 0.068, 0.980, 0.755, .128, .030, side_x=-1.0)
    c.placard_side("Radio", ox_s - 0.068, 0.780, 0.755, .118, .033, side_x=-1.0)
    c.placard_side("OxygenPlq", ox_s - 0.068, 0.580, 0.755, .115, .032, side_x=-1.0)
    c.placard_side("FuelCocks", ox_s - 0.068, 0.980, 0.896, .120, .031, side_x=-1.0)

    c.tube("Pilot corrugated oxygen hose", [
        (ox_s - 0.032, 0.580, 0.875),
        (ox_s - 0.030, 0.480, 0.892),
        (ox_s - 0.028, 0.380, 0.880),
    ], .0082, "rubber", 4)


# ---------------------------------------------------------------------------
# 5. Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Il4ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]
    rings = []
    for yf in (0.22, 0.56, 0.92, 1.28, 1.62):
        ox_hi = min(0.56, hull_outer_x(yf, SILL_Z - 0.01, hull_bvh, skin_bvh) - 0.046)
        ox_lo = min(0.56, hull_outer_x(yf, FLOOR_Z + 0.03, hull_bvh, skin_bvh) - 0.046)
        rings.append([
            (ox_hi, yf, SILL_Z - 0.01), (ox_lo, yf, FLOOR_Z + 0.03),
            (-ox_lo, yf, FLOOR_Z + 0.03), (-ox_hi, yf, SILL_Z - 0.01),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.canted_plate("CabinShadowPanel", [
        (-0.38, 0.83), (0.38, 0.83), (0.34, 1.20), (0.19, 1.22), (-0.19, 1.22), (-0.34, 1.20),
    ], -0.010, 0.010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.50, 0.98), (-0.50, FLOOR_Z), (0.50, FLOOR_Z), (0.50, 0.98),
        (0.32, 1.44), (-0.32, 1.44),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="il4_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "il4_cockpit_atlas.png")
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
            for key in ("crinkle", "a14", "frame", "primer", "alloy", "leather", "rubber")
        }

        c = Il4ShowcaseCockpit(atlas_path, surface_maps)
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
        generate_il4_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/il4/model/il4_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/il4/model/il4_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
