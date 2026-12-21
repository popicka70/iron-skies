"""Paint original fighter cockpit instrument faces with Pillow."""

import argparse
import math
import random

SIZE, CELL, COLS = 2048, 320, 6

# Dial marks are clockwise from twelve o'clock. Match the live sweeps in FighterCockpit.cs.
BF109 = {
    "Airspeed": ("FAHRT", "km/h", (100, 150, 200, 300, 400, 500, 600, 700, 750),
                 (-144, -132, -110, -60, -8, 44, 94, 132, 150)),
    "Horizon": ("", "", (), ()),
    "Turn": ("WENDEZEIGER", "L                 R", (), ()),
    "Altitude": ("HOEHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36))),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288)),
    "Direction": ("", "", (), ()),
    "Climb": ("STEIGT / SINKT", "m/s", (30, 20, 10, 5, 0, 5, 10, 20, 30),
              (-139, -107, -71, -43, 0, 43, 71, 107, 139)),
    "Rpm": ("DREHZAHL", "U/min x100", (5, 10, 15, 20, 25, 30, 35),
            tuple(range(-135, 136, 45))),
    "Boost": ("LADERDRUCK", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"),
              tuple(range(-135, 136, 45))),
    "Coolant": ("KUEHLSTOFF", "°C", (40, 60, 80, 100, 120, 140), tuple(range(-135, 136, 54))),
    "OilTemp": ("SCHMIERSTOFF", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45))),
    "Fuel": ("KRAFTSTOFF", "Liter", (0, 100, 200, 300, 400), (-135, -67.5, 0, 67.5, 135)),
    "OilPressure": ("OELDRUCK", "INOP", (0, 3, 6, 9, 12), (-135, -67.5, 0, 67.5, 135)),
    "FuelPressure": ("KRAFTSTOFFDRUCK", "INOP", (0, 1, 2, 3), (-135, -45, 45, 135)),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30))),
    "Oxygen": ("SAUERSTOFF", "INOP", (0, 50, 100, 150), (-135, -45, 45, 135)),
    "Clock": ("BORDUHR", "INOP", tuple(range(1, 13)), tuple(range(30, 361, 30))),
    "Szkk": ("SZKK", "MG 131  /  INOP"),
    "Gear": ("FAHRWERK", "EIN  /  AUS"),
    "Trim": ("HOEHENFLOSSE", "VERSTELLUNG"),
    "Flap": ("LANDEKLAPPEN", "AUF  /  ZU"),
    "Electrical": ("BORDNETZ", "SELBSTSCHALTER"),
    "Power": ("GASHEBEL", "LEERLAUF  /  VOLL"),
    "Radio": ("FuG 16 Z", "BORDSPRECHFUNK"),
    "Sight": ("Revi 16 B", ""),
    "FuelLine": ("KRAFTSTOFF", "400 L"),
}
FW190 = {
    **{key: BF109[key] for key in ("Airspeed", "Altitude", "AltitudeThousands", "Horizon",
                                 "Direction", "Compass", "Climb", "Boost", "Sight", "Power", "Radio")},
    "Airspeed": ("FAHRT", "km/h", (0, 100, 200, 300, 400, 500, 600, 700),
                 (0, 48, 96, 144, 192, 240, 288, 336)),
    "Rpm": ("DREHZAHL", "U/min x100", (5, 10, 15, 20, 25, 30), (-135, -81, -27, 27, 81, 135)),
    "OilTemp": ("SCHMIERSTOFF", "°C", (0, 20, 40, 60, 80, 100, 120, 130),
                tuple(-135 + 270*v/130 for v in (0, 20, 40, 60, 80, 100, 120, 130))),
    "Fuel": ("VORN / HINTEN", "Liter", (0, 50, 100, 150, 200, 232),
             tuple(-135 + 270*v/232 for v in (0, 50, 100, 150, 200, 232))),
    "Pressure": ("KRAFTST. / OEL", "INOP", (0, 3, 6, 9, 12, 15), (-135, -81, -27, 27, 81, 135)),
    "PropPitch": ("Luftschraube", "INOP", tuple(range(1, 13)), tuple(range(30, 361, 30))),
    "Oxygen": BF109["Oxygen"],
    "Clock": BF109["Clock"],
    "Homing": ("AFN 2", "INOP"),
    "Szkk": ("SZKK 4", "INOP"),
    "Gear": ("FAHRWERK", "EIN  /  AUS"),
    "Flap": ("LANDEKLAPPEN", "EIN / START / LAND"),
    "Trim": ("TRIMMUNG", "KOPF  /  HECK"),
    "Electrical": BF109["Electrical"],
    "Tank": ("KRAFTSTOFF", "VORN"),
}
US_FLIGHT = {
    "Airspeed": ("AIR SPEED", "MPH", (0, 100, 200, 300, 400, 500, 600),
                 (-144, -96, -48, 0, 48, 96, 144)),
    "Altitude": ("ALTITUDE", "100 FEET", tuple(range(10)), tuple(range(0, 360, 36))),
    "AltitudeThousands": ("", "1000 FT", tuple(range(10)), tuple(range(0, 360, 36))),
    "Horizon": ("", "", (), ()),
    "Turn": ("TURN AND BANK", "L                 R", (), ()),
    "Direction": ("", "", (), ()),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30))),
    "Climb": ("VERTICAL SPEED", "1000 FT / MIN", (6, 4, 2, 1, 0, 1, 2, 4, 6),
              (-139, -107, -71, -43, 0, 43, 71, 107, 139)),
    "Rpm": ("TACHOMETER", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
            tuple(-135 + 270*v/35 for v in range(0, 36, 5))),
    "Boost": ("MANIFOLD PRESS", "IN Hg", (10, 20, 30, 40, 50, 60, 70, 80),
              tuple(-135 + 270*v/70 for v in range(0, 71, 10))),
    "OilTemp": ("OIL TEMP", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45))),
    "Fuel": ("FUEL QUANTITY", "US GAL", (0, 20, 40, 60, 80, 92),
             tuple(-135 + 270*v/92 for v in (0, 20, 40, 60, 80, 92))),
    "OilPressure": ("OIL PRESS", "INOP", (0, 50, 100), (-135, 0, 135)),
    "FuelPressure": ("FUEL PRESS", "INOP", (0, 10, 20), (-135, 0, 135)),
    "Oxygen": ("OXYGEN", "INOP", (0, 100, 200, 300, 400), (-135, -67.5, 0, 67.5, 135)),
    "Clock": ("TIME", "INOP", tuple(range(1, 13)), tuple(range(30, 361, 30))),
}
P51 = {
    **US_FLIGHT,
    "Coolant": ("COOLANT", "°C", (0, 20, 40, 60, 80, 100, 120, 140),
                tuple(-135 + 270*v/140 for v in range(0, 141, 20))),
    "Suction": ("SUCTION", "INOP", (0, 2, 4, 6, 8, 10), (-135, -81, -27, 27, 81, 135)),
    "Carb": ("CARB AIR", "INOP", (-40, 0, 40, 80), (-135, -45, 45, 135)),
    "Hydraulic": ("HYDRAULIC", "INOP", (0, 500, 1000, 1500), (-135, -45, 45, 135)),
    "FuelRear": ("FUSELAGE TANK", "INOP", (0, 20, 40, 60, 85), (-135, -72, -8, 56, 135)),
    "Sight": ("K-14A", "GYRO SIGHT"),
    "Gear": ("LANDING GEAR", "UP  /  DOWN"),
    "Trim": ("TRIM TABS", "RUDDER / ELEV / AIL"),
    "Power": ("THROTTLE", "RPM  /  MIXTURE"),
    "Electrical": ("SWITCH PANEL", "BAT  /  GEN  /  LIGHTS"),
    "Radio": ("SCR-522-A", "RADIO"),
    "Limits": ("FLIGHT LIMITS", "P-51D"),
    "Release": ("CANOPY", "EMERGENCY RELEASE"),
}
P47 = {
    **US_FLIGHT,
    "Rpm": ("TACHOMETER", "RPM x100", tuple(range(0, 46, 5)), tuple(range(-135, 136, 30))),
    "Fuel": ("MAIN FUEL", "US GAL", (0, 50, 100, 150, 200, 250, 270),
             tuple(-135 + 270*v/270 for v in (0, 50, 100, 150, 200, 250, 270))),
    "Turbo": ("TURBO SPEED", "INOP", (0, 5, 10, 15, 20, 25), (-135, -81, -27, 27, 81, 135)),
    "HeadTemp": ("CYLINDER HEAD", "INOP", (0, 100, 200, 300, 400), (-135, -67.5, 0, 67.5, 135)),
    "Carb": P51["Carb"],
    "Suction": P51["Suction"],
    "Hydraulic": P51["Hydraulic"],
    "Water": ("WATER PRESS", "INOP", (0, 20, 40, 60), (-135, -45, 45, 135)),
    "Amps": ("AMPERES", "INOP", (0, 50, 100, 150, 200), (-135, -67.5, 0, 67.5, 135)),
    "Load": ("ACCELERATION", "G", (-5, -2, 0, 2, 4, 6, 8, 10, 12),
             tuple(-135 + 270*(v+5)/17 for v in (-5, -2, 0, 2, 4, 6, 8, 10, 12))),
    "Sight": ("K-14A", "GYRO SIGHT"),
    "Gear": P51["Gear"],
    "Trim": P51["Trim"],
    "Power": ("POWER QUADRANT", "THROTTLE / PROP / TURBO"),
    "Cooling": ("COOLING CONTROLS", "OIL / INTERCOOLER"),
    "Electrical": P51["Electrical"],
    "Radio": P51["Radio"],
    "TurboControl": ("TURBO LEVER", "INOP"),
    "FuelSelector": ("FUEL SELECTOR", "MAIN / AUX"),
}
TYPHOON = {
    **{key: US_FLIGHT[key] for key in ("Altitude", "AltitudeThousands", "Horizon",
                                     "Turn", "Direction", "Compass", "OilTemp", "Clock")},
    "Airspeed": ("AIR SPEED", "M.P.H.", tuple(range(40, 481, 40)),
                 (-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150)),
    "Climb": ("CLIMB / DESCENT", "1000 FT / MIN", (3, 2, 1, 0, 1, 2, 3),
              (-135, -90, -45, 0, 45, 90, 135)),
    "Boost": ("BOOST", "LB / SQ IN", (-4, 0, 4, 8, 12, 16, 20), tuple(range(-135, 136, 45))),
    "Rpm": ("ENGINE SPEED", "R.P.M. x100", tuple(range(0, 41, 5)),
            tuple(-135 + 270*v/40 for v in range(0, 41, 5))),
    "Coolant": ("RADIATOR TEMP", "°C", (0, 30, 60, 90, 120, 150), (-135, -81, -27, 27, 81, 135)),
    "Fuel": ("PETROL CONTENTS", "IMP GAL", (0, 10, 20, 30, 40), (-135, -67.5, 0, 67.5, 135)),
    "Flap": ("FLAPS", "", ("UP", 1, 2, 3, "DOWN"), (-135, -67.5, 0, 67.5, 135)),
    "OilPressure": ("OIL PRESSURE", "INOP", (0, 30, 60, 90, 120), (-135, -67.5, 0, 67.5, 135)),
    "AirPressure": ("AIR PRESSURE", "INOP", (0, 100, 200, 300, 400), (-135, -67.5, 0, 67.5, 135)),
    "Volts": ("VOLTS", "INOP", (0, 10, 20, 30), (-135, -45, 45, 135)),
    "Tank": ("TANK SELECTOR", "MAIN / NOSE"),
    "Gear": ("UNDERCARRIAGE", "DOWN   UP   DOWN"),
    "Power": ("ENGINE CONTROLS", "THROTTLE / R.P.M."),
    "Hydraulic": ("HYDRAULICS", "U/C  /  FLAPS  /  RAD."),
    "Trim": ("TRIMMING TABS", "RUDDER  /  ELEVATOR"),
    "Radio": ("RADIO REMOTE", "A / B / C / D"),
    "Electrical": ("SWITCH BOX", "LIGHTS  /  HEAT"),
    "Oxygen": ("OXYGEN", "INOP"),
    "Sight": ("REFLECTOR", "MK II"),
}
FITS = {"bf109-f2": BF109, "bf109-g6": BF109, "fw190-a8": FW190, "fw190-d9": FW190, "p51d-25": P51,
        "p47b": P47, "p47d-25": P47, "typhoon-1b": TYPHOON}



