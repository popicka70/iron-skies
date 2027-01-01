"""Build the showcase Arado Ar 234 B-2 Blitz 4K PBR exterior from the Joy Cohn 3-view.

Run:

    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
        --python tools/blender/build_ar234_b2.py

Outputs:

    game/assets/aircraft/ar234-b2/model/ar234-b2_lod0.glb
    game/assets/aircraft/ar234-b2/model/textures/ar234_paint_albedo.png (4096x4096)
    game/assets/aircraft/ar234-b2/model/textures/ar234_camo_normal.png   (4096x4096)
    game/assets/aircraft/ar234-b2/model/textures/ar234_camo_orm.png      (2048x2048)
    game/assets/aircraft/ar234-b2/model/textures/ar234_camo_ao.png       (2048x2048)
    art/aircraft/ar234-b2/ar234-b2.blend

The drawing is `docs/art/reference/ar234-b2/ar234-b2-3view.svg` (CC BY-SA 4.0,
recorded exception; preserved); `tools/blueprint_extract.py` digitises it into
`art/aircraft/ar234-b2/profiles.json`.

Hero cockpit compatibility contract:
- The nose fuselage loft contour and lower glazing sill meridian (`ExteriorSkin`,
  `ExteriorGlass`, `ExteriorFrame`, `CockpitInterior`) preserve their exact envelope
  fitted to `ar234-b2_cockpit.glb` (`check_cockpit_geometry.py` 0 defects) and
  `Ar234NoseSillY` / `_ar234NoseFittings` in `AircraftVisual.cs`.
- All `airframe`-material meshes pack into a single 4K UV atlas, bake 2K Cycles AO
  and 4K world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`), and synthesize
  100% original procedural 4K PBR maps via `build_ar234_b2_skin.py`.

Fast iteration: `AIRCRAFT_FAST=1` skips the atlas and the bakes.
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aircraft_blueprint import Blueprint, Planform, span_stations  # noqa: E402
from aircraft_common import (  # noqa: E402
    airfoil_loop,
    attach_occlusion,
    box,
    collection_objects,
    cylinder,
    cylinder_between,
    descendants,
    export_glb,
    image_material,
    join_meshes,
    loft,
    material,
    mesh_object,
    naca_offset,
    new_collection,
    reset_scene,
    tube_from_points,
    uv_unwrap_all,
)
from aircraft_paint import atlas_unwrap, bake_atlas_ao, textured_objects  # noqa: E402

ID = "ar234-b2"
SPAN = 14.41
LENGTH = 12.64

# Origin at the real CoG: stated 26 % MAC. The exposed wing root LE is
# s 4.25 m and the taper gives MAC 1.69 m, so the 26 % MAC station is s 5.05 m.
COG_S = 5.05
# Vertical frame: dz = +0.71 m in the cleaned drawing frame.
THRUST_Z = -0.455
BP = Blueprint(ID, nose_y=COG_S, thrust_z=THRUST_Z)
y = BP.y


def z(raw: float) -> float:
    return raw + BP.dz


# The mask was cleaned (the drawn external bomb erased), which moved the side
# view's bbox centre 0.21 m; z_old maps an old-frame drawing height to the same
# physical point in the cleaned frame.
ZSHIFT = -0.21


def z_old(raw: float) -> float:
    return z(raw + ZSHIFT)


def windows(*pairs):
    return [(y(a), y(b)) for a, b in pairs]


def anchors(points, convert=lambda value: value):
    return [(y(station), convert(value)) for station, value in points]


# ---------------------------------------------------------------------------
# Fuselage curves (nose envelope s <= 2.65 and gear zone s <= 9.0 preserved bit-identical)
# ---------------------------------------------------------------------------
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows((3.6, 7.0), (10.0, 12.63)),
    anchors([(0, .020), (.25, .330), (.5, .425), (.8, .510), (1.0, .555),
             (1.5, .635), (2.0, .670), (2.5, .700), (3.0, .725), (3.6, .730),
             (5.0, .730), (6.0, .720), (6.5, .680), (7.0, .650),
             (7.5, .615), (8.0, .585), (8.5, .545), (9.0, .485),
             (9.5, .425), (10.0, .370), (10.5, .308), (11.0, .244),
             (11.5, .175), (11.82, .124), (11.976, .096)]), radius=3)

FUSELAGE_TOP = BP.top_curve(
    windows((0.55, 1.15), (4.60, 4.90), (10.0, 12.63)),
    anchors([(0, -.925), (.25, -.600), (.5, -.355), (.8, -.150),
             (1.0, -.120), (1.15, -.125), (1.5, -.135), (2.0, -.105),
             (3.0, -.095), (4.0, -.075), (4.6, -.065), (4.9, -.060),
             (6.0, -.055), (7.0, -.035), (8.0, -.025), (9.0, -.005),
             (10.0, .005), (10.5, .004), (11.0, .002), (11.5, -.002),
             (11.976, -.008)], z_old), radius=2)

# Original bottom curve retained strictly for reference; nose glazing sill uses smooth curve.
FUSELAGE_BOTTOM_ORIG = BP.bottom_curve(
    windows((3.9, 7.3)),
    anchors([(0, -.985), (.25, -1.200), (.5, -1.395), (1.0, -1.455),
             (2.0, -1.455), (3.0, -1.440), (3.7, -1.300), (4.0, -1.060),
             (5.0, -1.000), (6.0, -1.000), (7.0, -1.000), (7.3, -1.000),
             (8.0, -1.205), (8.5, -1.135), (9.0, -1.065), (9.5, -0.985),
             (10.0, -0.905), (10.5, -0.865), (11.0, -0.785), (11.5, -0.795),
             (12.0, -0.805), (12.5, -0.485), (12.63, -0.420)], z), radius=2)

# Corrected smooth lower belly curve (using z_old so anchors align with the
# cleaned drawing frame; s <= 3.7 bit-identical for glazed nose, hero cockpit &
# nose wheel bay; s = 3.7..6.7 follows the straight horizontal Ar 234 B-2 belly
# from D.(Luft) T. 2234 B-2 Abb. 1 & Abb. 78 without the old bomb-erasure scoop;
# aft of s = 6.7 tapers cleanly in a straight line to the sternpost at s = 11.976).
FUSELAGE_BOTTOM_SMOOTH = BP.bottom_curve(
    windows((3.9, 12.63)),
    anchors([(0, -.985), (.25, -1.200), (.5, -1.395), (1.0, -1.455),
             (2.0, -1.455), (3.0, -1.440), (3.7, -1.420),
             (5.2, -1.402), (6.7, -1.368), (8.2, -1.200),
             (10.0, -0.946), (11.976, -0.618)], z_old), radius=2)

FUSELAGE_END_S = 11.976
FUSELAGE_SEGMENTS = 44

# Analytic straight-tapered Ar 234 B-2 double-taper wing (panel break at |x| = 4.18 m
# with gentle C1 slope transition, smooth C1 rounded super-elliptical wingtips over
# |x| = 6.80..7.205 m; zero raster waves or polygonal tip facets).
WING_KINK_X = 4.18
WING_TIP_START_X = 6.80
WING_HALF_SPAN = SPAN / 2.0


def _smooth_kink(x: float, xk: float, half_w: float, v0: float, m1: float, m2: float) -> float:
    """C1-smooth piecewise linear curve with slope m1 below xk, m2 above xk, value v0 at x=0."""
    if x <= xk - half_w:
        return v0 + m1 * x
    if x >= xk + half_w:
        return v0 + m1 * xk + m2 * (x - xk)
    # Quadratic integral of linear slope ramp across [xk - half_w, xk + half_w]
    d = x - (xk - half_w)
    return v0 + m1 * x + 0.5 * (m2 - m1) * (d * d) / (2.0 * half_w)


def wing_edges(x: float) -> tuple[float, float]:
    """Return (y_LE, y_TE) in Blender metres for the analytic Ar 234 B-2 wing planform."""
    ax = min(abs(x), WING_HALF_SPAN)

    def _base_s(xx: float) -> tuple[float, float]:
        s_le = _smooth_kink(xx, WING_KINK_X, 0.35, 4.132, 0.1200, 0.1760)
        s_te = _smooth_kink(xx, WING_KINK_X, 0.45, 6.762, -0.0770, -0.1590)
        return s_le, s_te

    if ax <= WING_TIP_START_X:
        s_le, s_te = _base_s(ax)
    else:
        le0, te0 = _base_s(WING_TIP_START_X)
        mid0 = 0.5 * (le0 + te0)
        hc0 = 0.5 * (te0 - le0)
        tip_len = WING_HALF_SPAN - WING_TIP_START_X
        u = min(1.0, (ax - WING_TIP_START_X) / tip_len)
        a = 0.1675 * tip_len / hc0
        p = 3.0
        hc = hc0 * (1.0 - a * u) * max(0.0, 1.0 - u ** p) ** (1.0 / p)
        mid = mid0 + 0.0085 * tip_len * u + 0.028 * (u * u)
        s_le, s_te = mid - hc, mid + hc
    return y(s_le), y(s_te)


# Shoulder-mounted wing flush with flat fuselage dorsal spine (D.(Luft) T. 2234 B-2 Abb. 1 & 78)
WING_ROOT_Z = z_old(-0.260)
WING_TIP_Z = z_old(-0.220)
WING_DIHEDRAL = math.atan2(WING_TIP_Z - WING_ROOT_Z, SPAN / 2)
WING_ROOT_THICKNESS = 0.140
WING_TIP_THICKNESS = 0.100
WING_CAMBER = 0.02

TAIL_HALF_SPAN = 2.56
TAIL_TIP_START_X = 2.30
TAIL_ROOT_Z = z_old(0.10)
TAIL_TIP_Z = z_old(0.16)
TAIL_DIHEDRAL = math.atan2(TAIL_TIP_Z - TAIL_ROOT_Z, TAIL_HALF_SPAN)
TAIL_THICKNESS = 0.10

# Continuous C1 vertical fin + full-height rudder outline (Spec 0138 & Spec 0140):
# matches D.(Luft) T. 2234 B-2 Abb. 1 & Abb. 78 to <= 2 cm from z = -0.116 (lower
# rudder heel flush with rear fuselage belly) to z = +2.426 (rounded fin crown),
# with hinge line aligned to ProfileAr234.RudderLeftOrSingle H(0, 0.9998, -0.0204).
FIN_BASE_Z = 0.440
FIN_TOP_Z = 2.426
RUDDER_BOT_Z = -0.116
RUDDER_TOP_Z = 2.367
RUDDER_HINGE_Z_REF = 1.000
RUDDER_HINGE_S_REF = 11.968
RUDDER_HINGE_DS_DZ = -0.0204


def rudder_hinge_s(level: float) -> float:
    return RUDDER_HINGE_S_REF + RUDDER_HINGE_DS_DZ * (level - RUDDER_HINGE_Z_REF)


def fin_rudder_s(level: float) -> tuple[float, float]:
    """Return (s_LE, s_TE) of the continuous Ar 234 B-2 vertical fin + full-height rudder."""
    z_cr = 2.080
    if level >= FIN_TOP_Z:
        return 11.727, 11.727
    if level > z_cr:
        u = min(1.0, (level - z_cr) / (FIN_TOP_Z - z_cr))
        # Exact C1 tangent match at z = 2.080 (LE slope +0.506, TE slope -0.2444)
        hw = 0.463 * (1.0 - 0.2804 * u) * math.sqrt(max(0.0, 1.0 - u * u))
        mid = 11.742 + 0.0453 * u - 0.060 * (u * u)
        return mid - hw, mid + hw
    if level >= 0.750:
        s_le = 10.606 + 0.506 * (level - 0.750)
    elif level >= 0.440:
        t = (0.750 - level) / 0.310
        s_le = 10.606 - 0.157 * t - 0.229 * (t * t)
    else:
        s_le = 10.220
    if level >= 0.300:
        s_te = 12.205 + 0.2444 * (z_cr - level)
    else:
        u = min(1.0, max(0.0, (0.300 - level) / (0.300 - RUDDER_BOT_Z)))
        s_hinge_b = rudder_hinge_s(level)
        s_te = s_hinge_b + (12.640 - s_hinge_b) * max(0.0, 1.0 - u ** 2.4) ** (1.0 / 2.4)
    return s_le, s_te

NACELLE_X = 2.00
NACELLE_Z = z_old(-0.695)
NACELLE_FRONT_S = 3.17
NACELLE_REAR_S = 7.14
NACELLE_RADIUS = 0.43
COMPRESSOR_S = 3.55

# Tricycle gear. Published height 4.29 m puts ground 1.86 m below CoG.
# All three wheel bottoms MUST sit at exact GROUND_Z = -1.860 m (aircraft.json).
GROUND_Z = z_old(1.93) - 4.29
MAIN_S = 6.00
MAIN_X = 0.75
MAIN_WHEEL_RADIUS = 0.32
MAIN_WHEEL_WIDTH = 0.20
NOSE_S = 1.90
NOSE_WHEEL_RADIUS = 0.24
NOSE_WHEEL_WIDTH = 0.16


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    """Stamp integer part tag (0..9) into a per-corner color attribute for 4K baking."""
    if obj.type != "MESH" or not obj.data.polygons:
        return
    attr = obj.data.color_attributes.get("part_tag")
    if attr is None:
        attr = obj.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
    val = tag_id / 10.0
    n = len(attr.data)
    attr.data.foreach_set("color", [val, 1.0, 0.0, 1.0] * n)


def clean_tube(name, points, radius, collection, mat, resolution=1):
    """Smooth polyline tube via curve bevel (cleanly rounded elbows)."""
    return tube_from_points(name, points, radius, collection, mat, resolution=resolution)


def _parent(child, parent):
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


def ensure_closed_outward(obj: bpy.types.Object, weld_dist: float = 1e-4) -> None:
    """Weld seam loop, recalc normals, and enforce positive signed volume on a closed shell."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=weld_dist)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if bm.calc_volume(signed=True) < 0.0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def orient_inward_well(obj: bpy.types.Object, inside_pt: Sequence[float]) -> None:
    """Ensure every face of an open recessed wheel-well liner faces INWARD toward *inside_pt*."""
    ref = Vector(inside_pt)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.normal_update()
    for f in bm.faces:
        if f.normal.dot(ref - f.calc_center_median()) < 0.0:
            f.normal_flip()
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def section_orig(s: float, angle: float, offset: float = 0.0):
    """Exact smooth fuselage nose/glazing section — spike-free belly and upper dome."""
    half = FUSELAGE_HALF_WIDTH(y(s))
    top = FUSELAGE_TOP(y(s))
    bottom = FUSELAGE_BOTTOM_SMOOTH(y(s))
    mid = bottom + 0.47 * (top - bottom)
    n = 2.45 if math.sin(angle) >= 0.0 else 2.25
    p = 2.0 / n
    c, t = math.cos(angle), math.sin(angle)
    radius = (top - mid) if t >= 0.0 else (mid - bottom)
    return ((half + offset) * math.copysign(abs(c) ** p, c), y(s),
            mid + (radius + offset) * math.copysign(abs(t) ** p, t))


