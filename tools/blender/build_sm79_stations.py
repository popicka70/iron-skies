"""Procedural ADR-0015 3D non-pilot crew stations for Savoia-Marchetti SM.79 Sparviero (Spec 0200 / ADR-0046).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/sm79/model/sm79_stations.glb` with 5 authentic
Regia Aeronautica SM.79 non-pilot stations:
  - `dorsal`     (Aft dorsal *gobbo* fairing: 1x 12.7 mm Breda-SAFAT, 500-rd belt,
                  ring-and-bead AA sight, arched Grigio Azzurro turtledeck fairing,
                  curved steel traverse cradle, ammo tray & brass collector bag)
  - `ventral`    (Aft ventral gondola: 1x 12.7 mm Breda-SAFAT, 500-rd belt,
                  ring-and-bead sight, prone Italian leather mat & gondola trough)
  - `waist_l`    (Port open-slipstream waist hatch: 1x 7.7 mm Breda-SAFAT, 500-rd belt,
                  ring-and-bead sight, tubular SIAI fuselage framing & clear slipstream baffle)
  - `waist_r`    (Starboard open-slipstream waist hatch: 1x 7.7 mm Breda-SAFAT, 500-rd belt,
                  ring-and-bead sight, tubular SIAI fuselage framing & clear slipstream baffle)
  - `bombardier` (Forward ventral gondola *Jozza* U.3 optical bombsight bay: prone chest
                  cushion, downward-forward glazed optical flat, Jozza U.3 sight tube &
                  electrical bomb-release distributor box)

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 \\
        --python tools/blender/build_sm79_stations.py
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
    build_sight_ring_and_bead,
    build_waist_window_bay,
    build_weapon_mg131,
    build_weapon_mg81_single,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/sm79/model/sm79_stations.glb"

# Regia Aeronautica Grigio Azzurro Chiaro matches `raf_grey_green` closely in gunner_station_kit
IT_INTERIOR = "raf_grey_green"


def _build_dorsal_gobbo_bay(
    root: bpy.types.Object,
    yaw: bpy.types.Object,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    """Aft dorsal *gobbo* ("hunchback") flexible 12.7 mm Breda-SAFAT compartment."""
    eye_ref = (0.0, 0.36, 0.14)
    mb = MeshBuilder(default_double_sided=True)

    # Forward raised *gobbo* fairing & side glazing windows (+Y = +0.20..+1.10 ahead of gun)
    can_sts = (
        (1.08, 0.42, 0.28, -0.34, 0.28),
        (0.55, 0.40, 0.26, -0.34, 0.24),
        (0.18, 0.36, 0.24, -0.32, 0.16),
    )
    rings = [
        [(-w_b, y_s, z_b), (-w_t, y_s, z_t), (w_t, y_s, z_t), (w_b, y_s, z_b)]
        for y_s, w_b, w_t, z_b, z_t in can_sts
    ]
    mb.inward_shell(rings, "perspex_clear", eye_ref, closed_ring=False)
    for ring in rings:
        mb.tube(ring, 0.014, IT_INTERIOR, segs=6)
    for k in range(4):
        mb.tube([r[k] for r in rings], 0.013, IT_INTERIOR, segs=6)

    # Solid dorsal *gobbo* coaming deck, tubular steel SIAI longerons & gunner platform below boreline
    mb.box((0.0, 0.50, -0.52), (0.86, 1.32, 0.032), IT_INTERIOR, bevel=0.004)
    for sx in (-0.42, 0.42):
        mb.box((sx, 0.50, -0.38), (0.026, 1.30, 0.26), IT_INTERIOR)
        mb.tube([(sx * 0.94, 1.08, -0.24), (sx * 0.90, 0.30, -0.24), (sx * 0.84, -0.14, -0.26)],
                0.014, "steel_machined", segs=8)
    # Aft fuselage deck sill below minimum elevation (+6 deg)
    mb.box((0.0, -0.18, -0.38), (0.72, 0.032, 0.26), IT_INTERIOR, bevel=0.004)

    # Curved steel Breda-SAFAT traverse arc & twin pintle struts
    arc_pts = [
        (
            0.28 * math.sin(math.radians(-62 + 124 * i / 14)),
            -0.02 - 0.14 * math.cos(math.radians(-62 + 124 * i / 14)),
            -0.12,
        )
        for i in range(15)
    ]
    mb.tube(arc_pts, 0.014, "steel_machined", segs=10)
    for rx in (-0.26, 0.26):
        mb.cyl((rx, -0.09, -0.36), (rx, -0.09, -0.12), 0.013, 0.013, IT_INTERIOR, segs=8)

    # Canvas folding gunner seat & AR.8 radio set on forward bulkhead (+Y = 1.02)
    mb.box((0.0, 0.58, -0.40), (0.34, 0.26, 0.042), "leather_brown", bevel=0.008)
    mb.box((0.0, 1.04, -0.20), (0.76, 0.036, 0.48), IT_INTERIOR, bevel=0.004)
    mb.box((-0.16, 0.96, -0.14), (0.24, 0.12, 0.20), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.18, 0.96, -0.14), (0.22, 0.12, 0.18), "rlm66_dark_grey", bevel=0.004)
    mb.cyl((0.10, 0.895, -0.10), (0.10, 0.880, -0.10), 0.010, 0.010, "warning_lamp_red", segs=10)

    bay = mb.finish("BayInterior_dorsal_GobboBreda", root, col, eye_ref=eye_ref)
    ensure_inward_normals(bay, eye_ref)

    # Rotating steel fork cradle, 500-rd 12.7 mm belt box & canvas brass bag on yaw
    ym = MeshBuilder(default_double_sided=True)
    for sx in (-0.16, 0.16):
        ym.cyl((sx, 0.0, -0.10), (sx * 0.65, 0.0, 0.01), 0.014, 0.012, "steel_machined", segs=10)
    ym.box((-0.20, -0.04, -0.16), (0.12, 0.28, 0.20), "rlm66_dark_grey", bevel=0.004)
    ym.box((0.20, -0.04, -0.18), (0.10, 0.20, 0.18), "canvas_olive", bevel=0.008)
    ym.finish("TurretCradle_dorsal_Gobbo", yaw, col)
    return bay


def _build_ventral_gondola_bay(root: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Aft ventral gondola prone 12.7 mm Breda-SAFAT gunner bay (open aft toward -Y)."""
    eye_ref = (0.0, 0.34, 0.10)
    mb = MeshBuilder(default_double_sided=True)

    # Curved metal/wood ventral gondola trough running forward (+Y) from aft gun aperture (-Y)
    trough = []
    for y_s, hw, z_bot in ((1.10, 0.36, -0.22), (0.45, 0.38, -0.24), (-0.08, 0.34, -0.20)):
        ring = []
        for j in range(11):
            ang = math.radians(-105.0 + 210.0 * j / 10.0)
            ring.append((hw * math.sin(ang), y_s, z_bot + 0.32 * (1.0 - math.cos(ang))))
        trough.append(ring)
    mb.inward_shell(trough, IT_INTERIOR, eye_ref, closed_ring=False)

    # Fuselage belly ceiling well above gunner eye (+0.52 m Z so depressed -48 deg sight stays clear!)
    mb.box((0.0, 0.52, 0.54), (0.78, 1.18, 0.03), IT_INTERIOR)
    mb.box((0.0, -0.05, 0.36), (0.78, 0.02, 0.36), IT_INTERIOR)
    mb.box((0.0, 1.10, 0.16), (0.78, 0.02, 0.78), IT_INTERIOR)
    for sx in (-0.38, 0.38):
        mb.box((sx, 0.52, 0.35), (0.02, 1.18, 0.38), IT_INTERIOR)
    # Brown Italian leather prone mat (+Y)
    mb.box((0.0, 0.58, -0.17), (0.44, 0.86, 0.060), "leather_brown", bevel=0.012)
    # Side observation glazing strips
    for sx in (-0.35, 0.35):
        mb.quad_face([(sx, -0.24, -0.02), (sx, 0.52, -0.02), (sx, 0.52, 0.24), (sx, -0.24, 0.24)],
                     "perspex_clear", double_sided=True)
    # 500-rd 12.7 mm belt box & brass collector bag flanking gunner
    mb.box((-0.26, 0.12, -0.08), (0.11, 0.28, 0.16), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.26, 0.20, -0.09), (0.09, 0.20, 0.14), "canvas_olive", bevel=0.008)

    obj = mb.finish("BayInterior_ventral_GondolaBreda", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)
    return obj


