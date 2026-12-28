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
        knurled_handwheel,
        lathe,
    )
    from gunsight_geometry import corner_ear, glass_frame  # noqa: E402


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
    "GasTempLeft": "red", "GasTempRight": "red",
    "GasPressureL": "red", "GasPressureR": "red",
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
ATLAS_CELL = 292
ATLAS_COLS = 7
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
    "Staurohr": ("STAUROHR", "HEIZUNG", (), (), 1),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "RpmLeft": ("DREHZAHL L", "x1000 U/min", (3, 5, 7, 9, 11, 13, 15), tuple(range(-135, 136, 45)), 4),
    "RpmRight": ("DREHZAHL R", "x1000 U/min", (3, 5, 7, 9, 11, 13, 15), tuple(range(-135, 136, 45)), 4),
    "GasPressureL": ("GASDRUCK L", "kg/cm²", (0, 0.2, 0.4, 0.6, 0.8, 1.0), tuple(range(-135, 136, 54)), 2),
    "GasPressureR": ("GASDRUCK R", "kg/cm²", (0, 0.2, 0.4, 0.6, 0.8, 1.0), tuple(range(-135, 136, 54)), 2),
    "GasTempLeft": ("ABGASTEMP. L", "°C x100", (3, 4, 5, 6, 7, 8, 9), tuple(range(-135, 136, 45)), 2),
    "GasTempRight": ("ABGASTEMP. R", "°C x100", (3, 4, 5, 6, 7, 8, 9), tuple(range(-135, 136, 45)), 2),
    "FuelFront": ("KRAFTSTOFF", "VORN · x100 L", (0, 2, 4, 6, 9), (-135, -67.5, 0, 67.5, 135), 4),
    "FuelRear": ("KRAFTSTOFF", "HINTEN · x100 L", (0, 2, 4, 6, 9), (-135, -67.5, 0, 67.5, 135), 4),
    "FuelPressure": ("EINSPR.-DRUCK", "kg/cm²", (0, 40, 80, 120, 160), (-135, -67.5, 0, 67.5, 135), 4),
    "OilPressureL": ("SCHMIERST. L", "kg/cm²", (0, 3, 6, 9, 12, 15), tuple(range(-135, 136, 54)), 3),
    "OilPressureR": ("SCHMIERST. R", "kg/cm²", (0, 3, 6, 9, 12, 15), tuple(range(-135, 136, 54)), 3),
    "Stabiliser": ("HÖHENFLOSSE", "KOPF / SCHWANZ", ("-6", "-3", "0", "+3", "+6"), (-65, -32.5, 0, 32.5, 65), 3),
    "RudderTrim": ("SEITENRUDER", "LINKS / RECHTS", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 3),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "OxygenFlow": ("ATEMWÄCHTER", "DURCHFLUSS", (), (), 1),
}

ME262_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(105, 150, (198, 46, 36))],
    "RpmLeft": [(-67.5, -6.75, (64, 154, 72)), (-6.75, 0.0, (208, 164, 52)), (0.0, 135, (198, 46, 36))],
    "RpmRight": [(-67.5, -6.75, (64, 154, 72)), (-6.75, 0.0, (208, 164, 52)), (0.0, 135, (198, 46, 36))],
    "GasTempLeft": [(-90.0, 0.0, (64, 154, 72)), (0.0, 22.5, (208, 164, 52)), (22.5, 135, (198, 46, 36))],
    "GasTempRight": [(-90.0, 0.0, (64, 154, 72)), (0.0, 22.5, (208, 164, 52)), (22.5, 135, (198, 46, 36))],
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
    "GasPressureL": "Fl.20518",
    "GasPressureR": "Fl.20518",
    "GasTempLeft": "Fl.20355",
    "GasTempRight": "Fl.20355",
    "FuelFront": "Fl.20723",
    "FuelRear": "Fl.20723",
    "FuelPressure": "Fl.20515",
    "OilPressureL": "Fl.20512",
    "OilPressureR": "Fl.20512",
    "Oxygen": "Fl.30420",
}

