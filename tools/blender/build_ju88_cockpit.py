"""Build the showcase Junkers Ju 88 A-4 Schnellbomber cockpit (twin Jumo 211J-1, mid-1944).

Fitted directly to ``ju88-a4_lod0.glb`` separated BVHs (``ExteriorSkin``,
``ExteriorGlass``, ``ExteriorFrame``, ``ExteriorAftGlass``, ``ExteriorAftFrame``):
- Tight flat-faceted *Steilkanzel* (~110 mm headroom at eye ``(-0.220, 2.080, 1.955)``,
  steep flat windscreen ``~0.48 m`` ahead of eyes), single-manifold ``ArmourPane`` /
  ``QuarterPanes`` / ``HoodPane`` + geodesic beetle-eye ``NoseGlazing`` struts.
- Open glazed forward nose well (no solid floor pan or panel stanchions ahead of
  ``Y = 2.40``), suspended arched gull-wing ``Hauptgerätetafel`` + hanging
  ``Patinkompass``, bold staggered Rpm/Boost starboard panel + 6-dial angled
  starboard sill ledge, articulated port-frame ``Stuvi 5B`` sight, compact
  ``Rückblickspiegel``, forward nose ``Lotfe 7C``, aft ``Spant 8b`` ``FuG 10`` stack,
  port ``E 35``/``M1/M2``/clear trim disc, warm-neutral RLM 66 *Schwarzgrau* PBR maps,
  and direct-mesh animated ``ControlColumn``/pedals/levers/trims for ``Fit.Ju88``.

100% original geometry & procedural textures (Protected ADR-0015, zero swastikas).
"""

from __future__ import annotations

import argparse
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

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
        WIDE_STRIP_ASPECT,
        audit_cards,
        create_card,
        letterbox_square,
        pilot_eye_blender,
        placard_uv_corners,
        set_card_uvs,
        strip_size,
        unregistered_atlas_objects,
        wide_strip,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from build_bf109_cockpit import (  # noqa: F401, E402
        bezel_code_ring,
        cable_loom,
        corrugated_hose,
        hex_bolt,
        knurled_handwheel,
        lathe,
        padded_roll,
        rounded_strut,
        smooth_path,
        superellipse,
        sweep_closed,
    )
    from cockpit_primitives import (  # noqa: F401, E402
        GLAZED_LUFTWAFFE_BEZEL_CODE,
        build_recessed_bezel,
        corner_gusset,
        corrugated_sidewall_sheet,
        fairing_gusset_web,
        gated_quadrant_deck,
        overhead_latch_assembly,
        quilted_diamond_panel,
        rivet_frame_strip,
        sculpted_headrest,
        sculpted_overhead_console,
        sculpted_reflector_sight,
    )


# ---------------------------------------------------------------------------
# Authoritative Junkers Ju 88 A-4 Steilkanzel Coordinates (Blender Frame)
# +X starboard, +Y nose/forward, +Z up. Origin at CoG (NOSE_Y = 4.00).
# ---------------------------------------------------------------------------

PILOT_X = -0.220
PILOT_EYE = (-0.220, 2.080, 1.815)
FLOOR_Z = 0.940
PANEL_DZ = -0.125
PANEL_Y = 2.630
BLIND_Y = 2.612
AFT_BULKHEAD_Y = 1.185

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "ju88-a4"
ART_PX = 512

# Exact SpeedMarks, ClimbMarks & engine sweeps synced 1:1 with FighterCockpit.cs Fit.Ju88
GER_SPEED_MARKS = (100, 150, 200, 300, 400, 500, 600, 700, 750)
GER_SPEED_ANGLES = (-144, -132, -110, -60, -8, 44, 94, 132, 150)
JU88_CLIMB_MARKS = (15, 10, 5, 2.5, 0, 2.5, 5, 10, 15)
GER_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

