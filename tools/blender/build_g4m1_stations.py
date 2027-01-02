"""Procedural ADR-0015 3D non-pilot crew stations for Mitsubishi G4M1 Model 11 ("Betty") (Spec 0196 / ADR-0046).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/g4m1/model/g4m1_stations.glb` with 6 stations across 5 compartments:
  - `bombardier`  (Glazed nose interior with IJN Type 90 Model 2 optical bombsight & bomb/torpedo distributor)
  - `nose`        (Glazed nose flexible 7.7 mm Type 92 ball mount, 97-rd pan drum, ring-and-bead sight)
  - `dorsal`      (Upper fuselage glazed blister, flexible 7.7 mm Type 92, 97-rd pan drums, ring-and-bead)
  - `waist_left`  (Port open-slipstream beam blister, flexible 7.7 mm Type 92, 97-rd pan drums, ring-and-bead)
  - `waist_right` (Starboard open-slipstream beam blister, flexible 7.7 mm Type 92, 97-rd pan drums, ring-and-bead)
  - `tail`        (Glazed tail-cone compartment, iconic flexible 20 mm Type 99 Model 1 cannon,
                   60-rd drum `MagazineDrum_tail`, `BarrelRecoil_tail_0`, `SightCombiner_tail`)

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 \\
        --python tools/blender/build_g4m1_stations.py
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
    build_bombardier_station,
    build_sight_reflector_fixed,
    build_sight_ring_and_bead,
    build_weapon_mgff,
    build_weapon_vickers_k,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/g4m1/model/g4m1_stations.glb"


def _build_nose_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """G4M1 faceted glazed nose cone interior for flexible 7.7 mm Type 92 nose gun."""
    eye_ref = (0.0, -0.34, 0.14)
    mb = MeshBuilder(default_double_sided=True)
    # Conical glazed nose framing matching exterior nose cone (y local -0.58..+0.34)
    stations = (
        (-0.56, 0.60, 0.62),
        (-0.26, 0.54, 0.54),
        (0.05, 0.42, 0.42),
        (0.32, 0.24, 0.24),
    )
    rings = [
        [(rx * math.cos(2.0 * math.pi * k / 16), y, rz * math.sin(2.0 * math.pi * k / 16))
         for k in range(16)]
        for y, rx, rz in stations
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    # Keep opaque framing hoops behind eye & lower cheek stringers outside +-40x+-32 deg cone
    for y_h, rx, rz in stations[:2]:
        pts = [(rx * 0.96 * math.cos(2.0 * math.pi * k / 16), y_h, rz * 0.96 * math.sin(2.0 * math.pi * k / 16))
               for k in range(16)]
        mb.tube(pts, 0.012, "interior_green", segs=8, closed=True)
    for ang_d in (-155, -120, 120, 155):
        a = math.radians(ang_d)
        mb.tube([(rx * 0.96 * math.sin(a), y, rz * 0.96 * math.cos(a)) for y, rx, rz in stations[:3]],
                0.011, "interior_green", segs=6)

    # Lower nose pintle cradle pedestal (below sightline)
    mb.cyl((0.0, 0.0, -0.46), (0.0, 0.0, -0.12), 0.020, 0.016, "steel_machined", segs=12)
    # Lower nose walkway floor & spare 97-rd pan drum racks
    mb.box((0.0, -0.34, -0.48), (0.86, 0.88, 0.030), "interior_green", bevel=0.004)
    mb.box((0.18, -0.34, -0.44), (0.34, 0.54, 0.048), "leather_brown", bevel=0.008)
    for sx in (-0.38, 0.38):
        for dy in (-0.42, -0.22):
            mb.cyl((sx - 0.018, dy, -0.26), (sx + 0.018, dy, -0.26), 0.095, 0.093, "gunmetal_parkerized", segs=16)

    obj = mb.finish("BayInterior_nose_G4m1Nose", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_dorsal_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """G4M1 streamlined upper fuselage glazed blister for flexible 7.7 mm Type 92."""
    eye_ref = (0.0, 0.28, 0.12)
    mb = MeshBuilder(default_double_sided=True)

    # Lower circular fuselage coaming ring & pedestal floor beneath dorsal blister
    mb.ring((0.0, 0.0, -0.26), (0.0, 0.0, 1.0), 0.38, 0.018, "interior_green", segs=24, tube_segs=8)
    mb.box((0.0, 0.18, -0.62), (0.76, 1.04, 0.030), "interior_green", bevel=0.004)
    mb.cyl((0.0, 0.0, -0.28), (0.0, 0.0, -0.05), 0.018, 0.015, "steel_machined", segs=10)

    # Forward blister windscreen dome arches strictly ahead of dorsal aft arc (az [110, 250])
    arch_sts = (
        (0.62, 0.34, 0.16),
        (0.42, 0.38, 0.20),
        (0.24, 0.37, 0.17),
    )
    rings = [
        [(rx * math.cos(math.radians(180.0 * k / 10)), y_s, -0.24 + (rz + 0.24) * math.sin(math.radians(180.0 * k / 10)))
         for k in range(11)]
        for y_s, rx, rz in arch_sts
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=False)
    for ring in rings:
        mb.tube(ring, 0.011, "interior_green", segs=6)
    for k in (0, 2, 5, 8, 10):
        mb.tube([r[k] for r in rings], 0.010, "interior_green", segs=6)

    # Spare 97-rd pan drum racks along left & right fuselage deck walls
    for sx in (-0.34, 0.34):
        for dy in (-0.10, 0.12, 0.34):
            mb.cyl((sx - 0.018, dy, -0.42), (sx + 0.018, dy, -0.42), 0.095, 0.093, "gunmetal_parkerized", segs=16)

    obj = mb.finish("BayInterior_dorsal_G4m1Blister", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_waist_bay(
    station_id: str,
    side: float,
    root: bpy.types.Object,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    """G4M1 beam blister waist compartment (side=-1 port / +1 starboard, open slipstream)."""
    # Local root sits at pivot: port (-1.04, -3.72, 0.38), stbd (+1.04, -3.72, 0.38)
    # Inboard is -side * X!
    eye_ref = (-side * 0.34, 0.0, 0.14)
    mb = MeshBuilder(default_double_sided=True)

    # Cigar fuselage interior ribs, floor catwalk, and bulkhead strictly inboard (-side * X)
    in_x = -side * 0.66
    mb.box((in_x, 0.0, -0.68), (1.10, 1.50, 0.032), "interior_green", bevel=0.004)
    # Curved fuselage ring formers fore and aft of the oval beam blister cutout
    for fy in (-0.66, 0.66):
        pts = [
            (in_x + 0.72 * math.cos(2.0 * math.pi * k / 18), fy, 0.02 + 0.78 * math.sin(2.0 * math.pi * k / 18))
            for k in range(18)
        ]
        mb.tube(pts, 0.020, "interior_green", segs=8, closed=True)

    # Oval beam blister sill ring (open slipstream window centered on gun axis, clears +-45 deg!)
    sill_pts = [
        (-side * 0.05, 0.56 * math.cos(2.0 * math.pi * k / 20), 0.28 * math.sin(2.0 * math.pi * k / 20))
        for k in range(20)
    ]
    mb.tube(sill_pts, 0.014, "interior_green", segs=8, closed=True)
    # Vertical pintle post supporting the Type 92 cradle
    mb.cyl((-side * 0.06, 0.0, -0.32), (-side * 0.06, 0.0, -0.05), 0.018, 0.015, "steel_machined", segs=10)

    # Spare 97-round pan drums racked fore and aft of the beam blister sill
    for dy in (-0.54, 0.54):
        for dz in (-0.36, -0.14):
            mb.cyl((-side * 0.26, dy - 0.018, dz), (-side * 0.26, dy + 0.018, dz), 0.095, 0.093, "gunmetal_parkerized", segs=16)

    obj = mb.finish(f"BayInterior_{station_id}_G4m1Waist", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_tail_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """G4M1 iconic glazed tail-cone compartment for flexible 20 mm Type 99 Model 1 cannon."""
    # Root at Blender (0.0, -12.60, +0.10); gunner looks aft (-Y); fuselage runs forward (+Y)
    eye_ref = (0.0, 0.42, 0.14)
    mb = MeshBuilder(default_double_sided=True)

    # Tapered glazed tail cone enclosing the gunner (+Y = +0.95 forward -> -Y = -0.32 aft muzzle collar)
    stations = (
        (0.96, 0.62, 0.70),
        (0.56, 0.52, 0.58),
        (0.18, 0.40, 0.44),
        (-0.22, 0.25, 0.27),
    )
    rings = [
        [(rx * math.cos(2.0 * math.pi * k / 16), y, rz * math.sin(2.0 * math.pi * k / 16))
         for k in range(16)]
        for y, rx, rz in stations
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=False)
    # Keep opaque tail cone structural hoops strictly forward of gunner eye (+0.96/+0.56)
    # so the glazed aft firing hemisphere (az [132, 228], el [-32, +34]) is completely unobstructed
    for y_h, rx, rz in stations[:2]:
        pts = [(rx * 0.96 * math.cos(2.0 * math.pi * k / 16), y_h, rz * 0.96 * math.sin(2.0 * math.pi * k / 16))
               for k in range(16)]
        mb.tube(pts, 0.013, "interior_green", segs=8, closed=True)
    for ang_d in (-155, -125, 125, 155):
        a = math.radians(ang_d)
        mb.tube([(rx * 0.96 * math.sin(a), y, rz * 0.96 * math.cos(a)) for y, rx, rz in stations[:3]],
                0.012, "interior_green", segs=6)

    # Heavy Type 99 20 mm lower floor pedestal, kneeling deck pad, and spare 60-round 20 mm drums!
    mb.cyl((0.0, 0.0, -0.50), (0.0, 0.0, -0.14), 0.024, 0.018, "steel_machined", segs=12)
    mb.box((0.0, 0.48, -0.52), (0.88, 1.00, 0.032), "interior_green", bevel=0.004)
    mb.box((0.0, 0.46, -0.47), (0.42, 0.54, 0.055), "leather_brown", bevel=0.010)
    # 4 spare 60-rd 20 mm drums racked on port & starboard tail compartment walls
    for sx in (-0.36, 0.36):
        for dy in (0.34, 0.62):
            mb.cyl((sx - 0.032, dy, -0.28), (sx + 0.032, dy, -0.28), 0.115, 0.112, "gunmetal_parkerized", segs=18)
            mb.cyl((sx - 0.038, dy, -0.28), (sx + 0.038, dy, -0.28), 0.030, 0.030, "steel_machined", segs=12)

    obj = mb.finish("BayInterior_tail_G4m1Tail20mm", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("G4m1Stations")
    bpy.context.scene.collection.children.link(col)

    # 1. Bombardier (Glazed nose Type 90 Model 2 optical bombsight bay)
    # eyeBody [6.22, 0.16, 0.02] -> Blender (0.16, 6.22, -0.02)
    h_bomb = create_station_hierarchy("bombardier", body_to_blender((6.22, 0.16, 0.02)), col, start_az_deg=0.0, start_el_deg=-25.0)
    build_bombardier_station(
        "bombardier",
        h_bomb["root"],
        col,
        sight_kind="Lotfe7",
        paint="interior_green",
        eye_offset=(0.0, 0.0, 0.0),
        look_dir=(0.0, 0.58, -0.815),
    )

    # 2. Nose flexible 7.7 mm Type 92 (az 0 deg, el 0 deg)
    h_nose = create_station_hierarchy("nose", body_to_blender((6.66, 0.0, -0.25)), col, start_az_deg=0.0, start_el_deg=0.0)
    w_nose = build_weapon_vickers_k("nose", h_nose["pitch"], col, barrel_length=0.54)
    build_sight_ring_and_bead("nose", h_nose["pitch"], col, sight_origin=w_nose["recommended_sight_origin"])
    create_empty("EyeTrack_nose", (0.0, -0.28, 0.145), h_nose["pitch"], col, display_size=0.09)
    _build_nose_bay(h_nose["root"], col)

    # 3. Dorsal blister flexible 7.7 mm Type 92 (az 180 deg, el +24 deg)
    h_dorsal = create_station_hierarchy("dorsal", body_to_blender((-0.15, 0.0, -1.78)), col, start_az_deg=180.0, start_el_deg=24.0)
    w_dorsal = build_weapon_vickers_k("dorsal", h_dorsal["pitch"], col, barrel_length=0.62)
    build_sight_ring_and_bead("dorsal", h_dorsal["pitch"], col, sight_origin=w_dorsal["recommended_sight_origin"])
    create_empty("EyeTrack_dorsal", (0.0, -0.26, 0.145), h_dorsal["pitch"], col, display_size=0.09)
    _build_dorsal_bay(h_dorsal["root"], col)

    # 4. Port beam waist blister flexible 7.7 mm Type 92 (az 270 deg, el +4 deg)
    h_wl = create_station_hierarchy("waist_left", body_to_blender((-3.72, -1.04, -0.38)), col, start_az_deg=270.0, start_el_deg=4.0)
    w_wl = build_weapon_vickers_k("waist_left", h_wl["pitch"], col, barrel_length=0.62)
    build_sight_ring_and_bead("waist_left", h_wl["pitch"], col, sight_origin=w_wl["recommended_sight_origin"])
    create_empty("EyeTrack_waist_left", (0.0, -0.28, 0.145), h_wl["pitch"], col, display_size=0.09)
    _build_waist_bay("waist_left", -1.0, h_wl["root"], col)

    # 5. Starboard beam waist blister flexible 7.7 mm Type 92 (az 90 deg, el +4 deg)
    h_wr = create_station_hierarchy("waist_right", body_to_blender((-3.72, 1.04, -0.38)), col, start_az_deg=90.0, start_el_deg=4.0)
    w_wr = build_weapon_vickers_k("waist_right", h_wr["pitch"], col, barrel_length=0.62)
    build_sight_ring_and_bead("waist_right", h_wr["pitch"], col, sight_origin=w_wr["recommended_sight_origin"])
    create_empty("EyeTrack_waist_right", (0.0, -0.28, 0.145), h_wr["pitch"], col, display_size=0.09)
    _build_waist_bay("waist_right", +1.0, h_wr["root"], col)

    # 6. Glazed tail-cone flexible 20 mm Type 99 Model 1 cannon (az 180 deg, el 0 deg, ReflectorFixed sight)
    h_tail = create_station_hierarchy("tail", body_to_blender((-12.60, 0.0, -0.10)), col, start_az_deg=180.0, start_el_deg=0.0)
    w_tail = build_weapon_mgff("tail", h_tail["pitch"], col, barrel_length=0.78)
    build_sight_reflector_fixed("tail", h_tail["pitch"], col, sight_origin=w_tail["recommended_sight_origin"])
    create_empty("EyeTrack_tail", (0.0, -0.46, 0.150), h_tail["pitch"], col, display_size=0.09)
    _build_tail_bay(h_tail["root"], col)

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
