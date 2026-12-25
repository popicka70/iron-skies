"""Original Spitfire Mk IIa (1940, Merlin XII) dial and placard artwork; run with Python + Pillow before Blender.

Produces a 2048x2048 6x6 atlas (36 tiles @ 340x340 px) of instrument faces,
vertical edgewise oil pressure strip, UP/DOWN chassis indicator, elevator trim
indicator, and Air Ministry placards calibrated to Spitfire Mk IIa (AP 1565B,
Merlin XII +12 lb combat boost, Coffman starter, 8x .303 Browning, TR.9D radio)
and SpitfireCockpit.cs. Protected (ADR-0015).
"""

import argparse
import math
import random

import mk2_sight
from cockpit_card_audit import letterbox_square, strip_size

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

# Authentic AP 1565B Spitfire Mk IIa (Merlin XII) operational redline/caution arcs:
# (start_angle_cw_from_12, end_angle_cw_from_12, rgb_colour)
# Boost sweep stays -4..+20 lb (-135..+135 deg, 11.25 deg/lb) to match SpitfireCockpit.cs:
# Merlin XII rated climb +6.25 lb (+25 deg), 5-min combat +12 lb (+45 deg), redline >+12 lb.
DIAL_ARCS = {
    "Airspeed": [(134, 152, (192, 48, 38))],          # Vne ~450 mph IAS redline
    "Rpm": [(96, 135, (192, 48, 38))],                # >3000 RPM Merlin XII overspeed
    "Boost": [(25, 45, (204, 156, 54)), (45, 135, (192, 48, 38))],  # Merlin XII +6.25..+12 lb combat, >+12 lb redline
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
    "SightScales": ("RANGE", "BASE"),  # painted by mk2_sight.py, like "Sight" and "SightPad"
    "Flaps": ("WARNING: FLAPS", "MAX 160 M.P.H. IAS"),
    "FuelLamp": ("FUEL PRESSURE", "WARNING"),
    "Cooling": ("SPITFIRE Mk.IIa · MERLIN XII", "8x .303 BROWNING · 350 RPG"),
    "Starting": ("COFFMAN INDEX     STARTER", "CARTRIDGE BREECH & FIRE"),
    "Sight": ("STORES REF No. 8B/2361", "G.M.2 REFLECTOR GUN SIGHT", "BARR & STROUD LTD.", "BRITISH PATENTS"),
    "SightPad": ("LEATHER", ""),
    "ThrottleStencil": ("THROTTLE", "OPEN   <---   SHUT"),
    "PropPitch": ("AIRSCREW CONT.", "INC. RPM  /  DEC."),
    "ElevTrim": ("ELEVATOR TRIM", "NOSE DOWN  /  UP"),
    "RudderTrim": ("RUDDER BIAS", "PORT   /   STBD"),
    "GearGate": ("<- UP  CHASSIS  DOWN ->", "LOWER GATE ON GROUND"),
    "OxygenValve": ("OXYGEN SUPPLY", "MAIN VALVE   ON"),
    "RadioTR": ("H.F. RADIO  TR.9D", "TRANSMIT  /  RECEIVE"),
    "Jettison": ("HOOD JETTISON", "PULL RED BALL"),
    "FuelCock": ("MAIN FUEL COCK", "ON       /       OFF"),
    "FootRest": ("FOOT REST", "KEEP CLEAR"),
}
SLOTS.update({key: i for i, key in enumerate(PLACARDS, len(SLOTS))})
assert len(SLOTS) <= COLS * COLS, f"Atlas overflow: {len(SLOTS)} > {COLS * COLS}"

