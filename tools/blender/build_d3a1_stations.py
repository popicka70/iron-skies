"""Procedural ADR-0015 3D non-pilot crew station for Aichi D3A1 Model 11 ("Val") (Spec 0195 / ADR-0046).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/d3a1/model/d3a1_stations.glb` with 1 station:
  - `rear` (Observer / Radio Operator / Rear Gunner open dorsal station:
            flexible 7.7 mm Type 92 machine gun — licensed Lewis derivative —
            with animated 97-round top pan drum `MagazineDrum_rear` and
            `ChargingHandle_rear`, ring-and-bead AA sight, folded-down aft
            turtledeck framing exposing open slipstream, spare 97-rd pan drum
            racks on both sidewalls, Type 96 Mk 1 radio / D/F set on the forward
            bulkhead, and folding aft-facing observer seat).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_d3a1_stations.py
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
    build_weapon_vickers_k,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/d3a1/model/d3a1_stations.glb"


def _build_d3a1_rear_station(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """IJN D3A1 folded-deck rear observer cockpit, Type 92 pintle rail, spare 97-rd drums & Type 96 radio."""
    eye_ref = (0.0, 0.36, 0.16)
    mb = MeshBuilder(default_double_sided=True)

    # Folded-down rear greenhouse canopy framing: only the forward windshield arch (+Y = 0.65..1.05)
    # remains raised behind the pilot, while the aft half is open slipstream around the gun (-Y).
    can_sts = (
        (1.06, 0.34, 0.22, -0.14, 0.29),
        (0.68, 0.33, 0.20, -0.14, 0.24),
    )
    rings = [
        [(-w_b, y_s, z_b), (-w_t, y_s, z_t), (w_t, y_s, z_t), (w_b, y_s, z_b)]
        for y_s, w_b, w_t, z_b, z_t in can_sts
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=False)
    for ring in rings:
        mb.tube(ring, 0.013, "interior_green", segs=6)
    for k in range(4):
        mb.tube([r[k] for r in rings], 0.012, "interior_green", segs=6)
    # Folded turtledeck coaming rails extending aft along port/starboard sills (open top & rear!)
    for sx in (-1.0, 1.0):
        mb.tube(
            [(sx * 0.33, 0.68, -0.14), (sx * 0.30, 0.24, -0.14), (sx * 0.25, -0.14, -0.16)],
            0.014, "interior_green", segs=8,
        )

    # Curved steel Type 92 traverse pintle arc & stowage rail
    rail_pts = [
        (
            0.24 * math.sin(math.radians(-68 + 136 * i / 14)),
            -0.04 - 0.12 * math.cos(math.radians(-68 + 136 * i / 14)),
            -0.09,
        )
        for i in range(15)
    ]
    mb.tube(rail_pts, 0.013, "steel_machined", segs=10)
    for rx in (-0.23, 0.23):
        mb.cyl((rx, -0.09, -0.30), (rx, -0.09, -0.09), 0.012, 0.012, "interior_green", segs=8)
    # Swivel pintle post beneath breech
    mb.cyl((0.0, -0.02, -0.16), (0.0, -0.02, -0.04), 0.016, 0.014, "steel_machined", segs=10)

    # Lower IJN Interior Green fuselage sidewalls, floor pan & folding observer seat (+Y ahead of mount)
    mb.box((0.0, 0.44, -0.45), (0.66, 1.24, 0.032), "interior_green", bevel=0.004)
    for sx in (-0.34, 0.34):
        mb.box((sx, 0.44, -0.29), (0.026, 1.22, 0.29), "interior_green")
    # Aft cockpit rim bulkhead behind gun arc (-Y = -0.18)
    mb.box((0.0, -0.18, -0.31), (0.56, 0.030, 0.28), "interior_green", bevel=0.004)
    # Aft-facing folding observer seat with brown leather pad
    mb.box((0.0, 0.52, -0.35), (0.32, 0.26, 0.040), "leather_brown", bevel=0.008)
    mb.cyl((0.0, 0.52, -0.45), (0.0, 0.52, -0.37), 0.020, 0.020, "steel_machined", segs=10)

    # Spare 97-round Type 92 pan drums stowed in sidewall racks (3 per side = 6 spare + 1 mounted = 7 drums!)
    for sx in (-0.27, 0.27):
        mb.box((sx * 1.12, 0.22, -0.22), (0.024, 0.52, 0.24), "interior_green", bevel=0.003)
        for dy in (0.04, 0.22, 0.40):
            mb.cyl((sx - 0.018, dy, -0.22), (sx + 0.018, dy, -0.22), 0.098, 0.096, "gunmetal_parkerized", segs=18)
            mb.cyl((sx - 0.022, dy, -0.22), (sx + 0.022, dy, -0.22), 0.026, 0.026, "steel_machined", segs=12)

    # Forward pilot partition bulkhead & Type 96 Mk 1 radio / Morse key / D/F control box (+Y = 1.02)
    mb.box((0.0, 1.02, -0.18), (0.62, 0.038, 0.46), "interior_green", bevel=0.004)
    mb.box((-0.13, 0.94, -0.12), (0.24, 0.12, 0.20), "gunmetal_blued", bevel=0.004)
    mb.box((0.14, 0.94, -0.12), (0.20, 0.12, 0.18), "gunmetal_blued", bevel=0.004)
    for kx in (-0.19, -0.13, -0.07, 0.09, 0.15, 0.20):
        mb.cyl((kx, 0.875, -0.14), (kx, 0.860, -0.14), 0.010, 0.009, "steel_machined", segs=10)
        mb.cyl((kx, 0.875, -0.08), (kx, 0.862, -0.08), 0.008, 0.008, "brass_casings", segs=10)

    obj = mb.finish("BayInterior_rear_Type92_Dorsal", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("D3a1Stations")
    bpy.context.scene.collection.children.link(col)

    # Rear observer/gunner open dorsal station (1x 7.7 mm Type 92 with 97-rd top pan drum & ring-and-bead sight)
    # Pivot [-1.78, 0.0, -0.70] and start aim (180 deg, +22 deg) match gunners.json exactly.
    h_rear = create_station_hierarchy(
        "rear",
        body_to_blender((-1.78, 0.0, -0.70)),
        col,
        start_az_deg=180.0,
        start_el_deg=22.0,
    )
    w_rear = build_weapon_vickers_k("rear", h_rear["pitch"], col, barrel_length=0.62)
    build_sight_ring_and_bead("rear", h_rear["pitch"], col, sight_origin=w_rear["recommended_sight_origin"])
    # 0.30 m eye-to-sight relief keeps gunner eye cleanly aligned over the pan drum through the ring-and-bead sight.
    create_empty("EyeTrack_rear", (0.0, -0.26, 0.145), h_rear["pitch"], col, display_size=0.09)
    _build_d3a1_rear_station(h_rear["root"], col)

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
