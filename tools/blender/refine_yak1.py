"""Refine the Yak-1 from the frozen scene ``yak1_base.blend`` (spec 0120, findings Y1-1 to Y1-19).

Run as described in ``vvs_refine.py``. Every size below was measured on the drawings and photographs
named in the spec. Blender frame: +X starboard, +Y nose, +Z up, metres. Original Iron Skies artwork
on a CC BY 4.0 base mesh by manilov.ap (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import os
import os
import sys
from typing import Callable, Sequence

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vvs_refine import (  # noqa: E402
    add_ball, add_box, add_loft, add_tube, boundary_loops, finish, islands, new_object, obj, open_base, painted_objects, parse_args,
    set_tag_attribute, world_bmesh,
)
from yak1_canopy_shape import (  # noqa: E402
    CANOPY_ARMOUR_BOT_X, CANOPY_ARMOUR_BOT_Z, CANOPY_ARMOUR_TOP_X, CANOPY_ARMOUR_TOP_Z, CANOPY_CROWN_Z,
    CANOPY_HOOD_REAR_Y, CANOPY_REAR_CROWN_Z, CANOPY_REAR_END_Y, CANOPY_WS_BOW_Y, CANOPY_WS_FOOT_Y, REAR_WINDOW,
    canopy_arch_points, canopy_sill_z, quarter_pane, rear_surface,
)

FUSELAGE = ("FuselageFront", "FuselageCenter", "FuselageRear")


# --- small tools ------------------------------------------------------------------------------------

def pchip(table: Sequence[tuple[float, float]]) -> Callable[[float], float]:
    """Monotone cubic through (x, y) points; constant outside."""
    pts = sorted(table)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    n = len(xs)
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    m = [d[0]] + [0.0 if d[i - 1] * d[i] <= 0 else
                  (h[i - 1] + h[i]) * 3 / ((2 * h[i] + h[i - 1]) / d[i - 1] + (h[i] + 2 * h[i - 1]) / d[i])
                  for i in range(1, n - 1)] + [d[-1]]

    def f(x: float) -> float:
        if x <= xs[0]:
            return ys[0]
        if x >= xs[-1]:
            return ys[-1]
        i = next(k for k in range(n - 1) if x <= xs[k + 1])
        t = (x - xs[i]) / h[i]
        return ((1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * h[i] * m[i]
                + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * h[i] * m[i + 1])
    return f


def smooth(a: float, b: float, v: float) -> float:
    t = min(max((v - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def bvh_of(*names: str) -> BVHTree:
    bm = bmesh.new()
    for name in names:
        with world_bmesh(obj(name)) as src:
            vm = {v: bm.verts.new(v.co) for v in src.verts}
            for f in src.faces:
                bm.faces.new([vm[v] for v in f.verts])
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    return tree


def replace_mesh(name: str, bm: bmesh.types.BMesh, mat: str, tag: int | None = None, smooth_deg: float = 35.0) -> None:
    o = obj(name)
    tmp = new_object(name + "_new", bm, mat, tag=tag, smooth_deg=smooth_deg)
    tmp.data.transform(o.matrix_world.inverted())
    o.data = tmp.data
    bpy.data.objects.remove(tmp)


def merge_into(name: str, parts: list[bpy.types.Object]) -> None:
    target = obj(name)
    with bpy.context.temp_override(active_object=target, object=target, selected_objects=[target, *parts],
                                   selected_editable_objects=[target, *parts]):
        bpy.ops.object.join()


def drop_islands(name: str, pred: Callable[[Vector, Vector, str, int], bool]) -> int:
    """Delete whole islands picked by their bounds, material and face count."""
    o = obj(name)
    with world_bmesh(o) as bm:
        out = []
        for isl in islands(bm):
            co = [v.co for f in isl for v in f.verts]
            lo, hi = (Vector([fn(c[i] for c in co) for i in range(3)]) for fn in (min, max))
            if pred(lo, hi, o.data.materials[isl[0].material_index].name.split(".")[0], len(isl)):
                out += isl
        n = len(out)
        bmesh.ops.delete(bm, geom=out, context="FACES")
    return n


def orient(bm: bmesh.types.BMesh, faces, out: Callable[[Vector], Vector]) -> None:
    bm.normal_update()
    for f in faces:
        if f.normal.dot(out(f.calc_center_median())) < 0:
            f.normal_flip()


def add_strip(bm: bmesh.types.BMesh, left: Sequence[Vector], right: Sequence[Vector], centre: Vector,
              out: float, inn: float) -> None:
    """Flat bar between two edge lines: ``out`` proud of them (away from ``centre``), ``inn`` below."""
    rings = []
    for i, (a, b) in enumerate(zip(left, right)):
        j, k = max(i - 1, 0), min(i + 1, len(left) - 1)
        n = ((left[k] + right[k]) - (left[j] + right[j])).cross(b - a).normalized()
        if n.dot((a + b) / 2 - Vector((centre.x, (a.y + b.y) / 2 if centre.y is None else centre.y, centre.z))) < 0:
            n = -n
        rings.append([a + n * out, b + n * out, b - n * inn, a - n * inn])
    add_loft(bm, rings)


def cut_polygon(bm: bmesh.types.BMesh, poly: Sequence[tuple[float, float]], axes: tuple[int, int], near) -> int:
    """Remove the skin inside a convex polygon in the plane of ``axes``; ``near`` picks the faces to cut."""
    mid = Vector((0, 0, 0))
    mid[axes[0]], mid[axes[1]] = (sum(p[i] for p in poly) / len(poly) for i in (0, 1))
    planes = []
    for (ax, ay), (bx, by) in zip(poly, [*poly[1:], poly[0]]):
        n, co = Vector((0, 0, 0)), Vector((0, 0, 0))
        n[axes[0]], n[axes[1]] = by - ay, ax - bx
        co[axes[0]], co[axes[1]] = ax, ay
        n.normalize()
        planes.append((co, -n if (mid - co).dot(n) > 0 else n))
    for co, n in planes:
        faces = [f for f in bm.faces if near(f) and all((f.calc_center_median() - c).dot(m) < .12 for c, m in planes)]
        geom = list({v for f in faces for v in f.verts}) + list({e for f in faces for e in f.edges}) + faces
        bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=co, plane_no=n)
    drop = [f for f in bm.faces if near(f) and all((f.calc_center_median() - c).dot(n) < 0 for c, n in planes)]
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    return len(drop)


def warp(names: Sequence[str], fn: Callable[[Vector], Vector]) -> None:
    for name in names:
        with world_bmesh(obj(name)) as bm:
            for v in bm.verts:
                v.co = fn(v.co)


def clear_normals(names: Sequence[str], angle: float) -> None:
    """Shade from the shape itself: the transferred normals no longer fit."""
    for name in names:
        me = obj(name).data
        if "custom_normal" in me.attributes:
            me.attributes.remove(me.attributes["custom_normal"])
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        me.set_sharp_from_angle(angle=math.radians(angle))
        me.update()


# --- step 1: invented parts and tears ---------------------------------------------------------------

def remove_invented() -> None:
    """Y1-1, Y1-2, Y1-7, Y1-8, Y1-9, Y1-15, Y1-16, Y1-17, Y1-18: parts no photograph shows."""
    def hardware(lo: Vector, hi: Vector, mat: str, n: int) -> bool:
        plates = mat in ("exhaust_bore", "metal_strut") and hi.z < -.42 and hi.x < .5 and lo.x > -.5
        stubs = mat in ("dark", "hot_steel", "exhaust_bore") and .05 < lo.z and hi.z < .2 and .9 < lo.y < 2.3
        guns = .36 < lo.z and hi.z < .43 and lo.y > 1.6
        pitot = hi.x < -3.4 and lo.x > -3.6 and mat == "metal_strut"
        wires = mat == "dark" and lo.z > 1.3
        return plates or stubs or guns or pitot or wires or "_lens" in mat
    a = drop_islands("ExteriorHardware", hardware)

    def static(lo: Vector, hi: Vector, mat: str, n: int) -> bool:
        slivers = n == 6 and lo.y > 1.1 and hi.z < -.5
        doors = hi.y < -4.1 and lo.y > -4.8 and hi.z < -.2
        mast = lo.z > .7
        bath = max(-lo.x, hi.x) < .41 and lo.y > -2.1 and hi.y < -.6 and hi.z < -.57
        return slivers or doors or mast or bath
    b = drop_islands("ExteriorStatic", static)
    c = drop_islands("Rudder", lambda lo, hi, m, n: m == "tail_lens")
    rudder = obj("Rudder").data
    rudder.materials.pop(index=next(i for i, m in enumerate(rudder.materials) if m.name == "tail_lens"))
    d = sum(drop_islands(f"GearStrutMesh{s}", lambda lo, hi, m, n: n == 24 and hi.z - lo.z < .06 or m == "dark" and n == 38
                         or n == 10 and hi.z - lo.z < .02 and hi.x - lo.x > .08) for s in "LR")
    print(f"[yak1] removed faces: hardware {a}, static {b}, tail lamp {c}, bellows {d}")


def mirror_wing() -> None:
    """Y1-8: the port wing root of the donor is torn open; the starboard wing is sound, so mirror it."""
    with world_bmesh(obj("ExteriorStatic")) as bm:
        wings = [isl for isl in islands(bm) if len(isl) > 2500]
        port = min(wings, key=lambda isl: min(v.co.x for f in isl for v in f.verts))
        stbd = next(isl for isl in wings if isl is not port)
        tag = bm.verts.layers.float["part_tag"]
        vm = {v: bm.verts.new((-v.co.x, v.co.y, v.co.z)) for v in {v for f in stbd for v in f.verts}}
        for f in list(stbd):
            new = bm.faces.new([vm[v] for v in reversed(f.verts)])
            new.smooth, new.material_index = f.smooth, f.material_index
        for v, twin in vm.items():
            twin[tag] = v[tag]
        for e in {e for f in stbd for e in f.edges}:
            twin = bm.edges.get([vm[v] for v in e.verts])
            twin.smooth = e.smooth
        bmesh.ops.delete(bm, geom=port, context="FACES")


SHADING: dict[str, tuple[BVHTree, list, list]] = {}


def remember_shading(name: str, fn: Callable[[Vector], Vector]) -> None:
    """Keep the donor's smooth normals, carried through the warp ``fn``, for ``restore_shading``."""
    o = obj(name)
    me, mw = o.data, o.matrix_world
    verts = [mw @ v.co for v in me.vertices]
    polys, normals = [], []
    for poly in me.polygons:
        polys.append(tuple(poly.vertices))
        out = []
        for li, vi in zip(poly.loop_indices, poly.vertices):
            n = Vector(me.corner_normals[li].vector)
            a = n.orthogonal().normalized()
            b = n.cross(a)
            p = fn(verts[vi])
            out.append((fn(verts[vi] + a * 1e-3) - p).cross(fn(verts[vi] + b * 1e-3) - p).normalized())
        normals.append(out)
    new = [fn(v) for v in verts]
    SHADING[name] = (BVHTree.FromPolygons(new, polys), [[new[i] for i in q] for q in polys], normals)