# True aspect-ratio German Luftwaffe placards: (line1, line2, aspect_w_over_h, style)
ME262_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Power": ("SCHUBHEBEL  JUMO 004 B", "LINKS   /   RECHTS", 4.63, "dark"),
    "Starter": ("ANLASSER  RIEDEL", "LINKS   /   RECHTS", 3.4, "dark"),
    "FuelCock": ("KRAFTSTOFFHAHN", "ZU  ·  ANL.  ·  AUF", 3.4, "yellow"),
    "Trim": ("HÖHENFLOSSE", "KOPFLASTIG / SCHWANZLASTIG", 3.18, "dark"),
    "Flap": ("LANDEKLAPPEN", "EIN  ·  START  ·  LAND", 3.4, "dark"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 4.1, "dark"),
    "Szkk4": ("SZKK 4", "4× MK 108", 2.4, "dark"),
    "Electrical": ("BORDNETZ  SELBSTSCHALTER", "TRIEBWERK · WAFFEN · FUNK", 5.0, "dark"),
    "Radio": ("FuG 16 ZY", "FERN  /  NAH  /  Y  /  FT", 4.42, "dark"),
    "CanopyRelease": ("NOTABWURF HAUBE", "ROTEN GRIFF ZIEHEN", 3.6, "red"),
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

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "OxygenFlow", "Staurohr"}:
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

        elif name in {"OilPressureL", "OilPressureR", "FuelPressure", "GasPressureL", "GasPressureR", "Oxygen", "Clock"}:
            ang_park = {
                "OilPressureL": 12.0,
                "OilPressureR": 14.0,
                "FuelPressure": 28.0,
                "GasPressureL": -18.0,
                "GasPressureR": -14.0,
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

        elif name == "Staurohr":
            draw.ellipse((c - 72, c - 72, c + 72, c + 72), fill=(26, 28, 30), outline=ink, width=5)
            draw.rectangle((c - 18, c - 52, c + 18, c + 52), fill=(234, 224, 172))
            draw.text((c, 118), "STAUROHR", font=fonts[24], fill=ink, anchor="mm")
            draw.text((c, 392), "HEIZUNG", font=fonts[20], fill=muted, anchor="mm")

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
        nx, ny = -dx, dy  # OpenGL: green points up, array rows run down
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
        if i == 0 or i == count - 1:
            sx_dir = 1.0 if i == 0 else -1.0
            base_snap = snap_to_bvh((sx_dir * sill_x, y, sill_z + 0.012), bvh)
            rad = Vector((abs(base_snap.x), 0.0, base_snap.z - sill_z))
            if rad.length > inset * 2.0:
                base_snap = Vector((sx_dir * abs(base_snap.x), y, base_snap.z))
                c_off = base_snap - origin
                base_snap = origin + c_off * ((c_off.length - inset) / c_off.length)
            ring.append(base_snap)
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
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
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
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "frame")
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

    @staticmethod
    def _hull_extents(x: float, y: float, z: float, hull_bvh: BVHTree) -> tuple[float, float, float]:
        y_q = max(-1.20, min(0.54, y))
        sx = 1.0 if x >= 0.0 else -1.0
        hx, _, _, _ = hull_bvh.ray_cast(Vector((sx * 1.35, y_q, z)), Vector((-sx, 0.0, 0.0)), 1.45)
        ox = float(abs(hx.x)) if hx is not None and 0.04 < abs(hx.x) < 1.25 else 0.75
        ht, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 1.50)), Vector((0.0, 0.0, -1.0)), 2.20)
        tz = float(ht.z) if ht is not None and ht.z > 0.15 else 0.85
        hb, hbn, _, _ = hull_bvh.ray_cast(Vector((x, y_q, -1.40)), Vector((0.0, 0.0, 1.0)), 2.20)
        bz = float(hb.z) if hb is not None and hbn is not None and hbn.z < -0.25 and hb.z < -0.15 else -0.82
        return ox, tz, bz

    def verify_against_exterior(self, ext: dict) -> None:
        hull_bvh = ext["hull_bvh"]
        eye = pilot_eye_blender(CARD_AUDIT_ID)
        refl = bpy.data.objects.get("ReflectorPane")
        if refl is not None:
            pts = [refl.matrix_world @ v.co for v in refl.data.vertices]
            ctr = sum(pts, Vector((0, 0, 0))) / len(pts)
            print(f"ReflectorPane sightline offset: lateral={abs(ctr.x - eye.x) * 1000:.2f} mm, vertical={abs(ctr.z - eye.z) * 1000:.2f} mm")

        pen, max_mm, worst, by_obj = 0, 0.0, "", {}
        for obj in self.group.objects:
            if obj.type != "MESH" or obj.name.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "QuarterPanes", "ArmourEdge", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                ox, tz, bz = self._hull_extents(p.x, p.y, p.z, hull_bvh)
                pmm = max(0.0, (abs(p.x) - ox - .001) * 1000.0, (p.z - tz - .001) * 1000.0, (bz - p.z - .001) * 1000.0)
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

    def export(self, output: Path, ext: dict | None = None) -> None:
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

        if ext is not None:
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
        z_levels = [-0.30, -0.20, -0.10, 0.04, 0.16, 0.26, min(0.33, zs_top - 0.015), zs_top]
        inset = 0.012 if (y < -1.14 or y > 0.46) else 0.010
        # Stay inside the cabin bay walls rather than expanding into external wing-root fillets
        x_cap = fuselage_outer_x(y, max(0.28, zs_top - 0.03), fuse_bvh) + 0.025
        pts = [(0.0, y, -0.34)]
        for z in z_levels:
            ox = min(fuselage_outer_x(y, z, fuse_bvh), x_cap)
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
    c.plate("Forward nose-bay bulkhead", [(p[0] * 0.995, p[2] - 0.001) for p in fwd_ring], 0.524, .012, "frame", .002)
    aft_ring = rings[0]
    c.plate("Aft fuselage closure bulkhead", [(p[0] * 0.97, p[2] - 0.004) for p in aft_ring], -1.198, .012, "frame", .002)

    # Forward nose-deck & cowl fairing sealing from main panel coaming (y=+0.04) to FuselageFront (+0.540)
    cowl_ys = [0.14, 0.22, 0.30, 0.38, 0.43, 0.47, 0.50, 0.538]
    n_cx = 21

    def cowl_row(cy: float) -> list[tuple[float, float, float]]:
        sz = _sill_z_at(cy)
        sx = max(0.12, fuselage_outer_x(cy, sz, fuse_bvh) - 0.014)
        if cy <= 0.43:
            t = (cy - 0.14) / 0.29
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
        return row

    cowl_rings = [cowl_row(cy) for cy in cowl_ys]
    c.skin("Forward cowl deck closure", cowl_rings, "paint", thickness=0.005, smooth=True)
    # The panel steps down to starboard, so above the engine gauges the pilot looks under the deck.
    # This shroud closes the nose bay up to the deck. The panel leans forward by 8 degrees: any
    # closer than this and the shroud cuts through the top of the blind-flying bay.
    shroud_y = 0.215
    shroud_top = cowl_row(shroud_y)[1:-1]
    c.plate("Nose bay shroud behind panel",
            [(shroud_top[0][0], 0.300), (shroud_top[-1][0], 0.300)] + [(p[0], p[2] - 0.001) for p in reversed(shroud_top)],
            shroud_y, .006, "paint", .001)

    # Sloped inner cheek liner walls narrowing the trapezoidal bay away from outer wing-root fairing pockets
    for side in (-1, 1):
        cheek_rings = []
        for cy in (-0.76, -0.50, -0.24, 0.02, 0.16, 0.34):
            sz = _sill_z_at(cy)
            ox_sill = fuselage_outer_x(cy, min(sz, 0.42), fuse_bvh)
            top_pt = _clamp_inside_hull(side * (ox_sill - 0.036), cy, sz - 0.014, hull_bvh, margin=0.014)
            mid_pt = _clamp_inside_hull(side * (0.282 if cy < 0.14 else 0.268), cy, 0.06, hull_bvh, margin=0.014)
            bot_pt = (side * 0.258, cy, -0.180)
            cheek_rings.append([bot_pt, mid_pt, top_pt] if side > 0 else [top_pt, mid_pt, bot_pt])
        c.skin(f"Inner cheek liner {'R' if side > 0 else 'L'}", cheek_rings, "paint", thickness=0.004, smooth=False)

    # Aft deck shelf behind seat bulkhead bridging y=-0.755 back to FuselageRear (-1.200)
    aft_deck_rings = []
    for ay in (-1.200, -1.04, -0.89, -0.755):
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

    # Cockpit floor pan at Z = -0.18 + central torque tunnel + transverse pressed floor ribs
    floor_rings = []
    for y in ys[4:-2]:
        w = min(0.32, max(0.24, fuselage_outer_x(y, -0.18, fuse_bvh) - 0.030))
        floor_rings.append([(-w, y, -0.182), (0.0, y, -0.186), (w, y, -0.182)])
    c.skin("Cockpit stiffened floor pan", floor_rings, "paint", thickness=0.008, smooth=False)

    # Central control torque-tube tunnel
    c.box("Control torque tunnel", (0.0, -0.02, -0.155), (.115, .92, .054), "frame", .008)
    for i in range(12):
        ry = -0.48 + i * 0.074
        for side in (-1, 1):
            c.box("Cockpit floor channel rib", (side * .156, ry, -0.175), (.182, .018, .009), "frame", .002)

    # Internal pressed triangular fuselage formers (Spanten), longitudinal stringers & rivets
    for side in (-1, 1):
        for yf in (-1.05, -0.84, -0.62, -0.40, -0.18, 0.06, 0.24):
            sz = _sill_z_at(yf)
            x_cap = fuselage_outer_x(yf, min(sz, 0.34), fuse_bvh) + 0.015
            rib_pts = []
            for z in (-0.16, -0.04, 0.08, 0.20, 0.30, sz - 0.014):
                ox = min(fuselage_outer_x(yf, min(z, 0.40), fuse_bvh), x_cap)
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
                x_cap = fuselage_outer_x(y, max(0.28, _sill_z_at(y) - 0.03), fuse_bvh) + 0.015
                ox = min(fuselage_outer_x(y, z_str, fuse_bvh), x_cap)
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

        # Lower cheek hydraulic, electrical & pneumatic conduits + clamp saddles anchored to bulkheads & liners
        for j, mkey in enumerate(("rubber", "rubber", "blue" if side > 0 else "copper")):
            pts = []
            z_c = 0.015 + j * 0.020
            for yy in (-0.755, -0.52, -0.26, -0.02, 0.22, 0.515):
                x_cap = fuselage_outer_x(yy, max(0.28, _sill_z_at(yy) - 0.03), fuse_bvh)
                ox = min(fuselage_outer_x(yy, z_c + 0.015, fuse_bvh), x_cap)
                pts.append(_clamp_inside_hull(side * (ox - 0.032), yy, z_c, hull_bvh, margin=0.016))
            c.tube("Cockpit supply conduit", pts, .0048, mkey, 2)
        for yy in (-0.72, -0.44, -0.16, 0.12):
            x_cap = fuselage_outer_x(yy, max(0.28, _sill_z_at(yy) - 0.03), fuse_bvh)
            ox_top = min(fuselage_outer_x(yy, 0.072, fuse_bvh), x_cap)
            cx_s, _, _ = _clamp_inside_hull(side * (ox_top - 0.024), yy, 0.035, hull_bvh, margin=0.016)
            c.box("Conduit saddle clamp", (cx_s, yy, 0.035), (.018, .018, .064), "steel", .002)

        # Authentic Me cast alloy rudder pedals + hydraulic brake cylinders + stirrups + straps (live RudderPedalL/R)
        px = side * .148
        pedal_name = "RudderPedalLeft" if side < 0 else "RudderPedalRight"
        pedal_parts = [
            c.rod("Rudder pedal torque arm", (px, .270, -0.15), (px, .340, .055), .012, "steel", 14),
            c.rod("Toe brake master cylinder", (px + side * .022, .400, -.08), (px + side * .022, .360, .02),
                  .014, "brass", 14),
            c.plate("Me cast rudder pedal", [
                (px - .046, -.035), (px + .046, -.035), (px + .050, -.005),
                (px + .038, .105), (px - .038, .105), (px - .050, -.005),
            ], .340, .016, "alloy", .005),
        ]
        for i in range(6):
            pedal_parts.append(c.box("Pedal grip rib", (px, .332, -.010 + i * .018), (.072, .010, .005), "frame", .0015))
        pedal_parts.append(c.tube("Pedal toe stirrup", [
            (px - .042, .345, .072), (px - .036, .300, .062),
            (px + .036, .300, .062), (px + .042, .345, .072),
        ], .005, "steel", 3))
        pedal_parts.append(c.tube("Pedal canvas toe strap", [
            (px - .044, .336, .048), (px - .022, .312, .056),
            (px + .022, .312, .056), (px + .044, .336, .048),
        ], .006, "webbing", 3))
        c.animated_specs.append((pedal_name, pedal_parts, (px, .340, .040), None))

    # Semi-reclined Me 262 pressed bucket seat (+0.120 m forward so pilot eye centers on Y=-0.440) + head armour
    for side in (-1, 1):
        c.box("Seat slide rail", (side * .148, -.46, -.145), (.034, .48, .056), "steel", .006)
        c.box("Seat carriage", (side * .148, -.53, -.088), (.044, .22, .076), "frame", .007)
    c.box("Pressed seat pan", (0.0, -.525, -.042), (.410, .330, .072), "frame", .020)
    c.box("Seat cushion pad", (0.0, -.515, .006), (.345, .275, .044), "leather", .018, smooth=True)
    for side in (-1, 1):
        c.box("Seat side lip", (side * .182, -.525, .022), (.044, .305, .105), "frame", .014)
    c.box("Seat backrest shell", (0.0, -.660, .235), (.395, .042, .495), "paint", .016, (.18, 0, 0))
    c.box("Seat backrest pad", (0.0, -.624, .235), (.340, .046, .435), "leather", .020, (.18, 0, 0), smooth=True)
    for x_rib in (-.105, 0.0, .105):
        c.box("Seat back stiffener", (x_rib, -.684, .240), (.022, .016, .390), "frame", .004, (.18, 0, 0))

    # Contoured 15 mm steel back & head armour bulkhead (Panzerplatte) + riveted leather headrest
    c.plate("Aft head armour bulkhead", [
        (-.315, .08), (.315, .08), (.345, .355), (.235, .510),
        (.160, .688), (-.160, .688), (-.235, .510), (-.345, .355),
    ], -.758, .018, "frame", .006)
    c.plate("Upper head armour shield", [
        (-.150, .495), (.150, .495), (.128, .705), (-.128, .705),
    ], -.732, .020, "frame", .006)
    for bx, bz in ((-.118, .520), (.118, .520), (-.102, .682), (.102, .682)):
        c.disk("Armour plate bolt", (bx, -.736, bz), .0055, .006, "alloy", 6, (0, 1, 0))
    c.box("Leather headrest pad", (0.0, -.702, .638), (.162, .052, .096), "leather", .022, smooth=True)

    # 4-point Luftwaffe woven harness straps + steel adjusters + quick-release lap buckle
    for side in (-1, 1):
        belt = [
            (side * (.110 + .026 * math.sin(math.pi * i / 20)),
             -.705 + .295 * i / 20,
             .505 - .430 * i / 20 - .038 * math.sin(math.pi * i / 20))
            for i in range(21)
        ]
        c.skin("Harness shoulder webbing",
               [[(x - .021, y, z), (x, y + .004, z + .005), (x + .021, y, z)] for x, y, z in belt],
               "webbing", .003)
        bx, by, bz = belt[-6]
        c.box("Harness slide buckle", (bx, by + .012, bz), (.050, .020, .009), "steel", .002)
        c.box("Harness shoulder anchor", (side * .110, -.735, .512), (.052, .036, .018), "steel", .003)
    c.skin("Harness lap webbing", [
        [(x, y - .020, z), (x, y + .020, z)]
        for x, y, z in ((-.185, -.46, .020), (-.135, -.44, .048), (0.0, -.42, .052),
                        (.135, -.44, .048), (.185, -.46, .020))
    ], "webbing", .003)
    c.disk("Harness quick-release buckle", (0.0, -.42, .062), .026, .013, "alloy", 20, (0, 0, 1))

    # Articulated KG 13B Control Column + 17-ring sculpted pleated bellows boot + trigger & cable (live ControlColumn)
    c.box("Control column gimbal", (0.0, -.085, -.132), (.132, .128, .072), "frame", .010)
    c.disk("Control boot flange ring", (0.0, -.085, -.092), .054, .014, "steel", 24, (0, 0, 1))
    n_rad, n_rings = 28, 17
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = -0.090 + 0.088 * t
        cy_r = -0.085 - 0.012 * t
        base_r = 0.050 * (1.0 - t) ** 0.72 + 0.018 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0068 * math.sin(t * math.pi * 7.0) * math.sin(t * math.pi)
        rr = max(0.017, base_r + pleat)
        boot_rings.append([(rr * math.cos(math.tau * j / n_rad), cy_r + rr * math.sin(math.tau * j / n_rad), z)
                           for j in range(n_rad)])
    c.skin("Control column bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    col_parts = [
        c.tube("KG 13B control column", [
            (0.0, -.090, -.075), (0.0, -.115, .015), (-.006, -.145, .125), (-.010, -.178, .205),
        ], .017, "paint", 4),
        c.box("KG 13B grip casting", (-.010, -.190, .260), (.052, .054, .118), "black", .018, (.18, 0, -.10)),
        c.box("KG 13B palm rest", (-.018, -.204, .212), (.066, .042, .024), "black", .008),
        c.box("KG 13B switch head", (-.008, -.188, .314), (.058, .048, .030), "frame", .010),
        c.knob_sculpted("KG 13B bomb/rocket button", -.022, -.215, .306, .010, .009, .010, "red"),
        c.strip("KG 13B cannon trigger", (-.010, -.164, .282), (-.010, -.157, .248), .008, .014, "alloy"),
        c.rod("KG 13B trigger guard", (.018, -.208, .258), (.018, -.208, .306), .0048, "steel", 12),
        c.tube("KG 13B trigger cable", [
            (-.015, -.170, .205), (-.022, -.135, .115), (-.020, -.105, .025), (-.012, -.088, -.068),
        ], .0036, "rubber", 3),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, -.085, -.132), None))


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
    y_tail = -1.860

    def ring_at(y: float, bvh: BVHTree, count: int = 65, inset: float = 0.0045):
        sx, sz = fuselage_sill_point(y, canopy_bvh, fuse_bvh)
        return sample_canopy_ring(y, bvh, sz, sx, count=count, inset=inset)

    foot_bow = ring_at(y_foot, wind_bvh, count=65)
    wind_bow = ring_at(y_wind, canopy_bvh, count=65)
    # Gently smooth faceted exterior canopy BVH samples along wind_bow while preserving sill ends
    for _ in range(4):
        nxt_bow = [wind_bow[0]]
        for k in range(1, len(wind_bow) - 1):
            a, b, d = wind_bow[k - 1], wind_bow[k], wind_bow[k + 1]
            nxt_bow.append((
                0.25 * a[0] + 0.50 * b[0] + 0.25 * d[0],
                b[1],
                0.25 * a[2] + 0.50 * b[2] + 0.25 * d[2],
            ))
        nxt_bow.append(wind_bow[-1])
        wind_bow = nxt_bow
    rear_bow = ring_at(y_rear, canopy_bvh, count=65)
    tail_bow = ring_at(y_tail, wind_bvh, count=65, inset=0.0075)

    # 1. Opening canopy hood glazing (y in [-0.980, -0.064]) + fixed rear teardrop glazing (y in [-1.86, -0.98])
    hood_ys = [y_rear + i * (y_wind - y_rear) / 8.0 for i in range(9)]
    hood_rings = [ring_at(yy, hood_bvh, count=65) for yy in hood_ys]
    rear_ys = [y_tail + i * (y_rear - y_tail) / 6.0 for i in range(7)]
    rear_rings = [ring_at(yy, wind_bvh, count=65, inset=0.008) for yy in rear_ys]

    hood_glazing = [
        c.skin("HoodPane main", hood_rings, "glass", smooth=True),
        c.skin("HoodPane rear", rear_rings, "glass", smooth=True),
    ]
    quarter_glazing = []

    # 2. Exact triangular armoured front windscreen corners snapped to exterior Canopy BVH
    # Flat central bulletproof pane tapers from (X=+-0.146, Y=+0.426, Z=+0.550) up into the Inner Windscreen bow.
    c_bl = snap_to_bvh((-0.146, 0.426, 0.550), wind_bvh)
    c_br = Vector((abs(c_bl.x), c_bl.y, c_bl.z))
    c_bl = Vector((-abs(c_bl.x), c_bl.y, c_bl.z))
    c_tl = snap_to_bvh((-0.104, y_wind, 0.806), canopy_bvh)
    c_tr = Vector((abs(c_tl.x), c_tl.y, c_tl.z))
    c_tl = Vector((-abs(c_tl.x), c_tl.y, c_tl.z))
    outer_ws = [c_bl, c_br, c_tr, c_tl]

    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n

    # Inset inner bulletproof glass face cleanly by 15 mm along inward pane normal so the
    # thick laminated green glass edge reads crisply while top rebate nests flush inside Inner Windscreen.
    ws_mid = (c_bl + c_br + c_tr + c_tl) * 0.25
    outer_trim = [p + (ws_mid - p).normalized() * 0.002 + pane_n * 0.004 for p in outer_ws]
    inner_ws = [p + pane_n * 0.015 for p in outer_trim]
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
        (-0.0085, 0.0000), (0.0085, 0.0000),
        (0.0095, 0.0030), (0.0088, 0.0110),
        (0.0060, 0.0135), (-0.0060, 0.0135),
        (-0.0088, 0.0110), (-0.0095, 0.0030),
    ]
    for i in range(4):
        a, b = inner_ws[i], inner_ws[(i + 1) % 4]
        pts_e = [a.lerp(b, k / 5.0) for k in range(6)]
        c.swept_section("Armour rebate", pts_e, rebate_prof, lambda _p: pane_n, "frame",
                        split_deg=24.0, flange_mat="flange", flange_edges=(4, 5, 6))
        for t in (.18, .50, .82):
            bp = a.lerp(b, t) + pane_n * 0.0135
            c.disk("Armour rebate bolt", bp, .0028, .0035, "alloy", 6, tuple(pane_n))

    # Solid sheet-metal windscreen header infill sealing the upper arch cleanly from Armour rebate into Inner Windscreen bow
    top_l = inner_ws[3] + pane_n * 0.011
    top_r = inner_ws[2] + pane_n * 0.011
    # Select Inner Windscreen bow indices spanning the upper arch above top_l/top_r and embed cleanly into bow flange
    # without extending past the top A-pillar corners into the side quarter-windows.
    arch_pts = [Vector(p) for p in wind_bow if p[2] >= top_l.z - 0.004 and abs(p[0]) <= abs(top_r.x) + 0.012]
    arch_ctr = Vector((0.0, y_wind, 0.36))
    arch_inner = [p + (arch_ctr - p).normalized() * 0.004 + Vector((0.0, -0.003, 0.0)) for p in arch_pts]
    n_arch = len(arch_inner)
    hdr_verts = [tuple(top_r.lerp(top_l, i / max(1, n_arch - 1))) for i in range(n_arch)] + [tuple(p) for p in arch_inner]
    hdr_faces = [(i, i + 1, n_arch + i + 1, n_arch + i) for i in range(n_arch - 1)]
    hdr_obj = c.mesh("Windscreen header infill", hdr_verts, hdr_faces, "paint", smooth=False)
    mod_h = hdr_obj.modifiers.new("Header thickness", "SOLIDIFY")
    mod_h.thickness, mod_h.offset = 0.005, 0.0

    # Seal the vertical step between the taller blown HoodPane front arch (Z=0.850) and the
    # lower Inner Windscreen bow (Z=0.806) at y_wind=-0.064 so forward/up leans see 0.0 deg2 gap.
    step_back = [tuple(Vector(p) + Vector((0.0, -0.002, 0.0))) for p in wind_bow]
    c.skin("Windscreen hood-step seal", [hood_rings[-1], step_back], "frame", thickness=0.004, smooth=True)

    # Twin sloped windscreen side quarter-lights (exported separately as QuarterPanes)
    wind_ys = [y_wind + i * (y_foot - y_wind) / 6.0 for i in range(7)]
    sx_foot, sz_foot = fuselage_sill_point(y_foot, canopy_bvh, fuse_bvh)
    for side in (-1, 1):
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
                ctr = Vector((0.0, wy, sz))
                rad = snapped - ctr
                if rad.length > 0.01:
                    snapped = ctr + rad * ((rad.length - 0.0045) / rad.length)
                row.append(tuple(snapped))
            q_rings.append(row if side > 0 else list(reversed(row)))
        quarter_glazing.append(c.skin("QuarterPanes side", q_rings, "glass", smooth=True))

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

    # Anchor Inner Foot ends directly onto the exact Inner WindscreenSill front endpoints (0.0 mm gap -> 0 free bar ends)
    sx_f, sz_f = fuselage_sill_point(y_foot, canopy_bvh, fuse_bvh)
    foot_ends = {}
    for side in (-1, 1):
        base_f = snap_to_bvh((side * (sx_f - 0.002), y_foot, sz_f + 0.010), canopy_bvh)
        inw_f = Vector((-side * 0.85, 0.0, -0.35)).normalized()
        pt_f = base_f + inw_f * 0.004
        foot_ends[side] = (pt_f.x, y_foot, pt_f.z)
    s0 = 1 if foot_bow[0][0] >= 0 else -1
    foot_bow = [foot_ends[s0], *foot_bow, foot_ends[-s0]]

    shadows = []
    for name, bow, prof, bow_y, screws in (
        ("Inner Foot", foot_bow, light_bow_prof, y_foot, (10, 32, 54)),
        ("Inner Windscreen", wind_bow, bow_prof, y_wind, (6, 16, 26, 32, 38, 48, 58)),
        ("Inner HoodRear", rear_bow, light_bow_prof, y_rear, (10, 22, 32, 42, 54)),
        ("Inner Tail", tail_bow, light_bow_prof, y_tail, (18, 32, 46)),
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

    # Segmented canopy sill rails (windscreen, hood, teardrop) so each straight section hugs glass tightly
    sill_prof = [
        (-0.010, 0.000), (0.010, 0.000),
        (0.011, 0.004), (0.010, 0.015),
        (0.006, 0.018), (-0.006, 0.018),
        (-0.010, 0.015), (-0.011, 0.004),
    ]
    for seg_name, y0, y1, steps in (
        ("WindscreenSill", y_wind, y_foot, 8),
        ("HoodSill", y_rear, y_wind, 12),
        ("TeardropSill", y_tail, y_rear, 10),
    ):
        seg_ys = [y0 + i * (y1 - y0) / steps for i in range(steps + 1)]
        raw_sills = [fuselage_sill_point(sy, canopy_bvh, fuse_bvh) for sy in seg_ys]
        smooth_sills = list(raw_sills)
        for _ in range(3):
            nxt = [smooth_sills[0]]
            for k in range(1, len(smooth_sills) - 1):
                ax = 0.25 * smooth_sills[k - 1][0] + 0.50 * smooth_sills[k][0] + 0.25 * smooth_sills[k + 1][0]
                az = 0.25 * smooth_sills[k - 1][1] + 0.50 * smooth_sills[k][1] + 0.25 * smooth_sills[k + 1][1]
                nxt.append((ax, az))
            nxt.append(smooth_sills[-1])
            smooth_sills = nxt

        for side in (-1, 1):
            s_pts = []
            sh_pts = []
            for sy, (sx, sz) in zip(seg_ys, smooth_sills):
                base = snap_to_bvh((side * (sx - 0.002), sy, sz + 0.010), canopy_bvh)
                inw = Vector((-side * 0.85, 0.0, -0.35)).normalized()
                pt = base + inw * 0.004
                s_pts.append((pt.x, sy, pt.z))
                sh_pt = _clamp_inside_hull(pt.x - side * 0.014, sy, pt.z - 0.006, ext["hull_bvh"], margin=0.014)
                sh_pts.append(sh_pt)
            sfx = "R" if side > 0 else "L"
            c.swept_section(f"Inner {seg_name}{sfx}", s_pts, sill_prof,
                            lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.45)).normalized(),
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
            shadows.append(c.tube(f"{seg_name}{sfx} shadow", sh_pts, .005, "frame", 2))
            # Rubber bead between glass edge and rail: without it a 2-3 mm slit shows daylight.
            seal = [_clamp_inside_hull(*p, ext["hull_bvh"], margin=.0055) for p in s_pts]
            c.tube(f"Glazing seal {seg_name}{sfx}", seal, .0045, "rubber", 2)
            if seg_name == "HoodSill":
                # Behind the seat the glass edge climbs 1-2 cm above the smoothed rail: close down to it.
                edge = [ring[-1] if (ring[-1][0] > 0) == (side > 0) else ring[0] for ring in hood_rings]
                strip = []
                for x, y, z in s_pts:
                    k = min(len(edge) - 2, max(0, int((y - y_rear) / (y_wind - y_rear) * (len(edge) - 1))))
                    top = Vector(edge[k]).lerp(Vector(edge[k + 1]), (y - edge[k][1]) / (edge[k + 1][1] - edge[k][1]))
                    top = _clamp_inside_hull(top.x, y, top.z + .005, ext["hull_bvh"], margin=.003)
                    strip.append([(x, y, z), top])
                c.skin(f"Glazing seal strip {sfx}", strip, "frame", thickness=.002, smooth=False)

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

    # Low-profile tubular steel Überrollbügel crash-roll bar hugging 12-18 mm above the stepped panel at Y=+0.135
    rb_y = 0.135
    rb_sx, rb_sz = fuselage_sill_point(rb_y, canopy_bvh, fuse_bvh)
    rb_sill_x = rb_sx - 0.014
    rb_ctrl = [
        (-rb_sill_x, rb_sz), (-0.312, 0.405), (-0.282, 0.465), (-0.238, 0.528),
        (-0.178, 0.568), (-0.105, 0.580), (0.0, 0.582),
        (0.105, 0.580), (0.178, 0.568), (0.238, 0.528),
        (0.282, 0.465), (0.312, 0.405), (rb_sill_x, rb_sz),
    ]
    rb_pts = []
    n_rb_seg = 28
    for i in range(n_rb_seg + 1):
        t = i / n_rb_seg * (len(rb_ctrl) - 1)
        idx = min(len(rb_ctrl) - 2, int(t))
        u = t - idx
        p0 = rb_ctrl[max(0, idx - 1)]
        p1 = rb_ctrl[idx]
        p2 = rb_ctrl[idx + 1]
        p3 = rb_ctrl[min(len(rb_ctrl) - 1, idx + 2)]
        u2, u3 = u * u, u * u * u
        rx = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * u + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * u2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * u3)
        rz = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * u + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * u2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * u3)
        cl = _clamp_inside_hull(rx, rb_y + (0.014 if 0 < i < n_rb_seg else 0.0), rz, ext["hull_bvh"], margin=0.022)
        rb_pts.append((cl[0], rb_y, cl[2]))
    c.tube("Überrollbügel", rb_pts, .0095, "frame", 3)
    for pt, s_label in ((rb_pts[0], "L"), (rb_pts[-1], "R")):
        cp = _clamp_inside_hull(pt[0], rb_y, pt[2] + 0.004, ext["hull_bvh"], margin=0.022)
        c.disk(f"Überrollbügel sill collar {s_label}", cp, .012, .012, "frame", 16, (0, 0, 1))
    c.disk("Überrollbügel Revi clamp", (.028, rb_y, .582), .014, .020, "frame", 18, (1, 0, 0))

    c.live.append(join_cockpit_meshes("HoodPane", hood_glazing, c.group))
    c.live.append(join_cockpit_meshes("QuarterPanes", quarter_glazing, c.group))
    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Stepped RLM 66 Main Panel, Blind-Flying Sub-Panel & Revi 16B Gunsight
