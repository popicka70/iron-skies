"""Modular exterior geometry and material refinements for Yakovlev Yak-1 (Spec 0150).

Separated from ``refine_yak1.py`` to keep every module well below the 1200-line
``check_file_sizes.py`` ratchet while preserving exported helpers in ``refine_yak1.py``.
Original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
from typing import Callable, Sequence

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from vvs_refine import (
    add_ball, add_loft, add_tube, islands, new_object, obj, world_bmesh,
)
from yak1_canopy_shape import (
    CANOPY_ARMOUR_BOT_Z, CANOPY_BROW_BOW_U, CANOPY_HOOD_MID_Y, CANOPY_HOOD_REAR_Y,
    CANOPY_REAR_END_Y, CANOPY_WS_BOW_Y, CANOPY_WS_FOOT_Y, REAR_WINDOW,
    armour_arch_outline, armour_arch_top_point, brow_pane, canopy_arch_point, canopy_arch_points,
    quarter_pane, rear_surface,
)

FUSELAGE = ("FuselageFront", "FuselageCenter", "FuselageRear")
AXIS = Vector((0.0, -0.5, 0.52))
SKIRT_Z = (0.385, 0.410, 0.435, 0.458, 0.480)


def _smoothstep(a: float, b: float, v: float) -> float:
    t = min(max((v - a) / (b - a), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def _orient(bm: bmesh.types.BMesh, faces, out: Callable[[Vector], Vector]) -> None:
    bm.normal_update()
    for f in faces:
        if f.normal.dot(out(f.calc_center_median())) < 0.0:
            f.normal_flip()


def _grid(rings: Sequence[Sequence[Vector]], ref: Vector) -> bmesh.types.BMesh:
    bm = bmesh.new()
    faces = add_loft(bm, rings, closed=False)
    _orient(bm, faces, lambda c: Vector((c.x, 0.0, c.z - ref.z)) + Vector((0.0, 0.3 if c.y > 0.0 else 0.0, 0.0)))
    return bm


def _add_strip(bm: bmesh.types.BMesh, left: Sequence[Vector], right: Sequence[Vector], centre: Vector,
               out: float, inn: float) -> None:
    rings = []
    for i, (a, b) in enumerate(zip(left, right)):
        j, k = max(i - 1, 0), min(i + 1, len(left) - 1)
        n = ((left[k] + right[k]) - (left[j] + right[j])).cross(b - a)
        if n.length < 1e-8:
            n = Vector((0.0, 0.0, 1.0))
        else:
            n.normalize()
        ref = Vector((centre.x, (a.y + b.y) * 0.5 if centre.y is None else centre.y, centre.z))
        if n.dot((a + b) * 0.5 - ref) < 0.0:
            n = -n
        rings.append([a + n * out, b + n * out, b - n * inn, a - n * inn])
    add_loft(bm, rings)


def _up_section(sec: Sequence[Vector], side: int, dist: float) -> Vector:
    pts = sec if side < 0 else sec[::-1]
    for a, b in zip(pts, pts[1:]):
        step = (b - a).length
        if dist <= step:
            return a.lerp(b, dist / max(step, 1e-9))
        dist -= step
    return pts[-1]


def _arch_strip(bm: bmesh.types.BMesh, y0: float, y1: float, out: float = 0.0045, inn: float = 0.006) -> None:
    a, b = canopy_arch_points(y0, 29), canopy_arch_points(y1, 29)
    _add_strip(bm, a, b, Vector((0.0, (y0 + y1) * 0.5, 0.52)), out, inn)


def _bvh_of(*names: str) -> BVHTree:
    bm = bmesh.new()
    for name in names:
        with world_bmesh(obj(name)) as src:
            vm = {v: bm.verts.new(v.co) for v in src.verts}
            for f in src.faces:
                bm.faces.new([vm[v] for v in f.verts])
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    return tree


def _set_bsdf(mat_name: str, rgb: tuple[float, float, float] | None = None,
              rough: float | None = None, metallic: float | None = None) -> None:
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes:
        return
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return
    if rgb is not None:
        bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    if rough is not None:
        bsdf.inputs["Roughness"].default_value = rough
    if metallic is not None:
        bsdf.inputs["Metallic"].default_value = metallic


def build_yak1_canopy(drop_islands_fn, replace_mesh_fn, cut_polygon_fn) -> None:
    """EXT-02: Smooth rounded-arch windscreen with curved brow pane, mid-hood arch + upper-shoulder
    longitudinal hood rails, zero vertical rear-hood slit, larger trapezoidal-D rear windows, and
    seamless rear collar blend with zero hull poke-through.
    """
    ref = Vector((0.0, -0.30, 0.42))
    outline = armour_arch_outline(9)
    bl, br = outline[0], outline[1]
    top_arch = list(reversed(outline[2:]))  # port (-X) to starboard (+X)

    # 1. Fixed windscreen glass: flat arched armour pane + curved panoramic brow + curved side quarters
    glass = bmesh.new()
    f_arm = glass.faces.new([glass.verts.new(p) for p in outline])
    _orient(glass, [f_arm], lambda _c: Vector((0.0, 1.0, 1.0)))
    bmesh.ops.triangulate(glass, faces=[f_arm])

    brow_rings = [
        [brow_pane(-1.0 + 2.0 * iu / 12.0, iv / 4.0) for iu in range(13)]
        for iv in range(5)
    ]
    brow_fs = add_loft(glass, brow_rings, closed=False)
    _orient(glass, brow_fs, lambda c: Vector((c.x * 0.4, 0.25, 1.0)))

    for s in (-1.0, 1.0):
        q = add_loft(
            glass,
            [[quarter_pane(s, h / 6.0, v / 8.0) for v in range(9)] for h in range(7)],
            closed=False,
        )
        _orient(glass, q, lambda c, s=s: Vector((s, 0.28, 0.25)))
    replace_mesh_fn("Canopy", glass, "glass", smooth_deg=35.0)

    # 2. Sliding hood glazing (extends 6 mm under rear roof lip to seal vertical slit)
    hood_ys = [CANOPY_WS_BOW_Y + (CANOPY_HOOD_REAR_Y - 0.006 - CANOPY_WS_BOW_Y) * k / 12.0 for k in range(13)]
    replace_mesh_fn("CanopyHoodGlass", _grid([canopy_arch_points(y, 29) for y in hood_ys[::2]], AXIS), "glass", smooth_deg=180.0)

    # 3. Windscreen exterior framing (painted camo via tag=4): arched armour rebate, corner struts, main bow
    up_arm = (armour_arch_top_point(0.0) - (bl + br) * 0.5).normalized()
    bm = bmesh.new()
    _add_strip(bm, [bl - up_arm * 0.012, br - up_arm * 0.012], [bl + up_arm * 0.020, br + up_arm * 0.020], ref, 0.004, 0.008)
    arch_lo = [p - up_arm * 0.019 for p in top_arch]
    arch_hi = [brow_pane(-1.0 + 2.0 * i / (len(top_arch) - 1), 0.14) for i in range(len(top_arch))]
    _add_strip(bm, arch_lo, arch_hi, ref, 0.0045, 0.008)

    tvs = [i / 8.0 for i in range(9)]
    for s, b_pt, t_pt in ((-1.0, bl, top_arch[0]), (1.0, br, top_arch[-1])):
        edge = [b_pt.lerp(t_pt, v) for v in tvs]
        flat = [e + Vector((-s * 0.015, 0.0, 0.0)) for e in edge]
        side = [e + (q - e).normalized() * min(0.015, (q - e).length) for e, q in zip(edge, (quarter_pane(s, 0.12, v) for v in tvs))]
        _add_strip(bm, flat, edge, ref, 0.0045, 0.008)
        _add_strip(bm, edge, side, ref, 0.0045, 0.008)
        strut_c = [brow_pane(s, k / 5.0) for k in range(6)]
        strut_in = [brow_pane(s * 0.87, k / 5.0) for k in range(6)]
        strut_out = [quarter_pane(s, k / 5.0, 0.90) for k in range(6)]
        _add_strip(bm, strut_in, strut_c, ref, 0.0045, 0.008)
        _add_strip(bm, strut_c, strut_out, ref, 0.0045, 0.008)
        ths = [i / 8.0 for i in range(9)]
        _add_strip(
            bm,
            [quarter_pane(s, h, 0.0) + Vector((s * 0.005, 0.0, -0.020)) for h in ths],
            [quarter_pane(s, h, 0.09) for h in ths],
            ref, 0.004, 0.008,
        )
    _arch_strip(bm, CANOPY_WS_BOW_Y + 0.024, CANOPY_WS_BOW_Y - 0.004, 0.0055, 0.008)

    cowl = _bvh_of(*FUSELAGE)
    path = [quarter_pane(-1.0, h, 0.0) for h in (1.0, 0.9, 0.75, 0.6, 0.45, 0.3, 0.15, 0.0)]
    path += [Vector((x, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z)) for x in (-0.11, -0.055, 0.0, 0.055, 0.11)]
    path += [Vector((-p.x, p.y, p.z)) for p in reversed(path[:8])]
    rows = []
    for i, p in enumerate(path):
        t = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
        n = Vector((-t.y, t.x, 0.0)).normalized()
        q = p + n * 0.045
        hit = cowl.ray_cast(q + Vector((0.0, 0.0, 0.12)) + n * 0.04, Vector((-n.x * 0.5, -n.y * 0.5, -1.0)).normalized(), 0.5)[0]
        low = hit if hit and (hit - p).length < 0.11 else p + n * 0.035 - Vector((0.0, 0.0, 0.03))
        high = p + n * 0.005 + Vector((0.0, 0.0, 0.012))
        rows.append([high, high.lerp(low, 0.4) + Vector((0.0, 0.0, 0.001)), low + n * 0.004 - Vector((0.0, 0.0, 0.003))])
    _orient(bm, add_loft(bm, rows, closed=False), lambda c: Vector((c.x, max(c.y, 0.0), 0.6)))
    replace_mesh_fn("WindscreenFrame", bm, "airframe", 4)

    # 4. Sliding greenhouse hood framing: front arch, forward-of-center mid arch, rear arch & bottom sliding rails
    #    (NO mid-window or upper-shoulder longitudinal bar — authentic wrap-around early Yak-1 plexiglass, R1-06)
    bm = bmesh.new()
    _arch_strip(bm, CANOPY_WS_BOW_Y - 0.002, CANOPY_WS_BOW_Y - 0.032, 0.0055, 0.005)
    _arch_strip(bm, CANOPY_HOOD_MID_Y + 0.011, CANOPY_HOOD_MID_Y - 0.011, 0.0046, 0.004)
    _arch_strip(bm, CANOPY_HOOD_REAR_Y + 0.034, CANOPY_HOOD_REAR_Y - 0.008, 0.0055, 0.005)
    for s in (-1, 1):
        low, high = [], []
        for y in hood_ys:
            yy = min(max(y, CANOPY_HOOD_REAR_Y - 0.006), CANOPY_WS_BOW_Y - 0.002)
            sec = canopy_arch_points(yy, 35)
            low.append(_up_section(sec, s, 0.0) + Vector((s * 0.003, 0.0, -0.022)))
            high.append(_up_section(sec, s, 0.026))
        _add_strip(bm, low, high, AXIS, 0.005, 0.005)
    replace_mesh_fn("CanopyHoodFrame", bm, "airframe", 4)

    # 5. Solid rear razorback roof with clean trapezoidal-D side windows and seamless aft spine blend
    for name in FUSELAGE[1:]:
        drop_islands_fn(name, lambda lo, hi, m, n: hi.y - lo.y < 0.06 and hi.z > 0.75 and lo.z > 0.45)
    drop_islands_fn("FuselageFront", lambda lo, hi, m, n: n in (6, 32) and lo.z > 0.44 and hi.z < 0.57)
    with world_bmesh(obj("FuselageCenter")) as bm_fc:
        plates = [f for isl in islands(bm_fc) if len(isl) == 19 for f in isl if f.calc_center_median().y < CANOPY_HOOD_REAR_Y - 0.02]
        bmesh.ops.delete(bm_fc, geom=plates, context="FACES")

    hull = _bvh_of(*FUSELAGE)
    end_y = CANOPY_REAR_END_Y - 0.180  # smooth blend aft to -1.460 m with zero hull step

    def skirt(y: float, s: int, sill: Vector) -> list[Vector]:
        hits = [hull.ray_cast(Vector((s, y, z)), Vector((-s, 0.0, 0.0)), 1.0)[0] for z in SKIRT_Z]
        x0 = abs(hits[0].x) if hits[0] else abs(sill.x)
        x1 = abs(sill.x)
        off = 0.0012 if y < end_y + 0.04 else 0.0022
        out = []
        for z, hit in zip(SKIRT_Z, hits):
            x = x1 + (x0 - x1) * math.sin(math.pi * 0.5 * (sill.z - z) / max(sill.z - SKIRT_Z[0], 1e-4))
            h = abs(hit.x) if hit and abs(hit.x) > x1 + 0.005 else 0.0
            if y < -1.24 and hit is not None:
                w_b = _smoothstep(-1.24, end_y, y)
                xv = max(x, h) * (1.0 - w_b) + max(abs(hit.x), x * (1.0 - 0.3 * w_b)) * w_b
                out.append(Vector((s * (xv + off), y, z)))
            else:
                out.append(Vector((s * (max(x, h) + off), y, z)))
        return out

    def ring(y: float, n: int) -> list[Vector]:
        sec = [Vector((p.x, y, p.z)) for p in canopy_arch_points(max(y, CANOPY_REAR_END_Y), n)]
        w = _smoothstep(-1.20, end_y, y)
        if w > 0.0:
            c = Vector((0.0, y, 0.40))
            out = []
            for p in sec:
                d = (p - c).normalized()
                hit = hull.ray_cast(c + d * 0.9, -d, 0.85)[0]
                if hit is None:
                    c2 = Vector((0.0, -1.33, 0.40))
                    d2 = (Vector((p.x, -1.33, p.z)) - c2).normalized()
                    hit = hull.ray_cast(c2 + d2 * 0.9, -d2, 0.85)[0]
                if hit is not None:
                    q = Vector((hit.x, y, hit.z)) + d * (0.0022 * (1.0 - 0.5 * w))
                    r = p.lerp(q, w)
                    # Never dip below hull surface (prevents dark jagged poke-through behind rear window)
                    if (r - c).length < (q - c).length:
                        r = q
                    out.append(r)
                else:
                    out.append(p)
            sec = out
        return [*skirt(y, -1, sec[0]), *sec, *reversed(skirt(y, 1, sec[-1]))]

    ys = [-0.774, -0.785, -0.82, -0.88, -0.95, -1.03, -1.11, -1.18, -1.235, -1.28, -1.33, -1.39, end_y]
    rings = [ring(y, 27) for y in ys]
    roof = _grid(rings, AXIS)
    cuts = 0
    for s in (-1, 1):
        cuts += cut_polygon_fn(roof, REAR_WINDOW, (1, 2), lambda f, s=s: f.calc_center_median().x * s > 0.10)

    inner = _grid([canopy_arch_points(y, 19) for y in (-0.78, -0.90, -1.02, -1.14, -1.23)], AXIS)
    for s in (-1, 1):
        cut_polygon_fn(inner, REAR_WINDOW, (1, 2), lambda f, s=s: f.calc_center_median().x * s > 0.10)
    bmesh.ops.reverse_faces(inner, faces=inner.faces)
    for v in inner.verts:
        d = Vector((v.co.x, 0.0, v.co.z - 0.45)).normalized()
        v.co -= d * 0.014  # safely inset inside RearCanopyFrame so zero dark bleed

    cx, cz = (sum(p[i] for p in REAR_WINDOW) / len(REAR_WINDOW) for i in (0, 1))
    panes = bmesh.new()
    for s in (-1.0, 1.0):
        def on(y: float, z: float, off: float) -> Vector:
            p = rear_surface(y, z, s)
            q = rear_surface(y, z + 0.004, s)
            n = Vector((0.0, 1.0, 0.0)).cross(q - p).normalized()
            return p + (n if n.x * s > 0.0 else -n) * off

        def scaled(k: float) -> list[tuple[float, float]]:
            out = []
            for y, z in REAR_WINDOW:
                d = Vector((y - cx, z - cz))
                out.append((y + d.x / d.length * k, z + d.y / d.length * k))
            return out

        loops = [[on(y, z, o) for y, z in scaled(k)] for k, o in ((0.016, 0.0005), (0.014, 0.0038), (-0.002, 0.0038), (-0.004, -0.005))]
        faces = []
        vs = [[roof.verts.new(p) for p in rg] for rg in loops]
        m = len(REAR_WINDOW)
        for a, b in zip(vs, vs[1:]):
            for i in range(m):
                faces.append(roof.faces.new((a[i], a[(i + 1) % m], b[(i + 1) % m], b[i])))
        mid = on(cx, cz, 0.0)
        roof.normal_update()
        for i, f in enumerate(faces):
            want = Vector((s, 0.0, 0.4)) if i // m < 2 else (mid - f.calc_center_median())
            if f.normal.dot(want) < 0.0:
                f.normal_flip()

        half = [scaled(-0.002)[i] for i in range(m)]
        c_v = panes.verts.new(on(cx, cz, -0.002))
        mids = [panes.verts.new(on(cx + (y - cx) * 0.55, cz + (z - cz) * 0.55, -0.002)) for y, z in half]
        rim = [panes.verts.new(on(y, z, -0.002)) for y, z in half]
        fs = []
        for i in range(m):
            j = (i + 1) % m
            fs += [panes.faces.new((mids[i], mids[j], rim[j], rim[i])), panes.faces.new((c_v, mids[j], mids[i]))]
        _orient(panes, fs, lambda _c, s=s: Vector((s, 0.0, 0.4)))

    _arch_strip(roof, CANOPY_HOOD_REAR_Y + 0.004, CANOPY_HOOD_REAR_Y - 0.022, 0.004, 0.008)
    # R1-06: Relax pinched crease craters directly aft of both rear D-windows (y < -1.21)
    aft_smooth = [v for v in roof.verts if not v.is_boundary and v.co.y < -1.215 and v.co.z > 0.44]
    if aft_smooth:
        bmesh.ops.smooth_vert(roof, verts=aft_smooth, factor=0.42, use_axis_x=True, use_axis_y=False, use_axis_z=True)
        bmesh.ops.smooth_vert(roof, verts=aft_smooth, factor=0.35, use_axis_x=True, use_axis_y=False, use_axis_z=True)
        roof.normal_update()
    replace_mesh_fn("RearCanopyFrame", roof, "airframe", 4, 48.0)
    replace_mesh_fn("RearCanopyGlass", panes, "glass", None, 180.0)
    new_object("RearRoofInside", inner, "interior", obj("Canopy"), smooth_deg=45.0)
    with world_bmesh(obj("CanopyFrameLegacy")) as bm_leg:
        for v in bm_leg.verts:
            if v.co.y < -0.76 and v.co.z > 0.42:
                v.co.x *= 0.84
                v.co.z = 0.42 + (v.co.z - 0.42) * 0.48
    # R1-02: Remove/recess inward-folded exterior cockpit rim faces strictly inside cockpit opening (y < 0.038)
    #        so zero bright-green exterior paint pokes inside forward walls while keeping exterior nose cowl sealed!
    for fname in ("FuselageFront", "FuselageCenter"):
        with world_bmesh(obj(fname)) as bm_f:
            bad_faces = [
                f for f in bm_f.faces
                if -0.24 < f.calc_center_median().y < 0.038
                and 0.43 < f.calc_center_median().z < 0.54
                and abs(f.calc_center_median().x) < 0.312
            ]
            if bad_faces:
                bmesh.ops.delete(bm_f, geom=bad_faces, context="FACES")
            for v in bm_f.verts:
                # Push any surviving cockpit-opening inner lip strictly behind PANEL_Y out to the canopy sill
                if -0.22 < v.co.y < 0.035 and 0.44 < v.co.z < 0.53 and 0.16 < abs(v.co.x) < 0.328:
                    v.co.x = math.copysign(0.332, v.co.x)
                # Gently recess top cowl deck inside windscreen cavity so green nose never clips glare deck (17-lean-fwd-up)
                elif 0.02 < v.co.y < CANOPY_WS_FOOT_Y - 0.018 and abs(v.co.x) < 0.26 and v.co.z > 0.50:
                    t_c = _smoothstep(CANOPY_WS_FOOT_Y - 0.018, 0.08, v.co.y)
                    v.co.z -= 0.022 * t_c
            bm_f.normal_update()
    print(f"[yak1-ext] EXT-02/R1-02/R1-06 canopy rebuilt (wrap-around hood, clean collar, cockpit lip cleared, {cuts} cuts)")


def smooth_nose_and_fair_gun_troughs() -> None:
    """EXT-01 + EXT-11: Run BEFORE chin_mouth so chin bulge lands cleanly on smoothed nose;
    relax forward nose flutes and shallow/fair the gaping rectangular ShKAS gun troughs
    into sleek shallow aerodynamic blast grooves.
    """
    with world_bmesh(obj("FuselageFront")) as bm:
        # 1. Shallow & fair the gaping box-shaped ShKAS troughs (0.18 < |x| < 0.32, y = 1.76..2.46)
        #    Fit smooth upper cowl height z_cowl(x, y) from clean skin immediately inboard/outboard
        clean_pts = [
            v.co.copy() for v in bm.verts
            if v.co.y > 1.65 and v.co.y < 2.58 and v.co.z > 0.20
            and (0.04 < abs(v.co.x) < 0.17 or 0.325 < abs(v.co.x) < 0.40)
        ]

        def cowl_envelope_z(ax: float, y: float) -> float | None:
            near_in = [p for p in clean_pts if abs(p.y - y) < 0.08 and abs(p.x) < 0.17]
            near_out = [p for p in clean_pts if abs(p.y - y) < 0.08 and abs(p.x) > 0.325]
            if not near_in or not near_out:
                return None
            p_in = max(near_in, key=lambda p: p.z)
            p_out = max(near_out, key=lambda p: p.z)
            t = max(0.0, min(1.0, (ax - abs(p_in.x)) / max(abs(p_out.x) - abs(p_in.x), 1e-4)))
            # Gentle rounded cowling shoulder crown between inboard and outboard anchors
            return p_in.z * (1.0 - t) + p_out.z * t + 0.014 * math.sin(math.pi * t)

        trough_vs = []
        for v in bm.verts:
            ax, y, z = abs(v.co.x), v.co.y, v.co.z
            if 0.165 < ax < 0.325 and 1.68 < y < 2.48 and z > 0.26:
                z_env = cowl_envelope_z(ax, y)
                if z_env is None:
                    continue
                # Sleek shallow blast groove along x = +-0.2475, tapering cleanly to 0 at y = 2.02 & y = 2.38
                dx = (ax - 0.2475) / 0.028
                groove_x = max(0.0, 1.0 - dx * dx)
                groove_y = _smoothstep(1.98, 2.08, y) * (1.0 - _smoothstep(2.22, 2.40, y))
                target_z = z_env - 0.015 * groove_x * groove_y
                if z < target_z:
                    w_box = _smoothstep(1.68, 1.78, y) * (1.0 - _smoothstep(2.38, 2.48, y))
                    v.co.z = z + (target_z - z) * min(1.0, 0.96 * w_box + 0.04)
                    trough_vs.append(v)

        # Relax trough transition & forward nose/chin vertical flutes while preserving exact side-profile Z (R1-05/R2-04)
        nose_vs = [
            v for v in bm.verts
            if not v.is_boundary
            and ((2.12 < v.co.y < 2.642) or (v.co.y > 1.95 and v.co.z < -0.14 and abs(v.co.x) < 0.32))
        ]
        chin_x_vs = [
            v for v in bm.verts
            if not v.is_boundary and v.co.y > 2.20 and v.co.z < -0.06 and abs(v.co.x) < 0.34
        ]
        if trough_vs:
            for fac in (0.48, 0.40, 0.32):
                bmesh.ops.smooth_vert(bm, verts=trough_vs, factor=fac, use_axis_x=True, use_axis_y=False, use_axis_z=True)
        if nose_vs:
            for fac in (0.48, 0.44, 0.38, 0.34, 0.30):
                bmesh.ops.smooth_vert(bm, verts=nose_vs, factor=fac, use_axis_x=True, use_axis_y=False, use_axis_z=True)
        if chin_x_vs:
            for fac in (0.45, 0.40, 0.35):
                bmesh.ops.smooth_vert(bm, verts=chin_x_vs, factor=fac, use_axis_x=True, use_axis_y=False, use_axis_z=False)
        if nose_vs or chin_x_vs:
            for v in bm.verts:
                if v.co.y > 2.635:
                    v.co.y = max(v.co.y, 2.651)
        bm.normal_update()
    print(f"[yak1-ext] EXT-01/11 smoothed nose flutes and faired {len(trough_vs)} ShKAS trough verts into sleek grooves")


def add_chin_slot_and_smooth_fillets(merge_into_fn) -> None:
    """EXT-01/07: Seal spinner gap, add recessed upper chin bypass slot above oil-cooler dome,
    and relax pinched specular crease on upper wing-root fillets.
    """
    collar = bmesh.new()
    segs = 32
    r0, r1 = 0.268, 0.04
    ring_out = [collar.verts.new((r0 * math.cos(math.tau * i / segs), 2.651, 0.100 + r0 * math.sin(math.tau * i / segs))) for i in range(segs)]
    ring_in = [collar.verts.new((r1 * math.cos(math.tau * i / segs), 2.651, 0.100 + r1 * math.sin(math.tau * i / segs))) for i in range(segs)]
    fs = [collar.faces.new((ring_out[i], ring_out[(i + 1) % segs], ring_in[(i + 1) % segs], ring_in[i])) for i in range(segs)]
    _orient(collar, fs, lambda _c: Vector((0.0, 1.0, 0.0)))
    merge_into_fn("ExteriorHardware", [new_object("SpinnerSealCollar", collar, "dark", smooth_deg=45.0)])

    # Clean sculpted horizontal upper chin bypass slot directly beneath spinner lip
    skin = _bvh_of("FuselageFront")
    slot_dark, slot_lip = bmesh.new(), bmesh.new()
    z_slot = -0.252
    pts = []
    for k in range(11):
        u = -1.0 + 2.0 * k / 10.0
        x = u * 0.082
        hit = skin.ray_cast(Vector((x, 3.5, z_slot)), Vector((0.0, -1.0, 0.0)), 2.0)[0]
        y_s = hit.y + 0.0025 if hit is not None else 2.48
        pts.append(Vector((x, y_s, z_slot)))
    prof_h = [0.0115 * (1.0 - 0.52 * (p.x / 0.082) ** 2) for p in pts]
    top_f = [p + Vector((0.0, -0.002, +h)) for p, h in zip(pts, prof_h)]
    bot_f = [p + Vector((0.0, +0.001, -h)) for p, h in zip(pts, prof_h)]
    back_t = [p + Vector((0.0, -0.026, +h * 0.55)) for p, h in zip(pts, prof_h)]
    back_b = [p + Vector((0.0, -0.026, -h * 0.55)) for p, h in zip(pts, prof_h)]
    fs_d = add_loft(slot_dark, [top_f, back_t, back_b, bot_f], closed=False)
    _orient(slot_dark, fs_d, lambda _c: Vector((0.0, 1.0, -0.2)))
    # Subtle flush cowl lip framing the upper chin bypass slot (R2-04: smooth, zero ridge crease)
    lip_top = [p + Vector((0.0, -0.005, +h + 0.004)) for p, h in zip(pts, prof_h)]
    lip_bot = [p + Vector((0.0, -0.003, -h - 0.004)) for p, h in zip(pts, prof_h)]
    fs_l1 = add_loft(slot_lip, [lip_top, top_f], closed=False)
    fs_l2 = add_loft(slot_lip, [bot_f, lip_bot], closed=False)
    _orient(slot_lip, fs_l1 + fs_l2, lambda _c: Vector((0.0, 1.0, -0.25)))
    merge_into_fn("ExteriorHardware", [new_object("ChinBypassSlot", slot_dark, "exhaust_bore", smooth_deg=35.0)])
    merge_into_fn("FuselageFront", [new_object("ChinBypassLip", slot_lip, "airframe", tag=0, smooth_deg=60.0)])

    with world_bmesh(obj("ExteriorStatic")) as bm_w:
        # R1-05 & R2-04: Relax wing-root fillet crease AND scalloped dip on lower wing LE outboard of intake
        fillet_vs = [
            v for v in bm_w.verts
            if not v.is_boundary
            and 0.34 < abs(v.co.x) < 1.06
            and 0.35 < v.co.y < 1.32
            and -0.56 < v.co.z < -0.10
        ]
        if fillet_vs:
            for fac in (0.46, 0.42, 0.38, 0.34, 0.30, 0.26):
                bmesh.ops.smooth_vert(bm_w, verts=fillet_vs, factor=fac, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        # Level & relax scalloped upward bite on lower wing LE (0.68 < |x| < 1.36, y > 0.85)
        le_dip_vs = [
            v for v in bm_w.verts
            if not v.is_boundary
            and 0.68 < abs(v.co.x) < 1.38
            and 0.84 < v.co.y < 1.24
            and -0.62 < v.co.z < -0.34
        ]
        if le_dip_vs:
            for fac in (0.50, 0.46, 0.42, 0.38, 0.34, 0.30):
                bmesh.ops.smooth_vert(bm_w, verts=le_dip_vs, factor=fac, use_axis_x=False, use_axis_y=True, use_axis_z=True)
        bm_w.normal_update()
    print("[yak1-ext] EXT-01/07/R1-05/R2-04 smoothed chin, wing-root fillets, and outboard intake LE")


def round_wing_and_tail_tips() -> None:
    """EXT-12 / R1-01: Smooth convex semi-elliptical Yak-1 wingtips (exact 10.00 m span, no blunt flat end)
    and smooth horizontal stabilizer tips (zero frayed sawtooth boundary crinkles).
    """
    with world_bmesh(obj("ExteriorStatic")) as bm:
        wt_count = st_count = 0
        wt_smooth, st_smooth = [], []
        for v in bm.verts:
            ax, y = abs(v.co.x), v.co.y
            s = 1.0 if v.co.x >= 0.0 else -1.0
            # Wingtip proportional C2 semi-elliptical rounding (zero inflection at 4.56, zero blunt vertical end!)
            if ax > 4.56 and y > -1.0:
                eta = min(1.0, abs(y - 0.055) / 0.375)
                arc = math.sqrt(max(0.0, 1.0 - eta * eta))
                t = _smoothstep(4.56, 4.94, ax)
                x_ell = 4.56 + 0.439 * arc
                target_x = ax * (1.0 - t) + min(ax, x_ell) * t
                if ax > 4.86:
                    t2 = _smoothstep(4.86, 4.999, ax)
                    target_x = target_x * (1.0 - 0.45 * t2) + x_ell * (0.45 * t2)
                v.co.x = s * min(4.999, target_x)
                if not v.is_boundary and ax > 4.74:
                    wt_smooth.append(v)
                wt_count += 1
            # Stabilizer tip: smooth convex rounding across full curved tip (R1-01/R2-02: zero sawtooth or step!)
            elif ax > 1.44 and -4.62 < y < -3.95:
                t = _smoothstep(1.44, 1.662, ax)
                eta = min(1.0, abs(y - (-4.380)) / 0.285)
                drop = 1.0 - math.sqrt(max(0.0, 1.0 - eta * eta))
                v.co.x = s * (ax - 0.022 * t * drop)
                if not v.is_boundary and ax > 1.46:
                    st_smooth.append(v)
                st_count += 1
        if wt_smooth:
            bmesh.ops.smooth_vert(bm, verts=wt_smooth, factor=0.35, use_axis_x=True, use_axis_y=True, use_axis_z=False)
            bmesh.ops.smooth_vert(bm, verts=wt_smooth, factor=0.25, use_axis_x=True, use_axis_y=True, use_axis_z=False)
        if st_smooth:
            for fac in (0.44, 0.38, 0.34, 0.28):
                bmesh.ops.smooth_vert(bm, verts=st_smooth, factor=fac, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bm.normal_update()
    print(f"[yak1-ext] EXT-12/R1-01 smooth semi-elliptical wingtips ({wt_count} verts) & stabilizer tips ({st_count} verts)")


def fix_shvak_prop_and_radiators(drop_islands_fn, merge_into_fn) -> None:
    """EXT-03, EXT-07, EXT-10: All-black VISh-61P blades, flush hollow ShVAK hub aperture,
    dark recessed radiator vanes, and heat-oxidized burnt-steel exhaust material.
    """
    prop = obj("PropellerBlades")
    black_idx = next(i for i, m in enumerate(prop.data.materials) if m.name == "prop_blade")
    with world_bmesh(prop) as bm_p:
        for f in bm_p.faces:
            f.material_index = black_idx
    _set_bsdf("prop_blade", (0.030, 0.032, 0.034), rough=0.50, metallic=0.14)

    dropped = drop_islands_fn("ExteriorHardware", lambda lo, hi, m, n: hi.y > 3.05 and abs(lo.x) < 0.05 and abs(hi.x) < 0.05)
    steel, bore = bmesh.new(), bmesh.new()
    add_tube(steel, [(0.0, 3.040, 0.100), (0.0, 3.126, 0.100)], [0.020, 0.0165], 16)
    add_tube(bore, [(0.0, 3.070, 0.100), (0.0, 3.128, 0.100)], 0.0115, 14)
    merge_into_fn("ExteriorHardware", [
        new_object("ShvakHubCollar", steel, "gun_metal", smooth_deg=40.0),
        new_object("ShvakHubBore", bore, "exhaust_bore", smooth_deg=35.0),
    ])

    hw = obj("ExteriorHardware")
    dark_idx = next((i for i, m in enumerate(hw.data.materials) if m.name == "dark"), None)
    rib_idx = next((i for i, m in enumerate(hw.data.materials) if m.name == "wheel_well_rib"), None)
    if dark_idx is not None and rib_idx is not None:
        with world_bmesh(hw) as bm_hw:
            for f in bm_hw.faces:
                if f.material_index != rib_idx:
                    continue
                c = f.calc_center_median()
                if (c.y > 1.80 and c.z < -0.32 and abs(c.x) < 0.30) or (-1.30 < c.y < -0.75 and c.z < -0.58 and abs(c.x) < 0.35):
                    f.material_index = dark_idx
                    if -1.30 < c.y < -0.75:
                        for v in f.verts:
                            v.co.y -= 0.038
                            v.co.z = min(v.co.z, -0.66)

    _set_bsdf("hot_steel", (0.070, 0.052, 0.042), rough=0.64, metallic=0.66)
    _set_bsdf("gun_metal", (0.062, 0.065, 0.070), rough=0.48, metallic=0.76)
    _set_bsdf("tail_lens", (0.60, 0.58, 0.54), rough=0.22, metallic=0.05)
    print(f"[yak1-ext] EXT-03/07/10 all-black prop blades, flush ShVAK hub ({dropped} old faces), dark radiator vanes")


def tighten_control_surface_end_gaps() -> None:
    """EXT-08, EXT-12, R2-01: Close white daylight slits at flap, aileron, and elevator ends,
    bring upper Schrenk split-flap skin flush to ExteriorStatic wing upper cutout across the full
    span (zero dark V-slot), and align outer flap TE cleanly to inner aileron TE (zero TE step).
    """
    # Sample ExteriorStatic wing cutout upper lip & BVH upper skin + inner aileron TE for exact continuity
    wing_bvh = _bvh_of("ExteriorStatic")
    with world_bmesh(obj("ExteriorStatic")) as bm_w:
        wing_pts = [v.co.copy() for v in bm_w.verts if 0.50 < abs(v.co.x) < 2.60 and -1.35 < v.co.y < -0.45]

    ail_inner_te: dict[int, tuple[float, float]] = {}
    for s, aname in ((+1, "AileronR"), (-1, "AileronL")):
        with world_bmesh(obj(aname)) as bm_a:
            avs = [v.co.copy() for v in bm_a.verts]
            amin = min(v.x * s for v in avs)
            in_end = [v for v in avs if v.x * s < amin + 0.045]
            te_v = min(in_end, key=lambda v: v.y)
            ail_inner_te[s] = (te_v.y, te_v.z)

    def wing_cut_at(s: int, ax: float) -> tuple[float, float] | None:
        # Exact swept flap-bay upper lip line + direct BVH raycast onto ExteriorStatic upper wing skin (R2-01)
        ax_c = min(max(ax, 0.70), 2.40)
        band = [p for p in wing_pts if abs(p.x * s - ax_c) < 0.14]
        if not band:
            return None
        y_min = min(p.y for p in band)
        if ax > 2.40:
            y_min += 0.181 * (ax - 2.40)
        hit = wing_bvh.ray_cast(Vector((s * ax, y_min + 0.025, 1.0)), Vector((0.0, 0.0, -1.0)), 2.5)[0]
        if hit is not None:
            return (y_min, hit.z)
        lip = [p for p in band if p.y < y_min + 0.05]
        z_top = max(p.z for p in lip) + (0.095 * max(0.0, ax - 2.40))
        return (y_min, z_top)

    specs = (
        ("FlapR", +1, 0.015, 0.017),
        ("FlapL", -1, 0.015, 0.017),
        ("AileronR", +1, 0.013, 0.013),
        ("AileronL", -1, 0.013, 0.013),
        ("ElevatorR", +1, 0.011, 0.008),
        ("ElevatorL", -1, 0.011, 0.008),
    )
    for name, s, d_in, d_out in specs:
        o = obj(name)
        is_flap = name.startswith("Flap")
        with world_bmesh(o) as bm:
            raw_co = [v.co.copy() for v in bm.verts]
            xs = [c.x * s for c in raw_co]
            x_min, x_max = min(xs), max(xs)
            # Measure flap outer TE before edits for exact flush alignment with aileron inner TE (R2-01)
            if is_flap:
                out_end = [c for c in raw_co if c.x * s > x_max - 0.05]
                flap_out_te = min(out_end, key=lambda c: c.y)
                ail_te_y, ail_te_z = ail_inner_te[s]
                dy_te_fix = ail_te_y - flap_out_te.y
                dz_te_fix = ail_te_z - flap_out_te.z
            for v, orig in zip(bm.verts, raw_co):
                ax = orig.x * s
                if ax < x_min + 0.018:
                    t = 1.0 - (ax - x_min) / 0.018
                    v.co.x -= s * d_in * t
                elif ax > x_max - 0.018:
                    t = 1.0 - (x_max - ax) / 0.018
                    v.co.x += s * d_out * t
                if is_flap:
                    # Local spanwise chord & vertical midpoint (handles swept dihedral wing accurately!)
                    loc = [c for c in raw_co if abs(c.x * s - ax) < 0.085]
                    y_te_l = min(c.y for c in loc)
                    y_le_l = max(c.y for c in loc)
                    z_te_l = max(c.z for c in loc if c.y < y_te_l + 0.03)
                    z_mid_l = 0.5 * (min(c.z for c in loc) + max(c.z for c in loc))
                    u = min(max((orig.y - y_te_l) / max(y_le_l - y_te_l, 0.06), 0.0), 1.0)
                    # Bring upper flap skin cleanly flush to ExteriorStatic wing upper lip across FULL span!
                    cut = wing_cut_at(s, ax)
                    if cut is not None and orig.z >= z_mid_l - 0.008:
                        y_cut, z_cut = cut
                        u_cut = min(max((y_cut - y_te_l) / max(y_le_l - y_te_l, 0.06), 0.25), 0.96)
                        if u <= u_cut:
                            f_u = u / u_cut
                            z_want = z_te_l + (z_cut + 0.0020 - z_te_l) * (f_u ** 0.88)
                        else:
                            # Stay cleanly flush under wing skin ahead of y_cut (zero dark outer-corner speck!)
                            f_ov = (u - u_cut) / max(1.0 - u_cut, 0.04)
                            z_want = (z_cut + 0.0020) - 0.0015 * (f_ov ** 2.0)
                        if v.co.z < z_want:
                            v.co.z = z_want
                    # Smoothly align outer flap TE corner to inner aileron TE (zero step at x~2.55, hinge untouched!)
                    if ax > x_max - 0.34:
                        t_j = _smoothstep(x_max - 0.34, x_max, ax)
                        v.co.y += dy_te_fix * t_j * ((1.0 - u) ** 1.3)
                        v.co.z += dz_te_fix * t_j * ((1.0 - u) ** 1.3)
                    if ax < x_min + 0.022:
                        v.co.x -= s * 0.004 * (1.0 - (ax - x_min) / 0.022)
                    elif ax > x_max - 0.022:
                        v.co.x += s * 0.004 * (1.0 - (x_max - ax) / 0.022)
            bm.normal_update()
    print("[yak1-ext] EXT-08/12/R2-01 flush full-span upper Schrenk flaps, aligned flap-aileron TE & tight end gaps")


def build_compact_lamps(merge_into_fn, bvh_edge_fn) -> None:
    """EXT-09: Sleek compact wingtip navigation fairings and scaled flush rudder tail lamp."""
    glasses = []
    with world_bmesh(obj("ExteriorStatic")) as bm:
        for s in (-1, 1):
            le_y = 0.22
            planes = [(Vector((s * 4.925, 0.0, 0.0)), Vector((1.0, 0.0, 0.0))), (Vector((0.0, le_y - 0.065, 0.0)), Vector((0.0, 1.0, 0.0)))]
            for co, no in planes:
                near = [f for f in bm.faces if f.calc_center_median().x * s > 4.78]
                geom = list({v for f in near for v in f.verts}) + list({e for f in near for e in f.edges}) + near
                bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=co, plane_no=no)
            lens = [f for f in bm.faces if f.calc_center_median().x * s > 4.925 and f.calc_center_median().y > le_y - 0.065]
            if lens:
                part = bmesh.new()
                vm = {v: part.verts.new(v.co) for v in {v for f in lens for v in f.verts}}
                for f in lens:
                    part.faces.new([vm[v] for v in f.verts])
                bmesh.ops.delete(bm, geom=lens, context="FACES")
                glasses.append((s, part))
    if glasses:
        merge_into_fn("ExteriorHardware", [
            new_object(f"TipLamp{s}", p, "port_lens.001" if s < 0 else "starboard_lens.001", smooth_deg=60.0)
            for s, p in glasses
        ])
    te = min((v for v in bvh_edge_fn("Rudder", 0.34)), key=lambda c: c.y)
    bm = bmesh.new()
    add_ball(bm, (0.0, te.y + 0.004, 0.34), (0.0085, 0.013, 0.015), 12, 8)
    new_object("RudderTailLamp", bm, "tail_lens", parent=obj("Rudder"), smooth_deg=60.0)


def build_refined_mast(merge_into_fn) -> None:
    """EXT-09 & EXT-15: Subtly raked tapered airfoil dorsal aerial mast with base fairing collar,
    single primary mast-to-fin-crest aerial wire with insulators, and fuselage spine lead-in drop wire.
    """
    deck, fin = _bvh_of("FuselageRear", "FuselageCenter"), _bvh_of("Fin")
    y0 = -1.365
    z0 = deck.ray_cast(Vector((0.002, y0, 1.5)), Vector((0.0, 0.0, -1.0)))[0].z
    top = Vector((0.0, y0 + 0.018, 1.485))

    def section(z: float, chord: float, thick: float, y: float) -> list[tuple[float, float, float]]:
        return [(thick * 0.5 * math.sin(t), y + chord * 0.5 * math.cos(t), z) for t in (math.tau * i / 12 for i in range(12))]

    bm = bmesh.new()
    # Streamlined mast base fairing collar transitioning cleanly into tapered airfoil mast
    add_loft(bm, [
        section(z0 - 0.025, 0.120, 0.056, y0 - 0.005),
        section(z0 + 0.006, 0.104, 0.044, y0 - 0.002),
        section(z0 + 0.032, 0.078, 0.030, y0 + 0.001),
        section(z0 + 0.16, 0.054, 0.020, y0 + 0.005),
        section(z0 + 0.42, 0.038, 0.015, y0 + 0.012),
        section(top.z, 0.023, 0.009, top.y),
    ])
    merge_into_fn("ExteriorStatic", [new_object("AerialMast", bm, "airframe", tag=7, smooth_deg=50.0)])

    fin_top = fin.ray_cast(Vector((0.0, -4.52, 2.0)), Vector((0.0, 0.0, -1.0)))[0]
    lead_y = -1.82
    lead_z = deck.ray_cast(Vector((0.002, lead_y, 1.5)), Vector((0.0, 0.0, -1.0)))[0].z
    bm_w = bmesh.new()
    # Compact 2 cm fin-crest aerial lug
    post = fin_top + Vector((0.0, 0.0, 0.020))
    add_tube(bm_w, [fin_top - Vector((0.0, 0.0, 0.015)), post], [0.0065, 0.0040], 8)
    # Primary mast-to-fin-crest wire (single clean span with slight natural catenary & porcelain insulators)
    a = top - Vector((0.0, 0.006, 0.012))
    b = post - Vector((0.0, 0.0, 0.004))
    d = (b - a).normalized()
    wire_pts = [a.lerp(b, t) - Vector((0.0, 0.0, 0.06 * t * (1.0 - t))) for t in (0.0, 0.16, 0.35, 0.55, 0.78, 1.0)]
    add_tube(bm_w, wire_pts, 0.0020, 5)
    for dist_from_end in (0.24, (b - a).length - 0.22):
        add_ball(bm_w, b - d * dist_from_end, (0.0065, 0.0065, 0.015), 8, 6, d.to_track_quat("Z", "Y").to_matrix())
    # Authentic fuselage spine radio lead-in drop wire branching from primary wire into dorsal ferrule
    tap = a.lerp(b, 0.14) - Vector((0.0, 0.0, 0.06 * 0.14 * 0.86))
    ferrule = Vector((0.0, lead_y, lead_z + 0.014))
    add_tube(bm_w, [tap, tap.lerp(ferrule, 0.5) - Vector((0.0, 0.0, 0.015)), ferrule], 0.0018, 5)
    add_tube(bm_w, [Vector((0.0, lead_y, lead_z - 0.012)), Vector((0.0, lead_y, lead_z + 0.018))], [0.008, 0.005], 8)
    merge_into_fn("ExteriorHardware", [new_object("AerialWire", bm_w, "dark", smooth_deg=60.0)])


def restore_shading_clean(name: str, sharp: float, shading_map: dict, clear_normals_fn,
                          skip_pred: Callable[[Vector], bool] | None = None) -> None:
    """Restore donor normals except on newly smoothed/rebuilt regions where shape normals are cleaner."""
    from mathutils.interpolate import poly_3d_calc

    clear_normals_fn((name,), sharp)
    tree, polys, normals = shading_map[name]
    me = obj(name).data
    mw = obj(name).matrix_world
    result = [Vector(c.vector) for c in me.corner_normals]
    kept = 0
    for poly in me.polygons:
        pc = mw @ poly.center
        if skip_pred is not None and skip_pred(pc):
            continue
        for li, vi in zip(poly.loop_indices, poly.vertices):
            p = me.vertices[vi].co
            hit = tree.find_nearest(p.lerp(poly.center, 0.02), 1.5e-3)
            if hit[0] is None:
                continue
            w = poly_3d_calc(polys[hit[2]], hit[0])
            n = sum((q * k for q, k in zip(normals[hit[2]], w)), Vector()).normalized()
            if n.dot(poly.normal) > 0.85:
                result[li] = n
                kept += 1
    me.normals_split_custom_set(result)
    print(f"[yak1-ext] clean shading {name}: {kept} of {len(result)} corners from donor")
