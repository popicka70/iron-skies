"""Build first-person 3D non-pilot crew & gunner stations for B-25J Mitchell (Spec 0098, Protected ADR-0015).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials via `gunner_station_kit.py`
(Protected ADR-0015, zero external meshes or images). See `LICENSE-ASSETS.md`.

Builds `game/assets/aircraft/b25j/model/b25j_stations.glb` covering all 6 playable
non-pilot stations of the glass-nose North American B-25J-25-NC / RAF Mitchell Mk III
(`HD358` NO-J, ADR-0049 / Spec 0098):
  1. `top`        — Forward Bendix Model R (Type A-9) electric dorsal turret (2x .50 M2, N-6A)
  2. `tail`       — Manual counterbalanced Bell Type M-7 tail compartment (2x .50 M2, N-8)
  3. `waist_l`    — Staggered port-forward open-slipstream waist bay (1x .50 M2, ring-and-bead)
  4. `waist_r`    — Staggered starboard-aft open-slipstream waist bay (1x .50 M2, ring-and-bead)
  5. `nose`       — Flexible glass-nose ball-socket .50 M2 (ring-and-bead)
  6. `bombardier` — Unobstructed framed glass-nose Norden M-9 bombardier station

Run:
    flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_b25j_stations.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gunner_station_kit as kit  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
AIRCRAFT_DIR = REPO_ROOT / "game" / "assets" / "aircraft" / "b25j"
OUT_GLB = AIRCRAFT_DIR / "model" / "b25j_stations.glb"


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _build_bendix_dorsal_cupola(parent_yaw: bpy.types.Object, parent_pitch: bpy.types.Object,
                                col: bpy.types.Collection) -> bpy.types.Object:
    """Bendix Model R (Type A-9) forward standing dorsal turret cupola (ANA 611 / Zinc Chromate)."""
    eye_ref = (0.0, -0.22, 0.16)
    r_base, z_floor, z_ring, dome_h = 0.50, -0.58, -0.02, 0.42
    mb = kit.MeshBuilder(default_double_sided=True)

    # Rotating lower cylindrical standing well & non-slip deck platform
    skirt = [
        [(r_base * math.sin(math.tau * k / 20), r_base * math.cos(math.tau * k / 20), z) for k in range(20)]
        for z in (z_floor, z_ring)
    ]
    mb.inward_shell(skirt, "ana611_interior_green", eye_ref, closed_ring=True, cap_lo=True)
    for k in range(8):
        a = math.tau * k / 8.0 + 0.25
        mb.cyl((r_base * 0.96 * math.sin(a), r_base * 0.96 * math.cos(a), z_floor + 0.02),
               (r_base * 0.96 * math.sin(a), r_base * 0.96 * math.cos(a), z_ring - 0.02),
               0.011, 0.011, "zinc_chromate_yellow", segs=6)
    mb.ring((0.0, 0.0, z_ring), (0.0, 0.0, 1.0), r_base - 0.014, 0.022, "steel_machined", segs=24, tube_segs=8)

    # Hemispherical clear Plexiglas cupola with ribs strictly off centerline
    dome_rings = []
    for i in range(5):
        phi = (math.pi * 0.47) * (i / 4.0)
        r = max(0.08, (r_base - 0.008) * math.cos(phi))
        z = z_ring + dome_h * math.sin(phi)
        dome_rings.append([(r * math.sin(math.tau * j / 20), r * math.cos(math.tau * j / 20), z) for j in range(20)])
    mb.inward_shell(dome_rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    for ang_d in (-142, -76, -28, 28, 76, 142):
        a = math.radians(ang_d)
        pts = [
            ((r_base - 0.02) * math.cos(math.pi * 0.45 * t) * math.sin(a),
             (r_base - 0.02) * math.cos(math.pi * 0.45 * t) * math.cos(a),
             z_ring + dome_h * math.sin(math.pi * 0.45 * t))
            for t in (0.0, 0.25, 0.5, 0.75, 1.0)
        ]
        mb.tube(pts, 0.011, "ana611_interior_green", segs=8)

    # Twin 400-rd flank ammo boxes, Bendix amplidyne motor, electrical junction box & oxygen regulator
    for sx in (-1.0, 1.0):
        mb.box((sx * 0.33, -0.02, -0.18), (0.14, 0.28, 0.22), "aluminum_bare", bevel=0.005)
        mb.box((sx * 0.28, -0.02, -0.06), (0.06, 0.20, 0.06), "zinc_chromate_yellow", bevel=0.003)
    mb.cyl((0.36, -0.22, -0.44), (0.36, -0.22, -0.22), 0.068, 0.068, "gunmetal_parkerized", segs=14)
    mb.box((-0.34, -0.20, -0.20), (0.08, 0.14, 0.14), "rlm66_dark_grey", bevel=0.003)
    mb.cyl((-0.31, -0.22, -0.15), (-0.28, -0.22, -0.15), 0.010, 0.010, "warning_lamp_red", segs=10)
    # Backrest sling: it swings with the guns, as the eye does, or it would close the view above 55 deg
    sling = kit.MeshBuilder(default_double_sided=True)
    sling.box((0.0, -0.34, -0.28), (0.36, 0.04, 0.22), "canvas_olive", bevel=0.006)
    sling.finish("TurretSeat_top_BendixModelR", parent_pitch, col)
    for gx in (-0.18, -0.06, 0.06, 0.18):
        mb.box((gx, -0.04, z_floor + 0.02), (0.07, 0.56, 0.016), "aluminum_bare")
    return mb.finish("TurretInterior_top_BendixModelR", parent_yaw, col, eye_ref=eye_ref)


def _build_bell_m7_tail_compartment(parent_root: bpy.types.Object, parent_yaw: bpy.types.Object,
                                    col: bpy.types.Collection) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Manual counterbalanced Bell Type M-7 tail compartment (clear aft glazing + spring yoke)."""
    # In Station_tail_Root frame: +Y is forward toward fuselage, -Y is aft out tail glazing!
    eye_ref = (0.0, 0.36, 0.14)
    mb = kit.MeshBuilder(default_double_sided=True)

    # Tapered aft tail glazing cone (-Y aft) with clear wrap-around Plexiglas
    stations_y = ((0.52, 0.44, 0.42), (0.14, 0.40, 0.38), (-0.22, 0.32, 0.30), (-0.48, 0.18, 0.18))
    rings = [
        [(rx * math.cos(math.tau * k / 16), y, rz * math.sin(math.tau * k / 16)) for k in range(16)]
        for y, rx, rz in stations_y
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    # Structural ribs placed strictly off centerline (never blocking X=0!)
    for ang_d in (-145, -72, -32, 32, 72, 145):
        a = math.radians(ang_d)
        mb.tube([(rx * 0.96 * math.sin(a), y, rz * 0.96 * math.cos(a)) for y, rx, rz in stations_y],
                0.011, "ana611_interior_green", segs=6)
    mb.ring((0.0, 0.50, 0.0), (0.0, 1.0, 0.0), 0.43, 0.018, "zinc_chromate_yellow", segs=20, tube_segs=6)
    # Tail compartment floor, crouched seat pad & 600-rpg electric feed booster chutes
    mb.box((0.0, 0.24, -0.34), (0.64, 0.62, 0.032), "ana611_interior_green", bevel=0.004)
    mb.box((0.0, 0.38, -0.28), (0.36, 0.30, 0.055), "leather_brown", bevel=0.008)
    for sx in (-0.34, 0.34):
        mb.box((sx, 0.24, -0.14), (0.10, 0.50, 0.16), "aluminum_bare", bevel=0.004)
        mb.brass_belt([(sx * 0.85, 0.22, -0.04), (sx * 0.45, 0.08, -0.02)], cart_len=0.09, cart_r=0.0065, count=5)
    mb.box((-0.34, 0.32, 0.06), (0.08, 0.14, 0.12), "rlm66_dark_grey", bevel=0.003)
    bay = mb.finish("BayInterior_tail_BellM7", parent_root, col, eye_ref=eye_ref)

    # Manual counterbalanced Bell M-7 swing yoke & side coil-spring balancer cylinders on TurretYaw_tail
    ym = kit.MeshBuilder(default_double_sided=True)
    for sx in (-0.21, 0.21):
        ym.cyl((sx, -0.08, -0.22), (sx, 0.06, 0.02), 0.022, 0.022, "steel_machined", segs=12)
        ym.cyl((sx, -0.14, -0.18), (sx, -0.14, -0.02), 0.028, 0.028, "gunmetal_parkerized", segs=12)
    ym.box((0.0, -0.04, -0.22), (0.44, 0.08, 0.028), "zinc_chromate_yellow", bevel=0.003)
    yoke = ym.finish("TurretYoke_tail_BellM7Manual", parent_yaw, col)
    return bay, yoke


def _build_b25j_waist_extras(sid: str, parent_root: bpy.types.Object, col: bpy.types.Collection,
                             side: int) -> bpy.types.Object:
    """B-25J staggered waist tunnel slipstream wind deflector, wall ammo box & canvas brass bag."""
    s = -1.0 if side < 0 else 1.0
    wx = s * 0.22
    mb = kit.MeshBuilder(default_double_sided=True)
    # Clear acrylic forward wind-deflector lip angled outward at forward edge of waist opening (y = +0.44)
    mb.quad_face([
        (wx, 0.44, -0.18),
        (wx + s * 0.11, 0.34, -0.18),
        (wx + s * 0.11, 0.34, 0.36),
        (wx, 0.44, 0.36),
    ], "perspex_clear", double_sided=True)
    mb.cyl((wx, 0.44, -0.18), (wx, 0.44, 0.36), 0.009, 0.009, "steel_machined", segs=8)
    # Bare aluminum fuselage tunnel ribs + canvas spent-brass catcher bag
    for ry in (-0.42, 0.42):
        mb.box((-s * 0.56, ry, 0.04), (0.04, 0.04, 1.24), "aluminum_bare")
    mb.box((-s * 0.04, 0.24, -0.26), (0.14, 0.22, 0.24), "canvas_olive", bevel=0.012)
    return mb.finish(f"WaistExtras_{sid}_B25J", parent_root, col)


def _build_b25j_glass_nose_extras(sid: str, parent_root: bpy.types.Object, col: bpy.types.Collection,
                                  *, include_norden_cradle: bool = False) -> bpy.types.Object:
    """B-25J framed glass-nose details: starboard fixed .50 M2 breech, kneeling pad & C-1 panel."""
    mb = kit.MeshBuilder(default_double_sided=True)
    # Fixed starboard glass-nose .50 M2 breech tucked along right wall (well clear of centerline!)
    mb.box((0.40, -0.06, -0.14), (0.09, 0.44, 0.12), "gunmetal_parkerized", bevel=0.005)
    mb.cyl((0.40, 0.16, -0.13), (0.40, 0.72, -0.13), 0.022, 0.015, "gunmetal_blued", segs=12)
    mb.box((0.44, -0.24, -0.28), (0.12, 0.24, 0.16), "ana611_interior_green", bevel=0.004)
    # Kneeling cushion behind eye & under-flight-deck crawlway arch
    mb.box((0.0, -0.56, -0.40), (0.42, 0.44, 0.055), "leather_brown", bevel=0.010)
    mb.ring((0.0, -0.54, 0.04), (0.0, 1.0, 0.0), 0.56, 0.020, "zinc_chromate_yellow", segs=22, tube_segs=6)
    if include_norden_cradle:
        # Low-mounted Norden M-9 shock base tucked far below flexible nose-gun sightline
        mb.cyl((0.0, 0.24, -0.40), (0.0, 0.24, -0.26), 0.065, 0.055, "gunmetal_parkerized", segs=16)
        mb.box((0.0, 0.26, -0.22), (0.12, 0.13, 0.075), "gunmetal_blued", bevel=0.006)
        # Rubberized nose-tip flexible ball-socket collar around bore exit
        mb.ring((0.0, 0.78, 0.01), (0.0, 1.0, 0.0), 0.075, 0.022, "rubber_grip", segs=20, tube_segs=8)
    return mb.finish(f"NoseExtras_{sid}_B25J", parent_root, col)


def main() -> int:
    gunners = _load_json(AIRCRAFT_DIR / "gunners.json")
    bombing = _load_json(AIRCRAFT_DIR / "bombing.json")
    mounts = {m["name"]: m for m in gunners["mounts"]}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("B25J_Stations")
    bpy.context.scene.collection.children.link(col)

    # 1. top — Bendix Model R forward dorsal turret (2x .50 M2, N-6A)
    m_top = mounts["top"]
    h_top = kit.create_station_hierarchy(
        "top", kit.body_to_blender(m_top["pivot"]), col,
        start_az_deg=float(m_top.get("startAzimuthDeg", 180.0)),
        start_el_deg=float(m_top.get("startElevationDeg", 10.0)),
    )
    _build_bendix_dorsal_cupola(h_top["yaw"], h_top["pitch"], col)
    lat_top = m_top["barrelLateralOffsetsM"]
    w_top = kit.build_weapon_m2_50_twin(
        "top", h_top["pitch"], col,
        barrel_spacing=abs(lat_top[1] - lat_top[0]),
        barrel_length=float(m_top["barrelLengthM"]),
    )
    kit.build_sight_reflector_fixed(
        "top", h_top["pitch"], col, variant="n6a",
        sight_origin=w_top["recommended_sight_origin"],
    )
    kit.create_empty("EyeTrack_top", w_top["recommended_eye_track"], h_top["pitch"], col, display_size=0.09)

    # 2. tail — Bell Type M-7 manual counterbalanced tail compartment (2x .50 M2, N-8)
    m_tail = mounts["tail"]
    h_tail = kit.create_station_hierarchy(
        "tail", kit.body_to_blender(m_tail["pivot"]), col,
        start_az_deg=float(m_tail.get("startAzimuthDeg", 180.0)),
        start_el_deg=float(m_tail.get("startElevationDeg", 0.0)),
    )
    _build_bell_m7_tail_compartment(h_tail["root"], h_tail["yaw"], col)
    lat_tail = m_tail["barrelLateralOffsetsM"]
    w_tail = kit.build_weapon_m2_50_twin(
        "tail", h_tail["pitch"], col,
        barrel_spacing=abs(lat_tail[1] - lat_tail[0]),
        barrel_length=float(m_tail["barrelLengthM"]),
    )
    kit.build_sight_reflector_fixed(
        "tail", h_tail["pitch"], col, variant="n8",
        sight_origin=w_tail["recommended_sight_origin"],
    )
    kit.create_empty("EyeTrack_tail", w_tail["recommended_eye_track"], h_tail["pitch"], col, display_size=0.09)

    # 3 & 4. waist_l / waist_r — Staggered open-slipstream waist pintles
    for sid, side_sign in (("waist_l", -1), ("waist_r", 1)):
        m_w = mounts[sid]
        h_w = kit.create_station_hierarchy(
            sid, kit.body_to_blender(m_w["pivot"]), col,
            start_az_deg=float(m_w.get("startAzimuthDeg", -90.0 * (-side_sign))),
            start_el_deg=float(m_w.get("startElevationDeg", 0.0)),
        )
        kit.build_waist_window_bay(sid, h_w["root"], col, side=side_sign, paint="ana611_interior_green", glazed=False)
        _build_b25j_waist_extras(sid, h_w["root"], col, side_sign)
        w_w = kit.build_weapon_m2_50_single(sid, h_w["pitch"], col, barrel_length=float(m_w["barrelLengthM"]))
        kit.build_sight_ring_and_bead(sid, h_w["pitch"], col, sight_origin=w_w["recommended_sight_origin"])
        kit.create_empty(f"EyeTrack_{sid}", w_w["recommended_eye_track"], h_w["pitch"], col, display_size=0.09)

    # 5. nose — Flexible glass-nose ball-socket .50 M2
    m_nose = mounts["nose"]
    h_nose = kit.create_station_hierarchy(
        "nose", kit.body_to_blender(m_nose["pivot"]), col,
        start_az_deg=float(m_nose.get("startAzimuthDeg", 0.0)),
        start_el_deg=float(m_nose.get("startElevationDeg", 0.0)),
    )
    kit.build_glazed_nose_bay("nose", h_nose["root"], col, paint="ana611_interior_green")
    _build_b25j_glass_nose_extras("nose", h_nose["root"], col, include_norden_cradle=True)
    w_nose = kit.build_weapon_m2_50_single("nose", h_nose["pitch"], col, barrel_length=float(m_nose["barrelLengthM"]))
    kit.build_sight_ring_and_bead("nose", h_nose["pitch"], col, sight_origin=w_nose["recommended_sight_origin"])
    kit.create_empty("EyeTrack_nose", w_nose["recommended_eye_track"], h_nose["pitch"], col, display_size=0.09)

    # 6. bombardier — Framed glass-nose Norden M-9 station (anchored to exact bombing.json eyeBody!)
    eye_bl = kit.body_to_blender(bombing["station"]["eyeBody"])
    look_bl = kit.body_to_blender(bombing["station"]["lookDirBody"])
    eye_off = (0.0, -0.30, 0.16)
    bomb_root_loc = (eye_bl[0] - eye_off[0], eye_bl[1] - eye_off[1], eye_bl[2] - eye_off[2])
    b_root = kit.create_empty("Station_bombardier_Root", bomb_root_loc, None, col, display_size=0.14)
    kit.build_bombardier_station(
        "bombardier", b_root, col,
        sight_kind="NordenM9", paint="ana611_interior_green",
        eye_offset=eye_off, look_dir=look_bl,
    )
    _build_b25j_glass_nose_extras("bombardier", b_root, col, include_norden_cradle=False)

    bpy.context.view_layer.update()
    kit.export_stations_glb(OUT_GLB, list(col.objects))

    tris = 0
    for obj in col.objects:
        if obj.type == "MESH":
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            tris += sum(max(0, len(f.verts) - 2) for f in bm.faces)
            bm.free()
    size_kb = OUT_GLB.stat().st_size / 1024.0
    print(f"Wrote {OUT_GLB} (6 stations, {tris:,} tris, {size_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
