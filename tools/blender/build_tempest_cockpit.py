"""Build the showcase Hawker Tempest Mk V (Napier Sabre IIA/IIB) cockpit GLB; see spec 0016.

Refitted directly to the photoreal `tempest-v_lod0.glb` exterior BVHs
(`Canopy`, `CanopyHoodGlass`, `FuselageFront`, `FuselageCenter`, `FuselageRear`)
so the teardrop sliding bubble hood, flat laminated armoured windscreen, curved
Perspex quarter panes, forward anti-glare coaming/cowl deck, matte-black Hawker
tubular steel Warren-truss spaceframe, BS 381C No. 283 Grey-Green liner/sills,
raw aluminum heel-boards, and sloping aft armour bulkhead seal watertight with
zero exterior skin penetration and zero sky/ground gaps while keeping every live
node required by `TempestCockpit.cs` intact.

100% original procedural geometry, 512x512 PBR surface maps, and 2048x2048
British Air Ministry Napier Sabre IIA/IIB dial/stencil atlas (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
        --python-exit-code 1 --python tools/blender/build_tempest_cockpit.py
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
    from gunsight_geometry import DCushion, ggs_mk2d_assembly  # noqa: E402


# ---------------------------------------------------------------------------
# 2048x2048 British Air Ministry Hawker Tempest Mk V (Sabre IIA/IIB) Dial & Placard Atlas
# Calibrated 1:1 to TempestCockpit.cs & AP 2458C Fig. 1 instrument suite.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "tempest-v"
ART_PX = 512

# (title, unit, marks, angles_cw_from_12, minor_divisions)
TEMPEST_DIALS: dict[str, tuple] = {
    # TempestCockpit.cs: AirspeedMarks 40..480 MPH -> AirspeedAngles -144..+150
    "Airspeed": (
        "AIRSPEED", "M.P.H.",
        (40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480),
        (-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150),
        4,
    ),
    "Horizon": ("", "", (), (), 1),
    # TempestCockpit.cs: Linear(fpm, -3000, 3000, -135, 135)
    "Climb": (
        "RATE OF CLIMB", "1000 FT/MIN",
        ("3", "2", "1", "0", "1", "2", "3"),
        (-135, -90, -45, 0, 45, 90, 135),
        5,
    ),
    # TempestCockpit.cs: NeedleAltitude (1000 ft/rev) + coaxial NeedleAltitudeThousands (10000 ft/rev)
    "Altitude": ("ALTITUDE", "FEET x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "Direction": ("", "", (), (), 1),
    "Turn": ("TURN & BANK", "L             R", (), (), 1),
    "Compass": (
        "", "",
        ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"),
        tuple(range(0, 360, 30)),
        3,
    ),
    # TempestCockpit.cs: Linear(rpm, 0, 3700, -135, 135) (Sabre IIA/IIB!)
    "Rpm": (
        "ENGINE SPEED", "R.P.M. x100",
        (0, 5, 10, 15, 20, 25, 30, 35, 37),
        tuple(-135.0 + 270.0 * v / 37.0 for v in (0, 5, 10, 15, 20, 25, 30, 35, 37)),
        5,
    ),
    # TempestCockpit.cs: Linear(boostPsi, -4, 20, -135, 135)
    "Boost": (
        "BOOST", "LB / SQ IN",
        ("-4", "0", "+4", "+8", "+12", "+16", "+20"),
        tuple(range(-135, 136, 45)),
        4,
    ),
    # TempestCockpit.cs: Linear(coolantC, 0, 150, -135, 135)
    "Coolant": (
        "RADIATOR TEMP", "°C",
        (0, 30, 60, 90, 120, 150),
        (-135, -81, -27, 27, 81, 135),
        3,
    ),
    # TempestCockpit.cs: Linear(oilC, 0, 120, -135, 135)
    "OilTemp": (
        "OIL TEMP", "°C",
        (0, 20, 40, 60, 80, 100, 120),
        tuple(range(-135, 136, 45)),
        2,
    ),
    # TempestCockpit.cs: Linear(76 * fraction, 0, 76, -135, 135) (76-gal main tank!)
    "Fuel": (
        "MAIN FUEL", "IMP GAL",
        (0, 15, 30, 45, 60, 76),
        tuple(-135.0 + 270.0 * v / 76.0 for v in (0, 15, 30, 45, 60, 76)),
        3,
    ),
    "OilPressure": (
        "OIL PRESS", "LB / SQ IN",
        (0, 30, 60, 90, 120),
        (-135, -67.5, 0, 67.5, 135),
        3,
    ),
    "BrakeAir": (
        "BRAKE AIR", "LB / SQ IN",
        (0, 100, 200, 300, 400),
        (-135, -67.5, 0, 67.5, 135),
        4,
    ),
    "WingFuel": (
        "WING TANKS", "IMP GAL",
        (0, 10, 20, 30, 40),
        (-135, -67.5, 0, 67.5, 135),
        4,
    ),
    "Volts": ("VOLTS", "24V D.C.", (0, 10, 20, 30), (-135, -45, 45, 135), 5),
    "OxygenGauge": ("OXYGEN", "LB / SQ IN", (0, 50, 100, 150, 200), (-135, -67.5, 0, 67.5, 135), 5),
    "OxygenAlt": ("DELIVERY", "ALT ×1000 FT", (0, 10, 20, 30, 40), (-135, -67.5, 0, 67.5, 135), 5),
    "OxygenSupply": ("OXYGEN", "SUPPLY AVAIL", (0, 50, 100, 150, 200), (-135, -67.5, 0, 67.5, 135), 5),
    "Undercarriage": ("UNDERCARRIAGE", "UP   ·   DOWN", (), (), 1),
    "Flap": ("FLAPS", "0  ·  80°", (), (), 1),
    "CompassCardHolder": ("", "", (), (), 1),
}

TEMPEST_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(126, 158, (198, 46, 36))],
    "Rpm": [(47, 84, (58, 152, 68)), (84, 118, (214, 166, 44)), (118, 135, (198, 46, 36))],
    "Boost": [(-90, -11, (58, 152, 68)), (-11, 34, (214, 166, 44)), (34, 135, (198, 46, 36))],
    "Coolant": [(-9, 63, (58, 152, 68)), (63, 95, (214, 166, 44)), (95, 135, (198, 46, 36))],
    "OilTemp": [(-45, 56, (58, 152, 68)), (56, 90, (214, 166, 44)), (90, 135, (198, 46, 36))],
    "Fuel": [(-135, -92, (198, 46, 36))],
    "WingFuel": [(-135, -95, (198, 46, 36))],
    "OilPressure": [(-135, -67.5, (198, 46, 36)), (0, 90, (58, 152, 68))],
    "BrakeAir": [(-30, 65, (58, 152, 68))],
    "OxygenGauge": [(-135, -95, (198, 46, 36)), (-45, 135, (56, 138, 186))],
    "OxygenAlt": [(-135, -95, (198, 46, 36)), (-45, 135, (176, 184, 166))],
    "OxygenSupply": [(-135, -95, (198, 46, 36)), (-45, 135, (176, 184, 166))],
}

AM_CODES: dict[str, str] = {
    "Airspeed": "A.M. 6A/1587",
    "Altitude": "A.M. 6A/1537",
    "Climb": "A.M. 6A/942",
    "Turn": "A.M. 6A/675",
    "Rpm": "A.M. 6A/1401",
    "Boost": "A.M. 6A/1318",
    "Coolant": "A.M. 6A/1472",
    "OilTemp": "A.M. 6A/1480",
    "Fuel": "A.M. 6A/1504",
    "WingFuel": "A.M. 6A/1509",
    "OilPressure": "A.M. 6A/1190",
    "BrakeAir": "A.M. 6A/835",
    "OxygenGauge": "A.M. 6D/491",
}

STATIC_POINTERS: dict[str, float] = {
    "OilPressure": 34.0,
    "BrakeAir": 16.0,
    "WingFuel": 62.0,
    "Volts": 96.0,
    "OxygenGauge": 46.0,
    "OxygenAlt": 28.0,
    "OxygenSupply": 62.0,
}

# Authentic matte Air Ministry etched plates (no bright arcade yellow/cyan stickers; AP 2458C Fig. 1-3)
TEMPEST_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Sight": ("G.G.S. MK IID", "RANGE · SPAN · DIMMER", 3.2, "dark"),
    "FuelLamp": ("FUEL PRESS", "WARNING", 3.2, "dark"),
    "PowerLamp": ("POWER FAIL", "WARNING", 3.2, "dark"),
    "Armament": ("4×20mm HISPANO MK V", "SAFE · GUNS · CAMERA", 4.09, "dark"),
    "Power": ("THROTTLE · PROP", "S/CHARGER · CUT-OUT", 3.4, "dark"),
    "Hydraulic": ("HYDRAULICS", "U/C · FLAPS · RAD FLAP", 3.4, "dark"),
    "Trim": ("TRIMMING TABS", "ELEVATOR / RUDDER", 3.4, "dark"),
    "Radio": ("T.R. 1143  V.H.F.", "A   B   C   D   OFF", 3.2, "dark"),
    "Electrical": ("ELECTRICAL & FUSES", "NAV · INST · PITOT · IFF", 3.4, "dark"),
    "Oxygen": ("OXYGEN REG. MK VIIIC", "DELIVERY · SUPPLY", 3.4, "dark"),
    "Tank": ("FUEL COCKS", "MAIN · WING · DROP", 4.0, "dark"),
    "Starting": ("SABRE IIA/IIB START", "COFFMAN · MAGS · COIL", 4.2, "dark"),
    "Jettison": ("HOOD JETTISON", "PULL HANDLE", 3.6, "red"),
    "CanopyCrank": ("HOOD WINDING CRANK", "OPEN  ·  LOCKED", 3.4, "dark"),
    "DataCard": ("SABRE IIA · TEMPEST V", "BOOST +9 · 3700 RPM", 2.4, "dark"),
    "Dimmer": ("INST · SIGHT · COMP", "DIMMERS · SPARE BULBS", 4.4, "dark"),
    "Limits": ("TEMPEST V  SABRE IIA", "VMAX 540 · GEAR 190", 4.2, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(TEMPEST_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(TEMPEST_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_tempest_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase RAF Tempest Mk V (Sabre IIA/IIB) dial & placard atlas."""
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

    for idx, (name, spec) in enumerate(TEMPEST_DIALS.items()):
        rng = random.Random(idx * 149 + 731)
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
        ink = (240, 236, 204)
        muted = (172, 172, 150)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(50, 54, 50), width=2)

        for a0, a1, col in TEMPEST_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=9)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            fsize = 34 if len(marks) <= 7 else (28 if len(marks) <= 10 else 24)
            num_r = 152 if len(marks) <= 10 else 158
            draw.text(dial_pt(angle, num_r), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "Compass"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle and divisions > 1:
                    sub_divs = 2 if (name == "Rpm" and j == len(angles) - 2) else divisions
                    for k in range(1, sub_divs):
                        sub = angle + (end - angle) * k / sub_divs
                        is_half = (sub_divs % 2 == 0 and k == sub_divs // 2)
                        r_in = 198 if is_half else 208
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=4 if is_half else 3,
                        )

        # Extra 500 MPH red end-tick on RAF Tempest ASI (past 480 at +150 deg)
        if name == "Airspeed":
            draw.line((dial_pt(161, 224), dial_pt(161, 192)), fill=(198, 46, 36), width=6)

        if name not in {"Horizon", "Direction", "Compass"}:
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
            draw.arc((88, 174, 424, 376), 38, 142, fill=(58, 62, 58), width=22)
            draw.arc((88, 174, 424, 376), 39, 141, fill=muted, width=7)
            for xx in (216, 296):
                draw.line((xx, 336, xx, 380), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                r_in = 190 if ang in (-45, 0, 45) else 204
                draw.line((dial_pt(ang, 222), dial_pt(ang, r_in)), fill=ink, width=5)

        elif name == "Direction":
            # Rotating azimuth ring + central aircraft lubber reticle inside Air Ministry casing
            draw.ellipse((c - 208, c - 208, c + 208, c + 208), outline=muted, width=4)
            dg_labels = ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33")
            for k in range(36):
                a_dg = k * 10.0
                r_in = 176 if k % 3 == 0 else 192
                draw.line((dial_pt(a_dg, 210), dial_pt(a_dg, r_in)), fill=ink if k % 3 == 0 else muted,
                          width=5 if k % 3 == 0 else 3)
                if k % 3 == 0:
                    draw.text(dial_pt(a_dg, 142), dg_labels[k // 3], font=fonts[28], fill=ink, anchor="mm")
            draw.line((c, c - 54, c, c + 48), fill=muted, width=5)
            draw.line((c - 44, c - 10, c + 44, c - 10), fill=muted, width=5)
            draw.line((c - 18, c + 36, c + 18, c + 36), fill=muted, width=4)

        elif name == "OilPressure":
            # Vertical edgewise rectangular gauge background (AP 2458C Fig. 1 item 22)
            draw.rounded_rectangle((150, 42, 362, 470), radius=14, fill=(20, 24, 20), outline=muted, width=4)
            for k_op, op_lbl in ((0, "150"), (1, "120"), (2, "90"), (3, "60"), (4, "30"), (5, "0")):
                y_op = 82 + k_op * 68
                col_op = (198, 46, 36) if k_op >= 4 else ((58, 152, 68) if 1 <= k_op <= 3 else ink)
                draw.line((182, y_op, 232, y_op), fill=col_op, width=6)
                draw.text((290, y_op), op_lbl, font=fonts[28], fill=ink, anchor="mm")
            draw.text((256, 434), "OIL LB/IN²", font=fonts[20], fill=muted, anchor="mm")

        elif name == "Undercarriage":
            # Circular electrical U/C indicator (AP 2458C Fig. 1 item 6) with DOWN/UP shutters
            draw.ellipse((c - 196, c - 196, c + 196, c + 196), outline=muted, width=4)
            for sx_u, ulbl in ((-82, "PORT"), (82, "STBD")):
                draw.rounded_rectangle((c + sx_u - 44, c - 68, c + sx_u + 44, c - 16), radius=6,
                                       fill=(44, 128, 56), outline=ink, width=3)
                draw.text((c + sx_u, c - 42), "DOWN", font=fonts[20], fill=ink, anchor="mm")
                draw.text((c + sx_u, c + 24), ulbl, font=fonts[18], fill=muted, anchor="mm")
            draw.text((c, c + 116), "UNDERCARRIAGE", font=fonts[22], fill=ink, anchor="mm")

        elif name == "Flap":
            # Vertical linear strip indicator 0..80 deg (AP 2458C Fig. 1 item 10)
            draw.rounded_rectangle((158, 36, 354, 476), radius=12, fill=(20, 24, 20), outline=muted, width=4)
            draw.text((256, 70), "FLAPS", font=fonts[24], fill=ink, anchor="mm")
            for k_f, flbl in enumerate(("UP", "20", "40", "60", "80")):
                y_f = 122 + k_f * 76
                draw.line((184, y_f, 232, y_f), fill=ink, width=5)
                draw.text((286, y_f), flbl, font=fonts[28], fill=ink, anchor="mm")

        elif name == "CompassCardHolder":
            # White deviation card inside AP 2458C Fig. 1 item 20 brass holder frame
            draw.rectangle((86, 48, 426, 464), fill=(214, 208, 188), outline=(58, 56, 48), width=6)
            draw.text((256, 98), "COMPASS DEV.", font=fonts[26], fill=(24, 24, 22), anchor="mm")
            draw.line((108, 126, 404, 126), fill=(48, 48, 42), width=4)
            for row_i, rtxt in enumerate(("N 000  -1", "E 090  +2", "S 180  +1", "W 270  -2")):
                draw.text((256, 178 + row_i * 64), rtxt, font=fonts[26], fill=(28, 28, 26), anchor="mm")

        elif name == "Compass":
            # P.8 / P.11 grid-ring compass luminous north-south parallel wires
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(72, 78, 70), width=3)
            for off in (-18, 18):
                draw.line((c + off, c - 122, c + off, c + 122), fill=(166, 174, 142), width=4)
            draw.line((c - 58, c, c + 58, c), fill=(116, 122, 108), width=3)
            draw.polygon([(c, c - 128), (c - 10, c - 108), (c + 10, c - 108)], fill=ink)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 24, c + 144, c + 24), radius=7,
                                   fill=(30, 34, 32), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name == "OxygenGauge":
            draw.rounded_rectangle((204, 108, 308, 154), radius=8, fill=(18, 22, 20), outline=muted, width=2)
            draw.ellipse((238, 115, 274, 147), fill=(196, 206, 178))

        elif name == "BrakeAir":
            # Dual lower left/right differential brake pressure sub-dials
            for sx, lbl in ((c - 64, "L"), (c + 64, "R")):
                draw.ellipse((sx - 38, c + 36, sx + 38, c + 112), outline=muted, width=3)
                draw.text((sx, c + 96), lbl, font=fonts[16], fill=muted, anchor="mm")
                draw.line((sx, c + 74, sx - 16 if lbl == "L" else sx + 16, c + 52), fill=ink, width=4)

        if name in STATIC_POINTERS and name != "OilPressure":
            pa = STATIC_POINTERS[name]
            px1, py1 = dial_pt(pa, 176)
            px0, py0 = dial_pt(pa + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 38, 34), outline=ink, width=3)
        elif name == "OilPressure":
            draw.rectangle((146, 206, 240, 222), fill=ink)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    # Render British Air Ministry placards in true aspect ratio so UV mapping is 1:1 un-stretched
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in TEMPEST_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (26, 28, 26),
            "red": (122, 26, 20),
            "yellow": (152, 114, 24),
            "blue": (32, 66, 94),
        }
        fg_map = {
            "dark": ((238, 234, 212), (184, 186, 172), (144, 148, 138)),
            "red": ((246, 240, 228), (226, 206, 194), (218, 198, 186)),
            "yellow": ((20, 20, 18), (40, 36, 24), (58, 52, 32)),
            "blue": ((238, 242, 246), (194, 214, 230), (168, 196, 216)),
        }
        bg = bg_map[style]
        fg1, fg2, brd = fg_map[style]
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(16, 18, 16), width=2)

        def fit_font(text: str, start_sz: int, min_sz: int, max_w: float):
            sz = start_sz
            while sz > min_sz:
                f = _load_pil_font(sz)
                if d.textlength(text, font=f) <= max_w:
                    return f
                sz -= 2
            return _load_pil_font(min_sz)

        f1 = fit_font(l1, max(22, int(h_px * 0.36)), 14, w_px - 88)
        f2 = fit_font(l2, max(16, int(h_px * 0.24)), 12, w_px - 88)
        d.text((w_px * 0.5, h_px * 0.32), l1, font=f1, fill=fg1, anchor="mm")
        d.line((34, h_px * 0.55, w_px - 34, h_px * 0.55), fill=brd, width=3)
        d.text((w_px * 0.5, h_px * 0.77), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 procedural BS 283 Grey-Green, matte black crinkle,
    Hawker matte-black tubular steel, raw brushed aluminum, olive leather, and ribbed rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(7315)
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

    # 1. Matte Black Crinkle Stove Enamel (Blind-Flying 6-Pack & Main Panel)
    crinkle_h = 0.58 * _tile_noise(168) + 0.32 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(32 + crinkle_h * 20, 15, 56)
    crinkle_albedo[..., 1] = np.clip(35 + crinkle_h * 20, 17, 60)
    crinkle_albedo[..., 2] = np.clip(33 + crinkle_h * 20, 15, 58)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.6)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(176 + crinkle_h * 28, 134, 226)
    crinkle_orm[..., 2] = 18

    # 2. RAF Interior Grey-Green (BS 381C No. 283) Lower Framing & Armour Bulkhead
    bs283_h = 0.24 * _tile_noise(128) + 0.46 * _tile_noise(36) + 0.30 * _tile_noise(12)
    bs283_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    bs283_albedo[..., 0] = np.clip(98 + bs283_h * 20, 66, 126)
    bs283_albedo[..., 1] = np.clip(108 + bs283_h * 22, 74, 136)
    bs283_albedo[..., 2] = np.clip(85 + bs283_h * 18, 56, 112)
    bs283_nrm = _height_to_normal(bs283_h, 1.35)
    bs283_orm = np.zeros((n, n, 3), dtype=np.uint8)
    bs283_orm[..., 0] = 255
    bs283_orm[..., 1] = np.clip(158 + bs283_h * 26, 118, 204)
    bs283_orm[..., 2] = 30

    # 3. Hawker Matte/Satin Black Tubular Steel Spaceframe
    tube_h = 0.24 * _tile_noise(112) + 0.44 * _tile_noise(28)
    tube_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    tube_albedo[..., 0] = np.clip(36 + tube_h * 18, 20, 58)
    tube_albedo[..., 1] = np.clip(40 + tube_h * 18, 22, 62)
    tube_albedo[..., 2] = np.clip(41 + tube_h * 18, 23, 64)
    tube_nrm = _height_to_normal(tube_h, 1.2)
    tube_orm = np.zeros((n, n, 3), dtype=np.uint8)
    tube_orm[..., 0] = 255
    tube_orm[..., 1] = np.clip(116 + tube_h * 24, 82, 160)
    tube_orm[..., 2] = 86

    # 4. Darker BS 283 Structural Frame / Gussets / Canopy Rebate
    frame_h = 0.22 * _tile_noise(96) + 0.42 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(76 + frame_h * 18, 50, 104)
    frame_albedo[..., 1] = np.clip(85 + frame_h * 20, 58, 114)
    frame_albedo[..., 2] = np.clip(67 + frame_h * 16, 44, 92)
    frame_nrm = _height_to_normal(frame_h, 1.25)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(126 + frame_h * 24, 94, 170)
    frame_orm[..., 2] = 54

    # 5. Ribbed Matte Black Rubber (hoses, canopy seals, spade-grip wrap, anti-slip)
    yy = np.linspace(0, math.tau * 32.0, n, endpoint=False, dtype=np.float32)[:, None]
    rib_wave = np.sin(yy) * np.ones((1, n), dtype=np.float32) * 0.42
    rubber_h = rib_wave + 0.30 * _tile_noise(140) + 0.16 * _tile_noise(48)
    rubber_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_albedo[..., 0] = np.clip(26 + rubber_h * 12, 14, 42)
    rubber_albedo[..., 1] = np.clip(28 + rubber_h * 12, 15, 44)
    rubber_albedo[..., 2] = np.clip(27 + rubber_h * 12, 15, 44)
    rubber_nrm = _height_to_normal(rubber_h, 2.5)
    rubber_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_orm[..., 0] = 255
    rubber_orm[..., 1] = np.clip(214 + rubber_h * 18, 180, 242)
    rubber_orm[..., 2] = 4

    # 6. Raw Brushed Aluminum (heel-boards, floor ribs, pedals, collars)
    streak = rng.normal(0.0, 1.0, (n, 32)).astype(np.float32)
    streak_img = Image.fromarray(((streak - streak.min()) / max(1e-5, streak.max() - streak.min()) * 255).astype(np.uint8))
    brushed = np.asarray(streak_img.resize((n, n), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0 - 0.5
    alloy_h = 0.55 * brushed + 0.28 * _tile_noise(64) + 0.17 * _tile_noise(16)
    alloy_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_albedo[..., 0] = np.clip(164 + alloy_h * 26, 120, 204)
    alloy_albedo[..., 1] = np.clip(168 + alloy_h * 26, 124, 208)
    alloy_albedo[..., 2] = np.clip(164 + alloy_h * 26, 120, 204)
    alloy_nrm = _height_to_normal(alloy_h, 1.45)
    alloy_orm = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_orm[..., 0] = 255
    alloy_orm[..., 1] = np.clip(88 + alloy_h * 30, 56, 134)
    alloy_orm[..., 2] = 216

    # 7. Olive-Brown Grained Leather (headrest crash pad, seat cushion, forehead pad)
    leather_h = 0.52 * _tile_noise(144) + 0.34 * _tile_noise(48) + 0.14 * _tile_noise(16)
    leather_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    leather_albedo[..., 0] = np.clip(64 + leather_h * 18, 38, 92)
    leather_albedo[..., 1] = np.clip(54 + leather_h * 16, 32, 80)
    leather_albedo[..., 2] = np.clip(36 + leather_h * 12, 20, 56)
    leather_nrm = _height_to_normal(leather_h, 2.2)
    leather_orm = np.zeros((n, n, 3), dtype=np.uint8)
    leather_orm[..., 0] = 255
    leather_orm[..., 1] = np.clip(174 + leather_h * 24, 138, 212)
    leather_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("bs283", bs283_albedo, bs283_nrm, bs283_orm),
        ("tubular", tube_albedo, tube_nrm, tube_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("rubber", rubber_albedo, rubber_nrm, rubber_orm),
        ("alloy", alloy_albedo, alloy_nrm, alloy_orm),
        ("leather", leather_albedo, leather_nrm, leather_orm),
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
# Contact AO Baking (short-range hemisphere occlusion into UV2 ContactAO)
# ---------------------------------------------------------------------------


def bake_contact_ao(obj: bpy.types.Object) -> None:
    """Pack short-range hemisphere visibility in UV2.x, independent of atlas UVs."""
    data = obj.data
    data.calc_loop_triangles()
    bvh = BVHTree.FromPolygons(
        [v.co for v in data.vertices],
        [t.vertices for t in data.loop_triangles],
        all_triangles=True,
    )
    samples = []
    for i in range(12):
        z = math.sqrt((i + 0.5) / 12.0)
        r = math.sqrt(1.0 - z * z)
        phi = i * 2.39996323
        samples.append((r * math.cos(phi), r * math.sin(phi), z))
    values = []
    for v in data.vertices:
        normal = v.normal
        if normal.length_squared < 1e-8:
            values.append(1.0)
            continue
        ref = Vector((0, 0, 1)) if abs(normal.z) < 0.8 else Vector((0, 1, 0))
        tangent = normal.cross(ref).normalized()
        bitangent = normal.cross(tangent)
        origin = v.co + normal * 0.0015
        obscured = 0.0
        for sx, sy, sz in samples:
            _, _, _, distance = bvh.ray_cast(origin, sx * tangent + sy * bitangent + sz * normal, 0.115)
            if distance is not None:
                obscured += 1.0 - distance / 0.115
        values.append(1.0 - 0.58 * obscured / len(samples))
    uv = data.uv_layers.new(name="ContactAO", do_init=False).data
    for loop in data.loops:
        uv[loop.index].uv = (values[loop.vertex_index], 0.5)


# ---------------------------------------------------------------------------
# Exterior LOD0 BVH Extraction (Canopy, CanopyHoodGlass, FuselageFront/Center/Rear)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import tempest-v_lod0.glb once to extract exact BVHs, sill table, and flat windscreen corners."""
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

    # Extract exact flat windscreen corners directly from Canopy front & bow stations
    can_obj = bpy.data.objects["Canopy"]
    mw_c = can_obj.matrix_world
    can_pts = [mw_c @ v.co for v in can_obj.data.vertices]
    front_y = max(p.y for p in can_pts)
    bow_y = min(p.y for p in can_pts)
    front_pts = [p for p in can_pts if abs(p.y - front_y) < 0.008]
    bow_pts = [p for p in can_pts if abs(p.y - bow_y) < 0.008]
    fl = min(front_pts, key=lambda p: abs(p.x - (-0.205)))
    fr = min(front_pts, key=lambda p: abs(p.x - (+0.205)))
    bl = min(bow_pts, key=lambda p: abs(p.x - (-0.158)))
    br = min(bow_pts, key=lambda p: abs(p.x - (+0.158)))
    # Build exact sill profile table (y -> (sill_x, sill_z)) from CanopyHoodGlass + Canopy first
    hood_obj = bpy.data.objects["CanopyHoodGlass"]
    mw_h = hood_obj.matrix_world
    hood_pts = [mw_h @ v.co for v in hood_obj.data.vertices]
    sill_table: list[tuple[float, float, float]] = []
    for pts_src in (hood_pts, can_pts):
        ys_u = sorted({round(p.y, 4) for p in pts_src})
        for yy in ys_u:
            ring = [p for p in pts_src if abs(p.y - yy) < 0.002]
            if not ring:
                continue
            sill_p = max(ring, key=lambda p: p.x)
            sill_table.append((float(sill_p.y), float(abs(sill_p.x)), float(sill_p.z)))
    sill_table.sort(key=lambda t: t[0])
    # Deduplicate shared bow_y
    dedup_sill: list[tuple[float, float, float]] = []
    for entry in sill_table:
        if dedup_sill and abs(entry[0] - dedup_sill[-1][0]) < 1e-3:
            continue
        dedup_sill.append(entry)

    # Extract flat windscreen corners; snap top corners onto HoodPane fore_bow vertices for a 0.00 mm seal
    bow_bvh = make_bvh(("CanopyHoodGlass",))
    fx = 0.5 * (abs(fl.x) + abs(fr.x))
    fz = 0.5 * (fl.z + fr.z)
    bx = 0.5 * (abs(bl.x) + abs(br.x))
    fore_bow_pts = sample_hood_ring(float(bow_y), bow_bvh, dedup_sill, count=37)
    idx_r = min(
        range(len(fore_bow_pts)),
        key=lambda i: abs(fore_bow_pts[i][0] - bx) + (0.0 if fore_bow_pts[i][0] > 0.0 else 9.0),
    )
    br_p = fore_bow_pts[idx_r]
    bl_p = fore_bow_pts[len(fore_bow_pts) - 1 - idx_r]
    armour_corners = [
        (-fx, front_y, fz),
        (+fx, front_y, fz),
        br_p,
        bl_p,
    ]

    rear_y = dedup_sill[0][0]
    return {
        "windscreen_bvh": make_bvh(("Canopy",)),
        "hood_bvh": make_bvh(("CanopyHoodGlass",)),
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass")),
        "armour_corners": armour_corners,
        "sill_table": dedup_sill,
        "front_y": float(front_y),
        "bow_y": float(bow_y),
        "rear_y": float(rear_y),
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def interp_sill(y: float, sill_table: list[tuple[float, float, float]]) -> tuple[float, float]:
    """Interpolate exact exterior canopy sill (half_width_x, z) at longitudinal station y."""
    if y <= sill_table[0][0]:
        return sill_table[0][1], sill_table[0][2]
    if y >= sill_table[-1][0]:
        return sill_table[-1][1], sill_table[-1][2]
    for (y0, x0, z0), (y1, x1, z1) in zip(sill_table, sill_table[1:]):
        if y0 <= y <= y1:
            t = (y - y0) / max(1e-6, y1 - y0)
            return x0 + (x1 - x0) * t, z0 + (z1 - z0) * t
    return sill_table[-1][1], sill_table[-1][2]


def sample_hood_ring(
    y: float,
    bvh: BVHTree,
    sill_table: list[tuple[float, float, float]],
    count: int = 37,
) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port cross-section strictly on CanopyHoodGlass or Canopy."""
    sx, sz = interp_sill(y, sill_table)
    origin = Vector((0.0, y, sz + 0.014))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0:
            p = snap_to_bvh((sx, y, sz), bvh)
            ring.append(Vector((abs(p.x), y, p.z)))
            continue
        if i == count - 1:
            p = snap_to_bvh((-sx, y, sz), bvh)
            ring.append(Vector((-abs(p.x), y, p.z)))
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = bvh.ray_cast(origin, direction, 1.0)
        if hit is not None:
            ring.append(Vector((hit.x, y, hit.z)))
        else:
            p = snap_to_bvh(origin + direction * 0.25, bvh)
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
    """Measure exact half-width of the exterior Tempest fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.5, y, z)), Vector((-1.0, 0.0, 0.0)), 2.0)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.45, y, z)))
    return abs(loc.x) if loc is not None else 0.42


