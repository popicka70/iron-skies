"""Procedural ADR-0015 3D non-pilot crew stations for Heinkel He 111 H-16 (Spec 0104 / ADR-0055).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/he111-h16/model/he111-h16_stations.glb` with 6 stations:
  - `nose`       (A-Stand: Ikaria-Kugellafette 1x 20 mm MG FF/M, 30-rd drum, V 41 sight)
  - `dorsal`     (B-Stand: Sliding-hood cupola 1x 13 mm MG 131, Revi collimated combiner)
  - `ventral`    (C-Stand: Aft-facing Bodenwanne twin 7.92 mm MG 81Z, VE 42 sight)
  - `waist_l`    (D-Stand Links: Carved port Fensterlafette 1x 7.92 mm MG 81, open slipstream)
  - `waist_r`    (D-Stand Rechts: Carved stbd Fensterlafette 1x 7.92 mm MG 81, open slipstream)
  - `bombardier` (Starboard glazed Bugkanzel Lotfe 7C optical bombsight compartment)

Run:
    flock /tmp/iron-skies-blender.lock blender --background \\
        --python tools/blender/build_he111_h16_stations.py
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
    build_sight_reflector_fixed,
    build_sight_ring_and_bead,
    build_sight_weathervane,
    build_waist_window_bay,
    build_weapon_mg131,
    build_weapon_mg81_single,
    build_weapon_mg81z_twin,
    build_weapon_mgff,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/he111-h16/model/he111-h16_stations.glb"


def _build_nose_bugkanzel_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Port-offset glazed Bugkanzel nose interior for A-Stand MG FF/M."""
    eye_ref = (0.0, -0.35, 0.14)
    mb = MeshBuilder(default_double_sided=True)
    # Faceted ovoid Perspex nose shell centered around the port-offset station
    stations = (
        (-0.85, 0.72, 0.62),
        (-0.30, 0.66, 0.56),
        (0.25, 0.50, 0.44),
        (0.72, 0.28, 0.26),
    )
    rings = [
        [(0.18 + rx * math.cos(2.0 * math.pi * k / 18), y, -0.02 + rz * math.sin(2.0 * math.pi * k / 18))
         for k in range(18)]
        for y, rx, rz in stations
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)

    # Geodesic RLM 66 mullions (kept cleanly clear of forward x=0, z=+0.15 sightline!)
    for y_h, rx, rz in stations[:3]:
        h_pts = [(0.18 + rx * 0.96 * math.cos(2.0 * math.pi * k / 18), y_h, -0.02 + rz * 0.96 * math.sin(2.0 * math.pi * k / 18))
                 for k in range(18)]
        mb.tube(h_pts, 0.013, "rlm66_dark_grey", segs=8, closed=True)
    for ang_d in (-145, -100, -48, 48, 100, 145):
        a = math.radians(ang_d)
        pts = [(0.18 + rx * 0.96 * math.sin(a), y, -0.02 + rz * 0.96 * math.cos(a)) for y, rx, rz in stations]
        mb.tube(pts, 0.012, "rlm66_dark_grey", segs=6)

    # Ikaria-Kugellafette spherical ball collar surrounding gun barrel pass-through (clears ±5 deg sightline!)
    mb.ring((0.0, 0.24, 0.03), (0.0, 1.0, 0.0), 0.21, 0.016, "steel_machined", segs=24, tube_segs=8)
    mb.ring((0.0, 0.22, 0.03), (0.0, 1.0, 0.0), 0.23, 0.011, "rlm66_dark_grey", segs=24, tube_segs=6)

    # RLM 66 cabin walkway floor, starboard bombardier mattress & port 30-rd drum stowage rack
    mb.box((0.18, -0.42, -0.44), (1.02, 1.05, 0.032), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.46, -0.36, -0.39), (0.36, 0.72, 0.055), "leather_brown", bevel=0.010)
    mb.box((-0.38, -0.34, -0.24), (0.12, 0.62, 0.28), "rlm66_dark_grey", bevel=0.004)
    # Stowed 30-rd MG FF/M spare drums on port wall rack
    for dy in (-0.54, -0.36, -0.18):
        mb.cyl((-0.33, dy, -0.22), (-0.27, dy, -0.22), 0.082, 0.082, "gunmetal_parkerized", segs=18)
        mb.cyl((-0.34, dy, -0.22), (-0.26, dy, -0.22), 0.024, 0.024, "steel_machined", segs=10)
    # Overhead Geraetebrett instrument panel housing aft-above (well behind eye)
    mb.box((0.06, -0.82, 0.44), (0.62, 0.16, 0.16), "rlm66_dark_grey", bevel=0.004)

    obj = mb.finish("BayInterior_nose_Bugkanzel", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_dorsal_bstand_cupola(root: bpy.types.Object, yaw: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """He 111 H-16 manual sliding-hood B-Stand cupola with RLM 66 bows, traverse ring & 13 mm chutes."""
    eye_ref = (0.0, 0.28, 0.16)
    mb = MeshBuilder(default_double_sided=True)
    # Circular gunner well below fuselage roof (RLM 02/66 interior walls + bottom floor)
    well = [
        [(0.48 * math.sin(2.0 * math.pi * k / 22), 0.48 * math.cos(2.0 * math.pi * k / 22), z) for k in range(22)]
        for z in (-0.52, -0.05)
    ]
    mb.inward_shell(well, "rlm02_grau", eye_ref, closed_ring=True, cap_lo=True)
    # Circular steel Drehkranz traverse ring & coaming lip
    mb.ring((0.0, 0.0, -0.04), (0.0, 0.0, 1.0), 0.47, 0.024, "steel_machined", segs=26, tube_segs=8)
    mb.ring((0.0, 0.0, -0.06), (0.0, 0.0, 1.0), 0.50, 0.018, "rlm66_dark_grey", segs=26, tube_segs=6)

    # Raised glazed forward sliding hood (open aft around -Y so 180 deg / +25 deg gunline is 100% clear!)
    hood_rings = []
    for y_s, hw, z_hi in ((0.64, 0.34, 0.26), (0.36, 0.45, 0.38), (0.04, 0.46, 0.40), (-0.16, 0.44, 0.34)):
        ring = []
        for i in range(13):
            ang = math.pi * i / 12.0
            ring.append((hw * math.cos(ang), y_s, -0.04 + (z_hi + 0.04) * (math.sin(ang) ** 0.80)))
        hood_rings.append(ring)
    mb.inward_shell(hood_rings, "perspex_clear", eye_ref, closed_ring=False)
    for ring in hood_rings:
        mb.tube(ring, 0.013, "rlm66_dark_grey", segs=6)
    for k in (0, 3, 6, 9, 12):
        mb.tube([r[k] for r in hood_rings], 0.011, "rlm66_dark_grey", segs=6)

    # Canvas sling seat forward inside well + Feuerunterbrecher electrical cutout box
    mb.box((0.0, 0.24, -0.34), (0.36, 0.24, 0.032), "canvas_olive", bevel=0.005)
    mb.box((-0.36, 0.14, -0.18), (0.08, 0.16, 0.14), "rlm66_dark_grey", bevel=0.003)
    mb.cyl((-0.31, 0.14, -0.14), (-0.30, 0.14, -0.14), 0.010, 0.010, "warning_lamp_red", segs=10)
    cupola = mb.finish("BayInterior_dorsal_BStandHood", root, col, eye_ref=eye_ref)
    ensure_inward_normals(cupola, eye_ref)

    # Rotating gun cradle, 1,000-rd left ammo box/chute, right brass chute & armoured front shield on yaw
    ym = MeshBuilder(default_double_sided=True)
    for sx in (-0.22, 0.22):
        ym.cyl((sx, 0.0, -0.04), (sx * 0.72, 0.0, 0.02), 0.016, 0.014, "steel_machined", segs=10)
    ym.box((-0.26, -0.04, -0.16), (0.14, 0.34, 0.24), "rlm66_dark_grey", bevel=0.005)
    ym.tube([(-0.20, -0.02, -0.04), (-0.14, -0.02, 0.01), (-0.06, -0.01, 0.01)], 0.022, "aluminum_bare", segs=8)
    ym.box((0.24, -0.04, -0.18), (0.10, 0.24, 0.20), "canvas_olive", bevel=0.008)
    # Sloped armoured glass shield below boreline (clear Perspex)
    ym.quad_face([(-0.18, 0.18, -0.02), (0.18, 0.18, -0.02), (0.15, 0.10, 0.10), (-0.15, 0.10, 0.10)],
                 "perspex_clear", double_sided=True)
    ym.finish("TurretCradle_dorsal_BStand", yaw, col)
    return cupola


def _build_ventral_bodenwanne(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Aft-facing He 111 H-16 C-Stand Bodenwanne prone bathtub (open glazed aft toward -Y).

    The eye rides on the gun: it climbs from z +0.12 at 0 deg to +0.43 at -65 deg, into the fuselage
    above the gondola. The ceiling is above that, and the sheet metal ends where the glazing begins.
    """
    eye_ref = (0.0, 0.30, 0.10)
    mb = MeshBuilder(default_double_sided=True)
    # Sheet-metal ventral trough running forward (+Y) from the aft gun aperture (-Y)
    trough = []
    for y_s, hw, z_bot in ((1.05, 0.42, -0.22), (0.45, 0.44, -0.24), (-0.10, 0.40, -0.22)):
        ring = []
        for j in range(11):
            ang = math.radians(-105.0 + 210.0 * j / 10.0)
            ring.append((hw * math.sin(ang), y_s, z_bot + 0.34 * (1.0 - math.cos(ang))))
        trough.append(ring)
    mb.inward_shell(trough, "rlm02_grau", eye_ref, closed_ring=False)

    # Fuselage floor well above the gunner. Its aft lintel ends at the belly line (z = +0.20): it hides
    # the hollow fuselage, whose skin the game culls from inside, and stays above every sightline.
    mb.box((0.0, 0.50, 0.56), (0.90, 1.12, 0.03), "rlm66_dark_grey")
    mb.box((0.0, -0.06, 0.38), (0.90, 0.02, 0.36), "rlm66_dark_grey")
    mb.box((0.0, 1.05, 0.17), (0.90, 0.02, 0.80), "rlm66_dark_grey")
    for sx in (-0.44, 0.44):
        mb.box((sx, 0.50, 0.37), (0.02, 1.12, 0.38), "rlm66_dark_grey")
    # Forward padded leather prone chest mattress (+Y)
    mb.box((0.0, 0.58, -0.17), (0.50, 0.84, 0.065), "leather_brown", bevel=0.012)
    # Side observation windows & aft multi-pane Perspex gunner canopy (clear of -10 deg aft sightline!)
    for sx in (-0.40, 0.40):
        mb.quad_face([(sx, -0.32, -0.02), (sx, 0.52, -0.02), (sx, 0.52, 0.28), (sx, -0.32, 0.28)],
                     "perspex_clear", double_sided=True)
    aft_rings = [
        [(0.34 * math.cos(math.radians(180 + 180 * k / 10)), -0.42, 0.04 + 0.26 * math.sin(math.radians(180 + 180 * k / 10)))
         for k in range(11)],
        [(0.24 * math.cos(math.radians(180 + 180 * k / 10)), -0.78, 0.00 + 0.20 * math.sin(math.radians(180 + 180 * k / 10)))
         for k in range(11)],
    ]
    mb.inward_shell(aft_rings, "perspex_clear", eye_ref, closed_ring=False)

    # Dual 850-rd MG 81Z belt boxes & canvas brass bags beside the gunner, clear of the side aims
    for sx in (-0.30, 0.30):
        mb.box((sx, 0.08, -0.08), (0.12, 0.32, 0.18), "rlm66_dark_grey", bevel=0.004)
        mb.box((sx, 0.36, -0.10), (0.09, 0.18, 0.14), "canvas_olive", bevel=0.008)

    obj = mb.finish("BayInterior_ventral_Bodenwanne", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_waist_extras(sid: str, root: bpy.types.Object, col: bpy.types.Collection, side: int) -> None:
    """Add Luftwaffe RLM 66 500-rd belt box, hinged slipstream baffle & curved He 111 ribs."""
    s = -1.0 if side < 0 else 1.0
    mb = MeshBuilder(default_double_sided=True)
    wx = s * 0.22
    # Hinged forward clear Perspex slipstream baffle outside/beside opening
    mb.quad_face([(wx, 0.45, -0.18), (wx + s * 0.18, 0.42, -0.18),
                  (wx + s * 0.18, 0.42, 0.35), (wx, 0.45, 0.35)], "perspex_clear", double_sided=True)
    mb.box((wx - s * 0.12, 0.36, -0.34), (0.14, 0.28, 0.20), "rlm66_dark_grey", bevel=0.004)
    mb.box((wx - s * 0.08, -0.26, -0.30), (0.10, 0.18, 0.16), "canvas_olive", bevel=0.008)
    mb.finish(f"BayDetails_{sid}_Fensterlafette", root, col)


def _build_bombardier_bugkanzel(root: bpy.types.Object, col: bpy.types.Collection) -> dict[str, bpy.types.Object]:
    """Unobstructed starboard glazed Bugkanzel Lotfe 7C bombardier compartment (fixes 75% grey block)."""
    eye_local = (0.0, 0.0, 0.0)
    look_dir = Vector((0.0, 0.50, -0.87)).normalized()  # matches bombing.json lookDirBody [0.50, 0.0, 0.87]
    eye_ref = (0.0, -0.05, 0.05)

    mb = MeshBuilder(default_double_sided=True)
    # Multi-pane glazed Bugkanzel shell centered around bombardier (-0.22 port offset to fuselage centerline)
    nose_sts = ((-0.95, 0.72, 0.64), (-0.30, 0.64, 0.58), (0.35, 0.48, 0.46), (0.95, 0.24, 0.24))
    nose_rings = [
        [(-0.22 + rx * math.cos(2.0 * math.pi * k / 18), y, -0.18 + rz * math.sin(2.0 * math.pi * k / 18))
         for k in range(18)]
        for y, rx, rz in nose_sts
    ]
    mb.inward_shell(nose_rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    # Geodesic mullions positioned strictly outside the downward-forward optical cone
    for y_h, rx, rz in nose_sts[:3]:
        if abs(y_h - 0.35) < 0.05:
            # Skip bottom mullion arc around the optical flat!
            arc_pts = [(-0.22 + rx * 0.96 * math.cos(math.radians(-40 + 260 * i / 14)), y_h,
                        -0.18 + rz * 0.96 * math.sin(math.radians(-40 + 260 * i / 14))) for i in range(15)]
            mb.tube(arc_pts, 0.013, "rlm66_dark_grey", segs=6)
        else:
            h_pts = [(-0.22 + rx * 0.96 * math.cos(2.0 * math.pi * k / 18), y_h,
                      -0.18 + rz * 0.96 * math.sin(2.0 * math.pi * k / 18)) for k in range(18)]
            mb.tube(h_pts, 0.013, "rlm66_dark_grey", segs=6, closed=True)
    for ang_d in (-125, -55, 0, 55, 115):
        a = math.radians(ang_d)
        mb.tube([(-0.22 + rx * 0.96 * math.sin(a), y, -0.18 + rz * 0.96 * math.cos(a)) for y, rx, rz in nose_sts],
                0.012, "rlm66_dark_grey", segs=6)

    # Prone walkway deck & leather cushion stopping cleanly AFT of the optical flat (y <= -0.14)!
    mb.box((-0.20, -0.64, -0.58), (0.98, 0.92, 0.032), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.0, -0.58, -0.52), (0.42, 0.80, 0.065), "leather_brown", bevel=0.012)

    # Clear lower-starboard optical bomb-aiming window bezel framed cleanly around the sightline!
    flat_c = Vector(eye_local) + look_dir * 0.72
    mb.ring(tuple(flat_c), tuple(look_dir), 0.24, 0.018, "gunmetal_parkerized", segs=26, tube_segs=8)

    # Detailed Lotfe 7C optical bombsight column & brass drums offset cleanly to starboard-side of ray (+0.19 m X)
    lx, ly, lz = 0.20, 0.16, -0.34
    mb.cyl((lx, ly, lz - 0.16), (lx, ly, lz + 0.14), 0.048, 0.044, "gunmetal_blued", segs=18)
    mb.box((lx, ly, lz + 0.02), (0.11, 0.12, 0.12), "rlm66_dark_grey", bevel=0.005)
    for dz in (-0.03, 0.05):
        mb.cyl((lx + 0.05, ly, lz + dz), (lx + 0.095, ly, lz + dz), 0.024, 0.024, "brass_casings", segs=14)
    mb.cyl((lx - 0.04, ly - 0.02, lz + 0.13), (lx - 0.08, ly - 0.05, lz + 0.17), 0.022, 0.019, "rubber_grip", segs=12)
    # Kurssteuerung K 4u autopilot / bomb distributor box on starboard sidewall
    mb.box((0.36, -0.05, -0.22), (0.12, 0.28, 0.18), "rlm66_dark_grey", bevel=0.004)
    mb.cyl((0.30, -0.02, -0.18), (0.29, -0.02, -0.18), 0.010, 0.010, "warning_lamp_red", segs=10)
    # Port-side A-Stand gun collar visible across the glazed nose
    mb.ring((-0.44, 0.34, -0.22), (0.0, 1.0, 0.0), 0.15, 0.016, "steel_machined", segs=18, tube_segs=6)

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
    col = bpy.data.collections.new("He111Stations")
    bpy.context.scene.collection.children.link(col)

    # 1. A-Stand nose (1x 20 mm MG FF/M, 30-rd drum, V 41 ring-and-bead)
    h_nose = create_station_hierarchy("nose", body_to_blender((4.04, -0.22, 0.36)), col, start_az_deg=0.0, start_el_deg=0.0)
    w_nose = build_weapon_mgff("nose", h_nose["pitch"], col, barrel_length=0.76)
    build_sight_ring_and_bead("nose", h_nose["pitch"], col, sight_origin=w_nose["recommended_sight_origin"])
    create_empty("EyeTrack_nose", w_nose["recommended_eye_track"], h_nose["pitch"], col, display_size=0.09)
    _build_nose_bugkanzel_bay(h_nose["root"], col)

    # 2. B-Stand dorsal (1x 13 mm MG 131, Revi collimated reflector sight)
    h_dorsal = create_station_hierarchy("dorsal", body_to_blender((-0.68, 0.0, -1.05)), col, start_az_deg=180.0, start_el_deg=25.0)
    w_dorsal = build_weapon_mg131("dorsal", h_dorsal["pitch"], col, barrel_length=1.03)
    build_sight_reflector_fixed("dorsal", h_dorsal["pitch"], col, variant="revi", sight_origin=w_dorsal["recommended_sight_origin"])
    create_empty("EyeTrack_dorsal", w_dorsal["recommended_eye_track"], h_dorsal["pitch"], col, display_size=0.09)
    _build_dorsal_bstand_cupola(h_dorsal["root"], h_dorsal["yaw"], col)

    # 3. C-Stand ventral Bodenwanne (twin 7.92 mm MG 81Z, VE 42 ring-and-bead)
    h_vent = create_station_hierarchy("ventral", body_to_blender((-3.99, 0.0, 1.19)), col, start_az_deg=180.0, start_el_deg=-10.0)
    w_vent = build_weapon_mg81z_twin("ventral", h_vent["pitch"], col, barrel_spacing=0.11, barrel_length=0.95)
    build_sight_ring_and_bead("ventral", h_vent["pitch"], col, sight_origin=w_vent["recommended_sight_origin"])
    create_empty("EyeTrack_ventral", w_vent["recommended_eye_track"], h_vent["pitch"], col, display_size=0.09)
    _build_ventral_bodenwanne(h_vent["root"], col)

    # 4 & 5. D-Stand waist_l & waist_r (1x 7.92 mm MG 81 each, Kreiskorn + Windfahnenkorn)
    for sid, side, piv_body, az0 in (
        ("waist_l", -1, (-3.02, -1.20, 0.03), -90.0),
        ("waist_r", 1, (-3.02, 1.20, 0.03), 90.0),
    ):
        hw = create_station_hierarchy(sid, body_to_blender(piv_body), col, start_az_deg=az0, start_el_deg=0.0)
        ww = build_weapon_mg81_single(sid, hw["pitch"], col, barrel_length=0.47)
        build_sight_weathervane(sid, hw["pitch"], col, sight_origin=ww["recommended_sight_origin"])
        create_empty(f"EyeTrack_{sid}", ww["recommended_eye_track"], hw["pitch"], col, display_size=0.09)
        build_waist_window_bay(sid, hw["root"], col, side=side, paint="rlm02_grau", glazed=False)
        _build_waist_extras(sid, hw["root"], col, side=side)

    # 6. Bombardier (Starboard glazed Bugkanzel Lotfe 7C)
    b_root = create_empty("Station_bombardier_Root", body_to_blender((3.72, 0.22, 0.12)), None, col, display_size=0.14)
    _build_bombardier_bugkanzel(b_root, col)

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