def _build_waist_extras(sid: str, root: bpy.types.Object, col: bpy.types.Collection, side: int) -> None:
    """SM.79 full enclosing cabin surround around waist hatch, SIAI wall truss, ammo box & wind baffle."""
    s = -1.0 if side < 0 else 1.0
    eye_ref = (-s * 0.35, 0.0, 0.16)
    mb = MeshBuilder(default_double_sided=True)
    wx = s * 0.22

    # Full enclosing Grigio Azzurro fuselage surround walls extending past the 16:9 camera frustum
    # (exact -0.45..+0.45, z = -0.19..+0.37 window aperture stays 100% open; zero sky/ground corner leaks!)
    wx_wall = wx + s * 0.008
    mb.box((wx_wall, -1.00, 0.05), (0.024, 1.10, 2.00), IT_INTERIOR)   # aft flank wall (y = -1.55..-0.45)
    mb.box((wx_wall, +1.00, 0.05), (0.024, 1.10, 2.00), IT_INTERIOR)   # fwd flank wall (y = +0.45..+1.55)
    mb.box((wx_wall,  0.00, 0.72), (0.024, 0.94, 0.70), IT_INTERIOR)   # upper lintel wall (z = +0.37..+1.07)
    mb.box((wx_wall,  0.00, -0.58), (0.024, 0.94, 0.78), IT_INTERIOR)  # lower sill wall (z = -0.97..-0.19)
    # Cabin ceiling, floor, fore/aft bulkheads & inboard opposite partition sealing the waist compartment
    mb.box((-s * 0.28, 0.0, +0.96), (1.06, 3.06, 0.03), IT_INTERIOR)
    mb.box((-s * 0.28, 0.0, -0.88), (1.06, 3.06, 0.03), IT_INTERIOR)
    mb.box((-s * 0.28, +1.50, 0.04), (1.06, 0.03, 1.90), IT_INTERIOR)
    mb.box((-s * 0.28, -1.50, 0.04), (1.06, 0.03, 1.90), IT_INTERIOR)
    mb.box((-s * 0.80, 0.0, 0.04), (0.03, 3.06, 1.90), IT_INTERIOR)

    # Clear forward Perspex slipstream deflector at the forward frame edge (y = +0.45)
    mb.quad_face([(wx, 0.45, -0.18), (wx + s * 0.14, 0.43, -0.18),
                  (wx + s * 0.14, 0.43, 0.34), (wx, 0.45, 0.34)], "perspex_clear", double_sided=True)
    # Welded steel SIAI diagonal fuselage brace strictly on the solid forward wall (y = +0.50..+1.02, OUTSIDE window!)
    mb.tube([(wx - s * 0.04, 0.52, -0.34), (wx - s * 0.04, 1.02, 0.36)], 0.014, "steel_machined", segs=8)
    mb.box((wx - s * 0.12, 0.34, -0.34), (0.13, 0.26, 0.18), "rlm66_dark_grey", bevel=0.004)
    mb.box((wx - s * 0.08, -0.26, -0.30), (0.09, 0.18, 0.15), "canvas_olive", bevel=0.008)
    obj = mb.finish(f"BayDetails_{sid}_SiaiWaist", root, col, eye_ref=eye_ref)
    ensure_inward_normals(obj, eye_ref)


