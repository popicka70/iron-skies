"""P-39Q-15 refine stage: corrections P39-1..P39-5 of spec 0119 on the frozen base scene.

    flock /tmp/iron-skies-blender.lock blender -b --python tools/blender/refine_p39q.py [-- --fast --shots ...]

Original Iron Skies artwork (Protected, ADR-0015) on CC0 1.0 base geometry by mgg8.
"""

from __future__ import annotations

import os
import sys
from bisect import bisect_right

import numpy as np
from mathutils.geometry import delaunay_2d_cdt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vvs_refine import *  # noqa: E402,F403

ROOT_X = 0.869          # rebuilt wing root ends here; the flap's cove rib stands at 0.870
WING_PARTS = ("ExteriorStatic", "FlapL", "FlapR")
FUSELAGE = ("FuselageFront", "FuselageCenter", "FuselageRear")


# --- helpers --------------------------------------------------------------------------------------

def bvh_of(names, pred=None) -> BVHTree:
    verts, faces = [], []
    for n in names:
        o, base = obj(n), len(verts)
        verts += [o.matrix_world @ v.co for v in o.data.vertices]
        faces += [[base + i for i in p.vertices] for p in o.data.polygons if pred is None or pred(o.matrix_world @ p.center)]
    return BVHTree.FromPolygons(verts, faces)


def table(knots, x: float) -> float:
    """Piecewise-linear lookup; knots sorted by x."""
    xs = [k[0] for k in knots]
    i = min(max(bisect_right(xs, x), 1), len(xs) - 1)
    (x0, y0), (x1, y1) = knots[i - 1], knots[i]
    return y0 + (y1 - y0) * min(max((x - x0) / (x1 - x0), 0.0), 1.0)


def curve_at(knots, x: float) -> float:
    """Monotone cubic lookup (Fritsch-Carlson), for outlines that must not show the knots."""
    xs, ys = [k[0] for k in knots], [k[1] for k in knots]
    x = min(max(x, xs[0]), xs[-1])
    i = min(max(bisect_right(xs, x), 1), len(xs) - 1) - 1
    d = [(ys[k + 1] - ys[k]) / (xs[k + 1] - xs[k]) for k in range(len(xs) - 1)]

    def slope(k: int) -> float:
        if k in (0, len(xs) - 1):
            return d[0 if k == 0 else -1]
        return 0.0 if d[k - 1] * d[k] <= 0 else 2.0 * d[k - 1] * d[k] / (d[k - 1] + d[k])

    h = xs[i + 1] - xs[i]
    t = (x - xs[i]) / h
    return (ys[i] * (1 + 2 * t) * (1 - t) ** 2 + slope(i) * h * t * (1 - t) ** 2
            + ys[i + 1] * t * t * (3 - 2 * t) + slope(i + 1) * h * t * t * (t - 1))


