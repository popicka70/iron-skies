"""Refine the Petlyakov Pe-2 (`pe2`, series 350 of 1944) against drawings and photographs (spec 0119).

    blender -b --python tools/blender/refine_pe2.py -- --fast --shots "side:270,0,14"
    blender -b --python tools/blender/refine_pe2.py
    blender -b --python tools/blender/refine_pe2.py -- --ventral-cap-only   # finished scene, no bake

One function per finding. Dimensions were measured on two general-arrangement drawings and checked
on photographs. Nacelle numbers are relative to the thrust line (x 2.28, z -0.245); everything else
is in the Blender frame: +X starboard, +Y nose, +Z up, metres.
"""

from __future__ import annotations

import math
import os
import sys
from typing import Callable, Sequence

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vvs_refine import *  # noqa: E402,F403
from vvs_refine import ROOT, Matrix, Vector, bmesh, bpy, export_aircraft_glb  # noqa: E402
from exterior_hide_cap import hang_parts  # noqa: E402

XC, ZC = 2.28, -0.245          # nacelle axis
WING_DROP = 0.17               # inner wing sits this much lower on both drawings
WING_KINK, WING_TIP = 2.90, 8.50
TAIL_SHIFT = Vector((0.0, 0.18, -0.20))
AXLE_Y, AXLE_Z, OLD_AXLE_Z = 0.966, -1.695, -1.395
FIN_X, HINGE_Y = 2.50, -7.245


# --- small helpers --------------------------------------------------------------------------------

def lerp(table: Sequence[Sequence[float]], y: float) -> list[float]:
    """Rows (y, a, b, ...) sorted by falling y -> interpolated (a, b, ...), monotone cubic."""
    n = len(table)
    if y >= table[0][0]:
        return list(table[0][1:])
    if y <= table[-1][0]:
        return list(table[-1][1:])
    i = next(k for k in range(n - 1) if table[k + 1][0] <= y)
    out = []
    for c in range(1, len(table[0])):
        d = [(table[k + 1][c] - table[k][c]) / (table[k + 1][0] - table[k][0]) for k in range(n - 1)]

        def slope(k: int) -> float:
            if k == 0 or k == n - 1:
                return d[min(k, n - 2)]
            return 0.0 if d[k - 1] * d[k] <= 0 else 2 * d[k - 1] * d[k] / (d[k - 1] + d[k])

        h = table[i + 1][0] - table[i][0]
        t = (y - table[i][0]) / h
        a, b, m0, m1 = table[i][c], table[i + 1][c], slope(i) * h, slope(i + 1) * h
        out.append((2 * t**3 - 3 * t**2 + 1) * a + (t**3 - 2 * t**2 + t) * m0
                   + (3 * t**2 - 2 * t**3) * b + (t**3 - t**2) * m1)
    return out


def replace_mesh(o, bm, smooth_deg: float = 35.0) -> None:
    """Give an existing object (name, parent, material, origin kept) a new world-space mesh."""
    tag = o.data.attributes.get("part_tag")
    tag_value = tag.data[0].value if tag else None
    bm.transform(o.matrix_world.inverted())
    bm.normal_update()
    mats = list(o.data.materials)
    old = o.data
    me = bpy.data.meshes.new(old.name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    o.data = me
    bpy.data.meshes.remove(old)
    box_uvs(o)
    if tag_value is not None:
        a = me.attributes.new("part_tag", "FLOAT", "POINT")
        a.data.foreach_set("value", [tag_value] * len(me.vertices))
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(smooth_deg))


def join_into(target, bm, tag: int, smooth_deg: float = 35.0) -> None:
    """Append painted geometry to an existing painted object, so no new static node appears."""
    part = new_object("tmp_part", bm, target.data.materials[0], tag=tag, smooth_deg=smooth_deg)
    bpy.ops.object.select_all(action="DESELECT")
    part.select_set(True)
    target.select_set(True)
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.join()


def drop_tagged(o, pred: Callable) -> int:
    """Delete faces by (paint tag, centre)."""
    with world_bmesh(o) as bm:
        ly = bm.verts.layers.float["part_tag"]
        drop = [f for f in bm.faces if pred(round(f.verts[0][ly]), f.calc_center_median())]
        bmesh.ops.delete(bm, geom=drop, context="FACES")
        return len(drop)


def set_origin(o, loc: Vector) -> None:
    """Move an object's pivot without moving its skin."""
    d = Vector(loc) - o.matrix_world.translation
    o.matrix_world = Matrix.Translation(d) @ o.matrix_world
    o.data.transform(Matrix.Translation(-d))
    bpy.context.view_layer.update()


def cut_prism(bm, faces, poly: Sequence[tuple[float, float]]) -> int:
    """Remove from ``faces`` what lies inside a convex (x, z) polygon extruded along y."""
    inside = set(faces)
    n = len(poly)
    for i in range(n):
        (x0, z0), (x1, z1) = poly[i], poly[(i + 1) % n]
        out = Vector((z1 - z0, 0.0, -(x1 - x0))).normalized()  # outward for a CCW polygon
        geom = list(inside) + list({e for f in inside for e in f.edges}) + list({v for f in inside for v in f.verts})
        r = bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=(x0, 0.0, z0), plane_no=out)
        cand = {g for g in r["geom"] if isinstance(g, bmesh.types.BMFace)} | {f for f in inside if f.is_valid}
        inside = {f for f in cand if (f.calc_center_median() - Vector((x0, 0.0, z0))).dot(out) < 0.0}
    bmesh.ops.delete(bm, geom=list(inside), context="FACES")
    return len(inside)


def wing_dz(x: float) -> float:
    t = min(1.0, max(0.0, (WING_TIP - abs(x)) / (WING_TIP - WING_KINK)))
    return -WING_DROP * t


