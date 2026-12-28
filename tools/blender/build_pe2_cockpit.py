"""Build the showcase Petlyakov Pe-2FT (125th Guards BAP, White "24", 1944;
2× Klimov VK-105PF liquid-cooled V-12 engines) hero 3D dive-bomber cockpit.

Fitted directly to `pe2_lod0.glb` exterior BVHs (`FuselageFront`, `FuselageCenter`,
`FuselageRear`, `Canopy`, `CanopyHoodGlass`) so the authentic VVS pilot station —
A-14 steel-grey interior sidewalls with structural frames & hydraulic conduits,
armoured steel pilot bucket seat on tubular frame with brown leather pads & 4-point
webbing harness, center floor-mounted Pe-2 dive-bomber spectacle control yoke
(`ControlColumn`), VVS cast-alloy rudder pedals (`RudderPedalLeft`/`RudderPedalRight`),
matte-black crinkle VVS metric instrument panel canted 14 deg toward the pilot eye
(US-750 km/h ASI, AGP-2 artificial horizon, VR-30 ±30 m/s variometer, VD-12 metric
altimeter, GPK-48 gyrocompass, P-1 turn-and-slip, twin VK-105PF engine matrix:
TE-45 0–3500 RPM, MV-12 300–1200 mmHg manifold pressure, 0–120 °C coolant & oil
temp, 3-axis trim pod, undercarriage lamps, ESBR-3P electric bomb-release panel),
PBP-1 reflector gunsight / dive sight aligned on the level 0 deg boreline cleanly
aft of the armoured windscreen (`ArmourPane`, `QuarterPanes`, `HoodPane`, `Inner *`),
and port twin-VK-105PF throttle/prop/mixture/trim/gear/flap quadrant — seals cleanly
with zero exterior skin penetration and zero floating parts while preserving every
live node and material contract expected by `FighterCockpit.cs` (`Fit.VvsTwin`).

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
# Authoritative Petlyakov Pe-2FT Pilot Cockpit Coordinates (Blender Frame)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG.
# Exterior pilot canopy (`Canopy` + `CanopyHoodGlass` world space):
#   X in [-0.410, +0.410], Y in [+0.944, +2.985], Z in [+0.600, +1.244].
#   Roof above (0.000, 2.080): Z = 1.244 m (199 mm headroom above Z = 1.045).
#   Fuselage half-width at Y=1.9..2.8: X(z=0.30) = 0.64..0.53, X(z=0.55) = 0.56..0.46.
# ---------------------------------------------------------------------------

PILOT_X = 0.000
PILOT_EYE = (0.000, 2.080, 1.045)  # Godot: (0.000, +1.045, -2.080)
FLOOR_Z = 0.220
SILL_Z = 0.625
PANEL_Y = 2.585
PANEL_Z_REF = 0.720
PANEL_CANT_DEG = 14.0
PANEL_CANT_RAD = math.radians(PANEL_CANT_DEG)
BLIND_OFFSET_N = 0.012
FWD_FIREWALL_Y = 2.910
AFT_BULKHEAD_Y = 1.480

# ---------------------------------------------------------------------------
# 2048x2048 Showcase VVS Twin Klimov VK-105PF Dial & Placard Atlas (7x7)
# Calibrated 1:1 to FighterCockpit.cs (`PistonTwinMovingNodes` / `Fit.VvsTwin`):
#   - ASI (US-750): SpeedMarks 100-750 km/h (SpeedAngles -144..+150, Vne 640 km/h)
#   - Climb (VR-30): ClimbMarks -30..+30 m/s (ClimbAngles -139..+139)
#   - Altimeter (VD-12): Metres x100 / km
#   - Port & Stbd VK-105PF RPM (TE-45): 0-3500 RPM (-135..+135 deg)
#   - Port & Stbd VK-105PF Manifold Pressure (MV-12): 300-1200 mmHg (-135..+135 deg)
#   - Port & Stbd VK-105PF Coolant Temp (TV-1): 0-120 C (-135..+135 deg)
#   - Port & Stbd VK-105PF Oil Temp (TM-1): 0-120 C (-135..+135 deg)
#   - 3-Axis Trim: -65..+65 deg
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "pe2"
ART_PX = 512

VVS_SPEED_MARKS = (100, 150, 200, 300, 400, 500, 600, 700, 750)
VVS_SPEED_ANGLES = (-144, -132, -110, -60, -8, 44, 94, 132, 150)
VVS_CLIMB_MARKS = ("30", "20", "10", "5", "0", "5", "10", "20", "30")
VVS_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

PE2_DIALS: dict[str, tuple] = {
    "Airspeed": ("SKOROST", "km/h", VVS_SPEED_MARKS, VVS_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("VARIOMETR", "m/s", VVS_CLIMB_MARKS, VVS_CLIMB_ANGLES, 2),
    "Altitude": ("VYSOTA", "m x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("GIROKOMPAS", "GPK-48", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("POVOROT", "P-1", (), (), 1),
    # Twin Klimov VK-105PF Tachometers (0-3500 RPM, -135..+135 deg)
    "RpmLeft": ("OBOROTY L", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "RpmRight": ("OBOROTY R", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
                 tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    # Twin VK-105PF Manifold Pressure MV-12 (300-1200 mmHg, -135..+135 deg)
    "BoostLeft": ("NADDUV L", "mmHg x100", (3, 4.5, 6, 7.5, 9, 10.5, 12),
                  tuple(-135 + 270 * i / 6 for i in range(7)), 3),
    "BoostRight": ("NADDUV R", "mmHg x100", (3, 4.5, 6, 7.5, 9, 10.5, 12),
                   tuple(-135 + 270 * i / 6 for i in range(7)), 3),
    # Twin VK-105PF Liquid Coolant Temp (0-120 C, -135..+135 deg)
    "CoolantLeft": ("VODA L", "°C", (0, 20, 40, 60, 80, 100, 120),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "CoolantRight": ("VODA R", "°C", (0, 20, 40, 60, 80, 100, 120),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    # Twin VK-105PF Oil Temp (0-120 C, -135..+135 deg)
    "OilTempLeft": ("MASLO L", "°C", (0, 20, 40, 60, 80, 100, 120),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTempRight": ("MASLO R", "°C", (0, 20, 40, 60, 80, 100, 120),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    # 3-Axis Trim Position Indicators (-65..+65 deg)
    "PitchTrim": ("TRIM ELEV", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("TRIM AIL", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("TRIM RUD", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    # VVS Systems: Oil Pressure, Fuel, Dive Brakes, Flaps, Brake Air, Oxygen, Clock, 24V Bus, Suction
    "OilPressLeft": ("DAVL MASL L", "kg/cm²", (0, 3, 6, 9, 12), (-135, -67.5, 0, 67.5, 135), 3),
    "OilPressRight": ("DAVL MASL R", "kg/cm²", (0, 3, 6, 9, 12), (-135, -67.5, 0, 67.5, 135), 3),
    "FuelMain": ("BENZIN", "L x100", (0, 3, 6, 9, 12, 15),
                 tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "DiveBrakesInd": ("TORMOZ PIK", "DEG", (0, 30, 60, 90), (-135, -45, 45, 135), 3),
    "FlapInd": ("SHCHITKI", "DEG", (0, 15, 30, 45), (-135, -45, 45, 135), 3),
    "BrakePress": ("VOZDUKH", "atm", (0, 15, 30, 45, 60), (-135, -67.5, 0, 67.5, 135), 3),
    "Oxygen": ("KISLOROD", "atm", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "Clock": ("AChS-1", "TIME", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "VoltsAmps": ("24V BORT", "VOLTS", (0, 6, 12, 18, 24, 30),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "Suction": ("VAKUUM", "mmHg", (0, 40, 80, 120), (-135, -45, 45, 135), 4),
}

# Klimov VK-105PF limits: cruise 2550 RPM, max takeoff/combat 2700 RPM;
# manifold pressure 850-950 mmHg cruise, 1050 mmHg combat; coolant 70-100 C green, 100-110 amber, >110 red.
_RPM_ARCS = [(48, 69, (58, 152, 68)), (69, 86, (218, 172, 42)), (86, 135, (202, 46, 36))]
_BOOST_ARCS = [(15, 60, (58, 152, 68)), (60, 90, (218, 172, 42)), (90, 135, (202, 46, 36))]
_COOL_ARCS = [(22, 90, (58, 152, 68)), (90, 112, (218, 172, 42)), (112, 135, (202, 46, 36))]
_OIL_ARCS = [(-22, 68, (58, 152, 68)), (68, 95, (218, 172, 42)), (95, 135, (202, 46, 36))]

PE2_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(-110, 44, (58, 152, 68)), (44, 112, (218, 172, 42)), (112, 150, (202, 46, 36))],
    "RpmLeft": _RPM_ARCS, "RpmRight": _RPM_ARCS,
    "BoostLeft": _BOOST_ARCS, "BoostRight": _BOOST_ARCS,
    "CoolantLeft": _COOL_ARCS, "CoolantRight": _COOL_ARCS,
    "OilTempLeft": _OIL_ARCS, "OilTempRight": _OIL_ARCS,
    "OilPressLeft": [(-135, -80, (202, 46, 36)), (-22, 68, (58, 152, 68))],
    "OilPressRight": [(-135, -80, (202, 46, 36)), (-22, 68, (58, 152, 68))],
    "FuelMain": [(-135, -96, (202, 46, 36))],
    "DiveBrakesInd": [(-135, -45, (58, 152, 68)), (-45, 135, (218, 172, 42))],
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
    "CoolantLeft": "TV-1", "CoolantRight": "TV-1",
    "OilTempLeft": "TM-1", "OilTempRight": "TM-1",
    "OilPressLeft": "EM-12", "OilPressRight": "EM-12",
    "FuelMain": "BE-15",
    "Oxygen": "KP-12",
    "VoltsAmps": "VA-240",
}

PE2_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ('PETLYAKOV Pe-2FT · 125th GUARDS BAP "24"', "2× KLIMOV VK-105PF · VNE 640 KM/H · MAX 1,000 KG", 7.80, "dark"),
    "Quadrant": ("VK-105PF · VISh-61B QUADRANT", "GAZ  ·  SHAG VINTA  ·  KORREKTOR", 4.40, "dark"),
    "Undercarriage": ("SHASSI / UNDERCARRIAGE", "LEVO  ·  UBRANO  ·  PRAVO", 4.50, "dark"),
    "BombRelease": ("ESBR-3P BOMB RELEASE", "SALVO  ·  SERIES  ·  BAY DOORS", 3.60, "red"),
    "Radio": ("RSI-4 / RPK-10 RADIO", "PILOT  ·  NAVIGATOR  ·  GUNNER", 3.60, "dark"),
    "DiveBrakes": ("DIVE BRAKES / TORMOZ", "MAX DIVE 640 KM/H · PULLOUT 4.5G", 4.20, "yellow"),
    "FuelCocks": ("FUEL & MAGNETOS L / R", "0 · M1 · M2 · M1+2 · CROSSFEED", 3.80, "dark"),
    "SightPlq": ("PBP-1B REFLECTOR SIGHT", "UB 12.7 mm  ·  ShKAS 7.62 mm", 4.20, "dark"),
    "TrimPlq": ("TRIMMERY / 3-AXIS TRIM", "ELEV  ·  AIL  ·  RUDDER", 3.80, "dark"),
    "OxygenPlq": ("KP-12 OXYGEN SYSTEM", "OPEN ABOVE 4,000 M", 3.60, "blue"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(PE2_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(PE2_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_pe2_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 showcase VVS Pe-2FT 2× VK-105PF metric dial & placard atlas."""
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

    for idx, (name, spec) in enumerate(PE2_DIALS.items()):
        rng = random.Random(idx * 373 + 125)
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

        for a0, a1, col in PE2_ARCS.get(name, ()):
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

        elif name in {"OilPressLeft", "OilPressRight", "FuelMain", "DiveBrakesInd",
                      "FlapInd", "BrakePress", "Oxygen", "VoltsAmps", "Suction"}:
            ang_park = {
                "OilPressLeft": 22.0, "OilPressRight": 26.0, "FuelMain": 84.0,
                "DiveBrakesInd": -130.0, "FlapInd": -130.0, "BrakePress": 34.0,
                "Oxygen": 70.0, "VoltsAmps": 68.0, "Suction": -6.0,
            }[name]
            px1, py1 = dial_pt(ang_park, 174)
            px0, py0 = dial_pt(ang_park + 180, 36)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 36, 38), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    for name, (l1, l2, aspect, style) in PE2_PLACARDS.items():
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
    """Synthesize 7 seamless 512x512 procedural VVS Pe-2FT PBR material sets:
    matte black crinkle instrument panel, VVS A-14 steel-grey cabin enamel,
    dark anti-glare greenhouse framing, olive-grey primed floor deck, brushed
    duralumin alloy, dark brown pebbled leather, and ribbed vulcanized rubber."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19440125)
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

    # 1. Matte Black Crinkle Enamel Instrument Panel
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

    # 2. Authentic VVS A-14 Steel-Grey Interior Enamel (sidewalls, bulkheads, seat shell)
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

    # 3. Dark Anti-Glare Greenhouse Framing & Upper Structure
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

    # 4. ALG-5 Olive-Grey Primed Duralumin Floor Deck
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

    # 5. Brushed Duralumin Alloy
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

    # 6. Dark Brown Pebbled Leather (seat cushions, headrest, glare crash brow)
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

    # 7. Ribbed Vulcanized Dark Rubber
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
# Exterior LOD0 BVH Extraction & Exact Pe-2 Greenhouse Conformity
# ---------------------------------------------------------------------------


def _extract_pilot_canopy(canopy_objs: list[bpy.types.Object]) -> dict:
    """Extract unified pilot greenhouse glazing vertices/faces from Canopy + CanopyHoodGlass (world space)."""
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
        raise RuntimeError("No Pe-2 pilot canopy faces extracted!")
    return {"verts": verts, "faces": faces}


def _compute_inward_inset(verts: list[Vector], faces: list[tuple[int, ...]], offset_m: float = 0.0045) -> list[Vector]:
    """Inset pilot canopy glazing smoothly inward along vertex normals toward cabin centerline."""
    v_nrm = [Vector((0.0, 0.0, 0.0)) for _ in verts]
    for f in faces:
        p0, p1, p2 = verts[f[0]], verts[f[1]], verts[f[2]]
        fn = (p1 - p0).cross(p2 - p0)
        if fn.length > 1e-8:
            fn.normalize()
            ctr = sum((verts[i] for i in f), Vector((0, 0, 0))) / len(f)
            if fn.dot(Vector((ctr.x, (ctr.y - 2.05) * 0.4, ctr.z - 0.58))) < 0.0:
                fn = -fn
            for i in f:
                v_nrm[i] += fn
    out = []
    for v, n in zip(verts, v_nrm):
        if n.length > 1e-6:
            n = n.normalized()
        else:
            n = (v - Vector((0.0, min(2.85, max(1.15, v.y)), 0.58))).normalized()
        out.append(v - n * offset_m)
    return out


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import pe2_lod0.glb to extract fuselage + canopy BVHs and watertight pilot canopy."""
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
    """Measure exact outermost safe interior half-width inside Pe-2 hull at (y, z)."""
    y_q = max(1.30, min(2.96, y))
    res = 0.56
    hit2, _, _, _ = hull_bvh.ray_cast(Vector((1.20, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.18)
    if hit2 is not None and 0.05 < abs(hit2.x) < 0.90:
        res = abs(hit2.x)
    else:
        hit, _, _, _ = hull_bvh.ray_cast(Vector((0.01, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.20)
        if hit is not None and 0.05 < abs(hit.x) < 0.90:
            res = abs(hit.x)
    if skin_bvh is not None and z < 0.68:
        hs, _, _, _ = skin_bvh.ray_cast(Vector((1.20, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.18)
        if hs is not None and 0.05 < abs(hs.x) < 0.90:
            res = min(res, abs(hs.x))
    return res


def hull_top_z(x: float, y: float, hull_bvh: BVHTree, skin_bvh: BVHTree | None = None) -> float:
    """Measure exact exterior canopy/fuselage roof Z at (x, y)."""
    y_q = max(1.30, min(2.96, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 2.20)), Vector((0.0, 0.0, -1.0)), 2.50)
    if hit is not None and hit.z > 0.25:
        return float(hit.z)
    return 1.20


def _clamp_inside_hull(
    x: float,
    y: float,
    z: float,
    hull_bvh: BVHTree,
    skin_bvh: BVHTree | None = None,
    margin: float = 0.028,
) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = hull_outer_x(y, z, hull_bvh, skin_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    tz = hull_top_z(x, y, hull_bvh, skin_bvh)
    if z > tz - margin:
        z = tz - margin
    return (x, y, z)


_CANT_COS = math.cos(PANEL_CANT_RAD)
_CANT_SIN = math.sin(PANEL_CANT_RAD)


def panel_y_at(z: float, normal_off: float = 0.0) -> float:
    return PANEL_Y + (z - PANEL_Z_REF) * math.tan(PANEL_CANT_RAD) - normal_off * _CANT_COS


def panel_pt(x: float, z: float, normal_off: float = 0.0) -> tuple[float, float, float]:
    y0 = PANEL_Y + (z - PANEL_Z_REF) * math.tan(PANEL_CANT_RAD)
    return (x, y0 - normal_off * _CANT_COS, z + normal_off * _CANT_SIN)


# ---------------------------------------------------------------------------
# Showcase Petlyakov Pe-2FT Cockpit Builder Context
# ---------------------------------------------------------------------------


class Pe2ShowcaseCockpit:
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

        panel_mat = image_material("Pe2PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("Pe2BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        subpanel_mat = image_material("Pe2SubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        a14_mat = image_material("Pe2A14SteelGreyTub", a14_alb, a14_nrm, uv_scale=2.6, orm_path=a14_orm)
        frame_mat = image_material("Pe2GreenhouseFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        primer_mat = image_material("Pe2FloorPrimer", primer_alb, primer_nrm, uv_scale=2.8, orm_path=primer_orm)
        alloy_mat = image_material("Pe2Duralumin", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm)
        leather_mat = image_material("Pe2Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("Pe2Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "subpanel": subpanel_mat,
            "paint": a14_mat,
            "frame": frame_mat,
            "flange": material("Pe2FrameFlange", (.048, .054, .058), .44, .26),
            "primer": primer_mat,
            "alloy": alloy_mat,
            "steel": material("Pe2GunmetalSteel", (.24, .25, .26), .34, .82),
            "armour_steel": material("Pe2ArmourSteel", (.14, .16, .18), .48, .66),
            "fastener": material("Pe2Fasteners", (.36, .37, .38), .36, .74),
            "black": material("Pe2Bakelite", (.020, .021, .022), .36, .03),
            "doorway": material("Pe2FuselageDark", (.012, .013, .014), .88, .02),
            "brass": material("Pe2Brass", (.48, .32, .088), .34, .84),
            "copper": material("Pe2Copper", (.46, .20, .092), .38, .80),
            "oxide": material("Pe2OxideFlange", (.160, .066, .044), .54, .20),
            "red": material("Pe2Red", (.40, .042, .030), .44, .05),
            "yellow": material("Pe2Yellow", (.52, .38, .070), .48, .02),
            "green": material("Pe2GreenLamp", (.065, .210, .080), .32, .04),
            "oxygen_blue": material("Pe2OxygenBlue", (.048, .082, .122), .44, .20),
            "leather": leather_mat,
            "webbing": material("Pe2Webbing", (.34, .31, .22), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("Pe2Needle", (.88, .92, .72), .48, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Pe2DialAtlas", atlas_path, roughness=.64, metallic=.04),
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
        spec = PE2_PLACARDS.get(slot_key)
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
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Pe2DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "Pe2DialAtlas") -> None:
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
        print(f"Petlyakov Pe-2FT cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# 1. Cabin Tub, VVS A-14 Steel-Grey Ribs & Stringers, Aft Navigator Bulkhead,
#    Armoured Pilot Seat, Pe-2 Spectacle Control Column & VVS Rudder Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: Pe2ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # 1. Watertight VVS A-14 Steel-Grey cockpit tub shell (Y = 1.48..2.91)
    ys = [AFT_BULKHEAD_Y + i * (FWD_FIREWALL_Y - AFT_BULKHEAD_Y) / 22 for i in range(23)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        z_hi = SILL_Z if y < 2.66 else max(0.585, SILL_Z - (y - 2.66) * 0.16)
        z_levels = [FLOOR_Z - 0.012, FLOOR_Z + 0.075, 0.380, 0.490, z_hi]
        inset = 0.036
        pts = [(0.0, y, FLOOR_Z - 0.016)]
        for z in z_levels:
            ox = min(
                hull_outer_x(y, z, hull_bvh, skin_bvh),
                hull_outer_x(y, min(SILL_Z, z + 0.020), hull_bvh, skin_bvh),
            )
            x_lim = max(0.32, min(0.60, ox - inset))
            pts.append(_clamp_inside_hull(x_lim, y, z, hull_bvh, skin_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Pe-2 cockpit tub shell", rings, "paint", thickness=0.006, smooth=False)

    # 2. Forward Glazed-Nose Crawlway Bulkhead (Y = 2.89)
    fwd_y = FWD_FIREWALL_Y - 0.020
    z_f2 = min(0.715, hull_top_z(0.0, fwd_y, hull_bvh, skin_bvh) - 0.045)
    ox_f0 = hull_outer_x(fwd_y, FLOOR_Z, hull_bvh, skin_bvh) - 0.044
    ox_f1 = hull_outer_x(fwd_y, 0.480, hull_bvh, skin_bvh) - 0.044
    ox_f2 = hull_outer_x(fwd_y, z_f2, hull_bvh, skin_bvh) - 0.048
    c.plate("Forward nose bulkhead", [
        (-ox_f0, FLOOR_Z - 0.010), (ox_f0, FLOOR_Z - 0.010),
        (ox_f1, 0.480), (ox_f2, z_f2),
        (-ox_f2, z_f2), (-ox_f1, 0.480),
    ], fwd_y, .016, "primer", .003)
    c.box("Nose bomb-aimer crawlway frame", (0.0, fwd_y - 0.008, FLOOR_Z + 0.145), (.260, .020, .250), "frame", .004)
    c.box("Nose crawlway dark recess", (0.0, fwd_y - 0.014, FLOOR_Z + 0.145), (.210, .014, .210), "doorway", .002)

    # 3. Aft Navigator / FT Turret Partition Bulkhead (Y = AFT_BULKHEAD_Y = 1.48)
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.010, 0.38, 0.56, 0.72, 0.90, 1.08, 1.18)
    aft_sb = []
    for z in aft_zs:
        ox = hull_outer_x(y_aft, z, hull_bvh, skin_bvh) - 0.042
        tz_c = hull_top_z(max(0.10, ox * 0.45), y_aft, hull_bvh, skin_bvh) - 0.036
        if z <= tz_c:
            aft_sb.append((max(0.14, ox), z))
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft navigator partition bulkhead", lip_aft, y_aft, .022, "paint", .004)
    c.box("Aft bulkhead navigator pass-through frame", (0.0, y_aft + .024, 0.680), (.300, .020, .640), "frame", .004)
    c.box("Aft bulkhead dark recess", (0.0, y_aft + .032, 0.680), (.245, .010, .580), "doorway", .002)

    # 4. Forward Matte-Black Anti-Glare Coaming Deck (Y = 2.60..2.982, cleanly under windscreen!)
    # Extends to the windscreen foot rim and closes outboard under-coaming side cheeks down to the tub sill
    # so zero baseline or extended forward/up rays escape beneath the deck (0.0/0.0 deg2 see-through).
    cowl_ys = [2.600, 2.680, 2.760, 2.835, 2.905, 2.948, 2.982]
    cowl_rings = []
    n_cx = 13
    for cy in cowl_ys:
        t = min(1.0, (cy - 2.600) / (2.905 - 2.600))
        t_tip = max(0.0, (cy - 2.905) / (2.982 - 2.905))
        margin = 0.008 if cy > 2.905 else 0.036
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            z_brow = 0.892 - 0.042 * (u * u)
            z_foot = 0.730 - 0.050 * (u * u)
            z_target = z_brow * (1.0 - t) + z_foot * t + 0.040 * t_tip * (1.0 - 0.3 * u * u)
            hit_x, _, _, _ = hull_bvh.ray_cast(Vector((1.20, cy, min(z_target, 0.74))), Vector((-1.0, 0.0, 0.0)), 1.18)
            ox_raw = abs(hit_x.x) if (hit_x is not None and 0.05 < abs(hit_x.x) < 0.90) else hull_outer_x(cy, min(z_target, 0.72), hull_bvh, skin_bvh)
            if skin_bvh is not None and z_target < 0.68:
                hs, _, _, _ = skin_bvh.ray_cast(Vector((1.20, cy, z_target)), Vector((-1.0, 0.0, 0.0)), 1.18)
                if hs is not None and 0.05 < abs(hs.x) < 0.90:
                    ox_raw = min(ox_raw, abs(hs.x))
            ox_c = max(0.14, ox_raw - (0.012 if cy > 2.905 else 0.048))
            x = u * min(0.340 if t < 0.5 else (0.315 * (1.0 - 0.25 * t_tip)), ox_c)
            hit_z, _, _, _ = hull_bvh.ray_cast(Vector((x, cy, 2.20)), Vector((0.0, 0.0, -1.0)), 2.50)
            tz = float(hit_z.z) if (hit_z is not None and hit_z.z > 0.25) else hull_top_z(x, cy, hull_bvh, skin_bvh)
            z_p = min(z_target, tz - (0.005 if cy > 2.905 else 0.028))
            if abs(x) > ox_raw - margin:
                x = math.copysign(max(0.0, ox_raw - margin), x)
            row.append((x, cy, z_p))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)

    # Closed matte-black side cheeks flush under the outboard edges of Forward anti-glare coaming (Y = 2.58..2.905)
    # with zero lateral overhang outside the cheek (0.0/0.0 deg2 see-through) and >= 40 mm inside skin.
    for side, sfx in ((-1, "L"), (1, "R")):
        idx_e = 0 if side < 0 else -1
        top_edge = [cowl_rings[k][idx_e] for k in range(5)]
        p_rear0 = top_edge[0]
        rear_y_top = min(p_rear0[1], panel_y_at(p_rear0[2]) - 0.006)
        rear_y_bot = min(p_rear0[1], panel_y_at(SILL_Z - 0.020) - 0.006)
        cheek_top = [(p_rear0[0], rear_y_top, p_rear0[2])] + top_edge
        cheek_bot = []
        for idx_c, (px, py, _pz) in enumerate(cheek_top):
            by = rear_y_bot if idx_c == 0 else py
            bz = SILL_Z - 0.022 if by < 2.66 else max(0.575, SILL_Z - 0.022 - (by - 2.66) * 0.16)
            cheek_bot.append((px, by, bz))
        rows_c = [cheek_top, cheek_bot] if side > 0 else [cheek_bot, cheek_top]
        c.skin(f"Forward coaming side cheek {sfx}", rows_c, "black", thickness=0.006, smooth=False)
    # Front drop apron from cowl_rings[-2] (Y = 2.948, safely aft of windscreen tip) down to Forward nose bulkhead
    fwd_lip_top = [(p[0] * 0.98, p[1] - 0.004, p[2] - 0.002) for p in cowl_rings[-2]]
    fwd_lip_bot = [(p[0] * 0.94, min(p[1], fwd_y + 0.004), min(p[2] - 0.02, z_f2 - 0.030)) for p in fwd_lip_top]
    c.skin("Forward coaming nose apron", [fwd_lip_bot, fwd_lip_top], "black", thickness=0.006, smooth=False)

    # 5. Structural A-14 Sidewall Frames, Longerons & Color-Coded Hydraulic/Oxygen Conduits
    for side in (-1, 1):
        for z_str in (0.585, 0.440, 0.305):
            str_pts = []
            for yf in (1.50, 1.85, 2.20, 2.55, 2.86):
                ox = min(
                    hull_outer_x(yf, z_str, hull_bvh, skin_bvh),
                    hull_outer_x(yf, min(0.60, z_str + 0.020), hull_bvh, skin_bvh),
                )
                str_pts.append(_clamp_inside_hull(side * (ox - 0.044), yf, z_str, hull_bvh, skin_bvh, margin=0.040))
            c.tube(f"Sidewall longeron {side}_{z_str:.2f}", str_pts, .0065, "frame", 3)

        for yf in (1.66, 2.02, 2.38, 2.72):
            rib_pts = []
            for zr in (FLOOR_Z + 0.02, 0.34, 0.48, 0.60):
                ox = hull_outer_x(yf, zr, hull_bvh, skin_bvh)
                rib_pts.append(_clamp_inside_hull(side * (ox - 0.046), yf, zr, hull_bvh, skin_bvh, margin=0.042))
            c.tube(f"Sidewall fuselage rib {side}_{yf:.2f}", rib_pts, .0062, "alloy", 3)

        for j, mkey in enumerate(("rubber", "copper", "oxygen_blue" if side > 0 else "yellow")):
            pts = []
            zc = 0.285 + j * 0.018
            for yf in (1.50, 1.90, 2.30, 2.70, 2.88):
                ox = hull_outer_x(yf, zc, hull_bvh, skin_bvh)
                pts.append(_clamp_inside_hull(side * (ox - 0.054), yf, zc, hull_bvh, skin_bvh, margin=0.048))
            c.tube(f"Sidewall conduit {side}_{j}", pts, .0045, mkey, 2)

    # 6. ALG-5 Primed Floor Deck, Alloy Anti-Slip Tread Strips & Rubber Heel Mats
    floor_rings = []
    n_fy, n_fx = 14, 13
    for iy in range(n_fy):
        yf = AFT_BULKHEAD_Y + 0.01 + (FWD_FIREWALL_Y - 0.02 - AFT_BULKHEAD_Y) * iy / (n_fy - 1)
        ox = hull_outer_x(yf, FLOOR_Z, hull_bvh, skin_bvh)
        w = max(0.38, min(0.56, ox - 0.044))
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.003 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("Pe-2 cockpit floor pan", floor_rings, "primer", thickness=0.012, smooth=False)

    for x_rib in (-0.34, -0.18, 0.18, 0.34):
        c.box("Floor alloy tread strip", (x_rib, 2.20, FLOOR_Z + .006), (.020, 1.32, .010), "alloy", 0.0)
    c.box("Pilot rubber heel mat", (0.0, 2.52, FLOOR_Z + .010), (.320, .380, .008), "rubber", .002)
    for j in range(8):
        c.box("Heel mat rib", (0.0, 2.36 + j * .040, FLOOR_Z + .016), (.290, .010, .005), "rubber", .0015)

    # 7. Armoured Soviet Pilot Bucket Seat (X=0.0, Y=1.86 -> backrest Y=1.71, 370 mm aft of PILOT_EYE Y=2.080!)
    _build_pe2_seat(c, PILOT_X, 1.860, FLOOR_Z, width=0.380, back_height=0.470)

    # 8. VVS Cast-Alloy Rudder Pedals (`RudderPedalLeft` / `RudderPedalRight`)
    _build_pe2_rudder_pedals(c, PILOT_X, 2.660, FLOOR_Z)

    # 9. Iconic Petlyakov Pe-2 Dive-Bomber Spectacle Control Column (`ControlColumn`)
    _build_pe2_control_column(c, PILOT_X, 2.290, FLOOR_Z)


def _build_pe2_seat(c: Pe2ShowcaseCockpit, x: float, y: float, floor: float, width: float, back_height: float) -> None:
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
    # 9 mm Soviet sloped steel armour backplate & headrest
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
    # 4-point VVS canvas harness + brass buckle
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


def _build_pe2_rudder_pedals(c: Pe2ShowcaseCockpit, sx: float, py: float, floor: float) -> None:
    c.rod("Rudder torque crossbar", (sx - 0.210, py + 0.060, floor + 0.022),
          (sx + 0.210, py + 0.060, floor + 0.022), .010, "steel", 14)
    for s, slbl, node_name in ((-1, "L", "RudderPedalLeft"), (1, "R", "RudderPedalRight")):
        px = sx + s * 0.135
        c.box(f"Rudder pillow block {slbl}", (sx + s * 0.195, py + 0.060, floor + 0.022),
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


def _build_pe2_control_column(c: Pe2ShowcaseCockpit, yx: float, yy: float, floor: float) -> None:
    """Iconic Petlyakov Pe-2 center control column with cast half-spectacle dive-bomber wheel."""
    c.box("Column floor gimbal", (yx, yy, floor + 0.044), (.110, .110, .062), "frame", .008)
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
    top_z = floor + 0.385  # Z = 0.605 -> spectacle top Z = 0.690, cleanly below 6-pack & eye (1.045)!
    c.tube("Column shaft", [
        (yx, yy, floor + 0.084),
        (yx, yy - 0.016, floor + 0.185),
        (yx, yy - 0.044, floor + 0.285),
        (yx, top_y, top_z),
    ], .0155, "frame", 3)
    c.disk("Column hub boss", (yx, top_y - 0.006, top_z), .024, .030, "frame", 24, (0, 1, 0))
    c.disk("Pe-2 wheel medallion", (yx, top_y - 0.022, top_z), .016, .006, "steel", 22, (0, 1, 0))
    c.disk("Pe-2 red star hub", (yx, top_y - 0.025, top_z), .009, .004, "red", 18, (0, 1, 0))

    # Pe-2 curved twin-horn cast wheel with rubber grips, gun trigger & red bomb-release button
    wy = top_y - 0.015
    horn_pts = []
    for k in range(25):
        ang = math.radians(-168.0 + 156.0 * k / 24.0)
        hx = yx + 0.130 * math.cos(ang)
        hz = top_z + 0.032 + 0.060 * math.sin(ang)
        horn_pts.append((hx, wy, hz))
    c.tube("Spectacle wheel rim", horn_pts, .0105, "black", 4)
    for side in (-1, 1):
        c.rod("Wheel spoke", (yx + side * 0.018, wy + 0.004, top_z - 0.004),
              (yx + side * 0.092, wy, top_z - 0.018), .0082, "steel", 14)
        grip_pts = [
            (yx + side * 0.124, wy, top_z + 0.000),
            (yx + side * 0.130, wy, top_z + 0.030),
            (yx + side * 0.124, wy, top_z + 0.058),
            (yx + side * 0.112, wy, top_z + 0.076),
        ]
        c.tube(f"Spectacle grip {'R' if side > 0 else 'L'}", grip_pts, .0130, "rubber", 4)
        c.disk(f"Grip cap {'R' if side > 0 else 'L'}",
               (yx + side * 0.112, wy, top_z + 0.082), .0118, .007, "black", 16, (0, 0, 1))
    # Red bomb-release thumb button (right horn) & forward UB/ShKAS gun trigger (left horn)
    c.disk("Bomb release thumb button", (yx + 0.114, wy - 0.011, top_z + 0.064), .0062, .008, "red", 14, (0, 1, 0))
    c.disk("Forward gun trigger button", (yx - 0.114, wy - 0.011, top_z + 0.064), .0060, .008, "brass", 14, (0, 1, 0))
    # Pneumatic wheel-brake squeeze lever
    c.tube("Pneumatic brake lever", [
        (yx + 0.024, wy - 0.006, top_z - 0.018),
        (yx + 0.052, wy - 0.013, top_z - 0.035),
        (yx + 0.082, wy - 0.015, top_z - 0.042),
    ], .0046, "alloy", 3)
    c.animated_specs.append(("ControlColumn", list(c.group.objects)[col_before:], (yx, yy, floor + 0.044), None))


# ---------------------------------------------------------------------------
# 2. Multi-Pane Framed Pe-2 Greenhouse (`ArmourPane`, `QuarterPanes`,
#    `HoodPane`), Internal Framing (`Inner *`), Sill Fairings & PBP-1 Sight
# ---------------------------------------------------------------------------


def build_canopy(c: Pe2ShowcaseCockpit, ext: dict) -> None:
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
    y_split = 2.420
    for fi, f in enumerate(main_canopy["faces"]):
        cy = sum(main_canopy["verts"][vi].y for vi in f) / len(f)
        cx = sum(main_canopy["verts"][vi].x for vi in f) / len(f)
        if cy > y_split:
            if abs(cx) <= 0.275:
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

    # 2. Structural Internal Pe-2 Greenhouse Framing (`Inner *`)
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
        return (Vector((0.0, min(2.80, max(1.48, p.y)), 0.62)) - p).normalized()

    def _glass_pt_exact(p_guess: tuple[float, float, float], inset: float = 0.0045) -> tuple[float, float, float]:
        pg = Vector(p_guess)
        loc, _, _, _ = glass_bvh.find_nearest(pg)
        p_hit = loc if loc is not None else pg
        return tuple(p_hit + _inward_fn(p_hit) * inset)

    def _ring_7(y: float) -> list[tuple[float, float, float]]:
        z_top = hull_top_z(0.0, y, glass_bvh)
        sill_z = 0.630 if y > 2.00 else (0.630 + (2.00 - y) * 0.20)
        w_sill = 0.405 if y < 2.55 else 0.370
        w_sh = w_sill * 0.85
        w_roof = w_sill * 0.50
        z_sh = sill_z + (z_top - sill_z) * 0.60
        z_rf = z_top - 0.025
        return [
            _glass_pt_exact((-w_sill, y, sill_z)),
            _glass_pt_exact((-w_sh, y, z_sh)),
            _glass_pt_exact((-w_roof, y, z_rf)),
            _glass_pt_exact((0.0, y, z_top)),
            _glass_pt_exact((w_roof, y, z_rf)),
            _glass_pt_exact((w_sh, y, z_sh)),
            _glass_pt_exact((w_sill, y, sill_z)),
        ]

    shadows = []
    # Forward windscreen foot bar along the base of the raked Pe-2 windscreen (clear of 0°/-2° boreline!)
    ws_foot_pts = [
        _glass_pt_exact((-0.360, 2.860, 0.635)),
        _glass_pt_exact((-0.260, 2.940, 0.720)),
        _glass_pt_exact((0.000, 2.965, 0.750)),
        _glass_pt_exact((0.260, 2.940, 0.720)),
        _glass_pt_exact((0.360, 2.860, 0.635)),
    ]
    bow_ys = (2.435, 2.120, 1.790, 1.500)
    rings_in = [_ring_7(y) for y in bow_ys]
    r0 = rings_in[0]

    for k in range(4):
        c.swept_section(
            f"Inner ws_foot_{k}", [ws_foot_pts[k], ws_foot_pts[k + 1]], bow_prof, _inward_fn,
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"Canopy shadow ws_foot_{k}", [ws_foot_pts[k], ws_foot_pts[k + 1]], .0050, "frame", 2))

    # Front windscreen mullions at port/stbd corners & armour-pane side posts (NO center mullion blocking 0° boreline!)
    for mi, (pf, ph) in enumerate((
        (ws_foot_pts[0], r0[0]),
        (ws_foot_pts[1], r0[2]),
        (ws_foot_pts[3], r0[4]),
        (ws_foot_pts[4], r0[6]),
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
        for ai in range(6):
            mid_a = _glass_pt_exact(tuple(0.5 * (Vector(r_pts[ai]) + Vector(r_pts[ai + 1]))))
            seg = [r_pts[ai], mid_a, r_pts[ai + 1]]
            c.swept_section(
                f"Inner bow_{bi}_{ai}", seg, prof, _inward_fn,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            shadows.append(c.tube(f"Canopy shadow bow_{bi}_{ai}", seg, .0050, "frame", 2))

    # Longitudinal greenhouse stringers & side sill rails
    for li in (0, 1, 2, 4, 5, 6):
        for bi in range(len(rings_in) - 1):
            mid_l = _glass_pt_exact(tuple(0.5 * (Vector(rings_in[bi][li]) + Vector(rings_in[bi + 1][li]))))
            seg = [rings_in[bi][li], mid_l, rings_in[bi + 1][li]]
            c.swept_section(
                f"Inner long_{li}_{bi}", seg, rail_prof, _inward_fn,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            shadows.append(c.tube(f"Canopy shadow long_{li}_{bi}", seg, .0048, "frame", 2))

    # 3. Watertight Canopy Sill Fairing Skirts & Rubber Weather Seals
    sill_ys = [2.850, 2.600, 2.300, 1.980, 1.720, 1.495]
    for side, side_tag in ((-1, "L"), (1, "R")):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            z_ledge = SILL_Z - 0.004 if sy > 2.00 else SILL_Z + 0.020
            ox_l = min(
                hull_outer_x(sy, z_ledge, hull_bvh, skin_bvh),
                hull_outer_x(sy, z_ledge - 0.018, hull_bvh, skin_bvh),
            )
            x_out = max(0.32, ox_l - 0.038)
            x_mid = x_out - 0.032
            z_sh = z_ledge - 0.020
            x_in = min(x_mid, max(0.30, hull_outer_x(sy, z_sh, hull_bvh, skin_bvh) - 0.044))
            z_bot = z_ledge - 0.095
            x_drop = min(x_in, max(0.32, hull_outer_x(sy, z_bot, hull_bvh, skin_bvh) - 0.044))
            s_out.append(_clamp_inside_hull(side * x_out, sy, z_ledge, hull_bvh, skin_bvh, margin=0.032))
            s_mid.append(_clamp_inside_hull(side * x_mid, sy, z_ledge, hull_bvh, skin_bvh, margin=0.032))
            s_in.append(_clamp_inside_hull(side * x_in, sy, z_sh, hull_bvh, skin_bvh, margin=0.032))
            s_drop.append(_clamp_inside_hull(side * x_drop, sy, z_bot, hull_bvh, skin_bvh, margin=0.032))
        rows_s = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {side_tag}", rows_s, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys[1:]:
            zp = SILL_Z if sy > 2.00 else SILL_Z + 0.022
            ox_p = hull_outer_x(sy, zp, hull_bvh, skin_bvh)
            pad_pts.append(_clamp_inside_hull(side * (ox_p - 0.040), sy, zp, hull_bvh, skin_bvh, margin=0.032))
        c.tube(f"Canopy sill seal rail {side_tag}", pad_pts, .0048, "rubber", 3)

    # 4. PBP-1B Reflector Gunsight / Dive-Bombing Sight (Centered on PILOT_EYE boreline!)
    #    Keep sight body strictly below Z = 0.985 so -2 deg boreline (Z = 1.026 at Y = 2.61) has ZERO occlusion!
    hit_g, _, _, _ = glass_bvh.ray_cast(Vector(PILOT_EYE), Vector((0.0, 1.0, 0.0)), 2.0)
    if hit_g is None:
        raise RuntimeError("Level 0-deg ray from PILOT_EYE missed exterior windscreen!")
    y_ws = float(hit_g.y)
    y_sight = min(2.615, y_ws - 0.120)
    sx, sz = PILOT_EYE[0], PILOT_EYE[2]
    # Coaming pedestal + collimator housing sitting solidly on coaming top (Z = 0.885..0.975)
    c.box("PBP1 sight mounting base", (sx, y_sight + 0.022, 0.902), (.072, .086, .034), "frame", .004)
    c.box("PBP1 sight body housing", (sx, y_sight + 0.016, 0.946), (.056, .072, .062), "black", .004)
    c.disk("PBP1 condenser lens collar", (sx, y_sight + 0.004, 0.978), .024, .012, "steel", 20, (0, 0, 1))
    c.box("PBP1 dimmer rheostat", (sx + 0.034, y_sight + 0.016, 0.940), (.018, .024, .026), "steel", .002)
    c.disk("PBP1 dimmer knob", (sx + 0.046, y_sight + 0.016, 0.940), .009, .010, "black", 14, (1, 0, 0))
    # Twin side cradle arms + uprights supporting the 45-deg combiner glass cleanly OUTSIDE the reticle ring (|X| = 0.040)
    rw = 0.040
    rh = 0.038
    dy_g = rh * 0.7071
    dz_g = rh * 0.7071
    for side in (-1, 1):
        bx = sx + side * 0.040
        c.rod(f"PBP1 cradle arm {side}", (sx + side * 0.022, y_sight + 0.016, 0.962),
              (bx, y_sight + 0.016, 0.962), .0042, "steel", 10)
        c.rod(f"PBP1 glass bracket {side}", (bx, y_sight + 0.016, 0.960),
              (bx, y_sight + 0.002, sz + 0.018), .0038, "steel", 10)
        c.box(f"PBP1 glass clamp {side}", (bx, y_sight + 0.000, sz), (.010, .012, .078),
              "black", .0015, rotation=(-math.radians(45.0), 0, 0))
    # 45-deg inclined combiner glass (`ReflectorPane`) centered squarely on (sx, y_sight, sz)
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


def build_panel(c: Pe2ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    ox_lo = min(0.410, hull_outer_x(panel_y_at(0.490), 0.490, hull_bvh, skin_bvh) - 0.052)
    ox_md = min(0.390, hull_outer_x(panel_y_at(0.680), 0.680, hull_bvh, skin_bvh) - 0.050)
    ox_hi = min(0.340, hull_outer_x(panel_y_at(0.865), 0.865, hull_bvh, skin_bvh) - 0.048)

    main_outline = [
        (-ox_lo, 0.490), (ox_lo, 0.490), (ox_md, 0.680),
        (ox_hi, 0.862), (0.180, 0.884), (-0.180, 0.884), (-ox_hi, 0.862), (-ox_md, 0.680),
    ]
    c.canted_plate("Main instrument board backing", main_outline, -0.002, 0.020, "frame", .0035)
    p_face = c.mesh("Main instrument board face", [panel_pt(x, z, 0.0) for x, z in main_outline],
                    [tuple(range(len(main_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    # Glare-shield visor hood + rolled brown leather crash brow (strictly <= Z = 0.905)
    brow_xz = [
        (-ox_hi, 0.868), (-0.180, 0.892), (0.0, 0.894), (0.180, 0.892), (ox_hi, 0.868),
    ]
    brow_front = [panel_pt(x, z, 0.016) for x, z in brow_xz]
    brow_mid = [panel_pt(x, z + 0.004, 0.010) for x, z in brow_xz]
    brow_back = [panel_pt(x, z + 0.002, -0.024) for x, z in brow_xz]
    c.tube("Glare shield leather brow", brow_front, .0095, "leather", 4)
    c.skin("Glare shield visor hood", [brow_mid, brow_back], "black", thickness=0.005, smooth=True)

    # Structural panel stanchions anchoring canted board to floor deck
    for sx_s in (-0.340, -0.145, 0.145, 0.340):
        top_p = panel_pt(sx_s, 0.515, -0.016)
        c.rod("Panel support strut", top_p, (sx_s, top_p[1], FLOOR_Z + 0.010), .0100, "frame", 12)

    # 1. Shock-Mounted VVS Primary Blind-Flying 6-Pack (Port-Center: X = -0.22..+0.04, Z = 0.68..0.86)
    blind_outline = [
        (-0.224, 0.678), (0.036, 0.678), (0.038, 0.694), (0.038, 0.848),
        (0.018, 0.860), (-0.206, 0.860), (-0.224, 0.844),
    ]
    c.canted_plate("Blind-flying rubber gasket", blind_outline, 0.006, 0.007, "rubber", .002)
    c.canted_plate("Blind-flying sub-panel backing", blind_outline, BLIND_OFFSET_N - 0.002, 0.012, "subpanel", .0025)
    b_face = c.mesh("Blind-flying sub-panel face", [panel_pt(x, z, BLIND_OFFSET_N) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    n_dir = (0.0, -_CANT_COS, _CANT_SIN)
    for sx, sz in ((-0.214, 0.688), (-0.208, 0.848), (0.026, 0.848), (0.026, 0.688)):
        c.disk("Shock mount grommet", panel_pt(sx, sz, BLIND_OFFSET_N + 0.003), .0055, .007, "rubber", 14, axis=n_dir)
        c.screw(panel_pt(sx, sz, BLIND_OFFSET_N + 0.008), .0022, axis=n_dir)

    blind_dials = (
        ("Airspeed", -0.174, 0.812, 0.032, "needle", "frame"),
        ("Horizon", -0.092, 0.813, 0.034, "horizon", "frame"),
        ("Climb", -0.010, 0.812, 0.031, "needle", "frame"),
        ("Altitude", -0.174, 0.728, 0.032, None, "frame"),
        ("Direction", -0.092, 0.728, 0.033, "card", "frame"),
        ("TurnBank", -0.010, 0.728, 0.031, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, iz, ir, base_n_off=BLIND_OFFSET_N + 0.002, action=action, flange_mat=fmat)

    c.face_canted("Altimeter thousands inset", panel_pt(-0.174, 0.717, BLIND_OFFSET_N + 0.008), 0.0095, "AltitudeThousands")
    c.needle_canted("NeedleAltitudeThousands", panel_pt(-0.174, 0.717, BLIND_OFFSET_N + 0.0115), 0.0088, .0008)
    c.needle_canted("NeedleAltitude", panel_pt(-0.174, 0.728, BLIND_OFFSET_N + 0.0135), 0.027, .0013)
    c.disk("Altimeter center cap", panel_pt(-0.174, 0.728, BLIND_OFFSET_N + 0.0150), .0028, .002, "black", 14, axis=n_dir)
    c.live.append(c.disk("SlipBall", panel_pt(-0.010, 0.716, BLIND_OFFSET_N + 0.0155), .0030, .005, "ink", 18, axis=n_dir))

    # 2. Twin Klimov VK-105PF Engine Instrument Matrix (Starboard Side: X = +0.08..+0.30)
    engine_row1 = (
        ("RpmLeft", 0.084, 0.816, 0.025, "needle", "frame"),
        ("RpmRight", 0.146, 0.816, 0.025, "needle", "frame"),
        ("BoostLeft", 0.210, 0.816, 0.025, "needle", "oxide"),
        ("BoostRight", 0.272, 0.816, 0.025, "needle", "oxide"),
    )
    engine_row2 = (
        ("CoolantLeft", 0.084, 0.748, 0.025, "needle", "frame"),
        ("CoolantRight", 0.146, 0.748, 0.025, "needle", "frame"),
        ("OilTempLeft", 0.210, 0.748, 0.025, "needle", "oxide"),
        ("OilTempRight", 0.272, 0.748, 0.025, "needle", "oxide"),
    )
    engine_row3 = (
        ("OilPressLeft", 0.084, 0.680, 0.023, None, "frame"),
        ("OilPressRight", 0.146, 0.680, 0.023, None, "frame"),
        ("FuelMain", 0.210, 0.680, 0.024, None, "frame"),
        ("Clock", 0.272, 0.680, 0.024, None, "frame"),
    )
    for row in (engine_row1, engine_row2, engine_row3):
        for name, ix, iz, ir, action, fmat in row:
            c.instrument(name, ix, iz, ir, base_n_off=0.002, action=action, flange_mat=fmat)

    # 3. Port Auxiliary Strip (X = -0.285): Brake Air, Suction, Dive Brakes & Flaps Indicators
    port_dials = (
        ("DiveBrakesInd", -0.284, 0.810, 0.024, None, "oxide"),
        ("FlapInd", -0.284, 0.744, 0.024, None, "frame"),
        ("BrakePress", -0.284, 0.678, 0.023, None, "frame"),
        ("Suction", -0.284, 0.612, 0.022, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in port_dials:
        c.instrument(name, ix, iz, ir, base_n_off=0.002, action=action, flange_mat=fmat)

    # 4. Lower Flight / Undercarriage / 3-Axis Trim / Systems Row (Z = 0.598..0.608)
    #    Undercarriage Lamp Box (`GearDownLeft`, `GearUp`, `GearDownRight`)
    c.box("Undercarriage indicator box", panel_pt(-0.180, 0.608, 0.006), (.082, .016, .040),
          "frame", .003, rotation=(-PANEL_CANT_RAD, 0, 0))
    u_plq = panel_pt(-0.180, 0.618, 0.015)
    c.placard_front("Undercarriage", u_plq[0], u_plq[1], u_plq[2], 0.072, 0.016, tilt_deg=PANEL_CANT_DEG)
    for gx, gname, gmat in (
        (-0.204, "GearDownLeft", "green"),
        (-0.180, "GearUp", "red"),
        (-0.156, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", panel_pt(gx, 0.600, 0.014), .0060, .004, "steel", 16, axis=n_dir)
        c.live.append(c.disk(gname, panel_pt(gx, 0.600, 0.017), .0045, .005, gmat, 16, axis=n_dir))

    # 3-Axis Trim Pod (`NeedlePitchTrim`, `NeedleRollTrim`, `NeedleYawTrim`)
    c.instrument("PitchTrim", -0.074, 0.608, 0.021, base_n_off=0.003, action="needle", flange_mat="frame")
    c.instrument("RollTrim", -0.012, 0.608, 0.021, base_n_off=0.003, action="needle", flange_mat="frame")
    c.instrument("YawTrim", 0.050, 0.608, 0.021, base_n_off=0.003, action="needle", flange_mat="frame")

    # Starboard Lower Systems: Oxygen & 24V Bus Voltmeter + Magneto Switch Plate
    c.instrument("Oxygen", 0.140, 0.608, 0.023, base_n_off=0.002, action=None, flange_mat="oxygen_blue")
    c.instrument("VoltsAmps", 0.210, 0.608, 0.023, base_n_off=0.002, action=None, flange_mat="frame")

    # 4x Twin-VK-105PF Magneto Toggle Switches & Twin Starter Push-Buttons
    c.box("Magneto switch plate", panel_pt(0.290, 0.598, 0.004), (.082, .012, .058),
          "black", .0025, rotation=(-PANEL_CANT_RAD, 0, 0))
    for k in range(2):
        mx = 0.270 + k * 0.036
        p0 = panel_pt(mx, 0.610, 0.010)
        p1 = panel_pt(mx, 0.616, 0.023)
        c.disk(f"Magneto nut {k}", p0, .0046, .005, "steel", 12, axis=n_dir)
        c.rod(f"Magneto toggle {k}", p0, p1, .0020, "alloy", 10)
        c.disk(f"Starter button {k}", panel_pt(mx, 0.584, 0.014), .0068, .008, "brass", 14, axis=n_dir)

    # Bottom Placard Strip (`Limits`, `TrimPlq`, `SightPlq`)
    lim_p = panel_pt(-0.155, 0.532, 0.005)
    c.placard_front("Limits", lim_p[0], lim_p[1], lim_p[2], 0.178, 0.023, tilt_deg=PANEL_CANT_DEG)
    tr_p = panel_pt(0.025, 0.532, 0.005)
    c.placard_front("TrimPlq", tr_p[0], tr_p[1], tr_p[2], 0.090, 0.023, tilt_deg=PANEL_CANT_DEG)
    sg_p = panel_pt(0.165, 0.532, 0.005)
    c.placard_front("SightPlq", sg_p[0], sg_p[1], sg_p[2], 0.098, 0.023, tilt_deg=PANEL_CANT_DEG)


# ---------------------------------------------------------------------------
# 4. Port Twin VK-105PF Throttle/Prop/Mixture/Trim/Gear/Flap Console
#    & Starboard ESBR-3P Bomb-Release / Dive-Brake / Radio / Oxygen Console
# ---------------------------------------------------------------------------


def build_consoles(c: Pe2ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # =========================================================================
    # 1. PORT SIDEWALL ENGINE QUADRANT, TRIM WHEELS, GEAR & FLAP SELECTORS
    # =========================================================================
    ox_p = min(hull_outer_x(2.26, 0.54, hull_bvh, skin_bvh) - 0.068, 0.445)
    ox_p_top = hull_outer_x(2.28, 0.67, hull_bvh, skin_bvh)
    qx = max(-ox_p + 0.064, -(ox_p_top - 0.078))
    qy = 2.250
    qz = 0.500
    c.box("Port console sidewall rail", (-ox_p, 2.080, 0.480), (.022, .840, .140), "frame", .004)
    c.box("Port quadrant wall bracket", (0.5 * (-ox_p + qx), qy, qz), (abs(qx + ox_p) + 0.020, .240, .090), "frame", .004)
    c.box("Port quadrant pedestal housing", (qx, qy, qz), (.115, .280, .130), "frame", .006)
    c.rod("Port quadrant floor stanchion", (qx, qy, FLOOR_Z + 0.010), (qx, qy, qz - 0.060), .012, "frame", 12)
    c.box("Quadrant top gate plate", (qx, qy + 0.025, qz + 0.068), (.106, .160, .012), "alloy", .002)
    for sx_s in (-0.036, -0.014, 0.008, 0.028, 0.044):
        c.box("Quadrant lever slot", (qx + sx_s, qy + 0.025, qz + 0.075), (.006, .112, .004), "black", .0008)
    c.placard_side("Quadrant", qx + 0.060, qy, qz - 0.010, .128, .029, side_x=1.0)

    # Twin Klimov VK-105PF Throttle Levers (`ThrottleLever`)
    piv_q = (qx, qy + 0.025, qz + 0.030)
    thr_before = len(c.group.objects)
    for idx_t, tx in enumerate((qx - 0.034, qx - 0.012), start=1):
        c.tube(f"Throttle lever {idx_t}", [
            (tx, qy + 0.025, qz + 0.048), (tx, qy + 0.040, qz + 0.125), (tx, qy + 0.034, qz + 0.154),
        ], .0042, "steel", 3)
        c.disk(f"Throttle cylindrical grip {idx_t}", (tx, qy + 0.034, qz + 0.158), .0090, .020, "black", 16, (1, 0, 0))
    c.animated_specs.append(("ThrottleLever", list(c.group.objects)[thr_before:], piv_q, None))

    # Twin VISh-61B Constant-Speed Propeller Pitch Levers (`PropLever`)
    prop_before = len(c.group.objects)
    for idx_p, px_l in enumerate((qx + 0.008, qx + 0.026), start=1):
        c.tube(f"Prop pitch lever {idx_p}", [
            (px_l, qy + 0.025, qz + 0.048), (px_l, qy + 0.012, qz + 0.118), (px_l, qy + 0.008, qz + 0.144),
        ], .0038, "alloy", 3)
        c.knob_sculpted(f"Prop pitch knob {idx_p}", px_l, qy + 0.006, qz + 0.150, .0085, .0085, .0102, "oxygen_blue")
    c.animated_specs.append(("PropLever", list(c.group.objects)[prop_before:], piv_q, None))

    # Twin Altitude Mixture Corrector Levers (`MixtureLever`)
    mix_before = len(c.group.objects)
    for idx_m, mx in enumerate((qx + 0.040, qx + 0.050), start=1):
        c.rod(f"Mixture lever {idx_m}", (mx, qy + 0.025, qz + 0.048), (mx, qy - 0.006, qz + 0.118), .0034, "steel", 10)
        c.knob_sculpted(f"Mixture knob {idx_m}", mx, qy - 0.008, qz + 0.124, .0076, .0076, .0090, "red")
    c.animated_specs.append(("MixtureLever", list(c.group.objects)[mix_before:], piv_q, None))

    # Vertical Elevator Trim Wheel (`ElevatorTrimWheel`) on Inboard Flank of Port Console
    ew_x, ew_y, ew_z = qx + 0.068, qy - 0.110, qz - 0.015
    c.disk("Elevator trim hub", (ew_x - 0.014, ew_y, ew_z), .014, .024, "steel", 16, (1, 0, 0))
    ew_b = len(c.group.objects)
    ew_pts = [(ew_x, ew_y + 0.062 * math.cos(math.tau * i / 32),
               ew_z + 0.062 * math.sin(math.tau * i / 32)) for i in range(33)]
    c.tube("Elevator trim wheel", ew_pts, .0076, "black", 3)
    for idx in (0, 8, 16, 24):
        c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z), ew_pts[idx], .0042, "steel", 10)
    c.animated_specs.append(("ElevatorTrimWheel", list(c.group.objects)[ew_b:], (ew_x, ew_y, ew_z), None))

    # Horizontal Rudder Trim Wheel (`RudderTrimWheel`) on Aft Port Deck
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

    # Undercarriage (`GearLever`) & Flap (`FlapLever`) Selector Levers
    for sx_h, n_name, hcol, sy_tip in (
        (qx - 0.026, "GearLever", "red", qy - 0.072),
        (qx + 0.016, "FlapLever", "yellow", qy - 0.098),
    ):
        c.box(f"{n_name} gate slot", (sx_h, qy - 0.085, qz + 0.065), (.014, .068, .008), "black", .001)
        h_before = len(c.group.objects)
        c.rod(f"{n_name} shaft", (sx_h, qy - 0.085, qz + 0.056), (sx_h, sy_tip, qz + 0.128), .0044, "steel", 12)
        c.knob_sculpted(f"{n_name} knob", sx_h, sy_tip, qz + 0.134, .0100, .0100, .0100, hcol)
        c.animated_specs.append((n_name, list(c.group.objects)[h_before:], (sx_h, qy - 0.085, qz + 0.056), None))

    # =========================================================================
    # 2. STARBOARD SIDEWALL CONSOLE: ESBR-3P Bomb Distributor, Dive-Brake
    #    Toggle Switch, RSI-4 Radio Box, KP-12 Oxygen Regulator & Hose
    # =========================================================================
    ox_s = min(hull_outer_x(2.26, 0.54, hull_bvh, skin_bvh) - 0.068, 0.445)
    c.box("Starboard sidewall console rail", (ox_s, 2.080, 0.480), (.022, .840, .140), "frame", .004)
    for by, bh, bname, m_box in (
        (2.340, .105, "ESBR-3P bomb release box", "black"),
        (2.140, .096, "Dive brake & fuel switch box", "frame"),
        (1.940, .102, "RSI-4 radio control box", "black"),
        (1.740, .096, "KP-12 oxygen regulator", "oxygen_blue"),
    ):
        c.box(bname, (ox_s - 0.036, by, 0.485), (.058, .155, bh), m_box, .005)
        c.disk(f"{bname} knob", (ox_s - 0.068, by, 0.490), .013, .010, "steel", 14, (1, 0, 0))
    # Red emergency bomb-jettison handle on ESBR-3P
    c.rod("Bomb salvo lever", (ox_s - 0.048, 2.350, 0.538), (ox_s - 0.062, 2.350, 0.592), .0048, "red", 10)
    c.rod("Bomb salvo T-bar", (ox_s - 0.062, 2.326, 0.592), (ox_s - 0.062, 2.374, 0.592), .0062, "red", 10)
    c.placard_side("BombRelease", ox_s - 0.068, 2.340, 0.415, .118, .033, side_x=-1.0)
    c.placard_side("DiveBrakes", ox_s - 0.068, 2.140, 0.415, .128, .030, side_x=-1.0)
    c.placard_side("Radio", ox_s - 0.068, 1.940, 0.415, .118, .033, side_x=-1.0)
    c.placard_side("OxygenPlq", ox_s - 0.068, 1.740, 0.415, .115, .032, side_x=-1.0)
    c.placard_side("FuelCocks", ox_s - 0.068, 2.140, 0.556, .120, .031, side_x=-1.0)

    # Corrugated black rubber oxygen hose
    c.tube("Pilot corrugated oxygen hose", [
        (ox_s - 0.032, 1.740, 0.535),
        (ox_s - 0.030, 1.640, 0.552),
        (ox_s - 0.028, 1.540, 0.540),
    ], .0082, "rubber", 4)


# ---------------------------------------------------------------------------
# 5. Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Pe2ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]
    rings = []
    for yf in (1.49, 1.84, 2.18, 2.54, 2.88):
        ox_hi = hull_outer_x(yf, SILL_Z - 0.01, hull_bvh, skin_bvh) - 0.042
        ox_lo = hull_outer_x(yf, FLOOR_Z + 0.03, hull_bvh, skin_bvh) - 0.042
        rings.append([
            (ox_hi, yf, SILL_Z - 0.01), (ox_lo, yf, FLOOR_Z + 0.03),
            (-ox_lo, yf, FLOOR_Z + 0.03), (-ox_hi, yf, SILL_Z - 0.01),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.canted_plate("CabinShadowPanel", [
        (-0.38, 0.49), (0.38, 0.49), (0.34, 0.86), (0.18, 0.88), (-0.18, 0.88), (-0.34, 0.86),
    ], -0.010, 0.010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.48, 0.62), (-0.48, FLOOR_Z), (0.48, FLOOR_Z), (0.48, 0.62),
        (0.32, 1.15), (-0.32, 1.15),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="pe2_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "pe2_cockpit_atlas.png")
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

        c = Pe2ShowcaseCockpit(atlas_path, surface_maps)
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
        generate_pe2_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/pe2/model/pe2_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/pe2/model/pe2_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
