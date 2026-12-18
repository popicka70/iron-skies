"""Build the showcase Supermarine Spitfire F Mk XIVe (Griffon 65) cockpit GLB; see spec 0016.

Fitted directly to `spitfire-mk14_lod0.glb` exterior BVHs (`Canopy`, `CanopyHoodGlass`,
`FuselageFront`, `FuselageCenter`, `FuselageRear`) so the bubble clear-view hood, flat
laminated armoured windscreen, side quarter-lights, glare-shield coaming, curved tubular
longerons/side ribs/port entry door, raw-aluminum heel-boards, and aft cut-down spine
bulkhead seal watertight with zero exterior skin penetration while preserving every live
node and shader contract expected by `SpitfireMk14Cockpit.cs` (untouched).

100% original procedural geometry, 512x512 seamless PBR surface maps, and 2048x2048
RAF Griffon 65 instrument & placard atlas (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
        --python-exit-code 1 --python tools/blender/build_spitfire_mk14_cockpit.py
"""

from __future__ import annotations

import argparse
import math
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

# Support --gen-maps-dir under system python3 (which has Pillow/numpy) before importing bpy.
_GEN_MAPS_MODE = "--gen-maps-dir" in sys.argv
if not _GEN_MAPS_MODE:
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from aircraft_common import (  # noqa: E402
        box,
        cylinder,
        cylinder_between,
        export_glb,
        join_cockpit_meshes,
        material,
        mesh_object,
        new_collection,
        reset_scene,
        tube_from_points,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from gunsight_geometry import arched_combiner, corner_ear  # noqa: E402
    from cockpit_card_audit import (  # noqa: E402
        CardRegistry,
        audit_cards,
        create_card,
        pilot_eye_blender,
        placard_uv_corners,
        set_card_uvs,
        unregistered_atlas_objects,
    )

CARD_AUDIT_ID = "spitfire-mk14"


# ---------------------------------------------------------------------------
# 2048x2048 Original RAF Griffon 65 Spitfire F Mk XIVe Dial & Placard Atlas
# 6x6 @ 340 px cells — calibrated 1:1 to SpitfireMk14Cockpit.cs live sweeps.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 340
ATLAS_COLS = 6
ART_PX = 512

# (title, unit, marks, angles_cw_from_12, minor_divisions)
SPIT14_DIALS: dict[str, tuple] = {
    # SpitfireMk14Cockpit.cs: AirspeedMarks 40..500 MPH -> AirspeedAngles -144..+150
    "Airspeed": (
        "AIR SPEED", "M.P.H.",
        (40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 500),
        (-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150),
        2,
    ),
    "Horizon": ("", "", (), (), 1),
    # SpitfireMk14Cockpit.cs: Linear(fpm, -3000, 3000, -135, 135)
    "Climb": (
        "RATE OF CLIMB", "1000 FT/MIN",
        ("3", "2", "1", "0", "1", "2", "3"),
        (-135, -90, -45, 0, 45, 90, 135),
        5,
    ),
    "Altitude": ("ALTITUDE", "100 FEET", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "Direction": ("", "", (), (), 1),
    "Turn": ("TURN & BANK", "L              R", (), (), 1),
    "Compass": (
        "", "",
        ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"),
        tuple(range(0, 360, 30)),
        3,
    ),
    # SpitfireMk14Cockpit.cs: Linear(rpm, 0, 3500, -135, 135)
    "Rpm": (
        "ENGINE SPEED", "R.P.M. x100",
        (0, 5, 10, 15, 20, 25, 30, 35),
        tuple(-135.0 + 270.0 * i / 7.0 for i in range(8)),
        5,
    ),
    # SpitfireMk14Cockpit.cs: Linear(boost, -4, 20, -135, 135); extra +25 combat redline tick
    "Boost": (
        "BOOST", "LB / SQ IN",
        ("-4", "0", "+4", "+8", "+12", "+16", "+20"),
        tuple(range(-135, 136, 45)),
        4,
    ),
    # SpitfireMk14Cockpit.cs: Linear(coolantC, 0, 150, -135, 135)
    "Coolant": (
        "RADIATOR TEMP", "°C",
        (0, 30, 60, 90, 120, 150),
        (-135, -81, -27, 27, 81, 135),
        3,
    ),
    # SpitfireMk14Cockpit.cs: Linear(oilC, 0, 120, -135, 135)
    "OilTemp": (
        "OIL TEMP", "°C",
        (0, 20, 40, 60, 80, 100, 120),
        tuple(range(-135, 136, 45)),
        4,
    ),
    # SpitfireMk14Cockpit.cs: Linear(96 * fraction, 0, 96, -135, 135)
    "Fuel": (
        "FUEL CONTENTS", "IMP GAL",
        (0, 20, 40, 60, 80, 96),
        (-135, -81, -27, 27, 81, 135),
        4,
    ),
    "OilPressure": (
        "OIL PRESS", "LB / SQ IN",
        (0, 25, 50, 75, 100),
        (-135, -67.5, 0, 67.5, 135),
        5,
    ),
    # AP 1565TW Fig. 1 item 11: voltmeter; item 27: elevator tab indicator.
    "Voltmeter": (
        "VOLTMETER", "D.C. VOLTS",
        (0, 6, 12, 18, 24, 30),
        (-135, -81, -27, 27, 81, 135),
        2,
    ),
    "ElevTrimGauge": (
        "ELEVATOR TRIM", "TAB",
        ("DOWN", "", "NEUT", "", "UP"),
        (-65, -32.5, 0, 32.5, 65),
        2,
    ),
    "Brakes": (
        "BRAKES", "AIR PRESS",
        (0, 40, 80, 120, 160),
        (-135, -67.5, 0, 67.5, 135),
        4,
    ),
    "Oxygen": (
        "OXYGEN", "LB / SQ IN",
        (0, 50, 100, 150, 200),
        (-135, -67.5, 0, 67.5, 135),
        5,
    ),
}

SPIT14_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(126, 154, (206, 46, 36))],
    "Rpm": [(4, 50, (56, 154, 68)), (50, 88, (216, 168, 44)), (88, 135, (206, 46, 36))],
    "Boost": [(-90, 0, (56, 154, 68)), (0, 68, (216, 168, 44)), (68, 155, (206, 46, 36))],
    "Coolant": [(-9, 63, (56, 154, 68)), (63, 95, (216, 168, 44)), (95, 135, (206, 46, 36))],
    "OilTemp": [(-45, 56, (56, 154, 68)), (56, 90, (216, 168, 44)), (90, 135, (206, 46, 36))],
    "Fuel": [(-135, -95, (206, 46, 36))],
    "OilPressure": [(-135, -67.5, (206, 46, 36)), (-15, 92, (56, 154, 68))],
    "Brakes": [(-20, 68, (56, 154, 68))],
    "Oxygen": [(-135, -92, (206, 46, 36)), (-45, 135, (58, 142, 192))],
}

AM_CODES: dict[str, str] = {
    "Airspeed": "A.M. 6A/1642",
    "Altitude": "A.M. 6A/1537",
    "Climb": "A.M. 6A/942",
    "Turn": "A.M. 6A/675",
    "Rpm": "A.M. 6A/1401",
    "Boost": "A.M. 6A/1688",
    "Coolant": "A.M. 6A/1472",
    "OilTemp": "A.M. 6A/1480",
    "Fuel": "A.M. 6A/1710",
    "OilPressure": "A.M. 6A/1190",
    "Brakes": "A.M. 6A/835",
    "Oxygen": "A.M. 6D/491",
}

STATIC_POINTERS: dict[str, float] = {
    "OilPressure": 54.0,
    "Voltmeter": 81.0,       # 24 V on the 0-30 V scale
    "ElevTrimGauge": 0.0,    # neutral tab
    "Brakes": 18.0,
    "Oxygen": 52.0,
}

