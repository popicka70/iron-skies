"""Build the Douglas C-47A Skytrain Navigator Astrodome interior station (Spec 0108 / ADR-0059).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Station hierarchy (Spec 0095 / ADR-0046):
- `Station_navigator_astrodome_Root` at Blender `(0.0, 2.900, 1.590)` (`ASTRODOME_S = 4.10`,
  `Y = 7.00 - 4.10 = 2.900 m`, `FUSELAGE_TOP(2.900) = 1.590 m`).
- `EyeTrack_navigator_astrodome` at local `(0.0, 0.0, +0.190)` -> world Blender
  `(0.000, 2.900, +1.780)` == `body_to_blender([2.900, 0.000, -1.780])`, local `+Y` Bl / `-Z` glTF
  strictly forward along nose with unobstructed 360° dorsal horizon & celestial panorama.

Note: `copilot` (`usesSharedCockpit: true`) reuses `c47_cockpit.glb` directly and MUST NOT
have a `Station_copilot_Root` node in `c47_stations.glb` (per `AircraftVisual.CrewStations.cs`).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_c47_stations.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gunner_station_kit import (  # noqa: E402
    MeshBuilder,
    _dir_to_euler_bl,
    body_to_blender,
    create_empty,
    ensure_inward_normals,
    export_stations_glb,
    get_or_create_material,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = REPO_ROOT / "game/assets/aircraft/c47/model/c47_stations.glb"
BUDGET_BYTES = int(1.8 * 1024 * 1024)

# Authoritative C-47A astrodome & fuselage coordinates (matching build_c47.py & build_c47_cockpit.py)
SPINNER_TIP_Y = 7.00
ASTRODOME_S = 4.10
ASTRO_Y = SPINNER_TIP_Y - ASTRODOME_S  # +2.900 m
ASTRO_TOP_Z = 1.590                    # FUSELAGE_TOP(2.900)
# Lowered cleanly INTO the blown Perspex dome (+0.085 m above roof rim, 0.05 m aft of center)
# with a subtle -3.5 deg forward-downward pitch so the cast clamping collar, cam latches,
# brass azimuth bezel, octant bracket & chart compartment rim frame the lower view while
# preserving a 100% unobstructed forward sightline over the roof & full 360 deg horizon!
EYE_BODY = (2.850, 0.000, -1.675)      # Sim Body (+X fwd, +Y stbd, +Z down)
EYE_BL = body_to_blender(EYE_BODY)     # (0.000, 2.850, +1.675)
ROOT_BL = (0.0, ASTRO_Y, ASTRO_TOP_Z)  # (0.000, 2.900, +1.590)
EYE_LOCAL = (
    EYE_BL[0] - ROOT_BL[0],
    EYE_BL[1] - ROOT_BL[1],
    EYE_BL[2] - ROOT_BL[2],
)  # (0.0, -0.050, +0.085)
EYE_PITCH_DEG = -3.5

# Compartment bounds in local coords (relative to ROOT_BL = (0, 2.90, 1.59)):
#   Y_local = +1.12 -> Y_bl = 4.02 m (just aft of flight-deck AFT_BULKHEAD_Y = 4.045 m)
#   Y_local = -0.86 -> Y_bl = 2.04 m (aft navigator/radio partition bulkhead)
#   Z_local = -1.28 -> Z_bl = 0.31 m (navigator companionway floor)
Y_FWD = 1.12
Y_AFT = -0.86
FLOOR_Z_L = -1.28

# Clear circular-elliptical hatch opening matching ExteriorSkin cutout & AstrodomeSill
HATCH_RX = 0.222
HATCH_RY = 0.242


def _c47_half_width(y_bl: float) -> float:
    """Piecewise-linear match to build_c47.py FUSELAGE_HALF_WIDTH over Y in [1.9, 4.1]."""
    pts = ((2.00, 1.220), (2.50, 1.185), (3.00, 1.150), (3.50, 1.085), (4.00, 0.980), (4.10, 0.956))
    if y_bl <= pts[0][0]:
        return pts[0][1]
    if y_bl >= pts[-1][0]:
        return pts[-1][1]
    for (y0, w0), (y1, w1) in zip(pts, pts[1:]):
        if y0 <= y_bl <= y1:
            t = (y_bl - y0) / (y1 - y0)
            return w0 + (w1 - w0) * t
    return 1.15


def _c47_top_z(y_bl: float) -> float:
    """Match build_c47.py FUSELAGE_TOP over Y in [1.9, 4.1]."""
    pts = ((1.90, 1.584), (2.95, 1.590), (4.05, 1.595), (4.20, 1.585))
    if y_bl <= pts[0][0]:
        return pts[0][1]
    if y_bl >= pts[-1][0]:
        return pts[-1][1]
    for (y0, z0), (y1, z1) in zip(pts, pts[1:]):
        if y0 <= y_bl <= y1:
            t = (y_bl - y0) / (y1 - y0)
            return z0 + (z1 - z0) * t
    return 1.590


def _c47_bot_z(y_bl: float) -> float:
    """Match build_c47.py FUSELAGE_BOTTOM over Y in [1.9, 4.1]."""
    t = max(0.0, min(1.0, (y_bl - 2.0) / 2.2))
    return -1.21 + 0.11 * t


def hull_inner_point(y_local: float, angle: float, inset: float = 0.048) -> tuple[float, float, float]:
    """Interior point strictly inset inside the C-47A superellipse hull cross-section."""
    y_bl = ASTRO_Y + y_local
    w = _c47_half_width(y_bl) - inset
    z_top = _c47_top_z(y_bl) - inset
    z_bot = _c47_bot_z(y_bl) + inset
    mid = z_bot + 0.46 * (z_top - z_bot)
    c, sn = math.cos(angle), math.sin(angle)
    n = 2.35 if sn >= 0.0 else 2.25
    pw = 2.0 / n
    r_z = (z_top - mid) if sn >= 0.0 else (mid - z_bot)
    x = w * math.copysign(abs(c) ** pw, c)
    z_bl = mid + r_z * math.copysign(abs(sn) ** pw, sn)
    return (x, y_local, z_bl - ASTRO_TOP_Z)


def hull_inner_x(y_local: float, z_local: float, side: float, inset: float = 0.052) -> float:
    """Strict interior X coordinate at (y_local, z_local) for port (-1) or starboard (+1)."""
    y_bl = ASTRO_Y + y_local
    z_bl = ASTRO_TOP_Z + z_local
    w = _c47_half_width(y_bl) - inset
    z_top = _c47_top_z(y_bl) - inset
    z_bot = _c47_bot_z(y_bl) + inset
    mid = z_bot + 0.46 * (z_top - z_bot)
    if z_bl >= mid:
        n, rz = 2.35, max(0.05, z_top - mid)
    else:
        n, rz = 2.25, max(0.05, mid - z_bot)
    u = min(0.985, abs(z_bl - mid) / rz)
    x = w * (max(0.0, 1.0 - u ** n) ** (1.0 / n))
    return side * x


def _get_chart_parchment_mat() -> bpy.types.Material:
    """Matte off-white aeronautical plotting chart paper material (ADR-0015)."""
    name = "chart_parchment"
    if (existing := bpy.data.materials.get(name)) is not None:
        return existing
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    if (bsdf := mat.node_tree.nodes.get("Principled BSDF")) is not None:
        bsdf.inputs["Base Color"].default_value = (0.68, 0.62, 0.47, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.90
        bsdf.inputs["Metallic"].default_value = 0.0
    return mat


def _build_astrodome_bubble(parent: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Clear double-sided blown Perspex dorsal astrodome hemisphere (inward normals!)."""
    mb = MeshBuilder(default_double_sided=True)
    # Blown acrylic bubble rising from collar (Z_l = +0.004) to apex (Z_l = +0.298),
    # giving >10 cm headroom above EyeTrack (Z_l = +0.190) and 360° unobstructed sky!
    profile = (
        (0.004, 1.000),
        (0.048, 1.045),
        (0.105, 1.035),
        (0.168, 0.960),
        (0.222, 0.800),
        (0.264, 0.560),
        (0.290, 0.280),
        (0.298, 0.070),
    )
    segs = 32
    rx0, ry0 = HATCH_RX + 0.012, HATCH_RY + 0.012
    rings = [
        [
            (rx0 * w * math.cos(math.tau * k / segs), ry0 * w * math.sin(math.tau * k / segs), z)
            for k in range(segs)
        ]
        for z, w in profile
    ]
    mb.inward_shell(rings, "perspex_clear", EYE_LOCAL, closed_ring=True, cap_hi=True)
    obj = mb.finish("AstrodomePerspex_navigator_astrodome", parent, col, eye_ref=EYE_LOCAL, split_deg=60.0)
    return obj


