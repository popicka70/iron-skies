"""Build the showcase Messerschmitt Me 262 A-1a Schwalbe cockpit (W.Nr. 500071).

Refitted directly to the Dec 8 photoreal `me262-a1a_lod0.glb` exterior BVHs
(`FuselageFront`, `FuselageCenter`, `FuselageRear`, `Canopy`, `CanopyHoodGlass`)
so the triangular shark-fin fuselage tub, sloped cheek liners, forward cowl
deck, aft armoured deck/bulkhead, thick armoured triangular windscreen, and
teardrop canopy framing seal cleanly with zero exterior skin penetration and
zero gaps leaking to sky or ground, while preserving every live node and
material contract expected by `FighterCockpit.cs` (`Fit.Me262`).

100% original geometry & procedural textures (Protected ADR-0015).
Zero swastikas, Balkenkreuz, or regime insignia.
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
    from build_bf109_cockpit import (  # noqa: E402
        _frame,
        bezel_code_ring,
        cable_loom,
        corrugated_hose,
        lathe,
        padded_roll,
    )


# ---------------------------------------------------------------------------
# Phase 3 Tier 2 polish helpers (IL-2 reference study; Me 262, Ar 234, Mosquito,
# Bf 110). The other three Tier 2 builders import them from here. They build on
# the Axis Tier 1 helpers in build_bf109_cockpit.py and take the builder context
# `c` (mesh(), box(), face(), screw(), rivet(), needle(), mat, covers, live).
# ---------------------------------------------------------------------------

# Luftwaffe instrument colour code on the bezel face: yellow Kraftstoff, brown
# Schmierstoff, red engine/thrust (Drehzahl, Abgastemperatur, Schubdüse, Ladedruck),
# blue Sauerstoff, green Kühlstoff. Blind-flying instruments stay matte black.
TIER2_BEZEL_CODE: dict[str, str] = {
    "RpmLeft": "red", "RpmRight": "red", "Rpm": "red", "RpmL": "red", "RpmR": "red",
    "GasTempLeft": "red", "GasTempRight": "red", "NozzlePos": "red",
    "Boost": "red", "BoostL": "red", "BoostR": "red", "BoostLeft": "red", "BoostRight": "red",
    "FuelPressure": "yellow", "FuelPressureL": "yellow", "FuelPressureR": "yellow",
    "FuelFront": "yellow", "FuelRear": "yellow", "Fuel": "yellow", "FuelContents": "yellow",
    "FuelLeft": "yellow", "FuelRight": "yellow",
    "OilPressure": "oxide", "OilTemp": "oxide", "OilTempL": "oxide", "OilTempR": "oxide",
    "OilPressureL": "oxide", "OilPressureR": "oxide", "OilTempLeft": "oxide", "OilTempRight": "oxide",
    "OilPressureLeft": "oxide", "OilPressureRight": "oxide", "FuelPressureLeft": "yellow", "FuelPressureRight": "yellow",
    "Coolant": "green", "CoolantL": "green", "CoolantR": "green",
    "CoolantLeft": "green", "CoolantRight": "green",
    "Oxygen": "blue", "OxygenFlow": "blue",
}

# Recessed 9-step lathe bezel (back flange, rounded shoulder, flat face band, crest,
# chamfered inner lip): the dial sits 10.5 mm behind the crest (IL-2 study Pillar 2).
RECESSED_BEZEL = [
    (1.14, .004), (1.14, -.004), (1.11, -.0095), (1.075, -.0128),
    (1.00, -.0140), (.965, -.0145), (.925, -.0112), (.905, -.0060), (.89, -.002),
]


def tier2_instrument(c, name: str, x: float, y: float, z: float, r: float, action: str | None,
                     tile: str | None, flange_mat: str, dial_frac: float, code: str | None = None,
                     flange_frac: float = 2.08, screw_r: float = .0021):
    """Panel instrument with a recessed lathe bezel, colour band and visible corner screws.

    Dial, cover glass, needle and live-node positions are the builders' originals, so the
    `FighterCockpit` bindings and the needle spin axes are unchanged.
    """
    tile_key = tile or name
    c.box(f"{name} flange", (x, y + .003, z), (r * flange_frac, .010, r * flange_frac),
          flange_mat, min(.006, r * .16))
    n = 48
    prof = RECESSED_BEZEL
    verts = [(x + vx, yy, z + vz) for rr, off in prof for vx, yy, vz in c.circle(rr * r, y + off, n)]
    obj = c.mesh(
        f"{name} bezel", verts,
        [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
         for i in range(len(prof) - 1) for j in range(n)],
        "black", True, split_deg=50.0,
    )
    obj.data.materials.append(c.mat["steel"])
    # Worn bright edge on the crest and the chamfered inner lip only.
    for poly in list(obj.data.polygons)[5 * n:7 * n]:
        poly.material_index = 1
    if code is not None and code in c.mat:
        bezel_code_ring(c, name, x, y - .0134, z, r, code)
    c.face(f"{name} dial", (x, y - .004, z), dial_frac * r, tile_key)
    c.covers.append(c.face(f"{name} glass", (x, y - .0155, z), (dial_frac - .05) * r))
    # 4 slotted mounting screws in the square flange corners, clear of the bezel.
    k = .87 if flange_frac >= 2.0 else .84
    for dx in (-k, k):
        for dz in (-k, k):
            c.screw((x + dx * r, y - .0036, z + dz * r), screw_r)
    if action == "horizon":
        c.live.append(c.face("HorizonBall", (x, y - .008, z), .79 * r))
    elif action == "card":
        c.live.append(c.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
        c.box("Lubber index", (x, y - .012, z + r * .68), (.0022, .003, .009), "ink", .0004)
    elif action:
        c.needle("Needle" + name, (x, y - .010, z), .88 * r)
        c.disk("Pointer boss", (x, y - .012, z), .0036, .0022, "black", 14)


def dome_rivet(c, name: str, p, normal, radius: float = .0019, mat_key: str = "zinc"):
    """Domed rivet head (same 3-ring dome as the builders' rivet(); works on every Tier 2 class)."""
    axis = Vector(normal).normalized()
    u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < .9 else Vector((1, 0, 0))).normalized()
    v = axis.cross(u)
    rings = [(1.0, 0.0), (.78, .35), (.32, .52)]
    n = 8
    verts = [Vector(p) + radius * (h * axis + rr * (math.cos(a) * u + math.sin(a) * v))
             for rr, h in rings for a in (math.tau * i / n for i in range(n))]
    faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(rings) - 1) for j in range(n)] + [tuple((len(rings) - 1) * n + i for i in range(n))]
    return c.mesh(name, verts, faces, mat_key, smooth=True)


def rivet_polyline(c, name: str, pts, normal_fn, lift: float, every: int = 2, radius: float = .0019,
                   mat_key: str = "zinc", skip_ends: int = 1):
    """Domed rivets along a frame's inner face: every `every`-th point, lifted along normal_fn(p)."""
    pts = [Vector(q) for q in pts]
    for i in range(skip_ends, len(pts) - skip_ends, every):
        nrm = Vector(normal_fn(pts[i])).normalized()
        dome_rivet(c, name, tuple(pts[i] + nrm * lift), tuple(nrm), radius, mat_key)


def node_gusset(c, name: str, p, normal, along, size: float = .030, thick: float = .0016,
                mat_key: str = "frame", rivet_mat: str = "zinc"):
    """Rounded-square corner gusset (doubler) where a bow meets a rail, with 4 domed rivets."""
    nrm = Vector(normal).normalized()
    t = Vector(along) - nrm * Vector(along).dot(nrm)
    t = t.normalized() if t.length_squared > 1e-10 else _frame(nrm)[1]
    b = nrm.cross(t).normalized()
    o = Vector(p)
    m = 24
    outline = []
    for i in range(m):
        a = math.tau * (i + .5) / m
        ca, sa = math.cos(a), math.sin(a)
        outline.append((size * .5 * math.copysign(abs(ca) ** .45, ca), size * .5 * math.copysign(abs(sa) ** .45, sa)))
    verts = [tuple(o + t * u + b * v + nrm * h) for h in (0.0, thick) for u, v in outline]
    faces = [tuple(range(m - 1, -1, -1)), tuple(range(m, 2 * m))]
    faces += [(i, (i + 1) % m, m + (i + 1) % m, m + i) for i in range(m)]
    c.mesh(name, verts, faces, mat_key, smooth=False)
    for su in (-.30, .30):
        for sv in (-.30, .30):
            dome_rivet(c, f"{name} rivet", tuple(o + t * su * size + b * sv * size + nrm * thick), tuple(nrm),
                       .0017, rivet_mat)


def hinged_sun_filter(c, name: str, hinge_a, hinge_b, fold_dir, depth: float, frame_mat: str = "frame",
                      glass_mat: str = "sun_filter"):
    """Revi sun filter folded almost flat: thin tinted glass, ~2.3 mm frame, 3-knuckle hinge."""
    a, b = Vector(hinge_a), Vector(hinge_b)
    d = Vector(fold_dir).normalized() * depth
    pts = [a, b, b + d, a + d]
    c.mesh(f"{name} glass", [tuple(q) for q in pts], [(0, 1, 2, 3)], glass_mat, smooth=False)
    for p0, p1 in ((pts[1], pts[2]), (pts[2], pts[3]), (pts[3], pts[0])):
        c.strip(f"{name} frame", tuple(p0), tuple(p1), .0023, .0023, frame_mat)
    span = b - a
    for k in (.08, .5, .92):
        mid = a + span * k
        c.rod(f"{name} hinge knuckle", tuple(mid - span.normalized() * .006), tuple(mid + span.normalized() * .006),
              .0018, "steel", 10)


def yellow_mushroom_knob(c, name: str, top, axis, r: float = .016, mat_key: str = "yellow"):
    """Ar 234 / Me 262 throttle grip: wide domed mushroom cap on a short neck (lathe, closed)."""
    prof = [(r * .30, -r * 1.25), (r * .42, -r * 1.25), (r * .46, -r * .72), (r * .98, -r * .58),
            (r, -r * .36), (r * .90, -r * .08), (r * .62, r * .10), (r * .30, r * .16)]
    return lathe(c, name, top, axis, prof, mat_key, 28)


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Me 262 A-1a Luftwaffe Jet Dial & Stencil Atlas (6x6)
# Calibrated 1:1 to FighterCockpit.cs Fit.Me262 angles.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 340
ATLAS_COLS = 6
CARD_AUDIT_ID = "me262-a1a"
ART_PX = 512