def _build_bombardier_gondola_jozza(root: bpy.types.Object, col: bpy.types.Collection) -> dict[str, bpy.types.Object]:
    """Ventral gondola forward *Jozza* U.3 prone bombardier compartment (clear downward-forward cone)."""
    eye_local = (0.0, 0.0, 0.0)
    # Matches bombing.json lookDirBody [0.52, 0.0, 0.854] -> Blender (0.0, +0.52, -0.854)
    look_dir = Vector((0.0, 0.52, -0.854)).normalized()
    eye_ref = (0.0, -0.05, 0.05)

    mb = MeshBuilder(default_double_sided=True)
    # Enclosed Grigio Azzurro ventral gondola sidewalls & ceiling (open cleanly downward-forward along look_dir!)
    mb.box((0.0, -0.10, 0.44), (0.76, 1.56, 0.032), IT_INTERIOR, bevel=0.004)
    for sx in (-0.37, 0.37):
        mb.box((sx, -0.10, 0.04), (0.026, 1.56, 0.82), IT_INTERIOR)
        mb.quad_face([(sx * 0.94, 0.05, -0.18), (sx * 0.94, 0.48, -0.18),
                      (sx * 0.94, 0.48, 0.14), (sx * 0.94, 0.05, 0.14)], "perspex_clear", double_sided=True)
    # Aft bulkhead behind bombardier
    mb.box((0.0, -0.86, 0.04), (0.76, 0.032, 0.82), IT_INTERIOR)
    # Forward nose bulkhead of gondola well ahead of optical flat (closes forward corner sky slivers cleanly!)
    mb.box((0.0, 0.64, 0.06), (0.76, 0.032, 0.78), IT_INTERIOR)

    # Prone walkway deck & leather chest cushion stopping cleanly AFT of the Jozza optical window (y <= -0.12)
    mb.box((0.0, -0.52, -0.30), (0.72, 0.78, 0.032), IT_INTERIOR, bevel=0.004)
    mb.box((0.0, -0.46, -0.25), (0.42, 0.68, 0.055), "leather_brown", bevel=0.010)

    # Clear lower-forward optical Jozza U.3 window frame ring cleanly surrounding look_dir!
    flat_c = Vector(eye_local) + look_dir * 0.48
    mb.ring(tuple(flat_c), tuple(look_dir), 0.22, 0.016, "gunmetal_parkerized", segs=26, tube_segs=8)
    # Clear Perspex glazing in the optical flat bezel
    mb.quad_face([(-0.20, 0.08, -0.34), (0.20, 0.08, -0.34),
                  (0.20, 0.44, -0.34), (-0.20, 0.44, -0.34)], "perspex_clear", double_sided=True)

    # Detailed Italian *Jozza* U.3 optical bombsight column & brass drums offset to starboard (+0.19 m X)
    jx, jy, jz = 0.19, 0.16, -0.22
    mb.cyl((jx, jy, jz - 0.12), (jx, jy, jz + 0.14), 0.044, 0.040, "gunmetal_blued", segs=18)
    mb.box((jx, jy, jz + 0.02), (0.10, 0.11, 0.11), "rlm66_dark_grey", bevel=0.004)
    for dz in (-0.03, 0.04):
        mb.cyl((jx + 0.045, jy, jz + dz), (jx + 0.088, jy, jz + dz), 0.022, 0.022, "brass_casings", segs=14)
    mb.cyl((jx - 0.035, jy - 0.02, jz + 0.12), (jx - 0.070, jy - 0.05, jz + 0.16), 0.020, 0.017, "rubber_grip", segs=12)

    # Electrical bomb-release distributor & PDI course-indicator box on port sidewall (-0.28 m X)
    mb.box((-0.28, 0.06, -0.10), (0.11, 0.28, 0.18), "rlm66_dark_grey", bevel=0.004)
    mb.cyl((-0.22, 0.08, -0.06), (-0.21, 0.08, -0.06), 0.010, 0.010, "warning_lamp_red", segs=10)
    mb.cyl((-0.22, 0.14, -0.06), (-0.21, 0.14, -0.06), 0.010, 0.010, "crt_phosphor_green", segs=10)

    bay = mb.finish("BayInterior_bombardier_JozzaU3", root, col, eye_ref=eye_ref)
    ensure_inward_normals(bay, eye_ref)

    look_rot = _dir_to_euler_bl(look_dir)
    eye_track = create_empty("EyeTrack_bombardier", eye_local, root, col, rotation_euler=look_rot, display_size=0.09)
    eye_ads = create_empty("EyeAds_bombardier", tuple(Vector(eye_local) + look_dir * 0.16), root, col,
                           rotation_euler=look_rot, display_size=0.07)
    return {"bay": bay, "eye_track": eye_track, "eye_ads": eye_ads}


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("Sm79Stations")
    bpy.context.scene.collection.children.link(col)

    # 1. Rear dorsal *gobbo* (1x 12.7 mm Breda-SAFAT, 500-rd belt, ring-and-bead AA sight)
    h_dorsal = create_station_hierarchy(
        "dorsal", body_to_blender((-1.45, 0.0, -1.72)), col, start_az_deg=180.0, start_el_deg=24.0
    )
    w_dorsal = build_weapon_mg131("dorsal", h_dorsal["pitch"], col, barrel_length=0.90)
    build_sight_ring_and_bead("dorsal", h_dorsal["pitch"], col, sight_origin=w_dorsal["recommended_sight_origin"])
    create_empty("EyeTrack_dorsal", w_dorsal["recommended_eye_track"], h_dorsal["pitch"], col, display_size=0.09)
    _build_dorsal_gobbo_bay(h_dorsal["root"], h_dorsal["yaw"], col)

    # 2. Aft ventral gondola (1x 12.7 mm Breda-SAFAT, 500-rd belt, ring-and-bead sight)
    h_vent = create_station_hierarchy(
        "ventral", body_to_blender((-5.72, 0.0, 0.76)), col, start_az_deg=180.0, start_el_deg=-16.0
    )
    w_vent = build_weapon_mg131("ventral", h_vent["pitch"], col, barrel_length=0.90)
    build_sight_ring_and_bead("ventral", h_vent["pitch"], col, sight_origin=w_vent["recommended_sight_origin"])
    create_empty("EyeTrack_ventral", w_vent["recommended_eye_track"], h_vent["pitch"], col, display_size=0.09)
    _build_ventral_gondola_bay(h_vent["root"], col)

    # 3 & 4. Port & starboard open-slipstream waist hatches (1x 7.7 mm Breda-SAFAT each, ring-and-bead)
    for sid, side, piv_body, az0 in (
        ("waist_l", -1, (-5.95, -0.62, -0.575), -90.0),
        ("waist_r", 1, (-5.95, 0.62, -0.575), 90.0),
    ):
        hw = create_station_hierarchy(sid, body_to_blender(piv_body), col, start_az_deg=az0, start_el_deg=4.0)
        ww = build_weapon_mg81_single(sid, hw["pitch"], col, barrel_length=0.72)
        build_sight_ring_and_bead(sid, hw["pitch"], col, sight_origin=ww["recommended_sight_origin"])
        create_empty(f"EyeTrack_{sid}", ww["recommended_eye_track"], hw["pitch"], col, display_size=0.09)
        build_waist_window_bay(sid, hw["root"], col, side=side, paint=IT_INTERIOR, glazed=False)
        _build_waist_extras(sid, hw["root"], col, side=side)

    # 5. Forward ventral gondola *Jozza* U.3 bombardier station
    b_root = create_empty("Station_bombardier_Root", body_to_blender((-3.75, 0.0, 0.62)), None, col, display_size=0.14)
    _build_bombardier_gondola_jozza(b_root, col)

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
