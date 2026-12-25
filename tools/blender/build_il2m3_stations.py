"""Procedural ADR-0015 3D rear gunner station for Ilyushin Il-2M3 Shturmovik (Spec 0011 W3-04 / Spec 0095).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/il2m3/model/il2m3_stations.glb` with 1 station:
  - `rear` (VUB-3 open slipstream semi-turret: flexible 12.7 mm Berezin UBT
            heavy machine gun with 150-rd belt box, ring-and-bead AA sight,
            curved steel VUB-3 traverse arc, canvas hammock sling seat, open
            rear greenhouse coaming, and forward 12 mm steel armoured divider
            bulkhead separating pilot and rear gunner).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_il2m3_stations.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gunner_station_kit import (  # noqa: E402
    MeshBuilder,
    body_to_blender,
    build_sight_ring_and_bead,
    build_weapon_m2_50_single,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/il2m3/model/il2m3_stations.glb"


def _build_vub3_rear_gunner_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Authentic 1944 VVS Il-2M3 open rear gunner bay with VUB-3 semi-turret rail & canvas sling seat.

    Local frame of `Station_rear_Root` sits at Blender `(0.0, -2.075, +0.745)`:
      `+Y` is forward toward the pilot's armoured bulkhead (`y = +0.92`),
      `-Y` is aft toward the tail (`startAzimuthDeg = 180`, `startElevationDeg = 22`).
    All aft structure behind the pivot stays strictly below `z = -0.06` so both
    `EyeTrack_rear` and `EyeAds_rear` enjoy a completely unobstructed rear hemisphere.
    """
    eye_ref = (0.0, 0.38, 0.16)
    mb = MeshBuilder(default_double_sided=True)

    # 1. Forward partial angular steel greenhouse hood covering the front of the gunner bay (open aft at y <= +0.18!)
    can_sts = (
        (0.92, 0.37, 0.25, -0.26, 0.30),
        (0.54, 0.36, 0.24, -0.26, 0.28),
        (0.18, 0.34, 0.22, -0.26, 0.24),
    )
    rings = [
        [(-w_b, y_s, z_b), (-w_t, y_s, z_t), (w_t, y_s, z_t), (w_b, y_s, z_b)]
        for y_s, w_b, w_t, z_b, z_t in can_sts
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=False)
    for ring in rings:
        mb.tube(ring, 0.015, "rlm66_dark_grey", segs=6)
    for k in range(4):
        mb.tube([r[k] for r in rings], 0.014, "rlm66_dark_grey", segs=6)

    # 2. Curved VUB-3 semicircular steel traverse rail & vertical trunnion stanchions (strictly below pivot z <= -0.08)
    rail_pts = [
        (0.28 * math.sin(math.radians(-62 + 124 * i / 14)),
         -0.05 - 0.14 * math.cos(math.radians(-62 + 124 * i / 14)),
         -0.11)
        for i in range(15)
    ]
    mb.tube(rail_pts, 0.016, "steel_machined", segs=10)
    for rx in (-0.26, 0.26):
        mb.cyl((rx, -0.11, -0.38), (rx, -0.11, -0.11), 0.015, 0.015, "rlm66_dark_grey", segs=8)
    # Central pintle column anchoring the VUB-3 gun cradle down to the aft structural frame
    mb.cyl((0.0, -0.02, -0.44), (0.0, -0.02, -0.12), 0.024, 0.020, "steel_machined", segs=12)

    # 3. Birch-plywood & A-14 steel-grey rear cockpit deck, sidewalls, and aft slipstream coaming collar
    mb.box((0.0, 0.36, -0.52), (0.68, 1.18, 0.032), "rlm66_dark_grey", bevel=0.004)
    for sx in (-0.35, 0.35):
        mb.box((sx, 0.36, -0.37), (0.032, 1.16, 0.32), "rlm66_dark_grey")
        # Sidewall structural longerons
        mb.box((sx * 0.94, 0.36, -0.25), (0.024, 1.12, 0.028), "raf_grey_green")
    # Rounded aft open cockpit rim lip below gun arc (z = -0.22)
    aft_rim = [
        (0.34 * math.sin(math.radians(-90 + 180 * i / 14)),
         -0.12 - 0.14 * math.cos(math.radians(-90 + 180 * i / 14)),
         -0.21)
        for i in range(15)
    ]
    mb.tube(aft_rim, 0.018, "leather_brown", segs=8)

    # 4. Authentic Il-2M3 rear gunner canvas strap sling seat suspended between sidewalls (facing aft!)
    mb.box((0.0, 0.44, -0.36), (0.38, 0.24, 0.026), "canvas_olive", bevel=0.006)
    for sx in (-0.21, 0.21):
        mb.cyl((sx, 0.44, -0.36), (sx * 1.58, 0.44, -0.25), 0.011, 0.011, "canvas_olive", segs=8)
    # Footrest stirrup bar aft of sling seat
    mb.cyl((-0.24, 0.16, -0.48), (0.24, 0.16, -0.48), 0.012, 0.012, "steel_machined", segs=8)

    # 5. 150-round 12.7 mm UBT steel ammunition box, brass feed chute, and spent-casing canvas bag
    mb.box((-0.24, 0.14, -0.26), (0.12, 0.34, 0.20), "rlm66_dark_grey", bevel=0.005)
    mb.box((-0.24, 0.14, -0.155), (0.125, 0.35, 0.016), "steel_machined", bevel=0.002)
    mb.tube([(-0.22, 0.06, -0.16), (-0.15, -0.01, -0.11), (-0.08, -0.02, -0.07)],
            0.020, "aluminum_bare", segs=8)
    mb.box((0.20, -0.04, -0.28), (0.11, 0.18, 0.16), "canvas_olive", bevel=0.008)

    # 6. Forward 12 mm steel pilot-to-gunner armoured divider bulkhead + RSI-4 intercom box (+Y = 0.90)
    mb.box((0.0, 0.90, -0.18), (0.64, 0.036, 0.64), "rlm66_dark_grey", bevel=0.005)
    mb.box((0.18, 0.86, -0.12), (0.14, 0.055, 0.12), "gunmetal_parkerized", bevel=0.004)
    mb.cyl((0.15, 0.83, -0.10), (0.15, 0.82, -0.10), 0.012, 0.012, "brass_casings", segs=10)

    obj = mb.finish("BayInterior_rear_VUB3", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("Il2m3Stations")
    bpy.context.scene.collection.children.link(col)

    # Rear VUB-3 open semi-turret: 1x 12.7 mm Berezin UBT (barrel 0.88 m, startAz=180, startEl=22)
    h_rear = create_station_hierarchy(
        "rear",
        body_to_blender((-2.075, 0.0, -0.745)),
        col,
        start_az_deg=180.0,
        start_el_deg=22.0,
    )
    w_rear = build_weapon_m2_50_single("rear", h_rear["pitch"], col, barrel_length=0.88)
    build_sight_ring_and_bead("rear", h_rear["pitch"], col, sight_origin=w_rear["recommended_sight_origin"])
    create_empty("EyeTrack_rear", w_rear["recommended_eye_track"], h_rear["pitch"], col, display_size=0.09)
    _build_vub3_rear_gunner_bay(h_rear["root"], col)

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
