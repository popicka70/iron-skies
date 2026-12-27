"""Give the tip of a fin and its rudder one smooth side outline: ``[[tip]]`` in ``gear.toml``, used by ``build_gear.py``.

A fin and a rudder that were made one after the other can end in two different tips: a flat rudder top, a step at the hinge, and the hinge
cove standing out in front of the leading edge (La-7; ``tools/check_fin_tip.py`` finds it).

Every vertex above the centre height moves on its ray from a centre at the hinge, so that the old outline comes to lie on the new one and
the inside follows in proportion. UVs and paint move along, so nothing is baked again.
100% original builder (Protected ADR-0015).
"""

from __future__ import annotations

import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from skin_lay import parts_of

STEP = .02      # longest edge along the new outline
RIM = .96       # what lies further out than this share of the radius belongs to the outline
RAMP = .03      # height above the centre over which the change starts
INSIDE = .008   # depth of the hinge cove below the new outline
ANGLES = np.radians(np.arange(0.0, 180.01, .25))


def smooth_curve(points) -> np.ndarray:
    """Points 2 mm apart on a curve through ``points`` (Catmull-Rom, chord length as parameter)."""
    p = np.asarray(points, float)
    t = np.r_[0.0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    slope = np.gradient(p, t, axis=0, edge_order=1)
    out = []
    for i, length in enumerate(np.diff(t)):
        u = np.linspace(0.0, 1.0, max(int(length / .002), 2), endpoint=False)[:, None]
        out.append((2 * u**3 - 3 * u**2 + 1) * p[i] + (u**3 - 2 * u**2 + u) * length * slope[i]
                   + (3 * u**2 - 2 * u**3) * p[i + 1] + (u**3 - u**2) * length * slope[i + 1])
    return np.vstack([*out, p[-1:]])


def radius(centre, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """How far the segments a-b reach from ``centre`` at each of ``ANGLES`` (0 = forward, 90 degrees = up); NaN where there is none."""
    far = np.full(len(ANGLES), np.nan)
    a, b = a - centre, b - centre
    ray = np.stack([np.cos(ANGLES), np.sin(ANGLES)], 1)
    for p, q in zip(a, b):
        sp, sq = ray[:, 0] * p[1] - ray[:, 1] * p[0], ray[:, 0] * q[1] - ray[:, 1] * q[0]
        hit = np.flatnonzero((sp * sq <= 0) & (abs(sp - sq) > 1e-12))
        w = sp[hit] / (sp[hit] - sq[hit])
        far[hit] = np.fmax(far[hit], (ray[hit] * (p + w[:, None] * (q - p))).sum(1))
    return np.where(far > 1e-4, far, np.nan)


class Tip:
    """The map of one object: from its own outline to the new one."""

    def __init__(self, centre, curve: np.ndarray, sides: tuple[np.ndarray, np.ndarray]) -> None:
        self.centre = np.asarray(centre, float)
        self.old = radius(self.centre, *sides)
        new = radius(self.centre, curve[:-1], curve[1:])
        front = np.vstack(sides)[:, 0].mean() > self.centre[0]  # a rudder nose reaches in front of the hinge, but the outline there is the fin's
        known = ~np.isnan(self.old) & ~np.isnan(new) & ((ANGLES <= np.pi / 2) if front else (ANGLES >= np.pi / 2))
        if known.sum() < 90:
            raise SystemExit("[gear] ERROR: tip: the outline does not go round the tip")
        self.scale = np.interp(ANGLES, ANGLES[known], (new / self.old)[known])
        self.old = np.interp(ANGLES, ANGLES[known], self.old[known])

    def polar(self, y: float, z: float) -> tuple[float, float]:
        """Angle and radius, the radius as a share of the old outline."""
        dy, dz = y - self.centre[0], z - self.centre[1]
        a = math.atan2(dz, dy)
        return a, math.hypot(dy, dz) / float(np.interp(a, ANGLES, self.old))

    def move(self, y: float, z: float) -> tuple[float, float]:
        if z <= self.centre[1]:
            return y, z
        a, share = self.polar(y, z)
        w = min(share, 1.0) * min((z - self.centre[1]) / RAMP, 1.0)
        k = 1.0 + (float(np.interp(a, ANGLES, self.scale)) - 1.0) * w
        return tuple(self.centre + k * (np.array((y, z)) - self.centre))

    def turn(self, p: Vector) -> Matrix:
        """What the move does to a normal at ``p``."""
        e = 1e-4
        up, down, fore, aft = self.move(p.y, p.z + e), self.move(p.y, p.z - e), self.move(p.y + e, p.z), self.move(p.y - e, p.z)
        j = Matrix(((1, 0, 0), (0, (fore[0] - aft[0]) / (2 * e), (up[0] - down[0]) / (2 * e)),
                    (0, (fore[1] - aft[1]) / (2 * e), (up[1] - down[1]) / (2 * e))))
        return j.inverted().transposed()


def shape(o: bpy.types.Object, centre, curve: np.ndarray, cove) -> str:
    """Move the tip of ``o``; tall loose parts between the two y of ``cove`` only stay below the outline."""
    me, m = o.data, o.matrix_world.copy()
    back, turn = m.inverted(), m.to_3x3()
    co = [m @ v.co for v in me.vertices]
    part, _ = parts_of(me.polygons, list(range(len(co))))  # not joined by place: the cove touches the skin at the hinge
    span: dict[int, list[Vector]] = {}
    for p, g in zip(me.polygons, part):
        span.setdefault(g, []).extend(co[i] for i in p.vertices)
    inner = {g for g, ps in span.items() if cove and min(p.y for p in ps) >= cove[0] and max(p.y for p in ps) <= cove[1]
             and max(p.z for p in ps) - min(p.z for p in ps) > .5}

    bm = bmesh.new()
    bm.from_mesh(me)
    held = bm.loops.layers.float_vector.new("_normal")
    hidden = bm.verts.layers.int.new("_hidden")  # in the mesh: a set of vertices does not outlive the subdivision
    corner = iter(me.corner_normals)
    for f, g in zip(bm.faces, part):
        for lp in f.loops:
            lp[held] = turn @ next(corner).vector
            lp.vert[hidden] = g in inner
    bm.transform(m)
    edges = [e for e in bm.edges if not e.verts[0][hidden] and max(v.co.z for v in e.verts) > centre[1]]
    tip = Tip(centre, curve, tuple(np.array([(e.verts[k].co.y, e.verts[k].co.z) for e in edges]) for k in (0, 1)))

    def on_rim(v) -> bool:
        return not v[hidden] and v.co.z > centre[1] and tip.polar(v.co.y, v.co.z)[1] > RIM

    for _ in range(6):
        long = [e for e in bm.edges if e.calc_length() > STEP and all(map(on_rim, e.verts))]
        if not long:
            break
        faces = {f for e in long for f in e.link_faces}
        bmesh.ops.subdivide_edges(bm, edges=long, cuts=1)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4 and (f in faces or any(v.co.z > centre[1] for v in f.verts))])
    most, count = 0.0, 0
    at = {v: v.co.copy() for v in bm.verts}
    for v, p in at.items():
        if v[hidden]:
            line = float(np.interp(-p.y, -curve[:, 0], curve[:, 1])) - INSIDE
            v.co.z = min(p.z, line)
        else:
            v.co.y, v.co.z = tip.move(p.y, p.z)
        d = (v.co - p).length
        most, count = max(most, d), count + (d > 1e-5)
    for f in bm.faces:
        for lp in f.loops:
            p = at[lp.vert]
            if (lp.vert.co - p).length > 1e-6 and not lp.vert[hidden]:
                lp[held] = tip.turn(p) @ lp[held]
    bm.transform(back)
    bm.verts.layers.int.remove(hidden)
    bm.to_mesh(me)
    layer = me.attributes["_normal"]
    normals = [(turn.transposed() @ Vector(d.vector)).normalized() for d in layer.data]
    me.attributes.remove(layer)
    bm.free()
    me.normals_split_custom_set(normals)
    me.update()
    return f"{count} vertices, up to {most * 1000:.0f} mm; {len(inner)} loose part(s) of the hinge below the outline"


def tip(spec: dict) -> None:
    """``outline``: [y, z] from the leading edge over the top to the trailing edge; ``centre``: per object [y, z]. Runs after ``[[lay]]``."""
    for r in spec.get("tip", ()):
        curve = smooth_curve(r["outline"])
        for name, centre in r["centre"].items():
            o = bpy.data.objects.get(name)
            if o is None:
                raise SystemExit(f"[gear] ERROR: tip: no object {name}")
            print(f"[gear] tip {r.get('name', '')}: {name}: {shape(o, centre, curve, r.get('cove'))}")
