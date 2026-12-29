"""La-7: wheel wells, main legs and doors, on the frozen scene ``la7_base.blend`` of ``build_la7.py``.

The first builder cut the wells by whole triangles, 0.3 m outboard of the place where the wheel folds to, and
gave the main legs a side brace but no leg. Here the lower wing skin is closed again and cut cleanly, and the
doors come from ``gear_doors.py``.

    blender -b --python tools/blender/refine_la7.py -- [--fast] [--shots "name:yaw,pitch,dist,x,y,z;..."]

Frame: Blender, +X starboard, +Y nose, +Z up, metres. 100% original builder (Protected ADR-0015).
"""

from __future__ import annotations

import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gear_doors import (  # noqa: E402
    Fold, append, circle, fit_error, main_doors, near, open_ends, panel, rows_over, skin_over, skin_tree, thin_plate, well_liner,
    well_rows)
from refine_yak1 import drop_islands, empty_at, merge_into  # noqa: E402
from refine_yak3 import convex_cut, place, prism, replace_mesh  # noqa: E402
from vvs_refine import (  # noqa: E402
    add_loft, add_tube, finish, islands, make_material, new_object, obj, open_base, parse_args, world_bmesh)
from la7_exterior_detail import apply_all_exterior_details  # noqa: E402

# The same numbers are in FleetExteriorKinematicsModel.ResolveGearKinematics("la7").
FOLD = Fold(pivot=(1.530, .500, -.420), deg=83.4, yaw_aft=6.0, out=.040, up=.040, inner_deg=80.0)
BRACE_PIVOT = Vector((1.060, .500, -.440))
AXLE = Vector((1.402, .616, -1.515))
DOOR_SPLIT = .360
WELL = circle(.500, .500, .300)
TROUGH = [(.72, .405), (1.585, .420), (1.585, .640), (.72, .600)]
TAIL_HOLE = [(-.068, -4.830), (.068, -4.830), (.068, -4.430), (-.068, -4.430)]


def mirrored(points, s: int):
    return points if s > 0 else [(-x, y) for x, y in reversed(points)]