def section(s: float, angle: float, offset: float = 0.0):
    """Fuselage loft section: identical to section_orig() for spike-free belly and glazing."""
    return section_orig(s, angle, offset)


def ring(s: float, offset: float = 0.0, count: int = FUSELAGE_SEGMENTS):
    return [section(s, math.tau * i / count, offset) for i in range(count)]


# ---------------------------------------------------------------------------
# Fuselage & Glazed Nose (Cockpit Contract Preserved)
# ---------------------------------------------------------------------------
def patch(name, point, exterior, mats, pane="glass"):
    n = 5
    verts = [point(i / n, j / n) for i in range(n + 1) for j in range(n + 1)]
    faces = [(a, a + 1, a + n + 2, a + n + 1)
             for i in range(n) for j in range(n) for a in [i * (n + 1) + j]]
    mesh_object(name, verts, faces, exterior, mats[pane])
    for edge in (verts[:n + 1], verts[-n - 1:], verts[::n + 1], verts[n::n + 1]):
        tube_from_points(name + "Frame", edge, .016, exterior, mats["frame"],
                         resolution=0)


def build_nose_glazing(exterior, mats):
    """Frameless 360-deg blown Perspex forward nose bowl + minimal aft cabin windows & frames."""
    def _grid_patch(name, point, nu, nv):
        verts = [point(i / nu, j / nv) for i in range(nu + 1) for j in range(nv + 1)]
        faces = [
            (a, a + 1, a + nv + 2, a + nv + 1)
            for i in range(nu) for j in range(nv) for a in [i * (nv + 1) + j]
        ]
        return mesh_object(name, verts, faces, exterior, mats["glass"])

    # 1. Forward 360-deg frameless blown Perspex nose bowl (s = 0.04..1.45, Y = 5.01..3.60)
    _grid_patch(
        "NoseDomeUpper",
        lambda u, v: section_orig(0.04 + 1.41 * u, math.radians(180.0 * v), 0.012),
        12, 16,
    )
    _grid_patch(
        "NoseBowlLower",
        lambda u, v: section_orig(0.04 + 1.41 * u, math.radians(-180.0 * v), 0.012),
        12, 16,
    )
    # Closed single-surface nose-tip cap (s = 0.01..0.04) so ray parity is strictly odd
    tip_n = 24
    tip_apex = section_orig(0.005, 0.0, 0.012)
    tip_apex = (0.0, tip_apex[1], tip_apex[2])
    tip_ring = [section_orig(0.04, math.tau * i / tip_n, 0.012) for i in range(tip_n)]
    mesh_object(
        "NoseTipCap",
        [tip_apex, *tip_ring],
        [(0, 1 + i, 1 + (i + 1) % tip_n) for i in range(tip_n)],
        exterior,
        mats["glass"],
    )

    # 2. Aft cabin side & overhead windows (s = 1.45..2.42, Y = 3.60..2.63)
    _grid_patch("CabinRoofGlass", lambda u, v: section_orig(1.45 + 0.97 * u, math.radians(62.0 + 56.0 * v), 0.012), 6, 8)
    _grid_patch("CabinSideR", lambda u, v: section_orig(1.45 + 0.97 * u, math.radians(18.0 + 44.0 * v), 0.012), 6, 8)
    _grid_patch("CabinSideL", lambda u, v: section_orig(1.45 + 0.97 * u, math.radians(118.0 + 44.0 * v), 0.012), 6, 8)

    # 3. Minimal ExteriorFrame (hidden in hero cockpit view; keeps forward nose dome frameless!)
    ring_145 = [section_orig(1.45, math.radians(-180.0 + 360.0 * k / 28), 0.014) for k in range(29)]
    tube_from_points("MainRingFrame", ring_145, 0.016, exterior, mats["frame"], resolution=0)
    ring_242 = [section_orig(2.42, math.radians(18.0 + 144.0 * k / 16), 0.014) for k in range(17)]
    tube_from_points("AftRingFrame", ring_242, 0.016, exterior, mats["frame"], resolution=0)
    for ang_deg, tag in ((0.0, "BeltR"), (180.0, "BeltL")):
        pts_belt = [section_orig(0.04 + 1.41 * k / 10, math.radians(ang_deg), 0.014) for k in range(11)]
        tube_from_points(f"Nose{tag}", pts_belt, 0.014, exterior, mats["frame"], resolution=0)
    for ang_deg, tag in ((18.0, "SillR"), (62.0, "HatchR"), (118.0, "HatchL"), (162.0, "SillL")):
        pts_aft = [section_orig(1.45 + 0.97 * k / 6, math.radians(ang_deg), 0.014) for k in range(7)]
        tube_from_points(f"Cabin{tag}", pts_aft, 0.014, exterior, mats["frame"], resolution=0)
    # Iconic port direct-vision window frame
    dv_pts = [
        section_orig(0.90, math.radians(132.0), 0.016),
        section_orig(1.12, math.radians(132.0), 0.016),
        section_orig(1.35, math.radians(132.0), 0.016),
        section_orig(1.35, math.radians(144.0), 0.016),
        section_orig(1.35, math.radians(156.0), 0.016),
        section_orig(1.12, math.radians(156.0), 0.016),
        section_orig(0.90, math.radians(156.0), 0.016),
        section_orig(0.90, math.radians(144.0), 0.016),
        section_orig(0.90, math.radians(132.0), 0.016),
    ]
    tube_from_points("DirectVisionFrame", dv_pts, 0.012, exterior, mats["frame"], resolution=0)

    # 4. Tier-B fallback cockpit for exterior chase/gallery views (hidden in hero cockpit view)
    top = FUSELAGE_TOP(y(1.45))
    bottom = FUSELAGE_BOTTOM_SMOOTH(y(1.45))
    floor_z = bottom + 0.56 * (top - bottom)
    sill_z = top - 0.14

    def quad(name, a, b, c, d):
        return mesh_object(name, [a, b, c, d], [(0, 1, 2, 3)], exterior, mats["cockpit"])

    tub = [
        quad("CockpitFloor", (0.50, y(1.45), floor_z), (-0.50, y(1.45), floor_z),
             (-0.50, y(2.45), floor_z), (0.50, y(2.45), floor_z)),
        quad("CockpitWallL", (-0.52, y(1.45), floor_z), (-0.52, y(2.45), floor_z),
             (-0.52, y(2.45), sill_z), (-0.52, y(1.45), sill_z)),
        quad("CockpitWallR", (0.52, y(1.45), sill_z), (0.52, y(2.45), sill_z),
             (0.52, y(2.45), floor_z), (0.52, y(1.45), floor_z)),
        quad("CockpitBulkhead", (-0.52, y(2.45), floor_z), (0.52, y(2.45), floor_z),
             (0.52, y(2.45), sill_z), (-0.52, y(2.45), sill_z)),
        quad("CockpitPanel", (-0.22, y(1.03), floor_z + 0.34), (0.22, y(1.03), floor_z + 0.34),
             (0.22, y(1.03), sill_z - 0.16), (-0.22, y(1.03), sill_z - 0.16)),
        quad("CockpitSeatBack", (-0.24, y(2.15), floor_z), (0.24, y(2.15), floor_z),
             (0.24, y(2.15), floor_z + 0.56), (-0.24, y(2.15), floor_z + 0.56)),
        quad("CockpitSeatPan", (-0.24, y(1.75), floor_z + 0.04), (0.24, y(1.75), floor_z + 0.04),
             (0.24, y(2.15), floor_z + 0.06), (-0.24, y(2.15), floor_z + 0.06)),
    ]
    cockpit = bpy.data.objects.new("CockpitInterior", None)
    exterior.objects.link(cockpit)
    cockpit.location = (0.0, 0.0, 0.0)
    for obj in tub:
        _parent(obj, cockpit)

    # 5. Exterior-view RLM 66 cockpit tub, Lotfe 7K bombsight, control column & seated pilot
    #    in `CanopyFrameLegacy` (automatically hidden by AircraftVisual in hero cockpit view!).
    build_exterior_pilot_cockpit(exterior, mats)


def build_exterior_pilot_cockpit(exterior, mats):
    """Build exterior-visible pressurized cockpit interior & seated Luftwaffe bomber pilot
    under `CanopyFrameLegacy`, filling the blown Perspex nose bowl cleanly while vanishing
    100% in hero cockpit view (`AircraftVisual.CockpitView.cs` hides `CanopyFrameLegacy`).
    """
    mat_tub = mats["cockpit"]
    mat_panel = mats["dark"]
    mat_metal = mats["gun_metal"]
    mat_jacket = material("ar234_pilot_jacket", (0.080, 0.092, 0.112), roughness=0.78, metallic=0.04)
    mat_helmet = material("ar234_pilot_helmet", (0.115, 0.078, 0.050), roughness=0.62, metallic=0.06)
    mat_skin = material("ar234_pilot_skin", (0.56, 0.40, 0.30), roughness=0.66, metallic=0.0)
    mat_leather = material("ar234_headrest_leather", (0.14, 0.08, 0.045), roughness=0.58, metallic=0.05)

    # Pressurized cabin spans s = 0.25..2.42 (Y = 4.80..2.63); nose well ceiling is Z = -0.715,
    # pilot eye is (0.0, 3.50, +0.22), canopy roof crown is ~+0.44 m.
    parts = [
        # RLM 66 cockpit floor deck (safely above nose wheel well ceiling Z = -0.715 m)
        box("ExtArFloorAft", (0.0, 3.30, -0.58), (0.98, 1.36, 0.045), exterior, mat_tub),
        box("ExtArFloorFwd", (0.0, 4.26, -0.54), (0.76, 0.62, 0.04), exterior, mat_tub, rotation=(math.radians(-8.0), 0.0, 0.0)),
        # Side instrument & switch consoles (port throttle quadrant, starboard circuit breakers)
        box("ExtArConsoleL", (-0.46, 3.32, -0.34), (0.16, 1.32, 0.44), exterior, mat_tub),
        box("ExtArConsoleR", (0.46, 3.32, -0.34), (0.16, 1.32, 0.44), exterior, mat_tub),
        box("ExtArConsoleFwdL", (-0.42, 4.18, -0.38), (0.14, 0.44, 0.28), exterior, mat_tub),
        box("ExtArConsoleFwdR", (0.42, 4.18, -0.38), (0.14, 0.44, 0.28), exterior, mat_tub),
        # Aft pressure bulkhead liner (at Y = 2.66, directly ahead of Fuselage bulkhead at Y = 2.63)
        box("ExtArRearBulkhead", (0.0, 2.66, -0.14), (1.06, 0.05, 0.90), exterior, mat_tub),
        # Lower forward instrument pedestal + twin Jumo 004B throttle levers
        box("ExtArPedestal", (0.0, 4.16, -0.26), (0.34, 0.22, 0.36), exterior, mat_panel),
        box("ExtArSidePanelL", (-0.34, 4.02, -0.14), (0.20, 0.16, 0.22), exterior, mat_panel),
        box("ExtArSidePanelR", (0.34, 4.02, -0.14), (0.20, 0.16, 0.22), exterior, mat_panel),
        box("ExtArThrottleBox", (-0.42, 3.74, -0.06), (0.09, 0.18, 0.12), exterior, mat_panel),
        cylinder_between("ExtArThrottleL", (-0.42, 3.74, -0.02), (-0.40, 3.80, 0.08), 0.009, exterior, mat_metal, vertices=8),
        cylinder_between("ExtArThrottleR", (-0.39, 3.74, -0.02), (-0.37, 3.80, 0.08), 0.009, exterior, mat_metal, vertices=8),
        # Iconic Lotfe 7K Tachometric Bombsight pedestal & optics head in glazed nose bowl!
        cylinder_between("ExtArLotfeColumn", (0.0, 4.38, -0.52), (0.0, 4.34, -0.06), 0.042, exterior, mat_metal, vertices=12),
        box("ExtArLotfeHead", (0.0, 4.30, -0.02), (0.16, 0.18, 0.14), exterior, mat_panel),
        cylinder("ExtArLotfeOptic", (0.0, 4.40, -0.03), 0.038, 0.08, exterior, mat_metal, axis=(0.0, 1.0, 0.0), vertices=12),
        # Rudder pedals & twin-horn Ar 234 control column/yoke
        box("ExtArPedalL", (-0.18, 4.22, -0.44), (0.09, 0.04, 0.14), exterior, mat_metal),
        box("ExtArPedalR", (0.18, 4.22, -0.44), (0.09, 0.04, 0.14), exterior, mat_metal),
        cylinder_between("ExtArStickShaft", (0.0, 3.86, -0.56), (0.0, 3.82, -0.08), 0.018, exterior, mat_metal, vertices=10),
        cylinder_between("ExtArYokeBar", (-0.13, 3.82, -0.08), (0.13, 3.82, -0.08), 0.014, exterior, mat_panel, vertices=10),
        cylinder_between("ExtArYokeGripL", (-0.13, 3.82, -0.10), (-0.14, 3.82, -0.01), 0.013, exterior, mat_panel, vertices=8),
        cylinder_between("ExtArYokeGripR", (0.13, 3.82, -0.10), (0.14, 3.82, -0.01), 0.013, exterior, mat_panel, vertices=8),
        # Ar 234 pilot ejection seat pan, armoured backrest & padded headrest
        box("ExtArSeatPan", (0.0, 3.46, -0.42), (0.46, 0.42, 0.06), exterior, mat_tub),
        box("ExtArSeatBack", (0.0, 3.22, -0.12), (0.44, 0.05, 0.56), exterior, mat_tub, rotation=(math.radians(12.0), 0.0, 0.0)),
        box("ExtArHeadrest", (0.0, 3.18, 0.18), (0.20, 0.07, 0.15), exterior, mat_leather),
        # Seated Luftwaffe bomber pilot (torso, thighs, shoulders, arms, helmet, goggles, oxygen mask)
        box("ExtArPilotThighL", (-0.11, 3.74, -0.36), (0.15, 0.36, 0.12), exterior, mat_jacket),
        box("ExtArPilotThighR", (0.11, 3.74, -0.36), (0.15, 0.36, 0.12), exterior, mat_jacket),
        box("ExtArPilotTorso", (0.0, 3.38, -0.10), (0.36, 0.22, 0.42), exterior, mat_jacket, rotation=(math.radians(10.0), 0.0, 0.0)),
        cylinder("ExtArPilotShoulders", (0.0, 3.40, 0.08), 0.088, 0.40, exterior, mat_jacket, axis=(1.0, 0.0, 0.0), vertices=12),
        cylinder_between("ExtArPilotArmL", (-0.19, 3.40, 0.05), (-0.36, 3.76, 0.02), 0.048, exterior, mat_jacket, vertices=10),
        cylinder_between("ExtArPilotArmR", (0.19, 3.40, 0.05), (0.13, 3.80, -0.04), 0.048, exterior, mat_jacket, vertices=10),
        cylinder("ExtArPilotNeck", (0.0, 3.44, 0.14), 0.048, 0.08, exterior, mat_skin, axis=(0.0, 0.0, 1.0), vertices=12),
        cylinder("ExtArPilotHead", (0.0, 3.46, 0.225), 0.090, 0.155, exterior, mat_helmet, axis=(0.0, 0.0, 1.0), vertices=16),
        box("ExtArPilotHelmetCrown", (0.0, 3.46, 0.295), (0.145, 0.155, 0.045), exterior, mat_helmet),
        box("ExtArPilotGoggles", (0.0, 3.540, 0.245), (0.135, 0.032, 0.044), exterior, mat_panel),
        box("ExtArPilotMask", (0.0, 3.545, 0.185), (0.075, 0.055, 0.068), exterior, mat_panel),
    ]
    join_meshes("CanopyFrameLegacy", parts, exterior)