def smooth(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def join_into(target: str, parts: list) -> None:
    """Merge parts into an existing object, keeping its name, transform and parent."""
    o = obj(target)
    parts = [p for p in parts if p is not None]
    bpy.ops.object.select_all(action="DESELECT")
    for p in [o, *parts]:
        p.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.join()
    o.name = target


# --- P39-1 / P39-2: wing root ---------------------------------------------------------------------

# Outline of the root fairing on the fuselage side: height of its upper edge and lower edge over y,
# measured on the side view of the drawing and photo p39q-3, shifted 0.08 m aft like the model's wing.
NOSE_Y, TAIL_Y = 0.760, -2.900
UPPER_EDGE = [(-2.90, -0.580), (-2.87, -0.552), (-2.80, -0.520), (-2.65, -0.475), (-2.45, -0.435), (-2.20, -0.400),
              (-1.80, -0.362), (-1.50, -0.345), (-1.00, -0.332), (-0.50, -0.345), (0.00, -0.375), (0.25, -0.405),
              (0.48, -0.465), (0.62, -0.530), (0.70, -0.585), (0.735, -0.625), (0.752, -0.655), (0.760, -0.690)]
TAIL_LOWER_EDGE = [(-2.90, -0.580), (-2.80, -0.600), (-2.50, -0.635), (-2.20, -0.710)]
BELLY_X = [(-2.20, 0.150), (-1.80, 0.130), (-1.20, 0.140), (0.40, 0.150), (0.62, 0.190)]


class RootSurface:
    """One side of the wing root: ruled by Bezier curves from the wing section at ROOT_X to the fuselage.

    The chordwise parameter runs trailing edge -> top -> leading edge -> bottom -> trailing edge. Behind
    the wing the trailing edge itself turns aft and dies out on the fuselage side, so the fairing and
    the wing are one closed skin.
    """

    N = 28
    SPAN_T = (0.0, 0.10, 0.22, 0.34, 0.45, 0.54, 0.62, 0.70, 0.78, 0.86, 0.93, 1.0)

    def __init__(self, side: int, wing: BVHTree, fuselage: BVHTree):
        self.s, self.wing, self.fus = side, wing, fuselage
        self.y_le = max(self._front(z) for z in np.arange(-0.72, -0.63, 0.004)) - 0.007
        self.y_te, self.z_te = -1.788, -0.7055

    def _front(self, z: float) -> float:
        h = self.wing.ray_cast(Vector((self.s * 0.90, 3.0, z)), Vector((0, -1, 0)))[0]
        return h.y if h else -9.0

    def _wing_z(self, y: float, upper: bool) -> float:
        x = self.s * 0.90
        h = self.wing.ray_cast(Vector((x, y, 1.0 if upper else -3.0)), Vector((0, 0, -1 if upper else 1)))[0]
        return h.z - (0.002 if upper else 0.0045)  # 31 mm of dihedral back to ROOT_X

    def _outer(self, theta: float, upper: bool) -> Vector:
        y = self.y_te + (self.y_le - self.y_te) * 0.5 * (1.0 - math.cos(theta))
        if theta <= 1e-6:
            z = self.z_te
        elif theta >= math.pi - 1e-6:
            z = -0.680
        elif upper:
            z = self._wing_z(min(y, self.y_le - 0.002), True) if y > -1.70 else table([(self.y_te, self.z_te), (-1.70, self._wing_z(-1.70, True))], y)
        else:
            z = self._wing_z(min(y, self.y_le - 0.002), False) if y > -1.18 else table([(self.y_te, self.z_te - 0.001), (-1.18, self._wing_z(-1.18, False))], y)
        return Vector((ROOT_X, y, z))

    def _side_hit(self, y: float, z: float) -> Vector:
        h = self.fus.ray_cast(Vector((self.s * 2.0, y, z)), Vector((-self.s, 0, 0)))[0]
        return Vector((abs(h.x) - 0.012, y, z))

    def _belly_hit(self, y: float, x: float) -> Vector:
        h = self.fus.ray_cast(Vector((self.s * x, y, -3.0)), Vector((0, 0, 1)))[0]
        return Vector((x, y, h.z + 0.012))

    def _inner(self, y_o: float, upper: bool) -> Vector:
        t = max(0.0, (-0.70 - y_o) / (-0.70 - self.y_te))
        k = max(0.0, (y_o - 0.20) / (self.y_le - 0.20))
        y = y_o + (TAIL_Y - self.y_te) * t * t + (NOSE_Y - self.y_le) * k * k
        if upper:
            return self._side_hit(y, curve_at(UPPER_EDGE, y))
        if y <= -2.20:
            return self._side_hit(y, curve_at(TAIL_LOWER_EDGE, y))
        if y <= 0.62:
            return self._belly_hit(y, table(BELLY_X, y))
        a, b = self._belly_hit(0.62, 0.19), self._side_hit(NOSE_Y, -0.690)
        z = a.z + (b.z - a.z) * (1.0 - math.sqrt(max(0.0, 1.0 - ((y - 0.62) / (NOSE_Y - 0.62)) ** 2)))
        return self._side_hit(y, z)

    def curve(self, theta: float, upper: bool) -> list[Vector]:
        o = self._outer(theta, upper)
        r = self._inner(o.y, upper)
        tail = smooth((-0.75 - o.y) / (-0.75 - self.y_te))
        nose = smooth((o.y - 0.18) / (self.y_le - 0.18))
        f = (o.y - self.y_te) / (self.y_le - self.y_te)
        slope = Vector((-1.0, -0.16 + 0.26 * f, -0.070 if upper else -0.125 + 0.05 * tail))
        reach = 0.36 * (1 - tail) * (1 - nose) + 0.27 * tail + 0.22 * nose
        mid = Vector((0.045, 0.0, -0.125)) if upper else Vector((0.22, 0.0, -0.004))
        d = mid * (1 - tail) * (1 - nose) + Vector((0.075, 0.72, -0.085)) * tail + Vector((0.18, -0.03, 0.004)) * nose
        if upper:  # behind the wing the fairing swells instead of hollowing out (p39q-3, -8, -9)
            d += Vector((0.10, 0.0, 0.055)) * 4.0 * tail * (1.0 - tail)
        return [o, o + slope * reach, r + d, r]

    def point(self, ctrl: list[Vector], t: float) -> Vector:
        a, b, c, d = ctrl
        p = a * (1 - t) ** 3 + b * (3 * t * (1 - t) ** 2) + c * (3 * t * t * (1 - t)) + d * t ** 3
        return Vector((self.s * p.x, p.y, p.z))

    def grid(self) -> list[list[Vector]]:
        """rows[chordwise][spanwise]; first and last row are the trailing edge."""
        n = self.N
        th = [(math.pi * i / n, True) for i in range(n + 1)] + [(math.pi * i / n, False) for i in range(n - 1, -1, -1)]
        return [[self.point(c, t) for t in self.SPAN_T] for c in (self.curve(*q) for q in th)]


def flap_chord(x: float, y: float) -> float:
    """Height of the flap's straight lower skin near its inner end."""
    return -0.7665 + (-1.2 - y) * 0.085 + (x - 0.885) * 0.135


def cut_wing_root() -> None:
    """P39-1: the donor's root is a wing panel that runs through the fuselage and ends in a loose tongue,
    with a sausage-shaped body laid over it for the fillet; behind the wing they gape apart."""
    with world_bmesh(obj("ExteriorStatic")) as bm:
        def root(f) -> bool:
            c = f.calc_center_median()
            return c.z < -0.30 and -2.80 < c.y < 0.90 and abs(c.x) < 1.6
        for s in (1, -1):
            faces = [f for f in bm.faces if root(f) and f.calc_center_median().x * s > 0]
            geom = list({v for f in faces for v in f.verts}) + list({e for f in faces for e in f.edges}) + faces
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(s * ROOT_X, 0, 0), plane_no=(1, 0, 0))
        drop = [f for f in bm.faces if root(f) and abs(f.calc_center_median().x) < ROOT_X]
        bmesh.ops.delete(bm, geom=drop, context="FACES")
        for v in bm.verts:  # the cove's end rib had copied the tab as well
            if abs(abs(v.co.x) - 0.870) < 1e-3 and v.co.y < -1.262 and v.co.z < -0.5:
                v.co.z = max(v.co.z, flap_chord(0.885, v.co.y) + 0.002)
    # Radiator side-wall tabs that hung below the panel.
    delete_faces(obj("FuselageRear"), lambda f: abs(f.calc_center_median().x) > 0.5)
    for n in ("FlapL", "FlapR"):  # the flap copied the tab's outline as a lump on its inner end
        with world_bmesh(obj(n)) as bm:
            for v in bm.verts:
                x, y = abs(v.co.x), v.co.y
                if x < 1.10 and -1.58 < y < -1.22:
                    v.co.z = max(v.co.z, flap_chord(x, y))


