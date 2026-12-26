"""Build first-person 3D non-pilot gunner stations for A-20G-35-DO Havoc (Spec 0100, Protected ADR-0015).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials via `gunner_station_kit.py`
(Protected ADR-0015, zero external meshes or images). See `LICENSE-ASSETS.md`.

Builds `game/assets/aircraft/a20g/model/a20g_stations.glb` covering the 2 playable
aft defensive gunner stations of the solid-nose Douglas A-20G-35-DO Havoc
(`43-9701` 5H-H, ADR-0051 / Spec 0100; pilot keeps fixed 6x .50 nose + N-3B):
  1. `dorsal`  — Martin Model 250CE-10 (Type A-11) electric dorsal turret (2x .50 M2, N-6)
                 mounted atop the isolated aft fuselage gunner/radio compartment
  2. `ventral` — Aft belly tunnel flexible .50 M2 bay beneath the dorsal ring (ring-and-bead)

Run:
    flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_a20g_stations.py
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
AIRCRAFT_DIR = REPO_ROOT / "game" / "assets" / "aircraft" / "a20g"
OUT_GLB = AIRCRAFT_DIR / "model" / "a20g_stations.glb"


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _build_a20g_isolated_aft_well(parent_root: bpy.types.Object, parent_yaw: bpy.types.Object,
                                  col: bpy.types.Collection) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Isolated A-20G aft fuselage compartment beneath dorsal collar + Martin 250CE-10 details."""
    # Fixed aft fuselage compartment strictly BELOW dorsal eye (z in [-1.10..-0.42])
    eye_ref = (0.0, 0.0, 0.0)
    mb = kit.MeshBuilder(default_double_sided=True)
    # Sealed forward bomb-bay bulkhead (authentic zero-crawlway isolation from pilot!)
    mb.box((0.0, 0.62, -0.78), (1.06, 0.04, 0.72), "ana611_interior_green", bevel=0.004)
    # Port & starboard narrow A-20G aft fuselage sidewalls & ribs
    for sx in (-0.54, 0.54):
        mb.box((sx, 0.02, -0.78), (0.03, 1.24, 0.72), "ana611_interior_green")
        for ry in (-0.42, 0.0, 0.42):
            mb.box((sx * 0.94, ry, -0.78), (0.04, 0.036, 0.68), "zinc_chromate_yellow")
    # SCR-274N radio rack on port wall & bare tailcone stringers aft
    mb.box((-0.44, 0.28, -0.70), (0.14, 0.36, 0.24), "rlm66_dark_grey", bevel=0.004)
    mb.cyl((-0.36, 0.34, -0.66), (-0.34, 0.34, -0.66), 0.010, 0.010, "warning_lamp_red", segs=10)
    mb.ring((0.0, -0.58, -0.76), (0.0, 1.0, 0.0), 0.48, 0.018, "aluminum_bare", segs=20, tube_segs=6)
    well = mb.finish("BayInterior_dorsal_IsolatedAftWell", parent_root, col, eye_ref=eye_ref)

    # Rotating Martin 250CE-10 lower armor collar & twin 400-rd ANA 611 ammo boxes
    ym = kit.MeshBuilder(default_double_sided=True)
    ym.ring((0.0, 0.0, -0.10), (0.0, 0.0, 1.0), 0.47, 0.016, "steel_machined", segs=24, tube_segs=6)
    for sx in (-0.30, 0.30):
        ym.box((sx, 0.06, -0.22), (0.13, 0.24, 0.20), "ana611_interior_green", bevel=0.005)
        ym.cyl((sx, 0.06, -0.10), (sx, 0.06, -0.05), 0.034, 0.034, "gunmetal_parkerized", segs=12)
    ym.box((0.33, -0.22, -0.22), (0.08, 0.14, 0.14), "rlm66_dark_grey", bevel=0.003)
    extras = ym.finish("TurretExtras_dorsal_Martin250CE10", parent_yaw, col)
    return well, extras


