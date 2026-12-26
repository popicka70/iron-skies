"""Doors that close the wheel wells flush, for main legs that swing inward (`yak9`, `la5fn`, `la7`).

The skin over an open well is rebuilt from the skin around it, so a closed door is flush by construction.
Split in two and turned back by the retraction angle, it becomes the door on the leg and the inner door.
The game folds the parts with the same numbers: `FleetExteriorKinematicsModel.ResolveGearKinematics`.

Frame: Blender, +X starboard, +Y nose, +Z up, metres. Specs describe the starboard side.
100% original builder (Protected ADR-0015).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Sequence

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from refine_yak3 import append, solidify

GAP, THICK = .003, .010
Surface = Callable[[float, float], float]


@dataclass(frozen=True)
class Fold:
    """Leg down -> leg stowed. The game holds the same numbers."""
    pivot: tuple[float, float, float]
    deg: float
    yaw_aft: float
    out: float
    up: float
    inner_deg: float

    def matrix(self, s: int) -> Matrix:
        p = Vector((s * self.pivot[0], *self.pivot[1:]))
        return (Matrix.Translation(p + Vector((s * self.out, 0, self.up)))
                @ Matrix.Rotation(math.radians(s * self.yaw_aft), 4, "Z")
                @ Matrix.Rotation(math.radians(s * self.deg), 4, "Y") @ Matrix.Translation(-p))


def skin_tree(objects: Sequence[bpy.types.Object]) -> BVHTree:
    bm = bmesh.new()
    for o in objects:
        me = o.data.copy()
        me.transform(o.matrix_world)
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    return tree


def below(tree: BVHTree, x: float, y: float) -> Vector | None:
    return tree.ray_cast(Vector((x, y, -2.0)), Vector((0, 0, 1)))[0]


def thin_plate(points: Sequence[Sequence[float]], smooth: float = 1e-6) -> Surface:
    """Smooth z(x, y) through the points."""
    data = np.asarray(points, float)
    p = data[:, :2]
    r2 = ((p[:, None] - p[None]) ** 2).sum(-1)
    k = np.where(r2 > 0, r2 * np.log(np.maximum(r2, 1e-12)), 0.0) + np.eye(len(p)) * smooth
    q = np.c_[np.ones(len(p)), p]
    sol = np.linalg.solve(np.block([[k, q], [q.T, np.zeros((3, 3))]]), np.r_[data[:, 2], np.zeros(3)])

    def z_at(x: float, y: float) -> float:
        d = ((p - (x, y)) ** 2).sum(-1)
        return float((np.where(d > 0, d * np.log(np.maximum(d, 1e-12)), 0.0) * sol[:-3]).sum() + sol[-3] + sol[-2] * x + sol[-1] * y)
    return z_at


def skin_over(tree: BVHTree, box: tuple[float, float, float, float], in_hole: Callable[[float, float], bool],
              z_range: tuple[float, float], step: float = .022, flat: float = .8) -> Surface:
    """Surface over an opening, from the skin in ``box`` outside ``in_hole``. Edges such as a nose are left out."""
    x0, x1, y0, y1 = box
    pts = []
    for i in range(int((x1 - x0) / step) + 1):
        for j in range(int((y1 - y0) / step) + 1):
            x, y = x0 + i * step, y0 + j * step
            if in_hole(x, y):
                continue
            h = tree.ray_cast(Vector((x, y, -2.0)), Vector((0, 0, 1)))
            if h[0] is not None and abs(h[1].z) > flat and z_range[0] < h[0].z < z_range[1]:
                pts.append(h[0][:])
    return thin_plate(pts[:: max(1, len(pts) // 700)])


def rows_over(tree: BVHTree, z_at: Surface, along: Sequence[float], across: tuple[float, float], start: Callable[[float], float],
              axis: int, depth: float = .03) -> list[tuple[float, float, float]]:
    """(position, low, high) of the opening for each position on ``axis`` (0: along x, 1: along y)."""
    def is_open(a: float, b: float) -> bool:
        x, y = (a, b) if axis == 0 else (b, a)
        h = below(tree, x, y)
        return h is None or h.z > z_at(x, y) + depth
    rows = []
    for a in along:
        b0 = start(a)
        if not is_open(a, b0):
            continue
        ends = []
        for lim in across:
            b, d = b0, math.copysign(.004, lim - b0)
            while (lim - b) * d > 0 and is_open(a, b + d):
                b += d
            ends.append(b + d * .5)
        rows.append((a, ends[0], ends[1]))
    return rows


def panel(rows: Sequence[tuple[float, float, float]], z_at: Surface, axis: int, cells: int) -> bmesh.types.BMesh:
    """Thin door over the rows, outside face down, on the surface."""
    bm = bmesh.new()
    grid = []
    for a, lo, hi in rows:
        lo, hi = lo + GAP, hi - GAP
        line = []
        for k in range(cells + 1):
            b = lo + (hi - lo) * k / cells
            x, y = (a, b) if axis == 0 else (b, a)
            line.append(bm.verts.new((x, y, z_at(x, y))))
        grid.append(line)
    for r, q in zip(grid, grid[1:]):
        for k in range(cells):
            f = bm.faces.new((r[k], q[k], q[k + 1], r[k + 1]))
            f.normal_update()
            if f.normal.z > 0:
                f.normal_flip()
    solidify(bm, THICK)
    return bm


def round_ends(a: float, b: float, n: int) -> list[float]:
    return [a + (b - a) * (.5 - .5 * math.cos(math.pi * i / (n - 1))) for i in range(n)]


def main_doors(s: int, fold: Fold, rows: Sequence[tuple[float, float, float]], z_at: Surface,
               split: float) -> tuple[bmesh.types.BMesh, bmesh.types.BMesh, Vector]:
    """Leg door and inner door in the gear-down pose, and the hinge of the inner door."""
    def at(x: float) -> tuple[float, float, float]:
        for r, q in zip(rows, rows[1:]):
            if min(r[0], q[0]) <= x <= max(r[0], q[0]):
                t = (x - r[0]) / (q[0] - r[0])
                return (x, r[1] + (q[1] - r[1]) * t, r[2] + (q[2] - r[2]) * t)
        raise ValueError(f"door split {x} is outside the well")
    cut = s * split
    outer = [r for r in rows if s * r[0] > split + .012] + [at(cut + s * GAP / 2)]
    inner = [r for r in rows if s * r[0] < split - .012] + [at(cut - s * GAP / 2)]
    order = lambda part: sorted(part, key=lambda r: r[0])
    leg, bay = bmesh.new(), bmesh.new()
    shut = panel(order(outer), z_at, 0, 3)
    append(leg, shut, fold.matrix(s).inverted())
    shut.free()
    edge = min(inner, key=lambda r: s * r[0])
    hinge = Vector((edge[0], (edge[1] + edge[2]) / 2, 0))
    hinge.z = z_at(hinge.x, hinge.y)
    shut = panel(order(inner), z_at, 0, 3)
    append(bay, shut, Matrix.Translation(hinge) @ Matrix.Rotation(math.radians(s * fold.inner_deg), 4, "Y") @ Matrix.Translation(-hinge))
    shut.free()
    return leg, bay, hinge


def fit_error(tree: BVHTree, rows: Sequence[tuple[float, float, float]], z_at: Surface, axis: int) -> float:
    """Largest step between the rebuilt surface and the real skin, 8 mm outside the opening."""
    worst = 0.0
    for a, lo, hi in rows[1:-1]:
        for b in (lo - .008, hi + .008):
            x, y = (a, b) if axis == 0 else (b, a)
            h = below(tree, x, y)
            if h is not None:
                worst = max(worst, abs(h.z - z_at(x, y)))
    return worst


def near(points: Sequence[tuple[float, float]], pad: float) -> Callable[[float, float], bool]:
    """True inside or within ``pad`` of a polygon."""
    poly = [Vector(p) for p in points]

    def test(x: float, y: float) -> bool:
        p, inside = Vector((x, y)), False
        for a, b in zip(poly, [*poly[1:], poly[0]]):
            if (a.y > y) != (b.y > y) and x < (b.x - a.x) * (y - a.y) / (b.y - a.y) + a.x:
                inside = not inside
            t = max(0.0, min(1.0, (p - a).dot(b - a) / (b - a).length_squared))
            if (a + (b - a) * t - p).length < pad:
                return True
        return inside
    return test


def circle(cx: float, cy: float, r: float, n: int = 32) -> list[tuple[float, float]]:
    return [(cx + r * math.cos(math.tau * (i + .5) / n), cy + r * math.sin(math.tau * (i + .5) / n)) for i in range(n)]


def open_ends(tree: BVHTree, z_at: Surface, a0: float, a1: float, start: Callable[[float], float], axis: int) -> tuple[float, float]:
    """First and last position on ``axis`` where the skin is open, searched from the middle outward."""
    ends = []
    for lim in (a0, a1):
        a = (a0 + a1) / 2
        d = math.copysign(.002, lim - a)
        while (lim - a) * d > 0 and rows_over(tree, z_at, [a + d], (start(a) - .002, start(a) + .002), start, axis):
            a += d
        ends.append(a)
    return ends[0], ends[1]


def well_rows(tree: BVHTree, z_at: Surface, s: int, ends: tuple[float, float], neck: float, limits: tuple[float, float],
              middle: Callable[[float], float], steps: Sequence[float] = ()) -> list[tuple[float, float, float]]:
    """Rows over a round wheel well and its leg trough; ``neck`` is where they meet, ``steps`` are extra rows."""
    start = lambda x: middle(abs(x))
    a, b = sorted(abs(e) for e in open_ends(tree, z_at, s * ends[0], s * ends[1], start, 0))
    xs = [a, a + .004, a + .012, *round_ends(a, neck, 15)[2:], *(neck + (b - neck) * i / 6 for i in range(1, 6)), *steps,
          b - .030, b - .012, b - .004, b]
    xs = [x for x in sorted(xs) if a <= x <= b]
    return rows_over(tree, z_at, [s * x for x in xs], limits, start, 0)


def rim_lid(rim: Sequence[tuple[float, float, float]], keel: Callable[[float], float], power: float, cells: int) -> bmesh.types.BMesh:
    """Closed tail wheel doors, two halves from the keel line up to the rim (y, x, z) of the bay."""
    def z_at(x: float, y: float) -> float:
        a, b = next(((a, b) for a, b in zip(rim, rim[1:]) if b[0] <= y <= a[0]), (rim[-2], rim[-1]))
        t = (y - a[0]) / (b[0] - a[0])
        xe, ze = (a[k] + (b[k] - a[k]) * t for k in (1, 2))
        return keel(y) + (ze - keel(y)) * min(1.0, abs(x) / xe) ** power
    lid = bmesh.new()
    for half in ([(y, -x, 0.0) for y, x, _ in rim], [(y, 0.0, x) for y, x, _ in rim]):
        door = panel(half, z_at, 1, cells)
        append(lid, door)
        door.free()
    return lid


def well_liner(rows: Sequence[tuple[float, float, float]], z_at: Surface, roof: Callable[[float, float], float]) -> bmesh.types.BMesh:
    """Walls and roof above the opening, seen from below."""
    bm = bmesh.new()
    low = [(bm.verts.new((x, a, z_at(x, a))), bm.verts.new((x, b, z_at(x, b)))) for x, a, b in rows]
    top = [(bm.verts.new((x, a, roof(x, a))), bm.verts.new((x, b, roof(x, b)))) for x, a, b in rows]
    faces = [(low[0][0], low[0][1], top[0][1], top[0][0]), (low[-1][0], low[-1][1], top[-1][1], top[-1][0])]
    for i in range(len(rows) - 1):
        faces += [(low[i][k], low[i + 1][k], top[i + 1][k], top[i][k]) for k in (0, 1)]
        faces.append((top[i][0], top[i + 1][0], top[i + 1][1], top[i][1]))
    spine = [Vector((x, (a + b) / 2, z_at(x, (a + b) / 2))) for x, a, b in rows]
    for f in faces:
        face = bm.faces.new(f)
        face.normal_update()
        c = face.calc_center_median()
        if face.normal.dot(min(spine, key=lambda p: (p - c).length) - c) < 0:
            face.normal_flip()
    return bm
