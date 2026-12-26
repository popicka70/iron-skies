"""Build first-person 3D non-pilot crew & gunner stations for B-26B Marauder (Spec 0099, Protected ADR-0015).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials via `gunner_station_kit.py`
(Protected ADR-0015, zero external meshes or images). See `LICENSE-ASSETS.md`.

Builds `game/assets/aircraft/b26b/model/b26b_stations.glb` covering all 6 playable
non-pilot stations of the Martin B-26B-55-MA Marauder (`42-96142` "Dee-Feater",
ADR-0050 / Spec 0099 — no ventral tunnel gun, deleted at B-26B-10-MA):
  1. `top`        — Martin Model 250CE electric dorsal turret (2x .50 M2, N-6)
  2. `tail`       — Hydraulically boosted Bell Type M-6 tail turret (2x .50 M2, N-8, rigid dome)
  3. `waist_l`    — Port recessed circular-fuselage open waist hatch (1x .50 M2, ring-and-bead)
  4. `waist_r`    — Starboard recessed circular-fuselage open waist hatch (1x .50 M2, ring-and-bead)
  5. `nose`       — Bullet-nose flexible ball-socket .50 M2 (ring-and-bead)
  6. `bombardier` — Unobstructed bullet-nose Norden M-9 bombardier station

Run:
    flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_b26b_stations.py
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
AIRCRAFT_DIR = REPO_ROOT / "game" / "assets" / "aircraft" / "b26b"
OUT_GLB = AIRCRAFT_DIR / "model" / "b26b_stations.glb"


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _build_martin_250ce_extras(parent_yaw: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Martin 250CE rotating lower armor skirt, 400-rd booster boxes & amplidyne control panel."""
    mb = kit.MeshBuilder(default_double_sided=True)
    # Rotating lower steel armor ring skirt around turret waist
    mb.ring((0.0, 0.0, -0.10), (0.0, 0.0, 1.0), 0.47, 0.016, "steel_machined", segs=24, tube_segs=6)
    # Twin lower-front 400-rd ammo cans with electric belt boosters
    for sx in (-0.31, 0.31):
        mb.box((sx, 0.08, -0.22), (0.14, 0.24, 0.20), "ana611_interior_green", bevel=0.005)
        mb.cyl((sx, 0.08, -0.09), (sx, 0.08, -0.04), 0.036, 0.036, "gunmetal_parkerized", segs=12)
    # Amplidyne power control box with red power lamp
    mb.box((0.34, -0.22, -0.24), (0.08, 0.16, 0.14), "rlm66_dark_grey", bevel=0.003)
    mb.cyl((0.30, -0.24, -0.19), (0.27, -0.24, -0.19), 0.010, 0.010, "warning_lamp_red", segs=10)
    return mb.finish("TurretExtras_top_Martin250CE", parent_yaw, col)


