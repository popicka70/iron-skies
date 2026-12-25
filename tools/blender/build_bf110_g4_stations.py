"""Procedural ADR-0015 3D non-pilot crew stations for Messerschmitt Bf 110 G-4/R6 (Spec 0106 / ADR-0057).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/bf110-g4/model/bf110-g4_stations.glb` with 2 stations:
  - `rear`     (Heckstand: GSL-K 81Z curved sliding rail, twin 7.92 mm MG 81Z,
                paired rectangular 850-rd belt boxes & chutes, VE 42 / Kreiskorn sight)
  - `radar_op` (Middle Bordfunker seat facing forward at dual green-phosphor
                FuG 220b Lichtenstein SN-2 radar CRT scopes & FuG 16ZY radio rack)

Run:
    flock /tmp/iron-skies-blender.lock blender --background \\
        --python tools/blender/build_bf110_g4_stations.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gunner_station_kit import (  # noqa: E402
    MeshBuilder,
    _dir_to_euler_bl,
    body_to_blender,
    build_radar_operator_station,
    build_sight_ring_and_bead,
    build_weapon_mg81z_twin,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/bf110-g4/model/bf110-g4_stations.glb"


def _build_rear_greenhouse_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Angular RLM 66 Bf 110 G-4 Heckstand greenhouse with GSL-K 81Z curved rail & rectangular belt boxes."""
    eye_ref = (0.0, 0.34, 0.14)
    mb = MeshBuilder(default_double_sided=True)

    # Angular flat-panel G-series canopy greenhouse framing (open aft slot around -Y!)
    can_sts = (
        (0.86, 0.40, 0.25, -0.18, 0.34),
        (0.42, 0.39, 0.24, -0.18, 0.32),
        (0.02, 0.36, 0.21, -0.18, 0.28),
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

    # Curved steel GSL-K 81Z (Gleitschienenlafette klein 81Z) transverse sliding rail
    rail_pts = [
        (0.26 * math.sin(math.radians(-68 + 136 * i / 14)),
         -0.06 - 0.14 * math.cos(math.radians(-68 + 136 * i / 14)),
         -0.08)
        for i in range(15)
    ]
    mb.tube(rail_pts, 0.015, "steel_machined", segs=10)
    for rx in (-0.26, 0.26):
        mb.cyl((rx, -0.11, -0.28), (rx, -0.11, -0.08), 0.014, 0.014, "rlm66_dark_grey", segs=8)

    # Lower RLM 66 cockpit sidewalls, floor deck & gunner seat ahead (+Y)
    mb.box((0.0, 0.38, -0.44), (0.72, 1.12, 0.032), "rlm66_dark_grey", bevel=0.004)
    for sx in (-0.37, 0.37):
        mb.box((sx, 0.36, -0.31), (0.03, 1.08, 0.28), "rlm66_dark_grey")
    mb.box((0.0, 0.48, -0.34), (0.34, 0.28, 0.042), "leather_brown", bevel=0.008)

    # Paired authentic RECTANGULAR sheet-metal 850-rd MG 81Z belt boxes & chutes (NO saddle drums!)
    for sx in (-0.26, 0.26):
        mb.box((sx, 0.12, -0.22), (0.11, 0.34, 0.22), "rlm66_dark_grey", bevel=0.005)
        mb.box((sx, 0.12, -0.10), (0.115, 0.35, 0.018), "steel_machined", bevel=0.002)
        mb.tube([(sx, 0.06, -0.10), (sx * 0.72, -0.02, -0.05), (sx * 0.38, -0.04, -0.02)],
                0.019, "aluminum_bare", segs=8)
        mb.box((sx * 0.65, -0.16, -0.24), (0.09, 0.18, 0.14), "canvas_olive", bevel=0.008)

    # Forward rollover hoop & glimpse of middle radar operator backrest (+Y = 0.86)
    mb.box((0.0, 0.84, -0.20), (0.64, 0.04, 0.44), "rlm66_dark_grey", bevel=0.004)

    obj = mb.finish("BayInterior_rear_GSLK81Z", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_radar_op_enclosure(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Middle Bordfunker angular RLM 66 greenhouse, FuG 16ZY radio rack & glowing FuG 220b SN-2 scope detail.

    `root` sits at Blender (0.0, 0.56, 0.995) so the raised, upward-tilted `RadarConsole_radar_op_FuG220b`
    and both emerald-green phosphor CRT scopes sit cleanly ABOVE the Bf 110 fuselage crown (z = 0.79 m)
    while staying below the -7.5 deg forward sightline from EyeTrack_radar_op (local (0, -0.34, +0.005)).
    """
    eye_ref = (0.0, -0.34, 0.005)
    mb = MeshBuilder(default_double_sided=True)

    # Exterior Bf 110 greenhouse canopy (y > -0.05) already provides the crisp forward angular glazing
    # and transverse bows; build only the rear Bordfunker rollover bow behind the eye (-Y = -0.56) so
    # there is zero doubled overhead canopy framing in the forward view!
    aft_arch = [(-0.38, -0.56, -0.24), (-0.24, -0.56, 0.06), (0.24, -0.56, 0.06), (0.38, -0.56, -0.24)]
    mb.tube(aft_arch, 0.013, "rlm66_dark_grey", segs=6)

    # Lower RLM 66 deck sills & tubular cord-net Bordfunker seat behind eye (-Y)
    mb.box((0.0, -0.04, -0.24), (0.74, 1.10, 0.026), "rlm66_dark_grey", bevel=0.004)
    for sx in (-0.37, 0.37):
        mb.box((sx, -0.04, -0.21), (0.03, 1.06, 0.12), "rlm66_dark_grey")
    mb.box((0.0, -0.34, -0.20), (0.36, 0.30, 0.032), "canvas_olive", bevel=0.006)
    mb.tube([(-0.19, -0.48, -0.22), (-0.19, -0.48, 0.04), (0.19, -0.48, 0.04), (0.19, -0.48, -0.22)],
            0.012, "steel_machined", segs=8)

    # Low glare-shield console pedestal & pilot armour apron strictly <= world z = 0.84 (local z <= -0.155)
    mb.box((0.0, 0.36, -0.22), (0.58, 0.14, 0.10), "rlm66_dark_grey", bevel=0.004)

    # FuG 16ZY radio receiver / homing control boxes along port & starboard sidewalls (world z = 0.80..0.93)
    mb.box((-0.31, -0.04, -0.13), (0.11, 0.44, 0.13), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.31, -0.04, -0.13), (0.11, 0.44, 0.13), "rlm66_dark_grey", bevel=0.004)
    for dy in (-0.14, 0.0, 0.14):
        mb.cyl((-0.25, dy, -0.11), (-0.235, dy, -0.11), 0.018, 0.018, "brass_casings", segs=12)
        mb.cyl((0.235, dy, -0.11), (0.25, dy, -0.11), 0.016, 0.016, "steel_machined", segs=12)

    # Authentic FuG 220b Lichtenstein SN-2 dual scope detail on the upward-tilted (-20 deg) face:
    # - Dual recessed CRT range-scale bezels, glowing green horizontal/vertical trace axes, range ticks & echo blips
    # - Upper row of machined steel & brass gain/range tuning knobs clearly above the fuselage deck (world z >= 0.81)!
    tilt = math.radians(-20.0)
    ct, st = math.cos(tilt), math.sin(tilt)
    z_off = -0.020  # matches RadarConsole_radar_op_FuG220b local offset (0.0, 0.0, -0.020)

    def _c2r(cx: float, cy: float, cz: float) -> tuple[float, float, float]:
        return (cx, cy * ct - cz * st, z_off + cy * st + cz * ct)

    for ox in (-0.11, 0.11):
        # Dark recessed cathode-ray tube glass face behind the glowing green phosphor traces
        mb.cyl(_c2r(ox, 0.0445, -0.10), _c2r(ox, 0.0465, -0.10), 0.049, 0.049, "gunmetal_blued", segs=22)
        # Angled rubber glare-hood collar around each phosphor CRT screen
        hood_ring = [
            _c2r(ox + 0.055 * math.cos(a), 0.032, -0.10 + 0.055 * math.sin(a))
            for a in (math.tau * k / 18 for k in range(18))
        ]
        mb.tube(hood_ring, 0.0055, "rubber_grip", segs=6, closed=True)
        # Glowing green phosphor center range baseline + calibrated tick bars + radar target echo spike!
        mb.cyl(_c2r(ox, 0.0425, -0.145), _c2r(ox, 0.0425, -0.055), 0.0024, 0.0024, "crt_phosphor_green", segs=6)
        mb.cyl(_c2r(ox - 0.042, 0.0425, -0.10), _c2r(ox + 0.042, 0.0425, -0.10), 0.0020, 0.0020, "crt_phosphor_green", segs=6)
        for tz in (-0.132, -0.116, -0.084, -0.068):
            mb.cyl(_c2r(ox - 0.013, 0.0425, tz), _c2r(ox + 0.013, 0.0425, tz), 0.0018, 0.0018, "crt_phosphor_green", segs=6)
        # Bright target return blip offset right/left on azimuth & elevation scopes
        blip_dir = 0.026 if ox < 0 else -0.022
        mb.cyl(_c2r(ox, 0.0415, -0.082), _c2r(ox + blip_dir, 0.0415, -0.082), 0.0034, 0.0020, "crt_phosphor_green", segs=6)
        # Subtle glowing range-ring rim inside scope bezel
        mb.ring(_c2r(ox, 0.0435, -0.10), (0.0, -ct, -st), 0.047, 0.0024, "crt_phosphor_green", segs=22, tube_segs=6)

    # Accessible row of range, brilliance & gain knobs cleanly above the deck (local z = -0.168 -> world z = 0.818)
    for kx, kmat in ((-0.19, "steel_machined"), (-0.06, "brass_casings"), (0.0, "steel_machined"),
                     (0.06, "brass_casings"), (0.19, "steel_machined")):
        mb.cyl(_c2r(kx, 0.026, -0.168), _c2r(kx, 0.052, -0.168), 0.011, 0.0095, kmat, segs=12)
    # Power toggle switch & amber/red indicator bezel between scopes
    mb.cyl(_c2r(0.0, 0.036, -0.115), _c2r(0.0, 0.052, -0.115), 0.006, 0.006, "steel_machined", segs=8)

    obj = mb.finish("BayInterior_radar_op_Greenhouse", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("Bf110Stations")
    bpy.context.scene.collection.children.link(col)

    # 1. Rear Heckstand (twin 7.92 mm MG 81Z on GSL-K 81Z sliding rail, VE 42 / Kreiskorn sight)
    h_rear = create_station_hierarchy("rear", body_to_blender((-0.56, 0.0, -0.90)), col, start_az_deg=180.0, start_el_deg=5.0)
    w_rear = build_weapon_mg81z_twin("rear", h_rear["pitch"], col, barrel_spacing=0.11, barrel_length=0.66)
    build_sight_ring_and_bead("rear", h_rear["pitch"], col, sight_origin=w_rear["recommended_sight_origin"])
    create_empty("EyeTrack_rear", w_rear["recommended_eye_track"], h_rear["pitch"], col, display_size=0.09)
    _build_rear_greenhouse_bay(h_rear["root"], col)

    # 2. Middle Bordfunker radar_op (FuG 220b Lichtenstein SN-2 dual green phosphor CRT scopes)
    # Place root at Bl (0.0, 0.56, 0.995) so the upward-tilted (-20 deg) FuG 220b dual CRT scopes sit
    # cleanly ABOVE the Bf 110 fuselage crown (z = 0.79 m), and pitch EyeTrack_radar_op at Bl (0.0, 0.22, 1.00)
    # slightly downward (-7.5 deg) so BOTH glowing green scopes frame the lower-center view while the center
    # sightline clears the console top & forward windscreen cleanly to the horizon!
    eye_bl = body_to_blender((0.22, 0.0, -1.00))
    r_root = create_empty("Station_radar_op_Root", (eye_bl[0], eye_bl[1] + 0.34, eye_bl[2] - 0.005), None, col, display_size=0.14)
    r_res = build_radar_operator_station("radar_op", r_root, col, paint="rlm66_dark_grey", eye_offset=(0.0, -0.34, 0.005))
    r_res["console"].location = (0.0, 0.0, -0.020)
    r_res["console"].rotation_euler = (math.radians(-20.0), 0.0, 0.0)
    pitch_rad = math.radians(-7.5)
    r_res["eye_track"].rotation_euler = _dir_to_euler_bl((0.0, math.cos(pitch_rad), math.sin(pitch_rad)))
    _build_radar_op_enclosure(r_root, col)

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
