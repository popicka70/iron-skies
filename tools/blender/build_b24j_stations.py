"""Build high-detail PBR first-person crew & gunner stations for Consolidated B-24J (Spec 0097).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials via `gunner_station_kit.py`
(Protected ADR-0015; zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/b24j/model/b24j_stations.glb` containing all
7 non-pilot playable stations matching ADR-0048 & Spec 0097:
  1. `bombardier` — Enclosed under-turret chin bay (A-6B bearing ring overhead + Norden M-9)
  2. `nose`       — Consolidated A-6B / A-15 hydraulic nose turret w/ twin .50 M2 & N-6A sight
  3. `top`        — Martin 250CE-13 (Type A-3D) 'high-hat' upper turret w/ N-6 reflector sight
  4. `ball`       — Retractable Sperry Type A-13 44-in cast ball turret w/ Sperry K-4 gyro sight
  5. `waist_l`    — Staggered aft port K-6 waist bay (slab-sided bare Alclad + Zinc Chromate)
  6. `waist_r`    — Staggered forward starboard K-6 waist bay (radio operator)
  7. `tail`       — Consolidated A-6B hydraulic tail turret w/ twin .50 M2 & N-6A/N-8 sight

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_b24j_stations.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gunner_station_kit as kit  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game" / "assets" / "aircraft" / "b24j" / "model" / "b24j_stations.glb"


def _build_consolidated_a6b_cupola(
    station_id: str,
    parent_yaw: bpy.types.Object,
    parent_pitch: bpy.types.Object,
    col: bpy.types.Collection,
    *,
    paint: str = "ana611_interior_green",
) -> tuple[bpy.types.Object, tuple[float, float, float]]:
    """Consolidated A-6B hydraulic turret enclosure (slab/rounded Perspex, flat front armor frame,
    bi-fold rear entry doors, outboard breech troughs & central hydraulic control column).
    """
    eye_ref = (0.0, -0.24, 0.15)
    r_base = 0.56
    z_floor, z_ring, dome_h = -0.46, -0.04, 0.52
    mb = kit.MeshBuilder(default_double_sided=True)

    # Lower armored steel / Interior Green rotating drum skirt
    skirt = [
        [(r_base * math.sin(2.0 * math.pi * k / 22), r_base * math.cos(2.0 * math.pi * k / 22), z)
         for k in range(22)]
        for z in (z_floor, z_ring)
    ]
    mb.inward_shell(skirt, paint, eye_ref, closed_ring=True, cap_lo=True)
    # The guns go down to -40 deg: three panels to each side are glazed, or the drum closes the view.
    for f in mb.bm.faces:
        if abs(f.normal.z) < 0.5 and abs(math.degrees(math.atan2(*f.calc_center_median().xy))) < 50.0:
            f.material_index = mb.mat_idx("perspex_clear", double_sided=True)
    for k in (-3, -1, 1, 3):
        a = 2.0 * math.pi * k / 22
        mb.tube([(r_base * 0.985 * math.sin(a), r_base * 0.985 * math.cos(a), z) for z in (z_floor, z_ring)], 0.010, paint, segs=6)
    mb.ring((0.0, 0.0, z_ring), (0.0, 0.0, 1.0), r_base - 0.016, 0.022, "steel_machined", segs=24, tube_segs=8)

    # Rounded-slab Consolidated A-6B Perspex greenhouse dome (inward normals, crystal clear front!)
    mb.inward_shell(kit._dome_rings(r_base - 0.008, z_ring, dome_h, segs=20), "perspex_clear",
                    eye_ref, closed_ring=True, cap_hi=True)

    # Flat armored front viewing frame mullions (strictly off center x=0 -> +/-28°, +/-72°, +/-138°!)
    for ang_d in (-138.0, -72.0, -28.0, 28.0, 72.0, 138.0):
        a = math.radians(ang_d)
        pts = [
            (r_base * 0.95 * math.cos(math.pi * 0.45 * t) * math.sin(a),
             r_base * 0.95 * math.cos(math.pi * 0.45 * t) * math.cos(a),
             z_ring + dome_h * math.sin(math.pi * 0.45 * t))
            for t in (0.0, 0.25, 0.50, 0.75, 1.0)
        ]
        mb.tube(pts, 0.014, paint, segs=8)
    # Upper & lower armored viewing glass header/sill bars; the sill stops short of the sightline
    for sx in (-1.0, 1.0):
        mb.cyl((sx * 0.12, 0.47, -0.02), (sx * 0.24, 0.47, -0.02), 0.014, 0.014, "gunmetal_parkerized", segs=8)
    mb.cyl((-0.22, 0.42, 0.34), (0.22, 0.42, 0.34), 0.014, 0.014, "gunmetal_parkerized", segs=8)

    # Bi-fold rear armored entry doors, padded seat, outboard ammo hoppers & hydraulic manifold
    for sx in (-0.18, 0.18):
        mb.box((sx, -r_base * 0.72, z_floor + 0.36), (0.26, 0.032, 0.56), "zinc_chromate_yellow", bevel=0.004)
    # The eye swings with the guns: seat and control column on the centre line must swing too
    swing = kit.MeshBuilder(default_double_sided=True)
    swing.box((0.0, -r_base * 0.44, z_floor + 0.14), (0.34, 0.28, 0.040), "leather_brown", bevel=0.008)
    swing.cyl((0.0, -0.10, z_floor + 0.04), (0.0, -0.14, z_ring - 0.08), 0.026, 0.022, "gunmetal_parkerized", segs=12)
    swing.finish(f"TurretSeat_{station_id}_ConsolidatedA6B", parent_pitch, col)
    for sx in (-1.0, 1.0):
        mb.box((sx * 0.42, -0.04, z_ring - 0.16), (0.12, 0.34, 0.22), "aluminum_bare", bevel=0.005)
    mb.box((-0.34, -0.22, z_floor + 0.22), (0.10, 0.16, 0.16), "rlm66_dark_grey", bevel=0.004)
    enc = mb.finish(f"TurretInterior_{station_id}_ConsolidatedA6B", parent_yaw, col, eye_ref=eye_ref)
    return enc, eye_ref


def build_bombardier(col: bpy.types.Collection) -> dict:
    """1. Enclosed under-turret B-24J bombardier chin bay (A-6B ring overhead + Norden M-9)."""
    # bombing.json eyeBody=[6.65, 0, 0.92] -> Blender (0, 6.65, -0.92)
    # lookDirBody=[0.78, 0, 0.63] -> Blender (0, 0.78, -0.63)
    root_pos = (0.0, 6.45, -1.04)
    root = kit.create_empty("Station_bombardier_Root", root_pos, None, col, display_size=0.14)
    eye_local = (0.0, 0.20, 0.12)
    look_bl = Vector((0.0, 0.78, -0.63)).normalized()

    mb = kit.MeshBuilder(default_double_sided=True)

    # Slab-sided lower nose enclosure (Zinc Chromate Yellow / ANA 611 Interior Green)
    # Floor, aft bulkhead, and solid upper/side cheek walls flanking the chin glazing
    mb.quad_face([(-0.62, -0.58, -0.46), (0.62, -0.58, -0.46),
                  (0.46, 0.62, -0.46), (-0.46, 0.62, -0.46)], "ana611_interior_green", double_sided=True)
    mb.box((0.0, -0.58, 0.06), (1.30, 0.05, 1.06), "zinc_chromate_yellow")
    mb.box((0.0, -0.55, -0.10), (0.52, 0.03, 0.66), "rlm66_dark_grey", bevel=0.004)
    # Sidewalls with recessed glazed bombardier cheek windows (`perspex_clear`)
    for sx in (-1.0, 1.0):
        wx_a, wx_f = sx * 0.62, sx * 0.46
        mb.quad_face([(wx_a, -0.58, -0.46), (wx_f, 0.62, -0.46),
                      (wx_f, 0.62, -0.16), (wx_a, -0.58, -0.16)], "zinc_chromate_yellow", double_sided=True)
        mb.quad_face([(wx_a, -0.58, 0.24), (wx_f, 0.62, 0.24),
                      (wx_f, 0.62, 0.56), (wx_a, -0.58, 0.56)], "ana611_interior_green", double_sided=True)
        mb.quad_face([(wx_a, -0.58, -0.16), (wx_f, 0.62, -0.16),
                      (wx_f, 0.62, 0.24), (wx_a, -0.58, 0.24)], "perspex_clear", double_sided=True)
        mb.tube([(wx_a, -0.56, -0.16), (wx_f, 0.60, -0.16)], 0.015, "ana611_interior_green", segs=6)
        mb.tube([(wx_a, -0.56, 0.24), (wx_f, 0.60, 0.24)], 0.015, "ana611_interior_green", segs=6)
        mb.tube([(wx_a, -0.20, -0.45), (wx_a, -0.20, 0.54)], 0.016, "zinc_chromate_yellow", segs=6)

    # Sloped chin glazing & flat forward-downward optical bomb-aiming glass (crystal clear along look_bl!)
    mb.quad_face([(-0.46, 0.62, -0.46), (0.46, 0.62, -0.46),
                  (0.46, 0.96, 0.16), (-0.46, 0.96, 0.16)], "perspex_clear", double_sided=True)
    mb.quad_face([(-0.46, 0.96, 0.16), (0.46, 0.96, 0.16),
                  (0.46, 0.72, 0.52), (-0.46, 0.72, 0.52)], "perspex_clear", double_sided=True)
    # Perimeter mullions strictly flanking the chin glass (never crossing x=0 sightline!)
    for sx in (-0.46, 0.46):
        mb.tube([(sx, 0.62, -0.46), (sx, 0.96, 0.16), (sx, 0.72, 0.52)], 0.016, "ana611_interior_green", segs=6)
    mb.cyl((-0.46, 0.62, -0.46), (0.46, 0.62, -0.46), 0.018, 0.018, "ana611_interior_green", segs=8)
    mb.cyl((-0.46, 0.72, 0.52), (0.46, 0.72, 0.52), 0.018, 0.018, "ana611_interior_green", segs=8)
    # Flat optical aiming pane frame centered on the downward sightline (hollow ring -> 0 obstruction!)
    flat_c = Vector(eye_local) + look_bl * 0.64
    mb.ring(tuple(flat_c), tuple(look_bl), 0.21, 0.014, "gunmetal_parkerized", segs=24, tube_segs=6)

    # Iconic overhead Consolidated A-6B nose turret heavy steel bearing ring & turret drum skirt!
    mb.quad_face([(-0.62, -0.58, 0.56), (0.62, -0.58, 0.56),
                  (0.46, 0.72, 0.56), (-0.46, 0.72, 0.56)], "ana611_interior_green", double_sided=True)
    mb.ring((0.0, 0.52, 0.54), (0.0, 0.0, 1.0), 0.43, 0.028, "steel_machined", segs=26, tube_segs=8)
    mb.cyl((0.0, 0.52, 0.54), (0.0, 0.52, 0.76), 0.42, 0.42, "gunmetal_parkerized", segs=24, caps=False)

    # Kneeling pad, starboard C-1 autopilot / bomb selector console, port intercom & O2 regulator
    mb.box((0.0, -0.14, -0.42), (0.46, 0.56, 0.055), "leather_brown", bevel=0.010)
    mb.box((0.40, 0.16, -0.20), (0.14, 0.36, 0.22), "rlm66_dark_grey", bevel=0.005)
    mb.cyl((0.32, 0.24, -0.14), (0.30, 0.24, -0.14), 0.011, 0.011, "warning_lamp_red", segs=10)
    mb.box((-0.40, 0.12, -0.22), (0.14, 0.32, 0.20), "ana611_interior_green", bevel=0.004)
    mb.cyl((-0.44, -0.26, -0.34), (-0.44, 0.06, -0.34), 0.064, 0.064, "zinc_chromate_yellow", segs=14)

    # Detailed Norden M-9 bombsight anchored strictly BELOW downward look_bl sightline!
    sy = eye_local[1] + 0.32
    ray_z = eye_local[2] + (look_bl.z / look_bl.y) * (sy - eye_local[1])
    sz = ray_z - 0.24  # head top sits >= 8 cm below sightline
    mb.cyl((0.0, sy, -0.45), (0.0, sy, sz + 0.03), 0.030, 0.024, "steel_machined", segs=14)
    mb.cyl((0.0, sy, sz + 0.03), (0.0, sy, sz + 0.11), 0.078, 0.068, "gunmetal_parkerized", segs=18)
    mb.box((0.0, sy + 0.01, sz + 0.14), (0.12, 0.13, 0.075), "gunmetal_blued", bevel=0.006)
    mb.cyl((0.0, sy - 0.04, sz + 0.17), (0.0, sy - 0.07, sz + 0.20), 0.020, 0.018, "rubber_grip", segs=12)
    for sx in (-0.075, 0.075):
        mb.cyl((sx, sy + 0.01, sz + 0.13), (sx * 1.32, sy + 0.01, sz + 0.13), 0.024, 0.024, "brass_casings", segs=14)

    enc = mb.finish("BayInterior_bombardier_ChinBay", root, col, eye_ref=eye_local)
    rot = kit._dir_to_euler_bl(look_bl)
    eye_tr = kit.create_empty("EyeTrack_bombardier", eye_local, root, col, rotation_euler=rot, display_size=0.09)
    eye_ads = kit.create_empty(
        "EyeAds_bombardier", tuple(Vector(eye_local) + look_bl * 0.22), root, col,
        rotation_euler=rot, display_size=0.07,
    )
    return {"id": "bombardier", "root": root, "eye_track": eye_tr, "eye_ads": eye_ads, "enc": (enc, eye_local)}


def build_nose(col: bpy.types.Collection) -> dict:
    """2. Consolidated A-6B hydraulic nose turret w/ wide twin .50 M2 & N-6A reflector."""
    pivot_bl = kit.body_to_blender((7.18, 0.0, 0.14))
    h = kit.create_station_hierarchy("nose", pivot_bl, col, start_az_deg=0.0, start_el_deg=0.0)
    enc, eye_ref = _build_consolidated_a6b_cupola("nose", h["yaw"], h["pitch"], col, paint="ana611_interior_green")
    w = kit.build_weapon_m2_50_twin("nose", h["pitch"], col, barrel_spacing=0.556, barrel_length=0.68)
    sight = kit.build_sight_reflector_fixed(
        "nose", h["pitch"], col, variant="n6a", sight_origin=w["recommended_sight_origin"], eye_offset_y=-0.24,
    )
    eye_tr = kit.create_empty("EyeTrack_nose", (0.0, -0.36, 0.145), h["pitch"], col, display_size=0.09)
    return {"id": "nose", "root": h["root"], "eye_track": eye_tr, "eye_ads": sight["eye_ads"], "enc": (enc, eye_ref)}


def build_top(col: bpy.types.Collection) -> dict:
    """3. Martin 250CE-13 (Type A-3D) 'high-hat' upper turret w/ twin .50 M2 & N-6 reflector."""
    pivot_bl = kit.body_to_blender((2.02, 0.0, -1.42))
    h = kit.create_station_hierarchy("top", pivot_bl, col, start_az_deg=0.0, start_el_deg=8.0)

    # Martin 250CE cylindrical high-hat dome with wide r=0.55 to clear 0.62 m twin .50 receivers
    eye_ref = (0.0, -0.22, 0.16)
    r_base = 0.56
    z_floor, z_ring, dome_h = -0.48, -0.02, 0.48
    mb = kit.MeshBuilder(default_double_sided=True)
    skirt = [
        [(r_base * math.sin(2.0 * math.pi * k / 22), r_base * math.cos(2.0 * math.pi * k / 22), z)
         for k in range(22)]
        for z in (z_floor, z_ring)
    ]
    mb.inward_shell(skirt, "ana611_interior_green", eye_ref, closed_ring=True, cap_lo=True)
    mb.ring((0.0, 0.0, z_ring), (0.0, 0.0, 1.0), r_base - 0.015, 0.024, "steel_machined", segs=24, tube_segs=8)
    # Cylindrical high-hat lower band + domed crown
    cyl_band = [
        [((r_base - 0.008) * math.sin(2.0 * math.pi * k / 20), (r_base - 0.008) * math.cos(2.0 * math.pi * k / 20), z)
         for k in range(20)]
        for z in (z_ring, z_ring + 0.16)
    ]
    mb.inward_shell(cyl_band, "perspex_clear", eye_ref, closed_ring=True)
    mb.inward_shell(kit._dome_rings(r_base - 0.008, z_ring + 0.16, dome_h - 0.16, segs=20),
                    "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    for ang_d in (-145.0, -75.0, -26.0, 26.0, 75.0, 145.0):
        a = math.radians(ang_d)
        pts = [(r_base * 0.96 * math.sin(a), r_base * 0.96 * math.cos(a), z_ring),
               (r_base * 0.96 * math.sin(a), r_base * 0.96 * math.cos(a), z_ring + 0.16),
               (r_base * 0.72 * math.sin(a), r_base * 0.72 * math.cos(a), z_ring + 0.36),
               (r_base * 0.20 * math.sin(a), r_base * 0.20 * math.cos(a), z_ring + dome_h)]
        mb.tube(pts, 0.013, "ana611_interior_green", segs=8)
    # Rotating steel armor collar, twin 400-rd ammo boxes, amplidyne motor & canvas sling seat
    for sx in (-0.42, 0.42):
        mb.box((sx, -0.06, z_ring - 0.16), (0.12, 0.32, 0.24), "aluminum_bare", bevel=0.006)
    mb.box((0.0, -0.34, z_floor + 0.18), (0.36, 0.24, 0.032), "canvas_olive", bevel=0.006)
    mb.cyl((0.36, -0.24, z_floor + 0.18), (0.36, -0.24, z_floor + 0.34), 0.062, 0.062, "gunmetal_parkerized", segs=12)
    enc = mb.finish("TurretInterior_top_Martin250CE", h["yaw"], col, eye_ref=eye_ref)

    w = kit.build_weapon_m2_50_twin("top", h["pitch"], col, barrel_spacing=0.62, barrel_length=0.66)
    sight = kit.build_sight_reflector_fixed(
        "top", h["pitch"], col, variant="n6", sight_origin=w["recommended_sight_origin"], eye_offset_y=-0.24,
    )
    eye_tr = kit.create_empty("EyeTrack_top", (0.0, -0.36, 0.145), h["pitch"], col, display_size=0.09)
    return {"id": "top", "root": h["root"], "eye_track": eye_tr, "eye_ads": sight["eye_ads"], "enc": (enc, eye_ref)}


def build_ball(col: bpy.types.Collection) -> dict:
    """4. Retractable Sperry Type A-13 ball turret w/ hydraulic yoke arms & Sperry K-4 gyro sight."""
    pivot_bl = kit.body_to_blender((-4.50, 0.0, 1.42))
    h = kit.create_station_hierarchy("ball", pivot_bl, col, start_az_deg=180.0, start_el_deg=-20.0)
    ball = kit.build_turret_sperry_ball("ball", h["yaw"], h["pitch"], col, paint="aluminum_bare")

    # Iconic B-24J Sperry A-13 twin hydraulic retraction yoke rams & overhead fuselage bay ring
    rm = kit.MeshBuilder(default_double_sided=True)
    rm.ring((0.0, 0.0, 0.62), (0.0, 0.0, 1.0), 0.54, 0.034, "zinc_chromate_yellow", segs=24, tube_segs=8)
    for sx in (-0.54, 0.54):
        rm.cyl((sx, 0.0, 0.0), (sx * 0.90, 0.0, 0.72), 0.036, 0.032, "steel_machined", segs=12)
        rm.cyl((sx * 0.90, 0.0, 0.72), (sx * 0.86, 0.0, 1.08), 0.048, 0.048, "ana611_interior_green", segs=12)
        rm.tube([(sx * 0.42, -0.18, 0.78), (sx * 0.34, -0.10, 0.54)], 0.026, "aluminum_bare", segs=8)
    rm.finish("RetractYoke_ball_SperryA13", h["yaw"], col)

    w = kit.build_weapon_m2_50_twin("ball", h["pitch"], col, barrel_spacing=0.48, barrel_length=0.68)
    sight = kit.build_sight_computing_gyro(
        "ball", h["pitch"], col, variant="sperry_k4", sight_origin=w["recommended_sight_origin"], eye_offset_y=-0.24,
    )
    eye_tr = kit.create_empty("EyeTrack_ball", (0.0, -0.30, 0.145), h["pitch"], col, display_size=0.09)
    return {"id": "ball", "root": h["root"], "eye_track": eye_tr, "eye_ads": sight["eye_ads"],
            "enc": (ball["sphere"], (0.0, -0.26, 0.12))}


def build_waist(col: bpy.types.Collection, side: int) -> dict:
    """5 & 6. Tall slab-sided B-24J staggered K-6 waist bays (`waist_r` fwd, `waist_l` aft)."""
    is_left = side < 0
    sid = "waist_l" if is_left else "waist_r"
    pivot_body = (-6.66, -1.18, -0.29) if is_left else (-6.26, 1.18, -0.29)
    start_az = -90.0 if is_left else 90.0
    pivot_bl = kit.body_to_blender(pivot_body)

    h = kit.create_station_hierarchy(sid, pivot_bl, col, start_az_deg=start_az, start_el_deg=0.0)
    enc = kit.build_waist_window_bay(
        sid, h["root"], col, side=side, paint="aluminum_bare", glazed=True, geodetic=False,
    )

    # Slab-sided B-24J interior details: box-section Zinc Chromate stringers, bomb-bay catwalk ahead,
    # 250-rd ready box, flexible chute, brass bag & opposite fuselage slab wall
    s = -1.0 if is_left else 1.0
    dm = kit.MeshBuilder(default_double_sided=True)
    dm.cyl((s * 0.16, -0.44, -0.15), (s * 0.16, 0.44, -0.15), 0.015, 0.015, "steel_machined", segs=10)
    dm.box((-s * 0.16, 0.40, -0.44), (0.24, 0.34, 0.26), "zinc_chromate_yellow", bevel=0.005)
    dm.box((-s * 0.06, -0.26, -0.34), (0.16, 0.22, 0.26), "canvas_olive", bevel=0.012)
    dm.cyl((-s * 0.56, -0.50, -0.20), (-s * 0.56, -0.50, 0.28), 0.066, 0.066, "zinc_chromate_yellow", segs=14)
    # Forward bomb-bay catwalk beam & opposite slab-sided wall
    dm.box((-s * 0.72, 0.64, -0.62), (0.28, 0.62, 0.036), "aluminum_bare", bevel=0.004)
    dm.box((-s * 1.44, 0.0, 0.04), (0.04, 1.38, 1.44), "aluminum_bare")
    for sz in (-0.42, 0.46):
        dm.box((-s * 1.40, 0.0, sz), (0.05, 1.36, 0.04), "zinc_chromate_yellow")
    dm.finish(f"BayDetails_{sid}_SlabWaist", h["root"], col)

    w = kit.build_weapon_m2_50_single(sid, h["pitch"], col, barrel_length=0.65)
    sight = kit.build_sight_ring_and_bead(
        sid, h["pitch"], col, sight_origin=w["recommended_sight_origin"], eye_offset_y=-0.25,
    )
    eye_tr = kit.create_empty(f"EyeTrack_{sid}", w["recommended_eye_track"], h["pitch"], col, display_size=0.09)
    return {"id": sid, "root": h["root"], "eye_track": eye_tr, "eye_ads": sight["eye_ads"],
            "enc": (enc, (-s * 0.35, 0.0, 0.16))}


def build_tail(col: bpy.types.Collection) -> dict:
    """7. Consolidated A-6B hydraulic tail turret w/ wide twin .50 M2 & N-6A/N-8 reflector."""
    pivot_bl = kit.body_to_blender((-11.98, 0.0, 0.13))
    h = kit.create_station_hierarchy("tail", pivot_bl, col, start_az_deg=180.0, start_el_deg=0.0)
    enc, eye_ref = _build_consolidated_a6b_cupola("tail", h["yaw"], h["pitch"], col, paint="ana611_interior_green")
    w = kit.build_weapon_m2_50_twin("tail", h["pitch"], col, barrel_spacing=0.636, barrel_length=0.65)
    sight = kit.build_sight_reflector_fixed(
        "tail", h["pitch"], col, variant="n8", sight_origin=w["recommended_sight_origin"], eye_offset_y=-0.24,
    )
    eye_tr = kit.create_empty("EyeTrack_tail", (0.0, -0.36, 0.145), h["pitch"], col, display_size=0.09)
    return {"id": "tail", "root": h["root"], "eye_track": eye_tr, "eye_ads": sight["eye_ads"], "enc": (enc, eye_ref)}


def main() -> int:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("B24J_Stations")
    bpy.context.scene.collection.children.link(col)

    stations = [
        build_bombardier(col),
        build_nose(col),
        build_top(col),
        build_ball(col),
        build_waist(col, side=-1),
        build_waist(col, side=1),
        build_tail(col),
    ]
    bpy.context.view_layer.update()

    errors: list[str] = []
    total_tris = 0
    for obj in col.objects:
        if obj.type != "MESH":
            continue
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        total_tris += sum(max(0, len(f.verts) - 2) for f in bm.faces)
        bm.free()

    for st in stations:
        enc_obj, eye_pt = st["enc"]
        ratio = kit.ensure_inward_normals(enc_obj, eye_pt)
        if ratio < 0.85:
            errors.append(f"{st['id']}: inward normal ratio {ratio:.2f} < 0.85 on {enc_obj.name}")
        for m in enc_obj.data.materials:
            if m and m.use_backface_culling:
                errors.append(f"{st['id']}: material {m.name} on {enc_obj.name} has backface culling enabled")
        for ek in ("eye_track", "eye_ads"):
            eo = st.get(ek)
            if eo is not None:
                ok, info = kit._raycast_station_clear(st["root"], eo)
                if not ok:
                    errors.append(f"{st['id']} {eo.name} sightline obstructed: {info}")

    kit.export_stations_glb(OUT_GLB, list(col.objects))
    size_kb = OUT_GLB.stat().st_size / 1024.0
    print(f"B24J_STATIONS: {len(stations)} stations, {total_tris:,} tris, {len(col.objects)} objects, GLB={size_kb:.1f} KB -> {OUT_GLB}")
    if errors:
        for e in errors:
            print(f"  ERROR: {e}", file=sys.stderr)
        return 1
    print("B24J_STATIONS: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
