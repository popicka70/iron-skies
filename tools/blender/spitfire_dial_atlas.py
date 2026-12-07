"""Original LF IX dial artwork; run with Python + Pillow before Blender.

Produces a 2048x2048 5x5 atlas of 400x400 instrument faces and Air Ministry
placards calibrated to Spitfire LF Mk IX (AP 1565J) and SpitfireCockpit.cs.
"""

import argparse
import math
import random

# Labels clockwise from the start mark. Angles are measured clockwise from 12.
# Keep the live deflections in SpitfireCockpit.cs calibrated to these marks.
DIALS = {
    "Airspeed": ("AIR SPEED", "M.P.H.", (40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480),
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
    "Fuel": ("FUEL", "IMP GAL", (0, 10, 20, 30, 40), (-135, -67.5, 0, 67.5, 135), 2),
    "OilPressure": ("OIL PRESS", "LB / SQ IN", (0, 25, 50, 75, 100), (-135, -67.5, 0, 67.5, 135), 5),
    "FuelPressure": ("FUEL PRESS", "LB / SQ IN", (0, 2, 4, 6, 8, 10), tuple(range(-135, 136, 54)), 2),
    "Brakes": ("BRAKES", "AIR PRESS", (0, 40, 80, 120, 160), (-135, -67.5, 0, 67.5, 135), 2),
    "Compass": ("", "", ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"),
                tuple(range(0, 360, 30)), 3),
    "Oxygen": ("OXYGEN", "", (), (), 1),
}

# Authentic AP 1565J Spitfire LF Mk IX (Merlin 66) operational redline/caution arcs:
# (start_angle_cw_from_12, end_angle_cw_from_12, rgb_colour)
DIAL_ARCS = {
    "Airspeed": [(134, 152, (176, 42, 34))],          # Vne ~450 mph IAS redline
    "Rpm": [(96, 135, (176, 42, 34))],                # >3000 RPM overspeed
    "Boost": [(102, 135, (176, 42, 34))],             # >+18 lb/sq in combat boost limit
    "Coolant": [(72, 108, (186, 140, 46)), (108, 135, (176, 42, 34))],  # 115-135 C limit
    "OilTemp": [(68, 95, (186, 140, 46)), (95, 135, (176, 42, 34))],    # 90-105 C limit
    "Fuel": [(-135, -95, (176, 42, 34))],             # Low fuel warning zone
}

# Luminous radium-painted flight dials (six-pack + compass) get warmer cream-radium ink
LUMINOUS_DIALS = {"Airspeed", "Horizon", "Climb", "Altitude", "Direction", "Turn", "Compass", "Rpm"}

# Authentic RAF Air Ministry dial reference codes (micro-print at bottom of face)
AM_CODES = {
    "Airspeed": "A.M. 6A/1265",
    "Climb": "A.M. 6A/942",
    "Altitude": "A.M. 6A/1537",
    "Turn": "A.M. 6A/675",
    "Rpm": "A.M. 6A/1148",
    "Boost": "A.M. 6A/1297",
    "Coolant": "A.M. 6A/813",
    "OilTemp": "A.M. 6A/786",
    "Fuel": "A.M. 6A/1402",
    "OilPressure": "A.M. 6A/635",
    "FuelPressure": "A.M. 6A/712",
    "Brakes": "A.M. 6A/901",
    "Oxygen": "A.M. 6D/101",
}

SIZE = 2048
CELL = 340
COLS = 6
ART = 512
SLOTS = {key: i for i, key in enumerate(DIALS)}
PLACARDS = {
    "Ignition": ("IGNITION", "L                 R"),
    "Gear": ("UNDERCARRIAGE", "UP     /     DOWN"),
    "Flaps": ("FLAPS", "UP   /   DOWN"),
    "FuelLamp": ("FUEL PRESSURE", "WARNING"),
    "Cooling": ("RADIATOR", "AUTO   /   OPEN"),
    "Starting": ("STARTER            BOOSTER", "PUSH"),
    "Sight": ("REFLECTOR SIGHT", "MK. II"),
    "Trim": ("TAIL TRIM", "NOSE UP"),
    "Quadrant": ("THROTTLE", "CLOSED   /   OPEN"),
    "ThrottleStencil": ("THROTTLE", "OPEN  <---  SHUT"),
    "PropPitch": ("AIRSCREW CONT.", "INC. RPM  /  DEC."),
    "ElevTrim": ("ELEVATOR TRIM", "NOSE DOWN  /  UP"),
    "RudderTrim": ("RUDDER TRIM", "PORT   /   STBD"),
    "GearGate": ("UNDERCARRIAGE", "UP    •    DOWN"),
    "OxygenValve": ("OXYGEN SUPPLY", "MAIN VALVE   ON"),
    "RadioTR": ("V.H.F.  TR.1143", "A    B    C    D"),
    "Jettison": ("HOOD JETTISON", "PULL RED BALL"),
    "FootRest": ("FOOT REST", "KEEP CLEAR"),
}
SLOTS.update({key: i for i, key in enumerate(PLACARDS, len(SLOTS))})


def title(draw, point, text, size, color):
    draw.text(point, str(text), font=ImageFont.load_default(size=size), fill=color, anchor="mm")


def _pil_arc_bounds(c, r):
    return (c - r, c - r, c + r, c + r)


def _draw_radial_shadow(tile, c):
    """Apply subtle recessed-bezel contact shadow and aged dial edge patina."""
    px = tile.load()
    inv_c = 1.0 / c
    for y in range(ART):
        dy = (y - c) * inv_c
        dy2 = dy * dy
        for x in range(ART):
            dx = (x - c) * inv_c
            r = math.sqrt(dx * dx + dy2)
            # Subtle warm centre lift, realistic recessed bezel shadow near rim (r > 0.78)
            if r > 0.74:
                t = min(1.0, (r - 0.74) / 0.26)
                shade = 1.0 - 0.52 * (t * t)
            else:
                shade = 1.0 + 0.04 * (1.0 - r / 0.74)
            # Slight directional top-left bezel shadow (overhead cockpit light)
            bezel_dir = max(0.0, (-dx * 0.35 - dy * 0.85))
            if r > 0.82:
                t2 = min(1.0, (r - 0.82) / 0.18)
                shade *= 1.0 - 0.22 * t2 * bezel_dir
            r0, g0, b0 = px[x, y]
            px[x, y] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def dial(image, i, name, spec):
    c = ART / 2
    rng = random.Random(i * 97 + 13)
    # Fine multi-scale matte black enamel dial face (not flat digital RGB)
    coarse = Image.new("L", (48, 48))
    coarse.putdata([rng.randrange(17, 25) for _ in range(48 * 48)])
    fine = Image.new("L", (160, 160))
    fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
    base_l = coarse.resize((ART, ART), Image.Resampling.BICUBIC)
    fine_l = fine.resize((ART, ART), Image.Resampling.BILINEAR)
    tile = Image.new("RGB", (ART, ART))
    bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
    for yy in range(ART):
        for xx in range(ART):
            v = bpx[xx, yy] + fpx[xx, yy] - 2
            # Slight warm charcoal-green cast typical of 1940s matte stove-enamel dials
            tpx[xx, yy] = (max(8, v), max(9, v + 1), max(8, v - 1))

    draw = ImageDraw.Draw(tile)
    if name in LUMINOUS_DIALS:
        # Aged radium-sulphide cream with a faint greenish warmth
        ink = (226, 221, 188)
        muted = (158, 156, 132)
    else:
        ink = (214, 208, 186)
        muted = (144, 142, 124)

    label, unit, labels, angles, divisions = spec

    def point(angle, r):
        a = math.radians(angle)
        return c + r * math.sin(a), c - r * math.cos(a)

    # Subtle outer concentric scale track ring
    draw.ellipse(_pil_arc_bounds(c, 224), outline=(44, 46, 42), width=2)

    # Operational redline / caution arcs (AP 1565J)
    for a0, a1, col in DIAL_ARCS.get(name, ()):
        # PIL arc angles are clockwise from 3 o'clock = (cw_from_12 - 90)
        draw.arc(_pil_arc_bounds(c, 226), a0 - 90, a1 - 90, fill=col, width=7)

    for j, (number, angle) in enumerate(zip(labels, angles)):
        # Major ticks with crisp inner end
        draw.line((point(angle, 224), point(angle, 194)), fill=ink, width=6)
        title(draw, point(angle, 162), number, 36 if len(labels) <= 10 else 29, ink)
        if j + 1 < len(angles) or name in {"Altitude", "Compass"}:
            end = angles[j + 1] if j + 1 < len(angles) else 360
            for k in range(1, divisions):
                sub = angle + (end - angle) * k / divisions
                is_half = (divisions % 2 == 0 and k == divisions // 2)
                r_in = 201 if is_half else 208
                w = 4 if is_half else 3
                draw.line((point(sub, 223), point(sub, r_in)), fill=ink if is_half else muted, width=w)

    # Subtle face-plate retaining screws near hub (authentic Smiths / Kelvin dials)
    if name not in {"Horizon", "Direction", "Compass"}:
        for sx, sy in ((c - 26, c + 44), (c + 26, c + 44)):
            draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(36, 38, 35), outline=(62, 64, 58), width=1)
            draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(14, 15, 14), width=2)

    title(draw, (c, 184), label, 31, ink)
    title(draw, (c, 318), unit, 24, muted)
    if name in AM_CODES:
        title(draw, (c, 382), AM_CODES[name], 16, (94, 94, 82))
    if name in {"Brakes", "OilPressure", "FuelPressure", "Oxygen"}:
        title(draw, (c, 350), "INOP", 23, (176, 118, 72))

    if name == "Horizon":
        draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=5)
        for angle in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
            w = 6 if angle in (-30, 0, 30) else 4
            r_in = 186 if angle == 0 else 192
            draw.line((point(angle, 214), point(angle, r_in)), fill=ink, width=w)
        # Subtle caged/bank index triangle at 12 o'clock
        draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

    if name == "Turn":
        # Slip-ball curved glass inclinometer tube with brass end-caps
        draw.arc((90, 174, 422, 376), 38, 142, fill=(52, 54, 48), width=18)
        draw.arc((90, 174, 422, 376), 39, 141, fill=muted, width=7)
        for xx in (215, 297):
            draw.line((xx, 336, xx, 379), fill=ink, width=6)
        # Rate-of-turn upper index marks (-45, -22.5, 0, +22.5, +45)
        for angle in (-45, -22.5, 0, 22.5, 45):
            r_in = 192 if angle in (-45, 0, 45) else 204
            draw.line((point(angle, 222), point(angle, r_in)), fill=ink, width=5)

    if name == "Direction":
        draw.rounded_rectangle((94, 148, 418, 334), radius=18, fill=(28, 31, 28), outline=muted, width=5)
        draw.rounded_rectangle((104, 158, 408, 324), radius=12, outline=(56, 58, 52), width=2)
        draw.line((c, 164, c, 196), fill=ink, width=6)

    if name == "Compass":
        # P8 compass floating ring with subtle concentric grid & N-S-E-W luminous highlights
        draw.ellipse(_pil_arc_bounds(c, 128), outline=(54, 56, 50), width=2)
        for angle in (0, 90, 180, 270):
            draw.line((point(angle, 128), point(angle, 54)), fill=(86, 88, 76), width=3)
        # North pointer luminous bar
        draw.line((point(0, 134), point(0, 44)), fill=(224, 214, 168), width=6)

    if name == "Oxygen":
        draw.arc((46, 42, 466, 462), 205, 335, fill=muted, width=6)
        for angle in range(-65, 66, 13):
            draw.line((point(angle, 212), point(angle, 188)), fill=ink, width=5)
        title(draw, (c, 242), "SUPPLY", 25, muted)
        # Blinker window representation (RAF Mk VIII economiser)
        draw.rounded_rectangle((c - 42, 266, c + 42, 300), radius=8, fill=(28, 30, 27), outline=muted, width=3)

    _draw_radial_shadow(tile, c)
    paste(image, i, tile)