# Measured plate aspect (width / height in metres) of every placard the cockpit builder
# mounts. Each is painted at this aspect, centred in its square tile (`letterbox_square`),
# and the builder samples only that band (`placard_band`), so the lettering keeps 1:1
# texels; cockpit_card_audit fails the build if a plate drifts more than 10 % from it.
PLACARD_ASPECTS = {
    "Ignition": 42 / 15, "Flaps": 54 / 17, "FuelLamp": 48 / 16, "Cooling": 46 / 36,
    "Starting": 96 / 14, "ThrottleStencil": 90 / 25, "PropPitch": 90 / 23,
    "ElevTrim": 94 / 26, "RudderTrim": 78 / 24, "GearGate": 84 / 24, "OxygenValve": 82 / 32,
    "RadioTR": 92 / 26, "Jettison": 84 / 24, "FuelCock": 24 / 54, "FootRest": 90 / 34, **mk2_sight.ASPECTS,
}
# Rectangular instrument faces: the edgewise oil-pressure strip (21 x 51 mm) and the
# undercarriage indicator (40 x 62 mm).
FACE_ASPECTS = {"OilPressure": 21 / 51, "ChassisIndicator": 40 / 62}
# Undercarriage indicator lamp windows as (u0, u1, v0, v1) fractions of the indicator face;
# the builder places the live lamp quads at the same fractions of the 40 x 62 mm face.
CHASSIS_LAMP_WINDOWS = {
    "GearLampUp": (78 / 512, 434 / 512, 1 - 186 / 512, 1 - 60 / 512),
    "GearLampDown": (78 / 512, 434 / 512, 1 - 402 / 512, 1 - 276 / 512),
}
STRIP_LONG_PX = 1024  # painted long side; the tile is downsampled to CELL like the dials


def title(draw, point, text, size, color):
    draw.text(point, str(text), font=ImageFont.load_default(size=size), fill=color, anchor="mm")


def _fit(draw, text, size, max_w, min_size=10):
    """Pillow default font at the largest size from ``size`` down whose ``text`` fits ``max_w``."""
    size = int(size)
    while size > min_size:
        font = ImageFont.load_default(size=size)
        if draw.textlength(str(text), font=font) <= max_w:
            return font
        size -= 2
    return ImageFont.load_default(size=min_size)


def fitted(draw, point, text, size, max_w, color):
    draw.text(point, str(text), font=_fit(draw, text, size, max_w), fill=color, anchor="mm")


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


def _face_canvas(name, background):
    """Aspect-true canvas for a rectangular face; X(), Y() map the 512 px design grid onto it."""
    w, h = strip_size(FACE_ASPECTS[name], STRIP_LONG_PX)
    tile = Image.new("RGB", (w, h), background)
    return tile, ImageDraw.Draw(tile), (lambda x: x * w / ART), (lambda y: y * h / ART), w, h


def _draw_oil_pressure_strip(image, slot):
    """Iconic AP 1565J #20 vertical edgewise Oil Pressure strip gauge (OIL PSI 0-120).

    Painted at the 21 x 51 mm face aspect: the 512 px design grid keeps its layout
    fractions, while lettering is set at true proportions and fitted to the width.
    """
    tile, draw, X, Y, w, h = _face_canvas("OilPressure", (28, 30, 28))
    k = h / ART  # pixel scale for strokes and type
    # Recessed yellow-cream backlit scale strip in the centre (authentic Smiths edgewise gauge)
    draw.rounded_rectangle((X(36), Y(22), X(476), Y(490)), radius=int(16 * k), fill=(38, 40, 36),
                           outline=(140, 144, 134), width=int(6 * k))
    draw.rounded_rectangle((X(84), Y(86), X(428), Y(420)), radius=int(10 * k), fill=(214, 206, 150),
                           outline=(64, 62, 50), width=int(5 * k))
    # Scale ticks 0 .. 120 PSI (bottom to top)
    for idx, val in enumerate((0, 20, 40, 60, 80, 100, 120)):
        yy = Y(398 - idx * 48)
        draw.line((X(110), yy, X(212), yy), fill=(26, 26, 22), width=int(6 * k))
        fitted(draw, (X(316), yy), str(val), 38 * k, X(196), (26, 26, 22))
        if idx < 6:
            draw.line((X(136), yy - 24 * k, X(198), yy - 24 * k), fill=(72, 70, 56), width=int(3 * k))
    # Red low-pressure zone (0-40 PSI) along left rail
    draw.rectangle((X(92), Y(302), X(114), Y(412)), fill=(184, 46, 36))
    # Horizontal pointer bar resting at ~75 PSI (operational cruise oil pressure)
    py = Y(398 - int(75 / 120 * 288))
    draw.polygon([(X(92), py - 10 * k), (X(220), py), (X(92), py + 10 * k)], fill=(20, 22, 20))
    fitted(draw, (w / 2, Y(54)), "OIL", 40 * k, X(400), (232, 228, 200))
    fitted(draw, (w / 2, Y(456)), "P.S.I.", 38 * k, X(400), (232, 228, 200))
    paste(image, slot, letterbox_square(tile, (28, 30, 28)))