# (title, unit, marks, angles_cw_from_12, minor_divisions)
ME262_DIALS: dict[str, tuple] = {
    "Airspeed": (
        "FAHRT", "km/h",
        (0, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000),
        (-150, -120, -90, -60, -30, 0, 30, 60, 90, 120, 150),
        2,
    ),
    "Horizon": ("", "", (), (), 1),
    "Climb": (
        "STEIGT/SINKT", "m/s",
        (30, 20, 10, 5, 0, 5, 10, 20, 30),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("KURS", "", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "Homing": ("AFN 2", "ZIELFLUG", (), (), 1),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "RpmLeft": ("DREHZAHL L", "x1000 U/min", (0, 2, 4, 6, 8, 10, 12), tuple(range(-135, 136, 45)), 4),
    "RpmRight": ("DREHZAHL R", "x1000 U/min", (0, 2, 4, 6, 8, 10, 12), tuple(range(-135, 136, 45)), 4),
    "GasTempLeft": ("ABGASTEMP. L", "°C x100", (0, 2, 4, 6, 8, 10), (-135, -81, -27, 27, 81, 135), 4),
    "GasTempRight": ("ABGASTEMP. R", "°C x100", (0, 2, 4, 6, 8, 10), (-135, -81, -27, 27, 81, 135), 4),
    "FuelFront": ("KRAFTSTOFF", "VORN · x100 L", (0, 2, 4, 6, 9), (-135, -67.5, 0, 67.5, 135), 4),
    "FuelRear": ("KRAFTSTOFF", "HINTEN · x100 L", (0, 2, 4, 6, 9), (-135, -67.5, 0, 67.5, 135), 4),
    "FuelPressure": ("EINSPR.-DRUCK", "kg/cm²", (0, 20, 40, 60, 80), (-135, -67.5, 0, 67.5, 135), 4),
    "OilPressure": ("ÖLDRUCK", "kg/cm²", (0, 2, 4, 6, 8), (-135, -67.5, 0, 67.5, 135), 4),
    "NozzlePos": ("SCHUBDÜSE", "EIN / AUS", (0, 25, 50, 75, 100), (-135, -67.5, 0, 67.5, 135), 5),
    "Stabiliser": ("HÖHENFLOSSE", "KOPF / SCHWANZ", ("-6", "-3", "0", "+3", "+6"), (-65, -32.5, 0, 32.5, 65), 3),
    "RudderTrim": ("SEITENRUDER", "LINKS / RECHTS", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 3),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "OxygenFlow": ("ATEMWÄCHTER", "DURCHFLUSS", (), (), 1),
}

ME262_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(105, 150, (198, 46, 36))],
    "RpmLeft": [(0, 60.75, (64, 154, 72)), (60.75, 67.5, (208, 164, 52)), (67.5, 135, (198, 46, 36))],
    "RpmRight": [(0, 60.75, (64, 154, 72)), (60.75, 67.5, (208, 164, 52)), (67.5, 135, (198, 46, 36))],
    "GasTempLeft": [(-27, 40.5, (64, 154, 72)), (40.5, 54.0, (208, 164, 52)), (54.0, 135, (198, 46, 36))],
    "GasTempRight": [(-27, 40.5, (64, 154, 72)), (40.5, 54.0, (208, 164, 52)), (54.0, 135, (198, 46, 36))],
    "FuelFront": [(-135, -82, (198, 46, 36))],
    "FuelRear": [(-135, -82, (198, 46, 36))],
    "Oxygen": [(-135, -80, (198, 46, 36)), (-45, 135, (56, 136, 186))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234",
    "Altitude": "Fl.22320",
    "Climb": "Fl.22382",
    "RpmLeft": "Jumo 004B · Fl.20280",
    "RpmRight": "Jumo 004B · Fl.20280",
    "GasTempLeft": "Fl.20355",
    "GasTempRight": "Fl.20355",
    "FuelFront": "Fl.20723",
    "FuelRear": "Fl.20723",
    "FuelPressure": "Fl.20515",
    "OilPressure": "Fl.20512",
    "NozzlePos": "Jumo 004B",
    "Oxygen": "Fl.30420",
}

# True aspect-ratio German Luftwaffe placards: (line1, line2, aspect_w_over_h, style)
ME262_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Sight": ("REVI 16 B", "Fl. 52955  ·  EZ 42", 2.6, "dark"),
    "Power": ("SCHUBHEBEL  JUMO 004 B", "LINKS   /   RECHTS", 4.63, "dark"),
    "Starter": ("ANLASSER  RIEDEL", "LINKS   /   RECHTS", 3.4, "dark"),
    "FuelCock": ("KRAFTSTOFFHAHN", "ZU  ·  ANL.  ·  AUF", 3.4, "yellow"),
    "Trim": ("HÖHENFLOSSE", "KOPFLASTIG / SCHWANZLASTIG", 3.18, "dark"),
    "Flap": ("LANDEKLAPPEN", "EIN  ·  START  ·  LAND", 3.4, "dark"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 4.1, "dark"),
    "Charging": ("SZKK 4  —  4x MK 108", "30 mm  ·  SCHUSSZÄHLER", 3.92, "dark"),
    "Counter100": ("1 0 0", "MK 108", 2.0, "counter"),
    "Counter80": ("0 8 0", "MK 108", 2.0, "counter"),
    "Rocket": ("R4M  ORKAN", "EINZEL  /  SALVE", 3.09, "dark"),
    "Electrical": ("BORDNETZ  —  SELBSTSCHALTER", "TRIEBWERK L/R  ·  WAFFEN  ·  FUNK", 10, "dark"),
    "Radio": ("FuG 16 ZY", "FERN  /  NAH  /  Y  /  FT", 4.42, "dark"),
    "CanopyRelease": ("NOTABWURF  HAUBE", "ROTEN GRIFF ZIEHEN", 3.6, "red"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(ME262_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(ME262_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS


def _load_pil_font(size: int):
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
            if r > 0.74:
                t = min(1.0, (r - 0.74) / 0.26)
                shade = 1.0 - 0.48 * (t * t)
            else:
                shade = 1.0 + 0.04 * (1.0 - r / 0.74)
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


def generate_me262_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Me 262 A-1a jet dial & stencil atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 26))
    fonts = {s: _load_pil_font(s) for s in (16, 18, 20, 22, 24, 26, 28, 32, 34, 36, 42, 48)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(ME262_DIALS.items()):
        rng = random.Random(idx * 131 + 262)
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
                tpx[xx, yy] = (max(12, v - 1), max(14, v), max(16, v + 2))

        draw = ImageDraw.Draw(tile)
        ink = (234, 228, 184)
        muted = (164, 162, 138)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 60), width=2)

        for a0, a1, col in ME262_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                if name == "Airspeed":
                    fsize = 20
                    rad_txt = 152
                else:
                    fsize = 34 if len(marks) <= 8 else 26
                    rad_txt = 154
                draw.text(dial_pt(angle, rad_txt), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 198 if is_half else 207
                        draw.line((dial_pt(sub, 223), dial_pt(sub, r_in)),
                                  fill=ink if is_half else muted, width=4 if is_half else 3)

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "OxygenFlow"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 50, 54), outline=(82, 86, 90), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label:
            f_lbl = fonts[24 if len(label) > 12 else (28 if len(label) > 9 else 32)]
            draw.text((c, 194 if name in {"Stabiliser", "RudderTrim"} else 188), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in FL_CODES:
            draw.text((c, 392), FL_CODES[name], font=fonts[16], fill=(116, 120, 114), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 192
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(34, 38, 42), outline=muted, width=5)
            draw.line((c, 160, c, 194), fill=ink, width=6)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 74), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 114, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)

        elif name == "Homing":
            draw.ellipse((c - 170, c - 170, c + 170, c + 170), outline=muted, width=4)
            draw.line((c - 150, c, c + 150, c), fill=muted, width=3)
            draw.line((c, c - 150, c, c + 150), fill=muted, width=3)
            # Crossed localizer / glidepath needles
            draw.line((c - 8, c - 140, c + 12, c + 140), fill=ink, width=7)
            draw.line((c - 138, c + 14, c + 138, c - 10), fill=(214, 170, 64), width=6)
            draw.text((c - 124, c - 26), "L", font=fonts[28], fill=ink, anchor="mm")
            draw.text((c + 124, c - 26), "R", font=fonts[28], fill=ink, anchor="mm")

        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8,
                                   fill=(36, 40, 42), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name in {"OilPressure", "FuelPressure", "NozzlePos", "Oxygen", "Clock"}:
            ang_park = {
                "OilPressure": 10.0,
                "FuelPressure": 28.0,
                "NozzlePos": -18.0,
                "Oxygen": 42.0,
                "Clock": 308.0,
            }[name]
            px1, py1 = dial_pt(ang_park, 176)
            px0, py0 = dial_pt(ang_park + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
            if name == "Clock":
                draw.ellipse((c - 58, c + 36, c + 58, c + 152), outline=muted, width=3)
                draw.line((c, c + 94, c + 24, c + 64), fill=ink, width=4)

        elif name == "OxygenFlow":
            draw.ellipse((c - 86, c - 86, c + 86, c + 86), fill=(26, 30, 34), outline=(88, 136, 172), width=6)
            draw.rectangle((c - 44, c - 14, c + 44, c + 14), fill=(224, 220, 192))
            draw.text((c, 118), "ATEMWÄCHTER", font=fonts[24], fill=ink, anchor="mm")
            draw.text((c, 392), "DURCHFLUSS", font=fonts[20], fill=muted, anchor="mm")

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    # Render placards in true aspect ratio so UV mapping yields razor-sharp un-squashed text
    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in ME262_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        if style == "counter":
            strip = Image.new("RGB", (w_px, h_px), (20, 22, 24))
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((12, 12, w_px - 12, h_px - 12), radius=14,
                                fill=(18, 20, 22), outline=(120, 124, 128), width=5)
            d.text((w_px * 0.5, h_px * 0.40), l1, font=_load_pil_font(int(h_px * 0.42)),
                   fill=(238, 236, 220), anchor="mm")
            d.text((w_px * 0.5, h_px * 0.80), l2, font=_load_pil_font(int(h_px * 0.17)),
                   fill=(166, 168, 162), anchor="mm")
        else:
            bg_map = {
                "dark": (30, 33, 36),
                "red": (118, 26, 22),
                "yellow": (136, 102, 24),
                "blue": (32, 66, 94),
            }
            fg_map = {
                "dark": ((230, 226, 206), (176, 178, 170), (144, 148, 152)),
                "red": ((244, 238, 226), (224, 204, 194), (218, 198, 188)),
                "yellow": ((24, 24, 22), (44, 40, 28), (64, 56, 36)),
                "blue": ((236, 240, 244), (192, 212, 228), (168, 194, 214)),
            }
            bg = bg_map[style]
            fg1, fg2, brd = fg_map[style]
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
            for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
                d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(18, 20, 22), width=2)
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
    """Synthesize seamless 512x512 procedural RLM 66, alloy, steel & rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1945)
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

    # 1. RLM 66 Matte Crinkle-Enamel Panel (#2f3438)
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(47 + crinkle_h * 22, 24, 72)
    crinkle_albedo[..., 1] = np.clip(52 + crinkle_h * 22, 28, 76)
    crinkle_albedo[..., 2] = np.clip(56 + crinkle_h * 24, 32, 82)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(174 + crinkle_h * 32, 130, 225)
    crinkle_orm[..., 2] = 18

    # 2. RLM 66 Sprayed/Brushed Alloy Tub & Cheek Liners
    metal_h = 0.25 * _tile_noise(128) + 0.45 * _tile_noise(32) + 0.30 * _tile_noise(12)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(50 + metal_h * 18, 30, 74)
    metal_albedo[..., 1] = np.clip(55 + metal_h * 18, 34, 78)
    metal_albedo[..., 2] = np.clip(60 + metal_h * 20, 38, 84)
    metal_nrm = _height_to_normal(metal_h, 1.35)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(144 + metal_h * 28, 108, 195)
    metal_orm[..., 2] = 40

    # 3. RLM 66 Satin Structural Longerons / Ribs / Canopy Frame (#373d42)
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(57 + frame_h * 20, 36, 84)
    frame_albedo[..., 1] = np.clip(62 + frame_h * 20, 40, 88)
    frame_albedo[..., 2] = np.clip(68 + frame_h * 22, 44, 94)
    frame_nrm = _height_to_normal(frame_h, 1.15)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(114 + frame_h * 26, 82, 164)
    frame_orm[..., 2] = 70

    # 4. Cast / Knurled Brushed Steel Hardware
    yy, xx = np.mgrid[0:n, 0:n]
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    steel_h = 0.55 * streak + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    steel_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    steel_albedo[..., 0] = np.clip(122 + steel_h * 34, 72, 168)
    steel_albedo[..., 1] = np.clip(126 + steel_h * 34, 76, 172)
    steel_albedo[..., 2] = np.clip(124 + steel_h * 34, 74, 170)
    steel_nrm = _height_to_normal(steel_h, 1.8)
    steel_orm = np.zeros((n, n, 3), dtype=np.uint8)
    steel_orm[..., 0] = 255
    steel_orm[..., 1] = np.clip(92 + steel_h * 36, 56, 148)
    steel_orm[..., 2] = 210

    # 5. Ribbed / Pebbled Vulcanized Rubber (boots, gaskets, corrugated hose)
    rib = 0.35 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.45 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rub_albedo[..., 0] = np.clip(30 + rub_h * 12, 16, 48)
    rub_albedo[..., 1] = np.clip(32 + rub_h * 12, 18, 50)
    rub_albedo[..., 2] = np.clip(33 + rub_h * 12, 18, 52)
    rub_nrm = _height_to_normal(rub_h, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(212 + rub_h * 20, 180, 244)
    rub_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("steel", steel_albedo, steel_nrm, steel_orm),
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
# Exterior LOD0 BVH Extraction (Canopy, CanopyHoodGlass, Fuselage)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import me262-a1a_lod0.glb once to extract exterior fuselage & canopy BVHs."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    def make_bvh(names: tuple[str, ...]) -> BVHTree:
        verts, tris, off = [], [], 0
        for n in names:
            obj = bpy.data.objects.get(n)
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            verts.extend(mw @ v.co for v in obj.data.vertices)
            tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                        for t in obj.data.loop_triangles)
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    return {
        "windscreen_bvh": make_bvh(("Canopy",)),
        "hood_bvh": make_bvh(("CanopyHoodGlass",)),
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass")),
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of the triangular Me 262 fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.40, y, z)))
    return abs(loc.x) if loc is not None else 0.38


def fuselage_sill_point(y: float, canopy_bvh: BVHTree, fuse_bvh: BVHTree) -> tuple[float, float]:
    """Return exact exterior sill (x > 0, z) where the canopy meets the fuselage cheek at *y*."""
    # Sample canopy bottom edge around x in [0.15..0.42]
    best_x, best_z = 0.39, 0.36
    # Scan downward along fuselage cheek from z=0.52 until we hit fuselage skin
    for k in range(55):
        z = 0.56 - k * 0.005
        h, _, _, _ = fuse_bvh.ray_cast(Vector((1.0, y, z)), Vector((-1.0, 0.0, 0.0)), 1.2)
        if h is not None and abs(h.x) > 0.08:
            best_x, best_z = abs(h.x), z
            break
    # Also check canopy lower bound near that point
    loc, _, _, _ = canopy_bvh.find_nearest(Vector((best_x, y, best_z + 0.02)))
    if loc is not None and abs(loc.y - y) < 0.08 and loc.z > 0.33:
        return abs(loc.x), min(best_z, loc.z)
    return best_x, best_z


def sample_canopy_ring(
    y: float,
    bvh: BVHTree,
    sill_z: float,
    sill_x: float,
    count: int = 49,
    inset: float = 0.004,
) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port canopy cross-section on *bvh* at station *y*."""
    origin = Vector((0.0, y, sill_z))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0:
            ring.append(Vector((max(0.04, sill_x - inset), y, sill_z)))
            continue
        if i == count - 1:
            ring.append(Vector((-max(0.04, sill_x - inset), y, sill_z)))
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = bvh.ray_cast(origin, direction, 1.0)
        if hit is not None:
            p = Vector((hit.x, y, hit.z))
        else:
            p = snap_to_bvh(origin + direction * 0.38, bvh)
            p = Vector((p.x, y, p.z))
        # Inset radially toward origin so interior glass never pokes through exterior skin
        radial = p - origin
        if radial.length > inset * 2.0:
            p = origin + radial * ((radial.length - inset) / radial.length)
        ring.append(p)

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = ring[i], ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        sym[i] = (x, y, z)
        sym[count - 1 - i] = (-x, y, z)
    sym[half] = (0.0, y, ring[half].z)
    return sym


