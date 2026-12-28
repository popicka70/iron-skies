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
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_p51d_shape  # noqa: E402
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
from cockpit_card_audit import PILOT_EYE_GODOT  # noqa: E402
from cockpit_card_audit import audit_cards as audit_card_list  # noqa: E402
from cockpit_card_audit import placard_uv_corners  # noqa: E402
from gunsight_geometry import PAD_STENCIL_ASPECT, DCushion, corner_ear  # noqa: E402


# The stations below count from the fuselage reference line, as in the sources
# (docs/research/cockpit-geometry-assessment/p51d-25.md). The airframe is drawn on the thrust line, which lies lower at the
# cockpit (spec 0140): build() brings the hull into the frame of the stations and sends the finished cockpit back, so in
# the aircraft every part stands lower and further aft by this. [layout] in cockpit_geometry.toml has aircraft positions.
STATIONS_FROM_AIRCRAFT = Vector((0.0, .095, .115))
# The instrument panel stands 0.37 m AHEAD of
# the windscreen bow, under the windscreen, and the pilot sits a quarter of a metre behind the bow.
PANEL_Y0, PANEL_Z0 = 1.371, 0.330        # panel plane at the height of the middle dial row
PANEL_TILT = math.radians(5.4)           # top forward
FLOOR_Z, FLOOR_RISE = -.360, .180        # the floor rises towards the pedals
FLOOR_Y0, FLOOR_Y1 = 1.02, 1.48
FIREWALL_Y = 1.880
CONTROLS_DY = 0.84                       # consoles: authored station -> aircraft
# The glass of the hood ends 13 cm (bow) to 9 cm (tail) above its lower edge; below it is a metal skirt (NAA 109-00-109).
HOOD_SKIRT = build_p51d_shape.curve(build_p51d_shape.SKIRT)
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
            # Rear edge only: the flat front panel's outline runs forward from y 1.05.
            if p.y < 1.046 and p.z > WS_ARCH_Z - 0.01:
                samples.append((math.degrees(math.atan2(p.z - WS_ARCH_Z, abs(p.x))),
                                math.hypot(p.x, p.z - WS_ARCH_Z), p.y))
    bm.free()
    if len(samples) < 8:
        raise RuntimeError("Exterior Canopy has no rear boundary edge to fit the windscreen frame to")
    # One bent section: a local straight-line fit over some 15 degrees. The glass has a step of 14 mm where the flat pane
    # meets the side pane; followed point by point, it gave the bow a corner.
    samples += [(180.0 - a, r, y) for a, r, y in samples if a > 60.0]
    a_min = min(a for a, _, _ in samples)
    out = []
    for k in range(int((90.0 - a_min) / step_deg) + 2):
        a = min(90.0, a_min + k * step_deg)
        fit = []
        for column in (1, 2):
            w = [math.exp(-.5 * ((p[0] - a) / 7.0) ** 2) for p in samples]
            total = sum(w)
            ma = sum(f * p[0] for f, p in zip(w, samples)) / total
            mv = sum(f * p[column] for f, p in zip(w, samples)) / total
            var = sum(f * (p[0] - ma) ** 2 for f, p in zip(w, samples))
            cov = sum(f * (p[0] - ma) * (p[column] - mv) for f, p in zip(w, samples))
            fit.append(mv + (a - ma) * cov / var)
        out.append((a, *fit))
        if a >= 90.0:
            break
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
    for obj in bpy.data.objects:
        if obj.parent is None:
            obj.matrix_world = Matrix.Translation(STATIONS_FROM_AIRCRAFT) @ obj.matrix_world
    bpy.context.view_layer.update()
    fuselage = [bpy.data.objects[n] for n in ("FuselageFront", "FuselageCenter", "FuselageRear")]
    return {
        "ws_rear": windscreen_rear_edge(bpy.data.objects["Canopy"]),
        "canopy": _bvh_from_objects([bpy.data.objects["Canopy"]]),
        "hood_glass": _bvh_from_objects([bpy.data.objects["CanopyHoodGlass"]]),
        "hood_frame": _bvh_from_objects([bpy.data.objects["CanopyHoodFrame"]]),
        "fuselage": _bvh_from_objects(fuselage),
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
    # Rear taper (-0.62 -> z=0.600), front arch (+0.95 -> z=0.465)
    t_y = max(0.0, min(1.0, (y + 0.62) / 1.57))
    z_bot = 0.600 - 0.135 * (t_y ** 0.90)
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
    """Return outer +X radius of the fuselage at (y, z) via horizontal raycast."""
    hit, _, _, _ = bvh_fc.ray_cast(Vector((0.0, y, z)), Vector((1.0, 0.0, 0.0)), 0.9)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = bvh_fc.find_nearest(Vector((0.42, y, z)))
    return abs(loc.x) if loc is not None else 0.38


def sill_z_curve(y: float) -> float:
    """Cockpit sill height along Y matching lp41 FuselageCenter opening + CanopyHoodFrame."""
    # Fitted to the FuselageCenter rim: (-0.60, 0.493), (-0.30, 0.443), (0.0, 0.407), (0.45, 0.368), (0.90, 0.333)
    t = max(0.0, min(1.0, (y + 0.65) / 1.60))
    return 0.500 - 0.1715 * (t ** 0.70)


def hood_glass_edge(y: float) -> float:
    """Lower edge of the hood glass, the line of the exterior skirt."""
    return float(build_p51d_shape.at(HOOD_SKIRT, y - STATIONS_FROM_AIRCRAFT.y)) + STATIONS_FROM_AIRCRAFT.z


def floor_z(y: float) -> float:
    """Top of the cockpit floor: level under the seat, rising along the footwell."""
    return FLOOR_Z + FLOOR_RISE * max(0.0, min(1.0, (y - FLOOR_Y0) / (FLOOR_Y1 - FLOOR_Y0)))


def wall_x(y: float, z: float, bvh_fc: BVHTree) -> float:
    """Inner FS 34151 cockpit wall X contour strictly inside the fuselage."""
    outer = fuselage_outer_x(y, max(FLOOR_Z - .03, min(0.42, z)), bvh_fc)
    # Keep inner cockpit wall 16-24 mm inside outer skin, curving in smoothly at sill
    sz = sill_z_curve(y)
    h = max(0.0, min(1.0, (z - (sz - 0.12)) / 0.12))
    sill_x = fuselage_outer_x(y, sz - 0.02, bvh_fc) - 0.020
    return min(outer - 0.020, outer - 0.020 - 0.008 * h) if z < sz else sill_x


_EYE_X, _EYE_UP, _EYE_AFT = PILOT_EYE_GODOT["p51d-25"]
PILOT_EYE = Vector((_EYE_X, -_EYE_AFT, _EYE_UP)) + STATIONS_FROM_AIRCRAFT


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
    bvh_fc = bvhs["fuselage"]
    bvh_hull = bvhs["hull_all"]

    reset_scene()
    collection = new_collection("HeroCockpit")

    # Authentic USAAF P-51D-25 material palette (mapped to showcase shaders in FighterCockpit.cs)
    panel = material("CockpitCrackle", (.032, .034, .032), .58)
    blind = material("CockpitBlind", (.022, .024, .022), .64)
    paint = material("CockpitPaint", (.155, .195, .105), .56, .12)        # FS 34151 Interior Green
    rail = material("CockpitFrame", (.125, .160, .085), .40, .24)         # Structural frames / ribs
    flange = material("CockpitFrameFlange", (.072, .095, .050), .38, .28)
    # Everything above the sill is black on the real aircraft: windscreen and hood frames, crash bar,
    # well under the windscreen, head armour (USAF factory photo, NASM and J 26 interiors).
    frame_black = material("CockpitFrameBlack", (.020, .021, .020), .50, .10)
    olive_drab = material("CockpitOliveDrab", (.068, .074, .036), .76, .04)  # ANA 613 anti-glare deck
    alclad = material("CockpitAlclad", (.52, .54, .56), .28, .84)         # Alclad 24S-T fuselage shoulder
    floor_plywood = material("CockpitFloorPlywood", (.030, .028, .024), .78, .02)  # Dark scuffed black-lacquered plywood
    black = material("CockpitBakelite", (.032, .028, .025), .38)
    bakelite_brown = material("CockpitBakeliteBrown", (.065, .032, .018), .40)
    alloy = material("CockpitAlloy", (.44, .46, .44), .32, .78)
    rail_alloy = material("CockpitRailAlloy", (.50, .52, .51), .30, .80)
    steel = material("CockpitSteel", (.32, .34, .32), .36, .74)
    silver = material("CockpitFasteners", (.30, .31, .28), .42, .64)
    brass = material("CockpitBrass", (.36, .22, .075), .40, .72)
    red = material("CockpitRed", (.38, .028, .016), .42)
    yellow = material("CockpitYellow", (.64, .38, .030), .48)
    seat_mat = material("CockpitResin", (.14, .16, .09), .48, .22)
    pad = material("CockpitLeather", (.044, .028, .020), .66)
    webbing = material("CockpitWebbing", (.32, .26, .145), .88, double_sided=True)
    rubber = material("CockpitRubber", (.024, .026, .024), .82)
    line_white = material("CockpitPanelLine", (.46, .45, .41), .62)
    cord = material("CockpitCord", (.085, .080, .066), .92)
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
    # No deck ahead of the pilot: the well under the windscreen is open down to the instrument panel
    # (section 3 closes it). The nose skin in view is the exterior model itself.
    # Rear turtledeck & shoulder wrap (y = -1.054 .. -0.758)
    aft_ys = [-1.054 + i / 8.0 * (-0.758 + 1.054) for i in range(9)]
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

    # Cockpit bay side shoulders & inner FS 34151 walls, from the aft bulkhead to the firewall
    bay_ys = [-0.778 + i / 60.0 * (FIREWALL_Y + 0.025 + 0.778) for i in range(61)]
    for s in (-1, 1):
        # Outer shoulder shell from z=-0.40 up to sill_z(y)
        nz_s = 12
        s_verts = []
        for yy in bay_ys:
            sz = sill_z_curve(yy)
            for k in range(nz_s):
                zz = -0.40 + (sz + 0.40) * k / (nz_s - 1)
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

        # Inner FS 34151 sidewall skin from the floor up to sill_z(y)
        nz_w = 18
        w_verts = []
        for yy in bay_ys:
            sz = sill_z_curve(yy)
            for k in range(nz_w):
                zz = FLOOR_Z - .022 + (sz - FLOOR_Z + .022) * k / (nz_w - 1)
                wx = wall_x(yy, zz, bvh_fc)
                w_verts.append((s * wx, yy, zz))
        w_faces = [
            (i * nz_w + j, i * nz_w + j + 1, (i + 1) * nz_w + j + 1, (i + 1) * nz_w + j)
            for i in range(len(bay_ys) - 1) for j in range(nz_w - 1)
        ]
        skin_thickness(mesh("Sidewall inner skin", w_verts, w_faces if s > 0 else [f[::-1] for f in w_faces], paint, smooth=True), .004)

    # Floor across the whole bay, with black non-skid boards on both sides of the centre trough that
    # carries the stick and the fuel selector.
    floor_ys = [-.680, -.30, .0, .30, .60, .82, .94, FLOOR_Y0, 1.10, 1.18, 1.26, 1.34, 1.42, FLOOR_Y1,
                1.60, 1.74, FIREWALL_Y + .010]
    n_fx = 9
    fl_verts = []
    for yy in floor_ys:
        hw = wall_x(yy, floor_z(yy), bvh_fc) + .001
        fl_verts += [(hw * (2.0 * k / (n_fx - 1) - 1.0), yy, floor_z(yy) - .010) for k in range(n_fx)]
    fl_faces = [(i * n_fx + k, i * n_fx + k + 1, (i + 1) * n_fx + k + 1, (i + 1) * n_fx + k)
                for i in range(len(floor_ys) - 1) for k in range(n_fx - 1)]
    floor_obj = mesh("Cockpit lower floor", fl_verts, fl_faces, paint, smooth=True)
    skin_thickness(floor_obj, .020)
    trough_hw = .078
    for s in (-1, 1):
        b_verts = []
        for yy in floor_ys[3:]:
            hw = wall_x(yy, floor_z(yy) + .012, bvh_fc) - .010
            for x0, zo in ((trough_hw, -.002), (trough_hw, .012), (hw, .012), (hw, -.002)):
                b_verts.append((s * x0, yy, floor_z(yy) + zo))
        nb = len(floor_ys) - 3
        b_faces = [(i * 4 + k, i * 4 + (k + 1) % 4, (i + 1) * 4 + (k + 1) % 4, (i + 1) * 4 + k)
                   for i in range(nb - 1) for k in range(4)] + [(0, 1, 2, 3), tuple(4 * (nb - 1) + k for k in (3, 2, 1, 0))]
        mesh("Floor board", b_verts, b_faces if s > 0 else [f[::-1] for f in b_faces], floor_plywood)
        for yy in (.70, .88, 1.06, 1.22, 1.38):
            for xx in (trough_hw + .014, .235, .385):
                screw(s * xx, yy, floor_z(yy) + .012, r=.0030, axis=(0, 0, 1))
    # Firewall bulkhead ahead of the pedals, and the aft bulkhead, both inside the sidewall skin.
    fw_z = (floor_z(FIREWALL_Y) - .010, .0, .16, .322)
    fw_half = [(wall_x(FIREWALL_Y + .012, z, bvh_fc) - .001, z) for z in fw_z]
    plate("Forward firewall bulkhead", [(-x, z) for x, z in reversed(fw_half)] + fw_half, FIREWALL_Y, .020, paint)
    ab_z = (FLOOR_Z - .010, -.10, .12, .24)
    ab_half = [(min(.315, wall_x(-.675, z, bvh_fc) - .004), z) for z in ab_z]
    ab_half += [(min(x, wall_x(-.675, z, bvh_fc) - .004), z) for x, z in ((.250, .38), (.175, .44))]
    plate("Aft cockpit bulkhead", [(-x, z) for x, z in reversed(ab_half)] + ab_half + [(0.0, .465)], -.685, .020, paint)
    # The footwell ahead of the instrument panel is closed on top.
    roof_ys = (PANEL_Y0 + .012, 1.50, 1.62, 1.74, FIREWALL_Y + .010)
    rf_verts = [(side * (wall_x(yy, .322, bvh_fc) + .001), yy, .326) for yy in roof_ys for side in (-1, 1)]
    skin_thickness(mesh("Footwell roof", rf_verts, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(roof_ys) - 1)],
                        frame_black), .004)

    for s in (-1, 1):
        # 6 transverse FS 34151 pressed C-channel sidewall ribs + rivets
        for yy in (-.52, -.26, .00, .28, .56, .84, 1.08, 1.32, 1.56):
            sz = sill_z_curve(yy)
            pts_r = []
            rib_z0 = floor_z(yy) + .008
            for k in range(18):
                zz = rib_z0 + (sz - 0.002 - rib_z0) * k / 17.0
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
            for yy in (-.55, -.30, .00, .30, .60, .90, 1.14, 1.38, 1.62, 1.86):
                zz = -.16 + (sill_z_curve(yy) + .16) * zz_frac
                long_pts.append((s * (wall_x(yy, zz, bvh_fc) - .007), yy, zz))
            swept_section("Sidewall stringer", long_pts,
                          [(-.007, -.004), (.007, -.004), (.007, .009), (-.007, .009)],
                          lambda _p, sg=s: Vector((-sg, 0.0, 0.0)), rail, split_deg=28.0)

        # Cockpit sill coaming lip
        sill_pts = [(s * (wall_x(yy, sill_z_curve(yy), bvh_fc) - .004), yy, sill_z_curve(yy) + .003)
                    for yy in (-.62, -.38, -.14, .12, .38, .64, .88, 1.10, 1.36)]
        swept_section("Cockpit sill rail", sill_pts,
                      [(-.017, -.005), (.011, -.005), (.012, .007), (-.018, .007)],
                      lambda _p, sg=s: Vector((-sg * 0.6, 0.0, -0.8)).normalized(), rail, split_deg=26.0)

        # Bright extruded rail that carries the hood, with its rollers (J 26 side photos).
        rail_sec = ((.000, .003), (.026, .003), (.026, .010), (.019, .012), (.019, .024), (.024, .026), (.024, .032), (.000, .032))
        rail_ys = [-.42 + 1.355 * i / 20 for i in range(21)]
        hr_verts = [(s * (wall_x(yy, sill_z_curve(yy), bvh_fc) + .002 - off), yy, sill_z_curve(yy) + dz)
                    for yy in rail_ys for off, dz in rail_sec]
        n_rs = len(rail_sec)
        hr_faces = [(i * n_rs + k, i * n_rs + (k + 1) % n_rs, (i + 1) * n_rs + (k + 1) % n_rs, (i + 1) * n_rs + k)
                    for i in range(len(rail_ys) - 1) for k in range(n_rs)]
        hr_faces += [tuple(range(n_rs)), tuple((len(rail_ys) - 1) * n_rs + k for k in reversed(range(n_rs)))]
        mesh("Hood rail", hr_verts, hr_faces, rail_alloy)
        for k in range(9):
            yy = -.34 + .155 * k
            disk("Hood rail roller", s * (wall_x(yy, sill_z_curve(yy), bvh_fc) - .021), yy, sill_z_curve(yy) + .004,
                 .011, .006, steel, 18, (0, 0, 1))

        # Smooth riveted longeron panel under the hood rail; the rib heads end behind it (J 26 side photos).
        lp_ys = [-.34 + 1.35 * i / 18 for i in range(19)]
        lp_verts = []
        for yy in lp_ys:
            top = sill_z_curve(yy) - .010
            for drop_z, inset_x in ((0.0, .002), (0.0, .0235), (.058, .0235), (.116, .0235), (.116, .004)):
                lp_verts.append((s * (wall_x(yy, top - drop_z, bvh_fc) - inset_x), yy, top - drop_z))
        skin_thickness(mesh("Cockpit longeron panel", lp_verts,
                            [(i * 5 + k, i * 5 + k + 1, (i + 1) * 5 + k + 1, (i + 1) * 5 + k)
                             for i in range(len(lp_ys) - 1) for k in range(4)], paint), .0016)
        for k in range(27):
            yy = -.31 + .049 * k
            for drop_z in (.012, .104):
                zz = sill_z_curve(yy) - .010 - drop_z
                rivet("Longeron panel rivet", (s * (wall_x(yy, zz, bvh_fc) - .0245), yy, zz), (-s, 0, 0), .0042, paint)

        # Sidewall hydraulic/electrical looms + steel clamps (deep inside wall_x so zero exterior poke!)
        for j in range(3):
            zz_off = .028 + j * .015
            wire = [(s * (wall_x(yy, zz_off, bvh_fc) - .024), yy, zz_off)
                    for yy in (-.52, -.16, .22, .62, 1.02, 1.34)]
            smooth_pipe("Sidewall wire loom", wire, .0036, rubber if j != 1 else brass, resolution=2)
        for yy in (-.40, .02, .44, .88):
            wx = wall_x(yy, .045, bvh_fc)
            # Saddle runs from the wall skin over the loom (it floated 20 mm off the wall).
            block("Loom clamp saddle", (s * (wx - .0135), yy, .045), (.027, .016, .046), steel, .002)

    # -----------------------------------------------------------------------
    # 2. Tear-Drop Bubble Canopy, Armored Windscreen & Framing (BVH-fitted!)
    # -----------------------------------------------------------------------
    # The hood glass ends at y 0.952 (sill) .. 0.964 (crown); rings beyond it fell back to
    # shrunken nearest-point samples and produced a deformed front ring and bow. The
    # exterior hood frame's front bow (y 0.94-1.01) closes it, so the last ring ends on that bow.
    hood_ys = [-0.615 + i / 39.0 * (0.95 + 0.615) for i in range(40)]

    def extend_ring_to_sill(ring, y):
        """Continue the bubble down to the metal skirt."""
        z_t = hood_glass_edge(y)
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

    def hood_bow_section(angle_deg):
        """Inner surface of the exterior hood's front bow in one radial plane: aft point, front point, radial axis."""
        a = math.radians(angle_deg)
        d = Vector((math.cos(a), 0.0, math.sin(a)))
        hits = []
        for q in range(126):
            hit = bvhs["hood_frame"].ray_cast(Vector((0.0, .900 + .001 * q, WS_ARCH_Z)), d, .8)[0]
            if hit is not None and hit.z > sill_z_curve(hit.y) - .004:
                hits.append(hit)
        return (hits[0], hits[-1], d) if len(hits) >= 3 else None

    front_ring = []
    for px, py, pz in hood_rings[-1]:
        section = hood_bow_section(math.degrees(math.atan2(pz - WS_ARCH_Z, px)))
        if section and section[0].y > py:
            edge = snap_bvh(section[0] + section[2] * .008 + Vector((0.0, .004, 0.0)), bvh_hood) - section[2] * .0022
            front_ring.append(tuple(edge))
        else:
            front_ring.append((px, py + .001, pz))
    hood_rings.append(front_ring)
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

    c_fl = ws_pt(-0.138, 1.387)
    c_fr = Vector((-c_fl.x, c_fl.y, c_fl.z))
    # Solve angle along ws_arch where half-width equals 0.128 m
    a_lo_b, a_hi_b = ws_a_lo, 89.5
    for _ in range(30):
        a_mid = 0.5 * (a_lo_b + a_hi_b)
        if ws_frame_point(a_mid, 1, inset=.002).x > 0.128:
            a_lo_b = a_mid
        else:
            a_hi_b = a_mid
    ws_a_corner = 0.5 * (a_lo_b + a_hi_b)
    c_tr = ws_frame_point(ws_a_corner, 1, inset=.002)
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

    def lowest_angle(y):
        """The side pane reaches down in a V, its corner 9 cm below the foot of the bow: angle of its edge at y."""
        found = []
        for side in (-1, 1):
            a = ws_a_lo
            while a > -30.0:
                d = Vector((side * math.cos(math.radians(a - .5)), 0.0, math.sin(math.radians(a - .5))))
                if bvh_can.ray_cast(Vector((0.0, y, WS_ARCH_Z)), d, 0.8)[0] is None:
                    break
                a -= .5
            found.append(a)
        return min(ws_a_lo, max(found) + .5)

    quarters = []
    glass_base = {}  # per side: lower edge of the glass, from the bow foot round to the armour pane corner
    for s in (-1, 1):
        c_lo = c_fr if s > 0 else c_fl
        c_hi = c_tr if s > 0 else c_tl
        a_fl, a_tl = arch_angle(c_lo), arch_angle(c_hi)

        def front_y(angle_deg, c_lo=c_lo, c_hi=c_hi, a_fl=a_fl, a_tl=a_tl):
            """Front edge of the quarter: the windscreen nose (y 1.394), then the armour side edge."""
            if angle_deg <= a_fl:
                return 1.394
            lo, hi = 0.0, 1.0
            for _ in range(30):
                mid = 0.5 * (lo + hi)
                if arch_angle(c_lo.lerp(c_hi, mid)) < angle_deg:
                    lo = mid
                else:
                    hi = mid
            return c_lo.lerp(c_hi, 0.5 * (lo + hi)).y

        n_cols, n_rows, n_low = 14, 16, 4
        cols = [ws_a_lo + (a_tl - ws_a_lo) * j / (n_cols - 1) for j in range(n_cols)]
        grid = []
        for a_j in cols:
            y_r = arch_lookup(ws_arch, a_j)[1] + .002
            y_f = max(y_r + .004, front_y(a_j))
            grid.append([canopy_point(y_r + (y_f - y_r) * k / (n_rows - 1), a_j, s) for k in range(n_rows)])
        ends = [lowest_angle(p.y) for p in grid[0]]
        low = [[canopy_point(p.y, a + (ws_a_lo - a) * m / n_low, s) if ws_a_lo - a > .25 else p.copy()
                for p, a in zip(grid[0], ends)] for m in range(n_low)]
        cols = [ws_a_lo - 1.0] * n_low + cols
        grid = low + grid
        q_faces = [(j * n_rows + k, j * n_rows + k + 1, (j + 1) * n_rows + k + 1, (j + 1) * n_rows + k)
                   for j in range(len(grid) - 1) for k in range(n_rows - 1)
                   if j >= n_low or max(ws_a_lo - ends[k], ws_a_lo - ends[k + 1]) > .25]
        quarters.append(mesh("Perspex quarter", [tuple(p) for col in grid for p in col], q_faces, glass, smooth=True))

        # Lower sill extrusion along the quarter's bottom edge, then a fairing skin down
        # into the forward cowling shoulder.
        sill_edge = [tuple(p) for p in grid[0]]
        glass_base[s] = [Vector(p) for p in grid[0]] + [Vector(col[-1]) for a_j, col in zip(cols[n_low + 1:], grid[n_low + 1:]) if a_j < a_fl] + [Vector(c_lo)]
        q_prof = [(-.015, .000), (.015, .000), (.016, .004), (.015, .010),
                  (.012, .012), (-.012, .012), (-.015, .010), (-.016, .004)]
        # The end cap goes in behind the foot of the bow; in the open it catches the sun as a pale chip. 10 mm inside the
        # skin, because its corners stand 5 mm out from this line.
        x_b, y_b, z_b = sill_edge[0]
        buried = (s * min(abs(x_b) + .024, fuselage_outer_x(y_b, z_b - .018, bvh_fc) - .010), y_b, z_b - .018)
        swept_section("Windscreen sill extrusion", [buried, *sill_edge[1:]], q_prof,
                      lambda _p, sg=s: Vector((-sg * 0.85, -0.1, -0.5)).normalized(), frame_black, split_deg=28.0)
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
                            frame_black, True), .004)
        # Flange from the edge of the glass out to the hull. The skin stands 13 to 23 mm outside the glass here; from outside
        # WindscreenFrame covers that slit, but the game hides it in cockpit view and the ground showed through.
        flange = []
        for p in glass_base[s]:
            end = p.copy()
            for k in range(11):  # up to the rim of the opening, at most 3 deg above the edge of the glass
                a = math.atan2(p.z - WS_ARCH_Z, abs(p.x)) + math.radians(3.0 - .5 * k)
                d = Vector((s * math.cos(a), 0.0, math.sin(a)))
                start = Vector((0.0, p.y, WS_ARCH_Z)) + d * (math.hypot(p.x, p.z - WS_ARCH_Z) - .004)
                hit = bvh_fc.ray_cast(start, d, .08)[0]
                if hit is not None:
                    end = hit - d * .0005
                    break
            flange.append(end)
        n_fl = len(flange)
        skin_thickness(mesh("Windscreen frame flange", [tuple(p) for p in glass_base[s]] + [tuple(p) for p in flange],
                            [(i, i + 1, n_fl + i + 1, n_fl + i)[::int(s)] for i in range(n_fl - 1)], frame_black, True), .002)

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
    # Forward rebate extends to +.038 m so grazing upward/lateral leans never see a slit at Y=0.92..0.94.
    ws_rear_prof = [(.038, -.0015), (.038, .006), (.020, .009), (.012, .016), (-.006, .016), (-.016, .010),
                    (-.040, .006), (-.040, -.012), (-.035, -.012), (-.035, .000), (-.010, .000)]
    swept_section("Windscreen rear frame", ws_rear, [(-f, d) for f, d in ws_rear_prof],
                  lambda p: Vector((0.0, p[1], WS_ARCH_Z)) - Vector(p), frame_black, split_deg=26.0)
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
    ws_ctr = Vector((0.0, 1.21, 0.735))
    # Omit redundant straight horizontal top bar (i == 2) so A-pillars join cleanly into the
    # single curved Windscreen rear frame with zero double-bar sky slit or protruding top corners.
    for i in (0, 1, 3):
        a = Vector(ws_corners[i])
        b = Vector(ws_corners[(i + 1) % 4])
        # The posts stop 28 mm short of the arch; a cast corner with wide radii takes over (USAF and J 26 photos).
        if i in (1, 3):
            top, foot = (b, a) if i == 1 else (a, b)
            down = (foot - top).normalized()
            across = pane_n.cross(down).normalized()
            if across.x < 0:
                across = -across
            side = 1 if i == 1 else -1
            corner = []
            n_row = 9
            for r in range(n_row):
                f = r / (n_row - 1)
                blend = f ** 2.4
                at_post = top + down * (.034 - .036 * f)
                depth = .0236 - .0100 * f * f
                ends = []
                for u in (-1.0, 1.0):
                    on_arch = ws_frame_point(ws_a_corner - side * u * 7.5, side, inset=.004)
                    ends.append((at_post + across * (.0142 * u)).lerp(on_arch, blend))
                lo, hi = ends
                inset = .30 - .22 * f  # the section of the post at the foot, a flat flange at the arch
                corner += [lo, hi, hi + pane_n * depth * .50, hi.lerp(lo, inset) + pane_n * depth,
                           lo.lerp(hi, inset) + pane_n * depth, lo + pane_n * depth * .50]
            c_faces = [(r * 6 + k, r * 6 + (k + 1) % 6, (r + 1) * 6 + (k + 1) % 6, (r + 1) * 6 + k)
                       for r in range(n_row - 1) for k in range(6)]
            c_faces += [tuple(range(6)), tuple((n_row - 1) * 6 + k for k in reversed(range(6)))]
            c_obj = mesh("Windscreen frame corner", [tuple(v) for v in corner], c_faces, frame_black, smooth=True)
            es = c_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
            es.use_edge_angle, es.split_angle = True, math.radians(35.0)
            if i == 1:
                b = top + down * .028
            else:
                a = top + down * .028
        n_seg = 6
        pts_f = [a.lerp(b, k / n_seg) for k in range(n_seg + 1)]
        pts_s = []
        for p in pts_f:
            to_c = (ws_ctr - p)
            to_c_pl = (to_c - pane_n * to_c.dot(pane_n)).normalized()
            pts_s.append(p + to_c_pl * 0.0115 + pane_n * 0.0015)
        swept_section("Flat windscreen channel", pts_f, ws_frame_prof, lambda _p: pane_n,
                      frame_black, split_deg=26.0)
        swept_section("Windscreen rubber seal", pts_s, gasket_prof, lambda _p: pane_n, rubber, split_deg=35.0)
        for frac in (.18, .50, .82):
            bp = a.lerp(b, frac) + pane_n * 0.0215
            disk("Windscreen hex bolt", bp.x, bp.y, bp.z, .0030, .0024, steel, 6, tuple(pane_n))

    # Sliding bubble canopy framing: rear bow arch + rubber seal (the front bow is the
    # exterior hood frame, visible from the seat).
    bow_prof = [
        (-.010, .000), (.010, .000), (.011, .003), (.010, .009),
        (.007, .012), (-.007, .012), (-.010, .009), (-.011, .003),
    ]
    sec = hood_rings[0]
    ctr = Vector((0.0, sec[len(sec) // 2][1], 0.54))
    swept_section("Canopy bow arch", sec, bow_prof,
                  lambda p, c=ctr: (c - Vector(p)).normalized(), frame_black, split_deg=26.0)
    seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.006 for p in sec]
    swept_section("Canopy rubber seal", seal_pts, gasket_prof,
                  lambda p, c=ctr: (c - Vector(p)).normalized(), rubber, split_deg=35.0)
    for j in range(4, len(sec) - 4, 5):
        p = Vector(sec[j])
        in_n = (ctr - p).normalized()
        rivet("Canopy bow rivet", tuple(p + in_n * 0.0125), tuple(in_n), .0024, alloy)

    # Front bow of the sliding hood: black inner face of the exterior hood frame (y 0.94 at the sill to
    # 1.01 at the crown), from the edge of the hood glass to the windscreen frame.
    # The exterior frame is a chain of flat facets: average its edges over 15 deg and over both sides.
    bow_table = {}
    for k in range(73):
        section = hood_bow_section(-18.0 + 216.0 * k / 72)
        if section:
            aft, front, _ = section
            bow_table[k] = [aft.y, math.hypot(aft.x, aft.z - WS_ARCH_Z), front.y, math.hypot(front.x, front.z - WS_ARCH_Z)]
    bow_table = {k: [(a + b) / 2 for a, b in zip(row, bow_table[72 - k])] for k, row in bow_table.items() if 72 - k in bow_table}

    def bow_edge(k):
        """Smoothed (aft y, aft radius, front y, front radius) and the radial axis at table row k."""
        weights = [(math.exp(-.5 * ((q - k) / 2.0) ** 2), row) for q, row in bow_table.items() if abs(q - k) <= 6]
        total = sum(w for w, _ in weights)
        a = math.radians(-18.0 + 216.0 * k / 72)
        return [sum(w * row[c] for w, row in weights) / total for c in range(4)], Vector((math.cos(a), 0.0, math.sin(a)))

    def bow_point(k, f, off):
        (y0, r0, y1, r1), d = bow_edge(k)
        return Vector((0.0, y0 + f * (y1 - y0), WS_ARCH_Z)) + d * (r0 + f * (r1 - r0) - off)

    bow_rows = [[bow_point(k, 0.0, .002) - Vector((0.0, .009, 0.0)), bow_point(k, 0.0, .007) - Vector((0.0, .009, 0.0)),
                 bow_point(k, .96, .007) + Vector((0.0, .008, 0.0)), bow_point(k, 1.0, .002) + Vector((0.0, .008, 0.0))] for k in sorted(bow_table)]
    n_bow = len(bow_rows)
    skin_thickness(mesh("Canopy front bow inner face", [tuple(p) for row in bow_rows for p in row],
                        [(i * 4 + c, i * 4 + c + 1, (i + 1) * 4 + c + 1, (i + 1) * 4 + c)
                         for i in range(n_bow - 1) for c in range(3)], frame_black, True), .003)

    # Skirt of the sliding hood, from the edge of the glass to the sill, with the two rivet rows seen from outside.
    for s in (-1, 1):
        rail_pts = [ring[0 if s > 0 else -1] for ring in hood_rings]
        skirt_top = [(p[0] - s * .003, p[1], p[2] + .012) for p in rail_pts]
        skirt_bot = [(s * (fuselage_outer_x(p[1], sill_z_curve(p[1]) - 0.005, bvh_fc) - .003), p[1],
                      sill_z_curve(p[1]) - .003) for p in rail_pts]
        n_sk = len(rail_pts)
        sk_faces = [(i, i + 1, n_sk + i + 1, n_sk + i) for i in range(n_sk - 1)]
        skin_thickness(mesh("Canopy lower frame skirt", skirt_top + skirt_bot,
                            sk_faces if s > 0 else [f[::-1] for f in sk_faces], frame_black, True), .004)
        for i in range(1, n_sk - 1):
            a, b = Vector(skirt_top[i]), Vector(skirt_bot[i])
            inward = (Vector(skirt_top[i + 1]) - Vector(skirt_top[i - 1])).cross(b - a).normalized()
            inward = inward if inward.x * s < 0 else -inward
            for f in (.36, .80):
                rivet("Hood skirt rivet", tuple(a.lerp(b, f) + inward * .0042), tuple(inward), .0030, frame_black)
        lip_pts = [(p[0] - s * .0030, p[1], p[2] + .0035) for p in rail_pts]
        # Slim inner cap hugging the lower HoodPane glazing edge within <= 6 mm of CanopyHoodGlass.
        rail_prof = [
            (-.006, .000), (.006, .000), (.007, .0025), (.006, .006),
            (.004, .008), (-.004, .008), (-.006, .006), (-.007, .0025),
        ]
        for i0, i1 in ((0, 13), (12, 25), (24, len(lip_pts))):
            swept_section("Canopy rail inner face", lip_pts[i0:i1], rail_prof,
                          lambda _p, sg=s: Vector((-sg * 0.85, 0.0, -0.5)).normalized(), frame_black, split_deg=28.0)

    # -----------------------------------------------------------------------
    # 3. Slanted Matte-Black Crinkle Instrument Panel, Sub-Panels & K-14A Sight
    # -----------------------------------------------------------------------
    def p_pos(x, z, dy=0.0):
        """Panel coordinates (x, height in the panel plane, offset forward of its face) -> aircraft."""
        dz = z - PANEL_Z0
        return (x, PANEL_Y0 + dz * math.sin(PANEL_TILT) + dy * math.cos(PANEL_TILT),
                PANEL_Z0 + dz * math.cos(PANEL_TILT) - dy * math.sin(PANEL_TILT))

    ax_panel = (0.0, -math.cos(PANEL_TILT), math.sin(PANEL_TILT))

    # Main board: narrow below the sill, where the footwell runs past it, and an arch under the cowl above.
    arch_half = [(.337, .331), (.318, .374), (.290, .420), (.250, .463), (.200, .503), (.145, .533), (.070, .551)]
    lower_half = [(.300, .068), (.302, .150), (.318, .250)]
    half = lower_half + arch_half
    panel_xz = [(-x, z) for x, z in lower_half[:1]] + half + [(0.0, .556)] + [(-x, z) for x, z in reversed(half[1:])]
    np_n = len(panel_xz)
    p_verts = [p_pos(x, z, off) for off in (0.0, .012) for x, z in panel_xz]
    bevel(mesh("Black instrument panel", p_verts, [tuple(range(np_n)), tuple(range(2 * np_n - 1, np_n - 1, -1))] +
               [(i, np_n + i, np_n + (i + 1) % np_n, (i + 1) % np_n) for i in range(np_n)], black), .002)
    card("Black instrument panel face", [p_pos(x, z, -.0005) for x, z in panel_xz], [tuple(range(np_n))], panel)
    for x, z in half[:-1:2]:
        for side in (-1, 1):
            screw(*p_pos(side * (x - .012), z + .004, -.0015), r=.0025, axis=ax_panel)

    # Well under the windscreen: a black liner from the lower edge of the glass down to the sill beside
    # the pilot, and down to the arch of the panel ahead. There is no glare shield above the panel.
    def resample(points, count):
        pts = [Vector(p) for p in points]
        acc = [0.0]
        for a, b in zip(pts, pts[1:]):
            acc.append(acc[-1] + (b - a).length)
        out, k = [], 0
        for i in range(count):
            t = acc[-1] * i / (count - 1)
            while k < len(pts) - 2 and acc[k + 1] < t:
                k += 1
            f = (t - acc[k]) / max(1e-9, acc[k + 1] - acc[k])
            out.append(pts[k].lerp(pts[k + 1], max(0.0, min(1.0, f))))
        return out

    drop = Vector((0.0, 0.0, -.004))
    for side in (-1, 1):
        base = [p + drop for p in glass_base[side]]
        beside = [p for p in base if p.y < PANEL_Y0]
        ahead = [p for p in base if p.y >= PANEL_Y0]
        # Beside the pilot: glass edge -> cockpit sill, split so that the slope reads as a flanged skirt.
        rows = []
        for p in [*beside, beside[-1].lerp(ahead[0], (PANEL_Y0 - beside[-1].y) / (ahead[0].y - beside[-1].y))]:
            foot = Vector((side * (wall_x(p.y, sill_z_curve(p.y), bvh_fc) - .003), p.y, sill_z_curve(p.y) + .004))
            rows.append((p, foot))
        ns = len(rows)
        verts = [tuple(p) for p, _ in rows] + [tuple(f) for _, f in rows]
        faces = [(i, i + 1, ns + i + 1, ns + i) for i in range(ns - 1)]
        skin_thickness(mesh("Windscreen well side", verts, faces if side < 0 else [f[::-1] for f in faces], frame_black, True), .003)
        # Foot of the windscreen frame: closes the corner between hood bow, Windscreen rear frame aft lip, sill and well.
        k0 = 6 if side > 0 else 66  # table row at the height WS_ARCH_Z
        ws_end = Vector(ws_rear[0] if side > 0 else ws_rear[-1])
        ws_aft = Vector((ws_end.x + side * .006, ws_end.y - .038, ws_end.z + .003))
        ft_rows = []
        ft_rows.append((ws_aft,
                        Vector((side * (wall_x(ws_aft.y, sill_z_curve(ws_aft.y), bvh_fc) - .004), ws_aft.y, sill_z_curve(ws_aft.y) + .002))))
        for f in (-.25, 0.0, .35, .7, 1.0):
            top = bow_point(k0 + (0 if f < .1 else 3 * int(side)), f, .009)
            ft_rows.append((top, Vector((side * (wall_x(top.y, sill_z_curve(top.y), bvh_fc) - .003), top.y, sill_z_curve(top.y) + .002))))
        ft_rows.append((rows[0][0] + Vector((-side * .008, -.004, .050)), rows[0][1]))
        ft_rows.append((rows[0][0] + Vector((-side * .008, .016, .014)), rows[0][1] + Vector((0.0, .016, 0.0))))
        n_ft = len(ft_rows)
        verts = [tuple(p) for p, _ in ft_rows] + [tuple(q) for _, q in ft_rows]
        faces = [(i, i + 1, n_ft + i + 1, n_ft + i) for i in range(n_ft - 1)]
        skin_thickness(mesh("Windscreen frame foot", verts, faces, frame_black, True), .003)
        # Ahead: glass edge -> panel arch.
        n_a = 18
        upper = resample([rows[-1][0], *ahead, (0.0, ahead[-1].y, ahead[-1].z)], n_a)
        lower = resample([p_pos(side * x, z, .004) for x, z in arch_half] + [p_pos(0.0, .556, .004)], n_a)
        lower[0] = Vector(rows[-1][1])
        verts = [tuple(p) for p in upper] + [tuple(p) for p in lower]
        faces = [(i, i + 1, n_a + i + 1, n_a + i) for i in range(n_a - 1)]
        skin_thickness(mesh("Instrument glare visor", verts, faces if side < 0 else [f[::-1] for f in faces], frame_black, True), .003)

        # Apron from the foot of the glass to the underside of the nose skin. Without it the pilot sees sky
        # through the slit ahead of the windscreen as soon as they lean forward.
        ap = []
        for q in upper:
            q = q + Vector((0.0, 0.0, .005))
            row = [q]
            for dy in (.045, .100):
                hit = bvh_fc.ray_cast(Vector((q.x, q.y + dy, 1.0)), Vector((0.0, 0.0, -1.0)))[0]
                row.append(Vector((q.x, q.y + dy, min(q.z + dy * .4, hit.z - .006) if hit is not None else q.z)))
            row.append(row[-1] if hit is None else Vector((q.x, q.y + dy + .004, hit.z - .004)))  # up to the skin
            ap.append(row)
        skin_thickness(mesh("Windscreen front apron", [tuple(v) for row in ap for v in row],
                            [(i * 4 + k, i * 4 + k + 1, (i + 1) * 4 + k + 1, (i + 1) * 4 + k)
                             for i in range(n_a - 1) for k in range(3)], frame_black, True), .003)

    # Crash bar: one bare tube from the sill at the bow, up behind the gunsight, and down to the other
    # sill (points triangulated from the USAF and J 26 photos).
    bar_half = [(.336, .998, .366), (.327, 1.018, .376), (.318, 1.053, .383), (.307, 1.076, .397), (.282, 1.119, .433), (.250, 1.148, .472),
                (.217, 1.175, .517), (.178, 1.200, .563), (.150, 1.218, .592), (.122, 1.232, .614), (.085, 1.239, .626)]
    bar = [*bar_half, (0.0, 1.241, .629), *[(-x, y, z) for x, y, z in reversed(bar_half)]]
    smooth_pipe("Crash bar", bar, .0135, frame_black, resolution=6)
    for side in (-1, 1):
        # The end is rounded off, flattened and bolted to the corner of the windscreen frame (J 26 photo).
        build_smooth_knob("Crash bar end", side * .336, .996, .366, .0134, .0060, .0134, frame_black)
        block("Crash bar lug", (side * .343, .978, .363), (.010, .062, .030), frame_black, .004)
        for yy in (.962, .984):
            disk("Crash bar bolt", side * .3365, yy, .363, .0055, .005, steel, 6, (1, 0, 0))

    # Shock panel: one plate with rounded corners carries every flight and engine instrument.
    sp_hw, sp_z0, sp_z1, sp_r = .2605, .157, .486, .046
    sp_xz = []
    for cx, cz, a0 in ((sp_hw - sp_r, sp_z0 + sp_r, -90), (sp_hw - sp_r, sp_z1 - sp_r, 0),
                       (-sp_hw + sp_r, sp_z1 - sp_r, 90), (-sp_hw + sp_r, sp_z0 + sp_r, 180)):
        sp_xz += [(cx + sp_r * math.cos(math.radians(a0 + 15 * k)), cz + sp_r * math.sin(math.radians(a0 + 15 * k)))
                  for k in range(7)]
    n_sp = len(sp_xz)
    SHOCK_DY = -.0125
    bevel(mesh("Shock panel", [p_pos(x, z, off) for off in (SHOCK_DY, -.002) for x, z in sp_xz],
               [tuple(range(n_sp)), tuple(range(2 * n_sp - 1, n_sp - 1, -1))] +
               [(i, n_sp + i, n_sp + (i + 1) % n_sp, (i + 1) % n_sp) for i in range(n_sp)], black), .0015)
    card("Shock panel face", [p_pos(x, z, SHOCK_DY - .0005) for x, z in sp_xz], [tuple(range(n_sp))], blind)
    for x, z in ((-.245, .278), (-.150, .278), (.082, .278), (.245, .284), (-.245, .172), (-.030, .378), (.090, .398),
                 (-.150, .378), (.245, .172), (-.115, .470), (.115, .470)):
        screw(*p_pos(x, z, SHOCK_DY - .0015), r=.0032, axis=ax_panel)
    # White line round the flying instruments (USAF photo, AN 01-60JE-1 Fig. 2; yellow on the J 26).
    blind_line = ((-.2560, .3835), (.1025, .3835), (.1025, .262), (.0770, .236), (.0770, .160))
    for (xa, za), (xb, zb) in zip(blind_line, blind_line[1:]):
        ln = math.hypot(xb - xa, zb - za)
        ux, uz = (xb - xa) / ln * .0018, (zb - za) / ln * .0018
        card("Panel line", [p_pos(x, z, SHOCK_DY - .0008) for x, z in
                            ((xa - ux + uz, za - uz - ux), (xb + ux + uz, zb + uz - ux),
                             (xb + ux - uz, zb + uz + ux), (xa - ux - uz, za - uz + ux))], [(0, 1, 2, 3)], line_white)
    for x, z in ((-.200, .150), (0.0, .150), (.200, .150), (-.267, .240), (.267, .240), (-.267, .400), (.267, .400)):
        disk("Resilient mount", *p_pos(x, z, -.004), .0075, .010, rubber, 16, ax_panel)

    # Stepped recessed instrument bezels + 4-corner screws + crisp dial faces + GaugeGlazing + live needles
    glazing_objs: list[bpy.types.Object] = []

    def add_instrument(name, x, z, r, action=None, dy=0.0, slim=False, tile_override=None,
                       pos_fn=p_pos, tilt_rad=PANEL_TILT):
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

    # AN 01-60JE-1 Fig. 2 layout; positions measured on the J 26 panel, order checked on the USAF photo.
    large, small = .0365, .0284
    instruments = (
        ("Compass", -.154, .428, large, None, False),
        ("Clock", -.078, .431, small, None, True),
        ("Suction", .076, .432, small, None, True),
        ("Boost", .154, .436, large, "needle", False),
        ("Airspeed", -.208, .325, large, "needle", False),
        ("Direction", -.095, .331, .0400, "card", False),
        ("Horizon", .025, .330, .0450, "horizon", False),
        ("Coolant", .139, .357, small, "needle", True),
        ("Carb", .139, .284, small, None, True),
        ("Rpm", .216, .331, large, "needle", False),
        ("Altitude", -.202, .231, large, "needle", False),
        ("Turn", -.089, .205, large, "needle", False),
        ("Climb", .032, .208, large, "needle", False),
    )
    for name, x, z, r, action, slim in instruments:
        add_instrument(name, x, z, r, action, SHOCK_DY - .0008, slim)
    # Fig. 2 combined engine gage (live NeedleOilTemp + parked pressure pointers).
    add_instrument("OilTemp", .213, .237, large, "needle", SHOCK_DY - .0008, False, tile_override="EngineGage")
    # Oxygen flow blinker and pressure on the main board, below the shock panel.
    add_instrument("OxygenFlow", .164, .107, .0200, None, 0.0, True)
    add_instrument("Oxygen", .227, .123, .0250, None, 0.0, True)

    # Live CompassCard inside Compass + crisp lubber index + Thousands inset + SlipBall
    cc_verts = [(.030 * math.cos(math.tau * i / 36), 0.0, .030 * math.sin(math.tau * i / 36)) for i in range(36)]
    cc_obj = card("CompassCard", cc_verts, [tuple(range(36))], dial, disc_uv(P51_SLOTS["Compass"], 36))
    cc_obj.location = p_pos(-.154, .428, SHOCK_DY - .0058)
    cc_obj.rotation_euler = (-PANEL_TILT, 0.0, 0.0)
    live.append(cc_obj)
    block("Compass lubber index", p_pos(-.154, .428 + .023, SHOCK_DY - .0083), (.0022, .003, .010), ink, .0004, (-PANEL_TILT, 0, 0))
    block("Compass nose index", p_pos(-.154, .428, SHOCK_DY - .0083), (.0018, .002, .020), ink, .0003, (-PANEL_TILT, 0, 0))

    # Altimeter 1000-ft inset + live needle
    alt_x, alt_z = -.202, .231 - .0135
    alt_in_verts = [p_pos(alt_x + .0115 * math.cos(math.tau * i / 24), alt_z + .0115 * math.sin(math.tau * i / 24), SHOCK_DY - .0048)
                    for i in range(24)]
    card("Thousands inset", alt_in_verts, [tuple(range(24))], dial, disc_uv(P51_SLOTS["AltitudeThousands"], 24))
    th_out = [(-.0009, -.0035), (.0009, -.0035), (.0009, .0075), (0, .0105), (-.0009, .0075)]
    th_obj = card("NeedleAltitudeThousands", [(px, 0.0, pz) for px, pz in th_out], [tuple(range(5))], ink)
    th_obj.location = p_pos(alt_x, alt_z, SHOCK_DY - .0062)
    th_obj.rotation_euler = (-PANEL_TILT, 0.0, 0.0)
    live.append(th_obj)

    # Turn-and-bank slip ball
    slip = disk("SlipBall", *p_pos(-.089, .205 - .0155, SHOCK_DY - .0085), .0036, .005, buff, 18, ax_panel)
    live.append(slip)

    # Lower strip of the main board: ignition, armament and engine switches, gear lamps, limits placard.
    disk("Magneto switch body", *p_pos(-.274, .116, -.003), .015, .010, black, 20, ax_panel)
    block("Magneto switch pointer", p_pos(-.274, .116, -.010), (.006, .007, .022), alloy, .001, (-PANEL_TILT, 0, math.radians(-30)))
    placard("Ignition", *p_pos(-.262, .084, -.0015), rot_x=-PANEL_TILT)
    for i in range(6):
        sx = -.232 + i * .040
        disk("Panel switch collar", *p_pos(sx, .118, -.003), .0065, .006, steel, 16, ax_panel)
        if i in (0, 1):
            block("Switch guard", p_pos(sx, .118, -.012), (.013, .016, .030), red, .002, (-PANEL_TILT, 0, 0))
        else:
            rod("Panel switch toggle", p_pos(sx, .118, -.003), p_pos(sx, .125, -.019), .0026, alloy, 12)
    placard("Armament", *p_pos(-.178, .084, -.0015), rot_x=-PANEL_TILT)
    block("Gear lamp housing", p_pos(.048, .126, -.004), (.100, .012, .024), black, .003, (-PANEL_TILT, 0, 0))
    for lx, name_l, mat_l in ((.016, "GearDownLeft", yellow), (.048, "GearUp", red), (.080, "GearDownRight", yellow)):
        lamp_obj = disk(name_l, *p_pos(lx, .126, -.013), .0070, .006, mat_l, 20, ax_panel)
        live.append(lamp_obj)
        disk("Lamp rim", *p_pos(lx, .126, -.011), .0098, .004, steel, 18, ax_panel)

    def tilted_plane(y0, z0, tilt):
        """(x, height in the plane, offset forward of it) -> aircraft, for a panel through (y0, z0), top forward."""
        return lambda x, h, dy=0.0: (x, y0 + h * math.sin(tilt) + dy * math.cos(tilt),
                                     z0 + h * math.cos(tilt) - dy * math.sin(tilt))

    def tilted_plate(name, outline, pos_fn, depth, mat, face_mat):
        n_o = len(outline)
        bevel(mesh(name, [pos_fn(x, h, off) for off in (0.0, depth) for x, h in outline],
                   [tuple(range(n_o)), tuple(range(2 * n_o - 1, n_o - 1, -1))] +
                   [(i, n_o + i, n_o + (i + 1) % n_o, (i + 1) % n_o) for i in range(n_o)], mat), .0015)
        card(name + " face", [pos_fn(x, h, -.0004) for x, h in outline], [tuple(range(n_o))], face_mat)

    # Centre switch panel, hung from the lower edge of the main board and tilted towards the pilot.
    CSP_TILT = math.radians(15.0)
    csp = tilted_plane(1.336, .098, CSP_TILT)
    ax_csp = (0.0, -math.cos(CSP_TILT), math.sin(CSP_TILT))
    tilted_plate("Centre switch panel", [(-.093, -.198), (.093, -.198), (.137, -.150), (.137, -.004), (-.137, -.004), (-.137, -.150)],
                 csp, .010, black, blind)
    add_instrument("Hydraulic", -.088, -.052, small, None, -.0006, True, pos_fn=csp, tilt_rad=CSP_TILT)
    add_instrument("SightRheostat", .094, -.044, .0200, None, -.0006, True, pos_fn=csp, tilt_rad=CSP_TILT)
    disk("Sight rheostat knob", *csp(.094, -.044, -.013), .0065, .010, black, 16, ax_csp)
    for row, count in ((-.050, 4), (-.104, 6)):
        for i in range(count):
            sx = (i - (count - 1) / 2) * .026
            disk("Centre switch nut", *csp(sx, row, -.003), .0055, .005, steel, 12, ax_csp)
            rod("Centre switch toggle", csp(sx, row, -.003), csp(sx, row + .008, -.017), .0024, alloy, 10)
    placard("CoolantDoor", *csp(-.034, -.132, -.0015), rot_x=-CSP_TILT)
    placard("Limits", *csp(.034, -.132, -.0015), rot_x=-CSP_TILT)
    rod("Parking brake shaft", csp(0.0, -.018, .004), csp(0.0, -.018, -.034), .005, steel, 14)
    rod("Parking brake T-handle", csp(-.026, -.018, -.036), csp(.026, -.018, -.036), .0065, black, 16)
    for x, h in ((-.128, -.012), (.128, -.012), (-.128, -.146), (.128, -.146), (-.088, -.190), (.088, -.190)):
        screw(*csp(x, h, -.0014), r=.0028, axis=ax_csp)

    # Fuel selector on its sloping box between the floor boards.
    FSB_TILT = math.radians(46.0)
    fsb = tilted_plane(1.262, -.140, FSB_TILT)
    ax_fsb = (0.0, -math.cos(FSB_TILT), math.sin(FSB_TILT))
    tilted_plate("Fuel selector face", [(-.086, -.050), (.086, -.050), (.086, .054), (-.086, .054)], fsb, .012, black, blind)
    block("Fuel selector housing", (0.0, 1.300, -.196), (.150, .110, .120), rail, .006)
    disk("Fuel valve bezel", *fsb(-.022, .006, -.003), .036, .008, alloy, 28, ax_fsb)
    disk("Fuel valve dial", *fsb(-.022, .006, -.008), .030, .004, black, 28, ax_fsb)
    block("Fuel selector handle", fsb(-.022, .010, -.015), (.013, .012, .046), red, .003, (-FSB_TILT, 0, 0))
    disk("Fuel selector cap", *fsb(-.022, .006, -.022), .009, .006, steel, 14, ax_fsb)
    placard("FuelSelector", *fsb(-.022, -.040, -.0015), rot_x=-FSB_TILT)
    block("Fuselage tank vent lever gate", fsb(.056, .004, -.003), (.018, .006, .080), steel, .001, (-FSB_TILT, 0, 0))
    rod("Fuselage tank vent lever", fsb(.056, .020, -.004), fsb(.056, .024, -.034), .0035, red, 12)

    # Everything authored after this mark is moved to its station by place().
    placed: set[bpy.types.Object] = set(collection.objects)
    placed_specs = 0

    def place(dy, dz):
        """Move the objects and pivots authored since the last call to their station."""
        nonlocal placed, placed_specs
        for obj in set(collection.objects) - placed:
            obj.location.y += dy
            obj.location.z += dz
        placed = set(collection.objects)
        for i in range(placed_specs, len(animated_specs)):
            n_a, parts_a, p_a, parent_a = animated_specs[i]
            animated_specs[i] = (n_a, parts_a, (p_a[0], p_a[1] + dy, p_a[2] + dz), parent_a)
        placed_specs = len(animated_specs)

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

    place(.82, -.172)  # on the floor boards ahead of the seat

    # Fuselage rear tank gauge (port shelf)
    disk("Fuselage fuel bezel", -.250, .140, .112, .028, .014, black, 24)
    card("Fuselage fuel dial",
         [(-.250 + .024 * math.cos(math.tau * k / 24), .132, .112 + .024 * math.sin(math.tau * k / 24))
          for k in range(24)], [tuple(range(24))], dial, disc_uv(P51_SLOTS["FuelRear"], 24))
    glazing_objs.append(disk("Fuselage fuel glass", -.250, .130, .112, .023, .002, gauge_glass, 20))
    block("Fuselage fuel mount", (-.286, .146, .112), (.042, .024, .048), rail, .003)

    place(CONTROLS_DY, -.060)

    # Instrument lamps clamped to the crash bar, aimed at the panel.
    for s in (-1, 1):
        a, b = Vector((s * .224, 1.186, .474)), Vector((s * .208, 1.232, .448))
        rod("Instrument lamp clamp", (s * .236, 1.160, .491), a, .0055, black, 12)
        rod("Instrument lamp body", a, b, .0125, black, 18)
        rod("Instrument lamp lens", b, b + (b - a).normalized() * .0016, .0095, ink, 14)

    # -----------------------------------------------------------------------
    # K-14A Gyro Reflector Gunsight (Centered on pilot eye datum X = 0.0)
    # -----------------------------------------------------------------------
    # Authored at a reduced size about (0, .460, .704) and then set to the size and place measured on the
    # USAF photo: rear lid 0.12 m wide at y = 1.08, pad top at z = 0.668, reflector centre at z = 0.705.
    SIGHT_SCALE, SIGHT_FROM, SIGHT_TO = 1.62, Vector((0.0, .460, .704)), Vector((0.0, 1.136, .668))
    before_sight = set(collection.objects)
    sx, sy = 0.0, 0.460
    refl_lo_y, refl_lo_z, refl_hi_y, refl_hi_z, refl_hw = sy - .008, .7080, sy + .0295, .7455, .050
    # Lower housing with the oval rear lid, on a round mount.
    smooth_block("K-14A lower housing", (sx, sy + .004, .637), (.088, .086, .054), frame_black, .005, segments=3)
    lid_hw, lid_hh, lid_z = .0361, .0150, .634
    lid = [(sx + side * (lid_hw - lid_hh) + lid_hh * math.cos(math.radians(a)), lid_z + lid_hh * math.sin(math.radians(a)))
           for side, a0 in ((1, -90), (-1, 90)) for a in range(a0, a0 + 181, 15)]
    plate("K-14A rear lid", lid, sy - .045, .008, frame_black, .001)
    for bx in (-.012, .012):
        block("K-14A lid catch", (bx, sy - .0465, lid_z + .006), (.0035, .004, .009), steel, .0006)
    disk("K-14A mount ring", sx, sy + .004, .604, .031, .016, frame_black, 32, (0, 0, 1))
    disk("K-14A mount base", sx, sy + .006, .594, .036, .008, frame_black, 32, (0, 0, 1))

    # Sculpted matte-black K-14A gyro body + rounded NO HAND HOLD crash pad + scale arc
    smooth_block("K-14A cast body", (sx, sy + .004, .668), (.094, .092, .044), frame_black, .010, segments=4)
    pad_cushion = DCushion(sx, sy - .0415, .656, .669, .704, .046, .014, .004, .0065, corner_radius=.006, arch_power=2.05)
    plate("K-14A crash pad mount", pad_cushion.outline(48, inflate=.0015), sy - .0415, .003, frame_black, .0008)
    pad_verts, pad_faces = pad_cushion.mesh(nx=40, nz=20)
    pad_obj = mesh("K-14A forehead crash pad", pad_verts, pad_faces, rubber, smooth=True)
    pad_obj.modifiers["EdgeSplit"].split_angle = math.radians(60.0)
    lab_verts, lab_faces, lab_uvs = pad_cushion.label(.046, .023, .677)
    (pu0, pv0), _, (pu1, pv1), _ = placard_uv_corners(PAD_STENCIL_ASPECT)
    card("K14Pad label", lab_verts, lab_faces, pad_stencil,
         lambda i: (pu0 + (pu1 - pu0) * lab_uvs[i][0], pv0 + (pv1 - pv0) * lab_uvs[i][1]))

    # Semi-circular wingspan/range scale arc (120..30) behind the crash pad brow (below -2.5 deg)
    arc_r = .047
    arc_y, arc_zc = sy - .035, .6655
    arc_angs = [math.radians(18 + (162 - 18) * i / 16) for i in range(17)]
    arc_pts = [(sx + arc_r * math.cos(a), arc_y, arc_zc + arc_r * math.sin(a)) for a in arc_angs]
    arc_back = [(x, arc_y + .007, z) for x, _, z in arc_pts]
    n_arc = len(arc_pts)
    mesh("K-14A scale housing", [*arc_pts, *arc_back],
         [tuple(range(n_arc - 1, -1, -1)), tuple(n_arc + i for i in range(n_arc))] +
         [(i, (i + 1) % n_arc, n_arc + (i + 1) % n_arc, n_arc + i) for i in range(n_arc)],
         frame_black, smooth=False)
    card("K14Arc label", [(x, arc_y - .0008, z) for x, _, z in arc_pts], [tuple(range(n_arc))], dial,
         lambda vi: atlas_uv(P51_SLOTS["K14Arc"], .5 + .5 * math.cos(arc_angs[vi]), .5 + .5 * math.sin(arc_angs[vi])))

    # Gyro motor drum on PORT (-X) flank in matte black, brown Bakelite wingspan knob on STARBOARD (+X)
    drum_x = sx - .053
    disk("K-14A gyro drum", drum_x, sy + .004, .634, .021, .018, frame_black, 28, (1, 0, 0))
    for k in range(16):
        a = k * math.tau / 16
        rod("K-14A drum knurl", (drum_x - .008, sy + .004 + .021 * math.cos(a), .634 + .021 * math.sin(a)),
            (drum_x + .008, sy + .004 + .021 * math.cos(a), .634 + .021 * math.sin(a)), .0011, frame_black, 6)
    for k in range(12):  # range marks on the rim between the knurls
        a = (k + .25) * math.tau / 12
        rod("K-14A drum mark", (drum_x + .0088, sy + .004 + .0211 * math.cos(a), .634 + .0211 * math.sin(a)),
            (drum_x + .0062, sy + .004 + .0211 * math.cos(a), .634 + .0211 * math.sin(a)), .00035, silver, 6)
    # Braided cords from both sides of the housing down to the foot of the sight (J 26 photo).
    disk("K-14A cord socket", sx + .047, sy + .004, .628, .0075, .010, frame_black, 16, (1, 0, 0))
    smooth_pipe("K-14A power cord", [(sx + .050, sy + .004, .628), (sx + .0565, sy + .003, .626), (sx + .0605, sy + .003, .620),
                                     (sx + .0615, sy + .003, .612), (sx + .0595, sy + .003, .604), (sx + .053, sy + .004, .598),
                                     (sx + .044, sy + .005, .595), (sx + .034, sy + .006, .594)], .0024, cord, resolution=3)
    smooth_pipe("K-14A range cord", [(drum_x + .004, sy + .010, .616), (drum_x - .002, sy + .012, .604),
                                     (drum_x + .006, sy + .012, .594), (sx - .032, sy + .008, .593)], .0024, cord, resolution=3)

    # Projector barrel and condenser lens on top of the body, under the combiner
    disk("K-14A lens barrel", sx, sy + .002, .692, .030, .010, frame_black, 32, (0, 0, 1))
    disk("K-14A condenser lens", sx, sy + .002, .698, .024, .004, gauge_glass, 32, (0, 0, 1))

    # Combiner glass held only by two short chamfered ears over its lower corners (upper
    # ~72 % of each edge bare glass), each on a cast cheek outboard of the lens barrel.
    refl_bl, refl_br, refl_tl = (-refl_hw, refl_lo_y, refl_lo_z), (refl_hw, refl_lo_y, refl_lo_z), (-refl_hw, refl_hi_y, refl_hi_z)
    for side in (-1, 1):
        ear_v, ear_f = corner_ear(refl_bl, refl_br, refl_tl, side, .0034, overlap=.0035, outboard=.0055,
                                  top_in=.016, top_out=.021, below=.004, front=.0026, back=.0026)
        bevel(mesh("K-14A glass ear", ear_v, ear_f, frame_black), .0009, segments=2)
        foot = [ear_v[k] for k in (0, 1, 4, 5)]
        cheek_x0, cheek_x1 = .0435, max(abs(p[0]) for p in ear_v) + .0005
        cheek_y0, cheek_y1 = min(p[1] for p in foot) - .001, sy + .001
        cheek_z0, cheek_z1 = .640, max(p[2] for p in foot) + .001
        block("K-14A glass cheek", (sx + side * (cheek_x0 + cheek_x1) * .5, (cheek_y0 + cheek_y1) * .5, (cheek_z0 + cheek_z1) * .5),
              (cheek_x1 - cheek_x0, cheek_y1 - cheek_y0, cheek_z1 - cheek_z0), frame_black, .0025)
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

    to_station = Matrix.Translation(SIGHT_TO) @ Matrix.Scale(SIGHT_SCALE, 4) @ Matrix.Translation(-SIGHT_FROM)
    for obj in set(collection.objects) - before_sight:
        obj.data.transform(to_station @ obj.matrix_basis)
        obj.matrix_basis = Matrix.Identity(4)
        for mod in obj.modifiers:
            if mod.type == "BEVEL":
                mod.width *= SIGHT_SCALE
    # Mount arm from the sight to the head of the panel.
    arm_y1 = p_pos(0.0, .505, -.001)[1]
    block("K-14A mount arm", (0.0, (1.150 + arm_y1) / 2, .4925), (.074, arm_y1 - 1.150, .012), black, .002)
    # Two flat straps from the sight housing to the head of the shock panel (J 26 photo).
    for side in (-1, 1):
        a, b = Vector((side * .058, 1.150, .528)), Vector(p_pos(side * .058, .470, SHOCK_DY - .003))
        rod_v = [tuple(p + Vector((dx, 0.0, dz))) for p in (a, b) for dx in (-.0012, .0012) for dz in (-.007, .007)]
        mesh("K-14A mount strap", rod_v, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (1, 5, 7, 3), (0, 2, 6, 4)], steel)
    place(0.0, 0.0)  # the lamps and the sight are already at their stations

    # -----------------------------------------------------------------------
    # 4. Port & Starboard Consoles, Stick, Rudder Pedals & Armored Seat
    # -----------------------------------------------------------------------
    def wall_x_at(y, z, dy=CONTROLS_DY, dz=0.0):
        """Sidewall at the station where place() puts a console authored at (y, z)."""
        return wall_x(y + dy, z + dz, bvh_fc)

    # --- PORT CONSOLE: Throttle / Prop / Mixture Quadrant + Trim Pedestal + Flaps + Gear ---
    qw = wall_x_at(.35, .28, dz=-.030)
    qx_base = -(qw - .048)
    qy_c, qz_c = .340, .240
    smooth_block("Port throttle quadrant box", (qx_base, qy_c, qz_c), (.088, .220, .106), black, .010)
    block("Quadrant cheek plate", (qx_base, qy_c, qz_c + .053), (.080, .202, .010), black, .003)
    placard_top("Power", qx_base + .008, qy_c - .074, qz_c + .060)  # inboard of the sidewall rib

    # Live ThrottleLever, PropLever, MixtureLever (slotted gates + sculpted grips + friction wheel)
    lever_specs = (
        ("ThrottleLever", -.026, .355, .384, .019, .019, .019, black),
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
        ]
        if l_name == "ThrottleLever":
            # Ribbed twist grip of the K-14 installation; it lies across the lever and points inboard (J 26 photo).
            ga, gb = Vector((lx - .003, ly - .003, lz - .002)), Vector((lx + .080, ly + .021, lz + .004))
            l_parts.append(rod("Throttle grip", ga, gb, rx, mat_g, 24))
            for k in range(12):
                c = ga.lerp(gb, .16 + .064 * k)
                l_parts.append(rod("Throttle grip rib", c, c + (gb - ga).normalized() * .0032, rx + .0014, mat_g, 24))
            l_parts.append(rod("Throttle grip collar", ga, ga.lerp(gb, .10), rx + .0020, alloy, 24))
            l_parts.append(rod("Throttle mic button", gb, gb + (gb - ga).normalized() * .004, .0062, red, 14))
        else:
            l_parts.append(build_smooth_knob("Quadrant lever knob", lx, ly, lz, rx, ry, rz, mat_g))
        animated_specs.append((l_name, l_parts, piv, None))

    # Quadrant friction lock wheel & lever on inboard cheek
    rod("Throttle friction spindle", (qx_base + .042, qy_c + .02, qz_c + .016),
        (qx_base + .062, qy_c + .02, qz_c + .016), .0075, steel, 16)
    disk("Throttle friction knob", qx_base + .064, qy_c + .02, qz_c + .016, .020, .009, black, 24, (1, 0, 0))
    for k in range(8):
        a = k * math.tau / 8
        rod("Friction star lobe", (qx_base + .064, qy_c + .02 + .020 * math.cos(a), qz_c + .016 + .020 * math.sin(a)),
            (qx_base + .064, qy_c + .02, qz_c + .016), .0042, black, 8)

    place(CONTROLS_DY, -.030)

    # Port trim pedestal, gear and flap levers
    tw = wall_x_at(.09, .22, dz=-.060)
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
    gw_p = wall_x_at(.22, .14, dz=-.060)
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
    mpw = wall_x_at(-.32, .27, dz=-.060)
    smooth_block("Port map case", (-(mpw - .026), -.32, .195), (.034, .142, .122), pad, .008, rotation=(0, math.radians(10), 0))
    block("Map case strap", (-(mpw - .0445), -.32, .195), (.004, .024, .104), webbing, 0.0, rotation=(0, math.radians(10), 0))

    place(CONTROLS_DY, -.060)

    # --- STARBOARD CONSOLE: A-12 Oxygen Regulator, Electrical Switch Box, SCR-522-A, Crank & Release ---
    sw_r = wall_x_at(.32, .22, .935, .010)
    rx_s = sw_r - .044
    # A-12 Oxygen Regulator (forward starboard) with real dial face
    # Round black drum on a shelf, its face turned towards the pilot (J 26 photo).
    ox_d = Vector((-.80, -.60, 0.0))
    ox_r = Vector((.60, -.80, 0.0))  # to the right on the face as the pilot sees it
    ox_c = Vector((rx_s - .010, .355, .212))

    def ox(right, up, out):
        return tuple(ox_c + ox_r * right + Vector((0.0, 0.0, up)) + ox_d * out)

    smooth_disk("Oxygen regulator body", *ox(0, 0, 0), .048, .056, black, 40, .006, tuple(ox_d))
    disk("Oxygen regulator rim", *ox(0, 0, .016), .0515, .012, black, 40, tuple(ox_d))
    for k in range(20):
        a = k * math.tau / 20
        rod("Oxygen regulator rib", ox(.0515 * math.cos(a), .0515 * math.sin(a), .010),
            ox(.0515 * math.cos(a), .0515 * math.sin(a), .022), .0022, black, 6)
    disk("Oxygen regulator bezel", *ox(0, .012, .0295), .023, .005, black, 24, tuple(ox_d))
    card("Oxygen regulator dial", [ox(.019 * math.cos(math.tau * k / 24), .012 + .019 * math.sin(math.tau * k / 24), .0325)
                                   for k in range(24)], [tuple(range(24))], dial, disc_uv(P51_SLOTS["Oxygen"], 24))
    disk("Oxygen diluter knob", *ox(.020, -.026, .032), .0075, .010, black, 16, tuple(ox_d))
    disk("Oxygen emergency knob", *ox(-.020, -.026, .032), .0075, .010, red, 16, tuple(ox_d))
    block("Oxygen regulator shelf", (rx_s + .006, .355, .2635), (.076, .092, .005), rail, .002)
    placard_top("OxygenReg", rx_s + .004, .355, .2665, read_along="y", outboard=1.0)
    rod("Oxygen hose brass ferrule", (rx_s - .020, .354, .168), (rx_s - .020, .346, .146), .0125, brass, 16)
    place(.935, .010)
    # Corrugated breathing hose: down from the regulator, inboard of the switch panel, to the floor by the seat.
    oxy_pts = [(rx_s - .020, 1.283, .160), (rx_s - .040, 1.268, .085), (rx_s - .066, 1.215, -.030),
               (rx_s - .078, 1.120, -.150), (rx_s - .086, .980, -.262), (rx_s - .092, .840, -.332)]
    smooth_pipe("Oxygen corrugated hose", oxy_pts, .0125, rubber, resolution=4)
    place(0.0, 0.0)

    # Main Electrical Switch & Breaker Panel (angled toward pilot, black anodized switch plate!)
    ew_r = wall_x_at(.14, .21, .960, -.118)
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
    rw_r = wall_x_at(-.10, .22, .960, -.118)
    rx_rad = rw_r - .042
    smooth_block("SCR-522-A radio box", (rx_rad, -.105, .220), (.072, .130, .086), black, .008)
    placard_top("Radio", rx_rad + .004, -.074, .265, read_along="y", outboard=1.0)
    for i in range(4):
        bx_r = rx_rad - .021 + i * .014
        disk("Radio channel button", bx_r, -.134, .267, .0060, .010, steel, 16, (0, 0, 1))
    disk("Radio volume knob", rx_rad - .038, -.105, .220, .011, .009, black, 18, (1, 0, 0))

    place(.960, -.118)

    # Starboard Canopy Hand Crank & Red Emergency Release
    cw_r = wall_x_at(.04, .35, .978, -.115)
    cx_cr = cw_r - .006
    disk("Canopy crank boss", cx_cr, .040, .350, .022, .034, rail, 24, (1, 0, 0))
    strip("Canopy crank arm", (cw_r - .027, .040, .350), (cw_r - .027, -.018, .362), .010, .012, steel)
    rod("Canopy crank handle", (cw_r - .027, -.018, .362), (cw_r - .057, -.018, .362), .0085, black, 16)

    place(.978, -.115)

    er_w = wall_x_at(.48, .33, .720, -.024)
    ex_rel = er_w - .014  # bracket bolted to the sidewall (was 12 mm proud of it)
    block("Canopy release bracket", (ex_rel, .480, .334), (.024, .068, .024), rail, .003)
    # Placard on the sidewall skin between the frame ribs (it floated 35 mm off the wall).
    placard_side("Release", wall_x_at(.44, .302, .720, -.024) - .0045, .440, .302, normal_x=-1.0)
    place(.720, -.024)
    # Long red release bar along the sill, bent inboard at the front (J 26 photo).
    rel = [(wall_x(yy, .312, bvh_fc) - dx, yy, zz) for yy, dx, zz in ((1.085, .030, .302), (1.20, .032, .310), (1.315, .034, .318))]
    rel.append((rel[-1][0] - .026, 1.338, .322))
    rel_pts = [Vector(rel[0]), Vector(rel[1]), Vector(rel[2])]
    knee, tip = rel_pts[2], Vector(rel[3])
    rel_pts[2:] = [knee.lerp(rel_pts[1], .10)] + [
        (knee.lerp(rel_pts[1], .10)).lerp(knee, f).lerp(knee.lerp(tip, .45), f) for f in (.25, .5, .75)] + [knee.lerp(tip, .45), tip]
    swept_section("Emergency canopy release", rel_pts, [(-.0045, -.0105), (.0045, -.0105), (.0045, .0105), (-.0045, .0105)],
                  lambda _p: Vector((0.0, 0.0, 1.0)), red, split_deg=30.0)
    block("Canopy release mount", (rel[0][0] + .014, 1.098, .300), (.030, .040, .034), rail, .003)
    disk("Canopy release pivot", rel[0][0] - .006, 1.098, .302, .0085, .008, steel, 6, (1, 0, 0))
    place(0.0, 0.0)

    # --- CENTER CONTROL STICK & CAST RUDDER PEDALS ---
    stick_piv = (0.0, .255, -.085)
    block("Stick floor housing", (0.0, .255, -.119), (.112, .148, .078), rail, .008)
    build_pleated_boot("Stick rubber boot", 0.0, .255, -.080, .015, .048, .022, rubber)

    stick_parts = [
        smooth_pipe("Control stick column", [
            (0.0, .255, -.065), (0.0, .265, .060), (0.0, .225, .205), (.006, .195, .310)
        ], .015, paint, resolution=4),
        # Sculpted USAAF B-8 contoured pistol grip
        smooth_block("Control stick grip", (.006, .190, .355), (.042, .054, .102), black, .014,
                     segments=4, rotation=(math.radians(16), 0, math.radians(-3))),
        smooth_block("Stick head housing", (.006, .202, .404), (.046, .052, .032), black, .008),
        disk("Stick gun trigger", .006, .162, .378, .0085, .012, red, 14),
        disk("Stick bomb button", .006, .182, .422, .0075, .008, red, 14, (0, 0, 1)),
        rod("Stick trigger guard", (.024, .158, .342), (.024, .162, .396), .0038, steel, 10),
    ]
    animated_specs.append(("ControlColumn", stick_parts, stick_piv, None))

    place(.895, -.155)

    # Cast North American Rudder Pedals (animated fore/aft! Clearly visible in footwell)
    py_ped = .545
    for s in (-1, 1):
        px_p = s * .232  # J 26: the pads show on both sides of the centre switch panel
        ped_parts = [
            # Runs forward from the back of the pedal into the firewall; nothing sticks out towards the seat.
            rod("Rudder pushrod", (px_p, py_ped + .010, .035), (px_p, py_ped + .240, .020), .012, steel, 16),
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

    place(1.085, -.150)

    # --- ARMOURED PILOT SEAT & USAAF HARNESS ---
    # One pressed bucket (NASM and J 26 photos): the section is a U that is deepest where pan and back meet.
    # Rows: y, z of the centre line, half width, y, z of the rim.
    seat_rows = ((1.036, -.188, .185, 1.036, -.176), (1.020, -.166, .190, 1.022, -.134), (.950, -.160, .197, .955, -.085),
                 (.850, -.162, .203, .872, -.037), (.740, -.166, .207, .800, .000), (.668, -.150, .210, .762, .022),
                 (.630, -.095, .210, .738, .050), (.600, .000, .210, .710, .095), (.570, .110, .205, .666, .150),
                 (.535, .225, .195, .609, .245), (.508, .315, .180, .557, .325), (.495, .362, .165, .523, .366),
                 (.487, .378, .155, .497, .381))
    seat_verts = []
    for yy, zz, w, ry, rz in seat_rows:
        side_pts = [(w + .020, 1.0), (w + .008, .55), (w - .004, .16), (w - .034, .02), (w * .5, 0.0)]
        section = [(-x, f) for x, f in side_pts] + [(0.0, 0.0)] + list(reversed(side_pts))
        seat_verts += [(x, yy + (ry - yy) * f, zz + (rz - zz) * f) for x, f in section]
    n_sec = 11
    skin_thickness(mesh("Pilot seat bucket", seat_verts,
                        [(i * n_sec + k, i * n_sec + k + 1, (i + 1) * n_sec + k + 1, (i + 1) * n_sec + k)
                         for i in range(len(seat_rows) - 1) for k in range(n_sec - 1)], seat_mat, True), .005)
    for i in range(1, len(seat_rows) - 2, 2):
        yy, zz, w = seat_rows[i][:3]
        for s in (-1, 1):
            rivet("Seat rivet", (s * (w - .045), yy, zz + .004), (0, .3, 1) if i < 6 else (0, 1, .3), .0030, silver)
    smooth_block("Seat leather cushion", (0.0, .845, -.123), (.336, .300, .072), pad, .022)
    for s in (-1, 1):
        rod("Seat support tube", (s * .150, .930, -.166), (s * .150, .930, FLOOR_Z + .006), .011, rail, 14)
        rod("Seat support tube", (s * .150, .640, -.140), (s * .150, .560, FLOOR_Z - .004), .011, rail, 14)

    # 5/16 in plate behind the seat and 7/16 in head plate, leaning forward at the top.
    def armour(name, half_xz, y_at, thickness, mat):
        xz = [*half_xz, *[(-x, z) for x, z in reversed(half_xz)]]
        n_p = len(xz)
        return bevel(mesh(name, [(x, y_at(z) + off, z) for off in (0.0, thickness) for x, z in xz],
                          [tuple(range(n_p)), tuple(range(2 * n_p - 1, n_p - 1, -1))] +
                          [(i, n_p + i, n_p + (i + 1) % n_p, (i + 1) % n_p) for i in range(n_p)], mat), .0015)

    def head_y(z):
        return .333 + (z - .440) * .125

    head_half = [(.205, .385), (.205, .418), (.178, .452), (.128, .482), (.110, .522), *[(.046 + .062 * math.cos(math.radians(a)), .738 + .061 * math.sin(math.radians(a))) for a in range(0, 90, 12)],
                 (.030, .800)]
    armour("Seat armour plate", [(.200, FLOOR_Z - .002), (.200, .425)], lambda z: .322 + (.425 - z) * .245, .008, paint)
    armour("Head armour plate", head_half, head_y, .011, frame_black)
    smooth_block("Headrest pad", (0.0, .396, .660), (.150, .048, .132), pad, .020)
    for x, z in ((.165, .432), (.095, .447), (.030, .432)):
        for s in (-1, 1):
            disk("Armour bolt", s * x, head_y(z) + .0125, z, .0085, .005, frame_black, 14)
    for s in (-1, 1):
        # Stitched USAAF shoulder & lap harness webbing + steel buckles
        w_s = s * .082
        def on_seat(row, x, lift=.011):
            """Point on the seat surface at a row of seat_rows, lifted towards the pilot."""
            a, b = seat_rows[max(0, row - 1)], seat_rows[min(len(seat_rows) - 1, row + 1)]
            ln = math.hypot(b[0] - a[0], b[1] - a[1])
            return (x, seat_rows[row][0] + (b[1] - a[1]) / ln * lift, seat_rows[row][1] - (b[0] - a[0]) / ln * lift)

        # Looped round the bar behind the seat back and stitched to itself (J 26 photo).
        path = [(w_s, .378, .3935), (w_s, .362, .3895), (w_s, .3535, .3905), (w_s, .3478, .3955), (w_s, .3478, .4010),
                (w_s, .3530, .4058), (w_s, .362, .4068), (w_s, .390, .4050), (w_s, .474, .397)]
        path += [on_seat(row, w_s * (1.0 + .04 * (12 - row))) for row in range(12, 6, -1)]
        # Over the back edge of the cushion and down to the buckle in the middle of the lap belt.
        path += [(s * .096, .640, -.052), (s * .090, .676, -.074), (s * .080, .718, -.0805), (s * .062, .775, -.0830),
                 (s * .034, .842, -.0830)]
        belts = [[(px + off, py, pz) for px, py, pz in path for off in (-.021, .021)]]
        lap = [(s * .200, .690, -.030), (s * .186, .716, -.062), (s * .160, .748, -.0790), (s * .110, .800, -.0835),
               (s * .024, .858, -.0835)]
        belts.append([(px, py + off, pz) for px, py, pz in lap for off in (-.022, .022)])
        for verts in belts:
            skin_thickness(mesh("Harness webbing", verts,
                                [(i, i + 1, i + 3, i + 2) for i in range(0, len(verts) - 2, 2)], webbing), .0025)
        bx, by, bz = on_seat(8, w_s * 1.16, .011)
        block("Harness adjustment buckle", (bx, by, bz), (.045, .007, .024), steel, .002, (math.radians(17), 0, 0))
        for row_y, row_z in ((.392, .4062), (.418, .4038)):
            block("Harness stitching", (w_s, row_y, row_z), (.034, .0016, .0008), cord, 0.0, (math.radians(-5.4), 0, 0))
        block("Lap belt adjuster", (s * .110, .800, -.0800), (.024, .050, .007), steel, .002)
    block("Lap belt buckle", (0.0, .856, -.0780), (.066, .054, .010), steel, .003)
    rod("Harness guide bar", (-.170, .3545, .398), (.170, .3545, .398), .0050, steel, 14)

    # Fuselage-tank top deck: closes the bay behind the armour at shoulder height under the rear bubble.
    deck_y0, deck_y1, deck_z = -.676, .334, .400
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
        return [(wx * math.cos(a), y, sz - (sz - floor_z(y) + .030) * (math.sin(a) ** .44))
                for a in (math.pi * i / (n - 1) for i in range(n))]

    s_rings = [shadow_ring(y) for y in (-.82, -.50, -.18, .22, .68, 1.02, 1.36, 1.64, 1.90)]
    ns = len(s_rings[0])
    live.append(mesh("CabinShadowTub", [p for r in s_rings for p in r],
                     [(i * ns + j, i * ns + j + 1, (i + 1) * ns + j + 1, (i + 1) * ns + j)
                      for i in range(len(s_rings) - 1) for j in range(ns - 1)],
                     rail, smooth=False))
    # Shadow-only panel proxy, just behind the main board.
    sp_xz = [(x * .97, z) for x, z in panel_xz]
    live.append(mesh("CabinShadowPanel", [p_pos(x, z, off) for off in (.014, .020) for x, z in sp_xz],
                     [tuple(range(np_n)), tuple(range(2 * np_n - 1, np_n - 1, -1))] +
                     [(i, np_n + i, np_n + (i + 1) % np_n, (i + 1) % np_n) for i in range(np_n)], rail))
    live.append(armour("CabinShadowHeadPlate", head_half, lambda z: head_y(z) + .002, .007, rail))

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

    # From the frame of the stations into the aircraft. A part with its own origin (levers, needles, cards, lamps) turns
    # about it, so the origin moves; the rest has its points in aircraft coordinates.
    for obj in collection.objects:
        if obj.name in animated_nodes or obj.location.length > 1e-6:
            obj.location -= STATIONS_FROM_AIRCRAFT
        elif obj.type == "MESH":
            obj.data.transform(Matrix.Translation(-STATIONS_FROM_AIRCRAFT))
    bpy.context.view_layer.update()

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
