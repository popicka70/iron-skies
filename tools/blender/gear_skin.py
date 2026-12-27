"""Openings in the aircraft skin: close old ones, cut wells and doors along an outline (spec 0136).

Doors are pieces of the skin itself, so a closed door is flush and carries the paint. All skin keeps its normals: they
are stored on the face corners before the first cut and written back at the end.
"""

from __future__ import annotations

import math
from typing import Callable, Iterable, Sequence

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt, intersect_line_line_2d

from gear_kit import polyline

NORMAL = "gear_normal"
Outline = Sequence[tuple[float, float]]


class Plane:
    """Drawing plane of an outline and the direction from which the skin is seen. ``xy``: from below; ``top``: from above; ``yz``: from outside."""

    def __init__(self, name: str, side: int) -> None:
        self.name, self.side = name, side
        self.level = name in ("xy", "top")
        self.into = Vector((0, 0, 1 if name == "xy" else -1)) if self.level else Vector((-side, 0, 0))

    def flat(self, p: Vector) -> tuple[float, float]:
        return (p.x, p.y) if self.level else (p.y, p.z)

    def lift(self, a: float, b: float, depth: float = 0.0) -> Vector:
        return Vector((a, b, depth * self.into.z)) if self.level else Vector((-self.side * depth, a, b))

    def depth(self, p: Vector) -> float:
        return p.dot(self.into)

    def mirror(self, outline: Outline) -> list[tuple[float, float]]:
        return [(self.side * a, b) for a, b in outline] if self.level else [tuple(p) for p in outline]


def inside(poly: Outline, x: float, y: float) -> bool:
    hit = False
    for (ax, ay), (bx, by) in zip(poly, [*poly[1:], poly[0]]):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            hit = not hit
    return hit


def near_edge(poly: Outline, x: float, y: float) -> float:
    p, best = Vector((x, y)), 1e9
    for a, b in zip(poly, [*poly[1:], poly[0]]):
        a, b = Vector(a), Vector(b)
        t = max(0.0, min(1.0, (p - a).dot(b - a) / max((b - a).length_squared, 1e-12)))
        best = min(best, (a + (b - a) * t - p).length)
    return best