FITS["bf109-k4"] = {
    **FITS["bf109-g6"],
    # K-4 Part 9A §III.1: airspeed indicator range 100-900 km/h (not the G-6 100-750 face).
    "Airspeed": ("FAHRT", "km/h", (100, 150, 200, 300, 400, 500, 600, 700, 800, 900),
                 (-144, -132, -114, -76, -36, 4, 44, 82, 118, 150)),
    # The K-4 handbook lists an MW 50 feed-pressure gauge on the panel; the
    # G-6 fit has no slot for it. Normal injection pressure is 0.6-0.7 kg/cm2.
    "MW50": ("MW 50", "kg/cm²", (0, 0.4, 0.7, 1.0), (-135, -45, 45, 135)),
}

FITS["me262-a1a"] = {
    "Airspeed": ("FAHRT", "km/h", tuple(range(0, 1001, 100)), tuple(range(-150, 151, 30))),
    **{key: BF109[key] for key in ("Horizon", "Altitude", "AltitudeThousands", "Climb",
                                  "Direction", "Compass", "Clock", "Oxygen")},
    "Homing": ("AFN 2", "INOP", (), ()),
    "RpmLeft": ("DREHZAHL LI.", "x1000 U/min", (0, 2, 4, 6, 8, 10, 12), tuple(range(-135, 136, 45))),
    "RpmRight": ("DREHZAHL RE.", "x1000 U/min", (0, 2, 4, 6, 8, 10, 12), tuple(range(-135, 136, 45))),
    "GasTempLeft": ("GASTEMP. LI.", "°C", (0, 200, 400, 600, 800, 1000), tuple(range(-135, 136, 54))),
    "GasTempRight": ("GASTEMP. RE.", "°C", (0, 200, 400, 600, 800, 1000), tuple(range(-135, 136, 54))),
    "OilPressure": ("SCHMIERSTOFF", "INOP", (0, 5, 10, 15), (-135, -45, 45, 135)),
    "FuelPressure": ("KRAFTSTOFF", "INOP", (0, 1, 2, 3), (-135, -45, 45, 135)),
    "FuelFront": ("VORN", "l / GES. *", (0, 235, 470, 705, 940), (-135, -67.5, 0, 67.5, 135)),
    "FuelRear": ("HINTEN", "l / GES. *", (0, 235, 470, 705, 940), (-135, -67.5, 0, 67.5, 135)),
    "Stabiliser": ("FLOSSE", "KOPF / SCHWANZ", ("−", "0", "+"), (-65, 0, 65)),
    "RudderTrim": ("SEITENRUDER", "L / R", ("L", "0", "R"), (-65, 0, 65)),
    "Trim": ("FLOSSE", "KOPF / SCHWANZ"),
    "Sight": ("REVI 16 B", "Fl. 52955"),
    "Starter": ("ANLASSER", "LI. / RE.   INOP"),
    "Power": ("SCHUB", "LI.   /   RE."),
    "FuelLegend": ("* GESAMTVORRAT", "ANTEIL JE TANK"),
    "Charging": ("SZKK 2", "INOP"),
    "Rocket": ("SWA 10 B", "INOP"),
    "Electrical": ("BORDNETZ", "INOP"),
    "PressureLegend": ("DRUCK", "OEL / KRAFTSTOFF"),
    "Lock": ("HAUBE", "VERRIEGELT"),
}

