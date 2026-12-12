"""Build the showcase Republic P-47D-25-RE Thunderbolt bubble-top cockpit GLB; see spec 0016.

Refitted directly to `p47d-25_lod0.glb` exterior BVHs (`Canopy`, `FuselageFront`,
`FuselageCenter`, `FuselageRear`) so the bubble canopy glazing, flat armoured
windscreen, forward glare-shield coaming, deep curved fuselage sidewalls with
longerons, corrugated metal floor, aft sloping armour bulkhead, and aft radio
turtledeck seal watertight with zero exterior skin penetration and zero gaps
leaking to the sky or ground, while keeping every live node required by
`FighterCockpit.cs` (`Fit.Thunderbolt`) intact.

100% original procedural geometry, seamless 512x512 USAAF PBR surface maps
(Dull Dark Green ANA 611, Interior Green FS 34151, matte black crinkle enamel,
corrugated aluminum floor, olive canvas seat cushions, ribbed rubber) + vertex
`ContactAO`, and a 2048x2048 USAAF R-2800-59 instrument & placard atlas
(Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
        --python-exit-code 1 --python tools/blender/build_p47d_cockpit.py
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
        decal_material,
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
    from gunsight_geometry import PAD_STENCIL_ASPECT, DCushion, corner_ear  # noqa: E402


# ---------------------------------------------------------------------------
# 2048x2048 USAAF Republic P-47D-25-RE (R-2800-59, AN 01-65BC-2) Dial & Placard Atlas
# Calibrated 1:1 to FighterCockpit.cs Fit.Thunderbolt instrument sweeps.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "p47d-25"
ART_PX = 512

# (title, unit, marks, angles_cw_from_12, minor_divisions)
# Exactly 24 dials + 12 placards = 36 slots (6x6 grid).
P47_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.Thunderbolt: Linear(mph, 0, 600, -144, 144)
    "Airspeed": (
        "AIR SPEED", "M.P.H.",
        (0, 100, 200, 300, 400, 500, 600),
        (-144, -96, -48, 0, 48, 96, 144),
        5,
    ),
    "Altitude": ("ALTITUDE", "100 FEET", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "1000 FT", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Horizon": ("", "", (), (), 1),
    # FighterCockpit.cs Fit.Thunderbolt: Interpolate(fpm, UsClimbMarks, ClimbAngles)
    "Climb": (
        "RATE OF CLIMB", "1000 FT / MIN",
        ("6", "4", "2", "1", "0", "1", "2", "4", "6"),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    "Turn": ("TURN & BANK", "L              R", (), (), 1),
    "Direction": ("", "", (), (), 1),
    "Compass": (
        "", "",
        ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"),
        tuple(range(0, 360, 30)),
        3,
    ),
    # FighterCockpit.cs Fit.Thunderbolt: Linear(loadG, -5, 12, -135, 135)
    "Load": (
        "ACCELEROMETER", "G  LOAD",
        ("-4", "-2", "0", "2", "4", "6", "8", "10", "12"),
        tuple(-135.0 + 270.0 * (v + 5.0) / 17.0 for v in (-4, -2, 0, 2, 4, 6, 8, 10, 12)),
        2,
    ),
    # FighterCockpit.cs Fit.Thunderbolt: Linear(rpm, 0, 4500, -135, 135)
    "Rpm": (
        "TACHOMETER", "R.P.M. x100",
        (0, 5, 10, 15, 20, 25, 30, 35, 40, 45),
        tuple(-135.0 + 270.0 * v / 45.0 for v in range(0, 46, 5)),
        5,
    ),
    # FighterCockpit.cs Fit.Thunderbolt: Linear(inHg, 10, 80, -135, 135)
    "Boost": (
        "MANIFOLD PRESS", "IN. HG",
        (10, 20, 30, 40, 50, 60, 70, 80),
        tuple(-135.0 + 270.0 * (v - 10.0) / 70.0 for v in range(10, 81, 10)),
        5,
    ),
    # FighterCockpit.cs Fit.Thunderbolt: Linear(oilC, 0, 120, -135, 135)
    "OilTemp": (
        "OIL TEMP", "°C",
        (0, 20, 40, 60, 80, 100, 120),
        tuple(range(-135, 136, 45)),
        4,
    ),
    # FighterCockpit.cs Fit.Thunderbolt: Linear(fuelFrac, 0, 1, -135, 135)
    "Fuel": (
        "FUEL QUANTITY", "U.S. GAL",
        (0, 50, 100, 150, 200, 270),
        tuple(-135.0 + 270.0 * v / 270.0 for v in (0, 50, 100, 150, 200, 270)),
        5,
    ),
    # Signature R-2800-59 / P-47D-25 auxiliary dials (with authentic static needles)
    "HeadTemp": (
        "CYL HEAD TEMP", "°C x100",
        (0, 1, 2, 3, 3.5),
        tuple(-135.0 + 270.0 * v / 3.5 for v in (0, 1, 2, 3, 3.5)),
        5,
    ),
    "Turbo": (
        "TURBO SUPERCH", "RPM x1000",
        (0, 4, 8, 12, 16, 20, 24, 26),
        tuple(-135.0 + 270.0 * v / 26.0 for v in (0, 4, 8, 12, 16, 20, 24, 26)),
        4,
    ),
    "OilPress": (
        "OIL PRESS", "P.S.I.",
        (0, 25, 50, 75, 100, 125),
        tuple(-135.0 + 270.0 * v / 125.0 for v in (0, 25, 50, 75, 100, 125)),
        5,
    ),
    "FuelPress": (
        "FUEL PRESS", "P.S.I.",
        (0, 5, 10, 15, 20, 25),
        tuple(-135.0 + 270.0 * v / 25.0 for v in (0, 5, 10, 15, 20, 25)),
        5,
    ),
    "Hydraulic": (
        "HYDRAULIC", "P.S.I. x100",
        (0, 4, 8, 12, 16, 20),
        tuple(-135.0 + 270.0 * v / 20.0 for v in (0, 4, 8, 12, 16, 20)),
        4,
    ),
    "Suction": (
        "SUCTION", "IN. HG",
        (0, 2, 4, 6, 8, 10),
        (-135, -81, -27, 27, 81, 135),
        2,
    ),
    "Carb": (
        "CARB AIR", "°C",
        (-40, -20, 0, 20, 40, 60, 80),
        tuple(-135.0 + 270.0 * (v + 40.0) / 120.0 for v in (-40, -20, 0, 20, 40, 60, 80)),
        2,
    ),
    "WaterInj": (
        "WATER INJ", "P.S.I.",
        (0, 10, 20, 30, 40),
        (-135, -67.5, 0, 67.5, 135),
        5,
    ),
    "Clock": ("ELAPSED TIME", "8 DAYS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "Amps": (
        "D.C. AMPS", "24 VOLTS",
        (0, 25, 50, 75, 100),
        (-135, -67.5, 0, 67.5, 135),
        5,
    ),
    "Oxygen": (
        "OXYGEN", "P.S.I. x100",
        (0, 1, 2, 3, 4, 5),
        (-135, -81, -27, 27, 81, 135),
        5,
    ),
}

P47_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(96, 146, (198, 46, 36))],  # Vne ~500 MPH IAS
    "Load": [(71, 135, (198, 46, 36)), (-135, -103, (198, 46, 36))],
    "Rpm": [(9, 27, (56, 148, 64)), (27, 39, (214, 166, 42)), (39, 135, (198, 46, 36))],  # 2400..2700..2900+
    "Boost": [(-50, 27, (56, 148, 64)), (27, 73, (214, 166, 42)), (73, 135, (198, 46, 36))],  # 32..52..64+ inHg
    "OilTemp": [(-45, 56, (56, 148, 64)), (56, 90, (214, 166, 42)), (90, 135, (198, 46, 36))],
    "Fuel": [(-135, -100, (198, 46, 36))],
    "HeadTemp": [(-19, 43, (56, 148, 64)), (43, 66, (214, 166, 42)), (66, 135, (198, 46, 36))],
    "Turbo": [(31, 73, (56, 148, 64)), (73, 98, (214, 166, 42)), (98, 135, (198, 46, 36))],  # 22,500 RPM redline
    "OilPress": [(-135, -81, (198, 46, 36)), (16, 70, (56, 148, 64))],
    "FuelPress": [(27, 81, (56, 148, 64))],
    "Hydraulic": [(-27, 27, (56, 148, 64))],
    "Suction": [(-35, -15, (56, 148, 64))],
    "WaterInj": [(0, 68, (56, 148, 64))],
    "Oxygen": [(-135, -100, (198, 46, 36)), (-45, 135, (58, 138, 186))],
}

P47_LUMINOUS = {
    "Airspeed", "Altitude", "AltitudeThousands", "Horizon", "Climb", "Turn",
    "Direction", "Compass", "Load", "Rpm", "Boost", "Turbo", "Clock",
}

P47_AN_CODES: dict[str, str] = {
    "Airspeed": "AN 5736-1",
    "Altitude": "AN 5760-4B",
    "Climb": "AN 5825-1",
    "Turn": "AN 5820-1",
    "Load": "AN 5745-1",
    "Rpm": "AN 5530-2",
    "Boost": "AN 5770-2",
    "OilTemp": "AN 5795-6",
    "Fuel": "AN 5772-4",
    "HeadTemp": "AN 5546-1",
    "Turbo": "AN 5531-1",
    "OilPress": "AN 5771-2",
    "FuelPress": "AN 5771-1",
    "Hydraulic": "AN 5771-4",
    "Suction": "AN 5771-3",
    "WaterInj": "AN 5771-6",
    "Oxygen": "AN 6021-1A",
}

P47_STATIC_POINTERS: dict[str, float] = {
    "HeadTemp": 18.0,     # ~200 C cruise
    "Turbo": 22.0,        # ~15,000 RPM cruise
    "OilPress": 38.0,     # ~80 PSI
    "FuelPress": 48.0,    # ~17 PSI
    "Hydraulic": 0.0,     # 1000 PSI
    "Suction": -24.0,     # 4.1 in Hg
    "Carb": -12.0,        # +15 C
    "WaterInj": 28.0,     # 24 PSI armed
    "Amps": -52.0,        # ~31 A charge
    "Oxygen": 62.0,       # ~365 PSI
}

# Crisp USAAF etched data & control placards: (line1, line2, aspect_w_over_h, style)
P47_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "K14Switch": ("FIXED · FIXED & GYRO · GYRO", "DIM     ·     BRIGHT", 3.4, "dark"),
    "Gear": ("LANDING GEAR", "DN   ·   UP   ·   DN", 4.4, "dark"),
    "Power": ("THROTTLE · TURBO · PROP · MIX", "INTERLOCK   ·   FRICTION", 3.6, "dark"),
    "Trim": ("TRIM TABS", "ELEV  ·  RUDDER  ·  AIL", 3.4, "dark"),
    "FlapGear": ("GEAR   &   WING FLAPS", "UP  ·  NEUT  ·  DOWN", 3.4, "dark"),
    "Armament": ("8×.50 CAL  ·  DIVE FLAPS", "GUNS  ·  CAM  ·  BOMBS", 3.77, "dark"),
    "Ignition": ("MAGNETO SWITCH", "OFF  ·  R  ·  L  ·  BOTH", 3.4, "dark"),
    "FuelSelector": ("FUEL SELECTOR", "MAIN · AUX · EXT · OFF", 3.4, "yellow"),
    "Electrical": ("SWITCHES & BREAKERS", "BAT · GEN · PITOT · LIGHTS", 3.92, "dark"),
    "Radio": ("SCR-522-A  V.H.F.", "A    B    C    D    OFF", 3.2, "dark"),
    "OxygenReg": ("TYPE A-12 OXYGEN", "AUTO-MIX  ·  100% EMERG", 3.0, "blue"),
    "Limits": ("P-47D-25-RE  R-2800-59", "MAX DIVING  500  M.P.H.", 4.4, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(P47_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(P47_PLACARDS, len(ATLAS_SLOTS))})
ATLAS_SLOTS["K14Arc"] = len(ATLAS_SLOTS)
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


def generate_p47d_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase USAAF P-47D-25 (R-2800-59) dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (19, 21, 19))
    fonts = {s: _load_pil_font(s) for s in (14, 15, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 40)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL - 4, ATLAS_CELL - 4), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL + 2, (slot // ATLAS_COLS) * ATLAS_CELL + 2),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(P47_DIALS.items()):
        rng = random.Random(idx * 149 + 4725)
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
        # Authentic USAAF fluorescent off-white / pale green-tinted markings
        if name in P47_LUMINOUS:
            ink = (234, 240, 204)
            muted = (168, 174, 146)
        else:
            ink = (228, 226, 210)
            muted = (158, 160, 146)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(48, 52, 48), width=2)

        for a0, a1, col in P47_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            fsize = 34 if len(marks) <= 7 else (28 if len(marks) <= 10 else 24)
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
            for sx, sy in ((c - 26, c + 52), (c + 26, c + 52)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(44, 48, 44), outline=(80, 84, 78), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 16), width=2)

        if label:
            f_lbl = fonts[20 if len(label) > 13 else (24 if len(label) > 10 else 28)]
            draw.text((c, 186 if name != "Oxygen" else 198), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326 if name != "Turn" else 224), unit,
                      font=fonts[18 if len(unit) > 11 else 22], fill=muted, anchor="mm")
        if name in P47_AN_CODES:
            draw.text((c, 412 if name != "Airspeed" else 226), P47_AN_CODES[name],
                      font=fonts[15], fill=(122, 126, 114), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 194
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 11, 70), (c + 11, 70)], fill=ink)

        elif name == "Turn":
            # USAAF AN 5820-1 Turn & Bank curved inclinometer glass tube + upper doghouse marks
            draw.arc((104, 214, 408, 360), 34, 146, fill=(48, 52, 48), width=32)
            draw.arc((112, 222, 400, 352), 36, 144, fill=(144, 150, 138), width=20)
            for xx in (232, 280):
                draw.line((xx, 328, xx, 362), fill=(22, 24, 22), width=6)
            for tx in (c - 68, c, c + 68):
                draw.rectangle((tx - 7, 72, tx + 7, 104), fill=ink)

        elif name == "Direction":
            draw.rounded_rectangle((96, 148, 416, 334), radius=18, fill=(28, 32, 30), outline=muted, width=5)
            draw.line((c, 158, c, 196), fill=ink, width=6)

        elif name == "Compass":
            draw.ellipse((c - 124, c - 124, c + 124, c + 124), outline=(72, 78, 70), width=3)
            for off in (-18, 18):
                draw.line((c + off, c - 120, c + off, c + 120), fill=(166, 174, 142), width=4)
            draw.line((c - 58, c, c + 58, c), fill=(116, 122, 108), width=3)
            draw.polygon([(c, c - 126), (c - 10, c - 106), (c + 10, c - 106)], fill=ink)

        elif name == "Altitude":
            # Kollsman barometric pressure window (29.92 in Hg)
            draw.rounded_rectangle((c + 56, c - 24, c + 148, c + 24), radius=7,
                                   fill=(22, 26, 24), outline=muted, width=3)
            draw.text((c + 102, c), "29.92", font=fonts[20], fill=ink, anchor="mm")

        elif name == "Oxygen":
            # USAAF A-12 flow indicator blinker shutter
            draw.rounded_rectangle((202, 108, 310, 156), radius=8, fill=(18, 22, 20), outline=muted, width=2)
            draw.ellipse((236, 116, 276, 148), fill=(196, 210, 182))

        if name in P47_STATIC_POINTERS:
            pa = P47_STATIC_POINTERS[name]
            px1, py1 = dial_pt(pa, 174)
            px0, py0 = dial_pt(pa + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(32, 36, 32), outline=ink, width=3)
        elif name == "Clock":
            for ang, r_l, w_l in ((306.0, 118, 10), (72.0, 168, 7), (18.0, 192, 3)):
                draw.line((c, c, *dial_pt(ang, r_l)), fill=ink, width=w_l)
            draw.ellipse((c - 13, c - 13, c + 13, c + 13), fill=(32, 36, 32), outline=ink, width=3)
            draw.ellipse((c - 46, c + 44, c + 46, c + 136), outline=muted, width=3)
            draw.line((c, c + 90, c + 18, c + 66), fill=ink, width=4)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    # Render USAAF etched aluminum & anodized placards in true aspect ratio (1:1 crisp, un-stretched)
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in P47_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (24, 26, 24),
            "red": (122, 26, 20),
            "yellow": (158, 120, 26),
            "blue": (30, 64, 92),
        }
        fg_map = {
            "dark": ((238, 236, 214), (184, 186, 170), (146, 150, 138)),
            "red": ((246, 240, 228), (226, 206, 194), (218, 198, 186)),
            "yellow": ((18, 18, 16), (38, 34, 22), (54, 48, 28)),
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

    # K-14A Semi-Circular Wingspan / Range Scale Arc (120..30 white-on-black)
    arc_tile = Image.new("RGB", (ART_PX, ART_PX), (22, 24, 24))
    ad = ImageDraw.Draw(arc_tile)
    ad.ellipse((14, 14, ART_PX - 14, ART_PX - 14), fill=(26, 28, 28), outline=(72, 76, 74), width=3)
    ad.arc((38, 38, ART_PX - 38, ART_PX - 38), 198, 342, fill=(226, 224, 210), width=4)
    span_marks = ((120, -68), (100, -48), (80, -28), (70, -14), (60, 0), (50, 16), (40, 34), (30, 56))
    for val, ang in span_marks:
        p0 = dial_pt(ang, 218)
        p1 = dial_pt(ang, 194)
        ad.line((p0, p1), fill=(236, 234, 218), width=5)
        ad.text(dial_pt(ang, 166), str(val), font=_load_pil_font(22), fill=(236, 234, 218), anchor="mm")
    for sub in range(-68, 57, 4):
        ad.line((dial_pt(sub, 216), dial_pt(sub, 204)), fill=(164, 166, 156), width=2)
    paste_tile(ATLAS_SLOTS["K14Arc"], arc_tile)

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 procedural USAAF P-47D-25 PBR maps:
    1. crinkle: matte black crinkle instrument fascia enamel
    2. ddg: USAAF Dull Dark Green (ANA 611) upper cockpit walls & framing
    3. intgreen: USAAF Interior Green (FS 34151) lower tub & longerons
    4. floor: Interior Green corrugated aluminum floor planks with scuffed heel wear
    5. canvas: worn olive-drab woven canvas seat cushion & pack fabric
    6. rubber: ribbed matte black rubber (corrugated oxygen hose, stick boot, seals)
    """
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(47251)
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

    # 1. Matte Black Crinkle Instrument Fascia Enamel (#202321)
    crinkle_h = 0.56 * _tile_noise(164) + 0.34 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_alb = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_alb[..., 0] = np.clip(32 + crinkle_h * 20, 15, 54)
    crinkle_alb[..., 1] = np.clip(35 + crinkle_h * 20, 17, 58)
    crinkle_alb[..., 2] = np.clip(33 + crinkle_h * 20, 16, 56)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.5)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(178 + crinkle_h * 26, 136, 226)
    crinkle_orm[..., 2] = 18

    # 2. Authentic Republic USAAF Dull Dark Green (ANA 611) upper cockpit walls & framing (#324231)
    ddg_h = 0.24 * _tile_noise(128) + 0.44 * _tile_noise(36) + 0.32 * _tile_noise(12)
    ddg_alb = np.zeros((n, n, 3), dtype=np.uint8)
    ddg_alb[..., 0] = np.clip(50 + ddg_h * 18, 32, 74)
    ddg_alb[..., 1] = np.clip(66 + ddg_h * 20, 44, 92)
    ddg_alb[..., 2] = np.clip(49 + ddg_h * 16, 30, 70)
    ddg_nrm = _height_to_normal(ddg_h, 1.30)
    ddg_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ddg_orm[..., 0] = 255
    ddg_orm[..., 1] = np.clip(146 + ddg_h * 24, 108, 194)
    ddg_orm[..., 2] = 44

    # 3. Authentic USAAF Interior Green (FS 34151) lower tub & framing (#55683d)
    ig_h = 0.24 * _tile_noise(128) + 0.46 * _tile_noise(36) + 0.30 * _tile_noise(12)
    ig_alb = np.zeros((n, n, 3), dtype=np.uint8)
    ig_alb[..., 0] = np.clip(85 + ig_h * 22, 56, 114)
    ig_alb[..., 1] = np.clip(104 + ig_h * 24, 72, 136)
    ig_alb[..., 2] = np.clip(61 + ig_h * 18, 38, 86)
    ig_nrm = _height_to_normal(ig_h, 1.35)
    ig_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ig_orm[..., 0] = 255
    ig_orm[..., 1] = np.clip(154 + ig_h * 26, 114, 200)
    ig_orm[..., 2] = 36

    # 4. Corrugated Aluminum P-47 Floor Planks (Interior Green with brushed aluminum ridge wear!)
    xx = np.linspace(0, math.tau * 18.0, n, endpoint=False, dtype=np.float32)[None, :]
    corrug = np.sin(xx) * np.ones((n, 1), dtype=np.float32)
    ridge_wear = np.clip((corrug - 0.55) / 0.45, 0.0, 1.0) * np.clip(0.55 + _tile_noise(24) * 1.4, 0.0, 1.0)
    floor_h = corrug * 0.52 + 0.20 * _tile_noise(128) + 0.16 * _tile_noise(32)
    floor_alb = np.zeros((n, n, 3), dtype=np.uint8)
    floor_alb[..., 0] = np.clip(78 + floor_h * 18 + ridge_wear * 98, 44, 198)
    floor_alb[..., 1] = np.clip(95 + floor_h * 20 + ridge_wear * 86, 56, 202)
    floor_alb[..., 2] = np.clip(56 + floor_h * 14 + ridge_wear * 114, 34, 194)
    floor_nrm = _height_to_normal(floor_h, 3.0)
    floor_orm = np.zeros((n, n, 3), dtype=np.uint8)
    floor_orm[..., 0] = 255
    floor_orm[..., 1] = np.clip(160 - ridge_wear * 68 + floor_h * 18, 72, 210)
    floor_orm[..., 2] = np.clip(40 + ridge_wear * 165, 24, 215)

    # 5. Worn Olive-Drab Woven Canvas Seat Cushion (#5c583c)
    u_w = np.sin(np.linspace(0, math.tau * 72.0, n, endpoint=False, dtype=np.float32))[None, :]
    v_w = np.sin(np.linspace(0, math.tau * 72.0, n, endpoint=False, dtype=np.float32))[:, None]
    weave = (u_w * 0.5 + v_w * 0.5) * 0.25 + 0.35 * _tile_noise(32) + 0.25 * _tile_noise(96)
    canvas_alb = np.zeros((n, n, 3), dtype=np.uint8)
    canvas_alb[..., 0] = np.clip(94 + weave * 24, 60, 128)
    canvas_alb[..., 1] = np.clip(88 + weave * 22, 56, 120)
    canvas_alb[..., 2] = np.clip(60 + weave * 16, 36, 86)
    canvas_nrm = _height_to_normal(weave, 2.2)
    canvas_orm = np.zeros((n, n, 3), dtype=np.uint8)
    canvas_orm[..., 0] = 255
    canvas_orm[..., 1] = np.clip(226 + weave * 16, 198, 248)
    canvas_orm[..., 2] = 0

    # 6. Ribbed Matte Black Rubber (corrugated oxygen hose, stick boot, seals)
    yy = np.linspace(0, math.tau * 32.0, n, endpoint=False, dtype=np.float32)[:, None]
    rib_wave = np.sin(yy) * np.ones((1, n), dtype=np.float32) * 0.42
    rubber_h = rib_wave + 0.28 * _tile_noise(140) + 0.16 * _tile_noise(48)
    rubber_alb = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_alb[..., 0] = np.clip(26 + rubber_h * 12, 14, 44)
    rubber_alb[..., 1] = np.clip(28 + rubber_h * 12, 15, 46)
    rubber_alb[..., 2] = np.clip(27 + rubber_h * 12, 15, 45)
    rubber_nrm = _height_to_normal(rubber_h, 2.5)
    rubber_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_orm[..., 0] = 255
    rubber_orm[..., 1] = np.clip(214 + rubber_h * 18, 180, 242)
    rubber_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_alb, crinkle_nrm, crinkle_orm),
        ("ddg", ddg_alb, ddg_nrm, ddg_orm),
        ("intgreen", ig_alb, ig_nrm, ig_orm),
        ("floor", floor_alb, floor_nrm, floor_orm),
        ("canvas", canvas_alb, canvas_nrm, canvas_orm),
        ("rubber", rubber_alb, rubber_nrm, rubber_orm),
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
# Exterior LOD0 BVH Extraction (`Canopy`, `FuselageFront`, `FuselageCenter`, `FuselageRear`)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import p47d-25_lod0.glb once to extract exact BVHs and canopy stations."""
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Could not import {exterior_path}: {res}")

    required = ("Canopy", "FuselageFront", "FuselageCenter", "FuselageRear")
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

    can_obj = bpy.data.objects["Canopy"]
    mw = can_obj.matrix_world
    can_pts = [mw @ v.co for v in can_obj.data.vertices]
    can_ys = sorted({round(p.y, 4) for p in can_pts})
    # Record exact sill (x, z) and crown z at every Canopy Y station
    sill_table = []
    for y_st in can_ys:
        band = [p for p in can_pts if abs(p.y - y_st) < 0.004]
        sill_z = min(p.z for p in band)
        sill_x = max(abs(p.x) for p in band if p.z <= sill_z + 0.015)
        top_z = max(p.z for p in band)
        sill_table.append((y_st, sill_x, sill_z, top_z))

    return {
        "canopy_bvh": make_bvh(("Canopy",)),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy")),
        "sill_table": sill_table,
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def canopy_sill_and_top(y: float, sill_table: list[tuple[float, float, float, float]]) -> tuple[float, float, float]:
    """Interpolate (sill_x, sill_z, top_z) directly from the exterior Canopy mesh."""
    if y <= sill_table[0][0]:
        return sill_table[0][1], sill_table[0][2], sill_table[0][3]
    if y >= sill_table[-1][0]:
        return sill_table[-1][1], sill_table[-1][2], sill_table[-1][3]
    for i in range(len(sill_table) - 1):
        y0, x0, z0, t0 = sill_table[i]
        y1, x1, z1, t1 = sill_table[i + 1]
        if y0 <= y <= y1:
            u = (y - y0) / max(1e-6, y1 - y0)
            return x0 + (x1 - x0) * u, z0 + (z1 - z0) * u, t0 + (t1 - t0) * u
    return sill_table[-1][1], sill_table[-1][2], sill_table[-1][3]


def sample_canopy_ring(
    y: float,
    can_bvh: BVHTree,
    sill_table: list[tuple[float, float, float, float]],
    count: int = 37,
) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port cross-section strictly on the exterior Canopy BVH."""
    sx, sz, tz = canopy_sill_and_top(y, sill_table)
    origin = Vector((0.0, y, sz + 0.004))
    raw: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0:
            p = snap_to_bvh((sx, y, sz), can_bvh)
            raw.append(Vector((abs(p.x), y, p.z)))
            continue
        if i == count - 1:
            p = snap_to_bvh((-sx, y, sz), can_bvh)
            raw.append(Vector((-abs(p.x), y, p.z)))
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = can_bvh.ray_cast(origin, direction, 1.2)
        if hit is not None:
            raw.append(Vector((hit.x, y, hit.z)))
        else:
            guess = Vector((sx * math.cos(theta), y, sz + (tz - sz) * math.sin(theta)))
            p = snap_to_bvh(guess, can_bvh)
            raw.append(Vector((p.x, y, p.z)))

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = raw[i], raw[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        p_pos = snap_to_bvh((x, y, z), can_bvh)
        sym[i] = (abs(p_pos.x), p_pos.y, p_pos.z)
        sym[count - 1 - i] = (-abs(p_pos.x), p_pos.y, p_pos.z)
    mid = snap_to_bvh((0.0, y, raw[half].z), can_bvh)
    sym[half] = (0.0, mid.y, mid.z)
    return sym


def canopy_surface_z(x: float, y: float, can_bvh: BVHTree) -> float | None:
    hit, _, _, _ = can_bvh.ray_cast(Vector((x, y, 1.2)), Vector((0.0, 0.0, -1.0)), 1.5)
    return float(hit.z) if hit is not None else None


def canopy_outer_x(y: float, z: float, can_bvh: BVHTree) -> float | None:
    hit, _, _, _ = can_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.3)
    return abs(float(hit.x)) if hit is not None else None


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.4, y, z)), Vector((-1.0, 0.0, 0.0)), 1.6)
    if hit is not None:
        return abs(float(hit.x))
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.45, y, z)))
    return abs(float(loc.x)) if loc is not None else 0.42


def fuselage_top_z(x: float, y: float, fuse_bvh: BVHTree) -> float | None:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((x, y, 1.2)), Vector((0.0, 0.0, -1.0)), 1.5)
    return float(hit.z) if hit is not None else None


# ---------------------------------------------------------------------------
# Showcase Republic P-47D-25 Cockpit Builder Context
# ---------------------------------------------------------------------------


# Materials whose UVs are authored per card (atlas art, stencil decal): never re-projected.
UV_AUTHORED_MATERIALS = {"P47DialAtlas", "P47PadStencil"}


class P47ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]], stencil_path: str):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        ddg_alb, ddg_nrm, ddg_orm = surface_maps["ddg"]
        ig_alb, ig_nrm, ig_orm = surface_maps["intgreen"]
        flr_alb, flr_nrm, flr_orm = surface_maps["floor"]
        cnv_alb, cnv_nrm, cnv_orm = surface_maps["canvas"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Deliberately avoid the 9 legacy SpitfireCockpit.SetFinishes keys so Godot
        # preserves our procedural USAAF PBR maps + vertex ContactAO, while matching
        # art/aircraft/p47d-25/cockpit_geometry.toml globs:
        #   *Crackle* / *Blind* (panel_materials — ONLY on front panel & blind sub-panel!)
        #   *Frame* (frame_materials — canopy arches, sill rails, windscreen rebate, structural frames)
        panel_mat = image_material(
            "P47PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.5, orm_path=crinkle_orm
        )
        blind_mat = image_material(
            "P47BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=5.2, orm_path=crinkle_orm
        )
        # Non-panel dark crinkle for anti-glare coaming & console housings (won't skew panel normal!)
        antiglare_mat = image_material(
            "P47AntiGlareEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.0, orm_path=crinkle_orm
        )
        ddg_mat = image_material(
            "P47DullDarkGreen", ddg_alb, ddg_nrm, uv_scale=2.2, orm_path=ddg_orm
        )
        ddg_frame_mat = image_material(
            "P47DullDarkGreenFrame", ddg_alb, ddg_nrm, uv_scale=2.6, orm_path=ddg_orm
        )
        ig_mat = image_material(
            "P47InteriorGreen", ig_alb, ig_nrm, uv_scale=2.2, orm_path=ig_orm
        )
        floor_mat = image_material(
            "P47CorrugatedFloor", flr_alb, flr_nrm, uv_scale=2.8, orm_path=flr_orm
        )
        canvas_mat = image_material(
            "P47OliveCanvas", cnv_alb, cnv_nrm, uv_scale=3.4, orm_path=cnv_orm
        )
        rubber_mat = image_material(
            "P47RibbedRubber", rub_alb, rub_nrm, uv_scale=5.2, orm_path=rub_orm
        )

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "antiglare": antiglare_mat,
            "ddg": ddg_mat,
            "frame": ddg_frame_mat,
            "flange": material("P47FrameFlange", (.038, .052, .036), .40, .28),
            "paint": ig_mat,
            "floor": floor_mat,
            "chromate": material("P47ZincChromate", (.28, .31, .062), .52, .16),
            "black": material("P47Bakelite", (.022, .021, .019), .36, .03),
            "bakelite_brown": material("P47BakeliteBrown", (.072, .036, .022), .42, .03),
            "steel": material("P47Steel", (.29, .31, .30), .32, .84),
            "alloy": material("P47BrushedAlloy", (.50, .52, .51), .28, .88),
            "zinc": material("P47Fasteners", (.32, .33, .30), .38, .70),
            "brass": material("P47Brass", (.42, .27, .082), .36, .82),
            "copper": material("P47Copper", (.46, .20, .095), .38, .80),
            "red": material("P47Red", (.44, .034, .018), .40, .05),
            "yellow": material("P47Yellow", (.74, .46, .028), .44, .02),
            "green": material("P47Green", (.05, .34, .12), .42, .04),
            "blue": material("P47OxyBlue", (.048, .105, .148), .44, .20),
            "armour_edge": material("P47ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("P47ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "leather": material("P47Leather", (.052, .034, .022), .68, .0),
            "canvas": canvas_mat,
            "webbing": material("P47Webbing", (.34, .28, .15), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("P47Needle", (.86, .86, .66), .50, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("P47DialAtlas", atlas_path, roughness=.66, metallic=.04),
            # K-14A crash-pad "NO HAND HOLD" stencil decal (leather shows between the letters)
            "stencil": decal_material("P47PadStencil", stencil_path, roughness=.62),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "armour_edge", "refl_edge", "dial", "stencil"}:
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
        spec = P47_PLACARDS.get(slot_key)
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

    def plate(self, name: str, xz, y: float, depth: float, mat_key: str, edge: float = .0025, tilt_slope: float = 0.0, z_ref: float = 0.20):
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        verts = [(x, y + (z - z_ref) * tilt_slope + off, z) for off in (0, depth) for x, z in xz]
        return self.bevel(self.mesh(name, verts, faces, mat_key), edge)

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

    def screw(self, p, r: float = .0032, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0022, mat_key, 8, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0012
        self.rod("Screw slot", center - along * r * .62, center + along * r * .62, .0004, "black", 4)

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

    def pleated_boot(self, name: str, cx: float, cy: float, z0: float, z1: float, r_base: float, r_top: float, mat_key: str = "rubber"):
        n_rad, n_rings = 24, 15
        rings_v = []
        for i in range(n_rings):
            t = i / (n_rings - 1)
            z = z0 + (z1 - z0) * t
            base_r = r_base * (1.0 - t) ** 0.72 + r_top * (1.0 - (1.0 - t) ** 0.72)
            pleat = 0.007 * math.sin(t * math.pi * 7.0) * math.sin(t * math.pi)
            r_mean = max(r_top * 0.96, base_r + pleat)
            sq = (1.0 - t) ** 1.6
            ring = []
            for j in range(n_rad):
                a = math.tau * j / n_rad
                ca, sa = math.cos(a), math.sin(a)
                s_rad = 1.0 / ((abs(ca) ** 3.2 + abs(sa) ** 3.2) ** (1.0 / 3.2))
                rr = r_mean * ((1.0 - sq) + sq * s_rad * 0.96)
                ring.append((cx + rr * ca, cy + rr * sa, z))
            rings_v.append(ring)
        verts = [p for ring in rings_v for p in ring]
        faces = [
            (i * n_rad + j, i * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + j)
            for i in range(n_rings - 1) for j in range(n_rad)
        ]
        faces.append(tuple(range(n_rad - 1, -1, -1)))
        faces.append(tuple((n_rings - 1) * n_rad + j for j in range(n_rad)))
        return self.mesh(name, verts, faces, mat_key, smooth=True)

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
        """Create a planar mesh preserving exact authored winding (never flipped)."""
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

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "antiglare")
        obj.location = xyz
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            vx, _, vz = verts[loop.vertex_index]
            u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
            uv[loop.index].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def face_oriented(self, name: str, ctr, r: float, normal_vec, up_vec, tile: str):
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
        obj = self.card(name, verts, [tuple(range(segs))], "dial")
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            a = math.tau * loop.vertex_index / segs
            uv[loop.index].uv = self.uv(tile, .5 + .5 * math.cos(a), .5 + .5 * math.sin(a))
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
            (1.12, .004), (1.12, -.005), (1.08, -.0095), (1.04, -.013),
            (1.00, -.014), (.92, -.0095), (.88, -.003),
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
        self.covers.append(self.face(f"{name} glass", (x, y - .015, z), .90 * r))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                self.screw((x + dx * r, y - .004, z + dz * r), .0020)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .77 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .0115, z + r * .68), (.0020, .003, .009), "ink", .0004)
        elif action == "compass":
            self.live.append(self.face("CompassCard", (x, y - .008, z), .79 * r, "Compass"))
            self.box("Compass lubber index", (x, y - .0115, z + r * .70), (.0020, .003, .009), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .90 * r)
            self.disk("Pointer boss", (x, y - .0115, z), .0035, .0022, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        authored = {i for i, m in enumerate(mesh.materials) if m and m.name in UV_AUTHORED_MATERIALS}
        mw = obj.matrix_world
        for poly in mesh.polygons:
            if poly.material_index in authored:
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
        authored = {i for i, m in enumerate(data.materials) if m and m.name in UV_AUTHORED_MATERIALS}
        col_attr = data.color_attributes.get("Color")
        if col_attr is None:
            col_attr = data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index in authored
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
# Panel & Armour Outlines (Fitted cleanly inside P-47D-25 Canopy & Fuselage BVHs)
# ---------------------------------------------------------------------------

# Main instrument panel at y = +0.528, lowered cleanly to z = [-0.174, +0.242] matching real P-47D
# coaming/nose line (145 mm nose cowling visible over brow) while clearing rudder pedals (z <= -0.195).
PANEL_Y = 0.528
PANEL_TILT_SLOPE = 0.20  # Tilt ~11 deg forward at top so front face normal (0, -1, +0.20) aims toward eye (0, -0.06, 0.400)!
PANEL_Z_REF = 0.035

PANEL_XZ = [
    (-.306, -.174), (.306, -.174), (.328, -.065), (.336, .042),
    (.314, .136), (.262, .200), (.178, .232), (.088, .242),
    (-.088, .242), (-.178, .232), (-.262, .200), (-.314, .136),
    (-.336, .042), (-.328, -.065),
]

# Aft sloping pilot armour plate behind seat (y = -0.545, leaning slightly back at top)
ARMOUR_XZ = [
    (-.245, -.280), (.245, -.280), (.236, .145), (.210, .380),
    (.148, .535), (-.148, .535), (-.210, .380), (-.236, .145),
]


def panel_y_at(z: float) -> float:
    return PANEL_Y + (z - PANEL_Z_REF) * PANEL_TILT_SLOPE


# ---------------------------------------------------------------------------
# Watertight Deep P-47D-25 Tub, Corrugated Floor, Longerons, Glare Shield, Seat, Stick & Pedals
# ---------------------------------------------------------------------------


def build_tub_and_cabin(c: P47ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    can_bvh = ext["canopy_bvh"]
    sill_table = ext["sill_table"]

    # Span y in [-1.060, +0.878] tightly inside Canopy [-1.100, +0.900] & FuselageCenter [-1.300, +1.250]!
    ys = [-1.060 + i * (0.878 - (-1.060)) / 48 for i in range(49)]

    def tub_wall_x(y: float, z: float, inset: float = 0.022) -> float:
        sx, sz, _ = canopy_sill_and_top(y, sill_table)
        ox = fuselage_outer_x(y, max(-0.48, min(0.06, z)), fuse_bvh)
        # Inside intrusion_box (y in [-0.72, 0.87], z >= -0.075), follow canopy sill smoothly;
        # outside it (or below z = -0.075), clamp strictly inside FuselageCenter so 0 skin penetration!
        if z < -0.075:
            # Deep roomy P-47 tub tapering nicely inside the wide Jug oval (ox ~ 0.43..0.59)
            t_d = min(1.0, (-0.075 - z) / 0.36)
            target = sx * (1.0 - 0.14 * t_d) + 0.020 * math.sin(math.pi * t_d)
            return min(ox - inset, max(0.11, target))
        if y < -0.725:
            # Behind intrusion_box: stay strictly inside BOTH Canopy and FuselageCenter!
            fx = fuselage_outer_x(y, z, fuse_bvh) - 0.020 if z <= 0.04 else (sx - 0.012)
            return min(sx - 0.010, fx, 0.355)
        return min(sx - 0.006, 0.372)

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        sx, sz, _ = canopy_sill_and_top(y, sill_table)
        z_top = sz - (0.008 if y < -0.96 else 0.002)
        z_bot = -0.445
        zs = [-0.430, -0.360, -0.250, -0.130, -0.055, 0.000, z_top]
        sb = [(0.0, y, z_bot)]
        for z in zs:
            x = tub_wall_x(y, z, inset=0.024)
            if z >= -0.060 and y >= -0.725:
                # Smoothly meet canopy sill edge
                t_s = max(0.0, min(1.0, (z - (-0.060)) / max(0.04, z_top - (-0.060))))
                x_low = tub_wall_x(y, -0.080, inset=0.024)
                x = x_low * (1.0 - t_s) + min(sx - 0.005, 0.372) * t_s
            sb.append((max(0.08, x), y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    rings = [tub_ring(y) for y in ys]
    # Lower tub painted Interior Green; upper inner belt liner painted USAAF Dull Dark Green (ANA 611)
    c.skin("Deep curved P-47 fuselage liner", rings, "paint", thickness=0.006, smooth=True)

    # Upper Dull Dark Green (ANA 611) sidewall cladding panel strictly inside outer fuselage liner
    ddg_ys = [-0.700 + i * (0.620 - (-0.700)) / 24 for i in range(25)]
    for side in (-1, 1):
        side_rings = []
        for y in ddg_ys:
            sx, sz, _ = canopy_sill_and_top(y, sill_table)
            row = []
            for k in range(5):
                t = k / 4.0
                z = -0.095 + (sz - 0.006 - (-0.095)) * t
                x = tub_wall_x(y, z, inset=0.024) - 0.009
                row.append((side * x, y, z))
            side_rings.append(row if side > 0 else list(reversed(row)))
        c.skin("Dull Dark Green upper wall cladding", side_rings, "ddg", thickness=0.003, smooth=True)

    # Forward firewall bulkhead (y = +0.862) & aft fuselage closure bulkhead (y = -1.045)
    fwd_ring = tub_ring(0.866)
    c.plate("Forward engine firewall", [(p[0] * 0.96, p[2]) for p in fwd_ring], 0.856, .016, "ddg", .002)
    aft_ring = tub_ring(-1.045)
    c.plate("Aft cabin bulkhead", [(p[0] * 0.94, min(p[2], 0.032)) for p in aft_ring], -1.052, .014, "ddg", .002)

    # Iconic Republic P-47D-25 Corrugated Metal Floor Planks (with physical corrugation beads!)
    flr_ys = [-0.660 + i * (0.840 - (-0.660)) / 24 for i in range(25)]
    flr_rings = []
    for y in flr_ys:
        w = max(0.24, tub_wall_x(y, -0.415, inset=0.028))
        flr_rings.append([(-w, y, -0.422), (0.0, y, -0.426), (w, y, -0.422)])
    c.skin("Corrugated metal cockpit floor", flr_rings, "floor", thickness=0.008, smooth=False)

    # Physical longitudinal corrugated floor ribs + central structural keel & Zinc Chromate foot cleats
    for x_rib in (-0.24, -0.18, -0.12, -0.06, 0.0, 0.06, 0.12, 0.18, 0.24):
        c.box("Floor corrugation bead", (x_rib, 0.090, -0.418), (.014, 1.38, .008), "floor", .0015)
    c.box("Floor central keel beam", (0.0, 0.050, -0.414), (.084, 1.24, .018), "chromate", .003)
    for side in (-1, 1):
        # Twin scuffed aluminum heel slide plates ahead of stick
        c.box("Aluminum heel plate", (side * .138, .290, -0.412), (.115, .440, .009), "alloy", .002)
        for k in range(8):
            c.box("Tread serration", (side * .138, .100 + k * .054, -0.406), (.092, .009, .004), "rubber", .0008)
        # Riveted Zinc Chromate floor edge angles
        c.box("Floor edge stiffener", (side * .288, .060, -0.410), (.028, 1.30, .016), "chromate", .002)
        for i in range(9):
            c.rivet("Floor edge rivet", (side * .288, -.50 + i * .14, -0.401), (0, 0, 1), .0026, "zinc")

    # Forward Anti-Glare Coaming Deck sealing y in [+0.545, +0.880] edge-to-edge under windscreen!
    cowl_ys = [0.545 + i * (0.878 - 0.545) / 14.0 for i in range(15)]
    cowl_rings = []
    for cy in cowl_ys:
        sx, sz, tz = canopy_sill_and_top(cy, sill_table)
        w_out = min(sx - 0.006, 0.352)
        t_f = (cy - 0.545) / (0.878 - 0.545)
        # Crown slopes smoothly from panel brow (0.244 at y=0.545) to windscreen foot (0.145 at y=0.878)
        center_z = 0.244 * (1.0 - t_f) + 0.145 * t_f
        row = []
        for k in range(21):
            u = -1.0 + 2.0 * k / 20.0
            cx = u * w_out
            shoulder_drop = (abs(u) ** 1.9) * max(0.0, center_z - (sz - 0.004))
            cz = center_z - shoulder_drop
            # Clamp strictly inside Canopy glazing so zero skin penetration!
            can_z = canopy_surface_z(cx, cy, can_bvh)
            if can_z is not None:
                cz = min(cz, can_z - 0.012)
            cz = max(sz - 0.006, cz)
            row.append((cx, cy, cz))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming deck", cowl_rings, "antiglare", thickness=0.006, smooth=True)

    # Forward side cheek gussets closing the gap between main panel (y = +0.528) and inner liner!
    for side in (-1, 1):
        cheek_verts = []
        cheek_zs = [-0.174, -0.095, -0.015, 0.070, 0.155]
        for z_c in cheek_zs:
            cy = panel_y_at(z_c)
            wx = tub_wall_x(cy, z_c, inset=0.024) + 0.002
            px = min(wx - 0.030, 0.275 if z_c < 0.09 else 0.220)
            cheek_verts.append((side * px, cy + 0.010, z_c))
            cheek_verts.append((side * wx, cy + 0.010, z_c))
        cheek_faces = [
            (i * 2, i * 2 + 1, (i + 1) * 2 + 1, (i + 1) * 2) if side > 0
            else (i * 2, (i + 1) * 2, (i + 1) * 2 + 1, i * 2 + 1)
            for i in range(len(cheek_zs) - 1)
        ]
        c.mesh("Forward panel side cheek", cheek_verts, cheek_faces, "ddg", smooth=False)

    # Aft Cut-Down Turtledeck & Radio Equipment Shelf behind seat armour (y = -0.55..-1.055)
    aft_ys = [-1.050, -0.960, -0.860, -0.750, -0.650, -0.550]
    aft_rings = []
    for ay in aft_ys:
        sx, sz, _ = canopy_sill_and_top(ay, sill_table)
        half_w = min(sx - 0.012, tub_wall_x(ay, sz, inset=0.020))
        row = []
        for k in range(15):
            u = -1.0 + 2.0 * k / 14.0
            ax = u * half_w
            arch = 0.026 * (1.0 - u * u)
            az = sz - 0.008 + arch
            can_z = canopy_surface_z(ax, ay, can_bvh)
            if can_z is not None:
                az = min(az, can_z - 0.014)
            row.append((ax, ay, az))
        aft_rings.append(row)
    c.skin("Aft equipment turtledeck", aft_rings, "ddg", thickness=0.006, smooth=True)
    # Rear SCR-522 / IFF receiver rack & fuel-filler dome on aft turtledeck (visible through bubble canopy!)
    c.box("Aft SCR-522 receiver chassis", (0.0, -.760, .105), (.260, .200, .095), "antiglare", .007)
    c.box("Aft IFF transponder box", (-.115, -.770, .172), (.110, .140, .052), "ddg", .005)
    c.box("Aft battery relay box", (.115, -.770, .168), (.105, .135, .046), "antiglare", .005)
    _, sz_fill, _ = canopy_sill_and_top(-.920, sill_table)
    c.disk("Aft fuselage tank filler cap", (0.0, -.920, sz_fill + .022), .036, .018, "alloy", 20, (0, 0, 1))

    # -----------------------------------------------------------------------
    # Republic P-47D Curved Fuselage Frames, Longitudinal Longerons & Sill Coaming
    # -----------------------------------------------------------------------
    frame_ys = [-0.66, -0.44, -0.22, 0.00, 0.22, 0.44, 0.66]
    for side in (-1, 1):
        # Vertical curved Z-section fuselage stiffening ribs strictly inside outer fuselage liner!
        for fy in frame_ys:
            sx, sz, _ = canopy_sill_and_top(fy, sill_table)
            pts_f = []
            for k in range(9):
                z = -0.390 + (sz - 0.014 - (-0.390)) * (k / 8.0)
                x = tub_wall_x(fy, z, inset=0.024) - 0.014
                pts_f.append((side * x, fy, z))
            c.tube("Fuselage sidewall frame", pts_f, .0075, "paint", 3)
            for p in pts_f[1::2]:
                c.rivet("Frame rivet", (p[0] - side * .007, p[1], p[2]), (-side, 0, .2), .0024, "zinc")

        # Horizontal longitudinal longerons tucked strictly inside the inner wall surface (0 outer bleed!)
        for z_lon, rad, m_key in ((0.022, 0.008, "ddg"), (-0.165, 0.0085, "paint"), (-0.355, 0.009, "chromate")):
            pts_l = [(side * (tub_wall_x(y, z_lon, inset=0.024) - 0.016), y, z_lon) for y in frame_ys]
            c.tube("Fuselage longeron", pts_l, rad, m_key, 3)

        # Horizontal Dull Dark Green sill coaming capping sidewall cleanly into canopy rail!
        sill_in, sill_out = [], []
        for y in ys[4:-3:2]:
            sx, sz, _ = canopy_sill_and_top(y, sill_table)
            x_out = min(sx - 0.004, tub_wall_x(y, sz, inset=0.014))
            x_in = x_out - 0.028
            sill_in.append((side * x_in, y, sz - 0.010))
            sill_out.append((side * x_out, y, sz - 0.002))
        c.skin("Cockpit sill coaming", [sill_in, sill_out] if side > 0 else [sill_out, sill_in],
               "ddg", thickness=0.006, smooth=False)

        # Clipped hydraulic, oxygen & electrical looms running along lower sidewall
        for j, mat_l in enumerate(("brass", "copper", "rubber")):
            z_l = -0.295 + j * 0.022
            pts_w = [(side * (tub_wall_x(yl, z_l, inset=0.036)), yl, z_l) for yl in (-0.58, -0.28, 0.02, 0.32, 0.62)]
            c.tube("Lower sidewall conduit", pts_w, .0042, mat_l, 2)
            for px, py, pz in pts_w[1:-1]:
                c.box("Conduit clamp saddle", (px + side * .005, py, pz), (.014, .016, .016), "steel", .002)

    # -----------------------------------------------------------------------
    # Republic P-47D Sloping Aft Armour Bulkhead, Bucket Seat, Olive Canvas Cushions & Harness
    # -----------------------------------------------------------------------
    # Armour backplate tilted gently aft (top at y=-0.545, z=+0.535 -> 385 mm behind eye, 200+ mm inside bubble!)
    c.plate("Pilot armour backplate", ARMOUR_XZ, -.545, .022, "ddg", .005, tilt_slope=-0.09, z_ref=0.15)
    for side in (-1, 1):
        # Diagonal armour support struts anchored cleanly into aft turtledeck
        c.strip("Armour side strut", (side * .180, -.545, .410), (side * .235, -.840, .065), .024, .020, "steel")
        # Horizontal mounting gussets tying armour plate into sidewall frames
        wx = tub_wall_x(-.545, .020, inset=0.022)
        c.strip("Armour wall gusset", (side * .225, -.540, .015), (side * wx, -.540, .015), .024, .028, "ddg")
        for z_b in (-.160, .020, .200, .360, .465):
            yb = -.545 + (z_b - 0.15) * (-0.09) + .022
            c.disk("Armour hex bolt", (side * .190, yb, z_b), .0055, .005, "zinc", 6)

    # Contoured dark leather pilot headrest pad on upper armour plate (y = -0.522, z = +0.405, aligned to eye z=+0.400)
    c.box("Headrest backing plate", (0.0, -.546, .405), (.182, .012, .112), "ddg", .003, (.09, 0, 0))
    c.box("Leather headrest", (0.0, -.512, .405), (.172, .064, .102), "leather", .024, (.09, 0, 0), smooth=True)

    # Seat vertical adjustment tracks, Zinc Chromate/Interior Green stamped bucket pan & olive canvas cushions
    for side in (-1, 1):
        c.rod("Seat vertical guide rail", (side * .198, -.522, -.415), (side * .198, -.522, .250), .011, "steel", 14)
        c.box("Seat rail floor foot", (side * .198, -.495, -.408), (.038, .088, .024), "chromate", .004)
    c.box("Pilot seat bucket pan", (0.0, -.325, -.315), (.416, .370, .064), "paint", .024)
    c.box("Seat olive canvas cushion", (0.0, -.320, -.268), (.358, .312, .054), "canvas", .020, smooth=True)
    c.box("Pilot seat back", (0.0, -.492, -.055), (.382, .052, .440), "paint", .022, (.11, 0, 0))
    c.box("Seat back canvas pad", (0.0, -.460, -.045), (.330, .036, .350), "canvas", .016, (.11, 0, 0), smooth=True)
    # Seat height adjustment lever on starboard side of bucket
    c.rod("Seat height lever", (.214, -.340, -.288), (.244, -.235, -.220), .0065, "steel", 10)
    c.knob_sculpted("Seat height knob", .246, -.228, -.215, .011, .011, .011, "black")

    # USAAF Type B-14 Lap & Shoulder Webbing Harness + Stainless Buckle
    for side in (-1, 1):
        c.box("Seat bucket side flange", (side * .192, -.325, -.245), (.038, .335, .118), "paint", .014)
        web = [
            (side * (.085 + .040 * t), -.468 + .250 * t, .240 - .450 * t - .028 * math.sin(math.pi * t))
            for t in (i / 18 for i in range(19))
        ]
        strap = c.skin("Harness webbing", [[(x - .020, y, z), (x, y + .003, z + .004), (x + .020, y, z)]
                                           for x, y, z in web], "webbing", .003)
        for x, y, z in web[::3]:
            for off in (-.013, .013):
                c.rod("Harness stitch", (x + off, y, z + .004), (x + off, y + .007, z - .002), .0007, "leather", 5)
        bx, by, bz = web[-6]
        adj = c.box("Harness adjustment buckle", (bx, by, bz), (.048, .018, .012), "steel", .002)
        join_meshes("USAAF shoulder harness", [strap, adj], c.group)
    lap_parts = [c.box("USAAF belt latch plate", (0.0, -.290, -.236), (.058, .042, .014), "alloy", .004)]
    for side in (-1, 1):
        lap_pts = [
            (side * .026, -.290, -.236),
            (side * .110, -.295, -.242),
            (side * .186, -.305, -.265),
        ]
        lap_parts.append(c.skin("Lap belt webbing", [[(x, y - .018, z), (x, y, z + .004), (x, y + .018, z)]
                                                     for x, y, z in lap_pts], "webbing", .003))
    join_meshes("USAAF lap belt assembly", lap_parts, c.group)

    # -----------------------------------------------------------------------
    # Republic Cast Control Stick (Pleated Boot, Curved Shaft, Trigger & Bomb Pickle)
    # -----------------------------------------------------------------------
    c.box("Control column gimbal housing", (0.0, .095, -.404), (.142, .148, .042), "ddg", .008)
    c.box("Stick boot retainer ring", (0.0, .095, -.382), (.112, .116, .010), "alloy", .003)
    c.pleated_boot("Stick leather dust boot", 0.0, .095, -.380, -.275, .050, .022, "rubber")
    # Gently cranked Republic control column rising cleanly into pilot lap (top at z=+0.16, 145+ mm below panel sightline!)
    c.tube("Republic control column", [
        (0.0, .095, -.280), (0.0, .102, -.155), (-.004, .084, -.025), (-.005, .072, .080),
    ], .0165, "ddg", 4)
    # Sculpted curved matte-black Bakelite Republic control grip + trigger guard + red bomb pickle + gun trigger
    grip_rings = []
    grip_profile = [
        (-.005, .072, .052, .016, .017),
        (-.005, .070, .072, .017, .021),
        (-.005, .066, .096, .016, .023),
        (-.005, .064, .120, .017, .024),
        (-.005, .068, .142, .018, .025),
        (-.005, .074, .160, .021, .026),
        (-.005, .077, .172, .019, .023),
    ]
    n_grip = 20
    for gx, gy, gz, rx_g, ry_g in grip_profile:
        grip_rings.append([
            (gx + rx_g * math.cos(math.tau * j / n_grip),
             gy + ry_g * math.sin(math.tau * j / n_grip),
             gz)
            for j in range(n_grip)
        ])
    g_verts = [p for ring in grip_rings for p in ring]
    g_faces = [
        (i * n_grip + j, i * n_grip + (j + 1) % n_grip,
         (i + 1) * n_grip + (j + 1) % n_grip, (i + 1) * n_grip + j)
        for i in range(len(grip_rings) - 1) for j in range(n_grip)
    ] + [tuple(range(n_grip - 1, -1, -1)), tuple((len(grip_rings) - 1) * n_grip + j for j in range(n_grip))]
    c.mesh("Republic stick hand grip", g_verts, g_faces, "black", smooth=True)
    for k in range(4):
        c.disk("Grip finger swell", (-.005, .067 + k * .002, .086 + k * .014), .019, .0042, "black", 16, (0, .18, 1))
    # Red bomb/rocket pickle button on top-left of grip head
    c.disk("Bomb pickle collar", (-.014, .070, .173), .0080, .0045, "steel", 14, (0, -.22, 1))
    c.disk("Bomb pickle button", (-.014, .068, .176), .0058, .0055, "red", 14, (0, -.22, 1))
    # Cast steel front firing trigger + pivoted safety guard
    c.strip("Stick firing trigger", (-.005, .074, .142), (-.005, .103, .108), .0095, .0075, "steel")
    c.tube("Trigger guard bow", [
        (-.005, .078, .152), (-.005, .114, .142), (-.005, .112, .100), (-.005, .076, .092),
    ], .0035, "steel", 3)

    # -----------------------------------------------------------------------
    # Curved Republic Rudder Pedals with Cast Ribbed Treads & Toe Brake Cylinders
    # (Positioned cleanly down in footwell z = -0.34..-0.18, ZERO panel obstruction!)
    # -----------------------------------------------------------------------
    c.rod("Rudder torque crossbar", (-.255, .520, -.365), (.255, .520, -.365), .014, "steel", 18)
    for side in (-1, 1):
        px = side * .142
        c.box("Rudder crossbar pillow block", (side * .238, .520, -.392), (.030, .044, .068), "chromate", .004)
        c.strip("Rudder pedal support arm", (px, .515, -.365), (px, .475, -.255), .022, .018, "chromate")
        c.rod("Rudder toe brake cylinder", (px, .482, -.255), (px, .525, -.362), .013, "brass", 14)
        c.plate("Curved ribbed rudder pedal", [
            (px - .046, -.335), (px + .046, -.335), (px + .050, -.230),
            (px + .034, -.195), (px - .034, -.195), (px - .050, -.230),
        ], .465, .016, "alloy", .005)
        for k in range(7):
            c.box("Pedal grip ridge", (px, .462, -.322 + k * .017), (.082, .009, .005), "steel", .0015)
        # Toe-brake curved stirrup bar across upper pedal
        c.tube("Toe brake stirrup", [
            (px - .042, .468, -.220), (px - .034, .432, -.215),
            (px + .034, .432, -.215), (px + .042, .468, -.220),
        ], .0055, "steel", 3)


# ---------------------------------------------------------------------------
# Bubble Canopy Glazing, Flat Armoured Windscreen & Machined Framing (BVH-Fitted!)
# ---------------------------------------------------------------------------


def build_canopy(c: P47ShowcaseCockpit, ext: dict) -> None:
    can_bvh = ext["canopy_bvh"]
    sill_table = ext["sill_table"]

    # Windscreen bow is at y = +0.600 (matches exterior CanopyFrameWindscreen!)
    # Windscreen foot is at y = +0.865 (matches exterior CanopyFrameFoot!)
    bow_y = 0.600
    foot_y = 0.860
    rear_y = -1.095
    front_y = 0.895

    # 1. Exact Armoured Front Windscreen (`ArmourPane`) fitted cleanly on Canopy BVH (0 mm error!)
    # Sample 11 columns across x in [-0.132, +0.132] at foot_y and bow_y so ArmourPane sits
    # flush on the exterior Canopy surface with ZERO glass doubling against HoodPane!
    def canopy_at_xy(x: float, y: float) -> tuple[float, float, float]:
        z = canopy_surface_z(x, y, can_bvh)
        if z is not None:
            return (x, y, z)
        p = snap_to_bvh((x, y, 0.35), can_bvh)
        return (x, y, p.z)

    arm_half_w_foot = 0.126
    arm_half_w_bow = 0.134
    n_arm = 11
    lower_edge = [canopy_at_xy(-arm_half_w_foot + 2 * arm_half_w_foot * i / (n_arm - 1), foot_y) for i in range(n_arm)]
    upper_edge = [canopy_at_xy(-arm_half_w_bow + 2 * arm_half_w_bow * i / (n_arm - 1), bow_y) for i in range(n_arm)]
    # 5 chordwise rows between foot and bow snapped strictly to Canopy BVH so max_mm ~ 0.0 mm!
    arm_rows = []
    for k in range(5):
        t = k / 4.0
        row = []
        for i in range(n_arm):
            a, b = lower_edge[i], upper_edge[i]
            gx = a[0] + (b[0] - a[0]) * t
            gy = a[1] + (b[1] - a[1]) * t
            row.append(canopy_at_xy(gx, gy))
        arm_rows.append(row)
    c.live.append(c.skin("ArmourPane", arm_rows, "glass", smooth=False))

    # Subtle green-tinted laminated armoured windscreen bevel perimeter
    c_bl, c_br, c_tr, c_tl = Vector(lower_edge[0]), Vector(lower_edge[-1]), Vector(upper_edge[-1]), Vector(upper_edge[0])
    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    ws_mid = (c_bl + c_br + c_tr + c_tl) * 0.25
    outer_glass = [v + (ws_mid - v).normalized() * 0.008 + pane_n * 0.002 for v in (c_bl, c_br, c_tr, c_tl)]
    inner_glass = [p + pane_n * 0.018 + (ws_mid - p).normalized() * 0.004 for p in outer_glass]
    c.mesh("Armour laminated edge", [*outer_glass, *inner_glass],
           [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)], "armour_edge", smooth=False)

    # Heavy machined windscreen armour rebate (`Windscreen armour rebate*` in TOML!)
    rebate_prof = [
        (-0.0095, -0.002), (0.0095, -0.002),
        (0.0110, 0.003), (0.0100, 0.011),
        (0.0068, 0.016), (0.0042, 0.019),
        (-0.0042, 0.019), (-0.0068, 0.016),
        (-0.0100, 0.011), (-0.0110, 0.003),
    ]
    arm_edges = [
        lower_edge,
        [row[-1] for row in arm_rows],
        list(reversed(upper_edge)),
        [row[0] for row in reversed(arm_rows)],
    ]
    for edge_pts in arm_edges:
        c.swept_section(
            "Windscreen armour rebate", edge_pts, rebate_prof,
            lambda _p: pane_n, "frame", split_deg=24.0,
            flange_mat="flange", flange_edges=(6, 7, 8),
        )
        for idx in (1, len(edge_pts) // 2, len(edge_pts) - 2):
            bp = Vector(edge_pts[idx]) + pane_n * 0.019
            c.disk("Windscreen hex bolt", bp, .0030, .0034, "alloy", 6, tuple(pane_n))

    # 2. Bubble Canopy Sliding Hood + Windscreen Curved Quarter Panes (`HoodPane`, ZERO glass doubling!)
    hood_ys = [rear_y + i * (bow_y - rear_y) / 40 for i in range(41)]
    hood_rings = [sample_canopy_ring(y, can_bvh, sill_table, count=37) for y in hood_ys]
    glazing = [c.skin("Bubble hood glazing", hood_rings, "glass", smooth=True)]

    # Windscreen curved side quarter panes flanking ArmourPane from bow_y to foot_y (meets ArmourPane at 0 mm!)
    for side in (-1, 1):
        q_ribs = []
        for k in range(11):
            t = k / 10.0
            y_k = foot_y + (bow_y - foot_y) * t
            edge_x = side * (arm_half_w_foot + (arm_half_w_bow - arm_half_w_foot) * t)
            p_edge = Vector(canopy_at_xy(edge_x, y_k))
            sx, sz, _ = canopy_sill_and_top(y_k, sill_table)
            p_sill = snap_to_bvh((side * sx, y_k, sz), can_bvh)
            p_sill = Vector((side * abs(p_sill.x), y_k, p_sill.z))
            row = []
            for j in range(13):
                u = j / 12.0
                guess = p_edge.lerp(p_sill, u)
                snapped = snap_to_bvh((guess.x, y_k, guess.z), can_bvh)
                row.append((side * abs(snapped.x), snapped.y, snapped.z))
            q_ribs.append(row if side > 0 else list(reversed(row)))
        glazing.append(c.skin("Windscreen quarter glazing", q_ribs, "glass", smooth=True))
    # Tiny nose fillet strip ahead of foot_y (y in [foot_y, front_y]) so front windscreen foot closes smoothly
    nose_ys = [foot_y, 0.878, front_y]
    nose_rings = [sample_canopy_ring(y, can_bvh, sill_table, count=25) for y in nose_ys]
    glazing.append(c.skin("Windscreen nose glazing", nose_rings, "glass", smooth=True))
    c.live.append(join_meshes("HoodPane", glazing, c.group))

    # 3. Slim Machined Canopy Arches (`Inner flange*` in TOML) & Sliding Sill Tracks (`Canopy rail inner face*`)
    bow_prof = [
        (-0.0095, 0.0000), (0.0095, 0.0000),
        (0.0105, 0.0035), (0.0095, 0.0100),
        (0.0068, 0.0135), (0.0056, 0.0175),
        (0.0034, 0.0195), (-0.0034, 0.0195),
        (-0.0056, 0.0175), (-0.0068, 0.0135),
        (-0.0095, 0.0100), (-0.0105, 0.0035),
    ]
    rear_prof = [(u * 0.78, v * 0.80) for u, v in bow_prof]
    seal_prof = [(-0.0024, 0.0000), (0.0024, 0.0000), (0.0024, 0.0035), (-0.0024, 0.0035)]

    fore_bow = sample_canopy_ring(bow_y, can_bvh, sill_table, count=37)
    foot_bow = sample_canopy_ring(foot_y, can_bvh, sill_table, count=29)
    rear_bow = sample_canopy_ring(-1.055, can_bvh, sill_table, count=29)
    shadows = []

    for bow, prof, screw_indices, y_arch in (
        (fore_bow, bow_prof, (3, 8, 13, 18, 23, 28, 33), bow_y),
        (foot_bow, rear_prof, (5, 14, 23), foot_y),
        (rear_bow, rear_prof, (6, 14, 22), -1.055),
    ):
        _, sz_a, _ = canopy_sill_and_top(y_arch, sill_table)
        ctr = Vector((0.0, y_arch, sz_a))
        c.swept_section(
            "Inner flange", bow, prof,
            lambda p, center=ctr: (center - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
        )
        shadows.append(c.tube("Canopy bow shadow", bow, .005, "frame", 3))
        seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.004 + Vector((0, 0.002, 0)) for p in bow]
        c.swept_section("Glazing seal", seal_pts, seal_prof,
                        lambda p, center=ctr: (center - p).normalized(), "rubber", split_deg=35.0)
        for idx in screw_indices:
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * .0185), .0026, tuple(in_n))
        # Stamped bow: domed rivets on the channel's inner face between the slotted screws
        # (IL-2 reference: riveted bows with flange lips, not bare extrusions).
        depth = max(v for _, v in prof)
        for idx in range(2, len(bow) - 2, 2):
            if any(abs(idx - si) <= 1 for si in screw_indices):
                continue
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.rivet("Canopy bow rivet", tuple(p + in_n * (depth - .0002)), tuple(in_n), .0019, "frame")

    c.live.append(join_meshes("CabinShadowCanopy", shadows, c.group))

    # Sliding canopy sill rails (`Canopy rail inner face*` in TOML) + stainless sliding tracks & rollers
    # Sweep in 3 gently curved sections so each section's PCA cross-section stays <= 24 mm (well under 35 mm limit)!
    sill_prof = [
        (-0.0080, 0.000), (0.000, 0.000), (0.0080, 0.000),
        (0.0088, 0.0035), (0.0080, 0.0095), (0.0046, 0.0125),
        (0.000, 0.0125), (-0.0046, 0.0125), (-0.0080, 0.0095),
        (-0.0088, 0.0035),
    ]
    full_ys = [rear_y + i * (foot_y - rear_y) / 48 for i in range(49)]
    full_rings = [sample_canopy_ring(y, can_bvh, sill_table, count=25) for y in full_ys]
    seg_slices = ((0, 14), (13, 39), (38, 49))
    for i in (0, 24):
        side = 1 if i == 0 else -1
        pts = [r[i] for r in full_rings]
        for s0, s1 in seg_slices:
            c.swept_section(
                "Canopy rail inner face", pts[s0:s1], sill_prof,
                lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.50)).normalized(),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
        track_pts = [(p[0] - side * 0.006, p[1], p[2] + 0.003) for p in pts]
        c.tube("Canopy sliding track", track_pts, .0050, "alloy", 3)
        # Canopy track roller carriages strictly inside cockpit intrusion zone (y in [-0.64, +0.48])
        for ry in (0.48, -0.16, -0.62):
            sx, sz, _ = canopy_sill_and_top(ry, sill_table)
            rx = side * (sx - 0.014)
            c.box("Canopy track roller carriage", (rx, ry, sz + 0.004), (.014, .036, .016), "steel", .002)
            c.disk("Canopy track roller", (rx + side * .002, ry, sz + 0.004), .006, .009, "brass", 12, (1, 0, 0))
        for p in pts[4:-4:7]:
            c.screw((p[0] - side * 0.012, p[1], p[2] + 0.002), .0026, (-side, 0, 1))

    # Red emergency canopy jettison release lever on upper-right windscreen arch (`fore_bow[11..13]`)
    _, sz_fb, _ = canopy_sill_and_top(bow_y, sill_table)
    ctr_fb = Vector((0.0, bow_y, sz_fb))
    p_rel = Vector(fore_bow[11])
    in_rel = (ctr_fb - p_rel).normalized()
    rel_base = p_rel + in_rel * .022 - Vector((0.0, .006, 0.0))
    p_rel2 = Vector(fore_bow[12])
    in_rel2 = (ctr_fb - p_rel2).normalized()
    rel_tip = p_rel2 + in_rel2 * .030 - Vector((0.0, .012, 0.0))
    c.box("Canopy jettison bracket", tuple(rel_base), (.018, .022, .018), "frame", .002)
    c.strip("Canopy jettison lever", tuple(rel_base), tuple(rel_tip), .011, .014, "red")
    c.knob_sculpted("Canopy jettison knob", rel_tip.x, rel_tip.y, rel_tip.z, .009, .009, .014, "red")
    c.disk("Canopy jettison pivot", tuple(rel_base + in_rel * .009), .0045, .004, "alloy", 10, tuple(in_rel))


# ---------------------------------------------------------------------------
# Stepped USAAF Republic P-47D-25 Instrument Panel & Mk 8 / K-14 Reflector Sight
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: P47ShowcaseCockpit) -> None:
    # 1. Main Instrument Panel Carrier (antiglare backing + single-sided crinkle front face facing pilot eye!)
    c.plate("Main instrument panel carrier", PANEL_XZ, PANEL_Y + .001, .022, "antiglare", .004,
            tilt_slope=PANEL_TILT_SLOPE, z_ref=PANEL_Z_REF)
    main_face_verts = [(x, panel_y_at(z) - .0005, z) for x, z in PANEL_XZ]
    c.flat_mesh("Main instrument panel face", main_face_verts, [tuple(range(len(PANEL_XZ)))], "panel")

    # Padded black rubber anti-glare rolled brow hugging panel upper arch (100% mirror-symmetric!)
    brow = [(x, panel_y_at(z) - 0.008, z + .004) for x, z in PANEL_XZ[4:12]]
    c.tube("Padded glare-shield brow", brow, .011, "rubber", 4)

    # 2. Stepped Shock-Mounted Central USAAF Flight Instrument Sub-Panel (on 4 rubber Lord mounts)
    blind_xz = [
        (-.180, .016), (.180, .016), (.180, .184), (.154, .198),
        (-.154, .198), (-.180, .184),
    ]
    c.plate("Shock-mounted flight panel backing", blind_xz, PANEL_Y - .015, .016, "antiglare", .004,
            tilt_slope=PANEL_TILT_SLOPE, z_ref=PANEL_Z_REF)
    blind_face_verts = [(x, panel_y_at(z) - .0165, z) for x, z in blind_xz]
    c.flat_mesh("Shock-mounted flight instrument panel", blind_face_verts, [tuple(range(len(blind_xz)))], "blind")
    for x, z in ((-.166, .028), (.166, .028), (.158, .182), (-.158, .182)):
        ym = panel_y_at(z) - .018
        c.disk("Lord resilient mount washer", (x, ym, z), .0075, .007, "rubber", 16)
        c.screw((x, ym - .005, z), .0032)

    # 3. Full USAAF Republic P-47D-25 / R-2800-59 Instrument Suite (ALL Fit.Thunderbolt live nodes!)
    # Every gauge carefully spaced with >= 8 mm clear gap between outer bezels and strictly inside canopy!
    gauges = (
        # Shock-mounted central flight group (y = panel_y_at(z) - 0.018)
        ("Airspeed", -.135, .148, .035, "needle", "black", True),
        ("Direction", -.045, .152, .036, "card", "black", True),
        ("Horizon", .045, .152, .036, "horizon", "black", True),
        ("Climb", .135, .148, .034, "needle", "black", True),
        ("Altitude", -.135, .058, .035, "needle", "black", True),
        ("Turn", -.045, .058, .034, "needle", "black", True),
        ("Compass", .045, .058, .034, "compass", "black", True),
        ("Load", .135, .058, .034, "needle", "black", True),
        # Port utility group (on main carrier)
        ("Clock", -.224, .112, .024, None, "black", False),
        ("Suction", -.228, .042, .024, None, "bakelite_brown", False),
        ("Amps", -.228, -.028, .023, None, "bakelite_brown", False),
        # Starboard R-2800-59 powerplant group (on main carrier)
        ("Rpm", .222, .116, .030, "needle", "black", False),
        ("Boost", .226, .040, .030, "needle", "black", False),
        ("Turbo", .226, -.036, .028, None, "black", False),
        # Lower engine & systems row (on main carrier)
        ("OilTemp", -.144, -.028, .027, "needle", "bakelite_brown", False),
        ("HeadTemp", -.072, -.028, .027, None, "bakelite_brown", False),
        ("Fuel", .000, -.028, .027, "needle", "bakelite_brown", False),
        ("OilPress", .072, -.028, .027, None, "bakelite_brown", False),
        ("Hydraulic", .144, -.028, .027, None, "bakelite_brown", False),
        # Lower-starboard auxiliary row
        ("FuelPress", .096, -.112, .022, None, "bakelite_brown", False),
        ("Carb", .158, -.112, .022, None, "black", False),
        ("WaterInj", .220, -.112, .022, None, "black", False),
    )
    for name, x, z, r, action, bmat, on_blind in gauges:
        y = panel_y_at(z) - (.019 if on_blind else .003)
        c.instrument(name, x, y, z, r, action, bezel_mat=bmat)

    # Altimeter 1000-ft inset dial & live NeedleAltitudeThousands
    alt_y = panel_y_at(.058) - .019
    c.face("Altimeter thousands inset", (-.135, alt_y - .009, .043), .0112, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.135, alt_y - .0125, .043), .0112, .00080)

    # Live SlipBall seated inside Turn & Bank curved inclinometer raceway
    turn_y = panel_y_at(.058) - .019
    c.live.append(c.disk("SlipBall", (-.045, turn_y - .011, .044), .0036, .005, "ink", 18))

    # 4. Landing Gear Indicator Lamp Box (port upper brow — cleanly below brow tube & clear of gauges!)
    gy = panel_y_at(.172) - .008
    c.box("Gear indicator housing", (-.218, gy, .172), (.078, .024, .032), "ddg", .004)
    c.box("Gear indicator bezel", (-.218, gy - .012, .176), (.070, .006, .017), "black", .002)
    for x, name, mat_k in (
        (-.240, "GearDownLeft", "green"),
        (-.218, "GearUp", "red"),
        (-.196, "GearDownRight", "green"),
    ):
        c.live.append(c.disk(name, (x, gy - .015, .176), .0048, .006, mat_k, 18))
        c.disk("Gear lamp rim", (x, gy - .012, .176), .0068, .004, "steel", 18)
    c.placard_front("Gear", -.218, gy - .014, .162, .070, .015)

    # 5. P-47D-25-RE / R-2800-59 Data & Vne Limits Plate (upper starboard panel, completely below brow!)
    ly = panel_y_at(.170) - .007
    c.box("Limits plate carrier", (.218, ly, .170), (.082, .014, .024), "ddg", .003)
    c.placard_front("Limits", .218, ly - .009, .170, .076, .019)

    # 6. Lower-Port 8x.50 Cal Armament & Dive-Recovery Flap Sub-Panel (x = -0.205, z = -0.106)
    ay = panel_y_at(-.106) - .008
    c.box("Armament switch box", (-.205, ay, -.106), (.098, .026, .066), "ddg", .005)
    c.placard_front("Armament", -.205, ay - .015, -.087, .088, .023)
    for i, sx in enumerate((-.236, -.205, -.174)):
        c.disk("Armament switch bezel", (sx, ay - .014, -.118), .0062, .005, "steel", 14)
        c.rod("Armament switch toggle", (sx, ay - .016, -.118), (sx, ay - .028, -.112), .0026,
              "red" if i == 0 else "alloy", 10)
    # U-shaped guard over master gun switch
    c.tube("Armament switch guard", [
        (-.243, ay - .013, -.126), (-.243, ay - .027, -.126), (-.229, ay - .027, -.126), (-.229, ay - .013, -.126),
    ], .0015, "steel", 2)

    # 7. Bendix-Scintilla Rotary Magneto Ignition Switch (lower left-center, x = -0.098, z = -0.106)
    iy = panel_y_at(-.106) - .008
    c.box("Ignition switch housing", (-.098, iy, -.106), (.084, .024, .064), "antiglare", .005)
    c.placard_front("Ignition", -.098, iy - .014, -.088, .076, .021)
    c.disk("Magneto switch collar", (-.110, iy - .014, -.118), .013, .012, "steel", 18)
    c.box("Magneto rotary key", (-.110, iy - .019, -.118), (.0065, .013, .023), "black", .002, (0, .42, 0))
    c.disk("Starter toggle nut", (-.074, iy - .014, -.118), .0060, .005, "brass", 14)
    c.rod("Starter toggle arm", (-.074, iy - .016, -.118), (-.074, iy - .028, -.114), .0026, "steel", 10)

    # 8. Fuel Tank Selector Pedestal Box (lower dead-center, x = 0.0, z = -0.114)
    fy = panel_y_at(-.114) - .010
    c.box("Fuel selector pedestal", (0.0, fy, -.114), (.094, .040, .078), "ddg", .006)
    c.placard_front("FuelSelector", 0.0, fy - .022, -.090, .084, .024)
    c.disk("Fuel selector dial boss", (0.0, fy - .023, -.124), .018, .015, "black", 22)
    c.strip("Fuel selector pointer", (-.022, fy - .032, -.129), (.022, fy - .032, -.119), .008, .008, "red")

    # 9. Historically Faithful K-14A Gyro Gunsight (centered strictly on eye X=0.000, Z=0.400!)
    # Stepped cast center mounting plinth & forked cradle bolted solidly onto the panel brow / coaming
    c.box("K-14A mounting plinth", (0.0, .560, .246), (.112, .092, .026), "ddg", .005)
    for bx in (-.042, .042):
        c.disk("K-14A plinth bolt", (bx, .534, .260), .0040, .005, "alloy", 6, (0, 0, 1))
    c.box("K-14A cradle saddle", (0.0, .536, .276), (.098, .076, .038), "black", .006)
    for side in (-1, 1):
        c.strip("K-14A cradle arm", (side * .044, .542, .262), (side * .048, .504, .312), .016, .024, "black")

    # Rear selector switch box (FIXED / FIXED & GYRO / GYRO, DIM / BRIGHT)
    c.box("K-14A switch box", (0.0, .506, .286), (.086, .044, .032), "black", .004)
    c.placard_front("K14Switch", 0.0, .4825, .286, .068, .020)
    c.disk("K-14A mode collar", (0.0, .481, .270), .008, .006, "steel", 16)
    c.box("K-14A mode pointer", (0.0, .476, .270), (.005, .009, .016), "black", .001, (0, .35, 0))

    # Compact dark matte-black K-14A gyro body seated cleanly on the forked cradle
    c.box("K-14A gyro body", (0.0, .504, .322), (.094, .096, .048), "black", .010, smooth=True)
    # Starboard knurled wingspan/range drum & port adjustment knob
    c.disk("K-14A range drum", (.054, .504, .322), .022, .018, "black", 28, (1, 0, 0))
    for k in range(16):
        a = k * math.tau / 16
        c.rod("K-14A drum knurl",
              (.046, .504 + .022 * math.cos(a), .322 + .022 * math.sin(a)),
              (.062, .504 + .022 * math.cos(a), .322 + .022 * math.sin(a)), .0016, "steel", 6)
    c.disk("K-14A span knob", (-.053, .504, .322), .012, .014, "black", 18, (1, 0, 0))
    c.disk("K-14A collimator rim", (0.0, .500, .348), .030, .009, "black", 28, (0, 0, 1))
    c.disk("K-14A projection lens", (0.0, .500, .353), .024, .004, "blue", 28, (0, 0, 1))

    # Sculpted dark-leather forehead crash pad bonded to the body face: flat base, arched
    # brow, rolled edges and a convex face whose bold NO / HAND HOLD stencil card follows
    # the camber 0.7 mm proud (no clipping, no z-fight). The brow (z 0.354) stays 18 mm
    # under the eye-to-combiner-foot sightline and clear of the K14Switch placard below.
    pad = DCushion(0.0, .4555, .306, .330, .354, .048, .016, .003, .006, corner_radius=.008)
    c.plate("K-14A crash pad mount", pad.outline(48, inflate=.0015), .4555, .003, "black", .0008)
    pad_verts, pad_faces = pad.mesh(nx=40, nz=20)
    c.mesh("K-14A forehead crash pad", pad_verts, pad_faces, "leather", smooth=True, split_deg=60.0)
    lab_verts, lab_faces, lab_uvs = pad.label(.060, .030, .327)
    (pu0, pv0), _, (pu1, pv1), _ = placard_uv_corners(PAD_STENCIL_ASPECT)
    pad_label = c.card("K14Pad label", lab_verts, lab_faces, "stencil")
    set_card_uvs(pad_label, lambda vi: (pu0 + (pu1 - pu0) * lab_uvs[vi][0], pv0 + (pv1 - pv0) * lab_uvs[vi][1]))

    # Semi-circular white-on-black wingspan/range scale arc (120..30) rising behind crash pad
    arc_r = .044
    arc_y, arc_zc = .460, .334
    arc_angs = [math.radians(18 + (162 - 18) * i / 16) for i in range(17)]
    arc_pts = [(arc_r * math.cos(a), arc_y, arc_zc + arc_r * math.sin(a)) for a in arc_angs]
    arc_back = [(x, arc_y + .007, z) for x, _, z in arc_pts]
    n_arc = len(arc_pts)
    c.mesh("K-14A scale housing", [*arc_pts, *arc_back],
           [tuple(range(n_arc - 1, -1, -1)), tuple(n_arc + i for i in range(n_arc))] +
           [(i, (i + 1) % n_arc, n_arc + (i + 1) % n_arc, n_arc + i) for i in range(n_arc)],
           "black", smooth=False)
    arc_card = c.card("K14Arc label", [(x, arc_y - .0008, z) for x, _, z in arc_pts],
                      [tuple(range(n_arc))], "dial")
    set_card_uvs(arc_card, lambda vi: c.uv("K14Arc", .5 + .5 * math.cos(arc_angs[vi]),
                                           .5 + .5 * math.sin(arc_angs[vi])))
    c.atlas_objects.add(arc_card)

    # Power cable routed cleanly along starboard cradle into coaming deck
    c.tube("K-14A power cable", [
        (.046, .512, .306), (.050, .528, .276), (.048, .550, .248), (.046, .568, .238),
    ], .0030, "rubber", 2)

    # Single crisp ReflectorPane centered at (0.000, +0.486, +0.400); only two short
    # chamfered ears grip its lower corners, so the upper ~72 % of each edge is bare glass.
    refl_pane = [
        (-.054, .470, .370), (.054, .470, .370),
        (.054, .502, .430), (-.054, .502, .430),
    ]
    c.pane("ReflectorPane", refl_pane)
    rn = (Vector(refl_pane[1]) - Vector(refl_pane[0])).cross(Vector(refl_pane[3]) - Vector(refl_pane[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0036) for p in refl_pane]
    c.mesh("Reflector glass edge", [*refl_pane, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        ear_v, ear_f = corner_ear(refl_pane[0], refl_pane[1], refl_pane[3], side, .0036,
                                  overlap=.0035, outboard=.0055, top_in=.015, top_out=.020,
                                  below=.004, front=.0026, back=.0026)
        c.bevel(c.mesh("K-14A glass ear", ear_v, ear_f, "black"), .0009)
        # Cast head cheek under each ear, outboard of the collimator rim (r 0.030), carrying
        # the glass foot down onto the gyro body top (z 0.346)
        foot = [ear_v[k] for k in (0, 1, 4, 5)]
        cheek_x0, cheek_x1 = .040, max(abs(p[0]) for p in ear_v) + .001
        cheek_y0, cheek_y1 = min(p[1] for p in foot) - .001, .505
        cheek_z1 = max(p[2] for p in foot) + .001
        c.box("K-14A glass cheek", (side * (cheek_x0 + cheek_x1) * .5, (cheek_y0 + cheek_y1) * .5,
                                    (.344 + cheek_z1) * .5),
              (cheek_x1 - cheek_x0, cheek_y1 - cheek_y0, cheek_z1 - .344), "black", .0025)
        out_c = [sum(ear_v[k][i] for k in (4, 5, 6, 7)) / 4 for i in range(3)]
        c.disk("K-14A ear screw", (out_c[0] + side * .001, out_c[1], out_c[2]), .0021, .002, "steel", 10, (1, 0, 0))


# ---------------------------------------------------------------------------
# Port & Starboard USAAF Consoles (Tucked cleanly AT/BELOW Canopy Sill!)
# ---------------------------------------------------------------------------


def build_consoles(c: P47ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    sill_table = ext["sill_table"]

    def wall_anchor_x(side: int, y: float, z: float) -> float:
        sx, _, _ = canopy_sill_and_top(y, sill_table)
        ox = fuselage_outer_x(y, max(-0.42, min(0.04, z)), fuse_bvh)
        return side * min(sx - 0.008, ox - 0.025, 0.362)

    # ==================== PORT CONSOLE (-X, BELOW SILL z <= +0.026!) ====================

    # 1. Continuous Sloped Port Console Shelf anchored firmly to fuselage sidewall
    c.box("Port console structure", (-.304, .030, -.068), (.114, .820, .148), "ddg", .008)
    for my in (-.30, -.05, .20, .38):
        c.rod("Port console wall strut", (-.304, my, -.068), (wall_anchor_x(-1, my, -.068), my, -.068), .009, "paint", 10)
        c.rod("Port console lower knee brace", (-.252, my, -.138), (wall_anchor_x(-1, my, -.240), my, -.240), .008, "chromate", 10)

    # 2. Wide Republic P-47 Throttle Quadrant (Linked Throttle, Turbosupercharger Boost, Prop, Mixture!)
    qx, qy, qz = -.292, .200, .016
    quad_parts = [
        c.box("P-47 throttle quadrant housing", (qx, qy, qz), (.118, .258, .036), "antiglare", .006),
        c.box("Quadrant alloy gate plate", (qx, qy, qz + .019), (.108, .220, .006), "steel", .0015),
    ]
    c.placard_console("Power", qx + .004, qy + .104, qz + .024, .104, .028, side=-1, slope_deg=0.0, along_y=False)

    # Four authentic P-47D levers: Throttle, Turbosupercharger Boost (interlocked!), Prop RPM, Mixture
    lever_specs = (
        (-.330, .238, .148, "black", "Throttle"),
        (-.302, .212, .134, "alloy", "TurboBoost"),
        (-.274, .184, .122, "black", "PropPitch"),
        (-.248, .156, .106, "red", "Mixture"),
    )
    for lx, ly_tip, lz_tip, grip_mat, lname in lever_specs:
        quad_parts.append(c.box("Quadrant lever slot", (lx, qy - .010, qz + .022), (.010, .156, .007), "black", .0015))
        quad_parts.append(c.tube(f"{lname} lever arm", [
            (lx, qy - .008, qz + .008), (lx, qy + .002, qz + .064), (lx, ly_tip, lz_tip),
        ], .0060, "steel", 3))
        if lname == "Throttle":
            quad_parts.append(c.rod("Throttle grip cylinder", (lx - .022, ly_tip, lz_tip), (lx + .020, ly_tip, lz_tip), .0130, "rubber", 22))
            quad_parts.append(c.disk("Throttle grip cap", (lx + .022, ly_tip, lz_tip), .0115, .005, "alloy", 16, (1, 0, 0)))
            quad_parts.append(c.disk("Throttle PTT button", (lx - .024, ly_tip, lz_tip), .0055, .005, "red", 12, (1, 0, 0)))
        elif lname == "TurboBoost":
            # Signature P-47 Turbosupercharger Boost cylindrical/T grip + interlock coupling rod to Throttle!
            quad_parts.append(c.rod("Turbo boost grip", (lx - .018, ly_tip, lz_tip), (lx + .018, ly_tip, lz_tip), .0110, "alloy", 20))
            quad_parts.append(c.disk("Turbo interlock collar", (lx, ly_tip - .008, lz_tip - .028), .0095, .012, "brass", 16, (0, 0, 1)))
        elif lname == "PropPitch":
            quad_parts.append(c.knob_sculpted("Prop RPM knob", lx, ly_tip, lz_tip, .011, .014, .011, "black"))
            quad_parts.append(c.disk("Prop knob inlay", (lx, ly_tip - .012, lz_tip), .005, .004, "alloy", 12, (0, 1, 0)))
        else:
            quad_parts.append(c.box("Mixture notched grip", (lx, ly_tip, lz_tip), (.020, .024, .016), "red", .005))

    # Signature P-47 Throttle-to-Turbosupercharger mechanical interlock coupling bar!
    quad_parts.append(c.rod("Throttle-turbo interlock bar", (-.330, .225, .106), (-.302, .204, .106), .0050, "brass", 12))
    # Inboard friction lock star-wheel on quadrant side
    quad_parts.append(c.rod("Quadrant friction spindle", (qx, qy, qz - .015), (-.222, qy, qz - .015), .007, "steel", 14))
    quad_parts.append(c.disk("Quadrant friction wheel", (-.220, qy, qz - .015), .022, .012, "black", 24, (1, 0, 0)))
    join_meshes("P-47 throttle quadrant", quad_parts, c.group)

    # 3. Port Landing Gear & Wing Flap Selector Controls (forward-port shelf, y = +0.34..+0.42)
    fg_x, fg_y, fg_z = -.278, .382, -.026
    fg_parts = [
        c.box("Gear and flap selector box", (fg_x, fg_y, fg_z), (.092, .112, .078), "antiglare", .006),
        c.rod("Gear selector wall mount", (fg_x, fg_y, fg_z), (wall_anchor_x(-1, fg_y, fg_z), fg_y, fg_z), .008, "paint", 10),
        # Landing Gear Handle with authentic USAAF wheel-shaped rubber knob!
        c.tube("Landing gear handle shaft", [(-.252, .405, -.018), (-.236, .392, .036), (-.222, .385, .074)], .0062, "steel", 3),
        c.disk("Landing gear wheel knob", (-.216, .385, .078), .018, .012, "rubber", 22, (1, 0, 0)),
        c.disk("Landing gear hub inlay", (-.210, .385, .078), .008, .005, "alloy", 14, (1, 0, 0)),
        # Wing Flap Handle with airfoil-shaped grip!
        c.tube("Wing flap lever shaft", [(-.296, .358, -.018), (-.290, .348, .028), (-.284, .342, .058)], .0055, "steel", 3),
        c.box("Wing flap airfoil grip", (-.284, .342, .064), (.024, .034, .009), "black", .003),
    ]
    join_meshes("Gear and flap selector", fg_parts, c.group)
    c.placard_console("FlapGear", fg_x + .004, fg_y + .032, fg_z + .042, .084, .024, side=-1, slope_deg=0.0, along_y=False)

    # 4. Aft Port Trim Pedestal (Vertical Elevator Trim Wheel + Rudder & Aileron Fluted Trim Knobs)
    tx, ty, tz = -.294, -.125, .006
    c.box("Trim pedestal housing", (tx, ty, tz), (.106, .248, .034), "antiglare", .006)
    c.placard_console("Trim", tx + .035, ty + .011, tz + .020, .088, .0255, side=-1, slope_deg=0.0, along_y=True)
    # Rudder & Aileron fluted rotary trim knobs on top deck
    for kx, ky, kr in ((-.306, -.072, .027), (-.306, -.156, .027)):
        c.disk("Trim rotary wheel", (kx, ky, tz + .024), kr, .016, "black", 28, (0, 0, 1))
        c.disk("Trim center cap", (kx, ky, tz + .033), .009, .004, "alloy", 14, (0, 0, 1))
        for k in range(10):
            a = math.tau * k / 10.0
            c.disk("Trim rim flute", (kx + kr * .92 * math.cos(a), ky + kr * .92 * math.sin(a), tz + .024),
                   .0036, .016, "black", 6, (0, 0, 1))
    # Large vertical Elevator Trim wheel on inboard console wall
    ew_x, ew_y, ew_z, ew_r = -.236, -.105, -.058, .052
    ew_pts = [(ew_x, ew_y + ew_r * math.cos(math.tau * i / 28), ew_z + ew_r * math.sin(math.tau * i / 28)) for i in range(29)]
    c.tube("Elevator trim wheel rim", ew_pts, .0080, "black", 2)
    c.rod("Elevator trim axle", (tx, ew_y, ew_z), (ew_x + .012, ew_y, ew_z), .010, "steel", 14)
    for k in range(4):
        a = math.tau * k / 4.0
        c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z),
              (ew_x, ew_y + ew_r * math.cos(a), ew_z + ew_r * math.sin(a)), .0042, "steel", 8)

    # Port Aft Map & Document Case + Red Emergency Canopy Release T-Handle tucked neatly under sill
    c.box("Port leather map case", (-.312, -.325, -.045), (.068, .135, .130), "leather", .012)
    c.box("Canopy emergency bracket", (-.342, .020, .022), (.024, .078, .020), "ddg", .003)
    c.rod("Canopy emergency pull shaft", (-.334, .020, .022), (-.310, .020, .026), .0045, "steel", 10)
    c.rod("Canopy emergency T-handle", (-.310, -.016, .026), (-.310, .056, .026), .0075, "red", 14)

    # ==================== STARBOARD CONSOLE (+X, BELOW SILL z <= +0.026!) ====================

    # 1. Continuous Sloped Starboard Console Shelf anchored firmly to fuselage sidewall
    c.box("Starboard console structure", (.304, .030, -.068), (.114, .820, .148), "ddg", .008)
    for my in (-.30, -.05, .20, .38):
        c.rod("Starboard console wall strut", (.304, my, -.068), (wall_anchor_x(1, my, -.068), my, -.068), .009, "paint", 10)
        c.rod("Starboard console lower brace", (.252, my, -.138), (wall_anchor_x(1, my, -.240), my, -.240), .008, "chromate", 10)

    # 2. Forward Starboard: Type A-12 Demand Oxygen Regulator + Gauge + Corrugated Breathing Hose
    ox_x, ox_y, ox_z = .296, .315, .016
    oxy_parts = [
        c.box("A-12 oxygen regulator body", (ox_x, ox_y, ox_z), (.092, .118, .078), "blue", .009),
        c.rod("Oxygen wall mount", (ox_x, ox_y, ox_z), (wall_anchor_x(1, ox_y, ox_z), ox_y, ox_z), .008, "paint", 10),
        # Corrugated black rubber breathing hose draping cleanly along starboard console!
        c.tube("A-12 corrugated oxygen hose", [
            (ox_x - .015, ox_y - .040, ox_z - .012),
            (.236, .185, -.018),
            (.232, .010, -.042),
            (.242, -.180, -.038),
            (.275, -.380, -.012),
        ], .0115, "rubber", 4),
    ]
    join_meshes("A-12 oxygen regulator", oxy_parts, c.group)
    c.placard_side("OxygenReg", ox_x - .048, ox_y, ox_z + .014, .092, .028, normal_x=-1.0)
    # Tilted circular Oxygen pressure/flow gauge facing pilot eye
    og_n = Vector((-.55, -.42, .72)).normalized()
    og_up = Vector((0.0, .84, .54)).normalized()
    og_ctr = Vector((ox_x - .008, ox_y + .005, ox_z + .044))
    c.disk("Oxygen gauge bezel", tuple(og_ctr), .024, .010, "black", 24, tuple(og_n))
    c.face_oriented("Oxygen regulator dial", tuple(og_ctr + og_n * .0055), .021, og_n, og_up, "Oxygen")
    c.covers.append(c.disk("Oxygen gauge glass", tuple(og_ctr + og_n * .0072), .020, .001, "glass", 20, tuple(og_n)))
    # Auto-mix lever + red emergency bypass valve wheel
    c.disk("Oxygen emergency valve", (ox_x - .048, ox_y + .028, ox_z - .018), .014, .009, "red", 18, (1, 0, 0))
    c.rod("Oxygen auto-mix lever", (ox_x - .046, ox_y - .026, ox_z - .016), (ox_x - .064, ox_y - .026, ox_z - .004), .0035, "yellow", 10)

    # 3. Mid Starboard: Banked USAAF Electrical Switch & Klixon Circuit-Breaker Panel (angled 18 deg inward!)
    ex, ey, ez = .296, .095, .016
    slope = 18.0
    rot_s = (0.0, -math.radians(slope), 0.0)
    c.box("Electrical switch and breaker box", (ex, ey, ez), (.104, .236, .042), "antiglare", .006, rotation=rot_s)
    c.placard_console("Electrical", ex - .006, ey + .092, ez + .024, .094, .024, side=1, slope_deg=slope, along_y=False)

    cs, ss = math.cos(math.radians(slope)), math.sin(math.radians(slope))
    n_s = Vector((-ss, 0.0, cs))
    e_s = Vector((cs, 0.0, ss))
    # Row of 5 guarded USAAF toggle switches + Row of 5 white-collared Klixon push-pull circuit breakers!
    for i in range(5):
        sy = ey + .052 - i * .032
        # Inboard column: toggle switches with hex bezels + metallic U-guards
        p_sw = Vector((ex, sy, ez)) - e_s * .022 + n_s * .022
        c.disk("Switch hex bezel", tuple(p_sw), .0068, .005, "steel", 6, tuple(n_s))
        c.rod("Electrical toggle switch", tuple(p_sw + n_s * .002),
              tuple(p_sw + n_s * .022 + Vector((0, -.005, 0))), .0028, "red" if i == 0 else "alloy", 10)
        if i in (0, 1):
            g1 = p_sw - e_s * .009 - Vector((0, .007, 0))
            g2 = g1 + n_s * .018
            g3 = g2 + Vector((0, .014, 0))
            g4 = g1 + Vector((0, .014, 0))
            c.tube("Switch safety guard", [tuple(g1), tuple(g2), tuple(g3), tuple(g4)], .0016, "steel", 2)
        # Outboard column: Klixon push-pull circuit breaker buttons (dark body + white/cream collar)
        p_cb = Vector((ex, sy, ez)) + e_s * .022 + n_s * .022
        c.disk("Circuit breaker collar", tuple(p_cb), .0072, .006, "ink", 14, tuple(n_s))
        c.disk("Circuit breaker button", tuple(p_cb + n_s * .005), .0050, .007, "black", 14, tuple(n_s))
    # Cockpit fluorescent dimmer rheostat knob on inboard face of switch box
    c.disk("Cockpit dimmer rheostat", (ex - .054, ey + .042, ez - .002), .013, .012, "black", 18, (1, 0, 0))

    # 4. Aft Starboard: SCR-522-A VHF Radio Control Box (y = -0.125, clearly visible in starboard console view!)
    rx, ry, rz = .296, -.125, .022
    rad_parts = [
        c.box("SCR-522 radio controller box", (rx, ry, rz), (.098, .158, .052), "antiglare", .006),
        c.rod("Radio box wall mount", (rx, ry, rz), (wall_anchor_x(1, ry, rz), ry, rz), .008, "paint", 10),
        c.tube("SCR-522 audio cable", [
            (rx + .010, ry - .072, rz - .012), (rx + .020, -.340, -.045), (rx + .012, -.520, -.020),
        ], .0048, "rubber", 3),
    ]
    join_meshes("SCR-522 radio unit", rad_parts, c.group)
    c.placard_console("Radio", rx - .004, ry + .046, rz + .029, .086, .026, side=1, slope_deg=0.0, along_y=True)
    # 4 VHF preset channel buttons (A, B, C, D) + red OFF button + volume/T-R-REM rotary selector
    for i in range(5):
        py = ry + .008 - i * .018
        c.disk("Radio preset collar", (rx - .016, py, rz + .028), .0062, .005, "steel", 12, (0, 0, 1))
        c.disk("Radio preset button", (rx - .016, py, rz + .033), .0044, .006, "red" if i == 4 else "black", 12, (0, 0, 1))
    c.disk("Radio volume knob", (rx + .024, ry - .022, rz + .031), .011, .012, "black", 16, (0, 0, 1))
    c.disk("Radio transmit lamp", (rx + .024, ry + .008, rz + .029), .0045, .005, "red", 12, (0, 0, 1))

    # 5. Starboard Hydraulic Hand Pump (lower starboard wall, neatly below switch console)
    c.rod("Hydraulic hand pump cylinder", (.292, -.110, -.255), (.276, .045, -.148), .014, "steel", 16)
    c.rod("Hydraulic pump handle", (.276, .045, -.148), (.262, .115, -.058), .008, "alloy", 12)
    c.knob_sculpted("Hydraulic pump grip", .260, .120, -.052, .012, .012, .012, "black")

    # 6. Starboard Manual Canopy Hand Crank & Gearbox tucked cleanly under canopy sill (y = -0.028)!
    sx_cr, _, _ = canopy_sill_and_top(-.028, sill_table)
    cr_parts = [
        c.box("Canopy crank gearbox", (.336, -.028, .012), (.048, .072, .044), "ddg", .004),
        c.rod("Canopy crank wall mount", (.336, -.028, .024), (sx_cr - .006, -.028, .024), .009, "paint", 10),
        c.rod("Canopy crank shaft", (.332, -.028, .024), (.308, -.028, .024), .006, "steel", 12),
        c.strip("Canopy crank arm", (.308, -.028, .024), (.308, -.062, .054), .008, .010, "alloy"),
        c.rod("Canopy crank knob", (.308, -.062, .054), (.284, -.062, .054), .0075, "black", 14),
    ]
    join_meshes("Canopy crank assembly", cr_parts, c.group)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: P47ShowcaseCockpit, ext: dict) -> None:
    sill_table = ext["sill_table"]
    rings = []
    for y in (-1.02, -.62, -.20, .22, .56, .84):
        sx, sz, _ = canopy_sill_and_top(y, sill_table)
        ox = min(sx - 0.012, 0.365)
        rings.append([
            (ox, y, sz), (.94 * ox, y, -.14), (.62 * ox, y, -.42),
            (-.62 * ox, y, -.42), (-.94 * ox, y, -.14), (-ox, y, sz),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", PANEL_XZ, PANEL_Y + .018, .010, "frame", 0,
                          tilt_slope=PANEL_TILT_SLOPE, z_ref=PANEL_Z_REF))
    c.live.append(c.plate("CabinShadowHeadPlate", ARMOUR_XZ, -.556, .011, "frame", 0,
                          tilt_slope=-0.09, z_ref=0.15))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="p47d_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "p47d_cockpit_atlas.png")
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
            for key in ("crinkle", "ddg", "intgreen", "floor", "canvas", "rubber")
        }

        c = P47ShowcaseCockpit(atlas_path, surface_maps, str(tmp_dir / "k14_pad_stencil.png"))
        build_tub_and_cabin(c, ext)
        build_canopy(c, ext)
        build_panel_and_sight(c)
        build_consoles(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_p47d_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        from gunsight_geometry import paint_no_hand_hold
        paint_no_hand_hold(_load_pil_font).save(gargs.gen_maps_dir / "k14_pad_stencil.png")
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/p47d-25/model/p47d-25_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/p47d-25/model/p47d-25_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
