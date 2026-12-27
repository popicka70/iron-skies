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
    from mathutils import Matrix, Vector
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
# 23 dials + 12 placards + K-14 arcs fit the 7-column atlas.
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
    "Turn": ("BANK & TURN", "L              R", (), (), 1),
    "Direction": ("", "", (), (), 1),
    "Compass": (
        "", "",
        ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"),
        tuple(range(0, 360, 30)),
        3,
    ),
    # AN 01-65BC-1A Fig. 37 item 5: separate Turn Indicator alongside the Bank & Turn indicator.
    "TurnIndicator": (
        "TURN INDICATOR", "L / R",
        ("L", "", "0", "", "R"),
        (-65, -32.5, 0, 32.5, 65),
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
    # AN 01-65BC-1A Fig. 37 item 26: one combined Engine Gage Unit (oil temp, fuel & oil pressure).
    "EngineGage": (
        "ENGINE GAGE", "OIL °C  ·  PSI",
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
    "Oxygen": (
        "OXYGEN", "P.S.I. x100",
        (0, 1, 2, 3, 4, 5),
        (-135, -81, -27, 27, 81, 135),
        5,
    ),
}

P47_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(96, 146, (198, 46, 36))],  # Vne ~500 MPH IAS
    "Rpm": [(9, 27, (56, 148, 64)), (27, 39, (214, 166, 42)), (39, 135, (198, 46, 36))],  # 2400..2700..2900+
    "Boost": [(-50, 27, (56, 148, 64)), (27, 73, (214, 166, 42)), (73, 135, (198, 46, 36))],  # 32..52..64+ inHg
    "EngineGage": [(-45, 56, (56, 148, 64)), (56, 90, (214, 166, 42)), (90, 135, (198, 46, 36))],
    "Fuel": [(-135, -100, (198, 46, 36))],
    "HeadTemp": [(-19, 43, (56, 148, 64)), (43, 66, (214, 166, 42)), (66, 135, (198, 46, 36))],
    "Turbo": [(31, 73, (56, 148, 64)), (73, 98, (214, 166, 42)), (98, 135, (198, 46, 36))],  # 22,500 RPM redline
    "Hydraulic": [(-27, 27, (56, 148, 64))],
    "Suction": [(-35, -15, (56, 148, 64))],
    "WaterInj": [(0, 68, (56, 148, 64))],
    "Oxygen": [(-135, -100, (198, 46, 36)), (-45, 135, (58, 138, 186))],
}

P47_LUMINOUS = {
    "Airspeed", "Altitude", "AltitudeThousands", "Horizon", "Climb", "Turn",
    "Direction", "Compass", "TurnIndicator", "Rpm", "Boost", "Turbo", "Clock",
}

P47_AN_CODES: dict[str, str] = {
    "Airspeed": "AN 5736-1",
    "Altitude": "AN 5760-4B",
    "Climb": "AN 5825-1",
    "Turn": "AN 5820-1",
    "Rpm": "AN 5530-2",
    "Boost": "AN 5770-2",
    "EngineGage": "AN 5795-6 · 5771-1/2",
    "Fuel": "AN 5772-4",
    "HeadTemp": "AN 5546-1",
    "Turbo": "AN 5531-1",
    "Hydraulic": "AN 5771-4",
    "Suction": "AN 5771-3",
    "WaterInj": "AN 5771-6",
    "Oxygen": "AN 6021-1A",
}

P47_STATIC_POINTERS: dict[str, float] = {
    "TurnIndicator": 0.0,
    "HeadTemp": 18.0,     # ~200 C cruise
    "Turbo": 22.0,        # ~15,000 RPM cruise
    "Hydraulic": 0.0,     # 1000 PSI
    "Suction": -24.0,     # 4.1 in Hg
    "Carb": -12.0,        # +15 C
    "WaterInj": 28.0,     # 24 PSI armed
    "Oxygen": 62.0,       # ~365 PSI
}

