"""Original LF IX dial and placard artwork; run with Python + Pillow before Blender.

Produces a 2048x2048 6x6 atlas (36 tiles @ 340x340 px) of instrument faces,
vertical edgewise oil pressure strip, UP/DOWN chassis indicator, elevator trim
indicator, and Air Ministry placards calibrated to Spitfire LF Mk IX (AP 1565J)
and SpitfireCockpit.cs. Protected (ADR-0015).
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
    "Coolant": ("RADIATOR", "°C", (0, 30, 60, 90, 120, 150), tuple(range(-135, 136, 54)), 3),
    "OilTemp": ("OIL TEMP", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "Fuel": ("MAIN TANKS", "IMP GAL", (0, 10, 20, 30, 40), (-135, -67.5, 0, 67.5, 135), 2),
    "OilPressure": ("OIL", "PSI", (), (), 1),
    "FuelPressure": ("FUEL PRESS", "LB / SQ IN", (0, 2, 4, 6, 8, 10), tuple(range(-135, 136, 54)), 2),
    "Brakes": ("BRAKES", "AIR PRESS", (0, 40, 80, 120, 160), (-135, -67.5, 0, 67.5, 135), 2),
    "Compass": ("", "", ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"),
                tuple(range(0, 360, 30)), 3),
    "Oxygen": ("OXYGEN", "", (), (), 1),
    "ElevTrimGauge": ("NOSE UP", "NOSE DOWN", (), (), 1),
    "ChassisIndicator": ("UP", "DOWN", (), (), 1),
}

# Authentic AP 1565J Spitfire LF Mk IX (Merlin 66) operational redline/caution arcs:
# (start_angle_cw_from_12, end_angle_cw_from_12, rgb_colour)
DIAL_ARCS = {
    "Airspeed": [(134, 152, (192, 48, 38))],          # Vne ~450 mph IAS redline
    "Rpm": [(96, 135, (192, 48, 38))],                # >3000 RPM overspeed
    "Boost": [(102, 135, (192, 48, 38))],             # >+18 lb/sq in combat boost limit
    "Coolant": [(72, 108, (204, 156, 54)), (108, 135, (192, 48, 38))],  # 115-135 C limit
    "OilTemp": [(68, 95, (204, 156, 54)), (95, 135, (192, 48, 38))],    # 90-105 C limit
    "Fuel": [(-135, -95, (192, 48, 38))],             # Low fuel warning zone
}

# Luminous radium-painted flight dials (six-pack + compass + RPM) get warmer cream-radium ink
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
    "Brakes": "A.M. 6A/901",
    "Oxygen": "A.M. 6D/101",
}

SIZE = 2048
CELL = 340
COLS = 6
ART = 512
SLOTS = {key: i for i, key in enumerate(DIALS)}
# 18 placards + 18 dials = 36 exact slots in the 6x6 2048x2048 atlas.
PLACARDS = {
    "Ignition": ("MAGNETO  No.1 / No.2", "ON       /       OFF"),
    "Gear": ("UNDERCARRIAGE", "UP     /     DOWN"),
    "Flaps": ("WARNING: FLAPS", "MAX 160 M.P.H. IAS"),
    "FuelLamp": ("FUEL PRESSURE", "WARNING"),
    "Cooling": ("SUPERCHARGER", "AUTO    /    TEST"),
    "Starting": ("BOOSTER COIL     STARTER", "LIFT COVER & PUSH"),
    "Sight": ("STORES REF 8B/2361", "REFLECTOR SIGHT MK II*"),
    "Trim": ("TAIL TRIM", "NOSE DOWN  /  UP"),
    "ThrottleStencil": ("THROTTLE", "OPEN   <---   SHUT"),
    "PropPitch": ("AIRSCREW CONT.", "INC. RPM  /  DEC."),
    "ElevTrim": ("ELEVATOR TRIM", "NOSE DOWN  /  UP"),
    "RudderTrim": ("RUDDER BIAS", "PORT   /   STBD"),
    "GearGate": ("<- UP  CHASSIS  DOWN ->", "LOWER GATE ON GROUND"),
    "OxygenValve": ("OXYGEN SUPPLY", "MAIN VALVE   ON"),
    "RadioTR": ("V.H.F.  TR.1143", "A    B    C    D"),
    "Jettison": ("HOOD JETTISON", "PULL RED BALL"),
    "FuelCock": ("MAIN FUEL COCK", "ON       /       OFF"),
    "FootRest": ("FOOT REST", "KEEP CLEAR"),
}
SLOTS.update({key: i for i, key in enumerate(PLACARDS, len(SLOTS))})
assert len(SLOTS) <= COLS * COLS, f"Atlas overflow: {len(SLOTS)} > {COLS * COLS}"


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
            if r > 0.76:
                t = min(1.0, (r - 0.76) / 0.24)
                shade = 1.0 - 0.44 * (t * t)
            else:
                shade = 1.0 + 0.05 * (1.0 - r / 0.76)
            # Directional top-left bezel shadow (overhead cockpit daylight)
            bezel_dir = max(0.0, (-dx * 0.35 - dy * 0.85))
            if r > 0.82:
                t2 = min(1.0, (r - 0.82) / 0.18)
                shade *= 1.0 - 0.20 * t2 * bezel_dir
            r0, g0, b0 = px[x, y]
            px[x, y] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def _draw_oil_pressure_strip(image, slot):
    """Iconic AP 1565J #20 vertical edgewise Oil Pressure strip gauge (OIL PSI 0-120)."""
    tile = Image.new("RGB", (ART, ART), (28, 30, 28))
    draw = ImageDraw.Draw(tile)
    # Recessed yellow-cream backlit scale strip in the centre (authentic Smiths edgewise gauge)
    draw.rounded_rectangle((36, 22, 476, 490), radius=16, fill=(38, 40, 36), outline=(140, 144, 134), width=6)
    draw.rounded_rectangle((84, 86, 428, 420), radius=10, fill=(214, 206, 150), outline=(64, 62, 50), width=5)
    # Scale ticks 0 .. 120 PSI (bottom to top)
    for idx, val in enumerate((0, 20, 40, 60, 80, 100, 120)):
        yy = 398 - idx * 48
        draw.line((110, yy, 212, yy), fill=(26, 26, 22), width=6)
        title(draw, (316, yy), str(val), 38, (26, 26, 22))
        if idx < 6:
            draw.line((136, yy - 24, 198, yy - 24), fill=(72, 70, 56), width=3)
    # Red low-pressure zone (0-40 PSI) along left rail
    draw.rectangle((92, 302, 114, 412), fill=(184, 46, 36))
    # Horizontal pointer bar resting at ~75 PSI (operational cruise oil pressure)
    py = 398 - int(75 / 120 * 288)
    draw.polygon([(92, py - 10), (220, py), (92, py + 10)], fill=(20, 22, 20))
    title(draw, (256, 54), "OIL", 40, (232, 228, 200))
    title(draw, (256, 456), "P.S.I.", 38, (232, 228, 200))
    paste(image, slot, tile)