def close_old_wells() -> None:
    """New lower skin between |x| 0.24 and 1.66, through the skin around it."""
    from mathutils.geometry import delaunay_2d_cdt
    hardware = obj("ExteriorHardware")
    lost = [i for i, m in enumerate(hardware.data.materials) if m is None]  # the old liners lost their material
    hardware.data.materials[lost[0]] = make_material("wheel_well", (.14, .165, .175), metallic=.16, roughness=.68)
    with world_bmesh(hardware) as bm:
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index == lost[0]], context="FACES")
    with world_bmesh(obj("ExteriorStatic")) as bm:
        tag = bm.verts.layers.float["part_tag"]
        bmesh.ops.remove_doubles(bm, verts=[v for v in bm.verts if .1 < abs(v.co.x) < 1.9 and 0 < v.co.y < 1.0 and v.co.z < -.15], dist=2e-4)
        parts = islands(bm)
        wing = {f for part in parts if len(part) > 500 for f in part}
        crumbs = [f for part in parts if len(part) < 5 for f in part]
        for s in (-1, 1):
            def in_box(f, pad: float = 0.0) -> bool:
                c = f.calc_center_median()
                return .24 - pad < s * c.x < 1.66 + pad and .14 - pad < c.y < .95 + pad and c.z < -.2
            old = {f for f in wing if f.normal.z < -.25 and in_box(f)}
            edge = [e for e in bm.edges if len({f in old for f in e.link_faces}) == 2]  # one closed ring
            rim = [edge[0].verts[0], edge[0].verts[1]]
            left = set(edge[1:])
            while left:
                e = next(e for e in rim[-1].link_edges if e in left)
                left.discard(e)
                rim.append(e.other_vert(rim[-1]))
            if rim.pop() is not rim[0]:
                raise RuntimeError("the edge of the old well is not one ring")
            bmesh.ops.delete(bm, geom=list(old), context="FACES")
            wing = {f for f in wing if f.is_valid}
            around = [v.co[:] for v in {v for f in wing if f.normal.z < -.8 and in_box(f, .25) for v in f.verts} - set(rim)]
            z_at = thin_plate([*(v.co[:] for v in rim), *around[:: max(1, len(around) // 400)]], 1e-5)
            n = len(rim)
            grid = [Vector((s * (.24 + .07 * i), .14 + .07 * j)) for i in range(21) for j in range(12)]
            rim2 = [v.co.xy for v in rim]
            grid = [p for p in grid if min((p - q).length for q in rim2) > .03]
            cv, _, cf, orig, _, _ = delaunay_2d_cdt([*rim2, *grid], [(i, (i + 1) % n) for i in range(n)], [], 1, 1e-6)
            verts = []
            for c, o in zip(cv, orig):
                src = next((i for i in o if i < n), None)
                verts.append(rim[src] if src is not None else bm.verts.new((c.x, c.y, z_at(c.x, c.y))))
                verts[-1][tag] = 1.0
            made = 0
            for f in cf:
                t = [verts[i] for i in f]
                if len(set(t)) == 3 and bm.faces.get(t) is None:
                    face = bm.faces.new(t)
                    face.smooth = True
                    face.normal_update()
                    if face.normal.z > 0:
                        face.normal_flip()
                    made += 1
            print(f"[la7] {s:+d}: {len(old)} old faces, rim {n}, {made} new faces")
        bmesh.ops.delete(bm, geom=[f for f in crumbs if f.is_valid], context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")


def cut_skin(name: str, polygons, pick) -> None:
    with world_bmesh(obj(name)) as bm:
        for poly in polygons:
            bmesh.ops.delete(bm, geom=convex_cut(bm, [f for f in bm.faces if pick(f)], prism(poly)), context="FACES")


def folding_gear() -> None:
    names = ("ExteriorStatic", "FuselageFront", "FuselageCenter")
    closed = {s: skin_over(skin_tree([obj("ExteriorStatic")]), (*sorted((s * .16, s * 1.85)), .12, .80), lambda x, y: False, (-.70, -.38), .03)
              for s in (-1, 1)}
    upper = skin_tree([obj("ExteriorStatic")])
    low = lambda s, z: lambda f: f.normal.z < -.05 and f.calc_center_median().z < z and .05 < s * f.calc_center_median().x < 1.8 \
        and 0 < f.calc_center_median().y < 1.0
    for s in (-1, 1):
        cut_skin("ExteriorStatic", [mirrored(WELL, s), mirrored(TROUGH, s)], low(s, -.30))
        cut_skin("FuselageFront", [mirrored(WELL, s)], low(s, -.36))  # not the side above the wing nose
    skin = skin_tree([obj(n) for n in names])
    for side, s in (("L", -1), ("R", 1)):
        flip = lambda v: Vector((s * v[0], v[1], v[2]))
        z_at = closed[s]
        rows = well_rows(skin, z_at, s, (.16, 1.62), .77, (.1, .9), lambda x: .50 if x < .8 else .52)
        door, inner, hinge = main_doors(s, FOLD, rows, z_at, DOOR_SPLIT)
        print(f"[la7] {side}: door {rows[0][0]:.3f}..{rows[-1][0]:.3f}, step to the skin {fit_error(skin, rows, z_at, 0) * 1e3:.1f} mm")

        def roof(x: float, y: float) -> float:
            top = upper.ray_cast(Vector((x, y, 0.0)), Vector((0, 0, -1)))[0]
            z = min((top.z if top else -.25) - .025, z_at(x, y) + .27)
            return min(z, -.372) if abs(x) < .60 else z  # the exhaust stubs end above it
        merge_into("ExteriorHardware", [new_object(f"WheelBay{side}", well_liner(rows, z_at, roof), "wheel_well", smooth_deg=30)])

        for node in (f"GearAssembly{side}", f"GearMain{side}", f"GearOleo{side}"):
            keep = [(c, c.matrix_world.copy()) for c in obj(node).children]
            place(node, flip(FOLD.pivot))
            for c, m in keep:
                c.matrix_world = m
            bpy.context.view_layer.update()
        main_leg(side, flip)
        replace_mesh(f"GearDoors{side}", door, "airframe", 6)
        new_object(f"GearInnerDoorMesh{side}", inner, "airframe", empty_at(f"GearInnerDoor{side}", hinge, f"GearAssembly{side}"), tag=6)


def main_leg(side: str, flip) -> None:
    """Oleo leg with half axle and scissor link; the side brace is a node of its own, so it can fold."""
    top, foot = Vector(FOLD.pivot), Vector((FOLD.pivot[0], AXLE.y, AXLE.z))
    at = lambda t: top.lerp(foot, t)
    bm = bmesh.new()
    tube = lambda points, radius, n=12: add_tube(bm, [flip(p) for p in points], radius, n)
    tube([at(-.02), at(.64)], .045, 16)
    tube([at(.60), at(.66)], .053, 16)
    tube([at(.64), at(.97)], .034, 14)
    tube([at(.90), at(1.02)], .043, 14)
    tube([top + Vector((0, -.085, 0)), top + Vector((0, .085, 0))], .036)
    tube([foot + Vector((.02, 0, 0)), Vector((AXLE.x - .055, AXLE.y, AXLE.z))], .028)
    back = Vector((0, -.095, 0))
    for dx in (-.022, .022):
        link = [at(.62) + Vector((dx, -.04, 0)), at(.78) + back + Vector((dx * .4, 0, 0)), at(.93) + Vector((dx, -.035, 0))]
        tube(link, .010, 8)
    replace_mesh(f"StrutMesh{side}", bm, "metal_strut")
    bm = bmesh.new()
    knee = at(.22)
    add_tube(bm, [flip(BRACE_PIVOT), flip(knee + Vector((-.03, 0, 0)))], .020, 10)
    add_tube(bm, [flip(BRACE_PIVOT + Vector((0, -.05, 0))), flip(BRACE_PIVOT + Vector((0, .05, 0)))], .024, 10)
    new_object(f"GearBraceMesh{side}", bm, "metal_strut", empty_at(f"GearBrace{side}", flip(BRACE_PIVOT), f"GearAssembly{side}"))


def _step(a: float, b: float, v: float) -> float:
    t = min(1.0, max(0.0, (v - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def _interp_curve(pts: list[tuple[float, float]], x: float) -> float:
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            t = (x - x0) / max(1e-9, x1 - x0)
            return y0 + (y1 - y0) * t
    return pts[-1][1]


def _belly_lift(y: float, z: float) -> float:
    """Smooth belly lift matching PD FM 30-30 & Monino 27 white (zero at cockpit/wing/tailplane)."""
    pts = [(-6.00, 0.074), (-5.10, 0.074), (-4.05, 0.065), (-3.55, 0.044), (-3.05, 0.040),
           (-2.60, 0.045), (-2.00, 0.034), (-0.85, 0.034), (-0.28, 0.000), (3.00, 0.000)]
    return _interp_curve(pts, y) * _step(0.22, -0.04, z)


def reshape_belly_and_cooler() -> None:
    """Lift overly deep ventral mid-belly oil cooler (-0.80 -> -0.713 m) and drooping rear belly."""
    z_top = -0.575
    z_scale = (-0.713 - z_top) / (-0.802 - z_top)
    # 1. Ventral oil cooler housing + exit flap islands in ExteriorStatic
    with world_bmesh(obj("ExteriorStatic")) as bm:
        for comp in islands(bm):
            vs = {v for f in comp for v in f.verts}
            ys = [v.co.y for v in vs]
            zs = [v.co.z for v in vs]
            xs = [abs(v.co.x) for v in vs]
            if min(ys) > -2.35 and max(ys) < -1.15 and max(xs) < 0.28 and min(zs) < -0.60:
                for v in vs:
                    if v.co.z < z_top:
                        v.co.z = z_top + (v.co.z - z_top) * z_scale
    # 2. Oil cooler honeycomb core & vanes in ExteriorHardware
    with world_bmesh(obj("ExteriorHardware")) as bm:
        for comp in islands(bm):
            vs = {v for f in comp for v in f.verts}
            ys = [v.co.y for v in vs]
            zs = [v.co.z for v in vs]
            xs = [abs(v.co.x) for v in vs]
            if min(ys) > -1.42 and max(ys) < -1.18 and max(xs) < 0.22 and min(zs) < -0.64:
                for v in vs:
                    if v.co.z < z_top:
                        v.co.z = z_top + (v.co.z - z_top) * z_scale
    # 3. Continuous rear belly lift across FuselageCenter, FuselageRear, and lower Fin keel
    for name in ("FuselageCenter", "FuselageRear", "Fin"):
        with world_bmesh(obj(name)) as bm:
            for v in bm.verts:
                v.co.z += _belly_lift(v.co.y, v.co.z)


def rebuild_tail_and_aerial() -> None:
    """FM 30-30 / Monino 27 white tail & ROADMAP L253 fixes:
    1. Sculpt Fin LE back onto FM 30-30 / Monino curve and cap Fin top at z=1.338 for horn balance.
    2. Build continuous watertight Rudder with top aerodynamic horn balance (z=1.344..1.500) AND
       lower rudder below tailplane (z=0.008..0.42), removing static aft Fin/FuselageRear/tailplane
       root overlap to eliminate the dark slit under the tailplane.
    3. Move Fin aerial post to upper fixed fin shoulder ahead of horn in white_trim + reconnect wire.
    """
    hinge_y = -5.093
    fin_cut_y = -5.086
    fin_top_z = 1.338
    horn_bot_z = 1.344  # 6 mm crisp clearance slit (< 10 mm SLIT in check_fin_tip.py)

    # Target Fin LE curve (z -> y) from FM 30-30 & Monino 27 white
    fin_le_target = [
        (0.71, -4.18), (0.74, -4.25), (0.82, -4.38), (0.92, -4.50),
        (1.05, -4.64), (1.155, -4.75), (1.25, -4.85), (1.338, -4.938), (1.42, -5.01),
    ]

    # 1. Reshape Fin LE, bisect sternpost at y=fin_cut_y and top at z=fin_top_z, and sample sternpost width
    fin_widths: list[tuple[float, float]] = []
    with world_bmesh(obj("Fin")) as bm:
        tag = bm.verts.layers.float.get("part_tag") or bm.verts.layers.float.new("part_tag")
        # Measure current Fin LE profile before warping
        z_bins: dict[int, float] = {}
        for v in bm.verts:
            if v.co.z > 0.70 and v.co.y > fin_cut_y:
                b = int(round(v.co.z * 25))
                z_bins[b] = max(z_bins.get(b, -6.0), v.co.y)
        old_le = sorted((b / 25.0, y) for b, y in z_bins.items())
        for v in bm.verts:
            if v.co.z > 0.58 and v.co.y > fin_cut_y:
                wz = _step(0.58, 0.92, v.co.z)
                y_old = max(fin_cut_y + 0.05, _interp_curve(old_le, max(0.71, v.co.z)))
                y_new = _interp_curve(fin_le_target, max(0.71, v.co.z))
                u = min(1.0, max(0.0, (v.co.y - fin_cut_y) / (y_old - fin_cut_y)))
                v.co.y = v.co.y + wz * (fin_cut_y + u * (y_new - fin_cut_y) - v.co.y)
        # Gentle Y-relaxation on interior fin-fillet transition verts to eliminate donor facet crease
        for _ in range(3):
            upd = {}
            for v in bm.verts:
                if 0.62 < v.co.z < 1.05 and v.co.y > fin_cut_y + 0.04 and not v.is_boundary:
                    nbrs = [e.other_vert(v).co.y for e in v.link_edges]
                    if nbrs:
                        upd[v] = 0.65 * v.co.y + 0.35 * (sum(nbrs) / len(nbrs))
            for v, ny in upd.items():
                v.co.y = ny
        # Bisect off everything aft of sternpost (including old static lower sternpost!)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                               plane_co=(0, fin_cut_y, 0), plane_no=(0, 1, 0), clear_inner=True)
        # Bisect off fin top above fin_top_z to clear rudder horn balance
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                               plane_co=(0, 0, fin_top_z), plane_no=(0, 0, -1), clear_inner=True)
        # Sample exact sternpost half-widths along y = fin_cut_y
        w_bins: dict[int, float] = {}
        for v in bm.verts:
            if abs(v.co.y - fin_cut_y) < 0.012:
                b = int(round(v.co.z * 25))
                w_bins[b] = max(w_bins.get(b, 0.0), abs(v.co.x))
        fin_widths = sorted((b / 25.0, w) for b, w in w_bins.items() if w > 0.005)
        # Cap sternpost and horizontal top boundary loops watertight
        stern_edges = [e for e in bm.edges if e.is_boundary
                       and abs(e.verts[0].co.y - fin_cut_y) < 0.004 and abs(e.verts[1].co.y - fin_cut_y) < 0.004]
        if len(stern_edges) >= 3:
            bmesh.ops.contextual_create(bm, geom=stern_edges)
        top_edges = [e for e in bm.edges if e.is_boundary
                     and abs(e.verts[0].co.z - fin_top_z) < 0.004 and abs(e.verts[1].co.z - fin_top_z) < 0.004]
        if len(top_edges) >= 3:
            bmesh.ops.contextual_create(bm, geom=top_edges)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        for v in bm.verts:
            v[tag] = 7.0  # tag 7 = Fin (integer scale; bake_buffers_and_ao divides by 10)
        for f in bm.faces:
            f.smooth = True
    me_f = obj("Fin").data
    if "custom_normal" in me_f.attributes:
        me_f.attributes.remove(me_f.attributes["custom_normal"])
    me_f.polygons.foreach_set("use_smooth", [True] * len(me_f.polygons))
    me_f.set_sharp_from_angle(angle=math.radians(38.0))

    # 2. Trim FuselageRear behind sternpost so zero static tailcone pokes through lower rudder
    keel_z = -0.015
    with world_bmesh(obj("FuselageRear")) as bm:
        tag = bm.verts.layers.float.get("part_tag") or bm.verts.layers.float.new("part_tag")
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                               plane_co=(0, fin_cut_y, 0), plane_no=(0, 1, 0), clear_inner=True)
        stern_vs = [v.co.z for v in bm.verts if abs(v.co.y - fin_cut_y) < 0.012]
        if stern_vs:
            keel_z = min(stern_vs)
        cap_e = [e for e in bm.edges if e.is_boundary
                 and abs(e.verts[0].co.y - fin_cut_y) < 0.004 and abs(e.verts[1].co.y - fin_cut_y) < 0.004]
        if len(cap_e) >= 3:
            bmesh.ops.contextual_create(bm, geom=cap_e)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        for v in bm.verts:
            v[tag] = 0.0
    me_fr = obj("FuselageRear").data
    if "custom_normal" in me_fr.attributes:
        me_fr.attributes.remove(me_fr.attributes["custom_normal"])
    me_fr.polygons.foreach_set("use_smooth", [True] * len(me_fr.polygons))
    me_fr.set_sharp_from_angle(angle=math.radians(38.0))

    # 3. Keep ExteriorStatic tailplane center fairing intact & watertight around the continuous rudder
    #    (no hole cut at |x|<0.08 so zero dark slit appears above or below the tailplane root!).
    with world_bmesh(obj("ExteriorStatic")) as bm:
        tag = bm.verts.layers.float.get("part_tag") or bm.verts.layers.float.new("part_tag")
        for v in bm.verts:
            if v.co.y < -4.0 and 0.30 < v.co.z < 0.50:
                v[tag] = 5.0  # tag 5 = Tailplane

    # 4. Build continuous watertight Rudder (z = keel_z..1.500: lower rudder below TP + mid + aerodynamic horn balance!)
    # Monino / FM 30-30 trailing-edge curve (z -> y_te)
    z0 = max(-0.025, min(0.004, keel_z))
    te_curve = [
        (z0, -5.175), (z0 + 0.015, -5.265), (0.030, -5.365), (0.055, -5.470), (0.080, -5.560),
        (0.115, -5.660), (0.165, -5.750), (0.210, -5.792), (0.280, -5.838), (0.380, -5.870),
        (0.490, -5.882), (0.600, -5.878), (0.720, -5.855), (0.840, -5.822), (0.950, -5.785),
        (1.035, -5.750), (1.100, -5.718), (1.150, -5.690), (1.205, -5.650), (1.255, -5.605),
        (1.300, -5.550), (1.344, -5.502), (1.390, -5.446), (1.430, -5.390),
        (1.455, -5.350), (1.478, -5.302), (1.492, -5.255), (1.498, -5.215), (1.500, -5.180),
    ]
    # Horn balance leading-edge curve above z = horn_bot_z (smooth convex continuation of Fin LE!)
    horn_le_curve = [
        (1.344, -4.948), (1.368, -4.970), (1.392, -4.994), (1.416, -5.020), (1.438, -5.046),
        (1.456, -5.068), (1.472, -5.092), (1.484, -5.116), (1.493, -5.140), (1.498, -5.162), (1.500, -5.180),
    ]

    def half_width(z: float) -> float:
        # Smooth sternpost half-thickness matching Fin up to z=1.34, tapering over rounded horn dome
        if z <= 1.344:
            if fin_widths:
                w = _interp_curve(fin_widths, z)
            else:
                w = 0.072 - 0.044 * max(0.0, (z - 0.42) / 0.92)
            # Gentle rounded lower keel taper near z0
            if z < z0 + 0.075:
                w = min(w, 0.015 + 0.032 * math.sqrt(max(0.0, (z - z0) / 0.075)))
            return max(0.014, min(0.073, w))
        t = min(1.0, max(0.0, (z - 1.344) / (1.500 - 1.344)))
        w0 = half_width(1.344)
        return max(0.004, w0 * math.sqrt(max(0.0, 1.0 - 0.96 * t * t)))

    def airfoil_ring(z: float, y_le: float, y_te: float, hw: float, n_side: int = 12,
                     te_half: float = 0.0035, nose_frac: float = 0.14) -> list[tuple[float, float, float]]:
        """Closed symmetric rudder cross-section (port LE -> TE -> stbd LE), strictly positive thickness."""
        chord = max(0.018, y_le - y_te)
        r_le = min(chord * 0.35, max(hw * 0.92, chord * nose_frac))
        pts_s = []
        for k in range(5):
            a = 0.5 * math.pi * k / 4.0
            y = (y_le - r_le) + r_le * math.cos(a)
            x = hw * math.sin(a)
            pts_s.append((x, y, z))
        y_max_t = y_le - r_le
        m = n_side - 4
        for k in range(1, m + 1):
            u = k / m
            y = y_max_t + (y_te - y_max_t) * u
            x = te_half + (hw - te_half) * (1.0 - u ** 1.35)
            pts_s.append((x, y, z))
        pts_p = [(-x, y, z) for x, y, z in reversed(pts_s[1:])]
        return pts_s + pts_p

    # Lower + main vertical rudder blade (z = z0..1.344, round hinge nose ahead of hinge_y)
    zs_main = [z0, z0 + 0.015, 0.030, 0.055, 0.080, 0.115, 0.165, 0.210, 0.280, 0.380, 0.490,
               0.600, 0.720, 0.840, 0.950, 1.035, 1.100, 1.150, 1.205, 1.255, 1.300, 1.344]
    rings_main = []
    for z in zs_main:
        hw = half_width(z)
        y_le = hinge_y + 0.88 * hw
        y_te = _interp_curve(te_curve, z)
        rings_main.append(airfoil_ring(z, y_le, y_te, hw, te_half=min(0.004, hw * 0.28)))

    # Upper aerodynamic horn balance (z = 1.344..1.500, seamless convex outer contour!)
    zs_horn = [1.344, 1.368, 1.392, 1.416, 1.438, 1.456, 1.472, 1.484, 1.493, 1.498, 1.500]
    rings_horn = []
    for i, z in enumerate(zs_horn):
        hw = half_width(z)
        y_le = _interp_curve(horn_le_curve, z)
        y_te = _interp_curve(te_curve, z)
        if i == len(zs_horn) - 1:
            # Tiny rounded crest cap ring (non-zero area so normals stay valid!)
            rings_horn.append(airfoil_ring(z, y_le + 0.006, y_te - 0.006, 0.003, te_half=0.0015, nose_frac=0.35))
        else:
            rings_horn.append(airfoil_ring(z, y_le, y_te, hw, te_half=min(0.0035, hw * 0.35), nose_frac=0.18))

    with world_bmesh(obj("Rudder")) as bm:
        bm.clear()
        tag = bm.verts.layers.float.new("part_tag")
        add_loft(bm, rings_main, closed=True, cap_start=True, cap_end=True)
        add_loft(bm, rings_horn, closed=True, cap_start=True, cap_end=True)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        for v in bm.verts:
            v[tag] = 2.0  # tag 2 = control surface -> is_rudder in build_la7_skin.py
        for f in bm.faces:
            f.smooth = True
    me_r = obj("Rudder").data
    me_r.polygons.foreach_set("use_smooth", [True] * len(me_r.polygons))
    me_r.set_sharp_from_angle(angle=math.radians(38.0))

    # 5. Move fin aerial post to upper fixed fin shoulder ahead of horn in white_trim + reconnect wire
    hw = obj("ExteriorHardware")
    white_mat = bpy.data.materials.get("white_trim") or make_material("white_trim", (0.86, 0.87, 0.85), metallic=0.04, roughness=0.42)
    if white_mat.name not in [m.name for m in hw.data.materials if m]:
        hw.data.materials.append(white_mat)
    white_idx = next(i for i, m in enumerate(hw.data.materials) if m and m.name == white_mat.name)
    dark_idx = next(i for i, m in enumerate(hw.data.materials) if m and m.name == "dark")
    with world_bmesh(hw) as bm:
        # Remove old low dark fin post and old wire (keep dorsal mast!)
        drop = []
        for comp in islands(bm):
            vs = [v.co for f in comp for v in f.verts]
            ymin, ymax = min(p.y for p in vs), max(p.y for p in vs)
            zmin, zmax = min(p.z for p in vs), max(p.z for p in vs)
            if (ymax < -4.70 and zmax > 1.20) or (ymin < -4.50 and ymax > -2.50 and zmin > 1.15):
                drop.extend(comp)
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        # Add stubby white aerial post on fixed fin shoulder ahead of horn (z=1.310 -> 1.510, within side_profile.toml)
        prev_post = set(bm.faces)
        add_tube(bm, [(0.0, -4.930, 1.310), (0.0, -4.922, 1.410), (0.0, -4.918, 1.510)], [0.0095, 0.0070, 0.0045], segs=10)
        post_faces = [f for f in bm.faces if f not in prev_post]
        for f in post_faces:
            f.material_index = white_idx
        # Reconnect taut aerial wire from straightened dorsal mast tip to white fin post tip
        prev_wire = set(bm.faces)
        add_tube(bm, [(0.0, -2.318, 1.292), (0.0, -4.919, 1.504)], 0.0022, segs=6)
        wire_faces = [f for f in bm.faces if f not in prev_wire]
        for f in wire_faces:
            f.material_index = dark_idx
        bmesh.ops.recalc_face_normals(bm, faces=post_faces + wire_faces)
    print(f"[la7] rebuilt tail horn + lower rudder + white aerial post (fin_widths={len(fin_widths)})")


def tail_doors() -> None:
    """A real bay behind two doors; before, four loose plates hung under a closed belly, also in flight."""
    drop_islands("ExteriorStatic", lambda lo, hi, m, n: n == 12 and lo.y > -4.80 and hi.y < -4.38 and max(abs(lo.x), abs(hi.x)) < .13)
    rear = obj("FuselageRear")
    z_at = skin_over(skin_tree([rear]), (-.11, .11, -4.95, -4.30), lambda x, y: False, (-.30, .14), .010, .25)
    cut_skin("FuselageRear", [TAIL_HOLE], lambda f: f.normal.z < -.25 and f.calc_center_median().z < .08 and -5.0 < f.calc_center_median().y < -4.2)
    skin = skin_tree([rear])
    a, b = open_ends(skin, z_at, -4.84, -4.42, lambda _: 0.0, 1)
    rows = rows_over(skin, z_at, [a + (b - a) * i / 6 for i in range(7)], (-.2, .2), lambda _: 0.0, 1, depth=.02)
    turned = [(y, lo, hi) for y, lo, hi in rows]
    bay = well_liner([(y, lo, hi) for y, lo, hi in turned], lambda y, x: z_at(x, y), lambda y, x: z_at(x, y) + .16)
    for v in bay.verts:  # the liner is built along x: turn it onto the fuselage axis
        v.co.x, v.co.y = v.co.y, v.co.x
    bmesh.ops.reverse_faces(bay, faces=bay.faces)
    merge_into("ExteriorHardware", [new_object("TailBay", bay, "wheel_well", smooth_deg=20)])
    shut, open_ = bmesh.new(), bmesh.new()
    for s in (-1, 1):
        half = panel([(y, lo, 0.0) if s < 0 else (y, 0.0, hi) for y, lo, hi in rows], z_at, 1, 2)
        append(shut, half)
        edge = max((v.co for v in half.verts), key=lambda c: s * c.x).copy()
        append(open_, half, Matrix.Translation(edge) @ Matrix.Rotation(math.radians(-s * 95), 4, "Y") @ Matrix.Translation(-edge))
        half.free()
    new_object("TailWheelDoors", open_, "airframe", obj("GearTail"), tag=6)
    stowed = empty_at("GearStowedTail", obj("GearTail").matrix_world.translation.copy(), None)
    new_object("TailWheelDoorsClosed", shut, "airframe", stowed, tag=6)


def main() -> None:
    args = parse_args()
    open_base("la7")
    reshape_belly_and_cooler()
    rebuild_tail_and_aerial()
    close_old_wells()
    folding_gear()
    tail_doors()
    apply_all_exterior_details()
    me = obj("ExteriorStatic").data
    if "custom_normal" in me.attributes:
        me.attributes.remove(me.attributes["custom_normal"])
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(35))
    finish("la7", args)


if __name__ == "__main__":
    main()
