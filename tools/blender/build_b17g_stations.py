"""Build high-detail PBR first-person crew & gunner stations for Boeing B-17G (Spec 0096).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials via `gunner_station_kit.py`
(Protected ADR-0015; zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/b17g/model/b17g_stations.glb` containing all
10 non-pilot playable stations matching ADR-0047 & Spec 0096:
  1. `bombardier` — Glazed nose compartment w/ Norden M-9 bombsight & flat optical pane
  2. `chin`       — Remote Bendix Model D handlebar yoke + N-6A reflector sight in nose
  3. `cheek_l`    — Port K-5 ball-socket cheek mount (navigator) + wooden chart table
  4. `cheek_r`    — Starboard K-5 ball-socket cheek mount (dual-role bombardier)
  5. `top`        — Sperry Type A-1A upper turret w/ twin .50 M2 & Sperry K-3 gyro sight
  6. `ball`       — Sperry Type A-2 44-in cast-aluminum ball turret w/ Sperry K-4 gyro sight
  7. `waist_l`    — Staggered forward port K-6 waist bay (bare Alclad ribs + enclosed Perspex)
  8. `waist_r`    — Staggered aft starboard K-6 waist bay (bare Alclad ribs + enclosed Perspex)
  9. `tail`       — Cheyenne manual counterbalanced tail turret w/ N-8 reflector sight
 10. `radio`      — Radio room dorsal K-5 hatch (opened skylight + BC-348/BC-375 racks)

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_b17g_stations.py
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
OUT_GLB = REPO_ROOT / "game" / "assets" / "aircraft" / "b17g" / "model" / "b17g_stations.glb"


def _add_b17_nose_enclosure(
    name: str,
    parent: bpy.types.Object,
    col: bpy.types.Collection,
    origin_bl: tuple[float, float, float],
    eye_ref_local: tuple[float, float, float],
    *,
    include_norden: bool = True,
    include_stowed_yoke: bool = False,
) -> bpy.types.Object:
    """Authentic blown one-piece Plexiglas B-17G nose cone + ANA 611 deck & furnishings.

    Built in station-local coordinates relative to `origin_bl` so `bombardier` and `chin`
    share accurate B-17G nose proportions (`s = 0.02..1.80`, Blender `y = 4.40..6.18`).
    """
    ox, oy, oz = origin_bl

    def loc(x: float, y: float, z: float) -> tuple[float, float, float]:
        return (x - ox, y - oy, z - oz)

    mb = kit.MeshBuilder(default_double_sided=True)

    # Blown Plexiglas nose cone rings (y = 4.55..6.16, center z = -1.04, inward normals)
    nose_specs = (
        (4.55, 1.02, 0.72, -1.04),
        (4.85, 0.96, 0.68, -1.04),
        (5.22, 0.86, 0.62, -1.04),
        (5.58, 0.70, 0.52, -1.05),
        (5.90, 0.46, 0.36, -1.07),
        (6.10, 0.22, 0.19, -1.09),
    )
    rings = [
        [loc(rx * math.cos(2.0 * math.pi * k / 20), y, zc + rz * math.sin(2.0 * math.pi * k / 20))
         for k in range(20)]
        for y, rx, rz, zc in nose_specs
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref_local, closed_ring=True, cap_hi=True)

    # Structural aft mounting ring + curved longitudinal Perspex stiffener ribs (strictly off centerline!)
    aft_ring = rings[0]
    mb.tube(aft_ring, 0.018, "ana611_interior_green", segs=8, closed=True)
    mb.tube(rings[2], 0.011, "ana611_interior_green", segs=6, closed=True)
    for ang_d in (-145.0, -90.0, -40.0, 40.0, 90.0, 145.0):
        a = math.radians(ang_d)
        pts = [loc(rx * 0.96 * math.sin(a), y, zc + rz * 0.96 * math.cos(a))
               for y, rx, rz, zc in nose_specs]
        mb.tube(pts, 0.011, "ana611_interior_green", segs=6)

    # Flat circular lower optical bomb-aiming glass frame aligned to bombardier sightline (hollow center!)
    if include_stowed_yoke:
        mb.ring(loc(0.0, 5.90, -1.26), (0.0, 0.82, -0.57), 0.21, 0.014, "gunmetal_parkerized", segs=24, tube_segs=6)
    else:
        mb.ring(loc(0.0, 6.11, -1.11), (0.0, 0.95, -0.30), 0.19, 0.013, "gunmetal_parkerized", segs=24, tube_segs=6)

    # ANA 611 Interior Green floor deck + aft bulkhead w/ crawlway arch to flight deck
    mb.box(loc(0.0, 5.10, -1.56), (1.36, 1.38, 0.04), "ana611_interior_green", bevel=0.004)
    mb.box(loc(0.0, 4.46, -1.04), (1.84, 0.05, 1.18), "ana611_interior_green")
    mb.box(loc(0.0, 4.49, -1.20), (0.56, 0.03, 0.72), "rlm66_dark_grey", bevel=0.004)

    # Bombardier leather cushion mat + wooden navigator chart table (aft-port)
    mb.box(loc(0.0, 5.02, -1.51), (0.48, 0.56, 0.05), "leather_brown", bevel=0.010)
    mb.box(loc(-0.56, 4.82, -1.16), (0.46, 0.58, 0.032), "leather_brown", bevel=0.004)
    for lx in (-0.74, -0.38):
        mb.cyl(loc(lx, 4.82, -1.54), loc(lx, 4.82, -1.17), 0.014, 0.014, "ana611_interior_green", segs=8)

    # Starboard bomb-bay intervalometer, C-1 autopilot switches, oxygen bottle & interphone box
    mb.box(loc(0.62, 5.26, -1.24), (0.16, 0.44, 0.24), "rlm66_dark_grey", bevel=0.005)
    mb.box(loc(0.56, 5.32, -1.22), (0.04, 0.30, 0.14), "ana611_interior_green", bevel=0.003)
    for dy in (-0.08, 0.0, 0.08):
        mb.cyl(loc(0.53, 5.32 + dy, -1.20), loc(0.51, 5.32 + dy, -1.20), 0.008, 0.008, "steel_machined", segs=8)
    mb.cyl(loc(0.53, 5.42, -1.17), loc(0.51, 5.42, -1.17), 0.011, 0.011, "warning_lamp_red", segs=10)
    mb.cyl(loc(-0.72, 5.22, -1.36), loc(-0.72, 5.56, -1.36), 0.068, 0.068, "zinc_chromate_yellow", segs=14)
    mb.box(loc(-0.62, 5.28, -1.16), (0.14, 0.34, 0.20), "ana611_interior_green", bevel=0.004)

    # Detailed Norden M-9 stabilized bombsight on shock pedestal (framed in lower bombardier view, clear of sightline!)
    if include_norden:
        ny, nz = 5.64, -1.39
        mb.cyl(loc(0.0, ny, -1.54), loc(0.0, ny, nz + 0.04), 0.032, 0.026, "steel_machined", segs=14)
        mb.cyl(loc(0.0, ny, nz + 0.04), loc(0.0, ny, nz + 0.13), 0.078, 0.068, "gunmetal_parkerized", segs=18)
        mb.box(loc(0.0, ny + 0.01, nz + 0.17), (0.125, 0.135, 0.085), "gunmetal_blued", bevel=0.007)
        mb.cyl(loc(0.0, ny - 0.04, nz + 0.20), loc(0.0, ny - 0.07, nz + 0.23), 0.020, 0.018, "rubber_grip", segs=12)
        for sx in (-0.078, 0.078):
            mb.cyl(loc(sx, ny, nz + 0.16), loc(sx * 1.35, ny, nz + 0.16), 0.024, 0.024, "brass_casings", segs=14)

    # Overhead hinged Bendix chin yoke rail (visible stowed above bombardier)
    if include_stowed_yoke:
        mb.cyl(loc(-0.24, 5.15, -0.46), loc(0.24, 5.15, -0.46), 0.014, 0.014, "steel_machined", segs=10)
        mb.box(loc(0.0, 5.15, -0.50), (0.12, 0.10, 0.06), "gunmetal_parkerized", bevel=0.004)

    return mb.finish(name, parent, col, eye_ref=eye_ref_local)


def build_bombardier(col: bpy.types.Collection) -> dict:
    """1. Glazed-nose Norden M-9 bombardier station (pulled aft behind Norden pedestal)."""
    root_pos = (0.0, 5.55, -0.98)
    root = kit.create_empty("Station_bombardier_Root", root_pos, None, col, display_size=0.14)
    # bombing.json eyeBody=[5.26, 0, 0.82] -> Blender (0, 5.26, -0.82) -> local (0, -0.29, +0.16)
    # Places the 3D Norden M-9 (Y=5.64) + side consoles cleanly in the lower view ahead of camera!
    eye_local = (0.0, -0.29, 0.16)
    look_bl = Vector((0.0, 0.82, -0.57)).normalized()
    enc = _add_b17_nose_enclosure(
        "BayInterior_bombardier_Nose", root, col, root_pos, eye_local,
        include_norden=True, include_stowed_yoke=True,
    )
    rot = kit._dir_to_euler_bl(look_bl)
    eye_tr = kit.create_empty("EyeTrack_bombardier", eye_local, root, col, rotation_euler=rot, display_size=0.09)
    eye_ads = kit.create_empty(
        "EyeAds_bombardier", tuple(Vector(eye_local) + look_bl * 0.22), root, col,
        rotation_euler=rot, display_size=0.07,
    )
    return {"id": "bombardier", "root": root, "eye_track": eye_tr, "eye_ads": eye_ads, "enc": (enc, eye_local)}


def build_chin(col: bpy.types.Collection) -> dict:
    """2. Bombardier's remote Bendix Model D chin turret column + N-6A reflector sight."""
    root_pos = (0.0, 5.18, -0.98)
    h = kit.create_station_hierarchy("chin", root_pos, col, start_az_deg=0.0, start_el_deg=0.0)
    eye_local = (0.0, -0.34, 0.14)

    enc = _add_b17_nose_enclosure(
        "BayInterior_chin_Nose", h["root"], col, root_pos, eye_local,
        include_norden=True, include_stowed_yoke=False,
    )

    # Overhead remote Bendix Model D swivel ring & drop column on TurretYaw_chin
    ym = kit.MeshBuilder()
    ym.ring((0.0, 0.04, 0.44), (0.0, 0.0, 1.0), 0.16, 0.018, "steel_machined", segs=22, tube_segs=8)
    ym.cyl((0.0, 0.04, 0.44), (0.0, 0.04, 0.28), 0.024, 0.020, "gunmetal_parkerized", segs=12)
    ym.box((0.0, 0.04, 0.34), (0.14, 0.12, 0.07), "ana611_interior_green", bevel=0.005)
    ym.finish("BendixColumn_chin", h["yaw"], col)

    # Swing-down Bendix handlebar yoke + twin pistol grips + high-speed thumb switch + lower chin pod barrels
    pm = kit.MeshBuilder()
    pm.box((0.0, -0.04, -0.02), (0.14, 0.10, 0.07), "gunmetal_parkerized", bevel=0.005)
    pm.tube([(-0.18, -0.10, -0.04), (-0.07, -0.04, -0.02), (0.07, -0.04, -0.02), (0.18, -0.10, -0.04)],
            0.013, "steel_machined", segs=10)
    for sx in (-0.18, 0.18):
        pm.cyl((sx, -0.10, -0.12), (sx, -0.10, 0.01), 0.016, 0.015, "rubber_grip", segs=12)
        pm.box((sx, -0.085, -0.04), (0.012, 0.022, 0.042), "steel_machined", bevel=0.002)
    pm.cyl((0.18, -0.115, 0.005), (0.18, -0.132, 0.005), 0.008, 0.008, "steel_machined", segs=10)
    pm.tube([(0.06, -0.04, -0.05), (0.10, -0.02, -0.18), (0.08, 0.02, -0.34)], 0.007, "rubber_grip", segs=6)
    # Cast remote under-chin turret pod breech cradle visible beneath nose floor (z = -1.08)
    pm.box((0.0, -0.62, -1.08), (0.44, 0.36, 0.20), "gunmetal_parkerized", bevel=0.012)
    pm.finish("BendixYoke_chin", h["pitch"], col)

    # Twin .50 AN/M2 barrels & muzzle refs at exact exterior chin pod height (y=-0.61 -> world 4.57, z=-1.08 -> -2.06)
    for i, sx in enumerate((-0.14, 0.14)):
        kit._build_barrel_recoil(
            "chin", i, (sx, -0.45, -1.08), 0.87, h["pitch"], col,
            jacket_len=0.44, r_jacket=0.031, r_barrel=0.0155, flash_len=0.08, flash_r=0.023,
        )

    sight = kit.build_sight_reflector_fixed(
        "chin", h["pitch"], col, variant="n6a", sight_origin=(0.0, 0.05, 0.14), eye_offset_y=-0.24,
    )
    eye_tr = kit.create_empty("EyeTrack_chin", eye_local, h["pitch"], col, display_size=0.09)
    return {"id": "chin", "root": h["root"], "eye_track": eye_tr, "eye_ads": sight["eye_ads"], "enc": (enc, eye_local)}


