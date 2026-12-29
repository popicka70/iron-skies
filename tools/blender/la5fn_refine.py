"""La-5FN shape corrections LA1 to LA5 of spec 0119, used by ``build_la5fn.py``.

The donor (manilov.ap, CC BY 4.0) already is a cut-down La-5: its spine, canopy section, fin fillet
and exhaust channel agree with the drawings and the period photographs. The first builder lowered
the spine by 0.2 m, invented a round canopy and boxes over the exhausts, and passed the triangulated
skin through subdivision *and* decimation, which tore it. This module keeps the donor's shape:

* ``smooth_skin``    triangles back to quads, then one subdivision that passes through the donor
                     points; no decimation. Openings and lips stay sharp.
* ``build_fuselage`` LA1, LA2: skin, clean exhaust channel, corner normals taken before the cuts.
* ``exhaust_group``  LA1: one flap and eight pipes per side, port is the mirror of starboard.
* ``seat_fin``       LA3: the fin's own fillet rests on the restored spine.
* ``canopy_ring`` .. LA5: flat-sided section, rear glazing that runs into the spine.

Frame: Blender, +X starboard, +Y nose, +Z up, metres. Shared with ``build_la5fn_cockpit.py``.
"""

from __future__ import annotations

import math
from typing import Callable, Sequence

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from gear_doors import Fold, circle, fit_error, main_doors, near, rim_lid, skin_over, skin_tree, well_rows
from refine_yak1 import empty_at, split_off
from vvs_refine import add_loft, new_object, render_shots

# --- LA2: spine & fuselage envelope ---------------------------------------------------------------

SPINE_Z = 0.738  # AFM 50-40 (May 1949) cut-down spine: +0.740 m behind canopy, sloping to +0.718 m at y=-4.05