def restore_shading(name: str, sharp: float) -> None:
    """Donor normals where its skin survived, normals from the shape on every new or moved part."""
    clear_normals((name,), sharp)
    tree, polys, normals = SHADING[name]
    me = obj(name).data
    result = [Vector(c.vector) for c in me.corner_normals]
    kept = 0
    for poly in me.polygons:
        for li, vi in zip(poly.loop_indices, poly.vertices):
            p = me.vertices[vi].co
            hit = tree.find_nearest(p.lerp(poly.center, .02), 1.5e-3)
            if hit[0] is None:
                continue
            w = poly_3d_calc(polys[hit[2]], hit[0])
            n = sum((q * k for q, k in zip(normals[hit[2]], w)), Vector()).normalized()
            if n.dot(poly.normal) > .8:
                result[li] = n
                kept += 1
    me.normals_split_custom_set(result)
    print(f"[yak1] shading {name}: {kept} of {len(result)} corners from the donor")


def flap_coves() -> None:
    """Y1-11: the flap cove shells were wound inside out."""
    with world_bmesh(obj("ExteriorStatic")) as bm:
        n = 0
        for isl in islands(bm):
            co = [v.co for f in isl for v in f.verts]
            xs, ys = [abs(c.x) for c in co], [c.y for c in co]
            if len(isl) == 75 and min(xs) > .55 and max(xs) < 2.53 and max(ys) < -.6:
                bmesh.ops.reverse_faces(bm, faces=isl)
                n += len(isl)
    print(f"[yak1] Y1-11 {n} cove faces turned")


# --- step 2: shape ----------------------------------------------------------------------------------

HALF_OLD = pchip([(2.6, .307), (2.5, .346), (2.4, .380), (2.3, .404), (2.2, .422), (2.0, .447), (1.8, .460), (1.5, .478), (1.2, .487),
                  (.6, .489), (0, .489), (-.6, .482), (-1.2, .464), (-1.5, .444), (-2, .409), (-2.5, .369), (-3, .329), (-3.5, .286), (-4, .228)])
HALF_NEW = pchip([(2.6, .307), (2.5, .343), (2.4, .366), (2.3, .381), (2.2, .391), (2.0, .408), (1.8, .418), (1.5, .427), (1.2, .431),
                  (.6, .431), (0, .430), (-.6, .427), (-1.2, .418), (-1.5, .407), (-2, .379), (-2.5, .347), (-3, .313), (-3.5, .278), (-4, .226)])
SPINE_OLD = pchip([(-1.28, .838), (-1.5, .815), (-2, .765), (-2.5, .707), (-3, .638), (-3.5, .568)])
SPINE_NEW = pchip([(-1.28, CANOPY_REAR_CROWN_Z), (-1.5, .771), (-2, .727), (-2.5, .676), (-3, .622), (-3.5, .568)])


def slim(p: Vector, outside: bool = False) -> Vector:
    """Y1-4: 0.86 m over the sides instead of 0.98 m. The canopy sill keeps its width; the wing root follows."""
    s, x = (1 if p.x >= 0 else -1), abs(p.x)
    old = HALF_OLD(p.y)
    k = 1 - (1 - HALF_NEW(p.y) / old) * (1 - smooth(.20, .47, p.z))
    if x <= old or not outside:
        x *= k
    else:
        x -= old * (1 - k) * (1 - smooth(old, 1.05, x))
    z = p.z
    if z > .5 and p.y < -1.2 and p.y > -3.5:
        z = .5 + (z - .5) * (SPINE_NEW(p.y) - .5) / (SPINE_OLD(p.y) - .5)
    return Vector((s * x, p.y, z))


# Fore-and-aft shift of the wing: trailing edge measured on drawings B and C, control hinges kept straight.
WING_LE = pchip([(.45, 1.27), (.8, 1.145), (1.2, 1.065), (1.6, .995), (2, .92), (2.5, .84), (3, .76), (3.5, .675), (4, .59), (4.5, .485), (4.8, .36), (5, .10)])
WING_TE = pchip([(.45, -1.75), (.8, -1.50), (1.2, -1.39), (1.6, -1.285), (2, -1.185), (2.5, -1.06), (3, -.925), (3.5, -.785), (4, -.635), (4.5, -.465), (4.8, -.27), (5, .02)])
WING_DTE = pchip([(.45, .246), (.8, .240), (1.2, .222), (1.6, .211), (2, .201), (2.5, .188), (3, .168), (3.5, .142), (4, .110), (4.5, .092), (4.8, .06), (5, 0)])


def hinge_line(x: float) -> tuple[float, float]:
    """Hinge axis y and its shift: straight over the flap and over the aileron."""
    if x <= 2.55:
        return -1.123 + (x - .56) * .2052, .178 - (max(x, .3) - .56) * (.178 - .134) / 1.99
    return -.715 + (x - 2.55) * .2496, max(0.0, .134 - (x - 2.55) * (.134 - .062) / 1.97)


def wing_shift(x: float, y: float) -> float:
    x = abs(x)
    y0 = WING_LE(x) - .28 * (WING_LE(x) - WING_TE(x))
    (yh, dh), yt, dt = hinge_line(x), WING_TE(x), WING_DTE(x)
    if x > 4.55:  # tip: no hinge, fade out with the chord
        return dt * smooth(y0, yt - .02, y) if y < y0 else 0.0
    if y >= y0:
        return 0.0
    if y >= yh:
        return dh * (y0 - y) / (y0 - yh)
    return dh + (dt - dh) * min((yh - y) / (yh - yt), 1.25)


STAB_LE = pchip([(.1, -3.80), (.4, -3.91), (.8, -4.065), (1.2, -4.225), (1.5, -4.355), (1.66, -4.55)])
STAB_TE = pchip([(.1, -5.21), (.4, -5.20), (.8, -5.12), (1.2, -5.025), (1.5, -4.905), (1.66, -4.70)])
STAB_HINGE, STAB_DH = -4.662, .165


def stab_shift(x: float, y: float) -> float:
    """Y1-6: tailplane 0.16 m further forward and 0.07 m shorter in chord."""
    x = abs(x)
    dle = .155 + .05 * smooth(.3, 1.5, x)
    dte = .245 - .045 * smooth(.4, 1.5, x)
    if y >= STAB_HINGE:
        return STAB_DH + (dle - STAB_DH) * min((y - STAB_HINGE) / (STAB_LE(x) - STAB_HINGE), 1.1)
    return STAB_DH + (dte - STAB_DH) * min((STAB_HINGE - y) / max(STAB_HINGE - STAB_TE(x), .05), 1.1)


def move_origin(name: str, to: Vector) -> None:
    """Move a mesh object's origin; its vertices and its children stay in place."""
    o = obj(name)
    d = to - o.matrix_world.translation
    kids = [(c, c.matrix_world.copy()) for c in o.children]
    m = o.matrix_world.copy()
    m.translation = to
    o.data.transform(Matrix.Translation(m.to_3x3().inverted() @ -d))
    o.matrix_world = m
    bpy.context.view_layer.update()
    for c, w in kids:
        c.matrix_world = w
    bpy.context.view_layer.update()


