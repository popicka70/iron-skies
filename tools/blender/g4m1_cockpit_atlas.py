#!/usr/bin/env python3
"""2048x2048 7x7 Imperial Japanese Navy G4M1 Model 11 cockpit dial & placard atlas generator.

Synced 1:1 with `FighterCockpit.cs` `Fit.IjnTwin`: knots ASI (0-350 kt), metric altimeter,
+-15 m/s variometer, Type 1 gyro heading, twin MK4A Kasei 11 RPM/mmHg/CHT/oil matrix,
4,900 L integral wing-tank fuel gauge, hydraulic pressure, OAT, 24V bus, oxygen, Type 96
radio dial, 3-axis trim, and Japanese/English cockpit placards.

100% original procedural artwork (Protected — ADR-0015, `LICENSE-ASSETS.md`).
"""

from __future__ import annotations

import math
from pathlib import Path

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
ART_PX = 512

G4M1_CLIMB_MARKS = (15, 10, 5, 2.5, 0, 2.5, 5, 10, 15)
G4M1_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

G4M1_DIALS: dict[str, tuple] = {
    "Airspeed": (
        "SPEED", "KNOTS",
        (0, 50, 100, 150, 200, 250, 300, 350),
        (-144, -102.9, -61.7, -20.6, 20.6, 61.7, 102.9, 144),
        5,
    ),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("CLIMB", "m/s", G4M1_CLIMB_MARKS, G4M1_CLIMB_ANGLES, 2),
    "Altitude": ("ALTITUDE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Direction": ("GYRO", "HDG", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "TurnBank": ("TURN", "TYPE 1", ("L", "", "0", "", "R"), (-52, -26, 0, 26, 52), 2),
    "Clock": ("TYPE 100", "CLOCK", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "RpmLeft": ("TACH L", "RPM x100", (0, 5, 10, 15, 20, 25, 30), (-135, -90, -45, 0, 45, 90, 135), 5),
    "RpmRight": ("TACH R", "RPM x100", (0, 5, 10, 15, 20, 25, 30), (-135, -90, -45, 0, 45, 90, 135), 5),
    "BoostLeft": ("BOOST L", "mmHg x10", (-40, -20, 0, "+10", "+20", "+30", "+40"), (-135.0, -67.5, 0.0, 33.75, 67.5, 101.25, 135.0), 2),
    "BoostRight": ("BOOST R", "mmHg x10", (-40, -20, 0, "+10", "+20", "+30", "+40"), (-135.0, -67.5, 0.0, 33.75, 67.5, 101.25, 135.0), 2),
    "CoolantLeft": ("CHT L", "deg C", (0, 50, 100, 150, 200, 250, 300), (-135, -90, -45, 0, 45, 90, 135), 5),
    "CoolantRight": ("CHT R", "deg C", (0, 50, 100, 150, 200, 250, 300), (-135, -90, -45, 0, 45, 90, 135), 5),
    "OilTempLeft": ("OIL L", "deg C", (0, 20, 40, 60, 80, 100, 120), (-135, -90, -45, 0, 45, 90, 135), 2),
    "OilTempRight": ("OIL R", "deg C", (0, 20, 40, 60, 80, 100, 120), (-135, -90, -45, 0, 45, 90, 135), 2),
    "Fuel": ("WING FUEL", "L x1000", (0, 1, 2, 3, 4, 4.9), (-135, -80, -25, 30, 85, 135), 4),
    "HydroPressure": ("HYD", "kg/cm2", (0, 20, 40, 60, 80), (-135, -67.5, 0, 67.5, 135), 2),
    "Oat": ("OAT", "deg C", (-40, -20, 0, 20, 40), (-135, -67.5, 0, 67.5, 135), 4),
    "VoltsAmps": ("24V BUS", "VOLTS", (0, 10, 20, 24, 30), (-135, -45, 45, 81, 135), 2),
    "Oxygen": ("OXYGEN", "kg/cm2", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "RadioDial": ("TYPE 96", "kHz", (300, 500, 1500, 3000, 6000), (-135, -67.5, 0, 67.5, 135), 4),
    "PitchTrim": ("ELEV TRIM", "D / N / U", ("D", "", "0", "", "U"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AIL TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUD TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
}

G4M1_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(60, 105, (64, 158, 74)), (105, 125, (214, 168, 48)), (125, 144, (206, 46, 36))],
    "RpmLeft": [(35, 81, (64, 158, 74)), (81, 108, (214, 168, 48)), (108, 135, (206, 46, 36))],
    "RpmRight": [(35, 81, (64, 158, 74)), (81, 108, (214, 168, 48)), (108, 135, (206, 46, 36))],
    "BoostLeft": [(-25, 48, (64, 158, 74)), (48, 75, (214, 168, 48)), (75, 135, (206, 46, 36))],
    "BoostRight": [(-25, 48, (64, 158, 74)), (48, 75, (214, 168, 48)), (75, 135, (206, 46, 36))],
    "CoolantLeft": [(0, 65, (64, 158, 74)), (65, 92, (214, 168, 48)), (92, 135, (206, 46, 36))],
    "CoolantRight": [(0, 65, (64, 158, 74)), (65, 92, (214, 168, 48)), (92, 135, (206, 46, 36))],
    "OilTempLeft": [(-22, 56, (64, 158, 74)), (56, 80, (214, 168, 48)), (80, 135, (206, 46, 36))],
    "OilTempRight": [(-22, 56, (64, 158, 74)), (56, 80, (214, 168, 48)), (80, 135, (206, 46, 36))],
    "Fuel": [(-135, -98, (206, 46, 36))],
    "Oxygen": [(-135, -80, (206, 46, 36)), (-45, 135, (56, 138, 188))],
}

IJN_CODES: dict[str, str] = {
    "Airspeed": "TYPE 1", "Altitude": "TYPE 97", "Climb": "TYPE 99",
    "RpmLeft": "KASEI 11", "RpmRight": "KASEI 11", "BoostLeft": "mmHg", "BoostRight": "mmHg",
    "CoolantLeft": "CHT", "CoolantRight": "CHT", "OilTempLeft": "OIL", "OilTempRight": "OIL",
    "Fuel": "4900 L", "HydroPressure": "GEAR/FLAP", "Oxygen": "O2", "RadioDial": "MK 3",
}

G4M1_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Type": ("G4M1 MODEL 11 · 2x KASEI 11", "Vne 280 kt · MAX 2450 RPM · TORP 150 kt", 4.4, "dark"),
    "PowerQuad": ("L/R THROTTLE · PROP · MIXTURE", "KASEI 11 · FEATHER · SUPERCHARGER", 4.4, "dark"),
    "TrimPlq": ("ELEVATOR / RUDDER TRIM", "NOSE DOWN · NEUTRAL · NOSE UP", 3.8, "dark"),
    "GearFlap": ("GEAR / FLAP HYDRAULIC", "GEAR MAX 145 kt · FLAP 45 DEG", 4.0, "dark"),
    "BombTorp": ("BOMB BAY / TYPE 91 TORPEDO", "DOORS OPEN · ARM · SINGLE / SALVO", 4.0, "red"),
    "Magneto": ("KASEI 11 MAGNETO / STARTER", "PORT 1+2 · STBD 1+2 · FEATHER", 4.2, "dark"),
    "RadioPlq": ("TYPE 96 MK 3 RADIO", "PILOT · BOMBARDIER · TAIL 20MM", 4.2, "dark"),
    "FuelValve": ("INTEGRAL WING TANKS · 4900 L", "NO ARMOR · CROSSFEED · JETTISON", 4.0, "red"),
    "OxygenPlq": ("OXYGEN SUPPLY", "OPEN · NORMAL · HIGH ALT", 3.8, "blue"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(G4M1_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(G4M1_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS

NOTO_FONT = Path(__file__).resolve().parents[2] / "game/assets/fonts/NotoSans-Regular.ttf"


def _load_pil_font(size: int):
    from PIL import ImageFont
    if NOTO_FONT.exists():
        return ImageFont.truetype(str(NOTO_FONT), size)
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
            shade = (1.0 - 0.45 * min(1.0, (r - 0.74) / 0.26) ** 2) if r > 0.74 else (1.0 + 0.05 * (1.0 - r / 0.74))
            r0, g0, b0 = px[x, y]
            px[x, y] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_g4m1_atlas(path: str) -> None:
    """Paint crisp 2048x2048 7x7 IJN G4M1 Model 11 twin-engine dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import placard_band

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (18, 21, 20))
    fonts = {s: _load_pil_font(s) for s in (16, 18, 20, 22, 24, 26, 28, 30, 34)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for name, spec in G4M1_DIALS.items():
        title, unit, marks, angles, minor = spec
        tile = Image.new("RGB", (ART_PX, ART_PX), (20, 22, 22))
        dr = ImageDraw.Draw(tile)
        dr.ellipse((14, 14, ART_PX - 14, ART_PX - 14), fill=(22, 24, 24), outline=(58, 62, 60), width=4)

        for a0, a1, col in G4M1_ARCS.get(name, []):
            pts = [dial_pt(a0 + (a1 - a0) * k / 24.0, 212) for k in range(25)]
            dr.line(pts, fill=col, width=10, joint="curve")

        if marks and angles:
            for i in range(len(angles)):
                a = angles[i]
                dr.line([dial_pt(a, 182), dial_pt(a, 224)], fill=(236, 232, 212), width=6)
                lbl = str(marks[i])
                lx, ly = dial_pt(a, 144)
                fnt = fonts[28 if len(lbl) <= 2 else (24 if len(lbl) == 3 else 20)]
                bb = dr.textbbox((0, 0), lbl, font=fnt)
                dr.text((lx - 0.5 * (bb[2] - bb[0]), ly - 0.5 * (bb[3] - bb[1])), lbl, fill=(236, 232, 212), font=fnt)
                if i + 1 < len(angles) and minor > 1:
                    for m in range(1, minor):
                        am = a + (angles[i + 1] - a) * m / minor
                        dr.line([dial_pt(am, 198), dial_pt(am, 222)], fill=(198, 194, 178), width=3)

        if name == "Horizon":
            dr.rectangle((0, 0, ART_PX, int(c)), fill=(58, 102, 142))
            dr.rectangle((0, int(c), ART_PX, ART_PX), fill=(52, 40, 30))
            dr.line([(36, c), (ART_PX - 36, c)], fill=(238, 234, 214), width=5)
            for dy in (-64, -32, 32, 64):
                dr.line([(c - 44, c + dy), (c + 44, c + dy)], fill=(212, 208, 188), width=3)

        if title:
            bb = dr.textbbox((0, 0), title, font=fonts[24])
            dr.text((c - 0.5 * (bb[2] - bb[0]), c - 78), title, fill=(224, 220, 200), font=fonts[24])
        if unit:
            bb = dr.textbbox((0, 0), unit, font=fonts[20])
            dr.text((c - 0.5 * (bb[2] - bb[0]), c + 46), unit, fill=(184, 180, 162), font=fonts[20])
        code = IJN_CODES.get(name, "")
        if code:
            bb = dr.textbbox((0, 0), code, font=fonts[16])
            dr.text((c - 0.5 * (bb[2] - bb[0]), c + 82), code, fill=(144, 146, 134), font=fonts[16])

        dr.ellipse((c - 16, c - 16, c + 16, c + 16), fill=(36, 38, 38), outline=(88, 92, 86), width=3)
        _draw_radial_bezel_shadow(tile, c)
        paste_tile(ATLAS_SLOTS[name], tile)

    for key, (line1, line2, aspect, style) in G4M1_PLACARDS.items():
        bg = (24, 26, 24) if style == "dark" else ((122, 26, 24) if style == "red" else (28, 62, 108))
        tile = Image.new("RGB", (ART_PX, ART_PX), bg)
        dr = ImageDraw.Draw(tile)
        _, v0, _, v1 = placard_band(aspect)
        y0, y1 = int(round(v0 * ART_PX)), int(round(v1 * ART_PX))
        dr.rectangle((10, y0 + 6, ART_PX - 10, y1 - 6), fill=bg, outline=(194, 190, 174), width=4)
        bh = y1 - y0
        f1 = fonts[26 if bh >= 110 else 20]
        f2 = fonts[18 if bh >= 110 else 16]
        bb1 = dr.textbbox((0, 0), line1, font=f1)
        bb2 = dr.textbbox((0, 0), line2, font=f2)
        dr.text((c - 0.5 * (bb1[2] - bb1[0]), y0 + bh * 0.22 - 0.5 * (bb1[3] - bb1[1])), line1, fill=(238, 234, 218), font=f1)
        dr.text((c - 0.5 * (bb2[2] - bb2[0]), y0 + bh * 0.68 - 0.5 * (bb2[3] - bb2[1])), line2, fill=(196, 194, 180), font=f2)
        paste_tile(ATLAS_SLOTS[key], tile)

    atlas.save(path)