# --- PE1 / PE6: nacelles --------------------------------------------------------------------------

# y, upper half width, lower half width, top, bottom, corner z, widest z, top exponent
NAC = [
    (2.580, .385, .385, .392, -.595, -.310, .000, 2.0),
    (2.410, .402, .402, .412, -.665, -.325, .010, 2.1),
    (2.140, .425, .425, .440, -.720, -.345, .030, 2.2),
    (1.750, .435, .435, .460, -.744, -.360, .050, 2.3),
    (1.350, .438, .435, .467, -.745, -.360, .050, 2.5),
    (1.000, .474, .435, .475, -.745, -.360, .050, 3.0),
    (0.600, .478, .435, .470, -.744, -.360, .050, 3.2),
    (0.200, .470, .434, .432, -.742, -.360, .050, 3.0),
    (-0.050, .455, .433, .385, -.738, -.358, .040, 2.8),
    (-0.400, .430, .430, .325, -.725, -.350, .030, 2.5),
    (-0.950, .403, .403, .245, -.632, -.320, .010, 2.3),
    (-1.400, .325, .325, .160, -.556, -.290, -.010, 2.1),
    (-1.700, .240, .240, .110, -.460, -.235, -.030, 2.0),
    (-1.930, .135, .135, .068, -.300, -.150, -.045, 2.0),
    (-2.060, .070, .070, .040, -.200, -.105, -.050, 2.0),
    (-2.140, .028, .028, .005, -.125, -.080, -.055, 2.0),
    (-2.172, .004, .004, -.045, -.075, -.062, -.058, 2.0),
]
# y, half width, top, belly bottom: the engine cowl ahead of, and the duct roof behind, the mouth
COWL = [(2.900, .278, .288, -.288), (2.885, .296, .306, -.306), (2.750, .345, .355, -.365),
        (2.580, .385, .392, -.430), (2.420, .395, .405, -.455), (2.250, .400, .410, -.465)]
UP_SIDE = (0.30, 0.65)                                       # fractions corner -> widest point
UP_ARC = [math.radians(a) for a in (0, 14, 28, 42, 55, 67, 79, 90)]
LOW = [math.radians(a) for a in (0, 17, 34.2, 48, 62, 76, 90)]  # third one is the bay edge
BAY_COLS = range(2, 10)                                      # lower columns cut out by the wheel bay
BAY_FWD, BAY_AFT, DOOR_FWD = 1.20, -0.95, 0.86
MOUTH_Y, DUCT_Y = 2.58, 2.25


def _spow(c: float, p: float) -> float:
    return math.copysign(abs(c) ** p, c) if abs(c) > 1e-9 else 0.0


def _upper_half(w: float, cx: float, top: float, cz: float, zw: float, n: float) -> list[tuple[float, float]]:
    """Corner -> crown, starboard half, crown included."""
    pts = [(cx, cz)]
    for f in UP_SIDE:
        s = f * f * (3 - 2 * f)
        pts.append((cx + (w - cx) * s, cz + (zw - cz) * f))
    for a in UP_ARC:
        pts.append((w * _spow(math.cos(a), 2 / n), zw + (top - zw) * _spow(math.sin(a), 2 / n)))
    return pts


def _mirror(half: list) -> list:
    return half + [(-x, z) for x, z in reversed(half[:-1])]


def nacelle_ring(y: float) -> tuple[list, list]:
    """(upper, lower) polylines of the outer skin, both starboard corner -> port corner: upper over the
    crown, lower under the chin. Relative to the axis."""
    w, wl, top, bot, cz, zw, n = lerp(NAC, y)
    if y > 2.14:  # the cowl is round at the mouth and flat sided behind it
        f = (y - 2.14) / (MOUTH_Y - 2.14)
        round_x = w * math.sqrt(max(0.0, 1 - ((cz - zw) / (lerp(COWL, y)[2] - zw)) ** 2))
        wl = wl + (round_x - wl) * f
    low = [(wl * math.cos(t), cz + (bot - cz) * math.sin(t)) for t in LOW]
    return _mirror(_upper_half(w, wl, top, cz, zw, n)), _mirror(low)


def cowl_ring(y: float) -> tuple[list, list]:
    """The same topology for the engine cowl in front of the mouth, whose underside is the belly."""
    w, top, belly = lerp(COWL, y)
    cz = -.310 * (belly / -.430)
    half = [(w * math.sqrt(1 - (z / belly) ** 2), z) for z in [cz] + [cz * (1 - f) for f in UP_SIDE]]
    half += [(w * math.cos(a), top * math.sin(a)) for a in UP_ARC]
    a0 = math.asin(cz / belly)
    low = [(w * math.cos(a), belly * math.sin(a)) for a in (a0 + (math.pi / 2 - a0) * t / (math.pi / 2) for t in LOW)]
    return _mirror(half), _mirror(low)


def _strip(bm, a: Sequence, b: Sequence, want: Callable[[Vector], Vector] | None = None) -> list:
    """Quads between two vertex rows; ``want(centre)`` gives the direction the front must face."""
    out = []
    for j in range(len(a) - 1):
        vs = []
        for v in (a[j], a[j + 1], b[j + 1], b[j]):
            if v not in vs:
                vs.append(v)
        if len(vs) > 2:
            out.append(bm.faces.new(vs))
    if want:
        _orient(out, want)
    return out


def _orient(faces, want: Callable[[Vector], Vector]) -> None:
    for f in faces:
        f.normal_update()
        if f.normal.dot(want(f.calc_center_median())) < 0:
            f.normal_flip()


FWD, AFT, DOWN = (lambda c: Vector((0, 1, 0))), (lambda c: Vector((0, -1, 0))), (lambda c: Vector((0, 0, -1)))