def build_cheek(col: bpy.types.Collection, side: int) -> dict:
    """3 & 4. Port (`cheek_l`, navigator) and Starboard (`cheek_r`, bombardier) K-5 cheek bays."""
    is_left = side < 0
    sid = "cheek_l" if is_left else "cheek_r"
    s = -1.0 if is_left else 1.0
    pivot_bl = kit.body_to_blender((4.41, s * 1.13, 0.99))
    start_az = -42.5 if is_left else 42.5

    h = kit.create_station_hierarchy(sid, pivot_bl, col, start_az_deg=start_az, start_el_deg=0.0)
    w = kit.build_weapon_m2_50_single(sid, h["pitch"], col, barrel_length=0.47)
    sight = kit.build_sight_ring_and_bead(
        sid, h["pitch"], col, sight_origin=w["recommended_sight_origin"], eye_offset_y=-0.25,
    )
    eye_tr = kit.create_empty(f"EyeTrack_{sid}", w["recommended_eye_track"], h["pitch"], col, display_size=0.09)

    # Build authentic angled B-17G nose cheek wall aligned around the cheek window opening!
    # The cheek window faces outward-forward along `start_az`, so parent the cheek sidewall frame
    # to `Station_<sid>_Root` with the glazed opening strictly centered on the `start_az` sightline!
    az_r = math.radians(start_az)
    out_v = Vector((math.sin(az_r), math.cos(az_r), 0.0))       # outward along cheek bore
    tan_v = Vector((math.cos(az_r), -math.sin(az_r), 0.0))      # along sidewall tangent
    eye_root = (
        out_v * w["recommended_eye_track"][1]
        + tan_v * w["recommended_eye_track"][0]
        + Vector((0.0, 0.0, w["recommended_eye_track"][2]))
    )
    eye_ref = tuple(eye_root)

    def wp(d_out: float, d_tan: float, z: float) -> tuple[float, float, float]:
        p = out_v * d_out + tan_v * d_tan + Vector((0.0, 0.0, z))
        return (p.x, p.y, p.z)

    mb = kit.MeshBuilder(default_double_sided=True)
    # Recessed framed trapezoidal Perspex cheek window (open z in [-0.14, +0.34], tan in [-0.36, +0.36])
    win_d = 0.16
    mb.quad_face([wp(win_d, -0.36, -0.14), wp(win_d, 0.36, -0.14),
                  wp(win_d, 0.36, 0.34), wp(win_d, -0.36, 0.34)], "perspex_clear", double_sided=True)
    # Perimeter frame bars & K-5 oval gun-slot collar
    mb.tube([wp(win_d, -0.37, -0.15), wp(win_d, 0.37, -0.15),
             wp(win_d, 0.37, 0.35), wp(win_d, -0.37, 0.35)], 0.016, "ana611_interior_green", segs=6, closed=True)
    mb.ring(wp(win_d - 0.01, 0.0, 0.0), tuple(out_v), 0.105, 0.014, "steel_machined", segs=18, tube_segs=6)
    # ANA 611 Interior Green lower cheek wall, upper brow, and forward/aft flanking panels
    mb.quad_face([wp(win_d, -0.62, -0.58), wp(win_d, 0.62, -0.58),
                  wp(win_d, 0.62, -0.15), wp(win_d, -0.62, -0.15)], "ana611_interior_green", double_sided=True)
    mb.quad_face([wp(win_d, -0.62, 0.35), wp(win_d, 0.62, 0.35),
                  wp(win_d, 0.62, 0.62), wp(win_d, -0.62, 0.62)], "ana611_interior_green", double_sided=True)
    for dt0, dt1 in ((-0.62, -0.37), (0.37, 0.62)):
        mb.quad_face([wp(win_d, dt0, -0.15), wp(win_d, dt1, -0.15),
                      wp(win_d, dt1, 0.35), wp(win_d, dt0, 0.35)], "ana611_interior_green", double_sided=True)
    # Interior nose deck floor, structural formers, sidewall 305-rd ammo box & canvas brass bag
    mb.quad_face([wp(win_d, -0.62, -0.58), wp(-0.92, -0.62, -0.58),
                  wp(-0.92, 0.62, -0.58), wp(win_d, 0.62, -0.58)], "ana611_interior_green", double_sided=True)
    for dt in (-0.54, 0.54):
        mb.tube([wp(win_d - 0.02, dt, -0.56), wp(-0.88, dt, -0.56),
                 wp(-0.88, dt, 0.58), wp(win_d - 0.02, dt, 0.58)], 0.016, "zinc_chromate_yellow", segs=6)
    mb.box(wp(-0.18, -0.44 * s, -0.34), (0.24, 0.28, 0.22), "ana611_interior_green", bevel=0.005)
    mb.box(wp(-0.14, 0.36 * s, -0.26), (0.16, 0.18, 0.24), "canvas_olive", bevel=0.012)
    if is_left:
        # Navigator wooden chart table behind port cheek station
        mb.box(wp(-0.56, -0.32, -0.22), (0.42, 0.50, 0.032), "leather_brown", bevel=0.004)
    enc = mb.finish(f"BayInterior_{sid}_Cheek", h["root"], col, eye_ref=eye_ref)
    return {"id": sid, "root": h["root"], "eye_track": eye_tr, "eye_ads": sight["eye_ads"], "enc": (enc, eye_ref)}


