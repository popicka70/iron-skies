"""Build the showcase Junkers Ju 87 D-5 Stuka hero 3D cockpit (single Jumo 211J-1).

Fitted directly to ``ju87d_lod0.glb`` (``FuselageFront``, ``FuselageCenter``,
``FuselageRear``, ``Canopy``, ``CanopyHoodGlass``, ``CanopyHoodFrame``):
- Long framed Stuka greenhouse canopy (``ArmourPane`` 50 mm flat Panzerglas,
  ``QuarterPanes``, ``HoodPane``) with RLM 66 U-channel bows and starboard
  60/70/80 deg dive-angle reference bars.
- Coaming-mounted ``Revi C/12D`` reflector dive-gunsight (``ReflectorPane``
  centered on hero pilot eye ``(0.0, -0.450, 0.935)`` with 119 mm clearance
  behind ``ArmourPane`` and unobstructed -10.3 deg over-nose view).
- Ventral ``Bodenfenster`` dive-sight floor window framing between the rudder
  pedals with sliding armoured shutter frame.
- Luftwaffe RLM 66 Jumo 211J instrument panel (``Hauptgeraetetafel`` + shock-
  mounted ``Blindflugtafel``), 2048x2048 7x7 dial & placard atlas, recessed
  color-coded bezels, and direct-mesh animated ``ControlColumn`` (KG 13B with
  red B-Knopf), ``RudderPedalLeft/Right``, ``ThrottleLever``, ``PropLever``,
  ``ElevatorTrimWheel``, ``FlapLever``, plus dedicated Stuka dive-brake lever
  (``Sturzflugbremse``) and ``ZSK 244`` bomb-selector box.
- Aft armored pilot seat, heavy roll-over turnover pylon (``Ueberschlagbuegel``),
  and rear B-Stand gunner partition with FuG 16 radio rack.
- Fixed undercarriage fit (``Fit.Ju87`` in ``FighterCockpit.cs``): no fake
  retractable gear lamps or gear lever.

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
        letterbox_square,
        pilot_eye_blender,
        placard_uv_corners,
        set_card_uvs,
        unregistered_atlas_objects,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from build_bf109_cockpit import (  # noqa: F401, E402
        bezel_code_ring,
        cable_loom,
        corrugated_hose,
        knurled_handwheel,
        rounded_strut,
        smooth_path,
        sweep_closed,
    )
    from cockpit_primitives import (  # noqa: F401, E402
        GLAZED_LUFTWAFFE_BEZEL_CODE,
        build_recessed_bezel,
        sculpted_reflector_sight,
    )


# ---------------------------------------------------------------------------
# Authoritative Junkers Ju 87 D-5 Cockpit Coordinates (Blender Frame)
# +X starboard, +Y nose/forward, +Z up. Origin at CoG.
# Godot hero eye datum = (0.0, 0.935, +0.450).
# ---------------------------------------------------------------------------

PILOT_EYE = (0.0, -0.450, 0.935)
FLOOR_Z = 0.085
PANEL_Y = 0.258
BLIND_Y = 0.243
AFT_BULKHEAD_Y = -1.060

# Flat 50 mm Panzerglas windscreen bounds (snapped strictly to exterior Canopy front facet, ~39.5 deg rake)
ARMOUR_Y_BOT = 0.295
ARMOUR_Z_BOT = 0.792
ARMOUR_Y_TOP = 0.145
ARMOUR_Z_TOP = 0.974
ARMOUR_HALF_W_BOT = 0.155
ARMOUR_HALF_W_TOP = 0.155

# Hood split station matching exterior Bow 2 (Y = -0.135)
HOOD_FRONT_Y = -0.135

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "ju87d"
ART_PX = 512

# Synced 1:1 with FighterCockpit.cs Fit.Ju87 (Luftwaffe 100-750 km/h, 0.6-1.8 ata, 5-35 x100 rpm)
GER_SPEED_MARKS = (100, 150, 200, 300, 400, 500, 600, 700, 750)
GER_SPEED_ANGLES = (-144, -132, -110, -60, -8, 44, 94, 132, 150)
GER_CLIMB_MARKS = (30, 20, 10, 5, 0, 5, 10, 20, 30)
GER_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

JU87_DIALS: dict[str, tuple] = {
    "Airspeed": ("FAHRT", "km/h", GER_SPEED_MARKS, GER_SPEED_ANGLES, 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("STEIGT/SINKT", "m/s", GER_CLIMB_MARKS, GER_CLIMB_ANGLES, 2),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("TOCHTERKOMPASS", "FÜHRER", (), (), 1),
    "TurnSlip": ("WENDEZEIGER", "L             R", (), (), 1),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "Rpm": ("DREHZAHL", "U/min ×100", (5, 10, 15, 20, 25, 30, 35), tuple(range(-135, 136, 45)), 5),
    "Boost": ("LADEDRUCK", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"), tuple(range(-135, 136, 45)), 4),
    "Coolant": ("KÜHLSTOFF", "°C", (40, 60, 80, 100, 120, 140), tuple(range(-135, 136, 54)), 4),
    "OilTemp": ("SCHMIERSTOFF", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "Fuel": ("KRAFTSTOFF", "Liter ×100", (0, 2, 4, 6, 8), (-135, -67.5, 0, 67.5, 135), 4),
    "Pressure": ("ÖL / KRAFTST.", "kg/cm²", (0, 3, 6, 9, 12), (-135, -67.5, 0, 67.5, 135), 3),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "ElAlt": ("KONTAKTHÖHE", "m (ABFANG)", (0, 200, 400, 600, 800, 1000), tuple(-135 + 270 * i / 5 for i in range(6)), 4),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "OxygenFlow": ("O₂-WÄCHTER", "ATEM", (), (), 1),
}

JU87_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(94, 150, (202, 46, 36))],  # Vne 600 km/h red arc
    "Rpm": [(-45, 45, (64, 156, 74)), (45, 90, (210, 166, 52)), (90, 135, (202, 46, 36))],
    "Boost": [(20, 55, (210, 166, 52)), (55, 135, (202, 46, 36))],
    "Coolant": [(-27, 48, (64, 156, 74)), (48, 81, (210, 166, 52)), (81, 135, (202, 46, 36))],
    "OilTemp": [(68, 95, (210, 166, 52)), (95, 135, (202, 46, 36))],
    "Fuel": [(-135, -88, (202, 46, 36))],
    "Oxygen": [(-135, -80, (202, 46, 36)), (-45, 135, (56, 138, 188))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234", "Altitude": "Fl.22320", "Climb": "Fl.22382", "ElAlt": "Fl.22416",
    "Rpm": "Fl.22266", "Boost": "Fl.22371", "Coolant": "Fl.20342", "OilTemp": "Fl.20345",
    "Fuel": "Fl.20723", "Pressure": "Fl.20512", "Oxygen": "Fl.30420",
}

JU87_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Sight": ("REVI C/12 D  Fl.52950", "STURZFLUG-REFLEXVISIER", 3.2, "dark"),
    "DiveBrake": ("STURZFLUGBREMSE", "EIN · AUS · ABFANGAUTOM.", 4.6, "red"),
    "BombBox": ("ZSK 244 / ETC 500", "m.V. · o.V. · STURZ · NOTWURF", 4.4, "dark"),
    "Power": ("JUMO 211 J LEISTUNGSHEBEL", "GAS · DREHZAHL · KÜHLER", 4.0, "dark"),
    "Trim": ("HÖHENTRIMM", "KOPF  /  SCHWANZ", 3.8, "dark"),
    "Flap": ("LANDEKLAPPEN", "EIN  ·  START  ·  AUS", 3.8, "dark"),
    "Electrical": ("BORDNETZ  E 35", "BOMBEN · FUNK · LICHT · SIRENE", 4.8, "dark"),
    "Radio": ("FuG 16 ZY", "FERN · NAH · B-STAND", 4.6, "dark"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF AUF / ZU", 3.6, "blue"),
    "Warning": ("ACHTUNG — Vmax 600 km/h", "JUMO 211 J-1 · STURZBREMSEN EIN!", 5.2, "yellow"),
    "FloorSight": ("BODENFENSTER", "ZIELSUCHSCHACHT AUF / ZU", 4.0, "dark"),
    "Reststand": ("RESTSTAND", "10 MIN FLUGZEIT", 3.4, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(JU87_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(JU87_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS


def _load_pil_font(size: int):
    from cockpit_card_audit import load_font
    return load_font(size)


def generate_ju87_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 Luftwaffe Ju 87 D-5 dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 26))
    fonts = {s: _load_pil_font(s) for s in (16, 20, 24, 28, 32, 36, 42, 48, 60)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(JU87_DIALS.items()):
        rng = random.Random(idx * 131 + 37)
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
        ink = (234, 228, 184)
        muted = (164, 162, 138)
        label, unit, marks, angles, divisions = spec
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 60), width=2)

        for a0, a1, col in JU87_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=9)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            fsize = 36 if len(marks) <= 9 else 28
            draw.text(dial_pt(angle, 156), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 198 if is_half else 207
                        draw.line((dial_pt(sub, 223), dial_pt(sub, r_in)),
                                  fill=ink if is_half else muted, width=4 if is_half else 3)

        if name == "TurnSlip":
            draw.arc((c - 170, c - 60, c + 170, c + 240), 215, 325, fill=ink, width=5)
            draw.line((c - 22, c + 105, c - 22, c + 135), fill=ink, width=5)
            draw.line((c + 22, c + 105, c + 22, c + 135), fill=ink, width=5)
        elif name == "Direction":
            for ang_d in range(0, 360, 30):
                draw.line((dial_pt(ang_d, 215), dial_pt(ang_d, 185)), fill=ink, width=5)
            draw.polygon([(c, c - 140), (c - 18, c - 80), (c + 18, c - 80)], fill=(214, 188, 66))

        if label:
            draw.text((c, c - 68), label, font=fonts[24], fill=ink, anchor="mm")
        if unit:
            draw.text((c, c + 68), unit, font=fonts[20], fill=muted, anchor="mm")
        if name in FL_CODES:
            draw.text((c, c + 104), FL_CODES[name], font=fonts[16], fill=(120, 124, 118), anchor="mm")

        paste_tile(ATLAS_SLOTS[name], tile)

    def letterbox_square(img, size: int, bg=(24, 26, 28)):
        w, h = img.size
        scale = min(size / max(w, 1), size / max(h, 1))
        nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        resized = img.resize((nw, nh), Image.Resampling.LANCZOS) if (nw != w or nh != h) else img
        sq = Image.new("RGB", (size, size), bg)
        sq.paste(resized, ((size - nw) // 2, (size - nh) // 2))
        return sq

    for name, (line1, line2, aspect, style) in JU87_PLACARDS.items():
        bg = {"dark": (24, 26, 28), "red": (132, 28, 24), "yellow": (196, 158, 34), "blue": (32, 74, 122)}[style]
        fg = (22, 22, 22) if style == "yellow" else (234, 230, 214)
        bw = ART_PX
        bh = max(48, int(round(ART_PX / aspect)))
        band = Image.new("RGB", (bw, bh), bg)
        bd = ImageDraw.Draw(band)
        bd.rectangle((4, 4, bw - 5, bh - 5), outline=fg, width=3)
        f1 = _load_pil_font(max(16, min(36, int(bh * 0.34))))
        f2 = _load_pil_font(max(14, min(26, int(bh * 0.24))))
        bd.text((bw * 0.5, bh * 0.34), line1, font=f1, fill=fg, anchor="mm")
        bd.text((bw * 0.5, bh * 0.72), line2, font=f2, fill=fg, anchor="mm")
        tile = letterbox_square(band, ART_PX, bg=bg)
        paste_tile(ATLAS_SLOTS[name], tile)

    atlas.save(path, optimize=True)


def generate_surface_maps(out_dir: Path) -> None:
    """Synthesize procedural RLM 66 crackle, painted metal, RLM 02, leather & rubber PBR tiles."""
    import numpy as np
    from PIL import Image, ImageFilter

    sz = 512
    rng = np.random.default_rng(8705)
    specs = {
        "crinkle": ((46, 50, 52), 0.74, 0.08, 12.0, 2.2),
        "metal": ((62, 67, 68), 0.52, 0.24, 6.0, 1.1),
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
# Exterior BVH Extraction (fitted strictly to ju87d_lod0.glb)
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
    return 0.34 if z > 0.68 else 0.42


def hull_top_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y, 1.80)), Vector((0.0, 0.0, -1.0)), 1.60)
    if hit is not None and hit.z > 0.40:
        return float(hit.z)
    return 1.13


def hull_bot_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y, -1.20)), Vector((0.0, 0.0, 1.0)), 1.60)
    if hit is not None and hit.z < 0.50:
        return float(hit.z)
    return -0.60


def clamp_inside(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.022) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = hull_outer_x(y, z, hull_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    tz = hull_top_z(x, y, hull_bvh)
    if z > tz - margin:
        z = tz - margin
    return (x, y, z)


# ---------------------------------------------------------------------------
# Ju 87 D-5 Showcase Cockpit Builder Context
# ---------------------------------------------------------------------------


class Ju87ShowcaseCockpit:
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
            "panel": image_material("Ju87Rlm66Crackle", cr_a, cr_n, uv_scale=4.2, orm_path=cr_o),
            "subpanel": image_material("Ju87Rlm66Board", cr_a, cr_n, uv_scale=4.2, orm_path=cr_o),
            "blind": image_material("Ju87BlindCrackle", cr_a, cr_n, uv_scale=4.8, orm_path=cr_o),
            "paint": image_material("Ju87Rlm66Paint", mt_a, mt_n, uv_scale=2.6, orm_path=mt_o),
            "frame": material("Ju87Rlm66Frame", (.048, .052, .054), .58, .18),
            "flange": material("Ju87Rlm66Flange", (.034, .036, .038), .52, .22),
            "rlm02": image_material("Ju87Rlm02Interior", r2_a, r2_n, uv_scale=3.0, orm_path=r2_o),
            "alloy": material("Ju87Alloy", (.34, .35, .34), .32, .85),
            "steel": material("Ju87Steel", (.20, .21, .21), .36, .80),
            "zinc": material("Ju87Zinc", (.28, .29, .28), .40, .75),
            "fastener": material("Ju87Fastener", (.30, .31, .30), .38, .78),
            "black": material("Ju87Black", (.025, .026, .028), .62, .12),
            "leather": image_material("Ju87Leather", lt_a, lt_n, uv_scale=3.2, orm_path=lt_o),
            "rubber": image_material("Ju87Rubber", rb_a, rb_n, uv_scale=4.0, orm_path=rb_o),
            "ink": material("Ju87LumeInk", (.92, .90, .72), .45, .0),
            "red": material("Ju87Red", (.72, .12, .10), .42, .05),
            "yellow": material("Ju87Yellow", (.82, .64, .12), .45, .05),
            "blue": material("Ju87Blue", (.12, .36, .66), .45, .05),
            "green": material("Ju87Green", (.18, .58, .26), .45, .05),
            "oxide": material("Ju87Oxide", (.48, .24, .12), .55, .08),
            "brass": material("Ju87Brass", (.68, .52, .20), .30, .86),
            "glass": material("Ju87Glass", (.74, .84, .88), .06, .0, alpha=0.18),
            "optic": material("Ju87Optic", (.05, .08, .12), .05, .0, alpha=0.85),
            "refl_edge": material("Ju87ReflEdge", (.24, .62, .52), .08, .05),
            "sun_filter": material("Ju87SunFilter", (.38, .24, .08), .08, .0, alpha=0.45),
            "horizon": material("Ju87HorizonMat", (.12, .20, .34), .30, .05),
            "dial": image_material("Ju87DialAtlas", atlas_path, roughness=0.42, metallic=0.02),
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

    def swept_section(self, name: str, pts, prof, inward_fn, mat_key: str, split_deg: float = 30.0,
                      flange_mat: str | None = None, flange_edges=()):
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

    def needle(self, name: str, xyz, r: float, width: float = 0.0014):
        outline = [(-width, -0.22 * r), (width, -0.22 * r), (width, 0.54 * r), (0.0, 0.93 * r), (-width, 0.54 * r)]
        obj = self.card(name, [(x, 0.0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def placard_front(self, tile: str, cx: float, cy: float, cz: float, w: float, h: float):
        hw, hh = 0.5 * w, 0.5 * h
        # Facing -Y toward pilot eye
        verts = [(cx - hw, cy, cz - hh), (cx + hw, cy, cz - hh), (cx + hw, cy, cz + hh), (cx - hw, cy, cz + hh)]
        aspect = JU87_PLACARDS[tile][2]
        uvs = [self.uv(tile, u, v) for u, v in placard_uv_corners(aspect)]
        obj = self.card(f"Placard {tile}", verts, [(0, 1, 2, 3)], "dial", uv_fn=lambda i: uvs[i])
        self.atlas_objects.add(obj)
        self.cards.add(obj, facing="eye")
        return obj

    def placard_side(self, tile: str, cx: float, cy: float, cz: float, w: float, h: float, normal_x: float = 1.0):
        hw, hh = 0.5 * w, 0.5 * h
        if normal_x > 0.0:
            # Port wall facing +X toward pilot: u increases forward (+Y = pilot's right), v increases up (+Z)
            verts = [(cx, cy - hw, cz - hh), (cx, cy + hw, cz - hh), (cx, cy + hw, cz + hh), (cx, cy - hw, cz + hh)]
        else:
            # Starboard wall facing -X toward pilot: u increases aft (-Y = pilot's right), v increases up (+Z)
            verts = [(cx, cy + hw, cz - hh), (cx, cy - hw, cz - hh), (cx, cy - hw, cz + hh), (cx, cy + hw, cz + hh)]
        aspect = JU87_PLACARDS[tile][2]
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
        # Bezel ring & backing
        self.disk(f"{name} housing", tuple(p - to_eye * 0.010), radius + 0.004, 0.018, "frame", 20, tuple(to_eye))
        if code_mat:
            self.disk(f"{name} bezel ring", tuple(p + to_eye * 0.001), radius + 0.003, 0.003, code_mat, 20, tuple(to_eye))
        cov_v = [tuple(p + to_eye * 0.002 + (right * math.cos(math.tau * i / n) + up * math.sin(math.tau * i / n)) * (radius * 0.96)) for i in range(n)]
        self.covers.append(self.card(f"{name} glass", cov_v, [tuple(range(n))], "glass"))
        return obj

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Ju87DialAtlas"), -1)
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
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "Ju87DialAtlas"), -1)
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
            print(f"[ju87d-cockpit] ReflectorPane offset: dx={abs(ctr.x - PILOT_EYE[0])*1000:.2f} mm, dz={abs(ctr.z - PILOT_EYE[2])*1000:.2f} mm")

        penetrations, max_pen_mm, worst = 0, 0.0, ""
        for obj in self.group.objects:
            if obj.type != "MESH":
                continue
            if obj.name.startswith(("CabinShadow", "HoodPane", "ArmourPane", "QuarterPanes", "Reflector", "Greenhouse")):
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
        print(f"[ju87d-cockpit] Exterior skin penetration audit: {penetrations} verts (max={max_pen_mm:.2f} mm {worst})")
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
        print(f"[ju87d-cockpit] Exported {triangles:,} tris -> {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# 1. Cabin Tub, Ventral Bodenfenster Floor Window, Seat, Turnover Pylon & Controls
# ---------------------------------------------------------------------------


def build_cabin(c: Ju87ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # Inner sidewall liner skin hugging exterior FuselageCenter (Y = -1.07 .. +0.28)
    for side in (-1, 1):
        rings = []
        for y in (-1.068, -0.75, -0.45, -0.15, 0.12, 0.278):
            row = []
            for z in (FLOOR_Z - 0.024, 0.24, 0.46, 0.678):
                ox = hull_outer_x(y, min(0.665, z), hull_bvh) - 0.020
                row.append((side * ox, y, z))
            rings.append(row)
        c.skin(f"Cabin sidewall liner {'R' if side > 0 else 'L'}", rings if side > 0 else [list(reversed(r)) for r in rings],
               "paint", thickness=0.008, smooth=False)

    # Structural floor pans framing the ventral Bodenfenster dive-sight window (X in [-0.125, +0.125], Y in [-0.04, +0.25])
    # Aft floor deck under pilot seat (Y = -1.065 .. -0.04)
    c.box("Pilot aft floor deck", (0.0, -0.550, FLOOR_Z - 0.012), (0.76, 1.03, 0.024), "rlm02", 0.003)
    # Port & starboard footwell floor planks straddling the ventral dive-sight floor window (flush to firewall Y=0.285)
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        c.box(f"Footwell floor plank {sfx}", (side * 0.255, 0.125, FLOOR_Z - 0.012), (0.26, 0.34, 0.024), "rlm02", 0.003)
    # Recessed ventral Bodenfenster dive-sight window frame, shutter guide rails & floor glazing
    c.box("Bodenfenster frame L", (-0.132, 0.105, FLOOR_Z + 0.004), (0.018, 0.30, 0.024), "frame", 0.003)
    c.box("Bodenfenster frame R", (0.132, 0.105, FLOOR_Z + 0.004), (0.018, 0.30, 0.024), "frame", 0.003)
    c.box("Bodenfenster frame aft", (0.0, -0.042, FLOOR_Z + 0.004), (0.280, 0.020, 0.024), "frame", 0.003)
    c.box("Bodenfenster frame fwd", (0.0, 0.250, FLOOR_Z + 0.004), (0.280, 0.020, 0.024), "frame", 0.003)
    # Crosshair optical reticle bars inside the floor dive window
    c.rod("Bodenfenster grid bar Y", (0.0, -0.032, FLOOR_Z + 0.002), (0.0, 0.240, FLOOR_Z + 0.002), 0.003, "steel", 8)
    c.rod("Bodenfenster grid bar X", (-0.122, 0.105, FLOOR_Z + 0.002), (0.122, 0.105, FLOOR_Z + 0.002), 0.003, "steel", 8)
    # Recessed dark optical floor well overlapping Bodenfenster frame walls & firewall (zero gap!)
    c.box("Bodenfenster optical well", (0.0, 0.120, FLOOR_Z - 0.014), (0.300, 0.325, 0.028), "black", 0.001)
    c.placard_front("FloorSight", 0.0, -0.054, FLOOR_Z + 0.026, 0.112, 0.112 / 4.0)

    # Forward firewall bulkhead (Y = +0.270, sealing floor pan up to windscreen foot coaming)
    c.plate("Forward firewall bulkhead", [
        (-0.38, FLOOR_Z - 0.028), (0.38, FLOOR_Z - 0.028), (0.38, 0.45), (0.31, 0.72), (0.18, 0.804), (0.0, 0.808), (-0.18, 0.804), (-0.31, 0.72), (-0.38, 0.45),
    ], 0.270, 0.014, "rlm02", 0.003)

    # Aft Rear-Gunner Partition Bulkhead (Y = AFT_BULKHEAD_Y = -1.060) & Heavy Roll-Over Pylon (Ueberschlagbuegel)
    aft_sb = [(hull_outer_x(AFT_BULKHEAD_Y, z, hull_bvh) - 0.018, z) for z in (FLOOR_Z - 0.024, 0.24, 0.46, 0.62, 0.71, 0.785)]
    c.plate("Rear gunner partition bulkhead", [(-x, z) for x, z in reversed(aft_sb)] + aft_sb, AFT_BULKHEAD_Y, 0.016, "frame", 0.004)
    # Heavy tubular inverted-U crash turnover pylon anchored cleanly inside Rear gunner partition bulkhead
    c.rod("Rollover pylon L", (-0.28, AFT_BULKHEAD_Y + 0.008, 0.52), (-0.145, AFT_BULKHEAD_Y + 0.06, 0.985), 0.022, "frame", 14)
    c.rod("Rollover pylon R", (0.28, AFT_BULKHEAD_Y + 0.008, 0.52), (0.145, AFT_BULKHEAD_Y + 0.06, 0.985), 0.022, "frame", 14)
    c.rod("Rollover pylon crown", (-0.145, AFT_BULKHEAD_Y + 0.06, 0.985), (0.145, AFT_BULKHEAD_Y + 0.06, 0.985), 0.022, "frame", 14)
    c.rod("Rollover pylon brace", (0.0, AFT_BULKHEAD_Y + 0.06, 0.985), (0.0, AFT_BULKHEAD_Y + 0.008, 0.54), 0.018, "frame", 12)
    # Armored pilot headrest plate mounted to turnover pylon
    c.box("Armored headrest plate", (0.0, -0.780, 0.905), (0.24, 0.022, 0.165), "frame", 0.005)
    c.box("Headrest leather pad", (0.0, -0.766, 0.905), (0.20, 0.018, 0.130), "leather", 0.006)
    c.rod("Headrest strut L", (-0.09, -0.790, 0.88), (-0.16, AFT_BULKHEAD_Y + 0.06, 0.92), 0.012, "steel", 10)
    c.rod("Headrest strut R", (0.09, -0.790, 0.88), (0.16, AFT_BULKHEAD_Y + 0.06, 0.92), 0.012, "steel", 10)

    # Armored pilot bucket seat & cushions (Y = -0.78..-0.40, Z = 0.22..0.76)
    c.box("Seat pan", (0.0, -0.58, 0.24), (0.44, 0.40, 0.030), "frame", 0.006)
    c.box("Seat cushion", (0.0, -0.57, 0.272), (0.40, 0.36, 0.042), "leather", 0.012)
    c.box("Seat armored backrest", (0.0, -0.775, 0.54), (0.43, 0.028, 0.54), "frame", 0.006, rotation=(math.radians(-8), 0, 0))
    c.box("Seat backrest cushion", (0.0, -0.752, 0.54), (0.37, 0.026, 0.44), "leather", 0.010, rotation=(math.radians(-8), 0, 0))
    for side in (-1.0, 1.0):
        c.box(f"Seat side bolster {'R' if side > 0 else 'L'}", (side * 0.215, -0.58, 0.34), (0.024, 0.38, 0.18), "frame", 0.004)
        c.rod(f"Seat rail {'R' if side > 0 else 'L'}", (side * 0.18, -0.74, FLOOR_Z), (side * 0.18, -0.74, 0.24), 0.014, "steel", 10)
        c.rod(f"Seat strut fwd {'R' if side > 0 else 'L'}", (side * 0.18, -0.42, FLOOR_Z), (side * 0.18, -0.42, 0.24), 0.014, "steel", 10)

    # Animated ControlColumn (KG 13B stick + red dive-bomb release button B-Knopf, aft of Bodenfenster)
    col_pivot = (0.0, -0.175, FLOOR_Z + 0.015)
    c.box("Stick floor housing", (0.0, -0.175, FLOOR_Z + 0.025), (0.085, 0.095, 0.050), "frame", 0.008)
    col_s = len(c.group.objects)
    c.rod("Stick lower shaft", col_pivot, (0.0, -0.195, 0.42), 0.016, "frame", 14)
    c.rod("Stick upper shaft", (0.0, -0.195, 0.42), (0.0, -0.220, 0.565), 0.015, "steel", 14)
    c.box("KG13B grip head", (0.0, -0.222, 0.585), (0.044, 0.052, 0.072), "black", 0.010)
    c.disk("KG13B bomb button", (0.0, -0.250, 0.610), 0.009, 0.012, "red", 12, (0, 1, 0))
    c.box("KG13B cannon trigger", (0.0, -0.192, 0.580), (0.016, 0.024, 0.032), "alloy", 0.003)
    c.animated_specs.append(("ControlColumn", list(c.group.objects)[col_s:], col_pivot, None))

    # Animated RudderPedalLeft & RudderPedalRight straddling the ventral floor window
    for side, pname in ((-1.0, "RudderPedalLeft"), (1.0, "RudderPedalRight")):
        px = side * 0.205
        ped_piv = (px, 0.155, 0.295)
        c.rod(f"Pedal hanger bar {pname}", (px - 0.025, 0.155, 0.295), (px + 0.025, 0.155, 0.295), 0.010, "steel", 10)
        ps = len(c.group.objects)
        c.rod(f"Pedal arm {pname}", ped_piv, (px, 0.140, 0.170), 0.009, "steel", 10)
        c.box(f"Pedal plate {pname}", (px, 0.135, 0.165), (0.088, 0.014, 0.125), "alloy", 0.003)
        c.box(f"Pedal toe strap {pname}", (px, 0.120, 0.210), (0.094, 0.028, 0.020), "leather", 0.003)
        c.animated_specs.append((pname, list(c.group.objects)[ps:], ped_piv, None))


# ---------------------------------------------------------------------------
# 2. Framed Stuka Greenhouse Canopy (ArmourPane, QuarterPanes, HoodPane)
# ---------------------------------------------------------------------------


def build_canopy(c: Ju87ShowcaseCockpit, ext: dict) -> None:
    canopy_bvh = ext["canopy_bvh"]

    def snap_canopy(pt: tuple[float, float, float], inset: float = 0.0022) -> tuple[float, float, float]:
        p = Vector(pt)
        hit, _, _, _ = canopy_bvh.find_nearest(p)
        if hit is None:
            return pt
        inward = Vector((0.0, hit.y, 0.68)) - hit
        if inward.length > 1e-5:
            hit = hit + inward.normalized() * inset
        return (float(hit.x), float(hit.y), float(hit.z))

    def mirror_x(p: tuple[float, float, float]) -> tuple[float, float, float]:
        return (-p[0], p[1], p[2])

    # 1. Flat ArmourPane (4 vertices, strictly planar, snapped within ~2 mm of exterior Canopy front pane!)
    af_r_raw = snap_canopy((ARMOUR_HALF_W_BOT, ARMOUR_Y_BOT, ARMOUR_Z_BOT), inset=0.0020)
    at_r_raw = snap_canopy((ARMOUR_HALF_W_TOP, ARMOUR_Y_TOP, ARMOUR_Z_TOP), inset=0.0020)
    af_r = (ARMOUR_HALF_W_BOT, af_r_raw[1], af_r_raw[2])
    af_l = mirror_x(af_r)
    at_r = (ARMOUR_HALF_W_TOP, at_r_raw[1], at_r_raw[2])
    at_l = mirror_x(at_r)
    at_c_raw = snap_canopy((0.0, at_r[1], at_r[2] + 0.015), inset=0.0020)
    at_c = (0.0, at_c_raw[1], at_c_raw[2])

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

    # 2. QuarterPanes (port & starboard windscreen cheeks sharing ArmourPane side posts & HoodPane front station!)
    cf_r = snap_canopy((0.295, af_r[1] - 0.025, 0.720), inset=0.0022)
    cf_l = mirror_x(cf_r)
    qf_r = snap_canopy((0.330, at_r[1], 0.700), inset=0.0022)
    qf_l = mirror_x(qf_r)

    qv = [af_l, at_l, qf_l, cf_l, af_r, at_r, qf_r, cf_r]
    qf = [
        (0, 1, 2, 3),  # port windscreen quarter cheek
        (4, 7, 6, 5),  # starboard windscreen quarter cheek
    ]
    q_obj = c.mesh("QuarterPanes", qv, qf, "glass", smooth=False, split_deg=45.0)
    bm = bmesh.new()
    bm.from_mesh(q_obj.data)
    for f in bm.faces:
        ce = f.calc_center_median()
        out = Vector((ce.x, 0.25, max(0.15, ce.z - 0.70)))
        if f.normal.dot(out) < 0.0:
            f.normal_flip()
    bm.to_mesh(q_obj.data)
    bm.free()
    if not q_obj.data.uv_layers:
        q_obj.data.uv_layers.new(name="UVMap")
    c.live.append(q_obj)

    # 3. HoodPane (continuous framed Stuka greenhouse starting directly at ArmourPane top edge -> 0.00 mm mount gaps!)
    stations = [
        (at_r[1], True),
        (0.020, False),
        (HOOD_FRONT_Y, False),
        (-0.445, False),
        (-0.750, False),
        (AFT_BULKHEAD_Y, False),
    ]
    hood_rings = []
    for yi, is_front in stations:
        if is_front:
            hood_rings.append([qf_l, at_l, at_c, at_r, qf_r])
        else:
            sill_r = snap_canopy((0.355, yi, 0.680), inset=0.0022)
            # Match gentle aft roofline taper behind pilot head (-0.60..-1.06, Spec 0138)
            z_roof_seed = 1.015 if yi >= -0.05 else (1.075 if yi >= -0.55 else (1.045 if yi >= -0.80 else 0.990))
            z_crown_seed = 1.055 if yi >= -0.05 else (1.140 if yi >= -0.55 else (1.106 if yi >= -0.80 else 1.048))
            roof_r = snap_canopy((0.235, yi, z_roof_seed), inset=0.0022)
            crown_p = snap_canopy((0.0, yi, z_crown_seed), inset=0.0022)
            crown = (0.0, crown_p[1], crown_p[2])
            hood_rings.append([mirror_x(sill_r), mirror_x(roof_r), crown, roof_r, sill_r])

    hv = [p for r in hood_rings for p in r]
    hf = []
    for ri in range(len(hood_rings) - 1):
        b0, b1 = ri * 5, (ri + 1) * 5
        for j in range(4):
            hf.append((b0 + j, b0 + j + 1, b1 + j + 1, b1 + j))
    hood_obj = c.mesh("HoodPane", hv, hf, "glass", smooth=False, split_deg=45.0)
    bm = bmesh.new()
    bm.from_mesh(hood_obj.data)
    for f in bm.faces:
        ce = f.calc_center_median()
        out = Vector((ce.x, 0.0, max(0.20, ce.z - 0.70)))
        if f.normal.dot(out) < 0.0:
            f.normal_flip()
    bm.to_mesh(hood_obj.data)
    bm.free()
    if not hood_obj.data.uv_layers:
        hood_obj.data.uv_layers.new(name="UVMap")
    c.live.append(hood_obj)

    # 4. Crisp RLM 66 U-Channel Greenhouse Frame Mullions & Bows (hugging snapped glass <= 4 mm!)
    bow_prof = [(-0.0080, 0.0), (0.0080, 0.0), (0.0082, 0.003), (0.0068, 0.0085), (0.0040, 0.0110), (-0.0040, 0.0110), (-0.0068, 0.0085), (-0.0082, 0.003)]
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

    mullion_chains = [
        ("Greenhouse ArmourBase", sub(af_l, af_r, 6), (0.0, -0.5, 0.86)),
        ("Greenhouse ArmourTop", sub(at_l, at_r, 6), (0.0, -0.5, -0.86)),
        ("Greenhouse ArmourPostL", sub(af_l, at_l, 6), (0.75, -0.45, -0.45)),
        ("Greenhouse ArmourPostR", sub(af_r, at_r, 6), (-0.75, -0.45, -0.45)),
        ("Greenhouse QuarterSillL", sub_chain([af_l, cf_l, qf_l], 4), (0.88, 0.0, 0.45)),
        ("Greenhouse QuarterSillR", sub_chain([af_r, cf_r, qf_r], 4), (-0.88, 0.0, 0.45)),
        ("Greenhouse RoofRailL", sub_chain([r[1] for r in hood_rings], 3), (0.70, 0.0, -0.70)),
        ("Greenhouse RoofRailR", sub_chain([r[3] for r in hood_rings], 3), (-0.70, 0.0, -0.70)),
        ("Greenhouse RoofSpine", sub_chain([r[2] for r in hood_rings], 3), (0.0, 0.0, -1.0)),
        ("Greenhouse SillRailL", sub_chain([r[0] for r in hood_rings], 3), (0.90, 0.0, 0.40)),
        ("Greenhouse SillRailR", sub_chain([r[4] for r in hood_rings], 3), (-0.90, 0.0, 0.40)),
    ]
    for bi in (0, 2, 3, 4, 5):
        ring = hood_rings[bi]
        for j in range(4):
            p0, p1 = ring[j], ring[j + 1]
            mid = 0.5 * (Vector(p0) + Vector(p1))
            inw = Vector((-mid.x, 0.0, 0.65 - mid.z)).normalized()
            mullion_chains.append((f"Greenhouse Bow{bi}_{j}", sub(p0, p1, 4), tuple(inw)))

    for mname, pts, in_d in mullion_chains:
        iv = Vector(in_d).normalized()
        c.swept_section(mname, pts, bow_prof, lambda _p, iv=iv: iv, "frame", split_deg=26.0)
        shadows.append(c.tube(f"Shadow {mname}", pts, 0.0045, "frame", 6))

    # Signature Ju 87 Stuka dive-angle reference bars (60/70/80 deg painted bars flush on starboard hood pane!)
    s0, s1 = Vector(hood_rings[2][4]), Vector(hood_rings[3][4])
    r0, r1 = Vector(hood_rings[2][3]), Vector(hood_rings[3][3])
    inw_stbd = Vector((-0.0025, 0.0, 0.0))
    for frac_b, frac_t, deg in ((0.18, 0.72, 60), (0.38, 0.76, 70), (0.58, 0.80, 80)):
        pb = s0.lerp(s1, frac_b) + inw_stbd
        pt = r0.lerp(r1, frac_t) + inw_stbd
        c.rod(f"Greenhouse DiveAngle {deg}deg", tuple(pb), tuple(pt), 0.0020, "red", 8)

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# 3. Luftwaffe RLM 66 Jumo 211J Instrument Panel & Revi C/12D Reflector Sight
# ---------------------------------------------------------------------------


def build_panel(c: Ju87ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # Glare coaming tucked cleanly into ArmourPane bottom sill (Z = 0.795..0.802) so boreline stays 100% open & 0 slits!
    gl_rings = []
    for it in range(4):
        t = it / 3.0
        row = []
        for j in range(11):
            u = -1.0 + 2.0 * j / 10.0
            cy = (PANEL_Y - 0.010) + (ARMOUR_Y_BOT - (PANEL_Y - 0.010)) * t
            ox = min(0.285, hull_outer_x(cy, 0.72, hull_bvh) - 0.028)
            x = u * ox
            z_b = 0.788 - 0.056 * (u ** 2)
            z_f = 0.812 - 0.095 * (u ** 4)
            m_cl = 0.014 if abs(u) < 0.65 else 0.024
            zp = min(z_b * (1.0 - t) + z_f * t, hull_top_z(x, cy, hull_bvh) - m_cl)
            row.append(clamp_inside(x, cy, zp, hull_bvh, margin=m_cl))
        gl_rings.append(row)
    c.skin("Hauptgeraetetafel glare coaming", gl_rings, "frame", thickness=0.005, smooth=True)

    # Main RLM 66 Instrument Panel (Hauptgeraetetafel, Y = PANEL_Y = 0.258, open arch at bottom center for Bodenfenster!)
    panel_outline = [
        (-0.340, 0.450), (-0.155, 0.450), (-0.130, 0.480), (0.130, 0.480),
        (0.155, 0.450), (0.340, 0.450), (0.340, 0.640), (0.240, 0.735),
        (0.000, 0.768), (-0.240, 0.735), (-0.340, 0.640),
    ]
    c.plate("Hauptgeraetetafel backing", panel_outline, PANEL_Y, 0.016, "paint", 0.004)
    pface = c.mesh("Hauptgeraetetafel face", [(x, PANEL_Y - 0.002, z) for x, z in panel_outline],
                   [tuple(range(len(panel_outline)))], "subpanel")
    if pface.data.polygons[0].normal.y > 0:
        pface.data.flip_normals()

    # Shock-mounted Blindflugtafel sub-panel (upper flight cluster centered on 100 mm Wendehorizont per L.Dv. T.2087/D-5/Bo Abb. 1)
    blind_outline = [
        (-0.248, 0.610), (0.242, 0.610), (0.242, 0.696), (0.195, 0.722),
        (0.000, 0.750), (-0.195, 0.722), (-0.248, 0.696),
    ]
    c.plate("Blindflugtafel backing", blind_outline, BLIND_Y + 0.006, 0.010, "frame", 0.003)
    bface = c.mesh("Blindflugtafel face", [(x, BLIND_Y, z) for x, z in blind_outline],
                   [tuple(range(len(blind_outline)))], "blind")
    if bface.data.polygons[0].normal.y > 0:
        bface.data.flip_normals()
    for sx, sz in ((-0.238, 0.618), (-0.238, 0.690), (0.232, 0.690), (0.232, 0.618)):
        c.disk("Shock mount grommet", (sx, BLIND_Y - 0.002, sz), 0.006, 0.008, "rubber", 12)

    # Warning placard centered cleanly below the 4-gauge engine row above the Bodenfenster arch
    c.placard_front("Warning", 0.000, PANEL_Y - 0.005, 0.506, 0.110, 0.110 / 5.2)

    # Upper flight instruments on shock-mounted Blindflugtafel (L.Dv. T.2087/D-5/Bo Abb. 1 & 1b; exact FighterCockpit.cs nodes)
    build_recessed_bezel(c, "Horizon", 0.000, BLIND_Y, 0.670, 0.042, "horizon", "Horizon", "frame")
    build_recessed_bezel(c, "Altitude", -0.105, BLIND_Y, 0.665, 0.036, None, "Altitude", "frame")
    c.face("Altimeter thousands inset", (-0.105, BLIND_Y - 0.009, 0.651), 0.011, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.105, BLIND_Y - 0.0125, 0.651), 0.010, 0.0008)
    c.needle("NeedleAltitude", (-0.105, BLIND_Y - 0.0145, 0.665), 0.030, 0.0015)
    build_recessed_bezel(c, "Airspeed", -0.195, BLIND_Y, 0.655, 0.034, "needle", "Airspeed", "frame")
    build_recessed_bezel(c, "Direction", 0.100, BLIND_Y, 0.665, 0.036, "card", "Direction", "frame")
    build_recessed_bezel(c, "Climb", 0.188, BLIND_Y, 0.655, 0.034, "needle", "Climb", "frame")

    # Port lower flight auxiliaries (TurnSlip, Clock, Compass, ElAlt) on main panel (Abb. 1)
    build_recessed_bezel(c, "TurnSlip", -0.268, PANEL_Y - 0.002, 0.568, 0.030, None, "TurnSlip", "frame")
    c.needle("NeedleTurn", (-0.268, PANEL_Y - 0.0165, 0.568), 0.022, 0.0014)
    c.live.append(c.disk("SlipBall", (-0.268, PANEL_Y - 0.018, 0.554), 0.0038, 0.005, "ink", 16))
    build_recessed_bezel(c, "Clock", -0.280, PANEL_Y - 0.002, 0.635, 0.022, None, "Clock", "frame")
    build_recessed_bezel(c, "Compass", -0.210, PANEL_Y - 0.002, 0.488, 0.024, None, "Compass", "frame")
    build_recessed_bezel(c, "ElAlt", -0.278, PANEL_Y - 0.002, 0.488, 0.024, None, "ElAlt", "frame")

    # Lower 4-gauge horizontal 60 mm Jumo 211J engine row + starboard Rpm & Boost (L.Dv. T.2087/D-5/Bo Abb. 1)
    for name, ix, iz, ir, action, tile_k in (
        ("Fuel", -0.185, 0.568, 0.026, "needle", "Fuel"),
        ("OilTemp", -0.115, 0.568, 0.026, "needle", "OilTemp"),
        ("Coolant", -0.045, 0.568, 0.026, "needle", "Coolant"),
        ("Pressure", 0.025, 0.568, 0.026, None, "Pressure"),
        ("Rpm", 0.266, 0.630, 0.032, "needle", "Rpm"),
        ("Boost", 0.266, 0.552, 0.030, "needle", "Boost"),
    ):
        build_recessed_bezel(
            c, name, ix, PANEL_Y - 0.002, iz, ir, action, tile_k,
            "frame", code_mat=GLAZED_LUFTWAFFE_BEZEL_CODE.get(name),
        )

    # ASK 87 bomb/weapon electrical switch panel right beside the 4-gauge engine row (L.Dv. T.2087/D-5/Bo Abb. 1)
    c.box("ASK 87 switch box", (0.125, PANEL_Y - 0.011, 0.560), (0.084, 0.022, 0.090), "black", 0.003)
    for ax in (0.102, 0.125, 0.148):
        for az in (0.542, 0.578):
            c.disk("ASK 87 toggle nut", (ax, PANEL_Y - 0.023, az), 0.0045, 0.005, "steel", 10)
            c.rod("ASK 87 toggle", (ax, PANEL_Y - 0.024, az), (ax, PANEL_Y - 0.034, az + 0.006), 0.0020, "alloy", 8)

    # Low fuel warning lamp (Reststandwarnlampe) on lower starboard panel tab
    c.box("Reststand lamp bezel", (0.220, PANEL_Y - 0.008, 0.488), (0.044, 0.014, 0.028), "black", 0.003)
    c.live.append(c.disk("LowFuelLamp", (0.220, PANEL_Y - 0.017, 0.488), 0.006, 0.006, "yellow", 14))
    c.placard_front("Reststand", 0.220, PANEL_Y - 0.005, 0.462, 0.056, 0.056 / 3.4)

    # Coaming-Mounted Revi C/12D Reflector Sight (exact ReflectorPane centered on PILOT_EYE = (0.0, -0.450, 0.935)!)
    sx, sy, sz = PILOT_EYE[0], 0.020, PILOT_EYE[2]
    c.rod("Revi C12D mount bracket", (0.0, PANEL_Y - 0.020, 0.770), (sx, sy + 0.015, sz - 0.068), 0.009, "frame", 10)
    sculpted_reflector_sight(c, "Revi C12D", sx, sy, sz, PANEL_Y - 0.075, 0.768, "Sight", "zinc", "leather", body_drop=0.055)


# ---------------------------------------------------------------------------
# 4. Port Power/Trim/Flap Console & Starboard Dive-Brake/Electrical/O2 Consoles
# ---------------------------------------------------------------------------


def build_consoles(c: Ju87ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # --- PORT CONSOLE (Throttle, Prop Pitch, Elevator Trim Wheel, Flap Wheel) ---
    ox_l = min(hull_outer_x(yy, zz, hull_bvh) for yy in (-0.65, -0.35, -0.05) for zz in (0.36, 0.48)) - 0.026
    px = -ox_l + 0.048

    c.box("Port throttle console", (px, -0.180, 0.400), (0.088, 0.440, 0.092), "frame", 0.008)
    c.box("Throttle slotted deck", (px + 0.012, -0.160, 0.450), (0.052, 0.220, 0.012), "steel", 0.003)
    c.placard_side("Power", px + 0.046, -0.180, 0.405, 0.145, 0.145 / 4.0, normal_x=1.0)

    thr_s = len(c.group.objects)
    c.rod("Throttle lever arm", (px + 0.005, -0.140, 0.455), (px + 0.020, -0.115, 0.540), 0.0055, "steel", 10)
    c.rod("Throttle grip", (px - 0.004, -0.115, 0.545), (px + 0.046, -0.115, 0.545), 0.013, "black", 16)
    c.animated_specs.append(("ThrottleLever", list(c.group.objects)[thr_s:], (px + 0.005, -0.140, 0.455), None))

    prp_s = len(c.group.objects)
    c.rod("Propeller pitch arm", (px + 0.026, -0.195, 0.455), (px + 0.036, -0.185, 0.525), 0.0048, "steel", 10)
    c.disk("Propeller pitch knob", (px + 0.038, -0.185, 0.530), 0.011, 0.010, "blue", 14, (1, 0, 0))
    c.animated_specs.append(("PropLever", list(c.group.objects)[prp_s:], (px + 0.026, -0.195, 0.455), None))

    # Port twin handwheels (ElevatorTrimWheel + FlapLever) aft of throttle quadrant
    for anim_name, wy, wz, rad, mat_stripe, label in (
        ("ElevatorTrimWheel", -0.495, 0.390, 0.072, "red", "Trim"),
        ("FlapLever", -0.640, 0.375, 0.068, "yellow", "Flap"),
    ):
        wx = -ox_l + 0.078
        ws = len(c.group.objects)
        knurled_handwheel(c, f"{label} handwheel", (wx, wy, wz), (1, 0, 0), radius=rad, rim_r=0.0075,
                          mat_key="black", teeth=28, spokes=4, spoke_mat="steel", hub_r=0.014, hub_len=0.014)
        c.disk(f"{label} hub cap", (wx + 0.010, wy, wz), 0.012, 0.006, mat_stripe, 14, (1, 0, 0))
        c.animated_specs.append((anim_name, list(c.group.objects)[ws:], (wx, wy, wz), None))
        c.placard_side(label, -ox_l + 0.020, wy, wz + 0.105, 0.100, 0.100 / 3.8, normal_x=1.0)

    # --- STARBOARD CONSOLE (Dive-Brake Lever, E 35 Electrical Breakers, FuG 16ZY Radio, O2) ---
    ox_r = min(hull_outer_x(yy, zz, hull_bvh) for yy in (-0.65, -0.35, -0.05) for zz in (0.36, 0.48)) - 0.026
    rx = ox_r - 0.048

    # Dedicated Ju 87 Stuka Dive-Brake Selector Quadrant (STURZFLUGBREMSE) on forward starboard console!
    c.box("Dive brake quadrant body", (rx, -0.070, 0.415), (0.076, 0.195, 0.078), "frame", 0.006)
    c.placard_side("DiveBrake", rx - 0.040, -0.070, 0.422, 0.140, 0.140 / 4.6, normal_x=-1.0)
    c.rod("Dive brake lever arm", (rx - 0.012, -0.055, 0.455), (rx - 0.024, -0.020, 0.545), 0.006, "steel", 10)
    c.disk("Dive brake red knob", (rx - 0.026, -0.016, 0.550), 0.015, 0.012, "red", 16, (1, 0, 0))

    # E 35 Bordnetz Circuit Breaker Box (including Jericho Siren arming switch!)
    c.box("E35 Bordnetz breaker box", (rx + 0.010, -0.260, 0.445), (0.056, 0.155, 0.110), "black", 0.005)
    c.placard_side("Electrical", rx - 0.020, -0.260, 0.480, 0.135, 0.135 / 4.8, normal_x=-1.0)
    for k in range(8):
        c.disk("Breaker button", (rx - 0.022, -0.320 + k * 0.017, 0.425), 0.0042, 0.007, "red" if k == 7 else "ink", 10, (1, 0, 0))

    # ZSK 244 A Bomb Selector & Arming Box on starboard console beside pilot seat (L.Dv. T.2087/D-5/Bo Abb. 2!)
    c.box("ZSK 244 bomb box", (rx + 0.008, -0.465, 0.445), (0.058, 0.145, 0.088), "black", 0.004)
    c.placard_side("BombBox", rx - 0.023, -0.465, 0.472, 0.120, 0.120 / 4.4, normal_x=-1.0)
    for ky in (-0.505, -0.465, -0.425):
        c.disk("ZSK selector switch", (rx - 0.025, ky, 0.430), 0.008, 0.010, "steel", 12, (1, 0, 0))

    # FuG 16ZY Radio & Intercom Box
    c.box("FuG 16ZY radio box", (rx + 0.008, -0.665, 0.435), (0.062, 0.155, 0.095), "frame", 0.006)
    c.placard_side("Radio", rx - 0.025, -0.665, 0.464, 0.125, 0.125 / 4.6, normal_x=-1.0)
    for ry in (-0.705, -0.665, -0.625):
        c.disk("Radio tuning knob", (rx - 0.029, ry, 0.420), 0.011, 0.010, "black", 14, (1, 0, 0))

    # Starboard Oxygen Regulator (Hoehenatemgeraet)
    c.box("Hoehenatemgeraet O2 box", (rx + 0.010, -0.840, 0.455), (0.054, 0.118, 0.088), "blue", 0.005)
    c.oriented_dial("Oxygen", (rx - 0.022, -0.818, 0.465), PILOT_EYE, 0.019, "Oxygen", code_mat="blue")
    c.oriented_dial("OxygenFlow", (rx - 0.022, -0.862, 0.465), PILOT_EYE, 0.017, "OxygenFlow", code_mat="blue")
    c.placard_side("OxygenValve", rx - 0.020, -0.840, 0.515, 0.104, 0.104 / 3.6, normal_x=-1.0)
    corrugated_hose(c, "Oxygen hose", [
        (rx - 0.022, -0.840, 0.405), (rx - 0.030, -0.740, 0.340), (rx - 0.024, -0.560, 0.310),
    ], 0.0085, "rubber")


# ---------------------------------------------------------------------------
# 5. Shadow Proxies & Entry Point
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Ju87ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    rings = []
    for yf in (-1.04, -0.65, -0.25, 0.24):
        ox = hull_outer_x(yf, 0.52, hull_bvh) - 0.020
        rings.append([(ox, yf, 0.68), (ox * 0.90, yf, FLOOR_Z), (-ox * 0.90, yf, FLOOR_Z), (-ox, yf, 0.68)])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.34, 0.39), (0.34, 0.39), (0.34, 0.64), (0.0, 0.77), (-0.34, 0.64),
    ], PANEL_Y + 0.010, 0.010, "frame", 0.0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.36, FLOOR_Z), (0.36, FLOOR_Z), (0.36, 0.62), (0.17, 0.98), (-0.17, 0.98), (-0.36, 0.62),
    ], AFT_BULKHEAD_Y + 0.010, 0.010, "frame", 0.0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="ju87d_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "ju87d_cockpit_atlas.png")
        subprocess.run(["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path], check=True)
        surface_maps = {
            key: (str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png"))
            for key in ("crinkle", "metal", "rlm02", "leather", "rubber")
        }
        c = Ju87ShowcaseCockpit(atlas_path, surface_maps)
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
        generate_ju87_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/ju87d/model/ju87d_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/ju87d/model/ju87d_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