# --- fin and rudder crown (spec 0140) --------------------------------------------------------------
# Hinge axis in Blender frame (+Y nose, +Z up) matching FleetExteriorKinematicsModel.Wave3.cs
# ProfileYak1 rudderLeftOrSingle = H(0.0, 0.9866, -0.1629) -> dy/dz = +0.16511 through pivot (0, -4.710, 0.620).
RUDDER_PIVOT_Y, RUDDER_PIVOT_Z, RUDDER_HINGE_SLOPE = -4.710, 0.620, 0.1629 / 0.9866


def rudder_hinge_y(z: float) -> float:
    return RUDDER_PIVOT_Y + RUDDER_HINGE_SLOPE * (z - RUDDER_PIVOT_Z)


def tail_shape(p: Vector) -> Vector:
    """Stretch fin + rudder crown along the exact straight rudder hinge line (W1/W2 wartime broadsides)."""
    dz = 0.074 * smooth(0.82, 1.40, p.z)
    z1 = p.z + dz
    yh0, yh1 = rudder_hinge_y(p.z), rudder_hinge_y(z1)
    d = p.y - yh0
    if d >= 0.0:
        scale = 1.0 + 0.02 * smooth(1.15, 1.42, p.z)
    else:
        scale = 1.0 + 0.075 * smooth(0.24, 0.60, p.z) + 0.075 * smooth(0.60, 1.20, p.z)
    return Vector((p.x, yh1 + d * scale, z1))


def reshape() -> None:
    """Y1-4, Y1-5, Y1-6 + spec 0140 tail crown as continuous warps, so joints, coves and wheel wells stay together."""
    def wing(p: Vector) -> Vector:
        if p.y < -3.0:
            return Vector((p.x, p.y + stab_shift(p.x, p.y), p.z))
        return slim(Vector((p.x, p.y + wing_shift(p.x, p.y), p.z)), True)
    axes = {}
    for n, x0, x1, dz in (("FlapL", .572, 2.508, -.0704 / .9772), ("AileronL", 2.592, 4.508, -.1091 / .9644)):
        ends = []
        for x in (x0, x1):
            y, d = hinge_line(x)
            ends.append(Vector((-x, y + d, 0)))
        a = ends[0] - ends[1]
        a = Vector((a.x, a.y, a.x * dz)).normalized()
        axes[n] = (round(a.x, 4), round(a.z, 4), round(-a.y, 4))
    print("[yak1] hinge axes (game frame):", axes)
    surfaces = ("FlapL", "FlapR", "AileronL", "AileronR", "ElevatorL", "ElevatorR")
    origins = {n: obj(n).matrix_world.translation.copy() for n in surfaces}
    body = lambda p: widen_chin(slim(p))
    remember_shading("ExteriorStatic", wing)
    for n in FUSELAGE:
        remember_shading(n, body)
    warp(("ExteriorStatic", *surfaces), wing)
    for n, p in origins.items():
        move_origin(n, wing(p))
        print(f"[yak1] {n} pivot {tuple(round(c, 3) for c in p)} -> {tuple(round(c, 3) for c in obj(n).matrix_world.translation)}")
    warp(FUSELAGE, body)
    warp(("Fin", "Rudder"), tail_shape)
    # The wells follow the wing. Their struts and pipes are small: move each part whole.
    with world_bmesh(obj("ExteriorHardware")) as bm:
        for isl in islands(bm):
            vs = {v for f in isl for v in f.verts}
            c = sum((v.co for v in vs), Vector()) / len(vs)
            if c.z > -.2 and abs(c.x) < .5:
                continue
            if len(isl) in (4, 18, 22):
                for v in vs:
                    v.co = wing(v.co)
            else:
                d = wing(c) - c
                for v in vs:
                    v.co += d


# --- chin and belly coolers -------------------------------------------------------------------------

MOUTH = [(.216, -.315), (.217, -.395), (.209, -.450), (.193, -.500), (.166, -.546), (.130, -.584), (.088, -.609), (.045, -.622), (0, -.626)]


def chin_mouth() -> None:
    """Y1-1: crescent mouth: round lip, central bulge that carries the cowling line on, matrix deep inside."""
    skin = bvh_of("FuselageFront")
    low = [Vector((x, 0, z)) for x, z in MOUTH] + [Vector((-x, 0, z)) for x, z in reversed(MOUTH[:-1])]  # starboard to port

    def front(x: float, z: float) -> float:
        # The lip of the donor is ragged: take the skin just outside it and keep the rim even.
        hit = skin.ray_cast(Vector((x * 1.06, 4, z - .006)), Vector((0, -1, 0)), 3)[0]
        return hit.y if hit else 2.2
    ys = [front(p.x, p.z) for p in low]
    ys = [(a + b) / 2 for a, b in zip(ys, reversed(ys))]
    for _ in range(3):
        ys = [ys[0], *((ys[i - 1] + 2 * ys[i] + ys[i + 1]) / 4 for i in range(1, len(ys) - 1)), ys[-1]]
    ys = [max(y, 2.205) for y in ys]
    rim = [Vector((p.x, y, p.z)) for p, y in zip(low, ys)]
    def inward(i: int) -> Vector:
        a, b = low[max(i - 1, 0)], low[min(i + 1, len(low) - 1)]
        d = (b - a).normalized()
        return Vector((d.z, 0, -d.x)) if Vector((d.z, 0, -d.x)).dot(Vector((0, 0, -.45)) - low[i]) > 0 else Vector((-d.z, 0, d.x))

    def land(i: int, g: float) -> Vector:  # donor skin a little outside the mouth
        q = low[i] - inward(i) * g
        hit = skin.ray_cast(Vector((q.x, 4, q.z)), Vector((0, -1, 0)), 3)[0]
        if hit is None or hit.y < 2.02:
            hit = skin.ray_cast(Vector((q.x, 2.02, q.z)) - inward(i) * .15, inward(i), .4)[0]
        return hit
    with world_bmesh(obj("FuselageFront")) as bm:
        bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces], dist=1e-5, plane_co=(0, 2.05, 0), plane_no=(0, 1, 0))
        near = lambda f: f.calc_center_median().y > 2.05 and f.calc_center_median().z < -.29
        cut = cut_polygon(bm, [(p.x, p.z) for p in (low[i] - inward(i) * .030 for i in range(len(low)))], (0, 2), near)
        deep = [f for f in bm.faces if 1.6 < f.calc_center_median().y < 2.052 and f.calc_center_median().z > -.625
                and abs(f.calc_center_median().x) < .15 and f.calc_center_median().z < -.38]
        bmesh.ops.delete(bm, geom=deep, context="FACES")  # rest of the donor's shallow duct

    bm = bmesh.new()
    rings = []
    ends = [land(i, .042) for i in range(len(low))]
    for t in (1, .75, .5, .25):
        row = []
        for i, e in enumerate(ends):
            d = inward(i)
            b = (rim[i] - d * .005).lerp(e, t)
            hit = skin.ray_cast(b - d * .10, d, .13)[0]
            row.append((b.lerp(hit, .7) if hit and t < 1 and (hit - b).length < .03 else b) - d * (.0005 if t == 1 else .003))
        rings.append(row)
    prof = [(-.006, -.006), (-.001, .005), (.005, .008), (.011, .004), (.014, -.006), (.016, -.030), (.018, -.12), (.022, -.24), (.026, -.36)]
    rings += [[rim[i] + inward(i) * g + Vector((0, dy, 0)) for i in range(len(rim))] for g, dy in prof]
    faces = add_loft(bm, rings, closed=False)
    m = len(rim) - 1
    bm.normal_update()
    for i, f in enumerate(faces):
        k, d = i // m, inward(i % m)
        if f.normal.dot(-d if k < 5 else Vector((0, 1, 0)) if k < 7 else d) < 0:
            f.normal_flip()
    # Bulge: from the cowling above the mouth down and back into it.
    us = [i / 8 - 1 for i in range(17)]
    top = [skin.ray_cast(Vector((u * .262, 4, -.306)), Vector((0, -1, 0)), 3)[0] for u in us]
    rows = []
    for t, back in ((0, 0), (.25, 0), (.5, 0), (.75, 0), (.92, 0), (1, .03), (1, .12), (1, .26)):
        row = []
        for u, p in zip(us, top):
            drop = max(.504 - .160 * abs(u) ** 1.9 - .306, 0)
            y1 = 2.150
            row.append(Vector((p.x, p.y + (y1 - p.y) * t - back, p.z - drop * math.sin(math.pi / 2 * t) ** 1.15 + (.004 if t == 0 else 0))))
        rows.append(row)
    orient(bm, add_loft(bm, rows, closed=False), lambda c: Vector((0, .6, -1)))
    merge_into("FuselageFront", [new_object("ChinMouth", bm, "airframe", tag=0, smooth_deg=50)])

    core, y = bmesh.new(), 1.95
    f = core.faces.new([core.verts.new(Vector((p.x, y, p.z)) + inward(i) * .022) for i, p in enumerate(low)])
    orient(core, [f], lambda c: Vector((0, 1, 0)))
    bmesh.ops.triangulate(core, faces=core.faces)
    fins = bmesh.new()
    for a in (-50, -25, 0, 25, 50):  # guide plates seen in photographs 15 and 19
        d = Vector((math.sin(math.radians(a)), 0, -math.cos(math.radians(a))))
        add_box(fins, Vector((0, 2.02, -.42)) + d * .145, (.005, .12, .075), Matrix.Rotation(math.radians(-a), 3, "Y"))
    merge_into("ExteriorHardware", [new_object("OilCoolerMatrix", core, "exhaust_bore", smooth_deg=None),
                                    new_object("OilCoolerPlates", fins, "wheel_well_rib", smooth_deg=30)])
    print(f"[yak1] Y1-1 {cut} faces cut, rim y {min(ys):.3f}..{max(ys):.3f}")