def build_top(col: bpy.types.Collection) -> dict:
    """5. Sperry Type A-1A upper turret w/ twin .50 AN/M2 & Sperry K-3 gyro computing sight."""
    pivot_bl = kit.body_to_blender((0.61, 0.0, -0.74))
    h = kit.create_station_hierarchy("top", pivot_bl, col, start_az_deg=0.0, start_el_deg=5.0)
    enc = kit.build_turret_sperry_top("top", h["yaw"], col, seat_parent=h["pitch"], paint="ana611_interior_green")

    # Extra Sperry A-1A details: curved 375-rd saddle ammo cans, hydraulic motor & step platform
    dm = kit.MeshBuilder()
    for sx in (-0.34, 0.34):
        dm.box((sx, -0.06, -0.10), (0.12, 0.32, 0.24), "aluminum_bare", bevel=0.008)
        dm.box((sx, -0.06, 0.03), (0.10, 0.28, 0.02), "zinc_chromate_yellow", bevel=0.002)
    dm.cyl((0.0, -0.20, -0.44), (0.0, -0.20, -0.40), 0.36, 0.36, "steel_machined", segs=22)
    dm.cyl((-0.34, -0.26, -0.24), (-0.34, -0.26, -0.08), 0.065, 0.065, "gunmetal_parkerized", segs=12)
    dm.finish("TurretDetails_top_SperryA1A", h["yaw"], col)

    w = kit.build_weapon_m2_50_twin("top", h["pitch"], col, barrel_spacing=0.30, barrel_length=1.01)
    sight = kit.build_sight_computing_gyro(
        "top", h["pitch"], col, variant="sperry_k3", sight_origin=w["recommended_sight_origin"], eye_offset_y=-0.24,
    )
    eye_tr = kit.create_empty("EyeTrack_top", (0.0, -0.36, 0.145), h["pitch"], col, display_size=0.09)
    return {"id": "top", "root": h["root"], "eye_track": eye_tr, "eye_ads": sight["eye_ads"], "enc": (enc, (0.0, -0.22, 0.16))}