def build_fuselage(exterior, mats):
    # 1. Aft fuselage (s = 2.42..11.945): capped at s = 2.42 (Y = 2.63 m, 5 cm aft of hero cockpit
    #    intrusion_box min_y = 2.68 m) and ending cleanly at the rudder hinge sternpost (s = 11.945),
    #    where the full-height streamlined rudder continues to s = 12.640 (eliminates blunt tail end).
    aft_stations = sorted({s for s in ({0.02 + i * (FUSELAGE_END_S - 0.02) / 114 for i in range(115)}
                                       | {2.42, 2.55, 9.50, 10.15, 10.2, 11.70, 11.86, 11.94, FUSELAGE_END_S})
                           if 2.42 <= s <= FUSELAGE_END_S})
    aft_rings = []
    for s in aft_stations:
        # Subtle 5 mm inward sternpost chamfer at the final station so it tucks cleanly ahead of
        # the lower rudder's rounded D-nose without protruding at rear 3/4 angles.
        off = -0.005 * max(0.0, (s - 11.94) / (FUSELAGE_END_S - 11.94)) if s > 11.94 else 0.0
        aft_rings.append(ring(s, offset=off))
    fuse_aft = loft("FuselageAft", aft_rings, exterior, mats["skin"],
                    cap_start=True, cap_end=True, split_angle_deg=32.0)

    # 2. Forward lower cabin canoe (s = 1.45..2.42): genuinely OPEN across angle 18..162 deg where
    #    CabinSideR/L & CabinRoofGlass sit so aft cabin windows look cleanly into the cockpit!
    #    Built as a closed thick-walled U-shell (outer skin + inner cabin wall + sill flanges)
    #    so it is 100% solid watertight with outward normals everywhere!
    fwd_stations = [1.45 + (2.42 - 1.45) * i / 10.0 for i in range(11)]
    n_arc = 28
    u_rings = []
    for s in fwd_stations:
        # Outer arc from 162 deg around bottom (270 deg) to 378 deg (18 deg)
        outer = [section(s, math.radians(162.0 + 216.0 * k / (n_arc - 1)), 0.0) for k in range(n_arc)]
        # Inner wall return from 378 deg back around bottom to 162 deg (thickness 22 mm)
        inner = [section(s, math.radians(378.0 - 216.0 * k / (n_arc - 1)), -0.022) for k in range(n_arc)]
        u_rings.append(outer + inner)
    fuse_fwd = loft("FuselageCabinLower", u_rings, exterior, mats["skin"],
                    cap_start=True, cap_end=True, split_angle_deg=36.0)
    ensure_closed_outward(fuse_fwd, weld_dist=1e-4)

    fuse = join_meshes("Fuselage", [fuse_aft, fuse_fwd], exterior)
    set_part_tag(fuse, 0)
    build_nose_glazing(exterior, mats)
    return fuse


# ---------------------------------------------------------------------------
# Wing & Cleanly Separated Control Surfaces (Zero Z-Fighting)
# ---------------------------------------------------------------------------
def wing_z(x: float) -> float:
    return WING_ROOT_Z + math.tan(WING_DIHEDRAL) * abs(x)


def wing_thickness(t: float) -> float:
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, t)


def wing_point(x: float, chord_fraction: float, upper: bool):
    le, te = wing_edges(x)
    chord = max(le - te, 0.004)
    yc, yt, _ = naca_offset(WING_CAMBER, 0.4,
                            wing_thickness(abs(x) / (SPAN / 2)), chord_fraction)
    off = yc + yt if upper else yc - yt
    return (x, le - chord_fraction * chord, wing_z(x) + off * chord)


def _wing_section_clipped(x: float, c_max: float, count: int = 24):
    """Closed airfoil loop truncated cleanly at chord fraction `c_max` (for flap/aileron bay)."""
    le, te = wing_edges(x)
    chord = max(le - te, 0.004)
    ax = abs(x)
    t = ax / (SPAN / 2)
    thick = wing_thickness(t)
    # Smoothly round the 3D airfoil thickness across the wingtip fairing so the tip
    # closes as a smooth aerodynamic fairing rather than a flat polygonal end plate.
    if ax > WING_TIP_START_X:
        u = min(1.0, (ax - WING_TIP_START_X) / (WING_HALF_SPAN - WING_TIP_START_X))
        tip_taper = max(0.18, math.sqrt(max(0.0, 1.0 - (u ** 3.0) * 0.92)))
        thick *= tip_taper
    pts = []
    # Upper surface: LE (0) -> c_max
    for i in range(count):
        frac = 0.5 * (1.0 - math.cos(math.pi * i / (count - 1))) * c_max
        yc, yt, _ = naca_offset(WING_CAMBER, 0.4, thick, frac)
        pts.append((x, le - frac * chord, wing_z(x) + (yc + yt) * chord))
    # Lower surface: c_max -> near LE
    for i in range(count - 2, 0, -1):
        frac = 0.5 * (1.0 - math.cos(math.pi * i / (count - 1))) * c_max
        yc, yt, _ = naca_offset(WING_CAMBER, 0.4, thick, frac)
        pts.append((x, le - frac * chord, wing_z(x) + (yc - yt) * chord))
    return pts


def _control_surface_ring(x: float, fc: float, hinge: tuple[float, float, float],
                          chord_eval, z_eval, camber: float, thick: float,
                          n_chord: int = 7):
    """Full rounded-nose airfoil cross-section for a cleanly separated control surface."""
    le, te = chord_eval(x)
    chord = max(le - te, 0.004)
    yc0, yt0, _ = naca_offset(camber, 0.4, thick, fc)
    r_nose = max(0.004, yt0 * chord * 0.92)
    y_nose_c = le - (fc + 0.012) * chord
    z_nose_c = z_eval(x) + yc0 * chord
    pts = []
    # Rounded leading-edge nose arc (5 points from lower-front to upper-front)
    for k in range(5):
        ang = math.radians(-80.0 + 160.0 * k / 4.0)
        py = y_nose_c + r_nose * math.cos(ang)
        pz = z_nose_c + r_nose * math.sin(ang)
        pts.append((x - hinge[0], py - hinge[1], pz - hinge[2]))
    # Upper surface back to exact TE (1.000 matches fixed wing trailing edge cleanly)
    for k in range(1, n_chord):
        cf = fc + 0.015 + (1.000 - fc - 0.015) * k / (n_chord - 1)
        yc, yt, _ = naca_offset(camber, 0.4, thick, cf)
        pts.append((x - hinge[0], le - cf * chord - hinge[1],
                    z_eval(x) + (yc + yt) * chord - hinge[2]))
    # Lower surface forward back to nose
    for k in range(n_chord - 2, 0, -1):
        cf = fc + 0.015 + (1.000 - fc - 0.015) * k / (n_chord - 1)
        yc, yt, _ = naca_offset(camber, 0.4, thick, cf)
        pts.append((x - hinge[0], le - cf * chord - hinge[1],
                    z_eval(x) + (yc - yt) * chord - hinge[2]))
    return pts


def build_wing(exterior, mats):
    """Build main wing with recessed flap & aileron coves (zero Z-fighting!),
    dense C1 rounded wingtips (zero polygonal facets), separated FlapL/R, AileronL/R,
    and under-wing flap track fairings."""
    # Split fixed wing into spanwise segments aligned with the authentic |x| = 4.18 m
    # panel break (flap 1.02..4.15, mid rib 4.17..4.35, aileron 4.37..6.79, smooth tip 6.80..7.205).
    segments = [
        ("WingCenter", -0.995, 0.995, 1.0, 12),
        ("WingFlapBayL", -4.17, -0.995, 0.735, 18),
        ("WingFlapBayR", 0.995, 4.17, 0.735, 18),
        ("WingMidL", -4.23, -4.17, 1.0, 3),
        ("WingMidR", 4.17, 4.23, 1.0, 3),
        ("WingAilBayL", -6.80, -4.23, 0.705, 16),
        ("WingAilBayR", 4.23, 6.80, 0.705, 16),
        ("WingTipL", -WING_HALF_SPAN, -6.80, 1.0, 20),
        ("WingTipR", 6.80, WING_HALF_SPAN, 1.0, 20),
    ]
    wing_parts = []
    for name, xa, xb, c_max, n_st in segments:
        if abs(xa) >= WING_HALF_SPAN - 0.01:
            # Cosine-clustered toward port tip (-WING_HALF_SPAN) with micro-collapsed closed dome
            us = [1.0 - math.sin(0.5 * math.pi * i / (n_st - 1)) for i in range(n_st)]
            xs = [xb + (xa - xb) * min(0.9995, u) for u in us]
        elif abs(xb) >= WING_HALF_SPAN - 0.01:
            # Cosine-clustered toward starboard tip (+WING_HALF_SPAN)
            us = [math.sin(0.5 * math.pi * i / (n_st - 1)) for i in range(n_st)]
            xs = [xa + (xb - xa) * min(0.9995, u) for u in us]
        else:
            xs = [xa + (xb - xa) * i / (n_st - 1) for i in range(n_st)]
        rings = [_wing_section_clipped(x, c_max, count=20) for x in xs]
        seg = loft(name, rings, exterior, mats["skin"], cap_start=True, cap_end=True,
                   split_angle_deg=34.0)
        set_part_tag(seg, 1)
        wing_parts.append(seg)
    wing_obj = join_meshes("Wing", wing_parts, exterior)
    set_part_tag(wing_obj, 1)

    # Separated AileronL/R and FlapL/R with rounded leading edges (both 100% on straight panels!)
    for sign, side in ((-1, "L"), (1, "R")):
        for label, xa, xb, fc in (("Aileron", 4.24, 6.79, 0.72),
                                  ("Flap", 1.005, 4.16, 0.75)):
            x0, x1 = sign * xa, sign * xb
            le0, te0 = wing_edges(x0)
            hinge = (x0, le0 - fc * max(le0 - te0, 0.004), wing_z(x0))
            rings = []
            for i in range(11):
                x = x0 + (x1 - x0) * i / 10
                t = abs(x) / (SPAN / 2)
                rings.append(_control_surface_ring(
                    x, fc, hinge, wing_edges, wing_z, WING_CAMBER, wing_thickness(t), n_chord=6
                ))
            obj = loft(label + side, rings, exterior, mats["skin"],
                       cap_start=True, cap_end=True, split_angle_deg=34.0)
            set_part_tag(obj, 5)
            obj.location = hinge

        # Under-wing streamlined Ar 234 Fowler flap track fairings (3 per wing, all under flap)
        for fx in (1.35, 2.65, 3.95):
            wx = sign * fx
            p_fwd = wing_point(wx, 0.64, False)
            p_aft = wing_point(wx, 0.90, False)
            f_rings = []
            for u, rx, rz in ((0.0, 0.012, 0.012), (0.25, 0.032, 0.038),
                              (0.65, 0.028, 0.034), (1.0, 0.008, 0.008)):
                fy = p_fwd[1] + (p_aft[1] - p_fwd[1]) * u
                fz = p_fwd[2] + (p_aft[2] - p_fwd[2]) * u - 0.024
                f_rings.append([
                    (wx + rx * math.cos(math.tau * k / 10), fy, fz + rz * math.sin(math.tau * k / 10))
                    for k in range(10)
                ])
            ff = loft(f"FlapFairing{side}_{fx:.2f}", f_rings, exterior, mats["skin"],
                      cap_start=True, cap_end=True, split_angle_deg=40.0)
            set_part_tag(ff, 1)

    return wing_obj


