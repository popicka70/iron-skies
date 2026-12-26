"""Procedural ADR-0015 3D rear observer/gunner station for Polikarpov Po-2 (U-2VS "Night Witches").

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/po2/model/po2_stations.glb` with 1 station:
  - `rear` (Open tandem rear observer/gunner cockpit: Tur-8 circular scarf ring
            mount, flexible 7.62 mm ShKAS machine gun with 500-round ammunition
            box & brass feed belt, K-8T ring-and-bead AA sight, birch-plywood
            fuselage sidewalls & floorboards, padded brown leather cockpit
            coaming rim, folding canvas/wood observer seat, forward inter-cockpit
            plywood bulkhead with front pilot headrest & curved Perspex
            slipstream wind-deflector).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_po2_stations.py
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
    build_weapon_mg81_single,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/po2/model/po2_stations.glb"


def _build_po2_rear_observer_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Authentic 1943-44 Po-2 (U-2VS) open rear observer/gunner cockpit with Tur-8 scarf ring.

    Local frame of `Station_rear_Root` sits at Blender `(0.0, -1.060, +0.720)` (Sim Body `[-1.06, 0.0, -0.72]`):
      `+Y` is forward toward the front pilot cockpit (`y = +0.68`),
      `-Y` is aft toward the tail (`startAzimuthDeg = 180`, `startElevationDeg = 22`).
    All aft structure stays strictly below `z = -0.10` so `EyeTrack_rear` and `EyeAds_rear`
    have a 100% unobstructed aft-upper firing hemisphere.
    """
    eye_ref = (0.0, 0.36, 0.14)
    mb = MeshBuilder(default_double_sided=True)

    # 1. Tur-8 steel scarf ring mounted cleanly around the open rear cockpit coaming (z = -0.125)
    ring_cy = 0.24
    ring_z = -0.125
    ring_pts = [
        (0.275 * math.cos(math.tau * i / 28), ring_cy + 0.305 * math.sin(math.tau * i / 28), ring_z)
        for i in range(28)
    ]
    mb.tube(ring_pts, 0.015, "steel_machined", segs=10, closed=True)
    # Four steel stanchions bolting scarf ring down to birch-plywood longerons
    for ang_d in (-135, -45, 45, 135):
        a = math.radians(ang_d)
        px = 0.275 * math.cos(a)
        py = ring_cy + 0.305 * math.sin(a)
        mb.cyl((px, py, -0.34), (px, py, ring_z), 0.012, 0.012, "rlm66_dark_grey", segs=8)
    # Central pintle column supporting the ShKAS trunnion at local (0, 0, 0)
    mb.cyl((0.0, 0.0, -0.22), (0.0, 0.0, -0.125), 0.020, 0.018, "steel_machined", segs=12)
    mb.cyl((0.0, 0.0, -0.125), (0.0, -0.06, -0.125), 0.016, 0.016, "gunmetal_parkerized", segs=10)

    # 2. Padded brown leather open-cockpit coaming collar wrapping around rim (z = -0.175)
    coam_pts = [
        (0.320 * math.cos(math.tau * i / 28), ring_cy + 0.345 * math.sin(math.tau * i / 28), -0.175)
        for i in range(28)
    ]
    mb.tube(coam_pts, 0.024, "leather_brown", segs=10, closed=True)

    # 3. Forward curved Perspex observer slipstream wind-deflector ahead of observer (+Y = +0.58)
    ws_bot = [
        (0.24 * math.sin(math.radians(-62 + 124 * i / 10)),
         0.52 + 0.08 * math.cos(math.radians(-62 + 124 * i / 10)),
         -0.16)
        for i in range(11)
    ]
    ws_top = [
        (0.20 * math.sin(math.radians(-62 + 124 * i / 10)),
         0.46 + 0.06 * math.cos(math.radians(-62 + 124 * i / 10)),
         0.04)
        for i in range(11)
    ]
    mb.inward_shell([ws_bot, ws_top], "perspex_clear", eye_ref, closed_ring=False)
    mb.tube(ws_top, 0.008, "rlm66_dark_grey", segs=6)
    mb.tube(ws_bot, 0.009, "rlm66_dark_grey", segs=6)
    mb.cyl(ws_bot[0], ws_top[0], 0.008, 0.008, "rlm66_dark_grey", segs=6)
    mb.cyl(ws_bot[-1], ws_top[-1], 0.008, 0.008, "rlm66_dark_grey", segs=6)

    # 4. Birch-plywood & varnished-spruce open rear cockpit sidewalls, floorboard & structural ribs
    mb.box((0.0, 0.24, -0.64), (0.64, 0.86, 0.028), "rlm02_grau", bevel=0.004)
    for fx in (-0.20, -0.07, 0.07, 0.20):
        mb.box((fx, 0.24, -0.62), (0.048, 0.80, 0.012), "leather_brown", bevel=0.002)
    for sx in (-0.33, 0.33):
        mb.box((sx, 0.24, -0.41), (0.026, 0.84, 0.44), "rlm02_grau")
        # Spruce diagonal truss longerons & vertical stations inside plywood walls
        mb.box((sx * 0.94, 0.24, -0.24), (0.022, 0.80, 0.026), "leather_brown")
        mb.box((sx * 0.94, 0.24, -0.56), (0.022, 0.80, 0.026), "leather_brown")
        for ry in (-0.10, 0.14, 0.38, 0.60):
            mb.cyl((sx * 0.94, ry, -0.62), (sx * 0.94, ry, -0.19), 0.011, 0.011, "leather_brown", segs=8)

    # Aft birch-plywood rear deck & bulkhead closing behind the gunner cleanly below z = -0.18
    mb.box((0.0, -0.18, -0.42), (0.64, 0.032, 0.44), "rlm02_grau", bevel=0.004)

    # 5. Forward inter-cockpit plywood bulkhead (+Y = +0.66) + pilot headrest & SPU intercom tube
    mb.box((0.0, 0.66, -0.41), (0.64, 0.036, 0.48), "rlm02_grau", bevel=0.004)
    mb.box((0.0, 0.62, -0.14), (0.20, 0.048, 0.12), "leather_brown", bevel=0.014)
    # Navigator's folding mapboard & flare-pistol rack on port forward wall
    mb.box((-0.18, 0.61, -0.34), (0.22, 0.024, 0.16), "canvas_olive", bevel=0.004)
    mb.box((0.18, 0.61, -0.32), (0.14, 0.055, 0.11), "gunmetal_parkerized", bevel=0.004)
    mb.cyl((0.16, 0.58, -0.30), (0.16, 0.565, -0.30), 0.011, 0.011, "brass_casings", segs=10)

    # 6. Folding plywood/leather observer bench seat (swung clear for standing aft fire)
    mb.box((0.0, 0.36, -0.44), (0.36, 0.24, 0.036), "leather_brown", bevel=0.008)
    for sx in (-0.16, 0.16):
        mb.cyl((sx, 0.36, -0.63), (sx, 0.36, -0.46), 0.012, 0.012, "steel_machined", segs=8)

    # 7. 500-round 7.62 mm ShKAS steel ammunition box, reserve belt case & canvas brass catcher bag
    mb.box((-0.23, 0.12, -0.34), (0.11, 0.30, 0.20), "rlm66_dark_grey", bevel=0.005)
    mb.box((-0.23, 0.12, -0.235), (0.115, 0.31, 0.016), "steel_machined", bevel=0.002)
    mb.tube(
        [(-0.21, 0.04, -0.23), (-0.15, -0.01, -0.16), (-0.09, -0.02, -0.11)],
        0.017,
        "aluminum_bare",
        segs=8,
    )
    mb.box((0.20, 0.06, -0.38), (0.10, 0.18, 0.15), "canvas_olive", bevel=0.008)

    obj = mb.finish("BayInterior_rear_Po2_Tur8", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("Po2Stations")
    bpy.context.scene.collection.children.link(col)

    # Rear observer/gunner Tur-8 scarf ring: 1x 7.62 mm ShKAS (barrel 0.62 m, K-8T ring-and-bead sight)
    # Pivot [-1.06, 0.0, -0.72] and start aim (180 deg, +22 deg) match gunners.json exactly!
    h_rear = create_station_hierarchy(
        "rear",
        body_to_blender((-1.06, 0.0, -0.72)),
        col,
        start_az_deg=180.0,
        start_el_deg=22.0,
    )
    w_rear = build_weapon_mg81_single("rear", h_rear["pitch"], col, barrel_length=0.62)
    build_sight_ring_and_bead("rear", h_rear["pitch"], col, sight_origin=w_rear["recommended_sight_origin"])
    create_empty("EyeTrack_rear", w_rear["recommended_eye_track"], h_rear["pitch"], col, display_size=0.09)
    _build_po2_rear_observer_bay(h_rear["root"], col)

    bpy.context.view_layer.update()
    export_stations_glb(OUT_GLB, list(col.objects))

    tris = 0
    for obj in col.objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            tris += len(obj.data.loop_triangles)
    print(f"[po2] wrote {OUT_GLB} ({OUT_GLB.stat().st_size / 1024.0:.1f} KB, {tris:,} tris, {len(col.objects)} nodes)")


if __name__ == "__main__":
    main()
