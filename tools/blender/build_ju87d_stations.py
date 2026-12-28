"""Procedural ADR-0015 3D non-pilot crew station for Junkers Ju 87 D-5 Stuka (Spec 0011 W3-07 / ADR-0057).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/ju87d/model/ju87d_stations.glb` with 1 station:
  - `rear` (B-Stand Bordfunker / Heckschuetze: GSL-K 81Z curved sliding rail,
            twin 7.92 mm MG 81Z flexible mount, paired rectangular 1,000-rd belt
            boxes & feed chutes, Kreiskorn ring-and-bead AA sight, aft framed
            Stuka greenhouse glazing, FuG 16ZY radio rack & folding gunner seat).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_ju87d_stations.py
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
    build_weapon_mg81z_twin,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/ju87d/model/ju87d_stations.glb"


def _build_stuka_rear_bstand(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Angular RLM 66 Ju 87 D-5 rear B-Stand greenhouse, GSL-K 81Z rail, belt boxes & FuG 16ZY rack."""
    eye_ref = (0.0, 0.34, 0.14)
    mb = MeshBuilder(default_double_sided=True)

    # Tapered flat-panel Ju 87 D-5 rear greenhouse canopy framing (open aft firing cutout around -Y!)
    can_sts = (
        (1.08, 0.36, 0.23, -0.14, 0.31),
        (0.66, 0.34, 0.21, -0.14, 0.25),
        (0.28, 0.30, 0.17, -0.14, 0.20),
    )
    rings = [
        [(-w_b, y_s, z_b), (-w_t, y_s, z_t), (w_t, y_s, z_t), (w_b, y_s, z_b)]
        for y_s, w_b, w_t, z_b, z_t in can_sts
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=False)
    for ring in rings:
        mb.tube(ring, 0.014, "rlm66_dark_grey", segs=6)
    for k in range(4):
        mb.tube([r[k] for r in rings], 0.013, "rlm66_dark_grey", segs=6)
    # Center roof spine bar along top of Stuka rear greenhouse
    mb.tube([(0.0, y_s, z_t) for y_s, _, _, _, z_t in can_sts], 0.011, "rlm66_dark_grey", segs=6)

    # Curved steel GSL-K 81Z (Gleitschienenlafette klein 81Z) transverse sliding arc rail
    rail_pts = [
        (
            0.25 * math.sin(math.radians(-64 + 128 * i / 14)),
            -0.05 - 0.13 * math.cos(math.radians(-64 + 128 * i / 14)),
            -0.08,
        )
        for i in range(15)
    ]
    mb.tube(rail_pts, 0.014, "steel_machined", segs=10)
    for rx in (-0.25, 0.25):
        mb.cyl((rx, -0.10, -0.28), (rx, -0.10, -0.08), 0.013, 0.013, "rlm66_dark_grey", segs=8)

    # Lower RLM 66 fuselage sidewalls, floor pan & rear-facing Bordfunker folding seat (+Y ahead of mount)
    mb.box((0.0, 0.46, -0.44), (0.68, 1.24, 0.032), "rlm66_dark_grey", bevel=0.004)
    for sx in (-0.35, 0.35):
        mb.box((sx, 0.46, -0.29), (0.028, 1.22, 0.28), "rlm66_dark_grey")
    mb.box((0.0, 0.54, -0.34), (0.34, 0.28, 0.042), "leather_brown", bevel=0.008)
    mb.cyl((0.0, 0.54, -0.44), (0.0, 0.54, -0.36), 0.022, 0.022, "steel_machined", segs=10)

    # Paired rectangular sheet-metal 1,000-rd MG 81Z belt boxes, aluminum feed chutes & spent-case bags
    for sx in (-0.24, 0.24):
        mb.box((sx, 0.16, -0.22), (0.11, 0.36, 0.23), "rlm66_dark_grey", bevel=0.005)
        mb.box((sx, 0.16, -0.095), (0.115, 0.37, 0.018), "steel_machined", bevel=0.002)
        mb.tube(
            [(sx, 0.08, -0.095), (sx * 0.72, -0.01, -0.045), (sx * 0.36, -0.03, -0.015)],
            0.018,
            "aluminum_bare",
            segs=8,
        )
        mb.box((sx * 0.62, -0.15, -0.24), (0.085, 0.18, 0.14), "canvas_olive", bevel=0.008)

    # Forward pilot-partition bulkhead & Bordfunker FuG 16ZY / PeilG 6 radio rack (+Y = 1.04)
    mb.box((0.0, 1.04, -0.18), (0.64, 0.04, 0.46), "rlm66_dark_grey", bevel=0.004)
    mb.box((-0.14, 0.96, -0.12), (0.24, 0.12, 0.20), "gunmetal_blued", bevel=0.004)
    mb.box((0.14, 0.96, -0.12), (0.22, 0.12, 0.18), "gunmetal_blued", bevel=0.004)
    for kx in (-0.20, -0.14, -0.08, 0.09, 0.15, 0.21):
        mb.cyl((kx, 0.895, -0.14), (kx, 0.880, -0.14), 0.011, 0.010, "steel_machined", segs=10)
        mb.cyl((kx, 0.895, -0.08), (kx, 0.882, -0.08), 0.008, 0.008, "brass_casings", segs=10)

    obj = mb.finish("BayInterior_rear_BStand_GSLK81Z", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("Ju87dStations")
    bpy.context.scene.collection.children.link(col)

    # Rear B-Stand (twin 7.92 mm MG 81Z on GSL-K 81Z sliding rail, Kreiskorn ring-and-bead sight)
    # Pivot [-2.42, 0.0, -0.68] and start aim (180 deg, +18 deg) match gunners.json exactly.
    h_rear = create_station_hierarchy(
        "rear",
        body_to_blender((-2.42, 0.0, -0.68)),
        col,
        start_az_deg=180.0,
        start_el_deg=18.0,
    )
    w_rear = build_weapon_mg81z_twin("rear", h_rear["pitch"], col, barrel_spacing=0.09, barrel_length=0.56)
    build_sight_ring_and_bead("rear", h_rear["pitch"], col, sight_origin=w_rear["recommended_sight_origin"])
    # 0.31 m eye-to-sight relief keeps gunner head inside the tapered Ju 87 D-5 rear cupola across +-60 deg traverse.
    create_empty("EyeTrack_rear", (0.0, -0.26, 0.120), h_rear["pitch"], col, display_size=0.09)
    _build_stuka_rear_bstand(h_rear["root"], col)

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
