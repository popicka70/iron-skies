"""Build the showcase Junkers Ju 52/3m g4e/g7e ("Tante Ju") flight-deck cockpit
(G6+HU, 10./TG 4, W.Nr. 5074, Western Front, June 1944; 3× BMW 132A-3 9-cylinder
air-cooled radial engines).

Fitted directly to `ju52-3m_lod0.glb` exterior BVHs (`ExteriorStatic`,
`ExteriorOpticalGlass`, `ExteriorGlass`, `ExteriorFrame`) so the authentic
stepped Luftwaffe transport flight deck — side-by-side Pilot (port `X = -0.310 m`)
& Co-Pilot (starboard `X = +0.310 m`) seats with dual Junkers cast control yokes
(`Stick` + co-pilot yoke) with leather grips & twin cast `RudderPedalL`/`R` with
heel trays and toe straps, RLM 02 *Grau* + RLM 66 *Schwarzgrau* sidewalls, roof
liner & structural framing, corrugated Junkers *Wellblech* aft bulkhead & cabin
door strictly inside `s <= 3.35` (`Y >= 1.65`), matte-black crinkle Luftwaffe
blind-flying cluster (`FAHRT` km/h, `WENDEHORIZONT`, `STEIGT/SINKT` m/s, metric
`HÖHE` altimeter, `TOCHTERKOMPASS`, `WENDEZEIGER` + live `SlipBall`), central
3× BMW 132A-3 tachometers and oil-temperature gauges plus Betriebsanleitung Fig. 22
system gauges (`OilPressure`, `FuelPressure`, `Duesenschauzeichen`, `BrakeAir`,
`BrakeLR`, `OutsideAirTemp`, `FireExt`),
undercarriage/flap indicator cluster, 3-axis trim indicator pod, center forward
*Führerkompass* magnetic compass (unarmed transport: zero forward reflector
gunsight), central 3-lever BMW 132 throttle quadrant + 3-lever mixture/prop-pitch
quadrant with ribbed Luftwaffe knobs, 3× red emergency fuel cut-off handles,
large spoked Junkers tailplane/trim handwheel & *Doppelflügel* flap handwheel,
port pilot console (`FuG 10` radio/intercom switchbox, `Höhenatemgerät` oxygen
regulator & hose, parking brake & chart pocket), starboard co-pilot electrical
circuit-breaker (`Bordnetz`) & 3-engine fuel-selector panel, overhead eyebrow
switch & magneto panel, and internal stepped multi-pane greenhouse framing
(`HoodPane`, `ArmourPane`, `Inner *`) flush against `ju52-3m_lod0.glb` — seals
cleanly with zero exterior skin penetration and zero floating parts while
preserving every live node and material contract expected by `FighterCockpit.cs`
(`Fit.TanteJu` / `PistonTriMovingNodes`).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original geometry & procedural textures (Protected ADR-0015, zero external
images, zero swastikas).
"""

from __future__ import annotations

import argparse
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