# ---------------------------------------------------------------------------
# Showcase Me 262 Cockpit Builder Context
# ---------------------------------------------------------------------------


class Me262ShowcaseCockpit:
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
        steel_alb, steel_nrm, steel_orm = surface_maps["steel"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names avoid legacy SetFinishes keys so Godot preserves our
        # procedural RLM 66 / steel / rubber PBR textures while matching
        # cockpit_geometry.toml globs (*Crackle*, *Blind*, *Frame*).
        panel_mat = image_material("Me262PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("Me262BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        tub_mat = image_material("Me262Rlm66Tub", metal_alb, metal_nrm, uv_scale=2.2, orm_path=metal_orm)
        frame_mat = image_material("Me262Rlm66Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        steel_mat = image_material("Me262Steel", steel_alb, steel_nrm, uv_scale=4.0, orm_path=steel_orm)
        rubber_mat = image_material("Me262Rubber", rub_alb, rub_nrm, uv_scale=6.0, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "flange": material("Me262Rlm66FrameFlange", (.026, .030, .034), .42, .28),
            "black": material("Me262Bakelite", (.020, .018, .017), .36, .02),
            "steel": steel_mat,
            "alloy": material("Me262Alloy", (.42, .44, .42), .30, .86),
            "zinc": material("Me262Fasteners", (.26, .27, .24), .42, .68),
            "brass": material("Me262Brass", (.38, .24, .075), .36, .82),
            "copper": material("Me262Copper", (.44, .19, .09), .38, .80),
            "oxide": material("Me262BrownPrimer", (.155, .065, .042), .54, .22),
            "red": material("Me262Red", (.42, .034, .020), .40, .05),
            "amber": material("Me262Amber", (.62, .32, .025), .42, .04),
            "yellow": material("Me262Yellow", (.72, .44, .028), .44, .02),
            "blue": material("Me262SlateBlue", (.045, .085, .120), .46, .18),
            "leather": material("Me262Leather", (.042, .030, .022), .72, .0),
            "webbing": material("Me262Webbing", (.28, .23, .13), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("Me262Needle", (.82, .78, .58), .52, .04),
            "armour_edge": material("Me262ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("Me262ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("Me262SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Me262DialAtlas", atlas_path, roughness=.66, metallic=.04),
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
        spec = ME262_PLACARDS.get(slot_key)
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

    def screw(self, p, r: float = .0034, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0024, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0013
        self.rod("Recessed slot", center - along * r * .62, center + along * r * .62, .00042, "black", 4)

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

    def placard_console(self, key: str, x: float, y: float, z: float, len_y: float, depth_x: float, side: int):
        """Horizontal console placard oriented left-to-right for the seated pilot."""
        self.box(f"{key} backing", (x, y, z - .0022), (depth_x + .004, len_y + .004, .0035), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        if side < 0:
            # Port console: pilot faces -X -> left is -Y, right is +Y, bottom is +X (inboard), top is -X (outboard)
            pts = [(x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z), (x - hx, y - hy, z)]
        else:
            # Starboard console: pilot faces +X -> left is +Y, right is -Y, bottom is -X (inboard), top is +X (outboard)
            pts = [(x - hx, y + hy, z), (x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z)]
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
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for i, (x, _, z) in enumerate(verts):
            u, v = .5 + .5 * x / r, .5 + .5 * z / r
            uv[i].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0016):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r),
                   (0, .93 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def knob_sculpted(self, name: str, cx: float, cy: float, cz: float, rx: float, ry: float, rz: float, mat_key: str):
        n_u, n_v = 20, 10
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

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action: str | None = None,
                   tile: str | None = None, flange_mat: str = "frame"):
        tier2_instrument(self, name, x, y, z, r, action, tile, flange_mat, .95,
                         TIER2_BEZEL_CODE.get(name), flange_frac=2.10)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Me262DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "Me262DialAtlas") -> None:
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
                ao = 1.0 if is_dial else max(0.45, min(1.0, uv2_data[li].uv[0] * 1.06))
                base = li * 4
                rgba[base] = ao
                rgba[base + 1] = ao
                rgba[base + 2] = ao
                rgba[base + 3] = 1.0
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
        print(f"Me 262 cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Triangular Fuselage Tub, Cowl Deck, Aft Bulkhead, Seat, Stick & Pedals
# ---------------------------------------------------------------------------


def _sill_z_at(y: float) -> float:
    """Smooth exterior sill Z along the Me 262 cockpit bay Y in [-1.204, +0.544]."""
    if y <= -0.98:
        t = (y - (-1.204)) / (-0.98 - (-1.204))
        return 0.362 * (1.0 - t) + 0.346 * t
    if y <= 0.18:
        t = (y - (-0.98)) / (0.18 - (-0.98))
        return 0.346 * (1.0 - t) + 0.360 * t
    if y <= 0.45:
        t = (y - 0.18) / (0.45 - 0.18)
        # Concave rise matching FuselageCenter sill curve so tub stays strictly inside hull
        return 0.360 + (0.432 - 0.360) * (t ** 1.45)
    t = min(1.0, (y - 0.45) / (0.544 - 0.45))
    return 0.432 * (1.0 - t) + 0.470 * t


def _clamp_inside_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.008) -> tuple[float, float, float]:
    """Ensure point (x, y, z) lies strictly at least *margin* inside exterior hull_bvh."""
    sx = 1.0 if x >= 0 else -1.0
    hx, _, _, _ = hull_bvh.ray_cast(Vector((sx * 1.5, y, z)), Vector((-sx, 0.0, 0.0)), 1.6)
    if hx is not None and abs(x) > abs(hx.x) - margin:
        x = sx * max(0.0, abs(hx.x) - margin)
    ht, _, _, _ = hull_bvh.ray_cast(Vector((x, y, 1.8)), Vector((0.0, 0.0, -1.0)), 2.0)
    if ht is not None and z > ht.z - margin:
        z = ht.z - margin
    return (x, y, z)


def build_tub(c: Me262ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    # Span y in [-1.202, +0.542] to overlap FuselageRear (-1.200) and FuselageFront (+0.540)
    # seamlessly with zero gaps and zero exterior skin penetration (inset 9-11 mm).
    ys = [-1.202 + i * (0.542 - (-1.202)) / 40 for i in range(41)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        zs_top = _sill_z_at(y)
        z_levels = [-0.56, -0.42, -0.26, -0.10, 0.04, 0.16, 0.26, min(0.33, zs_top - 0.015), zs_top]
        inset = 0.011 if (y < -1.14 or y > 0.46) else 0.0095
        pts = [(0.0, y, -0.58)]
        for z in z_levels:
            ox = fuselage_outer_x(y, z, fuse_bvh)
            x = max(0.04, ox - inset)
            pts.append(_clamp_inside_hull(x, y, z, hull_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)

    # Continuous triangular outer/inner fuselage tub shell (RLM 66 painted alloy)
    c.skin("Continuous triangular cabin shell", rings, "paint", thickness=0.005, smooth=True)

    # Forward firewall sealing FuselageFront cut at y=+0.530 & aft bulkhead sealing FuselageRear at y=-1.196
    fwd_ring = rings[-1]
    c.plate("Forward nose-bay bulkhead", [(p[0] * 0.96, p[2] - 0.005) for p in fwd_ring], 0.524, .012, "frame", .002)
    aft_ring = rings[0]
    c.plate("Aft fuselage closure bulkhead", [(p[0] * 0.97, p[2] - 0.004) for p in aft_ring], -1.198, .012, "frame", .002)

    # Forward nose-deck & cowl fairing sealing from main panel coaming (y=+0.04) to FuselageFront (+0.540)
    cowl_ys = [0.04, 0.14, 0.24, 0.34, 0.42, 0.46, 0.50, 0.538]
    cowl_rings = []
    n_cx = 21
    for cy in cowl_ys:
        sz = _sill_z_at(cy)
        sx = max(0.12, fuselage_outer_x(cy, sz, fuse_bvh) - 0.014)
        if cy <= 0.43:
            t = (cy - 0.04) / 0.39
            zc = 0.585 * (1.0 - t) + 0.590 * t
        else:
            t = (cy - 0.43) / 0.108
            zc = 0.590 * (1.0 - t) + 0.506 * t
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * sx
            z_prof = sz + (zc - sz) * max(0.0, 1.0 - u * u) ** 0.75
            row.append(_clamp_inside_hull(x, cy, z_prof, hull_bvh, margin=0.010))
        cowl_rings.append(row)
    c.skin("Forward cowl deck closure", cowl_rings, "paint", thickness=0.005, smooth=True)

    # Aft deck shelf behind seat bulkhead bridging y=-0.88 back to FuselageRear (-1.202)
    aft_deck_rings = []
    for ay in (-1.200, -1.10, -0.98, -0.88):
        sz = _sill_z_at(ay)
        sx = max(0.28, fuselage_outer_x(ay, sz, fuse_bvh) - 0.012)
        aft_deck_rings.append([
            (-sx, ay, sz - 0.008),
            (-sx * 0.55, ay, sz + 0.012),
            (0.0, ay, sz + 0.020),
            (sx * 0.55, ay, sz + 0.012),
            (sx, ay, sz - 0.008),
        ])
    c.skin("Aft equipment deck", aft_deck_rings, "paint", thickness=0.006, smooth=False)
    # Aft FuG / DF radio receiver rack visible through rear teardrop canopy
    c.box("Aft radio receiver rack", (0.0, -1.05, 0.425), (.34, .22, .11), "frame", .008)
    c.box("Aft radio junction cover", (0.0, -1.05, 0.486), (.26, .16, .014), "black", .003)
    for rx in (-.10, 0.0, .10):
        c.disk("Aft radio connector", (rx, -.94, .44), .010, .014, "brass", 14, (0, 1, 0))

    # Cockpit floor pan at Z = -0.18 (above main wheel bay & wing box) + central torque tunnel + heelboards
    floor_rings = []
    for y in ys[4:-2]:
        w = max(0.24, fuselage_outer_x(y, -0.18, fuse_bvh) - 0.020)
        floor_rings.append([(-w, y, -0.182), (0.0, y, -0.186), (w, y, -0.182)])
    c.skin("Cockpit stiffened floor pan", floor_rings, "paint", thickness=0.008, smooth=False)

    # Central control torque-tube tunnel
    c.box("Control torque tunnel", (0.0, -0.05, -0.155), (.115, .86, .054), "frame", .008)
    for side in (-1, 1):
        # Fluted anti-slip footboards / heelboards
        c.box("Heelboard plate", (side * .152, .05, -0.172), (.138, .58, .010), "frame", .002)
        for i in range(11):
            c.box("Heelboard tread rib", (side * .152, -.20 + i * .048, -0.165),
                  (.122, .012, .004), "steel", .001)

    # Internal pressed triangular fuselage formers (Spanten), longitudinal stringers & rivets
    for side in (-1, 1):
        for yf in (-1.05, -0.84, -0.62, -0.40, -0.18, 0.06, 0.24):
            sz = _sill_z_at(yf)
            rib_pts = []
            for z in (-0.16, -0.04, 0.08, 0.20, 0.30, sz - 0.014):
                ox = fuselage_outer_x(yf, min(z, 0.40), fuse_bvh)
                rib_pts.append(_clamp_inside_hull(side * max(0.10, ox - 0.018), yf, z, hull_bvh, margin=0.015))
            c.tube("Pressed triangular former", rib_pts, .0072, "frame", 3)
            for px, _, pz in rib_pts[1::2]:
                c.rivet("Former flange rivet", (px - side * .006, yf, pz), (-side, 0, .25), .0024, "zinc")

        # Longitudinal triangular longerons / cheek stringers
        for z_str in (0.310, 0.210, 0.085, -0.055):
            str_pts = []
            for y in ys[2:-2:2]:
                if z_str > _sill_z_at(y) - 0.028:
                    continue
                ox = fuselage_outer_x(y, z_str, fuse_bvh)
                str_pts.append(_clamp_inside_hull(side * max(0.10, ox - 0.020), y, z_str, hull_bvh, margin=0.016))
            if len(str_pts) >= 2:
                c.tube("Triangular wall longeron", str_pts, .0055, "frame", 3)
                for px, py, pz in str_pts[::2]:
                    c.rivet("Longeron dome rivet", (px - side * .005, py, pz + .004), (-side, 0, .25), .0022, "zinc")

        # Inner cockpit sill coaming ledge capping the sloped wall up to the canopy sill
        sill_in = []
        sill_out = []
        for y in ys[2:-4:2]:
            sz = _sill_z_at(y)
            ox = fuselage_outer_x(y, min(sz, 0.42), fuse_bvh)
            sill_in.append(_clamp_inside_hull(side * (ox - 0.040), y, sz - 0.014, hull_bvh, margin=0.012))
            sill_out.append(_clamp_inside_hull(side * (ox - 0.012), y, sz - 0.006, hull_bvh, margin=0.010))
        c.skin("Cockpit sill inner ledge",
               [sill_in, sill_out] if side > 0 else [sill_out, sill_in],
               "frame", thickness=0.005, smooth=False)

        # Lower cheek hydraulic, electrical & pneumatic conduits + clamp saddles
        for j, mkey in enumerate(("rubber", "rubber", "blue" if side > 0 else "copper")):
            pts = []
            z_c = 0.015 + j * 0.020
            for yy in (-0.86, -0.60, -0.34, -0.08, 0.16, 0.36):
                ox = fuselage_outer_x(yy, z_c + 0.015, fuse_bvh)
                pts.append((side * (ox - 0.032), yy, z_c))
            c.tube("Cockpit supply conduit", pts, .0048, mkey, 2)
        for yy in (-0.72, -0.44, -0.16, 0.12):
            ox_top = fuselage_outer_x(yy, 0.072, fuse_bvh)
            c.box("Conduit saddle clamp", (side * (ox_top - 0.024), yy, 0.035), (.018, .018, .064), "steel", .002)

        # Authentic Me cast alloy rudder pedals + hydraulic brake cylinders + stirrups + straps
        px = side * .148
        c.rod("Rudder pedal torque arm", (px, .22, -0.15), (px, .32, .055), .012, "steel", 14)
        c.rod("Toe brake master cylinder", (px + side * .022, .35, -.08), (px + side * .022, .31, .02),
              .014, "brass", 14)
        c.plate("Me cast rudder pedal", [
            (px - .046, -.035), (px + .046, -.035), (px + .050, -.005),
            (px + .038, .105), (px - .038, .105), (px - .050, -.005),
        ], .290, .016, "alloy", .005)
        for i in range(6):
            c.box("Pedal grip rib", (px, .282, -.010 + i * .018), (.072, .010, .005), "frame", .0015)
        c.tube("Pedal toe stirrup", [
            (px - .042, .295, .072), (px - .036, .250, .062),
            (px + .036, .250, .062), (px + .042, .295, .072),
        ], .005, "steel", 3)
        c.tube("Pedal canvas toe strap", [
            (px - .044, .286, .048), (px - .022, .262, .056),
            (px + .022, .262, .056), (px + .044, .286, .048),
        ], .006, "webbing", 3)

    # Semi-reclined Me 262 pressed bucket seat + contoured 15 mm back & head armour + harness
    for side in (-1, 1):
        c.box("Seat slide rail", (side * .148, -.58, -.145), (.034, .48, .056), "steel", .006)
        c.box("Seat carriage", (side * .148, -.65, -.088), (.044, .22, .076), "frame", .007)
    c.box("Pressed seat pan", (0.0, -.645, -.042), (.410, .330, .072), "frame", .020)
    c.box("Seat cushion pad", (0.0, -.635, .006), (.345, .275, .044), "leather", .018, smooth=True)
    for side in (-1, 1):
        c.box("Seat side lip", (side * .182, -.645, .022), (.044, .305, .105), "frame", .014)
    c.box("Seat backrest shell", (0.0, -.780, .235), (.395, .042, .495), "paint", .016, (.18, 0, 0))
    c.box("Seat backrest pad", (0.0, -.744, .235), (.340, .046, .435), "leather", .020, (.18, 0, 0), smooth=True)
    for x_rib in (-.105, 0.0, .105):
        c.box("Seat back stiffener", (x_rib, -.804, .240), (.022, .016, .390), "frame", .004, (.18, 0, 0))

    # Contoured 15 mm steel back & head armour bulkhead (Panzerplatte) + riveted leather headrest
    c.plate("Aft head armour bulkhead", [
        (-.315, .08), (.315, .08), (.345, .355), (.235, .510),
        (.160, .688), (-.160, .688), (-.235, .510), (-.345, .355),
    ], -.878, .018, "frame", .006)
    c.plate("Upper head armour shield", [
        (-.150, .495), (.150, .495), (.128, .705), (-.128, .705),
    ], -.852, .020, "frame", .006)
    for bx, bz in ((-.118, .520), (.118, .520), (-.102, .682), (.102, .682)):
        c.disk("Armour plate bolt", (bx, -.856, bz), .0055, .006, "alloy", 6, (0, 1, 0))
    c.box("Leather headrest pad", (0.0, -.822, .638), (.162, .052, .096), "leather", .022, smooth=True)

    # 4-point Luftwaffe woven harness straps + steel adjusters + quick-release lap buckle
    for side in (-1, 1):
        belt = [
            (side * (.110 + .026 * math.sin(math.pi * i / 20)),
             -.825 + .295 * i / 20,
             .505 - .430 * i / 20 - .038 * math.sin(math.pi * i / 20))
            for i in range(21)
        ]
        c.skin("Harness shoulder webbing",
               [[(x - .021, y, z), (x, y + .004, z + .005), (x + .021, y, z)] for x, y, z in belt],
               "webbing", .003)
        bx, by, bz = belt[-6]
        c.box("Harness slide buckle", (bx, by + .012, bz), (.050, .020, .009), "steel", .002)
        c.box("Harness shoulder anchor", (side * .110, -.855, .512), (.052, .036, .018), "steel", .003)
    c.skin("Harness lap webbing", [
        [(x, y - .020, z), (x, y + .020, z)]
        for x, y, z in ((-.185, -.58, .020), (-.135, -.56, .048), (0.0, -.54, .052),
                        (.135, -.56, .048), (.185, -.58, .020))
    ], "webbing", .003)
    c.disk("Harness quick-release buckle", (0.0, -.54, .062), .026, .013, "alloy", 20, (0, 0, 1))

    # Articulated KG 13B Control Column + 17-ring sculpted pleated bellows boot + trigger & cable
    c.box("Control column gimbal", (0.0, -.185, -.132), (.132, .128, .072), "frame", .010)
    c.disk("Control boot flange ring", (0.0, -.185, -.092), .054, .014, "steel", 24, (0, 0, 1))
    n_rad, n_rings = 28, 17
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = -0.090 + 0.088 * t
        cy_r = -0.185 - 0.012 * t
        base_r = 0.050 * (1.0 - t) ** 0.72 + 0.018 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0068 * math.sin(t * math.pi * 7.0) * math.sin(t * math.pi)
        rr = max(0.017, base_r + pleat)
        boot_rings.append([(rr * math.cos(math.tau * j / n_rad), cy_r + rr * math.sin(math.tau * j / n_rad), z)
                           for j in range(n_rad)])
    c.skin("Control column bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    c.tube("KG 13B control column", [
        (0.0, -.190, -.075), (0.0, -.215, .015), (-.006, -.245, .125), (-.010, -.278, .205),
    ], .017, "paint", 4)
    c.box("KG 13B grip casting", (-.010, -.290, .260), (.052, .054, .118), "black", .018, (.18, 0, -.10))
    c.box("KG 13B palm rest", (-.018, -.304, .212), (.066, .042, .024), "black", .008)
    c.box("KG 13B switch head", (-.008, -.288, .314), (.058, .048, .030), "frame", .010)
    c.knob_sculpted("KG 13B bomb/rocket button", -.022, -.315, .306, .010, .009, .010, "red")
    c.strip("KG 13B cannon trigger", (-.010, -.254, .282), (-.010, -.248, .246), .008, .012, "alloy")
    c.rod("KG 13B trigger guard", (.018, -.308, .258), (.018, -.308, .306), .0048, "steel", 12)
    c.tube("KG 13B trigger cable", [
        (-.015, -.270, .205), (-.022, -.235, .115), (-.020, -.205, .025), (-.012, -.188, -.068),
    ], .0036, "rubber", 3)


# ---------------------------------------------------------------------------
# Canopy, Thick Armoured Triangular Windscreen & Hinged Framing (Exact BVH)
# ---------------------------------------------------------------------------


def build_canopy(c: Me262ShowcaseCockpit, ext: dict) -> None:
    canopy_bvh = ext["canopy_bvh"]
    wind_bvh = ext["windscreen_bvh"]
    hood_bvh = ext["hood_bvh"]
    fuse_bvh = ext["fuselage_bvh"]

    # Exact exterior split stations in me262-a1a_lod0.glb:
    # Front windscreen foot: y=+0.430, Windscreen bow: y=-0.064,
    # Hood rear bow: y=-0.980, Rear teardrop tail: y=-1.960
    y_foot = 0.430
    y_wind = -0.064
    y_rear = -0.980
    y_tail = -1.940

    def ring_at(y: float, bvh: BVHTree, count: int = 49, inset: float = 0.0045):
        sx, sz = fuselage_sill_point(y, canopy_bvh, fuse_bvh)
        return sample_canopy_ring(y, bvh, sz, sx, count=count, inset=inset)

    foot_bow = ring_at(y_foot, wind_bvh, count=49)
    wind_bow = ring_at(y_wind, canopy_bvh, count=49)
    rear_bow = ring_at(y_rear, canopy_bvh, count=49)
    tail_bow = ring_at(y_tail, wind_bvh, count=49)

    # 1. Opening canopy hood glazing (y in [-0.980, -0.064]) + fixed rear teardrop glazing (y in [-1.94, -0.98])
    hood_ys = [y_rear + i * (y_wind - y_rear) / 8.0 for i in range(9)]
    hood_rings = [ring_at(yy, hood_bvh, count=49) for yy in hood_ys]
    rear_ys = [y_tail + i * (y_rear - y_tail) / 6.0 for i in range(7)]
    rear_rings = [ring_at(yy, wind_bvh, count=49) for yy in rear_ys]

    glazing = [
        c.skin("Me262 hood glazing", hood_rings, "glass", smooth=True),
        c.skin("Me262 rear teardrop glazing", rear_rings, "glass", smooth=True),
    ]

    # 2. Exact triangular armoured front windscreen corners snapped to exterior Canopy BVH
    # Flat central bulletproof pane tapers from (X=+-0.145, Y=+0.425, Z=+0.550) up to (X=+-0.105, Y=-0.064, Z=+0.775)
    c_bl = snap_to_bvh((-0.146, 0.426, 0.550), wind_bvh)
    c_br = Vector((abs(c_bl.x), c_bl.y, c_bl.z))
    c_bl = Vector((-abs(c_bl.x), c_bl.y, c_bl.z))
    c_tl = snap_to_bvh((-0.102, y_wind, 0.782), canopy_bvh)
    c_tr = Vector((abs(c_tl.x), c_tl.y, c_tl.z))
    c_tl = Vector((-abs(c_tl.x), c_tl.y, c_tl.z))
    outer_ws = [c_bl, c_br, c_tr, c_tl]

    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n

    # Inset inner bulletproof glass face cleanly by 22 mm along inward pane normal so the
    # thick laminated green glass edge reads crisply while keeping the upper rebate tucked
    # high under the windscreen bow (completely clear of pilot sightline through Revi 16B!).
    ws_mid = (c_bl + c_br + c_tr + c_tl) * 0.25
    outer_trim = [p + (ws_mid - p).normalized() * 0.006 + pane_n * 0.005 for p in outer_ws]
    inner_ws = [p + pane_n * 0.022 + (ws_mid - p).normalized() * 0.003 for p in outer_trim]
    c.pane("ArmourPane", [tuple(p) for p in inner_ws])

    # Thick laminated green-tinted armoured glass edges (ArmourEdge)
    armour_edge_obj = c.mesh(
        "ArmourEdge",
        [tuple(p) for p in outer_trim] + [tuple(p) for p in inner_ws],
        [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        "armour_edge",
        smooth=False,
    )
    c.live.append(armour_edge_obj)

    # Sleek swept U-channel Armour rebate + hex bolts hugging the inner bulletproof glass edge
    rebate_prof = [
        (-0.0075, 0.0000), (0.0075, 0.0000),
        (0.0085, 0.0030), (0.0078, 0.0105),
        (0.0052, 0.0130), (-0.0052, 0.0130),
        (-0.0078, 0.0105), (-0.0085, 0.0030),
    ]
    for i in range(4):
        a, b = inner_ws[i], inner_ws[(i + 1) % 4]
        pts_e = [a.lerp(b, k / 5.0) for k in range(6)]
        c.swept_section("Armour rebate", pts_e, rebate_prof, lambda _p: pane_n, "frame",
                        split_deg=24.0, flange_mat="flange", flange_edges=(4, 5, 6))
        for t in (.18, .50, .82):
            bp = a.lerp(b, t) + pane_n * 0.0130
            c.disk("Armour rebate bolt", bp, .0028, .0035, "alloy", 6, tuple(pane_n))

    # Twin sloped windscreen side quarter-lights (bridging outer windscreen posts down to sills)
    wind_ys = [y_wind + i * (y_foot - y_wind) / 6.0 for i in range(7)]
    for side in (-1, 1):
        # Build clean multi-station quarter pane strictly along exterior Canopy BVH
        q_rings = []
        for k, wy in enumerate(wind_ys):
            frac = k / (len(wind_ys) - 1)
            post_p = (c_tr if side > 0 else c_tl).lerp(c_br if side > 0 else c_bl, frac)
            sx, sz = fuselage_sill_point(wy, canopy_bvh, fuse_bvh)
            sill_p = Vector((side * (sx - 0.005), wy, sz))
            row = []
            for m in range(7):
                u = m / 6.0
                guess = sill_p.lerp(post_p, u)
                snapped = snap_to_bvh(guess, wind_bvh)
                # Inset 4.5 mm radially toward (0, wy, sz)
                ctr = Vector((0.0, wy, sz))
                rad = snapped - ctr
                if rad.length > 0.01:
                    snapped = ctr + rad * ((rad.length - 0.0045) / rad.length)
                row.append(tuple(snapped))
            q_rings.append(row if side > 0 else list(reversed(row)))
        glazing.append(c.skin("Windscreen quarter glazing", q_rings, "glass", smooth=True))

        # Swept flat-section windscreen side posts (Inner WindscreenPostL/R) snapped strictly inside wind_bvh
        post_in = Vector((-side * 0.72, -0.55, -0.42)).normalized()
        post_pts = []
        for k in range(7):
            g = (c_tr if side > 0 else c_tl).lerp(c_br if side > 0 else c_bl, k / 6.0)
            sn = snap_to_bvh(g, wind_bvh) + post_in * 0.008
            post_pts.append(_clamp_inside_hull(sn.x, sn.y, sn.z, ext["hull_bvh"], margin=0.008))
        post_prof = [
            (-0.0095, 0.000), (0.0095, 0.000),
            (0.0105, 0.004), (0.0090, 0.016),
            (0.0055, 0.019), (-0.0055, 0.019),
            (-0.0090, 0.016), (-0.0105, 0.004),
        ]
        c.swept_section(f"Inner WindscreenPost{'R' if side > 0 else 'L'}",
                        post_pts, post_prof,
                        lambda _p, d=post_in: d, "frame", split_deg=24.0,
                        flange_mat="flange", flange_edges=(3, 4, 5, 6))
        rivet_polyline(c, "Windscreen post rivet", post_pts, lambda _p, d=post_in: d, .019, every=1,
                       radius=.0016, skip_ends=1)

        # Copper windscreen defrost hot-air tubes along inner windscreen base
        c.tube("Windscreen defrost tube", [
            (side * .132, .385, .562),
            (side * .124, .310, .600),
            (side * .114, .180, .668),
        ], .0050, "copper", 3)
        c.disk("Defrost nozzle collar", (side * .124, .310, .600), .0072, .007, "alloy", 12, (0, 1, 1))

    # 3. Structural swept U-channel canopy bows (Inner Foot, Inner Windscreen, Inner HoodRear, Inner Tail)
    bow_prof = [
        (-0.0105, 0.0000), (0.0105, 0.0000),
        (0.0120, 0.0035), (0.0110, 0.0120),
        (0.0075, 0.0150), (0.0065, 0.0205),
        (0.0035, 0.0225), (-0.0035, 0.0225),
        (-0.0065, 0.0205), (-0.0075, 0.0150),
        (-0.0110, 0.0120), (-0.0120, 0.0035),
    ]
    light_bow_prof = [(u * 0.76, v * 0.78) for u, v in bow_prof]
    seal_prof = [(-0.0024, 0.0000), (0.0024, 0.0000), (0.0024, 0.0036), (-0.0024, 0.0036)]

    shadows = []
    for name, bow, prof, bow_y, screws in (
        ("Inner Foot", foot_bow, light_bow_prof, y_foot, (8, 24, 40)),
        ("Inner Windscreen", wind_bow, bow_prof, y_wind, (4, 10, 16, 24, 32, 38, 44)),
        ("Inner HoodRear", rear_bow, light_bow_prof, y_rear, (8, 16, 24, 32, 40)),
        ("Inner Tail", tail_bow, light_bow_prof, y_tail, (14, 24, 34)),
    ):
        ctr = Vector((0.0, bow_y, 0.36))
        c.swept_section(name, bow, prof, lambda p, cc=ctr: (cc - p).normalized(),
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8))
        shadows.append(c.tube(f"{name} shadow", bow, .006, "frame", 3))
        if name in {"Inner Windscreen", "Inner HoodRear"}:
            seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.005 for p in bow]
            c.swept_section(f"{name} seal", seal_pts, seal_prof,
                            lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
        for idx in screws:
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * .021), .0028, tuple(in_n))
        # Domed rivet rows along the inner flange between the screws (IL-2 riveted bows).
        lift = .0225 if prof is bow_prof else .0225 * .78
        rivet_polyline(c, f"{name} rivet", bow, lambda p, cc=ctr: (cc - p).normalized(), lift, every=3,
                       radius=.0017, skip_ends=3)

    # Swept canopy sill rails (Inner SillL / Inner SillR) with smooth analytic curve
    # so the extrusion stays razor-straight along both cockpit and aft teardrop canopy.
    sill_prof = [
        (-0.011, 0.000), (0.011, 0.000),
        (0.012, 0.004), (0.011, 0.016),
        (0.007, 0.019), (-0.007, 0.019),
        (-0.011, 0.016), (-0.012, 0.004),
    ]
    all_sill_ys = [y_tail + i * (y_foot - y_tail) / 28.0 for i in range(29)]
    # Smoothly sample & box-filter sill (x, z) to eliminate decimation stair-stepping on FuselageRear
    raw_sills = [fuselage_sill_point(sy, canopy_bvh, fuse_bvh) for sy in all_sill_ys]
    smooth_sills = list(raw_sills)
    for _ in range(4):
        nxt = [smooth_sills[0]]
        for k in range(1, len(smooth_sills) - 1):
            ax = 0.25 * smooth_sills[k - 1][0] + 0.50 * smooth_sills[k][0] + 0.25 * smooth_sills[k + 1][0]
            az = 0.25 * smooth_sills[k - 1][1] + 0.50 * smooth_sills[k][1] + 0.25 * smooth_sills[k + 1][1]
            nxt.append((ax, az))
        nxt.append(smooth_sills[-1])
        smooth_sills = nxt

    for side in (-1, 1):
        s_pts = []
        for sy, (sx, sz) in zip(all_sill_ys, smooth_sills):
            s_pts.append(_clamp_inside_hull(side * (sx - 0.006), sy, sz, ext["hull_bvh"], margin=0.006))
        c.swept_section(f"Inner Sill{'R' if side > 0 else 'L'}", s_pts, sill_prof,
                        lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.45)).normalized(),
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
        shadows.append(c.tube(f"Sill{'R' if side > 0 else 'L'} shadow", s_pts, .006, "frame", 2))

    # Overhead windscreen grab handle (Haltegriff) tucked cleanly on starboard side of bow (clear of reflector!)
    c.tube("Overhead grab handle", [
        (.095, -.082, .752), (.125, -.082, .732), (.154, -.082, .706), (.172, -.082, .682),
    ], .0050, "steel", 3)
    for hx, hz in ((.095, .752), (.172, .682)):
        c.disk("Grab handle flange", (hx, -.076, hz), .0075, .0055, "frame", 12, (0, 1, 0))

    # Starboard hinged canopy bearings (Me 262 hood opens sideways to starboard!) + port lock handle
    for hy in (-0.82, -0.26):
        sx, sz = fuselage_sill_point(hy, canopy_bvh, fuse_bvh)
        c.box("Starboard canopy hinge bracket", (sx - .022, hy, sz + .012), (.026, .064, .022), "frame", .004)
        c.rod("Starboard canopy hinge pin", (sx - .018, hy - .038, sz + .018),
              (sx - .018, hy + .038, sz + .018), .006, "steel", 14)

    lsx, lsz = fuselage_sill_point(-0.44, canopy_bvh, fuse_bvh)
    lx = -(lsx - 0.022)
    c.box("Canopy latch escutcheon", (lx, -.44, lsz + .010), (.022, .112, .024), "frame", .004)
    c.tube("Canopy lock handle", [
        (lx + .004, -.485, lsz + .014), (lx + .026, -.462, lsz + .018),
        (lx + .026, -.402, lsz + .018), (lx + .004, -.385, lsz + .014),
    ], .0068, "black", 3)
    c.knob_sculpted("Canopy lock red tip", lx + .026, -.398, lsz + .018, .009, .009, .009, "red")

    c.live.append(join_cockpit_meshes("HoodPane", glazing, c.group))
    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Stepped RLM 66 Main Panel, Blind-Flying Sub-Panel & Revi 16B Gunsight
# ---------------------------------------------------------------------------


def build_panel(c: Me262ShowcaseCockpit, ext: dict) -> None:
    panel_y = 0.045
    blind_y = 0.026

    # Main instrument panel contour cleanly fitted inside triangular Me 262 fuselage cheeks
    # Width at z=0.16 is +-0.42 (hull ~0.52), at z=0.36 is +-0.35 (hull ~0.39), top brow at z=0.585
    panel_outline = [
        (-.360, .175), (.360, .175), (.346, .345), (.315, .445),
        (.255, .528), (.168, .572), (.072, .585), (-.072, .585),
        (-.168, .572), (-.255, .528), (-.315, .445), (-.346, .345),
    ]
    c.plate("Plywood main panel 262.904-001", panel_outline, panel_y, .022, "panel", .003)

    # Rolled leather/rubber glare brow along top of panel + anti-glare coaming lip
    brow = panel_outline[3:10]
    # Stitched, welted leather coaming roll (IL-2 Pillar 1) instead of a plain 10 mm tube.
    padded_roll(c, "Rolled coaming brow", [(x * .985, panel_y - .010, z - .004) for x, z in brow],
                .0105, .0085, lambda p: (0.0, -.35, 1.0))
    # Recessed panel attachment angles & bolts
    for sx in (-.325, .325):
        for sz in (.210, .355):
            c.box("Panel mount bracket", (sx, panel_y + .018, sz), (.036, .028, .026), "frame", .003)
            c.screw((sx, panel_y - .002, sz), .0038)

    # Shock-mounted Blind-Flying sub-panel (Geräteträger Fl 22000) — left/center six-pack
    blind_outline = [
        (-.276, .348), (.038, .348), (.046, .375), (.046, .545),
        (.018, .565), (-.222, .560), (-.264, .525), (-.282, .465),
    ]
    c.plate("Blind-flight shadow gasket", [(x * .99, z) for x, z in blind_outline], blind_y + .012, .010, "rubber", .002)
    c.plate("Blind-flight board Fl 22000", blind_outline, blind_y, .016, "blind", .0025)
    for sx, sz in ((-.260, .362), (-.254, .512), (.032, .546), (.028, .362)):
        c.disk("Blind-panel rubber shock mount", (sx, blind_y - .005, sz), .0095, .010, "rubber", 14)
        c.screw((sx, blind_y - .011, sz), .0038)

    # Left / Center Flight Instruments (on Blind-Flying sub-panel)
    flight_instruments = (
        ("Airspeed", -.212, .498, .038, "needle", "black"),
        ("Horizon", -.112, .500, .044, "horizon", "frame"),
        ("Climb", -.012, .496, .036, "needle", "frame"),
        ("Altitude", -.212, .402, .038, None, "black"),
        ("Direction", -.112, .402, .040, "card", "frame"),
        ("Homing", -.012, .402, .032, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in flight_instruments:
        c.instrument(name, ix, blind_y - .003, iz, ir, action, flange_mat=fmat)

    # Altimeter dual needles (main 100 m + inner km inset)
    c.face("Altitude km inset", (-.212, blind_y - .009, .389), .0125, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.212, blind_y - .0125, .389), .0115, .0008)
    c.needle("NeedleAltitude", (-.212, blind_y - .0145, .402), .034, .0016)
    c.disk("Altimeter pivot pin", (-.212, blind_y - .016, .402), .0036, .002, "black", 14)

    # Live SlipBall tucked cleanly at lower arc of Artificial Horizon
    c.live.append(c.disk("SlipBall", (-.112, blind_y - .017, .467), .0038, .005, "ink", 18))

    # Starboard Twin Jumo 004B Engine & Fuel Instrument Bank (on main panel)
    engine_instruments = (
        ("RpmLeft", .112, .506, .038, "needle", "RpmLeft", "black"),
        ("RpmRight", .212, .506, .038, "needle", "RpmRight", "black"),
        ("GasTempLeft", .112, .418, .032, "needle", "GasTempLeft", "frame"),
        ("GasTempRight", .212, .418, .032, "needle", "GasTempRight", "frame"),
        ("FuelPressureL", .112, .340, .026, None, "FuelPressure", "frame"),
        ("FuelPressureR", .212, .340, .026, None, "FuelPressure", "frame"),
        ("OilPressure", .282, .342, .022, None, "OilPressure", "frame"),
        ("NozzlePos", .282, .418, .022, None, "NozzlePos", "frame"),
        ("FuelFront", .112, .262, .027, "needle", "FuelFront", "frame"),
        ("FuelRear", .212, .262, .027, "needle", "FuelRear", "frame"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in engine_instruments:
        c.instrument(name, ix, panel_y - .003, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # Lower Port Panel: Bo-Uk 1 Clock + Undercarriage Indicator Box (GearUp, GearDownLeft, GearDownRight)
    c.instrument("Clock", -.242, panel_y - .003, .295, .027, None, flange_mat="frame")

    c.box("Undercarriage indicator housing", (-.222, panel_y - .012, .222), (.102, .026, .048), "frame", .003)
    c.placard_front("Gear", -.222, panel_y - .027, .235, .082, .020)
    for gx, gname, gmat in (
        (-.248, "GearDownLeft", "blue"),
        (-.222, "GearUp", "red"),
        (-.196, "GearDownRight", "blue"),
    ):
        c.disk("Gear lamp bezel", (gx, panel_y - .026, .210), .0095, .005, "steel", 18)
        c.live.append(c.disk(gname, (gx, panel_y - .029, .210), .0068, .006, gmat, 18))

    # Lower Center-Left: SZKK 4 (4x 30 mm MK 108) Ammo Counter & Charging Unit
    c.box("SZKK 4 weapon counter housing", (-.092, panel_y - .016, .275), (.112, .036, .096), "frame", .005)
    c.placard_front("Charging", -.092, panel_y - .036, .306, .094, .024)
    for idx, (cx, ckey) in enumerate(((-.118, "Counter100"), (-.066, "Counter80"))):
        c.box("MK108 counter bezel", (cx, panel_y - .035, .278), (.040, .008, .022), "black", .002)
        c.badge(f"MK108 counter drum {idx}", [
            (cx - .016, panel_y - .040, .270), (cx + .016, panel_y - .040, .270),
            (cx + .016, panel_y - .040, .286), (cx - .016, panel_y - .040, .286),
        ], key=ckey)
        c.covers.append(c.mesh("MK108 counter glass", [
            (cx - .017, panel_y - .0415, .269), (cx + .017, panel_y - .0415, .269),
            (cx + .017, panel_y - .0415, .287), (cx - .017, panel_y - .0415, .287),
        ], [(0, 1, 2, 3)], "glass"))
        c.disk("MK108 charging knob", (cx, panel_y - .040, .248), .0095, .016, "red", 16)

    # Lower Center: R4M Orkan Air-to-Air Rocket Sequencer & Master Switch Box
    c.box("R4M sequencer housing", (.012, panel_y - .016, .225), (.084, .032, .076), "black", .006)
    c.placard_front("Rocket", .012, panel_y - .034, .246, .068, .022)
    for rx in (-.010, .034):
        c.disk("R4M switch nut", (rx, panel_y - .033, .212), .0065, .005, "steel", 14)
        c.rod("R4M toggle lever", (rx, panel_y - .035, .212), (rx, panel_y - .048, .219), .0024, "alloy", 10)
        c.tube("R4M switch guard", [
            (rx - .007, panel_y - .032, .202), (rx - .007, panel_y - .048, .202),
            (rx + .007, panel_y - .048, .222), (rx + .007, panel_y - .032, .222),
        ], .0014, "steel", 2)

    # Lower Starboard: Master Ignition / Starter Selector & Panel Dimmer Rheostat
    c.box("Lower electrical subpanel", (.200, panel_y - .010, .198), (.160, .020, .042), "frame", .004)
    for k in range(4):
        sx = .142 + k * .032
        c.disk("Panel toggle nut", (sx, panel_y - .022, .198), .0060, .005, "steel", 14)
        c.rod("Panel toggle lever", (sx, panel_y - .024, .198), (sx, panel_y - .036, .205 if k % 2 == 0 else .191),
              .0022, "alloy", 10)
    c.disk("Panel dimmer rheostat", (.264, panel_y - .024, .198), .010, .010, "black", 16)

    # Centered Revi 16B Reflector Gunsight on Sculpted Coaming Pedestal. The base plate stays on
    # the coaming deck; the sight head is authored for a reflector centre at z 0.747 and moved
    # as a unit so the ReflectorPane centre sits exactly on the hero eye line
    # (SpitfireCockpitMotionModel.GetHeroPilotEyeDatum via pilot_eye_blender), tucked cleanly
    # inside the armoured windscreen / canopy envelope with zero glass collision.
    dz = pilot_eye_blender(CARD_AUDIT_ID).z - .747
    c.box("Revi coaming base plate", (0.0, .045, .592), (.105, .135, .016), "frame", .004)
    for bx in (-.040, .040):
        for by in (-.008, .095):
            c.disk("Revi base bolt", (bx, by, .602), .0042, .005, "alloy", 6, (0, 0, 1))
    # Swept twin-arm cast mounting pedestal from coaming deck back to Revi optical body
    for side in (-1, 1):
        c.tube("Revi pedestal arm", [
            (side * .030, .055, .598), (side * .028, -.020, .616 + .5 * dz), (side * .024, -.105, .640 + dz),
        ], .0095, "frame", 3)
    c.box("Revi pivot cradle", (0.0, -.112, .636 + dz), (.072, .056, .018), "frame", .004)

    # Main Revi 16B Optical Body + cooling fins + placard + leather crash pad + knobs + coiled cable
    c.box("Revi 16 B optical housing", (0.0, -.115, .668 + dz), (.076, .092, .064), "black", .010,
          (math.radians(-12), 0, 0))
    for rz in (.652, .664, .676):
        c.box("Revi cooling rib", (0.0, -.115, rz + dz), (.080, .068, .0038), "frame", .001,
              (math.radians(-12), 0, 0))
    # Clear vertical separation between forehead crash pad (z=0.696) and REVI 16 B placard (z=0.664)
    # Note: housing rotated -12 deg about X tilts rear face top toward +Y, matching tilt_deg=+12.0 on placard_front.
    c.placard_front("Sight", 0.0, -.167, .664 + dz, .062, .024, tilt_deg=12.0)
    padded_roll(c, "Revi forehead crash pad",
                [(-.041, -.156, .687 + dz), (0.0, -.158, .687 + dz), (.041, -.156, .687 + dz)],
                .0095, .0090, lambda p: (0.0, -.25, 1.0), stitch_pitch=.009, per_seg=8)
    c.disk("Revi brightness rheostat", (-.042, -.115, .668 + dz), .0095, .010, "brass", 16, (1, 0, 0))
    c.disk("Revi range drum", (.042, -.115, .668 + dz), .0095, .010, "steel", 16, (1, 0, 0))
    coil_pts = [
        (.038 + .014 * math.cos(k * math.tau / 14), -.085 + k * .007,
         .648 + dz * (1.0 - k / 15) - k * .003 + .008 * math.sin(k * math.tau / 14))
        for k in range(16)
    ]
    c.tube("Revi braided power cable", coil_pts, .0026, "rubber", 3)

    # Collimator bezel & coated optic lens
    c.disk("Collimator ferrule", (0.0, -.115, .701 + dz), .028, .010, "steel", 28, (0, 0, 1))
    c.disk("Collimator lens", (0.0, -.115, .707 + dz), .023, .005, "blue", 24, (0, 0, 1))

    # Single crisp ReflectorPane centred on the eye line: 0 mm lateral, 0 mm vertical.
    reflector = [
        (-.052, -.144, .716 + dz), (.052, -.144, .716 + dz),
        (.052, -.100, .778 + dz), (-.052, -.100, .778 + dz),
    ]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0038) for p in reflector]
    c.mesh("Reflector polished edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        px = side * .054
        c.strip("Revi reflector upright", (px, -.146, .712 + dz), (px, -.098, .780 + dz), .0075, .010, "frame")
        c.disk("Revi clamp thumbscrew", (px + side * .005, -.122, .746 + dz), .0050, .006, "steel", 12, (1, 0, 0))

    # Compact hinged dark tinted sun filter folded cleanly forward-flat below windscreen bow
    # Slim (2.3 mm) frame and a 3-knuckle hinge: the filter reads as a sliver, not a slab.
    hinged_sun_filter(c, "Revi sun filter", (-.044, -.099, .778 + dz), (.044, -.099, .778 + dz),
                      (0.0, .025, -.010), .0269)


# ---------------------------------------------------------------------------
# Low-Slung Port & Starboard Side Consoles (Nested Inside Triangular Cheeks)
# ---------------------------------------------------------------------------


def build_consoles(c: Me262ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    # Both consoles sit cleanly at Z_top = 0.275 (8.5 cm BELOW canopy sill Z=0.360!)
    # and span X in [+-0.265 .. outer_cheek - 0.015], Y in [-0.76 .. +0.02].
    # Zero canopy view obstruction, zero gauge obstruction, zero exterior clipping!
    z_top = 0.275
    z_bot = 0.145
    for side in (-1, 1):
        # Tapered console deck and inboard fascia fitted to triangular cheek wall
        con_ys = [-0.76, -0.50, -0.24, 0.02]
        top_rings = []
        front_rings = []
        for cy in con_ys:
            ox_top = fuselage_outer_x(cy, z_top, fuse_bvh) - 0.014
            ox_bot = fuselage_outer_x(cy, z_bot, fuse_bvh) - 0.014
            ix = 0.268
            if side < 0:
                top_rings.append([(-ox_top, cy, z_top), (-ix, cy, z_top)])
                front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_bot, cy, z_bot)])
            else:
                top_rings.append([(ix, cy, z_top), (ox_top, cy, z_top)])
                front_rings.append([(ox_bot, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{'Port' if side < 0 else 'Starboard'} console deck", top_rings, "black", thickness=0.008, smooth=False)
        c.skin(f"{'Port' if side < 0 else 'Starboard'} console carcass", front_rings, "paint", thickness=0.007, smooth=False)
        # Forward & aft console end caps
        for cy in (-0.76, 0.02):
            ox_t = fuselage_outer_x(cy, z_top, fuse_bvh) - 0.014
            ox_b = fuselage_outer_x(cy, z_bot, fuse_bvh) - 0.014
            c.plate("Console end bulkhead", [
                (side * .268, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * .268, z_top),
            ], cy, .008, "frame", .001)
        # Console deck retaining screws
        for j in range(9):
            sy = -0.71 + j * 0.086
            c.screw((side * .280, sy, z_top + .005), .0030, (0, 0, 1))

    # =========================================================================
    # PORT CONSOLE: Twin Jumo 004B Thrust Levers, Fuel Cocks, Riedel Starters,
    # Electric Stabiliser Trim, Rudder Trim, Flaps & Undercarriage Quadrant
    # =========================================================================

    # 1. Twin Jumo 004B Thrust Lever Quadrant (y = -0.34 .. -0.15), tucked cleanly inside canopy wall
    c.box("Twin Jumo throttle quadrant", (-.314, -.248, .298), (.118, .196, .042), "frame", .008)
    for tx, sfx in ((-.340, "L"), (-.298, "R")):
        # Serrated steel throttle gate slot (y = -0.328 .. -0.168, clear of Power placard!)
        c.box(f"Throttle serrated gate {sfx}", (tx, -.248, .321), (.016, .160, .008), "steel", .002)
        for k in range(7):
            c.box("Throttle gate detent", (tx, -.314 + k * .022, .326), (.018, .004, .003), "black", .0006)
        # Swept cast steel thrust lever arm + sculpted cylindrical Bakelite grip + red interlock cap
        c.tube(f"Jumo thrust arm {sfx}", [
            (tx, -.278, .316), (tx, -.274, .348), (tx, -.248, .372),
        ], .0076, "steel", 3)
        c.rod(f"Jumo thrust grip {sfx}", (tx - .017, -.248, .372), (tx + .018, -.248, .372), .0135, "black", 24)
        c.disk(f"Thrust grip red cap {sfx}", (tx + .020, -.248, .372), .0068, .007, "red", 16, (1, 0, 0))
    # Quadrant friction lock wheel on inboard face + Power placard clearly on inboard side of deck
    c.disk("Throttle friction wheel", (-.252, -.248, .298), .016, .010, "black", 20, (1, 0, 0))
    c.placard_console("Power", -.268, -.248, .323, .088, .019, side=-1)

    # 2. High-Pressure Fuel Shutoff Cocks (Kraftstoffhahn L/R, y = -0.095)
    c.box("Fuel shutoff cock block", (-.328, -.095, .292), (.112, .076, .030), "frame", .005)
    for fx, mcol in ((-.348, "yellow"), (-.306, "red")):
        c.disk("Fuel cock boss", (fx, -.095, .310), .012, .010, "steel", 18, (0, 0, 1))
        c.rod("Fuel cock lever", (fx, -.095, .314), (fx, -.078, .338), .0045, "steel", 12)
        c.knob_sculpted("Fuel cock knob", fx, -.074, .342, .0090, .0090, .0090, mcol)
    c.placard_console("FuelCock", -.278, -.095, .310, .064, .018, side=-1)

    # 3. Twin Riedel Starter Pull T-Handles (Anlasser Riedel, y = -0.42)
    c.box("Riedel starter plate", (-.328, -.420, .286), (.116, .094, .018), "frame", .004)
    for sx in (-.352, -.308):
        c.disk("Riedel pull bushing", (sx, -.402, .298), .011, .012, "steel", 18, (0, 0, 1))
        c.rod("Riedel pull rod", (sx, -.402, .300), (sx, -.402, .332), .0045, "alloy", 14)
        c.rod("Riedel T-handle", (sx - .017, -.402, .332), (sx + .017, -.402, .332), .0066, "black", 18)
    c.placard_console("Starter", -.280, -.420, .299, .080, .022, side=-1)

    # 4. Electric Horizontal-Stabiliser Trim Switch & Flap Switch Box (y = -0.54)
    c.box("Stabiliser trim & flap box", (-.328, -.540, .292), (.118, .122, .028), "frame", .005)
    # Guarded electric stabiliser trim lever (Kopflastig / Schwanzlastig)
    c.disk("Stabiliser switch bezel", (-.336, -.514, .309), .012, .008, "steel", 16, (0, 0, 1))
    c.tube("Stabiliser trim toggle", [(-.336, -.514, .310), (-.336, -.506, .346)], .0052, "steel", 3)
    c.knob_sculpted("Stabiliser toggle knob", -.336, -.504, .352, .009, .009, .011, "black")
    c.placard_console("Trim", -.286, -.514, .310, .054, .017, side=-1)

    # Flap 3-position electric switch (EIN / START / LAND)
    c.disk("Flap switch collar", (-.336, -.572, .309), .010, .007, "steel", 16, (0, 0, 1))
    c.rod("Flap switch lever", (-.336, -.572, .312), (-.336, -.564, .342), .0042, "alloy", 12)
    c.knob_sculpted("Flap switch tip", -.336, -.562, .346, .0075, .0075, .0075, "yellow")
    c.placard_console("Flap", -.286, -.572, .310, .054, .017, side=-1)

    # 5. Rudder Trim Actuator Wheel (y = -0.66)
    c.box("Rudder trim housing", (-.338, -.665, .292), (.114, .102, .028), "frame", .006)
    c.disk("Rudder trim wheel", (-.338, -.665, .316), .028, .018, "black", 26, (0, 0, 1))
    c.disk("Rudder trim wheel cap", (-.338, -.665, .326), .010, .004, "steel", 16, (0, 0, 1))

    # 6. Front-Facing Port Trim Gauge Pod (Stabiliser & RudderTrim facing -Y for exact Godot Z-axis needle sweep!)
    # Positioned neatly at y = -0.015, z = 0.305 on the forward-port console knee (well below sill & clear of Airspeed!)
    c.box("Port trim gauge pod", (-.326, -.005, .312), (.112, .042, .062), "frame", .006)
    c.instrument("Stabiliser", -.350, -.027, .314, .021, "needle", flange_mat="frame")
    c.instrument("RudderTrim", -.300, -.027, .314, .021, "needle", flange_mat="frame")

    # =========================================================================
    # STARBOARD CONSOLE: Banked Twin-Engine Circuit Breakers (Bordnetz),
    # Oxygen Demand Regulator + Corrugated Hose, FuG 16ZY Radio, Canopy
    # Emergency Release Handle & Ram-Air Vent Lever
    # =========================================================================

    # 1. Canopy Emergency Jettison Release Handle (Notabwurf Haube) + Ram-Air Vent Lever (y = -0.04)
    c.box("Emergency release & vent mount", (.335, -.055, .290), (.116, .092, .026), "frame", .005)
    c.rod("Canopy release stem", (.312, -.055, .303), (.312, -.055, .342), .0055, "red", 12)
    c.tube("Canopy release pull loop", [
        (.296, -.055, .342), (.296, -.055, .362), (.328, -.055, .362), (.328, -.055, .342),
    ], .0052, "red", 3)
    c.placard_console("CanopyRelease", .366, -.055, .305, .078, .022, side=1)

    c.rod("Ram-air vent lever", (.315, -.018, .303), (.315, .004, .340), .0045, "steel", 12)
    c.knob_sculpted("Ram-air vent knob", .315, .006, .344, .009, .009, .009, "black")

    # 2. Banked Twin-Engine Circuit Breaker Panel (Bordnetz-Selbstschalter, y = -0.14 .. -0.44)
    c.box("Bordnetz breaker housing", (.340, -.288, .296), (.136, .295, .034), "frame", .007)
    c.box("Bordnetz Bakelite faceplate", (.344, -.288, .314), (.112, .275, .008), "black", .002)
    # Place Bordnetz stencil along inboard margin of breaker housing so sill never shadows/occludes it
    c.placard_console("Electrical", .282, -.288, .319, .220, .022, side=1)
    # 3x5 push-button circuit breaker grid + red/amber guard strips + protective U-rails
    for col_i, bx in enumerate((.314, .342, .370)):
        # Red guard strip on engine/weapon column, amber guard strip on middle column
        if col_i == 0:
            c.box("Red breaker guard strip", (bx, -.288, .319), (.022, .258, .003), "red", .0006)
        elif col_i == 1:
            c.box("Amber breaker guard strip", (bx, -.288, .319), (.022, .258, .003), "amber", .0006)
        for row_i in range(5):
            by = -.188 - row_i * .050
            c.disk("Breaker collar", (bx, by, .324), .0090, .006, "steel", 16, (0, 0, 1))
            c.disk("Breaker plunger", (bx, by, .332), .0062, .012, "black", 14, (0, 0, 1))
            cap_mat = "red" if (col_i == 0 and row_i in (0, 1)) else ("amber" if (col_i == 1 and row_i == 0) else "ink")
            c.disk("Breaker cap", (bx, by, .339), .0046, .003, cap_mat, 12, (0, 0, 1))
    # Protective steel U-guard rails across breaker rows
    for gy in (-.162, -.262, -.362, -.414):
        c.tube("Breaker steel guard rail", [
            (.302, gy, .318), (.304, gy, .344), (.380, gy, .344), (.382, gy, .318),
        ], .0022, "steel", 2)

    # 3. Oxygen Demand Regulator (Höhenatemgerät, y = -0.48 .. -0.59) + Corrugated Hose
    c.box("Oxygen regulator housing", (.344, -.530, .302), (.118, .108, .048), "blue", .008)
    # Top-facing Oxygen pressure gauge & blinker flow indicator
    for o_name, oy, orad in (("Oxygen", -.505, .022), ("OxygenFlow", -.555, .018)):
        c.disk(f"{o_name} rim", (.332, oy, .328), orad * 1.12, .008, "black", 20, (0, 0, 1))
        # Circular dial face facing +Z
        verts_d = [( .332 + orad * .94 * math.cos(math.tau * k / 24),
                     oy + orad * .94 * math.sin(math.tau * k / 24),
                     .3325) for k in range(24)]
        d_obj = c.card(f"{o_name} console dial", verts_d, [tuple(range(24))], "dial")
        uv = d_obj.data.uv_layers.new().data
        for k in range(24):
            a = math.tau * k / 24
            uv[k].uv = c.uv(o_name, .5 - .48 * math.sin(a), .5 + .48 * math.cos(a))  # top outboard
        c.atlas_objects.add(d_obj)
    # Knurled oxygen shutoff wheel
    c.disk("Oxygen shutoff handwheel", (.376, -.530, .334), .016, .010, "blue", 18, (0, 0, 1))
    c.disk("Oxygen shutoff center nut", (.376, -.530, .340), .005, .004, "brass", 12, (0, 0, 1))
    # Corrugated dark rubber oxygen breathing hose looping aft along starboard cheek toward seat
    hose_pts = [
        (.312, -.555, .310), (.295, -.585, .282), (.292, -.640, .248),
        (.295, -.710, .258), (.285, -.765, .305),
    ]
    corrugated_hose(c, "Oxygen corrugated breathing hose", hose_pts, .0105)

    # Clipped multi-strand looms along the inboard console faces (IL-2 Pillar 4).
    for side in (-1, 1):
        cable_loom(c, f"{'Port' if side < 0 else 'Starboard'} console loom",
                   [(side * .2585, -.70, .168), (side * .2585, -.45, .172), (side * .2585, -.20, .170),
                    (side * .2585, -.04, .166)], strands=4, r=.0021)

    # 4. FuG 16ZY Radio Tuning Head (y = -0.63 .. -0.75)
    c.box("FuG 16ZY radio chassis", (.340, -.685, .298), (.118, .128, .038), "black", .008)
    c.placard_console("Radio", .376, -.685, .319, .106, .024, side=1)
    for ry in (-.648, -.685, -.722):
        c.disk("FuG tuning collar", (.324, ry, .320), .014, .005, "alloy", 18, (0, 0, 1))
        c.disk("FuG tuning knob", (.324, ry, .329), .011, .014, "black", 18, (0, 0, 1))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Me262ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-1.18, -0.82, -0.45, -0.10, 0.25, 0.52):
        sz = _sill_z_at(y)
        ox = fuselage_outer_x(y, min(sz, 0.42), fuse_bvh) - 0.015
        ox_mid = fuselage_outer_x(y, 0.05, fuse_bvh) - 0.015
        rings.append([
            (ox, y, sz), (ox_mid, y, 0.05), (ox_mid * 0.65, y, -0.20),
            (-ox_mid * 0.65, y, -0.20), (-ox_mid, y, 0.05), (-ox, y, sz),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-.34, .18), (.34, .18), (.31, .43), (.22, .53),
        (.08, .58), (-.08, .58), (-.22, .53), (-.31, .43),
    ], .055, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-.30, .10), (.30, .10), (.22, .50), (.14, .69),
        (-.14, .69), (-.22, .50),
    ], -.872, .012, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="me262_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "me262_cockpit_atlas.png")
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
            for key in ("crinkle", "metal", "frame", "steel", "rubber")
        }

        c = Me262ShowcaseCockpit(atlas_path, surface_maps)
        build_tub(c, ext)
        build_canopy(c, ext)
        build_panel(c, ext)
        build_consoles(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_me262_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/me262-a1a/model/me262-a1a_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/me262-a1a/model/me262-a1a_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