# ---------------------------------------------------------------------------
# Tailplane, Fin & Cleanly Separated Elevators / Full-Height Rudder
# ---------------------------------------------------------------------------
def tail_z(x: float) -> float:
    return TAIL_ROOT_Z + math.tan(TAIL_DIHEDRAL) * abs(x)


def tail_edges(x: float) -> tuple[float, float]:
    """Analytic straight-tapered tailplane with smooth C1 elliptical rounded tips."""
    ax = min(abs(x), TAIL_HALF_SPAN)
    if ax <= TAIL_TIP_START_X:
        s_le = 10.70 + 0.200 * ax
        s_te = 11.89 - 0.060 * ax
    else:
        le0 = 10.70 + 0.200 * TAIL_TIP_START_X
        te0 = 11.89 - 0.060 * TAIL_TIP_START_X
        mid0 = 0.5 * (le0 + te0)
        hc0 = 0.5 * (te0 - le0)
        tip_len = TAIL_HALF_SPAN - TAIL_TIP_START_X
        u = min(1.0, (ax - TAIL_TIP_START_X) / tip_len)
        a = 0.130 * tip_len / hc0
        hc = hc0 * (1.0 - a * u) * math.sqrt(max(0.0, 1.0 - u * u))
        mid = mid0 + 0.070 * tip_len * u + 0.015 * (u * u)
        s_le, s_te = mid - hc, mid + hc
    return y(s_le), y(s_te)


def _tail_section_clipped(x: float, c_max: float, count: int = 16):
    le, te = tail_edges(x)
    chord = max(le - te, 0.004)
    ax = abs(x)
    thick = TAIL_THICKNESS
    if ax > TAIL_TIP_START_X:
        u = min(1.0, (ax - TAIL_TIP_START_X) / (TAIL_HALF_SPAN - TAIL_TIP_START_X))
        thick *= max(0.20, math.sqrt(max(0.0, 1.0 - (u ** 2.4) * 0.90)))
    pts = []
    for i in range(count):
        frac = 0.5 * (1.0 - math.cos(math.pi * i / (count - 1))) * c_max
        _, yt, _ = naca_offset(0.0, 0.4, thick, frac)
        pts.append((x, le - frac * chord, tail_z(x) + yt * chord))
    for i in range(count - 2, 0, -1):
        frac = 0.5 * (1.0 - math.cos(math.pi * i / (count - 1))) * c_max
        _, yt, _ = naca_offset(0.0, 0.4, thick, frac)
        pts.append((x, le - frac * chord, tail_z(x) - yt * chord))
    return pts


def build_tail(exterior, mats):
    tail_segs = [
        ("TailCenter", -0.14, 0.14, 1.0, 4),
        ("TailStabL", -TAIL_TIP_START_X, -0.14, 0.702, 12),
        ("TailStabR", 0.14, TAIL_TIP_START_X, 0.702, 12),
        ("TailTipL", -TAIL_HALF_SPAN, -TAIL_TIP_START_X, 1.0, 16),
        ("TailTipR", TAIL_TIP_START_X, TAIL_HALF_SPAN, 1.0, 16),
    ]
    t_parts = []
    for name, xa, xb, c_max, n_st in tail_segs:
        if abs(xa) >= TAIL_HALF_SPAN - 0.01:
            us = [1.0 - math.sin(0.5 * math.pi * i / (n_st - 1)) for i in range(n_st)]
            xs = [xb + (xa - xb) * min(0.999, u) for u in us]
        elif abs(xb) >= TAIL_HALF_SPAN - 0.01:
            us = [math.sin(0.5 * math.pi * i / (n_st - 1)) for i in range(n_st)]
            xs = [xa + (xb - xa) * min(0.999, u) for u in us]
        else:
            xs = [xa + (xb - xa) * i / (n_st - 1) for i in range(n_st)]
        rings = [_tail_section_clipped(x, c_max, count=14) for x in xs]
        seg = loft(name, rings, exterior, mats["skin"], cap_start=True, cap_end=True,
                   split_angle_deg=34.0)
        set_part_tag(seg, 2)
        t_parts.append(seg)
    tail_obj = join_meshes("Tailplane", t_parts, exterior)
    set_part_tag(tail_obj, 2)

    for sign, side in ((-1, "L"), (1, "R")):
        x0, x1 = sign * 0.148, sign * (TAIL_TIP_START_X - 0.008)
        le0, te0 = tail_edges(x0)
        chord0 = max(le0 - te0, 0.004)
        hinge = (x0, le0 - 0.72 * chord0, tail_z(x0))
        rings = []
        for i in range(10):
            x = x0 + (x1 - x0) * i / 9
            rings.append(_control_surface_ring(
                x, 0.72, hinge, tail_edges, tail_z, 0.0, TAIL_THICKNESS, n_chord=5
            ))
        obj = loft("Elevator" + side, rings, exterior, mats["skin"],
                   cap_start=True, cap_end=True, split_angle_deg=34.0)
        set_part_tag(obj, 5)
        obj.location = hinge

    build_fin(exterior, mats)


def _fin_thickness_ratio(level: float) -> float:
    f = max(0.0, min(1.0, (level - FIN_BASE_Z) / max(FIN_TOP_Z - FIN_BASE_Z, 1e-6)))
    t = 0.122 - 0.048 * f
    if level > 2.080:
        u = min(1.0, (level - 2.080) / (FIN_TOP_Z - 2.080))
        t *= max(0.25, math.sqrt(max(0.0, 1.0 - (u ** 2.4) * 0.88)))
    return t


def _fin_half_width_at(level: float, s_pos: float) -> float:
    """Smooth symmetrical NACA half-width of the vertical tail at (level, s_pos)."""
    s_le, s_te = fin_rudder_s(level)
    chord = max(s_te - s_le, 0.020)
    xc = max(0.0, min(1.0, (s_pos - s_le) / chord))
    return naca_offset(0.0, 0.4, _fin_thickness_ratio(level), xc)[1] * chord


def build_fin(exterior, mats):
    """Build one continuous vertical Fin (from fuselage top to rounded crown) and one
    continuous watertight full-height Rudder (from z = -0.068 lower heel flush with the
    rear fuselage belly up to z = +2.356 on the continuous fin crown):
    - Eliminates the P0 square notch between rudder and tail cone.
    - Eliminates the P1 blunt tail end (rudder tapers cleanly to a knife-edge TE).
    - Keeps check_fin_tip.py <= 1 mm across LOD0-2 with a crisp 5.5 mm vertical hinge seam.
    """
    gap_m = 0.0045

    # --- 1. Continuous vertical Fin (single loft from z = 0.440 up to z = 2.430) ---
    fin_levels = sorted(set(
        [FIN_BASE_Z + (0.750 - FIN_BASE_Z) * i / 4.0 for i in range(4)]
        + [0.750 + (2.080 - 0.750) * i / 12.0 for i in range(12)]
        + [2.080 + (FIN_TOP_Z - 2.080) * math.sin(0.5 * math.pi * i / 14.0) for i in range(15)]
        + [RUDDER_TOP_Z, RUDDER_TOP_Z + 0.003, FIN_TOP_Z - 0.001]
    ))
    fin_levels = [lv for lv in fin_levels if lv <= FIN_TOP_Z - 0.001]

    def _fin_ring(level: float):
        s_le, s_te = fin_rudder_s(level)
        s_h = rudder_hinge_s(level) - gap_m
        s_aft = min(s_te, s_h)
        chord_full = max(s_te - s_le, 0.030)
        c_max = max(0.08, min(1.0, (s_aft - s_le) / chord_full))
        thick = _fin_thickness_ratio(level)
        xs = [0.5 * (1.0 - math.cos(math.pi * k / 12.0)) * c_max for k in range(13)]
        stbd = [(max(0.002, naca_offset(0.0, 0.4, thick, xc)[1] * chord_full),
                 y(s_le + xc * chord_full), level) for xc in xs]
        port = [(-p[0], p[1], p[2]) for p in reversed(stbd[1:])]
        return stbd + port

    fin_obj = loft("Fin", [_fin_ring(lv) for lv in fin_levels],
                   exterior, mats["skin"], cap_start=True, cap_end=True, split_angle_deg=34.0)
    ensure_closed_outward(fin_obj)
    set_part_tag(fin_obj, 2)

    # --- 2. Full-height watertight Rudder (z = -0.068 .. +2.356) ---
    hinge_z = RUDDER_HINGE_Z_REF
    hinge_y = y(RUDDER_HINGE_S_REF)

    rudder_levels = (
        [RUDDER_BOT_Z + (0.300 - RUDDER_BOT_Z) * (1.0 - math.cos(0.5 * math.pi * i / 10.0)) for i in range(10)]
        + [0.300 + (0.600 - 0.300) * i / 4.0 for i in range(4)]
        + [0.600 + (2.080 - 0.600) * i / 10.0 for i in range(10)]
        + [2.080 + (RUDDER_TOP_Z - 2.080) * math.sin(0.5 * math.pi * i / 10.0) for i in range(11)]
    )
    rudder_levels[0] = RUDDER_BOT_Z + 0.003
    rudder_levels[-1] = RUDDER_TOP_Z

    def _rudder_hinge_hw(level: float) -> float:
        hw_fin = _fin_half_width_at(max(level, 0.52), rudder_hinge_s(max(level, 0.52)))
        if level >= 0.56:
            return max(0.006, hw_fin)
        z_t = 0.560
        z_b = RUDDER_BOT_Z
        z_m = z_b + 0.47 * (z_t - z_b)
        if level >= z_m:
            t = (level - z_m) / max(z_t - z_m, 1e-6)
            return 0.092 * (1.0 - t) + hw_fin * t
        u = min(0.995, (z_m - level) / max(z_m - z_b, 1e-6))
        return max(0.010, 0.092 * ((1.0 - u ** 2.25) ** (1.0 / 2.25)))

    rudder_rings = []
    for level in rudder_levels:
        _, s_te = fin_rudder_s(level)
        s_h = rudder_hinge_s(level)
        r_chord = max(0.008, s_te - s_h)
        hw0 = min(_rudder_hinge_hw(level), 0.42 * r_chord)
        r_nose = max(0.003, min(hw0 * 0.92, 0.36 * r_chord))
        s_nose_c = s_h + r_nose
        te_hw = max(0.0020, min(0.0040, hw0 * 0.14))
        pts = []
        for k in range(7):
            ang = math.radians(-84.0 + 168.0 * k / 6.0)
            px = r_nose * math.sin(ang)
            ps = s_nose_c - r_nose * math.cos(ang)
            pts.append((px, y(ps) - hinge_y, level - hinge_z))
        for k in range(1, 7):
            u = k / 6.0
            ps = s_nose_c + (s_te - s_nose_c) * u
            hw = hw0 * (1.0 - u) + te_hw * u + 0.12 * hw0 * math.sin(math.pi * u) * (1.0 - u)
            pts.append((hw, y(ps) - hinge_y, level - hinge_z))
        for k in range(5, 0, -1):
            u = k / 6.0
            ps = s_nose_c + (s_te - s_nose_c) * u
            hw = hw0 * (1.0 - u) + te_hw * u + 0.12 * hw0 * math.sin(math.pi * u) * (1.0 - u)
            pts.append((-hw, y(ps) - hinge_y, level - hinge_z))
        rudder_rings.append(pts)

    rudder = loft("Rudder", rudder_rings, exterior, mats["skin"], cap_start=True,
                  cap_end=True, split_angle_deg=34.0)
    ensure_closed_outward(rudder)
    set_part_tag(rudder, 5)
    rudder.location = (0.0, hinge_y, hinge_z)


# ---------------------------------------------------------------------------
# Detailed Twin Junkers Jumo 004B-1 Axial Turbojet Nacelles
# ---------------------------------------------------------------------------
def nacelle_ring(x, s, r, zc, count=36, flatten=0.96):
    return [(x + r * math.cos(math.tau * i / count), y(s),
             zc + flatten * r * math.sin(math.tau * i / count)) for i in range(count)]