def _draw_chassis_indicator(image, slot):
    """Iconic AP 1565J #2 vertical black Undercarriage Indicator (UP red / DOWN green / CHASSIS)."""
    tile = Image.new("RGB", (ART, ART), (30, 32, 30))
    draw = ImageDraw.Draw(tile)
    # Outer housing bevel frame
    draw.rounded_rectangle((18, 18, 494, 494), radius=18, fill=(32, 34, 32), outline=(108, 112, 104), width=5)
    # Upper recessed window: RED "UP"
    draw.rounded_rectangle((62, 46, 450, 200), radius=12, fill=(58, 22, 20), outline=(92, 94, 88), width=5)
    draw.rounded_rectangle((78, 60, 434, 186), radius=8, fill=(84, 26, 22), outline=(42, 16, 14), width=3)
    title(draw, (256, 123), "UP", 78, (230, 92, 76))
    # Middle mechanical shutter divider bar
    draw.rectangle((48, 214, 464, 248), fill=(68, 72, 66), outline=(24, 26, 24), width=3)
    draw.ellipse((238, 218, 274, 244), fill=(132, 136, 128), outline=(36, 38, 34), width=2)
    # Lower recessed window: GREEN "DOWN"
    draw.rounded_rectangle((62, 262, 450, 416), radius=12, fill=(22, 62, 30), outline=(92, 94, 88), width=5)
    draw.rounded_rectangle((78, 276, 434, 402), radius=8, fill=(30, 88, 40), outline=(14, 38, 20), width=3)
    title(draw, (256, 339), "DOWN", 68, (118, 232, 128))
    # Bottom etched stencil: CHASSIS
    title(draw, (256, 456), "CHASSIS", 42, (224, 220, 196))
    paste(image, slot, tile)