TWIN_FLIGHT = {
    **{key: US_FLIGHT[key] for key in ("Altitude", "AltitudeThousands", "Horizon",
                                     "Direction", "Compass", "Climb", "Clock", "OilPressure")},
    **{axis + "Trim": (axis.upper() + " TRIM", "− / NEUTRAL / +", ("−", "0", "+"), (-65, 0, 65))
       for axis in ("Pitch", "Roll", "Yaw")},
    "Electrical": ("ELECTRICAL", "INOP"),
    "Radio": ("RADIO", "INOP"),
}


def paired_engine_faces(rpm, pressure, coolant):
    return {
        key + side: (face[0] + " " + side[0].upper(), *face[1:])
        for side in ("Left", "Right") for key, face in (
            ("Rpm", rpm), ("Boost", pressure), ("Coolant", coolant), ("OilTemp", US_FLIGHT["OilTemp"]),
        )
    }


FITS["p38j"] = {
    **TWIN_FLIGHT,
    "Airspeed": US_FLIGHT["Airspeed"],
    **paired_engine_faces(US_FLIGHT["Rpm"], US_FLIGHT["Boost"], P51["Coolant"]),
    "Power": ("ENGINE CONTROLS", "THROTTLE / PROP / MIX"),
    "Sight": ("N-3B", "REFLECTOR"),
    "Dive": ("DIVE FLAPS", "INOP"),
    "Window": ("WINDOW", "CRANK"),
}