INLETS = ((0.435, -0.742, 0.215), (0.720, -0.722, 0.235))  # centre x, centre z, width of each opening
INLET_H, INLET_TILT, INLET_R = 0.118, 0.09, 0.034


def inlet_loop(x: float, z: float, w: float, grow: float, n: int = 6) -> list[tuple[float, float]]:
    """Rounded rectangle in the front view (x, z), tilted with the dihedral."""
    hw, hh, r = w / 2 + grow, INLET_H / 2 + grow, INLET_R + grow
    out = []
    for cx, cz, a0 in ((hw - r, hh - r, 0), (r - hw, hh - r, 90), (r - hw, r - hh, 180), (hw - r, r - hh, 270)):
        for k in range(n):
            a = math.radians(a0 + 90 * k / (n - 1))
            px, pz = cx + r * math.cos(a), cz + r * math.sin(a)
            out.append((x + px, z + pz + INLET_TILT * px))
    return out


def cut_inlets(bm: bmesh.types.BMesh, vs: list, faces: dict, s: int) -> bmesh.types.BMesh:
    """P39-2: open the leading edge at two radiator inlets per side: rolled lip, short painted throat, dark duct.

    The quads of the nose are swapped for a constrained triangulation in the front view, whose outer
    border keeps the old vertices, so the skin stays closed around the openings.
    """
    bvh = BVHTree.FromBMesh(bm)
    n = len(vs) // 2
    i0, i1, j1 = n - 3, n + 6, len(vs[0]) - 1

    def on_skin(x: float, z: float) -> float:
        h = bvh.ray_cast(Vector((s * x, 3.0, z)), Vector((0, -1, 0)))[0]
        return h.y

    block = {(i, j): vs[i][j] for i in range(i0, i1 + 1) for j in range(j1 + 1)}
    rim = [(i, 0) for i in range(i0, i1)] + [(i1, j) for j in range(j1)] + [(i, j1) for i in range(i1, i0, -1)] + \
          [(i0, j) for j in range(j1, 0, -1)]
    pts, src, edges = [], [], []
    for k in rim:
        pts.append(Vector((abs(block[k].co.x), block[k].co.z)))
        src.append(block[k])
    edges += [(k, (k + 1) % len(rim)) for k in range(len(rim))]
    loops = []
    for x, z, w in INLETS:
        loop = inlet_loop(x, z, w, 0.009)
        first = len(pts)
        ring = [bm.verts.new((s * px, on_skin(px, pz), pz)) for px, pz in loop]
        pts += [Vector(p) for p in loop]
        src += ring
        edges += [(first + k, first + (k + 1) % len(loop)) for k in range(len(loop))]
        loops.append((x, z, w, ring))

    def near(x: float, z: float) -> bool:
        return any(abs(x - cx) < w / 2 + 0.024 and abs(z - cz - INLET_TILT * (x - cx)) < INLET_H / 2 + 0.022 for cx, cz, w in INLETS)

    for k, v in block.items():
        if k not in rim and not near(abs(v.co.x), v.co.z):
            pts.append(Vector((abs(v.co.x), v.co.z)))
            src.append(v)
    old = [faces[(i, j)] for i in range(i0, i1) for j in range(j1)]
    bmesh.ops.delete(bm, geom=old, context="FACES_ONLY")
    _, _, tris, orig, _, _ = delaunay_2d_cdt(pts, edges, [], 1, 1e-6)
    out_pts = [src[o[0]] for o in orig]
    for t in tris:
        c = sum((Vector((abs(out_pts[q].co.x), out_pts[q].co.z)) for q in t), Vector((0, 0))) / len(t)
        if any(abs(c.x - x) < w / 2 + 0.006 and abs(c.y - z - INLET_TILT * (c.x - x)) < INLET_H / 2 + 0.006 for x, z, w in INLETS):
            corner = [q for q in t if any(out_pts[q] in r for *_, r in loops)]
            if len(corner) == 3:
                continue
        f = bm.faces.new([out_pts[q] for q in t])
        f.normal_update()
        if f.normal.y < 0:
            f.normal_flip()
    dark = bmesh.new()
    for x, z, w, ring in loops:
        prev = ring
        for grow, dy in ((0.0045, 0.0055), (0.0, 0.0050), (-0.0030, -0.0030), (-0.0045, -0.030)):
            cur = [bm.verts.new((s * px, prev0.co.y + dy, pz)) for (px, pz), prev0 in zip(inlet_loop(x, z, w, grow), ring)]
            for k in range(len(cur)):
                m = (k + 1) % len(cur)
                q = (prev[k], prev[m], cur[m], cur[k])
                bm.faces.new(q if s < 0 else tuple(reversed(q)))
            prev = cur
        back = min(v.co.y for v in prev) - 0.16
        a = [dark.verts.new(v.co) for v in prev]
        b = [dark.verts.new((v.co.x, back, v.co.z)) for v in prev]
        for k in range(len(a)):
            m = (k + 1) % len(a)
            q = (a[k], a[m], b[m], b[k])
            dark.faces.new(q if s < 0 else tuple(reversed(q)))
        dark.faces.new(b if s < 0 else list(reversed(b)))
    return dark