JU88_DIALS: dict[str, tuple] = {
    "Airspeed": ("FAHRT", "km/h", GER_SPEED_MARKS, GER_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("STEIGT/SINKT", "m/s", JU88_CLIMB_MARKS, GER_CLIMB_ANGLES, 2),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("TOCHTERKOMPASS", "FÜHRER", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "TurnSlip": ("WENDEZEIGER", "L             R", (), (), 1),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "RpmLeft": ("DREHZAHL L", "U/min ×100", (5, 10, 15, 20, 25, 30, 35), tuple(range(-135, 136, 45)), 5),
    "RpmRight": ("DREHZAHL R", "U/min ×100", (5, 10, 15, 20, 25, 30, 35), tuple(range(-135, 136, 45)), 5),
    "BoostLeft": ("LADEDRUCK L", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"),
                  tuple(range(-135, 136, 45)), 4),
    "BoostRight": ("LADEDRUCK R", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"),
                   tuple(range(-135, 136, 45)), 4),
    "CoolantLeft": ("KÜHLSTOFF L", "°C", (50, 70, 90, 110, 130), (-135, -67.5, 0, 67.5, 135), 4),
    "CoolantRight": ("KÜHLSTOFF R", "°C", (50, 70, 90, 110, 130), (-135, -67.5, 0, 67.5, 135), 4),
    "OilTempLeft": ("SCHMIERST. L", "°C", (50, 70, 90, 110, 130), (-135, -67.5, 0, 67.5, 135), 4),
    "OilTempRight": ("SCHMIERST. R", "°C", (50, 70, 90, 110, 130), (-135, -67.5, 0, 67.5, 135), 4),
    "Fuel": ("KRAFTSTOFF", "Liter ×100", (0, 4, 8, 12, 16, 20), tuple(range(-135, 136, 54)), 4),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "OilPress": ("ÖLDRUCK", "kg/cm²", (0, 2, 4, 6, 8, 10), tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "FuelPress": ("KRAFTSTOFFDRUCK", "ata", ("0", "0.4", "0.8", "1.2", "1.6", "2.0"),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "OxygenFlow": ("SAUERSTOFF FLOW", "DURCHFLUSS", (), (), 1),
    "ElAlt": ("EL-HÖHE", "m", (0, 100, 200, 400, 600, 750), tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "Kurssteuerung": ("KURSSTEUERUNG", "K22", (), (), 1),
    "PitchTrim": ("HÖHENTRIMM", "KOPF / SCHW", ("K", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("QUERTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("SEITENTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "RadioDial": ("FuG 10", "kHz", (300, 400, 500, 600, 3000, 6000), tuple(range(-135, 136, 54)), 4),
    "LotfeDial": ("LOTFE 7C", "VORHALT °", (0, 10, 20, 30, 40, 50, 60), tuple(range(-135, 136, 45)), 5),
}

JU88_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(94, 150, (202, 46, 36))],
    "RpmLeft": [(-45, 45, (64, 156, 74)), (45, 90, (210, 166, 52)), (90, 135, (202, 46, 36))],
    "RpmRight": [(-45, 45, (64, 156, 74)), (45, 90, (210, 166, 52)), (90, 135, (202, 46, 36))],
    "BoostLeft": [(-45, 45, (64, 156, 74)), (45, 90, (210, 166, 52)), (90, 135, (202, 46, 36))],
    "BoostRight": [(-45, 45, (64, 156, 74)), (45, 90, (210, 166, 52)), (90, 135, (202, 46, 36))],
    "CoolantLeft": [(-68, 34, (64, 156, 74)), (34, 85, (210, 166, 52)), (85, 135, (202, 46, 36))],
    "CoolantRight": [(-68, 34, (64, 156, 74)), (34, 85, (210, 166, 52)), (85, 135, (202, 46, 36))],
    "OilTempLeft": [(-68, 34, (64, 156, 74)), (34, 85, (210, 166, 52)), (85, 135, (202, 46, 36))],
    "OilTempRight": [(-68, 34, (64, 156, 74)), (34, 85, (210, 166, 52)), (85, 135, (202, 46, 36))],
    "Fuel": [(-135, -88, (202, 46, 36))],
    "Oxygen": [(-135, -80, (202, 46, 36)), (-45, 135, (56, 138, 188))],
    "OilPress": [(-54, 27, (58, 152, 68))],
    "FuelPress": [(-27, 27, (58, 152, 68))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234", "Altitude": "Fl.22320", "Climb": "Fl.22382", "ElAlt": "Fl.22416",
    "RpmLeft": "Fl.22266", "RpmRight": "Fl.22266", "BoostLeft": "Fl.22371", "BoostRight": "Fl.22371",
    "CoolantLeft": "Fl.20342", "CoolantRight": "Fl.20342", "OilTempLeft": "Fl.20345",
    "OilTempRight": "Fl.20345", "Fuel": "Fl.20723", "Oxygen": "Fl.30420",
    "RadioDial": "Ln.21002", "LotfeDial": "Fl.52640",
}

JU88_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Sight": ("STUVI 5B  Fl.52950", "STURZFLUG-VISIER", 3.0, "dark"),
    "DiveBrake": ("STURZFLUGBREMSE  /  BZA", "EIN · AUS · ABFANGAUTOMATIK", 5.05, "red"),
    "Lotfe": ("LOTFE 7C  —  BZA 1", "ZIELGERÄT · BOMBENABWURF", 4.08, "dark"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 4.09, "dark"),
    "Power": ("2× JUMO 211 J LEISTUNGSHEBEL", "GAS · DREHZAHL · KÜHLER", 3.69, "dark"),
    "Trim": ("HÖHEN- / SEITENTRIMM", "KOPF · SCHWANZ · L / R", 4.69, "dark"),
    "Flap": ("LANDEKLAPPEN / FAHRWERK", "EIN  ·  START  ·  AUS", 3.17, "dark"),
    "Electrical": ("BORDNETZ  E 35 SELBSTSCHALTER", "ANLASSER · BOMBEN · FUNK · LICHT", 3.55, "dark"),
    "Radio": ("FuG 10  /  PeilG V  /  FuG 25a", "EK · SK · SL · EIGENVERST.", 5.12, "dark"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF  AUF / ZU", 3.2, "blue"),
    "Magneto": ("ZÜNDUNG JUMO 211 J", "0 · M1 · M2 · M1+2", 5.09, "dark"),
    "Warning": ("ACHTUNG — Vmax 600 km/h", "2× JUMO 211 J · MAX 1.8 ata", 5.69, "yellow"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(JU88_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(JU88_PLACARDS, len(ATLAS_SLOTS))})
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
            shade = 1.0 - 0.48 * min(1.0, (r - 0.74) / 0.26) ** 2 if r > 0.74 else 1.0 + 0.04 * (1.0 - r / 0.74)
            bezel_dir = max(0.0, (-dx * 0.35 - dy * 0.85))
            if r > 0.80:
                shade *= 1.0 - 0.22 * min(1.0, (r - 0.80) / 0.20) * bezel_dir
            r0, g0, b0 = px[xx, yy]
            px[xx, yy] = (max(0, min(255, int(r0 * shade))), max(0, min(255, int(g0 * shade))), max(0, min(255, int(b0 * shade))))


def generate_ju88_atlas(path: str) -> None:
    """Paint 2048x2048 7x7 Luftwaffe Ju 88 A-4 dial & placard atlas synced to Fit.Ju88."""
    from PIL import Image, ImageDraw
    if _GEN_MAPS_MODE:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 23, 22))
    fonts = {s: _load_pil_font(s) for s in (14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
                    ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL))

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(JU88_DIALS.items()):
        rng = random.Random(idx * 137 + 8844)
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
                    tpx[xx, yy] = (max(14, v + 4), max(18, v + 7), max(12, v - 2))
                else:
                    tpx[xx, yy] = (max(14, v), max(14, v), max(13, v - 1))

        draw = ImageDraw.Draw(tile)
        ink, muted = (234, 228, 184), (162, 160, 138)
        label, unit, marks, angles, divisions = spec
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 54, 52), width=2)
        for a0, a1, col in JU88_ARCS.get(name, ()):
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
                        draw.line((dial_pt(sub, 223), dial_pt(sub, 198 if is_half else 207)),
                                  fill=ink if is_half else muted, width=4 if is_half else 3)

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "TurnSlip", "Kurssteuerung"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 48, 46), outline=(82, 84, 80), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 17, 16), width=2)

        if label and name not in {"TurnSlip", "Clock"}:
            f_lbl = fonts[22 if len(label) > 12 else (26 if len(label) > 9 else 30)]
            draw.text((c, 194 if name in {"PitchTrim", "RollTrim", "YawTrim"} else 188),
                      label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name not in {"TurnSlip", "Clock"}:
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in FL_CODES:
            draw.text((c, 392), FL_CODES[name], font=fonts[16], fill=(116, 118, 112), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                draw.line((dial_pt(ang, 214), dial_pt(ang, 184 if ang == 0 else 192)),
                          fill=ink, width=6 if ang in (-30, 0, 30) else 4)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)
        elif name == "TurnSlip":
            draw.arc((88, 168, 424, 372), 38, 142, fill=(64, 66, 64), width=20)
            draw.arc((88, 168, 424, 372), 39, 141, fill=muted, width=7)
            for xx in (214, 298):
                draw.line((xx, 332, xx, 376), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                draw.line((dial_pt(ang, 222), dial_pt(ang, 190 if ang in (-45, 0, 45) else 204)), fill=ink, width=5)
            draw.text((c - 104, 128), "L", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c + 104, 128), "R", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c, 226), "WENDEZEIGER", font=fonts[24], fill=ink, anchor="mm")
            draw.line((c, c + 36, c, 94), fill=ink, width=10)
            draw.ellipse((c - 18, c - 18, c + 18, c + 18), fill=(36, 37, 36), outline=ink, width=4)
        elif name in {"Direction", "Kurssteuerung"}:
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(32, 34, 32), outline=muted, width=5)
            if name == "Kurssteuerung":
                for gx, gl in ((-110, "33"), (-55, "N"), (0, "3"), (55, "6"), (110, "O")):
                    draw.line((c + gx, 198, c + gx, 234), fill=ink, width=5)
                    draw.text((c + gx, 272), gl, font=fonts[26], fill=ink, anchor="mm")
            draw.line((c, 160, c, 194), fill=ink, width=6)
        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 68, 66), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 112, 106), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)
        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8, fill=(36, 38, 36), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")
        elif name == "RadioDial":
            draw.ellipse((c - 170, c - 170, c + 170, c + 170), outline=(196, 168, 72), width=4)
            draw.ellipse((c - 115, c - 115, c + 115, c + 115), outline=(112, 134, 96), width=3)
            draw.line((c, 58, c, 240), fill=(214, 58, 42), width=5)
            draw.ellipse((c - 24, c - 24, c + 24, c + 24), fill=(42, 44, 42), outline=ink, width=3)
        elif name == "LotfeDial":
            draw.ellipse((c - 132, c - 132, c + 132, c + 132), outline=(146, 152, 132), width=3)
            draw.line((c - 120, c, c + 120, c), fill=(116, 120, 112), width=2)
            draw.line((c, c - 120, c, c + 120), fill=(116, 120, 112), width=2)
            draw.line((*dial_pt(204.0, 32), *dial_pt(24.0, 166)), fill=(236, 212, 92), width=7)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 37, 36), outline=ink, width=3)
        elif name == "OxygenFlow":
            draw.ellipse((c - 58, c - 52, c + 58, c + 64), fill=(20, 22, 20), outline=(84, 88, 84), width=5)
            draw.rectangle((c - 32, c - 14, c + 32, c + 28), fill=(194, 202, 184))
        elif name in {"Fuel", "Oxygen", "Clock", "OilPress", "FuelPress", "ElAlt"}:
            if name == "Clock":
                draw.text((c, 168), "Bo-Uk 1", font=fonts[20], fill=muted, anchor="mm")
                for ang_c, rad_c, wid_c in ((300.0, 126, 10), (60.0, 174, 7)):
                    draw.line((*dial_pt(ang_c + 180, 28), *dial_pt(ang_c, rad_c)), fill=ink, width=wid_c)
            else:
                ang_park = {"Fuel": 62.0, "Oxygen": 56.0, "OilPress": 26.0, "FuelPress": 12.0, "ElAlt": -40.0}[name]
                draw.line((*dial_pt(ang_park + 180, 36), *dial_pt(ang_park, 174)), fill=ink, width=8)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 37, 36), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    for name, (l1, l2, aspect, style) in JU88_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {"dark": (30, 31, 30), "red": (112, 26, 22), "yellow": (132, 102, 30), "blue": (36, 62, 82)}
        fg_map = {"dark": ((232, 228, 208), (178, 178, 170), (140, 142, 138)),
                  "red": ((244, 238, 226), (224, 204, 194), (218, 198, 188)),
                  "yellow": ((22, 22, 20), (42, 38, 24), (60, 52, 30)),
                  "blue": ((236, 240, 244), (192, 210, 224), (168, 190, 208))}
        bg = bg_map[style]
        fg1, fg2, brd = fg_map[style]
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)

        def _fit(text: str, start_px: int):
            sz = start_px
            while sz > 12:
                f = _load_pil_font(sz)
                bb = d.textbbox((0, 0), text, font=f)
                if bb[2] - bb[0] <= w_px - 96:
                    return f
                sz -= 2
            return _load_pil_font(12)

        d.text((w_px * 0.5, h_px * 0.34), l1, font=_fit(l1, max(18, int(h_px * 0.30))), fill=fg1, anchor="mm")
        d.line((44, h_px * 0.56, w_px - 44, h_px * 0.56), fill=brd, width=2)
        d.text((w_px * 0.5, h_px * 0.76), l2, font=_fit(l2, max(14, int(h_px * 0.21))), fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, bg, fg1, brd)
        paste_tile(slot, letterbox_square(strip, bg))

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path, n: int = 512) -> dict[str, tuple[str, str, str]]:
    """Warm-neutral matte RLM 66 Schwarzgrau, RLM 02, brushed steel, leather & rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1944088)

    def _tile_noise(scale: int) -> np.ndarray:
        arr = (rng.normal(0.0, 1.0, (scale, scale)) + 3.0) / 6.0
        img = Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), "L")
        return np.asarray(img.resize((n, n), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0 - 0.5

    def _nrm(h: np.ndarray, strength: float) -> np.ndarray:
        dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * strength
        dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * strength
        nz = np.ones_like(h)
        inv = 1.0 / np.sqrt(dx * dx + dy * dy + nz * nz)
        # OpenGL: green points up, array rows run down
        return np.clip(np.stack([-dx * inv * 0.5 + 0.5, dy * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    yy, _ = np.mgrid[0:n, 0:n]
    specs = {}

    cr = 0.56 * _tile_noise(168) + 0.32 * _tile_noise(96) + 0.12 * _tile_noise(32)
    specs["crinkle"] = (
        np.clip(np.stack([42 + cr * 18, 43 + cr * 18, 41 + cr * 18], axis=-1), 22, 68).astype(np.uint8),
        _nrm(cr, 3.0),
        np.clip(np.stack([np.full((n, n), 255), 184 + cr * 28, np.full((n, n), 14)], axis=-1), 0, 255).astype(np.uint8),
    )

    pm = 0.35 * _tile_noise(96) + 0.40 * _tile_noise(28) + 0.25 * _tile_noise(12)
    specs["metal"] = (
        np.clip(np.stack([54 + pm * 16, 56 + pm * 16, 53 + pm * 15], axis=-1), 34, 78).astype(np.uint8),
        _nrm(pm, 1.15),
        np.clip(np.stack([np.full((n, n), 255), 160 + pm * 22, np.full((n, n), 34)], axis=-1), 0, 255).astype(np.uint8),
    )

    r02 = 0.42 * _tile_noise(64) + 0.38 * _tile_noise(24) + 0.20 * _tile_noise(10)
    specs["rlm02"] = (
        np.clip(np.stack([64 + r02 * 16, 68 + r02 * 16, 54 + r02 * 14], axis=-1), 42, 88).astype(np.uint8),
        _nrm(r02, 1.35),
        np.clip(np.stack([np.full((n, n), 255), 182 + r02 * 24, np.full((n, n), 28)], axis=-1), 0, 255).astype(np.uint8),
    )

    lt = 0.55 * _tile_noise(128) + 0.30 * _tile_noise(48) + 0.15 * _tile_noise(16)
    specs["leather"] = (
        np.clip(np.stack([42 + lt * 14, 30 + lt * 11, 22 + lt * 9], axis=-1), 22, 64).astype(np.uint8),
        _nrm(lt, 2.3),
        np.clip(np.stack([np.full((n, n), 255), 186 + lt * 26, np.full((n, n), 6)], axis=-1), 0, 255).astype(np.uint8),
    )

    rb = 0.40 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32) + 0.40 * _tile_noise(128)
    specs["rubber"] = (
        np.clip(np.stack([26 + rb * 9, 27 + rb * 9, 26 + rb * 9], axis=-1), 14, 40).astype(np.uint8),
        _nrm(rb, 2.2),
        np.clip(np.stack([np.full((n, n), 255), 214 - rb * 18, np.full((n, n), 6)], axis=-1), 0, 255).astype(np.uint8),
    )

    out = {}
    for key, (alb, nrm, orm) in specs.items():
        pa, pn, po = str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png")
        Image.fromarray(alb, "RGB").save(pa)
        Image.fromarray(nrm, "RGB").save(pn)
        Image.fromarray(orm, "RGB").save(po)
        out[key] = (pa, pn, po)
    return out


# ---------------------------------------------------------------------------
# Exterior BVH Extraction (Separated ExteriorSkin & Flat Steilkanzel Glass)
# ---------------------------------------------------------------------------


def _inset_pt(p: tuple[float, float, float], amount: float = 0.0045) -> tuple[float, float, float]:
    v = Vector(p)
    ctr = Vector((0.0, v.y, 1.05))
    rad = v - ctr
    if rad.length > 0.02:
        v = ctr + rad * ((rad.length - amount) / rad.length)
    return tuple(v)


def extract_exterior_geometry(exterior_path: Path) -> dict:
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    skin_obj = bpy.data.objects.get("ExteriorSkin")
    glass_obj = bpy.data.objects.get("ExteriorGlass")
    frame_obj = bpy.data.objects.get("ExteriorFrame")
    aft_glass_obj = bpy.data.objects.get("ExteriorAftGlass")
    aft_frame_obj = bpy.data.objects.get("ExteriorAftFrame")
    extra_hull_objs = [
        bpy.data.objects.get(name)
        for name in (
            "NoseCabinBelly",
            "ExtBolaVentralShell",
            "ExteriorHideCap_nose",
            "ExteriorHideCap_bombardier",
            "ExteriorHideCap_ventral",
        )
    ]
    if skin_obj is None or glass_obj is None:
        raise RuntimeError(f"{exterior_path} is missing ExteriorSkin or ExteriorGlass")

    def bvh_for(objs) -> BVHTree:
        verts, tris, off = [], [], 0
        for obj in objs:
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            verts.extend(mw @ v.co for v in obj.data.vertices)
            tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off) for t in obj.data.loop_triangles)
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    gm = glass_obj.matrix_world
    g_raw = [tuple(gm @ v.co) for v in glass_obj.data.vertices]
    g_inset = [_inset_pt(p, 0.0045) for p in g_raw]
    g_faces = [tuple(p.vertices) for p in glass_obj.data.polygons]

    def _nearest_g(tx: float, ty: float, tz: float):
        tgt = Vector((tx, ty, tz))
        best_i = min(range(len(g_raw)), key=lambda i: (Vector(g_raw[i]) - tgt).length_squared)
        return g_inset[best_i], g_raw[best_i]

    def _solve_coplanar_y(p0, p1, p2, x_val: float, z_val: float) -> float:
        n = (Vector(p1) - Vector(p0)).cross(Vector(p2) - Vector(p0))
        return (Vector(p0).dot(n) - n.x * x_val - n.z * z_val) / n.y

    p_cf_r = (0.000, 2.860, 1.640)
    p_ct_r = (0.000, 2.520, 1.935)
    p_af_r = (0.470, 2.790, 1.600)
    at_y = _solve_coplanar_y(p_cf_r, p_ct_r, p_af_r, 0.405, 1.895)
    qt_y = _solve_coplanar_y(p_af_r, (0.405, at_y, 1.895), (0.585, 2.480, 1.445), 0.440, 1.880)

    kp = {
        "cf": _nearest_g(0.000, 2.860, 1.640),
        "ct": _nearest_g(0.000, 2.520, 1.935),
        "pk_c": _nearest_g(0.000, 2.020, 1.990),
        "aft_c": _nearest_g(0.000, 1.160, 1.840),
        "af_l": _nearest_g(-0.470, 2.790, 1.600),
        "af_r": _nearest_g(0.470, 2.790, 1.600),
        "at_l": _nearest_g(-0.405, at_y, 1.895),
        "at_r": _nearest_g(0.405, at_y, 1.895),
        "qf_l": _nearest_g(-0.585, 2.480, 1.445),
        "qf_r": _nearest_g(0.585, 2.480, 1.445),
        "qt_l": _nearest_g(-0.440, qt_y, 1.880),
        "qt_r": _nearest_g(0.440, qt_y, 1.880),
        "mf_l": _nearest_g(-0.615, 2.020, 1.445),
        "mf_r": _nearest_g(0.615, 2.020, 1.445),
        "mt_l": _nearest_g(-0.445, 2.020, 1.895),
        "mt_r": _nearest_g(0.445, 2.020, 1.895),
        "rf_l": _nearest_g(-0.585, 1.160, 1.460),
        "rf_r": _nearest_g(0.585, 1.160, 1.460),
        "rt_l": _nearest_g(-0.410, 1.160, 1.785),
        "rt_r": _nearest_g(0.410, 1.160, 1.785),
        "ns_l": _nearest_g(-0.515, 3.220, 1.120),
        "ns_r": _nearest_g(0.515, 3.220, 1.120),
        "ns_c": _nearest_g(0.000, 3.220, 1.505),
    }
    assert len({v[1] for v in kp.values()}) == len(kp), "Steilkanzel kp corner aliasing detected"

    return {
        "air_bvh": bvh_for([skin_obj, *extra_hull_objs]),
        "glass_bvh": bvh_for([glass_obj]),
        "hull_bvh": bvh_for([skin_obj, glass_obj, aft_glass_obj, aft_frame_obj, *extra_hull_objs]),
        "glass_verts": g_inset,
        "glass_faces": g_faces,
        "kp_in": {k: v[0] for k, v in kp.items()},
        "kp_ext": {k: v[1] for k, v in kp.items()},
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree) -> float:
    y_q = max(1.10, min(3.92, y))
    hit2, _, _, _ = hull_bvh.ray_cast(Vector((0.95, y_q, z)), Vector((-1.0, 0.0, 0.0)), 0.92)
    if hit2 is not None and 0.04 < abs(hit2.x) < 0.85:
        return abs(hit2.x)
    hit, _, _, _ = hull_bvh.ray_cast(Vector((0.02, y_q, z)), Vector((1.0, 0.0, 0.0)), 0.92)
    if hit is not None and 0.04 < abs(hit.x) < 0.85:
        return abs(hit.x)
    return 0.56


def hull_top_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    y_q = max(1.10, min(3.92, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 2.50)), Vector((0.0, 0.0, -1.0)), 2.20)
    if hit is not None and hit.z > 0.50:
        return float(hit.z)
    return 1.95


def hull_bot_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    y_q = max(1.10, min(3.92, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, -0.50)), Vector((0.0, 0.0, 1.0)), 2.20)
    if hit is not None and hit.z < 1.50:
        return float(hit.z)
    return 0.45


def _clamp_inside_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.026) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = hull_outer_x(y, z, hull_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    tz = hull_top_z(x, y, hull_bvh)
    if z > tz - margin:
        z = tz - margin
    return (x, y, z)


# ---------------------------------------------------------------------------
# Ju 88 A-4 Builder Context
# ---------------------------------------------------------------------------


class Ju88ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        cr_alb, cr_nrm, cr_orm = surface_maps["crinkle"]
        mt_alb, mt_nrm, mt_orm = surface_maps["metal"]
        r02_alb, r02_nrm, r02_orm = surface_maps["rlm02"]
        lt_alb, lt_nrm, lt_orm = surface_maps["leather"]
        rb_alb, rb_nrm, rb_orm = surface_maps["rubber"]

        self.mat = {
            "panel": image_material("Ju88Rlm66Crackle", cr_alb, cr_nrm, uv_scale=4.2, orm_path=cr_orm),
            "subpanel": image_material("Ju88Rlm66Board", cr_alb, cr_nrm, uv_scale=4.2, orm_path=cr_orm),
            "blind": image_material("Ju88BlindCrackle", cr_alb, cr_nrm, uv_scale=4.8, orm_path=cr_orm),
            "paint": image_material("Ju88Rlm66Paint", mt_alb, mt_nrm, uv_scale=2.6, orm_path=mt_orm),
            "frame": material("Ju88Rlm66Frame", (.048, .050, .046), .58, .18),
            "flange": material("Ju88Rlm66Flange", (.034, .035, .032), .52, .22),
            "wellblech": image_material("Ju88Rlm02Wellblech", r02_alb, r02_nrm, uv_scale=3.0, orm_path=r02_orm),
            "alloy": material("Ju88Alloy", (.32, .33, .31), .32, .85),
            "steel": material("Ju88Steel", (.20, .21, .20), .36, .80),
            "fastener": material("Ju88Fastener", (.30, .31, .29), .38, .72),
            "zinc": material("Ju88Zinc", (.34, .35, .32), .40, .70),
            "black": material("Ju88Bakelite", (.018, .018, .017), .36, .03),
            "tape": material("Ju88ClothTape", (.16, .16, .14), .88, .02),
            "brass": material("Ju88Brass", (.42, .27, .082), .36, .80),
            "oxide": material("Ju88Oxide", (.28, .08, .04), .48, .12),
            "red": material("Ju88Red", (.46, .038, .024), .40, .05),
            "amber": material("Ju88AmberLamp", (.72, .40, .035), .30, .04),
            "yellow": material("Ju88Yellow", (.48, .35, .05), .48, .02),
            "green": material("Ju88GreenLamp", (.065, .230, .085), .30, .04),
            "blue": material("Ju88Blue", (.052, .120, .220), .44, .10),
            "oxygen_blue": material("Ju88OxygenBlue", (.048, .095, .148), .44, .18),
            "leather": image_material("Ju88Leather", lt_alb, lt_nrm, uv_scale=4.5, orm_path=lt_orm),
            "rubber": image_material("Ju88Rubber", rb_alb, rb_nrm, uv_scale=5.5, orm_path=rb_orm),
            "ink": material("Ju88Needle", (.86, .84, .64), .48, .04),
            "optic": material("Ju88Optic", (.06, .14, .18), .06, .15),
            "refl_edge": material("Ju88ReflEdge", (.08, .26, .18), .14, .0, alpha=.52, double_sided=True),
            "sun_filter": material("Ju88SunFilter", (.08, .14, .08), .12, .0, alpha=.38, double_sided=True),
            "perspex": material("Ju88ClearPerspex", (.62, .68, .66), .12, .02, alpha=.28, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "mirror": material("Ju88Mirror", (.56, .62, .60), .08, .92),
            "dial": image_material("Ju88DialAtlas", atlas_path, roughness=.64, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "refl_edge", "sun_filter", "perspex", "dial", "mirror"}:
                continue
            self._wire_vertex_ao(mat)

    @staticmethod
    def _wire_vertex_ao(mat: bpy.types.Material) -> None:
        if not mat.use_nodes:
            return
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        bsdf = nodes.get("Principled BSDF")
        if bsdf is None:
            return
        vcol = nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = "Color"
        mix = nodes.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        base_in = bsdf.inputs["Base Color"]
        if base_in.is_linked:
            src = base_in.links[0].from_socket
            links.remove(base_in.links[0])
            links.new(src, mix.inputs["A"])
        else:
            mix.inputs["A"].default_value = tuple(base_in.default_value)
        links.new(vcol.outputs["Color"], mix.inputs["B"])
        links.new(mix.outputs["Result"], base_in)

    def mesh(self, name: str, verts, faces, mat_key: str, smooth: bool = False, split_deg: float = 36.0):
        return mesh_object(name, verts, faces, self.group, self.mat[mat_key], smooth=smooth, split_angle_deg=split_deg)

    def card(self, name: str, verts, faces, mat_key: str, facing: str = "eye", kind: str | None = None):
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = ("needle" if name.startswith("Needle") else "rotor" if name == "DirectionCard" else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        return placard_uv_corners(JU88_PLACARDS[slot_key][2])

    def bevel(self, obj: bpy.types.Object, width: float):
        if width > 0:
            mod = obj.modifiers.new("Bevel", "BEVEL")
            mod.width, mod.segments, mod.limit_method = width, 2, "ANGLE"
            mod.angle_limit = math.radians(35)
        return obj

    def box(self, name: str, xyz, size, mat_key: str, edge: float = .003, rotation=(0, 0, 0), smooth: bool = False):
        obj = self.bevel(box(name, xyz, size, self.group, self.mat[mat_key], rotation=rotation), edge)
        if smooth:
            for p in obj.data.polygons:
                p.use_smooth = True
        return obj

    def rod(self, name: str, a, b, r: float, mat_key: str, n: int = 12):
        return cylinder_between(name, a, b, r, self.group, self.mat[mat_key], vertices=n)

    def tube(self, name: str, points, r: float, mat_key: str, res: int = 4):
        return tube_from_points(name, points, r, self.group, self.mat[mat_key], resolution=res)

    def disk(self, name: str, xyz, r: float, depth: float, mat_key: str, n: int = 24, axis=(0, 1, 0)):
        return cylinder(name, xyz, r, depth, self.group, self.mat[mat_key], axis=axis, vertices=n)

    def plate(self, name: str, xz, y: float, depth: float, mat_key: str, edge: float = .0025):
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        return self.bevel(self.mesh(name, [(x, y + off, z) for off in (0, depth) for x, z in xz], faces, mat_key), edge)

    def swept_section(self, name: str, path, profile, up_fn, mat_key: str, split_deg: float = 32.0,
                      flange_mat: str | None = None, flange_edges=()):
        n_pts, n_prof = len(path), len(profile)
        verts = []
        for idx, pt in enumerate(path):
            p = Vector(pt)
            tang = ((Vector(path[1]) - p) if idx == 0 else (p - Vector(path[-2])) if idx == n_pts - 1
                    else (Vector(path[idx + 1]) - Vector(path[idx - 1]))).normalized()
            inward = Vector(up_fn(p))
            inward = (inward - tang * inward.dot(tang)).normalized()
            side = tang.cross(inward).normalized()
            verts.extend(tuple(p + side * u + inward * v) for u, v in profile)
        faces = [
            (i * n_prof + k, i * n_prof + (k + 1) % n_prof, (i + 1) * n_prof + (k + 1) % n_prof, (i + 1) * n_prof + k)
            for i in range(n_pts - 1) for k in range(n_prof)
        ] + [tuple(range(n_prof - 1, -1, -1)), tuple((n_pts - 1) * n_prof + k for k in range(n_prof))]
        obj = self.mesh(name, verts, faces, mat_key, smooth=True, split_deg=split_deg)
        if flange_mat and flange_edges:
            obj.data.materials.append(self.mat[flange_mat])
            fset, n_strip = set(flange_edges), (n_pts - 1) * n_prof
            for idx, poly in enumerate(obj.data.polygons):
                if idx < n_strip and (idx % n_prof) in fset:
                    poly.material_index = 1
        return obj

    def screw(self, p, r: float = .0030, axis=(0, -1, 0), mat_key: str = "fastener"):
        self.disk("Screw head", p, r, .0020, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0011
        self.rod("Recessed slot", center - along * r * .55, center + along * r * .55, .00040, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0022, mat_key: str = "fastener"):
        axis = Vector(normal).normalized()
        u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < .9 else Vector((1, 0, 0))).normalized()
        v = axis.cross(u)
        rings = [(1.0, 0.0), (.78, .35), (.32, .52)]
        n = 8
        verts = [Vector(p) + radius * (h * axis + rr * (math.cos(a) * u + math.sin(a) * v))
                 for rr, h in rings for a in (math.tau * i / n for i in range(n))]
        faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                 for i in range(len(rings) - 1) for j in range(n)] + [tuple((len(rings) - 1) * n + i for i in range(n))]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def skin(self, name: str, rings, mat_key: str, thickness: float = 0.0, smooth: bool = True):
        n = len(rings[0])
        obj = self.mesh(
            name, [v for ring in rings for v in ring],
            [(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j)
             for i in range(len(rings) - 1) for j in range(n - 1)],
            mat_key, smooth,
        )
        if thickness:
            mod = obj.modifiers.new("Skin gauge", "SOLIDIFY")
            mod.thickness, mod.offset = thickness, 0
        return obj

    @staticmethod
    def circle(r: float, y: float = 0.0, segments: int = 36):
        return [(r * math.cos(math.tau * i / segments), y, r * math.sin(math.tau * i / segments)) for i in range(segments)]

    def uv(self, name: str, u: float, v: float):
        i = self.slots[name]
        return (
            ((i % ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * u) / ATLAS_SIZE,
            1.0 - ((i // ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * (1.0 - v)) / ATLAS_SIZE,
        )

    def badge(self, name: str, corners, key: str | None = None, facing: str = "eye"):
        slot_key = key or name
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial", facing=facing)
        corner_uvs = self.placard_uv_map(slot_key)
        set_card_uvs(obj, lambda vi: self.uv(slot_key, *corner_uvs[vi]))
        self.atlas_objects.add(obj)
        return obj

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float,
                      tilt_deg: float = 0.0, name: str | None = None, forward_y: bool = False):
        if forward_y:
            # Faces +Y (mounted on aft bulkhead Spant 8b, rotated 0 around Z, viewed looking aft)
            self.box(f"{name or key} backing", (x, y - .0024, z), (w + .004, .0035, h + .004), "steel", .0008)
            hw, hh = w * 0.5, h * 0.5
            pts = [(x + hw, y, z - hh), (x - hw, y, z - hh), (x - hw, y, z + hh), (x + hw, y, z + hh)]
            return self.badge(name or key, pts, key=key)
        self.box(f"{name or key} backing", (x, y + .0024, z), (w + .004, .0035, h + .004), "steel", .0008,
                 rotation=(math.radians(tilt_deg), 0, 0))
        ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        hw, hh = w * 0.5, h * 0.5
        pts = [(x - hw, y + hh * st, z - hh * ct), (x + hw, y + hh * st, z - hh * ct),
               (x + hw, y - hh * st, z + hh * ct), (x - hw, y - hh * st, z + hh * ct)]
        return self.badge(name or key, pts, key=key)

    def placard_side(self, key: str, x: float, y: float, z: float, w_y: float, h_z: float,
                     normal_x: float, name: str | None = None):
        self.box(f"{name or key} backing", (x - normal_x * .0022, y, z), (.0035, w_y + .004, h_z + .004), "steel", .0008)
        hy, hz = w_y * 0.5, h_z * 0.5
        pts = ([(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
               if normal_x > 0 else
               [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)])
        return self.badge(name or key, pts, key=key)

    def placard_console(self, key: str, x: float, y: float, z: float, len_y: float, depth_x: float,
                        side: int, name: str | None = None):
        self.box(f"{name or key} backing", (x, y, z - .0022), (depth_x + .004, len_y + .004, .0035), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        if side < 0:
            pts = [(x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z), (x - hx, y - hy, z)]
        elif side > 0:
            pts = [(x - hx, y + hy, z), (x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z)]
        else:
            pts = [(x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z)]
        return self.badge(name or key, pts, key=key, facing="up")

    def oriented_dial(self, name: str, center, target, r: float, tile: str, code_mat: str | None = None):
        """Circular dial + 9-step bezel + screw ring aimed straight at `target` (eye)."""
        c_vec = Vector(center)
        n = (Vector(target) - c_vec).normalized()
        up_ref = Vector((0, 0, 1)) if abs(n.z) < 0.92 else Vector((0, 1, 0))
        right = up_ref.cross(n).normalized()  # BL->BR so right x up = +n
        up = n.cross(right).normalized()
        # Note basis columns: x_col=right, y_col=n_opp(-n), z_col=up -> local -Y = +n!
        rot_m = Matrix((
            (right.x, -n.x, up.x, c_vec.x),
            (right.y, -n.y, up.y, c_vec.y),
            (right.z, -n.z, up.z, c_vec.z),
            (0.0, 0.0, 0.0, 1.0),
        ))
        bezel_p = [(1.10, .004), (1.10, -.004), (1.04, -.011), (.96, -.013), (.89, -.004)]
        ns = 24
        b_verts = [tuple(rot_m @ Vector((vx, yy, vz))) for rr, yy in bezel_p for vx, _, vz in self.circle(rr * r, 0.0, ns)]
        self.mesh(f"{name} bezel", b_verts,
                  [(i * ns + j, i * ns + (j + 1) % ns, (i + 1) * ns + (j + 1) % ns, (i + 1) * ns + j)
                   for i in range(len(bezel_p) - 1) for j in range(ns)], "black", True)
        if code_mat:
            c_verts = [tuple(rot_m @ Vector((vx, -.0128, vz))) for vx, _, vz in self.circle(1.02 * r, 0.0, 20)]
            c_verts += [tuple(rot_m @ Vector((vx, -.0128, vz))) for vx, _, vz in self.circle(0.95 * r, 0.0, 20)]
            self.mesh(f"{name} code ring", c_verts,
                      [(j, (j + 1) % 20, 20 + (j + 1) % 20, 20 + j) for j in range(20)], code_mat, True)
        d_verts = [tuple(rot_m @ Vector((vx, -.004, vz))) for vx, _, vz in self.circle(0.94 * r, 0.0, 24)]
        obj = self.card(f"{name} dial", d_verts, [tuple(range(24))], "dial")
        uv = obj.data.uv_layers.new().data
        local_2d = [(vx, vz) for vx, _, vz in self.circle(0.94 * r, 0.0, 24)]
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vx, vz = local_2d[obj.data.loops[li].vertex_index]
                uv[li].uv = self.uv(tile, .5 + .5 * vx / (0.94 * r), .5 + .5 * vz / (0.94 * r))
        self.atlas_objects.add(obj)
        cov_v = [tuple(rot_m @ Vector((vx, -.0135, vz))) for vx, _, vz in self.circle(0.88 * r, 0.0, 20)]
        self.covers.append(self.card(f"{name} glass", cov_v, [tuple(range(20))], "glass"))
        return rot_m

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new().data
        for i, pt in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = pt
        self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vx, _, vz = obj.data.vertices[obj.data.loops[li].vertex_index].co
                u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
                uv[li].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0014):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r), (0, .93 * r), (-width, .54 * r)]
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
            sy, cr = math.copysign(abs(sp) ** 0.72, sp), abs(cp) ** 0.72
            for j in range(n_u):
                th = math.tau * j / n_u
                verts.append((cx + rx * cr * math.cos(th), cy + ry * sy, cz + rz * cr * math.sin(th)))
        faces = [(i * n_u + j, i * n_u + (j + 1) % n_u, (i + 1) * n_u + (j + 1) % n_u, (i + 1) * n_u + j)
                 for i in range(n_v - 1) for j in range(n_u)]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Ju88DialAtlas"), -1)
        mw = obj.matrix_world
        for poly in mesh.polygons:
            if poly.material_index == dial_idx:
                continue
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for li in poly.loop_indices:
                v = mw @ mesh.vertices[mesh.loops[li].vertex_index].co
                uv_data[li].uv = (v.x, v.y) if (az >= ax and az >= ay) else (v.y, v.z) if ax >= ay else (v.x, v.z)

    def _bake_vertex_ao(self, obj: bpy.types.Object) -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "Ju88DialAtlas"), -1)
        col_attr = data.color_attributes.get("Color") or data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.45, min(1.0, uv2_data[li].uv[0] * 1.06))
                base = li * 4
                rgba[base], rgba[base + 1], rgba[base + 2], rgba[base + 3] = ao, ao, ao, 1.0
        col_attr.data.foreach_set("color", rgba)

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        audit_cards(self.cards, pilot_eye_blender(CARD_AUDIT_ID), CARD_AUDIT_ID)

    def verify_against_exterior(self, ext: dict) -> None:
        hull_bvh = ext["hull_bvh"]
        refl = bpy.data.objects.get("ReflectorPane")
        if refl is not None:
            pts = [refl.matrix_world @ v.co for v in refl.data.vertices]
            ctr = sum(pts, Vector((0, 0, 0))) / len(pts)
            print(f"ReflectorPane eye-line ref offset: lateral={abs(ctr.x - PILOT_EYE[0]) * 1000:.2f} mm, vertical={abs(ctr.z - PILOT_EYE[2]) * 1000:.2f} mm")

        penetrations, max_pen_mm, worst_name = 0, 0.0, ""
        by_obj: dict[str, tuple[int, float, str]] = {}
        for obj in self.group.objects:
            if obj.type != "MESH":
                continue
            nm = obj.name
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "QuarterPanes", "Reflector")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                ox = hull_outer_x(p.y, p.z, hull_bvh)
                tz = hull_top_z(p.x, p.y, hull_bvh)
                bz = hull_bot_z(p.x, p.y, hull_bvh)
                pen_mm = 0.0
                if abs(p.x) > ox + 0.001:
                    pen_mm = max(pen_mm, (abs(p.x) - ox) * 1000.0)
                if p.z > tz + 0.001:
                    pen_mm = max(pen_mm, (p.z - tz) * 1000.0)
                if p.z < bz - 0.001:
                    pen_mm = max(pen_mm, (bz - p.z) * 1000.0)
                if pen_mm > 0.0:
                    penetrations += 1
                    prev = by_obj.get(nm, (0, 0.0, ""))
                    info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) ox={ox:.3f} z={bz:.3f}..{tz:.3f}"
                    by_obj[nm] = (prev[0] + 1, max(prev[1], pen_mm), info if pen_mm >= prev[1] else prev[2])
                    if pen_mm > max_pen_mm:
                        max_pen_mm, worst_name = pen_mm, f"{nm} @ {info}"
        if by_obj:
            for onm, (cnt, pmm, info) in sorted(by_obj.items(), key=lambda kv: -kv[1][1]):
                print(f"  PENETRATION {onm}: {cnt} verts, max={pmm:.2f} mm @ {info}")
        print(f"Exterior skin penetration audit: {penetrations} vertices (max={max_pen_mm:.2f} mm {worst_name})")
        if penetrations > 0:
            raise RuntimeError(f"Exterior skin penetration detected: {penetrations} verts, worst: {worst_name}")

    def export(self, output: Path, ext: dict) -> None:
        self.audit_cards()
        for obj in self.covers:
            obj.data.materials[0] = self.mat["glass"]
        self.live.append(join_cockpit_meshes("GaugeGlazing", self.covers, self.group))
        for obj in list(self.group.objects):
            if obj.type != "MESH":
                continue
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if obj not in self.live:
                self._assign_cubic_uvs(obj)

        self.verify_against_exterior(ext)

        animated_nodes: dict[str, bpy.types.Object] = {}
        animated_pivots: dict[str, Vector] = {}
        animated_parts: set[bpy.types.Object] = set()
        for node_name, parts, pivot, parent_name in self.animated_specs:
            pivot_vec = Vector(pivot)
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            bpy.context.view_layer.objects.active = joined
            for mod in list(joined.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            mw = joined.matrix_world.copy()
            for v in joined.data.vertices:
                v.co = (mw @ v.co) - pivot_vec
            joined.matrix_world.identity()
            if parent_name is not None:
                joined.parent = animated_nodes[parent_name]
                joined.location = pivot_vec - animated_pivots[parent_name]
            else:
                joined.location = pivot_vec
            self._assign_cubic_uvs(joined)
            animated_nodes[node_name] = joined
            animated_pivots[node_name] = pivot_vec
            animated_parts.add(joined)

        static_objs = [
            o for o in self.group.objects
            if o.type == "MESH" and o not in self.live and o not in animated_parts
        ]
        structure = join_cockpit_meshes("CockpitStructure", static_objs, self.group)
        bpy.context.view_layer.objects.active = structure
        for mod in list(structure.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bake_contact_ao(structure)
        self._bake_vertex_ao(structure)

        triangles, surfaces = 0, 0
        for obj in self.group.objects:
            if obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
        print(f"Ju 88 A-4 Steilkanzel cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Kanzel Tub, Open Glazed Nose Well, Cantilevered Pedals & Junkers Yoke
# ---------------------------------------------------------------------------


def build_cabin(c: Ju88ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. Aft Spant 8b bulkhead (Y = 1.170) + lower RLM 02/66 cabin walls + solid lower nose-well belly tub!
    y_aft = AFT_BULKHEAD_Y - 0.015
    aft_zs = (FLOOR_Z - 0.02, 1.18, 1.36, 1.52, 1.66, 1.74, 1.79)
    aft_sb = []
    for z in aft_zs:
        xl = max(0.14, hull_outer_x(y_aft, z, hull_bvh) - 0.016)
        zl = min(z, hull_top_z(xl, y_aft, hull_bvh) - 0.014)
        aft_sb.append((min(xl, hull_outer_x(y_aft, zl, hull_bvh) - 0.016), zl))
    aft_cap_x = max(0.14, aft_sb[-1][0] - 0.06)
    aft_sb.append((aft_cap_x, min(aft_sb[-1][1] + 0.04, hull_top_z(aft_cap_x, y_aft, hull_bvh) - 0.014)))
    aft_sb.append((0.0, min(1.825, hull_top_z(0.0, y_aft, hull_bvh) - 0.014)))
    c.plate("Aft Spant 8b bulkhead", [(-x, z) for x, z in reversed(aft_sb[:-1])] + aft_sb, y_aft, .018, "paint", .004)
    c.box("Bordnetz junction box", (-0.34, y_aft + .014, 1.56), (.14, .032, .18), "black", .004)

    # Lower cabin floor & Wellblech sidewalls (Y = 1.17..2.40) -> steps down into lined solid nose well (Y = 2.40..3.22)
    # leaving the glazed beetle-eye nose dome (Y >= 3.22) 100% open and unobstructed!
    fl_ys = [1.17 + 1.23 * i / 10 for i in range(11)]
    fl_rings = []
    for fy in fl_ys:
        w = min(0.57, hull_outer_x(fy, FLOOR_Z, hull_bvh) - 0.028)
        fl_rings.append([(-w + 2.0 * w * ix / 10, fy, FLOOR_Z) for ix in range(11)])
    c.skin("Pilot floor deck", fl_rings, "paint", thickness=0.012, smooth=False)
    for xr in (-0.36, -0.22, -0.06, 0.22, 0.40):
        c.box("Floor longitudinal beam", (xr, 1.80, FLOOR_Z + .005), (.020, 1.18, .016), "frame", 0.0)
    # Authentic solid metal lower nose-well belly & cheek liner (Y = 2.38..3.228, hugging ExteriorSkin + NoseCabinBelly)
    # Seals below pilot floor step without obstructing a single triangle of ExteriorGlass (which starts at Y >= 3.220)!
    air_bvh = ext["air_bvh"]
    nw_ys = [2.37, 2.50, 2.64, 2.78, 2.92, 3.06, 3.16, 3.228]
    nw_rings = []
    for ny in nw_ys:
        t_ny = max(0.0, min(1.0, (ny - 2.37) / (3.228 - 2.37)))
        # Side upper sill tapers from ~1.43 at Y=2.40 (CanopySill) down to ~1.14 at Y=3.22 (ns_l/r glazing sill)
        ang_top = 24.0 * (1.0 - t_ny) + 4.0 * t_ny
        o_nw = Vector((0.0, ny, 1.15))
        ring_nw = []
        n_ang = 25
        for ia in range(n_ang):
            u = ia / (n_ang - 1)
            ang_deg = (-180.0 - ang_top) + u * (180.0 + 2.0 * ang_top)
            rad = math.radians(ang_deg)
            d_nw = Vector((math.cos(rad), 0.0, math.sin(rad))).normalized()
            hit_nw, _, _, _ = air_bvh.ray_cast(o_nw, d_nw, 1.20)
            if hit_nw is None:
                hit_nw, _, _, _ = hull_bvh.ray_cast(o_nw, d_nw, 1.20)
            if hit_nw is not None:
                p_nw = o_nw + d_nw * max(0.08, (hit_nw - o_nw).length - 0.024)
            else:
                p_nw = o_nw + d_nw * 0.45
            ring_nw.append(_clamp_inside_hull(p_nw.x, ny, p_nw.z, hull_bvh, margin=0.024))
        nw_rings.append(ring_nw)
    c.skin("Nose well lower belly tub", nw_rings, "paint", thickness=0.008, smooth=True)
    # Aft vertical step riser sealing beneath front edge of Pilot floor deck (Y = 2.385, belly -> FLOOR_Z)
    step_pts = [(p[0], p[2]) for p in nw_rings[0] if p[2] <= FLOOR_Z + 0.015]
    if len(step_pts) >= 3:
        c.plate("Pilot floor step riser", step_pts, 2.382, .014, "paint", .002)

    # Tubular floor forward sill beam + glazed-nose pipe truss framing around Bodenfenster
    c.rod("Forward floor edge crossbeam", (-0.54, 2.40, FLOOR_Z), (0.52, 2.40, FLOOR_Z), .015, "frame", 12)
    c.rod("Bodenfenster port rail", (-0.16, 2.40, FLOOR_Z), (-0.12, 3.22, 0.88), .013, "frame", 10)
    c.rod("Bodenfenster stbd rail", (0.28, 2.40, FLOOR_Z), (0.26, 3.22, 0.88), .013, "frame", 10)
    c.rod("Bodenfenster fwd crosspipe", (-0.12, 3.22, 0.88), (0.26, 3.22, 0.88), .012, "frame", 10)

    # Corrugated Wellblech port & starboard side skirts below sill (Y = 1.17..2.75)
    for side in (-1, 1):
        corrugated_sidewall_sheet(
            c, f"Wellblech sidewall {'R' if side > 0 else 'L'}",
            [1.17 + 1.58 * i / 12 for i in range(13)],
            FLOOR_Z - 0.02, lambda yy: 1.455 + 0.12 * max(0.0, (yy - 2.48) / 0.27),
            side, lambda yy, zz, sd=side: min(0.585, hull_outer_x(yy, zz, hull_bvh) - 0.022),
            mat_key="wellblech", n_z=21, amp=0.0040,
        )
        for yf in (1.42, 1.82, 2.22, 2.58):
            zh = 1.41 - 0.05 * max(0.0, (yf - 2.40) / 0.25)
            pts = [_clamp_inside_hull(side * (hull_outer_x(yf, z, hull_bvh) - 0.028), yf, z, hull_bvh, 0.028)
                   for z in (FLOOR_Z + 0.02, 1.18, 1.30, zh)]
            c.tube("Fuselage ring former", pts, .009, "frame", 3)

    # 2. Neue Führersitz armoured pilot seat + starboard folding seat (Abb. 10)
    px, sy_s, sz = PILOT_X, 1.980, FLOOR_Z
    for s in (-1, 1):
        c.box("Pilot seat rail", (px + s * 0.135, sy_s + 0.04, sz + .018), (.030, .44, .030), "steel", .004)
    c.box("Pilot seat pan", (px, sy_s + 0.06, sz + .165), (.38, .34, .044), "paint", .012)
    c.box("Pilot seat cushion", (px, sy_s + 0.07, sz + .198), (.34, .30, .036), "leather", .012, smooth=True)
    c.box("Pilot armoured backrest", (px, sy_s - 0.115, sz + .440), (.35, .034, .480), "paint", .010, (0.14, 0, 0))
    sculpted_headrest(c, "Pilot seat headrest", px, sy_s - 0.142, sz + .700, .175, .052, .095, "leather", "fastener")
    # Starboard low Beobachter jump seat (below bombardier nose sill so view stays open!)
    c.box("Observer jump pan", (0.31, 1.80, sz + .130), (.30, .28, .036), "paint", .010)
    c.box("Observer seat pad", (0.31, 1.81, sz + .156), (.26, .24, .028), "leather", .010, smooth=True)

    # 3. Cantilevered Skeletonized Luftwaffe Truss Pedals suspended over open nose glazing (Y = 2.66)
    c.rod("Pedal overhead torque bar", (-0.42, 2.50, 1.24), (-0.02, 2.50, 1.24), .012, "steel", 10)
    c.rod("Pedal mount hanger L", (-0.42, 2.50, 1.24), (-0.42, 2.40, FLOOR_Z + 0.01), .011, "frame", 10)
    c.rod("Pedal mount hanger R", (-0.02, 2.50, 1.24), (-0.04, 2.40, FLOOR_Z + 0.01), .011, "frame", 10)
    for s, lr in ((-1, "Left"), (1, "Right")):
        rx = PILOT_X + s * 0.105
        p_s = len(c.group.objects)
        c.rod(f"Rudder truss arm {lr}", (rx, 2.50, 1.24), (rx, 2.68, 1.16), .011, "steel", 10)
        c.plate(f"Cast rudder pedal {lr}", [
            (rx - .042, 1.10), (rx + .042, 1.10), (rx + .044, 1.18),
            (rx + .032, 1.26), (rx - .032, 1.26), (rx - .044, 1.18),
        ], 2.675, .012, "alloy", .003)
        for j in range(3):
            c.box(f"Pedal grip rib {lr}", (rx, 2.672, 1.12 + j * .036), (.062, .009, .006), "rubber", .001)
        c.animated_specs.append((f"RudderPedal{lr}", list(c.group.objects)[p_s:], (rx, 2.675, 1.17), None))

    # 4. Rearward-Raked Heavy Cast Asymmetric Junkers ControlColumn (taped horns + thumbwheel!)
    col_pivot = (PILOT_X, 2.390, FLOOR_Z + 0.02)
    c.disk("Control column floor collar", col_pivot, .048, .022, "frame", 18, (0, 0, 1))
    col_s = len(c.group.objects)
    top_p = (PILOT_X, 2.355, 1.405)
    c.rod("Junkers column tube", col_pivot, top_p, .024, "frame", 18)
    c.box("Junkers cast yoke cradle", (PILOT_X, 2.350, 1.430), (.135, .052, .085), "frame", .014, smooth=True)
    c.disk("Yoke center data medallion", (PILOT_X, 2.322, 1.430), .036, .008, "alloy", 22, (0, 1, 0))
    c.disk("Yoke center screw boss", (PILOT_X, 2.316, 1.430), .014, .006, "black", 14, (0, 1, 0))
    # Broad asymmetric tape-wrapped cast curved horns flanking open center (photo 001_.jpg!)
    horn_l = [(PILOT_X - .058, 2.345, 1.425), (PILOT_X - .120, 2.340, 1.445),
              (PILOT_X - .152, 2.338, 1.493), (PILOT_X - .136, 2.342, 1.560), (PILOT_X - .112, 2.345, 1.593)]
    horn_r = [(PILOT_X + .058, 2.345, 1.425), (PILOT_X + .115, 2.340, 1.455),
              (PILOT_X + .140, 2.338, 1.513), (PILOT_X + .126, 2.342, 1.575), (PILOT_X + .108, 2.345, 1.603)]
    for hname, hpts in (("L", horn_l), ("R", horn_r)):
        c.tube(f"Junkers yoke horn {hname}", hpts, .0165, "frame", 4)
        c.tube(f"Junkers grip tape {hname}", hpts[1:4], .0180, "tape", 4)
    c.disk("Yoke horn trigger L", (horn_l[-1][0], horn_l[-1][1] - .006, horn_l[-1][2] + .008), .008, .012, "black", 12, (0, 0, 1))
    c.box("Yoke RH release drum", (horn_r[-1][0], horn_r[-1][1] - .004, horn_r[-1][2] + .012), (.028, .026, .034), "alloy", .006)
    c.disk("Yoke RH bomb button", (horn_r[-1][0] - .008, horn_r[-1][1] - .014, horn_r[-1][2] + .018), .007, .010, "red", 12, (0, 1, 0))
    c.animated_specs.append(("ControlColumn", list(c.group.objects)[col_s:], col_pivot, None))


# ---------------------------------------------------------------------------
# Steilkanzel Glazing, Straight Mullions, Compact Brackets & Beetle-Eye Nose Ribs
# ---------------------------------------------------------------------------


def build_canopy(c: Ju88ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    verts = ext["glass_verts"]
    faces = ext["glass_faces"]
    kp_in = ext["kp_in"]
    kp_ext = ext["kp_ext"]

    armour_f, quarter_f, hood_f = [], [], []
    for f in faces:
        cy = sum(verts[i][1] for i in f) / len(f)
        cx = sum(abs(verts[i][0]) for i in f) / len(f)
        cz = sum(verts[i][2] for i in f) / len(f)
        if 2.50 < cy < 2.88 and cx < 0.44 and cz > 1.56:
            armour_f.append(f)
        elif 2.42 < cy < 2.84 and cx >= 0.44 and cz > 1.44:
            quarter_f.append(f)
        else:
            hood_f.append(f)

    def _emit_pane(name: str, flist: list[tuple[int, ...]]):
        used = sorted({i for f in flist for i in f})
        remap = {old: new for new, old in enumerate(used)}
        pv = [verts[i] for i in used]
        pf = [tuple(remap[i] for i in f) for f in flist]
        obj = c.mesh(name, pv, pf, "glass", smooth=False, split_deg=42.0)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        for face in bm.faces:
            ce = face.calc_center_median()
            out_dir = Vector((ce.x, 0.35 if ce.y > 2.4 else 0.0, max(0.20, ce.z - 0.90)))
            if face.normal.dot(out_dir) < 0.0:
                face.normal_flip()
        bm.to_mesh(obj.data)
        bm.free()
        if not obj.data.uv_layers:
            obj.data.uv_layers.new(name="UVMap")
        c.live.append(obj)
        return obj

    _emit_pane("ArmourPane", armour_f)
    _emit_pane("QuarterPanes", quarter_f)
    _emit_pane("HoodPane", hood_f)

    # Straight U-channel Steilkanzel frames hugging panes <= 19 mm
    bow_prof = [(-0.0095, 0.0), (0.0095, 0.0), (0.0102, 0.004), (0.0090, 0.012), (0.0052, 0.017), (-0.0052, 0.017), (-0.0090, 0.012), (-0.0102, 0.004)]
    light_prof = [(u * 0.84, v * 0.84) for u, v in bow_prof]
    shadows = []

    def _sub(p0, p1, step=0.06):
        a, b = Vector(p0), Vector(p1)
        n = max(2, math.ceil((b - a).length / step))
        return [tuple(a.lerp(b, k / n)) for k in range(n + 1)]

    mullions = [
        ("Inner WindscreenCenterMullion", kp_in["cf"], kp_in["ct"], (0.0, -0.5, -0.86), bow_prof),
        ("Inner KanzelRoofSpineFwd", kp_in["ct"], kp_in["pk_c"], (0.0, 0.0, -1.0), bow_prof),
        ("Inner KanzelRoofSpineAft", kp_in["pk_c"], kp_in["aft_c"], (0.0, 0.0, -1.0), bow_prof),
        ("Inner WindscreenFootL", kp_in["af_l"], kp_in["cf"], (0.0, -0.4, 0.90), light_prof),
        ("Inner WindscreenFootR", kp_in["cf"], kp_in["af_r"], (0.0, -0.4, 0.90), light_prof),
        ("Inner WindscreenArchL", kp_in["at_l"], kp_in["ct"], (0.2, -0.4, -0.88), bow_prof),
        ("Inner WindscreenArchR", kp_in["ct"], kp_in["at_r"], (-0.2, -0.4, -0.88), bow_prof),
        ("Inner WindscreenQuarterArchL", kp_in["qt_l"], kp_in["at_l"], (0.65, -0.25, -0.70), bow_prof),
        ("Inner WindscreenQuarterArchR", kp_in["at_r"], kp_in["qt_r"], (-0.65, -0.25, -0.70), bow_prof),
        ("Inner WindscreenQuarterSillL", kp_in["qf_l"], kp_in["af_l"], (0.85, 0.0, 0.50), light_prof),
        ("Inner WindscreenQuarterSillR", kp_in["af_r"], kp_in["qf_r"], (-0.85, 0.0, 0.50), light_prof),
        ("Inner WindscreenCornerL", kp_in["af_l"], kp_in["at_l"], (0.78, -0.25, -0.55), bow_prof),
        ("Inner WindscreenCornerR", kp_in["af_r"], kp_in["at_r"], (-0.78, -0.25, -0.55), bow_prof),
        ("Inner WindscreenQuarterPostL", kp_in["qf_l"], kp_in["qt_l"], (0.85, 0.0, -0.50), light_prof),
        ("Inner WindscreenQuarterPostR", kp_in["qf_r"], kp_in["qt_r"], (-0.85, 0.0, -0.50), light_prof),
        ("Inner KanzelMidPostL", kp_in["mf_l"], kp_in["mt_l"], (0.94, 0.0, -0.34), bow_prof),
        ("Inner KanzelMidPostR", kp_in["mf_r"], kp_in["mt_r"], (-0.94, 0.0, -0.34), bow_prof),
        ("Inner KanzelMidArchL", kp_in["mt_l"], kp_in["pk_c"], (0.45, 0.0, -0.89), light_prof),
        ("Inner KanzelMidArchR", kp_in["pk_c"], kp_in["mt_r"], (-0.45, 0.0, -0.89), light_prof),
        ("Inner KanzelAftPostL", kp_in["rf_l"], kp_in["rt_l"], (0.94, 0.0, -0.34), bow_prof),
        ("Inner KanzelAftPostR", kp_in["rf_r"], kp_in["rt_r"], (-0.94, 0.0, -0.34), bow_prof),
        ("Inner KanzelAftArchL", kp_in["rt_l"], kp_in["aft_c"], (0.45, 0.0, -0.89), bow_prof),
        ("Inner KanzelAftArchR", kp_in["aft_c"], kp_in["rt_r"], (-0.45, 0.0, -0.89), bow_prof),
        ("Inner KanzelSideRoofFwdL", kp_in["mt_l"], kp_in["qt_l"], (0.72, 0.0, -0.69), bow_prof),
        ("Inner KanzelSideRoofFwdR", kp_in["qt_r"], kp_in["mt_r"], (-0.72, 0.0, -0.69), bow_prof),
        ("Inner KanzelSideRoofAftL", kp_in["rt_l"], kp_in["mt_l"], (0.72, 0.0, -0.69), bow_prof),
        ("Inner KanzelSideRoofAftR", kp_in["mt_r"], kp_in["rt_r"], (-0.72, 0.0, -0.69), bow_prof),
        ("Inner KanzelSideSillFwdL", kp_in["mf_l"], kp_in["qf_l"], (0.88, 0.0, 0.45), light_prof),
        ("Inner KanzelSideSillFwdR", kp_in["qf_r"], kp_in["mf_r"], (-0.88, 0.0, 0.45), light_prof),
        ("Inner KanzelSideSillAftL", kp_in["rf_l"], kp_in["mf_l"], (0.88, 0.0, 0.45), light_prof),
        ("Inner KanzelSideSillAftR", kp_in["mf_r"], kp_in["rf_r"], (-0.88, 0.0, 0.45), light_prof),
    ]
    for mname, pa, pb, in_d, prof in mullions:
        pts = _sub(pa, pb, 0.028)
        in_v = Vector(in_d).normalized()
        c.swept_section(mname, pts, prof, lambda _p, iv=in_v: iv, "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5))
        shadows.append(c.tube(f"Canopy shadow {mname}", pts, .0055, "frame", 2))

    # Note: on the real Ju 88 A-4 (Teil 1 p.103 & NMUSAF photos 005_/009_), the hinged
    # Klappenfenster is the forward angled quarter pane itself (between WindscreenCornerL and
    # WindscreenQuarterPostL) and windscreen corners are bare mitered channels without gussets.

    # Beetle-eye glazed nose framing ribs inside NoseGlazing (visible below & ahead of Gerätebrett!)
    nose_in_bars = [
        (kp_in["qf_l"], kp_in["ns_l"]), (kp_in["qf_r"], kp_in["ns_r"]),
        (kp_in["cf"], kp_in["ns_c"]),
        (kp_in["ns_l"], (kp_in["ns_l"][0] * 0.72, 3.60, 1.04)),
        (kp_in["ns_r"], (kp_in["ns_r"][0] * 0.72, 3.60, 1.04)),
        (kp_in["ns_c"], (0.0, 3.62, 1.30)),
        ((kp_in["ns_l"][0] * 0.72, 3.60, 1.04), (0.0, 3.92, 0.84)),
        ((kp_in["ns_r"][0] * 0.72, 3.60, 1.04), (0.0, 3.92, 0.84)),
        ((0.0, 3.62, 1.30), (0.0, 3.92, 0.84)),
    ]
    for idx_b, (ba, bb) in enumerate(nose_in_bars):
        pa_c = _clamp_inside_hull(*ba, hull_bvh, margin=0.022)
        pb_c = _clamp_inside_hull(*bb, hull_bvh, margin=0.022)
        c.rod(f"Nose dome frame rib {idx_b}", pa_c, pb_c, .009, "frame", 8)
    for y_ring_n, sc_r, top_rib in ((3.22, 0.96, kp_in["ns_c"]), (3.58, 0.88, (0.0, 3.62, 1.30))):
        r_pts = []
        for ang_r in [math.tau * j / 12 for j in range(13)]:
            rx = (0.52 if y_ring_n < 3.4 else 0.42) * sc_r * math.cos(ang_r)
            rz = (0.94 if y_ring_n < 3.4 else 0.88) + 0.42 * sc_r * math.sin(ang_r)
            r_pts.append(_clamp_inside_hull(rx, y_ring_n, rz, hull_bvh, margin=0.024))
        c.tube(f"Nose dome ring {y_ring_n:.2f}", r_pts, .008, "frame", 3)
        c.rod(f"Nose dome ring tie {y_ring_n:.2f}", r_pts[3], _clamp_inside_hull(*top_rib, hull_bvh, margin=0.022), .008, "frame", 8)

    # Flush canopy sill skirts along port & starboard side sills (Y = 1.17..2.75)
    for side in (-1, 1):
        s_out, s_in = [], []
        for sy, pt_e in ((1.17, kp_ext["rf_r"]), (1.60, ((kp_ext["rf_r"][0] + kp_ext["mf_r"][0]) * 0.5, 1.60, 1.452)),
                         (2.02, kp_ext["mf_r"]), (2.48, kp_ext["qf_r"]), (2.75, kp_ext["af_r"])):
            ox = min(abs(pt_e[0]) - 0.012, hull_outer_x(sy, pt_e[2] - 0.01, hull_bvh) - 0.016)
            px_o = side * max(0.32, ox)
            px_i = side * max(0.26, abs(px_o) - 0.050)
            zz = min(pt_e[2] - 0.001, hull_top_z(px_o, sy, hull_bvh) - 0.014)
            s_out.append((px_o, sy, zz))
            s_in.append((px_i, sy, zz - 0.016))
        c.skin(f"Canopy sill skirt {'R' if side > 0 else 'L'}", [s_out, s_in] if side > 0 else [s_in, s_out],
               "frame", thickness=0.004, smooth=False)

    # Compact upper-starboard Rückblickspiegel (mirror) & tiny Abkipp-Schauzeichen strip (NO overhead bar!)
    hz_mir = hull_top_z(0.145, 2.435, hull_bvh) - 0.024
    mz_top = min(1.885, hz_mir)
    c.box("Mirror arm bracket", (0.145, 2.435, mz_top - 0.014), (.014, .016, .028), "frame", .002)
    c.box("Mirror housing", (0.145, 2.425, mz_top - 0.036), (.082, .014, .034), "frame", .003, rotation=(math.radians(14), 0, math.radians(-16)))
    c.box("Mirror glass face", (0.144, 2.417, mz_top - 0.037), (.072, .004, .026), "mirror", .001, rotation=(math.radians(14), 0, math.radians(-16)))
    hz_abk = hull_top_z(0.0, 2.400, hull_bvh) - 0.026
    c.box("Abkipp indicator strip", (0.000, 2.400, hz_abk - 0.008), (.072, .014, .016), "black", .002)
    for ax in (-0.020, 0.000, 0.020):
        c.disk("Abkipp lamp", (ax, 2.392, hz_abk - 0.008), .0035, .004, "amber", 10)

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Suspended Arched Gull-Wing Hauptgerätetafel, Patinkompass, Stuvi 5B & Starboard Ledge
# ---------------------------------------------------------------------------


def build_panel(c: Ju88ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    dz = PANEL_DZ

    # 1. Glare coaming tucked cleanly from upper panel brow (Y=2.63, Z=1.885+dz) forward toward nose windscreen foot
    gl_rings = []
    for it in range(4):
        t = it / 3.0
        row = []
        for j in range(13):
            u = -1.0 + 2.0 * j / 12.0
            cy = (PANEL_Y + 0.004) + (2.825 - 0.24 * abs(u) - (PANEL_Y + 0.004)) * t
            ox_g = min(0.455, hull_outer_x(cy, 1.72 + dz, hull_bvh) - 0.032)
            x = u * ox_g
            z_b = 1.885 + dz - 0.165 * (u ** 2)
            z_f = 1.715 + dz - 0.065 * (u ** 2)
            z_p = min(z_b * (1.0 - t) + z_f * t, hull_top_z(x, cy, hull_bvh) - 0.022)
            row.append(_clamp_inside_hull(x, cy, z_p, hull_bvh, margin=0.026))
        gl_rings.append(row)
    c.skin("Hauptgeraetetafel glare brow", gl_rings, "frame", thickness=0.004, smooth=True)

    # 2. Suspended Gull-Wing Hauptgerätetafel (open center arch -> exposes glazed nose below!)
    gw_raw = [
        (gx, gz + dz) for gx, gz in (
            (-0.460, 1.380), (-0.445, 1.310), (-0.315, 1.310), (-0.275, 1.460),
            (-0.220, 1.620), (-0.015, 1.620), (0.015, 1.620), (0.160, 1.615),
            (0.220, 1.500), (0.435, 1.500), (0.450, 1.565), (0.445, 1.655), (0.415, 1.725),
            (0.265, 1.840), (0.000, 1.880), (-0.265, 1.840), (-0.425, 1.730), (-0.455, 1.625),
        )
    ]
    gw_outline = []
    for gx, gz in gw_raw:
        if abs(gx) > 0.02:
            ox_g = min(abs(gx), hull_outer_x(PANEL_Y + 0.018, gz, hull_bvh) - 0.028)
            gx = math.copysign(ox_g, gx)
        gw_outline.append((gx, gz))
    c.plate("Hauptgeraetetafel backing", gw_outline, PANEL_Y, .016, "paint", .004)
    pface = c.mesh("Hauptgeraetetafel face", [(x, PANEL_Y - .002, z) for x, z in gw_outline],
                   [tuple(range(len(gw_outline)))], "subpanel")
    if pface.data.polygons[0].normal.y > 0:
        pface.data.flip_normals()
    # Authentic shock-mounted Blindflugtafel sub-plate facing pilot eye <= 25 deg
    blind_raw = [
        (bx, bz + dz) for bx, bz in (
            (-0.440, 1.600), (-0.440, 1.710), (-0.255, 1.825), (0.000, 1.860),
            (0.160, 1.815), (0.160, 1.640), (-0.220, 1.640), (-0.265, 1.600),
        )
    ]
    blind_outline = []
    for bx, bz in blind_raw:
        if abs(bx) > 0.02:
            ox_b = min(abs(bx), hull_outer_x(BLIND_Y + 0.022, bz, hull_bvh) - 0.032)
            bx = math.copysign(ox_b, bx)
        blind_outline.append((bx, bz))
    c.plate("Blindflugtafel backing", blind_outline, BLIND_Y + 0.008, .012, "frame", .003)
    bface = c.mesh("Blindflugtafel face", [(x, BLIND_Y + .001, z) for x, z in blind_outline],
                   [tuple(range(len(blind_outline)))], "blind")
    if bface.data.polygons[0].normal.y > 0:
        bface.data.flip_normals()
    for sx_b, sz_b in ((-0.41, 1.64 + dz), (-0.26, 1.80 + dz), (0.13, 1.80 + dz), (0.13, 1.66 + dz)):
        c.disk("Blindflugtafel shock grommet", (sx_b, BLIND_Y + .005, sz_b), .007, .010, "rubber", 12)
    # Lateral suspension shock-mounts tying top shoulders into side sills (no floor stanchions!)
    for side in (-1, 1):
        p_in = (side * 0.440, PANEL_Y, 1.600 + dz)
        p_out = _clamp_inside_hull(side * 0.560, 2.52, 1.455 + dz * 0.4, hull_bvh, margin=0.026)
        c.rod("Panel shoulder shock mount", p_in, p_out, .011, "steel", 10)
    c.placard_front("Warning", -0.02, PANEL_Y - .004, 1.860 + dz, 0.140, 0.140 / 5.69)

    # 3. Authentic Ju 88 Dial Distribution (Photo 001_.jpg + panel_analysis.jpg)
    # Top Center Arch: Wendehorizont (#1), square Kurssteuerung (#3), Führer-Tochterkompass (#5)
    build_recessed_bezel(c, "Horizon", -0.145, BLIND_Y, 1.745 + dz, 0.041, "horizon", "Horizon", "frame")
    c.box("Kurssteuerung square bezel", (-0.015, BLIND_Y + .002, 1.745 + dz), (.088, .012, .088), "black", .004)
    build_recessed_bezel(c, "Kurssteuerung", -0.015, BLIND_Y - .003, 1.745 + dz, 0.036, None, "Kurssteuerung", "frame")
    build_recessed_bezel(c, "Direction", 0.115, BLIND_Y, 1.745 + dz, 0.040, "card", "Direction", "frame")

    # Port Wing Cascade beside/above Yoke (#14 Wendezeiger, #21 Variometer, #19 Fahrt, #16 Höhe, El-Höhe, Borduhr)
    for name, ix, iz, ir, action, tile_k in (
        ("TurnSlip", -0.250, 1.715 + dz, 0.033, None, "TurnSlip"),
        ("Climb", -0.332, 1.715 + dz, 0.032, "needle", "Climb"),
        ("Clock", -0.250, 1.785 + dz, 0.024, None, "Clock"),
        ("Airspeed", -0.405, 1.625 + dz, 0.031, "needle", "Airspeed"),
        ("Altitude", -0.328, 1.625 + dz, 0.032, None, "Altitude"),
        ("ElAlt", -0.402, 1.515 + dz, 0.030, None, "ElAlt"),
        ("ElAlt2", -0.328, 1.515 + dz, 0.030, None, "ElAlt"),
    ):
        build_recessed_bezel(c, name, ix, BLIND_Y, iz, ir, action, tile_k, "frame")
    c.face("Altimeter thousands inset", (-0.328, BLIND_Y - .009, 1.611 + dz), 0.0105, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.328, BLIND_Y - .0125, 1.611 + dz), 0.0095, .0008)
    c.needle("NeedleAltitude", (-0.328, BLIND_Y - .0145, 1.625 + dz), 0.028, .0015)
    c.live.append(c.disk("SlipBall", (-0.250, BLIND_Y - .017, 1.701 + dz), .0036, .005, "ink", 16))
    # Undercarriage indicator box flush on port wing lower skirt
    c.box("Gear lamp bezel", (-0.395, PANEL_Y - .009, 1.395 + dz), (.084, .016, .040), "black", .003)
    c.placard_front("Gear", -0.395, PANEL_Y - .018, 1.405 + dz, 0.068, 0.068 / 4.09)
    for gx, gname, gmat in ((-0.416, "GearDownLeft", "green"), (-0.395, "GearUp", "red"), (-0.374, "GearDownRight", "green")):
        c.live.append(c.disk(gname, (gx, PANEL_Y - .020, 1.386 + dz), .0052, .006, gmat, 14))

    # Suspended Spherical Patinkompass hanging beneath right-center panel arch (no "bow"/"bowl" substring!)
    comp_ctr = (0.085, PANEL_Y - .020, 1.535 + dz)
    c.rod("Patin compass hanger", (0.085, PANEL_Y - .010, 1.620 + dz), comp_ctr, .011, "frame", 12)
    c.knob_sculpted("Patin compass housing", *comp_ctr, .062, .052, .062, "black")
    c.oriented_dial("Patinkompass", (0.085, PANEL_Y - .066, 1.535 + dz), PILOT_EYE, 0.048, "Compass")

    # Starboard Main Wing: Bold Staggered Twin Rpm & Boost (Fl.22266 / Fl.22371) + Coolant/OilTemp starboard-inboard
    for name, ix, iz, ir in (
        ("RpmLeft", 0.246, 1.710 + dz, 0.034),
        ("RpmRight", 0.318, 1.652 + dz, 0.033),
        ("BoostLeft", 0.382, 1.688 + dz, 0.026),
        ("BoostRight", 0.395, 1.608 + dz, 0.028),
        ("CoolantLeft", 0.265, 1.575 + dz, 0.029),
        ("CoolantRight", 0.340, 1.575 + dz, 0.029),
        ("OilTempLeft", 0.395, 1.535 + dz, 0.025),
        ("OilTempRight", 0.285, 1.508 + dz, 0.026),
    ):
        build_recessed_bezel(c, name, ix, PANEL_Y - .002, iz, ir, "needle", name,
                             "frame", code_mat=GLAZED_LUFTWAFFE_BEZEL_CODE.get(name))

    # 4. Starboard Upper Sidewall Angled 6-Dial Ledge (`rechte Rumpfseitenwand`, photo 001_.jpg/009_.jpg)
    for idx_s, (sname, sy, tile_k, code_k) in enumerate((
        ("Fuel", 2.450, "Fuel", "yellow"),
        ("OilPressL", 2.345, "OilPress", "oxide"),
        ("OilPressR", 2.240, "OilPress", "oxide"),
        ("FuelPressL", 2.135, "FuelPress", "red"),
        ("FuelPressR", 2.030, "FuelPress", "red"),
        ("Oxygen", 1.925, "Oxygen", "blue"),
    )):
        c.oriented_dial(sname, (0.490, sy, 1.445), PILOT_EYE, 0.028, tile_k, code_mat=code_k)
    c.box("Starboard engine gauge housing", (0.510, 2.185, 1.425), (.088, .640, .052), "frame", .006)
    c.oriented_dial("OxygenFlow", (0.460, 2.535, 1.445), PILOT_EYE, 0.022, "OxygenFlow", code_mat="blue")

    # 5. Coaming-Mounted Stuvi 5B Dive-Bomb Sight (exact ReflectorPane on PILOT_EYE = -0.220, 1.815!)
    sx, sy, sz = PILOT_X, 2.425, PILOT_EYE[2]
    c.rod("Stuvi dash stay arm", (-0.285, PANEL_Y - .030, 1.815 + dz), (sx, sy + 0.01, sz - 0.058), .0070, "frame", 10)
    sculpted_reflector_sight(c, "Stuvi 5B", sx, sy, sz, PANEL_Y - .072, 1.795 + dz, "Sight", "zinc", "leather", body_drop=0.052)


# ---------------------------------------------------------------------------
# Port E35/Magneto/Trim Console, Lotfe 7C in Glazed Nose & Aft Spant 8b FuG 10
# ---------------------------------------------------------------------------


def build_consoles(c: Ju88ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. Port Console: E 35 Breaker Box, M1/M2 Magneto Block, Knurled Levers & Clear-Perspex Trim Wheels
    ox_l = min(hull_outer_x(yy, zz, hull_bvh) for yy in (1.75, 2.05, 2.35) for zz in (1.28, 1.38)) - 0.036
    px_c = -ox_l + 0.062
    c.box("Port throttle console body", (px_c, 2.060, 1.310), (.115, .740, .110), "frame", .008)
    gated_quadrant_deck(
        c, "Port power quadrant", px_c, 2.120, 1.375, .092, .260,
        [("Throttle L", px_c - .022, .18), ("Throttle R", px_c + .004, .18), ("Prop", px_c + .028, .16)],
        mat_housing="frame", mat_plate="steel", fastener_mat="zinc", height=0.030,
    )
    thr_s = len(c.group.objects)
    for tx, sfx in ((px_c - .022, "L"), (px_c + .004, "R")):
        c.rod(f"Throttle arm {sfx}", (tx, 2.120, 1.390), (tx, 2.165, 1.480), .0048, "steel", 10)
        c.disk(f"Throttle knurled disc {sfx}", (tx, 2.170, 1.486), .015, .012, "black", 18, (1, 0, 0))
    c.animated_specs.append(("ThrottleLever", list(c.group.objects)[thr_s:], (px_c - .010, 2.120, 1.390), None))

    prp_s = len(c.group.objects)
    c.rod("Propeller pitch lever", (px_c + .028, 2.100, 1.390), (px_c + .028, 2.135, 1.468), .0042, "steel", 10)
    c.disk("Propeller pitch knob", (px_c + .028, 2.138, 1.472), .012, .010, "blue", 16, (1, 0, 0))
    c.animated_specs.append(("PropLever", list(c.group.objects)[prp_s:], (px_c + .028, 2.100, 1.390), None))

    c.placard_console("Power", px_c, 1.945, 1.370, .148, .148 / 3.69, side=-1)
    # Angled M1/M2 magneto switch block forward of throttles (photo 024_.jpg)
    c.box("M1/M2 magneto block", (px_c - .008, 2.380, 1.365), (.085, .130, .062), "black", .006, rotation=(0, math.radians(18), 0))
    c.placard_console("Magneto", px_c - .008, 2.380, 1.400, .118, .118 / 5.09, side=-1)
    for dy in (-0.025, 0.025):
        c.rod("Magneto toggle", (px_c - .005, 2.380 + dy, 1.402), (px_c + .005, 2.380 + dy, 1.418), .0024, "alloy", 8)

    # Raised E 35 Bordnetz circuit breaker box along upper port sill + Gear/Flap levers
    c.box("E35 Bordnetz breaker box", (px_c - .028, 2.180, 1.470), (.052, .220, .076), "black", .005)
    c.placard_side("Electrical", px_c - .001, 2.180, 1.490, .185, .185 / 3.55, normal_x=1.0)
    for k in range(6):
        c.disk("Breaker button", (px_c + .001, 2.100 + k * .032, 1.454), .0042, .006, "black", 10, (1, 0, 0))

    gr_s = len(c.group.objects)
    c.rod("Gear lever arm", (px_c + .026, 2.265, 1.360), (px_c + .040, 2.285, 1.440), .0044, "steel", 10)
    c.disk("Gear lever knob", (px_c + .042, 2.288, 1.446), .012, .010, "black", 14, (1, 0, 0))
    c.animated_specs.append(("GearLever", list(c.group.objects)[gr_s:], (px_c + .026, 2.265, 1.360), None))

    fl_s = len(c.group.objects)
    c.rod("Flap lever arm", (px_c + .026, 1.880, 1.360), (px_c + .040, 1.860, 1.430), .0044, "steel", 10)
    c.disk("Flap lever knob", (px_c + .042, 1.856, 1.434), .011, .010, "yellow", 14, (1, 0, 0))
    c.animated_specs.append(("FlapLever", list(c.group.objects)[fl_s:], (px_c + .026, 1.880, 1.360), None))

    # Port Trim Unit: clear-Perspex vertical ElevatorTrimWheel + RudderTrimWheel + live trim dials
    tr_y = 1.770
    c.box("Port trim drum housing", (px_c - .022, tr_y, 1.445), (.046, .145, .086), "frame", .005)
    el_s = len(c.group.objects)
    knurled_handwheel(c, "Elevator trim wheel", (px_c + .016, tr_y + .032, 1.455), (1, 0, 0),
                      radius=.052, rim_r=.0065, mat_key="perspex", teeth=32, spokes=4, spoke_mat="alloy", hub_r=.012, hub_len=.012)
    c.animated_specs.append(("ElevatorTrimWheel", list(c.group.objects)[el_s:], (px_c + .016, tr_y + .032, 1.455), None))
    rd_s = len(c.group.objects)
    c.rod("Rudder trim shaft", (px_c - .002, tr_y - .042, 1.450), (px_c + .012, tr_y - .042, 1.450), .005, "steel", 10)
    knurled_handwheel(c, "Rudder trim knob", (px_c + .012, tr_y - .042, 1.450), (1, 0, 0),
                      radius=.024, rim_r=.0050, mat_key="black", teeth=20, spokes=0, hub_r=.014, hub_len=.010)
    c.animated_specs.append(("RudderTrimWheel", list(c.group.objects)[rd_s:], (px_c + .012, tr_y - .042, 1.450), None))
    # Live PitchTrim / RollTrim / YawTrim faces angled straight at PILOT_EYE on forward port console step!
    c.box("Trim indicator box", (px_c + .005, 1.800, 1.375), (.078, .088, .036), "black", .004)
    for tname, tdx in (("PitchTrim", -.024), ("RollTrim", .000), ("YawTrim", +.024)):
        rot_t = c.oriented_dial(tname, (px_c + .005 + tdx, 1.765, 1.396), PILOT_EYE, 0.011, tname)
        ndl = c.needle(f"Needle{tname}", (0, 0, 0), 0.0095, .0007)
        ndl.matrix_world = rot_t @ Matrix.Translation((0.0, -0.010, 0.0))

    # 2. Lotfe 7C Bombsight mounted forward inside the glazed beetle-eye nose over Bodenfenster!
    lx, ly, lz = 0.120, 3.220, 1.060
    c.rod("Lotfe truss mount L", (-0.12, 3.22, 0.88), (lx - 0.05, ly, lz - 0.06), .010, "frame", 10)
    c.rod("Lotfe truss mount R", (0.26, 3.22, 0.88), (lx + 0.05, ly, lz - 0.06), .010, "frame", 10)
    c.box("Lotfe 7C head body", (lx, ly, lz), (.135, .155, .185), "black", .008)
    c.disk("Lotfe optical barrel", (lx, ly, lz - .105), .036, .060, "steel", 18, (0, 0, 1))
    c.oriented_dial("LotfeDial", (lx, ly - .080, lz + .020), PILOT_EYE, 0.026, "LotfeDial")
    c.placard_front("Lotfe", lx, ly - .080, lz - .042, 0.095, 0.095 / 4.08)

    # 3. Aft Spant 8b Bulkhead FuG 10 (EK / SK / SL) Radio Stack & Starboard Höhenatemgerät (O2)
    ox_r = hull_outer_x(1.26, 1.48, hull_bvh) - 0.040
    rx_c = min(0.300, ox_r - 0.120)
    c.box("FuG 10 EK/SK/SL rack", (rx_c, AFT_BULKHEAD_Y + .060, 1.490), (.240, .110, .320), "black", .006)
    c.placard_front("Radio", rx_c, AFT_BULKHEAD_Y + .118, 1.615, 0.165, 0.165 / 5.12, forward_y=True)
    # Forward-facing RadioDial aiming into cabin toward (-0.220, 2.080, 1.815)
    c.oriented_dial("RadioDial", (rx_c - .045, AFT_BULKHEAD_Y + .120, 1.505), PILOT_EYE, 0.036, "RadioDial")
    for kz in (1.38, 1.46, 1.54):
        c.disk("FuG 10 tuning knob", (rx_c + .065, AFT_BULKHEAD_Y + .120, kz), .011, .010, "frame", 12)
    # Höhenatemgerät O2 regulator & hose on aft starboard sidewall
    ox_o2 = hull_outer_x(1.56, 1.38, hull_bvh) - 0.042
    c.box("Hoehenatemgeraet box", (ox_o2 - .022, 1.560, 1.380), (.042, .120, .084), "oxygen_blue", .005)
    c.placard_side("OxygenValve", ox_o2 - .045, 1.560, 1.398, .100, .100 / 3.2, normal_x=-1.0)
    ox_bza = min(hull_outer_x(yy, zz, hull_bvh) for yy in (2.29, 2.38, 2.47) for zz in (1.23, 1.28, 1.33)) - 0.032
    c.box("Starboard BZA dive box", (ox_bza - .024, 2.380, 1.280), (.044, .160, .084), "frame", .005)
    c.placard_side("DiveBrake", ox_bza - .048, 2.380, 1.298, .135, .135 / 5.05, normal_x=-1.0)


# ---------------------------------------------------------------------------
# Shadow Proxies & Entry Point
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Ju88ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    rings = []
    for yf in (1.22, 1.60, 2.00, 2.38):
        ox_hi = min(0.55, hull_outer_x(yf, 1.40, hull_bvh) - 0.030)
        ox_lo = min(0.54, hull_outer_x(yf, FLOOR_Z + 0.04, hull_bvh) - 0.030)
        rings.append([(ox_hi, yf, 1.40), (ox_lo, yf, FLOOR_Z + 0.04), (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 1.40)])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [(x, z + PANEL_DZ) for x, z in ((-0.48, 1.34), (-0.28, 1.34), (-0.22, 1.62), (0.16, 1.62), (0.24, 1.50), (0.48, 1.50), (0.46, 1.73), (0.0, 1.88), (-0.46, 1.73))], PANEL_Y + 0.010, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [(-0.48, 1.40), (-0.52, FLOOR_Z), (0.52, FLOOR_Z), (0.48, 1.40), (0.34, 1.70), (-0.34, 1.70)], AFT_BULKHEAD_Y + 0.010, .010, "frame", 0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="ju88_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "ju88_cockpit_atlas.png")
        subprocess.run(["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path], check=True)
        surface_maps = {
            key: (str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png"))
            for key in ("crinkle", "metal", "rlm02", "leather", "rubber")
        }
        c = Ju88ShowcaseCockpit(atlas_path, surface_maps)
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
        generate_ju88_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/ju88-a4/model/ju88-a4_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/ju88-a4/model/ju88-a4_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