# Crisp USAAF etched data & control placards: (line1, line2, aspect_w_over_h, style)
P47_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "K14Switch": ("FIXED · FIXED & GYRO · GYRO", "DIM     ·     BRIGHT", 3.4, "dark"),
    "Gear": ("LANDING GEAR", "DN   ·   UP   ·   DN", 4.4, "dark"),
    "Power": ("THROTTLE · BOOST · PROP · MIX", "INTERLOCK   ·   FRICTION", 3.6, "dark"),
    "Coolers": ("OIL COOLER · INTERCOOLER", "OPEN   ·   NEUT   ·   CLOSE", 3.6, "dark"),
    "Trim": ("TRIM TABS", "ELEV  ·  RUDDER  ·  AIL", 3.4, "dark"),
    "FlapGear": ("GEAR   &   WING FLAPS", "UP  ·  NEUT  ·  DOWN", 3.4, "dark"),
    "Armament": ("8×.50 CAL  ·  DIVE FLAPS", "GUNS  ·  CAM  ·  BOMBS", 3.77, "dark"),
    "Ignition": ("MAGNETO SWITCH", "OFF  ·  R  ·  L  ·  BOTH", 3.4, "dark"),
    "FuelSelector": ("FUEL SELECTOR", "MAIN · AUX · EXT · OFF", 3.4, "yellow"),
    "Electrical": ("SWITCHES & BREAKERS", "BAT · GEN · PITOT · LIGHTS", 3.92, "dark"),
    "Radio": ("SCR-522-A  V.H.F.", "A    B    C    D    OFF", 3.2, "dark"),
    "OxygenReg": ("TYPE A-12 OXYGEN", "AUTO-MIX  ·  100% EMERG", 3.0, "dark"),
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

        elif name == "EngineGage":
            # Inner static pressure pointers: oil ~80 psi (38 deg on 0-125 scale) and fuel ~17 psi (48 deg on 0-25 scale).
            for pa, r_tip, r_tail in ((38.0, 122, 26), (48.0, 92, 22)):
                px1, py1 = dial_pt(pa, r_tip)
                px0, py0 = dial_pt(pa + 180, r_tail)
                draw.line((px0, py0, px1, py1), fill=muted, width=6)
            draw.text((c - 66, c + 88), "OIL", font=fonts[16], fill=muted, anchor="mm")
            draw.text((c + 66, c + 88), "FUEL", font=fonts[16], fill=muted, anchor="mm")
            draw.arc((c - 128, c - 128, c + 128, c + 128), -135 - 90, 135 - 90, fill=muted, width=3)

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
            "red": (118, 28, 22),
            "yellow": (136, 106, 24),
            "blue": (30, 56, 78),
        }
        fg_map = {
            "dark": ((228, 226, 206), (176, 178, 164), (88, 92, 82)),
            "red": ((242, 236, 224), (220, 200, 188), (176, 152, 140)),
            "yellow": ((18, 18, 16), (34, 30, 20), (50, 44, 26)),
            "blue": ((230, 234, 238), (186, 204, 218), (112, 134, 150)),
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
        nx, ny = -dx, dy  # OpenGL: green points up, array rows run down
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

    can_names = tuple(n for n in ("Canopy", "CanopyHoodGlass") if bpy.data.objects.get(n) is not None)
    can_pts: list[Vector] = []
    for cname in can_names:
        cobj = bpy.data.objects[cname]
        mw = cobj.matrix_world
        can_pts.extend(mw @ v.co for v in cobj.data.vertices)
    # Record exact sill (x, z) and crown z along a clean uniform Y grid across the canopy,
    # filtering sill vertices to z < 0.16 so intermediate vertices on the sloped front flat
    # armoured pane NEVER corrupt sill_z!
    y_min_can = min(p.y for p in can_pts)
    y_max_can = max(p.y for p in can_pts)
    sill_table = []
    n_st = 96
    for i_st in range(n_st + 1):
        y_st = y_min_can + (y_max_can - y_min_can) * i_st / n_st
        band = [p for p in can_pts if abs(p.y - y_st) < 0.022]
        if not band:
            continue
        low_band = [p for p in band if p.z < 0.165]
        sill_pool = low_band if low_band else band
        sill_z = min(p.z for p in sill_pool)
        # Exclude lower apron vertices tucked below fuselage sill (z < 0.055)
        sill_edge = [p for p in sill_pool if 0.055 <= p.z <= max(0.115, sill_z + 0.030)]
        if not sill_edge:
            sill_edge = sill_pool
        sill_z_clean = min(p.z for p in sill_edge)
        sill_x = max(abs(p.x) for p in sill_edge)
        top_z = max(p.z for p in band)
        sill_table.append((y_st, sill_x, sill_z_clean, top_z))

    hull_names = ("FuselageFront", "FuselageCenter", "FuselageRear") + can_names + tuple(
        n for n in ("CanopyHoodFrame", "WindscreenFrame") if bpy.data.objects.get(n) is not None
    )
    return {
        "canopy_bvh": make_bvh(can_names),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(hull_names),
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
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float]]] = []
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
            "chromate": material("P47ZincChromate", (.16, .19, .055), .56, .12),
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
        self.box(f"{key} backing", (x, y + .0025, z), (w + .003, .0035, h + .003), "frame", .0008,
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
            bx_w, by_w = h_read + .003, w_read + .003
        else:
            u_dir, v_dir = e_x, e_y
            bx_w, by_w = w_read + .003, h_read + .003
        ctr = Vector((x, y, z))
        rot_y = -side * math.radians(slope_deg)
        self.box(f"{key} backing", tuple(ctr - n_vec * .0016), (bx_w, by_w, .0032), "frame", .0007,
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
        self.box(f"{key} plate", (x - nx * .0022, y, z), (.0036, len_y + .003, h_z + .003), "frame", .0008)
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

        animated_nodes: list[bpy.types.Object] = []
        for node_name, parts, pivot in self.animated_specs:
            pivot_vec = Vector(pivot)
            for p_obj in parts:
                if not p_obj.matrix_world.is_identity:
                    p_obj.data.transform(p_obj.matrix_world)
                    p_obj.matrix_world = Matrix.Identity(4)
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            bpy.context.view_layer.objects.active = joined
            for mod in list(joined.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            mw = joined.matrix_world.copy()
            for v in joined.data.vertices:
                v.co = (mw @ v.co) - pivot_vec
            joined.matrix_world.identity()
            joined.location = pivot_vec
            self._assign_cubic_uvs(joined)
            self.live.append(joined)
            animated_nodes.append(joined)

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
        for anim_obj in animated_nodes:
            bake_contact_ao(anim_obj)
            self._bake_vertex_ao(anim_obj)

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

# Main instrument panel at y = +0.520, raised +50 mm to z = [-0.140, +0.292] matching raised
# eye_z = 0.455 m and AN 01-65BC-1A Fig. 37 P-47D-25 coaming line while clearing rudder pedals.
PANEL_Y = 0.520
PANEL_TILT_SLOPE = 0.18  # Tilt ~10 deg forward at top so front face normal aims toward eye (0, -0.06, 0.455)!
PANEL_Z_REF = 0.080

PANEL_XZ = [
    (-.288, -.140), (.288, -.140), (.318, -.035), (.324, .065),
    (.306, .165), (.252, .232), (.172, .274), (.086, .292),
    (-.086, .292), (-.172, .274), (-.252, .232), (-.306, .165),
    (-.324, .065), (-.318, -.035),
]

# Aft sloping pilot armour plate behind seat (y = -0.545, raised +25 mm cleanly below bubble canopy)
ARMOUR_XZ = [
    (-.245, -.280), (.245, -.280), (.236, .165), (.204, .405),
    (.142, .560), (-.142, .560), (-.204, .405), (-.236, .165),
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

    # Span y in [-1.060, +0.990] tightly inside Canopy [-1.240, +1.008] & FuselageCenter [-1.340, +1.120]!
    ys = [-1.060 + i * (0.990 - (-1.060)) / 48 for i in range(49)]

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

    # Forward firewall bulkhead (y = +0.974) & aft fuselage closure bulkhead (y = -1.045)
    fwd_ring = tub_ring(0.978)
    c.plate("Forward engine firewall", [(p[0] * 0.96, p[2]) for p in fwd_ring], 0.968, .016, "ddg", .002)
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
    c.box("Floor central keel beam", (0.0, 0.050, -0.414), (.084, 1.24, .018), "paint", .003)
    for side in (-1, 1):
        # Twin scuffed aluminum heel slide plates ahead of stick
        c.box("Aluminum heel plate", (side * .138, .290, -0.412), (.115, .440, .009), "alloy", .002)
        for k in range(8):
            c.box("Tread serration", (side * .138, .100 + k * .054, -0.406), (.092, .009, .004), "rubber", .0008)
        # Riveted Interior Green floor edge angles (no bright yellow floor stripes)
        c.box("Floor edge stiffener", (side * .288, .060, -0.410), (.028, 1.30, .016), "paint", .002)
        for i in range(9):
            c.rivet("Floor edge rivet", (side * .288, -.50 + i * .14, -0.401), (0, 0, 1), .0026, "zinc")

    # Forward Anti-Glare Coaming Deck sealing y in [+0.505, +0.990] edge-to-edge under windscreen!
    cowl_ys = [0.505 + i * (0.990 - 0.505) / 18.0 for i in range(19)]
    cowl_rings = []
    for cy in cowl_ys:
        sx, sz, tz = canopy_sill_and_top(cy, sill_table)
        w_out = min(sx - 0.004, 0.356)
        t_f = max(0.0, (cy - 0.556) / (0.990 - 0.556))
        # Crown slopes smoothly from raised panel brow (0.295 at y<=0.556) to windscreen foot (0.115 at y=0.990)
        center_z = 0.295 * (1.0 - t_f) + 0.115 * t_f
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

    # Forward side cheek gussets closing the gap between main panel and inner liner!
    for side in (-1, 1):
        cheek_verts = []
        cheek_zs = [-0.140, -0.048, 0.045, 0.145, 0.235]
        for z_c in cheek_zs:
            cy = panel_y_at(z_c)
            wx = tub_wall_x(cy, min(z_c, 0.04), inset=0.024) + 0.002
            can_x = canopy_outer_x(cy, z_c, can_bvh) if z_c > 0.06 else None
            if can_x is not None:
                wx = min(wx, can_x - 0.012)
            px = min(wx - 0.028, 0.268 if z_c < 0.14 else 0.205)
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
        for z_lon, rad, m_key in ((0.022, 0.008, "ddg"), (-0.165, 0.0085, "paint"), (-0.355, 0.009, "paint")):
            pts_l = [(side * (tub_wall_x(y, z_lon, inset=0.024) - 0.016), y, z_lon) for y in frame_ys]
            c.tube("Fuselage longeron", pts_l, rad, m_key, 3)

        # Horizontal Dull Dark Green sill coaming extending full length to windscreen foot (seals forward sill!)
        sill_in, sill_out = [], []
        sill_ys = [-0.900 + i * (0.990 - (-0.900)) / 46 for i in range(47)]
        for y in sill_ys:
            sx, sz, _ = canopy_sill_and_top(y, sill_table)
            x_out = min(sx - 0.003, tub_wall_x(y, sz, inset=0.012))
            x_in = x_out - 0.030
            sill_in.append((side * x_in, y, sz - 0.010))
            sill_out.append((side * x_out, y, sz + 0.001))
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
        # Diagonal armour support struts anchored cleanly into armour backplate & aft turtledeck
        _, sz_strut, _ = canopy_sill_and_top(-.840, sill_table)
        c.strip("Armour side strut", (side * .180, -.556, .410), (side * .235, -.840, sz_strut + .004), .024, .020, "steel")
        # Horizontal mounting gussets tying armour plate into sidewall frames
        wx = tub_wall_x(-.545, .020, inset=0.022)
        c.strip("Armour wall gusset", (side * .225, -.540, .015), (side * wx, -.540, .015), .024, .028, "ddg")
        for z_b in (-.160, .020, .200, .360, .465):
            yb = -.545 + (z_b - 0.15) * (-0.09) + .022
            c.disk("Armour hex bolt", (side * .190, yb, z_b), .0055, .005, "zinc", 6)

    # Contoured dark leather pilot headrest pad on upper armour plate (aligned to eye z=+0.455)
    c.box("Headrest backing plate", (0.0, -.548, .455), (.182, .012, .112), "ddg", .003, (.09, 0, 0))
    c.box("Leather headrest", (0.0, -.514, .455), (.172, .064, .102), "leather", .024, (.09, 0, 0), smooth=True)

    # Seat vertical adjustment tracks, Interior Green stamped bucket pan & olive canvas cushions
    for side in (-1, 1):
        c.rod("Seat vertical guide rail", (side * .198, -.522, -.415), (side * .198, -.522, .275), .011, "steel", 14)
        c.box("Seat rail floor foot", (side * .198, -.495, -.408), (.038, .088, .024), "paint", .004)
    c.box("Pilot seat bucket pan", (0.0, -.315, -.275), (.404, .365, .064), "paint", .024)
    c.box("Seat olive canvas cushion", (0.0, -.310, -.228), (.348, .310, .054), "canvas", .020, smooth=True)
    c.box("Pilot seat back", (0.0, -.488, -.015), (.376, .052, .440), "paint", .022, (.11, 0, 0))
    c.box("Seat back canvas pad", (0.0, -.456, -.005), (.324, .036, .350), "canvas", .016, (.11, 0, 0), smooth=True)
    # Seat height adjustment lever on starboard side of bucket
    c.rod("Seat height lever", (.208, -.330, -.248), (.236, -.225, -.180), .0065, "steel", 10)
    c.knob_sculpted("Seat height knob", .238, -.218, -.175, .0095, .0095, .0095, "black")

    # USAAF Type B-14 Lap & Shoulder Webbing Harness + Stainless Buckle
    for side in (-1, 1):
        c.box("Seat bucket side flange", (side * .186, -.315, -.205), (.036, .330, .118), "paint", .014)
        web = [
            (side * (.085 + .040 * t), -.464 + .250 * t, .280 - .450 * t - .028 * math.sin(math.pi * t))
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
    lap_parts = [c.box("USAAF belt latch plate", (0.0, -.280, -.196), (.058, .042, .014), "alloy", .004)]
    for side in (-1, 1):
        lap_pts = [
            (side * .026, -.280, -.196),
            (side * .110, -.285, -.202),
            (side * .182, -.295, -.225),
        ]
        lap_parts.append(c.skin("Lap belt webbing", [[(x, y - .018, z), (x, y, z + .004), (x, y + .018, z)]
                                                     for x, y, z in lap_pts], "webbing", .003))
    join_meshes("USAAF lap belt assembly", lap_parts, c.group)

    # -----------------------------------------------------------------------
    # Animated Republic ControlColumn (Boot Stationary on Floor; Grip Clearly Visible!)
    # -----------------------------------------------------------------------
    c.box("Control column gimbal housing", (0.0, .195, -.404), (.142, .148, .042), "ddg", .008)
    c.box("Stick boot retainer ring", (0.0, .195, -.382), (.112, .116, .010), "alloy", .003)
    c.pleated_boot("Stick leather dust boot", 0.0, .195, -.380, -.275, .050, .022, "rubber")
    stick_parts = [
        c.tube("Republic control column", [
            (0.0, .195, -.285), (0.0, .212, -.125), (-.004, .206, +.015), (-.005, .198, +.115),
        ], .0160, "paint", 4),
    ]
    grip_rings = []
    grip_profile = [
        (-.005, .198, .092, .016, .017),
        (-.005, .196, .112, .017, .021),
        (-.005, .192, .136, .016, .023),
        (-.005, .190, .160, .017, .024),
        (-.005, .194, .182, .018, .025),
        (-.005, .200, .200, .021, .026),
        (-.005, .203, .212, .019, .023),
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
    stick_parts.append(c.mesh("Republic stick hand grip", g_verts, g_faces, "black", smooth=True))
    for k in range(4):
        stick_parts.append(c.disk("Grip finger swell", (-.005, .193 + k * .002, .126 + k * .014), .019, .0042, "black", 16, (0, .18, 1)))
    stick_parts.append(c.disk("Bomb pickle collar", (-.014, .196, .213), .0080, .0045, "steel", 14, (0, -.22, 1)))
    stick_parts.append(c.disk("Bomb pickle button", (-.014, .194, .216), .0058, .0055, "red", 14, (0, -.22, 1)))
    stick_parts.append(c.strip("Stick firing trigger", (-.005, .200, .182), (-.005, .229, .148), .0095, .0075, "steel"))
    stick_parts.append(c.tube("Trigger guard bow", [
        (-.005, .204, .192), (-.005, .240, .182), (-.005, .238, .140), (-.005, .202, .132),
    ], .0035, "steel", 3))
    c.animated_specs.append(("ControlColumn", stick_parts, (0.0, .195, -.320)))

    # -----------------------------------------------------------------------
    # Animated Curved Republic RudderPedalLeft / RudderPedalRight
    # -----------------------------------------------------------------------
    c.rod("Rudder torque crossbar", (-.255, .520, -.365), (.255, .520, -.365), .014, "steel", 18)
    for side in (-1, 1):
        px = side * .142
        c.box("Rudder crossbar pillow block", (side * .238, .520, -.392), (.030, .044, .068), "paint", .004)
        pedal_parts = [
            c.strip("Rudder pedal support arm", (px, .515, -.365), (px, .475, -.255), .022, .018, "paint"),
            c.rod("Rudder toe brake cylinder", (px, .482, -.255), (px, .525, -.362), .013, "brass", 14),
            c.plate("Curved ribbed rudder pedal", [
                (px - .046, -.335), (px + .046, -.335), (px + .050, -.230),
                (px + .034, -.195), (px - .034, -.195), (px - .050, -.230),
            ], .465, .016, "alloy", .005),
            c.tube("Toe brake stirrup", [
                (px - .042, .468, -.220), (px - .034, .432, -.215),
                (px + .034, .432, -.215), (px + .042, .468, -.220),
            ], .0055, "steel", 3),
        ]
        for k in range(7):
            pedal_parts.append(c.box("Pedal grip ridge", (px, .462, -.322 + k * .017), (.082, .009, .005), "steel", .0015))
        c.animated_specs.append((f"RudderPedal{'Left' if side < 0 else 'Right'}", pedal_parts, (px, .520, -.365)))


# ---------------------------------------------------------------------------
# Bubble Canopy Glazing, Flat Armoured Windscreen & Machined Framing (BVH-Fitted!)
# ---------------------------------------------------------------------------


def build_canopy(c: P47ShowcaseCockpit, ext: dict) -> None:
    can_bvh = ext["canopy_bvh"]
    sill_table = ext["sill_table"]

    # Shared 1:1 with build_p47d.py: authentic P-47D-25-RE bubble-top windscreen geometry
    #   - Parabolic horseshoe main bow at y = +0.580 (half_w=0.365, top_z=0.592, sill_z=0.082, exp=1.80)
    #   - 100% FLAT arch-topped armoured front pane at 41.9 deg rake (ArmoredWindscreenOptics.cs)
    #   - Straight inward-tapering mullions (0.168 m foot -> 0.104 m top) + smooth rounded upper fillets
    bow_y = 0.580
    foot_y = 1.008
    bow_top_z = 0.592
    bow_sill_z = 0.082
    bow_half_w = 0.365
    bow_exp = 1.80
    rake_deg = 41.9
    sin_a = math.sin(math.radians(rake_deg))
    cos_a = math.cos(math.radians(rake_deg))
    tan_a = math.tan(math.radians(rake_deg))

    arm_half_w_foot = 0.175
    arm_half_w_top = 0.104
    foot_drop = 0.014
    rear_y = max(sill_table[0][0] + 0.010, -1.230)

    def bow_z_at(x: float) -> float:
        u = min(1.0, abs(x) / bow_half_w)
        return bow_sill_z + (bow_top_z - bow_sill_z) * (max(0.0, 1.0 - (u ** bow_exp)) ** (1.0 / bow_exp))

    def plane_y_at(z: float) -> float:
        return bow_y + (bow_top_z - z) * tan_a

    def plane_z_at(y: float) -> float:
        return bow_top_z - (y - bow_y) / tan_a

    foot_z_center = plane_z_at(foot_y)
    z_mull_top = bow_z_at(arm_half_w_top)
    y_mull_top = plane_y_at(z_mull_top)
    z_mull_bot = foot_z_center - foot_drop
    y_mull_bot = plane_y_at(z_mull_bot)

    # Inward normal of the 100% flat 41.9-deg armoured pane (pointing aft & slightly down toward pilot)
    pane_n = Vector((0.0, -cos_a, -sin_a)).normalized()

    # 1. Exact 100% FLAT Arch-Topped Armoured Front Windscreen (`ArmourPane`)
    #    Matches exterior Canopy front pane vertex-for-vertex (0.0 mm glazing error, 0.0 mm flatness
    #    deviation, exact 41.9 deg rake, 0.0 mm gap to HoodPane at crown & QuarterPanes along mullions).
    n_arm = 17
    n_v = 9
    arm_rows: list[list[tuple[float, float, float]]] = []
    for k in range(n_v):
        tv = k / (n_v - 1)
        row = []
        for i in range(n_arm):
            u = -1.0 + 2.0 * i / (n_arm - 1)
            x_bot = u * arm_half_w_foot
            z_bot = foot_z_center - foot_drop * (u * u)
            y_bot = plane_y_at(z_bot)
            x_top = u * arm_half_w_top
            z_top = bow_z_at(x_top)
            y_top = plane_y_at(z_top)
            row.append((
                x_bot + (x_top - x_bot) * tv,
                y_bot + (y_top - y_bot) * tv,
                z_bot + (z_top - z_bot) * tv,
            ))
        arm_rows.append(row)
    c.live.append(c.skin("ArmourPane", arm_rows, "glass", smooth=False))

    # Build the authentic P-47D smooth C1-continuous arch-topped inner daylight perimeter on plane P:
    #   bottom-right -> straight inward-tapering starboard mullion -> smooth R~36 mm rounded upper fillet
    #   -> smooth domed top arch nestled concentrically inside fore_bow -> rounded port fillet -> port mullion.
    s_bot_m = (bow_top_z - z_mull_bot) / cos_a
    s_top_m = (bow_top_z - z_mull_top) / cos_a
    dx_ds_m = (arm_half_w_foot - arm_half_w_top) / max(1e-6, s_bot_m - s_top_m)

    def _arch_u_curve(inset_x: float, s_crown: float, arch_drop: float, n_mull: int = 9, n_arch: int = 24):
        x_top_ref = arm_half_w_top - inset_x
        s_tan = s_crown + arch_drop
        x_tan = x_top_ref + dx_ds_m * (s_tan - s_top_m)
        L1 = arch_drop * 0.65
        L2 = x_tan * 0.48
        P0 = (x_tan, s_tan)
        P1 = (x_tan - dx_ds_m * L1, s_tan - L1)
        P2 = (L2, s_crown)
        P3 = (0.0, s_crown)

        def _bez(tb: float) -> tuple[float, float]:
            mt = 1.0 - tb
            return (
                mt**3 * P0[0] + 3 * mt**2 * tb * P1[0] + 3 * mt * tb**2 * P2[0] + tb**3 * P3[0],
                mt**3 * P0[1] + 3 * mt**2 * tb * P1[1] + 3 * mt * tb**2 * P2[1] + tb**3 * P3[1],
            )

        pts_xs: list[tuple[float, float]] = []
        # Starboard straight inward-tapering mullion (bottom -> upper fillet tangent)
        for k in range(n_mull):
            tk = k / (n_mull - 1)
            sk = s_bot_m + (s_tan - s_bot_m) * tk
            pts_xs.append((x_top_ref + dx_ds_m * (sk - s_top_m), sk))
        # Starboard rounded upper fillet -> domed crown arch
        half_a = n_arch // 2
        for k in range(1, half_a + 1):
            pts_xs.append(_bez(k / half_a))
        # Domed crown arch -> port rounded upper fillet
        for k in range(1, half_a + 1):
            bx, bs = _bez(1.0 - k / half_a)
            pts_xs.append((-bx, bs))
        # Port straight inward-tapering mullion (upper fillet tangent -> bottom)
        for k in range(1, n_mull):
            tk = k / (n_mull - 1)
            sk = s_tan + (s_bot_m - s_tan) * tk
            pts_xs.append((-(x_top_ref + dx_ds_m * (sk - s_top_m)), sk))

        return [(x, bow_y + s * sin_a, bow_top_z - s * cos_a) for x, s in pts_xs], _bez

    # Smooth green-tinted laminated armoured windscreen bevel perimeter following the exact arched-top opening!
    lam_u_pts, _ = _arch_u_curve(inset_x=0.011, s_crown=0.036, arch_drop=0.088, n_mull=8, n_arch=24)
    lam_bot_pts = [
        (
            (-arm_half_w_foot + 0.011) + 2.0 * (arm_half_w_foot - 0.011) * i / 12.0,
            plane_y_at(foot_z_center - foot_drop * ((-1.0 + 2.0 * i / 12.0) ** 2) + 0.008),
            foot_z_center - foot_drop * ((-1.0 + 2.0 * i / 12.0) ** 2) + 0.008,
        )
        for i in range(1, 12)
    ]
    lam_loop = [Vector(p) for p in lam_u_pts] + [Vector(p) for p in lam_bot_pts]
    ws_mid = Vector((0.0, plane_y_at(0.38), 0.38))
    outer_glass = [v + pane_n * 0.002 for v in lam_loop]
    inner_glass = [p + pane_n * 0.020 + (ws_mid - p).normalized() * 0.003 for p in outer_glass]
    n_p = len(lam_loop)
    c.mesh("Armour laminated edge", [*outer_glass, *inner_glass],
           [(i, (i + 1) % n_p, (i + 1) % n_p + n_p, i + n_p) for i in range(n_p)], "armour_edge", smooth=True)

    # Continuous arch-topped clamping frame (`Windscreen armour rebate*` in TOML!):
    # Sweeps cleanly along the straight inward-tapering mullions, smooth R~36 mm rounded upper-corner
    # fillets, and curved domed top arch nested inside fore_bow — ZERO flat horizontal bar, ZERO 90 deg corners!
    rebate_prof = [
        (-0.0095, -0.0015), (0.0095, -0.0015),
        (0.0108, 0.0035), (0.0098, 0.0110),
        (0.0068, 0.0165), (0.0040, 0.0200),
        (-0.0040, 0.0200), (-0.0068, 0.0165),
        (-0.0098, 0.0110), (-0.0108, 0.0035),
    ]
    rebate_u_pts, bez_rebate = _arch_u_curve(inset_x=0.002, s_crown=0.028, arch_drop=0.084, n_mull=9, n_arch=24)
    c.swept_section(
        "Windscreen armour rebate", rebate_u_pts, rebate_prof,
        lambda _p: pane_n, "frame", split_deg=28.0,
        flange_mat="flange", flange_edges=(5, 6, 7),
    )
    # Lower curved coaming clamping rebate hugging the bottom of ArmourPane
    c.swept_section(
        "Windscreen armour rebate", arm_rows[0], rebate_prof,
        lambda _p: pane_n, "frame", split_deg=28.0,
        flange_mat="flange", flange_edges=(5, 6, 7),
    )
    # Clamping hex bolts along the straight inward-tapering mullions and curved top arch
    for idx in (2, 5, 8, 12, 16, 20, 24, 28, 32, 35, 38):
        if idx < len(rebate_u_pts):
            bp = Vector(rebate_u_pts[idx]) + pane_n * 0.020
            c.disk("Windscreen hex bolt", bp, .0028, .0030, "alloy", 6, tuple(pane_n))

    # Smooth curved arched header web seamlessly joining the curved top of Windscreen armour rebate
    # back into the inner channel of fore_bow (ZERO sky sliver, ZERO outward protruding corner ear!
    # Compare crop_nm_p47d_ws.jpg & 01-forward-panel-d28.jpg!)
    hdr_in_pts: list[Vector] = []
    hdr_out_pts: list[Vector] = []
    n_hdr_half = 12
    # Sweep continuously from starboard tangent -> crown -> port tangent (25 points)
    for k in range(2 * n_hdr_half + 1):
        if k <= n_hdr_half:
            bx, bs = bez_rebate(k / n_hdr_half)
            x_in = bx
        else:
            bx, bs = bez_rebate(1.0 - (k - n_hdr_half) / n_hdr_half)
            x_in = -bx
        p_in = Vector((x_in, bow_y + bs * sin_a, bow_top_z - bs * cos_a))
        # Outer edge hugs the horseshoe bow arch at bow_y, clamped strictly inside the straight mullions!
        x_mull_lim = arm_half_w_top + dx_ds_m * max(0.0, bs - s_top_m) + 0.003
        x_out = math.copysign(min(abs(x_in) + 0.018, x_mull_lim), x_in) if abs(x_in) > 1e-5 else 0.0
        z_out = bow_z_at(x_out)
        p_out = Vector((x_out, bow_y + 0.002, z_out))
        hdr_in_pts.append(p_in)
        hdr_out_pts.append(p_out)
    h_verts = []
    for p_i, p_o in zip(hdr_in_pts, hdr_out_pts):
        h_verts.extend([
            tuple(p_i),
            tuple(p_o),
            tuple(p_o + pane_n * 0.018),
            tuple(p_i + pane_n * 0.018),
        ])
    h_faces = []
    for i in range(len(hdr_in_pts) - 1):
        b0, b1 = i * 4, (i + 1) * 4
        for j in range(4):
            jn = (j + 1) % 4
            h_faces.append((b0 + j, b0 + jn, b1 + jn, b1 + j))
    h_faces.append((0, 3, 2, 1))
    last_b = (len(hdr_in_pts) - 1) * 4
    h_faces.append((last_b, last_b + 1, last_b + 2, last_b + 3))
    c.mesh("Windscreen armour rebate header", h_verts, h_faces, "frame", smooth=True, split_deg=32.0)

    # 2. Bubble Canopy Sliding Hood (`HoodPane`) & Separated Windscreen Quarter Panes (`QuarterPanes`)
    hood_ys = [rear_y + i * (bow_y - rear_y) / 40 for i in range(41)]
    hood_rings = [sample_canopy_ring(y, can_bvh, sill_table, count=49) for y in hood_ys]
    c.live.append(c.skin("HoodPane", hood_rings, "glass", smooth=True))

    # Windscreen curved side quarter panes sweeping cleanly from straight inward-tapering mullions
    # back to horseshoe bow_ring (0.0 mm gap to both ArmourPane and HoodPane!)
    quarter_glazing = []
    power_ws = 2.0 / bow_exp
    for side in (-1.0, 1.0):
        q_ribs = []
        ys_mull = [y_mull_bot + (y_mull_top - y_mull_bot) * k / 12.0 for k in range(13)]
        ys_brow = [y_mull_top + (bow_y - y_mull_top) * k / 3.0 for k in range(1, 4)]
        for y_k in ys_mull + ys_brow:
            sx, sz, _ = canopy_sill_and_top(min(y_k, foot_y), sill_table)
            if y_k >= y_mull_top:
                tm = (y_mull_bot - y_k) / max(1e-6, y_mull_bot - y_mull_top)
                xm = arm_half_w_foot + (arm_half_w_top - arm_half_w_foot) * tm
                zm = z_mull_bot + (z_mull_top - z_mull_bot) * tm
            else:
                xm = arm_half_w_top
                zm = z_mull_top
            w_eff = max(sx, xm + 0.045)
            u_m = min(0.96, xm / w_eff)
            s_fac = max(0.15, (1.0 - (u_m ** bow_exp)) ** (1.0 / bow_exp))
            c_eff = sz + (zm - sz) / s_fac
            shoulder = math.acos(min(1.0, u_m ** (bow_exp * 0.5)))
            start = shoulder if side > 0 else math.pi - shoulder
            end = 0.0 if side > 0 else math.pi
            row = []
            for j in range(17):
                ang = start + (end - start) * j / 16.0
                gx = w_eff * math.copysign(abs(math.cos(ang)) ** power_ws, math.cos(ang))
                gz = sz + (c_eff - sz) * (abs(math.sin(ang)) ** power_ws)
                if j == 0:
                    row.append((side * xm, y_k, zm))
                else:
                    snapped = snap_to_bvh((gx, y_k, gz), can_bvh)
                    row.append((side * abs(snapped.x), snapped.y, snapped.z))
            q_ribs.append(row if side > 0 else list(reversed(row)))
        quarter_glazing.append(c.skin("Windscreen quarter glazing", q_ribs, "glass", smooth=True))
    qp_obj = join_meshes("QuarterPanes", quarter_glazing, c.group)
    qp_obj.name = "QuarterPanes"
    qp_obj.data.name = "QuarterPanes"
    c.live.append(qp_obj)

    # 3. Deep Stamped Rolled-Aluminum Horseshoe Windscreen Bow (`Inner flange*` in TOML)
    #    and Sliding Sill Tracks (`Canopy rail inner face*`)
    #    Compare crop_nm_p47d_ws.jpg, 01-forward-panel-d28.jpg, dcs_p47_cockpit_01.jpg:
    #    deep stepped U-channel with recessed inner flange, rivets, screws, and lightening-hole detail!
    bow_prof = [
        (-0.0115, 0.0000), (0.0135, 0.0000),
        (0.0145, 0.0045), (0.0130, 0.0140),
        (0.0092, 0.0185), (0.0076, 0.0235),
        (0.0046, 0.0255), (-0.0046, 0.0255),
        (-0.0076, 0.0235), (-0.0092, 0.0185),
        (-0.0110, 0.0140), (-0.0125, 0.0045),
    ]
    rear_prof = [(u * 0.72, v * 0.72) for u, v in bow_prof]
    seal_prof = [(-0.0024, 0.0000), (0.0024, 0.0000), (0.0024, 0.0035), (-0.0024, 0.0035)]

    fore_bow = sample_canopy_ring(bow_y, can_bvh, sill_table, count=49)
    rear_bow = sample_canopy_ring(-1.055, can_bvh, sill_table, count=33)
    shadows = []

    for bow, prof, screw_indices, y_arch, is_main_bow in (
        (fore_bow, bow_prof, (4, 10, 17, 24, 31, 38, 44), bow_y, True),
        (rear_bow, rear_prof, (6, 16, 26), -1.055, False),
    ):
        _, sz_a, _ = canopy_sill_and_top(y_arch, sill_table)
        ctr = Vector((0.0, y_arch, sz_a + (0.06 if is_main_bow else 0.0)))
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
            c.screw(tuple(p + in_n * (0.0245 if is_main_bow else 0.0175)), .0026, tuple(in_n))
        # Stamped horseshoe bow: domed rivets along both channel flanges + circular stamped
        # lightening-hole recesses along the deep inner web (compare dcs_p47_cockpit_01.jpg!).
        depth = max(v for _, v in prof)
        for idx in range(2, len(bow) - 2, 2):
            if any(abs(idx - si) <= 1 for si in screw_indices):
                continue
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.rivet("Canopy bow rivet", tuple(p + in_n * (depth - .0002)), tuple(in_n), .0019, "frame")
            if is_main_bow:
                # Secondary aft flange rivet row matching real stamped P-47D horseshoe arch
                c.rivet("Canopy bow rivet", tuple(p + in_n * (depth * 0.56) - Vector((0, 0.0118, 0))),
                        (0.0, -1.0, 0.0), .0017, "frame")
        if is_main_bow:
            # Stamped circular lightening holes recessed cleanly on the inner web of the horseshoe bow
            for idx in (3, 6, 9, 12, 36, 39, 42, 45):
                p = Vector(bow[idx])
                in_n = (ctr - p).normalized()
                hp = p + in_n * 0.0248
                c.disk("Bow lightening hole rim", tuple(hp), .0058, .0024, "flange", 14, tuple(in_n))
                c.disk("Bow lightening hole bore", tuple(hp + in_n * 0.0008), .0042, .0020, "black", 14, tuple(in_n))

    c.live.append(join_meshes("CabinShadowCanopy", shadows, c.group))

    # Sliding canopy sill rails (`Canopy rail inner face*` in TOML) + stainless sliding tracks & rollers
    # Sweep in 3 gently curved sections so each section's PCA cross-section stays <= 24 mm (well under 35 mm limit)!
    sill_prof = [
        (-0.0080, 0.000), (0.000, 0.000), (0.0080, 0.000),
        (0.0088, 0.0035), (0.0080, 0.0095), (0.0046, 0.0125),
        (0.000, 0.0125), (-0.0046, 0.0125), (-0.0080, 0.0095),
        (-0.0088, 0.0035),
    ]
    full_ys = [rear_y + i * (foot_y - 0.010 - rear_y) / 48 for i in range(49)]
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

    # Compact red emergency canopy jettison paddle mounted flush tangentially along right windscreen arch
    _, sz_fb, _ = canopy_sill_and_top(bow_y, sill_table)
    ctr_fb = Vector((0.0, bow_y, sz_fb + 0.06))
    p_rel = Vector(fore_bow[13])
    in_rel = (ctr_fb - p_rel).normalized()
    rel_base = p_rel + in_rel * .025 - Vector((0.0, .006, 0.0))
    p_rel2 = Vector(fore_bow[15])
    in_rel2 = (ctr_fb - p_rel2).normalized()
    rel_tip = p_rel2 + in_rel2 * .026 - Vector((0.0, .012, 0.0))
    c.box("Canopy jettison bracket", tuple(rel_base), (.014, .018, .014), "frame", .002)
    c.strip("Canopy jettison lever", tuple(rel_base), tuple(rel_tip), .008, .010, "red")
    c.disk("Canopy jettison pivot", tuple(rel_base + in_rel * .007), .0038, .004, "alloy", 10, tuple(in_rel))


# ---------------------------------------------------------------------------
# Stepped USAAF Republic P-47D-25 Instrument Panel & K-14A Gyro Gunsight
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: P47ShowcaseCockpit) -> None:
    # 1. Main Instrument Panel Carrier (antiglare backing + single-sided crinkle front face facing pilot eye!)
    c.plate("Main instrument panel carrier", PANEL_XZ, PANEL_Y + .001, .022, "antiglare", .004,
            tilt_slope=PANEL_TILT_SLOPE, z_ref=PANEL_Z_REF)
    main_face_verts = [(x, panel_y_at(z) - .0005, z) for x, z in PANEL_XZ]
    c.flat_mesh("Main instrument panel face", main_face_verts, [tuple(range(len(PANEL_XZ)))], "panel")

    # Padded black rubber anti-glare rolled brow hugging panel upper arch (100% mirror-symmetric!)
    brow = [(x, panel_y_at(z) - 0.008, z + .004) for x, z in PANEL_XZ[4:12]]
    c.tube("Padded glare-shield brow", brow, .009, "rubber", 4)

    # 2. Stepped Shock-Mounted Central USAAF Flight Instrument Sub-Panel (on 4 rubber Lord mounts)
    blind_xz = [
        (-.180, .062), (.180, .062), (.180, .232), (.154, .248),
        (-.154, .248), (-.180, .232),
    ]
    c.plate("Shock-mounted flight panel backing", blind_xz, PANEL_Y - .015, .016, "antiglare", .004,
            tilt_slope=PANEL_TILT_SLOPE, z_ref=PANEL_Z_REF)
    blind_face_verts = [(x, panel_y_at(z) - .0165, z) for x, z in blind_xz]
    c.flat_mesh("Shock-mounted flight instrument panel", blind_face_verts, [tuple(range(len(blind_xz)))], "blind")
    for x, z in ((-.166, .074), (.166, .074), (.158, .230), (-.158, .230)):
        ym = panel_y_at(z) - .018
        c.disk("Lord resilient mount washer", (x, ym, z), .0075, .007, "rubber", 16)
        c.screw((x, ym - .005, z), .0032)

    # 3. Full USAAF Republic P-47D-25 / R-2800-59 Instrument Suite (AN 01-65BC-1A Fig. 37, ALL black bezels!)
    gauges = (
        # Shock-mounted central flight group (y = panel_y_at(z) - 0.019)
        ("Airspeed", -.135, .196, .035, "needle", "black", True),
        ("Direction", -.045, .200, .036, "card", "black", True),
        ("Horizon", .045, .200, .036, "horizon", "black", True),
        ("Climb", .135, .196, .034, "needle", "black", True),
        ("Altitude", -.135, .106, .035, "needle", "black", True),
        ("Turn", -.045, .106, .034, "needle", "black", True),
        ("TurnIndicator", .045, .106, .034, None, "black", True),
        ("Suction", .135, .106, .030, None, "black", True),
        # Port utility group (on main carrier)
        ("Clock", -.232, .148, .024, None, "black", False),
        ("Hydraulic", -.232, .072, .024, None, "black", False),
        # Starboard R-2800-59 powerplant group (on main carrier)
        ("Rpm", .232, .148, .030, "needle", "black", False),
        ("Boost", .234, .072, .030, "needle", "black", False),
        # Lower center Fig. 37 #19 Compass & R-2800-59 engine row (on main carrier)
        ("EngineGage", -.142, .004, .031, None, "black", False),
        ("HeadTemp", -.072, .004, .026, None, "black", False),
        ("Compass", .000, .006, .031, "compass", "black", False),
        ("Fuel", .076, .004, .027, "needle", "black", False),
        ("Turbo", .152, .004, .028, None, "black", False),
        ("WaterInj", .228, -.004, .026, None, "black", False),
        # Lower-starboard auxiliary
        ("Carb", .164, -.086, .024, None, "black", False),
    )
    for name, x, z, r, action, bmat, on_blind in gauges:
        y = panel_y_at(z) - (.019 if on_blind else .003)
        c.instrument(name, x, y, z, r, action, bezel_mat=bmat)
        if name == "EngineGage":
            c.needle("NeedleOilTemp", (x, y - .010, z), .90 * r)
            c.disk("EngineGage pointer boss", (x, y - .0115, z), .0038, .0022, "black", 14)

    # Altimeter 1000-ft inset dial & live NeedleAltitudeThousands
    alt_y = panel_y_at(.106) - .019
    c.face("Altimeter thousands inset", (-.135, alt_y - .009, .091), .0112, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.135, alt_y - .0125, .091), .0112, .00080)

    # Live SlipBall seated inside Turn & Bank curved inclinometer raceway
    turn_y = panel_y_at(.106) - .019
    c.live.append(c.disk("SlipBall", (-.045, turn_y - .011, .092), .0036, .005, "ink", 18))

    # 4. Landing Gear Indicator Lamp Box (port upper brow — cleanly below brow tube & clear of gauges!)
    gy = panel_y_at(.216) - .008
    c.box("Gear indicator housing", (-.222, gy, .216), (.072, .022, .030), "ddg", .004)
    c.box("Gear indicator bezel", (-.222, gy - .011, .220), (.064, .006, .016), "black", .002)
    for x, name, mat_k in (
        (-.242, "GearDownLeft", "green"),
        (-.222, "GearUp", "red"),
        (-.202, "GearDownRight", "green"),
    ):
        c.live.append(c.disk(name, (x, gy - .014, .220), .0045, .006, mat_k, 18))
        c.disk("Gear lamp rim", (x, gy - .011, .220), .0064, .004, "steel", 18)
    c.placard_front("Gear", -.222, gy - .013, .206, .064, .014)

    # 5. P-47D-25-RE / R-2800-59 Data & Vne Limits Plate (upper starboard panel, completely below brow!)
    ly = panel_y_at(.216) - .007
    c.box("Limits plate carrier", (.222, ly, .216), (.076, .014, .022), "ddg", .003)
    c.placard_front("Limits", .222, ly - .009, .216, .070, .017)

    # 6. Lower-Port 8x.50 Cal Armament & Dive-Recovery Flap Sub-Panel (x = -0.205, z = -0.086)
    ay = panel_y_at(-.086) - .008
    c.box("Armament switch box", (-.205, ay, -.086), (.092, .024, .060), "ddg", .005)
    c.placard_front("Armament", -.205, ay - .014, -.068, .080, .020)
    for i, sx in enumerate((-.234, -.205, -.176)):
        c.disk("Armament switch bezel", (sx, ay - .013, -.098), .0060, .005, "steel", 14)
        c.rod("Armament switch toggle", (sx, ay - .015, -.098), (sx, ay - .027, -.092), .0026,
              "red" if i == 0 else "alloy", 10)
    c.tube("Armament switch guard", [
        (-.241, ay - .012, -.106), (-.241, ay - .026, -.106), (-.227, ay - .026, -.106), (-.227, ay - .012, -.106),
    ], .0015, "steel", 2)

    # 7. Bendix-Scintilla Rotary Magneto Ignition & Starter Switch (lower left-center, x = -0.092, z = -0.086)
    iy = panel_y_at(-.086) - .008
    c.box("Ignition switch housing", (-.092, iy, -.086), (.082, .022, .060), "antiglare", .005)
    c.placard_front("Ignition", -.092, iy - .013, -.068, .072, .021)
    c.disk("Magneto switch collar", (-.104, iy - .013, -.098), .012, .012, "steel", 18)
    c.box("Magneto rotary key", (-.104, iy - .018, -.098), (.0065, .012, .021), "black", .002, (0, .42, 0))
    c.disk("Starter toggle nut", (-.068, iy - .013, -.098), .0060, .005, "brass", 14)
    c.rod("Starter toggle arm", (-.068, iy - .015, -.098), (-.068, iy - .027, -.094), .0026, "steel", 10)

    # 8. Historically Faithful K-14A Gyro Gunsight (centered strictly on eye X=0.000, Z=0.455!)
    # Seated on raised brow (z = 0.292); range drum on PORT (-X) and span knob on STARBOARD (+X).
    c.box("K-14A mounting plinth", (0.0, .562, .300), (.104, .086, .022), "ddg", .005)
    for bx in (-.040, .040):
        c.disk("K-14A plinth bolt", (bx, .536, .312), .0040, .005, "alloy", 6, (0, 0, 1))
    c.box("K-14A cradle saddle", (0.0, .538, .326), (.092, .072, .034), "black", .006)
    for side in (-1, 1):
        c.strip("K-14A cradle arm", (side * .042, .544, .312), (side * .045, .506, .362), .014, .022, "black")

    # Compact selector switch box (FIXED / FIXED & GYRO / GYRO, DIM / BRIGHT)
    c.box("K-14A switch box", (0.0, .508, .336), (.082, .042, .030), "black", .004)
    c.placard_front("K14Switch", 0.0, .4855, .336, .064, .018)
    c.disk("K-14A mode collar", (0.0, .484, .321), .0075, .006, "steel", 16)
    c.box("K-14A mode pointer", (0.0, .479, .321), (.005, .009, .015), "black", .001, (0, .35, 0))

    # Compact dark matte-black K-14A gyro body seated cleanly on the forked cradle
    c.box("K-14A gyro body", (0.0, .504, .372), (.088, .092, .048), "black", .010, smooth=True)
    # Authentic K-14A: PORT (-X) large knurled range drum & STARBOARD (+X) small wingspan knob
    c.disk("K-14A range drum", (-.051, .504, .372), .021, .017, "black", 28, (1, 0, 0))
    for k in range(16):
        a = k * math.tau / 16
        c.rod("K-14A drum knurl",
              (-.059, .504 + .021 * math.cos(a), .372 + .021 * math.sin(a)),
              (-.043, .504 + .021 * math.cos(a), .372 + .021 * math.sin(a)), .0015, "steel", 6)
    c.disk("K-14A span knob", (.049, .504, .372), .011, .012, "black", 18, (1, 0, 0))
    c.disk("K-14A collimator rim", (0.0, .500, .398), .028, .009, "black", 28, (0, 0, 1))
    c.disk("K-14A projection lens", (0.0, .500, .403), .022, .004, "blue", 28, (0, 0, 1))

    # Sculpted dark-leather forehead crash pad with subtle matte engraved stencil
    pad = DCushion(0.0, .4575, .354, .378, .402, .044, .015, .003, .006, corner_radius=.008)
    c.plate("K-14A crash pad mount", pad.outline(48, inflate=.0015), .4575, .003, "black", .0008)
    pad_verts, pad_faces = pad.mesh(nx=40, nz=20)
    c.mesh("K-14A forehead crash pad", pad_verts, pad_faces, "leather", smooth=True, split_deg=60.0)
    lab_verts, lab_faces, lab_uvs = pad.label(.056, .028, .375)
    (pu0, pv0), _, (pu1, pv1), _ = placard_uv_corners(PAD_STENCIL_ASPECT)
    pad_label = c.card("K14Pad label", lab_verts, lab_faces, "stencil")
    set_card_uvs(pad_label, lambda vi: (pu0 + (pu1 - pu0) * lab_uvs[vi][0], pv0 + (pv1 - pv0) * lab_uvs[vi][1]))

    # Semi-circular white-on-black wingspan/range scale arc rising behind crash pad (top z = 0.418, well below -2 deg!)
    arc_r = .040
    arc_y, arc_zc = .462, .378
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
        (.044, .512, .356), (.048, .530, .326), (.046, .552, .298), (.044, .568, .288),
    ], .0030, "rubber", 2)

    # Slim authentic K-14A ReflectorPane centered at (0.000, +0.486, +0.455) matching raised eye!
    refl_pane = [
        (-.043, .470, .425), (.043, .470, .425),
        (.043, .502, .485), (-.043, .502, .485),
    ]
    c.pane("ReflectorPane", refl_pane)
    rn = (Vector(refl_pane[1]) - Vector(refl_pane[0])).cross(Vector(refl_pane[3]) - Vector(refl_pane[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0034) for p in refl_pane]
    c.mesh("Reflector glass edge", [*refl_pane, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        ear_v, ear_f = corner_ear(refl_pane[0], refl_pane[1], refl_pane[3], side, .0034,
                                  overlap=.0032, outboard=.0048, top_in=.012, top_out=.017,
                                  below=.004, front=.0024, back=.0024)
        c.bevel(c.mesh("K-14A glass ear", ear_v, ear_f, "black"), .0008)
        foot = [ear_v[k] for k in (0, 1, 4, 5)]
        cheek_x0, cheek_x1 = .031, max(abs(p[0]) for p in ear_v) + .001
        cheek_y0, cheek_y1 = min(p[1] for p in foot) - .001, .504
        cheek_z1 = max(p[2] for p in foot) + .001
        c.box("K-14A glass cheek", (side * (cheek_x0 + cheek_x1) * .5, (cheek_y0 + cheek_y1) * .5,
                                    (.394 + cheek_z1) * .5),
              (cheek_x1 - cheek_x0, cheek_y1 - cheek_y0, cheek_z1 - .394), "black", .0025)
        out_c = [sum(ear_v[k][i] for k in (4, 5, 6, 7)) / 4 for i in range(3)]
        c.disk("K-14A ear screw", (out_c[0] + side * .001, out_c[1], out_c[2]), .0020, .002, "steel", 10, (1, 0, 0))


# ---------------------------------------------------------------------------
# Port & Starboard USAAF Consoles (Tucked cleanly AT/BELOW Canopy Sill!)
# ---------------------------------------------------------------------------


def build_consoles(c: P47ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    sill_table = ext["sill_table"]

    def wall_anchor_x(side: int, y: float, z: float) -> float:
        sx, _, _ = canopy_sill_and_top(y, sill_table)
        if z >= -0.05:
            return side * min(sx - 0.010, 0.356)
        ox = fuselage_outer_x(y, max(-0.42, min(-0.05, z)), fuse_bvh)
        return side * min(sx - 0.008, ox - 0.025, 0.362)

    # ==================== PORT CONSOLE (-X, NARROWED < 35% TUB WIDTH) ====================

    # 1. Narrowed Sloped Port Console Shelf anchored firmly to fuselage sidewall (inboard wall x = -0.280)
    c.box("Port console structure", (-.322, .030, -.072), (.082, .820, .140), "ddg", .008)
    for my in (-.30, -.05, .20, .38):
        c.rod("Port console wall strut", (-.322, my, -.072), (wall_anchor_x(-1, my, -.072), my, -.072), .009, "paint", 10)
        c.rod("Port console lower knee brace", (-.284, my, -.138), (wall_anchor_x(-1, my, -.240), my, -.240), .008, "paint", 10)

    # 2. Angled Drum P-47 Throttle Quadrant (Animated ThrottleLever / PropLever / MixtureLever + Turbo Boost)
    qx, qy, qz = -.316, .180, .012
    quad_parts = [
        c.box("P-47 throttle quadrant housing", (qx, qy, qz), (.088, .225, .034), "antiglare", .006),
        c.box("Quadrant friction spindle", (-.268, qy, qz - .015), (.014, .012, .012), "steel", .002),
        c.disk("Quadrant friction wheel", (-.258, qy, qz - .015), .019, .010, "black", 22, (1, 0, 0)),
    ]
    for sx in (-.348, -.328, -.308, -.288, -.272):
        quad_parts.append(c.box("Quadrant gate cheek", (sx, qy - .006, qz + .018), (.007, .178, .006), "steel", .001))
    join_meshes("P-47 throttle quadrant", quad_parts, c.group)
    c.placard_console("Power", qx + .004, qy + .092, qz + .022, .074, .020, side=-1, slope_deg=0.0, along_y=False)

    # Four P-47D levers: ThrottleLever (animated), TurboBoost interlock, PropLever (animated), MixtureLever (animated)
    for lx, ly_tip, lz_tip, anim_name in (
        (-.338, .212, .134, "ThrottleLever"),
        (-.318, .192, .122, None),
        (-.298, .170, .112, "PropLever"),
        (-.278, .150, .098, "MixtureLever"),
    ):
        arm = c.tube(f"{anim_name or 'TurboBoost'} lever arm", [
            (lx, qy - .006, qz + .006), (lx, qy + .002, qz + .058), (lx, ly_tip, lz_tip),
        ], .0058, "steel", 3)
        l_parts = [arm]
        if anim_name == "ThrottleLever":
            l_parts.append(c.rod("Throttle grip collar", (lx - .014, ly_tip, lz_tip), (lx + .014, ly_tip, lz_tip), .0085, "steel", 16))
            l_parts.append(c.rod("Throttle grip cylinder", (lx - .013, ly_tip, lz_tip), (lx + .013, ly_tip, lz_tip), .0105, "rubber", 20))
            l_parts.append(c.disk("Throttle PTT button", (lx - .015, ly_tip, lz_tip), .0045, .004, "red", 12, (1, 0, 0)))
        elif anim_name is None:
            l_parts.append(c.rod("Turbo boost grip", (lx - .012, ly_tip, lz_tip), (lx + .012, ly_tip, lz_tip), .0085, "alloy", 18))
            l_parts.append(c.disk("Turbo interlock collar", (lx, ly_tip - .007, lz_tip - .022), .0080, .010, "brass", 14, (0, 0, 1)))
        elif anim_name == "PropLever":
            l_parts.append(c.knob_sculpted("Prop RPM knob", lx, ly_tip, lz_tip, .0088, .011, .0088, "black"))
        else:
            l_parts.append(c.box("Mixture notched grip", (lx, ly_tip, lz_tip), (.015, .018, .012), "red", .004))
        if anim_name:
            c.animated_specs.append((anim_name, l_parts, (lx, qy - .006, qz + .006)))

    # 3. Intercooler & Oil Cooler Shutter Slide Levers (Fig. 40, y = +0.320)
    cx_p, cy_p, cz_p = -.312, .322, .004
    cool_parts = [
        c.box("Cooler shutter slide box", (cx_p, cy_p, cz_p), (.068, .096, .026), "antiglare", .005),
    ]
    for sx_c, name_c, mat_c in ((-.326, "Oil cooler lever", "steel"), (-.298, "Intercooler lever", "alloy")):
        cool_parts.append(c.box("Cooler gate rail", (sx_c - .007, cy_p, cz_p + .014), (.004, .064, .004), "frame", .001))
        cool_parts.append(c.box("Cooler gate rail", (sx_c + .007, cy_p, cz_p + .014), (.004, .064, .004), "frame", .001))
        cool_parts.append(c.rod(name_c, (sx_c, cy_p + .006, cz_p + .008), (sx_c, cy_p + .010, cz_p + .040), .0045, "steel", 10))
        cool_parts.append(c.knob_sculpted("Cooler knob", sx_c, cy_p + .010, cz_p + .044, .0072, .0072, .0072, mat_c))
    join_meshes("Cooler shutter controls", cool_parts, c.group)
    c.placard_console("Coolers", cx_p + .003, cy_p - .034, cz_p + .016, .060, .0165, side=-1, slope_deg=0.0, along_y=False)

    # 4. Port-Floor Fuel Tank Selector Valve Pedestal (AN 01-65BC-1A Fig. 40, seat front-left corner!)
    fx_p, fy_p, fz_p = -.236, .185, -.285
    c.box("Fuel selector floor stanchion", (fx_p - .014, fy_p, -.350), (.056, .072, .135), "paint", .004)
    c.box("Fuel selector floor housing", (fx_p, fy_p, fz_p), (.084, .092, .044), "ddg", .005, rotation=(math.radians(-62.0), 0, 0))
    c.placard_front("FuelSelector", fx_p, fy_p + .020, fz_p + .018, .066, .019, tilt_deg=-62.0)
    c.disk("Fuel selector dial boss", (fx_p, fy_p - .012, fz_p + .026), .015, .012, "black", 20, (0, -.47, .88))
    c.strip("Fuel selector pointer", (fx_p - .018, fy_p - .018, fz_p + .034), (fx_p + .018, fy_p - .008, fz_p + .032), .007, .007, "red")

    # 5. Port Landing Gear & Wing Flap Levers (Animated GearLever & FlapLever, y = +0.415)
    fg_x, fg_y, fg_z = -.306, .418, -.028
    c.box("Gear and flap selector box", (fg_x, fg_y, fg_z), (.072, .092, .064), "antiglare", .006)
    c.rod("Gear selector wall mount", (fg_x, fg_y, fg_z), (wall_anchor_x(-1, fg_y, fg_z), fg_y, fg_z), .008, "paint", 10)
    gear_parts = [
        c.tube("Landing gear handle shaft", [(-.286, .432, -.020), (-.278, .426, .026), (-.270, .420, .062)], .0058, "steel", 3),
        c.rod("Landing gear wheel boss", (-.274, .420, .064), (-.264, .420, .064), .0085, "alloy", 16),
        c.disk("Landing gear wheel knob", (-.266, .420, .064), .014, .010, "rubber", 20, (1, 0, 0)),
    ]
    c.animated_specs.append(("GearLever", gear_parts, (-.286, .432, -.020)))
    flap_parts = [
        c.tube("Wing flap lever shaft", [(-.322, .398, -.020), (-.318, .392, .022), (-.314, .386, .052)], .0052, "steel", 3),
        c.box("Wing flap airfoil grip", (-.314, .386, .056), (.020, .028, .008), "black", .003),
    ]
    c.animated_specs.append(("FlapLever", flap_parts, (-.322, .398, -.020)))
    c.placard_console("FlapGear", fg_x + .004, fg_y + .028, fg_z + .035, .064, .018, side=-1, slope_deg=0.0, along_y=False)

    # 6. Aft Port Trim Pedestal (Animated Vertical ElevatorTrimWheel + Rudder & Aileron Knobs)
    tx, ty, tz = -.316, -.145, .004
    c.box("Trim pedestal housing", (tx, ty, tz), (.076, .205, .030), "antiglare", .006)
    c.placard_console("Trim", tx + .024, ty + .008, tz + .018, .064, .018, side=-1, slope_deg=0.0, along_y=True)
    for kx, ky, kr in ((-.324, -.095, .022), (-.324, -.175, .022)):
        c.disk("Trim rotary wheel", (kx, ky, tz + .022), kr, .014, "black", 24, (0, 0, 1))
        c.disk("Trim center cap", (kx, ky, tz + .030), .008, .004, "alloy", 14, (0, 0, 1))
        for k in range(10):
            a = math.tau * k / 10.0
            c.disk("Trim rim flute", (kx + kr * .92 * math.cos(a), ky + kr * .92 * math.sin(a), tz + .022),
                   .0032, .014, "black", 6, (0, 0, 1))
    ew_x, ew_y, ew_z, ew_r = -.268, -.125, -.054, .046
    ew_pts = [(ew_x, ew_y + ew_r * math.cos(math.tau * i / 28), ew_z + ew_r * math.sin(math.tau * i / 28)) for i in range(29)]
    ew_parts = [
        c.tube("Elevator trim wheel rim", ew_pts, .0072, "black", 2),
        c.rod("Elevator trim axle", (tx, ew_y, ew_z), (ew_x + .010, ew_y, ew_z), .009, "steel", 14),
    ]
    for k in range(4):
        a = math.tau * k / 4.0
        ew_parts.append(c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z),
                              (ew_x, ew_y + ew_r * math.cos(a), ew_z + ew_r * math.sin(a)), .0040, "steel", 8))
    c.animated_specs.append(("ElevatorTrimWheel", ew_parts, (ew_x, ew_y, ew_z)))

    # Port Aft Map Case + Red Emergency Canopy Release T-Handle
    c.box("Port leather map case", (-.328, -.345, -.045), (.054, .125, .118), "leather", .010)
    c.box("Canopy emergency bracket", (-.346, .020, .022), (.020, .068, .018), "ddg", .003)
    c.rod("Canopy emergency pull shaft", (-.338, .020, .022), (-.316, .020, .026), .0042, "steel", 10)
    c.rod("Canopy emergency T-handle", (-.316, -.012, .026), (-.316, .052, .026), .0068, "red", 14)

    # ==================== STARBOARD CONSOLE (+X, NARROWED < 35% TUB WIDTH) ====================

    # 1. Narrowed Sloped Starboard Console Shelf anchored firmly to fuselage sidewall (inboard wall x = +0.280)
    c.box("Starboard console structure", (.322, .030, -.072), (.082, .820, .140), "ddg", .008)
    for my in (-.30, -.05, .20, .38):
        c.rod("Starboard console wall strut", (.322, my, -.072), (wall_anchor_x(1, my, -.072), my, -.072), .009, "paint", 10)
        c.rod("Starboard console lower brace", (.284, my, -.138), (wall_anchor_x(1, my, -.240), my, -.240), .008, "paint", 10)

    # 2. Forward Starboard (Fig. 39): Round Matte-Black Type A-12 Oxygen Diaphragm Drum + Compact Black Gauge Box
    drum_x, drum_y, drum_z = .326, .330, .022
    oxy_parts = [
        # Authentic circular matte-black A-12 diaphragm regulator housing (ZERO bright blue cube!)
        c.disk("A-12 oxygen diaphragm drum", (drum_x, drum_y, drum_z), .044, .034, "black", 28, (1, 0, 0)),
        c.disk("A-12 diaphragm inner ring", (drum_x - .018, drum_y, drum_z), .030, .004, "frame", 24, (1, 0, 0)),
        c.disk("A-12 diaphragm center boss", (drum_x - .020, drum_y, drum_z), .011, .007, "black", 16, (1, 0, 0)),
        c.disk("A-12 diaphragm nut", (drum_x - .024, drum_y, drum_z), .0055, .004, "steel", 6, (1, 0, 0)),
        c.rod("Oxygen wall mount", (drum_x, drum_y, drum_z), (wall_anchor_x(1, drum_y, drum_z), drum_y, drum_z), .008, "frame", 10),
        c.box("A-12 oxygen manifold box", (.314, .232, .012), (.072, .092, .046), "antiglare", .006),
        c.tube("A-12 corrugated oxygen hose", [
            (drum_x - .014, drum_y - .036, drum_z - .012),
            (.264, .185, -.016),
            (.256, .010, -.040),
            (.264, -.180, -.036),
            (.288, -.380, -.012),
        ], .0105, "rubber", 4),
    ]
    join_meshes("A-12 oxygen regulator", oxy_parts, c.group)
    c.placard_side("OxygenReg", .276, .232, .012, .064, .0213, normal_x=-1.0)
    og_n = Vector((-.55, -.42, .72)).normalized()
    og_up = Vector((0.0, .84, .54)).normalized()
    og_ctr = Vector((.308, .234, .036))
    c.disk("Oxygen gauge bezel", tuple(og_ctr), .020, .009, "black", 24, tuple(og_n))
    c.face_oriented("Oxygen regulator dial", tuple(og_ctr + og_n * .0050), .0175, og_n, og_up, "Oxygen")
    c.covers.append(c.disk("Oxygen gauge glass", tuple(og_ctr + og_n * .0066), .017, .001, "glass", 20, tuple(og_n)))
    c.disk("Oxygen emergency valve", (.276, .266, .002), .012, .008, "red", 18, (1, 0, 0))
    c.rod("Oxygen auto-mix lever", (.278, .198, .004), (.262, .198, .014), .0032, "brass", 10)

    # 3. Mid Starboard: Narrowed USAAF Electrical Switch & Klixon Circuit-Breaker Panel (angled 18 deg inward!)
    ex, ey, ez = .316, .055, .012
    slope = 18.0
    rot_s = (0.0, -math.radians(slope), 0.0)
    c.box("Electrical switch and breaker box", (ex, ey, ez), (.078, .210, .038), "antiglare", .006, rotation=rot_s)
    c.placard_console("Electrical", ex - .005, ey + .082, ez + .022, .072, .018, side=1, slope_deg=slope, along_y=False)

    cs, ss = math.cos(math.radians(slope)), math.sin(math.radians(slope))
    n_s = Vector((-ss, 0.0, cs))
    e_s = Vector((cs, 0.0, ss))
    for i in range(5):
        sy = ey + .046 - i * .029
        p_sw = Vector((ex, sy, ez)) - e_s * .017 + n_s * .020
        c.disk("Switch hex bezel", tuple(p_sw), .0062, .005, "steel", 6, tuple(n_s))
        c.rod("Electrical toggle switch", tuple(p_sw + n_s * .002),
              tuple(p_sw + n_s * .020 + Vector((0, -.005, 0))), .0026, "red" if i == 0 else "alloy", 10)
        if i in (0, 1):
            g1 = p_sw - e_s * .008 - Vector((0, .006, 0))
            g2 = g1 + n_s * .016
            g3 = g2 + Vector((0, .012, 0))
            g4 = g1 + Vector((0, .012, 0))
            c.tube("Switch safety guard", [tuple(g1), tuple(g2), tuple(g3), tuple(g4)], .0014, "steel", 2)
        p_cb = Vector((ex, sy, ez)) + e_s * .017 + n_s * .020
        c.disk("Circuit breaker collar", tuple(p_cb), .0064, .006, "ink", 14, tuple(n_s))
        c.disk("Circuit breaker button", tuple(p_cb + n_s * .005), .0045, .007, "black", 14, tuple(n_s))
    c.disk("Cockpit dimmer rheostat", (ex - .040, ey + .038, ez - .002), .011, .010, "black", 18, (1, 0, 0))

    # 4. Aft Starboard: Compact SCR-522-A VHF Radio Control Box & Map Case
    rx, ry, rz = .316, -.155, .016
    rad_parts = [
        c.box("SCR-522 radio controller box", (rx, ry, rz), (.076, .138, .046), "antiglare", .006),
        c.rod("Radio box wall mount", (rx, ry, rz), (wall_anchor_x(1, ry, rz), ry, rz), .008, "paint", 10),
        c.tube("SCR-522 audio cable", [
            (rx + .008, ry - .064, rz - .010), (rx + .018, -.340, -.045), (rx + .010, -.520, -.020),
        ], .0045, "rubber", 3),
    ]
    join_meshes("SCR-522 radio unit", rad_parts, c.group)
    c.placard_console("Radio", rx - .003, ry + .040, rz + .026, .064, .020, side=1, slope_deg=0.0, along_y=True)
    for i in range(5):
        py = ry + .006 - i * .016
        c.disk("Radio preset collar", (rx - .012, py, rz + .025), .0056, .005, "steel", 12, (0, 0, 1))
        c.disk("Radio preset button", (rx - .012, py, rz + .030), .0040, .006, "red" if i == 4 else "black", 12, (0, 0, 1))
    c.disk("Radio volume knob", (rx + .018, ry - .020, rz + .028), .0095, .010, "black", 16, (0, 0, 1))
    c.disk("Radio transmit lamp", (rx + .018, ry + .006, rz + .026), .0042, .005, "red", 12, (0, 0, 1))
    c.box("Starboard leather map case", (.328, -.320, -.045), (.054, .118, .112), "leather", .010)

    # 5. Starboard Hydraulic Hand Pump (lower starboard wall, neatly below switch console)
    c.rod("Hydraulic hand pump cylinder", (.296, -.110, -.255), (.284, .045, -.148), .013, "steel", 16)
    c.rod("Hydraulic pump handle", (.284, .045, -.148), (.274, .115, -.058), .0075, "alloy", 12)
    c.knob_sculpted("Hydraulic pump grip", .272, .120, -.052, .010, .010, .010, "black")

    # 6. Starboard Manual Canopy Hand Crank & Gearbox tucked cleanly under canopy sill (y = -0.028)!
    sx_cr, _, _ = canopy_sill_and_top(-.028, sill_table)
    cr_parts = [
        c.box("Canopy crank gearbox", (.344, -.028, .012), (.042, .064, .040), "ddg", .004),
        c.rod("Canopy crank wall mount", (.344, -.028, .022), (sx_cr - .006, -.028, .022), .009, "paint", 10),
        c.rod("Canopy crank shaft", (.340, -.028, .022), (.318, -.028, .022), .0055, "steel", 12),
        c.strip("Canopy crank arm", (.318, -.028, .022), (.318, -.058, .048), .0075, .009, "alloy"),
        c.rod("Canopy crank knob", (.318, -.058, .048), (.296, -.058, .048), .0070, "black", 14),
    ]
    join_meshes("Canopy crank assembly", cr_parts, c.group)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: P47ShowcaseCockpit, ext: dict) -> None:
    sill_table = ext["sill_table"]
    rings = []
    for y in (-1.02, -.62, -.20, .22, .56, .92):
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