def widen_chin(p: Vector) -> Vector:
    w = smooth(1.50, 2.08, p.y) * (1 - smooth(2.26, 2.50, p.y)) * (1 - smooth(-.52, -.22, p.z))
    # Smoothly fill lower nose chin transition ahead of oil-cooler mouth, fading to 0 at spinner rim (y=2.654).
    t_nose = smooth(2.30, 2.48, p.y) * (1 - smooth(2.615, 2.652, p.y)) * (1 - smooth(-.20, .02, p.z))
    return Vector((p.x * (1 + .24 * w), p.y, p.z - .030 * w * smooth(-.50, -.60, p.z) - .072 * t_nose))


BATH_HINGE_Y = -1.44
BATH_Z = pchip([(-.70, -.842), (-.85, -.882), (-1.05, -.904), (-1.22, -.898), (-1.44, -.854), (-1.72, -.768)])
BATH_W = pchip([(-.64, .385), (-.80, .392), (-1.1, .386), (-1.44, .356), (-1.72, .318)])
BATH_TOP = -.56


def bath_ring(y: float, inset: float = 0.0, rake: float = 0.0, lo: float | None = None, hi: float | None = None) -> list[Vector]:
    """Open U, port to starboard, ends inside the belly. ``lo``/``hi`` clip it at a height above the bottom."""
    w, zb = BATH_W(y) - inset, BATH_Z(y) + inset
    rx, rz = .185 - inset * .5, .150 - inset * .6
    half = [(w - .012, BATH_TOP), (w - .003, (BATH_TOP + zb + rz) / 2)]
    half += [(w - rx + rx * math.cos(t), zb + rz - rz * math.sin(t)) for t in (math.pi / 2 * i / 7 for i in range(8))]
    half += [((w - rx) * .5, zb), (0.0, zb)]
    if lo is not None or hi is not None:
        a, b = zb + (lo if lo is not None else -1), zb + (hi if hi is not None else 9)
        out = []
        for (x0, z0), (x1, z1) in zip(half, half[1:]):
            for z in (b, a):
                if z0 > z > z1:
                    out.append((x0 + (x1 - x0) * (z0 - z) / (z0 - z1), z))
            if a <= z1 <= b:
                out.append((x1, z1))
        if hi is None:
            out.insert(0, half[0])
        ln = [0.0]
        for p, q in zip(out, out[1:]):
            ln.append(ln[-1] + math.dist(p, q))
        half = []
        for i in range(11):
            t = ln[-1] * i / 10
            k = next(j for j in range(1, len(ln)) if t <= ln[j] + 1e-9)
            f = (t - ln[k - 1]) / max(ln[k] - ln[k - 1], 1e-9)
            half.append(tuple(out[k - 1][j] + f * (out[k][j] - out[k - 1][j]) for j in (0, 1)))
    pt = lambda x, z: Vector((x, y - rake * max(-.66 - z, 0), z))
    if lo is not None:
        return [pt(x, z) for x, z in half]
    return [pt(-x, z) for x, z in half] + [pt(x, z) for x, z in reversed(half[:-1])]


def radiator() -> None:
    """Y1-2: open bath, 0.07 m shallower and 0.32 m shorter; matrix 0.35 m inside; flap closes at y -1.72."""
    axis = lambda c: Vector((c.x, 0, min(c.z + .60, 0)))
    bm = bmesh.new()
    lip = [(-.705, 0), (-.694, .004), (-.687, .013), (-.687, .024), (-.695, .034), (-.715, .040), (-.80, .043), (-.95, .045), (-1.10, .045)]
    outer = [BATH_HINGE_Y, -1.32, -1.20, -1.08, -.97, -.87, -.79, -.74]
    shell = add_loft(bm, [bath_ring(y, 0, .25) for y in outer] + [bath_ring(y, i, .25) for y, i in lip[:4]], closed=False)
    orient(bm, shell, axis)
    duct = add_loft(bm, [bath_ring(y, i, .25) for y, i in lip[3:]], closed=False)
    orient(bm, duct, lambda c: -axis(c))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    aft = (BATH_HINGE_Y, -1.51, -1.58, -1.65, -1.72)
    flap_h = .085
    for s in (-1, 1):  # fixed cheeks beside the flap
        faces = add_loft(bm, [[Vector((s * p.x, p.y, p.z)) for p in bath_ring(y, 0, lo=flap_h + .004)] for y in aft], closed=False)
        orient(bm, faces, axis)
        faces = add_loft(bm, [[Vector((s * p.x, p.y, p.z)) for p in bath_ring(y, .010, lo=flap_h - .006)] for y in aft], closed=False)
        orient(bm, faces, lambda c: -axis(c))
    merge_into("ExteriorStatic", [new_object("RadiatorBath", bm, "airframe", tag=1, smooth_deg=50)])

    core = bmesh.new()
    for y, face in ((-1.05, 1), (BATH_HINGE_Y + .06, -1)):
        f = core.faces.new([core.verts.new(p) for p in bath_ring(y, .030)])
        orient(core, [f], lambda c, face=face: Vector((0, face, 0)))
    bmesh.ops.triangulate(core, faces=core.faces)
    parts = [new_object("RadiatorMatrix", core, "exhaust_bore", smooth_deg=None)]
    fins = bmesh.new()
    for i in range(-3, 4):
        add_box(fins, (i * .085, -1.02, -.760), (.005, .05, .175 if abs(i) == 3 else .20))
    parts.append(new_object("RadiatorBars", fins, "wheel_well_rib", smooth_deg=30))
    merge_into("ExteriorHardware", parts)

    flap = bmesh.new()
    skin = add_loft(flap, [bath_ring(y, 0, hi=flap_h) for y in (BATH_HINGE_Y - .004, *aft[1:])], closed=False)
    orient(flap, skin, axis)
    back = add_loft(flap, [bath_ring(y, .010, hi=flap_h) for y in (BATH_HINGE_Y - .004, *aft[1:])], closed=False)
    orient(flap, back, lambda c: -axis(c))
    move_origin("RadiatorFlap", Vector((0, BATH_HINGE_Y, BATH_Z(BATH_HINGE_Y) + .005)))
    replace_mesh("RadiatorFlap", flap, "airframe", tag=6, smooth_deg=50)


# --- wing root ----------------------------------------------------------------------------------------

INTAKE_X, INTAKE_Z, INTAKE_RX, INTAKE_RZ = .385, -.575, .062, .040


def leading_edge(bvh: BVHTree, x: float, z: float) -> float:
    hit = bvh.ray_cast(Vector((x, 4, z)), Vector((0, -1, 0)), 8)[0]
    return hit.y if hit else -9.0