def build_ball(col: bpy.types.Collection) -> dict:
    """6. Sperry Type A-2 44-in cast-aluminum ball turret w/ Sperry K-4 gyro computing sight."""
    pivot_bl = kit.body_to_blender((-4.13, 0.0, 2.18))
    h = kit.create_station_hierarchy("ball", pivot_bl, col, start_az_deg=180.0, start_el_deg=-25.0)
    ball = kit.build_turret_sperry_ball("ball", h["yaw"], h["pitch"], col, paint="aluminum_bare")

    # Belly attachment collar on Root + internal 250-rd feed hoppers & heated-suit rheostat
    bm = kit.MeshBuilder(default_double_sided=True)
    bm.ring((0.0, 0.0, 0.58), (0.0, 0.0, 1.0), 0.48, 0.032, "ana611_interior_green", segs=24, tube_segs=8)
    bm.finish("BellyCollar_ball", h["root"], col)

    w = kit.build_weapon_m2_50_twin("ball", h["pitch"], col, barrel_spacing=0.22, barrel_length=0.92)
    sight = kit.build_sight_computing_gyro(
        "ball", h["pitch"], col, variant="sperry_k4", sight_origin=w["recommended_sight_origin"], eye_offset_y=-0.24,
    )
    # Position EyeTrack strictly inside the r=0.52 m sphere and ahead of the leather backrest (y=-0.34)
    eye_tr = kit.create_empty("EyeTrack_ball", (0.0, -0.30, 0.145), h["pitch"], col, display_size=0.09)
    return {"id": "ball", "root": h["root"], "eye_track": eye_tr, "eye_ads": sight["eye_ads"],
            "enc": (ball["sphere"], (0.0, -0.26, 0.12))}