def paste(image, slot, tile):
    image.paste(tile.resize((CELL, CELL), Image.Resampling.LANCZOS),
                ((slot % COLS) * CELL, (slot // COLS) * CELL))


def placard(image, slot, lines):
    rng = random.Random(slot * 31 + 7)
    # Brushed black anodised / etched brass Air Ministry data plate
    tile = Image.new("RGB", (ART, ART), (22, 21, 18))
    px = tile.load()
    for y in range(ART):
        streak = rng.randint(-2, 3)
        for x in range(ART):
            n = rng.randint(-1, 1) + streak
            px[x, y] = (max(10, 22 + n), max(10, 21 + n), max(9, 18 + n))
    draw = ImageDraw.Draw(tile)
    # Outer etched brass double border
    draw.rounded_rectangle((18, 32, 494, 480), radius=24, width=6, outline=(126, 118, 94))
    draw.rounded_rectangle((30, 44, 482, 468), radius=18, width=2, outline=(74, 70, 56))
    # Corner mounting rivet heads
    for rx, ry in ((46, 62), (466, 62), (46, 450), (466, 450)):
        draw.ellipse((rx - 10, ry - 10, rx + 10, ry + 10), fill=(112, 108, 96), outline=(42, 40, 34), width=2)
    title(draw, (256, 172), lines[0], 31 if len(lines[0]) > 21 else 45, (214, 206, 178))
    # Thin horizontal divider rule
    draw.line((74, 256, 438, 256), fill=(86, 82, 68), width=3)
    title(draw, (256, 342), lines[1], 37, (182, 173, 145))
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
