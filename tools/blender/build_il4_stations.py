"""Procedural ADR-0015 3D non-pilot crew stations for Ilyushin Il-4 (DB-3F) (Spec 0117 / Spec 0095).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/il4/model/il4_stations.glb` with 4 hero first-person
VVS ADD bomber crew stations matching `game/assets/aircraft/il4/gunners.json`,
`bombing.json`, and `crew.json`:
  1. `nose`       — Glazed navigator nose ball-mount NU-DB-3F: 1x 7.62 mm ShKAS
                    (500-rd belt), K-8T ring-and-bead sight, conical Perspex
                    nose framing & aft A-14 navigator map bay.
  2. `dorsal`     — UTK-1 dorsal turret blister: 1x 12.7 mm Berezin UBT
                    (250-rd belt), K-8T ring sight, circular azimuth ring,
                    clear overhead Perspex blister & RSB-3bis radio rack.
                    Start aim (az=180 deg, el=+26 deg) cleanly clears the tall
                    single vertical fin occlusion cone!
  3. `ventral`    — LU belly hatch mount: 1x 7.62 mm ShKAS (500-rd belt),
                    K-8T/OP-2L sight, ribbed A-14 rear fuselage cabin &
                    padded kneeling mat clear of the aft-downward firing bay.
  4. `bombardier` — Glazed navigator nose prone compartment with flat optical
                    aiming bezel, 3D OPB-1R (Goerz GV 219) vector bombsight,
                    and ESBR-3P bomb-distributor console.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_il4_stations.py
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
    build_weapon_m2_50_single,
    build_weapon_mg81_single,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/il4/model/il4_stations.glb"

# Authoritative body-frame coordinates (gunners.json & bombing.json)
NOSE_PIVOT_BODY = (5.14, 0.0, -0.40)
DORSAL_PIVOT_BODY = (-3.70, 0.0, -1.28)
VENTRAL_PIVOT_BODY = (-4.45, 0.0, 0.58)
BOMB_EYE_BODY = (4.25, 0.0, -0.26)
BOMB_LOOK_BODY = (0.68, 0.0, 0.733)


def _build_il4_nose_bay(root: bpy.types.Object, col: bpy.types.Collection, eye_ref: tuple[float, float, float]) -> bpy.types.Object:
    """Il-4 glazed navigator nose cone bay for flexible ball-mount 7.62 mm ShKAS.

    At start aim (az=0 deg, el=0 deg), EyeTrack sits at local (0, -0.42, +0.11) looking straight
    forward (+Y) through the ball-mount collar. All opaque framing rings stay clear of central +Y!
    """
    mb = MeshBuilder(default_double_sided=True)

    # Conical glazed navigator nose Perspex canopy tapering toward the nose ball-mount at y = 0.0
    nose_stations = (
        (-0.88, 0.58, 0.54),
        (-0.52, 0.50, 0.46),
        (-0.22, 0.36, 0.34),
        (-0.02, 0.19, 0.19),
    )
    rings = [
        [(rx * math.cos(math.tau * k / 20), yy, -0.02 + rz * math.sin(math.tau * k / 20)) for k in range(20)]
        for yy, rx, rz in nose_stations
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=True, cap_lo=False, cap_hi=False)

    # Nose ball-mount steel bezel collar (R = 0.185 m, open center clearing boreline & sight!)
    mb.ring((0.0, -0.02, -0.02), (0.0, 1.0, 0.0), 0.185, 0.016, "steel_machined", segs=22, tube_segs=8)
    # Transverse framing rings at y = -0.52 and -0.88
    for idx in (0, 1):
        mb.tube(rings[idx], 0.013, "rlm66_dark_grey", segs=6, closed=True)
    # Longitudinal glazing ribs at +/-52 deg and +/-132 deg (well wide of central forward boreline!)
    for ang_deg in (-132.0, -52.0, 52.0, 132.0):
        a = math.radians(ang_deg)
        pts = [(rx * 0.96 * math.sin(a), yy, -0.02 + rz * 0.96 * math.cos(a)) for yy, rx, rz in nose_stations]
        mb.tube(pts, 0.011, "aluminum_bare", segs=6)

    # Aft A-14 steel-grey navigator fuselage tunnel (y = -1.48..-0.86)
    aft_rings = [
        [(0.64 * math.cos(math.tau * k / 20), yy, -0.02 + 0.60 * math.sin(math.tau * k / 20)) for k in range(20)]
        for yy in (-1.48, -1.18, -0.86)
    ]
    mb.inward_shell(aft_rings, "rlm66_dark_grey", eye_ref, closed_ring=True, cap_lo=True, cap_hi=False)
    for r_aft in aft_rings:
        mb.tube(r_aft, 0.012, "aluminum_bare", segs=6, closed=True)

    # Navigator floor deck, side consoles, 500-rd ShKAS ammo box & brass bag (strictly below z = -0.26)
    mb.box((0.0, -0.86, -0.44), (0.86, 1.18, 0.032), "rlm02_grau", bevel=0.004)
    mb.box((-0.38, -0.68, -0.26), (0.14, 0.42, 0.20), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.36, -0.68, -0.28), (0.14, 0.34, 0.18), "rlm02_grau", bevel=0.004)
    mb.box((0.26, -0.38, -0.32), (0.10, 0.18, 0.14), "canvas_olive", bevel=0.008)
    mb.cyl((-0.31, -0.62, -0.22), (-0.295, -0.62, -0.22), 0.016, 0.016, "brass_casings", segs=12)

    obj = mb.finish("BayInterior_nose_Il4Glazed", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_il4_utk1_dorsal_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Il-4 UTK-1 dorsal turret blister in VVS A-14 steel-grey.

    At start aim (az=180 deg, el=+26 deg), EyeTrack sits at local (+Y, -Z_off) looking aft-up
    along (0, -0.899, +0.438). All opaque bows stay forward or strictly below boreline!
    """
    eye_ref = (0.0, 0.44, -0.02)
    mb = MeshBuilder(default_double_sided=True)

    # Clear curved Perspex UTK-1 turret blister dome wrapping forward (+Y) & sides, open aft slot
    arch_sts = (
        (0.56, 0.43, 0.34, -0.20),
        (0.26, 0.44, 0.36, -0.20),
        (-0.04, 0.42, 0.32, -0.20),
        (-0.32, 0.36, 0.22, -0.18),
    )
    a_rings = []
    for y_s, hw, z_hi, z_lo in arch_sts:
        ring = []
        for i in range(15):
            ang = math.pi * i / 14.0
            ring.append((hw * math.cos(ang), y_s, z_lo + (z_hi - z_lo) * (math.sin(ang) ** 0.78)))
        a_rings.append(ring)
    mb.inward_shell(a_rings, "perspex_clear", eye_ref, closed_ring=False)

    # Forward turret arch bows only (no aft arch crossing the 180 deg / +26 deg ray!)
    for idx in (0, 1):
        mb.tube(a_rings[idx], 0.013, "rlm66_dark_grey", segs=6)
    for k in (0, 14):
        mb.tube([r[k] for r in a_rings], 0.013, "rlm66_dark_grey", segs=6)

    # UTK-1 circular azimuth traverse ring & vertical support stanchions cleanly below boreline (z = -0.19)
    mb.ring((0.0, 0.0, -0.19), (0.0, 0.0, 1.0), 0.36, 0.015, "steel_machined", segs=28, tube_segs=8)
    mb.ring((0.0, 0.0, -0.22), (0.0, 0.0, 1.0), 0.38, 0.012, "rlm66_dark_grey", segs=28, tube_segs=6)
    for ang_d in (-130, -50, 50, 130):
        a = math.radians(ang_d)
        px, py = 0.36 * math.cos(a), 0.36 * math.sin(a)
        mb.cyl((px, py, -0.52), (px, py, -0.19), 0.013, 0.013, "rlm66_dark_grey", segs=8)

    # Radio-operator floor deck, A-14 lower sidewalls, forward dorsal-spine bulkhead (+Y = 0.72) & gunner seat
    mb.box((0.0, 0.16, -0.54), (0.90, 1.18, 0.032), "rlm02_grau", bevel=0.004)
    for sx in (-0.45, 0.45):
        mb.box((sx, 0.16, -0.38), (0.028, 1.12, 0.30), "rlm66_dark_grey")
    mb.box((0.0, 0.72, -0.24), (0.86, 0.04, 0.56), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.0, 0.42, -0.44), (0.36, 0.30, 0.048), "leather_brown", bevel=0.009)

    # Port RSB-3bis / RPK-10 radio rack & 250-rd 12.7 mm UBT ammo box + brass catcher bag
    mb.box((-0.34, 0.36, -0.22), (0.14, 0.36, 0.22), "gunmetal_parkerized", bevel=0.004)
    for dy in (0.28, 0.42):
        mb.cyl((-0.27, dy, -0.19), (-0.255, dy, -0.19), 0.022, 0.022, "brass_casings", segs=12)
    mb.cyl((-0.27, 0.35, -0.13), (-0.255, 0.35, -0.13), 0.009, 0.009, "warning_lamp_red", segs=10)
    mb.box((0.32, 0.14, -0.34), (0.14, 0.32, 0.20), "rlm02_grau", bevel=0.004)
    mb.box((0.24, -0.10, -0.38), (0.10, 0.18, 0.14), "canvas_olive", bevel=0.008)

    obj = mb.finish("BayInterior_dorsal_UTK1", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_il4_ventral_lu_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Il-4 LU ventral belly hatch mount for 7.62 mm ShKAS.

    At start aim (az=180 deg, el=-18 deg), EyeTrack sits at local (0, +0.44, +0.28) looking
    aft-downward along (0, -0.951, -0.309) out through the open lower hatch at Y <= 0.14.
    """
    eye_ref = (0.0, 0.44, 0.28)
    mb = MeshBuilder(default_double_sided=True)

    # Ribbed cabin arch around the gunner. Aft of y = +0.14 only the roof goes on, to a frame at
    # y = -1.20: the game culls the hull skin from inside, so without them the sky would show above
    # the hatch. The rim stays above the sightline, which leaves the sides open.
    arches = (  # y, half width, rim z, crown z, start angle (deg)
        (0.84, 0.48, 0.28, 0.64, -20.0),
        (0.48, 0.48, 0.28, 0.64, -20.0),
        (0.14, 0.48, 0.28, 0.66, -20.0),
        (0.12, 0.50, 0.34, 0.70, 0.0),
        (-0.40, 0.52, 0.32, 0.98, 0.0),
        (-0.90, 0.53, 0.30, 1.20, 0.0),
        (-1.20, 0.53, 0.28, 1.30, 0.0),
    )
    u_rings = []
    for y_s, hw, z_rim, z_top, a0 in arches:
        ring = []
        for i in range(13):
            ang = math.radians(a0 + (180.0 - 2.0 * a0) * i / 12.0)
            ring.append((hw * math.cos(ang), y_s, z_rim + (z_top - z_rim) * math.sin(ang)))
        u_rings.append(ring)
    mb.inward_shell(u_rings, "rlm66_dark_grey", eye_ref, closed_ring=False)
    for ring in u_rings:
        mb.tube(ring, 0.013, "aluminum_bare", segs=6)

    # Lower fuselage floor catwalk & leather kneeling pad strictly FORWARD of ventral hatch (y >= +0.23)
    mb.box((0.0, 0.56, -0.14), (0.84, 0.66, 0.028), "rlm02_grau", bevel=0.004)
    mb.box((0.0, 0.52, -0.10), (0.46, 0.54, 0.048), "leather_brown", bevel=0.010)

    # Aft fuselage frame closing the hollow tail above the sightline
    mb.inward_shell([u_rings[-1], [(0.53 * math.cos(math.radians(15.0 * i)), -1.20, 0.28 - 0.08 * math.sin(math.radians(15.0 * i)))
                                   for i in range(13)]], "rlm66_dark_grey", eye_ref, closed_ring=False)

    # Side walls beside the gunner only. The hatch is open for firing, so nothing closes it aft of the floor.
    for sx in (-0.46, 0.46):
        mb.box((sx, 0.48, 0.04), (0.028, 0.66, 0.32), "rlm66_dark_grey")

    # Forward bulkhead (+Y = 0.82), oxygen bottles, 500-rd ShKAS belt box & spent-brass bag
    mb.box((0.0, 0.82, 0.18), (0.86, 0.04, 0.68), "rlm66_dark_grey", bevel=0.004)
    for rx in (-0.22, 0.0, 0.22):
        mb.box((rx, 0.76, 0.24), (0.18, 0.06, 0.20), "gunmetal_parkerized", bevel=0.003)
        mb.cyl((rx, 0.72, 0.26), (rx, 0.73, 0.26), 0.022, 0.022, "brass_casings", segs=12)
    mb.cyl((0.12, 0.72, 0.34), (0.12, 0.73, 0.34), 0.009, 0.009, "warning_lamp_red", segs=10)
    mb.box((-0.36, 0.56, -0.02), (0.14, 0.30, 0.20), "rlm02_grau", bevel=0.004)
    mb.box((0.36, 0.56, -0.05), (0.10, 0.20, 0.14), "canvas_olive", bevel=0.008)

    obj = mb.finish("BayInterior_ventral_LU", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_il4_bombardier(col: bpy.types.Collection) -> None:
    """Glazed navigator nose compartment with flat optical aiming pane & 3D OPB-1R (Goerz GV 219) bombsight."""
    eye_bl = Vector(body_to_blender(BOMB_EYE_BODY))               # (0.0, 4.25, +0.26)
    look_bl = Vector(body_to_blender(BOMB_LOOK_BODY)).normalized()  # (0.0, +0.680, -0.733)

    root_bl = Vector((0.0, 4.42, -0.02))
    root = create_empty("Station_bombardier_Root", tuple(root_bl), None, col, display_size=0.14)
    eye_loc = eye_bl - root_bl  # (0.0, -0.17, +0.28)

    # 1. Forward glazed navigator nose cone (`perspex_clear`) + alloy framing mullions
    bay_mb = MeshBuilder(default_double_sided=True)
    nose_stations = (
        (0.00, 0.62, 0.56),
        (0.26, 0.54, 0.48),
        (0.52, 0.40, 0.36),
        (0.72, 0.22, 0.22),
    )
    nose_rings = [
        [(rx * math.cos(math.tau * k / 22), yy, 0.18 + rz * math.sin(math.tau * k / 22)) for k in range(22)]
        for yy, rx, rz in nose_stations
    ]
    bay_mb.inward_shell(nose_rings, "perspex_clear", tuple(eye_loc), closed_ring=True, cap_hi=True)
    # Structural mullions kept strictly wide of central forward-downward sightline!
    for a_deg in (-140.0, -68.0, 68.0, 140.0):
        a = math.radians(a_deg)
        pts = [(rx * 0.96 * math.sin(a), yy, 0.18 + rz * 0.96 * math.cos(a)) for yy, rx, rz in nose_stations]
        bay_mb.tube(pts, 0.013, "aluminum_bare", segs=6)
    # Nose ShKAS ball-mount ring cleanly overhead/forward (y=+0.72, z=+0.42, well above downward look ray!)
    bay_mb.ring((0.0, 0.72, 0.40), (0.0, 1.0, 0.0), 0.16, 0.016, "steel_machined", segs=20, tube_segs=6)

    # Aft A-14 navigator cabin tunnel behind glazed nose (local y = -0.84..0.02)
    aft_rings = [
        [(rx * math.cos(math.tau * k / 20), yy, 0.18 + rz * math.sin(math.tau * k / 20)) for k in range(20)]
        for yy, rx, rz in ((-0.84, 0.68, 0.62), (-0.42, 0.65, 0.59), (0.02, 0.62, 0.56))
    ]
    bay_mb.inward_shell(aft_rings, "rlm66_dark_grey", tuple(eye_loc), closed_ring=True, cap_lo=True, cap_hi=False)
    for r_aft in aft_rings:
        bay_mb.tube(r_aft, 0.013, "aluminum_bare", segs=6, closed=True)

    # Floor & leather prone navigator cushion (strictly aft/below downward sightline!)
    bay_mb.box((0.0, -0.44, -0.36), (0.86, 0.76, 0.030), "rlm02_grau", bevel=0.004)
    bay_mb.box((0.0, -0.48, -0.30), (0.44, 0.58, 0.064), "leather_brown", bevel=0.012)
    bay = bay_mb.finish("BayInterior_bombardier_Il4GlazedNose", root, col, eye_ref=tuple(eye_loc))
    ensure_inward_normals(bay, tuple(eye_loc))

    # 2. OPB-1R (Goerz GV 219) Optical Vector Bombsight, Flat Optical Ring & ESBR-3P Distributor
    sm = MeshBuilder(default_double_sided=True)
    flat_c = eye_loc + look_bl * 0.60
    sm.ring(tuple(flat_c), tuple(look_bl), 0.20, 0.014, "gunmetal_parkerized", segs=24, tube_segs=8)
    # OPB-1R optical telescope head mounted cleanly to port (x = -0.18, never occluding center ray!)
    sy = eye_loc.y + 0.30
    ray_z = eye_loc.z + (look_bl.z / look_bl.y) * (sy - eye_loc.y)
    head_z = ray_z - 0.14
    sm.box((-0.19, sy, head_z), (0.14, 0.16, 0.11), "gunmetal_blued", bevel=0.006)
    sm.cyl((-0.19, sy, head_z + 0.055), (-0.19, sy, head_z + 0.105), 0.026, 0.022, "steel_machined", segs=16)
    sm.cyl((-0.19, sy, head_z - 0.055), (-0.19, sy, head_z - 0.115), 0.024, 0.030, "gunmetal_parkerized", segs=16)
    # Port navigator navigation table & drift dial
    sm.box((-0.44, -0.10, -0.06), (0.12, 0.30, 0.16), "rlm66_dark_grey", bevel=0.005)
    sm.cyl((-0.37, -0.06, -0.02), (-0.34, -0.06, -0.02), 0.022, 0.022, "brass_casings", segs=12)
    # Starboard ESBR-3P electric bomb distributor & red arming lamp
    sm.box((0.44, -0.10, -0.06), (0.12, 0.30, 0.18), "rlm66_dark_grey", bevel=0.004)
    sm.cyl((0.37, -0.04, -0.02), (0.35, -0.04, -0.02), 0.010, 0.010, "warning_lamp_red", segs=10)
    sm.finish("Bombsight_bombardier_Opb1r", root, col)

    look_rot = _dir_to_euler_bl(tuple(look_bl))
    create_empty("EyeTrack_bombardier", tuple(eye_loc), root, col, rotation_euler=look_rot, display_size=0.09)
    create_empty("EyeAds_bombardier", tuple(eye_loc + look_bl * 0.22), root, col, rotation_euler=look_rot, display_size=0.07)


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("Il4Stations")
    bpy.context.scene.collection.children.link(col)

    # 1. Glazed Nose Ball-Mount 7.62 mm ShKAS
    h_nose = create_station_hierarchy(
        "nose", body_to_blender(NOSE_PIVOT_BODY), col, start_az_deg=0.0, start_el_deg=0.0,
    )
    w_nose = build_weapon_mg81_single("nose", h_nose["pitch"], col, barrel_length=0.60)
    build_sight_ring_and_bead("nose", h_nose["pitch"], col, sight_origin=w_nose["recommended_sight_origin"])
    create_empty("EyeTrack_nose", w_nose["recommended_eye_track"], h_nose["pitch"], col, display_size=0.09)
    _build_il4_nose_bay(h_nose["root"], col, w_nose["recommended_eye_track"])

    # 2. Dorsal UTK-1 Turret Blister (1x 12.7 mm Berezin UBT, start el=+26 deg clear of tall fin!)
    h_dorsal = create_station_hierarchy(
        "dorsal", body_to_blender(DORSAL_PIVOT_BODY), col, start_az_deg=180.0, start_el_deg=26.0,
    )
    w_dorsal = build_weapon_m2_50_single("dorsal", h_dorsal["pitch"], col, barrel_length=0.80)
    build_sight_ring_and_bead("dorsal", h_dorsal["pitch"], col, sight_origin=w_dorsal["recommended_sight_origin"])
    create_empty("EyeTrack_dorsal", w_dorsal["recommended_eye_track"], h_dorsal["pitch"], col, display_size=0.09)
    _build_il4_utk1_dorsal_bay(h_dorsal["root"], col)

    # 3. Ventral LU Belly Hatch Mount (1x 7.62 mm ShKAS, start el=-18 deg)
    h_vent = create_station_hierarchy(
        "ventral", body_to_blender(VENTRAL_PIVOT_BODY), col, start_az_deg=180.0, start_el_deg=-18.0,
    )
    w_vent = build_weapon_mg81_single("ventral", h_vent["pitch"], col, barrel_length=0.66)
    build_sight_ring_and_bead("ventral", h_vent["pitch"], col, sight_origin=w_vent["recommended_sight_origin"])
    create_empty("EyeTrack_ventral", w_vent["recommended_eye_track"], h_vent["pitch"], col, display_size=0.09)
    _build_il4_ventral_lu_bay(h_vent["root"], col)

    # 4. Glazed Navigator Nose Bombardier Compartment (OPB-1R / Goerz GV 219)
    _build_il4_bombardier(col)

    bpy.context.view_layer.update()
    export_stations_glb(OUT_GLB, list(col.objects))

    tris = 0
    for obj in col.objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            tris += len(obj.data.loop_triangles)
    print(f"[il4] wrote {OUT_GLB} ({OUT_GLB.stat().st_size / 1024.0:.1f} KB, {tris:,} tris, {len(col.objects)} nodes)")


if __name__ == "__main__":
    main()
