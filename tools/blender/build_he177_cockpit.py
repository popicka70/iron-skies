#!/usr/bin/env python3
"""Build Heinkel He 177 A-5 Greif hero 3D cockpit (`he177_cockpit.glb`, Spec 0183).

Authentic Luftwaffe heavy-bomber stepless glazed-nose flight deck conforming directly
to `he177_lod0.glb` exterior BVHs (`FuselageFront`, `FuselageCenter`, `Canopy`):
- Stepless multi-faceted glazed nose (`ArmourPane` port-forward windscreen + `HoodPane`
  nose dome & overhead skylight) inset cleanly inside the exterior `Canopy` BVH with
  RLM 66 structural nose hoops & radiating ribs.
- Elevated port pilot station aligned to hero eye datum `(-0.280, 6.840, 0.260)` Blender
  (`[-0.280, 0.260, -6.840]` Godot, ~350 mm headroom, zero opaque hull occlusion).
- Cantilevered port `Führergerätetafel` carrying 1:1 `FighterCockpit.cs` `Fit.Ju88`
  dials: `Airspeed` (`100-750 km/h`), `Altitude` (`0.1-1.0 km` + thousands inset),
  `Horizon` + `SlipBall`, `Direction` (`DirectionCard`), `Climb` (`+-15 m/s`),
  `Fernkurs`, `ElHeight`, `Zielflug`, `Kurszeiger`, `KursLamps`, and `Fahrwerk` lamps.
- Slanted starboard `Motorengerätetafel` for the twin coupled 24-cyl DB 610 engines:
  `RpmLeft/Right` (`500-3500`), `BoostLeft/Right` (`0.6-1.8 ata`), `CoolantLeft/Right`
  (`50-130 C`), `OilTempLeft/Right` (`50-130 C`), `Fuel`, and `Oat`.
- Throw-over Heinkel `Schwenksäule` U-yoke with hub-mounted `Bo-Uk 1` clock, animated
  cast rudder pedals, port DB 610 power quadrant + trim console (`PitchTrim/RollTrim/YawTrim`,
  `ElevatorTrimWheel`, `RudderTrimWheel`), starboard observer seat, open glazed nose well
  with `Lotfe 7H` bombsight, and aft `FuG 10` radio bulkhead.

100% original procedural geometry & PBR maps (Protected ADR-0015, `LICENSE-ASSETS.md`).
"""

from __future__ import annotations

import argparse
import math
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
if not _GEN_MAPS_MODE:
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
    from build_bf109_cockpit import knurled_handwheel, padded_roll  # noqa: E402
    from build_he111_cockpit import generate_surface_maps as _he111_gen_surface_maps  # noqa: E402
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from cockpit_card_audit import (  # noqa: E402
        CardRegistry,
        audit_cards,
        create_card,
        pilot_eye_blender,
        placard_uv_corners,
        set_card_uvs,
        unregistered_atlas_objects,
    )
    from cockpit_primitives import (  # noqa: E402
        build_recessed_bezel,
        corrugated_sidewall_sheet,
        gated_quadrant_deck,
        overhead_latch_assembly,
        sculpted_headrest,
        sculpted_overhead_console,
    )


# ---------------------------------------------------------------------------
# Authoritative Heinkel He 177 A-5 Greif Coordinates (Blender +Y nose, +Z up)
# ---------------------------------------------------------------------------

PILOT_X = -0.280
PILOT_EYE = (-0.280, 6.980, 0.220)
OBSERVER_X = 0.290
FLOOR_Z = -0.840
PANEL_Y = 7.260
BLIND_Y = 7.245
AFT_BULKHEAD_Y = 5.550
NOSE_COLLAR_Y = 6.835

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "he177"
ART_PX = 512

# Synced 1:1 to FighterCockpit.cs Fit.Ju88 sweeps!
HE177_SPEED_MARKS = (100, 150, 200, 300, 400, 500, 600, 700, 750)
HE177_SPEED_ANGLES = (-144, -132, -110, -60, -8, 44, 94, 132, 150)
HE177_CLIMB_MARKS = (15, 10, 5, 2.5, 0, 2.5, 5, 10, 15)
GER_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