def wing_root_intakes() -> None:
    """Y1-8: close the torn leading edge and set a clean oval mouth in it."""
    n = 24
    with world_bmesh(obj("ExteriorStatic")) as bm:
        filled = 0
        for loop in boundary_loops(bm):
            co = [v.co for v in loop]
            if len(loop) < 40 and min(c.y for c in co) > 1.0 and max(c.z for c in co) < -.4:
                es = list({e for v in loop for e in v.link_edges if e.is_boundary})
                got = [f for f in bmesh.ops.triangle_fill(bm, edges=es, use_beauty=True)["geom"] if isinstance(f, bmesh.types.BMFace)]
                orient(bm, got, lambda c: Vector((0, 1, -.4)))
                filled += len(got)
    bvh = bvh_of("ExteriorStatic")
    xs = [INTAKE_X + INTAKE_RX * 1.25 * (i / 6 - 1) for i in range(13)]
    for s in (-1, 1):
        rows = {round(z, 3): pchip([(x, leading_edge(bvh, s * x, z)) for x in xs]) for z in (INTAKE_Z + INTAKE_RZ * (i / 3 - 1) * 1.05 for i in range(7))}
        keys = sorted(rows)

        def at(x: float, z: float) -> float:
            z = min(max(z, keys[0]), keys[-1])
            i = min(max(sum(k <= z for k in keys) - 1, 0), len(keys) - 2)
            t = (z - keys[i]) / (keys[i + 1] - keys[i])
            return rows[keys[i]](x) * (1 - t) + rows[keys[i + 1]](x) * t

        def ring(g: float, dy: float) -> list[Vector]:
            out = []
            for i in range(n):
                t = math.tau * (i + .5) / n
                x, z = INTAKE_X + (INTAKE_RX + g) * math.cos(t), INTAKE_Z + (INTAKE_RZ + g) * math.sin(t)
                out.append(Vector((s * x, at(x, z) + dy, z)))
            return out
        with world_bmesh(obj("ExteriorStatic")) as bm:
            poly = [(p.x, p.z) for p in ring(-.004, 0)]
            cut = cut_polygon(bm, poly, (0, 2), lambda f: f.calc_center_median().y > .95 and f.calc_center_median().x * s > .2 and f.normal.y > -.2)
        bm = bmesh.new()
        prof = [(.005, -.012), (.004, .001), (.000, .006), (-.006, .005), (-.010, -.004), (-.012, -.03), (-.014, -.16)]
        faces = add_loft(bm, [ring(g, dy) for g, dy in prof], cap_start=False, cap_end=False)
        bm.normal_update()
        for i, f in enumerate(faces):
            c = f.calc_center_median()
            radial = Vector((c.x - s * INTAKE_X, 0, c.z - INTAKE_Z)).normalized()
            band = i // n
            if f.normal.dot(radial if band == 0 else Vector((0, 1, 0)) if band < 3 else -radial) < 0:
                f.normal_flip()
        merge_into("ExteriorStatic", [new_object("RootIntake", bm, "airframe", tag=1, smooth_deg=60)])
        core = bmesh.new()
        f = core.faces.new([core.verts.new(p) for p in ring(-.012, -.13)])
        orient(core, [f], lambda c: Vector((0, 1, 0)))
        bmesh.ops.triangulate(core, faces=core.faces)
        merge_into("ExteriorHardware", [new_object("RootIntakeDark", core, "exhaust_bore", smooth_deg=None)])
        print(f"[yak1] Y1-8 side {s}: {cut} faces cut, {filled} filled")


# --- canopy ---------------------------------------------------------------------------------------------

AXIS = Vector((0, -.5, .52))
SKIRT_Z = (.385, .410, .435, .458, .480)


def up_section(sec: Sequence[Vector], side: int, dist: float) -> Vector:
    pts = sec if side < 0 else sec[::-1]
    for a, b in zip(pts, pts[1:]):
        step = (b - a).length
        if dist <= step:
            return a.lerp(b, dist / max(step, 1e-9))
        dist -= step
    return pts[-1]


def arch_strip(bm: bmesh.types.BMesh, y0: float, y1: float, out: float = .0045, inn: float = .006) -> None:
    a, b = canopy_arch_points(y0, 25), canopy_arch_points(y1, 25)
    add_strip(bm, a, b, Vector((0, (y0 + y1) / 2, .55)), out, inn)


def grid(rings: Sequence[Sequence[Vector]], ref: Vector) -> bmesh.types.BMesh:
    bm = bmesh.new()
    faces = add_loft(bm, rings, closed=False)
    orient(bm, faces, lambda c: Vector((c.x, 0, c.z - ref.z)) + Vector((0, .3 if c.y > 0 else 0, 0)))
    return bm


