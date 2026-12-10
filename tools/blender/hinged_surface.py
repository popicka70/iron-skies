"""Shared rebuild of a wing trailing-edge control surface around a straight hinge.

A rigid aileron turns about one straight axis. Several builders produced ailerons
whose leading edge was bowed (cut at a constant chord fraction of a curved or
noisy planform), laid as a shell over an uncut wing, or sliced by a mis-signed
hinge plane. ``rebuild_trailing_surface`` replaces such a surface with one that is
correct by construction:

1. The *envelope* (the original wing + surface skins, before any cut) is ray-cast
   to sample the outer mould line, so the new surface is flush with the wing.
2. The hinge axis is fitted as a straight line through the nose centres behind a
   straight leading edge; every section's nose is a circular arc centred on that
   axis, so the surface can turn +/-30 deg without leaving or entering the wing.
3. The static wing skins are trimmed one ``gap`` ahead of the nose top, and a cove
   liner, spar wall and two end ribs close the notch so a deflected surface never
   shows a hollow wing.
4. The new object's origin lies on the hinge axis; the caller copies ``axis`` into
   the runtime kinematics (left side: axis points inboard, +angle = trailing edge
   down, as in ``SpitfireExteriorMotionModel``/``FleetExteriorKinematicsModel``).

Frame: Blender, +Y nose, +Z up, metres. ``side`` is -1 (left, x < 0) or +1.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Sequence

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


@dataclass
class TrailingSurface:
    obj: bpy.types.Object      # moving surface, origin on the hinge axis
    cove: bpy.types.Object     # static notch closure (merge into the static airframe)
    axis: Vector               # unit hinge axis in world space (left: points inboard)
    pivot: Vector              # world point on the axis (= obj.location)
    report: dict


def _world_bvh(objs: Sequence[bpy.types.Object]) -> tuple[BVHTree, Vector, Vector]:
    verts: list[Vector] = []
    polys: list[list[int]] = []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        base = len(verts)
        verts.extend(o.matrix_world @ v.co for v in me.vertices)
        polys.extend([base + i for i in p.vertices] for p in me.polygons)
        ev.to_mesh_clear()
    lo = Vector((min(v.x for v in verts), min(v.y for v in verts), min(v.z for v in verts)))
    hi = Vector((max(v.x for v in verts), max(v.y for v in verts), max(v.z for v in verts)))
    return BVHTree.FromPolygons(verts, polys), lo, hi


class Envelope:
    """Vertical ray sampling of a wing's outer mould line."""

    def __init__(self, objs: Sequence[bpy.types.Object], min_abs_nz: float | None = None):
        self.bvh, self.lo, self.hi = _world_bvh(objs)
        self.top = self.hi.z + 1.0
        self.bot = self.lo.z - 1.0
        # Skip near-vertical faces (e.g. the flat slanted faces of a plain hinge cut
        # between a wing and its old surface) so only the outer skins are sampled.
        self.min_abs_nz = min_abs_nz

    def _first(self, origin: Vector, direction: Vector):
        dist = self.top - self.bot
        for _ in range(8):
            loc, nrm, _i, d = self.bvh.ray_cast(origin, direction, dist)
            if loc is None:
                return None
            if self.min_abs_nz is None or abs(nrm.z) >= self.min_abs_nz:
                return loc
            origin = loc + direction * 1e-4
            dist -= d
        return None

    def _z_raw(self, x: float, y: float) -> tuple[float, float] | None:
        down = self._first(Vector((x, y, self.top)), Vector((0, 0, -1)))
        up = self._first(Vector((x, y, self.bot)), Vector((0, 0, 1)))
        if down is None or up is None:
            return None
        return down.z, up.z

    def z(self, x: float, y: float) -> tuple[float, float] | None:
        if self.min_abs_nz is None:
            return self._z_raw(x, y)
        # Bridge narrow slits in the skins (a plain hinge cut leaves 4-12 mm gaps that a
        # vertical ray falls through): outer skin = max/min over y +-12 mm.
        hits = [h for h in (self._z_raw(x, y + d) for d in (-0.012, 0.0, 0.012)) if h is not None]
        if not hits or self._z_raw(x, y) is None and len(hits) < 2:
            return None
        return max(h[0] for h in hits), min(h[1] for h in hits)

    def thickness(self, x: float, y: float) -> float:
        zz = self.z(x, y)
        return zz[0] - zz[1] if zz else 0.0

    def trailing_edge(self, x: float, y_start: float, max_chord: float = 3.0) -> float:
        """Aft-most y with skin under it, searching aft from y_start (which must hit)."""
        step = 0.005
        y = y_start
        last_hit = y_start
        while y > y_start - max_chord:
            y -= step
            if self._z_raw(x, y) is None:
                break
            last_hit = y
        lo, hi = last_hit - step, last_hit
        for _ in range(12):
            mid = 0.5 * (lo + hi)
            if self._z_raw(x, mid) is None:
                lo = mid
            else:
                hi = mid
        return hi

    def leading_edge(self, x: float, y_start: float, max_chord: float = 4.0) -> float:
        """Forward-most y with skin under it, searching forward from y_start."""
        step = 0.005
        y = y_start
        last_hit = y_start
        while y < y_start + max_chord:
            y += step
            if self._z_raw(x, y) is None:
                break
            last_hit = y
        lo, hi = last_hit, last_hit + step
        for _ in range(12):
            mid = 0.5 * (lo + hi)
            if self._z_raw(x, mid) is None:
                hi = mid
            else:
                lo = mid
        return lo


