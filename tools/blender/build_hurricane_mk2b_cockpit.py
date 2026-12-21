"""Build the showcase Hawker Hurricane Mk IIb (Z3152 / BE-V) hero cockpit GLB; see spec 0016.

Fitted directly to `hurricane-mk2b_lod0.glb` exterior BVHs (`Canopy`, `CanopyHoodGlass`,
`FuselageFront`, `FuselageCenter`, `FuselageRear`) so the iconic Hurricane doghouse flat
laminated armoured windscreen, multi-frame sliding greenhouse hood, exposed RAF Interior
Grey-Green (BS 381C #283) tubular-steel Warren-truss fuselage frame, open girder floor
with twin stamped-alloy heel-trough runners, raised shock-mounted RAF 6-instrument
Blind-Flying Panel + Merlin XX engine gauges, RAF G.M.2 Mk II reflector gunsight, Dunlop
ring-top spade grip, double-tier adjustable Hurricane rudder pedals, port throttle/prop/
mixture/supercharger/radiator/trim quadrant, starboard Hawker H-gate combined gear/flap
selector & emergency wobble pump, slung P.8 compass, and Sutton Q-type bucket seat seal
watertight with zero exterior skin penetration and zero defects on
`check_cockpit_geometry.py --aircraft hurricane-mk2b --strict-controls`.

100% original procedural geometry, seamless 512x512 RAF PBR surface maps (albedo, normal,
ORM) + vertex ContactAO, and 2048x2048 British Air Ministry Merlin XX dial & placard atlas
calibrated 1:1 to `FighterCockpit.cs` `Fit.Typhoon` (Protected, ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_hurricane_mk2b_cockpit.py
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
# 2048x2048 British Air Ministry Hawker Hurricane Mk IIb (Merlin XX) Atlas
# Calibrated 1:1 to FighterCockpit.cs Fit.Typhoon instrument sweeps.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "hurricane-mk2b"
ART_PX = 512

# Authoritative pilot eye datum (Blender frame: +X stbd, +Y nose, +Z up)
EYE_BLENDER = (0.000, -0.020, 0.920)
CANOPY_SEAM_Y = 0.430

# (title, unit, marks, angles_cw_from_12, minor_divisions)
HURRICANE_DIALS: dict[str, tuple] = {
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
    "Turn": ("TURN & BANK", "L             R", (), (), 1),
    "Compass": (
        "", "",
        ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"),
        tuple(range(0, 360, 30)),
        3,
    ),
    # FighterCockpit.cs Fit.Typhoon: Linear(rpm, 0, 4000, -135, 135) (Merlin XX max 3000 RPM)
    "Rpm": (
        "ENGINE SPEED", "R.P.M. x100",
        (0, 5, 10, 15, 20, 25, 30, 35, 40),
        tuple(-135.0 + 270.0 * v / 40.0 for v in range(0, 41, 5)),
        5,
    ),
    # FighterCockpit.cs Fit.Typhoon: Linear(boostPsi, -4, 20, -135, 135) (Merlin XX +12/+14 psi redline)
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
    # Static parked 70 psi Merlin XX oil pressure dial
    "OilPressure": (
        "OIL PRESS", "LB / SQ IN",
        (0, 20, 40, 60, 80, 100),
        (-135, -81, -27, 27, 81, 135),
        4,
    ),
    # FighterCockpit.cs Fit.Typhoon: Linear(fuelFrac, 0, 1, -135, 135) (Hurricane Mk IIb 97 Imp Gal)
    "Fuel": (
        "FUEL CONTENTS", "IMP GAL",
        (0, 25, 50, 75, 97),
        (-135.0, -65.4, 4.2, 73.8, 135.0),
        5,
    ),
    "Undercarriage": ("CHASSIS", "UP · · · · DOWN", (), (), 1),
    "AirPressure": (
        "BRAKE AIR", "LB / SQ IN",
        (0, 50, 100, 150, 200),
        (-135, -67.5, 0, 67.5, 135),
        5,
    ),
    "Clock": ("MK IIIC", "8 DAYS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "OxygenAlt": ("DELIVERY", "1000 FT", (0, 10, 20, 30, 40), (-135, -67.5, 0, 67.5, 135), 5),
    "OxygenSupply": ("OXYGEN", "LB / SQ IN", (0, 600, 1200, 1800), (-135, -45, 45, 135), 4),
}

# Authentic Merlin XX operating arcs (angles match exact FighterCockpit.cs Fit.Typhoon calibrations)
HURRICANE_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(99, 156, (198, 46, 36))],  # Vne 395 MPH
    "Rpm": [(-13.5, 40.5, (58, 152, 68)), (40.5, 67.5, (214, 166, 44)), (67.5, 135, (198, 46, 36))],
    "Boost": [(-90, 11.25, (58, 152, 68)), (11.25, 45, (214, 166, 44)), (45, 135, (198, 46, 36))],
    "Coolant": [(9, 63, (58, 152, 68)), (63, 99, (214, 166, 44)), (99, 135, (198, 46, 36))],
    "OilTemp": [(-11, 56, (58, 152, 68)), (56, 79, (214, 166, 44)), (79, 135, (198, 46, 36))],
    "OilPressure": [(27, 81, (58, 152, 68)), (-135, -60, (198, 46, 36))],
    "Fuel": [(-135, -92, (198, 46, 36))],
    "AirPressure": [(-20, 75, (58, 152, 68))],
    "OxygenSupply": [(-135, -95, (198, 46, 36)), (-45, 135, (56, 138, 186))],
}

AM_CODES: dict[str, str] = {
    "Airspeed": "A.M. 6A/1265",
    "Altitude": "A.M. 6A/1537",
    "Climb": "A.M. 6A/942",
    "Turn": "A.M. 6A/675",
    "Rpm": "A.M. 6A/402",
    "Boost": "A.M. 6A/1290",
    "Coolant": "A.M. 6A/1208",
    "OilTemp": "A.M. 6A/1210",
    "OilPressure": "A.M. 6A/1202",
    "Fuel": "A.M. 6A/1275",
    "AirPressure": "A.M. 6A/835",
    "OxygenAlt": "A.M. 6D/491",
    "OxygenSupply": "A.M. 6D/492",
}

STATIC_POINTERS: dict[str, float] = {
    "OilPressure": 54.0,     # ~70 psi nominal Merlin XX oil pressure
    "AirPressure": 25.0,     # ~120 psi pneumatic brake reserve
    "OxygenAlt": -32.0,
    "OxygenSupply": 62.0,
}

# Authentic RAF Hurricane Mk IIb Air Ministry placards: (line1, line2, aspect_w_over_h, style)
HURRICANE_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Flap": ("FLAPS", "UP · DN", .022 / .068, "flap_strip"),
    "Sight": ("G.M.2 Mk II SIGHT", "RANGE  ·  SPAN  ·  DIM", 2.8, "dark"),
    "Limits": ("HURRICANE Mk IIb · Z3152", "MERLIN XX · VNE 395 MPH", 4.2, "dark"),
    "BoostNote": ("MERLIN XX LIMITS", "+12 LB 5 MIN · 3000 RPM", 3.6, "dark"),
    "Armament": ("12× .303 BROWNING", "SAFE  ·  FIRE  ·  CAMERA", 3.2, "dark"),
    "Power": ("THROTTLE · PROP · MIX", "SLOW  ·  OPEN  ·  CUT-OFF", 3.4, "dark"),
    "Supercharger": ("SUPERCHARGER", "M  MODERATE · S  FULL", 3.2, "dark"),
    "Radiator": ("RADIATOR SHUTTER", "OPEN  ·  CLIMB  ·  SHUT", 3.4, "dark"),
    "Trim": ("TRIMMING TABS", "NOSE HEAVY · TAIL HEAVY", 3.4, "dark"),
    "FuelCock": ("FUEL COCK", "MAIN  ·  RESERVE  ·  OFF", 3.2, "dark"),
    "Radio": ("T.R. 1133  V.H.F.", "A    B    C    D    OFF", 3.2, "dark"),
    "Hydraulic": ("HYDRAULIC H-GATE", "WHEELS · NEUT · FLAPS", 3.4, "dark"),
    "Ignition": ("MAGNETOS & STARTER", "1 · 2 · START · BOOST COIL", 3.6, "dark"),
    "Priming": ("KI-GASS PRIMING", "DE-ICE  ·  PUMP  ·  LOCK", 3.0, "dark"),
    "Electrical": ("SIGNALLING & LAMPS", "NAV · INST · PITOT · IFF", 3.4, "dark"),
    "Oxygen": ("OXYGEN MK VIIIC", "DELIVERY · SUPPLY", 2.8, "dark"),
    "Escape": ("EMERGENCY ESCAPE", "PULL RED HANDLE", 3.2, "muted_red"),
    "HoodLatch": ("SLIDING HOOD", "OPEN   ·   LOCKED", 3.2, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(HURRICANE_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(HURRICANE_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_hurricane_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 showcase RAF Hurricane Mk IIb (Merlin XX) dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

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

    for idx, (name, spec) in enumerate(HURRICANE_DIALS.items()):
        rng = random.Random(idx * 151 + 3152)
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
        ink = (240, 236, 204)
        muted = (176, 176, 152)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 52), width=2)
        for a0, a1, col in HURRICANE_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=8)
            fsize = 36 if len(marks) <= 7 else (30 if len(marks) <= 10 else 26)
            num_r = 150 if len(marks) <= 10 else 156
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

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands"}:
            for sx, sy in ((c - 26, c + 50), (c + 26, c + 50)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(44, 48, 44), outline=(80, 84, 78), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 16), width=2)

        if label:
            f_lbl = fonts[22 if len(label) > 12 else 28]
            draw.text((c, 186), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326), unit, font=fonts[20 if len(unit) > 10 else 24], fill=muted, anchor="mm")
        if name in AM_CODES:
            draw.text((c, 404 if name != "Airspeed" else 224), AM_CODES[name],
                      font=fonts[15], fill=(128, 132, 118), anchor="mm")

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

    for name, (l1, l2, aspect, style) in HURRICANE_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        if style == "flap_strip":
            bg = (20, 22, 20)
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            sx, sy = w_px / 176.0, h_px / 512.0
            d.rounded_rectangle((8 * sx, 8 * sy, 168 * sx, 504 * sy), radius=int(10 * sx),
                                outline=(112, 114, 104), width=3)
            d.text((88 * sx, 38 * sy), "FLAPS",
                   font=fit_font(_load_pil_font, d, "FLAPS", int(26 * sx), int(146 * sx)),
                   fill=(236, 230, 198), anchor="mm")
            d.rectangle((26 * sx, 76 * sy, 42 * sx, 466 * sy), fill=(34, 36, 34))
            for txt, frac in (("UP", 0.18), ("20", 0.36), ("40", 0.54), ("60", 0.72), ("80", 0.88)):
                yy = frac * 512 * sy
                d.line((26 * sx, yy, 76 * sx, yy), fill=(236, 230, 198), width=3)
                d.text((120 * sx, yy), txt,
                       font=fit_font(_load_pil_font, d, txt, int(22 * sx), int(70 * sx)),
                       fill=(236, 230, 198), anchor="mm")
            paste_tile(slot, letterbox_square(strip, bg))
            continue

        bg_map = {"dark": (24, 26, 24), "muted_red": (78, 22, 18)}
        fg_map = {
            "dark": ((236, 232, 210), (184, 186, 172), (140, 144, 134)),
            "muted_red": ((244, 238, 226), (220, 198, 186), (194, 168, 156)),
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
    """Synthesize seamless 512x512 RAF Hurricane PBR surface maps (albedo, normal, ORM)."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(31521)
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

    # 1. Black Crinkle-Finish Blind-Flying & Main Instrument Panel Enamel (#1d1f1e)
    crinkle_h = 0.56 * _tile_noise(164) + 0.34 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(30 + crinkle_h * 20, 14, 54)
    crinkle_albedo[..., 1] = np.clip(33 + crinkle_h * 20, 16, 58)
    crinkle_albedo[..., 2] = np.clip(31 + crinkle_h * 20, 14, 56)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.5)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(174 + crinkle_h * 28, 134, 224)
    crinkle_orm[..., 2] = 20

    # 2. Authentic RAF Interior Grey-Green (BS 381C #283 / MAP Grey-Green) (#5e715b)
    #    Used on exposed Hurricane tubular-steel Warren truss, seat, brackets & forward tub!
    bs283_h = 0.24 * _tile_noise(128) + 0.46 * _tile_noise(36) + 0.30 * _tile_noise(12)
    bs283_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    bs283_albedo[..., 0] = np.clip(94 + bs283_h * 20, 64, 124)
    bs283_albedo[..., 1] = np.clip(113 + bs283_h * 22, 80, 142)
    bs283_albedo[..., 2] = np.clip(91 + bs283_h * 18, 62, 118)
    bs283_nrm = _height_to_normal(bs283_h, 1.35)
    bs283_orm = np.zeros((n, n, 3), dtype=np.uint8)
    bs283_orm[..., 0] = 255
    bs283_orm[..., 1] = np.clip(134 + bs283_h * 26, 98, 176)
    bs283_orm[..., 2] = 44

    # 3. Hurricane Tubular-Steel Warren Truss Grey-Green Enamel (slightly more satin metallic gleam!)
    tube_h = 0.25 * _tile_noise(112) + 0.42 * _tile_noise(28)
    tube_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    tube_albedo[..., 0] = np.clip(98 + tube_h * 18, 68, 128)
    tube_albedo[..., 1] = np.clip(118 + tube_h * 20, 84, 148)
    tube_albedo[..., 2] = np.clip(96 + tube_h * 18, 66, 124)
    tube_nrm = _height_to_normal(tube_h, 1.15)
    tube_orm = np.zeros((n, n, 3), dtype=np.uint8)
    tube_orm[..., 0] = 255
    tube_orm[..., 1] = np.clip(114 + tube_h * 22, 82, 152)
    tube_orm[..., 2] = 74

    # 4. Matte Night Black / Dark Slate Canopy Framing & Anti-Glare Coaming (#242726)
    frame_h = 0.22 * _tile_noise(96) + 0.42 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(38 + frame_h * 14, 22, 58)
    frame_albedo[..., 1] = np.clip(42 + frame_h * 15, 25, 62)
    frame_albedo[..., 2] = np.clip(40 + frame_h * 14, 24, 60)
    frame_nrm = _height_to_normal(frame_h, 1.30)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(142 + frame_h * 24, 108, 186)
    frame_orm[..., 2] = 42

    # 5. Doped Red-Oxide / Silver-Dope Interior Linen Backing behind side truss
    u = np.linspace(0, math.tau * 64.0, n, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, u)
    weave = 0.22 * np.sin(uu) * np.sin(vv)
    doped_h = weave + 0.40 * _tile_noise(48) + 0.25 * _tile_noise(16)
    doped_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    doped_albedo[..., 0] = np.clip(112 + doped_h * 22, 76, 146)
    doped_albedo[..., 1] = np.clip(76 + doped_h * 16, 48, 104)
    doped_albedo[..., 2] = np.clip(62 + doped_h * 14, 38, 86)
    doped_nrm = _height_to_normal(doped_h, 1.80)
    doped_orm = np.zeros((n, n, 3), dtype=np.uint8)
    doped_orm[..., 0] = 255
    doped_orm[..., 1] = np.clip(208 + doped_h * 20, 174, 240)
    doped_orm[..., 2] = 6

    # 6. Ribbed Matte Black Rubber (spade-grip wrap, hoses, canopy seals, brow pad)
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
        ("doped", doped_albedo, doped_nrm, doped_orm),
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
# Exterior LOD0 BVH Extraction (`Canopy`, `CanopyHoodGlass`, `Fuselage*`)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import hurricane-mk2b_lod0.glb once to extract exact BVHs and flat doghouse windscreen."""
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

    ws_bvh = make_bvh(("Canopy",))
    hood_bvh = make_bvh(("CanopyHoodGlass",))

    # Extract exact flat doghouse armoured windscreen corners directly from Canopy front plane:
    # Bottom edge: y = +0.7445, z = +0.8078, x = +-0.1355
    # Top edge:    y = +0.4820, z = +1.0860, x = +-0.1200 (snapped onto ws_bvh!)
    raw_corners = [
        (-0.1355, 0.7445, 0.8078),
        (+0.1355, 0.7445, 0.8078),
        (+0.1180, 0.4820, 1.0860),
        (-0.1180, 0.4820, 1.0860),
    ]
    snapped = [snap_to_bvh(p, ws_bvh) for p in raw_corners]
    # Symmetrize X/Y/Z cleanly while staying < 1.5 mm from Canopy BVH
    bx = 0.5 * (abs(snapped[0].x) + abs(snapped[1].x))
    by = 0.5 * (snapped[0].y + snapped[1].y)
    bz = 0.5 * (snapped[0].z + snapped[1].z)
    tx = 0.5 * (abs(snapped[2].x) + abs(snapped[3].x))
    ty = 0.5 * (snapped[2].y + snapped[3].y)
    tz = 0.5 * (snapped[2].z + snapped[3].z)
    armour_corners = [
        (-bx, by, bz),
        (+bx, by, bz),
        (+tx, ty, tz),
        (-tx, ty, tz),
    ]

    return {
        "windscreen_bvh": ws_bvh,
        "hood_bvh": hood_bvh,
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass")),
        "armour_corners": armour_corners,
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def hood_sill_z(y: float) -> float:
    """Exterior Hurricane canopy sill Z along Y (flat sill at z=0.781, rising slightly at nose)."""
    if y >= 0.560:
        t = max(0.0, min(1.0, (y - 0.560) / (0.746 - 0.560)))
        return 0.781 + 0.026 * t
    return 0.781


def sample_hood_ring(y: float, bvh: BVHTree, count: int = 33) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port cross-section directly on CanopyHoodGlass or Canopy."""
    z0 = hood_sill_z(y)
    origin = Vector((0.0, y, z0 + 0.010))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0:
            p = snap_to_bvh((0.28, y, z0), bvh)
            ring.append(Vector((abs(p.x), y, p.z)))
            continue
        if i == count - 1:
            p = snap_to_bvh((-0.28, y, z0), bvh)
            ring.append(Vector((-abs(p.x), y, p.z)))
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = bvh.ray_cast(origin, direction, 0.8)
        if hit is not None:
            ring.append(Vector((hit.x, y, hit.z)))
        else:
            p = snap_to_bvh(origin + direction * 0.24, bvh)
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
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.35, y, z)))
    return abs(loc.x) if loc is not None else 0.30


def fuselage_top_z(x: float, y: float, fuse_bvh: BVHTree) -> float | None:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((x, y, 1.5)), Vector((0.0, 0.0, -1.0)), 1.5)
    return float(hit.z) if hit is not None else None


# ---------------------------------------------------------------------------
# Showcase Hawker Hurricane Mk IIb Cockpit Builder Context
# ---------------------------------------------------------------------------


class HurricaneShowcaseCockpit:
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
        doped_alb, doped_nrm, doped_orm = surface_maps["doped"]
        rubber_alb, rubber_nrm, rubber_orm = surface_maps["rubber"]

        # Custom Hurricane* material names preserve our procedural PBR albedo/normal/ORM maps
        # + vertex ContactAO while matching cockpit_geometry.toml globs (*CockpitPanelFace*, *Frame*).
        panel_face_mat = image_material(
            "HurricaneCockpitPanelFace", crinkle_alb, crinkle_nrm, uv_scale=4.5, orm_path=crinkle_orm
        )
        panel_mat = image_material(
            "HurricanePanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.5, orm_path=crinkle_orm
        )
        blind_mat = image_material(
            "HurricaneBlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=5.2, orm_path=crinkle_orm
        )
        bs283_mat = image_material(
            "HurricaneBs283Paint", bs283_alb, bs283_nrm, uv_scale=2.4, orm_path=bs283_orm
        )
        tubular_mat = image_material(
            "HurricaneBs283Tubular", tubular_alb, tubular_nrm, uv_scale=3.0, orm_path=tubular_orm
        )
        frame_mat = image_material(
            "HurricaneCanopyFrame", frame_alb, frame_nrm, uv_scale=2.8, orm_path=frame_orm
        )
        doped_mat = image_material(
            "HurricaneDopedLinen", doped_alb, doped_nrm, uv_scale=3.4, orm_path=doped_orm
        )
        rubber_mat = image_material(
            "HurricaneRibbedRubber", rubber_alb, rubber_nrm, uv_scale=5.2, orm_path=rubber_orm
        )

        self.mat = {
            "panel_face": panel_face_mat,
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": bs283_mat,
            "tubular": tubular_mat,
            "frame": frame_mat,
            "doped": doped_mat,
            "flange": material("HurricaneFrameFlange", (.032, .036, .034), .44, .24),
            "wood": material("HurricaneStringerWood", (.18, .11, .055), .68, .02),
            "black": material("HurricaneBakelite", (.022, .020, .018), .36, .03),
            "bakelite_brown": material("HurricaneBakeliteBrown", (.072, .036, .022), .42, .03),
            "steel": material("HurricaneSteel", (.28, .30, .28), .34, .82),
            "alloy": material("HurricaneAlloy", (.48, .50, .48), .30, .86),
            "zinc": material("HurricaneFasteners", (.30, .31, .28), .40, .68),
            "brass": material("HurricaneBrass", (.42, .27, .082), .34, .84),
            "copper": material("HurricaneCopper", (.46, .20, .095), .38, .80),
            "red": material("HurricaneRed", (.44, .034, .018), .40, .05),
            "yellow": material("HurricaneYellow", (.74, .44, .028), .44, .02),
            "green": material("HurricaneGreen", (.05, .32, .12), .42, .04),
            "amber": material("HurricaneAmber", (.82, .52, .08), .34, .06),
            "armour_edge": material("HurricaneArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("HurricaneReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "mirror": material("HurricaneMirror", (.56, .60, .62), .08, .94),
            "leather": material("HurricaneLeather", (.046, .030, .020), .70, .0),
            "webbing": material("HurricaneWebbing", (.32, .26, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("HurricaneNeedle", (.86, .82, .62), .52, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("HurricaneDialAtlas", atlas_path, roughness=.66, metallic=.04),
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
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = ("needle" if name.startswith("Needle")
                    else "rotor" if name in {"DirectionCard", "CompassCard"} else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        spec = HURRICANE_PLACARDS.get(slot_key)
        if spec is None:
            return ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        return placard_uv_corners(spec[2])

    def audit_cards(self) -> None:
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

    def screw(self, p, r: float = .0030, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0022, mat_key, 8, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0012
        self.rod("Recessed slot", center - along * r * .62, center + along * r * .62, .00040, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0022, mat_key: str = "zinc"):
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
        self.box(f"{key} backing", (x, y + .0024, z), (w + .004, .0034, h + .004), "steel", .0008,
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

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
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

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action: str | None = None,
                   bezel_mat: str = "black"):
        profile = [
            (1.12, .004), (1.12, -.005), (1.08, -.0095), (1.04, -.0128),
            (.99, -.0138), (.92, -.0095), (.88, -.003),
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
        self.face(f"{name} dial", (x, y - .004, z), .94 * r, name)
        self.covers.append(self.face(f"{name} glass", (x, y - .0146, z), .89 * r))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                self.screw((x + dx * r, y - .004, z + dz * r), .0020)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .77 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .0115, z + r * .68), (.0020, .003, .009), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .89 * r)
            self.disk("Pointer boss", (x, y - .012, z), .0034, .0024, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "HurricaneDialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "HurricaneDialAtlas") -> None:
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
        print(f"[hurricane-mk2b-cockpit] {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Hurricane Mk IIb Tub, Exposed BS 283 Tubular Warren Truss, Heel Troughs,
# Bucket Seat, Double-Tier Rudder Pedals & Dunlop Spade-Grip Stick
# ---------------------------------------------------------------------------

# Main instrument panel contour at y = +0.440 (strictly inside fuselage_outer_x!)
PANEL_XZ = [
    (-.345, .495), (.345, .495), (.352, .575), (.308, .668),
    (.260, .736), (.215, .774), (.128, .798), (-.128, .798),
    (-.215, .774), (-.260, .736), (-.308, .668), (-.352, .575),
]

ARMOUR_XZ = [
    (-.215, .465), (.215, .465), (.205, .820), (.172, .915),
    (.115, 1.015), (-.115, 1.015), (-.172, .915), (-.205, .820),
]


def build_tub_and_spaceframe(c: HurricaneShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]

    # Span y in [-0.555, +0.715] strictly inside FuselageCenter ([-0.70, +0.78]) and cockpit cavity
    ys = [-0.555 + i * (0.715 - (-0.555)) / 36 for i in range(37)]

    def tub_wall_x(y: float, z: float, inset: float = 0.028) -> float:
        ox = fuselage_outer_x(y, max(0.08, min(0.75, z)), fuse_bvh)
        return min(0.410, max(0.11, ox - inset))

    def sill_x_at(y: float) -> float:
        z_s = hood_sill_z(y)
        if -0.415 <= y <= 0.742:
            can_p = snap_to_bvh((0.28, y, z_s), canopy_bvh)
            return min(abs(can_p.x) - 0.008, tub_wall_x(y, min(z_s, 0.74), inset=0.022))
        return tub_wall_x(y, min(z_s, 0.74), inset=0.024)

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        z_top = hood_sill_z(y) - 0.004
        z_bot = 0.115
        zs = [0.130, 0.220, 0.340, 0.460, 0.580, 0.690, z_top]
        sb = [(0.0, y, z_bot)]
        sx = sill_x_at(y)
        for z in zs:
            inset = 0.030 if (y < -0.48 or y > 0.68) else 0.024
            x = tub_wall_x(y, z, inset=inset)
            if z >= 0.70:
                x = min(x, sx)
            sb.append((x, y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    # Authentic Hurricane interior backing: doped red-oxide linen outer skin aft, BS 283 forward
    aft_rings = [tub_ring(y) for y in ys[:24]]
    fwd_rings = [tub_ring(y) for y in ys[23:]]
    c.skin("Doped linen outer cockpit wall", aft_rings, "doped", thickness=0.005, smooth=True)
    c.skin("BS 283 forward cockpit liner", fwd_rings, "paint", thickness=0.005, smooth=True)

    # Authentic longitudinal wooden stringers behind the tubular steel truss (signature Hurricane detail!)
    for side in (-1, 1):
        for z_str in (0.28, 0.40, 0.52, 0.64):
            pts_s = [(side * (tub_wall_x(y, z_str, inset=0.030)), y, z_str) for y in ys[1:26:3]]
            c.tube("Wooden fuselage stringer", pts_s, .0065, "wood", 2)

    # Forward firewall bulkhead (y=+0.702) & aft turtledeck bulkhead (y=-0.545) closing ends watertight!
    fwd_ring = tub_ring(0.702)
    c.plate("Forward engine firewall", [(p[0] * 0.94, p[2]) for p in fwd_ring], 0.692, .016, "paint", .002)
    aft_ring = tub_ring(-0.542)
    c.plate("Aft cabin bulkhead", [(p[0] * 0.94, p[2]) for p in aft_ring], -0.552, .014, "paint", .002)

    # Dark structural belly liner underneath open girder bottom (zero light/ground leak!)
    floor_rings = []
    for y in ys[1:-1]:
        w = max(0.28, tub_wall_x(y, 0.14, inset=0.030))
        floor_rings.append([(-w, y, 0.132), (0.0, y, 0.126), (w, y, 0.132)])
    c.skin("Belly structural liner", floor_rings, "frame", thickness=0.006, smooth=False)

    # Iconic Hurricane Open Tubular-Steel Floor Girder + Twin Stamped-Alloy Heel-Trough Runners!
    for fy in (-0.42, -0.18, 0.06, 0.30, 0.54):
        fw = tub_wall_x(fy, 0.165, inset=0.036)
        c.rod("Floor tubular crossbeam", (-fw, fy, 0.162), (fw, fy, 0.162), .012, "tubular", 14)
    c.rod("Floor diagonal girder L", (-0.34, -0.42, 0.162), (0.0, -0.18, 0.162), .009, "tubular", 10)
    c.rod("Floor diagonal girder R", (0.34, -0.42, 0.162), (0.0, -0.18, 0.162), .009, "tubular", 10)
    c.rod("Floor centre keel tube", (0.0, -0.44, 0.162), (0.0, 0.66, 0.162), .014, "tubular", 16)

    for side in (-1, 1):
        # Twin Hurricane stamped aluminium heel-trough runners (NO flat wooden floor!)
        c.box("Heel trough base", (side * .136, .345, .178), (.132, .560, .014), "alloy", .003)
        for wall_s in (-1, 1):
            c.box("Heel trough lip", (side * .136 + wall_s * .063, .345, .195), (.008, .545, .024), "paint", .002)
        for i in range(9):
            c.box("Tread serration", (side * .136, .110 + i * .054, .186), (.110, .009, .004), "rubber", .0008)

    # Forward Anti-Glare Coaming Deck sealing y in [+0.425, +0.712] tightly under windscreen!
    cowl_ys = [0.425 + i * (0.712 - 0.425) / 14.0 for i in range(15)]
    cowl_rings = []
    for cy in cowl_ys:
        z_s = hood_sill_z(cy) - 0.005
        w_out = sill_x_at(cy)
        row = []
        for k in range(19):
            u = -1.0 + 2.0 * k / 18.0
            cx = u * w_out
            center_z = 0.806 - 0.010 * max(0.0, (cy - 0.425) / 0.327)
            shoulder_drop = (abs(u) ** 1.8) * (center_z - z_s)
            cz = center_z - shoulder_drop
            h_can, _, _, _ = canopy_bvh.ray_cast(Vector((cx, cy, 0.50)), Vector((0.0, 0.0, 1.0)), 1.0)
            if h_can is not None:
                cz = min(cz, h_can.z - 0.010)
            ft = fuselage_top_z(cx, cy, fuse_bvh)
            if ft is not None:
                cz = min(cz, ft - 0.014)
            cz = max(z_s - 0.004, cz)
            row.append((cx, cy, cz))
        cowl_rings.append(row)
    c.skin("Forward anti-glare cowl deck", cowl_rings, "frame", thickness=0.005, smooth=True)

    # Side forward cheek bulkheads closing triangle between panel edges (y=+0.442) and curved sidewall!
    for side in (-1, 1):
        cheek_verts = []
        z_top_c = hood_sill_z(0.442) - 0.002
        cheek_zs = [0.495, 0.575, 0.668, 0.736, z_top_c]
        pxs = [0.340, 0.346, 0.302, 0.254, 0.212]
        for z_c, px in zip(cheek_zs, pxs):
            wx = tub_wall_x(0.442, min(z_c, 0.74), inset=0.022)
            wx = max(wx, px + 0.006)
            cheek_verts.append((side * px, 0.442, z_c))
            cheek_verts.append((side * wx, 0.442, z_c))
        cheek_faces = [
            (i * 2, i * 2 + 1, (i + 1) * 2 + 1, (i + 1) * 2) if side > 0
            else (i * 2, (i + 1) * 2, (i + 1) * 2 + 1, i * 2 + 1)
            for i in range(len(cheek_zs) - 1)
        ]
        c.mesh("Forward panel side cheek", cheek_verts, cheek_faces, "paint", smooth=False)

    # Aft Turtledeck Shelf bridging behind seat armour (y=-0.42..-0.552)
    aft_ys = [-0.550, -0.505, -0.460, -0.420]
    aft_sh_rings = []
    for ay in aft_ys:
        z_s = hood_sill_z(ay) - 0.006
        half_w = sill_x_at(ay)
        row = []
        for k in range(13):
            u = -1.0 + 2.0 * k / 12.0
            ax = u * half_w
            az = z_s + 0.015 * (1.0 - u * u)
            row.append((ax, ay, az))
        aft_sh_rings.append(row)
    c.skin("Aft equipment deck", aft_sh_rings, "paint", thickness=0.006, smooth=True)

    # -----------------------------------------------------------------------
    # Iconic Hawker Hurricane Exposed BS 283 Tubular-Steel Warren Truss!
    # -----------------------------------------------------------------------
    truss_ys = [-0.48, -0.22, 0.06, 0.34, 0.60]

    def truss_x(y: float, z: float) -> float:
        base = min(0.390, tub_wall_x(y, min(z, 0.74), inset=0.042))
        if z >= 0.70:
            base = min(base, sill_x_at(y) - 0.014)
        return base

    for side in (-1, 1):
        # Upper longeron right under sill (z=0.748), mid longeron (0.465), lower longeron (0.185)
        for z_lon, rad in ((0.748, 0.0125), (0.465, 0.0110), (0.185, 0.0130)):
            pts = [(side * truss_x(y, z_lon), y, z_lon) for y in truss_ys]
            c.tube("Hawker tubular longeron", pts, rad, "tubular", 3)
            for px, py, pz in pts:
                ox = side * (tub_wall_x(py, min(pz, 0.74), inset=0.022) - 0.002)
                c.rod("Longeron wall bracket", (px, py, pz), (ox, py, pz), .0080, "paint", 10)

        for i, y_st in enumerate(truss_ys):
            x_top = side * truss_x(y_st, 0.748)
            x_mid = side * truss_x(y_st, 0.465)
            x_bot = side * truss_x(y_st, 0.185)
            c.rod("Hawker vertical strut", (x_bot, y_st, 0.185), (x_mid, y_st, 0.465), .0105, "tubular", 12)
            c.rod("Hawker vertical strut", (x_mid, y_st, 0.465), (x_top, y_st, 0.748), .0105, "tubular", 12)
            if i < len(truss_ys) - 1:
                y_nx = truss_ys[i + 1]
                x_top2 = side * truss_x(y_nx, 0.748)
                x_mid2 = side * truss_x(y_nx, 0.465)
                x_bot2 = side * truss_x(y_nx, 0.185)
                if i % 2 == 0:
                    c.rod("Hawker diagonal truss", (x_mid, y_st, 0.465), (x_top2, y_nx, 0.748), .0090, "tubular", 12)
                    c.rod("Hawker diagonal truss", (x_bot, y_st, 0.185), (x_mid2, y_nx, 0.465), .0090, "tubular", 12)
                else:
                    c.rod("Hawker diagonal truss", (x_top, y_st, 0.748), (x_mid2, y_nx, 0.465), .0090, "tubular", 12)
                    c.rod("Hawker diagonal truss", (x_mid, y_st, 0.465), (x_bot2, y_nx, 0.185), .0090, "tubular", 12)

            # Welded & riveted Hawker gusset plates at every longeron node (anchored to wall!)
            for gz in (0.744, 0.465):
                gx_in = truss_x(y_st, gz)
                gx_wall = tub_wall_x(y_st, min(gz, 0.74), inset=0.026)
                if gz >= 0.70:
                    gx_wall = min(sill_x_at(y_st) - 0.004, gx_wall)
                gx_mid = side * 0.5 * (gx_in + gx_wall)
                gw = max(0.014, abs(gx_wall - gx_in) + 0.014)
                c.box("Tubular gusset plate", (gx_mid, y_st, gz), (gw, .030, .028), "paint", .002)
                c.rivet("Gusset bolt", (side * gx_in - side * .003, y_st, gz), (-side, 0, 0), .0030, "zinc")

        # Horizontal inner sill coaming capping sidewall up to canopy sill track
        sill_in, sill_out = [], []
        for y in ys[2:-2:2]:
            z_s = hood_sill_z(y)
            sx = sill_x_at(y)
            wx = tub_wall_x(y, 0.74, inset=0.022)
            x_out = min(wx, sx - 0.002)
            x_in = x_out - 0.026
            sill_in.append((side * x_in, y, z_s - 0.008))
            sill_out.append((side * x_out, y, z_s - 0.001))
        c.skin("Cockpit sill coaming", [sill_in, sill_out] if side > 0 else [sill_out, sill_in],
               "frame", thickness=0.006, smooth=False)

        # Clipped brass/copper hydraulic pipes & braided wiring looms along lower flank
        for j, mat_l in enumerate(("brass", "copper", "rubber")):
            z_l = 0.305 + j * 0.022
            pts_l = [
                (side * min(0.398, tub_wall_x(yl, z_l, inset=0.032)), yl, z_l)
                for yl in (-0.48, -0.22, 0.06, 0.34, 0.60)
            ]
            c.tube("Clipped fluid and wiring line", pts_l, .0042, mat_l, 2)
            for px, py, pz in pts_l[1:-1]:
                c.box("Line clamp saddle", (px + side * .004, py, pz), (.012, .016, .016), "steel", .002)

        # -------------------------------------------------------------------
        # Animated Famous Hawker Hurricane Double-Tier Rudder Pedals!
        # (Upper + lower foot stirrup bars so pilot could raise legs under high-G!)
        # -------------------------------------------------------------------
        px = side * 0.135
        ped_parts = [
            # Suspended vertical hanger arms from overhead rudder crossbar
            c.strip("Rudder hanger arm L", (px - .038, .528, .445), (px - .038, .506, .215), .012, .014, "steel"),
            c.strip("Rudder hanger arm R", (px + .038, .528, .445), (px + .038, .506, .215), .012, .014, "steel"),
            # Lower tier stirrup bar (normal cruising foot position over heel trough)
            c.box("Rudder lower foot bar", (px, .500, .232), (.092, .022, .024), "alloy", .004),
            # Upper tier stirrup bar (high-G combat foot position!)
            c.box("Rudder upper foot bar", (px, .506, .348), (.092, .022, .024), "alloy", .004),
            # Back heel stop plate & vertical brace
            c.box("Rudder centre plate", (px, .512, .290), (.076, .010, .105), "steel", .002),
        ]
        for z_bar in (0.232, 0.348):
            ped_parts.append(c.tube("Pedal toe stirrup", [
                (px - .042, .502, z_bar + .010), (px - .034, .462, z_bar + .016),
                (px + .034, .462, z_bar + .016), (px + .042, .502, z_bar + .010),
            ], .0050, "steel", 3))
            for k in range(3):
                ped_parts.append(c.box("Tread serration", (px - .026 + k * .026, .488, z_bar), (.014, .006, .016), "black", .001))
        ped_parts.append(c.rod("Rudder push rod", (px, .506, .348), (px, .650, .348), .009, "steel", 12))
        c.animated_specs.append(("RudderPedalLeft" if side < 0 else "RudderPedalRight", ped_parts, (px, .528, .445), None))

    # Overhead rudder crossbar & Hawker reach adjuster wheel (bolted into port/stbd longerons!)
    rud_bar_parts = [
        c.rod("Rudder overhead crossbar", (-.392, .528, .445), (.392, .528, .445), .014, "tubular", 18),
        c.rod("Rudder adjuster spindle", (0.0, .528, .148), (0.0, .528, .448), .012, "steel", 14),
        c.disk("Rudder reach star wheel", (0.0, .528, .445), .028, .022, "black", 20, axis=(0, 1, 0)),
    ]
    join_meshes("Rudder overhead crossbar assembly", rud_bar_parts, c.group)

    # -----------------------------------------------------------------------
    # RAF Pressed-Alloy Grey-Green Bucket Seat, Bolted Steel Back/Head Armour
    # & Sutton Q-Type 4-Strap Harness
    # -----------------------------------------------------------------------
    y_arm = -0.455
    c.plate("Seat and head armour", ARMOUR_XZ, y_arm, .022, "paint", .005)
    for side in (-1, 1):
        # Anchored solidly into aft cabin bulkhead (0 mm floating gap!)
        c.rod("Armour mounting brace", (side * .168, y_arm + .018, .855), (side * .215, -0.550, .775), .012, "tubular", 12)
        c.strip("Armour lower gusset", (side * .212, y_arm + .012, .520),
                (side * tub_wall_x(y_arm + .012, .520, inset=0.020), y_arm + .012, .520), .022, .024, "paint")
        for z_b in (.560, .680, .800, .910):
            c.disk("Armour hex bolt", (side * .172, y_arm + .024, z_b), .0052, .005, "zinc", 6)
    # Contoured dark-brown leather pilot head-rest crash pad
    c.box("Head pad backing plate", (0.0, y_arm + .026, .930), (.168, .012, .105), "paint", .003)
    c.box("Leather head pad", (0.0, y_arm + .058, .930), (.158, .062, .096), "leather", .020, smooth=True)

    # Seat vertical adjustment tubes + pressed RAF Grey-Green alloy bucket seat
    for side in (-1, 1):
        c.rod("Seat vertical guide rail", (side * .185, y_arm + .038, .152), (side * .185, y_arm + .038, .755), .011, "steel", 14)
        c.box("Seat rail foot", (side * .185, y_arm + .055, .156), (.038, .088, .042), "paint", .004)
    c.box("Seat pan", (0.0, -.230, .285), (.392, .340, .056), "paint", .022)
    c.box("Seat cushion", (0.0, -.225, .326), (.336, .282, .048), "leather", .018, smooth=True)
    c.box("Seat back", (0.0, -.392, .505), (.360, .050, .405), "paint", .020, (.11, 0, 0))
    for x_rib in (-.102, 0.0, .102):
        c.box("Seat back stiffener", (x_rib, -.366, .510), (.020, .012, .270), "tubular", .004, (.11, 0, 0))
    c.rod("Seat height lever", (.202, -.245, .305), (.236, -.135, .372), .0065, "steel", 10)
    c.knob_sculpted("Seat height knob", .238, -.129, .376, .010, .010, .010, "black")

    # Sutton Q-Type 4-strap canvas webbing harness with central brass quick-release pin
    for side in (-1, 1):
        c.box("Seat bucket side wall", (side * .180, -.225, .350), (.034, .305, .108), "paint", .014)
        web = [
            (side * (.080 + .036 * t), -.372 + .240 * t, .750 - .400 * t - .028 * math.sin(math.pi * t))
            for t in (i / 18 for i in range(19))
        ]
        strap = c.skin("Sutton shoulder webbing", [[(x - .019, y, z), (x, y + .003, z + .004), (x + .019, y, z)]
                                                   for x, y, z in web], "webbing", .003)
        for x, y, z in web[::3]:
            for off in (-.013, .013):
                c.rod("Harness stitch", (x + off, y, z + .004), (x + off, y + .007, z - .002), .0007, "leather", 5)
        bx, by, bz = web[-6]
        adj = c.box("Harness adjuster", (bx, by, bz), (.044, .018, .012), "brass", .002)
        join_meshes("Sutton shoulder webbing", [strap, adj], c.group)
    c.disk("Sutton brass release pin", (0.0, -.165, .356), .022, .014, "brass", 20, (0, 0, 1))

    # -----------------------------------------------------------------------
    # Animated Iconic Dunlop Ring-Top Spade-Grip Control Column
    # (Pivot at floor girder y=+0.140, z=+0.195; top of spade ring at z=0.635,
    #  28.5 cm below pilot eye and cleanly clear of panel & P.8 compass!)
    # -----------------------------------------------------------------------
    fork_parts = [
        c.box("Control column floor base", (0.0, .140, .174), (.152, .152, .032), "paint", .005),
        c.box("Column pivot lug L", (-.034, .140, .196), (.020, .054, .056), "steel", .003),
        c.box("Column pivot lug R", (.034, .140, .196), (.020, .054, .056), "steel", .003),
        c.rod("Column pivot bolt", (-.050, .140, .200), (.050, .140, .200), .010, "steel", 14),
    ]
    join_meshes("Control column pivot fork", fork_parts, c.group)
    n_sp = 32
    grip_pts = [
        (math.sin(math.tau * i / n_sp) * .066, .172, .572 + math.cos(math.tau * i / n_sp) * .060)
        for i in range(n_sp + 1)
    ]
    col_parts = [
        c.tube("Control column shaft", [
            (0.0, .140, .200), (0.0, .145, .305), (.005, .164, .420), (0.0, .172, .512),
        ], .0170, "black", 4),
        c.disk("Spade hinge knuckle", (0.0, .172, .512), .020, .026, "steel", 18, (0, 1, 0)),
        c.tube("Dunlop spade grip ring", grip_pts, .0115, "rubber", 3),
        c.rod("Spade cross bar", (-.060, .172, .555), (.060, .172, .555), .0080, "black", 12),
        # Brass/red 12x .303 Browning gun firing button (FIRE/SAFE rotating brass collar at top center!)
        c.disk("Dunlop firing housing", (0.0, .164, .630), .015, .014, "brass", 20),
        c.disk("Dunlop firing collar", (0.0, .157, .630), .0115, .008, "brass", 18),
        c.disk("Dunlop firing button", (0.0, .152, .630), .0076, .008, "red", 16),
        # Pneumatic differential wheel-brake lever hinged on front of ring
        c.rod("Brake lever hinge", (-.050, .180, .592), (-.050, .194, .592), .0052, "steel", 10),
        c.tube("Pneumatic brake lever", [
            (-.050, .192, .592), (-.018, .202, .586), (.026, .200, .574), (.044, .190, .562),
        ], .0052, "alloy", 3),
        c.tube("Column brake and gun loom", [
            (-.022, .178, .572), (-.016, .180, .475), (-.015, .165, .360), (-.016, .145, .240), (-.020, .140, .178),
        ], .0038, "rubber", 3),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, .140, .200), None))


# ---------------------------------------------------------------------------
# Hurricane Doghouse Armoured Windscreen + Multi-Frame Sliding Greenhouse Hood
# ---------------------------------------------------------------------------


def build_canopy(c: HurricaneShowcaseCockpit, ext: dict) -> None:
    ws_bvh = ext["windscreen_bvh"]
    hood_bvh = ext["hood_bvh"]
    armour_corners = ext["armour_corners"]

    # 1. Exact Flat Laminated Doghouse Armoured Front Windscreen (`ArmourPane` + 38.1 mm bottle-green edge!)
    c.pane("ArmourPane", armour_corners)
    c_bl, c_br, c_tr, c_tl = [Vector(p) for p in armour_corners]
    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    ws_mid = (c_bl + c_br + c_tr + c_tl) * 0.25

    outer_glass = [Vector(v) + (ws_mid - Vector(v)).normalized() * 0.008 + pane_n * 0.002 for v in armour_corners]
    inner_glass = [p + pane_n * 0.022 + (ws_mid - p).normalized() * 0.004 for p in outer_glass]
    c.mesh("Armour polished edges", [*outer_glass, *inner_glass],
           [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in (0, 1, 2, 3)], "armour_edge", smooth=False)

    # Heavy bolted angle-section steel bars framing the flat doghouse windscreen
    rebate_prof = [
        (-0.0110, -0.002), (0.0110, -0.002),
        (0.0120, 0.004), (0.0110, 0.014),
        (0.0078, 0.019), (0.0050, 0.022),
        (-0.0050, 0.022), (-0.0078, 0.019),
        (-0.0110, 0.014), (-0.0120, 0.004),
    ]
    for i in (0, 1, 2, 3):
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
            c.disk("Windscreen hex bolt", bp, .0032, .0036, "alloy", 6, tuple(pane_n))

    # 2. Multi-Frame Sliding Greenhouse Hood (`HoodPane`) & Raked Side `QuarterPanes`
    #    Sampled directly onto exterior CanopyHoodGlass & Canopy BVHs (< 2 mm glazing fit!)
    hood_ys = [-0.414 + i * (0.428 - (-0.414)) / 36 for i in range(37)]
    hood_rings = [sample_hood_ring(y, hood_bvh, count=33) for y in hood_ys]
    c.live.append(join_meshes("HoodPane", [c.skin("Greenhouse hood glazing", hood_rings, "glass", smooth=True)], c.group))

    ws_ys = [0.432 + i * (0.736 - 0.432) / 14 for i in range(15)]
    ws_rings = [sample_hood_ring(y, ws_bvh, count=33) for y in ws_ys]

    quarter_glazing = []
    for side in (-1, 1):
        foot_pt = Vector(armour_corners[1 if side > 0 else 0])
        top_pt = Vector(armour_corners[2 if side > 0 else 3])
        q_ribs = []
        for k in range(13):
            t = k / 12.0
            p_edge = foot_pt.lerp(top_pt, t)
            y_k = p_edge.y
            z_s = hood_sill_z(y_k)
            p_sill = snap_to_bvh((side * 0.28, y_k, z_s), ws_bvh)
            p_sill = Vector((side * abs(p_sill.x), y_k, p_sill.z))
            row = []
            for j in range(11):
                u = j / 10.0
                guess = p_edge.lerp(p_sill, u)
                snapped = snap_to_bvh((guess.x, y_k, guess.z), ws_bvh)
                row.append((side * abs(snapped.x), snapped.y, snapped.z))
            q_ribs.append(row if side > 0 else list(reversed(row)))
        # Bridge aft edge of quarter glass cleanly to hood seam y = 0.430
        seam_ring = sample_hood_ring(0.432, ws_bvh, count=33)
        q_seam_pts = seam_ring[:12] if side > 0 else list(reversed(seam_ring[-12:]))
        q_aft_edge = [Vector(p) for p in q_ribs[-1]]
        bridge_rows = []
        for k in range(4):
            tf = k / 3.0
            row = []
            for j in range(11):
                u = j / 10.0
                idx_s = min(len(q_seam_pts) - 1, int(round((1.0 - u) * (len(q_seam_pts) - 1))))
                guess = q_aft_edge[j].lerp(Vector(q_seam_pts[idx_s]), tf)
                snapped = snap_to_bvh((guess.x, guess.y, guess.z), ws_bvh)
                row.append((side * abs(snapped.x), snapped.y, snapped.z))
            bridge_rows.append(row if side > 0 else list(reversed(row)))
        quarter_glazing.append(c.skin("Windscreen quarter glazing", q_ribs, "glass", smooth=True))
        quarter_glazing.append(c.skin("Windscreen quarter aft pane", bridge_rows, "glass", smooth=True))
    c.live.append(join_meshes("QuarterPanes", quarter_glazing, c.group))

    # 3. Authentic Hurricane Multi-Frame Greenhouse Hoops & Longitudinal Roof Stringers
    #    Section width <= 24 mm (< 45 mm cap), depth <= 21 mm (< 35 mm cap), hugging glass < 3 mm!
    bow_prof = [
        (-0.0105, 0.0000), (0.0105, 0.0000),
        (0.0115, 0.0035), (0.0105, 0.0110),
        (0.0072, 0.0145), (0.0062, 0.0185),
        (0.0036, 0.0205), (-0.0036, 0.0205),
        (-0.0062, 0.0185), (-0.0072, 0.0145),
        (-0.0105, 0.0110), (-0.0115, 0.0035),
    ]
    mid_prof = [(u * 0.80, v * 0.78) for u, v in bow_prof]
    mullion_prof = [(u * 0.72, v * 0.72) for u, v in bow_prof]
    seal_prof = [(-0.0024, 0.0000), (0.0024, 0.0000), (0.0024, 0.0035), (-0.0024, 0.0035)]

    # Transverse greenhouse hoops: front windscreen arch (0.428), 2 intermediate greenhouse hoops
    # (+0.110 & -0.155 matching DAE framing!), and rear hood arch (-0.408)!
    shadows = []
    for bow_y, prof, bname, screw_indices in (
        (0.426, bow_prof, "Glazing flange", (3, 8, 12, 16, 20, 24, 29)),
        (0.110, mid_prof, "Greenhouse hoop", (4, 10, 16, 22, 28)),
        (-0.155, mid_prof, "Greenhouse hoop", (4, 10, 16, 22, 28)),
        (-0.408, mid_prof, "Glazing flange", (4, 10, 16, 22, 28)),
    ):
        bow = sample_hood_ring(bow_y, hood_bvh, count=33)
        ctr = Vector((0.0, bow_y, 0.78))
        c.swept_section(
            bname, bow, prof,
            lambda p, center=ctr: (center - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
        )
        shadows.append(c.tube("Canopy bow shadow", bow, .005, "frame", 3))
        seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.004 for p in bow]
        c.swept_section("Compression seal", seal_pts, seal_prof,
                        lambda p, center=ctr: (center - p).normalized(), "rubber", split_deg=35.0)
        for idx in screw_indices:
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * .018), .0024, tuple(in_n))
        depth = max(v for _, v in prof)
        for idx in range(2, len(bow) - 2, 3):
            if any(abs(idx - si) <= 1 for si in screw_indices):
                continue
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.rivet("Canopy bow rivet", tuple(p + in_n * (depth - .0002)), tuple(in_n), .0017, "frame")

    # Distinctive Hurricane longitudinal greenhouse roof stringers (indices 9 & 23 on 33-pt ring -> upper shoulder corner!)
    for idx_m in (9, 23):
        side = 1 if idx_m < 16 else -1
        pts_m = [r[idx_m] for r in hood_rings]
        c.swept_section(
            "Greenhouse roof mullion", pts_m, mullion_prof,
            lambda p, s=side: Vector((-s * 0.65, 0.0, -0.76)).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
        )
        shadows.append(c.tube("Roof mullion shadow", pts_m, .0045, "frame", 2))

    c.live.append(join_meshes("CabinShadowCanopy", shadows, c.group))

    # Sliding canopy sill rails along hood_rings (y in [-0.414, +0.428]) + fixed windscreen quarter sills!
    sill_prof = [
        (-0.0090, 0.000), (0.000, 0.000), (0.0090, 0.000),
        (0.0100, 0.004), (0.0090, 0.011), (0.0052, 0.014),
        (0.000, 0.014), (-0.0052, 0.014), (-0.0090, 0.011),
        (-0.0100, 0.004),
    ]
    for i in (0, 32):
        side = 1 if i == 0 else -1
        pts = [r[i] for r in hood_rings]
        c.swept_section(
            "Sliding rail web", pts, sill_prof,
            lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.50)).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        track_pts = [(p[0] - side * 0.006, p[1], p[2] + 0.003) for p in pts]
        c.tube("Canopy slide track", track_pts, .0050, "steel", 3)
        for p in pts[3:-3:6]:
            c.screw((p[0] - side * 0.012, p[1], p[2] + 0.002), .0024, (-side, 0, 1))

        ws_pts = [r[i] for r in ws_rings]
        c.swept_section(
            "Windscreen quarter sill", ws_pts, [(u * 0.82, v * 0.80) for u, v in sill_prof],
            lambda _p, s=side: Vector((-s * 0.80, 0.0, -0.55)).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )

    # Interior rear-view mirror mounted cleanly under top arch (z=1.062, strictly clear of z=0.920 sightline!)
    c.rod("Mirror stem", (0.0, .432, 1.096), (0.0, .418, 1.066), .0045, "steel", 12)
    c.box("Mirror housing", (0.0, .416, 1.062), (.086, .020, .030), "frame", .006)
    c.box("Mirror glass", (0.0, .405, 1.062), (.076, .005, .022), "mirror", .003)


# ---------------------------------------------------------------------------
# Stepped RAF Blind-Flying 6-Pack, Merlin XX Gauges, P.8 Compass & G.M.2 Sight
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: HurricaneShowcaseCockpit) -> None:
    py = 0.440

    # 1. Main Instrument Panel Carrier + Crinkle Panel Face (`HurricaneCockpitPanelFace`!)
    c.plate("Instrument panel carrier", PANEL_XZ, py, .022, "panel", .004)
    face_verts = [(x, py - 0.003 + (z - .495) * 0.050, z) for x, z in PANEL_XZ]
    c.mesh("Instrument panel face", face_verts, [tuple(range(len(PANEL_XZ)))], "panel_face")

    # Padded matte black rubber anti-glare rolled brow over panel arch
    brow = [(x, py - .010, z + .004) for x, z in PANEL_XZ[2:]]
    c.tube("Padded rolled brow", brow, .0105, "rubber", 4)

    # Under-panel tubular cross-bar & central red emergency release handle
    c.rod("Under-panel cross tube", (-.338, py - .022, .498), (.338, py - .022, .498), .010, "tubular", 16)
    for sx in (-.325, -.140, .140, .325):
        c.box("Cross tube saddle", (sx, py - .008, .498), (.020, .026, .024), "paint", .003)

    # 2. Raised Shock-Mounted RAF Standard 6-Pack Blind-Flying Panel (`x = 0.0`, y = py - 0.018)
    blind_xz = [
        (-.142, .600), (.142, .600), (.142, .765), (.122, .785),
        (-.122, .785), (-.142, .765),
    ]
    c.plate("Shock-mounted blind-flying panel", blind_xz, py - .018, .018, "blind", .005)
    for x, z in ((-.130, .612), (.130, .612), (.114, .772), (-.114, .772)):
        c.disk("Resilient mounting washer", (x, py - .021, z), .0070, .006, "rubber", 16)
        c.screw((x, py - .026, z), .0028)

    # 3. Full RAF Hurricane Mk IIb / Merlin XX Instrument Suite (>= 8 mm bezel clearance!)
    gauges = (
        # Standard Centered RAF Blind-Flying 6-Pack (y = py - 0.022 = 0.418)
        ("Airspeed", -.092, .736, .036, "needle", "black"),
        ("Horizon", 0.000, .740, .038, "horizon", "black"),
        ("Climb", .092, .736, .036, "needle", "black"),
        ("Altitude", -.092, .646, .036, "needle", "black"),
        ("Direction", 0.000, .648, .037, "card", "black"),
        ("Turn", .092, .646, .036, "needle", "black"),
        # Port Merlin XX Engine, Fuel & Brake Air Group (y = py - 0.004 = 0.436)
        ("Boost", -.226, .636, .030, "needle", "black"),
        ("Rpm", -.226, .554, .031, "needle", "black"),
        ("Fuel", -.148, .546, .028, "needle", "bakelite_brown"),
        ("AirPressure", -.078, .546, .024, None, "bakelite_brown"),
        # Starboard Merlin XX Radiator, Oil & Oxygen Group (y = py - 0.004 = 0.436)
        ("Coolant", .198, .706, .029, "needle", "bakelite_brown"),
        ("OilTemp", .212, .626, .029, "needle", "bakelite_brown"),
        ("OilPressure", .212, .546, .027, None, "bakelite_brown"),
        ("Clock", .140, .546, .024, None, "black"),
        ("OxygenSupply", .072, .546, .023, None, "black"),
        ("OxygenAlt", .282, .546, .023, None, "black"),
    )
    for name, x, z, r, action, bmat in gauges:
        gy = (py - .022) if (-.142 < x < .142 and z >= .600) else (py - .004)
        c.instrument(name, x, gy, z, r, action, bezel_mat=bmat)

    # Altimeter 1000-ft sub-dial & live thousands needle
    c.face("Altimeter thousands inset", (-.092, py - .032, .632), .012, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.092, py - .035, .632), .012, .0009)

    # Live SlipBall seated in Turn & Bank curved raceway
    c.live.append(c.disk("SlipBall", (.092, py - .034, .630), .0036, .005, "ink", 18))

    # 4. Circular Hawker Undercarriage Indicator Dial (port upper dash) + live Gear lamps
    ux, uy, uz = -.196, py - .004, .716
    c.instrument("Undercarriage", ux, uy, uz, .024, None, bezel_mat="black")
    for lx, lz, name, mat_k in (
        (ux - .010, uz - .007, "GearDownLeft", "green"),
        (ux, uz + .009, "GearUp", "red"),
        (ux + .010, uz - .007, "GearDownRight", "green"),
    ):
        c.live.append(c.disk(name, (lx, uy - .008, lz), .0040, .004, mat_k, 16))
        c.disk("Gear lamp rim", (lx, uy - .006, lz), .0054, .003, "steel", 14)

    # 5. Vertical Linear Flap Indicator Strip (`-0.160, 0.646`) with live linear `NeedleFlap`
    fx, fy, fz = -.160, py - .004, .646
    c.box("Flap strip housing", (fx, fy - .002, fz), (.026, .010, .072), "black", .002)
    c.placard_front("Flap", fx, fy - .008, fz, .022, .068)
    c.covers.append(c.flat_mesh(
        "Flap strip glass",
        [(fx - .011, fy - .014, fz - .034), (fx + .011, fy - .014, fz - .034),
         (fx + .011, fy - .014, fz + .034), (fx - .011, fy - .014, fz + .034)],
        [(0, 1, 2, 3)], "glass",
    ))
    c.live.append(c.box("NeedleFlap", (fx - .003, fy - .011, fz + .022), (.014, .003, .0030), "ink", .0006))

    # 6. Hurricane Mk IIb Z3152 Data & Merlin XX Boost Limits Plates (lower center & port)
    c.placard_front("Limits", 0.0, py - .008, .556, .088, .021)
    c.placard_front("BoostNote", -.296, py - .008, .592, .066, .019)
    c.placard_front("Oxygen", .282, py - .008, .600, .054, .019)

    # 7. Lower Port 12x .303 Browning Armament Master Switch Box
    c.box("Armament switch box", (-.298, py - .006, .534), (.068, .024, .058), "frame", .004)
    c.placard_front("Armament", -.298, py - .020, .552, .060, .019)
    c.disk("Armament master ring", (-.314, py - .019, .524), .0064, .006, "steel", 14)
    c.rod("Armament master toggle", (-.314, py - .021, .524), (-.314, py - .034, .532), .0028, "red", 10)
    c.disk("Camera gun button", (-.282, py - .020, .524), .0075, .008, "brass", 14)

    # 8. Slung Horizontal Face-Up RAF P.8 Magnetic Compass on Center Cradle below Panel
    p8_tilt = -math.radians(72.0)
    p8_ctr = Vector((0.0, .348, .448))
    p8_n = Vector((0.0, -math.cos(math.radians(72.0)), math.sin(math.radians(72.0)))).normalized()
    p8_up = Vector((0.0, math.sin(math.radians(72.0)), math.cos(math.radians(72.0)))).normalized()
    # Solid pedestal from center floor keel tube up to P.8 housing + twin struts to under-panel crossbar
    c.rod("Compass pedestal post", (0.0, .335, .155), tuple(p8_ctr - p8_n * .026), .015, "tubular", 14)
    c.disk("Compass cradle ring", tuple(p8_ctr - p8_n * .026), .056, .018, "paint", 32, tuple(p8_n))
    for side in (-1, 1):
        c.rod("Compass cradle strut", tuple(p8_ctr - p8_n * .022 + Vector((side * .048, .014, 0.0))),
              (side * .046, py - .022, .498), .0052, "steel", 10)
    c.disk("P8 compass housing", tuple(p8_ctr - p8_n * .018), .048, .036, "black", 32, tuple(p8_n))
    bezel_pts = [
        tuple(p8_ctr + p8_n * .003 + Vector((math.cos(math.tau * i / 36) * .045, 0, 0))
              + p8_up * (math.sin(math.tau * i / 36) * .045))
        for i in range(37)
    ]
    c.tube("P8 compass grid bezel", bezel_pts, .0048, "steel", 2)
    cc_obj = c.face("CompassCard", tuple(p8_ctr + p8_n * .004), .039, "Compass")
    cc_obj.rotation_euler = (p8_tilt, 0.0, 0.0)
    c.live.append(cc_obj)
    c.covers.append(c.face_oriented("Compass glass", tuple(p8_ctr + p8_n * .008), .040, p8_n, p8_up))
    c.strip("Compass lubber index", tuple(p8_ctr + p8_n * .006 + p8_up * .028),
            tuple(p8_ctr + p8_n * .006 + p8_up * .038), .0024, .0024, "ink")

    # 9. Hawker Tubular Gunsight Cross-Bracket & RAF G.M.2 Mk II Reflector Sight!
    #    Strictly clear of ArmourPane (forward glass y=0.611 at z=0.950) & centered on eye (0, -0.02, 0.920)!
    arch_pts = []
    for k in range(19):
        t = -1.0 + 2.0 * k / 18.0
        ax = t * 0.215
        ay = 0.408 + 0.032 * (t * t)
        az = 0.838 - 0.056 * (abs(t) ** 2.0)
        arch_pts.append((ax, ay, az))
    c.tube("Gunsight tubular arch", arch_pts, .0120, "tubular", 4)
    for side in (-1, 1):
        a_lo = (side * .068, .412, .832)
        a_fwd = (side * .085, .510, .804)
        c.rod("Gunsight forward stay", a_lo, a_fwd, .0072, "tubular", 12)
        c.box("Gunsight stay foot", a_fwd, (.022, .022, .020), "frame", .003)
        c.box("Gunsight arch foot", (side * .215, .440, .782), (.026, .032, .030), "frame", .004)

    # G.M.2 Mk II Reflector Sight Body (clamped to tubular arch at y=0.398, z=0.865)
    sy, sz = 0.388, 0.920
    c.disk("GM2 arch clamp collar", (0.0, .408, .838), .0165, .042, "frame", 20, (1, 0, 0))
    c.rod("GM2 sight pedestal", (0.0, .408, .838), (0.0, sy + .008, sz - .052), .012, "black", 16)
    c.disk("GM2 optical cylinder", (0.0, sy + .008, sz - .058), .031, .048, "black", 32, (0, 0, 1))
    c.disk("GM2 range drum ring", (0.0, sy + .008, sz - .044), .034, .010, "brass", 28, (0, 0, 1))
    c.disk("GM2 span knurl wheel", (.035, sy + .008, sz - .058), .011, .008, "brass", 18, (1, 0, 0))
    c.disk("GM2 collimator rim", (0.0, sy + .008, sz - .033), .025, .007, "brass", 28, (0, 0, 1))
    c.disk("GM2 projector lens", (0.0, sy + .008, sz - .031), .020, .004, "refl_edge", 28, (0, 0, 1))
    c.box("GM2 dimmer rheostat", (-.040, sy + .008, sz - .058), (.022, .026, .028), "frame", .003)
    c.disk("GM2 dimmer knob", (-.053, sy + .008, sz - .058), .0085, .010, "brass", 16, (1, 0, 0))
    c.placard_front("Sight", 0.0, sy - .026, sz - .062, .054, .019)
    c.box("GM2 forehead crash pad", (0.0, sy - .026, sz - .044), (.068, .015, .016), "leather", .005, smooth=True)
    c.tube("GM2 sight power lead", [
        (.028, sy + .008, sz - .064), (.042, sy + .028, sz - .076), (.052, sy + .055, .804),
    ], .0028, "rubber", 2)

    # Folding ring-and-bead backup sight mounted neatly on starboard side of GM2 body
    c.rod("Backup sight stem", (.034, sy + .018, sz - .038), (.052, sy + .018, sz - .016), .0025, "steel", 8)
    ring_bk = [(.052 + math.cos(math.tau * i / 18) * .011, sy + .018, sz - .005 + math.sin(math.tau * i / 18) * .011)
               for i in range(19)]
    c.tube("Backup ring sight", ring_bk, .0016, "steel", 2)

    # 45-degree raked ReflectorPane centered dead-on pilot eye boreline (0.000, 0.365, 0.920)!
    # UV (0,0)-(1,1) maps cockpit_gunsight.gdshader reticle directly into the pilot's eye line!
    rw = 0.052
    refl_pane = [
        (-rw, .335, .890), (+rw, .335, .890),
        (+rw, .395, .950), (-rw, .395, .950),
    ]
    c.pane("ReflectorPane", refl_pane)
    rn = (Vector(refl_pane[1]) - Vector(refl_pane[0])).cross(Vector(refl_pane[3]) - Vector(refl_pane[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0036) for p in refl_pane]
    c.mesh("Reflector glass edge", [*refl_pane, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        px = side * (rw + 0.002)
        c.strip("GM2 reflector post", (px, .334, .888), (px, .396, .952), .0068, .0084, "frame")
        c.rod("GM2 post foot", (px, .336, .890), (side * .030, sy + .006, sz - .048), .0048, "steel", 10)
        c.disk("GM2 clamp screw", (px + side * .0042, .365, .920), .0042, .0042, "brass", 12, (1, 0, 0))


# ---------------------------------------------------------------------------
# Port & Starboard Authentic Hurricane Mk IIb Tubular-Mounted Controls
# ---------------------------------------------------------------------------


def build_sidewall_controls(c: HurricaneShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    def wall_anchor_x(side: int, y: float, z: float) -> float:
        ox = fuselage_outer_x(y, max(0.18, min(0.74, z)), fuse_bvh)
        return side * min(0.402, ox - 0.028)

    # ==================== PORT SIDEWALL CONTROLS (-X) ====================

    # 1. Port Hawker Throttle / Rotol Prop / Mixture Quadrant (y = +0.16, z = 0.51)
    qx, qy, qz = -.312, .165, .510
    quad_parts = [c.box("Port quadrant chassis", (qx, qy, qz), (.094, .210, .086), "paint", .008)]
    for my in (.080, .240):
        quad_parts.append(c.rod("Quadrant wall mount", (qx, my, qz), (wall_anchor_x(-1, my, qz), my, qz), .0085, "tubular", 10))
    c.placard_console("Power", -.300, .245, .556, .088, .026, side=-1, slope_deg=0.0, along_y=False)

    lever_specs = (
        (-.336, .210, .658, "black", "Throttle", "ThrottleLever"),
        (-.310, .172, .636, "alloy", "PropPitch", "PropLever"),
        (-.286, .142, .614, "red", "Mixture", "MixtureLever"),
    )
    for lx, ly_tip, lz_tip, grip_mat, lname, anim_name in lever_specs:
        quad_parts.append(c.box("Quadrant slot cheek", (lx, qy - .010, qz + .043), (.011, .128, .010), "black", .002))
        arm_parts = [c.tube(
            f"{lname} lever arm",
            [(lx, qy, qz), (lx, qy - .004, qz + .072), (lx, ly_tip, lz_tip), (lx, ly_tip, lz_tip + .008)],
            .0062, "steel", 3,
        )]
        if lname == "Throttle":
            arm_parts.append(c.rod("Throttle grip cylinder", (lx - .025, ly_tip, lz_tip), (lx + .025, ly_tip, lz_tip), .0130, "rubber", 22))
            arm_parts.append(c.disk("Throttle grip endcap", (lx + .027, ly_tip, lz_tip), .0115, .005, "brass", 16, (1, 0, 0)))
            arm_parts.append(c.disk("Throttle R/T button", (lx - .027, ly_tip, lz_tip), .0058, .005, "red", 12, (1, 0, 0)))
        else:
            arm_parts.append(c.knob_sculpted(f"{lname} grip knob", lx, ly_tip, lz_tip, .010, .012, .010, grip_mat))
        c.animated_specs.append((anim_name, arm_parts, (lx, qy, qz), None))
    quad_parts.append(c.rod("Quadrant friction axle", (qx, qy, qz + .010), (-.254, qy, qz + .010), .0065, "steel", 14))
    quad_parts.append(c.disk("Quadrant friction wheel", (-.252, qy, qz + .010), .019, .011, "black", 24, (1, 0, 0)))
    # 2-speed Merlin XX Supercharger (M / S) lever right ahead of throttle box!
    quad_parts.append(c.box("Supercharger gate", (-.305, .308, .512), (.044, .062, .048), "frame", .005))
    quad_parts.append(c.rod("Supercharger mount", (-.305, .308, .512), (wall_anchor_x(-1, .308, .512), .308, .512), .007, "tubular", 8))
    quad_parts.append(c.strip("Supercharger lever", (-.305, .308, .534), (-.290, .322, .608), .008, .008, "steel"))
    quad_parts.append(c.knob_sculpted("Supercharger knob", -.288, .324, .612, .010, .010, .010, "yellow"))
    join_meshes("Port throttle quadrant", quad_parts, c.group)
    c.placard_side("Supercharger", -.282, .308, .512, .064, .020, normal_x=1.0)

    # 2. Notched Ventral Glycol Radiator Shutter Lever (port below throttle, y = +0.23, z = 0.39)
    rad_parts = [
        c.box("Radiator notched quadrant", (-.336, .225, .392), (.052, .128, .054), "frame", .006),
        c.rod("Radiator quadrant mount", (-.336, .225, .392), (wall_anchor_x(-1, .225, .392), .225, .392), .008, "tubular", 10),
        c.strip("Radiator shutter lever", (-.322, .225, .414), (-.290, .258, .484), .008, .008, "steel"),
        c.knob_sculpted("Radiator lever ball", -.288, .260, .488, .010, .010, .010, "black"),
    ]
    join_meshes("Radiator shutter assembly", rad_parts, c.group)
    c.placard_side("Radiator", -.308, .225, .392, .092, .027, normal_x=1.0)

    # 3. Animated Spoked Elevator Trim Wheel & Horizontal Rudder Trim Crank (port lower frame y = -0.06)
    tx, ty, tz = -.338, -.060, .438
    c.box("Trim gearbox housing", (tx, ty, tz), (.072, .190, .080), "paint", .008)
    c.rod("Trim gearbox wall mount", (tx + .010, ty, tz), (wall_anchor_x(-1, ty, tz) - .008, ty, tz), .012, "tubular", 10)
    c.placard_side("Trim", tx + .038, ty + .055, tz + .022, .076, .022, normal_x=1.0)
    for wy, wr, wname in ((-.100, .048, "ElevatorTrimWheel"), (-.008, .031, "RudderTrimWheel")):
        wx = -.295
        ring_pts = [(wx, wy + wr * math.cos(math.tau * i / 28), tz + .012 + wr * math.sin(math.tau * i / 28))
                    for i in range(29)]
        w_parts = [
            c.tube("Scalloped trim wheel", ring_pts, .0072, "black", 2),
            c.rod("Trim wheel axle", (tx, wy, tz + .012), (wx + .010, wy, tz + .012), .0095, "steel", 14),
        ]
        for k in range(4):
            a = math.tau * k / 4.0
            w_parts.append(c.rod("Trim wheel spoke", (wx, wy, tz + .012),
                                 (wx, wy + wr * math.cos(a), tz + .012 + wr * math.sin(a)), .0038, "steel", 8))
        c.animated_specs.append((wname, w_parts, (wx, wy, tz + .012), None))

    # 4. Main Fuel Cock (MAIN / RESERVE / OFF) on port lower wall + TR.1133 VHF Radio Controller!
    fcx, fcy, fcz = -.348, .055, .325
    c.box("Main fuel cock housing", (fcx, fcy, fcz), (.064, .096, .066), "paint", .006)
    c.rod("Fuel cock wall mount", (fcx, fcy, fcz), (wall_anchor_x(-1, fcy, fcz), fcy, fcz), .008, "tubular", 10)
    c.disk("Fuel cock boss", (fcx + .034, fcy, fcz), .016, .014, "brass", 20, (1, 0, 0))
    c.strip("Fuel cock handle", (fcx + .042, fcy - .016, fcz - .012), (fcx + .042, fcy + .022, fcz + .016), .007, .007, "brass")
    c.placard_side("FuelCock", fcx + .034, fcy, fcz + .024, .078, .024, normal_x=1.0)

    rx, ry, rz = -.328, -.165, .565
    rad_box_parts = [
        c.box("TR 1133 radio case", (rx, ry, rz), (.076, .138, .088), "black", .008),
        c.rod("Radio wall mount", (rx, ry, rz), (wall_anchor_x(-1, ry, rz), ry, rz), .0085, "tubular", 10),
        c.box("TR 1133 face plate", (rx + .039, ry, rz), (.006, .124, .074), "panel", .002),
        c.tube("Radio braided harness", [
            (rx + .005, ry - .052, rz - .015), (rx - .016, ry - .130, rz - .085), (rx - .014, -.440, .380),
        ], .0048, "rubber", 3),
    ]
    join_meshes("TR 1133 radio assembly", rad_box_parts, c.group)
    c.placard_side("Radio", rx + .043, ry, rz + .020, .088, .027, normal_x=1.0)
    for i in range(5):
        py_b = ry + .042 - i * .021
        c.disk("Radio button collar", (rx + .043, py_b, rz - .016), .0065, .005, "steel", 12, (1, 0, 0))
        c.disk("Radio preset button", (rx + .048, py_b, rz - .016), .0046, .007, "red" if i == 4 else "black", 12, (1, 0, 0))

    # ==================== STARBOARD SIDEWALL CONTROLS (+X) ====================

    # 1. Iconic Hawker Combined Hydraulic H-Gate Selector (`GearLever` & `FlapLever`!)
    #    Famous Hurricane dog-leg H-gate on starboard tubular sidewall (y = +0.20, z = 0.485)
    hx, hy, hz = .312, .205, .485
    hyd_parts = [
        c.box("Hydraulic H-gate housing", (hx, hy, hz), (.092, .162, .084), "frame", .008),
        c.rod("Hydraulic H-gate mount", (hx, hy, hz), (wall_anchor_x(1, hy, hz), hy, hz), .0085, "tubular", 10),
        # Raised machined steel H-gate plate with dual parallel slots + safety cross-bridge!
        c.box("H-gate top plate", (hx - .004, hy, hz + .044), (.076, .142, .008), "steel", .002),
        c.box("H-gate slot U/C", (hx - .022, hy, hz + .048), (.012, .112, .006), "black", .001),
        c.box("H-gate slot Flaps", (hx + .012, hy, hz + .048), (.012, .112, .006), "black", .001),
        c.box("H-gate neutral bridge", (hx - .005, hy, hz + .048), (.038, .014, .006), "black", .001),
        c.box("U/C safety latch plate", (hx - .022, hy + .044, hz + .052), (.022, .018, .010), "red", .002),
    ]
    c.placard_side("Hydraulic", hx - .048, hy, hz + .004, .096, .028, normal_x=-1.0)
    # Animated GearLever (red knob) & FlapLever (alloy knob) rising from H-gate slots
    for lx_s, ly_s, lmat, anim in (
        (hx - .022, hy + .022, "red", "GearLever"),
        (hx + .012, hy - .020, "alloy", "FlapLever"),
    ):
        arm = [
            c.strip("Hydraulic H-gate arm", (lx_s, ly_s, hz + .024), (lx_s - .026, ly_s - .010, hz + .126), .009, .008, "steel"),
            c.knob_sculpted("Hydraulic H-gate knob", lx_s - .028, ly_s - .012, hz + .130, .011, .011, .011, lmat),
        ]
        c.animated_specs.append((anim, arm, (lx_s, ly_s, hz + .024), None))
    join_meshes("Hydraulic H-gate selector", hyd_parts, c.group)
    for j in range(3):
        c.tube("Hydraulic selector pipe", [
            (hx + .014, hy + .074, hz - .014 + j * .014),
            (hx + .018, .440, hz - .024 + j * .014),
            (hx + .018, .692, hz - .024 + j * .014),
        ], .0038, "copper", 2)

    # 2. Starboard Emergency Hydraulic Hand Wobble Pump (aft of H-gate, y = -0.04)
    c.rod("Emergency handpump barrel", (.348, -.160, .240), (.322, -.035, .410), .014, "steel", 16)
    c.rod("Emergency handpump rod", (.322, -.035, .410), (.300, .012, .512), .008, "alloy", 12)
    c.rod("Handpump T-grip", (.276, .012, .514), (.322, .012, .514), .011, "black", 16)

    # 3. Starboard Engine Starter, Magneto Switches & Ki-Gass Priming / Windscreen De-icing Pump
    igx, igy, igz = .326, .345, .565
    c.box("Ignition and starter box", (igx, igy, igz), (.072, .122, .078), "frame", .007)
    c.rod("Ignition box mount", (igx, igy, igz), (wall_anchor_x(1, igy, igz), igy, igz), .008, "tubular", 10)
    c.placard_side("Ignition", igx - .038, igy, igz + .018, .092, .025, normal_x=-1.0)
    for my_s in (igy + .034, igy + .008):
        c.disk("Magneto switch boss", (igx - .038, my_s, igz - .014), .006, .008, "black", 14, (1, 0, 0))
        c.rod("Magneto toggle", (igx - .041, my_s, igz - .014), (igx - .054, my_s, igz - .006), .0025, "steel", 10)
    for my_b, bcol in ((igy - .018, "black"), (igy - .040, "brass")):
        c.disk("Starter button rim", (igx - .038, my_b, igz - .014), .0085, .008, "brass", 16, (1, 0, 0))
        c.disk("Starter button cap", (igx - .044, my_b, igz - .014), .0060, .007, bcol, 16, (1, 0, 0))

    # Ki-Gass primer & windscreen de-icing hand pump on lower starboard frame
    c.rod("Ki-Gass primer barrel", (.350, .335, .265), (.322, .348, .448), .010, "brass", 16)
    c.disk("Ki-Gass primer knob", (.322, .348, .452), .013, .012, "black", 18, (0, 0, 1))
    c.placard_side("Priming", .332, .345, .395, .084, .028, normal_x=-1.0)

    # 4. Starboard Cockpit Lamp Dimmers & Signalling Switch Box (y = -0.02, z = 0.57)
    ex, ey, ez = .326, -.020, .570
    c.box("Signalling switch box", (ex, ey, ez), (.074, .165, .078), "black", .008)
    c.rod("Signalling box mount", (ex, ey, ez), (wall_anchor_x(1, ey, ez), ey, ez), .008, "tubular", 10)
    c.placard_side("Electrical", ex - .039, ey, ez + .020, .092, .027, normal_x=-1.0)
    for i in range(4):
        sy_s = ey + .048 - i * .032
        c.disk("Switch bezel nut", (ex - .039, sy_s, ez - .014), .0065, .005, "steel", 12, (1, 0, 0))
        c.rod("Switch toggle", (ex - .041, sy_s, ez - .014), (ex - .055, sy_s, ez - .006), .0028, "red" if i == 0 else "alloy", 10)
    c.disk("Panel dimmer knob", (ex - .041, ey - .064, ez - .014), .012, .012, "black", 18, (1, 0, 0))

    # 5. Starboard Emergency Knock-Out Escape Rip-Panel & Red Release Handle (iconic Hurricane feature!)
    #    Positioned right below starboard sill at y = +0.06, z = 0.705
    esc_parts = [
        c.box("Escape rip-panel frame", (.286, .065, .712), (.022, .120, .028), "frame", .004),
        c.rod("Escape bracket mount", (.286, .065, .712), (wall_anchor_x(1, .065, .712), .065, .712), .007, "tubular", 8),
        c.strip("Emergency escape handle", (.275, .018, .716), (.255, .102, .728), .011, .011, "red"),
        c.knob_sculpted("Emergency escape knob", .253, .106, .730, .010, .010, .010, "red"),
    ]
    join_meshes("Emergency escape rip-panel", esc_parts, c.group)
    c.placard_side("Escape", .272, .065, .684, .084, .026, normal_x=-1.0)

    # Port sliding hood latch handle & UV cockpit flood lamps on upper longeron
    hl_parts = [
        c.box("Hood latch gearbox", (-.284, -.045, .732), (.026, .098, .024), "frame", .004),
        c.rod("Hood latch wall mount", (-.284, -.045, .732), (wall_anchor_x(-1, -.045, .732), -.045, .732), .007, "tubular", 8),
        c.strip("Sliding hood handle", (-.272, -.045, .736), (-.246, -.102, .748), .011, .011, "steel"),
        c.knob_sculpted("Sliding hood grip", -.242, -.106, .750, .0095, .011, .0095, "black"),
    ]
    join_meshes("Sliding hood latch assembly", hl_parts, c.group)
    c.placard_side("HoodLatch", -.270, -.045, .704, .080, .025, normal_x=1.0)

    for side in (-1, 1):
        c.box("Cockpit UV clamp", (side * .258, .355, .742), (.024, .030, .024), "frame", .002)
        c.disk("Cockpit UV lamp body", (side * .244, .348, .736), .011, .022, "black", 14, (-side * .6, .6, -.5))

    # Corrugated RAF oxygen breathing hose cleanly routed from starboard dash along seat flank
    c.tube("Oxygen corrugated hose", [
        (.282, .432, .520), (.298, .280, .395), (.308, .080, .365), (.285, -.140, .410),
    ], .0100, "rubber", 4)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: HurricaneShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-0.52, -0.25, 0.05, 0.35, 0.68):
        ox = min(0.420, fuselage_outer_x(y, 0.50, fuse_bvh) - 0.026)
        z_s = hood_sill_z(y)
        rings.append([
            (ox * 0.60, y, z_s), (ox, y, .46), (.65 * ox, y, .14),
            (-.65 * ox, y, .14), (-ox, y, .46), (-ox * 0.60, y, z_s),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", PANEL_XZ, .456, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", ARMOUR_XZ, -.462, .011, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    ac = ext["armour_corners"]
    dy_ws = ac[0][1] - ac[3][1]
    dz_ws = ac[3][2] - ac[0][2]
    rake_horiz_deg = math.degrees(math.atan2(dz_ws, dy_ws))
    rake_vert_deg = math.degrees(math.atan2(dy_ws, dz_ws))
    print(
        f"[hurricane-mk2b-cockpit] ArmourPane corners={[[round(v, 4) for v in p] for p in ac]} "
        f"rake_atan2(dz,dy)={rake_horiz_deg:.2f} deg (from vert={rake_vert_deg:.2f} deg)"
    )

    with tempfile.TemporaryDirectory(prefix="hurricane_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "hurricane_mk2b_cockpit_atlas.png")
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
            for key in ("crinkle", "bs283", "tubular", "frame", "doped", "rubber")
        }

        c = HurricaneShowcaseCockpit(atlas_path, surface_maps)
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
        generate_hurricane_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/hurricane-mk2b/model/hurricane-mk2b_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/hurricane-mk2b/model/hurricane-mk2b_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