def build_waist(col: bpy.types.Collection, side: int) -> dict:
    """7 & 8. Staggered bare-Alclad K-6 waist window bays (`waist_l` fwd, `waist_r` aft)."""
    is_left = side < 0
    sid = "waist_l" if is_left else "waist_r"
    pivot_body = (-7.53, -1.17, 0.89) if is_left else (-7.98, 1.15, 0.88)
    start_az = -90.0 if is_left else 90.0
    pivot_bl = kit.body_to_blender(pivot_body)

    h = kit.create_station_hierarchy(sid, pivot_bl, col, start_az_deg=start_az, start_el_deg=0.0)
    # Late-production B-17G bare Alclad unpainted rear fuselage + enclosed K-6 Perspex panel!
    enc = kit.build_waist_window_bay(
        sid, h["root"], col, side=side, paint="aluminum_bare", glazed=True, geodetic=False,
    )

    # Extra B-17G K-6 waist details: horizontal track bar, 600-rd ammo box, chute, brass bag & O2 bottle
    s = -1.0 if is_left else 1.0
    dm = kit.MeshBuilder(default_double_sided=True)
    dm.cyl((s * 0.16, -0.44, -0.15), (s * 0.16, 0.44, -0.15), 0.015, 0.015, "steel_machined", segs=10)
    dm.box((-s * 0.16, 0.42, -0.44), (0.26, 0.38, 0.28), "ana611_interior_green", bevel=0.005)
    dm.box((-s * 0.06, -0.26, -0.34), (0.16, 0.22, 0.26), "canvas_olive", bevel=0.012)
    dm.cyl((-s * 0.56, -0.52, -0.22), (-s * 0.56, -0.52, 0.26), 0.068, 0.068, "zinc_chromate_yellow", segs=14)
    # Opposite Alclad waist wall so free-look shows full B-17G rear fuselage bay!
    dm.box((-s * 1.42, 0.0, 0.02), (0.04, 1.36, 1.36), "aluminum_bare")
    dm.finish(f"BayDetails_{sid}_K6", h["root"], col)

    w = kit.build_weapon_m2_50_single(sid, h["pitch"], col, barrel_length=0.64)
    sight = kit.build_sight_ring_and_bead(
        sid, h["pitch"], col, sight_origin=w["recommended_sight_origin"], eye_offset_y=-0.25,
    )
    eye_tr = kit.create_empty(f"EyeTrack_{sid}", w["recommended_eye_track"], h["pitch"], col, display_size=0.09)
    return {"id": sid, "root": h["root"], "eye_track": eye_tr, "eye_ads": sight["eye_ads"],
            "enc": (enc, (-s * 0.35, 0.0, 0.16))}