def canopy() -> None:
    """Y1-3, Y1-10: framed windscreen, hood framed at its ends, solid rear roof with a D window per side."""
    ref = Vector((0, -.30, .42))
    bl, br = (Vector((s * CANOPY_ARMOUR_BOT_X, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z)) for s in (-1, 1))
    tl, tr = (Vector((s * CANOPY_ARMOUR_TOP_X, CANOPY_WS_BOW_Y, CANOPY_ARMOUR_TOP_Z)) for s in (-1, 1))
    glass = bmesh.new()
    f = glass.faces.new([glass.verts.new(p) for p in (bl, br, tr, tl)])
    orient(glass, [f], lambda c: Vector((0, 1, 1)))
    for s in (-1, 1):
        q = add_loft(glass, [[quarter_pane(s, h / 6, v / 8) for v in range(9)] for h in range(7)], closed=False)
        orient(glass, q, lambda c: Vector((c.x, .3, .2)))
    replace_mesh("Canopy", glass, "glass", smooth_deg=30)

    hood_ys = [CANOPY_WS_BOW_Y + (CANOPY_HOOD_REAR_Y - CANOPY_WS_BOW_Y) * k / 10 for k in range(11)]
    replace_mesh("CanopyHoodGlass", grid([canopy_arch_points(y, 25) for y in hood_ys[::2]], AXIS), "glass", smooth_deg=180)

    up = (tl + tr - bl - br).normalized()
    bm = bmesh.new()
    add_strip(bm, [bl - up * .012, br - up * .012], [bl + up * .022, br + up * .022], ref, .004, .008)
    add_strip(bm, [tl - up * .026, tr - up * .026], [tl + up * .002, tr + up * .002], ref, .004, .008)
    tvs = [i / 8 for i in range(9)]
    for s, b, t in ((-1, bl, tl), (1, br, tr)):
        edge = [b.lerp(t, v) for v in tvs]
        flat = [e + Vector((-s * .016, 0, 0)) for e in edge]
        side = [e + (q - e).normalized() * min(.016, (q - e).length) for e, q in zip(edge, (quarter_pane(s, .10, v) for v in tvs))]
        add_strip(bm, flat, edge, ref, .005, .008)
        add_strip(bm, edge, side, ref, .005, .008)
        bow = [quarter_pane(s, 1.0, v) for v in tvs]
        fwd = [a + (q - a).normalized() * min(.026, (q - a).length) for a, q in zip(bow, (quarter_pane(s, .70, v) for v in tvs))]
        add_strip(bm, bow, fwd, ref, .005, .008)
        ths = [i / 8 for i in range(9)]
        add_strip(bm, [quarter_pane(s, h, 0) + Vector((s * .005, 0, -.020)) for h in ths], [quarter_pane(s, h, .10) for h in ths], ref, .004, .008)
    # Fairing from the foot of the glass to the cowling, all the way round the front.
    cowl = bvh_of(*FUSELAGE)
    path = [quarter_pane(-1, h, 0) for h in (1, .9, .75, .6, .45, .3, .15, 0)]
    path += [Vector((x, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z)) for x in (-.11, -.055, 0, .055, .11)] + [Vector((-p.x, p.y, p.z)) for p in reversed(path)]
    rows = []
    for i, p in enumerate(path):
        t = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
        n = Vector((-t.y, t.x, 0)).normalized()
        q = p + n * .045
        hit = cowl.ray_cast(q + Vector((0, 0, .12)) + n * .04, Vector((-n.x * .5, -n.y * .5, -1)).normalized(), .5)[0]
        low = hit if hit and (hit - p).length < .11 else p + n * .035 - Vector((0, 0, .03))
        high = p + n * .005 + Vector((0, 0, .012))
        rows.append([high, high.lerp(low, .4) + Vector((0, 0, .001)), low + n * .004 - Vector((0, 0, .003))])
    orient(bm, add_loft(bm, rows, closed=False), lambda c: Vector((c.x, max(c.y, 0), .6)))
    replace_mesh("WindscreenFrame", bm, "airframe", 4)

    bm = bmesh.new()
    arch_strip(bm, CANOPY_WS_BOW_Y - .004, CANOPY_WS_BOW_Y - .040, .006)
    arch_strip(bm, CANOPY_HOOD_REAR_Y + .040, CANOPY_HOOD_REAR_Y + .004, .006)
    for s in (-1, 1):  # bottom rail
        low, high = [], []
        for y in hood_ys:
            y = min(max(y, CANOPY_HOOD_REAR_Y + .006), CANOPY_WS_BOW_Y - .006)
            sec = canopy_arch_points(y, 31)
            low.append(up_section(sec, s, 0) + Vector((s * .003, 0, -.022)))
            high.append(up_section(sec, s, .026))
        add_strip(bm, low, high, AXIS, .005, .006)
    replace_mesh("CanopyHoodFrame", bm, "airframe", 4)

    # Rear part: the roof is skin. The window is cut out of it and gets a raised rim.
    for name in FUSELAGE[1:]:  # loose collars of the old cage
        drop_islands(name, lambda lo, hi, m, n: hi.y - lo.y < .06 and hi.z > .75 and lo.z > .45)
    drop_islands("FuselageFront", lambda lo, hi, m, n: n in (6, 32) and lo.z > .44 and hi.z < .57)
    with world_bmesh(obj("FuselageCenter")) as bm:  # sill plates that stood out of the skin beside the rear part
        plates = [f for isl in islands(bm) if len(isl) == 19 for f in isl if f.calc_center_median().y < CANOPY_HOOD_REAR_Y - .02]
        bmesh.ops.delete(bm, geom=plates, context="FACES")
    hull = bvh_of(*FUSELAGE)
    end_y = CANOPY_REAR_END_Y - .095

    def skirt(y: float, s: int, sill: Vector) -> list[Vector]:
        """From the hull up to the sill, never inside the hull: this closes the open corners of Y1-10."""
        hits = [hull.ray_cast(Vector((s, y, z)), Vector((-s, 0, 0)), 1)[0] for z in SKIRT_Z]
        x0, x1, off = abs(hits[0].x), abs(sill.x), .001 if y < end_y + 1e-3 else .002
        out = []
        for z, hit in zip(SKIRT_Z, hits):
            x = x1 + (x0 - x1) * math.sin(math.pi / 2 * (sill.z - z) / (sill.z - SKIRT_Z[0]))
            h = abs(hit.x) if hit and abs(hit.x) > x1 + .01 else 0
            out.append(Vector((s * (h if h and y < end_y + 1e-3 else max(x, h)) + s * off, y, z)))
        return out

    def ring(y: float, n: int) -> list[Vector]:
        sec = [Vector((p.x, y, p.z)) for p in canopy_arch_points(max(y, CANOPY_REAR_END_Y), n)]
        w = smooth(-1.18, end_y, y)
        if w > 0:
            c = Vector((0, end_y, .40))
            out = []
            for p in sec:
                d = (Vector((p.x, end_y, p.z)) - c).normalized()
                hit = hull.ray_cast(c + d * .9, -d, .85)[0]
                q = hit + d * (.002 if w < 1 else .001)
                r = p.lerp(Vector((q.x, y, q.z)), w)
                if y < -1.18:  # never under the front edge of the rear fuselage
                    e = Vector((0, min(y, -1.303), .40))
                    k = (Vector((r.x, e.y, r.z)) - e).normalized()
                    top = hull.ray_cast(e + k * .9, -k, .85)[0]
                    if top and (top - e).length + .002 > (Vector((r.x, e.y, r.z)) - e).length:
                        r = r.lerp(Vector((top.x, y, top.z)) + k * .002, smooth(-1.18, -1.284, y))
                out.append(r)
            sec = out
        return [*skirt(y, -1, sec[0]), *sec, *reversed(skirt(y, 1, sec[-1]))]
    ys = [-.782, -.80, -.86, -.93, -1.0, -1.07, -1.13, -1.18, -1.22, -1.26, -1.285, -1.302, -1.34, end_y]
    rings = [ring(y, 23) for y in ys]
    roof = grid(rings, AXIS)
    cuts = 0
    for s in (-1, 1):
        cuts += cut_polygon(roof, REAR_WINDOW, (1, 2), lambda f, s=s: f.calc_center_median().x * s > .10)
    # The inside of the roof is seen through the windows.
    inner = grid([canopy_arch_points(y, 15) for y in (-.79, -.90, -1.02, -1.12, -1.18)], AXIS)
    for s in (-1, 1):
        cut_polygon(inner, REAR_WINDOW, (1, 2), lambda f, s=s: f.calc_center_median().x * s > .10)
    bmesh.ops.reverse_faces(inner, faces=inner.faces)
    for v in inner.verts:
        d = Vector((v.co.x, 0, v.co.z - .45)).normalized()
        v.co -= d * .006
    cx, cz = (sum(p[i] for p in REAR_WINDOW) / len(REAR_WINDOW) for i in (0, 1))
    panes = bmesh.new()
    for s in (-1, 1):
        def on(y: float, z: float, off: float) -> Vector:
            p = rear_surface(y, z, s)
            q = rear_surface(y, z + .004, s)
            n = Vector((0, 1, 0)).cross(q - p).normalized()
            return p + (n if n.x * s > 0 else -n) * off

        def scaled(k: float) -> list[tuple[float, float]]:
            out = []
            for y, z in REAR_WINDOW:
                d = Vector((y - cx, z - cz))
                out.append((y + d.x / d.length * k, z + d.y / d.length * k))
            return out
        loops = [[on(y, z, o) for y, z in scaled(k)] for k, o in ((.020, .0005), (.018, .005), (-.003, .005), (-.004, -.006))]
        faces = []
        vs = [[roof.verts.new(p) for p in ring] for ring in loops]
        m = len(REAR_WINDOW)
        for a, b in zip(vs, vs[1:]):
            for i in range(m):
                faces.append(roof.faces.new((a[i], a[(i + 1) % m], b[(i + 1) % m], b[i])))
        mid = on(cx, cz, 0)
        roof.normal_update()
        for i, f in enumerate(faces):
            want = Vector((s, 0, .4)) if i // m < 2 else (mid - f.calc_center_median())
            if f.normal.dot(want) < 0:
                f.normal_flip()
        # Glass: a fan of quads between the outline and its centre line, on the roof's own curve.
        half = [scaled(-.002)[i] for i in range(m)]
        c = panes.verts.new(on(cx, cz, -.002))
        mids = [panes.verts.new(on(cx + (y - cx) * .55, cz + (z - cz) * .55, -.002)) for y, z in half]
        rim = [panes.verts.new(on(y, z, -.002)) for y, z in half]
        fs = []
        for i in range(m):
            j = (i + 1) % m
            fs += [panes.faces.new((mids[i], mids[j], rim[j], rim[i])), panes.faces.new((c, mids[j], mids[i]))]
        orient(panes, fs, lambda c, s=s: Vector((s, 0, .4)))
    arch_strip(roof, CANOPY_HOOD_REAR_Y - .002, CANOPY_HOOD_REAR_Y - .024, .004, .008)
    replace_mesh("RearCanopyFrame", roof, "airframe", 4, 40)
    replace_mesh("RearCanopyGlass", panes, "glass", None, 180)
    new_object("RearRoofInside", inner, "interior", obj("Canopy"), smooth_deg=40)
    with world_bmesh(obj("CanopyFrameLegacy")) as bm:  # fairing block behind the headrest: below the lowered roof
        for v in bm.verts:
            if v.co.y < -.79 and v.co.z > .5:
                v.co.z = .5 + (v.co.z - .5) * .62
    print(f"[yak1] Y1-3 windows: {cuts} roof faces removed")


# --- step 3: details --------------------------------------------------------------------------------------

EXHAUST_Z = .157
# exit y, front y, half-height, half-depth (drawing A; short, long, long, short)
OUTLETS = ((2.052, 2.165, .024, .026), (1.674, 1.890, .026, .032), (1.331, 1.540, .026, .032), (1.114, 1.225, .024, .026))


def exhausts() -> None:
    """Y1-9: four flattened outlets per side, each through its own opening in the cowling."""
    skin = bvh_of("FuselageFront")
    pipes, bores, rims = bmesh.new(), bmesh.new(), bmesh.new()

    def side_x(s: int, y: float, z: float) -> float:
        return abs(skin.ray_cast(Vector((s * 1.2, y, z)), Vector((-s, 0, 0)), 1.2)[0].x)
    for s in (-1, 1):
        for y_exit, y_front, hh, hd in OUTLETS:
            steps = 6
            path = []
            for i in range(steps):
                t = i / (steps - 1)
                y = y_front + (y_exit - y_front) * t
                path.append(Vector((s * (side_x(s, y, EXHAUST_Z) - .034 + .078 * t ** 1.1), y, EXHAUST_Z - .012 * t)))
            rings = []
            for i, p in enumerate(path):
                d = (path[min(i + 1, steps - 1)] - path[max(i - 1, 0)]).normalized()
                side = Vector((0, 0, 1)).cross(d).normalized()
                g = .60 + .40 * smooth(0, .5, i / (steps - 1))
                rings.append([p + side * hd * g * math.copysign(abs(math.cos(a)) ** .8, math.cos(a))
                              + Vector((0, 0, 1)) * hh * g * math.copysign(abs(math.sin(a)) ** .8, math.sin(a))
                              for a in (math.tau * j / 12 for j in range(12))])
            last, d, c = rings[-1], (path[-1] - path[-2]).normalized(), path[-1]
            collar = [[c + (q - c) * k + d * o for q in last] for k, o in ((1.0, .0), (.86, .0), (.82, -.05))]
            add_loft(pipes, [*rings[:-1], *collar], cap_end=False)
            f = bores.faces.new([bores.verts.new(c + (q - c) * .83 + d * -.045) for q in last])
            orient(bores, [f], lambda _c, d=d: d)
            # pressed rim round the opening
            yc, hl, hz = y_exit + .43 * (y_front - y_exit), .43 * (y_front - y_exit) + .016, hh + .010
            outline = []
            for k in range(20):
                a = math.tau * k / 20
                outline.append((max(hl - hz, 0) * math.copysign(1, math.cos(a)), hz * math.cos(a), hz * math.sin(a)))
            on = lambda k, off, g: Vector((s * (side_x(s, yc + outline[k][0] + outline[k][1] * g, EXHAUST_Z - .004 + outline[k][2] * g) + off),
                                           yc + outline[k][0] + outline[k][1] * g, EXHAUST_Z - .004 + outline[k][2] * g))
            add_loft(rims, [[on(k % 20, -.004, 1.0), on(k % 20, .004, 1.0), on(k % 20, .004, 1.22), on(k % 20, -.004, 1.36)] for k in range(21)],
                     cap_start=False, cap_end=False)
    bmesh.ops.remove_doubles(rims, verts=rims.verts, dist=1e-5)
    merge_into("ExteriorHardware", [new_object("ExhaustPipes", pipes, "hot_steel", smooth_deg=40),
                                    new_object("ExhaustBores", bores, "exhaust_bore", smooth_deg=30)])
    merge_into("ExteriorStatic", [new_object("ExhaustRims", rims, "airframe", tag=0, smooth_deg=50)])