def fit_line(xs: Sequence[float], ys: Sequence[float]) -> tuple[float, float]:
    """Least-squares y = a + b x."""
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx > 1e-12 else 0.0
    return my - b * mx, b


def fit_poly(xs: Sequence[float], ys: Sequence[float], degree: int) -> Callable[[float], float]:
    """Least-squares polynomial (normal equations, small degree) returned as a callable."""
    m = degree + 1
    ata = [[sum(x ** (i + j) for x in xs) for j in range(m)] for i in range(m)]
    aty = [sum(y * x ** i for x, y in zip(xs, ys)) for i in range(m)]
    # Gaussian elimination
    for c in range(m):
        p = max(range(c, m), key=lambda r: abs(ata[r][c]))
        ata[c], ata[p] = ata[p], ata[c]
        aty[c], aty[p] = aty[p], aty[c]
        for r in range(c + 1, m):
            f = ata[r][c] / ata[c][c]
            for k in range(c, m):
                ata[r][k] -= f * ata[c][k]
            aty[r] -= f * aty[c]
    coef = [0.0] * m
    for r in range(m - 1, -1, -1):
        coef[r] = (aty[r] - sum(ata[r][k] * coef[k] for k in range(r + 1, m))) / ata[r][r]
    return lambda x: sum(c * x ** i for i, c in enumerate(coef))


def section_leading_edges(objs: Sequence[bpy.types.Object], xs: Sequence[float]) -> list[float]:
    """Forward-most section y of *objs* at each world x (bisected, not banded)."""
    out = []
    for x in xs:
        best = None
        for o in objs:
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bm.transform(o.matrix_world)
            res = bmesh.ops.bisect_plane(
                bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                plane_co=(x, 0, 0), plane_no=(1, 0, 0))
            ys = [v.co.y for v in res["geom_cut"] if isinstance(v, bmesh.types.BMVert)]
            bm.free()
            if ys:
                best = max(ys) if best is None else max(best, max(ys))
        out.append(best)
    return out


def _cosine_spacing(n: int) -> list[float]:
    return [0.5 * (1.0 - math.cos(math.pi * i / (n - 1))) for i in range(n)]