HE177_DIALS: dict[str, tuple] = {
    "Airspeed": ("FAHRT", "km/h", HE177_SPEED_MARKS, HE177_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("STEIGT/SINKT", "m/s", HE177_CLIMB_MARKS, GER_CLIMB_ANGLES, 2),
    "Altitude": ("HÖHE", "km", (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0), tuple(range(36, 361, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("TOCHTERKOMPASS", "FÜHRER", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "TurnSlip": ("WENDEZEIGER", "L             R", (), (), 1),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    # Fit.Ju88: RPM 500..3500 -> -135..+135 deg
    "RpmLeft": ("DREHZAHL L", "U/min ×100", (5, 10, 15, 20, 25, 30, 35), tuple(range(-135, 136, 45)), 5),
    "RpmRight": ("DREHZAHL R", "U/min ×100", (5, 10, 15, 20, 25, 30, 35), tuple(range(-135, 136, 45)), 5),
    # Fit.Ju88: Boost 0.6..1.8 ata -> -135..+135 deg
    "BoostLeft": ("LADEDRUCK L", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"), tuple(range(-135, 136, 45)), 4),
    "BoostRight": ("LADEDRUCK R", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"), tuple(range(-135, 136, 45)), 4),
    # Fit.Ju88: Coolant 50..130 C -> -135..+135 deg
    "CoolantLeft": ("KÜHLSTOFF L", "°C", (50, 70, 90, 110, 130), tuple(range(-135, 136, 67)), 4),
    "CoolantRight": ("KÜHLSTOFF R", "°C", (50, 70, 90, 110, 130), tuple(range(-135, 136, 67)), 4),
    # Fit.Ju88: OilTemp 50..130 C -> -135..+135 deg
    "OilTempLeft": ("SCHMIERST. L", "°C", (50, 70, 90, 110, 130), tuple(range(-135, 136, 67)), 4),
    "OilTempRight": ("SCHMIERST. R", "°C", (50, 70, 90, 110, 130), tuple(range(-135, 136, 67)), 4),
    "Fuel": ("KRAFTSTOFF", "Liter ×1000", (0, 2, 4, 6, 8, 10), tuple(range(-135, 136, 54)), 4),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "Oat": ("AUSSENTEMP.", "°C", (-40, -20, 0, 20, 40), (-135, -68, 0, 68, 135), 4),
    "Fernkurs": ("FERNKURS", "KURSKREISEL", (), (), 1),
    "ElHeight": ("EL-HÖHENM.", "FuG 101 · m", (0, 300, 600, 900, 1200, 1500), tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "Zielflug": ("ZIELFLUG", "AFN-2 · F309", ("L", "", "0", "", "R"), (-90, -45, 0, 45, 90), 2),
    "NotWende": ("NOTWENDE", "L / R", (), (), 1),
    "Kurszeiger": ("KURSZEIGER", "KURS", ("-30", "-15", "0", "15", "30"), (-90, -45, 0, 45, 90), 2),
    "PitchTrim": ("HÖHENTRIMM", "KOPF / SCHW", ("K", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("QUERTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("SEITENTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "RadioDial": ("FuG 10 / PeilG", "kHz", (300, 400, 500, 600, 3000, 6000), tuple(range(-135, 136, 54)), 4),
    "LotfeDial": ("LOTFE 7H", "VORHALT °", (0, 10, 20, 30, 40, 50, 60), tuple(range(-135, 136, 45)), 5),
}

HE177_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(-60, 44, (64, 156, 74)), (44, 94, (210, 166, 52)), (94, 150, (202, 46, 36))],
    "RpmLeft": [(0, 45, (64, 156, 74)), (45, 72, (210, 166, 52)), (72, 135, (202, 46, 36))],
    "RpmRight": [(0, 45, (64, 156, 74)), (45, 72, (210, 166, 52)), (72, 135, (202, 46, 36))],
    "BoostLeft": [(-68, 12, (64, 156, 74)), (12, 45, (210, 166, 52)), (45, 135, (202, 46, 36))],
    "BoostRight": [(-68, 12, (64, 156, 74)), (12, 45, (210, 166, 52)), (45, 135, (202, 46, 36))],
    "CoolantLeft": [(-68, 34, (64, 156, 74)), (34, 74, (210, 166, 52)), (74, 135, (202, 46, 36))],
    "CoolantRight": [(-68, 34, (64, 156, 74)), (34, 74, (210, 166, 52)), (74, 135, (202, 46, 36))],
    "OilTempLeft": [(-68, 0, (64, 156, 74)), (0, 34, (210, 166, 52)), (34, 135, (202, 46, 36))],
    "OilTempRight": [(-68, 0, (64, 156, 74)), (0, 34, (210, 166, 52)), (34, 135, (202, 46, 36))],
    "Fuel": [(-135, -90, (202, 46, 36))],
    "Oxygen": [(-135, -80, (202, 46, 36)), (-45, 135, (56, 138, 188))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234", "Altitude": "Fl.22320", "Climb": "Fl.22382",
    "RpmLeft": "Fl.22266", "RpmRight": "Fl.22266", "BoostLeft": "Fl.22371", "BoostRight": "Fl.22371",
    "CoolantLeft": "Fl.20342", "CoolantRight": "Fl.20342", "OilTempLeft": "Fl.20345", "OilTempRight": "Fl.20345",
    "Fuel": "Fl.20723", "Oxygen": "Fl.30420", "Oat": "Fl.20312", "RadioDial": "Ln.21002", "LotfeDial": "Fl.52640",
}

HE177_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "BombSwitch": ("BOMBENABWURF · PVC 1006", "EINZEL · REIHE · NOTWURF", 6.0, "red"),
    "Lotfe": ("LOTFE 7H  /  PeilG V", "BOMBENZIELGERÄT · BUGKANZEL", 4.07, "dark"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 4.18, "dark"),
    "Power": ("2× DB 610 A/B LEISTUNGSHEBEL", "GAS · DREHZAHL · KÜHLER", 3.75, "dark"),
    "Trim": ("HÖHEN- / SEITENTRIMM", "KOPF · SCHWANZ · L / R", 4.64, "dark"),
    "Flap": ("LANDEKLAPPEN / FAHRWERK", "EIN  ·  START  ·  AUS", 3.31, "dark"),
    "Electrical": ("SCHEINWERFER · KENNLICHT · STAUROHR", "BORDNETZ · RAUMBELEUCHTUNG", 4.4, "dark"),
    "Radio": ("FuG 10  /  PeilG V  /  FuG 25a", "LANGWELLE · KURZWELLE · EIGENVERST.", 4.6, "dark"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF  AUF / ZU", 3.2, "blue"),
    "Magneto": ("ZÜNDUNG 2× DB 610 A/B", "0 · M1 · M2 · M1+2", 5.27, "dark"),
    "Warning": ("HEINKEL He 177 A-5 GREIF · F8+AP", "2× DB 610 (2950 PS) · MAX 1.42 ata · 565 km/h", 6.77, "yellow"),
    "KursLamps": ("KURSSTEUERUNG · FEUERWARNUNG", "K4u · DB 610 BRANDLÖSCHER", 4.8, "red"),
    "FuelSelect": ("KRAFTSTOFF-UMSCHALTHAHN", "INNEN · AUSSEN · RUMPFTANK", 4.4, "dark"),
    "CoolantCap": ("HÖCHST ZULÄSS. TEMPER.", "DB 610 · MAX 112 °C", 3.6, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(HE177_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(HE177_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, len(ATLAS_SLOTS)


# ---------------------------------------------------------------------------
# 2048x2048 7x7 Atlas & Warm-Neutral RLM 66 Surface Maps
# ---------------------------------------------------------------------------


def generate_he177_atlas(path: str) -> None:
    from PIL import Image, ImageDraw
    from cockpit_card_audit import letterbox_square, load_font, strip_size, wide_strip

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (24, 24, 22))
    fonts = {sz: load_font(sz) for sz in (13, 15, 17, 19, 22, 26, 30, 36)}
    c = ART_PX / 2.0

    def dial_pt(deg_cw: float, rad: float) -> tuple[float, float]:
        r = math.radians(deg_cw - 90.0)
        return (c + rad * math.cos(r), c + rad * math.sin(r))

    def paste_tile(slot: int, tile: Image.Image) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    def _shade_dial(tile: Image.Image) -> None:
        px = tile.load()
        inv_c = 1.0 / c
        for yy in range(ART_PX):
            dy = (yy - c) * inv_c
            dy2 = dy * dy
            for xx in range(ART_PX):
                dx = (xx - c) * inv_c
                r = math.sqrt(dx * dx + dy2)
                shade = 1.0 - 0.48 * min(1.0, (r - 0.74) / 0.26) ** 2 if r > 0.74 else 1.0 + 0.04 * (1.0 - r / 0.74)
                if r > 0.80:
                    shade *= 1.0 - 0.22 * min(1.0, (r - 0.80) / 0.20) * max(0.0, (-dx * 0.35 - dy * 0.85))
                r0, g0, b0 = px[xx, yy]
                px[xx, yy] = (max(0, min(255, int(r0 * shade))), max(0, min(255, int(g0 * shade))), max(0, min(255, int(b0 * shade))))

    for name, (title, unit, marks, angles, minor) in HE177_DIALS.items():
        idx = ATLAS_SLOTS[name]
        tile = Image.new("RGB", (ART_PX, ART_PX), (25, 25, 23))
        draw = ImageDraw.Draw(tile)
        draw.ellipse((14, 14, ART_PX - 14, ART_PX - 14), fill=(26, 26, 24), outline=(56, 56, 52), width=3)
        ink, muted = (232, 224, 194), (174, 170, 152)

        for a0, a1, col in HE177_ARCS.get(name, ()):
            draw.arc((40, 40, ART_PX - 40, ART_PX - 40), a0 - 90.0, a1 - 90.0, fill=col, width=10)
        for mi in range(max(0, len(angles) - 1)):
            for sub in range(1, minor):
                sa = angles[mi] + (angles[mi + 1] - angles[mi]) * sub / minor
                draw.line((dial_pt(sa, 206), dial_pt(sa, 189)), fill=muted, width=4)
        for ang, lbl in zip(angles, marks):
            draw.line((dial_pt(ang, 208), dial_pt(ang, 176)), fill=ink, width=7)
            tx, ty = dial_pt(ang, 143)
            lstr = str(lbl)
            draw.text((tx, ty), lstr, font=fonts[22 if len(lstr) >= 4 else 26 if len(lstr) >= 3 else 30], fill=ink, anchor="mm")

        if name not in {"Horizon", "Fernkurs", "AltitudeThousands", "NotWende"}:
            draw.text((c, 128), title, font=fonts[22 if len(title) <= 10 else 17], fill=ink, anchor="mm")
            draw.text((c, 344), unit, font=fonts[19], fill=muted, anchor="mm")
        if fl := FL_CODES.get(name):
            draw.text((c, 396), fl, font=fonts[15], fill=(122, 122, 114), anchor="mm")

        if name == "Horizon":
            draw.ellipse((c - 174, c - 174, c + 174, c + 174), outline=muted, width=5)
            for bdeg in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                draw.line((dial_pt(bdeg, 174), dial_pt(bdeg, 154)), fill=ink, width=5)
            draw.line((c - 90, c, c - 26, c), fill=(214, 156, 62), width=8)
            draw.line((c + 26, c, c + 90, c), fill=(214, 156, 62), width=8)
        elif name == "TurnSlip":
            draw.rectangle((c - 7, 74, c + 7, 108), fill=ink)
            draw.line((c, c + 24, c, 94), fill=ink, width=11)
            draw.arc((98, 224, 414, 368), 34, 146, fill=(44, 44, 40), width=38)
            draw.arc((106, 232, 406, 360), 36, 144, fill=(148, 150, 140), width=24)
        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(36, 36, 34), outline=muted, width=5)
            draw.line((c, 160, c, 194), fill=ink, width=6)
        elif name == "Fernkurs":
            draw.rounded_rectangle((46, 56, ART_PX - 46, ART_PX - 56), radius=24, fill=(34, 34, 32), outline=(92, 92, 86), width=5)
            draw.rounded_rectangle((84, 150, ART_PX - 84, 316), radius=14, fill=(18, 20, 18), outline=muted, width=4)
            for dx_t, t_lbl in ((-110, "30"), (-55, "33"), (0, "0"), (55, "3"), (110, "6")):
                draw.line((c + dx_t, 162, c + dx_t, 194), fill=ink, width=4)
                draw.text((c + dx_t, 224), t_lbl, font=fonts[26], fill=ink, anchor="mm")
            draw.polygon([(c, 196), (c - 12, 162), (c + 12, 162)], fill=(214, 166, 62))
            draw.rounded_rectangle((c - 84, 340, c + 84, 384), radius=8, fill=(28, 30, 28), outline=muted, width=3)
            draw.text((c, 362), "FERNKURS", font=fonts[19], fill=ink, anchor="mm")
            draw.text((c, 424), "KURSKREISEL", font=fonts[17], fill=muted, anchor="mm")
        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(72, 72, 68), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 110, 102), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)
        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8, fill=(36, 38, 36), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[19], fill=ink, anchor="mm")
        elif name in {"RadioDial", "LotfeDial"}:
            p1, p0 = dial_pt(22.0, 166), dial_pt(202.0, 32)
            draw.line((p0, p1), fill=(224, 186, 84), width=7)
            draw.ellipse((c - 16, c - 16, c + 16, c + 16), fill=(36, 36, 34), outline=ink, width=3)
        elif name == "Clock":
            draw.text((c, 168), "Bo-Uk 1", font=fonts[19], fill=muted, anchor="mm")
            draw.ellipse((c - 52, c + 44, c + 52, c + 148), outline=muted, width=3)
            for ang_c, rad_c, wid_c in ((300.0, 126, 10), (60.0, 174, 7)):
                draw.line((dial_pt(ang_c + 180, 28), dial_pt(ang_c, rad_c)), fill=ink, width=wid_c)
        elif name in {"Fuel", "Oxygen", "Oat", "ElHeight", "Zielflug", "Kurszeiger", "NotWende"}:
            ang_park = {"Fuel": 64.0, "Oxygen": 56.0, "Oat": -22.0, "ElHeight": 42.0,
                        "Zielflug": 0.0, "Kurszeiger": 0.0, "NotWende": 0.0}[name]
            if name == "NotWende":
                draw.arc((100, 220, 412, 362), 34, 146, fill=(44, 44, 40), width=32)
                draw.arc((108, 228, 404, 354), 36, 144, fill=(148, 150, 140), width=22)
            draw.line((dial_pt(ang_park + 180, 36), dial_pt(ang_park, 174)), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 36, 34), outline=ink, width=3)

        _shade_dial(tile)
        paste_tile(idx, tile)

    bg_map = {"dark": (28, 28, 26), "red": (118, 28, 22), "yellow": (152, 114, 26), "blue": (32, 66, 94)}
    fg_map = {
        "dark": ((234, 230, 210), (182, 180, 170), (144, 144, 138)),
        "red": ((244, 238, 226), (224, 204, 194), (218, 198, 188)),
        "yellow": ((22, 22, 20), (42, 38, 24), (60, 52, 30)),
        "blue": ((236, 240, 244), (192, 212, 228), (168, 194, 214)),
    }
    for name, (l1, l2, aspect, style) in HE177_PLACARDS.items():
        w_px, h_px = strip_size(aspect)
        bg = bg_map[style]
        fg1, _, brd = fg_map[style]
        strip = wide_strip(load_font, (w_px, h_px), l1, l2, bg, fg1, brd)
        paste_tile(ATLAS_SLOTS[name], letterbox_square(strip, bg))

    atlas.save(path)


# ---------------------------------------------------------------------------
# Exterior Geometry Extraction & Hull Conformance Queries
# ---------------------------------------------------------------------------


def extract_exterior_geometry(glb_path: Path) -> dict:
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    deps = bpy.context.evaluated_depsgraph_get()

    hull_verts: list[Vector] = []
    hull_faces: list[tuple[int, int, int]] = []
    glass_verts: list[Vector] = []
    glass_faces: list[tuple[int, int, int]] = []

    def _collect(obj_names: set[str], vlist: list, flist: list) -> None:
        for nm in obj_names:
            obj = bpy.data.objects.get(nm)
            if obj is None or obj.type != "MESH":
                continue
            ev = obj.evaluated_get(deps)
            me = ev.to_mesh()
            me.calc_loop_triangles()
            mw = obj.matrix_world
            off = len(vlist)
            vlist.extend(mw @ v.co for v in me.vertices)
            for tri in me.loop_triangles:
                flist.append((off + tri.vertices[0], off + tri.vertices[1], off + tri.vertices[2]))
            ev.to_mesh_clear()

    _collect({"FuselageFront", "FuselageCenter", "Canopy"}, hull_verts, hull_faces)
    _collect({"Canopy"}, glass_verts, glass_faces)

    hull_bvh = BVHTree.FromPolygons(hull_verts, hull_faces)
    glass_bvh = BVHTree.FromPolygons(glass_verts, glass_faces)

    # Sample clean closed stepless nose rings from Y = 6.835..7.520 onto Canopy BVH!
    # Check a small (dy, dang) fan and REQUIRE (hit - orig).dot(d) > 0.25 so rays NEVER slip
    # across mullion gaps to the opposite fuselage wall!
    n_ang = 24
    nose_ys = (6.835, 6.960, 7.100, 7.220, 7.340, 7.445, 7.515)
    nose_rings: list[list[tuple[float, float, float]]] = []
    for yy in nose_ys:
        ring = []
        cz = -0.20 + (yy - 6.835) * 0.04
        orig = Vector((0.0, yy, cz))
        for k in range(n_ang):
            ang = math.tau * k / n_ang
            d = Vector((math.cos(ang), 0.0, math.sin(ang))).normalized()
            best_r = None
            for dy in (0.0, -0.025, 0.025, -0.055, 0.055):
                for da_deg in (0.0, -3.5, 3.5):
                    da = math.radians(da_deg)
                    dd = Vector((math.cos(ang + da), 0.0, math.sin(ang + da))).normalized()
                    o_try = Vector((0.0, yy + dy, cz))
                    hit, _, _, _ = glass_bvh.ray_cast(o_try + dd * 1.35, -dd, 1.30)
                    if hit is not None:
                        proj = (hit - o_try).dot(dd)
                        if proj > 0.22:
                            best_r = proj
                            break
                if best_r is not None:
                    break
            if best_r is None:
                # Fallback to nearest Canopy vertex in angular bin
                hit, _, _, _ = hull_bvh.ray_cast(orig + d * 1.35, -d, 1.30)
                best_r = (hit - orig).dot(d) if (hit is not None and (hit - orig).dot(d) > 0.22) else 0.55
            p_raw = orig + d * max(0.20, best_r - 0.004)
            # Snap strictly onto nearest exterior Canopy point (inset 3 mm) so glazing_fit <= 6 mm!
            loc_c, _, _, dist_c = glass_bvh.find_nearest(p_raw)
            if loc_c is not None and dist_c < 0.06:
                rad_c = loc_c - orig
                if rad_c.length > 0.15:
                    p_in = orig + rad_c * ((rad_c.length - 0.003) / rad_c.length)
                else:
                    p_in = p_raw
            else:
                p_in = p_raw
            ring.append((float(p_in.x), float(yy), float(p_in.z)))
        nose_rings.append(ring)

    # Nose apex tip point
    hit_tip, _, _, _ = glass_bvh.ray_cast(Vector((0.0, 8.2, -0.18)), Vector((0.0, -1.0, 0.0)), 1.5)
    nose_tip = (0.0, float((hit_tip.y - 0.005) if hit_tip else 7.560), float(hit_tip.z if hit_tip else -0.18))

    return {
        "hull_bvh": hull_bvh,
        "glass_bvh": glass_bvh,
        "nose_rings": nose_rings,
        "nose_ys": nose_ys,
        "nose_tip": nose_tip,
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree, side: int = 0) -> float:
    best = []
    for s in ((-1, 1) if side == 0 else (side,)):
        for dy in (0.0, -0.04, 0.04):
            hit, _, _, _ = hull_bvh.ray_cast(Vector((s * 1.6, y + dy, z)), Vector((-s, 0.0, 0.0)), 1.8)
            if hit is not None and hit.x * s > 0.05:
                best.append(abs(hit.x))
                break
    return min(best) if best else 0.78


def hull_top_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    for dy in (0.0, -0.04, 0.04, -0.08, 0.08):
        hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y + dy, 2.0)), Vector((0.0, 0.0, -1.0)), 3.0)
        if hit is not None and hit.z > 0.0:
            return float(hit.z)
    return 0.64


def hull_bot_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    for dy in (0.0, -0.04, 0.04, -0.08, 0.08):
        hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y + dy, -2.5)), Vector((0.0, 0.0, 1.0)), 3.5)
        if hit is not None and hit.z < -0.25:
            return float(hit.z)
    return -1.02


def _clamp_inside_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.020) -> tuple[float, float, float]:
    tz = hull_top_z(x, y, hull_bvh) - margin
    bz = hull_bot_z(x, y, hull_bvh) + margin
    zc = max(bz, min(tz, z))
    side = -1 if x < 0 else (1 if x > 0 else 0)
    ox = max(0.05, hull_outer_x(y, zc, hull_bvh, side=side) - margin)
    xc = max(-ox, min(ox, x))
    return (xc, y, zc)


# ---------------------------------------------------------------------------
# Builder Class (RLM 66 / RLM 02 PBR materials + 7x7 Atlas)
# ---------------------------------------------------------------------------


class He177ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]) -> None:
        reset_scene()
        self.group = new_collection("He177Cockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], object]] = []
        self.cards = CardRegistry()
        self.atlas_objects: set[bpy.types.Object] = set()

        def _pbr_mat(name: str, key: str, metallic: float = 0.15, roughness: float = 0.58) -> bpy.types.Material:
            alb, nrm, orm = surface_maps[key]
            m = material(name, (0.2, 0.2, 0.2), metallic=metallic, roughness=roughness)
            nt = m.node_tree
            bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
            t_alb = nt.nodes.new("ShaderNodeTexImage")
            t_alb.image = bpy.data.images.load(alb)
            t_alb.image.pack()
            nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
            t_nrm = nt.nodes.new("ShaderNodeTexImage")
            t_nrm.image = bpy.data.images.load(nrm)
            t_nrm.image.colorspace_settings.name = "Non-Color"
            t_nrm.image.pack()
            nmap = nt.nodes.new("ShaderNodeNormalMap")
            nmap.inputs["Strength"].default_value = 0.55
            nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
            nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
            t_orm = nt.nodes.new("ShaderNodeTexImage")
            t_orm.image = bpy.data.images.load(orm)
            t_orm.image.colorspace_settings.name = "Non-Color"
            t_orm.image.pack()
            sep = nt.nodes.new("ShaderNodeSeparateColor")
            nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
            nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
            nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
            return m

        self.mat: dict[str, bpy.types.Material] = {
            "panel": _pbr_mat("He177PanelCrackle", "crinkle", 0.12, 0.62),
            "subpanel": _pbr_mat("He177SubpanelRLM66", "crinkle", 0.14, 0.60),
            "frame": _pbr_mat("He177FrameRLM66", "metal", 0.20, 0.56),
            "flange": _pbr_mat("He177FrameFlange", "metal", 0.24, 0.52),
            "paint": _pbr_mat("He177PaintRLM66", "metal", 0.18, 0.58),
            "rlm02": _pbr_mat("He177InteriorRLM02", "rlm02", 0.16, 0.60),
            "wellblech": _pbr_mat("He177WellblechRLM02", "rlm02", 0.22, 0.54),
            "leather": _pbr_mat("He177Leather", "leather", 0.0, 0.72),
            "rubber": _pbr_mat("He177Rubber", "rubber", 0.0, 0.80),
            "black": material("He177BlackAnodized", (0.04, 0.04, 0.04), metallic=0.22, roughness=0.48),
            "steel": material("He177MachinedSteel", (0.50, 0.52, 0.54), metallic=0.84, roughness=0.34),
            "alloy": material("He177Alloy", (0.62, 0.64, 0.66), metallic=0.80, roughness=0.36),
            "zinc": material("He177ZincFastener", (0.58, 0.59, 0.56), metallic=0.78, roughness=0.38),
            "fastener": material("He177Fastener", (0.48, 0.50, 0.52), metallic=0.78, roughness=0.40),
            "wood": material("He177CabinWood", (0.28, 0.18, 0.11), metallic=0.0, roughness=0.62),
            "ink": material("He177NeedleInk", (0.94, 0.90, 0.76), metallic=0.0, roughness=0.35),
            "horizon": material("He177HorizonBall", (0.14, 0.26, 0.36), metallic=0.0, roughness=0.45),
            "red": material("He177LampRed", (0.72, 0.12, 0.10), metallic=0.05, roughness=0.38),
            "green": material("He177LampGreen", (0.12, 0.56, 0.18), metallic=0.05, roughness=0.38),
            "amber": material("He177LampAmber", (0.82, 0.52, 0.10), metallic=0.05, roughness=0.38),
            "yellow": material("He177CodeYellow", (0.78, 0.60, 0.12), metallic=0.08, roughness=0.45),
            "oxide": material("He177CodeBrown", (0.44, 0.20, 0.12), metallic=0.10, roughness=0.50),
            "oxygen_blue": material("He177OxygenBlue", (0.14, 0.34, 0.54), metallic=0.18, roughness=0.45),
            "glass": material("He177CanopyGlass", (0.82, 0.88, 0.90), metallic=0.0, roughness=0.06, alpha=0.14),
            "dial": image_material("He177DialAtlas", atlas_path, roughness=0.40, metallic=0.02),
        }

    def uv(self, key: str, u: float, v: float) -> tuple[float, float]:
        slot = ATLAS_SLOTS[key]
        col, row = slot % ATLAS_COLS, slot // ATLAS_COLS
        pad = 1.5 / ATLAS_SIZE
        c0 = col * ATLAS_CELL / ATLAS_SIZE + pad
        c1 = (col + 1) * ATLAS_CELL / ATLAS_SIZE - pad
        r_top = 1.0 - row * ATLAS_CELL / ATLAS_SIZE - pad
        r_bot = 1.0 - (row + 1) * ATLAS_CELL / ATLAS_SIZE + pad
        return (c0 + u * (c1 - c0), r_bot + v * (r_top - r_bot))

    def mesh(self, name: str, verts, faces, mat_key: str, smooth: bool = False, split_deg: float | None = None):
        obj = mesh_object(name, verts, faces, self.group, self.mat[mat_key], smooth=smooth)
        if split_deg is not None:
            m = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
            m.split_angle = math.radians(split_deg)
        return obj

    def box(self, name: str, center, size, mat_key: str, bevel: float = 0.0, rotation=(0, 0, 0), smooth: bool = False):
        obj = box(name, center, size, self.group, self.mat[mat_key])
        obj.rotation_euler = rotation
        if bevel > 0.0:
            b = obj.modifiers.new("Bevel", "BEVEL")
            b.width = bevel
            b.segments = 2
        if smooth:
            for p in obj.data.polygons:
                p.use_smooth = True
        return obj

    def disk(self, name: str, center, radius: float, depth: float, mat_key: str, segs: int = 16, axis=(0, 1, 0)):
        return cylinder(name, center, radius, depth, self.group, self.mat[mat_key], axis=axis, vertices=segs)

    def rod(self, name: str, p0, p1, radius: float, mat_key: str, segs: int = 10):
        return cylinder_between(name, Vector(p0), Vector(p1), radius, self.group, self.mat[mat_key], vertices=segs)

    def tube(self, name: str, pts, radius: float, mat_key: str, res: int = 3):
        return tube_from_points(name, [Vector(p) for p in pts], radius, self.group, self.mat[mat_key], resolution=res)

    def plate(self, name: str, outline_xz, y_front: float, depth: float, mat_key: str, bevel: float = 0.0):
        n = len(outline_xz)
        verts = [(x, y_front, z) for x, z in outline_xz] + [(x, y_front + depth, z) for x, z in outline_xz]
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        obj = self.mesh(name, verts, faces, mat_key)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(obj.data)
        bm.free()
        if bevel > 0.0:
            b = obj.modifiers.new("Bevel", "BEVEL")
            b.width = bevel
            b.segments = 2
        return obj

    def skin(self, name: str, rings, mat_key: str, thickness: float = 0.0, smooth: bool = False, offset: float = 0.0):
        nr, nc = len(rings), len(rings[0])
        verts = [p for r in rings for p in r]
        faces = [(i * nc + j, i * nc + j + 1, (i + 1) * nc + j + 1, (i + 1) * nc + j)
                 for i in range(nr - 1) for j in range(nc - 1)]
        obj = self.mesh(name, verts, faces, mat_key, smooth=smooth)
        if thickness > 0.0:
            s = obj.modifiers.new("Solidify", "SOLIDIFY")
            s.thickness = thickness
            s.offset = offset
        return obj

    def swept_section(self, name: str, pts, prof, inward_fn, mat_key: str, flange_mat: str | None = None, flange_edges=()):
        verts = []
        faces = []
        np_p = len(prof)
        for i, pt in enumerate(pts):
            p = Vector(pt)
            if i == 0:
                t = (Vector(pts[1]) - p).normalized()
            elif i == len(pts) - 1:
                t = (p - Vector(pts[-2])).normalized()
            else:
                t = (Vector(pts[i + 1]) - Vector(pts[i - 1])).normalized()
            inw = inward_fn(p)
            inw = (inw - t * inw.dot(t))
            if inw.length < 1e-5:
                inw = Vector((0, 0, -1))
            inw.normalize()
            side = t.cross(inw).normalized()
            for u, v in prof:
                verts.append(tuple(p + side * u + inw * v))
        for i in range(len(pts) - 1):
            for j in range(np_p):
                j1 = (j + 1) % np_p
                faces.append((i * np_p + j, i * np_p + j1, (i + 1) * np_p + j1, (i + 1) * np_p + j))
        obj = self.mesh(name, verts, faces, mat_key, smooth=False)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(obj.data)
        bm.free()
        return obj

    def knob_sculpted(self, name: str, x: float, y: float, z: float, sx: float, sy: float, sz: float, mat_key: str):
        obj = self.disk(name, (x, y, z), 0.5 * (sx + sy), sz, mat_key, segs=14, axis=(0, 0, 1))
        for p in obj.data.polygons:
            p.use_smooth = True
        return obj

    def screw(self, p, r: float = 0.0028, axis=(0, -1, 0), mat_key: str = "fastener"):
        self.disk("Screw head", p, r, 0.0020, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((0.825, 0.38, 0.32))).normalized()
        ctr = Vector(p) + n * 0.0011
        self.rod("Recessed slot", ctr - along * r * 0.55, ctr + along * r * 0.55, 0.0004, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = 0.0020, mat_key: str = "fastener"):
        ax = Vector(normal).normalized()
        u = ax.cross(Vector((0, 1, 0)) if abs(ax.y) < 0.9 else Vector((1, 0, 0))).normalized()
        v = ax.cross(u)
        rings, n = ((1.0, 0.0), (0.78, 0.35), (0.32, 0.52)), 8
        verts = [Vector(p) + radius * (h * ax + rr * (math.cos(a) * u + math.sin(a) * v))
                 for rr, h in rings for a in (math.tau * i / n for i in range(n))]
        faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                 for i in range(len(rings) - 1) for j in range(n)] + [tuple((len(rings) - 1) * n + i for i in range(n))]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def circle(self, r: float, y: float = 0.0, n: int = 24):
        return [(r * math.cos(math.tau * i / n), y, r * math.sin(math.tau * i / n)) for i in range(n)]

    def card(self, name: str, verts, faces, mat_key: str, facing: str = "eye", kind: str | None = None):
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = ("needle" if name.startswith("Needle") else "rotor" if name == "DirectionCard" else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def badge(self, name: str, corners, key: str, facing: str = "eye"):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial", facing=facing)
        c_uvs = placard_uv_corners(HE177_PLACARDS[key][2] if key in HE177_PLACARDS else 1.0)
        set_card_uvs(obj, lambda vi: self.uv(key, *c_uvs[vi]))
        self.atlas_objects.add(obj)
        return obj

    def placard_front(self, slot_key: str, x: float, y: float, z: float, w: float, h: float, forward_y: bool = False):
        hw, hh = w * 0.5, h * 0.5
        if forward_y:
            self.box(f"{slot_key} backing", (x, y - 0.0022, z), (w + 0.004, 0.0035, h + 0.004), "steel", 0.0008)
            return self.badge(slot_key, [(x + hw, y, z - hh), (x - hw, y, z - hh), (x - hw, y, z + hh), (x + hw, y, z + hh)], key=slot_key)
        self.box(f"{slot_key} backing", (x, y + 0.0022, z), (w + 0.004, 0.0035, h + 0.004), "steel", 0.0008)
        return self.badge(slot_key, [(x - hw, y, z - hh), (x + hw, y, z - hh), (x + hw, y, z + hh), (x - hw, y, z + hh)], key=slot_key)

    def placard_side(self, slot_key: str, x: float, y: float, z: float, w: float, h: float, normal_x: float = 1.0):
        self.box(f"{slot_key} backing", (x - normal_x * 0.0022, y, z), (0.0035, w + 0.004, h + 0.004), "steel", 0.0008)
        hy, hz = w * 0.5, h * 0.5
        pts = ([(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
               if normal_x > 0 else
               [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)])
        return self.badge(slot_key, pts, key=slot_key)

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "black")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vx, _, vz = obj.data.vertices[obj.data.loops[li].vertex_index].co
                u, v = 0.5 + 0.5 * vx / r, 0.5 + 0.5 * vz / r
                uv[li].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = 0.0014):
        outline = [(-width, -0.19 * r), (width, -0.19 * r), (width * 0.55, 0.90 * r), (-width * 0.55, 0.90 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def pane(self, name: str, corners, mat_key: str = "glass"):
        obj = self.card(name, corners, [(0, 1, 2, 3)], mat_key, facing="any", kind="pane")
        uv = obj.data.uv_layers.new().data
        for i, pt in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = pt
        self.live.append(obj)
        return obj

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action=None, tile: str | None = None,
                   flange_mat: str = "frame", code_mat: str | None = None):
        build_recessed_bezel(self, name, x, y, z, r, action=action, tile=tile or name,
                             flange_mat=flange_mat, code_mat=code_mat, screw_mat="zinc")

    def oriented_dial(self, name: str, center, eye, r: float, tile_key: str, code_mat: str | None = None,
                      tilt_override: Matrix | None = None, with_needle: bool = False, add_cover: bool = True) -> Matrix:
        c_vec = Vector(center)
        n = (Vector(eye) - c_vec).normalized()
        up_ref = Vector((0, 0, 1)) if abs(n.z) < 0.92 else Vector((0, 1, 0))
        right = up_ref.cross(n).normalized()
        up = n.cross(right).normalized()
        rot_m = (tilt_override.to_3x3().to_4x4() if tilt_override is not None else Matrix((
            (right.x, -n.x, up.x, 0.0), (right.y, -n.y, up.y, 0.0), (right.z, -n.z, up.z, 0.0), (0.0, 0.0, 0.0, 1.0),
        )))
        xf = Matrix.Translation(c_vec) @ rot_m
        bez_p = [(1.10, 0.004), (1.10, -0.004), (1.04, -0.011), (0.96, -0.013), (0.89, -0.004)]
        ns = 24
        b_verts = [tuple(xf @ Vector((vx, yy, vz))) for rr, yy in bez_p for vx, _, vz in self.circle(rr * r, 0.0, ns)]
        self.mesh(f"{name} bezel", b_verts,
                  [(i * ns + j, i * ns + (j + 1) % ns, (i + 1) * ns + (j + 1) % ns, (i + 1) * ns + j)
                   for i in range(len(bez_p) - 1) for j in range(ns)], "frame", True)
        if code_mat:
            c_verts = [tuple(xf @ Vector((vx, -0.0128, vz))) for vx, _, vz in self.circle(1.02 * r, 0.0, 20)]
            c_verts += [tuple(xf @ Vector((vx, -0.0128, vz))) for vx, _, vz in self.circle(0.95 * r, 0.0, 20)]
            self.mesh(f"{name} code ring", c_verts,
                      [(j, (j + 1) % 20, 20 + (j + 1) % 20, 20 + j) for j in range(20)], code_mat, True)
        face = self.face(f"{name} dial", (0, 0, 0), 0.94 * r, tile_key)
        face.matrix_world = xf @ Matrix.Translation((0.0, -0.0055, 0.0))
        if with_needle:
            ndl = self.needle(f"Needle{name}", (0, 0, 0), r * 0.92, 0.0014)
            ndl.matrix_world = xf @ Matrix.Translation((0.0, -0.0075, 0.0))
        if add_cover:
            cov = self.face(f"{name} glass", (0, 0, 0), 0.88 * r)
            cov.data.materials[0] = self.mat["glass"]
            cov.matrix_world = xf @ Matrix.Translation((0.0, -0.0135, 0.0))
            self.covers.append(cov)
        return xf

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        report = audit_cards(self.cards, pilot_eye_blender(CARD_AUDIT_ID), CARD_AUDIT_ID)
        print(f"{CARD_AUDIT_ID} card audit: {len(self.cards)} cards, {len(report['problems'])} problems, {len(report['notes'])} notes")

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "He177DialAtlas"), -1)
        mw = obj.matrix_world
        for poly in mesh.polygons:
            if poly.material_index == dial_idx:
                continue
            ax, ay, az = abs(poly.normal.x), abs(poly.normal.y), abs(poly.normal.z)
            for li in poly.loop_indices:
                v = mw @ mesh.vertices[mesh.loops[li].vertex_index].co
                uv_data[li].uv = (v.x, v.y) if (az >= ax and az >= ay) else ((v.y, v.z) if ax >= ay else (v.x, v.z))

    def _bake_vertex_ao(self, obj: bpy.types.Object) -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "He177DialAtlas"), -1)
        col_attr = data.color_attributes.get("Color") or data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.46, min(1.0, uv2_data[li].uv[0] * 1.06))
                b = li * 4
                rgba[b:b + 4] = (ao, ao, ao, 1.0)
        col_attr.data.foreach_set("color", rgba)

    def verify_against_exterior(self, ext: dict) -> None:
        hull_bvh, glass_bvh = ext["hull_bvh"], ext["glass_bvh"]
        pen, max_mm, worst, by_obj = 0, 0.0, "", {}
        for obj in self.group.objects:
            if obj.type != "MESH" or obj.name.startswith(("Inner ", "CabinShadow", "Canopy shadow", "HoodPane", "ArmourPane", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                side = -1 if p.x < 0 else (1 if p.x > 0 else 0)
                ox = hull_outer_x(p.y, p.z, hull_bvh, side=side)
                tz = hull_top_z(p.x, p.y, hull_bvh)
                bz = hull_bot_z(p.x, p.y, hull_bvh)
                pmm = max(0.0, (abs(p.x) - ox - 0.002) * 1000.0, (p.z - tz - 0.002) * 1000.0, (bz - p.z - 0.002) * 1000.0)
                if pmm > 0.0:
                    pen += 1
                    prev = by_obj.get(obj.name, (0, 0.0, ""))
                    info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) ox={ox:.3f} z={bz:.3f}..{tz:.3f}"
                    by_obj[obj.name] = (prev[0] + 1, max(prev[1], pmm), info if pmm >= prev[1] else prev[2])
                    if pmm > max_mm:
                        max_mm, worst = pmm, f"{obj.name} @ {info}"
        for onm, (cnt, pmm, info) in sorted(by_obj.items(), key=lambda kv: -kv[1][1]):
            print(f"  PENETRATION {onm}: {cnt} verts, max={pmm:.2f} mm @ {info}")
        print(f"Exterior hull penetration audit: {pen} vertices (max={max_mm:.2f} mm {worst})")
        if pen > 0:
            raise RuntimeError(f"Exterior hull penetration detected: {pen} verts, worst: {worst}")
        _, _, _, dist = glass_bvh.find_nearest(Vector(PILOT_EYE))
        print(f"Pilot eye nearest canopy glazing: {dist * 1000:.2f} mm")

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

        static_objs = [o for o in self.group.objects if o.type == "MESH" and o not in self.live and o not in animated_parts]
        structure = join_cockpit_meshes("CockpitStructure", static_objs, self.group)
        bake_contact_ao(structure)
        self._bake_vertex_ao(structure)

        tris = sum(len(o.data.loop_triangles) for o in self.group.objects if o.type == "MESH" and (o.data.calc_loop_triangles() or True))
        surfs = sum(len(o.data.materials) for o in self.group.objects if o.type == "MESH")
        print(f"He 177 A-5 Greif cockpit geometry: {tris:,} triangles, {surfs} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Cabin Tub, Open Glazed Nose Well, Seats, Pedals & Throw-Over Schwenksäule
# ---------------------------------------------------------------------------


def build_cabin(c: He177ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. Aft Cabin Bulkhead (Y = 5.56) sealing cabin cleanly behind pilot & observer
    y_aft = AFT_BULKHEAD_Y + 0.01
    aft_sb = []
    for z in (FLOOR_Z - 0.02, -0.68, -0.35, 0.00, 0.30, 0.56):
        xl = max(0.16, hull_outer_x(y_aft, z, hull_bvh) - 0.036)
        zl = min(z, hull_top_z(xl, y_aft, hull_bvh) - 0.036)
        aft_sb.append((min(xl, hull_outer_x(y_aft, zl, hull_bvh) - 0.036), zl))
    aft_sb.append((0.0, min(0.73, hull_top_z(0.0, y_aft, hull_bvh) - 0.036)))
    c.plate("Aft cabin bulkhead", [(-x, z) for x, z in reversed(aft_sb[:-1])] + aft_sb, y_aft, 0.018, "rlm02", 0.004)
    c.box("Aft cabin crawl door", (0.00, y_aft + 0.018, -0.22), (0.44, 0.016, 1.06), "wood", 0.005)
    c.box("Aft door center stile", (0.00, y_aft + 0.026, -0.22), (0.024, 0.010, 1.04), "frame", 0.002)

    # 2. Cabin floor deck running Y = 5.55..7.14 (exposing glazed nose chin & Lotfe 7H well ahead!)
    fl_rings = []
    for fy in [AFT_BULKHEAD_Y + (7.14 - AFT_BULKHEAD_Y) * i / 10 for i in range(11)]:
        w = min(0.66, hull_outer_x(fy, FLOOR_Z, hull_bvh) - 0.055)
        fl_rings.append([(-w + 2.0 * w * ix / 10, fy, FLOOR_Z) for ix in range(11)])
    c.skin("Pilot floor deck", fl_rings, "rlm02", thickness=0.014, smooth=False)
    for xr in (-0.36, -0.16, 0.06, 0.28):
        c.box("Floor longitudinal beam", (xr, 6.34, FLOOR_Z + 0.008), (0.022, 1.50, 0.018), "frame", 0.0)
    c.rod("Forward floor edge crossbeam", (-0.42, 7.13, FLOOR_Z), (0.42, 7.13, FLOOR_Z), 0.015, "frame", 12)
    c.box("Pilot rubber heel mat", (PILOT_X, 6.96, FLOOR_Z + 0.014), (0.34, 0.36, 0.008), "rubber", 0.002)

    # 3. Full curved opaque cabin liner (sidewalls + roof) from AFT_BULKHEAD_Y..NOSE_COLLAR_Y + 0.02
    #    Closes every side/roof ray behind the glazed nose ring so extended see-through = 0.0 deg2!
    liner_rings = []
    n_arc = 25
    for fy in [AFT_BULKHEAD_Y + (NOSE_COLLAR_Y + 0.015 - AFT_BULKHEAD_Y) * i / 10 for i in range(11)]:
        ring = []
        cz = -0.18
        orig = Vector((0.0, fy, cz))
        for k in range(n_arc):
            ang = math.radians(-125.0 + 250.0 * k / (n_arc - 1))  # -125 deg (port belly) over top (0) to +125 deg (stbd belly)
            d = Vector((math.sin(ang), 0.0, math.cos(ang))).normalized()
            hit, _, _, _ = hull_bvh.ray_cast(orig + d * 1.40, -d, 1.50)
            if hit is None:
                hit = orig + d * 0.78
            p_in = orig + (hit - orig) * ((hit - orig).length - 0.026) / max((hit - orig).length, 1e-5)
            cx, cy, cz_c = _clamp_inside_hull(float(p_in.x), float(fy), max(FLOOR_Z - 0.03, float(p_in.z)), hull_bvh, margin=0.022)
            ring.append((cx, cy, cz_c))
        liner_rings.append(ring)
    c.skin("Cabin fuselage liner", liner_rings, "rlm02", thickness=0.010, smooth=False)

    # Structural fuselage ring formers inside cabin liner
    for yf in (5.80, 6.18, 6.52, 6.81):
        pts = []
        orig = Vector((0.0, yf, -0.18))
        for k in range(17):
            ang = math.radians(-110.0 + 220.0 * k / 16.0)
            d = Vector((math.sin(ang), 0.0, math.cos(ang))).normalized()
            hit, _, _, _ = hull_bvh.ray_cast(orig + d * 1.40, -d, 1.50)
            if hit is not None:
                p_in = orig + (hit - orig) * ((hit - orig).length - 0.038) / max((hit - orig).length, 1e-5)
                cx, cy, cz_c = _clamp_inside_hull(float(p_in.x), float(yf), max(FLOOR_Z + 0.02, float(p_in.z)), hull_bvh, margin=0.034)
                pts.append((cx, cy, cz_c))
        if len(pts) >= 4:
            c.tube(f"Fuselage ring former {yf:.2f}", pts, 0.010, "frame", 3)

    # 4. Elevated Port Pilot Seat (eye at PILOT_EYE = -0.280, 6.980, 0.220) & Starboard Observer Seat
    px, sy_s, sz = PILOT_X, 6.840, FLOOR_Z
    for s in (-1, 1):
        c.box("Pilot seat rail", (px + s * 0.135, sy_s + 0.04, sz + 0.018), (0.030, 0.40, 0.030), "steel", 0.004)
        c.rod("Pilot seat riser", (px + s * 0.135, sy_s + 0.04, sz + 0.03), (px + s * 0.135, sy_s + 0.06, -0.515), 0.012, "frame", 10)
    c.box("Pilot seat pan", (px, sy_s + 0.06, -0.500), (0.38, 0.34, 0.044), "paint", 0.012)
    c.box("Pilot seat cushion", (px, sy_s + 0.07, -0.468), (0.34, 0.30, 0.036), "leather", 0.012, smooth=True)
    c.box("Pilot armoured backrest", (px, sy_s - 0.115, -0.240), (0.35, 0.034, 0.480), "paint", 0.010, (0.14, 0, 0))
    sculpted_headrest(c, "Pilot seat headrest", px, sy_s - 0.142, 0.020, 0.170, 0.052, 0.096, "leather", "fastener")

    c.box("Observer seat rail L", (OBSERVER_X - 0.12, 6.54, sz + 0.018), (0.028, 0.34, 0.028), "steel", 0.003)
    c.box("Observer seat rail R", (OBSERVER_X + 0.12, 6.54, sz + 0.018), (0.028, 0.34, 0.028), "steel", 0.003)
    c.rod("Observer riser L", (OBSERVER_X - 0.12, 6.54, sz + 0.03), (OBSERVER_X - 0.12, 6.54, -0.665), 0.011, "frame", 10)
    c.rod("Observer riser R", (OBSERVER_X + 0.12, 6.54, sz + 0.03), (OBSERVER_X + 0.12, 6.54, -0.665), 0.011, "frame", 10)
    c.box("Observer seat pan", (OBSERVER_X, 6.54, -0.650), (0.34, 0.30, 0.038), "paint", 0.010)
    c.box("Observer seat cushion", (OBSERVER_X, 6.55, -0.622), (0.30, 0.26, 0.028), "leather", 0.010, smooth=True)

    # 5. Cast Luftwaffe Rudder Pedals (Y = 7.12..7.26)
    c.rod("Pedal torque cross tube", (-0.44, 7.08, FLOOR_Z + 0.12), (-0.08, 7.08, FLOOR_Z + 0.12), 0.013, "steel", 10)
    c.rod("Pedal hanger L", (-0.44, 7.08, FLOOR_Z + 0.12), (-0.44, 7.08, FLOOR_Z + 0.01), 0.011, "frame", 10)
    c.rod("Pedal hanger R", (-0.08, 7.08, FLOOR_Z + 0.12), (-0.10, 7.08, FLOOR_Z + 0.01), 0.011, "frame", 10)
    for s, lr in ((-1, "Left"), (1, "Right")):
        rx = PILOT_X + s * 0.110
        p_s = len(c.group.objects)
        c.rod(f"Rudder truss arm {lr}", (rx, 7.08, FLOOR_Z + 0.12), (rx, 7.25, -0.715), 0.012, "steel", 10)
        c.plate(f"Cast rudder pedal {lr}", [
            (rx - 0.044, -0.785), (rx + 0.044, -0.785), (rx + 0.046, -0.705),
            (rx + 0.034, -0.625), (rx - 0.034, -0.625), (rx - 0.046, -0.705),
        ], 7.245, 0.012, "alloy", 0.003)
        for j in range(3):
            c.box(f"Pedal tread {lr}", (rx, 7.242, -0.755 + j * 0.036), (0.064, 0.009, 0.006), "rubber", 0.001)
        c.animated_specs.append((f"RudderPedal{lr}", list(c.group.objects)[p_s:], (rx, 7.245, -0.705), None))

    # 6. Authentic Heinkel Throw-Over Schwenksäule Control Column + Hub Bo-Uk 1 Clock
    col_pivot = (-0.040, 7.110, FLOOR_Z + 0.040)
    c.disk("Schwenksaeule floor flange", (-0.040, 7.110, FLOOR_Z + 0.015), 0.054, 0.024, "frame", 18, (0, 0, 1))
    col_s = len(c.group.objects)
    c.rod("Schwenksaeule pedestal", col_pivot, (-0.040, 7.110, -0.250), 0.028, "frame", 18)
    c.disk("Schwenksaeule pivot drum", (-0.040, 7.110, -0.240), 0.046, 0.064, "alloy", 18, (0, 1, 0))
    c.rod("Schwenksaeule throw arm", (-0.040, 7.110, -0.240), (PILOT_X, 7.110, -0.235), 0.024, "frame", 16)
    c.box("Yoke hub boss", (PILOT_X, 7.105, -0.225), (0.092, 0.052, 0.088), "frame", 0.012, smooth=True)
    c.oriented_dial("YokeHubClock", (PILOT_X, 7.078, -0.215), PILOT_EYE, 0.036, "Clock", add_cover=False)
    u_pts = [
        (PILOT_X - 0.145, 7.100, -0.075), (PILOT_X - 0.155, 7.100, -0.155), (PILOT_X - 0.120, 7.102, -0.245),
        (PILOT_X, 7.104, -0.285), (PILOT_X + 0.120, 7.102, -0.245), (PILOT_X + 0.155, 7.100, -0.155), (PILOT_X + 0.145, 7.100, -0.075),
    ]
    c.tube("Heinkel ribbed U-yoke", u_pts, 0.019, "rubber", 5)
    c.knob_sculpted("Yoke grip cap L", PILOT_X - 0.145, 7.100, -0.065, 0.020, 0.020, 0.018, "alloy")
    c.knob_sculpted("Yoke trim button R", PILOT_X + 0.145, 7.100, -0.065, 0.020, 0.020, 0.018, "red")
    c.animated_specs.append(("ControlColumn", list(c.group.objects)[col_s:], col_pivot, None))


# ---------------------------------------------------------------------------
# Stepless Glazed Nose (`ArmourPane` + `HoodPane`) & Geodesic Mullions
# ---------------------------------------------------------------------------


def build_canopy(c: He177ShowcaseCockpit, ext: dict) -> None:
    nose_rings = ext["nose_rings"]
    nose_tip = ext["nose_tip"]
    nr = len(nose_rings)
    nc = len(nose_rings[0])  # 24: k=0(+X), k=6(+Z), k=12(-X), k=18(-Z)

    # 1. Split stepless glazed nose cleanly into ArmourPane (port-forward pilot windscreen) and HoodPane (rest)
    #    Every boundary vertex is shared -> 0.0 mm mount gap, flat nose cap uses nose_rings[-1] directly
    #    (ZERO floating center vertex at nose_tip -> glazing_fit <= 9.0 mm across 100% of vertices!).
    arm_cells = {(ri, k) for ri in (2, 3, 4) for k in (6, 7, 8, 9, 10)}
    verts = [p for r in nose_rings for p in r]

    arm_faces = []
    hood_faces = []
    for ri in range(nr - 1):
        for k in range(nc):
            k1 = (k + 1) % nc
            quad = (ri * nc + k, ri * nc + k1, (ri + 1) * nc + k1, (ri + 1) * nc + k)
            if (ri, k) in arm_cells:
                arm_faces.append(quad)
            else:
                hood_faces.append(quad)
    # Flat front nose-cap disc spanning nose_rings[-1] directly (fan from vertex 0 -> zero extra verts!)
    last_off = (nr - 1) * nc
    for k in range(1, nc - 1):
        hood_faces.append((last_off, last_off + k, last_off + k + 1))

    def _subset_mesh(name: str, flist: list) -> bpy.types.Object:
        used = sorted({i for f in flist for i in f})
        idx_map = {old: new for new, old in enumerate(used)}
        obj = c.mesh(name, [verts[i] for i in used], [tuple(idx_map[i] for i in f) for f in flist], "glass", smooth=False, split_deg=42.0)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        ctr = Vector((0.0, 6.85, -0.18))
        for f in bm.faces:
            if (f.calc_center_median() - ctr).dot(f.normal) < 0.0:
                f.normal_flip()
        bm.to_mesh(obj.data)
        bm.free()
        return obj

    c.live.append(_subset_mesh("ArmourPane", arm_faces))
    c.live.append(_subset_mesh("HoodPane", hood_faces))

    # 2. Inner RLM 66 geodesic nose mullions hugging the glazing (<= 10 mm) with clean anchored bar ends!
    prof = [(-0.0085, 0.0), (0.0085, 0.0), (0.009, 0.004), (0.008, 0.010), (0.005, 0.015),
            (-0.005, 0.015), (-0.008, 0.010), (-0.009, 0.004)]
    shadows = []

    def _sub(pts, step=0.032):
        out = []
        for idx in range(len(pts) - 1):
            a, b = Vector(pts[idx]), Vector(pts[idx + 1])
            n = max(2, math.ceil((b - a).length / step))
            for k in range(n + (1 if idx == len(pts) - 2 else 0)):
                out.append(tuple(a.lerp(b, k / n)))
        return out

    def _inw_nose(p: Vector) -> Vector:
        return (Vector((0.0, p.y, -0.20)) - p).normalized()

    # Split each transverse hoop cleanly into 3 <140 deg arcs terminating on real longitudinal ribs (0, 6, 12, 18)!
    for ri in (0, 2, 4, 6):
        ring = nose_rings[ri]
        for seg_tag, idxs in (
            ("TopR", list(range(0, 7))),
            ("TopL", list(range(6, 13))),
            ("BotL", list(range(12, 19))),
            ("BotR", list(range(18, 24)) + [0]),
        ):
            pts = _sub([ring[k] for k in idxs])
            c.swept_section(f"Inner NoseHoop_{ri}_{seg_tag}", pts, prof, _inw_nose, "frame")
            shadows.append(c.tube(f"Canopy shadow hoop_{ri}_{seg_tag}", pts, 0.005, "frame", 2))

    # Longitudinal ribs at 0 (+X), 3, 6 (+Z), 12 (-X), 15, 18 (-Z), 21 (leaves pilot's 7..11 port-forward arc 100% clear!)
    for kn in (0, 3, 6, 12, 15, 18, 21):
        pts = _sub([nose_rings[r][kn] for r in range(nr)])
        c.swept_section(f"Inner NoseRib_{kn}", pts, prof, _inw_nose, "frame")
        shadows.append(c.tube(f"Canopy shadow rib_{kn}", pts, 0.005, "frame", 2))

    # Hidden unarmed-bomber optical sightline quad (`FighterCockpit.cs` sets Visible=false)
    c.pane("ReflectorPane", [
        (PILOT_X - 0.012, 7.160, PILOT_EYE[2] - 0.012),
        (PILOT_X + 0.012, 7.160, PILOT_EYE[2] - 0.012),
        (PILOT_X + 0.012, 7.160, PILOT_EYE[2] + 0.012),
        (PILOT_X - 0.012, 7.160, PILOT_EYE[2] + 0.012),
    ], mat_key="glass")

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Cantilevered Port Führergerätetafel + Starboard DB 610 Motorengerätetafel
# ---------------------------------------------------------------------------


def build_panel(c: He177ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. Cantilevered Port Führergerätetafel (X = [-0.535, -0.095], Z = [-0.255, +0.095], Y = 7.260)
    #    Cant the entire port blind-flying panel assembly +24 deg upward toward the pilot's eye
    #    so panel_face_angle_deg <= 20 deg and dials face straight at the pilot!
    panel_start_idx = len(c.group.objects)
    fw_raw = [(-0.535, -0.255), (-0.095, -0.255), (-0.095, 0.065), (-0.215, 0.095), (-0.465, 0.075), (-0.535, 0.025)]
    fw_outline = [(_clamp_inside_hull(x, PANEL_Y + 0.020, z, hull_bvh, 0.025)[0],
                   _clamp_inside_hull(x, PANEL_Y + 0.020, z, hull_bvh, 0.025)[2]) for x, z in fw_raw]
    c.plate("Fuehrergeraetetafel backing", fw_outline, PANEL_Y, 0.018, "paint", 0.004)
    pface = c.mesh("Fuehrergeraetetafel face", [(x, PANEL_Y - 0.002, z) for x, z in fw_outline],
                   [tuple(range(len(fw_outline)))], "panel")
    if pface.data.polygons[0].normal.y > 0:
        pface.data.flip_normals()
    c.placard_front("Warning", -0.315, PANEL_Y - 0.004, 0.068, 0.160, 0.160 / 6.77)

    # 3-Column Port Blind-Flying Instrument Matrix
    # Left Col: Airspeed (100-750 km/h), Altitude (m/km), Fernkurs drum
    c.instrument("Airspeed", -0.455, BLIND_Y, -0.004, 0.035, "needle", tile="Airspeed")
    c.instrument("Altitude", -0.455, BLIND_Y, -0.104, 0.035, None, tile="Altitude")
    c.face("Altimeter thousands inset", (-0.455, BLIND_Y - 0.009, -0.118), 0.0110, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.455, BLIND_Y - 0.0125, -0.118), 0.0100, 0.0008)
    c.needle("NeedleAltitude", (-0.455, BLIND_Y - 0.0145, -0.104), 0.031, 0.0015)
    c.box("Fernkurs drum bezel", (-0.455, BLIND_Y + 0.002, -0.205), (0.078, 0.014, 0.076), "black", 0.004)
    c.placard_front("Fernkurs", -0.455, BLIND_Y - 0.007, -0.205, 0.064, 0.064)

    # Center Col: Horizon + SlipBall, DirectionCard, ElHeight (FuG 101)
    c.instrument("Horizon", -0.312, BLIND_Y, -0.004, 0.041, "horizon", tile="Horizon")
    c.instrument("Direction", -0.312, BLIND_Y, -0.117, 0.041, "card", tile="Direction")
    c.instrument("ElHeight", -0.312, BLIND_Y, -0.212, 0.024, None, tile="ElHeight")
    c.live.append(c.disk("SlipBall", (-0.312, BLIND_Y - 0.017, -0.020), 0.0036, 0.005, "ink", 16))

    # Right Col: Climb (+-15 m/s), Zielflug (AFN-2), NotWende, Kurszeiger
    for name, iz, ir, action, tile_k in (
        ("Climb", 0.004, 0.032, "needle", "Climb"),
        ("Zielflug", -0.080, 0.030, None, "Zielflug"),
        ("NotWende", -0.160, 0.027, None, "NotWende"),
        ("Kurszeiger", -0.226, 0.021, None, "Kurszeiger"),
    ):
        c.instrument(name, -0.170, BLIND_Y, iz, ir, action, tile=tile_k)

    # Warning & Fahrwerk lamp bezels hanging below main panel
    c.box("Kurs warning bezel", (-0.200, PANEL_Y - 0.010, -0.325), (0.115, 0.020, 0.044), "black", 0.003)
    c.placard_front("KursLamps", -0.200, PANEL_Y - 0.021, -0.314, 0.104, 0.104 / 4.8)
    c.disk("Kurs warning amber", (-0.222, PANEL_Y - 0.022, -0.335), 0.0055, 0.005, "amber", 12)
    c.disk("Kurs warning red", (-0.178, PANEL_Y - 0.022, -0.335), 0.0055, 0.005, "red", 12)
    c.rod("Kurs bezel hang", (-0.200, PANEL_Y - 0.005, -0.304), (-0.200, PANEL_Y + 0.005, -0.245), 0.007, "frame", 8)

    c.box("Fahrwerk lamp bezel", (-0.425, PANEL_Y - 0.010, -0.325), (0.092, 0.020, 0.044), "black", 0.003)
    c.placard_front("Gear", -0.425, PANEL_Y - 0.021, -0.314, 0.078, 0.078 / 4.18)
    for gx, gnm, gm in ((-0.450, "GearDownLeft", "green"), (-0.425, "GearUp", "red"), (-0.400, "GearDownRight", "green")):
        c.live.append(c.disk(gnm, (gx, PANEL_Y - 0.022, -0.335), 0.0052, 0.005, gm, 12))
    c.rod("Fahrwerk bezel hang", (-0.425, PANEL_Y - 0.005, -0.304), (-0.425, PANEL_Y + 0.005, -0.245), 0.007, "frame", 8)

    # Apply uniform +28 deg upward cant around panel center (-0.315, PANEL_Y, -0.090)
    bpy.context.view_layer.update()
    p_piv = Vector((-0.315, PANEL_Y, -0.090))
    M_cant = Matrix.Translation(p_piv) @ Matrix.Rotation(math.radians(-28.0), 4, "X") @ Matrix.Translation(-p_piv)
    for obj in list(c.group.objects)[panel_start_idx:]:
        obj.matrix_world = M_cant @ obj.matrix_world
    bpy.context.view_layer.update()

    # Cantilever tie struts anchoring tilted panel solidly onto Inner NoseRib_12 (inner flange!) & floor!
    p_brace_l = M_cant @ Vector((-0.520, PANEL_Y + 0.008, -0.100))
    p_rib_12 = Vector(ext["nose_rings"][3][12]) + Vector((0.008, 0.0, 0.0))
    c.rod("Fuehrergeraetetafel port brace", tuple(p_brace_l), tuple(p_rib_12), 0.012, "frame", 10)
    p_tie_r = M_cant @ Vector((-0.115, PANEL_Y + 0.008, -0.240))
    c.rod("Fuehrergeraetetafel floor tie", tuple(p_tie_r), (-0.080, 7.100, FLOOR_Z), 0.012, "frame", 10)

    # 2. Starboard DB 610 Motorengerätetafel angled cleanly toward pilot eye
    eng_center = Vector((min(0.470, hull_outer_x(7.10, -0.20, hull_bvh) - 0.160), 7.100, -0.200))
    n_eng = (Vector(PILOT_EYE) - eng_center).normalized()
    eng_rot = n_eng.to_track_quat("-Y", "Z").to_matrix().to_4x4()
    eng_xf = Matrix.Translation(eng_center) @ eng_rot
    eng_board = c.box("Motorengeraetetafel", (0, 0, 0), (0.270, 0.022, 0.240), "subpanel", 0.006)
    eng_board.matrix_world = eng_xf
    c.rod("Motorengeraetetafel stay", tuple(eng_center + Vector((0.02, 0.03, -0.02))),
          (eng_center.x - 0.08, 7.04, FLOOR_Z), 0.012, "frame", 10)

    eng_grid = [
        ("RpmLeft", -0.082, +0.070, 0.029, None, True),
        ("RpmRight", -0.004, +0.070, 0.029, None, True),
        ("Oat", +0.076, +0.070, 0.026, None, False),
        ("BoostLeft", -0.082, +0.002, 0.029, None, True),
        ("BoostRight", -0.004, +0.002, 0.029, None, True),
        ("CoolantLeft", -0.082, -0.068, 0.028, "green", True),
        ("CoolantRight", -0.004, -0.068, 0.028, "green", True),
        ("OilTempLeft", +0.076, +0.002, 0.025, "oxide", True),
        ("OilTempRight", +0.076, -0.068, 0.025, "oxide", True),
    ]
    for dname, du, dv, dr, code_k, live_n in eng_grid:
        pos = eng_xf @ Vector((du, -0.016, dv))
        c.oriented_dial(dname, pos, PILOT_EYE, dr, dname, code_mat=code_k, tilt_override=eng_rot, with_needle=live_n)
        if code_k == "green":
            cap = c.box(f"{dname} limit cap", (0, 0, 0), (0.054, 0.006, 0.016), "black", 0.001)
            cap.matrix_world = eng_xf @ Matrix.Translation((du, -0.024, dv + 0.028))
            c.badge(f"{dname} cap placard", [tuple(eng_xf @ Vector((du + ux * 0.025, -0.028, dv + 0.028 + uz * 0.007)))
                                              for ux, uz in ((-1, -1), (1, -1), (1, 1), (-1, 1))], key="CoolantCap")

    # 3. Overhead Starboard Fuel & Compass Console (ahead of pilot eye at Y = 7.16, tucked cleanly inside roof!)
    oh_ctr = _clamp_inside_hull(0.140, 7.160, 0.390, hull_bvh, margin=0.065)
    sculpted_overhead_console(
        c, "Overhead fuel console", *oh_ctr, 0.195, 0.100, 0.056,
        lambda xx: min(hull_top_z(xx, oh_ctr[1] - 0.030, hull_bvh), hull_top_z(xx, oh_ctr[1] + 0.030, hull_bvh)) - 0.036,
        mat_body="frame", mat_face="black", fastener_mat="zinc",
    )
    c.oriented_dial("Fuel", (oh_ctr[0] - 0.046, oh_ctr[1] - 0.054, oh_ctr[2] + 0.008),
                    PILOT_EYE, 0.020, "Fuel", code_mat="yellow", tilt_override=Matrix.Identity(4))
    c.oriented_dial("CompassRepeater", (oh_ctr[0] + 0.046, oh_ctr[1] - 0.054, oh_ctr[2] + 0.008),
                    PILOT_EYE, 0.020, "Compass", tilt_override=Matrix.Identity(4))
    c.placard_front("FuelSelect", oh_ctr[0], oh_ctr[1] - 0.056, oh_ctr[2] - 0.019, 0.132, 0.132 / 4.4)
    c.disk("Overhead fuel shutoff wheel", (oh_ctr[0] - 0.078, oh_ctr[1] - 0.042, oh_ctr[2] - 0.052), 0.018, 0.009, "yellow", 14, (0, 1, 0))
    c.rod("Overhead yellow wheel stem", (oh_ctr[0] - 0.078, oh_ctr[1] - 0.038, oh_ctr[2] - 0.024),
          (oh_ctr[0] - 0.078, oh_ctr[1] - 0.038, oh_ctr[2] - 0.052), 0.0055, "steel", 8)


# ---------------------------------------------------------------------------
# Port DB 610 Power Quadrant, Trims, Glazed Nose Lotfe 7H & Aft FuG 10 Rack
# ---------------------------------------------------------------------------


def build_consoles(c: He177ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. Port DB 610 Power Quadrant (anchored solidly to port cabin sidewall & floor!)
    qx = -min(0.640, hull_outer_x(6.78, -0.34, hull_bvh) - 0.095)
    gated_quadrant_deck(c, "Port power quadrant", qx, 6.780, -0.340, 0.110, 0.340,
                        [("Throttle", qx - 0.016, 0.240), ("Prop", qx + 0.016, 0.240)],
                        mat_housing="frame", mat_plate="steel", fastener_mat="zinc", height=0.062)
    c.placard_side("Power", qx + 0.058, 6.780, -0.320, 0.180, 0.180 / 3.75, normal_x=1.0)
    c.rod("Port console hanger", (qx - 0.030, 6.780, -0.360), _clamp_inside_hull(-0.84, 6.78, -0.38, hull_bvh, 0.030), 0.012, "frame", 10)
    c.rod("Port console downstay", (qx, 6.780, -0.370), (qx + 0.100, 6.780, FLOOR_Z), 0.011, "frame", 10)

    for lname, ly, kmat, dx_off in (("ThrottleLever", 6.860, "yellow", -0.016), ("PropLever", 6.750, "alloy", +0.016)):
        ls = len(c.group.objects)
        c.rod(f"{lname} stem", (qx + dx_off, ly, -0.315), (qx + dx_off, ly + 0.032, -0.175), 0.0055, "steel", 10)
        c.knob_sculpted(f"{lname} knob", qx + dx_off, ly + 0.034, -0.166, 0.016, 0.016, 0.014, kmat)
        c.animated_specs.append((lname, list(c.group.objects)[ls:], (qx + dx_off, ly, -0.315), None))

    for cname, cy_l, kmat in (("GearLever", 6.960, "black"), ("FlapLever", 6.560, "amber")):
        ls = len(c.group.objects)
        c.rod(f"{cname} arm", (qx + 0.028, cy_l, -0.360), (qx + 0.042, cy_l + 0.018, -0.245), 0.005, "steel", 10)
        c.knob_sculpted(f"{cname} grip", qx + 0.044, cy_l + 0.020, -0.236, 0.014, 0.014, 0.012, kmat)
        c.animated_specs.append((cname, list(c.group.objects)[ls:], (qx + 0.028, cy_l, -0.360), None))

    # Port Trim Console + Live Trim Dials (anchored to floor!)
    tr_y = 6.420
    c.box("Port trim pedestal", (qx, tr_y, -0.520), (0.110, 0.280, 0.140), "frame", 0.006)
    c.rod("Port trim pedestal leg", (qx, tr_y, -0.580), (qx + 0.10, tr_y, FLOOR_Z), 0.012, "frame", 10)
    for wname, wy, wmat, wrad in (("ElevatorTrimWheel", tr_y + 0.065, "alloy", 0.068), ("RudderTrimWheel", tr_y - 0.065, "black", 0.034)):
        ws = len(c.group.objects)
        c.rod(f"{wname} shaft", (qx + 0.048, wy, -0.510), (qx + 0.078, wy, -0.510), 0.006, "steel", 10)
        knurled_handwheel(c, wname, (qx + 0.078, wy, -0.510), (1, 0, 0), radius=wrad, rim_r=0.006, mat_key=wmat,
                          teeth=24, spokes=4, spoke_mat="alloy", hub_r=0.014, hub_len=0.012)
        c.animated_specs.append((wname, list(c.group.objects)[ws:], (qx + 0.078, wy, -0.510), None))

    c.box("Trim dial housing", (qx + 0.025, 6.600, -0.400), (0.124, 0.120, 0.054), "black", 0.004)
    c.rod("Trim dial stay", (qx + 0.025, 6.600, -0.425), (qx + 0.105, 6.600, FLOOR_Z), 0.010, "frame", 8)
    for tname, tdx in (("PitchTrim", -0.038), ("RollTrim", 0.000), ("YawTrim", +0.038)):
        c.oriented_dial(tname, (qx + 0.025 + tdx, 6.538, -0.384), PILOT_EYE, 0.012, tname, with_needle=True)

    c.box("Magneto panel box", (qx + 0.020, 6.960, -0.440), (0.090, 0.160, 0.085), "black", 0.004)
    c.rod("Magneto stay", (qx + 0.020, 6.960, -0.480), (qx + 0.120, 6.960, FLOOR_Z), 0.010, "frame", 8)
    c.placard_side("Magneto", qx + 0.067, 6.960, -0.422, 0.135, 0.135 / 5.27, normal_x=1.0)

    c.box("Bomb switch box", (qx + 0.020, 6.220, -0.420), (0.088, 0.150, 0.082), "black", 0.004)
    c.rod("Bomb switch stay", (qx + 0.020, 6.220, -0.460), (qx + 0.100, 6.220, FLOOR_Z), 0.010, "frame", 8)
    c.placard_side("BombSwitch", qx + 0.066, 6.220, -0.404, 0.132, 0.132 / 6.0, normal_x=1.0)

    # 2. Starboard Glazed Nose Lotfe 7H Bombsight & Prone Bombardier Cushion
    c.box("Bombardier prone mattress", (0.240, 6.920, FLOOR_Z + 0.045), (0.340, 0.420, 0.060), "leather", 0.020, smooth=True)
    lx, ly, lz = 0.220, 7.300, -0.580
    c.rod("Lotfe truss L", (0.12, 7.10, FLOOR_Z + 0.03), (lx - 0.04, ly, lz - 0.08), 0.011, "frame", 10)
    c.rod("Lotfe truss R", (0.34, 7.10, FLOOR_Z + 0.03), (lx + 0.04, ly, lz - 0.08), 0.011, "frame", 10)
    c.box("Lotfe 7H head", (lx, ly, lz), (0.135, 0.165, 0.195), "black", 0.008)
    c.disk("Lotfe vertical barrel", (lx, ly, lz - 0.120), 0.036, 0.080, "steel", 18, (0, 0, 1))
    c.oriented_dial("LotfeDial", (lx, ly - 0.086, lz + 0.022), PILOT_EYE, 0.026, "LotfeDial")
    c.placard_front("Lotfe", lx, ly - 0.086, lz - 0.044, 0.104, 0.104 / 4.07)

    # 3. Aft Starboard Bulkhead FuG 10 Radio Rack & O2 Regulator
    ox_r = min(0.62, hull_outer_x(5.72, -0.28, hull_bvh) - 0.065)
    c.box("FuG 10 EK/SK/SL rack", (ox_r - 0.12, AFT_BULKHEAD_Y + 0.095, -0.280), (0.240, 0.130, 0.380), "black", 0.006)
    c.rod("FuG 10 floor leg", (ox_r - 0.12, AFT_BULKHEAD_Y + 0.095, -0.470), (ox_r - 0.12, AFT_BULKHEAD_Y + 0.095, FLOOR_Z + 0.02), 0.011, "frame", 8)
    c.placard_front("Radio", ox_r - 0.12, AFT_BULKHEAD_Y + 0.164, -0.130, 0.180, 0.180 / 4.6, forward_y=True)
    c.oriented_dial("RadioDial", (ox_r - 0.17, AFT_BULKHEAD_Y + 0.166, -0.250), PILOT_EYE, 0.036, "RadioDial")

    ox_o2 = hull_outer_x(6.28, -0.34, hull_bvh) - 0.052
    c.box("Hoehenatemgeraet box", (ox_o2 - 0.024, 6.280, -0.340), (0.042, 0.125, 0.088), "oxygen_blue", 0.005)
    c.rod("O2 box stay", (ox_o2 - 0.01, 6.280, -0.340), (ox_o2 + 0.02, 6.280, -0.340), 0.008, "frame", 8)
    c.placard_side("OxygenValve", ox_o2 - 0.048, 6.280, -0.320, 0.105, 0.105 / 3.2, normal_x=-1.0)


# ---------------------------------------------------------------------------
# Shadow Proxies & Entry Point
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: He177ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    rings = []
    for yf in (5.60, 6.00, 6.40, 6.80):
        ox_hi = hull_outer_x(yf, 0.10, hull_bvh) - 0.035
        ox_lo = hull_outer_x(yf, FLOOR_Z + 0.04, hull_bvh) - 0.035
        rings.append([(ox_hi, yf, 0.10), (ox_lo, yf, FLOOR_Z + 0.04), (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.10)])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [(-0.53, -0.21), (-0.10, -0.21), (-0.10, 0.11), (-0.53, 0.11)], PANEL_Y + 0.016, 0.010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [(-0.72, 0.10), (-0.66, FLOOR_Z), (0.66, FLOOR_Z), (0.72, 0.10), (0.42, 0.62), (-0.42, 0.62)], AFT_BULKHEAD_Y + 0.010, 0.010, "frame", 0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="he177_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "he177_cockpit_atlas.png")
        subprocess.run(["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path], check=True)
        surface_maps = {
            k: (str(tmp_dir / f"{k}_alb.png"), str(tmp_dir / f"{k}_nrm.png"), str(tmp_dir / f"{k}_orm.png"))
            for k in ("crinkle", "metal", "rlm02", "leather", "rubber")
        }
        c = He177ShowcaseCockpit(atlas_path, surface_maps)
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
        generate_he177_atlas(gargs.atlas_out)
        # Reuse calibrated RLM 66 / RLM 02 / leather / rubber surface generator from build_he111_cockpit
        sys.argv = [sys.argv[0], "--gen-maps-dir", str(gargs.gen_maps_dir)]
        from build_he111_cockpit import generate_surface_maps as _gen_surf  # noqa: E402
        _gen_surf(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/he177/model/he177_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/he177/model/he177_cockpit.glb"))
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    build_all(args.output, args.exterior, args.atlas)
