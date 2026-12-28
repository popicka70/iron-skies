"""Build the showcase Hawker Hurricane Mk IIb (Z3152 / BE-V) hero cockpit GLB; see spec 0016.

Fitted directly to `hurricane-mk2b_lod0.glb` exterior BVHs (`Canopy`, `CanopyHoodGlass`,
`FuselageFront`, `FuselageCenter`, `FuselageRear`) so the iconic Hurricane doghouse flat
laminated armoured windscreen, four-bow sliding hood, bolted head armour, tubular-steel lower
truss under smooth painted side walls, ribbed footboards over an open floor, LF686-pattern
instrument layout, Reflector Sight Mk II, cord-bound spade grip, port throttle/trim controls,
starboard WHEELS/FLAPS gate, P.8 compass and Sutton harness close the cabin with zero defects on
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
    "Limits": ("HURRICANE Mk IIb · Z3152", "ROLLS-ROYCE MERLIN XX", 4.2, "dark"),
    "Power": ("THROTTLE · PROP · MIX", "SLOW  ·  OPEN  ·  CUT-OFF", 3.4, "dark"),
    "Supercharger": ("SUPERCHARGER", "M  MODERATE · S  FULL", 3.2, "dark"),
    "Radiator": ("RADIATOR SHUTTER", "OPEN  ·  CLIMB  ·  SHUT", 3.4, "dark"),
    "Trim": ("TRIMMING TABS", "NOSE HEAVY · TAIL HEAVY", 3.4, "dark"),
    "FuelCock": ("FUEL COCK", "MAIN  ·  RESERVE  ·  OFF", 3.2, "dark"),
    "Radio": ("T.R. 1133  V.H.F.", "A    B    C    D    OFF", 3.2, "dark"),
    "Hydraulic": ("WHEELS     FLAPS", "RETURN LEVER TO NEUTRAL", 3.2, "dark"),
    "Ignition": ("STARTER    MAGNETOS", "START · BOOST COIL · 1 · 2", 3.6, "dark"),
    "Priming": ("KI-GASS PRIMING", "DE-ICE  ·  PUMP  ·  LOCK", 3.0, "dark"),
    "Electrical": ("SIGNALLING & LAMPS", "NAV · INST · PITOT · IFF", 3.4, "dark"),
    "Oxygen": ("OXYGEN MK VIIIC", "DELIVERY · SUPPLY", 2.8, "dark"),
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

        bg_map = {"dark": (24, 26, 24)}
        fg_map = {
            "dark": ((236, 232, 210), (184, 186, 172), (140, 144, 134)),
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
        nx, ny = -dx, dy  # OpenGL: green points up, array rows run down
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

    # 2. Authentic RAF Interior Grey-Green (BS 381C #283 / MAP Grey-Green) (#6a7664)
    #    Used on exposed Hurricane tubular-steel Warren truss, seat, brackets & forward tub!
    bs283_h = 0.24 * _tile_noise(128) + 0.46 * _tile_noise(36) + 0.30 * _tile_noise(12)
    bs283_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    bs283_albedo[..., 0] = np.clip(106 + bs283_h * 20, 76, 136)
    bs283_albedo[..., 1] = np.clip(118 + bs283_h * 22, 85, 148)
    bs283_albedo[..., 2] = np.clip(100 + bs283_h * 18, 70, 128)
    bs283_nrm = _height_to_normal(bs283_h, 1.35)
    bs283_orm = np.zeros((n, n, 3), dtype=np.uint8)
    bs283_orm[..., 0] = 255
    bs283_orm[..., 1] = np.clip(134 + bs283_h * 26, 98, 176)
    bs283_orm[..., 2] = 44

    # 3. Hurricane Tubular-Steel Warren Truss Grey-Green Enamel (slightly more satin metallic gleam!)
    tube_h = 0.25 * _tile_noise(112) + 0.42 * _tile_noise(28)
    tube_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    tube_albedo[..., 0] = np.clip(106 + tube_h * 18, 76, 136)
    tube_albedo[..., 1] = np.clip(118 + tube_h * 20, 84, 148)
    tube_albedo[..., 2] = np.clip(100 + tube_h * 18, 70, 128)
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

    # 5. Fabric side wall painted cockpit grey-green (LF686 interior)
    u = np.linspace(0, math.tau * 64.0, n, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, u)
    weave = 0.22 * np.sin(uu) * np.sin(vv)
    doped_h = weave + 0.40 * _tile_noise(48) + 0.25 * _tile_noise(16)
    doped_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    doped_albedo[..., 0] = np.clip(104 + doped_h * 20, 74, 134)
    doped_albedo[..., 1] = np.clip(114 + doped_h * 20, 82, 144)
    doped_albedo[..., 2] = np.clip(97 + doped_h * 18, 66, 126)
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
    """Import hurricane-mk2b_lod0.glb once to extract its canopy and hull BVHs."""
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

    return {
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass")),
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
        canopy_mat = image_material(
            "HurricaneCanopyFramePaint", bs283_alb, bs283_nrm, uv_scale=2.8, orm_path=bs283_orm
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
            "canopy": canopy_mat,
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
            "leather": material("HurricaneLeather", (.046, .030, .020), .70, .0),
            "cord": material("HurricaneGripCord", (.40, .29, .15), .86, .0),
            "webbing": material("HurricaneWebbing", (.32, .26, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("HurricaneNeedle", (.86, .82, .62), .52, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("HurricaneDialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "armour_edge", "refl_edge", "dial"}:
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

    def slab(self, name: str, outline, thickness, mat_key: str):
        """Flat plate from a 3D outline extruded by the vector `thickness`."""
        n = len(outline)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        verts = [tuple(p) for p in outline] + [tuple(p + thickness) for p in outline]
        return self.mesh(name, verts, faces, mat_key)

    def strip(self, name: str, a, b, width: float, depth: float, mat_key: str):
        a_v, b_v = Vector(a), Vector(b)
        obj = self.box(name, (a_v + b_v) / 2, (width, (b_v - a_v).length, depth), mat_key, min(width, depth) * .22)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b_v - a_v).to_track_quat("Y", "Z")
        return obj

    def mitred_bar(self, name: str, points, section, inward_fn, mat_key: str,
                   closed: bool = False, outward_from: Vector | None = None):
        """Sweep a constant section along straight segments with true mitred joints.

        `section` is (across, inboard) from the glass line, `inward_fn(direction)` the inboard
        normal of each segment. With `outward_from`, +across always points away from that point.
        """
        pts = [Vector(p) for p in points]
        n_pts, n_sec = len(pts), len(section)
        segs = []
        for i in range(n_pts if closed else n_pts - 1):
            a, b = pts[i], pts[(i + 1) % n_pts]
            d = (b - a).normalized()
            n = Vector(inward_fn(d))
            n = (n - d * n.dot(d)).normalized()
            w = d.cross(n)
            if outward_from is not None and w.dot((a + b) * 0.5 - outward_from) < 0.0:
                w = -w
            segs.append((d, n, w))
        verts = []
        for i, p in enumerate(pts):
            if closed:
                near = (segs[i - 1], segs[i])
            else:
                near = (segs[max(0, i - 1)], segs[min(i, n_pts - 2)])
            mitre = (near[0][0] + near[1][0]).normalized()
            for u, v in section:
                corner = Vector()
                for d, n, w in near:
                    q = w * u + n * v
                    corner += p + q - d * (q.dot(mitre) / d.dot(mitre))
                verts.append(tuple(corner * 0.5))
        faces = [
            (i * n_sec + j, i * n_sec + (j + 1) % n_sec,
             ((i + 1) % n_pts) * n_sec + (j + 1) % n_sec, ((i + 1) % n_pts) * n_sec + j)
            for i in range(len(segs)) for j in range(n_sec)
        ]
        if not closed:
            faces.append(tuple(range(n_sec - 1, -1, -1)))
            faces.append(tuple((n_pts - 1) * n_sec + j for j in range(n_sec)))
        return self.mesh(name, verts, faces, mat_key, smooth=True, split_deg=28.0)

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
        obj = self.card(name, corners, [tuple(range(len(corners)))], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new(name="UVMap").data
        if len(corners) == 4:
            corner_uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        else:
            xs, zs = [p[0] for p in corners], [p[2] for p in corners]
            corner_uvs = [((x - min(xs)) / (max(xs) - min(xs)), (z - min(zs)) / (max(zs) - min(zs)))
                          for x, z in zip(xs, zs)]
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
            (1.12, .008), (1.12, -.005), (1.08, -.0095), (1.04, -.0128),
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

# Main instrument panel contour at PANEL_Y = +0.440 (strictly inside fuselage_outer_x!)
PANEL_Y = 0.440
PANEL_TILT_SLOPE = 0.155  # 8.8 deg tilt so panel normal meets hero eye (0, -0.02, 0.920) <= 24 deg
PANEL_XZ = [
    (-.336, .452), (.336, .452), (.352, .575), (.308, .668),
    (.260, .736), (.215, .774), (.128, .798), (-.128, .798),
    (-.215, .774), (-.260, .736), (-.308, .668), (-.352, .575),
]


def _panel_y(z: float) -> float:
    return PANEL_Y + (z - 0.620) * PANEL_TILT_SLOPE

# Armour plate behind the seat, below the sill.
SEAT_ARMOUR_Y = -0.325
ARMOUR_XZ = [(-.215, .465), (.215, .465), (.226, .752), (-.226, .752)]

# Raked bulkhead closing the turtledeck fairing directly behind the pilot's head (starboard half of
# the exterior opening). Cockpit view hides `FuselageCenter`, so the cockpit must close it itself.
FAIRING_FRONT = ((0.2600, -0.2200, 0.7560), (0.1450, -0.3130, 1.0280), (0.0840, -0.3330, 1.0810),
                 (0.0, -0.3340, 1.0870))
FAIRING_LEAN = math.atan2(0.1140, 0.3310)


def fairing_outline(inset: float, z_min: float = 0.0) -> list[Vector]:
    """Port-to-starboard outline of the fairing bulkhead, shrunk by `inset` and cut at `z_min`."""
    half = [Vector((max(0.0, x - inset), y, z - (inset if z > 0.8 else 0.0))) for x, y, z in FAIRING_FRONT]
    if z_min > half[0].z:
        half[0] = half[0].lerp(half[1], (z_min - half[0].z) / (half[1].z - half[0].z))
    port = [Vector((-p.x, p.y, p.z)) for p in half[:-1]]
    return port + list(reversed(half))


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

    # Side walls: one continuous painted fabric skin from the aft bulkhead to the firewall
    c.skin("Painted fabric cockpit wall", [tub_ring(y) for y in ys], "doped", thickness=0.005, smooth=True)

    # Forward firewall bulkhead (y=+0.702) & aft turtledeck bulkhead (y=-0.545) closing ends watertight!
    fwd_ring = tub_ring(0.702)
    c.plate("Forward engine firewall", [(p[0] * 0.996, p[2]) for p in fwd_ring], 0.692, .016, "paint", .002)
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
        # Twin painted footboards with lengthwise ribs; there is no flat floor
        c.box("Heel trough base", (side * .136, .345, .178), (.132, .560, .014), "paint", .003)
        for wall_s in (-1, 1):
            c.box("Heel trough lip", (side * .136 + wall_s * .063, .345, .195), (.008, .545, .024), "paint", .002)
        for i in range(5):
            c.box("Tread serration", (side * .136 + (i - 2) * .0215, .345, .186), (.0045, .540, .004), "paint", .0010)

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

    # Side forward cheek bulkheads closing triangle between tilted panel edges and curved sidewall!
    for side in (-1, 1):
        cheek_verts = []
        z_top_c = hood_sill_z(0.442) - 0.002
        cheek_zs = [0.452, 0.575, 0.668, 0.736, z_top_c]
        pxs = [0.332, 0.346, 0.302, 0.254, 0.212]
        for z_c, px in zip(cheek_zs, pxs):
            yc = _panel_y(z_c) + 0.004
            wx = tub_wall_x(yc, min(z_c, 0.74), inset=0.022)
            wx = max(wx, px + 0.006)
            cheek_verts.append((side * px, yc, z_c))
            cheek_verts.append((side * wx, yc, z_c))
        cheek_faces = [
            (i * 2, i * 2 + 1, (i + 1) * 2 + 1, (i + 1) * 2) if side > 0
            else (i * 2, (i + 1) * 2, (i + 1) * 2 + 1, i * 2 + 1)
            for i in range(len(cheek_zs) - 1)
        ]
        c.mesh("Forward panel side cheek", cheek_verts, cheek_faces, "paint", smooth=False)

    # Shelf behind the shoulders, from the seat armour forward to the foot of the fairing bulkhead
    aft_ys = [-0.335, -0.300, -0.262, -0.224]
    aft_sh_rings = []
    for ay in aft_ys:
        z_s = 0.742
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
        return min(0.390, tub_wall_x(y, z, inset=0.042))

    for side in (-1, 1):
        # Upper and lower longerons. Nothing runs under the sill: the wall above the upper tube is smooth.
        for z_lon, rad in ((0.465, 0.0125), (0.185, 0.0130)):
            pts = [(side * truss_x(y, z_lon), y, z_lon) for y in truss_ys]
            c.tube("Hawker tubular longeron", pts, rad, "tubular", 3)
            for px, py, pz in pts:
                ox = side * (tub_wall_x(py, pz, inset=0.022) - 0.002)
                c.rod("Longeron wall bracket", (px, py, pz), (ox, py, pz), .0080, "paint", 10)

        for i, y_st in enumerate(truss_ys):
            x_mid = side * truss_x(y_st, 0.465)
            x_bot = side * truss_x(y_st, 0.185)
            c.rod("Hawker vertical strut", (x_bot, y_st, 0.185), (x_mid, y_st, 0.465), .0105, "tubular", 12)
            if i < len(truss_ys) - 1:
                y_nx = truss_ys[i + 1]
                (z0, z1) = (0.185, 0.465) if i % 2 == 0 else (0.465, 0.185)
                c.rod("Hawker diagonal truss", (side * truss_x(y_st, z0), y_st, z0),
                      (side * truss_x(y_nx, z1), y_nx, z1), .0090, "tubular", 12)

            # Welded & riveted Hawker gusset plates at every longeron node (anchored to wall!)
            gx_in, gx_wall = truss_x(y_st, 0.465), tub_wall_x(y_st, 0.465, inset=0.026)
            gw = max(0.014, abs(gx_wall - gx_in) + 0.014)
            c.box("Tubular gusset plate", (side * 0.5 * (gx_in + gx_wall), y_st, 0.465), (gw, .030, .028), "paint", .002)
            c.rivet("Gusset bolt", (side * gx_in - side * .003, y_st, 0.465), (-side, 0, 0), .0030, "zinc")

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
               "canopy", thickness=0.006, smooth=False)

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
    y_arm = SEAT_ARMOUR_Y
    c.plate("Seat armour", ARMOUR_XZ, y_arm, .014, "paint", .003)
    for side in (-1, 1):
        c.rod("Armour mounting brace", (side * .190, y_arm + .004, .690), (side * .205, -0.550, .690), .012, "tubular", 12)
        c.strip("Armour lower gusset", (side * .208, y_arm + .008, .520),
                (side * tub_wall_x(y_arm + .008, .520, inset=0.020), y_arm + .008, .520), .022, .020, "paint")
        for z_b in (.540, .640, .728):
            c.disk("Armour hex bolt", (side * .196, y_arm + .015, z_b), .0052, .005, "zinc", 6)

    # Fairing bulkhead with the bare bolted head armour (CH 4014-era photographs show no pad)
    lean_n = Vector((0.0, math.cos(FAIRING_LEAN), math.sin(FAIRING_LEAN)))
    c.slab("Turtledeck fairing bulkhead", fairing_outline(.007), -lean_n * .006, "paint")
    c.slab("Head armour plate", [p + lean_n * .0005 for p in fairing_outline(.026, .790)], lean_n * .009, "paint")
    for p in fairing_outline(.036, .806):
        c.disk("Armour hex bolt", tuple(p + lean_n * .011), .0052, .005, "zinc", 6, tuple(lean_n))
    # Seat vertical adjustment tubes + pressed RAF Grey-Green alloy bucket seat
    for side in (-1, 1):
        c.rod("Seat vertical guide rail", (side * .185, y_arm + .032, .152), (side * .185, y_arm + .032, .735), .011, "steel", 14)
        c.box("Seat rail foot", (side * .185, y_arm + .055, .156), (.038, .088, .042), "paint", .004)
    c.box("Seat pan", (0.0, -.100, .285), (.392, .340, .056), "paint", .022)
    c.box("Seat cushion", (0.0, -.095, .326), (.336, .282, .048), "leather", .018, smooth=True)
    c.box("Seat back", (0.0, -.262, .505), (.360, .050, .405), "paint", .020, (.11, 0, 0))
    for x_rib in (-.102, 0.0, .102):
        c.box("Seat back stiffener", (x_rib, -.236, .510), (.020, .012, .270), "tubular", .004, (.11, 0, 0))
    c.rod("Seat height lever", (.202, -.115, .305), (.236, -.005, .372), .0065, "steel", 10)
    c.knob_sculpted("Seat height knob", .238, .001, .376, .010, .010, .010, "black")

    # Sutton Q-Type 4-strap canvas webbing harness with central brass quick-release pin
    for side in (-1, 1):
        c.box("Seat bucket side wall", (side * .180, -.095, .350), (.034, .305, .108), "paint", .014)
        # Anchored on the armour, over the top of the seat back, then down to the release pin
        web = [(side * .070, y, z) for y, z in
               ((-.309, .690), (-.306, .716), (-.294, .732), (-.274, .738), (-.254, .734))]
        web += [
            (side * (.072 + .044 * t), -.242 + .240 * t, .722 - .372 * t - .028 * math.sin(math.pi * t))
            for t in (i / 18 for i in range(1, 19))
        ]
        strap = c.skin("Sutton shoulder webbing", [[(x - .019, y, z), (x, y + .003, z + .004), (x + .019, y, z)]
                                                   for x, y, z in web], "webbing", .003)
        for x, y, z in web[::3]:
            for off in (-.013, .013):
                c.rod("Harness stitch", (x + off, y, z + .004), (x + off, y + .007, z - .002), .0007, "leather", 5)
        bx, by, bz = web[-6]
        adj = c.box("Harness adjuster", (bx, by, bz), (.044, .018, .012), "brass", .002)
        join_meshes("Sutton shoulder webbing", [strap, adj], c.group)
    c.disk("Sutton brass release pin", (0.0, -.035, .356), .022, .014, "brass", 20, (0, 0, 1))

    # -----------------------------------------------------------------------
    # Animated control column: painted tube, black collar and a complete cord-bound ring with the
    # firing button at the upper left and the brake lever curving up inside the ring.
    # -----------------------------------------------------------------------
    fork_parts = [
        c.box("Control column floor base", (0.0, .140, .174), (.152, .152, .032), "paint", .005),
        c.box("Column pivot lug L", (-.034, .140, .196), (.020, .054, .056), "steel", .003),
        c.box("Column pivot lug R", (.034, .140, .196), (.020, .054, .056), "steel", .003),
        c.rod("Column pivot bolt", (-.050, .140, .200), (.050, .140, .200), .010, "steel", 14),
    ]
    join_meshes("Control column pivot fork", fork_parts, c.group)

    def ring(a: float, k: float = 1.0) -> tuple[float, float, float]:
        """Point on the grip ring, `a` clockwise from the top as the pilot sees it."""
        return (math.sin(a) * .066 * k, .172, .575 + math.cos(a) * .063 * k)

    col_parts = [
        c.tube("Control column shaft", [
            (0.0, .140, .200), (0.0, .145, .305), (0.0, .164, .420), (0.0, .172, .478),
        ], .0170, "tubular", 4),
        c.rod("Spade grip collar", (0.0, .170, .452), (0.0, .172, .516), .0205, "black", 24),
        c.tube("Spade grip ring", [ring(math.pi + math.tau * i / 40) for i in range(41)], .0105, "cord", 3),
    ]
    for i in range(72):
        a = math.tau * (i + .5) / 72
        if abs(a - math.pi) < .30:
            continue
        x, y, z = ring(a)
        tangent = Vector((math.cos(a) * .066, 0.0, -math.sin(a) * .063)).normalized()
        col_parts.append(c.disk("Grip cord ferrule", (x, y, z), .0112, .0032, "cord", 14, tuple(tangent)))
    bx, by, bz = ring(math.radians(-40))
    col_parts += [
        c.disk("Firing button housing", (bx, by - .010, bz), .0150, .018, "black", 24),
        c.disk("Firing button safe collar", (bx, by - .021, bz), .0150, .007, "bakelite_brown", 24),
        c.disk("Firing button", (bx, by - .027, bz), .0095, .008, "bakelite_brown", 20),
        c.tube("Pneumatic brake lever", [
            (0.0, .164, .510), (.006, .160, .540), (-.004, .158, .572), (-.024, .158, .600),
        ], .0046, "alloy", 3),
        c.knob_sculpted("Pneumatic brake lever tip", -.024, .158, .600, .0062, .0062, .0062, "alloy"),
        c.tube("Column brake pipe", [
            (.012, .154, .512), (.020, .150, .440), (.021, .134, .330), (.020, .126, .210),
        ], .0028, "copper", 3),
        c.tube("Column gun loom", [
            (.018, .160, .505), (.028, .160, .430), (.028, .146, .320), (.024, .134, .205),
        ], .0050, "rubber", 3),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, .140, .200), None))


# ---------------------------------------------------------------------------
# Hurricane Windscreen + Sliding Greenhouse Hood
#
# The hood is flat Perspex panels in a light frame: four parallel bows raked with the
# windscreen's rear arch, one straight rail halfway up each side, and a sill rail. The nodes
# below are the inner glass line of the exterior LOD0 frame (starboard half, Blender metres);
# the port half is mirrored. Sampling the glass by ray instead bends every bar that crosses
# a gap between two panes.
# ---------------------------------------------------------------------------

# Bow section (x, z) with the bow's rake as a Y offset from its sill node.
HOOD_SECTION = (
    (0.2490, 0.7810, 0.000),   # sill
    (0.1725, 0.9900, -0.066),  # side rail
    (0.1465, 1.0625, -0.091),  # roof shoulder
    (0.0000, 1.1145, -0.118),  # crown
)
# (sill-node Y, rake factor) of the front, two intermediate and rear bows.
HOOD_BOWS = ((0.5415, 1.07), (0.2025, 1.0), (-0.0660, 1.0), (-0.3145, 1.03))
# Windscreen side edge, node for node with HOOD_SECTION (x, y, z).
WINDSCREEN_EDGE = (
    (0.1500, 0.7370, 0.8080),
    (0.1475, 0.5670, 0.9950),
    (0.1470, 0.5080, 1.0600),
    (0.0000, 0.4615, 1.1085),
)
# Flat armoured pane outline, bottom corner to crown (starboard half).
ARMOUR_EDGE = (
    (0.1360, 0.7440, 0.8080),
    (0.1410, 0.5130, 1.0560),
    (0.0000, 0.4640, 1.1060),
)


# The Perspex stops this far short of a bow's centreline, inside the pressed flange.
PANEL_REBATE = 0.0155


def bow_nodes(bow: tuple[float, float]) -> list[Vector]:
    y_sill, rake = bow
    return [Vector((x, y_sill + dy * rake, z)) for x, z, dy in HOOD_SECTION]


def arched_half(nodes, roof_steps: int = 14) -> list[Vector]:
    """Half bow from the sill: straight side up to the shoulder node, then one roof curve to the crown."""
    side = [Vector(n) for n in nodes[:-1]]
    crown = Vector(nodes[-1])
    up = (side[-1] - side[-2]).normalized()
    start = side[-1] - up * 0.015
    lead, level = start + up * 0.041, crown + Vector((0.090, 0.0, 0.0))
    pts = side[:-1] + [start]
    for k in range(1, roof_steps + 1):
        t = k / roof_steps
        r = 1.0 - t
        pts.append(start * r ** 3 + lead * (3 * r * r * t) + level * (3 * r * t * t) + crown * t ** 3)
    pts[-1].x = 0.0
    return pts


def full_arch(half: list[Vector]) -> list[Vector]:
    """Mirror a starboard half (sill to crown) into a starboard-to-port arch."""
    return half + [Vector((-p.x, p.y, p.z)) for p in reversed(half[:-1])]


def build_canopy(c: HurricaneShowcaseCockpit, ext: dict) -> None:
    def glass_inward(d: Vector) -> Vector:
        """Inward normal of the hood glass along a starboard-to-port bow segment (panes run along Y)."""
        return Vector((-d.z, 0.0, d.x)).normalized()

    # 1. Glazing: flat armoured windscreen, two fixed quarter panels, sliding hood
    # ----------------------------------------------------------------------------------
    armour_half = arched_half(ARMOUR_EDGE)
    armour = full_arch(armour_half)
    c.pane("ArmourPane", [tuple(p) for p in reversed(armour)])
    pane_n = (armour[-1] - armour[0]).cross(armour[1] - armour[0]).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n

    bows = [full_arch(arched_half(bow_nodes(b))) for b in HOOD_BOWS]
    screen = full_arch(arched_half(WINDSCREEN_EDGE))

    def panel_edge(line: list[Vector], shift_y: float) -> list[tuple[float, float, float]]:
        """Glass edge under a bar: `shift_y` clear of the bar centreline, split at the side rail."""
        out = []
        for i, p in enumerate(line):
            if i in (1, len(line) - 2):
                sill, roof = (line[0], line[2]) if i == 1 else (line[-1], line[-3])
                split = [p.lerp(sill, 0.045), p.lerp(roof, 0.12)]
                out.extend(split if i == 1 else reversed(split))
            else:
                out.append(p)
        return [(p.x, p.y + shift_y, p.z) for p in out]

    c.live.append(join_meshes("HoodPane", [
        c.skin("Greenhouse hood glazing", [panel_edge(a, -PANEL_REBATE), panel_edge(b, PANEL_REBATE)],
               "glass", smooth=True)
        for a, b in zip(bows, bows[1:])
    ], c.group))
    c.live.append(join_meshes("QuarterPanes", [
        c.skin("Windscreen quarter glazing", [panel_edge(screen, 0.0), panel_edge(bows[0], PANEL_REBATE)],
               "glass", smooth=True),
    ], c.group))

    # 2. Frame sections: (across the bar, inboard from the glass)
    # ----------------------------------------------------------------------------------
    def tee(flange: float, web: float, depth: float) -> list[tuple[float, float]]:
        """Pressed flange on the glass with a narrow stiffening web."""
        f, w = flange * 0.5, web * 0.5
        return [
            (-f, 0.0005), (f, 0.0005), (f, 0.0030), (w + 0.0020, 0.0042),
            (w, depth - 0.0015), (w - 0.0015, depth), (-w + 0.0015, depth), (-w, depth - 0.0015),
            (-w - 0.0020, 0.0042), (-f, 0.0030),
        ]

    main_sec = tee(0.038, 0.014, 0.0165)
    # The front arch is a round tube under a flat strip (38 mm flange overlaps PANEL_REBATE even with bow rake).
    arch_sec = [(-0.019, 0.0005), (0.019, 0.0005), (0.019, 0.0030)] + [
        (0.0145 * math.cos(math.pi * k / 10), 0.0040 + 0.0150 * math.sin(math.pi * k / 10)) for k in range(11)
    ] + [(-0.019, 0.0030)]
    mid_sec = tee(0.037, 0.010, 0.0120)
    rail_sec = tee(0.022, 0.008, 0.0100)
    sill_sec = tee(0.030, 0.016, 0.0140)

    shadows = []

    def shadow(name: str, pts, r: float) -> None:
        shadows.append(c.tube(name, [tuple(p) for p in pts], r, "canopy", 2))

    def rivets(pts, step: float, lateral: float) -> None:
        """Flush rivets along both flange edges of a bow's straight side."""
        a, b = pts[0], pts[-1]
        d = (b - a).normalized()
        n = glass_inward(d)
        w = d.cross(n).normalized()
        for k in range(1, int((b - a).length / step)):
            for s in (-1, 1):
                p = a + d * (k * step) + w * (s * lateral) + n * 0.0029
                c.rivet("Canopy bar rivet", tuple(p), tuple(n), .0014, "canopy")

    # 3. Four raked hood bows; the first doubles as the round-tube windscreen arch
    # ----------------------------------------------------------------------------------
    for i, bow in enumerate(bows):
        end = i in (0, len(bows) - 1)
        c.mitred_bar("Hood bow main" if end else "Hood bow", bow, (arch_sec, mid_sec, mid_sec, main_sec)[i],
                     glass_inward, "canopy")
        for straight in (bow[:3], bow[-3:]) if i else ():
            rivets(straight, 0.034, 0.0125 if end else 0.0110)
        shadow("Canopy bow shadow", bow, .005)

    # 4. Straight side rails and sill rails
    # ----------------------------------------------------------------------------------
    side_n = glass_inward((Vector((HOOD_SECTION[1][0], 0.0, HOOD_SECTION[1][1]))
                           - Vector((HOOD_SECTION[0][0], 0.0, HOOD_SECTION[0][1]))).normalized())
    for s in (1, -1):
        def m(p, s=s) -> Vector:
            return Vector((s * p[0], p[1], p[2]))

        n_hood = Vector((s * side_n.x, side_n.y, side_n.z))
        front = [m(p) for p in bow_nodes(HOOD_BOWS[0])]
        rear = [m(p) for p in bow_nodes(HOOD_BOWS[-1])]
        edge = [m(p) for p in WINDSCREEN_EDGE]
        # Quarter-panel plane: sill corner, rail and windscreen foot.
        n_quarter = (edge[0] - front[0]).cross(front[1] - front[0]).normalized()
        if n_quarter.x * s > 0:
            n_quarter = -n_quarter

        c.mitred_bar("Hood side rail", [front[1], rear[1]], rail_sec, lambda _d, n=n_hood: n, "canopy")
        shadow("Hood rail shadow", [front[1], rear[1]], .0045)
        c.mitred_bar("Quarter panel rail", [front[1], edge[1]], rail_sec, lambda _d, n=n_quarter: n, "canopy")
        shadow("Hood rail shadow", [front[1], edge[1]], .0045)

        c.mitred_bar("Sliding rail web", [front[0], rear[0]], sill_sec, lambda _d, n=n_hood: n, "canopy")
        c.mitred_bar("Windscreen quarter sill", [front[0], edge[0]], sill_sec, lambda _d, n=n_quarter: n, "canopy")

    # 5. Windscreen: one continuous frame around the armoured glass
    # ----------------------------------------------------------------------------------
    loop = armour
    centre = sum(loop, Vector()) / len(loop)
    screen_sec = [
        (-0.0120, 0.0005), (0.0120, 0.0005), (0.0120, 0.0160), (0.0100, 0.0180),
        (-0.0060, 0.0180), (-0.0080, 0.0160), (-0.0080, 0.0060), (-0.0120, 0.0045),
    ]
    c.mitred_bar("Windscreen frame", loop, screen_sec, lambda _d: pane_n, "canopy", closed=True, outward_from=centre)
    # Upper crown header tie bolting the top of Windscreen frame directly into Hood bow main crown
    c.strip("Windscreen crown tie", (0.0, 0.456, 1.104), (0.0, 0.416, 1.108), 0.036, 0.014, "canopy")
    shadow("Windscreen shadow", loop, .006)
    for p, q in ((loop[0], loop[1]), (loop[-1], loop[-2]), (loop[0], loop[-1])):
        along = (q - p).normalized()
        out = p.lerp(q, 0.5) - centre
        out = (out - along * out.dot(along)).normalized()
        for k in range(5):
            pos = p.lerp(q, (k + 0.5) / 5) + out * 0.0030 + pane_n * 0.0180
            c.disk("Windscreen frame screw", tuple(pos), .0030, .0024, "zinc", 10, tuple(pane_n))

    c.live.append(join_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Stepped RAF Blind-Flying 6-Pack, Merlin XX Gauges, P.8 Compass & G.M.2 Sight
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: HurricaneShowcaseCockpit) -> None:
    tilt_x = math.atan(PANEL_TILT_SLOPE)

    # 1. Main Instrument Panel Carrier + Crinkle Panel Face (`HurricaneCockpitPanelFace`!)
    car = c.plate("Instrument panel carrier", PANEL_XZ, PANEL_Y, .022, "panel", .004)
    car.data.transform(Matrix.Translation((0.0, -(PANEL_Y + 0.011), -0.620)))
    car.rotation_euler = (-tilt_x, 0.0, 0.0)
    car.location = (0.0, PANEL_Y + 0.011, 0.620)
    face_verts = [(x, _panel_y(z) - 0.002, z) for x, z in PANEL_XZ]
    c.mesh("Instrument panel face", face_verts, [tuple(range(len(PANEL_XZ)))], "panel_face")

    # Padded matte black rubber anti-glare rolled brow over panel arch
    brow = [(x, _panel_y(z) - .010, z + .004) for x, z in PANEL_XZ[2:]]
    c.tube("Padded rolled brow", brow, .0105, "rubber", 4)

    # Under-panel tubular cross-bar & saddles
    y_bar = _panel_y(.456) - .022
    c.rod("Under-panel cross tube", (-.332, y_bar, .456), (.332, y_bar, .456), .010, "tubular", 16)
    for sx in (-.318, -.140, .140, .318):
        c.box("Cross tube saddle", (sx, _panel_y(.456) - .008, .456), (.020, .028, .024), "paint", .003)

    # 2. Raised Shock-Mounted RAF Standard 6-Pack Blind-Flying Panel (Spec 0139 / NASM LF686: z = 0.492..0.684)
    blind_xz = [
        (-.142, .492), (.142, .492), (.142, .664), (.122, .684),
        (-.122, .684), (-.142, .664),
    ]
    bplate = c.plate("Shock-mounted blind-flying panel", blind_xz, PANEL_Y - .018, .018, "blind", .005)
    bplate.data.transform(Matrix.Translation((0.0, -(PANEL_Y - 0.009), -0.620)))
    bplate.rotation_euler = (-tilt_x, 0.0, 0.0)
    bplate.location = (0.0, PANEL_Y - 0.009, 0.620)
    for x, z in ((-.130, .504), (.130, .504), (.114, .672), (-.114, .672)):
        ym = _panel_y(z) - .018
        c.disk("Resilient mounting washer", (x, ym - .003, z), .0070, .006, "rubber", 16)
        c.screw((x, ym - .008, z), .0028)

    # 3. Full RAF Hurricane Mk IIb / Merlin XX Instrument Suite (Spec 0139 / NASM LF686 stations!)
    gauges = (
        # Standard Centered RAF Blind-Flying 6-Pack (behind spade grip, z = 0.540 / 0.630)
        ("Airspeed", -.092, .630, .036, "needle", "black"),
        ("Horizon", 0.000, .632, .038, "horizon", "black"),
        ("Climb", .092, .630, .036, "needle", "black"),
        ("Altitude", -.092, .540, .036, "needle", "black"),
        ("Direction", 0.000, .540, .037, "card", "black"),
        ("Turn", .092, .540, .036, "needle", "black"),
        # Port sub-panel: twin oxygen regulator, clock, brake air
        ("OxygenAlt", -.268, .638, .023, None, "black"),
        ("OxygenSupply", -.214, .638, .023, None, "black"),
        ("Clock", -.228, .568, .026, None, "black"),
        ("AirPressure", -.296, .570, .022, None, "black"),
        # Starboard: RPM high in upper wing under crash arch (LF686); Boost, Fuel, Oil & Coolant below
        ("Rpm", .155, .758, .028, "needle", "black"),
        ("Boost", .208, .640, .028, "needle", "black"),
        ("Fuel", .278, .568, .028, "needle", "black"),
        ("OilPressure", .198, .570, .024, None, "black"),
        ("OilTemp", .198, .502, .025, "needle", "black"),
        ("Coolant", .268, .502, .025, "needle", "black"),
    )
    for name, x, z, r, action, bmat in gauges:
        in_blind = (-.142 < x < .142 and .492 <= z <= .684)
        gy = _panel_y(z) - (.021 if in_blind else .003)
        c.instrument(name, x, gy, z, r, action, bezel_mat=bmat)

    # Altimeter 1000-ft sub-dial & live thousands needle
    y_alt = _panel_y(.540) - .021
    c.face("Altimeter thousands inset", (-.092, y_alt - .010, .526), .012, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.092, y_alt - .013, .526), .012, .0009)

    # Live SlipBall seated in Turn & Bank curved raceway
    c.live.append(c.disk("SlipBall", (.092, y_alt - .012, .524), .0036, .005, "ink", 18))

    # 4. Circular Hawker Undercarriage Indicator Dial (port upper wing under crash arch, LF686) + live Gear lamps
    ux, uz = -.155, .758
    uy = _panel_y(uz) - .003
    c.instrument("Undercarriage", ux, uy, uz, .024, None, bezel_mat="black")
    for lx, lz, name, mat_k in (
        (ux - .010, uz - .007, "GearDownLeft", "green"),
        (ux, uz + .009, "GearUp", "red"),
        (ux + .010, uz - .007, "GearDownRight", "green"),
    ):
        c.live.append(c.disk(name, (lx, uy - .008, lz), .0040, .004, mat_k, 16))
        c.disk("Gear lamp rim", (lx, uy - .006, lz), .0054, .003, "steel", 14)

    # 5. Vertical Linear Flap Indicator Strip (`-0.165, 0.568`) with live linear `NeedleFlap`
    fx, fz = -.165, .568
    fy = _panel_y(fz) - .003
    c.box("Flap strip housing", (fx, fy - .002, fz), (.024, .014, .068), "black", .002)
    c.placard_front("Flap", fx, fy - .009, fz, .020, .064)
    c.covers.append(c.flat_mesh(
        "Flap strip glass",
        [(fx - .010, fy - .015, fz - .032), (fx + .010, fy - .015, fz - .032),
         (fx + .010, fy - .015, fz + .032), (fx - .010, fy - .015, fz + .032)],
        [(0, 1, 2, 3)], "glass",
    ))
    c.live.append(c.box("NeedleFlap", (fx - .003, fy - .012, fz + .020), (.014, .003, .0030), "ink", .0006))

    # 6. Hurricane Mk IIb Z3152 Data & Merlin XX Boost Limits Plates (upper center & port)
    c.placard_front("Limits", .000, _panel_y(.735) - .004, .735, .088, .021)
    c.placard_front("Oxygen", -.241, _panel_y(.676) - .004, .676, .054, .019)

    # 7. Starter and booster-coil buttons, magneto switches and the switch row along the lower port edge (LF686)
    c.placard_front("Ignition", -.235, _panel_y(.520) - .004, .520, .078, .020)
    y_sw = _panel_y(.486) - .003
    for bx in (-.288, -.264):
        c.disk("Starter button rim", (bx, y_sw - .002, .486), .0095, .014, "black", 20)
        c.disk("Starter button cap", (bx, y_sw - .010, .486), .0064, .006, "bakelite_brown", 18)
    for bx in (-.238, -.220):
        c.disk("Magneto switch boss", (bx, y_sw - .001, .486), .0060, .010, "steel", 14)
        c.rod("Magneto toggle", (bx, y_sw - .005, .486), (bx, y_sw - .019, .492), .0025, "alloy", 10)
    c.box("Port switch box", (-.176, y_sw - .002, .486), (.054, .022, .030), "black", .003)
    for k in range(4):
        bx = -.194 + k * .012
        c.disk("Switch bezel nut", (bx, y_sw - .014, .486), .0044, .004, "steel", 12)
        c.rod("Switch toggle", (bx, y_sw - .015, .486), (bx, y_sw - .027, .492), .0020, "alloy", 10)

    # 8. Slung Horizontal Face-Up RAF P.8 Magnetic Compass on Center Cradle below Panel (LF686)
    p8_tilt = -math.radians(72.0)
    p8_ctr = Vector((0.0, .348, .422))
    p8_n = Vector((0.0, -math.cos(math.radians(72.0)), math.sin(math.radians(72.0)))).normalized()
    p8_up = Vector((0.0, math.sin(math.radians(72.0)), math.cos(math.radians(72.0)))).normalized()
    # Solid pedestal from center floor keel tube up to P.8 housing + twin struts to under-panel crossbar
    c.rod("Compass pedestal post", (0.0, .335, .155), tuple(p8_ctr - p8_n * .026), .015, "tubular", 14)
    c.disk("Compass cradle ring", tuple(p8_ctr - p8_n * .026), .056, .018, "paint", 32, tuple(p8_n))
    for side in (-1, 1):
        c.rod("Compass cradle strut", tuple(p8_ctr - p8_n * .022 + Vector((side * .048, .014, 0.0))),
              (side * .046, y_bar, .456), .0052, "steel", 10)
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

    # Reflector Sight Mk II: black ribbed barrel, brown crash pad facing the pilot and a rectangular glass
    # as wide as the pad, held at its lower corners by two slim arms.
    sy, sz = 0.366, 0.920
    c.disk("GM2 arch clamp collar", (0.0, .408, .838), .0165, .042, "black", 20, (1, 0, 0))
    c.box("GM2 mounting block", (0.0, .396, .838), (.036, .034, .030), "black", .004)
    c.disk("GM2 barrel", (0.0, sy, .838), .0300, .050, "black", 36, (0, 0, 1))
    c.disk("GM2 barrel shoulder", (0.0, sy, .857), .0370, .016, "black", 36, (0, 0, 1))
    for z_r in (.820, .831):
        c.disk("GM2 range drum", (0.0, sy, z_r), .0335, .0085, "black", 36, (0, 0, 1))
        c.disk("GM2 range scale", (0.0, sy, z_r + .0052), .0322, .0014, "steel", 36, (0, 0, 1))
        for k in range(20):
            a = math.tau * k / 20
            tx, ty = .0335 * math.cos(a), sy + .0335 * math.sin(a)
            c.rod("GM2 drum ferrule", (tx, ty, z_r - .0040), (tx, ty, z_r + .0040), .0018, "black", 6)
    for side in (-1, 1):
        c.disk("GM2 barrel clamp screw", (side * .038, sy - .012, .857), .0062, .012, "steel", 14, (1, 0, 0))
    c.box("GM2 head casting", (0.0, sy, .873), (.094, .062, .018), "black", .004)
    c.disk("GM2 collimator rim", (0.0, sy, .883), .026, .006, "black", 32, (0, 0, 1))
    c.disk("GM2 projector lens", (0.0, sy, .885), .021, .004, "refl_edge", 28, (0, 0, 1))
    c.box("GM2 forehead crash pad", (0.0, sy - .040, .871), (.094, .022, .024), "leather", .006, smooth=True)
    c.tube("GM2 sight power lead", [
        (.026, sy + .010, .826), (.042, sy + .028, .818), (.052, sy + .060, .804),
    ], .0028, "rubber", 2)

    # Raked ReflectorPane centred on the eye's boresight; its UV carries the collimated reticle.
    rw = 0.046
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
        px = side * (rw + 0.0018)
        c.slab("GM2 reflector arm", [Vector((px - .0017, y, z)) for y, z in (
            (.338, .868), (.392, .868), (.386, .906), (.380, .928), (.370, .932), (.331, .892))],
               Vector((.0034, 0.0, 0.0)), "black")
        c.disk("GM2 clamp screw", (px + side * .0022, .360, .906), .0042, .0030, "steel", 12, (1, 0, 0))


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

    # 1. Hydraulic selector: one black gate plate facing the pilot, WHEELS slot inboard and FLAPS outboard,
    #    UP at the top. The levers point out of the plate, so GearLever/FlapLever pitch moves them up and down.
    gate = Vector((.236, .300, .452))
    tilt = math.radians(38.0)
    out_n = Vector((0.0, -math.cos(tilt), math.sin(tilt)))
    up_n = Vector((0.0, math.sin(tilt), math.cos(tilt)))

    def on_gate(x: float, up: float, off: float) -> tuple[float, float, float]:
        return tuple(gate + Vector((x, 0.0, 0.0)) + up_n * up + out_n * off)

    rot = (-tilt, 0, 0)
    hyd_parts = [
        c.box("Hydraulic gate plate", tuple(gate), (.096, .005, .136), "black", .0015, rot),
        c.box("Hydraulic valve body", on_gate(.004, .010, -.024), (.070, .044, .090), "paint", .006, rot),
        c.rod("Hydraulic gate mount", on_gate(.010, .010, -.024), (wall_anchor_x(1, .330, .465), .330, .465),
              .0095, "tubular", 12),
    ]
    for x_s in (-.022, .022):
        hyd_parts.append(c.box("Hydraulic gate slot rim", on_gate(x_s, .016, .0026), (.017, .0012, .088), "steel", .0004, rot))
        hyd_parts.append(c.box("Hydraulic gate slot", on_gate(x_s, .016, .0030), (.013, .0014, .084), "rubber", .0004, rot))
    join_meshes("Hydraulic gate selector", hyd_parts, c.group)
    cx, cy, cz = on_gate(0.0, -.048, .0066)
    c.placard_front("Hydraulic", cx, cy, cz, .084, .026, tilt_deg=-math.degrees(tilt))
    for x_s, lmat, anim in ((-.022, "red", "GearLever"), (.022, "alloy", "FlapLever")):
        arm = [
            c.strip("Hydraulic selector arm", on_gate(x_s, .016, -.030), on_gate(x_s, .016, .034), .007, .006, "alloy"),
            c.knob_sculpted("Hydraulic selector knob", *on_gate(x_s, .016, .040), .0085, .0085, .0085, lmat),
        ]
        c.animated_specs.append((anim, arm, on_gate(x_s, .016, -.030), None))
    for j in range(3):
        x0, y0, z0 = on_gate(.020, -.010 + j * .014, -.040)
        c.tube("Hydraulic selector pipe", [
            (x0, y0, z0), (.292, .440, .428 + j * .012), (.300, .692, .428 + j * .012),
        ], .0038, "copper", 2)

    # 2. Starboard Emergency Hydraulic Hand Wobble Pump (aft of H-gate, y = -0.04)
    c.rod("Emergency handpump barrel", (.348, -.160, .240), (.322, -.035, .410), .014, "steel", 16)
    c.rod("Emergency handpump rod", (.322, -.035, .410), (.300, .012, .512), .008, "alloy", 12)
    c.rod("Handpump T-grip", (.276, .012, .514), (.322, .012, .514), .011, "black", 16)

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

    # 5. Red cranked release lever of the starboard knock-out panel, high on the wall under the sill
    ry, rz = .085, .716
    rx = wall_anchor_x(1, ry, rz)
    esc_parts = [
        c.box("Escape release bracket", (rx + .004, ry, rz), (.032, .050, .022), "paint", .003),
        c.disk("Escape release pivot", (rx - .020, ry, rz), .011, .012, "red", 20, (1, 0, 0)),
        c.strip("Escape release crank", (rx - .024, ry + .030, rz + .004), (rx - .026, ry - .034, rz - .006), .012, .014, "red"),
        c.strip("Escape release handle", (rx - .026, ry - .030, rz + .001), (rx - .040, ry - .040, rz - .092), .012, .012, "red"),
        c.knob_sculpted("Escape release toe", rx - .040, ry - .042, rz - .094, .008, .010, .008, "red"),
    ]
    join_meshes("Emergency escape release", esc_parts, c.group)

    # Port sliding hood latch handle & UV cockpit flood lamps on upper longeron
    hl_parts = [
        c.box("Hood latch gearbox", (-.284, -.045, .732), (.026, .098, .024), "frame", .004),
        c.rod("Hood latch wall mount", (-.284, -.045, .732), (wall_anchor_x(-1, -.045, .732), -.045, .732), .007, "tubular", 8),
        c.strip("Sliding hood handle", (-.272, -.045, .736), (-.246, -.102, .748), .011, .011, "steel"),
        c.knob_sculpted("Sliding hood grip", -.242, -.106, .750, .0095, .011, .0095, "black"),
    ]
    join_meshes("Sliding hood latch assembly", hl_parts, c.group)

    for side in (-1, 1):
        c.box("Cockpit UV clamp", (side * .258, .355, .742), (.024, .030, .024), "frame", .002)
        c.disk("Cockpit UV lamp body", (side * .244, .348, .736), .011, .022, "black", 14, (-side * .6, .6, -.5))

    # Corrugated oxygen hose from the regulator on the port panel, down beside the seat
    c.tube("Oxygen corrugated hose", [
        (-.268, .440, .520), (-.262, .300, .340), (-.258, .080, .270), (-.244, -.140, .350),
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
    c.live.append(c.slab("CabinShadowHeadPlate", fairing_outline(.012), Vector((0.0, -.008, 0.0)), "frame"))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    (_, y0, z0), (_, y1, z1) = ARMOUR_EDGE[0], ARMOUR_EDGE[1]
    print(f"[hurricane-mk2b-cockpit] ArmourPane rake {math.degrees(math.atan2(y0 - y1, z1 - z0)):.2f} deg from vertical")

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
