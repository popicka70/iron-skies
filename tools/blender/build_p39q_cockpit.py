"""Build the showcase Bell P-39Q Airacobra (car-door cabin) hero cockpit GLB; see spec 0016.

Fitted directly to `p39q_lod0.glb` exterior BVHs (`Canopy`, `CanopyHoodGlass`,
`FuselageFront`, `FuselageCenter`, `FuselageRear`) so the distinctive P-39
car-door cabin glazing, curved outer windscreen, separate internal flat armoured
glass slab (`ArmourPane`), rear Allison V-1710 engine firewall & armour bulkhead,
central 37 mm cannon/driveshaft floor tunnel, forward glare-shield coaming, and
side consoles seal watertight with zero exterior skin penetration and zero light
leaks, while keeping every live node required by `FighterCockpit.cs`
(`Fit.Airacobra`) intact.

100% original procedural geometry, seamless 512x512 USAAF/Bell PBR surface maps
(Bell Interior Green FS 34151, Dull Dark Green ANA 611, matte black crinkle
enamel, corrugated aluminum floor, olive canvas seat cushions, ribbed rubber) +
vertex `ContactAO`, and a 2048x2048 Bell P-39Q-15 (Allison V-1710-85, 37 mm M4)
instrument & placard atlas (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_p39q_cockpit.py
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
        join_meshes,
        material,
        mesh_object,
        new_collection,
        reset_scene,
        tube_from_points,
    )
    from cockpit_card_audit import (  # noqa: E402
        PILOT_EYE_GODOT,
        CardRegistry,
        audit_cards,
        create_card,
        pilot_eye_blender,
        placard_uv_corners,
        set_card_uvs,
        unregistered_atlas_objects,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from gunsight_geometry import corner_ear  # noqa: E402

# ---------------------------------------------------------------------------
# 2048x2048 USAAF Bell P-39Q-15 (Allison V-1710-85) Dial & Placard Atlas
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "p39q"
ART_PX = 512

# Authoritative P-39Q hero pilot eye datum (Blender frame: +X stbd, +Y nose, +Z up)
# Mirrors Godot datum (0.0, 0.635, -0.160) in SpitfireCockpitMotionModel.cs
EYE_BLENDER = (0.000, 0.160, 0.635)

FLOOR_Z = -0.220
PANEL_Y = 0.720
PANEL_TILT_SLOPE = 0.14
PANEL_Z_REF = 0.300

P39Q_DIALS: dict[str, tuple] = {
    "Airspeed": ("AIR SPEED", "M.P.H.", (0, 100, 200, 300, 400, 500, 600), (-144, -96, -48, 0, 48, 96, 144), 5),
    "Altitude": ("ALTITUDE", "100 FEET", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "1000 FT", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("RATE OF CLIMB", "1000 FT / MIN", ("6", "4", "2", "1", "0", "1", "2", "4", "6"), (-139, -107, -71, -43, 0, 43, 71, 107, 139), 2),
    "Turn": ("BANK & TURN", "L              R", (), (), 1),
    "Direction": ("", "", (), (), 1),
    "Compass": ("", "", ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"), tuple(range(0, 360, 30)), 3),
    "Rpm": ("TACHOMETER", "R.P.M. x100", (0, 5, 10, 15, 20, 25, 30, 35), tuple(-135.0 + 270.0 * v / 35.0 for v in range(0, 36, 5)), 5),
    "Boost": ("MANIFOLD PRESS", "IN. HG", (10, 20, 30, 40, 50, 60, 70, 80), tuple(-135.0 + 270.0 * (v - 10.0) / 70.0 for v in range(10, 81, 10)), 5),
    "Coolant": ("COOLANT TEMP", "°C GLYCOL", (0, 20, 40, 60, 80, 100, 120, 140), tuple(-135.0 + 270.0 * v / 140.0 for v in range(0, 141, 20)), 4),
    "OilTemp": ("OIL TEMP", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "Fuel": ("FUEL QUANTITY", "U.S. GAL", (0, 20, 40, 60, 80, 100, 120), tuple(-135.0 + 270.0 * v / 120.0 for v in range(0, 121, 20)), 4),
    "Hydraulic": ("HYDRAULIC", "P.S.I. x100", (0, 4, 8, 12, 16, 20), tuple(-135.0 + 270.0 * v / 20.0 for v in (0, 4, 8, 12, 16, 20)), 4),
    "Suction": ("SUCTION", "IN. HG", (0, 2, 4, 6, 8, 10), (-135, -81, -27, 27, 81, 135), 2),
    "Carb": ("CARB AIR", "°C", (-40, -20, 0, 20, 40, 60, 80), tuple(-135.0 + 270.0 * (v + 40.0) / 120.0 for v in (-40, -20, 0, 20, 40, 60, 80)), 2),
    "OilPress": ("OIL PRESSURE", "P.S.I.", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "Clock": ("ELAPSED TIME", "8 DAYS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "Oxygen": ("OXYGEN", "P.S.I. x100", (0, 1, 2, 3, 4, 5), (-135, -81, -27, 27, 81, 135), 5),
}

P39Q_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(96, 146, (198, 46, 36))],
    "Rpm": [(42, 74, (56, 148, 64)), (74, 96, (214, 166, 42)), (96, 135, (198, 46, 36))],
    "Boost": [(-50, 20, (56, 148, 64)), (20, 46, (214, 166, 42)), (46, 135, (198, 46, 36))],
    "Coolant": [(-19, 68, (56, 148, 64)), (68, 106, (214, 166, 42)), (106, 135, (198, 46, 36))],
    "OilTemp": [(-45, 56, (56, 148, 64)), (56, 90, (214, 166, 42)), (90, 135, (198, 46, 36))],
    "Fuel": [(-135, -96, (198, 46, 36))],
    "Hydraulic": [(-27, 27, (56, 148, 64))],
    "Suction": [(-35, -15, (56, 148, 64))],
    "OilPress": [(0, 68, (56, 148, 64))],
    "Oxygen": [(-135, -100, (198, 46, 36)), (-45, 135, (58, 138, 186))],
}

P39Q_LUMINOUS = {
    "Airspeed", "Altitude", "AltitudeThousands", "Horizon", "Climb", "Turn",
    "Direction", "Compass", "Rpm", "Boost", "Coolant", "Clock",
}

P39Q_STATIC_POINTERS = {
    "Hydraulic": 0.0, "Suction": -24.0, "Carb": -12.0,
    "OilPress": 38.0, "Oxygen": 62.0,
}

P39Q_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "N3BSwitch": ("N-3B REFLECTOR SIGHT", "DIM   ·   BRIGHT   ·   SPARE", 3.4, "dark"),
    "Gear": ("TRICYCLE GEAR", "L  ·  NOSE / UP  ·  R", 4.4, "dark"),
    "Power": ("THROTTLE · PROP · MIX", "ALLISON  V-1710-85", 3.6, "dark"),
    "Coolers": ("COOLANT · OIL SHUTTERS", "OPEN   ·   AUTO   ·   CLOSE", 3.6, "dark"),
    "Trim": ("TRIM WHEELS", "ELEV   ·   RUDDER   ·   AIL", 3.4, "dark"),
    "FlapGear": ("GEAR   &   WING FLAPS", "UP  ·  NEUT  ·  DOWN", 3.4, "dark"),
    "Armament": ("37MM M4  ·  4×.50 M2", "CANNON  ·  NOSE  ·  PODS", 3.77, "dark"),
    "Ignition": ("MAGNETO SWITCH", "OFF  ·  R  ·  L  ·  BOTH", 3.4, "dark"),
    "FuelSelector": ("FUEL SELECTOR", "LEFT  ·  RIGHT  ·  DROP", 3.4, "yellow"),
    "Electrical": ("SWITCHES & BREAKERS", "BAT · GEN · PITOT · LIGHTS", 3.92, "dark"),
    "Radio": ("SCR-522 / RSI-4  VHF", "A    B    C    D    OFF", 3.2, "dark"),
    "OxygenReg": ("TYPE A-12 OXYGEN", "AUTO-MIX  ·  100% EMERG", 3.0, "dark"),
    "Limits": ("BELL P-39Q-15  V-1710", "MAX DIVING  500  M.P.H.", 4.4, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(P39Q_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(P39Q_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS


def _load_pil_font(size: int):
    from cockpit_card_audit import load_font
    return load_font(size)


def generate_p39q_atlas(path: str) -> None:
    """Paint the 2048x2048 USAAF Bell P-39Q-15 (Allison V-1710-85) dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import letterbox_square, strip_size

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (19, 21, 19))
    fonts = {s: _load_pil_font(s) for s in (14, 15, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 40)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL - 4, ATLAS_CELL - 4), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL + 2, (slot // ATLAS_COLS) * ATLAS_CELL + 2),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(P39Q_DIALS.items()):
        _ = random.Random(idx * 173 + 3915)
        tile = Image.new("RGB", (ART_PX, ART_PX), (21, 23, 21))
        draw = ImageDraw.Draw(tile)
        ink = (234, 240, 204) if name in P39Q_LUMINOUS else (228, 226, 210)
        muted = (168, 174, 146) if name in P39Q_LUMINOUS else (158, 160, 146)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(48, 52, 48), width=2)
        for a0, a1, col in P39Q_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            fsize = 34 if len(marks) <= 7 else (28 if len(marks) <= 10 else 24)
            num_r = 150 if len(marks) <= 10 else 156
            draw.text(dial_pt(angle, num_r), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle and divisions > 1:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, 198 if is_half else 208)),
                            fill=ink if is_half else muted,
                            width=4 if is_half else 3,
                        )

        if label:
            f_lbl = fonts[20 if len(label) > 13 else (24 if len(label) > 10 else 28)]
            draw.text((c, 186 if name != "Oxygen" else 198), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text(
                (c, 326 if name != "Turn" else 224),
                unit,
                font=fonts[18 if len(unit) > 11 else 22],
                fill=muted,
                anchor="mm",
            )

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                draw.line(
                    (dial_pt(ang, 214), dial_pt(ang, 184 if ang == 0 else 194)),
                    fill=ink,
                    width=6 if ang in (-30, 0, 30) else 4,
                )
            draw.polygon([(c, 50), (c - 11, 70), (c + 11, 70)], fill=ink)
        elif name == "Turn":
            draw.arc((104, 214, 408, 360), 34, 146, fill=(48, 52, 48), width=32)
            draw.arc((112, 222, 400, 352), 36, 144, fill=(144, 150, 138), width=20)
            for xx in (232, 280):
                draw.line((xx, 328, xx, 362), fill=(22, 24, 22), width=6)
            for tx in (c - 68, c, c + 68):
                draw.rectangle((tx - 7, 72, tx + 7, 104), fill=ink)
        elif name == "Direction":
            draw.rounded_rectangle((96, 148, 416, 334), radius=18, fill=(28, 32, 30), outline=muted, width=5)
            draw.line((c, 158, c, 196), fill=ink, width=6)
        elif name == "Compass":
            draw.ellipse((c - 124, c - 124, c + 124, c + 124), outline=(72, 78, 70), width=3)
            draw.polygon([(c, c - 126), (c - 10, c - 106), (c + 10, c - 106)], fill=ink)
        elif name == "Clock":
            for ang, rad_h, w in ((310.0, 118.0, 11), (62.0, 174.0, 7)):
                draw.line((dial_pt(ang + 180, 26), dial_pt(ang, rad_h)), fill=ink, width=w)
            draw.ellipse((c - 12, c - 12, c + 12, c + 12), fill=(52, 54, 50), outline=ink, width=2)
        elif name in P39Q_STATIC_POINTERS:
            ang = P39Q_STATIC_POINTERS[name]
            a_r = math.radians(ang)
            nx, ny = math.sin(a_r), -math.cos(a_r)
            px_n, py_n = -ny, nx
            poly = [
                (c - nx * 42 - px_n * 8, c - ny * 42 - py_n * 8),
                (c - nx * 42 + px_n * 8, c - ny * 42 + py_n * 8),
                (c + nx * 138 + px_n * 6, c + ny * 138 + py_n * 6),
                (c + nx * 184, c + ny * 184),
                (c + nx * 138 - px_n * 6, c + ny * 138 - py_n * 6),
            ]
            draw.polygon(poly, fill=ink)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 36), outline=(92, 96, 88), width=2)
        paste_tile(ATLAS_SLOTS[name], tile)

    for key, (line1, line2, aspect, style) in P39Q_PLACARDS.items():
        bg = (196, 152, 24) if style == "yellow" else (24, 26, 24)
        fg = (22, 20, 16) if style == "yellow" else (232, 232, 214)
        border = (52, 42, 16) if style == "yellow" else (182, 186, 172)
        bw, bh = strip_size(aspect, ART_PX)
        band = Image.new("RGB", (bw, bh), bg)
        draw = ImageDraw.Draw(band)
        draw.rounded_rectangle((6, 6, bw - 7, bh - 7), radius=10, outline=border, width=4)
        f1 = fonts[28 if len(line1) <= 18 else (24 if len(line1) <= 24 else 20)]
        f2 = fonts[24 if len(line2) <= 22 else 20]
        draw.text((bw * 0.5, bh * 0.34), line1, font=f1, fill=fg, anchor="mm")
        draw.text((bw * 0.5, bh * 0.70), line2, font=f2, fill=fg, anchor="mm")
        paste_tile(ATLAS_SLOTS[key], letterbox_square(band, bg))

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Generate 512x512 seamless procedural Bell P-39Q cockpit PBR maps (Protected ADR-0015)."""
    import numpy as np
    from PIL import Image

    n = 512
    rng = np.random.default_rng(39151)

    def fbm(octaves: list[tuple[int, float]]) -> np.ndarray:
        out = np.zeros((n, n), dtype=np.float32)
        for freq, amp in octaves:
            g = rng.random((freq, freq), dtype=np.float32)
            up = np.asarray(
                Image.fromarray((g * 255).astype(np.uint8)).resize((n, n), Image.Resampling.BICUBIC),
                dtype=np.float32,
            ) / 255.0
            out += up * amp
        return (out - out.min()) / max(1e-6, out.max() - out.min())

    def h2n(h: np.ndarray, strength: float) -> np.ndarray:
        gx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * strength
        gy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * strength
        nz = np.ones_like(gx)
        il = 1.0 / np.sqrt(gx * gx + gy * gy + nz * nz)
        return np.stack([
            np.clip((-gx * il * 0.5 + 0.5) * 255, 0, 255),
            np.clip((+gy * il * 0.5 + 0.5) * 255, 0, 255),
            np.clip((nz * il * 0.5 + 0.5) * 255, 0, 255),
        ], axis=-1).astype(np.uint8)

    u = np.linspace(0, 1, n, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, u)

    def pack(
        key: str,
        base_rgb: tuple[float, float, float],
        h: np.ndarray,
        n_str: float,
        rough_base: float,
        rough_span: float,
        met: int,
    ) -> tuple[str, str, str]:
        alb = np.zeros((n, n, 3), dtype=np.uint8)
        for ch in range(3):
            alb[..., ch] = np.clip(base_rgb[ch] + (h - 0.5) * 18.0, 10, 240)
        nrm = h2n(h, n_str)
        orm = np.zeros((n, n, 3), dtype=np.uint8)
        orm[..., 0] = 255
        orm[..., 1] = np.clip((rough_base + (h - 0.5) * rough_span) * 255, 50, 248)
        orm[..., 2] = met
        pa, pn, po = str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png")
        Image.fromarray(alb, "RGB").save(pa)
        Image.fromarray(nrm, "RGB").save(pn)
        Image.fromarray(orm, "RGB").save(po)
        return pa, pn, po

    cr_h = fbm([(16, 0.25), (48, 0.35), (128, 0.40)])
    ddg_h = fbm([(12, 0.45), (40, 0.35), (110, 0.20)])
    ig_h = fbm([(12, 0.45), (36, 0.35), (96, 0.20)])
    flr_h = 0.55 * (0.5 + 0.5 * np.sin(uu * 24.0 * math.tau)) + 0.45 * fbm([(16, 0.5), (64, 0.5)])
    cnv_h = 0.45 * (0.5 + 0.5 * np.sin(uu * 96.0 * math.tau) * np.sin(vv * 96.0 * math.tau)) + 0.55 * fbm([(12, 0.6), (48, 0.4)])
    rub_h = 0.55 * (0.5 + 0.5 * np.sin(vv * 36.0 * math.tau)) + 0.45 * fbm([(24, 0.5), (96, 0.5)])

    return {
        "crinkle": pack("crinkle", (30, 32, 31), cr_h, 3.2, 0.72, 0.14, 18),
        "ddg": pack("ddg", (58, 72, 54), ddg_h, 1.4, 0.66, 0.12, 22),
        "intgreen": pack("intgreen", (74, 92, 56), ig_h, 1.4, 0.64, 0.12, 28),
        "floor": pack("floor", (126, 130, 124), flr_h, 2.8, 0.44, 0.14, 185),
        "canvas": pack("canvas", (88, 86, 62), cnv_h, 2.0, 0.88, 0.08, 4),
        "rubber": pack("rubber", (32, 34, 33), rub_h, 2.5, 0.86, 0.08, 4),
    }


# ---------------------------------------------------------------------------
# Exterior BVH extraction (combines Canopy + CanopyHoodGlass)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Could not import {exterior_path}: {res}")

    def make_bvh(names: tuple[str, ...]) -> BVHTree:
        verts, tris, off = [], [], 0
        for n in names:
            obj = bpy.data.objects.get(n)
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            verts.extend(mw @ v.co for v in obj.data.vertices)
            tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off) for t in obj.data.loop_triangles)
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    can_pts: list[Vector] = []
    can_edges: list[tuple[Vector, Vector]] = []
    for cname in ("Canopy", "CanopyHoodGlass"):
        cobj = bpy.data.objects.get(cname)
        if cobj is not None and cobj.type == "MESH":
            cobj.data.calc_loop_triangles()
            mw = cobj.matrix_world
            wverts = [mw @ v.co for v in cobj.data.vertices]
            can_pts.extend(wverts)
            for t in cobj.data.loop_triangles:
                a, b, c_i = t.vertices[0], t.vertices[1], t.vertices[2]
                can_edges.append((wverts[a], wverts[b]))
                can_edges.append((wverts[b], wverts[c_i]))
                can_edges.append((wverts[c_i], wverts[a]))
    if not can_pts:
        raise RuntimeError("No Canopy/CanopyHoodGlass vertices found in exterior GLB")

    y_min = min(p.y for p in can_pts) + 0.004
    y_max = max(p.y for p in can_pts) - 0.004
    sill_table = []
    n_st = 64
    for i in range(n_st + 1):
        y_st = y_min + (y_max - y_min) * i / n_st
        slice_pts: list[Vector] = []
        for p0, p1 in can_edges:
            if (p0.y <= y_st <= p1.y) or (p1.y <= y_st <= p0.y):
                dy = p1.y - p0.y
                if abs(dy) < 1e-8:
                    slice_pts.append(p0)
                    slice_pts.append(p1)
                else:
                    u = (y_st - p0.y) / dy
                    slice_pts.append(p0.lerp(p1, u))
        if not slice_pts:
            continue
        sill_z = min(p.z for p in slice_pts)
        sill_x = max(abs(p.x) for p in slice_pts if p.z <= sill_z + 0.030)
        top_z = max(p.z for p in slice_pts)
        sill_table.append((y_st, sill_x, sill_z, top_z))

    return {
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "sill_table": sill_table,
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def canopy_sill_and_top(y: float, sill_table: list[tuple[float, float, float, float]]) -> tuple[float, float, float]:
    if y <= sill_table[0][0]:
        return sill_table[0][1], sill_table[0][2], sill_table[0][3]
    if y >= sill_table[-1][0]:
        return sill_table[-1][1], sill_table[-1][2], sill_table[-1][3]
    for (y0, x0, z0, t0), (y1, x1, z1, t1) in zip(sill_table, sill_table[1:]):
        if y0 <= y <= y1:
            u = (y - y0) / max(1e-6, y1 - y0)
            return x0 + (x1 - x0) * u, z0 + (z1 - z0) * u, t0 + (t1 - t0) * u
    return sill_table[-1][1], sill_table[-1][2], sill_table[-1][3]


def sample_canopy_ring(y: float, can_bvh: BVHTree, sill_table, count: int = 37) -> list[tuple[float, float, float]]:
    sx, sz, tz = canopy_sill_and_top(y, sill_table)
    origin = Vector((0.0, y, sz + 0.008))
    raw: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0:
            p = snap_to_bvh((sx, y, sz), can_bvh)
            raw.append(Vector((abs(p.x), y, p.z)))
            continue
        if i == count - 1:
            p = snap_to_bvh((-sx, y, sz), can_bvh)
            raw.append(Vector((-abs(p.x), y, p.z)))
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = can_bvh.ray_cast(origin, direction, 1.2)
        if hit is not None:
            raw.append(Vector((hit.x, y, hit.z)))
        else:
            guess = Vector((sx * math.cos(theta), y, sz + (tz - sz) * math.sin(theta)))
            p = snap_to_bvh(guess, can_bvh)
            raw.append(Vector((p.x, y, p.z)))

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = raw[i], raw[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        p_pos = snap_to_bvh((x, y, z), can_bvh)
        sym[i] = (abs(p_pos.x), p_pos.y, p_pos.z)
        sym[count - 1 - i] = (-abs(p_pos.x), p_pos.y, p_pos.z)
    mid = snap_to_bvh((0.0, y, raw[half].z), can_bvh)
    sym[half] = (0.0, mid.y, mid.z)
    return sym


def canopy_surface_z(x: float, y: float, can_bvh: BVHTree) -> float | None:
    hit, _, _, _ = can_bvh.ray_cast(Vector((x, y, 1.8)), Vector((0.0, 0.0, -1.0)), 2.2)
    return float(hit.z) if hit is not None else None


def canopy_outer_x(y: float, z: float, can_bvh: BVHTree) -> float | None:
    hit, _, _, _ = can_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.3)
    return abs(float(hit.x)) if hit is not None else None


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.4, y, z)), Vector((-1.0, 0.0, 0.0)), 1.6)
    if hit is not None:
        return abs(float(hit.x))
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.40, y, z)))
    return abs(float(loc.x)) if loc is not None else 0.42


# ---------------------------------------------------------------------------
# P-39Q Showcase Car-Door Cockpit Builder
# ---------------------------------------------------------------------------

UV_AUTHORED_MATERIALS = {"P39QDialAtlas"}


class P39QCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float]]] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        cr_a, cr_n, cr_o = surface_maps["crinkle"]
        dd_a, dd_n, dd_o = surface_maps["ddg"]
        ig_a, ig_n, ig_o = surface_maps["intgreen"]
        fl_a, fl_n, fl_o = surface_maps["floor"]
        cv_a, cv_n, cv_o = surface_maps["canvas"]
        rb_a, rb_n, rb_o = surface_maps["rubber"]

        self.mat = {
            "panel": image_material("P39QPanelCrackle", cr_a, cr_n, uv_scale=4.5, orm_path=cr_o),
            "blind": image_material("P39QBlindCrackle", cr_a, cr_n, uv_scale=5.2, orm_path=cr_o),
            "antiglare": image_material("P39QAntiGlareEnamel", cr_a, cr_n, uv_scale=4.0, orm_path=cr_o),
            "ddg": image_material("P39QDullDarkGreen", dd_a, dd_n, uv_scale=2.2, orm_path=dd_o),
            "frame": image_material("P39QFrame", dd_a, dd_n, uv_scale=2.6, orm_path=dd_o),
            "flange": material("P39QFrameFlange", (.038, .052, .036), .40, .28),
            "paint": image_material("P39QInteriorGreen", ig_a, ig_n, uv_scale=2.2, orm_path=ig_o),
            "floor": image_material("P39QCorrugatedFloor", fl_a, fl_n, uv_scale=2.8, orm_path=fl_o),
            "black": material("P39QBakelite", (.022, .021, .019), .36, .03),
            "steel": material("P39QSteel", (.29, .31, .30), .32, .84),
            "alloy": material("P39QBrushedAlloy", (.50, .52, .51), .28, .88),
            "zinc": material("P39QFasteners", (.32, .33, .30), .38, .70),
            "brass": material("P39QBrass", (.42, .27, .082), .36, .82),
            "copper": material("P39QCopper", (.46, .20, .095), .38, .80),
            "red": material("P39QRed", (.44, .034, .018), .40, .05),
            "yellow": material("P39QYellow", (.74, .46, .028), .44, .02),
            "green": material("P39QGreen", (.05, .34, .12), .42, .04),
            "blue": material("P39QOxyBlue", (.048, .105, .148), .44, .20),
            "armour_edge": material("P39QArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("P39QReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "leather": material("P39QLeather", (.052, .034, .022), .68, .0),
            "canvas": image_material("P39QOliveCanvas", cv_a, cv_n, uv_scale=3.4, orm_path=cv_o),
            "webbing": material("P39QWebbing", (.34, .28, .15), .88, .0, double_sided=True),
            "rubber": image_material("P39QRibbedRubber", rb_a, rb_n, uv_scale=5.2, orm_path=rb_o),
            "ink": material("P39QNeedle", (.86, .86, .66), .50, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("P39QDialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key not in {"glass", "armour_edge", "refl_edge", "dial"}:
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
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = (
                "needle" if name.startswith("Needle")
                else "rotor" if name in {"DirectionCard", "CompassCard"} else "card"
            )
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        spec = P39Q_PLACARDS.get(slot_key)
        return placard_uv_corners(spec[2]) if spec else ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        eye = pilot_eye_blender(CARD_AUDIT_ID) if CARD_AUDIT_ID in PILOT_EYE_GODOT else Vector(EYE_BLENDER)
        audit_cards(self.cards, eye, CARD_AUDIT_ID)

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

    def plate(self, name: str, xz, y: float, depth: float, mat_key: str, edge: float = .0025, tilt_slope: float = 0.0, z_ref: float = PANEL_Z_REF):
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        verts = [(x, y + (z - z_ref) * tilt_slope + off, z) for off in (0, depth) for x, z in xz]
        return self.bevel(self.mesh(name, verts, faces, mat_key), edge)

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
        n_pts, n_prof = len(pts), len(profile_2d)
        verts, prev_v = [], None
        for i, p in enumerate(pts):
            t = (pts[1] - pts[0]).normalized() if i == 0 else ((pts[-1] - pts[-2]).normalized() if i == n_pts - 1 else (pts[i + 1] - pts[i - 1]).normalized())
            raw_v = Vector(inward_fn(p)).normalized()
            v = raw_v - t * raw_v.dot(t)
            v = (prev_v if prev_v is not None else Vector((0.0, 0.0, -1.0))) if v.length_squared < 1e-8 else v.normalized()
            if prev_v is not None and v.dot(prev_v) < 0.0:
                v = -v
            prev_v = v
            u = t.cross(v).normalized()
            v = u.cross(t).normalized()
            for pu, pv in profile_2d:
                verts.append(tuple(p + u * pu + v * pv))
        faces = [
            (i * n_prof + j, i * n_prof + (j + 1) % n_prof, (i + 1) * n_prof + (j + 1) % n_prof, (i + 1) * n_prof + j)
            for i in range(n_pts - 1) for j in range(n_prof)
        ] + [tuple(range(n_prof - 1, -1, -1)), tuple((n_pts - 1) * n_prof + j for j in range(n_prof))]
        obj = self.mesh(name, verts, faces, mat_key, smooth=True, split_deg=split_deg)
        if flange_mat and flange_edges:
            obj.data.materials.append(self.mat[flange_mat])
            fset = set(flange_edges)
            n_strip = (n_pts - 1) * n_prof
            for idx, poly in enumerate(obj.data.polygons):
                if idx < n_strip and (idx % n_prof) in fset:
                    poly.material_index = 1
        return obj

    def screw(self, p, r: float = .0030, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0020, mat_key, 8, axis)

    def rivet(self, name: str, p, normal, radius: float = .0022, mat_key: str = "zinc"):
        self.disk(name, p, radius, .0016, mat_key, 6, normal)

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

    def uv(self, name: str, u: float, v: float):
        i = self.slots[name]
        return (
            ((i % ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * u) / ATLAS_SIZE,
            1.0 - ((i // ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * (1.0 - v)) / ATLAS_SIZE,
        )

    def flat_mesh(self, name: str, verts, faces, mat_key: str):
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
        me.update()
        obj = bpy.data.objects.new(name, me)
        self.group.objects.link(obj)
        me.materials.append(self.mat[mat_key])
        return obj

    def badge(self, name: str, corners, key: str | None = None):
        slot_key = key or name
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial")
        cuv = self.placard_uv_map(slot_key)
        set_card_uvs(obj, lambda vi: self.uv(slot_key, *cuv[vi]))
        self.atlas_objects.add(obj)
        return obj

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float, tilt_deg: float = 0.0):
        self.box(f"{key} backing", (x, y + .0025, z), (w + .003, .0035, h + .003), "frame", .0008, rotation=(math.radians(tilt_deg), 0, 0))
        ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        hw, hh = w * 0.5, h * 0.5
        pts = [
            (x - hw, y + hh * st, z - hh * ct), (x + hw, y + hh * st, z - hh * ct),
            (x + hw, y - hh * st, z + hh * ct), (x - hw, y - hh * st, z + hh * ct),
        ]
        return self.badge(f"{key} label", pts, key=key)

    def placard_console(self, key: str, x: float, y: float, z: float, w_read: float, h_read: float, side: int, slope_deg: float = 0.0, along_y: bool = False):
        cs, ss = math.cos(math.radians(slope_deg)), math.sin(math.radians(slope_deg))
        n_vec = Vector((-side * ss, 0.0, cs)).normalized()
        e_x = Vector((cs, 0.0, side * ss)).normalized()
        e_y = Vector((0.0, 1.0, 0.0))
        u_dir, v_dir = (e_y, -e_x) if (along_y and side < 0) else ((-e_y, e_x) if along_y else (e_x, e_y))
        bx_w, by_w = (h_read + .003, w_read + .003) if along_y else (w_read + .003, h_read + .003)
        ctr = Vector((x, y, z))
        self.box(f"{key} backing", tuple(ctr - n_vec * .0016), (bx_w, by_w, .0032), "frame", .0007, rotation=(0.0, -side * math.radians(slope_deg), 0.0))
        hw, hh = w_read * 0.5, h_read * 0.5
        fc = ctr + n_vec * .0008
        pts = [
            tuple(fc - u_dir * hw - v_dir * hh), tuple(fc + u_dir * hw - v_dir * hh),
            tuple(fc + u_dir * hw + v_dir * hh), tuple(fc - u_dir * hw + v_dir * hh),
        ]
        return self.badge(f"{key} label", pts, key=key)

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, normal_x: float = 1.0):
        nx = 1.0 if normal_x >= 0 else -1.0
        self.box(f"{key} plate", (x - nx * .0022, y, z), (.0036, len_y + .003, h_z + .003), "frame", .0008)
        hy, hz = len_y * 0.5, h_z * 0.5
        pts = (
            [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
            if nx > 0
            else [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        )
        return self.badge(f"{key} label", pts, key=key)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new(name="UVMap").data
        cuv = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        for loop in obj.data.loops:
            uv[loop.index].uv = cuv[loop.vertex_index]
        self.live.append(obj)
        return obj

    @staticmethod
    def circle(r: float, y: float = 0.0, segments: int = 32):
        return [(r * math.cos(math.tau * i / segments), y, r * math.sin(math.tau * i / segments)) for i in range(segments)]

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "antiglare")
        obj.location = xyz
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            vx, _, vz = verts[loop.vertex_index]
            u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
            uv[loop.index].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def face_oriented(self, name: str, ctr, r: float, normal_vec, up_vec, tile: str):
        n = Vector(normal_vec).normalized()
        up = (Vector(up_vec) - n * Vector(up_vec).dot(n)).normalized()
        right = up.cross(n).normalized()
        if right.cross(up).dot(n) < 0:
            right = -right
        c_v = Vector(ctr)
        segs = 28
        verts = [tuple(c_v + (right * math.cos(math.tau * i / segs) + up * math.sin(math.tau * i / segs)) * r) for i in range(segs)]
        obj = self.card(name, verts, [tuple(range(segs))], "dial")
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            a = math.tau * loop.vertex_index / segs
            uv[loop.index].uv = self.uv(tile, .5 + .5 * math.cos(a), .5 + .5 * math.sin(a))
        self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0015):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r), (0, .93 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action: str | None = None):
        profile = [(1.12, .004), (1.12, -.005), (1.06, -.011), (1.00, -.013), (.90, -.007), (.88, -.003)]
        n = 28
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in self.circle(rr * r, y + off, n)]
        obj = self.mesh(
            f"{name} bezel",
            verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            "black",
            True,
        )
        obj.data.materials.append(self.mat["steel"])
        for poly in list(obj.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1
        self.face(f"{name} dial", (x, y - .004, z), .95 * r, name)
        self.covers.append(self.face(f"{name} glass", (x, y - .014, z), .90 * r))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                self.screw((x + dx * r, y - .004, z + dz * r), .0020)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .77 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .0115, z + r * .68), (.0020, .003, .009), "ink", .0004)
        elif action == "compass":
            self.live.append(self.face("CompassCard", (x, y - .008, z), .79 * r, "Compass"))
            self.box("Compass lubber index", (x, y - .0115, z + r * .70), (.0020, .003, .009), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .90 * r)
            self.disk("Pointer boss", (x, y - .0115, z), .0035, .0022, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        authored = {i for i, m in enumerate(mesh.materials) if m and m.name in UV_AUTHORED_MATERIALS}
        mw = obj.matrix_world
        for poly in mesh.polygons:
            if poly.material_index in authored:
                continue
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for li in poly.loop_indices:
                v = mw @ mesh.vertices[mesh.loops[li].vertex_index].co
                uv_data[li].uv = (v.x, v.y) if (az >= ax and az >= ay) else ((v.y, v.z) if ax >= ay else (v.x, v.z))

    def _bake_vertex_ao(self, obj: bpy.types.Object) -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        authored = {i for i, m in enumerate(data.materials) if m and m.name in UV_AUTHORED_MATERIALS}
        col_attr = data.color_attributes.get("Color") or data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index in authored
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.46, min(1.0, uv2_data[li].uv[0] * 1.06))
                b = li * 4
                rgba[b], rgba[b + 1], rgba[b + 2], rgba[b + 3] = ao, ao, ao, 1.0
        col_attr.data.foreach_set("color", rgba)

    def export(self, output: Path) -> None:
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

        animated_nodes = []
        for node_name, parts, pivot in self.animated_specs:
            pivot_vec = Vector(pivot)
            for p_obj in parts:
                if not p_obj.matrix_world.is_identity:
                    p_obj.data.transform(p_obj.matrix_world)
                    p_obj.matrix_world = Matrix.Identity(4)
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            bpy.context.view_layer.objects.active = joined
            for mod in list(joined.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            mw = joined.matrix_world.copy()
            for v in joined.data.vertices:
                v.co = (mw @ v.co) - pivot_vec
            joined.matrix_world.identity()
            joined.location = pivot_vec
            self._assign_cubic_uvs(joined)
            self.live.append(joined)
            animated_nodes.append(joined)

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
        for anim_obj in animated_nodes:
            bake_contact_ao(anim_obj)
            self._bake_vertex_ao(anim_obj)

        tris = 0
        for obj in self.group.objects:
            obj.data.calc_loop_triangles()
            tris += len(obj.data.loop_triangles)
        print(f"P-39Q cockpit geometry: {tris:,} triangles before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Panel & Armour Outlines (Aligned cleanly to P-39Q eye (0, +0.160, +0.635))
# ---------------------------------------------------------------------------

PANEL_XZ = [
    (-.280, .065), (.280, .065), (.315, .165), (.325, .285),
    (.305, .385), (.250, .445), (.165, .480), (.115, .504),
    (-.115, .504), (-.165, .480), (-.250, .445), (-.305, .385),
    (-.325, .285), (-.315, .165),
]

ARMOUR_XZ = [
    (-.245, -.160), (.245, -.160), (.236, .340), (.196, .580),
    (.136, .740), (-.136, .740), (-.196, .580), (-.236, .340),
]


def panel_y_at(z: float) -> float:
    return PANEL_Y + (z - PANEL_Z_REF) * PANEL_TILT_SLOPE


# ---------------------------------------------------------------------------
# Watertight Deep P-39Q Car-Door Cabin Tub, 37 mm Tunnel, Allison Firewall & Seat
# ---------------------------------------------------------------------------


def build_tub_and_cabin(c: P39QCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    can_bvh = ext["canopy_bvh"]
    sill_table = ext["sill_table"]

    ys = [-1.375 + i * (1.075 - (-1.375)) / 48 for i in range(49)]

    def tub_wall_x(y: float, z: float, inset: float = 0.026) -> float:
        sx, sz, _ = canopy_sill_and_top(y, sill_table)
        ox = fuselage_outer_x(y, max(-0.28, min(sz, z)), fuse_bvh)
        if z < sz - 0.12:
            t_d = min(1.0, max(0.0, (sz - 0.12 - z) / 0.40))
            target = sx * (1.0 - 0.12 * t_d) + 0.016 * math.sin(math.pi * t_d)
            return min(ox - inset, max(0.09, target))
        return min(sx - 0.008, ox - 0.020, 0.362)

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        sx, sz, _ = canopy_sill_and_top(y, sill_table)
        z_top = sz - 0.004
        z_bot = FLOOR_Z - 0.020
        zs = [FLOOR_Z - 0.006, FLOOR_Z + 0.07, FLOOR_Z + 0.16, FLOOR_Z + 0.25, sz - 0.08, sz - 0.03, z_top]
        sb = [(0.0, y, z_bot)]
        for z in zs:
            x = tub_wall_x(y, z)
            sb.append((max(0.05, x), y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    c.skin("Deep curved P-39Q fuselage liner", [tub_ring(y) for y in ys], "paint", thickness=0.006, smooth=True)

    # Upper Dull Dark Green (ANA 611) car-door interior trim panels
    ddg_ys = [-0.25 + i * (0.86 - (-0.25)) / 18 for i in range(19)]
    for side in (-1, 1):
        side_rings = []
        for y in ddg_ys:
            _, sz, _ = canopy_sill_and_top(y, sill_table)
            row = []
            for k in range(5):
                z = -0.02 + (sz - 0.008 - (-0.02)) * k / 4.0
                x = tub_wall_x(y, z) - 0.009
                row.append((side * x, y, z))
            side_rings.append(row if side > 0 else list(reversed(row)))
        c.skin("Dull Dark Green car-door liner", side_rings, "ddg", thickness=0.003, smooth=True)

    # Forward nose-bay firewall (sealing full lower tub + upper arch below windscreen base) & aft bulkhead
    fwd_ring = tub_ring(1.060)
    fwd_can = sample_canopy_ring(1.060, can_bvh, sill_table, count=19)
    fwd_arch = [(p[0] * 0.92, p[2] - 0.018) for p in fwd_can[1:-1]]
    fwd_profile = [(p[0] * 0.92, p[2]) for p in fwd_ring] + fwd_arch
    c.plate("Forward nose firewall", fwd_profile, 1.055, .016, "ddg", .002)
    aft_ring = tub_ring(-1.365)
    c.plate("Aft cabin bulkhead", [(p[0] * 0.90, min(p[2], 0.165)) for p in aft_ring], -1.375, .014, "ddg", .002)

    # Corrugated Metal Floor Planks + Iconic P-39 Central 37 mm M4 Cannon & Allison Driveshaft Tunnel
    flr_ys = [-0.24 + i * (1.05 - (-0.24)) / 24 for i in range(25)]
    flr_rings = []
    for y in flr_ys:
        w = max(0.24, tub_wall_x(y, FLOOR_Z + 0.005, inset=0.028))
        flr_rings.append([(-w, y, FLOOR_Z), (0.0, y, FLOOR_Z - 0.004), (w, y, FLOOR_Z)])
    c.skin("Corrugated metal cockpit floor", flr_rings, "floor", thickness=0.008, smooth=False)
    for x_rib in (-0.24, -0.18, -0.12, 0.12, 0.18, 0.24):
        c.box("Floor corrugation bead", (x_rib, 0.40, FLOOR_Z + 0.004), (.014, 1.24, .008), "floor", .0015)

    # Distinctive P-39 central driveshaft + 37 mm cannon housing running down cockpit floor!
    c.box("Allison driveshaft tunnel", (0.0, 0.36, FLOOR_Z + 0.052), (.112, 1.20, .098), "paint", .014)
    c.box("37mm M4 breech cover", (0.0, 0.78, FLOOR_Z + 0.088), (.124, .340, .072), "antiglare", .012)
    for side in (-1, 1):
        c.box("Aluminum heel plate", (side * .165, 0.56, FLOOR_Z + 0.010), (.108, .440, .009), "alloy", .002)
        for k in range(8):
            c.box("Tread serration", (side * .165, 0.37 + k * .054, FLOOR_Z + 0.016), (.086, .009, .004), "rubber", .0008)
        c.box("Floor edge stiffener", (side * .288, 0.40, FLOOR_Z + 0.012), (.028, 1.20, .016), "paint", .002)

    # Forward Anti-Glare Coaming Deck sealing y in [+0.715, +1.094] edge-to-edge under windscreen
    # (extending cleanly forward to the windscreen foot rim closes extended forward/up see-through slits -> 0.0 deg2)
    cowl_ys = [0.704 + i * (1.094 - 0.704) / 20.0 for i in range(21)]
    cowl_rings = []
    for cy in cowl_ys:
        sx, sz, _ = canopy_sill_and_top(cy, sill_table)
        z_edge = max(sz + 0.240, 0.415)
        can_edge_x = canopy_outer_x(cy, z_edge, can_bvh)
        w_out = min(sx - 0.024, (can_edge_x - 0.018) if can_edge_x is not None else 0.280, 0.295)
        if cy <= 0.960:
            t_f = max(0.0, (cy - 0.755) / (0.960 - 0.755))
            center_z = 0.508 * (1.0 - t_f) + 0.486 * t_f
            p_exp = 1.9
        else:
            t_up = (cy - 0.960) / (1.094 - 0.960)
            center_z = 0.486 * (1.0 - t_up) + 0.544 * t_up
            p_exp = 1.9 + 1.4 * t_up
        can_margin = 0.004 if cy > 1.040 else (0.010 if cy > 1.000 else 0.022)
        fuse_z_margin = 0.004 if cy > 1.040 else 0.008
        row = []
        for k in range(19):
            u = -1.0 + 2.0 * k / 18.0
            cx = u * w_out
            cz = center_z - (abs(u) ** p_exp) * max(0.0, center_z - z_edge)
            can_z = canopy_surface_z(cx, cy, can_bvh)
            if can_z is not None:
                cz = min(cz, can_z - can_margin)
            fh, _, _, _ = fuse_bvh.ray_cast(Vector((cx, cy, 1.4)), Vector((0.0, 0.0, -1.0)), 1.6)
            if fh is not None and fh.z > 0.25:
                cz = min(cz, float(fh.z) - fuse_z_margin)
            fx_lim = fuselage_outer_x(cy, cz, fuse_bvh) - 0.012
            if abs(cx) > fx_lim:
                cx = math.copysign(max(0.0, fx_lim), cx)
            cz = max(sz - 0.012, cz)
            row.append((cx, cy, cz))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming deck", cowl_rings, "antiglare", thickness=0.006, smooth=True)

    # Forward panel side cheek gussets
    for side in (-1, 1):
        cheek_verts = []
        cheek_zs = [0.065, 0.165, 0.275, 0.375, 0.445]
        for z_c in cheek_zs:
            cy = panel_y_at(z_c)
            wx = tub_wall_x(cy, min(z_c, 0.165)) + 0.002
            can_x = canopy_outer_x(cy, z_c, can_bvh) if z_c > 0.175 else None
            if can_x is not None:
                wx = min(wx, can_x - 0.016)
            px = min(wx - 0.022, 0.268 if z_c < 0.35 else 0.215)
            cheek_verts.append((side * px, cy + 0.010, z_c))
            cheek_verts.append((side * wx, cy + 0.010, z_c))
        cheek_faces = [
            (i * 2, i * 2 + 1, (i + 1) * 2 + 1, (i + 1) * 2) if side > 0
            else (i * 2, (i + 1) * 2, (i + 1) * 2 + 1, i * 2 + 1)
            for i in range(len(cheek_zs) - 1)
        ]
        c.mesh("Forward panel side cheek", cheek_verts, cheek_faces, "ddg", smooth=False)

    # Aft Allison V-1710 Mid-Engine Cowling Deck & Radio Shelf behind pilot armour (y in [-1.37, -0.22])
    aft_ys = [-1.36, -1.16, -0.96, -0.76, -0.56, -0.38, -0.22]
    aft_rings = []
    for ay in aft_ys:
        sx, sz, _ = canopy_sill_and_top(ay, sill_table)
        hw = min(sx - 0.018, tub_wall_x(ay, sz))
        row = []
        for k in range(13):
            u = -1.0 + 2.0 * k / 12.0
            ax = u * hw
            az = sz + 0.015 + 0.045 * (1.0 - u * u)
            can_z = canopy_surface_z(ax, ay, can_bvh)
            if can_z is not None:
                az = min(az, can_z - 0.020)
            row.append((ax, ay, az))
        aft_rings.append(row)
    c.skin("Aft Allison engine cowling deck", aft_rings, "ddg", thickness=0.006, smooth=True)
    # Visible top of mid-mounted Allison V-1710 / SCR-522 radio tray seated solidly on aft deck
    deck_z_plenum = aft_rings[4][6][2] + 0.003
    deck_z_radio = 0.5 * (aft_rings[2][6][2] + aft_rings[3][6][2]) + 0.003
    c.box("Aft Allison intake plenum", (0.0, -0.52, deck_z_plenum + 0.087), (.240, .420, .175), "antiglare", .012)
    c.box("Aft SCR-522 receiver chassis", (0.0, -0.86, deck_z_radio + 0.036), (.200, .220, .072), "ddg", .006)

    # Sidewall Frames, Longitudinal Longerons, Car-Door Handles & Sill Coaming
    frame_ys = [-0.22, -0.02, 0.18, 0.38, 0.58, 0.78, 0.96]
    for side in (-1, 1):
        for fy in frame_ys:
            _, sz, _ = canopy_sill_and_top(fy, sill_table)
            pts_f = [
                (side * (tub_wall_x(fy, FLOOR_Z + 0.02 + (sz - 0.014 - (FLOOR_Z + 0.02)) * k / 8.0) - 0.014),
                 fy, FLOOR_Z + 0.02 + (sz - 0.014 - (FLOOR_Z + 0.02)) * k / 8.0)
                for k in range(9)
            ]
            c.tube("Fuselage sidewall frame", pts_f, .0075, "paint", 3)
        for z_lon, rad, m_key in ((0.12, 0.008, "ddg"), (-0.02, 0.0085, "paint"), (-0.15, 0.009, "paint")):
            c.tube("Fuselage longeron", [(side * (tub_wall_x(y, z_lon) - 0.016), y, z_lon) for y in frame_ys], rad, m_key, 3)

        # Car-door interior release lever & roll-down window crank on port & starboard doors
        dx_door = side * (tub_wall_x(0.28, 0.09) - 0.022)
        c.box("Car door latch housing", (dx_door, 0.34, 0.09), (.018, .052, .028), "black", .003)
        c.rod("Car door latch handle", (dx_door, 0.34, 0.09), (dx_door - side * 0.014, 0.27, 0.095), .005, "alloy", 10)
        c.disk("Car door window crank boss", (dx_door, 0.14, 0.06), .012, .010, "steel", 12, (1, 0, 0))
        c.rod("Car door window crank arm", (dx_door - side * 0.008, 0.14, 0.06), (dx_door - side * 0.014, 0.19, 0.03), .004, "alloy", 10)

        sill_in, sill_out = [], []
        for k in range(37):
            y = -1.36 + (1.06 - (-1.36)) * k / 36.0
            sx, sz, _ = canopy_sill_and_top(y, sill_table)
            x_out = min(sx - 0.006, tub_wall_x(y, sz, inset=0.016))
            sill_in.append((side * (x_out - 0.028), y, sz - 0.010))
            sill_out.append((side * x_out, y, sz + 0.001))
        c.skin("Cockpit sill coaming", [sill_in, sill_out] if side > 0 else [sill_out, sill_in], "ddg", thickness=0.006, smooth=False)

        for j, mat_l in enumerate(("brass", "copper", "rubber")):
            z_l = -0.14 + j * 0.022
            pts_w = [(side * (tub_wall_x(yl, z_l, inset=0.036)), yl, z_l) for yl in (-0.18, 0.10, 0.38, 0.66, 0.90)]
            c.tube("Lower sidewall conduit", pts_w, .0042, mat_l, 2)

    # Rear Allison V-1710 Firewall Armour Bulkhead, Bucket Seat, Olive Canvas Cushions & Harness
    c.plate("Pilot armour backplate", ARMOUR_XZ, -0.225, .022, "ddg", .005, tilt_slope=-0.08, z_ref=0.35)
    for side in (-1, 1):
        c.strip("Armour side strut", (side * .155, -0.244, 0.48), (side * .120, -0.46, deck_z_plenum + 0.085), .024, .020, "steel")
        wx = tub_wall_x(-0.225, 0.12)
        c.strip("Armour wall gusset", (side * .220, -0.220, 0.12), (side * wx, -0.220, 0.12), .024, .028, "ddg")
        c.rod("Seat vertical guide rail", (side * .194, -0.202, FLOOR_Z + 0.01), (side * .194, -0.202, 0.48), .011, "steel", 14)
        c.box("Seat rail floor foot", (side * .194, -0.175, FLOOR_Z + 0.016), (.038, .088, .024), "paint", .004)
    c.box("Headrest backing plate", (0.0, -0.228, 0.640), (.178, .012, .108), "ddg", .003, (.08, 0, 0))
    c.box("Leather headrest", (0.0, -0.194, 0.640), (.168, .062, .098), "leather", .024, (.08, 0, 0), smooth=True)

    c.box("Pilot seat bucket pan", (0.0, -0.025, -0.060), (.396, .345, .062), "paint", .024)
    c.box("Seat olive canvas cushion", (0.0, -0.020, -0.014), (.342, .295, .052), "canvas", .020, smooth=True)
    c.box("Pilot seat back", (0.0, -0.180, 0.200), (.370, .050, .430), "paint", .022, (.10, 0, 0))
    c.box("Seat back canvas pad", (0.0, -0.148, 0.210), (.318, .034, .340), "canvas", .016, (.10, 0, 0), smooth=True)
    for side in (-1, 1):
        c.box("Seat bucket side flange", (side * .182, -0.025, 0.010), (.034, .315, .112), "paint", .014)
        web = [
            (side * (.082 + .032 * t), -0.175 + .155 * t, 0.365 - .382 * t)
            for t in (i / 14 for i in range(15))
        ]
        c.skin("Harness webbing", [[(x - .020, y, z), (x, y + .004, z + .004), (x + .020, y, z)] for x, y, z in web], "webbing", .006)

    # Animated ControlColumn (Mounted atop the central driveshaft/cannon tunnel)
    c.box("Control column gimbal housing", (0.0, 0.420, FLOOR_Z + 0.112), (.128, .138, .042), "ddg", .008)
    c.box("Stick boot retainer ring", (0.0, 0.420, FLOOR_Z + 0.134), (.098, .104, .010), "alloy", .003)
    c.disk("Stick dust boot", (0.0, 0.420, FLOOR_Z + 0.175), .032, .080, "rubber", 18, (0, 0, 1))
    stick_parts = [
        c.tube("Bell P-39 control column", [(0.0, 0.420, -0.030), (0.0, 0.435, 0.105), (-.004, 0.428, 0.220), (-.005, 0.420, 0.305)], .0155, "paint", 4),
        c.disk("Bell stick hand grip", (-.005, 0.418, 0.355), .019, .112, "black", 18, (0, 0, 1)),
        c.disk("37mm cannon thumb button", (-.014, 0.418, 0.414), .006, .006, "red", 12, (0, -.22, 1)),
        c.rod("MG firing trigger", (-.005, 0.418, 0.378), (-.005, 0.448, 0.345), .0055, "steel", 8),
    ]
    c.animated_specs.append(("ControlColumn", stick_parts, (0.0, 0.420, -0.065)))

    # Animated RudderPedalLeft / RudderPedalRight (flanking the central driveshaft tunnel)
    c.rod("Rudder torque crossbar", (-.255, 0.720, -0.155), (.255, 0.720, -0.155), .014, "steel", 18)
    for side in (-1, 1):
        px = side * .162
        c.box("Rudder crossbar pillow block", (side * .238, 0.720, -0.180), (.030, .044, .068), "paint", .004)
        pedal_parts = [
            c.strip("Rudder pedal support arm", (px, 0.715, -0.155), (px, 0.675, -0.045), .022, .018, "paint"),
            c.rod("Rudder toe brake cylinder", (px, 0.682, -0.045), (px, 0.725, -0.152), .013, "brass", 14),
            c.plate("Curved ribbed rudder pedal", [
                (px - .044, -.125), (px + .044, -.125), (px + .048, -.020),
                (px + .032, .015), (px - .032, .015), (px - .048, -.020),
            ], 0.665, .016, "alloy", .005),
        ]
        c.animated_specs.append((f"RudderPedal{'Left' if side < 0 else 'Right'}", pedal_parts, (px, 0.720, -0.155)))


# ---------------------------------------------------------------------------
# P-39Q Car-Door Canopy Glazing, Separate Internal Flat Armoured Glass & Framing
# ---------------------------------------------------------------------------


def build_canopy(c: P39QCockpit, ext: dict) -> None:
    can_bvh = ext["canopy_bvh"]
    sill_table = ext["sill_table"]

    bow_y = 0.520       # Forward windscreen arch (top of car door front pillar)
    door_aft_y = -0.180 # Rear car door arch / engine firewall line
    mid_aft_y = -0.680  # Rear observation canopy mid bow
    rear_y = -1.390     # Tapered rear canopy tip
    front_y = 1.095     # Windscreen base at cowling
    foot_rim_y = 1.085

    # 1. Car-door cabin + rear glazing (`HoodPane`) & Curved Outer Windscreen (`QuarterPanes`)
    hood_ys = [rear_y + i * (bow_y - rear_y) / 40 for i in range(41)]
    hood_rings = [sample_canopy_ring(y, can_bvh, sill_table, count=49) for y in hood_ys]
    c.live.append(c.skin("HoodPane", hood_rings, "glass", smooth=True))

    ws_ys = [bow_y + i * (front_y - bow_y) / 16 for i in range(17)]
    ws_rings = [hood_rings[-1]] + [sample_canopy_ring(y, can_bvh, sill_table, count=49) for y in ws_ys[1:]]
    c.live.append(c.skin("QuarterPanes", ws_rings, "glass", smooth=True))

    # 2. Internal Flat Bulletproof Armored Glass (`ArmourPane`)
    #    100% flat 4-vertex quad mounted cleanly INSIDE the curved outer windscreen and
    #    AHEAD of the N-3B reflector sight.
    arm_hw_bot, arm_hw_top = 0.128, 0.094
    arm_y_bot, arm_z_bot = 0.960, 0.490
    arm_y_top, arm_z_top = 0.625, 0.715
    c_bl = Vector((-arm_hw_bot, arm_y_bot, arm_z_bot))
    c_br = Vector((+arm_hw_bot, arm_y_bot, arm_z_bot))
    c_tr = Vector((+arm_hw_top, arm_y_top, arm_z_top))
    c_tl = Vector((-arm_hw_top, arm_y_top, arm_z_top))
    arm_corners = [c_bl, c_br, c_tr, c_tl]
    c.pane("ArmourPane", [tuple(p) for p in arm_corners])

    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n  # points aft-down into cockpit toward pilot
    ws_mid = (c_bl + c_br + c_tr + c_tl) * 0.25

    outer_glass = [v + (ws_mid - v).normalized() * 0.0030 + pane_n * 0.0010 for v in arm_corners]
    inner_glass = [p + pane_n * 0.0125 + (ws_mid - p).normalized() * 0.0020 for p in outer_glass]
    edge_verts, edge_faces = [], []
    for i in range(4):
        o0, o1 = outer_glass[i], outer_glass[(i + 1) % 4]
        i0, i1 = inner_glass[i], inner_glass[(i + 1) % 4]
        base = len(edge_verts)
        for s in range(5):
            t = s / 4.0
            edge_verts.append(tuple(o0.lerp(o1, t)))
            edge_verts.append(tuple(i0.lerp(i1, t)))
        for s in range(4):
            a = base + s * 2
            edge_faces.append((a, a + 2, a + 3, a + 1))
    c.mesh("Armour laminated edge", edge_verts, edge_faces, "armour_edge", smooth=False)

    rebate_prof = [
        (-0.0034, -0.0015), (0.0034, -0.0015), (0.0036, 0.0015), (0.0034, 0.0110),
        (0.0026, 0.0135), (0.0018, 0.0145), (-0.0018, 0.0145), (-0.0026, 0.0135),
        (-0.0034, 0.0110), (-0.0036, 0.0015),
    ]
    for i in range(4):
        pa = arm_corners[i]
        pb = arm_corners[(i + 1) % 4]
        d_edge = (pb - pa).normalized()
        ext_len = 0.0032 if i in (0, 2) else 0.0004
        p0 = pa - d_edge * ext_len
        p1 = pb + d_edge * ext_len
        pts_edge = [p0.lerp(p1, k / 6.0) for k in range(7)]
        c.swept_section(
            "Windscreen armour rebate",
            pts_edge,
            rebate_prof,
            lambda _p: pane_n,
            "frame",
            split_deg=24.0,
            flange_mat="flange",
            flange_edges=(4, 5, 6, 7),
        )
        for t in (0.20, 0.50, 0.80):
            sp = pa.lerp(pb, t) + pane_n * 0.0146
            c.screw(tuple(sp), .0018, tuple(pane_n), "zinc")

    # Compact bottom coaming mounting brackets bolting internal armoured glass to deck
    for side in (-1, 1):
        bx = side * 0.102
        c.box("Armour lower mount bracket", (bx, arm_y_bot - 0.004, 0.478), (0.018, 0.026, 0.026), "frame", .0020)
        c.box("Armour coaming foot plate", (bx, arm_y_bot - 0.006, 0.468), (0.028, 0.036, 0.007), "ddg", .0012)
        c.screw((bx, arm_y_bot - 0.016, 0.472), .0022, (0, 0, 1), "zinc")
    c.box("Armour lower center foot", (0.0, arm_y_bot - 0.005, 0.484), (0.036, 0.024, 0.016), "frame", .0018)

    # 3. Authentic P-39Q Car-Door Canopy Arches, Top Brow Tie & Longitudinal Bars
    bow_prof = [
        (-0.0090, 0.0000), (0.0090, 0.0000), (0.0100, 0.0035), (0.0090, 0.0100),
        (0.0065, 0.0135), (0.0052, 0.0168), (0.0030, 0.0185), (-0.0030, 0.0185),
        (-0.0052, 0.0168), (-0.0065, 0.0135), (-0.0090, 0.0100), (-0.0100, 0.0035),
    ]
    slim_prof = [(u * 0.72, v * 0.72) for u, v in bow_prof]
    shadows = []

    for y_arch, prof, n_cnt in (
        (bow_y, bow_prof, 49),
        (door_aft_y, bow_prof, 41),
        (mid_aft_y, slim_prof, 37),
        (-1.080, slim_prof, 33),
        (-1.370, slim_prof, 25),
    ):
        ring_a = sample_canopy_ring(y_arch, can_bvh, sill_table, count=n_cnt)
        _, sz_a, _ = canopy_sill_and_top(y_arch, sill_table)
        ctr = Vector((0.0, y_arch, sz_a))
        if y_arch < -1.00:
            mid_i = n_cnt // 2
            for seg in (ring_a[:mid_i + 1], ring_a[mid_i:]):
                c.swept_section(
                    "Inner flange", seg, prof,
                    lambda p, center=ctr: (center - p).normalized(),
                    "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
                )
        else:
            c.swept_section(
                "Inner flange", ring_a, prof,
                lambda p, center=ctr: (center - p).normalized(),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
            )
        shadows.append(c.tube("Canopy bow shadow", ring_a, .005, "frame", 3))
        for idx in range(4, n_cnt - 4, 6):
            p = Vector(ring_a[idx])
            in_n = (ctr - p).normalized()
            c.rivet("Canopy bow rivet", tuple(p + in_n * .0170), tuple(in_n), .0020, "frame")

    # Compact brace tying top rail of ArmourPane up to the outer windscreen canopy roof
    top_snap = snap_to_bvh((0.0, arm_y_top, arm_z_top + 0.045), can_bvh)
    brace_fwd = Vector((0.0, top_snap.y, top_snap.z - 0.012))
    brace_aft = Vector((0.0, arm_y_top, arm_z_top)) + pane_n * 0.006
    c.box("Armour brow apex splice", tuple(brace_fwd), (0.036, 0.018, 0.018), "frame", .0020)
    c.strip("Armour brow brace strut", tuple(brace_aft), tuple(brace_fwd), 0.020, 0.010, "frame")

    # Longitudinal car-door upper roof rails (door_aft_y -> bow_y)
    door_ys = [door_aft_y + i * (bow_y - door_aft_y) / 14 for i in range(15)]
    door_rings = [sample_canopy_ring(y, can_bvh, sill_table, count=33) for y in door_ys]
    for bar_idx, bar_inward in ((16, Vector((0.0, 0.0, -1.0))), (9, Vector((-0.68, 0.0, -0.73))), (23, Vector((0.68, 0.0, -0.73)))):
        pts_bar = [r[bar_idx] for r in door_rings]
        c.swept_section(
            "Inner flange", pts_bar, slim_prof, lambda _p, iv=bar_inward: iv,
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
        )

    c.live.append(join_meshes("CabinShadowCanopy", shadows, c.group))

    # Canopy sill rails in 3 gently curved segments so PCA width stays tight
    sill_prof = [
        (-0.0080, 0.000), (0.000, 0.000), (0.0080, 0.000), (0.0088, 0.0035), (0.0080, 0.0095),
        (0.0046, 0.0125), (0.000, 0.0125), (-0.0046, 0.0125), (-0.0080, 0.0095), (-0.0088, 0.0035),
    ]
    full_ys = [-1.370 + i * (foot_rim_y - (-1.370)) / 48 for i in range(49)]
    full_rings = [sample_canopy_ring(y, can_bvh, sill_table, count=25) for y in full_ys]
    for i in (0, 24):
        side = 1 if i == 0 else -1
        pts = [r[i] for r in full_rings]
        for s0, s1 in ((0, 16), (15, 34), (33, 49)):
            c.swept_section(
                "Canopy rail inner face", pts[s0:s1], sill_prof,
                lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.50)).normalized(),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )


# ---------------------------------------------------------------------------
# Stepped USAAF Bell P-39Q Instrument Panel & N-3B Reflector Gunsight
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: P39QCockpit) -> None:
    c.plate(
        "Main instrument panel carrier", PANEL_XZ, PANEL_Y + .001, .022, "antiglare", .004,
        tilt_slope=PANEL_TILT_SLOPE, z_ref=PANEL_Z_REF,
    )
    c.flat_mesh("Main instrument panel face", [(x, panel_y_at(z) - .0005, z) for x, z in PANEL_XZ], [tuple(range(len(PANEL_XZ)))], "panel")
    c.tube("Padded glare-shield brow", [(x, panel_y_at(z) - 0.008, z + .004) for x, z in PANEL_XZ[4:12]], .009, "rubber", 4)

    # Iconic narrow, tall USAAF P-39Q shock-mounted center instrument stack (USAAF P-39Q-1 Fig. 5)
    blind_xz = [(-.126, .094), (.126, .094), (.126, .476), (.106, .498), (-.106, .498), (-.126, .476)]
    c.plate(
        "Shock-mounted flight panel backing", blind_xz, PANEL_Y - .015, .016, "antiglare", .004,
        tilt_slope=PANEL_TILT_SLOPE, z_ref=PANEL_Z_REF,
    )
    c.flat_mesh("Shock-mounted flight instrument panel", [(x, panel_y_at(z) - .0165, z) for x, z in blind_xz], [tuple(range(len(blind_xz)))], "blind")

    # Authentic USAAF P-39Q-1 Pilot's Flight Operating Instructions Fig. 5 dial layout:
    #   Row 1 (flanking N-3B sight): #5 Altimeter (L), #66 Remote Compass (R)
    #   Row 2 (below N-3B crash pad): #7 Turn/Directional Gyro (L), #65 Flight Indicator/Horizon (R)
    #   Row 3 (3x 3-1/8" flight): #10 Airspeed (L), #63 Bank & Turn + SlipBall (C), #9 Climb (R)
    #   Row 4 (3x 3-1/8" engine): #55 Manifold Pressure (L), #61 Tachometer (C), #60 Engine Gage/OilTemp (R)
    #   Row 5a (4x 2-1/4" aux): #44 Clock, #45 Suction, #46 Coolant, #41 Fuel Liquidometer
    #   Row 5b (2x 2-1/4" aux): #42 Gearbox/Hydraulic Press, #48 Carb Air Temp
    #   Starboard wing: #54 Aux/OilPress
    gauges = (
        ("Altitude", -.082, .456, .029, "needle", True),
        ("Compass", .082, .456, .029, "compass", True),
        ("Direction", -.064, .388, .029, "card", True),
        ("Horizon", .064, .388, .029, "horizon", True),
        ("Airspeed", -.076, .316, .030, "needle", True),
        ("Turn", .000, .316, .030, "needle", True),
        ("Climb", .076, .316, .030, "needle", True),
        ("Boost", -.076, .244, .029, "needle", True),
        ("Rpm", .000, .244, .029, "needle", True),
        ("OilTemp", .076, .244, .029, "needle", True),
        ("Clock", -.082, .184, .021, None, True),
        ("Suction", -.028, .184, .021, None, True),
        ("Coolant", .028, .184, .021, "needle", True),
        ("Fuel", .082, .184, .021, "needle", True),
        ("Hydraulic", -.030, .130, .021, None, True),
        ("Carb", .030, .130, .021, None, True),
        ("OilPress", .192, .255, .025, None, False),
    )
    for name, x, z, r, action, on_blind in gauges:
        y = panel_y_at(z) - (.019 if on_blind else .003)
        c.instrument(name, x, y, z, r, action)

    alt_y = panel_y_at(.456) - .019
    c.face("Altimeter thousands inset", (-.082, alt_y - .009, .444), .0095, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.082, alt_y - .0125, .444), .0095, .00075)
    turn_y = panel_y_at(.316) - .019
    c.live.append(c.disk("SlipBall", (.000, turn_y - .011, .303), .0036, .005, "ink", 18))

    # Tricycle Landing Gear Lamp Box (Fig. 5 #8, upper port wing) & P-39Q Limits Plate (upper starboard wing)
    gy = panel_y_at(.378) - .008
    c.box("Gear indicator housing", (-.196, gy, .378), (.072, .022, .030), "ddg", .004)
    c.box("Gear indicator bezel", (-.196, gy - .011, .382), (.064, .006, .016), "black", .002)
    for x, nm, mk in ((-.216, "GearDownLeft", "green"), (-.196, "GearUp", "red"), (-.176, "GearDownRight", "green")):
        c.live.append(c.disk(nm, (x, gy - .014, .382), .0045, .006, mk, 16))
    c.placard_front("Gear", -.196, gy - .013, .368, .064, .014)

    ly = panel_y_at(.378) - .007
    c.box("Limits plate carrier", (.196, ly, .378), (.076, .014, .022), "ddg", .003)
    c.placard_front("Limits", .196, ly - .009, .378, .070, .017)

    # Port-wing 37 mm + 4x .50 Armament Switch Box (Fig. 5 #12-#14) & Bendix-Scintilla Ignition Switch (#36)
    ay = panel_y_at(.285) - .008
    c.box("Armament switch box", (-.205, ay, .285), (.088, .024, .060), "ddg", .005)
    c.placard_front("Armament", -.205, ay - .014, .303, .078, .020)
    for i, sx in enumerate((-.231, -.205, -.179)):
        c.rod("Armament switch toggle", (sx, ay - .014, .273), (sx, ay - .026, .279), .0026, "red" if i == 0 else "alloy", 10)
    iy = panel_y_at(.155) - .008
    c.box("Ignition switch housing", (-.192, iy, .155), (.082, .022, .060), "antiglare", .005)
    c.placard_front("Ignition", -.192, iy - .013, .173, .072, .021)
    c.disk("Magneto switch collar", (-.204, iy - .013, .143), .012, .012, "steel", 16)
    c.box("Magneto rotary key", (-.204, iy - .018, .143), (.0065, .012, .021), "black", .002, (0, .42, 0))

    # Authentic USAAF Bell P-39Q Type N-3B Optical Reflector Gunsight
    # Centered strictly on EYE_BLENDER = (0.000, +0.160, +0.635), cleanly behind ArmourPane!
    c.box("N-3B mounting plinth", (0.0, .635, .506), (.076, .090, .020), "ddg", .004)
    c.box("N-3B sight pedestal", (0.0, .615, .530), (.062, .074, .048), "black", .006)
    c.placard_front("N3BSwitch", 0.0, .576, .528, .054, .0160)
    c.disk("N-3B lamp housing", (0.0, .590, .566), .028, .072, "black", 24, (0, 1, 0))
    c.disk("N-3B collimator rim", (0.0, .584, .586), .024, .010, "black", 24, (0, 0, 1))
    c.disk("N-3B projection lens", (0.0, .584, .590), .019, .004, "blue", 24, (0, 0, 1))
    c.box("N-3B crash pad", (0.0, .548, .566), (.066, .018, .040), "leather", .008, smooth=True)
    c.tube("N-3B power cable", [(.030, .590, .552), (.034, .618, .524), (.034, .648, .502)], .0030, "rubber", 2)

    # ReflectorPane centered strictly at (0.000, +0.575, +0.635) matching eye_m = [0, 0.160, 0.635]!
    refl_pane = [(-.040, .558, .605), (.040, .558, .605), (.040, .592, .665), (-.040, .592, .665)]
    c.pane("ReflectorPane", refl_pane)
    rn = (Vector(refl_pane[1]) - Vector(refl_pane[0])).cross(Vector(refl_pane[3]) - Vector(refl_pane[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0034) for p in refl_pane]
    c.mesh(
        "Reflector glass edge", [*refl_pane, *refl_back],
        [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False,
    )
    for side in (-1, 1):
        ear_v, ear_f = corner_ear(
            refl_pane[0], refl_pane[1], refl_pane[3], side, .0034,
            overlap=.0032, outboard=.0048, top_in=.012, top_out=.017,
            below=.004, front=.0024, back=.0024,
        )
        c.bevel(c.mesh("N-3B glass ear", ear_v, ear_f, "black"), .0008)
        foot = [ear_v[k] for k in (0, 1, 4, 5)]
        cx0, cx1 = .026, max(abs(p[0]) for p in ear_v) + .001
        cy0, cy1 = min(p[1] for p in foot) - .001, .594
        cz1 = max(p[2] for p in foot) + .001
        c.box(
            "N-3B glass cheek",
            (side * (cx0 + cx1) * .5, (cy0 + cy1) * .5, (.578 + cz1) * .5),
            (cx1 - cx0, cy1 - cy0, cz1 - .578), "black", .0025,
        )


# ---------------------------------------------------------------------------
# Port & Starboard USAAF Bell P-39Q Consoles (Tucked cleanly below car-door sill Z=0.169)
# ---------------------------------------------------------------------------


def build_consoles(c: P39QCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    sill_table = ext["sill_table"]

    def wall_x(side: int, y: float, z: float) -> float:
        sx, _, _ = canopy_sill_and_top(y, sill_table)
        ox = fuselage_outer_x(y, max(-0.22, min(0.16, z)), fuse_bvh)
        return side * min(sx - 0.012, ox - 0.026, 0.352)

    # Port console shelf + struts (below car-door sill Z=0.169)
    c.box("Port console structure", (-.308, .280, -.015), (.078, .760, .120), "ddg", .008)
    for my in (-.02, .18, .38, .58):
        c.rod("Port console wall strut", (-.308, my, -.015), (wall_x(-1, my, -.015), my, -.015), .009, "paint", 10)
        c.rod("Port console lower knee brace", (-.272, my, -.072), (wall_x(-1, my, -.145), my, -.145), .008, "paint", 10)

    # Bell P-39Q Throttle Quadrant (Animated ThrottleLever, PropLever, MixtureLever)
    qx, qy, qz = -.302, .385, .058
    q_parts = [
        c.box("P-39 throttle quadrant housing", (qx, qy, qz), (.082, .210, .032), "antiglare", .006),
        c.disk("Quadrant friction wheel", (-.248, qy, qz - .014), .018, .010, "black", 20, (1, 0, 0)),
    ]
    for sx in (-.332, -.312, -.292, -.272):
        q_parts.append(c.box("Quadrant gate cheek", (sx, qy - .005, qz + .016), (.007, .165, .006), "steel", .001))
    join_meshes("P-39 throttle quadrant", q_parts, c.group)
    c.placard_console("Power", qx + .004, qy + .085, qz + .020, .072, .020, side=-1)

    for lx, ly_t, lz_t, anim in (
        (-.322, .418, .172, "ThrottleLever"),
        (-.302, .395, .158, "PropLever"),
        (-.282, .372, .144, "MixtureLever"),
    ):
        arm = c.tube(f"{anim} lever arm", [(lx, qy - .005, qz + .006), (lx, qy + .002, qz + .054), (lx, ly_t, lz_t)], .0056, "steel", 3)
        l_parts = [arm]
        if anim == "ThrottleLever":
            l_parts.append(c.rod("Throttle grip cylinder", (lx - .013, ly_t, lz_t), (lx + .013, ly_t, lz_t), .010, "rubber", 18))
        elif anim == "PropLever":
            l_parts.append(c.disk("Prop RPM knob", (lx, ly_t, lz_t), .010, .016, "black", 14, (1, 0, 0)))
        else:
            l_parts.append(c.box("Mixture notched grip", (lx, ly_t, lz_t), (.015, .018, .012), "red", .004))
        c.animated_specs.append((anim, l_parts, (lx, qy - .005, qz + .006)))

    # Coolant/Oil Cooler Shutter Controls & Fuel Selector
    c.box("Cooler shutter slide box", (-.300, .528, .052), (.066, .092, .024), "antiglare", .005)
    c.placard_console("Coolers", -.297, .494, .068, .060, .0165, side=-1)
    fx, fy, fz = -.228, .395, -.135
    c.box("Fuel selector floor stanchion", (fx - .014, fy, -.185), (.054, .068, .095), "paint", .004)
    c.box("Fuel selector floor housing", (fx, fy, fz), (.082, .088, .042), "ddg", .005, rotation=(math.radians(-62.0), 0, 0))
    c.placard_front("FuelSelector", fx, fy + .018, fz + .018, .066, .019, tilt_deg=-62.0)

    # Port Gear & Wing Flap Selector Levers (Animated GearLever & FlapLever)
    fgx, fgy, fgz = -.294, .615, .022
    c.box("Gear and flap selector box", (fgx, fgy, fgz), (.068, .088, .060), "antiglare", .006)
    c.rod("Gear selector wall mount", (fgx, fgy, fgz), (wall_x(-1, fgy, fgz), fgy, fgz), .008, "paint", 10)
    gear_parts = [
        c.tube("Landing gear handle shaft", [(-.276, .628, .030), (-.268, .622, .076), (-.260, .616, .112)], .0058, "steel", 3),
        c.disk("Landing gear wheel knob", (-.256, .616, .114), .014, .010, "rubber", 18, (1, 0, 0)),
    ]
    c.animated_specs.append(("GearLever", gear_parts, (-.276, .628, .030)))
    flap_parts = [
        c.tube("Wing flap lever shaft", [(-.310, .595, .030), (-.306, .590, .072), (-.302, .584, .102)], .0052, "steel", 3),
        c.box("Wing flap airfoil grip", (-.302, .584, .106), (.020, .028, .008), "black", .003),
    ]
    c.animated_specs.append(("FlapLever", flap_parts, (-.310, .595, .030)))
    c.placard_console("FlapGear", fgx + .004, fgy + .028, fgz + .032, .064, .018, side=-1)

    # Aft Port Trim Pedestal (Animated ElevatorTrimWheel & RudderTrimWheel)
    tx, ty, tz = -.302, .110, .050
    c.box("Trim pedestal housing", (tx, ty, tz), (.072, .195, .028), "antiglare", .006)
    c.placard_console("Trim", tx + .022, ty + .008, tz + .018, .064, .018, side=-1, along_y=True)
    rw_x, rw_y, rw_z, rw_r = -.310, .072, tz + .022, .022
    rw_parts = [c.disk("Rudder trim wheel", (rw_x, rw_y, rw_z), rw_r, .014, "black", 20, (0, 0, 1))]
    c.animated_specs.append(("RudderTrimWheel", rw_parts, (rw_x, rw_y, rw_z)))
    ew_x, ew_y, ew_z, ew_r = -.256, .125, -.004, .044
    ew_pts = [(ew_x, ew_y + ew_r * math.cos(math.tau * i / 24), ew_z + ew_r * math.sin(math.tau * i / 24)) for i in range(25)]
    ew_parts = [
        c.tube("Elevator trim wheel rim", ew_pts, .0070, "black", 2),
        c.rod("Elevator trim axle", (tx, ew_y, ew_z), (ew_x + .010, ew_y, ew_z), .009, "steel", 12),
    ]
    for k in range(4):
        a = math.tau * k / 4.0
        ew_parts.append(c.rod("Elevator trim spoke", (ew_x, ew_y, ew_z), (ew_x, ew_y + ew_r * math.cos(a), ew_z + ew_r * math.sin(a)), .0045, "steel", 8))
    c.animated_specs.append(("ElevatorTrimWheel", ew_parts, (ew_x, ew_y, ew_z)))

    # Starboard console shelf + A-12 Oxygen Regulator + Electrical Panel + Radio
    c.box("Starboard console structure", (.308, .280, -.015), (.078, .760, .120), "ddg", .008)
    for my in (-.02, .18, .38, .58):
        c.rod("Starboard console wall strut", (.308, my, -.015), (wall_x(1, my, -.015), my, -.015), .009, "paint", 10)
        c.rod("Starboard console lower brace", (.272, my, -.072), (wall_x(1, my, -.145), my, -.145), .008, "paint", 10)

    drum_x, drum_y, drum_z = .312, .530, .068
    oxy_parts = [
        c.disk("A-12 oxygen diaphragm drum", (drum_x, drum_y, drum_z), .042, .032, "black", 24, (1, 0, 0)),
        c.rod("Oxygen wall mount", (drum_x, drum_y, drum_z), (wall_x(1, drum_y, drum_z), drum_y, drum_z), .008, "frame", 10),
        c.box("A-12 oxygen manifold box", (.302, .435, .058), (.070, .088, .044), "antiglare", .006),
        c.tube("A-12 corrugated oxygen hose", [(drum_x - .014, drum_y - .034, drum_z - .012), (.256, .390, .032), (.250, .200, .012), (.278, -.080, .038)], .010, "rubber", 3),
    ]
    join_meshes("A-12 oxygen regulator", oxy_parts, c.group)
    c.placard_side("OxygenReg", .265, .435, .058, .062, .0206, normal_x=-1.0)
    og_n = Vector((-.55, -.42, .72)).normalized()
    og_up = Vector((0.0, .84, .54)).normalized()
    og_ctr = Vector((.296, .438, .082))
    c.disk("Oxygen gauge bezel", tuple(og_ctr), .019, .009, "black", 20, tuple(og_n))
    c.face_oriented("Oxygen regulator dial", tuple(og_ctr + og_n * .0050), .0165, og_n, og_up, "Oxygen")
    c.covers.append(c.disk("Oxygen gauge glass", tuple(og_ctr + og_n * .0066), .016, .001, "glass", 18, tuple(og_n)))

    ex, ey, ez, slope = .304, .265, .056, 18.0
    c.box("Electrical switch and breaker box", (ex, ey, ez), (.074, .205, .036), "antiglare", .006, rotation=(0.0, -math.radians(slope), 0.0))
    c.placard_console("Electrical", ex - .005, ey + .080, ez + .021, .070, .018, side=1, slope_deg=slope)
    cs, ss = math.cos(math.radians(slope)), math.sin(math.radians(slope))
    n_s, e_s = Vector((-ss, 0.0, cs)), Vector((cs, 0.0, ss))
    for i in range(5):
        sy = ey + .044 - i * .028
        p_sw = Vector((ex, sy, ez)) - e_s * .016 + n_s * .019
        c.rod("Electrical toggle switch", tuple(p_sw + n_s * .002), tuple(p_sw + n_s * .020 + Vector((0, -.005, 0))), .0026, "red" if i == 0 else "alloy", 10)
        p_cb = Vector((ex, sy, ez)) + e_s * .016 + n_s * .019
        c.disk("Circuit breaker button", tuple(p_cb + n_s * .005), .0045, .007, "black", 12, tuple(n_s))

    rx, ry, rz = .304, .060, .060
    c.box("VHF radio controller box", (rx, ry, rz), (.072, .134, .044), "antiglare", .006)
    c.rod("Radio box wall mount", (rx + .018, ry, rz), (wall_x(1, ry, rz) + .014, ry, rz), .009, "paint", 10)
    c.placard_console("Radio", rx - .003, ry + .038, rz + .025, .064, .020, side=1, along_y=True)
    for i in range(5):
        c.disk("Radio preset button", (rx - .012, ry + .006 - i * .016, rz + .029), .0040, .006, "red" if i == 4 else "black", 10, (0, 0, 1))
    c.box("Starboard leather map case", (.314, -.080, .005), (.050, .112, .106), "leather", .010)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: P39QCockpit, ext: dict) -> None:
    sill_table = ext["sill_table"]
    rings = []
    for y in (-1.35, -0.75, -0.22, .18, .58, 1.05):
        sx, sz, _ = canopy_sill_and_top(y, sill_table)
        ox = min(sx - 0.012, 0.352)
        rings.append([
            (ox, y, sz), (.94 * ox, y, .00), (.62 * ox, y, FLOOR_Z),
            (-.62 * ox, y, FLOOR_Z), (-.94 * ox, y, .00), (-ox, y, sz),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", PANEL_XZ, PANEL_Y + .018, .010, "frame", 0, tilt_slope=PANEL_TILT_SLOPE, z_ref=PANEL_Z_REF))
    c.live.append(c.plate("CabinShadowHeadPlate", ARMOUR_XZ, -0.236, .011, "frame", 0, tilt_slope=-0.08, z_ref=0.35))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="p39q_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "p39q_cockpit_atlas.png")
        subprocess.run(
            ["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path],
            check=True,
        )
        surface_maps = {
            key: (str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png"))
            for key in ("crinkle", "ddg", "intgreen", "floor", "canvas", "rubber")
        }
        c = P39QCockpit(atlas_path, surface_maps)
        build_tub_and_cabin(c, ext)
        build_canopy(c, ext)
        build_panel_and_sight(c)
        build_consoles(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_p39q_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/p39q/model/p39q_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/p39q/model/p39q_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