def build_wing_root() -> None:
    """P39-1: one continuous skin from the wing panel to the fuselage, trailing edge to tail point."""
    wing = bvh_of(WING_PARTS, lambda c: c.z < -0.30 and c.y > -2.0 and abs(c.x) > 0.86)
    fus = bvh_of(FUSELAGE)
    cut_wing_root()
    parts, ducts = [], []
    for s in (1, -1):
        rows = RootSurface(s, wing, fus).grid()
        bm = bmesh.new()
        vs = [[bm.verts.new(p) for p in row] for row in rows]
        faces = {}
        for i, (a, b) in enumerate(zip(vs, vs[1:])):
            for j in range(len(a) - 1):
                q = (a[j], b[j], b[j + 1], a[j + 1])
                faces[(i, j)] = bm.faces.new(q if s > 0 else tuple(reversed(q)))
        for i in range(len(vs) - 1):  # tuck a strip under the wing panel so the joint cannot sparkle
            a, b = rows[i][0], rows[i + 1][0]
            if min(a.y, b.y) > -1.12:
                up = -1.0 if i < len(vs) // 2 else 1.0
                pa, pb = (bm.verts.new((s * (ROOT_X + 0.014), p.y - (0.004 if p.y > 0.6 else 0.0), p.z + 0.003 * up)) for p in (a, b))
                q = (pa, pb, vs[i + 1][0], vs[i][0])
                bm.faces.new(q if s > 0 else tuple(reversed(q)))
        ducts.append(new_object(f"InletDuct{s}", cut_inlets(bm, vs, faces, s), "exhaust_bore", smooth_deg=50))
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=2e-4)
        parts.append(new_object(f"WingRoot{s}", bm, "airframe", tag=1, smooth_deg=50))
    join_into("ExteriorStatic", parts)
    # The donor drew the inlets as two dark slats under the leading edge.
    delete_faces(obj("IntakesAndBores"), lambda f: f.calc_center_median().z < -0.70 and 0.60 < f.calc_center_median().y < 0.75)
    join_into("IntakesAndBores", ducts)


# --- P39-3: aerial mast and wing gun pods ----------------------------------------------------------

def drop_islands(o, pred) -> int:
    """Delete connected parts whose bounding box satisfies pred(lo, hi)."""
    n = 0
    with world_bmesh(o) as bm:
        dead = []
        for isl in islands(bm):
            co = [v.co for f in isl for v in f.verts]
            lo, hi = (Vector([fn(c[i] for c in co) for i in range(3)]) for fn in (min, max))
            if pred(lo, hi):
                dead += isl
                n += 1
        bmesh.ops.delete(bm, geom=dead, context="FACES")
    return n