def build_tail(col: bpy.types.Collection) -> dict:
    """9. Cheyenne manual counterbalanced tail turret w/ twin .50 M2 & N-8 reflector sight."""
    pivot_bl = kit.body_to_blender((-15.81, 0.0, 0.73))
    h = kit.create_station_hierarchy("tail", pivot_bl, col, start_az_deg=180.0, start_el_deg=0.0)
    enc = kit.build_turret_cheyenne_tail("tail", h["yaw"], col, seat_parent=h["pitch"], paint="ana611_interior_green")

    # Cheyenne armored lower chest plate, knee pads, and twin side feed tracks
    dm = kit.MeshBuilder()
    dm.box((0.0, 0.26, -0.22), (0.38, 0.022, 0.24), "gunmetal_parkerized", bevel=0.004)
    for sx in (-0.20, 0.20):
        dm.box((sx, -0.18, -0.34), (0.14, 0.22, 0.04), "leather_brown", bevel=0.006)
        dm.tube([(sx * 1.55, -0.36, -0.24), (sx * 1.45, -0.10, -0.12), (sx * 1.05, 0.0, -0.02)],
                0.026, "aluminum_bare", segs=8)
    dm.finish("TurretDetails_tail_Cheyenne", h["yaw"], col)

    w = kit.build_weapon_m2_50_twin("tail", h["pitch"], col, barrel_spacing=0.22, barrel_length=0.73)
    sight = kit.build_sight_reflector_fixed(
        "tail", h["pitch"], col, variant="n8", sight_origin=w["recommended_sight_origin"], eye_offset_y=-0.24,
    )
    eye_tr = kit.create_empty("EyeTrack_tail", (0.0, -0.38, 0.145), h["pitch"], col, display_size=0.09)
    return {"id": "tail", "root": h["root"], "eye_track": eye_tr, "eye_ads": sight["eye_ads"],
            "enc": (enc, (0.0, -0.26, 0.15))}


