"""Build the showcase Heinkel He 111 H-16 Bomber cockpit (A1+AF, KG 53 "Legion Condor", twin Jumo 211F-2, mid-1944).

Fitted directly to `he111-h16_lod0.glb` exterior BVHs (`ExteriorSkin`, `ExteriorGlass`,
`ExteriorFrame`) so the iconic stepless geodesic *Bugkanzel* flight deck —
port-seated pilot station (`X = -0.320 m`), compact recessed Luftwaffe `Gerätebrett`
(6-pack + paired Jumo 211F-2 engine gauges + live `Fahrwerk` lamps + 3-axis trim pod),
iconic He 111 overhead-angled *Führer-Tochterkompaß* & switch panel suspended from the
upper Bugkanzel arch, dead-center **Revi C/12D** reflector sight (`0.00 mm` lateral &
vertical offset), Heinkel swing-over horn control column & cast Luftwaffe pedals, port
twin Jumo 211F-2 throttle/prop-pitch/radiator quadrant + spoked trim wheels + `Fahrwerk` /
`Landeklappen` selector, starboard `Bordnetz` guarded circuit breakers + `FuG 10 / PeilG V`
radio rack + `Höhenatemgerät` oxygen regulator & corrugated hose, glazed *Bugkanzel*
starboard bombardier prone leather pad + `Lotfe 7C` tachometric bombsight + offset port
nose `Kugellafette` spherical MG mount interior ring, stepless geodesic *Bugkanzel*
glazing & bay-segmented tubular framing, flush canopy sill coaming rails, starboard
observer jump seat, and aft armoured pilot seat & bulkhead — seals cleanly with zero
exterior skin penetration and zero floating parts while preserving every live node and
material contract expected by `FighterCockpit.cs` (`Fit.He111`).

100% original geometry & procedural textures (Protected ADR-0015, zero external images,
zero swastikas).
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
        fairing_gusset_web,
        gated_quadrant_deck,
        hex_bolt,
        knurled_handwheel,
        overhead_latch_assembly,
        padded_roll,
        rivet_frame_strip,
        sculpted_headrest,
        sculpted_overhead_console,
        sculpted_reflector_sight,
    )


# ---------------------------------------------------------------------------
# Authoritative Heinkel He 111 H-16 Bugkanzel Coordinates (Blender Frame)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG (NOSE_Y = 4.805).
# ---------------------------------------------------------------------------

PILOT_X = -0.320
PILOT_EYE = (-0.320, 2.150, 0.440)
OBSERVER_X = 0.340
FLOOR_Z = -0.660
PANEL_Y = 2.880
BLIND_Y = 2.862
AFT_BULKHEAD_Y = 0.760
BUGKANZEL_JUNCTION_Y = 2.765


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Luftwaffe Twin Jumo 211F-2 Dial & Placard Atlas (6x6 = 36 tiles)
# Calibrated 1:1 to FighterCockpit.cs Fit.He111 sweeps (km/h, m, m/s, U/min 500-3000,
# ata 0.6-1.6, coolant 40-140 C, oil 0-120 C, 3-axis trim).
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "he111-h16"
ART_PX = 512

# Exact SpeedMarks & SpeedAngles from FighterCockpit.cs
GER_SPEED_MARKS = (100, 150, 200, 300, 400, 500, 600, 700, 750)
GER_SPEED_ANGLES = (-144, -132, -110, -60, -8, 44, 94, 132, 150)

# Exact ClimbMarks & ClimbAngles from FighterCockpit.cs (m/s)
GER_CLIMB_MARKS = (30, 20, 10, 5, 0, 5, 10, 20, 30)
GER_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# (title, unit, marks, angles_cw_from_12, minor_divisions)
HE111_DIALS: dict[str, tuple] = {
    "Airspeed": ("FAHRT", "km/h", GER_SPEED_MARKS, GER_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("STEIGT/SINKT", "m/s", GER_CLIMB_MARKS, GER_CLIMB_ANGLES, 2),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("TOCHTERKOMPASS", "FÜHRER", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "TurnSlip": ("WENDEZEIGER", "L             R", (), (), 1),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    # FighterCockpit.cs Fit.He111: Linear(rpm, 500, 3000, -135, 135) — Jumo 211F-2
    "RpmLeft": ("DREHZAHL L", "U/min ×100", (5, 10, 15, 20, 25, 30), tuple(range(-135, 136, 54)), 5),
    "RpmRight": ("DREHZAHL R", "U/min ×100", (5, 10, 15, 20, 25, 30), tuple(range(-135, 136, 54)), 5),
    # FighterCockpit.cs Fit.He111: Linear(ata, 0.6, 1.6, -135, 135) — Jumo 211F-2 (max 1.42 ata)
    "BoostLeft": ("LADEDRUCK L", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6"),
                  tuple(range(-135, 136, 54)), 4),
    "BoostRight": ("LADEDRUCK R", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6"),
                   tuple(range(-135, 136, 54)), 4),
    # FighterCockpit.cs Fit.He111: Linear(coolantC, 40, 140, -135, 135)
    "CoolantLeft": ("KÜHLSTOFF L", "°C", (40, 60, 80, 100, 120, 140), tuple(range(-135, 136, 54)), 4),
    "CoolantRight": ("KÜHLSTOFF R", "°C", (40, 60, 80, 100, 120, 140), tuple(range(-135, 136, 54)), 4),
    # FighterCockpit.cs Fit.He111: Linear(oilC, 0, 120, -135, 135)
    "OilTempLeft": ("SCHMIERST. L", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "OilTempRight": ("SCHMIERST. R", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "Fuel": ("KRAFTSTOFF", "Liter ×100", (0, 6, 12, 18, 24, 30), tuple(range(-135, 136, 54)), 4),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    # He 111 H-16 Teil 9A p12 Führergerätetafel: Fernkurskreisel, FuG 101 El-Höhenmesser,
    # Zielfluggerät/PeilG, Notwendezeiger and Kurszeiger
    "Fernkurs": ("FERNKURS", "KURSKREISEL", (), (), 1),
    "ElHeight": ("EL-HÖHENMESSER", "FuG 101 · m", (0, 300, 600, 900, 1200, 1500),
                 tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "Zielflug": ("ZIELFLUGGERÄT", "PEILUNG", ("L", "", "0", "", "R"), (-90, -45, 0, 45, 90), 2),
    "NotWende": ("NOTWENDEZEIGER", "L / R", (), (), 1),
    "Kurszeiger": ("KURSZEIGER", "KURS", ("-30", "-15", "0", "15", "30"), (-90, -45, 0, 45, 90), 2),
    "PitchTrim": ("HÖHENTRIMM", "KOPF / SCHW", ("K", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("QUERTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("SEITENTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "RadioDial": ("FuG 10 / PeilG", "kHz", (300, 400, 500, 600, 3000, 6000), tuple(range(-135, 136, 54)), 4),
    "LotfeDial": ("LOTFE 7C", "VORHALT °", (0, 10, 20, 30, 40, 50, 60), tuple(range(-135, 136, 45)), 5),
}

HE111_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # He 111 H-16 Vmax ~440 km/h, Vne ~500 km/h
    "Airspeed": [(-60, 14, (64, 156, 74)), (14, 44, (210, 166, 52)), (44, 150, (202, 46, 36))],
    # Jumo 211F-2 RPM 500-3000: green 1800-2250 (+5..+54), yellow 2250-2600 (+54..+92), red 2600-3000 (+92..+135)
    "RpmLeft": [(5, 54, (64, 156, 74)), (54, 92, (210, 166, 52)), (92, 135, (202, 46, 36))],
    "RpmRight": [(5, 54, (64, 156, 74)), (54, 92, (210, 166, 52)), (92, 135, (202, 46, 36))],
    # Jumo 211F-2 MAP 0.6-1.6 ata: green 0.9-1.25 (-54..+41), yellow 1.25-1.42 (+41..+86), red 1.42-1.6 (+86..+135)
    "BoostLeft": [(-54, 41, (64, 156, 74)), (41, 86, (210, 166, 52)), (86, 135, (202, 46, 36))],
    "BoostRight": [(-54, 41, (64, 156, 74)), (41, 86, (210, 166, 52)), (86, 135, (202, 46, 36))],
    # Coolant 40-140 C: green 60-95 (-81..+14), yellow 95-115 (+14..+68), red 115-140 (+68..+135)
    "CoolantLeft": [(-81, 14, (64, 156, 74)), (14, 68, (210, 166, 52)), (68, 135, (202, 46, 36))],
    "CoolantRight": [(-81, 14, (64, 156, 74)), (14, 68, (210, 166, 52)), (68, 135, (202, 46, 36))],
    # Oil Temp 0-120 C: green 40-80 (-45..+45), yellow 80-95 (+45..+79), red 95-120 (+79..+135)
    "OilTempLeft": [(-45, 45, (64, 156, 74)), (45, 79, (210, 166, 52)), (79, 135, (202, 46, 36))],
    "OilTempRight": [(-45, 45, (64, 156, 74)), (45, 79, (210, 166, 52)), (79, 135, (202, 46, 36))],
    "Fuel": [(-135, -88, (202, 46, 36))],
    "Oxygen": [(-135, -80, (202, 46, 36)), (-45, 135, (56, 138, 188))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234",
    "Altitude": "Fl.22320",
    "Climb": "Fl.22382",
    "RpmLeft": "Fl.22266",
    "RpmRight": "Fl.22266",
    "BoostLeft": "Fl.22371",
    "BoostRight": "Fl.22371",
    "CoolantLeft": "Fl.20342",
    "CoolantRight": "Fl.20342",
    "OilTempLeft": "Fl.20345",
    "OilTempRight": "Fl.20345",
    "Fuel": "Fl.20723",
    "Oxygen": "Fl.30420",
    "RadioDial": "Ln.21002",
    "LotfeDial": "Fl.52640",
}

# Authentic Heinkel He 111 H-16 German stencils (zero swastikas): (line1, line2, aspect, style)
HE111_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Sight": ("REVI C/12D", "REFLEXVISIER · Fl.52950", 3.0, "dark"),
    "BombSwitch": ("BOMBENABWURF · PVC 1006", "EINZEL · REIHE · NOTWURF", 6.0, "red"),
    "Lotfe": ("LOTFE 7C  /  PeilG V", "BOMBENZIELGERÄT · BUGKANZEL", 4.07, "dark"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 4.18, "dark"),
    "Power": ("2× JUMO 211 F-2 LEISTUNGSHEBEL", "GAS · DREHZAHL · KÜHLER", 3.75, "dark"),
    "Trim": ("HÖHEN- / SEITENTRIMM", "KOPF · SCHWANZ · L / R", 4.64, "dark"),
    "Flap": ("LANDEKLAPPEN / FAHRWERK", "EIN  ·  START  ·  AUS", 3.31, "dark"),
    "Electrical": ("BORDNETZ — SELBSTSCHALTER", "ANLASSER · BOMBEN · FUNK · LICHT", 3.91, "dark"),
    "Radio": ("FuG 10  /  PeilG V  /  FuG 25a", "LANGWELLE · KURZWELLE · EIGENVERST.", 4.6, "dark"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF  AUF / ZU", 3.2, "blue"),
    "Magneto": ("ZÜNDUNG JUMO 211 F-2", "0 · M1 · M2 · M1+2", 5.27, "dark"),
    "Warning": ("HEINKEL He 111 H-16 · A1+AF", "2× JUMO 211 F-2 · MAX 1.42 ata · 500 km/h", 6.77, "yellow"),
    "KursLamps": ("KURSSTEUERUNG · STAUROHRHEIZUNG", "WARNLAMPEN · TEST", 4.8, "red"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(HE111_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(HE111_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_he111_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Luftwaffe He 111 H-16 Twin Jumo 211F-2 dial & placard atlas."""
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

    for idx, (name, spec) in enumerate(HE111_DIALS.items()):
        rng = random.Random(idx * 151 + 11116)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(20, 29) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                if name == "RadioDial":
                    tpx[xx, yy] = (max(14, v + 5), max(18, v + 9), max(12, v - 2))
                else:
                    tpx[xx, yy] = (max(12, v - 1), max(14, v), max(16, v + 2))

        draw = ImageDraw.Draw(tile)
        ink = (236, 230, 186)
        muted = (166, 164, 140)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 60), width=2)

        for a0, a1, col in HE111_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                fsize = 20 if name == "RadioDial" else (32 if len(marks) <= 7 else (26 if len(marks) <= 10 else 24))
                draw.text(dial_pt(angle, 154), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 198 if is_half else 207
                        draw.line((dial_pt(sub, 223), dial_pt(sub, r_in)),
                                  fill=ink if is_half else muted, width=4 if is_half else 3)

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "TurnSlip"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 50, 54), outline=(82, 86, 90), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label and name not in {"TurnSlip", "Clock"}:
            f_lbl = fonts[22 if len(label) > 12 else (26 if len(label) > 9 else 30)]
            draw.text((c, 194 if name in {"PitchTrim", "RollTrim", "YawTrim"} else 188),
                      label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name not in {"TurnSlip", "Clock"}:
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in FL_CODES:
            draw.text((c, 392), FL_CODES[name], font=fonts[16], fill=(118, 122, 116), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 192
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "TurnSlip":
            draw.arc((88, 168, 424, 372), 38, 142, fill=(64, 68, 70), width=20)
            draw.arc((88, 168, 424, 372), 39, 141, fill=muted, width=7)
            for xx in (214, 298):
                draw.line((xx, 332, xx, 376), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                r_in = 190 if ang in (-45, 0, 45) else 204
                draw.line((dial_pt(ang, 222), dial_pt(ang, r_in)), fill=ink, width=5)
            draw.text((c - 104, 128), "L", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c + 104, 128), "R", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c, 226), "WENDEZEIGER", font=fonts[24], fill=ink, anchor="mm")
            draw.line((c, c + 36, c, 94), fill=ink, width=10)
            draw.ellipse((c - 18, c - 18, c + 18, c + 18), fill=(36, 38, 40), outline=ink, width=4)

        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(34, 38, 42), outline=muted, width=5)
            draw.line((c, 160, c, 194), fill=ink, width=6)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 74), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 114, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)

        elif name == "Fernkurs":
            draw.ellipse((c - 176, c - 176, c + 176, c + 176), outline=(72, 78, 76), width=3)
            draw.ellipse((c - 130, c - 130, c + 130, c + 130), outline=muted, width=2)
            for ang, glbl in ((0, "N"), (90, "O"), (180, "S"), (270, "W")):
                gx, gy = dial_pt(ang, 150)
                draw.text((gx, gy), glbl, font=fonts[30], fill=ink, anchor="mm")
            for deg in range(0, 360, 30):
                draw.line((dial_pt(deg, 176), dial_pt(deg, 156)), fill=muted, width=4)
            draw.polygon([(c, c - 108), (c - 22, c), (c + 22, c)], fill=ink)
            draw.polygon([(c, c + 108), (c - 15, c), (c + 15, c)], fill=muted)
            draw.line((c - 80, c, c + 80, c), fill=(206, 178, 74), width=6)
            draw.ellipse((c - 12, c - 12, c + 12, c + 12), fill=(36, 38, 40), outline=ink, width=3)
            draw.text((c, 380), "FERNKURS", font=fonts[18], fill=muted, anchor="mm")

        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8,
                                   fill=(36, 40, 42), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name == "RadioDial":
            draw.ellipse((c - 170, c - 170, c + 170, c + 170), outline=(196, 168, 72), width=4)
            draw.ellipse((c - 115, c - 115, c + 115, c + 115), outline=(112, 134, 96), width=3)
            for deg in range(-135, 136, 15):
                draw.line((dial_pt(deg, 170), dial_pt(deg, 150)), fill=(224, 196, 98), width=3)
            draw.line((c, 58, c, 240), fill=(214, 58, 42), width=5)
            draw.ellipse((c - 24, c - 24, c + 24, c + 24), fill=(42, 46, 44), outline=ink, width=3)

        elif name == "LotfeDial":
            draw.ellipse((c - 132, c - 132, c + 132, c + 132), outline=(146, 154, 132), width=3)
            draw.line((c - 120, c, c + 120, c), fill=(116, 122, 112), width=2)
            draw.line((c, c - 120, c, c + 120), fill=(116, 122, 112), width=2)
            px1, py1 = dial_pt(22.0, 166)
            px0, py0 = dial_pt(202.0, 32)
            draw.line((px0, py0, px1, py1), fill=(236, 212, 92), width=7)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)

        elif name in {"Fuel", "Oxygen", "Clock", "ElHeight", "Zielflug", "Kurszeiger", "NotWende"}:
            if name == "Clock":
                draw.text((c, 168), "Bo-Uk 1", font=fonts[20], fill=muted, anchor="mm")
                draw.ellipse((c - 52, c + 44, c + 52, c + 148), outline=muted, width=3)
                draw.line((c, c + 96, c + 22, c + 70), fill=ink, width=4)
                for ang_c, rad_c, wid_c in ((300.0, 126, 10), (60.0, 174, 7)):
                    x1, y1 = dial_pt(ang_c, rad_c)
                    x0, y0 = dial_pt(ang_c + 180, 28)
                    draw.line((x0, y0, x1, y1), fill=ink, width=wid_c)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
            else:
                ang_park = {"Fuel": 64.0, "Oxygen": 56.0, "ElHeight": 42.0,
                            "Zielflug": 0.0, "Kurszeiger": 0.0, "NotWende": 0.0}[name]
                if name == "NotWende":
                    for tx in (c - 74, c, c + 74):
                        draw.rectangle((tx - 7, 68, tx + 7, 102), fill=ink)
                    draw.arc((100, 220, 412, 362), 34, 146, fill=(42, 46, 44), width=36)
                    draw.arc((108, 228, 404, 354), 36, 144, fill=(148, 156, 142), width=24)
                    draw.line((c, c + 20, c, 96), fill=ink, width=10)
                px1, py1 = dial_pt(ang_park, 174)
                px0, py0 = dial_pt(ang_park + 180, 36)
                draw.line((px0, py0, px1, py1), fill=ink, width=8)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip


    for name, (l1, l2, aspect, style) in HE111_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (28, 31, 34),
            "red": (118, 26, 22),
            "yellow": (152, 114, 26),
            "blue": (32, 66, 94),
        }
        fg_map = {
            "dark": ((234, 230, 210), (180, 182, 174), (144, 148, 152)),
            "red": ((244, 238, 226), (224, 204, 194), (218, 198, 188)),
            "yellow": ((22, 22, 20), (42, 38, 24), (60, 52, 30)),
            "blue": ((236, 240, 244), (192, 212, 228), (168, 194, 214)),
        }
        bg = bg_map[style]
        fg1, fg2, brd = fg_map[style]
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx0, ry0 in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx0 - 7, ry0 - 7, rx0 + 7, ry0 + 7), fill=brd, outline=(18, 20, 22), width=2)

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
    """Synthesize seamless 512x512 procedural RLM 66, RLM 02, brushed steel, leather & ribbed rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1944111)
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

    # 1. RLM 66 Schwarzgrau Matte Crinkle-Enamel Instrument Fascia
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(46 + crinkle_h * 22, 24, 72)
    crinkle_albedo[..., 1] = np.clip(51 + crinkle_h * 22, 28, 76)
    crinkle_albedo[..., 2] = np.clip(55 + crinkle_h * 24, 32, 82)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(176 + crinkle_h * 30, 132, 226)
    crinkle_orm[..., 2] = 18

    # 2. RLM 66 Schwarzgrau Sprayed Matte Enamel Sheet Metal (tub/sidewalls)
    metal_h = 0.25 * _tile_noise(128) + 0.45 * _tile_noise(32) + 0.30 * _tile_noise(12)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(50 + metal_h * 18, 30, 74)
    metal_albedo[..., 1] = np.clip(55 + metal_h * 18, 34, 78)
    metal_albedo[..., 2] = np.clip(60 + metal_h * 20, 38, 84)
    metal_nrm = _height_to_normal(metal_h, 1.35)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(148 + metal_h * 28, 110, 196)
    metal_orm[..., 2] = 36

    # 3. RLM 66 Satin Painted Geodesic Bugkanzel & Canopy Framing
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(58 + frame_h * 20, 36, 86)
    frame_albedo[..., 1] = np.clip(63 + frame_h * 20, 40, 90)
    frame_albedo[..., 2] = np.clip(69 + frame_h * 22, 44, 96)
    frame_nrm = _height_to_normal(frame_h, 1.15)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(116 + frame_h * 26, 84, 165)
    frame_orm[..., 2] = 68

    # 4. RLM 02 Grau Structural Primer (floor pan, footwell ribs, ring formers)
    rlm02_h = 0.30 * _tile_noise(128) + 0.42 * _tile_noise(32) + 0.28 * _tile_noise(16)
    rlm02_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rlm02_albedo[..., 0] = np.clip(112 + rlm02_h * 22, 82, 142)
    rlm02_albedo[..., 1] = np.clip(116 + rlm02_h * 22, 86, 146)
    rlm02_albedo[..., 2] = np.clip(102 + rlm02_h * 20, 74, 130)
    rlm02_nrm = _height_to_normal(rlm02_h, 1.45)
    rlm02_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rlm02_orm[..., 0] = 255
    rlm02_orm[..., 1] = np.clip(154 + rlm02_h * 28, 118, 202)
    rlm02_orm[..., 2] = 32

    # 5. Brushed Steel / Machined Alloy Linkage
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    steel_h = 0.55 * streak + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    steel_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    steel_albedo[..., 0] = np.clip(126 + steel_h * 34, 76, 174)
    steel_albedo[..., 1] = np.clip(128 + steel_h * 34, 78, 176)
    steel_albedo[..., 2] = np.clip(125 + steel_h * 34, 74, 172)
    steel_nrm = _height_to_normal(steel_h, 1.8)
    steel_orm = np.zeros((n, n, 3), dtype=np.uint8)
    steel_orm[..., 0] = 255
    steel_orm[..., 1] = np.clip(92 + steel_h * 34, 58, 146)
    steel_orm[..., 2] = 208

    # 6. Dark Pebbled Leather (headrest, seat cushions, bombardier prone pad, brow, crash pad)
    leather_h = 0.55 * _tile_noise(128) + 0.30 * _tile_noise(48) + 0.15 * _tile_noise(16)
    leather_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    leather_albedo[..., 0] = np.clip(48 + leather_h * 18, 26, 72)
    leather_albedo[..., 1] = np.clip(36 + leather_h * 14, 18, 56)
    leather_albedo[..., 2] = np.clip(28 + leather_h * 12, 14, 46)
    leather_nrm = _height_to_normal(leather_h, 2.5)
    leather_orm = np.zeros((n, n, 3), dtype=np.uint8)
    leather_orm[..., 0] = 255
    leather_orm[..., 1] = np.clip(182 + leather_h * 28, 142, 224)
    leather_orm[..., 2] = 6

    # 7. Ribbed Vulcanized Dark Rubber (bellows boot, heel mat, seals, corrugated oxygen hose)
    rib = 0.40 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.40 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rub_albedo[..., 0] = np.clip(31 + rub_h * 11, 16, 48)
    rub_albedo[..., 1] = np.clip(33 + rub_h * 11, 18, 50)
    rub_albedo[..., 2] = np.clip(32 + rub_h * 11, 18, 49)
    rub_nrm = _height_to_normal(rub_h, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(210 - rub_h * 20, 174, 242)
    rub_orm[..., 2] = 6

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("rlm02", rlm02_albedo, rlm02_nrm, rlm02_orm),
        ("steel", steel_albedo, steel_nrm, steel_orm),
        ("leather", leather_albedo, leather_nrm, leather_orm),
        ("rubber", rub_albedo, rub_nrm, rub_orm),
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
# Exterior LOD0 BVH & Exact Bugkanzel + CanopyGlass Ring Extraction
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import he111-h16_lod0.glb once to extract ExteriorSkin, ExteriorGlass, and hull BVHs + exact rings."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    skin_obj = bpy.data.objects.get("ExteriorSkin")
    glass_obj = bpy.data.objects.get("ExteriorGlass")
    frame_obj = bpy.data.objects.get("ExteriorFrame")
    if skin_obj is None or glass_obj is None:
        raise RuntimeError(f"{exterior_path} is missing ExteriorSkin or ExteriorGlass")

    def bvh_for(objs: list[bpy.types.Object]) -> BVHTree:
        verts: list[Vector] = []
        tris: list[tuple[int, int, int]] = []
        off = 0
        for obj in objs:
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            verts.extend(mw @ v.co for v in obj.data.vertices)
            tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                        for t in obj.data.loop_triangles)
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    # Extract exact ExteriorGlass rings in Y >= 0.65:
    # - 9 full 28-point BugkanzelGlass ovoid nose rings (Y = 4.485 .. 2.745)
    # - 7 17-point CanopyGlass upper arch rings (Y = 2.765 .. 0.705)
    mw_g = glass_obj.matrix_world
    by_y: dict[float, list[tuple[float, float, float]]] = {}
    seen: dict[float, set[tuple[int, int]]] = {}
    for v in glass_obj.data.vertices:
        p = mw_g @ v.co
        yk = round(p.y, 3)
        if yk < 0.68:
            continue
        key_xz = (int(round(p.x * 10000)), int(round(p.z * 10000)))
        s = seen.setdefault(yk, set())
        if key_xz not in s:
            s.add(key_xz)
            by_y.setdefault(yk, []).append((float(p.x), float(p.y), float(p.z)))

    nose_rings: list[list[tuple[float, float, float]]] = []
    canopy_rings: list[list[tuple[float, float, float]]] = []

    for yk in sorted(by_y.keys(), reverse=True):
        pts = by_y[yk]
        if len(pts) == 28:
            z_mid = 0.5 * (min(p[2] for p in pts) + max(p[2] for p in pts))
            pts.sort(key=lambda p: (math.atan2(p[2] - z_mid, p[0]) % math.tau))
            y_avg = sum(p[1] for p in pts) / 28.0
            nose_rings.append([(p[0], y_avg, p[2]) for p in pts])
        elif len(pts) == 17:
            # Sort starboard (+X, j=0) -> crown (j=8) -> port (-X, j=16)
            z_min = min(p[2] for p in pts)
            pts.sort(key=lambda p: math.atan2(p[2] - (z_min - 0.15), p[0]))
            y_avg = sum(p[1] for p in pts) / 17.0
            sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * 17
            for i in range(8):
                a, b = pts[i], pts[16 - i]
                x = 0.5 * (abs(a[0]) + abs(b[0]))
                z = 0.5 * (a[2] + b[2])
                sym[i] = (x, y_avg, z)
                sym[16 - i] = (-x, y_avg, z)
            sym[8] = (0.0, y_avg, pts[8][2])
            canopy_rings.append(sym)

    if len(nose_rings) != 9:
        raise RuntimeError(f"Expected 9 BugkanzelGlass 28-pt rings, got {len(nose_rings)}")
    if len(canopy_rings) != 7:
        raise RuntimeError(f"Expected 7 CanopyGlass 17-pt rings, got {len(canopy_rings)}")

    return {
        "air_bvh": bvh_for([skin_obj]),
        "glass_bvh": bvh_for([glass_obj]),
        "hull_bvh": bvh_for([skin_obj, glass_obj, frame_obj]),
        "nose_rings": nose_rings,
        "canopy_rings": canopy_rings,
    }


def hull_outer_x(y: float, z: float, air_bvh: BVHTree, glass_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of the He 111 fuselage / Bugkanzel at (y, z)."""
    y_q = max(0.72, min(4.35, y))
    # Prefer outward ray from centerline (skips external wing root at |X| > 1.05!)
    # When y <= 1.78, wing box sits inside z in [-0.90, -0.22], so query from x=1.08 inward first
    # against ExteriorSkin/ExteriorGlass and clamp to <= 1.04!
    xs = []
    for bvh in (air_bvh, glass_bvh):
        hit, _, _, _ = bvh.ray_cast(Vector((0.02, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.08)
        if hit is not None and 0.05 < abs(hit.x) < 1.06:
            xs.append(abs(hit.x))
        hit2, _, _, _ = bvh.ray_cast(Vector((1.06, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.04)
        if hit2 is not None and 0.05 < abs(hit2.x) < 1.06:
            xs.append(abs(hit2.x))
    if xs:
        # Filter out internal wing-root hits (which sit well inboard of fuselage wall at y <= 1.78)
        if y_q <= 1.85 and z < -0.15:
            return max(xs)
        return min(xs)
    return 0.72


def canopy_sill_at(y: float, canopy_rings: list[list[tuple[float, float, float]]]) -> tuple[float, float]:
    """Interpolate exterior CanopyGlass bottom sill (x > 0, z) along extracted canopy_rings."""
    pts = [(r[0][1], abs(r[0][0]), r[0][2]) for r in canopy_rings]
    if y >= pts[0][0]:
        return pts[0][1], pts[0][2]
    if y <= pts[-1][0]:
        return pts[-1][1], pts[-1][2]
    for (y0, x0, z0), (y1, x1, z1) in zip(pts, pts[1:]):
        if y0 >= y >= y1:
            t = (y0 - y) / max(1e-6, y0 - y1)
            return x0 * (1.0 - t) + x1 * t, z0 * (1.0 - t) + z1 * t
    return 0.940, 0.130


def nose_bounds_at(y: float, z: float, glass_bvh: BVHTree) -> float:
    """Measure exact BugkanzelGlass half-width at (y, z) forward of Y = 2.745."""
    hit, _, _, _ = glass_bvh.ray_cast(Vector((0.01, y, z)), Vector((1.0, 0.0, 0.0)), 1.05)
    if hit is not None and 0.04 < abs(hit.x) < 1.02:
        return abs(hit.x)
    hit2, _, _, _ = glass_bvh.ray_cast(Vector((1.02, y, z)), Vector((-1.0, 0.0, 0.0)), 1.01)
    if hit2 is not None and 0.04 < abs(hit2.x) < 1.02:
        return abs(hit2.x)
    return 0.45


def _clamp_inside_hull(
    x: float,
    y: float,
    z: float,
    air_bvh: BVHTree,
    glass_bvh: BVHTree,
    margin: float = 0.024,
) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = hull_outer_x(y, z, air_bvh, glass_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Heinkel He 111 H-16 Cockpit Builder Context
# ---------------------------------------------------------------------------


class He111ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        metal_alb, metal_nrm, metal_orm = surface_maps["metal"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        rlm02_alb, rlm02_nrm, rlm02_orm = surface_maps["rlm02"]
        steel_alb, steel_nrm, steel_orm = surface_maps["steel"]
        leather_alb, leather_nrm, leather_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names avoid SpitfireCockpit.SetFinishes legacy overrides so Godot
        # preserves our procedural RLM 66 / RLM 02 / steel / leather / rubber PBR maps,
        # while matching cockpit_geometry.toml globs (*Frame*, *Crackle*, *Blind*).
        panel_mat = image_material("He111PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("He111BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        subpanel_mat = image_material("He111SubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        tub_mat = image_material("He111Rlm66Tub", metal_alb, metal_nrm, uv_scale=2.4, orm_path=metal_orm)
        frame_mat = image_material("He111Rlm66Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        rlm02_mat = image_material("He111Rlm02Primer", rlm02_alb, rlm02_nrm, uv_scale=2.6, orm_path=rlm02_orm)
        steel_mat = image_material("He111Steel", steel_alb, steel_nrm, uv_scale=4.0, orm_path=steel_orm)
        leather_mat = image_material("He111Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("He111Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "subpanel": subpanel_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "flange": material("He111Rlm66Flange", (.030, .034, .038), .44, .26),
            "rlm02": rlm02_mat,
            "black": material("He111Bakelite", (.020, .019, .018), .36, .03),
            "steel": steel_mat,
            "alloy": material("He111Alloy", (.44, .46, .44), .30, .86),
            "zinc": material("He111Fasteners", (.27, .28, .26), .40, .68),
            "brass": material("He111Brass", (.40, .25, .078), .35, .84),
            "copper": material("He111Copper", (.44, .19, .09), .38, .80),
            "oxide": material("He111BrownPrimer", (.155, .065, .042), .54, .22),
            "red": material("He111Red", (.44, .036, .022), .40, .05),
            "yellow": material("He111Yellow", (.74, .46, .030), .44, .02),
            "green": material("He111GreenLamp", (.065, .210, .088), .32, .04),
            "blue": material("He111SlateBlue", (.048, .090, .125), .46, .18),
            "optic": material("He111BlueOptic", (.048, .092, .145), .16, .24),
            "leather": leather_mat,
            "tan_leather": material("He111OverheadHide", (.34, .28, .20), .68, .02),
            "webbing": material("He111Webbing", (.29, .24, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("He111Needle", (.84, .80, .60), .50, .04),
            "armour_edge": material("He111ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("He111ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("He111SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("He111DialAtlas", atlas_path, roughness=.64, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "sun_filter", "armour_edge", "refl_edge", "dial"}:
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
        spec = HE111_PLACARDS.get(slot_key)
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

    def strip(self, name: str, a, b, width: float, depth: float, mat_key: str):
        a_v, b_v = Vector(a), Vector(b)
        obj = self.box(name, (a_v + b_v) / 2, (width, (b_v - a_v).length, depth), mat_key, min(width, depth) * .22)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b_v - a_v).to_track_quat("Y", "Z")
        return obj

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

    def screw(self, p, r: float = .0032, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0022, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0012
        self.rod("Recessed slot", center - along * r * .60, center + along * r * .60, .00040, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0024, mat_key: str = "zinc"):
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

    def placard_side(self, key: str, x: float, y: float, z: float, w_y: float, h_z: float, normal_x: float):
        self.box(f"{key} backing", (x - normal_x * .0022, y, z), (.0035, w_y + .004, h_z + .004), "steel", .0008)
        hy, hz = w_y * 0.5, h_z * 0.5
        if normal_x > 0:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(key, pts)

    def placard_console(self, key: str, x: float, y: float, z: float, len_y: float, depth_x: float, side: int):
        self.box(f"{key} backing", (x, y, z - .0022), (depth_x + .004, len_y + .004, .0035), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        if side < 0:
            pts = [(x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z), (x - hx, y - hy, z)]
        elif side > 0:
            pts = [(x - hx, y + hy, z), (x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z)]
        else:
            # side=0: text reads across the aircraft (+X), top forward (+Y)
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

    def needle(self, name: str, xyz, r: float, width: float = .0015):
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
            flange_mat=flange_mat, code_mat=code_mat, screw_mat="zinc",
        )

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "He111DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "He111DialAtlas") -> None:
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
        """Audit zero exterior skin/glass penetration and exact pilot sightline before export."""
        air_bvh = ext["air_bvh"]
        glass_bvh = ext["glass_bvh"]

        refl = bpy.data.objects.get("ReflectorPane")
        if refl is not None:
            pts = [refl.matrix_world @ v.co for v in refl.data.vertices]
            ctr = sum(pts, Vector((0, 0, 0))) / len(pts)
            lat_mm = abs(ctr.x - PILOT_EYE[0]) * 1000.0
            ver_mm = abs(ctr.z - PILOT_EYE[2]) * 1000.0
            print(f"ReflectorPane sightline offset: lateral={lat_mm:.2f} mm, vertical={ver_mm:.2f} mm")

        penetrations = 0
        max_pen_mm = 0.0
        worst_name = ""
        by_obj: dict[str, tuple[int, float, str]] = {}
        for obj in self.group.objects:
            if obj.type != "MESH":
                continue
            nm = obj.name
            if nm.startswith(("Inner ", "CabinShadow", "Canopy shadow", "HoodPane", "ArmourPane", "ArmourEdge", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                ox = hull_outer_x(p.y, p.z, air_bvh, glass_bvh)
                if abs(p.x) > ox + 0.001:
                    pen_mm = (abs(p.x) - ox) * 1000.0
                    penetrations += 1
                    prev = by_obj.get(nm, (0, 0.0, ""))
                    info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) > ox={ox:.3f}"
                    by_obj[nm] = (prev[0] + 1, max(prev[1], pen_mm), info if pen_mm >= prev[1] else prev[2])
                    if pen_mm > max_pen_mm:
                        max_pen_mm = pen_mm
                        worst_name = f"{nm} @ {info}"
        if by_obj:
            for onm, (cnt, pmm, info) in sorted(by_obj.items(), key=lambda kv: -kv[1][1]):
                print(f"  PENETRATION {onm}: {cnt} verts, max={pmm:.2f} mm @ {info}")
        print(f"Exterior hull penetration audit: {penetrations} vertices (max={max_pen_mm:.2f} mm {worst_name})")
        if penetrations > 0:
            raise RuntimeError(f"Exterior hull penetration detected: {penetrations} verts, worst: {worst_name}")

        eye_v = Vector(PILOT_EYE)
        _, _, _, dist = glass_bvh.find_nearest(eye_v)
        print(f"Pilot eye nearest canopy glazing: {dist * 1000.0:.2f} mm")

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
        print(f"He 111 H-16 cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Watertight RLM 66/02 Bugkanzel Flight-Deck Tub, Floor Walkway, Aft Armoured
# Bulkhead, Seats, Heinkel Swing-Over Control Column & Cast Luftwaffe Pedals
# ---------------------------------------------------------------------------


def build_cabin(c: He111ShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    glass_bvh = ext["glass_bvh"]
    canopy_rings = ext["canopy_rings"]

    # 1. Curved RLM 66 lower fuselage sidewall tub (Y = AFT_BULKHEAD_Y .. BUGKANZEL_JUNCTION_Y)
    # Strictly inset 24 mm inside ExteriorSkin, ending smoothly at the canopy sill (Z ~ +0.13)!
    ys = [AFT_BULKHEAD_Y + i * (BUGKANZEL_JUNCTION_Y - 0.015 - AFT_BULKHEAD_Y) / 22 for i in range(23)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        _, z_sill = canopy_sill_at(y, canopy_rings)
        z_levels = [FLOOR_Z - 0.025, -0.52, -0.32, -0.10, 0.04, z_sill - 0.015]
        inset = 0.026
        pts = [(0.0, y, FLOOR_Z - 0.032)]
        for z in z_levels:
            ox = hull_outer_x(y, z, air_bvh, glass_bvh)
            x_lim = max(0.32, ox - inset)
            pts.append(_clamp_inside_hull(x_lim, y, z, air_bvh, glass_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Bugkanzel flight-deck tub shell", rings, "paint", thickness=0.006, smooth=True)

    # 2. Aft Crew Compartment Partition Bulkhead (Y = AFT_BULKHEAD_Y = 0.760)
    # Full closed RLM 66 partition sealing aft of the flight deck inside CanopyGlass!
    y_aft = AFT_BULKHEAD_Y
    aft_zs = (FLOOR_Z - 0.025, -0.46, -0.22, 0.02, 0.14, 0.34, 0.56, 0.74, 0.855)
    aft_sb = [(max(0.08, hull_outer_x(y_aft, z, air_bvh, glass_bvh) - 0.032), z) for z in aft_zs]
    lip_aft = [(-x, z) for x, z in reversed(aft_sb)] + aft_sb
    c.plate("Aft crew partition bulkhead", lip_aft, y_aft, .024, "paint", .004)
    # Vertical RLM 02 stiffeners & central bomb-bay crawlway access hatch framing
    for bx in (-0.64, -0.24, 0.24, 0.64):
        ox_t = hull_outer_x(y_aft, 0.22, air_bvh, glass_bvh) - 0.05
        if abs(bx) < ox_t:
            z_top_b = 0.68 if abs(bx) < 0.35 else 0.44
            c.box("Aft bulkhead stiffener", (bx, y_aft + .028, 0.5 * (FLOOR_Z + z_top_b)),
                  (.024, .018, z_top_b - FLOOR_Z), "rlm02", .002)
    # Recessed bomb-bay access door frame & latch handle on aft bulkhead centerline
    c.box("Bomb-bay doorway frame", (0.0, y_aft + .026, -0.10), (.44, .016, 1.06), "frame", .004)
    c.box("Bomb-bay door panel", (0.0, y_aft + .030, -0.10), (.38, .012, 1.00), "paint", .003)
    c.rod("Bomb-bay door handle", (0.13, y_aft + .040, -0.08), (0.13, y_aft + .040, -0.17), .007, "steel", 12)
    c.rod("Bomb-bay door hinge", (-0.19, y_aft + .038, -0.42), (-0.19, y_aft + .038, 0.22), .008, "steel", 12)

    # 3. Heavy 12 mm Luftwaffe Armoured Pilot Seat Backplate & Head Armour behind PILOT_X = -0.320
    # Mounted cleanly at Y = 1.620 on floor & aft bulkhead braces (strictly clear of PILOT_EYE at Y = 2.150!)
    arm_y = 1.620
    c.plate("Pilot head and back armour plate", [
        (PILOT_X - 0.21, FLOOR_Z + 0.03), (PILOT_X + 0.21, FLOOR_Z + 0.03),
        (PILOT_X + 0.21, 0.24), (PILOT_X + 0.16, 0.49),
        (PILOT_X - 0.16, 0.49), (PILOT_X - 0.21, 0.24),
    ], arm_y, .018, "frame", .005)
    for sx in (-0.15, 0.15):
        c.rod("Armour bulkhead upper strut", (PILOT_X + sx, arm_y, 0.34),
              (PILOT_X + sx, y_aft + 0.024, 0.24), .013, "frame", 12)
        c.rod("Armour bulkhead lower strut", (PILOT_X + sx, arm_y, -0.18),
              (PILOT_X + sx, y_aft + 0.024, -0.22), .013, "frame", 12)
    for bx, bz in ((PILOT_X - 0.11, 0.44), (PILOT_X + 0.11, 0.44), (PILOT_X - 0.14, 0.18), (PILOT_X + 0.14, 0.18)):
        hex_bolt(c, "Armour plate bolt", (bx, arm_y + .020, bz), (0, 1, 0), .0048, "alloy")
    sculpted_headrest(c, "Pilot leather headrest", PILOT_X, arm_y + .046, 0.435, .184, .054, .106, "leather", "zinc")

    # 4. Sidewall structural RLM 02/66 ring formers, longerons, rivets & cable conduits (Y = 0.88 .. 2.70)
    for side in (-1, 1):
        for yf in (0.96, 1.32, 1.68, 2.04, 2.40, 2.70):
            _, z_sill = canopy_sill_at(yf, canopy_rings)
            z_hi = z_sill - 0.030
            rib_pts = []
            for z in (FLOOR_Z + 0.02, -0.46, -0.24, -0.02, z_hi):
                ox = hull_outer_x(yf, z, air_bvh, glass_bvh)
                rib_pts.append(_clamp_inside_hull(side * max(0.38, ox - 0.032), yf, z, air_bvh, glass_bvh, margin=0.030))
            c.tube("Fuselage ring former", rib_pts, .0095, "rlm02", 3)
            for px, _, pz in rib_pts[1:]:
                c.rivet("Former rivet", (px - side * .009, yf, pz), (-side, 0, .15), .0025, "zinc")

        for z_str in (0.04, -0.20, -0.44):
            str_pts = []
            for yf in (0.82, 1.20, 1.58, 1.96, 2.34, 2.72):
                ox = hull_outer_x(yf, z_str, air_bvh, glass_bvh)
                str_pts.append(_clamp_inside_hull(side * max(0.36, ox - 0.030), yf, z_str, air_bvh, glass_bvh, margin=0.028))
            c.tube("Fuselage sidewall longeron", str_pts, .0070, "frame", 3)

        # Lower cable/hydraulic conduit runs + steel clamp saddles
        for j, mkey in enumerate(("rubber", "rubber", "copper" if side < 0 else "blue")):
            pts = []
            zc = -0.520 + j * 0.026
            for yf in (0.86, 1.30, 1.74, 2.18, 2.66):
                ox = hull_outer_x(yf, zc, air_bvh, glass_bvh)
                pts.append(_clamp_inside_hull(side * (ox - 0.032), yf, zc, air_bvh, glass_bvh, margin=0.030))
            c.tube("Sidewall control conduit", pts, .0055, mkey, 2)
        for yf in (1.10, 1.62, 2.14, 2.60):
            ox = hull_outer_x(yf, -0.494, air_bvh, glass_bvh)
            c.box("Conduit saddle bracket", (side * (ox - 0.032), yf, -0.494), (.020, .018, .074), "steel", .002)

    # 5. Stiffened RLM 02 Flight-Deck & Glazed Bugkanzel Nose Walkway Floor Pan
    # Extends cleanly from AFT_BULKHEAD_Y (0.77) forward into the glazed nose (Y = 4.02),
    # tapering gracefully strictly inside BugkanzelGlass & leaving the starboard bomb-aiming window open!
    floor_stations = [
        (0.77, FLOOR_Z), (1.15, FLOOR_Z), (1.55, FLOOR_Z), (1.95, FLOOR_Z),
        (2.35, FLOOR_Z), (2.75, FLOOR_Z), (3.08, FLOOR_Z + 0.005),
        (3.40, FLOOR_Z + 0.025), (3.72, FLOOR_Z + 0.065), (4.00, FLOOR_Z + 0.130),
    ]
    floor_rings = []
    n_fx = 13
    for yf, zf in floor_stations:
        ox = hull_outer_x(yf, zf, air_bvh, glass_bvh)
        w = max(0.24, ox - 0.050)
        row = []
        for ix in range(n_fx):
            u = -1.0 + 2.0 * ix / (n_fx - 1)
            row.append((u * w, yf, zf - 0.004 * (1.0 - abs(u))))
        floor_rings.append(row)
    c.skin("RLM 02 floor pan", floor_rings, "rlm02", thickness=0.016, smooth=False)

    # Floor stiffener channels along main cabin deck (Y = 0.82 .. 2.96)
    for x_rib in (-0.54, -0.32, -0.02, 0.28, 0.54):
        c.box("Floor stiffener channel", (x_rib, 1.90, FLOOR_Z + .008), (.024, 2.12, .016), "frame", 0.0)
    # Central control & wiring torque tunnel between pilot and starboard walkway
    c.box("Central control tunnel", (-0.01, 1.88, FLOOR_Z + .026), (.092, 2.06, .058), "frame", .006)
    # Ribbed rubber heel mat under pilot rudder pedals
    c.box("Pilot rubber heel mat", (PILOT_X, 2.74, FLOOR_Z + .013), (.360, .420, .008), "rubber", .002)
    for j in range(12):
        c.box("Heel mat rib", (PILOT_X, 2.55 + j * .033, FLOOR_Z + .019), (.340, .010, .006), "rubber", .0015)

    # 6. Port Pilot Bucket Seat (X = PILOT_X = -0.320, Y = 1.920) + 4-Point Harness
    _build_pilot_seat(c, PILOT_X, 1.920, FLOOR_Z, 0.420, 0.600)

    # 7. Starboard Observer / Flight-Engineer Folding Jump Seat (X = +0.340, Y = 1.880)
    _build_observer_seat(c, OBSERVER_X, 1.880, FLOOR_Z)

    # 8. Cast Luftwaffe Twin-Bar Rudder Pedals + Toe-Brake Cylinders + Canvas Straps (Y = 2.94)
    for s in (-1, 1):
        px = PILOT_X + s * 0.130
        c.rod("Rudder pedal torque tube", (px, 3.04, FLOOR_Z + 0.012), (px, 2.935, FLOOR_Z + 0.155), .012, "steel", 14)
        c.rod("Toe brake cylinder", (px + s * 0.022, 3.04, FLOOR_Z + 0.012),
              (px + s * 0.022, 2.930, FLOOR_Z + 0.165), .013, "brass", 14)
        c.plate("Luftwaffe cast rudder pedal", [
            (px - 0.048, FLOOR_Z + 0.110), (px + 0.048, FLOOR_Z + 0.110),
            (px + 0.052, FLOOR_Z + 0.150), (px + 0.042, FLOOR_Z + 0.242),
            (px - 0.042, FLOOR_Z + 0.242), (px - 0.052, FLOOR_Z + 0.150),
        ], 2.925, .016, "alloy", .004)
        for i in range(5):
            c.box("Pedal tread rib", (px, 2.922, FLOOR_Z + 0.128 + i * .021), (.074, .012, .005), "frame", .0015)
        c.tube("Pedal toe stirrup", [
            (px - 0.044, 2.930, FLOOR_Z + 0.218), (px - 0.038, 2.888, FLOOR_Z + 0.208),
            (px + 0.038, 2.888, FLOOR_Z + 0.208), (px + 0.044, 2.930, FLOOR_Z + 0.218),
        ], .005, "steel", 3)
        c.tube("Pedal canvas toe strap", [
            (px - 0.044, 2.922, FLOOR_Z + 0.188), (px - 0.020, 2.896, FLOOR_Z + 0.196),
            (px + 0.020, 2.896, FLOOR_Z + 0.196), (px + 0.044, 2.922, FLOOR_Z + 0.188),
        ], .006, "webbing", 3)

    # 9. Iconic Heinkel He 111 Swing-Over / Horn Control Column + 15-Ring Ribbed Bellows Boot
    yx = PILOT_X
    yy = 2.520
    c.box("Yoke floor gimbal", (yx, yy, FLOOR_Z + 0.055), (.142, .142, .086), "frame", .010)
    c.disk("Yoke boot collar", (yx, yy, FLOOR_Z + 0.102), .056, .014, "steel", 24, (0, 0, 1))
    n_rad, n_rings = 24, 15
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = FLOOR_Z + 0.104 + 0.105 * t
        cy_r = yy - 0.012 * t
        base_r = 0.052 * (1.0 - t) ** 0.72 + 0.022 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0068 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.019, base_r + pleat)
        boot_rings.append([(yx + rr * math.cos(math.tau * j / n_rad),
                            cy_r + rr * math.sin(math.tau * j / n_rad), z) for j in range(n_rad)])
    c.skin("Yoke bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    # Iconic Heinkel swing-over column with knurled swing-lock elbow + sweeping open-top twin-horn yoke
    hub_y = 2.500
    hub_z = -0.075
    c.tube("Heinkel control column", [
        (yx, yy, FLOOR_Z + 0.175),
        (yx + 0.035, 2.515, -0.340),
        (yx + 0.025, 2.508, -0.200),
        (yx, hub_y, hub_z),
    ], .022, "steel", 3)
    # Swing-over locking elbow boss & knurled brass latch pin (signature He 111 co-pilot throw-over!)
    c.disk("Swing-over pivot collar", (yx + 0.032, 2.512, -0.300), .034, .048, "frame", 20, (0, 1, 0))
    c.rod("Swing-over latch handle", (yx + 0.058, 2.512, -0.300), (yx + 0.092, 2.498, -0.280), .007, "brass", 12)
    c.knob_sculpted("Swing-over latch knob", yx + 0.095, 2.496, -0.278, .011, .011, .011, "red")

    # Cast alloy yoke hub + Heinkel centre cap
    c.disk("Heinkel yoke hub", (yx, hub_y, hub_z), .040, .056, "frame", 24, (0, 1, 0))
    c.disk("Heinkel yoke center cap", (yx, hub_y - 0.030, hub_z), .028, .008, "black", 22, (0, 1, 0))
    c.disk("Heinkel yoke emblem ring", (yx, hub_y - 0.035, hub_z), .017, .004, "brass", 18, (0, 1, 0))
    for side in (-1, 1):
        arm_pts = [
            (yx + side * 0.026, hub_y - 0.004, hub_z - 0.004),
            (yx + side * 0.088, hub_y - 0.006, hub_z - 0.008),
            (yx + side * 0.132, hub_y - 0.008, hub_z + 0.022),
            (yx + side * 0.138, hub_y - 0.008, hub_z + 0.066),
            (yx + side * 0.124, hub_y - 0.006, hub_z + 0.108),
            (yx + side * 0.106, hub_y - 0.004, hub_z + 0.128),
        ]
        c.tube(f"Heinkel yoke horn {'R' if side > 0 else 'L'}", arm_pts, .0130, "frame", 4)
        grip_pts = [
            (yx + side * 0.136, hub_y - 0.008, hub_z + 0.038),
            (yx + side * 0.135, hub_y - 0.008, hub_z + 0.078),
            (yx + side * 0.118, hub_y - 0.006, hub_z + 0.114),
        ]
        c.tube(f"Heinkel yoke grip {'R' if side > 0 else 'L'}", grip_pts, .0168, "black", 4)
        for gz in (0.048, 0.064, 0.080, 0.096):
            c.disk(f"Heinkel yoke grip rib {'R' if side > 0 else 'L'}",
                   (yx + side * (0.136 - 0.014 * (gz - 0.038) / 0.076), hub_y - 0.007, hub_z + gz),
                   .0180, .004, "rubber", 16, (0, 0, 1))
        c.disk(f"Heinkel yoke collar {'R' if side > 0 else 'L'}",
               (yx + side * 0.110, hub_y - 0.005, hub_z + 0.124), .0152, .008, "alloy", 16, (0, 0, 1))
    c.disk("Yoke bomb release button", (yx + 0.106, hub_y - 0.004, hub_z + 0.134), .0088, .012, "red", 16, (0, 0, 1))
    c.disk("Yoke intercom button", (yx - 0.106, hub_y - 0.004, hub_z + 0.134), .0084, .010, "yellow", 16, (0, 0, 1))
    c.tube("Yoke control cable", [
        (yx + 0.020, hub_y + 0.010, hub_z - 0.020),
        (yx + 0.032, 2.498, -0.260),
        (yx + 0.038, 2.514, -0.390),
        (yx + 0.018, yy + 0.008, FLOOR_Z + 0.155),
    ], .0042, "rubber", 3)


def _build_pilot_seat(
    c: He111ShowcaseCockpit,
    x: float,
    y: float,
    floor: float,
    width: float,
    back_height: float,
) -> None:
    for s in (-1, 1):
        xx = x + s * width * 0.31
        c.box("Pilot seat rail", (xx, y, floor + 0.018), (.040, .46, .036), "steel", .004)
        c.box("Pilot seat pedestal", (xx, y - 0.028, floor + 0.088), (.048, .28, .136), "frame", .007)
    c.box("Pilot seat pan", (x, y, floor + 0.172), (width, .360, .056), "paint", .018)
    c.box("Pilot seat cushion", (x, y + 0.010, floor + 0.210), (width * 0.88, .310, .042),
          "leather", .016, smooth=True)
    for s in (-1, 1):
        c.box("Pilot seat bolster", (x + s * width * 0.44, y - 0.005, floor + 0.224),
              (.040, .310, .092), "frame", .012)
    c.box("Pilot seat backrest", (x, y - 0.165, floor + 0.190 + back_height * 0.5),
          (width, .046, back_height), "paint", .014, (0.12, 0, 0))
    c.box("Pilot seat back pad", (x, y - 0.130, floor + 0.200 + back_height * 0.5),
          (width * 0.86, .046, back_height * 0.88), "leather", .018, (0.12, 0, 0), smooth=True)
    for s in (-1, 1):
        u = x + s * width * 0.27
        c.skin("Pilot shoulder harness", [[(u - .022, yy, zz), (u + .022, yy, zz)] for yy, zz in (
            (y - 0.172, floor + 0.186 + back_height),
            (y - 0.122, floor + 0.182 + back_height),
            (y - 0.110, floor + 0.180 + back_height * 0.68),
            (y - 0.098, floor + 0.178 + back_height * 0.36),
            (y + 0.036, floor + 0.234),
            (y + 0.112, floor + 0.234),
        )], "webbing", .003)
        c.box("Harness adjuster", (u, y - 0.100, floor + 0.178 + back_height * 0.36),
              (.050, .038, .028), "steel", 0.0)
    c.skin("Pilot lap harness", [[(xx, y - 0.014, zz), (xx, y + 0.028, zz)] for xx, zz in (
        (x - width * 0.46, floor + 0.180),
        (x - width * 0.38, floor + 0.232),
        (x + width * 0.38, floor + 0.232),
        (x + width * 0.46, floor + 0.180),
    )], "webbing", .003)
    c.disk("Harness release buckle", (x, y + 0.010, floor + 0.234), .028, .016, "steel", 20, (0, 0, 1))


def _build_observer_seat(c: He111ShowcaseCockpit, x: float, y: float, floor: float) -> None:
    """Authentic He 111 starboard folding bombardier/observer jump seat."""
    w = 0.340
    for s in (-1, 1):
        xx = x + s * (w * 0.40)
        c.rod("Jump seat front leg", (xx, y + 0.12, floor + 0.008), (xx, y + 0.12, floor + 0.165), .011, "steel", 12)
        c.rod("Jump seat rear leg", (xx, y - 0.13, floor + 0.008), (xx, y - 0.13, floor + 0.165), .011, "steel", 12)
        c.rod("Jump seat side rail", (xx, y - 0.13, floor + 0.165), (xx, y + 0.12, floor + 0.165), .011, "steel", 12)
        c.rod("Jump seat backrest post", (xx, y - 0.13, floor + 0.165), (xx, y - 0.18, floor + 0.540), .011, "frame", 12)
    c.rod("Jump seat crossbar", (x - w * 0.40, y - 0.18, floor + 0.540),
          (x + w * 0.40, y - 0.18, floor + 0.540), .011, "frame", 12)
    c.box("Jump seat pan", (x, y, floor + 0.180), (w, .300, .036), "frame", .010)
    c.box("Jump seat cushion", (x, y + 0.006, floor + 0.212), (w * 0.90, .265, .038),
          "leather", .014, smooth=True)
    c.box("Jump seat backrest pad", (x, y - 0.152, floor + 0.400), (w * 0.88, .044, .265),
          "leather", .016, (0.14, 0, 0), smooth=True)
    c.skin("Observer lap harness", [[(xx, y - 0.012, zz), (xx, y + 0.024, zz)] for xx, zz in (
        (x - w * 0.46, floor + 0.186),
        (x - w * 0.38, floor + 0.232),
        (x + w * 0.38, floor + 0.232),
        (x + w * 0.46, floor + 0.186),
    )], "webbing", .003)
    c.disk("Observer buckle", (x, y + 0.008, floor + 0.234), .022, .012, "steel", 16, (0, 0, 1))


# ---------------------------------------------------------------------------
# Stepless Geodesic He 111 Bugkanzel Glazing (`HoodPane`, `ArmourPane`, `ArmourEdge`),
# Bay-Segmented Geodesic Tubular Framing (`Inner *`), & Flush Canopy Sill Coaming
# ---------------------------------------------------------------------------


def build_canopy(c: He111ShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    glass_bvh = ext["glass_bvh"]
    nose_ext = ext["nose_rings"]      # 9 rings x 28 pts (Y = 4.485 .. 2.745)
    canopy_ext = ext["canopy_rings"]  # 7 rings x 17 pts (Y = 2.765 .. 0.705)

    # Inset every exterior glass vertex 4.5 mm radially toward centerline -> glazing_fit ~4.5 mm << 10 mm!
    nose_rings: list[list[tuple[float, float, float]]] = []
    for ring in nose_ext:
        cy = ring[0][1]
        z_mid = 0.5 * (min(p[2] for p in ring) + max(p[2] for p in ring))
        ctr = Vector((0.0, cy, z_mid))
        in_ring = []
        for p in ring:
            v = Vector(p)
            rad = v - ctr
            if rad.length > 0.02:
                v = ctr + rad * ((rad.length - 0.0045) / rad.length)
            in_ring.append(tuple(v))
        nose_rings.append(in_ring)

    canopy_rings: list[list[tuple[float, float, float]]] = []
    for ring in canopy_ext:
        cy = ring[0][1]
        z_sill = ring[0][2]
        ctr = Vector((0.0, cy, z_sill - 0.28))
        in_ring = []
        for p in ring:
            v = Vector(p)
            rad = v - ctr
            if rad.length > 0.02:
                v = ctr + rad * ((rad.length - 0.0045) / rad.length)
            in_ring.append(tuple(v))
        canopy_rings.append(in_ring)

    # 1. Pilot's Forward Armoured Windscreen (`ArmourPane`)
    # Upper-port Bugkanzel sector directly ahead of PILOT_EYE: nose_rings[4..8] (Y=3.905..2.745), k=6..12.
    # Shares exact vertices with HoodPane -> 0.00 mm mount gap!
    ar_r0, ar_r1 = 4, 8
    ar_k0, ar_k1 = 6, 12
    w_cols = ar_k1 - ar_k0 + 1
    armour_verts = []
    armour_faces = []
    for r_idx in range(ar_r0, ar_r1 + 1):
        for k in range(ar_k0, ar_k1 + 1):
            armour_verts.append(nose_rings[r_idx][k])
    for ri in range(ar_r1 - ar_r0):
        for ki in range(w_cols - 1):
            a = ri * w_cols + ki
            b = a + 1
            d = (ri + 1) * w_cols + ki
            e = d + 1
            armour_faces.append((a, b, e, d))
    armour_obj = c.mesh("ArmourPane", armour_verts, armour_faces, "glass", smooth=False)
    c.live.append(armour_obj)

    # Laminated bulletproof green glass edge (`ArmourEdge`) along windscreen perimeter
    edge_loop = (
        [Vector(nose_rings[ar_r0][k]) for k in range(ar_k0, ar_k1 + 1)]
        + [Vector(nose_rings[r][ar_k1]) for r in range(ar_r0 + 1, ar_r1 + 1)]
        + [Vector(nose_rings[ar_r1][k]) for k in range(ar_k1 - 1, ar_k0 - 1, -1)]
        + [Vector(nose_rings[r][ar_k0]) for r in range(ar_r1 - 1, ar_r0, -1)]
    )
    e_ctr = Vector((-0.24, 3.25, -0.10))
    edge_inner = [p + (e_ctr - p).normalized() * 0.016 for p in edge_loop]
    ne = len(edge_loop)
    armour_edge_obj = c.mesh(
        "ArmourEdge",
        [tuple(p) for p in edge_loop] + [tuple(p) for p in edge_inner],
        [(i, (i + 1) % ne, (i + 1) % ne + ne, i + ne) for i in range(ne)],
        "armour_edge",
        smooth=False,
    )
    c.live.append(armour_edge_obj)

    # 2. Stepless Bugkanzel & Upper Flight-Deck Greenhouse Glazing (`HoodPane`)
    # Combines the rest of BugkanzelGlass (with nose tip cap) + all of CanopyGlass into one HoodPane mesh.
    hood_verts = [v for ring in nose_rings for v in ring]
    hood_faces = []
    n_nose = 28
    # Small nose tip cap (ring 0)
    hood_faces.append(tuple(range(n_nose - 1, -1, -1)))
    for r_idx in range(len(nose_rings) - 1):
        for k in range(n_nose):
            kn = (k + 1) % n_nose
            if ar_r0 <= r_idx < ar_r1 and ar_k0 <= k < ar_k1:
                continue  # Handled by ArmourPane
            a = r_idx * n_nose + k
            b = r_idx * n_nose + kn
            d = (r_idx + 1) * n_nose + k
            e = (r_idx + 1) * n_nose + kn
            hood_faces.append((a, b, e, d))

    can_off = len(hood_verts)
    hood_verts.extend(v for ring in canopy_rings for v in ring)
    n_can = 17
    for r_idx in range(len(canopy_rings) - 1):
        for j in range(n_can - 1):
            a = can_off + r_idx * n_can + j
            b = a + 1
            d = can_off + (r_idx + 1) * n_can + j
            e = d + 1
            hood_faces.append((a, b, e, d))

    hood_obj = c.mesh("HoodPane", hood_verts, hood_faces, "glass", smooth=True)
    c.live.append(hood_obj)

    # 3. Authentic He 111 Geodesic Bugkanzel & Upper Greenhouse Framing (`Inner *`)
    # Compact U-channel/tubular profile: width 20 mm <= 45 mm, depth 18 mm <= 35 mm, hugs glass within ~4.5 mm.
    bow_prof = [
        (-0.0100, 0.0000), (0.0100, 0.0000),
        (0.0110, 0.0035), (0.0100, 0.0120),
        (0.0068, 0.0148), (0.0052, 0.0185),
        (-0.0052, 0.0185), (-0.0068, 0.0148),
        (-0.0100, 0.0120), (-0.0110, 0.0035),
    ]
    light_prof = [(u * 0.80, v * 0.82) for u, v in bow_prof]
    rail_prof = [
        (-0.0092, 0.000), (0.0092, 0.000),
        (0.0102, 0.0032), (0.0092, 0.0110),
        (0.0064, 0.0138), (0.0046, 0.0165),
        (-0.0046, 0.0165), (-0.0064, 0.0138),
        (-0.0092, 0.0110), (-0.0102, 0.0032),
    ]
    seal_prof = [(-0.0022, 0.000), (0.0022, 0.000), (0.0022, 0.0036), (-0.0022, 0.0036)]

    def _subdivide_poly(pts, step=0.065):
        out = []
        vecs = [Vector(p) for p in pts]
        for a, b in zip(vecs, vecs[1:]):
            n = max(2, math.ceil((b - a).length / step))
            out.extend(a.lerp(b, k / n) for k in range(n))
        out.append(vecs[-1])
        return [tuple(v) for v in out]

    shadows = []

    # 3a. Geodesic Circumferential Nose Hoops (split into 7 short 4-step arcs each so PCA depth <= 22 mm!)
    # Matches ExteriorFrame NoseHoop stations (rings 2, 4, 6, 7, 8 -> Y=4.325, 3.905, 3.305, 3.025, 2.745)
    for r_idx, h_name, prof in (
        (2, "Inner NoseHoopTip", light_prof),
        (4, "Inner NoseHoopFwd", light_prof),
        (6, "Inner NoseHoopMid", light_prof),
        (7, "Inner NoseHoopMain", bow_prof),
        (8, "Inner NoseHoopAft", bow_prof),
    ):
        ring = nose_rings[r_idx]
        cy = ring[0][1]
        z_mid = 0.5 * (min(p[2] for p in ring) + max(p[2] for p in ring))
        ctr = Vector((0.0, cy, z_mid))
        # Split 28-pt ring into 14 2-step geodesic chord bars so every bay is nearly straight (PCA depth <= 20 mm!)
        for seg_i in range(0, n_nose, 2):
            seg_raw = [ring[seg_i], ring[(seg_i + 1) % n_nose], ring[(seg_i + 2) % n_nose]]
            seg_pts = _subdivide_poly(seg_raw, step=0.06)
            c.swept_section(f"{h_name}_{seg_i:02d}", seg_pts, prof,
                            lambda p, cc=ctr: (cc - p).normalized(),
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
        shadows.append(c.tube(f"Canopy shadow nose hoop {r_idx}", ring + [ring[0]], .0060, "frame", 2))

    # 3b. 14 Geodesic Longitudinal Nose Mullions (k = 0, 2, 4, ..., 26), split per hoop bay (2..4, 4..6, 6..7, 7..8)
    for k in range(0, n_nose, 2):
        for bay_sfx, r0, r1 in (("BayA", 2, 4), ("BayB", 4, 6), ("BayC", 6, 7), ("BayD", 7, 8)):
            bay_raw = [nose_rings[r][k] for r in range(r0, r1 + 1)]
            bay_pts = _subdivide_poly(bay_raw, step=0.065)
            p_mid = Vector(bay_raw[len(bay_raw) // 2])
            z_mid = 0.5 * (min(p[2] for p in nose_rings[r0]) + max(p[2] for p in nose_rings[r0]))
            in_dir = (Vector((0.0, p_mid.y, z_mid)) - p_mid).normalized()
            c.swept_section(f"Inner NoseMullion_{k:02d}_{bay_sfx}", bay_pts, rail_prof,
                            lambda _p, d=in_dir: d,
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
            shadows.append(c.tube(f"Canopy shadow nose rib {k}_{bay_sfx}", bay_pts, .0055, "frame", 2))

    # 3c. Upper Flight-Deck Greenhouse Transverse Bows (7 rings: Y = 2.765 .. 0.705)
    # Split each 17-pt arch into 6 short bay segments (0..3, 3..6, 6..8, 8..10, 10..13, 13..16) -> PCA depth <= 22 mm!
    can_bow_specs = (
        (0, "Inner CanopyArchFwd", bow_prof),
        (1, "Inner CanopyBow1", light_prof),
        (2, "Inner CanopyBow2", bow_prof),
        (3, "Inner CanopyBow3", light_prof),
        (4, "Inner CanopyBow4", bow_prof),
        (5, "Inner CanopyBow5", light_prof),
        (6, "Inner CanopyArchAft", bow_prof),
    )
    for idx, b_name, prof in can_bow_specs:
        ring = canopy_rings[idx]
        cy = ring[0][1]
        z_sill = ring[0][2]
        ctr = Vector((0.0, cy, z_sill - 0.28))
        for seg_sfx, j0, j1 in (
            ("SideR", 0, 3), ("UpperR", 3, 6), ("CrownR", 6, 8),
            ("CrownL", 8, 10), ("UpperL", 10, 13), ("SideL", 13, 16),
        ):
            seg_pts = _subdivide_poly(ring[j0:j1 + 1], step=0.065)
            c.swept_section(f"{b_name}{seg_sfx}", seg_pts, prof,
                            lambda p, cc=ctr: (cc - p).normalized(),
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
        bow_pts = _subdivide_poly(ring, step=0.065)
        shadows.append(c.tube(f"Canopy shadow bow {idx}", bow_pts, .0065, "frame", 2))
        if idx in (0, 2, 4):
            seal_pts = [tuple(Vector(p) + (ctr - Vector(p)).normalized() * 0.005) for p in bow_pts]
            c.swept_section(f"Bow rubber seal {idx}", seal_pts, seal_prof,
                            lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
            for k in range(2, len(bow_pts) - 2, max(2, len(bow_pts) // 8)):
                p = Vector(bow_pts[k])
                in_n = (ctr - p).normalized()
                c.screw(tuple(p + in_n * 0.018), .0026, tuple(in_n))
            rivet_frame_strip(c, f"Canopy bow rivet {idx}", bow_pts,
                              lambda p, cc=ctr: (cc - p).normalized(), step=0.078, offset=0.0165, mat_key="zinc")

    # 3d. Upper Flight-Deck Greenhouse Longitudinal Rails (matches ExteriorFrame CanopyLong_00,03,06,08,10,13,16!)
    # Split into 2 straight bays (0..3 and 3..6) -> compact PCA cross-section (<= 20 mm << 35 mm!)
    rail_specs = (
        (0, "SillR", Vector((-0.90, 0.0, -0.35)).normalized()),
        (3, "LowerCornerR", Vector((-0.78, 0.0, -0.62)).normalized()),
        (6, "UpperCornerR", Vector((-0.38, 0.0, -0.92)).normalized()),
        (8, "CenterSpine", Vector((0.0, 0.0, -1.0)).normalized()),
        (10, "UpperCornerL", Vector((0.38, 0.0, -0.92)).normalized()),
        (13, "LowerCornerL", Vector((0.78, 0.0, -0.62)).normalized()),
        (16, "SillL", Vector((0.90, 0.0, -0.35)).normalized()),
    )
    for j_idx, base_name, in_dir in rail_specs:
        for seg_name, seg_rings in (
            (f"Inner CanopyFwd{base_name}", canopy_rings[:4]),
            (f"Inner CanopyAft{base_name}", canopy_rings[3:]),
        ):
            path_pts = _subdivide_poly([ring[j_idx] for ring in seg_rings], step=0.030)
            c.swept_section(seg_name, path_pts, rail_prof, lambda _p, d=in_dir: d,
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7))
            shadows.append(c.tube(f"Canopy shadow {seg_name}", path_pts, .0060, "frame", 2))
            if seg_name.startswith("Inner CanopyFwd") and j_idx in (3, 6, 8, 10, 13):
                rivet_frame_strip(c, f"Canopy rail rivet {seg_name}", path_pts,
                                  lambda _p, d=in_dir: d, step=0.088, offset=0.0148, mat_key="zinc")

    # Riveted triangular sheet-metal corner gussets at forward CanopyArchFwd & CanopyBow1 junctions
    arch0 = canopy_rings[0]
    arch0_ctr = Vector((0.0, arch0[0][1], arch0[0][2] - 0.28))
    for g_name, j_c, j_nb in (
        ("Bugkanzel gusset L upper", 13, 12),
        ("Bugkanzel gusset L crown", 10, 11),
        ("Bugkanzel gusset center L", 8, 9),
        ("Bugkanzel gusset center R", 8, 7),
        ("Bugkanzel gusset R crown", 6, 5),
        ("Bugkanzel gusset R upper", 3, 4),
    ):
        pc = Vector(arch0[j_c])
        da = Vector(arch0[j_nb]) - pc
        db = Vector(canopy_rings[1][j_c]) - pc
        in_n = (arch0_ctr - pc).normalized()
        corner_gusset(c, g_name, pc, da, db, 0.082, 0.082, in_n,
                      mat_key="frame", flange_mat="flange", fastener_mat="zinc", inward_shift=0.012)

    # Iconic He 111 plump stitched tan-leather overhead crash roll hugging upper port CanopyArchFwd (IL-2 ref 01/03)
    pad_raw = []
    for j in range(10, 15):
        p = Vector(arch0[j])
        in_n = (arch0_ctr - p).normalized()
        pad_raw.append(tuple(p + in_n * 0.030 + Vector((0.0, -0.018, 0.0))))
    padded_roll(c, "He111 overhead leather crash roll", pad_raw, w=0.022, h=0.017,
                up_fn=lambda p, cc=arch0_ctr: tuple((cc - Vector(p)).normalized()),
                mat_key="tan_leather", seam_mat="black", stitch_pitch=0.014, per_seg=5)
    # Retaining leather/steel clamping loop straps over the overhead crash roll
    for p_str in (pad_raw[1], pad_raw[3]):
        pv = Vector(p_str)
        in_n = (arch0_ctr - pv).normalized()
        c.rod("Overhead crash roll strap", tuple(pv - in_n * .018), tuple(pv + in_n * .022), .0045, "steel", 10)

    # Iconic He 111 port A-pillar vertical electrical switch & breaker column (IL-2 ref 01/03!)
    p_pil_bot = Vector(arch0[15])
    p_pil_top = Vector(arch0[13])
    for idx_sw, tf in enumerate((0.18, 0.39, 0.60, 0.81)):
        ps = p_pil_bot.lerp(p_pil_top, tf)
        in_n = (arch0_ctr - ps).normalized()
        pos = ps + in_n * 0.032 + Vector((0.0, -0.012, 0.0))
        c.box(f"Port pillar switch box {idx_sw}", tuple(pos), (.042, .036, .048), "frame", .004)
        c.disk(f"Port pillar switch bezel {idx_sw}", tuple(pos + Vector((0.0, -0.020, 0.0))), .010, .005, "black", 14)
        c.disk(f"Port pillar switch plunger {idx_sw}", tuple(pos + Vector((0.0, -0.024, 0.0))), .0055, .008,
               "red" if idx_sw == 0 else "alloy", 12)

    # Canopy emergency hatch jettison handle with steel pivot bracket + sculpted overhead latches
    p_jet = Vector(canopy_rings[1][13])
    c.box("Canopy jettison bracket", (p_jet.x + .009, p_jet.y - .052, p_jet.z - .012), (.014, .114, .016), "steel", .002)
    c.tube("Canopy jettison handle", [
        (p_jet.x + .008, p_jet.y - .004, p_jet.z - .010),
        (p_jet.x + .026, p_jet.y - .040, p_jet.z - .022),
        (p_jet.x + .026, p_jet.y - .094, p_jet.z - .022),
        (p_jet.x + .008, p_jet.y - .104, p_jet.z - .010),
    ], .0052, "red", 3)
    for side, j_idx in ((-1, 13), (1, 3)):
        p_mid = Vector(canopy_rings[2][j_idx])
        in_l = Vector((-side * 0.78, 0.0, -0.62)).normalized()
        overhead_latch_assembly(c, f"Canopy overhead latch {'R' if side > 0 else 'L'}",
                                p_mid + in_l * 0.012, in_l, (0.0, -1.0, 0.0),
                                mat_base="steel", mat_handle="alloy", mat_knob="black")

    # 4. Flush Watertight Canopy Sill Coaming Rail & Fairing Skirt (Y = 2.755 back to 0.760)
    # Tucked strictly inside Inner SillL/R & ExteriorSkin shoulder (Z_sill + 0.018..0.025) so
    # 04-canopy-sill-after.jpg is 100% flush with zero sawtooth edges and unobstructed port controls!
    sill_ys = [r[0][1] for r in canopy_rings if 0.705 <= r[0][1] <= 2.765]
    # Clamp aft end to AFT_BULKHEAD_Y (0.760) so skirt never protrudes aft of bulkhead
    sill_ys = [max(AFT_BULKHEAD_Y, min(BUGKANZEL_JUNCTION_Y - 0.005, sy)) for sy in sill_ys]
    for side in (-1, 1):
        s_out, s_mid, s_in, s_drop = [], [], [], []
        for sy in sill_ys:
            cx, cz = canopy_sill_at(sy, canopy_ext)
            ox_s = hull_outer_x(sy, cz + 0.015, air_bvh, glass_bvh)
            x_out = min(cx - 0.018, ox_s - 0.020)
            z_ledge = cz + 0.016
            x_mid = x_out - 0.068
            z_sh = cz - 0.045
            ox_sh = hull_outer_x(sy, z_sh, air_bvh, glass_bvh)
            x_in = min(x_mid, max(0.60, ox_sh - 0.026))
            z_bot = cz - 0.160
            ox_b = hull_outer_x(sy, z_bot, air_bvh, glass_bvh)
            x_drop = max(0.62, ox_b - 0.026)
            s_out.append((side * x_out, sy, z_ledge))
            s_mid.append((side * x_mid, sy, z_ledge))
            s_in.append((side * x_in, sy, z_sh))
            s_drop.append((side * x_drop, sy, z_bot))
        rows = [s_out, s_mid, s_in, s_drop] if side > 0 else [s_drop, s_in, s_mid, s_out]
        c.skin(f"Canopy sill fairing skirt {'R' if side > 0 else 'L'}", rows, "frame", thickness=0.005, smooth=True)

        pad_pts = []
        for sy in sill_ys:
            cx, cz = canopy_sill_at(sy, canopy_ext)
            ox_s = hull_outer_x(sy, cz + 0.018, air_bvh, glass_bvh)
            pad_pts.append((side * (min(cx - 0.020, ox_s - 0.022)), sy, cz + 0.019))
        c.tube(f"Canopy sill pad {'R' if side > 0 else 'L'}", pad_pts, .0070, "rubber", 3)

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Compact Recessed Pilot Gerätebrett, Paired Twin Jumo 211F-2 Engine Sub-Panel,
# Iconic He 111 Overhead-Angled Führer-Tochterkompaß & Switch Panel,
# and Dead-Center Revi C/12D Reflector Sight
# ---------------------------------------------------------------------------


def build_panel(c: He111ShowcaseCockpit, ext: dict) -> None:
    canopy_rings = ext["canopy_rings"]

    # 1. Main Port Pilot Gerätebrett directly facing PILOT_X = -0.320 (PANEL_Y = 2.880)
    # Compact height (Z in [-0.015, +0.345]) sits cleanly below PILOT_EYE.z = +0.440 so the pilot
    # enjoys the signature He 111 panoramic view straight through the stepless geodesic Bugkanzel!
    panel_outline = [
        (-0.560, -0.015), (-0.040, -0.015), (-0.040, 0.340),
        (-0.145, 0.348), (-0.475, 0.348), (-0.555, 0.295), (-0.568, 0.120),
    ]
    c.plate("Main instrument board backing", panel_outline, PANEL_Y, .024, "paint", .004)
    face_obj = c.mesh("Main instrument board face", [(x, PANEL_Y - .002, z) for x, z in panel_outline],
                      [tuple(range(len(panel_outline)))], "panel")
    if face_obj.data.polygons[0].normal.y > 0:
        face_obj.data.flip_normals()

    # Right-hand Paired Twin Jumo 211F-2 Engine Instrument Sub-Panel (X in [-0.042, +0.215], Z in [-0.015, +0.332])
    # Uses `subpanel` crinkle enamel so *Crackle*/*Blind* stays centered on PILOT_X = -0.320!
    eng_outline = [
        (-0.042, -0.015), (0.212, -0.015), (0.212, 0.292), (0.168, 0.330), (-0.042, 0.330),
    ]
    c.plate("Engine sub-panel backing", eng_outline, PANEL_Y + .004, .022, "paint", .004)
    eng_face = c.mesh("Engine sub-panel face", [(x, PANEL_Y + .002, z) for x, z in eng_outline],
                      [tuple(range(len(eng_outline)))], "subpanel")
    if eng_face.data.polygons[0].normal.y > 0:
        eng_face.data.flip_normals()

    # Compact RLM 66 rear instrument shroud box enclosing instrument barrels cleanly from the glazed nose side!
    c.box("Gerätebrett rear shroud", (-0.178, PANEL_Y + 0.068, 0.165), (.730, .100, .335), "paint", .012)

    # Lower angled switch apron under main panel (Z in [-0.125, -0.012])
    c.box("Lower angled sub-panel", (-0.175, PANEL_Y + .020, -0.072), (.620, .024, .112),
          "subpanel", .004, rotation=(math.radians(-12.0), 0, 0))

    # Plump stitched leather glare-shield crash roll hugging upper crown of main Gerätebrett & engine sub-panel
    brow_pts = [(-0.552, PANEL_Y - .013, 0.300), (-0.475, PANEL_Y - .014, 0.353),
                (-0.320, PANEL_Y - .015, 0.357), (-0.145, PANEL_Y - .014, 0.353),
                (-0.040, PANEL_Y - .012, 0.340), (0.168, PANEL_Y - .011, 0.335),
                (0.212, PANEL_Y - .010, 0.297)]
    padded_roll(c, "Glare shield leather brow", brow_pts, w=0.0155, h=0.0130,
                up_fn=lambda _p: (0.0, -0.35, 0.94), mat_key="leather", seam_mat="black",
                stitch_pitch=0.015, per_seg=5)

    # Sculpted tapered RLM 66 sheet-metal fairing webs with flanged lightening holes anchoring panel to floor
    fairing_gusset_web(
        c, "Panel port cheek fairing",
        (-0.558, PANEL_Y + .006, 0.140), (-0.545, PANEL_Y + .115, 0.120),
        (-0.548, PANEL_Y + .115, -0.140), (-0.550, PANEL_Y + .016, -0.110),
        thickness=0.008, mat_key="paint", flange_mat="frame", fastener_mat="zinc",
        holes=2, rivets=5, face_hint=(1, -0.2, 0),
    )
    fairing_gusset_web(
        c, "Panel port stanchion web",
        (-0.555, PANEL_Y + .018, -0.010), (-0.485, PANEL_Y + .022, -0.010),
        (-0.505, PANEL_Y + .022, FLOOR_Z + 0.010), (-0.578, PANEL_Y + .018, FLOOR_Z + 0.010),
        thickness=0.010, mat_key="paint", flange_mat="frame", fastener_mat="zinc",
        holes=3, rivets=4, face_hint=(0, -1, 0),
    )
    fairing_gusset_web(
        c, "Panel center stanchion web",
        (-0.068, PANEL_Y + .018, -0.010), (-0.012, PANEL_Y + .018, -0.010),
        (-0.016, PANEL_Y + .018, FLOOR_Z + 0.010), (-0.064, PANEL_Y + .018, FLOOR_Z + 0.010),
        thickness=0.010, mat_key="paint", flange_mat="frame", fastener_mat="zinc",
        holes=3, rivets=4, face_hint=(0, -1, 0),
    )
    fairing_gusset_web(
        c, "Panel starboard stanchion web",
        (0.155, PANEL_Y + .018, -0.010), (0.212, PANEL_Y + .018, -0.010),
        (0.205, PANEL_Y + .018, FLOOR_Z + 0.010), (0.160, PANEL_Y + .018, FLOOR_Z + 0.010),
        thickness=0.010, mat_key="paint", flange_mat="frame", fastener_mat="zinc",
        holes=3, rivets=4, face_hint=(0, -1, 0),
    )
    # Exposed braided cable looms emerging cleanly behind the instrument shroud toward port sill (IL-2 ref 02)
    cable_loom(c, "Panel rear braided loom", [
        (-0.480, PANEL_Y + .095, 0.145), (-0.585, 2.810, 0.070),
        (-0.665, 2.660, -0.015), (-0.680, 2.420, -0.045), (-0.690, 2.150, -0.055),
    ], strands=4, r=.0028, mat_key="rubber", clip_every=3, clip_mat="steel")

    # 2. Shock-Mounted Blind-Flying Sub-Panel (Geräteträger, directly centered on PILOT_X = -0.320)
    blind_outline = [
        (-0.505, 0.110), (-0.135, 0.110), (-0.128, 0.138), (-0.128, 0.318),
        (-0.155, 0.340), (-0.482, 0.340), (-0.505, 0.305),
    ]
    c.plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .010, .010, "rubber", .002)
    c.plate("Blind-flying sub-panel backing", blind_outline, BLIND_Y, .016, "subpanel", .0025)
    blind_face = c.mesh("Blind-flying sub-panel face", [(x, BLIND_Y - .0015, z) for x, z in blind_outline],
                        [tuple(range(len(blind_outline)))], "blind")
    if blind_face.data.polygons[0].normal.y > 0:
        blind_face.data.flip_normals()
    for sx, sz in ((-0.493, 0.124), (-0.485, 0.316), (-0.143, 0.318), (-0.143, 0.124)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - .005, sz), .0078, .010, "rubber", 14)
        c.screw((sx, BLIND_Y - .011, sz), .0030)

    # Authentic Luftwaffe 6-pack centered on PILOT_X = -0.320:
    # Top row (Z=0.278): Fahrtmesser (-0.424), Wendehorizont (-0.320), Variometer (-0.216)
    # Bottom row (Z=0.172): Höhenmesser (-0.424), Führer-Tochterkompaß (-0.320), Wendezeiger (-0.216)
    blind_dials = (
        ("Airspeed", -0.424, 0.278, 0.039, "needle", "black"),
        ("Horizon", -0.320, 0.280, 0.043, "horizon", "black"),
        ("Climb", -0.216, 0.278, 0.037, "needle", "black"),
        ("Altitude", -0.424, 0.172, 0.039, None, "black"),
        ("Direction", -0.320, 0.172, 0.041, "card", "black"),
        ("TurnSlip", -0.216, 0.172, 0.037, None, "black"),
    )
    for name, ix, iz, ir, action, fmat in blind_dials:
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat=fmat)

    # Dual Altimeter needles (100 m main hand + km inner scale)
    c.face("Altimeter km inset", (-0.424, BLIND_Y - .009, 0.158), 0.0122, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.424, BLIND_Y - .0125, 0.158), 0.0110, .0008)
    c.needle("NeedleAltitude", (-0.424, BLIND_Y - .0145, 0.172), 0.035, .0016)
    c.disk("Altimeter center cap", (-0.424, BLIND_Y - .016, 0.172), .0036, .002, "black", 14)

    # Live SlipBall at lower arc of Wendehorizont
    c.live.append(c.disk("SlipBall", (-0.320, BLIND_Y - .017, 0.248), .0038, .005, "ink", 18))

    # Yellow HEINKEL He 111 H-16 / A1+AF placard directly beneath blind-flying sub-panel
    c.placard_front("Warning", -0.320, PANEL_Y - .005, 0.094, 0.176, 0.026)

    # Führergerätetafel p12 additions on lower-right main panel: Fernkurs, FuG 101 El-Höhenmesser,
    # Zielfluggerät, Notwendezeiger and Kurszeiger
    f_panel = (
        ("Fernkurs", -0.152, 0.075, "Fernkurs"),
        ("ElHeight", -0.107, 0.075, "ElHeight"),
        ("Zielflug", -0.062, 0.075, "Zielflug"),
        ("NotWende", -0.152, 0.030, "NotWende"),
        ("Kurszeiger", -0.107, 0.030, "Kurszeiger"),
    )
    for name, ix, iz, tile_key in f_panel:
        c.instrument(name, ix, PANEL_Y - .002, iz, 0.018, None, tile=tile_key, flange_mat="black")

    # Kurssteuerung / Staurohrheizung warning lamps on lower angled apron
    c.box("Kurs warning box", (-0.310, PANEL_Y - .010, -0.068), (.120, .030, .070), "black", .005)
    c.placard_front("KursLamps", -0.310, PANEL_Y - .027, -0.044, 0.112, 0.112 / 4.8)
    for wx, wmat in ((-0.345, "red"), (-0.275, "yellow")):
        c.disk("Kurs warning bezel", (wx, PANEL_Y - .026, -0.085), .0078, .005, "steel", 16)
        c.disk("Kurs warning lens", (wx, PANEL_Y - .029, -0.085), .0052, .006, wmat, 16)

    # 3. Paired Twin Jumo 211F-2 Engine Instrument Bank (Right-hand engine sub-panel)    # 3. Paired Twin Jumo 211F-2 Engine Instrument Bank (Right-hand engine sub-panel)
    engine_dials = (
        ("RpmLeft", 0.010, 0.280, 0.033, "needle", "RpmLeft", "frame"),
        ("RpmRight", 0.088, 0.280, 0.033, "needle", "RpmRight", "frame"),
        ("BoostLeft", 0.010, 0.204, 0.033, "needle", "BoostLeft", "oxide"),
        ("BoostRight", 0.088, 0.204, 0.033, "needle", "BoostRight", "oxide"),
        ("CoolantLeft", 0.010, 0.128, 0.031, "needle", "CoolantLeft", "frame"),
        ("CoolantRight", 0.088, 0.128, 0.031, "needle", "CoolantRight", "frame"),
        ("OilTempLeft", 0.010, 0.054, 0.029, "needle", "OilTempLeft", "frame"),
        ("OilTempRight", 0.088, 0.054, 0.029, "needle", "OilTempRight", "frame"),
        # Outboard systems column on engine sub-panel
        ("Fuel", 0.164, 0.244, 0.028, None, "Fuel", "frame"),
        ("Clock", 0.164, 0.164, 0.027, None, "Clock", "frame"),
        ("Oxygen", 0.164, 0.084, 0.026, None, "Oxygen", "blue"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in engine_dials:
        c.instrument(name, ix, PANEL_Y + .001, iz, ir, action, tile=tile_key,
                     flange_mat="black", code_mat=GLAZED_LUFTWAFFE_BEZEL_CODE.get(name))

    # 4. Fahrwerk (Undercarriage) Live Indicator Box (Port lower-outboard)
    c.box("Fahrwerk indicator box", (-0.486, PANEL_Y - .014, 0.044), (.108, .028, .056), "frame", .004)
    c.placard_front("Gear", -0.486, PANEL_Y - .030, 0.058, 0.092, 0.022)
    for gx, gname, gmat in (
        (-0.514, "GearDownLeft", "green"),
        (-0.486, "GearUp", "red"),
        (-0.458, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, PANEL_Y - .029, 0.030), .0088, .005, "steel", 18)
        c.live.append(c.disk(gname, (gx, PANEL_Y - .032, 0.030), .0062, .006, gmat, 18))

    # 5. Lower Vertical 3-Axis Trim Indicator Pod (vertical so Z-needles stay flush)
    c.box("Trim indicator pod", (-0.285, PANEL_Y - .018, 0.028), (.218, .050, .072), "frame", .005)
    c.instrument("PitchTrim", -0.350, PANEL_Y - .045, 0.030, 0.024, "needle", flange_mat="frame")
    c.instrument("RollTrim", -0.285, PANEL_Y - .045, 0.030, 0.024, "needle", flange_mat="frame")
    c.instrument("YawTrim", -0.220, PANEL_Y - .045, 0.030, 0.024, "needle", flange_mat="frame")

    # 6. Lower-Center PVC 1006 Bomb-Release Selector Box
    c.box("Bomb release switch box", (-0.118, PANEL_Y - .008, -0.068), (.142, .032, .074), "black", .005)
    c.placard_front("BombSwitch", -0.118, PANEL_Y - .026, -0.044, 0.124, 0.022)
    for k in range(4):
        sx = -0.160 + k * 0.028
        c.disk("Bomb switch nut", (sx, PANEL_Y - .025, -0.082), .0056, .005, "steel", 14)
        c.rod("Bomb switch dolly", (sx, PANEL_Y - .027, -0.082),
              (sx, PANEL_Y - .042, -0.074 if k % 2 == 0 else -0.090), .0022, "alloy", 10)
        if k == 0:
            c.box("Bomb jettison safety guard", (sx, PANEL_Y - .033, -0.078), (.014, .016, .022), "red", .002)

    # 7. Lower-Right Twin Jumo 211F-2 Magneto & Starter Box (Zündung Jumo 211 F-2)
    c.box("Magneto selector box", (0.068, PANEL_Y - .006, -0.068), (.138, .032, .074), "black", .006)
    c.placard_front("Magneto", 0.068, PANEL_Y - .024, -0.044, 0.116, 0.022)
    for mx in (0.034, 0.102):
        c.disk("Magneto switch bezel", (mx, PANEL_Y - .024, -0.082), .014, .008, "steel", 20)
        c.disk("Magneto rotary knob", (mx, PANEL_Y - .031, -0.082), .010, .016, "red", 18)
        c.box("Magneto rotary bar", (mx, PANEL_Y - .040, -0.082), (.022, .008, .006), "black", .0015)

    # 8. Sculpted Tapered Overhead Führer-Tochterkompaß, Switch & Fuel-Cock Console Fairing (IL-2 ref 01/02/03)
    oh_arch = canopy_rings[0]
    oh_y = oh_arch[8][1] - 0.015  # 2.750
    oh_z = 0.638
    glass_bvh = ext["glass_bvh"]
    def _he111_arch_z(x_q: float) -> float:
        hit_t, _, _, _ = glass_bvh.ray_cast(Vector((x_q, oh_arch[8][1], oh_z)), Vector((0.0, 0.0, 1.0)), 0.50)
        return (hit_t.z - 0.018) if hit_t is not None else 0.720
    sculpted_overhead_console(
        c, "Overhead switch console", -0.160, oh_y, oh_z, .428, .068, .076,
        _he111_arch_z, mat_body="frame", mat_face="black", fastener_mat="zinc", n_rivets=9,
    )
    # Iconic He 111 yellow overhead fuel/trim control wheel & red jettison lever hanging off console cheek
    c.box("Overhead wheel bracket", (0.044, oh_y - .010, oh_z - .046), (.014, .036, .034), "frame", .002)
    knurled_handwheel(c, "Overhead yellow handwheel", (0.044, oh_y - .022, oh_z - .062), (1, 0, 0),
                      radius=.018, rim_r=.0042, mat_key="yellow", teeth=20, spokes=3, spoke_mat="steel",
                      hub_r=.007, hub_len=.008)
    # Overhead Führer-Tochterkompaß master repeater dial (left-center above pilot)
    c.disk("Overhead compass bezel", (-0.280, oh_y - .036, oh_z), .031, .012, "black", 28, (0, 1, 0))
    c.face("Overhead compass repeater", (-0.280, oh_y - .042, oh_z), .026, "Compass")
    c.covers.append(c.face("Overhead compass glass", (-0.280, oh_y - .045, oh_z), .025))
    # Overhead warning lamps (red fuel/fire, amber generator, green bomb-bay) + 6 guarded switches
    c.placard_front("BombSwitch", -0.105, oh_y - .036, oh_z + 0.018, 0.140, 0.022)
    for lx, lmat in ((-0.220, "red"), (-0.195, "yellow"), (-0.015, "green"), (0.010, "red")):
        c.disk("Overhead lamp bezel", (lx, oh_y - .036, oh_z + 0.016), .0084, .007, "steel", 16)
        c.disk("Overhead lamp lens", (lx, oh_y - .040, oh_z + 0.016), .0056, .005, lmat, 16)
    for k in range(6):
        tx = -0.215 + k * 0.044
        c.disk("Overhead toggle nut", (tx, oh_y - .036, oh_z - 0.016), .0055, .005, "steel", 14)
        c.rod("Overhead toggle dolly", (tx, oh_y - .038, oh_z - 0.016),
              (tx, oh_y - .052, oh_z - 0.008 if k % 2 == 0 else oh_z - 0.024), .0022, "alloy", 10)
    # Overhead braided wiring loom along CanopyArchFwd
    cable_loom(c, "Overhead canopy loom", [
        (-0.365, oh_y + .004, oh_z + .018), (-0.495, oh_y, 0.610),
        (-0.610, oh_y - .004, 0.510), (-0.690, oh_y - .006, 0.365),
    ], strands=3, r=.0024, mat_key="rubber", clip_every=3, clip_mat="steel")

    # 9. Sculpted Revi C/12D Reflector Sight (exact 0.00 mm sightline offset preserved!)
    sculpted_reflector_sight(
        c, "Revi C/12D", PILOT_X, 2.770, PILOT_EYE[2], base_y=2.865, base_z=0.352,
        sight_placard="Sight", fastener_mat="zinc", pad_mat="leather",
        steel_mat="steel", alloy_mat="alloy", frame_mat="frame",
    )


# ---------------------------------------------------------------------------
# Port Console (Twin Jumo 211F-2 Throttle / Prop / Radiator Quadrant,
# Spoked Trim Wheels, Fahrwerk / Landeklappen Levers)
# Starboard Console & Glazed Bugkanzel Nose Compartment (Prone Bombardier Pad,
# Lotfe 7C Bombsight, Offset Port Kugellafette MG Mount Ring, Bordnetz,
# FuG 10 / PeilG V Radio Rack, Höhenatemgerät Oxygen Regulator + Hose)
# ---------------------------------------------------------------------------


def build_consoles(c: He111ShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    glass_bvh = ext["glass_bvh"]

    con_ys = [1.88, 2.16, 2.44, 2.70]

    for side, sfx, ix, z_top, z_bot in (
        (-1, "Port", 0.635, -0.095, -0.320),
        (1, "Starboard", 0.655, -0.115, -0.340),
    ):
        top_rings, front_rings = [], []
        for cy in con_ys:
            ox_t = hull_outer_x(cy, z_top, air_bvh, glass_bvh) - 0.032
            ox_b = hull_outer_x(cy, z_bot, air_bvh, glass_bvh) - 0.032
            if side < 0:
                top_rings.append([(-ox_t, cy, z_top), (-ix, cy, z_top)])
                front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_b, cy, z_bot)])
            else:
                top_rings.append([(ix, cy, z_top), (ox_t, cy, z_top)])
                front_rings.append([(ox_b, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{sfx} console deck", top_rings, "black", thickness=0.008, smooth=False)
        c.skin(f"{sfx} console carcass", front_rings, "paint", thickness=0.008, smooth=False)
        for cy in (con_ys[0], con_ys[-1]):
            ox_t = hull_outer_x(cy, z_top, air_bvh, glass_bvh) - 0.032
            ox_b = hull_outer_x(cy, z_bot, air_bvh, glass_bvh) - 0.032
            c.plate(f"{sfx} console end bulkhead", [
                (side * ix, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * ix, z_top),
            ], cy, .009, "frame", .0015)

    # =========================================================================
    # PORT CONSOLE: Twin Jumo 211F-2 Throttle / Prop / Radiator Quadrant,
    # Spoked Elevator & Rudder Trim Wheels, Fahrwerk & Landeklappen Levers
    # =========================================================================
    qx = -0.715
    gated_quadrant_deck(
        c, "Jumo 211F-2 quadrant", qx, 2.560, -0.064, .134, .240,
        [
            ("Throttle L", -0.672, .182), ("Throttle R", -0.654, .182),
            ("Prop pitch L", -0.712, .165), ("Prop pitch R", -0.696, .165),
            ("Radiator L", -0.752, .145), ("Radiator R", -0.736, .145),
        ],
        mat_housing="frame", mat_plate="steel", fastener_mat="zinc", height=0.062,
    )

    for tx, sfx in ((-0.672, "L"), (-0.654, "R")):
        c.tube(f"Throttle lever {sfx}", [(tx, 2.565, -0.029), (tx, 2.576, 0.020), (tx, 2.594, 0.058)], .0060, "steel", 3)
        c.rod(f"Throttle grip {sfx}", (tx - 0.009, 2.594, 0.058), (tx + 0.009, 2.594, 0.058), .0120, "black", 20)
        c.disk(f"Throttle end cap {sfx}", (tx + 0.010, 2.594, 0.058), .0055, .005, "red", 14, (1, 0, 0))
    for px, sfx in ((-0.712, "L"), (-0.696, "R")):
        c.tube(f"Prop pitch lever {sfx}", [(px, 2.536, -0.029), (px, 2.543, 0.012), (px, 2.556, 0.040)], .0050, "alloy", 3)
        c.knob_sculpted(f"Prop pitch knob {sfx}", px, 2.556, 0.047, .0090, .0090, .0090, "yellow")
    for rx, sfx in ((-0.752, "L"), (-0.736, "R")):
        c.rod(f"Radiator lever {sfx}", (rx, 2.510, -0.029), (rx, 2.517, 0.018), .0042, "steel", 12)
        c.knob_sculpted(f"Radiator knob {sfx}", rx, 2.518, 0.025, .0080, .0080, .0080, "red")

    knurled_handwheel(c, "Quadrant friction wheel", (-0.642, 2.560, -0.064), (1, 0, 0),
                      radius=.022, rim_r=.0048, mat_key="black", teeth=24, spokes=4, spoke_mat="brass",
                      hub_r=.009, hub_len=.008)
    c.placard_console("Power", -0.715, 2.415, -0.089, 0.105, 0.028, side=-1)

    # 2. Knurled Spoked Luftwaffe Elevator & Rudder Trim Handwheels (Y = 2.340)
    c.box("Trim wheel gearbox", (-0.688, 2.340, -0.088), (.082, .134, .106), "frame", .006)
    for wx, wr, wcol, wname in ((-0.628, 0.076, "black", "Elevator"), (-0.606, 0.052, "red", "Rudder")):
        knurled_handwheel(c, f"{wname} trim wheel", (wx, 2.340, -0.088), (1, 0, 0),
                          radius=wr, rim_r=.0082 if wr > 0.06 else .0062, mat_key=wcol,
                          teeth=44 if wr > 0.06 else 30, spokes=4, spoke_mat="steel",
                          hub_r=.013, hub_len=.012)
    c.placard_side("Trim", -0.644, 2.340, -0.002, 0.130, 0.028, normal_x=1.0)

    # 3. Port Hydraulic Fahrwerk & Landeklappen Selector Box (Y = 2.150)
    c.box("Flap and gear selector box", (-0.728, 2.150, -0.068), (.118, .150, .048), "black", .006)
    c.placard_console("Flap", -0.728, 2.040, -0.089, 0.086, 0.026, side=-1)
    for sx, sname, scol, sy_end in (
        (-0.698, "Fahrwerk selector", "red", 2.188),
        (-0.752, "Landeklappen selector", "yellow", 2.118),
    ):
        c.box(f"{sname} slot", (sx, 2.150, -0.043), (.012, .096, .006), "steel", .001)
        c.rod(f"{sname} lever", (sx, 2.150, -0.045), (sx, sy_end, 0.014), .0052, "steel", 12)
        c.knob_sculpted(f"{sname} grip", sx, sy_end, 0.022, .0105, .0105, .0105, scol)

    # =========================================================================
    # STARBOARD CONSOLE: Guarded Bordnetz Breakers, FuG 10 / PeilG V Radio Rack,
    # Höhenatemgerät Oxygen Regulator + Corrugated Hose
    # =========================================================================
    # 1. Guarded Bordnetz-Selbstschalter Circuit Breaker Panel (Y = 2.52 .. 2.70)
    c.box("Bordnetz breaker chassis", (0.745, 2.610, -0.082), (.110, .172, .062), "frame", .008)
    c.box("Bordnetz Bakelite face", (0.745, 2.610, -0.050), (.096, .156, .008), "black", .002)
    c.placard_console("Electrical", 0.745, 2.684, -0.044, 0.022, 0.086, side=0)
    for row_i, rx in enumerate((0.720, 0.768)):
        for col_i in range(5):
            by = 2.542 + col_i * 0.030
            c.disk("Breaker nut", (rx, by, -0.045), .0080, .005, "steel", 16, (0, 0, 1))
            c.disk("Breaker plunger", (rx, by, -0.038), .0056, .011, "black", 14, (0, 0, 1))
            c.disk("Breaker indicator cap", (rx, by, -0.032), .0038, .003,
                   "red" if (row_i == 0 and col_i in (0, 3)) else "ink", 12, (0, 0, 1))
        c.tube("Breaker guard rail", [
            (rx - 0.012, 2.532, -0.048), (rx - 0.012, 2.536, -0.026),
            (rx - 0.012, 2.670, -0.026), (rx - 0.012, 2.674, -0.048),
        ], .0024, "steel", 2)

    # 2. FuG 10 / PeilG V Long/Shortwave Bomber Radio Rack (Y = 2.30 .. 2.50)
    c.box("FuG 10 radio chassis", (0.742, 2.400, -0.056), (.110, .198, .116), "frame", .009)
    c.box("FuG 10 front bezel", (0.684, 2.400, -0.052), (.012, .182, .100), "black", .003)
    c.placard_console("Radio", 0.742, 2.400, 0.004, 0.168, 0.036, side=1)
    r_rad = 0.036
    n_rad = 28
    verts_rad = [(0.676, 2.442 - r_rad * math.cos(math.tau * k / n_rad),
                  -0.050 + r_rad * math.sin(math.tau * k / n_rad)) for k in range(n_rad)]
    rad_obj = c.card("FuG 10 frequency dial", verts_rad, [tuple(range(n_rad))], "dial")
    uv_rad = rad_obj.data.uv_layers.new().data
    for poly in rad_obj.data.polygons:
        for li in poly.loop_indices:
            vi = rad_obj.data.loops[li].vertex_index
            co = rad_obj.data.vertices[vi].co
            u = 0.5 + 0.48 * (2.442 - co.y) / r_rad
            v = 0.5 + 0.48 * (co.z - (-0.050)) / r_rad
            uv_rad[li].uv = c.uv("RadioDial", u, v)
    c.atlas_objects.add(rad_obj)
    rad_ring = [(0.674, 2.442 - (r_rad + 0.002) * math.cos(math.tau * k / 32),
                 -0.050 + (r_rad + 0.002) * math.sin(math.tau * k / 32)) for k in range(33)]
    c.tube("FuG 10 dial bezel ring", rad_ring, .0050, "steel", 3)
    for ky, kz in ((2.365, -0.028), (2.365, -0.072), (2.328, -0.028), (2.328, -0.072)):
        c.disk("FuG 10 knob collar", (0.677, ky, kz), .011, .005, "alloy", 18, (1, 0, 0))
        c.disk("FuG 10 vernier knob", (0.671, ky, kz), .0085, .012, "black", 16, (1, 0, 0))
    c.tube("FuG 10 coaxial feeder", [
        (0.740, 2.300, -0.070), (0.736, 2.265, -0.098), (0.748, 2.240, -0.112),
    ], .0052, "rubber", 3)

    # 3. Höhenatemgerät (Dräger/Auer Oxygen Regulator + Corrugated Hose, Y = 2.09 .. 2.26 — framed in 03!)
    c.box("Oxygen regulator body", (0.764, 2.175, -0.066), (.112, .155, .094), "blue", .009)
    c.placard_console("OxygenValve", 0.764, 2.175, -0.017, 0.126, 0.036, side=1)
    c.disk("Oxygen gauge bezel", (0.706, 2.194, -0.062), .024, .010, "black", 24, (1, 0, 0))
    oxy_face = c.card("Oxygen regulator dial", [
        (0.699, 2.215, -0.083), (0.699, 2.173, -0.083),
        (0.699, 2.173, -0.041), (0.699, 2.215, -0.041),
    ], [(0, 1, 2, 3)], "dial")
    set_card_uvs(oxy_face, lambda vi: c.uv("Oxygen", *((0, 0), (1, 0), (1, 1), (0, 1))[vi]))
    c.atlas_objects.add(oxy_face)
    c.disk("Oxygen flow blinker", (0.706, 2.136, -0.044), .013, .008, "brass", 18, (1, 0, 0))
    c.disk("Oxygen shutoff wheel", (0.702, 2.136, -0.084), .017, .011, "blue", 20, (1, 0, 0))
    ox_clip = hull_outer_x(1.860, -0.048, air_bvh, glass_bvh) - 0.032
    corrugated_hose(c, "Corrugated oxygen hose", [
        (0.764, 2.155, -0.078),
        (0.764, 2.100, -0.108),
        (0.785, 2.020, -0.102),
        (0.820, 1.940, -0.075),
        (ox_clip - 0.015, 1.860, -0.048),
    ], r=.0108, mat_key="rubber", pitch=.0095, depth=.18, per_seg=8)
    c.box("Oxygen hose clip", (0.5 * (0.800 + ox_clip), 1.860, -0.048), (max(0.025, ox_clip - 0.780), .026, .028), "frame", .003)
    cable_loom(c, "Starboard console loom", [
        (0.652, 2.660, -0.092), (0.652, 2.420, -0.102), (0.660, 2.160, -0.105), (0.675, 1.940, -0.102),
    ], strands=3, r=.0025, mat_key="rubber", clip_every=3, clip_mat="steel")

    # =========================================================================
    # FORWARD GLAZED BUGKANZEL NOSE COMPARTMENT (Y = 2.95 .. 4.18):
    # 1. Prone Bombardier Leather Mattress Pad & Elbow Rest
    # 2. Lotfe 7C Tachometric Bombsight Pedestal & Optical Housing (prominently visible in 03!)
    # 3. Offset Port Nose Kugellafette Spherical MG Mount Interior Ring
    # =========================================================================
    # 1. Prone Bombardier Leather Mattress Pad (starboard nose floor, Y = 2.92 .. 3.52, X = +0.34)
    c.box("Bombardier prone mattress", (0.340, 3.220, FLOOR_Z + 0.046), (.380, .600, .062), "leather", .022, smooth=True)
    c.box("Bombardier chest bolster", (0.340, 3.460, FLOOR_Z + 0.086), (.340, .140, .052), "leather", .020, smooth=True)
    for sx in (0.170, 0.510):
        c.rod("Mattress tie-down rail", (sx, 2.94, FLOOR_Z + 0.015), (sx, 3.50, FLOOR_Z + 0.038), .008, "steel", 10)

    # 2. Lotfe 7C Tachometric Bombsight Assembly (X = +0.340, Y = 3.580, elevated into clear sightline in 03!)
    lx, ly = 0.340, 3.580
    z_fl = FLOOR_Z + 0.048
    c.box("Lotfe 7C floor mount", (lx, ly, z_fl + 0.016), (.155, .165, .036), "frame", .006)
    c.rod("Lotfe 7C main column", (lx, ly, z_fl - 0.015), (lx, ly, 0.025), .023, "steel", 18)
    c.rod("Lotfe 7C side brace", (lx, ly, -0.140), (lx + 0.065, ly - 0.055, z_fl + 0.014), .010, "frame", 12)
    c.box("Lotfe 7C gyro housing", (lx, ly + 0.010, -0.025), (.138, .172, .128), "frame", .012)
    c.box("Lotfe 7C optical head", (lx, ly - 0.020, 0.058), (.096, .112, .060), "black", .008)
    c.placard_front("Lotfe", lx, ly - 0.078, -0.004, 0.114, 0.028)
    c.disk("Lotfe dial bezel", (lx - 0.022, ly - 0.077, -0.054), .025, .008, "black", 22, (0, 1, 0))
    c.face("Lotfe vernier dial", (lx - 0.022, ly - 0.082, -0.054), .022, "LotfeDial")
    c.covers.append(c.face("Lotfe dial glass", (lx - 0.022, ly - 0.085, -0.054), .021))
    c.disk("Lotfe altitude wheel", (lx - 0.074, ly + 0.015, -0.028), .027, .010, "brass", 20, (1, 0, 0))
    c.disk("Lotfe course wheel", (lx + 0.074, ly + 0.015, -0.028), .027, .010, "steel", 20, (1, 0, 0))
    c.rod("Lotfe eyepiece tube", (lx, ly - 0.045, 0.062), (lx, ly - 0.110, 0.094), .017, "black", 16)
    c.disk("Lotfe rubber eyecup", (lx, ly - 0.118, 0.098), .023, .016, "rubber", 18, (0, 1, 0))
    c.rod("Lotfe objective hood", (lx, ly + 0.055, 0.058), (lx, ly + 0.132, 0.040), .020, "black", 18)
    c.disk("Lotfe objective lens", (lx, ly + 0.134, 0.040), .016, .004, "optic", 18, (0, 1, 0))

    # 3. Offset Port Nose Kugellafette Spherical MG Mount Interior Ring (X = -0.200, Y = 4.180, Z = -0.320)
    # Positioned strictly inside BugkanzelGlass (ox(4.18, -0.32) ~ 0.48), anchored solidly to the floor pan!
    kx, ky, kz = -0.190, 4.100, -0.310
    r_kugel = 0.135
    kugel_ring = [
        (kx + r_kugel * math.cos(math.tau * i / 28), ky, kz + r_kugel * math.sin(math.tau * i / 28))
        for i in range(29)
    ]
    c.tube("Kugellafette interior mount ring", kugel_ring, .016, "steel", 3)
    kugel_inner = [
        (kx + (r_kugel - 0.024) * math.cos(math.tau * i / 24), ky - 0.014, kz + (r_kugel - 0.024) * math.sin(math.tau * i / 24))
        for i in range(25)
    ]
    c.tube("Kugellafette rubber gasket ring", kugel_inner, .008, "rubber", 2)
    # Anchor Kugellafette ring cleanly down to nose floor pan via twin tubular tripod struts
    c.rod("Kugellafette floor strut L", (kx - 0.085, ky, kz - 0.105), (kx - 0.055, 3.96, FLOOR_Z + 0.125), .011, "frame", 12)
    c.rod("Kugellafette floor strut R", (kx + 0.085, ky, kz - 0.105), (kx + 0.085, 3.96, FLOOR_Z + 0.125), .011, "frame", 12)
    # 6 radial steel locking clamp lugs around the Kugellafette flange ring
    for i in range(6):
        ang = math.tau * i / 6.0
        cx_l = kx + (r_kugel - 0.008) * math.cos(ang)
        cz_l = kz + (r_kugel - 0.008) * math.sin(ang)
        c.disk("Kugellafette clamp boss", (cx_l, ky - 0.012, cz_l), .011, .014, "brass", 12, (0, 1, 0))
    # Interior MG FF / MG 131 breech cradle & twin spade-grip handle yoke
    c.box("Nose gun breech cradle", (kx, ky - 0.055, kz), (.072, .120, .068), "black", .006)
    c.rod("Nose gun spade crossbar", (kx - 0.084, ky - 0.118, kz), (kx + 0.084, ky - 0.118, kz), .008, "steel", 12)
    for gs in (-1, 1):
        c.rod("Nose gun spade grip", (kx + gs * 0.075, ky - 0.118, kz - 0.048),
              (kx + gs * 0.075, ky - 0.118, kz + 0.048), .011, "black", 12)
    # Saddle ammunition drum magazine mounted atop the breech cradle
    c.disk("Nose gun ammo drum", (kx, ky - 0.040, kz + 0.072), .052, .056, "frame", 20, (0, 1, 0))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: He111ShowcaseCockpit, ext: dict) -> None:
    air_bvh = ext["air_bvh"]
    glass_bvh = ext["glass_bvh"]
    rings = []
    for yf in (0.80, 1.30, 1.80, 2.30, 2.74):
        ox_hi = hull_outer_x(yf, 0.10, air_bvh, glass_bvh) - 0.032
        ox_lo = hull_outer_x(yf, FLOOR_Z + 0.04, air_bvh, glass_bvh) - 0.032
        rings.append([
            (ox_hi, yf, 0.10), (ox_lo, yf, FLOOR_Z + 0.04),
            (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.10),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.55, -0.02), (0.21, -0.02), (0.21, 0.33), (-0.54, 0.34),
    ], PANEL_Y + 0.015, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.82, 0.12), (-0.72, FLOOR_Z), (0.72, FLOOR_Z), (0.82, 0.12),
        (0.45, 0.72), (-0.45, 0.72),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="he111_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "he111_h16_cockpit_atlas.png")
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
            for key in ("crinkle", "metal", "frame", "rlm02", "steel", "leather", "rubber")
        }

        c = He111ShowcaseCockpit(atlas_path, surface_maps)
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
        generate_he111_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/he111-h16/model/he111-h16_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/he111-h16/model/he111-h16_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