# Support --gen-maps-dir under system python3 (Pillow + numpy) before importing bpy.
_GEN_MAPS_MODE = "--gen-maps-dir" in sys.argv
if not _GEN_MAPS_MODE:
    import bmesh
    import bpy
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from aircraft_common import (  # noqa: E402
        box,
        cylinder,
        cylinder_between,
        export_glb,
        image_material,
        join_cockpit_meshes,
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
    from build_ju88_cockpit import (  # noqa: E402
        GLAZED_LUFTWAFFE_BEZEL_CODE,
        build_recessed_bezel,
        cable_loom,
        corner_gusset,
        corrugated_hose,
        corrugated_sidewall_sheet,
        fairing_gusset_web,
        gated_quadrant_deck,
        hex_bolt,
        knurled_handwheel,
        lathe,
        overhead_latch_assembly,
        padded_roll,
        rivet_frame_strip,
        rounded_strut,
        sculpted_headrest,
        sculpted_overhead_console,
    )


# ---------------------------------------------------------------------------
# Authoritative Junkers Ju 52/3m g4e/g7e Flight-Deck Coordinates (Blender)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG (COG_S = 5.00 m).
# Y(s) = 5.00 - s.
# Exterior stepped flight-deck band: s = 2.08..3.42 -> Y = 2.920..1.580.
# 3 front windscreen panes (ExteriorOpticalGlass, Y > 1.0):
#   s = 2.12..2.42 -> Y = 2.880..2.580, Z = 0.983..1.509.
# 4 side greenhouse panes (ExteriorGlass):
#   s = 2.22..3.42 -> Y = 2.780..1.580, Z = 1.002..1.702.
# Exterior roof cap (ExteriorStatic): Y = 1.58..2.58, Z = 1.509..1.715.
# Aft cabin windows begin at s = 3.90 (Y = 1.10); dorsal B-Stand MG 15 at
# s = 6.10 (Y = -1.10). Strictly keep all interior geometry in s <= 3.35
# (Y >= 1.65) and clear of center nose BMW 132 cowling (s <= 2.08 / Y >= 2.92).
# ---------------------------------------------------------------------------

COG_S = 5.00
PILOT_X = -0.310
COPILOT_X = 0.310
PILOT_EYE = (-0.310, 2.160, 1.290)
FLOOR_Z = 0.570
PANEL_Y = 2.665
BLIND_Y = 2.648
FWD_FIREWALL_Y = 2.855
AFT_BULKHEAD_Y = 1.660  # s = 3.34 <= 3.35


def _y(s: float) -> float:
    return COG_S - s


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Junkers Ju 52/3m 3× BMW 132A-3 Dial & Placard Atlas
# Calibrated 1:1 to FighterCockpit.cs Fit.TanteJu (PistonTriMovingNodes):
#   - ASI: SpeedMarks 100-750 km/h (SpeedAngles)
#   - Climb: ClimbMarks -30..+30 m/s (ClimbAngles)
#   - Altimeter: Metric 100 m / km
#   - 3× BMW 132A-3 RPM: 0-3000 U/min (-135..+135 deg)
#   - 3× BMW 132A-3 Oil Temp: 0-120 C (-135..+135 deg)
#   - Fig. 22 system gauges: oil/fuel pressure, brake air/L-R, outside air, fire ext, Düsenschauzeichen
#   - 3-Axis Trim: -65..+65 deg
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "ju52-3m"
ART_PX = 512

GER_SPEED_MARKS = (100, 150, 200, 300, 400, 500, 600, 700, 750)
GER_SPEED_ANGLES = (-144, -132, -110, -60, -8, 44, 94, 132, 150)
GER_CLIMB_MARKS = (30, 20, 10, 5, 0, 5, 10, 20, 30)
GER_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# 28 dials + 8 etched Luftwaffe/Junkers placards = 36 slots (exact 6×6 atlas!)
JU52_DIALS: dict[str, tuple] = {
    # Betriebsanleitung p977: Fahrtmesser 50-350 km/h (not the generic 100-750 fighter face).
    "Airspeed": ("FAHRT", "km/h", (50, 100, 150, 200, 250, 300, 350),
                 (-144, -95, -46, 3, 52, 101, 150), 4),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("STEIGT/SINKT", "m/s", GER_CLIMB_MARKS, GER_CLIMB_ANGLES, 2),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    # Fig. 22 items 7/10: Kursgeber, Grob-Fein-Höhenmesser (coarse 0-10 km / fine 0-1 km),
    # item 3 Kurszeiger, item 11 Kompass, item 9 Wendezeiger.
    "FineAltitude": ("HÖHENMESSER", "GROB / FEIN", (0, 2, 4, 6, 8, 10),
                     (-135, -81, -27, 27, 81, 135), 2),
    "Kurszeiger": ("KURSZEIGER", "ABWEICHUNG", ("L", "", "0", "", "R"),
                   (-65, -32.5, 0, 32.5, 65), 2),
    "Kursgeber": ("KURSGEBER", "KURSKARTE", ("0", "60", "120", "180", "240", "300"),
                  (0, 60, 120, 180, 240, 300), 2),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("WENDEZEIGER", "L             R", (), (), 1),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    # 3x BMW 132A-3 Tachometers & Oil Temperature (per engine)
    "Rpm1": ("DREHZAHL 1", "U/min ×100", (0, 5, 10, 15, 20, 25, 30),
             tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "Rpm2": ("DREHZAHL 2", "U/min ×100", (0, 5, 10, 15, 20, 25, 30),
             tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "Rpm3": ("DREHZAHL 3", "U/min ×100", (0, 5, 10, 15, 20, 25, 30),
             tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "OilTemp1": ("SCHMIERST. 1", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "OilTemp2": ("SCHMIERST. 2", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "OilTemp3": ("SCHMIERST. 3", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    # Fig. 22 items 15-21: oil/fuel pressure, Düsenschauzeichen, brake-air/brake L/R, outside air, fire extinguisher
    "OilPressure": ("ÖLDRUCK", "kg/cm²", (0, 2, 4, 6, 8), (-135, -67.5, 0, 67.5, 135), 3),
    "FuelPressure": ("KRAFTST.DRUCK", "kg/cm²", (0, 0.5, 1.0, 1.5, 2.0),
                     (-135, -67.5, 0, 67.5, 135), 3),
    "Duesenschauzeichen": ("DÜSENSCHAUZEICHEN", "ANZEIGE", (), (), 1),
    "BrakeAir": ("BREMSLUFT", "FLASCHE / VENTIL", (0, 2, 4, 6, 8, 10),
                 (-135, -81, -27, 27, 81, 135), 2),
    "BrakeLR": ("BREMSE L / R", "atü", (0, 2, 4, 6, 8, 10),
                (-135, -81, -27, 27, 81, 135), 2),
    "OutsideAirTemp": ("AUSSENLUFT", "°C", (-60, -40, -20, 0, 20, 40),
                       (-135, -81, -27, 27, 81, 135), 2),
    "FireExt": ("FEUERLÖSCHER", "kg/cm²", (0, 2, 4, 6, 8, 10),
                (-135, -81, -27, 27, 81, 135), 2),
    "FuelQty": ("KRAFTSTOFF", "Liter ×100", (0, 5, 10, 15, 20, 25),
                tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "PitchTrim": ("HÖHENTRIMM", "KOPF / SCHW", ("K", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("QUERTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("SEITENTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
}

# BMW 132A-3 limits: cruise 1750-1950 RPM, max takeoff 2050-2200 RPM; oil 45-85 C normal, 95 C max.
_RPM_ARCS = [(9, 45, (62, 156, 72)), (45, 72, (218, 172, 42)), (72, 135, (202, 46, 36))]
_OIL_ARCS = [(-34, 56, (62, 156, 72)), (56, 79, (218, 172, 42)), (79, 135, (202, 46, 36))]

JU52_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # Ju 52/3m cruise ~210 km/h, Vmax ~285 km/h, Vne ~300 km/h on the 50-350 km/h scale.
    "Airspeed": [(-144, 46, (62, 156, 72)), (46, 101, (218, 172, 42)), (101, 150, (202, 46, 36))],
    "Rpm1": _RPM_ARCS, "Rpm2": _RPM_ARCS, "Rpm3": _RPM_ARCS,
    "OilTemp1": _OIL_ARCS, "OilTemp2": _OIL_ARCS, "OilTemp3": _OIL_ARCS,
    "FuelQty": [(-135, -92, (202, 46, 36))],
    "OutsideAirTemp": [(-40, 40, (62, 156, 72))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234",
    "Altitude": "Fl.22320",
    "Climb": "Fl.22382",
    "Rpm1": "Fl.22266", "Rpm2": "Fl.22266", "Rpm3": "Fl.22266",
    "OilTemp1": "Fl.20345", "OilTemp2": "Fl.20345", "OilTemp3": "Fl.20345",
    "FuelQty": "Fl.20723",
    "OilPressure": "Fl.20512",
    "FuelPressure": "Fl.20515",
}

# Authentic Junkers Ju 52/3m g4e/g7e (G6+HU, 10./TG 4, W.Nr. 5074) German stencils (zero swastikas!)
JU52_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ('JUNKERS Ju 52/3m g7e · G6+HU · W.Nr. 5074', "3× BMW 132A-3 · 10./TG 4 · VMAX 285 km/h · VNE 300 km/h", 9.50, "yellow"),
    "Pedestal": ("3× BMW 132A-3 · BREMSEN", "GAS 1-3  ·  GEMISCH 1-3", 5.80, "dark"),
    "Hauptbehaelter": ("VON HAUPTBEHÄLTERN", "LINKS  ·  ALLE  ·  RECHTS", 5.20, "dark"),
    "Feuerloesch": ("FEUERLÖSCHHÄHNE", "MOTOR 1 · MOTOR 2 · MOTOR 3", 5.20, "dark"),
    "Schmierstoff": ("SCHMIERSTOFF-KÜHLER", "AUF   /   ZU", 4.50, "dark"),
    "Druckminder": ("DRUCKMINDER-VENTIL", "PRESSLUFTBEHÄLTER", 4.50, "dark"),
    "Radio": ("FuG 10 / PeilG V · EIGENVERSTÄNDIGUNG", "LANGWELLE · KURZWELLE · BORDTELEFON", 3.32, "dark"),
    "Oxygen": ("HÖHENATEMGERÄT · SAUERSTOFF", "AUF / ZU · PRÜFKNOPF · 150 kg/cm²", 3.40, "blue"),
    "Trim": ("HÖHENFLOSSE & LANDEKLAPPEN", "KOPF / SCHWANZ · DOPPELFLÜGEL", 5.50, "dark"),
    "AusEin": ("ZÜNDUNG 1-3 · ANLASSER", "M1 · M2 · M1+2 · PITOT · LICHT", 6.80, "dark"),
    "Thermometer": ("AUSSENLUFT", "THERMOMETER · SCHALTER", 3.60, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(JU52_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(JU52_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, len(ATLAS_SLOTS)


def _load_pil_font(size: int):
    from cockpit_card_audit import load_font

    return load_font(size)


def _draw_radial_bezel_shadow(tile, c: float) -> None:
    px = tile.load()
    inv_c = 1.0 / c
    for yy in range(ART_PX):
        dy = (yy - c) * inv_c
        dy2 = dy * dy
        for xx in range(ART_PX):
            dx = (xx - c) * inv_c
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
            r0, g0, b0 = px[xx, yy]
            px[xx, yy] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_ju52_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Junkers Ju 52/3m 3× BMW 132A-3 dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 26))
    fonts = {s: _load_pil_font(s) for s in (14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    luminous_dials = {
        "Airspeed", "Horizon", "Climb", "Altitude", "AltitudeThousands",
        "FineAltitude", "Kurszeiger", "Kursgeber", "Compass", "TurnBank",
        "Rpm1", "Rpm2", "Rpm3",
    }

    for idx, (name, spec) in enumerate(JU52_DIALS.items()):
        rng = random.Random(idx * 353 + 5074)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(16, 25) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(12, v), max(13, v + 1), max(14, v + 2))

        draw = ImageDraw.Draw(tile)
        if name in luminous_dials:
            ink = (234, 240, 198)
            muted = (170, 176, 148)
        else:
            ink = (230, 230, 218)
            muted = (164, 168, 160)

        label, unit, marks, angles, divisions = spec
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 58, 60), width=2)

        for a0, a1, col in JU52_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                if len(marks) >= 11:
                    fsize, rad_txt = 22, 150
                elif len(marks) >= 9:
                    fsize, rad_txt = 24, 152
                elif len(marks) >= 7:
                    fsize, rad_txt = 28, 150
                else:
                    fsize = 34 if len(marks) <= 6 else 30
                    rad_txt = 150
                draw.text(dial_pt(angle, rad_txt), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle and divisions > 1:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2) or (divisions == 5 and k == 2)
                        r_in = 198 if is_half else 208
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=4 if is_half else 3,
                        )

        if name not in {"Horizon", "Kursgeber", "Compass", "AltitudeThousands", "TurnBank"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(44, 48, 50), outline=(84, 88, 90), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(15, 17, 18), width=2)

        if label and name != "TurnBank":
            f_lbl = fonts[20 if len(label) > 12 else (24 if len(label) > 9 else 28)]
            y_lbl = 196 if name in {"PitchTrim", "RollTrim", "YawTrim"} else 186
            draw.text((c, y_lbl), label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name != "TurnBank":
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in FL_CODES:
            draw.text((c, 404), FL_CODES[name], font=fonts[16], fill=(122, 128, 124), anchor="mm")

        if name == "Horizon":
            draw.pieslice((c - 186, c - 186, c + 186, c + 186), 180, 360, fill=(44, 60, 76))
            draw.pieslice((c - 186, c - 186, c + 186, c + 186), 0, 180, fill=(46, 40, 32))
            draw.line((c - 182, c, c + 182, c), fill=ink, width=6)
            for dy_p in (-46, 46):
                draw.line((c - 56, c + dy_p, c + 56, c + dy_p), fill=muted, width=4)
            draw.line((c - 86, c + 4, c - 26, c + 4), fill=(232, 186, 56), width=8)
            draw.line((c + 26, c + 4, c + 86, c + 4), fill=(232, 186, 56), width=8)
            draw.ellipse((c - 10, c - 6, c + 10, c + 14), fill=(232, 186, 56))
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 194
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 74, 76), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(112, 120, 118), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 228, 176), width=6)

        elif name == "TurnBank":
            for tx in (c - 72, c, c + 72):
                draw.rectangle((tx - 7, 68, tx + 7, 102), fill=ink)
            draw.text((c - 116, 122), "L", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c + 116, 122), "R", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c, 180), "WENDEZEIGER", font=fonts[24], fill=ink, anchor="mm")
            draw.arc((100, 220, 412, 362), 34, 146, fill=(42, 46, 46), width=36)
            draw.arc((108, 228, 404, 354), 36, 144, fill=(148, 156, 146), width=24)
            for cx_l in (c - 22, c + 22):
                draw.line((cx_l, 326, cx_l, 364), fill=(22, 24, 24), width=5)
            draw.line((c, c + 18, c, 94), fill=ink, width=10)
            draw.ellipse((c - 20, c - 20, c + 20, c + 20), fill=(34, 36, 38), outline=ink, width=4)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 54, c - 26, c + 146, c + 26), radius=8,
                                   fill=(26, 30, 32), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name == "Clock":
            hx, hy = dial_pt(306, 122)
            mx, my = dial_pt(48, 172)
            draw.line((c, c, hx, hy), fill=ink, width=10)
            draw.line((c, c, mx, my), fill=ink, width=6)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)

        elif name == "Duesenschauzeichen":
            draw.rounded_rectangle((56, 174, 456, 338), radius=16, fill=(22, 26, 28), outline=muted, width=5)
            for dx_w, wcol in ((-72, (62, 162, 74)), (72, (202, 62, 42))):
                draw.rectangle((c + dx_w - 46, c - 38, c + dx_w + 46, c + 38), fill=wcol,
                               outline=(14, 16, 18), width=4)
            draw.line((c, 184, c, 328), fill=muted, width=6)

        elif name == "Kurszeiger":
            draw.rounded_rectangle((56, 174, 456, 338), radius=16, fill=(22, 26, 28), outline=muted, width=5)
            for dx_t in (-118, 0, 118):
                draw.polygon([(c + dx_t, 282), (c + dx_t - 15, 314), (c + dx_t + 15, 314)], fill=ink)
            draw.rectangle((c - 10, 194, c + 10, 274), fill=ink)

        elif name in {"FuelQty", "FineAltitude", "Kurszeiger", "Kursgeber", "OilPressure", "FuelPressure",
                      "BrakeAir", "BrakeLR", "OutsideAirTemp", "FireExt"}:
            parked = {
                "FuelQty": (66.0,),
                "FineAltitude": (-135.0, -135.0),
                "Kurszeiger": (0.0,),
                "Kursgeber": (0.0,),
                "OilPressure": (0.0,),
                "FuelPressure": (0.0,),
                "BrakeAir": (0.0, -20.0),
                "BrakeLR": (0.0, 0.0),
                "OutsideAirTemp": (60.0,),
                "FireExt": (65.0,),
            }[name]
            for ang_park in parked:
                px1, py1 = dial_pt(ang_park, 174)
                px0, py0 = dial_pt(ang_park + 180, 36)
                draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 36, 38), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip


    for name, (l1, l2, aspect, style) in JU52_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (22, 24, 26),
            "red": (132, 26, 22),
            "yellow": (182, 144, 30),
            "blue": (28, 62, 96),
        }
        fg_map = {
            "dark": ((236, 234, 216), (186, 188, 180), (152, 156, 150)),
            "red": ((248, 242, 232), (228, 214, 202), (224, 208, 196)),
            "yellow": ((18, 20, 18), (36, 34, 22), (50, 44, 26)),
            "blue": ((238, 242, 246), (194, 214, 232), (168, 194, 216)),
        }
        bg = bg_map[style]
        fg1, fg2, brd = fg_map[style]
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx0, ry0 in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx0 - 7, ry0 - 7, rx0 + 7, ry0 + 7), fill=brd, outline=(18, 20, 18), width=2)

        def _fit_font(text: str, start_px: int, max_w: float):
            sz = start_px
            while sz > 12:
                f = _load_pil_font(sz)
                bbox = d.textbbox((0, 0), text, font=f)
                if (bbox[2] - bbox[0]) <= max_w:
                    return f
                sz -= 2
            return _load_pil_font(12)

        f1 = _fit_font(l1, max(18, int(h_px * 0.30)), w_px - 96)
        f2 = _fit_font(l2, max(14, int(h_px * 0.21)), w_px - 96)
        d.text((w_px * 0.5, h_px * 0.34), l1, font=f1, fill=fg1, anchor="mm")
        d.line((44, h_px * 0.56, w_px - 44, h_px * 0.56), fill=brd, width=2)
        d.text((w_px * 0.5, h_px * 0.76), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize 7 seamless 512x512 procedural Luftwaffe Junkers Ju 52/3m PBR material sets:
    matte-black crinkle instrument panel, RLM 02 Grau interior tub/walls, RLM 66 Schwarzgrau
    greenhouse framing & consoles, corrugated Junkers Wellblech Duralumin aft bulkhead,
    brushed Duralumin alloy, dark aviator pebbled leather, and ribbed vulcanized rubber."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19445074)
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

    yy, _ = np.mgrid[0:n, 0:n]

    # 1. Authentic Luftwaffe RLM 02 Graugrün Painted Instrument Board (`panel`, satin enamel)
    crinkle_h = 0.50 * _tile_noise(168) + 0.34 * _tile_noise(64) + 0.16 * _tile_noise(24)
    crinkle_alb = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_alb[..., 0] = np.clip(104 + crinkle_h * 20, 74, 134)
    crinkle_alb[..., 1] = np.clip(110 + crinkle_h * 20, 80, 140)
    crinkle_alb[..., 2] = np.clip(93 + crinkle_h * 18, 66, 120)
    crinkle_nrm = _height_to_normal(crinkle_h, 2.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(148 + crinkle_h * 24, 112, 192)
    crinkle_orm[..., 2] = 40

    # 2. Luftwaffe RLM 02 Grau Interior Tub, Sidewalls & Roof Liner (toned medium Graugrün)
    grain_x = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    rlm02_h = 0.28 * grain_x + 0.42 * _tile_noise(64) + 0.30 * _tile_noise(16)
    rlm02_alb = np.zeros((n, n, 3), dtype=np.uint8)
    rlm02_alb[..., 0] = np.clip(98 + rlm02_h * 20, 68, 128)
    rlm02_alb[..., 1] = np.clip(104 + rlm02_h * 20, 72, 134)
    rlm02_alb[..., 2] = np.clip(88 + rlm02_h * 18, 60, 118)
    rlm02_nrm = _height_to_normal(rlm02_h, 1.3)
    rlm02_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rlm02_orm[..., 0] = 255
    rlm02_orm[..., 1] = np.clip(156 + rlm02_h * 26, 120, 200)
    rlm02_orm[..., 2] = 42

    # 3. Luftwaffe RLM 66 Schwarzgrau Greenhouse Framing & Lower Consoles (#34393f)
    rlm66_h = 0.25 * _tile_noise(96) + 0.45 * _tile_noise(28) + 0.30 * _tile_noise(12)
    rlm66_alb = np.zeros((n, n, 3), dtype=np.uint8)
    rlm66_alb[..., 0] = np.clip(50 + rlm66_h * 16, 30, 76)
    rlm66_alb[..., 1] = np.clip(55 + rlm66_h * 16, 34, 82)
    rlm66_alb[..., 2] = np.clip(61 + rlm66_h * 16, 38, 88)
    rlm66_nrm = _height_to_normal(rlm66_h, 1.25)
    rlm66_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rlm66_orm[..., 0] = 255
    rlm66_orm[..., 1] = np.clip(142 + rlm66_h * 26, 106, 186)
    rlm66_orm[..., 2] = 44

    # 4. Corrugated Junkers Wellblech Duralumin Sheet (medium RLM 02 painted corrugations)
    corr = 0.68 * np.sin(yy * (math.tau * 22.0 / n)).astype(np.float32)
    wb_h = corr + 0.22 * _tile_noise(64) + 0.14 * _tile_noise(20)
    wb_alb = np.zeros((n, n, 3), dtype=np.uint8)
    wb_alb[..., 0] = np.clip(96 + corr * 16 + _tile_noise(32) * 12, 64, 132)
    wb_alb[..., 1] = np.clip(102 + corr * 16 + _tile_noise(32) * 12, 68, 138)
    wb_alb[..., 2] = np.clip(86 + corr * 14 + _tile_noise(32) * 10, 56, 120)
    wb_nrm = _height_to_normal(wb_h, 4.2)
    wb_orm = np.zeros((n, n, 3), dtype=np.uint8)
    wb_orm[..., 0] = np.clip(236 + corr * 18, 198, 255)
    wb_orm[..., 1] = np.clip(142 - corr * 22, 98, 188)
    wb_orm[..., 2] = 92

    # 5. Brushed Junkers Duralumin Alloy (quadrant gate, cast yokes, rudder pedals, bezels)
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    alloy_h = 0.60 * streak + 0.30 * _tile_noise(128) + 0.10 * _tile_noise(24)
    alloy_alb = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_alb[..., 0] = np.clip(168 + alloy_h * 28, 120, 208)
    alloy_alb[..., 1] = np.clip(173 + alloy_h * 28, 124, 212)
    alloy_alb[..., 2] = np.clip(175 + alloy_h * 28, 124, 214)
    alloy_nrm = _height_to_normal(alloy_h, 1.45)
    alloy_orm = np.zeros((n, n, 3), dtype=np.uint8)
    alloy_orm[..., 0] = 255
    alloy_orm[..., 1] = np.clip(82 + alloy_h * 28, 50, 126)
    alloy_orm[..., 2] = 218

    # 6. Dark Luftwaffe Aviator Pebbled Leather (seat pads, headrests, crash brow, yoke grips)
    leather_h = 0.55 * _tile_noise(128) + 0.30 * _tile_noise(48) + 0.15 * _tile_noise(16)
    leather_alb = np.zeros((n, n, 3), dtype=np.uint8)
    leather_alb[..., 0] = np.clip(52 + leather_h * 18, 26, 78)
    leather_alb[..., 1] = np.clip(34 + leather_h * 14, 18, 56)
    leather_alb[..., 2] = np.clip(24 + leather_h * 12, 12, 42)
    leather_nrm = _height_to_normal(leather_h, 2.5)
    leather_orm = np.zeros((n, n, 3), dtype=np.uint8)
    leather_orm[..., 0] = 255
    leather_orm[..., 1] = np.clip(178 + leather_h * 28, 138, 222)
    leather_orm[..., 2] = 6

    # 7. Ribbed Vulcanized Dark Rubber (floor mats, heel mats, gaskets, oxygen hose)
    rib = 0.40 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.40 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_alb = np.zeros((n, n, 3), dtype=np.uint8)
    rub_alb[..., 0] = np.clip(28 + rub_h * 11, 15, 46)
    rub_alb[..., 1] = np.clip(30 + rub_h * 11, 17, 48)
    rub_alb[..., 2] = np.clip(31 + rub_h * 11, 17, 49)
    rub_nrm = _height_to_normal(rub_h, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(212 - rub_h * 20, 176, 244)
    rub_orm[..., 2] = 6

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_alb, crinkle_nrm, crinkle_orm),
        ("rlm02", rlm02_alb, rlm02_nrm, rlm02_orm),
        ("rlm66", rlm66_alb, rlm66_nrm, rlm66_orm),
        ("wellblech", wb_alb, wb_nrm, wb_orm),
        ("alloy", alloy_alb, alloy_nrm, alloy_orm),
        ("leather", leather_alb, leather_nrm, leather_orm),
        ("rubber", rub_alb, rub_nrm, rub_orm),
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
# Exterior LOD0 BVH & Exact Ju 52/3m 7-Pane Stepped Flight-Deck Greenhouse
# ---------------------------------------------------------------------------


def _extract_pane_islands(obj: bpy.types.Object, y_min: float, y_max: float, prefix: str) -> list[dict]:
    """Extract connected glazing islands from a GLB mesh object within [y_min, y_max]."""
    mw = obj.matrix_world
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()

    fd_faces = []
    for f in bm.faces:
        c = sum((mw @ v.co for v in f.verts), Vector()) / len(f.verts)
        if y_min <= c.y <= y_max:
            fd_faces.append(f)

    def qkey(v: Vector) -> tuple[int, int, int]:
        return (int(round(v.x * 1000)), int(round(v.y * 1000)), int(round(v.z * 1000)))

    # Group by connected mesh topology (shared BMVert) so adjacent panes that touch
    # at shared coordinates stay separate if they are separate mesh islands!
    visited: set[int] = set()
    panes: list[dict] = []
    fd_set = {f.index for f in fd_faces}
    for f in fd_faces:
        if f.index in visited:
            continue
        stack = [f]
        visited.add(f.index)
        comp = []
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.edges:
                for nb in e.link_faces:
                    if nb.index in fd_set and nb.index not in visited:
                        visited.add(nb.index)
                        stack.append(nb)

        k_to_idx: dict[tuple[int, int, int], int] = {}
        verts: list[Vector] = []
        faces: list[tuple[int, ...]] = []
        for fc in comp:
            f_idx = []
            for v in fc.verts:
                p = mw @ v.co
                k = qkey(p)
                if k not in k_to_idx:
                    k_to_idx[k] = len(verts)
                    verts.append(p.copy())
                f_idx.append(k_to_idx[k])
            if len(set(f_idx)) >= 3:
                faces.append(tuple(f_idx))

        if not faces:
            continue

        xs = [p.x for p in verts]
        ys = [p.y for p in verts]
        zs = [p.z for p in verts]
        mean_x = sum(xs) / len(xs)
        side = 0 if abs(mean_x) < 0.05 else (-1 if mean_x < 0 else 1)
        if prefix == "front":
            kind = "front_center" if side == 0 else "front_side"
        elif min(zs) >= 1.48 and min(abs(x) for x in xs) < 0.08:
            kind = "roof_fwd" if max(ys) >= 2.20 else "roof_aft"
        else:
            kind = "side_fwd" if max(ys) >= 2.40 else "side_aft"

        panes.append({
            "kind": kind,
            "side": side,
            "verts": verts,
            "faces": faces,
            "bounds": (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)),
        })

    bm.free()
    return panes


def _ordered_boundary_loop(verts: list[Vector], faces: list[tuple[int, ...]]) -> list[Vector]:
    """Return ordered perimeter vertex loop of a planar/curved quad patch."""
    edge_count: dict[tuple[int, int], int] = {}
    directed_edges: dict[tuple[int, int], tuple[int, int]] = {}
    for f in faces:
        n = len(f)
        for i in range(n):
            a, b = f[i], f[(i + 1) % n]
            ek = (a, b) if a < b else (b, a)
            edge_count[ek] = edge_count.get(ek, 0) + 1
            directed_edges[ek] = (a, b)
    adj: dict[int, list[int]] = {}
    for ek, cnt in edge_count.items():
        if cnt == 1:
            a, b = directed_edges[ek]
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
    if not adj:
        return []
    start = next(iter(adj))
    loop = [start]
    prev = -1
    cur = start
    for _ in range(len(adj) + 2):
        nbs = [nb for nb in adj.get(cur, ()) if nb != prev]
        if not nbs:
            break
        nxt = nbs[0]
        if nxt == start:
            break
        loop.append(nxt)
        prev, cur = cur, nxt
    return [verts[i].copy() for i in loop]


def _split_loop_into_sides(loop: list[Vector], corner_deg: float = 38.0) -> list[list[Vector]]:
    n = len(loop)
    if n < 3:
        return []
    corners: list[int] = []
    cos_thresh = math.cos(math.radians(corner_deg))
    for i in range(n):
        p0 = loop[(i - 1) % n]
        p1 = loop[i]
        p2 = loop[(i + 1) % n]
        d1 = p1 - p0
        d2 = p2 - p1
        if d1.length < 1e-6 or d2.length < 1e-6:
            continue
        if d1.normalized().dot(d2.normalized()) < cos_thresh:
            corners.append(i)
    if len(corners) < 2:
        corners = [0, n // 4, n // 2, (3 * n) // 4]
    sides: list[list[Vector]] = []
    for k in range(len(corners)):
        i0 = corners[k]
        i1 = corners[(k + 1) % len(corners)]
        seg = [loop[i0]]
        cur = i0
        while cur != i1:
            cur = (cur + 1) % n
            seg.append(loop[cur])
        if len(seg) >= 2:
            sides.append(seg)
    return sides


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import ju52-3m_lod0.glb once to extract ExteriorStatic/OpticalGlass/Glass/Frame BVHs + exact 7 flight-deck panes."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    skin_obj = bpy.data.objects.get("ExteriorStatic")
    opt_glass_obj = bpy.data.objects.get("ExteriorOpticalGlass")
    glass_obj = bpy.data.objects.get("ExteriorGlass")
    frame_obj = bpy.data.objects.get("ExteriorFrame")
    if skin_obj is None or opt_glass_obj is None or glass_obj is None:
        raise RuntimeError(f"{exterior_path} is missing ExteriorStatic, ExteriorOpticalGlass, or ExteriorGlass")

    def bvh_for(objs: list[bpy.types.Object | None], y_min: float | None = None) -> BVHTree:
        verts: list[Vector] = []
        tris: list[tuple[int, int, int]] = []
        off = 0
        for obj in objs:
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            vs = [mw @ v.co for v in obj.data.vertices]
            verts.extend(vs)
            for t in obj.data.loop_triangles:
                if y_min is not None:
                    cy = (vs[t.vertices[0]].y + vs[t.vertices[1]].y + vs[t.vertices[2]].y) / 3.0
                    if cy < y_min:
                        continue
                tris.append((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off))
            off += len(vs)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    front_panes = _extract_pane_islands(opt_glass_obj, 2.40, 2.95, "front")
    side_panes = _extract_pane_islands(glass_obj, 1.50, 2.90, "side")
    panes = front_panes + side_panes
    if len(panes) != 11:
        raise RuntimeError(f"Expected 11 Ju 52/3m flight-deck panes (3 front + 4 side + 4 roof), got {len(panes)}")

    return {
        "skin_bvh": bvh_for([skin_obj]),
        "glass_bvh": bvh_for([opt_glass_obj, glass_obj], y_min=1.40),
        "hull_bvh": bvh_for([skin_obj, opt_glass_obj, glass_obj]),
        "full_bvh": bvh_for([skin_obj, opt_glass_obj, glass_obj, frame_obj]),
        "panes": panes,
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree, skin_bvh: BVHTree | None = None) -> float:
    """Measure exact outermost safe interior half-width inside Ju 52/3m hull at (y, z)."""
    y_q = max(1.59, min(2.87, y))
    res = 0.68
    hit2, _, _, _ = hull_bvh.ray_cast(Vector((1.35, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.33)
    if hit2 is not None and 0.04 < abs(hit2.x) < 1.10:
        res = abs(hit2.x)
    else:
        hit, _, _, _ = hull_bvh.ray_cast(Vector((0.01, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.35)
        if hit is not None and 0.04 < abs(hit.x) < 1.10:
            res = abs(hit.x)
    if skin_bvh is not None and z < 1.02:
        hs, _, _, _ = skin_bvh.ray_cast(Vector((1.35, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.33)
        if hs is not None and 0.04 < abs(hs.x) < 1.10:
            res = min(res, abs(hs.x))
    return res


def hull_top_z(x: float, y: float, hull_bvh: BVHTree, skin_bvh: BVHTree | None = None) -> float:
    """Measure exact exterior roof/windscreen top Z at (x, y)."""
    y_q = max(1.59, min(2.87, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 2.20)), Vector((0.0, 0.0, -1.0)), 2.00)
    if hit is not None and hit.z > 0.70:
        return float(hit.z)
    return 1.50


def _clamp_inside_hull(
    x: float,
    y: float,
    z: float,
    hull_bvh: BVHTree,
    skin_bvh: BVHTree | None = None,
    margin: float = 0.026,
) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = hull_outer_x(y, z, hull_bvh, skin_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    tz = hull_top_z(x, y, hull_bvh, skin_bvh)
    if z > tz - margin:
        z = tz - margin
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Junkers Ju 52/3m Cockpit Builder Context
# ---------------------------------------------------------------------------


class Ju52ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        rlm02_alb, rlm02_nrm, rlm02_orm = surface_maps["rlm02"]
        rlm66_alb, rlm66_nrm, rlm66_orm = surface_maps["rlm66"]
        wb_alb, wb_nrm, wb_orm = surface_maps["wellblech"]
        alloy_alb, alloy_nrm, alloy_orm = surface_maps["alloy"]
        leather_alb, leather_nrm, leather_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names match cockpit_geometry.toml globs (*Frame*, *Crackle*, *Blind*).
        panel_mat = image_material("Ju52PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        panel_stbd_mat = image_material("Ju52StbdRlm02Panel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("Ju52BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        subpanel_mat = image_material("Ju52SubpanelRlm66", rlm66_alb, rlm66_nrm, uv_scale=3.8, orm_path=rlm66_orm)
        rlm02_mat = image_material("Ju52Rlm02Tub", rlm02_alb, rlm02_nrm, uv_scale=2.4, orm_path=rlm02_orm)
        frame_mat = image_material("Ju52Rlm66Frame", rlm66_alb, rlm66_nrm, uv_scale=3.0, orm_path=rlm66_orm)
        wb_mat = image_material("Ju52WellblechBulkhead", wb_alb, wb_nrm, uv_scale=2.2, orm_path=wb_orm)
        alloy_mat = image_material("Ju52Duralumin", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm)
        leather_mat = image_material("Ju52Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("Ju52Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "panel_stbd": panel_stbd_mat,
            "blind": blind_mat,
            "subpanel": subpanel_mat,
            "paint": rlm02_mat,
            "frame": frame_mat,
            "flange": material("Ju52FrameFlange", (.072, .078, .084), .44, .24),
            "wellblech": wb_mat,
            "alloy": alloy_mat,
            "steel": material("Ju52GunmetalSteel", (.24, .25, .26), .34, .82),
            "armour_steel": material("Ju52ArmourSteel", (.16, .18, .19), .48, .66),
            "fastener": material("Ju52Fasteners", (.34, .36, .36), .36, .74),
            "black": material("Ju52Bakelite", (.022, .023, .025), .36, .03),
            "doorway": material("Ju52CabinDark", (.012, .013, .014), .88, .02),
            "brass": material("Ju52Brass", (.48, .32, .088), .34, .84),
            "copper": material("Ju52Copper", (.46, .20, .092), .38, .80),
            "oxide": material("Ju52OxideFlange", (.160, .066, .044), .54, .20),
            "red": material("Ju52Red", (.54, .036, .022), .36, .05),
            "amber": material("Ju52AmberLamp", (.78, .44, .035), .28, .04),
            "yellow": material("Ju52Yellow", (.76, .52, .034), .42, .02),
            "green": material("Ju52GreenLamp", (.065, .245, .090), .28, .04),
            "blue": material("Ju52Blue", (.048, .152, .360), .38, .08),
            "oxygen_blue": material("Ju52OxygenBlue", (.044, .088, .148), .44, .20),
            "leather": leather_mat,
            "wood_rim": material("Ju52WoodYokeRim", (.24, .115, .048), .34, .03),
            "webbing": material("Ju52HarnessWebbing", (.32, .30, .23), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("Ju52Needle", (.88, .86, .66), .48, .04),
            "armour_edge": material("Ju52ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Ju52DialAtlas", atlas_path, roughness=.64, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "armour_edge", "dial"}:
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
        spec = JU52_PLACARDS.get(slot_key)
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

    def plate(self, name: str, xz, y: float, depth: float, mat_key: str, edge: float = .0025):
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        return self.bevel(
            self.mesh(name, [(x, y + off, z) for off in (0, depth) for x, z in xz], faces, mat_key),
            edge,
        )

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

    def screw(self, p, r: float = .0032, axis=(0, -1, 0), mat_key: str = "fastener"):
        self.disk("Screw head", p, r, .0022, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0012
        self.rod("Recessed slot", center - along * r * .60, center + along * r * .60, .00040, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0024, mat_key: str = "fastener"):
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

    def badge(self, name: str, corners, key: str | None = None):
        slot_key = key or name
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial")
        corner_uvs = self.placard_uv_map(slot_key)
        set_card_uvs(obj, lambda vi: self.uv(slot_key, *corner_uvs[vi]))
        self.atlas_objects.add(obj)
        return obj

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float, tilt_deg: float = 0.0):
        self.box(f"{key} backing", (x, y + .0024, z), (w + .004, .0035, h + .004), "steel", .0008,
                 rotation=(math.radians(tilt_deg), 0, 0))
        ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        hw, hh = w * 0.5, h * 0.5
        pts = [
            (x - hw, y + hh * st, z - hh * ct),
            (x + hw, y + hh * st, z - hh * ct),
            (x + hw, y - hh * st, z + hh * ct),
            (x - hw, y - hh * st, z + hh * ct),
        ]
        return self.badge(key, pts)

    def placard_console(self, key: str, x: float, y: float, z: float, len_y: float, depth_x: float, side: int):
        self.box(f"{key} backing", (x, y, z - .0022), (depth_x + .004, len_y + .004, .0035), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        if side < 0:
            pts = [(x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z), (x - hx, y - hy, z)]
        elif side > 0:
            pts = [(x - hx, y + hy, z), (x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z)]
        else:
            pts = [(x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z)]
        return self.badge(key, pts)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new().data
        for i, point in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = point
        self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None, facing: str = "eye"):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "subpanel", facing=facing)
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vi = obj.data.loops[li].vertex_index
                vx, _, vz = obj.data.vertices[vi].co
                u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
                uv[li].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def face_side(self, name: str, xyz, r: float, tile: str, facing_x: float = -1.0):
        n = 32
        s = 1.0 if facing_x > 0 else -1.0
        verts = [(0.0, s * r * math.cos(math.tau * i / n), r * math.sin(math.tau * i / n)) for i in range(n)]
        obj = self.card(name, verts, [tuple(range(n))], "dial")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vi = obj.data.loops[li].vertex_index
                _, vy, vz = obj.data.vertices[vi].co
                u, v = .5 + .5 * s * vy / r, .5 + .5 * vz / r  # u = screen right seen from -s*X
                uv[li].uv = self.uv(tile, u, v)
        self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0014):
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

    def instrument(
        self,
        name: str,
        x: float,
        y: float,
        z: float,
        r: float,
        action: str | None = None,
        tile: str | None = None,
        flange_mat: str = "frame",
        code_mat: str | None = None,
    ):
        build_recessed_bezel(
            self, name, x, y, z, r, action=action, tile=tile,
            flange_mat=flange_mat, code_mat=code_mat, screw_mat="fastener",
        )

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Ju52DialAtlas"), -1)
        mw = obj.matrix_world
        for poly in mesh.polygons:
            if poly.material_index == dial_idx:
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "Ju52DialAtlas") -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == atlas_mat_name), -1)
        col_attr = data.color_attributes.get("Color")
        if col_attr is None:
            col_attr = data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.46, min(1.0, uv2_data[li].uv[0] * 1.06))
                base = li * 4
                rgba[base] = ao
                rgba[base + 1] = ao
                rgba[base + 2] = ao
                rgba[base + 3] = 1.0
        col_attr.data.foreach_set("color", rgba)

    def verify_against_exterior(self, ext: dict) -> None:
        """Audit zero exterior skin penetration and exact pilot sightline before export."""
        hull_bvh = ext["hull_bvh"]
        skin_bvh = ext["skin_bvh"]
        full_bvh = ext["full_bvh"]

        refl = bpy.data.objects.get("ReflectorPane")
        if refl is not None:
            pts = [refl.matrix_world @ v.co for v in refl.data.vertices]
            ctr = sum(pts, Vector((0, 0, 0))) / len(pts)
            lat_mm = abs(ctr.x - PILOT_EYE[0]) * 1000.0
            ver_mm = abs(ctr.z - PILOT_EYE[2]) * 1000.0
            print(f"ReflectorPane eye-line ref offset: lateral={lat_mm:.2f} mm, vertical={ver_mm:.2f} mm")

        penetrations = 0
        max_pen_mm = 0.0
        worst_name = ""
        by_obj: dict[str, tuple[int, float, str]] = {}
        for obj in self.group.objects:
            if obj.type != "MESH":
                continue
            nm = obj.name
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "ArmourEdge", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                ox = hull_outer_x(p.y, p.z, hull_bvh, skin_bvh)
                tz = hull_top_z(p.x, p.y, hull_bvh, skin_bvh)
                pen_mm = 0.0
                if abs(p.x) > ox + 0.001:
                    pen_mm = max(pen_mm, (abs(p.x) - ox) * 1000.0)
                if p.z > tz + 0.001:
                    pen_mm = max(pen_mm, (p.z - tz) * 1000.0)
                if pen_mm > 0.0:
                    penetrations += 1
                    prev = by_obj.get(nm, (0, 0.0, ""))
                    info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) ox={ox:.3f} tz={tz:.3f}"
                    by_obj[nm] = (prev[0] + 1, max(prev[1], pen_mm), info if pen_mm >= prev[1] else prev[2])
                    if pen_mm > max_pen_mm:
                        max_pen_mm = pen_mm
                        worst_name = f"{nm} @ {info}"
        if by_obj:
            for onm, (cnt, pmm, info) in sorted(by_obj.items(), key=lambda kv: -kv[1][1]):
                print(f"  PENETRATION {onm}: {cnt} verts, max={pmm:.2f} mm @ {info}")
        print(f"Exterior skin penetration audit: {penetrations} vertices (max={max_pen_mm:.2f} mm {worst_name})")
        if penetrations > 0:
            raise RuntimeError(f"Exterior skin penetration detected: {penetrations} verts, worst: {worst_name}")

        eye_v = Vector(PILOT_EYE)
        _, _, _, dist = full_bvh.find_nearest(eye_v)
        print(f"Pilot eye nearest exterior hull: {dist * 1000.0:.2f} mm")

    def export(self, output: Path, ext: dict) -> None:
        self.audit_cards()
        for obj in self.covers:
            obj.data.materials[0] = self.mat["glass"]
        gz_obj = join_cockpit_meshes("GaugeGlazing", self.covers, self.group)
        gz_obj.data.name = "GaugeGlazing"
        self.live.append(gz_obj)
        for obj in list(self.group.objects):
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if obj not in self.live:
                self._assign_cubic_uvs(obj)

        self.verify_against_exterior(ext)

        animated_parts: set[bpy.types.Object] = set()
        for node_name, parts, pivot, _ in self.animated_specs:
            pivot_vec = Vector(pivot)
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            mw = joined.matrix_world.copy()
            for v in joined.data.vertices:
                v.co = (mw @ v.co) - pivot_vec
            joined.matrix_world.identity()
            joined.location = pivot_vec
            self._assign_cubic_uvs(joined)
            animated_parts.add(joined)

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o not in self.live and o not in animated_parts],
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
        print(f"Junkers Ju 52/3m cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# RLM 02 Grau Flight-Deck Tub, Overhead Roof Liner, Corrugated Wellblech
# Aft Bulkhead & Cabin Door (s <= 3.35), Dual Pilot & Co-Pilot Seats, Dual
# Junkers Cast Control Yokes (`Stick` + Co-Pilot), & Cast Rudder Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: Ju52ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # 1. Watertight RLM 02 Grau Junkers flight-deck tub (Y = 1.660 .. 2.850)
    ys = [AFT_BULKHEAD_Y + i * (FWD_FIREWALL_Y - 0.005 - AFT_BULKHEAD_Y) / 22 for i in range(23)]

    def _sill_z_at(y: float) -> float:
        # Exact SideGlass-1F / SideGlass-1A lower edge:
        # (Y=2.78, Z=1.155) -> (Y=2.12, Z=1.207) -> (Y=1.58, Z=1.664)
        if y <= 2.12:
            t = max(0.0, min(1.0, (2.12 - y) / (2.12 - 1.58)))
            return 1.207 + (1.664 - 1.207) * t
        t = max(0.0, min(1.0, (y - 2.12) / (2.78 - 2.12)))
        return 1.207 + (1.155 - 1.207) * t

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        z_hi = min(_sill_z_at(y) - 0.018, hull_top_z(0.55, y, hull_bvh, skin_bvh) - 0.044)
        z_levels = [
            FLOOR_Z - 0.016,
            FLOOR_Z + 0.110,
            0.840,
            min(1.010, z_hi - 0.025),
            z_hi,
        ]
        inset = 0.036
        pts = [(0.0, y, FLOOR_Z - 0.018)]
        for z in z_levels:
            ox = min(hull_outer_x(y, z, hull_bvh, skin_bvh), 0.78)
            x_lim = max(0.50, ox - inset)
            pts.append(_clamp_inside_hull(x_lim, y, z, hull_bvh, skin_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Flight deck cockpit tub shell", rings, "paint", thickness=0.006, smooth=True)

    # 2. Overhead RLM 02 Aft Cabin Roof Liner & Structural Ribs (ONLY aft of s=3.10 / Y=1.90,
    # leaving Y=1.90..2.58 completely open to the 4 glazed Ju 52 overhead skylight panes!)
    roof_ys = [1.665, 1.780, 1.895]
    roof_rings = []
    n_rx = 15
    for ry in roof_ys:
        row = []
        tz_c = hull_top_z(0.0, ry, hull_bvh, skin_bvh)
        ox_r = min(0.550, hull_outer_x(ry, tz_c - 0.06, hull_bvh, skin_bvh) - 0.048)
        for j in range(n_rx):
            u = -1.0 + 2.0 * j / (n_rx - 1)
            x = u * ox_r
            tz = hull_top_z(x, ry, hull_bvh, skin_bvh)
            z_r = tz - 0.048 - 0.014 * (u * u)
            row.append(_clamp_inside_hull(x, ry, z_r, hull_bvh, skin_bvh, margin=0.036))
        roof_rings.append(row)
    c.skin("Overhead cabin roof liner", roof_rings, "paint", thickness=0.006, smooth=True)

    # Transverse aft structural roof rib + overhead spine aft of skylights (s = 3.10..3.34)
    for ry in (1.76, 1.895):
        tz_c = hull_top_z(0.0, ry, hull_bvh, skin_bvh)
        ox_r = min(0.535, hull_outer_x(ry, tz_c - 0.06, hull_bvh, skin_bvh) - 0.052)
        rib_pts = []
        for j in range(11):
            u = -1.0 + 2.0 * j / 10.0
            x = u * ox_r
            tz = hull_top_z(x, ry, hull_bvh, skin_bvh)
            z_r = tz - 0.056 - 0.014 * (u * u)
            rib_pts.append(_clamp_inside_hull(x, ry, z_r, hull_bvh, skin_bvh, margin=0.038))
        c.tube("Overhead cabin roof rib", rib_pts, .0072, "frame", 3)

    spine_oh = [
        _clamp_inside_hull(0.0, ry, hull_top_z(0.0, ry, hull_bvh, skin_bvh) - 0.058, hull_bvh, skin_bvh, margin=0.038)
        for ry in (1.68, 1.79, 1.895)
    ]
    c.tube("Overhead roof center stringer", spine_oh, .0085, "frame", 3)

    # 3. Forward Engine Firewall Bulkhead (Y = 2.845, sealing cleanly behind nose BMW 132A-3 firewall!)
    fwd_y = FWD_FIREWALL_Y - 0.012
    z_f_top = min(0.960, hull_top_z(0.0, fwd_y, hull_bvh, skin_bvh) - 0.042)
    ox_f0 = min(0.72, hull_outer_x(fwd_y, FLOOR_Z, hull_bvh, skin_bvh) - 0.046)
    ox_f1 = min(0.70, hull_outer_x(fwd_y, 0.780, hull_bvh, skin_bvh) - 0.046)
    ox_f2 = min(0.56, hull_outer_x(fwd_y, z_f_top, hull_bvh, skin_bvh) - 0.054)
    c.plate("Forward engine firewall bulkhead", [
        (-ox_f0, FLOOR_Z - 0.010), (ox_f0, FLOOR_Z - 0.010),
        (ox_f1, 0.780), (ox_f2, z_f_top),
        (-ox_f2, z_f_top), (-ox_f1, 0.780),
    ], fwd_y, .018, "frame", .003)

    # 4. Iconic Corrugated Junkers *Wellblech* Aft Cabin Bulkhead & Door (inset >= 16 mm inside hull_bvh)
    y_aft = AFT_BULKHEAD_Y + 0.014
    aft_zs = (FLOOR_Z - 0.005, 0.78, 1.00, 1.22, 1.44, 1.58)
    aft_sb = []
    for z in aft_zs:
        ox = min(0.70, hull_outer_x(y_aft, z, hull_bvh, skin_bvh) - 0.058)
        tz_c = hull_top_z(max(0.14, ox * 0.5), y_aft, hull_bvh, skin_bvh) - 0.056
        if z <= tz_c:
            aft_sb.append((max(0.24, ox), z))
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft Wellblech bulkhead plate", lip_aft, y_aft, .016, "wellblech", .003)

    # Real 3D horizontal *Wellblech* corrugated aluminum sheet cladding across aft bulkhead face!
    corr_rings = []
    n_cz = 25
    n_cx = 13
    for iz in range(n_cz):
        zz = FLOOR_Z + 0.02 + (1.56 - (FLOOR_Z + 0.02)) * iz / (n_cz - 1)
        ox_z = min(0.61, hull_outer_x(y_aft + 0.025, zz, hull_bvh, skin_bvh) - 0.055)
        wave_y = y_aft + 0.026 + 0.0085 * math.sin(iz * math.pi)
        row = []
        for ix in range(n_cx):
            u = -1.0 + 2.0 * ix / (n_cx - 1)
            row.append((u * ox_z, wave_y, zz))
        corr_rings.append(row)
    c.skin("Aft Wellblech corrugated sheet", corr_rings, "wellblech", thickness=0.004, smooth=True)

    # Central Aft Cabin Bulkhead Doorway Frame, Corrugated Door Leaf & Lever Handle (X in [-0.21, +0.21])
    c.box("Aft cabin door frame", (0.0, y_aft + .034, 1.060), (.440, .024, .950), "frame", .005)
    c.box("Aft cabin doorway recess", (0.0, y_aft + .041, 1.060), (.382, .010, .895), "doorway", .002)
    c.box("Aft Wellblech door leaf", (0.0, y_aft + .046, 1.060), (.368, .014, .878), "wellblech", .003)
    for hy_z in (0.74, 1.06, 1.38):
        c.box("Aft door hinge", (-0.188, y_aft + .053, hy_z), (.026, .016, .048), "steel", .002)
    c.box("Aft door latch escutcheon", (0.145, y_aft + .056, 1.045), (.038, .010, .095), "alloy", .002)
    c.rod("Aft door lever handle", (0.145, y_aft + .064, 1.045), (0.082, y_aft + .064, 1.045), .0072, "alloy", 12)
    c.box("Aft door porthole frame", (0.0, y_aft + .056, 1.345), (.175, .014, .175), "frame", .004)
    c.box("Aft door porthole glass", (0.0, y_aft + .058, 1.345), (.142, .006, .142), "doorway", .001)

    # Vertical Junkers riveted bulkhead stiffener channels & stowed flight log/fire-extinguisher on aft wall
    for bx in (-0.54, -0.34, 0.34, 0.54):
        z_max_s = min(1.56, hull_top_z(bx, y_aft + 0.036, hull_bvh, skin_bvh) - 0.065)
        ox_t = hull_outer_x(y_aft + 0.036, z_max_s, hull_bvh, skin_bvh) - 0.052
        if abs(bx) + 0.014 < ox_t and z_max_s > FLOOR_Z + 0.25:
            h_s = z_max_s - (FLOOR_Z + 0.02)
            zc_s = FLOOR_Z + 0.02 + 0.5 * h_s
            c.box("Aft bulkhead stiffener", (bx, y_aft + .038, zc_s), (.022, .018, h_s), "paint", .002)
    # Red Luftwaffe Tetra fire extinguisher clamped directly onto aft starboard bulkhead
    c.disk("Aft fire extinguisher body", (0.455, y_aft + .062, 0.860), .042, .240, "red", 20, (0, 0, 1))
    c.disk("Aft fire extinguisher valve", (0.455, y_aft + .062, 0.990), .018, .038, "brass", 16, (0, 0, 1))
    for cz_b in (0.790, 0.925):
        c.box("Fire extinguisher strap", (0.455, y_aft + .046, cz_b), (.092, .064, .016), "steel", 0.0)
    # Port aft leather map/flight-plan satchel mounted flush onto aft port bulkhead
    c.box("Aft map satchel", (-0.455, y_aft + .052, 0.920), (.210, .054, .250), "leather", .008, smooth=True)
    c.box("Aft map satchel flap", (-0.455, y_aft + .078, 1.015), (.205, .016, .062), "leather", .004, smooth=True)
    c.box("Aft map satchel buckle", (-0.455, y_aft + .082, 0.996), (.024, .012, .022), "brass", 0.0)

    # 5. Forward RLM 66 Anti-Glare Coaming Deck (Y = PANEL_Y .. 2.845)
    # Slopes cleanly from instrument panel top (Z ~ 1.215) forward to windscreen sill (Z ~ 0.985) so zero sky leaks!
    cowl_ys = [PANEL_Y + 0.004, 2.710, 2.755, 2.800, 2.845]
    cowl_rings = []
    n_cx = 17
    for cy in cowl_ys:
        t = (cy - (PANEL_Y + 0.004)) / (2.845 - (PANEL_Y + 0.004))
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            z_brow = 1.212 - 0.032 * (u * u)
            z_foot = 0.975 - 0.025 * (u * u)
            z_target = z_brow * (1.0 - t) + z_foot * t
            ox_c = hull_outer_x(cy, z_target, hull_bvh, skin_bvh) - 0.038
            x = u * min(0.585, ox_c)
            tz = hull_top_z(x, cy, hull_bvh, skin_bvh)
            z_p = min(z_target, tz - 0.028)
            row.append(_clamp_inside_hull(x, cy, z_p, hull_bvh, skin_bvh, margin=0.032))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "frame", thickness=0.006, smooth=True)

    # 6. Structural Junkers Ring Formers, Sidewall Longerons, Rivets & Conduits (Y = 1.70..2.80)
    # Use the same outer wall inset as the cockpit tub shell so every former, longeron, conduit & clamp seats flush!
    for side in (-1, 1):
        for yf in (1.76, 2.02, 2.28, 2.54, 2.76):
            z_top_r = min(_sill_z_at(yf) - 0.072, 1.08)
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.72, 0.88, z_top_r):
                ox = min(hull_outer_x(yf, z, hull_bvh, skin_bvh), 0.78)
                rib_pts.append(_clamp_inside_hull(side * max(0.50, ox - 0.048), yf, z, hull_bvh, skin_bvh, margin=0.052))
            c.tube("Fuselage ring former", rib_pts, .0084, "paint", 3)
            for px, _, pz in rib_pts[1:]:
                c.rivet("Former rivet", (px - side * .008, yf, pz), (-side, 0, .12), .0024, "fastener")

        for z_str in (0.940, 0.800, 0.660):
            str_pts = []
            for yf in (1.69, 1.94, 2.20, 2.46, 2.72, 2.83):
                ox = min(hull_outer_x(yf, z_str, hull_bvh, skin_bvh), 0.78)
                str_pts.append(_clamp_inside_hull(side * max(0.50, ox - 0.036), yf, z_str, hull_bvh, skin_bvh, margin=0.036))
            c.tube("Fuselage sidewall longeron", str_pts, .0068, "frame", 3)

        # Control cable & fuel/oxygen conduit runs along lower sidewall + clamp saddles seated into tub wall
        for j, mkey in enumerate(("rubber", "copper", "oxygen_blue" if side < 0 else "yellow")):
            pts = []
            zc = 0.618 + j * 0.019
            for yf in (1.70, 2.00, 2.30, 2.60, 2.82):
                ox = min(hull_outer_x(yf, zc, hull_bvh, skin_bvh), 0.78)
                pts.append(_clamp_inside_hull(side * (ox - 0.038), yf, zc, hull_bvh, skin_bvh, margin=0.036))
            c.tube("Sidewall control conduit", pts, .0054, mkey, 2)
        for yf in (1.88, 2.28, 2.64):
            ox = min(hull_outer_x(yf, 0.637, hull_bvh, skin_bvh), 0.78)
            c.box("Conduit clamp saddle", (side * (ox - 0.037), yf, 0.637), (.022, .016, .066), "steel", .002)

        # ICONIC JUNKERS 3D HORIZONTAL *WELLBLECH* CORRUGATED INTERIOR SIDEWALL PANELING (IL-2 ref ju52-3m/01, 02!)
        wb_ys = [1.70 + (2.74 - 1.70) * k / 14 for k in range(15)]
        def _wb_wall_x(yy: float, zz: float) -> float:
            ox_w = min(hull_outer_x(yy, zz, hull_bvh, skin_bvh), 0.78)
            return max(0.50, ox_w - 0.044)
        corrugated_sidewall_sheet(
            c, f"Sidewall Wellblech sheet {'R' if side > 0 else 'L'}",
            wb_ys, z_lo=0.66,
            z_hi_fn=lambda yy: min(_sill_z_at(yy) - 0.048, hull_top_z(side * 0.56, yy, hull_bvh, skin_bvh) - 0.056),
            side=side, x_wall_fn=_wb_wall_x, mat_key="wellblech", n_z=33, amp=0.0056,
        )

    # Iconic exposed braided port sidewall cable loom directly beneath the port window sill (IL-2 ref ju52-3m/02!)
    loom_port_pts = []
    for yl in (2.04, 2.20, 2.38, 2.54, 2.64):
        zl = min(_sill_z_at(yl) - 0.068, 1.07)
        ox_l = min(hull_outer_x(yl, zl, hull_bvh, skin_bvh), 0.76) - 0.056
        loom_port_pts.append((-ox_l, yl, zl))
    cable_loom(c, "Port sidewall braided loom", loom_port_pts, strands=4, r=.0028, mat_key="rubber",
               clip_every=2, clip_mat="steel")

    # 7. Stiffened Junkers Flight-Deck Floorboards, Channels & Ribbed Vulcanized Rubber Heel Mats
    floor_rings = []
    n_fy, n_fx = 15, 15
    for iy in range(n_fy):
        yf = AFT_BULKHEAD_Y + 0.01 + (FWD_FIREWALL_Y - 0.02 - AFT_BULKHEAD_Y) * iy / (n_fy - 1)
        ox = min(hull_outer_x(yf, FLOOR_Z, hull_bvh, skin_bvh), 0.75)
        w = max(0.62, ox - 0.040)
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, FLOOR_Z - 0.004 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("Ju52 flight deck floor pan", floor_rings, "paint", thickness=0.014, smooth=False)
    for x_rib in (-0.56, -0.34, -0.14, 0.14, 0.34, 0.56):
        c.box("Floor stiffener channel", (x_rib, 2.195, FLOOR_Z + .006), (.020, 1.03, .014), "frame", 0.0)

    # Center aisle + Dual Pilot/Co-Pilot Ribbed Rubber Heel Mats
    c.box("Center aisle rubber mat", (0.0, 2.02, FLOOR_Z + .010), (.240, .680, .008), "rubber", .002)
    for sx, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "CoPilot")):
        c.box(f"{sfx} rubber heel mat", (sx, 2.58, FLOOR_Z + .011), (.340, .440, .008), "rubber", .002)
        for j in range(9):
            c.box(f"{sfx} heel mat rib", (sx, 2.40 + j * .038, FLOOR_Z + .017),
                  (.310, .010, .005), "rubber", .0015)

    # 8. Side-by-Side Luftwaffe Transport Pilot & Co-Pilot Seats (Y = 2.00 -> headrest at Y = 1.85, 310 mm aft of PILOT_EYE!)
    _build_junkers_seat(c, PILOT_X, 2.000, FLOOR_Z, "Pilot")
    _build_junkers_seat(c, COPILOT_X, 2.000, FLOOR_Z, "CoPilot")

    # 9. Dual Cast Junkers Rudder Pedals with Heel Trays & Toe Straps (Port Pilot live-named RudderPedalL/R + Starboard Co-Pilot)
    _build_junkers_rudder_pedals(c, PILOT_X, 2.710, FLOOR_Z, primary=True)
    _build_junkers_rudder_pedals(c, COPILOT_X, 2.710, FLOOR_Z, primary=False)

    # 10. Dual Junkers Cast Control Columns & Curved Horn Yokes (`Stick` on port + linked Co-Pilot yoke on starboard!)
    c.tube("Dual control cross-shaft", [
        (PILOT_X, 2.435, FLOOR_Z + 0.048),
        (-0.248, 2.435, FLOOR_Z + 0.048),
        (-0.113, 2.435, FLOOR_Z + 0.048),
        (0.0, 2.435, FLOOR_Z + 0.048),
        (0.113, 2.435, FLOOR_Z + 0.048),
        (0.248, 2.435, FLOOR_Z + 0.048),
        (COPILOT_X, 2.435, FLOOR_Z + 0.048),
    ], .016, "steel", 3)
    for side_cs in (-1, 1):
        c.disk(f"Dual control shaft bushing {'R' if side_cs > 0 else 'L'}",
               (side_cs * 0.115, 2.435, FLOOR_Z + 0.048), .024, .014, "brass", 16, (1, 0, 0))
    _build_junkers_control_yoke(c, PILOT_X, 2.435, FLOOR_Z, primary=True)
    _build_junkers_control_yoke(c, COPILOT_X, 2.435, FLOOR_Z, primary=False)


def _build_junkers_seat(
    c: Ju52ShowcaseCockpit,
    x: float,
    y: float,
    floor: float,
    role: str,
) -> None:
    """Authentic Junkers Ju 52/3m tubular-frame & RLM 02 bucket transport seat with aviator leather pads & 4-point harness."""
    width = 0.365
    back_height = 0.440
    base_z = floor + 0.055
    c.box(f"{role} seat plinth", (x, y, floor + 0.028), (.390, .380, .054), "paint", .007)
    for s in (-1, 1):
        xx = x + s * width * 0.31
        c.box(f"{role} seat rail", (xx, y, base_z + 0.014), (.028, .35, .024), "steel", .004)
        c.box(f"{role} seat pedestal", (xx, y - 0.020, base_z + 0.056), (.036, .20, .078), "frame", .006)
    c.box(f"{role} seat pan", (x, y, base_z + 0.104), (width, .310, .042), "paint", .011)
    c.box(f"{role} seat cushion", (x, y + 0.010, base_z + 0.132), (width * 0.88, .265, .034),
          "leather", .014, smooth=True)
    for s in (-1, 1):
        c.box(f"{role} seat bolster", (x + s * width * 0.44, y - 0.005, base_z + 0.148),
              (.028, .270, .070), "frame", .008)
        c.box(f"{role} seat armrest", (x + s * width * 0.45, y - 0.005, base_z + 0.252),
              (.042, .215, .030), "leather", .010, smooth=True)
        c.box(f"{role} armrest bracket", (x + s * width * 0.44, y - 0.005, base_z + 0.198),
              (.028, .195, .112), "frame", .004)
    # RLM 02 backrest shell + light steel flak plate + pebbled aviator leather back & headrest
    c.box(f"{role} armoured seatback", (x, y - 0.148, base_z + 0.122 + back_height * 0.5),
          (width + 0.018, .018, back_height + 0.032), "armour_steel", .006, (0.10, 0, 0))
    c.box(f"{role} seat frame back", (x, y - 0.132, base_z + 0.120 + back_height * 0.5),
          (width, .026, back_height), "paint", .010, (0.10, 0, 0))
    c.box(f"{role} seat back pad", (x, y - 0.110, base_z + 0.128 + back_height * 0.5),
          (width * 0.86, .034, back_height * 0.86), "leather", .014, (0.10, 0, 0), smooth=True)
    sculpted_headrest(c, f"{role} headrest pad", x, y - 0.134, base_z + 0.146 + back_height,
                      .176, .046, .098, "leather", "fastener")
    for s in (-1, 1):
        c.rod(f"{role} headrest post", (x + s * 0.050, y - 0.144, base_z + 0.100 + back_height),
              (x + s * 0.050, y - 0.140, base_z + 0.150 + back_height), .0072, "steel", 10)
    # 4-point Luftwaffe webbing harness + quick-release steel buckle
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin(f"{role} shoulder harness", [[(u - .018, yy, zz), (u + .018, yy, zz)] for yy, zz in (
            (y - 0.142, base_z + 0.118 + back_height),
            (y - 0.102, base_z + 0.114 + back_height),
            (y - 0.092, base_z + 0.112 + back_height * 0.68),
            (y - 0.082, base_z + 0.110 + back_height * 0.36),
            (y + 0.028, base_z + 0.154),
            (y + 0.088, base_z + 0.154),
        )], "webbing", .003)
        c.box(f"{role} harness adjuster", (u, y - 0.084, base_z + 0.110 + back_height * 0.36),
              (.038, .026, .020), "steel", 0.0)
    c.skin(f"{role} lap harness", [[(xx, y - 0.012, zz), (xx, y + 0.024, zz)] for xx, zz in (
        (x - width * 0.45, base_z + 0.110),
        (x - width * 0.37, base_z + 0.152),
        (x + width * 0.37, base_z + 0.152),
        (x + width * 0.45, base_z + 0.110),
    )], "webbing", .003)
    c.disk(f"{role} harness buckle", (x, y + 0.010, base_z + 0.150), .026, .014, "steel", 16, (0, 0, 1))


def _build_junkers_rudder_pedals(c: Ju52ShowcaseCockpit, sx: float, py: float, floor: float, primary: bool) -> None:
    """Twin cast Junkers Duralumin rudder pedals with heel trays & toe straps."""
    pfx = "" if primary else "CoPilot "
    c.rod(f"{pfx}Rudder torque crossbar", (sx - 0.165, py + 0.065, floor + 0.022),
          (sx + 0.165, py + 0.065, floor + 0.022), .011, "steel", 14)
    for s, slbl in ((-1, "L"), (1, "R")):
        px = sx + s * 0.110
        c.box(f"{pfx}Rudder pillow block {slbl}", (sx + s * 0.158, py + 0.065, floor + 0.022),
              (.024, .036, .030), "frame", .003)
        c.rod(f"{pfx}Rudder pedal arm {slbl}", (px, py + 0.065, floor + 0.022),
              (px, py, floor + 0.150), .010, "steel", 14)
        c.rod(f"{pfx}Rudder brake link {slbl}", (px + s * 0.020, py + 0.065, floor + 0.022),
              (px + s * 0.020, py + 0.008, floor + 0.136), .0058, "brass", 10)
        ped_before = set(c.group.objects)
        plate_name = f"RudderPedal{slbl}" if primary else f"CoPilot RudderPedal{slbl}"
        c.plate(plate_name, [
            (px - 0.046, floor + 0.104), (px + 0.046, floor + 0.104),
            (px + 0.050, floor + 0.148), (px + 0.038, floor + 0.228),
            (px - 0.038, floor + 0.228), (px - 0.050, floor + 0.148),
        ], py, .015, "alloy", .004)
        c.box(f"{pfx}Rudder heel tray {slbl}", (px, py - 0.040, floor + 0.104), (.094, .084, .013), "alloy", .003)
        for i in range(5):
            c.box(f"{pfx}Rudder pedal rib {slbl}", (px, py - 0.004, floor + 0.122 + i * .022),
                  (.070, .011, .0045), "frame", .0015)
        strap_pts = [
            (px - 0.042, py - 0.004, floor + 0.178),
            (px - 0.030, py - 0.034, floor + 0.186),
            (px, py - 0.046, floor + 0.190),
            (px + 0.030, py - 0.034, floor + 0.186),
            (px + 0.042, py - 0.004, floor + 0.178),
        ]
        c.tube(f"{pfx}Rudder toe strap {slbl}", strap_pts, .0048, "leather", 2)
        if primary:
            anim_ped = "RudderPedalLeft" if slbl == "L" else "RudderPedalRight"
            c.animated_specs.append((anim_ped, [o for o in c.group.objects if o not in ped_before],
                                     (px, py + 0.065, floor + 0.022), None))


def _build_junkers_control_yoke(c: Ju52ShowcaseCockpit, yx: float, yy: float, floor: float, primary: bool) -> None:
    """Authentic Junkers Ju 52/3m cast Duralumin control column & curved leather-grip horn yoke."""
    pfx = "" if primary else "CoPilot "
    c.box(f"{pfx}Junkers column gimbal", (yx, yy, floor + 0.048), (.124, .124, .074), "frame", .008)
    c.disk(f"{pfx}Junkers column collar", (yx, yy, floor + 0.086), .048, .013, "steel", 20, (0, 0, 1))
    n_rad, n_rings = 20, 12
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = floor + 0.088 + 0.082 * t
        r = (0.042 - 0.014 * t) + 0.0048 * math.sin(t * math.pi * 6.0)
        boot_rings.append([(yx + r * math.cos(math.tau * j / n_rad),
                            yy + r * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.mesh(
        f"{pfx}Junkers column rubber gaiter",
        [p for ring in boot_rings for p in ring],
        [(i * n_rad + j, i * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + j)
         for i in range(n_rings - 1) for j in range(n_rad)],
        "rubber",
        smooth=True,
    )
    col_before = set(c.group.objects)
    top_y = yy - 0.068
    top_z = floor + 0.482  # Z = 1.052 -> tall column & 210 deg horn-wood yoke matching IL-2 ju52-3m/02!
    col_name = "Stick" if primary else "CoPilot Stick"
    c.tube(col_name, [
        (yx, yy, floor + 0.094),
        (yx, yy - 0.016, floor + 0.220),
        (yx, yy - 0.042, floor + 0.350),
        (yx, top_y, top_z),
    ], .022, "paint", 3)
    # Stepped cast-RLM 02 hub dome + brushed aluminum 3-spoke flange & boss (IL-2 ju52-3m/02, 03)
    lathe(c, f"{pfx}Junkers yoke dome", (yx, top_y + 0.008, top_z), (0, 1, 0), [
        (.014, -.030), (.028, -.026), (.033, -.006), (.031, .020), (.022, .036), (.012, .040),
    ], "paint", 28, smooth=True)
    c.disk(f"{pfx}Junkers hub boss", (yx, top_y - 0.038, top_z), .028, .014, "alloy", 24, (0, 1, 0))
    c.disk(f"{pfx}Junkers hub cap", (yx, top_y - 0.047, top_z), .016, .006, "black", 18, (0, 1, 0))
    for ang_h in (30, 150, 270):
        rh = math.radians(ang_h)
        c.rivet(f"{pfx}Junkers hub rivet", (yx + .022 * math.cos(rh), top_y - .046, top_z + .022 * math.sin(rh)),
                (0, -1, 0), .0020, "fastener")

    # Iconic 210-degree deep U-loop Warm-Wood Ju 52 Dual Control Wheel with wide 3-spoke Y-arms
    wy = top_y - 0.034
    horn_pts = []
    for k in range(37):
        ang = math.radians(-195.0 + 210.0 * k / 36.0)
        hx = yx + 0.154 * math.cos(ang)
        hz = top_z + 0.044 + 0.120 * math.sin(ang)
        horn_pts.append((hx, wy, hz))
    c.tube(f"{pfx}Junkers horn-wood yoke rim", horn_pts, .0155, "wood_rim", 5)
    for idx_tip, tip_p in ((0, horn_pts[0]), (-1, horn_pts[-1])):
        c.knob_sculpted(f"{pfx}Junkers horn tip", tip_p[0], tip_p[1], tip_p[2],
                        .0142, .0142, .0142, "wood_rim")
    # Wide cast-aluminum 3-spoke Y-arms meeting upper horn loop around +-15 deg
    rounded_strut(c, f"{pfx}Junkers spoke bottom", (yx, wy + 0.005, top_z - 0.014),
                  (yx, wy, top_z - 0.072), .018, .011, "alloy", up=(0, -1, 0))
    for side in (-1, 1):
        p_rim = (yx + side * 0.148, wy, top_z + 0.074)
        rounded_strut(c, f"{pfx}Junkers yoke spoke {'R' if side > 0 else 'L'}",
                      (yx + side * 0.020, wy + 0.006, top_z + 0.004),
                      p_rim, .018, .011, "alloy", up=(0, -1, 0))
        c.rivet(f"{pfx}Junkers spoke rivet {'R' if side > 0 else 'L'}",
                (p_rim[0], wy - 0.014, p_rim[2]), (0, -1, 0), .0028, "brass")
    # Wheel-brake / intercom thumb button on port horn
    if primary:
        c.disk("Yoke intercom button bezel", (horn_pts[0][0], wy - 0.005, horn_pts[0][2] + 0.011), .007, .006, "brass", 14, (0, 0, 1))
        c.disk("Yoke intercom button", (horn_pts[0][0], wy - 0.005, horn_pts[0][2] + 0.014), .005, .006, "red", 14, (0, 0, 1))
        c.animated_specs.append(("ControlColumn", [o for o in c.group.objects if o not in col_before],
                                 (yx, yy, floor + 0.088), None))


# ---------------------------------------------------------------------------
# Stepped Multi-Pane Ju 52/3m Greenhouse Glazing (`ArmourPane`, `HoodPane`,
# `ArmourEdge`), Internal RLM 66 Framing (`Inner *`), Sliding Side Window
# Divider Rails, Flush Sill Fairings & Eye Reference
# ---------------------------------------------------------------------------


def build_canopy(c: Ju52ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]
    glass_bvh = ext["glass_bvh"]
    panes = ext["panes"]

    def inset_pt(p: Vector, amount: float = 0.0045) -> Vector:
        ctr = Vector((0.0, min(2.55, max(1.75, p.y)), 1.05))
        rad = p - ctr
        if rad.length > 0.02:
            return ctr + rad * ((rad.length - amount) / rad.length)
        return p.copy()

    def _subdivide_poly(pts: list[Vector], step: float = 0.050) -> list[tuple[float, float, float]]:
        out = []
        for a, b in zip(pts, pts[1:]):
            n = max(2, math.ceil((b - a).length / step))
            out.extend(a.lerp(b, k / n) for k in range(n))
        out.append(pts[-1])
        return [tuple(v) for v in out]

    armour_verts: list[tuple[float, float, float]] = []
    armour_faces: list[tuple[int, ...]] = []
    hood_verts: list[tuple[float, float, float]] = []
    hood_faces: list[tuple[int, ...]] = []

    front_side_inset: dict[int, list[Vector]] = {}
    side_fwd_inset: dict[int, list[Vector]] = {}
    inset_panes: list[tuple[dict, list[Vector]]] = []

    for pane in panes:
        in_vs = [inset_pt(v, 0.0045) for v in pane["verts"]]
        inset_panes.append((pane, in_vs))
        if pane["kind"] in ("front_center", "front_side"):
            if pane["kind"] == "front_side":
                front_side_inset[pane["side"]] = in_vs
            base = len(armour_verts)
            armour_verts.extend(tuple(v) for v in in_vs)
            armour_faces.extend(tuple(base + idx for idx in f) for f in pane["faces"])
        else:
            if pane["kind"] == "side_fwd":
                side_fwd_inset[pane["side"]] = in_vs
            base = len(hood_verts)
            hood_verts.extend(tuple(v) for v in in_vs)
            hood_faces.extend(tuple(base + idx for idx in f) for f in pane["faces"])

    # Exact 0.00 mm mount seam bridging ArmourPane <-> HoodPane at port & starboard A-pillars
    for side in (-1, 1):
        fs_vs = front_side_inset[side]
        sf_vs = side_fwd_inset[side]
        best_pair = min(
            ((a, b) for a in fs_vs for b in sf_vs),
            key=lambda ab: (ab[0] - ab[1]).length,
        )
        a_v, b_v = best_pair
        b2_v = min((v for v in sf_vs if (v - b_v).length > 0.015), key=lambda v: (v - a_v).length)
        base = len(hood_verts)
        hood_verts.extend([tuple(a_v), tuple(b_v), tuple(b2_v)])
        hood_faces.append((base, base + 1, base + 2))

    c.live.append(c.mesh("ArmourPane", armour_verts, armour_faces, "glass", smooth=False))
    c.live.append(c.mesh("HoodPane", hood_verts, hood_faces, "glass", smooth=False))

    # Laminated green optical glass border (`ArmourEdge`) along all 3 front windscreen panes
    edge_verts: list[tuple[float, float, float]] = []
    edge_faces: list[tuple[int, int, int, int]] = []
    for pane, in_vs in inset_panes:
        if pane["kind"] not in ("front_center", "front_side"):
            continue
        loop = _ordered_boundary_loop(in_vs, pane["faces"])
        if len(loop) < 3:
            continue
        e_ctr = sum(loop, Vector()) / len(loop)
        inner_loop = [p + (e_ctr - p).normalized() * 0.013 for p in loop]
        ne = len(loop)
        base = len(edge_verts)
        edge_verts.extend([tuple(p) for p in loop] + [tuple(p) for p in inner_loop])
        edge_faces.extend([(base + i, base + (i + 1) % ne, base + (i + 1) % ne + ne, base + i + ne) for i in range(ne)])
    c.live.append(c.mesh("ArmourEdge", edge_verts, edge_faces, "armour_edge", smooth=False))

    # 2. Internal RLM 66 Multi-Pane Greenhouse Framing (`Inner *`)
    # Slim Junkers structural channel: width 21 mm <= 45 mm, depth 17 mm <= 35 mm, hugs ExteriorGlass ~4.5 mm!
    bow_prof = [
        (-0.0102, 0.0000), (0.0102, 0.0000),
        (0.0110, 0.0036), (0.0100, 0.0114),
        (0.0068, 0.0144), (0.0052, 0.0175),
        (-0.0052, 0.0175), (-0.0068, 0.0144),
        (-0.0100, 0.0114), (-0.0110, 0.0036),
    ]
    rail_prof = [
        (-0.0088, 0.000), (0.0088, 0.000),
        (0.0098, 0.0036), (0.0088, 0.0120),
        (0.0056, 0.0150), (-0.0056, 0.0150),
        (-0.0088, 0.0120), (-0.0098, 0.0036),
    ]

    shadows = []
    seen_segs: list[tuple[Vector, Vector]] = []

    def _is_duplicate_seg(a: Vector, b: Vector) -> bool:
        for pa, pb in seen_segs:
            if ((a - pa).length < 0.025 and (b - pb).length < 0.025) or (
                (a - pb).length < 0.025 and (b - pa).length < 0.025
            ):
                return True
        return False

    for p_idx, (pane, in_vs) in enumerate(inset_panes):
        loop = _ordered_boundary_loop(in_vs, pane["faces"])
        sides = _split_loop_into_sides(loop, corner_deg=35.0)
        side_tag = "C" if pane["side"] == 0 else ("L" if pane["side"] < 0 else "R")
        prof_use = bow_prof if pane["kind"].startswith("front") else rail_prof
        for s_idx, seg in enumerate(sides):
            if len(seg) < 2 or (seg[-1] - seg[0]).length < 0.020:
                continue
            if _is_duplicate_seg(seg[0], seg[-1]):
                continue
            seen_segs.append((seg[0], seg[-1]))
            pts = _subdivide_poly(seg, step=0.048)
            nm = f"Inner {pane['kind']}_{side_tag}_{s_idx}"
            c.swept_section(
                nm, pts, prof_use,
                lambda p: (Vector((0.0, min(2.55, max(1.75, p.y)), 1.05)) - p).normalized(),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            shadows.append(c.tube(f"Canopy shadow {p_idx}_{s_idx}", pts, .0058, "frame", 2))
            if pane["kind"].startswith("front") and len(pts) >= 4:
                p_mid = Vector(pts[len(pts) // 2])
                if 2.60 <= p_mid.y <= 2.86:
                    in_n = (Vector((0.0, 2.40, 1.05)) - p_mid).normalized()
                    p_sc = p_mid + in_n * 0.021
                    ox_sc = hull_outer_x(p_sc.y, p_sc.z, hull_bvh, skin_bvh)
                    tz_sc = hull_top_z(p_sc.x, p_sc.y, hull_bvh, skin_bvh)
                    if abs(p_sc.x) < ox_sc - 0.016 and p_sc.z < tz_sc - 0.016:
                        c.screw(tuple(p_sc), .0024, tuple(in_n))
            if pane["kind"].startswith("front") and len(pts) >= 4:
                rivet_frame_strip(c, f"Greenhouse rivet {p_idx}_{s_idx}", pts,
                                  lambda p: (Vector((0.0, 2.40, 1.05)) - p).normalized(),
                                  step=0.072, offset=0.0155, mat_key="fastener")

    # Riveted triangular corner gussets anchored cleanly to the actual inner A-pillar header vertices
    for side_g, stag in ((-1, "L"), (1, "R")):
        fs_vs = front_side_inset[side_g]
        p_cor = max(fs_vs, key=lambda v: v.z + abs(v.x) * 0.25)
        in_g = Vector((-side_g * 0.65, -0.50, -0.57)).normalized()
        corner_gusset(c, f"Windscreen upper gusset {stag}", p_cor,
                      (-side_g, 0.0, 0.02), (side_g * 0.04, 0.36, -0.93),
                      0.068, 0.068, in_g, mat_key="frame", flange_mat="flange",
                      fastener_mat="fastener", inward_shift=0.012)
    # Iconic Ju 52/3m overhead curved steel cockpit grab / window-latch bar across front header (IL-2 ju52-3m/01!)
    grab_pts = [
        (-0.460, 2.565, 1.486), (-0.340, 2.548, 1.462),
        (-0.140, 2.542, 1.454), (0.140, 2.542, 1.454),
        (0.340, 2.548, 1.462), (0.460, 2.565, 1.486),
    ]
    c.tube("Overhead windscreen grab bar", grab_pts, .0068, "paint", 3)
    for gx_b in (-0.340, 0.0, 0.340):
        c.rod("Overhead grab bracket", (gx_b, 2.544, 1.456), (gx_b, 2.568, 1.498), .0052, "frame", 10)

    # Iconic Ju 52/3m Sliding Side Window Horizontal Divider Rails & Latches (derived from raised SideGlass-1F)
    for side, side_tag in ((-1, "L"), (1, "R")):
        sf_vs = side_fwd_inset[side]
        fwd_vs = [v for v in sf_vs if v.y > 2.45]
        aft_vs = [v for v in sf_vs if v.y <= 2.45]
        a_bot = min(fwd_vs, key=lambda v: v.z)
        a_top = max(fwd_vs, key=lambda v: v.z)
        m_bot = min(aft_vs, key=lambda v: v.z)
        m_top = max(aft_vs, key=lambda v: v.z)
        p_fwd = a_bot.lerp(a_top, 0.34)
        p_aft = m_bot.lerp(m_top, 0.34)
        # Keep straight rail cleanly planar along SideGlass-1F so PCA depth stays ~11 mm << 35 mm!
        p_mid_sl = p_fwd.lerp(p_aft, 0.5)
        for seg_idx, (sa, sb) in enumerate(((p_fwd, p_mid_sl), (p_mid_sl, p_aft))):
            pts_sl = _subdivide_poly([sa, sb], step=0.055)
            c.swept_section(
                f"Inner side_slide_rail_{side_tag}_{seg_idx}", pts_sl,
                [(-0.0055, 0.0), (0.0055, 0.0), (0.0055, 0.0095), (-0.0055, 0.0095)],
                lambda p: Vector((-side, 0.0, 0.0)),
                "frame", split_deg=30.0,
            )
        # Machined sliding window latch assembly mounted flush on the horizontal divider rail
        p_latch = p_fwd.lerp(p_aft, 0.52) + Vector((-side * 0.014, 0.0, 0.0))
        overhead_latch_assembly(c, f"Side window latch {side_tag}",
                                p_latch, (-side, 0.0, 0.15), (0.0, -1.0, 0.25),
                                mat_base="steel", mat_handle="alloy", mat_knob="black")

    # 3. Flush Watertight Canopy Sill Fairing Skirts & Rubber Weather Seals (inset cleanly below raised sill)
    sill_ys = [2.780, 2.660, 2.480, 2.280, 2.120, 1.880, 1.665]
    for side, side_tag in ((-1, "L"), (1, "R")):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            if sy <= 2.12:
                t = max(0.0, min(1.0, (2.12 - sy) / (2.12 - 1.58)))
                z_ledge = 1.207 + (1.664 - 1.207) * t
            else:
                t = max(0.0, min(1.0, (sy - 2.12) / (2.78 - 2.12)))
                z_ledge = 1.207 + (1.155 - 1.207) * t
            z_ledge = min(z_ledge - 0.010, hull_top_z(side * 0.56, sy, hull_bvh, skin_bvh) - 0.044)
            ox_l = min(
                hull_outer_x(sy, z_ledge, hull_bvh, skin_bvh),
                hull_outer_x(sy, z_ledge - 0.018, hull_bvh, skin_bvh),
                0.76,
            )
            x_out = ox_l - 0.046
            x_mid = x_out - 0.032
            z_sh = z_ledge - 0.022
            ox_sh = min(hull_outer_x(sy, z_sh, hull_bvh, skin_bvh), 0.76)
            x_in = min(x_mid, max(0.48, ox_sh - 0.046))
            z_bot = z_ledge - 0.140
            ox_b = min(hull_outer_x(sy, z_bot, hull_bvh, skin_bvh), 0.76)
            x_drop = max(0.50, ox_b - 0.046)
            s_out.append(_clamp_inside_hull(side * x_out, sy, z_ledge, hull_bvh, skin_bvh, margin=0.038))
            s_mid.append(_clamp_inside_hull(side * x_mid, sy, z_ledge, hull_bvh, skin_bvh, margin=0.038))
            s_in.append(_clamp_inside_hull(side * x_in, sy, z_sh, hull_bvh, skin_bvh, margin=0.038))
            s_drop.append(_clamp_inside_hull(side * x_drop, sy, z_bot, hull_bvh, skin_bvh, margin=0.038))
        rows_s = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {side_tag}", rows_s, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys[1:]:
            if sy <= 2.12:
                t = max(0.0, min(1.0, (2.12 - sy) / (2.12 - 1.58)))
                zp = 1.202 + (1.664 - 1.207) * t
            else:
                t = max(0.0, min(1.0, (sy - 2.12) / (2.78 - 2.12)))
                zp = 1.202 + (1.155 - 1.207) * t
            zp = min(zp, hull_top_z(side * 0.56, sy, hull_bvh, skin_bvh) - 0.042)
            ox_p = min(hull_outer_x(sy, zp, hull_bvh, skin_bvh), 0.76)
            pad_pts.append(_clamp_inside_hull(side * (ox_p - 0.050), sy, zp, hull_bvh, skin_bvh, margin=0.042))
        c.tube(f"Canopy sill seal rail {side_tag}", pad_pts, .0048, "rubber", 3)

    # 4. Unarmed Transport: NO Forward Reflector Gunsight!
    # Tiny 12x12 mm hidden eye-line reference quad flush on inner port windscreen along
    # PILOT_EYE (+Y), hidden at runtime (`reflector.Visible = false`) in FighterCockpit.cs!
    hit_g, _, _, _ = glass_bvh.ray_cast(Vector(PILOT_EYE), Vector((0.0, 1.0, 0.0)), 2.0)
    y_ref = (float(hit_g.y) - 0.006) if hit_g is not None else 2.718
    rw = 0.006
    sx, sz = PILOT_EYE[0], PILOT_EYE[2]
    c.pane("ReflectorPane", [
        (sx - rw, y_ref, sz - rw),
        (sx + rw, y_ref, sz - rw),
        (sx + rw, y_ref, sz + rw),
        (sx - rw, y_ref, sz + rw),
    ])

    sh_can = join_cockpit_meshes("CabinShadowCanopy", shadows, c.group)
    sh_can.data.name = "CabinShadowCanopy"
    c.live.append(sh_can)


# ---------------------------------------------------------------------------
# Luftwaffe Matte-Black Crinkle Gerätebrett Instrument Panel, Shock-Mounted
# Blind-Flying 6-Pack, Central 3×4 BMW 132A-3 Trimotor Engine Gauge Matrix,
# Undercarriage/Flap Indicator Cluster, 3-Axis Trim Pod, Starboard Co-Pilot
# Systems Bank, Center Führerkompass & Overhead Switch Eyebrow
# ---------------------------------------------------------------------------


def build_panel(c: Ju52ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # 1. Wide Arched RLM 02 Main Instrument Board (X in [-ox_sill, +ox_sill], Z up to 1.244 m crown)
    # Reaches flush to the raised SideGlass-1F/Windsill corners (Z = 1.155 m) so ZERO exterior ocean gap shows!
    y_pb = PANEL_Y + 0.022
    ox_p0 = min(0.680, hull_outer_x(y_pb, 0.935, hull_bvh, skin_bvh) - 0.042)
    ox_p1 = min(0.630, hull_outer_x(y_pb, 1.060, hull_bvh, skin_bvh) - 0.040)
    ox_sill = min(0.595, hull_outer_x(y_pb, 1.148, hull_bvh, skin_bvh) - 0.038)
    pilot_outline = [
        (-ox_p0, 0.935), (-0.115, 0.935), (-0.115, 1.238),
        (-0.310, 1.228), (-0.500, 1.192), (-ox_sill, 1.154), (-ox_p1, 1.060),
    ]
    c.plate("Pilot instrument board backing", pilot_outline, PANEL_Y, .022, "paint", .004)
    p_face = c.mesh("Pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in pilot_outline],
                    [tuple(range(len(pilot_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    # Center BMW 132A-3 Engine Bank & Starboard Co-Pilot Instrument Board (RLM 02 `panel` front face)
    stbd_outline = [
        (-0.117, 0.935), (ox_p0, 0.935), (ox_p1, 1.060),
        (ox_sill, 1.154), (0.500, 1.192), (0.310, 1.228), (0.040, 1.244), (-0.117, 1.238),
    ]
    c.plate("Trimotor instrument board backing", stbd_outline, PANEL_Y, .022, "paint", .004)
    s_face = c.mesh("Trimotor instrument board face", [(x, PANEL_Y - .002, z) for x, z in stbd_outline],
                    [tuple(range(len(stbd_outline)))], "panel_stbd")
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    # Lower side closing bulkhead wings sealing between outboard panel edge and tub sidewalls below Z = 0.94
    for side_k, stag in ((-1, "L"), (1, "R")):
        ox_lo = min(0.73, hull_outer_x(PANEL_Y + 0.02, 0.72, hull_bvh, skin_bvh) - 0.044)
        c.plate(f"Panel side closing gusset {stag}", [
            (side_k * 0.48, FLOOR_Z + 0.02), (side_k * ox_lo, FLOOR_Z + 0.02),
            (side_k * ox_p0, 0.942), (side_k * 0.48, 0.942),
        ], PANEL_Y + 0.014, .016, "paint", .002)

    # Flared RLM 02 Sheet-Metal Anti-Glare Visor Hood (`Leuchtrahmen`, Fig. 22 item 24 — no bulky leather roll!)
    brow_pts = [
        (-ox_sill, 1.156), (-0.500, 1.196), (-0.310, 1.232), (-0.115, 1.242),
        (0.040, 1.248), (0.310, 1.232), (0.500, 1.196), (ox_sill, 1.156),
    ]
    visor_front = [(x, PANEL_Y - .036, z - .002) for x, z in brow_pts]
    visor_crown = [(x, PANEL_Y - .014, z + .012) for x, z in brow_pts]
    visor_back = [(x, PANEL_Y + .024, z + .004) for x, z in brow_pts]
    c.skin("Glare shield visor hood", [visor_front, visor_crown, visor_back], "paint", thickness=0.004, smooth=True)
    c.tube("Glare shield visor bead", [(x, PANEL_Y - .036, z - .002) for x, z in brow_pts], .0045, "frame", 3)

    # Tapered sheet-metal panel stanchion fairings anchoring board to floor
    for sx_s, stag in ((-0.500, "PortOut"), (-0.140, "PortIn"), (0.140, "StbdIn"), (0.500, "StbdOut")):
        fairing_gusset_web(
            c, f"Panel stanchion web {stag}",
            (sx_s - 0.022, PANEL_Y + .018, 0.955), (sx_s + 0.022, PANEL_Y + .018, 0.955),
            (sx_s + 0.018, PANEL_Y + .018, FLOOR_Z + 0.015), (sx_s - 0.018, PANEL_Y + .018, FLOOR_Z + 0.015),
            thickness=0.009, mat_key="paint", flange_mat="frame", fastener_mat="fastener",
            holes=2, rivets=3, face_hint=(0, -1, 0),
        )
    c.box("Port lower switch apron", (-0.340, PANEL_Y + .012, 0.910), (.400, .020, .058),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))
    # Compact lower-port magneto/ignition & master switches (replaced overhead hanging brick!)
    c.placard_front("AusEin", -0.250, PANEL_Y - .004, 0.916, 0.148, 0.0217, tilt_deg=-12.0)
    for k in range(6):
        mx = -0.315 + k * 0.025
        c.disk("Port switch nut", (mx, PANEL_Y - .006, 0.892), .0040, .004, "steel", 12)
        c.rod("Port switch toggle", (mx, PANEL_Y - .008, 0.892),
              (mx, PANEL_Y - .020, 0.898 if k % 2 == 0 else 0.886), .0018, "alloy", 10)

    # 2. Port Pilot Flight & Navigation Group (Betriebsanleitung Fig. 22 items 1-10, 0 overlaps, matte black bezels)
    def _rect_indicator(cname: str, cx: float, cz: float, w: float, h: float, tile_k: str) -> None:
        c.box(f"{cname} housing", (cx, PANEL_Y - .004, cz), (w + .008, .012, h + .008), "black", .002)
        hw, hh = w * 0.5, h * 0.5
        qd = c.card(f"{cname} card", [
            (cx - hw, PANEL_Y - .0105, cz - hh), (cx + hw, PANEL_Y - .0105, cz - hh),
            (cx + hw, PANEL_Y - .0105, cz + hh), (cx - hw, PANEL_Y - .0105, cz + hh),
        ], [(0, 1, 2, 3)], "dial")
        du = 0.78
        dv = du * (h / w)
        u0, u1 = 0.5 - 0.5 * du, 0.5 + 0.5 * du
        v0, v1 = 0.5 - 0.5 * dv, 0.5 + 0.5 * dv
        set_card_uvs(qd, lambda vi: c.uv(tile_k, *((u0, v0), (u1, v0), (u1, v1), (u0, v1))[vi]))
        c.atlas_objects.add(qd)
        c.covers.append(c.mesh(f"{cname} glass", [
            (cx - hw, PANEL_Y - .0125, cz - hh), (cx + hw, PANEL_Y - .0125, cz - hh),
            (cx + hw, PANEL_Y - .0125, cz + hh), (cx - hw, PANEL_Y - .0125, cz + hh),
        ], [(0, 1, 2, 3)], "glass"))

    _rect_indicator("Duesenschauzeichen", -0.492, 1.152, 0.064, 0.026, "Duesenschauzeichen")
    _rect_indicator("Kurszeiger", -0.402, 1.170, 0.072, 0.028, "Kurszeiger")

    # Square-cased Siemens Kursgeber (Fig. 22 item 7)
    c.box("Siemens Kursgeber housing", (-0.220, PANEL_Y - .005, 1.044), (.068, .014, .068), "subpanel", .003)

    pilot_dials = (
        ("Clock", -0.310, 1.186, 0.024, None, "black"),
        ("Airspeed", -0.492, 1.094, 0.030, "needle", "black"),
        ("TurnBank", -0.402, 1.106, 0.030, None, "black"),
        ("Horizon", -0.310, 1.112, 0.034, "horizon", "black"),
        ("Climb", -0.220, 1.126, 0.029, "needle", "black"),
        ("FineAltitude", -0.492, 1.018, 0.030, None, "black"),
        ("Altitude", -0.402, 1.018, 0.031, None, "black"),
        ("Kursgeber", -0.220, 1.044, 0.028, None, "black"),
    )
    for name, ix, iz, ir, action, fmat in pilot_dials:
        y_d = PANEL_Y - .004 if name == "Kursgeber" else PANEL_Y - .002
        c.instrument(name, ix, y_d, iz, ir, action, flange_mat=fmat)

    # Dual Metric Luftwaffe Altimeter Needles (100 m main + km inset)
    c.face("Altimeter thousands inset", (-0.402, PANEL_Y - .009, 1.006), 0.0096, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.402, PANEL_Y - .0125, 1.006), 0.0088, .0008)
    c.needle("NeedleAltitude", (-0.402, PANEL_Y - .0145, 1.018), 0.027, .0014)
    c.disk("Altimeter center cap", (-0.402, PANEL_Y - .016, 1.018), .0030, .002, "black", 14)

    # Live SlipBall in Wendezeiger Turn & Slip inclinometer
    c.live.append(c.disk("SlipBall", (-0.402, PANEL_Y - .017, 1.094), .0032, .005, "ink", 18))

    # Yellow Junkers Ju 52/3m G6+HU Limits placard + flush 3-Axis Trim Strip (no dangling lower pod or bogus gear lamps!)
    c.placard_front("Limits", -0.270, PANEL_Y - .005, 0.960, 0.190, 0.020)
    for tname, tx in (("PitchTrim", -0.525), ("RollTrim", -0.475), ("YawTrim", -0.425)):
        c.instrument(tname, tx, PANEL_Y - .002, 0.958, 0.0155, "needle", flange_mat="frame")

    # 3. CENTRAL 3× BMW 132A-3 TRIMOTOR ENGINE MATRIX (all Z >= 1.072 -> cleanly ABOVE throttle balls!)
    for idx_e, (ex, ez) in enumerate(((-0.042, 1.196), (0.036, 1.202), (0.114, 1.196)), start=1):
        c.instrument(f"Rpm{idx_e}", ex, PANEL_Y - .002, ez, 0.024, "needle", tile=f"Rpm{idx_e}",
                     flange_mat="black", code_mat="red")

    upper_eng = (
        ("OilTemp1", -0.098, "OilTemp1", "needle", "oxide"),
        ("OilTemp2", -0.040, "OilTemp2", "needle", "oxide"),
        ("OilTemp3", 0.018, "OilTemp3", "needle", "oxide"),
        ("OilPressure", 0.076, "OilPressure", None, "oxide"),
        ("OilPressureR", 0.134, "OilPressure", None, "oxide"),
        ("FuelPressure", 0.192, "FuelPressure", None, "yellow"),
    )
    for name, gx, tile_k, act, code_mat in upper_eng:
        c.instrument(name, gx, PANEL_Y - .002, 1.132, 0.020, act, tile=tile_k,
                     flange_mat="black", code_mat=code_mat)

    lower_eng = (
        ("BrakeAir", -0.098, "BrakeAir", "black"),
        ("BrakeLR", -0.040, "BrakeLR", "black"),
        ("FuelPressureL", 0.018, "FuelPressure", "yellow"),
        ("FuelPressureC", 0.076, "FuelPressure", "yellow"),
        ("FuelPressureR", 0.134, "FuelPressure", "yellow"),
        ("FireExt", 0.192, "FireExt", "red"),
    )
    for name, gx, tile_k, code_mat in lower_eng:
        c.instrument(name, gx, PANEL_Y - .002, 1.072, 0.020, None, tile=tile_k,
                     flange_mat="black", code_mat=code_mat)

    # Narrow central instrument divider beads
    c.box("Engine matrix divider L", (-0.128, PANEL_Y - .003, 1.112), (.005, .006, .185), "frame", .001)
    c.box("Engine matrix divider R", (0.222, PANEL_Y - .003, 1.112), (.005, .006, .185), "frame", .001)

    # 4. Starboard Co-Pilot Fig. 22 Section: OAT + switch, duplicate flight dials & bolted Abdeckbleche (no FuelQty!)
    c.instrument("OutsideAirTemp", 0.272, PANEL_Y - .002, 1.160, 0.023, None, tile="OutsideAirTemp", flange_mat="black")
    c.placard_front("Thermometer", 0.272, PANEL_Y - .004, 1.118, 0.068, 0.019)
    c.disk("OAT rotary switch", (0.272, PANEL_Y - .009, 1.086), .010, .012, "black", 16)

    _rect_indicator("StbdKurszeiger", 0.432, 1.166, 0.064, 0.026, "Kurszeiger")
    stbd_dials = (
        ("StbdClimb", 0.352, 1.134, 0.028, None, "Climb", "black"),
        ("StbdAirspeed", 0.514, 1.124, 0.029, None, "Airspeed", "black"),
        ("StbdFineAltitude", 0.365, 1.052, 0.029, None, "FineAltitude", "black"),
        ("StbdAltitude", 0.478, 1.052, 0.029, None, "Altitude", "black"),
    )
    for name, ix, iz, ir, action, tile_k, fmat in stbd_dials:
        c.instrument(name, ix, PANEL_Y - .002, iz, ir, action, tile=tile_k, flange_mat=fmat)

    # Bolted Abdeckblech blanking plates on lower co-pilot wing (Fig. 22 item 23)
    for cx_p in (0.310, 0.455):
        c.box("CoPilot Abdeckblech plate", (cx_p, PANEL_Y - .003, 0.968), (.115, .005, .054), "paint", .002)
        for dx_r in (-.048, .048):
            c.screw((cx_p + dx_r, PANEL_Y - .007, 0.968), .0022)

    # 5. Fuehrerkompass (Fig. 22 item 11) suspended on damped gimbal bracket below lower-left pilot panel corner!
    comp_x, comp_y, comp_z = -0.520, 2.575, 0.892
    arm_y1 = PANEL_Y + 0.015
    c.box("Compass bracket post", (comp_x, PANEL_Y - 0.002, 0.948), (.028, .020, .036), "frame", .003)
    c.box("Compass bracket arm", (comp_x, 0.5 * (comp_y + arm_y1), comp_z + 0.044),
          (.024, arm_y1 - comp_y, .016), "frame", .003)
    c.tube("Compass damped gimbal yoke", [
        (comp_x - 0.035, comp_y, comp_z + 0.008), (comp_x - 0.035, comp_y, comp_z + 0.044),
        (comp_x + 0.035, comp_y, comp_z + 0.044), (comp_x + 0.035, comp_y, comp_z + 0.008),
    ], .0055, "alloy", 3)
    lathe(c, "Fuehrerkompass housing", (comp_x, comp_y, comp_z), (0, 0, 1), [
        (0.0, -.026), (.030, -.022), (.037, -.004), (.037, .018), (.031, .024), (.012, .024),
    ], "black", 28, smooth=True)
    lathe(c, "Fuehrerkompass ring", (comp_x, comp_y, comp_z + 0.022), (0, 0, 1), [
        (.026, -.002), (.039, -.002), (.039, .008), (.032, .011), (.026, .008),
    ], "brass", 28, smooth=True)
    # Tilted top/eye-facing magnetic compass dome window & card
    cn = Vector((0.25, -0.58, 0.77)).normalized()
    cr = Vector((0.0, 0.0, 1.0)).cross(cn).normalized()
    cu = cn.cross(cr).normalized()
    ctr_c = Vector((comp_x, comp_y, comp_z + 0.024))
    n_c = 28
    c_verts = [tuple(ctr_c + cr * (.021 * math.cos(math.tau * k / n_c)) + cu * (.021 * math.sin(math.tau * k / n_c)))
               for k in range(n_c)]
    ccard = c.card("Fuehrerkompass card", c_verts, [tuple(range(n_c))], "dial", facing="eye")
    uv_c = ccard.data.uv_layers.new().data
    for k in range(n_c):
        a = math.tau * k / n_c
        uv_c[k].uv = c.uv("Compass", 0.5 + 0.48 * math.cos(a), 0.5 + 0.48 * math.sin(a))
    c.atlas_objects.add(ccard)
    g_verts = [tuple(ctr_c + cn * 0.002 + cr * (.021 * math.cos(math.tau * k / n_c))
                     + cu * (.021 * math.sin(math.tau * k / n_c))) for k in range(n_c)]
    c.covers.append(c.mesh("Fuehrerkompass glass", g_verts, [tuple(range(n_c))], "glass"))

    # Flush compact upper windscreen header wiper bosses (no downward-hanging brick or motors!)
    for side_w, wtag in ((-1, "L"), (1, "R")):
        wx, wy = side_w * 0.140, 2.660
        tz_w = hull_top_z(wx, wy, hull_bvh, skin_bvh)
        c.disk(f"Windscreen wiper boss {wtag}", (wx, wy, tz_w - 0.026), .012, .016, "frame", 14, (0, 1, 0))


# ---------------------------------------------------------------------------
# Central 3× BMW 132A-3 Trimotor Control Pedestal (3-Lever Throttle Quadrant,
# 3-Lever Mixture / Prop-Pitch Quadrant with Ribbed Luftwaffe Knobs, 3× Red
# Emergency Fuel Cut-Off Handles, Large Spoked Junkers Tailplane Trim Wheel
# & Doppelflügel Flap Wheel), Port Pilot Console (FuG 10 Radio/Intercom,
# Höhenatemgerät Oxygen Regulator & Hose, Parking Brake & Chart Pocket), &
# Starboard Co-Pilot Electrical Circuit-Breaker (Bordnetz) & Fuel-Selector Panel
# ---------------------------------------------------------------------------


def build_consoles(c: Ju52ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # 1. Compact Arched 3-Sector Junkers Pedestal (below Z = 1.035 -> ZERO occlusion of lower center dials!)
    c.box("Junkers pedestal lower base", (0.0, 2.480, 0.715), (.210, .270, .290), "paint", .008)
    c.box("Junkers pedestal upper housing", (0.0, 2.480, 0.880), (.226, .285, .078), "paint", .008)
    c.box("Junkers pedestal top deck", (0.0, 2.480, 0.922), (.212, .268, .009), "subpanel", .003)
    for side, side_tag in ((-1, "L"), (1, "R")):
        c.box(f"Pedestal floor flange {side_tag}",
              (side * 0.114, 2.480, FLOOR_Z + 0.024), (.022, .260, .030), "frame", .003)
        fairing_gusset_web(
            c, f"Pedestal side cheek web {side_tag}",
            (side * 0.110, 2.605, 0.910), (side * 0.110, 2.355, 0.910),
            (side * 0.108, 2.370, FLOOR_Z + 0.036), (side * 0.108, 2.590, FLOOR_Z + 0.036),
            thickness=0.006, mat_key="paint", flange_mat="frame", fastener_mat="fastener",
            holes=2, rivets=4, face_hint=(side, 0, 0),
        )
        for fy in (2.375, 2.480, 2.585):
            hex_bolt(c, f"Pedestal floor bolt {side_tag}",
                     (side * 0.118, fy, FLOOR_Z + 0.040), (0, 0, 1), .0036, "alloy")

    # Compact arched 3-sector cast RLM 02 drum housing (Bremsen tracks + yellow throttles + blue mixture levers)
    gated_quadrant_deck(
        c, "Trimotor quadrant", -0.042, 2.515, 0.942, .128, .178,
        [
            ("Throttle 1", -0.068, .136), ("Throttle 2", -0.042, .136), ("Throttle 3", -0.016, .136),
        ],
        mat_housing="frame", mat_plate="alloy", fastener_mat="fastener", height=0.032,
    )
    for tx_g in (-0.082, -0.055, -0.029, -0.003):
        c.disk("Throttle arched gate cheek", (tx_g, 2.515, 0.960), .054, .008, "paint", 22, (1, 0, 0))

    # 3 live ThrottleLever yellow balls (Z_top <= 1.032 -> cleanly clear of all lower dials!)
    thr_before = set(c.group.objects)
    for idx_t, tx in enumerate((-0.068, -0.042, -0.016), start=1):
        dz_c = 0.005 if idx_t == 2 else 0.0
        c.tube(f"Throttle lever {idx_t}", [
            (tx, 2.516, 0.960), (tx, 2.536, 1.006), (tx, 2.550, 1.026 + dz_c),
        ], .0045, "steel", 3)
        c.disk(f"Throttle collar {idx_t}", (tx, 2.538, 1.008 + dz_c * 0.5), .0062, .006, "brass", 16, (0, 0, 1))
        c.knob_sculpted(f"Throttle yellow ball {idx_t}", tx, 2.552, 1.030 + dz_c, .0095, .0095, .0100, "yellow")
    c.animated_specs.append(("ThrottleLever", [o for o in c.group.objects if o not in thr_before],
                             (-0.042, 2.515, 0.955), None))

    # 3 live MixtureLever blue balls angled aft/down from front drum face (IL-2 ju52-3m/02, 03)
    mix_before = set(c.group.objects)
    for idx_p, tx in enumerate((-0.068, -0.042, -0.016), start=1):
        c.rod(f"Mixture pitch lever {idx_p}", (tx, 2.482, 0.946), (tx, 2.444, 0.986), .0038, "alloy", 12)
        c.knob_sculpted(f"Mixture pitch knob {idx_p}", tx, 2.440, 0.990, .0085, .0085, .0090, "blue")
    c.animated_specs.append(("MixtureLever", [o for o in c.group.objects if o not in mix_before],
                             (-0.042, 2.485, 0.946), None))

    # Starboard half of compact pedestal: `Von Hauptbehältern` stepped fuel-selector gate & 3 yellow-red levers
    gated_quadrant_deck(
        c, "Fuel selector quadrant", 0.056, 2.505, 0.942, .092, .148,
        [("Haupt 1", 0.032, .112), ("Haupt 2", 0.056, .112), ("Haupt 3", 0.080, .112)],
        mat_housing="subpanel", mat_plate="alloy", fastener_mat="fastener", height=0.026,
    )
    for hx in (0.032, 0.056, 0.080):
        c.rod("Hauptbehaelter lever", (hx, 2.505, 0.952), (hx, 2.522, 0.992), .0034, "steel", 10)
        c.knob_sculpted("Hauptbehaelter knob", hx, 2.524, 0.997, .0070, .0070, .0080, "yellow")
    c.placard_front("Hauptbehaelter", 0.056, 2.432, 0.954, 0.086, 0.0165, tilt_deg=-65.0)
    c.placard_console("Pedestal", 0.0, 2.382, 0.930, 0.028, 0.162, side=0)
    knurled_handwheel(c, "Quadrant friction wheel", (-0.118, 2.515, 0.942), (1, 0, 0),
                      radius=.020, rim_r=.0045, mat_key="black", teeth=20, spokes=4, spoke_mat="brass",
                      hub_r=.008, hub_len=.008)

    # 3 red star Feuerlöschhähne fire-extinguisher valves + leather map pouch on aft pedestal bulkhead (IL-2 ju52-3m/03)
    c.placard_front("Feuerloesch", -0.052, 2.340, 0.790, 0.086, 0.0165)
    for fx_s, fz_s in ((-0.072, 0.742), (-0.030, 0.742), (-0.051, 0.684)):
        knurled_handwheel(c, "Fire extinguisher handwheel", (fx_s, 2.340, fz_s), (0, 1, 0),
                          radius=.018, rim_r=.0042, mat_key="red", teeth=12, spokes=4, spoke_mat="red",
                          hub_r=.007, hub_len=.008)
    c.box("Pedestal aft map pouch", (0.048, 2.332, 0.760), (.092, .036, .148), "leather", .008, smooth=True)
    c.box("Pedestal pouch flap", (0.048, 2.322, 0.818), (.094, .040, .036), "leather", .005, smooth=True)

    # 2. PORT FLOOR TRIM & DOPPELFLÜGEL FLAP CONSOLE beside pilot's left hip (IL-2 ju52-3m/03)
    c.box("Port floor trim console", (-0.548, 2.100, FLOOR_Z + 0.125), (.084, .340, .250), "paint", .006)
    c.placard_console("Trim", -0.548, 2.095, FLOOR_Z + 0.256, 0.165, 0.030, side=-1)
    tr_before = set(c.group.objects)
    knurled_handwheel(c, "Junkers tailplane trim handwheel", (-0.494, 2.165, FLOOR_Z + 0.215), (1, 0, 0),
                      radius=.088, rim_r=.0086, mat_key="black", teeth=48, spokes=4, spoke_mat="alloy",
                      hub_r=.014, hub_len=.014)
    c.disk("Tailplane trim crank knob", (-0.476, 2.230, FLOOR_Z + 0.268), .0080, .020, "yellow", 14, (1, 0, 0))
    c.animated_specs.append(("ElevatorTrimWheel", [o for o in c.group.objects if o not in tr_before],
                             (-0.494, 2.165, FLOOR_Z + 0.215), None))

    fl_before = set(c.group.objects)
    knurled_handwheel(c, "Junkers Doppelfluegel flap wheel", (-0.494, 1.985, FLOOR_Z + 0.205), (1, 0, 0),
                      radius=.082, rim_r=.0082, mat_key="black", teeth=44, spokes=4, spoke_mat="alloy",
                      hub_r=.014, hub_len=.014)
    c.disk("Doppelfluegel flap crank knob", (-0.476, 2.044, FLOOR_Z + 0.254), .0080, .020, "red", 14, (1, 0, 0))
    c.animated_specs.append(("FlapLever", [o for o in c.group.objects if o not in fl_before],
                             (-0.494, 1.985, FLOOR_Z + 0.205), None))

    # 3. PORT WALL FLUSH CONTROLS (no flat C-47 horizontal shelf!): FuG 10, Parking Brake & Oxygen on corrugated wall
    ox_w_l = min(hull_outer_x(2.34, 0.94, hull_bvh, skin_bvh), 0.76) - 0.068
    c.box("FuG10 radio intercom box", (-ox_w_l, 2.400, 0.945), (.068, .155, .092), "subpanel", .006)
    c.placard_console("Radio", -ox_w_l + .018, 2.400, 0.996, 0.116, 0.035, side=-1)
    c.disk("FuG10 selector dial", (-ox_w_l + .038, 2.425, 0.945), .017, .012, "black", 20, (1, 0, 0))
    c.disk("FuG10 tuning knob", (-ox_w_l + .038, 2.375, 0.945), .013, .012, "black", 18, (1, 0, 0))

    c.box("Parking brake ratchet housing", (-ox_w_l, 2.240, 0.910), (.054, .092, .046), "steel", .004)
    c.rod("Parking brake lever", (-ox_w_l + .022, 2.240, 0.922), (-ox_w_l + .046, 2.205, 1.008), .0056, "steel", 12)
    c.knob_sculpted("Parking brake handle", -ox_w_l + .048, 2.201, 1.015, .0095, .0095, .013, "red")

    c.box("Pilot oxygen regulator", (-ox_w_l, 1.940, 0.915), (.068, .126, .078), "oxygen_blue", .006)
    c.placard_console("Oxygen", -ox_w_l + .018, 1.940, 0.960, 0.108, 0.032, side=-1)
    c.disk("Pilot oxygen flow valve", (-ox_w_l + .038, 1.940, 0.915), .015, .010, "blue", 18, (1, 0, 0))
    ox_clip = min(hull_outer_x(1.720, 0.912, hull_bvh, skin_bvh), 0.78) - 0.044
    corrugated_hose(c, "Pilot corrugated oxygen hose", [
        (-ox_w_l + .010, 1.880, 0.892), (-ox_w_l - .010, 1.810, 0.885), (-ox_clip + 0.016, 1.720, 0.902),
    ], r=.0090, mat_key="rubber", pitch=.009, depth=.18, per_seg=8)
    c.box("Pilot oxygen hose clip", (-ox_clip + 0.008, 1.720, 0.902), (.042, .036, .030), "frame", .003)

    # 4. OPEN STARBOARD MECHANICAL VALVE & PLUMBING BAY below co-pilot panel (IL-2 ju52-3m/03 — zero C-47 desk shelf!)
    bay_y = 2.638
    c.box("Starboard valve manifold plate", (0.435, bay_y + .012, 0.825), (.370, .018, .205), "subpanel", .004)
    c.placard_front("Schmierstoff", 0.355, bay_y, 0.906, 0.090, 0.020)
    c.placard_front("Druckminder", 0.515, bay_y, 0.825, 0.090, 0.020)
    for vx in (0.315, 0.395, 0.475, 0.555):
        for r_idx, vz in enumerate((0.865, 0.775)):
            vmat = "blue" if (vx > 0.45 and r_idx == 0) else ("brass" if r_idx == 1 else "alloy")
            c.rod(f"Plumbing valve stem {vx:.2f}_{r_idx}", (vx, bay_y + .004, vz), (vx, bay_y - .022, vz), .0055, "brass", 10)
            knurled_handwheel(c, f"Plumbing valve wheel {vx:.2f}_{r_idx}", (vx, bay_y - .024, vz), (0, 1, 0),
                              radius=.023, rim_r=.0040, mat_key=vmat, teeth=10, spokes=5, spoke_mat=vmat,
                              hub_r=.006, hub_len=.006)
        c.tube(f"Plumbing bay downpipe {vx:.2f}", [
            (vx, bay_y + .004, 0.880), (vx, bay_y + .004, 0.740), (vx, bay_y - .006, FLOOR_Z + 0.020),
        ], .0048, "copper" if vx < 0.45 else "oxygen_blue", 2)

    ox_w_r = min(hull_outer_x(2.04, 0.915, hull_bvh, skin_bvh), 0.76) - 0.068
    c.box("CoPilot oxygen regulator", (ox_w_r, 2.040, 0.915), (.068, .120, .074), "oxygen_blue", .006)
    c.disk("CoPilot oxygen valve", (ox_w_r - .038, 2.040, 0.915), .015, .010, "blue", 16, (1, 0, 0))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Ju52ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]
    rings = []
    for yf in (1.69, 1.98, 2.28, 2.56, 2.82):
        ox_hi = min(hull_outer_x(yf, 0.98, hull_bvh, skin_bvh), 0.74) - 0.038
        ox_lo = min(hull_outer_x(yf, FLOOR_Z + 0.04, hull_bvh, skin_bvh), 0.74) - 0.038
        rings.append([
            (ox_hi, yf, 0.98), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.98),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.56, 0.935), (0.56, 0.935), (0.56, 1.210), (-0.56, 1.210),
    ], PANEL_Y + 0.012, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.62, 0.98), (-0.62, FLOOR_Z), (0.62, FLOOR_Z), (0.62, 0.98),
        (0.50, 1.56), (-0.50, 1.56),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="ju52_3m_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "ju52_3m_cockpit_atlas.png")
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
            for key in ("crinkle", "rlm02", "rlm66", "wellblech", "alloy", "leather", "rubber")
        }

        c = Ju52ShowcaseCockpit(atlas_path, surface_maps)
        build_cabin(c, ext)
        build_canopy(c, ext)
        build_panel(c, ext)
        build_consoles(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output, ext)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_ju52_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/ju52-3m/model/ju52-3m_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/ju52-3m/model/ju52-3m_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
