"""Procedural ADR-0015 3D non-pilot crew stations for Heinkel He 177 A-5 Greif (Spec 0182 / ADR-0055).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/he177/model/he177_stations.glb` with 7 stations:
  - `nose`        (A-Stand: Glazed nose ball mount, 1x 7.92 mm MG 81J, 1,000 rds, ring-and-bead)
  - `ventral_fwd` (C1-Stand: Forward Bola gondola, 1x 20 mm MG 151/20, 300 rds, Revi sight)
  - `ventral_aft` (C2-Stand: Rear Bola gondola, twin 7.92 mm MG 81Z, 1,000 rpg, ring-and-bead)
  - `dorsal_fwd`  (B1-Stand: Remote FDL 131Z twin 13 mm MG 131, 750 rpg, 360 deg powered, Revi)
  - `dorsal_aft`  (B2-Stand: Manned hydraulic HDL 131 1x 13 mm MG 131, 1,000 rds, 360 deg, Revi)
  - `tail`        (Heckstand: Glazed tail turret, 1x 20 mm MG 151/20, 300 rds, Revi sight)
  - `bombardier`  (Starboard glazed nose Lotfe 7H optical bombsight bay & K 4u autopilot)

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 \\
        --python tools/blender/build_he177_stations.py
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
    _build_barrel_recoil,
    _dir_to_euler_bl,
    _weapon_result,
    body_to_blender,
    build_sight_reflector_fixed,
    build_sight_ring_and_bead,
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
OUT_GLB = REPO_ROOT / "game/assets/aircraft/he177/model/he177_stations.glb"


def _build_weapon_fdl131z_twin(
    station_id: str,
    parent: bpy.types.Object,
    collection: bpy.types.Collection,
    *,
    barrel_spacing: float = 0.18,
    barrel_length: float = 1.08,
) -> dict:
    """Twin-coupled remote FDL 131Z 13 mm MG 131 twin-gun carriage (exact +-0.09 m spacing)."""
    half = barrel_spacing * 0.5
    mb = MeshBuilder()
    for sx in (-half, half):
        mb.box((sx, -0.06, 0.0), (0.088, 0.38, 0.115), "gunmetal_parkerized", bevel=0.006)
        mb.brass_belt(
            [(sx + (-0.11 if sx < 0 else 0.11), -0.02, -0.03), (sx + (-0.045 if sx < 0 else 0.045), 0.0, 0.01)],
            cart_len=0.095,
            cart_r=0.007,
            count=4,
        )
    # Central electric elevation cradle & recoil damper yoke
    mb.box((0.0, -0.04, -0.055), (barrel_spacing + 0.12, 0.24, 0.036), "rlm66_dark_grey", bevel=0.005)
    mb.cyl((-half - 0.05, -0.02, -0.02), (half + 0.05, -0.02, -0.02), 0.022, 0.022, "steel_machined", segs=12)
    mb.box((0.0, -0.22, -0.01), (0.14, 0.10, 0.08), "rlm66_dark_grey", bevel=0.004)
    body = mb.finish(f"Weapon_{station_id}_FDL131Z", parent, collection)

    pairs = [
        _build_barrel_recoil(
            station_id,
            i,
            (sx, 0.12, 0.008),
            barrel_length,
            parent,
            collection,
            jacket_len=min(0.36, barrel_length * 0.42),
            r_jacket=0.029,
            r_barrel=0.015,
            flash_len=0.09,
            flash_r=0.028,
            jacket_style="perforated",
        )
        for i, sx in enumerate((-half, half))
    ]
    return _weapon_result(
        body,
        [p[0] for p in pairs],
        [p[1] for p in pairs],
        (0.0, 0.05, 0.14),
        (0.0, -0.44, 0.145),
    )


def _build_nose_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """He 177 A-5 stepless faceted glazed nose interior for A-Stand MG 81J."""
    eye_ref = (0.0, -0.36, 0.14)
    mb = MeshBuilder(default_double_sided=True)
    stations = (
        (-0.92, 0.78, 0.68),
        (-0.34, 0.72, 0.60),
        (0.24, 0.56, 0.46),
        (0.68, 0.30, 0.28),
    )
    rings = [
        [(-0.15 + rx * math.cos(2.0 * math.pi * k / 18), y, 0.02 + rz * math.sin(2.0 * math.pi * k / 18))
         for k in range(18)]
        for y, rx, rz in stations
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    for y_h, rx, rz in stations[:3]:
        pts = [(-0.15 + rx * 0.96 * math.cos(2.0 * math.pi * k / 18), y_h, 0.02 + rz * 0.96 * math.sin(2.0 * math.pi * k / 18))
               for k in range(18)]
        mb.tube(pts, 0.014, "rlm66_dark_grey", segs=8, closed=True)
    for ang_d in (-145, -100, -48, 48, 100, 145):
        a = math.radians(ang_d)
        mb.tube([(-0.15 + rx * 0.96 * math.sin(a), y, 0.02 + rz * 0.96 * math.cos(a)) for y, rx, rz in stations],
                0.013, "rlm66_dark_grey", segs=6)

    # Nose ball mount collar (clears +-5 deg forward sightline)
    mb.ring((0.0, 0.24, 0.02), (0.0, 1.0, 0.0), 0.22, 0.016, "steel_machined", segs=24, tube_segs=8)
    mb.ring((0.0, 0.22, 0.02), (0.0, 1.0, 0.0), 0.24, 0.011, "rlm66_dark_grey", segs=24, tube_segs=6)
    mb.box((-0.15, -0.46, -0.48), (1.10, 1.08, 0.032), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.18, -0.40, -0.43), (0.38, 0.72, 0.055), "leather_brown", bevel=0.010)
    mb.box((0.40, -0.34, -0.22), (0.14, 0.44, 0.24), "rlm66_dark_grey", bevel=0.004)
    obj = mb.finish("BayInterior_nose_GreifNose", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_bola_fwd_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Forward-facing C1-Stand under-nose Bola gondola for 20 mm MG 151/20."""
    eye_ref = (0.0, -0.42, 0.14)
    mb = MeshBuilder(default_double_sided=True)
    # Sheet-metal ventral trough running aft (-Y) from forward glazed chin
    trough = []
    for y_s, hw, z_bot in ((-1.10, 0.44, -0.24), (-0.45, 0.46, -0.26), (0.12, 0.40, -0.22)):
        ring = []
        for j in range(11):
            ang = math.radians(-105.0 + 210.0 * j / 10.0)
            ring.append((hw * math.sin(ang), y_s, z_bot + 0.36 * (1.0 - math.cos(ang))))
        trough.append(ring)
    mb.inward_shell(trough, "rlm66_dark_grey", eye_ref, closed_ring=False)

    # Fuselage belly ceiling well above gunner (keeps upward/downward pitch sightlines clear)
    mb.box((0.0, -0.50, 0.56), (0.94, 1.18, 0.03), "rlm66_dark_grey")
    mb.box((0.0, -1.10, 0.16), (0.94, 0.02, 0.80), "rlm66_dark_grey")
    for sx in (-0.46, 0.46):
        mb.box((sx, -0.50, 0.36), (0.02, 1.18, 0.40), "rlm66_dark_grey")
    mb.box((0.0, -0.58, -0.18), (0.50, 0.82, 0.065), "leather_brown", bevel=0.012)
    # Clear forward Bola Perspex nose cone & side glazing
    for sx in (-0.42, 0.42):
        mb.quad_face([(sx, -0.45, -0.02), (sx, 0.38, -0.02), (sx, 0.38, 0.30), (sx, -0.45, 0.30)],
                     "perspex_clear", double_sided=True)
    fwd_rings = [
        [(0.34 * math.cos(math.radians(180 * k / 10)), 0.42, 0.02 + 0.26 * math.sin(math.radians(180 * k / 10)))
         for k in range(11)],
        [(0.22 * math.cos(math.radians(180 * k / 10)), 0.78, -0.02 + 0.20 * math.sin(math.radians(180 * k / 10)))
         for k in range(11)],
    ]
    mb.inward_shell(fwd_rings, "perspex_clear", eye_ref, closed_ring=False)
    for sx in (-0.30, 0.30):
        mb.box((sx, -0.14, -0.08), (0.12, 0.36, 0.20), "rlm66_dark_grey", bevel=0.004)

    obj = mb.finish("BayInterior_ventral_fwd_BolaC1", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_bola_aft_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Aft-facing C2-Stand rear Bola gondola for twin 7.92 mm MG 81Z."""
    eye_ref = (0.0, 0.32, 0.12)
    mb = MeshBuilder(default_double_sided=True)
    trough = []
    for y_s, hw, z_bot in ((1.05, 0.44, -0.22), (0.45, 0.46, -0.24), (-0.10, 0.42, -0.22)):
        ring = []
        for j in range(11):
            ang = math.radians(-105.0 + 210.0 * j / 10.0)
            ring.append((hw * math.sin(ang), y_s, z_bot + 0.34 * (1.0 - math.cos(ang))))
        trough.append(ring)
    mb.inward_shell(trough, "rlm02_grau", eye_ref, closed_ring=False)

    mb.box((0.0, 0.50, 0.58), (0.92, 1.12, 0.03), "rlm66_dark_grey")
    mb.box((0.0, -0.06, 0.40), (0.92, 0.02, 0.36), "rlm66_dark_grey")
    mb.box((0.0, 1.05, 0.18), (0.92, 0.02, 0.80), "rlm66_dark_grey")
    for sx in (-0.45, 0.45):
        mb.box((sx, 0.50, 0.38), (0.02, 1.12, 0.38), "rlm66_dark_grey")
    mb.box((0.0, 0.58, -0.17), (0.50, 0.84, 0.065), "leather_brown", bevel=0.012)
    for sx in (-0.42, 0.42):
        mb.quad_face([(sx, -0.32, -0.02), (sx, 0.52, -0.02), (sx, 0.52, 0.28), (sx, -0.32, 0.28)],
                     "perspex_clear", double_sided=True)
    aft_rings = [
        [(0.34 * math.cos(math.radians(180 + 180 * k / 10)), -0.42, 0.04 + 0.26 * math.sin(math.radians(180 + 180 * k / 10)))
         for k in range(11)],
        [(0.24 * math.cos(math.radians(180 + 180 * k / 10)), -0.78, 0.00 + 0.20 * math.sin(math.radians(180 + 180 * k / 10)))
         for k in range(11)],
    ]
    mb.inward_shell(aft_rings, "perspex_clear", eye_ref, closed_ring=False)
    for sx in (-0.31, 0.31):
        mb.box((sx, 0.10, -0.08), (0.12, 0.34, 0.18), "rlm66_dark_grey", bevel=0.004)
        mb.box((sx, 0.38, -0.10), (0.09, 0.18, 0.14), "canvas_olive", bevel=0.008)

    obj = mb.finish("BayInterior_ventral_aft_BolaC2", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_fdl131z_turret(root: bpy.types.Object, yaw: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """B1-Stand remote-controlled FDL 131Z low-profile dome & electric traverse ring."""
    eye_ref = (0.0, 0.28, 0.16)
    mb = MeshBuilder(default_double_sided=True)
    well = [
        [(0.46 * math.sin(2.0 * math.pi * k / 22), 0.46 * math.cos(2.0 * math.pi * k / 22), z) for k in range(22)]
        for z in (-0.48, -0.06)
    ]
    mb.inward_shell(well, "rlm66_dark_grey", eye_ref, closed_ring=True, cap_lo=True)
    mb.ring((0.0, 0.0, -0.05), (0.0, 0.0, 1.0), 0.46, 0.024, "steel_machined", segs=26, tube_segs=8)
    mb.ring((0.0, 0.0, -0.07), (0.0, 0.0, 1.0), 0.49, 0.018, "rlm66_dark_grey", segs=26, tube_segs=6)
    # Servo motor & Feuerunterbrecher interrupter relay box
    mb.box((-0.34, 0.16, -0.22), (0.12, 0.20, 0.16), "rlm66_dark_grey", bevel=0.004)
    mb.cyl((-0.27, 0.16, -0.18), (-0.26, 0.16, -0.18), 0.010, 0.010, "warning_lamp_red", segs=10)
    base = mb.finish("BayInterior_dorsal_fwd_FDL131Z", root, col, eye_ref=eye_ref)
    ensure_inward_normals(base, eye_ref)

    # Rotating low-profile armoured FDL 131Z barbette shroud & twin 750-rd belt drums on yaw
    ym = MeshBuilder(default_double_sided=True)
    for sx in (-0.24, 0.24):
        ym.cyl((sx, 0.0, -0.06), (sx * 0.78, 0.0, 0.01), 0.018, 0.016, "steel_machined", segs=10)
        ym.box((sx * 1.15, -0.06, -0.18), (0.13, 0.34, 0.24), "rlm66_dark_grey", bevel=0.005)
    # Clear curved astrodome observation shell (strictly clear of sightline!)
    dome_rings = []
    for z_s, rad_s in ((-0.04, 0.42), (0.14, 0.38), (0.28, 0.28), (0.36, 0.14)):
        dome_rings.append([(rad_s * math.cos(2.0 * math.pi * k / 20), rad_s * math.sin(2.0 * math.pi * k / 20), z_s)
                           for k in range(20)])
    ym.inward_shell(dome_rings, "perspex_clear", (0.0, 0.0, 0.12), closed_ring=True, cap_hi=True)
    ym.finish("TurretCradle_dorsal_fwd_FDL131Z", yaw, col)
    return base


def _build_hdl131_turret(root: bpy.types.Object, yaw: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """B2-Stand manned hydraulic HDL 131 aft dorsal turret with glazed cupola & low sling seat."""
    eye_ref = (0.0, 0.28, 0.16)
    mb = MeshBuilder(default_double_sided=True)
    well = [
        [(0.48 * math.sin(2.0 * math.pi * k / 22), 0.48 * math.cos(2.0 * math.pi * k / 22), z) for k in range(22)]
        for z in (-0.54, -0.06)
    ]
    mb.inward_shell(well, "rlm02_grau", eye_ref, closed_ring=True, cap_lo=True)
    mb.ring((0.0, 0.0, -0.05), (0.0, 0.0, 1.0), 0.48, 0.024, "steel_machined", segs=26, tube_segs=8)
    mb.ring((0.0, 0.0, -0.07), (0.0, 0.0, 1.0), 0.51, 0.018, "rlm66_dark_grey", segs=26, tube_segs=6)
    mb.box((-0.36, 0.14, -0.22), (0.10, 0.18, 0.16), "rlm66_dark_grey", bevel=0.004)
    mb.cyl((-0.30, 0.14, -0.18), (-0.29, 0.14, -0.18), 0.010, 0.010, "warning_lamp_red", segs=10)
    base = mb.finish("BayInterior_dorsal_aft_HDL131", root, col, eye_ref=eye_ref)
    ensure_inward_normals(base, eye_ref)

    ym = MeshBuilder(default_double_sided=True)
    for sx in (-0.24, 0.24):
        ym.cyl((sx, 0.0, -0.05), (sx * 0.72, 0.0, 0.02), 0.016, 0.014, "steel_machined", segs=10)
    # Low hydraulic seat pan well below pitched sightline (z = -0.38) + 1,000-rd MG 131 ammo box
    ym.box((0.0, -0.22, -0.38), (0.38, 0.26, 0.036), "canvas_olive", bevel=0.006)
    ym.box((-0.28, -0.04, -0.18), (0.14, 0.34, 0.24), "rlm66_dark_grey", bevel=0.005)
    ym.tube([(-0.22, -0.02, -0.04), (-0.15, -0.02, 0.01), (-0.06, -0.01, 0.01)], 0.022, "aluminum_bare", segs=8)
    # Glazed HDL 131 hemispheric cupola dome around gunner (clear Perspex so 360 deg + 28 deg sightline is clear)
    dome_rings = []
    for z_s, rad_s in ((-0.04, 0.46), (0.16, 0.42), (0.32, 0.32), (0.42, 0.16)):
        dome_rings.append([(rad_s * math.cos(2.0 * math.pi * k / 22), rad_s * math.sin(2.0 * math.pi * k / 22), z_s)
                           for k in range(22)])
    ym.inward_shell(dome_rings, "perspex_clear", (0.0, 0.0, 0.14), closed_ring=True, cap_hi=True)
    ym.finish("TurretCradle_dorsal_aft_HDL131", yaw, col)
    return base


def _build_heckstand_tail_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """He 177 A-5 Heckstand glazed tail turret compartment for 20 mm MG 151/20."""
    eye_ref = (0.0, 0.42, 0.15)
    mb = MeshBuilder(default_double_sided=True)
    # Glazed tail cone enclosing gunner looking aft (-Y)
    sts = (
        (0.95, 0.56, 0.54),
        (0.35, 0.52, 0.50),
        (-0.22, 0.44, 0.42),
        (-0.62, 0.28, 0.26),
    )
    rings = [
        [(rx * math.cos(2.0 * math.pi * k / 18), y, 0.04 + rz * math.sin(2.0 * math.pi * k / 18))
         for k in range(18)]
        for y, rx, rz in sts
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    # Tail mullions kept cleanly outside direct aft -Y boreline
    for y_h, rx, rz in sts[:3]:
        pts = [(rx * 0.96 * math.cos(2.0 * math.pi * k / 18), y_h, 0.04 + rz * 0.96 * math.sin(2.0 * math.pi * k / 18))
               for k in range(18)]
        mb.tube(pts, 0.013, "rlm66_dark_grey", segs=8, closed=True)
    for ang_d in (-135, -75, 75, 135):
        a = math.radians(ang_d)
        mb.tube([(rx * 0.96 * math.sin(a), y, 0.04 + rz * 0.96 * math.cos(a)) for y, rx, rz in sts],
                0.012, "rlm66_dark_grey", segs=6)

    # Rear gunner floor, seat & 300-rd 20 mm MG 151/20 ammo box + forward bulkhead behind gunner
    mb.box((0.0, 0.45, -0.38), (0.86, 1.02, 0.032), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.0, 0.94, 0.04), (0.96, 0.03, 0.88), "rlm66_dark_grey")
    mb.box((0.0, 0.56, -0.30), (0.38, 0.34, 0.06), "leather_brown", bevel=0.010)
    mb.box((-0.34, 0.24, -0.18), (0.14, 0.38, 0.26), "rlm66_dark_grey", bevel=0.004)
    mb.ring((0.0, -0.22, 0.02), (0.0, 1.0, 0.0), 0.24, 0.016, "steel_machined", segs=24, tube_segs=8)

    obj = mb.finish("BayInterior_tail_Heckstand", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_bombardier_greif_nose(root: bpy.types.Object, col: bpy.types.Collection) -> dict[str, bpy.types.Object]:
    """Unobstructed starboard glazed nose Lotfe 7H bombardier compartment."""
    eye_local = (0.0, 0.0, 0.0)
    # Matches bombing.json lookDirBody [0.55, 0.0, 0.835] -> Blender (+0.0, +0.55, -0.835)
    look_dir = Vector((0.0, 0.55, -0.835)).normalized()
    eye_ref = (0.0, -0.05, 0.05)

    mb = MeshBuilder(default_double_sided=True)
    nose_sts = ((-0.95, 0.78, 0.68), (-0.30, 0.70, 0.60), (0.35, 0.54, 0.48), (0.95, 0.26, 0.26))
    nose_rings = [
        [(-0.24 + rx * math.cos(2.0 * math.pi * k / 18), y, -0.16 + rz * math.sin(2.0 * math.pi * k / 18))
         for k in range(18)]
        for y, rx, rz in nose_sts
    ]
    mb.inward_shell(nose_rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    for y_h, rx, rz in nose_sts[:3]:
        if abs(y_h - 0.35) < 0.05:
            arc_pts = [(-0.24 + rx * 0.96 * math.cos(math.radians(-40 + 260 * i / 14)), y_h,
                        -0.16 + rz * 0.96 * math.sin(math.radians(-40 + 260 * i / 14))) for i in range(15)]
            mb.tube(arc_pts, 0.013, "rlm66_dark_grey", segs=6)
        else:
            h_pts = [(-0.24 + rx * 0.96 * math.cos(2.0 * math.pi * k / 18), y_h,
                      -0.16 + rz * 0.96 * math.sin(2.0 * math.pi * k / 18)) for k in range(18)]
            mb.tube(h_pts, 0.013, "rlm66_dark_grey", segs=6, closed=True)
    for ang_d in (-125, -55, 0, 55, 115):
        a = math.radians(ang_d)
        mb.tube([(-0.24 + rx * 0.96 * math.sin(a), y, -0.16 + rz * 0.96 * math.cos(a)) for y, rx, rz in nose_sts],
                0.012, "rlm66_dark_grey", segs=6)

    # Prone walkway deck & leather cushion stopping cleanly AFT of the optical flat (y <= -0.14)!
    mb.box((-0.22, -0.64, -0.60), (1.06, 0.94, 0.032), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.0, -0.58, -0.54), (0.44, 0.80, 0.065), "leather_brown", bevel=0.012)

    flat_c = Vector(eye_local) + look_dir * 0.72
    mb.ring(tuple(flat_c), tuple(look_dir), 0.24, 0.018, "gunmetal_parkerized", segs=26, tube_segs=8)

    # Detailed Lotfe 7H optical bombsight column offset cleanly to starboard side of ray
    lx, ly, lz = 0.20, 0.16, -0.34
    mb.cyl((lx, ly, lz - 0.16), (lx, ly, lz + 0.14), 0.050, 0.046, "gunmetal_blued", segs=18)
    mb.box((lx, ly, lz + 0.02), (0.12, 0.13, 0.13), "rlm66_dark_grey", bevel=0.005)
    for dz in (-0.03, 0.05):
        mb.cyl((lx + 0.05, ly, lz + dz), (lx + 0.098, ly, lz + dz), 0.025, 0.025, "brass_casings", segs=14)
    mb.cyl((lx - 0.04, ly - 0.02, lz + 0.13), (lx - 0.08, ly - 0.05, lz + 0.17), 0.022, 0.019, "rubber_grip", segs=12)
    mb.box((0.38, -0.05, -0.22), (0.12, 0.30, 0.18), "rlm66_dark_grey", bevel=0.004)
    mb.cyl((0.32, -0.02, -0.18), (0.31, -0.02, -0.18), 0.010, 0.010, "warning_lamp_red", segs=10)

    bay = mb.finish("BayInterior_bombardier_Lotfe7H", root, col, eye_ref=eye_ref)
    ensure_inward_normals(bay, eye_ref)

    look_rot = _dir_to_euler_bl(look_dir)
    eye_track = create_empty("EyeTrack_bombardier", eye_local, root, col, rotation_euler=look_rot, display_size=0.09)
    eye_ads = create_empty("EyeAds_bombardier", tuple(Vector(eye_local) + look_dir * 0.18), root, col,
                           rotation_euler=look_rot, display_size=0.07)
    return {"bay": bay, "eye_track": eye_track, "eye_ads": eye_ads}


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("He177Stations")
    bpy.context.scene.collection.children.link(col)

    # 1. A-Stand nose (1x 7.92 mm MG 81J, ring-and-bead)
    h_nose = create_station_hierarchy("nose", body_to_blender((7.55, 0.15, 0.35)), col, start_az_deg=0.0, start_el_deg=0.0)
    w_nose = build_weapon_mg81_single("nose", h_nose["pitch"], col, barrel_length=0.65)
    build_sight_ring_and_bead("nose", h_nose["pitch"], col, sight_origin=w_nose["recommended_sight_origin"])
    create_empty("EyeTrack_nose", w_nose["recommended_eye_track"], h_nose["pitch"], col, display_size=0.09)
    _build_nose_bay(h_nose["root"], col)

    # 2. C1-Stand ventral_fwd Bola (1x 20 mm MG 151/20, Revi sight)
    h_vf = create_station_hierarchy("ventral_fwd", body_to_blender((6.30, 0.0, 1.52)), col, start_az_deg=0.0, start_el_deg=-4.0)
    w_vf = build_weapon_mgff("ventral_fwd", h_vf["pitch"], col, barrel_length=1.00)
    build_sight_reflector_fixed("ventral_fwd", h_vf["pitch"], col, variant="revi", sight_origin=w_vf["recommended_sight_origin"])
    create_empty("EyeTrack_ventral_fwd", w_vf["recommended_eye_track"], h_vf["pitch"], col, display_size=0.09)
    _build_bola_fwd_bay(h_vf["root"], col)

    # 3. C2-Stand ventral_aft Bola (twin 7.92 mm MG 81Z, ring-and-bead)
    h_va = create_station_hierarchy("ventral_aft", body_to_blender((3.75, 0.0, 1.42)), col, start_az_deg=180.0, start_el_deg=-14.0)
    w_va = build_weapon_mg81z_twin("ventral_aft", h_va["pitch"], col, barrel_spacing=0.12, barrel_length=0.80)
    build_sight_ring_and_bead("ventral_aft", h_va["pitch"], col, sight_origin=w_va["recommended_sight_origin"])
    create_empty("EyeTrack_ventral_aft", w_va["recommended_eye_track"], h_va["pitch"], col, display_size=0.09)
    _build_bola_aft_bay(h_va["root"], col)

    # 4. B1-Stand dorsal_fwd remote FDL 131Z (twin 13 mm MG 131, Revi sight)
    h_df = create_station_hierarchy("dorsal_fwd", body_to_blender((5.13, 0.0, -0.96)), col, start_az_deg=180.0, start_el_deg=24.0)
    w_df = _build_weapon_fdl131z_twin("dorsal_fwd", h_df["pitch"], col, barrel_spacing=0.18, barrel_length=1.08)
    build_sight_reflector_fixed("dorsal_fwd", h_df["pitch"], col, variant="revi", sight_origin=w_df["recommended_sight_origin"])
    create_empty("EyeTrack_dorsal_fwd", w_df["recommended_eye_track"], h_df["pitch"], col, display_size=0.09)
    _build_fdl131z_turret(h_df["root"], h_df["yaw"], col)

    # 5. B2-Stand dorsal_aft manned hydraulic HDL 131 (1x 13 mm MG 131, Revi sight)
    h_da = create_station_hierarchy("dorsal_aft", body_to_blender((-3.82, 0.0, -1.08)), col, start_az_deg=180.0, start_el_deg=28.0)
    w_da = build_weapon_mg131("dorsal_aft", h_da["pitch"], col, barrel_length=1.10)
    build_sight_reflector_fixed("dorsal_aft", h_da["pitch"], col, variant="revi", sight_origin=w_da["recommended_sight_origin"])
    create_empty("EyeTrack_dorsal_aft", w_da["recommended_eye_track"], h_da["pitch"], col, display_size=0.09)
    _build_hdl131_turret(h_da["root"], h_da["yaw"], col)

    # 6. Heckstand tail turret (1x 20 mm MG 151/20, Revi sight)
    h_tail = create_station_hierarchy("tail", body_to_blender((-13.65, 0.0, -0.58)), col, start_az_deg=180.0, start_el_deg=0.0)
    w_tail = build_weapon_mgff("tail", h_tail["pitch"], col, barrel_length=1.10)
    build_sight_reflector_fixed("tail", h_tail["pitch"], col, variant="revi", sight_origin=w_tail["recommended_sight_origin"])
    create_empty("EyeTrack_tail", w_tail["recommended_eye_track"], h_tail["pitch"], col, display_size=0.09)
    _build_heckstand_tail_bay(h_tail["root"], col)

    # 7. Bombardier (Starboard glazed nose Lotfe 7H)
    b_root = create_empty("Station_bombardier_Root", body_to_blender((6.85, 0.24, 0.46)), None, col, display_size=0.14)
    _build_bombardier_greif_nose(b_root, col)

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