def nacelles() -> None:
    """PE1, PE6: nacelles 0.87 m wide with flat sides, deep chin and intake, tail 0.56 m shorter."""
    static = obj("ExteriorStatic")
    n = drop_tagged(static, lambda t, c: t == 5)
    delete_faces(obj("ExteriorHardware"), lambda f: abs(f.calc_center_median().x) < 2.6 and f.calc_center_median().z < 0.1)
    print(f"[pe2] old nacelle faces removed: {n}")
    ys = [MOUTH_Y, 2.50, 2.41, 2.28, 2.14, 1.95, 1.75, 1.55, 1.35, BAY_FWD, 1.10, 0.98, DOOR_FWD, 0.60, 0.40, 0.20,
          0.05, -0.15, -0.40, -0.68, BAY_AFT, -1.18, -1.40, -1.56, -1.70, -1.82, -1.93, -2.00, -2.06, -2.105, -2.14,
          -2.160, -2.172]
    bay, duct = bmesh.new(), bmesh.new()
    for s in (-1, 1):
        def at(p, y, s=s):
            return (s * XC + p[0], y, ZC + p[1])

        def out(c, s=s):
            return Vector((c.x - s * XC, 0, c.z - (ZC - (0.12 if c.y < 2.5 else 0.0))))

        def inward(c, out=out):
            return -out(c)

        skin = bmesh.new()

        def row(pts, y, ends=None, skin=skin, at=at):
            if ends:
                return [ends[0]] + [skin.verts.new(at(p, y)) for p in pts[1:-1]] + [ends[1]]
            return [skin.verts.new(at(p, y)) for p in pts]

        # engine cowl up to the mouth plane; its belly runs on inside as the duct roof
        rows = []
        for y in (2.900, 2.885, 2.82, 2.75, 2.66, MOUTH_Y):
            up, low = cowl_ring(y)
            if y == MOUTH_Y:
                up = nacelle_ring(y)[0]
            u = row(up, y)
            rows.append((u, row(low, y, (u[0], u[-1]))))
        for (ua, la), (ub, lb) in zip(rows, rows[1:]):
            _strip(skin, ua, ub, out)
            _strip(skin, la, lb, out)
        # recessed plate behind the spinner
        ring0 = rows[0][0] + list(reversed(rows[0][1][1:-1]))
        inner = [skin.verts.new((s * XC + (v.co.x - s * XC) * .90, 2.875, ZC + (v.co.z - ZC) * .90)) for v in ring0]
        _strip(skin, ring0 + ring0[:1], inner + inner[:1], FWD)
        _orient([skin.faces.new(inner)], FWD)
        # main body
        u_prev, l_prev = rows[-1][0], []
        for y in ys:
            up, low = nacelle_ring(y)
            u = u_prev if y == MOUTH_Y else row(up, y)
            l = row(low, y, (u[0], u[-1]))
            if y == MOUTH_Y:
                chin0, lip_out = l, low
            else:
                _strip(skin, u_prev, u, out)
                for j in range(len(l) - 1):
                    if not (j in BAY_COLS and BAY_AFT <= y < BAY_FWD):
                        _strip(skin, l_prev[j:j + 2], l[j:j + 2], out)
            u_prev, l_prev = u, l
        _orient([skin.faces.new(u_prev + list(reversed(l_prev[1:-1])))], AFT)
        # lower lip: rounded, 25 mm thick
        bot, cz = lerp(NAC, MOUTH_Y)[3:5]
        cx = lip_out[0][0]
        lip_in = _mirror([((cx - .020) * math.cos(t), cz - .012 + (bot + .040 - cz) * math.sin(t)) for t in LOW])
        mid = row([((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(lip_out, lip_in)], MOUTH_Y + .016)
        inn = row(lip_in, MOUTH_Y - .012)
        back = row([(p[0] * 1.01, p[1] * 1.01) for p in lip_in], MOUTH_Y - .10)
        _strip(skin, chin0, mid, lambda c: Vector((0, 1, -.3)))
        _strip(skin, mid, inn, lambda c: Vector((0, 1, .3)))
        _strip(skin, inn, back, lambda c, s=s: Vector((s * XC, c.y, ZC - .30)) - c)
        join_into(static, skin, 5, 40)

        # dark duct behind the mouth
        roof = [[duct.verts.new(at(p, y)) for p in cowl_ring(y)[1]] for y in (MOUTH_Y - .004, 2.42, DUCT_Y)]
        floor = [[duct.verts.new(at((p[0] * 1.01, p[1] * k), y)) for p in lip_in]
                 for y, k in ((MOUTH_Y - .095, 1.005), (2.42, 1.03), (DUCT_Y, 1.05))]
        for grp in (roof, floor):
            for a, b in zip(grp, grp[1:]):
                _strip(duct, a, b)
        _strip(duct, roof[-1], floor[-1])

        # wheel bay: dark box between the door edges and the wing underside
        edge = [(nacelle_ring(y)[1][2], y) for y in ys if BAY_AFT <= y <= BAY_FWD]
        wall = [[bay.verts.new(at((q * (p[0] - d), z if z else p[1]), y)) for p, y in edge]
                for q, d, z in ((1, 0, 0), (1, .012, -.20), (-1, .012, -.20), (-1, 0, 0))]
        for a, b in zip(wall, wall[1:]):
            _strip(bay, a, b)
        for i, y in ((0, BAY_FWD), (-1, BAY_AFT)):
            arc = [bay.verts.new(at(p, y)) for p in nacelle_ring(y)[1][2:-2]]
            bay.faces.new([wall[1][i]] + arc + [wall[2][i]])
    replace_mesh(obj("NacelleWheelWells"), bay, 30)
    new_object("NacelleIntakeDucts", duct, "dark", smooth_deg=40)
    nacelle_fittings(static)


def nacelle_fittings(static) -> None:
    """PE1: side air scoops, oil-cooler exit under the chin."""
    dark = bmesh.new()
    for s in (-1, 1):
        for q in (-1, 1):
            def ring(y, off, z, rx, rz, s=s, q=q):
                x = lerp(NAC, y)[1] + off
                return [(s * XC + q * (x + rx * math.cos(t)), y, ZC + z + rz * math.sin(t))
                        for t in (math.tau * k / 12 for k in range(12))]

            bm = bmesh.new()
            add_loft(bm, [ring(1.34, .062, -.480, .048, .052), ring(1.425, .062, -.480, .050, .054),
                          ring(1.437, .062, -.480, .056, .060), ring(1.425, .062, -.480, .064, .068),
                          ring(1.30, .058, -.480, .068, .072), ring(1.10, .040, -.484, .060, .064),
                          ring(0.92, .010, -.488, .045, .048), ring(0.80, -.022, -.490, .026, .028)])
            join_into(static, bm, 5, 50)
            dark.faces.new([dark.verts.new(p) for p in ring(1.345, .062, -.480, .049, .053)])
        # oil-cooler exit: a flap that hangs open under the chin
        bm = bmesh.new()
        rows = []
        for y, drop in ((1.93, -.004), (1.80, .028), (1.66, .066)):
            wl, _top, bot, cz = lerp(NAC, y)[1:5]
            rows.append([(x, y, cz + (bot - cz) * math.sqrt(1 - (x / wl) ** 2), drop)
                         for x in (-.19, -.13, -.065, 0, .065, .13, .19)])
        flap = [[bm.verts.new((s * XC + x, y, ZC + z - d)) for x, y, z, d in r] for r in rows]
        for a, b in zip(flap, flap[1:]):
            _strip(bm, a, b, DOWN)
        for j, side in ((0, -1), (-1, 1)):
            top_v = [bm.verts.new((s * XC + r[j][0], r[j][1], ZC + r[j][2] + .01)) for r in rows]
            _strip(bm, [r[j] for r in flap], top_v, lambda c, side=side: Vector((side, 0, 0)))
        join_into(static, bm, 5, 30)
        a = [dark.verts.new((s * XC + x, y + .004, ZC + z - d + .004)) for x, y, z, d in rows[-1]]
        b = [dark.verts.new((s * XC + x, y + .004, ZC + z + .01)) for x, y, z, d in rows[-1]]
        _strip(dark, a, b)
    new_object("NacelleOpenings", dark, "dark", smooth_deg=30)


def exhausts() -> None:
    """PE1: six aft-swept stubs per side, 0.17 m above the thrust line, on the narrow cowl."""
    bm = bmesh.new()
    for s in (-1, 1):
        for q in (-1, 1):
            for i in range(6):
                y = 2.37 - i * (2.37 - 1.42) / 5
                w, _wl, top, _bot, _cz, zw, n = lerp(NAC, y)
                z = .170
                x = w * (1 - ((z - zw) / (top - zw)) ** n) ** (1 / n)

                def ring(dx, dy, a, b, x=x, y=y, z=z, s=s, q=q):
                    # the section plane turns from facing outboard to facing aft and outboard
                    k = min(1.0, max(0.0, dx / .07))
                    return [(s * XC + q * (x + dx + a * math.cos(t) * k * .63), y + dy + a * math.cos(t) * (1 - k * .29),
                             ZC + z + b * math.sin(t)) for t in (math.tau * j / 10 for j in range(10))]

                add_loft(bm, [ring(-.030, .022, .052, .024), ring(.026, .000, .052, .026), ring(.062, -.040, .050, .028),
                              ring(.086, -.078, .050, .030), ring(.080, -.074, .040, .021), ring(.045, -.030, .038, .019)],
                         cap_start=False)
    replace_mesh(obj("ExhaustStubs"), bm, 40)


def propellers() -> None:
    """PE1, PE6: spinner 0.55 m across with starter dog; smooth blades on the old pitch and phase."""
    spin = [(.000, .012), (.008, .030), (.040, .058), (.080, .086), (.160, .136), (.260, .190), (.360, .238),
            (.420, .264), (.450, .275), (.462, .272), (.462, .200)]
    tip_y = 3.385
    pitch = [(1.60, 22.0), (1.30, 26.6), (1.00, 32.5), (.70, 38.0), (.40, 44.8), (.10, 50.0)]
    chord = [(1.60, .020), (1.560, .050), (1.545, .108), (1.51, .166), (1.44, .226), (1.32, .274), (1.15, .304), (.95, .312),
             (.75, .296), (.55, .248), (.40, .192), (.28, .140), (.20, .112), (.10, .110)]
    thick = [(1.60, .006), (1.50, .012), (1.15, .024), (.75, .040), (.40, .066), (.24, .088), (.10, .100)]
    phase = {"L": (93.4, 213.4, 333.4), "R": (63.2, 183.2, 303.2)}
    for tag, s in (("L", -1), ("R", 1)):
        c = Vector((s * XC, 0, ZC))

        def disc(y, r, n, c=c):
            return [c + Vector((r * math.cos(t), y, r * math.sin(t))) for t in (math.tau * k / n for k in range(n))]

        bm = bmesh.new()
        add_loft(bm, [disc(tip_y - d, r, 28) for d, r in spin])
        add_loft(bm, [disc(y, r, 10) for y, r in ((tip_y - .03, .024), (tip_y + .022, .024), (tip_y + .026, .018),
                                                 (tip_y + .005, .015))])  # starter dog
        replace_mesh(obj("PropellerSpinner" + tag), bm, 40)

        bm = bmesh.new()
        fwd = Vector((0, 1, 0))
        for a in map(math.radians, phase[tag]):
            e, t = Vector((math.cos(a), 0, math.sin(a))), Vector((-math.sin(a), 0, math.cos(a)))
            rings = []
            for r in (.17, .24, .32, .42, .55, .70, .86, 1.02, 1.18, 1.32, 1.42, 1.495, 1.535, 1.555, 1.564):
                p = math.radians(lerp(pitch, r)[0])
                ch, th = lerp(chord, r)[0], lerp(thick, r)[0]
                # the leading edge goes clockwise seen from behind and points forward
                le, nn = -t * math.cos(p) + fwd * math.sin(p), t * math.sin(p) + fwd * math.cos(p)
                shank = max(0.0, min(1.0, (.42 - r) / .20))
                ring = []
                for u in (math.tau * k / 12 for k in range(12)):
                    foil = (.62 + .38 * math.cos(u)) * (1.0 if math.sin(u) >= 0 else .35)
                    h = th * math.sin(u) * (foil * (1 - shank) + .5 * shank)
                    ring.append(c + fwd * 3.075 + e * r + le * (math.cos(u) * ch / 2) + nn * h)
                rings.append(ring)
            add_loft(bm, rings)
        replace_mesh(obj("PropellerBlades" + tag), bm, 50)


def lower_wing() -> None:
    """PE1, PE3: the wing meets nacelles and fuselage 0.17 m lower inboard; the tips stay."""
    with world_bmesh(obj("ExteriorStatic")) as bm:
        ly = bm.verts.layers.float["part_tag"]
        for v in bm.verts:
            if round(v[ly]) == 1:
                v.co.z += wing_dz(v.co.x)
    for name in ("AileronL", "AileronR", "FlapL", "FlapR"):
        o = obj(name)
        loc = o.matrix_world.translation.copy()
        with world_bmesh(o) as bm:
            for v in bm.verts:
                v.co.z += wing_dz(v.co.x)
        loc.z += wing_dz(loc.x)
        set_origin(o, loc)
    with world_bmesh(obj("ExteriorHardware")) as bm:  # pitot head
        for isl in islands(bm):
            vs = {v for f in isl for v in f.verts}
            x = sum(v.co.x for v in vs) / len(vs)
            if x > 5.0:
                for v in vs:
                    v.co.z += wing_dz(x)


# --- PE3: radiator inlets -------------------------------------------------------------------------

def radiator_inlets() -> None:
    """PE3: oval inlets with recessed dark ducts in the leading edge on both sides of each nacelle."""
    static = obj("ExteriorStatic")
    with world_bmesh(static) as bm:
        rims = [f for isl in islands(bm) if all(.90 < abs(v.co.x) < 1.42 and 1.12 < v.co.y < 1.19 for f in isl for v in f.verts)
                for f in isl]
        old = len(rims)
        bmesh.ops.delete(bm, geom=rims, context="FACES")
    print(f"[pe2] old scoop rims removed: {old}")
    core = bmesh.new()
    n = 20
    for s in (-1, 1):
        for x0, le, z0, sweep in ((1.525, 1.170, -.150, 0.0), (3.140, 1.046, -.128, -.125)):
            xc = s * x0

            def ring(y, rx, rz, xc=xc, z0=z0, sweep=sweep, s=s, le=le):
                pts = []
                for t in (math.tau * k / n for k in range(n)):
                    dx, dz = rx * _spow(math.cos(t), .9), rz * _spow(math.sin(t), .9)
                    rake = -.55 * dz if y > le - .2 else 0.0  # upper lip set back
                    pts.append((xc + dx, y + sweep * s * dx + rake, z0 + dz))
                return pts

            with world_bmesh(static) as bm:
                ly = bm.verts.layers.float["part_tag"]
                near = [f for f in bm.faces if round(f.verts[0][ly]) == 1 and max(v.co.y for v in f.verts) > le - .14
                        and min(v.co.x for v in f.verts) < xc + .2 and max(v.co.x for v in f.verts) > xc - .2]
                cut = cut_prism(bm, near, [(p[0], p[2]) for p in ring(0, .170, .106)])
            print(f"[pe2] inlet x={xc:+.2f}: {cut} of {len(near)} wing faces cut")
            bm = bmesh.new()
            faces = add_loft(bm, [ring(le - .30, .150, .080), ring(le - .17, .178, .112), ring(le - .09, .189, .124),
                                  ring(le - .02, .188, .123), ring(le + .006, .181, .116), ring(le + .012, .172, .107),
                                  ring(le + .002, .163, .098), ring(le - .05, .158, .093)], cap_start=False, cap_end=False)
            mid = Vector((xc, 0, z0))
            for i, f in enumerate(faces):  # rows 0-3 face out, the lip forward, the rest inward
                def want(c, i=i, mid=mid):
                    radial = Vector((c.x - mid.x, 0, c.z - mid.z))
                    return radial if i < 4 * n else Vector((0, 1, 0)) if i < 6 * n else -radial
                _orient([f], want)
            join_into(static, bm, 1, 50)
            add_loft(core, [ring(le - .046, .160, .095), ring(le - .16, .155, .090), ring(le - .36, .150, .082)],
                     cap_start=False)
    new_object("RadiatorCores", core, "dark", smooth_deg=40)


# --- PE2: tail ------------------------------------------------------------------------------------

FIN_TOP, FIN_H, FIN_LE, FIN_C = 1.685, 1.815, -6.360, 1.520
# height fraction from the top, front edge, rear edge (fractions of the chord, 0 = front)
EGG = [(.000, .555, .555), (.012, .465, .645), (.035, .385, .712), (.072, .312, .765), (.130, .240, .825),
       (.213, .178, .882), (.251, .158, .905), (.330, .125, .942), (.450, .062, .982), (.580, .008, 1.000),
       (.640, .000, .998), (.718, .028, .988), (.813, .085, .940), (.880, .150, .880), (.930, .225, .805),
       (.965, .310, .715), (.988, .395, .620), (1.00, .505, .505)]
_EGG_ROWS = [(-t, a, b) for t, a, b in EGG]
_EGG_FINE = [(i / 1200, *lerp(_EGG_ROWS, -i / 1200)) for i in range(1201)]


def _egg_span(y: float) -> tuple[float, float]:
    """Lowest and highest point of the endplate at one chord station."""
    c = (FIN_LE - y) / FIN_C
    inside = [t for t, a, b in _EGG_FINE if a <= c <= b] or [.60]
    return FIN_TOP - FIN_H * inside[-1], FIN_TOP - FIN_H * inside[0]


def _fin_half(y: float) -> float:
    """Half thickness on the chord line: 8.8 % section, blunt nose, thin tail."""
    u = min(1.0, max(0.0, (FIN_LE - y) / FIN_C))
    return FIN_C * .088 * 5 * (.2969 * math.sqrt(u) - .1260 * u - .3516 * u**2 + .2843 * u**3 - .1015 * u**4) + .004


def _fin_ring(y: float, y_shape: float | None = None, kx: float = 1.0, shrink: float = 0.0) -> list[Vector]:
    ys = y if y_shape is None else y_shape
    lo, hi = _egg_span(ys)
    zc, hz, hx = (lo + hi) / 2, max(.001, (hi - lo) / 2 - shrink), _fin_half(ys) * kx
    return [Vector((hx * math.sin(t), y, zc + hz * math.cos(t))) for t in (math.tau * k / 20 for k in range(20))]


def fins() -> None:
    """PE2: egg-shaped endplates 1.52 x 1.815 m, one outline through the rudder hinge; tailplane lowered
    to a third of the fin height, as drawn and photographed."""
    static = obj("ExteriorStatic")
    drop_tagged(static, lambda t, c: t == 7)
    with world_bmesh(static) as bm:
        ly = bm.verts.layers.float["part_tag"]
        for v in bm.verts:
            if round(v[ly]) == 2:
                if abs(v.co.x) < .425 and v.co.y < -8.0:  # centre section: collapse the ragged open trailing edge
                    v.co.y, v.co.z = -8.05, .492 + .09 * abs(v.co.x)
                v.co += TAIL_SHIFT
        edge = {e for v in bm.verts if round(v[ly]) == 2 and abs(v.co.x) < .425 and v.co.y < -7.86 for e in v.link_edges}
        bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=list(edge))
    for name in ("ElevatorL", "ElevatorR"):
        o = obj(name)
        o.matrix_world = Matrix.Translation(TAIL_SHIFT) @ o.matrix_world
    bpy.context.view_layer.update()

    r = .052                                                # rudder nose radius
    y_end = HINGE_Y + .25 * r                               # trailing edge of the fixed skin
    fwd = [FIN_LE - FIN_C * f for f in (.0005, .003, .009, .018, .031, .048, .070, .100, .138, .185, .24, .31, .36, .405, .445, .48, .53)] + [y_end]
    aft = [FIN_LE - FIN_C * f for f in (.60, .635, .67, .72, .765, .81, .85, .885, .915, .940, .960, .976, .988, .996, .9995)]
    for s, tag in ((-1, "L"), (1, "R")):
        shift = Vector((s * FIN_X, 0, 0))

        def loft(rings, shift=shift):
            bm = bmesh.new()
            add_loft(bm, [[p + shift for p in ring] for ring in rings])
            return bm

        # the fixed skin ends in a cove that turns in and forward round the rudder nose
        join_into(static, loft([_fin_ring(y) for y in fwd] + [
            _fin_ring(y_end - .001, y_end, .90, .006), _fin_ring(HINGE_Y + .80 * r, y_end, .72, .016),
            _fin_ring(HINGE_Y + 1.30 * r, y_end, .30, .030)]), 7, 45)
        nose = [_fin_ring(HINGE_Y + r * math.cos(a), HINGE_Y, math.sin(a) * .93, .004 + .006 * (1 - math.sin(a)))
                for a in map(math.radians, (8, 30, 55, 72))]
        replace_mesh(obj("Rudder" + tag), loft(nose + [_fin_ring(y_end - .006, None, .985, .001)]
                                               + [_fin_ring(y) for y in aft]), 45)


# --- PE4: main gear -------------------------------------------------------------------------------

def main_gear() -> None:
    """PE4: axles 0.30 m lower on twin oleo legs; real bay doors that close in flight."""
    for s, tag in ((-1, "L"), (1, "R")):
        piston = obj("GearOleoPiston" + tag)
        piston.matrix_world = Matrix.Translation((0, 0, AXLE_Z - OLD_AXLE_Z)) @ piston.matrix_world
        bpy.context.view_layer.update()
        xc = s * XC
        bm = bmesh.new()
        for q in (-1, 1):
            x = xc + q * .195
            add_tube(bm, [(x, .945, -.46), (x, .960, -1.20)], .054, 14)
            add_tube(bm, [(x, .959, -1.16), (x, .961, -1.225)], .064, 14)
            add_tube(bm, [(x, .960, -1.20), (x, AXLE_Y, AXLE_Z + .02)], .036, 12)
            add_tube(bm, [(x - .035 * q, AXLE_Y, AXLE_Z), (x + .045 * q, AXLE_Y, AXLE_Z)], .052, 12)
            # drag strut up and aft into the bay, with its folding joint
            add_tube(bm, [(x, .945, -1.08), (x - .02 * q, .56, -.86), (x - .03 * q, .10, -.60)], .024, 8)
            add_tube(bm, [(x - .045 * q, .56, -.86), (x + .010 * q, .56, -.86)], .036, 8)
            # torque links ahead of the leg
            add_tube(bm, [(x, 1.005, -1.20), (x, 1.085, -1.32), (x, 1.000, -1.44)], [.016, .020, .016], 6)
        add_tube(bm, [(xc - .20, AXLE_Y, AXLE_Z), (xc + .20, AXLE_Y, AXLE_Z)], .030, 10)
        for a, b, r in (((-.195, .950, -.70), (.195, .950, -.70), .028), ((-.195, .958, -1.14), (.195, .958, -1.14), .030),
                        ((-.195, .950, -.72), (.195, .957, -1.12), .014), ((.195, .950, -.72), (-.195, .957, -1.12), .014)):
            add_tube(bm, [(xc + a[0], a[1], a[2]), (xc + b[0], b[1], b[2])], r, 8)
        replace_mesh(obj("StrutMesh" + tag), bm, 40)

        # doors: the two halves of the chin; open, they hang from the bay edges
        opened = bmesh.new()
        for q in (-1, 1):
            rings = []
            for y, depth in ((DOOR_FWD, 1), (.60, 1), (.30, 1), (.0, 1), (-.40, 1), (-.62, .97), (-.76, .88), (-.86, .72),
                             (-.92, .50), (BAY_AFT, .18)):  # the lower aft corner is rounded
                wl, _top, bot, cz = lerp(NAC, y)[1:5]
                arc = [Vector((wl * math.cos(t), y, cz + (bot - cz) * math.sin(t)))
                       for t in (LOW[2] + (u - LOW[2]) * depth for u in LOW[2:])]
                rot = Matrix.Rotation(math.atan2(arc[-1].z - arc[0].z, arc[-1].x - arc[0].x) - math.radians(-86), 3, "Y")
                outer = [arc[0] + rot @ (p - arc[0]) for p in arc]
                inner = []
                for k, p in enumerate(outer):
                    tan = (outer[min(k + 1, len(outer) - 1)] - outer[max(k - 1, 0)]).normalized()
                    inner.append(p + Vector((tan.z, 0, -tan.x)) * .014)  # towards the wheel
                rings.append([Vector((xc + q * p.x, p.y, ZC + p.z)) for p in outer + inner[::-1]])
            add_loft(opened, rings)
        doors = obj("GearDoors" + tag)
        replace_mesh(doors, opened, 35)
        world = doors.matrix_world.copy()
        doors.parent = obj("GearMain" + tag)                 # leaves the picture with the leg
        doors.matrix_parent_inverse = obj("GearMain" + tag).matrix_world.inverted()
        doors.matrix_world = world

        closed = bmesh.new()
        rows = [[closed.verts.new((xc + p[0], y, ZC + p[1])) for p in nacelle_ring(y)[1][2:-2]]
                for y in (BAY_FWD, 1.10, .98, DOOR_FWD, .60, .40, .20, .05, -.15, -.40, -.68, BAY_AFT)]
        for a, b in zip(rows, rows[1:]):
            _strip(closed, a, b, DOWN)
        new_object("GearStowed" + tag, closed, "airframe", parent=obj("GearAssembly" + tag), tag=5, smooth_deg=35)


# --- PE5: crew ------------------------------------------------------------------------------------

PILOT_SEAT = (0.0, 1.98, 0.345)
NAV_SEAT = (0.08, 1.62, 0.310)          # feet end ahead of the bulkhead at y 0.99


def crew() -> None:
    """PE5: pilot at the game's eye point and navigator facing the dorsal gun.

    ``CanopyFrameLegacy`` and everything under ``CanopyHood`` are hidden with the hero cockpit; the
    navigator also hangs under ``ExteriorHideCap_dorsal``, which his own gun station hides.
    """
    hood = obj("CanopyHood")
    bm = bmesh.new()
    x, y, z = PILOT_SEAT
    lean = Matrix.Rotation(math.radians(6), 3, "X")
    add_box(bm, (x, y - .165, z + .27), (.42, .020, .66), lean)
    add_box(bm, (x, y - .195, z + .66), (.24, .020, .20), lean)
    add_box(bm, (x, y + .06, z - .095), (.42, .42, .025))
    seat = new_object("PilotSeatArmour", bm, "cockpit_dark", smooth_deg=None)
    pilot = crew_figure("PilotFigure", PILOT_SEAT, 1.0, 0.98)
    legacy = join_objects([pilot, seat], "CanopyFrameLegacy", bpy.data.collections["Exterior"])
    legacy.name = "CanopyFrameLegacy"

    cap = bpy.data.objects.new("ExteriorHideCap_dorsal", None)
    bpy.data.collections["Exterior"].objects.link(cap)
    cap.parent = hood
    bpy.context.view_layer.update()
    crew_figure("NavigatorFigure", NAV_SEAT, -1.0, 0.94, cap)

    # Cockpit lining: the skin has no inner side, so the ground showed through the open cockpit.
    bm = bmesh.new()
    rows = [(2.94, (.52, .51, .46, .33), .24, .66), (2.80, (.54, .53, .48, .36), .30, .68),
            (2.40, (.58, .58, .53, .42), .36, .70), (2.00, (.62, .62, .57, .47), .38, .70),
            (1.60, (.64, .65, .61, .52), .40, .76), (1.30, (.66, .66, .63, .56), .42, .80),
            (1.00, (.67, .68, .65, .59), .44, .84)]
    prev = None
    for y, xs, xt, zt in rows:
        half = [(xt, zt)] + list(zip(reversed(xs), (.6, .4, .2, .03)))
        ring = [bm.verts.new((px, y, pz)) for px, pz in half + [(-px, pz) for px, pz in reversed(half)]]
        if prev:
            _strip(bm, prev, ring)
        prev = ring
    new_object("CockpitLining", bm, "cockpit_dark", parent=hood, smooth_deg=40)


# --- ventral gunner -------------------------------------------------------------------------------

def _is_ventral_gun(c: Vector) -> bool:
    return abs(c.x) < .14 and -3.60 < c.y < -2.50 and c.z < -.45


def _is_hatch_bulkhead(c: Vector) -> bool:
    return -2.83 < c.y < -2.77


def ventral_hide_cap() -> None:
    """Hang what stands in the ventral gunner's view under ``ExteriorHideCap_ventral``.

    The dark plug behind the waist windows (y -2.80) stands between the gunner's eye and the hatch, and
    the static gun inside the station's own. The game hides the cap in this station only. The belly
    skin needs no cut: the game culls its back faces.
    """
    if "ExteriorHideCap_ventral" in bpy.data.objects:
        raise RuntimeError("ExteriorHideCap_ventral exists already")
    col = bpy.data.collections["Exterior"]
    cap = bpy.data.objects.new("ExteriorHideCap_ventral", None)
    col.objects.link(cap)
    for source, name, pred in (("ArmamentDetails", "VentralGunStatic", _is_ventral_gun),
                               ("CabinBulkheads", "VentralHatchBulkhead", _is_hatch_bulkhead)):
        src = obj(source)
        part = src.copy()
        part.data = src.data.copy()
        part.name = part.data.name = name
        col.objects.link(part)
        bpy.context.view_layer.update()
        world = part.matrix_world.copy()
        part.parent = cap
        part.matrix_parent_inverse = Matrix.Identity(4)
        part.matrix_world = world
        moved = delete_faces(src, lambda f: pred(f.calc_center_median()))
        delete_faces(part, lambda f: not pred(f.calc_center_median()))
        if not moved or len(part.data.polygons) != moved:
            raise RuntimeError(f"{source}: moved {moved} faces, {name} has {len(part.data.polygons)}")
        print(f"[pe2] {moved} faces {source} -> {name}")
    bpy.context.view_layer.update()


def add_ventral_cap_to_finished_scene() -> None:
    """Apply only ``ventral_hide_cap`` to the baked scene, so the skin stays bit-identical."""
    bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, "art/aircraft/pe2/pe2.blend"))
    bpy.context.view_layer.update()
    ventral_hide_cap()
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_mainfile()
    export_aircraft_glb(os.path.join(ROOT, "game/assets/aircraft/pe2/model/pe2_lod0.glb"))