# Clean Air Ministry / Supermarine Mk XIVe placards: (line1, line2, aspect_w_over_h, style).
# The aspect is the plate's measured width / height; cockpit_card_audit fails the build
# when the painted band and the plate differ by more than 10 %.
SPIT14_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "ChassisIndicator": ("UNDERCARRIAGE", "UP   ·   DOWN", .042 / .062, "chassis"),
    "Sight": ("GYRO GUNSIGHT MK IID", "SPAN  ·  RANGE  ·  DIMMER", .092 / .026, "dark"),
    "Flaps": ("FLAPS", "UP   /   DOWN", .054 / .018, "dark"),
    "Ignition": ("IGNITION", "MAG 1   ·   MAG 2", .046 / .016, "dark"),
    "FuelLamp": ("FUEL PRESSURE", "WARNING", .052 / .017, "red"),
    "Cooling": ("RADIATOR / S-CHARGER", "AUTO  ·  TEST", .054 / .018, "dark"),
    "Starting": ("STARTER    ·    BOOSTER COIL", "PUSH TO START", .104 / .018, "dark"),
    "Limits": ("SPITFIRE F Mk XIVe", "GRIFFON 65 · +25 LB MAX", .068 / .019, "dark"),
    "FuelCock": ("MAIN FUEL", "ON   ·   OFF", .028 / .054, "yellow_vert"),
    "Power": ("THROTTLE  /  PROP PITCH", "OPEN · MAX RPM · CUT", .112 / .028, "dark"),
    "Trim": ("ELEVATOR TRIM", "NOSE DOWN  ·  NOSE UP", .102 / .026, "dark"),
    "RudderTrim": ("RUDDER BIAS", "PORT   ·   STBD", .084 / .024, "dark"),
    "Radio": ("T.R. 1143  V.H.F.", "A   B   C   D   OFF", .100 / .024, "dark"),
    "Crowbar": ("EMERGENCY CROWBAR", "RELEASE RETAINING CLIP", .112 / .024, "red"),
    "GearGate": ("UNDERCARRIAGE", "UP  ·  NEUT  ·  DOWN", .104 / .024, "dark"),
    "OxygenBox": ("OXYGEN ECONOMISER", "HIGH ALTITUDE SUPPLY", .098 / .024, "blue"),
    "Electrical": ("FUSES & SWITCHES", "NAV · PITOT · IFF · INST", .128 / .024, "dark"),
    "Jettison": ("HOOD JETTISON", "PULL RED BALL", .092 / .024, "red"),
    "FootRest": ("SUPERMARINE", "HEEL BOARD", .088 / .032, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(SPIT14_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(SPIT14_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, f"Atlas overflow: {len(ATLAS_SLOTS)}"


def _load_pil_font(size: int):
    from PIL import ImageFont

    for candidate in (
        "/usr/share/fonts/liberation-sans-fonts/LiberationSans-Bold.ttf",
        "/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf",
        "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if os.path.exists(candidate):
            try:
                return ImageFont.truetype(candidate, size=size)
            except OSError:
                pass
    return ImageFont.load_default(size=size)


def _draw_radial_bezel_shadow(tile, c: float) -> None:
    px = tile.load()
    inv_c = 1.0 / c
    for y in range(ART_PX):
        dy = (y - c) * inv_c
        dy2 = dy * dy
        for x in range(ART_PX):
            dx = (x - c) * inv_c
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
            r0, g0, b0 = px[x, y]
            px[x, y] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_spitfire_mk14_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase RAF Spitfire F Mk XIVe (Griffon 65) dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (20, 22, 20))
    fonts = {s: _load_pil_font(s) for s in (16, 18, 20, 22, 24, 26, 28, 32, 36, 40, 46)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(SPIT14_DIALS.items()):
        rng = random.Random(idx * 149 + 1944)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(18, 26) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(12, v), max(13, v), max(12, v - 1))

        draw = ImageDraw.Draw(tile)
        ink = (234, 228, 194)
        muted = (164, 162, 138)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(56, 58, 54), width=2)

        # Colored Air Ministry operating range arcs
        for a0, a1, col in SPIT14_ARCS.get(name, []):
            draw.arc((c - 216, c - 216, c + 216, c + 216), start=a0 - 90, end=a1 - 90, fill=col, width=10)

        # Major and minor ticks + numerals
        num_font = fonts[28 if len(marks) > 10 else 36]
        for j, (mark, ang) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(ang, 222), dial_pt(ang, 190)), fill=ink, width=6)
            rad_txt = 158 if len(marks) > 10 else 154
            draw.text(dial_pt(ang, rad_txt), str(mark), font=num_font, fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "Compass"}:
                end = angles[j + 1] if j + 1 < len(angles) else 360.0
                for k in range(1, divisions):
                    sub = ang + (end - ang) * k / divisions
                    w = 4 if (divisions % 2 == 0 and k == divisions // 2) else 3
                    r_in = 198 if w == 4 else 206
                    draw.line((dial_pt(sub, 222), dial_pt(sub, r_in)), fill=muted, width=w)

        # Griffon 65 +25 lb/sq in combat boost redline tick beyond +20
        if name == "Boost":
            draw.line((dial_pt(155, 222), dial_pt(155, 186)), fill=(224, 58, 44), width=7)
            draw.text(dial_pt(155, 152), "+25", font=fonts[24], fill=(224, 58, 44), anchor="mm")
            draw.text((c, 354), "GRIFFON 65", font=fonts[18], fill=(196, 154, 72), anchor="mm")

        if name == "Climb":
            draw.text((138, 256), "DOWN", font=fonts[20], fill=muted, anchor="mm")
            draw.text((374, 256), "UP", font=fonts[20], fill=ink, anchor="mm")

        if name == "Altitude":
            draw.rounded_rectangle((312, 232, 412, 280), radius=6, fill=(14, 15, 14), outline=muted, width=2)
            draw.text((362, 256), "1013", font=fonts[22], fill=ink, anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=5)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                r_in = 184 if ang in (0, -30, 30, -60, 60) else 194
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=6 if ang == 0 else 4)
            draw.polygon([(c, 58), (c - 12, 34), (c + 12, 34)], fill=ink)

        if name == "Turn":
            # Upper rate-of-turn pointer index scale + lower curved inclinometer slip race
            for ang, w_t in ((-45, 5), (-22, 4), (0, 6), (22, 4), (45, 5)):
                draw.line((dial_pt(ang, 218), dial_pt(ang, 184)), fill=ink, width=w_t)
            draw.arc((88, 178, 424, 378), 38, 142, fill=(52, 54, 50), width=32)
            draw.arc((88, 178, 424, 378), 38, 142, fill=muted, width=5)
            for xx in (224, 288):
                draw.line((xx, 336, xx, 382), fill=ink, width=6)

        if name == "Direction":
            draw.rounded_rectangle((78, 140, 434, 356), radius=18, fill=(28, 30, 28), outline=muted, width=4)
            draw.polygon([(c, 152), (c - 12, 128), (c + 12, 128)], fill=ink)
            draw.text((c, 392), "DIRECTIONAL GYRO", font=fonts[20], fill=muted, anchor="mm")

        if label:
            draw.text((c, 184), label, font=fonts[26 if len(label) > 10 else 32], fill=ink, anchor="mm")
        if unit:
            draw.text((c, 316), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in AM_CODES:
            draw.text((c, 386 if name != "Boost" else 390), AM_CODES[name], font=fonts[16], fill=(122, 120, 102), anchor="mm")

        # Static pointers on auxiliary pressure/oxygen dials
        if name in STATIC_POINTERS:
            ang = STATIC_POINTERS[name]
            p_tip = dial_pt(ang, 186)
            p_tail = dial_pt(ang + 180, 42)
            draw.line((p_tail, p_tip), fill=ink, width=9)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(52, 54, 50), outline=ink, width=3)
            if name == "Brakes":
                for off_x, sub_a in ((-46, -110), (46, -70)):
                    sx, sy = c + off_x, c + 34
                    a_r = math.radians(sub_a)
                    draw.line((sx, sy, sx + 74 * math.sin(a_r), sy - 74 * math.cos(a_r)), fill=ink, width=6)
                    draw.ellipse((sx - 8, sy - 8, sx + 8, sy + 8), fill=ink)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    def _fit_font(text: str, max_px: int, max_w: int):
        for s in range(max_px, 13, -2):
            f = _load_pil_font(s)
            box_t = f.getbbox(text)
            if (box_t[2] - box_t[0]) <= max_w:
                return f
        return _load_pil_font(14)

    from cockpit_card_audit import letterbox_square, strip_size

    for key, (l1, l2, aspect, style) in SPIT14_PLACARDS.items():
        slot = ATLAS_SLOTS[key]
        # Every plate is painted at its true aspect and letterboxed into the square cell;
        # badge() samples only that band (placard_uv_corners), so texels stay 1:1.
        w_px, h_px = strip_size(aspect)
        if style == "chassis":
            # Iconic vertical RAF Spitfire undercarriage UP (red) / DOWN (green) indicator box
            bg = (18, 20, 18)
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            sx, sy = w_px / 512.0, h_px / 512.0
            fs = lambda px: _load_pil_font(max(10, int(px * min(sx, sy * .72))))
            d.rounded_rectangle((16 * sx, 16 * sy, 496 * sx, 496 * sy), radius=int(18 * sx), outline=(128, 126, 112), width=6)
            d.rounded_rectangle((60 * sx, 54 * sy, 452 * sx, 198 * sy), radius=int(12 * sx), fill=(138, 26, 20),
                                outline=(202, 188, 154), width=5)
            d.text((256 * sx, 126 * sy), "UP", font=fs(64), fill=(246, 224, 206), anchor="mm")
            d.line((42 * sx, 232 * sy, 470 * sx, 232 * sy), fill=(116, 114, 100), width=4)
            d.text((256 * sx, 256 * sy), "CHASSIS", font=_fit_font("CHASSIS", int(30 * sy), int(400 * sx)),
                   fill=(220, 214, 184), anchor="mm")
            d.line((42 * sx, 280 * sy, 470 * sx, 280 * sy), fill=(116, 114, 100), width=4)
            d.rounded_rectangle((60 * sx, 304 * sy, 452 * sx, 448 * sy), radius=int(12 * sx), fill=(28, 128, 56),
                                outline=(202, 188, 154), width=5)
            d.text((256 * sx, 376 * sy), "DOWN", font=_fit_font("DOWN", int(56 * sy), int(360 * sx)),
                   fill=(228, 248, 226), anchor="mm")
            paste_tile(slot, letterbox_square(strip, bg))
            continue

        if style == "yellow_vert":
            bg = (188, 146, 36)
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            sx, sy = w_px / 512.0, h_px / 512.0
            ink_y = (28, 24, 16)
            d.rounded_rectangle((18 * sx, 18 * sy, 494 * sx, 494 * sy), radius=int(18 * sx), outline=ink_y, width=8)
            d.text((256 * sx, 118 * sy), "ON", font=_fit_font("ON", int(64 * sy), int(400 * sx)), fill=(20, 18, 14), anchor="mm")
            d.line((48 * sx, 200 * sy, 464 * sx, 200 * sy), fill=ink_y, width=5)
            d.text((256 * sx, 238 * sy), "MAIN", font=_fit_font("MAIN", int(44 * sy), int(420 * sx)), fill=(20, 18, 14), anchor="mm")
            d.text((256 * sx, 280 * sy), "FUEL", font=_fit_font("FUEL", int(44 * sy), int(420 * sx)), fill=(20, 18, 14), anchor="mm")
            d.line((48 * sx, 318 * sy, 464 * sx, 318 * sy), fill=ink_y, width=5)
            d.text((256 * sx, 396 * sy), "OFF", font=_fit_font("OFF", int(64 * sy), int(400 * sx)), fill=(20, 18, 14), anchor="mm")
            paste_tile(slot, letterbox_square(strip, bg))
            continue

        if style == "red":
            bg, brd, fg1, fg2 = (146, 26, 20), (228, 198, 156), (248, 242, 222), (242, 212, 174)
        elif style == "blue":
            bg, brd, fg1, fg2 = (28, 62, 92), (174, 194, 210), (236, 240, 236), (192, 210, 220)
        else:
            bg, brd, fg1, fg2 = (22, 23, 21), (156, 152, 134), (236, 230, 198), (190, 184, 156)

        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((12, 12, w_px - 12, h_px - 12), radius=18, outline=brd, width=5)
        for rx in (32, w_px - 32):
            for ry in (32, h_px - 32):
                d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=(166, 168, 160), outline=(44, 46, 44), width=2)
        f1 = _fit_font(l1, max(24, int(h_px * 0.36)), w_px - 96)
        f2 = _fit_font(l2, max(18, int(h_px * 0.24)), w_px - 96)
        d.text((w_px * 0.5, h_px * 0.33), l1, font=f1, fill=fg1, anchor="mm")
        d.line((36, h_px * 0.56, w_px - 36, h_px * 0.56), fill=brd, width=3)
        d.text((w_px * 0.5, h_px * 0.77), l2, font=f2, fill=fg2, anchor="mm")
        paste_tile(slot, letterbox_square(strip, bg))

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 procedural RAF BS 381C 283 Grey-Green, crinkle,
    raw brushed aluminum, phenolic Bakelite, pebbled leather, and ribbed rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(194414)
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

    # 1. RAF Interior Grey-Green (BS 381C 283) matte painted aluminum skin / longerons
    gg_h = 0.42 * _tile_noise(112) + 0.36 * _tile_noise(48) + 0.22 * _tile_noise(20)
    gg_alb = np.zeros((n, n, 3), dtype=np.uint8)
    gg_alb[..., 0] = np.clip(86 + gg_h * 14, 64, 112)
    gg_alb[..., 1] = np.clip(102 + gg_h * 15, 76, 128)
    gg_alb[..., 2] = np.clip(74 + gg_h * 12, 54, 98)
    gg_nrm = _height_to_normal(gg_h, 1.45)
    gg_orm = np.zeros((n, n, 3), dtype=np.uint8)
    gg_orm[..., 0] = 255
    gg_orm[..., 1] = np.clip(198 + gg_h * 18, 174, 224)
    gg_orm[..., 2] = 6

    # 2. RAF Grey-Green Satin Structural Frame / Canopy Extrusions
    fr_h = 0.22 * _tile_noise(96) + 0.42 * _tile_noise(28) + 0.22 * _tile_noise(10)
    fr_alb = np.zeros((n, n, 3), dtype=np.uint8)
    fr_alb[..., 0] = np.clip(92 + fr_h * 22, 62, 124)
    fr_alb[..., 1] = np.clip(106 + fr_h * 22, 74, 138)
    fr_alb[..., 2] = np.clip(80 + fr_h * 20, 54, 108)
    fr_nrm = _height_to_normal(fr_h, 1.20)
    fr_orm = np.zeros((n, n, 3), dtype=np.uint8)
    fr_orm[..., 0] = 255
    fr_orm[..., 1] = np.clip(114 + fr_h * 24, 82, 158)
    fr_orm[..., 2] = 62

    # 3. Matte Black Crinkle Enamel (Instrument bulkhead & Blind-Flying 6-Pack)
    cr_h = 0.56 * _tile_noise(176) + 0.32 * _tile_noise(96) + 0.18 * _tile_noise(32)
    cr_alb = np.zeros((n, n, 3), dtype=np.uint8)
    cr_alb[..., 0] = np.clip(34 + cr_h * 20, 16, 58)
    cr_alb[..., 1] = np.clip(36 + cr_h * 20, 18, 60)
    cr_alb[..., 2] = np.clip(35 + cr_h * 20, 17, 59)
    cr_nrm = _height_to_normal(cr_h, 3.4)
    cr_orm = np.zeros((n, n, 3), dtype=np.uint8)
    cr_orm[..., 0] = 255
    cr_orm[..., 1] = np.clip(174 + cr_h * 30, 132, 224)
    cr_orm[..., 2] = 16

    # 4. Raw Brushed Aluminum (Heel-boards, floor ribs, pedals, machined brackets)
    streak_grid = rng.normal(0.0, 1.0, (16, 192)).astype(np.float32)
    streak_img = Image.fromarray(((streak_grid - streak_grid.min()) / max(1e-5, streak_grid.max() - streak_grid.min()) * 255).astype(np.uint8))
    streak = np.asarray(streak_img.resize((n, n), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0 - 0.5
    al_h = 0.55 * streak + 0.25 * _tile_noise(64) + 0.20 * _tile_noise(16)
    al_alb = np.zeros((n, n, 3), dtype=np.uint8)
    al_alb[..., 0] = np.clip(174 + al_h * 28, 136, 212)
    al_alb[..., 1] = np.clip(178 + al_h * 28, 140, 216)
    al_alb[..., 2] = np.clip(173 + al_h * 28, 134, 210)
    al_nrm = _height_to_normal(al_h, 1.45)
    al_orm = np.zeros((n, n, 3), dtype=np.uint8)
    al_orm[..., 0] = 255
    al_orm[..., 1] = np.clip(84 + al_h * 26, 54, 128)
    al_orm[..., 2] = 212

    # 5. Phenolic / Bakelite Brown Resin (SRBP Spitfire seat, engine bezels, knobs)
    bk_h = 0.35 * _tile_noise(96) + 0.45 * _tile_noise(24) + 0.25 * _tile_noise(8)
    bk_alb = np.zeros((n, n, 3), dtype=np.uint8)
    bk_alb[..., 0] = np.clip(104 + bk_h * 28, 68, 138)
    bk_alb[..., 1] = np.clip(54 + bk_h * 18, 32, 78)
    bk_alb[..., 2] = np.clip(32 + bk_h * 12, 18, 48)
    bk_nrm = _height_to_normal(bk_h, 1.55)
    bk_orm = np.zeros((n, n, 3), dtype=np.uint8)
    bk_orm[..., 0] = 255
    bk_orm[..., 1] = np.clip(112 + bk_h * 24, 80, 152)
    bk_orm[..., 2] = 10

    # 6. Pebbled Black-Brown Leather (Seat cushion, crash pad, head pad)
    lt_h = 0.55 * _tile_noise(144) + 0.30 * _tile_noise(56) + 0.20 * _tile_noise(16)
    lt_alb = np.zeros((n, n, 3), dtype=np.uint8)
    lt_alb[..., 0] = np.clip(40 + lt_h * 18, 22, 64)
    lt_alb[..., 1] = np.clip(32 + lt_h * 15, 17, 52)
    lt_alb[..., 2] = np.clip(27 + lt_h * 13, 14, 44)
    lt_nrm = _height_to_normal(lt_h, 2.65)
    lt_orm = np.zeros((n, n, 3), dtype=np.uint8)
    lt_orm[..., 0] = 255
    lt_orm[..., 1] = np.clip(174 + lt_h * 28, 136, 218)
    lt_orm[..., 2] = 4

    # 7. Ribbed Matte Black Rubber (Stick bellows, oxygen hose, anti-slip treads, seals)
    yy = np.linspace(0, math.tau * 32.0, n, endpoint=False, dtype=np.float32)[:, None]
    rib_wave = np.sin(yy) * np.ones((1, n), dtype=np.float32) * 0.42
    rb_h = rib_wave + 0.32 * _tile_noise(140) + 0.16 * _tile_noise(48)
    rb_alb = np.zeros((n, n, 3), dtype=np.uint8)
    rb_alb[..., 0] = np.clip(28 + rb_h * 12, 14, 46)
    rb_alb[..., 1] = np.clip(30 + rb_h * 12, 15, 48)
    rb_alb[..., 2] = np.clip(29 + rb_h * 12, 15, 47)
    rb_nrm = _height_to_normal(rb_h, 2.45)
    rb_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rb_orm[..., 0] = 255
    rb_orm[..., 1] = np.clip(212 + rb_h * 18, 176, 240)
    rb_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("grey_green", gg_alb, gg_nrm, gg_orm),
        ("frame_green", fr_alb, fr_nrm, fr_orm),
        ("crinkle", cr_alb, cr_nrm, cr_orm),
        ("aluminum", al_alb, al_nrm, al_orm),
        ("bakelite", bk_alb, bk_nrm, bk_orm),
        ("leather", lt_alb, lt_nrm, lt_orm),
        ("rubber", rb_alb, rb_nrm, rb_orm),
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
# Exterior LOD0 BVH Extraction (`Canopy`, `CanopyHoodGlass`, `Fuselage*`)
# ---------------------------------------------------------------------------

SILL_Z_BASE = 0.645
# FuselageCenter cut stations of the exterior (build_spitfire_mk14.py); hidden in cockpit view.
FUSELAGE_CUT_FRONT_Y = 1.15
FUSELAGE_CUT_REAR_Y = -0.85
HOOD_REAR_Y = -0.490
HOOD_BOW_Y = 0.660
WS_FOOT_Y = 1.010


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import spitfire-mk14_lod0.glb once to extract exact BVHs for zero-clip fit."""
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
        "ws_bvh": make_bvh(("Canopy",)),
        "hood_bvh": make_bvh(("CanopyHoodGlass",)),
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass")),
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def sample_hood_ring(y: float, hood_bvh: BVHTree, count: int = 49) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port cross-section directly on CanopyHoodGlass."""
    origin = Vector((0.0, y, SILL_Z_BASE + 0.012))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0:
            hit, _, _, _ = hood_bvh.ray_cast(Vector((0.0, y, SILL_Z_BASE + 0.002)), Vector((1.0, 0.0, 0.0)), 0.7)
            if hit is not None:
                ring.append(Vector((abs(hit.x), y, SILL_Z_BASE)))
            else:
                p = snap_to_bvh((0.40, y, SILL_Z_BASE), hood_bvh)
                ring.append(Vector((abs(p.x), y, SILL_Z_BASE)))
            continue
        if i == count - 1:
            hit, _, _, _ = hood_bvh.ray_cast(Vector((0.0, y, SILL_Z_BASE + 0.002)), Vector((-1.0, 0.0, 0.0)), 0.7)
            if hit is not None:
                ring.append(Vector((-abs(hit.x), y, SILL_Z_BASE)))
            else:
                p = snap_to_bvh((-0.40, y, SILL_Z_BASE), hood_bvh)
                ring.append(Vector((-abs(p.x), y, SILL_Z_BASE)))
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = hood_bvh.ray_cast(origin, direction, 1.0)
        if hit is not None:
            ring.append(Vector((hit.x, y, hit.z)))
        else:
            p = snap_to_bvh(origin + direction * 0.36, hood_bvh)
            ring.append(Vector((p.x, y, p.z)))

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = ring[i], ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        if i == 0:
            sym[i] = (x, y, SILL_Z_BASE)
            sym[count - 1 - i] = (-x, y, SILL_Z_BASE)
        else:
            p_pos = snap_to_bvh((x, y, z), hood_bvh)
            sym[i] = (abs(p_pos.x), y, p_pos.z)
            sym[count - 1 - i] = (-abs(p_pos.x), y, p_pos.z)
    mid = snap_to_bvh((0.0, y, ring[half].z), hood_bvh)
    sym[half] = (0.0, y, mid.z)
    return sym


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    """Measure exact half-width of the exterior elliptical Mk XIVe fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.40, y, z)))
    return abs(loc.x) if loc is not None else 0.38


def fuselage_top_z(x: float, y: float, fuse_bvh: BVHTree) -> float | None:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((x, y, 1.4)), Vector((0.0, 0.0, -1.0)), 1.6)
    return float(hit.z) if hit is not None else None


# ---------------------------------------------------------------------------
# Showcase Cockpit Builder Context
# ---------------------------------------------------------------------------


def pbr_tiled_material(
    name: str,
    albedo_path: str,
    normal_path: str | None = None,
    orm_path: str | None = None,
    uv_scale: float = 1.0,
    roughness: float = 0.55,
    metallic: float = 0.05,
) -> bpy.types.Material:
    """Create a tiled PBR material with UV mapping connected to albedo, normal, AND ORM."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic

    uv_node = nodes.new("ShaderNodeUVMap")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (uv_scale, uv_scale, uv_scale)
    links.new(uv_node.outputs["UV"], mapping.inputs["Vector"])

    albedo = bpy.data.images.load(albedo_path, check_existing=True)
    albedo.colorspace_settings.name = "sRGB"
    albedo.pack()
    alb_node = nodes.new("ShaderNodeTexImage")
    alb_node.image = albedo
    alb_node.interpolation = "Linear"
    links.new(mapping.outputs["Vector"], alb_node.inputs["Vector"])
    links.new(alb_node.outputs["Color"], bsdf.inputs["Base Color"])

    if normal_path and os.path.exists(normal_path):
        nrm_img = bpy.data.images.load(normal_path, check_existing=True)
        nrm_img.colorspace_settings.name = "Non-Color"
        nrm_img.pack()
        nrm_node = nodes.new("ShaderNodeTexImage")
        nrm_node.image = nrm_img
        nrm_node.interpolation = "Linear"
        links.new(mapping.outputs["Vector"], nrm_node.inputs["Vector"])
        nrm_map = nodes.new("ShaderNodeNormalMap")
        links.new(nrm_node.outputs["Color"], nrm_map.inputs["Color"])
        links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

    if orm_path and os.path.exists(orm_path):
        orm_img = bpy.data.images.load(orm_path, check_existing=True)
        orm_img.colorspace_settings.name = "Non-Color"
        orm_img.pack()
        orm_node = nodes.new("ShaderNodeTexImage")
        orm_node.image = orm_img
        orm_node.interpolation = "Linear"
        links.new(mapping.outputs["Vector"], orm_node.inputs["Vector"])
        sep = nodes.new("ShaderNodeSeparateColor")
        links.new(orm_node.outputs["Color"], sep.inputs["Color"])
        links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    return mat


class SpitfireMk14ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.slots = ATLAS_SLOTS
        self.cards = CardRegistry()

        gg_a, gg_n, gg_o = surface_maps["grey_green"]
        fr_a, fr_n, fr_o = surface_maps["frame_green"]
        cr_a, cr_n, cr_o = surface_maps["crinkle"]
        al_a, al_n, al_o = surface_maps["aluminum"]
        bk_a, bk_n, bk_o = surface_maps["bakelite"]
        lt_a, lt_n, lt_o = surface_maps["leather"]
        rb_a, rb_n, rb_o = surface_maps["rubber"]

        # Avoid the 7 legacy SetFinishes keys in SpitfireMk14Cockpit.cs so Godot keeps our
        # procedural RAF BS 381C 283 Grey-Green / crinkle / aluminum / Bakelite / leather /
        # rubber PBR maps + vertex ContactAO, while matching cockpit_geometry.toml globs:
        #   *Crackle* / *Blind* ONLY on forward vertical instrument panel & 6-pack board;
        #   *Frame* / CockpitArmourEdge on structural canopy frames.
        panel_mat = pbr_tiled_material("SpitfireMk14Crackle", cr_a, cr_n, cr_o, uv_scale=4.2)
        blind_mat = pbr_tiled_material("SpitfireMk14Blind", cr_a, cr_n, cr_o, uv_scale=4.8)
        enamel_mat = pbr_tiled_material("SpitfireMk14Enamel", cr_a, cr_n, cr_o, uv_scale=3.8)
        paint_mat = pbr_tiled_material("SpitfireMk14InteriorGreen", gg_a, gg_n, gg_o, uv_scale=2.2)
        frame_mat = pbr_tiled_material("SpitfireMk14Frame", fr_a, fr_n, fr_o, uv_scale=3.0)
        alloy_mat = pbr_tiled_material("SpitfireMk14Alloy", al_a, al_n, al_o, uv_scale=2.8)
        seat_mat = pbr_tiled_material("SpitfireMk14SeatBakelite", bk_a, bk_n, bk_o, uv_scale=2.6)
        leather_mat = pbr_tiled_material("SpitfireMk14Leather", lt_a, lt_n, lt_o, uv_scale=3.6)
        rubber_mat = pbr_tiled_material("SpitfireMk14Rubber", rb_a, rb_n, rb_o, uv_scale=5.0)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "enamel": enamel_mat,
            "paint": paint_mat,
            "frame": frame_mat,
            "flange": material("SpitfireMk14FrameFlange", (.056, .068, .046), .40, .28),
            "alloy": alloy_mat,
            "seat": seat_mat,
            "leather": leather_mat,
            "rubber": rubber_mat,
            "black": material("SpitfireMk14BlackBakelite", (.022, .020, .019), .38, .02),
            "steel": material("SpitfireMk14Steel", (.26, .27, .25), .34, .82),
            "silver": material("SpitfireMk14Fasteners", (.30, .31, .28), .40, .70),
            "brass": material("SpitfireMk14Brass", (.42, .27, .082), .34, .84),
            "copper": material("SpitfireMk14Copper", (.46, .20, .095), .36, .82),
            "red": material("SpitfireMk14Red", (.46, .032, .018), .38, .06),
            "green_lamp": material("SpitfireMk14Green", (.04, .34, .10), .36, .04),
            "yellow": material("SpitfireMk14Yellow", (.74, .46, .032), .42, .02),
            "blue": material("SpitfireMk14OxygenBlue", (.048, .112, .156), .46, .16),
            "webbing": material("SpitfireMk14Webbing", (.34, .27, .145), .88, .0, double_sided=True),
            "ink": material("SpitfireMk14Needle", (.86, .82, .64), .50, .04),
            "buff": material("SpitfireMk14SlipBall", (.78, .70, .48), .42, .02),
            "mirror": material("SpitfireMk14Mirror", (.36, .42, .42), .10, .94),
            "armour_edge": material("CockpitArmourEdge", (.082, .28, .19), .14, .0, alpha=.56, double_sided=True),
            "refl_edge": material("SpitfireMk14ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": pbr_tiled_material("SpitfireMk14DialAtlas", atlas_path, uv_scale=1.0, roughness=.64, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "armour_edge", "refl_edge", "dial", "mirror"}:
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
        mirrors dial art; see tools/blender/cockpit_card_audit.py.
        """
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = ("needle" if name.startswith("Needle")
                    else "rotor" if name in {"DirectionCard", "CompassCard"} else "card")
        self.cards.add(obj, facing, kind)
        return obj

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

    def screw(self, p, r: float = .0030, axis=(0, -1, 0), mat_key: str = "silver"):
        self.disk("Screw head", p, r, .0024, mat_key, 8, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0013
        self.rod("Screw slot", center - along * r * .60, center + along * r * .60, .00042, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0025, mat_key: str = "silver"):
        axis = Vector(normal).normalized()
        u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < .9 else Vector((1, 0, 0))).normalized()
        v = axis.cross(u)
        rings = [(1.0, 0.0), (.80, .35), (.34, .52)]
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

    def skin(self, name: str, rings, mat_key: str, thickness: float = 0.0, smooth: bool = True, offset: float = 0.0):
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
            mod.thickness, mod.offset = thickness, offset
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
        """Placard card on corners (BL, BR, TR, TL); samples only the plate's aspect-true band."""
        slot_key = key or name
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial")
        corner_uvs = placard_uv_corners(SPIT14_PLACARDS[slot_key][2])
        set_card_uvs(obj, lambda vi: self.uv(slot_key, *corner_uvs[vi]))
        return obj

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float):
        self.box(f"{key} plate", (x, y + .0025, z), (w + .004, .0036, h + .004), "steel", .0008)
        hw, hh = w * 0.5, h * 0.5
        pts = [(x - hw, y, z - hh), (x + hw, y, z - hh), (x + hw, y, z + hh), (x - hw, y, z + hh)]
        return self.badge(f"{key} label", pts, key=key)

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, normal_x: float = 1.0):
        """Non-mirrored riveted Air Ministry placard on port (+X) or starboard (-X) sidewall."""
        nx = 1.0 if normal_x >= 0 else -1.0
        self.box(f"{key} plate", (x - nx * .0022, y, z), (.0036, len_y + .004, h_z + .004), "steel", .0008)
        hy, hz = len_y * 0.5, h_z * 0.5
        if nx > 0:
            # Port wall facing +X (pilot looks left toward -X: -Y aft is left, +Y nose is right)
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            # Starboard wall facing -X (pilot looks right toward +X: +Y nose is left, -Y aft is right)
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(f"{key} label", pts, key=key)

    def placard_floor(self, key: str, x: float, y: float, z: float, w_x: float, len_y: float):
        self.box(f"{key} plate", (x, y, z - .002), (w_x + .004, len_y + .004, .003), "steel", .0008)
        hx, hy = w_x * 0.5, len_y * 0.5
        pts = [(x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z)]
        return self.badge(f"{key} label", pts, key=key)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        corner_uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        set_card_uvs(obj, lambda vi: corner_uvs[vi])
        self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
        obj.location = xyz

        def face_uv(vi):
            x, _, z = verts[vi]
            u, v = .5 + .5 * x / r, .5 + .5 * z / r
            return self.uv(tile, u, v) if tile else (u, v)

        set_card_uvs(obj, face_uv)
        return obj

    def face_side(self, name: str, xyz, r: float, tile: str, normal_x: float = -1.0):
        """Circular dial mounted on a port (+X) or starboard (-X) sidewall."""
        nx = 1.0 if normal_x >= 0 else -1.0
        cx, cy, cz = xyz
        segs = 28
        # Port wall (normal +X): the pilot looks toward -X, screen-right is +Y.
        # Starboard wall (normal -X): screen-right is -Y. Winding (right, up) gives the normal.
        ry = nx
        verts = [
            (cx, cy + ry * r * math.cos(math.tau * i / segs), cz + r * math.sin(math.tau * i / segs))
            for i in range(segs)
        ]
        obj = self.card(name, verts, [tuple(range(segs))], "dial")
        set_card_uvs(obj, lambda vi: self.uv(tile, .5 + .5 * math.cos(math.tau * vi / segs),
                                             .5 + .5 * math.sin(math.tau * vi / segs)))
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0019):
        outline = [(-width, -.21 * r), (width, -.21 * r), (width, .54 * r),
                   (0, .90 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def knob_sculpted(self, name: str, cx: float, cy: float, cz: float, rx: float, ry: float, rz: float, mat_key: str):
        n_u, n_v = 20, 10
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

    def rim(self, name: str, x: float, y: float, z: float, r: float, mat_key: str = "black", slim: bool = False):
        if slim:
            profile = [
                (1.06, .006), (1.06, .000), (1.045, -.0025), (1.022, -.0070),
                (.988, -.0082), (.945, -.0078), (.910, -.0050), (.895, .001),
            ]
        else:
            profile = [
                (1.10, .012), (1.10, .001), (1.065, -.004), (1.035, -.011),
                (.995, -.0130), (.925, -.0115), (.885, -.0070), (.865, .002),
            ]
        n = 36
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in self.circle(rr * r, y + off, n)]
        obj = self.mesh(
            name, verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            mat_key, smooth=True,
        )
        if mat_key == "black":
            obj.data.materials.append(self.mat["steel"])
            for poly in list(obj.data.polygons)[3 * n:4 * n]:
                poly.material_index = 1
        return obj

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "SpitfireMk14DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object) -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "SpitfireMk14DialAtlas"), -1)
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

    def export(self, output: Path) -> None:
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
        print(f"Cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Watertight BVH-Fitted Hull Tub, Tubular Longerons, Side Ribs, Seat & Stick
# ---------------------------------------------------------------------------


def build_tub(c: SpitfireMk14ShowcaseCockpit, ext: dict) -> dict:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]

    def wall_x(y: float, z: float, inset: float = 0.015) -> float:
        """Exact inner wall half-width strictly inside FuselageCenter AND intrusion_box (<=0.355)."""
        zc = max(-0.20, min(0.640, z))
        ox = fuselage_outer_x(y, zc, fuse_bvh)
        return max(0.06, min(0.355, ox - inset))

    def sill_x(y: float) -> float:
        """Half-width at the canopy sill (Z=0.645), tucked inside BOTH fuselage and canopy glass."""
        ox = fuselage_outer_x(y, 0.635, fuse_bvh)
        if HOOD_REAR_Y <= y <= WS_FOOT_Y:
            cx = abs(snap_to_bvh((0.42, y, SILL_Z_BASE), canopy_bvh).x)
            return min(ox - 0.004, cx - 0.002)
        return ox - 0.004

    # 1. Continuous curved elliptical inner tub liner spanning Y in [-0.844, +1.142]
    # Completely replaces hidden FuselageCenter [-0.850..+1.150] while sitting strictly
    # INSIDE the exterior skin (0 pokes, 0 sky/ground gaps!).
    ys_tub = [-0.844 + i * (1.142 - (-0.844)) / 48 for i in range(49)]
    tub_rings = []
    for y in ys_tub:
        zs = [-0.145, -0.095, 0.00, 0.12, 0.24, 0.36, 0.48, 0.565, 0.622]
        sb = [(0.0, y, -0.155)]
        for z in zs:
            ox = fuselage_outer_x(y, max(-0.20, min(0.640, z)), fuse_bvh)
            if y < -0.71 or (y > 0.79 and z < 0.56) or z < 0.025:
                # Forward/aft closed decks & lower belly hug the exterior skin: 1.0 mm inset
                # + 3.5 mm inward skin gauge keeps the inner face 4.5 mm in (<= 5 mm limit)
                wx = max(0.06, ox - 0.0010)
            else:
                wx = max(0.06, min(0.355, ox - 0.014))
            if z >= 0.560 and not (HOOD_REAR_Y <= y <= HOOD_BOW_Y):
                top_c = fuselage_top_z(0.0, y, fuse_bvh)
                z_eff = min(z, (top_c - 0.006) if top_c is not None else 0.610)
                ox_e = fuselage_outer_x(y, max(-0.20, min(0.640, z_eff)), fuse_bvh)
                wx = max(0.06, min(0.355, ox_e - 0.008))
                sb.append((wx, y, z_eff))
                continue
            sb.append((wx, y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        tub_rings.append(port + sb)
    c.skin("Rolled side skin", tub_rings, "paint", thickness=0.0035, smooth=False, offset=-1.0)

    def lip_under(side: int, y: float) -> tuple[float, float]:
        """Seat for the coaming's outer edge just under the fuselage cockpit-opening lip.

        Scans outboard from the intrusion box edge (|x| 0.356) for the first exterior skin
        surface at sill height and returns (|x|, z) 1.5 mm outboard of the lip edge and
        2.2 mm under it, so the edge seals against the skin (<= 5 mm skin gate).
        """
        for k in range(100):
            x = 0.356 + 0.001 * k
            hit, _, _, _ = fuse_bvh.ray_cast(Vector((side * (x + 0.0015), y, 1.4)), Vector((0.0, 0.0, -1.0)), 1.6)
            if hit is not None and abs(hit.z - SILL_Z_BASE) <= 0.02:
                return x + 0.0015, hit.z - 0.0022
        return fuselage_outer_x(y, SILL_Z_BASE - 0.004, fuse_bvh) - 0.002, SILL_Z_BASE - 0.004

    # Solid Interior Green sill coaming slab capping the sidewall from the tub wall top
    # (inside the cockpit volume) out to the fuselage cockpit-opening lip, so the gap between
    # tub and skin is sealed against the skin itself (no open-sidewall illusion below the
    # sill rails, no edge stopping short under the sliding hood glass).
    coam_ys = [HOOD_REAR_Y + i * (HOOD_BOW_Y - HOOD_REAR_Y) / 24 for i in range(25)]
    for s in (-1, 1):
        verts = []
        for cy in coam_ys:
            wx_in = min(0.3545, wall_x(cy, 0.622, inset=0.014) + 0.0005)
            lx, lz = lip_under(s, cy)
            verts += [(s * wx_in, cy, 0.623), (s * lx, cy, lz), (s * lx, cy, lz - 0.0016), (s * wx_in, cy, 0.618)]
        n_st = len(coam_ys)
        faces = [(4 * i + k, 4 * (i + 1) + k, 4 * (i + 1) + (k + 1) % 4, 4 * i + (k + 1) % 4)
                 for i in range(n_st - 1) for k in range(4)]
        faces += [(0, 1, 2, 3), tuple(4 * (n_st - 1) + k for k in (3, 2, 1, 0))]
        c.mesh("Cockpit sill coaming", verts, faces, "frame", smooth=False)

    def cut_inset(y: float, cut_y: float) -> float:
        """3.8 mm skin inset, tapered to 0.3 mm over the last 0.10 m before a fuselage cut.

        Cockpit view hides FuselageCenter and the exterior skin is back-face culled.
        The eye grazes both decks, so a full inset at the cut leaves a slit into the
        open FuselageFront/FuselageRear (aircraft playbook lesson 73).
        """
        return max(0.0003, 0.0038 * min(1.0, abs(cut_y - y) / 0.10))

    # 2. Forward closed nose cowl deck (Y in [+1.005, +1.152]) bridging windscreen foot to FuselageFront
    # (its last ring runs 2 mm into FuselageFront, cut at FUSELAGE_CUT_FRONT_Y).
    fwd_ys = [1.005 + i * (1.142 - 1.005) / 8 for i in range(9)] + [FUSELAGE_CUT_FRONT_Y + 0.002]
    fwd_rings = []
    for y in fwd_ys:
        top0 = fuselage_top_z(0.0, y, fuse_bvh) or 0.625
        inset = cut_inset(y, FUSELAGE_CUT_FRONT_Y)
        row = []
        for k in range(13):
            u = -1.0 + 2.0 * k / 12.0
            sx = max(0.06, fuselage_outer_x(y, 0.56, fuse_bvh) - inset)
            x = u * sx
            tz = fuselage_top_z(x, y, fuse_bvh)
            z = (tz - inset) if tz is not None else (top0 - 0.004 - 0.14 * u * u)
            z = min(z, SILL_Z_BASE - 0.003)
            row.append((x, y, z))
        fwd_rings.append(row)
    c.skin("Forward cowl fairing deck", fwd_rings, "paint", thickness=0.0035, smooth=True, offset=-1.0)

    # 3. Aft cut-down spine upper turtledeck (Y in [-0.852, -0.486]) bridging hood rear to FuselageRear
    # (its first ring runs 2 mm into FuselageRear, cut at FUSELAGE_CUT_REAR_Y). Where the exterior
    # spine is closed (crown z ~0.655, aft of y ~-0.70) the deck follows it: the sill-height cap
    # left a 1.1 cm slit under the crown through which the open FuselageRear showed.
    aft_ys = [FUSELAGE_CUT_REAR_Y - 0.002] + [-0.844 + i * (-0.486 - (-0.844)) / 10 for i in range(11)]
    aft_rings = []
    for y in aft_ys:
        top0 = fuselage_top_z(0.0, y, fuse_bvh) or 0.652
        closed_spine = top0 > 0.0
        inset = cut_inset(y, FUSELAGE_CUT_REAR_Y) if closed_spine else 0.0038
        row = []
        for k in range(13):
            u = -1.0 + 2.0 * k / 12.0
            sx = max(0.06, fuselage_outer_x(y, 0.54, fuse_bvh) - inset)
            x = u * sx
            tz = fuselage_top_z(x, y, fuse_bvh)
            z = (tz - inset) if tz is not None else (top0 - 0.004 - 0.10 * u * u)
            if not closed_spine:
                z = min(z, SILL_Z_BASE - 0.003)
            row.append((x, y, z))
        aft_rings.append(row)
    c.skin("Aft spine turtledeck", aft_rings, "paint", thickness=0.0035, smooth=True, offset=-1.0)

    # 3b. Closing bulkhead over the whole fuselage section at the FuselageRear cut. From the
    # lowest seat (eye 0.58 m) the eye is below the spine crown and looks between the aft cockpit
    # bulkhead (top 0.636 m) and the turtledeck into the open FuselageRear; steep side rays also
    # pass the aft bulkhead's edge (15 mm inside the skin). The 13-point deck rings sag a few mm
    # under the steep shoulders, so the plate is sampled densely around the whole section, 0.3 mm
    # inside the skin. It straddles the cut (y -0.853..-0.843) so no ray passes between its face
    # and the start of FuselageRear; behind the cut FuselageRear hides it from outside.
    close_y = FUSELAGE_CUT_REAR_Y + 0.002
    close_c = Vector((0.0, close_y, 0.25))
    outline = []
    for k in range(360):  # 1 deg: the shoulder is tightly curved, coarser chords leave slits
        d = Vector((math.cos(math.tau * k / 360), 0.0, math.sin(math.tau * k / 360)))
        hit, normal, _, _ = fuse_bvh.ray_cast(close_c, d, 2.0)
        if hit is None:
            raise RuntimeError(f"exterior fuselage open at y={close_y:.3f}, angle {k} deg")
        n = Vector(normal) if Vector(normal).dot(d) > 0.0 else -Vector(normal)
        p = hit - n * 0.0003
        outline.append((p.x, p.z))
    c.plate("Rear fuselage closing bulkhead", outline, close_y - 0.005, 0.010, "paint", .001)

    # 4. Forward footwell bulkhead (Y=+0.670) & aft cockpit closing bulkhead (Y=-0.835)
    fwd_bh = [
        (-wall_x(.670, -.13), -.13), (wall_x(.670, -.13), -.13),
        (wall_x(.670, .18), .18), (wall_x(.670, .40), .40),
        (wall_x(.670, .58), .58), (min(.354, sill_x(.670)), .640),
        (0.0, .640), (-min(.354, sill_x(.670)), .640),
        (-wall_x(.670, .58), .58), (-wall_x(.670, .40), .40),
        (-wall_x(.670, .18), .18),
    ]
    c.plate("Forward footwell bulkhead", fwd_bh, .668, .022, "paint", .004)
    aft_bh = [
        (-wall_x(-.825, -.13), -.13), (wall_x(-.825, -.13), -.13),
        (wall_x(-.825, .20), .20), (wall_x(-.825, .44), .44),
        (wall_x(-.825, .56), .56), (0.0, .636),
        (-wall_x(-.825, .56), .56), (-wall_x(-.825, .44), .44),
        (-wall_x(-.825, .20), .20),
    ]
    c.plate("Aft cockpit bulkhead", aft_bh, -.835, .018, "paint", .004)

    # 5. Open/plate raw-aluminum floor ribs & heel-boards (Spitfire Mk XIVe open-well floor!)
    for fy in (-.42, -.24, -.06, .12, .30, .48, .62):
        w_f = wall_x(fy, -.11) * 1.94
        c.box("Floor cross rib", (0.0, fy, -.126), (w_f, .024, .036), "alloy", .003)
    for s in (-1, 1):
        # Raw brushed-aluminum heel-boards with flanged edges & rubber anti-slip treads
        c.box("Raw aluminum footboard", (s * .174, .210, -.092), (.196, .840, .016), "alloy", .003)
        c.box("Footboard outer flange", (s * .268, .210, -.078), (.010, .820, .022), "alloy", .002)
        for i in range(9):
            c.box("Tread serration", (s * .174, .370 + i * .024, -.082), (.168, .010, .004), "rubber", .001)
        for i in range(14):
            c.rivet("Footboard rivet", (s * .254, -.10 + i * .042, -.083), (0, 0, 1), .0028, "silver")
        c.placard_floor("FootRest", s * .174, .290, -.083, .088, .032)

        # Curved tubular longerons (upper sill longeron + mid longeron + lower longeron)
        long_ys = [-0.48 + i * (0.64 - (-0.48)) / 14 for i in range(15)]
        c.tube("Upper sill longeron", [
            (s * min(0.352, sill_x(yy) - 0.014), yy, 0.618) for yy in long_ys
        ], .011, "frame", 3)
        c.tube("Mid tubular longeron", [
            (s * (wall_x(yy, 0.365) - 0.012), yy, 0.365) for yy in long_ys
        ], .0095, "frame", 3)
        c.tube("Lower tubular longeron", [
            (s * (wall_x(yy, 0.145) - 0.012), yy, 0.145) for yy in long_ys
        ], .0095, "frame", 3)

        # Pressed transverse side ribs (6 stations from aft seat to panel) + rivets
        for ry in (-.46, -.26, -.04, .18, .40, .58):
            def rib_sec(zz):
                wx = wall_x(ry, zz)
                return [
                    (s * (wx - d), ry + o, zz)
                    for d, o in ((.001, -.013), (.006, -.013), (.007, -.005), (.018, -.004),
                                 (.021, -.002), (.021, .005), (.016, .009), (.002, .010))
                ]
            zs_rib = [.026 + k * (0.615 - .026) / 19 for k in range(20)]
            chain = [p for zz in zs_rib for p in rib_sec(zz)]
            c.mesh(
                "Pressed frame channel", chain,
                [tuple(reversed(f)) if s < 0 else f for i in range(19) for j in range(7)
                 for f in [(i * 8 + j, (i + 1) * 8 + j, (i + 1) * 8 + j + 1, i * 8 + j + 1)]],
                "frame", True,
            )
            for k in range(1, 18, 2):
                zz = zs_rib[k]
                wx = wall_x(ry, zz)
                c.rivet("Frame flange rivet", (s * (wx - .007), ry - .010, zz), (-s, 0, 0), .0025,
                        "silver" if k % 4 == 1 else "paint")

        # Longitudinal stringers + clipped wiring/hydraulic looms
        for zz in (.045, .255, .490):
            ys_s = [-.48 + i * 1.06 / 12 for i in range(13)]
            c.tube("Longitudinal stringer", [(s * (wall_x(yy, zz) - .008), yy, zz) for yy in ys_s], .0055, "frame", 2)
        for i in range(4):
            zz = .088 + i * .011
            c.tube("Clipped cable loom", [
                (s * (wall_x(-.48, zz) - .018), -.48, zz),
                (s * (wall_x(.16, zz) - .018), .16, zz),
                (s * (wall_x(.44, zz + .035) - .018), .44, zz + .035),
                (s * (wall_x(.61, zz + .105) - .018), .61, zz + .105),
            ], .0034, "rubber" if i % 2 else "brass", 2)
        for ly in (-.46, -.26, -.04, .18, .40):
            z_loom = .112 + (.035 * max(0.0, (ly - .16) / .28))
            c.box("Loom saddle", (s * (wall_x(ly, z_loom) - .015), ly, z_loom), (.014, .016, .058), "steel", edge=0.0)

        # Two-tier cast light-alloy Spitfire rudder pedals (upper & lower footplates + stirrup)
        py_n = .535
        c.rod("Rudder linkage", (s * .178, .24, -.088), (s * .178, py_n + .022, -.042), .012, "steel", 16)
        # Lower heel-rest tier
        c.box("Pedal lower tier", (s * .178, py_n, -.038), (.142, .022, .042), "alloy", .005, smooth=True)
        # Upper toe-rest tier (authentic Spitfire two-tier cast rudder pedals!)
        c.box("Pedal upper tier", (s * .178, py_n - .004, .024), (.138, .020, .042), "alloy", .005, smooth=True)
        for side_arm in (-0.056, 0.056):
            c.rod("Pedal tier stanchion", (s * .178 + side_arm, py_n + .004, -.044),
                  (s * .178 + side_arm, py_n, .044), .007, "alloy", 12)
        for tz in (-.048, -.038, -.028, .014, .024, .034):
            c.box("Pedal grip ridge", (s * .178, py_n - .014, tz), (.126, .005, .0045), "alloy", .001)
        stirrup_pts = [
            (s * .238, py_n - .016, -.042), (s * .236, py_n - .018, .015), (s * .232, py_n - .020, .062),
            (s * .206, py_n - .022, .080), (s * .178, py_n - .022, .082), (s * .150, py_n - .022, .080),
            (s * .124, py_n - .020, .062), (s * .121, py_n - .018, .015), (s * .119, py_n - .016, -.042),
        ]
        c.tube("Pedal stirrup", stirrup_pts, .0075, "steel", 3)
        c.box("Rudder crossbar bracket", (s * .178, py_n + .024, -.042), (.064, .064, .036), "alloy", .003)

    c.box("Rudder crossbar mount", (0.0, .590, -.086), (.162, .048, .092), "frame", .005)
    c.rod("Rudder pedal crossbar", (-.254, .590, -.044), (.254, .590, -.044), .017, "steel", 24)

    # 6. Phenolic / Bakelite Brown Spitfire Bucket Seat, Black Leather Cushion, Armour & Sutton Harness
    c.box("Seat pan", (0.0, -.328, .052), (.365, .348, .054), "seat", .022, smooth=True)
    c.box("Seat back", (0.0, -.486, .212), (.360, .038, .340), "seat", .015, (math.radians(9), 0, 0), smooth=True)
    c.box("Seat leather cushion", (0.0, -.326, .092), (.318, .276, .038), "leather", .016, smooth=True)
    # Sloped steel seat armour & black leather head pad (tucked cleanly inside cut-down bubble hood!)
    c.box("Seat armour bulkhead", (0.0, -.540, .322), (.390, .034, .540), "frame", .018)
    c.box("Head pad", (0.0, -.514, .562), (.172, .078, .098), "leather", .022, smooth=True)
    for s in (-1, 1):
        c.box("Seat bucket flange", (s * .182, -.320, .098), (.036, .322, .110), "seat", .015, smooth=True)
        c.tube("Seat height rail", [
            (s * .196, -.556, .450), (s * .196, -.542, .112), (s * .196, -.296, .032),
        ], .012, "steel", 2)
        w = s * .096
        ctrl = [
            (w, -.526, .506), (w, -.492, .372), (w + s * .014, -.466, .228),
            (w + s * .028, -.380, .114), (w + s * .030, -.272, .112),
        ]
        path = []
        for a, b in zip(ctrl, ctrl[1:]):
            for k in range(3):
                f = k / 3.0
                path.append(tuple(u + f * (v - u) for u, v in zip(a, b)))
        path.append(ctrl[-1])
        verts = [(xx + off, yy, zz) for xx, yy, zz in path for off in (-.021, .021)]
        c.mesh("Sutton shoulder strap", verts,
               [(i, i + 1, i + 3, i + 2) for i in range(0, len(verts) - 2, 2)], "webbing")
        c.box("Harness shoulder anchor", (w, -.528, .506), (.046, .024, .028), "steel", .003)
        for a, b in zip(ctrl, ctrl[1:]):
            for off in (-.017, .017):
                c.strip("Sutton folded seam",
                        (a[0] + off, a[1] + .001, a[2] + .001),
                        (b[0] + off, b[1] + .001, b[2] + .001), .0022, .0022, "leather")
        c.box("Sutton buckle", (w + s * .014, -.460, .228), (.046, .012, .028), "steel", .002)
        # Lap belt straps draped on cushion
        c.strip("Sutton lap strap", (s * .162, -.340, .106), (s * .032, -.255, .114), .036, .005, "webbing")
    # Central quick-release box & brass pin
    c.disk("Sutton quick release", (0.0, -.252, .118), .024, .012, "alloy", 20, (0, 0, 1))
    c.disk("Sutton release pin", (0.0, -.252, .126), .008, .006, "brass", 14, (0, 0, 1))

    # 7. Authentic RAF Spade-Grip Control Column + 17-Ring Pleated Rubber Boot + Browning+Cannon Button
    # Sculpted 17-ring pleated rubber bellows boot seated on floor flange
    n_rad, n_rings = 32, 17
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = -0.095 + 0.112 * t
        base_r = 0.066 * (1.0 - t) ** 0.72 + 0.026 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0080 * math.sin(t * math.pi * 7.0) * math.sin(t * math.pi)
        rr = max(0.025, base_r + pleat)
        boot_rings.append([(rr * math.cos(math.tau * j / n_rad), 0.266 + rr * math.sin(math.tau * j / n_rad), z)
                           for j in range(n_rad)])
    c.skin("Column boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)
    c.box("Column boot mounting flange", (0.0, .266, -.102), (.164, .150, .026), "frame", .004)

    c.rod("Control column", (0.0, .266, -.072), (0.0, .217, .254), .021, "alloy", 24)
    c.disk("Column roll hinge boss", (0.0, .212, .254), .018, .028, "steel", 20)
    c.disk("Column roll hinge bolt", (0.0, .196, .254), .007, .008, "alloy", 6)
    for sx in (-.018, .018):
        c.tube("Column pneumatic hose", [
            (sx, .202, .258), (sx * 1.15, .196, .205),
            (sx * 1.25, .218, .120), (sx * 1.10, .246, .030), (sx * 0.90, .260, -.028),
        ], .0052, "rubber", 3)
        c.rod("Column hose ferrule", (sx, .202, .246), (sx, .202, .262), .0072, "alloy", 12)

    # High-res 56x18 smooth sculpted Spitfire spade grip torus with subtle wrapped hand-hold swells
    grip_y, grip_z = .204, .319
    r_maj, r_min = .069, .0122
    n_u, n_v = 56, 18
    sp_verts = []
    for i in range(n_u):
        u = math.tau * i / n_u
        cu, su = math.cos(u), math.sin(u)
        rm = r_min * (1.0 + 0.14 * (cu ** 4) + 0.032 * (cu ** 4) * math.sin(u * 24.0))
        for j in range(n_v):
            v = math.tau * j / n_v
            cv, sv = math.cos(v), math.sin(v)
            sp_verts.append(((r_maj + rm * cv) * cu, grip_y + rm * sv, grip_z + (r_maj + rm * cv) * su))
    sp_faces = [
        (i * n_v + j, ((i + 1) % n_u) * n_v + j, ((i + 1) % n_u) * n_v + (j + 1) % n_v, i * n_v + (j + 1) % n_v)
        for i in range(n_u) for j in range(n_v)
    ]
    c.mesh("Spade grip casting", sp_verts, sp_faces, "black", smooth=True)
    c.disk("Spade grip hinge collar", (0.0, grip_y, .254), .016, .018, "black", 18)
    c.rod("Spade grip web", (0.0, grip_y, .253), (0.0, grip_y, .349), .011, "alloy", 18)
    # Iconic RAF Browning + Cannon gun-firing button housing & red fire button (seated flush on ring!)
    c.box("Gun firing housing", (-.024, grip_y - .002, grip_z + .062), (.028, .034, .052),
          "alloy", .004, rotation=(0, math.radians(-16), 0), smooth=True)
    c.box("Gun firing safety slide", (-.024, grip_y - .017, grip_z + .062), (.016, .012, .022),
          "brass", .0015, rotation=(0, math.radians(-16), 0))
    c.disk("Spade grip centre", (0.0, grip_y - .013, .340), .021, .016, "black", 28)
    c.disk("Grip button guard", (0.0, grip_y - .023, .340), .013, .010, "alloy", 22)
    c.knob_sculpted("Grip fire button", 0.0, grip_y - .030, .340, .0085, .0065, .0085, "red")
    c.rod("Brake hand lever", (-.047, grip_y - .022, .295), (.031, grip_y - .031, .316), .0058, "alloy", 16)
    c.rod("Brake lever pivot arm", (0.0, grip_y - .010, .300), (-.047, grip_y - .022, .295), .0045, "steel", 12)

    return {"wall_x": wall_x, "sill_x": sill_x}


# ---------------------------------------------------------------------------
# Clear-View Bubble Canopy, Armoured Windscreen, Quarter-Lights & Frames
# ---------------------------------------------------------------------------


def build_canopy(c: SpitfireMk14ShowcaseCockpit, ext: dict, hull: dict) -> None:
    ws_bvh = ext["ws_bvh"]
    hood_bvh = ext["hood_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    wall_x = hull["wall_x"]

    # 1. Sample HoodPane directly on CanopyHoodGlass (-0.490 .. +0.660)
    ys_hood = [HOOD_REAR_Y + (HOOD_BOW_Y - HOOD_REAR_Y) * i / 36.0 for i in range(37)]
    hood_rings = [sample_hood_ring(yy, hood_bvh, count=49) for yy in ys_hood]
    c.live.append(c.skin("HoodPane", hood_rings, "glass", smooth=True))

    # 2. Exact flat laminated armoured front windscreen snapped directly to Canopy (ws_bvh)
    # Measured exact flat-pane vertices on spitfire-mk14_lod0.glb Canopy:
    c_fl = snap_to_bvh((-0.1535, WS_FOOT_Y, 0.7101), ws_bvh)
    c_fr = Vector((abs(c_fl.x), c_fl.y, c_fl.z))
    c_fl = Vector((-abs(c_fl.x), c_fl.y, c_fl.z))
    # Snap upper corners right onto the shared hood front bow ring (y=+0.660) -> 0.00 mm mount gap!
    bow_ring = hood_rings[-1]
    c_tr = Vector(min(bow_ring, key=lambda p: abs(p[0] - 0.1071)))
    c_tl = Vector((-abs(c_tr.x), c_tr.y, c_tr.z))
    c_tr = Vector((abs(c_tr.x), c_tr.y, c_tr.z))
    corners = [tuple(c_fl), tuple(c_fr), tuple(c_tr), tuple(c_tl)]

    # ArmourPane (multi-column strip so all perimeter vertices sit strictly on Canopy surface)
    arm_cols = 8
    arm_verts = [tuple(c_fl.lerp(c_fr, i / arm_cols)) for i in range(arm_cols + 1)] + [
        tuple(c_tl.lerp(c_tr, i / arm_cols)) for i in range(arm_cols + 1)
    ]
    arm_faces = [(i, i + 1, arm_cols + 1 + i + 1, arm_cols + 1 + i) for i in range(arm_cols)]
    arm_obj = c.mesh("ArmourPane", arm_verts, arm_faces, "glass")
    arm_uv = arm_obj.data.uv_layers.new().data
    for poly in arm_obj.data.polygons:
        for li in poly.loop_indices:
            vi = arm_obj.data.loops[li].vertex_index
            arm_uv[li].uv = ((vi % (arm_cols + 1)) / arm_cols, float(vi // (arm_cols + 1)))
    c.live.append(arm_obj)

    pane_n = (c_fr - c_fl).cross(c_tl - c_fl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n  # inward toward pilot (-Y, -Z)

    # Thick laminated bottle-green bulletproof glass polished edges (`CockpitArmourEdge`)
    inner_glass = [Vector(v) + pane_n * 0.020 for v in corners]
    g_center = sum(inner_glass, Vector((0, 0, 0))) / 4.0
    inner_chamfer = [p + (g_center - p).normalized() * 0.004 for p in inner_glass]
    c.mesh("Armour polished edges", [*corners, *inner_chamfer],
           [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)], "armour_edge", smooth=False)

    # 3. Cast/extruded alloy armoured windscreen frame + darker inner flange + rubber glazing bead + hex bolts
    # Section width 26 mm, depth 22 mm (well inside 45 mm / 35 mm limits!)
    frame_prof = [
        (-0.0125, 0.0000), (0.0125, 0.0000),
        (0.0140, 0.0035), (0.0130, 0.0125),
        (0.0095, 0.0155), (0.0085, 0.0205),
        (0.0058, 0.0225), (-0.0058, 0.0225),
        (-0.0085, 0.0205), (-0.0095, 0.0155),
        (-0.0130, 0.0125), (-0.0140, 0.0035),
    ]
    gasket_prof = [
        (-0.0022, 0.0005), (0.0022, 0.0005),
        (0.0026, 0.0032), (0.0014, 0.0045),
        (-0.0014, 0.0045), (-0.0026, 0.0032),
    ]
    ws_center = Vector((0.0, 0.84, 0.82))
    for i in range(4):
        a = Vector(corners[i])
        b = Vector(corners[(i + 1) % 4])
        n_seg = 10 if i == 2 else 6
        pts_edge, pts_seal = [], []
        for k in range(n_seg + 1):
            t = k / n_seg
            p = a.lerp(b, t)
            if i == 2:
                p = snap_to_bvh(p, ws_bvh)
            pts_edge.append(p)
            to_c = ws_center - p
            to_c_plane = (to_c - pane_n * to_c.dot(pane_n)).normalized()
            pts_seal.append(p + to_c_plane * 0.012 + pane_n * 0.0015)
        c.swept_section(
            "Windscreen armour extrusion", pts_edge, frame_prof, lambda _p: pane_n,
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(8, 9, 10),
        )
        c.swept_section("Windscreen sealing strip", pts_seal, gasket_prof, lambda _p: pane_n, "rubber", split_deg=35.0)
        for f in (.16, .50, .84):
            bp = pts_edge[int(round(f * n_seg))] + pane_n * 0.0225
            c.disk("Windscreen hex bolt", bp, .0034, .0040, "alloy", 6, tuple(pane_n))

    # 4. Internal streamlined Spitfire rear-view mirror tucked cleanly INSIDE upper windscreen bow
    # (zero exterior skin penetration!)
    mir_y, mir_z = HOOD_BOW_Y + 0.018, c_tr.z - 0.042
    c.box("Mirror mounting stem", (0.0, mir_y + 0.004, c_tr.z - 0.018), (.014, .012, .048), "frame", .002)
    c.box("Mirror housing", (0.0, mir_y, mir_z), (.096, .022, .034), "frame", .008,
          rotation=(math.radians(-8), 0, 0), smooth=True)
    c.box("Mirror silvered face", (0.0, mir_y - .010, mir_z), (.084, .004, .025), "mirror", .001,
          rotation=(math.radians(-8), 0, 0))

    # 5. Stepped U-channel clear-view Hood front & rear alloy bows + tucked seals + rivets
    bow_prof = [
        (-0.0105, 0.0000), (0.0105, 0.0000),
        (0.0120, 0.0025), (0.0110, 0.0085),
        (0.0072, 0.0105), (0.0062, 0.0155),
        (0.0038, 0.0175), (-0.0038, 0.0175),
        (-0.0062, 0.0155), (-0.0072, 0.0105),
        (-0.0110, 0.0085), (-0.0120, 0.0025),
    ]
    seal_prof = [(-0.0020, 0.0000), (0.0020, 0.0000), (0.0020, 0.0030), (-0.0020, 0.0030)]
    for section in (hood_rings[0], hood_rings[-1]):
        sec_y = section[len(section) // 2][1]
        arch_ctr = Vector((0.0, sec_y, SILL_Z_BASE))
        c.swept_section(
            "Hood slim alloy bow", section, bow_prof,
            lambda p, ctr=arch_ctr: (ctr - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
        )
        seal_pts = [Vector(p) + (arch_ctr - Vector(p)).normalized() * 0.0055 + Vector((0, -0.004, 0)) for p in section]
        c.swept_section("Hood seal", seal_pts, seal_prof,
                        lambda p, ctr=arch_ctr: (ctr - p).normalized(), "rubber", split_deg=35.0)
        for i in range(4, len(section) - 4, 6):
            p = Vector(section[i])
            in_n = (arch_ctr - p).normalized()
            c.rivet("Hood bow rivet", tuple(p + in_n * 0.0176), tuple(in_n), .0025, "alloy")

    # 6. Perspex side quarter-lights snapped directly to Canopy (ws_bvh) + chamfered frames + C-channel tracks
    quarter_prof = [
        (-0.0095, 0.000), (0.0095, 0.000),
        (0.0105, 0.004), (0.0105, 0.013),
        (0.0075, 0.015), (-0.0075, 0.015),
        (-0.0105, 0.013), (-0.0105, 0.004),
    ]
    track_prof = [
        (-0.009, 0.000), (0.009, 0.000),
        (0.009, 0.015), (0.005, 0.015),
        (0.005, 0.006), (-0.005, 0.006),
        (-0.005, 0.015), (-0.009, 0.015),
    ]
    quarters = []
    for s in (-1, 1):
        top = c_tr if s > 0 else c_tl
        foot = c_fr if s > 0 else c_fl
        side_ring = bow_ring if s > 0 else bow_ring[::-1]
        end_pts = [Vector(p) for p in side_ring[:len(side_ring) // 2 + 1]]
        upper = min(range(len(end_pts)), key=lambda k: abs(end_pts[k].x - top.x))
        end_pts = end_pts[:upper + 1]
        start_pts = [
            snap_to_bvh((s * (0.220 - 0.0665 * (i / max(1, len(end_pts) - 1))),
                         WS_FOOT_Y, SILL_Z_BASE + (foot.z - SILL_Z_BASE) * (i / max(1, len(end_pts) - 1))), ws_bvh)
            for i in range(len(end_pts))
        ]
        start_pts[-1] = foot
        ribs = []
        for k in range(25):
            t = k / 24.0
            row = []
            for j, (a, b) in enumerate(zip(start_pts, end_pts)):
                if k == 0:
                    snapped = a
                elif k == 24:
                    snapped = b
                elif j == len(end_pts) - 1:
                    snapped = foot.lerp(top, t)
                else:
                    guess = a.lerp(b, t)
                    snapped = snap_to_bvh(guess, ws_bvh)
                row.append(tuple(snapped))
            ribs.append(row)
        quarters.append(c.skin("Perspex quarter", ribs, "glass", smooth=True))

        # Quarter-light sill & rear header extrusions
        sill_edge = [row[0] for row in ribs]
        front_edge = [row[j] for j in range(len(ribs[0]))]  # wait: k=0 is front!
        front_edge = list(ribs[0])
        c.swept_section(
            "Windscreen quarter extrusion", sill_edge, quarter_prof,
            lambda _p, sg=s: Vector((-sg * 0.85, -0.10, -0.50)).normalized(),
            "frame", split_deg=30.0,
        )
        c.swept_section(
            "Windscreen quarter extrusion", front_edge, quarter_prof,
            lambda _p, sg=s: Vector((-sg * 0.50, -0.80, -0.35)).normalized(),
            "frame", split_deg=30.0,
        )
        for ri in range(3, len(sill_edge) - 3, 5):
            ep = Vector(sill_edge[ri])
            in_n = Vector((-s * 0.85, -0.10, -0.50)).normalized()
            c.rivet("Quarter frame rivet", tuple(ep + in_n * 0.0155), tuple(in_n), .0024, "alloy")

        # C-channel sliding hood guide track along the sill + steel runner shoes
        track_pts = [ring[0 if s > 0 else -1] for ring in hood_rings]
        c.swept_section(
            "Canopy slide track", track_pts, track_prof,
            lambda _p, sg=s: Vector((-sg, 0.0, 0.0)), "alloy", split_deg=28.0,
        )
        for ty in (-.32, .05, .42):
            tp = min(track_pts, key=lambda pt: abs(pt[1] - ty))
            c.box("Hood runner shoe", (tp[0] - s * .009, tp[1], tp[2] + .004), (.012, .038, .012), "steel", .002)

        # Seamless inner windscreen sill fairing closing quarter sill down to upper sidewall
        base = [Vector(p) for p in sill_edge]
        wall_top = [(s * (wall_x(p.y, SILL_Z_BASE - .02) - .004), p.y, SILL_Z_BASE - .022) for p in base]
        c.mesh(
            "Windscreen sill fairing", [tuple(p) for p in base] + wall_top,
            [(i, i + 1, len(base) + i + 1, len(base) + i) for i in range(len(base) - 1)],
            "frame", True,
        )

    c.live.append(join_cockpit_meshes("QuarterPanes", quarters, c.group))


# ---------------------------------------------------------------------------
# Instrument Bulkhead, Blind Flying 6-Pack, Griffon Sub-Panels & Gyro Mk IIE
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: SpitfireMk14ShowcaseCockpit, ext: dict, hull: dict) -> None:
    wall_x = hull["wall_x"]
    sill_x = hull["sill_x"]

    # 1. Main Instrument Bulkhead tilted 5.4 deg (k=0.095) upward toward pilot eye so
    # gauges read cleanly and panel_face_angle_deg (~22.8 deg) passes comfortably <= 25 deg!
    def panel_y(z: float, base: float = .584, ref_z: float = .425) -> float:
        return base + (z - ref_z) * .095

    def tilted_plate(name: str, xz, base_y: float, depth: float, mat_key: str, ref_z: float = .425):
        n = len(xz)
        verts = [(x, panel_y(z, base_y + off, ref_z), z) for off in (0.0, depth) for x, z in xz]
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        return c.bevel(c.mesh(name, verts, faces, mat_key), .0025)

    arch = [
        (-(wall_x(.585, .200) - .006), .200), (wall_x(.585, .200) - .006, .200),
        (wall_x(.585, .360) - .006, .360), (wall_x(.585, .480) - .006, .480),
        (wall_x(.585, .560) - .006, .560), (min(.346, sill_x(.585) - .018), .615),
        (.220, .636), (.110, .646), (0.0, .650), (-.110, .646), (-.220, .636),
        (-min(.346, sill_x(.585) - .018), .615), (-(wall_x(.585, .560) - .006), .560),
        (-(wall_x(.585, .480) - .006), .480), (-(wall_x(.585, .360) - .006), .360),
    ]
    tilted_plate("Instrument bulkhead", arch, .584, .030, "enamel")
    c.mesh("Instrument panel face",
           [(x, panel_y(z, .5830), z) for x, z in arch],
           [tuple(range(len(arch)))], "panel", smooth=False)

    # Riveted RAF Interior Grey-Green upper brow arch & bolted steel gunsight crossbar
    brow_outer = [
        (-min(.352, sill_x(.578) - .012), .612), (-.225, .638), (-.112, .649), (0.0, .653),
        (.112, .649), (.225, .638), (min(.352, sill_x(.578) - .012), .612),
    ]
    brow_inner = [
        (-min(.332, sill_x(.578) - .034), .582), (-.205, .602), (-.102, .614), (0.0, .618),
        (.102, .614), (.205, .602), (min(.332, sill_x(.578) - .034), .582),
    ]
    c.plate("Upper bulkhead green arch", brow_outer + list(reversed(brow_inner)), .575, .016, "paint", .002)
    for bx, bz in brow_outer[1:-1]:
        c.rivet("Upper arch rivet", (bx * .96, .573, bz - .012), (0, -1, 0), .0028, "silver")

    crossbar_pts = [
        (-.245, .569, .578), (-.160, .567, .602), (-.060, .565, .612),
        (.060, .565, .612), (.160, .567, .602), (.245, .569, .578),
    ]
    for a, b in zip(crossbar_pts, crossbar_pts[1:]):
        c.strip("Sight mounting crossbar", a, b, .018, .014, "black")
    for bx, bz in ((-.210, .586), (-.115, .606), (.115, .606), (.210, .586)):
        c.disk("Crossbar hex bolt", (bx, .559, bz), .0052, .006, "alloy", 6)

    # Curved black rubber windscreen demister hose along starboard brow
    c.tube("Windscreen demister hose", [
        (.065, .566, .634), (.145, .564, .626), (.225, .562, .606), (.310, .558, .576),
    ], .0095, "rubber", 3)
    c.rod("Demister hose clamp", (.248, .562, .598), (.262, .561, .593), .0115, "alloy", 14)

    # Padded black leather glare-shield crash pad & watertight matte-black forward glare deck
    coaming_pts = [
        (-min(.352, sill_x(.580) - .008), .582, .618), (-.228, .582, .642), (-.114, .582, .653),
        (0.0, .582, .657), (.114, .582, .653), (.228, .582, .642), (min(.352, sill_x(.580) - .008), .582, .618),
    ]
    c.tube("Padded leather crash pad", coaming_pts, .014, "leather", 3)

    # Glare-shield deck seals from Y=0.584 to Y=0.796 (inside intrusion_box), plus forward
    # under-windscreen apron hugging 3.5 mm below Canopy/FuselageCenter from Y=0.796..1.008!
    glare_ys = [0.584 + i * (0.796 - 0.584) / 6 for i in range(7)]
    glare_rings = []
    for k, gy in enumerate(glare_ys):
        t = k / 6.0
        sx = min(0.354, sill_x(gy) - 0.002)
        z_ctr = 0.652 + 0.022 * t
        z_edge = 0.624 + (SILL_Z_BASE - 0.006 - 0.624) * t
        row = []
        for j in range(13):
            u = -1.0 + 2.0 * j / 12.0
            x = u * sx
            z = z_edge + (z_ctr - z_edge) * math.cos(u * math.pi * 0.5)
            row.append((x, gy, z))
        glare_rings.append(row)
    c.skin("Glare shield deck", glare_rings, "enamel", thickness=0.006, smooth=True, offset=-1.0)

    # Forward cowl apron under windscreen foot (Y=0.794..1.008), hugging within 4 mm of exterior skin/windscreen
    apron_ys = [0.794 + i * (1.008 - 0.794) / 6 for i in range(7)]
    apron_rings = []
    fuse_bvh = ext["fuselage_bvh"]
    for k, gy in enumerate(apron_ys):
        t = k / 6.0
        sx = sill_x(gy) - 0.008
        z_ctr = 0.674 + 0.032 * t
        z_edge = SILL_Z_BASE - 0.008
        row = []
        for j in range(13):
            u = -1.0 + 2.0 * j / 12.0
            x = u * sx
            z = z_edge + (z_ctr - z_edge) * math.cos(u * math.pi * 0.5)
            # Clamp smoothly under fuselage/windscreen top
            tz = fuselage_top_z(x, gy, fuse_bvh)
            if tz is not None:
                z = min(z, tz - 0.0038)
            row.append((x, gy, z))
        apron_rings.append(row)
    c.skin("Windscreen cowl apron", apron_rings, "enamel", thickness=0.004, smooth=True, offset=-1.0)

    # 2. Iconic Shock-Mounted Arched-Crest Blind Flying 6-Pack (`SpitfireMk14Blind` on front face)
    bf_outline = [
        (-.192, .250), (.192, .250), (.194, .506), (.138, .524), (.068, .535),
        (0.0, .538), (-.068, .535), (-.138, .524), (-.194, .506),
    ]
    tilted_plate("Blind flying shadow lip", [(x * .97, z) for x, z in bf_outline], .574, .012, "rubber", .394)
    tilted_plate("Blind flying panel", bf_outline, .560, .022, "enamel", .394)
    c.mesh("Blind flying face",
           [(x, panel_y(z, .5590, .394), z) for x, z in bf_outline],
           [tuple(range(len(bf_outline)))], "blind", smooth=False)
    for x, z in ((-.174, .266), (.174, .266), (-.174, .498), (.174, .498), (0.0, .524)):
        iy = panel_y(z, .556, .394)
        c.disk("Isolation mount", (x, iy, z), .0095, .009, "rubber", 16)
        c.screw((x, iy - .005, z), .0042)

    # 3. Full RAF Griffon 65 Instrument Fit (ALL 13 live needles/cards + HorizonBall + SlipBall preserved!)
    bakelite_brown_gauges = {"Boost", "Coolant", "OilTemp"}
    gauges = (
        ("Airspeed", -.123, .446, .048), ("Horizon", 0.0, .448, .049), ("Climb", .123, .446, .048),
        ("Altitude", -.123, .322, .046), ("Direction", 0.0, .322, .041), ("Turn", .123, .322, .046),
        ("Rpm", .254, .494, .044), ("Boost", .308, .404, .033),
        ("Coolant", .310, .316, .030), ("OilTemp", .240, .316, .030),
        ("Fuel", .298, .238, .031), ("OilPressure", .224, .236, .025),
        ("Voltmeter", .246, .386, .023),
        ("ElevTrimGauge", -.326, .352, .021),
        ("Oxygen", -.298, .440, .035), ("Brakes", -.296, .248, .031),
    )
    for name, x, z, r in gauges:
        y = panel_y(z, .553, .394) if abs(x) < .198 else panel_y(z, .576, .425)
        is_slim = name in bakelite_brown_gauges
        c.rim(f"{name} bezel", x, y, z, r, mat_key="seat" if is_slim else "black", slim=is_slim)
        dial_y = y - (.0022 if is_slim else .0035)
        glass_y = y - (.0068 if is_slim else .0100)
        needle_y = y - (.0045 if is_slim else .0068)
        boss_y = y - (.0060 if is_slim else .0088)
        dial_r = (.93 if is_slim else .91) * r
        glass_r = (.905 if is_slim else .870) * r
        c.face(f"{name} dial", (x, dial_y, z), dial_r, name)
        c.covers.append(c.face(f"{name} glass", (x, glass_y, z), glass_r))
        for dx in (-.78, .78):
            for dz in (-.78, .78):
                c.screw((x + dx * r, y - .004, z + dz * r), .0023)
        if name == "Horizon":
            c.live.append(c.face("HorizonBall", (x, needle_y, z), .70 * r))
        elif name == "Direction":
            c.live.append(c.face("DirectionCard", (x, needle_y, z), .72 * r, "Compass"))
            c.box("Lubber line", (x, y - .0095, z + r * .54), (.0022, .0022, .013), "ink", .0004)
        elif name in {"Airspeed", "Altitude", "Climb", "Turn", "Rpm", "Boost", "Coolant", "OilTemp", "Fuel"}:
            c.needle("Needle" + name, (x, needle_y, z), .86 * r)
            c.disk("Needle boss", (x, boss_y, z), .0044, .0030, "ink", 12)
            if name == "Altitude":
                c.needle("NeedleAltitudeThousands", (x, y - .0095, z), .57 * r, .0030)
            if name == "Turn":
                ball = c.disk("SlipBall", (x, y - .0076, z - .36 * r), .0039, .0042, "buff", 16)
                c.live.append(ball)

    # 4. Port & Starboard Sub-Panel Controls, Undercarriage Box, Flaps, Magnetos, Floodlights
    # Vertical RAF Undercarriage Indicator Box (port sub-panel) + 6-lobed dimmer knob
    c.box("Undercarriage indicator housing", (-.264, .572, .352), (.048, .022, .070), "black", .0025)
    c.placard_front("ChassisIndicator", -.264, .559, .352, .042, .062)
    c.box("Undercarriage shutter bar", (-.264, .556, .352), (.042, .005, .005), "steel", .001)
    c.disk("Undercarriage dimmer", (-.264, .568, .396), .011, .012, "black", 14)

    # Brushed-alloy Flap Selector Gate & lever (port upper sub-panel)
    c.box("Flap selector plate", (-.242, .577, .498), (.038, .010, .044), "alloy", .002)
    c.box("Flap selector slot", (-.242, .571, .498), (.011, .006, .030), "black", .001)
    c.disk("Flap lever boss", (-.242, .566, .492), .008, .012, "alloy", 14)
    c.rod("Flap lever", (-.242, .562, .492), (-.242, .548, .518), .0044, "alloy", 14)
    c.box("Flap paddle", (-.242, .546, .522), (.020, .006, .018), "alloy", .002)
    c.placard_front("Flaps", -.242, .577, .534, .054, .018)

    # Guarded Dual Magneto Ignition Switches (far port)
    c.box("Magneto switch plate", (-.322, .576, .300), (.036, .010, .042), "black", .002)
    for mx in (-.331, -.313):
        c.tube("Magneto guard", [
            (mx - .006, .574, .290), (mx - .006, .556, .290),
            (mx + .006, .556, .310), (mx + .006, .574, .310),
        ], .0016, "steel", 1)
        c.disk("Magneto switch", (mx, .569, .300), .0046, .008, "alloy", 12)
        c.rod("Magneto toggle", (mx, .566, .300), (mx, .554, .308), .0019, "silver", 10)
    c.placard_front("Ignition", -.322, .577, .334, .046, .016)

    # Starboard Supercharger / Radiator test & Fuel Warning lamps + placards (clear of bezels!)
    c.placard_front("Cooling", .246, .577, .426, .054, .018)
    c.disk("Supercharger test button", (.232, .568, .442), .0055, .010, "steel", 14)
    c.disk("Supercharger warning lamp", (.260, .568, .442), .0055, .010, "red", 14)
    c.disk("Fuel warning socket", (.320, .573, .482), .008, .012, "black", 14)
    fuel_lamp = c.disk("FuelPressureWarningLamp", (.320, .565, .482), .005, .006, "red", 14)
    c.live.append(fuel_lamp)
    c.placard_front("FuelLamp", .316, .577, .456, .052, .017)

    # Spitfire F Mk XIVe Griffon 65 Operating Limits plate (port top sub-panel, clear of flap gate)
    c.placard_front("Limits", -.306, .577, .526, .068, .019)

    # Floodlight dimmers & hooded Starter / Booster Coil buttons along bottom panel lip
    for x in (-.120, -.060):
        c.disk("Dimmer housing", (x, .575, .224), .011, .014, "black", 16)
        c.disk("Dimmer knob", (x, .563, .224), .0085, .012, "black", 16)
        c.box("Dimmer pointer", (x, .556, .227), (.0024, .003, .011), "alloy", .0005)
    for x in (.062, .118):
        c.box("Starter cover base", (x, .575, .224), (.028, .014, .030), "black", .002)
        c.disk("Pushbutton housing", (x, .566, .224), .0095, .010, "silver", 14)
        c.disk("Pushbutton", (x, .559, .224), .0065, .008, "black", 12)
        c.box("Starter safety flap", (x, .560, .238), (.024, .016, .004), "alloy", .001, (math.radians(-28), 0, 0))
    c.placard_front("Starting", .090, .577, .204, .104, .018)

    # Dual hooded cockpit instrument floodlight lamps under upper green brow
    for s in (-1, 1):
        lx, lz = s * .206, .586
        c.box("Floodlight mount", (lx, .578, lz), (.020, .016, .020), "frame", .003)
        c.rod("Floodlight stem", (lx, .575, lz), (lx - s * .006, .548, lz - .004), .0044, "steel", 12)
        c.rod("Floodlight hood", (lx - s * .005, .554, lz + .002),
              (lx - s * .018, .534, lz - .014), .0105, "black", 16)
        c.disk("Floodlight dimmer cap", (lx - s * .004, .558, lz + .005), .0072, .006, "brass", 12)

    # Lower riveted RAF Interior Grey-Green structural bulkhead arch + Main Fuel Cock + Brass Ki-Gass Primer
    lower_outer = [(-wall_x(.580, .026), .026), (-wall_x(.580, .202), .202),
                   (wall_x(.580, .202), .202), (wall_x(.580, .026), .026)]
    lower_cut = [
        (.185, .026), (.172, .084), (.135, .138), (.072, .172),
        (0.0, .182), (-.072, .172), (-.135, .138), (-.172, .084), (-.185, .026),
    ]
    c.plate("Lower green structural arch", lower_outer + lower_cut, .578, .020, "paint", .003)
    for rx, rz in lower_cut[1:-1]:
        c.rivet("Lower arch rivet", (rx * 1.12, .576, rz + .008), (0, -1, 0), .0026, "silver")

    c.box("Fuel cock plate", (.106, .568, .134), (.034, .014, .062), "alloy", .002)
    c.placard_front("FuelCock", .106, .559, .134, .028, .054)
    c.rod("Fuel cock lever", (.106, .560, .128), (.106, .538, .148), .004, "steel", 12)
    c.knob_sculpted("Fuel cock knob", .106, .534, .151, .008, .008, .008, "seat")

    c.disk("Ki-Gass flange", (.192, .574, .156), .018, .008, "brass", 18)
    c.rod("Ki-Gass plunger stem", (.192, .574, .156), (.192, .544, .156), .0062, "brass", 14)
    c.disk("Ki-Gass knurled handle", (.192, .540, .156), .013, .014, "brass", 18)

    # 5. P.8 / P.11 Magnetic Compass below lower panel + brass deviation card holder
    cx, cy, cz = 0.0, .494, .176
    c.box("Compass bracket", (0.0, .548, .166), (.118, .096, .038), "frame", .004)
    c.rim("Compass case", cx, cy, cz, .048, mat_key="black", slim=False)
    c.live.append(c.face("CompassCard", (cx, cy - .0065, cz), .042, "Compass"))
    c.box("Compass lubber", (0.0, cy - .012, cz + .030), (.0022, .0022, .013), "ink", .0004)
    c.box("Deviation card frame", (-.126, .569, .154), (.052, .008, .036), "brass", .002)
    c.box("Deviation card face", (-.126, .564, .154), (.042, .003, .026), "webbing", .0008)

    # 6. Compact Historically Grounded G.G.S. Mk IID Gyro Gunsight
    # Centered at X=0.000 on the hero eye line (SpitfireCockpitMotionModel.GetHeroPilotEyeDatum
    # via pilot_eye_blender): the sight head is authored for z 0.720 and lifted as a unit onto a
    # riser on the mounting yoke. Compact cylindrical body + knurled brass/black range & span
    # rings + slim side glass clips.
    eye_z = pilot_eye_blender(CARD_AUDIT_ID).z
    lift = eye_z - .720
    c.box("Sight deck", (0.0, .592, .644), (.154, .092, .018), "frame", .004)
    c.box("G.G.S. mounting yoke", (0.0, .534, .634), (.088, .078, .026), "black", .005)
    for sx in (-.036, .036):
        c.disk("Sight yoke hex bolt", (sx, .494, .634), .0052, .006, "alloy", 6)
    # Riser pedestal: from inside the yoke up into the lower housing.
    riser_top = .634 + lift + .004
    c.box("G.G.S. riser pedestal", (0.0, .515, (.640 + riser_top) * .5), (.056, .040, riser_top - .640),
          "black", .004)

    # Cylindrical matte-black G.G.S. Mk IID body + knurled brass/black range & span rings
    c.disk("G.G.S. lower housing", (0.0, .502, .646 + lift), .036, .024, "black", 32, (0, 0, 1))
    c.disk("G.G.S. span ring", (0.0, .502, .661 + lift), .040, .009, "black", 32, (0, 0, 1))
    c.disk("G.G.S. range ring", (0.0, .502, .670 + lift), .041, .009, "brass", 32, (0, 0, 1))
    for k in range(20):
        a = k * math.tau / 20
        c.rod("G.G.S. ring knurl",
              (.0405 * math.cos(a), .502 + .0405 * math.sin(a), .657 + lift),
              (.0405 * math.cos(a), .502 + .0405 * math.sin(a), .674 + lift), .0014, "black", 6)
    c.disk("G.G.S. upper drum", (0.0, .500, .680 + lift), .035, .014, "black", 32, (0, 0, 1))
    c.disk("G.G.S. collimator rim", (0.0, .498, .689 + lift), .028, .008, "steel", 28, (0, 0, 1))
    c.disk("G.G.S. collimator lens", (0.0, .498, .693 + lift), .022, .004, "glass", 24, (0, 0, 1))
    c.disk("G.G.S. dimmer knob", (.040, .502, .650 + lift), .009, .010, "brass", 14, (1, 0, 0))
    c.tube("Sight power lead", [
        (.036, .512, .646 + lift), (.050, .530, .646 + .5 * lift), (.060, .552, .646), (.068, .576, .644),
    ], .0030, "rubber", 2)

    # Tall G.G.S. Mk IID combiner glass: flared sides (98 -> 104 mm) under a gently arched,
    # radiused crown, leaning 33.7 deg forward like the old pane. Its vertex mean (the gate's
    # reticle-glass centre) sits exactly on the eye line, x = 0; the bottom edge stands 5 mm
    # proud of the drum and collimator so the glass never cuts the sight head.
    lean_s, lean_c = .5547, .8321  # sin/cos of the forward lean (dy/dz = 0.667)
    outline = arched_combiner(.049, .052, .086, .012)
    mean_s = sum(sv for _, sv in outline) / len(outline)
    z0 = eye_z - mean_s * lean_c
    y0 = .486 + (z0 - eye_z) * (lean_s / lean_c)

    def on_glass(u: float, sv: float, w: float = 0.0):
        return (u, y0 + sv * lean_s - w * lean_c, z0 + sv * lean_c + w * lean_s)

    refl_pts = [on_glass(u, sv) for u, sv in outline]
    s_lo, s_hi = min(sv for _, sv in outline), max(sv for _, sv in outline)
    refl = c.card("ReflectorPane", refl_pts, [tuple(range(len(refl_pts)))], "glass", facing="any", kind="pane")
    set_card_uvs(refl, lambda vi: ((outline[vi][0] + .052) / .104, (outline[vi][1] - s_lo) / (s_hi - s_lo)))
    c.live.append(refl)
    # Bevelled 4 mm glass edge round the sides and crown (the foot is hidden in the head)
    rim = list(range(len(outline) // 2 - 1, len(outline))) + [0]  # bottom-right corner .. bottom-left
    edge_v = [on_glass(*outline[i]) for i in rim] + [on_glass(*outline[i], w=-.0040) for i in rim]
    n_rim = len(rim)
    c.mesh("Reflector glass edge", edge_v,
           [(k, k + 1, n_rim + k + 1, n_rim + k) for k in range(n_rim - 1)], "refl_edge", smooth=False)

    # Slim dark side prongs gripping only the lower third of each glass edge, each on a
    # bent arm back into the knurled range ring
    g_bl, g_br, g_tl = on_glass(-.049, 0.0), on_glass(.049, 0.0), on_glass(-.049, .086)
    for s in (-1, 1):
        prong_v, prong_f = corner_ear(g_bl, g_br, g_tl, s, .0040, overlap=.0025, outboard=.0045,
                                      top_in=.029, top_out=.033, below=.010, front=.0020, back=.0020)
        # matte crinkle-black enamel like the sight casting (glossy bakelite flared white
        # under the cockpit sky-bounce light on these pilot-facing faces)
        c.bevel(c.mesh("G.G.S. glass prong", prong_v, prong_f, "enamel"), .0008)
        foot = [sum(prong_v[k][i] for k in (0, 1, 4, 5)) / 4 for i in range(3)]
        c.strip("G.G.S. prong arm", (foot[0], foot[1] + .001, foot[2] + .001), (s * .036, .4835, .668 + lift),
                .005, .006, "enamel")
        out_c = [sum(prong_v[k][i] for k in (4, 5, 6, 7)) / 4 for i in range(3)]
        c.disk("G.G.S. clamp screw", (out_c[0] + s * .001, out_c[1], out_c[2]), .0022, .002, "steel", 10, (1, 0, 0))


# ---------------------------------------------------------------------------
# Port & Starboard Sidewall Consoles, Drop-Down Door + Red Crowbar,
# TR.1143 VHF Radio, H-Gate Gear Lever, Oxygen Economiser & Electrical Panel
# ---------------------------------------------------------------------------


def build_sidewalls(c: SpitfireMk14ShowcaseCockpit, hull: dict) -> None:
    wall_x = hull["wall_x"]

    # ==================== PORT WALL (-X) ====================

    # 1. Griffon 65 Throttle / Propeller-Pitch / Cut-out Quadrant (Y=0.285, Z=0.335)
    # Tucked >=8 mm inside Rolled side skin so zero bracket ever pokes out in 04-canopy-sill!
    qw = wall_x(.285, .335)
    c.box("Throttle quadrant mount", (-(qw - .022), .285, .312), (.030, .196, .052), "frame", .004)
    for idx, dx in enumerate((.032, .054, .076)):
        qx = -(qw - dx)
        qy, qz = .285, .330
        outline = [
            (qy + .094 * math.cos(a), qz + .082 * math.sin(a))
            for a in (math.pi * i / 32 for i in range(33))
        ] + [(qy - .094, qz - .026), (qy + .094, qz - .026)]
        obj = c.mesh("Throttle quadrant cheek", [(qx, yy, zz) for yy, zz in outline],
                     [tuple(range(len(outline)))], "black" if idx == 1 else "frame")
        mod = obj.modifiers.new("Plate thickness", "SOLIDIFY")
        mod.thickness = .0042
        y_tip = .336 - idx * .034
        z_tip = .458 - idx * .014
        c.rod("Engine control lever", (qx, qy, qz), (qx, y_tip, z_tip - .010), .0055, "steel", 16)
        c.rod("Engine control collar", (qx, y_tip, z_tip - .014), (qx, y_tip, z_tip - .007), .0075, "alloy", 14)
        if idx == 0:
            # Contoured black Bakelite Griffon throttle twist-grip (Gyro Mk IIE range twist!)
            c.knob_sculpted("Throttle twist grip", qx + .012, y_tip, z_tip, .022, .016, .012, "black")
            c.disk("Gyro range collar", (qx + .028, y_tip, z_tip), .010, .006, "brass", 14, (1, 0, 0))
        elif idx == 1:
            # Turned dark-Bakelite / alloy propeller speed knob
            c.knob_sculpted("Propeller pitch knob", qx + .004, y_tip, z_tip, .011, .014, .011, "black")
        else:
            # Slim phenolic-brown idle cut-off / mixture lever knob
            c.knob_sculpted("Mixture cutoff knob", qx, y_tip, z_tip, .0095, .014, .0095, "seat")

    c.placard_side("Power", -(qw - .080), .285, .362, .112, .028, normal_x=1.0)
    c.rod("Quadrant friction spindle", (-(qw - .018), .285, .314), (-(qw - .104), .285, .314), .0075, "steel", 18)
    c.disk("Quadrant friction wheel", (-(qw - .096), .285, .314), .020, .018, "black", 28, (1, 0, 0))

    # 2. Deeply Scalloped Bakelite Elevator Trim Wheel & Rudder Bias Knob (Y=0.085 & -0.068)
    for ty, tz, rad, thick, n_flutes in (
        (.085, .262, .064, .022, 16),
        (-.068, .220, .034, .018, 10),
    ):
        tw = wall_x(ty, tz)
        tx = -(tw - .044)
        c.rod("Trim wheel axle", (-(tw - .008), ty, tz), (tx + .014, ty, tz), .015, "frame", 16)
        n_ring = n_flutes * 4
        disc_rings = []
        for dx_w, r_s in ((-thick * .5, .94), (-thick * .35, 1.0), (thick * .35, 1.0), (thick * .5, .94)):
            ring_t = []
            for j in range(n_ring):
                a = math.tau * j / n_ring
                rr = rad * r_s * (1.0 + 0.085 * math.cos(a * n_flutes))
                ring_t.append((tx + dx_w, ty + rr * math.cos(a), tz + rr * math.sin(a)))
            disc_rings.append(ring_t)
        d_verts = [p for rg in disc_rings for p in rg]
        d_faces = [
            (i * n_ring + j, i * n_ring + (j + 1) % n_ring,
             (i + 1) * n_ring + (j + 1) % n_ring, (i + 1) * n_ring + j)
            for i in range(len(disc_rings) - 1) for j in range(n_ring)
        ] + [tuple(range(n_ring - 1, -1, -1)), tuple((len(disc_rings) - 1) * n_ring + j for j in range(n_ring))]
        c.mesh("Scalloped trim wheel", d_verts, d_faces, "black", smooth=True)
        c.rod("Trim hub nut", (tx + thick * .45, ty, tz), (tx + thick * .65, ty, tz), .008, "alloy", 6)
        if n_flutes == 16:
            c.rod("Trim index boss", (tx + thick * .44, ty + .032, tz + .014),
                  (tx + thick * .56, ty + .032, tz + .014), .007, "steel", 14)
        else:
            c.box("Rudder trim index", (tx + thick * .52, ty, tz + .015), (.003, .0035, .016), "ink", .0006)
    c.placard_side("Trim", -(wall_x(.085, .348) - .014), .085, .348, .102, .026, normal_x=1.0)
    c.placard_side("RudderTrim", -(wall_x(-.068, .282) - .014), -.068, .282, .084, .024, normal_x=1.0)

    # 3. T.R. 1143 4-Button VHF Radio Controller Box (Port upper wall, clearly visible in 02-port-controls!)
    rw_p = wall_x(.085, .438)
    c.box("TR1143 radio box", (-(rw_p - .040), .085, .438), (.066, .126, .102), "enamel", .008, smooth=True)
    c.box("TR1143 radio face", (-(rw_p - .074), .085, .438), (.010, .112, .088), "black", .002)
    c.placard_side("Radio", -(rw_p - .081), .085, .464, .100, .024, normal_x=1.0)
    for i in range(5):
        by = .042 + i * .0215
        c.rod("Radio button collar", (-(rw_p - .076), by, .424), (-(rw_p - .088), by, .424), .0070, "alloy", 14)
        c.rod("Radio preset button", (-(rw_p - .088), by, .424), (-(rw_p - .096), by, .424), .0048,
              "red" if i == 4 else "black", 14)
    c.tube("TR1143 braided cable", [
        (-(rw_p - .046), .038, .390), (-(rw_p - .034), .025, .368), (-(wall_x(.015, .362) - .016), .015, .362),
    ], .0045, "rubber", 2)

    # 4. Iconic Drop-Down Port Entry Door with bright RED CROWBAR clipped inside!
    # Extended slightly forward so the red crowbar & door latch read prominently in 02-port-controls!
    dpw = wall_x(-.155, .515)
    c.box("Port access door pressing", (-(dpw - .016), -.155, .515), (.014, .348, .178), "paint", .005)
    for dz_rib in (.465, .560):
        c.box("Port door stiffener rib", (-(dpw - .024), -.155, dz_rib), (.010, .326, .013), "frame", .003)
    c.box("Door latch housing", (-(dpw - .022), -.155, .588), (.024, .162, .028), "frame", .004)
    c.rod("Door release handle", (-(dpw - .038), -.205, .590), (-(dpw - .040), -.095, .596), .0080, "alloy", 14)
    # Bright RED forged-steel emergency crowbar clipped inside the port entry door!
    c.tube("Emergency red crowbar", [
        (-(dpw - .032), -.304, .490), (-(dpw - .032), -.286, .512),
        (-(dpw - .032), -.238, .520), (-(dpw - .032), -.016, .521),
        (-(dpw - .036), .012, .538),
    ], .0082, "red", 3)
    c.box("Crowbar chisel tip", (-(dpw - .037), .018, .542), (.012, .022, .005), "red", .001,
          rotation=(math.radians(24), 0, 0))
    for cy_c in (-.242, -.045):
        c.box("Crowbar retaining clip", (-(dpw - .026), cy_c, .520), (.024, .022, .024), "alloy", .003)
    c.placard_side("Crowbar", -(dpw - .026), -.145, .490, .112, .024, normal_x=1.0)

    # Port lightening-hole structural bar & map case below trim wheels (tucked strictly inside skin!)
    pw_bar = wall_x(-.02, .165)
    c.box("Port lightening frame bar", (-(pw_bar - .018), -.02, .165), (.012, .42, .042), "paint", .003)
    for hy in (-.18, -.12, -.06, .00, .06, .12):
        c.rod("Lightening hole ring", (-(pw_bar - .022), hy, .165), (-(pw_bar - .026), hy, .165), .012, "rubber", 12)
    mpw = wall_x(-.230, .205)
    c.box("Port map case", (-(mpw - .032), -.230, .205), (.044, .148, .132), "paint", .006)
    c.box("Port map case lid", (-(mpw - .034), -.230, .272), (.048, .152, .012), "frame", .003)

    # ==================== STARBOARD WALL (+X) ====================

    # 1. Hydraulic Undercarriage H-Gate Selector Lever (Y=0.315, Z=0.312 -> zero dial obstruction!)
    gw = wall_x(.315, .312)
    c.box("Gear gate alloy bracket", (gw - .034, .315, .254), (.054, .084, .056), "alloy", .004)
    c.box("Gear H-gate housing", (gw - .046, .315, .312), (.068, .162, .104), "enamel", .010, smooth=True)
    # Recessed H-gate milled guide plate
    c.box("Gear H-gate plate", (gw - .082, .315, .312), (.008, .140, .082), "alloy", .002)
    c.box("Gear H-gate slot", (gw - .086, .315, .312), (.004, .108, .014), "black", .001)
    for sy_g in (.268, .362):
        c.box("Gear H-gate notch", (gw - .086, sy_g, .312), (.004, .014, .050), "black", .001)
    c.placard_side("GearGate", gw - .088, .315, .348, .104, .024, normal_x=-1.0)
    # Selector lever arm & turned phenolic-brown Bakelite teardrop handle (tucked clear of Coolant dial!)
    c.rod("Gear selector lever", (gw - .072, .326, .312), (gw - .100, .358, .372), .0065, "steel", 16)
    c.rod("Gear lever collar", (gw - .098, .356, .368), (gw - .102, .360, .376), .0088, "alloy", 14)
    c.knob_sculpted("Gear lever teardrop knob", gw - .106, .364, .385, .013, .013, .018, "seat")

    # Emergency CO2 undercarriage lowering lever below H-gate
    c.box("Emergency gear box", (gw - .028, .275, .178), (.040, .062, .048), "black", .004)
    c.rod("Emergency gear lever", (gw - .046, .275, .182), (gw - .074, .292, .222), .005, "steel", 12)
    c.knob_sculpted("Emergency gear knob", gw - .078, .296, .228, .010, .012, .010, "red")

    # Twin curved brass/copper hydraulic delivery pipes sweeping into forward footwell
    for dy_p in (-.024, .016):
        c.tube("Gear hydraulic copper line", [
            (gw - .042, .308 + dy_p, .260), (gw - .046, .365 + dy_p, .210),
            (gw - .036, .445 + dy_p, .182), (gw - .022, .530 + dy_p, .192),
            (gw - .016, .605, .215),
        ], .0046, "copper", 3)

    # 2. Oxygen Economiser / Regulator + Pressure Gauge + Valve + Corrugated Rubber Hose (Y=0.085, Z=0.335)
    ow = wall_x(.085, .335)
    c.box("Oxygen regulator body", (ow - .040, .085, .335), (.064, .122, .126), "blue", .009, smooth=True)
    c.placard_side("OxygenBox", ow - .074, .085, .378, .098, .024, normal_x=-1.0)
    c.disk("Oxygen regulator bezel", (ow - .072, .106, .322), .024, .010, "black", 24, (1, 0, 0))
    c.face_side("Oxygen regulator dial", (ow - .078, .106, .322), .021, "Oxygen", normal_x=-1.0)
    c.disk("Oxygen regulator knob", (ow - .074, .052, .320), .015, .014, "brass", 18, (1, 0, 0))
    c.tube("Oxygen brass feed line", [
        (ow - .040, .102, .385), (ow - .040, .165, .380),
        (ow - .036, .195, .240), (ow - .026, .145, .110),
    ], .0050, "brass", 3)
    # Thick corrugated black rubber oxygen breathing hose looping gracefully aft!
    c.tube("Oxygen corrugated hose", [
        (ow - .054, .080, .276), (ow - .068, .042, .225), (ow - .066, -.025, .206),
        (ow - .058, -.105, .228), (ow - .050, -.175, .290), (ow - .036, -.220, .355),
    ], .0115, "rubber", 4)

    # 3. Electrical Fuse & Switch Panel (Y=-0.120, Z=0.395)
    ew = wall_x(-.120, .395)
    c.box("Electrical switch box", (ew - .038, -.120, .395), (.062, .186, .136), "enamel", .008, smooth=True)
    c.box("Electrical switch face", (ew - .070, -.120, .395), (.008, .172, .122), "black", .002)
    c.placard_side("Electrical", ew - .076, -.120, .436, .128, .024, normal_x=-1.0)
    # Row of 5 toggle switches with alloy collars
    for i in range(5):
        sy = -.184 + i * .032
        c.disk("Switch collar", (ew - .075, sy, .396), .0065, .006, "alloy", 12, (1, 0, 0))
        c.rod("Switch toggle", (ew - .076, sy, .396), (ew - .090, sy, .404 if i % 2 == 0 else .388), .0024, "silver", 10)
    # Row of 5 cartridge fuses in brass clips along lower edge of electrical box
    for i in range(5):
        fy = -.184 + i * .032
        c.box("Fuse clip", (ew - .076, fy, .356), (.008, .010, .024), "brass", .001)
        c.rod("Cartridge fuse", (ew - .080, fy, .346), (ew - .080, fy, .366), .0036, "silver", 10)
    # Braided electrical loom exiting bottom of switch box into sidewall
    c.tube("Electrical switch loom", [
        (ew - .046, -.165, .328), (ew - .038, -.165, .285), (ew - .022, -.130, .240),
    ], .0052, "rubber", 2)

    # 4. Hydraulic Hand Pump (lower starboard), Canopy Locking Latch + Red Jettison Ball, & Signal Pistol Port
    pw = wall_x(.245, .145)
    c.box("Pump bracket", (pw - .034, .245, .145), (.060, .132, .058), "frame", .006)
    c.rod("Hand pump cylinder", (pw - .048, .185, .158), (pw - .048, .355, .174), .017, "steel", 24)
    c.tube("Hand pump lever", [
        (pw - .052, .204, .160), (pw - .082, .192, .212), (pw - .094, .138, .244), (pw - .092, .100, .240),
    ], .0078, "steel", 3)
    c.rod("Pump lever grip", (pw - .094, .090, .239), (pw - .093, .138, .245), .0115, "black", 18)

    # Starboard upper sill canopy lock & red emergency jettison ball (centered cleanly between frames at y=+0.29!)
    jw = wall_x(.290, .572)
    c.box("Canopy lock bracket", (jw - .020, .290, .572), (.028, .072, .024), "frame", .003)
    c.rod("Canopy jettison rod", (jw - .024, .280, .572), (jw - .050, .316, .560), .0042, "silver", 14)
    c.knob_sculpted("Canopy jettison ball", jw - .050, .316, .560, .0135, .0135, .0135, "red")
    c.placard_side("Jettison", wall_x(.290, .534) - .014, .290, .534, .092, .024, normal_x=-1.0)

    # Starboard signal pistol port & map pocket aft
    sw = wall_x(-.340, .435)
    c.rod("Signal pistol port collar", (sw - .036, -.340, .435), (sw - .008, -.340, .435), .032, "steel", 28)
    c.rod("Signal pistol port plug", (sw - .041, -.340, .435), (sw - .032, -.340, .435), .024, "black", 24)
    mw = wall_x(-.285, .235)
    c.box("Starboard map pocket", (mw - .024, -.285, .235), (.026, .226, .142), "paint", .008)
    c.box("Starboard map pocket rim", (mw - .034, -.285, .304), (.032, .234, .020), "frame", .005)


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="spitfire_mk14_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "spitfire_mk14_cockpit_atlas.png")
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
            for key in ("grey_green", "frame_green", "crinkle", "aluminum", "bakelite", "leather", "rubber")
        }

        c = SpitfireMk14ShowcaseCockpit(atlas_path, surface_maps)
        hull = build_tub(c, ext)
        build_canopy(c, ext, hull)
        build_panel_and_sight(c, ext, hull)
        build_sidewalls(c, hull)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_spitfire_mk14_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/spitfire-mk14/model/spitfire-mk14_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/spitfire-mk14/model/spitfire-mk14_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