def build_nacelles(exterior, mats):
    """Build detailed underslung Jumo 004B-1 turbojet nacelles:
    - Streamlined painted cowling + wing mounting pylon fairing
    - Thick rolled annular intake lip & sealed inner intake duct wall (zero see-through!)
    - Parabolic Riedel 2-stroke starter bullet with front crank recess & 4 radial support struts
    - 16 static intake guide vanes + animated 32-blade axial compressor rotor (`PropellerL/R` -> `CompressorL/R`)
    - Cowling inspection louvers & streamlined upper accessory fairings
    - Heat-blued variable exhaust nozzle collar, blackened turbine cavity, 3 radial struts & central Zwiebel thrust cone
    """
    for sign, side in ((-1, "L"), (1, "R")):
        x = sign * NACELLE_X
        zc = NACELLE_Z

        # 1. Outer painted Jumo 004B nacelle cowling (fuller aft taper matches 3-view!)
        profile = [
            (NACELLE_FRONT_S + 0.03, 0.365),
            (NACELLE_FRONT_S + 0.12, 0.415),
            (NACELLE_FRONT_S + 0.32, NACELLE_RADIUS),
            (4.20, NACELLE_RADIUS),
            (5.10, NACELLE_RADIUS),
            (5.90, NACELLE_RADIUS * 0.985),
            (6.35, NACELLE_RADIUS * 0.90),
            (6.68, NACELLE_RADIUS * 0.78),
            (6.86, NACELLE_RADIUS * 0.68),
        ]
        rings = [nacelle_ring(x, s, r, zc, count=36) for s, r in profile]
        nac = loft("Nacelle" + side, rings, exterior, mats["skin"], cap_start=False,
                   cap_end=False, split_angle_deg=38.0)
        set_part_tag(nac, 3)

        # 2. Streamlined wing-to-nacelle mounting pylon & upper fillet fairing
        # Wing LE at X=2.0 is Y=+0.688 (s=4.36), TE is Y=-1.563 (s=6.61); keep pylon
        # cleanly tucked under the wing chord without protruding forward of the LE!
        wz_n = wing_z(x)
        pylon_rings = []
        for s_p, hw, z_bot, z_top in (
            (4.32, 0.10, zc + 0.34, wz_n - 0.04),
            (4.52, 0.24, zc + 0.33, wz_n + 0.01),
            (5.05, 0.30, zc + 0.33, wz_n + 0.02),
            (5.75, 0.28, zc + 0.32, wz_n + 0.01),
            (6.28, 0.20, zc + 0.28, wz_n - 0.01),
            (6.58, 0.10, zc + 0.22, wz_n - 0.04),
        ):
            # Rounded rectangular vertical fairing bridging nacelle crown into wing underside
            pts = []
            for k in range(16):
                a = math.tau * k / 16
                ca, sa = math.cos(a), math.sin(a)
                p = 2.0 / 2.6
                z_mid = 0.5 * (z_bot + z_top)
                rz = 0.5 * (z_top - z_bot)
                pts.append((x + hw * math.copysign(abs(ca) ** p, ca),
                            y(s_p),
                            z_mid + rz * math.copysign(abs(sa) ** p, sa)))
            pylon_rings.append(pts)
        pylon = loft("NacellePylon" + side, pylon_rings, exterior, mats["skin"],
                     cap_start=True, cap_end=True, split_angle_deg=38.0)
        set_part_tag(pylon, 3)

        # 3. Thick rolled annular intake lip + sealed inner intake duct wall (closed watertight ring!)
        lip_profile = [
            (NACELLE_FRONT_S + 0.04, 0.366),   # outer skirt blending cleanly into Nacelle
            (NACELLE_FRONT_S + 0.005, 0.352),  # outer shoulder
            (NACELLE_FRONT_S - 0.018, 0.322),  # leading lip apex
            (NACELLE_FRONT_S - 0.008, 0.292),  # inner rolled rim
            (NACELLE_FRONT_S + 0.05, 0.278),   # inner intake throat entry
            (NACELLE_FRONT_S + 0.22, 0.274),   # inner intake duct mid
            (COMPRESSOR_S + 0.14, 0.272),      # inner duct past compressor face
            (COMPRESSOR_S + 0.14, 0.360),      # concealed rear return inside nacelle cowling
            (NACELLE_FRONT_S + 0.04, 0.366),   # closes loop watertight -> positive signed volume!
        ]
        lip_rings = [nacelle_ring(x, s, r, zc, count=36) for s, r in lip_profile]
        lip_obj = loft("NacelleLip" + side, lip_rings, exterior, mats["gun_metal"],
                       cap_start=False, cap_end=False, split_angle_deg=44.0)
        ensure_closed_outward(lip_obj, weld_dist=1e-4)

        # Dark sealed throat backing disc right behind the compressor rotor
        cylinder(f"IntakeThroat{side}", (x, y(COMPRESSOR_S + 0.12), zc),
                 0.276, 0.06, exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=28)

        # 4. Parabolic Riedel 2-stroke starter bullet + front pull-cord recess + 4 radial struts
        bullet_profile = [
            (NACELLE_FRONT_S + 0.015, 0.036),
            (NACELLE_FRONT_S + 0.035, 0.058),
            (NACELLE_FRONT_S + 0.085, 0.098),
            (NACELLE_FRONT_S + 0.165, 0.132),
            (NACELLE_FRONT_S + 0.265, 0.152),
            (COMPRESSOR_S + 0.04, 0.158),
        ]
        b_rings = [nacelle_ring(x, s, r, zc, count=24, flatten=1.0) for s, r in bullet_profile]
        loft("IntakeBullet" + side, b_rings, exterior, mats["gun_metal"],
             cap_start=False, cap_end=True, split_angle_deg=45.0)
        # Recessed dark starter pull-handle bore on front tip of Riedel bullet
        cylinder(f"RiedelPort{side}", (x, y(NACELLE_FRONT_S + 0.020), zc),
                 0.032, 0.025, exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=16)

        # 4 streamlined radial struts supporting Riedel housing inside intake duct
        for k in range(4):
            ang = math.radians(45.0 + 90.0 * k)
            ca, sa = math.cos(ang), math.sin(ang)
            p_in = (x + 0.140 * ca, y(COMPRESSOR_S - 0.08), zc + 0.140 * sa)
            p_out = (x + 0.275 * ca, y(COMPRESSOR_S - 0.08), zc + 0.275 * sa)
            cylinder_between(f"IntakeStrut{side}_{k}", p_in, p_out, 0.014,
                             exterior, mats["gun_metal"], vertices=8)

        # 16 static intake guide vanes just forward of compressor rotor
        s_igv = COMPRESSOR_S - 0.05
        for k in range(16):
            ang = math.tau * k / 16
            ca, sa = math.cos(ang), math.sin(ang)
            tx, tz = -sa, ca
            r0, r1 = 0.150, 0.268
            v_verts = [
                (x + r0 * ca - 0.005 * tx, y(s_igv) + 0.010, zc + r0 * sa - 0.005 * tz),
                (x + r0 * ca + 0.005 * tx, y(s_igv) - 0.010, zc + r0 * sa + 0.005 * tz),
                (x + r1 * ca + 0.007 * tx, y(s_igv) - 0.010, zc + r1 * sa + 0.007 * tz),
                (x + r1 * ca - 0.007 * tx, y(s_igv) + 0.010, zc + r1 * sa - 0.007 * tz),
            ]
            mesh_object(f"IntakeIGV{side}_{k}", v_verts, [(0, 1, 2, 3)],
                        exterior, mats["metal_strut"], smooth=False)

        # 5. Animated 32-blade axial compressor rotor (`PropellerL/R` -> `CompressorL/R`)
        comp_ctr = Vector((x, y(COMPRESSOR_S), zc))
        hub = bpy.data.objects.new("Propeller" + side, None)
        exterior.objects.link(hub)
        hub.location = comp_ctr

        comp_parts = [
            cylinder(f"CompHub{side}", comp_ctr, 0.152, 0.04, exterior,
                     mats["gun_metal"], axis=(0, 1, 0), vertices=24)
        ]
        n_blades = 32
        r_in, r_out = 0.144, 0.266
        for k in range(n_blades):
            ang = math.tau * k / n_blades
            ca, sa = math.cos(ang), math.sin(ang)
            tx, tz = -sa, ca
            b_verts = [
                (comp_ctr.x + r_in * ca - 0.006 * tx, comp_ctr.y + 0.012, comp_ctr.z + r_in * sa - 0.006 * tz),
                (comp_ctr.x + r_in * ca + 0.006 * tx, comp_ctr.y - 0.012, comp_ctr.z + r_in * sa + 0.006 * tz),
                (comp_ctr.x + r_out * ca + 0.009 * tx, comp_ctr.y - 0.010, comp_ctr.z + r_out * sa + 0.009 * tz),
                (comp_ctr.x + r_out * ca - 0.009 * tx, comp_ctr.y + 0.010, comp_ctr.z + r_out * sa - 0.009 * tz),
            ]
            comp_parts.append(mesh_object(f"CompBlade{side}_{k}", b_verts, [(0, 1, 2, 3)],
                                          exterior, mats["compressor_blade"], smooth=False))
        comp_mesh = join_meshes("Compressor" + side, comp_parts, exterior)
        comp_mesh.data.transform(Matrix.Translation(-comp_ctr) @ comp_mesh.matrix_world)
        comp_mesh.matrix_world = Matrix.Translation(comp_ctr)
        _parent(comp_mesh, hub)

        # 6. Streamlined upper cowling oil-tank / starter-fuel fairing & cooling louvers
        acc_rings = []
        for s_a, rx, rz in ((3.50, 0.03, 0.010), (3.68, 0.075, 0.028),
                            (4.02, 0.080, 0.030), (4.30, 0.045, 0.018),
                            (4.52, 0.012, 0.006)):
            z_base = zc + 0.43 * 0.96 - 0.015
            acc_rings.append([
                (x + rx * math.cos(math.pi * j / 9.0), y(s_a), z_base + rz * math.sin(math.pi * j / 9.0))
                for j in range(10)
            ] + [(x - rx * 0.9, y(s_a), z_base - 0.015), (x + rx * 0.9, y(s_a), z_base - 0.015)])
        acc = loft(f"NacelleAccFairing{side}", acc_rings, exterior, mats["skin"],
                   cap_start=True, cap_end=True, split_angle_deg=40.0)
        set_part_tag(acc, 3)

        # Side cowling inspection cooling louver slots (5 per side of each nacelle)
        for s_side in (-1.0, 1.0):
            for li in range(5):
                s_lv = 4.65 + 0.16 * li
                lx = x + s_side * (NACELLE_RADIUS - 0.008)
                box(f"NacelleLouver{side}_{s_side:+.0f}_{li}",
                    (lx, y(s_lv), zc + 0.08), (0.018, 0.075, 0.024),
                    exterior, mats["dark"], rotation=(0.0, s_side * math.radians(12.0), 0.0))

        # 7. Heat-blued variable exhaust nozzle collar, blackened cavity & Zwiebel thrust cone
        noz_profile = [
            (6.82, NACELLE_RADIUS * 0.695),   # overlaps cleanly inside aft Nacelle edge
            (6.94, NACELLE_RADIUS * 0.640),
            (7.04, NACELLE_RADIUS * 0.585),   # sharp trailing nozzle rim
            (7.04, NACELLE_RADIUS * 0.545),   # inner nozzle lip wall
            (6.88, NACELLE_RADIUS * 0.555),
            (6.62, NACELLE_RADIUS * 0.570),   # inner exhaust liner
        ]
        noz_rings = [nacelle_ring(x, s, r, zc, count=32) for s, r in noz_profile]
        loft("ExhaustNozzle" + side, noz_rings, exterior, mats["hot_steel"],
             cap_start=False, cap_end=False, split_angle_deg=42.0)

        # Deep blackened turbine exhaust bore disc
        cylinder(f"ExhaustBore{side}", (x, y(6.66), zc),
                 NACELLE_RADIUS * 0.575, 0.08, exterior, mats["exhaust_bore"],
                 axis=(0, 1, 0), vertices=24)

        # 3 radial rear turbine exhaust cone struts
        for k in range(3):
            ang = math.radians(30.0 + 120.0 * k)
            ca, sa = math.cos(ang), math.sin(ang)
            cylinder_between(f"ExhaustStrut{side}_{k}",
                             (x + 0.12 * ca, y(6.78), zc + 0.12 * sa),
                             (x + 0.24 * ca, y(6.78), zc + 0.24 * sa),
                             0.014, exterior, mats["hot_steel"], vertices=8)

        # Iconic Jumo 004B pear-shaped variable central Zwiebel ("onion") thrust cone
        zwiebel_profile = [
            (6.64, 0.135),
            (6.76, 0.160),   # onion belly
            (6.90, 0.145),
            (7.04, 0.105),
            (7.16, 0.062),
            (7.28, 0.020),
            (7.33, 0.005),
        ]
        z_rings = [nacelle_ring(x, s, r, zc, count=24, flatten=1.0) for s, r in zwiebel_profile]
        loft("ExhaustCone" + side, z_rings, exterior, mats["exhaust"],
             cap_start=False, cap_end=True, split_angle_deg=45.0)


# ---------------------------------------------------------------------------
# Recessed Ventral / Side Wheel Wells (Zero Cockpit Intrusion!)
# ---------------------------------------------------------------------------
def _surface_z(bvh: BVHTree, x: float, y_pos: float, z_fb: float = -0.80) -> float:
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y_pos, -2.5)), Vector((0.0, 0.0, 1.0)), 4.0)
    return h_lo.z if h_lo is not None else z_fb


