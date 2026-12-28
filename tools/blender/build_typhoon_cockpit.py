"""Build the showcase Hawker Typhoon Mk Ib (MN526) cockpit GLB; see spec 0016.

Refitted directly to the Dec 9 photoreal `typhoon-1b_lod0.glb` exterior BVHs
(`Canopy`, `CanopyHoodGlass`, `FuselageFront`, `FuselageCenter`, `FuselageRear`)
so the teardrop sliding hood, flat laminated armoured windscreen, forward
coaming/cowl deck, Hawker tubular steel Warren-truss sidewalls, sill rails,
and aft head-armour bulkhead seal watertight with zero exterior skin penetration
and zero gaps leaking to the sky or ground while keeping every live node
required by `FighterCockpit.cs` (`Fit.Typhoon`) intact.

100% original procedural geometry, 512x512 PBR surface maps, and 2048x2048
British Air Ministry Napier Sabre IIA dial/stencil atlas (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
        --python-exit-code 1 --python tools/blender/build_typhoon_cockpit.py
"""

from __future__ import annotations

import argparse
import math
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
        image_material,
        join_cockpit_meshes,
        join_meshes,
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
# 2048x2048 British Air Ministry Hawker Typhoon Mk Ib (Sabre IIA) Dial & Stencil Atlas
# Calibrated 1:1 to FighterCockpit.cs Fit.Typhoon instrument sweeps.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "typhoon-1b"
ART_PX = 512

# (title, unit, marks, angles_cw_from_12, minor_divisions)
TYPHOON_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.Typhoon: RafSpeedMarks 40..480 MPH -> RafSpeedAngles -144..+150
    "Airspeed": (
        "AIR SPEED", "M.P.H.",
        (40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480),
        (-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150),
        4,
    ),
    "Horizon": ("", "", (), (), 1),
    # FighterCockpit.cs Fit.Typhoon: Linear(fpm, -3000, 3000, -135, 135)
    "Climb": (
        "RATE OF CLIMB", "1000 FT/MIN",
        ("3", "2", "1", "0", "1", "2", "3"),
        (-135, -90, -45, 0, 45, 90, 135),
        5,
    ),
    "Altitude": ("ALTITUDE", "100 FEET", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "1000 FT", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Direction": ("", "", (), (), 1),
    "Turn": ("TURN & SLIP", "L             R", (), (), 1),
    "Compass": (
        "", "",
        ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"),
        tuple(range(0, 360, 30)),
        3,
    ),
    # FighterCockpit.cs Fit.Typhoon: Linear(rpm, 0, 4000, -135, 135) (Sabre IIA!)
    "Rpm": (
        "ENGINE SPEED", "R.P.M. x100",
        (0, 5, 10, 15, 20, 25, 30, 35, 40),
        tuple(-135.0 + 270.0 * v / 40.0 for v in range(0, 41, 5)),
        5,
    ),
    # FighterCockpit.cs Fit.Typhoon: Linear(boostPsi, -4, 20, -135, 135)
    "Boost": (
        "BOOST", "LB / SQ IN",
        ("-4", "0", "+4", "+8", "+12", "+16", "+20"),
        tuple(range(-135, 136, 45)),
        4,
    ),
    # FighterCockpit.cs Fit.Typhoon: Linear(coolantC, 0, 150, -135, 135)
    "Coolant": (
        "RADIATOR TEMP", "°C",
        (0, 30, 60, 90, 120, 150),
        (-135, -81, -27, 27, 81, 135),
        3,
    ),
    # FighterCockpit.cs Fit.Typhoon: Linear(oilC, 0, 120, -135, 135)
    "OilTemp": (
        "OIL TEMP", "°C",
        (0, 20, 40, 60, 80, 100, 120),
        tuple(range(-135, 136, 45)),
        2,
    ),
    # FighterCockpit.cs Fit.Typhoon: Linear(fuelFrac, 0, 1, -135, 135)
    "Fuel": (
        "PETROL CONTENTS", "IMP GAL",
        (0, 10, 20, 30, 40),
        (-135, -67.5, 0, 67.5, 135),
        5,
    ),
    "Undercarriage": ("CHASSIS", "UP · · · · DOWN", (), (), 1),
    "AirPressure": (
        "BRAKE AIR", "LB / SQ IN",
        (0, 100, 200, 300, 400),
        (-135, -67.5, 0, 67.5, 135),
        4,
    ),
    "Clock": ("MK IIIC", "8 DAYS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "OxygenAlt": ("DELIVERY", "1000 FT", (0, 10, 20, 30, 40), (-135, -67.5, 0, 67.5, 135), 5),
    "OxygenSupply": ("OXYGEN", "LB / SQ IN", (0, 500, 1000, 1500, 2000), (-135, -67.5, 0, 67.5, 135), 4),
}

TYPHOON_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(122, 156, (198, 46, 36))],
    "Rpm": [(40, 74, (58, 152, 68)), (74, 115, (214, 166, 44)), (115, 135, (198, 46, 36))],
    "Boost": [(-90, -11, (58, 152, 68)), (-11, 34, (214, 166, 44)), (34, 135, (198, 46, 36))],
    "Coolant": [(-9, 63, (58, 152, 68)), (63, 95, (214, 166, 44)), (95, 135, (198, 46, 36))],
    "OilTemp": [(-45, 56, (58, 152, 68)), (56, 90, (214, 166, 44)), (90, 135, (198, 46, 36))],
    "Fuel": [(-135, -92, (198, 46, 36))],
    "AirPressure": [(-30, 65, (58, 152, 68))],
    "OxygenSupply": [(-135, -95, (198, 46, 36)), (-45, 135, (56, 138, 186))],
}

AM_CODES: dict[str, str] = {
    "Airspeed": "A.M. 6A/1262",
    "Altitude": "A.M. 6A/1537",
    "Climb": "A.M. 6A/942",
    "Turn": "A.M. 6A/675",
    "Rpm": "A.M. 6A/1401",
    "Boost": "A.M. 6A/1318",
    "Coolant": "A.M. 6A/1472",
    "OilTemp": "A.M. 6A/1480",
    "Fuel": "A.M. 6A/1504",
    "AirPressure": "A.M. 6A/835",
    "OxygenAlt": "A.M. 6D/491",
    "OxygenSupply": "A.M. 6D/492",
}

STATIC_POINTERS: dict[str, float] = {
    "AirPressure": 18.0,
    "OxygenAlt": -32.0,
    "OxygenSupply": 62.0,
}