def control_surface_shading() -> None:
    """Hinge lines read as dents when a surface keeps soft normals across its nose."""
    for name in ("AileronL", "AileronR", "FlapL", "FlapR", "ElevatorL", "ElevatorR"):
        me = obj(name).data
        if "custom_normal" in me.attributes:
            me.attributes.remove(me.attributes["custom_normal"])
        me.set_sharp_from_angle(angle=math.radians(28))


def nose_profile() -> None:
    """Spec 0140: raise bloated lower glazed nose chin (+21..31 cm at y=+2.70..+3.50) and sleek upper nose deck.

    Measured independently on GVG/PD Pe-2FT (1:1), FM 30-30 p.453 (600 dpi), and Warsaw museum photos.
    Applies identically to FuselageFront, FuselageCenter, NoseAndWaistGlass, and CabinBulkheads so
    glazing stays flush; stays strictly below z=+0.15 (chin) or ahead of y=+3.08 (upper deck),
    leaving WindscreenFrame, Canopy, pe2_cockpit.glb (FLOOR_Z=+0.220), wings, and nacelles untouched.
    """
    # Target lower nose chin lift (y, dz_at_belly, z_belly_old) sorted by falling y
    chin_table = (
        (4.35, 0.000,  0.140),
        (4.20, 0.000,  0.032),
        (4.00, 0.015, -0.059),
        (3.80, 0.060, -0.173),
        (3.60, 0.135, -0.285),
        (3.40, 0.215, -0.394),
        (3.20, 0.285, -0.513),
        (3.00, 0.315, -0.603),
        (2.80, 0.285, -0.675),
        (2.70, 0.245, -0.698),
        (2.50, 0.145, -0.740),
        (2.30, 0.060, -0.770),
        (2.05, 0.000, -0.795),
    )
    # Subtle upper nose deck sleeking ahead of WindscreenFrame (y >= 3.08, z > 0.30)
    top_table = (
        (4.30,  0.000),
        (4.00, -0.012),
        (3.80, -0.024),
        (3.55, -0.036),
        (3.40, -0.036),
        (3.22, -0.018),
        (3.08,  0.000),
    )

    def _sstep(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return t * t * (3.0 - 2.0 * t)

    for name in ("FuselageFront", "FuselageCenter", "NoseAndWaistGlass", "CabinBulkheads"):
        o = bpy.data.objects.get(name)
        if o is None or o.type != "MESH":
            continue
        with world_bmesh(o) as bm:
            for v in bm.verts:
                y, z = v.co.y, v.co.z
                if 2.05 < y < 4.35 and z < 0.15:
                    dz_b, z_b = lerp(chin_table, y)
                    if dz_b > 0.0:
                        # Linearly compress [z_b, 0.15] -> [z_b + dz_b, 0.15] with C1 transition at z = 0.15
                        span = max(0.15 - z_b, 0.05)
                        w = _sstep((0.15 - z) / span)
                        v.co.z += dz_b * w
                elif 3.08 < y < 4.30 and z > 0.30:
                    dz_t = lerp(top_table, y)[0]
                    if dz_t < 0.0:
                        w = _sstep((z - 0.30) / 0.35)
                        v.co.z += dz_t * w


def main() -> None:
    if "--ventral-cap-only" in sys.argv:
        add_ventral_cap_to_finished_scene()
        return
    args = parse_args()
    open_base("pe2")
    lower_wing()
    nacelles()
    exhausts()
    propellers()
    radiator_inlets()
    fins()
    nose_profile()
    main_gear()
    crew()
    ventral_hide_cap()
    hang_parts("pe2", only_new=True)
    control_surface_shading()
    finish("pe2", args)


if __name__ == "__main__":
    main()
