"""Procedural ADR-0015 3D non-pilot crew stations for Petlyakov Pe-2FT (Spec 0011 W3-06 / Spec 0095).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/pe2/model/pe2_stations.glb` with 4 VVS defensive
gunner stations matching `game/assets/aircraft/pe2/gunners.json`:
  - `dorsal`     (FT dorsal semi-turret: 1x 12.7 mm Berezin UBT, K-8T ring sight,
                  navigator canopy blister, circular azimuth rail & RPK-10 radio compass)
  - `ventral`    (MV-2 / LU ventral hatch mount: 1x 12.7 mm Berezin UBT, K-8T/OP-2L
                  sight, rear radio-operator fuselage bay & RSB-bis/RSI-3M radio rack)
  - `beam_left`  (Port oval fuselage waist window: 1x 7.62 mm ShKAS, K-8T ring sight,
                  swivel pintle socket & A-14 rear fuselage ribs/catwalk)
  - `beam_right` (Starboard oval fuselage waist window: 1x 7.62 mm ShKAS, K-8T ring sight,
                  swivel pintle socket & A-14 rear fuselage ribs/catwalk)

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_pe2_stations.py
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
    build_weapon_mg81_single,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/pe2/model/pe2_stations.glb"


def _build_pe2_ft_dorsal_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Pe-2FT navigator/dorsal FT semi-turret enclosure in VVS A-14 steel-grey (`rlm66_dark_grey` / `rlm02_grau`).

    At start aim (az=180 deg, el=+15 deg), EyeTrack/EyeAds sit at local (+Y, +Z) looking aft-up
    along (0, -0.966, +0.259). All opaque frames stay strictly below or outboard of the aft slot.
    """
    eye_ref = (0.0, 0.44, 0.08)
    mb = MeshBuilder(default_double_sided=True)

    # Clear curved Perspex FT dorsal canopy dome wrapping forward (+Y) & overhead, open aft
    arch_sts = (
        (0.76, 0.42, 0.30, -0.26),
        (0.38, 0.41, 0.29, -0.26),
        (0.02, 0.38, 0.25, -0.24),
        (-0.28, 0.34, 0.18, -0.22),
    )
    a_rings = []
    for y_s, hw, z_hi, z_lo in arch_sts:
        ring = []
        for i in range(15):
            ang = math.pi * i / 14.0
            ring.append((hw * math.cos(ang), y_s, z_lo + (z_hi - z_lo) * (math.sin(ang) ** 0.78)))
        a_rings.append(ring)
    mb.inward_shell(a_rings, "perspex_clear", eye_ref, closed_ring=False)

    # Forward & mid transverse canopy bows only (no aft arch crossing the 180 deg / +15 deg ray!)
    for idx in (0, 1):
        mb.tube(a_rings[idx], 0.013, "rlm66_dark_grey", segs=6)
    # Lower canopy sill rails along port & starboard flanks
    for k in (0, 14):
        mb.tube([r[k] for r in a_rings], 0.013, "rlm66_dark_grey", segs=6)

    # FT circular traverse ring & tubular vertical yoke posts cleanly below boreline (z = -0.17)
    mb.ring((0.0, 0.0, -0.17), (0.0, 0.0, 1.0), 0.32, 0.014, "steel_machined", segs=28, tube_segs=8)
    mb.ring((0.0, 0.0, -0.20), (0.0, 0.0, 1.0), 0.34, 0.011, "rlm66_dark_grey", segs=28, tube_segs=6)
    for ang_d in (-125, -55, 55, 125):
        a = math.radians(ang_d)
        px, py = 0.32 * math.cos(a), 0.32 * math.sin(a)
        mb.cyl((px, py, -0.46), (px, py, -0.17), 0.012, 0.012, "rlm66_dark_grey", segs=8)

    # Cabin floor deck, A-14 lower sidewalls, pilot backrest bulkhead (+Y = 0.74) & navigator seat
    mb.box((0.0, 0.24, -0.48), (0.82, 1.08, 0.030), "rlm02_grau", bevel=0.004)
    for sx in (-0.41, 0.41):
        mb.box((sx, 0.24, -0.36), (0.028, 1.04, 0.26), "rlm66_dark_grey")
    mb.box((0.0, 0.74, -0.22), (0.76, 0.04, 0.50), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.0, 0.42, -0.39), (0.36, 0.30, 0.048), "leather_brown", bevel=0.009)

    # Port RPK-10 radio compass / navigator rack & 200-rd 12.7 mm UBT ammo box + brass bag
    mb.box((-0.31, 0.38, -0.18), (0.14, 0.34, 0.20), "gunmetal_parkerized", bevel=0.004)
    for dy in (0.30, 0.44):
        mb.cyl((-0.24, dy, -0.15), (-0.225, dy, -0.15), 0.022, 0.022, "brass_casings", segs=12)
    mb.cyl((-0.24, 0.37, -0.10), (-0.225, 0.37, -0.10), 0.009, 0.009, "warning_lamp_red", segs=10)
    mb.box((0.28, 0.16, -0.30), (0.13, 0.30, 0.18), "rlm02_grau", bevel=0.004)
    mb.box((0.22, -0.10, -0.34), (0.10, 0.18, 0.14), "canvas_olive", bevel=0.008)

    obj = mb.finish("BayInterior_dorsal_FT", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_pe2_ventral_lu_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Pe-2FT MV-2 / LU ventral 12.7 mm UBT radio-operator fuselage bay.

    At start aim (az=180 deg, el=-16 deg), EyeTrack sits at local (0, +0.44, +0.28) looking
    aft-downward along (0, -0.961, -0.276) out through the open lower hatch at Y <= 0.12.

    The real gunner opened the hatch doors and aimed through the OP-2L periscope, which saw only some
    15 to 20 degrees. The station shows the open hatch instead, so that a player can search and aim.
    """
    eye_ref = (0.0, 0.44, 0.28)
    mb = MeshBuilder(default_double_sided=True)

    # Ribbed cabin arch around and ahead of the eye. Aft of y = +0.10 only the roof goes on, to the
    # exterior bulkhead at y = -0.90: the game culls the hull skin from inside, so without a roof the
    # sky would show above the hatch. Its rim stays above the sightline, which leaves the sides open.
    arches = (  # y, half width, rim z, crown z, start angle (deg)
        (0.82, 0.44, 0.26, 0.60, -20.0),
        (0.46, 0.44, 0.26, 0.60, -20.0),
        (0.14, 0.44, 0.26, 0.62, -20.0),
        (0.12, 0.46, 0.34, 0.66, 0.0),
        (-0.40, 0.49, 0.30, 0.90, 0.0),
        (-0.90, 0.50, 0.24, 1.10, 0.0),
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

    # Lower fuselage floor catwalk & leather kneeling pad strictly FORWARD of the ventral hatch (y >= +0.22)
    mb.box((0.0, 0.54, -0.14), (0.78, 0.64, 0.028), "rlm02_grau", bevel=0.004)
    mb.box((0.0, 0.50, -0.10), (0.44, 0.52, 0.048), "leather_brown", bevel=0.010)

    # Side walls beside the gunner only. The hatch doors are open, as they were for firing, so nothing
    # closes the opening aft of the floor.
    for sx in (-0.42, 0.42):
        mb.box((sx, 0.46, 0.04), (0.028, 0.64, 0.32), "rlm66_dark_grey")

    # Forward RSB-bis / RSI-3M radio rack bulkhead (+Y = 0.80), tuning dials & 12.7 mm belt box
    mb.box((0.0, 0.80, 0.18), (0.80, 0.04, 0.66), "rlm66_dark_grey", bevel=0.004)
    for rx in (-0.22, 0.0, 0.22):
        mb.box((rx, 0.74, 0.24), (0.18, 0.06, 0.20), "gunmetal_parkerized", bevel=0.003)
        mb.cyl((rx, 0.70, 0.26), (rx, 0.71, 0.26), 0.022, 0.022, "brass_casings", segs=12)
    mb.cyl((0.12, 0.70, 0.34), (0.12, 0.71, 0.34), 0.009, 0.009, "warning_lamp_red", segs=10)
    mb.box((-0.33, 0.56, -0.03), (0.12, 0.28, 0.18), "rlm02_grau", bevel=0.004)
    mb.box((0.33, 0.56, -0.05), (0.10, 0.20, 0.14), "canvas_olive", bevel=0.008)

    obj = mb.finish("BayInterior_ventral_LU", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_pe2_waist_bay(sid: str, root: bpy.types.Object, col: bpy.types.Collection, side: int) -> bpy.types.Object:
    """Pe-2FT port/starboard oval rear-fuselage waist window bay for flexible 7.62 mm ShKAS.

    At start aim (az = side * 100 deg, el = 0 deg), EyeTrack sits inboard at (-side*0.41, +0.07, +0.115)
    looking outboard along (+side*0.985, -0.174, 0.0) cleanly through the oval window opening.
    """
    s = -1.0 if side < 0 else 1.0
    eye_ref = (-s * 0.38, 0.06, 0.115)
    mb = MeshBuilder(default_double_sided=True)
    wx = s * 0.15

    # Fuselage interior panels strictly outside the oval window cutout (y in [-0.36, 0.28], z in [-0.14, 0.34])
    mb.box((wx, -0.04, -0.38), (0.026, 1.24, 0.44), "rlm66_dark_grey")
    mb.box((wx, -0.04, 0.54), (0.026, 1.24, 0.36), "rlm66_dark_grey")
    mb.box((wx, 0.48, 0.10), (0.026, 0.36, 0.54), "rlm66_dark_grey")
    mb.box((wx, -0.56, 0.10), (0.026, 0.36, 0.54), "rlm66_dark_grey")

    # Authentic Pe-2 oval waist window steel coaming ring + clear Perspex wind-screen pane
    oval_pts = [
        (wx - s * 0.015, -0.04 + 0.32 * math.cos(math.tau * k / 24), 0.10 + 0.24 * math.sin(math.tau * k / 24))
        for k in range(24)
    ]
    mb.tube(oval_pts, 0.014, "steel_machined", segs=8, closed=True)
    mb.quad_face([(wx, -0.34, -0.14), (wx, 0.26, -0.14), (wx, 0.26, 0.34), (wx, -0.34, 0.34)],
                 "perspex_clear", double_sided=True)

    # Opposite fuselage interior sidewall, overhead arch ribs, longerons & alloy floor catwalk
    for ry in (-0.54, -0.26, 0.26, 0.54):
        mb.tube([
            (wx - s * 0.02, ry, -0.56), (-s * 0.72, ry, -0.56),
            (-s * 0.72, ry, 0.62), (wx - s * 0.02, ry, 0.62),
        ], 0.014, "aluminum_bare", segs=6)
    mb.box((-s * 0.74, -0.04, 0.04), (0.026, 1.24, 1.18), "rlm66_dark_grey")
    mb.box((-s * 0.30, -0.04, -0.54), (0.86, 1.24, 0.026), "rlm02_grau", bevel=0.003)
    for gx in range(4):
        mb.box((-s * (0.04 + gx * 0.16), -0.04, -0.52), (0.09, 1.18, 0.014), "aluminum_bare", bevel=0.002)

    # Swivel pintle socket post, 250-rd 7.62 mm ShKAS belt box & canvas brass bag
    mb.cyl((wx - s * 0.06, 0.0, -0.52), (wx - s * 0.06, 0.0, -0.14), 0.018, 0.020, "steel_machined", segs=12)
    mb.box((-s * 0.14, 0.34, -0.38), (0.18, 0.28, 0.20), "rlm02_grau", bevel=0.004)
    mb.box((-s * 0.12, -0.28, -0.38), (0.12, 0.18, 0.16), "canvas_olive", bevel=0.008)

    obj = mb.finish(f"BayInterior_{sid}_Waist", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("Pe2Stations")
    bpy.context.scene.collection.children.link(col)

    # 1. FT dorsal semi-turret (1x 12.7 mm Berezin UBT, K-8T ring-and-bead sight)
    h_dorsal = create_station_hierarchy(
        "dorsal", body_to_blender((0.72, 0.0, -1.08)), col, start_az_deg=180.0, start_el_deg=15.0,
    )
    w_dorsal = build_weapon_m2_50_single("dorsal", h_dorsal["pitch"], col, barrel_length=0.80)
    build_sight_ring_and_bead("dorsal", h_dorsal["pitch"], col, sight_origin=w_dorsal["recommended_sight_origin"])
    create_empty("EyeTrack_dorsal", w_dorsal["recommended_eye_track"], h_dorsal["pitch"], col, display_size=0.09)
    _build_pe2_ft_dorsal_bay(h_dorsal["root"], col)

    # 2. MV-2 / LU ventral hatch mount (1x 12.7 mm Berezin UBT, K-8T/OP-2L sight)
    h_vent = create_station_hierarchy(
        "ventral", body_to_blender((-2.85, 0.0, 0.58)), col, start_az_deg=180.0, start_el_deg=-16.0,
    )
    w_vent = build_weapon_m2_50_single("ventral", h_vent["pitch"], col, barrel_length=0.78)
    build_sight_ring_and_bead("ventral", h_vent["pitch"], col, sight_origin=w_vent["recommended_sight_origin"])
    create_empty("EyeTrack_ventral", w_vent["recommended_eye_track"], h_vent["pitch"], col, display_size=0.09)
    _build_pe2_ventral_lu_bay(h_vent["root"], col)

    # 3 & 4. Port & starboard oval fuselage waist window sockets (1x 7.62 mm ShKAS each)
    for sid, side, piv_body, az0 in (
        ("beam_left", -1, (-3.28, -0.61, -0.03), -100.0),
        ("beam_right", 1, (-3.28, 0.61, -0.03), 100.0),
    ):
        hb = create_station_hierarchy(sid, body_to_blender(piv_body), col, start_az_deg=az0, start_el_deg=0.0)
        wb = build_weapon_mg81_single(sid, hb["pitch"], col, barrel_length=0.62)
        build_sight_ring_and_bead(sid, hb["pitch"], col, sight_origin=wb["recommended_sight_origin"])
        create_empty(f"EyeTrack_{sid}", wb["recommended_eye_track"], hb["pitch"], col, display_size=0.09)
        _build_pe2_waist_bay(sid, hb["root"], col, side=side)

    bpy.context.view_layer.update()
    export_stations_glb(OUT_GLB, list(col.objects))

    tris = 0
    for obj in col.objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            tris += len(obj.data.loop_triangles)
    print(f"[pe2] wrote {OUT_GLB} ({OUT_GLB.stat().st_size / 1024.0:.1f} KB, {tris:,} tris, {len(col.objects)} nodes)")


if __name__ == "__main__":
    main()