def _draw_chassis_indicator(image, slot):
    """Iconic AP 1565J #2 vertical black Undercarriage Indicator (UP red / DOWN green / CHASSIS).

    Painted at the 40 x 62 mm face aspect. The UP/DOWN windows sit at the
    `CHASSIS_LAMP_WINDOWS` fractions, where the builder mounts the live lamp quads.
    """
    tile, draw, X, Y, w, h = _face_canvas("ChassisIndicator", (30, 32, 30))
    k = h / ART
    # Outer housing bevel frame
    draw.rounded_rectangle((X(18), Y(18), X(494), Y(494)), radius=int(18 * k), fill=(32, 34, 32),
                           outline=(108, 112, 104), width=int(5 * k))
    windows = {}
    for lamp, (u0, u1, v0, v1) in CHASSIS_LAMP_WINDOWS.items():
        windows[lamp] = (u0 * w, (1 - v1) * h, u1 * w, (1 - v0) * h)  # inner window, pixels
    for lamp, frame_rgb, glass_rgb, edge_rgb, text, ink, size in (
        ("GearLampUp", (58, 22, 20), (84, 26, 22), (42, 16, 14), "UP", (230, 92, 76), 78),
        ("GearLampDown", (22, 62, 30), (30, 88, 40), (14, 38, 20), "DOWN", (118, 232, 128), 68),
    ):
        x0, y0, x1, y1 = windows[lamp]
        pad = 14 * k
        draw.rounded_rectangle((x0 - X(16), y0 - pad, x1 + X(16), y1 + pad), radius=int(12 * k),
                               fill=frame_rgb, outline=(92, 94, 88), width=int(5 * k))
        draw.rounded_rectangle((x0, y0, x1, y1), radius=int(8 * k), fill=glass_rgb, outline=edge_rgb,
                               width=int(3 * k))
        fitted(draw, ((x0 + x1) / 2, (y0 + y1) / 2), text, size * k, (x1 - x0) * .86, ink)
    # Middle mechanical shutter divider bar
    draw.rectangle((X(48), Y(214), X(464), Y(248)), fill=(68, 72, 66), outline=(24, 26, 24), width=int(3 * k))
    draw.ellipse((w / 2 - 18 * k, Y(218), w / 2 + 18 * k, Y(244)), fill=(132, 136, 128),
                 outline=(36, 38, 34), width=int(2 * k))
    # Bottom etched stencil: CHASSIS
    fitted(draw, (w / 2, Y(456)), "CHASSIS", 42 * k, X(420), (224, 220, 196))
    paste(image, slot, letterbox_square(tile, (30, 32, 30)))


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
    # Pivot boss ring on left side of face (live 3D pointer NeedleElevTrim sits in front)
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
    """Air Ministry plate painted at its measured aspect (`PLACARD_ASPECTS`), letterboxed.

    Landscape plates carry the two legend lines either side of a rule; the one portrait
    plate (main fuel cock, 24 x 54 mm) stacks the words. Lettering is fitted to the plate
    width so no plate is squashed or stretched on the panel.
    """
    rng = random.Random(slot * 31 + 7)
    aspect = PLACARD_ASPECTS.get(key, 1.0)
    w, h = strip_size(aspect, STRIP_LONG_PX)
    if key in mk2_sight.ASPECTS:
        paste(image, slot, letterbox_square(mk2_sight.paint(key, w, h, lines), mk2_sight.BLACK))
        return
    short = min(w, h)
    # Brushed pale aluminium plate for the Supercharger switch sub-panel (AP 1565J #13/#15 & FOF photo);
    # every other plate is brushed charcoal-black anodised / etched Air Ministry stock.
    is_alloy = (key == "Cooling")
    base = (176, 180, 172) if is_alloy else (32, 31, 28)
    tile = Image.new("RGB", (w, h), base)
    px = tile.load()
    for y in range(h):
        streak = rng.randint(-6, 6) if is_alloy else rng.randint(-2, 3)
        for x in range(w):
            if is_alloy:
                n = rng.randint(-2, 2) + streak
                px[x, y] = (max(120, min(220, 176 + n)), max(122, min(222, 180 + n)), max(116, min(216, 172 + n)))
            else:
                n = rng.randint(-1, 1) + streak
                px[x, y] = (max(18, 32 + n), max(18, 31 + n), max(16, 28 + n))
    draw = ImageDraw.Draw(tile)
    margin = .045 * short
    rivet_r = .045 * short
    border = (72, 76, 70) if is_alloy else (148, 140, 114)
    draw.rounded_rectangle((margin, margin, w - margin, h - margin), radius=int(.09 * short),
                           width=max(3, int(.026 * short)), outline=border)
    if not is_alloy:
        inner = margin + .03 * short
        draw.rounded_rectangle((inner, inner, w - inner, h - inner), radius=int(.065 * short),
                               width=max(2, int(.008 * short)), outline=(92, 88, 72))
    ro = margin + 2.1 * rivet_r
    for rx, ry in ((ro, ro), (w - ro, ro), (ro, h - ro), (w - ro, h - ro)):
        draw.ellipse((rx - rivet_r, ry - rivet_r, rx + rivet_r, ry + rivet_r),
                     fill=(124, 128, 120) if is_alloy else (134, 130, 118),
                     outline=(44, 46, 42) if is_alloy else (48, 46, 40), width=max(1, int(.008 * short)))
    ink1 = (24, 26, 24) if is_alloy else (232, 226, 198)
    ink2 = (34, 36, 34) if is_alloy else (204, 196, 168)
    rule = (64, 66, 62) if is_alloy else (104, 100, 84)
    if aspect >= 1.0:
        text_w = w - 2 * (ro + 1.6 * rivet_r)
        captions = [t for t in lines[0].split("   ") if t.strip()]
        if len(captions) > 1:
            # Separate captions over side-by-side controls (booster coil / starter buttons).
            col_w = text_w / len(captions)
            for i, caption in enumerate(captions):
                fitted(draw, (w / 2 - text_w / 2 + (i + .5) * col_w, .33 * h), caption.strip(), .30 * h,
                       col_w * .92, ink1)
        else:
            fitted(draw, (w / 2, .33 * h), lines[0], .27 * h, text_w, ink1)
        draw.line((ro + rivet_r, .52 * h, w - ro - rivet_r, .52 * h), fill=rule, width=max(2, int(.012 * h)))
        fitted(draw, (w / 2, .71 * h), lines[1], .22 * h, text_w, ink2)
    else:
        words = lines[0].split()
        marks = [t.strip() for t in lines[1].split("/") if t.strip()]
        text_w = w - 2 * (margin + .05 * w)
        top, bottom = ro + 1.6 * rivet_r, h - ro - 1.6 * rivet_r
        rows = len(words) + len(marks) + 1
        step = (bottom - top) / rows
        for i, word in enumerate(words):
            fitted(draw, (w / 2, top + (i + .5) * step), word, .62 * step, text_w, ink1)
        rule_y = top + (len(words) + .5) * step
        draw.line((margin + .1 * w, rule_y, w - margin - .1 * w, rule_y), fill=rule, width=max(2, int(.012 * w)))
        for i, mark in enumerate(marks):
            fitted(draw, (w / 2, top + (len(words) + 1 + i + .5) * step), mark, .66 * step, text_w, ink2)
    paste(image, slot, letterbox_square(tile, base))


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