def _draw_elev_trim_gauge(image, slot):
    """AP 1565J #24 Elevator Trim Tab Position Indicator (NOSE UP / NOSE DOWN)."""
    c = ART / 2
    tile = Image.new("RGB", (ART, ART), (28, 30, 28))
    draw = ImageDraw.Draw(tile)
    ink = (232, 228, 198)
    muted = (164, 162, 140)
    draw.ellipse(_pil_arc_bounds(c, 224), outline=(54, 56, 52), width=3)
    # Right-side arc scale (-55 deg to +55 deg from 3 o'clock -> PIL -55..55)
    draw.arc(_pil_arc_bounds(c, 192), -55, 55, fill=ink, width=5)
    for deg in (-50, -25, 0, 25, 50):
        a = math.radians(deg)
        x0, y0 = c + 162 * math.cos(a), c + 162 * math.sin(a)
        x1, y1 = c + 196 * math.cos(a), c + 196 * math.sin(a)
        draw.line((x0, y0, x1, y1), fill=ink, width=6 if deg == 0 else 4)
    title(draw, (c - 10, 134), "NOSE", 36, ink)
    title(draw, (c - 10, 174), "UP", 38, ink)
    title(draw, (c - 10, 338), "NOSE", 36, ink)
    title(draw, (c - 10, 378), "DOWN", 38, ink)
    # Parked horizontal white pointer indicating neutral cruise trim
    draw.polygon([(122, c - 9), (404, c), (122, c + 9)], fill=ink)
    draw.ellipse((128, c - 20, 168, c + 20), fill=(48, 50, 46), outline=muted, width=3)
    _draw_radial_shadow(tile, c)
    paste(image, slot, tile)


def dial(image, i, name, spec):
    if name == "OilPressure":
        _draw_oil_pressure_strip(image, i)
        return
    if name == "ChassisIndicator":
        _draw_chassis_indicator(image, i)
        return
    if name == "ElevTrimGauge":
        _draw_elev_trim_gauge(image, i)
        return

    c = ART / 2
    rng = random.Random(i * 97 + 13)
    # Fine multi-scale matte charcoal stove-enamel dial face (readable at dawn & noon, not dead black)
    coarse = Image.new("L", (48, 48))
    coarse.putdata([rng.randrange(24, 33) for _ in range(48 * 48)])
    fine = Image.new("L", (160, 160))
    fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
    base_l = coarse.resize((ART, ART), Image.Resampling.BICUBIC)
    fine_l = fine.resize((ART, ART), Image.Resampling.BILINEAR)
    tile = Image.new("RGB", (ART, ART))
    bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
    for yy in range(ART):
        for xx in range(ART):
            v = bpx[xx, yy] + fpx[xx, yy] - 2
            tpx[xx, yy] = (max(14, v), max(15, v + 1), max(14, v - 1))

    draw = ImageDraw.Draw(tile)
    if name in LUMINOUS_DIALS:
        # Aged radium-sulphide warm cream with faint luminous green-cream tint
        ink = (238, 234, 200)
        muted = (172, 170, 146)
    else:
        ink = (226, 222, 198)
        muted = (158, 156, 138)

    label, unit, labels, angles, divisions = spec

    def point(angle, r):
        a = math.radians(angle)
        return c + r * math.sin(a), c - r * math.cos(a)

    # Outer concentric scale track ring
    draw.ellipse(_pil_arc_bounds(c, 224), outline=(58, 60, 56), width=2)

    # Operational redline / caution arcs (AP 1565J)
    for a0, a1, col in DIAL_ARCS.get(name, ()):
        draw.arc(_pil_arc_bounds(c, 226), a0 - 90, a1 - 90, fill=col, width=8)

    for j, (number, angle) in enumerate(zip(labels, angles)):
        draw.line((point(angle, 224), point(angle, 192)), fill=ink, width=7)
        title(draw, point(angle, 160), number, 37 if len(labels) <= 10 else 30, ink)
        if j + 1 < len(angles) or name in {"Altitude", "Compass"}:
            end = angles[j + 1] if j + 1 < len(angles) else 360
            for k in range(1, divisions):
                sub = angle + (end - angle) * k / divisions
                is_half = (divisions % 2 == 0 and k == divisions // 2)
                r_in = 199 if is_half else 207
                w = 4 if is_half else 3
                draw.line((point(sub, 223), point(sub, r_in)), fill=ink if is_half else muted, width=w)

    # Face-plate retaining screws near hub (authentic Smiths / Kelvin dials)
    if name not in {"Horizon", "Direction", "Compass"}:
        for sx, sy in ((c - 26, c + 44), (c + 26, c + 44)):
            draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(48, 50, 46), outline=(82, 84, 78), width=1)
            draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(18, 19, 18), width=2)

    title(draw, (c, 184), label, 32, ink)
    title(draw, (c, 318), unit, 25, muted)
    if name in AM_CODES:
        title(draw, (c, 382), AM_CODES[name], 16, (108, 108, 96))
    if name in {"Brakes", "FuelPressure", "Oxygen"}:
        title(draw, (c, 350), "INOP", 23, (190, 128, 78))

    if name == "Horizon":
        draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
        for angle in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
            w = 6 if angle in (-30, 0, 30) else 4
            r_in = 184 if angle == 0 else 192
            draw.line((point(angle, 214), point(angle, r_in)), fill=ink, width=w)
        draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

    if name == "Turn":
        # Slip-ball curved glass inclinometer tube with brass end-caps
        draw.arc((90, 174, 422, 376), 38, 142, fill=(64, 66, 60), width=18)
        draw.arc((90, 174, 422, 376), 39, 141, fill=muted, width=7)
        for xx in (215, 297):
            draw.line((xx, 336, xx, 379), fill=ink, width=6)
        for angle in (-45, -22.5, 0, 22.5, 45):
            r_in = 190 if angle in (-45, 0, 45) else 204
            draw.line((point(angle, 222), point(angle, r_in)), fill=ink, width=5)

    if name == "Direction":
        draw.rounded_rectangle((94, 148, 418, 334), radius=18, fill=(36, 39, 36), outline=muted, width=5)
        draw.rounded_rectangle((104, 158, 408, 324), radius=12, outline=(70, 72, 66), width=2)
        draw.line((c, 164, c, 196), fill=ink, width=6)

    if name == "Compass":
        draw.ellipse(_pil_arc_bounds(c, 128), outline=(68, 70, 62), width=2)
        for angle in (0, 90, 180, 270):
            draw.line((point(angle, 128), point(angle, 54)), fill=(104, 106, 92), width=3)
        draw.line((point(0, 134), point(0, 44)), fill=(236, 228, 184), width=6)

    if name == "Oxygen":
        draw.arc((46, 42, 466, 462), 205, 335, fill=muted, width=6)
        for angle in range(-65, 66, 13):
            draw.line((point(angle, 212), point(angle, 188)), fill=ink, width=5)
        title(draw, (c, 242), "SUPPLY", 25, muted)
        draw.rounded_rectangle((c - 42, 266, c + 42, 300), radius=8, fill=(36, 38, 35), outline=muted, width=3)

    _draw_radial_shadow(tile, c)
    paste(image, i, tile)


