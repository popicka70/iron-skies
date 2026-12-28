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
    import bmesh
    from mathutils import Euler, Matrix, Vector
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
# 7x7 @ 292 px cells — calibrated 1:1 to SpitfireMk14Cockpit.cs live sweeps.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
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
    # SpitfireMk14Cockpit.cs: Linear(96 * fraction, 0, 96, -80, 80) on AP 1565TW #20 half-moon dial
    "Fuel": (
        "GALLONS FUEL", "IMP. GAL",
        (0, 20, 40, 60, 80, 96),
        (-80, -48, -16, 16, 48, 80),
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
    "Fuel": [(-80, -56, (206, 46, 36))],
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
    "Tailwheel": ("TAILWHEEL", "DOWN", .036 / .020, "tailwheel"),
    "OilPressure": ("OIL", "LBS", .022 / .052, "oil_strip"),
    "GgsSpan": ("He 177  ·  Ju 88  ·  Me 210", "Fw 190  ·  Me 109", .088 / .076, "ggs_span"),
    "Sight": ("G.G.S. MK IID", "ON   ·   OFF   ·   DIM", .064 / .036, "dark"),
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
    "Radio": ("T.R. 1143  V.H.F.", "A   B   C   D   OFF", .088 / .022, "dark"),
    "Crowbar": ("EMERGENCY CROWBAR", "RELEASE RETAINING CLIP", .112 / .024, "red"),
    "GearGate": ("CHASSIS", "UP   ·   DOWN", .074 / .022, "dark"),
    "OxygenBox": ("OXYGEN ECONOMISER", "HIGH ALTITUDE SUPPLY", .098 / .024, "blue"),
    "Electrical": ("FUSES & SWITCHES", "NAV · PITOT · IFF · INST", .128 / .024, "dark"),
    "Jettison": ("HOOD JETTISON", "PULL", .064 / .018, "red"),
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

        if name == "Fuel":
            # AP 1565TW #20 bottom-pivoted semicircular half-moon GALLONS FUEL dial (pivot at y=337)
            fc = (c, 337.0)

            def fpt(ang_deg: float, rad: float) -> tuple[float, float]:
                ar = math.radians(ang_deg)
                return fc[0] + rad * math.sin(ar), fc[1] - rad * math.cos(ar)

            draw.rounded_rectangle((36, 98, 476, 404), radius=14, fill=(16, 18, 16), outline=(58, 60, 54), width=4)
            draw.arc((fc[0] - 206, fc[1] - 206, fc[0] + 206, fc[1] + 206), start=-80 - 90, end=-56 - 90,
                     fill=(206, 46, 36), width=10)
            for j, (mk, ang) in enumerate(zip(marks, angles)):
                draw.line((fpt(ang, 206), fpt(ang, 176)), fill=ink, width=5)
                draw.text(fpt(ang, 144), str(mk), font=fonts[24], fill=ink, anchor="mm")
                if j + 1 < len(angles):
                    for k in range(1, divisions):
                        sub = ang + (angles[j + 1] - ang) * k / divisions
                        draw.line((fpt(sub, 206), fpt(sub, 190)), fill=muted, width=3)
            draw.text((c, 260), "GALLONS", font=fonts[22], fill=ink, anchor="mm")
            draw.text((c, 290), "FUEL", font=fonts[24], fill=muted, anchor="mm")
            draw.text((c, 376), AM_CODES["Fuel"], font=fonts[16], fill=(122, 120, 102), anchor="mm")
            paste_tile(idx, tile)
            continue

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

        if style == "oil_strip":
            # AP 1565TW #19 vertical edgewise OIL LBS drum strip gauge
            bg = (18, 20, 18)
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            sx, sy = w_px / 220.0, h_px / 512.0
            d.rounded_rectangle((10 * sx, 10 * sy, 210 * sx, 502 * sy), radius=int(12 * sx),
                                outline=(112, 114, 104), width=4)
            d.text((110 * sx, 44 * sy), "OIL", font=_fit_font("OIL", int(34 * sx), int(180 * sx)),
                   fill=(236, 230, 198), anchor="mm")
            # Yellow normal operating band & red low-pressure danger band
            d.rectangle((28 * sx, 135 * sy, 52 * sx, 285 * sy), fill=(214, 168, 44))
            d.rectangle((28 * sx, 345 * sy, 52 * sx, 435 * sy), fill=(198, 44, 36))
            for val, frac in ((150, 0.20), (100, 0.36), (50, 0.54), (20, 0.72), (0, 0.84)):
                yy = frac * 512 * sy
                d.line((28 * sx, yy, 92 * sx, yy), fill=(236, 230, 198), width=4)
                d.text((146 * sx, yy), str(val), font=_fit_font(str(val), int(30 * sx), int(90 * sx)),
                       fill=(236, 230, 198), anchor="mm")
            # Crisp pointer index at ~65 lb/sq in
            py_o = 232 * sy
            d.line((24 * sx, py_o, 186 * sx, py_o), fill=(236, 178, 54), width=6)
            d.text((110 * sx, 474 * sy), "LBS", font=_fit_font("LBS", int(30 * sx), int(170 * sx)),
                   fill=(190, 184, 156), anchor="mm")
            paste_tile(slot, letterbox_square(strip, bg))
            continue

        if style == "ggs_span":
            # Ferranti G.G.S. Mk IID pilot-facing semicircular wingspan dial
            bg = (22, 23, 21)
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            sx, sy = w_px / 512.0, h_px / 445.0
            d.rounded_rectangle((14, 14, w_px - 14, h_px - 14), radius=16, outline=(112, 110, 98), width=4)
            cx_g, cy_g, rg = w_px * 0.5, h_px * 0.62, min(w_px, h_px) * 0.42
            d.arc((cx_g - rg, cy_g - rg, cx_g + rg, cy_g + rg), 192, 348, fill=(232, 226, 194), width=4)
            spans = (("120", -74), ("90", -50), ("70", -26), ("50", 0), ("40", 28), ("30", 62))
            for txt, ang in spans:
                ar = math.radians(ang)
                x0, y0 = cx_g + rg * math.sin(ar), cy_g - rg * math.cos(ar)
                x1, y1 = cx_g + (rg - 18) * math.sin(ar), cy_g - (rg - 18) * math.cos(ar)
                d.line((x0, y0, x1, y1), fill=(236, 230, 198), width=4)
                xt, yt = cx_g + (rg - 36) * math.sin(ar), cy_g - (rg - 36) * math.cos(ar)
                d.text((xt, yt), txt, font=_fit_font(txt, int(22 * sx), int(58 * sx)), fill=(236, 230, 198), anchor="mm")
            d.text((cx_g - rg * 0.64, cy_g - rg * 0.14), "He177", font=_fit_font("He177", int(18 * sx), 78), fill=(196, 190, 160), anchor="mm")
            d.text((cx_g - rg * 0.28, cy_g - rg * 0.80), "Ju 88", font=_fit_font("Ju 88", int(18 * sx), 78), fill=(196, 190, 160), anchor="mm")
            d.text((cx_g + rg * 0.24, cy_g - rg * 0.80), "Me210", font=_fit_font("Me210", int(18 * sx), 78), fill=(196, 190, 160), anchor="mm")
            d.text((cx_g + rg * 0.64, cy_g - rg * 0.22), "Fw190\nMe109", font=_fit_font("Me109", int(18 * sx), 84), fill=(232, 226, 194), anchor="mm")
            d.text((w_px * 0.5, h_px * 0.87), "SPAN  FEET  ·  G.G.S. MK IID",
                   font=_fit_font("SPAN  FEET", int(20 * sx), int(380 * sx)), fill=(168, 164, 140), anchor="mm")
            paste_tile(slot, letterbox_square(strip, bg))
            continue

        if style == "tailwheel":
            bg = (20, 22, 20)
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((10, 10, w_px - 10, h_px - 10), radius=14, outline=(128, 126, 112), width=4)
            d.text((w_px * 0.5, h_px * 0.34), "TAILWHEEL", font=_fit_font("TAILWHEEL", int(h_px * 0.28), w_px - 44),
                   fill=(228, 222, 192), anchor="mm")
            d.rounded_rectangle((w_px * 0.22, h_px * 0.56, w_px * 0.78, h_px * 0.86), radius=8,
                                fill=(34, 126, 56), outline=(194, 186, 152), width=3)
            d.text((w_px * 0.5, h_px * 0.71), "DOWN", font=_fit_font("DOWN", int(h_px * 0.24), w_px - 80),
                   fill=(232, 246, 228), anchor="mm")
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
        nx, ny = -dx, dy  # OpenGL: green points up, array rows run down
        inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        rgb = np.stack([(nx * inv * 0.5 + 0.5), (ny * inv * 0.5 + 0.5), (nz * inv * 0.5 + 0.5)], axis=-1)
        return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)

    # 1. RAF Interior Grey-Green (BS 381C 283) matte sage-grey aluminum skin / longerons
    gg_h = 0.42 * _tile_noise(112) + 0.36 * _tile_noise(48) + 0.22 * _tile_noise(20)
    gg_alb = np.zeros((n, n, 3), dtype=np.uint8)
    gg_alb[..., 0] = np.clip(94 + gg_h * 14, 70, 118)
    gg_alb[..., 1] = np.clip(102 + gg_h * 15, 76, 128)
    gg_alb[..., 2] = np.clip(76 + gg_h * 12, 56, 98)
    gg_nrm = _height_to_normal(gg_h, 1.45)
    gg_orm = np.zeros((n, n, 3), dtype=np.uint8)
    gg_orm[..., 0] = 255
    gg_orm[..., 1] = np.clip(198 + gg_h * 18, 174, 224)
    gg_orm[..., 2] = 6

    # 2. RAF Grey-Green Satin Structural Frame / Canopy Extrusions
    fr_h = 0.22 * _tile_noise(96) + 0.42 * _tile_noise(28) + 0.22 * _tile_noise(10)
    fr_alb = np.zeros((n, n, 3), dtype=np.uint8)
    fr_alb[..., 0] = np.clip(96 + fr_h * 22, 66, 126)
    fr_alb[..., 1] = np.clip(104 + fr_h * 22, 74, 136)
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

SILL_Z_BASE = 0.465
# FuselageCenter cut stations of the exterior (build_spitfire_mk14.py); hidden in cockpit view.
FUSELAGE_CUT_FRONT_Y = 1.15
FUSELAGE_CUT_REAR_Y = -0.85
HOOD_REAR_Y = -0.590
HOOD_BOW_Y = 0.540
WS_FOOT_Y = 0.900