# Clean British Air Ministry & Hawker placards: (line1, line2, aspect_w_over_h, style)
TYPHOON_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Flap": ("FLAPS", "UP · DN", .022 / .068, "flap_strip"),
    "OilPressure": ("OIL", "LBS", .022 / .056, "oil_strip"),
    "Sight": ("REFLECTOR SIGHT MK II", "DIMMER   ·   RANGE", 2.8, "dark"),
    "Gear": ("UNDERCARRIAGE", "LOCKED  DOWN", 3.6, "dark"),
    "Armament": ("4×20mm HISPANO / RP-3", "SAFE  ·  GUNS  ·  ROCKETS", 3.2, "dark"),
    "Power": ("THROTTLE   /   R.P.M.", "SLOW  ·  OPEN  ·  BOOST", 3.4, "dark"),
    "Hydraulic": ("HYDRAULICS", "U/C  ·  FLAPS  ·  RAD. FLAP", 3.4, "dark"),
    "Trim": ("TRIMMING TABS", "ELEVATOR   /   RUDDER", 3.4, "dark"),
    "Radio": ("T.R. 1143  V.H.F.", "A    B    C    D    OFF", 3.2, "dark"),
    "Electrical": ("COCKPIT SWITCHES", "NAV · INST · PITOT · IFF", 3.4, "dark"),
    "BombSel": ("RP-3 / BOMB SELECTOR", "PORT  ·  SALVO  ·  STBD", 3.4, "dark"),
    "Oxygen": ("OXYGEN MK VIIIC", "REGULATOR  SUPPLY", 2.6, "dark"),
    "Tank": ("FUEL COCKS", "MAIN  ·  NOSE  ·  DROP", 3.2, "dark"),
    "FuelPressCock": ("FUEL TANK PRESS", "MAIN  ·  OFF  ·  DROP", 2.6, "dark"),
    "Priming": ("KI-GASS PRIMING", "OPEN  ·  LOCK", 2.8, "dark"),
    "Jettison": ("HOOD JETTISON", "PULL HANDLE", 3.2, "muted_red"),
    "Limits": ("TYPHOON Mk Ib  MN526", "SABRE IIA · MAX 525 MPH", 4.2, "dark"),
    "Ignition": ("MAGNETOS", "1   ·   2   ·   STARTER", 3.64, "dark"),
    "HoodLatch": ("SLIDING HOOD", "OPEN   ·   LOCKED", 3.2, "dark"),
    "WarnFuel": ("FUEL PRESS", "WARNING", 2.6, "muted_red"),
    "WarnPower": ("POWER FAIL", "WARNING", 2.6, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(TYPHOON_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(TYPHOON_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, f"Atlas overflow: {len(ATLAS_SLOTS)}"


def _load_pil_font(size: int):
    from cockpit_card_audit import load_font

    return load_font(size)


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


def generate_typhoon_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase RAF Typhoon Mk Ib (MN526) dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (20, 22, 20))
    fonts = {s: _load_pil_font(s) for s in (15, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 42)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(TYPHOON_DIALS.items()):
        rng = random.Random(idx * 137 + 526)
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
                tpx[xx, yy] = (max(11, v), max(12, v + 1), max(11, v - 1))

        draw = ImageDraw.Draw(tile)
        # Authentic RAF warm off-white / radium-tinted luminous paint
        ink = (238, 234, 202)
        muted = (170, 170, 148)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(50, 54, 50), width=2)

        for a0, a1, col in TYPHOON_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=9)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            fsize = 34 if len(marks) <= 7 else (28 if len(marks) <= 10 else 24)
            num_r = 152 if len(marks) <= 10 else 158
            draw.text(dial_pt(angle, num_r), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle and divisions > 1:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 198 if is_half else 208
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=4 if is_half else 3,
                        )

        # Extra 500 MPH end-tick on RAF ASI (past 480 at +150 deg)
        if name == "Airspeed":
            draw.line((dial_pt(161, 224), dial_pt(161, 192)), fill=(198, 46, 36), width=6)

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands"}:
            for sx, sy in ((c - 26, c + 50), (c + 26, c + 50)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(44, 48, 44), outline=(80, 84, 78), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 16), width=2)

        if label:
            f_lbl = fonts[22 if len(label) > 12 else 28]
            draw.text((c, 186 if name != "OxygenGauge" else 192), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326), unit, font=fonts[20 if len(unit) > 10 else 24], fill=muted, anchor="mm")
        if name in AM_CODES:
            draw.text((c, 404 if name != "Airspeed" else 224), AM_CODES[name],
                      font=fonts[15], fill=(122, 126, 114), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 194
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "Turn":
            # RAF Mk IB Turn & Slip curved inclinometer raceway
            draw.arc((88, 174, 424, 376), 38, 142, fill=(58, 62, 58), width=22)
            draw.arc((88, 174, 424, 376), 39, 141, fill=muted, width=7)
            for xx in (216, 296):
                draw.line((xx, 336, xx, 380), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                r_in = 190 if ang in (-45, 0, 45) else 204
                draw.line((dial_pt(ang, 222), dial_pt(ang, r_in)), fill=ink, width=5)

        if name == "Direction":
            draw.rounded_rectangle((78, 140, 434, 356), radius=18, fill=(28, 30, 28), outline=muted, width=4)
            draw.polygon([(c, 152), (c - 12, 128), (c + 12, 128)], fill=ink)
            draw.text((c, 392), "DIRECTIONAL GYRO", font=fonts[20], fill=muted, anchor="mm")

        elif name == "Undercarriage":
            draw.ellipse((c - 196, c - 196, c + 196, c + 196), outline=muted, width=2)
            draw.text((c - 108, c - 60), "PORT", font=fonts[24], fill=muted, anchor="mm")
            draw.text((c + 108, c - 60), "STBD", font=fonts[24], fill=muted, anchor="mm")
            draw.text((c, c - 124), "UP", font=fonts[24], fill=ink, anchor="mm")
            draw.text((c, c + 132), "DOWN", font=fonts[24], fill=ink, anchor="mm")

        elif name == "Compass":
            # P8 grid-ring compass luminous north-south parallel wires
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(72, 78, 70), width=3)
            for off in (-18, 18):
                draw.line((c + off, c - 122, c + off, c + 122), fill=(166, 174, 142), width=4)
            draw.line((c - 58, c, c + 58, c), fill=(116, 122, 108), width=3)
            draw.polygon([(c, c - 128), (c - 10, c - 108), (c + 10, c - 108)], fill=ink)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 24, c + 144, c + 24), radius=7,
                                   fill=(30, 34, 32), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name == "OxygenAlt":
            draw.rounded_rectangle((204, 108, 308, 154), radius=8, fill=(18, 22, 20), outline=muted, width=2)
            draw.ellipse((238, 115, 274, 147), fill=(196, 206, 178))

        if name in STATIC_POINTERS:
            pa = STATIC_POINTERS[name]
            px1, py1 = dial_pt(pa, 176)
            px0, py0 = dial_pt(pa + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 38, 34), outline=ink, width=3)
        elif name == "Clock":
            for ang, r_l, w_l in ((306.0, 120, 10), (68.0, 168, 7), (18.0, 192, 3)):
                draw.line((c, c, *dial_pt(ang, r_l)), fill=ink, width=w_l)
            draw.ellipse((c - 13, c - 13, c + 13, c + 13), fill=(34, 38, 34), outline=ink, width=3)
            draw.ellipse((c - 48, c + 44, c + 48, c + 140), outline=muted, width=3)
            draw.line((c, c + 92, c + 20, c + 68), fill=ink, width=4)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    # Render British Air Ministry placards & vertical strip gauges in true aspect ratio
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in TYPHOON_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        if style == "flap_strip":
            bg = (20, 22, 20)
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            sx, sy = w_px / 176.0, h_px / 512.0
            d.rounded_rectangle((8 * sx, 8 * sy, 168 * sx, 504 * sy), radius=int(10 * sx),
                                outline=(112, 114, 104), width=3)
            d.text((88 * sx, 38 * sy), "FLAPS", font=fit_font(_load_pil_font, d, "FLAPS", int(26 * sx), int(146 * sx)),
                   fill=(236, 230, 198), anchor="mm")
            d.rectangle((26 * sx, 76 * sy, 42 * sx, 466 * sy), fill=(34, 36, 34))
            for txt, frac in (("UP", 0.18), ("20", 0.36), ("40", 0.54), ("60", 0.72), ("DN", 0.88)):
                yy = frac * 512 * sy
                d.line((26 * sx, yy, 76 * sx, yy), fill=(236, 230, 198), width=3)
                d.text((120 * sx, yy), txt, font=fit_font(_load_pil_font, d, txt, int(22 * sx), int(70 * sx)),
                       fill=(236, 230, 198), anchor="mm")
            paste_tile(slot, letterbox_square(strip, bg))
            continue

        if style == "oil_strip":
            bg = (18, 20, 18)
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            sx, sy = w_px / 200.0, h_px / 512.0
            d.rounded_rectangle((8 * sx, 8 * sy, 192 * sx, 504 * sy), radius=int(12 * sx),
                                outline=(112, 114, 104), width=3)
            d.text((100 * sx, 42 * sy), "OIL", font=fit_font(_load_pil_font, d, "OIL", int(30 * sx), int(160 * sx)),
                   fill=(236, 230, 198), anchor="mm")
            d.rectangle((26 * sx, 130 * sy, 48 * sx, 285 * sy), fill=(58, 152, 68))
            d.rectangle((26 * sx, 345 * sx, 48 * sx, 435 * sy), fill=(198, 44, 36))
            for val, frac in ((120, 0.20), (90, 0.36), (60, 0.54), (30, 0.72), (0, 0.86)):
                yy = frac * 512 * sy
                d.line((26 * sx, yy, 82 * sx, yy), fill=(236, 230, 198), width=3)
                d.text((134 * sx, yy), str(val), font=fit_font(_load_pil_font, d, str(val), int(22 * sx), int(84 * sx)),
                       fill=(236, 230, 198), anchor="mm")
            d.polygon([(74 * sx, 0.43 * 512 * sy), (104 * sx, 0.40 * 512 * sy), (104 * sx, 0.46 * 512 * sy)],
                      fill=(236, 230, 198))
            paste_tile(slot, letterbox_square(strip, bg))
            continue

        bg_map = {
            "dark": (26, 28, 26),
            "muted_red": (76, 22, 18),
        }
        fg_map = {
            "dark": ((236, 232, 210), (182, 184, 170), (138, 142, 132)),
            "muted_red": ((242, 236, 224), (218, 196, 184), (192, 166, 154)),
        }
        bg = bg_map[style]
        fg1, fg2, brd = fg_map[style]
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(16, 18, 16), width=2)
        f1 = fit_font(_load_pil_font, d, l1, max(22, int(h_px * 0.36)), w_px - 88)
        f2 = fit_font(_load_pil_font, d, l2, max(16, int(h_px * 0.24)), w_px - 88)
        d.text((w_px * 0.5, h_px * 0.32), l1, font=f1, fill=fg1, anchor="mm")
        d.line((34, h_px * 0.55, w_px - 34, h_px * 0.55), fill=brd, width=3)
        d.text((w_px * 0.5, h_px * 0.77), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 procedural BS 283 Grey-Green, black crinkle,
    Hawker satin-black tubular steel, anodized alloy, and ribbed rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(5261)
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

    # 1. Black Crinkle-Finish Blind-Flying & Main Panel Enamel (#212422)
    crinkle_h = 0.56 * _tile_noise(164) + 0.34 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(33 + crinkle_h * 20, 16, 56)
    crinkle_albedo[..., 1] = np.clip(36 + crinkle_h * 20, 18, 60)
    crinkle_albedo[..., 2] = np.clip(34 + crinkle_h * 20, 16, 58)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.4)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(174 + crinkle_h * 28, 132, 224)
    crinkle_orm[..., 2] = 20

    # 2. Authentic RAF Cockpit Grey-Green (BS 381C No. 283) Matte Enamel (#646d57)
    bs283_h = 0.24 * _tile_noise(128) + 0.46 * _tile_noise(36) + 0.30 * _tile_noise(12)
    bs283_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    bs283_albedo[..., 0] = np.clip(100 + bs283_h * 20, 68, 128)
    bs283_albedo[..., 1] = np.clip(109 + bs283_h * 22, 76, 138)
    bs283_albedo[..., 2] = np.clip(87 + bs283_h * 18, 58, 114)
    bs283_nrm = _height_to_normal(bs283_h, 1.35)
    bs283_orm = np.zeros((n, n, 3), dtype=np.uint8)
    bs283_orm[..., 0] = 255
    bs283_orm[..., 1] = np.clip(156 + bs283_h * 26, 116, 202)
    bs283_orm[..., 2] = 32

    # 3. Satin Black Hawker Tubular Steel Spaceframe (#272b2c)
    tube_h = 0.25 * _tile_noise(112) + 0.42 * _tile_noise(28)
    tube_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    tube_albedo[..., 0] = np.clip(39 + tube_h * 18, 22, 62)
    tube_albedo[..., 1] = np.clip(43 + tube_h * 18, 24, 66)
    tube_albedo[..., 2] = np.clip(44 + tube_h * 18, 25, 68)
    tube_nrm = _height_to_normal(tube_h, 1.15)
    tube_orm = np.zeros((n, n, 3), dtype=np.uint8)
    tube_orm[..., 0] = 255
    tube_orm[..., 1] = np.clip(108 + tube_h * 24, 78, 152)
    tube_orm[..., 2] = 92

    # 4. Dark Anti-Glare BS 283 Structural Frame / Gussets / Canopy Rebate (#3c4335)
    frame_h = 0.22 * _tile_noise(96) + 0.42 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(60 + frame_h * 14, 38, 82)
    frame_albedo[..., 1] = np.clip(67 + frame_h * 16, 44, 90)
    frame_albedo[..., 2] = np.clip(53 + frame_h * 13, 34, 72)
    frame_nrm = _height_to_normal(frame_h, 1.25)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(124 + frame_h * 24, 92, 168)
    frame_orm[..., 2] = 56

    # 5. Ribbed Matte Black Rubber (hoses, canopy seals, spade-grip wrap, anti-slip)
    yy = np.linspace(0, math.tau * 32.0, n, endpoint=False, dtype=np.float32)[:, None]
    rib_wave = np.sin(yy) * np.ones((1, n), dtype=np.float32) * 0.42
    rubber_h = rib_wave + 0.30 * _tile_noise(140) + 0.16 * _tile_noise(48)
    rubber_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_albedo[..., 0] = np.clip(27 + rubber_h * 12, 14, 44)
    rubber_albedo[..., 1] = np.clip(29 + rubber_h * 12, 15, 46)
    rubber_albedo[..., 2] = np.clip(28 + rubber_h * 12, 15, 46)
    rubber_nrm = _height_to_normal(rubber_h, 2.5)
    rubber_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_orm[..., 0] = 255
    rubber_orm[..., 1] = np.clip(214 + rubber_h * 18, 180, 242)
    rubber_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("bs283", bs283_albedo, bs283_nrm, bs283_orm),
        ("tubular", tube_albedo, tube_nrm, tube_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("rubber", rubber_albedo, rubber_nrm, rubber_orm),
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
# Exterior LOD0 BVH Extraction (Canopy, CanopyHoodGlass, FuselageFront/Center/Rear)
# ---------------------------------------------------------------------------


# Authentic EK427 bubble canopy & cockpit longitudinal station (shifted +0.720 m forward from old Tempest plug).
COCKPIT_DY = 0.720
FRONT_FOOT_Y = 1.210
BOW_Y = 0.890
REAR_HOOD_Y = -0.660


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import typhoon-1b_lod0.glb once to extract exact BVHs and flat windscreen corners."""
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Could not import {exterior_path}: {res}")

    required = ("Canopy", "CanopyHoodGlass", "FuselageFront", "FuselageCenter", "FuselageRear")
    for name in required:
        if bpy.data.objects.get(name) is None:
            raise RuntimeError(f"Exterior {exterior_path} missing {name}")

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

    # Extract exact flat windscreen corners directly from Canopy front quad/tris
    can_obj = bpy.data.objects["Canopy"]
    mw = can_obj.matrix_world
    can_pts = [mw @ v.co for v in can_obj.data.vertices]
    front_pts = [p for p in can_pts if abs(p.y - FRONT_FOOT_Y) < 0.010]
    bow_pts = [p for p in can_pts if abs(p.y - BOW_Y) < 0.010]
    fl = min(front_pts, key=lambda p: abs(p.x - (-0.185)))
    fr = min(front_pts, key=lambda p: abs(p.x - (+0.185)))
    bl = min(bow_pts, key=lambda p: abs(p.x - (-0.115)))
    br = min(bow_pts, key=lambda p: abs(p.x - (+0.115)))
    # Symmetrize exact corners
    fx = 0.5 * (abs(fl.x) + abs(fr.x))
    fz = 0.5 * (fl.z + fr.z)
    bx = 0.5 * (abs(bl.x) + abs(br.x))
    bz = 0.5 * (bl.z + br.z)
    armour_corners = [
        (-fx, FRONT_FOOT_Y, fz),
        (+fx, FRONT_FOOT_Y, fz),
        (+bx, BOW_Y, bz),
        (-bx, BOW_Y, bz),
    ]

    return {
        "windscreen_bvh": make_bvh(("Canopy",)),
        "hood_bvh": make_bvh(("CanopyHoodGlass",)),
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass")),
        "armour_corners": armour_corners,
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def hood_sill_z(y: float) -> float:
    """Exterior Typhoon bubble hood & windscreen sill Z along Y (matches canopy_base_z)."""
    if y >= BOW_Y:
        t = max(0.0, min(1.0, (y - BOW_Y) / (FRONT_FOOT_Y - BOW_Y)))
        return 0.460 + 0.085 * (t ** 1.15)
    t = max(0.0, min(1.0, (y - REAR_HOOD_Y) / (BOW_Y - REAR_HOOD_Y)))
    return 0.435 + 0.025 * t


def sample_hood_ring(y: float, bvh: BVHTree, count: int = 37) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port cross-section on CanopyHoodGlass or Canopy."""
    z0 = hood_sill_z(y)
    origin = Vector((0.0, y, z0 + 0.012))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0:
            p = snap_to_bvh((0.40, y, z0), bvh)
            ring.append(Vector((abs(p.x), y, p.z)))
            continue
        if i == count - 1:
            p = snap_to_bvh((-0.40, y, z0), bvh)
            ring.append(Vector((-abs(p.x), y, p.z)))
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = bvh.ray_cast(origin, direction, 1.0)
        if hit is not None:
            ring.append(Vector((hit.x, y, hit.z)))
        else:
            p = snap_to_bvh(origin + direction * 0.28, bvh)
            ring.append(Vector((p.x, y, p.z)))

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = ring[i], ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        p_pos = snap_to_bvh((x, y, z), bvh)
        sym[i] = (abs(p_pos.x), p_pos.y, p_pos.z)
        sym[count - 1 - i] = (-abs(p_pos.x), p_pos.y, p_pos.z)
    mid = snap_to_bvh((0.0, y, ring[half].z), bvh)
    sym[half] = (0.0, mid.y, mid.z)
    return sym


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    """Measure exact half-width of the exterior fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.4, y, z)), Vector((-1.0, 0.0, 0.0)), 1.8)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.45, y, z)))
    return abs(loc.x) if loc is not None else 0.40


def fuselage_top_z(x: float, y: float, fuse_bvh: BVHTree) -> float | None:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((x, y, 1.4)), Vector((0.0, 0.0, -1.0)), 1.6)
    return float(hit.z) if hit is not None else None


# ---------------------------------------------------------------------------
# Showcase Hawker Typhoon Mk Ib Cockpit Builder Context
# ---------------------------------------------------------------------------


class TyphoonShowcaseCockpit:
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
        bs283_alb, bs283_nrm, bs283_orm = surface_maps["bs283"]
        tubular_alb, tubular_nrm, tubular_orm = surface_maps["tubular"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        rubber_alb, rubber_nrm, rubber_orm = surface_maps["rubber"]

        # Deliberately avoid the 9 legacy SpitfireCockpit.SetFinishes keys so Godot
        # preserves our procedural BS 283 / crinkle / satin-black tubular / rubber PBR
        # maps + vertex ContactAO, while matching cockpit_geometry.toml globs:
        #   *CockpitPanelFace* (panel_materials) and *Frame* (frame_materials).
        panel_face_mat = image_material(
            "TyphoonCockpitPanelFace", crinkle_alb, crinkle_nrm, uv_scale=4.4, orm_path=crinkle_orm
        )
        panel_mat = image_material(
            "TyphoonPanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.4, orm_path=crinkle_orm
        )
        blind_mat = image_material(
            "TyphoonBlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=5.0, orm_path=crinkle_orm
        )
        bs283_mat = image_material(
            "TyphoonBs283Paint", bs283_alb, bs283_nrm, uv_scale=2.2, orm_path=bs283_orm
        )
        tubular_mat = image_material(
            "TyphoonTubularSteel", tubular_alb, tubular_nrm, uv_scale=3.2, orm_path=tubular_orm
        )
        frame_mat = image_material(
            "TyphoonBs283Frame", frame_alb, frame_nrm, uv_scale=2.8, orm_path=frame_orm
        )
        rubber_mat = image_material(
            "TyphoonRibbedRubber", rubber_alb, rubber_nrm, uv_scale=5.2, orm_path=rubber_orm
        )

        self.mat = {
            "panel_face": panel_face_mat,
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": bs283_mat,
            "tubular": tubular_mat,
            "frame": frame_mat,
            "flange": material("TyphoonFrameFlange", (.048, .056, .042), .42, .26),
            "black": material("TyphoonBakelite", (.022, .020, .018), .36, .03),
            "bakelite_brown": material("TyphoonBakeliteBrown", (.072, .036, .022), .42, .03),
            "steel": material("TyphoonSteel", (.28, .30, .28), .34, .82),
            "alloy": material("TyphoonAlloy", (.48, .50, .48), .30, .86),
            "zinc": material("TyphoonFasteners", (.30, .31, .28), .40, .68),
            "brass": material("TyphoonBrass", (.40, .25, .078), .36, .82),
            "copper": material("TyphoonCopper", (.46, .20, .095), .38, .80),
            "oxide": material("TyphoonSeatResin", (.145, .062, .038), .50, .14),
            "red": material("TyphoonRed", (.44, .034, .018), .40, .05),
            "yellow": material("TyphoonYellow", (.74, .44, .028), .44, .02),
            "green": material("TyphoonGreen", (.05, .32, .12), .42, .04),
            "amber": material("TyphoonAmber", (.82, .52, .08), .34, .06),
            "armour_edge": material("TyphoonArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("TyphoonReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "mirror": material("TyphoonMirror", (.56, .60, .62), .08, .94),
            "leather": material("TyphoonLeather", (.046, .030, .020), .70, .0),
            "webbing": material("TyphoonWebbing", (.32, .26, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("TyphoonNeedle", (.84, .80, .60), .52, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("TyphoonDialAtlas", atlas_path, roughness=.66, metallic=.04),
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
        spec = TYPHOON_PLACARDS.get(slot_key)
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
        self.disk("Screw head", p, r, .0024, mat_key, 8, axis)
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

    def flat_mesh(self, name: str, verts, faces, mat_key: str):
        """Create a planar mesh preserving exact authored winding (never flipped by recalc_face_normals)."""
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        self.group.objects.link(obj)
        mesh.materials.append(self.mat[mat_key])
        return obj

    def badge(self, name: str, corners, key: str | None = None):
        slot_key = key or name
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial")
        corner_uvs = self.placard_uv_map(slot_key)
        set_card_uvs(obj, lambda vi: self.uv(slot_key, *corner_uvs[vi]))
        self.atlas_objects.add(obj)
        return obj

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float, tilt_deg: float = 0.0):
        self.box(f"{key} backing", (x, y + .0025, z), (w + .004, .0035, h + .004), "steel", .0008,
                 rotation=(math.radians(tilt_deg), 0, 0))
        ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        hw, hh = w * 0.5, h * 0.5
        pts = [
            (x - hw, y + hh * st, z - hh * ct),
            (x + hw, y + hh * st, z - hh * ct),
            (x + hw, y - hh * st, z + hh * ct),
            (x - hw, y - hh * st, z + hh * ct),
        ]
        return self.badge(f"{key} label", pts, key=key)

    def placard_console(
        self,
        key: str,
        x: float,
        y: float,
        z: float,
        w_read: float,
        h_read: float,
        side: int,
        slope_deg: float = 0.0,
        along_y: bool = False,
    ):
        cs, ss = math.cos(math.radians(slope_deg)), math.sin(math.radians(slope_deg))
        n_vec = Vector((-side * ss, 0.0, cs)).normalized()
        e_x = Vector((cs, 0.0, side * ss)).normalized()
        e_y = Vector((0.0, 1.0, 0.0))
        if along_y:
            if side < 0:
                u_dir, v_dir = e_y, -e_x
            else:
                u_dir, v_dir = -e_y, e_x
            bx_w, by_w = h_read + .004, w_read + .004
        else:
            u_dir, v_dir = e_x, e_y
            bx_w, by_w = w_read + .004, h_read + .004
        ctr = Vector((x, y, z))
        rot_y = -side * math.radians(slope_deg)
        self.box(f"{key} backing", tuple(ctr - n_vec * .0016), (bx_w, by_w, .0032), "steel", .0007,
                 rotation=(0.0, rot_y, 0.0))
        hw, hh = w_read * 0.5, h_read * 0.5
        face_ctr = ctr + n_vec * .0008
        pts = [
            tuple(face_ctr - u_dir * hw - v_dir * hh),
            tuple(face_ctr + u_dir * hw - v_dir * hh),
            tuple(face_ctr + u_dir * hw + v_dir * hh),
            tuple(face_ctr - u_dir * hw + v_dir * hh),
        ]
        return self.badge(f"{key} label", pts, key=key)

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, normal_x: float = 1.0):
        nx = 1.0 if normal_x >= 0 else -1.0
        self.box(f"{key} plate", (x - nx * .0022, y, z), (.0036, len_y + .004, h_z + .004), "steel", .0008)
        hy, hz = len_y * 0.5, h_z * 0.5
        # Port wall (nx > 0, faces +X): left is -Y (aft), right is +Y (fwd), up is +Z -> (+Y) x (+Z) = +X!
        # Starboard wall (nx < 0, faces -X): left is +Y (fwd), right is -Y (aft), up is +Z -> (-Y) x (+Z) = -X!
        if nx > 0:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(f"{key} label", pts, key=key)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new(name="UVMap").data
        corner_uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        for loop in obj.data.loops:
            uv[loop.index].uv = corner_uvs[loop.vertex_index]
        self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        # Circle goes CCW in (X, Z): normal is (+X) x (+Z) = -Y (faces pilot!)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
        obj.location = xyz
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            vx, _, vz = verts[loop.vertex_index]
            u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
            uv[loop.index].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def face_oriented(self, name: str, ctr, r: float, normal_vec, up_vec, tile: str | None = None):
        n = Vector(normal_vec).normalized()
        up = Vector(up_vec)
        up = (up - n * up.dot(n)).normalized()
        right = up.cross(n).normalized()
        if right.cross(up).dot(n) < 0:
            right = -right
        c_v = Vector(ctr)
        segs = 32
        verts = [
            tuple(c_v + (right * math.cos(math.tau * i / segs) + up * math.sin(math.tau * i / segs)) * r)
            for i in range(segs)
        ]
        obj = self.card(name, verts, [tuple(range(segs))], "dial" if tile else "glass")
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            a = math.tau * loop.vertex_index / segs
            u, v = .5 + .5 * math.cos(a), .5 + .5 * math.sin(a)
            uv[loop.index].uv = self.uv(tile, u, v) if tile else (u, v)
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

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action: str | None = None,
                   bezel_mat: str = "black"):
        profile = [
            (1.13, .004), (1.13, -.005), (1.09, -.010), (1.05, -.0135),
            (1.00, -.0145), (.92, -.010), (.88, -.003),
        ]
        n = 32
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in self.circle(rr * r, y + off, n)]
        obj = self.mesh(
            f"{name} bezel",
            verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            bezel_mat,
            True,
        )
        obj.data.materials.append(self.mat["steel"])
        for poly in list(obj.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1
        self.face(f"{name} dial", (x, y - .004, z), .95 * r, name)
        self.covers.append(self.face(f"{name} glass", (x, y - .0155, z), .90 * r))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                self.screw((x + dx * r, y - .004, z + dz * r), .0022)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .77 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .012, z + r * .68), (.0022, .003, .010), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .90 * r)
            self.disk("Pointer boss", (x, y - .012, z), .0038, .0024, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "TyphoonDialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "TyphoonDialAtlas") -> None:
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
                ao = 1.0 if is_dial else max(0.45, min(1.0, uv2_data[li].uv[0] * 1.06))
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
# Watertight Tub, Hawker Tubular Steel Spaceframe, Forward Coaming, Seat, Stick & Pedals
# ---------------------------------------------------------------------------

# Main instrument panel contour (tucked cleanly under lowered EK427 sill & Hawker crash-arch)
PANEL_XZ = [
    (-.348, .202), (.348, .202), (.356, .368), (.340, .474),
    (.290, .524), (.196, .556), (.092, .572), (-.092, .572),
    (-.196, .556), (-.290, .524), (-.340, .474), (-.356, .368),
]

ARMOUR_XZ = [
    (-.238, .155), (.238, .155), (.222, .575), (.190, .658),
    (.124, .752), (-.124, .752), (-.190, .658), (-.222, .575),
]


def build_tub_and_spaceframe(c: TyphoonShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    dy = COCKPIT_DY

    # Span y in [-0.670, +1.238] strictly inside FuselageCenter ([-0.710, +1.245]) -> 0 skin penetration, 0 gaps!
    ys = [-0.670 + i * (1.238 - (-0.670)) / 48 for i in range(49)]

    def tub_wall_x(y: float, z: float, inset: float = 0.022) -> float:
        ox = fuselage_outer_x(y, max(-0.28, min(0.45, z)), fuse_bvh)
        return min(0.362, max(0.09, ox - inset))

    def sill_x_at(y: float) -> float:
        z_s = hood_sill_z(y)
        if y <= FRONT_FOOT_Y:
            can_p = snap_to_bvh((0.40, y, z_s), canopy_bvh)
            return min(abs(can_p.x) - 0.008, tub_wall_x(y, z_s, inset=0.020))
        return tub_wall_x(y, z_s, inset=0.022)

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        z_top = hood_sill_z(y) - (0.012 if y < -0.50 else 0.002)
        z_bot = -0.270
        zs = [-0.250, -0.180, -0.060, 0.080, 0.220, 0.340, 0.405, z_top]
        sb = [(0.0, y, z_bot)]
        sx = sill_x_at(y)
        for z in zs:
            inset = 0.028 if (y < -0.52 or y > 1.15) else 0.022
            x = tub_wall_x(y, z, inset=inset)
            if y < -0.25 and z >= 0.22:
                t_z = max(0.0, min(1.0, (z - 0.22) / max(0.05, z_top - 0.22)))
                x = min(x, x * (1.0 - t_z) + (sx - 0.006) * t_z)
            elif z >= 0.395 and y <= FRONT_FOOT_Y:
                x = min(x, sx - 0.002)
            sb.append((x, y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    rings = [tub_ring(y) for y in ys]
    c.skin("BS 283 outer cockpit liner", rings, "paint", thickness=0.005, smooth=True)

    # Forward firewall bulkhead (y=+1.234) extending smoothly up into cowl arch + aft cabin bulkhead (y=-0.658)
    fwd_ring = tub_ring(1.234)
    fwd_arch = []
    for k in range(11):
        u = 1.0 - 2.0 * k / 10.0  # +1 -> -1 across top from starboard back to port
        ax = u * abs(fwd_ring[-1][0]) * 0.996
        ft = fuselage_top_z(ax, 1.224, fuse_bvh)
        az = (ft - 0.012) if ft is not None else (0.545 + 0.018 * (1.0 - u * u))
        fwd_arch.append((ax, max(fwd_ring[-1][2], az)))
    c.plate("Forward engine firewall", [(p[0] * 0.996, p[2]) for p in fwd_ring] + fwd_arch, 1.220, .016, "frame", .002)
    aft_ring = tub_ring(-0.652)
    c.plate("Aft cabin bulkhead", [(p[0] * 0.94, min(p[2], 0.402)) for p in aft_ring], -0.660, .014, "paint", .002)

    # Lower cockpit floor pan & heel troughs
    floor_rings = []
    for y in ys[2:-2]:
        w = max(0.24, tub_wall_x(y, -0.22, inset=0.028))
        floor_rings.append([(-w, y, -0.242), (0.0, y, -0.248), (w, y, -0.242)])
    c.skin("Cockpit floor pan", floor_rings, "paint", thickness=0.006, smooth=False)

    # Central floor structural tunnel + twin Typhoon stamped alloy heel troughs with anti-slip ribs
    c.box("Floor centre beam", (0.0, .060 + dy, -.236), (.110, .860, .028), "frame", .004)
    for side in (-1, 1):
        c.box("Heel trough base", (side * .136, .165 + dy, -.232), (.138, .660, .016), "alloy", .003)
        for wall_s in (-1, 1):
            c.box("Heel trough lip", (side * .136 + wall_s * .066, .165 + dy, -.214), (.009, .640, .024), "frame", .002)
        for i in range(10):
            c.box("Tread serration", (side * .136, -.100 + dy + i * .054, -.222), (.114, .010, .004), "rubber", .0008)

    # Forward Coaming & Anti-Glare Cowl Deck Bridge sealing y in [+1.015, +1.238] completely!
    cowl_ys = [1.015 + i * (1.238 - 1.015) / 14.0 for i in range(15)]
    cowl_rings = []
    for cy in cowl_ys:
        z_s = hood_sill_z(cy) - 0.004
        w_out = sill_x_at(cy) if cy <= FRONT_FOOT_Y else tub_wall_x(cy, z_s, inset=0.018)
        row = []
        for k in range(21):
            u = -1.0 + 2.0 * k / 20.0
            cx = u * w_out
            if cy >= FRONT_FOOT_Y:
                ft = fuselage_top_z(cx, cy, fuse_bvh)
                cz = (ft - 0.012) if ft is not None else (z_s + 0.040 * max(0.0, 1.0 - u * u) ** 0.65)
            else:
                t_f = (cy - 1.015) / (FRONT_FOOT_Y - 1.015)
                center_z = 0.568 + 0.010 * t_f
                shoulder_drop = (abs(u) ** 2.15) * (center_z - z_s)
                cz = center_z - shoulder_drop
                h_can, _, _, _ = canopy_bvh.ray_cast(Vector((cx, cy, 0.30)), Vector((0.0, 0.0, 1.0)), 1.0)
                if h_can is not None:
                    cz = min(cz, h_can.z - 0.006)
                ft = fuselage_top_z(cx, cy, fuse_bvh)
                if ft is not None:
                    cz = min(cz, ft - 0.012)
            cz = max(z_s - 0.004, cz)
            row.append((cx, cy, cz))
        cowl_rings.append(row)
    c.skin("Forward anti-glare cowl deck", cowl_rings, "panel", thickness=0.006, smooth=True)

    # Outer fuselage shoulder coaming deck bridging sill out inside hidden FuselageCenter flank (0 mm outside!)
    sh_ys = [-0.100 + i * (1.180 - (-0.100)) / 20.0 for i in range(21)]
    for side in (-1, 1):
        sh_rings = []
        for sy in sh_ys:
            z_s = hood_sill_z(sy) - 0.003
            x_in = min(sill_x_at(sy), tub_wall_x(sy, z_s, inset=0.020)) - 0.004
            ox_hi = fuselage_outer_x(sy, z_s - 0.018, fuse_bvh) - 0.014
            ox_lo = fuselage_outer_x(sy, z_s - 0.048, fuse_bvh) - 0.014
            x_mid = max(x_in + 0.002, min(0.470, 0.5 * (x_in + ox_hi)))
            x_out = max(x_mid + 0.002, min(0.470, ox_lo))
            p0 = (side * x_in, sy, z_s)
            p1 = (side * x_mid, sy, z_s - 0.018)
            p2 = (side * x_out, sy, z_s - 0.048)
            sh_rings.append([p0, p1, p2] if side > 0 else [p2, p1, p0])
        c.skin("Outer fuselage shoulder coaming", sh_rings, "paint", thickness=0.005, smooth=True)

    # Side forward cheek bulkheads closing triangle between panel edges (y=+1.048) and sill!
    y_chk = 0.328 + dy
    for side in (-1, 1):
        cheek_verts = []
        z_top_c = hood_sill_z(y_chk) + 0.001
        cheek_zs = [0.200, 0.300, 0.400, 0.468, z_top_c]
        for z_c in cheek_zs:
            wx = tub_wall_x(y_chk, z_c, inset=0.022)
            px = 0.312 if z_c <= 0.468 else 0.275
            cheek_verts.append((side * px, y_chk, z_c))
            cheek_verts.append((side * wx, y_chk, z_c))
        cheek_faces = [
            (i * 2, i * 2 + 1, (i + 1) * 2 + 1, (i + 1) * 2) if side > 0
            else (i * 2, (i + 1) * 2, (i + 1) * 2 + 1, i * 2 + 1)
            for i in range(len(cheek_zs) - 1)
        ]
        c.mesh("Forward panel side cheek", cheek_verts, cheek_faces, "frame", smooth=False)

    # Aft Turtledeck & Radio/Equipment Shelf bridging behind seat armour (y=+0.11..-0.67)
    aft_ys = [-0.670, -0.550, -0.390, -0.230, -0.070, 0.110]
    aft_rings = []
    for ay in aft_ys:
        z_s = hood_sill_z(ay)
        half_w = sill_x_at(ay)
        row = []
        for k in range(15):
            u = -1.0 + 2.0 * k / 14.0
            ax = u * half_w
            arch = 0.032 * (1.0 - u * u) * max(0.0, (0.110 - ay) / 0.780)
            az = z_s + arch - 0.008
            h_can, _, _, _ = canopy_bvh.ray_cast(Vector((ax, ay, 0.30)), Vector((0.0, 0.0, 1.0)), 1.0)
            if h_can is not None:
                az = min(az, h_can.z - 0.012)
            row.append((ax, ay, az))
        aft_rings.append(row)
    c.skin("Aft equipment deck", aft_rings, "paint", thickness=0.006, smooth=True)

    # -----------------------------------------------------------------------
    # Iconic Hawker Typhoon Tubular Steel Warren-Truss Spaceframe (Satin Black!)
    # -----------------------------------------------------------------------
    truss_ys = [0.10, 0.40, 0.70, 0.96, 1.18]

    def truss_x(y: float, z: float) -> float:
        base = min(0.340, tub_wall_x(y, z, inset=0.034))
        if z >= 0.38 and y <= FRONT_FOOT_Y:
            base = min(base, sill_x_at(y) - 0.014)
        return base

    for side in (-1, 1):
        # Upper longeron (directly under lowered EK427 sill z=0.418), mid rail (0.165), floor longeron (-0.195)
        for z_lon, rad in ((0.418, 0.0115), (0.165, 0.0100), (-0.195, 0.0125)):
            pts = [(side * truss_x(y, z_lon), y, z_lon) for y in truss_ys]
            c.tube("Hawker tubular longeron", pts, rad, "tubular", 3)
            for px, py, pz in pts:
                ox = side * (tub_wall_x(py, pz, inset=0.022) - 0.002)
                c.rod("Longeron wall bracket", (px, py, pz), (ox, py, pz), .0080, "frame", 10)

        for i, y_st in enumerate(truss_ys):
            x_top = side * truss_x(y_st, 0.418)
            x_mid = side * truss_x(y_st, 0.165)
            x_bot = side * truss_x(y_st, -0.195)
            c.rod("Hawker vertical strut", (x_bot, y_st, -0.195), (x_mid, y_st, 0.165), .0100, "tubular", 12)
            c.rod("Hawker vertical strut", (x_mid, y_st, 0.165), (x_top, y_st, 0.418), .0100, "tubular", 12)
            if i < len(truss_ys) - 1:
                y_nx = truss_ys[i + 1]
                x_top2 = side * truss_x(y_nx, 0.418)
                x_mid2 = side * truss_x(y_nx, 0.165)
                x_bot2 = side * truss_x(y_nx, -0.195)
                if i % 2 == 0:
                    c.rod("Hawker diagonal truss", (x_mid, y_st, 0.165), (x_top2, y_nx, 0.418), .0085, "tubular", 12)
                    c.rod("Hawker diagonal truss", (x_bot, y_st, -0.195), (x_mid2, y_nx, 0.165), .0085, "tubular", 12)
                else:
                    c.rod("Hawker diagonal truss", (x_top, y_st, 0.418), (x_mid2, y_nx, 0.165), .0085, "tubular", 12)
                    c.rod("Hawker diagonal truss", (x_mid, y_st, 0.165), (x_bot2, y_nx, -0.195), .0085, "tubular", 12)

            # Riveted gusset plate centered directly across longeron-to-wall bracket joint (0 mm floating gap!)
            for gz in (0.416, 0.165):
                gx_in = truss_x(y_st, gz)
                gx_wall = tub_wall_x(y_st, gz, inset=0.022)
                if gz >= 0.38 and y_st <= FRONT_FOOT_Y:
                    gx_wall = min(sill_x_at(y_st) - 0.004, gx_wall)
                gx_mid = side * 0.5 * (gx_in + gx_wall)
                gw = max(0.014, abs(gx_wall - gx_in) + 0.012)
                c.box("Tubular gusset plate", (gx_mid, y_st, gz), (gw, .048, .034), "frame", .002)
                c.rivet("Gusset bolt", (side * gx_in - side * .003, y_st, gz), (-side, 0, 0), .0032, "zinc")

        # Horizontal inner BS 283 sill coaming capping tub sidewall seamlessly up to canopy sill track
        sill_in, sill_out = [], []
        for y in ys[6:-6:2]:
            z_s = hood_sill_z(y)
            sx = sill_x_at(y)
            wx = tub_wall_x(y, z_s, inset=0.022)
            x_out = min(wx, sx - 0.002) if y <= FRONT_FOOT_Y else min(wx, 0.360)
            x_in = x_out - 0.026
            sill_in.append((side * x_in, y, z_s - 0.008))
            sill_out.append((side * x_out, y, z_s - 0.001))
        c.skin("Cockpit sill coaming", [sill_in, sill_out] if side > 0 else [sill_out, sill_in],
               "frame", thickness=0.006, smooth=False)

        # Clipped copper/brass hydraulic lines & braided wiring looms along mid-lower sidewall
        for j, mat_l in enumerate(("brass", "copper", "rubber")):
            z_l = 0.024 + j * 0.022
            pts_l = [
                (side * min(0.348, tub_wall_x(yl, z_l, inset=0.028)), yl, z_l)
                for yl in (0.12, 0.40, 0.70, 1.00, 1.22)
            ]
            c.tube("Clipped fluid and wiring line", pts_l, .0040, mat_l, 2)
            for px, py, pz in pts_l[1:-1]:
                c.box("Line clamp saddle", (px + side * .004, py, pz), (.012, .016, .016), "steel", .002)

        # Animated Two-position cast alloy Hawker Rudder Pedals + fixed reach bar
        px = side * 0.128
        ped_parts = [
            c.strip("Rudder pedal linkage", (px, .025 + dy, -.200), (px, .295 + dy, -.088), .022, .018, "steel"),
            c.plate("Cast rudder pedal", [
                (px - .044, -.122), (px + .044, -.122), (px + .046, -.016),
                (px + .034, .004), (px - .034, .004), (px - .046, -.016),
            ], .278 + dy, .016, "alloy", .004),
        ]
        for k in range(5):
            ped_parts.append(c.box("Tread serration", (px, .275 + dy, -.108 + k * .022), (.072, .009, .006), "steel", .0015))
        ped_parts.append(c.tube("Pedal toe stirrup", [
            (px - .040, .280 + dy, -.018), (px - .032, .236 + dy, -.014),
            (px + .032, .236 + dy, -.014), (px + .040, .280 + dy, -.018),
        ], .0055, "steel", 3))
        ped_parts.append(c.tube("Pedal heel strap", [
            (px - .040, .276 + dy, -.044), (px - .022, .248 + dy, -.036),
            (px + .022, .248 + dy, -.036), (px + .040, .276 + dy, -.044),
        ], .0058, "webbing", 3))
        ped_parts.append(c.rod("Rudder torque rod", (px, .292 + dy, -.090), (side * .255, .322 + dy, -.112), .010, "steel", 12))
        c.animated_specs.append(("RudderPedalLeft" if side < 0 else "RudderPedalRight", ped_parts, (px, .295 + dy, -.088), None))

    # Central rudder bar crossbar & star-wheel reach adjuster
    c.rod("Rudder pedal crossbar", (-.260, .322 + dy, -.112), (.260, .322 + dy, -.112), .014, "steel", 18)
    spindle = c.rod("Rudder adjuster spindle", (0.0, .316 + dy, -.245), (0.0, .316 + dy, -.108), .011, "steel", 16)
    wheel = c.disk("Rudder reach star wheel", (0.0, .308 + dy, -.112), .030, .012, "black", 20)
    join_meshes("Rudder reach adjuster", [spindle, wheel], c.group)

    # -----------------------------------------------------------------------
    # Hawker Bucket Seat, Armoured Back/Head Bulkhead & Sutton Q-Type Harness
    # -----------------------------------------------------------------------
    y_arm = -0.610 + dy
    c.plate("Seat and head armour", ARMOUR_XZ, y_arm, .022, "frame", .005)
    for side in (-1, 1):
        # Anchored solidly onto Aft equipment deck shelf (0 mm floating gap!)
        aft_y_b = -0.880 + dy
        aft_z_b = hood_sill_z(aft_y_b) - 0.010
        aft_x_b = side * min(0.310, sill_x_at(aft_y_b) - 0.012)
        c.rod("Armour mounting brace", (side * .185, y_arm + .020, .585), (aft_x_b, aft_y_b, aft_z_b), .012, "tubular", 12)
        c.strip("Armour lower gusset", (side * .218, y_arm + .012, .200), (side * tub_wall_x(y_arm + .012, .200, inset=0.018), y_arm + .012, .200), .024, .026, "frame")
        for z_b in (.260, .400, .540, .645):
            c.disk("Armour hex bolt", (side * .186, y_arm + .024, z_b), .0055, .005, "zinc", 6)
    # Contoured dark-brown leather pilot head-rest crash pad
    c.box("Head pad backing plate", (0.0, y_arm + .026, .668), (.182, .012, .110), "frame", .003)
    c.box("Leather head pad", (0.0, y_arm + .062, .668), (.172, .068, .102), "leather", .022, smooth=True)

    # Seat support rails + bucket pan + cushion + pressed seat back + height lever
    for side in (-1, 1):
        c.rod("Seat vertical guide rail", (side * .196, y_arm + .038, -.232), (side * .196, y_arm + .038, .465), .011, "steel", 14)
        c.box("Seat rail foot", (side * .196, y_arm + .060, -.228), (.036, .084, .024), "frame", .004)
    c.box("Seat pan", (0.0, -.380 + dy, -.136), (.404, .348, .060), "oxide", .024)
    c.box("Seat cushion", (0.0, -.375 + dy, -.092), (.346, .288, .052), "leather", .020, smooth=True)
    c.box("Seat back", (0.0, -.546 + dy, .090), (.368, .054, .410), "oxide", .022, (.12, 0, 0))
    for x_rib in (-.105, 0.0, .105):
        c.box("Seat back stiffener", (x_rib, -.520 + dy, .096), (.022, .012, .275), "frame", .004, (.12, 0, 0))
    c.rod("Seat height lever", (.212, -.395 + dy, -.110), (.242, -.285 + dy, -.045), .0065, "steel", 10)
    c.knob_sculpted("Seat height knob", .244, -.279 + dy, -.041, .010, .010, .010, "black")

    # Sutton / Q-Type 4-point webbing harness + adjusters + central quick-release box
    for side in (-1, 1):
        c.box("Seat bucket side wall", (side * .186, -.375 + dy, -.068), (.036, .312, .112), "oxide", .014)
        web = [
            (side * (.082 + .038 * t), -.526 + dy + .245 * t, .345 - .410 * t - .030 * math.sin(math.pi * t))
            for t in (i / 18 for i in range(19))
        ]
        strap = c.skin("Sutton shoulder webbing", [[(x - .019, y, z), (x, y + .003, z + .004), (x + .019, y, z)]
                                                   for x, y, z in web], "webbing", .003)
        for x, y, z in web[::3]:
            for off in (-.013, .013):
                c.rod("Harness stitch", (x + off, y, z + .004), (x + off, y + .007, z - .002), .0007, "leather", 5)
        bx, by, bz = web[-6]
        adj = c.box("Harness adjuster", (bx, by, bz), (.046, .018, .012), "steel", .002)
        join_meshes("Sutton shoulder webbing", [strap, adj], c.group)
    c.disk("Q-type release box", (0.0, -.315 + dy, -.062), .024, .014, "alloy", 20, (0, 0, 1))

    # -----------------------------------------------------------------------
    # Animated Hawker Spade-Grip Control Column (Pivot Fork, Firing Button & Brake Lever)
    # -----------------------------------------------------------------------
    c.box("Control column floor base", (0.0, -.020 + dy, -.228), (.154, .156, .022), "frame", .005)
    for side in (-1, 1):
        c.box("Column pivot lug", (side * .036, -.020 + dy, -.198), (.018, .054, .052), "steel", .003)
    c.rod("Column pivot bolt", (-.052, -.020 + dy, -.194), (.052, -.020 + dy, -.194), .010, "steel", 14)
    n_sp = 32
    grip_pts = [
        (math.sin(math.tau * i / n_sp) * .068, .015 + dy, .240 + math.cos(math.tau * i / n_sp) * .062)
        for i in range(n_sp + 1)
    ]
    col_parts = [
        c.tube("Control column shaft", [
            (0.0, -.020 + dy, -.194), (0.0, -.018 + dy, -.085), (.006, .008 + dy, .065), (0.0, .015 + dy, .178),
        ], .0175, "tubular", 4),
        c.disk("Spade hinge knuckle", (0.0, .015 + dy, .178), .021, .028, "steel", 18, (0, 1, 0)),
        c.tube("Hawker spade grip ring", grip_pts, .0115, "rubber", 3),
        c.rod("Spade cross bar", (-.062, .015 + dy, .220), (.062, .015 + dy, .220), .0085, "tubular", 12),
        c.disk("Dunlop firing housing", (-.026, .005 + dy, .266), .015, .014, "brass", 20),
        c.disk("Dunlop firing collar", (-.026, -.003 + dy, .266), .0115, .008, "steel", 18),
        c.disk("Dunlop firing button", (-.026, -.008 + dy, .266), .0078, .008, "red", 16),
        c.rod("Brake lever hinge", (-.052, .022 + dy, .258), (-.052, .036 + dy, .258), .0055, "steel", 10),
        c.tube("Pneumatic brake lever", [
            (-.052, .034 + dy, .258), (-.018, .044 + dy, .252), (.028, .042 + dy, .240), (.046, .032 + dy, .228),
        ], .0055, "alloy", 3),
        c.tube("Column brake and gun loom", [
            (-.026, .020 + dy, .240), (-.018, .024 + dy, .140), (-.016, .008 + dy, .010), (-.018, -.016 + dy, -.150), (-.024, -.020 + dy, -.220),
        ], .0040, "rubber", 3),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, -.020 + dy, -.194), None))


# ---------------------------------------------------------------------------
# Bubble Sliding Hood, Flat Armoured Windscreen & Canopy Framing (BVH-Fitted!)
# ---------------------------------------------------------------------------


def build_canopy(c: TyphoonShowcaseCockpit, ext: dict) -> None:
    ws_bvh = ext["windscreen_bvh"]
    hood_bvh = ext["hood_bvh"]
    armour_corners = ext["armour_corners"]

    # 1. Exact flat laminated armoured front windscreen (`ArmourPane`) from exterior `Canopy`!
    c.pane("ArmourPane", armour_corners)
    c_bl, c_br, c_tr, c_tl = [Vector(p) for p in armour_corners]
    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    ws_mid = (c_bl + c_br + c_tr + c_tl) * 0.25

    outer_glass = [Vector(v) + (ws_mid - Vector(v)).normalized() * 0.008 + pane_n * 0.002 for v in armour_corners]
    inner_glass = [p + pane_n * 0.020 + (ws_mid - p).normalized() * 0.004 for p in outer_glass]
    c.mesh("Armour polished edges", [*outer_glass, *inner_glass],
           [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in (0, 1, 3)], "armour_edge", smooth=False)

    rebate_prof = [
        (-0.0110, -0.002), (0.0110, -0.002),
        (0.0125, 0.004), (0.0115, 0.014),
        (0.0078, 0.019), (0.0050, 0.022),
        (-0.0050, 0.022), (-0.0078, 0.019),
        (-0.0115, 0.014), (-0.0125, 0.004),
    ]
    # Frame bottom (0) and side A-pillars (1, 3); omit straight top chord (2) so the
    # curved `fore_bow` glazing flange forms one clean Hawker windscreen arch (no double bar).
    for i in (0, 1, 3):
        a = Vector(armour_corners[i])
        b = Vector(armour_corners[(i + 1) % 4])
        pts_edge = [a.lerp(b, k / 6) for k in range(7)]
        c.swept_section(
            "Windscreen armour rebate", pts_edge, rebate_prof,
            lambda _p: pane_n, "frame", split_deg=24.0,
            flange_mat="flange", flange_edges=(6, 7, 8),
        )
        for t in (.20, .50, .80):
            bp = a.lerp(b, t) + pane_n * 0.022
            c.disk("Windscreen hex bolt", bp, .0034, .0038, "alloy", 6, tuple(pane_n))

    # 2. Separate Curved Perspex `QuarterPanes` & Blown Teardrop Sliding `HoodPane`
    hood_ys = [REAR_HOOD_Y + i * (BOW_Y - REAR_HOOD_Y) / 54 for i in range(55)]
    hood_rings = [sample_hood_ring(y, hood_bvh, count=37) for y in hood_ys]
    c.live.append(join_meshes("HoodPane", [c.skin("Bubble hood glazing", hood_rings, "glass", smooth=True)], c.group))

    ws_ys = [BOW_Y + i * (FRONT_FOOT_Y - BOW_Y) / 14 for i in range(15)]
    ws_rings = [sample_hood_ring(y, ws_bvh, count=37) for y in ws_ys]

    fore_bow_q = sample_hood_ring(BOW_Y, hood_bvh, count=37)
    quarter_glazing = []
    q_fronts: dict[int, list[tuple[float, float, float]]] = {}
    for side in (-1, 1):
        foot_pt = Vector(armour_corners[1 if side > 0 else 0])
        top_pt = Vector(armour_corners[2 if side > 0 else 3])
        # Extract exact bow arch segment at y=0.170 from top_pt down to sill so aft rib meets HoodPane cleanly!
        half_bow = fore_bow_q[:19] if side > 0 else list(reversed(fore_bow_q[18:]))
        i_top = min(range(len(half_bow)), key=lambda i: abs(half_bow[i][0] - top_pt.x) + abs(half_bow[i][2] - top_pt.z))
        bow_seg = list(reversed(half_bow[:i_top + 1]))
        bow_row = []
        for j in range(13):
            u = j / 12.0 * max(1, len(bow_seg) - 1)
            i0 = min(int(u), max(0, len(bow_seg) - 2))
            frac = u - i0
            p_b = Vector(bow_seg[i0]).lerp(Vector(bow_seg[min(i0 + 1, len(bow_seg) - 1)]), frac)
            bow_row.append((side * abs(p_b.x), p_b.y, p_b.z))
        q_ribs = []
        for k in range(15):
            t = k / 14.0
            if k == 14:
                row = bow_row
            else:
                p_edge = foot_pt.lerp(top_pt, t)
                y_k = p_edge.y
                z_s = hood_sill_z(y_k)
                p_sill = snap_to_bvh((side * 0.40, y_k, z_s), ws_bvh)
                p_sill = Vector((side * abs(p_sill.x), y_k, p_sill.z))
                row = []
                for j in range(13):
                    u = j / 12.0
                    guess = p_edge.lerp(p_sill, u)
                    snapped = snap_to_bvh((guess.x, y_k, guess.z), ws_bvh)
                    row.append((side * abs(snapped.x), snapped.y, snapped.z))
            if k == 0:
                q_fronts[side] = list(row)
            q_ribs.append(row if side > 0 else list(reversed(row)))
        quarter_glazing.append(c.skin("Windscreen quarter glazing", q_ribs, "glass", smooth=True))
    c.live.append(join_meshes("QuarterPanes", quarter_glazing, c.group))

    # Watertight matte-black sealing apron closing front windscreen & quarter-pane base into cowl deck
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh_all = ext["canopy_bvh"]
    full_front_pts = (
        list(reversed(q_fronts[-1]))[:-1]
        + [tuple(c_bl.lerp(c_br, k / 10.0)) for k in range(11)]
        + q_fronts[1][1:]
    )
    apron_top, apron_mid, apron_bot = [], [], []
    for pt in full_front_pts:
        py = pt[1] - 0.006
        pz_t = pt[2] + 0.012
        ax_t = abs(pt[0])
        h_can_t, _, _, _ = canopy_bvh_all.ray_cast(Vector((0.0, py, pz_t)), Vector((1.0, 0.0, 0.0)), 0.50)
        if h_can_t is not None:
            ax_t = min(ax_t, float(h_can_t.x) - 0.004)
        px_t = math.copysign(max(0.0, ax_t), pt[0]) if abs(pt[0]) > 1e-4 else 0.0

        # Shoulder lip hugging the exact windscreen/quarter-pane bottom edge so oblique
        # forward/up leans never see a sliver between the glazing foot and cowl deck.
        py_m = pt[1] - 0.004
        pz_m = pt[2] + 0.001
        ax_m = abs(pt[0]) + 0.006
        h_can_m, _, _, _ = canopy_bvh_all.ray_cast(Vector((0.0, py_m, pz_m)), Vector((1.0, 0.0, 0.0)), 0.50)
        if h_can_m is not None:
            ax_m = min(ax_m, float(h_can_m.x) - 0.004)
        else:
            ax_m = min(ax_m, fuselage_outer_x(py_m, pz_m, fuse_bvh) - 0.014)
        px_m = math.copysign(max(0.0, ax_m), pt[0]) if abs(pt[0]) > 1e-4 else 0.0

        zb = pt[2] - 0.105
        ox_b = fuselage_outer_x(py - 0.010, min(zb, 0.46), fuse_bvh) - 0.018
        px_b = math.copysign(min(abs(px_m), ox_b), px_m) if abs(px_m) > 1e-4 else 0.0
        apron_top.append((px_t, py, pz_t))
        apron_mid.append((px_m, py_m, pz_m))
        apron_bot.append((px_b, py - 0.014, zb))
    c.skin("Windscreen base sealing apron", [apron_top, apron_mid, apron_bot], "panel", thickness=0.006, smooth=True)

    # 3. Slim machined canopy arches (`Glazing flange*` in TOML)
    bow_prof = [
        (-0.0110, 0.0000), (0.0110, 0.0000),
        (0.0120, 0.0035), (0.0110, 0.0110),
        (0.0076, 0.0145), (0.0066, 0.0190),
        (0.0038, 0.0210), (-0.0038, 0.0210),
        (-0.0066, 0.0190), (-0.0076, 0.0145),
        (-0.0110, 0.0110), (-0.0120, 0.0035),
    ]
    rear_prof = [(u * 0.78, v * 0.80) for u, v in bow_prof]
    seal_prof = [(-0.0024, 0.0000), (0.0024, 0.0000), (0.0024, 0.0035), (-0.0024, 0.0035)]

    fore_bow = sample_hood_ring(BOW_Y, hood_bvh, count=37)
    rear_bow = sample_hood_ring(REAR_HOOD_Y + 0.015, hood_bvh, count=37)
    front_foot = sample_hood_ring(FRONT_FOOT_Y - 0.004, ws_bvh, count=37)
    shadows = []

    for bow, prof, screw_indices, bow_y in (
        (fore_bow, bow_prof, (3, 8, 13, 18, 23, 28, 33), BOW_Y),
        (rear_bow, rear_prof, (9, 18, 27), REAR_HOOD_Y + 0.015),
        (front_foot, rear_prof, (6, 18, 30), FRONT_FOOT_Y - 0.004),
    ):
        ctr = Vector((0.0, bow_y, 0.45))
        c.swept_section(
            "Glazing flange", bow, prof,
            lambda p, center=ctr: (center - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
        )
        shadows.append(c.tube("Canopy bow shadow", bow, .005, "frame", 3))
        seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.004 + Vector((0, 0.002, 0)) for p in bow]
        c.swept_section("Compression seal", seal_pts, seal_prof,
                        lambda p, center=ctr: (center - p).normalized(), "rubber", split_deg=35.0)
        for idx in screw_indices:
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * .020), .0028, tuple(in_n))
        depth = max(v for _, v in prof)
        for idx in range(2, len(bow) - 2, 2):
            if any(abs(idx - si) <= 1 for si in screw_indices):
                continue
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.rivet("Canopy bow rivet", tuple(p + in_n * (depth - .0002)), tuple(in_n), .0019, "frame")

    c.live.append(join_meshes("CabinShadowCanopy", shadows, c.group))

    # Sliding canopy sill rails stopped strictly at bow_y = +0.170 (`hood_rings` only!)
    sill_prof = [
        (-0.0095, 0.000), (0.000, 0.000), (0.0095, 0.000),
        (0.0105, 0.004), (0.0095, 0.012), (0.0055, 0.015),
        (0.000, 0.015), (-0.0055, 0.015), (-0.0095, 0.012),
        (-0.0105, 0.004),
    ]
    for i in (0, 36):
        side = 1 if i == 0 else -1
        pts = [r[i] for r in hood_rings]
        c.swept_section(
            "Sliding rail web", pts, sill_prof,
            lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.50)).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        track_pts = [(p[0] - side * 0.006, p[1], p[2] + 0.003) for p in pts]
        c.tube("Canopy slide track", track_pts, .0055, "steel", 3)
        for p in pts[4:-4:8]:
            c.screw((p[0] - side * 0.013, p[1], p[2] + 0.002), .0028, (-side, 0, 1))

        # Fixed forward windscreen quarter sill along y in [+0.170, +0.490]
        # (Real Hawker bubbletop quarter-lights are unobstructed Perspex — no diagonal chord bar.)
        ws_pts = [r[i] for r in ws_rings]
        c.swept_section(
            "Windscreen quarter sill", ws_pts, [(u * 0.82, v * 0.80) for u, v in sill_prof],
            lambda _p, s=side: Vector((-s * 0.80, 0.0, -0.55)).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )

    # Interior rear-view mirror mounted cleanly under bow_y=+0.890 top arch (strictly clear of sightline!)
    c.rod("Mirror stem", (0.0, BOW_Y + .002, .824), (0.0, BOW_Y - .014, .788), .0050, "steel", 12)
    c.box("Mirror housing", (0.0, BOW_Y - .016, .784), (.092, .022, .034), "frame", .007)
    c.box("Mirror glass", (0.0, BOW_Y - .028, .784), (.082, .006, .026), "mirror", .003)


# ---------------------------------------------------------------------------
# Stepped RAF Blind-Flying Panel, Napier Sabre IIA Gauges & Mk II Reflector Sight
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: TyphoonShowcaseCockpit) -> None:
    dy = COCKPIT_DY
    # 1. Main Instrument Panel Carrier + Crinkle Panel Face (`TyphoonCockpitPanelFace`!)
    c.plate("Instrument panel carrier", PANEL_XZ, .326 + dy, .024, "panel", .004)
    face_verts = [(x, .323 + dy + (z - .202) * 0.070, z) for x, z in PANEL_XZ]
    c.mesh("Instrument panel face", face_verts, [tuple(range(len(PANEL_XZ)))], "panel_face")

    # Padded black rubber anti-glare rolled brow over panel arch
    brow = [(x, .316 + dy, z + .004) for x, z in PANEL_XZ[2:]]
    c.tube("Padded rolled brow", brow, .011, "rubber", 4)

    # Under-panel bare alloy horizontal grab/cross-tube (`3276177313_`) + central red emergency release T-handle
    c.rod("Under-panel cross tube", (-.332, .292 + dy, .206), (.332, .292 + dy, .206), .010, "alloy", 16)
    for sx in (-.325, -.145, .145, .325):
        c.box("Cross tube saddle", (sx, .308 + dy, .206), (.022, .028, .026), "frame", .003)
    c.rod("Under-panel emergency stem", (0.0, .282 + dy, .206), (0.0, .258 + dy, .196), .005, "steel", 10)
    c.rod("Under-panel T-handle", (-.026, .258 + dy, .196), (.026, .258 + dy, .196), .0065, "red", 12)

    # 2. Centered Shock-Mounted RAF Standard 6-Pack Blind-Flying Panel (`x = 0.0`)
    blind_xz = [
        (-.156, .304), (.156, .304), (.156, .512), (.132, .534),
        (-.132, .534), (-.156, .512),
    ]
    c.plate("Shock-mounted blind-flying panel", blind_xz, .308 + dy, .018, "blind", .005)
    for x, z in ((-.142, .316), (.142, .316), (.124, .518), (-.124, .518)):
        c.disk("Resilient mounting washer", (x, .305 + dy, z), .0075, .007, "rubber", 16)
        c.screw((x, .299 + dy, z), .0032)

    # 3. Full RAF Typhoon Mk Ib / Napier Sabre IIA Instrument Suite (>= 9 mm bezel clearance!)
    gauges = (
        # Standard Centered RAF Blind-Flying 6-Pack (y=0.304+dy)
        ("Airspeed", -.104, .466, .041, "needle", "black"),
        ("Horizon", 0.000, .474, .043, "horizon", "black"),
        ("Climb", .104, .466, .037, "needle", "black"),
        ("Altitude", -.104, .364, .040, "needle", "black"),
        ("Direction", 0.000, .368, .042, "card", "black"),
        ("Turn", .104, .364, .037, "needle", "black"),
        # Starboard Napier Sabre IIA Engine & Fuel Group (y=0.322+dy)
        ("Rpm", .194, .494, .036, "needle", "black"),
        ("Boost", .278, .456, .033, "needle", "black"),
        ("Coolant", .194, .404, .033, "needle", "bakelite_brown"),
        ("OilTemp", .276, .366, .030, "needle", "bakelite_brown"),
        ("Fuel", .194, .314, .033, "needle", "bakelite_brown"),
        # Port Utility & Mk VIIIC Oxygen Group (y=0.322+dy)
        ("Clock", -.244, .418, .026, None, "black"),
        ("AirPressure", -.214, .336, .025, None, "bakelite_brown"),
        ("OxygenAlt", -.234, .258, .020, None, "black"),
        ("OxygenSupply", -.178, .258, .020, None, "black"),
    )
    for name, x, z, r, action, bmat in gauges:
        y = (.304 if -.156 < x < .156 and z >= .304 else .322) + dy
        c.instrument(name, x, y, z, r, action, bezel_mat=bmat)

    c.placard_front("Oxygen", -.206, .299 + dy, .225, .078, .030)

    # Altimeter 1000-ft sub-dial & live thousands needle
    c.face("Altimeter thousands inset", (-.104, .294 + dy, .348), .013, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.104, .290 + dy, .348), .013, .0009)

    # Live SlipBall seated in Turn & Slip curved raceway
    c.live.append(c.disk("SlipBall", (.104, .291 + dy, .346), .0038, .005, "ink", 18))

    # 4. Circular Hawker Undercarriage Indicator Dial (port upper dash) + live Gear lamps
    ux, uy, uz = -.208, .322 + dy, .504
    c.instrument("Undercarriage", ux, uy, uz, .025, None, bezel_mat="black")
    for lx, lz, name, mat_k in (
        (ux - .011, uz - .007, "GearDownLeft", "green"),
        (ux, uz + .009, "GearUp", "red"),
        (ux + .011, uz - .007, "GearDownRight", "green"),
    ):
        c.live.append(c.disk(name, (lx, uy - .008, lz), .0042, .004, mat_k, 16))
        c.disk("Gear lamp rim", (lx, uy - .006, lz), .0058, .003, "steel", 14)

    # 5. Vertical Linear Flap Indicator Strip (`-0.172, 0.440`) with live linear `NeedleFlap`
    fx, fy, fz = -.172, .322 + dy, .440
    c.box("Flap strip housing", (fx, fy - .002, fz), (.028, .010, .074), "black", .002)
    c.placard_front("Flap", fx, fy - .008, fz, .022, .068)
    c.covers.append(c.flat_mesh(
        "Flap strip glass",
        [(fx - .011, fy - .014, fz - .034), (fx + .011, fy - .014, fz - .034),
         (fx + .011, fy - .014, fz + .034), (fx - .011, fy - .014, fz + .034)],
        [(0, 1, 2, 3)], "glass",
    ))
    c.live.append(c.box("NeedleFlap", (fx - .003, fy - .011, fz + .022), (.014, .003, .0032), "ink", .0006))

    # 6. Starboard Vertical Edgewise `OilPressure` Ribbon Gauge + Fuel/Power Warning Lamps
    ox, oy, oz = .268, .322 + dy, .292
    c.box("Oil strip housing", (ox, oy - .002, oz), (.028, .010, .062), "black", .002)
    c.placard_front("OilPressure", ox, oy - .008, oz, .022, .056)
    c.covers.append(c.flat_mesh(
        "Oil strip glass",
        [(ox - .011, oy - .014, oz - .028), (ox + .011, oy - .014, oz - .028),
         (ox + .011, oy - .014, oz + .028), (ox - .011, oy - .014, oz + .028)],
        [(0, 1, 2, 3)], "glass",
    ))

    for wz, wname, wcol, wlbl in (
        (.354, "Fuel pressure warning lamp", "red", "WarnFuel"),
        (.308, "Power failure warning lamp", "amber", "WarnPower"),
    ):
        c.disk(f"{wname} bezel", (.322, .316 + dy, wz), .0095, .007, "steel", 16)
        c.disk(wname, (.322, .311 + dy, wz), .0065, .006, wcol, 16)
        c.placard_front(wlbl, .322, .315 + dy, wz - .019, .036, .014)

    # 7. Typhoon Mk Ib MN526 Data & Limits Plate (bottom center above cross-tube)
    c.placard_front("Limits", 0.0, .314 + dy, .265, .092, .022)

    # 8. 4x20mm Hispano / RP-3 Rocket Armament Control Panel (lower port sub-panel)
    c.box("Armament control housing", (-.292, .312 + dy, .276), (.076, .028, .078), "frame", .005)
    c.placard_front("Armament", -.292, .296 + dy, .302, .070, .022)
    c.disk("Armament master ring", (-.312, .297 + dy, .266), .0070, .006, "steel", 14)
    c.rod("Armament master toggle", (-.312, .295 + dy, .266), (-.312, .282 + dy, .274), .0030, "red", 10)
    c.tube("Armament switch guard", [
        (-.320, .298 + dy, .256), (-.320, .282 + dy, .256), (-.304, .282 + dy, .256), (-.304, .298 + dy, .256),
    ], .0016, "steel", 2)
    c.disk("RP-3 salvo knob base", (-.272, .296 + dy, .266), .012, .010, "black", 18)
    c.box("RP-3 salvo pointer", (-.272, .289 + dy, .266), (.020, .006, .005), "alloy", .001)
    c.disk("Armament live lamp", (-.292, .296 + dy, .252), .0048, .005, "red", 14)

    # 9. Twin Magneto Switches & Coffman Cartridge Starter Button
    c.box("Ignition switch plate", (-.104, .318 + dy, .246), (.096, .016, .048), "frame", .004)
    c.placard_front("Ignition", -.104, .308 + dy, .260, .080, .022)
    for mx in (-.132, -.102):
        c.disk("Magneto switch boss", (mx, .308 + dy, .236), .006, .008, "black", 14)
        c.rod("Magneto toggle", (mx, .304 + dy, .236), (mx, .291 + dy, .242), .0025, "steel", 10)
    c.disk("Starter button rim", (-.072, .308 + dy, .236), .009, .009, "brass", 16)
    c.disk("Starter button cap", (-.072, .301 + dy, .236), .0065, .008, "black", 16)

    # 10. Fuel Tank Selector Cock (lower starboard panel)
    c.box("Tank selector backing", (.140, .312 + dy, .244), (.102, .028, .062), "frame", .005)
    c.placard_front("Tank", .140, .296 + dy, .264, .086, .027)
    c.disk("Tank selector boss", (.140, .295 + dy, .232), .015, .016, "black", 20)
    c.strip("Tank selector lever", (.126, .285 + dy, .226), (.158, .285 + dy, .238), .007, .007, "brass")

    # 11. Horizontal Face-Up RAF P8 Magnetic Compass in Floor/Crossbar Cradle (`3276177313_`)
    # Tilted -72 deg about X so dial faces upward toward pilot knees & eye with live CompassCard spin!
    p8_tilt = -math.radians(72.0)
    p8_ctr = Vector((0.0, .208 + dy, .126))
    p8_n = Vector((0.0, -math.cos(math.radians(72.0)), math.sin(math.radians(72.0)))).normalized()
    p8_up = Vector((0.0, math.sin(math.radians(72.0)), math.cos(math.radians(72.0)))).normalized()
    # Solid cradle pedestal from center floor beam up to P8 bowl (0 mm floating gap!)
    c.rod("Compass pedestal post", (0.0, .195 + dy, -.228), (0.0, .208 + dy, .105), .016, "frame", 14)
    c.box("Compass cradle ring", (0.0, .212 + dy, .112), (.110, .098, .024), "frame", .006, rotation=(p8_tilt, 0, 0))
    for side in (-1, 1):
        c.rod("Compass cradle strut", (side * .048, .245 + dy, .135), (side * .048, .292 + dy, .206), .0055, "steel", 10)
    c.disk("P8 compass bowl", tuple(p8_ctr - p8_n * .018), .050, .038, "black", 32, tuple(p8_n))
    bezel_pts = [
        tuple(p8_ctr + p8_n * .003 + Vector((math.cos(math.tau * i / 36) * .047, 0, 0))
              + p8_up * (math.sin(math.tau * i / 36) * .047))
        for i in range(37)
    ]
    c.tube("P8 compass grid bezel", bezel_pts, .0052, "steel", 2)
    cc_obj = c.face("CompassCard", tuple(p8_ctr + p8_n * .004), .041, "Compass")
    cc_obj.rotation_euler = (p8_tilt, 0.0, 0.0)
    c.live.append(cc_obj)
    c.covers.append(c.face_oriented("Compass glass", tuple(p8_ctr + p8_n * .008), .042, p8_n, p8_up))
    c.strip("Compass lubber index", tuple(p8_ctr + p8_n * .006 + p8_up * .030),
            tuple(p8_ctr + p8_n * .006 + p8_up * .040), .0025, .0025, "ink")

    # 12. Signature Heavy Black Hawker Tubular Gunsight Crossbar & Forward Coaming Stays
    # Real MN235 & IL-2 photos show the curved tubular crossbar braced ONLY forward/down into
    # the lower coaming bulkhead strictly below the windscreen glass (never rising across glass).
    arch_pts = []
    for k in range(21):
        t = -1.0 + 2.0 * k / 20.0
        ax = t * 0.312
        ay = 0.258 + dy + 0.036 * (t * t)
        az = 0.596 - 0.114 * (abs(t) ** 2.1)
        arch_pts.append((ax, ay, az))
    c.tube("Hawker windscreen crash arch", arch_pts, .0145, "tubular", 4)
    for side in (-1, 1):
        # Short forward stays bracing the crossbar into the forward coaming deck strictly below glass
        a_lo = (side * .076, .260 + dy, .592)
        a_fwd = (side * .095, .375 + dy, .556)
        c.rod("Hawker crossbar forward stay", a_lo, a_fwd, .0080, "tubular", 14)
        c.disk("Crash arch gusset collar", a_lo, .016, .020, "frame", 14, (1, 0, 0))
        c.box("Crossbar stay foot", a_fwd, (.024, .024, .022), "frame", .003)
        # Side arch foot anchored squarely into forward coaming / upper sill corner
        c.box("Crash arch foot", (side * .312, .294 + dy, .482), (.030, .036, .034), "frame", .004)

    # 13. RAF Mk II Reflector Gunsight Clamped onto Crash-Arch Crest (Forward of Bow!)
    c.disk("Mk II arch clamp collar", (0.0, .258 + dy, .596), .0185, .048, "frame", 20, (1, 0, 0))
    for bx in (-.018, .018):
        c.disk("Sight clamp bolt", (bx, .240 + dy, .596), .0042, .005, "alloy", 6, (0, 1, 0))
    c.rod("Mk II sight pedestal", (0.0, .258 + dy, .596), (0.0, .262 + dy, .616), .013, "tubular", 16)
    c.disk("Mk II reflector body", (0.0, .264 + dy, .608), .033, .050, "black", 32, (0, 0, 1))
    c.disk("Mk II range knurl ring", (0.0, .264 + dy, .622), .036, .010, "brass", 28, (0, 0, 1))
    c.disk("Mk II base knurl wheel", (.038, .264 + dy, .608), .012, .008, "brass", 18, (1, 0, 0))
    c.disk("Mk II collimator rim", (0.0, .264 + dy, .634), .027, .007, "brass", 28, (0, 0, 1))
    c.disk("Mk II projector lens", (0.0, .264 + dy, .636), .022, .004, "refl_edge", 28, (0, 0, 1))
    c.disk("Mk II dimmer knob", (-.038, .264 + dy, .608), .010, .012, "brass", 16, (1, 0, 0))
    c.placard_front("Sight", 0.0, .228 + dy, .604, .058, .021)
    c.box("Mk II forehead crash pad", (0.0, .228 + dy, .624), (.074, .016, .018), "leather", .006, smooth=True)
    c.tube("Mk II sight power lead", [
        (.032, .264 + dy, .602), (.046, .282 + dy, .592), (.054, .312 + dy, .572),
    ], .0030, "rubber", 2)

    # 45-degree raked ReflectorPane centered at (0.000, 0.952, 0.660) — cleanly forward of bow y=+0.890!
    refl_pane = [
        (-.060, .200 + dy, .628), (.060, .200 + dy, .628),
        (.060, .264 + dy, .692), (-.060, .264 + dy, .692),
    ]
    c.pane("ReflectorPane", refl_pane)
    rn = (Vector(refl_pane[1]) - Vector(refl_pane[0])).cross(Vector(refl_pane[3]) - Vector(refl_pane[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0038) for p in refl_pane]
    c.mesh("Reflector glass edge", [*refl_pane, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        px = side * .062
        c.strip("Mk II reflector post", (px, .199 + dy, .625), (px, .265 + dy, .694), .0072, .0090, "tubular")
        c.rod("Mk II post foot", (px, .202 + dy, .626), (side * .032, .260 + dy, .616), .0050, "steel", 10)
        c.disk("Mk II clamp screw", (px + side * .0045, .232 + dy, .660), .0045, .0045, "steel", 12, (1, 0, 0))


# ---------------------------------------------------------------------------
# Port & Starboard Hawker Tubular-Mounted Controls (Throttle, Hydraulics, Radio, Oxygen)
# ---------------------------------------------------------------------------


def build_sidewall_controls(c: TyphoonShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    dy = COCKPIT_DY

    def wall_anchor_x(side: int, y: float, z: float) -> float:
        ox = fuselage_outer_x(y, max(-0.20, min(0.42, z)), fuse_bvh)
        return side * min(0.354, ox - 0.026)

    # ==================== PORT SIDEWALL CONTROLS (-X) ====================

    # 1. Curved Semicircular Hawker Throttle / Prop / Mixture Quadrant (y = +0.785, x ~ -0.300)
    qx, qy, qz = -.298, .065 + dy, .195
    quad_parts = [c.box("Port quadrant chassis", (qx, qy, qz), (.100, .210, .092), "frame", .009)]
    for my in (-.020 + dy, .145 + dy):
        quad_parts.append(c.rod("Quadrant wall mount", (qx, my, qz), (wall_anchor_x(-1, my, qz), my, qz), .0085, "tubular", 10))
    c.placard_console("Power", -.286, .148 + dy, .244, .090, .026, side=-1, slope_deg=0.0, along_y=False)

    lever_specs = (
        (-.322, .112 + dy, .348, "black", "Throttle", "ThrottleLever"),
        (-.295, .072 + dy, .326, "alloy", "PropPitch", "PropLever"),
        (-.270, .042 + dy, .302, "red", "Mixture", "MixtureLever"),
    )
    for lx, ly_tip, lz_tip, grip_mat, lname, anim_name in lever_specs:
        quad_parts.append(c.box("Quadrant slot cheek", (lx, qy - .010, qz + .046), (.012, .128, .010), "black", .002))
        arm_parts = [c.tube(
            f"{lname} lever arm",
            [(lx, qy, qz), (lx, qy - .004, qz + .075), (lx, ly_tip, lz_tip), (lx, ly_tip, lz_tip + .009)],
            .0065, "steel", 3,
        )]
        if lname == "Throttle":
            arm_parts.append(c.rod("Throttle grip cylinder", (lx - .026, ly_tip, lz_tip), (lx + .026, ly_tip, lz_tip), .0135, "rubber", 22))
            arm_parts.append(c.disk("Throttle grip endcap", (lx + .028, ly_tip, lz_tip), .012, .005, "brass", 16, (1, 0, 0)))
            arm_parts.append(c.disk("Throttle R/T button", (lx - .028, ly_tip, lz_tip), .006, .005, "red", 12, (1, 0, 0)))
        else:
            arm_parts.append(c.knob_sculpted(f"{lname} grip knob", lx, ly_tip, lz_tip, .011, .013, .011, grip_mat))
        c.animated_specs.append((anim_name, arm_parts, (lx, qy, qz), None))
    quad_parts.append(c.rod("Quadrant friction axle", (qx, qy, qz + .012), (-.236, qy, qz + .012), .007, "steel", 14))
    quad_parts.append(c.disk("Quadrant friction wheel", (-.234, qy, qz + .012), .020, .012, "black", 24, (1, 0, 0)))
    join_meshes("Port throttle quadrant", quad_parts, c.group)

    # 2. Forward Port Hydraulic Selector Bank (`GearLever`, `FlapLever` + Radiator Gate)
    hx, hy, hz = -.294, .248 + dy, .122
    hyd_parts = [
        c.box("Hydraulic selector housing", (hx, hy, hz), (.094, .134, .076), "black", .008),
        c.rod("Hydraulic wall mount", (hx, hy, hz), (wall_anchor_x(-1, hy, hz), hy, hz), .0085, "tubular", 10),
    ]
    c.placard_console("Hydraulic", hx + .004, hy + .046, hz + .041, .086, .025, side=-1, slope_deg=0.0, along_y=False)
    for ly, lmat, anim in ((.202 + dy, "red", "GearLever"), (.238 + dy, "alloy", "FlapLever"), (.272 + dy, "black", None)):
        arm = [
            c.strip("Hydraulic selector arm", (hx - .010, ly, hz + .015), (hx + .034, ly - .012, hz + .082), .009, .008, "steel"),
            c.knob_sculpted("Hydraulic selector knob", hx + .036, ly - .014, hz + .085, .010, .010, .010, lmat),
        ]
        if anim is not None:
            c.animated_specs.append((anim, arm, (hx - .010, ly, hz + .015), None))
        else:
            hyd_parts.extend(arm)
    join_meshes("Hydraulic selector bank", hyd_parts, c.group)
    for j in range(3):
        c.tube("Hydraulic selector pipe", [
            (hx - .016, hy + .060, hz - .012 + j * .014),
            (hx - .022, 1.120, hz - .025 + j * .014),
            (hx - .020, 1.224, hz - .025 + j * .014),
        ], .0038, "copper", 2)

    # 3. Animated Elevator & Rudder Trim Wheel Assembly (y = +0.552, x = -0.312)
    tx, ty, tz = -.312, -.168 + dy, .136
    c.box("Trim gearbox housing", (tx, ty, tz), (.074, .196, .084), "frame", .009)
    c.rod("Trim gearbox wall mount", (tx, ty, tz), (wall_anchor_x(-1, ty, tz), ty, tz), .0085, "tubular", 10)
    c.placard_console("Trim", tx + .004, ty + .062, tz + .045, .072, .022, side=-1, slope_deg=0.0, along_y=False)
    for wy, wr, wname in ((-.210 + dy, .048, "ElevatorTrimWheel"), (-.116 + dy, .032, "RudderTrimWheel")):
        wx = -.268
        ring_pts = [(wx, wy + wr * math.cos(math.tau * i / 28), tz + .012 + wr * math.sin(math.tau * i / 28))
                    for i in range(29)]
        w_parts = [
            c.tube("Scalloped trim wheel", ring_pts, .0075, "black", 2),
            c.rod("Trim wheel axle", (tx, wy, tz + .012), (wx + .010, wy, tz + .012), .010, "steel", 14),
        ]
        for k in range(4):
            a = math.tau * k / 4.0
            w_parts.append(c.rod("Trim wheel spoke", (wx, wy, tz + .012),
                                 (wx, wy + wr * math.cos(a), tz + .012 + wr * math.sin(a)), .0040, "steel", 8))
        c.animated_specs.append((wname, w_parts, (wx, wy, tz + .012), None))

    # 4. Emergency Hydraulic Handpump
    c.rod("Emergency handpump barrel", (-.336, -.240 + dy, -.120), (-.314, -.120 + dy, .045), .014, "steel", 16)
    c.rod("Emergency handpump rod", (-.314, -.120 + dy, .045), (-.296, -.072 + dy, .148), .008, "alloy", 12)
    c.rod("Handpump T-grip", (-.316, -.072 + dy, .150), (-.270, -.072 + dy, .150), .011, "black", 16)

    # 5. Emergency Hood Jettison Handle + Port UV Lamp along lowered upper sill longeron (0.410)
    j_parts = [
        c.box("Jettison handle bracket", (-.330, -.020 + dy, .410), (.028, .112, .024), "tubular", .004),
        c.rod("Jettison bracket mount", (-.330, -.020 + dy, .410), (wall_anchor_x(-1, -.020 + dy, .410), -.020 + dy, .410), .007, "frame", 8),
        c.strip("Hood jettison handle", (-.320, -.068 + dy, .412), (-.296, .022 + dy, .426), .012, .012, "red"),
        c.knob_sculpted("Jettison handle ball", -.294, .026 + dy, .428, .010, .010, .010, "red"),
    ]
    join_meshes("Hood jettison assembly", j_parts, c.group)
    c.placard_side("Jettison", -.314, -.020 + dy, .382, .084, .026, normal_x=1.0)
    c.box("Cockpit UV clamp", (-.322, .280 + dy, .445), (.028, .034, .028), "tubular", .002)
    c.disk("Cockpit UV lamp body", (-.306, .272 + dy, .439), .012, .024, "black", 14, (.6, .6, -.5))

    # ==================== STARBOARD SIDEWALL CONTROLS (+X) ====================

    # 1. T.R. 1143 VHF 4-Channel Radio Controller Box (y = +0.555, z = 0.255)
    rx, ry, rz = .306, -.165 + dy, .255
    rad_parts = [
        c.box("TR 1143 radio case", (rx, ry, rz), (.080, .142, .092), "black", .008),
        c.rod("Radio wall mount", (rx, ry, rz), (wall_anchor_x(1, ry, rz), ry, rz), .0085, "tubular", 10),
        c.box("TR 1143 face plate", (rx - .041, ry, rz), (.006, .128, .078), "panel", .002),
    ]
    join_meshes("TR 1143 radio assembly", rad_parts, c.group)
    c.tube("Radio braided harness", [
        (rx - .005, ry - .055, rz - .015), (rx + .018, ry - .140, rz - .090), (rx + .014, -.520 + dy, .060),
    ], .0050, "rubber", 3)
    c.placard_side("Radio", rx - .045, ry, rz + .022, .092, .028, normal_x=-1.0)
    for i in range(5):
        py = ry + .044 - i * .022
        c.disk("Radio button collar", (rx - .045, py, rz - .016), .0068, .005, "steel", 12, (1, 0, 0))
        c.disk("Radio preset button", (rx - .050, py, rz - .016), .0048, .007, "red" if i == 4 else "black", 12, (1, 0, 0))

    # 2. RP-3 / Bomb Selector & Upper Starboard Switch Bank (`3276997824_`, y = +0.755, z = 0.258)
    bx, by, bz = .306, .035 + dy, .258
    c.box("Bomb selector box", (bx, by, bz), (.072, .156, .076), "black", .007)
    c.rod("Bomb box wall mount", (bx, by, bz), (wall_anchor_x(1, by, bz), by, bz), .008, "tubular", 10)
    c.placard_side("BombSel", bx - .037, by, bz + .018, .098, .029, normal_x=-1.0)
    for i in range(4):
        sy = by + .048 - i * .032
        c.disk("Bomb switch collar", (bx - .037, sy, bz - .014), .0065, .005, "steel", 12, (1, 0, 0))
        c.rod("Bomb selector toggle", (bx - .039, sy, bz - .014), (bx - .054, sy, bz - .006), .0028, "alloy", 10)

    # 3. Cockpit Electrical & IFF Switch Box (y = +0.748, z = 0.132)
    ex, ey, ez = .298, .028 + dy, .132
    c.box("Electrical switch box", (ex, ey, ez), (.102, .218, .086), "black", .009)
    c.rod("Electrical box wall mount", (ex, ey, ez), (wall_anchor_x(1, ey, ez), ey, ez), .0085, "tubular", 10)
    c.placard_console("Electrical", ex - .004, ey + .082, ez + .046, .090, .026, side=1, slope_deg=0.0, along_y=False)
    for i in range(8):
        sx = ex - .025 + (i % 2) * .046
        sy = ey + .034 - (i // 2) * .038
        c.disk("Switch bezel nut", (sx, sy, ez + .045), .0078, .005, "steel", 14, (0, 0, 1))
        c.rod("Switch toggle", (sx, sy, ez + .048), (sx, sy - .007, ez + .068), .0030, "red" if i == 0 else "alloy", 10)
    c.disk("Panel dimmer knob", (ex - .046, ey + .068, ez + .004), .013, .012, "black", 18, (1, 0, 0))

    # 4. Forward Starboard Fuel Pressure Cock, Priming Pump & Hood Crank Console (`3276997824_`, y = +0.956)
    ox_x, ox_y, ox_z = .296, .236 + dy, .162
    c.box("Starboard priming console", (ox_x, ox_y, ox_z), (.092, .138, .094), "frame", .009)
    c.rod("Priming console mount", (ox_x, ox_y, ox_z), (wall_anchor_x(1, ox_y, ox_z), ox_y, ox_z), .0085, "tubular", 10)
    c.placard_side("FuelPressCock", ox_x - .047, ox_y - .016, ox_z + .018, .084, .032, normal_x=-1.0)
    c.disk("Fuel press cock wheel", (ox_x - .047, ox_y + .036, ox_z + .008), .017, .011, "brass", 20, (1, 0, 0))
    c.placard_console("Priming", ox_x - .004, ox_y, ox_z + .050, .092, .033, side=1, slope_deg=0.0, along_y=False)
    c.rod("Ki-Gass primer barrel", (.318, .200 + dy, -.120), (.298, .212 + dy, .092), .010, "brass", 16)
    c.disk("Ki-Gass primer knob", (.298, .212 + dy, .096), .014, .012, "black", 18, (0, 0, 1))
    # Corrugated RAF oxygen hose cleanly routed down from port dash along seat side (dark rubber)
    c.tube("Oxygen corrugated hose", [
        (-.206, .312 + dy, .225), (-.222, .160 + dy, .085), (-.244, -.040 + dy, .055), (-.264, -.260 + dy, .092),
    ], .0105, "rubber", 4)

    # 5. Starboard Sliding Hood Crank / Latch Handle along lowered upper sill longeron (0.410)
    hl_parts = [
        c.box("Hood latch gearbox", (.330, -.095 + dy, .410), (.028, .106, .026), "tubular", .004),
        c.rod("Hood latch wall mount", (.330, -.095 + dy, .410), (wall_anchor_x(1, -.095 + dy, .410), -.095 + dy, .410), .007, "frame", 8),
        c.strip("Sliding hood handle", (.316, -.095 + dy, .414), (.282, -.156 + dy, .426), .012, .012, "steel"),
        c.knob_sculpted("Sliding hood grip", .278, -.160 + dy, .428, .010, .012, .010, "black"),
    ]
    join_meshes("Sliding hood latch assembly", hl_parts, c.group)
    c.placard_side("HoodLatch", .314, -.095 + dy, .382, .082, .026, normal_x=-1.0)
    c.box("Cockpit UV clamp", (.322, .280 + dy, .445), (.028, .034, .028), "tubular", .002)
    c.disk("Cockpit UV lamp body", (.306, .272 + dy, .439), .012, .024, "black", 14, (-.6, .6, -.5))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: TyphoonShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    dy = COCKPIT_DY
    rings = []
    for y in (-0.60, -0.10, 0.37, 0.84, 1.20):
        ox = min(0.390, fuselage_outer_x(y, 0.34, fuse_bvh) - 0.024)
        z_s = hood_sill_z(y)
        rings.append([
            (ox, y, z_s), (.92 * ox, y, .08), (.55 * ox, y, -.23),
            (-.55 * ox, y, -.23), (-.92 * ox, y, .08), (-ox, y, z_s),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", PANEL_XZ, .344 + dy, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", ARMOUR_XZ, -.618 + dy, .011, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="typhoon_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "typhoon_cockpit_atlas.png")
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
            for key in ("crinkle", "bs283", "tubular", "frame", "rubber")
        }

        c = TyphoonShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_spaceframe(c, ext)
        build_canopy(c, ext)
        build_panel_and_sight(c)
        build_sidewall_controls(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_typhoon_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/typhoon-1b/model/typhoon-1b_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/typhoon-1b/model/typhoon-1b_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
