#!/usr/bin/env python3
"""Yak-3 refine stage: corrections Y3-1..Y3-9 of spec 0119 on the frozen base scene.

    blender -b --python tools/blender/refine_yak3.py -- --fast --shots "port:270,4,13"
    blender -b --python tools/blender/refine_yak3.py

The base put canopy, wheels, radiator and wing at the wrong stations, because the donor mesh was
squeezed to length without a check against a drawing. Every station below is a measurement on two
independent general-arrangement drawings, in the Blender frame (+X starboard, +Y nose, +Z up, metres).

Original Iron Skies artwork (Protected, ADR-0015) on CC0 1.0 base geometry by mgg8.
"""

from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vvs_refine import *  # noqa: E402,F403
from vvs_refine import set_tag_attribute  # noqa: E402
import yak3_exterior_detail as y3d  # noqa: E402

CANOPY_DY = 0.525      # Y3-2: canopy, cockpit, pilot and eye move forward together
WING_DY = 0.14         # Y3-4: the wing itself; without it the longer leg cannot fold into its well
MID_Z = 0.10           # thrust line: belly and spine are corrected away from here

# Y3-1 / Y3-4: main gear (starboard; port is the mirror image)
LEG_PIVOT = Vector((1.76, 0.86, -0.31))
AXLE = Vector((1.60, 1.07, -1.455))
STOW_DEG = 77.0        # swing about the fore-and-aft axis; the same number is in ResolveGearKinematics
WELL_C, WELL_R = (0.625, 1.07), 0.345
TROUGH = ((0.57, 0.725), (1.81, 0.67), (1.81, 0.88), (0.57, 1.305))
DOOR_HINGE_X, DOOR_SPLIT = 0.30, (0.57, 1.02)   # inner door | wheel cover | strut fairing

# Y3-7: tail wheel
TAIL_PIVOT, TAIL_AXLE = Vector((0.0, -4.02, -0.20)), Vector((0.0, -4.10, -0.475))

# Y3-3: ventral radiator
RAD_HINGE_Y = -1.43

# Y3-5 / Y3-6: rudder hinge line y = HINGE_Y + HINGE_K * z
HINGE_Y, HINGE_K = -4.54, 0.119


def hinge_y(z: float) -> float:
    return HINGE_Y + HINGE_K * z


def pchip(table: Sequence[tuple[float, float]]) -> Callable[[float], float]:
    """Monotone cubic through (x, y) points; constant outside. No overshoot, so no bumps."""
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


# --- small mesh tools ---------------------------------------------------------------------------

def replace_mesh(name: str, bm: bmesh.types.BMesh, mat: str, tag: int | None = None,
                 smooth_deg: float = 35.0) -> bpy.types.Object:
    """Swap an object's mesh for a world-space bmesh; name, parent and pivot stay (contract nodes)."""
    o = obj(name)
    new = new_object(name + "_new", bm, mat, tag=tag, smooth_deg=smooth_deg)
    me = new.data
    me.transform(o.matrix_world.inverted())
    o.data = me
    bpy.data.objects.remove(new)
    me.name = name
    return o


def convex_cut(bm: bmesh.types.BMesh, faces: Sequence[bmesh.types.BMFace],
               planes: Sequence[tuple[Vector, Vector]]) -> list[bmesh.types.BMFace]:
    """Split ``faces`` along the planes of a convex prism (normals point out); return those inside."""
    faces = set(faces)
    lay = bm.faces.layers.int.get("cut")
    if lay is None:
        # A new layer invalidates face references, so go through indices.
        bm.faces.index_update()
        idx = {f.index for f in faces}
        lay = bm.faces.layers.int.new("cut")
        bm.faces.ensure_lookup_table()
        faces = {bm.faces[i] for i in idx}
    for f in bm.faces:
        f[lay] = 1 if f in faces else 0
    for co, no in planes:
        inside = [f for f in bm.faces if f[lay]]
        geom = list({*inside, *(e for f in inside for e in f.edges), *(v for f in inside for v in f.verts)})
        bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=co, plane_no=no)
        for f in bm.faces:
            if f[lay] and (f.calc_center_median() - co).dot(no) > 0:
                f[lay] = 0
    return [f for f in bm.faces if f[lay]]


def prism(points: Sequence[tuple[float, float]], axes: tuple[int, int] = (0, 1)) -> list[tuple[Vector, Vector]]:
    """Side planes of a convex polygon (counter-clockwise in the two axes), extruded along the third."""
    out = []
    for (ax, ay), (bx, by) in zip(points, [*points[1:], points[0]]):
        co, no = Vector((0, 0, 0)), Vector((0, 0, 0))
        co[axes[0]], co[axes[1]] = ax, ay
        no[axes[0]], no[axes[1]] = by - ay, -(bx - ax)
        out.append((co, no.normalized()))
    return out


def ellipse(cx: float, cy: float, rx: float, ry: float, n: int = 28) -> list[tuple[float, float]]:
    return [(cx + rx * math.cos(math.tau * (i + .5) / n), cy + ry * math.sin(math.tau * (i + .5) / n)) for i in range(n)]


def detach(bm: bmesh.types.BMesh, faces: Sequence[bmesh.types.BMFace]) -> bmesh.types.BMesh:
    """Move faces into a new bmesh."""
    out = bmesh.new()
    vm = {v: out.verts.new(v.co) for v in {v for f in faces for v in f.verts}}
    for f in faces:
        out.faces.new([vm[v] for v in f.verts])
    bmesh.ops.delete(bm, geom=list(faces), context="FACES")
    out.normal_update()
    return out


def append(dst: bmesh.types.BMesh, src: bmesh.types.BMesh, m: Matrix | None = None) -> None:
    """Copy src into dst, optionally transformed; a mirroring transform keeps the winding outward."""
    m = m or Matrix.Identity(4)
    vm = {v: dst.verts.new(m @ v.co) for v in src.verts}
    flip = m.to_3x3().determinant() < 0
    for f in src.faces:
        vs = [vm[v] for v in f.verts]
        dst.faces.new(vs[::-1] if flip else vs)


def solidify(bm: bmesh.types.BMesh, inward: float) -> None:
    """Give a single-skin panel a thickness behind its front face."""
    bm.normal_update()
    front = list(bm.faces)
    rim = [(l.vert, l.link_loop_next.vert) for f in front for l in f.loops if l.edge.is_boundary]
    vmap = {v: bm.verts.new(v.co - v.normal * inward) for v in {v for f in front for v in f.verts}}
    for f in front:
        bm.faces.new([vmap[v] for v in reversed(f.verts)])
    for a, b in rim:
        bm.faces.new((b, a, vmap[a], vmap[b]))
    bm.normal_update()


def move(o: bpy.types.Object, d: Sequence[float]) -> None:
    o.matrix_world = Matrix.Translation(Vector(d)) @ o.matrix_world
    bpy.context.view_layer.update()


def place(name: str, at: Sequence[float]) -> None:
    o = obj(name)
    m = o.matrix_world.copy()
    m.translation = Vector(at)
    o.matrix_world = m
    bpy.context.view_layer.update()


def edit_islands(name: str, pred: Callable[[Vector, Vector, str], bool], shift: Vector | None = None) -> int:
    """Delete (or shift) whole islands picked by their bounds and material."""
    o = obj(name)
    picked = []
    with world_bmesh(o) as bm:
        for isl in islands(bm):
            vs = {v for f in isl for v in f.verts}
            lo = Vector([min(v.co[i] for v in vs) for i in range(3)])
            hi = Vector([max(v.co[i] for v in vs) for i in range(3)])
            if pred(lo, hi, o.data.materials[isl[0].material_index].name.split(".")[0]):
                picked.append(isl)
        if shift is None:
            bmesh.ops.delete(bm, geom=[f for isl in picked for f in isl], context="FACES")
        else:  # islands can share a vertex without sharing an edge: move every vertex once
            for v in {v for isl in picked for f in isl for v in f.verts}:
                v.co += shift
    return len(picked)


# --- fuselage -------------------------------------------------------------------------------------

FUSELAGE = ("FuselageFront", "FuselageCenter", "FuselageRear")