FITS["mosquito-fb6"] = {
    **TWIN_FLIGHT,
    "Airspeed": (TYPHOON["Airspeed"][0], "KNOTS", *TYPHOON["Airspeed"][2:]),
    **paired_engine_faces(TYPHOON["Rpm"], TYPHOON["Boost"], TYPHOON["Coolant"]),
    "Power": TYPHOON["Power"],
    "Sight": TYPHOON["Sight"],
    "Navigator": ("NAVIGATOR", "CHART TABLE"),
    "Intercom": ("INTERCOMM", "INOP"),
    "Selector": ("SERVICES", "INOP"),
}


def slots(aircraft):
    return {name: index for index, name in enumerate(FITS[aircraft])}


def write_atlas(aircraft, path):
    from PIL import Image, ImageDraw, ImageFont

    atlas = Image.new("RGB", (SIZE, SIZE), "#191a18")
    ink, muted = "#ded9c6", "#a9a68e"
    fonts = {size: ImageFont.load_default(size=size) for size in (12, 15, 17, 20, 24, 28, 32, 38)}
    for i, (name, spec) in enumerate(FITS[aircraft].items()):
        rng = random.Random(i)
        grain = Image.new("L", (48, 48))
        grain.putdata([rng.randrange(17, 27) for _ in range(48 * 48)])
        tile = grain.resize((CELL, CELL), Image.Resampling.BILINEAR).convert("RGB")
        draw = ImageDraw.Draw(tile)

        def text(point, value, size, color=ink):
            draw.text(point, str(value), font=fonts[size], fill=color, anchor="mm")

        def point(deg, radius):
            a = math.radians(deg)
            return 160 + radius * math.sin(a), 160 - radius * math.cos(a)

        if len(spec) == 2:
            draw.rounded_rectangle((13, 30, 306, 290), radius=13, outline=muted, width=3)
            text((160, 115), spec[0], 32 if len(spec[0]) > 10 else 38)
            text((160, 211), spec[1], 28, muted)
        else:
            label, unit, marks, angles = spec
            for j, (mark, angle) in enumerate(zip(marks, angles)):
                draw.line((point(angle, 141), point(angle, 123)), fill=ink, width=3)
                text(point(angle, 104), mark, 24 if len(marks) < 10 else 20)
                end = angles[j+1] if j+1 < len(angles) else (
                    angles[0]+360 if name in {"Altitude", "AltitudeThousands", "Compass", "Clock"} else angle)
                if end > angle:
                    for k in range(1, 5):
                        a = angle + (end-angle)*k/5
                        draw.line((point(a, 140), point(a, 132)), fill=muted, width=2)
            text((160, 115), label, 12 if len(label) > 12 else 15, muted)
            text((160, 201), unit, 17, "#d5a967" if unit == "INOP" else ink)
            if name in {"Coolant", "OilTemp", "Boost", "Rpm"}:
                # Coloured limit index on the bezel edge, outside the scale.
                draw.arc((11, 11, 309, 309), 17, 41, fill="#983831", width=5)
            if name == "Turn":
                draw.arc((62, 109, 258, 228), 37, 143, fill=muted, width=6)
            if name == "Horizon":
                for a in range(-60, 61, 15):
                    draw.line((point(a, 140), point(a, 126)), fill=ink, width=3)
        atlas.paste(tile, ((i % COLS) * CELL, (i // COLS) * CELL))
    atlas.save(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("aircraft", choices=FITS)
    parser.add_argument("output")
    args = parser.parse_args()
    write_atlas(args.aircraft, args.output)