def move_mast() -> None:
    """P39-3: the mast stood 0.44 m too far aft and 0.30 m too short; upright front edge, tapered rear edge."""
    lost = drop_islands(obj("ExteriorStatic"), lambda lo, hi: hi.x - lo.x < 0.08 and -3.10 < lo.y and hi.y < -2.90 and lo.z > 0.40)
    lost += drop_islands(obj("FuselageRear"), lambda lo, hi: hi.x - lo.x < 0.08 and -3.10 < lo.y and hi.y < -2.90 and lo.z > 0.40)
    assert lost, "mast not found"
    bm = bmesh.new()
    rings = []
    for z, aft, half in ((0.40, -2.609, 0.0105), (0.70, -2.603, 0.0095), (1.05, -2.590, 0.0075), (1.125, -2.584, 0.0060),
                         (1.142, -2.578, 0.0035), (1.148, -2.571, 0.0010)):
        front = -2.557 - (0.006 if z > 1.13 else 0.0) - (0.006 if z > 1.145 else 0.0)
        c = front - aft
        sec = [(0.0, 0.0), (0.06, 0.55), (0.25, 1.0), (0.55, 0.85), (0.85, 0.35), (1.0, 0.10)]
        ring = [Vector((half * w, front - c * u, z)) for u, w in sec] + [Vector((-half * w, front - c * u, z)) for u, w in reversed(sec[1:])]
        rings.append(ring)
    add_loft(bm, rings, closed=True, cap_start=True, cap_end=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    join_into("ExteriorStatic", [new_object("AerialMast", bm, "airframe", tag=0, smooth_deg=50)])


POD_X = 3.03
# y, half width, bottom z: blunt flat face at the wing's leading edge, deepest under the spar, tail swept up.
POD_KEEL = [(0.500, 0.122, -0.812), (0.440, 0.126, -0.824), (0.300, 0.130, -0.842), (0.120, 0.130, -0.856), (-0.080, 0.128, -0.860),
            (-0.280, 0.121, -0.848), (-0.450, 0.107, -0.818), (-0.600, 0.085, -0.770), (-0.730, 0.059, -0.708), (-0.840, 0.034, -0.636),
            (-0.920, 0.012, -0.560)]


def move_gun_pods() -> None:
    """P39-3: gun pods 0.57 m further outboard, on the flap/aileron joint, with the real blunt U-shaped body."""
    wing = bvh_of(("ExteriorStatic", "FlapL", "FlapR", "AileronL", "AileronR"), lambda c: abs(c.x) > 2.8 and c.z > -0.62)
    lost = drop_islands(obj("ExteriorStatic"), lambda lo, hi: 2.30 < min(abs(lo.x), abs(hi.x)) and max(abs(lo.x), abs(hi.x)) < 2.60
                        and hi.z < -0.60 and hi.y - lo.y > 1.2)
    assert lost == 2, f"{lost} old pods"
    drop_islands(obj("ExteriorHardware"), lambda lo, hi: 2.30 < min(abs(lo.x), abs(hi.x)) and max(abs(lo.x), abs(hi.x)) < 2.60)
    pods, metal, dark = [], bmesh.new(), bmesh.new()
    for s in (1, -1):
        def under(y: float) -> float:
            h = wing.ray_cast(Vector((s * POD_X, y, -3.0)), Vector((0, 0, 1)))[0]
            return h.z

        def ring(y: float, half: float, bottom: float, inset: float = 0.0) -> list[Vector]:
            top = -0.452 if y > 0.46 else min(under(y) + 0.030, -0.452)
            half, bottom, top = half - inset, bottom + inset, top - inset
            depth = min(half * 1.25, (top - bottom) * 0.8)
            pts = [(half * 0.82, top), (half, top - 0.012), (half * 1.0, bottom + depth)]
            pts += [(half * math.cos(a), bottom + depth * (1 - math.sin(a))) for a in (math.radians(d) for d in range(15, 90, 15))]
            right = pts + [(0.0, bottom)]
            return [Vector((s * POD_X + x, y, z)) for x, z in right + [(-x, z) for x, z in reversed(pts)]]

        y0, w0, b0 = POD_KEEL[0]
        rings = [ring(y0 - 0.010, w0, b0, 0.013), ring(y0 - 0.001, w0, b0, 0.011), ring(y0, w0, b0, 0.003), ring(y0 - 0.004, w0, b0, 0.0)]
        rings += [ring(*k) for k in POD_KEEL[1:]]
        bm = bmesh.new()
        add_loft(bm, rings, closed=True, cap_start=True, cap_end=True)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        pods.append(new_object(f"GunPod{s}", bm, "airframe", tag=6, smooth_deg=40))

        x, z = s * (POD_X + 0.022), b0 + 0.088
        add_tube(metal, [(x, 0.47, z), (x, 0.515, z)], 0.041, 14, True)
        add_tube(metal, [(x, 0.50, z), (x, 0.930, z)], 0.0275, 14, True)
        add_tube(metal, [(x, 0.92, z), (x, 0.985, z)], 0.0185, 12, True)
        add_tube(dark, [(x, 0.978, z), (x, 0.9865, z)], 0.0100, 10, True)
        for k in range(8):  # cooling holes of the barrel jacket
            for q in range(6):
                a = math.radians(60 * q + (30 if k % 2 else 0))
                n = Vector((math.cos(a), 0, math.sin(a)))
                c = Vector((x, 0.555 + 0.046 * k, z)) + n * 0.0269
                add_tube(dark, [c, c + n * 0.0014], 0.0088, 6, True)
        # Case ejection chute under the pod.
        t = bmesh.new()
        add_box(t, (0, 0, 0), (0.046, 0.078, 0.090))
        r = Matrix.Translation(Vector((s * (POD_X + 0.030), 0.075, -0.872))) @ Matrix.Rotation(math.radians(-14), 4, "X")
        bmesh.ops.transform(t, matrix=r, verts=t.verts[:])
        me = bpy.data.meshes.new("t"); t.to_mesh(me); t.free(); metal.from_mesh(me); bpy.data.meshes.remove(me)
        t = bmesh.new()
        add_box(t, (0, 0, -0.0445), (0.036, 0.068, 0.004))
        bmesh.ops.transform(t, matrix=r, verts=t.verts[:])
        me = bpy.data.meshes.new("t"); t.to_mesh(me); t.free(); dark.from_mesh(me); bpy.data.meshes.remove(me)
    join_into("ExteriorStatic", pods)
    join_into("ExteriorHardware", [new_object("PodMetal", metal, "gun_metal", smooth_deg=40), new_object("PodDark", dark, "exhaust_bore", smooth_deg=40)])


# --- P39-4: fin, rudder and elevator cut-out --------------------------------------------------------

FIN_LE = [(0.415, -3.500), (0.440, -3.650), (0.465, -3.800), (0.502, -3.990), (0.550, -4.075),
          (0.600, -4.122), (0.700, -4.205), (0.820, -4.305), (0.935, -4.400), (0.960, -4.418),
          (1.120, -4.530), (1.250, -4.612), (1.300, -4.640), (1.360, -4.675), (1.403, -4.702),
          (1.455, -4.765), (1.495, -4.855), (1.515, -4.940), (1.522, -5.015)]
FIN_TE = [(-0.222, -5.145), (-0.180, -5.300), (-0.155, -5.400), (-0.110, -5.540), (-0.050, -5.660),
          (0.000, -5.730), (0.120, -5.800), (0.200, -5.816), (0.350, -5.820), (0.500, -5.818),
          (0.700, -5.798), (0.900, -5.748), (1.100, -5.660), (1.184, -5.600), (1.300, -5.500),
          (1.393, -5.400), (1.455, -5.295), (1.488, -5.200), (1.512, -5.115), (1.522, -5.042)]
RUDDER_FRONT = [(0.378, -4.945), (0.460, -4.950), (1.280, -5.012), (1.522, -5.030)]
FIN_ROWS = [0.320, 0.415, 0.430, 0.450, 0.475, 0.505, 0.545, 0.590, 0.640, 0.700, 0.780, 0.880, 0.960,
            1.060, 1.160, 1.250, 1.320, 1.380, 1.430, 1.468, 1.495, 1.510, 1.518, 1.522]
RUDDER_ROWS = [-0.220, -0.212, -0.198, -0.175, -0.145, -0.105, -0.055, 0.000, 0.065, 0.130, 0.200, 0.260, 0.310, 0.345, 0.371, 0.379]
RUDDER_ROWS += [0.440] + [z for z in FIN_ROWS if z > 0.50]


def fin_half(y: float, z: float) -> float:
    """Half thickness of the whole vertical tail: a symmetric section, thinner towards the tip."""
    le, te = curve_at(FIN_LE, z), curve_at(FIN_TE, max(z, 0.20))
    chord = le - te
    u = min(max((le - y) / chord, 0.0), 1.0)
    f = 10.0 * (0.2969 * math.sqrt(u) - 0.1260 * u - 0.3516 * u ** 2 + 0.2843 * u ** 3 - 0.1036 * u ** 4)
    return min(0.054, 0.040 * chord ** 0.9) * max(f, 0.0)


def rebuild_tail() -> None:
    """P39-4: the donor's fin and rudder were a constant-thickness slab with two flat tops at different heights
    (the square bump), and the tailplane ran straight through the rudder. New fin and rudder from one section."""
    fus = bvh_of(FUSELAGE)

    def end_half(z: float) -> float:
        h = fus.ray_cast(Vector((1.0, -5.125, z)), Vector((-1, 0, 0)))[0]
        return max(h.x, 0.004) if h else 0.004

    fin = bmesh.new()
    rings = []
    for z in FIN_ROWS:
        le, edge = curve_at(FIN_LE, z), curve_at(RUDDER_FRONT, z)
        run = le - edge
        us = [0.5 * (1 - math.cos(math.pi * k / 20)) / 0.5 for k in range(1, 11)]
        side = [(le - run * u, fin_half(le - run * u, z)) for u in us]
        ye, he = side[-1]
        lip = min(0.0025, he * 0.3)
        deep = min(0.040, run * 0.5)
        side += [(ye, he - lip), (ye + deep, he - 2 * lip)]
        rings.append([Vector((0, le, z))] + [Vector((h, y, z)) for y, h in side] + [Vector((-h, y, z)) for y, h in reversed(side)])
    add_loft(fin, rings, closed=True, cap_start=True, cap_end=True)
    bmesh.ops.recalc_face_normals(fin, faces=fin.faces[:])

    rud = bmesh.new()
    rings = []
    for z in RUDDER_ROWS:
        low = z < 0.375
        front = -5.140 if low else curve_at(RUDDER_FRONT, z) + 0.010
        te = min(curve_at(FIN_TE, z), front - 0.006)
        run = front - te
        nose = min(0.010 if low else 0.045, run * 0.45)
        w = end_half(max(z, -0.232)) if low else 0.0

        def half(y: float) -> float:
            u = (front - y) / run
            a = fin_half(y, z) * smooth((z + 0.20) / 0.45)
            b = w * (1.0 - u ** 1.35)
            return max((a ** 4 + b ** 4) ** 0.25, 0.0032 if z < 1.505 else 0.0015)

        side = [(front - nose * (1 - math.cos(a)), half(front - nose * (1 - math.cos(a))) * math.sin(a)) for a in (math.radians(d) for d in (25, 50, 72, 90))]
        side += [(front - nose - (run - nose) * t, half(front - nose - (run - nose) * t)) for t in (0.10, 0.22, 0.36, 0.50, 0.64, 0.78, 0.90, 0.985)]
        rings.append([Vector((0, front, z))] + [Vector((h, y, z)) for y, h in side] + [Vector((0, te, z))] + [Vector((-h, y, z)) for y, h in reversed(side)])
    add_loft(rud, rings, closed=True, cap_start=True, cap_end=True)
    bmesh.ops.recalc_face_normals(rud, faces=rud.faces[:])

    for name, bm in (("Fin", fin), ("Rudder", rud)):
        o = obj(name)
        delete_faces(o, lambda f: True)
        with bpy.context.temp_override(object=o, active_object=o, selected_editable_objects=[o]):
            if o.data.has_custom_normals:
                bpy.ops.mesh.customdata_custom_splitnormals_clear()
        join_into(name, [new_object(name + "New", bm, "airframe", tag=7, smooth_deg=32)])

    # The fuselage ended as an open tube behind the rudder's front edge.
    with world_bmesh(obj("FuselageRear")) as bm:
        rim = [e for e in bm.edges if e.is_boundary and all(v.co.y < -5.12 for v in e.verts)]
        made = bmesh.ops.holes_fill(bm, edges=rim, sides=0)["faces"]
        assert made, "fuselage end not found"
        for f in made:
            f.normal_update()
            if f.normal.y > 0:
                f.normal_flip()
            f.smooth = False
            for e in f.edges:
                e.smooth = False  # keep the end wall out of the side's shading


def elevator_inner(y: float) -> float:
    """|x| of the elevator's inner end: cut away diagonally so that the rudder can swing."""
    return 0.160 + 0.436 * max(0.0, -4.970 - y)


def cut_elevators() -> None:
    """P39-4: no tailplane behind the elevator hinge at the centre; elevators run in to the fuselage and are cut diagonally."""
    cut, skin_end, wall = -4.925, -4.987, -4.938  # overhang and cove wall as further out
    tail = bvh_of(("ExteriorStatic",), lambda c: abs(c.x) < 1.2 and -5.4 < c.y < -4.0 and 0.18 < c.z < 0.36)

    def skin(x: float, y: float, upper: bool) -> float:
        return tail.ray_cast(Vector((x, y, 1.0 if upper else -1.0)), Vector((0, 0, -1 if upper else 1)))[0].z

    # Skin overhang, recessed wall and lips as one strip, read from the old skin before it is cut.
    bm = bmesh.new()
    for s in (1, -1):
        cols = []
        for x in (0.03, 0.09, 0.15, 0.2205):
            probe = s * {0.15: 0.146, 0.2205: 0.214}.get(x, x)  # beside the seams, where a ray can slip through
            t = 0.0025
            pts = [(cut, skin(probe, cut, True)), (skin_end, skin(probe, skin_end, True)), (skin_end, skin(probe, skin_end, True) - t),
                   (wall, skin(probe, wall, True) - t), (wall, skin(probe, wall, False) + t), (skin_end, skin(probe, skin_end, False) + t),
                   (skin_end, skin(probe, skin_end, False)), (cut, skin(probe, cut, False))]
            cols.append([bm.verts.new((s * x, y, z)) for y, z in pts])
        for c, d in zip(cols, cols[1:]):
            for k in range(len(c) - 1):
                q = (c[k], c[k + 1], d[k + 1], d[k])
                bm.faces.new(q if s > 0 else tuple(reversed(q)))
    trough = new_object("ElevatorTrough", bm, "airframe", tag=2, smooth_deg=20)
    with world_bmesh(obj("ExteriorStatic")) as bm:
        def centre(f) -> bool:
            c = f.calc_center_median()
            return max(abs(v.co.x) for v in f.verts) < 0.2215 and -5.60 < c.y < -4.0 and 0.18 < c.z < 0.36
        faces = [f for f in bm.faces if centre(f)]
        geom = list({v for f in faces for v in f.verts}) + list({e for f in faces for e in f.edges}) + faces
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, cut, 0), plane_no=(0, 1, 0))
        dead = [f for f in bm.faces if centre(f) and f.calc_center_median().y < cut]
        bmesh.ops.delete(bm, geom=dead, context="FACES")
    join_into("ExteriorStatic", [trough])
    for n in ("ElevatorL", "ElevatorR"):
        with world_bmesh(obj(n)) as bm:
            for v in bm.verts:
                x = abs(v.co.x)
                if x < 0.60:
                    v.co.x = math.copysign(x + (elevator_inner(v.co.y) - 0.228) * (0.60 - x) / (0.60 - 0.228), v.co.x)