def carve_wheel_wells(fuse: bpy.types.Object, exterior, mats) -> None:
    """Carve recessed nose wheel bay (strictly below Z = -0.71 m, well under
    the hero cockpit floor Z = -0.620 m) and mid-fuselage main wheel bays,
    and build RLM 02 liners, ribs, retract jacks & hydraulic lines."""
    fuse.data.calc_loop_triangles()
    f_verts = [fuse.matrix_world @ v.co for v in fuse.data.vertices]
    f_tris = [tuple(t.vertices) for t in fuse.data.loop_triangles]
    bvh = BVHTree.FromPolygons(f_verts, f_tris, all_triangles=True)

    # Nose bay: |x| < 0.165, y in [2.68, 3.44] (s in [1.61, 2.37], belly at Z ~ -0.94 m)
    # Main bays: |x| in [0.18, 0.64], y in [-1.42, -0.48] (s in [5.53, 6.47], belly at Z ~ -0.62 m)
    def _in_nose_well(x: float, yp: float, pad: float = 0.0) -> bool:
        return abs(x) < (0.165 + pad) and (2.68 - pad) < yp < (3.44 + pad)

    def _in_main_well(x: float, yp: float, pad: float = 0.0) -> bool:
        return (0.18 - pad) < abs(x) < (0.64 + pad) and (-1.42 - pad) < yp < (-0.48 + pad)

    bm = bmesh.new()
    bm.from_mesh(fuse.data)
    bm.faces.ensure_lookup_table()
    # Subdivide ONLY bottom-facing belly faces around the bays (never touch sides/top/nose sill!)
    for _ in range(2):
        sub_edges = set()
        for f in bm.faces:
            ctr = f.calc_center_median()
            in_nose = abs(f.normal.z) > 0.55 and ctr.z < -0.74 and _in_nose_well(ctr.x, ctr.y, pad=0.08)
            in_main = f.normal.z < -0.55 and ctr.z < -0.74 and _in_main_well(ctr.x, ctr.y, pad=0.08)
            if in_nose or in_main:
                for e in f.edges:
                    sub_edges.add(e)
        if sub_edges:
            bmesh.ops.subdivide_edges(bm, edges=list(sub_edges), cuts=1, use_grid_fill=True)
            bmesh.ops.triangulate(bm, faces=bm.faces)
        bm.faces.ensure_lookup_table()
    # Delete ONLY faces whose ALL vertices lie strictly inside the well liner footprint,
    # guaranteeing 100% hermetic overlap between fuselage skin and well liner walls!
    # Include both outer (-Z) and inner (+Z) bottom faces of FuselageCabinLower inside the
    # nose wheel bay (all z < -0.76, safely below cockpit floor z = -0.58) so the inner wall
    # never stretches across the open nose bay mouth as a visible upward-facing backface.
    del_faces = [
        f for f in bm.faces
        if (
            abs(f.normal.z) > 0.55
            and all(v.co.z < -0.76 and _in_nose_well(v.co.x, v.co.y, pad=-0.005) for v in f.verts)
        )
        or (
            f.normal.z < -0.55
            and all(v.co.z < -0.74 and _in_main_well(v.co.x, v.co.y, pad=-0.005) for v in f.verts)
        )
    ]
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    bm.to_mesh(fuse.data)
    bm.free()
    fuse.data.update()

    # --- Nose Wheel Well Liner (ceiling strictly at Z = -0.715 m, 9.5 cm below cockpit FLOOR_Z!) ---
    # Uses mats["skin"] with part_tag = 7 so it consolidates into ExteriorSkin, keeping
    # ExteriorSkin 100% watertight underneath the hero cockpit (0 skin_penetration defects).
    nw_corners = [(-0.165, 2.68), (0.165, 2.68), (0.165, 3.44), (-0.165, 3.44)]
    nb_v, nt_v = [], []
    for px, py in nw_corners:
        zlo = _surface_z(bvh, px, py, z_fb=-0.94)
        nb_v.append((px, py, zlo - 0.002))
        nt_v.append((px, py, -0.715))
    nw_verts = nb_v + nt_v
    nw_faces = [(7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    nw_liner = mesh_object("NoseWheelWellLiner", nw_verts, nw_faces, exterior,
                           mats["skin"], smooth=False)
    orient_inward_well(nw_liner, (0.0, 3.06, -0.96))
    set_part_tag(nw_liner, 7)
    for ry in (2.82, 3.06, 3.30):
        box(f"NoseWellRib_{ry:.2f}", (0.0, ry, -0.730), (0.31, 0.016, 0.028),
            exterior, mats["wheel_well_rib"])
    cylinder_between("NoseRetractJack", (0.04, 2.74, -0.77), (0.04, 3.24, -0.82),
                     0.018, exterior, mats["wheel_well_rib"], vertices=10)
    clean_tube("NoseWellHydLine",
               [(-0.09, 2.72, -0.77), (-0.10, 3.05, -0.79), (-0.07, 3.35, -0.82)],
               0.005, exterior, mats["hydraulic_brass"], resolution=1)

    # --- Main Wheel Well Liners (L/R) in mid-fuselage lower belly ---
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        x_in, x_out = sign * 0.18, sign * 0.64
        y_aft, y_fwd = -1.42, -0.48
        corners = [(x_in, y_aft), (x_out, y_aft), (x_out, y_fwd), (x_in, y_fwd)]
        if sign < 0:
            corners = list(reversed(corners))
        mb_v, mt_v = [], []
        for px, py in corners:
            zlo = _surface_z(bvh, px, py, z_fb=-0.62)
            mb_v.append((px, py, zlo - 0.002))
            mt_v.append((px, py, -0.36))
        m_verts = mb_v + mt_v
        m_faces = [(7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        mw_liner = mesh_object(f"MainWheelWellLiner_{sfx}", m_verts, m_faces, exterior,
                               mats["skin"], smooth=False)
        orient_inward_well(mw_liner, (sign * 0.41, -0.95, -0.66))
        set_part_tag(mw_liner, 7)
        for ry in (-1.24, -0.95, -0.66):
            box(f"MainWellRib_{sfx}_{ry:.2f}", (sign * 0.41, ry, -0.38),
                (0.43, 0.018, 0.032), exterior, mats["wheel_well_rib"])
        cylinder_between(f"MainRetractJackBody_{sfx}",
                         (sign * 0.24, -0.86, -0.45), (sign * 0.56, -0.92, -0.52),
                         0.022, exterior, mats["wheel_well_rib"], vertices=10)
        cylinder_between(f"MainRetractJackRod_{sfx}",
                         (sign * 0.52, -0.91, -0.51), (sign * 0.68, -0.95, -0.58),
                         0.012, exterior, mats["chrome"], vertices=10)
        clean_tube(f"MainWellHydLine_{sfx}",
                   [(sign * 0.24, -1.28, -0.46), (sign * 0.44, -1.04, -0.48),
                    (sign * 0.62, -0.94, -0.54)],
                   0.0055, exterior, mats["hydraulic_brass"], resolution=1)


# ---------------------------------------------------------------------------
# Articulated Tricycle Landing Gear (Exact GROUND_Z = -1.860 m)
# ---------------------------------------------------------------------------
def build_treaded_wheel(
    suffix: str,
    center: Vector,
    r_outer: float,
    width: float,
    side_sign: float,
    exterior,
    mats,
    is_nose: bool = False,
) -> list[bpy.types.Object]:
    """Build contoured treaded Luftwaffe tyre + pressed bolted alloy wheel hub & brake drum."""
    half_w = 0.5 * width
    r_rim = r_outer * 0.52
    tread_g = 0.0055 if not is_nose else 0.0040
    prof = [
        (-half_w * 0.72, r_rim, False),
        (-half_w * 0.88, r_rim + 0.012, False),
        (-half_w * 0.99, r_rim + 0.044, False),
        (-half_w * 0.96, r_outer - 0.030, False),
        (-half_w * 0.78, r_outer - 0.008, True),
        (-half_w * 0.56, r_outer - tread_g, True),
        (-half_w * 0.34, r_outer - 0.001, True),
        (-half_w * 0.22, r_outer, True),
        (0.0, r_outer - tread_g, True),
        (half_w * 0.22, r_outer, True),
        (half_w * 0.34, r_outer - 0.001, True),
        (half_w * 0.56, r_outer - tread_g, True),
        (half_w * 0.78, r_outer - 0.008, True),
        (half_w * 0.96, r_outer - 0.030, False),
        (half_w * 0.99, r_rim + 0.044, False),
        (half_w * 0.88, r_rim + 0.012, False),
        (half_w * 0.72, r_rim, False),
    ]
    n_rad = 32 if not is_nose else 28
    n_p = len(prof)
    verts = []
    for i in range(n_rad):
        ang = math.tau * i / n_rad
        ca, sa = math.cos(ang), math.sin(ang)
        for xo, r, _ in prof:
            verts.append((center.x + xo, center.y + r * ca, center.z + r * sa))
    faces = []
    tread_flags = []
    for i in range(n_rad):
        ni = (i + 1) % n_rad
        for j in range(n_p - 1):
            a = i * n_p + j
            b = i * n_p + j + 1
            c = ni * n_p + j + 1
            d = ni * n_p + j
            faces.append((a, b, c, d))
            tread_flags.append(prof[j][2] and prof[j + 1][2])
    tyre_obj = mesh_object(f"GearWheel{suffix}", verts, faces, exterior, mats["tyre"], smooth=True)
    tyre_obj.data.materials.append(mats["tyre_tread"])
    for poly, is_tr in zip(tyre_obj.data.polygons, tread_flags):
        if is_tr:
            poly.material_index = 1

    parts = [tyre_obj]
    parts.append(cylinder(f"GearRim{suffix}", center, r_rim + 0.004, half_w * 1.26,
                          exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=24))
    if is_nose:
        for sx in (-1.0, 1.0):
            hx = center.x + sx * (half_w * 0.62)
            parts.append(cylinder(f"GearHubRecess{suffix}_{sx:+.0f}",
                                  (hx - sx * 0.008, center.y, center.z),
                                  r_rim * 0.76, 0.014, exterior, mats["dark"],
                                  axis=(1, 0, 0), vertices=18))
            parts.append(cylinder(f"GearAxleCap{suffix}_{sx:+.0f}",
                                  (hx + sx * 0.006, center.y, center.z),
                                  0.030, 0.026, exterior, mats["metal_strut"],
                                  axis=(1, 0, 0), vertices=12))
            for k in range(6):
                ang = math.tau * k / 6.0
                parts.append(cylinder(
                    f"GearBolt{suffix}_{sx:+.0f}_{k}",
                    (hx + sx * 0.002, center.y + r_rim * 0.56 * math.cos(ang),
                     center.z + r_rim * 0.56 * math.sin(ang)),
                    0.007, 0.010, exterior, mats["chrome"], axis=(1, 0, 0), vertices=6))
    else:
        # Main gear: strut sits INBOARD of wheel -> visible dish hub faces OUTBOARD (+side_sign)
        out_x = center.x + side_sign * (half_w * 0.64)
        in_x = center.x - side_sign * (half_w * 0.64)
        parts.append(cylinder(f"GearHubRecess{suffix}",
                              (out_x - side_sign * 0.010, center.y, center.z),
                              r_rim * 0.80, 0.018, exterior, mats["dark"],
                              axis=(1, 0, 0), vertices=20))
        parts.append(cylinder(f"GearAxleCap{suffix}",
                              (out_x + side_sign * 0.006, center.y, center.z),
                              0.042, 0.032, exterior, mats["metal_strut"],
                              axis=(1, 0, 0), vertices=12))
        for k in range(8):
            ang = math.tau * k / 8.0
            parts.append(cylinder(
                f"GearBolt{suffix}_{k}",
                (out_x + side_sign * 0.001, center.y + r_rim * 0.60 * math.cos(ang),
                 center.z + r_rim * 0.60 * math.sin(ang)),
                0.0085, 0.012, exterior, mats["chrome"], axis=(1, 0, 0), vertices=6))
        parts.append(cylinder(f"GearBrakeDrum{suffix}",
                              (in_x, center.y, center.z), r_rim * 0.76, 0.044,
                              exterior, mats["dark"], axis=(1, 0, 0), vertices=18))
    return parts


def belly_z(s: float) -> float:
    return FUSELAGE_BOTTOM_SMOOTH(y(s)) - 0.01


def build_gear(exterior, mats):
    """Build articulated Ar 234 B-2 tricycle landing gear under GearMainL/R and GearTail."""
    # --- Main Landing Gear (inward-retracting fuselage-mounted main legs) ---
    for sign, side in ((-1, "L"), (1, "R")):
        wx = sign * MAIN_X
        wy = y(MAIN_S)  # -0.95 m
        axle_z = GROUND_Z + MAIN_WHEEL_RADIUS  # -1.540 m (bottom = exact -1.860 m)
        w_ctr = Vector((wx, wy, axle_z))

        # Trunnion inside fuselage main well; strut runs slightly outward down to wheel inboard face
        p_top = Vector((sign * 0.56, wy, -0.52))
        p_bot = Vector((wx - sign * 0.145, wy, axle_z))
        axis = (p_bot - p_top).normalized()
        leg_len = (p_bot - p_top).length

        def along(t: float) -> Vector:
            return p_top + axis * (t * leg_len)

        aft = Vector((0.0, -1.0, 0.0))
        aft = (aft - axis * aft.dot(axis)).normalized()
        lat = Vector((sign, 0.0, 0.0))
        lat = (lat - axis * lat.dot(axis)).normalized()

        node = bpy.data.objects.new("GearMain" + side, None)
        exterior.objects.link(node)
        node.location = p_top

        parts = []
        # Upper RLM 02 oleo barrel + trunnion fork + gland seal + gleaming chrome piston
        parts.append(cylinder_between("GearLeg" + side, p_top, along(0.64),
                                      0.046, exterior, mats["metal_strut"], vertices=16))
        parts.append(cylinder_between(f"GearTrunnion{side}",
                                      (sign * 0.44, wy + 0.12, -0.50),
                                      (sign * 0.60, wy - 0.12, -0.52),
                                      0.026, exterior, mats["metal_strut"], vertices=12))
        parts.append(cylinder_between(f"GearGland{side}", along(0.60), along(0.67),
                                      0.052, exterior, mats["dark"], vertices=16))
        parts.append(cylinder_between(f"GearChrome{side}", along(0.56), p_bot,
                                      0.034, exterior, mats["chrome"], vertices=16))
        # Diagonal inward-folding retraction side stay + forward drag brace
        parts.append(cylinder_between(f"GearSideStay{side}",
                                      (sign * 0.24, wy + 0.04, -0.54), along(0.46),
                                      0.022, exterior, mats["metal_strut"], vertices=10))
        parts.append(cylinder_between(f"GearDragBrace{side}",
                                      (sign * 0.54, wy + 0.42, -0.54), along(0.38),
                                      0.020, exterior, mats["metal_strut"], vertices=10))
        # Articulated twin-arm torque scissors on aft side of oleo
        lug_hi = along(0.56) + aft * 0.048
        knuckle = along(0.76) + aft * 0.145
        lug_lo = along(0.94) + aft * 0.045
        for so in (-0.016, 0.016):
            ov = lat * so
            parts.append(cylinder_between(f"GearScissorHi{side}_{so:+.2f}",
                                          lug_hi + ov, knuckle + ov, 0.010,
                                          exterior, mats["metal_strut"], vertices=8))
            parts.append(cylinder_between(f"GearScissorLo{side}_{so:+.2f}",
                                          knuckle + ov, lug_lo + ov, 0.010,
                                          exterior, mats["metal_strut"], vertices=8))
        parts.append(cylinder_between(f"GearScissorPin{side}",
                                      knuckle - lat * 0.024, knuckle + lat * 0.024,
                                      0.011, exterior, mats["chrome"], vertices=8))
        # Forged axle stub & hydraulic brake hose + brass union
        parts.append(cylinder_between("GearAxle" + side, p_bot, w_ctr,
                                      0.036, exterior, mats["metal_strut"], vertices=12))
        brake_pts = [
            along(0.10) + aft * 0.046,
            along(0.46) + aft * 0.054,
            along(0.74) + aft * 0.095,
            p_bot + Vector((0.0, -0.025, 0.02)),
            Vector((w_ctr.x - sign * 0.07, w_ctr.y, w_ctr.z)),
        ]
        parts.append(clean_tube(f"GearBrakeHose{side}", brake_pts, 0.006,
                                exterior, mats["dark"], resolution=1))
        parts.append(cylinder_between(f"GearBrakeUnion{side}", brake_pts[-2], brake_pts[-1],
                                      0.011, exterior, mats["hydraulic_brass"], vertices=8))

        # Contoured treaded wheel + bolted alloy hub (joined cleanly into GearWheelL/R)
        wheel_parts = build_treaded_wheel(side, w_ctr, MAIN_WHEEL_RADIUS, MAIN_WHEEL_WIDTH,
                                          float(sign), exterior, mats, is_nose=False)
        wheel_mesh = join_meshes(f"GearWheel{side}", wheel_parts, exterior)
        leg_mesh = join_meshes(f"GearLeg{side}", parts, exterior)

        # Curved fuselage-conforming open main-gear bay door (replaces flat rectangular slab!)
        md_rings = []
        for yy, dz_top, dz_bot, x_bulge in (
            (wy - 0.44, -0.58, -0.90, 0.000),
            (wy - 0.16, -0.56, -0.94, 0.022),
            (wy + 0.16, -0.56, -0.94, 0.022),
            (wy + 0.44, -0.58, -0.89, 0.000),
        ):
            th = 0.012
            z_mid = 0.5 * (dz_top + dz_bot)
            x_hi = sign * (0.595 + x_bulge * 0.5)
            x_md = sign * (0.635 + x_bulge)
            x_lo = sign * (0.660 + x_bulge * 0.8)
            ring = [
                (x_hi, yy, dz_top), (x_md, yy, z_mid), (x_lo, yy, dz_bot),
                (x_lo - sign * th, yy, dz_bot), (x_md - sign * th, yy, z_mid), (x_hi - sign * th, yy, dz_top),
            ]
            md_rings.append(ring if sign > 0 else list(reversed(ring)))
        door_outer = loft(f"GearMainDoor{side}", md_rings, exterior, mats["skin"],
                          cap_start=True, cap_end=True, split_angle_deg=35.0)
        ensure_closed_outward(door_outer)
        set_part_tag(door_outer, 6)
        door_rib = box(f"GearMainDoorRib{side}",
                       (sign * 0.618, wy, -0.76),
                       (0.010, 0.72, 0.22),
                       exterior, mats["wheel_well_rib"],
                       rotation=(0.0, sign * math.radians(12.0), 0.0))
        door_link = cylinder_between(f"GearDoorLink{side}",
                                     (sign * 0.59, wy + 0.14, -0.74), along(0.32),
                                     0.010, exterior, mats["metal_strut"], vertices=8)
        leg_mesh = join_meshes(f"GearLeg{side}", [leg_mesh, door_rib, door_link], exterior)

        for part in (leg_mesh, wheel_mesh, door_outer):
            _parent(part, node)

    # --- Long Trailing-Link Nose Gear (`GearTail` contract node!) ---
    wy_n = y(NOSE_S)  # +3.15 m
    axle_z_n = GROUND_Z + NOSE_WHEEL_RADIUS  # -1.620 m (bottom = exact -1.860 m)
    nw_ctr = Vector((0.0, wy_n, axle_z_n))
    p_top_n = Vector((0.0, wy_n + 0.14, -0.82))
    p_knee_n = Vector((0.0, wy_n + 0.20, -1.46))

    nose = bpy.data.objects.new("GearTail", None)
    exterior.objects.link(nose)
    nose.location = p_top_n

    n_parts = [
        # Main forward-raked telescopic leg & chrome piston
        cylinder_between("GearNoseLeg", p_top_n, p_top_n.lerp(p_knee_n, 0.66),
                         0.042, exterior, mats["metal_strut"], vertices=16),
        cylinder_between("GearNoseGland", p_top_n.lerp(p_knee_n, 0.62),
                         p_top_n.lerp(p_knee_n, 0.69), 0.048, exterior, mats["dark"], vertices=16),
        cylinder_between("GearNoseChrome", p_top_n.lerp(p_knee_n, 0.58), p_knee_n,
                         0.032, exterior, mats["chrome"], vertices=16),
        # Aft retraction drag brace into nose bay
        cylinder_between("GearNoseDragBrace", (0.0, wy_n - 0.34, -0.84),
                         p_top_n.lerp(p_knee_n, 0.44), 0.022, exterior, mats["metal_strut"], vertices=10),
        # Steering collar & shimmy damper drum
        cylinder("GearNoseShimmy", p_top_n.lerp(p_knee_n, 0.56), 0.056, 0.045,
                 exterior, mats["dark"], axis=(0, 0, 1), vertices=14),
        # Trailing-link cast rocker arm fork sweeping aft from knee to nose axle
        cylinder_between("GearNoseForkBridge",
                         (-0.105, p_knee_n.y, p_knee_n.z), (0.105, p_knee_n.y, p_knee_n.z),
                         0.024, exterior, mats["metal_strut"], vertices=12),
        cylinder_between("GearNoseTrailArmL",
                         (-0.102, p_knee_n.y, p_knee_n.z), (-0.102, nw_ctr.y, nw_ctr.z),
                         0.022, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("GearNoseTrailArmR",
                         (0.102, p_knee_n.y, p_knee_n.z), (0.102, nw_ctr.y, nw_ctr.z),
                         0.022, exterior, mats["metal_strut"], vertices=10),
        # Trailing-link shock absorber strut between upper knee & trailing arm
        cylinder_between("GearNoseTrailShock",
                         (0.0, p_top_n.lerp(p_knee_n, 0.68).y - 0.04, p_top_n.lerp(p_knee_n, 0.68).z),
                         (0.0, nw_ctr.y + 0.04, nw_ctr.z + 0.14),
                         0.016, exterior, mats["chrome"], vertices=10),
        # Aft steering torque scissors
        cylinder_between("GearNoseScissorHi",
                         (0.0, p_top_n.lerp(p_knee_n, 0.54).y - 0.04, p_top_n.lerp(p_knee_n, 0.54).z),
                         (0.0, p_knee_n.y - 0.13, p_knee_n.z + 0.11),
                         0.009, exterior, mats["metal_strut"], vertices=8),
        cylinder_between("GearNoseScissorLo",
                         (0.0, p_knee_n.y - 0.13, p_knee_n.z + 0.11),
                         (0.0, p_knee_n.y - 0.03, p_knee_n.z + 0.02),
                         0.009, exterior, mats["metal_strut"], vertices=8),
        # Nose axle bar
        cylinder_between("GearNoseAxle", (-0.112, nw_ctr.y, nw_ctr.z),
                         (0.112, nw_ctr.y, nw_ctr.z), 0.022, exterior, mats["metal_strut"],
                         vertices=12),
    ]
    nw_parts = build_treaded_wheel("Nose", nw_ctr, NOSE_WHEEL_RADIUS, NOSE_WHEEL_WIDTH,
                                   0.0, exterior, mats, is_nose=True)
    nw_mesh = join_meshes("GearNoseWheel", nw_parts, exterior)

    # Twin curved fuselage-conforming nose-wheel bay doors hinged flush along |x| = 0.172 under GearTail
    nose_doors = []
    for sx, sfx in ((-1.0, "L"), (1.0, "R")):
        nd_rings = []
        for yy, z_hi, z_lo, x_hi, x_lo in (
            (2.70, -0.920, -1.075, 0.168, 0.192),
            (3.06, -0.915, -1.075, 0.172, 0.198),
            (3.42, -0.905, -1.045, 0.160, 0.180),
        ):
            th = 0.011
            z_md = 0.5 * (z_hi + z_lo)
            x_md = 0.5 * (x_hi + x_lo) + 0.008
            ring = [
                (sx * x_hi, yy, z_hi), (sx * x_md, yy, z_md), (sx * x_lo, yy, z_lo),
                (sx * (x_lo - th), yy, z_lo), (sx * (x_md - th), yy, z_md), (sx * (x_hi - th), yy, z_hi),
            ]
            nd_rings.append(ring if sx > 0 else list(reversed(ring)))
        nd = loft(f"GearNoseDoor{sfx}", nd_rings, exterior, mats["skin"],
                  cap_start=True, cap_end=True, split_angle_deg=35.0)
        ensure_closed_outward(nd)
        set_part_tag(nd, 6)
        nd_rib = box(f"GearNoseDoorRib{sfx}",
                     (sx * 0.168, 3.06, -0.995),
                     (0.010, 0.64, 0.10),
                     exterior, mats["wheel_well_rib"],
                     rotation=(0.0, sx * math.radians(8.0), 0.0))
        nose_doors.append(nd)
        n_parts.append(nd_rib)

    n_leg_mesh = join_meshes("GearNoseLeg", n_parts, exterior)
    for part in (n_leg_mesh, nw_mesh, *nose_doors):
        _parent(part, nose)


# ---------------------------------------------------------------------------
# Exterior Details (PV 1B Periscope, PeilG 6 DF Loop, Aerials, Pitot, Nav Lights)
# ---------------------------------------------------------------------------
def build_details(exterior, mats):
    # 1. PV 1B Periscope / rear-view sight offset starboard on upper roof (mats["frame"] so it
    #    merges into ExteriorFrame and hides automatically in hero cockpit view!)
    top_z = FUSELAGE_TOP(y(1.42)) - 0.015
    cylinder("PeriscopeBase", (0.135, y(1.42), top_z - 0.05), 0.068, 0.14,
             exterior, mats["frame"], axis=(0, 1, 0), vertices=14)
    cylinder_between("PeriscopeNeck", (0.135, y(1.42), top_z - 0.01),
                     (0.135, y(1.36), top_z + 0.160), 0.030, exterior, mats["frame"],
                     vertices=12)
    box("PeriscopeHead", (0.135, y(1.35), top_z + 0.170), (0.074, 0.088, 0.054),
        exterior, mats["frame"])

    # 2. Dorsal FuG 16ZY whip aerial mast (matches drawing silhouette at s=4.75!)
    mast_z = FUSELAGE_TOP(y(4.75))
    cylinder("AntennaMastBase", (0.0, y(4.75), mast_z), 0.026, 0.035,
             exterior, mats["dark"], axis=(0, 0, 1), vertices=10)
    cylinder_between("AntennaMast", (0.0, y(4.75), mast_z - 0.02),
                     (0.0, y(4.72), z_old(0.20)), 0.014, exterior, mats["gun_metal"],
                     vertices=8)
    # Fine tapered whip tip
    cylinder_between("AntennaWhip", (0.0, y(4.72), z_old(0.18)),
                     (0.0, y(4.69), z_old(0.32)), 0.005, exterior, mats["gun_metal"],
                     vertices=6)

    # 3. PeilG 6 DF loop blister fairing flush on mid-aft upper spine (s = 6.35)
    df_s = 6.35
    df_z = FUSELAGE_TOP(y(df_s)) - 0.008
    df_rings = []
    for ds, rx, rz in ((-0.24, 0.020, 0.008), (-0.14, 0.088, 0.036),
                       (0.00, 0.105, 0.044), (0.16, 0.082, 0.034),
                       (0.30, 0.022, 0.009)):
        z_b = FUSELAGE_TOP(y(df_s + ds)) - 0.012
        df_rings.append([
            (rx * math.cos(math.pi * j / 11.0), y(df_s + ds), z_b + rz * math.sin(math.pi * j / 11.0))
            for j in range(12)
        ] + [(-rx * 0.92, y(df_s + ds), z_b - 0.015), (rx * 0.92, y(df_s + ds), z_b - 0.015)])
    df_blister = loft("PeilG6Blister", df_rings, exterior, mats["dark"],
                      cap_start=True, cap_end=True, split_angle_deg=44.0)
    # Recessed internal circular DF loop coil visible through teardrop bezel
    cylinder("PeilG6Ring", (0.0, y(df_s), df_z + 0.018), 0.072, 0.012,
             exterior, mats["hydraulic_brass"], axis=(0, 0, 1), vertices=16)

    # 4. Ventral FuG 25a IFF dipole rod under aft fuselage (s = 8.40)
    iff_z = FUSELAGE_BOTTOM_SMOOTH(y(8.40))
    cylinder_between("FuG25aDipole", (0.0, y(8.40), iff_z + 0.02),
                     (0.0, y(8.45), iff_z - 0.14), 0.006, exterior, mats["gun_metal"],
                     vertices=6)

    # 5. Starboard outer wing Pitot-static boom (exact side of Joy Cohn 3-view!)
    px = +4.93
    le_p, _ = wing_edges(px)
    pz = wing_z(px) - 0.018
    cylinder_between("PitotBoom", (px, le_p - 0.12, pz), (px, le_p + 0.42, pz),
                     0.016, exterior, mats["metal_strut"], vertices=8)
    cylinder_between("PitotProbe", (px, le_p + 0.40, pz), (px, le_p + 0.56, pz),
                     0.008, exterior, mats["chrome"], vertices=8)

    # 6. Wingtip navigation lights (port red, starboard green) + tail white light
    # Strictly inside SPAN/2 = 7.205 m and LENGTH so bounds stay exact!
    for sign, sfx, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = sign * 7.14
        tle, tte = wing_edges(tx)
        tz = wing_z(tx)
        cylinder(f"NavLight{sfx}", (tx, tle - 0.055, tz), 0.016, 0.040,
                 exterior, lmat, axis=(0, 1, 0), vertices=10)
    rudder_obj = bpy.data.objects.get("Rudder")
    tail_light = cylinder("TailNavLight", (0.0, y(12.615), 0.300),
                          0.012, 0.022, exterior, mats["tail_lens"], axis=(0, 1, 0), vertices=8)
    if rudder_obj is not None:
        _parent(tail_light, rudder_obj)

    # 7. Required contract empties
    smoke = bpy.data.objects.new("DamageSmokeAnchor", None)
    exterior.objects.link(smoke)
    smoke.location = (0.0, y(8.0), z(0.0))
    centre = bpy.data.objects.new("FuselageCenter", None)
    exterior.objects.link(centre)
    centre.location = (0.0, 0.0, 0.0)


# ---------------------------------------------------------------------------
# 4K Geometry Buffer Baking (Position, Normal, PartTag) via Cycles EMIT
# ---------------------------------------------------------------------------
def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world Position, Normal, and PartTag buffers via Cycles EMIT."""
    import numpy as np

    collection = objects[0].users_collection[0]
    copies = []
    for obj in objects:
        airframe_slots = {i for i, m in enumerate(obj.data.materials) if m and m.name == "airframe"}
        if not airframe_slots:
            continue
        copy = obj.copy()
        copy.data = obj.data.copy()
        copy.parent = None
        copy.matrix_world = obj.matrix_world.copy()
        copy.hide_render = False
        collection.objects.link(copy)

        bm = bmesh.new()
        bm.from_mesh(copy.data)
        drop = [f for f in bm.faces if f.material_index not in airframe_slots]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.to_mesh(copy.data)
        bm.free()

        if not copy.data.color_attributes.get("part_tag"):
            set_part_tag(copy, 1)
        copies.append(copy)

    bpy.ops.object.select_all(action="DESELECT")
    for c in copies:
        c.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    proxy = bpy.context.view_layer.objects.active
    proxy.name = "SkinBakeProxy"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    scene = bpy.context.scene
    prev_engine = scene.render.engine
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 14
    scene.render.bake.margin_type = "EXTEND"
    scene.render.bake.use_clear = True

    hidden_state = [(o, o.hide_render) for o in bpy.data.objects if o is not proxy]
    for o, _ in hidden_state:
        o.hide_render = True
    proxy.hide_render = False

    def run_emit_bake(mat_name: str, setup_fn, out_npy: str, channels: int = 3):
        mat = bpy.data.materials.new(mat_name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        out_node = nodes.new("ShaderNodeOutputMaterial")
        emit = nodes.new("ShaderNodeEmission")
        links.new(emit.outputs["Emission"], out_node.inputs["Surface"])
        setup_fn(nodes, links, emit)

        img = bpy.data.images.new(f"Bake_{mat_name}", width=size, height=size,
                                  alpha=False, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        tex_node = nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nodes.active = tex_node

        proxy.data.materials.clear()
        proxy.data.materials.append(mat)
        bpy.ops.object.select_all(action="DESELECT")
        proxy.select_set(True)
        bpy.context.view_layer.objects.active = proxy
        bpy.ops.object.bake(type="EMIT")

        buf = np.empty(size * size * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        arr = buf.reshape((size, size, 4))[::-1, :, :channels].copy()
        np.save(out_npy, arr)
        bpy.data.images.remove(img)
        bpy.data.materials.remove(mat)
        print(f"[ar234] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (10.0, 10.0, 10.0)
        links.new(geom.outputs["Position"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_nrm(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        scale = nodes.new("ShaderNodeVectorMath")
        scale.operation = "SCALE"
        scale.inputs["Scale"].default_value = 0.5
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (0.5, 0.5, 0.5)
        links.new(geom.outputs["Normal"], scale.inputs[0])
        links.new(scale.outputs["Vector"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_tag(nodes, links, emit):
        attr = nodes.new("ShaderNodeAttribute")
        attr.attribute_name = "part_tag"
        links.new(attr.outputs["Color"], emit.inputs["Color"])

    run_emit_bake("BakePos", setup_pos, os.path.join(out_dir, "pos.npy"), channels=3)
    run_emit_bake("BakeNrm", setup_nrm, os.path.join(out_dir, "nrm.npy"), channels=3)
    run_emit_bake("BakeTag", setup_tag, os.path.join(out_dir, "tag.npy"), channels=2)

    for o, prev in hidden_state:
        o.hide_render = prev
    bpy.data.objects.remove(proxy, do_unlink=True)
    scene.render.engine = prev_engine


# ---------------------------------------------------------------------------
# Materials & Consolidation (Preserving ExteriorSkin / ExteriorGlass / ExteriorFrame)
# ---------------------------------------------------------------------------
def create_materials(texture_dir: Path, fast: bool) -> dict[str, bpy.types.Material]:
    paint_path = str(texture_dir / "ar234_paint_albedo.png")
    normal_path = str(texture_dir / "ar234_camo_normal.png")
    orm_path = str(texture_dir / "ar234_camo_orm.png")

    if not fast:
        for path, rgba in (
            (paint_path, [0.28, 0.30, 0.25, 1.0]),
            (normal_path, [0.5, 0.5, 1.0, 1.0]),
            (orm_path, [1.0, 0.55, 0.04, 1.0]),
        ):
            if not os.path.exists(path):
                img = bpy.data.images.new(os.path.basename(path), 8, 8)
                img.pixels = rgba * 64
                img.filepath_raw = path
                img.file_format = "PNG"
                img.save()

    skin_mat = (
        material("airframe", (0.28, 0.30, 0.25), roughness=0.55, metallic=0.08)
        if fast
        else image_material(
            "airframe",
            paint_path,
            normal_path,
            roughness=1.0,
            metallic=1.0,
            uv_scale=1.0,
            orm_path=orm_path,
        )
    )
    if not fast:
        for node in skin_mat.node_tree.nodes:
            if node.type == "NORMAL_MAP":
                node.inputs["Strength"].default_value = 0.85

    return {
        "skin": skin_mat,
        "metal": material("metal", (0.48, 0.50, 0.52), roughness=0.34, metallic=0.78),
        "metal_strut": material("metal_strut", (0.145, 0.148, 0.125), roughness=0.46, metallic=0.36),
        "metal_hub": material("metal_hub", (0.055, 0.058, 0.056), roughness=0.40, metallic=0.68),
        "chrome": material("chrome", (0.78, 0.80, 0.82), roughness=0.13, metallic=0.95),
        "gun_metal": material("gun_metal", (0.072, 0.076, 0.082), roughness=0.34, metallic=0.84),
        "compressor_blade": material("compressor_blade", (0.38, 0.40, 0.42), roughness=0.30, metallic=0.88),
        "hot_steel": material("hot_steel", (0.115, 0.095, 0.105), roughness=0.42, metallic=0.84),
        "exhaust": material("exhaust", (0.125, 0.082, 0.070), roughness=0.48, metallic=0.76),
        "exhaust_bore": material("exhaust_bore", (0.007, 0.007, 0.008), roughness=0.95, metallic=0.0),
        "frame": material("frame", (0.068, 0.074, 0.064), roughness=0.48, metallic=0.32),
        "dark": material("dark", (0.028, 0.030, 0.032), roughness=0.68, metallic=0.22),
        "tyre": material("tyre", (0.030, 0.030, 0.031), roughness=0.85, metallic=0.0),
        "tyre_tread": material("tyre_tread", (0.056, 0.053, 0.047), roughness=0.93, metallic=0.0),
        "wheel_well": material("wheel_well", (0.125, 0.130, 0.105), roughness=0.68, metallic=0.14,
                               double_sided=True),
        "wheel_well_rib": material("wheel_well_rib", (0.165, 0.170, 0.140), roughness=0.56, metallic=0.30,
                                   double_sided=True),
        "hydraulic_brass": material("hydraulic_brass", (0.38, 0.23, 0.08), roughness=0.36, metallic=0.80),
        "glass": material("perspex", (0.36, 0.48, 0.52), roughness=0.06, metallic=0.08,
                          alpha=0.26, double_sided=True),
        "cockpit": material("cockpit", (0.03, 0.03, 0.03), roughness=0.82, metallic=0.10,
                            double_sided=True),
        "port_lens": material("port_lens", (0.45, 0.015, 0.012), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.014, 0.30, 0.10), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.86, 0.85, 0.78), roughness=0.12, metallic=0.10),
    }


def consolidate(exterior, mats):
    """Consolidate static exterior meshes preserving the exact contract node names:
    - ExteriorSkin: all static `airframe` meshes (cut away in hero cockpit view)
    - ExteriorGlass: NoseCanopy + NoseSideL/R (hidden in hero cockpit view)
    - ExteriorFrame: nose greenhouse frames & periscope (hidden in hero cockpit view)
    - ExteriorHardware: all remaining static hardware (nacelle internals, wells, aerials, lights)
    """
    objects = collection_objects(exterior)
    protected = {
        part for obj in objects if obj.name.startswith(
            ("Propeller", "Gear", "FlapL", "FlapR", "Aileron", "Rudder", "Elevator",
             "Compressor", "CockpitInterior", "CanopyFrameLegacy")
        )
        for part in descendants(obj)
    }

    # 1. ExteriorSkin
    skin_parts = [
        obj for obj in collection_objects(exterior)
        if obj.type == "MESH" and obj not in protected
        and len(obj.material_slots) == 1
        and obj.material_slots[0].material == mats["skin"]
    ]
    if skin_parts:
        join_meshes("ExteriorSkin", skin_parts, exterior)

    # 2. ExteriorGlass
    glass_parts = [
        obj for obj in collection_objects(exterior)
        if obj.type == "MESH" and obj not in protected
        and len(obj.material_slots) == 1
        and obj.material_slots[0].material == mats["glass"]
    ]
    if glass_parts:
        join_meshes("ExteriorGlass", glass_parts, exterior)

    # 3. ExteriorFrame (nose greenhouse mullions & exterior PV 1B periscope)
    frame_parts = [
        obj for obj in collection_objects(exterior)
        if obj.type == "MESH" and obj not in protected
        and len(obj.material_slots) == 1
        and obj.material_slots[0].material == mats["frame"]
    ]
    if frame_parts:
        join_meshes("ExteriorFrame", frame_parts, exterior)

    # 4. Remaining static hardware
    hw_parts = [
        obj for obj in collection_objects(exterior)
        if obj.type == "MESH" and obj not in protected
        and obj.name not in ("ExteriorSkin", "ExteriorGlass", "ExteriorFrame")
    ]
    if hw_parts:
        join_meshes("ExteriorHardware", hw_parts, exterior)


def print_bounds(exterior):
    bpy.context.view_layer.update()
    for obj in collection_objects(exterior):
        if obj.type != "MESH" or not obj.name.startswith(
                ("Fuselage", "Wing", "Tailplane", "Fin", "Rudder", "Nacelle",
                 "ExhaustCone", "GearWheel", "NoseCanopy")):
            continue
        coords = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
        print(f"BOUNDS {obj.name} XYZ: " + " / ".join(
            f"{min(p[i] for p in coords):.3f}..{max(p[i] for p in coords):.3f}"
            for i in range(3)))


def main():
    root = Path(__file__).resolve().parents[2]
    model = root / "game/assets/aircraft" / ID / "model"
    textures = model / "textures"
    textures.mkdir(parents=True, exist_ok=True)
    reset_scene()
    exterior = new_collection("EXTERIOR")
    fast = os.getenv("AIRCRAFT_FAST") == "1"
    mats = create_materials(textures, fast)

    fuse = build_fuselage(exterior, mats)
    build_wing(exterior, mats)
    build_tail(exterior, mats)
    build_nacelles(exterior, mats)
    carve_wheel_wells(fuse, exterior, mats)
    build_gear(exterior, mats)
    build_details(exterior, mats)
    print_bounds(exterior)
    consolidate(exterior, mats)
    objects = collection_objects(exterior)

    painted = textured_objects(objects, "airframe")
    if not fast:
        atlas_unwrap(painted, margin=0.0040)
        others = [obj for obj in objects if obj.type == "MESH" and obj not in painted]
        uv_unwrap_all(others)

        ao_path = str(textures / "ar234_camo_ao.png")
        cache_dir = os.path.expanduser("~/.cache/iron-skies/ar234-b2-exterior-pbr/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)

        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_ar234_b2_skin.py"),
                cache_dir,
                str(textures),
            ],
            check=True,
        )

        if os.path.exists(ao_path):
            attach_occlusion(mats["skin"], ao_path)
        for img in list(bpy.data.images):
            if img.filepath and os.path.exists(bpy.path.abspath(img.filepath)):
                try:
                    img.unpack(method="REMOVE")
                except RuntimeError:
                    pass
                img.reload()
                img.pack()
    else:
        uv_unwrap_all([obj for obj in objects if obj.type == "MESH"])

    for obj in objects:
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("part_tag")):
            obj.data.color_attributes.remove(attr)

    bpy.context.scene["aircraft_id"] = ID
    bpy.context.scene["display_name"] = "Arado Ar 234 B-2 Blitz"
    bpy.context.scene["model_variant"] = (
        "Ar 234 B-2 Blitz, W.Nr. 140312 (F1+GS, 8./KG 76, twin Jumo 004B-1, CC BY-SA 4.0)"
    )
    from fix_flap_protrusions import repair_scene as repair_flap_protrusions  # noqa: E402
    repair_flap_protrusions(ID)
    bpy.context.preferences.filepaths.save_version = 0
    blend_path = str(root / "art/aircraft" / ID / f"{ID}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = str(model / f"{ID}_lod0.glb")
    export_glb(glb_path, objects)

    total_tris = 0
    for obj in objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris:,} tris)")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