def rebuild_trailing_surface(
    name: str,
    side: float,
    x_root: float,
    x_tip: float,
    hinge_root_y: float,
    hinge_tip_y: float,
    static_objs: Sequence[bpy.types.Object],
    envelope_objs: Sequence[bpy.types.Object],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    cove_mat: bpy.types.Material | None = None,
    cove_name: str | None = None,
    gap: float = 0.008,
    end_gap: float = 0.012,
    n_span: int = 18,
    n_chord: int = 10,
    te_fit_degree: int | None = None,
    te_fn: Callable[[float], float] | None = None,
    nose_scale: float = 0.96,
    te_min_thickness: float = 0.003,
    skin_thickness: float = 0.004,
    split_angle_deg: float = 30.0,
    line_is_axis: bool = False,
    envelope_min_nz: float | None = None,
) -> TrailingSurface:
    """Rebuild a trailing-edge surface between |x| = x_root..x_tip (see module doc).

    hinge_root_y / hinge_tip_y: plan y of the surface leading edge (nose tip) at
    x_root / x_tip; the leading edge is the straight line between them.
    line_is_axis: the two y values give the hinge axis (the visible upper gap line)
    instead of the nose tip; the nose then extends one radius forward into the cove.
    te_fn: optional |x| -> trailing-edge y override (e.g. a smoothed planform).
    """
    env = Envelope(envelope_objs, envelope_min_nz)
    sx = side

    def le_y(ax: float) -> float:
        t = (ax - x_root) / (x_tip - x_root)
        return hinge_root_y + t * (hinge_tip_y - hinge_root_y)

    mid_ax = 0.5 * (x_root + x_tip)
    te_line: Callable[[float], float] | None = None

    def zz(ax: float, y: float) -> tuple[float, float]:
        # Nudge toward mid-span (up to 15 cm) when an end station falls in a gap of the
        # envelope: the slot between a flap and the aileron root, or a source surface's
        # rounded trailing-edge corner. With a known trailing-edge line the probe keeps
        # its distance from the trailing edge (the edge sweeps along the span).
        for k in range(50):
            probe = ax + (k * 0.003 if ax < mid_ax else -k * 0.003)
            yp = y + (te_line(probe) - te_line(ax)) if te_line is not None else y
            r = env.z(sx * probe, yp)
            if r is not None:
                return r
        raise RuntimeError(f"{name}: envelope miss at x={sx * ax:.3f} y={y:.3f}")

    a0, a1 = x_root + end_gap, x_tip - end_gap
    stations = [a0 + (a1 - a0) * i / (n_span - 1) for i in range(n_span)]

    # 1. Trailing edge per station (sampled on the envelope, optionally smoothed).
    if te_fn is not None:
        te = {ax: te_fn(ax) for ax in stations}
        te_line = te_fn
    else:
        # Fit on the central 80 % so rounded end corners of a source surface (subsurf
        # pulls an open cut piece's corners in) cannot chamfer the new trailing edge.
        dense = [a0 + (a1 - a0) * (0.1 + 0.8 * i / 40) for i in range(41)]
        raw = [env.trailing_edge(sx * ax, le_y(ax) - 0.02) for ax in dense]
        if te_fit_degree is not None:
            poly = fit_poly(dense, raw, te_fit_degree)
            te = {ax: poly(ax) for ax in stations}
            te_line = poly
        else:
            te = {ax: env.trailing_edge(sx * ax, le_y(ax) - 0.02) for ax in stations}

    # 2. Nose centres behind the straight leading edge, then a straight fitted axis.
    centres = []
    for ax in stations:
        y_n = le_y(ax)
        if line_is_axis:
            up, lo = zz(ax, y_n)
            centres.append((ax, y_n, 0.5 * (up + lo)))
            continue
        r = 0.5 * env.thickness(sx * ax, y_n - 0.03)
        for _ in range(4):
            up, lo = zz(ax, y_n - r)
            r = 0.5 * (up - lo) * nose_scale
        up, lo = zz(ax, y_n - r)
        centres.append((ax, y_n - r, 0.5 * (up + lo)))
    ay, by = fit_line([c[0] for c in centres], [c[1] for c in centres])
    az, bz = fit_line([c[0] for c in centres], [c[2] for c in centres])

    def axis_at(ax: float) -> tuple[float, float]:
        return ay + by * ax, az + bz * ax

    # 3. Sections: upper skin TE->nose, nose arc about the axis, lower skin nose->TE.
    rings = []
    radii = []
    arc = [math.radians(a) for a in (90, 60, 30, 0, -30, -60, -90)]
    for ax in stations:
        yc, zc = axis_at(ax)
        up_c, lo_c = zz(ax, yc)
        r = min(up_c - zc, zc - lo_c) * nose_scale
        radii.append(r)
        y_te = te[ax] + 0.0015
        upper, lower = [], []
        for u in _cosine_spacing(n_chord)[:-1]:          # TE (u=0) .. just aft of the nose
            y = y_te + u * (yc - y_te)
            up, lo = zz(ax, y)
            if up - lo < te_min_thickness:
                mid = 0.5 * (up + lo)
                up, lo = mid + 0.5 * te_min_thickness, mid - 0.5 * te_min_thickness
            upper.append((sx * ax, y, up))
            lower.append((sx * ax, y, lo))
        nose = [(sx * ax, yc + r * math.cos(t), zc + r * math.sin(t)) for t in arc]
        ring = upper + nose + list(reversed(lower))
        rings.append(ring if sx < 0 else list(reversed(ring)))

    from aircraft_common import loft  # local import: callers already have it on sys.path

    surf = loft(name, rings, collection, mat, cap_start=True, cap_end=True,
                split_angle_deg=split_angle_deg)
    # Hinge axis through the mid-span station; origin on the axis.
    mid = 0.5 * (x_root + x_tip)
    yc_m, zc_m = axis_at(mid)
    pivot = Vector((sx * mid, yc_m, zc_m))
    # Direction of the fitted line, pointing +x on both sides: +angle = trailing edge down
    # (left: (1, -b_y, -b_z); right is its (x, -y, -z) mirror, as in the runtime models).
    axis = Vector((1.0, sx * by, sx * bz)).normalized()
    for v in surf.data.vertices:
        v.co -= pivot
    surf.location = pivot

    # 4. Static notch: cut line one gap ahead of the nose top (= axis), spar behind the nose.
    max_r = max(radii)

    def cut_y(ax: float) -> float:
        return axis_at(ax)[0] + gap

    def spar_y(ax: float) -> float:
        return axis_at(ax)[0] + max_r + gap

    notch_in, notch_out = x_root, x_tip
    band_lo = env.lo.z - 0.05
    band_hi = env.hi.z + 0.05
    plane_co = Vector((sx * mid, cut_y(mid), 0.0))
    # Cut line y = a + b|x| + gap = a + b*sx*x + gap -> plane normal (-b*sx, 1, 0), forward.
    plane_no = Vector((-by * sx, 1.0, 0.0)).normalized()
    deleted = 0
    for obj in static_objs:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        mw = obj.matrix_world
        mwi = mw.inverted()
        bm.transform(mw)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                               plane_co=plane_co, plane_no=plane_no)
        for ax in (notch_in, notch_out):
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                                   plane_co=(sx * ax, 0, 0), plane_no=(1, 0, 0))
        drop = []
        for f in bm.faces:
            c = f.calc_center_median()
            if (notch_in - 1e-4 <= abs(c.x) <= notch_out + 1e-4 and band_lo <= c.z <= band_hi
                    and (c - plane_co).dot(plane_no) < -1e-5):
                drop.append(f)
        deleted += len(drop)
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.transform(mwi)
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()

    # 5. Cove closure: liner under both skins from the cut to the spar, spar wall,
    #    and two end ribs covering the notch section from the spar to the TE.
    t = skin_thickness
    n_cove = max(8, n_span)
    cove_x = [notch_in + (notch_out - notch_in) * i / (n_cove - 1) for i in range(n_cove)]
    cove_rings = []
    for ax in cove_x:
        yc_, ys_ = cut_y(ax), spar_y(ax)
        u_c, l_c = zz(ax, yc_)
        u_s, l_s = zz(ax, ys_)
        ring = [
            (sx * ax, yc_, u_c), (sx * ax, yc_, u_c - t), (sx * ax, ys_, u_s - t),
            (sx * ax, ys_, l_s + t), (sx * ax, yc_, l_c + t), (sx * ax, yc_, l_c),
        ]
        cove_rings.append(ring)
    verts, faces = [], []
    k = len(cove_rings[0])
    for ring in cove_rings:
        verts.extend(ring)
    for i in range(len(cove_rings) - 1):
        for j in range(k - 1):                      # open strip (U-channel)
            a, b = i * k + j, i * k + j + 1
            c, d = (i + 1) * k + j + 1, (i + 1) * k + j
            faces.append((a, d, c, b) if sx < 0 else (a, b, c, d))
    # End ribs (normal into the notch).
    for ax, inward in ((notch_in, 1.0), (notch_out, -1.0)):
        y_s = spar_y(ax)
        probe = ax + (0.012 if ax < mid_ax else -0.012)
        y_t = env.trailing_edge(sx * probe, y_s) if te_fn is None else te_fn(ax)
        ups, los = [], []
        for u in _cosine_spacing(n_chord):
            y = y_s + u * (y_t + 0.001 - y_s)
            hit = zz(ax, y)
            ups.append((sx * ax, y, hit[0] - 0.0005))
            los.append((sx * ax, y, hit[1] + 0.0005))
        base = len(verts)
        verts.extend(ups + list(reversed(los)))
        poly = tuple(range(base, base + len(ups) * 2))
        # Upper fwd->aft then lower aft->fwd winds with a +x normal; face into the notch.
        want = sx * inward
        faces.append(poly if want > 0 else tuple(reversed(poly)))
    cove_name = cove_name or name + "Cove"
    me = bpy.data.meshes.new(cove_name)
    me.from_pydata(verts, [], faces)
    me.update()
    cove = bpy.data.objects.new(cove_name, me)
    collection.objects.link(cove)
    cove.data.materials.append(cove_mat or mat)
    for p in me.polygons:
        p.use_smooth = False

    chord_root = axis_at(a0)[0] + radii[0] - te[a0]
    chord_tip = axis_at(a1)[0] + radii[-1] - te[a1]
    report = {
        "name": name, "span": round(a1 - a0, 3),
        "chord_root": round(chord_root, 3), "chord_tip": round(chord_tip, 3),
        "nose_r_mm": [round(min(radii) * 1000, 1), round(max(radii) * 1000, 1)],
        "axis": [round(c, 4) for c in axis], "pivot": [round(c, 4) for c in pivot],
        "static_faces_cut": deleted,
    }
    print(f"[hinged_surface] {report}")
    return TrailingSurface(surf, cove, axis, pivot, report)


