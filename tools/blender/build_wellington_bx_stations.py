"""Build Vickers Wellington B Mk X first-person non-pilot crew stations (Spec 0103 / ADR-0054).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015).
See `LICENSE-ASSETS.md`.

Generates `game/assets/aircraft/wellington-bx/model/wellington-bx_stations.glb`
containing 3 hero first-person stations showcasing Barnes Wallis's iconic
diagonal crisscross geodetic alloy-lattice interior structure backed by dark
doped inner linen fabric (Blender frame: +X starboard, +Y nose, +Z up):
  1. `nose`       — Frazer-Nash FN.5/FN.5A twin .303 nose cupola with 600-rpg
                    armrest boxes, Palmer handlebars, Mk II/III reflector sight,
                    and visible geodetic diamond fuselage framing aft.
  2. `tail`       — Frazer-Nash FN.20/FN.20A quad .303 tail cupola with Bomber
                    Command removed central night-vision panel, 9 mm frontal
                    armour, twin sliding Perspex doors opening onto the long
                    Barnes Wallis geodetic alloy-lattice tail tunnel, and twin
                    curved servo steel ammunition tracks.
  3. `bombardier` — Unobstructed lower glazed chin compartment beneath the FN.5
                    ring with diagonal geodetic sidewall lattice, flat optical
                    aiming panel, prone mattress, and 3D RAF Mk XIV bombsight.

Run:
    flock /tmp/iron-skies-blender.lock blender --background \\
        --python tools/blender/build_wellington_bx_stations.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gunner_station_kit import (  # noqa: E402
    MeshBuilder,
    _dir_to_euler_bl,
    body_to_blender,
    build_sight_reflector_fixed,
    build_turret_fn20_quad,
    build_turret_fn_twin,
    build_weapon_browning303_quad,
    build_weapon_browning303_twin,
    create_empty,
    create_station_hierarchy,
    ensure_inward_normals,
    export_stations_glb,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/wellington-bx/model/wellington-bx_stations.glb"

# Authoritative body-frame coordinates (gunners.json & bombing.json)
NOSE_PIVOT_BODY = (8.50, 0.0, 0.22)
TAIL_PIVOT_BODY = (-8.65, 0.0, -0.15)
BOMB_EYE_BODY = (7.55, 0.0, 0.28)
BOMB_LOOK_BODY = (0.73, 0.0, 0.68)


def _add_geodetic_tunnel_bay(
    mb: MeshBuilder,
    y0: float,
    y1: float,
    rx0: float,
    rz0: float,
    rx1: float,
    rz1: float,
    z_center: float,
    eye_ref: tuple[float, float, float],
    *,
    n_bays: int = 7,
    n_angles: int = 10,
    cap_end_y0: bool = False,
    cap_end_y1: bool = False,
) -> None:
    """Build an inward-facing doped-fabric fuselage tunnel lined with iconic Barnes Wallis
    helical diagonal crisscross `geodetic_alloy` lattice ribs!
    """
    n_ring = 20
    rings = []
    for t in (0.0, 0.5, 1.0):
        yy = y0 + (y1 - y0) * t
        rx = rx0 + (rx1 - rx0) * t
        rz = rz0 + (rz1 - rz0) * t
        rings.append([(rx * math.cos(math.tau * k / n_ring), yy, z_center + rz * math.sin(math.tau * k / n_ring)) for k in range(n_ring)])
    # Dark doped inner linen lining behind the alloy geodetic lattice
    mb.inward_shell(rings, "leather_brown", eye_ref, closed_ring=True, cap_lo=cap_end_y0, cap_hi=cap_end_y1)

    # Helical left-hand and right-hand Barnes Wallis geodetic alloy channel spirals
    def _pt(t_y: float, ang: float, inset: float = 0.955) -> tuple[float, float, float]:
        yy = y0 + (y1 - y0) * t_y
        rx = (rx0 + (rx1 - rx0) * t_y) * inset
        rz = (rz0 + (rz1 - rz0) * t_y) * inset
        return (rx * math.cos(ang), yy, z_center + rz * math.sin(ang))

    d_ang = math.tau / n_angles
    for handed in (-1.0, 1.0):
        for s_idx in range(n_angles):
            base_ang = s_idx * d_ang
            pts = [_pt(k / n_bays, base_ang + handed * (k * 0.55), inset=0.955) for k in range(n_bays + 1)]
            mb.tube(pts, 0.0085, "geodetic_alloy", segs=6)
    # Longitudinal duralumin stringers at quarter points
    for ang_deg in (0.0, 60.0, 120.0, 180.0, 240.0, 300.0):
        a = math.radians(ang_deg)
        mb.tube([_pt(t, a, inset=0.968) for t in (0.0, 0.5, 1.0)], 0.011, "raf_grey_green", segs=6)


def _add_wellington_fn5_details(h: dict, col: bpy.types.Collection, eye_ref: tuple[float, float, float]) -> None:
    """FN.5 600-rpg armrest boxes, chin hatch & aft Barnes Wallis geodetic nose fuselage tunnel."""
    # Fixed geodetic fuselage interior behind the FN.5 turret ring (strictly aft y = -1.45..-0.48!)
    geo = MeshBuilder(default_double_sided=True)
    _add_geodetic_tunnel_bay(
        geo, y0=-1.42, y1=-0.48, rx0=0.64, rz0=0.68, rx1=0.50, rz1=0.54,
        z_center=-0.04, eye_ref=eye_ref, n_bays=4, n_angles=8, cap_end_y0=True,
    )
    geo.ring((0.0, -0.47, -0.04), (0.0, 1.0, 0.0), 0.50, 0.020, "raf_grey_green", segs=22, tube_segs=8)
    geo_obj = geo.finish("GeodeticAftWall_nose_Wellington", h["root"], col, eye_ref=eye_ref)
    ensure_inward_normals(geo_obj, eye_ref)

    # Rotating FN.5 600-rpg armrest boxes, lower bomb-aimer hatch & hydraulic valves
    mb = MeshBuilder(default_double_sided=True)
    for sx in (-1.0, 1.0):
        mb.box((sx * 0.31, -0.06, -0.18), (0.12, 0.28, 0.19), "raf_grey_green", bevel=0.005)
        mb.box((sx * 0.31, -0.06, -0.08), (0.128, 0.29, 0.014), "geodetic_alloy", bevel=0.002)
    mb.cyl((0.0, -0.06, -0.45), (0.0, -0.06, -0.43), 0.22, 0.22, "raf_grey_green", segs=18)
    mb.box((-0.37, -0.16, -0.14), (0.045, 0.14, 0.11), "rlm66_dark_grey", bevel=0.003)
    mb.cyl((-0.345, -0.16, -0.11), (-0.33, -0.16, -0.11), 0.009, 0.009, "warning_lamp_red", segs=10)
    mb.finish("Details_nose_FN5", h["yaw"], col)


def _add_wellington_fn20_geodetic_tail(h: dict, col: bpy.types.Collection) -> None:
    """Long Barnes Wallis geodetic rear tunnel ahead of FN.20 + servo ammo tracks + sliding doors."""
    # Fixed geodetic rear tunnel running FORWARD from y = +0.54 to +2.60 in unrotated aircraft frame!
    # (TurretYaw_tail starts rotated 180 deg looking -Y, so +Y is directly behind the gunner's doors!)
    eye_root = (0.0, 0.42, 0.15)
    tun = MeshBuilder(default_double_sided=True)
    _add_geodetic_tunnel_bay(
        tun, y0=0.54, y1=2.55, rx0=0.54, rz0=0.62, rx1=0.68, rz1=0.84,
        z_center=0.04, eye_ref=eye_root, n_bays=8, n_angles=10, cap_end_y1=True,
    )
    # Wooden/alloy duckboard catwalk + twin 2,500-rpg steel ammo conveyor channels running down tunnel
    tun.box((0.0, 1.54, -0.52), (0.36, 2.00, 0.025), "canvas_olive", bevel=0.003)
    for sx in (-0.22, 0.22):
        tun.box((sx, 1.54, -0.44), (0.065, 1.96, 0.08), "steel_machined", bevel=0.003)
    tun.ring((0.0, 0.53, 0.04), (0.0, 1.0, 0.0), 0.54, 0.022, "raf_grey_green", segs=24, tube_segs=8)
    tun_obj = tun.finish("GeodeticTailTunnel_tail_Wellington", h["root"], col, eye_ref=eye_root)
    ensure_inward_normals(tun_obj, eye_root)

    # Rotating FN.20 interior hardware: 9 mm frontal armour, curved servo tracks & twin sliding doors
    mb = MeshBuilder(default_double_sided=True)
    mb.box((0.0, 0.16, -0.24), (0.36, 0.020, 0.28), "gunmetal_parkerized", bevel=0.004)
    for sx in (-1.0, 1.0):
        for off_x, off_z in ((0.22, -0.16), (0.31, -0.22)):
            pts = [
                (sx * off_x, -0.50, -0.42),
                (sx * (off_x + 0.07), -0.34, -0.37),
                (sx * (off_x + 0.08), -0.16, off_z - 0.05),
                (sx * off_x, -0.02, off_z + 0.08),
            ]
            mb.tube(pts, 0.016, "steel_machined", segs=8)
            mb.brass_belt(pts[1:], cart_len=0.064, cart_r=0.0045, count=5)
        # Twin sliding Perspex doors looking forward into the geodetic tail tunnel
        mb.box((sx * 0.22, -0.52, -0.04), (0.20, 0.018, 0.56), "raf_grey_green", bevel=0.003)
        mb.quad_face(
            [(sx * 0.14, -0.505, -0.22), (sx * 0.28, -0.505, -0.22),
             (sx * 0.28, -0.505, 0.20), (sx * 0.14, -0.505, 0.20)],
            "perspex_clear", double_sided=True,
        )
    mb.box((0.40, -0.18, -0.12), (0.045, 0.14, 0.12), "rlm66_dark_grey", bevel=0.003)
    mb.cyl((0.375, -0.16, -0.09), (0.36, -0.16, -0.09), 0.008, 0.008, "warning_lamp_red", segs=10)
    mb.finish("Details_tail_FN20", h["yaw"], col)


def _build_wellington_bombardier(col: bpy.types.Collection) -> None:
    """Unobstructed lower glazed chin compartment beneath FN.5 with geodetic sidewalls & Mk XIV."""
    eye_bl = Vector(body_to_blender(BOMB_EYE_BODY))         # (0.0, 7.55, -0.28)
    look_bl = Vector(body_to_blender(BOMB_LOOK_BODY)).normalized()  # (0.0, 0.731, -0.682)

    root_bl = Vector((0.0, 7.72, -0.66))
    root = create_empty("Station_bombardier_Root", tuple(root_bl), None, col, display_size=0.14)
    eye_loc = eye_bl - root_bl  # (0.0, -0.17, +0.38)

    # 1. Lower chin Perspex glazing & geodetic alloy-lattice chin compartment walls
    bay_mb = MeshBuilder(default_double_sided=True)
    # Forward glazed chin shell (local y = 0.00..0.78 -> Bl Y = 7.72..8.50, tucked under FN.5!)
    chin_stations = ((0.00, 0.58, 0.56), (0.28, 0.52, 0.50), (0.56, 0.40, 0.38), (0.76, 0.22, 0.22))
    chin_rings = [
        [(rx * math.cos(math.tau * k / 22), yy, rz * math.sin(math.tau * k / 22)) for k in range(22)]
        for yy, rx, rz in chin_stations
    ]
    bay_mb.inward_shell(chin_rings, "perspex_clear", tuple(eye_loc), closed_ring=True, cap_hi=True)
    # Structural lower chin mullions (kept wide of central downward sightline!)
    for a_deg in (-140.0, -68.0, 68.0, 140.0):
        a = math.radians(a_deg)
        pts = [(rx * 0.96 * math.sin(a), yy, rz * 0.96 * math.cos(a)) for yy, rx, rz in chin_stations]
        bay_mb.tube(pts, 0.013, "geodetic_alloy", segs=6)

    # Aft geodetic fuselage section behind the chin glazing (local y = -0.82..0.02)
    _add_geodetic_tunnel_bay(
        bay_mb, y0=-0.82, y1=0.02, rx0=0.64, rz0=0.62, rx1=0.58, rz1=0.56,
        z_center=0.0, eye_ref=tuple(eye_loc), n_bays=4, n_angles=8, cap_end_y0=True,
    )
    # Clean underside of FN.5 nose turret ring overhead (z = +0.58, well above eye z = +0.38)
    bay_mb.ring((0.0, 0.36, 0.52), (0.0, 0.0, 1.0), 0.44, 0.022, "raf_grey_green", segs=22, tube_segs=8)
    # Floor & padded prone mattress (strictly below sightline!)
    bay_mb.box((0.0, -0.34, -0.52), (0.86, 0.86, 0.032), "raf_grey_green", bevel=0.004)
    bay_mb.box((0.0, -0.40, -0.46), (0.44, 0.64, 0.068), "leather_brown", bevel=0.012)
    bay = bay_mb.finish("BayInterior_bombardier_WellingtonGeodeticChin", root, col, eye_ref=tuple(eye_loc))
    ensure_inward_normals(bay, tuple(eye_loc))

    # 2. RAF Mk XIV vector bombsight head, flat aiming bezel & distributor panel
    sm = MeshBuilder(default_double_sided=True)
    flat_c = eye_loc + look_bl * 0.66
    sm.ring(tuple(flat_c), tuple(look_bl), 0.20, 0.014, "gunmetal_parkerized", segs=24, tube_segs=8)
    sy = eye_loc.y + 0.34
    ray_z = eye_loc.z + (look_bl.z / look_bl.y) * (sy - eye_loc.y)
    head_z = ray_z - 0.15
    sm.box((-0.18, sy, head_z), (0.14, 0.15, 0.10), "gunmetal_blued", bevel=0.006)
    sm.cyl((-0.18, sy, head_z + 0.05), (-0.18, sy, head_z + 0.095), 0.025, 0.022, "steel_machined", segs=16)
    sm.box((-0.44, -0.08, -0.10), (0.12, 0.28, 0.16), "raf_grey_green", bevel=0.005)
    sm.cyl((-0.37, -0.04, -0.06), (-0.34, -0.04, -0.06), 0.020, 0.020, "brass_casings", segs=12)
    sm.box((0.44, -0.08, -0.10), (0.12, 0.28, 0.16), "rlm66_dark_grey", bevel=0.004)
    sm.cyl((0.37, -0.02, -0.06), (0.35, -0.02, -0.06), 0.010, 0.010, "warning_lamp_red", segs=10)
    sm.finish("Bombsight_bombardier_RafMk14", root, col)

    look_rot = _dir_to_euler_bl(tuple(look_bl))
    create_empty("EyeTrack_bombardier", tuple(eye_loc), root, col, rotation_euler=look_rot, display_size=0.09)
    create_empty("EyeAds_bombardier", tuple(eye_loc + look_bl * 0.22), root, col, rotation_euler=look_rot, display_size=0.07)


def build_all() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("WellingtonStations")
    bpy.context.scene.collection.children.link(col)

    # 1. Frazer-Nash FN.5 Nose Turret (2x .303, geodetic fuselage aft wall)
    h_nose = create_station_hierarchy("nose", body_to_blender(NOSE_PIVOT_BODY), col, start_az_deg=0.0, start_el_deg=0.0)
    w_nose = build_weapon_browning303_twin("nose", h_nose["pitch"], col, barrel_spacing=0.26, barrel_length=1.05)
    build_sight_reflector_fixed("nose", h_nose["pitch"], col, variant="mk2_raf", sight_origin=w_nose["recommended_sight_origin"])
    create_empty("EyeTrack_nose", w_nose["recommended_eye_track"], h_nose["pitch"], col, display_size=0.09)
    enc_nose = build_turret_fn_twin("nose", h_nose["yaw"], col, seat_parent=h_nose["pitch"], glazed_sill_half_deg=60.0)
    ensure_inward_normals(enc_nose, w_nose["recommended_eye_track"])
    _add_wellington_fn5_details(h_nose, col, w_nose["recommended_eye_track"])

    # 2. Frazer-Nash FN.20 Tail Turret (4x .303, night-ops slot + long geodetic tail tunnel!)
    h_tail = create_station_hierarchy("tail", body_to_blender(TAIL_PIVOT_BODY), col, start_az_deg=180.0, start_el_deg=0.0)
    w_tail = build_weapon_browning303_quad("tail", h_tail["pitch"], col, inner_spacing=0.36, outer_spacing=0.60, barrel_length=0.66)
    build_sight_reflector_fixed("tail", h_tail["pitch"], col, variant="mk3_raf", sight_origin=w_tail["recommended_sight_origin"])
    create_empty("EyeTrack_tail", w_tail["recommended_eye_track"], h_tail["pitch"], col, display_size=0.09)
    enc_tail = build_turret_fn20_quad("tail", h_tail["yaw"], col, seat_parent=h_tail["pitch"], paint="raf_grey_green", night_ops_cutout=True)
    ensure_inward_normals(enc_tail, w_tail["recommended_eye_track"])
    _add_wellington_fn20_geodetic_tail(h_tail, col)

    # 3. Prone Lower Chin Bomb Aimer (geodetic sidewalls + RAF Mk XIV)
    _build_wellington_bombardier(col)

    bpy.context.view_layer.update()
    export_stations_glb(OUT_GLB, list(col.objects))

    tris = 0
    for obj in col.objects:
        if obj.type == "MESH":
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            tris += sum(max(0, len(f.verts) - 2) for f in bm.faces)
            bm.free()
    size_kb = OUT_GLB.stat().st_size / 1024.0
    print(f"[wellington-bx] wrote {OUT_GLB} ({tris:,} tris, {size_kb:.1f} KB, {len(col.objects)} objects)")


if __name__ == "__main__":
    build_all()
