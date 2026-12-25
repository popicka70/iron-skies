"""Build the showcase Henschel Hs 129 B-2 ("Panzerknacker") hero 3D cockpit.

Fitted directly to ``hs129_lod0.glb`` (``FuselageFront``, ``FuselageCenter``,
``FuselageRear``, ``Canopy``, ``CanopyHoodGlass``, ``CanopyHoodFrame``):
- Famously cramped welded-steel triangular armoured nose tub (RLM 66 sidewalls,
  bolted sloped armour plates, RLM 02 floor pan, armoured pilot bucket seat and
  headrest backing).
- Thick 75 mm flat sloped front armoured glass (``ArmourPane`` at 33.3 deg rake,
  enclosed cleanly inside bolted steel rebate framing with laminated ``ArmourEdge``),
  matched flush to exterior ``Canopy`` / ``CanopyHoodGlass`` with ``QuarterPanes``
  and ``HoodPane``.
- Coaming-mounted ``Revi C/12D`` reflector sight (``ReflectorPane`` centered on
  hero pilot eye ``(0.0, 0.850, 0.735)`` with ~190 mm clearance behind ``ArmourPane``
  and unobstructed over-nose sightline).
- Compact Luftwaffe RLM 66 twin-engine instrument panel (``Hauptgeraetetafel`` +
  shock-mounted ``Blindflugtafel``), 2048x2048 7x7 dial & placard atlas calibrated
  1:1 to ``FighterCockpit.cs`` ``Fit.Bf110`` (all 17 ``PistonTwinMovingNodes`` +
  ``HorizonBall`` + retractable ``GearUp``/``GearDownLeft``/``GearDownRight`` lamps),
  plus authentic placard noting the auxiliary inner-nacelle Gnome-Rhone 14M engine
  gauge pods visible through the quarter panes.
- Direct-mesh animated ``ControlColumn`` (KG 13B), ``RudderPedalLeft/Right``,
  twin-handle ``ThrottleLever``, ``PropLever``, ``ElevatorTrimWheel``,
  ``RudderTrimWheel``, ``FlapLever``, and ``GearLever``.

100% original geometry & procedural textures (Protected ADR-0015, zero banned emblems).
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
        unregistered_atlas_objects,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from build_bf109_cockpit import (  # noqa: E402
        corrugated_hose,
        knurled_handwheel,
    )
    from cockpit_primitives import (  # noqa: E402
        GLAZED_LUFTWAFFE_BEZEL_CODE,
        build_recessed_bezel,
        sculpted_reflector_sight,
    )


# ---------------------------------------------------------------------------
# Authoritative Henschel Hs 129 B-2 Cockpit Coordinates (Blender Frame)
# +X starboard, +Y nose/forward, +Z up. Origin at CoG.
# Godot hero eye datum = (0.0, 0.735, -0.850).
# ---------------------------------------------------------------------------

PILOT_EYE = (0.0, 0.850, 0.735)
FLOOR_Z = 0.025
PANEL_Y = 1.505
BLIND_Y = 1.490
AFT_BULKHEAD_Y = 0.495

# Flat 75 mm Panzerglas windscreen bounds (snapped strictly to exterior Canopy front facet, 33.3 deg rake)
ARMOUR_Y_BOT = 1.690
ARMOUR_Z_BOT = 0.555
ARMOUR_Y_TOP = 1.460
ARMOUR_Z_TOP = 0.905
ARMOUR_HALF_W = 0.145

CANOPY_SILL_X = 0.300
CANOPY_SILL_Z = 0.555
CANOPY_ROOF_X = 0.195
CANOPY_ROOF_Z = 0.905
CANOPY_MID_Y = 0.960
CANOPY_REAR_Y = 0.495

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "hs129"
ART_PX = 512

# Synced 1:1 with FighterCockpit.cs Fit.Bf110 (100-750 km/h, 500-3500 U/min, 0.6-1.8 ata, 40-140 C, 0-120 C)
GER_SPEED_MARKS = (100, 150, 200, 300, 400, 500, 600, 700, 750)
GER_SPEED_ANGLES = (-144, -132, -110, -60, -8, 44, 94, 132, 150)
GER_CLIMB_MARKS = (30, 20, 10, 5, 0, 5, 10, 20, 30)
GER_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

HS129_DIALS: dict[str, tuple] = {
    "Airspeed": ("FAHRT", "km/h", GER_SPEED_MARKS, GER_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("STEIGT/SINKT", "m/s", GER_CLIMB_MARKS, GER_CLIMB_ANGLES, 2),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("TOCHTERKOMPASS", "FÜHRER", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "TurnSlip": ("WENDEZEIGER", "L             R", (), (), 1),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "RpmLeft": ("DREHZAHL L", "U/min ×100", (5, 10, 15, 20, 25, 30, 35), tuple(range(-135, 136, 45)), 5),
    "RpmRight": ("DREHZAHL R", "U/min ×100", (5, 10, 15, 20, 25, 30, 35), tuple(range(-135, 136, 45)), 5),
    "BoostLeft": ("LADEDRUCK L", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"), tuple(range(-135, 136, 45)), 4),
    "BoostRight": ("LADEDRUCK R", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"), tuple(range(-135, 136, 45)), 4),
    "CoolantLeft": ("ZYL.-TEMP L", "°C", (40, 60, 80, 100, 120, 140), tuple(range(-135, 136, 54)), 4),
    "CoolantRight": ("ZYL.-TEMP R", "°C", (40, 60, 80, 100, 120, 140), tuple(range(-135, 136, 54)), 4),
    "OilTempLeft": ("SCHMIERST. L", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "OilTempRight": ("SCHMIERST. R", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "Fuel": ("KRAFTSTOFF", "Liter ×100", (0, 1, 2, 3, 4, 5, 6), tuple(range(-135, 136, 45)), 2),
    "PitchTrim": ("HÖHENTRIMM", "KOPF / SCHW", ("K", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("QUERTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("SEITENTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
}

HS129_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(102, 150, (202, 46, 36))],  # Vne ~620 km/h
    "RpmLeft": [(-30, 58, (64, 156, 74)), (58, 92, (210, 166, 52)), (92, 135, (202, 46, 36))],
    "RpmRight": [(-30, 58, (64, 156, 74)), (58, 92, (210, 166, 52)), (92, 135, (202, 46, 36))],
    "BoostLeft": [(-45, 22, (64, 156, 74)), (22, 62, (210, 166, 52)), (62, 135, (202, 46, 36))],
    "BoostRight": [(-45, 22, (64, 156, 74)), (22, 62, (210, 166, 52)), (62, 135, (202, 46, 36))],
    "CoolantLeft": [(-27, 54, (64, 156, 74)), (54, 92, (210, 166, 52)), (92, 135, (202, 46, 36))],
    "CoolantRight": [(-27, 54, (64, 156, 74)), (54, 92, (210, 166, 52)), (92, 135, (202, 46, 36))],
    "OilTempLeft": [(68, 95, (210, 166, 52)), (95, 135, (202, 46, 36))],
    "OilTempRight": [(68, 95, (210, 166, 52)), (95, 135, (202, 46, 36))],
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
}

HS129_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Sight": ("REVI C/12 D  Fl.52950", "PANZERJÄGER-VISIER", 3.22, "dark"),
    "Weapons": ("SCHUSSZÄHLER  SZKK 4", "1× MK 103 · 2× MG 151 · 2× MG 17", 4.6, "dark"),
    "Gear": ("FAHRWERK", "EIN  /  AUS", 3.2, "dark"),
    "Power": ("GNOME-RHÔNE 14M-4/5", "GAS L/R · DREHZAHL · GEMISCH", 4.2, "dark"),
    "Trim": ("HÖHEN- / SEITENTRIMM", "KOPF · SCHWANZ · L / R", 4.2, "dark"),
    "Flap": ("LANDEKLAPPEN", "EIN  ·  START  ·  AUS", 3.6, "dark"),
    "Electrical": ("BORDNETZ — WAFFEN", "MK 103 · MG 151 · MG 17 · ETC", 4.4, "dark"),
    "Radio": ("FuG 16 Z", "FERN  ·  NAH  ·  FT", 4.2, "dark"),
    "Warning": ("ACHTUNG — Vmax 620 km/h", "2× GR 14M (L CW / R CCW) · 75 mm GLAS", 5.2, "yellow"),
    "NacelleNote": ("MOTORGONDEL-INSTR.", "AUSSENANZEIGE AN GONDELN L/R", 4.6, "dark"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF AUF / ZU", 3.4, "blue"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(HS129_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(HS129_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS


def _load_pil_font(size: int):
    from cockpit_card_audit import load_font
    return load_font(size)


def generate_hs129_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 Luftwaffe Hs 129 B-2 twin-radial dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 26))
    fonts = {s: _load_pil_font(s) for s in (16, 18, 20, 22, 24, 28, 32, 36)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(HS129_DIALS.items()):
        rng = random.Random(idx * 137 + 1292)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(20, 29) for _ in range(48 * 48)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, tpx = base_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy]
                tpx[xx, yy] = (max(12, v - 1), max(14, v), max(16, v + 2))

        draw = ImageDraw.Draw(tile)
        ink = (236, 230, 186)
        muted = (166, 164, 140)
        label, unit, marks, angles, divisions = spec
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 60), width=2)

        for a0, a1, col in HS129_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                fsize = 32 if len(marks) <= 7 else (28 if len(marks) <= 10 else 24)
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

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 192
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)
        elif name == "TurnSlip":
            draw.arc((c - 170, c - 60, c + 170, c + 240), 215, 325, fill=ink, width=6)
            draw.line((c - 22, c + 105, c - 22, c + 135), fill=ink, width=5)
            draw.line((c + 22, c + 105, c + 22, c + 135), fill=ink, width=5)
            draw.text((c - 104, 132), "L", font=fonts[28], fill=ink, anchor="mm")
            draw.text((c + 104, 132), "R", font=fonts[28], fill=ink, anchor="mm")
            draw.text((c, 220), "WENDEZEIGER", font=fonts[22], fill=ink, anchor="mm")
        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(34, 38, 42), outline=muted, width=5)
            draw.line((c, 160, c, 194), fill=ink, width=6)
        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 74), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 114, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)
        elif name == "Clock":
            draw.text((c, 168), "Bo-Uk 1", font=fonts[20], fill=muted, anchor="mm")
            for ang_c, rad_c, wid_c in ((300.0, 126, 10), (60.0, 174, 7)):
                x1, y1 = dial_pt(ang_c, rad_c)
                x0, y0 = dial_pt(ang_c + 180, 28)
                draw.line((x0, y0, x1, y1), fill=ink, width=wid_c)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)

        if label and name not in {"TurnSlip", "Clock"}:
            f_lbl = fonts[20 if len(label) > 12 else (24 if len(label) > 9 else 28)]
            draw.text((c, 188), label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name not in {"TurnSlip", "Clock"}:
            draw.text((c, 326), unit, font=fonts[20], fill=muted, anchor="mm")
        if name in FL_CODES:
            draw.text((c, 392), FL_CODES[name], font=fonts[16], fill=(120, 124, 118), anchor="mm")

        paste_tile(ATLAS_SLOTS[name], tile)

    def letterbox_square(img, size: int, bg=(24, 26, 28)):
        w, h = img.size
        scale = min(size / max(w, 1), size / max(h, 1))
        nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        resized = img.resize((nw, nh), Image.Resampling.LANCZOS) if (nw != w or nh != h) else img
        sq = Image.new("RGB", (size, size), bg)
        sq.paste(resized, ((size - nw) // 2, (size - nh) // 2))
        return sq

    for name, (line1, line2, aspect, style) in HS129_PLACARDS.items():
        bg = {"dark": (24, 26, 28), "red": (132, 28, 24), "yellow": (196, 158, 34), "blue": (32, 74, 122)}[style]
        fg = (22, 22, 22) if style == "yellow" else (234, 230, 214)
        bw = ART_PX
        bh = max(48, int(round(ART_PX / aspect)))
        band = Image.new("RGB", (bw, bh), bg)
        bd = ImageDraw.Draw(band)
        bd.rectangle((4, 4, bw - 5, bh - 5), outline=fg, width=3)
        f1 = _load_pil_font(max(16, min(34, int(bh * 0.34))))
        f2 = _load_pil_font(max(14, min(24, int(bh * 0.24))))
        bd.text((bw * 0.5, bh * 0.34), line1, font=f1, fill=fg, anchor="mm")
        bd.text((bw * 0.5, bh * 0.72), line2, font=f2, fill=fg, anchor="mm")
        paste_tile(ATLAS_SLOTS[name], letterbox_square(band, ART_PX, bg=bg))

    atlas.save(path, optimize=True)


def generate_surface_maps(out_dir: Path) -> None:
    """Synthesize procedural RLM 66 crackle, armour steel, RLM 02, leather & rubber PBR tiles."""
    import numpy as np
    from PIL import Image, ImageFilter

    sz = 512
    rng = np.random.default_rng(1292)
    specs = {
        "crinkle": ((46, 50, 52), 0.74, 0.08, 12.0, 2.2),
        "metal": ((60, 65, 67), 0.50, 0.28, 6.5, 1.2),
        "rlm02": ((104, 108, 92), 0.58, 0.16, 7.0, 1.2),
        "leather": ((56, 36, 24), 0.76, 0.02, 10.0, 1.8),
        "rubber": ((28, 29, 30), 0.88, 0.02, 5.0, 0.9),
    }
    for key, (rgb, rough, met, grain_amp, nrm_str) in specs.items():
        noise = rng.normal(0.0, 1.0, (sz, sz)).astype(np.float32)
        n_img = Image.fromarray(np.uint8(np.clip(noise * 36 + 128, 0, 255)))
        n_sm = np.asarray(n_img.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0 - 0.5

        alb = np.zeros((sz, sz, 3), dtype=np.float32)
        for ch in range(3):
            alb[:, :, ch] = np.clip(rgb[ch] + n_sm * grain_amp * 2.0, 8, 245)
        Image.fromarray(alb.astype(np.uint8), "RGB").save(out_dir / f"{key}_alb.png", optimize=True)

        dy, dx = np.gradient(n_sm)
        nx, ny, nz = -dx * nrm_str * 6.0, dy * nrm_str * 6.0, np.ones_like(dx)
        inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        nrm = np.stack([nx * inv, ny * inv, nz * inv], axis=-1)
        Image.fromarray(np.uint8(np.clip((nrm * 0.5 + 0.5) * 255.0, 0, 255)), "RGB").save(
            out_dir / f"{key}_nrm.png", optimize=True
        )

        orm = np.zeros((sz, sz, 3), dtype=np.uint8)
        orm[:, :, 0] = 240
        orm[:, :, 1] = np.uint8(np.clip((rough + n_sm * 0.08) * 255.0, 20, 250))
        orm[:, :, 2] = int(met * 255)
        Image.fromarray(orm, "RGB").save(out_dir / f"{key}_orm.png", optimize=True)


# ---------------------------------------------------------------------------
# Exterior BVH Extraction (fitted strictly to hs129_lod0.glb)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    def bvh_for(names: tuple[str, ...]) -> BVHTree:
        verts, tris, off = [], [], 0
        for nm in names:
            obj = bpy.data.objects.get(nm)
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            verts.extend(mw @ v.co for v in obj.data.vertices)
            tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off) for t in obj.data.loop_triangles)
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    hull_names = ("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass", "CanopyHoodFrame")
    canopy_names = ("Canopy", "CanopyHoodGlass")
    return {
        "hull_bvh": bvh_for(hull_names),
        "canopy_bvh": bvh_for(canopy_names),
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree) -> float:
    hit, _, _, _ = hull_bvh.ray_cast(Vector((0.85, y, z)), Vector((-1.0, 0.0, 0.0)), 0.82)
    if hit is not None and 0.05 < abs(hit.x) < 0.65:
        return abs(hit.x)
    return 0.28 if z > 0.52 else 0.36


def hull_top_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y, 1.50)), Vector((0.0, 0.0, -1.0)), 1.40)
    if hit is not None and hit.z > 0.35:
        return float(hit.z)
    return 0.905


def hull_bot_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y, -1.00)), Vector((0.0, 0.0, 1.0)), 1.20)
    if hit is not None and hit.z < 0.30:
        return float(hit.z)
    return -0.34


def clamp_inside(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.020) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = hull_outer_x(y, z, hull_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    tz = hull_top_z(x, y, hull_bvh)
    if z > tz - margin:
        z = tz - margin
    return (x, y, z)


# ---------------------------------------------------------------------------
# Hs 129 B-2 Showcase Cockpit Builder Context
# ---------------------------------------------------------------------------


class Hs129ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        cr_a, cr_n, cr_o = surface_maps["crinkle"]
        mt_a, mt_n, mt_o = surface_maps["metal"]
        r2_a, r2_n, r2_o = surface_maps["rlm02"]
        lt_a, lt_n, lt_o = surface_maps["leather"]
        rb_a, rb_n, rb_o = surface_maps["rubber"]

        self.mat = {
            "panel": image_material("Hs129Rlm66Crackle", cr_a, cr_n, uv_scale=4.2, orm_path=cr_o),
            "subpanel": image_material("Hs129Rlm66Board", cr_a, cr_n, uv_scale=4.2, orm_path=cr_o),
            "blind": image_material("Hs129BlindCrackle", cr_a, cr_n, uv_scale=4.8, orm_path=cr_o),
            "paint": image_material("Hs129Rlm66Paint", mt_a, mt_n, uv_scale=2.6, orm_path=mt_o),
            "frame": material("Hs129Rlm66Frame", (.048, .052, .054), .58, .18),
            "flange": material("Hs129Rlm66Flange", (.034, .036, .038), .52, .22),
            "rlm02": image_material("Hs129Rlm02Interior", r2_a, r2_n, uv_scale=3.0, orm_path=r2_o),
            "alloy": material("Hs129Alloy", (.34, .35, .34), .32, .85),
            "steel": material("Hs129Steel", (.20, .21, .21), .36, .80),
            "zinc": material("Hs129Zinc", (.28, .29, .28), .40, .75),
            "fastener": material("Hs129Fastener", (.30, .31, .30), .38, .78),
            "black": material("Hs129Black", (.025, .026, .028), .62, .12),
            "leather": image_material("Hs129Leather", lt_a, lt_n, uv_scale=3.2, orm_path=lt_o),
            "rubber": image_material("Hs129Rubber", rb_a, rb_n, uv_scale=4.0, orm_path=rb_o),
            "ink": material("Hs129LumeInk", (.92, .90, .72), .45, .0),
            "red": material("Hs129Red", (.72, .12, .10), .42, .05),
            "yellow": material("Hs129Yellow", (.82, .64, .12), .45, .05),
            "blue": material("Hs129Blue", (.12, .36, .66), .45, .05),
            "green": material("Hs129Green", (.18, .58, .26), .45, .05),
            "oxide": material("Hs129Oxide", (.48, .24, .12), .55, .08),
            "brass": material("Hs129Brass", (.68, .52, .20), .30, .86),
            "glass": material("Hs129Glass", (.74, .84, .88), .06, .0, alpha=0.18),
            "armour_edge": material("Hs129ArmourEdge", (.20, .54, .44), .08, .05, alpha=0.55),
            "optic": material("Hs129Optic", (.05, .08, .12), .05, .0, alpha=0.85),
            "refl_edge": material("Hs129ReflEdge", (.24, .62, .52), .08, .05),
            "sun_filter": material("Hs129SunFilter", (.38, .24, .08), .08, .0, alpha=0.45),
            "horizon": material("Hs129HorizonMat", (.12, .20, .34), .30, .05),
            "dial": image_material("Hs129DialAtlas", atlas_path, roughness=0.42, metallic=0.02),
        }

    @staticmethod
    def circle(r: float, y: float = 0.0, segments: int = 40):
        return [(r * math.cos(math.tau * i / segments), y, r * math.sin(math.tau * i / segments))
                for i in range(segments)]

    def uv(self, slot_name: str, u: float, v: float) -> tuple[float, float]:
        slot = self.slots[slot_name]
        col = slot % ATLAS_COLS
        row = slot // ATLAS_COLS
        cell = ATLAS_CELL / ATLAS_SIZE
        u0 = col * cell + 0.002
        v_top = 1.0 - row * cell - 0.002
        span = cell - 0.004
        return (u0 + u * span, v_top - (1.0 - v) * span)

    def mesh(self, name: str, verts, faces, mat_key: str, smooth: bool = False, split_deg: float = 42.0):
        return mesh_object(name, verts, faces, self.group, self.mat[mat_key], smooth=smooth, split_angle_deg=split_deg)

    def box(self, name: str, ctr, size, mat_key: str, bevel: float = 0.0, rotation=(0.0, 0.0, 0.0)):
        obj = box(name, ctr, size, self.group, self.mat[mat_key], rotation=rotation)
        if bevel > 0.0:
            m = obj.modifiers.new("Bevel", "BEVEL")
            m.width = bevel
            m.segments = 2
            m.limit_method = "ANGLE"
        return obj

    def rod(self, name: str, p0, p1, radius: float, mat_key: str, verts: int = 12):
        return cylinder_between(name, p0, p1, radius, self.group, self.mat[mat_key], vertices=verts)

    def disk(self, name: str, ctr, radius: float, depth: float, mat_key: str, verts: int = 18, axis=(0, 1, 0)):
        return cylinder(name, ctr, radius, depth, self.group, self.mat[mat_key], axis=axis, vertices=verts)

    def tube(self, name: str, pts, radius: float, mat_key: str, segs: int = 10):
        return tube_from_points(name, pts, radius, self.group, self.mat[mat_key], resolution=max(1, segs // 4))

    def plate(self, name: str, outline_xz, y_front: float, thickness: float, mat_key: str, bevel: float = 0.0):
        n = len(outline_xz)
        verts = [(x, y_front, z) for x, z in outline_xz] + [(x, y_front + thickness, z) for x, z in outline_xz]
        faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
        for i in range(n):
            j = (i + 1) % n
            faces.append((i, j, n + j, n + i))
        obj = self.mesh(name, verts, faces, mat_key, smooth=False)
        if bevel > 0.0:
            m = obj.modifiers.new("Bevel", "BEVEL")
            m.width = bevel
            m.segments = 2
            m.limit_method = "ANGLE"
        return obj

    def skin(self, name: str, rings, mat_key: str, thickness: float = 0.0, smooth: bool = True):
        n = len(rings[0])
        verts = [p for r in rings for p in r]
        faces = []
        for ri in range(len(rings) - 1):
            b0, b1 = ri * n, (ri + 1) * n
            for j in range(n - 1):
                faces.append((b0 + j, b0 + j + 1, b1 + j + 1, b1 + j))
        obj = self.mesh(name, verts, faces, mat_key, smooth=smooth)
        if thickness > 0.0:
            s = obj.modifiers.new("Solidify", "SOLIDIFY")
            s.thickness = thickness
            s.offset = 0.0
        return obj

    def swept_section(self, name: str, pts, prof, inward_fn, mat_key: str, split_deg: float = 30.0):
        n_p = len(prof)
        verts, faces = [], []
        for idx_pt, pt in enumerate(pts):
            p = Vector(pt)
            if idx_pt == 0:
                t = (Vector(pts[1]) - p).normalized()
            elif idx_pt == len(pts) - 1:
                t = (p - Vector(pts[-2])).normalized()
            else:
                t = (Vector(pts[idx_pt + 1]) - Vector(pts[idx_pt - 1])).normalized()
            inw = Vector(inward_fn(p)).normalized()
            side = t.cross(inw)
            if side.length < 1e-5:
                side = t.cross(Vector((0, 0, 1)))
            side.normalize()
            inw = side.cross(t).normalized()
            for u, v in prof:
                verts.append(tuple(p + side * u + inw * v))
        for ri in range(len(pts) - 1):
            b0, b1 = ri * n_p, (ri + 1) * n_p
            for j in range(n_p):
                jn = (j + 1) % n_p
                faces.append((b0 + j, b0 + jn, b1 + jn, b1 + j))
        faces.append(tuple(range(n_p - 1, -1, -1)))
        base_end = (len(pts) - 1) * n_p
        faces.append(tuple(range(base_end, base_end + n_p)))
        return self.mesh(name, verts, faces, mat_key, smooth=False, split_deg=split_deg)

    def screw(self, pos, radius: float, normal=(0, -1, 0), mat_key: str = "steel"):
        return self.disk("Screw", pos, radius, radius * 0.7, mat_key, 10, normal)

    def card(self, name: str, verts, faces, mat_key: str, uv_fn=None):
        return create_card(self.group, name, verts, faces, self.mat[mat_key], uv_fn=uv_fn)

    def pane(self, name: str, corners):
        uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", uv_fn=lambda i: uvs[i])
        self.cards.add(obj, facing="any", kind="pane")
        self.live.append(obj)
        return obj

    def face(self, name: str, ctr, radius: float, tile: str | None = None, n: int = 28):
        cx, cy, cz = ctr
        verts = [(cx + radius * math.cos(math.tau * i / n), cy, cz + radius * math.sin(math.tau * i / n)) for i in range(n)]
        faces = [tuple(range(n))]
        if tile is not None:
            def uv_fn(vi: int):
                ang = math.tau * vi / n
                return self.uv(tile, 0.5 + 0.5 * math.cos(ang), 0.5 + 0.5 * math.sin(ang))

            obj = self.card(name, verts, faces, "dial", uv_fn=uv_fn)
            self.atlas_objects.add(obj)
            self.cards.add(obj, facing="eye")
            return obj

        def plain_uv(vi: int):
            ang = math.tau * vi / n
            return (0.5 + 0.5 * math.cos(ang), 0.5 + 0.5 * math.sin(ang))

        mat_key = "horizon" if name == "HorizonBall" else "glass"
        return self.card(name, verts, faces, mat_key, uv_fn=plain_uv)

    def needle(self, name: str, xyz, r: float, width: float = 0.0013):
        outline = [(-width, -0.22 * r), (width, -0.22 * r), (width, 0.54 * r), (0.0, 0.93 * r), (-width, 0.54 * r)]
        obj = self.card(name, [(x, 0.0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def placard_front(self, tile: str, cx: float, cy: float, cz: float, w: float, h: float):
        hw, hh = 0.5 * w, 0.5 * h
        verts = [(cx - hw, cy, cz - hh), (cx + hw, cy, cz - hh), (cx + hw, cy, cz + hh), (cx - hw, cy, cz + hh)]
        aspect = HS129_PLACARDS[tile][2]
        uvs = [self.uv(tile, u, v) for u, v in placard_uv_corners(aspect)]
        obj = self.card(f"Placard {tile}", verts, [(0, 1, 2, 3)], "dial", uv_fn=lambda i: uvs[i])
        self.atlas_objects.add(obj)
        self.cards.add(obj, facing="eye")
        return obj

    def placard_side(self, tile: str, cx: float, cy: float, cz: float, w: float, h: float, normal_x: float = 1.0):
        hw, hh = 0.5 * w, 0.5 * h
        if normal_x > 0.0:
            verts = [(cx, cy - hw, cz - hh), (cx, cy + hw, cz - hh), (cx, cy + hw, cz + hh), (cx, cy - hw, cz + hh)]
        else:
            verts = [(cx, cy + hw, cz - hh), (cx, cy - hw, cz - hh), (cx, cy - hw, cz + hh), (cx, cy + hw, cz + hh)]
        aspect = HS129_PLACARDS[tile][2]
        uvs = [self.uv(tile, u, v) for u, v in placard_uv_corners(aspect)]
        obj = self.card(f"Placard {tile}", verts, [(0, 1, 2, 3)], "dial", uv_fn=lambda i: uvs[i])
        self.atlas_objects.add(obj)
        self.cards.add(obj, facing="eye")
        return obj

    def oriented_dial(self, name: str, ctr, eye, radius: float, tile: str, code_mat: str | None = None):
        p = Vector(ctr)
        to_eye = (Vector(eye) - p).normalized()
        right = Vector((0.0, 0.0, 1.0)).cross(to_eye)
        if right.length < 1e-4:
            right = Vector((1.0, 0.0, 0.0))
        right.normalize()
        up = to_eye.cross(right).normalized()
        n = 24
        verts = [tuple(p + (right * math.cos(math.tau * i / n) + up * math.sin(math.tau * i / n)) * radius) for i in range(n)]

        def uv_fn(vi: int):
            a = math.tau * vi / n
            return self.uv(tile, 0.5 + 0.5 * math.cos(a), 0.5 + 0.5 * math.sin(a))

        obj = self.card(f"{name} face", verts, [tuple(range(n))], "dial", uv_fn=uv_fn)
        self.atlas_objects.add(obj)
        self.cards.add(obj, facing="eye")
        self.disk(f"{name} housing", tuple(p - to_eye * 0.009), radius + 0.004, 0.016, "frame", 20, tuple(to_eye))
        if code_mat:
            self.disk(f"{name} bezel ring", tuple(p + to_eye * 0.001), radius + 0.003, 0.003, code_mat, 20, tuple(to_eye))
        cov_v = [tuple(p + to_eye * 0.002 + (right * math.cos(math.tau * i / n) + up * math.sin(math.tau * i / n)) * (radius * 0.96)) for i in range(n)]
        self.covers.append(self.card(f"{name} glass", cov_v, [tuple(range(n))], "glass"))
        return obj

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Hs129DialAtlas"), -1)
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
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "Hs129DialAtlas"), -1)
        col_attr = data.color_attributes.get("Color") or data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.46, min(1.0, uv2_data[li].uv[0] * 1.06))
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
            print(f"[hs129-cockpit] ReflectorPane offset: dx={abs(ctr.x - PILOT_EYE[0])*1000:.2f} mm, dz={abs(ctr.z - PILOT_EYE[2])*1000:.2f} mm")

        penetrations, max_pen_mm, worst = 0, 0.0, ""
        for obj in self.group.objects:
            if obj.type != "MESH":
                continue
            if obj.name.startswith(("CabinShadow", "HoodPane", "ArmourPane", "ArmourEdge", "QuarterPanes", "Reflector", "Greenhouse")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                ox = hull_outer_x(p.y, p.z, hull_bvh)
                tz = hull_top_z(p.x, p.y, hull_bvh)
                bz = hull_bot_z(p.x, p.y, hull_bvh)
                pen = 0.0
                if abs(p.x) > ox + 0.001:
                    pen = max(pen, (abs(p.x) - ox) * 1000.0)
                if p.z > tz + 0.001:
                    pen = max(pen, (p.z - tz) * 1000.0)
                if p.z < bz - 0.001:
                    pen = max(pen, (bz - p.z) * 1000.0)
                if pen > 0.0:
                    penetrations += 1
                    if pen > max_pen_mm:
                        max_pen_mm = pen
                        worst = f"{obj.name} @ ({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) ox={ox:.3f} z={bz:.3f}..{tz:.3f}"
        print(f"[hs129-cockpit] Exterior skin penetration audit: {penetrations} verts (max={max_pen_mm:.2f} mm {worst})")
        if penetrations > 0:
            raise RuntimeError(f"Exterior skin penetration detected: {penetrations} verts, worst: {worst}")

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

        triangles = 0
        for obj in self.group.objects:
            if obj.type == "MESH":
                obj.data.calc_loop_triangles()
                triangles += len(obj.data.loop_triangles)
        print(f"[hs129-cockpit] Exported {triangles:,} tris -> {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# 1. Armoured Triangular Cabin Tub, Seat, Bulkheads & Animated Controls
# ---------------------------------------------------------------------------


def build_cabin(c: Hs129ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # Iconic inward-sloping welded-steel triangular armoured sidewalls (Y = 0.495 .. 1.62)
    for side in (-1, 1):
        rings = []
        for y in (AFT_BULKHEAD_Y, 0.72, 0.98, 1.24, 1.46, 1.62):
            row = []
            for z in (FLOOR_Z, 0.18, 0.36, 0.530):
                ox = hull_outer_x(y, z, hull_bvh) - 0.030
                row.append((side * ox, y, z))
            rings.append(row)
        c.skin(
            f"Armour tub sidewall {'R' if side > 0 else 'L'}",
            rings if side > 0 else [list(reversed(r)) for r in rings],
            "paint", thickness=0.008, smooth=False,
        )

    # Heavy bolted steel armour sill rails along cockpit rim
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        ox_s = min(hull_outer_x(y, 0.52, hull_bvh) for y in (0.52, 0.98, 1.44)) - 0.036
        c.box(f"Armour sill rail {sfx}", (side * ox_s, 0.99, 0.528), (0.018, 0.96, 0.022), "frame", 0.003)

    # Welded RLM 02 tapered armoured floor pan & footwells (top flush at FLOOR_Z, clamped inside nose taper)
    floor_ys = (AFT_BULKHEAD_Y, 0.80, 1.15, 1.45, 1.62)
    floor_rings = []
    for fy in floor_ys:
        fx = hull_outer_x(fy, FLOOR_Z, hull_bvh) - 0.032
        floor_rings.append([(-fx, fy, FLOOR_Z - 0.011), (fx, fy, FLOOR_Z - 0.011)])
    c.skin("Armoured floor pan", floor_rings, "rlm02", thickness=0.022, smooth=False)
    # Central ventral cannon breech tunnel ridge on floor
    c.box("Ventral MK103 floor fairing", (0.0, 1.25, FLOOR_Z + 0.018), (0.14, 0.56, 0.036), "frame", 0.004)

    # Forward armoured nose bulkhead (Y = 1.620, sloped upper triangular cap)
    ox_fb_lo = hull_outer_x(1.62, FLOOR_Z + 0.02, hull_bvh) - 0.032
    ox_fb_mid = hull_outer_x(1.62, 0.25, hull_bvh) - 0.032
    ox_fb_hi = hull_outer_x(1.62, 0.50, hull_bvh) - 0.032
    c.plate("Forward armoured bulkhead", [
        (-ox_fb_lo, FLOOR_Z), (ox_fb_lo, FLOOR_Z),
        (ox_fb_mid, 0.25), (ox_fb_hi, 0.520),
        (-ox_fb_hi, 0.520), (-ox_fb_mid, 0.25),
    ], 1.618, 0.014, "rlm02", 0.003)

    # Aft armoured steel spine bulkhead & triangular headrest plate (Y = AFT_BULKHEAD_Y = 0.495)
    ox_ab_lo = hull_outer_x(AFT_BULKHEAD_Y + 0.01, FLOOR_Z + 0.02, hull_bvh) - 0.030
    ox_ab_mid = hull_outer_x(AFT_BULKHEAD_Y + 0.01, 0.35, hull_bvh) - 0.030
    ox_ab_hi = hull_outer_x(AFT_BULKHEAD_Y + 0.01, 0.54, hull_bvh) - 0.030
    c.plate("Aft armoured bulkhead", [
        (-ox_ab_lo, FLOOR_Z), (ox_ab_lo, FLOOR_Z),
        (ox_ab_mid, 0.35), (ox_ab_hi, 0.545),
        (0.150, 0.875), (-0.150, 0.875),
        (-ox_ab_hi, 0.545), (-ox_ab_mid, 0.35),
    ], AFT_BULKHEAD_Y, 0.016, "frame", 0.004)

    # Heavy 12 mm armoured pilot head & shoulder backing plate + stitched leather headrest pad
    c.box("Armoured headrest plate", (0.0, 0.610, 0.740), (0.23, 0.022, 0.165), "frame", 0.005)
    c.box("Headrest leather pad", (0.0, 0.625, 0.740), (0.19, 0.018, 0.125), "leather", 0.006)
    c.rod("Headrest strut L", (-0.085, 0.600, 0.720), (-0.115, AFT_BULKHEAD_Y + 0.015, 0.730), 0.012, "steel", 10)
    c.rod("Headrest strut R", (0.085, 0.600, 0.720), (0.115, AFT_BULKHEAD_Y + 0.015, 0.730), 0.012, "steel", 10)

    # Cramped armoured pilot bucket seat & cushions (Y = 0.60..0.98, Z = 0.16..0.64)
    c.box("Seat pan", (0.0, 0.80, 0.175), (0.42, 0.38, 0.028), "frame", 0.005)
    c.box("Seat cushion", (0.0, 0.81, 0.205), (0.38, 0.34, 0.038), "leather", 0.010)
    c.box("Seat armoured backrest", (0.0, 0.615, 0.440), (0.40, 0.026, 0.48), "frame", 0.005, rotation=(math.radians(-8), 0, 0))
    c.box("Seat backrest cushion", (0.0, 0.635, 0.440), (0.34, 0.024, 0.39), "leather", 0.008, rotation=(math.radians(-8), 0, 0))
    for side in (-1.0, 1.0):
        c.box(f"Seat side bolster {'R' if side > 0 else 'L'}", (side * 0.205, 0.80, 0.26), (0.022, 0.36, 0.15), "frame", 0.004)
        c.rod(f"Seat rail aft {'R' if side > 0 else 'L'}", (side * 0.17, 0.65, FLOOR_Z - 0.004), (side * 0.17, 0.65, 0.175), 0.013, "steel", 10)
        c.rod(f"Seat rail fwd {'R' if side > 0 else 'L'}", (side * 0.17, 0.94, FLOOR_Z - 0.004), (side * 0.17, 0.94, 0.175), 0.013, "steel", 10)

    # Animated ControlColumn (KG 13B grip with cannon/MG triggers, grounded into floor & fairing!)
    col_pivot = (0.0, 1.185, FLOOR_Z + 0.038)
    c.box("Stick floor housing", (0.0, 1.185, FLOOR_Z + 0.020), (0.082, 0.090, 0.056), "frame", 0.005)
    col_s = len(c.group.objects)
    c.rod("Stick lower shaft", col_pivot, (0.0, 1.165, 0.290), 0.015, "frame", 14)
    c.rod("Stick upper shaft", (0.0, 1.165, 0.290), (0.0, 1.145, 0.395), 0.014, "steel", 14)
    c.box("KG13B grip head", (0.0, 1.143, 0.415), (0.042, 0.050, 0.068), "black", 0.009)
    c.disk("KG13B MK103 fire button", (0.0, 1.116, 0.436), 0.009, 0.011, "red", 12, (0, 1, 0))
    c.box("KG13B MG trigger", (0.0, 1.170, 0.410), (0.015, 0.022, 0.030), "alloy", 0.003)
    c.animated_specs.append(("ControlColumn", list(c.group.objects)[col_s:], col_pivot, None))

    # Animated RudderPedalLeft & RudderPedalRight tucked into cramped triangular footwell
    for side, pname in ((-1.0, "RudderPedalLeft"), (1.0, "RudderPedalRight")):
        px = side * 0.175
        ped_piv = (px, 1.445, 0.220)
        c.rod(f"Pedal hanger bar {pname}", (px - 0.024, 1.445, 0.220), (px + 0.024, 1.445, 0.220), 0.010, "steel", 10)
        ps = len(c.group.objects)
        c.rod(f"Pedal arm {pname}", ped_piv, (px, 1.430, 0.105), 0.009, "steel", 10)
        c.box(f"Pedal plate {pname}", (px, 1.425, 0.102), (0.082, 0.014, 0.115), "alloy", 0.003)
        c.box(f"Pedal toe strap {pname}", (px, 1.410, 0.142), (0.088, 0.026, 0.018), "leather", 0.003)
        c.animated_specs.append((pname, list(c.group.objects)[ps:], ped_piv, None))


# ---------------------------------------------------------------------------
# 2. Thick 75 mm Armoured Windscreen & Cramped Canopy Framing
# ---------------------------------------------------------------------------


def build_canopy(c: Hs129ShowcaseCockpit, ext: dict) -> None:
    canopy_bvh = ext["canopy_bvh"]

    def snap_canopy(pt: tuple[float, float, float], inset: float = 0.0020) -> tuple[float, float, float]:
        p = Vector(pt)
        hit, _, _, _ = canopy_bvh.find_nearest(p)
        if hit is None:
            return pt
        inward = Vector((0.0, hit.y, 0.52)) - hit
        if inward.length > 1e-5:
            hit = hit + inward.normalized() * inset
        return (float(hit.x), float(hit.y), float(hit.z))

    def mirror_x(p: tuple[float, float, float]) -> tuple[float, float, float]:
        return (-p[0], p[1], p[2])

    # 1. Flat 75 mm Panzerglas ArmourPane (4 vertices, strictly planar, 33.3 deg rake, snapped <= 2 mm to Canopy!)
    af_r_raw = snap_canopy((ARMOUR_HALF_W, ARMOUR_Y_BOT, ARMOUR_Z_BOT), inset=0.0020)
    at_r_raw = snap_canopy((ARMOUR_HALF_W, ARMOUR_Y_TOP, ARMOUR_Z_TOP), inset=0.0020)
    af_r = (ARMOUR_HALF_W, af_r_raw[1], af_r_raw[2])
    af_l = mirror_x(af_r)
    at_r = (ARMOUR_HALF_W, at_r_raw[1], at_r_raw[2])
    at_l = mirror_x(at_r)

    armour_obj = c.mesh("ArmourPane", [af_l, af_r, at_r, at_l], [(0, 1, 2, 3)], "glass", smooth=False)
    bm = bmesh.new()
    bm.from_mesh(armour_obj.data)
    for f in bm.faces:
        if f.normal.dot(Vector((0.0, 1.0, 1.0))) < 0.0:
            f.normal_flip()
    bm.to_mesh(armour_obj.data)
    bm.free()
    if not armour_obj.data.uv_layers:
        armour_obj.data.uv_layers.new(name="UVMap")
    c.live.append(armour_obj)

    # Laminated 75 mm thick armoured-glass edge slab (`ArmourEdge`) tucked cleanly inside steel rebate frame
    pane_n = (Vector(af_r) - Vector(af_l)).cross(Vector(at_l) - Vector(af_l)).normalized()
    if pane_n.y < 0.0:
        pane_n = -pane_n
    slab_d = 0.022  # visible bevelled green edge thickness inside cabin steel frame
    eb = [tuple(Vector(p) - pane_n * slab_d) for p in (af_l, af_r, at_r, at_l)]
    edge_obj = c.mesh(
        "ArmourEdge",
        [af_l, af_r, at_r, at_l, *eb],
        [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
        "armour_edge",
        smooth=False,
    )
    if not edge_obj.data.uv_layers:
        edge_obj.data.uv_layers.new(name="UVMap")
    c.live.append(edge_obj)

    # 2. QuarterPanes (port & starboard windscreen cheeks sharing exact ArmourPane & HoodPane edge vertices!)
    qs_r = snap_canopy((CANOPY_SILL_X, ARMOUR_Y_TOP, CANOPY_SILL_Z), inset=0.0020)
    qs_l = mirror_x(qs_r)
    qt_r = snap_canopy((CANOPY_ROOF_X, ARMOUR_Y_TOP, CANOPY_ROOF_Z), inset=0.0020)
    qt_l = mirror_x(qt_r)

    qv = [af_l, at_l, qt_l, qs_l, af_r, at_r, qt_r, qs_r]
    qf = [
        (0, 1, 2, 3),  # port windscreen quarter cheek
        (4, 7, 6, 5),  # starboard windscreen quarter cheek
    ]
    q_obj = c.mesh("QuarterPanes", qv, qf, "glass", smooth=False, split_deg=45.0)
    bm = bmesh.new()
    bm.from_mesh(q_obj.data)
    for f in bm.faces:
        ce = f.calc_center_median()
        out = Vector((ce.x, 0.25, max(0.15, ce.z - 0.55)))
        if f.normal.dot(out) < 0.0:
            f.normal_flip()
    bm.to_mesh(q_obj.data)
    bm.free()
    if not q_obj.data.uv_layers:
        q_obj.data.uv_layers.new(name="UVMap")
    c.live.append(q_obj)

    # 3. HoodPane (continuous sliding canopy hood starting directly at ArmourPane top bow -> 0.00 mm mount gaps!)
    stations = [
        (ARMOUR_Y_TOP, True),
        (1.210, False),
        (CANOPY_MID_Y, False),
        (0.730, False),
        (CANOPY_REAR_Y, False),
    ]
    hood_rings = []
    for yi, is_front in stations:
        if is_front:
            hood_rings.append([qs_l, qt_l, at_l, at_r, qt_r, qs_r])
        else:
            sill_r = snap_canopy((CANOPY_SILL_X, yi, CANOPY_SILL_Z), inset=0.0020)
            roof_r = snap_canopy((CANOPY_ROOF_X, yi, CANOPY_ROOF_Z), inset=0.0020)
            mid_r = snap_canopy((ARMOUR_HALF_W, yi, CANOPY_ROOF_Z), inset=0.0020)
            hood_rings.append([mirror_x(sill_r), mirror_x(roof_r), mirror_x(mid_r), mid_r, roof_r, sill_r])

    hv = [p for r in hood_rings for p in r]
    hf = []
    for ri in range(len(hood_rings) - 1):
        b0, b1 = ri * 6, (ri + 1) * 6
        for j in range(5):
            hf.append((b0 + j, b0 + j + 1, b1 + j + 1, b1 + j))
    hood_obj = c.mesh("HoodPane", hv, hf, "glass", smooth=False, split_deg=45.0)
    bm = bmesh.new()
    bm.from_mesh(hood_obj.data)
    for f in bm.faces:
        ce = f.calc_center_median()
        out = Vector((ce.x, 0.0, max(0.20, ce.z - 0.55)))
        if f.normal.dot(out) < 0.0:
            f.normal_flip()
    bm.to_mesh(hood_obj.data)
    bm.free()
    if not hood_obj.data.uv_layers:
        hood_obj.data.uv_layers.new(name="UVMap")
    c.live.append(hood_obj)

    # 4. Heavy Bolted Steel Windscreen Rebate & Sliding Canopy Frame Bows (hugging snapped glass <= 4 mm!)
    armour_prof = [
        (-0.0110, 0.0), (0.0110, 0.0), (0.0115, 0.004), (0.0095, 0.018),
        (0.0065, 0.024), (-0.0065, 0.024), (-0.0095, 0.018), (-0.0115, 0.004),
    ]
    bow_prof = [
        (-0.0080, 0.0), (0.0080, 0.0), (0.0082, 0.003), (0.0068, 0.009),
        (0.0040, 0.012), (-0.0040, 0.012), (-0.0068, 0.009), (-0.0082, 0.003),
    ]
    shadows = []

    def sub(pa, pb, n=6):
        a, b = Vector(pa), Vector(pb)
        return [tuple(a.lerp(b, k / n)) for k in range(n + 1)]

    def sub_chain(pts_list, per_seg=3):
        out = []
        for idx_s in range(len(pts_list) - 1):
            a, b = Vector(pts_list[idx_s]), Vector(pts_list[idx_s + 1])
            for k in range(per_seg):
                out.append(tuple(a.lerp(b, k / per_seg)))
        out.append(tuple(pts_list[-1]))
        return out

    # Heavy armoured windscreen steel surround (encloses all 4 edges of 75 mm ArmourPane!)
    armour_chains = [
        ("Greenhouse ArmourBase", sub(af_l, af_r, 6), (0.0, -0.82, 0.56)),
        ("Greenhouse ArmourTop", sub(at_l, at_r, 6), (0.0, -0.82, -0.56)),
        ("Greenhouse ArmourPostL", sub(af_l, at_l, 6), (0.72, -0.55, -0.35)),
        ("Greenhouse ArmourPostR", sub(af_r, at_r, 6), (-0.72, -0.55, -0.35)),
    ]
    for mname, pts, in_d in armour_chains:
        iv = Vector(in_d).normalized()
        c.swept_section(mname, pts, armour_prof, lambda _p, iv=iv: iv, "frame", split_deg=26.0)
        shadows.append(c.tube(f"CabinShadow {mname}", pts, 0.0060, "frame", 6))

    # Quarter-light & sliding hood mullions
    mullion_chains = [
        ("Greenhouse QuarterSillL", sub(af_l, qs_l, 5), (0.85, -0.25, 0.45)),
        ("Greenhouse QuarterSillR", sub(af_r, qs_r, 5), (-0.85, -0.25, 0.45)),
        ("Greenhouse QuarterTopL", sub(at_l, qt_l, 4), (0.55, -0.35, -0.75)),
        ("Greenhouse QuarterTopR", sub(at_r, qt_r, 4), (-0.55, -0.35, -0.75)),
        ("Greenhouse RoofRailL", sub_chain([r[1] for r in hood_rings], 3), (0.65, 0.0, -0.75)),
        ("Greenhouse RoofRailR", sub_chain([r[4] for r in hood_rings], 3), (-0.65, 0.0, -0.75)),
        ("Greenhouse SillRailL", sub_chain([r[0] for r in hood_rings], 3), (0.90, 0.0, 0.42)),
        ("Greenhouse SillRailR", sub_chain([r[5] for r in hood_rings], 3), (-0.90, 0.0, 0.42)),
    ]
    for bi in (0, 2, 4):
        ring = hood_rings[bi]
        for j in range(5):
            p0, p1 = ring[j], ring[j + 1]
            mid = 0.5 * (Vector(p0) + Vector(p1))
            inw = Vector((-mid.x, 0.0, 0.52 - mid.z)).normalized()
            mullion_chains.append((f"Greenhouse Bow{bi}_{j}", sub(p0, p1, 4), tuple(inw)))

    for mname, pts, in_d in mullion_chains:
        iv = Vector(in_d).normalized()
        c.swept_section(mname, pts, bow_prof, lambda _p, iv=iv: iv, "frame", split_deg=26.0)
        shadows.append(c.tube(f"CabinShadow {mname}", pts, 0.0045, "frame", 6))

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# 3. Compact Luftwaffe RLM 66 Twin-Engine Panel & Revi C/12D Reflector Sight
# ---------------------------------------------------------------------------


def build_panel(c: Hs129ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # Glare coaming tucked cleanly below ArmourPane bottom (Z <= 0.550) so boreline stays 100% open!
    gl_rings = []
    for it in range(4):
        t = it / 3.0
        row = []
        for j in range(11):
            u = -1.0 + 2.0 * j / 10.0
            cy = (PANEL_Y - 0.012) + (1.658 - (PANEL_Y - 0.012)) * t
            ox = min(0.258, hull_outer_x(cy, 0.52, hull_bvh) - 0.028)
            x = u * ox
            z_b = 0.546 - 0.014 * (u ** 2)
            z_f = 0.550 - 0.016 * (u ** 2)
            zp = min(z_b * (1.0 - t) + z_f * t, hull_top_z(x, cy, hull_bvh) - 0.022)
            row.append(clamp_inside(x, cy, zp, hull_bvh, margin=0.026))
        gl_rings.append(row)
    c.skin("Hauptgeraetetafel glare coaming", gl_rings, "frame", thickness=0.005, smooth=True)

    # Compact trapezoidal RLM 66 main instrument panel matching the triangular nose hull!
    ox_hi = min(0.258, hull_outer_x(PANEL_Y, 0.515, hull_bvh) - 0.028)
    ox_mid = min(0.278, hull_outer_x(PANEL_Y, 0.400, hull_bvh) - 0.028)
    ox_lo = min(0.292, hull_outer_x(PANEL_Y, 0.295, hull_bvh) - 0.028)
    panel_outline = [
        (-ox_lo, 0.290), (ox_lo, 0.290),
        (ox_mid, 0.400), (ox_hi, 0.520),
        (0.155, 0.544), (-0.155, 0.544),
        (-ox_hi, 0.520), (-ox_mid, 0.400),
    ]
    c.plate("Hauptgeraetetafel backing", panel_outline, PANEL_Y, 0.016, "paint", 0.004)
    pface = c.mesh("Hauptgeraetetafel face", [(x, PANEL_Y - 0.002, z) for x, z in panel_outline],
                   [tuple(range(len(panel_outline)))], "subpanel")
    if pface.data.polygons[0].normal.y > 0:
        pface.data.flip_normals()

    # Shock-mounted Blindflugtafel sub-panel (center flight 6-pack, <= 23 deg view angle from PILOT_EYE!)
    blind_outline = [
        (-0.142, 0.374), (0.142, 0.374),
        (0.142, 0.538), (0.000, 0.543), (-0.142, 0.538),
    ]
    c.plate("Blindflugtafel backing", blind_outline, BLIND_Y + 0.006, 0.010, "frame", 0.003)
    bface = c.mesh("Blindflugtafel face", [(x, BLIND_Y, z) for x, z in blind_outline],
                   [tuple(range(len(blind_outline)))], "blind")
    if bface.data.polygons[0].normal.y > 0:
        bface.data.flip_normals()
    for sx, sz in ((-0.132, 0.384), (-0.132, 0.528), (0.132, 0.528), (0.132, 0.384)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - 0.002, sz), 0.0045, 0.008, "rubber", 12)

    # Flight 6-pack on Blindflugtafel (strictly zero bezel overlap!)
    build_recessed_bezel(c, "Airspeed", -0.096, BLIND_Y, 0.498, 0.029, "needle", "Airspeed", "frame")
    build_recessed_bezel(c, "Horizon", 0.000, BLIND_Y, 0.499, 0.032, "horizon", "Horizon", "frame")
    build_recessed_bezel(c, "Direction", 0.096, BLIND_Y, 0.498, 0.029, "card", "Direction", "frame")

    build_recessed_bezel(c, "Altitude", -0.096, BLIND_Y, 0.416, 0.029, None, "Altitude", "frame")
    c.face("Altimeter thousands inset", (-0.096, BLIND_Y - 0.009, 0.405), 0.0095, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.096, BLIND_Y - 0.0125, 0.405), 0.0085, 0.0008)
    c.needle("NeedleAltitude", (-0.096, BLIND_Y - 0.0145, 0.416), 0.024, 0.0014)

    build_recessed_bezel(c, "TurnSlip", 0.000, BLIND_Y, 0.416, 0.029, None, "TurnSlip", "frame")
    c.live.append(c.disk("SlipBall", (0.000, BLIND_Y - 0.0155, 0.403), 0.0036, 0.005, "ink", 16))

    build_recessed_bezel(c, "Climb", 0.096, BLIND_Y, 0.416, 0.029, "needle", "Climb", "frame")

    # Twin Gnome-Rhone 14M-4/5 Engine & Trim Instruments on flanking & lower panel (ALL 17 PistonTwinMovingNodes!)
    for name, ix, iz, ir, action, tile_k in (
        # Port engine cluster (Left Gnome-Rhone 14M-4)
        ("RpmLeft", -0.184, 0.480, 0.022, "needle", "RpmLeft"),
        ("BoostLeft", -0.184, 0.416, 0.022, "needle", "BoostLeft"),
        ("CoolantLeft", -0.184, 0.352, 0.021, "needle", "CoolantLeft"),
        ("OilTempLeft", -0.242, 0.352, 0.019, "needle", "OilTempLeft"),
        ("Clock", -0.240, 0.416, 0.018, None, "Clock"),
        # Starboard engine cluster (Right Gnome-Rhone 14M-5)
        ("RpmRight", 0.184, 0.480, 0.022, "needle", "RpmRight"),
        ("BoostRight", 0.184, 0.416, 0.022, "needle", "BoostRight"),
        ("CoolantRight", 0.184, 0.352, 0.021, "needle", "CoolantRight"),
        ("OilTempRight", 0.242, 0.352, 0.019, "needle", "OilTempRight"),
        # Lower center trim & fuel row (below Blindflugtafel Z=0.374)
        ("PitchTrim", -0.118, 0.340, 0.019, "needle", "PitchTrim"),
        ("RollTrim", -0.050, 0.340, 0.019, "needle", "RollTrim"),
        ("YawTrim", 0.050, 0.340, 0.019, "needle", "YawTrim"),
        ("Fuel", 0.118, 0.340, 0.019, None, "Fuel"),
    ):
        build_recessed_bezel(
            c, name, ix, PANEL_Y - 0.002, iz, ir, action, tile_k,
            "frame", code_mat=GLAZED_LUFTWAFFE_BEZEL_CODE.get(name),
        )

    # Retractable Undercarriage Indicator Lamps (GearUp red + GearDownLeft/Right green) on starboard flank
    gx, gz = 0.238, 0.418
    c.box("Gear indicator housing", (gx, PANEL_Y - 0.009, gz), (0.042, 0.016, 0.048), "black", 0.003)
    c.live.append(c.disk("GearUp", (gx, PANEL_Y - 0.018, gz + 0.012), 0.0052, 0.006, "red", 14))
    c.live.append(c.disk("GearDownLeft", (gx - 0.011, PANEL_Y - 0.018, gz - 0.008), 0.0052, 0.006, "green", 14))
    c.live.append(c.disk("GearDownRight", (gx + 0.011, PANEL_Y - 0.018, gz - 0.008), 0.0052, 0.006, "green", 14))
    c.placard_front("Gear", gx, PANEL_Y - 0.005, gz + 0.034, 0.044, 0.044 / 3.2)

    # Warning, Weapons SZKK 4 & Nacelle-Instrument Placards (clear of all bezels!)
    c.placard_front("Warning", 0.000, PANEL_Y - 0.005, 0.302, 0.096, 0.096 / 5.2)
    c.placard_front("Weapons", -0.196, PANEL_Y - 0.005, 0.520, 0.078, 0.078 / 4.6)
    c.placard_front("NacelleNote", 0.196, PANEL_Y - 0.005, 0.520, 0.078, 0.078 / 4.6)

    # Coaming-Mounted Revi C/12D Reflector Sight (ReflectorPane centered on PILOT_EYE = (0.0, 0.850, 0.735)!)
    sx, sy, sz = PILOT_EYE[0], 1.380, PILOT_EYE[2]
    c.rod("Revi C12D rear support strut", (0.0, 1.485, 0.544), (sx, sy + 0.014, sz - 0.068), 0.009, "frame", 10)
    sculpted_reflector_sight(c, "Revi C12D", sx, sy, sz, 1.485, 0.544, "Sight", "zinc", "leather", body_drop=0.055)


# ---------------------------------------------------------------------------
# 4. Port Twin-Throttle/Trim/Flap Console & Starboard Gear/Weapons/Radio Console
# ---------------------------------------------------------------------------


def build_consoles(c: Hs129ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # --- PORT CONSOLE (Twin Throttle, Prop Pitch, Elevator/Rudder Trim Wheels, Flap Lever) ---
    ox_l = min(hull_outer_x(yy, zz, hull_bvh) for yy in (0.72, 1.00, 1.28) for zz in (0.28, 0.38)) - 0.026
    px = -ox_l + 0.044

    c.box("Port throttle console", (px, 1.120, 0.300), (0.076, 0.380, 0.082), "frame", 0.006)
    c.box("Throttle slotted deck", (px + 0.010, 1.140, 0.344), (0.048, 0.200, 0.010), "steel", 0.002)
    c.placard_side("Power", px + 0.040, 1.120, 0.305, 0.132, 0.132 / 4.2, normal_x=1.0)

    # Twin-engine paired throttle lever (both left & right Gnome-Rhone 14M handles linked cleanly)
    thr_s = len(c.group.objects)
    c.rod("Throttle lever arm L", (px - 0.002, 1.160, 0.348), (px + 0.008, 1.185, 0.425), 0.0050, "steel", 10)
    c.rod("Throttle lever arm R", (px + 0.014, 1.160, 0.348), (px + 0.024, 1.185, 0.425), 0.0050, "steel", 10)
    c.rod("Throttle grip L", (px - 0.010, 1.185, 0.430), (px + 0.014, 1.185, 0.430), 0.011, "black", 14)
    c.rod("Throttle grip R", (px + 0.016, 1.185, 0.430), (px + 0.040, 1.185, 0.430), 0.011, "black", 14)
    c.animated_specs.append(("ThrottleLever", list(c.group.objects)[thr_s:], (px + 0.006, 1.160, 0.348), None))

    # Electric Ratier prop pitch lever
    prp_s = len(c.group.objects)
    c.rod("Propeller pitch arm", (px + 0.024, 1.090, 0.348), (px + 0.032, 1.100, 0.412), 0.0045, "steel", 10)
    c.disk("Propeller pitch knob", (px + 0.034, 1.100, 0.418), 0.010, 0.009, "blue", 14, (1, 0, 0))
    c.animated_specs.append(("PropLever", list(c.group.objects)[prp_s:], (px + 0.024, 1.090, 0.348), None))

    # Port trim handwheels (ElevatorTrimWheel + RudderTrimWheel) & FlapLever aft of throttle quadrant
    for anim_name, wy, wz, rad, mat_stripe, label in (
        ("ElevatorTrimWheel", 0.855, 0.305, 0.058, "red", "Trim"),
        ("RudderTrimWheel", 0.725, 0.300, 0.048, "yellow", "Flap"),
    ):
        wx = -ox_l + 0.064
        ws = len(c.group.objects)
        knurled_handwheel(c, f"{label} handwheel", (wx, wy, wz), (1, 0, 0), radius=rad, rim_r=0.0065,
                          mat_key="black", teeth=24, spokes=4, spoke_mat="steel", hub_r=0.012, hub_len=0.012)
        c.disk(f"{label} hub cap", (wx + 0.009, wy, wz), 0.010, 0.005, mat_stripe, 14, (1, 0, 0))
        c.animated_specs.append((anim_name, list(c.group.objects)[ws:], (wx, wy, wz), None))
        c.placard_side(label, -ox_l + 0.018, wy, wz + 0.085, 0.096, 0.096 / (4.2 if label == "Trim" else 3.6), normal_x=1.0)

    # Hydraulic Flap selector lever on forward port sill
    flp_s = len(c.group.objects)
    c.rod("Flap lever arm", (px + 0.016, 1.250, 0.348), (px + 0.024, 1.265, 0.412), 0.0045, "steel", 10)
    c.disk("Flap lever knob", (px + 0.026, 1.265, 0.418), 0.010, 0.009, "yellow", 14, (1, 0, 0))
    c.animated_specs.append(("FlapLever", list(c.group.objects)[flp_s:], (px + 0.016, 1.250, 0.348), None))

    # --- STARBOARD CONSOLE (Gear Lever, MK 103 / Weapons Circuit Breakers, FuG 16Z Radio, O2) ---
    ox_r = min(hull_outer_x(yy, zz, hull_bvh) for yy in (0.72, 1.00, 1.28) for zz in (0.28, 0.38)) - 0.026
    rx = ox_r - 0.044

    # Retractable Undercarriage Selector Lever (GearLever) on forward starboard console
    c.box("Gear selector quadrant", (rx, 1.210, 0.310), (0.068, 0.165, 0.072), "frame", 0.005)
    gr_s = len(c.group.objects)
    c.rod("Gear lever arm", (rx - 0.010, 1.220, 0.348), (rx - 0.020, 1.240, 0.422), 0.0055, "steel", 10)
    c.disk("Gear lever knob", (rx - 0.022, 1.242, 0.428), 0.013, 0.011, "red", 16, (1, 0, 0))
    c.animated_specs.append(("GearLever", list(c.group.objects)[gr_s:], (rx - 0.010, 1.220, 0.348), None))

    # Weapons & Electrical Circuit Breaker Box (MK 103 / MG 151 / MG 17 / ETC)
    c.box("Bordnetz weapons breaker box", (rx + 0.008, 0.990, 0.330), (0.052, 0.220, 0.105), "black", 0.005)
    c.placard_side("Electrical", rx - 0.020, 0.990, 0.364, 0.155, 0.155 / 4.4, normal_x=-1.0)
    for k in range(7):
        c.disk("Breaker button", (rx - 0.022, 0.915 + k * 0.025, 0.310), 0.0046, 0.006, "red" if k == 0 else "ink", 10, (1, 0, 0))

    # FuG 16Z Radio Control Box & Oxygen Regulator
    c.box("FuG 16Z radio box", (rx + 0.008, 0.760, 0.325), (0.054, 0.165, 0.088), "frame", 0.005)
    c.placard_side("Radio", rx - 0.022, 0.760, 0.352, 0.120, 0.120 / 4.2, normal_x=-1.0)
    for ry in (0.720, 0.760, 0.800):
        c.disk("Radio tuning knob", (rx - 0.026, ry, 0.312), 0.010, 0.009, "black", 14, (1, 0, 0))

    c.box("Hoehenatemgeraet O2 box", (rx + 0.008, 0.610, 0.340), (0.050, 0.105, 0.078), "blue", 0.004)
    c.oriented_dial("Oxygen", (rx - 0.020, 0.610, 0.342), PILOT_EYE, 0.018, "Oxygen", code_mat="blue")
    c.placard_side("OxygenValve", rx - 0.018, 0.610, 0.394, 0.095, 0.095 / 3.4, normal_x=-1.0)
    corrugated_hose(c, "Oxygen hose", [
        (rx - 0.020, 0.610, 0.295), (rx - 0.026, 0.720, 0.245), (rx - 0.022, 0.860, 0.225),
    ], 0.0075, "rubber")


# ---------------------------------------------------------------------------
# 5. Shadow Proxies & Entry Point
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Hs129ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    rings = []
    for yf in (0.50, 0.82, 1.15, 1.47):
        ox = hull_outer_x(yf, 0.42, hull_bvh) - 0.022
        rings.append([(ox, yf, 0.54), (ox * 1.10, yf, FLOOR_Z), (-ox * 1.10, yf, FLOOR_Z), (-ox, yf, 0.54)])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.27, 0.29), (0.27, 0.29), (0.25, 0.51), (0.0, 0.54), (-0.25, 0.51),
    ], PANEL_Y + 0.010, 0.010, "frame", 0.0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.34, FLOOR_Z), (0.34, FLOOR_Z), (0.29, 0.54), (0.17, 0.88), (-0.17, 0.88), (-0.29, 0.54),
    ], AFT_BULKHEAD_Y + 0.010, 0.010, "frame", 0.0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="hs129_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "hs129_cockpit_atlas.png")
        subprocess.run(["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path], check=True)
        surface_maps = {
            key: (str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png"))
            for key in ("crinkle", "metal", "rlm02", "leather", "rubber")
        }
        c = Hs129ShowcaseCockpit(atlas_path, surface_maps)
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
        generate_hs129_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/hs129/model/hs129_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/hs129/model/hs129_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
