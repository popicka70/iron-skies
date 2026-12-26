"""Procedural ADR-0015 3D non-pilot crew stations for Junkers Ju 88 A-4 (Spec 0105 / ADR-0056).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/ju88-a4/model/ju88-a4_stations.glb` with 5 stations:
  - `nose`       (A-Stand: Starboard beetle-eye Kanzel Linsenlafette 1x 7.92 mm MG 81J)
  - `dorsal_l`   (B1-Stand: Port rear Doppellinsendach Linsenlafette 1x 7.92 mm MG 81J)
  - `dorsal_r`   (B2-Stand: Stbd rear Doppellinsendach Linsenlafette 1x 7.92 mm MG 81J)
  - `ventral`    (C-Stand: Aft-facing ventral Bola 81Z twin 7.92 mm MG 81Z)
  - `bombardier` (Unobstructed Kanzel Lotfe 7C optical bombsight compartment)

Run:
    flock /tmp/iron-skies-blender.lock blender --background \\
        --python tools/blender/build_ju88_a4_stations.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gunner_station_kit import (  # noqa: E402
    MeshBuilder,
    _dir_to_euler_bl,
    body_to_blender,
    build_sight_ring_and_bead,
    build_sight_weathervane,
    build_weapon_mg81_single,
    build_weapon_mg81z_twin,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/ju88-a4/model/ju88-a4_stations.glb"


def _build_kanzel_nose_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Faceted beetle-eye RLM 66 Kanzel nose interior for A-Stand MG 81J (fixes 65% black wall)."""
    eye_ref = (0.0, -0.32, 0.12)
    mb = MeshBuilder(default_double_sided=True)
    # Faceted beetle-eye nose cone shifted slightly port (-0.16 X) to match aircraft centerline
    sts = ((-0.75, 0.60, 0.54), (-0.25, 0.56, 0.50), (0.28, 0.44, 0.40), (0.72, 0.22, 0.20))
    rings = [
        [(-0.14 + rx * math.cos(2.0 * math.pi * k / 16), y, -0.02 + rz * math.sin(2.0 * math.pi * k / 16))
         for k in range(16)]
        for y, rx, rz in sts
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    # Faceted RLM 66 beetle-eye mullions (all clear of center 0 deg boreline x=0, z=+0.11!)
    for y_h, rx, rz in sts[:3]:
        h_pts = [(-0.14 + rx * 0.96 * math.cos(2.0 * math.pi * k / 16), y_h, -0.02 + rz * 0.96 * math.sin(2.0 * math.pi * k / 16))
                 for k in range(16)]
        mb.tube(h_pts, 0.013, "rlm66_dark_grey", segs=6, closed=True)
    for ang_d in (-142, -92, -46, 46, 92, 142):
        a = math.radians(ang_d)
        mb.tube([(-0.14 + rx * 0.96 * math.sin(a), y, -0.02 + rz * 0.96 * math.cos(a)) for y, rx, rz in sts],
                0.012, "rlm66_dark_grey", segs=6)

    # Forward Linsenlafette spherical lens collar around gun muzzle exit (clears ±5 deg sightline!)
    mb.ring((0.0, 0.22, 0.03), (0.0, 1.0, 0.0), 0.185, 0.015, "steel_machined", segs=22, tube_segs=8)
    mb.ring((0.0, 0.20, 0.03), (0.0, 1.0, 0.0), 0.205, 0.010, "rlm66_dark_grey", segs=22, tube_segs=6)

    # Kanzel lower floor, starboard 750-rd belt box, pilot panel coaming to port-aft
    mb.box((-0.14, -0.34, -0.40), (0.94, 0.92, 0.032), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.28, -0.18, -0.22), (0.14, 0.34, 0.20), "rlm66_dark_grey", bevel=0.004)
    mb.box((-0.44, -0.58, -0.08), (0.32, 0.24, 0.26), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.02, -0.48, -0.35), (0.38, 0.54, 0.055), "leather_brown", bevel=0.010)

    obj = mb.finish("BayInterior_nose_Kanzel", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_doppellinsendach_bay(sid: str, root: bpy.types.Object, col: bpy.types.Collection, side_sign: float) -> bpy.types.Object:
    """Ju 88 A-4 rear Doppellinsendach Kanzel interior for B1 (port, -1) or B2 (stbd, +1) Linsenlafette."""
    # Station root sits at x = side_sign * 0.24; centerline of Kanzel is at local x = -side_sign * 0.24
    cx = -side_sign * 0.24
    eye_ref = (0.0, 0.26, 0.10)
    mb = MeshBuilder(default_double_sided=True)

    # Rear Kanzel greenhouse arch (clear Perspex) wrapping cleanly overhead and aft
    arch_sts = ((0.72, 0.56, 0.28, -0.36), (0.32, 0.55, 0.26, -0.36), (-0.08, 0.52, 0.22, -0.36), (-0.42, 0.46, 0.14, -0.34))
    a_rings = []
    for y_s, hw, z_hi, z_lo in arch_sts:
        ring = []
        for i in range(15):
            ang = math.pi * i / 14.0
            ring.append((cx + hw * math.cos(ang), y_s, z_lo + (z_hi - z_lo) * (math.sin(ang) ** 0.78)))
        a_rings.append(ring)
    mb.inward_shell(a_rings, "perspex_clear", eye_ref, closed_ring=False)

    # Structural RLM 66 transverse bows & sill rails (NO bar crossing the aft B1/B2 quarter sightline!)
    for idx, ring in enumerate(a_rings):
        if idx in (0, 1, 3):
            mb.tube(ring, 0.014, "rlm66_dark_grey", segs=6)
    for k in (0, 7, 14):
        mb.tube([r[k] for r in a_rings], 0.013, "rlm66_dark_grey", segs=6)

    # Active Linsenlafette lens-mount ring oriented cleanly along the B1/B2 quarter axis + companion blister ring
    az_axis = (side_sign * 0.57, -0.82, 0.17)
    mb.ring((side_sign * 0.12, -0.18, 0.06), az_axis, 0.195, 0.014, "steel_machined", segs=22, tube_segs=8)
    mb.ring((2.0 * cx, -0.14, 0.01), (0.0, 1.0, 0.0), 0.145, 0.014, "rlm66_dark_grey", segs=20, tube_segs=6)
    # Companion unused MG 81J breech silhouette in adjacent blister for unmistakable twin-blister feel
    mb.box((2.0 * cx, -0.06, -0.02), (0.056, 0.26, 0.072), "gunmetal_parkerized", bevel=0.004)

    # Kanzel lower floor, Spant 8b radio rack (FuG 10), Bordfunker seat & 750-rd belt box
    mb.box((cx, 0.20, -0.38), (1.04, 1.06, 0.032), "rlm66_dark_grey", bevel=0.004)
    mb.box((cx, 0.68, -0.12), (0.86, 0.14, 0.44), "rlm66_dark_grey", bevel=0.005)
    # FuG 10 radio faceplates, tuning dials & red power lamp on forward bulkhead (+Y)
    for rx in (-0.24, 0.0, 0.24):
        mb.box((cx + rx, 0.60, -0.08), (0.20, 0.03, 0.22), "gunmetal_parkerized", bevel=0.003)
        mb.cyl((cx + rx, 0.58, -0.06), (cx + rx, 0.59, -0.06), 0.028, 0.028, "brass_casings", segs=12)
    mb.cyl((cx + 0.12, 0.58, 0.02), (cx + 0.12, 0.59, 0.02), 0.010, 0.010, "warning_lamp_red", segs=10)
    # 750-rd ammo box beside active gun
    mb.box((side_sign * 0.22, 0.08, -0.22), (0.12, 0.30, 0.20), "rlm66_dark_grey", bevel=0.004)
    mb.box((cx, 0.28, -0.30), (0.38, 0.28, 0.045), "leather_brown", bevel=0.008)

    obj = mb.finish(f"BayInterior_{sid}_Doppellinsendach", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_ventral_bola_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Narrow aft-facing Ju 88 A-4 C-Stand armored Bola 81Z ventral gondola bathtub.

    The eye rides on the gun: it climbs from local z -0.09 at 0 deg to +0.15 at -40 deg, through the
    belly line (`Bl z = +0.185` -> `local z = +0.025`) into the cabin above, to which the real Bola was
    open. So the ceiling is high over the gunner and drops to the belly line at y = +0.08. The trough
    ends at y = -0.10, where the aft glazing begins.
    """
    eye_ref = (0.0, 0.34, 0.00)
    mb = MeshBuilder(default_double_sided=True)
    # Narrow armored RLM 66 trough running forward (+Y) from the aft twin-gun cutout (-Y)
    trough = []
    for y_s, hw, z_bot in ((0.96, 0.36, -0.34), (0.40, 0.38, -0.36), (-0.10, 0.34, -0.32)):
        ring = []
        for j in range(11):
            ang = math.radians(-105.0 + 210.0 * j / 10.0)
            ring.append((hw * math.sin(ang), y_s, z_bot + 0.28 * (1.0 - math.cos(ang))))
        trough.append(ring)
    mb.inward_shell(trough, "rlm66_dark_grey", eye_ref, closed_ring=False)

    # Aft ceiling plate flush just below the exterior belly (local z = +0.022 -> Bl z = +0.182)
    mb.box((0.0, -0.14, 0.022), (0.72, 0.44, 0.016), "rlm66_dark_grey")
    # Closed well above the gunner's head: lintel, roof, front and sides, so no hollow fuselage shows
    mb.box((0.0, 0.08, 0.15), (0.80, 0.016, 0.27), "rlm66_dark_grey")
    mb.box((0.0, 0.52, 0.28), (0.80, 0.90, 0.016), "rlm66_dark_grey")
    mb.box((0.0, 0.96, -0.03), (0.80, 0.016, 0.64), "rlm66_dark_grey")
    for sx in (-0.39, 0.39):
        mb.box((sx, 0.52, 0.12), (0.016, 0.90, 0.34), "rlm66_dark_grey")
    # Forward padded leather prone chest mattress (+Y)
    mb.box((0.0, 0.52, -0.29), (0.44, 0.78, 0.058), "leather_brown", bevel=0.012)
    # Flush Bola side observation panes + aft Perspex gunner glazing (top flush with ceiling lintel z=+0.016)
    for sx in (-0.34, 0.34):
        mb.quad_face([(sx, -0.32, -0.16), (sx, 0.46, -0.16), (sx, 0.46, 0.014), (sx, -0.32, 0.014)],
                     "perspex_clear", double_sided=True)
    mb.quad_face([(-0.30, -0.36, -0.28), (0.30, -0.36, -0.28), (0.30, -0.36, 0.016), (-0.30, -0.36, 0.016)],
                 "perspex_clear", double_sided=True)
    mb.tube([(-0.30, -0.36, 0.016), (0.30, -0.36, 0.016)], 0.011, "rlm66_dark_grey", segs=6)  # lintel only
    # Paired 750-rd belt boxes & canvas spent-brass catch bags beside the gunner, clear of the side aims
    for sx in (-0.26, 0.26):
        mb.box((sx, 0.10, -0.22), (0.10, 0.28, 0.14), "rlm02_grau", bevel=0.004)
        mb.box((sx, 0.36, -0.23), (0.08, 0.16, 0.12), "canvas_olive", bevel=0.008)

    obj = mb.finish("BayInterior_ventral_Bola81Z", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_bombardier_kanzel(root: bpy.types.Object, col: bpy.types.Collection) -> dict[str, bpy.types.Object]:
    """Unobstructed Ju 88 A-4 beetle-eye Kanzel Lotfe 7C bombardier station (fixes 60% black slab)."""
    eye_local = (0.0, 0.0, 0.0)
    look_dir = Vector((0.0, 0.57, -0.82)).normalized()  # matches bombing.json lookDirBody [0.57, 0.0, 0.82]
    eye_ref = (0.0, -0.05, 0.04)

    mb = MeshBuilder(default_double_sided=True)
    # Faceted beetle-eye Kanzel Perspex enclosure surrounding the prone nose station
    sts = ((-0.85, 0.58, 0.54), (-0.25, 0.54, 0.50), (0.30, 0.42, 0.40), (0.82, 0.22, 0.20))
    rings = [
        [(rx * math.cos(2.0 * math.pi * k / 16), y, -0.14 + rz * math.sin(2.0 * math.pi * k / 16))
         for k in range(16)]
        for y, rx, rz in sts
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    # RLM 66 beetle-eye mullions (upper/side arcs only near optical window so downward ray is 100% open!)
    for y_h, rx, rz in sts[:3]:
        if y_h > 0.0:
            arc_pts = [(rx * 0.96 * math.cos(math.radians(-35 + 250 * i / 14)), y_h,
                        -0.14 + rz * 0.96 * math.sin(math.radians(-35 + 250 * i / 14))) for i in range(15)]
            mb.tube(arc_pts, 0.013, "rlm66_dark_grey", segs=6)
        else:
            h_pts = [(rx * 0.96 * math.cos(2.0 * math.pi * k / 16), y_h,
                      -0.14 + rz * 0.96 * math.sin(2.0 * math.pi * k / 16)) for k in range(16)]
            mb.tube(h_pts, 0.013, "rlm66_dark_grey", segs=6, closed=True)
    for ang_d in (-125, -55, 0, 55, 125):
        a = math.radians(ang_d)
        mb.tube([(rx * 0.96 * math.sin(a), y, -0.14 + rz * 0.96 * math.cos(a)) for y, rx, rz in sts],
                0.012, "rlm66_dark_grey", segs=6)

    # Prone deck & leather cushion stopping cleanly aft of the downward optical cone (y <= -0.14)!
    mb.box((0.0, -0.58, -0.50), (0.86, 0.84, 0.032), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.0, -0.52, -0.45), (0.42, 0.72, 0.058), "leather_brown", bevel=0.010)

    # Clear lower optical flat framing ring centered on the look_dir ray
    flat_c = Vector(eye_local) + look_dir * 0.64
    mb.ring(tuple(flat_c), tuple(look_dir), 0.22, 0.016, "gunmetal_parkerized", segs=24, tube_segs=8)

    # Detailed Lotfe 7C optical column, brass setting drums & Patin PDS autopilot controller beside the ray
    lx, ly, lz = 0.19, 0.16, -0.28
    mb.cyl((lx, ly, lz - 0.14), (lx, ly, lz + 0.13), 0.046, 0.042, "gunmetal_blued", segs=18)
    mb.box((lx, ly, lz + 0.02), (0.10, 0.11, 0.11), "rlm66_dark_grey", bevel=0.004)
    for dz in (-0.03, 0.05):
        mb.cyl((lx + 0.048, ly, lz + dz), (lx + 0.09, ly, lz + dz), 0.022, 0.022, "brass_casings", segs=14)
    mb.cyl((lx - 0.035, ly - 0.02, lz + 0.12), (lx - 0.075, ly - 0.05, lz + 0.16), 0.021, 0.018, "rubber_grip", segs=12)
    # Patin PDS bomb-run course controller on port sidewall
    mb.box((-0.34, -0.06, -0.18), (0.12, 0.26, 0.16), "rlm66_dark_grey", bevel=0.004)
    mb.cyl((-0.28, -0.02, -0.14), (-0.27, -0.02, -0.14), 0.010, 0.010, "warning_lamp_red", segs=10)

    bay = mb.finish("BayInterior_bombardier_Lotfe7C", root, col, eye_ref=eye_ref)
    ensure_inward_normals(bay, eye_ref)

    look_rot = _dir_to_euler_bl(look_dir)
    eye_track = create_empty("EyeTrack_bombardier", eye_local, root, col, rotation_euler=look_rot, display_size=0.09)
    eye_ads = create_empty("EyeAds_bombardier", tuple(Vector(eye_local) + look_dir * 0.18), root, col,
                           rotation_euler=look_rot, display_size=0.07)
    return {"bay": bay, "eye_track": eye_track, "eye_ads": eye_ads}


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("Ju88Stations")
    bpy.context.scene.collection.children.link(col)

    # 1. A-Stand nose (1x 7.92 mm MG 81J, Kreiskorn + Windfahnenkorn)
    h_nose = create_station_hierarchy("nose", body_to_blender((2.78, 0.16, -0.13)), col, start_az_deg=0.0, start_el_deg=0.0)
    w_nose = build_weapon_mg81_single("nose", h_nose["pitch"], col, barrel_length=0.56)
    build_sight_weathervane("nose", h_nose["pitch"], col, sight_origin=w_nose["recommended_sight_origin"])
    create_empty("EyeTrack_nose", w_nose["recommended_eye_track"], h_nose["pitch"], col, display_size=0.09)
    _build_kanzel_nose_bay(h_nose["root"], col)

    # 2 & 3. Independent side-by-side B1 (dorsal_l) & B2 (dorsal_r) Linsenlafetten (1x MG 81J each)
    for sid, side_sign, piv_body, az0 in (
        ("dorsal_l", -1.0, (0.51, -0.24, -1.68), 215.0),
        ("dorsal_r", 1.0, (0.51, 0.24, -1.68), 145.0),
    ):
        hd = create_station_hierarchy(sid, body_to_blender(piv_body), col, start_az_deg=az0, start_el_deg=10.0)
        wd = build_weapon_mg81_single(sid, hd["pitch"], col, barrel_length=0.78)
        build_sight_ring_and_bead(sid, hd["pitch"], col, sight_origin=wd["recommended_sight_origin"])
        create_empty(f"EyeTrack_{sid}", wd["recommended_eye_track"], hd["pitch"], col, display_size=0.09)
        _build_doppellinsendach_bay(sid, hd["root"], col, side_sign=side_sign)

    # 4. C-Stand ventral Bola 81Z (twin 7.92 mm MG 81Z, VE 42 sight — hung cleanly below fuselage belly)
    # EyeTrack_ventral sits a full 0.42 m behind the twin MG 81Z origin & 0.12 m above receiver center
    # (Bl z = +0.149, cleanly 3.6 cm below the sealed exterior Ju 88 belly z = +0.185 and Bola ceiling z = +0.182)!
    h_vent = create_station_hierarchy("ventral", body_to_blender((-0.99, 0.0, -0.16)), col, start_az_deg=180.0, start_el_deg=-13.0)
    w_vent = build_weapon_mg81z_twin("ventral", h_vent["pitch"], col, barrel_spacing=0.09, barrel_length=0.73,
                                     location=(0.0, 0.08, -0.210))
    build_sight_ring_and_bead("ventral", h_vent["pitch"], col, sight_origin=w_vent["recommended_sight_origin"])
    create_empty("EyeTrack_ventral", w_vent["recommended_eye_track"], h_vent["pitch"], col, display_size=0.09)
    _build_ventral_bola_bay(h_vent["root"], col)

    # 5. Bombardier (Beetle-eye Kanzel Lotfe 7C; Stuvi 5B stays on Pilot)
    b_root = create_empty("Station_bombardier_Root", body_to_blender((3.45, 0.02, -1.08)), None, col, display_size=0.14)
    _build_bombardier_kanzel(b_root, col)

    bpy.context.view_layer.update()
    export_stations_glb(OUT_GLB, list(col.objects))

    tris = 0
    for obj in col.objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            tris += len(obj.data.loop_triangles)
    print(f"Wrote {OUT_GLB} ({OUT_GLB.stat().st_size / 1024.0:.1f} KB, {tris:,} tris, {len(col.objects)} nodes)")


if __name__ == "__main__":
    main()