# --- P39-5: stance ----------------------------------------------------------------------------------

MAIN_UP, NOSE_DOWN = 0.160, 0.140
NOSE_RAKE = 0.2137  # the nose leg runs forward as it goes down
NOSE_AXIS = Vector((0.0, NOSE_RAKE * NOSE_DOWN, -NOSE_DOWN))


def nose_leg(z: float) -> Vector:
    """Point on the axis of the nose leg's outer cylinder."""
    return Vector((0.0, 2.0885 + NOSE_RAKE * (-0.519 - z), z))


def shift_tree(o, delta: Vector) -> None:
    """Move an object with all its children in world space."""
    m = o.matrix_world.copy()
    m.translation += delta
    o.matrix_world = m
    bpy.context.view_layer.update()


def set_stance() -> None:
    """P39-5: longer nose leg and shorter main legs; every parked photograph shows the nose up by 2.4 to 7 degrees."""
    for side in "LR":
        shift_tree(obj(f"GearOleoPiston{side}"), Vector((0, 0, MAIN_UP)))
    shift_tree(obj("GearWheelTail"), NOSE_AXIS)
    strut = obj("GearNoseStrut")
    # The torque links hung free in front of the leg and its collars were loose slivers: rebuilt below.
    drop_islands(strut, lambda lo, hi: hi.x - lo.x < 0.025 and lo.y > 2.38 and hi.z < -1.30)
    drop_islands(strut, lambda lo, hi: max(abs(lo.x), abs(hi.x)) < 0.050 and 2.16 < lo.y and hi.y < 2.28 and -1.15 < lo.z and hi.z < -1.01
                 and max(abs(lo.x), abs(hi.x)) > 0.0425)
    with world_bmesh(strut) as bm:
        for isl in islands(bm):
            co = [v.co for f in isl for v in f.verts]
            x, y, z = ([c[i] for c in co] for i in range(3))
            if max(abs(q) for q in x) > 0.15 or min(y) < 1.7 or (min(y) > 2.25 and max(y) < 2.29 and min(z) > -1.24):
                continue  # bay doors and drag strut stay
            piston = 0.029 < max(x) < 0.033
            for v in {v for f in isl for v in f.verts}:
                if piston:
                    v.co.y -= 0.018  # the donor's piston ran beside the cylinder's axis and broke through its front
                if v.co.z < (-1.30 if min(z) < -1.55 else -0.90):
                    v.co += NOSE_AXIS
    axis = NOSE_AXIS.normalized()
    ahead = Vector((0, -axis.z, axis.y))
    top, low = nose_leg(-1.215) + ahead * 0.064, nose_leg(-1.690) + ahead * 0.052
    knee = (top + low) / 2 + ahead * 0.125
    bm = bmesh.new()
    for z in (-1.195, -1.075):
        add_tube(bm, [nose_leg(z), nose_leg(z) + axis * 0.034], 0.0495, 20, True)
    for p, x0 in ((top, 0.017), (low, 0.024)):
        for sx in (-1, 1):
            add_tube(bm, [p + Vector((sx * x0, 0, 0)), knee + Vector((sx * 0.007, 0, 0))], 0.0095, 8, True)
        add_tube(bm, [p + Vector((-x0 - 0.008, 0, 0)), p + Vector((x0 + 0.008, 0, 0))], 0.012, 10, True)
        add_tube(bm, [p - ahead * 0.045, p], 0.014, 10, True)
    add_tube(bm, [knee + Vector((-0.020, 0, 0)), knee + Vector((0.020, 0, 0))], 0.012, 10, True)
    links = new_object("NoseLinks", bm, "metal_strut", smooth_deg=40)
    join_into("GearNoseStrut", [links])