def _build_a20g_ventral_tunnel_bay(parent_root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Darkened A-20G aft ventral belly trough looking downward-aft through carved hatch port.

    In `Station_ventral_Root` unrotated aircraft frame (+Y forward, -Y aft, +Z up):
    Gun aims aft (-Y) and down (-20 deg, -Z), so `EyeTrack_ventral` sits near (0, +0.47, +0.30)
    looking through (0, 0, 0) toward (0, -0.94, -0.34). The entire downward-aft firing window
    (y < -0.04, z < +0.18, |x| < 0.34) stays completely unobstructed!
    """
    eye_ref = (0.0, 0.44, 0.28)
    mb = kit.MeshBuilder(default_double_sided=True)

    # Solid forward bomb-bay bulkhead (y = +0.92, behind the kneeling gunner's feet/head)
    mb.box((0.0, 0.92, 0.26), (1.02, 0.04, 0.78), "ana611_interior_green", bevel=0.004)
    # Upper overhead deck (z = +0.62, supporting the overhead dorsal turret well ring)
    mb.box((0.0, 0.32, 0.62), (1.02, 1.24, 0.035), "ana611_interior_green")
    mb.ring((0.0, 0.18, 0.59), (0.0, 0.0, 1.0), 0.42, 0.018, "steel_machined", segs=24, tube_segs=6)
    # Port & starboard ANA 611 aft fuselage tunnel walls & vertical zinc-chromate ribs
    for sx in (-0.52, 0.52):
        mb.box((sx, 0.32, 0.24), (0.03, 1.24, 0.78), "ana611_interior_green")
        for ry in (-0.18, 0.24, 0.66):
            mb.box((sx * 0.94, ry, 0.24), (0.04, 0.036, 0.74), "zinc_chromate_yellow")

    # Lower kneeling deck forward of the open ventral firing hatch (y = +0.26..+0.90, z = -0.14)
    mb.box((0.0, 0.58, -0.14), (0.98, 0.64, 0.032), "ana611_interior_green", bevel=0.004)
    mb.box((0.0, 0.56, -0.09), (0.50, 0.54, 0.055), "leather_brown", bevel=0.010)

    # Framed open ventral tunnel hatch sill & hinged cheek doors (|x| >= 0.36, leaving central port wide open!)
    mb.box((0.0, 0.24, -0.12), (0.76, 0.045, 0.042), "steel_machined", bevel=0.004)
    for sx in (-0.38, 0.38):
        mb.box((sx, -0.08, -0.08), (0.038, 0.66, 0.22), "zinc_chromate_yellow", bevel=0.003)
        mb.quad_face([
            (sx * 0.92, -0.34, -0.18), (sx * 0.92, 0.22, -0.18),
            (sx * 0.92, 0.22, 0.14), (sx * 0.92, -0.34, 0.14),
        ], "perspex_clear", double_sided=True)
    # Upper aft framing arch high above sightline (z = +0.34)
    mb.box((0.0, -0.28, 0.36), (0.96, 0.06, 0.06), "ana611_interior_green", bevel=0.003)
    mb.box((0.0, -0.28, 0.49), (0.98, 0.04, 0.24), "ana611_interior_green")

    # Port sidewall 400-rd ammo box + brass feed chute & starboard canvas brass bag
    mb.box((-0.38, 0.28, 0.12), (0.14, 0.32, 0.22), "ana611_interior_green", bevel=0.005)
    mb.brass_belt([(-0.30, 0.22, 0.16), (-0.16, 0.12, 0.08)], cart_len=0.09, cart_r=0.0065, count=5)
    mb.box((0.34, 0.22, 0.02), (0.14, 0.24, 0.22), "canvas_olive", bevel=0.012)
    mb.box((-0.44, 0.62, 0.30), (0.08, 0.16, 0.14), "rlm66_dark_grey", bevel=0.003)
    return mb.finish("BayInterior_ventral_VentralTunnel", parent_root, col, eye_ref=eye_ref)


def main() -> int:
    gunners = _load_json(AIRCRAFT_DIR / "gunners.json")
    mounts = {m["name"]: m for m in gunners["mounts"]}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("A20G_Stations")
    bpy.context.scene.collection.children.link(col)

    # 1. dorsal — Martin Model 250CE-10 (Type A-11) dorsal electric turret (2x .50 M2, N-6)
    m_dorsal = mounts["dorsal"]
    h_dorsal = kit.create_station_hierarchy(
        "dorsal", kit.body_to_blender(m_dorsal["pivot"]), col,
        start_az_deg=float(m_dorsal.get("startAzimuthDeg", 0.0)),
        start_el_deg=float(m_dorsal.get("startElevationDeg", 12.0)),
    )
    kit.build_turret_martin_250ce("dorsal", h_dorsal["yaw"], col, paint="ana611_interior_green",
                                  seat_parent=h_dorsal["pitch"])
    _build_a20g_isolated_aft_well(h_dorsal["root"], h_dorsal["yaw"], col)
    lat_d = m_dorsal["barrelLateralOffsetsM"]
    w_dorsal = kit.build_weapon_m2_50_twin(
        "dorsal", h_dorsal["pitch"], col,
        barrel_spacing=abs(lat_d[1] - lat_d[0]),
        barrel_length=float(m_dorsal["barrelLengthM"]),
    )
    kit.build_sight_reflector_fixed(
        "dorsal", h_dorsal["pitch"], col, variant="n6",
        sight_origin=w_dorsal["recommended_sight_origin"],
    )
    kit.create_empty("EyeTrack_dorsal", w_dorsal["recommended_eye_track"], h_dorsal["pitch"], col, display_size=0.09)

    # 2. ventral — Flexible rear-belly .50 M2 ventral tunnel bay
    m_vent = mounts["ventral"]
    h_vent = kit.create_station_hierarchy(
        "ventral", kit.body_to_blender(m_vent["pivot"]), col,
        start_az_deg=float(m_vent.get("startAzimuthDeg", 180.0)),
        start_el_deg=float(m_vent.get("startElevationDeg", -20.0)),
    )
    _build_a20g_ventral_tunnel_bay(h_vent["root"], col)
    w_vent = kit.build_weapon_m2_50_single(
        "ventral", h_vent["pitch"], col,
        barrel_length=float(m_vent["barrelLengthM"]),
    )
    kit.build_sight_ring_and_bead("ventral", h_vent["pitch"], col, sight_origin=w_vent["recommended_sight_origin"])
    kit.create_empty("EyeTrack_ventral", w_vent["recommended_eye_track"], h_vent["pitch"], col, display_size=0.09)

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
    print(f"Wrote {OUT_GLB} (2 stations, {tris:,} tris, {size_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
