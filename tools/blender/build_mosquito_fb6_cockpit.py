"""Build the showcase de Havilland Mosquito FB Mk VI cockpit (HX922).

Refitted directly to the Dec 8 photoreal `mosquito-fb6_lod0.glb` exterior BVHs
(`ExteriorSkin`, `CanopyFixedGlass`, `CanopyHoodGlass`, `FlatWindscreen`,
`CanopyFixedFrame`) so the wide side-by-side moulded birch-plywood & balsa
cabin tub, forward anti-glare nose coaming, canopy sill fairing skirts, floor,
and aft timber/armour bulkhead seal cleanly with zero exterior skin penetration
and zero gaps leaking to sky or ground, while preserving every live node and
material contract expected by `FighterCockpit.cs` (`Fit.Mosquito`).

100% original geometry & procedural textures (Protected ADR-0015).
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
    from build_bf109_cockpit import (  # noqa: E402
        knurled_handwheel,
        lathe,
        smooth_path,
        superellipse,
        sweep_closed,
    )
    from build_me262_cockpit import (  # noqa: E402
        hinged_sun_filter,
        tier2_instrument,
    )
    from gunsight_geometry import (  # noqa: E402
        corner_ear,
    )


# ---------------------------------------------------------------------------
# Authoritative Mosquito FB Mk VI Cockpit Coordinates (Blender Frame)
# +X starboard, +Y nose/forward, +Z up. Origin at CoG.
# ---------------------------------------------------------------------------

COG_S = 3.40


def _y(s: float) -> float:
    return COG_S - s


PILOT_X = -0.238
# Pilot eye sits centered on the Mk II* reflector sight with no lateral lean; the wider
# flat armoured windscreen clears the boreline from the port mullion by ~110 mm.
SIGHT_X = PILOT_X
PILOT_EYE = (SIGHT_X, 0.905, 0.820)
NAV_X = 0.258
FLOOR_Z = -0.264
PANEL_Y = 1.495
BLIND_Y = 1.472

# Exact exterior 7-point arched canopy section rings (matched to build_mosquito_fb6.py,
# aligned to PD MAP 336 & CC0 RR299 side profile: windscreen foot s=1.28 / y=+2.12,
# top bow s=1.70 / y=+1.70, arched crown Z=0.992 / frame 1.005).
CANOPY_SECTIONS: tuple[tuple[float, list[tuple[float, float]]], ...] = (
    (1.28, [(-0.455, 0.495), (-0.335, 0.570), (-0.175, 0.570), (0.000, 0.570), (0.175, 0.570), (0.335, 0.570), (0.455, 0.495)]),
    (1.70, [(-0.535, 0.565), (-0.355, 0.952), (-0.185, 0.952), (0.000, 0.952), (0.185, 0.952), (0.355, 0.952), (0.535, 0.565)]),
    (2.12, [(-0.550, 0.585), (-0.355, 0.956), (-0.210, 0.986), (0.000, 0.992), (0.210, 0.986), (0.355, 0.956), (0.550, 0.585)]),
    (2.86, [(-0.555, 0.640), (-0.340, 0.885), (-0.210, 0.908), (0.000, 0.914), (0.210, 0.908), (0.340, 0.885), (0.555, 0.640)]),
    (3.24, [(-0.508, 0.650), (-0.275, 0.790), (-0.145, 0.816), (0.000, 0.824), (0.145, 0.816), (0.275, 0.790), (0.508, 0.650)]),
    (3.61, [(-0.255, 0.730), (-0.155, 0.764), (-0.080, 0.778), (0.000, 0.784), (0.080, 0.778), (0.155, 0.764), (0.255, 0.730)]),
)


# ---------------------------------------------------------------------------
# 2048x2048 Showcase British Air Ministry Twin-Merlin Atlas (6x6 = 36 tiles)
# Calibrated 1:1 to FighterCockpit.cs Fit.Mosquito angles.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "mosquito-fb6"
ART_PX = 512

# Exact RafSpeedMarks & RafSpeedAngles from FighterCockpit.cs
RAF_SPEED_MARKS = (40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480)
RAF_SPEED_ANGLES = (-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150)

# Exact UsClimbMarks & ClimbAngles from FighterCockpit.cs
CLIMB_MARKS = (6, 4, 2, 1, 0, 1, 2, 4, 6)
CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# (title, unit, marks, angles_cw_from_12, minor_divisions)
MOSQUITO_DIALS: dict[str, tuple] = {
    "Airspeed": ("AIR SPEED", "KNOTS", RAF_SPEED_MARKS, RAF_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("RATE OF CLIMB", "1000 FT/MIN", CLIMB_MARKS, CLIMB_ANGLES, 2),
    "Altitude": ("ALTIMETER", "FEET x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "x1000", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("DIRECTION", "GYRO", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "TurnSlip": ("TURN & BANK", "MK II", (), (), 1),
    "Clock": ("TIME OF FLIGHT", "MK IIIA", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "RpmLeft": ("R.P.M. PORT", "x100", (0, 5, 10, 15, 20, 25, 30, 35, 40),
                tuple(-135 + 270 * i / 8 for i in range(9)), 5),
    "RpmRight": ("R.P.M. STBD", "x100", (0, 5, 10, 15, 20, 25, 30, 35, 40),
                 tuple(-135 + 270 * i / 8 for i in range(9)), 5),
    "BoostLeft": ("BOOST PORT", "LB/SQ IN", ("-4", "0", "+4", "+8", "+12", "+16", "+20"),
                  tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "BoostRight": ("BOOST STBD", "LB/SQ IN", ("-4", "0", "+4", "+8", "+12", "+16", "+20"),
                   tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "CoolantLeft": ("RADIATOR P", "°C", (0, 30, 60, 90, 120, 150),
                    tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "CoolantRight": ("RADIATOR S", "°C", (0, 30, 60, 90, 120, 150),
                     tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "OilTempLeft": ("OIL TEMP P", "°C", (0, 20, 40, 60, 80, 100, 120),
                    tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilTempRight": ("OIL TEMP S", "°C", (0, 20, 40, 60, 80, 100, 120),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilPressureL": ("OIL PRESS P", "LB/SQ IN", (0, 20, 40, 60, 80, 100, 120),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilPressureR": ("OIL PRESS S", "LB/SQ IN", (0, 20, 40, 60, 80, 100, 120),
                     tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "FuelContents": ("FUEL", "GALLONS", (0, 30, 60, 90, 120),
                     tuple(-135 + 270 * i / 4 for i in range(5)), 3),
    "Oxygen": ("OXYGEN", "LB/SQ IN", (0, 500, 1000, 1500, 2000),
               tuple(-135 + 270 * i / 4 for i in range(5)), 5),
    "PitchTrim": ("ELEVATOR", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AILERON", "P / S", ("P", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUDDER", "P / S", ("P", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "RadioDial": ("R.1155", "Mc/s", (3, 5, 7, 10, 14, 18), (-135, -81, -27, 27, 81, 135), 4),
    "FlapInd": ("FLAPS", "POSN", (0, "1/4", "1/2", "3/4", 1), (-75, -37.5, 0, 37.5, 75), 2),
    "UndercarriageInd": ("U/C", "IND", ("UP", "", "DN"), (-70, 0, 70), 2),
    "TriplePress": ("BRAKES", "LB/SQ IN", (0, 50, 100, 150, 200), (-125, -62.5, 0, 62.5, 125), 2),
    "FuelOuter": ("FUEL OUTER", "GALS", (0, 20, 40, 60, 80), (-135, -67.5, 0, 67.5, 135), 2),
    "FuelInner": ("FUEL INNER", "GALS", (0, 40, 80, 120, 160), (-135, -67.5, 0, 67.5, 135), 2),
    "FuelCentre": ("FUEL CENTRE", "GALS", (0, 25, 50, 75, 100), (-135, -67.5, 0, 67.5, 135), 2),
    "Voltmeter": ("VOLTMETER", "VOLTS", (0, 10, 20, 30), (-120, -40, 40, 120), 2),
}

MOSQUITO_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(-82, 44, (64, 148, 72)), (108, 150, (198, 46, 36))],
    "RpmLeft": [(-13.5, 44.0, (64, 148, 72)), (44.0, 67.5, (208, 164, 52)), (67.5, 135.0, (198, 46, 36))],
    "RpmRight": [(-13.5, 44.0, (64, 148, 72)), (44.0, 67.5, (208, 164, 52)), (67.5, 135.0, (198, 46, 36))],
    "BoostLeft": [(-45.0, 45.0, (64, 148, 72)), (45.0, 112.5, (208, 164, 52)), (112.5, 135.0, (198, 46, 36))],
    "BoostRight": [(-45.0, 45.0, (64, 148, 72)), (45.0, 112.5, (208, 164, 52)), (112.5, 135.0, (198, 46, 36))],
    "CoolantLeft": [(-9.0, 54.0, (64, 148, 72)), (54.0, 90.0, (208, 164, 52)), (90.0, 135.0, (198, 46, 36))],
    "CoolantRight": [(-9.0, 54.0, (64, 148, 72)), (54.0, 90.0, (208, 164, 52)), (90.0, 135.0, (198, 46, 36))],
    "OilTempLeft": [(-45.0, 56.0, (64, 148, 72)), (56.0, 78.75, (208, 164, 52)), (78.75, 135.0, (198, 46, 36))],
    "OilTempRight": [(-45.0, 56.0, (64, 148, 72)), (56.0, 78.75, (208, 164, 52)), (78.75, 135.0, (198, 46, 36))],
    "OilPressureL": [(-135.0, -56.0, (198, 46, 36)), (0.0, 67.5, (64, 148, 72))],
    "OilPressureR": [(-135.0, -56.0, (198, 46, 36)), (0.0, 67.5, (64, 148, 72))],
    "FuelContents": [(-135.0, -88.0, (198, 46, 36))],
    "Oxygen": [(-135.0, -75.0, (198, 46, 36)), (-45.0, 135.0, (58, 138, 188))],
}

AM_CODES: dict[str, str] = {
    "Airspeed": "A.M. 6A/1296",
    "Altitude": "A.M. 6A/1537",
    "Climb": "A.M. 6A/1490",
    "RpmLeft": "A.M. 6A/1223",
    "RpmRight": "A.M. 6A/1223",
    "BoostLeft": "A.M. 6A/1250",
    "BoostRight": "A.M. 6A/1250",
    "CoolantLeft": "A.M. 6A/1127",
    "CoolantRight": "A.M. 6A/1127",
    "OilTempLeft": "A.M. 6A/1125",
    "OilTempRight": "A.M. 6A/1125",
    "OilPressureL": "A.M. 6A/543",
    "OilPressureR": "A.M. 6A/543",
    "FuelContents": "A.M. 6A/1642",
    "Oxygen": "A.M. 6D/101",
    "RadioDial": "MARCONI R.1155",
    "FlapInd": "A.M. 6A/1622",
    "TriplePress": "A.M. 6A/1668",
    "Voltmeter": "A.M. 5C/892",
}

# True aspect-ratio RAF Air Ministry placards: (line1, line2, aspect_w_over_h, style)
MOSQUITO_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Armament": ("4x20mm HISPANO  ·  4x.303", "SAFE / LIVE  ·  BOMB DOORS", 5.75, "red"),
    "Magnetos": ("MAGNETO & STARTER", "PORT 1·2   /   STBD 1·2", 4.14, "dark"),
    "Power": ("MERLIN 25 QUADRANT", "THROTTLE  ·  RPM  ·  MIXTURE", 3.8, "dark"),
    "Throttle": ("THROTTLE", "OPEN ↑   /   SHUT ↓", 3.2, "dark"),
    "Pitch": ("PROPELLER R.P.M.", "INCR ↑   /   DECR ↓", 3.2, "dark"),
    "Mixture": ("MIXTURE CUT-OFF", "AUTO RICH  /  IDLE CUT", 3.2, "red"),
    "TailTrim": ("TAIL TRIM", "DOWN  ·  0  ·  UP", 3.4, "dark"),
    "RudderTrim": ("RUDDER TRIM", "PORT  ·  0  ·  STBD", 3.4, "dark"),
    "Pneumatic": ("HYDRAULIC & PNEU", "FLAPS  ·  U/C  ·  BRAKES", 4.0, "dark"),
    "Undercarriage": ("UNDERCARRIAGE & FLAPS", "UP   ·   NEUT   ·   DOWN", 4.08, "dark"),
    "Radio": ("T.1154 / R.1155 WIRELESS", "HF · MF · DF · INTERCOM", 4.12, "dark"),
    "FuelLamps": ("FUEL PRESS · IMMERSED PUMP", "WARNING LIGHTS", 4.4, "red"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(MOSQUITO_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(MOSQUITO_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_mosquito_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase RAF Mosquito FB Mk VI instrument, chart & stencil atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 24))
    fonts = {s: _load_pil_font(s) for s in (14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 42)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(MOSQUITO_DIALS.items()):
        rng = random.Random(idx * 173 + 922)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(18, 28) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                if name == "RadioDial":
                    tpx[xx, yy] = (max(14, v + 4), max(18, v + 8), max(14, v - 2))
                else:
                    tpx[xx, yy] = (max(12, v), max(13, v), max(13, v))

        draw = ImageDraw.Draw(tile)
        ink = (238, 232, 192)
        muted = (168, 166, 142)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(54, 58, 56), width=2)

        for a0, a1, col in MOSQUITO_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                if name == "Airspeed":
                    fsize = 20
                    rad_txt = 152
                elif len(marks) >= 9:
                    fsize = 24
                    rad_txt = 154
                else:
                    fsize = 32 if len(marks) <= 7 else 26
                    rad_txt = 154
                draw.text(dial_pt(angle, rad_txt), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 198 if is_half else 208
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=4 if is_half else 3,
                        )

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "TurnSlip"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 50, 50), outline=(82, 86, 84), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 18), width=2)

        if label and name not in {"TurnSlip", "Clock"}:
            f_lbl = fonts[22 if len(label) > 12 else (26 if len(label) > 9 else 30)]
            draw.text((c, 196 if name in {"PitchTrim", "RollTrim", "YawTrim"} else 188),
                      label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name not in {"TurnSlip", "Clock"}:
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in AM_CODES:
            draw.text((c, 392), AM_CODES[name], font=fonts[16], fill=(120, 124, 114), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 192
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(34, 38, 40), outline=muted, width=5)
            draw.line((c, 160, c, 194), fill=ink, width=6)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 70), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 114, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)

        elif name == "TurnSlip":
            # Authentic RAF Reid & Sigrist twin-pointer Turn & Bank dial (labels clear of center needles)
            for ang in (-45, -22, 0, 22, 45):
                draw.line((dial_pt(ang, 218), dial_pt(ang, 182)), fill=ink, width=7 if ang == 0 else 5)
            for ang in (135, 157, 180, 203, 225):
                draw.line((dial_pt(ang, 218), dial_pt(ang, 182)), fill=ink, width=7 if ang == 180 else 5)
            draw.text((c - 102, 118), "L", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c + 102, 118), "R", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c - 92, c), "TURN", font=fonts[24], fill=ink, anchor="mm")
            draw.text((c + 92, c), "BANK", font=fonts[24], fill=ink, anchor="mm")
            draw.text((c - 92, c + 44), "MK II", font=fonts[18], fill=muted, anchor="mm")
            # Upper rate-of-turn needle & lower bank needle centered
            draw.line((c, c + 24, c, 86), fill=ink, width=10)
            draw.line((c, c - 24, c, 424), fill=(214, 198, 148), width=9)
            draw.ellipse((c - 22, c - 22, c + 22, c + 22), fill=(36, 38, 38), outline=ink, width=4)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 54, c - 26, c + 144, c + 26), radius=8,
                                   fill=(36, 40, 40), outline=muted, width=3)
            draw.text((c + 99, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name == "RadioDial":
            # Marconi R.1155 dual-band tuning dial with amber vernier scale
            draw.ellipse((c - 170, c - 170, c + 170, c + 170), outline=(196, 168, 72), width=4)
            draw.ellipse((c - 115, c - 115, c + 115, c + 115), outline=(112, 134, 96), width=3)
            for deg in range(-135, 136, 15):
                draw.line((dial_pt(deg, 170), dial_pt(deg, 150)), fill=(224, 196, 98), width=3)
            # Red tuning cursor hairline
            draw.line((c, 58, c, 240), fill=(214, 58, 42), width=5)
            draw.ellipse((c - 28, c - 28, c + 28, c + 28), fill=(42, 46, 44), outline=ink, width=3)

        elif name in {
            "OilPressureL", "OilPressureR", "FuelContents", "Oxygen", "Clock",
            "FlapInd", "UndercarriageInd", "TriplePress", "FuelOuter", "FuelInner", "FuelCentre", "Voltmeter",
        }:
            if name == "Clock":
                draw.text((c, 168), "MK IIIA", font=fonts[20], fill=muted, anchor="mm")
                draw.ellipse((c - 52, c + 44, c + 52, c + 148), outline=muted, width=3)
                draw.line((c, c + 96, c + 22, c + 70), fill=ink, width=4)
                # Classic crisp 10:10 clock hands clear of labels
                for ang_c, rad_c, wid_c in ((300.0, 126, 10), (60.0, 174, 7)):
                    x1, y1 = dial_pt(ang_c, rad_c)
                    x0, y0 = dial_pt(ang_c + 180, 28)
                    draw.line((x0, y0, x1, y1), fill=ink, width=wid_c)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 38), outline=ink, width=3)
            else:
                ang_park = {
                    "OilPressureL": 34.0,
                    "OilPressureR": 38.0,
                    "FuelContents": 76.0,
                    "Oxygen": 86.0,
                    "FlapInd": -75.0,
                    "UndercarriageInd": 70.0,
                    "TriplePress": 42.0,
                    "FuelOuter": 62.0,
                    "FuelInner": 82.0,
                    "FuelCentre": 54.0,
                    "Voltmeter": 48.0,
                }[name]
                px1, py1 = dial_pt(ang_park, 174)
                px0, py0 = dial_pt(ang_park + 180, 36)
                draw.line((px0, py0, px1, py1), fill=ink, width=8)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 38), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    # Render placards in true aspect ratio so UV mapping yields razor-sharp un-squashed text
    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in MOSQUITO_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (26, 28, 28),
            "red": (122, 26, 22),
            "yellow": (164, 128, 28),
        }
        fg_map = {
            "dark": ((236, 232, 212), (182, 184, 174), (150, 152, 148)),
            "red": ((246, 240, 228), (226, 208, 198), (222, 202, 192)),
            "yellow": ((22, 22, 20), (42, 38, 24), (54, 48, 28)),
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
    """Synthesize seamless 512x512 procedural RAF BS 283 Grey-Green, crinkle, plywood, steel & rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(194406)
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

    # 1. RAF Black Crinkle-Enamel Instrument Fascia (#202221)
    crinkle_h = 0.55 * _tile_noise(168) + 0.32 * _tile_noise(96) + 0.18 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(33 + crinkle_h * 20, 16, 56)
    crinkle_albedo[..., 1] = np.clip(35 + crinkle_h * 20, 18, 58)
    crinkle_albedo[..., 2] = np.clip(34 + crinkle_h * 20, 18, 56)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.3)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(178 + crinkle_h * 30, 134, 228)
    crinkle_orm[..., 2] = 16

    # 2. RAF Cockpit Grey-Green (BS 283) Matte Enamel over Moulded Birch Plywood (#62745d)
    grain_x = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    tub_h = 0.35 * grain_x + 0.35 * _tile_noise(64) + 0.30 * _tile_noise(16)
    tub_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    tub_albedo[..., 0] = np.clip(76 + tub_h * 18, 52, 104)
    tub_albedo[..., 1] = np.clip(92 + tub_h * 20, 66, 120)
    tub_albedo[..., 2] = np.clip(72 + tub_h * 16, 48, 98)
    tub_nrm = _height_to_normal(tub_h, 1.35)
    tub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    tub_orm[..., 0] = 255
    tub_orm[..., 1] = np.clip(164 + tub_h * 26, 126, 208)
    tub_orm[..., 2] = 28

    # 3. RAF Grey-Green Satin Structural Framing / Canopy Bows / Longerons (#52634e)
    frame_h = 0.25 * _tile_noise(96) + 0.45 * _tile_noise(28) + 0.30 * _tile_noise(12)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(82 + frame_h * 20, 56, 112)
    frame_albedo[..., 1] = np.clip(99 + frame_h * 22, 70, 130)
    frame_albedo[..., 2] = np.clip(78 + frame_h * 18, 52, 106)
    frame_nrm = _height_to_normal(frame_h, 1.15)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(126 + frame_h * 26, 92, 174)
    frame_orm[..., 2] = 56

    # 4. Varnished de Havilland Birch/Mahogany Laminated Structural Plywood
    ring_wave = np.sin((yy * 0.09 + 14.0 * _tile_noise(12)) * 1.4).astype(np.float32) * 0.45
    ply_h = ring_wave + 0.35 * grain_x + 0.20 * _tile_noise(64)
    ply_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    ply_albedo[..., 0] = np.clip(88 + ply_h * 24, 54, 122)
    ply_albedo[..., 1] = np.clip(66 + ply_h * 18, 38, 94)
    ply_albedo[..., 2] = np.clip(44 + ply_h * 14, 24, 68)
    ply_nrm = _height_to_normal(ply_h, 1.45)
    ply_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ply_orm[..., 0] = 255
    ply_orm[..., 1] = np.clip(148 + ply_h * 24, 112, 194)
    ply_orm[..., 2] = 6

    # 5. Cast / Knurled Brushed Steel Hardware
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    steel_h = 0.55 * streak + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    steel_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    steel_albedo[..., 0] = np.clip(126 + steel_h * 34, 76, 172)
    steel_albedo[..., 1] = np.clip(128 + steel_h * 34, 78, 174)
    steel_albedo[..., 2] = np.clip(124 + steel_h * 34, 74, 170)
    steel_nrm = _height_to_normal(steel_h, 1.8)
    steel_orm = np.zeros((n, n, 3), dtype=np.uint8)
    steel_orm[..., 0] = 255
    steel_orm[..., 1] = np.clip(92 + steel_h * 34, 58, 146)
    steel_orm[..., 2] = 208

    # 6. Ribbed / Pebbled Vulcanized Rubber (boots, gaskets, heel mat, hoses)
    rib = 0.36 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.44 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rub_albedo[..., 0] = np.clip(30 + rub_h * 12, 16, 48)
    rub_albedo[..., 1] = np.clip(32 + rub_h * 12, 18, 50)
    rub_albedo[..., 2] = np.clip(32 + rub_h * 12, 18, 50)
    rub_nrm = _height_to_normal(rub_h, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(212 + rub_h * 20, 180, 244)
    rub_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("tub", tub_albedo, tub_nrm, tub_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("plywood", ply_albedo, ply_nrm, ply_orm),
        ("steel", steel_albedo, steel_nrm, steel_orm),
        ("rubber", rub_albedo, rub_nrm, rub_orm),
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
# Exterior LOD0 BVH Extraction (`ExteriorSkin`, Canopy Glazing & Framing)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import mosquito-fb6_lod0.glb once to extract exterior hull & canopy BVHs."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    def make_bvh(names: tuple[str, ...]) -> BVHTree:
        verts, tris, off = [], [], 0
        for n in names:
            obj = bpy.data.objects.get(n)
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

    return {
        "skin_bvh": make_bvh(("ExteriorSkin",)),
        "canopy_bvh": make_bvh(("CanopyFixedGlass", "CanopyHoodGlass", "FlatWindscreen")),
        "hull_bvh": make_bvh(("ExteriorSkin", "CanopyFixedGlass", "CanopyHoodGlass",
                              "FlatWindscreen", "CanopyFixedFrame")),
    }


def fuselage_outer_x(y: float, z: float, skin_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of the Mosquito wooden fuselage at (y, z)."""
    # Wing root joins the fuselage around y in [-1.6 .. +1.05], z in [-0.30 .. +0.30].
    # Use an interior-outward ray from x=0.05 to avoid hitting the wing/nacelle first!
    for sx in (1.0, -1.0):
        hit, _, _, _ = skin_bvh.ray_cast(Vector((sx * 0.05, y, z)), Vector((sx, 0.0, 0.0)), 0.72)
        if hit is not None and 0.14 < abs(hit.x) < 0.70:
            return abs(hit.x)
    # Fallback: exterior-inward ray from x=0.95 (clear of nacelles at x=2.49)
    hit, _, _, _ = skin_bvh.ray_cast(Vector((0.95, y, z)), Vector((-1.0, 0.0, 0.0)), 0.90)
    if hit is not None and 0.14 < abs(hit.x) < 0.70:
        return abs(hit.x)
    # Smooth analytic fallback matching measured Mosquito wooden fuselage profile
    t_y = max(0.0, min(1.0, (y - (-0.21)) / (2.06 - (-0.21))))
    w_mid = 0.655 - 0.035 * (t_y ** 1.6)
    dz = (z - (-0.10)) / 0.68
    return max(0.28, w_mid * math.sqrt(max(0.18, 1.0 - 0.55 * dz * dz)))


def skin_lip_at(y: float, skin_bvh: BVHTree) -> tuple[float, float]:
    """Return exact (outer_x, lip_z) of the ExteriorSkin cockpit cutout rim at station *y*."""
    # Scan downward from z=0.80 to find highest lateral hit on ExteriorSkin inside |x| < 0.66
    for k in range(110):
        z = 0.80 - k * 0.005
        hit, _, _, _ = skin_bvh.ray_cast(Vector((0.95, y, z)), Vector((-1.0, 0.0, 0.0)), 0.88)
        if hit is not None and 0.08 < abs(hit.x) < 0.66:
            return abs(hit.x), z
    return 0.535, 0.490


def canopy_sill_at(y: float) -> tuple[float, float]:
    """Linearly interpolate the exterior canopy bottom sill (x > 0, z) along CANOPY_SECTIONS."""
    pts = [(_y(s), ring[6][0], ring[6][1]) for s, ring in CANOPY_SECTIONS]
    # pts is descending in Y: 1.92 -> 1.48 -> 1.29 -> 0.56 -> 0.19 -> -0.21
    if y >= pts[0][0]:
        return pts[0][1], pts[0][2]
    if y <= pts[-1][0]:
        return pts[-1][1], pts[-1][2]
    for (y0, x0, z0), (y1, x1, z1) in zip(pts, pts[1:]):
        if y0 >= y >= y1:
            t = (y0 - y) / max(1e-6, y0 - y1)
            return x0 * (1.0 - t) + x1 * t, z0 * (1.0 - t) + z1 * t
    return 0.545, 0.578


def _clamp_inside_skin(
    x: float,
    y: float,
    z: float,
    skin_bvh: BVHTree,
    margin: float = 0.012,
) -> tuple[float, float, float]:
    """Ensure point (x, y, z) lies strictly at least *margin* inside ExteriorSkin laterally."""
    sx = 1.0 if x >= 0 else -1.0
    ox = fuselage_outer_x(y, z, skin_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Mosquito FB Mk VI Cockpit Builder Context
# ---------------------------------------------------------------------------


class MosquitoShowcaseCockpit:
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
        tub_alb, tub_nrm, tub_orm = surface_maps["tub"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        ply_alb, ply_nrm, ply_orm = surface_maps["plywood"]
        steel_alb, steel_nrm, steel_orm = surface_maps["steel"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names avoid SpitfireCockpit.SetFinishes legacy overrides so Godot
        # preserves our procedural RAF BS 283 Grey-Green / Plywood / Crinkle PBR textures,
        # while matching cockpit_geometry.toml globs (*GreenFrame*, *Crackle*).
        panel_mat = image_material("MosquitoPanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("MosquitoBlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        tub_mat = image_material("MosquitoGreyGreenTub", tub_alb, tub_nrm, uv_scale=2.2, orm_path=tub_orm)
        frame_mat = image_material("MosquitoGreyGreenFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        ply_mat = image_material("MosquitoPlywood", ply_alb, ply_nrm, uv_scale=2.4, orm_path=ply_orm)
        steel_mat = image_material("MosquitoSteel", steel_alb, steel_nrm, uv_scale=4.0, orm_path=steel_orm)
        rubber_mat = image_material("MosquitoRubber", rub_alb, rub_nrm, uv_scale=6.0, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "flange": material("MosquitoGreyGreenFrameFlange", (.055, .072, .050), .68, .02),
            "plywood": ply_mat,
            "black": material("MosquitoBakelite", (.022, .020, .018), .38, .02),
            "steel": steel_mat,
            "alloy": material("MosquitoAlloy", (.44, .46, .43), .30, .86),
            "zinc": material("MosquitoFasteners", (.28, .29, .26), .40, .68),
            "brass": material("MosquitoBrass", (.42, .27, .082), .34, .84),
            "copper": material("MosquitoCopper", (.46, .20, .095), .38, .80),
            "red": material("MosquitoRed", (.44, .036, .022), .40, .05),
            "amber": material("MosquitoAmber", (.64, .34, .028), .42, .04),
            "yellow": material("MosquitoYellow", (.74, .48, .032), .44, .02),
            "green": material("MosquitoGreenLamp", (.065, .210, .088), .32, .04),
            "blue": material("MosquitoBlueOptic", (.048, .092, .135), .18, .22),
            "leather": material("MosquitoLeather", (.048, .032, .022), .72, .0),
            "canvas": material("MosquitoKhakiCanvas", (.165, .142, .082), .90, .0),
            "webbing": material("MosquitoWebbing", (.30, .25, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("MosquitoNeedle", (.84, .80, .60), .50, .04),
            "armour_edge": material("MosquitoArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("MosquitoReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("MosquitoSunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("MosquitoDialAtlas", atlas_path, roughness=.66, metallic=.04),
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
        spec = MOSQUITO_PLACARDS.get(slot_key)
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

    def screw(self, p, r: float = .0034, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0024, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0013
        self.rod("Recessed slot", center - along * r * .62, center + along * r * .62, .00042, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0024, mat_key: str = "zinc"):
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
        """Horizontal console placard oriented left-to-right for the seated pilot."""
        self.box(f"{key} backing", (x, y, z - .0022), (depth_x + .004, len_y + .004, .0035), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        if side < 0:
            pts = [(x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z), (x - hx, y - hy, z)]
        else:
            pts = [(x - hx, y + hy, z), (x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z)]
        return self.badge(key, pts)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new().data
        for i, point in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = point
        self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None, facing: str = "eye"):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "frame", facing=facing)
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

    def needle(self, name: str, xyz, r: float, width: float = .0016):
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
        tier2_instrument(self, name, x, y, z, r, action, tile, flange_mat, .94,
                         None, flange_frac=2.08, screw_r=.0020)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "MosquitoDialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "MosquitoDialAtlas") -> None:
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
        """Verify zero exterior skin penetration and exact pilot sightline before export."""
        skin_bvh = ext["skin_bvh"]
        canopy_bvh = ext["canopy_bvh"]
        # Check reflector center alignment to PILOT_EYE
        refl = bpy.data.objects.get("ReflectorPane")
        if refl is not None:
            pts = [refl.matrix_world @ v.co for v in refl.data.vertices]
            ctr = sum(pts, Vector((0, 0, 0))) / len(pts)
            lat_mm = abs(ctr.x - PILOT_EYE[0]) * 1000.0
            ver_mm = abs(ctr.z - PILOT_EYE[2]) * 1000.0
            print(f"ReflectorPane sightline offset: lateral={lat_mm:.2f} mm, vertical={ver_mm:.2f} mm")

        # Check all non-frame, non-glazing, non-shadow cockpit vertices against ExteriorSkin BVH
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
                # Only check below ExteriorSkin upper lip (above lip is canopy glazing volume)
                _, lip_z = skin_lip_at(p.y, skin_bvh)
                if p.z > lip_z - 0.004:
                    continue
                ox = fuselage_outer_x(p.y, p.z, skin_bvh)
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

        # Verify pilot eye is cleanly inside canopy
        eye_v = Vector(PILOT_EYE)
        loc, _, _, dist = canopy_bvh.find_nearest(eye_v)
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

        self.verify_against_exterior(ext)

        animated_parts: set[bpy.types.Object] = set()
        for node_name, parts, pivot, _ in self.animated_specs:
            pivot_vec = Vector(pivot)
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            mw = joined.matrix_world.copy()
            for v in joined.data.vertices:
                v.co = (mw @ v.co) - pivot_vec
            joined.matrix_world.identity()
            joined.location = pivot_vec
            self._assign_cubic_uvs(joined)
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

        triangles = 0
        surfaces = 0
        for obj in self.group.objects:
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
        print(f"Mosquito FB VI cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Watertight Moulded Birch-Plywood Cabin Tub, Bulkheads, Seats, Stick & Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: MosquitoShowcaseCockpit, ext: dict) -> None:
    skin_bvh = ext["skin_bvh"]

    # Span Y = -0.18 (rear canopy tail) forward to Y = +2.14 (windscreen foot / nose bulkhead)
    # strictly inset inside ExteriorSkin so ZERO gaps leak to sky/ground AND skin_penetration == 0.
    ys = [-0.18 + i * (2.14 - (-0.18)) / 34 for i in range(35)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        lip_x, lip_z = skin_lip_at(y, skin_bvh)
        # Ensure lip_z stays cleanly within fuselage wall shoulder
        z_top = min(0.70, max(0.470, lip_z - 0.008))
        z_levels = [
            FLOOR_Z - 0.04,
            FLOOR_Z + 0.04,
            -0.06,
            0.12,
            0.28,
            min(0.40, z_top - 0.045),
            z_top,
        ]
        inset = 0.016
        pts = [(0.0, y, FLOOR_Z - 0.055)]
        for z in z_levels:
            ox = min(
                fuselage_outer_x(y, z, skin_bvh),
                fuselage_outer_x(y, z + 0.005, skin_bvh),
                fuselage_outer_x(y, z - 0.005, skin_bvh),
            )
            m_z = 0.024 if z <= FLOOR_Z else inset
            x = max(0.14, min(ox - m_z, lip_x - 0.010 if z >= z_top - 0.01 else ox - m_z))
            pts.append(_clamp_inside_skin(x, y, z, skin_bvh, margin=m_z))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)

    # Main moulded birch-plywood cabin inner lining (RAF Grey-Green BS 283)
    c.skin("Moulded plywood cabin shell", rings, "paint", thickness=0.006, smooth=True)

    # Forward nose/bomb-bay bulkhead sealing Y = +2.12 & aft fuselage tail closure at Y = -0.18
    fwd_ring = rings[-1]
    c.plate("Forward nose timber bulkhead", [(p[0] * 0.96, p[2] - 0.004) for p in fwd_ring], 2.115, .018, "frame", .003)
    aft_tail_ring = rings[0]
    c.plate("Aft tail closure bulkhead", [(p[0] * 0.96, p[2] - 0.004) for p in aft_tail_ring], -0.180, .016, "frame", .003)

    # Main cabin aft timber/armour bulkhead directly behind pilot & navigator seats (Y = +0.34)
    # Sample exact fuselage width at every Z so bulkhead hugs strictly inside ExteriorSkin!
    y_aft = 0.335
    aft_zs = (FLOOR_Z, -0.06, 0.14, 0.34, 0.48, 0.56)
    aft_sb = [(fuselage_outer_x(y_aft, z, skin_bvh) - 0.022, z) for z in aft_zs]
    aft_sb.extend([(0.34, 0.65), (0.24, 0.73), (0.12, 0.77)])
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Cabin aft timber bulkhead", lip_aft, y_aft, .024, "paint", .005)
    # Pilot 11 mm steel back & head armour plate bolted to port side of aft bulkhead
    c.plate("Pilot back armour plate", [
        (PILOT_X - 0.19, 0.04), (PILOT_X + 0.19, 0.04),
        (PILOT_X + 0.19, 0.56), (PILOT_X + 0.15, 0.76),
        (PILOT_X - 0.15, 0.76), (PILOT_X - 0.19, 0.56),
    ], 0.362, .014, "frame", .005)
    for bx, bz in ((PILOT_X - 0.13, 0.72), (PILOT_X + 0.13, 0.72),
                   (PILOT_X - 0.15, 0.50), (PILOT_X + 0.15, 0.50)):
        c.disk("Armour plate bolt", (bx, 0.378, bz), .0055, .006, "alloy", 6, (0, 1, 0))
    # Pilot stitched leather head cushion
    c.box("Pilot headrest cushion", (PILOT_X, 0.402, 0.735), (.172, .054, .102), "leather", .020, smooth=True)

    # Aft equipment deck behind cabin bulkhead (Y = -0.18 .. +0.34) sealing beneath rear glazing
    aft_deck_rings = []
    for ay in (-0.18, 0.02, 0.19, 0.34):
        sx, sz = canopy_sill_at(ay)
        lx, lz = skin_lip_at(ay, skin_bvh)
        w = max(0.18, min(sx, lx) - 0.016)
        z_edge = min(sz - 0.018, lz - 0.008)
        aft_deck_rings.append([
            (-w, ay, z_edge), (-w * 0.55, ay, z_edge + 0.035),
            (0.0, ay, z_edge + 0.050), (w * 0.55, ay, z_edge + 0.035), (w, ay, z_edge),
        ])
    c.skin("Aft fuselage equipment deck", aft_deck_rings, "paint", thickness=0.006, smooth=False)

    # Forward anti-glare nose coaming deck sealing cleanly BEHIND the tilted main panel (Y = 1.522 .. 1.845)
    # Clamped strictly inside ExteriorSkin cutout (Y <= 1.85) with zero notch & zero penetration!
    cowl_ys = [1.522, 1.585, 1.65, 1.715, 1.78, 1.845]
    cowl_rings = []
    n_cx = 19
    for cy in cowl_ys:
        sx, sz = canopy_sill_at(cy)
        lx, lz = skin_lip_at(cy, skin_bvh)
        w = max(0.32, min(sx - 0.016, lx - 0.016))
        t = (cy - 1.522) / (1.845 - 1.522)
        z_ctr = 0.774 * (1.0 - t) + 0.590 * t
        z_side = min(sz - 0.010, lz - 0.008, 0.555 if cy < 1.80 else 0.505)
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * w
            z_p = z_side + (z_ctr - z_side) * max(0.0, 1.0 - u * u) ** 0.56
            row.append(_clamp_inside_skin(x, cy, z_p, skin_bvh, margin=0.016))
        cowl_rings.append(row)
    c.skin("Forward nose anti-glare coaming", cowl_rings, "black", thickness=0.006, smooth=True)
    # Coaming side cheek gussets sealing panel outer edges cleanly into cabin walls (behind panel backing)
    lx_seal, lz_seal = skin_lip_at(1.525, skin_bvh)
    _, cz_seal = canopy_sill_at(1.525)
    z_top_seal = min(lz_seal - 0.008, cz_seal - 0.004, 0.572)
    x_out_seal = fuselage_outer_x(1.525, 0.44, skin_bvh) - 0.012
    x_top_seal = min(lx_seal - 0.014, x_out_seal - 0.018)
    for side in (-1, 1):
        c.plate("Forward coaming side seal", [
            (side * 0.415, 0.355), (side * x_out_seal, 0.355),
            (side * x_top_seal, z_top_seal), (side * 0.415, 0.640),
        ], 1.528, .032, "black", .003)
    # Full-width dark baffle behind the instrument panel (Y = 1.548, Z >= 0.14 well above pedals)
    # sealing the under-deck nose opening beneath Forward nose anti-glare coaming (0.0 deg2 see-through).
    baffle_y = 1.548
    bx_lo = fuselage_outer_x(baffle_y, 0.14, skin_bvh) - 0.020
    bx_mid = fuselage_outer_x(baffle_y, 0.36, skin_bvh) - 0.020
    baffle_top = [(_clamp_inside_skin(p[0], baffle_y, p[2] - 0.002, skin_bvh, margin=0.018)) for p in cowl_rings[0]]
    baffle_poly = [(-bx_lo, 0.14), (bx_lo, 0.14), (bx_mid, 0.36)] + [(p[0], p[2]) for p in reversed(baffle_top)] + [(-bx_mid, 0.36)]
    c.plate("Panel lower nose baffle", baffle_poly, baffle_y, .010, "black", .002)

    # Internal laminated de Havilland birch-plywood cabin formers/ribs, longerons & wiring conduits
    for side in (-1, 1):
        for yf in (0.48, 0.72, 0.96, 1.20, 1.44, 1.68):
            lx, lz = skin_lip_at(yf, skin_bvh)
            # Keep port ribs neatly tucked under the port console zone so none poke above console deck
            z_hi = min(0.35, lz - 0.028) if (side < 0 and 0.72 <= yf <= 1.46) else min(0.48, lz - 0.028)
            rib_pts = []
            for z in (FLOOR_Z + 0.03, -0.06, 0.12, 0.26, z_hi):
                ox = fuselage_outer_x(yf, z, skin_bvh)
                rib_pts.append(_clamp_inside_skin(side * max(0.24, ox - 0.026), yf, z, skin_bvh, margin=0.024))
            # Laminated rectangular rib section (soft corners), not a round tube (IL-2 mosquito-fb6 frames).
            rib_path = [Vector(_clamp_inside_skin(q.x, q.y, q.z, skin_bvh, margin=0.024))
                        for q in smooth_path(rib_pts, 5)]
            rib_obj = sweep_closed(c, "Laminated birch cabin rib", rib_path,
                                   lambda _i, _s: superellipse(.0110, .0080, 20, .45, -.0080),
                                   lambda _p, sd=side: (-sd, 0.0, 0.0), "plywood")
            # The section's corners can reach past the skin where the hull pinches in at the lip.
            for v in rib_obj.data.vertices:
                cx_, cy_, cz_ = _clamp_inside_skin(v.co.x, v.co.y, v.co.z, skin_bvh, margin=0.003)
                v.co.x = cx_
            # Wooden corner fillet where the rib foot meets the floorboard.
            fx, _, fz = rib_pts[0]
            sweep_closed(c, "Rib foot plywood fillet",
                         [Vector((fx, yf - .022, fz - .024)), Vector((fx, yf + .022, fz - .024))],
                         lambda _i, _s, sd=side: [(0.0, 0.0), (sd * -.034, 0.0), (0.0, .046)],
                         lambda _p: (0.0, 0.0, 1.0), "plywood", smooth=False)
            for px, _, pz in rib_pts[1::2]:
                c.rivet("Rib brass woodscrew", (px - side * .008, yf, pz), (-side, 0, .20), .0024, "brass")

        # Longitudinal cabin stringers (RAF Grey-Green painted spruce/plywood)
        for z_str in (0.445, 0.295, 0.105, -0.095):
            str_pts = []
            for yf in (0.36, 0.62, 0.88, 1.14, 1.40, 1.66, 1.90):
                _, lz = skin_lip_at(yf, skin_bvh)
                if z_str > lz - 0.030:
                    continue
                ox = fuselage_outer_x(yf, z_str, skin_bvh)
                str_pts.append(_clamp_inside_skin(side * max(0.24, ox - 0.025), yf, z_str, skin_bvh, margin=0.022))
            if len(str_pts) >= 2:
                c.tube("Cabin fuselage longeron", str_pts, .0068, "frame", 3)

        # Lower sidewall hydraulic, pneumatic & electrical conduit bundle + clamp saddles
        for j, mkey in enumerate(("rubber", "rubber", "copper" if side < 0 else "blue")):
            pts = []
            zc = 0.015 + j * 0.024
            for yf in (0.42, 0.72, 1.02, 1.32, 1.62, 1.88):
                ox = fuselage_outer_x(yf, zc, skin_bvh)
                pts.append(_clamp_inside_skin(side * (ox - 0.034), yf, zc, skin_bvh, margin=0.030))
            c.tube("Sidewall control conduit", pts, .0052, mkey, 2)
        for yf in (0.58, 0.92, 1.26, 1.60):
            ox = fuselage_outer_x(yf, 0.04, skin_bvh)
            c.box("Conduit saddle bracket", (side * (ox - 0.028), yf, 0.040), (.018, .018, .072), "steel", .002)

    # Stiffened plywood cockpit floorboard + central spar/torque tunnel + anti-slip heel mat
    floor_rings = []
    for yf in (0.35, 0.68, 1.02, 1.36, 1.68, 2.00):
        ox = fuselage_outer_x(yf, FLOOR_Z, skin_bvh)
        w = max(0.42, ox - 0.024)
        floor_rings.append([(-w, yf, FLOOR_Z), (0.0, yf, FLOOR_Z - 0.004), (w, yf, FLOOR_Z)])
    c.skin("Cockpit plywood floorboard", floor_rings, "paint", thickness=0.014, smooth=False)
    # Exposed varnished plywood floor walkways + central wooden spine beam
    c.box("Central floor spine beam", (0.0, 1.18, FLOOR_Z + .026), (.078, 1.56, .048), "plywood", .008)
    for x_strip in (PILOT_X - 0.14, PILOT_X + 0.14, NAV_X - 0.12, NAV_X + 0.12):
        c.box("Floorboard batten", (x_strip, 1.18, FLOOR_Z + .011), (.028, 1.48, .009), "frame", .002)

    # Pilot ribbed vulcanized rubber heel mat
    c.box("Pilot rubber heel mat", (PILOT_X, 1.42, FLOOR_Z + .012), (.310, .340, .008), "rubber", .002)
    for j in range(10):
        c.box("Pilot heel mat rib", (PILOT_X, 1.27 + j * .032, FLOOR_Z + .018), (.288, .011, .006), "rubber", .0015)

    # Pilot Seat (Port, X = PILOT_X = -0.238, Y = 0.78) — authentic RAF tubular/bucket seat + Sutton harness
    _build_seat(c, "Pilot", PILOT_X, 0.775, FLOOR_Z, 0.390, 0.610, upholstery="leather", tilt=0.12)
    # Navigator / Observer Seat (Starboard, staggered slightly aft at X = +0.258, Y = 0.675)
    _build_seat(c, "Navigator", NAV_X, 0.675, FLOOR_Z, 0.380, 0.560, upholstery="canvas", tilt=0.10)

    # Authentic RAF Cast Alloy Twin-Bar Rudder Pedals + Toe Stirrups + Brake Cylinders + Canvas Straps (live)
    for s in (-1, 1):
        px = PILOT_X + s * 0.118
        pedal_name = "RudderPedalLeft" if s < 0 else "RudderPedalRight"
        pedal_parts = [
            c.rod("Rudder pedal torque tube", (px, 1.72, FLOOR_Z + 0.025), (px, 1.62, FLOOR_Z + 0.145), .012, "steel", 14),
            c.rod("Toe brake cylinder", (px + s * 0.024, 1.74, FLOOR_Z + 0.008),
                  (px + s * 0.024, 1.65, FLOOR_Z + 0.155), .013, "brass", 14),
            c.rod("Toe brake clevis", (px, 1.65, FLOOR_Z + 0.155),
                  (px + s * 0.024, 1.65, FLOOR_Z + 0.155), .007, "steel", 10),
            c.plate("RAF cast rudder pedal", [
                (px - 0.046, FLOOR_Z + 0.105), (px + 0.046, FLOOR_Z + 0.105),
                (px + 0.050, FLOOR_Z + 0.140), (px + 0.040, FLOOR_Z + 0.228),
                (px - 0.040, FLOOR_Z + 0.228), (px - 0.050, FLOOR_Z + 0.140),
            ], 1.605, .016, "alloy", .004),
            *[c.box("Rudder pedal tread rib", (px, 1.596, FLOOR_Z + 0.122 + i * .020),
                    (.074, .010, .005), "frame", .0015) for i in range(5)],
            c.tube("Rudder pedal toe stirrup", [
                (px - 0.042, 1.610, FLOOR_Z + 0.205), (px - 0.036, 1.568, FLOOR_Z + 0.195),
                (px + 0.036, 1.568, FLOOR_Z + 0.195), (px + 0.042, 1.610, FLOOR_Z + 0.205),
            ], .005, "steel", 3),
            c.tube("Rudder pedal toe strap", [
                (px - 0.044, 1.602, FLOOR_Z + 0.178), (px - 0.022, 1.576, FLOOR_Z + 0.186),
                (px + 0.022, 1.576, FLOOR_Z + 0.186), (px + 0.044, 1.602, FLOOR_Z + 0.178),
            ], .006, "webbing", 3),
        ]
        c.animated_specs.append((pedal_name, pedal_parts, (px, 1.605, FLOOR_Z + 0.145), None))

    # Articulated Cranked Control Column + Sculpted Pleated Bellows Boot + Asymmetric Half-Spectacle Yoke (live)
    c.box("Control column floor gimbal", (PILOT_X, 1.240, FLOOR_Z + 0.045), (.136, .136, .084), "frame", .010)
    c.disk("Control boot clamp collar", (PILOT_X, 1.240, FLOOR_Z + 0.090), .054, .014, "steel", 24, (0, 0, 1))
    n_rad, n_rings = 24, 15
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = FLOOR_Z + 0.092 + 0.092 * t
        cy_r = 1.240 - 0.008 * t
        base_r = 0.050 * (1.0 - t) ** 0.72 + 0.020 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0065 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.018, base_r + pleat)
        boot_rings.append([(PILOT_X + rr * math.cos(math.tau * j / n_rad),
                            cy_r + rr * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.skin("Control column bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    # Asymmetric Mosquito half-spectacle D-yoke centered at Z = 0.600 (60+ mm clear below panel sightline)
    yoke_pts = [
        (PILOT_X - 0.090, 1.182, 0.654),
        (PILOT_X - 0.092, 1.182, 0.602),
        (PILOT_X - 0.082, 1.182, 0.546),
        (PILOT_X - 0.036, 1.182, 0.526),
        (PILOT_X + 0.044, 1.182, 0.530),
        (PILOT_X + 0.088, 1.182, 0.562),
        (PILOT_X + 0.092, 1.182, 0.618),
        (PILOT_X + 0.072, 1.182, 0.652),
        (PILOT_X + 0.026, 1.182, 0.658),
    ]
    col_parts = [
        c.tube("Mosquito cranked control column", [
            (PILOT_X, 1.240, FLOOR_Z + 0.150),
            (PILOT_X, 1.236, 0.060),
            (PILOT_X, 1.216, 0.285),
            (PILOT_X, 1.192, 0.455),
            (PILOT_X, 1.184, 0.532),
        ], .020, "frame", 3),
        c.tube("Mosquito half-spectacle yoke", yoke_pts, .0135, "black", 3),
        c.disk("Yoke left terminal cap", (PILOT_X - 0.090, 1.182, 0.654), .0145, .008, "alloy", 16, (0, 0, 1)),
        c.disk("Yoke right terminal cap", (PILOT_X + 0.026, 1.182, 0.658), .0145, .008, "alloy", 16, (1, 0, 0)),
        c.box("Yoke center switch hub", (PILOT_X, 1.180, 0.568), (.074, .038, .058), "frame", .012),
        c.rod("Yoke stem collar", (PILOT_X, 1.182, 0.514), (PILOT_X, 1.182, 0.556), .014, "steel", 18),
        c.disk("Cannon firing button bezel", (PILOT_X - 0.018, 1.158, 0.576), .011, .007, "brass", 18),
        c.disk("Cannon firing button plunger", (PILOT_X - 0.018, 1.151, 0.576), .0075, .008, "red", 18),
        c.disk("MG firing button bezel", (PILOT_X + 0.018, 1.158, 0.576), .011, .007, "brass", 18),
        c.disk("MG firing button plunger", (PILOT_X + 0.018, 1.151, 0.576), .0075, .008, "black", 18),
        c.tube("Dunlop brake lever", [
            (PILOT_X - 0.068, 1.196, 0.628), (PILOT_X - 0.056, 1.224, 0.598),
            (PILOT_X - 0.044, 1.224, 0.560), (PILOT_X - 0.058, 1.196, 0.542),
        ], .0052, "alloy", 3),
        c.tube("Gunfire trigger cable", [
            (PILOT_X + 0.018, 1.198, 0.518), (PILOT_X + 0.024, 1.224, 0.340),
            (PILOT_X + 0.022, 1.246, 0.080), (PILOT_X + 0.014, 1.248, FLOOR_Z + 0.130),
        ], .0038, "rubber", 3),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (PILOT_X, 1.240, FLOOR_Z + 0.045), None))

    # Starboard lower forward crew entrance hatch frame & pull handle (authentic Mosquito feature)
    ox_h = fuselage_outer_x(1.26, 0.16, skin_bvh) - 0.022
    c.box("Crew hatch frame rail", (ox_h, 1.26, 0.34), (.024, .42, .028), "frame", .004)
    c.box("Crew hatch frame rail", (ox_h, 1.26, -0.06), (.024, .42, .028), "frame", .004)
    for hy in (1.06, 1.46):
        c.box("Crew hatch stile", (ox_h, hy, 0.14), (.024, .028, .42), "frame", .004)
    c.tube("Crew hatch pull handle", [
        (ox_h - 0.008, 1.18, 0.24), (ox_h - 0.040, 1.20, 0.24),
        (ox_h - 0.040, 1.32, 0.24), (ox_h - 0.008, 1.34, 0.24),
    ], .0085, "steel", 3)


def _build_seat(
    c: MosquitoShowcaseCockpit,
    name: str,
    x: float,
    y: float,
    floor: float,
    width: float,
    back_height: float,
    upholstery: str = "leather",
    tilt: float = 0.10,
) -> None:
    for s in (-1, 1):
        xx = x + s * width * 0.31
        c.box(f"{name} seat rail", (xx, y, floor + 0.018), (.038, .42, .034), "steel", .004)
        c.box(f"{name} seat pedestal", (xx, y - 0.026, floor + 0.074), (.046, .26, .106), "frame", .007)
    c.box(f"{name} seat pan", (x, y, floor + 0.142), (width, .330, .056), "paint", .018)
    c.box(f"{name} seat cushion", (x, y + 0.010, floor + 0.180), (width * 0.88, .286, .042),
          upholstery, .016, smooth=True)
    for s in (-1, 1):
        c.box(f"{name} seat side bolster", (x + s * width * 0.44, y - 0.005, floor + 0.195),
              (.038, .295, .092), "frame", .012)
    c.box(f"{name} backrest shell", (x, y - 0.152, floor + 0.158 + back_height * 0.5),
          (width, .044, back_height), "paint", .014, (tilt, 0, 0))
    c.box(f"{name} backrest pad", (x, y - 0.118, floor + 0.168 + back_height * 0.5),
          (width * 0.86, .046, back_height * 0.90), upholstery, .018, (tilt, 0, 0), smooth=True)
    # 4-point RAF Sutton webbing harness straps + brass adjusters + quick-release box
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin(f"{name} shoulder harness", [[(u - .021, yy, zz), (u + .021, yy, zz)] for yy, zz in (
            (y - 0.160, floor + 0.155 + back_height),
            (y - 0.106, floor + 0.150 + back_height),
            (y - 0.088, floor + 0.148 + back_height * 0.68),
            (y - 0.075, floor + 0.146 + back_height * 0.36),
            (y + 0.036, floor + 0.203),
            (y + 0.108, floor + 0.203),
        )], "webbing", .003)
        c.box(f"{name} harness adjuster", (u, y - 0.068, floor + 0.146 + back_height * 0.36),
              (.048, .018, .026), "brass", .003)
    c.skin(f"{name} lap harness", [[(xx, y - 0.014, zz), (xx, y + 0.028, zz)] for xx, zz in (
        (x - width * 0.46, floor + 0.148),
        (x - width * 0.38, floor + 0.203),
        (x + width * 0.38, floor + 0.203),
        (x + width * 0.46, floor + 0.148),
    )], "webbing", .003)
    c.disk(f"{name} Sutton release box", (x, y + 0.010, floor + 0.204), .028, .016, "brass", 20, (0, 0, 1))


# ---------------------------------------------------------------------------
# Canopy Glazing, Thick Armoured Flat Windscreen, Swept Framing & Sill Skirts
# ---------------------------------------------------------------------------


def build_canopy(c: MosquitoShowcaseCockpit, ext: dict) -> None:
    skin_bvh = ext["skin_bvh"]
    rings_ext = [[(x, _y(station), z) for x, z in ring] for station, ring in CANOPY_SECTIONS]

    # Radially inset interior glazing by 4.5 mm toward centerline so it sits strictly inside exterior glazing
    rings = []
    for ring in rings_ext:
        cy = ring[0][1]
        ctr = Vector((0.0, cy, 0.56))
        in_ring = []
        for p in ring:
            v = Vector(p)
            rad = v - ctr
            if rad.length > 0.02:
                v = ctr + rad * ((rad.length - 0.0045) / rad.length)
            in_ring.append(tuple(v))
        rings.append(in_ring)

    # 1. Wide Flat Bulletproof Armoured Windscreen (`ArmourPane`, X = +-0.345..+-0.355) + `ArmourEdge`
    outer_ws = [
        Vector(rings[0][1]),  # bottom-port (-0.345, 1.92, 0.608)
        Vector(rings[0][5]),  # bottom-stbd (+0.345, 1.92, 0.608)
        Vector(rings[1][5]),  # top-stbd (+0.355, 1.48, 0.962)
        Vector(rings[1][1]),  # top-port (-0.355, 1.48, 0.962)
    ]
    pane_n = (outer_ws[1] - outer_ws[0]).cross(outer_ws[3] - outer_ws[0]).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    ws_mid = sum(outer_ws, Vector((0, 0, 0))) * 0.25
    outer_trim = [p + (ws_mid - p).normalized() * 0.005 + pane_n * 0.004 for p in outer_ws]
    inner_ws = [p + Vector((0.0, -0.012, 0.002)) + (ws_mid - p).normalized() * 0.002 for p in outer_trim]
    c.pane("ArmourPane", [tuple(p) for p in inner_ws])

    armour_edge_obj = c.mesh(
        "ArmourEdge",
        [tuple(p) for p in outer_trim] + [tuple(p) for p in inner_ws],
        [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        "armour_edge",
        smooth=False,
    )
    c.live.append(armour_edge_obj)

    # Slim tucked U-channel Armour rebate flush inside the single windscreen frame (no doubled A-pillars)
    rebate_prof = [
        (-0.0052, 0.0000), (0.0052, 0.0000),
        (0.0058, 0.0024), (0.0052, 0.0075),
        (0.0036, 0.0095), (-0.0036, 0.0095),
        (-0.0052, 0.0075), (-0.0058, 0.0024),
    ]
    for i in range(4):
        a, b = inner_ws[i], inner_ws[(i + 1) % 4]
        pts_e = [a.lerp(b, k / 5.0) for k in range(6)]
        c.swept_section("Inner ArmourRebate", pts_e, rebate_prof, lambda _p: pane_n, "frame",
                        split_deg=24.0, flange_mat="flange", flange_edges=(4, 5, 6))
        if i in (1, 2, 3):
            for t in (.18, .50, .82):
                bp = a.lerp(b, t) + pane_n * 0.0095
                c.disk("Armour rebate bolt", bp, .0024, .0030, "alloy", 6, tuple(pane_n))

    # Interior manual windscreen wiper arm parked low/starboard on inner ArmourPane face (X = 0.00..0.18, clear of boreline)
    wiper_base = inner_ws[0].lerp(inner_ws[1], 0.50) + (inner_ws[3] - inner_ws[0]).normalized() * 0.010 + pane_n * 0.004
    wiper_tip = inner_ws[0].lerp(inner_ws[1], 0.68).lerp(inner_ws[2], 0.14) + pane_n * 0.004
    c.disk("Windscreen wiper spindle", tuple(wiper_base), .0070, .006, "black", 14, tuple(pane_n))
    c.rod("Windscreen wiper arm", tuple(wiper_base), tuple(wiper_tip), .0024, "steel", 10)
    w_blade_a = inner_ws[0].lerp(inner_ws[1], 0.60).lerp(inner_ws[2], 0.06) + pane_n * 0.004
    w_blade_b = inner_ws[0].lerp(inner_ws[1], 0.78).lerp(inner_ws[2], 0.22) + pane_n * 0.004
    c.rod("Windscreen wiper blade", tuple(w_blade_a), tuple(w_blade_b), .0028, "black", 10)

    # 2. Fixed Side QuarterPanes (`j==0, i in (0, 5)`) + Hood, Blown Blisters & Rear Glazing (`HoodPane`)
    quarter_parts = []
    hood_parts = []
    for j in range(len(rings) - 1):
        for i in range(6):
            if j == 0 and i in (1, 2, 3, 4):
                continue  # Handled by ArmourPane
            p00, p10 = Vector(rings[j][i]), Vector(rings[j][i + 1])
            p11, p01 = Vector(rings[j + 1][i + 1]), Vector(rings[j + 1][i])
            if j == 2 and i in (0, 5):
                # Blown side observation blister hugging exterior CanopyHoodGlass 4-tri pyramid
                # (0.095 m exterior apex -> 0.094 m tent on 4.5 mm inset rings stays 4.5-5.5 mm inside).
                s_sign = -1.0 if i == 0 else 1.0
                grid_rings = []
                nu, nv = 5, 5
                for iu in range(nu):
                    u = iu / (nu - 1)
                    row = []
                    for iv in range(nv):
                        v = iv / (nv - 1)
                        base = (p00 * (1 - u) * (1 - v) + p10 * u * (1 - v)
                                + p11 * u * v + p01 * (1 - u) * v)
                        tent = 2.0 * min(u, 1.0 - u, v, 1.0 - v)
                        bulge = 0.094 * tent
                        row.append((base.x + s_sign * bulge, base.y, base.z))
                    grid_rings.append(row)
                hood_parts.append(c.skin("Blown blister glazing", grid_rings, "glass", smooth=True))
            elif j == 0 and i in (0, 5):
                quarter_parts.append(c.mesh("Quarter windscreen glazing",
                                            [tuple(p00), tuple(p10), tuple(p11), tuple(p01)],
                                            [(0, 1, 2, 3)], "glass", smooth=True))
            else:
                hood_parts.append(c.mesh("Canopy glazing pane",
                                         [tuple(p00), tuple(p10), tuple(p11), tuple(p01)],
                                         [(0, 1, 2, 3)], "glass", smooth=True))

    c.live.append(join_cockpit_meshes("QuarterPanes", quarter_parts, c.group))
    c.live.append(join_cockpit_meshes("HoodPane", hood_parts, c.group))

    # 3. Structural Swept U-Channel Canopy Bows, Roof Rails, Sill Rails & Rubber Seals
    bow_prof = [
        (-0.0110, 0.0000), (0.0110, 0.0000),
        (0.0125, 0.0040), (0.0115, 0.0135),
        (0.0080, 0.0165), (0.0068, 0.0220),
        (0.0036, 0.0240), (-0.0036, 0.0240),
        (-0.0068, 0.0220), (-0.0080, 0.0165),
        (-0.0115, 0.0135), (-0.0125, 0.0040),
    ]
    light_prof = [(u * 0.78, v * 0.80) for u, v in bow_prof]
    rail_prof = [
        (-0.0105, 0.000), (0.0105, 0.000),
        (0.0115, 0.004), (0.0105, 0.015),
        (0.0068, 0.018), (-0.0068, 0.018),
        (-0.0105, 0.015), (-0.0115, 0.004),
    ]
    seal_prof = [(-0.0024, 0.000), (0.0024, 0.000), (0.0024, 0.0038), (-0.0024, 0.0038)]

    def _subdivide_poly(pts, step=0.05):
        out = []
        vecs = [Vector(p) for p in pts]
        for a, b in zip(vecs, vecs[1:]):
            n = max(2, math.ceil((b - a).length / step))
            out.extend(a.lerp(b, k / n) for k in range(n))
        out.append(vecs[-1])
        return [tuple(v) for v in out]

    shadows = []
    # Real Mosquito FB VI (DCS & IL-2 refs):
    # - j=1 (windscreen header, y=+1.48): top header ONLY (CrownL/CrownR) — no vertical SideL/SideR drop pillar!
    # - Side-window DV/blister divider sits aft at shoulder station y≈+1.00 (t=0.40 between rings[2] and rings[3]),
    #   following the exact blown-blister glazing contour with zero transverse overhead hoop.
    for name, j, prof, active_segs in (
        ("Inner WindscreenFoot", 0, light_prof, (("SideL", 0, 2), ("CrownL", 1, 4), ("CrownR", 3, 6), ("SideR", 5, 7))),
        ("Inner Windscreen", 1, bow_prof, (("CrownL", 1, 4), ("CrownR", 3, 6))),
        ("Inner SideLightAft", 3, bow_prof, (("SideL", 0, 2), ("CrownL", 1, 4), ("CrownR", 3, 6), ("SideR", 5, 7))),
        ("Inner RearArch", 4, light_prof, (("SideL", 0, 2), ("CrownL", 1, 4), ("CrownR", 3, 6), ("SideR", 5, 7))),
        ("Inner RearTail", 5, light_prof, (("SideL", 0, 2), ("CrownL", 1, 4), ("CrownR", 3, 6), ("SideR", 5, 7))),
    ):
        cy = rings[j][0][1]
        ctr = Vector((0.0, cy, 0.42))
        for seg_tag, s_lo, s_hi in active_segs:
            seg_pts = _subdivide_poly(rings[j][s_lo:s_hi], step=0.06)
            seg_name = f"{name}{seg_tag}"
            c.swept_section(seg_name, seg_pts, prof, lambda p, cc=ctr: (cc - p).normalized(),
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8))
            shadows.append(c.tube(f"CabinShadowCanopy_{seg_name.removeprefix('Inner ')}", seg_pts, .007, "frame", 2))
            if j in (1, 3):
                seal_pts = [tuple(Vector(p) + (ctr - Vector(p)).normalized() * 0.005) for p in seg_pts]
                c.swept_section(f"{seg_name} seal", seal_pts, seal_prof,
                                lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
            # Dome retaining screws placed strictly along authored bow segments (never over omitted spans
            # or below the rear dorsal spine shoulder on j==4 SideL/SideR)
            if (j in (1, 3) or (j == 4 and seg_tag in ("CrownL", "CrownR"))) and len(seg_pts) >= 4:
                step_s = max(2, len(seg_pts) // 3)
                for idx in range(1, len(seg_pts) - 1, step_s):
                    p = Vector(seg_pts[idx])
                    in_n = (ctr - p).normalized()
                    c.screw(tuple(p + in_n * (0.022 if prof is bow_prof else 0.018)), .0028, tuple(in_n))

    # Side-window divider pillars at shoulder station y ≈ +1.00 (v = 0.40 along rings[2]..rings[3] blown blister)
    v_div = 0.40
    for seg_tag, i_side, s_sign in (("SideL", 0, -1.0), ("SideR", 5, 1.0)):
        p00, p10 = Vector(rings[2][i_side]), Vector(rings[2][i_side + 1])
        p01, p11 = Vector(rings[3][i_side]), Vector(rings[3][i_side + 1])
        n_div = 12
        seg_pts = []
        for iu in range(n_div + 1):
            u = iu / n_div
            base = (p00 * (1.0 - u) * (1.0 - v_div) + p10 * u * (1.0 - v_div)
                    + p11 * u * v_div + p01 * (1.0 - u) * v_div)
            bulge = 0.092 * math.sin(math.pi * u) * math.sin(math.pi * v_div)
            seg_pts.append((base.x + s_sign * bulge, base.y, base.z))
        cy_div = seg_pts[0][1]
        ctr_div = Vector((0.0, cy_div, 0.42))
        seg_name = f"Inner SideLightFront{seg_tag}"
        c.swept_section(seg_name, seg_pts, light_prof, lambda p, cc=ctr_div: (cc - p).normalized(),
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8))
        shadows.append(c.tube(f"CabinShadowCanopy_{seg_name.removeprefix('Inner ')}", seg_pts, .007, "frame", 2))
        seal_pts = [tuple(Vector(p) + (ctr_div - Vector(p)).normalized() * 0.005) for p in seg_pts]
        c.swept_section(f"{seg_name} seal", seal_pts, seal_prof,
                        lambda p, cc=ctr_div: (cc - p).normalized(), "rubber", split_deg=35.0)
        for idx in range(2, len(seg_pts) - 2, 4):
            p = Vector(seg_pts[idx])
            in_n = (ctr_div - p).normalized()
            c.screw(tuple(p + in_n * 0.018), .0028, tuple(in_n))

    # Longitudinal Sill & Roof Rails segmented per bay (compact cross-section depth < 35 mm)
    for seg_name, j0, j1 in (
        ("Windscreen", 0, 1),
        ("HoodFront", 1, 2),
        ("Hood", 2, 3),
        ("Rear", 3, 4),
        ("Tail", 4, 5),
    ):
        for i, role_prefix in ((0, "SillL"), (1, "PostL" if j0 == 0 else "RoofL"),
                               (5, "PostR" if j0 == 0 else "RoofR"), (6, "SillR")):
            rname = f"Inner {seg_name}{role_prefix}"
            path_pts = _subdivide_poly([rings[j0][i], rings[j1][i]], step=0.08)
            s = -1.0 if i in (0, 1) else 1.0
            in_dir = Vector((-s * 0.78, 0.0, -0.58 if i in (1, 5) else -0.45)).normalized()
            c.swept_section(rname, path_pts, rail_prof, lambda _p, d=in_dir: d,
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
            shadows.append(c.tube(f"CabinShadowCanopy_{rname.removeprefix('Inner ')}", path_pts, .007, "frame", 2))

    # Overhead escape-hatch centerline cross-brace along arched crown (index 3)
    hatch_pts = _subdivide_poly([rings[1][3], rings[2][3], rings[3][3]], step=0.08)
    c.swept_section("Inner OverheadHatchBar", hatch_pts, light_prof,
                    lambda _p: Vector((0.0, 0.0, -1.0)), "frame", split_deg=26.0,
                    flange_mat="flange", flange_edges=(4, 5, 6, 7, 8))

    # Aft Perspex stop fittings at k=3 (behind pilot head; protruding k=2 forward rod & overhead grab handle removed)
    for side, j in ((-1, 1), (1, 5)):
        x, yy, z = rings[3][j]
        c.rod("Perspex stop fitting", (x - side * .018, yy - .012, z - .014),
              (x - side * .018, yy + .012, z - .014), .0065, "steel", 16)

    # 4. Watertight Inner Canopy Sill Fairing Skirts & Windscreen Foot Deck Skirt
    skirt_ys = [2.12, 1.91, 1.70, 1.49, 1.28, 1.05, 0.80, 0.54, 0.36, 0.16, 0.00, -0.21]
    for side in (-1, 1):
        s_top = []
        s_mid = []
        s_bot = []
        for sy in skirt_ys:
            cx, cz = canopy_sill_at(sy)
            lx, lz = skin_lip_at(sy, skin_bvh)
            x_top = cx - 0.006
            z_top = cz - 0.002
            z_mid = 0.5 * (z_top + min(lz, z_top - 0.02))
            x_mid = min(x_top, lx - 0.006)
            z_bot = min(lz - 0.058, z_top - 0.088)
            ox_b = fuselage_outer_x(sy, z_bot, skin_bvh)
            x_bot = min(ox_b - 0.016, x_mid - 0.004)
            s_top.append((side * x_top, sy, z_top))
            s_mid.append((side * x_mid, sy, z_mid))
            s_bot.append(_clamp_inside_skin(side * x_bot, sy, z_bot, skin_bvh, margin=0.015))
        rows = [s_top, s_mid, s_bot] if side > 0 else [s_bot, s_mid, s_top]
        c.skin(f"Inner SillSkirt{'R' if side > 0 else 'L'}", rows, "frame", thickness=0.007, smooth=True)

        pad_pts = []
        for sy in (0.38, 0.54, 0.80, 1.05, 1.28, 1.50, 1.70):
            cx, cz = canopy_sill_at(sy)
            lx, lz = skin_lip_at(sy, skin_bvh)
            pad_pts.append((side * (min(cx, lx) - 0.022), sy, min(cz, lz + 0.028) - 0.012))
        c.tube(f"Inner SillPad{'R' if side > 0 else 'L'}", pad_pts, .0095, "rubber", 3)

    # Forward nose-deck sealing skirt under WindscreenFootBow (rings[0]) tucked into nose deck
    fwd_top = rings[0]
    fwd_bot = [_clamp_inside_skin(p[0] * 0.94, p[1] + 0.010, p[2] - 0.085, skin_bvh, margin=0.015) for p in rings[0]]
    c.skin("Inner WindscreenDeckSkirt", [fwd_top, fwd_bot], "frame", thickness=0.008, smooth=False)

    # Rear tail fairing collar under RearTail (rings[5]) tucked into dorsal spine
    rear_top = rings[5]
    rear_bot = [_clamp_inside_skin(p[0] * 0.95, p[1] - 0.04, p[2] - 0.060, skin_bvh, margin=0.015) for p in rings[5]]
    c.skin("Inner RearTailSkirt", [rear_top, rear_bot], "frame", thickness=0.007, smooth=False)

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Stepped RAF Main Panel, Blind-Flying 6-Pack, Twin-Merlin Bank & Mk II Sight
# ---------------------------------------------------------------------------


def _front_fascia(c: MosquitoShowcaseCockpit, name: str, outline_xz: list[tuple[float, float]],
                  y_front: float, mat_key: str) -> bpy.types.Object:
    """Create a single-sided -Y front fascia polygon so panel-angle checks never see back faces."""
    verts = [(x, y_front, z) for x, z in outline_xz]
    obj = c.mesh(name, verts, [tuple(range(len(verts)))], mat_key, smooth=False)
    if obj.data.polygons[0].normal.y > 0:
        obj.data.flip_normals()
    return obj


def _eye_facing_axes(center, eye) -> tuple[Vector, Vector, Vector]:
    n = (Vector(eye) - Vector(center)).normalized()
    right = Vector((0.0, 0.0, 1.0)).cross(n).normalized()
    up = n.cross(right).normalized()
    return right, up, n


def _tilted_dial(c: MosquitoShowcaseCockpit, name: str, center, r: float, eye, tile_key: str) -> None:
    right, up, n = _eye_facing_axes(center, eye)
    cp = Vector(center)
    c.disk(f"{name} rim", tuple(cp - n * 0.005), r * 1.14, .007, "black", 24, tuple(n))
    n_seg = 28
    verts = [
        tuple(cp + n * 0.001 + right * (r * 0.94 * math.cos(math.tau * k / n_seg))
              + up * (r * 0.94 * math.sin(math.tau * k / n_seg)))
        for k in range(n_seg)
    ]
    d_obj = c.card(name, verts, [tuple(range(n_seg))], "dial")
    uv = d_obj.data.uv_layers.new().data
    for k in range(n_seg):
        a = math.tau * k / n_seg
        uv[k].uv = c.uv(tile_key, 0.5 + 0.48 * math.cos(a), 0.5 + 0.48 * math.sin(a))
    c.atlas_objects.add(d_obj)
    glass_verts = [
        tuple(cp + n * 0.003 + right * (r * 0.94 * math.cos(math.tau * k / n_seg))
              + up * (r * 0.94 * math.sin(math.tau * k / n_seg)))
        for k in range(n_seg)
    ]
    c.covers.append(c.mesh(f"{name} glass", glass_verts, [tuple(range(n_seg))], "glass", smooth=False))


def build_panel(c: MosquitoShowcaseCockpit, ext: dict) -> None:
    panel_start_objs = set(c.group.objects)
    panel_start_anim = len(c.animated_specs)

    # Full-width two-seat Mosquito instrument fascia (single-sided -Y crackle face over frame backing)
    panel_outline = [
        (-0.478, 0.392), (0.478, 0.392), (0.486, 0.540), (0.452, 0.676),
        (0.392, 0.754), (0.265, 0.780), (-0.265, 0.780), (-0.392, 0.754),
        (-0.452, 0.676), (-0.486, 0.540),
    ]
    c.plate("Main instrument board backing", panel_outline, PANEL_Y + 0.011, .022, "frame", .004)
    _front_fascia(c, "Main instrument board face", panel_outline, PANEL_Y - 0.001, "panel")

    # Panel support gussets & mounting screws
    for sx in (-0.448, 0.448):
        c.box("Panel mount support angle", (sx, PANEL_Y + .085, 0.460), (.046, .146, .136), "frame", .006)
        for sz in (0.425, 0.560):
            c.screw((sx, PANEL_Y - .003, sz), .0038)

    # 1. AP 2019E & USAF 109976 Far-Port 2x5 Twin-Merlin Engine Cluster (X = -0.398 & -0.330, r = 0.023)
    # Row order top-to-bottom matches A.P. 2019E Fig. 1 (#6 RPM, #5 Boost, #3 OilTemp, #4 OilPress, #2 Coolant)
    # and USAF DH-98 photo 109976 (RPM -> Boost -> OIL TEMP -> Oil Press -> RAD TEMP above P.8 compass).
    merlin_dials = (
        ("RpmLeft", -0.398, 0.680, 0.023, "needle", "RpmLeft"),
        ("RpmRight", -0.330, 0.680, 0.023, "needle", "RpmRight"),
        ("BoostLeft", -0.398, 0.616, 0.023, "needle", "BoostLeft"),
        ("BoostRight", -0.330, 0.616, 0.023, "needle", "BoostRight"),
        ("OilTempLeft", -0.398, 0.552, 0.023, "needle", "OilTempLeft"),
        ("OilTempRight", -0.330, 0.552, 0.023, "needle", "OilTempRight"),
        ("OilPressureL", -0.398, 0.488, 0.023, None, "OilPressureL"),
        ("OilPressureR", -0.330, 0.488, 0.023, None, "OilPressureR"),
        ("CoolantLeft", -0.398, 0.424, 0.023, "needle", "CoolantLeft"),
        ("CoolantRight", -0.330, 0.424, 0.023, "needle", "CoolantRight"),
    )
    for name, ix, iz, ir, action, tile_key in merlin_dials:
        c.instrument(name, ix, PANEL_Y - .003, iz, ir, action, tile=tile_key, flange_mat="black")

    # AP 2019E items 5 & 21 above Merlin cluster: Fuel Pressure & Immersed Pump Warning Box
    c.box("Fuel and pump warning box", (-0.364, PANEL_Y - .014, 0.728), (.098, .026, .038), "frame", .004)
    c.placard_front("FuelLamps", -0.364, PANEL_Y - .028, 0.736, 0.088, 0.088 / 4.4)
    for wx, wmat in ((-0.392, "red"), (-0.364, "red"), (-0.336, "yellow")):
        c.disk("Fuel warning lamp bezel", (wx, PANEL_Y - .028, 0.716), .0054, .004, "steel", 14)
        c.disk("Fuel warning lamp lens", (wx, PANEL_Y - .031, 0.716), .0036, .004, wmat, 14)

    # 2. Stepped Shock-Mounted RAF Blind-Flying 6-Pack Sub-Panel (ahead of pilot eye X = -0.238)
    blind_outline = [
        (-0.284, 0.552), (0.018, 0.552), (0.024, 0.580), (0.024, 0.742),
        (-0.002, 0.766), (-0.262, 0.766), (-0.284, 0.738),
    ]
    c.plate("Blind-flying shadow gasket", [(x * 0.995, z) for x, z in blind_outline], BLIND_Y + .014, .008, "rubber", .002)
    c.plate("RAF blind-flying backing", blind_outline, BLIND_Y + .007, .012, "frame", .0025)
    _front_fascia(c, "RAF blind-flying sub-panel", blind_outline, BLIND_Y, "blind")
    for sx_b, sz_b in ((-0.272, 0.564), (-0.272, 0.734), (0.010, 0.746), (0.010, 0.564)):
        c.disk("Blind-panel Lord mount", (sx_b, BLIND_Y - .004, sz_b), .0085, .008, "rubber", 14)
        c.screw((sx_b, BLIND_Y - .009, sz_b), .0034)

    blind_dials = (
        ("Airspeed", -0.228, 0.706, 0.037, "needle", "black"),
        ("Horizon", -0.132, 0.708, 0.040, "horizon", "black"),
        ("Climb", -0.036, 0.706, 0.036, "needle", "black"),
        ("Altitude", -0.228, 0.606, 0.037, None, "black"),
        ("Direction", -0.132, 0.606, 0.038, "card", "black"),
        ("TurnSlip", -0.036, 0.606, 0.035, None, "black"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat)

    # Dual Altimeter needles (100 ft main hand + 1000 ft inset dial)
    c.face("Altimeter thousands inset", (-0.228, BLIND_Y - .009, 0.594), 0.0120, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.228, BLIND_Y - .0125, 0.594), 0.0108, .0008)
    c.needle("NeedleAltitude", (-0.228, BLIND_Y - .0145, 0.606), 0.033, .0016)
    c.disk("Altimeter center cap", (-0.228, BLIND_Y - .016, 0.606), .0034, .002, "black", 14)

    # Live SlipBall cleanly nestled at lower arc of Artificial Horizon
    c.live.append(c.disk("SlipBall", (-0.132, BLIND_Y - .017, 0.676), .0036, .005, "ink", 18))

    # 3. AP 2019E Fig. 1 (#35-#38, #29, #32) & USAF 109976 Lower-Centre Systems Directly Below 6-Pack:
    # Undercarriage/Flap position gauges, Triple Brake Pressure, Oxygen Mk VIIIC, Chassis lamps & Hydraulic levers.
    sys_dials = (
        ("UndercarriageInd", -0.214, 0.506, 0.024, None, "UndercarriageInd"),
        ("FlapInd", -0.132, 0.506, 0.024, None, "FlapInd"),
        ("TriplePress", -0.214, 0.438, 0.024, None, "TriplePress"),
        ("Oxygen", -0.132, 0.438, 0.024, None, "Oxygen"),
    )
    for name, ix, iz, ir, action, tile_key in sys_dials:
        c.instrument(name, ix, PANEL_Y - .003, iz, ir, action, tile=tile_key, flange_mat="black")

    # Undercarriage Indicator Lamp Box + Live Slotted Flap/Gear Levers directly right of lower 6-pack gauges
    # (AP 2019E #32 GearLever / #29 FlapLever at X = +0.028, clear of half-spectacle yoke right horn).
    c.box("Undercarriage indicator box", (0.028, PANEL_Y - .010, 0.514), (.088, .018, .048), "frame", .004)
    c.placard_front("Undercarriage", 0.028, PANEL_Y - .021, 0.527, 0.080, 0.080 / 4.08)
    for gx, gname, gmat in (
        (0.004, "GearDownLeft", "green"),
        (0.028, "GearUp", "red"),
        (0.052, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .020, 0.502), .0080, .005, "steel", 18)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .023, 0.502), .0056, .006, gmat, 18))

    # Vertical slotted hydraulic Flap & Undercarriage selector gate (live GearLever & FlapLever)
    c.box("Hydraulic selector gate", (0.028, PANEL_Y - .016, 0.436), (.084, .028, .088), "frame", .004)
    c.placard_front("Pneumatic", 0.028, PANEL_Y - .031, 0.468, 0.076, 0.019)
    for hx, node_name, hcol, hz_end in (
        (0.012, "GearLever", "red", 0.402),
        (0.044, "FlapLever", "yellow", 0.448),
    ):
        c.box(f"{node_name} slot", (hx, PANEL_Y - .031, 0.424), (.012, .008, .062), "black", .001)
        lever_parts = [
            c.rod(f"{node_name} stem", (hx, PANEL_Y - .024, 0.424), (hx, PANEL_Y - .084, hz_end), .0046, "steel", 12),
            c.knob_sculpted(f"{node_name} grip", hx, PANEL_Y - .090, hz_end, .0105, .0105, .0105, hcol),
        ]
        c.animated_specs.append((node_name, lever_parts, (hx, PANEL_Y - .024, 0.424), None))

    # 4. AP 2019E Fig. 1 (#18, #22, #23, #25) Upper-Starboard Magneto/Starter Switch Box & Feathering Buttons
    # Mounted directly to starboard of the RAF Blind-Flying 6-Pack (X = +0.175, Z = 0.598..0.692).
    c.box("Magneto switch box", (0.175, PANEL_Y - .014, 0.692), (.172, .026, .098), "black", .005)
    c.placard_front("Magnetos", 0.175, PANEL_Y - .029, 0.725, 0.124, 0.030)
    for mx in (0.124, 0.158, 0.192, 0.226):
        c.disk("Magneto switch collar", (mx, PANEL_Y - .028, 0.694), .0065, .006, "brass", 14)
        c.rod("Magneto toggle lever", (mx, PANEL_Y - .031, 0.694), (mx, PANEL_Y - .044, 0.703), .0024, "alloy", 10)
    for sx_st in (0.144, 0.206):
        c.disk("Starter button guard", (sx_st, PANEL_Y - .028, 0.660), .011, .008, "brass", 18)
        c.disk("Starter push button", (sx_st, PANEL_Y - .033, 0.660), .0070, .008, "black", 16)

    # Prominent twin red-guarded Propeller Feathering buttons directly below Magneto/Starter box (AP 2019E #25)
    c.box("Feathering button box", (0.175, PANEL_Y - .014, 0.598), (.142, .026, .054), "frame", .004)
    for fx_fe in (0.136, 0.214):
        c.disk("Feathering button guard", (fx_fe, PANEL_Y - .029, 0.598), .015, .008, "red", 18)
        c.disk("Feathering button cap", (fx_fe, PANEL_Y - .035, 0.598), .0095, .007, "black", 16)

    # Lower-Starboard Armament, Bomb & Gun Selector Control Box (AP 2019E #30/#31)
    c.box("Armament control panel", (0.195, PANEL_Y - .016, 0.460), (.204, .030, .104), "black", .006)
    c.placard_front("Armament", 0.195, PANEL_Y - .033, 0.496, 0.176, 0.030)
    for row_i, rz in enumerate((0.466, 0.430)):
        for col_i in range(4):
            sx_a = 0.126 + col_i * 0.044
            c.disk("Armament switch nut", (sx_a, PANEL_Y - .032, rz), .0060, .005, "steel", 14)
            c.rod("Armament switch dolly", (sx_a, PANEL_Y - .034, rz),
                  (sx_a, PANEL_Y - .047, rz + (0.008 if (row_i == 0 and col_i < 2) else -0.006)), .0022, "alloy", 10)
            if row_i == 0 and col_i == 0:
                c.box("Master arm safety cover", (sx_a, PANEL_Y - .040, rz + .004), (.015, .015, .020), "red", .002)

    # 5. Upper-Right AP 2019E YawTrim Arc + Live RudderTrimWheel & RollTrim Handwheel
    c.instrument("YawTrim", 0.376, PANEL_Y - .003, 0.700, 0.028, "needle", flange_mat="black")
    c.placard_front("RudderTrim", 0.376, PANEL_Y - .005, 0.656, 0.084, 0.084 / 3.4)
    c.disk("Rudder trim boss", (0.376, PANEL_Y - .016, 0.600), .012, .028, "steel", 16)
    rtw_before = set(c.group.objects)
    knurled_handwheel(c, "Rudder trim", (0.376, PANEL_Y - .036, 0.600), (0, -1, 0),
                      .028, .0048, "black", teeth=36, spokes=4, hub_r=.010, hub_len=.008)
    rtw_parts = [o for o in c.group.objects if o not in rtw_before]
    c.animated_specs.append(("RudderTrimWheel", rtw_parts, (0.376, PANEL_Y - .036, 0.600), None))

    # Aileron RollTrim dial & handwheel neatly beneath RudderTrim
    c.instrument("RollTrim", 0.376, PANEL_Y - .003, 0.515, 0.026, "needle", flange_mat="black")
    c.disk("Aileron trim hub", (0.376, PANEL_Y - .016, 0.452), .010, .022, "steel", 16)
    knurled_handwheel(c, "Aileron trim", (0.376, PANEL_Y - .030, 0.452), (0, -1, 0),
                      .024, .0042, "black", teeth=32, spokes=3, hub_r=.009, hub_len=.007)

    # Tilt entire instrument board -6 deg around X at (0, PANEL_Y, 0.58) so dials angle upward toward pilot eye
    tilt_pivot = Vector((0.0, PANEL_Y, 0.58))
    tilt_mat = (
        Matrix.Translation(tilt_pivot)
        @ Matrix.Rotation(math.radians(-6.0), 4, "X")
        @ Matrix.Translation(-tilt_pivot)
    )
    bpy.context.view_layer.update()
    for obj in list(c.group.objects):
        if obj not in panel_start_objs:
            obj.matrix_world = tilt_mat @ obj.matrix_world
    for idx_a in range(panel_start_anim, len(c.animated_specs)):
        nm, parts, piv, ax = c.animated_specs[idx_a]
        c.animated_specs[idx_a] = (nm, parts, tuple(tilt_mat @ Vector(piv)), ax)

    # 6. Compact Mk II* Reflector Gunsight — centred at (SIGHT_X, 1.506, 0.820): 0.00 mm offset,
    # perched cleanly above Airspeed bezel on the upper coaming deck!
    sx = SIGHT_X
    sy = 1.506
    sz = 0.820
    c.box("Mk II sight base plate", (sx, 1.560, 0.752), (.084, .086, .012), "frame", .004)
    for bx in (sx - 0.032, sx + 0.032):
        for by in (1.526, 1.594):
            c.disk("Sight base bolt", (bx, by, 0.760), .0035, .004, "alloy", 6, (0, 0, 1))
    for side in (-1, 1):
        c.tube("Mk II sight pedestal arm", [
            (sx + side * 0.024, 1.568, 0.756),
            (sx + side * 0.022, 1.538, 0.760),
            (sx + side * 0.018, sy, 0.765),
        ], .0068, "frame", 3)
    # Compact cylindrical optical barrel (Z = 0.763..0.789, clear above Airspeed bezel & below -2 deg aim!)
    c.disk("Mk II optical barrel", (sx, sy, 0.776), .024, .026, "black", 26, (0, 0, 1))
    c.disk("Mk II wingspan ring", (sx - 0.026, sy, 0.776), .0080, .008, "brass", 16, (1, 0, 0))
    c.disk("Mk II range drum", (sx + 0.026, sy, 0.776), .0080, .008, "steel", 16, (1, 0, 0))
    coil_pts = [
        (sx + 0.024 + 0.009 * math.cos(k * math.tau / 12), sy + 0.014 + k * 0.0038,
         0.768 - k * 0.0012 + 0.004 * math.sin(k * math.tau / 12))
        for k in range(12)
    ]
    c.tube("Mk II power cable", coil_pts, .0022, "rubber", 3)
    c.disk("Collimator bezel", (sx, sy, 0.789), .022, .005, "steel", 26, (0, 0, 1))
    c.disk("Collimator lens", (sx, sy, 0.792), .019, .003, "blue", 22, (0, 0, 1))

    # Crisp ReflectorPane centred at (SIGHT_X, 1.506, 0.820)
    rw = 0.038
    reflector = [
        (sx - rw, sy - 0.025, sz - 0.036),
        (sx + rw, sy - 0.025, sz - 0.036),
        (sx + rw, sy + 0.025, sz + 0.036),
        (sx - rw, sy + 0.025, sz + 0.036),
    ]
    c.pane("ReflectorPane", reflector)
    glass_mesh = c.live[-1].data
    bm = bmesh.new()
    bm.from_mesh(glass_mesh)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=3, use_grid_fill=True)
    bm.to_mesh(glass_mesh)
    bm.free()

    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0036) for p in reflector]
    c.mesh("Reflector polished edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side_c in (-1, 1):
        ev, ef = corner_ear(
            reflector[0], reflector[1], reflector[3],
            side_c, 0.0036,
            overlap=0.0050, outboard=0.0055, top_in=0.007, top_out=0.015,
            below=0.0045, front=0.0022, back=0.0022,
        )
        c.mesh(f"Mk II corner clip {'R' if side_c > 0 else 'L'}", ev, ef, "frame", smooth=False)
        c.disk("Mk II clamp thumbscrew", (sx + side_c * (rw + 0.006), sy - 0.020, sz - 0.032),
               .0042, .0050, "brass", 12, (1, 0, 0))
    c.rod("Mk II lower cradle bar", reflector[0], reflector[1], .0034, "steel", 12)

    # Compact hinged dark tinted sun filter folded upward-forward cleanly clear of ArmourPane and boreline
    hinged_sun_filter(c, "Mk II sun filter", reflector[3], reflector[2], (0.0, 0.45, 0.89), 0.024)


# ---------------------------------------------------------------------------
# Port Merlin 25 Throttle Quadrant & Starboard Navigator / T.1154-R.1155 Station
# ---------------------------------------------------------------------------


def build_stations(c: MosquitoShowcaseCockpit, ext: dict) -> None:
    skin_bvh = ext["skin_bvh"]

    # =========================================================================
    # PORT SIDEWALL CONSOLE (X in [-0.52 .. -0.37], Y in [0.76 .. 1.44], Z_top = 0.375)
    # Tucked cleanly 18 cm BELOW port canopy sill (Z=0.56) -> 100% unobstructed view!
    # =========================================================================
    z_top = 0.375
    z_bot = 0.215
    con_ys = [0.74, 0.98, 1.22, 1.45]
    top_rings = []
    front_rings = []
    for cy in con_ys:
        ox_t = fuselage_outer_x(cy, z_top, skin_bvh) - 0.026
        ox_b = fuselage_outer_x(cy, z_bot, skin_bvh) - 0.026
        ix = 0.376
        top_rings.append([(-ox_t, cy, z_top), (-ix, cy, z_top)])
        front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_b, cy, z_bot)])
    c.skin("Port console deck", top_rings, "black", thickness=0.008, smooth=False)
    c.skin("Port console carcass", front_rings, "paint", thickness=0.008, smooth=False)
    for cy in (0.74, 1.45):
        ox_t = fuselage_outer_x(cy, z_top, skin_bvh) - 0.026
        ox_b = fuselage_outer_x(cy, z_bot, skin_bvh) - 0.026
        c.plate("Port console end bulkhead", [
            (-0.376, z_bot), (-ox_b, z_bot), (-ox_t, z_top), (-0.376, z_top),
        ], cy, .009, "frame", .0015)

    # Type P8 compass hung under the pilot's side of the panel (IL-2 mosquito-fb6 forward view):
    # black housing cup, knurled grid ring with lubber mark, horizontal Compass rose face under glass dome.
    cx, cy, cz = PILOT_X - .085, PANEL_Y - .072, 0.318
    c.box("P8 compass hanger bracket", (cx, cy + .068, 0.402), (.062, .088, .086), "frame", .004)
    for bx in (-.022, .022):
        c.rod("P8 compass hanger arm", (cx + bx, cy + .030, 0.395), (cx + bx, cy + .010, cz - .002), .0045,
              "frame", 10)
    lathe(c, "P8 compass housing", (cx, cy, cz), (0, 0, 1),
          [(.002, -.030), (.026, -.030), (.040, -.022), (.046, -.006), (.046, .012), (.002, .012)], "black", 40)
    comp_face = c.face("P8 compass card face", (cx, cy, cz + .015), .035, "Compass", facing="up")
    comp_face.rotation_euler = (-math.pi * 0.5, 0.0, 0.0)
    knurl = [(.0490 + (.0018 if j % 2 == 0 else 0.0), .012 + .010 * j / 15) for j in range(16)]
    lathe(c, "P8 compass knurled grid ring", (cx, cy, cz), (0, 0, 1),
          [(.0400, .012)] + [(r, z) for r, z in knurl] + [(.0400, .022)], "steel", 72, smooth=False)
    c.covers.append(c.mesh("P8 compass dome glass", [(cx + .039 * math.cos(math.tau * i / 32), cy + .039 * math.sin(math.tau * i / 32),
                                       cz + .022) for i in range(32)],
           [tuple(range(32))], "glass", smooth=False))
    for gx in (-.010, .010):
        c.rod("P8 compass grid wire", (cx + gx, cy - .036, cz + .019), (cx + gx, cy + .036, cz + .019), .0007,
              "red" if gx < 0 else "ink", 6)
    c.box("P8 compass lubber mark", (cx, cy - .0505, cz + .017), (.004, .004, .008), "ink", .0005)

    # High port-sill 5-gang electrical switch box tucked neatly beneath port canopy sill
    c.box("Port sill 5-gang switch box", (-0.474, 1.24, 0.484), (.042, .165, .054), "black", .004)
    for sy_sw in (1.18, 1.21, 1.24, 1.27, 1.30):
        c.disk("Port sill switch nut", (-0.451, sy_sw, 0.484), .006, .005, "brass", 12, (1, 0, 0))
        c.rod("Port sill switch dolly", (-0.449, sy_sw, 0.484), (-0.436, sy_sw, 0.491), .0022, "alloy", 10)

    # 1. Front-Facing Elevator Pitch Trim Indicator Pod (at forward port console knee, Y=1.43, facing -Y!)
    c.box("Elevator trim indicator pod", (-0.436, 1.435, 0.415), (.082, .042, .078), "frame", .005)
    c.instrument("PitchTrim", -0.436, 1.412, 0.422, 0.025, "needle", flange_mat="black")
    c.placard_front("TailTrim", -0.436, 1.410, 0.382, 0.070, 0.070 / 3.4)

    # 2. Full Twin-Merlin 25 Throttle, Propeller Pitch & Mixture Quadrant (Y = 1.08 .. 1.36)
    c.box("Merlin 25 quadrant housing", (-0.436, 1.215, 0.402), (.118, .265, .052), "frame", .016, smooth=True)
    c.box("Merlin quadrant top plate", (-0.436, 1.215, 0.429), (.110, .248, .008), "steel", .002)

    throttle_parts = []
    for tx, sfx in ((-0.412, "P"), (-0.392, "S")):
        c.box(f"Throttle gate {sfx}", (tx, 1.215, 0.435), (.010, .185, .006), "black", .0015)
        throttle_parts.extend([
            c.tube(f"Throttle arm {sfx}", [(tx, 1.220, 0.432), (tx, 1.230, 0.478), (tx, 1.252, 0.512)], .0060, "steel", 3),
            lathe(c, f"Throttle grip {sfx}", (tx - .0135, 1.252, 0.512), (1, 0, 0),
                  [(.0040, .000), (.0098, .002), (.0118, .007), (.0090, .013), (.0102, .020), (.0120, .025),
                   (.0085, .0285), (.0030, .0290)], "yellow" if sfx == "P" else "black", 24),
            c.rod(f"Throttle grip ferrule {sfx}", (tx - .0155, 1.252, 0.512), (tx - .0125, 1.252, 0.512), .0070,
                  "steel", 16),
        ])
    c.animated_specs.append(("ThrottleLever", throttle_parts, (-0.402, 1.220, 0.432), None))

    prop_parts = []
    for px, sfx in ((-0.448, "P"), (-0.430, "S")):
        c.box(f"Prop pitch gate {sfx}", (px, 1.215, 0.435), (.009, .175, .006), "black", .0015)
        prop_parts.extend([
            c.tube(f"Prop pitch arm {sfx}", [(px, 1.185, 0.432), (px, 1.191, 0.472), (px, 1.202, 0.498)], .0052, "alloy", 3),
            c.knob_sculpted(f"Prop pitch knob {sfx}", px, 1.202, 0.504, .0095, .0095, .0095, "amber"),
        ])
    c.animated_specs.append(("PropLever", prop_parts, (-0.439, 1.185, 0.432), None))

    mix_parts = []
    for mx, sfx in ((-0.482, "P"), (-0.466, "S")):
        c.box(f"Mixture gate {sfx}", (mx, 1.215, 0.435), (.008, .145, .006), "black", .0015)
        mix_parts.extend([
            c.rod(f"Mixture arm {sfx}", (mx, 1.162, 0.432), (mx, 1.168, 0.476), .0040, "steel", 12),
            c.knob_sculpted(f"Mixture red knob {sfx}", mx, 1.170, 0.482, .0080, .0080, .0080, "red"),
        ])
    c.animated_specs.append(("MixtureLever", mix_parts, (-0.474, 1.162, 0.432), None))

    # Quadrant friction lock wheel on inboard side + crisp placards on console deck
    c.disk("Quadrant friction wheel", (-0.372, 1.215, 0.402), .022, .012, "black", 22, (1, 0, 0))
    c.disk("Quadrant friction nut", (-0.365, 1.215, 0.402), .008, .006, "brass", 14, (1, 0, 0))
    c.placard_console("Power", -0.436, 1.366, 0.382, 0.088, 0.024, side=-1)
    c.placard_console("Throttle", -0.404, 1.046, 0.382, 0.068, 0.020, side=-1)
    c.placard_console("Pitch", -0.440, 1.046, 0.382, 0.068, 0.020, side=-1)
    c.placard_console("Mixture", -0.474, 1.046, 0.382, 0.068, 0.020, side=-1)

    # 3. Port Elevator Trim Handwheel (Knurled live handwheel mounted on inboard console face, Y=0.945)
    c.box("Elevator trim gearbox", (-0.422, 0.945, 0.345), (.085, .112, .092), "frame", .006)
    c.disk("Elevator trim shaft", (-0.372, 0.945, 0.345), .012, .022, "steel", 16, (1, 0, 0))
    etw_before = set(c.group.objects)
    knurled_handwheel(c, "Elevator trim", (-0.360, 0.945, 0.345), (1, 0, 0),
                      .068, .0085, "black", teeth=48, spokes=4, hub_r=.016, hub_len=.012)
    etw_parts = [o for o in c.group.objects if o not in etw_before]
    c.animated_specs.append(("ElevatorTrimWheel", etw_parts, (-0.360, 0.945, 0.345), None))

    # 4. Fuel Cocks & Radiator Shutter Levers (Aft Port Console, Y = 0.80 .. 0.92)
    c.box("Fuel & radiator control box", (-0.462, 0.845, 0.394), (.114, .148, .036), "black", .006)
    for fy, fcol in ((0.885, "red"), (0.845, "yellow"), (0.805, "red")):
        c.disk("Fuel cock boss", (-0.462, fy, 0.414), .011, .008, "brass", 16, (0, 0, 1))
        c.rod("Fuel cock handle", (-0.462, fy, 0.416), (-0.442, fy, 0.444), .0040, "steel", 12)
        c.knob_sculpted("Fuel cock knob", -0.440, fy, 0.448, .0075, .0075, .0075, fcol)

    # =========================================================================
    # STARBOARD ELECTRICAL, FUEL & WIRELESS STATION (03-right-console.jpg)
    # Sloped fuel/electrical sub-panel, oxygen hose/regulator, R.1155 & T.1154 rack
    # (No permanently deployed navigator drafting table or thermos drift sight!)
    # =========================================================================

    # 1. Sloped Starboard Fuel & Electrical Sub-Panel angled toward the crew
    sub_ctr = Vector((0.390, 1.260, 0.425))
    sub_r, sub_u, sub_n = _eye_facing_axes(sub_ctr, PILOT_EYE)
    sub_basis = Matrix((sub_r, sub_u, sub_n)).transposed().to_4x4()
    hw_s, hh_s, hd_s = 0.095, 0.068, 0.014
    sub_verts = [
        tuple(sub_ctr + sub_r * (sx_s * hw_s) + sub_u * (sy_s * hh_s) + sub_n * (sz_s * hd_s))
        for sz_s in (-1.0, 1.0)
        for sx_s, sy_s in ((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0))
    ]
    c.mesh("Starboard fuel electrical panel", sub_verts, [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ], "black", smooth=False)
    for ox_s, oy_s in ((-0.082, -0.056), (0.082, -0.056), (0.082, 0.056), (-0.082, 0.056)):
        c.screw(tuple(sub_ctr + sub_r * ox_s + sub_u * oy_s + sub_n * (hd_s + 0.001)), .0028, tuple(sub_n))

    for dname, du, dv, tile_k in (
        ("FuelOuter", -0.054, 0.030, "FuelOuter"),
        ("FuelInner", 0.000, 0.030, "FuelInner"),
        ("FuelCentre", 0.054, 0.030, "FuelCentre"),
        ("Voltmeter", -0.034, -0.028, "Voltmeter"),
        ("Clock", 0.034, -0.028, "Clock"),
    ):
        _tilted_dial(c, dname, sub_ctr + sub_r * du + sub_u * dv + sub_n * (hd_s + 0.004), .020, PILOT_EYE, tile_k)

    # Starboard electrical switch & fuse box + corrugated oxygen hose & regulator (03-right-console.jpg)
    c.box("Starboard electrical switch box", (0.448, 1.115, 0.445), (.082, .136, .062), "black", .006)
    for sy_e in (1.072, 1.100, 1.128, 1.156):
        c.disk("Starboard switch collar", (0.405, sy_e, 0.452), .0055, .005, "brass", 12, (1, 0, 0))
        c.rod("Starboard switch dolly", (0.403, sy_e, 0.452), (0.391, sy_e, 0.459), .0020, "alloy", 10)
    c.box("Starboard oxygen regulator", (0.448, 1.020, 0.365), (.072, .086, .068), "frame", .006)
    c.disk("Oxygen regulator coupling", (0.410, 1.020, 0.365), .012, .010, "brass", 14, (1, 0, 0))
    c.tube("Corrugated oxygen hose", [
        (0.405, 1.020, 0.365), (0.392, 0.990, 0.310), (0.410, 0.920, 0.255),
        (0.425, 0.840, 0.285), (0.405, 0.770, 0.340),
    ], .0095, "rubber", 3)

    # 2. Starboard Sidewall Wireless / Intercom Console (Visible clearly in 03-starboard-console!)
    c.box("Starboard wireless side console", (0.448, 0.885, 0.390), (.118, .225, .148), "black", .010)
    c.box("R.1155 control face", (0.386, 0.885, 0.402), (.014, .206, .124), "black", .003)
    # Circular R.1155 tuning dial facing INBOARD (-X) toward the pilot/navigator!
    r_dial = 0.040
    n_rd = 28
    # Wind vertices so normal points -X (pilot facing +X sees +Y on left, -Y on right, +Z up)
    verts_rd = [(0.373, 0.885 - r_dial * math.cos(math.tau * k / n_rd),
                 0.416 + r_dial * math.sin(math.tau * k / n_rd)) for k in range(n_rd)]
    rd_obj = c.card("R.1155 tuning dial face", verts_rd, [tuple(range(n_rd))], "dial")
    uv_rd = rd_obj.data.uv_layers.new().data
    for poly in rd_obj.data.polygons:
        for li in poly.loop_indices:
            vi = rd_obj.data.loops[li].vertex_index
            co = rd_obj.data.vertices[vi].co
            u = 0.5 + 0.48 * (0.885 - co.y) / r_dial
            v = 0.5 + 0.48 * (co.z - 0.416) / r_dial
            uv_rd[li].uv = c.uv("RadioDial", u, v)
    c.atlas_objects.add(rd_obj)
    c.disk("R.1155 tuning bezel", (0.380, 0.885, 0.416), r_dial * 1.12, .010, "steel", 24, (1, 0, 0))
    for ky, kz in ((0.952, 0.436), (0.952, 0.390), (0.818, 0.436), (0.818, 0.390)):
        c.disk("R.1155 vernier collar", (0.378, ky, kz), .014, .006, "alloy", 18, (1, 0, 0))
        c.disk("R.1155 vernier knob", (0.370, ky, kz), .010, .014, "black", 16, (1, 0, 0))
    c.placard_console("Radio", 0.448, 0.885, 0.466, 0.165, 0.040, side=1)

    # 3. Main Aft-Starboard Marconi T.1154 Transmitter & R.1155 Receiver Rack (on bulkhead shelf behind navigator)
    # Kept strictly inside the tapering aft fuselage wall (x <= 0.40 at y = 0.40..0.55)
    c.box("T.1154 / R.1155 mounting shelf", (0.225, 0.468, 0.405), (.330, .190, .022), "frame", .006)
    c.box("T.1154 transmitter chassis", (0.145, 0.470, 0.492), (.148, .165, .152), "black", .010)
    c.box("R.1155 receiver chassis", (0.305, 0.470, 0.492), (.146, .165, .152), "black", .010)
    # Rack placard faces forward (+Y) toward the crew like the rack dials; screen right = -X.
    # Same art as the console plate, so the same 4.12:1 plate (0.132 x 0.032 m).
    c.box("Radio rack backing", (0.225, 0.554 - .0025, 0.552), (0.136, .0035, 0.036), "steel", .0008)
    c.badge("Radio rack label", [(0.291, 0.554, 0.536), (0.159, 0.554, 0.536),
                                 (0.159, 0.554, 0.568), (0.291, 0.554, 0.568)], key="Radio")
    # Front-facing (+Y) tuning dials & vernier knobs on T.1154 / R.1155 rack
    for rx in (0.145, 0.305):
        c.disk("Wireless main dial bezel", (rx, 0.554, 0.498), .035, .010, "steel", 24)
        c.disk("Wireless main tuning knob", (rx, 0.562, 0.448), .014, .015, "black", 18)
        for dx in (-0.040, 0.040):
            c.disk("Wireless toggle collar", (rx + dx, 0.556, 0.448), .0065, .006, "brass", 14)
    # Braided aerial lead-in cable rising cleanly inside rear glazing to canopy insulator
    c.tube("Wireless aerial feeder", [
        (0.305, 0.470, 0.570), (0.345, 0.462, 0.635), (0.370, 0.440, 0.700),
    ], .0048, "rubber", 3)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: MosquitoShowcaseCockpit, ext: dict) -> None:
    skin_bvh = ext["skin_bvh"]
    rings = []
    for yf in (0.34, 0.76, 1.18, 1.60, 2.12):
        _, lz = skin_lip_at(yf, skin_bvh)
        ox_hi = fuselage_outer_x(yf, min(0.48, lz - 0.02), skin_bvh) - 0.020
        ox_lo = fuselage_outer_x(yf, FLOOR_Z + 0.05, skin_bvh) - 0.020
        rings.append([
            (ox_hi, yf, min(0.48, lz - 0.02)), (ox_lo, yf, FLOOR_Z + 0.05),
            (-ox_lo, yf, FLOOR_Z + 0.05), (-ox_hi, yf, min(0.48, lz - 0.02)),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.478, 0.392), (0.478, 0.392), (0.486, 0.540), (0.452, 0.676),
        (0.392, 0.754), (0.265, 0.780), (-0.265, 0.780), (-0.392, 0.754),
        (-0.452, 0.676), (-0.486, 0.540),
    ], PANEL_Y + 0.010, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.46, 0.56), (-0.52, FLOOR_Z), (0.52, FLOOR_Z), (0.46, 0.56),
        (0.30, 0.73), (-0.30, 0.73),
    ], 0.342, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="mosquito_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "mosquito_fb6_cockpit_atlas.png")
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
            for key in ("crinkle", "tub", "frame", "plywood", "steel", "rubber")
        }

        c = MosquitoShowcaseCockpit(atlas_path, surface_maps)
        build_cabin(c, ext)
        build_canopy(c, ext)
        build_panel(c, ext)
        build_stations(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output, ext)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_mosquito_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/mosquito-fb6/model/mosquito-fb6_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/mosquito-fb6/model/mosquito-fb6_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
