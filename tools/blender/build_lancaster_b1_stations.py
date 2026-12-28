"""Build Avro Lancaster B Mk I first-person non-pilot crew stations (Spec 0101 / ADR-0052).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015).
See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/lancaster-b1/model/lancaster-b1_stations.glb`
containing 4 hero first-person stations anchored to exact aircraft coordinates
(Blender frame: +X starboard, +Y nose, +Z up, metres, origin at CoG):
  1. `nose`       — Frazer-Nash FN.5 twin .303 nose cupola (armrest 1000-rpg
                    boxes, hinged floor hatch above bomb aimer, Mk II reflector).
  2. `mid_upper`  — Frazer-Nash FN.50 twin .303 dorsal cupola (mechanical
                    fire-interrupter cam track, hydraulic column, Mk III).
  3. `tail`       — Frazer-Nash FN.20 quad .303 tail cupola (Bomber Command
                    removed central Perspex night-ops panel, 9 mm frontal
                    armour, curved servo steel ammo tracks, sliding rear doors).
  4. `bombardier` — Unobstructed lower blown Perspex prone nose blister with
                    flat oval optical aiming panel and 3D RAF Mk XIV / SABS
                    bombsight head.

Run:
    flock /tmp/iron-skies-blender.lock blender --background \\
        --python tools/blender/build_lancaster_b1_stations.py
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
    _dir_to_euler_bl,
    body_to_blender,
    build_sight_reflector_fixed,
    build_turret_fn20_quad,
    build_turret_fn_twin,
    build_weapon_browning303_quad,
    build_weapon_browning303_twin,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/lancaster-b1/model/lancaster-b1_stations.glb"

# Authoritative body-frame coordinates (gunners.json & bombing.json)
NOSE_PIVOT_BODY = (6.37, 0.0, -0.38)
MID_UPPER_PIVOT_BODY = (-6.57, 0.0, -1.62)
TAIL_PIVOT_BODY = (-13.33, 0.0, -0.46)
BOMB_EYE_BODY = (6.62, 0.0, 0.46)
BOMB_LOOK_BODY = (0.74, 0.0, 0.67)
BOMB_OPTICAL_BODY = (7.03, 0.0, 0.68)


def _add_fn5_nose_details(h: dict, col: bpy.types.Collection) -> None:
    """FN.5 armrest 1000-rpg ammo boxes, hinged floor hatch above bomb aimer & hydraulic manifold."""
    mb = MeshBuilder(default_double_sided=True)
    # Twin 1,000-round armrest ammunition boxes flanking gunner's elbows
    for sx in (-1.0, 1.0):
        mb.box((sx * 0.33, -0.07, -0.18), (0.14, 0.34, 0.22), "raf_grey_green", bevel=0.005)
        mb.box((sx * 0.33, -0.07, -0.065), (0.148, 0.35, 0.016), "aluminum_bare", bevel=0.003)
        mb.tube(
            [(sx * 0.27, 0.02, -0.08), (sx * 0.23, 0.06, -0.02), (sx * 0.19, 0.04, 0.00)],
            0.018, "steel_machined", segs=8,
        )
    # Hinged circular access floor hatch above the prone bomb aimer blister
    mb.cyl((0.0, -0.06, -0.455), (0.0, -0.06, -0.435), 0.24, 0.24, "raf_grey_green", segs=20)
    mb.ring((0.0, -0.06, -0.433), (0.0, 0.0, 1.0), 0.24, 0.012, "steel_machined", segs=20, tube_segs=6)
    mb.box((0.0, 0.16, -0.43), (0.09, 0.03, 0.018), "brass_casings", bevel=0.002)
    # Port hydraulic 285 psi manifold & starboard oxygen/intercom panel
    mb.cyl((-0.38, -0.18, -0.26), (-0.38, -0.18, -0.08), 0.036, 0.036, "gunmetal_parkerized", segs=12)
    mb.cyl((-0.35, -0.16, -0.12), (-0.32, -0.16, -0.12), 0.024, 0.024, "brass_casings", segs=12)
    mb.box((0.39, -0.20, -0.14), (0.04, 0.14, 0.11), "rlm66_dark_grey", bevel=0.003)
    mb.cyl((0.37, -0.20, -0.12), (0.36, -0.20, -0.12), 0.009, 0.009, "warning_lamp_red", segs=10)
    mb.finish("Details_nose_FN5", h["yaw"], col)


def _add_fn50_mid_upper_details(h: dict, col: bpy.types.Collection) -> None:
    """FN.50 mechanical cam fire-interrupter rim, turret well ring & hydraulic pedestal."""
    # Fixed mechanical cam fire-interrupter rim on Station root (aircraft frame!)
    cam = MeshBuilder(default_double_sided=True)
    n_seg = 48
    pts = []
    for k in range(n_seg):
        az_deg = (360.0 * k) / n_seg
        a = math.radians(az_deg)
        # Raised profile cam lobes at cockpit (0 deg) and twin oval fins (133 & 227 deg)
        lobe = 0.0
        for center_az, width_deg, height_m in ((0.0, 18.0, 0.045), (133.0, 20.0, 0.055), (227.0, 20.0, 0.055)):
            d = abs(((az_deg - center_az + 180.0) % 360.0) - 180.0)
            if d < width_deg:
                lobe = max(lobe, height_m * (0.5 * (1.0 + math.cos(math.pi * d / width_deg))))
        pts.append((0.465 * math.sin(a), 0.465 * math.cos(a), -0.055 + lobe))
    cam.tube(pts, 0.011, "brass_casings", segs=6, closed=True)
    cam.ring((0.0, 0.0, -0.09), (0.0, 0.0, 1.0), 0.485, 0.020, "raf_grey_green", segs=28, tube_segs=8)
    cam.finish("InterrupterCam_mid_upper_FN50", h["root"], col)

    # Rotating hydraulic control pedestal, ammo feed boxes & web sling seat
    # The eye swings with the guns: what stands on the centre line must swing too, or it closes the view.
    swing = MeshBuilder(default_double_sided=True)
    swing.cyl((0.0, -0.12, -0.45), (0.0, -0.12, -0.18), 0.042, 0.036, "gunmetal_parkerized", segs=14)
    swing.box((0.0, -0.26, -0.34), (0.36, 0.22, 0.028), "canvas_olive", bevel=0.005)
    swing.finish("TurretControls_mid_upper_FN50", h["pitch"], col)
    mb = MeshBuilder(default_double_sided=True)
    for sx in (-1.0, 1.0):
        mb.box((sx * 0.34, -0.06, -0.22), (0.13, 0.30, 0.20), "raf_grey_green", bevel=0.004)
        mb.cyl((sx * 0.22, -0.04, -0.42), (sx * 0.22, -0.04, -0.16), 0.032, 0.032, "canvas_olive", segs=10)
    mb.cyl((0.36, -0.24, -0.42), (0.36, -0.24, -0.10), 0.042, 0.042, "gunmetal_blued", segs=12)
    mb.finish("Details_mid_upper_FN50", h["yaw"], col)


def _add_fn20_tail_details(h: dict, col: bpy.types.Collection) -> None:
    """FN.20 9 mm frontal armour, curved servo steel ammo tracks & twin sliding rear doors."""
    mb = MeshBuilder(default_double_sided=True)
    # 9 mm frontal steel armour plate tucked strictly below sightline (eye_z ~ +0.15)
    mb.box((0.0, 0.16, -0.24), (0.36, 0.020, 0.28), "gunmetal_parkerized", bevel=0.004)
    mb.box((0.0, 0.145, -0.10), (0.38, 0.028, 0.028), "raf_grey_green", bevel=0.003)
    # Curved flexible steel servo-fed ammunition tracks entering rotary turret joints (4 tracks)
    for sx in (-1.0, 1.0):
        for offset_x, offset_z in ((0.22, -0.16), (0.31, -0.22)):
            track_pts = [
                (sx * offset_x, -0.50, -0.42),
                (sx * (offset_x + 0.07), -0.34, -0.38),
                (sx * (offset_x + 0.09), -0.16, offset_z - 0.06),
                (sx * offset_x, -0.02, offset_z + 0.08),
            ]
            mb.tube(track_pts, 0.017, "steel_machined", segs=8)
            mb.brass_belt(track_pts[1:], cart_len=0.064, cart_r=0.0045, count=5)
    # Twin sliding Perspex rear access doors closing off the unheated tail cupola
    for sx in (-1.0, 1.0):
        mb.box((sx * 0.22, -0.52, -0.04), (0.20, 0.018, 0.56), "raf_grey_green", bevel=0.003)
        mb.quad_face(
            [(sx * 0.14, -0.505, -0.22), (sx * 0.28, -0.505, -0.22),
             (sx * 0.28, -0.505, 0.20), (sx * 0.14, -0.505, 0.20)],
            "perspex_clear", double_sided=True,
        )
        mb.cyl((sx * 0.13, -0.49, 0.02), (sx * 0.13, -0.49, 0.12), 0.008, 0.008, "brass_casings", segs=8)
    # Heated flying-suit rheostat & intercom box on starboard sidewall
    mb.box((0.40, -0.18, -0.12), (0.045, 0.14, 0.13), "rlm66_dark_grey", bevel=0.003)
    mb.cyl((0.375, -0.18, -0.09), (0.355, -0.18, -0.09), 0.016, 0.016, "brass_casings", segs=12)
    mb.cyl((0.375, -0.14, -0.09), (0.365, -0.14, -0.09), 0.008, 0.008, "warning_lamp_red", segs=10)
    mb.finish("Details_tail_FN20", h["yaw"], col)


def _build_lancaster_bombardier(col: bpy.types.Collection) -> dict:
    """Unobstructed blown Perspex lower nose blister + flat optical pane + RAF Mk XIV/SABS."""
    eye_bl = Vector(body_to_blender(BOMB_EYE_BODY))         # (0.0, 6.45, -0.78)
    opt_bl = Vector(body_to_blender(BOMB_OPTICAL_BODY))     # (0.0, 7.01, -1.04)
    look_bl = Vector(body_to_blender(BOMB_LOOK_BODY)).normalized()  # (0.0, 0.741, -0.671)

    # Anchor root at the lower nose blister base center (Bl Y = 6.64, Z = -0.46)
    root_bl = Vector((0.0, 6.64, -0.46))
    root = create_empty("Station_bombardier_Root", tuple(root_bl), None, col, display_size=0.14)

    eye_loc = eye_bl - root_bl        # (0.0, -0.02, 0.0)
    opt_loc = opt_bl - root_bl        # (0.0, 0.39, -0.22)

    # 1. Blown hemispherical Perspex nose blister shell matching Lancaster s=0.02..0.55
    bay_mb = MeshBuilder(default_double_sided=True)
    blister_rings = []
    for i in range(9):
        phi = (math.pi * 0.5) * i / 8.0
        cp, sp = math.cos(phi), math.sin(phi)
        yy = 0.01 + 0.52 * (sp ** 0.82)
        rx = max(0.025, 0.48 * (cp ** 0.86))
        rz = max(0.025, 0.43 * (cp ** 0.86))
        zz = 0.0 + 0.10 * (sp ** 1.25)
        blister_rings.append([(rx * math.cos(math.tau * k / 24), yy, zz + rz * math.sin(math.tau * k / 24)) for k in range(24)])
    bay_mb.inward_shell(blister_rings, "perspex_clear", tuple(eye_loc), closed_ring=True, cap_hi=True)

    # Rear enclosing nose tunnel from y = -0.92 to 0.02 (strictly aft of blister collar!)
    tunnel_rings = [
        [(0.48 * math.cos(math.tau * k / 20), y_t, 0.43 * math.sin(math.tau * k / 20)) for k in range(20)]
        for y_t in (-0.92, 0.02)
    ]
    bay_mb.inward_shell(tunnel_rings, "raf_grey_green", tuple(eye_loc), closed_ring=True, cap_lo=True)
    # Mounting collar ring & slim top dividing deck (clean underside of FN.5 well at z = +0.43)
    bay_mb.ring((0.0, 0.01, 0.0), (0.0, 1.0, 0.0), 0.48, 0.018, "raf_grey_green", segs=24, tube_segs=8)
    bay_mb.box((0.0, -0.30, 0.43), (0.88, 0.86, 0.032), "raf_grey_green", bevel=0.004)
    # Floor & prone mattress (strictly below sightline!)
    bay_mb.box((0.0, -0.44, -0.39), (0.80, 0.92, 0.032), "raf_grey_green", bevel=0.004)
    bay_mb.box((0.0, -0.48, -0.33), (0.42, 0.66, 0.065), "leather_brown", bevel=0.012)
    bay_obj = bay_mb.finish("BayInterior_bombardier_LancasterNose", root, col, eye_ref=tuple(eye_loc))
    ensure_inward_normals(bay_obj, tuple(eye_loc))

    # 2. RAF Mk XIV / SABS Mk II bombsight head, computer box, bomb selector & oval optical bezel
    # Compute exact downward ray Z at y_sight so every opaque sight piece sits >= 9 cm below ray!
    sm = MeshBuilder(default_double_sided=True)
    # Optical aiming window oval bezel centered on the exact look ray at distance 0.48 m
    flat_c = eye_loc + look_bl * 0.48
    sm.ring(tuple(flat_c), tuple(look_bl), 0.17, 0.012, "gunmetal_parkerized", segs=24, tube_segs=8)
    # RAF Mk XIV vector sight optical head & SABS Mk II mounting bracket tucked port-low of center ray
    sy = eye_loc.y + 0.28
    ray_z_at_sy = eye_loc.z + (look_bl.z / look_bl.y) * (sy - eye_loc.y)
    head_z = ray_z_at_sy - 0.13
    sm.box((-0.17, sy, head_z), (0.12, 0.14, 0.09), "gunmetal_blued", bevel=0.006)
    sm.cyl((-0.17, sy, head_z + 0.045), (-0.17, sy, head_z + 0.085), 0.024, 0.020, "steel_machined", segs=16)
    sm.cyl((-0.11, sy, head_z), (-0.08, sy, head_z), 0.020, 0.020, "brass_casings", segs=14)
    # Port Mk XIV computer unit & starboard bomb distributor / 16-switch selector panel
    sm.box((-0.38, -0.22, -0.18), (0.12, 0.28, 0.16), "raf_grey_green", bevel=0.005)
    for ky in (-0.30, -0.22, -0.14):
        sm.cyl((-0.31, ky, -0.15), (-0.28, ky, -0.15), 0.016, 0.016, "brass_casings", segs=12)
    sm.box((0.38, -0.22, -0.18), (0.12, 0.30, 0.16), "rlm66_dark_grey", bevel=0.005)
    sm.cyl((0.31, -0.12, -0.15), (0.29, -0.12, -0.15), 0.010, 0.010, "warning_lamp_red", segs=10)
    sm.box((0.32, -0.28, -0.16), (0.022, 0.11, 0.020), "brass_casings", bevel=0.002)
    # SABS Mk II secondary stabilised mounting rail stowed starboard-aft
    sm.cyl((0.26, -0.38, -0.32), (0.26, -0.08, -0.32), 0.012, 0.012, "steel_machined", segs=10)
    sight_obj = sm.finish("Bombsight_bombardier_RafMk14_Sabs", root, col)

    look_rot = _dir_to_euler_bl(tuple(look_bl))
    eye_track = create_empty("EyeTrack_bombardier", tuple(eye_loc), root, col, rotation_euler=look_rot, display_size=0.09)
    eye_ads = create_empty("EyeAds_bombardier", tuple(eye_loc + look_bl * 0.22), root, col, rotation_euler=look_rot, display_size=0.07)
    return {"root": root, "bay": bay_obj, "sight": sight_obj, "eye_track": eye_track, "eye_ads": eye_ads}


def build_all() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("LancasterStations")
    bpy.context.scene.collection.children.link(col)

    # 1. FN.5 Nose Turret (2x .303)
    h_nose = create_station_hierarchy("nose", body_to_blender(NOSE_PIVOT_BODY), col, start_az_deg=0.0, start_el_deg=0.0)
    w_nose = build_weapon_browning303_twin("nose", h_nose["pitch"], col, barrel_spacing=0.32, barrel_length=0.79)
    build_sight_reflector_fixed("nose", h_nose["pitch"], col, variant="mk2_raf", sight_origin=w_nose["recommended_sight_origin"])
    create_empty("EyeTrack_nose", w_nose["recommended_eye_track"], h_nose["pitch"], col, display_size=0.09)
    enc_nose = build_turret_fn_twin("nose", h_nose["yaw"], col, seat_parent=h_nose["pitch"], glazed_sill_half_deg=60.0)
    ensure_inward_normals(enc_nose, w_nose["recommended_eye_track"])
    _add_fn5_nose_details(h_nose, col)

    # 2. FN.50 Mid-Upper Turret (2x .303, starts aft 180 deg / +10 deg clearing cockpit & fins)
    h_mid = create_station_hierarchy("mid_upper", body_to_blender(MID_UPPER_PIVOT_BODY), col, start_az_deg=180.0, start_el_deg=10.0)
    w_mid = build_weapon_browning303_twin("mid_upper", h_mid["pitch"], col, barrel_spacing=0.34, barrel_length=1.09)
    build_sight_reflector_fixed("mid_upper", h_mid["pitch"], col, variant="mk3_raf", sight_origin=w_mid["recommended_sight_origin"])
    create_empty("EyeTrack_mid_upper", w_mid["recommended_eye_track"], h_mid["pitch"], col, display_size=0.09)
    enc_mid = build_turret_fn_twin("mid_upper", h_mid["yaw"], col, seat_parent=h_mid["pitch"])
    ensure_inward_normals(enc_mid, w_mid["recommended_eye_track"])
    _add_fn50_mid_upper_details(h_mid, col)

    # 3. FN.20 Tail Turret (4x .303, night-ops cut-out viewing slot & curved servo ammo tracks)
    h_tail = create_station_hierarchy("tail", body_to_blender(TAIL_PIVOT_BODY), col, start_az_deg=180.0, start_el_deg=0.0)
    w_tail = build_weapon_browning303_quad("tail", h_tail["pitch"], col, inner_spacing=0.36, outer_spacing=0.60, barrel_length=0.66)
    build_sight_reflector_fixed("tail", h_tail["pitch"], col, variant="mk3_raf", sight_origin=w_tail["recommended_sight_origin"])
    create_empty("EyeTrack_tail", w_tail["recommended_eye_track"], h_tail["pitch"], col, display_size=0.09)
    enc_tail = build_turret_fn20_quad("tail", h_tail["yaw"], col, seat_parent=h_tail["pitch"], paint="raf_grey_green", night_ops_cutout=True)
    ensure_inward_normals(enc_tail, w_tail["recommended_eye_track"])
    _add_fn20_tail_details(h_tail, col)

    # 4. Prone Bomb Aimer Nose Blister (RAF Mk XIV / SABS Mk II)
    _build_lancaster_bombardier(col)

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
    print(f"[lancaster-b1] wrote {OUT_GLB} ({tris:,} tris, {size_kb:.1f} KB, {len(col.objects)} objects)")


if __name__ == "__main__":
    build_all()