def godot_axis(axis: Vector) -> tuple[float, float, float]:
    """Blender world axis -> Godot node-local axis (x, z, -y)."""
    return (round(axis.x, 4), round(axis.z, 4), round(-axis.y, 4))


def chord_fraction_hinge(
    objs: Sequence[bpy.types.Object],
    side: float,
    x_root: float,
    x_tip: float,
    fraction: float,
    y_probe: float,
) -> tuple[float, float]:
    """Plan y of the line at *fraction* of the local chord (from the LE) at x_root/x_tip.

    *y_probe* must lie inside the wing at both stations. Use before any cut.
    """
    env = Envelope(objs)
    # Sample 3 cm inside each end (clear of neighbouring flap cut-outs) and extend.
    a0, a1 = x_root + 0.03, x_tip - 0.03
    out = []
    for ax in (a0, a1):
        le = env.leading_edge(side * ax, y_probe)
        te = env.trailing_edge(side * ax, y_probe)
        out.append(le - fraction * (le - te))
    slope = (out[1] - out[0]) / (a1 - a0)
    return out[0] + slope * (x_root - a0), out[0] + slope * (x_tip - a0)


def trim_tab_pose(
    obj: bpy.types.Object, side: float, x0: float, x1: float, inset: float = 0.028
) -> tuple[Vector, float]:
    """Centre and yaw (rad, about +Z) of a trailing-edge tab between |x| x0..x1.

    The tab sits *inset* forward of the surface's trailing edge and is yawed to the
    local trailing-edge line (so it never sticks out across the edge).
    """
    pts = []
    for ax in (x0, x1):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.transform(obj.matrix_world)
        res = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                                     plane_co=(side * ax, 0, 0), plane_no=(1, 0, 0))
        sec = [v.co.copy() for v in res["geom_cut"] if isinstance(v, bmesh.types.BMVert)]
        bm.free()
        te = min(sec, key=lambda p: p.y)
        low = [p for p in sec if p.y < te.y + 0.01]
        pts.append(Vector((side * ax, te.y, sum(p.z for p in low) / len(low))))
    a, b = sorted(pts, key=lambda p: p.x)
    yaw = math.atan2(b.y - a.y, b.x - a.x)
    centre = 0.5 * (a + b) + Vector((0.0, inset, 0.0))
    return centre, yaw