class Skin:
    """The skin objects of the aircraft, opened for cutting. Call ``close()`` once at the end."""

    def __init__(self, objects: Sequence[bpy.types.Object]) -> None:
        self.objects = list(objects)
        self.bms: dict[str, bmesh.types.BMesh] = {}
        self.touched: set[str] = set()
        self.painted: dict[bmesh.types.BMesh, set[int]] = {}
        for o in self.objects:
            deps = bpy.context.evaluated_depsgraph_get()
            me = bpy.data.meshes.new_from_object(o.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
            layer = me.attributes.new(NORMAL, "FLOAT_VECTOR", "CORNER")
            co = np.empty(len(me.loops) * 3, np.float32)
            me.corner_normals.foreach_get("vector", co)
            layer.data.foreach_set("vector", co)
            bm = bmesh.new()
            bm.from_mesh(me)
            bpy.data.meshes.remove(me)
            bm.transform(o.matrix_world)
            if o.matrix_world.determinant() < 0:
                bmesh.ops.reverse_faces(bm, faces=bm.faces)
            # Corner normals are in object space: turn them too.
            turn = o.matrix_world.to_3x3().inverted().transposed()
            lay = bm.loops.layers.float_vector[NORMAL]
            if turn != Matrix.Identity(3):
                for f in bm.faces:
                    for lp in f.loops:
                        lp[lay] = (turn @ lp[lay]).normalized()
            self.bms[o.name] = bm
            self.painted[bm] = {i for i, m in enumerate(o.data.materials) if m and "airframe" in m.name}
        self.refresh()

    def refresh(self) -> None:
        verts, polys, self.owner = [], [], []
        for name, bm in self.bms.items():
            bm.verts.index_update()
            base = len(verts)
            verts += [v.co.copy() for v in bm.verts]
            for f in bm.faces:
                polys.append([base + v.index for v in f.verts])
                self.owner.append(name)
        self.tree = BVHTree.FromPolygons(verts, polys)

    def hits(self, plane: Plane, a: float, b: float, limit: int = 8, only: str = "") -> list[Vector]:
        """Every crossing of the skin (or only of the object ``only``) on the line into the aircraft at (a, b), nearest first."""
        p, out = plane.lift(a, b, -50.0), []
        for _ in range(limit):
            q, _, face, _ = self.tree.ray_cast(p, plane.into)
            if q is None:
                break
            if not only or self.owner[face] == only:
                out.append(q)
            p = q + plane.into * 5e-4
        return out

    def first(self, plane: Plane, a: float, b: float) -> Vector | None:
        return self.tree.ray_cast(plane.lift(a, b, -50.0), plane.into)[0]

    def outer_range(self, plane: Plane, outline: Outline) -> tuple[float, float]:
        xs, ys = [p[0] for p in outline], [p[1] for p in outline]
        found = []
        for i in range(17):
            for j in range(17):
                a, b = min(xs) + (max(xs) - min(xs)) * (i + .5) / 17, min(ys) + (max(ys) - min(ys)) * (j + .5) / 17
                if inside(outline, a, b):
                    h = self.tree.ray_cast(plane.lift(a, b, -50.0), plane.into)
                    if h[0] is not None and h[1].dot(plane.into) < 0:
                        found.append(plane.depth(h[0]))
        if not found:
            raise ValueError(f"no skin over the outline that starts at {outline[0]}")
        found.sort()
        end = next((a for a, b in zip(found, found[1:]) if b - a > .12), found[-1])
        return found[0] - .04, end + .04

    # --- cutting -------------------------------------------------------------------------------

    def _facing(self, bm: bmesh.types.BMesh, plane: Plane, box: tuple[float, float, float, float],
                depth: tuple[float, float]) -> list[bmesh.types.BMFace]:
        x0, x1, y0, y1 = box
        out = []
        for f in bm.faces:
            if f.material_index not in self.painted[bm] or f.normal.dot(plane.into) > -.08:
                continue
            q = [plane.flat(v.co) for v in f.verts]
            if max(p[0] for p in q) < x0 or min(p[0] for p in q) > x1 or max(p[1] for p in q) < y0 or min(p[1] for p in q) > y1:
                continue
            d = plane.depth(f.calc_center_median())
            if depth[0] <= d <= depth[1]:
                out.append(f)
        return out

    def cut(self, plane: Plane, outline: Outline, depth: tuple[float, float], only: Sequence[str] = ()) -> dict[str, list]:
        """Split the skin along the outline; returns the faces inside for each object."""
        pad = .002
        xs, ys = [p[0] for p in outline], [p[1] for p in outline]
        box = (min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad)
        found = {}
        for name, bm in self.bms.items():
            if only and name not in only:
                continue
            bm.normal_update()
            if not self._facing(bm, plane, box, depth):
                continue
            for a, b in zip(outline, [*outline[1:], outline[0]]):
                va, vb = Vector(a), Vector(b)
                if (vb - va).length < 1e-6:
                    continue
                ebox = (min(a[0], b[0]) - pad, max(a[0], b[0]) + pad, min(a[1], b[1]) - pad, max(a[1], b[1]) + pad)
                faces = [f for f in self._facing(bm, plane, ebox, depth) if _crosses([plane.flat(v.co) for v in f.verts], va, vb)]
                if not faces:
                    continue
                p, q = plane.lift(*a), plane.lift(*b)
                geom = list({e for f in faces for e in (*f.verts, *f.edges)}) + faces
                bmesh.ops.bisect_plane(bm, geom=geom, dist=2e-5, plane_co=p, plane_no=(q - p).cross(plane.into).normalized())
            bm.normal_update()
            sel = [f for f in self._facing(bm, plane, box, depth) if inside(outline, *plane.flat(f.calc_center_median()))]
            if sel:
                found[name] = sel
                self.touched.add(name)
        return found

    def take(self, found: dict[str, list], remove: bool = True) -> bmesh.types.BMesh:
        """Move faces into a new mesh with their UVs, normals and material."""
        out = bmesh.new()
        uv_out = out.loops.layers.uv.new("UVMap")
        n_out = out.loops.layers.float_vector.new(NORMAL)
        for name, faces in found.items():
            bm = self.bms[name]
            uv, nl = bm.loops.layers.uv.active, bm.loops.layers.float_vector[NORMAL]
            made = {}
            for f in faces:
                vs = []
                for v in f.verts:
                    if v not in made:
                        made[v] = out.verts.new(v.co)
                    vs.append(made[v])
                try:
                    g = out.faces.new(vs)
                except ValueError:
                    continue
                g.smooth = f.smooth
                for lp, lq in zip(f.loops, g.loops):
                    lq[uv_out].uv = lp[uv].uv if uv else (0, 0)
                    lq[n_out] = lp[nl]
            if remove:
                bmesh.ops.delete(bm, geom=faces, context="FACES")
        bmesh.ops.remove_doubles(out, verts=out.verts, dist=1e-5)
        return out

    def drop(self, found: dict[str, list]) -> int:
        n = 0
        for name, faces in found.items():
            n += len(faces)
            bmesh.ops.delete(self.bms[name], geom=faces, context="FACES")
        return n

    def clear(self, plane: Plane, outline: Outline, lo: float, hi: float) -> int:
        """Take away skin inside the aircraft that runs through a well (a wing in a nacelle, a fuselage side in a wing).

        The far skin of the aircraft stays: it has nothing behind it.
        """
        xs, ys = [p[0] for p in outline], [p[1] for p in outline]
        tree, gone = self.tree, 0
        cuts = [(plane.lift(*a), (plane.lift(*b) - plane.lift(*a)).cross(plane.into).normalized())
                for a, b in zip(outline, [*outline[1:], outline[0]]) if (Vector(b) - Vector(a)).length > 1e-6]
        cuts += [(plane.lift(0, 0, d), plane.into.copy()) for d in (lo, hi)]

        def near(f: bmesh.types.BMFace) -> bool:
            q, d = [plane.flat(v.co) for v in f.verts], [plane.depth(v.co) for v in f.verts]
            if max(d) <= lo or min(d) >= hi or max(a for a, _ in q) <= min(xs) or min(a for a, _ in q) >= max(xs) \
                    or max(b for _, b in q) <= min(ys) or min(b for _, b in q) >= max(ys):
                return False
            c = f.calc_center_median()
            return tree.ray_cast(c + plane.into * .004, plane.into)[0] is not None or abs(f.normal.dot(plane.into)) < .3

        for name, bm in self.bms.items():
            bm.normal_update()
            if not any(near(f) for f in bm.faces):
                continue
            for co, no in cuts:
                faces = [f for f in bm.faces if near(f)]
                bmesh.ops.bisect_plane(bm, geom=list({e for f in faces for e in (*f.verts, *f.edges)}) + faces, dist=2e-5, plane_co=co, plane_no=no)
            bm.normal_update()

            def boxed(f: bmesh.types.BMFace) -> bool:
                c = f.calc_center_median()
                return lo < plane.depth(c) < hi and min(xs) < plane.flat(c)[0] < max(xs) and inside(outline, *plane.flat(c))

            def covered(f: bmesh.types.BMFace) -> int:
                """2: skin behind all of the face, 1: behind a part (outer skin that runs under a bulge), 0: none."""
                c = f.calc_center_median()
                if abs(f.normal.dot(plane.into)) < .3:
                    return 2
                spots = [c] + [v.co.lerp(c, .12) for v in f.verts] + [(e.verts[0].co + e.verts[1].co) / 2 * .88 + c * .12 for e in f.edges]
                seen = [tree.ray_cast(q + plane.into * .004, plane.into)[0] is not None for q in spots]
                return 2 if all(seen) else 1 if any(seen) else 0

            # Split the faces that are only partly covered, so that the outer skin stays right up to the edge of the bulge.
            for _ in range(6):
                edges = {e for f in bm.faces if boxed(f) and covered(f) == 1 for e in f.edges if e.calc_length() > .02}
                if not edges:
                    break
                bmesh.ops.subdivide_edges(bm, edges=list(edges), cuts=1)
                bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
                bm.normal_update()
            sel = [f for f in bm.faces if boxed(f) and covered(f) == 2]
            if sel:
                bmesh.ops.delete(bm, geom=sel, context="FACES")
                self.touched.add(name)
                gone += len(sel)
        return gone

    # --- closing an old opening ----------------------------------------------------------------

    def heal(self, plane: Plane, outline: Outline, depth: tuple[float, float], donor: tuple[float, float], step: float = .05,
             ring: float = .12, crown: float = 0.0) -> float:
        """Remove everything inside the outline and span it with new skin that takes its paint ``donor`` metres away.

        ``crown``: how far the middle of the patch stands out, for a belly that is rounder than its edges tell.
        The outline must lie on sound skin all the way round. Returns the largest step at the edge, in metres.
        """
        fine = polyline(outline, step)
        xs, ys = [p[0] for p in fine], [p[1] for p in fine]
        samples = []
        n = max(6, int((max(xs) - min(xs) + 2 * ring) / .03)), max(6, int((max(ys) - min(ys) + 2 * ring) / .03))
        for i in range(n[0] + 1):
            for j in range(n[1] + 1):
                x = min(xs) - ring + (max(xs) - min(xs) + 2 * ring) * i / n[0]
                y = min(ys) - ring + (max(ys) - min(ys) + 2 * ring) * j / n[1]
                if inside(fine, x, y) or near_edge(fine, x, y) > ring:
                    continue
                h = self.tree.ray_cast(plane.lift(x, y, -50.0), plane.into)
                if h[0] is not None and h[1].dot(plane.into) < -.35 and depth[0] <= plane.depth(h[0]) <= depth[1]:
                    samples.append((x, y, plane.depth(h[0])))
        if len(samples) < 12:
            raise ValueError(f"heal: only {len(samples)} skin samples round the outline; is it on the skin?")
        old = self.tree
        found = self.cut(plane, fine, depth)
        if not found:
            raise ValueError("heal: no skin inside the outline")
        home = max(found, key=lambda k: len(found[k]))
        self.drop(found)
        bm = self.bms[home]
        rim: dict[tuple[int, int], Vector] = {}
        for other in found:
            for e in self.bms[other].edges:
                if len(e.link_faces) != 1:
                    continue
                for v in e.verts:
                    a, b = plane.flat(v.co)
                    d = plane.depth(v.co)
                    if near_edge(fine, a, b) >= 3e-4 or not depth[0] - .02 <= d <= depth[1] + .02:
                        continue
                    outer = old.ray_cast(plane.lift(a, b, -50.0), plane.into)[0]
                    if outer is not None and d > plane.depth(outer) + .006:
                        continue  # a second skin behind the outer one
                    rim[round(a * 5e3), round(b * 5e3)] = v.co.copy()
        order = _along(fine, [plane.flat(p) for p in rim.values()])
        edge = [list(rim.values())[i] for i in order]
        if len(edge) < 8:
            raise ValueError("heal: the cut has no closed edge")
        flat = _plate([*samples[:: max(1, len(samples) // 500)], *((*plane.flat(p), plane.depth(p)) for p in edge[:: max(1, len(edge) // 150)])])

        def z_at(a: float, b: float) -> float:
            if not crown:
                return flat(a, b)
            u, v = (max(0.0, min(1.0, (q - min(r)) / (max(r) - min(r)))) for q, r in ((a, xs), (b, ys)))
            return flat(a, b) - crown * (16 * u * (1 - u) * v * (1 - v)) ** 1.5

        worst = max(abs(z_at(*plane.flat(p)) - plane.depth(p)) for p in edge)
        loop = [plane.flat(p) for p in edge]
        pts = [Vector(p) for p in loop]
        for i in range(1, int((max(xs) - min(xs)) / step) + 1):
            for j in range(1, int((max(ys) - min(ys)) / step) + 1):
                x, y = min(xs) + i * step, min(ys) + j * step
                if inside(loop, x, y) and near_edge(loop, x, y) > step * .45:
                    pts.append(Vector((x, y)))
        vs, _, fs, *_ = delaunay_2d_cdt(pts, [], [list(range(len(loop)))], 1, 1e-6)
        made = []
        for k, p in enumerate(vs):
            made.append(bm.verts.new(edge[k] if k < len(edge) else plane.lift(p.x, p.y, z_at(p.x, p.y))))
        uv, nl = bm.loops.layers.uv.active, bm.loops.layers.float_vector[NORMAL]
        src = _Paint(self.objects, plane)
        mat = min(self.painted[bm])
        for f in fs:
            tri = [made[i] for i in f]
            if (tri[1].co - tri[0].co).cross(tri[2].co - tri[0].co).dot(plane.into) > 0:
                tri.reverse()
            try:
                g = bm.faces.new(tri)
            except ValueError:
                continue
            g.smooth, g.material_index = True, mat
            c = g.calc_center_median()
            paint = src.at(c + plane.lift(*donor), old)
            for lp in g.loops:
                a, b = plane.flat(lp.vert.co)
                e = .01
                nrm = plane.lift((z_at(a + e, b) - z_at(a - e, b)) / (2 * e), (z_at(a, b + e) - z_at(a, b - e)) / (2 * e), 0) - plane.into
                lp[nl] = nrm.normalized()
                if paint and uv:
                    lp[uv].uv = paint(lp.vert.co + plane.lift(*donor))
        near = [v for v in bm.verts if near_edge(fine, *plane.flat(v.co)) < 4e-4]
        bmesh.ops.remove_doubles(bm, verts=near, dist=2e-4)
        self.refresh()
        return worst

    # --- a new stretch of body ------------------------------------------------------------------

    def loft(self, centre: tuple[float, float], span: tuple[float, float], angles: tuple[float, float], reach: float, donor: float = 0.0,
             steps: tuple[float, float] = (.10, 10.0), side: int = 1) -> tuple[int, float]:
        """Replace the skin between two sections of a body by one smooth surface.

        ``centre`` is (x, z) of an axis along the body, ``span`` the two sections (y), ``angles`` the part of the section in degrees (0 outboard,
        -90 down, -180 inboard). Both sections and both edges must lie on sound skin. Returns the faces taken away and the largest step at an edge.
        """
        (cx, cz), (y0, y1), (a0, a1) = centre, sorted(span), (math.radians(min(angles)), math.radians(max(angles)))
        old = self.tree

        def ray(a: float) -> Vector:
            return Vector((side * math.cos(a), 0, math.sin(a)))

        def axis(y: float) -> Vector:
            return Vector((side * cx, y, cz))

        def radius(a: float, y: float) -> float:
            h = old.ray_cast(axis(y) + ray(a) * reach, -ray(a), reach)
            if h[0] is None:
                raise ValueError(f"loft: no skin at {math.degrees(a):.0f} degrees, y {y:.2f}")
            return (h[0] - axis(y)).length

        def run(lo: float, hi: float, step: float) -> list[float]:
            n = max(2, round((hi - lo) / step))
            return [lo + (hi - lo) * i / n for i in range(n + 1)]

        aa, yy, long = run(a0, a1, math.radians(steps[1])), run(y0, y1, steps[0]), y1 - y0
        ends = []
        for a in aa:
            r0, r1 = radius(a, y0 - .004), radius(a, y1 + .004)
            s0, s1 = ((r0 - radius(a, y0 - .06)) / .056, (radius(a, y1 + .06) - r1) / .056)
            s0, s1 = max(-1.5, min(1.5, s0)), max(-1.5, min(1.5, s1))
            m0, m1 = max(-.3, min(.3, s0)), max(-.3, min(.3, s1))
            ends.append((r0, m0 * long, r1, m1 * long, s0 - m0, s1 - m1))

        def hermite(k: int, t: float) -> float:
            r0, s0, r1, s1, x0, x1 = ends[k]
            near = min(.35, long / 2)  # a steep end acts only this far, or it makes a valley in the middle
            u, v = t * long, (1 - t) * long
            more = (x0 * u * (1 - u / near) ** 2 if u < near else 0.0) - (x1 * v * (1 - v / near) ** 2 if v < near else 0.0)
            return more + (2 * t ** 3 - 3 * t * t + 1) * r0 + (t ** 3 - 2 * t * t + t) * s0 + (3 * t * t - 2 * t ** 3) * r1 + (t ** 3 - t * t) * s1

        # The two long edges follow the skin that stays; the difference fades out over the section.
        off = [[radius(aa[k], min(max(y, y0 + .002), y1 - .002)) - hermite(k, (y - y0) / long) for y in yy] for k in (0, -1)]
        grid = []
        for j, y in enumerate(yy):
            row = []
            for k, a in enumerate(aa):
                w = k / (len(aa) - 1)
                w = w * w * (3 - 2 * w)
                inner = 0.0 if j in (0, len(yy) - 1) else 1.0
                row.append(axis(y) + ray(a) * (hermite(k, (y - y0) / long) + inner * ((1 - w) * off[0][j] + w * off[1][j])))
            grid.append(row)

        def wedge(p: Vector) -> bool:
            d = p - axis(p.y)
            a = math.atan2(d.z, side * d.x)
            return y0 < p.y < y1 and math.hypot(d.x, d.z) < reach and any(a0 < a + t < a1 for t in (0, -math.tau, math.tau))

        def close_by(f: bmesh.types.BMFace) -> bool:
            q = [v.co for v in f.verts]
            return f.material_index in self.painted[bm] and max(p.y for p in q) > y0 and min(p.y for p in q) < y1 and \
                min((Vector((p.x - side * cx, p.z - cz))).length for p in [*q, f.calc_center_median()]) < reach

        gone, home, most = 0, None, 0
        for name, bm in self.bms.items():
            if not any(close_by(f) for f in bm.faces):
                continue
            for co, no in ((axis(y0), Vector((0, 1, 0))), (axis(y1), Vector((0, 1, 0))),
                           (axis(y0), ray(a0).cross(Vector((0, 1, 0)))), (axis(y0), ray(a1).cross(Vector((0, 1, 0))))):
                faces = [f for f in bm.faces if close_by(f)]
                bmesh.ops.bisect_plane(bm, geom=list({e for f in faces for e in (*f.verts, *f.edges)}) + faces, dist=2e-5, plane_co=co, plane_no=no)
            bm.normal_update()
            sel = [f for f in bm.faces if f.material_index in self.painted[bm] and wedge(f.calc_center_median())]
            if sel:
                area = sum(f.calc_area() for f in sel)
                if area > most:
                    home, most = bm, area
                bmesh.ops.delete(bm, geom=sel, context="FACES")
                self.touched.add(name)
                gone += len(sel)
        if home is None:
            raise ValueError("loft: no skin between the sections")
        uv, nl, src, mat = home.loops.layers.uv.active, home.loops.layers.float_vector[NORMAL], _Paint(self.objects, Plane("xy", 1)), min(self.painted[home])
        verts = [[home.verts.new(p) for p in row] for row in grid]
        normal = {}
        for j, row in enumerate(grid):
            for k in range(len(row)):
                along = grid[min(j + 1, len(grid) - 1)][k] - grid[max(j - 1, 0)][k]
                if j in (0, len(grid) - 1):  # the slope of the body at its ends
                    along = Vector((0, 1, 0)) + ray(aa[k]) * (ends[k][1 if j == 0 else 3] / long + ends[k][4 if j == 0 else 5])
                n = along.cross(row[min(k + 1, len(row) - 1)] - row[max(k - 1, 0)]).normalized()
                normal[verts[j][k]] = n if n.dot(ray(aa[k])) > 0 else -n
        for j in range(len(yy) - 1):
            for k in range(len(aa) - 1):
                q = [verts[j][k], verts[j][k + 1], verts[j + 1][k + 1], verts[j + 1][k]]
                if (q[1].co - q[0].co).cross(q[3].co - q[0].co).dot(ray(aa[k])) < 0:
                    q.reverse()
                g = home.faces.new(q)
                g.smooth, g.material_index = True, mat
                paint = src.near(g.calc_center_median() + Vector((0, donor, 0)))
                for lp in g.loops:
                    lp[nl] = normal[lp.vert]
                    if paint and uv:
                        lp[uv].uv = paint(lp.vert.co + Vector((0, donor, 0)))
        self.refresh()
        return gone, max(abs(d) for o in off for d in o)

    # --- end -----------------------------------------------------------------------------------

    def close(self) -> None:
        for o in self.objects:
            bm = self.bms[o.name]
            if o.name in self.touched:
                back = o.matrix_world.inverted()
                turn = o.matrix_world.to_3x3().transposed()
                bm.transform(back)
                if back.determinant() < 0:
                    bmesh.ops.reverse_faces(bm, faces=bm.faces)
                lay = bm.loops.layers.float_vector[NORMAL]
                bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges)
                # skin_closure.py backs some sheets with a reversed twin. Exported as quads the two get different diagonals and no longer coincide.
                twins: dict[frozenset, list] = {}
                for f in bm.faces:
                    if len(f.verts) > 3:
                        twins.setdefault(frozenset(tuple(round(c, 4) for c in v.co) for v in f.verts), []).append(f)
                pairs = [f for fs in twins.values() if len(fs) > 1 for f in fs]
                bmesh.ops.triangulate(bm, faces=pairs, quad_method="SHORT_EDGE", ngon_method="BEAUTY")
                normals = [(turn @ lp[lay]).normalized() for f in bm.faces for lp in f.loops]
                me = bpy.data.meshes.new(o.data.name)
                for m in o.data.materials:
                    me.materials.append(m)
                bm.to_mesh(me)
                me.attributes.remove(me.attributes[NORMAL])
                me.normals_split_custom_set(normals)
                for m in [m for m in o.modifiers if m.type == "EDGE_SPLIT"]:
                    o.modifiers.remove(m)
                old, o.data = o.data, me
                name = old.name
                if not old.users:
                    bpy.data.meshes.remove(old)
                me.name = name
            bm.free()


def _crosses(poly: Sequence[tuple[float, float]], a: Vector, b: Vector) -> bool:
    q = [Vector(p) for p in poly]
    if inside(poly, *a) or inside(poly, *b):
        return True
    return any(intersect_line_line_2d(p, r, a, b) for p, r in zip(q, [*q[1:], q[0]]))


def _along(outline: Outline, pts: Sequence[tuple[float, float]]) -> list[int]:
    """Indices of the points in the order in which the closed outline passes them."""
    key = []
    for x, y in pts:
        p, best, s = Vector((x, y)), (1e9, 0.0), 0.0
        for a, b in zip(outline, [*outline[1:], outline[0]]):
            a, b = Vector(a), Vector(b)
            n = (b - a).length
            t = max(0.0, min(1.0, (p - a).dot(b - a) / max(n * n, 1e-12)))
            best = min(best, ((a + (b - a) * t - p).length, s + t * n))
            s += n
        key.append(best[1])
    return sorted(range(len(pts)), key=key.__getitem__)


def _plate(points: Sequence[Sequence[float]], smooth: float = 1e-6) -> Callable[[float, float], float]:
    """Thin-plate spline depth(a, b) through the points."""
    d = np.asarray(points, float)
    p = d[:, :2]
    r2 = ((p[:, None] - p[None]) ** 2).sum(-1)
    k = np.where(r2 > 0, r2 * np.log(np.maximum(r2, 1e-12)), 0.0) + np.eye(len(p)) * smooth
    q = np.c_[np.ones(len(p)), p]
    sol = np.linalg.lstsq(np.block([[k, q], [q.T, np.zeros((3, 3))]]), np.r_[d[:, 2], np.zeros(3)], rcond=None)[0]

    def at(x: float, y: float) -> float:
        s = ((p - (x, y)) ** 2).sum(-1)
        return float((np.where(s > 0, s * np.log(np.maximum(s, 1e-12)), 0.0) * sol[:-3]).sum() + sol[-3] + sol[-2] * x + sol[-1] * y)
    return at


class _Paint:
    """UV of the original skin at a point, as an affine map from one triangle."""

    def __init__(self, objects: Sequence[bpy.types.Object], plane: Plane) -> None:
        self.plane, self.tris = plane, []
        verts, polys = [], []
        for o in objects:
            me = o.data
            if not me.uv_layers:
                continue
            me.calc_loop_triangles()
            uv = me.uv_layers.active.data
            for t in me.loop_triangles:
                co = [o.matrix_world @ me.vertices[i].co for i in t.vertices]
                polys.append((len(verts), len(verts) + 1, len(verts) + 2))
                verts += co
                self.tris.append((co, [Vector(uv[i].uv) for i in t.loops]))
        self.tree = BVHTree.FromPolygons(verts, polys)

    def at(self, p: Vector, _old: BVHTree) -> Callable[[Vector], tuple[float, float]] | None:
        a, b = self.plane.flat(p)
        hit = self.tree.ray_cast(self.plane.lift(a, b, -50.0), self.plane.into)
        i = hit[2] if hit[0] is not None and hit[1].dot(self.plane.into) < 0 else self.tree.find_nearest(p)[2]
        if i is None:
            return None
        co, uv = self.tris[i]
        q = [Vector(self.plane.flat(c)) for c in co]
        m = Matrix(((q[1].x - q[0].x, q[2].x - q[0].x), (q[1].y - q[0].y, q[2].y - q[0].y)))
        if abs(m.determinant()) < 1e-9:
            return lambda _: tuple(uv[0])
        inv = m.inverted()

        def uv_at(v: Vector) -> tuple[float, float]:
            s, t = inv @ (Vector(self.plane.flat(v)) - q[0])
            return tuple(uv[0] + (uv[1] - uv[0]) * s + (uv[2] - uv[0]) * t)
        return uv_at

    def near(self, p: Vector) -> Callable[[Vector], tuple[float, float]] | None:
        """The same from the triangle nearest to a point, for a surface that is no height field."""
        i = self.tree.find_nearest(p)[2]
        if i is None:
            return None
        co, uv = self.tris[i]
        e, f = co[1] - co[0], co[2] - co[0]
        ee, ef, ff = e.dot(e), e.dot(f), f.dot(f)
        det = ee * ff - ef * ef
        if abs(det) < 1e-14:
            return lambda _: tuple(uv[0])

        def uv_at(v: Vector) -> tuple[float, float]:
            d = v - co[0]
            s, t = (ff * d.dot(e) - ef * d.dot(f)) / det, (ee * d.dot(f) - ef * d.dot(e)) / det
            return tuple(uv[0] + (uv[1] - uv[0]) * s + (uv[2] - uv[0]) * t)
        return uv_at


# --- things made of the cut pieces -----------------------------------------------------------------

def rim_loops(bm: bmesh.types.BMesh) -> list[bmesh.types.BMEdge]:
    return [e for e in bm.edges if len(e.link_faces) == 1]


def shrink(bm: bmesh.types.BMesh, plane: Plane, gap: float) -> None:
    """Pull the free edge of a door in by ``gap``, so a dark seam shows round a closed door."""
    move = {}
    for e in rim_loops(bm):
        f = e.link_faces[0]
        d = (e.verts[1].co - e.verts[0].co).normalized()
        n = f.normal.cross(d)
        if n.dot(f.calc_center_median() - e.verts[0].co) < 0:
            n.negate()
        for v in e.verts:
            move.setdefault(v, []).append(n)
    for v, ns in move.items():
        s = sum(ns, Vector())
        if s.length > 1e-6:
            s.normalize()
            v.co += s * min(gap / max(s.dot(ns[0]), .35), gap * 2.0)


def thicken(bm: bmesh.types.BMesh, thickness: float) -> bmesh.types.BMesh:
    """Inner side and edge of a door as a mesh of its own (another material than the paint outside)."""
    bm.normal_update()
    n_in = bm.loops.layers.float_vector[NORMAL]
    normal: dict[bmesh.types.BMVert, Vector] = {}
    for f in bm.faces:
        for lp in f.loops:
            normal[lp.vert] = normal.get(lp.vert, Vector()) + Vector(lp[n_in])
    inner = bmesh.new()
    low = {v: inner.verts.new(v.co - normal[v].normalized() * thickness) for v in bm.verts if v in normal}
    for f in bm.faces:
        try:
            inner.faces.new([low[v] for v in reversed(f.verts)])
        except ValueError:
            pass
    for e in rim_loops(bm):
        lp = e.link_loops[0]
        a, b = lp.vert, lp.link_loop_next.vert
        pa, pb = inner.verts.new(a.co), inner.verts.new(b.co)
        inner.faces.new((pb, pa, low[a], low[b]))
    return inner


def liner(skin: Skin, plane: Plane, outline: Outline, depth: float, clearance: float = .018, step: float = .12,
          ribs: float = .22, start: tuple[float, float] = (-9e9, 9e9), under: str = "", joined: Sequence[tuple[Outline, float]] = (),
          nearest: bool = False) -> tuple[bmesh.types.BMesh, bmesh.types.BMesh, float]:
    """Walls and roof of a well, and its ribs. The roof stays ``clearance`` under the far skin of the aircraft. Returns the free depth.

    ``under``: the object that covers the well, where another part (a fuselage over a wing root) stands above it.
    ``nearest``: the roof stays under the first skin above the well, not under the last (a bulge that overhangs the body).
    ``joined``: outline and depth of the wells beside this one. Between two wells there is no wall, only the step of the roof.
    ``start``: depths of the outer skin. Skin between it and the roof goes away (``Skin.clear``).
    """
    loop = polyline(outline, step)
    into = plane.into

    def level(a: float, b: float) -> tuple[Vector, Vector] | None:
        hits = skin.hits(plane, a, b)
        first = [h for h in hits if start[0] <= plane.depth(h) <= start[1]]
        if not first:
            return None
        low = first[0]
        if under:
            hits = [h for h in skin.hits(plane, a, b, 12, under) if (h - low).dot(into) < .8] or hits
        far = [h for h in hits if (h - low).dot(into) > .25][:1] if nearest else [h for h in hits[-1:] if (h - low).dot(into) > .035]
        room = min(depth, (far[0] - low).dot(into) - clearance) if far else depth
        return low, low + into * max(room, .012)

    grid = [p for p in loop]
    xs, ys = [p[0] for p in loop], [p[1] for p in loop]
    for i in range(1, int((max(xs) - min(xs)) / step) + 1):
        for j in range(1, int((max(ys) - min(ys)) / step) + 1):
            x, y = min(xs) + i * step, min(ys) + j * step
            if inside(loop, x, y) and near_edge(loop, x, y) > step * .4:
                grid.append((x, y))
    SPOTS = [(a / 5, b / 5) for a in range(6) for b in range(6 - a) if max(a, b, 5 - a - b) < 5]
    for turn in range(6):
        vs, _, fs, *_ = delaunay_2d_cdt([Vector(p) for p in grid], [], [list(range(len(loop)))], 1, 1e-6)
        lev = [level(p.x, p.y) for p in vs]
        known = [i for i, v in enumerate(lev) if v]
        if not known:
            raise ValueError("well: no skin over the outline")
        for i, v in enumerate(lev):
            if v is None:  # just off the skin: take the nearest known depth
                k = min(known, key=lambda q: (vs[q] - vs[i]).length)
                lev[i] = tuple(plane.lift(vs[i].x, vs[i].y, plane.depth(p)) for p in lev[k])
        # A flat roof face between two corners can come through a skin that curves, for example at a wheel bulge on top of the wing:
        # give the roof a corner at the worst place of each such face, and in the last turn lower the corners that are left.
        tops, more, over = [plane.depth(b) for _, b in lev], [], 0.0
        for f in fs:
            worst = (clearance * .5, None)
            for u, v in SPOTS:
                w = (u, v, 1 - u - v)
                q = sum((vs[i] * k for i, k in zip(f, w)), Vector((0, 0)))
                free = level(q.x, q.y)
                if free is None:
                    continue
                high = sum(tops[i] * k for i, k in zip(f, w)) - plane.depth(free[1])
                if high > worst[0]:
                    worst = (high, q)
                if turn == 5 and high > clearance * .5:
                    for i, k in zip(f, w):
                        if k > .2:
                            tops[i] -= high
                            lev[i] = (lev[i][0], lev[i][1] - into * high)
            if worst[1] is not None:
                over = max(over, worst[0])
                if near_edge(loop, *worst[1]) > .012 and inside(loop, *worst[1]):
                    more.append((worst[0], tuple(worst[1])))
        if not more and turn < 5 and over == 0.0:
            break
        for _, q in sorted(more, reverse=True)[:24]:
            if all((q[0] - g[0]) ** 2 + (q[1] - g[1]) ** 2 > .02 ** 2 for g in grid):
                grid.append(q)
    room = sorted((b - a).dot(into) for a, b in (lev[i] for i in known))
    bm, rib = bmesh.new(), bmesh.new()
    top = [bm.verts.new(b) for _, b in lev]
    low = [bm.verts.new(a - into * 0.0) for a, _ in lev[: len(loop)]]
    centre = sum((a for a, _ in lev), Vector()) / len(lev)

    def face(target: bmesh.types.BMesh, corners: Iterable, towards: Vector) -> None:
        f = target.faces.new(corners)
        f.normal_update()
        if f.normal.dot(towards - f.calc_center_median()) < 0:
            f.normal_flip()

    for f in fs:
        face(bm, [top[i] for i in f], sum((lev[i][0] for i in f), Vector()) / 3 - into)
    for i in range(len(loop)):
        j = (i + 1) % len(loop)
        beside = [d for line, d in joined if all(near_edge(line, *q) < .006 for q in (loop[i], loop[j]))]
        if beside:
            step = [lev[k][0] + into * max(beside) for k in (i, j)]
            if all((top[k].co - q).dot(into) > .01 for k, q in zip((i, j), step)):
                face(bm, (bm.verts.new(step[0]), bm.verts.new(step[1]), top[j], top[i]), centre)
            continue
        if (low[i].co - top[i].co).length > 1e-4 or (low[j].co - top[j].co).length > 1e-4:
            face(bm, (low[i], low[j], top[j], top[i]), centre)
    # Ribs run along the longer side of the well, a few centimetres deep.
    if ribs > 0:
        long_y = (max(ys) - min(ys)) >= (max(xs) - min(xs))
        lo, hi = (min(ys), max(ys)) if long_y else (min(xs), max(xs))
        count = max(1, int((hi - lo) / ribs))
        for r in range(1, count + 1):
            pos = lo + (hi - lo) * r / (count + 1)
            other = (min(xs), max(xs)) if long_y else (min(ys), max(ys))
            line = []
            for k in range(11):
                q = other[0] + (other[1] - other[0]) * k / 10
                a, b = (q, pos) if long_y else (pos, q)
                if inside(loop, a, b) and near_edge(loop, a, b) > .012 and (v := level(a, b)) and (v[1] - v[0]).dot(into) > .06:
                    line.append(v[1])
            across = plane.lift(0, 1) if long_y else plane.lift(1, 0)
            for p, q in zip(line, line[1:]):
                if (q - p).length > (other[1] - other[0]) / 5:
                    continue
                w, h = across * .006, into * -.028
                for s in (-1, 1):
                    face(rib, [rib.verts.new(c) for c in (p + w * s, q + w * s, q + w * s + h, p + w * s + h)], p + w * s * 9 + h)
                face(rib, [rib.verts.new(c) for c in (p - w + h, q - w + h, q + w + h, p + w + h)], p + h * 9)
    return bm, rib, room[len(room) // 2]