def build_radio(col: bpy.types.Collection) -> dict:
    """10. Radio room dorsal K-5 hatch (opened skylight + BC-348/BC-375 radio racks, el=+35°)."""
    pivot_bl = kit.body_to_blender((-4.33, 0.0, -0.37))
    h = kit.create_station_hierarchy("radio", pivot_bl, col, start_az_deg=180.0, start_el_deg=35.0)

    # Custom B-17G Radio Room interior w/ opened forward-hinged skylight & BC-348/BC-375 racks below
    eye_ref = (0.0, 0.22, 0.12)
    mb = kit.MeshBuilder(default_double_sided=True)
    # Lower radio-room bay walls & floor (z in [-0.95, -0.04], well below the +35° aft sightline!)
    tub = [
        [(0.66 * math.sin(2.0 * math.pi * k / 20), 0.72 * math.cos(2.0 * math.pi * k / 20), z)
         for k in range(20)]
        for z in (-0.95, -0.04)
    ]
    mb.inward_shell(tub, "ana611_interior_green", eye_ref, closed_ring=True, cap_lo=True)
    # Hatch coaming frame & forward Plexiglas slipstream wind deflector (y = +0.52, clear of aft ray!)
    mb.tube([(-0.38, -0.52, -0.02), (0.38, -0.52, -0.02), (0.38, 0.52, -0.02), (-0.38, 0.52, -0.02)],
            0.018, "ana611_interior_green", segs=6, closed=True)
    mb.quad_face([(-0.34, 0.52, -0.01), (0.34, 0.52, -0.01), (0.34, 0.18, 0.30), (-0.34, 0.18, 0.30)],
                 "perspex_clear", double_sided=True)
    mb.tube([(-0.34, 0.52, -0.01), (-0.34, 0.18, 0.30), (0.34, 0.18, 0.30), (0.34, 0.52, -0.01)],
            0.012, "steel_machined", segs=6)
    # Iconic BC-348 receiver & BC-375 transmitter radio racks on forward bulkhead (y = +0.56, z < -0.18)
    for rx, rlabel in ((-0.26, "BC348"), (0.24, "BC375")):
        mb.box((rx, 0.54, -0.44), (0.40, 0.24, 0.42), "rlm66_dark_grey", bevel=0.005)
        for dx in (-0.10, 0.0, 0.10):
            mb.cyl((rx + dx, 0.41, -0.36), (rx + dx, 0.39, -0.36), 0.022, 0.022, "steel_machined", segs=12)
        mb.cyl((rx + 0.12, 0.41, -0.28), (rx + 0.12, 0.39, -0.28), 0.011, 0.011, "warning_lamp_red", segs=10)
    # Radio operator desk, Morse key, standing gunner step & 300-rd ammo box
    mb.box((0.0, 0.40, -0.68), (0.94, 0.36, 0.035), "leather_brown", bevel=0.004)
    mb.box((0.0, 0.28, -0.65), (0.06, 0.10, 0.025), "brass_casings")
    mb.box((0.0, 0.18, -0.82), (0.46, 0.34, 0.12), "aluminum_bare", bevel=0.004)
    mb.box((0.36, -0.12, -0.26), (0.18, 0.32, 0.22), "ana611_interior_green", bevel=0.005)
    enc = mb.finish("BayInterior_radio_RadioRoom", h["root"], col, eye_ref=eye_ref)

    w = kit.build_weapon_m2_50_single("radio", h["pitch"], col, barrel_length=0.80)
    sight = kit.build_sight_ring_and_bead(
        "radio", h["pitch"], col, sight_origin=w["recommended_sight_origin"], eye_offset_y=-0.25,
    )
    eye_tr = kit.create_empty("EyeTrack_radio", w["recommended_eye_track"], h["pitch"], col, display_size=0.09)
    return {"id": "radio", "root": h["root"], "eye_track": eye_tr, "eye_ads": sight["eye_ads"],
            "enc": (enc, eye_ref)}


def main() -> int:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("B17G_Stations")
    bpy.context.scene.collection.children.link(col)

    stations = [
        build_bombardier(col),
        build_chin(col),
        build_cheek(col, side=-1),
        build_cheek(col, side=1),
        build_top(col),
        build_ball(col),
        build_waist(col, side=-1),
        build_waist(col, side=1),
        build_tail(col),
        build_radio(col),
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
    print(f"B17G_STATIONS: {len(stations)} stations, {total_tris:,} tris, {len(col.objects)} objects, GLB={size_kb:.1f} KB -> {OUT_GLB}")
    if errors:
        for e in errors:
            print(f"  ERROR: {e}", file=sys.stderr)
        return 1
    print("B17G_STATIONS: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
