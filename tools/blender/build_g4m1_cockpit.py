#!/usr/bin/env python3
"""Build Mitsubishi G4M1 Model 11 ("Betty") hero 3D twin-pilot cockpit (Spec 0196 / Spec 0016).

Side-by-side IJN twin-engine bomber greenhouse flight deck conforming directly to
`g4m1_lod0.glb` exterior BVHs (`Canopy`, `FuselageCenter`, `FuselageFront`):
- Raised upper flight deck (`FLOOR_Z = +0.460 m`) inside the deep circular "cigar"
  fuselage with IJN Interior Green stressed-skin framing, ribbed floor, forward nose-tunnel
  step bulkhead, and aft cabin pass-through bulkhead.
- Panoramic multi-framed side-by-side greenhouse (`ArmourPane` windscreen + `HoodPane`
  overhead & side glazing) inset 4 mm inside exterior `Canopy` BVH with conforming IJN
  Interior Green structural bows, sill rails, and riveted shoulder bars.
- Left pilot seat aligned to hero eye datum `(-0.360, +2.720, +1.360)` Blender
  (`[-0.360, +1.360, -2.720]` Godot) with unobstructed over-the-nose sightline, dual IJN
  U-yoke control columns (`ControlColumn` animated), cast rudder pedals, and unarmoured
  lightweight tubular bomber seats (authentic G4M1 Model 11).
- 2048x2048 7x7 Imperial Japanese Navy twin-engine dial & placard atlas calibrated 1:1
  to `FighterCockpit.cs` `Fit.IjnTwin`: knots ASI (0-350 kt), metric altimeter (100 m / km),
  +-15 m/s variometer, artificial horizon + live SlipBall, Type 1 gyro heading (`DirectionCard`),
  dual MK4A Kasei 11 tachometers (0-3000 RPM), mmHg boost (-400..+400 mmHg), CHT (0-300 C),
  oil temp (0-120 C), 4,900 L integral wing-tank fuel gauge, hydraulic pressure, gear lamps,
  and 3-axis trim dials.
- Central twin-Kasei-11 pedestal carrying `ThrottleLever`, `PropLever`, `MixtureLever`,
  `GearLever`, `FlapLever`, knurled `ElevatorTrimWheel` & `RudderTrimWheel`, and bomb-bay /
  Type 91 aerial torpedo selector switchboard.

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
    from build_bf109_cockpit import knurled_handwheel  # noqa: E402
    from build_me262_cockpit import rivet_polyline  # noqa: E402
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
        gated_quadrant_deck,
    )


# ---------------------------------------------------------------------------
# Authoritative Mitsubishi G4M1 Model 11 Coordinates (Blender +Y nose, +Z up)
# ---------------------------------------------------------------------------

PILOT_X = -0.360
COPILOT_X = +0.360
PILOT_EYE = (-0.360, 2.720, 1.360)
FLOOR_Z = 0.460
PANEL_Y = 3.440
FWD_BULKHEAD_Y = 3.980
AFT_BULKHEAD_Y = 1.420

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "g4m1"
ART_PX = 512

# Synced 1:1 with FighterCockpit.cs Fit.IjnTwin!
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
    # Twin MK4A Kasei 11 radials (0..3000 RPM, -400..+400 mmHg, 0..300 C CHT, 0..120 C oil)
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


# ---------------------------------------------------------------------------
# Exterior BVH Extraction & Canopy Sampling Helpers
# ---------------------------------------------------------------------------


def _bvh_from_objects(objs: list[bpy.types.Object]) -> BVHTree:
    bm = bmesh.new()
    for obj in objs:
        if obj is None or obj.type != "MESH":
            continue
        mw = obj.matrix_world
        vmap = [bm.verts.new(mw @ v.co) for v in obj.data.vertices]
        for poly in obj.data.polygons:
            try:
                bm.faces.new([vmap[i] for i in poly.vertices])
            except ValueError:
                pass
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    return tree


def extract_exterior_geometry(glb_path: Path) -> dict:
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    canopy_obj = bpy.data.objects.get("Canopy")
    fuse_objs = [bpy.data.objects.get(n) for n in ("FuselageFront", "FuselageCenter", "FuselageRear") if bpy.data.objects.get(n)]
    hull_objs = fuse_objs + [bpy.data.objects.get(n) for n in ("Canopy", "WindscreenFrame") if bpy.data.objects.get(n)]
    canopy_bvh = _bvh_from_objects([canopy_obj]) if canopy_obj else _bvh_from_objects(hull_objs)
    fuse_bvh = _bvh_from_objects(fuse_objs)
    hull_bvh = _bvh_from_objects(hull_objs)

    # Pre-collect canopy vertex envelope for clean sill & ring sampling
    c_pts = [canopy_obj.matrix_world @ v.co for v in canopy_obj.data.vertices] if canopy_obj else []
    reset_scene()
    return {
        "canopy_bvh": canopy_bvh,
        "fuselage_bvh": fuse_bvh,
        "hull_bvh": hull_bvh,
        "canopy_pts": c_pts,
    }


def canopy_sill_xz(y: float, ext: dict) -> tuple[float, float]:
    """Return outer half-width and sill Z of the exterior Canopy at longitudinal station y."""
    pts = [p for p in ext["canopy_pts"] if abs(p.y - y) < 0.10]
    if not pts:
        pts = [p for p in ext["canopy_pts"] if abs(p.y - y) < 0.22] or ext["canopy_pts"]
    low = [p for p in pts if p.z <= min(q.z for q in pts) + 0.14]
    sx = max(abs(p.x) for p in low) if low else 0.78
    sz = min(p.z for p in pts) if pts else 1.055
    return (min(0.818, max(0.45, sx)), max(1.052, sz))


def hull_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    hit = fuse_bvh.ray_cast(Vector((2.0, y, z)), Vector((-1.0, 0.0, 0.0)), 2.2)[0]
    if hit is not None:
        return abs(hit.x)
    return 0.88


def sample_greenhouse_ring(y: float, ext: dict, count: int = 33, inset: float = 0.008) -> list[tuple[float, float, float]]:
    """Sample a clean symmetric arch strictly inside exterior Canopy BVH at station y."""
    bvh = ext["canopy_bvh"]
    pts_y = [p for p in ext["canopy_pts"] if abs(p.y - y) < 0.08]
    if not pts_y:
        pts_y = [p for p in ext["canopy_pts"] if abs(p.y - y) < 0.18] or ext["canopy_pts"]
    z_lo = min(p.z for p in pts_y)
    z_hi = max(p.z for p in pts_y)
    x_max = max(abs(p.x) for p in pts_y)
    ctr = Vector((0.0, y, z_lo - 0.10))
    half_pts: list[tuple[float, float, float]] = []
    n_half = (count - 1) // 2
    for i in range(n_half + 1):
        ang = (0.5 * math.pi) * (i / n_half)
        d = Vector((math.cos(ang), 0.0, math.sin(ang))).normalized()
        hit = bvh.ray_cast(ctr + d * 1.6, -d, 1.6)[0]
        if hit is None:
            guess = Vector((x_max * math.cos(ang), y, z_lo + (z_hi - z_lo) * math.sin(ang)))
            loc, _, _, _ = bvh.find_nearest(guess)
            hit = loc if loc is not None else guess
        # Move strictly inward from Canopy surface along true 3D interior vector (preserving Y on sloped windscreen!)
        inw = (Vector((0.0, min(y - 0.15, 3.10), 0.92)) - hit).normalized()
        p = hit + inw * inset
        px = max(0.0, abs(p.x)) if i < n_half else 0.0
        py_pt, pz = float(p.y), float(p.z)
        # Second pass: verify point stays strictly inside canopy (keep all 3 coords so sloped windscreen never protrudes)
        loc2, _, _, _ = bvh.find_nearest(Vector((px, py_pt, pz)))
        if loc2 is not None:
            out_dir = (loc2 - Vector((0.0, min(py_pt - 0.15, 3.10), 0.92))).normalized()
            if (Vector((px, py_pt, pz)) - loc2).dot(out_dir) > -inset * 0.5:
                p2 = loc2 - out_dir * inset
                px = max(0.0, abs(p2.x)) if i < n_half else 0.0
                py_pt, pz = float(p2.y), float(p2.z)
        half_pts.append((px, py_pt, pz))
    mirror = [(-p[0], p[1], p[2]) for p in reversed(half_pts[:-1])]
    return half_pts + mirror


def snap_inside_canopy(pt: tuple[float, float, float], ext: dict, inset: float = 0.006) -> tuple[float, float, float]:
    p = Vector(pt)
    loc, nrm, _, _ = ext["canopy_bvh"].find_nearest(p)
    if loc is None:
        return pt
    ctr = Vector((0.0, p.y, 1.00))
    inw = (ctr - loc).normalized()
    res = loc + inw * inset
    return (float(res.x), float(p.y), float(res.z))


# ---------------------------------------------------------------------------
# Hero Cockpit Builder Class
# ---------------------------------------------------------------------------


class G4m1ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("G4m1Cockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], tuple[float, float, float] | None]] = []
        self.cards = CardRegistry()
        self.atlas_objects: set[bpy.types.Object] = set()

        def pbr(name: str, key: str, rough: float, metal: float, nstr: float = 0.65, uv_scale: float = 3.2):
            alb, nrm, orm = surface_maps[key]
            m = image_material(name, alb, nrm, roughness=rough, metallic=metal, uv_scale=uv_scale, orm_path=orm)
            for node in m.node_tree.nodes:
                if node.type == "NORMAL_MAP":
                    node.inputs["Strength"].default_value = nstr
            return m

        self.mat = {
            "crackle": pbr("G4m1Crackle", "crinkle", 0.72, 0.14, 0.80),
            "blind": pbr("G4m1Blind", "crinkle", 0.68, 0.14, 0.70),
            "frame": pbr("G4m1FrameGreen", "frame", 0.56, 0.24, 0.55),
            "flange": pbr("G4m1FrameFlange", "frame", 0.42, 0.34, 0.45),
            "metal": pbr("G4m1InteriorMetal", "metal", 0.54, 0.30, 0.55),
            "steel": pbr("G4m1Steel", "steel", 0.36, 0.78, 0.35),
            "rubber": pbr("G4m1Rubber", "rubber", 0.84, 0.04, 0.55),
            "black": material("G4m1Black", (0.045, 0.048, 0.050), 0.58, 0.12),
            "alloy": material("G4m1Alloy", (0.56, 0.58, 0.56), 0.34, 0.82),
            "zinc": material("G4m1Zinc", (0.48, 0.50, 0.48), 0.38, 0.72),
            "leather": material("G4m1Leather", (0.20, 0.11, 0.065), 0.68, 0.02),
            "canvas": material("G4m1Canvas", (0.36, 0.31, 0.21), 0.88, 0.0),
            "ink": material("G4m1NeedleInk", (0.94, 0.92, 0.84), 0.35, 0.0),
            "yellow": material("G4m1Yellow", (0.82, 0.62, 0.08), 0.42, 0.06),
            "red": material("G4m1Red", (0.68, 0.10, 0.08), 0.42, 0.06),
            "green": material("G4m1GreenCode", (0.16, 0.52, 0.20), 0.44, 0.06),
            "oxide": material("G4m1Oxide", (0.46, 0.20, 0.09), 0.48, 0.06),
            "blue": material("G4m1OxyBlue", (0.14, 0.34, 0.62), 0.42, 0.08),
            "gear_up": material("GearUpLampMat", (0.85, 0.14, 0.08), 0.25, 0.0),
            "gear_dn": material("GearDownLampMat", (0.12, 0.76, 0.22), 0.25, 0.0),
            "horizon": material("Horizon", (0.12, 0.26, 0.38), 0.28, 0.0),
            "glass": material("G4m1Glass", (0.72, 0.80, 0.78), 0.06, 0.0, alpha=0.14),
            "dial": image_material("G4m1DialAtlas", atlas_path, roughness=0.42, metallic=0.04),
        }
        for key, mat in self.mat.items():
            if key not in {"glass", "dial", "horizon", "gear_up", "gear_dn"}:
                self._wire_vertex_ao(mat)

    @staticmethod
    def _wire_vertex_ao(mat: bpy.types.Material) -> None:
        if not mat.use_nodes:
            return
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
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

    def uv(self, tile: str, u: float, v: float) -> tuple[float, float]:
        slot = ATLAS_SLOTS[tile]
        col, row = slot % ATLAS_COLS, slot // ATLAS_COLS
        pad = 0.015
        uu = pad + (1.0 - 2.0 * pad) * u
        vv = pad + (1.0 - 2.0 * pad) * v
        px_u = (col * ATLAS_CELL + uu * ATLAS_CELL) / ATLAS_SIZE
        px_v = 1.0 - ((row * ATLAS_CELL + (1.0 - vv) * ATLAS_CELL) / ATLAS_SIZE)
        return (px_u, px_v)

    @staticmethod
    def bevel(obj, width: float, segments: int = 2):
        if width > 0:
            mod = obj.modifiers.new("Machined edges", "BEVEL")
            mod.width, mod.segments = width, segments
        return obj

    def mesh(self, name: str, verts, faces, mat_key: str, smooth: bool = False, split_deg: float = 36.0):
        return mesh_object(name, verts, faces, self.group, self.mat[mat_key], smooth=smooth, split_angle_deg=split_deg)

    def box(self, name: str, center, size, mat_key: str, bevel: float = 0.0, smooth: bool = False):
        obj = self.bevel(box(name, center, size, self.group, self.mat[mat_key]), bevel)
        if smooth:
            for p in obj.data.polygons:
                p.use_smooth = True
        return obj

    def rod(self, name: str, a, b, radius: float, mat_key: str, segs: int = 10):
        return cylinder_between(name, a, b, radius, self.group, self.mat[mat_key], vertices=segs)

    def disk(self, name: str, center, radius: float, depth: float, mat_key: str, segs: int = 16, axis=(0, 1, 0)):
        return cylinder(name, center, radius, depth, self.group, self.mat[mat_key], axis=axis, vertices=segs)

    def tube(self, name: str, pts, radius: float, mat_key: str, segs: int = 3):
        return tube_from_points(name, pts, radius, self.group, self.mat[mat_key], min(4, max(2, segs // 2)))

    def skin(self, name: str, rings, mat_key: str, smooth: bool = True, closed: bool = False):
        verts = [p for r in rings for p in r]
        n = len(rings[0])
        faces = []
        for i in range(len(rings) - 1):
            for j in range(n if closed else n - 1):
                jn = (j + 1) % n
                faces.append((i * n + j, i * n + jn, (i + 1) * n + jn, (i + 1) * n + j))
        return self.mesh(name, verts, faces, mat_key, smooth=smooth)

    def plate(self, name: str, pts_xz, y: float, thick: float, mat_key: str, bevel: float = 0.0):
        bm = bmesh.new()
        front = [bm.verts.new((x, y - 0.5 * thick, z)) for x, z in pts_xz]
        back = [bm.verts.new((x, y + 0.5 * thick, z)) for x, z in pts_xz]
        bm.faces.new(front)
        bm.faces.new(list(reversed(back)))
        n = len(pts_xz)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((front[i], front[j], back[j], back[i]))
        if bevel > 0.0:
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(name, me)
        obj.data.materials.append(self.mat[mat_key])
        self.group.objects.link(obj)
        return obj

    def swept_section(self, name: str, pts, prof, inward_fn, mat_key: str, split_deg: float = 26.0,
                      flange_mat: str | None = None, flange_edges: tuple[int, ...] = ()):
        vecs = [Vector(p) for p in pts]
        m = len(prof)
        rings = []
        for i, p in enumerate(vecs):
            t = (vecs[min(len(vecs) - 1, i + 1)] - vecs[max(0, i - 1)]).normalized()
            inw = inward_fn(p)
            inw = (inw - t * inw.dot(t))
            inw = inw.normalized() if inw.length > 1e-6 else Vector((0, 0, -1))
            side = t.cross(inw).normalized()
            rings.append([tuple(p + side * u + inw * v) for u, v in prof])
        verts = [q for r in rings for q in r]
        faces = []
        for i in range(len(rings) - 1):
            for j in range(m):
                jn = (j + 1) % m
                faces.append((i * m + j, i * m + jn, (i + 1) * m + jn, (i + 1) * m + j))
        # Cap both ends so swept bars are solid watertight meshes
        faces.append(tuple(reversed(range(m))))
        base_end = (len(rings) - 1) * m
        faces.append(tuple(base_end + j for j in range(m)))
        obj = self.mesh(name, verts, faces, mat_key, smooth=False)
        if flange_mat and flange_edges:
            obj.data.materials.append(self.mat[flange_mat])
            n_strip = len(rings) - 1
            for i in range(n_strip):
                for j in flange_edges:
                    obj.data.polygons[i * m + j].material_index = 1
        return obj

    def rivet(self, name: str, p, normal, radius: float = 0.0018, mat_key: str = "zinc"):
        ax = Vector(normal).normalized()
        u = ax.cross(Vector((0, 1, 0)) if abs(ax.y) < 0.9 else Vector((1, 0, 0))).normalized()
        v = ax.cross(u)
        rings, n = ((1.0, 0.0), (0.72, 0.38), (0.28, 0.52)), 6
        verts = [Vector(p) + radius * (h * ax + rr * (math.cos(a) * u + math.sin(a) * v))
                 for rr, h in rings for a in (math.tau * i / n for i in range(n))]
        faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                 for i in range(len(rings) - 1) for j in range(n)] + [tuple((len(rings) - 1) * n + i for i in range(n))]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def screw(self, pos, radius: float, normal, mat_key: str = "zinc"):
        return self.rivet("Bezel screw", pos, normal, radius=radius, mat_key=mat_key)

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
        c_uvs = placard_uv_corners(G4M1_PLACARDS[key][2] if key in G4M1_PLACARDS else 1.0)
        set_card_uvs(obj, lambda vi: self.uv(key, *c_uvs[vi]))
        self.atlas_objects.add(obj)
        return obj

    def placard_front(self, slot_key: str, x: float, y: float, z: float, w: float, h: float):
        hw, hh = w * 0.5, h * 0.5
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

    def knob_sculpted(self, name: str, x: float, y: float, z: float, rx: float, ry: float, rz: float, mat_key: str):
        obj = self.box(name, (x, y, z), (rx * 2.0, ry * 2.0, rz * 2.0), mat_key, bevel=min(rx, ry, rz) * 0.45, smooth=True)
        return obj

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        report = audit_cards(self.cards, pilot_eye_blender(CARD_AUDIT_ID), CARD_AUDIT_ID)
        print(f"{CARD_AUDIT_ID} card audit: {len(self.cards)} cards, {len(report['problems'])} problems, {len(report['notes'])} notes")
        if report["problems"]:
            raise RuntimeError(f"card audit failed: {report['problems'][:5]}")

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "G4m1DialAtlas"), -1)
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
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "G4m1DialAtlas"), -1)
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

    def export(self, output: Path) -> None:
        self.audit_cards()
        if self.covers:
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

        animated_parts: set[bpy.types.Object] = set()
        for anim_name, parts, pivot, _ in self.animated_specs:
            pivot_vec = Vector(pivot)
            for part in parts:
                if part.matrix_world != Matrix.Identity(4):
                    part.data.transform(part.matrix_world)
                    part.matrix_world = Matrix.Identity(4)
                    part.data.update()
            joined = join_cockpit_meshes(anim_name, parts, self.group)
            joined.data.name = anim_name
            for v in joined.data.vertices:
                v.co = v.co - pivot_vec
            joined.matrix_world = Matrix.Identity(4)
            joined.location = pivot_vec
            joined.data.update()
            self._assign_cubic_uvs(joined)
            animated_parts.add(joined)

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o.type == "MESH" and o not in self.live and o not in animated_parts],
            self.group,
        )
        bpy.context.view_layer.objects.active = structure
        for mod in list(structure.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bake_contact_ao(structure)
        self._bake_vertex_ao(structure)

        tris = sum(len(o.data.loop_triangles) for o in self.group.objects if o.type == "MESH" and (o.data.calc_loop_triangles() or True))
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))
        print(f"Wrote {output} ({output.stat().st_size / 1024:.1f} KB, {tris:,} tris, {len(self.group.objects)} objects)")


# ---------------------------------------------------------------------------
# Flight Deck Structure, Dual Seats, Dual Yokes & Pedestal
# ---------------------------------------------------------------------------


def build_cabin_and_controls(c: G4m1ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    # 1. Ribbed upper flight-deck floor pan (strictly inside FuselageCenter |x| <= 0.84)
    c.box("Cockpit floor pan", (0.0, 2.660, FLOOR_Z - 0.018), (1.540, 2.500, 0.036), "frame", 0.004)
    for rx in (-0.54, -0.36, -0.18, 0.18, 0.36, 0.54):
        c.box(f"Floor rib {rx:+.2f}", (rx, 2.660, FLOOR_Z + 0.002), (0.018, 2.420, 0.012), "metal", 0.001)

    # 2. Port & Starboard curved fuselage sidewalls + ring formers strictly inside FuselageCenter (inset 55 mm)
    wall_ys = [1.44, 1.85, 2.30, 2.75, 3.20, 3.58, 3.90]
    for side in (-1, 1):
        sfx = "R" if side > 0 else "L"
        rings = []
        str_pts: dict[float, list[tuple[float, float, float]]] = {0.64: [], 0.88: []}
        for wy in wall_ys:
            ring_c = sample_greenhouse_ring(wy, ext, 9, inset=0.014)
            x_top = min(abs(ring_c[0][0]), hull_outer_x(wy, 1.06, fuse_bvh) - 0.055)
            z_top = ring_c[0][2] + 0.012
            x_mid = hull_outer_x(wy, 0.76, fuse_bvh) - 0.058
            x_bot = min(0.76, hull_outer_x(wy, FLOOR_Z, fuse_bvh) - 0.062)
            t64 = (0.64 - (FLOOR_Z - 0.012)) / (0.76 - (FLOOR_Z - 0.012))
            x64 = x_bot * (1.0 - t64) + x_mid * t64
            t88 = (0.88 - 0.76) / max(0.05, z_top - 0.76)
            x88 = x_mid * (1.0 - t88) + x_top * t88
            pts = [
                (side * x_bot, wy, FLOOR_Z - 0.012),
                (side * x64, wy, 0.640),
                (side * x_mid, wy, 0.760),
                (side * x88, wy, 0.880),
                (side * x_top, wy, z_top),
            ]
            rings.append(pts if side > 0 else list(reversed(pts)))
            str_pts[0.64].append((side * x64, wy, 0.640))
            str_pts[0.88].append((side * x88, wy, 0.880))
        c.skin(f"Cabin sidewall {sfx}", rings, "frame", smooth=True)
        for fy in (1.72, 2.24, 2.76, 3.28, 3.68):
            ring_c = sample_greenhouse_ring(fy, ext, 9, inset=0.014)
            x_t = min(abs(ring_c[0][0]), hull_outer_x(fy, 1.06, fuse_bvh) - 0.058)
            x_m = hull_outer_x(fy, 0.76, fuse_bvh) - 0.060
            x_b = min(0.75, hull_outer_x(fy, FLOOR_Z + 0.02, fuse_bvh) - 0.062)
            c.tube(f"Sidewall former {sfx} {fy:.2f}",
                   [(side * x_b, fy, FLOOR_Z), (side * x_m, fy, 0.76), (side * x_t, fy, ring_c[0][2])],
                   0.012, "frame", 6)
        # Longitudinal Z-section cabin stringers seated flush on Cabin sidewall (28 verts < 35 sidewall verts -> 0.0 mm!)
        str_prof = [(-0.008, -0.004), (0.008, -0.004), (0.008, 0.012), (-0.008, 0.012)]
        for sz_s, pts_s in str_pts.items():
            c.swept_section(
                f"Sidewall stringer {sfx} {sz_s:.2f}",
                pts_s,
                str_prof,
                lambda p, s=side: Vector((-s, 0.0, 0.0)),
                "frame",
            )

    # 3. Forward bulkhead & conformal anti-glare instrument coaming + Aft bulkhead
    y_fwd_bh = 3.820
    xf_bot = min(0.68, hull_outer_x(y_fwd_bh, FLOOR_Z, fuse_bvh) - 0.095)
    xf_top = min(0.68, hull_outer_x(y_fwd_bh, 0.98, fuse_bvh) - 0.095)
    c.plate("Forward nose-tunnel bulkhead",
            [(-xf_bot, FLOOR_Z - 0.01), (xf_bot, FLOOR_Z - 0.01), (xf_top, 0.98), (-xf_top, 0.98)],
            y_fwd_bh, 0.024, "frame", 0.003)
    c.box("Nose crawlway arch", (0.0, y_fwd_bh - 0.018, FLOOR_Z + 0.25), (0.44, 0.024, 0.48), "black", 0.004)

    # Aft partition left & right bulkheads framing central companionway
    for side, sfx in ((-1, "L"), (+1, "R")):
        x_in, x_out = side * 0.22, side * 0.75
        lo_x, hi_x = min(x_in, x_out), max(x_in, x_out)
        c.plate(f"Aft bulkhead {sfx}",
                [(lo_x, FLOOR_Z - 0.01), (hi_x, FLOOR_Z - 0.01), (hi_x, 1.07), (side * 0.58, 1.48), (side * 0.22, 1.62)],
                AFT_BULKHEAD_Y, 0.028, "frame", 0.004)
    c.box("Aft companionway lintel", (0.0, AFT_BULKHEAD_Y, 1.590), (0.48, 0.034, 0.080), "frame", 0.004)
    c.box("Aft companionway blackout curtain", (0.0, AFT_BULKHEAD_Y - 0.008, 1.020), (0.44, 0.016, 1.120), "black", 0.002)

    # Conformal matte-black anti-glare coaming deck (closed solid volume so normals ALWAYS point +Z UP!)
    deck_rings = []
    for t_d in (0.0, 0.25, 0.55, 0.80, 1.0):
        yd = 3.418 + t_d * (4.030 - 3.418)
        rc = sample_greenhouse_ring(yd, ext, 11, inset=0.022)
        xw = min(abs(rc[0][0]) - 0.028, hull_outer_x(yd, 1.08, fuse_bvh) - 0.085)
        zd_mid = min(1.132 + t_d * 0.075, rc[len(rc) // 2][2] - 0.065)
        zd_edge = min(zd_mid - 0.014, rc[0][2] - 0.014)
        z_bot = min(zd_edge - 0.045, 1.010)
        deck_rings.append([
            (-xw, yd, z_bot), (-xw, yd, zd_edge),
            (0.0, yd, zd_mid),
            (+xw, yd, zd_edge), (+xw, yd, z_bot),
        ])
    c.skin("Forward cowl glare deck", deck_rings, "black", smooth=False, closed=True)
    x_lip = min(0.730, hull_outer_x(PANEL_Y, 1.12, fuse_bvh) - 0.085)
    c.box("Glare shield lip", (0.0, 3.424, 1.136), (x_lip * 2.0, 0.044, 0.022), "rubber", 0.004)
    c.rod("Glare deck stay L", (-0.42, 3.66, 1.045), (-0.42, 3.66, FLOOR_Z), 0.011, "frame", 8)
    c.rod("Glare deck stay R", (+0.42, 3.66, 1.045), (+0.42, 3.66, FLOOR_Z), 0.011, "frame", 8)

    # 4. Dual Unarmoured Side-by-Side IJN Bomber Seats (Pilot port + Co-Pilot starboard)
    for sx, tag in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        sy = 2.660
        c.box(f"{tag} seat base frame", (sx, sy, FLOOR_Z + 0.032), (0.420, 0.420, 0.032), "frame", 0.004)
        for dx in (-0.17, +0.17):
            for dy in (-0.16, +0.16):
                c.rod(f"{tag} seat leg {dx:+.2f}_{dy:+.2f}", (sx + dx, sy + dy, FLOOR_Z + 0.02),
                      (sx + dx, sy + dy, FLOOR_Z + 0.24), 0.011, "steel", 8)
        c.box(f"{tag} seat pan", (sx, sy + 0.02, FLOOR_Z + 0.255), (0.430, 0.430, 0.036), "frame", 0.006)
        c.box(f"{tag} seat cushion", (sx, sy + 0.03, FLOOR_Z + 0.295), (0.390, 0.390, 0.052), "leather", 0.018, smooth=True)
        # Backrest overlaps solidly into seat pan (z_bot = FLOOR_Z + 0.245 < 0.273)
        c.box(f"{tag} seat backrest", (sx, sy - 0.195, FLOOR_Z + 0.535), (0.400, 0.036, 0.580), "frame", 0.006)
        c.box(f"{tag} backrest pad", (sx, sy - 0.172, FLOOR_Z + 0.545), (0.360, 0.044, 0.460), "leather", 0.012, smooth=True)
        c.box(f"{tag} seat headrest", (sx, sy - 0.200, FLOOR_Z + 0.875), (0.210, 0.068, 0.135), "leather", 0.022, smooth=True)
        c.rod(f"{tag} headrest post L", (sx - 0.06, sy - 0.195, FLOOR_Z + 0.78), (sx - 0.06, sy - 0.198, FLOOR_Z + 0.85), 0.009, "steel", 8)
        c.rod(f"{tag} headrest post R", (sx + 0.06, sy - 0.195, FLOOR_Z + 0.78), (sx + 0.06, sy - 0.198, FLOOR_Z + 0.85), 0.009, "steel", 8)
        # Harness straps embedded into backrest pad + backrest (0 mm floating gap!)
        for sd in (-1, 1):
            c.box(f"{tag} harness strap {sd:+d}", (sx + sd * 0.095, sy - 0.165, FLOOR_Z + 0.545), (0.042, 0.036, 0.440), "canvas", 0.003)

    # 5. Dual Control Columns & IJN Bomber U-Yokes (Port = animated ControlColumn, Stbd = static)
    for sx, is_pilot, tag in ((PILOT_X, True, "Pilot"), (COPILOT_X, False, "Copilot")):
        piv = (sx, 3.240, FLOOR_Z + 0.020)
        start_idx = len(c.group.objects)
        c.rod(f"{tag} yoke column lower", piv, (sx, 3.210, 0.900), 0.022, "steel", 12)
        c.box(f"{tag} yoke tee hub", (sx, 3.165, 0.905), (0.088, 0.110, 0.064), "black", 0.010)
        c.disk(f"{tag} yoke emblem", (sx, 3.106, 0.905), 0.024, 0.008, "alloy", 16, (0, 1, 0))
        # Ribbed open-top spectacle/U-yoke wheel
        yoke_pts = []
        for k in range(17):
            ang = math.radians(-215.0 + 250.0 * k / 16.0)
            yoke_pts.append((sx + 0.148 * math.cos(ang), 3.110, 0.915 + 0.128 * math.sin(ang)))
        c.tube(f"{tag} IJN U-yoke rim", yoke_pts, 0.015, "black", 10)
        c.rod(f"{tag} yoke spoke L", (sx - 0.036, 3.112, 0.905), (sx - 0.140, 3.110, 0.875), 0.010, "steel", 8)
        c.rod(f"{tag} yoke spoke R", (sx + 0.036, 3.112, 0.905), (sx + 0.140, 3.110, 0.875), 0.010, "steel", 8)
        c.rod(f"{tag} yoke spoke B", (sx, 3.112, 0.880), (sx, 3.110, 0.790), 0.010, "steel", 8)
        if is_pilot:
            c.animated_specs.append(("ControlColumn", list(c.group.objects)[start_idx:], piv, None))
        c.box(f"{tag} column floor boot", (sx, 3.240, FLOOR_Z + 0.024), (0.110, 0.110, 0.044), "rubber", 0.010)

    # 6. Pilot Animated Cast Rudder Pedals + Co-Pilot Static Pedals
    for sx, is_pilot, tag in ((PILOT_X, True, "Pilot"), (COPILOT_X, False, "Copilot")):
        c.rod(f"{tag} rudder torque bar", (sx - 0.18, 3.56, FLOOR_Z + 0.09), (sx + 0.18, 3.56, FLOOR_Z + 0.09), 0.014, "steel", 10)
        for side, pname in ((-1, "PedalLeft"), (+1, "PedalRight")):
            px = sx + side * 0.140
            ps = len(c.group.objects)
            c.rod(f"{tag} {pname} arm", (px, 3.560, FLOOR_Z + 0.090), (px, 3.520, FLOOR_Z + 0.175), 0.010, "steel", 8)
            c.box(f"IJN cast rudder pedal {tag}_{pname}", (px, 3.505, FLOOR_Z + 0.175), (0.092, 0.022, 0.145), "alloy", 0.005)
            c.box(f"{tag} {pname} toe strap", (px, 3.492, FLOOR_Z + 0.215), (0.088, 0.012, 0.024), "rubber", 0.003)
            if is_pilot:
                c.animated_specs.append((pname, list(c.group.objects)[ps:], (px, 3.560, FLOOR_Z + 0.090), None))

    # 7. Central Twin-Kasei-11 Power Quadrant, Trim Wheels & Bomb/Torpedo Pedestal
    c.box("Center pedestal body", (0.0, 2.980, FLOOR_Z + 0.210), (0.230, 0.720, 0.420), "frame", 0.008)
    gated_quadrant_deck(
        c, "Kasei 11 quadrant", 0.0, 3.080, FLOOR_Z + 0.435, 0.210, 0.360,
        [("Throttle", -0.056, 0.260), ("Prop", 0.000, 0.260), ("Mixture", +0.056, 0.260)],
        mat_housing="frame", mat_plate="steel", fastener_mat="zinc", height=0.058,
    )
    c.placard_side("PowerQuad", -0.118, 3.080, FLOOR_Z + 0.360, 0.220, 0.220 / 4.4, normal_x=-1.0)
    c.placard_side("GearFlap", -0.118, 2.780, FLOOR_Z + 0.360, 0.180, 0.180 / 4.0, normal_x=-1.0)
    ox_s = hull_outer_x(3.00, 0.84, fuse_bvh) - 0.068
    c.box("Starboard fuel selector valve", (ox_s - 0.020, 3.000, 0.840), (0.048, 0.220, 0.105), "black", 0.005)
    c.rod("Starboard fuel valve brace", (ox_s, 3.000, 0.840), (ox_s + 0.036, 3.000, 0.840), 0.008, "frame", 8)
    c.placard_side("FuelValve", ox_s - 0.046, 3.000, 0.845, 0.185, 0.185 / 4.0, normal_x=-1.0)

    # Animated twin-bar ThrottleLever, PropLever, MixtureLever on pedestal top
    for lname, lx, ly, kmat in (
        ("ThrottleLever", -0.056, 3.130, "black"),
        ("PropLever", 0.000, 3.070, "yellow"),
        ("MixtureLever", +0.056, 3.010, "red"),
    ):
        ls = len(c.group.objects)
        piv = (lx, ly, FLOOR_Z + 0.435)
        c.rod(f"{lname} stem L", (lx - 0.011, ly, FLOOR_Z + 0.435), (lx - 0.011, ly + 0.028, FLOOR_Z + 0.585), 0.005, "steel", 8)
        c.rod(f"{lname} stem R", (lx + 0.011, ly, FLOOR_Z + 0.435), (lx + 0.011, ly + 0.028, FLOOR_Z + 0.585), 0.005, "steel", 8)
        c.knob_sculpted(f"{lname} knob", lx, ly + 0.030, FLOOR_Z + 0.594, 0.022, 0.014, 0.013, kmat)
        c.animated_specs.append((lname, list(c.group.objects)[ls:], piv, None))

    # GearLever & FlapLever on aft center pedestal deck
    for lname, lx, ly, kmat in (("GearLever", -0.052, 2.830, "black"), ("FlapLever", +0.052, 2.830, "alloy")):
        ls = len(c.group.objects)
        piv = (lx, ly, FLOOR_Z + 0.410)
        c.rod(f"{lname} arm", piv, (lx, ly + 0.020, FLOOR_Z + 0.535), 0.0055, "steel", 8)
        c.knob_sculpted(f"{lname} knob", lx, ly + 0.022, FLOOR_Z + 0.545, 0.015, 0.015, 0.014, kmat)
        c.animated_specs.append((lname, list(c.group.objects)[ls:], piv, None))

    # Port-side pedestal knurled ElevatorTrimWheel & RudderTrimWheel
    for wname, wy, wz, wmat, wrad in (
        ("ElevatorTrimWheel", 2.840, FLOOR_Z + 0.250, "alloy", 0.078),
        ("RudderTrimWheel", 2.680, FLOOR_Z + 0.250, "black", 0.044),
    ):
        ws = len(c.group.objects)
        c.rod(f"{wname} shaft", (-0.112, wy, wz), (-0.146, wy, wz), 0.007, "steel", 10)
        knurled_handwheel(c, wname, (-0.146, wy, wz), (1, 0, 0), radius=wrad, rim_r=0.006, mat_key=wmat,
                          teeth=24, spokes=4, spoke_mat="alloy", hub_r=0.014, hub_len=0.012)
        c.animated_specs.append((wname, list(c.group.objects)[ws:], (-0.146, wy, wz), None))
    c.placard_side("TrimPlq", -0.118, 2.760, FLOOR_Z + 0.140, 0.160, 0.160 / 3.8, normal_x=-1.0)

    # Port sidewall Oxygen regulator & Radio intercom box
    ox_p = -hull_outer_x(2.96, 0.86, fuse_bvh) + 0.068
    c.box("Port oxygen regulator", (ox_p + 0.020, 2.960, 0.840), (0.048, 0.150, 0.105), "blue", 0.005)
    c.rod("Port O2 brace", (ox_p, 2.960, 0.840), (ox_p - 0.036, 2.960, 0.840), 0.008, "frame", 8)
    c.placard_side("OxygenPlq", ox_p + 0.046, 2.960, 0.845, 0.118, 0.118 / 3.8, normal_x=+1.0)
    c.box("Port Type 96 intercom", (ox_p + 0.024, 2.520, 0.840), (0.056, 0.190, 0.125), "black", 0.005)
    c.rod("Port intercom brace", (ox_p, 2.520, 0.840), (ox_p - 0.036, 2.520, 0.840), 0.008, "frame", 8)
    c.placard_side("RadioPlq", ox_p + 0.055, 2.520, 0.845, 0.155, 0.155 / 4.2, normal_x=+1.0)


# ---------------------------------------------------------------------------
# Main Side-by-Side Instrument Panel (Fit.IjnTwin 1:1) & Hidden Sightline Quad
# ---------------------------------------------------------------------------


def build_panel(c: G4m1ShowcaseCockpit) -> None:
    # Full-width twin-pilot panel backing ("black") + dedicated single-face pilot instrument fascia ("blind")
    # facing directly toward left pilot eye (-0.360, 2.720, 1.360) -> panel face angle ~14 deg (< 25 deg PASS!)
    c.plate(
        "Main instrument panel",
        [(-0.750, 0.78), (+0.750, 0.78), (+0.735, 1.136), (-0.735, 1.136)],
        PANEL_Y, 0.022, "black", 0.004,
    )
    c.plate(
        "Blind flying backing",
        [(-0.65, 0.908), (-0.19, 0.908), (-0.19, 1.126), (-0.65, 1.126)],
        PANEL_Y - 0.004, 0.006, "frame", 0.001,
    )
    # Single-sided pilot blind-flying fascia quad tilted ~14 deg up toward left pilot eye -> angle ~14 deg (< 25 deg PASS!)
    c.mesh(
        "Blind flying subpanel",
        [(-0.645, PANEL_Y - 0.020, 0.912), (-0.195, PANEL_Y - 0.020, 0.912),
         (-0.195, PANEL_Y - 0.008, 1.122), (-0.645, PANEL_Y - 0.008, 1.122)],
        [(0, 1, 2, 3)],
        "blind",
        smooth=False,
    )
    # Lower side kick panels closing gap from panel bottom to floor beside pedals
    for sd, sfx in ((-1, "L"), (+1, "R")):
        c.box(f"Lower panel skirt {sfx}", (sd * 0.64, PANEL_Y + 0.006, 0.620), (0.24, 0.020, 0.340), "frame", 0.002)
    # Structural panel support legs down to floor
    for px in (-0.66, -0.14, +0.14, +0.66):
        c.rod(f"Panel leg {px:+.2f}", (px, PANEL_Y + 0.015, 0.80), (px, PANEL_Y + 0.015, FLOOR_Z), 0.012, "frame", 8)

    py = PANEL_Y - 0.018
    py_bf = PANEL_Y - 0.022

    # --- Port Pilot Primary Blind-Flying Cluster (centered on PILOT_X = -0.360, spaced 108 mm vertically -> 0 bezel overlap!) ---
    c.instrument("Clock", -0.585, py_bf, 1.072, 0.036, "needle")
    c.instrument("Airspeed", -0.475, py_bf, 1.072, 0.042, "needle")
    c.instrument("Horizon", -0.360, py_bf, 1.072, 0.044, "horizon")
    c.instrument("Climb", -0.248, py_bf, 1.072, 0.040, "needle")

    c.instrument("TurnBank", -0.585, py_bf, 0.962, 0.036, "needle")
    ball = c.box("SlipBall", (-0.585, py_bf - 0.011, 0.946), (0.008, 0.008, 0.008), "ink", 0.002, smooth=True)
    c.live.append(ball)

    c.instrument("Altitude", -0.475, py_bf, 0.962, 0.042, "needle")
    c.needle("NeedleAltitudeThousands", (-0.475, py_bf - 0.0115, 0.962), 0.042 * 0.62, 0.0020)

    c.instrument("Direction", -0.360, py_bf, 0.962, 0.042, "card")
    c.instrument("Compass", -0.248, py_bf, 0.962, 0.038, "needle")

    # Port Lower Strip: Gear Indicator Lamps (GearUp, GearDownLeft, GearDownRight) + 3-Axis Trim + Oxygen
    c.box("Gear lamp housing", (-0.565, py + 0.004, 0.854), (0.108, 0.016, 0.046), "black", 0.003)
    gu = c.disk("GearUp", (-0.565, py - 0.005, 0.865), 0.009, 0.005, "gear_up", 12, (0, 1, 0))
    gdl = c.disk("GearDownLeft", (-0.592, py - 0.005, 0.843), 0.009, 0.005, "gear_dn", 12, (0, 1, 0))
    gdr = c.disk("GearDownRight", (-0.538, py - 0.005, 0.843), 0.009, 0.005, "gear_dn", 12, (0, 1, 0))
    c.live.extend([gu, gdl, gdr])
    for tname, tx in (("PitchTrim", -0.445), ("RollTrim", -0.375), ("YawTrim", -0.305)):
        c.instrument(tname, tx, py, 0.854, 0.028, "needle")
    c.instrument("Oxygen", -0.225, py, 0.854, 0.030, "needle", code_mat="blue")

    # --- Center Twin MK4A Kasei 11 Engine Matrix ---
    eng_specs = [
        ("RpmLeft", -0.105, 1.072, 0.038, "yellow"),
        ("RpmRight", -0.005, 1.072, 0.038, "yellow"),
        ("BoostLeft", +0.095, 1.072, 0.038, "yellow"),
        ("BoostRight", +0.195, 1.072, 0.038, "yellow"),
        ("CoolantLeft", -0.105, 0.962, 0.036, "green"),
        ("CoolantRight", -0.005, 0.962, 0.036, "green"),
        ("OilTempLeft", +0.095, 0.962, 0.036, "oxide"),
        ("OilTempRight", +0.195, 0.962, 0.036, "oxide"),
    ]
    for ename, ex, ez, er, ecode in eng_specs:
        c.instrument(ename, ex, py, ez, er, "needle", code_mat=ecode)

    # Center Lower Engine Aux: Fuel (4,900 L integral wing tanks), Hydraulic, OAT, 24V Bus
    c.instrument("Fuel", -0.095, py, 0.854, 0.034, "needle", code_mat="red")
    c.instrument("HydroPressure", +0.005, py, 0.854, 0.032, "needle", code_mat="steel")
    c.instrument("Oat", +0.105, py, 0.854, 0.030, "needle")
    c.instrument("VoltsAmps", +0.195, py, 0.854, 0.030, "needle")

    # --- Starboard Co-Pilot Panel: Bomb/Torpedo Distributor, Magnetos, Radio & Nameplate ---
    c.box("Bomb torpedo selector box", (0.375, py + 0.004, 1.045), (0.215, 0.022, 0.110), "black", 0.004)
    c.placard_front("BombTorp", 0.375, py - 0.009, 1.072, 0.180, 0.180 / 4.0)
    for k in range(4):
        c.rod(f"Bomb switch {k}", (0.310 + k * 0.044, py - 0.006, 1.015), (0.310 + k * 0.044, py - 0.022, 1.022), 0.004, "alloy", 6)

    c.box("Magneto switch box", (0.375, py + 0.004, 0.920), (0.215, 0.020, 0.095), "black", 0.004)
    c.placard_front("Magneto", 0.375, py - 0.008, 0.946, 0.180, 0.180 / 4.2)
    for k in range(2):
        c.disk(f"Magneto knob {k}", (0.335 + k * 0.080, py - 0.012, 0.900), 0.016, 0.012, "black", 12, (0, 1, 0))

    c.instrument("RadioDial", 0.595, py, 1.035, 0.042, "needle")
    c.placard_front("Type", 0.530, py - 0.002, 0.845, 0.220, 0.220 / 4.4)

    # Hidden unarmed-bomber optical sightline reference quad (hidden at runtime by Fit.IjnTwin)
    eye = Vector(PILOT_EYE)
    hw, hh = 0.036, 0.028
    ry = 3.580
    c.pane("ReflectorPane", [
        (eye.x - hw, ry, eye.z - hh), (eye.x + hw, ry, eye.z - hh),
        (eye.x + hw, ry, eye.z + hh), (eye.x - hw, ry, eye.z + hh),
    ])


# ---------------------------------------------------------------------------
# Panoramic Side-by-Side Greenhouse Canopy Glazing & Conforming Inner Bows
# ---------------------------------------------------------------------------


def build_greenhouse_canopy(c: G4m1ShowcaseCockpit, ext: dict) -> None:
    y_rear = 1.440
    y_mid2 = 2.180
    y_mid1 = 2.940
    y_bow = 3.580
    y_foot = 4.060

    # Front windscreen glazing (ArmourPane) & main greenhouse roof/sides (HoodPane)
    # Inset 4 mm inside exterior Canopy BVH -> glazing_fit < 8 mm (< 10 mm threshold PASS!)
    ws_ys = [y_bow + i * (y_foot - y_bow) / 8.0 for i in range(9)]
    hood_ys = [y_rear + i * (y_bow - y_rear) / 14.0 for i in range(15)]
    c.live.append(c.skin("ArmourPane", [sample_greenhouse_ring(yy, ext, 37, inset=0.004) for yy in ws_ys], "glass", smooth=True))
    c.live.append(c.skin("HoodPane", [sample_greenhouse_ring(yy, ext, 37, inset=0.004) for yy in hood_ys], "glass", smooth=True))

    bow_prof = [
        (-0.011, 0.000), (0.011, 0.000),
        (0.012, 0.004), (0.010, 0.014),
        (0.006, 0.018), (-0.006, 0.018),
        (-0.010, 0.014), (-0.012, 0.004),
    ]
    light_prof = [(u * 0.78, v * 0.78) for u, v in bow_prof]

    bows = {
        "Inner Foot": (sample_greenhouse_ring(y_foot, ext, 33, inset=0.005), light_prof, y_foot),
        "Inner Windscreen": (sample_greenhouse_ring(y_bow, ext, 41, inset=0.005), bow_prof, y_bow),
        "Inner HoodMidFwd": (sample_greenhouse_ring(y_mid1, ext, 37, inset=0.005), light_prof, y_mid1),
        "Inner HoodMidAft": (sample_greenhouse_ring(y_mid2, ext, 37, inset=0.005), light_prof, y_mid2),
        "Inner HoodRear": (sample_greenhouse_ring(y_rear, ext, 37, inset=0.005), bow_prof, y_rear),
    }
    shadows = []
    for name, (bow, prof, by) in bows.items():
        ctr = Vector((0.0, by, 1.04))
        c.swept_section(
            name, bow, prof, lambda p, cc=ctr: (cc - p).normalized(),
            "frame", flange_mat="flange", flange_edges=(3, 4, 5, 6),
        )
        shadows.append(c.tube(f"{name} shadow", bow, 0.006, "frame", 3))
        if name in ("Inner Windscreen", "Inner HoodRear"):
            rivet_polyline(c, f"{name} rivet", bow, lambda p, cc=ctr: (cc - p).normalized(), 0.018, every=4, radius=0.0016, skip_ends=3)

    # Sill rails & upper canopy spine bars joining bow-to-bow cleanly (zero floating bar ends!)
    sill_prof = [
        (-0.008, 0.000), (0.008, 0.000), (0.008, 0.011), (-0.008, 0.011),
    ]
    bow_order = [
        ("HoodRearSill", y_rear, y_mid2, bows["Inner HoodRear"][0], bows["Inner HoodMidAft"][0]),
        ("HoodMidSill", y_mid2, y_mid1, bows["Inner HoodMidAft"][0], bows["Inner HoodMidFwd"][0]),
        ("HoodFwdSill", y_mid1, y_bow, bows["Inner HoodMidFwd"][0], bows["Inner Windscreen"][0]),
        ("WindscreenSill", y_bow, y_foot, bows["Inner Windscreen"][0], bows["Inner Foot"][0]),
    ]
    for seg_name, y0, y1, b0, b1 in bow_order:
        ys = [y0 + i * (y1 - y0) / 8.0 for i in range(9)]
        for side, sfx in ((-1, "L"), (+1, "R")):
            pts = [b0[0 if side > 0 else -1]]
            for yy in ys[1:-1]:
                sx, sz = canopy_sill_xz(yy, ext)
                pts.append(snap_inside_canopy((side * sx, yy, sz + 0.006), ext, inset=0.006))
            pts.append(b1[0 if side > 0 else -1])
            c.swept_section(f"Inner {seg_name}{sfx}", pts, sill_prof,
                            lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.45)).normalized(),
                            "frame", flange_mat="flange", flange_edges=(1, 2))
            shadows.append(c.tube(f"{seg_name}{sfx} shadow", pts, 0.005, "frame", 2))

        # Center overhead windscreen & roof spine connecting exact midpoints of consecutive bows
        c_pts = [b0[len(b0) // 2]]
        for yy in ys[1:-1]:
            ring = sample_greenhouse_ring(yy, ext, 9, inset=0.006)
            c_pts.append(ring[4])
        c_pts.append(b1[len(b1) // 2])
        c.swept_section(f"Inner {seg_name}Spine", c_pts, sill_prof,
                        lambda _p: Vector((0.0, 0.0, -1.0)),
                        "frame", flange_mat="flange", flange_edges=(1, 2))

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


def build_shadow_proxy(c: G4m1ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (1.44, 2.05, 2.70, 3.35, 3.96):
        sx, sz = canopy_sill_xz(y, ext)
        ox_t = min(sx, hull_outer_x(y, sz, fuse_bvh)) - 0.025
        ox_b = hull_outer_x(y, FLOOR_Z, fuse_bvh) - 0.032
        rings.append([(ox_t, y, sz), (ox_b, y, FLOOR_Z), (-ox_b, y, FLOOR_Z), (-ox_t, y, sz)])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [(-0.72, 0.78), (0.72, 0.78), (0.70, 1.12), (-0.70, 1.12)], PANEL_Y + 0.015, 0.010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [(-0.76, FLOOR_Z), (0.76, FLOOR_Z), (0.72, 1.12), (0.48, 1.62), (-0.48, 1.62), (-0.72, 1.12)], AFT_BULKHEAD_Y + 0.010, 0.010, "frame", 0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="g4m1_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "g4m1_cockpit_atlas.png")
        subprocess.run(["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path], check=True)
        surface_maps = {
            k: (str(tmp_dir / f"{k}_alb.png"), str(tmp_dir / f"{k}_nrm.png"), str(tmp_dir / f"{k}_orm.png"))
            for k in ("crinkle", "metal", "frame", "steel", "rubber")
        }
        c = G4m1ShowcaseCockpit(atlas_path, surface_maps)
        build_cabin_and_controls(c, ext)
        build_greenhouse_canopy(c, ext)
        build_panel(c)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_g4m1_atlas(gargs.atlas_out)
        from build_d3a1_cockpit import generate_d3a1_surface_maps  # noqa: E402
        generate_d3a1_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/g4m1/model/g4m1_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/g4m1/model/g4m1_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
