"""Build Handley Page Halifax B Mk III first-person non-pilot crew stations (Spec 0102 / ADR-0053).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015).
See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/halifax-b3/model/halifax-b3_stations.glb`
containing 4 hero first-person stations anchored to exact aircraft coordinates
(Blender frame: +X starboard, +Y nose, +Z up, metres, origin at CoG):
  1. `nose`       — Series IA blown Perspex nose cone with flexible .303 Vickers K
                    in ball-socket mount, animated 97-round top circular pan drum
                    (`MagazineDrum_nose`), spare pan rack, and ring-and-bead sight.
  2. `dorsal`     — Boulton Paul Type A Mk VIII low-profile bulbous quad-.303
                    cupola, central Boulton Paul single-column electro-hydraulic
                    control handle, turret-base 600-rpg bins, Mk II/III reflector.
  3. `tail`       — Boulton Paul Type E Mk II/III quad-.303 tail turret, clear
                    night-ops viewing slot, twin sliding rear access doors,
                    frontal steel armour, port-fuselage ammo feed chutes, Mk III.
  4. `bombardier` — Unobstructed prone Series IA blown Perspex nose blister with
                    flat optical window, spare Vickers K pans, and 3D RAF Mk XIV.

Run:
    flock /tmp/iron-skies-blender.lock blender --background \\
        --python tools/blender/build_halifax_b3_stations.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gunner_station_kit import (  # noqa: E402
    MeshBuilder,
    _build_powered_cupola,
    _dir_to_euler_bl,
    body_to_blender,
    build_sight_reflector_fixed,
    build_sight_ring_and_bead,
    build_turret_bp_quad,
    build_weapon_browning303_quad,
    build_weapon_vickers_k,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/halifax-b3/model/halifax-b3_stations.glb"

# Authoritative body-frame coordinates (gunners.json & bombing.json)
NOSE_PIVOT_BODY = (7.64, 0.0, 0.25)
DORSAL_PIVOT_BODY = (-3.25, 0.0, -1.48)
TAIL_PIVOT_BODY = (-12.92, 0.0, -0.45)
BOMB_EYE_BODY = (7.45, 0.0, 0.42)
BOMB_LOOK_BODY = (0.73, 0.0, 0.68)


def _add_spare_vickers_pans(mb: MeshBuilder, x_side: float, y_base: float, z_base: float) -> None:
    """Stow 3 spare circular 97-round Vickers K pan drums on the Series IA nose sidewall rack."""
    mb.box((x_side, y_base, z_base), (0.04, 0.44, 0.26), "raf_grey_green", bevel=0.004)
    inward = -1.0 if x_side > 0.0 else 1.0
    for idx, dy in enumerate((-0.14, 0.0, 0.14)):
        px = x_side + inward * 0.036
        mb.cyl((px, y_base + dy, z_base), (px + inward * 0.034, y_base + dy, z_base), 0.105, 0.102, "gunmetal_parkerized", segs=20)
        mb.cyl((px + inward * 0.034, y_base + dy, z_base), (px + inward * 0.048, y_base + dy, z_base), 0.028, 0.025, "steel_machined", segs=12)
        if idx == 0:
            mb.box((x_side + inward * 0.02, y_base, z_base - 0.115), (0.07, 0.42, 0.018), "steel_machined")


def _build_halifax_nose_vickers(col: bpy.types.Collection) -> None:
    """Series IA blown Perspex nose bay + flexible .303 Vickers K w/ animated 97-rd pan drum."""
    h = create_station_hierarchy("nose", body_to_blender(NOSE_PIVOT_BODY), col, start_az_deg=0.0, start_el_deg=0.0)
    w = build_weapon_vickers_k("nose", h["pitch"], col, barrel_length=0.55)
    build_sight_ring_and_bead("nose", h["pitch"], col, sight_origin=w["recommended_sight_origin"])
    create_empty("EyeTrack_nose", w["recommended_eye_track"], h["pitch"], col, display_size=0.09)

    eye_ref = w["recommended_eye_track"]
    mb = MeshBuilder(default_double_sided=True)
    # Series IA frameless-style blown Perspex nose cone around pivot (Bl Y = 7.64, Z = -0.25)
    # Extends from mounting collar at y = -0.10 to blown nose tip at y = +0.55 (Bl Y = 8.19)
    nose_stations = ((-0.12, 0.56, 0.52), (0.08, 0.52, 0.48), (0.30, 0.40, 0.37), (0.48, 0.24, 0.23), (0.55, 0.06, 0.06))
    rings = [
        [(rx * math.cos(math.tau * k / 24), yy, rz * math.sin(math.tau * k / 24) - 0.04) for k in range(24)]
        for yy, rx, rz in nose_stations
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    # Slim longitudinal moulding seams (authentic blown Halifax nose — never a heavy cage!)
    for a_deg in (-90.0, 90.0):
        a = math.radians(a_deg)
        pts = [(rx * 0.98 * math.sin(a), yy, rz * 0.98 * math.cos(a) - 0.04) for yy, rx, rz in nose_stations[:-1]]
        mb.tube(pts, 0.008, "raf_grey_green", segs=6)
    # Structural mounting collar ring & aft nose compartment walls (behind eye!)
    mb.ring((0.0, -0.11, -0.04), (0.0, 1.0, 0.0), 0.56, 0.020, "raf_grey_green", segs=24, tube_segs=8)
    aft_rings = [
        [(0.57 * math.cos(math.tau * k / 20), yy, 0.54 * math.sin(math.tau * k / 20) - 0.04) for k in range(20)]
        for yy in (-0.62, -0.10)
    ]
    mb.inward_shell(aft_rings, "raf_grey_green", eye_ref, closed_ring=True, cap_lo=True)
    # Open hollow ball-socket bezel collar around the Vickers K gun barrel (strictly off bore axis!)
    mb.ring((0.0, 0.42, 0.005), (0.0, 1.0, 0.0), 0.095, 0.014, "gunmetal_parkerized", segs=20, tube_segs=8)
    # Lower floor, prone pad visible beneath gunner's knees & spare 97-rd pan drum rack on starboard wall
    mb.box((0.0, -0.26, -0.52), (0.86, 0.72, 0.032), "raf_grey_green", bevel=0.004)
    mb.box((0.0, -0.34, -0.46), (0.42, 0.48, 0.065), "leather_brown", bevel=0.010)
    _add_spare_vickers_pans(mb, 0.49, -0.28, -0.18)
    # Port intercom & oxygen box
    mb.box((-0.48, -0.26, -0.16), (0.08, 0.24, 0.16), "rlm66_dark_grey", bevel=0.004)
    bay = mb.finish("BayInterior_nose_HalifaxPerspex", h["root"], col, eye_ref=eye_ref)
    ensure_inward_normals(bay, eye_ref)


def _add_bp_type_a_dorsal_details(h: dict, col: bpy.types.Collection) -> None:
    """Boulton Paul Type A Mk VIII single-column control handle, motor/pump & 600-rpg bins."""
    # Fixed turret base interrupter ring on root
    ring_mb = MeshBuilder(default_double_sided=True)
    ring_mb.ring((0.0, 0.0, -0.075), (0.0, 0.0, 1.0), 0.52, 0.022, "raf_grey_green", segs=26, tube_segs=8)
    ring_mb.ring((0.0, 0.0, -0.052), (0.0, 0.0, 1.0), 0.50, 0.009, "brass_casings", segs=26, tube_segs=6)
    ring_mb.finish("TurretRing_dorsal_BPTypeA", h["root"], col)

    # Rotating Boulton Paul single-column electro-hydraulic handle, electric pump & base ammo bins
    # The eye swings with the guns: what stands on the centre line must swing too, or it closes the view.
    swing = MeshBuilder(default_double_sided=True)
    swing.cyl((0.0, -0.16, -0.46), (0.0, -0.19, -0.12), 0.028, 0.022, "gunmetal_parkerized", segs=12)
    swing.box((0.0, -0.19, -0.10), (0.11, 0.05, 0.075), "rubber_grip", bevel=0.006)
    swing.box((0.0, -0.16, -0.09), (0.032, 0.022, 0.024), "brass_casings", bevel=0.002)
    swing.finish("TurretControls_dorsal_BPTypeA", h["pitch"], col)
    mb = MeshBuilder(default_double_sided=True)
    # Self-contained Boulton Paul electric motor & hydraulic pump generator under gunner seat
    mb.cyl((0.28, -0.22, -0.42), (0.28, -0.22, -0.24), 0.085, 0.085, "gunmetal_blued", segs=16)
    mb.cyl((-0.28, -0.22, -0.42), (-0.28, -0.22, -0.28), 0.068, 0.068, "aluminum_bare", segs=14)
    # 600-rpg turret base ammo bins & olive canvas spent-case chutes
    for sx in (-1.0, 1.0):
        mb.box((sx * 0.36, -0.04, -0.28), (0.14, 0.34, 0.24), "raf_grey_green", bevel=0.005)
        mb.box((sx * 0.24, 0.02, -0.24), (0.09, 0.14, 0.22), "canvas_olive", bevel=0.006)
    mb.finish("Details_dorsal_BPTypeA", h["yaw"], col)


def _add_bp_type_e_tail_details(h: dict, col: bpy.types.Collection) -> None:
    """Boulton Paul Type E quad tail turret: armour plate, sliding doors & port-fuselage ammo chutes."""
    mb = MeshBuilder(default_double_sided=True)
    # Frontal steel armour shield (strictly below sightline) & central BP control column
    mb.box((0.0, 0.14, -0.24), (0.40, 0.020, 0.28), "gunmetal_parkerized", bevel=0.004)
    # The eye swings with the guns: what stands on the centre line must swing too, or it closes the view.
    swing = MeshBuilder(default_double_sided=True)
    swing.cyl((0.0, -0.16, -0.46), (0.0, -0.19, -0.10), 0.026, 0.022, "gunmetal_parkerized", segs=12)
    swing.box((0.0, -0.19, -0.085), (0.10, 0.048, 0.070), "rubber_grip", bevel=0.005)
    swing.finish("TurretControls_tail_BPTypeE", h["pitch"], col)
    # Adjustable mounting arm cleanly bracing underside of Mk III reflector sight cradle (never poking out left!)
    mb.cyl((0.0, 0.13, -0.14), (0.0, 0.08, -0.04), 0.011, 0.011, "steel_machined", segs=8)
    # Forward port-fuselage 2,500-rpg feed-assisted ammo tracks entering turret ring
    for sx in (-1.0, 1.0):
        for off_x, off_z in ((0.29, -0.16), (0.37, -0.22)):
            pts = [
                (sx * off_x, -0.48, -0.40),
                (sx * (off_x + 0.05), -0.28, -0.34),
                (sx * (off_x + 0.05), -0.10, off_z),
                (sx * off_x, 0.02, off_z + 0.10),
            ]
            mb.tube(pts, 0.016, "steel_machined", segs=8)
            mb.brass_belt(pts[1:], cart_len=0.064, cart_r=0.0045, count=4)
    # Twin sliding rear access doors & heated suit control box
    for sx in (-1.0, 1.0):
        mb.box((sx * 0.22, -0.51, -0.04), (0.20, 0.018, 0.56), "raf_grey_green", bevel=0.003)
        mb.quad_face(
            [(sx * 0.14, -0.495, -0.20), (sx * 0.28, -0.495, -0.20),
             (sx * 0.28, -0.495, 0.20), (sx * 0.14, -0.495, 0.20)],
            "perspex_clear", double_sided=True,
        )
    mb.box((0.40, -0.18, -0.14), (0.045, 0.14, 0.12), "rlm66_dark_grey", bevel=0.003)
    mb.cyl((0.375, -0.16, -0.11), (0.36, -0.16, -0.11), 0.009, 0.009, "warning_lamp_red", segs=10)
    mb.finish("Details_tail_BPTypeE", h["yaw"], col)


def _build_halifax_bombardier(col: bpy.types.Collection) -> None:
    """Unobstructed prone Series IA blown Perspex nose compartment + RAF Mk XIV bombsight."""
    eye_bl = Vector(body_to_blender(BOMB_EYE_BODY))         # (0.0, 7.45, -0.42)
    look_bl = Vector(body_to_blender(BOMB_LOOK_BODY)).normalized()  # (0.0, 0.731, -0.682)

    root_bl = Vector((0.0, 7.56, -0.48))
    root = create_empty("Station_bombardier_Root", tuple(root_bl), None, col, display_size=0.14)
    eye_loc = eye_bl - root_bl  # (0.0, -0.11, +0.06)

    # 1. Series IA blown Perspex nose shell matching Halifax exterior s = 0.01..1.02 (Bl Y = 7.18..8.19)
    bay_mb = MeshBuilder(default_double_sided=True)
    nose_stations = ((-0.04, 0.56, 0.52), (0.16, 0.52, 0.48), (0.38, 0.39, 0.37), (0.54, 0.23, 0.22), (0.62, 0.06, 0.06))
    rings = [
        [(rx * math.cos(math.tau * k / 24), yy, rz * math.sin(math.tau * k / 24) + 0.04) for k in range(24)]
        for yy, rx, rz in nose_stations
    ]
    bay_mb.inward_shell(rings, "perspex_clear", tuple(eye_loc), closed_ring=True, cap_hi=True)
    # Slim blown Perspex seam ribs + structural collar ring + aft tunnel
    for a_deg in (-90.0, 90.0):
        a = math.radians(a_deg)
        pts = [(rx * 0.98 * math.sin(a), yy, rz * 0.98 * math.cos(a) + 0.04) for yy, rx, rz in nose_stations[:-1]]
        bay_mb.tube(pts, 0.008, "raf_grey_green", segs=6)
    bay_mb.ring((0.0, -0.04, 0.04), (0.0, 1.0, 0.0), 0.56, 0.020, "raf_grey_green", segs=24, tube_segs=8)
    aft_rings = [
        [(0.57 * math.cos(math.tau * k / 20), yy, 0.54 * math.sin(math.tau * k / 20) + 0.04) for k in range(20)]
        for yy in (-0.58, -0.03)
    ]
    bay_mb.inward_shell(aft_rings, "raf_grey_green", tuple(eye_loc), closed_ring=True, cap_lo=True)
    bay_mb.box((0.0, -0.22, -0.44), (0.86, 0.72, 0.032), "raf_grey_green", bevel=0.004)
    bay_mb.box((0.0, -0.30, -0.38), (0.44, 0.56, 0.068), "leather_brown", bevel=0.012)
    _add_spare_vickers_pans(bay_mb, 0.49, -0.22, -0.06)
    bay = bay_mb.finish("BayInterior_bombardier_HalifaxNose", root, col, eye_ref=tuple(eye_loc))
    ensure_inward_normals(bay, tuple(eye_loc))

    # 2. 3D RAF Mk XIV vector bombsight + flat optical bezel + stowed upper Vickers K mount
    sm = MeshBuilder(default_double_sided=True)
    flat_c = eye_loc + look_bl * 0.58
    sm.ring(tuple(flat_c), tuple(look_bl), 0.21, 0.014, "gunmetal_parkerized", segs=24, tube_segs=8)
    sy = eye_loc.y + 0.32
    ray_z = eye_loc.z + (look_bl.z / look_bl.y) * (sy - eye_loc.y)
    head_z = ray_z - 0.14
    sm.box((-0.18, sy, head_z), (0.14, 0.15, 0.10), "gunmetal_blued", bevel=0.006)
    sm.cyl((-0.18, sy, head_z + 0.05), (-0.18, sy, head_z + 0.095), 0.025, 0.022, "steel_machined", segs=16)
    sm.box((-0.44, -0.04, -0.14), (0.12, 0.28, 0.16), "raf_grey_green", bevel=0.005)
    sm.cyl((-0.37, 0.00, -0.10), (-0.34, 0.00, -0.10), 0.020, 0.020, "brass_casings", segs=12)
    sm.box((0.40, -0.04, -0.24), (0.10, 0.24, 0.14), "rlm66_dark_grey", bevel=0.004)
    sm.cyl((0.34, 0.02, -0.20), (0.32, 0.02, -0.20), 0.010, 0.010, "warning_lamp_red", segs=10)
    # Stowed overhead Vickers K ball-socket bracket & pan silhouette strictly above bombardier eye (+0.26 m)
    sm.ring((0.0, 0.50, 0.28), (0.0, 1.0, 0.0), 0.075, 0.012, "gunmetal_parkerized", segs=16, tube_segs=6)
    sm.cyl((0.0, 0.12, 0.28), (0.0, 0.48, 0.28), 0.026, 0.022, "gunmetal_blued", segs=10)
    sm.cyl((0.0, 0.24, 0.31), (0.0, 0.24, 0.35), 0.105, 0.102, "gunmetal_parkerized", segs=18)
    sm.finish("Bombsight_bombardier_RafMk14", root, col)

    look_rot = _dir_to_euler_bl(tuple(look_bl))
    create_empty("EyeTrack_bombardier", tuple(eye_loc), root, col, rotation_euler=look_rot, display_size=0.09)
    create_empty("EyeAds_bombardier", tuple(eye_loc + look_bl * 0.20), root, col, rotation_euler=look_rot, display_size=0.07)


def build_all() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("HalifaxStations")
    bpy.context.scene.collection.children.link(col)

    # 1. Series IA Nose Vickers K (1x .303, 97-rd animated top pan drum)
    _build_halifax_nose_vickers(col)

    # 2. Boulton Paul Type A Mk VIII Dorsal Turret (4x .303, starts aft 180 deg / +10 deg)
    h_dor = create_station_hierarchy("dorsal", body_to_blender(DORSAL_PIVOT_BODY), col, start_az_deg=180.0, start_el_deg=10.0)
    w_dor = build_weapon_browning303_quad("dorsal", h_dor["pitch"], col, inner_spacing=0.62, outer_spacing=0.78, barrel_length=0.81)
    build_sight_reflector_fixed("dorsal", h_dor["pitch"], col, variant="mk2_raf", sight_origin=w_dor["recommended_sight_origin"])
    create_empty("EyeTrack_dorsal", w_dor["recommended_eye_track"], h_dor["pitch"], col, display_size=0.09)
    enc_dor = build_turret_bp_quad("dorsal", h_dor["yaw"], col, seat_parent=h_dor["pitch"], paint="raf_grey_green")
    ensure_inward_normals(enc_dor, w_dor["recommended_eye_track"])
    _add_bp_type_a_dorsal_details(h_dor, col)

    # 3. Boulton Paul Type E Tail Turret (4x .303, clear night-ops slot, sliding doors)
    h_tail = create_station_hierarchy("tail", body_to_blender(TAIL_PIVOT_BODY), col, start_az_deg=180.0, start_el_deg=0.0)
    w_tail = build_weapon_browning303_quad("tail", h_tail["pitch"], col, inner_spacing=0.60, outer_spacing=0.74, barrel_length=0.70)
    build_sight_reflector_fixed("tail", h_tail["pitch"], col, variant="mk3_raf", sight_origin=w_tail["recommended_sight_origin"])
    create_empty("EyeTrack_tail", w_tail["recommended_eye_track"], h_tail["pitch"], col, display_size=0.09)
    enc_tail = _build_powered_cupola(
        "TurretInterior_tail_BPTypeE", h_tail["yaw"], col,
        paint="raf_grey_green", r_base=0.53, z_floor=-0.48, z_ring=-0.05, dome_h=0.49,
        rib_angles_deg=(-135, -78, -30, 30, 78, 135), eye_ref=w_tail["recommended_eye_track"],
        open_front_half_deg=20.0, seat_parent=h_tail["pitch"], armor_back=True, glazed_sill_half_deg=60.0,
    )
    ensure_inward_normals(enc_tail, w_tail["recommended_eye_track"])
    _add_bp_type_e_tail_details(h_tail, col)

    # 4. Prone Bomb Aimer Series IA Nose Blister (RAF Mk XIV)
    _build_halifax_bombardier(col)

    bpy.context.view_layer.update()
    export_stations_glb(OUT_GLB, list(col.objects))

    tris = 0
    for obj in col.objects:
        if obj.type == "MESH":
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            tris += sum(max(0, len(f.verts) - 2) for f in bm.faces)
            bm.free()
    size_kb = OUT_GLB.stat().st_size / 1024.0
    print(f"[halifax-b3] wrote {OUT_GLB} ({tris:,} tris, {size_kb:.1f} KB, {len(col.objects)} objects)")


if __name__ == "__main__":
    build_all()
