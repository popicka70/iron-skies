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
3×4 BMW 132A-3 trimotor engine gauge matrix (`Rpm1..3` 0–3000 U/min, `Boost1..3`
0.6–1.6 ata MAP, `Coolant1..3` 0–300 °C CHT, `OilTemp1..3` 0–120 °C),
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
    from mathutils import Vector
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
#   - 3× BMW 132A-3 Boost: 0.6-1.6 ata (-135..+135 deg)
#   - 3× BMW 132A-3 CHT: 0-300 C air-cooled radial (-135..+135 deg)
#   - 3× BMW 132A-3 Oil Temp: 0-120 C (-135..+135 deg)
#   - 3-Axis Trim: -65..+65 deg
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 340
ATLAS_COLS = 6
CARD_AUDIT_ID = "ju52-3m"
ART_PX = 512

GER_SPEED_MARKS = (100, 150, 200, 300, 400, 500, 600, 700, 750)
GER_SPEED_ANGLES = (-144, -132, -110, -60, -8, 44, 94, 132, 150)
GER_CLIMB_MARKS = (30, 20, 10, 5, 0, 5, 10, 20, 30)
GER_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# 28 dials + 8 etched Luftwaffe/Junkers placards = 36 slots (exact 6×6 atlas!)
JU52_DIALS: dict[str, tuple] = {
    "Airspeed": ("FAHRT", "km/h", GER_SPEED_MARKS, GER_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("STEIGT/SINKT", "m/s", GER_CLIMB_MARKS, GER_CLIMB_ANGLES, 2),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("TOCHTERKOMPASS", "FÜHRER", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("WENDEZEIGER", "L             R", (), (), 1),
    # 3× BMW 132A-3 Tachometers (0-3000 U/min, -135..+135 deg)
    "Rpm1": ("DREHZAHL 1", "U/min ×100", (0, 5, 10, 15, 20, 25, 30),
             tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "Rpm2": ("DREHZAHL 2", "U/min ×100", (0, 5, 10, 15, 20, 25, 30),
             tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "Rpm3": ("DREHZAHL 3", "U/min ×100", (0, 5, 10, 15, 20, 25, 30),
             tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    # 3× BMW 132A-3 Manifold Pressure (0.6-1.6 ata, -135..+135 deg)
    "Boost1": ("LADEDRUCK 1", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6"),
               tuple(-135 + 270 * i / 5 for i in range(6)), 4),
    "Boost2": ("LADEDRUCK 2", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6"),
               tuple(-135 + 270 * i / 5 for i in range(6)), 4),
    "Boost3": ("LADEDRUCK 3", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6"),
               tuple(-135 + 270 * i / 5 for i in range(6)), 4),
    # 3× BMW 132A-3 Air-Cooled Cylinder Head Temp (0-300 C, -135..+135 deg)
    "Coolant1": ("ZYL.-TEMP 1", "°C", (0, 50, 100, 150, 200, 250, 300),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "Coolant2": ("ZYL.-TEMP 2", "°C", (0, 50, 100, 150, 200, 250, 300),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "Coolant3": ("ZYL.-TEMP 3", "°C", (0, 50, 100, 150, 200, 250, 300),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    # 3× BMW 132A-3 Oil Temp (0-120 C, -135..+135 deg)
    "OilTemp1": ("SCHMIERST. 1", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "OilTemp2": ("SCHMIERST. 2", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    "OilTemp3": ("SCHMIERST. 3", "°C", (0, 20, 40, 60, 80, 100, 120),
                 tuple(-135 + 270 * i / 6 for i in range(7)), 4),
    # Systems, Fuel, Flap, Electrical, Clock, Oxygen & 3-Axis Trim
    "FuelQty": ("KRAFTSTOFF", "Liter ×100", (0, 5, 10, 15, 20, 25),
                tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "FlapInd": ("LANDEKLAPPEN", "GRAD °", (0, 10, 20, 30, 40),
                (-135, -67.5, 0, 67.5, 135), 2),
    "VoltsAmps": ("BORDNETZ", "VOLT 24V", (0, 6, 12, 18, 24, 30),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 3),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "PitchTrim": ("HÖHENTRIMM", "KOPF / SCHW", ("K", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("QUERTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("SEITENTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
}

# BMW 132A-3 limits: cruise 1750-1950 RPM, max takeoff 2050-2200 RPM; MAP 0.90-1.15 cruise, 1.32 max;
# air-cooled radial CHT 150-230 C normal, 230-265 C amber, 265-300 C red; oil 45-85 C normal, 95 C max.
_RPM_ARCS = [(9, 45, (62, 156, 72)), (45, 72, (218, 172, 42)), (72, 135, (202, 46, 36))]
_BOOST_ARCS = [(-54, 14, (62, 156, 72)), (14, 60, (218, 172, 42)), (60, 135, (202, 46, 36))]
_CHT_ARCS = [(0, 72, (62, 156, 72)), (72, 104, (218, 172, 42)), (104, 135, (202, 46, 36))]
_OIL_ARCS = [(-34, 56, (62, 156, 72)), (56, 79, (218, 172, 42)), (79, 135, (202, 46, 36))]

JU52_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # Ju 52/3m cruise ~210 km/h, Vmax ~285 km/h, Vne ~300 km/h (SpeedAngles: 150=-132, 200=-110, 300=-60)
    "Airspeed": [(-132, -88, (62, 156, 72)), (-88, -60, (218, 172, 42)), (-60, 150, (202, 46, 36))],
    "Rpm1": _RPM_ARCS, "Rpm2": _RPM_ARCS, "Rpm3": _RPM_ARCS,
    "Boost1": _BOOST_ARCS, "Boost2": _BOOST_ARCS, "Boost3": _BOOST_ARCS,
    "Coolant1": _CHT_ARCS, "Coolant2": _CHT_ARCS, "Coolant3": _CHT_ARCS,
    "OilTemp1": _OIL_ARCS, "OilTemp2": _OIL_ARCS, "OilTemp3": _OIL_ARCS,
    "FuelQty": [(-135, -92, (202, 46, 36))],
    "FlapInd": [(-135, 0, (62, 156, 72)), (0, 68, (218, 172, 42))],
    "VoltsAmps": [(42, 96, (62, 156, 72))],
    "Oxygen": [(-135, -80, (202, 46, 36)), (-45, 135, (56, 138, 188))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22231",
    "Altitude": "Fl.22320",
    "Climb": "Fl.22382",
    "TurnBank": "Fl.22405",
    "Rpm1": "Fl.22266", "Rpm2": "Fl.22266", "Rpm3": "Fl.22266",
    "Boost1": "Fl.22371", "Boost2": "Fl.22371", "Boost3": "Fl.22371",
    "Coolant1": "Fl.20344", "Coolant2": "Fl.20344", "Coolant3": "Fl.20344",
    "OilTemp1": "Fl.20345", "OilTemp2": "Fl.20345", "OilTemp3": "Fl.20345",
    "FuelQty": "Fl.20723",
    "FlapInd": "Fl.22540",
    "VoltsAmps": "Fl.32204",
    "Oxygen": "Fl.30420",
}

# Authentic Junkers Ju 52/3m g4e/g7e (G6+HU, 10./TG 4, W.Nr. 5074) German stencils (zero swastikas!)
JU52_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ('JUNKERS Ju 52/3m g7e · G6+HU · W.Nr. 5074', "3× BMW 132A-3 · 10./TG 4 · VMAX 285 km/h · VNE 300 km/h", 9.76, "yellow"),
    "Pedestal": ("3× BMW 132A-3 LEISTUNGSHEBEL", "GAS 1-3 · GEMISCH / VERSTELLPROP · BRANDHÄHNE", 6.19, "dark"),
    "GearFlap": ("FAHRWERK & DOPPELFLÜGEL", "FEST · RADBREMSE · KLAPPEN 0-40°", 4.33, "dark"),
    "FuelBus": ("BORDNETZ & KRAFTSTOFFHÄHNE", "FLÜGEL L / MITTE / R · UMPUMPEN · 24V", 3.8, "dark"),
    "Overhead": ("ZÜNDUNG 1-3 · ANLASSER · SCHEIBENWISCHER", "M1 · M2 · M1+2 · PITOT · BORDLICHT", 18.46, "red"),
    "Radio": ("FuG 10 / PeilG V · EIGENVERSTÄNDIGUNG", "LANGWELLE · KURZWELLE · BORDTELEFON", 3.32, "dark"),
    "Oxygen": ("HÖHENATEMGERÄT · SAUERSTOFF", "AUF / ZU · PRÜFKNOPF · 150 kg/cm²", 3.4, "blue"),
    "Trim": ("HÖHENFLOSSE & LANDEKLAPPEN", "KOPFLASTIG · SCHWANZLASTIG · DOPPELFLÜGEL", 6.37, "dark"),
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
        "Direction", "Compass", "TurnBank",
        "Rpm1", "Rpm2", "Rpm3",
        "Boost1", "Boost2", "Boost3",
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

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "TurnBank"}:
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

        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(26, 30, 32), outline=muted, width=5)
            for gx_off, glbl in ((-110, "33"), (-55, "N"), (0, "3"), (55, "6"), (110, "O")):
                draw.line((c + gx_off, 198, c + gx_off, 232), fill=ink, width=5)
                draw.text((c + gx_off, 268), glbl, font=fonts[28], fill=ink, anchor="mm")
            for gx_sub in range(-132, 133, 22):
                draw.line((c + gx_sub, 198, c + gx_sub, 214), fill=muted, width=3)
            draw.line((c, 156, c, 196), fill=(232, 186, 56), width=6)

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

        elif name in {"FuelQty", "FlapInd", "VoltsAmps", "Oxygen"}:
            ang_park = {"FuelQty": 66.0, "FlapInd": -120.0, "VoltsAmps": 68.0, "Oxygen": 82.0}[name]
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

    # 1. Matte Black Crinkle Luftwaffe Gerätebrett Instrument Panel (#1e2124)
    crinkle_h = 0.56 * _tile_noise(168) + 0.32 * _tile_noise(96) + 0.18 * _tile_noise(32)
    crinkle_alb = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_alb[..., 0] = np.clip(29 + crinkle_h * 18, 15, 54)
    crinkle_alb[..., 1] = np.clip(32 + crinkle_h * 18, 17, 56)
    crinkle_alb[..., 2] = np.clip(35 + crinkle_h * 18, 19, 60)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.4)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(182 + crinkle_h * 28, 138, 230)
    crinkle_orm[..., 2] = 16

    # 2. Luftwaffe RLM 02 Grau Interior Tub, Sidewalls & Roof Liner (#7d8272)
    grain_x = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    rlm02_h = 0.28 * grain_x + 0.42 * _tile_noise(64) + 0.30 * _tile_noise(16)
    rlm02_alb = np.zeros((n, n, 3), dtype=np.uint8)
    rlm02_alb[..., 0] = np.clip(124 + rlm02_h * 22, 88, 158)
    rlm02_alb[..., 1] = np.clip(129 + rlm02_h * 22, 92, 162)
    rlm02_alb[..., 2] = np.clip(112 + rlm02_h * 20, 78, 144)
    rlm02_nrm = _height_to_normal(rlm02_h, 1.3)
    rlm02_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rlm02_orm[..., 0] = 255
    rlm02_orm[..., 1] = np.clip(158 + rlm02_h * 26, 120, 202)
    rlm02_orm[..., 2] = 38

    # 3. Luftwaffe RLM 66 Schwarzgrau Greenhouse Framing & Pedestal (#34393f)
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

    # 4. Corrugated Junkers Wellblech Duralumin Sheet (RLM 02 painted horizontal corrugations!)
    corr = 0.68 * np.sin(yy * (math.tau * 22.0 / n)).astype(np.float32)
    wb_h = corr + 0.22 * _tile_noise(64) + 0.14 * _tile_noise(20)
    wb_alb = np.zeros((n, n, 3), dtype=np.uint8)
    wb_alb[..., 0] = np.clip(120 + corr * 18 + _tile_noise(32) * 14, 80, 162)
    wb_alb[..., 1] = np.clip(125 + corr * 18 + _tile_noise(32) * 14, 84, 168)
    wb_alb[..., 2] = np.clip(110 + corr * 16 + _tile_noise(32) * 12, 74, 152)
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
    if len(panes) != 7:
        raise RuntimeError(f"Expected 7 Ju 52/3m flight-deck panes (3 front + 4 side), got {len(panes)}")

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
        blind_mat = image_material("Ju52BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        subpanel_mat = image_material("Ju52SubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        rlm02_mat = image_material("Ju52Rlm02Tub", rlm02_alb, rlm02_nrm, uv_scale=2.4, orm_path=rlm02_orm)
        frame_mat = image_material("Ju52Rlm66Frame", rlm66_alb, rlm66_nrm, uv_scale=3.0, orm_path=rlm66_orm)
        wb_mat = image_material("Ju52WellblechBulkhead", wb_alb, wb_nrm, uv_scale=2.2, orm_path=wb_orm)
        alloy_mat = image_material("Ju52Duralumin", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm)
        leather_mat = image_material("Ju52Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("Ju52Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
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

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "subpanel")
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
        self.live.append(join_cockpit_meshes("GaugeGlazing", self.covers, self.group))
        for obj in list(self.group.objects):
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if obj not in self.live:
                self._assign_cubic_uvs(obj)

        self.verify_against_exterior(ext)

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
        # (Y=2.78, Z=1.002) -> (Y=2.12, Z=1.207) -> (Y=1.58, Z=1.664)
        if y <= 2.12:
            t = max(0.0, min(1.0, (2.12 - y) / (2.12 - 1.58)))
            return 1.207 + (1.664 - 1.207) * t
        t = max(0.0, min(1.0, (y - 2.12) / (2.78 - 2.12)))
        return 1.207 + (1.002 - 1.207) * t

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

    # 2. Overhead RLM 02 Cabin Roof Liner & Structural Junkers Transverse Roof Ribs (Y = 1.665 .. 2.575)
    # Exterior canopy roof runs Y = 1.58..2.58, sloping up from Z = 1.509 at Y=2.58 to Z = 1.715 at Y=1.60.
    roof_ys = [1.665, 1.820, 1.980, 2.140, 2.300, 2.450, 2.570]
    roof_rings = []
    n_rx = 15
    for ry in roof_ys:
        row = []
        tz_c = hull_top_z(0.0, ry, hull_bvh, skin_bvh)
        ox_r = min(0.560, hull_outer_x(ry, tz_c - 0.06, hull_bvh, skin_bvh) - 0.044)
        for j in range(n_rx):
            u = -1.0 + 2.0 * j / (n_rx - 1)
            x = u * ox_r
            tz = hull_top_z(x, ry, hull_bvh, skin_bvh)
            z_r = tz - 0.048 - 0.014 * (u * u)
            row.append(_clamp_inside_hull(x, ry, z_r, hull_bvh, skin_bvh, margin=0.032))
        roof_rings.append(row)
    c.skin("Overhead cabin roof liner", roof_rings, "paint", thickness=0.006, smooth=True)

    # Transverse structural Junkers roof ribs + central overhead spine beam
    for ry in (1.76, 1.98, 2.20, 2.42):
        tz_c = hull_top_z(0.0, ry, hull_bvh, skin_bvh)
        ox_r = min(0.545, hull_outer_x(ry, tz_c - 0.06, hull_bvh, skin_bvh) - 0.050)
        rib_pts = []
        for j in range(11):
            u = -1.0 + 2.0 * j / 10.0
            x = u * ox_r
            tz = hull_top_z(x, ry, hull_bvh, skin_bvh)
            z_r = tz - 0.056 - 0.014 * (u * u)
            rib_pts.append(_clamp_inside_hull(x, ry, z_r, hull_bvh, skin_bvh, margin=0.036))
        c.tube("Overhead cabin roof rib", rib_pts, .0072, "frame", 3)

    spine_oh = [
        _clamp_inside_hull(0.0, ry, hull_top_z(0.0, ry, hull_bvh, skin_bvh) - 0.058, hull_bvh, skin_bvh, margin=0.036)
        for ry in (1.68, 1.92, 2.16, 2.40, 2.55)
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

    # 4. Iconic Corrugated Junkers *Wellblech* Aft Cabin Bulkhead & Door (Y = AFT_BULKHEAD_Y = 1.660, s = 3.34 <= 3.35!)
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.010, 0.78, 1.00, 1.22, 1.44, 1.60)
    aft_sb = []
    for z in aft_zs:
        ox = min(0.74, hull_outer_x(y_aft, z, hull_bvh, skin_bvh) - 0.044)
        tz_c = hull_top_z(max(0.14, ox * 0.5), y_aft, hull_bvh, skin_bvh) - 0.048
        if z <= tz_c:
            aft_sb.append((max(0.24, ox), z))
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft Wellblech bulkhead plate", lip_aft, y_aft, .022, "wellblech", .004)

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
            z_top_r = min(_sill_z_at(yf) - 0.060, 1.08)
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.72, 0.88, z_top_r):
                ox = min(hull_outer_x(yf, z, hull_bvh, skin_bvh), 0.78)
                rib_pts.append(_clamp_inside_hull(side * max(0.50, ox - 0.038), yf, z, hull_bvh, skin_bvh, margin=0.044))
            c.tube("Fuselage ring former", rib_pts, .0088, "paint", 3)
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
    for yl in (1.76, 1.98, 2.20, 2.42, 2.64):
        zl = min(_sill_z_at(yl) - 0.058, 1.12)
        ox_l = min(hull_outer_x(yl, zl, hull_bvh, skin_bvh), 0.76) - 0.052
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
    top_y = yy - 0.072
    top_z = floor + 0.452  # Z = 1.022 -> warm-wood horn tips frame lower panel cleanly like IL-2 ju52-3m/02!
    col_name = "Stick" if primary else "CoPilot Stick"
    c.tube(col_name, [
        (yx, yy, floor + 0.094),
        (yx, yy - 0.016, floor + 0.210),
        (yx, yy - 0.044, floor + 0.330),
        (yx, top_y, top_z),
    ], .022, "paint", 3)
    # Iconic Junkers domed cast-RLM 02 hub dome + brushed aluminum 3-spoke flange & boss (IL-2 ju52-3m/02, 03!)
    lathe(c, f"{pfx}Junkers yoke dome", (yx, top_y + 0.008, top_z), (0, 1, 0), [
        (.018, -.038), (.044, -.032), (.052, -.005), (.048, .028), (.034, .048), (.016, .052),
    ], "paint", 28, smooth=True)
    c.disk(f"{pfx}Junkers hub boss", (yx, top_y - 0.038, top_z), .028, .014, "alloy", 24, (0, 1, 0))
    c.disk(f"{pfx}Junkers hub cap", (yx, top_y - 0.047, top_z), .016, .006, "black", 18, (0, 1, 0))
    for ang_h in (30, 150, 270):
        rh = math.radians(ang_h)
        c.rivet(f"{pfx}Junkers hub rivet", (yx + .022 * math.cos(rh), top_y - .046, top_z + .022 * math.sin(rh)),
                (0, -1, 0), .0020, "fastener")

    # Iconic Sturdy Warm-Wood / Horn-Rimmed Junkers Dual Control Wheel with wide cast-aluminum 3-spoke Y-arms!
    wy = top_y - 0.034
    horn_pts = []
    for k in range(31):
        ang = math.radians(-168.0 + 156.0 * k / 30.0)
        hx = yx + 0.154 * math.cos(ang)
        hz = top_z + 0.046 + 0.118 * math.sin(ang)
        horn_pts.append((hx, wy, hz))
    c.tube(f"{pfx}Junkers horn-wood yoke rim", horn_pts, .0160, "wood_rim", 5)
    # Wide cast-aluminum 3-spoke Y-arms (bottom + left/right upper diagonals, matching IL-2 ju52-3m/02!)
    rounded_strut(c, f"{pfx}Junkers spoke bottom", (yx, wy + 0.005, top_z - 0.014),
                  (yx, wy, top_z - 0.072), .018, .011, "alloy", up=(0, -1, 0))
    for side in (-1, 1):
        rounded_strut(c, f"{pfx}Junkers yoke spoke {'R' if side > 0 else 'L'}",
                      (yx + side * 0.020, wy + 0.006, top_z + 0.004),
                      (yx + side * 0.146, wy, top_z + 0.068), .019, .011, "alloy", up=(0, -1, 0))
        # Brass mounting rivets where aluminum spokes clamp the wood horn rim
        tip_p = horn_pts[0] if side < 0 else horn_pts[-1]
        c.rivet(f"{pfx}Junkers spoke rivet {'R' if side > 0 else 'L'}",
                (yx + side * 0.146, wy - 0.015, top_z + 0.068), (0, -1, 0), .0030, "brass")
        c.disk(f"{pfx}Junkers horn cap {'R' if side > 0 else 'L'}",
               (tip_p[0], tip_p[1], tip_p[2] + 0.006), .0150, .009, "brass", 18, (0, 0, 1))
    # Wheel-brake / intercom thumb button on port horn
    if primary:
        c.disk("Yoke intercom button bezel", (horn_pts[0][0], wy - 0.005, horn_pts[0][2] + 0.011), .008, .006, "brass", 14, (0, 0, 1))
        c.disk("Yoke intercom button", (horn_pts[0][0], wy - 0.005, horn_pts[0][2] + 0.015), .0055, .006, "red", 14, (0, 0, 1))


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

    # Riveted triangular corner gussets at upper front windscreen pillar junctions (IL-2 ref ju52-3m/01, 04)
    for side_g, stag in ((-1, "L"), (1, "R")):
        p_cor = Vector((side_g * 0.560, 2.585, 1.490))
        in_g = Vector((-side_g * 0.65, -0.50, -0.57)).normalized()
        corner_gusset(c, f"Windscreen upper gusset {stag}", p_cor,
                      (-side_g, 0.0, 0.02), (side_g * 0.04, 0.36, -0.93),
                      0.068, 0.068, in_g, mat_key="frame", flange_mat="flange",
                      fastener_mat="fastener", inward_shift=0.014)
    # Iconic Ju 52/3m overhead curved steel cockpit grab / window-latch bar across front header (IL-2 ju52-3m/01!)
    grab_pts = [
        (-0.460, 2.565, 1.486), (-0.340, 2.548, 1.462),
        (-0.140, 2.542, 1.454), (0.140, 2.542, 1.454),
        (0.340, 2.548, 1.462), (0.460, 2.565, 1.486),
    ]
    c.tube("Overhead windscreen grab bar", grab_pts, .0068, "paint", 3)
    for gx_b in (-0.340, 0.0, 0.340):
        c.rod("Overhead grab bracket", (gx_b, 2.544, 1.456), (gx_b, 2.568, 1.498), .0052, "frame", 10)

    # Iconic Ju 52/3m Sliding Side Window Horizontal Divider Rails & Latches (flush A-pillar <-> mid-bow!)
    for side, side_tag in ((-1, "L"), (1, "R")):
        # Interpolate exact 28% height along front A-pillar & mid-bow of SideGlass-1F
        a_bot = Vector((side * 0.589, 2.780, 1.002))
        a_top = Vector((side * 0.622, 2.580, 1.509))
        m_bot = Vector((side * 0.699, 2.120, 1.207))
        m_top = Vector((side * 0.689, 2.120, 1.623))
        p_fwd = inset_pt(a_bot.lerp(a_top, 0.28), 0.0045)
        p_aft = inset_pt(m_bot.lerp(m_top, 0.28), 0.0045)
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

    # 3. Flush Watertight Canopy Sill Fairing Skirts & Rubber Weather Seals (exact SideGlass lower sill!)
    sill_ys = [2.780, 2.660, 2.480, 2.280, 2.120, 1.880, 1.665]
    for side, side_tag in ((-1, "L"), (1, "R")):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            if sy <= 2.12:
                t = max(0.0, min(1.0, (2.12 - sy) / (2.12 - 1.58)))
                z_ledge = 1.207 + (1.664 - 1.207) * t
            else:
                t = max(0.0, min(1.0, (sy - 2.12) / (2.78 - 2.12)))
                z_ledge = 1.207 + (1.002 - 1.207) * t
            z_ledge = min(z_ledge, hull_top_z(side * 0.56, sy, hull_bvh, skin_bvh) - 0.036)
            ox_l = min(
                hull_outer_x(sy, z_ledge, hull_bvh, skin_bvh),
                hull_outer_x(sy, z_ledge - 0.018, hull_bvh, skin_bvh),
                0.76,
            )
            x_out = ox_l - 0.032
            x_mid = x_out - 0.036
            z_sh = z_ledge - 0.022
            ox_sh = min(hull_outer_x(sy, z_sh, hull_bvh, skin_bvh), 0.76)
            x_in = min(x_mid, max(0.48, ox_sh - 0.036))
            z_bot = z_ledge - 0.145
            ox_b = min(hull_outer_x(sy, z_bot, hull_bvh, skin_bvh), 0.76)
            x_drop = max(0.50, ox_b - 0.036)
            s_out.append(_clamp_inside_hull(side * x_out, sy, z_ledge, hull_bvh, skin_bvh, margin=0.028))
            s_mid.append(_clamp_inside_hull(side * x_mid, sy, z_ledge, hull_bvh, skin_bvh, margin=0.028))
            s_in.append(_clamp_inside_hull(side * x_in, sy, z_sh, hull_bvh, skin_bvh, margin=0.028))
            s_drop.append(_clamp_inside_hull(side * x_drop, sy, z_bot, hull_bvh, skin_bvh, margin=0.028))
        rows_s = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {side_tag}", rows_s, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys[1:]:
            if sy <= 2.12:
                t = max(0.0, min(1.0, (2.12 - sy) / (2.12 - 1.58)))
                zp = 1.211 + (1.664 - 1.207) * t
            else:
                t = max(0.0, min(1.0, (sy - 2.12) / (2.78 - 2.12)))
                zp = 1.211 + (1.002 - 1.207) * t
            zp = min(zp, hull_top_z(side * 0.56, sy, hull_bvh, skin_bvh) - 0.034)
            ox_p = min(hull_outer_x(sy, zp, hull_bvh, skin_bvh), 0.76)
            pad_pts.append(_clamp_inside_hull(side * (ox_p - 0.036), sy, zp, hull_bvh, skin_bvh, margin=0.030))
        c.tube(f"Canopy sill seal rail {side_tag}", pad_pts, .0050, "rubber", 3)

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

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Luftwaffe Matte-Black Crinkle Gerätebrett Instrument Panel, Shock-Mounted
# Blind-Flying 6-Pack, Central 3×4 BMW 132A-3 Trimotor Engine Gauge Matrix,
# Undercarriage/Flap Indicator Cluster, 3-Axis Trim Pod, Starboard Co-Pilot
# Systems Bank, Center Führerkompass & Overhead Switch Eyebrow
# ---------------------------------------------------------------------------


def build_panel(c: Ju52ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    skin_bvh = ext["skin_bvh"]

    # 1. Port Pilot Main Instrument Board (X in [-ox_p0, -0.075], reaches flush to cockpit tub sidewall!)
    y_pb = PANEL_Y + 0.022
    ox_p0 = min(0.700, hull_outer_x(y_pb, 0.935, hull_bvh, skin_bvh) - 0.042)
    ox_p1 = min(0.585, hull_outer_x(y_pb, 1.080, hull_bvh, skin_bvh) - 0.042)
    ox_p2 = min(0.545, hull_outer_x(y_pb, 1.185, hull_bvh, skin_bvh) - 0.046)
    pilot_outline = [
        (-ox_p0, 0.935), (-0.075, 0.935), (-0.075, 1.212),
        (-0.390, 1.208), (-ox_p2, 1.182), (-ox_p1, 1.080),
    ]
    c.plate("Pilot instrument board backing", pilot_outline, PANEL_Y, .022, "paint", .004)
    p_face = c.mesh("Pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in pilot_outline],
                    [tuple(range(len(pilot_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    # Center 3×4 BMW 132A-3 & Starboard Co-Pilot Instrument Board (X in [-0.077, +ox_p0],
    # identical matte-black crinkle PBR finish via `subpanel`)
    stbd_outline = [
        (-0.077, 0.935), (ox_p0, 0.935), (ox_p1, 1.080),
        (ox_p2, 1.182), (0.390, 1.208), (0.080, 1.212), (-0.077, 1.212),
    ]
    c.plate("Trimotor instrument board backing", stbd_outline, PANEL_Y, .022, "paint", .004)
    s_face = c.mesh("Trimotor instrument board face", [(x, PANEL_Y - .002, z) for x, z in stbd_outline],
                    [tuple(range(len(stbd_outline)))], "subpanel")
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    # Lower side closing bulkhead wings sealing between outboard panel edge and tub sidewalls below Z = 0.94
    for side_k, stag in ((-1, "L"), (1, "R")):
        ox_lo = min(0.73, hull_outer_x(PANEL_Y + 0.02, 0.72, hull_bvh, skin_bvh) - 0.042)
        c.plate(f"Panel side closing gusset {stag}", [
            (side_k * 0.48, FLOOR_Z + 0.02), (side_k * ox_lo, FLOOR_Z + 0.02),
            (side_k * ox_p0, 0.942), (side_k * 0.48, 0.942),
        ], PANEL_Y + 0.014, .016, "paint", .002)

    # Overhanging RLM 66 matte anti-glare visor hood + plump stitched leather crash brow
    brow_pts = [
        (-ox_p2, 1.184), (-0.390, 1.212), (-0.250, 1.216), (0.0, 1.218),
        (0.250, 1.216), (0.390, 1.212), (ox_p2, 1.184),
    ]
    padded_roll(c, "Glare shield leather brow",
                [(x, PANEL_Y - .023, z + .005) for x, z in brow_pts],
                w=0.0145, h=0.0120, up_fn=lambda _p: (0.0, -0.35, 0.94),
                mat_key="leather", seam_mat="black", stitch_pitch=0.015, per_seg=5)
    visor_front = [(x, PANEL_Y - .022, z + .002) for x, z in brow_pts]
    visor_back = [(x, PANEL_Y + .020, z + .002) for x, z in brow_pts]
    c.skin("Glare shield visor hood", [visor_front, visor_back], "black", thickness=0.005, smooth=True)

    # Tapered sheet-metal panel stanchion fairings with flanged lightening holes anchoring board to floor
    for sx_s, stag in ((-0.500, "PortOut"), (-0.140, "PortIn"), (0.140, "StbdIn"), (0.500, "StbdOut")):
        fairing_gusset_web(
            c, f"Panel stanchion web {stag}",
            (sx_s - 0.022, PANEL_Y + .018, 0.955), (sx_s + 0.022, PANEL_Y + .018, 0.955),
            (sx_s + 0.018, PANEL_Y + .018, FLOOR_Z + 0.015), (sx_s - 0.018, PANEL_Y + .018, FLOOR_Z + 0.015),
            thickness=0.009, mat_key="paint", flange_mat="frame", fastener_mat="fastener",
            holes=2, rivets=3, face_hint=(0, -1, 0),
        )
    c.box("Port lower switch apron", (-0.330, PANEL_Y + .012, 0.916), (.380, .020, .062),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))
    c.box("Starboard lower switch apron", (0.340, PANEL_Y + .012, 0.916), (.380, .020, .062),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))

    # 2. Shock-Mounted Luftwaffe Blind-Flying 6-Pack Sub-Panel (centered dead-on PILOT_X = -0.310!)
    blind_outline = [
        (-0.460, 1.022), (-0.158, 1.022), (-0.154, 1.045), (-0.154, 1.186),
        (-0.176, 1.198), (-0.442, 1.198), (-0.460, 1.178),
    ]
    c.plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .010, .010, "rubber", .002)
    c.plate("Blind-flying sub-panel backing", blind_outline, BLIND_Y, .016, "subpanel", .0025)
    b_face = c.mesh("Blind-flying sub-panel face", [(x, BLIND_Y - .0015, z) for x, z in blind_outline],
                    [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()
    for sx, sz in ((-0.448, 1.034), (-0.444, 1.186), (-0.166, 1.186), (-0.166, 1.034)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - .005, sz), .0064, .010, "rubber", 14)
        c.screw((sx, BLIND_Y - .011, sz), .0024)

    blind_dials = (
        ("Airspeed", -0.398, 1.150, 0.033, "needle", "black"),
        ("Horizon", -0.310, 1.152, 0.035, "horizon", "black"),
        ("Climb", -0.222, 1.150, 0.031, "needle", "black"),
        ("Altitude", -0.398, 1.068, 0.033, None, "black"),
        ("Direction", -0.310, 1.068, 0.034, "card", "black"),
        ("TurnBank", -0.222, 1.068, 0.031, None, "black"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat)

    # Dual Metric Luftwaffe Altimeter Needles (100 m main + km inset)
    c.face("Altimeter thousands inset", (-0.398, BLIND_Y - .009, 1.056), 0.0102, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.398, BLIND_Y - .0125, 1.056), 0.0092, .0008)
    c.needle("NeedleAltitude", (-0.398, BLIND_Y - .0145, 1.068), 0.029, .0014)
    c.disk("Altimeter center cap", (-0.398, BLIND_Y - .016, 1.068), .0032, .002, "black", 14)

    # Live SlipBall in Wendezeiger Turn & Slip inclinometer
    c.live.append(c.disk("SlipBall", (-0.222, BLIND_Y - .017, 1.056), .0034, .005, "ink", 18))

    # Yellow Junkers Ju 52/3m G6+HU Limits placard beneath blind-flying sub-panel
    c.placard_front("Limits", -0.310, PANEL_Y - .005, 1.005, 0.205, 0.021)

    # Undercarriage / Brake Indicator Box (Port outboard, X = -0.512, Z = 1.124)
    c.box("Undercarriage indicator box", (-0.512, PANEL_Y - .013, 1.124), (.092, .024, .052), "frame", .004)
    c.placard_front("GearFlap", -0.512, PANEL_Y - .027, 1.138, 0.078, 0.018)
    for gx, gname, gmat in (
        (-0.536, "GearDownLeft", "green"),
        (-0.512, "GearUp", "red"),
        (-0.488, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .026, 1.112), .0076, .005, "steel", 18)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .029, 1.112), .0054, .006, gmat, 18))

    # Port Doppelflügel Flap Indicator Gauge (X = -0.512, Z = 1.046)
    c.instrument("PortFlapInd", -0.512, PANEL_Y - .002, 1.046, 0.025, None, tile="FlapInd", flange_mat="frame")

    # Pilot 3-Axis Trim Indicator Pod beneath yellow limits placard (X = -0.310, Z = 0.966)
    c.box("Trim indicator pod", (-0.310, PANEL_Y - .015, 0.966), (.172, .038, .048), "frame", .005)
    c.instrument("PitchTrim", -0.358, PANEL_Y - .036, 0.966, 0.018, "needle", flange_mat="frame")
    c.instrument("RollTrim", -0.310, PANEL_Y - .036, 0.966, 0.018, "needle", flange_mat="frame")
    c.instrument("YawTrim", -0.262, PANEL_Y - .036, 0.966, 0.018, "needle", flange_mat="frame")

    # 3. CENTRAL 3×4 BMW 132A-3 TRIMOTOR ENGINE GAUGE MATRIX (X in [-0.07, +0.20])
    # Columns: Engine 1 Port (-0.025), Engine 2 Center Nose (+0.060), Engine 3 Starboard (+0.145)
    # Rows: RPM 0-3000 (1.174), Boost 0.6-1.6 ata (1.116), CHT 0-300 C (1.058), Oil Temp 0-120 C (1.000)
    eng_xs = (-0.025, 0.060, 0.145)
    for idx_e, ex in enumerate(eng_xs, start=1):
        c.instrument(f"Rpm{idx_e}", ex, PANEL_Y - .002, 1.174, 0.0225, "needle", tile=f"Rpm{idx_e}",
                     flange_mat="black", code_mat="red")
        c.instrument(f"Boost{idx_e}", ex, PANEL_Y - .002, 1.116, 0.0225, "needle", tile=f"Boost{idx_e}",
                     flange_mat="black", code_mat="red")
        c.instrument(f"Coolant{idx_e}", ex, PANEL_Y - .002, 1.058, 0.0220, "needle", tile=f"Coolant{idx_e}",
                     flange_mat="black", code_mat="green")
        c.instrument(f"OilTemp{idx_e}", ex, PANEL_Y - .002, 1.000, 0.0220, "needle", tile=f"OilTemp{idx_e}",
                     flange_mat="black", code_mat="oxide")
    c.box("Engine matrix divider L", (-0.075, PANEL_Y - .004, 1.088), (.007, .008, .236), "alloy", .001)
    c.box("Engine matrix divider R", (0.195, PANEL_Y - .004, 1.088), (.007, .008, .236), "alloy", .001)

    # 4. Starboard Co-Pilot Fuel, Clock, Electrical & Oxygen Panel Bank (color-coded Luftwaffe bezels!)
    stbd_dials = (
        ("FuelQtyPort", 0.258, 1.164, 0.027, None, "FuelQty", "black"),
        ("FuelQtyCenter", 0.342, 1.164, 0.027, None, "FuelQty", "black"),
        ("FuelQtyStbd", 0.426, 1.164, 0.027, None, "FuelQty", "black"),
        ("StbdClock", 0.258, 1.084, 0.027, None, "Clock", "black"),
        ("StbdVoltsAmps", 0.342, 1.084, 0.027, None, "VoltsAmps", "black"),
        ("StbdOxygen", 0.426, 1.084, 0.027, None, "Oxygen", "black"),
        ("StbdFlapInd", 0.500, 1.124, 0.024, None, "FlapInd", "black"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in stbd_dials:
        c.instrument(name, ix, PANEL_Y - .002, iz, ir, action, tile=tile_key,
                     flange_mat=fmat, code_mat=GLAZED_LUFTWAFFE_BEZEL_CODE.get(name))

    # Starboard Co-Pilot Lower Ignition / Starter / Fuel-Booster Toggle Switch Strip
    c.box("CoPilot panel switch plate", (0.370, PANEL_Y - .010, 0.994), (.255, .020, .048), "black", .004)
    for k in range(8):
        sx = 0.262 + k * 0.031
        c.disk("CoPilot switch nut", (sx, PANEL_Y - .021, 0.994), .0048, .005, "steel", 14)
        c.rod("CoPilot toggle dolly", (sx, PANEL_Y - .023, 0.994),
              (sx, PANEL_Y - .036, 1.002 if k % 2 == 0 else 0.986), .0020, "alloy", 10)
        if k < 3:
            c.box("Starter switch guard", (sx, PANEL_Y - .028, 0.998), (.013, .015, .020), "red", .002)

    # 5. Sculpted Center *Führerkompass* Magnetic Compass on Damped Cast Gimbal Bracket
    comp_x, comp_y, comp_z = 0.0, 2.635, 1.270
    c.box("Compass base flange", (comp_x, comp_y + 0.008, 1.216), (.078, .064, .012), "frame", .003)
    for cx_b in (-0.028, 0.028):
        hex_bolt(c, "Compass base bolt", (comp_x + cx_b, comp_y - 0.012, 1.222), (0, 0, 1), .0028, "fastener")
    c.tube("Compass damped gimbal yoke", [
        (comp_x - 0.042, comp_y, comp_z), (comp_x - 0.040, comp_y, comp_z - 0.038),
        (comp_x + 0.040, comp_y, comp_z - 0.038), (comp_x + 0.042, comp_y, comp_z),
    ], .0055, "alloy", 3)
    lathe(c, "Fuehrerkompass bowl", (comp_x, comp_y, comp_z), (0, 0, 1), [
        (.012, -.028), (.030, -.024), (.037, -.004), (.037, .020), (.031, .026), (.012, .026),
    ], "black", 28, smooth=True)
    lathe(c, "Fuehrerkompass ring", (comp_x, comp_y, comp_z + 0.024), (0, 0, 1), [
        (.026, -.002), (.039, -.002), (.039, .008), (.032, .011), (.026, .008),
    ], "brass", 28, smooth=True)
    c.disk("Fuehrerkompass bezel", (comp_x, comp_y - 0.033, comp_z), .024, .008, "steel", 22, (0, 1, 0))
    c.face("Fuehrerkompass card", (comp_x, comp_y - 0.038, comp_z), .021, "Compass")
    c.covers.append(c.face("Fuehrerkompass glass", (comp_x, comp_y - 0.041, comp_z), .020))

    # 6. SCULPTED TAPERED OVERHEAD TRIM / FUEL-COCK & BMW 132 MAGNETO CONSOLE FAIRING
    oh_y = 2.485
    oh_z = 1.462
    sculpted_overhead_console(
        c, "Overhead eyebrow switch box", 0.0, oh_y, oh_z, .544, .092, .044,
        lambda x_q: hull_top_z(x_q, oh_y, hull_bvh, skin_bvh) - 0.030,
        mat_body="frame", mat_face="black", fastener_mat="fastener", n_rivets=10,
    )
    c.placard_front("Overhead", 0.0, oh_y - .049, oh_z + .009, 0.240, 0.013)
    # Overhead fuel-cock / trim selector T-handle tucked under starboard side of overhead fairing
    c.rod("Overhead fuel-cock lever", (0.240, oh_y - .046, oh_z - .022),
          (0.240, oh_y - .060, oh_z - .046), .0038, "steel", 10)
    c.knob_sculpted("Overhead fuel-cock knob", 0.240, oh_y - .062, oh_z - .050, .0080, .0080, .0080, "yellow")
    cable_loom(c, "Overhead trim console loom", [
        (-0.268, oh_y + .012, oh_z + .015), (-0.380, 2.440, 1.472), (-0.480, 2.380, 1.448),
    ], strands=3, r=.0024, mat_key="rubber", clip_every=2, clip_mat="steel")

    # Port overhead: 6× BMW 132A-3 Dual Magneto Switches (M1/M2 pairs for Engines 1, 2, 3)
    for k in range(6):
        mx = -0.236 + k * 0.026
        c.disk("Overhead magneto nut", (mx, oh_y - .047, oh_z - 0.005), .0042, .005, "steel", 12)
        c.rod("Overhead magneto toggle", (mx, oh_y - .049, oh_z - 0.005),
              (mx, oh_y - .060, oh_z - 0.011 if k % 2 == 0 else oh_z + 0.002), .0020, "alloy", 10)

    # Center overhead: Generator / Fuel-Pressure / Pitot-Heat Warning Lamps
    for k, (lx, lcol) in enumerate((
        (-0.054, "amber"), (-0.018, "green"), (0.018, "red"), (0.054, "amber"),
    )):
        c.disk(f"Overhead warning lamp bezel {k}", (lx, oh_y - .047, oh_z - 0.006), .0080, .005, "steel", 16)
        c.disk(f"Overhead warning lamp {k}", (lx, oh_y - .051, oh_z - 0.006), .0058, .007, lcol, 16)

    # Starboard overhead: Pitot Heat, Cabin/Nav Lights & Master Battery Guarded Switches
    for k in range(6):
        tx = 0.098 + k * 0.027
        c.disk("Overhead nav switch nut", (tx, oh_y - .047, oh_z - 0.005), .0044, .005, "steel", 12)
        c.rod("Overhead nav toggle", (tx, oh_y - .049, oh_z - 0.005),
              (tx, oh_y - .060, oh_z - 0.011), .0020, "alloy", 10)
        if k in (0, 4, 5):
            c.box("Overhead switch guard", (tx, oh_y - .053, oh_z - 0.005),
                  (.011, .013, .016), "red" if k >= 4 else "yellow", .002)

    # Dual Windscreen Wiper Actuator Motors tucked cleanly under upper windscreen header
    for side_w, wtag in ((-1, "L"), (1, "R")):
        wx, wy = side_w * 0.310, 2.555
        tz_w = hull_top_z(wx, wy, hull_bvh, skin_bvh)
        wz = tz_w - 0.048
        c.box(f"Windscreen wiper motor {wtag}", (wx, wy, wz), (.052, .044, .030), "black", .005)
        c.rod(f"Windscreen wiper shaft {wtag}", (wx, wy + 0.018, wz + 0.003),
              (wx, wy + 0.036, wz + 0.005), .0048, "steel", 10)
        c.rod(f"Windscreen wiper bracket {wtag}", (wx, wy - 0.006, wz + 0.010),
              (wx, wy - 0.012, tz_w - 0.026), .0052, "frame", 10)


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

    # =========================================================================
    # 1. CENTRAL 3× BMW 132A-3 TRIMOTOR CONTROL PEDESTAL
    #    (X in [-0.122, +0.122], Y = 2.24 .. 2.63, rising from FLOOR_Z = 0.570 to Z = 0.945)
    # =========================================================================
    c.box("Junkers pedestal lower base", (0.0, 2.435, 0.725), (.226, .385, .310), "paint", .009)
    c.box("Junkers pedestal upper housing", (0.0, 2.445, 0.888), (.244, .395, .106), "frame", .009)
    c.box("Junkers pedestal top deck", (0.0, 2.445, 0.944), (.228, .380, .011), "black", .003)
    for side, side_tag in ((-1, "L"), (1, "R")):
        c.box(f"Pedestal floor flange {side_tag}",
              (side * 0.124, 2.435, FLOOR_Z + 0.024), (.024, .355, .030), "frame", .003)
        fairing_gusset_web(
            c, f"Pedestal side cheek web {side_tag}",
            (side * 0.120, 2.615, 0.935), (side * 0.120, 2.260, 0.935),
            (side * 0.118, 2.285, FLOOR_Z + 0.036), (side * 0.118, 2.595, FLOOR_Z + 0.036),
            thickness=0.006, mat_key="paint", flange_mat="frame", fastener_mat="fastener",
            holes=2, rivets=5, face_hint=(side, 0, 0),
        )
        for fy in (2.28, 2.435, 2.59):
            hex_bolt(c, f"Pedestal floor bolt {side_tag}",
                     (side * 0.128, fy, FLOOR_Z + 0.040), (0, 0, 1), .0038, "alloy")

    # Iconic Junkers Gated Tri-Motor Quadrant with raised arched throttle gate housing & corner hex bolts
    gated_quadrant_deck(
        c, "Trimotor quadrant", 0.0, 2.505, 0.964, .226, .210,
        [
            ("Throttle 1", -0.082, .154), ("Throttle 2", -0.056, .154), ("Throttle 3", -0.030, .154),
            ("Mixture pitch 1", 0.002, .138), ("Mixture pitch 2", 0.026, .138), ("Mixture pitch 3", 0.050, .138),
            ("Fuel cutoff 1", 0.074, .122), ("Fuel cutoff 2", 0.088, .122), ("Fuel cutoff 3", 0.102, .122),
        ],
        mat_housing="frame", mat_plate="alloy", fastener_mat="fastener", height=0.036,
    )
    # Raised cast-RLM 02 arched gate drum shrouding the 3 BMW 132A-3 throttle tracks (IL-2 ju52-3m/03!)
    for tx_g in (-0.095, -0.069, -0.043, -0.017):
        c.disk("Throttle arched gate cheek", (tx_g, 2.505, 0.986), .062, .009, "paint", 22, (1, 0, 0))

    # 1a. 3-Lever BMW 132A-3 Throttle Quadrant (yellow spherical Luftwaffe knobs like IL-2 ju52-3m/02, 03!)
    for idx_t, tx in enumerate((-0.082, -0.056, -0.030), start=1):
        dz_c = 0.007 if idx_t == 2 else 0.0
        c.tube(f"Throttle lever {idx_t}", [
            (tx, 2.506, 0.986), (tx, 2.522, 1.055), (tx, 2.536, 1.106 + dz_c),
        ], .0050, "steel", 3)
        c.disk(f"Throttle collar {idx_t}", (tx, 2.528, 1.072 + dz_c * 0.5), .0068, .007, "brass", 16, (0, 0, 1))
        c.knob_sculpted(f"Throttle yellow ball {idx_t}", tx, 2.538, 1.112 + dz_c, .0110, .0110, .0115, "yellow")

    # 1b. 3-Lever Mixture / Prop-Pitch Quadrant (blue spherical knobs like IL-2 ju52-3m/03!)
    for idx_p, px_l in enumerate((0.002, 0.026, 0.050), start=1):
        c.rod(f"Mixture pitch lever {idx_p}", (px_l, 2.492, 0.986), (px_l, 2.504, 1.066), .0040, "alloy", 12)
        c.knob_sculpted(f"Mixture pitch knob {idx_p}", px_l, 2.506, 1.074, .0095, .0095, .0100, "blue")
        c.disk(f"Mixture pitch ring {idx_p}", (px_l, 2.500, 1.048), .0058, .006, "steel", 14, (0, 0, 1))

    # 1c. 3× Red Emergency Fuel Cut-Off Handles (`Brandhähne 1-3`, Starboard edge X = +0.074, +0.088, +0.102)
    for idx_c, cx_l in enumerate((0.074, 0.088, 0.102), start=1):
        c.rod(f"Fuel cutoff lever {idx_c}", (cx_l, 2.480, 0.986), (cx_l, 2.488, 1.050), .0034, "steel", 10)
        c.knob_sculpted(f"Fuel cutoff handle {idx_c}", cx_l, 2.490, 1.057, .0065, .0065, .0085, "red")

    # Knurled quadrant friction lock handwheel on port cheek + Pedestal etched placard
    knurled_handwheel(c, "Quadrant friction wheel", (-0.128, 2.505, 0.964), (1, 0, 0),
                      radius=.023, rim_r=.0048, mat_key="black", teeth=24, spokes=4, spoke_mat="brass",
                      hub_r=.009, hub_len=.008)
    c.placard_console("Pedestal", 0.0, 2.378, 0.952, 0.032, 0.198, side=0)

    # 1d. Aft Pedestal Deck: Engine Carb-Heat / Cowl-Flap Levers & Trim Placard (Y = 2.26 .. 2.36)
    c.box("Aft pedestal control deck", (0.0, 2.308, 0.958), (.210, .100, .022), "frame", .005)
    c.box("Aft pedestal faceplate", (0.0, 2.308, 0.971), (.196, .086, .006), "black", .002)
    for idx_h, hx in enumerate((-0.064, -0.022, 0.020), start=1):
        c.disk(f"Carb heat bezel {idx_h}", (hx, 2.326, 0.976), .0075, .005, "steel", 14, (0, 0, 1))
        c.rod(f"Carb heat lever {idx_h}", (hx, 2.326, 0.978), (hx, 2.338, 1.022), .0038, "steel", 12)
        c.knob_sculpted(f"Carb heat knob {idx_h}", hx, 2.340, 1.028, .0070, .0070, .0080, "yellow")
    # Red emergency fire shut-off T-handle on starboard aft pedestal
    c.box("Fire shutoff housing", (0.068, 2.310, 0.982), (.054, .064, .022), "yellow", .004)
    c.rod("Fire shutoff stem", (0.068, 2.310, 0.992), (0.068, 2.310, 1.036), .0050, "steel", 12)
    c.rod("Fire shutoff T-handle", (0.068, 2.286, 1.034), (0.068, 2.334, 1.034), .0078, "red", 16)
    c.placard_console("Trim", 0.0, 2.275, 0.976, 0.022, 0.140, side=0)

    # 1e. Iconic Large Knurled Spoked Junkers Tailplane Trim Handwheel (Port), Doppelflügel Flap Wheel (Stbd) & Rudder Trim!
    knurled_handwheel(c, "Junkers tailplane trim handwheel", (-0.138, 2.355, 0.878), (1, 0, 0),
                      radius=.094, rim_r=.0092, mat_key="black", teeth=52, spokes=4, spoke_mat="alloy",
                      hub_r=.015, hub_len=.015)
    c.disk("Tailplane trim crank knob", (-0.156, 2.427, 0.938), .0085, .024, "yellow", 14, (1, 0, 0))

    knurled_handwheel(c, "Junkers Doppelfluegel flap wheel", (0.138, 2.355, 0.878), (1, 0, 0),
                      radius=.088, rim_r=.0088, mat_key="black", teeth=48, spokes=4, spoke_mat="alloy",
                      hub_r=.015, hub_len=.015)
    c.disk("Doppelfluegel flap crank knob", (0.156, 2.423, 0.934), .0085, .024, "red", 14, (1, 0, 0))

    knurled_handwheel(c, "Rudder trim wheel", (0.0, 2.238, 0.878), (0, 1, 0),
                      radius=.052, rim_r=.0072, mat_key="black", teeth=32, spokes=4, spoke_mat="brass",
                      hub_r=.014, hub_len=.014)
    # 3 red star-shaped Feuerlöschhähne fire-extinguisher handwheels on aft-facing pedestal bulkhead (IL-2 ju52-3m/03)
    for fx_s, fz_s in ((-0.056, 0.740), (0.056, 0.740), (0.0, 0.676)):
        knurled_handwheel(c, "Fire extinguisher handwheel", (fx_s, 2.238, fz_s), (0, 1, 0),
                          radius=.020, rim_r=.0045, mat_key="red", teeth=12, spokes=4, spoke_mat="red",
                          hub_r=.007, hub_len=.008)

    # =========================================================================
    # 2. PORT & STARBOARD SIDEWALL CONSOLE SHELVES (Y = 1.90 .. 2.62, Z_top = 0.880)
    # =========================================================================
    con_ys = [1.90, 2.14, 2.38, 2.62]
    for side, sfx, ix, z_top, z_bot in (
        (-1, "Port", 0.545, 0.880, 0.710),
        (1, "Starboard", 0.545, 0.880, 0.710),
    ):
        top_rings, front_rings = [], []
        for cy in con_ys:
            ox_t = min(hull_outer_x(cy, z_top, hull_bvh, skin_bvh), 0.76) - 0.040
            ox_b = min(hull_outer_x(cy, z_bot, hull_bvh, skin_bvh), 0.76) - 0.040
            if side < 0:
                top_rings.append([(-ox_t, cy, z_top), (-ix, cy, z_top)])
                front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_b, cy, z_bot)])
            else:
                top_rings.append([(ix, cy, z_top), (ox_t, cy, z_top)])
                front_rings.append([(ox_b, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{sfx} console deck", top_rings, "black", thickness=0.008, smooth=False)
        c.skin(f"{sfx} console carcass", front_rings, "paint", thickness=0.008, smooth=False)
        for cy in (con_ys[0], con_ys[-1]):
            ox_t = min(hull_outer_x(cy, z_top, hull_bvh, skin_bvh), 0.76) - 0.040
            ox_b = min(hull_outer_x(cy, z_bot, hull_bvh, skin_bvh), 0.76) - 0.040
            c.plate(f"{sfx} console end bulkhead", [
                (side * ix, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * ix, z_top),
            ], cy, .009, "frame", .0015)

    # =========================================================================
    # 3. PORT PILOT SIDEWALL CONSOLE:
    #    - FuG 10 Radio / Intercom Switchbox + Coiled Headset Cord
    #    - Mechanical Parking Brake Lever (`Feststellbremse`)
    #    - Luftwaffe Höhenatemgerät Oxygen Regulator & Corrugated Hose
    #    - Riveted Duralumin & Aviator Leather Chart Pocket
    # =========================================================================
    c.box("FuG10 radio intercom box", (-0.630, 2.500, 0.908), (.130, .165, .048), "frame", .006)
    c.box("FuG10 radio faceplate", (-0.630, 2.500, 0.934), (.116, .150, .007), "black", .002)
    c.placard_console("Radio", -0.630, 2.382, 0.888, 0.038, 0.126, side=0)
    c.disk("FuG10 selector dial", (-0.614, 2.524, 0.941), .019, .011, "black", 20, (0, 0, 1))
    c.box("FuG10 selector pointer", (-0.614, 2.524, 0.948), (.032, .007, .007), "alloy", .0015)
    c.disk("FuG10 tuning knob", (-0.614, 2.472, 0.941), .014, .011, "black", 18, (0, 0, 1))
    for jy in (2.452, 2.488, 2.524):
        c.disk("FuG10 headset jack", (-0.664, jy, 0.940), .0068, .007, "brass", 14, (0, 0, 1))
    c.tube("FuG10 headset cord", [
        (-0.664, 2.488, 0.943), (-0.680, 2.410, 0.928), (-0.686, 2.310, 0.904), (-0.674, 2.210, 0.888),
    ], .0040, "rubber", 3)

    # Mechanical Wheel Parking Brake Lever (`Feststellbremse`) & Ratchet Quadrant (Y = 2.22 .. 2.34)
    c.box("Parking brake ratchet housing", (-0.626, 2.280, 0.906), (.098, .108, .044), "steel", .004)
    c.disk("Parking brake pivot boss", (-0.626, 2.280, 0.930), .015, .013, "brass", 18, (0, 0, 1))
    c.rod("Parking brake lever", (-0.626, 2.280, 0.934), (-0.626, 2.250, 1.022), .0062, "steel", 12)
    c.knob_sculpted("Parking brake handle", -0.626, 2.246, 1.030, .0102, .0102, .015, "red")

    # Luftwaffe Höhenatemgerät Oxygen Regulator & Corrugated Rubber Hose (Y = 1.94 .. 2.14)
    c.box("Pilot oxygen regulator", (-0.640, 2.040, 0.918), (.120, .134, .070), "oxygen_blue", .007)
    c.placard_console("Oxygen", -0.630, 2.170, 0.888, 0.120, 0.036, side=-1)  # clear of the regulator box (y <= 2.107)
    c.disk("Pilot oxygen flow valve", (-0.576, 2.040, 0.918), .016, .011, "blue", 18, (1, 0, 0))
    c.disk("Pilot oxygen pressure bezel", (-0.576, 2.080, 0.926), .015, .007, "steel", 18, (1, 0, 0))
    ox_clip = min(hull_outer_x(1.720, 0.912, hull_bvh, skin_bvh), 0.78) - 0.038
    corrugated_hose(c, "Pilot corrugated oxygen hose", [
        (-0.640, 1.974, 0.912), (-0.672, 1.905, 0.896), (-0.696, 1.815, 0.898), (-ox_clip + 0.016, 1.720, 0.912),
    ], r=.0096, mat_key="rubber", pitch=.009, depth=.18, per_seg=8)
    c.box("Pilot oxygen hose clip", (-ox_clip + 0.008, 1.720, 0.912), (.048, .040, .034), "frame", .003)

    # Riveted Duralumin & Leather Pilot Chart Pocket along Port Sidewall (Y = 2.24..2.44)
    ox_map = min(hull_outer_x(2.340, 0.955, hull_bvh, skin_bvh), 0.76) - 0.068
    c.box("Port pilot chart pocket", (-ox_map, 2.340, 0.952), (.026, .182, .068), "alloy", .004)
    c.box("Port chart pocket flap", (-ox_map + 0.010, 2.340, 0.984), (.011, .170, .016), "leather", .003, smooth=True)

    # =========================================================================
    # 4. STARBOARD CO-PILOT ELECTRICAL CIRCUIT-BREAKER (`Bordnetz`) &
    #    3-ENGINE FUEL-SELECTOR PANEL (`Kraftstoffhähne`)
    # =========================================================================
    ox_stbd = min(hull_outer_x(2.48, 1.04, hull_bvh, skin_bvh) - 0.056, 0.595)
    c.box("CoPilot electrical fuel board", (ox_stbd, 2.210, 0.962), (.020, .540, .148), "subpanel", .005)
    c.box("CoPilot board frame", (ox_stbd + 0.009, 2.210, 0.962), (.012, .554, .162), "frame", .004)
    c.placard_console("FuelBus", 0.625, 2.555, 0.888, 0.038, 0.132, side=0)

    # 24V Bus Voltmeter & Fuel Totaliser Dials mounted facing port (-X) on Starboard Wall Board
    for dy, tile_k, dname in (
        (2.420, "VoltsAmps", "CoPilot wall voltmeter"),
        (2.330, "FuelQty", "CoPilot fuel totaliser"),
    ):
        c.disk(f"{dname} bezel", (ox_stbd - 0.013, dy, 0.992), .027, .012, "black", 22, (1, 0, 0))
        c.face_side(f"{dname} dial", (ox_stbd - 0.020, dy, 0.992), .022, tile_k, facing_x=-1.0)

    # 6× Color-Coded Junkers Fuel Tank Selector Cocks (Port Wing / Center / Starboard Wing / Reserve / Cross-Feed / Aux)
    for idx_v, (vy, vz, vcol) in enumerate((
        (2.220, 0.998, "red"), (2.135, 0.998, "red"), (2.050, 0.998, "red"),
        (2.220, 0.928, "yellow"), (2.135, 0.928, "yellow"), (2.050, 0.928, "red"),
    ), start=1):
        c.disk(f"Fuel selector cock boss {idx_v}", (ox_stbd - 0.014, vy, vz), .014, .011, "brass", 18, (1, 0, 0))
        c.box(f"Fuel selector cock handle {idx_v}", (ox_stbd - 0.025, vy, vz), (.010, .038, .010), vcol, .003)
        c.disk(f"Fuel selector cock nut {idx_v}", (ox_stbd - 0.032, vy, vz), .0045, .005, "steel", 12, (1, 0, 0))

    # Copper & yellow fuel-manifold plumbing pipes along starboard console base
    for j, vx in enumerate((0.578, 0.562)):
        c.tube(f"CoPilot fuel manifold pipe {j}", [
            (vx, 1.920, 0.888), (vx, 2.160, 0.888), (vx, 2.400, 0.888), (vx, 2.600, 0.888),
        ], .0054, "copper" if j == 0 else "yellow", 3)

    # Guarded Luftwaffe Bordnetz 4×5 Electrical Circuit-Breaker & Fuse Bank on Forward Starboard Console (Y = 2.30 .. 2.52)
    c.box("Bordnetz breaker chassis", (0.625, 2.410, 0.908), (.128, .204, .046), "frame", .007)
    c.box("Bordnetz breaker Bakelite", (0.625, 2.410, 0.933), (.116, .190, .007), "black", .002)
    for row_i, rx in enumerate((0.586, 0.611, 0.636, 0.661)):
        for col_i in range(5):
            by = 2.334 + col_i * 0.038
            c.disk("Breaker collar", (rx, by, 0.939), .0060, .005, "steel", 14, (0, 0, 1))
            c.disk("Breaker plunger", (rx, by, 0.944), .0040, .009, "black", 12, (0, 0, 1))
            c.disk("Breaker cap", (rx, by, 0.950), .0029, .003,
                   "red" if (row_i == 0 and col_i in (0, 3)) else "ink", 10, (0, 0, 1))
        c.tube("Breaker guard rail", [
            (rx - 0.009, 2.322, 0.936), (rx - 0.009, 2.326, 0.954),
            (rx - 0.009, 2.494, 0.954), (rx - 0.009, 2.498, 0.936),
        ], .0019, "steel", 2)

    # Starboard Co-Pilot Hand Fuel Wobble Pump & Oxygen Regulator (Y = 1.94 .. 2.26)
    c.box("Fuel wobble pump body", (0.612, 2.185, 0.906), (.052, .106, .046), "alloy", .005)
    c.rod("Fuel wobble pump handle", (0.612, 2.185, 0.928), (0.612, 2.150, 1.032), .0060, "steel", 14)
    c.knob_sculpted("Fuel wobble pump grip", 0.612, 2.148, 1.039, .0100, .0100, .014, "yellow")

    c.box("CoPilot oxygen regulator", (0.635, 2.000, 0.918), (.114, .120, .070), "oxygen_blue", .007)
    c.disk("CoPilot oxygen valve", (0.576, 2.000, 0.918), .015, .011, "blue", 16, (1, 0, 0))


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