# --- donor leftovers uncovered by the work above ----------------------------------------------------

def drop_wing_plates() -> None:
    """P39-3: a flat donor slab lay inside the wing and broke out of its lower skin beside the old gun pod."""
    with world_bmesh(obj("ExteriorStatic")) as bm:
        dead = [f for f in bm.faces if all(1.83 < abs(v.co.x) < 2.60 and -0.85 < v.co.y < -0.21
                                           and min(abs(v.co.z + 0.659), abs(v.co.z + 0.639)) < 2e-3 for v in f.verts)]
        assert len(dead) == 24, f"{len(dead)} plate faces"
        bmesh.ops.delete(bm, geom=dead, context="FACES")


def clean_shading() -> None:
    """P39-1, P39-4: donor custom normals no longer fit the cut skin and shaded single faces black."""
    for name in ("ExteriorStatic", "Fin", "Rudder", "ElevatorL", "ElevatorR", "FlapL", "FlapR", "AileronL", "AileronR"):
        o = obj(name)
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        if o.data.has_custom_normals:
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
        o.data.shade_smooth()
        o.data.set_sharp_from_angle(angle=math.radians(28))


def _bump(y: float, y0: float, yc: float, y1: float) -> float:
    if y <= y0 or y >= y1:
        return 0.0
    t = (y - y0) / (yc - y0) if y < yc else (y1 - y) / (y1 - yc)
    return smooth(t)


