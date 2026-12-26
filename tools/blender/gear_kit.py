"""Mesh parts for undercarriages: tyres, hubs, struts, forks, scissor links, mudguards (spec 0136).

Everything is written in the model frame of the Blender scene (+X starboard, +Y nose, +Z up, metres) with the gear down.
A ``Kit`` collects geometry per (node, material); ``build_gear.py`` turns it into one mesh for each pair.
100% original builder (Protected ADR-0015).
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Callable, Iterable, Sequence

import bmesh
from mathutils import Matrix, Vector

Point = Sequence[float]


def basis(axis: Vector) -> tuple[Vector, Vector, Vector]:
    """Two directions square to ``axis``, then the axis; the first one points as much down as possible."""
    w = axis.normalized()
    down = Vector((0, 0, -1)) if abs(w.z) < 0.9 else Vector((0, 1, 0))
    u = (down - w * down.dot(w)).normalized()
    return u, w.cross(u), w


class Kit:
    """Geometry of one leg. Set ``side`` to -1 for the port copy: x is mirrored and the winding turned."""

    def __init__(self, side: int = 1) -> None:
        self.side = side
        self.meshes: dict[tuple[str, str], bmesh.types.BMesh] = defaultdict(bmesh.new)

    def add(self, node: str, mat: str, verts: Iterable[Point], faces: Iterable[Sequence[int]]) -> None:
        bm = self.meshes[node, mat]
        made = [bm.verts.new((v[0] * self.side, v[1], v[2])) for v in verts]
        for f in faces:
            loop = [made[i] for i in f]
            if self.side < 0:
                loop.reverse()
            if len(set(loop)) >= 3:
                try:
                    bm.faces.new(loop)
                except ValueError:  # the same face twice
                    pass

    # --- round parts --------------------------------------------------------------------------

    def lathe(self, node: str, mat: str, centre: Point, axis: Point, profile: Sequence[tuple[float, float]], seg: int = 24,
              closed: bool = False) -> None:
        """Turn (radius, offset along the axis) round the axis. ``closed`` joins the last point to the first.

        The outside of an open profile lies to the right when you walk along it with the axis pointing up and the radius to the right:
        go along the axis on an outer surface, and towards the centre on a face that looks along the axis.
        """
        c = Vector(centre)
        u, v, w = basis(Vector(axis))
        verts, faces, rings = [], [], []
        for r, h in profile:
            if r < 1e-6:
                rings.append([len(verts)] * seg)
                verts.append(c + w * h)
            else:
                rings.append(list(range(len(verts), len(verts) + seg)))
                verts += [c + w * h + (u * math.cos(a) + v * math.sin(a)) * r
                          for a in (math.tau * k / seg for k in range(seg))]
        pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
        for a, b in pairs:
            for k in range(seg):
                n = (k + 1) % seg
                face = []
                for i in (a[k], a[n], b[n], b[k]):
                    if i not in face:
                        face.append(i)
                if len(face) >= 3:
                    faces.append(face)
        self.add(node, mat, verts, faces)

    def tube(self, node: str, mat: str, a: Point, b: Point, r: float | Sequence[float], seg: int = 0) -> None:
        a, b = Vector(a), Vector(b)
        r0, r1 = (r, r) if isinstance(r, (int, float)) else r
        seg = seg or (8 if max(r0, r1) < .02 else 10 if max(r0, r1) < .045 else 14)
        length = (b - a).length
        if length < 1e-5:
            return
        self.lathe(node, mat, a, b - a, ((0, 0), (r0, 0), (r1, length), (0, length)), seg)

    def hose(self, node: str, mat: str, points: Sequence[Point], r: float, seg: int = 6) -> None:
        for a, b in zip(points, points[1:]):
            self.tube(node, mat, a, b, r, seg)

    def tyre(self, node: str, centre: Point, axis: Point, dia: float, width: float, rim: float, tread: str = "smooth",
             seg: int = 40) -> None:
        """Balloon tyre: flat crown, round shoulders, bead at the rim. ``tread``: smooth, ribs or block."""
        ro, ri, h = dia / 2, rim / 2, width / 2
        wall = ro - ri
        half = [(ri, 0.62 * h), (ri + .12 * wall, .80 * h), (ri + .42 * wall, h), (ri + .68 * wall, .96 * h),
                (ri + .87 * wall, .79 * h), (ri + .96 * wall, .57 * h)]
        groove = min(.006, .03 * wall)
        if tread == "smooth":
            crown = [(ro - .012 * wall, .34 * h), (ro, 0.0)]
        else:
            crown = [(ro - .008 * wall, .40 * h), (ro - groove, .36 * h), (ro, .32 * h), (ro, .07 * h), (ro - groove, 0.0)]
        right = half + crown
        left = [(r, -x) for r, x in reversed(right) if x > 0]
        # Against the axis: that turns the faces outwards. An open shell keeps this winding (build_gear.face_outwards).
        self.lathe(node, "tyre", centre, axis, [(r, x) for r, x in reversed([*right, *left])], seg)
        if tread == "block":
            self._blocks(node, centre, axis, ro, h, seg // 2)

    def _blocks(self, node: str, centre: Point, axis: Point, ro: float, h: float, count: int) -> None:
        c = Vector(centre)
        u, v, w = basis(Vector(axis))
        for k in range(count):
            a = math.tau * k / count
            d = u * math.cos(a) + v * math.sin(a)
            t = w.cross(d)
            for s in (-1, 1):
                p = c + d * (ro - .004) + w * (s * .52 * h)
                self._box(node, "tyre", p, w * (.13 * h), t * (math.pi * ro / count * .55), d * .006)

    def wheel(self, node: str, centre: Point, axis: Point, dia: float, width: float, rim: float | None = None,
              style: str = "disc", tread: str = "smooth", out: int = 1, seg: int = 40, mat: str = "metal_hub") -> None:
        """Tyre and hub. ``out`` is the side of the axis on which the open face of the hub is.

        ``style``: ``disc`` (dished cover), ``plate`` (flat cover), ``spokes:N`` (cast ribs), ``holes:N`` (lightening holes).
        """
        rim = rim or dia * .46
        hub = max(12, round(seg * .7))
        self.tyre(node, centre, axis, dia, width, rim, tread, seg)
        w = Vector(axis).normalized() * out
        c, ri, h = Vector(centre), rim / 2, width / 2
        kind, _, n = style.partition(":")
        count = int(n or 8)
        flange = [(ri * 1.03, .60 * h), (ri * 1.06, .74 * h), (ri * .97, .76 * h), (ri * .92, .60 * h)]
        if kind == "plate":
            self.lathe(node, mat, c, w, [*flange, (ri * .9, .66 * h), (ri * .3, .72 * h), (0, .74 * h)], hub)
        elif kind == "disc":
            self.lathe(node, mat, c, w, [*flange, (ri * .84, .34 * h), (ri * .52, .26 * h), (ri * .40, .50 * h),
                                         (ri * .30, .66 * h), (ri * .12, .70 * h), (0, .70 * h)], hub)
        else:
            self.lathe(node, mat, c, w, [*flange, (ri * .88, .10 * h), (ri * .40, .10 * h), (ri * .36, .56 * h),
                                         (ri * .28, .70 * h), (0, .72 * h)], hub)
            u, v, ax = basis(w)
            for k in range(count):
                a = math.tau * k / count
                d = u * math.cos(a) + v * math.sin(a)
                if kind == "spokes":
                    self._box(node, mat, c + d * (ri * .63) + ax * (.30 * h), d * (ri * .29), ax.cross(d) * (ri * .055), ax * (.20 * h))
                else:
                    self.lathe(node, "dark", c + d * (ri * .64) + ax * (.105 * h), ax, ((ri * .15, .012 * h), (0, .012 * h)), 8)
        back = -w
        self.lathe(node, mat, c, back, [*flange, (ri * .86, .30 * h), (ri * .60, .30 * h)], hub)
        self.lathe(node, "dark", c, back, ((ri * .62, .30 * h), (ri * .58, .52 * h), (0, .54 * h)), hub)  # brake drum

    # --- flat parts ---------------------------------------------------------------------------

    def _box(self, node: str, mat: str, c: Vector, x: Vector, y: Vector, z: Vector) -> None:
        if x.cross(y).dot(z) < 0:
            x = -x
        v = [c + x * i + y * j + z * k for k in (-1, 1) for j in (-1, 1) for i in (-1, 1)]
        self.add(node, mat, v, ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)))

    def bar(self, node: str, mat: str, a: Point, b: Point, width: float, height: float, wide: Point = (1, 0, 0)) -> None:
        """Rectangular bar; ``wide`` is the direction in which ``width`` is measured."""
        a, b = Vector(a), Vector(b)
        d = b - a
        w = Vector(wide)
        w = w - d * (w.dot(d) / d.length_squared)
        if w.length < 1e-6:
            w = basis(d)[0]
        w.normalize()
        self._box(node, mat, (a + b) / 2, d / 2, w * width / 2, d.cross(w).normalized() * height / 2)

    def plate(self, node: str, mat: str, points: Sequence[Point], thickness: float) -> None:
        """Flat (or gently warped) sheet over a loop of points."""
        p = [Vector(q) for q in points]
        n = sum((p[i].cross(p[(i + 1) % len(p)]) for i in range(len(p))), Vector()).normalized() * thickness / 2
        k = len(p)
        self.add(node, mat, [q + n for q in p] + [q - n for q in p],
                 [tuple(range(k)), tuple(reversed(range(k, 2 * k))), *((i, i + k, (i + 1) % k + k, (i + 1) % k) for i in range(k))])

    def mudguard(self, node: str, mat: str, centre: Point, axis: Point, radius: float, width: float, start: float, end: float,
                 thickness: float = .004, seg: int = 14) -> None:
        """Curved sheet round a wheel from ``start`` to ``end`` degrees (0 = straight up, positive = towards the tail)."""
        c, w = Vector(centre), Vector(axis).normalized()
        up = (Vector((0, 0, 1)) - w * w.z).normalized()
        aft = w.cross(up)
        if aft.y > 0:
            aft = -aft
        ring = []
        for i in range(seg + 1):
            a = math.radians(start + (end - start) * i / seg)
            ring.append(up * math.cos(a) + aft * math.sin(a))
        verts = [c + d * r + w * s for d in ring for r, s in
                 ((radius, -width / 2), (radius, width / 2), (radius + thickness, width / 2), (radius + thickness, -width / 2))]
        faces = [(4 * i + j, 4 * i + (j + 1) % 4, 4 * i + 4 + (j + 1) % 4, 4 * i + 4 + j) for i in range(seg) for j in range(4)]
        self.add(node, mat, verts, [*faces, (3, 2, 1, 0), tuple(4 * seg + j for j in range(4))])

    # --- assemblies ---------------------------------------------------------------------------

    def fork(self, node: str, mat: str, crown: Point, axle: Point, axis: Point, gap: float, r: float, sides: str = "both") -> None:
        """Fork from the crown to the axle. ``sides``: both, in (towards the centre line) or out; ``gap`` is the inner width."""
        crown, axle, w = Vector(crown), Vector(axle), Vector(axis).normalized()
        if w.x < 0:
            w = -w
        chosen = {"both": (-1, 1), "in": (-1,), "out": (1,)}[sides]
        for s in chosen:
            off = w * s * (gap / 2 + r)
            shoulder = crown + off + (axle - crown) * .22
            self.tube(node, mat, crown, shoulder, (r * 1.25, r * 1.1), 10)
            self.tube(node, mat, shoulder, axle + off, (r * 1.1, r * .9), 10)
            self.tube(node, mat, axle + off - w * s * r * 1.2, axle + off + w * s * r * 1.2, r * 1.5, 12)
        ends = [axle + w * s * (gap / 2 + r * 2.2) for s in chosen] + ([axle - w * chosen[0] * gap * .30] if len(chosen) == 1 else [])
        self.tube(node, mat, ends[0], ends[-1], r * .8, 10)

    def scissor(self, node: str, mat: str, top: Point, low: Point, knee: Point, width: float = .05, r: float = .008) -> None:
        """Torque link: two tapered yokes and three pins."""
        top, low, knee = Vector(top), Vector(low), Vector(knee)
        n = (low - top).cross(knee - top)
        w = n.normalized() if n.length > 1e-9 else Vector((1, 0, 0))
        for end in (top, low):
            for s in (-1, 1):
                self.bar(node, mat, end + w * s * width * .5, knee + w * s * width * .22, r * 1.1, r * 2.6, w)
            mid = end.lerp(knee, .55)
            self.tube(node, mat, mid - w * width * .33, mid + w * width * .33, r * .7, 6)
            self.tube(node, "metal_hub", end - w * width * .62, end + w * width * .62, r * 1.2, 8)
        self.tube(node, "metal_hub", knee - w * width * .45, knee + w * width * .45, r * 1.2, 8)

    def oleo(self, node: str, low_node: str, top: Point, low: Point, r: float, stroke: float = .12, mat: str = "metal_strut",
             split: float = .55) -> None:
        """Shock absorber leg: cylinder on ``node`` down to ``split``, polished piston on ``low_node`` to ``low``."""
        a, b = Vector(top), Vector(low)
        d = (b - a).normalized()
        neck = a.lerp(b, split)
        self.tube(node, mat, a, neck, r, 18)
        self.tube(node, mat, neck - d * r * .9, neck, r * 1.18, 18)
        self.tube(node, mat, a - d * r * .2, a + d * r * .8, r * 1.15, 18)
        self.tube(low_node, "chrome", neck - d * min(stroke, (neck - a).length * .8), neck + d * stroke, r * .76, 16)
        self.tube(low_node, mat, neck + d * stroke, b, r * .84, 16)


def transform(bm: bmesh.types.BMesh, m: Matrix) -> None:
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts)


def polyline(points: Sequence[Point], step: float) -> list[tuple[float, float]]:
    """Closed 2D loop with extra points so that no side is longer than ``step``."""
    out = []
    for a, b in zip(points, [*points[1:], points[0]]):
        a, b = Vector(a[:2]), Vector(b[:2])
        n = max(1, math.ceil((b - a).length / step))
        out += [tuple(a.lerp(b, k / n)) for k in range(n)]
    return out


def circle(cx: float, cy: float, r: float, start: float = 0, end: float = 360, n: int = 24) -> list[tuple[float, float]]:
    """Points on an arc, degrees counted from +X (starboard) towards +Y (nose). A full circle leaves out the last point."""
    full = abs(end - start) >= 360
    return [(cx + r * math.cos(a), cy + r * math.sin(a))
            for a in (math.radians(start + (end - start) * i / n) for i in range(n if full else n + 1))]


Surface = Callable[[float, float], float]