# ---------------------------------------------------------------------------


def _front_fascia(c: Me262ShowcaseCockpit, name: str, xz, y: float, mat_key: str):
    obj = c.mesh(name, [(x, y, z) for x, z in xz], [tuple(range(len(xz)))], mat_key, smooth=False)
    for poly in obj.data.polygons:
        if poly.normal.y > 0:
            poly.flip()
    return obj


def build_panel(c: Me262ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    panel_y = 0.145
    blind_y = 0.126
    panel_objs_before = set(c.group.objects)

    # Asymmetric stepped main panel contour: tall blind-flying bay on port/center (Z<=0.564),
    # stepping down ~52 mm on starboard above twin Jumo engine gauges, plus lower-port winglet for Clock.
    raw_panel = [
        (-.248, .178), (.300, .178), (.332, .325), (.312, .420),
        (.248, .506), (.068, .512), (.046, .560), (-.075, .564),
        (-.168, .556), (-.244, .526), (-.284, .448), (-.290, .340),
        (-.322, .295), (-.320, .222), (-.264, .205),
    ]
    panel_outline = [
        (_clamp_inside_hull(x, panel_y, z, hull_bvh, margin=0.012)[0],
         _clamp_inside_hull(x, panel_y, z, hull_bvh, margin=0.012)[2])
        for x, z in raw_panel
    ]
    c.plate("Stepped metal main panel 262.904-001", panel_outline, panel_y, .022, "frame", .003)
    _front_fascia(c, "Main panel crinkle fascia", panel_outline, panel_y - .0006, "panel")
    # Bare RLM 66 stamped sheet-metal lip along stepped top brow (replaces ahistorical leather brow pad)
    brow_pts = [
        _clamp_inside_hull(x, panel_y - .002, z + .002, hull_bvh, margin=0.012)
        for x, z in raw_panel[4:11]
    ]
    c.tube("Panel top sheet-metal return lip", brow_pts, .0042, "frame", 3)

    # Recessed panel attachment angles & bolts
    for sx in (-.305, .305):
        for sz in (.210, .335):
            px, py, pz = _clamp_inside_hull(sx, panel_y + .018, sz, hull_bvh, margin=0.016)
            c.box("Panel mount bracket", (px, py, pz), (.032, .024, .024), "frame", .003)
            c.screw((px, panel_y - .002, pz), .0036)

    # Shock-mounted Blind-Flying sub-panel (Geräteträger Fl 22000) — left/center six-pack + Staurohr
    blind_outline = [
        (-.280, .336), (.036, .336), (.042, .362), (.042, .534),
        (.016, .550), (-.222, .544), (-.268, .506), (-.284, .440),
    ]
    c.plate("Blind-flight shadow gasket", [(x * .99, z) for x, z in blind_outline], blind_y + .012, .010, "rubber", .002)
    c.plate("Blind-flight board Fl 22000", blind_outline, blind_y, .016, "frame", .0025)
    _front_fascia(c, "Blind-flight crinkle fascia", blind_outline, blind_y - .0006, "blind")
    for sx, sz in ((-.262, .350), (-.258, .494), (.028, .534), (.024, .350)):
        c.disk("Blind-panel rubber shock mount", (sx, blind_y - .005, sz), .0085, .010, "rubber", 14)
        c.screw((sx, blind_y - .011, sz), .0036)

    # Left / Center Flight Instruments (on Blind-Flying sub-panel) + Staurohr pitot heater indicator
    flight_instruments = (
        ("Airspeed", -.202, .486, .035, "needle", "black"),
        ("Horizon", -.106, .488, .041, "horizon", "frame"),
        ("Climb", -.010, .486, .033, "needle", "frame"),
        ("Altitude", -.202, .386, .035, None, "black"),
        ("Direction", -.106, .386, .037, "card", "frame"),
        ("Homing", -.010, .386, .029, None, "frame"),
        ("Staurohr", -.252, .436, .010, None, "black"),
    )
    for name, ix, iz, ir, action, fmat in flight_instruments:
        c.instrument(name, ix, blind_y - .003, iz, ir, action, flange_mat=fmat)

    # Altimeter dual needles (main 100 m + inner km inset)
    c.face("Altitude km inset", (-.202, blind_y - .009, .374), .0115, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.202, blind_y - .0125, .374), .0105, .0008)
    c.needle("NeedleAltitude", (-.202, blind_y - .0145, .386), .031, .0016)
    c.disk("Altimeter pivot pin", (-.202, blind_y - .016, .386), .0034, .002, "black", 14)

    # Live SlipBall tucked cleanly at lower arc of Artificial Horizon
    c.live.append(c.disk("SlipBall", (-.106, blind_y - .017, .457), .0036, .005, "ink", 18))

    # Starboard Twin Jumo 004B Engine Matrix: 2x RPM top + 4x2 (GasPressure/GasTemp, OilPressure/FuelPressure) + 2x Fuel
    engine_instruments = (
        ("RpmLeft", .108, .468, .030, "needle", "RpmLeft", "black"),
        ("RpmRight", .198, .468, .030, "needle", "RpmRight", "black"),
        ("GasPressureL", .084, .394, .020, None, "GasPressureL", "frame"),
        ("GasTempLeft", .140, .394, .020, "needle", "GasTempLeft", "frame"),
        ("GasTempRight", .196, .394, .020, "needle", "GasTempRight", "frame"),
        ("GasPressureR", .252, .394, .020, None, "GasPressureR", "frame"),
        ("OilPressureL", .084, .334, .020, None, "OilPressureL", "frame"),
        ("FuelPressureL", .140, .334, .020, None, "FuelPressure", "frame"),
        ("FuelPressureR", .196, .334, .020, None, "FuelPressure", "frame"),
        ("OilPressureR", .252, .334, .020, None, "OilPressureR", "frame"),
        ("FuelFront", .124, .264, .023, "needle", "FuelFront", "frame"),
        ("FuelRear", .194, .264, .023, "needle", "FuelRear", "frame"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in engine_instruments:
        c.instrument(name, ix, panel_y - .003, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # Lower Port Panel: Bo-Uk 1 Clock tucked clearly below Altitude (unobstructed by cheek O2 panel)
    c.instrument("Clock", -.240, panel_y - .003, .292, .023, None, flange_mat="frame")

    # Lower Center-Left: Slim flush SZKK 4 MK 108 round-counter slit unit (no boxy toy extrusion!)
    c.box("SZKK 4 slim flush plate", (-.070, panel_y - .005, .268), (.092, .009, .064), "black", .0015)
    for sx in (-.100, -.080, -.060, -.040):
        c.box("SZKK 4 slit bezel", (sx, panel_y - .010, .276), (.008, .004, .034), "frame", .0006)
        c.box("SZKK 4 round slit", (sx, panel_y - .012, .276), (.0035, .002, .028), "steel", .0002)
        c.knob_sculpted("SZKK 4 reset button", sx, panel_y - .011, .250, .0042, .0035, .0042, "steel")
    c.placard_front("Szkk4", -.070, panel_y - .012, .222, .052, .021)

    # Lower Center / Starboard: Flush Master Weapon / Gun Switch Row & Rheostat
    c.box("Lower weapon switch bar", (.018, panel_y - .006, .212), (.054, .010, .038), "black", .002)
    for rx in (.002, .032):
        c.disk("Weapon toggle nut", (rx, panel_y - .012, .212), .0055, .004, "steel", 14)
        c.rod("Weapon toggle lever", (rx, panel_y - .014, .212), (rx, panel_y - .026, .219), .0022, "alloy", 10)
        c.tube("Weapon switch guard", [
            (rx - .006, panel_y - .011, .204), (rx - .006, panel_y - .025, .204),
            (rx + .006, panel_y - .025, .222), (rx + .006, panel_y - .011, .222),
        ], .0013, "steel", 2)

    c.box("Lower electrical subpanel", (.200, panel_y - .006, .198), (.148, .012, .036), "frame", .003)
    for k in range(4):
        sx = .144 + k * .030
        c.disk("Panel toggle nut", (sx, panel_y - .013, .198), .0055, .004, "steel", 14)
        c.rod("Panel toggle lever", (sx, panel_y - .015, .198), (sx, panel_y - .027, .205 if k % 2 == 0 else .191),
              .0020, "alloy", 10)
    c.disk("Panel dimmer rheostat", (.260, panel_y - .015, .198), .009, .009, "black", 16)

    # Ergonomic -8 deg panel tilt (top forward, face normal aiming +8 deg upward toward pilot eye)
    panel_piv = Vector((0.0, panel_y, 0.370))
    panel_rot = Matrix.Translation(panel_piv) @ Matrix.Rotation(math.radians(-8.0), 4, "X") @ Matrix.Translation(-panel_piv)
    for o in c.group.objects:
        if o not in panel_objs_before and o.type == "MESH":
            o.matrix_world = panel_rot @ o.matrix_world

    # Open-top Revi 16B Reflector Gunsight clamped to the Überrollbügel (+0.028, +0.135, +0.582),
    # cantilevered aft so ReflectorPane centers on pilot eye line (Z = 0.720, Y = -0.090),
    # >= 50 mm clear aft of ArmourPane with zero crash pad or blocking rear placard.
    eye_z = pilot_eye_blender(CARD_AUDIT_ID).z
    dz = eye_z - .720
    c.tube("Revi pedestal clamp arm", [
        (.028, .135, .582), (.020, .040, .600 + .35 * dz), (.006, -.040, .612 + .7 * dz), (0.0, -.090, .616 + dz),
    ], .0090, "frame", 4)
    c.box("Revi pivot cradle", (0.0, -.090, .616 + dz), (.068, .054, .016), "frame", .004)

    # Main Revi 16B Optical Body + cooling fins + knobs + braided power cable
    c.box("Revi 16 B optical housing", (0.0, -.090, .646 + dz), (.068, .082, .054), "black", .009,
          (math.radians(-12), 0, 0))
    for rz in (.632, .643, .654):
        c.box("Revi cooling rib", (0.0, -.090, rz + dz), (.072, .062, .0034), "frame", .001,
              (math.radians(-12), 0, 0))
    c.disk("Revi brightness rheostat", (-.038, -.090, .646 + dz), .0090, .009, "brass", 16, (1, 0, 0))
    c.disk("Revi range drum", (.038, -.090, .646 + dz), .0090, .009, "steel", 16, (1, 0, 0))
    coil_pts = [(.030, -.072, .630 + dz)] + [
        (.032 + .009 * math.cos(k * math.tau / 10), -.064 + k * .016,
         (.628 + dz) * (1.0 - k / 12.0) + .584 * (k / 12.0) + .005 * math.sin(k * math.tau / 10))
        for k in range(1, 12)
    ] + [(.028, .135, .582)]
    c.tube("Revi braided power cable", coil_pts, .0024, "rubber", 3)

    # Collimator bezel & coated optic lens
    c.disk("Collimator ferrule", (0.0, -.090, .676 + dz), .025, .009, "steel", 28, (0, 0, 1))
    c.disk("Collimator lens", (0.0, -.090, .682 + dz), .021, .004, "blue", 24, (0, 0, 1))

    # Open-top ReflectorPane centered on pilot eye datum (0 mm lateral, 0 mm vertical) with corner_ear clips
    reflector = [
        (-.046, -.110, .692 + dz), (.046, -.110, .692 + dz),
        (.046, -.070, .748 + dz), (-.046, -.070, .748 + dz),
    ]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0038) for p in reflector]
    c.mesh("Reflector polished edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side_ear in (-1, 1):
        ev, ef = corner_ear(reflector[0], reflector[1], reflector[3], side_ear, 0.0038,
                            0.0005, 0.0040, 0.009, 0.018, 0.0032, 0.0022, 0.0022)
        c.mesh(f"Revi corner ear {'R' if side_ear > 0 else 'L'}", ev, ef, "frame", smooth=False)
        px = side_ear * .0485
        c.disk("Revi clamp thumbscrew", (px + side_ear * .003, -.103, .699 + dz), .0042, .005, "steel", 12, (1, 0, 0))

    # Compact hinged dark tinted sun filter folded flat forward below combiner edge
    hinged_sun_filter(c, "Revi sun filter", (-.040, -.069, .748 + dz), (.040, -.069, .748 + dz),
                      (0.0, .026, -.020), .022)


# ---------------------------------------------------------------------------
# Low-Slung Port & Starboard Side Consoles (Nested Inside Triangular Cheeks)
# ---------------------------------------------------------------------------


def _eye_facing_axes(center: tuple[float, float, float], eye: Vector):
    n = (eye - Vector(center)).normalized()
    right = Vector((0.0, 0.0, 1.0)).cross(n).normalized()
    up = n.cross(right).normalized()
    return right, up, n


def _tilted_dial(c: Me262ShowcaseCockpit, name: str, center, r: float, eye: Vector, tile_key: str) -> None:
    right, up, n = _eye_facing_axes(center, eye)
    cp = Vector(center)
    c.disk(f"{name} rim", tuple(cp - n * 0.002), r * 1.12, .008, "black", 20, tuple(n))
    verts = []
    for k in range(24):
        a = math.tau * k / 24
        cu = r * .94 * math.cos(a)
        cv = r * .94 * math.sin(a)
        verts.append(tuple(cp + n * 0.0025 + right * cu + up * cv))
    d_obj = c.card(f"{name} cheek dial", verts, [tuple(range(24))], "dial")
    uv = d_obj.data.uv_layers.new().data
    for k in range(24):
        a = math.tau * k / 24
        uv[k].uv = c.uv(tile_key, .5 + .48 * math.cos(a), .5 + .48 * math.sin(a))
    c.atlas_objects.add(d_obj)


def _tilted_placard(c: Me262ShowcaseCockpit, key: str, center, w: float, h: float, eye: Vector) -> None:
    right, up, n = _eye_facing_axes(center, eye)
    cp = Vector(center)
    hw, hh = w * 0.5, h * 0.5
    pts = [
        tuple(cp - right * hw - up * hh + n * 0.001),
        tuple(cp + right * hw - up * hh + n * 0.001),
        tuple(cp + right * hw + up * hh + n * 0.001),
        tuple(cp - right * hw + up * hh + n * 0.001),
    ]
    c.badge(key, pts)


def build_consoles(c: Me262ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]
    eye = pilot_eye_blender(CARD_AUDIT_ID)

    # Low-slung side consoles nested tightly inside inner cheek liners (Z_top = 0.275, Y in [-0.66..+0.11])
    z_top = 0.275
    z_bot = 0.145
    con_ys = [-0.66, -0.40, -0.14, 0.11]
    for side in (-1, 1):
        top_rings = []
        front_rings = []
        for cy in con_ys:
            ox_top = abs(_clamp_inside_hull(side * (fuselage_outer_x(cy, z_top, fuse_bvh) - 0.028), cy, z_top, hull_bvh, margin=0.028)[0])
            ox_bot = abs(_clamp_inside_hull(side * (fuselage_outer_x(cy, z_bot, fuse_bvh) - 0.028), cy, z_bot, hull_bvh, margin=0.028)[0])
            ix = 0.266
            if side < 0:
                top_rings.append([(-ox_top, cy, z_top), (-ix, cy, z_top)])
                front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_bot, cy, z_bot)])
            else:
                top_rings.append([(ix, cy, z_top), (ox_top, cy, z_top)])
                front_rings.append([(ox_bot, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{'Port' if side < 0 else 'Starboard'} console deck", top_rings, "black", thickness=0.008, smooth=False)
        c.skin(f"{'Port' if side < 0 else 'Starboard'} console carcass", front_rings, "paint", thickness=0.007, smooth=False)
        for cy in (con_ys[0], con_ys[-1]):
            ox_t = abs(_clamp_inside_hull(side * (fuselage_outer_x(cy, z_top, fuse_bvh) - 0.028), cy, z_top, hull_bvh, margin=0.028)[0])
            ox_b = abs(_clamp_inside_hull(side * (fuselage_outer_x(cy, z_bot, fuse_bvh) - 0.028), cy, z_bot, hull_bvh, margin=0.028)[0])
            c.plate("Console end bulkhead", [
                (side * .266, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * .266, z_top),
            ], cy, .008, "frame", .001)
        for j in range(9):
            sy = -0.62 + j * 0.086
            c.screw((side * .278, sy, z_top + .005), .0030, (0, 0, 1))

    # =========================================================================
    # PORT CONSOLE & ANGLED CHEEK PANEL:
    # Oxygen / OxygenFlow, Undercarriage Lamps (Gear*), Hydraulic Gear/Flap Levers,
    # Twin Jumo 004B ThrottleLever, FuelCock, Riedel Starters, Stabiliser Trim
    # & RudderTrim Wheels + Front Trim Gauge Pod
    # =========================================================================

    # 1. Angled Port Cheek Sub-Panel (Oxygen + OxygenFlow + Gear* Lamps + Gear/Flap Levers)
    c.box("Port cheek O2 & gear subpanel", (-.316, .048, .362), (.028, .158, .118), "frame", .005,
          rotation=(0.0, math.radians(26), math.radians(-18)))
    _tilted_dial(c, "Oxygen", (-.304, .054, .398), .020, eye, "Oxygen")
    _tilted_dial(c, "OxygenFlow", (-.300, .094, .380), .016, eye, "OxygenFlow")

    # Live undercarriage status lamps + Gear placard clearly visible on forward angled port cheek
    _tilted_placard(c, "Gear", (-.298, .060, .354), .070, .017, eye)
    _, _, gn = _eye_facing_axes((-.296, .060, .334), eye)
    gright, gup, _ = _eye_facing_axes((-.296, .060, .334), eye)
    for g_off, gname, gmat in (
        (-.021, "GearDownLeft", "blue"),
        (.0, "GearUp", "red"),
        (.021, "GearDownRight", "blue"),
    ):
        gpos = Vector((-.296, .060, .334)) + gright * g_off
        c.disk("Gear lamp bezel", tuple(gpos - gn * 0.002), .0080, .005, "steel", 18, tuple(gn))
        c.live.append(c.disk(gname, tuple(gpos + gn * 0.001), .0058, .005, gmat, 18, tuple(gn)))

    # Sculpted red hydraulic GearLever & FlapLever protruding from port cheek quadrants (clear of O2/Gear subpanel)
    gear_parts = [
        c.disk("Gear quadrant collar", (-.330, -.026, .334), .014, .012, "steel", 16, (1, 0, 0)),
        c.rod("Gear hydraulic lever arm", (-.330, -.026, .334), (-.298, .002, .348), .0048, "steel", 12),
        c.knob_sculpted("Gear hydraulic red ball", -.295, .005, .350, .011, .011, .011, "red"),
    ]
    c.animated_specs.append(("GearLever", gear_parts, (-.330, -.026, .334), None))

    flap_parts = [
        c.disk("Flap quadrant collar", (-.330, -.064, .316), .014, .012, "steel", 16, (1, 0, 0)),
        c.rod("Flap hydraulic lever arm", (-.330, -.064, .316), (-.300, -.036, .330), .0045, "steel", 12),
        c.knob_sculpted("Flap hydraulic red ball", -.297, -.032, .332, .010, .010, .010, "red"),
    ]
    c.animated_specs.append(("FlapLever", flap_parts, (-.330, -.064, .316), None))

    # 2. Twin Jumo 004B Thrust Lever Quadrant (live ThrottleLever)
    c.box("Twin Jumo throttle quadrant", (-.314, -.225, .298), (.112, .180, .042), "frame", .008)
    throttle_parts = []
    for tx, sfx in ((-.338, "L"), (-.296, "R")):
        c.box(f"Throttle serrated gate {sfx}", (tx, -.225, .321), (.015, .148, .008), "steel", .002)
        for k in range(7):
            c.box("Throttle gate detent", (tx, -.284 + k * .020, .326), (.017, .004, .003), "black", .0006)
        throttle_parts.extend([
            c.tube(f"Jumo thrust arm {sfx}", [
                (tx, -.252, .316), (tx, -.248, .348), (tx, -.225, .374),
            ], .0074, "steel", 3),
            c.rod(f"Jumo thrust grip {sfx}", (tx - .016, -.225, .374), (tx + .016, -.225, .374), .0130, "black", 24),
            c.disk(f"Thrust grip red cap {sfx}", (tx + .018, -.225, .374), .0065, .007, "red", 16, (1, 0, 0)),
        ])
    c.animated_specs.append(("ThrottleLever", throttle_parts, (-.316, -.225, .298), None))
    c.disk("Throttle friction wheel", (-.254, -.225, .298), .016, .010, "black", 20, (1, 0, 0))
    c.placard_console("Power", -.272, -.225, .323, .088, .019, side=-1)

    # 3. High-Pressure Fuel Shutoff Cocks (Kraftstoffhahn L/R)
    c.box("Fuel shutoff cock block", (-.328, -.095, .290), (.106, .072, .026), "frame", .005)
    for fx, mcol in ((-.348, "yellow"), (-.306, "red")):
        c.disk("Fuel cock boss", (fx, -.095, .306), .011, .009, "steel", 18, (0, 0, 1))
        c.rod("Fuel cock lever", (fx, -.095, .310), (fx, -.078, .332), .0042, "steel", 12)
        c.knob_sculpted("Fuel cock knob", fx, -.074, .336, .0085, .0085, .0085, mcol)
    c.placard_console("FuelCock", -.280, -.095, .306, .064, .019, side=-1)

    # 4. Twin Riedel Starter Pull T-Handles (Anlasser Riedel)
    c.box("Riedel starter plate", (-.328, -.380, .286), (.112, .092, .018), "frame", .004)
    for sx in (-.352, -.308):
        c.disk("Riedel pull bushing", (sx, -.364, .298), .011, .012, "steel", 18, (0, 0, 1))
        c.rod("Riedel pull rod", (sx, -.364, .300), (sx, -.364, .332), .0045, "alloy", 14)
        c.rod("Riedel T-handle", (sx - .017, -.364, .332), (sx + .017, -.364, .332), .0066, "black", 18)
    c.placard_console("Starter", -.282, -.380, .299, .075, .022, side=-1)

    # 5. Electric Stabiliser Trim Switch + Vertical Knurled Trim Handwheels (live ElevatorTrimWheel / RudderTrimWheel)
    c.box("Stabiliser trim switch box", (-.332, -.480, .290), (.110, .084, .024), "frame", .005)
    c.disk("Stabiliser switch bezel", (-.338, -.476, .306), .012, .008, "steel", 16, (0, 0, 1))
    c.tube("Stabiliser trim toggle", [(-.338, -.476, .308), (-.338, -.468, .342)], .0050, "steel", 3)
    c.knob_sculpted("Stabiliser toggle knob", -.338, -.466, .348, .0085, .0085, .010, "black")
    c.placard_console("Trim", -.286, -.476, .306, .054, .017, side=-1)
    c.placard_console("Flap", -.286, -.540, .282, .058, .017, side=-1)

    before_etw = set(c.group.objects)
    knurled_handwheel(c, "ElevatorTrimWheel", (-.270, -.495, .285), (1, 0, 0), .046, .0068, "black",
                      teeth=44, spokes=4, spoke_mat="steel", hub_r=.012, hub_len=.010)
    etw_parts = [o for o in c.group.objects if o not in before_etw]
    c.animated_specs.append(("ElevatorTrimWheel", etw_parts, (-.270, -.495, .285), None))

    before_rtw = set(c.group.objects)
    knurled_handwheel(c, "RudderTrimWheel", (-.270, -.595, .285), (1, 0, 0), .036, .0058, "black",
                      teeth=36, spokes=4, spoke_mat="steel", hub_r=.010, hub_len=.009)
    rtw_parts = [o for o in c.group.objects if o not in before_rtw]
    c.animated_specs.append(("RudderTrimWheel", rtw_parts, (-.270, -.595, .285), None))

    # 6. Front-Facing Port Trim Gauge Pod (Stabiliser & RudderTrim facing -Y for exact Godot Z-axis needle sweep)
    c.box("Port trim gauge pod", (-.314, -.010, .292), (.106, .038, .058), "frame", .006)
    c.instrument("Stabiliser", -.336, -.030, .294, .019, "needle", flange_mat="frame")
    c.instrument("RudderTrim", -.292, -.030, .294, .019, "needle", flange_mat="frame")

    # =========================================================================
    # STARBOARD CONSOLE: Canopy Notabwurf Handle, Steeply Sloped 3-Row Bordnetz
    # Breaker Rack & FuG 16ZY Radio (no ahistorical starboard O2 panel!)
    # =========================================================================

    # 1. Prominent Curved Red Canopy Emergency Jettison Handle (Kabine - Notabwurf) + Ram-Air Vent Lever
    c.box("Emergency release & vent mount", (.334, -.030, .292), (.110, .090, .026), "frame", .005)
    c.disk("Canopy release collar", (.310, -.038, .308), .015, .010, "steel", 18, (0, 0, 1))
    c.tube("Canopy release lever", [
        (.310, -.038, .308), (.308, -.038, .354), (.318, -.038, .384), (.336, -.038, .392),
    ], .0068, "red", 4)
    c.knob_sculpted("Canopy release ball grip", .338, -.038, .392, .012, .012, .012, "red")
    c.placard_console("CanopyRelease", .362, -.038, .308, .079, .022, side=1)

    c.rod("Ram-air vent lever", (.316, .005, .306), (.316, .024, .340), .0042, "steel", 12)
    c.knob_sculpted("Ram-air vent knob", .316, .026, .344, .0085, .0085, .0085, "black")

    # 2. Steeply Sloped 3-Row Twin-Engine Bordnetz Circuit-Breaker Rack along Starboard Cheek Wall
    tilt_y = math.radians(-50)
    c.box("Bordnetz sloped rack chassis", (.336, -.290, .322), (.118, .320, .028), "frame", .006, rotation=(0, tilt_y, 0))
    # Faceplate normal rn_b points inboard & upward: rotated +Z around +Y by -50 deg is (sin(-50), 0, cos(-50)) = (-0.766, 0, +0.643)
    rn_b = Vector((math.sin(tilt_y), 0.0, math.cos(tilt_y))).normalized()
    ru_b = Vector((math.cos(tilt_y), 0.0, -math.sin(tilt_y))).normalized()
    face_ctr = Vector((.336, -.290, .322)) + rn_b * .014
    c.box("Bordnetz Bakelite faceplate", tuple(face_ctr), (.102, .302, .008), "black", .002, rotation=(0, tilt_y, 0))
    c.placard_console("Electrical", .282, -.290, .282, .120, .024, side=1)

    # Sloped 3x6 recessed plunger grid in steel/black/frame (muted wartime Bordnetz finish)
    rack_ctr = face_ctr + rn_b * .003
    for col_i, u_off in enumerate((-.032, 0.0, .032)):
        for row_i in range(6):
            by = -.165 - row_i * .050
            bpos = Vector((rack_ctr.x, by, rack_ctr.z)) + ru_b * u_off
            c.disk("Breaker collar", tuple(bpos + rn_b * .003), .0082, .006, "steel", 14, tuple(rn_b))
            c.disk("Breaker plunger", tuple(bpos + rn_b * .010), .0056, .011, "black", 12, tuple(rn_b))
            cap_mat = "frame" if col_i == 1 else "ink"
            c.disk("Breaker cap", tuple(bpos + rn_b * .016), .0042, .003, cap_mat, 10, tuple(rn_b))
    for gy in (-.138, -.240, -.342, -.442):
        g0 = Vector((rack_ctr.x, gy, rack_ctr.z)) - ru_b * .044 + rn_b * .002
        g1 = Vector((rack_ctr.x, gy, rack_ctr.z)) + ru_b * .044 + rn_b * .002
        c.tube("Breaker guard rail", [
            tuple(g0), tuple(g0 + rn_b * .020), tuple(g1 + rn_b * .020), tuple(g1),
        ], .0020, "steel", 2)

    # Clipped multi-strand cable looms along inboard console skirts
    for side in (-1, 1):
        cable_loom(c, f"{'Port' if side < 0 else 'Starboard'} console loom",
                   [(side * .2585, -.62, .168), (side * .2585, -.38, .172), (side * .2585, -.14, .170),
                    (side * .2585, .04, .166)], strands=4, r=.0021)

    # 3. FuG 16ZY Radio Tuning Head aft on starboard console
    c.box("FuG 16ZY radio chassis", (.338, -.550, .298), (.114, .128, .038), "black", .008)
    c.placard_console("Radio", .372, -.550, .319, .106, .024, side=1)
    for ry in (-.514, -.550, -.586):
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
        (-.24, .18), (.29, .18), (.32, .32), (.30, .42), (.24, .50),
        (.07, .50), (.04, .55), (-.07, .56), (-.24, .52), (-.28, .44), (-.31, .26),
    ], .155, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-.30, .10), (.30, .10), (.22, .50), (.14, .69),
        (-.14, .69), (-.22, .50),
    ], -.752, .012, "frame", 0))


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
        c.export(output, ext)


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