def reshape_fuselage() -> None:
    """Y3-2, Y3-3, Y3-6: move the cockpit opening 0.525 m forward, lift the belly, taper the tail.

    Only the upper skin slides along the fuselage; widths are re-read at the new station, so the plan
    view, which was right, stays. The belly was 0.10-0.13 m too deep under the wing and the radiator.
    """
    # Loose trays of the old rear glazing on the spine; the new glazing ends in the spine itself.
    for n in FUSELAGE[1:]:
        edit_islands(n, lambda lo, hi, m: lo.z > .40)
    joint = bmesh.new()
    src = joint.faces.layers.int.new("part")
    for i, n in enumerate(FUSELAGE):
        with world_bmesh(obj(n)) as bm:
            vm = {v: joint.verts.new(v.co) for v in bm.verts}
            for f in bm.faces:
                joint.faces.new([vm[v] for v in f.verts])[src] = i
    bmesh.ops.remove_doubles(joint, verts=joint.verts, dist=2e-4)
    bvh = BVHTree.FromBMesh(joint)

    def probe(y: float, up: float) -> float | None:
        hit = bvh.ray_cast(Vector((0.012, y, up * 3)), Vector((0, 0, -up)), 6)[0]
        return hit.z if hit else None

    ys = [-5.0 + 0.05 * i for i in range(157)]
    old_top = pchip([(y, z) for y in ys if not -1.80 < y < 0.10 and (z := probe(y, 1)) is not None])
    old_bot = pchip([(y, z) for y in ys if (z := probe(y, -1)) is not None])
    width = pchip([(2.8, .290), (2.4, .405), (2.0, .449), (1.6, .449), (1.0, .441), (.4, .434), (-1.0, .411),
                   (-1.8, .354), (-2.4, .322), (-3.0, .284), (-3.6, .246), (-4.0, .179), (-4.4, .109), (-4.8, .06)])
    top = pchip([(2.20, old_top(2.20)), (1.65, .516), (1.2, .534), (.585, .556), (0, .575), (-1.19, .604), (-1.75, .593),
                 (-2.5, .574), (-3.0, .560), (-3.45, .545), (-3.8, .515), (-4.1, .475), (-4.5, .410), (-4.9, .300)])
    bot = pchip([(2.80, old_bot(2.80)), (2.5, -.425), (2.0, -.590), (1.5, -.650), (1.0, -.660), (-.3, -.665),
                 (-1.0, -.635), (-1.95, -.538), (-2.5, -.480), (-3.0, -.420), (-3.5, -.358), (-3.8, -.318),
                 (-4.1, -.260), (-4.35, -.220), (-4.55, -.198), (-5.0, -.110)])

    def slide(y: float) -> float:
        return CANOPY_DY * (1 - smooth(0.07, 1.45, y) if y > 0 else smooth(-3.40, -1.72, y))

    for v in joint.verts:
        x, y, z = v.co
        b = smooth(.12, .36, z)
        yn = y + b * slide(y)
        xn = x * (1 + b * (width(yn) / width(y) - 1))
        zn = z
        if z > MID_Z and yn < 2.20:
            k = (top(yn) - MID_Z) / (old_top(y) - MID_Z)
            zn = MID_Z + (z - MID_Z) * (1 + smooth(MID_Z, .30, z) * (k - 1))
        elif z <= MID_Z and yn < 2.80:
            zn = MID_Z + (z - MID_Z) * (bot(yn) - MID_Z) / (old_bot(y) - MID_Z)
        v.co = (xn, yn, zn)

    # The parts are divided at the same frames of the airframe as before.
    seams = (0.07 + CANOPY_DY, -1.72 + CANOPY_DY)
    for y in seams:
        bmesh.ops.bisect_plane(joint, geom=[*joint.verts, *joint.edges, *joint.faces], dist=1e-5,
                               plane_co=(0, y, 0), plane_no=(0, 1, 0))
    # Y3-6: the tail ended in a square slab; the rudder now takes the last 0.6 m.
    no, co = Vector((0, -1, HINGE_K)).normalized(), Vector((0, hinge_y(0) + 0.006, 0))
    bmesh.ops.bisect_plane(joint, geom=[*joint.verts, *joint.edges, *joint.faces], dist=1e-5, plane_co=co, plane_no=no,
                           clear_outer=True)
    rim = [e for e in joint.edges if e.is_boundary and all(abs((v.co - co).dot(no)) < 1e-3 for v in e.verts)]
    ext = bmesh.ops.extrude_edge_only(joint, edges=rim)["geom"]
    for v in ext:
        if isinstance(v, bmesh.types.BMVert):
            v.co += Vector((-math.copysign(min(.004, abs(v.co.x)), v.co.x), 0.10, 0))
    bmesh.ops.contextual_create(joint, geom=[e for e in ext if isinstance(e, bmesh.types.BMEdge)])
    cut_opening(joint)
    for f in joint.faces:
        y = f.calc_center_median().y
        f[src] = 0 if y > seams[0] else 1 if y > seams[1] else 2
    bmesh.ops.triangulate(joint, faces=[f for f in joint.faces if len(f.verts) > 4])

    # Shade across the part boundaries as one skin, then hand each part its own faces and normals.
    whole = bpy.data.meshes.new("yak3_fuselage_joint")
    joint.normal_update()
    joint.to_mesh(whole)
    joint.free()
    whole.polygons.foreach_set("use_smooth", [True] * len(whole.polygons))
    whole.set_sharp_from_angle(angle=math.radians(32))
    normals = [c for cn in whole.corner_normals for c in cn.vector]
    whole.attributes.new("tmp_n", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", normals)
    for i, n in enumerate(FUSELAGE):
        part = bmesh.new()
        part.from_mesh(whole)
        lay = part.faces.layers.int["part"]
        bmesh.ops.delete(part, geom=[f for f in part.faces if f[lay] != i], context="FACES")
        o = obj(n)
        me = bpy.data.meshes.new(n)
        part.to_mesh(me)
        part.free()
        me.materials.append(bpy.data.materials["airframe"])
        o.data = me
        me.normals_split_custom_set([Vector(d.vector) for d in me.attributes["tmp_n"].data])
        for a in ("tmp_n", "part"):
            me.attributes.remove(me.attributes[a])
        box_uvs(o)
        set_tag_attribute(o, 0)


SEAT_DECK = .452   # deck behind the seat
PANEL_Y = .27   # the cowl deck ends at the instrument panel
OPENING: list[Vector] = []   # starboard edge of the cockpit opening, rear to front; filled by cut_opening


def cut_opening(joint: bmesh.types.BMesh) -> None:
    """Y3-2: open the skin as far as the canopy sill.

    The donor's opening was only 0.42 m wide, so 0.12 m of painted skin stood up inside the glass and hid
    the cockpit. The edge now lies just inside the sill frames, y -1.125..+0.46.
    """
    joint.normal_update()
    skin = BVHTree.FromBMesh(joint)
    ys = [-1.125, -1.10, -1.06, -1.03, -.99, -.94, -.88, -.80, -.70, -.58, -.45, -.30, -.15, 0.0, .10, .17, .22, PANEL_Y,
          .32, .37, .42, .46]
    pts: list[tuple[float, float]] = []
    for y in ys:
        q = (skin.ray_cast(Vector((1, y, FOOT(y))), Vector((-1, 0, 0)), 1)[0].x - .012, y)
        while len(pts) > 1 and ((pts[-1][0] - pts[-2][0]) * (q[1] - pts[-2][1])
                                - (pts[-1][1] - pts[-2][1]) * (q[0] - pts[-2][0])) <= 0:
            pts.pop()   # keep the outline convex
        pts.append(q)
    upper = [f for f in joint.faces if f.normal.z > .02 and max(v.co.z for v in f.verts) > .42]
    inside = convex_cut(joint, upper, prism([*pts, *((-x, y) for x, y in reversed(pts))]))
    bmesh.ops.delete(joint, geom=inside, context="FACES")
    OPENING[:] = [Vector((x, y, skin.ray_cast(Vector((x, y, 2)), Vector((0, 0, -1)), 3)[0].z)) for x, y in pts]


def cockpit_decks() -> None:
    """Y3-2: sill decks between the tub and the skin, the deck behind the seat and the cowl deck."""
    skin = fuselage_bvh()
    home = obj("CockpitInterior")

    def quad(bm: bmesh.types.BMesh, pts: Sequence[Vector], out: Vector) -> None:
        f = bm.faces.new([bm.verts.new(p) for p in pts])
        f.normal_update()
        if f.normal.dot(out) < 0:
            f.normal_flip()

    up, drop = Vector((0, 0, 1)), Vector((0, 0, -.004))
    trim, dark = bmesh.new(), bmesh.new()
    tub_x, tub_y = .240, -.80

    def cowl(e: Vector, k: int) -> Vector:
        """Point k/6 across the deck under the windscreen, on the arch the skin has there."""
        c = TOP_DECK(e.y)
        return Vector((e.x * k / 6, e.y, c - .004 - (c - e.z) * abs(k / 6) ** 3))

    for a, b in zip(OPENING, OPENING[1:]):
        if a.y > PANEL_Y - 1e-6:
            for k in range(-6, 6):
                quad(dark, [cowl(a, k), cowl(a, k + 1), cowl(b, k + 1), cowl(b, k)], up)
            continue
        for s in (1, -1):
            pa, pb = (Vector((p.x * s, p.y, p.z)) + drop for p in (a, b))
            if b.y <= tub_y + 1e-6:      # closed deck behind the seat
                quad(trim, [pa, pb, Vector((0, pb.y, SEAT_DECK)), Vector((0, pa.y, SEAT_DECK))]
                     if pa.z < SEAT_DECK + .01 else [pa, pb, Vector((pb.x * .8, pb.y, SEAT_DECK)), Vector((pa.x * .8, pa.y, SEAT_DECK))], up)
                if pa.z >= SEAT_DECK + .01:
                    quad(trim, [Vector((pa.x * .8, pa.y, SEAT_DECK)), Vector((pb.x * .8, pb.y, SEAT_DECK)),
                                Vector((0, pb.y, SEAT_DECK)), Vector((0, pa.y, SEAT_DECK))], up)
            else:                        # sill deck to the tub wall
                ia, ib = (Vector((tub_x * s, p.y, .449)) for p in (a, b))
                quad(trim, [pa, pb, ib, ia], up)
    # Where the opening ends: the skin's arch down to the deck behind the seat, the deck's down to the panel.
    rear, panel = OPENING[0], next(p for p in OPENING if p.y > PANEL_Y - 1e-6)
    arch = []
    for k in range(-8, 9):
        x = rear.x * k / 8
        hit = skin.ray_cast(Vector((x, rear.y - .006, 2)), Vector((0, 0, -1)), 1.62)[0]
        arch.append(Vector((x, rear.y, (hit.z if hit else TOP_DECK(rear.y)) - .003)))
    for row, floor, out, bm in ((arch, SEAT_DECK, Vector((0, 1, 0)), trim),
                                ([cowl(panel, k) for k in range(-6, 7)], .30, Vector((0, -1, 0)), dark)):
        for p, q in zip(row, row[1:]):
            quad(bm, [p, q, Vector((q.x, q.y, floor)), Vector((p.x, p.y, floor))], out)
    for bm in (trim, dark):
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    new_object("CockpitDecks", trim, "interior_a14.001", home, smooth_deg=30)
    new_object("CockpitCowlDeck", dark, "cockpit_dark", home, smooth_deg=30)
    # The donor's flat glare shield is wider than the windscreen at its front corners.
    with world_bmesh(obj("CanopyFrameLegacy")) as bm:
        for isl in islands(bm):
            vs = {v for f in isl for v in f.verts}
            if min(v.co.z for v in vs) > .50 and max(v.co.z for v in vs) < .60 and max(v.co.x for v in vs) > .20:
                for v in vs:
                    if v.co.y > .34:
                        v.co.x *= .70


def fuselage_bvh() -> BVHTree:
    bm = bmesh.new()
    for n in FUSELAGE:
        bm.from_mesh(obj(n).data)
    t = BVHTree.FromBMesh(bm)
    bm.free()
    return t


# --- Y3-5, Y3-6: fin and rudder ----------------------------------------------------------------------

FIN_H = pchip([(.30, .080), (.45, .074), (.55, .066), (.65, .058), (.8, .052), (1.0, .044), (1.2, .034), (1.35, .024),
               (1.42, .016), (1.46, .010), (1.488, .003)])
FIN_LE = pchip([(.38, -3.38), (.525, -3.40), (.56, -3.51), (.60, -3.61), (.66, -3.675), (.75, -3.720), (.95, -3.818),
                (1.05, -3.865), (1.20, -3.940), (1.30, -3.990), (1.37, -4.032), (1.415, -4.072), (1.450, -4.125),
                (1.472, -4.185), (1.483, -4.245), (1.488, -4.305)])
RUDDER_TE = pchip([(-.198, -4.60), (-.185, -4.655), (-.155, -4.745), (-.115, -4.845), (-.075, -4.935), (-.01, -5.025),
                   (.05, -5.070), (.10, -5.095), (.20, -5.122), (.30, -5.134), (.40, -5.128), (.60, -5.085), (.80, -5.010),
                   (1.05, -4.880), (1.20, -4.775), (1.32, -4.660), (1.38, -4.585), (1.43, -4.490), (1.460, -4.425),
                   (1.476, -4.392), (1.486, -4.374)])


def tail_surfaces() -> None:
    """Y3-5, Y3-6: tall rounded fin and a rudder that runs down to the fuselage bottom line."""
    skin = fuselage_bvh()

    def body(z: float) -> float:
        hit = skin.ray_cast(Vector((1.0, hinge_y(z) + 0.02, z)), Vector((-1, 0, 0)), 1.0)[0]
        return hit.x if hit else 0.0

    # Rudder half thickness at the hinge: the fuselage tail below, the fin above (R1-10: heel flush w/ tailcone!).
    zs = [-.183, -.172, -.155, -.12, -.075, -.02, .05, .12, .20, .27, .34, .40, .46, .52, .60, .72, .85, 1.0, 1.12, 1.24,
          1.34, 1.40, 1.44, 1.465, 1.478, 1.486]
    half = {z: max(body(z), FIN_H(z) if z > .30 else 0.0, .004) for z in zs}
    print("[yak3] rudder half thickness", {z: round(h, 3) for z, h in half.items()})

    fin = bmesh.new()
    rings = []
    stations = [.38, .48, .53, .56, .58, .60, .63, .67, .75, .85, .96, 1.08, 1.18, 1.27, 1.34, 1.39, 1.425, 1.452,
                1.470, 1.481, 1.488]
    chord = [0, .012, .04, .09, .17, .28, .42, .58, .75, .9, 1.0]
    for z in stations:
        le, te, h = FIN_LE(z), hinge_y(z) + .006, FIN_H(z)
        prof = [(le + (te - le) * s, h * min(1.4 * math.sqrt(s) - .1 * s - .3 * s * s, 1.03)) for s in chord]
        rings.append([(t, y, z) for y, t in reversed(prof)] + [(-t, y, z) for y, t in prof[1:]])
    skin_faces = add_loft(fin, rings, closed=False)
    n = len(rings[-1])
    top_ring = [skin_faces[-(n - 1) + i].verts for i in range(n - 1)]
    tip = [next(v for v in top_ring[min(i, n - 2)] if (v.co - Vector(rings[-1][i])).length < 1e-6) for i in range(n)]
    for i in range(n // 2):
        fin.faces.new(list(dict.fromkeys((tip[i], tip[i + 1], tip[n - 2 - i], tip[n - 1 - i]))))
    spar = add_loft(fin, [[(s * (FIN_H(z) + .001), hinge_y(z) + FIN_H(z) + .012, z) for s in (-1, 1)] for z in stations],
                    closed=False)
    fin.normal_update()
    aft = set(spar)
    for f in fin.faces:
        c, nn = f.calc_center_median(), f.normal
        if (nn.y > 0) if f in aft else (nn.x * c.x < 0 if abs(c.x) > 1e-4 else nn.z < 0):
            f.normal_flip()
    replace_mesh("Fin", fin, "airframe", tag=7, smooth_deg=40)

    rud = bmesh.new()
    rings = []
    for z in zs:
        yh, te = hinge_y(z), RUDDER_TE(z)
        assert yh > te + 1e-3, f"Rudder TE {te:.4f} crosses hinge {yh:.4f} at z={z:.3f}"
        h = min(max(half[z] - .002, .003), (yh - te) * .9)
        assert h > 0, f"Non-positive rudder nose radius {h:.4f} at z={z:.3f}"
        nose = [(h * math.cos(a), yh + h * math.sin(a), z) for a in (math.pi * i / 8 for i in range(9))]
        side = [(yh + (te - yh) * s, max(h * (1 - s ** 1.35), .0035)) for s in (.12, .28, .46, .64, .82, 1.0)]
        rings.append([(t, y, z) for y, t in reversed(side)] + nose + [(-t, y, z) for y, t in side])
    add_loft(rud, rings)
    place("Rudder", (0, hinge_y(.72), .72))
    replace_mesh("Rudder", rud, "airframe", tag=2, smooth_deg=40)
    obj("TailNavLight").matrix_world = Matrix.Translation(Vector((0, RUDDER_TE(.30) - .004, .30)))
    bpy.context.view_layer.update()


def tailplane() -> None:
    """Y3-6: the fixed tailplane ran 0.2 m behind the rudder hinge; clear the slot for the rudder."""
    edit_islands("ExteriorStatic", lambda lo, hi, m: lo.z > .3 and lo.y < -4.6 and min(abs(lo.x), abs(hi.x)) > .2)
    y = -4.31
    with world_bmesh(obj("ExteriorStatic")) as bm:
        zone = [f for f in bm.faces if all(abs(v.co.x) < .205 and v.co.y < -3.3 for v in f.verts)]
        bmesh.ops.delete(bm, geom=convex_cut(bm, zone, [(Vector((0, y, 0)), Vector((0, 1, 0)))]), context="FACES")
        rim = [e for e in bm.edges if e.is_boundary and all(abs(v.co.y - y) < 1e-3 and abs(v.co.x) < .21 for v in e.verts)]
        bmesh.ops.contextual_create(bm, geom=rim)
    for side in ("L", "R"):  # both drawings: the elevators start 0.15 m from the centre line
        with world_bmesh(obj("Elevator" + side)) as bm:
            for v in bm.verts:
                if abs(v.co.x) < .65:
                    v.co.x = math.copysign(.65 - (.65 - abs(v.co.x)) * .50 / .42, v.co.x)


# --- Y3-7: tail wheel ---------------------------------------------------------------------------------

def tail_wheel() -> None:
    """Y3-7: the tail wheel hangs 0.38 m below the fuselage line between two open doors."""
    for n, at in (("GearAssemblyTail", TAIL_PIVOT), ("GearTail", TAIL_PIVOT), ("GearWheelTail", TAIL_AXLE)):
        place(n, at)
    bm = bmesh.new()
    knee = Vector((0, -3.985, -.33))
    add_tube(bm, [TAIL_PIVOT + Vector((0, 0, .06)), TAIL_PIVOT, knee], [.030, .030, .026], 12)
    for s in (-1, 1):
        add_tube(bm, [knee, Vector((s * .040, -4.0, -.355)), Vector((s * .056, -4.045, -.41)),
                      Vector((s * .058, TAIL_AXLE.y, TAIL_AXLE.z))], [.020, .017, .015, .014], 8)
        add_tube(bm, [Vector((s * .068, TAIL_AXLE.y, TAIL_AXLE.z)), Vector((s * .03, TAIL_AXLE.y, TAIL_AXLE.z))], .018, 10)
    add_tube(bm, [Vector((0, -4.20, -.19)), Vector((0, -4.02, -.30))], .014, 8)
    replace_mesh("TailGearForkMesh", bm, "metal_strut")

    # The bay: cut the belly, line it, and use the cut-out skin as the doors.
    with world_bmesh(obj("FuselageRear")) as bm:
        low = [f for f in bm.faces if f.normal.z < -.25 and f.calc_center_median().z < 0 and -4.52 < f.calc_center_median().y < -3.75]
        lid = detach(bm, convex_cut(bm, low, prism([(-.062, -4.42), (.062, -4.42), (.075, -3.92), (-.075, -3.92)])))
    new_object("TailWheelBay", bay(lid, lambda p: Vector((p.x * .96, p.y, p.z + .13))), "wheel_well.001", smooth_deg=30)
    doors, closed = bmesh.new(), bmesh.new()
    for s in (-1, 1):
        half = lid.copy()
        bmesh.ops.bisect_plane(half, geom=[*half.verts, *half.edges, *half.faces], plane_co=(s * .002, 0, 0),
                               plane_no=(-s, 0, 0), clear_outer=True)
        solidify(half, .006)
        append(closed, half)
        edge = max((v.co for v in half.verts), key=lambda c: s * c.x).copy()
        append(doors, half, Matrix.Translation(edge) @ Matrix.Rotation(math.radians(-s * 100), 4, "Y") @ Matrix.Translation(-edge))
        half.free()
    lid.free()
    new_object("TailWheelDoors", doors, "airframe", obj("GearTail"), tag=6)
    new_object("TailWheelDoorsClosed", closed, "airframe", empty("GearStowedTail", TAIL_PIVOT), tag=6)


def empty(name: str, at: Sequence[float]) -> bpy.types.Object:
    o = bpy.data.objects.new(name, None)
    bpy.data.collections["Exterior"].objects.link(o)
    o.location = at
    bpy.context.view_layer.update()
    return o


def bay(lid: bmesh.types.BMesh, ceiling: Callable[[Vector], Vector]) -> bmesh.types.BMesh:
    """Walls and roof of a wheel bay above a cut-out, seen from below."""
    rim = max(boundary_loops(lid), key=len)
    pts = [v.co.copy() for v in rim]
    out = bmesh.new()
    add_loft(out, [pts, [ceiling(p) for p in pts]], cap_start=False)
    bmesh.ops.triangulate(out, faces=[f for f in out.faces if len(f.verts) > 4])
    out.normal_update()
    mid = sum(pts, Vector()) / len(pts)
    for f in out.faces:
        c = f.calc_center_median()
        inward = Vector((mid.x - c.x, mid.y - c.y, 0)) if abs(f.normal.z) < .7 else Vector((0, 0, -1))
        if f.normal.dot(inward) < 0:
            f.normal_flip()
    return out


# --- Y3-2, Y3-9: canopy ---------------------------------------------------------------------------------

CREST = pchip([(.592, .552), (.54, .584), (.475, .622), (.40, .666), (.33, .710), (.275, .746), (.235, .770),
               (.20, .786), (.165, .797), (.08, .807), (-.05, .812), (-.25, .812), (-.45, .805), (-.60, .790),
               (-.75, .765), (-.95, .716), (-1.08, .664), (-1.20, .604)])
FOOT = pchip([(.592, .550), (.55, .538), (.50, .518), (.43, .492), (.35, .470), (.26, .454), (.165, .446), (-.60, .446),
              (-.80, .454), (-.93, .470), (-1.03, .496), (-1.10, .528), (-1.16, .568), (-1.20, .600)])
CROWN_R = .150
TOP_DECK = pchip([(1.2, .534), (.585, .556), (0, .575), (-1.19, .604)])   # skin on the centre line


class CanopyShape:
    """Inverted-U section: straight sides leaning in, small round crown (photographs), standing on the skin."""

    def __init__(self) -> None:
        self.skin = fuselage_bvh()
        # The hood section in unit width and height; windscreen and rear glazing are the same shape, scaled.
        w, h = .345, CREST(-.1) - FOOT(-.1)
        dz, dist = CROWN_R - h, math.hypot(w, h - CROWN_R)
        t = math.pi / 2 - (math.atan2(dz, w) + math.acos(CROWN_R / dist))
        arc = [(CROWN_R * math.sin(t * i / 24), h - CROWN_R + CROWN_R * math.cos(t * i / 24)) for i in range(25)]
        ex, ez = arc[-1]
        self.unit = [(x / w, z / h) for x, z in arc + [(ex + (w - ex) * i / 12, ez * (1 - i / 12)) for i in range(1, 13)]]

    def foot(self, y: float) -> tuple[float, float]:
        z = FOOT(y)
        hit = self.skin.ray_cast(Vector((1.0, y, z)), Vector((-1, 0, 0)), 1.0)[0]
        return (hit.x if hit else .01) + .003, z - .003

    def section(self, y: float) -> list[tuple[float, float]]:
        """Starboard half from the crown (x = 0) down to the skin."""
        w, zf = self.foot(y)
        h = max(CREST(y) - zf, .004)
        return [(w * u, zf + h * v) for u, v in self.unit]

    def ring(self, y: float, n: int = 11) -> list[Vector]:
        """Port foot over the crown to the starboard foot, 2n+1 points at equal arc length."""
        h = self.section(y)
        ln = [0.0]
        for a, b in zip(h, h[1:]):
            ln.append(ln[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
        half = []
        for i in range(1, n + 1):
            t = ln[-1] * i / n
            k = next(j for j in range(1, len(ln)) if t <= ln[j] + 1e-9)
            f = (t - ln[k - 1]) / max(ln[k] - ln[k - 1], 1e-9)
            half.append((h[k - 1][0] + f * (h[k][0] - h[k - 1][0]), h[k - 1][1] + f * (h[k][1] - h[k - 1][1])))
        return [Vector((-x, y, z)) for x, z in reversed(half)] + [Vector((0, y, h[0][1]))] + [Vector((x, y, z)) for x, z in half]

    def normal(self, p: Vector) -> Vector:
        """Outward direction, good enough to give frames a thickness."""
        e = .01
        dzdy = (CREST(p.y + e) - CREST(p.y - e)) / (2 * e)
        lean = Vector((0, -dzdy, 1)).normalized()
        cz = FOOT(p.y) + .62 * (CREST(p.y) - FOOT(p.y))
        if p.z >= cz:
            side = Vector((p.x, 0, max(p.z - cz, .01))).normalized()
        else:
            side = Vector((math.copysign(1, p.x), 0, .45)).normalized()
        k = max(side.z, 0)
        return (side + lean * k * .8).normalized()


def frame_strip(bm: bmesh.types.BMesh, shape: CanopyShape, a: Sequence[Vector], b: Sequence[Vector],
                out: float = .0045, depth: float = .010) -> None:
    """Flat metal strip between two curves on the glass."""
    rings = []
    for p, q in zip(a, b):
        n = (shape.normal(p) + shape.normal(q)).normalized()
        rings.append([p + n * out, q + n * out, q + n * (out - depth), p + n * (out - depth)])
    add_loft(bm, rings)


def canopy() -> None:
    """Y3-2, Y3-9: windscreen, hood and rear glazing 0.525 m further forward, with the real section.

    The donor canopy was a half-circle on tubes. The glass is lofted afresh on the moved opening:
    one-piece blown windscreen, sliding hood y .15..-.50, one-piece rear glazing, flat steel frames.
    """
    shape = CanopyShape()
    spans = {"Canopy": [.587, .575, .555, .53, .50, .46, .42, .38, .34, .30, .27, .245, .22, .20, .18, .165],
             "CanopyHoodGlass": [.150, .08, -.02, -.15, -.28, -.40, -.50],
             "RearCanopyGlass": [-.510, -.56, -.62, -.69, -.77, -.85, -.93, -1.0, -1.06, -1.11, -1.15, -1.18]}
    for name, ys in spans.items():
        bm = bmesh.new()
        add_loft(bm, [shape.ring(y) for y in ys], closed=False)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        bm.normal_update()
        for f in bm.faces:
            c = f.calc_center_median()
            if f.normal.dot(shape.normal(c)) < 0:
                f.normal_flip()
        if name == "CanopyHoodGlass":
            place("CanopyHood", (0, -.733 + CANOPY_DY, .607))
        replace_mesh(name, bm, "glass", smooth_deg=60)

    def bow(bm: bmesh.types.BMesh, y0: float, y1: float, **kw) -> None:
        frame_strip(bm, shape, shape.ring(y0), shape.ring(y1), **kw)

    def sill(bm: bmesh.types.BMesh, ys: Sequence[float], height: float = .028) -> None:
        for s in (0, -1):
            low, high = [], []
            for y in ys:
                r = shape.ring(y, 40)
                r = r if s == 0 else r[::-1]
                low.append(r[0])
                run, k = 0.0, 0
                while run < height and k < 39:
                    run += (r[k + 1] - r[k]).length
                    k += 1
                high.append(r[k])
            frame_strip(bm, shape, low, high)

    front = [.583, .57, .55, .52, .48, .43, .37, .30, .24, .18]
    bm = bmesh.new()
    bow(bm, .200, .154)
    sill(bm, front)
    replace_mesh("WindscreenFrame", bm, "airframe", tag=4)
    bm = bmesh.new()
    bow(bm, .158, .116, out=.007, depth=.012)
    bow(bm, -.462, -.508, out=.007, depth=.012)
    sill(bm, [.155, .0, -.15, -.30, -.504], .034)
    for s in (-1, 1):  # outside handle
        p = [Vector((s * .331, y, .497)) for y in (.055, .0)]
        add_tube(bm, [p[0] + Vector((-s * .01, 0, 0)), p[0] + Vector((s * .014, -.008, 0)), p[1] + Vector((s * .014, .008, 0)),
                      p[1] + Vector((-s * .01, 0, 0))], .005, 6)
    replace_mesh("CanopyHoodFrame", bm, "airframe", tag=4)
    bm = bmesh.new()
    bow(bm, -.502, -.545)
    # Subtle rear teardrop glazing splice arch (Belgrade #52 / Le Bourget c/n 2530)
    bow(bm, -.845, -.865, out=.0035, depth=.007)
    sill(bm, [-.505, -.62, -.72, -.82, -.92, -1.0, -1.07, -1.12, -1.16, -1.178])
    replace_mesh("RearCanopyFrame", bm, "airframe", tag=4)

    for n in ("CanopyFrameLegacy", "CockpitInterior", "FallbackFloor", *(o.name for o in bpy.data.objects if o.name.startswith("Needle"))):
        move(obj(n), (0, CANOPY_DY, 0))


# --- wing and undercarriage --------------------------------------------------------------------------------

def shift_wing() -> None:
    """Y3-4: the whole wing goes 0.14 m forward, as in both drawings, and loses the old gear parts.

    The wing skin loses the part inside the cockpit; the old wheel bays are closed with a smooth patch.
    """
    st = "ExteriorStatic"
    edit_islands(st, lambda lo, hi, m: hi.z < .2 and (
        (hi.y - lo.y > 1.4 and hi.x - lo.x < .7 and lo.z < -.9)                    # radiator bath
        or (hi.x - lo.x < .03 and hi.z < -.4 and lo.z < -.7)                       # wheel-bay doors
        or (hi.x - lo.x < .03 and lo.y < -3.9)                                     # tail-wheel doors
        or (.40 < min(abs(lo.x), abs(hi.x)) and max(abs(lo.x), abs(hi.x)) < .84 and lo.y > .7)))  # oil-cooler inlets
    edit_islands(st, lambda lo, hi, m: hi.z < .2 and lo.y > -3, Vector((0, WING_DY, 0)))
    for n in ("AileronL", "AileronR", "FlapL", "FlapR"):
        move(obj(n), (0, WING_DY, 0))
    hw = "ExteriorHardware"
    edit_islands(hw, lambda lo, hi, m: m in ("wheel_well", "rad_core") or (m == "metal_strut" and lo.x > 1.5))
    edit_islands(hw, lambda lo, hi, m: m.endswith("_lens"), Vector((0, WING_DY, 0)))
    with world_bmesh(obj(st)) as bm:
        bmesh.ops.remove_doubles(bm, verts=[v for v in bm.verts if abs(v.co.x) < 2.5 and v.co.z < .2], dist=2e-4)
        inside = [f for f in bm.faces if f.normal.z > 0 and all(abs(v.co.x) < .33 and -.75 < v.co.y < .9 and v.co.z < .2 for v in f.verts)]
        bmesh.ops.delete(bm, geom=inside, context="FACES")
        for s in (-1, 1):
            close_old_bay(bm, s)


def close_old_bay(bm: bmesh.types.BMesh, s: int) -> None:
    """Replace the lower wing skin around the old wheel bay with a thin-plate patch through its surroundings."""
    from mathutils.geometry import delaunay_2d_cdt
    x0, x1, y0, y1 = .40, 1.42, .40, 1.06
    lower = [f for f in bm.faces if f.normal.z < -.3 and .2 < s * f.calc_center_median().x < 1.9 and f.calc_center_median().z < .2
             and 0.0 < f.calc_center_median().y < 1.45]
    ring = {v for f in lower for v in f.verts if not (x0 < s * v.co.x < x1 and y0 < v.co.y < y1)
            and x0 - .25 < s * v.co.x < x1 + .3 and y0 - .3 < v.co.y < y1 + .25}
    data = np.array([v.co[:] for v in ring])[:: max(1, len(ring) // 400)]
    p = data[:, :2]
    r2 = ((p[:, None] - p[None]) ** 2).sum(-1)
    k = np.where(r2 > 0, r2 * np.log(np.maximum(r2, 1e-12)), 0.0) + np.eye(len(p)) * 1e-4
    q = np.c_[np.ones(len(p)), p]
    sol = np.linalg.solve(np.block([[k, q], [q.T, np.zeros((3, 3))]]), np.r_[data[:, 2], np.zeros(3)])

    def z_at(x: float, y: float) -> float:
        d = ((p - (x, y)) ** 2).sum(-1)
        return float((np.where(d > 0, d * np.log(np.maximum(d, 1e-12)), 0.0) * sol[:-3]).sum() + sol[-3] + sol[-2] * x + sol[-1] * y)

    box = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    planes = prism(box if s > 0 else [(-x, y) for x, y in reversed(box)])
    bmesh.ops.delete(bm, geom=convex_cut(bm, lower, planes), context="FACES")
    on = lambda v: (abs(s * v.co.x - x0) < 2e-4 or abs(s * v.co.x - x1) < 2e-4 or abs(v.co.y - y0) < 2e-4 or abs(v.co.y - y1) < 2e-4)         and x0 - 1e-3 < s * v.co.x < x1 + 1e-3 and y0 - 1e-3 < v.co.y < y1 + 1e-3
    near = lambda v: abs(v.co.z - z_at(v.co.x, v.co.y)) < .03
    rim = [v for v in bm.verts if on(v) and near(v) and any(e.is_boundary for e in v.link_edges)]
    # Order the rim around the rectangle.
    cx, cy = s * (x0 + x1) / 2, (y0 + y1) / 2
    rim.sort(key=lambda v: math.atan2((v.co.y - cy) / (y1 - y0), (v.co.x - cx) / (x1 - x0)))
    pts = [(v.co.x, v.co.y) for v in rim]
    grid = [(s * (x0 + (x1 - x0) * i / 9), y0 + (y1 - y0) * j / 7) for i in range(1, 9) for j in range(1, 7)]
    n = len(pts)
    cv, _, cf, orig, _, _ = delaunay_2d_cdt([Vector(t) for t in pts + grid], [(i, (i + 1) % n) for i in range(n)], [], 1, 1e-5)
    vs = []
    for c, o in zip(cv, orig):
        src = next((i for i in o if i < n), None)
        vs.append(rim[src] if src is not None else bm.verts.new((c.x, c.y, z_at(c.x, c.y))))
    for f in cf:
        t = [vs[i] for i in f]
        if len(set(t)) == 3:
            face = bm.faces.new(t)
            face.normal_update()
            if face.normal.z > 0:
                face.normal_flip()
    lay = bm.faces.layers.float.get("part_tag") or bm.faces.layers.int.get("part_tag")
    print(f"[yak3] old wheel bay {s:+d}: rim {n}, patch {len(cf)} faces, tag layer on faces: {lay is not None}")


def skin_part(points: Sequence[tuple[float, float]], s: int) -> list[tuple[Vector, Vector]]:
    return prism(points if s > 0 else [(-x, y) for x, y in reversed(points)])


def main_gear() -> None:
    """Y3-1, Y3-4: legs 0.46 m longer, wheels 0.48 m further forward, track 3.2 m, new bays and doors.

    The bay lids are cut from the wing's own lower skin. Swung back by the retraction angle they become
    the leg fairing and wheel cover, so the doors are flush when the gear is up by construction.
    """
    circle = [(WELL_C[0] + WELL_R * math.cos(math.tau * (i + .5) / 36), WELL_C[1] + WELL_R * math.sin(math.tau * (i + .5) / 36))
              for i in range(36)]
    top = BVHTree.FromBMesh(_bm(obj("ExteriorStatic")))
    for s, side in ((-1, "L"), (1, "R")):
        mir = Matrix.Diagonal((s, 1, 1, 1))
        pivot, axle = mir @ LEG_PIVOT, mir @ AXLE
        for n, at in ((f"GearAssembly{side}", pivot), (f"GearMain{side}", pivot), (f"GearOleo{side}", pivot), (f"GearOleoPiston{side}", axle)):
            place(n, at)

        with world_bmesh(obj("ExteriorStatic")) as bm:
            low = lambda: [f for f in bm.faces if f.normal.z < -.3 and f.calc_center_median().z < .2
                           and 0 < s * f.calc_center_median().x < 2.3 and .2 < f.calc_center_median().y < 1.8]
            wheel = convex_cut(bm, low(), skin_part(circle, s))
            lay = bm.faces.layers.int["cut"]
            keep = bm.faces.layers.int.get("lid") or None
            if keep is None:
                bm.faces.index_update()
                ids = [f.index for f in wheel]
                keep = bm.faces.layers.int.new("lid")
                bm.faces.ensure_lookup_table()
                wheel = [bm.faces[i] for i in ids]
            for f in bm.faces:
                f[keep] = 0
            for f in wheel:
                f[keep] = 1
            leg = convex_cut(bm, [f for f in low() if not f[keep]], skin_part(TROUGH, s))
            for f in leg:
                f[keep] = 1
            lid = detach(bm, [f for f in bm.faces if f[keep]])
        bmesh.ops.remove_doubles(lid, verts=lid.verts, dist=2e-4)
        bmesh.ops.dissolve_limit(lid, angle_limit=math.radians(1.5), verts=lid.verts, edges=lid.edges, use_dissolve_boundaries=False)
        bmesh.ops.triangulate(lid, faces=lid.faces)

        def ceiling(p: Vector) -> Vector:
            hit = top.ray_cast(Vector((p.x, p.y, 1)), Vector((0, 0, -1)), 3)[0]
            return Vector((p.x, p.y, min((hit.z if hit else -.2) - .025, p.z + .27)))

        new_object(f"WheelBay{side}", bay(lid, ceiling), "wheel_well.001", smooth_deg=30)

        # Doors: thin panels with a 4 mm gap, first as they lie when closed.
        panels = []
        for a, b in ((-9, DOOR_SPLIT[0]), DOOR_SPLIT, (DOOR_SPLIT[1], 9)):
            part = lid.copy()
            for x, no in ((a + .003, -1), (b - .003, 1)):
                bmesh.ops.bisect_plane(part, geom=[*part.verts, *part.edges, *part.faces], plane_co=(s * x, 0, 0),
                                       plane_no=(s * no, 0, 0), clear_outer=True)
            solidify(part, .010)
            panels.append(part)
        # A lip behind the split, so no daylight shows between the wheel cover and the strut fairing.
        lip = lid.copy()
        for x, no in ((DOOR_SPLIT[1] - .02, -1), (DOOR_SPLIT[1] + .02, 1)):
            bmesh.ops.bisect_plane(lip, geom=[*lip.verts, *lip.edges, *lip.faces], plane_co=(s * x, 0, 0),
                                   plane_no=(s * no, 0, 0), clear_outer=True)
        bmesh.ops.translate(lip, verts=lip.verts, vec=(0, 0, .0095))
        solidify(lip, .004)
        lid.free()
        closed = bmesh.new()
        for part in panels:
            append(closed, part)
        stow = empty(f"GearStowed{side}", pivot)
        new_object(f"GearDoorsClosed{side}", closed, "airframe", stow, tag=6)

        out = Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(-s * STOW_DEG), 4, "Y") @ Matrix.Translation(-pivot)
        fairing = bmesh.new()
        append(fairing, panels[1], out)
        append(fairing, panels[2], out)
        append(fairing, lip, out)
        replace_mesh(f"GearDoors{side}", fairing, "airframe", tag=6)
        inner = bmesh.new()
        hinge = min((v.co for v in panels[0].verts), key=lambda c: s * c.x).copy()
        append(inner, panels[0], Matrix.Translation(hinge) @ Matrix.Rotation(math.radians(s * 80), 4, "Y") @ Matrix.Translation(-hinge))
        # They close with the gear: the tail leg's node is the only other one that hides on retraction.
        new_object(f"WheelBayDoor{side}", inner, "airframe", obj("GearTail"), tag=6)
        for part in panels:
            part.free()
        leg_mesh(side, mir)


def _bm(o: bpy.types.Object) -> bmesh.types.BMesh:
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.transform(o.matrix_world)
    return bm


def leg_mesh(side: str, mir: Matrix) -> None:
    """Oleo leg, half fork on the inboard side, scissor link in front, side brace."""
    bm = bmesh.new()
    foot = Vector((1.640, 0.995, -1.045))
    d = (foot - LEG_PIVOT)
    at = lambda t: LEG_PIVOT + d * t
    add_tube(bm, [at(-.03), at(.66)], .050, 16)
    add_tube(bm, [at(.62), at(.68)], .060, 16)
    add_tube(bm, [at(.66), at(1.0)], .036, 14)
    add_tube(bm, [at(.95), at(1.03)], .050, 14)
    add_tube(bm, [at(-.01) + Vector((0, -.11, 0)), at(-.01) + Vector((0, .10, 0))], .042, 12)
    add_tube(bm, [foot + Vector((.02, 0, 0)), Vector((1.565, 1.005, -1.075)), Vector((1.495, 1.025, -1.135)), Vector((1.478, 1.050, -1.27)),
                  Vector((1.482, AXLE.y, AXLE.z))], [.038, .038, .036, .032, .030], 12)
    add_tube(bm, [Vector((1.462, AXLE.y, AXLE.z)), Vector((1.655, AXLE.y, AXLE.z))], .032, 12)
    ahead = Vector((-.01, .115, -.015))
    for dx in (-.026, .026):  # scissor link
        o = Vector((dx, .03, 0))
        add_tube(bm, [at(.67) + o, at(.83) + ahead + o * .5], .010, 6)
        add_tube(bm, [at(.83) + ahead + o * .5, at(.97) + o], .010, 6)
    add_tube(bm, [at(.83) + ahead + Vector((-.03, 0, 0)), at(.83) + ahead + Vector((.03, 0, 0))], .013, 8)
    add_tube(bm, [at(.34) + Vector((-.01, -.05, 0)), at(.34) + Vector((-.01, .05, 0))], .024, 8)
    for z, t in ((.28, .30), (.58, .58)):  # fairing brackets
        p = at(t)
        add_tube(bm, [p, Vector((1.765, p.y - .06, p.z))], .010, 6)
    out = bmesh.new()
    append(out, bm, mir)
    bm.free()
    replace_mesh(f"StrutMesh{side}", out, "metal_strut")
    # The side brace is hinged in the wing. On the leg it would swing out through the upper skin during
    # retraction, so it hangs under GearTail like the inner wheel doors and folds up into the well.
    brace, out = bmesh.new(), bmesh.new()
    add_tube(brace, [at(.34) + Vector((-.04, 0, 0)), Vector((1.30, .86, -.42))], .022, 10)
    append(out, brace, mir)
    brace.free()
    new_object(f"LegBrace{side}", out, "metal_strut", obj("GearTail"))


# --- Y3-3: ventral radiator ---------------------------------------------------------------------------------

BATH_Z = pchip([(-.55, -.808), (-.66, -.832), (-.80, -.840), (-.95, -.834), (-1.20, -.806), (-1.43, -.766), (-1.50, -.744), (-1.70, -.656), (-1.88, -.578)])
BATH_W = pchip([(-.36, .322), (-.55, .336), (-1.0, .336), (-1.43, .316), (-1.70, .282), (-1.88, .248)])
BATH_TOP = pchip([(-.36, -.47), (-.70, -.43), (-1.0, -.40), (-1.2, -.38), (-1.88, -.36)])
FLAP_H = .068          # sleek tapered outlet flap with fixed cheeks above it


def bath_section(skin: BVHTree, y: float, inset: float = 0.0, rake: float = 0.0, n: int = 8,
                 lo: float = -9.0, hi: float = 9.0) -> list[Vector]:
    """Open U from port to starboard: sides that meet the fuselage, rounded bottom corners.

    ``rake`` leans the ring back towards the bottom (the inlet). lo/hi clip to the flap or the cheeks,
    measured up from the bottom.
    """
    w, zt = BATH_W(y) - inset, BATH_TOP(y)
    zb = BATH_Z(y - rake * .196) + inset
    r = .11 - inset * .6
    hit = skin.ray_cast(Vector((1.0, y, zt)), Vector((-1, 0, 0)), 1.0)[0]
    xt = min(w, (hit.x if hit else w) - .008) if y < -.95 else w
    zs = zb + r
    half = [(xt + (w - xt) * math.sin(math.pi / 2 * t), zt + (zs - zt) * t) for t in (0, .2, .4, .6, .8)]
    half += [(w - r + r * math.cos(t), zs - r * math.sin(t)) for t in (math.pi / 2 * i / n for i in range(n + 1))]
    half += [((w - r) * .5, zb), (0.0, zb)]
    if lo > -9 or hi < 9:
        a, b = zb + lo, zb + hi
        cut = []
        for (x0, z0), (x1, z1) in zip(half, half[1:]):
            if z0 >= b >= z1 and z0 > z1:
                cut.append((x0 + (x1 - x0) * (z0 - b) / (z0 - z1), b))
            if a <= z1 <= b:
                cut.append((x1, z1))
            if z0 > a >= z1 and lo > 0:
                cut.append((x0 + (x1 - x0) * (z0 - a) / (z0 - z1), a))
        half = ([half[0]] if hi >= 9 else []) + cut
        # Same number of points at every station, evenly spread.
        ln = [0.0]
        for p, q in zip(half, half[1:]):
            ln.append(ln[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
        out = []
        for i in range(9):
            t = ln[-1] * i / 8
            k = next(j for j in range(1, len(ln)) if t <= ln[j] + 1e-9)
            f = (t - ln[k - 1]) / max(ln[k] - ln[k - 1], 1e-9)
            out.append((half[k - 1][0] + f * (half[k][0] - half[k - 1][0]), half[k - 1][1] + f * (half[k][1] - half[k - 1][1])))
        half = out
    pt = lambda x, z: Vector((x, y - rake * max(-.66 - z, 0) * 1.1, z))
    if lo > 0:  # cheek, starboard side only
        return [pt(x, z) for x, z in half]
    return [pt(-x, z) for x, z in half] + [pt(x, z) for x, z in reversed(half[:-1])]


def orient(bm: bmesh.types.BMesh, faces: Sequence[bmesh.types.BMFace], out: Callable[[Vector], Vector]) -> None:
    bm.normal_update()
    for f in faces:
        if f.normal.dot(out(f.calc_center_median())) < 0:
            f.normal_flip()


def radiator() -> None:
    """Y3-3: bath 0.65 m further aft and 0.11 m shallower, raked mouth with a round lip, flap hinge y -1.43."""
    skin = fuselage_bvh()
    axis = lambda c: Vector((c.x, 0, min(c.z + .60, 0)))
    bm = bmesh.new()
    lip = [(-.375, .0), (-.364, .004), (-.357, .013), (-.357, .025), (-.364, .035), (-.385, .042), (-.45, .046), (-.60, .048), (-.76, .048)]
    outer = [(-1.43, 0), (-1.30, 0), (-1.15, 0), (-.99, 0), (-.85, .1), (-.72, .35), (-.60, .65), (-.50, .88), (-.42, .98)]
    shell = add_loft(bm, [bath_section(skin, y, 0, k) for y, k in outer] + [bath_section(skin, y, i, 1) for y, i in lip[:4]], closed=False)
    orient(bm, shell, axis)
    duct = add_loft(bm, [bath_section(skin, y, i, k) for (y, i), k in zip(lip[3:], (1, 1, 1, .9, .5, 0))], closed=False)
    orient(bm, duct, lambda c: -axis(c))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    aft = (-1.43, -1.54, -1.65, -1.76, -1.88)
    for s in (-1, 1):  # fixed cheeks beside the flap
        part = bmesh.new()
        faces = add_loft(part, [[Vector((s * p.x, p.y, p.z)) for p in bath_section(skin, y, 0, lo=FLAP_H + .002)] for y in aft], closed=False)
        orient(part, faces, axis)
        solidify(part, .009)
        append(bm, part)
        part.free()
    new_object("RadiatorBath", bm, "airframe", tag=6, smooth_deg=50)

    core = bmesh.new()
    for y, face in ((-.75, 1), (-1.38, -1)):
        f = core.faces.new([core.verts.new(p) for p in bath_section(skin, y, .03)])
        orient(core, [f], lambda c, face=face: Vector((0, face, 0)))
    bmesh.ops.triangulate(core, faces=core.faces)
    new_object("RadiatorMatrix", core, "rad_core", smooth_deg=None)

    flap = bmesh.new()
    # Slight 6 mm overlap at hinge closes side-silhouette daylight slit cleanly
    faces = add_loft(flap, [bath_section(skin, y, 0, hi=FLAP_H) for y in (-1.424, *aft[1:])], closed=False)
    orient(flap, faces, axis)
    solidify(flap, .009)
    place("RadiatorFlap", (0, RAD_HINGE_Y, BATH_Z(RAD_HINGE_Y) + .004))
    replace_mesh("RadiatorFlap", flap, "airframe", tag=6, smooth_deg=50)


# --- Y3-8, Y3-9: pitot, aerial, oil-cooler inlets, propeller ------------------------------------------------------

def leading_edge(bvh: BVHTree, x: float, z0: float) -> Vector:
    best = Vector((x, -9, z0))
    for i in range(-12, 13):
        hit = bvh.ray_cast(Vector((x, 4, z0 + i * .01)), Vector((0, -1, 0)), 8)[0]
        if hit and hit.y > best.y:
            best = hit
    return best


def pitot() -> None:
    """EXT-09: slender realistic Yak-3 port-wing pitot tube (1.1 cm root tapering to 5.5 mm tip)."""
    bvh = BVHTree.FromBMesh(_bm(obj("ExteriorStatic")))
    le = leading_edge(bvh, -3.42, -.10)
    print("[yak3] pitot root", tuple(round(c, 3) for c in le))
    bm = bmesh.new()
    p = lambda y, dz=0.0: Vector((le.x, y, le.z + dz))
    add_tube(bm, [p(le.y - .05), p(le.y + .04), p(le.y + .14), p(le.y + .34), p(le.y + .48)], [.011, .010, .0078, .0065, .0050], 12)
    add_tube(bm, [p(le.y + .335), p(le.y + .352)], .0090, 12)
    new_object("PitotTube", bm, "gun_metal")


def aerial() -> None:
    """EXT-08: sleek aerial wire from fin leading edge into low-profile flush rear-canopy grommet."""
    a, b = Vector((0, FIN_LE(1.37) + .004, 1.37)), Vector((0, -.93, CREST(-.93) + .010))
    bm = bmesh.new()
    pts = [a.lerp(b, t) + Vector((0, 0, -.016 * 4 * t * (1 - t))) for t in (0, .04, .25, .5, .75, .97, 1)]
    add_tube(bm, pts, .0020, 5)
    for t, r in ((.035, .007), (.965, .006)):
        c = a.lerp(b, t)
        d = (b - a).normalized() * .018
        add_tube(bm, [c - d, c - d * .5, c + d * .5, c + d], [r * .5, r, r, r * .5], 8)
    # Compact low-profile 1.0 cm lead-in grommet (no tall chimney peg)
    add_tube(bm, [Vector((0, -.93, CREST(-.93) - .005)), Vector((0, -.93, CREST(-.93) + .011))], [.008, .0045], 8)
    new_object("AerialWire", bm, "dark")


INLET_X, INLET_Z, INLET_RX, INLET_RZ = .508, -.440, .206, .073


def oil_inlets() -> None:
    """EXT-06 / R1-06: wide flush elliptical wing-root oil-cooler mouths blended into fuselage fillet."""
    n = 32
    for s in (-1, 1):
        o = obj("ExteriorStatic")
        bvh = BVHTree.FromBMesh(_bm(o))
        le = pchip([(x, leading_edge(bvh, s * x, INLET_Z).y) for x in (.26, .32, .38, .44, .50, .56, .62, .68, .76)])
        ring = lambda rx, rz, dy: [
            Vector((s * (INLET_X + rx * math.copysign(abs(math.cos(t)) ** .84, math.cos(t))),
                    le(INLET_X + rx * math.cos(t)) + dy, INLET_Z + rz * math.sin(t))) for t in (math.tau * (i + .5) / n for i in range(n))]
        with world_bmesh(o) as bm:
            near = [f for f in bm.faces if .24 < s * f.calc_center_median().x < .82 and 1.30 < f.calc_center_median().y < 1.84
                    and f.calc_center_median().z < 0]
            pts = [(p.x, p.z) for p in ring(INLET_RX - .010, INLET_RZ - .010, 0)]
            a, b = (Vector((s * x, le(x) - .065, 0)) for x in (.29, .73))
            back = Vector((a.y - b.y, b.x - a.x, 0)) * -s  # nothing further aft than the new lip reaches
            planes = prism(pts if s > 0 else pts[::-1], (0, 2)) + [(a, back.normalized())]
            bmesh.ops.delete(bm, geom=convex_cut(bm, near, planes), context="FACES")
        bm = bmesh.new()
        # Smoothly faired flush intake duct: blends seamlessly into fuselage-wing fillet with zero sleeve step
        prof = [(.214, .046, -.26), (.211, .062, -.14), (.209, .072, -.04), (.206, .073, .003), (.199, .068, .013), (.190, .062, .014),
                (.182, .057, .006), (.176, .053, -.02), (.173, .051, -.08), (.170, .050, -.14)]
        rings = [ring(rx, rz, dy) for rx, rz, dy in prof]
        faces = add_loft(bm, rings, closed=True, cap_start=False, cap_end=False)
        mid = Vector((s * INLET_X, 0, INLET_Z))
        m = len(faces)
        bm.normal_update()
        for i, f in enumerate(faces):
            c = f.calc_center_median()
            radial = Vector((c.x - mid.x, 0, c.z - mid.z)).normalized()
            band = i // n
            want = radial if band < 3 else Vector((0, 1, 0)) if band < 6 else -radial
            if f.normal.dot(want) < 0:
                f.normal_flip()
        assert m == n * (len(prof) - 1)
        new_object(f"OilInlet{'R' if s > 0 else 'L'}", bm, "airframe", tag=1, smooth_deg=60)
        core = bmesh.new()
        back = ring(.172, .051, -.13)
        f = core.faces.new([core.verts.new(p) for p in back])
        orient(core, [f], lambda c: Vector((0, 1, 0)))
        bmesh.ops.triangulate(core, faces=core.faces)
        new_object(f"OilMatrix{'R' if s > 0 else 'L'}", core, "rad_core", smooth_deg=None)
        # Thin dark-painted vertical internal splitter recessed cleanly inside the intake throat
        web = bmesh.new()
        yl = le(INLET_X)
        add_box(web, (s * INLET_X, yl - .068, INLET_Z), (.007, .110, 2 * INLET_RZ - .032))
        new_object(f"OilSplitter{'R' if s > 0 else 'L'}", web, "dark", smooth_deg=30)


def propeller() -> None:
    """Y3-9: three clean VISh-105 blades (3.0 m, round tips) in place of the ragged donor blades."""
    chord = pchip([(.20, .125), (.32, .165), (.50, .222), (.75, .262), (.95, .270), (1.15, .254), (1.30, .218), (1.40, .170), (1.46, .115),
                   (1.49, .058), (1.499, .016)])
    thick = pchip([(.20, .50), (.32, .32), (.50, .19), (.80, .115), (1.2, .08), (1.5, .06)])
    hub = obj("Propeller").matrix_world.translation.copy()
    bm = bmesh.new()
    prof = [(1.0, .0), (.86, .30), (.66, .47), (.42, .50), (.20, .38), (.06, .20), (.0, .0), (.06, -.10), (.20, -.17), (.42, -.20), (.66, -.17), (.86, -.09)]
    for blade in range(3):
        rot = Matrix.Rotation(math.tau * blade / 3, 4, "Y")
        rings = []
        for r in (.16, .24, .34, .48, .64, .80, .96, 1.10, 1.22, 1.32, 1.39, 1.44, 1.47, 1.488, 1.497, 1.5):
            c, th = chord(r), thick(r) * chord(r)
            pitch = math.atan(1.125 * math.tan(math.radians(27)) / max(r, .25))
            # Leading edge to +x for the blade that points up: clockwise seen from the cockpit.
            e, up = Vector((math.cos(pitch), math.sin(pitch), 0)), Vector((-math.sin(pitch), math.cos(pitch), 0))
            rings.append([hub + rot @ (e * (c * (.42 - u)) + up * (th * v) + Vector((0, .035, r))) for u, v in prof])
        add_loft(bm, rings)
    replace_mesh("PropellerBlades", bm, "prop_blade", smooth_deg=50)


def trim_tab() -> None:
    """EXT-12: slim authentic sheet-metal fixed rudder trim tab."""
    bm = bmesh.new()
    zs = (.46, .475, .56, .65, .74, .815, .83)
    rings = [[(s * .0022, RUDDER_TE(z) + (.024 if k == 0 else -.016 * (0.45 if z in (.46, .83) else 1.0)), z)
              for k, s in ((0, -1), (0, 1), (1, 1), (1, -1))] for z in zs]
    add_loft(bm, rings)
    new_object("RudderTab", bm, "airframe", obj("Rudder"), tag=2)


def control_surface_shading() -> None:
    """Hinge edges stay sharp, the skins smooth."""
    for n in ("AileronL", "AileronR", "ElevatorL", "ElevatorR", "FlapL", "FlapR"):
        me = obj(n).data
        if "custom_normal" in me.attributes:
            me.attributes.remove(me.attributes["custom_normal"])
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        me.set_sharp_from_angle(angle=math.radians(28))


def preview_gear_down(args) -> None:
    """The fast previews show the aircraft with its wheels down, so hide the closed doors there."""
    if args.fast:
        for o in bpy.data.objects:
            if "Closed" in o.name:
                o.hide_render = True


def main() -> None:
    args = parse_args()
    open_base("yak3")
    reshape_fuselage()
    tail_surfaces()
    tailplane()
    tail_wheel()
    canopy()
    cockpit_decks()
    shift_wing()
    main_gear()
    radiator()
    oil_inlets()
    pitot()
    aerial()
    propeller()
    y3d.rebuild_spinner()
    y3d.rebuild_exhausts_and_guns()
    y3d.refine_exterior_cockpit_and_pilot()
    trim_tab()
    control_surface_shading()
    y3d.clean_control_surfaces_and_gaps()
    preview_gear_down(args)
    finish("yak3", args)


if __name__ == "__main__":
    main()