def _build_bell_m6_tail_turret(parent_root: bpy.types.Object, parent_yaw: bpy.types.Object,
                               col: bpy.types.Collection) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Hydraulically boosted Bell Type M-6 tail turret (rigid Plexiglas dome + hydraulic drive)."""
    # In Station_tail_Root frame: +Y is forward into circular Marauder aft fuselage, -Y is aft glazing!
    eye_ref = (0.0, 0.36, 0.14)
    mb = kit.MeshBuilder(default_double_sided=True)

    # Rigid blunt-rounded Plexiglas Bell M-6 tail dome (-Y aft)
    stations_y = ((0.56, 0.48, 0.46), (0.16, 0.44, 0.42), (-0.24, 0.36, 0.34), (-0.54, 0.20, 0.20))
    rings = [
        [(rx * math.cos(math.tau * k / 18), y, rz * math.sin(math.tau * k / 18)) for k in range(18)]
        for y, rx, rz in stations_y
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    # Frame bows off centerline (leaving central bulletproof viewing pane 100% unobstructed)
    for ang_d in (-145, -75, -34, 34, 75, 145):
        a = math.radians(ang_d)
        mb.tube([(rx * 0.96 * math.sin(a), y, rz * 0.96 * math.cos(a)) for y, rx, rz in stations_y],
                0.012, "ana611_interior_green", segs=6)
    mb.ring((0.0, 0.54, 0.0), (0.0, 1.0, 0.0), 0.47, 0.020, "aluminum_bare", segs=22, tube_segs=6)
    # Sloped bulletproof viewing glass surround & aft 800-rpg booster tracks
    mb.box((0.0, 0.28, -0.36), (0.72, 0.66, 0.035), "ana611_interior_green", bevel=0.004)
    for sx in (-0.36, 0.36):
        mb.box((sx, 0.26, -0.16), (0.11, 0.54, 0.18), "aluminum_bare", bevel=0.004)
        mb.brass_belt([(sx * 0.84, 0.24, -0.05), (sx * 0.48, 0.08, -0.02)], cart_len=0.095, cart_r=0.0068, count=5)
    bay = mb.finish("BayInterior_tail_BellM6", parent_root, col, eye_ref=eye_ref)

    # Bell-Sundstrand hydraulic boost pump, manifold, armor blast shield & seated gunner cushion on TurretYaw_tail
    ym = kit.MeshBuilder(default_double_sided=True)
    # Steel armor divider below sightline shielding seated gunner from twin .50 breeches
    ym.box((0.0, -0.12, -0.16), (0.36, 0.020, 0.20), "steel_machined", bevel=0.003)
    # Bell-Sundstrand hydraulic boost pump & braided pressure lines (starboard lower)
    ym.cyl((0.26, -0.14, -0.28), (0.26, -0.14, -0.10), 0.055, 0.055, "gunmetal_parkerized", segs=14)
    ym.cyl((0.26, -0.14, -0.10), (0.26, -0.14, -0.06), 0.022, 0.022, "brass_casings", segs=12)
    ym.tube([(0.24, -0.14, -0.08), (0.18, -0.10, -0.12), (0.08, -0.06, -0.16)], 0.009, "brass_casings", segs=6)
    # Seated gunner leather cushion & back pad
    ym.box((0.0, -0.36, -0.26), (0.36, 0.28, 0.045), "leather_brown", bevel=0.008)
    ym.box((0.0, -0.48, -0.06), (0.34, 0.04, 0.30), "canvas_olive", bevel=0.006)
    # Hydraulic power status panel
    ym.box((-0.28, -0.18, -0.16), (0.07, 0.14, 0.12), "rlm66_dark_grey", bevel=0.003)
    ym.cyl((-0.24, -0.20, -0.12), (-0.21, -0.20, -0.12), 0.009, 0.009, "warning_lamp_red", segs=10)
    carriage = ym.finish("TurretCarriage_tail_BellM6Hydraulic", parent_yaw, col)
    return bay, carriage


def _build_b26b_waist_extras(sid: str, parent_root: bpy.types.Object, col: bpy.types.Collection,
                             side: int) -> bpy.types.Object:
    """Marauder circular-section aluminum fuselage frames, overhead gravity ammo track & brass chute."""
    s = -1.0 if side < 0 else 1.0
    mb = kit.MeshBuilder(default_double_sided=True)
    # Circular Marauder cross-section ring segments curving cleanly overhead and underfoot
    for ry in (-0.52, 0.52):
        arc_pts = [
            (-s * (0.24 + 0.56 * (1.0 - math.cos(a))), ry, 0.64 * math.sin(a))
            for a in (math.radians(-70 + 140 * i / 8) for i in range(9))
        ]
        mb.tube(arc_pts, 0.017, "aluminum_bare", segs=6)
    # Overhead 240-rd gravity ammunition feed track curving down toward mount
    mb.tube([(-s * 0.18, -0.26, 0.50), (s * 0.02, -0.18, 0.38), (s * 0.08, -0.08, 0.16)],
            0.024, "zinc_chromate_yellow", segs=8)
    mb.box((-s * 0.06, 0.24, -0.28), (0.14, 0.22, 0.24), "canvas_olive", bevel=0.012)
    return mb.finish(f"WaistExtras_{sid}_B26B", parent_root, col)


def _build_b26b_bullet_nose_extras(sid: str, parent_root: bpy.types.Object, col: bpy.types.Collection,
                                   *, include_ball_collar: bool = False) -> bpy.types.Object:
    """Streamlined circular cigar-nose B-26B Marauder rings, kneeling pad & side panels."""
    mb = kit.MeshBuilder(default_double_sided=True)
    # Circular Marauder aft nose bulkhead ring & kneeling cushion
    mb.ring((0.0, -0.52, 0.02), (0.0, 1.0, 0.0), 0.54, 0.022, "zinc_chromate_yellow", segs=24, tube_segs=6)
    mb.box((0.0, -0.54, -0.40), (0.40, 0.42, 0.055), "leather_brown", bevel=0.010)
    mb.box((-0.44, -0.24, -0.20), (0.10, 0.34, 0.18), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.44, -0.24, -0.20), (0.10, 0.34, 0.18), "ana611_interior_green", bevel=0.004)
    if include_ball_collar:
        mb.ring((0.0, 0.62, 0.01), (0.0, 1.0, 0.0), 0.072, 0.022, "rubber_grip", segs=20, tube_segs=8)
        mb.box((-0.26, -0.16, -0.32), (0.14, 0.24, 0.18), "ana611_interior_green", bevel=0.005)
    return mb.finish(f"NoseExtras_{sid}_B26B", parent_root, col)


def main() -> int:
    gunners = _load_json(AIRCRAFT_DIR / "gunners.json")
    bombing = _load_json(AIRCRAFT_DIR / "bombing.json")
    mounts = {m["name"]: m for m in gunners["mounts"]}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("B26B_Stations")
    bpy.context.scene.collection.children.link(col)

    # 1. top — Martin Model 250CE aft-dorsal electric turret (2x .50 M2, N-6)
    m_top = mounts["top"]
    h_top = kit.create_station_hierarchy(
        "top", kit.body_to_blender(m_top["pivot"]), col,
        start_az_deg=float(m_top.get("startAzimuthDeg", 0.0)),
        start_el_deg=float(m_top.get("startElevationDeg", 12.0)),
    )
    kit.build_turret_martin_250ce("top", h_top["yaw"], col, paint="ana611_interior_green", seat_parent=h_top["pitch"])
    _build_martin_250ce_extras(h_top["yaw"], col)
    lat_top = m_top["barrelLateralOffsetsM"]
    w_top = kit.build_weapon_m2_50_twin(
        "top", h_top["pitch"], col,
        barrel_spacing=abs(lat_top[1] - lat_top[0]),
        barrel_length=float(m_top["barrelLengthM"]),
    )
    kit.build_sight_reflector_fixed(
        "top", h_top["pitch"], col, variant="n6",
        sight_origin=w_top["recommended_sight_origin"],
    )
    kit.create_empty("EyeTrack_top", w_top["recommended_eye_track"], h_top["pitch"], col, display_size=0.09)

    # 2. tail — Powered Bell Type M-6 hydraulic tail turret (2x .50 M2, N-8)
    m_tail = mounts["tail"]
    h_tail = kit.create_station_hierarchy(
        "tail", kit.body_to_blender(m_tail["pivot"]), col,
        start_az_deg=float(m_tail.get("startAzimuthDeg", 180.0)),
        start_el_deg=float(m_tail.get("startElevationDeg", 0.0)),
    )
    _build_bell_m6_tail_turret(h_tail["root"], h_tail["yaw"], col)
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

    # 3 & 4. waist_l / waist_r — Recessed Marauder open waist hatches
    for sid, side_sign in (("waist_l", -1), ("waist_r", 1)):
        m_w = mounts[sid]
        h_w = kit.create_station_hierarchy(
            sid, kit.body_to_blender(m_w["pivot"]), col,
            start_az_deg=float(m_w.get("startAzimuthDeg", -90.0 * (-side_sign))),
            start_el_deg=float(m_w.get("startElevationDeg", 0.0)),
        )
        kit.build_waist_window_bay(sid, h_w["root"], col, side=side_sign, paint="ana611_interior_green", glazed=False)
        _build_b26b_waist_extras(sid, h_w["root"], col, side_sign)
        w_w = kit.build_weapon_m2_50_single(sid, h_w["pitch"], col, barrel_length=float(m_w["barrelLengthM"]))
        kit.build_sight_ring_and_bead(sid, h_w["pitch"], col, sight_origin=w_w["recommended_sight_origin"])
        kit.create_empty(f"EyeTrack_{sid}", w_w["recommended_eye_track"], h_w["pitch"], col, display_size=0.09)

    # 5. nose — Bullet-nose flexible ball-socket .50 M2
    m_nose = mounts["nose"]
    h_nose = kit.create_station_hierarchy(
        "nose", kit.body_to_blender(m_nose["pivot"]), col,
        start_az_deg=float(m_nose.get("startAzimuthDeg", 0.0)),
        start_el_deg=float(m_nose.get("startElevationDeg", 0.0)),
    )
    kit.build_glazed_nose_bay("nose", h_nose["root"], col, paint="ana611_interior_green")
    _build_b26b_bullet_nose_extras("nose", h_nose["root"], col, include_ball_collar=True)
    w_nose = kit.build_weapon_m2_50_single("nose", h_nose["pitch"], col, barrel_length=float(m_nose["barrelLengthM"]))
    kit.build_sight_ring_and_bead("nose", h_nose["pitch"], col, sight_origin=w_nose["recommended_sight_origin"])
    kit.create_empty("EyeTrack_nose", w_nose["recommended_eye_track"], h_nose["pitch"], col, display_size=0.09)

    # 6. bombardier — Unobstructed bullet-nose Norden M-9 station (anchored to bombing.json eyeBody!)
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
    _build_b26b_bullet_nose_extras("bombardier", b_root, col, include_ball_collar=False)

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