def canopy_base_z(y: float) -> float:
    """Lower glazing sill Z matching build_spitfire_mk14.py."""
    if y <= HOOD_BOW_Y:
        return SILL_Z_BASE - 0.015
    f = max(0.0, min(1.0, (y - HOOD_BOW_Y) / (WS_FOOT_Y - HOOD_BOW_Y)))
    return (SILL_Z_BASE - 0.015) + 0.110 * (f ** 1.3)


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
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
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
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "enamel")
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
        from mathutils.bvhtree import BVHTree as _BVH
        combined_bvh = _BVH.FromPolygons(bvh_verts, bvh_tris, all_triangles=True)
        for ao_obj in ao_targets:
            bake_contact_ao(ao_obj, combined_bvh)
            self._bake_vertex_ao(ao_obj)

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

    def wall_x(y: float, z: float, inset: float = 0.014) -> float:
        """Exact curved elliptical inner wall half-width strictly inside FuselageCenter."""
        zc = max(-0.22, min(SILL_Z_BASE - 0.010, z))
        ox = fuselage_outer_x(y, zc, fuse_bvh)
        return max(0.06, ox - inset)

    def sill_x(y: float) -> float:
        """Half-width at the canopy sill, tucked inside BOTH fuselage and canopy glass."""
        zb = canopy_base_z(y)
        ox = fuselage_outer_x(y, min(zb - 0.010, SILL_Z_BASE + 0.08), fuse_bvh)
        if HOOD_REAR_Y <= y <= WS_FOOT_Y:
            cx = abs(snap_to_bvh((0.40, y, zb), canopy_bvh).x)
            return min(ox - 0.004, cx - 0.002)
        return ox - 0.004

    # 1. Continuous curved elliptical inner tub liner spanning Y in [-0.844, +1.142]
    # Uses MH434's curved elliptical flanks down to SILL_Z_BASE=0.465 (no flat ±0.355 fences!).
    ys_tub = [-0.844 + i * (1.142 - (-0.844)) / 48 for i in range(49)]
    tub_rings = []
    for y in ys_tub:
        zs = [-0.220, -0.165, -0.070, 0.045, 0.165, 0.285, 0.390, SILL_Z_BASE - 0.017]
        sb = [(0.0, y, -0.230)]
        for z in zs:
            ox = fuselage_outer_x(y, max(-0.22, min(SILL_Z_BASE - 0.005, z)), fuse_bvh)
            if y < -0.66 or (y > 0.86 and z < 0.44) or z < -0.05:
                wx = max(0.06, ox - 0.0010)
            else:
                wx = max(0.06, ox - 0.014)
            if z >= 0.380 and not (HOOD_REAR_Y <= y <= WS_FOOT_Y):
                top_c = fuselage_top_z(0.0, y, fuse_bvh)
                z_eff = min(z, (top_c - 0.005) if top_c is not None else 0.520)
                ox_e = fuselage_outer_x(y, max(-0.22, min(0.58, z_eff)), fuse_bvh)
                wx = max(0.06, ox_e - 0.006)
                sb.append((wx, y, z_eff))
                continue
            sb.append((wx, y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        tub_rings.append(port + sb)
    c.skin("Rolled side skin", tub_rings, "paint", thickness=0.0035, smooth=True, offset=-1.0)

    def lip_under(side: int, y: float) -> tuple[float, float]:
        """Seat for the slim sill bead just under the fuselage cockpit-opening lip."""
        for k in range(110):
            x = 0.305 + 0.001 * k
            hit, _, _, _ = fuse_bvh.ray_cast(Vector((side * (x + 0.0015), y, 1.2)), Vector((0.0, 0.0, -1.0)), 1.4)
            if hit is not None and abs(hit.z - SILL_Z_BASE) <= 0.030:
                return x + 0.0015, hit.z - 0.0022
        return fuselage_outer_x(y, SILL_Z_BASE - 0.004, fuse_bvh) - 0.002, SILL_Z_BASE - 0.004

    # Slim curved sill cap closing top of rolled tub to fuselage sill lip (no wide flat shelf)
    coam_ys = [HOOD_REAR_Y + i * (HOOD_BOW_Y - HOOD_REAR_Y) / 24 for i in range(25)]
    for s in (-1, 1):
        verts = []
        for cy in coam_ys:
            wx_in = wall_x(cy, SILL_Z_BASE - 0.017, inset=0.014) + 0.0005
            lx, lz = lip_under(s, cy)
            verts += [
                (s * wx_in, cy, SILL_Z_BASE - 0.015),
                (s * lx, cy, lz),
                (s * lx, cy, lz - 0.0020),
                (s * wx_in, cy, SILL_Z_BASE - 0.020),
            ]
        n_st = len(coam_ys)
        faces = [(4 * i + k, 4 * (i + 1) + k, 4 * (i + 1) + (k + 1) % 4, 4 * i + (k + 1) % 4)
                 for i in range(n_st - 1) for k in range(4)]
        faces += [(0, 1, 2, 3), tuple(4 * (n_st - 1) + k for k in (3, 2, 1, 0))]
        c.mesh("Cockpit sill coaming", verts, faces, "frame", smooth=True)

    def cut_inset(y: float, cut_y: float) -> float:
        return max(0.0003, 0.0038 * min(1.0, abs(cut_y - y) / 0.10))

    # 2. Forward closed nose cowl deck (Y in [+0.895, +1.152]) bridging windscreen foot to FuselageFront
    fwd_ys = [WS_FOOT_Y - 0.005 + i * (1.142 - (WS_FOOT_Y - 0.005)) / 8 for i in range(9)] + [FUSELAGE_CUT_FRONT_Y + 0.002]
    fwd_rings = []
    for y in fwd_ys:
        top0 = fuselage_top_z(0.0, y, fuse_bvh) or 0.620
        inset = cut_inset(y, FUSELAGE_CUT_FRONT_Y)
        row = []
        for k in range(13):
            u = -1.0 + 2.0 * k / 12.0
            sx = max(0.06, fuselage_outer_x(y, 0.45, fuse_bvh) - inset)
            x = u * sx
            tz = fuselage_top_z(x, y, fuse_bvh)
            z = (tz - inset) if tz is not None else (top0 - 0.004 - 0.14 * u * u)
            row.append((x, y, z))
        fwd_rings.append(row)
    c.skin("Forward cowl fairing deck", fwd_rings, "paint", thickness=0.0035, smooth=True, offset=-1.0)

    # 3. Aft cut-down spine upper turtledeck (Y in [-0.852, -0.586]) bridging hood rear to FuselageRear
    aft_ys = [FUSELAGE_CUT_REAR_Y - 0.002] + [-0.844 + i * (HOOD_REAR_Y + 0.004 - (-0.844)) / 10 for i in range(11)]
    aft_rings = []
    for y in aft_ys:
        top0 = fuselage_top_z(0.0, y, fuse_bvh) or 0.555
        closed_spine = top0 > 0.0
        inset = cut_inset(y, FUSELAGE_CUT_REAR_Y) if closed_spine else 0.0038
        row = []
        for k in range(13):
            u = -1.0 + 2.0 * k / 12.0
            sx = max(0.06, fuselage_outer_x(y, 0.42, fuse_bvh) - inset)
            x = u * sx
            tz = fuselage_top_z(x, y, fuse_bvh)
            z = (tz - inset) if tz is not None else (top0 - 0.004 - 0.10 * u * u)
            if not closed_spine:
                z = min(z, SILL_Z_BASE - 0.003)
            row.append((x, y, z))
        aft_rings.append(row)
    c.skin("Aft spine turtledeck", aft_rings, "paint", thickness=0.0035, smooth=True, offset=-1.0)

    # 3b. Closing bulkhead over the whole fuselage section at the FuselageRear cut.
    close_y = FUSELAGE_CUT_REAR_Y + 0.002
    close_c = Vector((0.0, close_y, 0.18))
    outline = []
    for k in range(360):
        d = Vector((math.cos(math.tau * k / 360), 0.0, math.sin(math.tau * k / 360)))
        hit, normal, _, _ = fuse_bvh.ray_cast(close_c, d, 2.0)
        if hit is None:
            raise RuntimeError(f"exterior fuselage open at y={close_y:.3f}, angle {k} deg")
        n = Vector(normal) if Vector(normal).dot(d) > 0.0 else -Vector(normal)
        p = hit - n * 0.0003
        outline.append((p.x, p.z))
    c.plate("Rear fuselage closing bulkhead", outline, close_y - 0.005, 0.010, "paint", .001)

    # 4. Forward footwell bulkhead (Y=+0.923) & aft cockpit closing bulkhead (Y=-0.835)
    fwd_bh = [
        (-wall_x(.923, -.205), -.205), (wall_x(.923, -.205), -.205),
        (wall_x(.923, .105), .105), (wall_x(.923, .325), .325),
        (wall_x(.923, .460), .460), (sill_x(.923), .565),
        (0.0, .590), (-sill_x(.923), .565),
        (-wall_x(.923, .460), .460), (-wall_x(.923, .325), .325),
        (-wall_x(.923, .105), .105),
    ]
    c.plate("Forward footwell bulkhead", fwd_bh, .923, .022, "paint", .004)
    aft_bh = [
        (-wall_x(-.825, -.205), -.205), (wall_x(-.825, -.205), -.205),
        (wall_x(-.825, .125), .125), (wall_x(-.825, .365), .365),
        (wall_x(-.825, .455), .455), (0.0, .545),
        (-wall_x(-.825, .455), .455), (-wall_x(-.825, .365), .365),
        (-wall_x(-.825, .125), .125),
    ]
    c.plate("Aft cockpit bulkhead", aft_bh, -.835, .018, "paint", .004)

    # 5. Open/plate raw-aluminum floor ribs & heel-boards (Spitfire Mk XIVe open-well floor, DY=+0.255, DZ=-0.075)
    for fy in (-.165, .015, .195, .375, .555, .735, .875):
        w_f = wall_x(fy, -.185) * 1.94
        c.box("Floor cross rib", (0.0, fy, -.201), (w_f, .024, .036), "alloy", .003)
    for s in (-1, 1):
        # Raw brushed-aluminum heel-boards with flanged edges & rubber anti-slip treads
        c.box("Raw aluminum footboard", (s * .174, .465, -.167), (.196, .840, .016), "alloy", .003)
        c.box("Footboard outer flange", (s * .268, .465, -.153), (.010, .820, .022), "alloy", .002)
        for i in range(9):
            c.box("Tread serration", (s * .174, .625 + i * .024, -.157), (.168, .010, .004), "rubber", .001)
        for i in range(14):
            c.rivet("Footboard rivet", (s * .254, .155 + i * .042, -.158), (0, 0, 1), .0028, "silver")
        c.placard_floor("FootRest", s * .174, .545, -.158, .088, .032)

        # Curved tubular longerons following the lowered sill & elliptical fuselage waist
        long_ys = [-0.40 + i * (0.85 - (-0.40)) / 14 for i in range(15)]
        c.tube("Upper sill longeron", [
            (s * (wall_x(yy, SILL_Z_BASE - .022) - 0.012), yy, SILL_Z_BASE - .022) for yy in long_ys
        ], .010, "frame", 3)
        c.tube("Mid tubular longeron", [
            (s * (wall_x(yy, 0.250) - 0.012), yy, 0.250) for yy in long_ys
        ], .0095, "frame", 3)
        c.tube("Lower tubular longeron", [
            (s * (wall_x(yy, 0.065) - 0.012), yy, 0.065) for yy in long_ys
        ], .0095, "frame", 3)

        # Pressed transverse side ribs curving cleanly around the Spitfire elliptical hull
        for ry in (-.28, -.06, .16, .38, .60, .79):
            def rib_sec(zz):
                wx = wall_x(ry, zz)
                return [
                    (s * (wx - d), ry + o, zz)
                    for d, o in ((.001, -.013), (.006, -.013), (.007, -.005), (.018, -.004),
                                 (.021, -.002), (.021, .005), (.016, .009), (.002, .010))
                ]
            zs_rib = [-.050 + k * (SILL_Z_BASE - .018 - (-.050)) / 19 for k in range(20)]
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
        for zz in (-.030, .165, .360):
            ys_s = [-.40 + i * 1.24 / 12 for i in range(13)]
            c.tube("Longitudinal stringer", [(s * (wall_x(yy, zz) - .008), yy, zz) for yy in ys_s], .0052, "frame", 2)
        for i in range(4):
            zz = .012 + i * .011
            c.tube("Clipped cable loom", [
                (s * (wall_x(-.35, zz) - .018), -.35, zz),
                (s * (wall_x(.38, zz) - .018), .38, zz),
                (s * (wall_x(.68, zz + .035) - .018), .68, zz + .035),
                (s * (wall_x(.84, zz + .095) - .018), .84, zz + .095),
            ], .0034, "rubber" if i % 2 else "brass", 2)
        for ly in (-.28, -.06, .16, .38, .60):
            z_loom = .036 + (.035 * max(0.0, (ly - .38) / .30))
            c.box("Loom saddle", (s * (wall_x(ly, z_loom) - .015), ly, z_loom), (.014, .016, .058), "steel", edge=0.0)

        # Animated Two-tier cast light-alloy Spitfire rudder pedals (RudderPedalLeft / RudderPedalRight)
        py_n = .790
        c.rod("Rudder linkage", (s * .178, .495, -.163), (s * .178, py_n + .022, -.117), .012, "steel", 16)
        pedal_parts = [
            c.box("Pedal lower tier", (s * .178, py_n, -.113), (.142, .022, .042), "alloy", .005, smooth=True),
            c.box("Pedal upper tier", (s * .178, py_n - .004, -.051), (.138, .020, .042), "alloy", .005, smooth=True),
            c.box("Rudder crossbar bracket", (s * .178, py_n + .024, -.117), (.064, .064, .036), "alloy", .003),
        ]
        for side_arm in (-0.056, 0.056):
            pedal_parts.append(
                c.rod("Pedal tier stanchion", (s * .178 + side_arm, py_n + .004, -.119),
                      (s * .178 + side_arm, py_n, -.031), .007, "alloy", 12)
            )
        for tz in (-.123, -.113, -.103, -.061, -.051, -.041):
            pedal_parts.append(
                c.box("Pedal grip ridge", (s * .178, py_n - .014, tz), (.126, .005, .0045), "alloy", .001)
            )
        stirrup_pts = [
            (s * .238, py_n - .016, -.117), (s * .236, py_n - .018, -.060), (s * .232, py_n - .020, -.013),
            (s * .206, py_n - .022, .005), (s * .178, py_n - .022, .007), (s * .150, py_n - .022, .005),
            (s * .124, py_n - .020, -.013), (s * .121, py_n - .018, -.060), (s * .119, py_n - .016, -.117),
        ]
        pedal_parts.append(c.tube("Pedal stirrup", stirrup_pts, .0075, "steel", 3))
        c.animated_specs.append((
            "RudderPedalRight" if s > 0 else "RudderPedalLeft",
            pedal_parts,
            (s * .178, py_n, -.085),
            None,
        ))

    c.box("Rudder crossbar mount", (0.0, .845, -.161), (.162, .048, .092), "frame", .005)
    c.rod("Rudder pedal crossbar", (-.254, .845, -.119), (.254, .845, -.119), .017, "steel", 24)

    # 6. Phenolic / Bakelite Brown Spitfire Bucket Seat, Black Leather Cushion, Armour & Sutton Harness
    c.box("Seat pan", (0.0, -.073, -.023), (.365, .348, .054), "seat", .022, smooth=True)
    c.box("Seat back", (0.0, -.231, .137), (.360, .038, .340), "seat", .015, (math.radians(9), 0, 0), smooth=True)
    c.box("Seat leather cushion", (0.0, -.071, .017), (.318, .276, .038), "leather", .016, smooth=True)
    # Tapered sloped seat armour & head pad tucked cleanly inside lowered bubble hood
    c.box("Seat armour bulkhead", (0.0, -.285, .282), (.348, .032, .480), "frame", .016)
    c.box("Head pad", (0.0, -.259, .545), (.168, .076, .094), "leather", .022, smooth=True)
    for s in (-1, 1):
        c.box("Seat bucket flange", (s * .182, -.065, .023), (.036, .322, .110), "seat", .015, smooth=True)
        c.tube("Seat height rail", [
            (s * .196, -.301, .375), (s * .196, -.287, .037), (s * .196, -.041, -.043),
        ], .012, "steel", 2)
        w = s * .096
        ctrl = [
            (w, -.271, .431), (w, -.237, .297), (w + s * .014, -.211, .153),
            (w + s * .028, -.125, .039), (w + s * .030, -.017, .037),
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
        c.box("Harness shoulder anchor", (w, -.273, .431), (.046, .024, .028), "steel", .003)
        for a, b in zip(ctrl, ctrl[1:]):
            for off in (-.017, .017):
                c.strip("Sutton folded seam",
                        (a[0] + off, a[1] + .001, a[2] + .001),
                        (b[0] + off, b[1] + .001, b[2] + .001), .0022, .0022, "leather")
        c.box("Sutton buckle", (w + s * .014, -.205, .153), (.046, .012, .028), "steel", .002)
        c.strip("Sutton lap strap", (s * .162, -.085, .031), (s * .032, .000, .039), .036, .005, "webbing")
    c.disk("Sutton quick release", (0.0, .003, .043), .024, .012, "alloy", 20, (0, 0, 1))
    c.disk("Sutton release pin", (0.0, .003, .051), .008, .006, "brass", 14, (0, 0, 1))

    # 7. Authentic Animated RAF Spade-Grip Control Column (`ControlColumn` -> `SpadeGrip`) + Pleated Boot
    n_rad, n_rings = 32, 17
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = -0.170 + 0.112 * t
        base_r = 0.066 * (1.0 - t) ** 0.72 + 0.026 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0080 * math.sin(t * math.pi * 7.0) * math.sin(t * math.pi)
        rr = max(0.025, base_r + pleat)
        boot_rings.append([(rr * math.cos(math.tau * j / n_rad), 0.521 + rr * math.sin(math.tau * j / n_rad), z)
                           for j in range(n_rad)])
    c.skin("Column boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)
    c.box("Column boot mounting flange", (0.0, .521, -.177), (.164, .150, .026), "frame", .004)

    col_pivot = (0.0, .521, -.147)
    spade_pivot = (0.0, .472, .179)
    column_parts = [
        c.rod("Control column", col_pivot, spade_pivot, .021, "alloy", 24),
        c.disk("Column roll hinge boss", (0.0, .467, .179), .018, .028, "steel", 20),
        c.disk("Column roll hinge bolt", (0.0, .451, .179), .007, .008, "alloy", 6),
    ]
    for sx in (-.018, .018):
        column_parts.append(
            c.tube("Column pneumatic hose", [
                (sx, .457, .183), (sx * 1.15, .451, .130),
                (sx * 1.25, .473, .045), (sx * 1.10, .501, -.045), (sx * 0.90, .515, -.103),
            ], .0052, "rubber", 3)
        )
        column_parts.append(
            c.rod("Column hose ferrule", (sx, .457, .171), (sx, .457, .187), .0072, "alloy", 12)
        )

    grip_y, grip_z = .459, .244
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
    spade_parts = [
        c.mesh("Spade grip casting", sp_verts, sp_faces, "black", smooth=True),
        c.disk("Spade grip hinge collar", (0.0, grip_y, .179), .016, .018, "black", 18),
        c.rod("Spade grip web", (0.0, grip_y, .178), (0.0, grip_y, .274), .011, "alloy", 18),
        c.box("Gun firing housing", (-.024, grip_y - .002, grip_z + .062), (.028, .034, .052),
              "alloy", .004, rotation=(0, math.radians(-16), 0), smooth=True),
        c.box("Gun firing safety slide", (-.024, grip_y - .017, grip_z + .062), (.016, .012, .022),
              "brass", .0015, rotation=(0, math.radians(-16), 0)),
        c.disk("Spade grip centre", (0.0, grip_y - .013, .265), .021, .016, "black", 28),
        c.disk("Grip button guard", (0.0, grip_y - .023, .265), .013, .010, "alloy", 22),
        # Dark Bakelite / brass firing button (not bright red)
        c.knob_sculpted("Grip fire button", 0.0, grip_y - .030, .265, .0085, .0065, .0085, "black"),
        c.rod("Brake hand lever", (-.047, grip_y - .022, .220), (.031, grip_y - .031, .241), .0058, "alloy", 16),
        c.rod("Brake lever pivot arm", (0.0, grip_y - .010, .225), (-.047, grip_y - .022, .220), .0045, "steel", 12),
    ]
    c.animated_specs.extend([
        ("ControlColumn", column_parts, col_pivot, None),
        ("SpadeGrip", spade_parts, spade_pivot, "ControlColumn"),
    ])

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
    c_fl = snap_to_bvh((-0.145, WS_FOOT_Y, 0.628), ws_bvh)
    c_fr = Vector((abs(c_fl.x), c_fl.y, c_fl.z))
    c_fl = Vector((-abs(c_fl.x), c_fl.y, c_fl.z))
    bow_ring = hood_rings[-1]
    c_tr = Vector(min(bow_ring, key=lambda p: abs(p[0] - 0.110)))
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

    # Thick laminated bottle-green bulletproof glass polished edges (`CockpitArmourEdge`),
    # omitting top edge i==2 so no flat straight glass plank cuts chord-wise under curved Hood slim alloy bow.
    inner_glass = [Vector(v) + pane_n * 0.020 for v in corners]
    g_center = sum(inner_glass, Vector((0, 0, 0))) / 4.0
    inner_chamfer = [p + (g_center - p).normalized() * 0.004 for p in inner_glass]
    c.mesh("Armour polished edges", [*corners, *inner_chamfer],
           [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in (0, 1, 3)], "armour_edge", smooth=False)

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
    ws_center = Vector((0.0, (WS_FOOT_Y + HOOD_BOW_Y) * 0.5, 0.745))
    # Omit redundant straight horizontal top bar (i == 2) that collided through curved Hood slim alloy bow
    # at y = HOOD_BOW_Y; cleanly tuck A-pillar tops (i == 1, 3) into the bow arch.
    for i in (0, 1, 3):
        a = Vector(corners[i])
        b = Vector(corners[(i + 1) % 4])
        if i == 1:
            b = b.lerp(a, 0.018)
        elif i == 3:
            a = a.lerp(b, 0.018)
        n_seg = 6
        pts_edge, pts_seal = [], []
        for k in range(n_seg + 1):
            t = k / n_seg
            p = a.lerp(b, t)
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

    # 4. Internal streamlined Spitfire rear-view mirror with live UV-mapped MirrorPane mounted directly to upper bow
    bow_crown_z = float(bow_ring[len(bow_ring) // 2][2])
    mir_y, mir_z = HOOD_BOW_Y + 0.002, c_tr.z - 0.042
    stem_bot = mir_z + 0.010
    stem_top = bow_crown_z - 0.006
    c.box("Mirror mounting stem", (0.0, HOOD_BOW_Y, 0.5 * (stem_bot + stem_top)),
          (.014, .012, max(0.020, stem_top - stem_bot)), "frame", .002)
    c.box("Mirror housing", (0.0, mir_y, mir_z), (.094, .022, .032), "frame", .008,
          rotation=(math.radians(-6), 0, 0), smooth=True)
    c.box("Mirror bezel rim", (0.0, mir_y - .0095, mir_z), (.078, .003, .023), "black", .001,
          rotation=(math.radians(-6), 0, 0))
    tilt_m = math.radians(-6.0)
    ct_m, st_m = math.cos(tilt_m), math.sin(tilt_m)
    hw_m, hh_m = .0375, .0102
    my_m = mir_y - .0135
    mir_corners = [
        (-hw_m, my_m + hh_m * st_m, mir_z - hh_m * ct_m),
        (hw_m, my_m + hh_m * st_m, mir_z - hh_m * ct_m),
        (hw_m, my_m - hh_m * st_m, mir_z + hh_m * ct_m),
        (-hw_m, my_m - hh_m * st_m, mir_z + hh_m * ct_m),
    ]
    mir_pane = create_card(c.group, "MirrorPane", mir_corners, [(0, 1, 2, 3)], c.mat["mirror"])
    mir_uv = mir_pane.data.uv_layers.new().data
    for vi_m, coord_m in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        mir_uv[vi_m].uv = coord_m
    c.live.append(mir_pane)

    # 5. Stepped U-channel clear-view Hood front & rear alloy bows (animated under CockpitHoodFrame)
    bow_prof = [
        (-0.0105, 0.0000), (0.0105, 0.0000),
        (0.0120, 0.0025), (0.0110, 0.0085),
        (0.0072, 0.0105), (0.0062, 0.0155),
        (0.0038, 0.0175), (-0.0038, 0.0175),
        (-0.0062, 0.0155), (-0.0072, 0.0105),
        (-0.0110, 0.0085), (-0.0120, 0.0025),
    ]
    seal_prof = [(-0.0020, 0.0000), (0.0020, 0.0000), (0.0020, 0.0030), (-0.0020, 0.0030)]
    hood_frame_parts: list[bpy.types.Object] = []
    for section in (hood_rings[0], hood_rings[-1]):
        sec_y = section[len(section) // 2][1]
        arch_ctr = Vector((0.0, sec_y, SILL_Z_BASE))
        hood_frame_parts.append(c.swept_section(
            "Hood slim alloy bow", section, bow_prof,
            lambda p, ctr=arch_ctr: (ctr - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
        ))
        seal_pts = [Vector(p) + (arch_ctr - Vector(p)).normalized() * 0.0055 + Vector((0, -0.004, 0)) for p in section]
        hood_frame_parts.append(c.swept_section("Hood seal", seal_pts, seal_prof,
                                lambda p, ctr=arch_ctr: (ctr - p).normalized(), "rubber", split_deg=35.0))
        for i in range(4, len(section) - 4, 6):
            p = Vector(section[i])
            in_n = (arch_ctr - p).normalized()
            hood_frame_parts.append(c.rivet("Hood bow rivet", tuple(p + in_n * 0.0176), tuple(in_n), .0025, "alloy"))

    # 6. Perspex side quarter-lights snapped directly to Canopy (ws_bvh) + slim flush sill lip + C-channel tracks
    quarter_prof = [
        (-0.0055, 0.000), (0.0055, 0.000),
        (0.0062, 0.0025), (0.0062, 0.0075),
        (0.0044, 0.0088), (-0.0044, 0.0088),
        (-0.0062, 0.0075), (-0.0062, 0.0025),
    ]
    track_prof = [
        (-0.009, 0.000), (0.009, 0.000),
        (0.009, 0.015), (0.005, 0.015),
        (0.005, 0.006), (-0.005, 0.006),
        (-0.005, 0.015), (-0.009, 0.015),
    ]
    quarters = []
    q_fronts: dict[int, list[tuple[float, float, float]]] = {}
    fuse_bvh = ext["fuselage_bvh"]
    foot_base_z = canopy_base_z(WS_FOOT_Y)
    for s in (-1, 1):
        top = c_tr if s > 0 else c_tl
        foot = c_fr if s > 0 else c_fl
        side_ring = bow_ring if s > 0 else bow_ring[::-1]
        end_pts = [Vector(p) for p in side_ring[:len(side_ring) // 2 + 1]]
        upper = min(range(len(end_pts)), key=lambda k: abs(end_pts[k].x - top.x))
        end_pts = end_pts[:upper + 1]
        start_pts = [
            snap_to_bvh((s * (0.215 - (0.215 - abs(foot.x)) * (i / max(1, len(end_pts) - 1))),
                         WS_FOOT_Y, foot_base_z + (foot.z - foot_base_z) * (i / max(1, len(end_pts) - 1))), ws_bvh)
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
        q_fronts[s] = list(ribs[0])

        # Slim flush quarter-light sill extrusion along cowling lip (NO floating front_edge hoop in mid-air!)
        sill_edge = [row[0] for row in ribs]
        sill_in_n = Vector((-s * 0.65, -0.10, -0.75)).normalized()
        c.swept_section(
            "Windscreen quarter extrusion", sill_edge, quarter_prof,
            lambda _p, n=sill_in_n: n,
            "frame", split_deg=30.0,
        )
        for ri in range(3, len(sill_edge) - 3, 5):
            ep = Vector(sill_edge[ri])
            c.rivet("Quarter frame rivet", tuple(ep + sill_in_n * 0.0090), tuple(sill_in_n), .0022, "alloy")

        # C-channel sliding hood guide track along the sill + animated runner shoes
        track_pts = [ring[0 if s > 0 else -1] for ring in hood_rings]
        c.swept_section(
            "Canopy slide track", track_pts, track_prof,
            lambda _p, sg=s: Vector((-sg, 0.0, 0.0)), "alloy", split_deg=28.0,
        )
        for ty in (-.38, .00, .38):
            tp = min(track_pts, key=lambda pt: abs(pt[1] - ty))
            hood_frame_parts.append(
                c.box("Hood runner shoe", (tp[0] - s * .009, tp[1], tp[2] + .004), (.012, .038, .012), "steel", .002)
            )

        # Watertight curved inner windscreen sill fairing closing quarter sill ALL THE WAY down
        # into Rolled side skin & Cockpit sill coaming (z = SILL_Z_BASE - 0.042, zero terrain slit!)
        base = [Vector(p) for p in sill_edge]
        z_seal_bot = SILL_Z_BASE - 0.042
        fairing_rows = []
        for f in (0.0, 0.25, 0.50, 0.75, 1.0):
            row_f = []
            for p in base:
                zf = (p.z - 0.002) * (1.0 - f) + z_seal_bot * f
                if f == 0.0:
                    xf = s * (abs(p.x) - 0.004)
                else:
                    ox_f = fuselage_outer_x(p.y, max(0.32, min(zf, 0.56)), fuse_bvh) - 0.014
                    xf = s * min(abs(p.x) - 0.004, ox_f) if zf > SILL_Z_BASE else s * ox_f
                row_f.append((xf, p.y, zf))
            fairing_rows.append(row_f)
        c.skin(
            "Windscreen sill fairing",
            fairing_rows if s > 0 else list(reversed(fairing_rows)),
            "paint", thickness=0.0045, smooth=True,
        )

    # Watertight matte-black sealing apron closing the ENTIRE front windscreen & quarter-pane foot
    # from port sill -> q_fronts[-1] -> c_fl -> c_fr -> q_fronts[+1] -> starboard sill into Glare shield deck!
    # The top row rides 5 mm aft and slightly above the front glass foot curve (still strictly inside
    # the aft-raked Canopy & FuselageCenter skin) so grazing rays along the curved quarter corner cannot
    # slip between Perspex quarter and the apron.
    full_front = (
        q_fronts[-1][:-1]
        + [tuple(c_fl.lerp(c_fr, k / 10.0)) for k in range(11)]
        + list(reversed(q_fronts[1]))[1:]
    )
    z_apron_bot = SILL_Z_BASE - 0.025
    apron_rows = []
    for f in (0.0, 0.45, 1.0):
        row_a = []
        for pt in full_front:
            if f == 0.0:
                py = pt[1] - 0.012
                # Curved quarter pane shoulder (x in 0.145..0.215) rises convexly above the linear
                # chord of q_fronts; lift top row by up to +18 mm along that shoulder (tucked aft
                # of the raked glass) so grazing rays cannot slip between Perspex quarter and apron.
                shoulder = max(0.0, min(1.0, (abs(pt[0]) - 0.140) / 0.035)) * max(0.0, min(1.0, (0.218 - abs(pt[0])) / 0.025))
                pz = pt[2] + 0.008 + 0.014 * shoulder
                ax = abs(pt[0])
                # Stay strictly inside exterior Canopy/FuselageCenter at (ax, py, pz)
                h_can, _, _, _ = ext["canopy_bvh"].ray_cast(Vector((0.0, py, pz)), Vector((1.0, 0.0, 0.0)), 0.50)
                if h_can is not None:
                    ax = min(ax, float(h_can.x) - 0.004)
                ox_a = fuselage_outer_x(py, max(0.35, min(pz, 0.56)), fuse_bvh) - 0.008
                if pz <= 0.565:
                    ax = min(ax, ox_a)
            else:
                py = pt[1] - 0.010 - 0.014 * f
                pz = (pt[2] + 0.006) * (1.0 - f) + z_apron_bot * f
                ax = max(0.0, abs(pt[0]) - 0.003)
                ox_a = fuselage_outer_x(py, max(0.35, min(pz, 0.56)), fuse_bvh) - 0.014
                ax = min(ax, ox_a)
            row_a.append((math.copysign(max(0.0, ax), pt[0]) if abs(pt[0]) > 1e-4 else 0.0, py, pz))
        apron_rows.append(row_a)
    c.skin("Windscreen base sealing apron", apron_rows, "enamel", thickness=0.005, smooth=True)

    c.animated_specs.append(("CockpitHoodFrame", hood_frame_parts, (0.0, 0.0, 0.0), None))
    c.live.append(join_cockpit_meshes("QuarterPanes", quarters, c.group))


# ---------------------------------------------------------------------------
# Instrument Bulkhead, Blind Flying 6-Pack, Griffon Sub-Panels & Gyro Mk IIE
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: SpitfireMk14ShowcaseCockpit, ext: dict, hull: dict) -> None:
    wall_x = hull["wall_x"]
    sill_x = hull["sill_x"]

    # 1. Main Instrument Bulkhead tilted 5.4 deg (k=0.095) upward toward pilot eye so
    # gauges read cleanly and panel_face_angle_deg (~19.4 deg) passes comfortably <= 25 deg!
    def panel_y(z: float, base: float = .835, ref_z: float = .340) -> float:
        return base + (z - ref_z) * .095

    def tilted_plate(name: str, xz, base_y: float, depth: float, mat_key: str, ref_z: float = .340):
        n = len(xz)
        verts = [(x, panel_y(z, base_y + off, ref_z), z) for off in (0.0, depth) for x, z in xz]
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        return c.bevel(c.mesh(name, verts, faces, mat_key), .0025)

    sx_low = wall_x(.835, .125) - .007
    sx_mid = wall_x(.835, .285) - .007
    sx_up = wall_x(.835, .405) - .007
    sx_sh = min(wall_x(.835, .465) - .008, sill_x(.845) - .012)
    sx_hd = min(.200, sill_x(.850) - .014)
    arch = [
        (-sx_low, .125), (sx_low, .125),
        (sx_mid, .285), (sx_up, .405),
        (sx_sh, .465), (sx_hd, .534),
        (.105, .560), (0.0, .568), (-.105, .560),
        (-sx_hd, .534), (-sx_sh, .465),
        (-sx_up, .405), (-sx_mid, .285),
    ]
    tilted_plate("Instrument bulkhead", arch, .835, .030, "enamel")
    # Preserve explicit pilot-facing (-Y) winding via create_card so recalc_face_normals cannot flip the lone planar face.
    create_card(c.group, "Instrument panel face",
                [(x, panel_y(z, .8340), z) for x, z in arch],
                [tuple(range(len(arch)))], c.mat["panel"])

    # Riveted RAF Interior Grey-Green upper brow arch & bolted steel gunsight crossbar
    bx_outer = min(sx_sh - .002, sill_x(.828) - .012)
    bx_inner = bx_outer - .022
    brow_outer = [
        (-bx_outer, .530), (-sx_hd * .98, .556), (-.105, .568), (0.0, .572),
        (.105, .568), (sx_hd * .98, .556), (bx_outer, .530),
    ]
    brow_inner = [
        (-bx_inner, .502), (-sx_hd * .90, .526), (-.096, .538), (0.0, .542),
        (.096, .538), (sx_hd * .90, .526), (bx_inner, .502),
    ]
    c.plate("Upper bulkhead green arch", brow_outer + list(reversed(brow_inner)), .826, .016, "paint", .002)
    for bx, bz in brow_outer[1:-1]:
        c.rivet("Upper arch rivet", (bx * .96, .824, bz - .012), (0, -1, 0), .0028, "silver")

    crossbar_pts = [
        (-min(.210, bx_inner), .820, .508), (-.140, .818, .526), (-.055, .816, .536),
        (.055, .816, .536), (.140, .818, .526), (min(.210, bx_inner), .820, .508),
    ]
    for a, b in zip(crossbar_pts, crossbar_pts[1:]):
        c.strip("Sight mounting crossbar", a, b, .018, .014, "black")
    for bx, bz in ((-.175, .518), (-.100, .532), (.100, .532), (.175, .518)):
        c.disk("Crossbar hex bolt", (bx, .810, bz), .0052, .006, "alloy", 6)

    # Curved black rubber windscreen demister hose along starboard brow
    c.tube("Windscreen demister hose", [
        (.060, .816, .556), (.125, .815, .548), (.185, .813, .528), (.235, .810, .500),
    ], .0090, "rubber", 3)
    c.rod("Demister hose clamp", (.198, .813, .522), (.210, .812, .516), .0110, "alloy", 14)

    # Padded black leather glare-shield crash pad & compact matte-black forward glare deck (Y=0.834..0.910)
    coaming_pts = [
        (-bx_outer, .832, .534), (-sx_hd, .832, .558), (-.105, .832, .570),
        (0.0, .832, .574), (.105, .832, .570), (sx_hd, .832, .558), (bx_outer, .832, .534),
    ]
    c.tube("Padded leather crash pad", coaming_pts, .013, "leather", 3)

    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    glare_ys = [0.834 + i * (0.904 - 0.834) / 6 for i in range(7)]
    glare_rings = []
    for k, gy in enumerate(glare_ys):
        t = k / 6.0
        sx = max(0.14, sill_x(gy) - 0.005)
        z_ctr = 0.574 + 0.048 * t
        z_edge = 0.532 + 0.020 * t
        row = []
        for j in range(13):
            u = -1.0 + 2.0 * j / 12.0
            x = u * sx
            z = z_edge + (z_ctr - z_edge) * math.cos(u * math.pi * 0.5)
            h_can, _, _, _ = canopy_bvh.ray_cast(Vector((x, gy, 0.35)), Vector((0.0, 0.0, 1.0)), 1.0)
            if h_can is not None:
                z = min(z, h_can.z - 0.008)
            tz = fuselage_top_z(x, gy, fuse_bvh)
            if tz is not None:
                z = min(z, tz - 0.006)
            row.append((x, gy, z))
        glare_rings.append(row)
    c.skin("Glare shield deck", glare_rings, "enamel", thickness=0.006, smooth=True, offset=-1.0)

    # Compact forward cowl apron under windscreen foot (Y=0.890..0.955), hugging under exterior skin
    apron_ys = [0.890 + i * (0.955 - 0.890) / 5 for i in range(6)]
    apron_rings = []
    for k, gy in enumerate(apron_ys):
        t = k / 5.0
        sx = max(0.14, sill_x(gy) - 0.008)
        z_ctr = 0.614 + 0.024 * t
        z_edge = SILL_Z_BASE - 0.008
        row = []
        for j in range(13):
            u = -1.0 + 2.0 * j / 12.0
            x = u * sx
            z = z_edge + (z_ctr - z_edge) * math.cos(u * math.pi * 0.5)
            tz = fuselage_top_z(x, gy, fuse_bvh)
            if tz is not None:
                z = min(z, tz - 0.0045)
            row.append((x, gy, z))
        apron_rings.append(row)
    c.skin("Windscreen cowl apron", apron_rings, "enamel", thickness=0.004, smooth=True, offset=-1.0)

    # 2. Iconic Shock-Mounted Arched-Crest Blind Flying 6-Pack (`SpitfireMk14Blind` on front face)
    # Standard RAF 12.25 x 8.5 in (312 x 216 mm) trapezoidal plate calibrated from FOF (2.048 px/mm).
    bf_outline = [
        (-.148, .206), (.148, .206), (.156, .402), (.115, .413), (.056, .420),
        (0.0, .422), (-.056, .420), (-.115, .413), (-.156, .402),
    ]
    tilted_plate("Blind flying shadow lip", [(x * .97, z) for x, z in bf_outline], .826, .012, "rubber", .314)
    tilted_plate("Blind flying panel", bf_outline, .812, .022, "enamel", .314)
    create_card(c.group, "Blind flying face",
                [(x, panel_y(z, .8110, .314), z) for x, z in bf_outline],
                [tuple(range(len(bf_outline)))], c.mat["blind"])
    for x, z in ((-.136, .220), (.136, .220), (-.142, .392), (.142, .392), (0.0, .410)):
        iy = panel_y(z, .808, .314)
        c.disk("Isolation mount", (x, iy, z), .0085, .009, "rubber", 16)
        c.screw((x, iy - .005, z), .0040)

    # 3. Full RAF AP 1565TW Griffon 65 Instrument Fit calibrated to FOF (2.048 px/mm) & Mk XVIII photo
    bakelite_brown_gauges = {"Boost", "Coolant", "OilTemp"}
    gauges = (
        ("Airspeed", -.101, .354, .038), ("Horizon", 0.0, .354, .039), ("Climb", .101, .354, .038),
        ("Altitude", -.101, .267, .038), ("Direction", 0.0, .267, .036), ("Turn", .101, .267, .038),
        ("Rpm", .220, .393, .038), ("Boost", .272, .323, .027),
        ("Coolant", .293, .255, .025), ("OilTemp", .232, .255, .025),
        ("Voltmeter", .122, .484, .020),
        ("Fuel", .188, .204, .023),
        ("ElevTrimGauge", -.180, .249, .022),
        ("Oxygen", -.192, .398, .022), ("Brakes", -.230, .213, .025),
    )
    for name, x, z, r in gauges:
        y = panel_y(z, .805, .314) if (abs(x) < .160 and z < .430) else panel_y(z, .828, .340)
        is_slim = name in bakelite_brown_gauges
        if name in {"Fuel", "Voltmeter"}:
            bw = .050 if name == "Fuel" else .044
            c.box(f"{name} square bezel", (x, y + .001, z), (bw, .005, bw), "black", .002)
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
        elif name == "Fuel":
            # Half-moon scale occupies upper semicircle; pivot NeedleFuel slightly low so arc reads -80..+80 deg
            c.needle("NeedleFuel", (x, needle_y, z - .007), .78 * r)
            c.disk("Needle boss", (x, boss_y, z - .007), .0038, .0030, "ink", 12)
        elif name in {"Airspeed", "Altitude", "Climb", "Turn", "Rpm", "Boost", "Coolant", "OilTemp", "ElevTrimGauge"}:
            n_key = "NeedleElevTrim" if name == "ElevTrimGauge" else "Needle" + name
            c.needle(n_key, (x, needle_y, z), .86 * r)
            c.disk("Needle boss", (x, boss_y, z), .0044, .0030, "ink", 12)
            if name == "Altitude":
                c.needle("NeedleAltitudeThousands", (x, y - .0095, z), .57 * r, .0030)
            if name == "Turn":
                ball = c.disk("SlipBall", (x, y - .0076, z - .36 * r), .0039, .0042, "buff", 16)
                c.live.append(ball)

    # Vertical edgewise Oil Pressure strip gauge (AP 1565TW starboard sub-panel, FOF x=+0.181, z=0.255)
    oy = panel_y(.255, .824, .340)
    c.box("OilPressure frame", (.181, oy + .001, .255), (.024, .008, .052), "black", .0015)
    c.placard_front("OilPressure", .181, oy - .0035, .255, .020, .047)

    # 4. Port & Starboard Sub-Panel Controls, Undercarriage Indicator (live lamps), Flaps, Magnetos & T.R. 1143
    # Vertical RAF Undercarriage Indicator Box (port sub-panel, FOF x=-0.188, z=0.306) + dimmer knob + live lamps
    cy_ind = panel_y(.306, .818, .340)
    c.box("Undercarriage indicator housing", (-.188, cy_ind, .306), (.040, .022, .056), "black", .0025)
    c.placard_front("ChassisIndicator", -.188, cy_ind - .0125, .306, .034, .050)
    c.live.append(c.disk("GearLampUp", (-.188, cy_ind - .0136, .318), .0044, .0015, "red", 14))
    c.live.append(c.disk("GearLampDown", (-.188, cy_ind - .0136, .294), .0044, .0015, "green_lamp", 14))
    c.box("Undercarriage shutter bar", (-.188, cy_ind - .0155, .306), (.034, .004, .004), "steel", .001)
    c.disk("Undercarriage dimmer", (-.188, cy_ind - .005, .344), .0095, .012, "black", 14)

    # Brushed-alloy Flap Selector Gate & animated FlapLever (port upper sub-panel, FOF x=-0.182, z=0.456)
    fy_flap = panel_y(.456, .828, .340)
    c.box("Flap selector plate", (-.182, fy_flap, .456), (.034, .010, .038), "alloy", .002)
    c.box("Flap selector slot", (-.182, fy_flap - .006, .456), (.010, .006, .026), "black", .001)
    flap_pivot = (-.182, fy_flap - .009, .456)
    flap_parts = [
        c.disk("Flap lever boss", flap_pivot, .0072, .011, "alloy", 14),
        c.rod("Flap lever", flap_pivot, (-.182, fy_flap - .028, .474), .0040, "alloy", 14),
        c.box("Flap paddle", (-.182, fy_flap - .030, .478), (.018, .006, .016), "alloy", .002),
    ]
    c.animated_specs.append(("FlapLever", flap_parts, flap_pivot, None))
    c.placard_front("Flaps", -.128, panel_y(.456, .830, .340), .456, .048, .016)

    # Guarded Dual Magneto Ignition Switches (far port, FOF x=-0.286, z=0.230)
    iy_mag = panel_y(.230, .816, .340)
    c.box("Magneto switch plate", (-.286, iy_mag, .230), (.034, .010, .040), "black", .002)
    for mx in (-.294, -.278):
        c.tube("Magneto guard", [
            (mx - .005, iy_mag - .002, .221), (mx - .005, iy_mag - .019, .221),
            (mx + .005, iy_mag - .019, .239), (mx + .005, iy_mag - .002, .239),
        ], .0015, "steel", 1)
        c.disk("Magneto switch", (mx, iy_mag - .007, .230), .0044, .008, "alloy", 12)
        c.rod("Magneto toggle", (mx, iy_mag - .010, .230), (mx, iy_mag - .021, .238), .0018, "silver", 10)
    c.placard_front("Ignition", -.286, panel_y(.262, .826, .340), .262, .044, .015)

    # Tailwheel lock / pressure placard outboard of Undercarriage Indicator / above Brakes
    c.placard_front("Tailwheel", -.236, panel_y(.268, .816, .340), .268, .042, .022)

    # Starboard Supercharger / Radiator test & Fuel Warning lamps + placards
    c.placard_front("Cooling", .208, panel_y(.336, .826, .340), .336, .044, .015)
    cy_cool = panel_y(.318, .820, .340)
    c.disk("Supercharger test button", (.196, cy_cool, .318), .0048, .010, "steel", 14)
    c.disk("Supercharger warning lamp", (.220, cy_cool, .318), .0048, .010, "red", 14)
    cy_fuel = panel_y(.196, .814, .340)
    c.disk("Fuel warning socket", (.254, cy_fuel, .196), .0072, .012, "black", 14)
    fuel_lamp = c.disk("FuelPressureWarningLamp", (.254, cy_fuel - .007, .196), .0048, .006, "red", 14)
    c.live.append(fuel_lamp)
    c.placard_front("FuelLamp", .254, panel_y(.174, .815, .340), .174, .046, .015)

    # Spitfire F Mk XIVe Griffon 65 Operating Limits plate (port top sub-panel, clear of blind-flying & flap gate)
    c.placard_front("Limits", -.128, panel_y(.494, .828, .340), .494, .064, .018)

    # Angled T.R. 1143 4-Button VHF Radio Controller Box on upper-port coaming corner
    rw_tr = wall_x(.752, .422)
    c.box("TR1143 wall bracket", (-(rw_tr - .022), .752, .422), (.040, .054, .036), "frame", .003)
    tr_rot = (math.radians(-16), 0.0, math.radians(-38))
    tr_ctr = Vector((-.248, .752, .422))
    c.box("TR1143 radio box", tuple(tr_ctr), (.068, .058, .078), "enamel", .006, tr_rot, smooth=True)
    tr_m = Euler(tr_rot, "XYZ").to_matrix()
    right_tr = (tr_m @ Vector((1, 0, 0))).normalized()
    up_tr = (tr_m @ Vector((0, 0, 1))).normalized()
    front_tr = (tr_m @ Vector((0, -1, 0))).normalized()
    for bi in range(5):
        bp = tr_ctr + tr_m @ Vector((-.022 + bi * .011, -.031, -.016))
        c.rod("Radio button collar", tuple(bp), tuple(bp + front_tr * .009), .0042, "alloy", 12)
        c.rod("Radio preset button", tuple(bp + front_tr * .009), tuple(bp + front_tr * .015), .0030,
              "red" if bi == 4 else "black", 12)
    rad_c = tr_ctr + tr_m @ Vector((0.0, -.031, .022))
    hr, vr = right_tr * .028, up_tr * .007
    c.badge("Radio placard", [tuple(rad_c - hr - vr), tuple(rad_c + hr - vr),
                              tuple(rad_c + hr + vr), tuple(rad_c - hr + vr)], key="Radio")

    # Floodlight dimmers & hooded Starter / Booster Coil buttons along bottom panel lip
    for x in (-.115, -.058):
        y_d = panel_y(.149, .826, .340)
        c.disk("Dimmer housing", (x, y_d, .149), .010, .014, "black", 16)
        c.disk("Dimmer knob", (x, y_d - .012, .149), .0080, .012, "black", 16)
        c.box("Dimmer pointer", (x, y_d - .019, .152), (.0024, .003, .011), "alloy", .0005)
    for x in (.060, .115):
        y_s = panel_y(.149, .826, .340)
        c.box("Starter cover base", (x, y_s, .149), (.026, .014, .028), "black", .002)
        c.disk("Pushbutton housing", (x, y_s - .009, .149), .0090, .010, "silver", 14)
        c.disk("Pushbutton", (x, y_s - .016, .149), .0062, .008, "black", 12)
        c.box("Starter safety flap", (x, y_s - .015, .163), (.022, .016, .004), "alloy", .001, (math.radians(-28), 0, 0))
    c.placard_front("Starting", .088, panel_y(.129, .828, .340), .129, .096, .017)

    # Dual hooded cockpit instrument floodlight lamps under upper green brow
    for s in (-1, 1):
        lx, lz = s * .172, .512
        c.box("Floodlight mount", (lx, .830, lz), (.018, .016, .018), "frame", .003)
        c.rod("Floodlight stem", (lx, .827, lz), (lx - s * .006, .800, lz - .004), .0042, "steel", 12)
        c.rod("Floodlight hood", (lx - s * .005, .806, lz + .002),
              (lx - s * .016, .786, lz - .012), .0095, "black", 16)
        c.disk("Floodlight dimmer cap", (lx - s * .004, .810, lz + .005), .0068, .006, "brass", 12)

    # Lower riveted RAF Interior Grey-Green structural bulkhead arch + Main Fuel Cock + Brass Ki-Gass Primer
    lower_outer = [(-wall_x(.832, -.045), -.045), (-wall_x(.832, .127), .127),
                   (wall_x(.832, .127), .127), (wall_x(.832, -.045), -.045)]
    lower_cut = [
        (.182, -.045), (.168, .010), (.132, .064), (.070, .098),
        (0.0, .108), (-.070, .098), (-.132, .064), (-.168, .010), (-.182, -.045),
    ]
    c.plate("Lower green structural arch", lower_outer + lower_cut, .830, .020, "paint", .003)
    for rx, rz in lower_cut[1:-1]:
        c.rivet("Lower arch rivet", (rx * 1.12, .828, rz + .008), (0, -1, 0), .0026, "silver")

    c.box("Fuel cock plate", (.106, .820, .060), (.034, .014, .060), "alloy", .002)
    c.placard_front("FuelCock", .106, .811, .060, .028, .054)
    c.rod("Fuel cock lever", (.106, .812, .054), (.106, .790, .074), .004, "steel", 12)
    c.knob_sculpted("Fuel cock knob", .106, .786, .077, .008, .008, .008, "seat")

    c.disk("Ki-Gass flange", (.192, .826, .082), .017, .008, "brass", 18)
    c.rod("Ki-Gass plunger stem", (.192, .826, .082), (.192, .796, .082), .0060, "brass", 14)
    c.disk("Ki-Gass knurled handle", (.192, .792, .082), .012, .014, "brass", 18)

    # 5. P.8 / P.11 Magnetic Compass below lower panel + brass deviation card holder
    cx, cy, cz = 0.0, .749, .101
    c.box("Compass bracket", (0.0, .803, .091), (.114, .096, .036), "frame", .004)
    c.rim("Compass case", cx, cy, cz, .046, mat_key="black", slim=False)
    c.live.append(c.face("CompassCard", (cx, cy - .0065, cz), .040, "Compass"))
    c.box("Compass lubber", (0.0, cy - .012, cz + .029), (.0022, .0022, .013), "ink", .0004)
    c.box("Deviation card frame", (-.126, .821, .080), (.050, .008, .034), "brass", .002)
    c.box("Deviation card face", (-.126, .816, .080), (.040, .003, .024), "webbing", .0008)

    # 6. Ferranti G.G.S. Mk IID Gyro Gunsight on Twin Cantilevered Tubular Bars
    # ReflectorPane centroid lies at (0.0, 0.650, eye_z=0.680), keeping 70+ mm aft of ArmourPane.
    eye_z = pilot_eye_blender(CARD_AUDIT_ID).z
    for sx in (-.036, .036):
        c.tube("G.G.S. mounting tube", [
            (sx, .816, .528), (sx, .792, .564), (sx, .742, .592), (sx, .690, .612),
        ], .0062, "black", 2)
        c.disk("Sight yoke hex bolt", (sx, .809, .530), .0050, .006, "alloy", 6)
    c.box("G.G.S. mounting bolster", (0.0, .786, .568), (.098, .044, .028), "leather", .008, smooth=True)
    c.box("G.G.S. rear cradle", (0.0, .696, .608), (.092, .034, .046), "enamel", .004)

    # Matte crinkle-black G.G.S. Mk IID optical block & collimator drum (zero flat-panel material on 3D slabs!)
    c.box("G.G.S. optical block", (0.0, .676, .602), (.114, .096, .088), "enamel", .005, smooth=True)
    c.box("G.G.S. upper shoulder", (0.0, .668, .642), (.082, .064, .016), "enamel", .004, smooth=True)
    # Pilot-facing G.G.S. wingspan dial (aspect ~1.15) + selector handle + brass desiccator window
    ggs_bezel = c.rim("G.G.S. span dial bezel", 0.0, .631, .594, .036, mat_key="enamel", slim=True)
    # Close the rear cup behind the card so 24-sample island proximity never misses the thin rim wall.
    bm_gb = bmesh.new()
    bm_gb.from_mesh(ggs_bezel.data)
    back_ring = [bm_gb.verts.new((.036 * .95 * math.cos(math.tau * i / 24), .632, .594 + .036 * .95 * math.sin(math.tau * i / 24))) for i in range(24)]
    back_ctr = bm_gb.verts.new((0.0, .632, .594))
    for i in range(24):
        bm_gb.faces.new((back_ctr, back_ring[i], back_ring[(i + 1) % 24]))
    bmesh.ops.recalc_face_normals(bm_gb, faces=bm_gb.faces)
    bm_gb.to_mesh(ggs_bezel.data)
    bm_gb.free()
    ggs_bezel.data.update()
    c.badge("G.G.S. span dial", [
        (-.033, .627, .5655), (.033, .627, .5655), (.033, .627, .6225), (-.033, .627, .6225),
    ], key="GgsSpan")
    c.rod("G.G.S. span selector", (0.0, .626, .578), (.014, .618, .604), .0035, "black", 12)
    c.knob_sculpted("G.G.S. span lever tip", .016, .616, .608, .006, .006, .008, "seat")
    c.disk("G.G.S. desiccator bezel", (.044, .628, .637), .0085, .006, "brass", 18)
    c.disk("G.G.S. desiccator glass", (.044, .624, .637), .006, .003, "blue", 16)
    c.disk("G.G.S. adjuster knob", (-.060, .668, .610), .010, .009, "brass", 16, (1, 0, 0))

    # Top collimator drum & lens just beneath glass foot
    col_y, col_z = .658, .648 + (eye_z - .680)
    c.disk("G.G.S. collimator drum", (0.0, col_y, col_z), .031, .016, "enamel", 28, (0, 0, 1))
    c.disk("G.G.S. collimator rim", (0.0, col_y, col_z + .008), .027, .006, "steel", 28, (0, 0, 1))
    c.disk("G.G.S. collimator lens", (0.0, col_y, col_z + .011), .021, .003, "glass", 24, (0, 0, 1))

    # Starboard G.G.S. Mk IID dimmer / switch box + eye-facing Sight placard
    sw_ctr = Vector((.092, .688, .586))
    c.strip("G.G.S. switch bracket", (.052, .690, .592), tuple(sw_ctr), .012, .012, "enamel")
    c.box("G.G.S. switch box", tuple(sw_ctr), (.052, .036, .050), "enamel", .003)
    c.disk("G.G.S. rheostat knob", (.092, .668, .572), .0095, .010, "brass", 16)
    c.disk("G.G.S. switch collar", (.102, .668, .596), .0045, .006, "alloy", 12)
    c.rod("G.G.S. switch toggle", (.102, .666, .596), (.102, .654, .602), .0018, "silver", 10)
    c.placard_front("Sight", .092, .668, .616, .048, .027)
    c.tube("Sight power lead", [
        (.048, .698, .588), (.072, .742, .574), (.092, .785, .560), (.105, .820, .548),
    ], .0030, "rubber", 2)

    # Tall G.G.S. Mk IID combiner glass leaning 33.7 deg forward, vertex centroid at (0.0, 0.650, eye_z)
    lean_s, lean_c = .5547, .8321
    outline = arched_combiner(.048, .051, .084, .012)
    mean_s = sum(sv for _, sv in outline) / len(outline)
    z0 = eye_z - mean_s * lean_c
    y0 = .650 - mean_s * lean_s

    def on_glass(u: float, sv: float, w: float = 0.0):
        return (u, y0 + sv * lean_s - w * lean_c, z0 + sv * lean_c + w * lean_s)

    refl_pts = [on_glass(u, sv) for u, sv in outline]
    s_lo, s_hi = min(sv for _, sv in outline), max(sv for _, sv in outline)
    refl = c.card("ReflectorPane", refl_pts, [tuple(range(len(refl_pts)))], "glass", facing="any", kind="pane")
    set_card_uvs(refl, lambda vi: ((outline[vi][0] + .051) / .102, (outline[vi][1] - s_lo) / (s_hi - s_lo)))
    c.live.append(refl)
    rim = list(range(len(outline) // 2 - 1, len(outline))) + [0]
    edge_v = [on_glass(*outline[i]) for i in rim] + [on_glass(*outline[i], w=-.0040) for i in rim]
    n_rim = len(rim)
    c.mesh("Reflector glass edge", edge_v,
           [(k, k + 1, n_rim + k + 1, n_rim + k) for k in range(n_rim - 1)], "refl_edge", smooth=False)

    g_bl, g_br, g_tl = on_glass(-.048, 0.0), on_glass(.048, 0.0), on_glass(-.048, .084)
    for s in (-1, 1):
        prong_v, prong_f = corner_ear(g_bl, g_br, g_tl, s, .0040, overlap=.0025, outboard=.0045,
                                      top_in=.028, top_out=.032, below=.010, front=.0020, back=.0020)
        c.bevel(c.mesh("G.G.S. glass prong", prong_v, prong_f, "enamel"), .0008)
        foot = [sum(prong_v[k][i] for k in (0, 1, 4, 5)) / 4 for i in range(3)]
        c.strip("G.G.S. prong arm", (foot[0], foot[1] + .001, foot[2] + .001), (s * .034, .654, col_z - .002),
                .005, .006, "enamel")
        out_c = [sum(prong_v[k][i] for k in (4, 5, 6, 7)) / 4 for i in range(3)]
        c.disk("G.G.S. clamp screw", (out_c[0] + s * .001, out_c[1], out_c[2]), .0022, .002, "steel", 10, (1, 0, 0))


# ---------------------------------------------------------------------------
# Port & Starboard Sidewall Consoles, Drop-Down Door + Red Crowbar,
# Circular CHASSIS Drum, Oxygen Economiser & Electrical Panel
# ---------------------------------------------------------------------------


def build_sidewalls(c: SpitfireMk14ShowcaseCockpit, hull: dict) -> None:
    wall_x = hull["wall_x"]

    # ==================== PORT WALL (-X) ====================

    # 1. Griffon 65 Animated Throttle / Propeller-Pitch / Cut-out Quadrant (Y=0.540, Z=0.255)
    qy, qz = .540, .255
    qw = wall_x(qy, qz)
    c.box("Throttle quadrant mount", (-(qw - .022), qy, qz - .020), (.030, .196, .052), "frame", .004)
    lever_specs = (
        ("ThrottleLever", .032, .128),
        ("PropLever", .054, .118),
        ("MixtureLever", .076, .110),
    )
    for idx, (l_name, dx, arm_len) in enumerate(lever_specs):
        qx = -(qw - dx)
        outline = [
            (qy + .094 * math.cos(a), qz + .082 * math.sin(a))
            for a in (math.pi * i / 32 for i in range(33))
        ] + [(qy - .094, qz - .026), (qy + .094, qz - .026)]
        obj = c.mesh("Throttle quadrant cheek", [(qx, yy, zz) for yy, zz in outline],
                     [tuple(range(len(outline)))], "black" if idx == 1 else "frame")
        mod = obj.modifiers.new("Plate thickness", "SOLIDIFY")
        mod.thickness = .0042
        z_tip = qz + arm_len
        l_parts = [
            c.rod("Engine control lever", (qx, qy, qz), (qx, qy, z_tip - .010), .0055, "steel", 16),
            c.rod("Engine control collar", (qx, qy, z_tip - .014), (qx, qy, z_tip - .007), .0075, "alloy", 14),
        ]
        if idx == 0:
            l_parts.append(c.knob_sculpted("Throttle twist grip", qx + .012, qy, z_tip, .022, .016, .012, "black"))
            l_parts.append(c.disk("Gyro range collar", (qx + .028, qy, z_tip), .010, .006, "brass", 14, (1, 0, 0)))
        elif idx == 1:
            l_parts.append(c.knob_sculpted("Propeller pitch knob", qx + .004, qy, z_tip, .011, .014, .011, "black"))
        else:
            l_parts.append(c.knob_sculpted("Mixture cutoff knob", qx, qy, z_tip, .0095, .014, .0095, "seat"))
        c.animated_specs.append((l_name, l_parts, (qx, qy, qz), None))

    c.placard_side("Power", -(qw - .080), qy, qz + .032, .112, .028, normal_x=1.0)
    c.rod("Quadrant friction spindle", (-(qw - .018), qy, qz - .018), (-(qw - .104), qy, qz - .018), .0075, "steel", 18)
    c.disk("Quadrant friction wheel", (-(qw - .096), qy, qz - .018), .020, .018, "black", 28, (1, 0, 0))

    # 2. Animated Scalloped Bakelite Elevator & Rudder Trim Wheels (Y=0.340 & Y=0.187)
    for w_name, ty, tz, rad, thick, n_flutes in (
        ("ElevatorTrimWheel", .340, .187, .064, .022, 16),
        ("RudderTrimWheel", .187, .145, .034, .018, 10),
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
        w_parts = [
            c.mesh("Scalloped trim wheel", d_verts, d_faces, "black", smooth=True),
            c.rod("Trim hub nut", (tx + thick * .45, ty, tz), (tx + thick * .65, ty, tz), .008, "alloy", 6),
        ]
        if n_flutes == 16:
            w_parts.append(c.rod("Trim index boss", (tx + thick * .44, ty + .032, tz + .014),
                                 (tx + thick * .56, ty + .032, tz + .014), .007, "steel", 14))
        else:
            w_parts.append(c.box("Rudder trim index", (tx + thick * .52, ty, tz + .015),
                                 (.003, .0035, .016), "ink", .0006))
        c.animated_specs.append((w_name, w_parts, (tx, ty, tz), None))
    c.placard_side("Trim", -(wall_x(.340, .273) - .014), .340, .273, .102, .026, normal_x=1.0)
    c.placard_side("RudderTrim", -(wall_x(.187, .207) - .014), .187, .207, .084, .024, normal_x=1.0)

    # 3. Drop-Down Port Entry Door with bright RED CROWBAR clipped below SILL_Z_BASE (Y=0.100, Z=0.355..0.440)
    dpw = wall_x(.100, .365)
    c.box("Port access door pressing", (-(dpw - .014), .100, .365), (.014, .348, .165), "paint", .005)
    for dz_rib in (.320, .405):
        c.box("Port door stiffener rib", (-(dpw - .022), .100, dz_rib), (.010, .326, .013), "frame", .003)
    c.box("Door latch housing", (-(dpw - .020), .100, .428), (.022, .162, .026), "frame", .004)
    c.rod("Door release handle", (-(dpw - .036), .050, .430), (-(dpw - .038), .160, .436), .0075, "alloy", 14)
    c.tube("Emergency red crowbar", [
        (-(dpw - .030), -.049, .340), (-(dpw - .030), -.031, .362),
        (-(dpw - .030), .017, .370), (-(dpw - .030), .239, .371),
        (-(dpw - .034), .267, .388),
    ], .0080, "red", 3)
    c.box("Crowbar chisel tip", (-(dpw - .035), .273, .392), (.012, .022, .005), "red", .001,
          rotation=(math.radians(24), 0, 0))
    for cy_c in (.013, .210):
        c.box("Crowbar retaining clip", (-(dpw - .024), cy_c, .370), (.024, .022, .024), "alloy", .003)
    c.placard_side("Crowbar", -(dpw - .024), .110, .340, .112, .024, normal_x=1.0)

    # Port lightening-hole structural bar & map case below trim wheels (tucked strictly inside skin)
    pw_bar = wall_x(.235, .090)
    c.box("Port lightening frame bar", (-(pw_bar - .018), .235, .090), (.012, .42, .042), "paint", .003)
    for hy in (.075, .135, .195, .255, .315, .375):
        c.rod("Lightening hole ring", (-(pw_bar - .022), hy, .090), (-(pw_bar - .026), hy, .090), .012, "rubber", 12)
    mpw = wall_x(.025, .130)
    c.box("Port map case", (-(mpw - .032), .025, .130), (.044, .148, .132), "paint", .006)
    c.box("Port map case lid", (-(mpw - .034), .025, .197), (.048, .152, .012), "frame", .003)

    # ==================== STARBOARD WALL (+X) ====================

    # 1. Iconic Cylindrical "CHASSIS UP/DOWN" Drum & Animated ChassisSelector (Y=0.570, Z=0.245)
    cy_g, cz_g = .570, .245
    gw = wall_x(cy_g, cz_g)
    c.box("Gear drum alloy bracket", (gw - .032, cy_g, cz_g - .058), (.058, .072, .052), "alloy", .004)
    c.bevel(c.rod("Gear control drum", (gw - .016, cy_g, cz_g), (gw - .082, cy_g, cz_g), .052, "black", 36), .004)
    c.rod("Gear drum axle boss", (gw - .080, cy_g, cz_g), (gw - .094, cy_g, cz_g), .016, "alloy", 20)
    c.rod("Gear drum nut", (gw - .094, cy_g, cz_g), (gw - .101, cy_g, cz_g), .009, "steel", 6)
    c.placard_side("GearGate", gw - .085, cy_g, cz_g + .028, .074, .022, normal_x=-1.0)
    chassis_pivot = (gw - .055, cy_g, cz_g)
    chassis_parts = [
        c.rod("Gear selector lever", (gw - .044, cy_g, cz_g), (gw - .078, cy_g, cz_g + .084), .0065, "steel", 18),
        c.rod("Gear lever collar", (gw - .076, cy_g, cz_g + .079), (gw - .081, cy_g, cz_g + .089), .0088, "alloy", 14),
        c.knob_sculpted("Gear lever teardrop knob", gw - .086, cy_g, cz_g + .098, .013, .013, .018, "seat"),
    ]
    c.animated_specs.append(("ChassisSelector", chassis_parts, chassis_pivot, None))

    # Emergency CO2 undercarriage lowering lever below drum
    c.box("Emergency gear box", (gw - .028, .530, .105), (.040, .062, .048), "black", .004)
    c.rod("Emergency gear lever", (gw - .046, .530, .109), (gw - .074, .547, .149), .005, "steel", 12)
    c.knob_sculpted("Emergency gear knob", gw - .078, .551, .155, .010, .012, .010, "red")

    # Twin curved copper hydraulic lines sweeping into forward footwell
    for dy_p in (-.024, .016):
        c.tube("Gear hydraulic copper line", [
            (gw - .042, cy_g + dy_p, .188), (gw - .046, .625 + dy_p, .135),
            (gw - .036, .705 + dy_p, .108), (gw - .022, .785 + dy_p, .118),
            (gw - .016, .855, .140),
        ], .0046, "copper", 3)

    # 2. Oxygen Economiser / Regulator + Pressure Gauge + Valve + Corrugated Rubber Hose (Y=0.340, Z=0.260)
    ow = wall_x(.340, .260)
    c.box("Oxygen regulator body", (ow - .040, .340, .260), (.064, .122, .126), "blue", .009, smooth=True)
    c.placard_side("OxygenBox", ow - .074, .340, .303, .098, .024, normal_x=-1.0)
    c.disk("Oxygen regulator bezel", (ow - .072, .361, .247), .024, .010, "black", 24, (1, 0, 0))
    c.face_side("Oxygen regulator dial", (ow - .078, .361, .247), .021, "Oxygen", normal_x=-1.0)
    c.disk("Oxygen regulator knob", (ow - .074, .307, .245), .015, .014, "brass", 18, (1, 0, 0))
    c.tube("Oxygen brass feed line", [
        (ow - .040, .357, .310), (ow - .040, .420, .305),
        (ow - .036, .450, .165), (ow - .026, .400, .035),
    ], .0050, "brass", 3)
    c.tube("Oxygen corrugated hose", [
        (ow - .054, .335, .201), (ow - .068, .297, .150), (ow - .066, .230, .131),
        (ow - .058, .150, .153), (ow - .050, .080, .215), (ow - .036, .035, .280),
    ], .0115, "rubber", 4)

    # 3. Electrical Fuse & Switch Panel (Y=0.135, Z=0.320)
    ew = wall_x(.135, .320)
    c.box("Electrical switch box", (ew - .038, .135, .320), (.062, .186, .136), "enamel", .008, smooth=True)
    c.box("Electrical switch face", (ew - .070, .135, .320), (.008, .172, .122), "black", .002)
    c.placard_side("Electrical", ew - .076, .135, .361, .128, .024, normal_x=-1.0)
    for i in range(5):
        sy = .071 + i * .032
        c.disk("Switch collar", (ew - .075, sy, .321), .0065, .006, "alloy", 12, (1, 0, 0))
        c.rod("Switch toggle", (ew - .076, sy, .321), (ew - .090, sy, .329 if i % 2 == 0 else .313), .0024, "silver", 10)
    for i in range(5):
        fy = .071 + i * .032
        c.box("Fuse clip", (ew - .076, fy, .281), (.008, .010, .024), "brass", .001)
        c.rod("Cartridge fuse", (ew - .080, fy, .271), (ew - .080, fy, .291), .0036, "silver", 10)
    c.tube("Electrical switch loom", [
        (ew - .046, .090, .253), (ew - .038, .090, .210), (ew - .022, .125, .165),
    ], .0052, "rubber", 2)

    # 4. Hydraulic Hand Pump, Canopy Lock + Toned-Down Jettison Ball, & Signal Pistol Port
    pw = wall_x(.500, .070)
    c.box("Pump bracket", (pw - .034, .500, .070), (.060, .132, .058), "frame", .006)
    c.rod("Hand pump cylinder", (pw - .048, .440, .083), (pw - .048, .610, .099), .017, "steel", 24)
    c.tube("Hand pump lever", [
        (pw - .052, .459, .085), (pw - .082, .447, .137), (pw - .094, .393, .169), (pw - .092, .355, .165),
    ], .0078, "steel", 3)
    c.rod("Pump lever grip", (pw - .094, .345, .164), (pw - .093, .393, .170), .0115, "black", 18)

    # Starboard sill canopy lock & red emergency jettison ball (tucked cleanly below SILL_Z_BASE=0.465!)
    jw = wall_x(.420, .444)
    c.box("Canopy lock bracket", (jw - .020, .420, .444), (.026, .068, .022), "frame", .003)
    c.rod("Canopy jettison rod", (jw - .024, .410, .444), (jw - .046, .446, .434), .0040, "silver", 14)
    c.knob_sculpted("Canopy jettison ball", jw - .046, .446, .434, .0125, .0125, .0125, "red")
    c.placard_side("Jettison", wall_x(.420, .414) - .014, .420, .414, .064, .018, normal_x=-1.0)

    # Starboard signal pistol port & map pocket aft
    sw = wall_x(-.085, .360)
    c.rod("Signal pistol port collar", (sw - .036, -.085, .360), (sw - .008, -.085, .360), .032, "steel", 28)
    c.rod("Signal pistol port plug", (sw - .041, -.085, .360), (sw - .032, -.085, .360), .024, "black", 24)
    mw = wall_x(-.030, .160)
    c.box("Starboard map pocket", (mw - .024, -.030, .160), (.026, .226, .142), "paint", .008)
    c.box("Starboard map pocket rim", (mw - .034, -.030, .229), (.032, .234, .020), "frame", .005)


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
