"""Original F Mk XIVe dial artwork; run with Python + Pillow before Blender.

The panel is the Spitfire IX layout with the Griffon-era fit: the ASI runs to
500 mph, the fuel gauge to 96 imp gal, and the sight placard is the Gyro
Gunsight Mk II. Angles are shared with SpitfireMk14Cockpit.cs.
"""

import argparse
import math
import random

# Labels clockwise from the start mark. Angles are measured clockwise from 12.
# Keep the live deflections in SpitfireCockpit.cs calibrated to these marks.
DIALS = {
    "Airspeed": ("AIR SPEED", "M.P.H.", (40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 500),
                 (-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150), 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("CLIMB", "1,000 FT / MIN", ("3", "2", "1", "0", "1", "2", "3"),
              (-135, -90, -45, 0, 45, 90, 135), 5),
    "Altitude": ("ALTITUDE", "FEET", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "Direction": ("", "", (), (), 1),
    "Turn": ("TURN", "L                 R", (), (), 1),
    "Rpm": ("R.P.M.", "HUNDREDS", (0, 5, 10, 15, 20, 25, 30, 35),
            tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "Boost": ("BOOST", "LB / SQ IN", ("-4", "0", "+4", "8", "12", "16", "20"),
              tuple(range(-135, 136, 45)), 4),
    "Coolant": ("COOLANT", "°C", (0, 30, 60, 90, 120, 150), tuple(range(-135, 136, 54)), 3),
    "OilTemp": ("OIL TEMP", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "Fuel": ("FUEL", "IMP GAL", (0, 20, 40, 60, 80, 96), tuple(range(-135, 136, 54)), 2),
    "OilPressure": ("OIL PRESS", "LB / SQ IN", (0, 25, 50, 75, 100), (-135, -67.5, 0, 67.5, 135), 5),
    "FuelPressure": ("FUEL PRESS", "LB / SQ IN", (0, 2, 4, 6, 8, 10), tuple(range(-135, 136, 54)), 2),
    "Brakes": ("BRAKES", "AIR PRESS", (0, 40, 80, 120, 160), (-135, -67.5, 0, 67.5, 135), 2),
    "Compass": ("", "", ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"),
                tuple(range(0, 360, 30)), 3),
    "Oxygen": ("OXYGEN", "", (), (), 1),
}

SIZE = 2048
CELL = 400
COLS = 5
ART = 512
SLOTS = {key: i for i, key in enumerate(DIALS)}
PLACARDS = {
    "Ignition": ("IGNITION", "L                 R"),
    "Gear": ("UNDERCARRIAGE", "UP     /     DOWN"),
    "Flaps": ("FLAPS", "UP   /   DOWN"),
    "FuelLamp": ("FUEL PRESSURE", "WARNING"),
    "Cooling": ("RADIATOR", "AUTO   /   OPEN"),
    "Starting": ("STARTER        BOOSTER COIL", "PUSH"),
    "Sight": ("GYRO GUNSIGHT", "MK. II"),
    "Trim": ("TAIL TRIM", "NOSE UP"),
    "Quadrant": ("THROTTLE", "CLOSED   /   OPEN"),
}
SLOTS.update({key: i for i, key in enumerate(PLACARDS, len(SLOTS))})


def title(draw, point, text, size, color):
    draw.text(point, str(text), font=ImageFont.load_default(size=size), fill=color, anchor="mm")


def dial(image, i, name, spec):
    c = ART / 2
    rng = random.Random(i)
    grain = Image.new("L", (64, 64))
    grain.putdata([rng.randrange(20, 25) for _ in range(64 * 64)])
    tile = grain.resize((ART, ART), Image.Resampling.BILINEAR).convert("RGB")
    draw = ImageDraw.Draw(tile)
    ink = (216, 210, 186)
    muted = (147, 145, 123)
    label, unit, labels, angles, divisions = spec

    def point(angle, r):
        a = math.radians(angle)
        return c + r * math.sin(a), c - r * math.cos(a)

    for j, (number, angle) in enumerate(zip(labels, angles)):
        draw.line((point(angle, 223), point(angle, 197)), fill=ink, width=5)
        title(draw, point(angle, 167), number, 37 if len(labels) <= 10 else 30, ink)
        if j + 1 < len(angles) or name in {"Altitude", "Compass"}:
            end = angles[j + 1] if j + 1 < len(angles) else 360
            for k in range(1, divisions):
                sub = angle + (end - angle) * k / divisions
                draw.line((point(sub, 222), point(sub, 209)), fill=muted, width=3)

    title(draw, (c, 181), label, 33, ink)
    title(draw, (c, 321), unit, 25, muted)
    if name in {"Brakes", "OilPressure", "FuelPressure", "Oxygen"}:
        title(draw, (c, 352), "INOP", 26, (191, 131, 81))
    if name == "Horizon":
        draw.arc((45, 45, 467, 467), 200, 340, fill=ink, width=5)
        for angle in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
            draw.line((point(angle, 211), point(angle, 191)), fill=ink, width=5)
    if name == "Turn":
        draw.arc((92, 176, 420, 374), 39, 141, fill=muted, width=9)
        for xx in (215, 297):
            draw.line((xx, 339, xx, 376), fill=ink, width=6)
    if name == "Direction":
        draw.rounded_rectangle((97, 150, 415, 331), radius=16, fill=(37, 40, 36), outline=muted, width=5)
        draw.line((c, 168, c, 194), fill=ink, width=6)
    if name == "Oxygen":
        draw.arc((47, 42, 465, 460), 205, 335, fill=muted, width=6)
        for angle in range(-65, 66, 13):
            draw.line((point(angle, 210), point(angle, 188)), fill=ink, width=5)
        title(draw, (c, 242), "SUPPLY", 25, muted)
    paste(image, i, tile)


def paste(image, slot, tile):
    image.paste(tile.resize((CELL, CELL), Image.Resampling.LANCZOS),
                ((slot % COLS) * CELL, (slot // COLS) * CELL))


def placard(image, slot, lines):
    tile = Image.new("RGB", (ART, ART), (26, 25, 20))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle((25, 41, 487, 471), radius=28, width=7, outline=(109, 105, 88))
    title(draw, (256, 169), lines[0], 32 if len(lines[0]) > 21 else 46, (202, 196, 171))
    title(draw, (256, 343), lines[1], 38, (171, 162, 137))
    paste(image, slot, tile)


if __name__ == "__main__":
    from PIL import Image, ImageDraw, ImageFont

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    args = parser.parse_args()
    atlas = Image.new("RGB", (SIZE, SIZE))
    for slot, (key, spec) in enumerate(DIALS.items()):
        dial(atlas, slot, key, spec)
    for key, lines in PLACARDS.items():
        placard(atlas, SLOTS[key], lines)
    atlas.save(args.output)
