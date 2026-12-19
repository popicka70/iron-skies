"""Build the showcase North American P-51D-25 Mustang cockpit GLB.

Refitted directly to the rebuilt `p51d-25_lod0.glb` canopy, windscreen,
and fuselage BVH surfaces so all glazing, framing, cowling shoulders, and
tub walls fit seamlessly with zero exterior clipping while keeping every
live gauge and control binding in `FighterCockpit.cs` intact.
100% original procedural geometry and 2K dial artwork (Protected, ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
        --python-exit-code 1 --python tools/blender/build_p51d_cockpit.py
"""

from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Standalone 2K USAAF P-51D-25 Showcase Dial & Placard Atlas Generator
# (runs under system python3 + Pillow; invoked automatically by Blender build)
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
TILE_ART = 512

P51_DIALS = {
    "Airspeed": ("AIR SPEED", "M.P.H.", (0, 100, 200, 300, 400, 500, 600),
                 (-144, -96, -48, 0, 48, 96, 144), 5),
    "Altitude": ("ALTITUDE", "100 FEET", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "1000 FT", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Horizon": ("", "", (), (), 1),
    "Turn": ("TURN & BANK", "L                 R", (), (), 1),
    "Direction": ("", "", (), (), 1),
    "Compass": ("", "", ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"),
                tuple(range(0, 360, 30)), 3),
    "Climb": ("VERTICAL SPEED", "1000 FT / MIN", ("6", "4", "2", "1", "0", "1", "2", "4", "6"),
              (-139, -107, -71, -43, 0, 43, 71, 107, 139), 2),
    "Rpm": ("TACHOMETER", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
            tuple(-135 + 270 * v / 35 for v in range(0, 36, 5)), 5),
    "Boost": ("MANIFOLD PRESS", "IN. HG", (10, 20, 30, 40, 50, 60, 70, 80),
              tuple(-135 + 270 * v / 70 for v in range(0, 71, 10)), 5),
    "Coolant": ("COOLANT TEMP", "°C", (0, 20, 40, 60, 80, 100, 120, 140),
                tuple(-135 + 270 * v / 140 for v in range(0, 141, 20)), 2),
    # AN 01-60JE-1 Fig. 2 item 25: combined oil temperature + fuel/oil pressure engine gage.
    "EngineGage": ("ENGINE GAGE", "OIL °C · PSI", (0, 20, 40, 60, 80, 100, 120),
                   tuple(range(-135, 136, 45)), 4),
    "Fuel": ("WING TANK", "U.S. GAL", (0, 20, 40, 60, 80, 92),
             tuple(-135 + 270 * v / 92 for v in (0, 20, 40, 60, 80, 92)), 4),
    "FuelRear": ("FUSELAGE TANK", "U.S. GAL", (0, 20, 40, 60, 85),
                 (-135, -72, -8, 56, 135), 4),
    # Fig. 2 items 9/22: oxygen flow blinker and gun-sight rheostat.
    "OxygenFlow": ("OXYGEN FLOW", "BLINKER", (), (), 1),
    "SightRheostat": ("GUN SIGHT", "RHEOSTAT", (0, 2, 4, 6, 8, 10),
                      (-135, -81, -27, 27, 81, 135), 2),
    "Oxygen": ("OXYGEN", "P.S.I. x100", (0, 1, 2, 3, 4, 5),
               (-135, -81, -27, 27, 81, 135), 5),
    "Clock": ("ELAPSED", "8 DAYS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "Suction": ("SUCTION", "IN. HG", (0, 2, 4, 6, 8, 10),
                (-135, -81, -27, 27, 81, 135), 2),
    "Carb": ("CARB AIR", "°C", (-40, -20, 0, 20, 40, 60, 80),
             tuple(-135 + 270 * (v + 40) / 120 for v in (-40, -20, 0, 20, 40, 60, 80)), 2),
    "Hydraulic": ("HYDRAULIC", "P.S.I.", (0, 500, 1000, 1500),
                  (-135, -45, 45, 135), 5),
}

P51_ARCS = {
    "Airspeed": [(98, 146, (198, 46, 36))],                                         # Vne ~505 MPH
    "Rpm": [(4, 73, (56, 144, 62)), (73, 96, (214, 168, 42)), (96, 135, (198, 46, 36))],
    "Boost": [(-77, 4, (56, 144, 62)), (4, 62, (214, 168, 42)), (62, 135, (198, 46, 36))],
    "Coolant": [(-19, 77, (56, 144, 62)), (77, 98, (214, 168, 42)), (98, 135, (198, 46, 36))],
    "EngineGage": [(-45, 56, (56, 144, 62)), (56, 90, (214, 168, 42)), (90, 135, (198, 46, 36))],
    "Fuel": [(-135, -91, (198, 46, 36))],
    "FuelRear": [(-135, -90, (198, 46, 36))],
    "Suction": [(-35, -18, (56, 144, 62))],
    "Hydraulic": [(9, 63, (56, 144, 62))],
    "Oxygen": [(-135, -108, (198, 46, 36))],
}

P51_LUMINOUS = {"Airspeed", "Horizon", "Climb", "Altitude", "AltitudeThousands", "Direction", "Turn", "Compass", "Rpm", "Boost", "Clock"}

P51_AN_CODES = {
    "Airspeed": "AN 5736-1",
    "Altitude": "AN 5760-4B",
    "Climb": "AN 5825-1",
    "Turn": "AN 5820-1",
    "Rpm": "AN 5530-2",
    "Boost": "AN 5770-2",
    "Coolant": "AN 5790-6",
    "EngineGage": "AN 5795-6 · 5771-1/2",
    "Fuel": "AN 5772-4",
    "Suction": "AN 5771-1",
    "Hydraulic": "AN 5771-4",
    "Oxygen": "AN 6021-1A",
}

P51_STATIC_POINTERS = {
    "Oxygen": 65.0,
    "SightRheostat": 0.0,
    "Suction": -27.0,
    "Carb": 28.0,
    "Hydraulic": 45.0,
}

P51_PLACARDS = {
    "Sight": ("FIXED · FIXED & GYRO · GYRO", "DIM     ·     BRIGHT"),
    "Gear": ("LANDING GEAR", "UP  -  NEUTRAL  -  DOWN"),
    "Trim": ("TRIM TABS", "RUDDER  /  ELEV  /  AIL"),
    "Power": ("ENGINE CONTROLS", "THROTTLE  /  RPM  /  MIX"),
    "Electrical": ("SWITCH PANEL", "BAT  -  GEN  -  LIGHTS"),
    "Radio": ("SCR-522-A", "A    B    C    D    OFF"),
    "Limits": ("P-51D-25-NA", "MAX DIVING  505  M.P.H."),
    "Release": ("CANOPY EMERGENCY", "PULL  RED  HANDLE"),
    "FuelSelector": ("FUEL SELECTOR", "L.WING - R.WING - FUS - OFF"),
    "Flaps": ("WING FLAPS", "UP  10  20  30  40  50"),
    "OxygenReg": ("OXYGEN DILUTER", "AUTO MIX  /  100%"),
    "Armament": ("ARMAMENT", "GUNS  /  SIGHT  /  ROCKETS"),
    "Ignition": ("MAGNETO SWITCH", "OFF  -  R  -  L  -  BOTH"),
    "CoolantDoor": ("RADIATOR FLAPS", "AUTO  -  OPEN  -  CLOSE"),
    "FootRest": ("KEEP FEET ON PEDALS", "NO STEP"),
}

# Placard plate size in metres (reading length, text height). The atlas draws each
# placard in a band of exactly this aspect and the geometry maps only that band, so
# the lettering is never stretched (a square tile on a 5:1 plate squashed the text).
P51_PLACARD_SIZES = {
    "Sight": (.048, .014),
    "Gear": (.052, .016),
    "Trim": (.068, .022),
    "Power": (.056, .028),
    "Electrical": (.052, .044),
    "Radio": (.050, .040),
    "Limits": (.048, .015),
    "Release": (.054, .016),
    "FuelSelector": (.058, .016),
    "Flaps": (.056, .018),
    "OxygenReg": (.060, .044),
    "Armament": (.062, .014),
    "Ignition": (.042, .014),
    "CoolantDoor": (.046, .014),
    "FootRest": (.054, .018),
}

P51_SLOTS = {key: i for i, key in enumerate(P51_DIALS)}
P51_SLOTS.update({key: i for i, key in enumerate(P51_PLACARDS, len(P51_SLOTS))})
P51_SLOTS["K14Arc"] = len(P51_SLOTS)
assert len(P51_SLOTS) <= ATLAS_COLS * ATLAS_COLS, f"Atlas overflow: {len(P51_SLOTS)}"
assert set(P51_PLACARD_SIZES) == set(P51_PLACARDS), "every placard needs a plate size"


def placard_band(key: str) -> tuple[float, float]:
    """Return the (v0, v1) tile band a placard's art occupies (aspect = plate aspect)."""
    length, height = P51_PLACARD_SIZES[key]
    half = 0.5 * min(1.0, height / length)
    return 0.5 - half, 0.5 + half


def write_p51d_atlas(output_path: str) -> None:
    """Render high-detail 2K USAAF P-51D-25 instrument faces and etched placards."""
    import random
    from PIL import Image, ImageDraw, ImageFont

    fonts = {
        sz: ImageFont.load_default(size=sz)
        for sz in (14, 16, 18, 20, 22, 24, 26, 28, 32, 36, 42, 46, 52)
    }

    def draw_text(draw, pt, text, sz, col):
        draw.text(pt, str(text), font=fonts[sz], fill=col, anchor="mm")

    def radial_shadow(tile):
        c = TILE_ART * 0.5
        inv_c = 1.0 / c
        px = tile.load()
        for y in range(TILE_ART):
            dy = (y - c) * inv_c
            dy2 = dy * dy
            for x in range(TILE_ART):
                dx = (x - c) * inv_c
                r = math.sqrt(dx * dx + dy2)
                if r > 0.74:
                    t = min(1.0, (r - 0.74) / 0.26)
                    shade = 1.0 - 0.48 * (t * t)
                else:
                    shade = 1.0 + 0.05 * (1.0 - r / 0.74)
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

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (24, 26, 24))
    c = TILE_ART * 0.5

    def paste_tile(idx, tile):
        small = tile.resize((ATLAS_CELL - 4, ATLAS_CELL - 4), Image.Resampling.LANCZOS)
        atlas.paste(small, ((idx % ATLAS_COLS) * ATLAS_CELL + 2, (idx // ATLAS_COLS) * ATLAS_CELL + 2))

    # 1. Instrument dials
    for idx, (name, spec) in enumerate(P51_DIALS.items()):
        rng = random.Random(idx * 131 + 7)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(22, 31) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((TILE_ART, TILE_ART), Image.Resampling.BICUBIC)
        fine_l = fine.resize((TILE_ART, TILE_ART), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (TILE_ART, TILE_ART))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(TILE_ART):
            for xx in range(TILE_ART):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(12, v), max(13, v + 1), max(12, v - 1))
        draw = ImageDraw.Draw(tile)
        if name in P51_LUMINOUS:
            ink = (234, 236, 198)
            muted = (170, 174, 146)
        else:
            ink = (224, 222, 206)
            muted = (158, 158, 144)

        def pt(deg, rad):
            a = math.radians(deg)
            return c + rad * math.sin(a), c - rad * math.cos(a)

        label, unit, marks, angles, divs = spec
        # Subtle outer dial mask ring
        draw.ellipse((14, 14, TILE_ART - 14, TILE_ART - 14), outline=(44, 46, 44), width=4)

        # Colored operational limit arcs (PIL 0 deg = 3 o'clock, so subtract 90 from CW-from-12)
        for a0, a1, col in P51_ARCS.get(name, []):
            draw.arc((36, 36, TILE_ART - 36, TILE_ART - 36), a0 - 90, a1 - 90, fill=col, width=10)

        # Scale ticks & numerals
        for j, (mark, angle) in enumerate(zip(marks, angles)):
            p_out = pt(angle, 220)
            p_in = pt(angle, 186)
            draw.line((p_out, p_in), fill=ink, width=5)
            num_r = 144 if name == "Compass" else (148 if len(marks) <= 10 else 156)
            num_sz = 42 if name == "Compass" else (36 if len(marks) <= 8 else (32 if len(marks) <= 10 else 28))
            draw_text(draw, pt(angle, num_r), mark, num_sz, ink)
            end = angles[j + 1] if j + 1 < len(angles) else (
                angles[0] + 360 if name in {"Altitude", "AltitudeThousands", "Compass", "Clock"} else angle
            )
            if end > angle and divs > 1:
                for k in range(1, divs):
                    sub_a = angle + (end - angle) * k / divs
                    sub_in = 198 if (divs == 5 and k % 2 == 0) else 206
                    draw.line((pt(sub_a, 220), pt(sub_a, sub_in)), fill=muted, width=3)

        # Special dial artwork
        if name == "Horizon":
            for a in range(-60, 61, 15):
                w = 6 if a % 30 == 0 else 4
                draw.line((pt(a, 220), pt(a, 194 if a % 30 == 0 else 204)), fill=ink, width=w)
            draw.polygon([(c - 12, 54), (c + 12, 54), (c, 74)], fill=ink)
        elif name == "Turn":
            # Inclinometer curved glass tube at lower center
            draw.arc((106, 212, 406, 356), 34, 146, fill=(44, 46, 42), width=32)
            draw.arc((114, 220, 398, 348), 36, 144, fill=(142, 148, 136), width=22)
            for cx_l in (c - 22, c + 22):
                draw.line((cx_l, 326, cx_l, 354), fill=(24, 24, 22), width=5)
            # Upper doghouse reference marks
            for tx in (c - 64, c, c + 64):
                draw.rectangle((tx - 6, 74, tx + 6, 102), fill=ink)
        elif name == "Altitude":
            # Kollsman barometric pressure window at 3 o'clock
            draw.rounded_rectangle((334, 232, 412, 280), radius=6, fill=(16, 18, 16), outline=muted, width=2)
            draw_text(draw, (373, 256), "29.92", 18, ink)
        elif name == "Oxygen":
            # Flow indicator blinker box at top center
            draw.rounded_rectangle((204, 114, 308, 162), radius=8, fill=(18, 20, 18), outline=muted, width=2)
            draw.ellipse((238, 122, 274, 154), fill=(190, 198, 178))
        elif name == "EngineGage":
            # Parked inner fuel/oil-pressure pointers beneath the live oil-temperature needle.
            for pa, r_tip in ((67.5, 118), (67.5, 90)):
                draw.line((pt(pa + 180, 24), pt(pa, r_tip)), fill=muted, width=6)
            draw_text(draw, (c - 62, c + 96), "OIL", 16, muted)
            draw_text(draw, (c + 62, c + 96), "FUEL", 16, muted)
        elif name == "Direction":
            # Sperry Directional Gyro: horizontal compass-drum window + upper heading bezel.
            draw.rounded_rectangle((74, 140, TILE_ART - 74, 304), radius=14,
                                   fill=(18, 20, 18), outline=(74, 78, 72), width=6)
            draw.rounded_rectangle((90, 156, TILE_ART - 90, 288), radius=8,
                                   fill=(14, 16, 15), outline=(44, 48, 44), width=3)
            draw.polygon([(c - 14, 134), (c + 14, 134), (c, 162)], fill=ink)
            draw.text((c, 108), "DIRECTIONAL GYRO", font=fonts[20], fill=muted, anchor="mm")
            draw.ellipse((c - 28, 354, c + 28, 410), fill=(32, 34, 32), outline=(88, 90, 82), width=4)
            draw.text((c, 438), "CAGE · SET", font=fonts[16], fill=muted, anchor="mm")
        elif name == "OxygenFlow":
            draw.ellipse((c - 92, c - 92, c + 92, c + 92), fill=(20, 24, 20), outline=(84, 96, 86), width=5)
            draw.rectangle((c - 48, c - 16, c + 48, c + 16), fill=(194, 206, 184))
            draw_text(draw, (c, c - 134), "OXYGEN FLOW", 22, ink)
            draw_text(draw, (c, c + 132), "BLINKER", 18, muted)

        if label:
            draw_text(draw, (c, 184 if name != "Oxygen" else 196), label, 22 if len(label) > 11 else 26, muted)
        if unit:
            draw_text(draw, (c, 324 if name != "Turn" else 224), unit, 22, ink)
        if name in P51_AN_CODES:
            draw_text(draw, (c, 450), P51_AN_CODES[name], 14, (124, 124, 112))

        # Draw crisp static needles for non-telemetry auxiliary dials so they look alive
        if name in P51_STATIC_POINTERS:
            pa = P51_STATIC_POINTERS[name]
            tip = pt(pa, 176)
            tail = pt(pa + 180, 44)
            draw.line((tail, tip), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=muted, width=3)
        elif name == "Clock":
            for ang, r_l, w_l in ((-55, 115, 10), (72, 170, 7), (15, 190, 3)):
                draw.line((c, c, *pt(ang, r_l)), fill=ink, width=w_l)
            draw.ellipse((c - 12, c - 12, c + 12, c + 12), fill=(36, 38, 36), outline=muted, width=2)

        radial_shadow(tile)
        paste_tile(idx, tile)

    # 2. Etched USAAF black-anodized & aluminum data placards
    # Each placard is drawn in a horizontal band with the aspect of its plate
    # (P51_PLACARD_SIZES); the geometry samples only that band.
    def fit_font(text, max_w, max_h):
        size = max(8, int(max_h))
        while size > 8:
            font = ImageFont.load_default(size=size)
            x0, y0, x1, y1 = font.getbbox(text)
            if x1 - x0 <= max_w and y1 - y0 <= max_h:
                return font
            size -= 1
        return ImageFont.load_default(size=8)

    for name, (top_txt, bot_txt) in P51_PLACARDS.items():
        idx = P51_SLOTS[name]
        tile = Image.new("RGB", (TILE_ART, TILE_ART), (22, 24, 22))
        draw = ImageDraw.Draw(tile)
        v0, v1 = placard_band(name)
        y_top = (1.0 - v1) * TILE_ART
        band = (v1 - v0) * TILE_ART
        y_bot = y_top + band
        edge = max(3, int(band * 0.035))
        draw.rounded_rectangle((3, y_top + 2, TILE_ART - 3, y_bot - 2), radius=max(4, int(band * 0.08)),
                               fill=(28, 30, 28), outline=(188, 186, 166), width=edge)
        inset = edge + max(3, int(band * 0.04))
        draw.rounded_rectangle((inset, y_top + inset, TILE_ART - inset, y_bot - inset),
                               radius=max(3, int(band * 0.05)), outline=(118, 118, 104), width=2)
        rr = max(3, int(band * 0.045))
        for rx, ry in ((inset + 2 * rr, y_top + inset + 2 * rr), (TILE_ART - inset - 2 * rr, y_top + inset + 2 * rr),
                       (inset + 2 * rr, y_bot - inset - 2 * rr), (TILE_ART - inset - 2 * rr, y_bot - inset - 2 * rr)):
            draw.ellipse((rx - rr, ry - rr, rx + rr, ry + rr), fill=(160, 164, 152), outline=(64, 66, 60), width=1)
        text_w = TILE_ART - 2 * inset - 8 * rr
        top_font = fit_font(top_txt, text_w, band * 0.28)
        bot_font = fit_font(bot_txt, text_w, band * 0.19)
        draw.text((c, y_top + band * 0.33), top_txt, font=top_font, fill=(232, 230, 212), anchor="mm")
        draw.line((inset + 6 * rr, y_top + band * 0.55, TILE_ART - inset - 6 * rr, y_top + band * 0.55),
                  fill=(142, 142, 126), width=max(1, int(band * 0.012)))
        draw.text((c, y_top + band * 0.74), bot_txt, font=bot_font, fill=(196, 194, 174), anchor="mm")
        paste_tile(idx, tile)

    # K-14A semi-circular wingspan/range scale arc (120..30)
    arc_tile = Image.new("RGB", (TILE_ART, TILE_ART), (22, 24, 24))
    ad = ImageDraw.Draw(arc_tile)
    ad.ellipse((14, 14, TILE_ART - 14, TILE_ART - 14), fill=(26, 28, 28), outline=(72, 76, 74), width=3)
    ad.arc((38, 38, TILE_ART - 38, TILE_ART - 38), 198, 342, fill=(226, 224, 210), width=4)
    for val, ang in ((120, -68), (100, -48), (80, -28), (70, -14), (60, 0), (50, 16), (40, 34), (30, 56)):
        a = math.radians(ang)
        p0 = (c + 218 * math.sin(a), c - 218 * math.cos(a))
        p1 = (c + 194 * math.sin(a), c - 194 * math.cos(a))
        ad.line((p0, p1), fill=(236, 234, 218), width=5)
        ad.text((c + 166 * math.sin(a), c - 166 * math.cos(a)), str(val), font=fonts[22], fill=(236, 234, 218), anchor="mm")
    for sub in range(-68, 57, 4):
        a = math.radians(sub)
        ad.line(((c + 216 * math.sin(a), c - 216 * math.cos(a)),
                 (c + 204 * math.sin(a), c - 204 * math.cos(a))), fill=(164, 166, 156), width=2)
    paste_tile(P51_SLOTS["K14Arc"], arc_tile)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    atlas.save(output_path)


def pad_stencil_path(atlas_path: str | Path) -> Path:
    """K-14A "NO HAND HOLD" decal written next to the dial atlas by --make-atlas."""
    return Path(atlas_path).with_name("p51d_k14_pad_stencil.png")


if "--make-atlas" in sys.argv:
    idx = sys.argv.index("--make-atlas")
    write_p51d_atlas(sys.argv[idx + 1])
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from cockpit_card_audit import load_font
    from gunsight_geometry import paint_no_hand_hold
    paint_no_hand_hold(load_font).save(pad_stencil_path(sys.argv[idx + 1]))
    sys.exit(0)


# ---------------------------------------------------------------------------
# Blender Showcase Cockpit Builder
# ---------------------------------------------------------------------------

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import (  # noqa: E402
    box,
    cylinder,
    cylinder_between,
    decal_material,
    export_glb,
    image_material,
    join_cockpit_meshes,
    material,
    mesh_object,
    new_collection,
    reset_scene,
    tube_from_points,
)
from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
from cockpit_card_audit import audit_cards as audit_card_list  # noqa: E402
from cockpit_card_audit import placard_uv_corners  # noqa: E402
from gunsight_geometry import PAD_STENCIL_ASPECT, DCushion, corner_ear  # noqa: E402


# Pilot station fit (Spec 0056 Wave 1.1): place the pilot under the teardrop bubble crown
# (y = +0.460 m world, 242 mm headroom, 0.701 m behind the armoured windscreen) and seat
# the peaked instrument panel directly inside the windscreen rear bow (y ≈ 0.990..1.015)
# with a short ~40 mm ANA 613 glare deck instead of a deep sunken tunnel.
PILOT_DY = 0.56
PANEL_DZ = -0.020
# The cockpit HoodPane follows the exterior bubble down to its trimmed skirt edge;
# one slim lower canopy frame bridges from the sill deck up onto the lower glazing.
HOOD_SILL_RISE = 0.036
HOOD_SKIRT_STEPS = 5


def _bvh_from_objects(objs: list[bpy.types.Object]) -> BVHTree:
    verts: list[Vector] = []
    tris: list[tuple[int, int, int]] = []
    offset = 0
    for obj in objs:
        if obj is None or obj.type != "MESH":
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        mw = obj.matrix_world
        verts.extend(mw @ v.co for v in mesh.vertices)
        tris.extend((t.vertices[0] + offset, t.vertices[1] + offset, t.vertices[2] + offset)
                    for t in mesh.loop_triangles)
        offset += len(mesh.vertices)
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


WS_ARCH_Z = 0.45  # centre height of the windscreen arch sections


def windscreen_rear_edge(obj: bpy.types.Object, step_deg: float = 3.0) -> list[tuple[float, float, float]]:
    """Sample the exterior windscreen's rear glass edge as a symmetric arch.

    Returns ``(angle_deg, radius, y)`` from the sill up to the crown, where angle and
    radius are measured in the section plane about (0, y, WS_ARCH_Z) and both sides are
    folded together. The cockpit's single windscreen rear frame and the quarter-pane
    rear edges follow this line so they sit right in front of the hood's front bow.
    """
    import bmesh as _bmesh
    bm = _bmesh.new()
    bm.from_mesh(obj.data)
    bm.transform(obj.matrix_world)
    samples = []
    for edge in bm.edges:
        if not edge.is_boundary:
            continue
        for v in edge.verts:
            p = v.co
            # Rear edge only: the flat front panel's outline runs forward from y 1.08.
            if p.y < 1.078 and p.z > WS_ARCH_Z - 0.01:
                samples.append((math.degrees(math.atan2(p.z - WS_ARCH_Z, abs(p.x))),
                                math.hypot(p.x, p.z - WS_ARCH_Z), p.y))
    bm.free()
    if len(samples) < 8:
        raise RuntimeError("Exterior Canopy has no rear boundary edge to fit the windscreen frame to")
    a_min = min(a for a, _, _ in samples)
    out = []
    a = a_min
    while a < 90.0 + 1e-6:
        near = [(r, y) for aa, r, y in samples if abs(aa - a) <= step_deg]
        if near:
            out.append((a, sum(r for r, _ in near) / len(near), sum(y for _, y in near) / len(near)))
        a += step_deg
    if out[-1][0] < 90.0:
        out.append((90.0, out[-1][1], out[-1][2]))
    # Smooth interior curve slightly so sparse exterior windscreen vertices don't facet the hoop.
    for _ in range(3):
        sm = [out[0]]
        for idx in range(1, len(out) - 1):
            a_i, r_i, y_i = out[idx]
            sm.append((a_i, 0.25 * out[idx - 1][1] + 0.5 * r_i + 0.25 * out[idx + 1][1],
                       0.25 * out[idx - 1][2] + 0.5 * y_i + 0.25 * out[idx + 1][2]))
        sm.append((out[-1][0], 0.2 * out[-2][1] + 0.8 * out[-1][1], 0.2 * out[-2][2] + 0.8 * out[-1][2]))
        out = sm
    return out


def arch_lookup(arch: list[tuple[float, float, float]], angle_deg: float) -> tuple[float, float]:
    """Interpolate (radius, y) of a half arch at ``angle_deg`` (folded to 0..90)."""
    a = angle_deg if angle_deg <= 90.0 else 180.0 - angle_deg
    if a <= arch[0][0]:
        return arch[0][1], arch[0][2]
    for (a0, r0, y0), (a1, r1, y1) in zip(arch, arch[1:]):
        if a <= a1:
            f = (a - a0) / max(1e-9, a1 - a0)
            return r0 + (r1 - r0) * f, y0 + (y1 - y0) * f
    return arch[-1][1], arch[-1][2]


def load_exterior_bvhs(exterior_path: Path) -> dict[str, object]:
    """Import exterior LOD0 briefly to extract exact BVHs for canopy & fuselage."""
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Could not import exterior {exterior_path}: {res}")
    required = ("Canopy", "CanopyHoodGlass", "CanopyHoodFrame", "FuselageCenter", "FuselageFront", "FuselageRear")
    for name in required:
        if bpy.data.objects.get(name) is None:
            raise RuntimeError(f"Exterior {exterior_path} missing {name}")
    return {
        "ws_rear": windscreen_rear_edge(bpy.data.objects["Canopy"]),
        "canopy": _bvh_from_objects([bpy.data.objects["Canopy"]]),
        "hood_glass": _bvh_from_objects([bpy.data.objects["CanopyHoodGlass"]]),
        "hood_frame": _bvh_from_objects([bpy.data.objects["CanopyHoodFrame"]]),
        "fuselage_center": _bvh_from_objects([bpy.data.objects["FuselageCenter"]]),
        "hull_all": _bvh_from_objects([
            bpy.data.objects[n] for n in ("Canopy", "CanopyHoodGlass", "CanopyHoodFrame",
                                          "FuselageCenter", "FuselageFront", "FuselageRear", "ExteriorStatic")
            if bpy.data.objects.get(n) is not None
        ]),
    }


def snap_bvh(point, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(point))
    return Vector(loc) if loc is not None else Vector(point)


def sample_hood_glass_ring(y: float, bvh: BVHTree, count: int = 41, inset: float = 0.0018) -> list[tuple[float, float, float]]:
    """Sample a smooth symmetric starboard-to-port bubble canopy ring inset inside CanopyHoodGlass."""
    origin = Vector((0.0, y, 0.57))
    # Smooth analytic lower sill Z for CanopyHoodGlass (eliminates lp41 boundary facet zig-zags):
    # Rear taper (-0.51 -> z=0.608), mid cockpit (0.0 -> z=0.565), front arch (+0.96 -> z=0.478)
    t_y = max(0.0, min(1.0, (y + 0.51) / 1.47))
    z_bot = 0.608 - 0.130 * (t_y ** 0.90)
    # Find smooth outer X at z_bot by raycasting horizontally outward, falling back smoothly
    h_low, _, _, _ = bvh.ray_cast(Vector((0.0, y, z_bot)), Vector((1.0, 0.0, 0.0)), 0.7)
    if h_low is None:
        # Smooth teardrop width fallback matching lp41 CanopyHoodGlass
        x_low = 0.115 + 0.242 * math.sin(math.pi * (t_y ** 0.75) * 0.72)
    else:
        x_low = abs(h_low.x)
    ang_min = math.atan2(z_bot - origin.z, max(0.05, x_low))

    ring: list[Vector] = []
    for i in range(count):
        theta = ang_min + (math.pi - 2.0 * ang_min) * i / (count - 1)
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = bvh.ray_cast(origin, direction, 0.8)
        if hit is None:
            hit = snap_bvh(origin + direction * 0.18, bvh)
        inward = (origin - Vector((hit.x, min(y, hit.y), hit.z)))
        if inward.length_squared > 1e-8:
            inward.normalize()
        pt = Vector((hit.x, min(y, hit.y), hit.z)) + inward * inset
        ring.append(pt)
    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a = ring[i]
        b = ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        sym[i] = (x, y, z)
        sym[count - 1 - i] = (-x, y, z)
    sym[half] = (0.0, y, ring[half].z)
    return sym


def fuselage_outer_x(y: float, z: float, bvh_fc: BVHTree) -> float:
    """Return outer +X radius of FuselageCenter at (y, z) via horizontal raycast."""
    hit, _, _, _ = bvh_fc.ray_cast(Vector((0.0, y, z)), Vector((1.0, 0.0, 0.0)), 0.9)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = bvh_fc.find_nearest(Vector((0.42, y, z)))
    return abs(loc.x) if loc is not None else 0.38


def sill_z_curve(y: float) -> float:
    """Cockpit sill height along Y matching lp41 FuselageCenter opening + CanopyHoodFrame."""
    # Interpolated along FuselageCenter rim: (-0.65, 0.495) -> (0.0, 0.415) -> (0.95, 0.332)
    t = max(0.0, min(1.0, (y + 0.65) / 1.60))
    return 0.495 - 0.163 * (t ** 0.85)


def wall_x(y: float, z: float, bvh_fc: BVHTree) -> float:
    """Inner FS 34151 cockpit wall X contour strictly inside FuselageCenter."""
    outer = fuselage_outer_x(y, max(-0.12, min(0.42, z)), bvh_fc)
    # Keep inner cockpit wall 16-24 mm inside outer skin, curving in smoothly at sill
    sz = sill_z_curve(y)
    h = max(0.0, min(1.0, (z - (sz - 0.12)) / 0.12))
    sill_x = fuselage_outer_x(y, sz - 0.02, bvh_fc) - 0.020
    return min(outer - 0.020, outer - 0.020 - 0.008 * h) if z < sz else sill_x


PILOT_EYE = Vector((0.0, 0.46, 0.748))


def audit_cards(cards: list[tuple[bpy.types.Object, str]]) -> None:
    """Fail the build if a dial, placard, needle or card is back-facing, mirrored, not
    upright or stretched (shared fleet audit, tools/blender/cockpit_card_audit.py).

    "eye" cards must face the pilot eye; atlas-mapped cards must show their art
    unmirrored (dP/du x dP/dv along the face normal), upright (dP/dv along world up,
    or, for horizontal cards, pointing away from the eye) and at 1:1 texels.
    """
    audit_card_list(
        [(obj, facing, "needle" if obj.name.startswith("Needle") else "card") for obj, facing in cards],
        PILOT_EYE, "p51d-25")


def build(atlas: str, output: Path, exterior: Path) -> None:
    bvhs = load_exterior_bvhs(exterior)
    bvh_can = bvhs["canopy"]
    bvh_hood = bvhs["hood_glass"]
    bvh_fc = bvhs["fuselage_center"]
    bvh_hull = bvhs["hull_all"]

    reset_scene()
    collection = new_collection("HeroCockpit")

    # Authentic USAAF P-51D-25 material palette (mapped to showcase shaders in FighterCockpit.cs)
    panel = material("CockpitCrackle", (.032, .034, .032), .58)
    blind = material("CockpitBlind", (.022, .024, .022), .64)
    paint = material("CockpitPaint", (.155, .195, .105), .56, .12)        # FS 34151 Interior Green
    rail = material("CockpitFrame", (.125, .160, .085), .40, .24)         # Structural frames / ribs
    flange = material("CockpitFrameFlange", (.072, .095, .050), .38, .28)
    olive_drab = material("CockpitOliveDrab", (.068, .074, .036), .76, .04)  # ANA 613 anti-glare deck
    alclad = material("CockpitAlclad", (.52, .54, .56), .28, .84)         # Alclad 24S-T fuselage shoulder
    floor_plywood = material("CockpitFloorPlywood", (.030, .028, .024), .78, .02)  # Dark scuffed black-lacquered plywood
    black = material("CockpitBakelite", (.032, .028, .025), .38)
    bakelite_brown = material("CockpitBakeliteBrown", (.065, .032, .018), .40)
    alloy = material("CockpitAlloy", (.44, .46, .44), .32, .78)
    steel = material("CockpitSteel", (.32, .34, .32), .36, .74)
    silver = material("CockpitFasteners", (.30, .31, .28), .42, .64)
    brass = material("CockpitBrass", (.36, .22, .075), .40, .72)
    red = material("CockpitRed", (.38, .028, .016), .42)
    yellow = material("CockpitYellow", (.64, .38, .030), .48)
    seat_mat = material("CockpitResin", (.14, .16, .09), .48, .22)
    pad = material("CockpitLeather", (.044, .028, .020), .66)
    webbing = material("CockpitWebbing", (.32, .26, .145), .88, double_sided=True)
    rubber = material("CockpitRubber", (.024, .026, .024), .82)
    ink = material("CockpitNeedle", (.86, .84, .68), .52)
    buff = material("CockpitBall", (.78, .70, .48), .42)
    mirror_mat = material("CockpitMirror", (.55, .58, .60), .08, .92)
    glass = material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True)
    gauge_glass = material("CockpitGaugeGlass", (.60, .70, .69), .21, alpha=.065, double_sided=True)
    armour_edge_mat = material("CockpitArmourEdge", (.085, .28, .19), .14, alpha=.56, double_sided=True)
    dial = image_material("CockpitDialAtlas", atlas, roughness=.68)
    # K-14A crash-pad "NO HAND HOLD" stencil decal (the leather finish shows between the letters)
    pad_stencil = decal_material("CockpitPadStencil", str(pad_stencil_path(atlas)), roughness=.60)

    live: list[bpy.types.Object] = []
    animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []

    def mesh(name, verts, faces, mat, smooth=False):
        return mesh_object(name, verts, faces, collection, mat, smooth=smooth)

    cards: list[tuple[bpy.types.Object, str]] = []

    def card(name, verts, faces, mat, uv_fn=None, facing="eye"):
        """Planar card with the authored winding kept (mesh_object's recalc_face_normals
        flips lone faces arbitrarily, and with UVs written per loop index that mirrored
        the dial art). UVs are written per vertex index so they can never be reversed.
        ``facing`` is audited after the station shift: "eye" = front face toward the pilot."""
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
        me.update()
        obj = bpy.data.objects.new(name, me)
        collection.objects.link(obj)
        me.materials.append(mat)
        if uv_fn is not None:
            layer = me.uv_layers.new().data
            for loop in me.loops:
                layer[loop.index].uv = uv_fn(loop.vertex_index)
        cards.append((obj, facing))
        return obj

    def disc_uv(slot, n):
        """Atlas UV for vertex i of an n-gon authored at angle tau*i/n (u = right, v = up)."""
        return lambda i: atlas_uv(slot, .5 + .5 * math.cos(math.tau * i / n), .5 + .5 * math.sin(math.tau * i / n))

    def smooth_shade(obj):
        for poly in obj.data.polygons:
            poly.use_smooth = True
        return obj

    def bevel(obj, width, segments=3):
        if width > 0:
            mod = obj.modifiers.new("Machined edges", "BEVEL")
            mod.width, mod.segments = width, segments
        return obj

    def skin_thickness(obj, thickness):
        mod = obj.modifiers.new("Skin thickness", "SOLIDIFY")
        mod.thickness = thickness
        mod.offset = 0
        return obj

    def block(name, pos, size, mat, edge=.003, rotation=(0, 0, 0)):
        return bevel(box(name, pos, size, collection, mat, rotation), edge)

    def smooth_block(name, pos, size, mat, edge=.003, segments=4, rotation=(0, 0, 0)):
        return smooth_shade(bevel(box(name, pos, size, collection, mat, rotation), edge, segments=segments))

    def pipe(name, points, radius, mat, resolution=2):
        return tube_from_points(name, points, radius, collection, mat, resolution)

    def smooth_pipe(name, points, radius, mat, resolution=4):
        return smooth_shade(tube_from_points(name, points, radius, collection, mat, resolution))

    def rod(name, a, b, radius, mat, sides=16):
        return cylinder_between(name, a, b, radius, collection, mat, vertices=sides)

    def disk(name, x, y, z, r, depth, mat, n=28, axis=(0, 1, 0)):
        return cylinder(name, (x, y, z), r, depth, collection, mat, axis=axis, vertices=n)

    def smooth_disk(name, x, y, z, r, depth, mat, n=32, edge=.002, axis=(0, 1, 0)):
        return smooth_shade(bevel(disk(name, x, y, z, r, depth, mat, n, axis), edge, segments=3))

    def plate(name, xz, y, thickness, mat, edge=.003):
        n = len(xz)
        obj = mesh(name, [(x, y + off, z) for off in (0, thickness) for x, z in xz],
                   [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] +
                   [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)], mat)
        return bevel(obj, edge)

    def strip(name, a, b, width, height, mat):
        a, b = Vector(a), Vector(b)
        obj = block(name, (a + b) / 2, (width, (b - a).length, height), mat, min(width, height) * .23)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b - a).to_track_quat("Y", "Z")
        return obj

    def circular(r, y, n=44):
        return [(r * math.cos(math.tau * i / n), y, r * math.sin(math.tau * i / n)) for i in range(n)]

    def atlas_uv(slot, u, v):
        tile = ATLAS_CELL - 4
        return (((slot % ATLAS_COLS) * ATLAS_CELL + 2 + tile * u) / ATLAS_SIZE,
                1.0 - ((slot // ATLAS_COLS) * ATLAS_CELL + 2 + tile * (1.0 - v)) / ATLAS_SIZE)

    def placard_label(key, centre, right, up):
        """Label quad: ``right``/``up`` are unit reading axes; the front face is right x up."""
        length, height = P51_PLACARD_SIZES[key]
        c, r_ax, u_ax = Vector(centre), Vector(right) * (length * .5), Vector(up) * (height * .5)
        pts = [c - r_ax - u_ax, c + r_ax - u_ax, c + r_ax + u_ax, c - r_ax + u_ax]
        v0, v1 = placard_band(key)
        corner_uv = ((0, v0), (1, v0), (1, v1), (0, v1))
        return card(key + " label", pts, [(0, 1, 2, 3)], dial,
                    lambda i: atlas_uv(P51_SLOTS[key], *corner_uv[i]))

    def placard(key, x, y, z, rot_x=0.0):
        """Placard facing aft (-Y). ``rot_x`` tilts it like the panel (Euler X, same as block())."""
        length, height = P51_PLACARD_SIZES[key]
        up = Vector((0.0, -math.sin(rot_x), math.cos(rot_x)))
        normal = Vector((1.0, 0.0, 0.0)).cross(up)
        b = block(key + " plate", Vector((x, y, z)) - normal * .003, (length + .004, .004, height + .004),
                  steel, .001, (rot_x, 0, 0))
        return b, placard_label(key, (x, y, z), (1.0, 0.0, 0.0), up)

    def placard_side(key, x, y, z, normal_x=1.0):
        """Placard on a fore-aft wall facing +X (normal_x > 0) or -X; reads upright from that side."""
        length, height = P51_PLACARD_SIZES[key]
        nx = 1.0 if normal_x >= 0 else -1.0
        block(key + " plate", (x - nx * .0025, y, z), (.004, length + .004, height + .004), steel, .001)
        # Viewed from +X the reader's right is +Y; from -X it is -Y.
        placard_label(key, (x, y, z), (0.0, nx, 0.0), (0.0, 0.0, 1.0))

    def placard_top(key, x, y, z, read_along="x", outboard=0.0):
        """Placard on a horizontal face. ``read_along="x"``: text runs port->starboard and
        reads from aft. ``read_along="y"``: text runs along the console and its top points
        outboard (sign of ``outboard``) so it reads upright from the seat."""
        length, height = P51_PLACARD_SIZES[key]
        if read_along == "x":
            right, up, sx, sy = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), length, height
        else:
            o = 1.0 if outboard >= 0 else -1.0
            right, up, sx, sy = (0.0, -o, 0.0), (o, 0.0, 0.0), height, length
        block(key + " plate", (x, y, z - .002), (sx + .004, sy + .004, .003), steel, .001)
        placard_label(key, (x, y, z), right, up)

    def screw(x, y, z, r=.0028, axis=(0, -1, 0)):
        disk("Screw", x, y, z, r, .0024, silver, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.82, .38, .32))).normalized()
        center = Vector((x, y, z)) + n * .0014
        rod("Screw slot", center - along * r * .60, center + along * r * .60, .00045, black, 4)

    def rivet(name, p, normal, radius, mat):
        x, y, z = p
        axis = Vector(normal).normalized()
        u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < .9 else Vector((1, 0, 0))).normalized()
        v = axis.cross(u)
        rings = [(1.0, 0), (.82, .34), (.36, .52)]
        n = 8
        verts = [Vector((x, y, z)) + radius * (h * axis + r * (math.cos(a) * u + math.sin(a) * v))
                 for r, h in rings for a in (math.tau * i / n for i in range(n))]
        return mesh(name, verts, [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                                  for i in range(len(rings) - 1) for j in range(n)]
                    + [tuple((len(rings) - 1) * n + i for i in range(n))], mat, smooth=True)

    def swept_section(name, points, profile_2d, inward_fn, mat, split_deg=30.0,
                      flange_mat=None, flange_edges=()):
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
        obj = mesh(name, verts, faces, mat, smooth=True)
        es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(split_deg)
        if flange_mat is not None and flange_edges:
            obj.data.materials.append(flange_mat)
            flange_set = set(flange_edges)
            n_strip = (n_pts - 1) * n_prof
            for idx, poly in enumerate(obj.data.polygons):
                if idx < n_strip and (idx % n_prof) in flange_set:
                    poly.material_index = 1
        return obj

    def build_smooth_knob(name, cx, cy, cz, rx, ry, rz, mat):
        n_u, n_v = 24, 14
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
        return mesh(name, verts, faces, mat, smooth=True)

    def build_pleated_boot(name, cx, cy, z0, z1, r_base, r_top, mat):
        n_rad, n_rings = 32, 17
        rings_v = []
        for i in range(n_rings):
            t = i / (n_rings - 1)
            z = z0 + (z1 - z0) * t
            base_r = r_base * (1.0 - t) ** 0.72 + r_top * (1.0 - (1.0 - t) ** 0.72)
            pleat = 0.008 * math.sin(t * math.pi * 7.0) * math.sin(t * math.pi)
            r_mean = max(r_top * 0.96, base_r + pleat)
            sq = (1.0 - t) ** 1.6
            ring = []
            for j in range(n_rad):
                a = math.tau * j / n_rad
                ca, sa = math.cos(a), math.sin(a)
                s_rad = 1.0 / ((abs(ca) ** 3.2 + abs(sa) ** 3.2) ** (1.0 / 3.2))
                rr = r_mean * ((1.0 - sq) + sq * s_rad * 0.96)
                rr *= 1.0 + 0.015 * math.sin(a * 4.0 + t * 5.0) * math.sin(t * math.pi)
                ring.append((cx + rr * ca, cy + rr * sa, z))
            rings_v.append(ring)
        verts = [p for ring in rings_v for p in ring]
        faces = [
            (i * n_rad + j, i * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + j)
            for i in range(n_rings - 1) for j in range(n_rad)
        ]
        faces.append(tuple(range(n_rad - 1, -1, -1)))
        faces.append(tuple((n_rings - 1) * n_rad + j for j in range(n_rad)))
        return mesh(name, verts, faces, mat, smooth=True)

    # -----------------------------------------------------------------------
    # 1. Watertight Fuselage Cowling, Sill Shoulders & FS 34151 Tub Skin
    #    (Seals cockpit view cleanly to FuselageFront/FuselageRear while
    #     staying strictly 1.5 mm inside FuselageCenter BVH)
    # -----------------------------------------------------------------------
    # Forward section (y = 1.045 .. 1.462): smooth cowling + anti-glare nose deck
    # Sampled from FuselageFront upper profile at y=1.460 and lofted smoothly back to
    # the windscreen sill/coaming at y=1.045 (avoids FuselageCenter's tall windscreen pillars).
    fwd_n = 33
    front_arc: list[Vector] = []
    c_front = Vector((0.0, 1.460, 0.05))
    for j in range(fwd_n):
        a = -0.18 * math.pi + (1.36 * math.pi) * j / (fwd_n - 1)
        d = Vector((math.cos(a), 0.0, math.sin(a))).normalized()
        hit, _, _, _ = bvh_fc.ray_cast(c_front, d, 0.9)
        if hit is None:
            hit = snap_bvh(c_front + d * 0.42, bvh_fc)
        inward = (c_front - Vector((hit.x, 1.460, hit.z))).normalized()
        p = Vector((hit.x, 1.462, hit.z)) + inward * 0.0020
        front_arc.append(p)

    # Rear boundary of forward cowling (y = 1.045, hugging windscreen base & instrument panel top)
    rear_arc: list[Vector] = []
    for j in range(fwd_n):
        p_f = front_arc[j]
        w_gain = 1.02 if p_f.z < 0.30 else (1.08 if abs(p_f.x) > 0.22 else 1.0)
        rx = max(-0.455, min(0.455, p_f.x * w_gain))
        rz = p_f.z - 0.025 * (1.0 - max(0.0, (p_f.z - 0.32) / 0.30))
        if p_f.z > 0.36:
            rz = min(rz, 0.602 - 0.26 * (abs(rx) / 0.36) ** 1.6)
        rear_arc.append(Vector((rx, 1.045, rz)))

    fwd_ys = [1.045 + i / 10.0 * (1.462 - 1.045) for i in range(11)]
    fwd_verts = []
    for i, yy in enumerate(fwd_ys):
        t = i / (len(fwd_ys) - 1)
        for j in range(fwd_n):
            p = rear_arc[j].lerp(front_arc[j], t)
            fwd_verts.append((p.x, yy, p.z))
    fwd_faces = [
        (i * fwd_n + j, i * fwd_n + j + 1, (i + 1) * fwd_n + j + 1, (i + 1) * fwd_n + j)
        for i in range(len(fwd_ys) - 1) for j in range(fwd_n - 1)
    ]
    fwd_shell = mesh("Forward fuselage cowling", fwd_verts, fwd_faces, alclad, smooth=True)
    fwd_shell.data.materials.append(olive_drab)
    for poly in fwd_shell.data.polygons:
        c_p = poly.center
        if c_p.z > 0.40 and abs(c_p.x) < 0.25:
            poly.material_index = 1

    # Rear turtledeck & shoulder wrap (y = -0.962 .. -0.64)
    aft_ys = [-0.962 + i / 8.0 * (-0.64 + 0.962) for i in range(9)]
    aft_n = 33
    aft_verts = []
    for yy in aft_ys:
        center = Vector((0.0, yy, 0.05))
        for j in range(aft_n):
            a = -0.18 * math.pi + (1.36 * math.pi) * j / (aft_n - 1)
            d = Vector((math.cos(a), 0.0, math.sin(a))).normalized()
            hit, _, _, _ = bvh_fc.ray_cast(center, d, 0.8)
            if hit is None:
                hit = snap_bvh(center + d * 0.36, bvh_fc)
            inward = (center - Vector((hit.x, yy, hit.z))).normalized()
            p = Vector((hit.x, yy, hit.z)) + inward * 0.0022
            aft_verts.append((p.x, yy, p.z))
    aft_faces = [
        (i * aft_n + j, i * aft_n + j + 1, (i + 1) * aft_n + j + 1, (i + 1) * aft_n + j)
        for i in range(len(aft_ys) - 1) for j in range(aft_n - 1)
    ]
    aft_shell = mesh("Aft turtledeck fairing", aft_verts, aft_faces, alclad, smooth=True)
    aft_shell.data.materials.append(olive_drab)
    for poly in aft_shell.data.polygons:
        c_p = poly.center
        if c_p.z > 0.42 and abs(c_p.x) < 0.16:
            poly.material_index = 1

    # Cockpit bay side shoulders & inner FS 34151 walls (y = -0.66 .. +1.19, enclosing advanced footwell)
    bay_ys = [-0.66 + i / 40.0 * (1.19 + 0.66) for i in range(41)]
    for s in (-1, 1):
        # Outer shoulder shell from z=-0.16 up to sill_z(y)
        nz_s = 12
        s_verts = []
        for yy in bay_ys:
            sz = sill_z_curve(yy)
            for k in range(nz_s):
                zz = -0.16 + (sz - (-0.16)) * k / (nz_s - 1)
                ox = fuselage_outer_x(yy, zz, bvh_fc) - 0.0022
                s_verts.append((s * ox, yy, zz))
        s_faces = [
            (i * nz_s + j, i * nz_s + j + 1, (i + 1) * nz_s + j + 1, (i + 1) * nz_s + j)
            for i in range(len(bay_ys) - 1) for j in range(nz_s - 1)
        ]
        mesh("Fuselage shoulder skin", s_verts, s_faces if s < 0 else [f[::-1] for f in s_faces], alclad, smooth=True)

        # Sill top deck closing gap between outer Alclad skin and inner FS 34151 cockpit wall
        deck_verts = []
        for yy in bay_ys:
            sz = sill_z_curve(yy)
            ox = fuselage_outer_x(yy, sz - 0.005, bvh_fc) - 0.0022
            ix = wall_x(yy, sz, bvh_fc)
            deck_verts.append((s * ox, yy, sz))
            deck_verts.append((s * ix, yy, sz))
        deck_faces = [
            (i * 2, i * 2 + 1, (i + 1) * 2 + 1, (i + 1) * 2)
            for i in range(len(bay_ys) - 1)
        ]
        mesh("Cockpit sill deck", deck_verts, deck_faces if s < 0 else [f[::-1] for f in deck_faces], rail, smooth=True)

        # Inner FS 34151 sidewall skin from floor (-0.12) up to sill_z(y)
        nz_w = 14
        w_verts = []
        for yy in bay_ys:
            sz = sill_z_curve(yy)
            for k in range(nz_w):
                zz = -0.12 + (sz - (-0.12)) * k / (nz_w - 1)
                wx = wall_x(yy, zz, bvh_fc)
                w_verts.append((s * wx, yy, zz))
        w_faces = [
            (i * nz_w + j, i * nz_w + j + 1, (i + 1) * nz_w + j + 1, (i + 1) * nz_w + j)
            for i in range(len(bay_ys) - 1) for j in range(nz_w - 1)
        ]
        skin_thickness(mesh("Sidewall inner skin", w_verts, w_faces if s > 0 else [f[::-1] for f in w_faces], paint, smooth=True), .004)

    # Dark scuffed plywood floor, narrow heel strips & sealed forward/aft bulkheads (zero light leaks!)
    block("Cockpit lower floor", (0.0, 0.28, -0.115), (.640, 1.72, .026), floor_plywood, .008)
    # Close the slot between the floor edge and the sidewall skin: with FuselageCenter
    # hidden in cockpit view the ground showed through beside the pilot's feet.
    for s in (-1, 1):
        g_ys = [-.56 + i * 1.72 / 24 for i in range(25)]
        g_verts = []
        for yy in g_ys:
            g_verts += [(s * .316, yy, -.1025), (s * (wall_x(yy, -.11, bvh_fc) + .003), yy, -.113)]
        g_faces = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(g_ys) - 1)]
        card("Floor side gutter", g_verts, g_faces if s > 0 else [f[::-1] for f in g_faces], floor_plywood, facing="up")
    # Forward firewall/footwell bulkhead at y = 1.170 (ahead of advanced pedals at y = 1.105)
    # and aft seat bulkhead at y = -0.565, contoured inside the sidewall skin.
    fw_lo, fw_mid = wall_x(1.182, -.12, bvh_fc) - .002, wall_x(1.182, .26, bvh_fc) - .002
    fwd_bh = [(-fw_lo, -.12), (fw_lo, -.12), (fw_mid, .26), (.326, .38), (.24, .50),
              (0.0, .57), (-.24, .50), (-.326, .38), (-fw_mid, .26)]
    plate("Forward firewall bulkhead", fwd_bh, 1.170, .024, paint)
    aft_bh = [(-.315, -.12), (.315, -.12), (.295, .24), (.250, .38), (.175, .44),
              (0.0, .465), (-.175, .44), (-.250, .38), (-.295, .24)]
    plate("Aft cockpit bulkhead", aft_bh, -.565, .020, paint)

    # Center floor keel tunnel & narrow scuffed rudder heel rails (replaces bright alloy planks)
    block("Center floor keel beam", (0.0, 0.36, -0.095), (.084, 1.44, .024), rail, .004)
    # On the keel ahead of the pilot eye & behind the stick housing, clear of pushrods.
    placard_top("FootRest", 0.0, .620, -.0805)
    for s in (-1, 1):
        # Narrow scuffed steel rudder heel guide track over dark plywood floor
        block("Foot trough channel", (s * .148, .30, -.099), (.088, .92, .010), steel, .002)
        for j in (-1, 1):
            block("Foot trough lip", (s * .148 + j * .045, .30, -.092), (.010, .90, .014), rail, .002)
        for i in range(10):
            block("Anti-slip floor rib", (s * .148, .12 + i * .036, -.092), (.072, .011, .004), rubber, .001)
        for i in range(12):
            yy = -.18 + i * .078
            rivet("Floor channel rivet", (s * .194, yy, -.090), (0, 0, 1), .0026, silver)

        # 6 transverse FS 34151 pressed C-channel sidewall ribs + rivets
        for yy in (-.52, -.26, .00, .28, .56, .84, 1.08):
            sz = sill_z_curve(yy)
            pts_r = []
            for k in range(18):
                zz = -.08 + (sz - 0.01 + .08) * k / 17.0
                wx = wall_x(yy, zz, bvh_fc)
                pts_r.append((s * (wx - .009), yy, zz))
            swept_section("Sidewall rib channel", pts_r,
                          [(-.008, -.004), (.008, -.004), (.010, .008), (.006, .012), (-.006, .012), (-.010, .008)],
                          lambda _p, sg=s: Vector((-sg, 0.0, 0.0)), rail, split_deg=28.0)
            for k in range(2, 16, 3):
                p = pts_r[k]
                rivet("Rib flange rivet", (p[0] - s * .010, yy, p[2]), (-s, 0, 0), .0024, silver)

        # Longitudinal structural longerons / stringers + sill coaming tube
        for zz_frac in (.22, .48, .76):
            long_pts = []
            for yy in (-.58, -.30, .00, .30, .60, .90, 1.14):
                zz = -.08 + (sill_z_curve(yy) + .08) * zz_frac
                long_pts.append((s * (wall_x(yy, zz, bvh_fc) - .007), yy, zz))
            swept_section("Sidewall stringer", long_pts,
                          [(-.007, -.004), (.007, -.004), (.007, .009), (-.007, .009)],
                          lambda _p, sg=s: Vector((-sg, 0.0, 0.0)), rail, split_deg=28.0)

        # Cockpit sill coaming lip
        sill_pts = [(s * (wall_x(yy, sill_z_curve(yy), bvh_fc) - .004), yy, sill_z_curve(yy) + .003)
                    for yy in (-.62, -.38, -.14, .12, .38, .64, .88, 1.10)]
        swept_section("Cockpit sill rail", sill_pts,
                      [(-.011, -.005), (.011, -.005), (.012, .007), (-.012, .007)],
                      lambda _p, sg=s: Vector((-sg * 0.6, 0.0, -0.8)).normalized(), rail, split_deg=26.0)

        # Sidewall hydraulic/electrical looms + steel clamps (deep inside wall_x so zero exterior poke!)
        for j in range(3):
            zz_off = .028 + j * .015
            wire = [(s * (wall_x(yy, zz_off, bvh_fc) - .024), yy, zz_off)
                    for yy in (-.52, -.16, .22, .62, 1.02)]
            smooth_pipe("Sidewall wire loom", wire, .0036, rubber if j != 1 else brass, resolution=2)
        for yy in (-.40, .02, .44, .88):
            wx = wall_x(yy, .045, bvh_fc)
            # Saddle runs from the wall skin over the loom (it floated 20 mm off the wall).
            block("Loom clamp saddle", (s * (wx - .0135), yy, .045), (.027, .016, .046), steel, .002)

    # -----------------------------------------------------------------------
    # 2. Tear-Drop Bubble Canopy, Armored Windscreen & Framing (BVH-fitted!)
    # -----------------------------------------------------------------------
    # The hood glass ends at y 0.953 (sill) .. 0.992 (crown); rings beyond it fell back to
    # shrunken nearest-point samples and produced a deformed front ring and bow. The
    # exterior hood frame's front bow (y 0.95-1.04, visible in cockpit view) closes it.
    hood_ys = [-0.51 + i / 36.0 * (0.95 + 0.51) for i in range(37)]

    def extend_ring_to_sill(ring, y):
        """Continue the bubble down the trimmed single-surface CanopyHoodGlass skirt."""
        sz = sill_z_curve(y)
        z_t = sz + HOOD_SILL_RISE
        x_end, _, z_end = ring[0]
        tail = []
        for k in range(1, HOOD_SKIRT_STEPS + 1):
            f = k / HOOD_SKIRT_STEPS
            zz = z_end + (z_t - z_end) * f
            # Raycast exterior hood glass first so HoodPane never overhangs CanopyHoodFrame.
            hit, _, _, _ = bvh_hood.ray_cast(Vector((0.0, y, zz)), Vector((1.0, 0.0, 0.0)), 0.8)
            if hit is not None:
                xx, yy_pt, zz_pt = hit.x - 0.0022, y, zz
            else:
                loc = snap_bvh((x_end, y, zz), bvh_hood)
                xx, yy_pt, zz_pt = max(0.05, loc.x - 0.0022), loc.y, loc.z
            tail.append((xx, yy_pt, zz_pt))
        return [*reversed(tail), *ring, *[(-x, yy, zz) for x, yy, zz in tail]]

    hood_rings = [extend_ring_to_sill(sample_hood_glass_ring(yy, bvh_hood, count=41, inset=0.0018), yy)
                  for yy in hood_ys]
    nh = len(hood_rings[0])
    hood_pane = mesh("HoodPane", [p for rg in hood_rings for p in rg],
                     [(i * nh + j, i * nh + j + 1, (i + 1) * nh + j + 1, (i + 1) * nh + j)
                      for i in range(len(hood_rings) - 1) for j in range(nh - 1)],
                     glass, smooth=True)
    live.append(hood_pane)

    # Windscreen rear frame line W: the exterior windscreen's rear glass edge (sill ->
    # crown -> sill), 3 mm inside the glass. ONE frame follows it, directly in front of
    # the exterior hood's front bow; the armour top corners and quarter panes end on it.
    ws_arch = bvhs["ws_rear"]
    ws_a_lo = ws_arch[0][0] + 1.0

    def arch_angle(p):
        return math.degrees(math.atan2(p.z - WS_ARCH_Z, abs(p.x)))

    def ws_frame_point(angle_deg, side, inset=.003):
        r, y = arch_lookup(ws_arch, angle_deg)
        a = math.radians(angle_deg)
        return Vector((side * (r - inset) * math.cos(a), y, WS_ARCH_Z + (r - inset) * math.sin(a)))

    # Flat armored front windscreen (ArmourPane) + 22 mm optical laminated bevel (ArmourEdge)
    # Sampled directly on Canopy BVH flat front plane (inset 2 mm), with top corners seated
    # directly onto ws_arch so A-pillars meet the single curved windscreen rear frame cleanly.
    def ws_pt(x, y):
        h, _, _, _ = bvh_can.ray_cast(Vector((x, y, 0.45)), Vector((0.0, 0.0, 1.0)), 0.7)
        if h is None:
            h = snap_bvh((x, y, 0.70), bvh_can)
        return Vector((x, h.y - 0.002, h.z - 0.002))

    c_fl = ws_pt(-0.138, 1.448)
    c_fr = Vector((-c_fl.x, c_fl.y, c_fl.z))
    # Solve angle along ws_arch where half-width equals 0.128 m
    a_lo_b, a_hi_b = ws_a_lo, 89.5
    for _ in range(30):
        a_mid = 0.5 * (a_lo_b + a_hi_b)
        if ws_frame_point(a_mid, 1, inset=.002).x > 0.128:
            a_lo_b = a_mid
        else:
            a_hi_b = a_mid
    c_tr = ws_frame_point(0.5 * (a_lo_b + a_hi_b), 1, inset=.002)
    c_tl = Vector((-c_tr.x, c_tr.y, c_tr.z))
    ws_corners = [tuple(c_fl), tuple(c_fr), tuple(c_tr), tuple(c_tl)]

    armour_pane = mesh("ArmourPane", ws_corners, [(0, 1, 2, 3)], glass)
    auv = armour_pane.data.uv_layers.new().data
    for i, coord in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        auv[i].uv = coord
    live.append(armour_pane)

    pane_n = (c_fr - c_fl).cross(c_tl - c_fl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    inner_glass = [Vector(v) + pane_n * 0.020 for v in ws_corners]
    g_ctr = sum(inner_glass, Vector((0, 0, 0))) / 4.0
    inner_chamfer = [p + (g_ctr - p).normalized() * 0.004 for p in inner_glass]
    # Omit top edge i==2 so no flat glass edge cuts chord-wise beneath curved Windscreen rear frame.
    armour_edge = mesh("ArmourEdge", [*ws_corners, *inner_chamfer],
                       [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in (0, 1, 3)],
                       armour_edge_mat, smooth=False)
    live.append(armour_edge)

    def canopy_point(y, angle_deg, side, inset=.002):
        """In-plane ray hit on the windscreen at section y (searching upward on a miss)."""
        origin = Vector((0.0, y, WS_ARCH_Z))
        for bump in range(0, 21):
            a = math.radians(angle_deg + bump)
            d = Vector((side * math.cos(a), 0.0, math.sin(a)))
            hit, _, _, _ = bvh_can.ray_cast(origin, d, 0.8)
            if hit is not None:
                return hit - d * inset
        return snap_bvh(origin + Vector((side * .3, 0.0, .1)), bvh_can)

    quarters = []
    for s in (-1, 1):
        c_lo = c_fr if s > 0 else c_fl
        c_hi = c_tr if s > 0 else c_tl
        a_fl, a_tl = arch_angle(c_lo), arch_angle(c_hi)

        def front_y(angle_deg, c_lo=c_lo, c_hi=c_hi, a_fl=a_fl, a_tl=a_tl):
            """Front edge of the quarter: the windscreen nose (y 1.455), then the armour side edge."""
            if angle_deg <= a_fl:
                return 1.455
            lo, hi = 0.0, 1.0
            for _ in range(30):
                mid = 0.5 * (lo + hi)
                if arch_angle(c_lo.lerp(c_hi, mid)) < angle_deg:
                    lo = mid
                else:
                    hi = mid
            return c_lo.lerp(c_hi, 0.5 * (lo + hi)).y

        n_cols, n_rows = 14, 12
        cols = [ws_a_lo + (a_tl - ws_a_lo) * j / (n_cols - 1) for j in range(n_cols)]
        grid = []
        for a_j in cols:
            y_r = arch_lookup(ws_arch, a_j)[1] + .002
            y_f = max(y_r + .004, front_y(a_j))
            grid.append([canopy_point(y_r + (y_f - y_r) * k / (n_rows - 1), a_j, s) for k in range(n_rows)])
        q_faces = [(j * n_rows + k, j * n_rows + k + 1, (j + 1) * n_rows + k + 1, (j + 1) * n_rows + k)
                   for j in range(n_cols - 1) for k in range(n_rows - 1)]
        quarters.append(mesh("Perspex quarter", [tuple(p) for col in grid for p in col], q_faces, glass, smooth=True))

        # Lower sill extrusion along the quarter's bottom edge, then a fairing skin down
        # into the forward cowling shoulder.
        sill_edge = [tuple(p) for p in grid[0]]
        q_prof = [(-.009, .000), (.009, .000), (.010, .004), (.009, .011),
                  (.006, .013), (-.006, .013), (-.009, .011), (-.010, .004)]
        swept_section("Windscreen sill extrusion", sill_edge, q_prof,
                      lambda _p, sg=s: Vector((-sg * 0.85, -0.1, -0.5)).normalized(), rail, split_deg=28.0)
        # Fairing foot stays 3 mm inside the fuselage skin (x * 1.06 overhung the
        # narrowing nose by up to 117 mm once the quarter reached the real sill).
        cowling_edge = []
        for p in sill_edge:
            z_b = min(p[2] - .095, .365)
            cowling_edge.append((s * (fuselage_outer_x(p[1], z_b, bvh_fc) - .003), p[1], z_b))
        ns_f = len(sill_edge)
        skin_thickness(mesh("Windscreen sill fairing", sill_edge + cowling_edge,
                            [(i, i + 1, ns_f + i + 1, ns_f + i) for i in range(ns_f - 1)]
                            if s > 0 else
                            [(i, ns_f + i, ns_f + i + 1, i + 1) for i in range(ns_f - 1)],
                            rail, True), .004)

    qp = join_cockpit_meshes("QuarterPanes", quarters, collection)
    qp.data.name = "QuarterPanes"
    live.append(qp)

    # The single windscreen rear frame: sill -> crown -> sill along W. Its front lip
    # overlaps the quarter and armour glass edges; its aft flange tucks under the
    # exterior hood bow, so from the seat the bow and this frame read as one member.
    arch_angles = [ws_a_lo + (90.0 - ws_a_lo) * i / 48 for i in range(49)]
    arch_angles = arch_angles + [180.0 - a for a in reversed(arch_angles[:-1])]
    ws_rear = [tuple(ws_frame_point(a if a <= 90.0 else 180.0 - a, 1 if a <= 90.0 else -1)) for a in arch_angles]
    # (forward, inward depth); swept_section's u axis points aft on this traversal.
    # The outward lip (depth < 0) exists only at the aft end, inside the hood bow.
    ws_rear_prof = [(.020, -.002), (.020, .008), (.012, .016), (-.006, .016), (-.016, .010),
                    (-.040, .006), (-.040, -.012), (-.035, -.012), (-.035, .000), (-.010, .000)]
    swept_section("Windscreen rear frame", ws_rear, [(-f, d) for f, d in ws_rear_prof],
                  lambda p: Vector((0.0, p[1], WS_ARCH_Z)) - Vector(p), rail, split_deg=26.0,
                  flange_mat=flange, flange_edges=(5, 6))
    for a in arch_angles[2:-2:4]:
        side = 1 if a <= 90.0 else -1
        p = ws_frame_point(a if a <= 90.0 else 180.0 - a, side, inset=.003 + .016)
        in_n = (Vector((0.0, p.y, WS_ARCH_Z)) - p).normalized()
        rivet("Windscreen frame rivet", tuple(p + Vector((0.0, .004, 0.0))), tuple(in_n), .0022, alloy)

    # Flat armored front windscreen frame channels + rubber glazing bead + machined hex bolts
    ws_frame_prof = [
        (-.012, .000), (.012, .000), (.014, .003), (.013, .012),
        (.009, .015), (.008, .020), (.005, .022), (-.005, .022),
        (-.008, .020), (-.009, .015), (-.013, .012), (-.014, .003),
    ]
    gasket_prof = [(-.0022, .0005), (.0022, .0005), (.0026, .0032), (-.0026, .0032)]
    ws_ctr = Vector((0.0, 1.28, 0.70))
    # Omit redundant straight horizontal top bar (i == 2) so A-pillars join cleanly into the
    # single curved Windscreen rear frame with zero double-bar sky slit or protruding top corners.
    for i in (0, 1, 3):
        a = Vector(ws_corners[i])
        b = Vector(ws_corners[(i + 1) % 4])
        if i == 1:
            b = b.lerp(a, 0.015)
        elif i == 3:
            a = a.lerp(b, 0.015)
        n_seg = 6
        pts_f = [a.lerp(b, k / n_seg) for k in range(n_seg + 1)]
        pts_s = []
        for p in pts_f:
            to_c = (ws_ctr - p)
            to_c_pl = (to_c - pane_n * to_c.dot(pane_n)).normalized()
            pts_s.append(p + to_c_pl * 0.0115 + pane_n * 0.0015)
        swept_section("Flat windscreen channel", pts_f, ws_frame_prof, lambda _p: pane_n,
                      rail, split_deg=26.0, flange_mat=flange, flange_edges=(7, 8, 9))
        swept_section("Windscreen rubber seal", pts_s, gasket_prof, lambda _p: pane_n, rubber, split_deg=35.0)
        for frac in (.18, .50, .82):
            bp = a.lerp(b, frac) + pane_n * 0.022
            disk("Windscreen hex bolt", bp.x, bp.y, bp.z, .0034, .004, alloy, 6, tuple(pane_n))

    # Sliding bubble canopy framing: rear bow arch + rubber seal (the front bow is the
    # exterior hood frame, visible from the seat).
    bow_prof = [
        (-.010, .000), (.010, .000), (.011, .003), (.010, .009),
        (.007, .012), (-.007, .012), (-.010, .009), (-.011, .003),
    ]
    sec = hood_rings[0]
    ctr = Vector((0.0, sec[len(sec) // 2][1], 0.54))
    swept_section("Canopy bow arch", sec, bow_prof,
                  lambda p, c=ctr: (c - Vector(p)).normalized(), rail, split_deg=26.0,
                  flange_mat=flange, flange_edges=(4, 5, 6))
    seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.006 for p in sec]
    swept_section("Canopy rubber seal", seal_pts, gasket_prof,
                  lambda p, c=ctr: (c - Vector(p)).normalized(), rubber, split_deg=35.0)
    for j in range(4, len(sec) - 4, 5):
        p = Vector(sec[j])
        in_n = (ctr - p).normalized()
        rivet("Canopy bow rivet", tuple(p + in_n * 0.0125), tuple(in_n), .0024, alloy)

    # Slim lower canopy frame seated on the cockpit sill: the glass runs uninterrupted
    # down to it (the old rail sat on the glass edge 12-16 cm above the sill, with open
    # air below it). A solid skirt closes sill deck -> glass edge; the rail lip caps it.
    for s in (-1, 1):
        rail_pts = [ring[0 if s > 0 else -1] for ring in hood_rings]
        skirt_top = [(p[0] - s * .003, p[1], p[2] + .012) for p in rail_pts]
        skirt_bot = [(s * (fuselage_outer_x(p[1], sill_z_curve(p[1]) - 0.005, bvh_fc) - .003), p[1],
                      sill_z_curve(p[1]) - .003) for p in rail_pts]
        n_sk = len(rail_pts)
        sk_faces = [(i, i + 1, n_sk + i + 1, n_sk + i) for i in range(n_sk - 1)]
        skin_thickness(mesh("Canopy lower frame skirt", skirt_top + skirt_bot,
                            sk_faces if s > 0 else [f[::-1] for f in sk_faces], rail, True), .004)
        lip_pts = [(p[0] - s * .0030, p[1], p[2] + .0035) for p in rail_pts]
        # Slim inner cap hugging the lower HoodPane glazing edge within <= 6 mm of CanopyHoodGlass.
        rail_prof = [
            (-.006, .000), (.006, .000), (.007, .0025), (.006, .006),
            (.004, .008), (-.004, .008), (-.006, .006), (-.007, .0025),
        ]
        for i0, i1 in ((0, 13), (12, 25), (24, len(lip_pts))):
            swept_section("Canopy rail inner face", lip_pts[i0:i1], rail_prof,
                          lambda _p, sg=s: Vector((-sg * 0.85, 0.0, -0.5)).normalized(), rail, split_deg=28.0)

    # Overhead streamlined Rear-View Mirror mounted cleanly into Windscreen rear frame crown
    ws_crown = ws_frame_point(90.0, 1, inset=.003)
    mir_y, mir_z = ws_crown.y - 0.002, ws_crown.z - 0.036
    stem_bot, stem_top = mir_z + 0.008, ws_crown.z - 0.006
    block("Mirror mounting stem", (0.0, ws_crown.y, 0.5 * (stem_bot + stem_top)),
          (.014, .016, max(0.014, stem_top - stem_bot)), black, .002)
    smooth_block("Mirror housing", (0.0, mir_y, mir_z), (.088, .028, .022), black, .008, segments=4, rotation=(math.radians(-8), 0, 0))
    block("Mirror bezel", (0.0, mir_y - .013, mir_z), (.080, .004, .017), black, .001, (math.radians(-8), 0, 0))
    block("Mirror silvered face", (0.0, mir_y - .015, mir_z), (.074, .002, .013), mirror_mat, .0005, (math.radians(-8), 0, 0))

    # -----------------------------------------------------------------------
    # 3. Slanted Matte-Black Crinkle Instrument Panel, Sub-Panels & K-14A Sight
    # -----------------------------------------------------------------------
    # Everything from here to the end of section 4 is authored in the original pilot-station
    # frame and translated by PILOT_DY afterwards (the panel group also by PANEL_DZ).
    before_station = set(collection.objects)
    # Tilt panel 11 deg back at top toward pilot eye for authentic P-51D ergonomics & crisp readability
    TILT_DEG = 11.0
    TILT_RAD = math.radians(TILT_DEG)
    PANEL_Y0 = 0.425
    PANEL_Z0 = 0.440

    def p_pos(x, z, dy=0.0):
        """Convert panel-plane (x, z, forward_offset dy) to 3D aircraft coords with 8 deg tilt."""
        dz = z - PANEL_Z0
        y = PANEL_Y0 + dz * math.sin(TILT_RAD) + dy * math.cos(TILT_RAD)
        z_out = PANEL_Z0 + dz * math.cos(TILT_RAD) - dy * math.sin(TILT_RAD)
        return (x, y, z_out)

    def ped_pos(x, z, dy=0.0):
        """Vertical center-pedestal sub-panel coordinates (0 deg tilt, face y = 0.388)."""
        return (x, 0.388 + dy, z)

    # Main instrument panel board (contoured inside forward fuselage shoulders & windscreen arch)
    panel_xz = [(-.336, .258), (.336, .258), (.340, .488), (.322, .534), (.296, .572),
                (.262, .608), (.222, .636), (.142, .654), (0.0, .658), (-.142, .654),
                (-.222, .636), (-.262, .608), (-.296, .572), (-.322, .534), (-.340, .488)]
    p_verts = []
    for off in (0.0, 0.022):
        for x, z in panel_xz:
            p_verts.append(p_pos(x, z, off))
    np_n = len(panel_xz)
    p_faces = [tuple(range(np_n)), tuple(range(2 * np_n - 1, np_n - 1, -1))] + [
        (i, np_n + i, np_n + (i + 1) % np_n, (i + 1) % np_n) for i in range(np_n)
    ]
    bevel(mesh("Black instrument panel", p_verts, p_faces, black), .003)
    card("Black instrument panel face", [p_pos(x, z, -.0005) for x, z in panel_xz],
         [tuple(range(np_n))], panel, facing="eye")

    # Glare-shield coaming roll & compact ~40 mm ANA 613 glare deck into windscreen sill
    coam_pts = [p_pos(x, z + .005, -.008) for x, z in panel_xz[2:]]
    smooth_pipe("Padded leather coaming", coam_pts, .011, pad, resolution=3)
    visor_rear = [p_pos(x, z + .005, .002) for x, z in panel_xz[2:]]
    # The visor's forward edge stays on the windscreen sill (y = 1.055) after the shift.
    visor_front = [
        (x, 1.055 - PILOT_DY, z - PANEL_DZ) for x, z in (
            (.326, .435), (.318, .472), (.304, .506), (.272, .544), (.234, .572),
            (.144, .600), (0.0, .604), (-.144, .600), (-.234, .572), (-.272, .544),
            (-.304, .506), (-.318, .472), (-.326, .435))
    ]
    nv = len(visor_rear)
    skin_thickness(mesh("Instrument glare visor", [*visor_rear, *visor_front],
                        [(i, i + 1, nv + i + 1, nv + i) for i in range(nv - 1)], olive_drab, True), .006)
    for x, z in panel_xz[4:-2:2]:
        screw(*p_pos(x * 0.94, z + .004, -.018), r=.0025, axis=(0, -math.cos(TILT_RAD), math.sin(TILT_RAD)))

    # Shock-mounted Blind Flying six-pack sub-panel with 6 rubber isolation mounts
    bf_xz = [(-.278, .295), (.096, .295), (.096, .556), (-.278, .556)]
    bf_verts = [p_pos(x, z, off) for off in (-.014, -.001) for x, z in bf_xz]
    bf_n = len(bf_xz)
    bevel(mesh("Blind flying mount", bf_verts,
               [tuple(range(bf_n)), tuple(range(2 * bf_n - 1, bf_n - 1, -1))] +
               [(i, bf_n + i, bf_n + (i + 1) % bf_n, (i + 1) % bf_n) for i in range(bf_n)], black), .003)
    card("Blind flying panel face", [p_pos(x, z, -.0145) for x, z in bf_xz],
         [tuple(range(bf_n))], blind, facing="eye")
    for x, z in ((-.270, .304), (-.270, .546), (.088, .304), (.088, .546), (-.091, .304), (-.091, .546)):
        p_m = p_pos(x, z, -.016)
        ax_m = (0, -math.cos(TILT_RAD), math.sin(TILT_RAD))
        disk("Resilient mount", *p_m, .0085, .008, rubber, 16, ax_m)
        screw(*p_pos(x, z, -.020), r=.0030, axis=ax_m)

    # Stepped recessed instrument bezels + 4-corner screws + crisp dial faces + GaugeGlazing + live needles
    glazing_objs: list[bpy.types.Object] = []
    ax_panel = (0.0, -math.cos(TILT_RAD), math.sin(TILT_RAD))

    def add_instrument(name, x, z, r, action=None, dy=0.0, slim=False, tile_override=None,
                       pos_fn=p_pos, tilt_rad=TILT_RAD):
        # Stepped bezel profile (outer flange, chamfered barrel, inner shadow lip)
        ax_here = (0.0, -math.cos(tilt_rad), math.sin(tilt_rad))
        profile = (
            [(1.06, .004), (1.06, -.001), (1.03, -.005), (.98, -.007), (.91, -.004), (.89, .001)]
            if slim else
            [(1.12, .008), (1.12, -.002), (1.07, -.007), (1.03, -.012), (.98, -.013), (.91, -.009), (.88, .001)]
        )
        n = 36
        verts = []
        for rr, off in profile:
            for i in range(n):
                a = math.tau * i / n
                vx, vz = rr * r * math.cos(a), rr * r * math.sin(a)
                verts.append(pos_fn(x + vx, z + vz, dy + off))
        obj = mesh(f"{name} bezel", verts,
                   [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                    for i in range(len(profile) - 1) for j in range(n)], black, smooth=True)
        obj.data.materials.append(steel)
        for poly in list(obj.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1

        # Dial face
        tile_name = tile_override or name
        slot = P51_SLOTS[tile_name]
        f_verts = [pos_fn(x + .95 * r * math.cos(math.tau * i / n), z + .95 * r * math.sin(math.tau * i / n), dy - .0025)
                   for i in range(n)]
        card(f"{name} dial", f_verts, [tuple(range(n))], dial, disc_uv(slot, n))

        # Glass cover
        g_verts = [pos_fn(x + .90 * r * math.cos(math.tau * i / n), z + .90 * r * math.sin(math.tau * i / n), dy - .011)
                   for i in range(n)]
        glazing_objs.append(mesh(f"{name} glass", g_verts, [tuple(range(n))], gauge_glass))

        # Authentic 4-corner instrument mounting screws
        for sx in (-.79, .79):
            for sz in (-.79, .79):
                screw(*pos_fn(x + sx * r, z + sz * r, dy - .0025), r=.0022, axis=ax_here)

        # Live moving elements (pivot centered in local frame so RotationDegrees.Z rotates cleanly!)
        def make_disc_live(node_name, lx, lz, lr, ldy, mat_l, slot_l=None):
            c_pts = [(lr * math.cos(math.tau * i / 36), 0.0, lr * math.sin(math.tau * i / 36)) for i in range(36)]
            uv_l = disc_uv(slot_l, 36) if slot_l is not None else (
                lambda i: (.5 + .5 * math.cos(math.tau * i / 36), .5 + .5 * math.sin(math.tau * i / 36)))
            d_obj = card(node_name, c_pts, [tuple(range(36))], mat_l, uv_l)
            d_obj.location = pos_fn(lx, lz, ldy)
            d_obj.rotation_euler = (-tilt_rad, 0.0, 0.0)
            live.append(d_obj)
            return d_obj

        def make_needle(node_name, lx, lz, lr, ldy, wide=.0018):
            outline = [(-wide, -.22 * lr), (wide, -.22 * lr), (wide, .54 * lr), (0, .92 * lr), (-wide, .54 * lr)]
            n_obj = card(node_name, [(px, 0.0, pz) for px, pz in outline], [tuple(range(len(outline)))], ink)
            n_obj.location = pos_fn(lx, lz, ldy)
            n_obj.rotation_euler = (-tilt_rad, 0.0, 0.0)
            live.append(n_obj)
            return n_obj

        if action == "horizon":
            make_disc_live("HorizonBall", x, z, .76 * r, dy - .005, black)
        elif action == "card":
            # Sperry Directional Gyro: horizontal aperture drum window framing live DirectionCard
            make_disc_live("DirectionCard", x, z, .64 * r, dy - .0045, dial, P51_SLOTS["Compass"])
            block("Gyro mask upper", pos_fn(x, z + r * .55, dy - .007), (1.35 * r, .003, .50 * r), black, .0008, (-tilt_rad, 0, 0))
            block("Gyro mask lower", pos_fn(x, z - r * .46, dy - .007), (1.35 * r, .003, .62 * r), black, .0008, (-tilt_rad, 0, 0))
            block("Lubber index", pos_fn(x, z + r * .28, dy - .0085), (.0022, .003, .010), ink, .0004, (-tilt_rad, 0, 0))
            disk("Gyro cage knob", *pos_fn(x, z - r * .60, dy - .011), .0055, .007, alloy, 14, ax_here)
        elif action == "needle":
            make_needle("Needle" + name, x, z, .90 * r, dy - .0065)
            disk("Pointer boss", *pos_fn(x, z, dy - .0085), .0042, .0025, black, 14, ax_here)

    # Full USAAF P-51D-25 instrument cluster (AN 01-60JE-1 Fig. 2 layout)
    instruments = (
        ("Compass", -.210, .590, .039, None, 0.0, False),
        ("Clock", -.116, .594, .028, None, 0.0, True),
        ("Suction", .116, .594, .028, None, 0.0, True),
        ("Boost", .210, .588, .041, "needle", 0.0, False),
        ("Airspeed", -.218, .486, .044, "needle", -0.015, False),
        ("Direction", -.098, .486, .042, "card", -0.015, False),
        ("Horizon", .028, .488, .048, "horizon", -0.015, False),
        # AN 01-60JE-1 Fig. 2: Carburetor Air sits above Coolant Temp in right-inner stack.
        ("Carb", .164, .504, .030, None, 0.0, True),
        ("Rpm", .268, .486, .042, "needle", 0.0, False),
        ("Altitude", -.218, .364, .044, "needle", -0.015, False),
        ("Turn", -.098, .354, .042, "needle", -0.015, False),
        ("Climb", .028, .354, .042, "needle", -0.015, False),
        ("Coolant", .164, .416, .031, "needle", 0.0, True),
        # AN 01-60JE-1 Fig. 2: Oxygen Flow blinker + Oxygen Pressure grouped at lower-right bay.
        ("OxygenFlow", .190, .282, .019, None, 0.0, True),
        ("Oxygen", .258, .276, .025, None, 0.0, True),
    )
    for name, x, z, r, action, dy, slim in instruments:
        add_instrument(name, x, z, r, action, dy, slim)
    # Fig. 2 combined engine gage (live NeedleOilTemp + parked pressure pointers).
    add_instrument("OilTemp", .268, .362, .041, "needle", 0.0, False, tile_override="EngineGage")

    # Live CompassCard inside Compass + crisp lubber index + Thousands inset + SlipBall
    cc_verts = [(.034 * math.cos(math.tau * i / 36), 0.0, .034 * math.sin(math.tau * i / 36)) for i in range(36)]
    cc_obj = card("CompassCard", cc_verts, [tuple(range(36))], dial, disc_uv(P51_SLOTS["Compass"], 36))
    cc_obj.location = p_pos(-.210, .590, -.005)
    cc_obj.rotation_euler = (-TILT_RAD, 0.0, 0.0)
    live.append(cc_obj)
    block("Compass lubber index", p_pos(-.210, .590 + .026, -.0075), (.0022, .003, .012), ink, .0004, (-TILT_RAD, 0, 0))
    block("Compass nose index", p_pos(-.210, .590, -.0075), (.0018, .002, .022), ink, .0003, (-TILT_RAD, 0, 0))

    # Altimeter 1000-ft inset + live needle
    alt_in_verts = [p_pos(-.218 + .014 * math.cos(math.tau * i / 24), .348 + .014 * math.sin(math.tau * i / 24), -.019)
                    for i in range(24)]
    card("Thousands inset", alt_in_verts, [tuple(range(24))], dial, disc_uv(P51_SLOTS["AltitudeThousands"], 24))
    th_out = [(-.0010, -.004), (.0010, -.004), (.0010, .009), (0, .013), (-.0010, .009)]
    th_obj = card("NeedleAltitudeThousands", [(px, 0.0, pz) for px, pz in th_out], [tuple(range(5))], ink)
    th_obj.location = p_pos(-.218, .348, -.021)
    th_obj.rotation_euler = (-TILT_RAD, 0.0, 0.0)
    live.append(th_obj)

    # Turn-and-bank slip ball
    slip = disk("SlipBall", *p_pos(-.098, .336, -.023), .0040, .005, buff, 18, ax_panel)
    live.append(slip)

    # Lower sub-panel switch strip + guarded switches + magneto switch + landing gear lamps.
    # The port half drops to z .194 to carry the ignition/armament placards, which hung
    # in the air below the old strip; it stays clear of the centre pedestal (|x| < .086).
    sub_xz = [(-.315, .194), (-.096, .194), (-.090, .212), (.210, .212), (.232, .258), (-.310, .258)]
    n_sub = len(sub_xz)
    sub_verts = [p_pos(x, z, off) for off in (-.018, .002) for x, z in sub_xz]
    bevel(mesh("Below-panel switch strip", sub_verts,
               [tuple(range(n_sub)), tuple(range(2 * n_sub - 1, n_sub - 1, -1))] +
               [(i, n_sub + i, n_sub + (i + 1) % n_sub, (i + 1) % n_sub) for i in range(n_sub)], black), .003)
    placard("Limits", *p_pos(.156, .235, -.0195), rot_x=-TILT_RAD)

    # Magneto rotary selector (far lower left)
    mag_p = p_pos(-.292, .235, -.021)
    disk("Magneto switch body", *mag_p, .016, .010, black, 20, ax_panel)
    block("Magneto switch pointer", p_pos(-.292, .235, -.028), (.007, .007, .024), alloy, .001, (-TILT_RAD, 0, math.radians(-30)))
    placard("Ignition", *p_pos(-.287, .2035, -.0195), rot_x=-TILT_RAD)

    # Armament & engine toggle switches with protective flip guards
    for i in range(7):
        sx = -.215 + i * .054
        p_sw = p_pos(sx, .235, -.020)
        disk("Panel switch collar", *p_sw, .007, .006, steel, 16, ax_panel)
        rod("Panel switch toggle", p_sw, p_pos(sx, .240, -.035), .0028, red if i in (0, 6) else alloy, 12)
        if i in (0, 1):
            block("Switch guard", p_pos(sx, .240, -.026), (.014, .014, .016), red, .001, (-TILT_RAD, 0, 0))
    placard("Armament", *p_pos(-.168, .2035, -.0195), rot_x=-TILT_RAD)

    # Landing Gear Warning Lamp Housing (UP red / DOWN L&R green)
    block("Gear lamp housing", p_pos(-.220, .276, -.022), (.112, .026, .028), black, .004, (-TILT_RAD, 0, 0))
    for lx, name_l, mat_l in ((-.256, "GearDownLeft", yellow), (-.220, "GearUp", red), (-.184, "GearDownRight", yellow)):
        lamp_obj = disk(name_l, *p_pos(lx, .276, -.036), .0075, .006, mat_l, 20, ax_panel)
        live.append(lamp_obj)
        disk("Lamp rim", *p_pos(lx, .276, -.034), .0105, .004, steel, 18, ax_panel)

    # Center Pedestal: Fuel Selector Valve + Hydraulic & Sight Rheostat + Radiator Flaps + Parking Brake
    # Seated under panel face (world y = 0.948) with mounting stanchion into floor keel beam.
    block("Center pedestal housing", (0.0, .434, .112), (.172, .092, .196), rail, .008)
    block("Center pedestal stanchion", (0.0, .434, -.035), (.082, .064, .110), rail, .004)
    block("Center pedestal face", (0.0, .387, .112), (.154, .012, .178), black, .003)
    # Fuel Selector Valve dial & sculpted red handle (upper port on pedestal)
    fv_y, fv_z = .377, .148
    disk("Fuel valve bezel", -.042, fv_y, fv_z, .034, .010, alloy, 28)
    disk("Fuel valve dial", -.042, fv_y - .006, fv_z, .028, .004, black, 28)
    block("Fuel selector handle", (-.042, fv_y - .014, fv_z + .005), (.013, .013, .042), red, .003, (0, math.radians(-35), 0))
    disk("Fuel selector cap", -.042, fv_y - .022, fv_z, .009, .006, steel, 14)
    placard("FuelSelector", -.042, .378, .100)
    # Hydraulic Pressure & Gun-Sight Rheostat gauges mounted on Center pedestal (upper starboard)
    add_instrument("Hydraulic", .044, .165, .018, None, 0.0, True, pos_fn=ped_pos, tilt_rad=0.0)
    add_instrument("SightRheostat", .044, .114, .018, None, 0.0, True, pos_fn=ped_pos, tilt_rad=0.0)
    disk("Sight rheostat knob", .044, .372, .114, .0065, .010, black, 16)
    # Radiator / Oil Flap switches & Parking Brake T-handle on lower pedestal
    for sx in (-.018, .012):
        disk("Coolant switch nut", sx, .376, .062, .006, .005, steel, 12)
        rod("Coolant switch toggle", (sx, .374, .062), (sx, .360, .069), .0025, alloy, 10)
    placard("CoolantDoor", -.038, .378, .040)
    rod("Parking brake shaft", (.048, .387, .052), (.048, .348, .052), .005, steel, 14)
    rod("Parking brake T-handle", (.022, .346, .052), (.074, .346, .052), .007, black, 16)
    panel_group = set(collection.objects) - before_station

    # Port & Starboard Wing Fuel Gauges seated cleanly on floor ahead of seat (angled 42 deg up)
    for i, s in enumerate((-1, 1)):
        fx, fy, fz = s * .215, .360, -.064
        tilt_f = math.radians(42.0)
        cf, sf = math.cos(tilt_f), math.sin(tilt_f)
        disk("Wing fuel bezel", fx, fy, fz, .032, .014, black, 28, (0, -cf, sf))
        card("Wing fuel dial",
             [(fx + .027 * math.cos(math.tau * k / 28),
               fy - .008 * cf + .027 * math.sin(math.tau * k / 28) * sf,
               fz + .008 * sf + .027 * math.sin(math.tau * k / 28) * cf)
              for k in range(28)], [tuple(range(28))], dial, disc_uv(P51_SLOTS["Fuel"], 28))
        glazing_objs.append(disk("Fuel glass", fx, fy - .010 * cf, fz + .010 * sf, .026, .002, gauge_glass, 24, (0, -cf, sf)))
        n_out = [(-.0015, -.006), (.0015, -.006), (.0015, .014), (0, .023), (-.0015, .014)]
        nf = card("NeedleFuel" if i == 0 else "NeedleFuelRight",
                  [(px, 0.0, pz) for px, pz in n_out], [tuple(range(5))], ink)
        nf.location = (fx, fy - .0095 * cf, fz + .0095 * sf)
        nf.rotation_euler = (-tilt_f, 0.0, 0.0)
        live.append(nf)
        block("Fuel gauge housing", (fx, fy + .016, fz - .014), (.068, .048, .044), rail, .004, (-tilt_f, 0, 0))

    # Fuselage rear tank gauge (port shelf)
    disk("Fuselage fuel bezel", -.250, .140, .112, .028, .014, black, 24)
    card("Fuselage fuel dial",
         [(-.250 + .024 * math.cos(math.tau * k / 24), .132, .112 + .024 * math.sin(math.tau * k / 24))
          for k in range(24)], [tuple(range(24))], dial, disc_uv(P51_SLOTS["FuelRear"], 24))
    glazing_objs.append(disk("Fuselage fuel glass", -.250, .130, .112, .023, .002, gauge_glass, 20))
    block("Fuselage fuel mount", (-.286, .146, .112), (.042, .024, .048), rail, .003)

    # Twin Cockpit Instrument UV/Flood Lamps tucked cleanly into upper arch corners
    before_flood = set(collection.objects)
    for s in (-1, 1):
        lx = s * .258
        block("Flood lamp bracket", (lx, .446, .586), (.018, .018, .018), black, .003)
        rod("Flood lamp arm", (lx, .440, .586), (lx - s * .018, .414, .572), .0038, steel, 12)
        sh_a = (lx - s * .010, .418, .586)
        sh_b = (lx - s * .028, .408, .552)
        rod("Flood lamp shade", sh_a, sh_b, .011, black, 18)
        rod("Flood lamp lens", (lx - s * .020, .416, .574), (lx - s * .032, .410, .554), .0048, ink, 14)
    panel_group |= set(collection.objects) - before_flood

    # -----------------------------------------------------------------------
    # K-14A Gyro Reflector Gunsight (Centered on pilot eye datum X = 0.0)
    # -----------------------------------------------------------------------
    # Seated directly on the compact ANA 613 glare deck (world y = 1.020 m, 0.56 m ahead of
    # eye, > 115 mm aft of ArmourPane) with port matte-black gyro motor drum, starboard
    # brown Bakelite wingspan knob, and off-axis selector switch box.
    sx, sy, sz = 0.0, 0.460, 0.674
    refl_lo_y, refl_lo_z, refl_hi_y, refl_hi_z, refl_hw = sy - .022, .712, sy + .026, .774, .044
    # Low cast mounting bracket bolted flush onto glare deck
    block("K-14A base pedestal", (sx, sy + .024, .616), (.104, .072, .024), black, .005)
    for bx in (-.040, .040):
        disk("K-14A mount bolt", bx, sy + .004, .629, .0042, .004, alloy, 6)
    block("K-14A cradle saddle", (sx, sy + .012, .638), (.092, .064, .028), black, .005)
    for side in (-1, 1):
        strip("K-14A cradle cheek", (side * .043, sy + .020, .626), (side * .045, sy + .004, .664), .015, .020, black)

    # Off-axis switch box (FIXED / FIXED & GYRO / GYRO, DIM / BRIGHT) on starboard flank of bracket
    sbx, sby, sbz = sx + .073, sy - .014, .636
    block("K-14A switch bracket", (sx + .054, sby + .016, sbz), (.036, .022, .020), black, .003)
    block("K-14A switch box", (sbx, sby, sbz), (.058, .034, .030), black, .003)
    placard("Sight", sbx, sby - .019, sbz + .005)
    disk("K-14A mode collar", sbx, sby - .019, sbz - .010, .006, .005, steel, 14)
    block("K-14A mode pointer", (sbx, sby - .023, sbz - .010), (.004, .007, .013), black, .001, (0, .35, 0))

    # Sculpted matte-black K-14A gyro body + rounded NO HAND HOLD crash pad + scale arc
    smooth_block("K-14A cast body", (sx, sy + .004, .668), (.094, .092, .044), black, .010, segments=4)
    pad_cushion = DCushion(sx, sy - .0415, .660, .683, .704, .046, .014, .003, .0045, corner_radius=.007)
    plate("K-14A crash pad mount", pad_cushion.outline(48, inflate=.0015), sy - .0415, .003, black, .0008)
    pad_verts, pad_faces = pad_cushion.mesh(nx=40, nz=20)
    pad_obj = mesh("K-14A forehead crash pad", pad_verts, pad_faces, pad, smooth=True)
    pad_obj.modifiers["EdgeSplit"].split_angle = math.radians(60.0)
    lab_verts, lab_faces, lab_uvs = pad_cushion.label(.054, .027, .680)
    (pu0, pv0), _, (pu1, pv1), _ = placard_uv_corners(PAD_STENCIL_ASPECT)
    card("K14Pad label", lab_verts, lab_faces, pad_stencil,
         lambda i: (pu0 + (pu1 - pu0) * lab_uvs[i][0], pv0 + (pv1 - pv0) * lab_uvs[i][1]))

    # Semi-circular wingspan/range scale arc (120..30) behind the crash pad brow (below -2.5 deg)
    arc_r = .047
    arc_y, arc_zc = sy - .035, .674
    arc_angs = [math.radians(18 + (162 - 18) * i / 16) for i in range(17)]
    arc_pts = [(sx + arc_r * math.cos(a), arc_y, arc_zc + arc_r * math.sin(a)) for a in arc_angs]
    arc_back = [(x, arc_y + .007, z) for x, _, z in arc_pts]
    n_arc = len(arc_pts)
    mesh("K-14A scale housing", [*arc_pts, *arc_back],
         [tuple(range(n_arc - 1, -1, -1)), tuple(n_arc + i for i in range(n_arc))] +
         [(i, (i + 1) % n_arc, n_arc + (i + 1) % n_arc, n_arc + i) for i in range(n_arc)],
         black, smooth=False)
    card("K14Arc label", [(x, arc_y - .0008, z) for x, _, z in arc_pts], [tuple(range(n_arc))], dial,
         lambda vi: atlas_uv(P51_SLOTS["K14Arc"], .5 + .5 * math.cos(arc_angs[vi]), .5 + .5 * math.sin(arc_angs[vi])))

    # Gyro motor drum on PORT (-X) flank in matte black, brown Bakelite wingspan knob on STARBOARD (+X)
    drum_x = sx - .053
    disk("K-14A gyro drum", drum_x, sy + .004, .668, .021, .018, black, 28, (1, 0, 0))
    for k in range(16):
        a = k * math.tau / 16
        rod("K-14A drum knurl", (drum_x - .008, sy + .004 + .021 * math.cos(a), .668 + .021 * math.sin(a)),
            (drum_x + .008, sy + .004 + .021 * math.cos(a), .668 + .021 * math.sin(a)), .0016, steel, 6)
    disk("K-14A wingspan knob", sx + .053, sy + .004, .668, .012, .014, bakelite_brown, 20, (1, 0, 0))
    smooth_pipe("K-14A power cord", [(drum_x, sy + .022, .654), (drum_x + .004, sy + .038, .636),
                                     (sx - .050, sy + .046, .614)], .0028, rubber, resolution=2)

    # Projector barrel and condenser lens on top of the body, under the combiner
    disk("K-14A lens barrel", sx, sy + .002, .692, .030, .010, black, 32, (0, 0, 1))
    disk("K-14A condenser lens", sx, sy + .002, .698, .024, .004, gauge_glass, 32, (0, 0, 1))

    # Combiner glass held only by two short chamfered ears over its lower corners (upper
    # ~72 % of each edge bare glass), each on a cast cheek outboard of the lens barrel.
    refl_bl, refl_br, refl_tl = (-refl_hw, refl_lo_y, refl_lo_z), (refl_hw, refl_lo_y, refl_lo_z), (-refl_hw, refl_hi_y, refl_hi_z)
    for side in (-1, 1):
        ear_v, ear_f = corner_ear(refl_bl, refl_br, refl_tl, side, .0034, overlap=.0035, outboard=.0055,
                                  top_in=.016, top_out=.021, below=.004, front=.0026, back=.0026)
        bevel(mesh("K-14A glass ear", ear_v, ear_f, black), .0009, segments=2)
        foot = [ear_v[k] for k in (0, 1, 4, 5)]
        cheek_x0, cheek_x1 = .036, max(abs(p[0]) for p in ear_v) + .001
        cheek_y0, cheek_y1 = min(p[1] for p in foot) - .001, sy + .008
        cheek_z0, cheek_z1 = .689, max(p[2] for p in foot) + .001
        block("K-14A glass cheek", (sx + side * (cheek_x0 + cheek_x1) * .5, (cheek_y0 + cheek_y1) * .5, (cheek_z0 + cheek_z1) * .5),
              (cheek_x1 - cheek_x0, cheek_y1 - cheek_y0, cheek_z1 - cheek_z0), black, .0025)
        out_c = [sum(ear_v[k][i] for k in (4, 5, 6, 7)) / 4 for i in range(3)]
        disk("K-14A ear screw", out_c[0] + side * .001, out_c[1], out_c[2], .0021, .002, steel, 10, (1, 0, 0))
    refl = card("ReflectorPane",
                [(-refl_hw, refl_lo_y, refl_lo_z), (refl_hw, refl_lo_y, refl_lo_z),
                 (refl_hw, refl_hi_y, refl_hi_z), (-refl_hw, refl_hi_y, refl_hi_z)],
                [(0, 1, 2, 3)], glass, lambda i: ((0, 0), (1, 0), (1, 1), (0, 1))[i], facing="any")
    live.append(refl)
    rn_p = (Vector((refl_hw, refl_lo_y, refl_lo_z)) - Vector((-refl_hw, refl_lo_y, refl_lo_z))).cross(
        Vector((-refl_hw, refl_hi_y, refl_hi_z)) - Vector((-refl_hw, refl_lo_y, refl_lo_z))).normalized()
    if rn_p.y > 0:
        rn_p = -rn_p
    refl_corners = [(-refl_hw, refl_lo_y, refl_lo_z), (refl_hw, refl_lo_y, refl_lo_z),
                    (refl_hw, refl_hi_y, refl_hi_z), (-refl_hw, refl_hi_y, refl_hi_z)]
    refl_back = [tuple(Vector(p) - rn_p * 0.0034) for p in refl_corners]
    mesh("Reflector glass edge", [*refl_corners, *refl_back],
         [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], armour_edge_mat, smooth=False)

    # -----------------------------------------------------------------------
    # 4. Port & Starboard Consoles, Stick, Rudder Pedals & Armored Seat
    # -----------------------------------------------------------------------
    def wall_x_at(y, z):
        """Sidewall fit at the station the console lands on after the PILOT_DY shift."""
        return wall_x(y + PILOT_DY, z, bvh_fc)

    # --- PORT CONSOLE: Throttle / Prop / Mixture Quadrant + Trim Pedestal + Flaps + Gear ---
    qw = wall_x_at(.35, .28)
    qx_base = -(qw - .048)
    qy_c, qz_c = .340, .240
    smooth_block("Port throttle quadrant box", (qx_base, qy_c, qz_c), (.088, .220, .106), black, .010)
    block("Quadrant cheek plate", (qx_base, qy_c, qz_c + .053), (.080, .202, .010), black, .003)
    placard_top("Power", qx_base + .008, qy_c - .074, qz_c + .060)  # inboard of the sidewall rib

    # Live ThrottleLever, PropLever, MixtureLever (slotted gates + sculpted grips + friction wheel)
    lever_specs = (
        ("ThrottleLever", -.026, .355, .352, .017, .014, .011, black),
        ("PropLever", 0.0, .372, .338, .011, .012, .011, alloy),
        ("MixtureLever", .026, .388, .326, .010, .011, .010, red),
    )
    for l_name, dx, ly, lz, rx, ry, rz, mat_g in lever_specs:
        lx = qx_base + dx
        block("Quadrant lever slot", (lx, qy_c + .028, qz_c + .059), (.010, .132, .004), black, .001)
        piv = (lx, ly, qz_c + .035)
        l_parts = [
            rod("Quadrant lever stem", piv, (lx, ly, lz - .008), .0050, steel, 16),
            rod("Quadrant lever collar", (lx, ly, lz - .012), (lx, ly, lz - .005), .0072, alloy, 14),
            build_smooth_knob("Quadrant lever knob", lx, ly, lz, rx, ry, rz, mat_g),
        ]
        if l_name == "ThrottleLever":
            l_parts.append(disk("Throttle mic button", lx + rx, ly, lz, .005, .006, red, 12, (1, 0, 0)))
        animated_specs.append((l_name, l_parts, piv, None))

    # Quadrant friction lock wheel & lever on inboard cheek
    rod("Throttle friction spindle", (qx_base + .042, qy_c + .02, qz_c + .016),
        (qx_base + .062, qy_c + .02, qz_c + .016), .0075, steel, 16)
    disk("Throttle friction knob", qx_base + .064, qy_c + .02, qz_c + .016, .020, .009, black, 24, (1, 0, 0))
    for k in range(8):
        a = k * math.tau / 8
        rod("Friction star lobe", (qx_base + .064, qy_c + .02 + .020 * math.cos(a), qz_c + .016 + .020 * math.sin(a)),
            (qx_base + .064, qy_c + .02, qz_c + .016), .0042, black, 8)

    # Port Trim Tab Pedestal (shifted forward to y=0.09 so trim wheels, flap & gear levers read together)
    tw = wall_x_at(.09, .22)
    tx_base = -(tw - .052)
    smooth_block("Port trim pedestal", (tx_base, .090, .178), (.096, .220, .092), rail, .009)
    placard_top("Trim", tx_base - .008, .148, .228, read_along="y", outboard=-1.0)

    # Vertical scalloped ElevatorTrimWheel
    ew_piv = (tx_base + .052, .110, .178)
    ew_parts = [
        disk("Elevator trim wheel", *ew_piv, .048, .016, black, 36, (1, 0, 0)),
        rod("Elevator trim hub", ew_piv, (ew_piv[0] + .011, ew_piv[1], ew_piv[2]), .011, alloy, 16),
        rod("Elevator trim index", (ew_piv[0] + .009, ew_piv[1] + .032, ew_piv[2] + .013),
            (ew_piv[0] + .018, ew_piv[1] + .032, ew_piv[2] + .013), .0050, steel, 12),
    ]
    for k in range(16):
        a = k * math.tau / 16
        ew_parts.append(disk("Elevator wheel flute", ew_piv[0], ew_piv[1] + .047 * math.cos(a), ew_piv[2] + .047 * math.sin(a),
                             .0042, .014, black, 8, (1, 0, 0)))
    animated_specs.append(("ElevatorTrimWheel", ew_parts, ew_piv, None))

    # Horizontal RudderTrimWheel & Aileron Trim Wheel
    rw_piv = (tx_base - .006, .055, .234)
    rw_parts = [
        disk("Rudder trim wheel", *rw_piv, .031, .016, black, 32, (0, 0, 1)),
        disk("Rudder trim cap", rw_piv[0], rw_piv[1], rw_piv[2] + .009, .009, .004, alloy, 14, (0, 0, 1)),
        block("Rudder trim pointer", (rw_piv[0], rw_piv[1] + .015, rw_piv[2] + .010), (.003, .014, .003), ink, .0004),
    ]
    animated_specs.append(("RudderTrimWheel", rw_parts, rw_piv, None))
    disk("Aileron trim wheel", tx_base - .006, -.016, .234, .029, .016, black, 28, (0, 0, 1))
    disk("Aileron trim cap", tx_base - .006, -.016, .243, .008, .004, alloy, 12, (0, 0, 1))

    # Landing Gear Selector Handle (wheel grip) & Notched Flap Lever
    gw_p = wall_x_at(.22, .14)
    gx_p = -(gw_p - .044)
    block("Gear quadrant", (gx_p, .235, .136), (.058, .096, .060), rail, .006)
    placard_side("Gear", gx_p + .0315, .235, .148, normal_x=1.0)
    gl_piv = (gx_p + .019, .235, .136)
    gl_parts = [
        rod("Gear selector arm", gl_piv, (gx_p + .050, .265, .182), .0052, steel, 14),
        disk("Gear wheel grip", gx_p + .054, .267, .188, .018, .011, black, 24, (1, 0, 0)),
        disk("Gear wheel hub", gx_p + .058, .267, .188, .007, .013, alloy, 14, (1, 0, 0)),
    ]
    animated_specs.append(("GearLever", gl_parts, gl_piv, None))

    fl_piv = (tx_base + .018, -.075, .178)
    block("Flap quadrant gate", (tx_base + .010, -.075, .186), (.032, .096, .048), rail, .004)
    placard_top("Flaps", tx_base + .004, -.075, .212, read_along="y", outboard=-1.0)  # clear of the lever
    fl_parts = [
        rod("Flap lever arm", fl_piv, (tx_base + .030, -.060, .248), .0052, steel, 14),
        build_smooth_knob("Flap lever knob", tx_base + .034, -.058, .254, .011, .011, .011, yellow),
    ]
    animated_specs.append(("FlapLever", fl_parts, fl_piv, None))

    # Port Map Case (strictly inside narrow top sidewall width!)
    mpw = wall_x_at(-.32, .27)
    smooth_block("Port map case", (-(mpw - .026), -.32, .195), (.034, .142, .122), pad, .008, rotation=(0, math.radians(10), 0))
    block("Map case strap", (-(mpw - .0445), -.32, .195), (.004, .024, .104), webbing, 0.0, rotation=(0, math.radians(10), 0))

    # --- STARBOARD CONSOLE: A-12 Oxygen Regulator, Electrical Switch Box, SCR-522-A, Crank & Release ---
    sw_r = wall_x_at(.32, .22)
    rx_s = sw_r - .044
    # A-12 Oxygen Regulator (forward starboard) with real dial face
    smooth_block("Oxygen regulator body", (rx_s, .355, .212), (.072, .106, .096), rail, .009)
    block("Oxygen regulator face", (rx_s - .036, .355, .212), (.006, .092, .080), black, .002)
    placard_top("OxygenReg", rx_s + .004, .355, .263, read_along="y", outboard=1.0)
    disk("Oxygen regulator bezel", rx_s - .040, .355, .220, .023, .006, black, 24, (1, 0, 0))
    card("Oxygen regulator dial",
         [(rx_s - .0445, .355 - .019 * math.cos(math.tau * k / 24), .220 + .019 * math.sin(math.tau * k / 24))
          for k in range(24)], [tuple(range(24))], dial, disc_uv(P51_SLOTS["Oxygen"], 24))
    disk("Oxygen diluter knob", rx_s - .042, .326, .186, .010, .013, yellow, 18, (1, 0, 0))
    disk("Oxygen emergency knob", rx_s - .042, .384, .186, .010, .013, red, 18, (1, 0, 0))
    # Corrugated breathing hose curving cleanly along starboard console (inside wall!)
    oxy_pts = [
        (rx_s - .020, .340, .162), (rx_s - .024, .255, .122), (rx_s - .028, .110, .110),
        (rx_s - .024, -.045, .122), (rx_s - .020, -.160, .168), (rx_s - .014, -.235, .232),
    ]
    smooth_pipe("Oxygen corrugated hose", oxy_pts, .0105, rubber, resolution=4)
    rod("Oxygen hose brass ferrule", (rx_s - .020, .354, .168), (rx_s - .020, .332, .158), .0125, brass, 16)

    # Main Electrical Switch & Breaker Panel (angled toward pilot, black anodized switch plate!)
    ew_r = wall_x_at(.14, .21)
    ex_s = ew_r - .046
    smooth_block("Electrical switch box", (ex_s, .140, .208), (.076, .206, .088), rail, .008, rotation=(0, math.radians(-18), 0))
    block("Electrical switch faceplate", (ex_s - .013, .112, .250), (.058, .106, .010), black, .002, rotation=(0, math.radians(-18), 0))
    # Placard seated on the box's 18-degree inboard-sloped top face.
    e_beta = math.radians(-18)
    e_top_n = Vector((math.sin(e_beta), 0.0, math.cos(e_beta)))
    e_out = Vector((math.cos(e_beta), 0.0, -math.sin(e_beta)))
    e_c = Vector((ex_s, .202, .208)) + e_top_n * (.044 + .0025)
    e_len, e_h = P51_PLACARD_SIZES["Electrical"]
    block("Electrical plate", e_c - e_top_n * .0025, (e_h + .004, e_len + .004, .003), steel, .001,
          (0, e_beta, 0))
    placard_label("Electrical", e_c, (0.0, -1.0, 0.0), e_out)
    for col in range(3):
        for row in range(3):
            sx_e = ex_s - .022 + col * .018
            sy_e = .140 - row * .028
            sz_e = .256 + (col - 1) * .006
            disk("Breaker nut", sx_e, sy_e, sz_e, .0060, .005, steel, 14, (0, 0, 1))
            rod("Breaker toggle", (sx_e, sy_e, sz_e), (sx_e - .005, sy_e + .004, sz_e + .016),
                .0026, red if (col == 0 and row == 0) else alloy, 10)
    for bi in range(4):
        disk("Circuit breaker button", ex_s - .036, .182 - bi * .028, .204, .0060, .009, black, 14, (1, 0, 0))

    # SCR-522-A Radio Control Unit (aft starboard)
    rw_r = wall_x_at(-.10, .22)
    rx_rad = rw_r - .042
    smooth_block("SCR-522-A radio box", (rx_rad, -.105, .220), (.072, .130, .086), black, .008)
    placard_top("Radio", rx_rad + .004, -.074, .265, read_along="y", outboard=1.0)
    for i in range(4):
        bx_r = rx_rad - .021 + i * .014
        disk("Radio channel button", bx_r, -.134, .267, .0060, .010, steel, 16, (0, 0, 1))
    disk("Radio volume knob", rx_rad - .038, -.105, .220, .011, .009, black, 18, (1, 0, 0))

    # Starboard Canopy Hand Crank & Red Emergency Release
    cw_r = wall_x_at(.04, .35)
    cx_cr = cw_r - .006
    disk("Canopy crank boss", cx_cr, .040, .350, .022, .034, rail, 24, (1, 0, 0))
    strip("Canopy crank arm", (cw_r - .027, .040, .350), (cw_r - .027, -.018, .362), .010, .012, steel)
    rod("Canopy crank handle", (cw_r - .027, -.018, .362), (cw_r - .057, -.018, .362), .0085, black, 16)

    er_w = wall_x_at(.48, .33)
    ex_rel = er_w - .014  # bracket bolted to the sidewall (was 12 mm proud of it)
    block("Canopy release bracket", (ex_rel, .480, .334), (.024, .068, .024), rail, .003)
    # Placard on the sidewall skin between the frame ribs (it floated 35 mm off the wall).
    placard_side("Release", wall_x_at(.44, .302) - .0045, .440, .302, normal_x=-1.0)
    strip("Emergency canopy release", (ex_rel - .006, .510, .342), (ex_rel - .028, .465, .360), .011, .013, red)

    # --- CENTER CONTROL STICK & CAST RUDDER PEDALS ---
    stick_piv = (0.0, .255, -.085)
    block("Stick floor housing", (0.0, .255, -.098), (.142, .148, .036), rail, .010)
    build_pleated_boot("Stick rubber boot", 0.0, .255, -.080, .015, .048, .022, rubber)

    stick_parts = [
        smooth_pipe("Control stick column", [
            (0.0, .255, -.065), (0.0, .265, .060), (0.0, .225, .205), (.006, .195, .310)
        ], .015, steel, resolution=4),
        # Sculpted USAAF B-8 contoured pistol grip
        smooth_block("Control stick grip", (.006, .190, .355), (.042, .054, .102), black, .014,
                     segments=4, rotation=(math.radians(16), 0, math.radians(-3))),
        smooth_block("Stick head housing", (.006, .202, .404), (.046, .052, .032), rail, .008),
        disk("Stick gun trigger", .006, .162, .378, .0085, .012, red, 14),
        disk("Stick bomb button", .006, .182, .422, .0075, .008, red, 14, (0, 0, 1)),
        rod("Stick trigger guard", (.024, .158, .342), (.024, .162, .396), .0038, steel, 10),
    ]
    animated_specs.append(("ControlColumn", stick_parts, stick_piv, None))

    # Cast North American Rudder Pedals (animated fore/aft! Clearly visible in footwell)
    py_ped = .545
    for s in (-1, 1):
        px_p = s * .146
        ped_parts = [
            rod("Rudder pushrod", (px_p, .260, -.078), (px_p, py_ped + .020, .035), .012, steel, 16),
            smooth_block("Cast rudder pedal", (px_p, py_ped, .062), (.114, .022, .122), alloy, .005),
            rod("Toe brake cylinder", (px_p, py_ped + .020, .024), (px_p, py_ped + .022, .102), .014, steel, 14),
        ]
        for ri in range(6):
            ped_parts.append(block("Pedal grip ridge", (px_p, py_ped - .013, .016 + ri * .016),
                                   (.096, .006, .006), rubber, .001))
        stirrup = [
            (px_p - .052, py_ped - .014, .096), (px_p - .046, py_ped - .040, .112),
            (px_p + .046, py_ped - .040, .112), (px_p + .052, py_ped - .014, .096),
        ]
        ped_parts.append(smooth_pipe("Rudder pedal stirrup", stirrup, .0065, steel, resolution=3))
        animated_specs.append(("RudderPedalRight" if s > 0 else "RudderPedalLeft", ped_parts, (px_p, py_ped, .062), None))

    # --- ARMORED PILOT SEAT & USAAF HARNESS ---
    smooth_block("Pilot seat bucket", (0.0, -.320, .062), (.405, .365, .072), seat_mat, .022)
    smooth_block("Seat leather cushion", (0.0, -.310, .106), (.348, .295, .054), pad, .018)
    smooth_block("Seat back frame", (0.0, -.475, .240), (.355, .046, .315), seat_mat, .016, rotation=(math.radians(10), 0, 0))
    armour_xz = [(-.186, .210), (.186, .210), (.154, .495), (.088, .598), (-.088, .598), (-.154, .495)]
    plate("Seat armour plate", armour_xz, -.522, .020, rail, .006)
    smooth_block("Headrest pad", (0.0, -.477, .560), (.148, .048, .084), pad, .020)  # seated on the armour face
    for s in (-1, 1):
        smooth_block("Seat side pan", (s * .188, -.325, .128), (.040, .325, .104), seat_mat, .016)
        rod("Seat armour brace", (s * .115, -.512, .480), (s * .140, -.475, .240), .012, rail, 14)
        for sz_b in (.340, .430, .510):
            disk("Armour bolt", s * .126, -.498, sz_b, .0042, .005, silver, 6)
        # Stitched USAAF shoulder & lap harness webbing + steel buckles
        w_s = s * .094
        ctrl = [(w_s, -.496, .435), (w_s, -.458, .320), (w_s + s * .018, -.420, .198),
                (w_s + s * .028, -.340, .135), (w_s + s * .026, -.250, .132)]
        path = []
        for a, b in zip(ctrl, ctrl[1:]):
            for k in range(3):
                f = k / 3.0
                path.append(tuple(u + f * (v - u) for u, v in zip(a, b)))
        path.append(ctrl[-1])
        h_verts = [(px + off, py, pz) for px, py, pz in path for off in (-.021, .021)]
        mesh("Harness webbing", h_verts,
             [(i, i + 1, i + 3, i + 2) for i in range(0, len(h_verts) - 2, 2)], webbing)
        block("Harness adjustment buckle", (w_s + s * .018, -.414, .198), (.046, .012, .026), steel, .002)

    # Apply the pilot-station fit: forward by PILOT_DY, the panel group also down by PANEL_DZ.
    for obj in set(collection.objects) - before_station:
        obj.location.y += PILOT_DY
        if obj in panel_group:
            obj.location.z += PANEL_DZ
    animated_specs = [(n, parts, (p[0], p[1] + PILOT_DY, p[2]), parent)
                      for n, parts, p, parent in animated_specs]

    # Fuselage-tank top deck behind the seat armour: the seat now sits 0.18 m ahead of
    # the aft bulkhead, so close the bay behind it at shoulder height under the rear bubble.
    deck_y0, deck_y1, deck_z = -.556, -.522 + PILOT_DY, .400
    deck_hw = min(wall_x(deck_y0, deck_z, bvh_fc), wall_x(deck_y1, deck_z, bvh_fc)) - .004
    block("Fuselage tank top deck", (0.0, (deck_y0 + deck_y1) * 0.5, deck_z),
          (2.0 * deck_hw, deck_y1 - deck_y0, .016), paint, .003)
    for yy in (deck_y0 + .03, deck_y1 - .03):
        for xx in (-deck_hw + .03, deck_hw - .03):
            screw(xx, yy, deck_z + .008, r=.0028, axis=(0, 0, 1))

    audit_cards(cards)

    # -----------------------------------------------------------------------
    # 5. Shadow Proxies (strictly inside FuselageCenter!)
    # -----------------------------------------------------------------------
    def shadow_ring(y, n=9):
        sz = sill_z_curve(y)
        wx = fuselage_outer_x(y, sz - 0.05, bvh_fc) - 0.025
        return [(wx * math.cos(a), y, sz - (sz + .105) * (math.sin(a) ** .44))
                for a in (math.pi * i / (n - 1) for i in range(n))]

    s_rings = [shadow_ring(y) for y in (-.82, -.50, -.18, .22, .68, 1.14)]
    ns = len(s_rings[0])
    live.append(mesh("CabinShadowTub", [p for r in s_rings for p in r],
                     [(i * ns + j, i * ns + j + 1, (i + 1) * ns + j + 1, (i + 1) * ns + j)
                      for i in range(len(s_rings) - 1) for j in range(ns - 1)],
                     rail, smooth=False))
    # Shadow-only panel proxy: behind the tilted board (it used to be vertical and stood
    # 15 mm in front of the top instrument row, shading those dials).
    sp_xz = [(-.32, .26), (.32, .26), (.32, .50), (.21, .62), (-.21, .62), (-.32, .50)]
    n_sp = len(sp_xz)
    sp_verts = [(px, py + PILOT_DY, pz + PANEL_DZ) for off in (.028, .038)
                for px, py, pz in (p_pos(x, z, off) for x, z in sp_xz)]
    live.append(mesh("CabinShadowPanel", sp_verts,
                     [tuple(range(n_sp)), tuple(range(2 * n_sp - 1, n_sp - 1, -1))] +
                     [(i, n_sp + i, n_sp + (i + 1) % n_sp, (i + 1) % n_sp) for i in range(n_sp)], rail))
    live.append(plate("CabinShadowHeadPlate", armour_xz, -.514 + PILOT_DY, .012, rail, 0))

    # Join GaugeGlazing
    for g_obj in glazing_objs:
        g_obj.data.materials[0] = gauge_glass
    gg = join_cockpit_meshes("GaugeGlazing", glazing_objs, collection)
    gg.data.name = "GaugeGlazing"
    live.append(gg)

    # Apply modifiers cleanly on all objects
    for obj in list(collection.objects):
        bpy.context.view_layer.objects.active = obj
        for mod in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)

    # Join & re-pivot animated control nodes
    animated_part_set = {p for _, parts, _, _ in animated_specs for p in parts}
    animated_nodes: dict[str, bpy.types.Object] = {}
    for node_name, parts, pivot, _parent_name in animated_specs:
        pivot_vec = Vector(pivot)
        joined = join_cockpit_meshes(node_name, parts, collection)
        joined.data.name = node_name
        bpy.context.view_layer.objects.active = joined
        for mod in list(joined.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        mw = joined.matrix_world.copy()
        for v in joined.data.vertices:
            v.co = (mw @ v.co) - pivot_vec
        joined.matrix_world.identity()
        joined.location = pivot_vec
        animated_nodes[node_name] = joined
        live.append(joined)

    # Join CockpitStructure & bake ContactAO UV2 across structure + animated controls
    static_objs = [o for o in collection.objects if o not in live and o not in animated_part_set]
    structure = join_cockpit_meshes("CockpitStructure", static_objs, collection)
    structure.data.name = "CockpitStructure"
    bpy.context.view_layer.objects.active = structure
    for mod in list(structure.modifiers):
        bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.context.view_layer.update()

    ao_targets = [structure, *animated_nodes.values()]
    bvh_verts, bvh_tris, vert_offset = [], [], 0
    for ao_obj in ao_targets:
        ao_data = ao_obj.data
        ao_data.calc_loop_triangles()
        mw = ao_obj.matrix_world
        bvh_verts.extend(mw @ v.co for v in ao_data.vertices)
        bvh_tris.extend(tuple(idx + vert_offset for idx in t.vertices) for t in ao_data.loop_triangles)
        vert_offset += len(ao_data.vertices)
    combined_bvh = BVHTree.FromPolygons(bvh_verts, bvh_tris, all_triangles=True)
    for ao_obj in ao_targets:
        bake_contact_ao(ao_obj, combined_bvh)

    tris = 0
    surfaces = 0
    for obj in collection.objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            tris += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
    print(f"P-51D-25 showcase cockpit geometry: {tris:,} triangles, {surfaces} surfaces")

    output.parent.mkdir(parents=True, exist_ok=True)
    export_glb(str(output), list(collection.objects))


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", type=Path, default=None)
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/p51d-25/model/p51d-25_cockpit.glb"))
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/p51d-25/model/p51d-25_lod0.glb"))
    args = parser.parse_args(argv)

    atlas_path = args.atlas or Path(
        os.path.expanduser("~/.cache/iron-skies/p51d-cockpit-showcase/p51d_dials.png")
    )
    subprocess.run(["python3", __file__, "--make-atlas", str(atlas_path)], check=True)
    build(str(atlas_path), args.output, args.exterior)
