"""Procedural ADR-0015 3D non-pilot crew stations for Junkers Ju 52/3m g4e (Spec 0107 / ADR-0058).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/ju52-3m/model/ju52-3m_stations.glb` with 2 stations:
  - `dorsal`     (B-Stand: Corrugated Wellblech open dorsal Drehkranz D 30 ring,
                  1x 7.92 mm MG 15 w/ animated 75-rd Doppeltrommel MagazineDrum_dorsal,
                  curved Perspex slipstream windscreen, Kreiskorn + Windfahnenkorn sight)
  - `bombardier` (Corrugated RLM 02 cabin floor-hatch Goerz Gv 219d bombsight station
                  with open ventral sighting cutout fixing the 100%-pitch-black belly)

Run:
    flock /tmp/iron-skies-blender.lock blender --background \\
        --python tools/blender/build_ju52_3m_stations.py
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
    build_open_dorsal_ring,
    build_sight_weathervane,
    build_weapon_mg15,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/ju52-3m/model/ju52-3m_stations.glb"


def _build_dorsal_wellblech_surround(root: bpy.types.Object, col: bpy.types.Collection) -> None:
    """Corrugated Wellblech roof coaming, windscreen struts & spare 75-rd Doppeltrommel drum rack."""
    mb = MeshBuilder(default_double_sided=True)
    # Flat corrugated Wellblech cabin roof wings flanking the open dorsal gun ring (below z=-0.04)
    for sx in (-1.0, 1.0):
        mb.box((sx * 0.66, 0.0, -0.06), (0.36, 1.36, 0.026), "corrugated_alu")
        for k in range(6):
            rx = sx * (0.50 + k * 0.06)
            mb.cyl((rx, -0.66, -0.045), (rx, 0.66, -0.045), 0.008, 0.008, "corrugated_alu", segs=6)
    # Windscreen tubular support frame on the forward (+Y) curved Perspex windscreen
    ws_top = [(0.45 * math.sin(math.radians(-60 + 120 * j / 8)), 0.45 * math.cos(math.radians(-60 + 120 * j / 8)), 0.24)
              for j in range(9)]
    mb.tube(ws_top, 0.011, "rlm02_grau", segs=6)
    for end_pt in (ws_top[0], ws_top[-1]):
        mb.cyl((end_pt[0], end_pt[1], -0.03), end_pt, 0.011, 0.011, "rlm02_grau", segs=6)

    # Spare 75-rd Doppeltrommel 15 twin saddle drums racked along the interior RLM 02 tub wall
    for sx_s in (-1.0, 1.0):
        for dy in (-0.14, 0.14):
            cx = sx_s * 0.36
            mb.box((cx, dy, -0.26), (0.04, 0.16, 0.03), "rlm02_grau")
            for oy in (-0.055, 0.055):
                mb.cyl((cx - sx_s * 0.02, dy + oy, -0.24), (cx + sx_s * 0.02, dy + oy, -0.24),
                       0.052, 0.052, "gunmetal_blued", segs=14)
    mb.finish("BayDetails_dorsal_Wellblech", root, col)


def _build_bombardier_floor_hatch(root: bpy.types.Object, col: bpy.types.Collection) -> dict[str, bpy.types.Object]:
    """Corrugated RLM 02 Ju 52 cabin floor-hatch Goerz Gv 219d bombardier bay (0% pitch-black blockage)."""
    eye_local = (0.0, 0.0, 0.0)
    look_dir = Vector((0.0, 0.34, -0.94)).normalized()  # matches bombing.json lookDirBody [0.34, 0.0, 0.94]
    eye_ref = (0.0, -0.10, 0.08)

    mb = MeshBuilder(default_double_sided=True)
    # Rectangular corrugated Ju 52 cabin enclosure (walls + roof + aft/fwd cabin bulkheads)
    # Floor at z = -0.38 has a GENUINE OPEN VENTRAL HATCH centered around the downward sightline!
    # At z = -0.38: t = 0.38 / 0.94 = 0.404 m -> ray hits floor plane at y = 0.404 * 0.34 = +0.137 m.
    # Leave a generous open rectangular hatch: x in [-0.26, +0.26], y in [-0.14, +0.46]!
    z_fl = -0.38
    z_rf = 0.88
    hw = 0.78

    # Aft floor deck (y = -1.10..-0.14) + forward floor deck (y = +0.46..+1.05) + port/stbd side floor strips
    mb.box((0.0, -0.62, z_fl), (hw * 2.0, 0.96, 0.032), "rlm02_grau", bevel=0.004)
    mb.box((0.0, 0.76, z_fl), (hw * 2.0, 0.60, 0.032), "rlm02_grau", bevel=0.004)
    for sx in (-1.0, 1.0):
        mb.box((sx * 0.52, 0.16, z_fl), (0.52, 0.62, 0.032), "rlm02_grau", bevel=0.004)
        # Corrugated Wellblech cabin sidewalls with longitudinal flutes
        mb.box((sx * hw, -0.02, 0.25), (0.032, 2.16, z_rf - z_fl), "rlm02_grau")
        for k in range(10):
            fz = z_fl + 0.10 + k * 0.12
            mb.cyl((sx * (hw - 0.02), -1.06, fz), (sx * (hw - 0.02), 1.02, fz), 0.011, 0.011, "corrugated_alu", segs=6)
        # Cabin side observation windows (upper wall)
        mb.quad_face([(sx * (hw - 0.022), -0.30, 0.38), (sx * (hw - 0.022), 0.30, 0.38),
                      (sx * (hw - 0.022), 0.30, 0.68), (sx * (hw - 0.022), -0.30, 0.68)],
                     "perspex_clear", double_sided=True)

    # Corrugated cabin ceiling & structural transverse frame hoops
    mb.box((0.0, -0.02, z_rf), (hw * 2.0, 2.16, 0.032), "rlm02_grau")
    for ry in (-0.90, -0.30, 0.52, 0.96):
        mb.tube([(-hw + 0.03, ry, z_fl + 0.02), (-hw + 0.03, ry, z_rf - 0.02),
                 (hw - 0.03, ry, z_rf - 0.02), (hw - 0.03, ry, z_fl + 0.02)], 0.020, "corrugated_alu", segs=6)

    # Aft DSAC-250 vertical bomb-cell bulkhead wall (y = -1.08) + forward flight-deck bulkhead (y = +1.04)
    mb.box((0.0, -1.08, 0.25), (hw * 2.0, 0.04, z_rf - z_fl), "rlm02_grau")
    mb.box((0.0, 1.04, 0.25), (hw * 2.0, 0.04, z_rf - z_fl), "rlm66_dark_grey")
    # Prone brown-leather chest mattress aft of the open hatch
    mb.box((0.0, -0.60, z_fl + 0.05), (0.48, 0.82, 0.068), "leather_brown", bevel=0.012)

    # Rolled corrugated-aluminum floor hatch coaming frame & hinged hatch lid folded aside
    hatch_pts = [(-0.26, -0.14, z_fl + 0.02), (0.26, -0.14, z_fl + 0.02),
                 (0.26, 0.46, z_fl + 0.02), (-0.26, 0.46, z_fl + 0.02)]
    mb.tube(hatch_pts, 0.018, "corrugated_alu", segs=8, closed=True)
    mb.box((-0.44, 0.16, z_fl + 0.16), (0.028, 0.58, 0.30), "corrugated_alu", bevel=0.004)

    # Detailed Goerz Gv 219d (Fl. 52375-1) mechanical drift/angle optical bombsight flanking the open hatch
    # Guide rails sit along x = +-0.22 m (cleanly outside the center ray at x=0!)
    for sx in (-0.22, 0.22):
        mb.cyl((sx, -0.10, z_fl + 0.05), (sx, 0.42, z_fl + 0.05), 0.012, 0.012, "gunmetal_parkerized", segs=10)
        mb.cyl((sx, 0.16, z_fl + 0.05), (sx, 0.16, z_fl + 0.24), 0.013, 0.013, "steel_machined", segs=10)
    # Forward brass altitude/airspeed setting bar & vernier drum (at y = +0.42, well forward of ray y = +0.14!)
    mb.cyl((-0.23, 0.42, z_fl + 0.14), (0.23, 0.42, z_fl + 0.14), 0.014, 0.014, "brass_casings", segs=12)
    mb.cyl((0.22, 0.16, z_fl + 0.24), (0.29, 0.16, z_fl + 0.24), 0.028, 0.028, "brass_casings", segs=16)
    mb.box((0.40, 0.16, z_fl + 0.16), (0.14, 0.26, 0.18), "rlm66_dark_grey", bevel=0.004)
    mb.cyl((0.33, 0.18, z_fl + 0.20), (0.32, 0.18, z_fl + 0.20), 0.010, 0.010, "warning_lamp_red", segs=10)

    bay = mb.finish("BayInterior_bombardier_GoerzGv219", root, col, eye_ref=eye_ref)
    ensure_inward_normals(bay, eye_ref)

    look_rot = _dir_to_euler_bl(look_dir)
    eye_track = create_empty("EyeTrack_bombardier", eye_local, root, col, rotation_euler=look_rot, display_size=0.09)
    eye_ads = create_empty("EyeAds_bombardier", tuple(Vector(eye_local) + look_dir * 0.16), root, col,
                           rotation_euler=look_rot, display_size=0.07)
    return {"bay": bay, "eye_track": eye_track, "eye_ads": eye_ads}


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("Ju52Stations")
    bpy.context.scene.collection.children.link(col)

    # 1. Open dorsal B-Stand (1x 7.92 mm MG 15, 75-rd Doppeltrommel MagazineDrum_dorsal, Kreiskorn + Windfahnenkorn)
    h_dorsal = create_station_hierarchy("dorsal", body_to_blender((-1.38, 0.0, -1.92)), col, start_az_deg=180.0, start_el_deg=25.0)
    w_dorsal = build_weapon_mg15("dorsal", h_dorsal["pitch"], col, barrel_length=0.79)
    build_sight_weathervane("dorsal", h_dorsal["pitch"], col, sight_origin=w_dorsal["recommended_sight_origin"])
    create_empty("EyeTrack_dorsal", w_dorsal["recommended_eye_track"], h_dorsal["pitch"], col, display_size=0.09)
    build_open_dorsal_ring("dorsal", h_dorsal["root"], col, paint="rlm02_grau", corrugated=True)
    _build_dorsal_wellblech_surround(h_dorsal["root"], col)

    # 2. Bombardier (Corrugated cabin floor-hatch Goerz Gv 219d)
    b_root = create_empty("Station_bombardier_Root", body_to_blender((0.60, 0.0, 0.55)), None, col, display_size=0.14)
    _build_bombardier_floor_hatch(b_root, col)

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
