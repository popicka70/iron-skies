"""Procedural ADR-0015 3D non-pilot crew stations for Tupolev Tu-2S (Spec 0117 / Spec 0095).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/tu2/model/tu2_stations.glb` with 3 VVS 12.7 mm
Berezin UBT defensive gunner stations matching `game/assets/aircraft/tu2/gunners.json`:
  - `dorsal_fwd` (Navigator-gunner behind pilot greenhouse: 1x 12.7 mm Berezin UBT,
                  K-8T ring sight, sliding canopy hatch & navigator chart/RPK-10 bay)
  - `dorsal_aft` (Radio-operator upper aft VUB-2M hatch: 1x 12.7 mm Berezin UBT,
                  K-8T ring sight, aft glazed fuselage canopy & RSB-3bis radio rack)
  - `ventral`    (LU-68 belly hatch mount: 1x 12.7 mm Berezin UBT, K-8T/OP-2L sight,
                  kneeling fuselage bay & open firing hatch)

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_tu2_stations.py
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
OUT_GLB = REPO_ROOT / "game/assets/aircraft/tu2/model/tu2_stations.glb"


def _build_tu2_dorsal_fwd_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Tu-2S navigator-gunner forward dorsal compartment behind the pilot greenhouse.

    At start aim (az=180 deg, el=+15 deg), EyeTrack/EyeAds sit at local (+Y, +Z) looking aft-up
    along (0, -0.966, +0.259). All opaque canopy hoops stay forward/outboard of the aft slot.
    """
    eye_ref = (0.0, 0.44, 0.08)
    mb = MeshBuilder(default_double_sided=True)

    # Clear curved Perspex dorsal canopy wrapping forward (+Y) & overhead, open aft for UBT barrel
    arch_sts = (
        (0.78, 0.43, 0.28, -0.26),
        (0.40, 0.42, 0.27, -0.26),
        (0.04, 0.39, 0.23, -0.24),
        (-0.26, 0.34, 0.16, -0.22),
    )
    a_rings = []
    for y_s, hw, z_hi, z_lo in arch_sts:
        ring = []
        for i in range(15):
            ang = math.pi * i / 14.0
            ring.append((hw * math.cos(ang), y_s, z_lo + (z_hi - z_lo) * (math.sin(ang) ** 0.78)))
        a_rings.append(ring)
    mb.inward_shell(a_rings, "perspex_clear", eye_ref, closed_ring=False)

    for idx in (0, 1):
        mb.tube(a_rings[idx], 0.013, "rlm66_dark_grey", segs=6)
    for k in (0, 14):
        mb.tube([r[k] for r in a_rings], 0.013, "rlm66_dark_grey", segs=6)

    # Pintle arc rail & tubular vertical stanchions strictly below boreline (z = -0.17)
    mb.ring((0.0, 0.0, -0.17), (0.0, 0.0, 1.0), 0.31, 0.014, "steel_machined", segs=28, tube_segs=8)
    mb.ring((0.0, 0.0, -0.20), (0.0, 0.0, 1.0), 0.33, 0.011, "rlm66_dark_grey", segs=28, tube_segs=6)
    for ang_d in (-125, -55, 55, 125):
        a = math.radians(ang_d)
        px, py = 0.31 * math.cos(a), 0.31 * math.sin(a)
        mb.cyl((px, py, -0.46), (px, py, -0.17), 0.012, 0.012, "rlm66_dark_grey", segs=8)

    # Floor deck, A-14 steel-grey sidewalls, forward pilot bulkhead (+Y = 0.76) & navigator seat
    mb.box((0.0, 0.26, -0.48), (0.84, 1.08, 0.030), "rlm02_grau", bevel=0.004)
    for sx in (-0.42, 0.42):
        mb.box((sx, 0.26, -0.36), (0.028, 1.04, 0.26), "rlm66_dark_grey")
    mb.box((0.0, 0.76, -0.22), (0.78, 0.04, 0.50), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.0, 0.42, -0.39), (0.36, 0.30, 0.048), "leather_brown", bevel=0.009)

    # Port RPK-10 radio compass / bombsight switch box & 250-rd 12.7 mm UBT belt box + canvas bag
    mb.box((-0.32, 0.38, -0.18), (0.14, 0.34, 0.20), "gunmetal_parkerized", bevel=0.004)
    for dy in (0.30, 0.44):
        mb.cyl((-0.25, dy, -0.15), (-0.235, dy, -0.15), 0.022, 0.022, "brass_casings", segs=12)
    mb.cyl((-0.25, 0.37, -0.10), (-0.235, 0.37, -0.10), 0.009, 0.009, "warning_lamp_red", segs=10)
    mb.box((0.29, 0.16, -0.30), (0.13, 0.32, 0.18), "rlm02_grau", bevel=0.004)
    mb.box((0.23, -0.10, -0.34), (0.10, 0.18, 0.14), "canvas_olive", bevel=0.008)

    obj = mb.finish("BayInterior_dorsal_fwd", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_tu2_dorsal_aft_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Tu-2S radio-operator upper aft VUB-2M dorsal hatch bay.

    At start aim (az=180 deg, el=+16 deg), EyeTrack/EyeAds look aft-up along (0, -0.961, +0.276).
    Forward glazed hood and RSB-3bis radio rack stay cleanly ahead of the gunner.
    """
    eye_ref = (0.0, 0.44, 0.08)
    mb = MeshBuilder(default_double_sided=True)

    arch_sts = (
        (0.82, 0.42, 0.26, -0.24),
        (0.42, 0.41, 0.25, -0.24),
        (0.04, 0.38, 0.21, -0.22),
        (-0.24, 0.33, 0.14, -0.20),
    )
    a_rings = []
    for y_s, hw, z_hi, z_lo in arch_sts:
        ring = []
        for i in range(15):
            ang = math.pi * i / 14.0
            ring.append((hw * math.cos(ang), y_s, z_lo + (z_hi - z_lo) * (math.sin(ang) ** 0.78)))
        a_rings.append(ring)
    mb.inward_shell(a_rings, "perspex_clear", eye_ref, closed_ring=False)

    for idx in (0, 1):
        mb.tube(a_rings[idx], 0.013, "rlm66_dark_grey", segs=6)
    for k in (0, 14):
        mb.tube([r[k] for r in a_rings], 0.013, "rlm66_dark_grey", segs=6)

    # VUB-2M circular turret ring & struts below boreline
    mb.ring((0.0, 0.0, -0.17), (0.0, 0.0, 1.0), 0.30, 0.014, "steel_machined", segs=28, tube_segs=8)
    for ang_d in (-130, -50, 50, 130):
        a = math.radians(ang_d)
        px, py = 0.30 * math.cos(a), 0.30 * math.sin(a)
        mb.cyl((px, py, -0.46), (px, py, -0.17), 0.012, 0.012, "rlm66_dark_grey", segs=8)

    # Radio-operator deck, sidewalls, forward RSB-3bis / RSI-4 rack bulkhead & 250-rd belt box
    mb.box((0.0, 0.28, -0.48), (0.82, 1.10, 0.030), "rlm02_grau", bevel=0.004)
    for sx in (-0.41, 0.41):
        mb.box((sx, 0.28, -0.35), (0.028, 1.06, 0.26), "rlm66_dark_grey")
    mb.box((0.0, 0.80, -0.20), (0.76, 0.04, 0.52), "rlm66_dark_grey", bevel=0.004)
    for rx in (-0.20, 0.0, 0.20):
        mb.box((rx, 0.74, -0.16), (0.16, 0.06, 0.20), "gunmetal_parkerized", bevel=0.003)
        mb.cyl((rx, 0.70, -0.14), (rx, 0.71, -0.14), 0.020, 0.020, "brass_casings", segs=12)
    mb.cyl((0.12, 0.70, -0.08), (0.12, 0.71, -0.08), 0.009, 0.009, "warning_lamp_red", segs=10)
    mb.box((0.0, 0.42, -0.39), (0.36, 0.30, 0.048), "leather_brown", bevel=0.009)
    mb.box((-0.28, 0.16, -0.30), (0.13, 0.32, 0.18), "rlm02_grau", bevel=0.004)
    mb.box((0.24, -0.08, -0.34), (0.10, 0.18, 0.14), "canvas_olive", bevel=0.008)

    obj = mb.finish("BayInterior_dorsal_aft", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_tu2_ventral_lu68_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Tu-2S LU-68 ventral belly hatch 12.7 mm Berezin UBT compartment.

    At start aim (az=180 deg, el=-18 deg), EyeTrack sits at local (0, +0.44, +0.28) looking
    aft-downward along (0, -0.951, -0.309) cleanly out through the lower belly firing hatch.
    """
    eye_ref = (0.0, 0.44, 0.28)
    mb = MeshBuilder(default_double_sided=True)

    # Ribbed cabin arch around the gunner. Aft of y = +0.14 only the roof goes on, to a frame at
    # y = -1.20: the game culls the hull skin from inside, so without them the sky would show above
    # the hatch. The rim stays above the sightline, which leaves the sides open.
    arches = (  # y, half width, rim z, crown z, start angle (deg)
        (0.82, 0.44, 0.26, 0.60, -20.0),
        (0.46, 0.44, 0.26, 0.60, -20.0),
        (0.14, 0.44, 0.26, 0.62, -20.0),
        (0.12, 0.44, 0.34, 0.66, 0.0),
        (-0.40, 0.40, 0.32, 0.88, 0.0),
        (-0.90, 0.35, 0.31, 1.00, 0.0),
        (-1.20, 0.29, 0.30, 1.00, 0.0),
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

    # Lower floor catwalk & kneeling leather pad strictly FORWARD of ventral hatch (y >= +0.22)
    mb.box((0.0, 0.54, -0.14), (0.78, 0.64, 0.028), "rlm02_grau", bevel=0.004)
    mb.box((0.0, 0.50, -0.10), (0.44, 0.52, 0.048), "leather_brown", bevel=0.010)

    # Aft fuselage frame closing the hollow tail; its foot rests on the belly skin (z = +0.21)
    mb.inward_shell([u_rings[-1], [(0.29 * math.cos(math.radians(15.0 * i)), -1.20, 0.30 - 0.08 * math.sin(math.radians(15.0 * i)))
                                   for i in range(13)]], "rlm66_dark_grey", eye_ref, closed_ring=False)

    # Side walls beside the gunner only. The hatch is open for firing, so nothing closes it aft of the floor.
    for sx in (-0.42, 0.42):
        mb.box((sx, 0.46, 0.04), (0.028, 0.64, 0.32), "rlm66_dark_grey")

    # Forward bulkhead (+Y = 0.80), SPU-3bis intercom box, oxygen cylinder & 250-rd belt box
    mb.box((0.0, 0.80, 0.18), (0.80, 0.04, 0.66), "rlm66_dark_grey", bevel=0.004)
    for rx in (-0.20, 0.0, 0.20):
        mb.box((rx, 0.74, 0.24), (0.16, 0.06, 0.20), "gunmetal_parkerized", bevel=0.003)
        mb.cyl((rx, 0.70, 0.26), (rx, 0.71, 0.26), 0.020, 0.020, "brass_casings", segs=12)
    mb.cyl((0.12, 0.70, 0.34), (0.12, 0.71, 0.34), 0.009, 0.009, "warning_lamp_red", segs=10)
    mb.box((-0.33, 0.56, -0.03), (0.12, 0.30, 0.18), "rlm02_grau", bevel=0.004)
    mb.box((0.33, 0.56, -0.05), (0.10, 0.20, 0.14), "canvas_olive", bevel=0.008)

    obj = mb.finish("BayInterior_ventral_LU68", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("Tu2Stations")
    bpy.context.scene.collection.children.link(col)

    # 1. Forward dorsal navigator-gunner mount (1x 12.7 mm Berezin UBT, K-8T ring sight)
    h_df = create_station_hierarchy(
        "dorsal_fwd", body_to_blender((0.50, 0.0, -0.99)), col, start_az_deg=180.0, start_el_deg=15.0,
    )
    w_df = build_weapon_m2_50_single("dorsal_fwd", h_df["pitch"], col, barrel_length=0.84)
    build_sight_ring_and_bead("dorsal_fwd", h_df["pitch"], col, sight_origin=w_df["recommended_sight_origin"])
    create_empty("EyeTrack_dorsal_fwd", w_df["recommended_eye_track"], h_df["pitch"], col, display_size=0.09)
    _build_tu2_dorsal_fwd_bay(h_df["root"], col)

    # 2. Aft dorsal radio-operator VUB-2M hatch mount (1x 12.7 mm Berezin UBT, K-8T ring sight)
    h_da = create_station_hierarchy(
        "dorsal_aft", body_to_blender((-4.65, 0.0, -0.66)), col, start_az_deg=180.0, start_el_deg=16.0,
    )
    w_da = build_weapon_m2_50_single("dorsal_aft", h_da["pitch"], col, barrel_length=0.82)
    build_sight_ring_and_bead("dorsal_aft", h_da["pitch"], col, sight_origin=w_da["recommended_sight_origin"])
    create_empty("EyeTrack_dorsal_aft", w_da["recommended_eye_track"], h_da["pitch"], col, display_size=0.09)
    _build_tu2_dorsal_aft_bay(h_da["root"], col)

    # 3. Ventral LU-68 belly hatch mount (1x 12.7 mm Berezin UBT, K-8T/OP-2L sight)
    h_vn = create_station_hierarchy(
        "ventral", body_to_blender((-6.60, 0.0, 0.62)), col, start_az_deg=180.0, start_el_deg=-18.0,
    )
    w_vn = build_weapon_m2_50_single("ventral", h_vn["pitch"], col, barrel_length=0.80)
    build_sight_ring_and_bead("ventral", h_vn["pitch"], col, sight_origin=w_vn["recommended_sight_origin"])
    create_empty("EyeTrack_ventral", w_vn["recommended_eye_track"], h_vn["pitch"], col, display_size=0.09)
    _build_tu2_ventral_lu68_bay(h_vn["root"], col)

    bpy.context.view_layer.update()
    export_stations_glb(OUT_GLB, list(col.objects))

    tris = 0
    for obj in col.objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            tris += len(obj.data.loop_triangles)
    print(f"[tu2] wrote {OUT_GLB} ({OUT_GLB.stat().st_size / 1024.0:.1f} KB, {tris:,} tris, {len(col.objects)} nodes)")


if __name__ == "__main__":
    main()
