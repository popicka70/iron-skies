"""Build the showcase Martin B-26B Marauder flight-deck cockpit (USAAF 9th AF Flak-Bait ref).

Fitted directly to `b26b_lod0.glb` exterior BVHs (`ExteriorStatic`, `ExteriorGlass`,
`ExteriorCockpitFrame`) so the shoulder-to-shoulder B-26B flight deck reproduces the
*Flak-Bait* (`NASM2015-00239`) / `nm_b26g_cockpit` / `AN 01-35EB-1 Fig. 55` reference:
- Wrap-around curved glazing extracted as one manifold (`ArmourPane`, `QuarterPanes`,
  `HoodPane`, zero opaque `Windscreen cowl apron` black wall, zero centerline gap).
- Authoritative hero eye datum `PILOT_EYE = (-0.270, 1.750, 1.145)` (`~195 mm` headroom).
- Asymmetrical arched black crinkle instrument board terminating at `X = +0.340 m` to
  open the starboard nose crawlway past the co-pilot's legs into the nose compartment.
- Dual-needle R-2800-43 center-right engine bank + Fig. 55 gauges (`0-200 psi` oil,
  `0-25 psi` fuel, `CowlFlap`, live `Flap`), `B-16` compass on the center divider post,
  tiny compact switch strip, and compact forward `N-3B` optical sight (`0.00 mm` offset).
- Authentic outboard vertical black riveted Martin gooseneck control columns
  (`X = +-0.485 m -> +-0.270 m`) curving inboard from canvas floor boots to 3-spoke
  open-top wheels, plus a full-height floor-mounted center pedestal (`BLOWER`,
  `OIL COOLER SHUTTERS`, `CARBURETOR AIR` lower levers + `ElevatorTrimWheel` +
  `ThrottleLever`/`PropLever`/`MixtureLever`/`GearLever`/`FlapLever`/`RudderTrimWheel`),
  quilted olive-brown lower sidewalls, yellow-ochre cushions, and plywood co-pilot plate.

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
        WIDE_STRIP_ASPECT,
        audit_cards,
        create_card,
        letterbox_square,
        pilot_eye_blender,
        placard_uv_corners,
        set_card_uvs,
        strip_size,
        unregistered_atlas_objects,
        wide_strip,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from gunsight_geometry import n3b_optical_sight  # noqa: E402
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from cockpit_card_audit import (  # noqa: E402
        WIDE_STRIP_ASPECT,
        letterbox_square,
        load_font,
        strip_size,
        wide_strip,
    )


# ---------------------------------------------------------------------------
# Authoritative Martin B-26B Marauder Flight-Deck Coordinates (Blender Frame)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG.
# ---------------------------------------------------------------------------

PILOT_X = -0.270
COPILOT_X = 0.270
PILOT_EYE = (-0.270, 1.750, 1.145)
FLOOR_Z = 0.300
PANEL_Y = 2.380
BLIND_Y = 2.362
PANEL_TILT_DEG = 8.0
PANEL_REF_Z = 0.880
AFT_BULKHEAD_Y = 1.360
FWD_FIREWALL_Y = 2.940


def _panel_y_at(z: float, base_y: float = PANEL_Y) -> float:
    return base_y + (z - PANEL_REF_Z) * math.tan(math.radians(PANEL_TILT_DEG))


# ---------------------------------------------------------------------------
# 2048x2048 7x7 Showcase B-26B Twin R-2800-43 Atlas (`Fig. 55` + `Flak-Bait`)
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "b26b"
ART_PX = 512

US_CLIMB_MARKS = ("6", "4", "2", "1", "0", "1", "2", "4", "6")
US_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

B26_DIALS: dict[str, tuple] = {
    "Airspeed": ("AIR SPEED", "M.P.H.", (0, 50, 100, 150, 200, 250, 300, 350, 400),
                 tuple(-144 + 288 * i / 8 for i in range(9)), 5),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("RATE OF CLIMB", "1000 FT/MIN", US_CLIMB_MARKS, US_CLIMB_ANGLES, 2),
    "Altitude": ("ALTIMETER", "FEET x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "x1000", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("GYRO COMPASS", "USAAF", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("TURN & BANK", "AN 5820-1", (), (), 1),
    "Clock": ("ELAPSED TIME", "8 DAYS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "Rpm": ("TACHOMETER L·R", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
            tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "Boost": ("MAN PRESS L·R", "IN. HG", (10, 20, 30, 40, 50, 60),
              tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "Coolant": ("CYL HEAD L·R", "°C", (0, 50, 100, 150, 200, 250, 300),
                tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "OilTemp": ("OIL TEMP L·R", "°C", (0, 20, 40, 60, 80, 100, 120),
                tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilPress": ("OIL PRESS L·R", "P.S.I.", (0, 50, 100, 150, 200),
                 (-135, -67.5, 0, 67.5, 135), 5),
    "FuelPress": ("FUEL PRESS L·R", "P.S.I.", (0, 5, 10, 15, 20, 25),
                  (-135, -81, -27, 27, 81, 135), 5),
    "CowlFlap": ("COWL FLAPS", "OPEN / CLOSED", ("OPEN", "1/4", "1/2", "3/4", "CLSD"),
                 (-135, -67.5, 0, 67.5, 135), 5),
    "FlapPos": ("FLAP POSITION", "UP / DOWN", ("UP", "1/4", "1/2", "3/4", "DN"),
                (-135, -67.5, 0, 67.5, 135), 5),
    "FuelQty": ("FUEL QTY", "U.S. GAL", (0, 250, 500, 750, 1000),
                (-135, -67.5, 0, 67.5, 135), 5),
    "FuelFront": ("FRONT MAIN", "U.S. GAL", (0, 50, 100, 150, 200, 250),
                  (-135, -81, -27, 27, 81, 135), 5),
    "FuelRear": ("REAR MAIN", "U.S. GAL", (0, 50, 100, 150, 200, 250),
                 (-135, -81, -27, 27, 81, 135), 5),
    "BrakePress": ("BRAKE PRESS", "P.S.I.", (0, 250, 500, 750, 1000),
                   (-135, -67.5, 0, 67.5, 135), 5),
    "FreeAir": ("FREE AIR TEMP", "°C", (-40, -20, 0, 20, 40, 60),
                (-135, -81, -27, 27, 81, 135), 5),
    "CarbAir": ("CARB AIR L·R", "°C", (-40, -20, 0, 20, 40, 60),
                (-135, -81, -27, 27, 81, 135), 5),
    "PDI": ("PILOT DIRECTOR", "L / R", ("L", "", "0", "", "R"), (-90, -45, 0, 45, 90), 2),
    "Suction": ("SUCTION", "IN. HG", (0, 2, 4, 6, 8, 10),
                tuple(-135 + 270 * i / 5 for i in range(6)), 4),
    "Hydraulic": ("HYD PRESS", "P.S.I.", (0, 500, 1000, 1500, 2000),
                  (-135, -67.5, 0, 67.5, 135), 5),
    "PitchTrim": ("ELEV TRIM", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AIL TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUD TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "RadioDial": ("SCR-274N COMMAND", "KC / MC", (1.5, 3.0, 4.0, 6.0, 9.1),
                  tuple(-135 + 270 * i / 4 for i in range(5)), 4),
}

B26_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(-62, 59, (58, 152, 68)), (59, 108, (218, 172, 42)), (108, 144, (202, 46, 36))],
    "Rpm": [(-12, 42, (58, 152, 68)), (42, 66, (218, 172, 42)), (66, 135, (202, 46, 36))],
    "Boost": [(-59, 16, (58, 152, 68)), (16, 49, (218, 172, 42)), (49, 135, (202, 46, 36))],
    "Coolant": [(-27, 74, (58, 152, 68)), (74, 99, (218, 172, 42)), (99, 135, (202, 46, 36))],
    "OilTemp": [(-45, 45, (58, 152, 68)), (45, 79, (218, 172, 42)), (79, 135, (202, 46, 36))],
    "OilPress": [(-135, -67.5, (202, 46, 36)), (-54, 27, (58, 152, 68))],
    "FuelPress": [(-135, -54, (202, 46, 36)), (-5, 81, (58, 152, 68))],
    "BrakePress": [(-18, 63, (58, 152, 68))],
    "FreeAir": [(-45, 45, (58, 152, 68))],
    "CarbAir": [(-27, 27, (58, 152, 68))],
    "FuelQty": [(-135, -100, (202, 46, 36))],
    "FuelFront": [(-135, -95, (202, 46, 36))],
    "FuelRear": [(-135, -95, (202, 46, 36))],
    "Suction": [(-34, -20, (58, 152, 68))],
    "Hydraulic": [(9, 63, (58, 152, 68))],
}

USAAF_AN_CODES: dict[str, str] = {
    "Airspeed": "AN 5736-1",
    "Altitude": "AN 5760-4B",
    "Climb": "AN 5825-1",
    "TurnBank": "AN 5820-1",
    "Clock": "AN 5743-1",
    "Rpm": "AN 5530-2",
    "Boost": "AN 5770-2",
    "Coolant": "AN 5790-6",
    "OilTemp": "AN 5795-6",
    "OilPress": "AN 5772-2",
    "FuelPress": "AN 5772-3",
    "FuelQty": "AN 5772-4",
    "Suction": "AN 5771-1",
    "Hydraulic": "AN 5771-4",
}

B26_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ("MARTIN B-26B-25-MA · FLAK-BAIT", "2x R-2800-43 · VNE 350 MPH · 44 IN HG", 7.31, "yellow"),
    "Pedestal": ("R-2800-43 PEDESTAL · GEAR & FLAPS", "THROTTLE · PROP · MIX · FLAP UP/DN", 4.625, "dark"),
    "GearLamps": ("TRICYCLE GEAR", "L  ·  UP  ·  R", 4.27, "dark"),
    "Emergency": ("EMERGENCY LANDING GEAR & BRAKES", "USE AFTER MAIN SYSTEM FAILURE · HAND PUMP", 3.40, "red"),
    "Blower": ("BLOWER · OIL COOLER · CARB AIR", "LOW / HIGH  ·  OPEN / CLOSED  ·  COLD / HOT", 4.80, "dark"),
    "Overhead": ("MAGNETOS · STARTER · COMPASS", "LEFT / RIGHT · MESH · SWITCHES", 5.20, "dark"),
    "Radio": ("INTERPHONE & COMMAND RADIO", "CALL · COMMAND · VHF · INTER", 4.20, "dark"),
    "BombTable": ("BOMB DROPPING CLEARANCE TABLE", "STA 1-2 · ANGLE-DEG · 100-500 LB GP", 1.35, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(B26_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(B26_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, len(ATLAS_SLOTS)


def _draw_radial_bezel_shadow(tile, c: float) -> None:
    px = tile.load()
    inv_c = 1.0 / c
    for yy in range(ART_PX):
        dy = (yy - c) * inv_c
        dy2 = dy * dy
        for xx in range(ART_PX):
            dx = (xx - c) * inv_c
            r = math.sqrt(dx * dx + dy2)
            shade = (1.0 - 0.48 * min(1.0, (r - 0.74) / 0.26) ** 2) if r > 0.74 else (1.0 + 0.04 * (1.0 - r / 0.74))
            bezel_dir = max(0.0, (-dx * 0.35 - dy * 0.85))
            if r > 0.80:
                shade *= 1.0 - 0.22 * min(1.0, (r - 0.80) / 0.20) * bezel_dir
            r0, g0, b0 = px[xx, yy]
            px[xx, yy] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_b26b_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 Martin B-26B dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (20, 22, 20))
    fonts = {s: load_font(s) for s in (14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    luminous = {"Airspeed", "Horizon", "Climb", "Altitude", "AltitudeThousands", "Direction", "Compass", "TurnBank", "Clock", "Rpm", "Boost"}

    for idx, (name, spec) in enumerate(B26_DIALS.items()):
        rng = random.Random(idx * 197 + 2626)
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
        ink = (236, 240, 200) if name in luminous else (228, 228, 212)
        muted = (172, 176, 148) if name in luminous else (164, 166, 152)
        label, unit, marks, angles, divisions = spec
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 52), width=2)

        for a0, a1, col in B26_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                fsize = 20 if name == "RadioDial" else (24 if len(marks) >= 9 else (28 if len(marks) >= 8 else (32 if len(marks) <= 6 else 28)))
                draw.text(dial_pt(angle, 150), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle and divisions > 1:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2) or (divisions == 5 and k == 2)
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, 198 if is_half else 208)),
                            fill=ink if is_half else muted,
                            width=4 if is_half else 3,
                        )

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "TurnBank"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 50, 48), outline=(82, 86, 82), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 16), width=2)

        if label and name not in {"TurnBank", "Clock"}:
            f_lbl = fonts[20 if len(label) > 13 else (24 if len(label) > 9 else 28)]
            draw.text((c, 194 if "Trim" in name else 186), label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name not in {"TurnBank", "Clock"}:
            draw.text((c, 326), unit, font=fonts[20], fill=muted, anchor="mm")
        if name in USAAF_AN_CODES:
            draw.text((c, 404), USAAF_AN_CODES[name], font=fonts[16], fill=(122, 126, 114), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                draw.line((dial_pt(ang, 214), dial_pt(ang, 184 if ang == 0 else 194)), fill=ink, width=6 if ang in (-30, 0, 30) else 4)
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
            draw.line((c, c + 18, c, 94), fill=ink, width=10)
            draw.ellipse((c - 20, c - 20, c + 20, c + 20), fill=(36, 38, 36), outline=ink, width=4)
        elif name == "Altitude":
            draw.rounded_rectangle((c + 54, c - 26, c + 146, c + 26), radius=8, fill=(28, 32, 30), outline=muted, width=3)
            draw.text((c + 100, c), "29.92", font=fonts[20], fill=ink, anchor="mm")
        elif name == "FlapPos":
            # Characteristic Marauder shoulder-wing silhouette (`t27m35s_flap_position_indicator.jpg`)
            draw.line((c - 108, c + 10, c + 108, c + 10), fill=ink, width=8)
            draw.ellipse((c - 24, c - 36, c + 24, c + 44), outline=ink, width=5)
            draw.text((c - 90, c + 64), "L", font=fonts[24], fill=muted, anchor="mm")
            draw.text((c + 90, c + 64), "R", font=fonts[24], fill=muted, anchor="mm")
        elif name == "RadioDial":
            draw.ellipse((c - 160, c - 160, c + 160, c + 160), outline=(196, 174, 78), width=4)
            draw.line((c, 58, c, 240), fill=(214, 58, 42), width=5)
            draw.ellipse((c - 22, c - 22, c + 22, c + 22), fill=(42, 46, 44), outline=ink, width=3)
        elif name == "PDI":
            draw.line((c - 118, c, c + 118, c), fill=muted, width=4)
            draw.line((c, c - 118, c, c + 118), fill=muted, width=4)
            draw.ellipse((c - 12, c - 12, c + 12, c + 12), fill=(228, 178, 52))
        elif name in {"OilPress", "FuelPress"}:
            # Dual L / R parked pointers (`AN 01-35EB-1 Fig. 55`)
            for tag_l, ang_l in (("L", 22.0), ("R", 29.0)):
                px1, py1 = dial_pt(ang_l, 170)
                px0, py0 = dial_pt(ang_l + 180, 32)
                draw.line((px0, py0, px1, py1), fill=ink, width=6)
                draw.text(dial_pt(ang_l, 128), tag_l, font=fonts[18], fill=ink, anchor="mm")
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)
        elif name in {"CowlFlap", "FuelFront", "FuelRear", "BrakePress", "FreeAir", "CarbAir", "Suction", "Hydraulic", "Clock"}:
            if name == "Clock":
                draw.text((c, 168), "USAAF", font=fonts[20], fill=muted, anchor="mm")
                for ang_c, rad_c, wid_c in ((302.0, 124, 10), (58.0, 174, 7)):
                    draw.line((dial_pt(ang_c + 180, 26), dial_pt(ang_c, rad_c)), fill=ink, width=wid_c)
            else:
                ang_p = {"CowlFlap": 42.0, "FuelFront": 68.0, "FuelRear": 70.0, "BrakePress": 40.0,
                         "FreeAir": 0.0, "CarbAir": -4.0, "Suction": -26.0, "Hydraulic": 44.0}[name]
                draw.line((dial_pt(ang_p + 180, 34), dial_pt(ang_p, 170)), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    for name, (l1, l2, aspect, style) in B26_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg = {"dark": (22, 24, 22), "red": (126, 26, 22), "yellow": (176, 138, 28)}[style]
        fg1, fg2, brd = {
            "dark": ((236, 234, 214), (186, 188, 176), (154, 156, 148)),
            "red": ((248, 242, 230), (228, 212, 200), (224, 206, 194)),
            "yellow": ((20, 22, 20), (38, 36, 24), (52, 46, 28)),
        }[style]
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)

        def _fit_font(text: str, start_px: int, max_w: float):
            sz = start_px
            while sz > 12:
                f = load_font(sz)
                bbox = d.textbbox((0, 0), text, font=f)
                if (bbox[2] - bbox[0]) <= max_w:
                    return f
                sz -= 2
            return load_font(12)

        f1 = _fit_font(l1, max(18, int(h_px * 0.30)), w_px - 80)
        f2 = _fit_font(l2, max(14, int(h_px * 0.21)), w_px - 80)
        d.text((w_px * 0.5, h_px * 0.34), l1, font=f1, fill=fg1, anchor="mm")
        d.line((36, h_px * 0.56, w_px - 36, h_px * 0.56), fill=brd, width=2)
        d.text((w_px * 0.5, h_px * 0.76), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(load_font, (w_px, h_px), l1, l2, bg, fg1, brd)
        paste_tile(slot, letterbox_square(strip, bg))

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize Flak-Bait calibrated matte black crinkle/frames, muted Dull Dark Green,
    olive-brown diamond-quilted sidewall padding, worn dark floor tread, plywood, alloy,
    leather, and rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19440626)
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

    crinkle_h = 0.56 * _tile_noise(168) + 0.32 * _tile_noise(96) + 0.18 * _tile_noise(32)
    crinkle_alb = np.stack([
        np.clip(28 + crinkle_h * 18, 14, 48),
        np.clip(30 + crinkle_h * 18, 15, 50),
        np.clip(29 + crinkle_h * 18, 15, 49),
    ], axis=-1).astype(np.uint8)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.4)
    crinkle_orm = np.stack([np.full((n, n), 255), np.clip(182 + crinkle_h * 28, 138, 228), np.full((n, n), 16)], axis=-1).astype(np.uint8)

    # Muted Dull Dark Olive Green structural framing/bulkheads
    paint_h = 0.40 * _tile_noise(64) + 0.35 * _tile_noise(24) + 0.25 * _tile_noise(12)
    paint_alb = np.stack([
        np.clip(58 + paint_h * 16, 38, 82),
        np.clip(68 + paint_h * 18, 46, 94),
        np.clip(48 + paint_h * 14, 32, 68),
    ], axis=-1).astype(np.uint8)
    paint_nrm = _height_to_normal(paint_h, 1.15)
    paint_orm = np.stack([np.full((n, n), 255), np.clip(168 + paint_h * 24, 128, 208), np.full((n, n), 28)], axis=-1).astype(np.uint8)

    # Dark charcoal/black canopy & yoke framing (`Flak-Bait`)
    frame_h = 0.30 * _tile_noise(96) + 0.45 * _tile_noise(28) + 0.25 * _tile_noise(12)
    frame_alb = np.stack([
        np.clip(34 + frame_h * 12, 20, 52),
        np.clip(36 + frame_h * 12, 22, 54),
        np.clip(35 + frame_h * 12, 21, 53),
    ], axis=-1).astype(np.uint8)
    frame_nrm = _height_to_normal(frame_h, 1.2)
    frame_orm = np.stack([np.full((n, n), 255), np.clip(142 + frame_h * 24, 108, 182), np.full((n, n), 44)], axis=-1).astype(np.uint8)

    # Warm olive-brown diamond-quilted sidewall padding (`Flak-Bait` & `B-26G`)
    u_q = (xx + yy) * (math.tau * 6.0 / n)
    v_q = (xx - yy) * (math.tau * 6.0 / n)
    quilt_h = -0.35 * np.abs(np.sin(u_q * 0.5)) - 0.35 * np.abs(np.sin(v_q * 0.5)) + 0.30 * _tile_noise(48)
    quilt_alb = np.stack([
        np.clip(84 + quilt_h * 22, 52, 112),
        np.clip(74 + quilt_h * 20, 44, 98),
        np.clip(56 + quilt_h * 16, 34, 78),
    ], axis=-1).astype(np.uint8)
    quilt_nrm = _height_to_normal(quilt_h, 3.0)
    quilt_orm = np.stack([np.full((n, n), 255), np.clip(218 - quilt_h * 22, 178, 246), np.full((n, n), 2)], axis=-1).astype(np.uint8)

    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0 - 0.5
    alloy_h = 0.60 * streak + 0.30 * _tile_noise(128) + 0.10 * _tile_noise(24)
    alloy_alb = np.stack([
        np.clip(154 + alloy_h * 26, 112, 194),
        np.clip(158 + alloy_h * 26, 116, 198),
        np.clip(155 + alloy_h * 26, 112, 195),
    ], axis=-1).astype(np.uint8)
    alloy_nrm = _height_to_normal(alloy_h, 1.4)
    alloy_orm = np.stack([np.full((n, n), 255), np.clip(88 + alloy_h * 26, 56, 132), np.full((n, n), 214)], axis=-1).astype(np.uint8)

    leather_h = 0.55 * _tile_noise(128) + 0.30 * _tile_noise(48) + 0.15 * _tile_noise(16)
    leather_alb = np.stack([
        np.clip(46 + leather_h * 16, 26, 70),
        np.clip(33 + leather_h * 12, 18, 52),
        np.clip(24 + leather_h * 10, 14, 42),
    ], axis=-1).astype(np.uint8)
    leather_nrm = _height_to_normal(leather_h, 2.5)
    leather_orm = np.stack([np.full((n, n), 255), np.clip(182 + leather_h * 28, 142, 224), np.full((n, n), 6)], axis=-1).astype(np.uint8)

    rib = 0.40 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.40 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_alb = np.stack([
        np.clip(32 + rub_h * 10, 18, 48),
        np.clip(34 + rub_h * 10, 20, 50),
        np.clip(33 + rub_h * 10, 19, 49),
    ], axis=-1).astype(np.uint8)
    rub_nrm = _height_to_normal(rub_h, 2.4)
    rub_orm = np.stack([np.full((n, n), 255), np.clip(212 - rub_h * 18, 176, 244), np.full((n, n), 6)], axis=-1).astype(np.uint8)

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_alb, crinkle_nrm, crinkle_orm),
        ("green", paint_alb, paint_nrm, paint_orm),
        ("frame", frame_alb, frame_nrm, frame_orm),
        ("quilt", quilt_alb, quilt_nrm, quilt_orm),
        ("alloy", alloy_alb, alloy_nrm, alloy_orm),
        ("leather", leather_alb, leather_nrm, leather_orm),
        ("rubber", rub_alb, rub_nrm, rub_orm),
    ):
        p_a, p_n, p_o = str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png")
        Image.fromarray(alb, "RGB").save(p_a)
        Image.fromarray(nrm, "RGB").save(p_n)
        Image.fromarray(orm, "RGB").save(p_o)
        out[key] = (p_a, p_n, p_o)
    return out


# ---------------------------------------------------------------------------
# Exterior LOD0 BVH & Unified CanopyGlass Extraction
# ---------------------------------------------------------------------------


def _compute_inward_inset(verts: list[Vector], amount: float = 0.0045) -> list[Vector]:
    out = []
    for p in verts:
        ctr = Vector((0.0, max(1.35, min(2.60, p.y)), 0.80))
        rad = p - ctr
        if rad.length > 0.02:
            out.append(ctr + rad * ((rad.length - amount) / rad.length))
        else:
            out.append(p.copy())
    return out


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import b26b_lod0.glb to extract ExteriorStatic, ExteriorGlass, and ExteriorCockpitFrame BVHs."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    skin_obj = bpy.data.objects.get("ExteriorStatic")
    glass_obj = bpy.data.objects.get("ExteriorGlass")
    frame_obj = bpy.data.objects.get("ExteriorCockpitFrame")
    if skin_obj is None or glass_obj is None:
        raise RuntimeError(f"{exterior_path} is missing ExteriorStatic or ExteriorGlass")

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

    gm = glass_obj.matrix_world
    g_raw = [gm @ v.co for v in glass_obj.data.vertices]
    g_inset = _compute_inward_inset(g_raw, amount=0.0045)
    g_faces = [tuple(p.vertices) for p in glass_obj.data.polygons]

    return {
        "air_bvh": bvh_for([skin_obj]),
        "glass_bvh": bvh_for([glass_obj]),
        "hull_bvh": bvh_for([skin_obj, glass_obj, frame_obj]),
        "glass_verts": [(v.x, v.y, v.z) for v in g_inset],
        "glass_faces": g_faces,
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree) -> float:
    y_q = max(1.30, min(3.15, y))
    hit2, _, _, _ = hull_bvh.ray_cast(Vector((1.35, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.32)
    if hit2 is not None and 0.04 < abs(hit2.x) < 1.25:
        return abs(hit2.x)
    hit, _, _, _ = hull_bvh.ray_cast(Vector((0.02, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.35)
    if hit is not None and 0.04 < abs(hit.x) < 1.25:
        return abs(hit.x)
    return 0.78


def hull_top_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    y_q = max(1.30, min(3.15, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 2.00)), Vector((0.0, 0.0, -1.0)), 1.80)
    if hit is not None and hit.z > 0.40:
        return float(hit.z)
    return 1.25


def _clamp_inside_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.022) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = hull_outer_x(y, z, hull_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Martin B-26B Marauder Cockpit Context
# ---------------------------------------------------------------------------


class MarauderShowcaseCockpit:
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
        quilt_alb, quilt_nrm, quilt_orm = surface_maps["quilt"]
        alloy_alb, alloy_nrm, alloy_orm = surface_maps["alloy"]
        leather_alb, leather_nrm, leather_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        self.mat = {
            "panel": image_material("B26PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm),
            "blind": image_material("B26BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm),
            "subpanel": image_material("B26SubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm),
            "paint": image_material("B26OlivePaint", green_alb, green_nrm, uv_scale=2.4, orm_path=green_orm),
            "frame": image_material("B26DarkFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm),
            "flange": material("B26FrameFlange", (.022, .024, .022), .42, .22),
            "quilt": image_material("B26QuiltSoundproof", quilt_alb, quilt_nrm, uv_scale=2.4, orm_path=quilt_orm),
            "floor": material("B26FloorTread", (.018, .019, .018), .84, .04),
            "plywood": material("B26CopilotPlywood", (.062, .064, .036), .76, .02),
            "alloy": image_material("B26BrushedAlloy", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm),
            "steel": material("B26GunmetalSteel", (.20, .21, .20), .38, .78),
            "fastener": material("B26Fasteners", (.30, .31, .29), .38, .72),
            "black": material("B26Bakelite", (.016, .016, .015), .38, .03),
            "crawlway": material("B26CrawlwayDark", (.010, .011, .010), .90, .02),
            "brass": material("B26Brass", (.42, .26, .080), .36, .84),
            "copper": material("B26Copper", (.44, .19, .088), .40, .80),
            "oxide": material("B26OxidePrimer", (.140, .060, .040), .56, .18),
            "red": material("B26Red", (.46, .034, .020), .38, .05),
            "yellow": material("B26Yellow", (.74, .48, .030), .42, .02),
            "cushion": material("B26OchreCushion", (.58, .33, .032), .78, .0),
            "green": material("B26GreenLamp", (.065, .210, .088), .32, .04),
            "blue": material("B26PropBlue", (.048, .148, .340), .38, .08),
            "optic": material("B26BlueOptic", (.048, .096, .155), .16, .24),
            "lamp_dome": material("B26DomeFrost", (.52, .50, .44), .26, .04),
            "leather": leather_mat if False else leather_alb and image_material("B26Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm),
            "canvas": material("B26TanCanvas", (.36, .27, .12), .88, .0, double_sided=True),
            "webbing": material("B26Webbing", (.22, .22, .13), .88, .0, double_sided=True),
            "rubber": image_material("B26Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm),
            "ink": material("B26Needle", (.86, .84, .64), .48, .04),
            "refl_edge": material("B26ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("B26SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("B26DialAtlas", atlas_path, roughness=.64, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "sun_filter", "refl_edge", "dial"}:
                continue
            self._wire_vertex_ao(mat)

    @staticmethod
    def _wire_vertex_ao(mat: bpy.types.Material) -> None:
        if not mat.use_nodes:
            return
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        bsdf = nodes.get("Principled BSDF")
        if bsdf is None:
            return
        vcol = nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = "Color"
        mix = nodes.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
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
            kind = ("needle" if name.startswith("Needle") else "rotor" if name in {"DirectionCard", "CompassCard"} else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        return placard_uv_corners(B26_PLACARDS[slot_key][2])

    def bevel(self, obj: bpy.types.Object, width: float):
        if width > 0:
            mod = obj.modifiers.new("Bevel", "BEVEL")
            mod.width, mod.segments, mod.limit_method = width, 2, "ANGLE"
            mod.angle_limit = math.radians(35)
        return obj

    def box(self, name: str, xyz, size, mat_key: str, edge: float = .003, rotation=(0, 0, 0), smooth: bool = False):
        obj = self.bevel(box(name, xyz, size, self.group, self.mat[mat_key], rotation=rotation), edge)
        if smooth:
            for p in obj.data.polygons:
                p.use_smooth = True
        return obj

    def rod(self, name: str, a, b, r: float, mat_key: str, n: int = 12):
        return cylinder_between(name, a, b, r, self.group, self.mat[mat_key], vertices=n)

    def strip(self, name: str, a, b, w: float, d: float, mat_key: str):
        va, vb = Vector(a), Vector(b)
        mid = (va + vb) * .5
        axis = (vb - va).normalized()
        up = Vector((0, 0, 1)) if abs(axis.z) < .9 else Vector((0, 1, 0))
        side = axis.cross(up).normalized()
        up = side.cross(axis).normalized()
        obj = self.box(name, mid, (w, d, (vb - va).length), mat_key, min(w, d) * .12)
        obj.rotation_euler = side.to_track_quat("X", "Z").to_euler()
        m = obj.matrix_world.to_3x3()
        m.col[0], m.col[1], m.col[2] = side, up, axis
        obj.rotation_euler = m.to_euler()
        return obj

    def tube(self, name: str, points, r: float, mat_key: str, res: int = 4):
        return tube_from_points(name, points, r, self.group, self.mat[mat_key], resolution=res)

    def disk(self, name: str, xyz, r: float, depth: float, mat_key: str, n: int = 24, axis=(0, 1, 0)):
        return cylinder(name, xyz, r, depth, self.group, self.mat[mat_key], axis=axis, vertices=n)

    def plate(self, name: str, xz, y: float, depth: float, mat_key: str, edge: float = .0025):
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        return self.bevel(self.mesh(name, [(x, y + off, z) for off in (0, depth) for x, z in xz], faces, mat_key), edge)

    def canted_plate(self, name: str, xz, y_ref: float, depth: float, mat_key: str, edge: float = .0025):
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        return self.bevel(
            self.mesh(name, [(x, _panel_y_at(z, y_ref) + off, z) for off in (0, depth) for x, z in xz], faces, mat_key),
            edge,
        )

    def swept_section(self, name: str, points, profile_2d, inward_fn, mat_key: str, split_deg: float = 28.0,
                      flange_mat: str | None = None, flange_edges: tuple[int, ...] = ()):
        pts = [Vector(p) for p in points]
        n_pts, n_prof = len(pts), len(profile_2d)
        verts = []
        prev_v = None
        for i, p in enumerate(pts):
            t = (pts[1] - pts[0]) if i == 0 else ((pts[-1] - pts[-2]) if i == n_pts - 1 else (pts[i + 1] - pts[i - 1]))
            t = t.normalized() if t.length > 1e-6 else Vector((0.0, 1.0, 0.0))
            inw = Vector(inward_fn(p))
            v = inw - t * inw.dot(t)
            v = (prev_v if prev_v is not None else Vector((0.0, 0.0, -1.0))) if v.length < 1e-6 else v.normalized()
            if prev_v is not None and v.dot(prev_v) < 0.0:
                v = -v
            prev_v = v
            u = t.cross(v).normalized()
            v = u.cross(t).normalized()
            for pu, pv in profile_2d:
                verts.append(tuple(p + u * pu + v * pv))
        faces = [(i * n_prof + j, i * n_prof + (j + 1) % n_prof, (i + 1) * n_prof + (j + 1) % n_prof, (i + 1) * n_prof + j)
                 for i in range(n_pts - 1) for j in range(n_prof)]
        faces.append(tuple(range(n_prof - 1, -1, -1)))
        base_last = (n_pts - 1) * n_prof
        faces.append(tuple(base_last + j for j in range(n_prof)))
        obj = self.mesh(name, verts, faces, mat_key, smooth=True, split_deg=split_deg)
        if flange_mat is not None and flange_edges:
            obj.data.materials.append(self.mat[flange_mat])
            flange_set, n_strip = set(flange_edges), (n_pts - 1) * n_prof
            for idx, poly in enumerate(obj.data.polygons):
                if idx < n_strip and (idx % n_prof) in flange_set:
                    poly.material_index = 1
        return obj

    def screw(self, p, r: float = .0030, axis=(0, -1, 0), mat_key: str = "fastener"):
        self.disk("Screw head", p, r, .0020, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0011
        self.rod("Recessed slot", center - along * r * .55, center + along * r * .55, .00040, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0022, mat_key: str = "fastener"):
        axis = Vector(normal).normalized()
        u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < .9 else Vector((1, 0, 0))).normalized()
        v = axis.cross(u)
        rings = [(1.0, 0.0), (.78, .35), (.32, .52)]
        n = 8
        verts = [Vector(p) + radius * (h * axis + rr * (math.cos(a) * u + math.sin(a) * v))
                 for rr, h in rings for a in (math.tau * i / n for i in range(n))]
        faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                 for i in range(len(rings) - 1) for j in range(n)] + [tuple((len(rings) - 1) * n + i for i in range(n))]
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
        return [(r * math.cos(math.tau * i / segments), y, r * math.sin(math.tau * i / segments)) for i in range(segments)]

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

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float, tilt_deg: float = 0.0, name: str | None = None):
        rad = math.radians(tilt_deg)
        ct, st = math.cos(rad), math.sin(rad)
        self.box(f"{name or key} placard backing", (x, y + .0024 * ct, z - .0024 * st), (w + .004, .0035, h + .004), "steel", .0008, rotation=(-rad, 0, 0))
        hw, hh = w * 0.5, h * 0.5
        pts = [(x - hw, y - hh * st, z - hh * ct), (x + hw, y - hh * st, z - hh * ct),
               (x + hw, y + hh * st, z + hh * ct), (x - hw, y + hh * st, z + hh * ct)]
        return self.badge(name or key, pts, key=key)

    def placard_side(self, key: str, x: float, y: float, z: float, w_y: float, h_z: float, normal_x: float, name: str | None = None):
        self.box(f"{name or key} placard backing", (x - normal_x * .0022, y, z), (.0035, w_y + .004, h_z + .004), "steel", .0008)
        hy, hz = w_y * 0.5, h_z * 0.5
        if normal_x > 0:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(name or key, pts, key=key)

    def placard_console(self, key: str, x: float, y: float, z: float, len_y: float, depth_x: float, side: int, name: str | None = None):
        self.box(f"{name or key} placard backing", (x, y, z - .0022), (depth_x + .004, len_y + .004, .0035), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        if side < 0:
            pts = [(x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z), (x - hx, y - hy, z)]
        elif side > 0:
            pts = [(x - hx, y + hy, z), (x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z)]
        else:
            pts = [(x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z)]
        return self.badge(name or key, pts, key=key)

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
                vx, _, vz = obj.data.vertices[obj.data.loops[li].vertex_index].co
                u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
                uv[li].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0014):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r), (0, .93 * r), (-width, .54 * r)]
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
            sy, cr = math.copysign(abs(sp) ** 0.72, sp), abs(cp) ** 0.72
            for j in range(n_u):
                th = math.tau * j / n_u
                verts.append((cx + rx * cr * math.cos(th), cy + ry * sy, cz + rz * cr * math.sin(th)))
        faces = [(i * n_u + j, i * n_u + (j + 1) % n_u, (i + 1) * n_u + (j + 1) % n_u, (i + 1) * n_u + j)
                 for i in range(n_v - 1) for j in range(n_u)]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action: str | None = None,
                   tile: str | None = None, flange_mat: str = "frame", axis_dir: str = "-Y"):
        tile_key = tile or name
        self.box(f"{name} flange", (x, y + .007, z), (r * 2.08, .010, r * 2.08), flange_mat, min(.005, r * .16))
        profile = [(1.10, .004), (1.10, -.005), (1.06, -.009), (1.02, -.0125), (0.98, -.0135), (.91, -.009), (.87, -.003)]
        n = 28
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in self.circle(rr * r, y + off, n)]
        obj = self.mesh(
            f"{name} bezel", verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            "black", True,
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
        elif action == "dual":
            self.needle(f"Needle{name}Left", (x, y - .0095, z), .88 * r, .0013)
            self.needle(f"Needle{name}Right", (x, y - .0115, z), .80 * r, .0012)
            self.disk("Pointer boss", (x, y - .013, z), .0034, .0022, "black", 14)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .88 * r)
            self.disk("Pointer boss", (x, y - .012, z), .0034, .0022, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "B26DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "B26DialAtlas") -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == atlas_mat_name), -1)
        col_attr = data.color_attributes.get("Color") or data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.46, min(1.0, uv2_data[li].uv[0] * 1.06))
                base = li * 4
                rgba[base], rgba[base + 1], rgba[base + 2], rgba[base + 3] = ao, ao, ao, 1.0
        col_attr.data.foreach_set("color", rgba)

    def audit_cards(self) -> None:
        """Fail the build on any back-facing, mirrored, upside-down or stretched card."""
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        audit_cards(self.cards, pilot_eye_blender(CARD_AUDIT_ID), CARD_AUDIT_ID)

    def verify_against_exterior(self, ext: dict) -> None:
        hull_bvh = ext["hull_bvh"]
        refl = bpy.data.objects.get("ReflectorPane")
        if refl is not None:
            pts = [refl.matrix_world @ v.co for v in refl.data.vertices]
            ctr = sum(pts, Vector((0, 0, 0))) / len(pts)
            print(f"ReflectorPane sightline offset: lateral={abs(ctr.x - PILOT_EYE[0]) * 1000:.2f} mm, vertical={abs(ctr.z - PILOT_EYE[2]) * 1000:.2f} mm")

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

        animated_nodes: dict[str, bpy.types.Object] = {}
        animated_pivots: dict[str, Vector] = {}
        animated_parts: set[bpy.types.Object] = set()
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
            animated_parts.add(joined)

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o not in self.live and o not in animated_parts],
            self.group,
        )
        bpy.context.view_layer.objects.active = structure
        for mod in list(structure.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bake_contact_ao(structure)
        self._bake_vertex_ao(structure)

        triangles = sum(len(o.data.loop_triangles) for o in self.group.objects if (o.data.calc_loop_triangles() or True))
        surfaces = sum(len(o.data.materials) for o in self.group.objects)
        print(f"B-26B Marauder cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Watertight Tub, Forward Nose Passage, Aft Bulkhead, Yellow-Ochre Seats,
# Outboard Martin Gooseneck Control Columns & Animated Rudder Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: MarauderShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. Quilted Olive-Brown Lower Flight-Deck Tub Shell (Y = 1.36 .. 2.94, Z <= 0.825)
    ys = [AFT_BULKHEAD_Y + i * (FWD_FIREWALL_Y - AFT_BULKHEAD_Y) / 22 for i in range(23)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        z_hi = 0.892 if y <= 2.74 else max(0.845, 0.892 - (y - 2.74) * 0.14)
        z_levels = [FLOOR_Z - 0.024, FLOOR_Z + 0.06, 0.50, 0.66, z_hi]
        pts = [(0.0, y, FLOOR_Z - 0.032)]
        for idx_z, z in enumerate(z_levels):
            inset = 0.018 if idx_z == len(z_levels) - 1 else 0.028
            ox = min(hull_outer_x(y, min(0.84, z), hull_bvh), hull_outer_x(y, min(0.84, z + 0.02), hull_bvh))
            px, py, pz = _clamp_inside_hull(max(0.32, ox - inset), y, z, hull_bvh, margin=inset)
            tz = hull_top_z(px, py, hull_bvh)
            if pz > tz - 0.018:
                pz = tz - 0.018
                px, py, pz = _clamp_inside_hull(min(px, hull_outer_x(py, pz, hull_bvh) - inset), py, pz, hull_bvh, margin=inset)
            pts.append((px, py, pz))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        rings.append([(-x, yy, z) for x, yy, z in reversed(sb[1:])] + sb)
    c.skin("Flight deck cockpit tub shell", rings, "paint", thickness=0.006, smooth=True)

    # 2. Forward Nose Firewall (`Y = 2.93`) with OPEN Starboard Bombardier Nose Passage (`X > +0.34 m`)
    fwd_y = FWD_FIREWALL_Y - 0.015
    z_f2 = min(0.848, hull_top_z(0.0, fwd_y + 0.014, hull_bvh) - 0.024)
    ox_f0 = min(hull_outer_x(fwd_y - 0.012, FLOOR_Z, hull_bvh), hull_outer_x(fwd_y + 0.014, FLOOR_Z, hull_bvh)) - 0.022
    ox_f1 = min(hull_outer_x(fwd_y - 0.012, 0.580, hull_bvh), hull_outer_x(fwd_y + 0.014, 0.580, hull_bvh)) - 0.022
    ox_f2 = min(hull_outer_x(fwd_y - 0.012, z_f2, hull_bvh), hull_outer_x(fwd_y + 0.014, z_f2, hull_bvh)) - 0.026
    while ox_f2 > 0.25 and hull_top_z(ox_f2, fwd_y + 0.014, hull_bvh) < z_f2 + 0.022:
        ox_f2 -= 0.016
    c.plate("Forward port nose bulkhead", [
        (-ox_f0, FLOOR_Z - 0.010), (0.310, FLOOR_Z - 0.010),
        (0.310, z_f2), (-ox_f2, z_f2), (-ox_f1, 0.580),
    ], fwd_y, .016, "paint", .003)
    # Recessed dark starboard nose passage doorway (`X = +0.32..+0.78 m`, `Flak-Bait 00239`)
    c.plate("Forward starboard passage recess", [
        (0.310, FLOOR_Z - 0.010), (ox_f0, FLOOR_Z - 0.010),
        (ox_f1, 0.580), (ox_f2, z_f2), (0.310, z_f2),
    ], fwd_y, .014, "crawlway", .002)
    c.box("Forward nose junction box", (0.420, 2.830, 0.500), (.115, .140, .200), "paint", .005)
    c.box("Forward nose junction lid", (0.358, 2.830, 0.500), (.010, .122, .182), "frame", .002)

    # 3. Compact Forward Matte-Black Glare Shield (`Y = _panel_y_at(z_brow) .. +0.145`, flush behind canted panel arch!)
    ox_b2 = min(0.620, hull_outer_x(_panel_y_at(0.900), 0.900, hull_bvh) - 0.044)
    coaming_xs = [-ox_b2 + (0.320 + ox_b2) * (j / 14.0) for j in range(15)]

    def _brow_z_at(x: float) -> float:
        if x < -0.430:
            u = max(0.0, min(1.0, (x + ox_b2) / max(0.02, ox_b2 - 0.430)))
            return 0.900 + (1.018 - 0.900) * u
        if x < -0.180:
            return 1.018 + (1.040 - 1.018) * ((x + 0.430) / 0.250)
        if x <= 0.140:
            return 1.040
        return 1.040 + (1.020 - 1.040) * min(1.0, (x - 0.140) / 0.195)

    cowl_rings = []
    for it in range(4):
        t = it / 3.0
        row = []
        for x0 in coaming_xs:
            z_brow = _brow_z_at(x0) - 0.002
            cy_start = _panel_y_at(z_brow, PANEL_Y) + 0.004
            cy = cy_start + (2.546 - cy_start) * t
            xt = x0 * (1.0 - 0.06 * t) if x0 < 0.0 else min(x0, 0.320 - 0.02 * t)
            z_rear = min(z_brow - 0.065, 0.875)
            tz = hull_top_z(xt, cy, hull_bvh)
            z_p = min(z_brow * (1.0 - t) + z_rear * t, tz - 0.026)
            row.append(_clamp_inside_hull(xt, cy, z_p, hull_bvh, margin=0.036))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.004, smooth=True)

    # 4. Aft Bulkhead & Dual Companionway (`Y = AFT_BULKHEAD_Y = 1.360`)
    y_aft = AFT_BULKHEAD_Y
    aft_sb = [(max(0.14, hull_outer_x(y_aft, z, hull_bvh) - 0.028), z) for z in (FLOOR_Z - 0.016, 0.50, 0.70, 0.86, 1.02, 1.12)]
    x_arch_max = aft_sb[-1][0]
    for k in range(1, 9):
        xk = x_arch_max * (1.0 - k / 8.0)
        zk = min(1.345, hull_top_z(xk, y_aft, hull_bvh) - 0.016)
        aft_sb.append((xk, zk))
    c.plate("Aft radio bulkhead", [(-x, z) for x, z in reversed(aft_sb[:-1])] + aft_sb, y_aft, .024, "paint", .004)
    c.box("Aft radio access hatch", (0.0, y_aft + .028, 0.680), (.290, .022, .680), "frame", .006)
    c.box("Aft radio hatch recess", (0.0, y_aft + .038, 0.680), (.245, .012, .620), "crawlway", .003)
    c.rod("Aft radio grab handle", (-0.105, y_aft + .048, 0.940), (0.105, y_aft + .048, 0.940), .0065, "steel", 12)
    for bx in (-0.54, -0.34, -0.17, 0.17, 0.34, 0.54):
        ox_t = hull_outer_x(y_aft, 0.88, hull_bvh) - 0.036
        if abs(bx) < ox_t:
            c.box("Aft bulkhead stiffener", (bx, y_aft + .028, 0.660), (.020, .018, .660), "paint", .002)

    # Twin Low-Profile Seat-Back Armour & Yellow-Ochre Marauder Cushions (`PILOT_X`, `COPILOT_X`)
    arm_y = 1.460
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.plate(f"{sfx} back armour plate", [
            (sx_seat - 0.165, FLOOR_Z + 0.06), (sx_seat + 0.165, FLOOR_Z + 0.06),
            (sx_seat + 0.165, 0.860), (sx_seat + 0.130, 0.960),
            (sx_seat - 0.130, 0.960), (sx_seat - 0.165, 0.860),
        ], arm_y, .016, "frame", .004)
        for dx in (-0.120, 0.120):
            c.rod(f"{sfx} armour strut", (sx_seat + dx, arm_y, 0.720), (sx_seat + dx, y_aft + 0.024, 0.720), .010, "frame", 12)
        c.box(f"{sfx} leather headrest", (sx_seat, arm_y + .040, 0.940), (.154, .048, .084), "leather", .016, smooth=True)
    _build_bomber_seat(c, PILOT_X, 1.660, FLOOR_Z, 0.340, 0.440, "Pilot")
    _build_bomber_seat(c, COPILOT_X, 1.660, FLOOR_Z, 0.340, 0.440, "Copilot")

    # 5. Quilted Olive-Brown Lower Sidewalls, Ring Formers & Narrow Shelf Ledges (`Flak-Bait`)
    for side in (-1, 1):
        quilt_rings = []
        for qy in (1.40, 1.75, 2.15, 2.52, 2.86):
            row = []
            for qz in (FLOOR_Z + 0.03, 0.48, 0.64, 0.78):
                ox_q = hull_outer_x(qy, qz, hull_bvh) - 0.034
                px, py, pz = _clamp_inside_hull(side * ox_q, qy, min(qz, hull_top_z(side * ox_q, qy, hull_bvh) - 0.028), hull_bvh, margin=0.034)
                row.append((px, py, pz))
            quilt_rings.append(row if side > 0 else list(reversed(row)))
        c.skin(f"Quilted sidewall pad {'R' if side > 0 else 'L'}", quilt_rings, "quilt", thickness=0.010, smooth=False)

        for yf in (1.52, 1.78, 2.04, 2.30, 2.56):
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.50, 0.68, 0.805):
                px, py, pz = _clamp_inside_hull(side * (hull_outer_x(yf, z, hull_bvh) - 0.036), yf, z, hull_bvh, margin=0.036)
                pz = min(pz, hull_top_z(px, py, hull_bvh) - 0.032)
                if rib_pts and pz <= rib_pts[-1][2] + 0.015:
                    continue
                rib_pts.append((px, py, pz))
            c.tube("Fuselage ring former", rib_pts, .0085, "paint", 3)

    # 6. Worn Dark Ribbed Floor + Co-Pilot Painted Plywood Footplate
    floor_rings = []
    for iy in range(16):
        yf = AFT_BULKHEAD_Y + 0.02 + (FWD_FIREWALL_Y - 0.04 - AFT_BULKHEAD_Y) * iy / 15.0
        w = max(0.54, hull_outer_x(yf, FLOOR_Z, hull_bvh) - 0.032)
        floor_rings.append([( (-1.0 + 2.0 * ix / 14.0) * w, yf, FLOOR_Z - 0.003 * (1.0 - abs(-1.0 + 2.0 * ix / 14.0)) ) for ix in range(15)])
    c.skin("Dark tread flight deck floor", floor_rings, "floor", thickness=0.012, smooth=False)
    for x_rib in (-0.54, -0.32, -0.14, 0.14, 0.34, 0.54):
        c.box("Floor stiffener channel", (x_rib, 2.12, FLOOR_Z + .005), (.020, 1.38, .012), "frame", 0.0)
    # Iconic olive-painted plywood footplate under co-pilot's feet (`nm_b26g_cockpit.jpg`)
    c.box("Copilot plywood floorplate", (0.370, 2.14, FLOOR_Z + .011), (.310, .560, .012), "plywood", .002)

    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.box(f"{sfx} rubber heel mat", (sx_seat, 2.38, FLOOR_Z + .014), (.280, .340, .007), "rubber", .002)

    # 7. Animated Cast Rudder Pedals (Pilot live + Co-Pilot static)
    for sx_seat, sfx, is_pilot in ((PILOT_X, "Pilot", True), (COPILOT_X, "Copilot", False)):
        for s, side_tag in ((-1, "Left"), (1, "Right")):
            px = sx_seat + s * 0.105
            ped_start = len(c.group.objects)
            c.rod(f"{sfx} rudder pedal tube", (px, 2.66, FLOOR_Z + 0.016), (px, 2.55, FLOOR_Z + 0.155), .010, "steel", 12)
            c.rod(f"{sfx} toe brake cylinder", (px + s * 0.018, 2.66, FLOOR_Z + 0.016), (px + s * 0.018, 2.545, FLOOR_Z + 0.165), .011, "brass", 12)
            c.plate(f"{sfx} cast rudder pedal", [
                (px - 0.042, FLOOR_Z + 0.115), (px + 0.042, FLOOR_Z + 0.115),
                (px + 0.045, FLOOR_Z + 0.150), (px + 0.036, FLOOR_Z + 0.235),
                (px - 0.036, FLOOR_Z + 0.235), (px - 0.045, FLOOR_Z + 0.150),
            ], 2.54, .014, "alloy", .003)
            for i in range(4):
                c.box(f"{sfx} pedal tread rib", (px, 2.536, FLOOR_Z + 0.130 + i * .022), (.064, .010, .005), "frame", .001)
            if is_pilot:
                c.animated_specs.append((f"RudderPedal{side_tag}", list(c.group.objects)[ped_start:], (px, 2.66, FLOOR_Z + 0.016), None))

    # 8. Signature Outboard Vertical Black Riveted Martin Gooseneck Control Columns (`X = +-0.485 -> +-0.270`)
    _build_martin_gooseneck_yoke(c, PILOT_X, -0.485, 2.060, FLOOR_Z, "Pilot", animate=True)
    _build_martin_gooseneck_yoke(c, COPILOT_X, +0.485, 2.060, FLOOR_Z, "Copilot", animate=False)


def _build_bomber_seat(c: MarauderShowcaseCockpit, x: float, y: float, floor: float,
                       width: float, back_height: float, sfx: str) -> None:
    for s in (-1, 1):
        c.box(f"{sfx} seat rail", (x + s * width * 0.31, y, floor + 0.018), (.032, .36, .032), "steel", .004)
        c.box(f"{sfx} seat pedestal", (x + s * width * 0.31, y - 0.024, floor + 0.068), (.038, .20, .095), "frame", .006)
    c.box(f"{sfx} seat pan", (x, y, floor + 0.128), (width, .300, .048), "paint", .014)
    c.box(f"{sfx} seat cushion", (x, y + 0.008, floor + 0.166), (width * 0.88, .265, .048), "cushion", .016, smooth=True)
    for s in (-1, 1):
        c.box(f"{sfx} seat bolster", (x + s * width * 0.44, y - 0.005, floor + 0.180), (.032, .260, .080), "frame", .010)
        c.box(f"{sfx} seat armrest", (x + s * width * 0.45, y - 0.010, floor + 0.292), (.040, .210, .034), "leather", .012, smooth=True)
    c.box(f"{sfx} seat backrest", (x, y - 0.135, floor + 0.140 + back_height * 0.5), (width, .038, back_height), "frame", .012, (0.10, 0, 0))
    c.box(f"{sfx} seat back cushion", (x, y - 0.108, floor + 0.150 + back_height * 0.5), (width * 0.86, .038, back_height * 0.84), "cushion", .016, (0.10, 0, 0), smooth=True)


def _build_martin_gooseneck_yoke(c: MarauderShowcaseCockpit, hub_x: float, col_x: float,
                                 col_y: float, floor: float, sfx: str, animate: bool) -> None:
    """Signature Flak-Bait outboard vertical black riveted column + cast gooseneck elbow
    curving inboard to the large 3-spoke open-top Martin control wheel."""
    # Static floor socket + pleated tan canvas boot (`Flak-Bait` 00239)
    c.disk(f"{sfx} column floor collar", (col_x, col_y, floor + 0.020), .058, .022, "frame", 20, (0, 0, 1))
    boot_rings = []
    for i in range(9):
        t = i / 8.0
        rr = 0.056 * (1.0 - t) + 0.030 * t + 0.006 * math.sin(t * math.pi * 4.0)
        bz = floor + 0.024 + 0.120 * t
        boot_rings.append([(col_x + rr * math.cos(math.tau * j / 16), col_y + rr * math.sin(math.tau * j / 16), bz) for j in range(16)])
    c.skin(f"{sfx} column canvas boot", [r + [r[0]] for r in boot_rings], "canvas", thickness=0.003, smooth=True)

    obj_start = len(c.group.objects)
    # Outboard vertical riveted black column rising beside the pilot's outer knee (`Z = 0.42..0.72`)
    c.rod(f"{sfx} outboard column", (col_x, col_y, floor + 0.115), (col_x, col_y - 0.015, 0.725), .024, "frame", 18)
    for rz in (0.48, 0.56, 0.64):
        c.disk(f"{sfx} column clamp band", (col_x, col_y - 0.008, rz), .0265, .012, "black", 18, (0, 0, 1))
    # Bolted cast gooseneck elbow curving cleanly INBOARD from `col_x` (+-0.485) -> `hub_x` (+-0.270)
    sign_in = 1.0 if hub_x > col_x else -1.0
    elbow_pts = [
        (col_x, col_y - 0.015, 0.715),
        (col_x + sign_in * 0.020, col_y - 0.018, 0.768),
        (col_x + sign_in * 0.090, col_y - 0.022, 0.785),
        (hub_x - sign_in * 0.030, col_y - 0.026, 0.762),
        (hub_x, col_y - 0.030, 0.755),
    ]
    c.tube(f"{sfx} gooseneck elbow", elbow_pts, .022, "frame", 4)
    c.box(f"{sfx} gooseneck bolt flange", (col_x + sign_in * 0.020, col_y - 0.018, 0.768), (.038, .054, .052), "black", .005)

    # Martin large 3-spoke open-top control wheel (`hub_x, hub_y, hub_z = +-0.270, 1.970, 0.755`)
    hub_y, hub_z = col_y - 0.050, 0.755
    c.disk(f"{sfx} yoke hub", (hub_x, hub_y + 0.012, hub_z), .030, .056, "frame", 22, (0, 1, 0))
    c.disk(f"{sfx} yoke center cap", (hub_x, hub_y - 0.018, hub_z), .020, .008, "black", 20, (0, 1, 0))
    c.disk(f"{sfx} yoke hub rivet ring", (hub_x, hub_y - 0.023, hub_z), .012, .003, "alloy", 16, (0, 1, 0))

    rim_pts = []
    for k in range(27):
        ang = math.radians(-130.0 + 260.0 * k / 26.0)
        rx = 0.145 * math.sin(ang) * (0.94 if abs(ang) > math.radians(105) else 1.0)
        rz = -0.118 * math.cos(ang)
        rim_pts.append((hub_x + rx, hub_y - 0.006, hub_z + 0.020 + rz))
    c.tube(f"{sfx} Martin yoke rim", rim_pts, .0125, "frame", 4)
    c.rod(f"{sfx} yoke bottom spoke", (hub_x, hub_y - 0.004, hub_z - 0.012), (hub_x, hub_y - 0.006, hub_z - 0.098), .010, "frame", 12)
    for s in (-1, 1):
        c.rod(f"{sfx} yoke side spoke", (hub_x + s * 0.020, hub_y - 0.004, hub_z + 0.006),
              (hub_x + s * 0.128, hub_y - 0.006, hub_z + 0.056), .0095, "frame", 12)
        c.tube(f"{sfx} yoke grip", [rim_pts[k] for k in (range(0, 6) if s < 0 else range(21, 27))], .0150, "black", 4)
    c.disk(f"{sfx} gun trigger button", (rim_pts[-1][0], hub_y - 0.008, rim_pts[-1][2] + 0.010), .0075, .010, "red", 14, (0, 0, 1))
    if animate:
        c.animated_specs.append(("ControlColumn", list(c.group.objects)[obj_start:], (col_x, col_y, floor + 0.115), None))


# ---------------------------------------------------------------------------
# Single-Manifold Canopy Glazing, Slim Inner Frames & Dome Cabin Lamp
# ---------------------------------------------------------------------------


def build_canopy(c: MarauderShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    verts = ext["glass_verts"]
    faces = ext["glass_faces"]

    armour_f, quarter_f, hood_f = [], [], []
    for f in faces:
        cy = sum(verts[i][1] for i in f) / len(f)
        cx = sum(abs(verts[i][0]) for i in f) / len(f)
        if cy > 2.45 and cx <= 0.57:
            armour_f.append(f)
        elif cy > 2.34:
            quarter_f.append(f)
        else:
            hood_f.append(f)

    def _emit_pane(name: str, flist: list[tuple[int, ...]]):
        used = sorted({i for f in flist for i in f})
        remap = {old: new for new, old in enumerate(used)}
        pv = [verts[i] for i in used]
        pf = [tuple(remap[i] for i in f) for f in flist]
        obj = c.mesh(name, pv, pf, "glass", smooth=True, split_deg=42.0)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        uv_l = bm.loops.layers.uv.verify()
        for f in bm.faces:
            for loop in f.loops:
                co = loop.vert.co
                loop[uv_l].uv = ((co.x + 1.0) * 0.5, (co.y - 1.30) * 0.55)
        bm.to_mesh(obj.data)
        bm.free()
        c.live.append(obj)
        return obj

    _emit_pane("ArmourPane", armour_f)
    _emit_pane("QuarterPanes", quarter_f)
    _emit_pane("HoodPane", hood_f)

    # Interior dark-frame mullions hugging CanopyGlass (`Inner *`, strictly inset!)
    def _gp(pt):
        return _compute_inward_inset([Vector(pt)], amount=0.0045)[0]

    n_half = 12

    def _smooth_arch(x_end: float, y_end: float, y_mid: float,
                     z_end: float, z_mid: float, py: float, pz: float):
        pts = []
        for k in range(-n_half, n_half + 1):
            u = math.sin((math.pi * 0.5) * (k / n_half))
            au = abs(u)
            pts.append(_gp((
                u * x_end,
                y_mid - (y_mid - y_end) * (au ** py),
                z_mid - (z_mid - z_end) * (au ** pz),
            )))
        return pts

    ws_foot = _smooth_arch(0.785, 2.600, 2.980, 0.855, 0.905, py=2.8, pz=2.8)
    ws_top = _smooth_arch(0.720, 2.340, 2.500, 1.165, 1.332, py=2.8, pz=3.8)
    c_rings = [
        [_gp((-0.785, 2.340, 0.850))] + ws_top + [_gp((0.785, 2.340, 0.850))],
        [_gp((-0.785, 2.050, 0.850))] + _smooth_arch(0.720, 2.050, 2.050, 1.175, 1.355, py=2.8, pz=3.8) + [_gp((0.785, 2.050, 0.850))],
        [_gp((-0.785, 1.750, 0.850))] + _smooth_arch(0.700, 1.750, 1.750, 1.170, 1.360, py=2.8, pz=3.8) + [_gp((0.785, 1.750, 0.850))],
        [_gp((-0.785, 1.350, 0.850))] + _smooth_arch(0.660, 1.350, 1.350, 1.125, 1.245, py=2.8, pz=3.8) + [_gp((0.785, 1.350, 0.850))],
    ]

    rail_prof = [
        (-.008, .000), (.008, .000), (.012, .007), (.008, .016),
        (.0035, .019), (-.0035, .019), (-.008, .016), (-.012, .007),
    ]
    def _inw_fn(p: Vector) -> Vector:
        c_pt = Vector((0.0, max(1.35, min(2.60, p.y)), 0.80))
        d = c_pt - p
        return d.normalized() if d.length > 0.02 else Vector((0.0, 0.0, -1.0))

    shadows = []
    # Main smooth curved header bow, sill, central divider post, outboard corner posts, and aft canopy arches
    # (Real B-26B Marauder curved wraparound windscreen is unbroken from center post to outboard A-pillars,
    # with clear overhead glazing forward of the aft cabin arch at Y=1.750; dome lamp stays anchored on CanopySpineCentre.)
    for m_name, m_pts in (
        ("Inner WindscreenFoot", ws_foot),
        ("Inner WindscreenHeader", ws_top),
        ("Inner WindscreenCentrePost", [ws_foot[n_half], ws_top[n_half]]),
        ("Inner CornerPostL", [ws_foot[0], ws_top[0]]),
        ("Inner CornerPostR", [ws_foot[-1], ws_top[-1]]),
        ("Inner SideSillL", [r[0] for r in reversed(c_rings)] + [ws_foot[0]]),
        ("Inner SideSillR", [ws_foot[-1]] + [r[-1] for r in c_rings]),
        ("Inner CanopyArchMid2", c_rings[2]),
        ("Inner CanopyArchAft", c_rings[3]),
        ("Inner CanopySpineCentre", [r[n_half + 1] for r in c_rings]),
        ("Inner CanopyLongeronL", [r[1] for r in c_rings]),
        ("Inner CanopyLongeronR", [r[-2] for r in c_rings]),
    ):
        c.swept_section(m_name, m_pts, rail_prof, _inw_fn, "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
        shadows.append(c.tube(f"Canopy shadow {m_name}", m_pts, .006, "frame", 2))

    # Signature Flak-Bait circular ribbed overhead cabin lamp on center spine (`0.0, 2.06, 1.344`)
    c.disk("Canopy dome lamp bezel", (0.0, 2.060, 1.344), .030, .010, "frame", 22, (0, 0, 1))
    c.disk("Canopy dome lamp globe", (0.0, 2.060, 1.338), .022, .008, "lamp_dome", 20, (0, 0, 1))

    # Flush watertight sill fairing skirts strictly inside (hull_outer_x, hull_top_z)
    for side, tag in ((-1, "L"), (1, "R")):
        s_out, s_in = [], []
        for sy in (2.78, 2.66, 2.54, 2.42, 2.28, 2.02, 1.72, 1.38):
            tz = hull_top_z(side * 0.68, sy, hull_bvh)
            z_top = min(0.896, tz - 0.016)
            ox_min = min(hull_outer_x(sy, min(0.84, zz), hull_bvh) for zz in (z_top - 0.030, z_top - 0.015, z_top, z_top + 0.015))
            px_o = side * min(0.775, max(0.0, ox_min - 0.018))
            pz_o = min(z_top, hull_top_z(px_o, sy, hull_bvh) - 0.016)
            px_i = side * (abs(px_o) - 0.055)
            s_out.append((px_o, sy, pz_o))
            s_in.append((px_i, sy, pz_o - 0.018))
        c.skin(f"Canopy sill skirt {tag}", [s_in, s_out] if side > 0 else [s_out, s_in], "paint", thickness=0.005, smooth=False)

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Asymmetrical Arched Instrument Board (Open Starboard Passage!),
# Dual-Needle Twin R-2800 Cluster, B-16 Compass & Compact Forward N-3B Sight
# ---------------------------------------------------------------------------


def build_panel(c: MarauderShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. Asymmetrical Arched Black Crinkle Main Panel (terminates at X = +0.340 m opening starboard nose passage!)
    ox_p0 = hull_outer_x(_panel_y_at(0.710), 0.710, hull_bvh) - 0.032
    ox_p1 = hull_outer_x(_panel_y_at(0.810), 0.810, hull_bvh) - 0.032
    ox_p2 = min(0.680, hull_outer_x(_panel_y_at(0.900), 0.900, hull_bvh) - 0.036)
    panel_outline = [
        (-ox_p0, 0.705), (0.340, 0.705), (0.340, 1.022), (0.140, 1.042),
        (-0.180, 1.042), (-0.430, 1.020), (-ox_p2, 0.900), (-ox_p1, 0.810),
    ]
    c.canted_plate("Main instrument board backing", panel_outline, PANEL_Y, .022, "paint", .004)
    p_face = c.mesh(
        "Main instrument board face",
        [(x, _panel_y_at(z, PANEL_Y) - .002, z) for x, z in panel_outline],
        [tuple(range(len(panel_outline)))],
        "panel",
    )
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    # Overhanging leather crash brow following the asymmetric arched panel top
    brow_xz = [(-ox_p2, 0.900), (-0.430, 1.020), (-0.270, 1.036), (0.0, 1.044), (0.180, 1.040), (0.340, 1.022)]
    c.tube("Glare shield leather brow", [(x, _panel_y_at(z, PANEL_Y) - .022, z + .003) for x, z in brow_xz], .009, "leather", 4)
    c.skin("Glare shield visor hood",
           [[(x, _panel_y_at(z, PANEL_Y) - .022, z + .002) for x, z in brow_xz],
            [(x, _panel_y_at(z, PANEL_Y) + .022, z + .002) for x, z in brow_xz]],
           "black", thickness=0.004, smooth=True)

    # Panel support struts to floor + open starboard arch knee bolster
    y_bot = _panel_y_at(0.705, PANEL_Y)
    for sx_s in (-0.490, -0.140, 0.320):
        c.rod("Panel support strut", (sx_s, y_bot + .018, 0.710), (sx_s, y_bot + .018, FLOOR_Z + 0.015), .011, "frame", 12)

    # 2. Pilot Blind-Flying 6-Pack centered on PILOT_X = -0.270 (`BLIND_Y = 2.362`)
    blind_outline = [(-0.448, 0.806), (-0.092, 0.806), (-0.088, 1.012), (-0.114, 1.024), (-0.430, 1.024), (-0.448, 0.996)]
    c.canted_plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .009, .010, "rubber", .002)
    b_face = c.mesh("Blind-flying sub-panel face",
                    [(x, _panel_y_at(z, BLIND_Y) - .0015, z) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()

    for name, ix, iz, ir, action, fmat in (
        ("Airspeed", -0.376, 0.962, 0.038, "needle", "frame"),
        ("Horizon", -0.270, 0.964, 0.042, "horizon", "frame"),
        ("Climb", -0.164, 0.962, 0.036, "needle", "frame"),
        ("Altitude", -0.376, 0.862, 0.038, None, "frame"),
        ("Direction", -0.270, 0.862, 0.039, "card", "frame"),
        ("TurnBank", -0.164, 0.862, 0.036, None, "frame"),
    ):
        c.instrument(name, ix, _panel_y_at(iz, BLIND_Y) - .006, iz, ir, action, flange_mat=fmat)

    ay_alt = _panel_y_at(0.862, BLIND_Y) - .006
    c.face("Altimeter thousands inset", (-0.376, ay_alt - .006, 0.848), 0.0115, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.376, ay_alt - .0095, 0.848), 0.0105, .0008)
    c.needle("NeedleAltitude", (-0.376, ay_alt - .0115, 0.862), 0.034, .0015)
    c.disk("Altimeter center cap", (-0.376, ay_alt - .013, 0.862), .0034, .002, "black", 14)

    ay_tb = _panel_y_at(0.862, BLIND_Y) - .006
    c.live.append(c.disk("SlipBall", (-0.164, ay_tb - .014, 0.848), .0036, .005, "ink", 18))

    # Yellow/Black Flak-Bait Limits placard + Tricycle Gear Lamps + 3-Axis Trims below 6-pack
    c.placard_front("Limits", -0.270, _panel_y_at(0.788, PANEL_Y) - .007, 0.788, 0.190, 0.026, tilt_deg=PANEL_TILT_DEG)
    gy_b = _panel_y_at(0.742, PANEL_Y)
    c.box("Tricycle gear lamp box", (-0.432, gy_b - .014, 0.742), (.106, .028, .052), "frame", .004)
    c.placard_front("GearLamps", -0.432, gy_b - .030, 0.758, 0.090, 0.021)
    for gx, gname, gmat in ((-0.460, "GearDownLeft", "green"), (-0.432, "GearUp", "red"), (-0.404, "GearDownRight", "green")):
        c.disk("Gear lamp bezel", (gx, gy_b - .029, 0.730), .0084, .005, "steel", 16)
        c.live.append(c.disk(gname, (gx, gy_b - .032, 0.730), .0060, .006, gmat, 16))
    for tx_t, tname in ((-0.312, "PitchTrim"), (-0.256, "RollTrim"), (-0.200, "YawTrim")):
        c.instrument(tname, tx_t, _panel_y_at(0.738, PANEL_Y) - .007, 0.738, 0.019, "needle", flange_mat="frame")

    # 3. Port Wing Instruments (`PDI`, `BrakePress`, `Clock`, `Suction`, `FreeAir`)
    for name, ix, iz, ir in (
        ("PDI", -0.495, 0.922, 0.025),
        ("BrakePress", -0.578, 0.880, 0.024),
        ("Clock", -0.495, 0.840, 0.025),
        ("Suction", -0.578, 0.802, 0.023),
        ("FreeAir", -0.495, 0.768, 0.022),
    ):
        c.instrument(name, ix, _panel_y_at(iz, PANEL_Y) - .006, iz, ir, None, tile=name, flange_mat="frame")

    # 4. Fuel Column (`Fuel` live, `FuelFront`, `FuelRear`) & Dual-Needle 3x3 Twin R-2800 Cluster (`X = +0.045..+0.245`)
    for name, ix, iz, ir, act, tile_k, fmat in (
        ("Fuel", -0.065, 0.955, 0.024, "needle", "FuelQty", "frame"),
        ("FuelFront", -0.065, 0.870, 0.024, None, "FuelFront", "frame"),
        ("FuelRear", -0.065, 0.790, 0.024, None, "FuelRear", "frame"),
        ("Boost", 0.045, 0.975, 0.029, "dual", "Boost", "oxide"),
        ("Rpm", 0.145, 0.975, 0.029, "dual", "Rpm", "frame"),
        ("FuelPress", 0.245, 0.975, 0.029, None, "FuelPress", "frame"),
        ("OilPress", 0.045, 0.882, 0.029, None, "OilPress", "frame"),
        ("OilTemp", 0.145, 0.882, 0.029, "dual", "OilTemp", "frame"),
        ("CarbAir", 0.245, 0.882, 0.029, None, "CarbAir", "frame"),
        ("Coolant", 0.045, 0.790, 0.029, "dual", "Coolant", "frame"),
        ("CowlFlap", 0.145, 0.790, 0.029, None, "CowlFlap", "frame"),
        ("Flap", 0.245, 0.790, 0.029, "needle", "FlapPos", "frame"),
    ):
        c.instrument(name, ix, _panel_y_at(iz, PANEL_Y) - .006, iz, ir, act, tile=tile_k, flange_mat=fmat)

    # Twin red Curtiss Electric feathering pushbuttons on far right of R-2800 cluster (`t21m15s`)
    for fz in (0.935, 0.845):
        fy = _panel_y_at(fz, PANEL_Y)
        c.disk("Prop feather guard", (0.312, fy - .005, fz), .011, .006, "steel", 16)
        c.disk("Prop feather button", (0.312, fy - .009, fz), .0075, .008, "red", 14)

    # 5. Center Divider `B-16` Standby Compass + Compact Overhead Switch Strip (`Flak-Bait 00239`)
    c.box("Magnetic compass housing", (0.0, 2.480, 1.095), (.058, .054, .054), "black", .008)
    c.rod("Compass brow stalk", (0.0, 2.480, 1.068), (0.0, 2.455, 1.036), .0070, "frame", 12)
    c.face("Magnetic compass card", (0.0, 2.452, 1.095), .021, "Compass")
    c.covers.append(c.face("Magnetic compass glass", (0.0, 2.449, 1.095), .020))

    c.box("Overhead center switch strip", (0.0, 2.495, 1.215), (.092, .048, .036), "frame", .004)
    c.rod("Overhead strip mount", (0.0, 2.520, 1.215), (0.0, 2.660, 1.190), .0075, "frame", 10)
    c.placard_front("Overhead", 0.0, 2.470, 1.224, 0.082, 0.016)
    for k in range(4):
        tx = -0.027 + k * 0.018
        c.disk("Overhead switch nut", (tx, 2.470, 1.206), .0038, .004, "steel", 10)
        c.rod("Overhead toggle", (tx, 2.469, 1.206), (tx, 2.459, 1.200), .0018, "alloy", 8)

    # 6. Compact Low-Profile Forward N-3B Sight (`ReflectorPane` @ `-0.270, 2.330, 1.145` -> 0.00 mm offset)
    sx, sy, sz = PILOT_X, 2.330, PILOT_EYE[2]
    sight_parts = n3b_optical_sight(sx, sy, sz, glass_tilt_deg=45.0)
    for part_name, (pv, pf) in sight_parts.items():
        if part_name == "combiner_glass":
            # Re-author crisp 4-corner ReflectorPane grid dead-on eye line
            rw = 0.038
            rad = math.radians(45.0)
            dy, dz = 0.026 * math.cos(rad), 0.026 * math.sin(rad)
            refl = [(sx - rw, sy - dy, sz - dz), (sx + rw, sy - dy, sz - dz),
                    (sx + rw, sy + dy, sz + dz), (sx - rw, sy + dy, sz + dz)]
            c.pane("ReflectorPane", refl)
            gm = c.live[-1].data
            bm = bmesh.new()
            bm.from_mesh(gm)
            bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=3, use_grid_fill=True)
            bm.to_mesh(gm)
            bm.free()
        else:
            mat_k = "optic" if part_name == "lens_bezel" else ("steel" if part_name.startswith("trunnion") else "black")
            c.mesh(f"Sight_{part_name}", pv, pf, mat_k, smooth=(part_name in {"collimator_barrel", "lens_bezel", "rheostat_knob"}))
    c.rod("N-3B sight pedestal arm", (sx, sy + 0.024, 1.070), (sx, 2.368, 1.032), .0085, "frame", 12)


# ---------------------------------------------------------------------------
# Full-Height Floor-Mounted Center Pedestal, Narrow Port/Stbd Sidewalls,
# Starboard Command Radio & Vertical Bomb-Dropping Table Placard
# ---------------------------------------------------------------------------


def build_consoles(c: MarauderShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. FULL-HEIGHT FLOOR-MOUNTED MATTE-BLACK CENTER PEDESTAL (`Y = 1.82..2.34, Z = 0.30..0.77`)
    # Lower floor box (`Z = 0.305..0.550`): BLOWER / OIL COOLER / CARB AIR levers (`Flak-Bait 00239`)
    c.box("Center pedestal base box", (0.0, 2.020, 0.425), (.184, .340, .240), "black", .006)
    c.box("Center pedestal upper carcass", (0.0, 2.080, 0.650), (.186, .390, .220), "frame", .008)
    c.box("Center pedestal top deck", (0.0, 2.080, 0.762), (.178, .380, .012), "black", .003)

    # Sloped lower floor quadrant face + 3 vertical auxiliary levers (`BLOWER`, `OIL COOLER`, `CARB AIR`)
    c.box("Lower quadrant ramp", (0.0, 1.835, 0.415), (.166, .085, .175), "black", .004, rotation=(math.radians(-20.0), 0, 0))
    c.placard_front("Blower", 0.0, 1.792, 0.495, 0.145, 0.145 / 4.80, tilt_deg=20.0)
    for lx, col_k, lnm in ((-0.048, "ink", "Blower"), (0.0, "ink", "Oil cooler"), (0.048, "red", "Carb air")):
        c.box(f"{lnm} floor slot", (lx, 1.810, 0.405), (.008, .010, .110), "crawlway", .001, rotation=(math.radians(-20.0), 0, 0))
        c.rod(f"{lnm} lever", (lx, 1.825, 0.395), (lx, 1.775, 0.340), .0040, "steel", 10)
        c.knob_sculpted(f"{lnm} ball", lx, 1.770, 0.336, .0090, .0090, .0090, col_k)

    # Mid-pedestal aft face: Hydraulic Pressure gauge + 3-toggle silver box + Red EMERGENCY LANDING placard
    c.instrument("Hydraulic", -0.048, 1.860, 0.560, 0.022, None, tile="Hydraulic", flange_mat="frame")
    c.box("Pedestal mid toggle box", (0.042, 1.868, 0.605), (.068, .026, .054), "alloy", .003)
    for k in range(3):
        tx = 0.022 + k * 0.020
        c.rod("Pedestal mid toggle", (tx, 1.855, 0.605), (tx, 1.844, 0.614), .0018, "alloy", 8)
    c.placard_front("Emergency", -0.010, 1.864, 0.680, 0.145, 0.145 / 3.40, tilt_deg=0.0)

    # Upper R-2800 Quadrant (`Y = 2.02..2.26, Z = 0.77`) + Animated Levers (`ThrottleLever`, `PropLever`, `MixtureLever`)
    c.box("Engine quadrant housing", (0.0, 2.135, 0.782), (.166, .210, .034), "frame", .006)
    c.box("Engine quadrant gate plate", (0.0, 2.135, 0.800), (.156, .196, .008), "alloy", .002)

    thr_s = len(c.group.objects)
    for tx, sfx in ((-0.042, "L"), (-0.022, "R")):
        c.tube(f"Throttle lever {sfx}", [(tx, 2.135, 0.798), (tx, 2.155, 0.865), (tx, 2.172, 0.902)], .0052, "steel", 3)
        c.rod(f"Throttle Vernier grip {sfx}", (tx - 0.008, 2.172, 0.902), (tx + 0.008, 2.172, 0.902), .0115, "black", 18)
    c.animated_specs.append(("ThrottleLever", list(c.group.objects)[thr_s:], (0.0, 2.135, 0.798), None))

    prp_s = len(c.group.objects)
    for px, sfx in ((0.002, "L"), (0.020, "R")):
        c.rod(f"Prop lever {sfx}", (px, 2.125, 0.798), (px, 2.142, 0.882), .0046, "alloy", 10)
        c.knob_sculpted(f"Prop knob {sfx}", px, 2.144, 0.890, .0082, .0082, .0092, "blue")
    c.animated_specs.append(("PropLever", list(c.group.objects)[prp_s:], (0.0, 2.125, 0.798), None))

    mix_s = len(c.group.objects)
    for mx, sfx in ((0.044, "L"), (0.060, "R")):
        c.rod(f"Mixture lever {sfx}", (mx, 2.105, 0.798), (mx, 2.118, 0.862), .0040, "steel", 10)
        c.knob_sculpted(f"Mixture knob {sfx}", mx, 2.120, 0.870, .0080, .0080, .0088, "red")
    c.animated_specs.append(("MixtureLever", list(c.group.objects)[mix_s:], (0.0, 2.105, 0.798), None))

    c.placard_console("Pedestal", 0.0, 2.005, 0.770, 0.032, 0.148, side=0)

    # Animated Landing Gear Lever (`GearLever`), Wing Flap Lever (`FlapLever`), and 3-Axis Trim Wheels
    c.box("Gear and flap gate", (0.0, 1.930, 0.772), (.160, .100, .022), "frame", .004)
    gear_s = len(c.group.objects)
    c.rod("Landing gear lever", (-0.050, 1.930, 0.778), (-0.050, 1.958, 0.850), .0048, "steel", 12)
    c.disk("Landing gear wheel knob", (-0.050, 1.960, 0.854), .015, .010, "rubber", 20, (1, 0, 0))
    c.animated_specs.append(("GearLever", list(c.group.objects)[gear_s:], (-0.050, 1.930, 0.778), None))

    flap_s = len(c.group.objects)
    c.rod("Wing flap lever", (0.005, 1.930, 0.778), (0.005, 1.912, 0.840), .0046, "steel", 12)
    c.box("Wing flap airfoil knob", (0.005, 1.909, 0.844), (.026, .016, .008), "yellow", .002)
    c.animated_specs.append(("FlapLever", list(c.group.objects)[flap_s:], (0.005, 1.930, 0.778), None))

    ew_x, ew_y, ew_z = -0.106, 2.040, 0.655
    c.disk("Elevator trim hub", (ew_x + 0.010, ew_y, ew_z), .012, .022, "steel", 16, (1, 0, 0))
    elev_s = len(c.group.objects)
    ew_pts = [(ew_x, ew_y + 0.068 * math.cos(math.tau * i / 32), ew_z + 0.068 * math.sin(math.tau * i / 32)) for i in range(33)]
    c.tube("Elevator trim wheel", ew_pts, .0075, "black", 3)
    for idx in (0, 8, 16, 24):
        c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z), ew_pts[idx], .0042, "steel", 10)
    c.animated_specs.append(("ElevatorTrimWheel", list(c.group.objects)[elev_s:], (ew_x, ew_y, ew_z), None))

    rud_s = len(c.group.objects)
    c.disk("Rudder trim wheel", (0.0, 1.882, 0.725), .032, .012, "black", 22, (0, 1, 0))
    c.disk("Rudder trim boss", (0.0, 1.875, 0.725), .012, .008, "brass", 14, (0, 1, 0))
    c.animated_specs.append(("RudderTrimWheel", list(c.group.objects)[rud_s:], (0.0, 1.882, 0.725), None))

    # 2. COMPACT WALL-MOUNTED PORT RADIO / INTERPHONE JACKS (`Flak-Bait 00239` far left, narrow wall ledge!)
    ox_l = min(hull_outer_x(yy, zz, hull_bvh) for yy in (1.76, 1.86, 2.08) for zz in (0.69, 0.75, 0.80)) - 0.044
    c.box("Port VHF audio control box", (-ox_l + 0.036, 1.860, 0.745), (.068, .190, .088), "black", .005)
    c.placard_side("Radio", -ox_l + 0.072, 1.860, 0.772, 0.145, 0.032, normal_x=1.0)
    for dy in (-0.052, 0.0, 0.052):
        c.disk("Port radio dial knob", (-ox_l + 0.074, 1.860 + dy, 0.735), .014, .010, "frame", 16, (1, 0, 0))
    ox_ip = min(hull_outer_x(yy, zz, hull_bvh) for yy in (2.00, 2.04, 2.08) for zz in (0.72, 0.755, 0.79)) - 0.038
    c.box("Port interphone jack box", (-ox_ip + 0.008, 2.040, 0.755), (.056, .072, .068), "alloy", .003)

    # 3. STARBOARD WALL-HUNG COMMAND TUNER + VERTICAL BOMB DROPPING TABLE PLACARD (`Flak-Bait 00239` far right)
    ox_r = min(hull_outer_x(yy, zz, hull_bvh) for yy in (1.75, 1.84, 1.93) for zz in (0.68, 0.74, 0.79)) - 0.044
    c.box("Starboard command radio chassis", (ox_r - 0.038, 1.840, 0.735), (.072, .165, .100), "black", .006)
    r_rad = 0.026
    verts_rad = [(ox_r - 0.076, 1.840 - r_rad * math.cos(math.tau * k / 24), 0.750 + r_rad * math.sin(math.tau * k / 24)) for k in range(24)]
    rad_obj = c.card("Command tuning dial", verts_rad, [tuple(range(24))], "dial")
    uv_r = rad_obj.data.uv_layers.new().data
    for poly in rad_obj.data.polygons:
        for li in poly.loop_indices:
            co = rad_obj.data.vertices[rad_obj.data.loops[li].vertex_index].co
            uv_r[li].uv = c.uv("RadioDial", 0.5 + 0.48 * (1.840 - co.y) / r_rad, 0.5 + 0.48 * (co.z - 0.750) / r_rad)
    c.atlas_objects.add(rad_obj)
    # Iconic riveted vertical BOMB DROPPING CLEARANCE TABLE on lower starboard wall (`Flak-Bait 00239` right!)
    ox_bt = min(hull_outer_x(yy, zz, hull_bvh) for yy in (1.74, 1.84, 1.94) for zz in (0.47, 0.55, 0.62)) - 0.042
    c.box("Bomb table frame plate", (ox_bt - 0.012, 1.840, 0.545), (.014, .185, .145), "frame", .002)
    c.placard_side("BombTable", ox_bt - 0.021, 1.840, 0.545, 0.165, 0.125, normal_x=-1.0)
    # Red emergency escape axe clipped to starboard plywood floor (`Flak-Bait 00239` bottom right)
    c.box("Cockpit crash axe head", (0.480, 2.020, FLOOR_Z + .024), (.056, .085, .016), "red", .003)
    c.rod("Cockpit crash axe handle", (0.480, 1.980, FLOOR_Z + .022), (0.480, 1.760, FLOOR_Z + .022), .008, "leather", 10)


def build_shadow_proxy(c: MarauderShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    rings = []
    for yf in (1.40, 1.70, 2.05, 2.40, 2.86):
        ox_hi = hull_outer_x(yf, 0.84, hull_bvh) - 0.032
        ox_lo = hull_outer_x(yf, FLOOR_Z + 0.04, hull_bvh) - 0.032
        rings.append([(ox_hi, yf, 0.84), (ox_lo, yf, FLOOR_Z + 0.04), (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.84)])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate(
        "CabinShadowPanel",
        [(-0.56, 0.71), (0.33, 0.71), (0.33, 1.01), (0.14, 1.03), (-0.18, 1.03), (-0.43, 1.01), (-0.56, 0.90)],
        PANEL_Y + 0.020, .010, "frame", 0,
    ))
    c.live.append(c.plate("CabinShadowHeadPlate", [(-0.70, 0.84), (-0.76, FLOOR_Z), (0.76, FLOOR_Z), (0.70, 0.84), (0.40, 1.08), (-0.40, 1.08)], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="b26b_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "b26b_cockpit_atlas.png")
        subprocess.run(["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path], check=True)
        surface_maps = {
            key: (str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png"))
            for key in ("crinkle", "green", "frame", "quilt", "alloy", "leather", "rubber")
        }
        c = MarauderShowcaseCockpit(atlas_path, surface_maps)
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
        generate_b26b_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/b26b/model/b26b_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/b26b/model/b26b_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