def _step(a: float, b: float, v: float) -> float:
    t = min(1.0, max(0.0, (v - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def raise_spine(p: Vector) -> float:
    """Height delta on the donor rear fuselage: lowers spine to AFM 50-40 (+0.740 -> +0.718 m)
    and lifts rear belly gently ahead of the tailwheel bay while leaving cockpit sill untouched."""
    slope_z = -0.026 - 0.020 * _step(-2.25, -4.05, p.y)
    spine = slope_z * _step(0.45, 0.68, p.z) * _step(-1.65, -2.25, p.y) * _step(-5.05, -4.40, p.y)
    belly = 0.024 * _step(0.0, -0.25, p.z) * _step(-1.80, -2.50, p.y) * _step(-4.28, -3.70, p.y)
    return spine + belly


def shape_fuselage_x(p: Vector) -> float:
    """Broaden rear wooden fuselage gently to match AFM 50-40 planform half-width (0.370 m at y=-2.50)."""
    return p.x * (1.0 + 0.080 * _step(-1.70, -2.40, p.y) * _step(-4.25, -3.50, p.y))


def reshape_skirt_verts(nm: str, verts: list[Vector]) -> list[Vector]:
    """Align dorsal supercharger scoop and chin oil cooler with PD AFM 50-40 / 41st GIAP / UMMC refs."""
    if nm == "Line_G12-FACES.001":
        y0, y1 = min(v.y for v in verts), max(v.y for v in verts)
        k = (2.290 - y0) / max(0.1, y1 - y0)
        out = []
        for v in verts:
            yn = y0 + (v.y - y0) * k
            # Fair aft tail of dorsal scoop smoothly into the cowling roof (41st GIAP / UMMC photos)
            aft_taper = _step(1.30, 0.86, yn)
            zn = v.z - 0.020 * _step(0.56, 0.64, v.z) - 0.048 * aft_taper * _step(0.50, 0.66, v.z)
            xn = v.x * (1.0 - 0.12 * aft_taper)
            out.append(Vector((xn, yn, zn)))
        return out
    if nm in ("Line__II07-FACES.001", "Box01-FACES.001"):
        # Tuck chin oil cooler forward beneath mid-aft cowling (y=+0.96..+1.78, floor z=-0.755 m)
        # and curve flat-bottomed boxy lip into a smooth rounded semi-oval bath (UMMC White 72 / right 3/4)
        z_top = -0.580
        z_scale = (-0.755 - z_top) / (-0.841 - z_top)
        out = []
        for v in verts:
            y_new = 1.770 + (v.y - 1.350) * 1.18
            z_new = v.z if v.z >= z_top else z_top + (v.z - z_top) * z_scale
            x_new = v.x * 0.86
            # Round outer lower corners upward into semi-oval profile (keeps centerline floor at -0.755)
            x_frac = min(1.0, abs(x_new) / 0.22)
            if z_new < -0.66:
                z_new += 0.034 * (x_frac ** 2.2) * _step(-0.65, -0.75, z_new)
            if nm == "Box01-FACES.001":
                # Seat rear oil-cooler exit flap neatly flush instead of hanging low
                z_new = max(z_new, -0.742)
                y_new = min(y_new, 1.18)
            out.append(Vector((x_new, y_new, z_new)))
        return out
    return verts


def reshape_fin(fin: bpy.types.Object, hinge_y: float = -5.120) -> None:
    """Align vertical fin LE, crest height (1.530 m), and rudder TE with AFM 50-40 before sternpost bisection."""
    bm = bmesh.new()
    bm.from_mesh(fin.data)
    z_base = 0.720
    z_scale = (1.530 - z_base) / (1.588 - z_base)
    for v in bm.verts:
        p = v.co
        # Lower fillet foot slightly to sit on lowered spine (+0.720 m) and scale fin height to 1.530 m
        if p.z > z_base:
            p.z = z_base + (p.z - z_base) * z_scale
        else:
            p.z -= 0.042 * _step(0.55, 0.72, p.z) * _step(-5.10, -4.55, p.y)
        # Shift fin leading edge aft onto AFM 50-40 curve, keeping vertical hinge_y locked
        if p.y > hinge_y:
            p.y -= 0.088 * _step(0.73, 0.98, p.z) * _step(hinge_y, hinge_y + 0.35, p.y)
        else:
            w_aft = _step(hinge_y, hinge_y - 0.38, p.y)
            # Fuller upper rudder TE (z ~ 1.0..1.35) and tucked lower rudder heel (z < 0.45)
            p.y -= 0.072 * _step(0.84, 1.14, p.z) * (1.0 - _step(1.28, 1.49, p.z)) * w_aft
            p.y += 0.062 * _step(0.46, 0.20, p.z) * w_aft
    bm.to_mesh(fin.data)
    bm.free()
    fin.data.update()


# --- LA5: canopy ----------------------------------------------------------------------------------

CANOPY_BOW_Y = -0.700
CANOPY_SLIDE_REAR_Y = -1.430
CANOPY_REAR_Y = -2.278
CANOPY_FOOT_Y = -0.290
CANOPY_MID_ARCH_Y = -1.830

# Flat 55 mm armoured windscreen pane, 48.01 degrees from the vertical.
ARMOUR_Y_BOT, ARMOUR_Z_BOT, ARMOUR_HW_BOT = -0.290, 0.6405, 0.146
ARMOUR_Y_TOP, ARMOUR_Z_TOP, ARMOUR_HW_TOP = -0.575, 0.897, 0.086

# (y, half-width at the sill, sill z, crown z). The sill follows the cut edge of the fuselage.
CANOPY_STATIONS = [
    (-2.278, 0.045, 0.731, 0.739),
    (-2.250, 0.120, 0.696, 0.745),
    (-2.200, 0.179, 0.654, 0.757),
    (-2.150, 0.214, 0.629, 0.770),
    (-2.100, 0.243, 0.608, 0.783),
    (-2.050, 0.266, 0.588, 0.796),
    (-2.000, 0.285, 0.562, 0.810),
    (-1.950, 0.303, 0.536, 0.824),
    (-1.830, 0.311, 0.532, 0.856),
    (-1.430, 0.328, 0.523, 0.928),
    (-1.300, 0.331, 0.521, 0.931),
    (-0.760, 0.339, 0.515, 0.929),
    (-0.700, 0.337, 0.518, 0.922),
    (-0.650, 0.303, 0.557, 0.912),
    (-0.600, 0.278, 0.576, 0.902),
    (-0.575, 0.265, 0.584, 0.897),
    (-0.500, 0.236, 0.602, 0.8295),
    (-0.450, 0.215, 0.611, 0.7845),
    (-0.400, 0.195, 0.620, 0.7395),
    (-0.360, 0.180, 0.627, 0.7035),
    (-0.290, 0.158, 0.632, 0.6405),
]


def interp_canopy(y: float) -> tuple[float, float, float]:
    """(half-width at the sill, sill z, crown z) at a station."""
    s = CANOPY_STATIONS
    y = min(max(y, s[0][0]), s[-1][0])
    for a, b in zip(s, s[1:]):
        if a[0] <= y <= b[0]:
            u = (y - a[0]) / (b[0] - a[0])
            return tuple(a[k] + (b[k] - a[k]) * u for k in (1, 2, 3))
    raise ValueError(y)


def _unit_arch(n: int = 160) -> list[tuple[float, float]]:
    """Half section from the sill (1, 0) to the crown (0, 1): flat side, then a round cap."""
    side = [(1.0 - 0.30 * i / n, 0.58 * i / n) for i in range(n)]
    p = ((0.70, 0.58), (0.55, 0.87), (0.40, 1.0), (0.0, 1.0))
    cap = []
    for i in range(n + 1):
        t = i / n
        b = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)
        cap.append(tuple(sum(b[k] * p[k][a] for k in range(4)) for a in (0, 1)))
    return side + cap


_ARCH = _unit_arch()


def resample(pts: Sequence[tuple[float, float]], n: int) -> list[tuple[float, float]]:
    """n points at equal arc length, ends kept."""
    acc = [0.0]
    for a, b in zip(pts, pts[1:]):
        acc.append(acc[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    out, k = [], 0
    for i in range(n):
        s = acc[-1] * i / (n - 1)
        while k < len(pts) - 2 and acc[k + 1] < s:
            k += 1
        u = min(1.0, (s - acc[k]) / max(1e-12, acc[k + 1] - acc[k]))
        out.append((pts[k][0] + (pts[k + 1][0] - pts[k][0]) * u, pts[k][1] + (pts[k + 1][1] - pts[k][1]) * u))
    return out


def canopy_ring(y: float, count: int = 41, inflate: float = 0.0) -> list[tuple[float, float, float]]:
    """Canopy section at y, starboard sill over the crown to the port sill."""
    w, sill, top = interp_canopy(y)
    w, h = w + inflate, top + inflate - sill
    half = resample([(w * a, sill + h * b) for a, b in _ARCH], (count + 1) // 2)
    return [(x, y, z) for x, z in half] + [(-x, y, z) for x, z in reversed(half[:-1])]


def windscreen_ring(y: float, across: int = 4, up: int = 10) -> list[tuple[float, float, float]]:
    """Windscreen section: flat pane, straight quarter panels, rounding into the bow behind the pane."""
    w, sill, crown = interp_canopy(y)
    u = min(1.0, max(0.0, (y - ARMOUR_Y_BOT) / (ARMOUR_Y_TOP - ARMOUR_Y_BOT)))
    hw = ARMOUR_HW_BOT + (ARMOUR_HW_TOP - ARMOUR_HW_BOT) * u
    zp = ARMOUR_Z_BOT + (ARMOUR_Z_TOP - ARMOUR_Z_BOT) * u
    half = [(w + (hw - w) * i / up, sill + (zp - sill) * i / up) for i in range(up)]
    half += [(hw * (1 - i / across), zp) for i in range(across + 1)]
    if y < ARMOUR_Y_TOP:
        t = 1.0 - (1.0 - (y - ARMOUR_Y_TOP) / (CANOPY_BOW_Y - ARMOUR_Y_TOP)) ** 1.6
        dense = canopy_ring(CANOPY_BOW_Y, count=401)[:201]
        k = min(range(201), key=lambda i: abs(dense[i][0] - ARMOUR_HW_TOP))
        bow = resample([(p[0], p[2]) for p in dense[:k + 1]], up + 1)[:-1]
        bow += resample([(p[0], p[2]) for p in dense[k:]], across + 1)
        w0, s0, _ = interp_canopy(ARMOUR_Y_TOP)
        top = [(w0 + (ARMOUR_HW_TOP - w0) * i / up, s0 + (ARMOUR_Z_TOP - s0) * i / up) for i in range(up)]
        top += [(ARMOUR_HW_TOP * (1 - i / across), ARMOUR_Z_TOP) for i in range(across + 1)]
        half = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for a, b in zip(top, bow)]
    return [(x, y, z) for x, z in half] + [(-x, y, z) for x, z in reversed(half[:-1])]


def _strap(bm: bmesh.types.BMesh, pts: Sequence, normals: Sequence, width: float, thick: float = 0.008) -> None:
    """Flat bar along a path; it stands ``thick`` proud along the normals and sits 3 mm deep."""
    pts, rings = [Vector(p) for p in pts], []
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        n = Vector(normals[i])
        n = (n - t * n.dot(t)).normalized()
        w = t.cross(n) * (width * 0.5)
        rings.append([p - w - n * 0.003, p + w - n * 0.003, p + w * 0.86 + n * thick, p - w * 0.86 + n * thick])
    add_loft(bm, rings)


def _ring_normals(ring: Sequence) -> list[Vector]:
    r = [Vector(p) for p in ring]
    out = []
    for i in range(len(r)):
        d = r[min(i + 1, len(r) - 1)] - r[max(i - 1, 0)]
        out.append(Vector((d.z, 0.0, -d.x)).normalized())
    return out


def _hoop(bm: bmesh.types.BMesh, ring: Sequence, width: float) -> None:
    _strap(bm, ring, _ring_normals(ring), width)


def _side_strap(bm: bmesh.types.BMesh, ys: Sequence[float], ring: Callable, index: int, width: float,
                shift: tuple[float, float] = (0.0, 0.0)) -> None:
    """Strap along the canopy at a fixed point of the section, on both sides."""
    for side in (1, -1):
        pts, nrm = [], []
        for y in ys:
            r = ring(y)
            n, p = _ring_normals(r)[index], r[index]
            pts.append((side * (p[0] + shift[0]), y, p[2] + shift[1]))
            nrm.append((side * n.x, 0.0, n.z))
        _strap(bm, pts, nrm, width)


def _glass(name: str, rings: Sequence[Sequence], mat, split_deg: float) -> bpy.types.Object:
    bm = bmesh.new()
    faces = add_loft(bm, rings, closed=False)
    ctr = Vector((0.0, sum(r[0][1] for r in rings) / len(rings), 0.50))
    for f in faces:
        f.normal_update()
        if f.normal.dot(f.calc_center_median() - ctr) < 0.0:
            f.normal_flip()
    return new_object(name, bm, mat, smooth_deg=split_deg, collection="EXTERIOR")


def _span(a: float, b: float, n: int) -> list[float]:
    return [a + (b - a) * i / n for i in range(n + 1)]


def build_glazing(mats: dict, empty: Callable, repivot: Callable, parent_keep: Callable,
                  exterior: bpy.types.Collection) -> None:
    """LA5: windscreen, sliding hood and rear glazing with flat frames, on the donor's canopy section."""
    def frame(name: str, build: Callable[[bmesh.types.BMesh], None]) -> bpy.types.Object:
        bm = bmesh.new()
        build(bm)
        return new_object(name, bm, mats["frame_amt11"], smooth_deg=30, collection="EXTERIOR")

    ws_ys = _span(CANOPY_BOW_Y, ARMOUR_Y_TOP, 5) + [y for y, *_ in CANOPY_STATIONS if y > ARMOUR_Y_TOP]
    canopy = _glass("Canopy", [windscreen_ring(y) for y in ws_ys], mats["glass"], 24.0)

    def windscreen(bm: bmesh.types.BMesh) -> None:
        _hoop(bm, canopy_ring(CANOPY_BOW_Y + 0.016, 33), 0.038)
        pane = Vector((0.0, ARMOUR_Z_TOP - ARMOUR_Z_BOT, ARMOUR_Y_BOT - ARMOUR_Y_TOP)).normalized()
        bot = [Vector((s * ARMOUR_HW_BOT, ARMOUR_Y_BOT, ARMOUR_Z_BOT)) for s in (1, -1)]
        top = [Vector((s * ARMOUR_HW_TOP, ARMOUR_Y_TOP, ARMOUR_Z_TOP)) for s in (1, -1)]
        for k, s in ((0, 1), (1, -1)):
            _strap(bm, [bot[k], top[k]], [pane + Vector((0.45 * s, 0, 0))] * 2, 0.034, 0.010)
        # Gently arched upper header over the flat 55 mm front armour pane (Mayorov / UMMC photos)
        top_arch = [
            top[0],
            Vector((ARMOUR_HW_TOP * 0.55, ARMOUR_Y_TOP - 0.008, ARMOUR_Z_TOP + 0.009)),
            Vector((0.0, ARMOUR_Y_TOP - 0.012, ARMOUR_Z_TOP + 0.013)),
            Vector((-ARMOUR_HW_TOP * 0.55, ARMOUR_Y_TOP - 0.008, ARMOUR_Z_TOP + 0.009)),
            top[1],
        ]
        _strap(bm, top_arch, [pane] * len(top_arch), 0.030, 0.010)
        _strap(bm, bot, [pane, pane], 0.028, 0.009)
        _side_strap(bm, ws_ys, windscreen_ring, 0, 0.028)
        # Iconic La-5FN horizontal side-pane divider bar aligned seamlessly with hood side rail (index 10)
        bow_r33 = canopy_ring(CANOPY_BOW_Y + 0.016, 33)
        for s, idx_bow in ((1, 10), (-1, 22)):
            p_aft = Vector(bow_r33[idx_bow])
            z_bar = p_aft.z
            u_b = min(1.0, max(0.0, (z_bar - ARMOUR_Z_BOT) / (ARMOUR_Z_TOP - ARMOUR_Z_BOT)))
            y_fwd = ARMOUR_Y_BOT + (ARMOUR_Y_TOP - ARMOUR_Y_BOT) * u_b
            x_fwd = s * (ARMOUR_HW_BOT + (ARMOUR_HW_TOP - ARMOUR_HW_BOT) * u_b)
            p_fwd = Vector((x_fwd, y_fwd, z_bar))
            p_mid_y = 0.5 * (p_fwd.y + p_aft.y)
            r_mid = [Vector(p) for p in windscreen_ring(p_mid_y) if p[0] * s >= 0.0]
            p_mid = min(r_mid, key=lambda p: abs(p.z - z_bar))
            n_out = Vector((s * 0.90, 0.14, 0.40)).normalized()
            _strap(bm, [p_fwd, p_mid, p_aft], [n_out, n_out, n_out], 0.024, 0.009)
    frame("WindscreenFrame", windscreen)

    pivot = Vector((0.0, CANOPY_BOW_Y, 0.521))
    hood = empty("CanopyHood", pivot, exterior)
    parent_keep(hood, canopy)
    hood_ys = _span(CANOPY_SLIDE_REAR_Y, CANOPY_BOW_Y, 8)
    repivot(_glass("CanopyHoodGlass", [canopy_ring(y, 29) for y in hood_ys], mats["glass"], 55.0), pivot, hood)

    def ring33(y: float) -> list:
        return canopy_ring(y, 33)

    def hood_frame(bm: bmesh.types.BMesh) -> None:
        _hoop(bm, ring33(CANOPY_BOW_Y - 0.018), 0.038)
        _hoop(bm, ring33(CANOPY_SLIDE_REAR_Y + 0.020), 0.042)
        _side_strap(bm, hood_ys, ring33, 0, 0.030)
        _side_strap(bm, hood_ys, ring33, 10, 0.022)  # horizontal side rail aligned with windscreen bar
    repivot(frame("CanopyHoodFrame", hood_frame), pivot, hood)

    rear_ys = [s[0] for s in CANOPY_STATIONS if s[0] < CANOPY_SLIDE_REAR_Y] + [-1.63, CANOPY_SLIDE_REAR_Y]
    _glass("RearCanopyGlass", [canopy_ring(y, 29) for y in sorted(rear_ys)], mats["glass"], 55.0)

    def rear_frame(bm: bmesh.types.BMesh) -> None:
        _hoop(bm, ring33(CANOPY_SLIDE_REAR_Y - 0.014), 0.028)
        _hoop(bm, ring33(CANOPY_MID_ARCH_Y), 0.028)
        edge = [ring33(y) for y in sorted(rear_ys, reverse=True)]
        pts = [r[0] for r in edge] + [(0.0, CANOPY_REAR_Y - 0.006, SPINE_Z + 0.001)] + [r[-1] for r in reversed(edge)]
        nrm = [_ring_normals(r)[0] for r in edge] + [Vector((0, 0, 1))] + [_ring_normals(r)[-1] for r in reversed(edge)]
        _strap(bm, pts, nrm, 0.024, 0.006)
        for s in (1, -1):  # the hood slides back on a rail below the fixed glazing, photo la5fn-6
            rail = [Vector((s * (interp_canopy(y)[0] + 0.012), y, interp_canopy(y)[1] - 0.022)) for y in (-1.45, -1.70, -1.94)]
            _strap(bm, rail, [Vector((s, 0.0, 0.35))] * 3, 0.016, 0.010)
    frame("RearCanopyFrame", rear_frame)


# --- skin -----------------------------------------------------------------------------------------

def smooth_skin(o: bpy.types.Object, sharp_deg: float = 33.0, levels: int = 1) -> None:
    """Quads, then Catmull-Clark through the original points. Sharp edges and rims stay sharp."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.join_triangles(bm, faces=[f for f in bm.faces if len(f.verts) == 3], cmp_seam=False, cmp_sharp=False,
                             cmp_uvs=False, cmp_vcols=False, cmp_materials=False,
                             angle_face_threshold=math.radians(25.0), angle_shape_threshold=math.radians(70.0))
    layer = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
    for e in bm.edges:
        e[layer] = 1.0 if not e.is_manifold or e.calc_face_angle(0.0) > math.radians(sharp_deg) else 0.0
    bm.normal_update()
    # Along the skin the points may slide (stations are 0.02 to 1.2 m apart); its height is kept.
    free = [None if any(e[layer] > 0.5 for e in v.link_edges) else v.normal.copy() for v in bm.verts]
    # The rounded lips of the gun ports are 3 mm wide: the correction for the large faces would fold them.
    lip = [any(e.calc_length() < 0.012 for e in v.link_edges) for v in bm.verts]
    bm.to_mesh(o.data)
    bm.free()
    want = [v.co.copy() for v in o.data.vertices]
    mod = o.modifiers.new("Smooth", "SUBSURF")
    mod.levels = mod.render_levels = levels
    mod.use_creases = True
    for _ in range(4):
        dg = bpy.context.evaluated_depsgraph_get()
        ev = o.evaluated_get(dg)
        got = [ev.data.vertices[i].co.copy() for i in range(len(want))]
        off = [Vector() if small else w - g if n is None else n * n.dot(w - g)
               for n, small, w, g in zip(free, lip, want, got)]
        for v, d in zip(o.data.vertices, off):
            v.co += d
        o.data.update()
        bpy.context.view_layer.update()
    err = max(d.length for d in off)
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=mod.name)
    print(f"[la5fn] {o.name}: {len(o.data.polygons)} faces, donor points met to {err * 1000:.2f} mm")


def _clean_exhaust_channel(bm: bmesh.types.BMesh) -> None:
    """LA1: remove the donor's wedge-shaped flap and close the cowling lip with one clean strip."""
    # The donor doubles the rear corner of the channel in rows 18 mm apart; one row subdivides cleanly.
    row = [v for v in bm.verts if 0.695 < v.co.y < 0.706 and abs(v.co.x) > 0.48 and -0.20 < v.co.z < 0.34]
    weld = {}
    for v in bm.verts:
        if 0.680 < v.co.y < 0.725 and v not in row and abs(v.co.x) > 0.48 and -0.20 < v.co.z < 0.34:
            to = min(row, key=lambda r: (r.co - v.co).length)
            if (to.co - v.co).length < 0.024:
                weld[v] = to
    bmesh.ops.weld_verts(bm, targetmap=weld)
    for side in (1, -1):
        def on_flap(v: bmesh.types.BMVert) -> bool:
            x, y, z = v.co.x * side, v.co.y, v.co.z
            return 0.69 < y < 0.73 and -0.177 < z < 0.319 and x > 0.560 - 0.25 * max(0.0, z - 0.20)
        drop = {f for v in bm.verts if on_flap(v) for f in v.link_faces}
        bmesh.ops.delete(bm, geom=list(drop), context="FACES")
        rim = [v for v in bm.verts if v.is_boundary and v.co.x * side > 0.49 and 0.69 < v.co.y < 0.99
               and -0.21 < v.co.z < 0.34]
        lip = sorted((v for v in rim if v.co.y > 0.975), key=lambda v: v.co.z)
        wall = sorted((v for v in rim if 0.95 < v.co.y < 0.97), key=lambda v: v.co.z)
        near = lambda x, y, z: min(bm.verts, key=lambda v: (v.co - Vector((side * x, y, z))).length)  # noqa: E731
        low = [near(0.548, 0.701, -0.179), near(0.524, 0.961, -0.176)]
        high = [near(0.518, 0.701, 0.325), near(0.498, 0.961, 0.334)]
        lip = [v for v in lip if -0.206 < v.co.z < 0.309]
        wall = [v for v in wall if v not in (low[1], high[1])]
        if len(lip) != 7 or len(wall) != 7:
            raise RuntimeError(f"exhaust channel: lip {[v.co[:] for v in lip]}, wall {[v.co[:] for v in wall]}; {[v.co[:] for v in low + high]}")
        new = [bm.faces.new((lip[i], lip[i + 1], wall[i + 1], wall[i])) for i in range(6)]
        new.append(bm.faces.new([lip[0], low[0], low[1], wall[0]]))
        new.append(bm.faces.new([lip[-1], high[0], high[1], wall[-1]]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)


def build_fuselage(donor: dict, extra: Sequence[bpy.types.Object], mats: dict, cuts: tuple[float, float],
                   build_mesh_obj: Callable, join_meshes: Callable, set_part_tag: Callable,
                   exterior: bpy.types.Collection) -> tuple[list[bpy.types.Object], BVHTree]:
    """LA1, LA2: donor skin with its real spine, cut into front, centre and rear.

    Corner normals are computed on the uncut skin and carried through the cuts, so the joints do not
    show. (The old nearest-face transfer gave 6 % of the corners a normal more than 60 degrees off.)
    """
    skin = build_mesh_obj("FuselageSkin", donor["verts"], donor["faces"], exterior, mats["airframe"],
                          split_angle_deg=180.0)
    bm = bmesh.new()
    bm.from_mesh(skin.data)
    bmesh.ops.symmetrize(bm, input=bm.verts[:] + bm.edges[:] + bm.faces[:], direction="X", dist=1e-4)
    # EXT-01 (spec 0145): strip donor Line_R01 internal cockpit-well / dashboard / bulkhead faces
    # inside the cabin cavity while keeping 100% of the outward-facing outer fuselage skin intact.
    inner_cockpit_faces = []
    for f in bm.faces:
        c = f.calc_center_median()
        if -1.65 < c.y < -0.30 and abs(c.x) < 0.35 and -0.15 < c.z < 0.65:
            n = f.normal
            if (
                (c.x * n.x < -0.02)
                or (n.y < -0.45)
                or (n.z < -0.45)
                or (abs(c.x) < 0.24 and c.z < 0.605 and n.z < 0.35)
            ):
                inner_cockpit_faces.append(f)
    if inner_cockpit_faces:
        bmesh.ops.delete(bm, geom=inner_cockpit_faces, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        print(f"[la5fn] stripped {len(inner_cockpit_faces)} internal donor cockpit faces from fuselage skin")
    _clean_exhaust_channel(bm)
    for v in bm.verts:
        v.co.z += raise_spine(v.co)
        v.co.x = shape_fuselage_x(v.co) * (1.0 - 0.24 * min(1.0, max(0.0, (-4.80 - v.co.y) / 0.30)))  # sternpost as thick as the rudder
    bm.to_mesh(skin.data)
    bm.free()
    smooth_skin(skin)
    skin.data.calc_loop_triangles()
    surface = BVHTree.FromPolygons([v.co.copy() for v in skin.data.vertices],
                                   [tuple(t.vertices) for t in skin.data.loop_triangles])

    whole = join_meshes("FuselageIntact", [skin, *extra], exterior)
    bm = bmesh.new()
    bm.from_mesh(whole.data)
    for y in cuts:
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, y, 0), plane_no=(0, 1, 0))
    bm.to_mesh(whole.data)
    bm.free()
    me = whole.data
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(34.0))
    keep = me.attributes.new("skin_normal", "FLOAT_VECTOR", "CORNER")
    keep.data.foreach_set("vector", [c for n in me.corner_normals for c in n.vector])
    # Cut the exhaust channel and the gun troughs out of the skin's UV islands: the channel wall runs smoothly
    # into the side plate and would unwrap on top of the cowling. The stored normals keep the shading.
    def recessed(f: bmesh.types.BMFace) -> bool:
        c = f.calc_center_median()
        gun = 1.760 < c.y < 2.070 and math.hypot(abs(c.x) - 0.260, c.z - 0.526) < 0.0285
        return gun or (0.700 < c.y < 0.976 and -0.186 < c.z < 0.336 and 0.45 < abs(c.x) < 0.606)
    bm = bmesh.new()
    bm.from_mesh(me)
    channel = {f for f in bm.faces if recessed(f)}
    bmesh.ops.split_edges(bm, edges=[e for e in bm.edges
                                     if not e.smooth or len({f in channel for f in e.link_faces}) == 2])
    bm.to_mesh(me)
    bm.free()

    parts = []
    front, rear = cuts
    for name, inside in (("FuselageFront", lambda y: y > front), ("FuselageCenter", lambda y: rear < y < front),
                         ("FuselageRear", lambda y: y < rear)):
        part = whole.copy()
        part.data = me.copy()
        part.name = part.data.name = name
        exterior.objects.link(part)
        bm = bmesh.new()
        bm.from_mesh(part.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if not inside(f.calc_center_median().y)], context="FACES")
        bm.to_mesh(part.data)
        bm.free()
        part.data.normals_split_custom_set([a.vector[:] for a in part.data.attributes["skin_normal"].data])
        part.data.attributes.remove(part.data.attributes["skin_normal"])
        set_part_tag(part, 0)
        parts.append(part)
    bpy.data.objects.remove(whole, do_unlink=True)
    return parts, surface


# --- LA1: flap and pipes --------------------------------------------------------------------------

FLAP_HINGE_Y, FLAP_EDGE_Y = 0.990, 0.735
FLAP_Z = (-0.198, 0.312)
PIPE_COUNT, PIPE_RADIUS, PIPE_END_Y = 8, 0.0225, 0.755


def exhaust_group(surface: BVHTree, mats: dict, set_part_tag: Callable) -> tuple[bpy.types.Object, list[bpy.types.Object]]:
    """LA1: hinged rectangular flap flush with the cowling, eight pipes in the channel behind it.

    Photos la5fn-3, -4, -6, -8 and -11: the front edge is flush with the cowling, the rear edge stands
    off the flat side plate, and the pipe ends are only seen from behind.
    """
    def side_x(y: float, z: float) -> float:
        hit = surface.ray_cast(Vector((1.2, y, z)), Vector((-1, 0, 0)), 1.2)[0]
        return hit.x

    nz, zs = 10, _span(*FLAP_Z, 10)
    cowl = [side_x(FLAP_HINGE_Y + 0.004, z) for z in zs]
    wall = [side_x(0.700, z) for z in zs]
    flap, bores, pipes = bmesh.new(), bmesh.new(), bmesh.new()
    for s in (1, -1):
        # Upper and lower split side cooling gills flanking the mid-side exhaust outlet (UMMC / 41st GIAP)
        for z_lo, z_hi in ((FLAP_Z[0], 0.048), (0.066, FLAP_Z[1])):
            zs_g = _span(z_lo, z_hi, 5)
            cowl_g = [side_x(FLAP_HINGE_Y + 0.004, z) for z in zs_g]
            rows = []
            for v in range(5):  # hinge to trailing edge; clean flush 4-deg cowl flap
                t = v / 4
                y = FLAP_HINGE_Y + (FLAP_EDGE_Y - FLAP_HINGE_Y) * t
                rows.append([(cowl_g[i] + 0.003 + 0.008 * t, y, z) for i, z in enumerate(zs_g)])
            outer = [[Vector((s * x, y, z)) for x, y, z in r] for r in rows]
            inner = [[Vector((s * (x - 0.0055), y, z)) for x, y, z in r] for r in rows]
            add_loft(flap, [o + list(reversed(i)) for o, i in zip(outer, inner)])
            hinge = [Vector((s * (cowl_g[i] + 0.0025), FLAP_HINGE_Y + 0.004, z)) for i, z in enumerate(zs_g)]
            _strap(flap, hinge, [Vector((s, 0, 0))] * len(zs_g), 0.013, 0.004)
        pitch = (FLAP_Z[1] - FLAP_Z[0] - 0.036) / PIPE_COUNT
        for k in range(PIPE_COUNT):
            z = FLAP_Z[0] + 0.018 + pitch * (k + 0.5)
            i = min(nz - 1, int((z - zs[0]) / (zs[1] - zs[0])))
            x1 = 0.5 * (wall[i] + cowl[i]) + 0.006
            a, b = Vector((s * (x1 - 0.030), 0.968, z)), Vector((s * x1, PIPE_END_Y, z))
            if s > 0:  # `FleetExhaustAndPropModel.Wave3.cs` puts the flames here
                print(f"[la5fn] pipe {k} end x {b.x:.3f} y {b.y:.3f} z {b.z:.3f}")
            d = (b - a).normalized()
            u = Vector((0, 0, 1))
            w = d.cross(u).normalized()

            def ring(c: Vector, r: float) -> list[Vector]:
                return [c + (u * math.cos(q) + w * math.sin(q)) * r for q in (math.tau * j / 12 for j in range(12))]
            r, ri = PIPE_RADIUS, PIPE_RADIUS - 0.0035
            add_loft(pipes, [ring(a, r), ring(b, r), ring(b, ri), ring(b - d * 0.06, ri)], cap_start=False, cap_end=False)
            add_loft(bores, [ring(b - d * 0.058, ri), ring(b - d * 0.062, ri)])
    plate = new_object("ExhaustFlap", flap, mats["airframe"], smooth_deg=30, collection="EXTERIOR")
    set_part_tag(plate, 9)
    return plate, [new_object("ExhaustPipes", pipes, mats["hot_steel"], collection="EXTERIOR"),
                   new_object("ExhaustPipeBores", bores, mats["exhaust_bore"], collection="EXTERIOR")]


# --- LA3: fin -------------------------------------------------------------------------------------

def seat_fin(fin: bpy.types.Object, surface: BVHTree) -> None:
    """LA3: sink the lower rim of the fin fillet 4 mm into the fuselage, so no edge stands off."""
    bm = bmesh.new()
    bm.from_mesh(fin.data)
    n = 0
    for v in bm.verts:
        if v.is_boundary and v.co.y > -5.10 and v.co.z > 0.55:
            p, nrm, _, dist = surface.find_nearest(v.co)
            if p is not None and dist < 0.06:
                v.co = p - nrm * 0.004
                n += 1
    bm.to_mesh(fin.data)
    bm.free()
    print(f"[la5fn] fin fillet seated at {n} rim points")


def rudder_nose(rudder: bpy.types.Object, hinge_y: float, mat) -> bpy.types.Object:
    """Round leading edge of the rudder, as thick as the rudder at every height (a plain cylinder stood out
    of the thin tip)."""
    edge = sorted((v.co.z, abs(v.co.x)) for v in rudder.data.vertices
                  if abs(v.co.y - hinge_y) < 0.004 and abs(v.co.x) > 0.002)
    rings = []
    for z in _span(edge[0][0] + 0.02, edge[-1][0] - 0.03, 12):
        a = max((e for e in edge if e[0] <= z), key=lambda e: e[0])
        b = min((e for e in edge if e[0] >= z), key=lambda e: e[0])
        r = max(0.003, 0.92 * min(a[1], b[1], 0.039))
        rings.append([Vector((r * math.cos(q), hinge_y + r * math.sin(q), z)) for q in (math.tau * i / 10 for i in range(10))])
    bm = bmesh.new()
    add_loft(bm, rings)
    return new_object("RudderHingeNose", bm, mat, smooth_deg=40, collection="EXTERIOR")


# --- fast loop ------------------------------------------------------------------------------------

# The same numbers are in FleetExteriorKinematicsModel.ResolveGearKinematics("la5fn").
FOLD = Fold(pivot=(1.545, .455, -.340), deg=83.0, yaw_aft=-2.0, out=.030, up=-.030, inner_deg=80.0)
BRACE_PIVOT = Vector((1.100, .423, -.390))
DOOR_SPLIT = .330


# Rim of the tail wheel bay on the starboard side: y, x, z. The bay takes the whole round of the belly.
TAIL_RIM = ((-4.332, .121, -.088), (-4.350, .135, -.045), (-4.375, .141, -.012), (-4.42, .136, .002), (-4.50, .126, .016),
            (-4.60, .112, .034), (-4.70, .099, .058), (-4.80, .083, .074), (-4.860, .066, .066), (-4.895, .045, .020))


def folding_gear(set_part_tag: Callable) -> None:
    """Doors that close the wells flush, and separate nodes for inner door and side brace."""
    skin = skin_tree([bpy.data.objects[n] for n in ("ExteriorStatic", "FuselageFront", "FuselageCenter")])
    middle = lambda x: .637 if x < .80 else .54 if x < 1.01 else .43 - .07 * (x - 1.01)

    def painted(name: str, bm: bmesh.types.BMesh, parent: bpy.types.Object) -> None:
        set_part_tag(new_object(name, bm, "airframe", parent, collection="EXTERIOR"), 7)

    for side, s in (("L", -1), ("R", 1)):
        flip = lambda v: Vector((s * v[0], v[1], v[2]))
        wheel = near(circle(s * .48, .637, .365), .012)
        leg = near([(s * x, y) for x, y in ((.78, .26), (1.64, .26), (1.64, .52), (.78, .68))], .012)
        x0, x1 = sorted((s * .05, s * 1.85))
        z_at = skin_over(skin, (x0, x1, .12, 1.16), lambda x, y: wheel(x, y) or leg(x, y), (-.66, -.42))
        rows = well_rows(skin, z_at, s, (.08, 1.68), .83, (.1, 1.2), middle, steps=(1.002, 1.018))
        door, inner, hinge = main_doors(s, FOLD, rows, z_at, DOOR_SPLIT)
        print(f"[la5fn] {side}: door {rows[0][0]:.3f}..{rows[-1][0]:.3f}, step to the skin {fit_error(skin, rows, z_at, 0) * 1e3:.1f} mm")
        split_off(f"GearAssembly{side}", f"GearBraceMesh{side}", f"GearBrace{side}", flip(BRACE_PIVOT), None,
                  lambda lo, hi, m, n: min(abs(lo.x), abs(hi.x)) < 1.20)
        bpy.data.objects.remove(bpy.data.objects[f"GearDoors{side}"])
        painted(f"GearDoors{side}", door, bpy.data.objects[f"GearMain{side}"])
        painted(f"GearInnerDoorMesh{side}", inner, empty_at(f"GearInnerDoor{side}", hinge, None))

    lid = rim_lid(TAIL_RIM, lambda y: -.168 + (-4.332 - y) / .563 * .150, 3.0, 6)
    painted("TailWheelDoorsClosed", lid, empty_at("GearStowedTail", bpy.data.objects["GearTail"].matrix_world.translation.copy(), None))


def preview(shots: str) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.use_denoising = False  # this Blender has no OpenImageDenoise
    render_shots("la5fn", shots)