def paste(image, slot, tile):
    image.paste(tile.resize((CELL, CELL), Image.Resampling.LANCZOS),
                ((slot % COLS) * CELL, (slot // COLS) * CELL))


def placard(image, slot, key, lines):
    rng = random.Random(slot * 31 + 7)
    # Brushed pale aluminium plate for the Supercharger switch sub-panel (AP 1565J #13/#15 & FOF photo)
    is_alloy = (key == "Cooling")
    if is_alloy:
        tile = Image.new("RGB", (ART, ART), (176, 180, 172))
        px = tile.load()
        for y in range(ART):
            streak = rng.randint(-6, 6)
            for x in range(ART):
                n = rng.randint(-2, 2) + streak
                px[x, y] = (max(120, min(220, 176 + n)), max(122, min(222, 180 + n)), max(116, min(216, 172 + n)))
        draw = ImageDraw.Draw(tile)
        draw.rounded_rectangle((14, 24, 498, 488), radius=20, width=6, outline=(72, 76, 70))
        for rx, ry in ((42, 54), (470, 54), (42, 458), (470, 458)):
            draw.ellipse((rx - 10, ry - 10, rx + 10, ry + 10), fill=(124, 128, 120), outline=(44, 46, 42), width=2)
        title(draw, (256, 162), lines[0], 42, (24, 26, 24))
        draw.line((74, 256, 438, 256), fill=(64, 66, 62), width=4)
        title(draw, (256, 348), lines[1], 36, (34, 36, 34))
        paste(image, slot, tile)
        return

    # Brushed charcoal-black anodised / etched brass Air Ministry data plate
    tile = Image.new("RGB", (ART, ART), (32, 31, 28))
    px = tile.load()
    for y in range(ART):
        streak = rng.randint(-2, 3)
        for x in range(ART):
            n = rng.randint(-1, 1) + streak
            px[x, y] = (max(18, 32 + n), max(18, 31 + n), max(16, 28 + n))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle((18, 32, 494, 480), radius=24, width=6, outline=(148, 140, 114))
    draw.rounded_rectangle((30, 44, 482, 468), radius=18, width=2, outline=(92, 88, 72))
    for rx, ry in ((46, 62), (466, 62), (46, 450), (466, 450)):
        draw.ellipse((rx - 10, ry - 10, rx + 10, ry + 10), fill=(134, 130, 118), outline=(48, 46, 40), width=2)
    title(draw, (256, 172), lines[0], 30 if len(lines[0]) > 20 else 44, (232, 226, 198))
    draw.line((74, 256, 438, 256), fill=(104, 100, 84), width=3)
    title(draw, (256, 342), lines[1], 32 if len(lines[1]) > 20 else 37, (204, 196, 168))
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
        placard(atlas, SLOTS[key], key, lines)
    atlas.save(args.output)