def fuselage_top_z(x: float, y: float, fuse_bvh: BVHTree) -> float | None:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((x, y, 1.5)), Vector((0.0, 0.0, -1.0)), 1.8)
    return float(hit.z) if hit is not None else None


# ---------------------------------------------------------------------------
# Showcase Hawker Tempest Mk V Cockpit Builder Context
# ---------------------------------------------------------------------------


class TempestShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], tuple[float, float, float] | None]] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        bs283_alb, bs283_nrm, bs283_orm = surface_maps["bs283"]
        tubular_alb, tubular_nrm, tubular_orm = surface_maps["tubular"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        rubber_alb, rubber_nrm, rubber_orm = surface_maps["rubber"]
        alloy_alb, alloy_nrm, alloy_orm = surface_maps["alloy"]
        leather_alb, leather_nrm, leather_orm = surface_maps["leather"]

        # Avoid the 9 legacy SpitfireCockpit.SetFinishes keys so Godot preserves our
        # procedural BS 283 / crinkle / matte-black tubular / brushed alloy / leather / rubber
        # PBR maps + vertex ContactAO, while matching art/aircraft/tempest-v/cockpit_geometry.toml:
        #   *CockpitPanelFace* (panel_materials), *Frame* & CockpitArmourEdge (frame_materials).
        panel_face_mat = image_material(
            "TempestCockpitPanelFace", crinkle_alb, crinkle_nrm, uv_scale=4.5, orm_path=crinkle_orm
        )
        panel_mat = image_material(
            "TempestPanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.5, orm_path=crinkle_orm
        )
        blind_mat = image_material(
            "TempestBlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=5.2, orm_path=crinkle_orm
        )
        bs283_mat = image_material(
            "TempestBs283Paint", bs283_alb, bs283_nrm, uv_scale=2.2, orm_path=bs283_orm
        )
        tubular_mat = image_material(
            "TempestTubularSteel", tubular_alb, tubular_nrm, uv_scale=3.2, orm_path=tubular_orm
        )
        frame_mat = image_material(
            "TempestBs283Frame", frame_alb, frame_nrm, uv_scale=2.8, orm_path=frame_orm
        )
        rubber_mat = image_material(
            "TempestRibbedRubber", rubber_alb, rubber_nrm, uv_scale=5.2, orm_path=rubber_orm
        )
        alloy_mat = image_material(
            "TempestBrushedAlloy", alloy_alb, alloy_nrm, uv_scale=3.6, orm_path=alloy_orm
        )
        leather_mat = image_material(
            "TempestOliveLeather", leather_alb, leather_nrm, uv_scale=4.2, orm_path=leather_orm
        )

        self.mat = {
            "panel_face": panel_face_mat,
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": bs283_mat,
            "tubular": tubular_mat,
            "frame": frame_mat,
            "flange": material("TempestFrameFlange", (.044, .052, .038), .42, .26),
            "black": material("TempestBakelite", (.022, .020, .018), .36, .03),
            "bakelite_brown": material("TempestBakeliteBrown", (.072, .036, .022), .42, .03),
            "steel": material("TempestSteel", (.28, .30, .28), .34, .82),
            "alloy": alloy_mat,
            "zinc": material("TempestFasteners", (.30, .31, .28), .40, .68),
            "brass": material("TempestBrass", (.40, .25, .078), .36, .82),
            "copper": material("TempestCopper", (.46, .20, .095), .38, .80),
            "oxide": material("TempestSeatResin", (.145, .062, .038), .50, .14),
            "red": material("TempestRed", (.40, .038, .022), .44, .04),
            "yellow": material("TempestYellow", (.48, .34, .075), .48, .03),
            "green": material("TempestGreen", (.05, .28, .10), .44, .04),
            "blue": material("TempestDarkAnodized", (.048, .054, .050), .48, .12),
            "armour_edge": material("CockpitArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("TempestReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "mirror": material("TempestMirror", (.56, .60, .62), .08, .94),
            "leather": leather_mat,
            "webbing": material("TempestWebbing", (.32, .26, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("TempestNeedle", (.84, .80, .60), .52, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("TempestDialAtlas", atlas_path, roughness=.66, metallic=.04),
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
        spec = TEMPEST_PLACARDS.get(slot_key)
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
        self.rod("Screw slot", center - along * r * .62, center + along * r * .62, .00042, "black", 4)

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

    def face(self, name: str, xyz, r: float, tile: str | None = None, facing: str = "eye"):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel", facing=facing)
        obj.location = xyz
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            vx, _, vz = verts[loop.vertex_index]
            u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
            uv[loop.index].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def face_oriented(self, name: str, ctr, r: float, normal_vec, up_vec, tile: str | None = None, facing: str = "eye"):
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
        obj = self.card(name, verts, [tuple(range(segs))], "dial" if tile else "panel", facing=facing)
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            a = math.tau * loop.vertex_index / segs
            uv[loop.index].uv = self.uv(tile, .5 + .5 * math.cos(a), .5 + .5 * math.sin(a)) if tile else (.5 + .5 * math.cos(a), .5 + .5 * math.sin(a))
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0017, horizontal: bool = False):
        if horizontal:
            outline = [(-.52 * r, -width), (.52 * r, -width), (.52 * r, width), (-.52 * r, width)]
        else:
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
            (1.12, .004), (1.12, -.005), (1.08, -.010), (1.04, -.0135),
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
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "TempestDialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "TempestDialAtlas") -> None:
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
        gg = join_cockpit_meshes("GaugeGlazing", self.covers, self.group)
        gg.data.name = "GaugeGlazing"
        self.live.append(gg)
        bpy.context.view_layer.update()
        animated_sources: set[bpy.types.Object] = set()
        for node_name, parts, pivot, rot in self.animated_specs:
            valid = [o for o in parts if o is not None and o.name in bpy.data.objects]
            for o in valid:
                animated_sources.add(o)
                bpy.context.view_layer.objects.active = o
                for mod in list(o.modifiers):
                    bpy.ops.object.modifier_apply(modifier=mod.name)
                self._assign_cubic_uvs(o)
                o.data.transform(o.matrix_world)
                o.matrix_world = Matrix.Identity(4)
            joined = join_cockpit_meshes(node_name, valid, self.group)
            joined.data.name = node_name
            pv = Vector(pivot)
            joined.data.transform(Matrix.Translation(-pv) @ joined.matrix_world)
            joined.matrix_world = Matrix.Identity(4)
            joined.location = pv
            if rot is not None:
                joined.rotation_euler = rot
            self.live.append(joined)
        for obj in list(self.group.objects):
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if obj not in self.live:
                self._assign_cubic_uvs(obj)

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o not in self.live and o not in animated_sources],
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
# Watertight Tub, Hawker Tubular Steel Spaceframe, Forward Coaming, Seat, Stick & Pedals
# ---------------------------------------------------------------------------

# Main instrument panel contour at PANEL_Y=+0.545 (tucked inside tub liner & QuarterPanes)
PANEL_Y = 0.545
PANEL_XZ = [
    (-.332, .220), (.332, .220), (.340, .400), (.322, .510),
    (.276, .572), (.188, .622), (.092, .642), (-.092, .642),
    (-.188, .622), (-.276, .572), (-.322, .510), (-.340, .400),
]


def _panel_y(z: float) -> float:
    """Gentle 6.5-deg aft tilt at top so panel face normal meets pilot eye (0, +0.020, 0.737) within <= 23 deg."""
    return PANEL_Y + (z - 0.420) * 0.114


# Sloping aft head & back armour bulkhead at Y=-0.340 (aligned cleanly forward with updated eye +0.020)
ARMOUR_Y = -0.340
ARMOUR_XZ = [
    (-.248, .120), (.248, .120), (.236, .540), (.205, .640),
    (.136, .742), (-.136, .742), (-.205, .640), (-.236, .540),
]


def build_tub_and_spaceframe(c: TempestShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    sill_table = ext["sill_table"]

    # Span y in [-1.072, +0.794] strictly inside FuselageCenter ([-1.080, +0.800]) -> 0 skin penetration, 0 gaps!
    ys = [-1.072 + i * (0.794 - (-1.072)) / 48 for i in range(49)]

    def tub_wall_x(y: float, z: float, inset: float = 0.022) -> float:
        ox = fuselage_outer_x(y, max(-0.18, min(0.62, z)), fuse_bvh)
        return min(0.356, max(0.08, ox - inset))

    def sill_at(y: float) -> tuple[float, float]:
        sx, sz = interp_sill(y, sill_table)
        return sx, sz

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        sx, z_sill = sill_at(y)
        z_top = z_sill - (0.008 if y < -0.96 else 0.002)
        z_bot = -0.020
        zs = [0.000, 0.060, 0.160, 0.280, 0.400, 0.500, 0.555, z_top]
        sb = [(0.0, y, z_bot)]
        for z in zs:
            inset = 0.026 if (y < -0.98 or y > 0.72) else 0.020
            x = tub_wall_x(y, z, inset=inset)
            if z >= 0.500:
                t_z = max(0.0, min(1.0, (z - 0.500) / max(0.04, z_top - 0.500)))
                x_sill_target = min(sx - 0.004, fuselage_outer_x(y, min(z, 0.59), fuse_bvh) - inset)
                if y <= 0.505:
                    x = x * (1.0 - t_z) + x_sill_target * t_z
                else:
                    # Smoothly bridge up under the windscreen quarter sill to close any dark cheek slot
                    x = min(x, fuselage_outer_x(y, min(z, 0.60), fuse_bvh) - inset)
            if y < -0.82 and z >= 0.360:
                t_r = max(0.0, min(1.0, (-y - 0.82) / 0.252))
                x = min(x, sx - 0.005 + (1.0 - t_r) * 0.06)
            sb.append((max(0.05, x), y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    rings = [tub_ring(y) for y in ys]
    c.skin("BS 283 outer cockpit liner", rings, "paint", thickness=0.005, smooth=True)

    # Forward engine firewall (y=+0.760, strictly inside cowl & skin -> 0 mm penetration!)
    fwd_ring = tub_ring(0.762)
    fwd_pts = []
    for p in fwd_ring:
        fz_cl = max(0.024, min(p[2], 0.578))
        fx_max = fuselage_outer_x(0.762, fz_cl, fuse_bvh) - 0.028
        fx_cl = math.copysign(min(abs(p[0]) * 0.92, max(0.04, fx_max)), p[0])
        fwd_pts.append((fx_cl, fz_cl))
    c.plate("Forward engine firewall", fwd_pts, 0.754, .014, "frame", .002)
    aft_ring = tub_ring(-1.060)
    c.plate("Aft cabin bulkhead", [(p[0] * 0.94, max(0.024, min(p[2], 0.550))) for p in aft_ring], -1.068, .014, "paint", .002)

    # Lower cockpit floor pan + raw aluminum Tempest heel-boards & floor ribs (Z >= +0.022)
    floor_rings = []
    for y in ys[4:-2]:
        w = max(0.24, tub_wall_x(y, 0.030, inset=0.026))
        floor_rings.append([(-w, y, 0.028), (0.0, y, 0.022), (w, y, 0.028)])
    c.skin("Cockpit floor pan", floor_rings, "paint", thickness=0.006, smooth=False)

    # Central structural floor tunnel + transverse floor ribs + twin raw brushed aluminum heel-boards!
    c.box("Floor centre beam", (0.0, .160, .034), (.106, .900, .024), "frame", .004)
    for yr in (-.42, -.20, .02, .24, .46, .64):
        rw = max(0.32, tub_wall_x(yr, 0.032, inset=0.026) * 1.94)
        c.box("Floor structural rib", (0.0, yr, .032), (rw, .020, .016), "alloy", .002)
    for side in (-1, 1):
        c.box("Heel board plate", (side * .140, .250, .038), (.142, .720, .014), "alloy", .003)
        for wall_s in (-1, 1):
            c.box("Heel board flange", (side * .140 + wall_s * .068, .250, .052), (.009, .700, .022), "frame", .002)
        for i in range(11):
            c.box("Tread serration", (side * .140, -.040 + i * .056, .047), (.116, .010, .004), "rubber", .0008)

    # Forward Coaming & Matte Black Anti-Glare Cowl Deck sealing y in [+0.515, front_y] flush to windscreen & sills!
    front_y_ext = ext["front_y"]
    fx_arm = abs(ext["armour_corners"][0][0])
    fz_arm = ext["armour_corners"][0][2]
    cowl_ys = [0.515 + i * (front_y_ext - 0.515) / 14.0 for i in range(15)]
    cowl_rings = []
    for cy in cowl_ys:
        sx, z_s = sill_at(cy)
        w_out = min(sx + 0.002, tub_wall_x(cy, z_s - 0.012, inset=0.018))
        t_f = (cy - 0.515) / max(1e-5, front_y_ext - 0.515)
        row = []
        for k in range(21):
            u = -1.0 + 2.0 * k / 20.0
            cx = u * w_out
            center_z = 0.642 + (fz_arm - 0.004 - 0.642) * t_f
            # Keep deck flat-crowned across the armoured windscreen width (|cx| <= fx_arm) at front_y,
            # then smoothly roll down to the quarter sill outboard — eliminating terrain slits under i==0!
            u_out = max(0.0, (abs(cx) - fx_arm * 0.92 * t_f) / max(0.04, w_out - fx_arm * 0.92 * t_f))
            shoulder_drop = (u_out ** 1.8) * max(0.0, center_z - (z_s - 0.004))
            cz = center_z - shoulder_drop
            cz = max(z_s - 0.012, min(cz, fz_arm - 0.002))
            h_can, _, _, _ = canopy_bvh.ray_cast(Vector((cx, cy, 0.35)), Vector((0.0, 0.0, 1.0)), 1.0)
            if h_can is not None:
                cz = min(cz, h_can.z - 0.008)
            ft = fuselage_top_z(cx, cy, fuse_bvh)
            if ft is not None:
                cz = min(cz, ft - 0.012)
            row.append((cx, cy, cz))
        cowl_rings.append(row)
    c.skin("Forward anti-glare cowl deck", cowl_rings, "panel", thickness=0.005, smooth=True)

    # Outer fuselage shoulder coaming bridging sill out inside hidden FuselageCenter flank (y <= +0.560, 0 mm outside!)
    sh_ys = [-1.040 + i * (0.560 - (-1.040)) / 26.0 for i in range(27)]
    for side in (-1, 1):
        sh_rings = []
        for sy in sh_ys:
            sx, z_s = sill_at(sy)
            z_s = z_s - 0.003
            x_in = min(sx, tub_wall_x(sy, z_s, inset=0.020)) - 0.004
            ox_hi = fuselage_outer_x(sy, min(z_s - 0.018, 0.60), fuse_bvh) - 0.020
            ox_lo = fuselage_outer_x(sy, min(z_s - 0.048, 0.57), fuse_bvh) - 0.020
            x_mid = max(x_in + 0.002, min(0.440, 0.5 * (x_in + ox_hi)))
            x_out = max(x_mid + 0.002, min(0.440, ox_lo))
            p0 = (side * x_in, sy, z_s)
            p1 = (side * x_mid, sy, z_s - 0.018)
            p2 = (side * x_out, sy, z_s - 0.048)
            sh_rings.append([p0, p1, p2] if side > 0 else [p2, p1, p0])
        c.skin("Outer fuselage shoulder coaming", sh_rings, "paint", thickness=0.005, smooth=True)

    # Side forward cheek bulkheads closing triangle between main panel edges (y=+0.550) and raised quarter sill!
    for side in (-1, 1):
        cheek_verts = []
        z_top_c = sill_at(0.550)[1] + 0.002
        cheek_zs = [0.220, 0.320, 0.420, 0.520, z_top_c]
        for z_c in cheek_zs:
            wx = tub_wall_x(0.550, min(z_c, 0.59), inset=0.020) - 0.002
            px = 0.255
            cheek_verts.append((side * px, 0.552, z_c))
            cheek_verts.append((side * wx, 0.552, z_c))
        cheek_faces = [
            (i * 2, i * 2 + 1, (i + 1) * 2 + 1, (i + 1) * 2) if side > 0
            else (i * 2, (i + 1) * 2, (i + 1) * 2 + 1, i * 2 + 1)
            for i in range(len(cheek_zs) - 1)
        ]
        c.mesh("Forward panel side cheek", cheek_verts, cheek_faces, "frame", smooth=False)

    # Aft Turtledeck & Radio Equipment Shelf bridging behind seat armour (y=ARMOUR_Y..-1.070)
    aft_ys = [-1.070, -0.940, -0.800, -0.650, -0.500, ARMOUR_Y]
    aft_rings = []
    for ay in aft_ys:
        sx, z_s = sill_at(ay)
        half_w = min(sx - 0.004, tub_wall_x(ay, z_s, inset=0.022))
        row = []
        for k in range(15):
            u = -1.0 + 2.0 * k / 14.0
            ax = u * half_w
            arch = 0.028 * (1.0 - u * u) * max(0.0, (-ay - 0.580) / 0.490)
            az = z_s + arch - 0.008
            h_can, _, _, _ = canopy_bvh.ray_cast(Vector((ax, ay, 0.35)), Vector((0.0, 0.0, 1.0)), 1.0)
            if h_can is not None:
                az = min(az, h_can.z - 0.012)
            row.append((ax, ay, az))
        aft_rings.append(row)
    c.skin("Aft equipment deck", aft_rings, "paint", thickness=0.006, smooth=True)

    # -----------------------------------------------------------------------
    # Iconic Hawker Tempest V Matte-Black Tubular Steel Spaceframe (Warren Truss!)
    # Strictly inside |X| <= 0.355 and Z >= 0.048 -> ZERO skin penetration!
    # -----------------------------------------------------------------------
    truss_ys = [-0.58, -0.28, 0.02, 0.32, 0.52, 0.70]

    def truss_x(y: float, z: float) -> float:
        sx, _ = sill_at(y)
        base = min(0.334, tub_wall_x(y, z, inset=0.036))
        if z >= 0.46 and y <= 0.52:
            base = min(base, sx - 0.018)
        return base

    for side in (-1, 1):
        # Upper longeron (under canopy sill), mid control longeron, and lower floor longeron
        for z_lon, rad in ((0.552, 0.0115), (0.305, 0.0100), (0.052, 0.0120)):
            pts = [(side * truss_x(y, z_lon), y, z_lon) for y in truss_ys]
            c.tube("Hawker tubular longeron", pts, rad, "tubular", 3)
            # Bracket collars tying longeron cleanly to inner face of BS 283 liner (never poking outside!)
            for px, py, pz in pts:
                sx_p, _ = sill_at(py)
                max_in = min(0.350, tub_wall_x(py, pz, inset=0.024) - 0.003)
                if pz >= 0.48 and py <= 0.52:
                    max_in = min(max_in, sx_p - 0.010)
                ox = side * max_in
                c.rod("Longeron wall bracket", (px, py, pz), (ox, py, pz), .0070, "frame", 10)

        # Vertical stanchions & diagonal Warren-truss struts + riveted gusset plates!
        for i, y_st in enumerate(truss_ys):
            x_top = side * truss_x(y_st, 0.552)
            x_mid = side * truss_x(y_st, 0.305)
            x_bot = side * truss_x(y_st, 0.052)
            c.rod("Hawker vertical strut", (x_bot, y_st, 0.052), (x_mid, y_st, 0.305), .0100, "tubular", 12)
            c.rod("Hawker vertical strut", (x_mid, y_st, 0.305), (x_top, y_st, 0.552), .0100, "tubular", 12)
            if i < len(truss_ys) - 1:
                y_nx = truss_ys[i + 1]
                x_top2 = side * truss_x(y_nx, 0.552)
                x_mid2 = side * truss_x(y_nx, 0.305)
                x_bot2 = side * truss_x(y_nx, 0.052)
                if i % 2 == 0:
                    c.rod("Hawker diagonal truss", (x_mid, y_st, 0.305), (x_top2, y_nx, 0.552), .0085, "tubular", 12)
                    c.rod("Hawker diagonal truss", (x_bot, y_st, 0.052), (x_mid2, y_nx, 0.305), .0085, "tubular", 12)
                else:
                    c.rod("Hawker diagonal truss", (x_top, y_st, 0.552), (x_mid2, y_nx, 0.305), .0085, "tubular", 12)
                    c.rod("Hawker diagonal truss", (x_mid, y_st, 0.305), (x_bot2, y_nx, 0.052), .0085, "tubular", 12)

            # Joint collar + fastener bolt at upper and mid truss joints (seated on longeron + strut!)
            for gx, gz in ((x_top, 0.540), (x_mid, 0.305)):
                c.box("Tubular joint collar", (gx + side * .003, y_st, gz), (.014, .036, .032), "frame", .002)
                c.rivet("Gusset bolt", (gx - side * .004, y_st, gz), (-side, 0, 0), .0032, "zinc")

        # Horizontal inner BS 283 sill coaming capping tub sidewall seamlessly up to canopy sill track
        sill_in, sill_out = [], []
        for y in ys[3:-3:2]:
            sx, z_s = sill_at(y)
            wx = tub_wall_x(y, z_s - 0.01, inset=0.020)
            x_out = min(wx, sx - 0.004) if y <= 0.505 else min(wx, 0.348)
            x_in = x_out - 0.028
            sill_in.append((side * x_in, y, z_s - 0.008))
            sill_out.append((side * x_out, y, z_s - 0.001))
        c.skin("Cockpit sill coaming", [sill_in, sill_out] if side > 0 else [sill_out, sill_in],
               "frame", thickness=0.006, smooth=False)

        # Clipped copper/brass hydraulic lines & braided wiring looms snugly inside BS 283 liner!
        # Keep clamp saddles strictly <= inner liner face (0.353) so ZERO squares poke through 04-canopy-sill!
        for j, mat_l in enumerate(("brass", "copper", "rubber")):
            z_l = 0.165 + j * 0.024
            pts_l = [
                (side * min(0.340, tub_wall_x(yl, z_l, inset=0.032)), yl, z_l)
                for yl in (-0.56, -0.28, 0.02, 0.32, 0.70)
            ]
            c.tube("Clipped fluid and wiring line", pts_l, .0042, mat_l, 2)
            for px, py, pz in pts_l[1:-1]:
                c.box("Line clamp saddle", (px + side * .003, py, pz), (.010, .016, .016), "steel", .002)

        # Cast Aluminum Hawker Rudder Pedals (live RudderPedalLeft/Right + static bar)
        px = side * 0.138
        py_ped = 0.515
        c.strip("Rudder pedal linkage", (px, .250, .056), (px, py_ped + .020, .102), .022, .018, "steel")
        ped_before = set(c.group.objects)
        pname = "RudderPedalRight" if side > 0 else "RudderPedalLeft"
        c.plate(pname, [
            (px - .044, .062), (px + .044, .062), (px + .046, .162),
            (px + .034, .182), (px - .034, .182), (px - .046, .162),
        ], py_ped, .016, "alloy", .004)
        for k in range(5):
            c.box("Tread serration", (px, py_ped - .003, .076 + k * .020), (.072, .009, .006), "steel", .0015)
        c.tube("Pedal toe stirrup", [
            (px - .040, py_ped + .002, .158), (px - .032, py_ped - .040, .162),
            (px + .032, py_ped - .040, .162), (px + .040, py_ped + .002, .158),
        ], .0055, "steel", 3)
        c.tube("Pedal heel strap", [
            (px - .040, py_ped - .002, .132), (px - .022, py_ped - .028, .140),
            (px + .022, py_ped - .028, .140), (px + .040, py_ped - .002, .132),
        ], .0058, "webbing", 3)
        c.animated_specs.append((pname, [o for o in c.group.objects if o not in ped_before],
                                 (px, py_ped, .112), None))
        c.rod("Rudder torque rod", (px, py_ped + .018, .102), (side * .276, py_ped + .050, .084), .010, "steel", 12)

    # Central rudder bar crossbar & star-wheel reach adjuster
    c.rod("Rudder pedal crossbar", (-.282, .565, .084), (.282, .565, .084), .014, "steel", 18)
    spindle = c.rod("Rudder adjuster spindle", (0.0, .556, .028), (0.0, .556, .088), .011, "steel", 16)
    wheel = c.disk("Rudder reach star wheel", (0.0, .548, .084), .028, .012, "black", 20)
    join_meshes("Rudder reach adjuster", [spindle, wheel], c.group)

    # -----------------------------------------------------------------------
    # Hawker Bucket Seat, Sloping Aft Armour Bulkhead & Sutton Q-Type Harness
    # -----------------------------------------------------------------------
    c.plate("Seat and head armour", ARMOUR_XZ, ARMOUR_Y, .022, "frame", .005)
    for side in (-1, 1):
        # Anchored solidly onto Aft equipment deck (0 mm floating gap!)
        aft_yb = ARMOUR_Y - 0.165
        aft_zb = sill_at(aft_yb)[1] - 0.012
        aft_xb = side * min(0.300, sill_at(aft_yb)[0] - 0.015)
        c.strip("Armour mounting brace", (side * .188, ARMOUR_Y + .022, .560), (aft_xb, aft_yb, aft_zb), .024, .020, "tubular")
        c.strip("Armour lower gusset", (side * .224, ARMOUR_Y + .010, .240),
                (side * tub_wall_x(ARMOUR_Y + .010, .240, inset=0.020), ARMOUR_Y + .010, .240), .024, .026, "frame")
        for z_b in (.240, .380, .520, .630):
            c.disk("Armour hex bolt", (side * .194, ARMOUR_Y + .024, z_b), .0055, .005, "zinc", 6)
    # Contoured olive-brown leather pilot head-rest crash pad (~245 mm aft of eye_y=+0.020)
    c.box("Head pad backing plate", (0.0, ARMOUR_Y + .026, .684), (.182, .012, .112), "frame", .003)
    c.box("Leather head pad", (0.0, ARMOUR_Y + .062, .684), (.172, .064, .104), "leather", .022, smooth=True)

    # Seat vertical guide rails + bucket pan + cushion + stiffened back + height lever
    for side in (-1, 1):
        c.rod("Seat vertical guide rail", (side * .198, ARMOUR_Y + .036, .030), (side * .198, ARMOUR_Y + .036, .480), .011, "steel", 14)
        c.box("Seat rail foot", (side * .198, ARMOUR_Y + .056, .034), (.036, .084, .024), "frame", .004)
    c.box("Seat pan", (0.0, ARMOUR_Y + .235, .068), (.404, .348, .056), "oxide", .022)
    c.box("Seat cushion", (0.0, ARMOUR_Y + .240, .108), (.346, .288, .048), "leather", .018, smooth=True)
    c.box("Seat back", (0.0, ARMOUR_Y + .066, .266), (.368, .054, .370), "oxide", .022, (.12, 0, 0))
    for x_rib in (-.105, 0.0, .105):
        c.box("Seat back stiffener", (x_rib, ARMOUR_Y + .092, .272), (.022, .012, .250), "frame", .004, (.12, 0, 0))
    c.rod("Seat height lever", (.214, ARMOUR_Y + .220, .088), (.246, ARMOUR_Y + .330, .148), .0065, "steel", 10)
    c.knob_sculpted("Seat height knob", .248, ARMOUR_Y + .336, .152, .010, .010, .010, "black")

    # Sutton / Q-Type 4-point webbing harness + stitched seams + steel adjusters + quick-release box
    for side in (-1, 1):
        c.box("Seat bucket side wall", (side * .188, ARMOUR_Y + .240, .130), (.036, .312, .104), "oxide", .014)
        web = [
            (side * (.082 + .038 * t), ARMOUR_Y + .088 + .245 * t, .462 - .330 * t - .025 * math.sin(math.pi * t))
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
    c.disk("Q-type release box", (0.0, ARMOUR_Y + .300, .136), .024, .014, "alloy", 20, (0, 0, 1))

    # -----------------------------------------------------------------------
    # Hawker Spade-Grip Control Column (live ControlColumn mesh node, clear at Y=+0.255)
    # -----------------------------------------------------------------------
    col_y = 0.255
    c.box("Control column floor base", (0.0, col_y, .044), (.154, .156, .022), "frame", .005)
    for side in (-1, 1):
        c.box("Column pivot lug", (side * .036, col_y, .072), (.018, .054, .052), "steel", .003)
    c.rod("Column pivot bolt", (-.052, col_y, .076), (.052, col_y, .076), .010, "steel", 14)
    col_before = set(c.group.objects)
    # Spec 0139 (AP 2458C Fig. 1): spade grip centered on lower-mid 6-pack (z_mid = +0.432, z_max = +0.505)
    grip_dz = 0.086
    c.tube("Control column shaft", [
        (0.0, col_y, .076), (0.0, col_y - .003, .175), (.005, col_y - .007, .275), (0.0, col_y - .010, .282 + grip_dz),
    ], .0175, "tubular", 4)
    c.disk("Spade hinge knuckle", (0.0, col_y - .010, .282 + grip_dz), .021, .028, "steel", 18, (0, 1, 0))
    n_sp = 32
    grip_pts = [
        (math.sin(math.tau * i / n_sp) * .068, col_y - .010, .346 + grip_dz + math.cos(math.tau * i / n_sp) * .062)
        for i in range(n_sp + 1)
    ]
    c.tube("Hawker spade grip ring", grip_pts, .0115, "rubber", 3)
    c.rod("Spade cross bar", (-.062, col_y - .010, .326 + grip_dz), (.062, col_y - .010, .326 + grip_dz), .0085, "tubular", 12)
    c.disk("Dunlop firing housing", (-.026, col_y - .020, .372 + grip_dz), .015, .014, "brass", 20)
    c.disk("Dunlop firing collar", (-.026, col_y - .028, .372 + grip_dz), .0115, .008, "steel", 18)
    c.disk("Dunlop firing button", (-.026, col_y - .033, .372 + grip_dz), .0078, .008, "red", 16)
    c.rod("Brake lever hinge", (-.052, col_y - .003, .364 + grip_dz), (-.052, col_y + .011, .364 + grip_dz), .0055, "steel", 10)
    c.tube("Pneumatic brake lever", [
        (-.052, col_y + .009, .364 + grip_dz), (-.018, col_y + .019, .358 + grip_dz),
        (.028, col_y + .017, .346 + grip_dz), (.046, col_y + .007, .334 + grip_dz),
    ], .0055, "alloy", 3)
    c.tube("Column brake and gun loom", [
        (-.026, col_y - .005, .346 + grip_dz), (-.018, col_y - .001, .280), (-.016, col_y - .007, .165), (-.018, col_y - .001, .080),
    ], .0040, "rubber", 3)
    c.animated_specs.append(("ControlColumn", [o for o in c.group.objects if o not in col_before],
                             (0.0, col_y, .076), None))


# ---------------------------------------------------------------------------
# Bubble Sliding Hood, Flat Armoured Windscreen, Quarter Panes & Framing (BVH-Fitted!)
# ---------------------------------------------------------------------------


def build_canopy(c: TempestShowcaseCockpit, ext: dict) -> list[tuple[float, float, float]]:
    ws_bvh = ext["windscreen_bvh"]
    hood_bvh = ext["hood_bvh"]
    sill_table = ext["sill_table"]
    armour_corners = ext["armour_corners"]
    front_y = ext["front_y"]
    bow_y = ext["bow_y"]
    rear_y = ext["rear_y"]

    # 1. Exact flat laminated armoured front windscreen (`ArmourPane`) from exterior `Canopy`!
    c.pane("ArmourPane", armour_corners)
    c_bl, c_br, c_tr, c_tl = [Vector(p) for p in armour_corners]
    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    ws_mid = (c_bl + c_br + c_tr + c_tl) * 0.25

    # Green-tinted laminated armoured glass bevel edge (`CockpitArmourEdge` in TOML)
    outer_glass = [Vector(v) + (ws_mid - Vector(v)).normalized() * 0.008 + pane_n * 0.002 for v in armour_corners]
    inner_glass = [p + pane_n * 0.020 + (ws_mid - p).normalized() * 0.004 for p in outer_glass]
    c.mesh("Armour polished edges", [*outer_glass, *inner_glass],
           [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in (0, 1, 3)], "armour_edge", smooth=False)

    # Heavy machined windscreen armour extrusion (`Windscreen armour extrusion*` & `Windscreen sealing strip*` in TOML)
    rebate_prof = [
        (-0.0105, -0.002), (0.0105, -0.002),
        (0.0120, 0.004), (0.0110, 0.014),
        (0.0075, 0.019), (0.0048, 0.022),
        (-0.0048, 0.022), (-0.0075, 0.019),
        (-0.0110, 0.014), (-0.0120, 0.004),
    ]
    foot_rebate_prof = [(u * 0.72, v * 0.72) for u, v in rebate_prof]
    seal_prof = [(-0.0028, 0.000), (0.0028, 0.000), (0.0028, 0.004), (-0.0028, 0.004)]
    # Frame bottom foot (0) and side A-pillars (1, 3); omit straight top chord (2) so the
    # curved `fore_bow` (`Hood slim alloy bow`) forms one clean Hawker windscreen arch (no double bar/slit).
    for i in (0, 1, 3):
        a = Vector(armour_corners[i])
        b = Vector(armour_corners[(i + 1) % 4])
        pts_edge = [a.lerp(b, k / 6) for k in range(7)]
        prof_i = foot_rebate_prof if i == 0 else rebate_prof
        c.swept_section(
            "Windscreen armour extrusion", pts_edge, prof_i,
            lambda _p: pane_n, "frame", split_deg=24.0,
            flange_mat="flange", flange_edges=(6, 7, 8),
        )
        seal_pts = [p + pane_n * 0.003 for p in pts_edge]
        c.swept_section("Windscreen sealing strip", seal_pts, seal_prof,
                        lambda _p: pane_n, "rubber", split_deg=35.0)
        if i in (1, 3):
            for t in (.20, .50, .80):
                bp = a.lerp(b, t) + pane_n * 0.022
                c.disk("Windscreen hex bolt", bp, .0034, .0038, "alloy", 6, tuple(pane_n))

    # 2. Blown Teardrop Sliding Hood (`HoodPane`) + Curved Perspex Quarter Panes (`QuarterPanes` -> `Perspex quarter*`)
    hood_ys = [rear_y + i * (bow_y - rear_y) / 54.0 for i in range(55)]
    hood_rings = [sample_hood_ring(y, hood_bvh, sill_table, count=37) for y in hood_ys]
    hood_mesh = c.skin("HoodPane", hood_rings, "glass", smooth=True)
    hood_mesh.data.name = "HoodPane"
    c.live.append(hood_mesh)

    # Quarter panes flanking the flat ArmourPane (each part named `Perspex quarter` for TOML, joined as `QuarterPanes`)
    # The aft rib (k=14) follows the exact fore_bow arch at y=bow_y (zero Y-drift slit against HoodPane!).
    fore_bow_q = sample_hood_ring(bow_y, hood_bvh, sill_table, count=37)
    quarters = []
    q_sills: dict[int, list[tuple[float, float, float]]] = {}
    q_shoulders: dict[int, list[tuple[float, float, float]]] = {}
    q_fronts: dict[int, list[tuple[float, float, float]]] = {}
    for side in (-1, 1):
        foot_pt = Vector(armour_corners[1 if side > 0 else 0])
        top_pt = Vector(armour_corners[2 if side > 0 else 3])
        # Extract the exact bow arch segment from top_pt down to the sill at y=bow_y
        half_bow = fore_bow_q[:19] if side > 0 else list(reversed(fore_bow_q[18:]))
        i_top = min(range(len(half_bow)), key=lambda i: abs(half_bow[i][0] - top_pt.x) + abs(half_bow[i][2] - top_pt.z))
        bow_seg = list(reversed(half_bow[:i_top + 1]))  # top_pt -> sill
        bow_row = []
        for j in range(13):
            u = j / 12.0 * max(1, len(bow_seg) - 1)
            i0 = min(int(u), max(0, len(bow_seg) - 2))
            frac = u - i0
            p_b = Vector(bow_seg[i0]).lerp(Vector(bow_seg[min(i0 + 1, len(bow_seg) - 1)]), frac)
            bow_row.append((side * abs(p_b.x), p_b.y, p_b.z))
        q_ribs = []
        sill_pts = []
        shoulder_pts = []
        front_edge_pts = []
        for k in range(15):
            t = k / 14.0
            if k == 14:
                row = bow_row
            else:
                p_edge = foot_pt.lerp(top_pt, t)
                y_k = p_edge.y
                sx, sz = interp_sill(y_k, sill_table)
                p_sill = snap_to_bvh((side * sx, y_k, sz), ws_bvh)
                p_sill = Vector((side * abs(p_sill.x), y_k, p_sill.z))
                row = []
                for j in range(13):
                    u = j / 12.0
                    guess = p_edge.lerp(p_sill, u)
                    snapped = snap_to_bvh((guess.x, y_k, guess.z), ws_bvh)
                    row.append((side * abs(snapped.x), snapped.y, snapped.z))
            if k == 0:
                front_edge_pts = list(row)
            sill_pts.append(row[-1])
            shoulder_pts.append(row[0])
            q_ribs.append(row if side > 0 else list(reversed(row)))
        quarters.append(c.skin("Perspex quarter", q_ribs, "glass", smooth=True))
        q_sills[side] = sill_pts
        q_shoulders[side] = shoulder_pts
        q_fronts[side] = front_edge_pts
    qp_joined = join_cockpit_meshes("QuarterPanes", quarters, c.group)
    qp_joined.data.name = "QuarterPanes"
    c.live.append(qp_joined)

    # 3. Slim Machined Canopy Bows (`Hood slim alloy bow*`), Quarter Sills/Shoulders & Slide Tracks (`Canopy slide track*`)
    bow_prof = [
        (-0.0105, 0.0000), (0.0105, 0.0000),
        (0.0115, 0.0035), (0.0105, 0.0110),
        (0.0072, 0.0145), (0.0062, 0.0185),
        (0.0036, 0.0205), (-0.0036, 0.0205),
        (-0.0062, 0.0185), (-0.0072, 0.0145),
        (-0.0105, 0.0110), (-0.0115, 0.0035),
    ]
    rear_prof = [(u * 0.78, v * 0.80) for u, v in bow_prof]

    fore_bow = sample_hood_ring(bow_y, hood_bvh, sill_table, count=37)
    rear_bow = sample_hood_ring(rear_y + 0.010, hood_bvh, sill_table, count=37)

    for bow, prof, screw_indices, bow_y_c in (
        (fore_bow, bow_prof, (3, 8, 13, 18, 23, 28, 33), bow_y),
        (rear_bow, rear_prof, (9, 18, 27), rear_y + 0.010),
    ):
        ctr = Vector((0.0, bow_y_c, 0.58))
        c.swept_section(
            "Hood slim alloy bow", bow, prof,
            lambda p, center=ctr: (center - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
        )
        seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.004 + Vector((0, 0.002, 0)) for p in bow]
        c.swept_section("Windscreen sealing strip", seal_pts, seal_prof,
                        lambda p, center=ctr: (center - p).normalized(), "rubber", split_deg=35.0)
        for idx in screw_indices:
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * .020), .0028, tuple(in_n))
        # Stamped bow: domed rivets on the channel's inner face between the slotted screws
        # (IL-2 reference: riveted bows with flange lips, not bare extrusions).
        depth = max(v for _, v in prof)
        for idx in range(2, len(bow) - 2, 2):
            if any(abs(idx - si) <= 1 for si in screw_indices):
                continue
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.rivet("Canopy bow rivet", tuple(p + in_n * (depth - .0002)), tuple(in_n), .0019, "frame")

    sill_prof = [
        (-0.0090, 0.000), (0.000, 0.000), (0.0090, 0.000),
        (0.0100, 0.004), (0.0090, 0.012), (0.0052, 0.015),
        (0.000, 0.015), (-0.0052, 0.015), (-0.0090, 0.012),
        (-0.0100, 0.004),
    ]
    shoulder_prof = [(u * 0.65, v * 0.65) for u, v in sill_prof]
    for side in (-1, 1):
        # Sliding canopy sill track along CanopyHoodGlass (`Canopy slide track*` in TOML)
        idx = 0 if side > 0 else 36
        pts = [r[idx] for r in hood_rings]
        c.swept_section(
            "Canopy slide track", pts, sill_prof,
            lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.50)).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        track_pts = [(p[0] - side * 0.006, p[1], p[2] + 0.003) for p in pts]
        c.tube("Canopy slide track rail", track_pts, .0050, "steel", 3)
        for p in pts[4:-4:8]:
            c.screw((p[0] - side * 0.013, p[1], p[2] + 0.002), .0028, (-side, 0, 1))

        # Windscreen quarter sill extrusion (`Windscreen quarter sill*`; A-pillars are already framed cleanly above)
        c.swept_section(
            "Windscreen quarter sill", q_sills[side], sill_prof,
            lambda _p, s=side: Vector((-s * 0.78, 0.0, -0.62)).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        # Watertight quarter sill fairing closing q_sills directly into cockpit wall & cowl deck (zero terrain slit!)
        fuse_bvh = ext["fuselage_bvh"]
        sill_top = []
        sill_bot = []
        for p in q_sills[side]:
            px, py, pz = p
            x_t = side * (abs(px) - 0.005)
            z_b = pz - 0.078
            ox_bot = fuselage_outer_x(py, min(z_b, 0.58), fuse_bvh) - 0.018
            x_b = side * min(abs(px) - 0.010, ox_bot)
            sill_top.append((x_t, py, pz - 0.002))
            sill_bot.append((x_b, py, z_b))
        c.skin("Windscreen quarter sill fairing",
               [sill_top, sill_bot] if side > 0 else [sill_bot, sill_top],
               "panel", thickness=0.005, smooth=True)

    # Watertight matte-black sealing apron closing the ENTIRE front windscreen & quarter-pane base
    # from port sill -> c_bl -> c_br -> starboard sill straight down into cowl deck (zero corner slits!)
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh_all = ext["canopy_bvh"]
    full_front_pts = (
        list(reversed(q_fronts[-1]))[:-1]
        + [tuple(c_bl.lerp(c_br, k / 10.0)) for k in range(11)]
        + q_fronts[1][1:]
    )
    apron_top = []
    apron_bot = []
    for pt in full_front_pts:
        py = pt[1] - 0.008
        pz = pt[2] + 0.012
        ax = abs(pt[0])
        h_can, _, _, _ = canopy_bvh_all.ray_cast(Vector((0.0, py, pz)), Vector((1.0, 0.0, 0.0)), 0.50)
        if h_can is not None:
            ax = min(ax, float(h_can.x) - 0.004)
        px_t = math.copysign(max(0.0, ax), pt[0]) if abs(pt[0]) > 1e-4 else 0.0
        zb = pt[2] - 0.085
        ox_b = fuselage_outer_x(py - 0.010, min(zb, 0.58), fuse_bvh) - 0.018
        px_b = math.copysign(min(abs(px_t), ox_b), px_t) if abs(px_t) > 1e-4 else 0.0
        apron_top.append((px_t, py, pz))
        apron_bot.append((px_b, py - 0.012, zb))
    c.skin("Windscreen base sealing apron", [apron_top, apron_bot], "panel", thickness=0.005, smooth=True)

    # Slim interior rear-view mirror mounted cleanly under curved windscreen top bow (`fore_bow` crown)
    crown_z = float(fore_bow[len(fore_bow) // 2][2])
    bz_mir = float(c_tl.z)
    c.rod("Mirror stem", (0.0, bow_y - .002, crown_z - .006), (0.0, bow_y - .022, bz_mir - .030), .0045, "steel", 12)
    c.box("Mirror housing", (0.0, bow_y - .024, bz_mir - .034), (.082, .016, .026), "frame", .005)
    c.box("Mirror glass", (0.0, bow_y - .033, bz_mir - .034), (.074, .005, .020), "mirror", .002)

    return fore_bow, armour_corners


# ---------------------------------------------------------------------------
# Stepped RAF Blind-Flying Panel, Napier Sabre IIA/IIB Gauges & Mk IIE Gyro Gunsight
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: TempestShowcaseCockpit, armour_corners) -> None:
    # 1. Main Instrument Panel Carrier + Crinkle Panel Face (`TempestCockpitPanelFace`) tilted ~6.5 deg!
    tilt_x = math.atan(0.114)
    car = c.plate("Instrument panel carrier", PANEL_XZ, PANEL_Y, .032, "panel", .004)
    car.data.transform(Matrix.Translation((0.0, -PANEL_Y - 0.016, -0.420)))
    car.rotation_euler = (-tilt_x, 0.0, 0.0)
    car.location = (0.0, PANEL_Y + 0.016, 0.420)
    face_verts = [(x, _panel_y(z) - .002, z) for x, z in PANEL_XZ]
    c.mesh("Instrument panel face", face_verts, [tuple(range(len(PANEL_XZ)))], "panel_face")

    # Smooth high-resolution 25-pt matte black rubber anti-glare rolled brow cleanly framing panel arch
    arch_ctrl = [Vector(p) for p in PANEL_XZ[3:-1]]
    brow_pts = []
    for si in range(len(arch_ctrl) - 1):
        p0, p1 = arch_ctrl[si], arch_ctrl[si + 1]
        for k in range(3 if si < len(arch_ctrl) - 2 else 4):
            u = k / 3.0
            px = p0.x + (p1.x - p0.x) * u
            pz = p0.y + (p1.y - p0.y) * u + .004
            brow_pts.append((px, _panel_y(pz) - .010, pz))
    c.tube("Padded rolled brow", brow_pts, .0105, "rubber", 4)

    # 2. Stepped Shock-Mounted RAF Standard 6-Pack Blind-Flying Panel (matte black crinkle on 4 rubber mounts)
    blind_xz = [
        (-.172, .308), (.172, .308), (.172, .530), (.154, .552),
        (-.154, .552), (-.172, .530),
    ]
    bplate = c.plate("Shock-mounted blind-flying panel", blind_xz, PANEL_Y - .020, .018, "blind", .004)
    bplate.data.transform(Matrix.Translation((0.0, -(PANEL_Y - .011), -0.430)))
    bplate.rotation_euler = (-tilt_x, 0.0, 0.0)
    bplate.location = (0.0, PANEL_Y - .011, 0.430)
    for x, z in ((-.156, .324), (.156, .324), (.150, .534), (-.150, .534)):
        ym = _panel_y(z) - .020
        c.disk("Resilient mounting washer", (x, ym - .003, z), .0085, .007, "rubber", 16)
        c.screw((x, ym - .008, z), .0036)

    # 3. Full AP 2458C Fig. 1 Instrument Suite (all 14 moving nodes incl. live NeedleFlap & compass)
    gauges = (
        # Standard RAF Blind-Flying 6-Pack (center board, item unnumbered key Fig. 1)
        ("Airspeed", -.112, .484, .042, "needle", "black"),
        ("Horizon", .000, .490, .045, "horizon", "black"),
        ("Climb", .112, .484, .040, "needle", "black"),
        ("Altitude", -.112, .374, .042, "needle", "black"),
        ("Direction", .000, .376, .044, "card", "black"),
        ("Turn", .112, .374, .040, "needle", "black"),
        # Starboard Napier Sabre IIA/IIB Engine & Fuel Group (Spec 0139 / AP 2458C Fig. 1 items 16-25)
        ("Rpm", .222, .556, .034, "needle", "black"),
        ("Boost", .294, .526, .026, "needle", "black"),
        ("WingFuel", .292, .464, .024, None, "bakelite_brown"),
        ("Fuel", .216, .464, .028, "needle", "bakelite_brown"),
        ("OilTemp", .292, .394, .025, "needle", "bakelite_brown"),
        ("Coolant", .288, .324, .027, "needle", "bakelite_brown"),
        # Port AP 2458C Upper & Oxygen Twin-Regulator Group (items 4, 5, 6, 8, 10, 26)
        ("Undercarriage", -.252, .524, .027, None, "black"),
        ("OxygenAlt", -.258, .402, .018, None, "black"),
        ("OxygenSupply", -.212, .402, .018, None, "black"),
        ("BrakeAir", -.226, .324, .027, None, "bakelite_brown"),
    )
    for name, x, z, r, action, bmat in gauges:
        in_blind = (-.172 < x < .172 and .308 <= z <= .552)
        y = _panel_y(z) - (.022 if in_blind else .003)
        c.instrument(name, x, y, z, r, action, bezel_mat=bmat)

    c.needle("NeedleAltitudeThousands", (-.112, _panel_y(.374) - .032, .374), .042 * .58, .0026)
    c.live.append(c.disk("SlipBall", (.112, _panel_y(.374) - .032, .357), .0042, .005, "ink", 18))

    # Port vertical Flap position strip (AP 2458C Fig. 1 item 10, upper-left brow, live NeedleFlap)
    fx_i, fz_i = -.190, .558
    fy_i = _panel_y(fz_i) - .004
    c.box("Flap indicator housing", (fx_i, fy_i, fz_i), (.034, .016, .068), "black", .002)
    fcard = c.card("Flap dial", [
        (fx_i - .013, fy_i - .009, fz_i - .028), (fx_i + .013, fy_i - .009, fz_i - .028),
        (fx_i + .013, fy_i - .009, fz_i + .028), (fx_i - .013, fy_i - .009, fz_i + .028),
    ], [(0, 1, 2, 3)], "dial")
    set_card_uvs(fcard, lambda vi: c.uv("Flap", *((.31, .09), (.69, .09), (.69, .91), (.31, .91))[vi]))
    c.atlas_objects.add(fcard)
    c.covers.append(c.mesh("Flap glass", [
        (fx_i - .013, fy_i - .013, fz_i - .028), (fx_i + .013, fy_i - .013, fz_i - .028),
        (fx_i + .013, fy_i - .013, fz_i + .028), (fx_i - .013, fy_i - .013, fz_i + .028),
    ], [(0, 1, 2, 3)], "glass"))
    c.needle("NeedleFlap", (fx_i, fy_i - .011, fz_i + .021), .022, .0016, horizontal=True)

    # Twin Mk VIIIC Oxygen Regulator plate & bezel framing OxygenAlt + OxygenSupply (Fig. 1 item 5)
    c.box("Oxygen regulator frame", (-.235, _panel_y(.402) - .002, .402), (.092, .010, .048), "frame", .003)
    c.placard_front("Oxygen", -.235, _panel_y(.437) - .008, .437, .088, .024, tilt_deg=-6.5)

    # Port Watch holder (item 3), Warning light (4), Starter & booster-coil (7), Contactor (8-9)
    wx, wz = -.304, .388
    wy = _panel_y(wz) - .004
    c.box("Watch holder backing plate", (wx, wy, wz), (.046, .010, .052), "frame", .003)
    c.box("Watch holder leather pad", (wx, wy - .006, wz), (.038, .006, .044), "leather", .002)
    c.strip("Watch holder leather strap", (wx, wy - .010, wz - .020), (wx, wy - .010, wz + .020), .011, .003, "leather")
    c.disk("Watch holder brass buckle", (wx, wy - .012, wz), .007, .004, "brass", 16)
    c.disk("Undercarriage warning light bezel", (-.296, _panel_y(.524) - .004, .524), .0065, .006, "steel", 16)
    c.disk("Undercarriage warning light", (-.296, _panel_y(.524) - .008, .524), .0042, .005, "red", 16)
    for cx_sw, cz_sw, nm_sw in (
        (-.260, .470, "Starter switch"), (-.232, .470, "Booster coil switch"),
        (-.300, .478, "Contactor switch"), (-.300, .442, "Remote contactor"),
    ):
        cy_sw = _panel_y(cz_sw) - .004
        c.box(f"{nm_sw} plate", (cx_sw, cy_sw, cz_sw), (.020, .008, .026), "black", .002)
        c.rod(f"{nm_sw} toggle", (cx_sw, cy_sw - .004, cz_sw), (cx_sw, cy_sw - .016, cz_sw + .006), .0024, "alloy", 10)

    # Starboard vertical edgewise OilPressure gauge (item 22) & CompassCardHolder (item 20)
    ox_p, oz_p = .222, .394
    oy_p = _panel_y(oz_p) - .004
    c.box("Oil pressure edgewise bezel", (ox_p, oy_p, oz_p), (.030, .016, .054), "bakelite_brown", .003)
    op_card = c.card("OilPressure dial", [
        (ox_p - .012, oy_p - .009, oz_p - .023), (ox_p + .012, oy_p - .009, oz_p - .023),
        (ox_p + .012, oy_p - .009, oz_p + .023), (ox_p - .012, oy_p - .009, oz_p + .023),
    ], [(0, 1, 2, 3)], "dial")
    set_card_uvs(op_card, lambda vi: c.uv("OilPressure", *((.295, .09), (.705, .09), (.705, .91), (.295, .91))[vi]))
    c.atlas_objects.add(op_card)
    c.covers.append(c.mesh("OilPressure glass", [
        (ox_p - .012, oy_p - .013, oz_p - .023), (ox_p + .012, oy_p - .013, oz_p - .023),
        (ox_p + .012, oy_p - .013, oz_p + .023), (ox_p - .012, oy_p - .013, oz_p + .023),
    ], [(0, 1, 2, 3)], "glass"))

    ch_x, ch_z = .222, .264
    ch_y = _panel_y(ch_z) - .003
    c.box("CompassCardHolder frame", (ch_x, ch_y, ch_z), (.032, .008, .038), "brass", .002)
    ch_c = c.card("CompassCardHolder label", [
        (ch_x - .013, ch_y - .005, ch_z - .016), (ch_x + .013, ch_y - .005, ch_z - .016),
        (ch_x + .013, ch_y - .005, ch_z + .016), (ch_x - .013, ch_y - .005, ch_z + .016),
    ], [(0, 1, 2, 3)], "dial")
    set_card_uvs(ch_c, lambda vi: c.uv("CompassCardHolder", *((.17, .10), (.83, .10), (.83, .90), (.17, .90))[vi]))
    c.atlas_objects.add(ch_c)

    # AP 2458C Fig. 1 items 24-25: Fuel Pressure & Power Failure warning lights on STARBOARD engine panel!
    for lamp_name, lx_w, lz_w, pkey in (
        ("FuelPressureWarningLamp", .204, .340, "FuelLamp"),
        ("PowerFailureWarningLamp", .204, .310, "PowerLamp"),
    ):
        ly_w = _panel_y(lz_w) - .005
        c.disk(lamp_name + " bezel", (lx_w, ly_w, lz_w), .0065, .006, "steel", 16)
        lamp = c.disk(lamp_name, (lx_w, ly_w - .005, lz_w), .0042, .006, "red", 16)
        c.live.append(lamp)
        c.placard_front(pkey, lx_w + .027, ly_w - .001, lz_w, .034, .011, tilt_deg=-6.5)

    # 4. AP 2458C Center Upper Brow (items 11-15: 3 spare bulbs + 4 dimmer rheostat knobs — NO U/C box!)
    brow_z = .584
    brow_y = _panel_y(brow_z) - .012
    c.plate("Upper service ledge", [(-.156, .556), (.156, .556), (.142, .616), (-.142, .616)], brow_y + .004, .016, "blind", .004)
    c.strip("Instrument shelf rail", (-.158, brow_y - .004, .554), (.158, brow_y - .004, .554), .010, .010, "frame")
    c.placard_front("Dimmer", 0.0, brow_y - .002, .568, .084, .019, tilt_deg=-6.5)
    for bx_s in (-.026, 0.0, .026):
        c.disk("Spare bulb holder", (bx_s, brow_y - .006, .592), .0055, .010, "brass", 14)
        c.disk("Spare bulb cap", (bx_s, brow_y - .012, .592), .0048, .006, "steel", 14)
    for dx_k, dz_k in ((-.126, .592), (-.088, .578), (.088, .578), (.126, .592)):
        c.disk("Dimmer knob base", (dx_k, brow_y - .004, dz_k), .0105, .008, "black", 16)
        c.disk("Dimmer knob grip", (dx_k, brow_y - .012, dz_k), .0085, .010, "bakelite_brown", 14)

    # 5. Armament Control & Sabre Engine Starting (Port Lower Board, Fig. 1 items 1-2 + gun switch)
    c.box("Armament control housing", (-.294, _panel_y(.262) - .006, .262), (.076, .022, .054), "frame", .004)
    c.placard_front("Armament", -.294, _panel_y(.278) - .019, .278, .070, .018, tilt_deg=-6.5)
    for cx_a, mat_a in ((-.312, "red"), (-.276, "yellow")):
        ay_a = _panel_y(.252) - .018
        c.disk("Armament master ring", (cx_a, ay_a, .252), .0068, .006, "steel", 14)
        c.rod("Armament toggle", (cx_a, ay_a - .003, .252), (cx_a, ay_a - .014, .259), .0028, mat_a, 10)
    c.box("Ignition switch plate", (-.126, _panel_y(.262) - .005, .262), (.106, .018, .052), "frame", .004)
    c.placard_front("Starting", -.126, _panel_y(.276) - .016, .276, .092, .021, tilt_deg=-6.5)
    for mx in (-.156, -.126):
        my_m = _panel_y(.252) - .015
        c.disk("Magneto switch boss", (mx, my_m, .252), .0058, .008, "black", 14)
        c.rod("Magneto toggle", (mx, my_m - .004, .252), (mx, my_m - .015, .258), .0024, "steel", 10)
    c.disk("Coffman starter rim", (-.094, _panel_y(.252) - .015, .252), .0085, .008, "brass", 16)
    c.disk("Coffman starter cap", (-.094, _panel_y(.252) - .021, .252), .0062, .007, "black", 16)
    c.placard_front("Limits", 0.0, _panel_y(.282) - .004, .282, .090, .020, tilt_deg=-6.5)

    # 6. Horizontal Face-Up RAF P.8 / P.11 Magnetic Compass in Lower Center Cradle (AP 2458C Fig. 3 item 55)
    p8_tilt = -math.radians(72.0)
    p8_ctr = Vector((0.0, .425, .212))
    p8_n = Vector((0.0, -math.cos(math.radians(72.0)), math.sin(math.radians(72.0)))).normalized()
    p8_up = Vector((0.0, math.sin(math.radians(72.0)), math.cos(math.radians(72.0)))).normalized()
    c.rod("Compass pedestal post", (0.0, .418, .042), (0.0, .425, .198), .015, "frame", 14)
    c.box("Compass cradle bracket", (0.0, .428, .200), (.106, .094, .022), "frame", .006, rotation=(p8_tilt, 0, 0))
    for side in (-1, 1):
        c.rod("Compass cradle strut", (side * .046, .432, .208), (side * .046, _panel_y(.258) + .010, .258), .0058, "steel", 10)
    c.disk("P8 compass housing", tuple(p8_ctr - p8_n * .018), .047, .036, "black", 32, tuple(p8_n))
    bezel_pts = [
        tuple(p8_ctr + p8_n * .003 + Vector((math.cos(math.tau * i / 36) * .044, 0, 0))
              + p8_up * (math.sin(math.tau * i / 36) * .044))
        for i in range(37)
    ]
    c.tube("P8 compass grid bezel", bezel_pts, .0050, "steel", 2)
    cc_obj = c.face("CompassCard", tuple(p8_ctr + p8_n * .004), .039, "Compass", facing="up")
    cc_obj.rotation_euler = (p8_tilt, 0.0, 0.0)
    c.live.append(cc_obj)
    c.covers.append(c.face_oriented("Compass glass", tuple(p8_ctr + p8_n * .008), .040, p8_n, p8_up, facing="up"))
    c.strip("Compass lubber index", tuple(p8_ctr + p8_n * .006 + p8_up * .028),
            tuple(p8_ctr + p8_n * .006 + p8_up * .038), .0024, .0024, "ink")

    # 7. Signature Heavy Black Hawker Tubular Gunsight Crossbar & Short Forward Coaming Stays
    # Real Hawker bubbletop photos & IL-2 Tempest V prove ZERO tubes rise across the windscreen glass;
    # the crossbar is braced forward into the upper panel/coaming bulkhead strictly below the glass.
    arch_pts = []
    for k in range(21):
        t = -1.0 + 2.0 * k / 20.0
        ax = t * 0.308
        ay = 0.506 + 0.036 * (t * t)
        az = 0.610 - 0.088 * (abs(t) ** 2.1)
        arch_pts.append((ax, ay, az))
    c.tube("Hawker windscreen crash arch", arch_pts, .0135, "tubular", 4)
    for side in (-1, 1):
        a_lo = (side * .082, .508, .605)
        a_fwd = (side * .092, .572, .616)
        c.rod("Hawker crossbar forward stay", a_lo, a_fwd, .0078, "tubular", 14)
        c.disk("Crash arch gusset collar", a_lo, .0155, .020, "frame", 14, (1, 0, 0))
        c.box("Crossbar stay foot", a_fwd, (.022, .024, .022), "frame", .003)
        c.box("Crash arch foot", (side * .308, .542, .522), (.028, .034, .032), "frame", .004)

    # 8. Shared Ferranti G.G.S. Mk IID Gyro Gunsight + Sculpted DCushion on Crash-Arch Crest (eye-aligned, 0 reticle clip!)
    cy_sight, cz_sight = 0.475, 0.737
    ggs = ggs_mk2d_assembly(0.0, cy_sight, cz_sight, glass_tilt_deg=45.0)
    c.disk("Sight arch clamp collar", (0.0, .506, .610), .0175, .048, "frame", 20, (1, 0, 0))
    for part_k, mk in (
        ("mounting_cradle", "frame"), ("housing_body", "blind"),
        ("range_drum", "steel"), ("rheostat_boss", "brass"),
        ("ear_left", "steel"), ("ear_right", "steel"),
    ):
        gv, gf = ggs[part_k]
        if part_k == "range_drum":
            gv = [(x + 0.014, y, z) for x, y, z in gv]
        c.mesh(f"Ggs {part_k}", gv, gf, mk, smooth=part_k in {"range_drum", "rheostat_boss"})
    c.box("Ggs range collar", (-0.036, cy_sight - .002, cz_sight - .078), (.028, .046, .044), "frame", .002)
    # Fold sun-filter glass horizontally up atop combiner ears via twin hinge arms (0 mm floating, 0 deg clear!)
    c.box("Ggs hinged sun filter", (0.0, cy_sight + .028, cz_sight + .040), (.100, .024, .005), "armour_edge", .001)
    for side_f in (-1, 1):
        c.rod("Ggs sun filter arm", (side_f * .048, cy_sight - .030, cz_sight - .032),
              (side_f * .048, cy_sight + .026, cz_sight + .040), .0030, "steel", 8)
    c.placard_front("Sight", 0.0, cy_sight - .045, cz_sight - .102, .072, .022)
    dc = DCushion(0.0, cy_sight - .044, cz_sight - .086, cz_sight - .066, cz_sight - .046,
                  .043, .014, .003, .005, corner_radius=.007)
    c.plate("Ggs crash pad mount", dc.outline(48, inflate=.0015), cy_sight - .044, .003, "black", .0008)
    dv, df = dc.mesh(nx=40, nz=20)
    c.mesh("Gyro forehead crash pad", dv, df, "leather", smooth=True, split_deg=60.0)
    c.tube("Gyro sight power lead", [
        (.042, cy_sight + .010, cz_sight - .088), (.062, .530, .646), (.068, .565, .636),
    ], .0034, "rubber", 2)

    # Exact eye-aligned ReflectorPane centered at (0.000, +0.475, 0.737) -> 0.00 mm offset, +15 mm forward of bow!
    half_w, tilt_r = 0.049, math.radians(45.0)
    dy_p = 0.049 * math.cos(tilt_r)
    dz_p = 0.049 * math.sin(tilt_r)
    refl_pane = [
        (-half_w, cy_sight - dy_p, cz_sight - dz_p), (half_w, cy_sight - dy_p, cz_sight - dz_p),
        (half_w, cy_sight + dy_p, cz_sight + dz_p), (-half_w, cy_sight + dy_p, cz_sight + dz_p),
    ]
    c.pane("ReflectorPane", refl_pane)
    rn = (Vector(refl_pane[1]) - Vector(refl_pane[0])).cross(Vector(refl_pane[3]) - Vector(refl_pane[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0038) for p in refl_pane]
    c.mesh("Reflector glass edge", [*refl_pane, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)


# ---------------------------------------------------------------------------
# Port & Starboard Hawker Controls (AP 2458C Figs. 2 & 3, Live Movable Levers)
# ---------------------------------------------------------------------------


def build_sidewall_controls(c: TempestShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    def wall_anchor_x(side: int, y: float, z: float) -> float:
        ox = fuselage_outer_x(y, max(0.04, min(0.58, z)), fuse_bvh)
        return side * min(0.351, ox - 0.026)

    # ==================== PORT SIDEWALL CONTROLS (-X, AP 2458C Fig. 2) ====================

    # 1. Curved Hawker Throttle / Prop-Pitch / Supercharger / Boost-Cutout Quadrant (y = +0.345)
    qx, qy, qz = -.300, .345, .315
    quad_parts = [c.box("Port quadrant chassis", (qx, qy, qz), (.118, .210, .096), "frame", .009)]
    for my in (.262, .428):
        quad_parts.append(c.rod("Quadrant wall mount", (qx, my, qz), (wall_anchor_x(-1, my, qz), my, qz), .0085, "tubular", 10))
    join_meshes("Port throttle quadrant", quad_parts, c.group)
    c.placard_console("Power", -.288, qy + .085, qz + .052, .092, .026, side=-1, slope_deg=0.0, along_y=False)

    # Live ThrottleLever + PropLever + static Supercharger & Radiator levers
    for lx, ly_tip, lz_tip, grip_mat, lname in (
        (-.324, qy + .052, .465, "black", "ThrottleLever"),
        (-.298, qy + .012, .448, "alloy", "PropLever"),
        (-.272, qy - .022, .416, "red", "Supercharger"),
        (-.248, qy + .030, .392, "yellow", "Radiator"),
    ):
        c.box("Quadrant slot cheek", (lx, qy - .010, .358), (.012, .126, .010), "black", .002)
        l_before = set(c.group.objects)
        c.rod(f"{lname} lever lower", (lx, qy, .302), (lx, qy - .002, .358), .0070, "steel", 12)
        c.rod(f"{lname} lever arm", (lx, qy - .002, .358), (lx, ly_tip, lz_tip), .0068, "steel", 12)
        if lname == "ThrottleLever":
            c.disk("Throttle lever collar", (lx, ly_tip, lz_tip), .010, .014, "steel", 14, (1, 0, 0))
            c.rod("Throttle grip cylinder", (lx - .024, ly_tip, lz_tip), (lx + .024, ly_tip, lz_tip), .0135, "rubber", 22)
            c.disk("Throttle grip endcap", (lx + .026, ly_tip, lz_tip), .012, .005, "brass", 16, (1, 0, 0))
            c.disk("Throttle R/T button", (lx - .026, ly_tip, lz_tip), .006, .005, "red", 12, (1, 0, 0))
        else:
            c.knob_sculpted(f"{lname} grip knob", lx, ly_tip, lz_tip, .0095, .011, .0095, grip_mat)
        if lname in {"ThrottleLever", "PropLever"}:
            c.animated_specs.append((lname, [o for o in c.group.objects if o not in l_before],
                                     (lx, qy, .302), None))
    c.rod("Quadrant friction axle", (qx, qy, qz + .010), (-.238, qy, qz + .010), .007, "steel", 14)
    c.disk("Quadrant friction wheel", (-.236, qy, qz + .010), .020, .012, "black", 24, (1, 0, 0))

    # 2. Angled Port Hydraulic Gate (`GearLever` item 49 & `FlapLever` item 52, y = +0.478)
    hx, hy, hz = -.298, .478, .250
    hyd_parts = [
        c.box("Hydraulic selector housing", (hx, hy, hz), (.092, .128, .072), "black", .008),
        c.rod("Hydraulic wall mount", (hx, hy, hz), (wall_anchor_x(-1, hy, hz), hy, hz), .0085, "tubular", 10),
    ]
    join_meshes("Hydraulic selector bank", hyd_parts, c.group)
    c.placard_console("Hydraulic", hx + .004, hy + .044, hz + .039, .086, .025, side=-1, slope_deg=0.0, along_y=False)
    for ly, lmat, aname in ((hy - .042, "red", "GearLever"), (hy - .008, "alloy", "FlapLever"), (hy + .026, "black", None)):
        l_before = set(c.group.objects)
        c.strip("Hydraulic selector arm", (hx - .010, ly, hz + .014), (hx + .034, ly - .012, hz + .078), .009, .008, "steel")
        c.knob_sculpted("Hydraulic selector knob", hx + .036, ly - .014, hz + .081, .010, .010, .010, lmat)
        if aname is not None:
            c.animated_specs.append((aname, [o for o in c.group.objects if o not in l_before],
                                     (hx - .010, ly, hz + .014), None))
    for j in range(3):
        c.tube("Hydraulic selector pipe", [
            (hx - .016, hy + .056, hz - .012 + j * .014),
            (hx - .022, .630, hz - .025 + j * .014),
            (hx - .020, .760, hz - .025 + j * .014),
        ], .0038, "copper", 2)

    # 3. Elevator (`ElevatorTrimWheel`) & Rudder Trim Wheel Assembly (y = +0.125)
    tx, ty, tz = -.312, .125, .258
    trim_parts = [
        c.box("Trim gearbox housing", (tx, ty, tz), (.074, .186, .082), "frame", .009),
        c.rod("Trim gearbox wall mount", (tx, ty, tz), (wall_anchor_x(-1, ty, tz), ty, tz), .0085, "tubular", 10),
    ]
    join_meshes("Trim gearbox assembly", trim_parts, c.group)
    c.placard_console("Trim", tx + .004, ty + .058, tz + .044, .072, .022, side=-1, slope_deg=0.0, along_y=False)
    for wy, wr, is_elev in ((ty - .040, .048, True), (ty + .048, .032, False)):
        wx = -.268
        w_before = set(c.group.objects)
        ring_pts = [(wx, wy + wr * math.cos(math.tau * i / 28), tz + .012 + wr * math.sin(math.tau * i / 28))
                    for i in range(29)]
        c.tube("Scalloped trim wheel", ring_pts, .0075, "black", 2)
        c.rod("Trim wheel axle", (tx, wy, tz + .012), (wx + .010, wy, tz + .012), .010, "steel", 14)
        for k in range(4):
            a = math.tau * k / 4.0
            c.rod("Trim wheel spoke", (wx, wy, tz + .012),
                  (wx, wy + wr * math.cos(a), tz + .012 + wr * math.sin(a)), .0040, "steel", 8)
        if is_elev:
            c.animated_specs.append(("ElevatorTrimWheel", [o for o in c.group.objects if o not in w_before],
                                     (wx, wy, tz + .012), None))

    # 4. Large Spoked Port Hood Operating Crank (`AP 2458C Fig. 2` item 36, moved to PORT sidewall!)
    cx_cr, cy_cr, cz_cr = -.328, .240, .528
    cr_parts = [
        c.box("Canopy crank gearbox", (cx_cr, cy_cr, cz_cr), (.028, .106, .032), "tubular", .004),
        c.rod("Canopy crank wall mount", (cx_cr, cy_cr, cz_cr), (wall_anchor_x(-1, cy_cr, cz_cr), cy_cr, cz_cr), .007, "frame", 8),
        c.disk("Canopy crank boss", (-.310, cy_cr, cz_cr), .018, .012, "steel", 18, (1, 0, 0)),
        c.tube("Canopy crank wheel ring", [
            (-.304, cy_cr + .064 * math.cos(math.tau * k / 28), cz_cr - .052 + .064 * math.sin(math.tau * k / 28))
            for k in range(29)
        ], .0055, "black", 2),
        c.strip("Canopy crank arm", (-.302, cy_cr, cz_cr), (-.298, cy_cr - .052, cz_cr - .046), .009, .009, "steel"),
        c.rod("Canopy crank grip", (-.298, cy_cr - .052, cz_cr - .046), (-.266, cy_cr - .052, cz_cr - .046), .009, "black", 16),
    ]
    join_meshes("Canopy crank assembly", cr_parts, c.group)
    c.placard_side("CanopyCrank", -.312, cy_cr + .088, cz_cr - .022, .084, .023, normal_x=1.0)

    # 5. T.R. 1143 4-Button VHF Radio Controller (Port wall, y = +0.025, z = 0.415) & Handpump
    rx, ry, rz = -.310, .025, .415
    rad_parts = [
        c.box("TR 1143 radio case", (rx, ry, rz), (.074, .134, .084), "black", .008),
        c.rod("Radio wall mount", (rx, ry, rz), (wall_anchor_x(-1, ry, rz), ry, rz), .0085, "tubular", 10),
        c.box("TR 1143 face plate", (rx + .038, ry, rz), (.006, .120, .070), "panel", .002),
        c.tube("Radio braided harness", [
            (rx + .004, ry - .055, rz - .015), (rx - .022, ry - .135, rz - .085), (rx - .018, -.320, .210),
        ], .0050, "rubber", 3),
    ]
    join_meshes("TR 1143 radio assembly", rad_parts, c.group)
    c.placard_side("Radio", rx + .043, ry, rz + .020, .090, .026, normal_x=1.0)
    for i in range(5):
        py = ry - .044 + i * .022
        c.disk("Radio button collar", (rx + .043, py, rz - .016), .0068, .005, "steel", 12, (1, 0, 0))
        c.disk("Radio preset button", (rx + .048, py, rz - .016), .0048, .007, "red" if i == 4 else "black", 12, (1, 0, 0))
    pump_parts = [
        c.rod("Emergency handpump barrel", (-.334, -.020, .072), (-.316, .095, .195), .013, "steel", 16),
        c.rod("Emergency handpump rod", (-.316, .095, .195), (-.298, .142, .282), .008, "alloy", 12),
        c.rod("Handpump T-grip", (-.318, .142, .284), (-.272, .142, .284), .011, "black", 16),
    ]
    join_meshes("Emergency handpump", pump_parts, c.group)
    c.box("Cockpit UV clamp", (-.330, .420, .534), (.028, .034, .028), "tubular", .002)
    c.disk("Cockpit UV lamp body", (-.314, .412, .528), .012, .024, "black", 14, (.6, .6, -.5))

    # ==================== STARBOARD SIDEWALL CONTROLS (+X, AP 2458C Fig. 3) ====================

    # 1. Fuel Cocks Quadrant (60-62), Fuel Pressurising Cock (63) & Engine Data Card Holder (67) (NO cyan cube!)
    fx_q, fy_q, fz_q = .304, .405, .322
    fuel_parts = [
        c.box("Fuel cock quadrant housing", (fx_q, fy_q, fz_q), (.082, .132, .086), "frame", .008),
        c.rod("Fuel cock wall mount", (fx_q, fy_q, fz_q), (wall_anchor_x(1, fy_q, fz_q), fy_q, fz_q), .0085, "tubular", 10),
    ]
    for cy_f, lcol in ((fy_q - .036, "yellow"), (fy_q, "alloy"), (fy_q + .036, "red")):
        fuel_parts.append(c.strip("Fuel cock lever", (fx_q - .014, cy_f, fz_q + .018),
                                  (fx_q - .038, cy_f - .008, fz_q + .064), .008, .008, "steel"))
        fuel_parts.append(c.knob_sculpted("Fuel cock knob", fx_q - .040, cy_f - .010, fz_q + .067, .009, .009, .009, lcol))
    fuel_parts.append(c.disk("Fuel tank pressure boss", (fx_q - .042, fy_q - .022, fz_q - .018), .014, .010, "brass", 16, (1, 0, 0)))
    fuel_parts.append(c.strip("Fuel pressurising toggle", (fx_q - .046, fy_q - .022, fz_q - .018),
                               (fx_q - .046, fy_q + .010, fz_q - .012), .007, .007, "brass"))
    join_meshes("Starboard fuel cocks assembly", fuel_parts, c.group)
    c.placard_side("Tank", fx_q - .044, fy_q, fz_q + .022, .088, .022, normal_x=-1.0)

    # Engine Data Card Holder (AP 2458C Fig. 3 item 67)
    c.box("Engine data holder", (.324, .275, .435), (.014, .096, .048), "frame", .002)
    c.placard_side("DataCard", .315, .275, .435, .084, .035, normal_x=-1.0)

    # 2. Starboard Red Hood Jettison Handle (AP 2458C Fig. 3 item 59, moved cleanly to STARBOARD!)
    jx, jy, jz = .326, .285, .534
    j_parts = [
        c.box("Jettison handle bracket", (jx, jy, jz), (.028, .112, .024), "tubular", .004),
        c.rod("Jettison bracket mount", (jx, jy, jz), (wall_anchor_x(1, jy, jz), jy, jz), .007, "frame", 8),
        c.strip("Hood jettison handle", (.314, jy - .046, jz + .004), (.292, jy + .042, jz + .022), .012, .012, "red"),
        c.knob_sculpted("Jettison handle ball", .290, jy + .046, jz + .024, .0105, .0105, .0105, "red"),
    ]
    join_meshes("Hood jettison assembly", j_parts, c.group)
    c.placard_side("Jettison", .310, jy, jz - .030, .084, .022, normal_x=-1.0)

    # 3. Electrical Switches, Fuse Box, Volts Gauge (Fig. 3 item 78, moved from panel!) & Dimmer (y = +0.185)
    ex, ey, ez = .302, .185, .272
    elec_parts = [
        c.box("Electrical switch box", (ex, ey, ez), (.100, .224, .092), "black", .009),
        c.rod("Electrical box wall mount", (ex, ey, ez), (wall_anchor_x(1, ey, ez), ey, ez), .0085, "tubular", 10),
    ]
    join_meshes("Electrical switch assembly", elec_parts, c.group)
    c.placard_console("Electrical", ex - .004, ey + .086, ez + .049, .092, .025, side=1, slope_deg=0.0, along_y=False)
    for i in range(8):
        sx = ex - .024 + (i % 2) * .044
        sy = ey + .036 - (i // 2) * .038
        c.disk("Switch bezel nut", (sx, sy, ez + .048), .0078, .005, "steel", 14, (0, 0, 1))
        c.rod("Switch toggle", (sx, sy, ez + .051), (sx, sy - .007, ez + .071), .0030, "red" if i == 0 else "alloy", 10)
    # 24V Voltmeter (AP 2458C Fig. 3 item 78) cleanly angled on starboard switch console
    vx, vy, vz = ex - .046, ey - .048, ez + .018
    vn = Vector((-.96, -.10, .26)).normalized()
    vup = Vector((0.26, 0.0, .96)).normalized()
    c.disk("Volts bezel", (vx, vy, vz), .023, .010, "black", 24, tuple(vn))
    c.face_oriented("Volts dial", (vx + vn.x * .0055, vy + vn.y * .0055, vz + vn.z * .0055), .020, vn, vup, "Volts")
    c.covers.append(c.disk("Volts glass", (vx + vn.x * .0072, vy + vn.y * .0072, vz + vn.z * .0072), .019, .001, "glass", 20, tuple(vn)))
    c.disk("Panel dimmer knob", (ex - .046, ey + .072, ez + .004), .013, .012, "black", 18, (1, 0, 0))

    # Cartridge fuse box + Oxygen flexible hose + Ki-Gass priming pump + Leather map case + UV lamp
    fx, fy, fz = .310, -.015, .300
    fuse_parts = [
        c.box("Fuse box casing", (fx, fy, fz), (.078, .134, .084), "frame", .008),
        c.box("Fuse box wall bracket", (.338, fy, fz), (.022, .116, .062), "tubular", .003),
        c.box("Fuse carrier strip", (fx - .040, fy, fz), (.008, .114, .060), "black", .002),
    ]
    for k in range(5):
        cy_f = fy - .040 + k * .020
        fuse_parts.append(c.rod("Cartridge fuse", (fx - .046, cy_f, fz - .018), (fx - .046, cy_f, fz + .018), .0045, "brass", 10))
    join_meshes("Starboard fuse box", fuse_parts, c.group)

    c.tube("Oxygen corrugated hose", [
        (.268, .500, .280), (.252, .320, .225), (.254, .140, .212), (.276, -.040, .225), (.304, -.210, .282),
    ], .0110, "rubber", 4)
    c.tube("Oxygen brass supply line", [
        (.318, .500, .240), (.328, .620, .235), (.324, .760, .230),
    ], .0045, "brass", 2)
    c.rod("Ki-Gass primer barrel", (.332, .365, .072), (.318, .385, .205), .011, "brass", 16)
    c.disk("Ki-Gass primer knob", (.318, .385, .209), .015, .012, "black", 18, (0, 0, 1))
    map_parts = [
        c.box("Map case body", (.336, -.190, .355), (.028, .165, .132), "leather", .008),
        c.rod("Map case mount", (.336, -.190, .355), (wall_anchor_x(1, -.190, .355), -.190, .355), .007, "frame", 8),
    ]
    join_meshes("Starboard map case", map_parts, c.group)
    c.box("Cockpit UV clamp", (.330, .420, .534), (.028, .034, .028), "tubular", .002)
    c.disk("Cockpit UV lamp body", (.314, .412, .528), .012, .024, "black", 14, (-.6, .6, -.5))


# ---------------------------------------------------------------------------
# Single Joined Shadow Proxy Mesh (`CabinShadow` Required by TempestCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(
    c: TempestShowcaseCockpit,
    ext: dict,
    fore_bow: list[tuple[float, float, float]],
) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    sill_table = ext["sill_table"]
    rings = []
    for y in (-1.02, -.62, -.20, .24, .64):
        sx, z_s = interp_sill(y, sill_table)
        ox = min(sx - 0.008, fuselage_outer_x(y, 0.35, fuse_bvh) - 0.028)
        rings.append([
            (ox, y, z_s - 0.006), (.95 * ox, y, .20), (.60 * ox, y, -.12),
            (-.60 * ox, y, -.12), (-.95 * ox, y, .20), (-ox, y, z_s - 0.006),
        ])
    shadow_parts = [
        c.skin("CabinShadowTub", rings, "frame", smooth=False),
        c.plate("CabinShadowPanel", PANEL_XZ, PANEL_Y + .018, .010, "frame", 0),
        c.plate("CabinShadowHeadPlate", ARMOUR_XZ, ARMOUR_Y - .008, .011, "frame", 0),
        c.tube("CabinShadowBow", fore_bow[::3], .008, "frame", 1),
    ]
    sh = join_cockpit_meshes("CabinShadow", shadow_parts, c.group)
    sh.data.name = "CabinShadow"
    c.live.append(sh)


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="tempest_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "tempest_cockpit_atlas.png")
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
            for key in ("crinkle", "bs283", "tubular", "frame", "rubber", "alloy", "leather")
        }

        c = TempestShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_spaceframe(c, ext)
        fore_bow, armour_corners = build_canopy(c, ext)
        build_panel_and_sight(c, armour_corners)
        build_sidewall_controls(c, ext)
        build_shadow_proxy(c, ext, fore_bow)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_tempest_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/tempest-v/model/tempest-v_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/tempest-v/model/tempest-v_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