def _build_astrodome_collar(parent: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Cast-aluminum clamping ring, rubber gasket, 4 cam latches, azimuth bezel & octant hook."""
    mb = MeshBuilder(default_double_sided=True)
    segs = 32

    # Inner aluminum coaming sleeve bridging the roof cutout cleanly (Z_l = -0.068..+0.026)
    sleeve = [
        [(HATCH_RX * math.cos(math.tau * k / segs), HATCH_RY * math.sin(math.tau * k / segs), z) for k in range(segs)]
        for z in (-0.068, -0.018, 0.026)
    ]
    mb.inward_shell(sleeve, "aluminum_bare", (0.0, 0.0, -0.02), closed_ring=True)

    # Raised cast-aluminum clamping flange & dark vulcanized rubber sealing gasket (clearly framing lower view!)
    flange_in = [(HATCH_RX * math.cos(math.tau * k / segs), HATCH_RY * math.sin(math.tau * k / segs), 0.026) for k in range(segs)]
    flange_out = [((HATCH_RX + 0.042) * math.cos(math.tau * k / segs), (HATCH_RY + 0.042) * math.sin(math.tau * k / segs), 0.016) for k in range(segs)]
    mb.inward_shell([flange_in, flange_out], "aluminum_bare", (0.0, 0.0, 0.25), closed_ring=True)

    # Upper rubber dome-seat bezel & engraved brass azimuth scale ring clearly visible around inner rim
    bezel_pts = [((HATCH_RX + 0.012) * math.cos(math.tau * k / segs), (HATCH_RY + 0.012) * math.sin(math.tau * k / segs), 0.028) for k in range(segs)]
    mb.tube(bezel_pts, 0.012, "rubber_grip", segs=8, closed=True)
    brass_pts = [((HATCH_RX - 0.004) * math.cos(math.tau * k / segs), (HATCH_RY - 0.004) * math.sin(math.tau * k / segs), 0.004) for k in range(segs)]
    mb.tube(brass_pts, 0.008, "brass_casings", segs=8, closed=True)

    # 16 perimeter clamping studs around cast aluminum ring
    for k in range(16):
        ang = math.tau * k / 16
        sx = (HATCH_RX + 0.026) * math.cos(ang)
        sy = (HATCH_RY + 0.026) * math.sin(ang)
        mb.cyl((sx, sy, 0.016), (sx, sy, 0.036), 0.0050, 0.0050, "steel_machined", segs=8)

    # 4 radial quick-release clamping cam latches (at ±45°, ±135°, prominently framing collar rim!)
    for deg in (45.0, 135.0, 225.0, 315.0):
        ang = math.radians(deg)
        ca, sa = math.cos(ang), math.sin(ang)
        p0 = ((HATCH_RX + 0.004) * ca, (HATCH_RY + 0.004) * sa, 0.018)
        p1 = ((HATCH_RX - 0.028) * ca, (HATCH_RY - 0.028) * sa, 0.010)
        mb.box(p0, (0.026, 0.026, 0.026), "steel_machined", bevel=0.003, rot=(0.0, 0.0, ang))
        mb.cyl(p0, p1, 0.0070, 0.0070, "steel_machined", segs=8)
        mb.cyl(p1, (p1[0] - 0.016 * sa, p1[1] + 0.016 * ca, p1[2]), 0.0095, 0.0095, "rubber_grip", segs=8)

    # Forward-starboard brass octant / bubble-sextant suspension bracket & gimbal hook (clearly visible in default view!)
    o_ang = math.radians(52.0)  # +X starboard, +Y forward (angle ~38° right of nose, well clear of el >= 0°!)
    ox0 = (HATCH_RX - 0.002) * math.cos(o_ang)
    oy0 = (HATCH_RY - 0.002) * math.sin(o_ang)
    mb.box((ox0, oy0, 0.018), (0.034, 0.034, 0.044), "brass_casings", bevel=0.003, rot=(0.0, 0.0, o_ang))
    mb.cyl((ox0, oy0, 0.024), (ox0 * 0.78, oy0 * 0.78, 0.030), 0.0075, 0.0075, "brass_casings", segs=10)
    mb.ring((ox0 * 0.74, oy0 * 0.74, 0.030), (0.0, 0.0, 1.0), 0.016, 0.0040, "brass_casings", segs=16, tube_segs=6)
    # Forward-port brass lubber-line azimuth vernier index on rim (symmetrical visual cue, below horizon!)
    p_ang = math.radians(128.0)  # -X port, +Y forward
    px0 = (HATCH_RX - 0.002) * math.cos(p_ang)
    py0 = (HATCH_RY - 0.002) * math.sin(p_ang)
    mb.box((px0, py0, 0.018), (0.028, 0.028, 0.034), "brass_casings", bevel=0.003, rot=(0.0, 0.0, p_ang))
    mb.cyl((px0, py0, 0.024), (px0 * 0.82, py0 * 0.82, 0.028), 0.0055, 0.0055, "steel_machined", segs=8)

    # Reinforced curved ceiling doubler beams boxing the astrodome hatch strictly inside hull skin
    for sx in (-1.0, 1.0):
        mb.box((sx * (HATCH_RX + 0.042), 0.0, -0.082), (0.024, 0.56, 0.026), "zinc_chromate_yellow", bevel=0.003)
    for sy in (-1.0, 1.0):
        mb.box((0.0, sy * (HATCH_RY + 0.042), -0.074), (0.50, 0.024, 0.026), "zinc_chromate_yellow", bevel=0.003)

    return mb.finish("AstrodomeCollar_navigator_astrodome", parent, col)


def _add_arched_bulkhead(
    mb: MeshBuilder,
    y_local: float,
    door_half_w: float,
    door_z_lo: float,
    door_z_hi: float,
    thickness: float,
    paint_mat: str,
) -> None:
    """Build a conformant arched bulkhead strictly inside the C-47A hull with a central doorway."""
    # Sample hull arch perimeter cleanly on starboard (+X) and mirror to port (-X)
    inset = 0.062
    half_t = 0.5 * thickness
    # Left & right panels spanning X from door_half_w to hull_inner_x(y_local, z) across 8 Z strips
    z_levels = [
        FLOOR_Z_L,
        FLOOR_Z_L + 0.18,
        FLOOR_Z_L + 0.38,
        FLOOR_Z_L + 0.58,
        FLOOR_Z_L + 0.78,
        FLOOR_Z_L + 0.96,
        door_z_hi,
        -0.14,
        -0.08,
    ]
    for side in (-1.0, 1.0):
        for z0, z1 in zip(z_levels, z_levels[1:]):
            x_out0 = abs(hull_inner_x(y_local, z0, 1.0, inset=inset))
            x_out1 = abs(hull_inner_x(y_local, z1, 1.0, inset=inset))
            if max(x_out0, x_out1) <= door_half_w + 0.015:
                continue
            xi0 = door_half_w if z0 < door_z_hi else 0.0
            xi1 = door_half_w if z1 < door_z_hi else 0.0
            xo0 = max(xi0 + 0.01, x_out0)
            xo1 = max(xi1 + 0.01, x_out1)
            # Front & back faces of thick conformant strip
            for dy in (-half_t, half_t):
                pts = [
                    (side * xi0, y_local + dy, z0),
                    (side * xo0, y_local + dy, z0),
                    (side * xo1, y_local + dy, z1),
                    (side * xi1, y_local + dy, z1),
                ]
                mb.quad_face(pts, paint_mat, double_sided=True)
    # Central crown header above doorway (strictly below hull inner top!)
    z_crown = hull_inner_point(y_local, math.pi * 0.5, inset=inset)[2]
    if z_crown > door_z_hi + 0.02:
        w_lo = min(door_half_w + 0.02, abs(hull_inner_x(y_local, door_z_hi, 1.0, inset=inset)))
        w_hi = min(door_half_w * 0.65, abs(hull_inner_x(y_local, z_crown - 0.01, 1.0, inset=inset)))
        for dy in (-half_t, half_t):
            mb.quad_face(
                [
                    (-w_lo, y_local + dy, door_z_hi),
                    (w_lo, y_local + dy, door_z_hi),
                    (w_hi, y_local + dy, z_crown - 0.005),
                    (-w_hi, y_local + dy, z_crown - 0.005),
                ],
                paint_mat,
                double_sided=True,
            )
    # Threshold sill below doorway if door_z_lo > FLOOR_Z_L
    if door_z_lo > FLOOR_Z_L + 0.01:
        mb.box((0.0, y_local, 0.5 * (FLOOR_Z_L + door_z_lo)), (door_half_w * 2.0 + 0.04, thickness + 0.04, door_z_lo - FLOOR_Z_L), "aluminum_bare", bevel=0.004)


def _build_compartment_shell(parent: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Inward-facing C-47A navigator/radio cabin walls, ceiling (with hatch cutout), ribs & bulkheads."""
    eye_cabin = (0.0, 0.0, -0.45)  # center of navigator compartment below astrodome
    mb = MeshBuilder(default_double_sided=True)

    # 1. Fuselage inner skin shell (port & starboard walls + ceiling outside the astrodome hatch)
    # Build two lateral arcs (starboard: -28°..+74° and port: +106°..+208°) plus fore/aft ceiling strips
    # so the dorsal hatch opening [Y in (-0.25, +0.25), |X| < 0.23] stays 100% open!
    y_stations = (-0.86, -0.58, -0.27, 0.00, 0.27, 0.68, 1.12)

    def wall_rings(deg_start: float, deg_end: float, n_pts: int) -> list[list[tuple[float, float, float]]]:
        rings = []
        for yl in y_stations:
            ring = []
            for j in range(n_pts):
                ang = math.radians(deg_start + (deg_end - deg_start) * j / (n_pts - 1))
                p = hull_inner_point(yl, ang, inset=0.048)
                ring.append((p[0], p[1], max(FLOOR_Z_L, p[2])))
            rings.append(ring)
        return rings

    # Starboard wall & upper shoulder (angle -30° .. +73°, stopping cleanly outside hatch rim X >= 0.23)
    mb.inward_shell(wall_rings(-30.0, 73.0, 12), "ana611_interior_green", eye_cabin, closed_ring=False)
    # Port wall & upper shoulder (angle +107° .. +210°)
    mb.inward_shell(wall_rings(107.0, 210.0, 12), "ana611_interior_green", eye_cabin, closed_ring=False)

    # Fore ceiling strip (Y in [+0.27, +1.12], crown angle 72°..108°)
    fore_ceil = [
        [hull_inner_point(yl, math.radians(72.0 + 36.0 * j / 6), inset=0.048) for j in range(7)]
        for yl in (0.27, 0.68, 1.12)
    ]
    mb.inward_shell(fore_ceil, "ana611_interior_green", eye_cabin, closed_ring=False)

    # Aft ceiling strip (Y in [-0.86, -0.27], crown angle 72°..108°)
    aft_ceil = [
        [hull_inner_point(yl, math.radians(72.0 + 36.0 * j / 6), inset=0.048) for j in range(7)]
        for yl in (-0.86, -0.58, -0.27)
    ]
    mb.inward_shell(aft_ceil, "ana611_interior_green", eye_cabin, closed_ring=False)

    # 2. Structural fuselage C-channel ring formers (Zinc Chromate Yellow + ANA 611)
    for yl in (-0.78, -0.34, 0.34, 0.78):
        pts = [
            (p[0], p[1], max(FLOOR_Z_L + 0.01, p[2]))
            for p in (hull_inner_point(yl, math.radians(-26.0 + 232.0 * j / 24), inset=0.064) for j in range(25))
        ]
        mb.tube(pts, 0.016, "zinc_chromate_yellow", segs=6)

    # Split mid-astrodome former at Y_local = 0.00 (port & starboard legs terminating at hatch frame!)
    for deg_a, deg_b in ((-26.0, 72.0), (108.0, 206.0)):
        pts = [
            (p[0], p[1], max(FLOOR_Z_L + 0.01, p[2]))
            for p in (hull_inner_point(0.0, math.radians(deg_a + (deg_b - deg_a) * j / 10), inset=0.064) for j in range(11))
        ]
        mb.tube(pts, 0.016, "zinc_chromate_yellow", segs=6)

    # Longitudinal sidewall Z-stringers running fore-to-aft (6 per side)
    for side in (-1.0, 1.0):
        for ang_d in (-12.0, 8.0, 28.0, 48.0, 66.0):
            ang = math.radians(ang_d if side > 0 else 180.0 - ang_d)
            s_pts = [
                (p[0], p[1], max(FLOOR_Z_L + 0.02, p[2]))
                for p in (hull_inner_point(yl, ang, inset=0.056) for yl in (-0.84, -0.42, 0.0, 0.54, 1.10))
            ]
            mb.tube(s_pts, 0.0085, "ana611_interior_green", segs=5)

    # 3. Recessed interior cabin window frames aligned with CabinWinGlassL0/R0 (s=4.45 -> Y_l=-0.35, Z_l=-1.15..-0.86)
    for side in (-1.0, 1.0):
        wx = hull_inner_x(-0.35, -0.84, side, inset=0.078)
        mb.box((wx, -0.35, -1.00), (0.022, 0.34, 0.29), "zinc_chromate_yellow", bevel=0.003)
        mb.quad_face(
            [
                (wx - side * 0.012, -0.50, -1.13),
                (wx - side * 0.012, -0.20, -1.13),
                (wx - side * 0.012, -0.20, -0.87),
                (wx - side * 0.012, -0.50, -0.87),
            ],
            "perspex_clear",
            double_sided=True,
        )

    # 4. Non-slip riveted floorboard deck & aisle tread battens (Z_local = -1.28)
    floor_rings = []
    for yl in (-0.86, -0.40, 0.0, 0.56, 1.12):
        w_f = abs(hull_inner_x(yl, FLOOR_Z_L, 1.0, inset=0.050))
        floor_rings.append([(-w_f + 2.0 * w_f * ix / 6.0, yl, FLOOR_Z_L) for ix in range(7)])
    mb.inward_shell(floor_rings, "gunmetal_parkerized", (0.0, 0.0, 0.0), closed_ring=False)
    for bx in (-0.32, -0.16, 0.0, 0.16, 0.32):
        mb.box((bx, 0.13, FLOOR_Z_L + 0.007), (0.024, 1.88, 0.010), "aluminum_bare", bevel=0.002)

    # 5. Forward flight-deck bulkhead (Y_local = +1.12, matching c47_cockpit.py AFT_BULKHEAD_Y = 4.045!)
    # Conformant arched bulkhead strictly inside hull skin + central companionway doorway + blackout curtain
    _add_arched_bulkhead(mb, Y_FWD, door_half_w=0.205, door_z_lo=-1.11, door_z_hi=-0.21, thickness=0.020, paint_mat="ana611_interior_green")
    for side in (-1.0, 1.0):
        mb.box((side * 0.212, Y_FWD - 0.016, -0.66), (0.024, 0.026, 0.92), "zinc_chromate_yellow", bevel=0.003)
    mb.box((0.0, Y_FWD - 0.016, -0.205), (0.45, 0.026, 0.024), "zinc_chromate_yellow", bevel=0.003)
    mb.box((0.0, Y_FWD + 0.016, -0.66), (0.42, 0.012, 0.91), "rlm66_dark_grey")
    mb.cyl((-0.195, Y_FWD - 0.034, -0.220), (0.195, Y_FWD - 0.034, -0.220), 0.028, 0.028, "canvas_olive", segs=12)

    # 6. Aft compartment partition bulkhead (Y_local = -0.86) with cargo-bay blackout curtain
    _add_arched_bulkhead(mb, Y_AFT, door_half_w=0.260, door_z_lo=FLOOR_Z_L, door_z_hi=-0.20, thickness=0.020, paint_mat="ana611_interior_green")
    for side in (-1.0, 1.0):
        mb.box((side * 0.268, Y_AFT + 0.016, -0.74), (0.024, 0.026, 1.08), "zinc_chromate_yellow", bevel=0.003)
    mb.box((0.0, Y_AFT - 0.016, -0.74), (0.54, 0.014, 1.08), "canvas_olive", bevel=0.004)
    for bx in (-0.60, -0.42, 0.42, 0.60):
        z_hi_rib = min(-0.24, hull_inner_point(Y_AFT, math.acos(max(-0.98, min(0.98, bx / max(0.2, abs(hull_inner_x(Y_AFT, -0.74, 1.0, 0.07)))))), inset=0.075)[2] - 0.04)
        h_rib = max(0.30, z_hi_rib - (FLOOR_Z_L + 0.02))
        mb.box((bx, Y_AFT + 0.020, FLOOR_Z_L + 0.02 + 0.5 * h_rib), (0.020, 0.018, h_rib), "zinc_chromate_yellow", bevel=0.002)

    obj = mb.finish("CompartmentShell_navigator_astrodome", parent, col, eye_ref=eye_cabin)
    ensure_inward_normals(obj, eye_cabin)
    return obj


def _build_navigator_furnishings(parent: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Navigator's standing step, starboard chart table, A-10A sextant, instruments & port BC-348 radio."""
    mb = MeshBuilder()

    # 1. Standing Navigation Step Platform directly below astrodome (X=0, Y=-0.04, Z=-1.28..-1.04)
    step_z = FLOOR_Z_L + 0.23
    mb.box((0.0, -0.04, step_z), (0.44, 0.36, 0.026), "aluminum_bare", bevel=0.004)
    mb.box((0.0, -0.04, step_z + 0.016), (0.40, 0.32, 0.008), "rubber_grip", bevel=0.002)
    for k in range(6):
        mb.box((0.0, -0.17 + k * 0.052, step_z + 0.021), (0.37, 0.014, 0.005), "rubber_grip")
    for sx in (-0.19, 0.19):
        for sy in (-0.19, 0.11):
            mb.cyl((sx, sy, FLOOR_Z_L + 0.01), (sx, sy, step_z - 0.01), 0.012, 0.012, "steel_machined", segs=10)
        mb.cyl((sx, -0.19, FLOOR_Z_L + 0.10), (sx, 0.11, FLOOR_Z_L + 0.10), 0.009, 0.009, "zinc_chromate_yellow", segs=8)

    # 2. Starboard Navigator's Plotting Chart Table (X in [+0.32..+0.92], Y in [-0.46..+0.56], Z_top = -0.64)
    # Well clear below astrodome rim (Z=0.00), clearly visible when glancing down-starboard!
    tz = -0.64
    tx_in, tx_out = 0.33, 0.90
    tx_c = 0.5 * (tx_in + tx_out)
    tw = tx_out - tx_in
    mb.box((tx_c, 0.04, tz), (tw, 1.00, 0.032), "leather_brown", bevel=0.005)
    # Raised perimeter fiddle rails keeping pencils/dividers from sliding in turbulence
    mb.box((tx_in + 0.009, 0.04, tz + 0.022), (0.016, 1.00, 0.018), "aluminum_bare", bevel=0.002)
    mb.box((tx_c, 0.535, tz + 0.022), (tw, 0.016, 0.018), "aluminum_bare", bevel=0.002)
    mb.box((tx_c, -0.455, tz + 0.022), (tw, 0.016, 0.018), "aluminum_bare", bevel=0.002)
    # Under-table chart drawer cabinet & tubular steel legs
    mb.box((tx_c + 0.06, 0.04, tz - 0.085), (tw - 0.12, 0.72, 0.135), "ana611_interior_green", bevel=0.004)
    for dy in (-0.16, 0.24):
        mb.box((tx_in + 0.055, dy, tz - 0.085), (0.014, 0.26, 0.095), "zinc_chromate_yellow", bevel=0.002)
        mb.cyl((tx_in + 0.042, dy - 0.045, tz - 0.085), (tx_in + 0.042, dy + 0.045, tz - 0.085), 0.006, 0.006, "steel_machined", segs=8)
    for sy in (-0.40, 0.48):
        mb.cyl((tx_in + 0.03, sy, FLOOR_Z_L + 0.01), (tx_in + 0.03, sy, tz - 0.015), 0.014, 0.014, "steel_machined", segs=10)
        mb.cyl((tx_out - 0.05, sy, FLOOR_Z_L + 0.01), (tx_out - 0.05, sy, tz - 0.015), 0.014, 0.014, "steel_machined", segs=10)
        mb.cyl((tx_in + 0.03, sy, tz - 0.34), (tx_out - 0.05, sy, tz - 0.34), 0.010, 0.010, "zinc_chromate_yellow", segs=8)

    # Chart table plotting sheet + brass chart weights + E-6B circular flight computer + parallel ruler
    # (Dedicated parchment mesh added below; metallic instruments live here!)
    for wx, wy in ((0.42, 0.30), (0.78, 0.30), (0.42, -0.22), (0.78, -0.22)):
        mb.cyl((wx, wy, tz + 0.019), (wx, wy, tz + 0.033), 0.014, 0.013, "brass_casings", segs=12)
    # E-6B dead-reckoning circular slide rule disc
    mb.cyl((0.52, -0.10, tz + 0.019), (0.52, -0.10, tz + 0.025), 0.062, 0.062, "aluminum_bare", segs=22)
    mb.cyl((0.52, -0.10, tz + 0.025), (0.52, -0.10, tz + 0.029), 0.046, 0.046, "brass_casings", segs=20)
    # Parallel plotting rule & brass dividers
    mb.box((0.63, 0.14, tz + 0.022), (0.022, 0.28, 0.006), "steel_machined", rot=(0.0, 0.0, 0.24))
    mb.box((0.68, 0.13, tz + 0.022), (0.022, 0.28, 0.006), "steel_machined", rot=(0.0, 0.0, 0.24))
    mb.cyl((0.46, 0.12, tz + 0.023), (0.52, 0.22, tz + 0.023), 0.003, 0.002, "brass_casings", segs=6)
    mb.cyl((0.46, 0.12, tz + 0.023), (0.55, 0.19, tz + 0.023), 0.003, 0.002, "brass_casings", segs=6)

    # 3. Stowed A-10A Bubble Sextant / Octant & Fitted Cradle on aft-starboard table (X=0.66, Y=-0.30)
    sx, sy, sz = 0.66, -0.30, tz + 0.018
    # Open transit cradle box
    mb.box((sx, sy, sz + 0.024), (0.20, 0.22, 0.048), "leather_brown", bevel=0.005)
    # Sextant drum body, optics housing, brass micrometer vernier, rubber eyepiece & handle
    mb.cyl((sx, sy, sz + 0.062), (sx, sy, sz + 0.135), 0.056, 0.054, "gunmetal_blued", segs=20)
    mb.box((sx - 0.028, sy + 0.015, sz + 0.115), (0.082, 0.095, 0.062), "gunmetal_parkerized", bevel=0.006)
    mb.cyl((sx + 0.046, sy, sz + 0.098), (sx + 0.076, sy, sz + 0.098), 0.024, 0.024, "brass_casings", segs=16)
    mb.cyl((sx - 0.042, sy - 0.032, sz + 0.128), (sx - 0.088, sy - 0.060, sz + 0.140), 0.018, 0.022, "rubber_grip", segs=14)
    mb.cyl((sx + 0.010, sy + 0.055, sz + 0.055), (sx + 0.010, sy + 0.055, sz + 0.120), 0.014, 0.014, "rubber_grip", segs=12)

    # 4. Flexible Gooseneck Navigator's Chart Lamp clipped to forward-outboard rail (strictly inside hull!)
    mb.box((0.76, 0.40, tz + 0.035), (0.044, 0.050, 0.040), "gunmetal_parkerized", bevel=0.004)
    mb.tube(
        [(0.76, 0.40, tz + 0.055), (0.72, 0.36, tz + 0.19), (0.66, 0.30, tz + 0.27), (0.60, 0.22, tz + 0.24)],
        0.0075, "steel_machined", segs=8,
    )
    mb.cyl((0.60, 0.22, tz + 0.24), (0.57, 0.19, tz + 0.19), 0.015, 0.030, "gunmetal_blued", segs=14)
    mb.cyl((0.575, 0.195, tz + 0.198), (0.568, 0.188, tz + 0.188), 0.024, 0.024, "brass_casings", segs=12)

    # 5. Starboard Sidewall Navigator's Repeater Instrument Sub-Panel (Airspeed, Altimeter, Compass, OAT, Interphone)
    # Sized against the tightest upper-forward hull contour (Y_l=+0.42, Z_l=-0.24) so zero corners protrude!
    px = hull_inner_x(0.42, -0.24, 1.0, inset=0.110)
    mb.box((px, 0.16, -0.37), (0.054, 0.48, 0.21), "rlm66_dark_grey", bevel=0.006)
    for dy, dz in ((-0.15, -0.32), (0.0, -0.32), (0.15, -0.32), (-0.08, -0.43), (0.08, -0.43)):
        mb.cyl((px - 0.026, 0.16 + dy, dz), (px - 0.036, 0.16 + dy, dz), 0.036, 0.033, "gunmetal_parkerized", segs=18)
        mb.cyl((px - 0.034, 0.16 + dy, dz), (px - 0.037, 0.16 + dy, dz), 0.028, 0.028, "gunmetal_blued", segs=18)
        mb.box((px - 0.039, 0.16 + dy + 0.006, dz + 0.008), (0.003, 0.004, 0.022), "aluminum_bare")
    # Intercom jack box & red call indicator lamp
    mb.box((px - 0.01, -0.18, -0.41), (0.048, 0.12, 0.11), "gunmetal_parkerized", bevel=0.004)
    mb.cyl((px - 0.034, -0.18, -0.38), (px - 0.042, -0.18, -0.38), 0.010, 0.010, "warning_lamp_red", segs=10)
    mb.tube(
        [(px - 0.034, -0.19, -0.45), (px - 0.06, -0.22, -0.54), (px - 0.03, -0.16, -0.60)],
        0.005, "rubber_grip", segs=6,
    )

    # 6. Navigator's Folding Swivel Stool (tucked forward-starboard of the step)
    mb.cyl((0.46, 0.68, FLOOR_Z_L + 0.01), (0.46, 0.68, FLOOR_Z_L + 0.44), 0.022, 0.018, "steel_machined", segs=12)
    mb.cyl((0.46, 0.68, FLOOR_Z_L + 0.44), (0.46, 0.68, FLOOR_Z_L + 0.49), 0.145, 0.140, "leather_brown", segs=18)

    # 7. Port Radio Operator's Table & BC-348 / SCR-274N Receiver Rack (X in [-0.78..-0.36], Y in [+0.05..+0.74])
    rx_in, rx_out = -0.36, -0.78
    rx_c = 0.5 * (rx_in + rx_out)
    rw = abs(rx_out - rx_in)
    mb.box((rx_c, 0.40, tz), (rw, 0.68, 0.030), "leather_brown", bevel=0.004)
    for sy in (0.10, 0.70):
        mb.cyl((rx_in - 0.03, sy, FLOOR_Z_L + 0.01), (rx_in - 0.03, sy, tz - 0.015), 0.013, 0.013, "steel_machined", segs=10)
        mb.cyl((rx_out + 0.05, sy, FLOOR_Z_L + 0.01), (rx_out + 0.05, sy, tz - 0.015), 0.013, 0.013, "steel_machined", segs=10)
    # BC-348 matte black receiver chassis + glowing dial window + tuning knobs + J-38 Morse key
    mb.box((rx_c - 0.04, 0.42, tz + 0.145), (0.22, 0.42, 0.24), "rlm66_dark_grey", bevel=0.006)
    mb.box((rx_c + 0.072, 0.42, tz + 0.185), (0.012, 0.12, 0.075), "crt_phosphor_green", bevel=0.002)
    for ky in (0.30, 0.42, 0.54):
        mb.cyl((rx_c + 0.072, ky, tz + 0.095), (rx_c + 0.102, ky, tz + 0.095), 0.016, 0.014, "rubber_grip", segs=12)
    # J-38 brass Morse telegraph key on port table
    mb.box((rx_c + 0.12, 0.18, tz + 0.025), (0.075, 0.11, 0.018), "gunmetal_blued", bevel=0.003)
    mb.cyl((rx_c + 0.12, 0.14, tz + 0.042), (rx_c + 0.12, 0.21, tz + 0.046), 0.006, 0.006, "brass_casings", segs=8)
    mb.cyl((rx_c + 0.12, 0.21, tz + 0.044), (rx_c + 0.12, 0.21, tz + 0.060), 0.016, 0.016, "rubber_grip", segs=12)

    return mb.finish("NavigatorFurnishings_navigator_astrodome", parent, col)


def _build_chart_sheet(parent: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Spread Mercator plotting chart on starboard navigator's table."""
    bm = bmesh.new()
    tz = -0.64 + 0.0185
    corners = [
        (0.39, -0.25, tz),
        (0.82, -0.25, tz),
        (0.82, 0.34, tz),
        (0.39, 0.34, tz),
    ]
    bvs = [bm.verts.new(Vector(p)) for p in corners]
    f = bm.faces.new(bvs)
    f.smooth = False
    uv_layer = bm.loops.layers.uv.verify()
    for lp, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        lp[uv_layer].uv = uv
    mesh = bpy.data.meshes.new("PlottingChart_navigator_astrodome")
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mesh.materials.append(_get_chart_parchment_mat())
    obj = bpy.data.objects.new("PlottingChart_navigator_astrodome", mesh)
    col.objects.link(obj)
    obj.parent = parent
    return obj


def _verify_360_panorama(root_obj: bpy.types.Object, eye_obj: bpy.types.Object) -> list[str]:
    """Verify unobstructed 360° horizon & upper hemisphere + straight-forward bore sightline."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eye_w = eye_obj.matrix_world.translation
    q, meshes = [root_obj], []
    while q:
        cur = q.pop()
        if cur.type == "MESH":
            meshes.append(cur)
        q.extend(cur.children)

    bvhs: list[tuple[str, BVHTree]] = []
    for obj in meshes:
        mats = list(obj.data.materials)
        bm = bmesh.new()
        bm.from_object(obj, depsgraph)
        bm.transform(obj.matrix_world)
        verts = [v.co.copy() for v in bm.verts]
        polys = [
            (vs[0], vs[i], vs[i + 1])
            for f in bm.faces
            if not (f.material_index < len(mats) and mats[f.material_index] and mats[f.material_index].name == "perspex_clear")
            for vs in ([v.index for v in f.verts],)
            for i in range(1, len(vs) - 1)
        ]
        bm.free()
        if polys:
            bvhs.append((obj.name, BVHTree.FromPolygons(verts, polys)))

    errors: list[str] = []
    # Check 36 azimuths x elevations (0°, +15°, +45°, +85°) — must have ZERO opaque obstructions!
    for el_deg in (0.0, 15.0, 45.0, 85.0):
        el = math.radians(el_deg)
        for az_deg in range(0, 360, 10):
            az = math.radians(az_deg)
            rdir = Vector((math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el))).normalized()
            for name, bvh in bvhs:
                hit = bvh.ray_cast(eye_w + rdir * 0.05, rdir, 2.50)
                if hit[0] is not None:
                    errors.append(f"360° ray (az={az_deg}°, el={el_deg}°) blocked by {name} at {hit[3] + 0.05:.3f} m")
                    break
    return errors


def _verify_hull_containment(objects: list[bpy.types.Object]) -> list[str]:
    """Ensure no compartment/furnishing vertex below the astrodome rim protrudes outside C-47 skin."""
    errors: list[str] = []
    for obj in objects:
        if obj.type != "MESH" or obj.name.startswith(("AstrodomePerspex", "AstrodomeCollar")):
            continue
        mw = obj.matrix_world
        worst_out = 0.0
        worst_pt = None
        for v in obj.data.vertices:
            p = mw @ v.co
            w = _c47_half_width(p.y)
            zt = _c47_top_z(p.y)
            zb = _c47_bot_z(p.y)
            mid = zb + 0.46 * (zt - zb)
            n = 2.35 if p.z >= mid else 2.25
            rz = max(0.05, (zt - mid) if p.z >= mid else (mid - zb))
            metric = (abs(p.x) / max(0.05, w)) ** n + (abs(p.z - mid) / rz) ** n
            if metric > 0.985:
                over = metric - 0.985
                if over > worst_out:
                    worst_out = over
                    worst_pt = (p.x, p.y, p.z)
        if worst_pt is not None:
            errors.append(
                f"{obj.name}: protrudes near/outside exterior hull at Bl=({worst_pt[0]:+.3f}, {worst_pt[1]:+.3f}, {worst_pt[2]:+.3f}) (excess={worst_out:.4f})"
            )
    return errors


def main() -> int:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("C47_Stations")
    bpy.context.scene.collection.children.link(col)

    # Ensure standard palette materials are registered
    get_or_create_material("perspex_clear", double_sided=True)

    root = create_empty("Station_navigator_astrodome_Root", ROOT_BL, None, col, display_size=0.14)
    pitch_r = math.radians(EYE_PITCH_DEG)
    look_rot = _dir_to_euler_bl((0.0, math.cos(pitch_r), math.sin(pitch_r)))
    eye = create_empty("EyeTrack_navigator_astrodome", EYE_LOCAL, root, col, rotation_euler=look_rot, display_size=0.09)

    dome = _build_astrodome_bubble(root, col)
    _build_astrodome_collar(root, col)
    shell = _build_compartment_shell(root, col)
    _build_navigator_furnishings(root, col)
    _build_chart_sheet(root, col)

    bpy.context.view_layer.update()

    # Inward normal, 360° panorama & strict hull-containment verification
    dome_ratio = ensure_inward_normals(dome, EYE_LOCAL)
    shell_ratio = ensure_inward_normals(shell, (0.0, 0.0, -0.45))
    errors = _verify_360_panorama(root, eye)
    errors.extend(_verify_hull_containment(list(col.objects)))
    if dome_ratio < 0.95:
        errors.append(f"AstrodomePerspex inward normal ratio {dome_ratio:.2f} < 0.95")
    if shell_ratio < 0.85:
        errors.append(f"CompartmentShell inward normal ratio {shell_ratio:.2f} < 0.85")

    total_tris = 0
    for obj in col.objects:
        if obj.type != "MESH":
            continue
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        total_tris += sum(max(0, len(f.verts) - 2) for f in bm.faces)
        bm.free()

    export_stations_glb(OUT_GLB, list(col.objects))
    size_bytes = OUT_GLB.stat().st_size
    if size_bytes > BUDGET_BYTES:
        errors.append(f"{OUT_GLB.name} size {size_bytes / (1024 * 1024):.2f} MB > 1.8 MB budget")

    print(
        f"[c47_stations] wrote {OUT_GLB.relative_to(REPO_ROOT)} "
        f"({size_bytes / 1024.0:.1f} KB, {total_tris:,} tris, "
        f"dome_inward={dome_ratio:.2f}, shell_inward={shell_ratio:.2f})"
    )
    if errors:
        for e in errors:
            print(f"  ERROR: {e}", file=sys.stderr)
        return 1
    print("[c47_stations] 360° panorama & contract check PASS (0 obstructions)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