GUN_X, GUN_Z, MUZZLE_Y = .2475, .418, 2.215


def guns() -> None:
    """Y1-16: ShKAS barrels lie in the troughs with their muzzles in the open part."""
    steel, bore = bmesh.new(), bmesh.new()
    for s in (-1, 1):
        p = lambda y: Vector((s * GUN_X, y, GUN_Z))
        add_tube(steel, [p(1.84), p(2.04)], .0165, 14)
        add_tube(steel, [p(2.03), p(MUZZLE_Y)], .0105, 12)
        add_tube(bore, [p(MUZZLE_Y - .01), p(MUZZLE_Y + .001)], .0058, 8)
    merge_into("ExteriorHardware", [new_object("ShkasBarrels", steel, "gun_metal", smooth_deg=40),
                                    new_object("ShkasBores", bore, "exhaust_bore", smooth_deg=40)])


def pitot() -> None:
    """Y1-17: pitot tube on the port wing at x -3.67, tip at y 1.19 (drawings A, B and C)."""
    bvh = bvh_of("ExteriorStatic")
    best = max((h for h in (bvh.ray_cast(Vector((-3.67, 4, -.30 + i * .01)), Vector((0, -1, 0)), 8)[0] for i in range(25)) if h), key=lambda h: h.y)
    p = lambda y: Vector((-3.67, y, best.z))
    bm = bmesh.new()
    add_tube(bm, [p(best.y - .06), p(best.y + .05), p(best.y + .16), p(1.02), p(1.19)], [.021, .019, .0145, .0125, .0095], 12)
    add_tube(bm, [p(1.0), p(1.02)], .0165, 12)
    merge_into("ExteriorHardware", [new_object("Pitot", bm, "metal_strut", smooth_deg=40)])
    print("[yak1] Y1-17 pitot root", tuple(round(c, 3) for c in best))


def aerial_mast() -> None:
    """Y1-17: mast right behind the rear windows, wires to the fin top and the fin leading edge."""
    deck, fin = bvh_of("FuselageRear", "FuselageCenter"), bvh_of("Fin")
    y0 = -1.365
    z0 = deck.ray_cast(Vector((0.002, y0, 1.5)), Vector((0, 0, -1)))[0].z
    top = Vector((0, y0 + .012, 1.500))

    def section(z: float, chord: float, thick: float, y: float) -> list[tuple[float, float, float]]:
        return [(thick / 2 * math.sin(t), y + chord / 2 * math.cos(t), z) for t in (math.tau * i / 12 for i in range(12))]
    bm = bmesh.new()
    add_loft(bm, [section(z0 - .02, .078, .054, y0), section(z0 + .006, .074, .050, y0), section(z0 + .030, .048, .028, y0),
                  section(z0 + .20, .042, .023, y0 + .003), section(top.z, .022, .013, top.y)])
    merge_into("ExteriorStatic", [new_object("AerialMast", bm, "airframe", tag=7, smooth_deg=50)])
    fin_top = fin.ray_cast(Vector((0, -4.50, 2.0)), Vector((0, 0, -1)))[0]
    fin_le = fin.ray_cast(Vector((0, -2.0, 1.32)), Vector((0, -1, 0)))[0]
    bm = bmesh.new()
    post = fin_top + Vector((0, 0, .06))
    add_tube(bm, [fin_top - Vector((0, 0, .02)), post], [.008, .005], 8)
    a = top - Vector((0, .008, .012))
    for end, bead in ((post - Vector((0, 0, .006)), .30), (fin_le - Vector((0, .01, 0)), .16)):
        d = (end - a).normalized()
        add_tube(bm, [a.lerp(end, t) - Vector((0, 0, .12 * t * (1 - t))) for t in (0, .25, .5, .75, 1)], .0024, 5)
        add_ball(bm, end - d * bead, (.0085, .0085, .019), 8, 6, d.to_track_quat("Z", "Y").to_matrix())
    merge_into("ExteriorHardware", [new_object("AerialWire", bm, "dark", smooth_deg=60)])


def lamps() -> None:
    """Y1-15: tail lamp in the rudder's trailing edge and wing-tip lamps cut flush out of the tip itself."""
    glasses = []
    with world_bmesh(obj("ExteriorStatic")) as bm:
        for s in (-1, 1):
            tip = max((v.co for v in bm.verts), key=lambda c: c.x * s)
            le_y = .26
            planes = [(Vector((s * 4.905, 0, 0)), Vector((1, 0, 0))), (Vector((0, le_y - .13, 0)), Vector((0, 1, 0)))]
            for co, no in planes:
                near = [f for f in bm.faces if f.calc_center_median().x * s > 4.75]
                geom = list({v for f in near for v in f.verts}) + list({e for f in near for e in f.edges}) + near
                bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=co, plane_no=no)
            lens = [f for f in bm.faces if f.calc_center_median().x * s > 4.905 and f.calc_center_median().y > le_y - .13]
            part = bmesh.new()
            vm = {v: part.verts.new(v.co) for v in {v for f in lens for v in f.verts}}
            for f in lens:
                part.faces.new([vm[v] for v in f.verts])
            area = sum(f.calc_area() for f in lens) * 1e4
            bmesh.ops.delete(bm, geom=lens, context="FACES")
            glasses.append((s, part))
            print(f"[yak1] Y1-15 lamp {s}: tip {tuple(round(c, 3) for c in tip)}, glass {area:.0f} cm2")
    merge_into("ExteriorHardware", [new_object(f"TipLamp{s}", p, "port_lens.001" if s < 0 else "starboard_lens.001", smooth_deg=60) for s, p in glasses])
    te = min((v for v in bvh_edge("Rudder", .34)), key=lambda c: c.y)
    bm = bmesh.new()
    add_ball(bm, (0, te.y + .004, .34), (.013, .020, .024), 12, 8)
    new_object("RudderTailLamp", bm, "tail_lens", parent=obj("Rudder"), smooth_deg=60)


def bvh_edge(name: str, z: float) -> list[Vector]:
    with world_bmesh(obj(name)) as bm:
        out = []
        for e in bm.edges:
            a, b = (v.co for v in e.verts)
            if (a.z - z) * (b.z - z) < 0:
                out.append(a.lerp(b, (z - a.z) / (b.z - a.z)))
    return out


def propeller_tips() -> None:
    """Y1-14: the tip paint ends on a line across the blade."""
    o = obj("PropellerBlades")
    white = next(i for i, m in enumerate(o.data.materials) if m.name == "tip_white")
    hub = o.matrix_world.translation.copy()
    axes = [Vector((math.sin(a), 0, math.cos(a))) for a in (0, math.tau / 3, 2 * math.tau / 3)]
    with world_bmesh(o) as bm:
        for f in bm.faces:
            f.material_index = 1 - white
        for ax in axes:
            near = [f for f in bm.faces if (f.calc_center_median() - hub).dot(ax) > .9]
            cut = max((v.co - hub).dot(ax) for f in near for v in f.verts) - .10
            geom = list({v for f in near for v in f.verts}) + list({e for f in near for e in f.edges}) + near
            bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=hub + ax * cut, plane_no=ax)
            n = 0
            for f in bm.faces:
                if (f.calc_center_median() - hub).dot(ax) > cut:
                    f.material_index = white
                    n += 1
            print(f"[yak1] Y1-14 blade tip from {cut:.3f} m: {n} faces")


def gear_legs() -> None:
    """Y1-18: plain oleo cylinder with a gland nut where the rubber bellows were."""
    for side, s in (("L", -1), ("R", 1)):
        a, b = Vector((s * 1.6465, .566, -.47)), Vector((s * 1.651, .690, -1.145))
        at = lambda t: a.lerp(b, t)
        bm = bmesh.new()
        add_tube(bm, [at(-.02), at(.86)], .047, 18)
        add_tube(bm, [at(.84), at(.86), at(.93), at(.95)], [.050, .056, .056, .050], 18)
        merge_into(f"GearStrutMesh{side}", [new_object(f"Leg{side}", bm, "metal_strut", smooth_deg=40)])


# --- spec 0121: undercarriage that folds into the wells -----------------------------------------------

# The same numbers are in FleetExteriorKinematicsModel.ResolveGearKinematics("yak1").
LEG_PIVOT = Vector((1.641, .680, -.450))
FOLD_DEG, FOLD_OUT, FOLD_UP = 84.0, .090, .130
BRACE_DEG, INNER_DOOR_DEG, PIN_DROP = 41.0, 80.0, .105  # the game also lowers the brace by .055
BRACE_PIVOT = Vector((.975, .680, -.455))


