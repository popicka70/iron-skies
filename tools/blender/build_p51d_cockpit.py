"""Build the showcase North American P-51D-25 Mustang cockpit GLB.

Refitted directly to the rebuilt `p51d-25_lod0.glb` canopy, windscreen,
and fuselage BVH surfaces so all glazing, framing, cowling shoulders, and
tub walls fit seamlessly with zero exterior clipping while keeping every
live gauge and control binding in `FighterCockpit.cs` intact.
100% original procedural geometry and 2K dial artwork (Protected, ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
        --python-exit-code 1 --python tools/blender/build_p51d_cockpit.py
"""

from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Standalone 2K USAAF P-51D-25 Showcase Dial & Placard Atlas Generator
# (runs under system python3 + Pillow; invoked automatically by Blender build)
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 340
ATLAS_COLS = 6
TILE_ART = 512

P51_DIALS = {
    "Airspeed": ("AIR SPEED", "M.P.H.", (0, 100, 200, 300, 400, 500, 600),
                 (-144, -96, -48, 0, 48, 96, 144), 5),
    "Altitude": ("ALTITUDE", "100 FEET", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "1000 FT", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Horizon": ("", "", (), (), 1),
    "Turn": ("TURN & BANK", "L                 R", (), (), 1),
    "Direction": ("", "", (), (), 1),
    "Compass": ("", "", ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"),
                tuple(range(0, 360, 30)), 3),
    "Climb": ("VERTICAL SPEED", "1000 FT / MIN", ("6", "4", "2", "1", "0", "1", "2", "4", "6"),
              (-139, -107, -71, -43, 0, 43, 71, 107, 139), 2),
    "Rpm": ("TACHOMETER", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
            tuple(-135 + 270 * v / 35 for v in range(0, 36, 5)), 5),
    "Boost": ("MANIFOLD PRESS", "IN. HG", (10, 20, 30, 40, 50, 60, 70, 80),
              tuple(-135 + 270 * v / 70 for v in range(0, 71, 10)), 5),
    "Coolant": ("COOLANT TEMP", "°C", (0, 20, 40, 60, 80, 100, 120, 140),
                tuple(-135 + 270 * v / 140 for v in range(0, 141, 20)), 2),
    "OilTemp": ("OIL TEMP", "°C", (0, 20, 40, 60, 80, 100, 120),
                tuple(range(-135, 136, 45)), 4),
    "Fuel": ("WING TANK", "U.S. GAL", (0, 20, 40, 60, 80, 92),
             tuple(-135 + 270 * v / 92 for v in (0, 20, 40, 60, 80, 92)), 4),
    "FuelRear": ("FUSELAGE TANK", "U.S. GAL", (0, 20, 40, 60, 85),
                 (-135, -72, -8, 56, 135), 4),
    "OilPressure": ("OIL PRESS", "P.S.I.", (0, 25, 50, 75, 100),
                    (-135, -67.5, 0, 67.5, 135), 5),
    "FuelPressure": ("FUEL PRESS", "P.S.I.", (0, 5, 10, 15, 20),
                     (-135, -67.5, 0, 67.5, 135), 5),
    "Oxygen": ("OXYGEN", "P.S.I. x100", (0, 1, 2, 3, 4, 5),
               (-135, -81, -27, 27, 81, 135), 5),
    "Clock": ("ELAPSED", "8 DAYS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "Suction": ("SUCTION", "IN. HG", (0, 2, 4, 6, 8, 10),
                (-135, -81, -27, 27, 81, 135), 2),
    "Carb": ("CARB AIR", "°C", (-40, -20, 0, 20, 40, 60, 80),
             tuple(-135 + 270 * (v + 40) / 120 for v in (-40, -20, 0, 20, 40, 60, 80)), 2),
    "Hydraulic": ("HYDRAULIC", "P.S.I.", (0, 500, 1000, 1500),
                  (-135, -45, 45, 135), 5),
}

P51_ARCS = {
    "Airspeed": [(98, 146, (198, 46, 36))],                                         # Vne ~505 MPH
    "Rpm": [(4, 73, (56, 144, 62)), (73, 96, (214, 168, 42)), (96, 135, (198, 46, 36))],
    "Boost": [(-77, 4, (56, 144, 62)), (4, 62, (214, 168, 42)), (62, 135, (198, 46, 36))],
    "Coolant": [(-19, 77, (56, 144, 62)), (77, 98, (214, 168, 42)), (98, 135, (198, 46, 36))],
    "OilTemp": [(-45, 56, (56, 144, 62)), (56, 90, (214, 168, 42)), (90, 135, (198, 46, 36))],
    "Fuel": [(-135, -91, (198, 46, 36))],
    "FuelRear": [(-135, -90, (198, 46, 36))],
    "OilPressure": [(-135, -54, (198, 46, 36)), (27, 108, (56, 144, 62))],
    "FuelPressure": [(27, 108, (56, 144, 62))],
    "Suction": [(-35, -18, (56, 144, 62))],
    "Hydraulic": [(9, 63, (56, 144, 62))],
    "Oxygen": [(-135, -108, (198, 46, 36))],
}

P51_LUMINOUS = {"Airspeed", "Horizon", "Climb", "Altitude", "AltitudeThousands", "Direction", "Turn", "Compass", "Rpm", "Boost", "Clock"}

P51_AN_CODES = {
    "Airspeed": "AN 5736-1",
    "Altitude": "AN 5760-4B",
    "Climb": "AN 5825-1",
    "Turn": "AN 5820-1",
    "Rpm": "AN 5530-2",
    "Boost": "AN 5770-2",
    "Coolant": "AN 5790-6",
    "OilTemp": "AN 5795-6",
    "Fuel": "AN 5772-4",
    "Suction": "AN 5771-1",
    "Hydraulic": "AN 5771-4",
    "Oxygen": "AN 6021-1A",
}

P51_STATIC_POINTERS = {
    "OilPressure": 67.5,
    "FuelPressure": 67.5,
    "Oxygen": 65.0,
    "Suction": -27.0,
    "Carb": 0.0,
    "Hydraulic": 45.0,
}

P51_PLACARDS = {
    "Sight": ("K-14A GYRO SIGHT", "RANGE  /  WINGSPAN"),
    "Gear": ("LANDING GEAR", "UP  -  NEUTRAL  -  DOWN"),
    "Trim": ("TRIM TABS", "RUDDER  /  ELEV  /  AIL"),
    "Power": ("ENGINE CONTROLS", "THROTTLE  /  RPM  /  MIX"),
    "Electrical": ("SWITCH PANEL", "BAT  -  GEN  -  LIGHTS"),
    "Radio": ("SCR-522-A", "A    B    C    D    OFF"),
    "Limits": ("P-51D-25-NA", "MAX DIVING  505  M.P.H."),
    "Release": ("CANOPY EMERGENCY", "PULL  RED  HANDLE"),
    "FuelSelector": ("FUEL SELECTOR", "L.WING - R.WING - FUS - OFF"),
    "Flaps": ("WING FLAPS", "UP  10  20  30  40  50"),
    "OxygenReg": ("OXYGEN DILUTER", "AUTO MIX  /  100%"),
    "Armament": ("ARMAMENT", "GUNS  /  SIGHT  /  ROCKETS"),
    "Ignition": ("MAGNETO SWITCH", "OFF  -  R  -  L  -  BOTH"),
    "CoolantDoor": ("RADIATOR FLAPS", "AUTO  -  OPEN  -  CLOSE"),
    "FootRest": ("KEEP FEET ON PEDALS", "NO STEP"),
}

P51_SLOTS = {key: i for i, key in enumerate(P51_DIALS)}
P51_SLOTS.update({key: i for i, key in enumerate(P51_PLACARDS, len(P51_SLOTS))})
assert len(P51_SLOTS) <= ATLAS_COLS * ATLAS_COLS, f"Atlas overflow: {len(P51_SLOTS)}"


def write_p51d_atlas(output_path: str) -> None:
    """Render high-detail 2K USAAF P-51D-25 instrument faces and etched placards."""
    import random
    from PIL import Image, ImageDraw, ImageFont

    fonts = {
        sz: ImageFont.load_default(size=sz)
        for sz in (14, 16, 18, 20, 22, 24, 26, 28, 32, 36, 42, 46, 52)
    }

    def draw_text(draw, pt, text, sz, col):
        draw.text(pt, str(text), font=fonts[sz], fill=col, anchor="mm")

    def radial_shadow(tile):
        c = TILE_ART * 0.5
        inv_c = 1.0 / c
        px = tile.load()
        for y in range(TILE_ART):
            dy = (y - c) * inv_c
            dy2 = dy * dy
            for x in range(TILE_ART):
                dx = (x - c) * inv_c
                r = math.sqrt(dx * dx + dy2)
                if r > 0.74:
                    t = min(1.0, (r - 0.74) / 0.26)
                    shade = 1.0 - 0.48 * (t * t)
                else:
                    shade = 1.0 + 0.05 * (1.0 - r / 0.74)
                bezel_dir = max(0.0, (-dx * 0.35 - dy * 0.85))
                if r > 0.80:
                    t2 = min(1.0, (r - 0.80) / 0.20)
                    shade *= 1.0 - 0.22 * t2 * bezel_dir
                r0, g0, b0 = px[x, y]
                px[x, y] = (
                    max(0, min(255, int(r0 * shade))),
                    max(0, min(255, int(g0 * shade))),
                    max(0, min(255, int(b0 * shade))),
                )

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (24, 26, 24))
    c = TILE_ART * 0.5

    def paste_tile(idx, tile):
        small = tile.resize((ATLAS_CELL - 4, ATLAS_CELL - 4), Image.Resampling.LANCZOS)
        atlas.paste(small, ((idx % ATLAS_COLS) * ATLAS_CELL + 2, (idx // ATLAS_COLS) * ATLAS_CELL + 2))

    # 1. Instrument dials
    for idx, (name, spec) in enumerate(P51_DIALS.items()):
        rng = random.Random(idx * 131 + 7)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(22, 31) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((TILE_ART, TILE_ART), Image.Resampling.BICUBIC)
        fine_l = fine.resize((TILE_ART, TILE_ART), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (TILE_ART, TILE_ART))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(TILE_ART):
            for xx in range(TILE_ART):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(12, v), max(13, v + 1), max(12, v - 1))
        draw = ImageDraw.Draw(tile)
        if name in P51_LUMINOUS:
            ink = (234, 236, 198)
            muted = (170, 174, 146)
        else:
            ink = (224, 222, 206)
            muted = (158, 158, 144)

        def pt(deg, rad):
            a = math.radians(deg)
            return c + rad * math.sin(a), c - rad * math.cos(a)

        label, unit, marks, angles, divs = spec
        # Subtle outer dial mask ring
        draw.ellipse((14, 14, TILE_ART - 14, TILE_ART - 14), outline=(44, 46, 44), width=4)

        # Colored operational limit arcs (PIL 0 deg = 3 o'clock, so subtract 90 from CW-from-12)
        for a0, a1, col in P51_ARCS.get(name, []):
            draw.arc((36, 36, TILE_ART - 36, TILE_ART - 36), a0 - 90, a1 - 90, fill=col, width=10)

        # Scale ticks & numerals
        for j, (mark, angle) in enumerate(zip(marks, angles)):
            p_out = pt(angle, 220)
            p_in = pt(angle, 186)
            draw.line((p_out, p_in), fill=ink, width=5)
            num_r = 148 if len(marks) <= 10 else 156
            num_sz = 36 if len(marks) <= 8 else (32 if len(marks) <= 10 else 28)
            draw_text(draw, pt(angle, num_r), mark, num_sz, ink)
            end = angles[j + 1] if j + 1 < len(angles) else (
                angles[0] + 360 if name in {"Altitude", "AltitudeThousands", "Compass", "Clock"} else angle
            )
            if end > angle and divs > 1:
                for k in range(1, divs):
                    sub_a = angle + (end - angle) * k / divs
                    sub_in = 198 if (divs == 5 and k % 2 == 0) else 206
                    draw.line((pt(sub_a, 220), pt(sub_a, sub_in)), fill=muted, width=3)

        # Special dial artwork
        if name == "Horizon":
            for a in range(-60, 61, 15):
                w = 6 if a % 30 == 0 else 4
                draw.line((pt(a, 220), pt(a, 194 if a % 30 == 0 else 204)), fill=ink, width=w)
            draw.polygon([(c - 12, 54), (c + 12, 54), (c, 74)], fill=ink)
        elif name == "Turn":
            # Inclinometer curved glass tube at lower center
            draw.arc((106, 212, 406, 356), 34, 146, fill=(44, 46, 42), width=32)
            draw.arc((114, 220, 398, 348), 36, 144, fill=(142, 148, 136), width=22)
            for cx_l in (c - 22, c + 22):
                draw.line((cx_l, 326, cx_l, 354), fill=(24, 24, 22), width=5)
            # Upper doghouse reference marks
            for tx in (c - 64, c, c + 64):
                draw.rectangle((tx - 6, 74, tx + 6, 102), fill=ink)
        elif name == "Altitude":
            # Kollsman barometric pressure window at 3 o'clock
            draw.rounded_rectangle((334, 232, 412, 280), radius=6, fill=(16, 18, 16), outline=muted, width=2)
            draw_text(draw, (373, 256), "29.92", 18, ink)
        elif name == "Oxygen":
            # Flow indicator blinker box at top center
            draw.rounded_rectangle((204, 114, 308, 162), radius=8, fill=(18, 20, 18), outline=muted, width=2)
            draw.ellipse((238, 122, 274, 154), fill=(190, 198, 178))

        if label:
            draw_text(draw, (c, 184 if name != "Oxygen" else 196), label, 22 if len(label) > 11 else 26, muted)
        if unit:
            draw_text(draw, (c, 324 if name != "Turn" else 224), unit, 22, ink)
        if name in P51_AN_CODES:
            draw_text(draw, (c, 450), P51_AN_CODES[name], 14, (124, 124, 112))

        # Draw crisp static needles for non-telemetry auxiliary dials so they look alive
        if name in P51_STATIC_POINTERS:
            pa = P51_STATIC_POINTERS[name]
            tip = pt(pa, 176)
            tail = pt(pa + 180, 44)
            draw.line((tail, tip), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=muted, width=3)
        elif name == "Clock":
            for ang, r_l, w_l in ((-55, 115, 10), (72, 170, 7), (15, 190, 3)):
                draw.line((c, c, *pt(ang, r_l)), fill=ink, width=w_l)
            draw.ellipse((c - 12, c - 12, c + 12, c + 12), fill=(36, 38, 36), outline=muted, width=2)

        radial_shadow(tile)
        paste_tile(idx, tile)

    # 2. Etched USAAF black-anodized & aluminum data placards
    for name, (top_txt, bot_txt) in P51_PLACARDS.items():
        idx = P51_SLOTS[name]
        tile = Image.new("RGB", (TILE_ART, TILE_ART), (22, 24, 22))
        draw = ImageDraw.Draw(tile)
        draw.rounded_rectangle((12, 24, TILE_ART - 12, TILE_ART - 24), radius=18,
                               fill=(28, 30, 28), outline=(188, 186, 166), width=5)
        draw.rounded_rectangle((24, 36, TILE_ART - 24, TILE_ART - 36), radius=12,
                               outline=(118, 118, 104), width=2)
        # Corner rivet heads
        for rx, ry in ((40, 52), (TILE_ART - 40, 52), (40, TILE_ART - 52), (TILE_ART - 40, TILE_ART - 52)):
            draw.ellipse((rx - 9, ry - 9, rx + 9, ry + 9), fill=(160, 164, 152), outline=(64, 66, 60), width=2)
        top_sz = 36 if len(top_txt) > 13 else (42 if len(top_txt) > 9 else 46)
        bot_sz = 28 if len(bot_txt) > 18 else 32
        draw_text(draw, (c, 184), top_txt, top_sz, (232, 230, 212))
        draw.line((56, 256, TILE_ART - 56, 256), fill=(142, 142, 126), width=3)
        draw_text(draw, (c, 336), bot_txt, bot_sz, (196, 194, 174))
        paste_tile(idx, tile)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    atlas.save(output_path)


if "--make-atlas" in sys.argv:
    idx = sys.argv.index("--make-atlas")
    write_p51d_atlas(sys.argv[idx + 1])
    sys.exit(0)


# ---------------------------------------------------------------------------
# Blender Showcase Cockpit Builder
# ---------------------------------------------------------------------------

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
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
from build_spitfire_cockpit import bake_contact_ao  # noqa: E402


# Pilot station fit (2026-12-10 pilot review). The bubble's inner crown peaks at
# y = +0.55 m and is only z = 0.83 m above the old y = -0.10 m eye (82 mm of glass
# over the eye: the head would pierce the hood). The earlier fix moved the dash
# 0.18 m aft to meet that eye instead of moving the pilot forward. Move the pilot
# station (seat, controls, consoles, panel and K-14A) forward by PILOT_DY: the eye
# becomes y = +0.08 m (143 mm of glass above it) and the panel returns to its
# original station. PANEL_DZ drops the panel/coaming group so the glare shield runs
# level into the windscreen base (coaming z 0.672 -> 0.602, base 0.600) instead of
# rising above the eye-to-windscreen-base sightline; the K-14A reflector stays on the
# eye and its pedestal grows to keep it seated on the coaming.
PILOT_DY = 0.18
PANEL_DZ = -0.070
# The cockpit HoodPane follows the exterior bubble down the inner face of the
# CanopyHoodFrame skirt (the first exterior surface outboard) to this height above
# the cockpit sill, where one slim lower canopy frame closes it (no rail floating
# across the glass).
HOOD_SILL_RISE = 0.034
HOOD_SKIRT_STEPS = 5


def _bvh_from_objects(objs: list[bpy.types.Object]) -> BVHTree:
    verts: list[Vector] = []
    tris: list[tuple[int, int, int]] = []
    offset = 0
    for obj in objs:
        if obj is None or obj.type != "MESH":
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        mw = obj.matrix_world
        verts.extend(mw @ v.co for v in mesh.vertices)
        tris.extend((t.vertices[0] + offset, t.vertices[1] + offset, t.vertices[2] + offset)
                    for t in mesh.loop_triangles)
        offset += len(mesh.vertices)
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def load_exterior_bvhs(exterior_path: Path) -> dict[str, BVHTree]:
    """Import exterior LOD0 briefly to extract exact BVHs for canopy & fuselage."""
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Could not import exterior {exterior_path}: {res}")
    required = ("Canopy", "CanopyHoodGlass", "CanopyHoodFrame", "FuselageCenter", "FuselageFront", "FuselageRear")
    for name in required:
        if bpy.data.objects.get(name) is None:
            raise RuntimeError(f"Exterior {exterior_path} missing {name}")
    return {
        "canopy": _bvh_from_objects([bpy.data.objects["Canopy"]]),
        "hood_glass": _bvh_from_objects([bpy.data.objects["CanopyHoodGlass"]]),
        "hood_frame": _bvh_from_objects([bpy.data.objects["CanopyHoodFrame"]]),
        "fuselage_center": _bvh_from_objects([bpy.data.objects["FuselageCenter"]]),
        "hull_all": _bvh_from_objects([
            bpy.data.objects[n] for n in ("Canopy", "CanopyHoodGlass", "CanopyHoodFrame",
                                          "FuselageCenter", "FuselageFront", "FuselageRear", "ExteriorStatic")
            if bpy.data.objects.get(n) is not None
        ]),
    }


def snap_bvh(point, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(point))
    return Vector(loc) if loc is not None else Vector(point)


def sample_hood_glass_ring(y: float, bvh: BVHTree, count: int = 41, inset: float = 0.0018) -> list[tuple[float, float, float]]:
    """Sample a smooth symmetric starboard-to-port bubble canopy ring inset inside CanopyHoodGlass."""
    origin = Vector((0.0, y, 0.57))
    # Smooth analytic lower sill Z for CanopyHoodGlass (eliminates lp41 boundary facet zig-zags):
    # Rear taper (-0.51 -> z=0.608), mid cockpit (0.0 -> z=0.565), front arch (+0.96 -> z=0.478)
    t_y = max(0.0, min(1.0, (y + 0.51) / 1.47))
    z_bot = 0.608 - 0.130 * (t_y ** 0.90)
    # Find smooth outer X at z_bot by raycasting horizontally outward, falling back smoothly
    h_low, _, _, _ = bvh.ray_cast(Vector((0.0, y, z_bot)), Vector((1.0, 0.0, 0.0)), 0.7)
    if h_low is None:
        # Smooth teardrop width fallback matching lp41 CanopyHoodGlass
        x_low = 0.115 + 0.242 * math.sin(math.pi * (t_y ** 0.75) * 0.72)
    else:
        x_low = abs(h_low.x)
    ang_min = math.atan2(z_bot - origin.z, max(0.05, x_low))

    ring: list[Vector] = []
    for i in range(count):
        theta = ang_min + (math.pi - 2.0 * ang_min) * i / (count - 1)
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = bvh.ray_cast(origin, direction, 0.8)
        if hit is None:
            hit = snap_bvh(origin + direction * 0.18, bvh)
            hit = Vector((hit.x * 0.92, y, hit.z))
        inward = (origin - Vector((hit.x, y, hit.z)))
        if inward.length_squared > 1e-8:
            inward.normalize()
        pt = Vector((hit.x, y, hit.z)) + inward * inset
        ring.append(pt)
    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a = ring[i]
        b = ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        sym[i] = (x, y, z)
        sym[count - 1 - i] = (-x, y, z)
    sym[half] = (0.0, y, ring[half].z)
    return sym


def fuselage_outer_x(y: float, z: float, bvh_fc: BVHTree) -> float:
    """Return outer +X radius of FuselageCenter at (y, z) via horizontal raycast."""
    hit, _, _, _ = bvh_fc.ray_cast(Vector((0.0, y, z)), Vector((1.0, 0.0, 0.0)), 0.9)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = bvh_fc.find_nearest(Vector((0.42, y, z)))
    return abs(loc.x) if loc is not None else 0.38


def sill_z_curve(y: float) -> float:
    """Cockpit sill height along Y matching lp41 FuselageCenter opening + CanopyHoodFrame."""
    # Interpolated along FuselageCenter rim: (-0.65, 0.495) -> (0.0, 0.415) -> (0.95, 0.332)
    t = max(0.0, min(1.0, (y + 0.65) / 1.60))
    return 0.495 - 0.163 * (t ** 0.85)


def wall_x(y: float, z: float, bvh_fc: BVHTree) -> float:
    """Inner FS 34151 cockpit wall X contour strictly inside FuselageCenter."""
    outer = fuselage_outer_x(y, max(-0.12, min(0.42, z)), bvh_fc)
    # Keep inner cockpit wall 16-24 mm inside outer skin, curving in smoothly at sill
    sz = sill_z_curve(y)
    h = max(0.0, min(1.0, (z - (sz - 0.12)) / 0.12))
    sill_x = fuselage_outer_x(y, sz - 0.02, bvh_fc) - 0.020
    return min(outer - 0.020, outer - 0.020 - 0.008 * h) if z < sz else sill_x


def build(atlas: str, output: Path, exterior: Path) -> None:
    bvhs = load_exterior_bvhs(exterior)
    bvh_can = bvhs["canopy"]
    bvh_hood = bvhs["hood_glass"]
    bvh_fc = bvhs["fuselage_center"]
    bvh_hull = bvhs["hull_all"]

    reset_scene()
    collection = new_collection("HeroCockpit")

    # Authentic USAAF P-51D-25 material palette (mapped to showcase shaders in FighterCockpit.cs)
    panel = material("CockpitCrackle", (.032, .034, .032), .58)
    blind = material("CockpitBlind", (.022, .024, .022), .64)
    paint = material("CockpitPaint", (.155, .195, .105), .56, .12)        # FS 34151 Interior Green
    rail = material("CockpitFrame", (.125, .160, .085), .40, .24)         # Structural frames / ribs
    flange = material("CockpitFrameFlange", (.072, .095, .050), .38, .28)
    olive_drab = material("CockpitOliveDrab", (.068, .074, .036), .72, .06)  # ANA 613 anti-glare deck
    alclad = material("CockpitAlclad", (.52, .54, .56), .28, .84)         # Alclad 24S-T fuselage shoulder
    black = material("CockpitBakelite", (.032, .028, .025), .38)
    bakelite_brown = material("CockpitBakeliteBrown", (.065, .032, .018), .40)
    alloy = material("CockpitAlloy", (.44, .46, .44), .32, .78)
    steel = material("CockpitSteel", (.32, .34, .32), .36, .74)
    silver = material("CockpitFasteners", (.30, .31, .28), .42, .64)
    brass = material("CockpitBrass", (.36, .22, .075), .40, .72)
    red = material("CockpitRed", (.38, .028, .016), .42)
    yellow = material("CockpitYellow", (.64, .38, .030), .48)
    seat_mat = material("CockpitResin", (.14, .16, .09), .48, .22)
    pad = material("CockpitLeather", (.044, .028, .020), .66)
    webbing = material("CockpitWebbing", (.32, .26, .145), .88, double_sided=True)
    rubber = material("CockpitRubber", (.024, .026, .024), .82)
    ink = material("CockpitNeedle", (.86, .84, .68), .52)
    buff = material("CockpitBall", (.78, .70, .48), .42)
    mirror_mat = material("CockpitMirror", (.55, .58, .60), .08, .92)
    glass = material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True)
    gauge_glass = material("CockpitGaugeGlass", (.60, .70, .69), .21, alpha=.065, double_sided=True)
    armour_edge_mat = material("CockpitArmourEdge", (.085, .28, .19), .14, alpha=.56, double_sided=True)
    dial = image_material("CockpitDialAtlas", atlas, roughness=.68)

    live: list[bpy.types.Object] = []
    animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []

    def mesh(name, verts, faces, mat, smooth=False):
        return mesh_object(name, verts, faces, collection, mat, smooth=smooth)

    def smooth_shade(obj):
        for poly in obj.data.polygons:
            poly.use_smooth = True
        return obj

    def bevel(obj, width, segments=3):
        if width > 0:
            mod = obj.modifiers.new("Machined edges", "BEVEL")
            mod.width, mod.segments = width, segments
        return obj

    def skin_thickness(obj, thickness):
        mod = obj.modifiers.new("Skin thickness", "SOLIDIFY")
        mod.thickness = thickness
        mod.offset = 0
        return obj

    def block(name, pos, size, mat, edge=.003, rotation=(0, 0, 0)):
        return bevel(box(name, pos, size, collection, mat, rotation), edge)

    def smooth_block(name, pos, size, mat, edge=.003, segments=4, rotation=(0, 0, 0)):
        return smooth_shade(bevel(box(name, pos, size, collection, mat, rotation), edge, segments=segments))

    def pipe(name, points, radius, mat, resolution=2):
        return tube_from_points(name, points, radius, collection, mat, resolution)

    def smooth_pipe(name, points, radius, mat, resolution=4):
        return smooth_shade(tube_from_points(name, points, radius, collection, mat, resolution))

    def rod(name, a, b, radius, mat, sides=16):
        return cylinder_between(name, a, b, radius, collection, mat, vertices=sides)

    def disk(name, x, y, z, r, depth, mat, n=28, axis=(0, 1, 0)):
        return cylinder(name, (x, y, z), r, depth, collection, mat, axis=axis, vertices=n)

    def smooth_disk(name, x, y, z, r, depth, mat, n=32, edge=.002, axis=(0, 1, 0)):
        return smooth_shade(bevel(disk(name, x, y, z, r, depth, mat, n, axis), edge, segments=3))

    def plate(name, xz, y, thickness, mat, edge=.003):
        n = len(xz)
        obj = mesh(name, [(x, y + off, z) for off in (0, thickness) for x, z in xz],
                   [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] +
                   [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)], mat)
        return bevel(obj, edge)

    def strip(name, a, b, width, height, mat):
        a, b = Vector(a), Vector(b)
        obj = block(name, (a + b) / 2, (width, (b - a).length, height), mat, min(width, height) * .23)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b - a).to_track_quat("Y", "Z")
        return obj

    def circular(r, y, n=44):
        return [(r * math.cos(math.tau * i / n), y, r * math.sin(math.tau * i / n)) for i in range(n)]

    def atlas_uv(slot, u, v):
        tile = ATLAS_CELL - 4
        return (((slot % ATLAS_COLS) * ATLAS_CELL + 2 + tile * u) / ATLAS_SIZE,
                1.0 - ((slot // ATLAS_COLS) * ATLAS_CELL + 2 + tile * (1.0 - v)) / ATLAS_SIZE)

    def placard(key, x, y, z, width, height, rot_x=0.0):
        b = block(key + " plate", (x, y + .003, z), (width + .004, .004, height + .004), steel, .001, (rot_x, 0, 0))
        hw, hh = width * 0.5, height * 0.5
        cs, sn = math.cos(rot_x), math.sin(rot_x)
        pts = [
            (x - hw, y - hh * sn, z - hh * cs),
            (x + hw, y - hh * sn, z - hh * cs),
            (x + hw, y + hh * sn, z + hh * cs),
            (x - hw, y + hh * sn, z + hh * cs),
        ]
        obj = mesh(key, pts, [(0, 1, 2, 3)], dial)
        uv = obj.data.uv_layers.new().data
        for i, (u, v) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = atlas_uv(P51_SLOTS[key], u, v)
        return b, obj

    def placard_side(key, x, y, z, length_y, height_z, normal_x=1.0):
        nx = 1.0 if normal_x >= 0 else -1.0
        block(key + " plate", (x - nx * .0025, y, z), (.004, length_y + .004, height_z + .004), steel, .001)
        hy, hz = length_y * 0.5, height_z * 0.5
        if nx > 0:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        else:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        obj = mesh(key + " label", pts, [(0, 1, 2, 3)], dial)
        uv = obj.data.uv_layers.new().data
        for i, (u, v) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = atlas_uv(P51_SLOTS[key], u, v)

    def placard_top(key, x, y, z, width_x, length_y):
        block(key + " plate", (x, y, z - .002), (width_x + .004, length_y + .004, .003), steel, .001)
        hx, hy = width_x * 0.5, length_y * 0.5
        pts = [(x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z)]
        obj = mesh(key + " label", pts, [(0, 1, 2, 3)], dial)
        uv = obj.data.uv_layers.new().data
        for i, (u, v) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = atlas_uv(P51_SLOTS[key], u, v)

    def screw(x, y, z, r=.0028, axis=(0, -1, 0)):
        disk("Screw", x, y, z, r, .0024, silver, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.82, .38, .32))).normalized()
        center = Vector((x, y, z)) + n * .0014
        rod("Screw slot", center - along * r * .60, center + along * r * .60, .00045, black, 4)

    def rivet(name, p, normal, radius, mat):
        x, y, z = p
        axis = Vector(normal).normalized()
        u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < .9 else Vector((1, 0, 0))).normalized()
        v = axis.cross(u)
        rings = [(1.0, 0), (.82, .34), (.36, .52)]
        n = 8
        verts = [Vector((x, y, z)) + radius * (h * axis + r * (math.cos(a) * u + math.sin(a) * v))
                 for r, h in rings for a in (math.tau * i / n for i in range(n))]
        return mesh(name, verts, [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                                  for i in range(len(rings) - 1) for j in range(n)]
                    + [tuple((len(rings) - 1) * n + i for i in range(n))], mat, smooth=True)

    def swept_section(name, points, profile_2d, inward_fn, mat, split_deg=30.0,
                      flange_mat=None, flange_edges=()):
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
        obj = mesh(name, verts, faces, mat, smooth=True)
        es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(split_deg)
        if flange_mat is not None and flange_edges:
            obj.data.materials.append(flange_mat)
            flange_set = set(flange_edges)
            n_strip = (n_pts - 1) * n_prof
            for idx, poly in enumerate(obj.data.polygons):
                if idx < n_strip and (idx % n_prof) in flange_set:
                    poly.material_index = 1
        return obj

    def build_smooth_knob(name, cx, cy, cz, rx, ry, rz, mat):
        n_u, n_v = 24, 14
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
        return mesh(name, verts, faces, mat, smooth=True)

    def build_pleated_boot(name, cx, cy, z0, z1, r_base, r_top, mat):
        n_rad, n_rings = 32, 17
        rings_v = []
        for i in range(n_rings):
            t = i / (n_rings - 1)
            z = z0 + (z1 - z0) * t
            base_r = r_base * (1.0 - t) ** 0.72 + r_top * (1.0 - (1.0 - t) ** 0.72)
            pleat = 0.008 * math.sin(t * math.pi * 7.0) * math.sin(t * math.pi)
            r_mean = max(r_top * 0.96, base_r + pleat)
            sq = (1.0 - t) ** 1.6
            ring = []
            for j in range(n_rad):
                a = math.tau * j / n_rad
                ca, sa = math.cos(a), math.sin(a)
                s_rad = 1.0 / ((abs(ca) ** 3.2 + abs(sa) ** 3.2) ** (1.0 / 3.2))
                rr = r_mean * ((1.0 - sq) + sq * s_rad * 0.96)
                rr *= 1.0 + 0.015 * math.sin(a * 4.0 + t * 5.0) * math.sin(t * math.pi)
                ring.append((cx + rr * ca, cy + rr * sa, z))
            rings_v.append(ring)
        verts = [p for ring in rings_v for p in ring]
        faces = [
            (i * n_rad + j, i * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + j)
            for i in range(n_rings - 1) for j in range(n_rad)
        ]
        faces.append(tuple(range(n_rad - 1, -1, -1)))
        faces.append(tuple((n_rings - 1) * n_rad + j for j in range(n_rad)))
        return mesh(name, verts, faces, mat, smooth=True)

    # -----------------------------------------------------------------------
    # 1. Watertight Fuselage Cowling, Sill Shoulders & FS 34151 Tub Skin
    #    (Seals cockpit view cleanly to FuselageFront/FuselageRear while
    #     staying strictly 1.5 mm inside FuselageCenter BVH)
    # -----------------------------------------------------------------------
    # Forward section (y = 1.045 .. 1.462): smooth cowling + anti-glare nose deck
    # Sampled from FuselageFront upper profile at y=1.460 and lofted smoothly back to
    # the windscreen sill/coaming at y=1.045 (avoids FuselageCenter's tall windscreen pillars).
    fwd_n = 33
    front_arc: list[Vector] = []
    c_front = Vector((0.0, 1.460, 0.05))
    for j in range(fwd_n):
        a = -0.18 * math.pi + (1.36 * math.pi) * j / (fwd_n - 1)
        d = Vector((math.cos(a), 0.0, math.sin(a))).normalized()
        hit, _, _, _ = bvh_fc.ray_cast(c_front, d, 0.9)
        if hit is None:
            hit = snap_bvh(c_front + d * 0.42, bvh_fc)
        inward = (c_front - Vector((hit.x, 1.460, hit.z))).normalized()
        p = Vector((hit.x, 1.462, hit.z)) + inward * 0.0020
        front_arc.append(p)

    # Rear boundary of forward cowling (y = 1.045, hugging windscreen base & instrument panel top)
    rear_arc: list[Vector] = []
    for j in range(fwd_n):
        p_f = front_arc[j]
        w_gain = 1.02 if p_f.z < 0.30 else (1.08 if abs(p_f.x) > 0.22 else 1.0)
        rx = max(-0.455, min(0.455, p_f.x * w_gain))
        rz = p_f.z - 0.025 * (1.0 - max(0.0, (p_f.z - 0.32) / 0.30))
        if p_f.z > 0.36:
            rz = min(rz, 0.602 - 0.26 * (abs(rx) / 0.36) ** 1.6)
        rear_arc.append(Vector((rx, 1.045, rz)))

    fwd_ys = [1.045 + i / 10.0 * (1.462 - 1.045) for i in range(11)]
    fwd_verts = []
    for i, yy in enumerate(fwd_ys):
        t = i / (len(fwd_ys) - 1)
        for j in range(fwd_n):
            p = rear_arc[j].lerp(front_arc[j], t)
            fwd_verts.append((p.x, yy, p.z))
    fwd_faces = [
        (i * fwd_n + j, i * fwd_n + j + 1, (i + 1) * fwd_n + j + 1, (i + 1) * fwd_n + j)
        for i in range(len(fwd_ys) - 1) for j in range(fwd_n - 1)
    ]
    fwd_shell = mesh("Forward fuselage cowling", fwd_verts, fwd_faces, alclad, smooth=True)
    fwd_shell.data.materials.append(olive_drab)
    for poly in fwd_shell.data.polygons:
        c_p = poly.center
        if c_p.z > 0.40 and abs(c_p.x) < 0.25:
            poly.material_index = 1

    # Rear turtledeck & shoulder wrap (y = -0.962 .. -0.64)
    aft_ys = [-0.962 + i / 8.0 * (-0.64 + 0.962) for i in range(9)]
    aft_n = 33
    aft_verts = []
    for yy in aft_ys:
        center = Vector((0.0, yy, 0.05))
        for j in range(aft_n):
            a = -0.18 * math.pi + (1.36 * math.pi) * j / (aft_n - 1)
            d = Vector((math.cos(a), 0.0, math.sin(a))).normalized()
            hit, _, _, _ = bvh_fc.ray_cast(center, d, 0.8)
            if hit is None:
                hit = snap_bvh(center + d * 0.36, bvh_fc)
            inward = (center - Vector((hit.x, yy, hit.z))).normalized()
            p = Vector((hit.x, yy, hit.z)) + inward * 0.0022
            aft_verts.append((p.x, yy, p.z))
    aft_faces = [
        (i * aft_n + j, i * aft_n + j + 1, (i + 1) * aft_n + j + 1, (i + 1) * aft_n + j)
        for i in range(len(aft_ys) - 1) for j in range(aft_n - 1)
    ]
    aft_shell = mesh("Aft turtledeck fairing", aft_verts, aft_faces, alclad, smooth=True)
    aft_shell.data.materials.append(olive_drab)
    for poly in aft_shell.data.polygons:
        c_p = poly.center
        if c_p.z > 0.42 and abs(c_p.x) < 0.16:
            poly.material_index = 1

    # Cockpit bay side shoulders & inner FS 34151 walls (y = -0.66 .. +1.06)
    bay_ys = [-0.66 + i / 36.0 * (1.06 + 0.66) for i in range(37)]
    for s in (-1, 1):
        # Outer shoulder shell from z=-0.16 up to sill_z(y)
        nz_s = 12
        s_verts = []
        for yy in bay_ys:
            sz = sill_z_curve(yy)
            for k in range(nz_s):
                zz = -0.16 + (sz - (-0.16)) * k / (nz_s - 1)
                ox = fuselage_outer_x(yy, zz, bvh_fc) - 0.0022
                s_verts.append((s * ox, yy, zz))
        s_faces = [
            (i * nz_s + j, i * nz_s + j + 1, (i + 1) * nz_s + j + 1, (i + 1) * nz_s + j)
            for i in range(len(bay_ys) - 1) for j in range(nz_s - 1)
        ]
        mesh("Fuselage shoulder skin", s_verts, s_faces if s < 0 else [f[::-1] for f in s_faces], alclad, smooth=True)

        # Sill top deck closing gap between outer Alclad skin and inner FS 34151 cockpit wall
        deck_verts = []
        for yy in bay_ys:
            sz = sill_z_curve(yy)
            ox = fuselage_outer_x(yy, sz - 0.005, bvh_fc) - 0.0022
            ix = wall_x(yy, sz, bvh_fc)
            deck_verts.append((s * ox, yy, sz))
            deck_verts.append((s * ix, yy, sz))
        deck_faces = [
            (i * 2, i * 2 + 1, (i + 1) * 2 + 1, (i + 1) * 2)
            for i in range(len(bay_ys) - 1)
        ]
        mesh("Cockpit sill deck", deck_verts, deck_faces if s < 0 else [f[::-1] for f in deck_faces], rail, smooth=True)

        # Inner FS 34151 sidewall skin from floor (-0.12) up to sill_z(y)
        nz_w = 14
        w_verts = []
        for yy in bay_ys:
            sz = sill_z_curve(yy)
            for k in range(nz_w):
                zz = -0.12 + (sz - (-0.12)) * k / (nz_w - 1)
                wx = wall_x(yy, zz, bvh_fc)
                w_verts.append((s * wx, yy, zz))
        w_faces = [
            (i * nz_w + j, i * nz_w + j + 1, (i + 1) * nz_w + j + 1, (i + 1) * nz_w + j)
            for i in range(len(bay_ys) - 1) for j in range(nz_w - 1)
        ]
        skin_thickness(mesh("Sidewall inner skin", w_verts, w_faces if s > 0 else [f[::-1] for f in w_faces], paint, smooth=True), .004)

    # Ribbed floor, aluminum foot channels & sealed forward/aft bulkheads (zero light leaks!)
    block("Cockpit lower floor", (0.0, 0.15, -0.115), (.640, 1.44, .026), blind, .008)
    # Forward firewall/footwell bulkhead at y = 0.87 and aft seat bulkhead at y = -0.56
    fwd_bh = [(-.375, -.12), (.375, -.12), (.365, .26), (.340, .38), (.25, .50),
              (0.0, .57), (-.25, .50), (-.340, .38), (-.365, .26)]
    plate("Forward firewall bulkhead", fwd_bh, .870, .024, paint)
    aft_bh = [(-.315, -.12), (.315, -.12), (.295, .24), (.250, .38), (.175, .44),
              (0.0, .465), (-.175, .44), (-.250, .38), (-.295, .24)]
    plate("Aft cockpit bulkhead", aft_bh, -.565, .020, paint)

    # Center floor keel tunnel & raised corrugated foot channels
    block("Center floor keel beam", (0.0, 0.24, -0.095), (.084, 1.18, .024), rail, .004)
    for s in (-1, 1):
        # Pressed aluminum rudder foot trough channel
        block("Foot trough channel", (s * .148, .28, -.096), (.172, .94, .016), alloy, .003)
        for j in (-1, 1):
            block("Foot trough lip", (s * .148 + j * .082, .28, -.084), (.012, .92, .018), rail, .002)
        for i in range(10):
            block("Anti-slip floor rib", (s * .148, .12 + i * .036, -.086), (.142, .012, .005), rubber, .001)
        for i in range(12):
            yy = -.18 + i * .078
            rivet("Floor channel rivet", (s * .224, yy, -.086), (0, 0, 1), .0028, silver)
        placard_top("FootRest", s * .148, .06, -.086, .100, .034)

        # 6 transverse FS 34151 pressed C-channel sidewall ribs + rivets
        for yy in (-.52, -.28, -.04, .20, .44, .68):
            sz = sill_z_curve(yy)
            pts_r = []
            for k in range(18):
                zz = -.08 + (sz - 0.01 + .08) * k / 17.0
                wx = wall_x(yy, zz, bvh_fc)
                pts_r.append((s * (wx - .009), yy, zz))
            swept_section("Sidewall rib channel", pts_r,
                          [(-.008, -.004), (.008, -.004), (.010, .008), (.006, .012), (-.006, .012), (-.010, .008)],
                          lambda _p, sg=s: Vector((-sg, 0.0, 0.0)), rail, split_deg=28.0)
            for k in range(2, 16, 3):
                p = pts_r[k]
                rivet("Rib flange rivet", (p[0] - s * .010, yy, p[2]), (-s, 0, 0), .0024, silver)

        # Longitudinal structural longerons / stringers + sill coaming tube
        for zz_frac in (.22, .48, .76):
            long_pts = []
            for yy in (-.58, -.32, -.06, .20, .46, .72):
                zz = -.08 + (sill_z_curve(yy) + .08) * zz_frac
                long_pts.append((s * (wall_x(yy, zz, bvh_fc) - .007), yy, zz))
            swept_section("Sidewall stringer", long_pts,
                          [(-.007, -.004), (.007, -.004), (.007, .009), (-.007, .009)],
                          lambda _p, sg=s: Vector((-sg, 0.0, 0.0)), rail, split_deg=28.0)

        # Cockpit sill coaming lip
        sill_pts = [(s * (wall_x(yy, sill_z_curve(yy), bvh_fc) - .004), yy, sill_z_curve(yy) + .003)
                    for yy in (-.62, -.40, -.18, .04, .26, .48, .70, .92)]
        swept_section("Cockpit sill rail", sill_pts,
                      [(-.011, -.005), (.011, -.005), (.012, .007), (-.012, .007)],
                      lambda _p, sg=s: Vector((-sg * 0.6, 0.0, -0.8)).normalized(), rail, split_deg=26.0)

        # Sidewall hydraulic/electrical looms + steel clamps (deep inside wall_x so zero exterior poke!)
        for j in range(3):
            zz_off = .028 + j * .015
            wire = [(s * (wall_x(yy, zz_off, bvh_fc) - .024), yy, zz_off)
                    for yy in (-.52, -.20, .18, .54, .78)]
            smooth_pipe("Sidewall wire loom", wire, .0036, rubber if j != 1 else brass, resolution=2)
        for yy in (-.40, -.05, .32, .64):
            wx = wall_x(yy, .045, bvh_fc)
            block("Loom clamp saddle", (s * (wx - .024), yy, .045), (.009, .016, .046), steel, .002)

    # -----------------------------------------------------------------------
    # 2. Tear-Drop Bubble Canopy, Armored Windscreen & Framing (BVH-fitted!)
    # -----------------------------------------------------------------------
    hood_ys = [-0.51 + i / 36.0 * (1.02 + 0.51) for i in range(37)]

    def extend_ring_to_sill(ring, y):
        """Continue the bubble down the exterior frame skirt's inner face to the sill."""
        sz = sill_z_curve(y)
        z_t = sz + HOOD_SILL_RISE
        x_end, _, z_end = ring[0]
        fus = fuselage_outer_x(y, sz - 0.005, bvh_fc)
        tail = []
        for k in range(1, HOOD_SKIRT_STEPS + 1):
            f = k / HOOD_SKIRT_STEPS
            zz = z_end + (z_t - z_end) * f
            # First exterior surface outboard (hood frame skirt, windscreen or fuselage).
            hit, _, _, _ = bvh_hull.ray_cast(Vector((0.0, y, zz)), Vector((1.0, 0.0, 0.0)), 0.8)
            xx = hit.x - 0.004 if hit is not None else x_end + (fus - 0.004 - x_end) * f
            xx = min(xx, fus + 0.030)
            tail.append((xx, y, zz))
        return [*reversed(tail), *ring, *[(-x, yy, zz) for x, yy, zz in tail]]

    hood_rings = [extend_ring_to_sill(sample_hood_glass_ring(yy, bvh_hood, count=41, inset=0.0018), yy)
                  for yy in hood_ys]
    nh = len(hood_rings[0])
    hood_pane = mesh("HoodPane", [p for rg in hood_rings for p in rg],
                     [(i * nh + j, i * nh + j + 1, (i + 1) * nh + j + 1, (i + 1) * nh + j)
                      for i in range(len(hood_rings) - 1) for j in range(nh - 1)],
                     glass, smooth=True)
    live.append(hood_pane)

    # Flat armored front windscreen (ArmourPane) + 22 mm optical laminated bevel (ArmourEdge)
    # Sampled directly on Canopy BVH flat front plane (inset 2 mm)
    def ws_pt(x, y):
        h, _, _, _ = bvh_can.ray_cast(Vector((x, y, 0.45)), Vector((0.0, 0.0, 1.0)), 0.7)
        if h is None:
            h = snap_bvh((x, y, 0.70), bvh_can)
        return Vector((x, h.y - 0.002, h.z - 0.002))

    c_fl = ws_pt(-0.145, 1.460)
    c_fr = Vector((-c_fl.x, c_fl.y, c_fl.z))
    c_tl = ws_pt(-0.130, 1.088)
    c_tr = Vector((-c_tl.x, c_tl.y, c_tl.z))
    ws_corners = [tuple(c_fl), tuple(c_fr), tuple(c_tr), tuple(c_tl)]

    armour_pane = mesh("ArmourPane", ws_corners, [(0, 1, 2, 3)], glass)
    auv = armour_pane.data.uv_layers.new().data
    for i, coord in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        auv[i].uv = coord
    live.append(armour_pane)

    pane_n = (c_fr - c_fl).cross(c_tl - c_fl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    inner_glass = [Vector(v) + pane_n * 0.020 for v in ws_corners]
    g_ctr = sum(inner_glass, Vector((0, 0, 0))) / 4.0
    inner_chamfer = [p + (g_ctr - p).normalized() * 0.004 for p in inner_glass]
    armour_edge = mesh("ArmourEdge", [*ws_corners, *inner_chamfer],
                       [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
                       armour_edge_mat, smooth=False)
    live.append(armour_edge)

    # Curved port/starboard windscreen quarter panes fitted directly onto Canopy BVH
    quarters = []
    for s in (-1, 1):
        p_bot_in = c_fr if s > 0 else c_fl
        p_top_in = c_tr if s > 0 else c_tl
        # Sample side curves from windscreen inner pillar (p_bot_in -> p_top_in) around to sill edge
        q_ribs = []
        n_u, n_v = 16, 12
        for iu in range(n_u):
            tu = iu / (n_u - 1)
            # Spine runs from front bottom (y~1.46) back to rear bow (y~1.055)
            y_row = p_bot_in.y + (1.055 - p_bot_in.y) * tu
            p_in = p_bot_in.lerp(p_top_in, tu)
            # Smooth lower sill curve on Canopy windscreen (eliminates facet zig-zags)
            tu_s = iu / (n_u - 1)
            sx_smooth = 0.235 + 0.105 * (tu_s ** 0.75)
            sz_smooth = 0.495 - 0.082 * math.sin(math.pi * tu_s * 0.72)
            low_hit = snap_bvh((s * sx_smooth, y_row, sz_smooth), bvh_can)
            low_hit = Vector((s * sx_smooth, y_row, low_hit.z))
            row = []
            for iv in range(n_v):
                tv = iv / (n_v - 1)
                if iv == 0:
                    pt = p_in
                else:
                    guess = p_in.lerp(low_hit, tv)
                    snapped = snap_bvh(guess, bvh_can)
                    inward = (Vector((0.0, y_row, 0.48)) - snapped)
                    if inward.length_squared > 1e-8:
                        inward.normalize()
                    pt = snapped + inward * 0.0020
                row.append((pt.x, pt.y, pt.z))
            q_ribs.append(row)
        nq = len(q_ribs[0])
        q_mesh = mesh("Perspex quarter", [p for r in q_ribs for p in r],
                      [(i * nq + j, i * nq + j + 1, (i + 1) * nq + j + 1, (i + 1) * nq + j)
                       for i in range(n_u - 1) for j in range(nq - 1)], glass, smooth=True)
        quarters.append(q_mesh)

        # Swept flat-section windscreen quarter sill frame & rear bow pillar + lower sill fairing
        sill_edge = [r[-1] for r in q_ribs]
        bow_edge = q_ribs[-1]
        q_prof = [(-.009, .000), (.009, .000), (.010, .004), (.009, .011),
                  (.006, .013), (-.006, .013), (-.009, .011), (-.010, .004)]
        swept_section("Windscreen sill extrusion", sill_edge, q_prof,
                      lambda _p, sg=s: Vector((-sg * 0.85, -0.1, -0.5)).normalized(), rail, split_deg=28.0)
        swept_section("Windscreen inner extrusion", bow_edge, q_prof,
                      lambda _p, sg=s: Vector((-sg * 0.6, -0.6, -0.5)).normalized(), rail, split_deg=28.0)
        # Fairing skirt connecting windscreen sill cleanly down into forward cowling shoulder
        cowling_edge = [(p[0] * 1.06, p[1], min(p[2] - .095, .365)) for p in sill_edge]
        ns_f = len(sill_edge)
        skin_thickness(mesh("Windscreen sill fairing", sill_edge + cowling_edge,
                            [(i, i + 1, ns_f + i + 1, ns_f + i) for i in range(ns_f - 1)]
                            if s > 0 else
                            [(i, ns_f + i, ns_f + i + 1, i + 1) for i in range(ns_f - 1)],
                            rail, True), .004)

    qp = join_cockpit_meshes("QuarterPanes", quarters, collection)
    qp.data.name = "QuarterPanes"
    live.append(qp)

    # Flat armored front windscreen frame channels + rubber glazing bead + machined hex bolts
    ws_frame_prof = [
        (-.012, .000), (.012, .000), (.014, .003), (.013, .012),
        (.009, .015), (.008, .020), (.005, .022), (-.005, .022),
        (-.008, .020), (-.009, .015), (-.013, .012), (-.014, .003),
    ]
    gasket_prof = [(-.0022, .0005), (.0022, .0005), (.0026, .0032), (-.0026, .0032)]
    ws_ctr = Vector((0.0, 1.28, 0.70))
    for i in range(4):
        a = Vector(ws_corners[i])
        b = Vector(ws_corners[(i + 1) % 4])
        n_seg = 10 if i == 2 else 6
        pts_f = [a.lerp(b, k / n_seg) for k in range(n_seg + 1)]
        pts_s = []
        for p in pts_f:
            to_c = (ws_ctr - p)
            to_c_pl = (to_c - pane_n * to_c.dot(pane_n)).normalized()
            pts_s.append(p + to_c_pl * 0.0115 + pane_n * 0.0015)
        swept_section("Flat windscreen channel", pts_f, ws_frame_prof, lambda _p: pane_n,
                      rail, split_deg=26.0, flange_mat=flange, flange_edges=(7, 8, 9))
        swept_section("Windscreen rubber seal", pts_s, gasket_prof, lambda _p: pane_n, rubber, split_deg=35.0)
        for frac in (.18, .50, .82):
            bp = a.lerp(b, frac) + pane_n * 0.022
            disk("Windscreen hex bolt", bp.x, bp.y, bp.z, .0034, .004, alloy, 6, tuple(pane_n))

    # Sliding bubble canopy framing: front bow arch, rear arch, side C-channel rails & rubber seals
    bow_prof = [
        (-.010, .000), (.010, .000), (.011, .003), (.010, .009),
        (.007, .012), (-.007, .012), (-.010, .009), (-.011, .003),
    ]
    for sec_idx, sec in ((0, hood_rings[0]), (-1, hood_rings[-1])):
        sy = sec[len(sec) // 2][1]
        ctr = Vector((0.0, sy, 0.54))
        swept_section("Canopy bow arch", sec, bow_prof,
                      lambda p, c=ctr: (c - Vector(p)).normalized(), rail, split_deg=26.0,
                      flange_mat=flange, flange_edges=(4, 5, 6))
        seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.006 for p in sec]
        swept_section("Canopy rubber seal", seal_pts, gasket_prof,
                      lambda p, c=ctr: (c - Vector(p)).normalized(), rubber, split_deg=35.0)
        for j in range(4, len(sec) - 4, 5):
            p = Vector(sec[j])
            in_n = (ctr - p).normalized()
            rivet("Canopy bow rivet", tuple(p + in_n * 0.0125), tuple(in_n), .0024, alloy)

    # Slim lower canopy frame seated on the cockpit sill: the glass runs uninterrupted
    # down to it (the old rail sat on the glass edge 12-16 cm above the sill, with open
    # air below it). A solid skirt closes sill deck -> glass edge; the rail lip caps it.
    for s in (-1, 1):
        rail_pts = [ring[0 if s > 0 else -1] for ring in hood_rings]
        skirt_top = [(p[0] - s * .003, p[1], p[2] + .012) for p in rail_pts]
        skirt_bot = [(s * (fuselage_outer_x(p[1], sill_z_curve(p[1]) - 0.005, bvh_fc) - .003), p[1],
                      sill_z_curve(p[1]) - .003) for p in rail_pts]
        n_sk = len(rail_pts)
        sk_faces = [(i, i + 1, n_sk + i + 1, n_sk + i) for i in range(n_sk - 1)]
        skin_thickness(mesh("Canopy lower frame skirt", skirt_top + skirt_bot,
                            sk_faces if s > 0 else [f[::-1] for f in sk_faces], rail, True), .004)
        lip_pts = [(p[0] - s * .006, p[1], p[2] + .008) for p in rail_pts]
        swept_section("Canopy rail inner face", lip_pts, bow_prof,
                      lambda _p, sg=s: Vector((-sg * 0.85, 0.0, -0.5)).normalized(), rail, split_deg=28.0)

    # Overhead streamlined Rear-View Mirror mounted directly onto top windscreen bow arch
    mir_y, mir_z = 1.062, 0.798
    block("Mirror mounting stem", (0.0, mir_y + .012, mir_z + .018), (.014, .020, .016), rail, .002, (math.radians(-18), 0, 0))
    smooth_block("Mirror housing", (0.0, mir_y, mir_z), (.088, .028, .024), rail, .008, segments=4, rotation=(math.radians(-8), 0, 0))
    block("Mirror bezel", (0.0, mir_y - .013, mir_z), (.080, .004, .019), black, .001, (math.radians(-8), 0, 0))
    block("Mirror silvered face", (0.0, mir_y - .015, mir_z), (.074, .002, .015), mirror_mat, .0005, (math.radians(-8), 0, 0))

    # -----------------------------------------------------------------------
    # 3. Slanted Matte-Black Crinkle Instrument Panel, Sub-Panels & K-14A Sight
    # -----------------------------------------------------------------------
    # Everything from here to the end of section 4 is authored in the original pilot-station
    # frame and translated by PILOT_DY afterwards (the panel group also by PANEL_DZ).
    before_station = set(collection.objects)
    # Tilt panel 8 deg back at top toward pilot eye for authentic P-51D ergonomics & crisp readability
    TILT_DEG = 8.0
    TILT_RAD = math.radians(TILT_DEG)
    PANEL_Y0 = 0.615
    PANEL_Z0 = 0.440

    def p_pos(x, z, dy=0.0):
        """Convert panel-plane (x, z, forward_offset dy) to 3D aircraft coords with 8 deg tilt."""
        dz = z - PANEL_Z0
        y = PANEL_Y0 + dz * math.sin(TILT_RAD) + dy * math.cos(TILT_RAD)
        z_out = PANEL_Z0 + dz * math.cos(TILT_RAD) - dy * math.sin(TILT_RAD)
        return (x, y, z_out)

    # Main instrument panel board (contoured inside fuselage shoulders)
    panel_xz = [(-.346, .258), (.346, .258), (.352, .488), (.316, .568), (.236, .636),
                (.148, .654), (-.148, .654), (-.236, .636), (-.316, .568), (-.352, .488)]
    p_verts = []
    for off in (0.0, 0.022):
        for x, z in panel_xz:
            p_verts.append(p_pos(x, z, off))
    np_n = len(panel_xz)
    p_faces = [tuple(range(np_n)), tuple(range(2 * np_n - 1, np_n - 1, -1))] + [
        (i, np_n + i, np_n + (i + 1) % np_n, (i + 1) % np_n) for i in range(np_n)
    ]
    bevel(mesh("Black instrument panel", p_verts, p_faces, panel), .003)

    # Glare-shield coaming pad & wide recessed visor deck closing cleanly forward to windscreen sill
    coam_pts = [p_pos(x, z + .006, -.010) for x, z in panel_xz[2:9]]
    smooth_pipe("Padded leather coaming", coam_pts, .012, pad, resolution=3)
    visor_rear = [p_pos(x, z + .006, .002) for x, z in panel_xz[2:9]]
    # The visor's forward edge stays on the windscreen sill (y = 1.055) after the shift.
    visor_front = [
        (x, 1.055 - PILOT_DY, z - PANEL_DZ) for x, z in (
            (.338, .435), (.322, .510), (.242, .572),
            (.150, .600), (-.150, .600), (-.242, .572), (-.322, .510))
    ]
    # Note panel_xz[2:9] runs starboard (+X) over top to port (-X): 7 points!
    nv = len(visor_rear)
    skin_thickness(mesh("Instrument glare visor", [*visor_rear, *visor_front],
                        [(i, i + 1, nv + i + 1, nv + i) for i in range(nv - 1)], olive_drab, True), .006)
    for x, z in panel_xz[3:9]:
        screw(*p_pos(x * 0.94, z + .004, -.018), r=.0025, axis=(0, -math.cos(TILT_RAD), math.sin(TILT_RAD)))

    # Shock-mounted Blind Flying six-pack sub-panel with 6 rubber isolation mounts
    bf_xz = [(-.278, .295), (.096, .295), (.096, .556), (-.278, .556)]
    bf_verts = [p_pos(x, z, off) for off in (-.014, -.001) for x, z in bf_xz]
    bf_n = len(bf_xz)
    bevel(mesh("Blind flying mount", bf_verts,
               [tuple(range(bf_n)), tuple(range(2 * bf_n - 1, bf_n - 1, -1))] +
               [(i, bf_n + i, bf_n + (i + 1) % bf_n, (i + 1) % bf_n) for i in range(bf_n)], blind), .003)
    for x, z in ((-.270, .304), (-.270, .546), (.088, .304), (.088, .546), (-.091, .304), (-.091, .546)):
        p_m = p_pos(x, z, -.016)
        ax_m = (0, -math.cos(TILT_RAD), math.sin(TILT_RAD))
        disk("Resilient mount", *p_m, .0085, .008, rubber, 16, ax_m)
        screw(*p_pos(x, z, -.020), r=.0030, axis=ax_m)

    # Stepped recessed instrument bezels + 4-corner screws + crisp dial faces + GaugeGlazing + live needles
    glazing_objs: list[bpy.types.Object] = []
    ax_panel = (0.0, -math.cos(TILT_RAD), math.sin(TILT_RAD))

    def add_instrument(name, x, z, r, action=None, dy=0.0, slim=False, tile_override=None):
        # Stepped bezel profile (outer flange, chamfered barrel, inner shadow lip)
        profile = (
            [(1.06, .004), (1.06, -.001), (1.03, -.005), (.98, -.007), (.91, -.004), (.89, .001)]
            if slim else
            [(1.12, .008), (1.12, -.002), (1.07, -.007), (1.03, -.012), (.98, -.013), (.91, -.009), (.88, .001)]
        )
        n = 36
        verts = []
        for rr, off in profile:
            for i in range(n):
                a = math.tau * i / n
                vx, vz = rr * r * math.cos(a), rr * r * math.sin(a)
                verts.append(p_pos(x + vx, z + vz, dy + off))
        obj = mesh(f"{name} bezel", verts,
                   [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                    for i in range(len(profile) - 1) for j in range(n)], black, smooth=True)
        obj.data.materials.append(steel)
        for poly in list(obj.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1

        # Dial face
        tile_name = tile_override or name
        slot = P51_SLOTS[tile_name]
        f_verts = [p_pos(x + .95 * r * math.cos(math.tau * i / n), z + .95 * r * math.sin(math.tau * i / n), dy - .0025)
                   for i in range(n)]
        f_obj = mesh(f"{name} dial", f_verts, [tuple(range(n))], dial)
        f_uv = f_obj.data.uv_layers.new().data
        for i in range(n):
            a = math.tau * i / n
            f_uv[i].uv = atlas_uv(slot, .5 + .5 * math.cos(a), .5 + .5 * math.sin(a))

        # Glass cover
        g_verts = [p_pos(x + .90 * r * math.cos(math.tau * i / n), z + .90 * r * math.sin(math.tau * i / n), dy - .011)
                   for i in range(n)]
        glazing_objs.append(mesh(f"{name} glass", g_verts, [tuple(range(n))], gauge_glass))

        # Authentic 4-corner instrument mounting screws
        for sx in (-.79, .79):
            for sz in (-.79, .79):
                screw(*p_pos(x + sx * r, z + sz * r, dy - .0025), r=.0022, axis=ax_panel)

        # Live moving elements (pivot centered in local frame so RotationDegrees.Z rotates cleanly!)
        def make_disc_live(node_name, lx, lz, lr, ldy, mat_l, slot_l=None):
            c_pts = [(lr * math.cos(math.tau * i / 36), 0.0, lr * math.sin(math.tau * i / 36)) for i in range(36)]
            d_obj = mesh(node_name, c_pts, [tuple(range(36))], mat_l)
            d_obj.location = p_pos(lx, lz, ldy)
            d_obj.rotation_euler = (-TILT_RAD, 0.0, 0.0)
            d_uv = d_obj.data.uv_layers.new().data
            for i in range(36):
                a = math.tau * i / 36
                u_l, v_l = .5 + .5 * math.cos(a), .5 + .5 * math.sin(a)
                d_uv[i].uv = atlas_uv(slot_l, u_l, v_l) if slot_l is not None else (u_l, v_l)
            live.append(d_obj)
            return d_obj

        def make_needle(node_name, lx, lz, lr, ldy, wide=.0018):
            outline = [(-wide, -.22 * lr), (wide, -.22 * lr), (wide, .54 * lr), (0, .92 * lr), (-wide, .54 * lr)]
            n_obj = mesh(node_name, [(px, 0.0, pz) for px, pz in outline], [tuple(range(len(outline)))], ink)
            n_obj.location = p_pos(lx, lz, ldy)
            n_obj.rotation_euler = (-TILT_RAD, 0.0, 0.0)
            live.append(n_obj)
            return n_obj

        if action == "horizon":
            make_disc_live("HorizonBall", x, z, .76 * r, dy - .005, panel)
        elif action == "card":
            make_disc_live("DirectionCard", x, z, .76 * r, dy - .005, dial, P51_SLOTS["Compass"])
            block("Lubber index", p_pos(x, z + r * .66, dy - .008), (.002, .003, .011), ink, .0004, (-TILT_RAD, 0, 0))
        elif action == "needle":
            make_needle("Needle" + name, x, z, .90 * r, dy - .0065)
            disk("Pointer boss", *p_pos(x, z, dy - .0085), .0042, .0025, black, 14, ax_panel)

    # Full USAAF P-51D-25 instrument cluster
    instruments = (
        ("Compass", -.212, .592, .040, None, 0.0, False),
        ("Clock", -.116, .596, .029, None, 0.0, True),
        ("Suction", .116, .596, .029, None, 0.0, True),
        ("Boost", .212, .590, .042, "needle", 0.0, False),
        ("Airspeed", -.218, .486, .044, "needle", -0.015, False),
        ("Direction", -.098, .486, .042, "card", -0.015, False),
        ("Horizon", .028, .488, .048, "horizon", -0.015, False),
        ("Coolant", .164, .504, .031, "needle", 0.0, True),
        ("Rpm", .270, .486, .043, "needle", 0.0, False),
        ("Altitude", -.218, .364, .044, "needle", -0.015, False),
        ("Turn", -.098, .354, .042, "needle", -0.015, False),
        ("Climb", .028, .354, .042, "needle", -0.015, False),
        ("Carb", .164, .416, .030, None, 0.0, True),
        ("OilTemp", .270, .362, .042, "needle", 0.0, False),
        ("Oxygen", .262, .276, .026, None, 0.0, True),
        ("Hydraulic", .052, .190, .027, None, 0.0, True),
    )
    for name, x, z, r, action, dy, slim in instruments:
        add_instrument(name, x, z, r, action, dy, slim)

    # Live CompassCard inside Compass + Thousands inset inside Altimeter + SlipBall inside Turn + Pressures
    cc_verts = [(.032 * math.cos(math.tau * i / 36), 0.0, .032 * math.sin(math.tau * i / 36)) for i in range(36)]
    cc_obj = mesh("CompassCard", cc_verts, [tuple(range(36))], dial)
    cc_obj.location = p_pos(-.212, .592, -.005)
    cc_obj.rotation_euler = (-TILT_RAD, 0.0, 0.0)
    cc_uv = cc_obj.data.uv_layers.new().data
    for i in range(36):
        a = math.tau * i / 36
        cc_uv[i].uv = atlas_uv(P51_SLOTS["Compass"], .5 + .5 * math.cos(a), .5 + .5 * math.sin(a))
    live.append(cc_obj)

    # Altimeter 1000-ft inset + live needle
    alt_in_verts = [p_pos(-.218 + .014 * math.cos(math.tau * i / 24), .348 + .014 * math.sin(math.tau * i / 24), -.019)
                    for i in range(24)]
    alt_in = mesh("Thousands inset", alt_in_verts, [tuple(range(24))], dial)
    ai_uv = alt_in.data.uv_layers.new().data
    for i in range(24):
        a = math.tau * i / 24
        ai_uv[i].uv = atlas_uv(P51_SLOTS["AltitudeThousands"], .5 + .5 * math.cos(a), .5 + .5 * math.sin(a))
    th_out = [(-.0010, -.004), (.0010, -.004), (.0010, .009), (0, .013), (-.0010, .009)]
    th_obj = mesh("NeedleAltitudeThousands", [(px, 0.0, pz) for px, pz in th_out], [tuple(range(5))], ink)
    th_obj.location = p_pos(-.218, .348, -.021)
    th_obj.rotation_euler = (-TILT_RAD, 0.0, 0.0)
    live.append(th_obj)

    # Turn-and-bank slip ball
    slip = disk("SlipBall", *p_pos(-.098, .336, -.023), .0040, .005, buff, 18, ax_panel)
    live.append(slip)

    # Dual Fuel/Oil Pressure subscales on right engine subpanel
    for tile_k, px, pz in (("FuelPressure", .234, .326), ("OilPressure", .296, .326)):
        f_sub = mesh(tile_k + " sub", [p_pos(px + .012 * math.cos(math.tau * i / 24), pz + .012 * math.sin(math.tau * i / 24), -.002)
                                      for i in range(24)], [tuple(range(24))], dial)
        f_uv = f_sub.data.uv_layers.new().data
        for i in range(24):
            a = math.tau * i / 24
            f_uv[i].uv = atlas_uv(P51_SLOTS[tile_k], .5 + .5 * math.cos(a), .5 + .5 * math.sin(a))

    # Lower sub-panel switch strip + guarded switches + magneto switch + landing gear lamps
    sub_xz = [(-.315, .212), (.210, .212), (.232, .258), (-.310, .258)]
    sub_verts = [p_pos(x, z, off) for off in (-.018, .002) for x, z in sub_xz]
    bevel(mesh("Below-panel switch strip", sub_verts,
               [tuple(range(4)), tuple(range(7, 3, -1))] +
               [(i, 4 + i, 4 + (i + 1) % 4, (i + 1) % 4) for i in range(4)], blind), .003)

    # Magneto rotary selector (far lower left)
    mag_p = p_pos(-.292, .235, -.021)
    disk("Magneto switch body", *mag_p, .016, .010, black, 20, ax_panel)
    block("Magneto switch pointer", p_pos(-.292, .235, -.028), (.007, .007, .024), alloy, .001, (-TILT_RAD, 0, math.radians(-30)))
    placard("Ignition", *p_pos(-.292, .206, -.020), .046, .015, rot_x=-TILT_RAD)

    # Armament & engine toggle switches with protective flip guards
    for i in range(7):
        sx = -.215 + i * .054
        p_sw = p_pos(sx, .235, -.020)
        disk("Panel switch collar", *p_sw, .007, .006, steel, 16, ax_panel)
        rod("Panel switch toggle", p_sw, p_pos(sx, .240, -.035), .0028, red if i in (0, 6) else alloy, 12)
        if i in (0, 1):
            block("Switch guard", p_pos(sx, .240, -.026), (.014, .014, .016), red, .001, (-TILT_RAD, 0, 0))
    placard("Armament", *p_pos(-.110, .206, -.020), .088, .016, rot_x=-TILT_RAD)

    # Landing Gear Warning Lamp Housing (UP red / DOWN L&R green)
    block("Gear lamp housing", p_pos(-.220, .276, -.022), (.112, .026, .028), black, .004, (-TILT_RAD, 0, 0))
    for lx, name_l, mat_l in ((-.256, "GearDownLeft", yellow), (-.220, "GearUp", red), (-.184, "GearDownRight", yellow)):
        lamp_obj = disk(name_l, *p_pos(lx, .276, -.036), .0075, .006, mat_l, 20, ax_panel)
        live.append(lamp_obj)
        disk("Lamp rim", *p_pos(lx, .276, -.034), .0105, .004, steel, 18, ax_panel)

    # Center Pedestal: Fuel Tank Selector Valve + Hydraulic Sub-Panel + Parking Brake
    block("Center pedestal housing", (0.0, .592, .125), (.172, .096, .168), rail, .008)
    block("Center pedestal face", (0.0, .542, .125), (.154, .012, .148), blind, .003)
    # Fuel Selector Valve dial & sculpted red handle
    fv_y, fv_z = .532, .105
    disk("Fuel valve bezel", -.040, fv_y, fv_z, .036, .010, alloy, 28)
    disk("Fuel valve dial", -.040, fv_y - .006, fv_z, .030, .004, black, 28)
    block("Fuel selector handle", (-.040, fv_y - .014, fv_z + .006), (.014, .014, .048), red, .003, (0, math.radians(-35), 0))
    disk("Fuel selector cap", -.040, fv_y - .022, fv_z, .010, .006, steel, 14)
    placard("FuelSelector", -.040, fv_y - .004, .058, .078, .020)
    # Radiator / Oil Flap switches & Parking Brake T-handle on pedestal
    for sx in (.036, .062):
        disk("Coolant switch nut", sx, fv_y - .002, .135, .006, .005, steel, 12)
        rod("Coolant switch toggle", (sx, fv_y - .004, .135), (sx, fv_y - .018, .142), .0025, alloy, 10)
    placard("CoolantDoor", .048, fv_y - .004, .105, .054, .016)
    rod("Parking brake shaft", (.048, .542, .055), (.048, .504, .055), .005, steel, 14)
    rod("Parking brake T-handle", (.022, .502, .055), (.074, .502, .055), .007, black, 16)
    panel_group = set(collection.objects) - before_station

    # Port & Starboard Wing Fuel Gauges seated cleanly on floor ahead of seat (angled 42 deg up)
    for i, s in enumerate((-1, 1)):
        fx, fy, fz = s * .215, .360, -.064
        tilt_f = math.radians(42.0)
        cf, sf = math.cos(tilt_f), math.sin(tilt_f)
        disk("Wing fuel bezel", fx, fy, fz, .032, .014, black, 28, (0, -cf, sf))
        f_dial = mesh("Wing fuel dial",
                      [(fx + .027 * math.cos(math.tau * k / 28),
                        fy - .008 * cf - .027 * math.sin(math.tau * k / 28) * sf,
                        fz + .008 * sf + .027 * math.sin(math.tau * k / 28) * cf)
                       for k in range(28)], [tuple(range(28))], dial)
        f_uv = f_dial.data.uv_layers.new().data
        for k in range(28):
            a = math.tau * k / 28
            f_uv[k].uv = atlas_uv(P51_SLOTS["Fuel"], .5 + .5 * math.cos(a), .5 + .5 * math.sin(a))
        glazing_objs.append(disk("Fuel glass", fx, fy - .010 * cf, fz + .010 * sf, .026, .002, gauge_glass, 24, (0, -cf, sf)))
        n_out = [(-.0015, -.006), (.0015, -.006), (.0015, .014), (0, .023), (-.0015, .014)]
        nf = mesh("NeedleFuel" if i == 0 else "NeedleFuelRight",
                  [(px, 0.0, pz) for px, pz in n_out], [tuple(range(5))], ink)
        nf.location = (fx, fy - .0095 * cf, fz + .0095 * sf)
        nf.rotation_euler = (-tilt_f, 0.0, 0.0)
        live.append(nf)
        block("Fuel gauge housing", (fx, fy + .016, fz - .014), (.068, .048, .044), rail, .004, (-tilt_f, 0, 0))

    # Fuselage rear tank gauge (port shelf)
    disk("Fuselage fuel bezel", -.250, .140, .112, .028, .014, black, 24)
    fr_dial = mesh("Fuselage fuel dial",
                   [(-.250 + .024 * math.cos(math.tau * k / 24), .132, .112 + .024 * math.sin(math.tau * k / 24))
                    for k in range(24)], [tuple(range(24))], dial)
    fr_uv = fr_dial.data.uv_layers.new().data
    for k in range(24):
        a = math.tau * k / 24
        fr_uv[k].uv = atlas_uv(P51_SLOTS["FuelRear"], .5 + .5 * math.cos(a), .5 + .5 * math.sin(a))
    glazing_objs.append(disk("Fuselage fuel glass", -.250, .130, .112, .023, .002, gauge_glass, 20))
    block("Fuselage fuel mount", (-.286, .146, .112), (.042, .024, .048), rail, .003)

    # Twin Cockpit Fluorescent Instrument UV/Flood Lamps (hooded facing inward toward panel!)
    before_flood = set(collection.objects)
    for s in (-1, 1):
        lx = s * .292
        block("Flood lamp bracket", (lx, .565, .552), (.022, .022, .022), rail, .003)
        rod("Flood lamp arm", (lx, .562, .552), (lx - s * .020, .520, .562), .0042, steel, 12)
        rod("Flood lamp shade", (lx - s * .020, .520, .534), (lx - s * .020, .520, .592), .013, black, 18)
        # Lamp lens faces forward (+Y) and inward (-s*X) toward instrument faces, shielded from pilot eyes
        rod("Flood lamp lens", (lx - s * .024, .524, .540), (lx - s * .024, .524, .586), .0055, ink, 14)
    panel_group |= set(collection.objects) - before_flood

    # -----------------------------------------------------------------------
    # K-14A Gyro Reflector Gunsight (Centered on pilot eye datum X = 0.0)
    # -----------------------------------------------------------------------
    sx, sy, sz = 0.0, 0.562, 0.684
    # Cast trunnion mounting yoke & pedestal bolted solidly onto upper panel/glare deck
    # The pedestal grows down by |PANEL_DZ| so the sight keeps the reflector on the eye
    # line while still seating on the lowered coaming.
    block("K-14A base pedestal", (sx, sy + .046, sz - .046 + PANEL_DZ * 0.5), (.112, .084, .040 - PANEL_DZ), black, .006)
    for bx in (-.044, .044):
        disk("K-14A mount bolt", bx, sy + .003, sz - .046, .0055, .006, alloy, 6)
    # Main optical cast body + offset right-hand gyro motor & range/wingspan drums
    smooth_block("K-14A cast body", (sx + .008, sy + .008, sz - .016), (.116, .110, .054), black, .009, segments=4)
    smooth_block("K-14A forehead crash pad", (sx, sy - .052, sz - .014), (.106, .022, .034), pad, .007, segments=4)
    placard("Sight", sx, sy - .050, sz - .038, .064, .020)

    # Right-side gyro drum & wingspan/range knurled twist knob
    disk("K-14A gyro drum", sx + .046, sy - .048, sz - .016, .022, .024, rail, 28)
    for k in range(18):
        a = k * math.tau / 18
        rod("K-14A drum knurl", (sx + .046 + .022 * math.cos(a), sy - .059, sz - .016 + .022 * math.sin(a)),
            (sx + .046 + .022 * math.cos(a), sy - .037, sz - .016 + .022 * math.sin(a)), .0022, black, 6)
    disk("K-14A selector knob", sx + .072, sy + .008, sz - .016, .014, .016, bakelite_brown, 20, (1, 0, 0))

    # Projector optical barrel & blue-coated condenser lens
    disk("K-14A lens barrel", sx, sy + .002, sz + .014, .034, .012, black, 32, (0, 0, 1))
    disk("K-14A condenser lens", sx, sy + .002, sz + .019, .027, .004, gauge_glass, 32, (0, 0, 1))

    # Coiled cloth-braided sight power cable
    coil_pts = [
        (sx + .064 + .018 * math.cos(k * math.tau * 1.4 / 28), sy + .024 + .004 * (k / 28.0), sz - .042 + .016 * math.sin(k * math.tau * 1.4 / 28))
        for k in range(29)
    ]
    smooth_pipe("K-14A power cord", coil_pts, .0030, rubber, resolution=2)

    # Contoured cheek brackets + primary ReflectorPane (centered at X=0, Z=0.748!) + upper hinged sun filter
    for side in (-1, 1):
        cx = side * .060
        ear = [(cx, sy - .036, sz + .012), (cx, sy + .038, sz + .012), (cx, sy + .044, sz + .064),
               (cx, sy + .028, sz + .108), (cx, sy + .014, sz + .110), (cx, sy - .022, sz + .056)]
        hw = .0036
        ev = [(p[0] - hw, p[1], p[2]) for p in ear] + [(p[0] + hw, p[1], p[2]) for p in ear]
        ne = len(ear)
        mesh("K-14A cheek bracket", ev,
             [tuple(range(ne)), tuple(range(2 * ne - 1, ne - 1, -1))] +
             [(i, (i + 1) % ne, ne + (i + 1) % ne, ne + i) for i in range(ne)], black)
        disk("K-14A thumbscrew", cx + side * .005, sy + .004, sz + .050, .0085, .007, steel, 16, (1, 0, 0))

    refl_corners = [(-.056, sy - .026, .698), (.056, sy - .026, .698),
                    (.056, sy + .034, .798), (-.056, sy + .034, .798)]
    refl = mesh("ReflectorPane", refl_corners, [(0, 1, 2, 3)], glass)
    ruv = refl.data.uv_layers.new().data
    for i, coord in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        ruv[i].uv = coord
    live.append(refl)

    # Hinged tinted optical sun-filter plate attached cleanly to top cheek-bracket hinge
    sun_corners = [(-.054, sy + .024, .792), (.054, sy + .024, .792),
                   (.054, sy + .046, .806), (-.054, sy + .046, .806)]
    glazing_objs.append(mesh("K-14A sun filter", sun_corners, [(0, 1, 2, 3)], armour_edge_mat))
    rod("K-14A sun filter hinge", (-.062, sy + .024, .792), (.062, sy + .024, .792), .0032, steel, 12)

    # -----------------------------------------------------------------------
    # 4. Port & Starboard Consoles, Stick, Rudder Pedals & Armored Seat
    # -----------------------------------------------------------------------
    def wall_x_at(y, z):
        """Sidewall fit at the station the console lands on after the PILOT_DY shift."""
        return wall_x(y + PILOT_DY, z, bvh_fc)

    # --- PORT CONSOLE: Throttle / Prop / Mixture Quadrant + Trim Pedestal + Flaps + Gear ---
    qw = wall_x_at(.35, .28)
    qx_base = -(qw - .055)
    qy_c, qz_c = .340, .240
    smooth_block("Port throttle quadrant box", (qx_base, qy_c, qz_c), (.108, .256, .128), rail, .010)
    block("Quadrant cheek plate", (qx_base, qy_c, qz_c + .064), (.100, .236, .012), black, .003)
    placard_top("Power", qx_base, qy_c - .040, qz_c + .073, .088, .054)

    # Live ThrottleLever, PropLever, MixtureLever (slotted gates + sculpted grips + friction wheel)
    lever_specs = (
        ("ThrottleLever", -.032, .355, .362, .018, .015, .012, black),
        ("PropLever", 0.0, .372, .348, .012, .013, .012, alloy),
        ("MixtureLever", .032, .388, .336, .010, .012, .011, red),
    )
    for l_name, dx, ly, lz, rx, ry, rz, mat_g in lever_specs:
        lx = qx_base + dx
        block("Quadrant lever slot", (lx, qy_c + .032, qz_c + .071), (.011, .148, .005), blind, .001)
        piv = (lx, ly, qz_c + .040)
        l_parts = [
            rod("Quadrant lever stem", piv, (lx, ly, lz - .008), .0052, steel, 16),
            rod("Quadrant lever collar", (lx, ly, lz - .012), (lx, ly, lz - .005), .0075, alloy, 14),
            build_smooth_knob("Quadrant lever knob", lx, ly, lz, rx, ry, rz, mat_g),
        ]
        if l_name == "ThrottleLever":
            l_parts.append(disk("Throttle mic button", lx + rx, ly, lz, .005, .006, red, 12, (1, 0, 0)))
        animated_specs.append((l_name, l_parts, piv, None))

    # Quadrant friction lock wheel & lever on inboard cheek
    rod("Throttle friction spindle", (qx_base + .052, qy_c + .02, qz_c + .018),
        (qx_base + .074, qy_c + .02, qz_c + .018), .008, steel, 16)
    disk("Throttle friction knob", qx_base + .076, qy_c + .02, qz_c + .018, .022, .010, black, 24, (1, 0, 0))
    for k in range(8):
        a = k * math.tau / 8
        rod("Friction star lobe", (qx_base + .076, qy_c + .02 + .022 * math.cos(a), qz_c + .018 + .022 * math.sin(a)),
            (qx_base + .076, qy_c + .02, qz_c + .018), .0045, black, 8)

    # Port Trim Tab Pedestal (shifted forward to y=0.09 so trim wheels, flap & gear levers read together)
    tw = wall_x_at(.09, .22)
    tx_base = -(tw - .064)
    smooth_block("Port trim pedestal", (tx_base, .090, .178), (.124, .260, .112), rail, .010)
    placard_top("Trim", tx_base, .125, .238, .106, .034)

    # Vertical scalloped ElevatorTrimWheel
    ew_piv = (tx_base + .066, .110, .180)
    ew_parts = [
        disk("Elevator trim wheel", *ew_piv, .052, .018, black, 36, (1, 0, 0)),
        rod("Elevator trim hub", ew_piv, (ew_piv[0] + .012, ew_piv[1], ew_piv[2]), .012, alloy, 16),
        rod("Elevator trim index", (ew_piv[0] + .010, ew_piv[1] + .034, ew_piv[2] + .014),
            (ew_piv[0] + .020, ew_piv[1] + .034, ew_piv[2] + .014), .0055, steel, 12),
    ]
    for k in range(16):
        a = k * math.tau / 16
        ew_parts.append(disk("Elevator wheel flute", ew_piv[0], ew_piv[1] + .051 * math.cos(a), ew_piv[2] + .051 * math.sin(a),
                             .0045, .016, black, 8, (1, 0, 0)))
    animated_specs.append(("ElevatorTrimWheel", ew_parts, ew_piv, None))

    # Horizontal RudderTrimWheel & Aileron Trim Wheel
    rw_piv = (tx_base - .008, .055, .244)
    rw_parts = [
        disk("Rudder trim wheel", *rw_piv, .034, .018, black, 32, (0, 0, 1)),
        disk("Rudder trim cap", rw_piv[0], rw_piv[1], rw_piv[2] + .010, .010, .004, alloy, 14, (0, 0, 1)),
        block("Rudder trim pointer", (rw_piv[0], rw_piv[1] + .016, rw_piv[2] + .011), (.003, .016, .003), ink, .0004),
    ]
    animated_specs.append(("RudderTrimWheel", rw_parts, rw_piv, None))
    disk("Aileron trim wheel", tx_base - .008, -.018, .244, .032, .018, black, 28, (0, 0, 1))
    disk("Aileron trim cap", tx_base - .008, -.018, .254, .009, .004, alloy, 12, (0, 0, 1))

    # Landing Gear Selector Handle (wheel grip) & Notched Flap Lever
    gw_p = wall_x_at(.22, .14)
    gx_p = -(gw_p - .052)
    block("Gear quadrant", (gx_p, .235, .136), (.072, .112, .072), rail, .006)
    placard_side("Gear", gx_p + .038, .235, .150, .076, .022, normal_x=1.0)
    gl_piv = (gx_p + .024, .235, .136)
    gl_parts = [
        rod("Gear selector arm", gl_piv, (gx_p + .056, .265, .182), .0055, steel, 14),
        disk("Gear wheel grip", gx_p + .060, .267, .188, .019, .012, black, 24, (1, 0, 0)),
        disk("Gear wheel hub", gx_p + .064, .267, .188, .008, .014, alloy, 14, (1, 0, 0)),
    ]
    animated_specs.append(("GearLever", gl_parts, gl_piv, None))

    fl_piv = (tx_base + .022, -.075, .178)
    block("Flap quadrant gate", (tx_base + .012, -.075, .190), (.036, .106, .054), rail, .004)
    placard_top("Flaps", tx_base + .012, -.075, .220, .034, .084)
    fl_parts = [
        rod("Flap lever arm", fl_piv, (tx_base + .034, -.060, .254), .0055, steel, 14),
        build_smooth_knob("Flap lever knob", tx_base + .038, -.058, .260, .012, .012, .012, yellow),
    ]
    animated_specs.append(("FlapLever", fl_parts, fl_piv, None))

    # Port Map Case (strictly inside narrow top sidewall width!)
    mpw = wall_x_at(-.32, .27)
    smooth_block("Port map case", (-(mpw - .028), -.32, .195), (.038, .150, .132), pad, .008, rotation=(0, math.radians(10), 0))
    block("Map case strap", (-(mpw - .048), -.32, .195), (.006, .026, .112), webbing, .001, rotation=(0, math.radians(10), 0))

    # --- STARBOARD CONSOLE: A-12 Oxygen Regulator, Electrical Switch Box, SCR-522-A, Crank & Release ---
    sw_r = wall_x_at(.32, .22)
    rx_s = sw_r - .054
    # A-12 Oxygen Regulator (forward starboard) with real dial face
    smooth_block("Oxygen regulator body", (rx_s, .355, .212), (.088, .126, .116), rail, .009)
    block("Oxygen regulator face", (rx_s - .044, .355, .212), (.006, .110, .096), blind, .002)
    placard_top("OxygenReg", rx_s, .355, .273, .074, .092)
    disk("Oxygen regulator bezel", rx_s - .048, .355, .222, .025, .006, black, 24, (1, 0, 0))
    oxy_dial = mesh("Oxygen regulator dial",
                    [(rx_s - .0515, .355 + .021 * math.cos(math.tau * k / 24), .222 + .021 * math.sin(math.tau * k / 24))
                     for k in range(24)], [tuple(range(24))], dial)
    oxy_uv = oxy_dial.data.uv_layers.new().data
    for k in range(24):
        a = math.tau * k / 24
        oxy_uv[k].uv = atlas_uv(P51_SLOTS["Oxygen"], .5 + .5 * math.cos(a), .5 + .5 * math.sin(a))
    disk("Oxygen diluter knob", rx_s - .050, .322, .184, .011, .014, yellow, 18, (1, 0, 0))
    disk("Oxygen emergency knob", rx_s - .050, .388, .184, .011, .014, red, 18, (1, 0, 0))
    # Corrugated breathing hose curving cleanly along starboard console (inside wall!)
    oxy_pts = [
        (rx_s - .024, .340, .156), (rx_s - .030, .255, .116), (rx_s - .034, .110, .105),
        (rx_s - .030, -.045, .118), (rx_s - .024, -.160, .165), (rx_s - .016, -.235, .232),
    ]
    smooth_pipe("Oxygen corrugated hose", oxy_pts, .0115, rubber, resolution=4)
    rod("Oxygen hose brass ferrule", (rx_s - .024, .356, .162), (rx_s - .024, .332, .152), .0135, brass, 16)

    # Main Electrical Switch & Breaker Panel (angled toward pilot, black anodized switch plate!)
    ew_r = wall_x_at(.14, .21)
    ex_s = ew_r - .054
    smooth_block("Electrical switch box", (ex_s, .140, .212), (.092, .240, .106), rail, .009, rotation=(0, math.radians(-18), 0))
    block("Electrical switch faceplate", (ex_s - .016, .110, .261), (.068, .118, .012), blind, .002, rotation=(0, math.radians(-18), 0))
    placard_top("Electrical", ex_s - .008, .208, .266, .074, .068)
    for col in range(3):
        for row in range(3):
            sx_e = ex_s - .026 + col * .022
            sy_e = .142 - row * .032
            sz_e = .267 + (col - 1) * .007
            disk("Breaker nut", sx_e, sy_e, sz_e, .0065, .005, steel, 14, (0, 0, 1))
            rod("Breaker toggle", (sx_e, sy_e, sz_e), (sx_e - .006, sy_e + .004, sz_e + .018),
                .0028, red if (col == 0 and row == 0) else alloy, 10)
    for bi in range(4):
        disk("Circuit breaker button", ex_s - .044, .188 - bi * .032, .206, .0065, .010, black, 14, (1, 0, 0))

    # SCR-522-A Radio Control Unit (aft starboard)
    rw_r = wall_x_at(-.10, .22)
    rx_rad = rw_r - .050
    smooth_block("SCR-522-A radio box", (rx_rad, -.105, .224), (.088, .148, .102), black, .009)
    placard_top("Radio", rx_rad, -.072, .277, .072, .062)
    for i in range(4):
        bx_r = rx_rad - .024 + i * .016
        disk("Radio channel button", bx_r, -.136, .279, .0065, .011, steel, 16, (0, 0, 1))
    disk("Radio volume knob", rx_rad - .046, -.105, .224, .012, .010, black, 18, (1, 0, 0))

    # Starboard Canopy Hand Crank & Red Emergency Release
    cw_r = wall_x_at(.04, .35)
    cx_cr = cw_r - .020
    disk("Canopy crank boss", cx_cr, .040, .350, .022, .022, rail, 24, (1, 0, 0))
    strip("Canopy crank arm", (cx_cr - .014, .040, .350), (cx_cr - .014, -.018, .362), .010, .012, steel)
    rod("Canopy crank handle", (cx_cr - .014, -.018, .362), (cx_cr - .044, -.018, .362), .0085, black, 16)

    er_w = wall_x_at(.48, .33)
    ex_rel = er_w - .024
    block("Canopy release bracket", (ex_rel, .480, .334), (.024, .068, .024), rail, .003)
    placard_side("Release", ex_rel - .014, .480, .302, .076, .022, normal_x=-1.0)
    strip("Emergency canopy release", (ex_rel - .006, .510, .342), (ex_rel - .028, .465, .360), .011, .013, red)

    # --- CENTER CONTROL STICK & CAST RUDDER PEDALS ---
    stick_piv = (0.0, .255, -.085)
    block("Stick floor housing", (0.0, .255, -.098), (.142, .148, .036), rail, .010)
    build_pleated_boot("Stick rubber boot", 0.0, .255, -.080, .015, .048, .022, rubber)

    stick_parts = [
        smooth_pipe("Control stick column", [
            (0.0, .255, -.065), (0.0, .265, .060), (0.0, .225, .205), (.006, .195, .310)
        ], .015, steel, resolution=4),
        # Sculpted USAAF B-8 contoured pistol grip
        smooth_block("Control stick grip", (.006, .190, .355), (.042, .054, .102), black, .014,
                     segments=4, rotation=(math.radians(16), 0, math.radians(-3))),
        smooth_block("Stick head housing", (.006, .202, .404), (.046, .052, .032), rail, .008),
        disk("Stick gun trigger", .006, .162, .378, .0085, .012, red, 14),
        disk("Stick bomb button", .006, .182, .422, .0075, .008, red, 14, (0, 0, 1)),
        rod("Stick trigger guard", (.024, .158, .342), (.024, .162, .396), .0038, steel, 10),
    ]
    animated_specs.append(("ControlColumn", stick_parts, stick_piv, None))

    # Cast North American Rudder Pedals (animated fore/aft! Clearly visible in footwell)
    py_ped = .545
    for s in (-1, 1):
        px_p = s * .146
        ped_parts = [
            rod("Rudder pushrod", (px_p, .260, -.078), (px_p, py_ped + .020, .035), .012, steel, 16),
            smooth_block("Cast rudder pedal", (px_p, py_ped, .062), (.114, .022, .122), alloy, .005),
            rod("Toe brake cylinder", (px_p, py_ped + .022, .024), (px_p, py_ped + .035, .102), .014, steel, 14),
        ]
        for ri in range(6):
            ped_parts.append(block("Pedal grip ridge", (px_p, py_ped - .013, .016 + ri * .016),
                                   (.096, .006, .006), rubber, .001))
        stirrup = [
            (px_p - .052, py_ped - .014, .096), (px_p - .046, py_ped - .040, .112),
            (px_p + .046, py_ped - .040, .112), (px_p + .052, py_ped - .014, .096),
        ]
        ped_parts.append(smooth_pipe("Rudder pedal stirrup", stirrup, .0065, steel, resolution=3))
        animated_specs.append(("RudderPedalRight" if s > 0 else "RudderPedalLeft", ped_parts, (px_p, py_ped, .062), None))

    # --- ARMORED PILOT SEAT & USAAF HARNESS ---
    smooth_block("Pilot seat bucket", (0.0, -.320, .062), (.405, .365, .072), seat_mat, .022)
    smooth_block("Seat leather cushion", (0.0, -.310, .106), (.348, .295, .054), pad, .018)
    smooth_block("Seat back frame", (0.0, -.475, .240), (.355, .046, .315), seat_mat, .016, rotation=(math.radians(10), 0, 0))
    armour_xz = [(-.186, .210), (.186, .210), (.154, .495), (.088, .598), (-.088, .598), (-.154, .495)]
    plate("Seat armour plate", armour_xz, -.522, .020, rail, .006)
    smooth_block("Headrest pad", (0.0, -.477, .560), (.148, .048, .084), pad, .020)  # seated on the armour face
    for s in (-1, 1):
        smooth_block("Seat side pan", (s * .188, -.325, .128), (.040, .325, .104), seat_mat, .016)
        rod("Seat armour brace", (s * .115, -.502, .480), (s * .165, -.560, .260), .012, rail, 14)
        for sz_b in (.340, .430, .510):
            disk("Armour bolt", s * .126, -.498, sz_b, .0042, .005, silver, 6)
        # Stitched USAAF shoulder & lap harness webbing + steel buckles
        w_s = s * .094
        ctrl = [(w_s, -.496, .435), (w_s, -.458, .320), (w_s + s * .018, -.420, .198),
                (w_s + s * .028, -.340, .135), (w_s + s * .026, -.250, .132)]
        path = []
        for a, b in zip(ctrl, ctrl[1:]):
            for k in range(3):
                f = k / 3.0
                path.append(tuple(u + f * (v - u) for u, v in zip(a, b)))
        path.append(ctrl[-1])
        h_verts = [(px + off, py, pz) for px, py, pz in path for off in (-.021, .021)]
        mesh("Harness webbing", h_verts,
             [(i, i + 1, i + 3, i + 2) for i in range(0, len(h_verts) - 2, 2)], webbing)
        block("Harness adjustment buckle", (w_s + s * .018, -.414, .198), (.046, .012, .026), steel, .002)

    # Apply the pilot-station fit: forward by PILOT_DY, the panel group also down by PANEL_DZ.
    for obj in set(collection.objects) - before_station:
        obj.location.y += PILOT_DY
        if obj in panel_group:
            obj.location.z += PANEL_DZ
    animated_specs = [(n, parts, (p[0], p[1] + PILOT_DY, p[2]), parent)
                      for n, parts, p, parent in animated_specs]

    # Fuselage-tank top deck behind the seat armour: the seat now sits 0.18 m ahead of
    # the aft bulkhead, so close the bay behind it at shoulder height under the rear bubble.
    deck_y0, deck_y1, deck_z = -.556, -.522 + PILOT_DY, .400
    deck_hw = min(wall_x(deck_y0, deck_z, bvh_fc), wall_x(deck_y1, deck_z, bvh_fc)) - .004
    block("Fuselage tank top deck", (0.0, (deck_y0 + deck_y1) * 0.5, deck_z),
          (2.0 * deck_hw, deck_y1 - deck_y0, .016), paint, .003)
    for yy in (deck_y0 + .03, deck_y1 - .03):
        for xx in (-deck_hw + .03, deck_hw - .03):
            screw(xx, yy, deck_z + .008, r=.0028, axis=(0, 0, 1))

    # -----------------------------------------------------------------------
    # 5. Shadow Proxies (strictly inside FuselageCenter!)
    # -----------------------------------------------------------------------
    def shadow_ring(y, n=9):
        sz = sill_z_curve(y)
        wx = fuselage_outer_x(y, sz - 0.05, bvh_fc) - 0.025
        return [(wx * math.cos(a), y, sz - (sz + .105) * (math.sin(a) ** .44))
                for a in (math.pi * i / (n - 1) for i in range(n))]

    s_rings = [shadow_ring(y) for y in (-.82, -.50, -.18, .18, .54, .88)]
    ns = len(s_rings[0])
    live.append(mesh("CabinShadowTub", [p for r in s_rings for p in r],
                     [(i * ns + j, i * ns + j + 1, (i + 1) * ns + j + 1, (i + 1) * ns + j)
                      for i in range(len(s_rings) - 1) for j in range(ns - 1)],
                     rail, smooth=False))
    live.append(plate("CabinShadowPanel", [(-.32, .26), (.32, .26), (.32, .50), (.21, .62), (-.21, .62), (-.32, .50)],
                      PANEL_Y0 + PILOT_DY + .01, .010, rail, 0))
    live[-1].location.z += PANEL_DZ
    live.append(plate("CabinShadowHeadPlate", armour_xz, -.514 + PILOT_DY, .012, rail, 0))

    # Join GaugeGlazing
    for g_obj in glazing_objs:
        g_obj.data.materials[0] = gauge_glass
    gg = join_cockpit_meshes("GaugeGlazing", glazing_objs, collection)
    gg.data.name = "GaugeGlazing"
    live.append(gg)

    # Apply modifiers cleanly on all objects
    for obj in list(collection.objects):
        bpy.context.view_layer.objects.active = obj
        for mod in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)

    # Join & re-pivot animated control nodes
    animated_part_set = {p for _, parts, _, _ in animated_specs for p in parts}
    animated_nodes: dict[str, bpy.types.Object] = {}
    for node_name, parts, pivot, _parent_name in animated_specs:
        pivot_vec = Vector(pivot)
        joined = join_cockpit_meshes(node_name, parts, collection)
        joined.data.name = node_name
        bpy.context.view_layer.objects.active = joined
        for mod in list(joined.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        mw = joined.matrix_world.copy()
        for v in joined.data.vertices:
            v.co = (mw @ v.co) - pivot_vec
        joined.matrix_world.identity()
        joined.location = pivot_vec
        animated_nodes[node_name] = joined
        live.append(joined)

    # Join CockpitStructure & bake ContactAO UV2 across structure + animated controls
    static_objs = [o for o in collection.objects if o not in live and o not in animated_part_set]
    structure = join_cockpit_meshes("CockpitStructure", static_objs, collection)
    structure.data.name = "CockpitStructure"
    bpy.context.view_layer.objects.active = structure
    for mod in list(structure.modifiers):
        bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.context.view_layer.update()

    ao_targets = [structure, *animated_nodes.values()]
    bvh_verts, bvh_tris, vert_offset = [], [], 0
    for ao_obj in ao_targets:
        ao_data = ao_obj.data
        ao_data.calc_loop_triangles()
        mw = ao_obj.matrix_world
        bvh_verts.extend(mw @ v.co for v in ao_data.vertices)
        bvh_tris.extend(tuple(idx + vert_offset for idx in t.vertices) for t in ao_data.loop_triangles)
        vert_offset += len(ao_data.vertices)
    combined_bvh = BVHTree.FromPolygons(bvh_verts, bvh_tris, all_triangles=True)
    for ao_obj in ao_targets:
        bake_contact_ao(ao_obj, combined_bvh)

    tris = 0
    surfaces = 0
    for obj in collection.objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            tris += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
    print(f"P-51D-25 showcase cockpit geometry: {tris:,} triangles, {surfaces} surfaces")

    output.parent.mkdir(parents=True, exist_ok=True)
    export_glb(str(output), list(collection.objects))


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", type=Path, default=None)
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/p51d-25/model/p51d-25_cockpit.glb"))
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/p51d-25/model/p51d-25_lod0.glb"))
    args = parser.parse_args(argv)

    atlas_path = args.atlas or Path(
        os.path.expanduser("~/.cache/iron-skies/p51d-cockpit-showcase/p51d_dials.png")
    )
    subprocess.run(["python3", __file__, "--make-atlas", str(atlas_path)], check=True)
    build(str(atlas_path), args.output, args.exterior)