def shape_fuselage() -> None:
    """Spec 0140: smooth outline corrections on nose belly/fullness, aft dorsal spine, rear width & tail belly."""
    for name in FUSELAGE:
        with world_bmesh(obj(name)) as bm:
            for v in bm.verts:
                x, y, z = v.co.x, v.co.y, v.co.z
                # 1. Forward nose belly depth (y in [0.55, 2.90], z < -0.05): match FM 30-30 & USAAF p. 6/9
                if 0.55 < y < 2.90 and z < -0.05:
                    w_y = _bump(y, 0.55, 1.65, 2.90)
                    w_z = smooth((-0.05 - z) / 0.36)
                    z -= 0.038 * w_y * w_z
                # 2. Forward nose fullness (y in [0.90, 2.90]): match FM 30-30 & USAAF p. 6 plan (0.435 m at +2.00)
                if 0.90 < y < 2.90:
                    x *= 1.0 + 0.085 * _bump(y, 0.90, 2.00, 2.90)
                # 3. Rear monocoque fullness (y in [-3.50, -1.25]): match FM 30-30 & USAAF p. 6 plan (0.399 m at -2.50)
                if -3.50 < y < -1.25:
                    x *= 1.0 + 0.068 * _bump(y, -3.50, -2.50, -1.25)
                # 4. Dorsal spine ahead of vertical fin (y in [-4.25, -2.65], z > 0.10): remove -3.1 cm sag at -3.50
                if -4.25 < y < -2.65 and z > 0.10:
                    z += 0.032 * _bump(y, -4.25, -3.50, -2.65) * smooth((z - 0.10) / 0.25)
                # 5. Aft tailcone lower belly (y in [-5.20, -3.80], z < -0.05): lift -3.1..-3.2 cm deep keel at -4.70..-5.00
                if -5.20 < y < -3.80 and z < -0.05:
                    w_y = smooth((-3.80 - y) / 0.85)
                    w_z = smooth((-0.05 - z) / 0.20)
                    z += 0.032 * w_y * w_z
                v.co.x, v.co.z = x, z


def main() -> None:
    args = parse_args()
    open_base("p39q")
    shape_fuselage()
    build_wing_root()
    drop_wing_plates()
    move_mast()
    move_gun_pods()
    rebuild_tail()
    cut_elevators()
    set_stance()
    clean_shading()
    finish("p39q", args)


if __name__ == "__main__":
    main()