def lower_skin(p: Vector) -> float:
    """Plane through the lower wing skin around the well: fitted to 6 mm on points outside the opening."""
    return -.7942 + .13396 * abs(p.x) + .14163 * p.y


def fold(s: int) -> Matrix:
    """Leg down -> leg stowed, for side s."""
    pivot = Vector((s * LEG_PIVOT.x, LEG_PIVOT.y, LEG_PIVOT.z))
    return (Matrix.Translation(pivot + Vector((s * FOLD_OUT, 0, FOLD_UP)))
            @ Matrix.Rotation(math.radians(s * FOLD_DEG), 4, "Y") @ Matrix.Translation(-pivot))


def exterior() -> bpy.types.Collection:
    return next(c for c in bpy.data.collections if c.name.upper() == "EXTERIOR")


def empty_at(name: str, at: Vector, parent: str | None) -> bpy.types.Object:
    node = bpy.data.objects.new(name, None)
    exterior().objects.link(node)
    if parent:
        node.parent = obj(parent)
        bpy.context.view_layer.update()
        node.matrix_parent_inverse = node.parent.matrix_world.inverted()
    node.matrix_world = Matrix.Translation(at)
    bpy.context.view_layer.update()
    return node


def split_off(source: str, name: str, node: str, at: Vector, parent: str | None, pred) -> None:
    """Move islands of ``source`` to a new mesh under a new empty, so the game can move them alone."""
    o = obj(source)
    empty_o = empty_at(node, at, parent)
    copy = o.copy()
    copy.data = o.data.copy()
    copy.name = copy.data.name = name
    exterior().objects.link(copy)
    world = o.matrix_world.copy()
    kept = drop_islands(source, pred)
    drop_islands(name, lambda lo, hi, m, n: not pred(lo, hi, m, n))
    copy.parent = empty_o
    copy.matrix_parent_inverse = empty_o.matrix_world.inverted()
    copy.matrix_world = world
    print(f"[vvs] {node}: {kept} faces from {source}")


def inner_door(side: str, s: int) -> None:
    """Closes what the leg door leaves open. Outline from the rim of the well; built shut, stored open."""
    wing = bvh_of("ExteriorStatic")

    def is_open(x: float, y: float) -> bool:
        p = Vector((s * x, y, -1.3))
        hit = wing.ray_cast(p, Vector((0, 0, 1)))[0]
        return hit is None or hit.z > lower_skin(p) + .03

    rows = []
    for i in range(15):
        y = .412 + (1.092 - .412) * (.5 - .5 * math.cos(math.pi * i / 14))  # denser at the round ends
        outer = .787 - .18 * (y - .42)  # inner edge of the shut leg door
        x = outer - .02
        while x > .30 and is_open(x - .004, y):
            x -= .004
        rows.append((min(x + .004, outer - .01), outer, y))
    hinge = Vector((s * min(r[0] for r in rows), .740, 0))
    hinge.z = lower_skin(hinge)
    turn = (Matrix.Translation(hinge) @ Matrix.Rotation(math.radians(s * INNER_DOOR_DEG), 4, "Y")
            @ Matrix.Translation(-hinge))
    bm = bmesh.new()
    rings = []
    for a, b, y in rows:
        ring = []
        for x, up in ((a, 0), (b, 0), (b, .012), (a, .012)):
            p = Vector((s * x, y, 0))
            p.z = lower_skin(p) + up
            ring.append(bm.verts.new(turn @ p))
        rings.append(ring)
    for r, q in zip(rings, rings[1:]):
        for k in range(4):
            bm.faces.new((r[k], r[(k + 1) % 4], q[(k + 1) % 4], q[k]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    node = empty_at(f"GearInnerDoor{side}", hinge, f"GearAssembly{side}")
    o = new_object(f"GearInnerDoorMesh{side}", bm, "airframe", tag=6, smooth_deg=30)
    o.parent, o.matrix_parent_inverse = node, node.matrix_world.inverted()


def folding_gear() -> None:
    """S1-4, S1-5, S2-1: doors that close flush, and separate nodes for inner door, side brace and pin."""
    for side, s in (("L", -1), ("R", 1)):
        asm = f"GearAssembly{side}"
        flip = lambda v: Vector((s * v.x, v.y, v.z))
        drop_islands(f"GearDoors{side}", lambda lo, hi, m, n: max(abs(lo.x), abs(hi.x)) < .60)
        inner_door(side, s)
        split_off(f"GearStrutMesh{side}", f"GearBraceMesh{side}", f"GearBrace{side}", flip(BRACE_PIVOT), asm,
                  lambda lo, hi, m, n: min(abs(lo.x), abs(hi.x)) < 1.45)
        split_off("ExteriorHardware", f"GearPinMesh{side}", f"GearPin{side}", Vector((s * 1.681, .669, -.334)), asm,
                  lambda lo, hi, m, n: m == "indicator_red" and lo.x * s > 0)
        # Press the open doors flat in the pose in which they are closed, outside face on the wing skin.
        to, back = fold(s), fold(s).inverted()
        with world_bmesh(obj(f"GearDoors{side}")) as bm:
            bm.normal_update()
            turn = to.to_3x3()
            outside = {v: sum((turn @ f.normal).z * f.calc_area() for f in v.link_faces) < 0 for v in bm.verts}
            for isl in islands(bm):
                verts = {v for f in isl for v in f.verts}
                # The wheel cover ends behind the leg door: in one plane they flicker.
                behind = .013 if max(v.co.z for v in verts) < -1.0 else 0
                for v in verts:
                    p = to @ v.co
                    p.z = lower_skin(p) + behind + (0 if outside[v] else .010)
                    v.co = back @ p


def stow_gear() -> None:
    """Preview only: the pose the game shows with the gear up."""
    for side, s in (("L", -1), ("R", 1)):
        turn = lambda name, deg, move=(0, 0, 0): setattr(
            obj(name), "matrix_world", Matrix.Translation(obj(name).matrix_world.translation + Vector(move))
            @ Matrix.Rotation(math.radians(deg), 4, "Y"))
        turn(f"GearMain{side}", s * FOLD_DEG, (s * FOLD_OUT, 0, FOLD_UP))
        turn(f"GearBrace{side}", -s * BRACE_DEG)
        turn(f"GearInnerDoor{side}", -s * INNER_DOOR_DEG)
        turn(f"GearPin{side}", 0, (0, 0, -PIN_DROP))
        for name in (f"GearStrutMesh{side}", f"GearBraceMesh{side}", f"GearOleo{side}"):  # hidden once the doors are shut
            for o in (obj(name), *obj(name).children_recursive):
                o.hide_render = True
    bpy.context.view_layer.update()


def wheel_wells() -> None:
    """Y1-12: tag the inside of the wells, so the paint script gives it one colour."""
    tree = bvh_of("ExteriorStatic")
    o = obj("ExteriorStatic")
    me, mw = o.data, o.matrix_world
    values = [me.attributes["part_tag"].data[p.vertices[0]].value for p in me.polygons]
    n = 0
    for poly in me.polygons:
        c, d = mw @ poly.center, (mw.to_3x3() @ poly.normal).normalized()
        if round(values[poly.index]) != 1 or not (.44 < abs(c.x) < 2.1 and .1 < c.y < 1.2 and c.z < -.2 and d.z < .2):
            continue
        hit = tree.ray_cast(c + d * .002, d, .8)[0]
        # A wall faces another wall; the roof faces down from above the lower skin.
        if hit is not None and abs(hit.x) > .44:
            values[poly.index] = 8.0
            n += 1
    # Per face corner, or the well rim would blend into the skin. The bake joins all painted objects and
    # drops the tag of any object that stores it in another domain, so convert every one.
    for q in painted_objects():
        m = q.data
        if q is not o:
            old = m.attributes["part_tag"].data
            values_q = [old[v].value for p in m.polygons for v in p.vertices]
        else:
            values_q = [v for v, p in zip(values, m.polygons) for _ in p.vertices]
        m.attributes.remove(m.attributes["part_tag"])
        m.attributes.new("part_tag", "FLOAT", "CORNER").data.foreach_set("value", values_q)
    print(f"[yak1] Y1-12 {n} well faces")


def main() -> None:
    args = parse_args()
    open_base("yak1")
    remove_invented()
    mirror_wing()
    flap_coves()
    reshape()
    chin_mouth()
    radiator()
    wing_root_intakes()
    canopy()
    exhausts()
    guns()
    pitot()
    aerial_mast()
    lamps()
    propeller_tips()
    gear_legs()
    folding_gear()
    wheel_wells()
    for n in FUSELAGE:
        restore_shading(n, 32.0)
    restore_shading("ExteriorStatic", 35.0)
    clear_normals(("Rudder", "ElevatorL", "ElevatorR", "Fin", "AileronL", "AileronR", "FlapL", "FlapR"), 28.0)
    if os.environ.get("YAK1_GEAR_UP"):  # preview with --shots, never for a bake
        stow_gear()
    finish("yak1", args)


if __name__ == "__main__":
    main()
