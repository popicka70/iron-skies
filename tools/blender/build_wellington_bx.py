"""Build the Vickers Wellington B Mk X exterior from CC0 vickers_wellington_b.x.glb.

Adapts `art/reference-models/wellington-bx-mgg8/source/vickers_wellington_b.x.glb`
into the Iron Skies frame (+Y nose, +X starboard, +Z up, 26.26 m span), pitches
nose-down -8.0 deg from museum taildragger stance to level cruise waterline,
decimates cleanly to ~42k tris LOD0, separates twin Hercules propellers
(`PropellerL`/`PropellerR`), rebuilds exact hinged trailing-edge control surfaces
(`AileronL/R`, `FlapL/R`, `ElevatorL/R`) via `hinged_surface.rebuild_trailing_surface`
and the `+4.17 deg` raked tall `Rudder` via exact plane bisection + sealed fin cove,
separates circular concentric main/tail tyres from static forks/struts, populates
`WindscreenFrame` and `CanopyHoodFrame` while clearing low-poly source interior junk,
tags sheet-metal Bristol Hercules cowlings/nacelles separately from fabric-covered
geodetic surfaces, bakes UV buffers + AO, synthesizes RAF Bomber Command Night Scheme
PBR textures (`HE239` / `NA-Y`), and exports `wellington-bx_lod0.glb`.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import loft  # noqa: E402
from skin_closure import close_skin  # noqa: E402
from hinged_surface import (  # noqa: E402
    chord_fraction_hinge,
    fit_line,
    godot_axis,
    rebuild_trailing_surface,
)
from wave3_builder_lib import (  # noqa: E402
    add_fallback_floor,
    add_needle_stubs,
    apply_material,
    bake_buffers_and_ao,
    create_common_materials,
    duplicate_mesh,
    empty_node,
    export_aircraft_glb,
    join_objects,
    pack_shared_uv_atlas,
    repivot_and_parent,
    set_smooth_shading,
    set_tag_attribute,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC_GLB = os.path.join(ROOT, "art/reference-models/wellington-bx-mgg8/source/vickers_wellington_b.x.glb")
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/wellington-bx/model/wellington-bx_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/wellington-bx/wellington-bx.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/wellington-bx/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-wellington-bx/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_wellington_bx_skin.py")


def obj_bbox(o: bpy.types.Object) -> tuple[Vector, Vector]:
    if o is None or o.type != "MESH" or len(o.data.vertices) == 0:
        return Vector((0.0, 0.0, 0.0)), Vector((0.0, 0.0, 0.0))
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def obj_center(o: bpy.types.Object) -> Vector:
    mn, mx = obj_bbox(o)
    return (mn + mx) * 0.5


def decimate(o: bpy.types.Object, ratio: float) -> None:
    if o is None or len(o.data.polygons) < 40 or ratio >= 0.99:
        return
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    mod = o.modifiers.new("Dec", "DECIMATE")
    mod.ratio = ratio
    bpy.ops.object.modifier_apply(modifier=mod.name)
    set_smooth_shading(o)


def _smoothstep(e0: float, e1: float, x: float) -> float:
    if abs(e1 - e0) < 1e-9:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _sample_uncut_airfoil_ring(
    bm17: bmesh.types.BMesh,
    bm18: bmesh.types.BMesh,
    rx: float,
    side_in: float,
    n_chord: int = 36,
) -> list[tuple[float, float, float]]:
    """Sample a closed airfoil loop (TE -> upper -> LE -> lower -> TE) from uncut wing faces touching *rx*."""
    u_pts: list[tuple[float, float]] = []
    l_pts: list[tuple[float, float]] = []
    for f in bm17.faces:
        c = f.calc_center_median()
        if c.y > -2.0 and f.normal.z > 0.65 and (c.x - rx) * side_in > 0.0 and abs(c.x - rx) < 0.30:
            for v in f.verts:
                if abs(v.co.x - rx) < 0.008:
                    u_pts.append((float(v.co.y), float(v.co.z)))
    for f in bm18.faces:
        c = f.calc_center_median()
        if c.y > -2.0 and f.normal.z < -0.65 and (c.x - rx) * side_in > 0.0 and abs(c.x - rx) < 0.30:
            for v in f.verts:
                if abs(v.co.x - rx) < 0.008:
                    l_pts.append((float(v.co.y), float(v.co.z)))
    if len(u_pts) < 6 or len(l_pts) < 6:
        raise RuntimeError(f"Failed to sample uncut airfoil at x={rx:.3f} (u={len(u_pts)}, l={len(l_pts)})")

    def outer_hull(pts: list[tuple[float, float]], upper: bool) -> tuple[list[float], list[float]]:
        """Extract smooth outer airfoil envelope (upper or lower convex hull) rejecting internal cove steps."""
        pts.sort(key=lambda p: p[0])
        # Bin within 15 mm in Y keeping extreme Z (max for upper skin, min for lower skin)
        by, bz = [], []
        for y, z in pts:
            if by and abs(y - by[-1]) < 0.015:
                bz[-1] = max(bz[-1], z) if upper else min(bz[-1], z)
            else:
                by.append(y)
                bz.append(z)
        hull: list[tuple[float, float]] = []
        for pt in zip(by, bz):
            while len(hull) >= 2:
                x1, y1 = hull[-2]
                x2, y2 = hull[-1]
                x3, y3 = pt
                cross = (x2 - x1) * (y3 - y1) - (y2 - y1) * (x3 - x1)
                # Upper hull turns clockwise (cross <= 0); lower hull turns counter-clockwise (cross >= 0)
                if (upper and cross >= -1e-7) or ((not upper) and cross <= 1e-7):
                    hull.pop()
                else:
                    break
            hull.append(pt)
        return [p[0] for p in hull], [p[1] for p in hull]

    uy, uz = outer_hull(u_pts, upper=True)
    # Reject stray drooped-flap vertices strictly in the rear half of the chord (frac < 0.42),
    # keeping 100% of the uncut front spar and rounded leading-edge lower contour intact!
    y_te_u, y_le_u = uy[0], uy[-1]
    z_te_u, z_le_u = uz[0], uz[-1]
    chord_u = max(y_le_u - y_te_u, 0.5)
    l_pts_clean = []
    for y, z in l_pts:
        frac = max(0.0, min(1.0, (y - y_te_u) / chord_u))
        if frac < 0.42 and z < z_te_u - (0.045 + 0.12 * chord_u * frac):
            continue
        l_pts_clean.append((y, z))
    if len(l_pts_clean) < 6:
        raise RuntimeError(f"Filtered lower airfoil at x={rx:.3f} has only {len(l_pts_clean)} pts")
    ly, lz = outer_hull(l_pts_clean, upper=False)
    print(f"[wing-bay] sample x={rx:.3f}: y=[{min(uy[0],ly[0]):.3f}..{max(uy[-1],ly[-1]):.3f}] z_lo=[{min(lz):.3f}..{max(lz):.3f}] z_hi=[{min(uz):.3f}..{max(uz):.3f}] (dropped {len(l_pts)-len(l_pts_clean)} drooped pts)")
    y_te = 0.5 * (uy[0] + ly[0])
    y_le = 0.5 * (uy[-1] + ly[-1])

    def interp1(xs: list[float], ys: list[float], q: float) -> float:
        if q <= xs[0]:
            return ys[0]
        if q >= xs[-1]:
            return ys[-1]
        lo, hi = 0, len(xs) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if xs[mid] <= q:
                lo = mid
            else:
                hi = mid
        t = (q - xs[lo]) / max(xs[hi] - xs[lo], 1e-9)
        return ys[lo] + t * (ys[hi] - ys[lo])

    # Cosine spacing in chord fraction u in [0..1] (0 = TE, 1 = LE)
    us = [0.5 * (1.0 - math.cos(math.pi * i / (n_chord - 1))) for i in range(n_chord)]
    ring: list[tuple[float, float, float]] = []
    # TE -> upper -> LE
    for i, u in enumerate(us):
        y = y_te + u * (y_le - y_te)
        z = 0.5 * (uz[0] + lz[0]) if i == 0 else (0.5 * (uz[-1] + lz[-1]) if i == n_chord - 1 else interp1(uy, uz, y))
        ring.append((rx, y, z))
    # LE -> lower -> TE (skip duplicate LE and TE)
    for i in range(n_chord - 2, 0, -1):
        u = us[i]
        y = y_te + u * (y_le - y_te)
        z = interp1(ly, lz, y)
        ring.append((rx, y, z))
    return ring


def repair_stowed_wing_and_tailplane(
    o17: bpy.types.Object,
    o18: bpy.types.Object,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Replace the source model's ~45 deg drooped inboard/outboard flaps with smooth retracted
    wing airfoil bays interpolated directly between the uncut rib sections, and strip all internal
    spanwise bulkhead ribs and hinge walls so welding/smoothing produces zero shading sawtooth.
    """
    bm17 = bmesh.new()
    bm17.from_mesh(o17.data)
    bm17.transform(o17.matrix_world)
    bm17.normal_update()
    bm18 = bmesh.new()
    bm18.from_mesh(o18.data)
    bm18.transform(o18.matrix_world)
    bm18.normal_update()

    # Sample exact uncut starboard airfoil profiles right outside each drooped-flap bay
    ring_092 = _sample_uncut_airfoil_ring(bm17, bm18, 0.920, -1.0)
    ring_215 = _sample_uncut_airfoil_ring(bm17, bm18, 2.150, +1.0)
    ring_372 = _sample_uncut_airfoil_ring(bm17, bm18, 3.720, -1.0)
    ring_770 = _sample_uncut_airfoil_ring(bm17, bm18, 7.701, +1.0)
    bm17.free()
    bm18.free()

    wt_clean = join_objects([o17, o18], "WingTailClean", col)
    bm = bmesh.new()
    bm.from_mesh(wt_clean.data)
    bm.normal_update()

    all_rib_xs = (
        0.0, 0.621, 0.630, 0.920, 2.150, 3.720,
        4.141, 4.150, 7.701, 7.779, 7.783, 12.298, 12.300,
    )
    to_del = []
    for f in bm.faces:
        c = f.calc_center_median()
        ax = abs(c.x)
        # 1. Remove everything inside the two drooped-flap wing bays (both sides, upper + lower + drooped flap + coves)
        if c.y > -2.0 and ((0.916 < ax < 2.154) or (3.716 < ax < 7.705)):
            to_del.append(f)
            continue
        # 2. Remove drooped flap end-caps that stray slightly outside the bay X bounds
        if c.y > -2.0 and c.y < 1.50 and c.z < -0.58 and (0.88 < ax < 2.18 or 3.68 < ax < 7.74):
            to_del.append(f)
            continue
        # 3. Remove ALL internal span-station bulkhead ribs (keeping wingtip |x|>13.05 & tailtip |x|>4.50)
        if abs(f.normal.x) > 0.80 and min(abs(ax - rx) for rx in all_rib_xs) < 0.032:
            to_del.append(f)
            continue
        # 4. Remove internal hinge-cove spar walls (aileron/elevator source cut walls)
        if c.y > -3.5 and c.y < 2.15 and abs(f.normal.y) > 0.85:
            to_del.append(f)
            continue
        if c.y <= -3.5 and -7.90 < c.y < -7.70 and abs(f.normal.y) > 0.85:
            to_del.append(f)
            continue
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bm.to_mesh(wt_clean.data)
    bm.free()
    wt_clean.data.update()

    # Loft clean retracted wing bays (port & starboard, inboard & outboard)
    bay_objs = [wt_clean]
    for bay_name, r0, r1, n_span in (
        ("WingBayIn", ring_092, ring_215, 10),
        ("WingBayOut", ring_372, ring_770, 22),
    ):
        for side_lbl, sx in (("R", +1.0), ("L", -1.0)):
            rings = []
            for i in range(n_span):
                t = i / (n_span - 1)
                ring = [
                    (sx * (p0[0] + t * (p1[0] - p0[0])),
                     p0[1] + t * (p1[1] - p0[1]),
                     p0[2] + t * (p1[2] - p0[2]))
                    for p0, p1 in zip(r0, r1)
                ]
                rings.append(ring if sx > 0 else list(reversed(ring)))
            bay_obj = loft(
                f"{bay_name}{side_lbl}", rings, col, mat,
                cap_start=False, cap_end=False, smooth=True, split_angle_deg=180.0,
            )
            bay_objs.append(bay_obj)

    wt_all = join_objects(bay_objs, "WingTailAll", col)
    weld_and_orient(wt_all, dist=0.005, remove_internal_x_ribs=False)
    # Compute exact local (z_min, z_max) camber midpoint per (x, y) cell so EVERY wing and tailplane
    # upper/lower face is oriented strictly outward (zero inside-out tailplane shells or streaks!).
    bm_o = bmesh.new()
    bm_o.from_mesh(wt_all.data)
    bm_o.normal_update()
    cell_z: dict[tuple[int, int], list[float]] = {}
    for v in bm_o.verts:
        key = (int(round(v.co.x / 0.25)), int(round(v.co.y / 0.20)))
        if key not in cell_z:
            cell_z[key] = [v.co.z, v.co.z]
        else:
            if v.co.z < cell_z[key][0]:
                cell_z[key][0] = v.co.z
            if v.co.z > cell_z[key][1]:
                cell_z[key][1] = v.co.z
    for f in bm_o.faces:
        c = f.calc_center_median()
        if abs(f.normal.z) < 0.30:
            continue
        kx, ky = int(round(c.x / 0.25)), int(round(c.y / 0.20))
        z_lo_c, z_hi_c = 1e9, -1e9
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                mm = cell_z.get((kx + dx, ky + dy))
                if mm is not None:
                    z_lo_c = min(z_lo_c, mm[0])
                    z_hi_c = max(z_hi_c, mm[1])
        if z_hi_c > z_lo_c + 0.01:
            z_mid_c = 0.5 * (z_lo_c + z_hi_c)
            if (c.z > z_mid_c + 0.003 and f.normal.z < 0.0) or (c.z < z_mid_c - 0.003 and f.normal.z > 0.0):
                f.normal_flip()
    bm_o.normal_update()
    bm_o.to_mesh(wt_all.data)
    bm_o.free()
    wt_all.data.update()
    set_smooth_shading(wt_all)
    return wt_all


def _shorten_nacelle_point(p: Vector, y_old_end: float = -1.005, y_anchor: float = 1.00, y_new_end: float = -0.26) -> Vector:
    """Map a world point aft of *y_anchor* smoothly onto the shortened nacelle tailcone."""
    if p.y >= y_anchor:
        return p
    l_old = y_anchor - y_old_end
    l_new = y_anchor - y_new_end
    s0 = l_old / l_new
    s1 = 0.65
    t = max(0.0, min(1.0, (y_anchor - p.y) / l_old))
    ft = s0 * t + (3.0 - 2.0 * s0 - s1) * t * t + (s0 + s1 - 2.0) * t * t * t
    return Vector((p.x, y_anchor - l_new * ft, p.z + 0.08 * t * t))


def shorten_nacelle_tails(nac_obj: bpy.types.Object, y_anchor: float = 1.00, y_new_end: float = -0.26) -> None:
    """Smoothly shorten the overly long Bristol Hercules nacelle tailcones aft of the wheel well
    (`y < 1.00`, old end `-1.005` -> new end `-0.26` flush with wing trailing edge at x=2.93).

    Leaves `y >= 1.00` (entire engine cowling, wheel well `y >= 1.08`, gear doors, stowed wheel)
    100% untouched with C1 continuity at `y = 1.00`.
    """
    pts = [nac_obj.matrix_world @ v.co for v in nac_obj.data.vertices]
    y_old_end = min(p.y for p in pts)
    if y_old_end >= y_new_end - 0.02:
        return
    mw = nac_obj.matrix_world
    mwi = mw.inverted()
    moved = 0
    for v in nac_obj.data.vertices:
        p = mw @ v.co
        if p.y < y_anchor:
            v.co = mwi @ _shorten_nacelle_point(p, y_old_end=y_old_end, y_anchor=y_anchor, y_new_end=y_new_end)
            moved += 1
    nac_obj.data.update()
    print(f"[wellington-bx] shortened nacelle tails: y {y_old_end:.3f} -> {y_new_end:.3f} ({moved} verts)")


def _build_fuselage_envelope_profile(fuse_obj: bpy.types.Object) -> tuple[list[float], list[float], list[float]]:
    """Measure smoothed fuselage (z_min, z_max) along Y stations, excluding vertical fin."""
    mw = fuse_obj.matrix_world
    pts = [mw @ v.co for v in fuse_obj.data.vertices]
    ys = [-8.6 + 0.25 * i for i in range(71)]
    z_lo, z_hi = [], []
    for y in ys:
        band = [p.z for p in pts if abs(p.y - y) < 0.25 and not (p.y < -5.15 and p.z > 0.88)]
        if band:
            z_lo.append(min(band))
            z_hi.append(max(band))
        else:
            z_lo.append(z_lo[-1] if z_lo else -0.7)
            z_hi.append(z_hi[-1] if z_hi else 0.7)
    # 3-point smoothing pass
    for _ in range(2):
        z_lo = [z_lo[0]] + [0.25 * z_lo[i - 1] + 0.5 * z_lo[i] + 0.25 * z_lo[i + 1] for i in range(1, len(ys) - 1)] + [z_lo[-1]]
        z_hi = [z_hi[0]] + [0.25 * z_hi[i - 1] + 0.5 * z_hi[i] + 0.25 * z_hi[i + 1] for i in range(1, len(ys) - 1)] + [z_hi[-1]]
    return ys, z_lo, z_hi


def _fuselage_oval_x_scale(p: Vector, prof: tuple[list[float], list[float], list[float]]) -> float:
    """Compute smooth X scale factor converting Wellington slab sides into authentic Barnes Wallis
    deep-oval geodetic cross-section (matching front 3-view drawing & period photos).
    """
    if p.y < -5.15 and p.z > 0.84:
        return 1.0  # never deform vertical fin
    ys, z_lo, z_hi = prof
    # Interpolate local z_min, z_max at p.y
    if p.y <= ys[0]:
        zlo, zhi = z_lo[0], z_hi[0]
    elif p.y >= ys[-1]:
        zlo, zhi = z_lo[-1], z_hi[-1]
    else:
        idx = int((p.y - ys[0]) / 0.25)
        idx = max(0, min(len(ys) - 2, idx))
        t = (p.y - ys[idx]) / (ys[idx + 1] - ys[idx])
        zlo = z_lo[idx] + t * (z_lo[idx + 1] - z_lo[idx])
        zhi = z_hi[idx] + t * (z_hi[idx + 1] - z_hi[idx])
    half_h = max(0.25, 0.5 * (zhi - zlo))
    z_mid = 0.5 * (zlo + zhi)
    u = max(-1.0, min(1.0, (p.z - z_mid) / half_h))

    if u >= 0.0:
        s_oval = 0.990 - 0.28 * (u ** 2.8)
    else:
        aft_w = _smoothstep(-2.0, -4.5, p.y)
        s_oval = 0.990 - (0.15 + 0.11 * aft_w) * ((-u) ** 2.7)

    # Fade smoothly to 1.0 at nose turret collar (y > 7.2), tail turret collar (y < -7.8),
    # cockpit glazing/walls (y in [5.0, 6.9], z > -0.35), and tailwheel bay centerline (|x| < 0.24)
    w_ends = _smoothstep(-8.40, -7.70, p.y) * (1.0 - _smoothstep(7.15, 7.95, p.y))
    w_cockpit = 1.0 - (_smoothstep(4.85, 5.25, p.y) * (1.0 - _smoothstep(6.65, 7.05, p.y)) * _smoothstep(-0.45, -0.05, p.z))
    w_tw = 1.0 - (_smoothstep(-7.35, -7.10, p.y) * (1.0 - _smoothstep(-6.05, -5.80, p.y)) * (1.0 - _smoothstep(0.18, 0.36, abs(p.x))) * (1.0 - _smoothstep(-1.15, -0.75, p.z)))
    w = w_ends * w_cockpit * w_tw
    return 1.0 + w * (s_oval - 1.0)


def round_fuselage_geodetic_oval(
    fuse_obj: bpy.types.Object,
    prof: tuple[list[float], list[float], list[float]],
) -> None:
    """Subdivide tall flat slab-side edges on the fuselage and warp X smoothly into the authentic
    deep-oval Barnes Wallis geodetic hull cross-section.
    """
    bm = bmesh.new()
    bm.from_mesh(fuse_obj.data)
    mw = fuse_obj.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)
    # Subdivide long vertical side edges so curved oval sides have smooth silhouette vertices
    for _ in range(2):
        long_edges = [
            e for e in bm.edges
            if e.calc_length() > 0.28
            and abs(e.verts[0].co.z - e.verts[1].co.z) > 0.22
            and not (min(v.co.y for v in e.verts) < -5.15 and max(v.co.z for v in e.verts) > 0.88)
        ]
        if not long_edges:
            break
        bmesh.ops.subdivide_edges(bm, edges=long_edges, cuts=1)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    for v in bm.verts:
        s = _fuselage_oval_x_scale(v.co, prof)
        v.co.x *= s
    bm.normal_update()
    bm.transform(mwi)
    bm.to_mesh(fuse_obj.data)
    bm.free()
    fuse_obj.data.update()
    set_smooth_shading(fuse_obj)


def transfer_smooth_normals(target: bpy.types.Object, source: bpy.types.Object) -> None:
    """Transfer smooth custom split normals from undecimated *source* envelope onto *target*."""
    if target is None or source is None or len(target.data.polygons) == 0:
        return
    mod = target.modifiers.new("SmoothEnv", "DATA_TRANSFER")
    mod.object = source
    mod.use_loop_data = True
    mod.data_types_loops = {"CUSTOM_NORMAL"}
    mod.loop_mapping = "POLYINTERP_NEAREST"
    bpy.ops.object.select_all(action="DESELECT")
    target.select_set(True)
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=mod.name)


def weld_and_orient(o: bpy.types.Object, dist: float = 0.0025, remove_internal_x_ribs: bool = False) -> None:
    """Weld split source vertices and orient face normals consistently outward before decimation."""
    if o is None or o.type != "MESH" or len(o.data.polygons) == 0:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    if remove_internal_x_ribs:
        # Source wing/tailplane shells contain internal span-station bulkhead ribs at fixed |x|
        # (|x| in {0.92, 2.15, 3.72, 7.70}) that create non-manifold T-junctions and culled patches.
        rib_xs = (0.92, 2.15, 3.72, 7.701)
        bm.normal_update()
        drop_ribs = [
            f for f in bm.faces
            if abs(f.normal.x) > 0.94
            and min(abs(abs(f.calc_center_median().x) - rx) for rx in rib_xs) < 0.04
        ]
        if drop_ribs:
            bmesh.ops.delete(bm, geom=drop_ribs, context="FACES")
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    set_smooth_shading(o)


def _canopy_profile_dz(y: float, z: float) -> float:
    """Smooth C1 upward fairing (+5.4 cm at canopy crown y=+5.85, +4.4 cm at y=+4.80)
    aligning the Wellington pilot greenhouse and aft dorsal collar to AP 1480A A.L. 87.
    """
    if z <= 0.20 or y <= 3.40 or y >= 6.65:
        return 0.0
    wz = _smoothstep(0.20, 0.50, z)
    wy = _smoothstep(3.40, 4.70, y) * (1.0 - _smoothstep(6.05, 6.65, y))
    # Slightly taller at pilot greenhouse y=5.85 (+0.056) tapering smoothly to +0.044 at y=4.80
    peak = 0.043 + 0.015 * _smoothstep(4.60, 5.85, y)
    return peak * wz * wy


def _nose_chin_profile_dz(y: float, z: float) -> float:
    """Smooth C1 lower-nose fairing aligning forward chin (y=+7.0..-0.068, y=+8.5..+0.044) to AP 1480A."""
    if z >= -0.80 or y <= 5.80:
        return 0.0
    wz = _smoothstep(-0.80, -1.25, z)
    # Deepen forward bomb-bay chin transition around y=+7.00 (-0.068 m)
    w_mid = _smoothstep(5.80, 6.85, y) * (1.0 - _smoothstep(7.15, 8.05, y))
    # Lift lower nose turret chin around y=+8.50 (+0.046 m)
    w_tip = _smoothstep(7.85, 8.40, y)
    return wz * (-0.068 * w_mid + 0.046 * w_tip)


def fair_fuselage_side_profile(fuse_obj: bpy.types.Object) -> None:
    """Apply smooth C1 side-outline fairings derived from UK Air Ministry AP 1480A A.L. 87 & IWM HE239:
    1. Lift aft bomb-bay belly bulge (y in [-5.3..-0.7], +0.100 m @ y=-2.5, +0.085 m @ y=-4.0);
    2. Fair forward nose chin (y=+7.00 deepen -6.8 cm, y=+8.50 lift +4.6 cm);
    3. Raise pilot greenhouse dorsal collar (y in [3.4..6.6], +4.4..+5.6 cm);
    4. Trim overly wide aft rudder/fin trailing edge forward (+9.5..+14.5 cm, z > 0.84, y < -7.15).
    """
    bm = bmesh.new()
    bm.from_mesh(fuse_obj.data)
    mw = fuse_obj.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)
    for v in bm.verts:
        p = v.co
        # 1. Aft bomb-bay belly sag correction (stays clear of tailwheel bay y=-6.08..-7.08)
        if p.z < -0.75 and -5.30 < p.y < -0.60:
            wz = _smoothstep(-0.75, -1.25, p.z)
            wy = _smoothstep(-5.30, -4.10, p.y) * (1.0 - _smoothstep(-2.15, -0.60, p.y))
            amp = 0.086 + 0.018 * _smoothstep(-4.10, -2.55, p.y)
            p.z += amp * wz * wy
        # 2. Forward nose chin fairing
        p.z += _nose_chin_profile_dz(p.y, p.z)
        # 3. Pilot canopy / forward dorsal collar fairing
        p.z += _canopy_profile_dz(p.y, p.z)
        # 4. Vertical fin & rudder trailing-edge rake trim (preserves fin LE y > -7.15 intact!)
        if p.z > 0.84 and p.y < -7.15:
            wz = _smoothstep(0.84, 1.15, p.z)
            # Ramp smoothly from 0 at hinge/mid-chord (-7.15) to full TE pull at y <= -8.20
            wy = _smoothstep(-7.15, -8.25, p.y)
            # Target TE shift: +0.098 m @ z=1.50, +0.078 m @ z=2.30, +0.145 m @ z=3.10+
            if p.z <= 2.30:
                t = max(0.0, min(1.0, (p.z - 1.50) / 0.80))
                dy_te = 0.098 * (1.0 - t) + 0.078 * t
            else:
                t = max(0.0, min(1.0, (p.z - 2.30) / 0.80))
                dy_te = 0.078 * (1.0 - t) + 0.150 * t
            p.y += dy_te * wz * wy
    bm.normal_update()
    bm.transform(mwi)
    bm.to_mesh(fuse_obj.data)
    bm.free()
    fuse_obj.data.update()
    set_smooth_shading(fuse_obj)


def smooth_fin_top_arch(fuse_obj: bpy.types.Object) -> None:
    """Replace coarse staircase rings on the vertical fin top arch (`y < -7.10, z > 3.10`) with a
    smooth strictly-convex arch peaking at `(y=-7.680, z=3.855)` matching IWM HE239 & AP 1480A A.L. 87
    so Fin + Rudder form one continuous rounded Wellington tip (`check_fin_tip.py <= 2 mm` across LOD0-2).
    """
    bm = bmesh.new()
    bm.from_mesh(fuse_obj.data)
    mw = fuse_obj.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)
    # Subdivide coarse arch edges on the upper fin tip so the convex profile has fine vertices
    for _ in range(2):
        arch_edges = [
            e for e in bm.edges
            if e.calc_length() > 0.055
            and min(v.co.y for v in e.verts) < -7.05
            and max(v.co.z for v in e.verts) > 3.15
        ]
        if not arch_edges:
            break
        bmesh.ops.subdivide_edges(bm, edges=arch_edges, cuts=1)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])

    # Identify ridge vertices on the upper fin cap/crest (face normal.z > 0.28 or top edge of fin)
    bm.normal_update()
    ridge_verts = {
        v for f in bm.faces
        if f.normal.z > 0.28
        for v in f.verts
        if v.co.y < -7.15 and v.co.z > 3.30
    }
    # Measure smoothed upper ridge height z_old_smooth(y) with zero staircase cliff
    y_grid = [-8.40 + 0.04 * i for i in range(34)]
    z_grid = []
    for yg in y_grid:
        vals = [v.co.z for v in bm.verts if abs(v.co.y - yg) < 0.06 and v.co.z > 3.00]
        z_grid.append(max(vals) if vals else (z_grid[-1] if z_grid else 3.30))
    for _ in range(4):
        z_grid = [z_grid[0]] + [0.25 * z_grid[i - 1] + 0.5 * z_grid[i] + 0.25 * z_grid[i + 1] for i in range(1, len(z_grid) - 1)] + [z_grid[-1]]

    def old_ridge_z(y: float) -> float:
        t_g = (y - y_grid[0]) / 0.04
        idx = max(0, min(len(y_grid) - 2, int(math.floor(t_g))))
        f_g = max(0.0, min(1.0, t_g - idx))
        return z_grid[idx] + f_g * (z_grid[idx + 1] - z_grid[idx])

    y_peak, z_peak = -7.680, 3.855
    for v in bm.verts:
        if v.co.y >= -7.12 or v.co.z <= 3.05:
            continue
        dy = v.co.y - y_peak
        z_arch = z_peak - (1.80 if dy >= 0.0 else 2.15) * (dy * dy)
        w_y = _smoothstep(-7.12, -7.28, v.co.y)
        if v in ridge_verts and v.co.y <= -7.22:
            # Place top-crest vertices directly onto the smooth strictly-convex arch curve
            v.co.z = v.co.z + w_y * (z_arch - v.co.z)
        else:
            z_old = old_ridge_z(v.co.y)
            w_z = _smoothstep(3.10, 3.65, v.co.z)
            w = w_y * w_z
            if w > 0.0:
                v.co.z = min(z_arch, v.co.z + w * (z_arch - z_old))
    bm.normal_update()
    bm.transform(mwi)
    bm.to_mesh(fuse_obj.data)
    bm.free()
    fuse_obj.data.update()
    set_smooth_shading(fuse_obj)


def build_closed_belly_panel(
    fuse_env: bpy.types.Object,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Build a closed, flush geodetic-textured bomb-bay belly skin sealing the 1.20 m x 8.74 m
    open belly cutout (`y in [-2.68, +6.46]`) directly against the measured fuselage keel edges.

    Subdivided cleanly (~0.25 m pitch, exact stations at y = -2.40, 1.50, 2.40, 5.10, 6.36)
    so `AircraftVisual.BombBay.cs` cuts a crisp rectangular aperture when the doors open.
    """
    mw = fuse_env.matrix_world
    pts = [mw @ v.co for v in fuse_env.data.vertices]

    y_stations = sorted({
        round(-2.68 + i * (6.46 - (-2.68)) / 38.0, 3) for i in range(39)
    } | {-2.68, -2.56, -2.44, -2.40, -1.50, 0.00, 1.50, 2.40, 5.10, 6.36, 6.46})

    def sample_keel_edge(y_s: float) -> tuple[float, float]:
        band = [
            p for p in pts
            if abs(p.y - y_s) <= 0.25 and 0.20 <= abs(p.x) <= 0.85 and p.z < -1.35
        ]
        if not band:
            return 0.58, -1.72
        z_e = min(p.z for p in band)
        # Measure fuselage bilge width at +6..18 cm above keel so curved upturned belly flange
        # covers 100% of the bottom bomb-bay cutout while staying >= 28 mm strictly INSIDE hull flanks!
        bilge_band = [
            abs(p.x) for p in pts
            if abs(p.y - y_s) <= 0.22 and z_e + 0.06 <= p.z <= z_e + 0.18 and abs(p.x) < 0.90
        ]
        x_bilge = max(bilge_band) if bilge_band else 0.62
        x_e = max(0.46, min(0.65, x_bilge - 0.028))
        return x_e, z_e + 0.002

    u_cols = [-1.0, -0.90, -0.78, -0.55, -0.28, 0.0, 0.28, 0.55, 0.78, 0.90, 1.0]
    n_u = len(u_cols)
    verts: list[tuple[float, float, float]] = []
    for y_s in y_stations:
        x_e, z_e = sample_keel_edge(y_s)
        # Lift fore/aft extensions gently inside the closed hull so seams stay completely hidden
        aft_tuck = 0.045 * max(0.0, (-2.44 - y_s) / 0.24)
        fwd_tuck = 0.045 * max(0.0, (y_s - 6.38) / 0.08)
        end_fade = min(1.0, max(0.0, (y_s - (-2.50)) / 0.50), max(0.0, (6.40 - y_s) / 0.45))
        crown = 0.024 * end_fade
        for u in u_cols:
            # Smooth U-trough bilge turning upward (+11.5 cm at |u|=1.0) strictly inside the curved hull wall
            au = abs(u)
            edge_tuck = 0.115 * (max(0.0, (au - 0.62) / 0.38) ** 2.2)
            verts.append((u * x_e, y_s, z_e - crown * (1.0 - u * u) + edge_tuck + aft_tuck + fwd_tuck))

    faces: list[tuple[int, int, int, int]] = []
    for iy in range(len(y_stations) - 1):
        for iu in range(n_u - 1):
            a = iy * n_u + iu
            b = iy * n_u + iu + 1
            c = (iy + 1) * n_u + iu + 1
            d = (iy + 1) * n_u + iu
            # Winding oriented strictly downward (-Z outward normal)
            faces.append((a, d, c, b))

    me = bpy.data.meshes.new("BellyBombBaySkin")
    me.from_pydata(verts, [], faces)
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    for f in bm.faces:
        if f.normal.z > 0.0:
            f.normal_flip()
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    me.update()

    obj = bpy.data.objects.new("BellyBombBaySkin", me)
    col.objects.link(obj)
    obj.data.materials.append(mat)
    set_smooth_shading(obj)
    return obj


def bisect_split(
    src: bpy.types.Object,
    name_pos: str,
    name_neg: str,
    plane_co: tuple[float, float, float],
    plane_no: tuple[float, float, float],
    col: bpy.types.Collection,
    keep_normals_from: bpy.types.Object | None = None,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Exact geometric plane bisection splitting *src* into (+normal, -normal) halves."""
    pco = Vector(plane_co)
    pno = Vector(plane_no).normalized()
    results = []
    for name, keep_pos in ((name_pos, True), (name_neg, False)):
        dup = duplicate_mesh(src, name, col)
        bm = bmesh.new()
        bm.from_mesh(dup.data)
        mw = dup.matrix_world
        mwi = mw.inverted()
        bm.transform(mw)
        bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=pco,
            plane_no=pno,
            clear_inner=keep_pos,
            clear_outer=not keep_pos,
        )
        orphan_verts = [v for v in bm.verts if not v.link_faces]
        if orphan_verts:
            bmesh.ops.delete(bm, geom=orphan_verts, context="VERTS")
        degen_faces = [f for f in bm.faces if f.calc_area() < 1e-6]
        if degen_faces:
            bmesh.ops.delete(bm, geom=degen_faces, context="FACES")
            orphan_verts = [v for v in bm.verts if not v.link_faces]
            if orphan_verts:
                bmesh.ops.delete(bm, geom=orphan_verts, context="VERTS")
        bm.transform(mwi)
        bm.to_mesh(dup.data)
        bm.free()
        dup.data.update()
        if keep_normals_from is not None and len(dup.data.polygons) > 0:
            mod = dup.modifiers.new("SmoothSeam", "DATA_TRANSFER")
            mod.object = keep_normals_from
            mod.use_loop_data = True
            mod.data_types_loops = {"CUSTOM_NORMAL"}
            mod.loop_mapping = "POLYINTERP_NEAREST"
            bpy.ops.object.select_all(action="DESELECT")
            dup.select_set(True)
            bpy.context.view_layer.objects.active = dup
            bpy.ops.object.modifier_apply(modifier=mod.name)
        results.append(dup)
    return results[0], results[1]


def split_wide_nacelle_rings(
    fuse_obj: bpy.types.Object,
    col: bpy.types.Collection,
    x_thresh: float = 1.20,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Separate out stray nacelle cowling bands (|x| > 1.2 m) stored inside source fuselage meshes."""
    dup_body = duplicate_mesh(fuse_obj, fuse_obj.name + "_body", col)
    dup_nac = duplicate_mesh(fuse_obj, fuse_obj.name + "_nac", col)
    for dup, keep_wide in ((dup_body, False), (dup_nac, True)):
        bm = bmesh.new()
        bm.from_mesh(dup.data)
        mw = dup.matrix_world
        to_del = [
            f for f in bm.faces
            if (abs((mw @ f.calc_center_median()).x) > x_thresh) != keep_wide
        ]
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
        orphan = [v for v in bm.verts if not v.link_faces]
        if orphan:
            bmesh.ops.delete(bm, geom=orphan, context="VERTS")
        bm.to_mesh(dup.data)
        bm.free()
        dup.data.update()
    return dup_body, dup_nac


def rebuild_vertical_rudder(
    fin_static: bpy.types.Object,
    fin_envelope: bpy.types.Object,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
    z_bot: float = 0.84,
    z_top: float = 3.880,
    hinge_y_bot: float = -7.50,
    rake_deg: float = 4.17,
    gap: float = 0.007,
    n_span: int = 24,
    n_chord: int = 10,
) -> tuple[bpy.types.Object, bpy.types.Object, Vector, Vector]:
    """Rebuild the tall raked Wellington Rudder around a straight circular-nose sternpost.

    Uses horizontal +/-X ray-casts against *fin_envelope* to sample the exact outer mould line
    all the way up to the continuous rounded fin/rudder crown (`z_top ~ 3.880 m`, zero step/notch),
    bisects *fin_static* along the straight raked sternpost plane (`+rake_deg` aft) above `z_bot`,
    caps the fin cove strictly below the tip arch, and sets the Rudder origin on the raked axis.
    """
    dg = bpy.context.evaluated_depsgraph_get()
    ev = fin_envelope.evaluated_get(dg)
    me = ev.to_mesh()
    mw = fin_envelope.matrix_world
    verts_env = [mw @ v.co for v in me.vertices]
    polys_env = [list(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    bvh = BVHTree.FromPolygons(verts_env, polys_env)

    # Measure true peak Z of the fin envelope at the rudder hinge
    fin_top_pts = [v for v in verts_env if v.y < -6.8 and v.z > 3.5]
    env_z_peak = max((v.z for v in fin_top_pts), default=z_top)
    z_top = min(z_top, env_z_peak)

    def x_width(y: float, z: float) -> tuple[float, float] | None:
        hl = bvh.ray_cast(Vector((-1.5, y, z)), Vector((1.0, 0.0, 0.0)), 3.0)[0]
        hr = bvh.ray_cast(Vector((1.5, y, z)), Vector((-1.0, 0.0, 0.0)), 3.0)[0]
        if hl is None or hr is None or hr.x <= hl.x:
            return None
        return float(hl.x), float(hr.x)

    def trailing_y(z: float, y_start: float) -> float:
        y = y_start
        last = y_start
        while y > y_start - 2.6:
            y -= 0.006
            if x_width(y, z) is None:
                break
            last = y
        lo, hi = last - 0.006, last
        for _ in range(10):
            mid = 0.5 * (lo + hi)
            if x_width(mid, z) is None:
                lo = mid
            else:
                hi = mid
        return hi

    tan_r = math.tan(math.radians(rake_deg))

    def axis_y(z: float) -> float:
        return hinge_y_bot - tan_r * (z - z_bot)

    # Cluster span stations densely near the rounded top crown so the arch matches fin_static smoothly
    z0 = z_bot + 0.010
    z_hi_main = z_top - 0.16
    base_zs = [z0 + (z_hi_main - z0) * i / max(1, n_span - 7) for i in range(max(2, n_span - 6))]
    crown_fracs = (0.25, 0.50, 0.72, 0.87, 0.96, 0.992)
    stations = base_zs + [z_hi_main + (z_top - z_hi_main) * f for f in crown_fracs]

    def cosine_u(n: int) -> list[float]:
        return [0.5 * (1.0 - math.cos(math.pi * i / (n - 1))) for i in range(n)]

    rings = []
    radii = []
    arc = [math.radians(a) for a in (90, 60, 30, 0, -30, -60, -90)]
    for idx_s, z in enumerate(stations):
        yc = axis_y(z)
        y_te = trailing_y(z, yc + 0.02)
        if y_te > yc - 0.04:
            y_te = yc - 0.04
        xw = x_width(yc, z)
        if xw is None:
            # Near very top arch, taper cleanly to narrow rounded spine width
            frac_top = max(0.0, (z - z_hi_main) / max(0.01, z_top - z_hi_main))
            hw_fallback = max(0.004, 0.022 * math.sqrt(max(0.0, 1.0 - frac_top * frac_top)))
            xw = (-hw_fallback, hw_fallback)
        xc = 0.5 * (xw[0] + xw[1])
        # Keep nose radius compact near the top crown so circular nose never sticks above z_top
        r = max(0.004, min(0.5 * (xw[1] - xw[0]) * 0.94, 0.5 * (yc - y_te) * 0.45))
        radii.append(r)

        port_pts, stbd_pts = [], []
        for u in cosine_u(n_chord)[:-1]:
            y = y_te + u * (yc - y_te)
            w = x_width(y, z)
            if w is None:
                hw = max(0.0025, r * (0.18 + 0.82 * u))
                xl, xr = xc - hw, xc + hw
            else:
                xl, xr = w
                if xr - xl < 0.004:
                    m = 0.5 * (xl + xr)
                    xl, xr = m - 0.002, m + 0.002
            stbd_pts.append((xr, y, z))
            port_pts.append((xl, y, z))
        nose = [(xc + r * math.sin(a), yc + r * math.cos(a), z) for a in arc]
        ring = stbd_pts + nose + list(reversed(port_pts))
        rings.append(ring)

    # Flush ridge cap right at z_top following exact hinge-to-TE crest (zero step or drop!)
    z_cap = z_top
    yc_top = axis_y(z_cap)
    y_te_top = trailing_y(stations[-1], yc_top + 0.02)
    y_mid_top = 0.5 * (yc_top + min(y_te_top, yc_top - 0.03))
    cap_ring = [
        (p[0] * 0.25, y_mid_top + (p[1] - y_mid_top) * 0.85, z_cap)
        for p in rings[-1]
    ]
    rings.append(cap_ring)

    rudder_obj = loft("Rudder", rings, col, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)

    # Set origin directly on mid-height raked sternpost hinge axis
    z_mid = 0.5 * (z_bot + z_top)
    pivot = Vector((0.0, axis_y(z_mid), z_mid))
    # Blender hinge axis pointing +Z, raked aft (-Y as +Z increases): (0, -sin(rake), cos(rake))
    axis = Vector((0.0, -math.sin(math.radians(rake_deg)), math.cos(math.radians(rake_deg)))).normalized()
    for v in rudder_obj.data.vertices:
        v.co -= pivot
    rudder_obj.location = pivot
    rudder_obj.data.update()

    # Exact plane bisection of fin_static along y = axis_y(z) + gap (plane_no pointing forward +Y)
    plane_co = Vector((0.0, axis_y(z_mid) + gap, z_mid))
    plane_no = Vector((0.0, 1.0, tan_r)).normalized()
    bm = bmesh.new()
    bm.from_mesh(fin_static.data)
    mw_f = fin_static.matrix_world
    mwi_f = mw_f.inverted()
    bm.transform(mw_f)
    bmesh.ops.bisect_plane(
        bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
        plane_co=plane_co, plane_no=plane_no,
    )
    bmesh.ops.bisect_plane(
        bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
        plane_co=(0.0, 0.0, z_bot), plane_no=(0.0, 0.0, 1.0),
    )
    drop = [
        f for f in bm.faces
        if f.calc_center_median().z >= z_bot - 1e-4
        and (f.calc_center_median() - plane_co).dot(plane_no) < -1e-5
    ]
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bm.transform(mwi_f)
    bm.to_mesh(fin_static.data)
    bm.free()
    fin_static.data.update()

    # Build sealed vertical fin sternpost cove channel stopping safely BELOW the rounded tip arch
    max_r = max(radii)
    t_skin = 0.005
    cove_rings = []
    z_cove_top = z_top - 0.045
    cove_zs = [z_bot + (z_cove_top - z_bot) * i / (n_span - 1) for i in range(n_span)]
    for z in cove_zs:
        yc_ = axis_y(z) + gap
        r_loc = min(max_r, 0.055 if z > z_top - 0.30 else max_r)
        ys_ = axis_y(z) + r_loc + gap
        wc = x_width(yc_, z) or (-0.015, 0.015)
        ws = x_width(ys_, z) or wc
        cove_rings.append([
            (wc[1], yc_, z), (wc[1] - t_skin, yc_, z), (ws[1] - t_skin, ys_, z),
            (ws[0] + t_skin, ys_, z), (wc[0] + t_skin, yc_, z), (wc[0], yc_, z),
        ])
    c_verts, c_faces = [], []
    k = len(cove_rings[0])
    for ring in cove_rings:
        c_verts.extend(ring)
    for i in range(len(cove_rings) - 1):
        for j in range(k - 1):
            a, b = i * k + j, i * k + j + 1
            c_, d = (i + 1) * k + j + 1, (i + 1) * k + j
            c_faces.append((a, b, c_, d))
    # Cap bottom of sternpost cove at z_bot strictly FORWARD of the raked rudder hinge
    y_s0 = axis_y(z_bot) + max_r + gap
    y_t0 = axis_y(z_bot) + gap
    stbd_b, port_b = [], []
    for u in cosine_u(n_chord):
        y = y_s0 + u * (y_t0 - y_s0)
        w = x_width(y, z_bot + 0.01) or (-0.03, 0.03)
        stbd_b.append((w[1] - 0.001, y, z_bot))
        port_b.append((w[0] + 0.001, y, z_bot))
    base = len(c_verts)
    c_verts.extend(stbd_b + list(reversed(port_b)))
    c_faces.append(tuple(range(base, base + len(stbd_b) * 2)))

    cme = bpy.data.meshes.new("FinCove")
    cme.from_pydata(c_verts, [], c_faces)
    cme.update()
    cove_obj = bpy.data.objects.new("FinCove", cme)
    col.objects.link(cove_obj)
    cove_obj.data.materials.append(mat)
    for p in cme.polygons:
        p.use_smooth = False

    print(
        f"[rudder] z=[{z_bot:.2f}..{z_cap:.3f}] hinge_y_bot={hinge_y_bot:.3f} rake={rake_deg:.2f}deg "
        f"axis_B={tuple(round(v, 4) for v in axis)} axis_G={godot_axis(axis)} "
        f"pivot_B={tuple(round(v, 4) for v in pivot)} fin_faces_cut={len(drop)}"
    )
    return rudder_obj, cove_obj, axis, pivot


def build_two_segment_flap(
    side: float,
    side_lbl: str,
    wing_main: bpy.types.Object,
    wing_env: bpy.types.Object,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
) -> tuple[bpy.types.Object, list[bpy.types.Object], Vector, Vector]:
    """Build the two-segment Wellington trailing-edge flaps (`|x| = 0.96..2.14 m` inboard and
    `|x| = 3.74..7.66 m` outboard of the Hercules nacelle) cleanly stowed in the retracted wing
    contour and sharing ONE straight circular-nose hinge axis matching `ProfileWellingtonBx.flapLeft`.
    """
    # Exact straight hinge line slope dy/d|x| = +0.1562 matches ProfileWellingtonBx.flapLeft (0.9860, -0.0638, 0.1540)
    def flap_hinge_y(ax: float) -> float:
        return 0.713 + 0.1562 * (ax - 3.74)

    surf_out = rebuild_trailing_surface(
        f"FlapOut{side_lbl}", side, 3.74, 7.66, flap_hinge_y(3.74), flap_hinge_y(7.66),
        [wing_main], [wing_env], col, mat,
        gap=0.008, end_gap=0.012, n_span=14, n_chord=8, te_fit_degree=None,
    )
    surf_in = rebuild_trailing_surface(
        f"FlapIn{side_lbl}", side, 0.96, 2.14, flap_hinge_y(0.96), flap_hinge_y(2.14),
        [wing_main], [wing_env], col, mat,
        gap=0.008, end_gap=0.012, n_span=8, n_chord=8, te_fit_degree=None,
    )
    # Bake both segments into world space (using seg.location directly since matrix_world is lazy!),
    # join into one FlapL/FlapR object, and re-pivot onto shared straight hinge axis!
    bpy.context.view_layer.update()
    pivot = surf_out.pivot.copy()
    axis = surf_out.axis.copy()
    for seg in (surf_out.obj, surf_in.obj):
        seg.data.transform(Matrix.Translation(seg.location))
        seg.location = Vector((0.0, 0.0, 0.0))
        seg.matrix_world = Matrix.Identity(4)
        seg.data.update()
    bpy.context.view_layer.update()
    flap_obj = join_objects([surf_out.obj, surf_in.obj], f"Flap{side_lbl}", col)
    for v in flap_obj.data.vertices:
        v.co -= pivot
    flap_obj.location = pivot
    flap_obj.data.update()
    bpy.context.view_layer.update()
    return flap_obj, [surf_out.cove, surf_in.cove], axis, pivot


def _ensure_box_uvs(obj: bpy.types.Object) -> None:
    if obj is None or obj.type != "MESH" or not obj.data.polygons:
        return
    if not obj.data.uv_layers:
        obj.data.uv_layers.new(name="UVMap")
    uv_layer = obj.data.uv_layers.active.data
    verts = obj.data.vertices
    loops = obj.data.loops
    for poly in obj.data.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            v = verts[loops[li].vertex_index].co
            if az >= ax and az >= ay:
                uv_layer[li].uv = (v.x * 0.5 + 0.5, v.y * 0.5 + 0.5)
            elif ax >= ay:
                uv_layer[li].uv = (v.y * 0.5 + 0.5, v.z * 0.5 + 0.5)
            else:
                uv_layer[li].uv = (v.x * 0.5 + 0.5, v.z * 0.5 + 0.5)


def _extract_islands_by_bbox(
    src: bpy.types.Object | None,
    pred,
    new_name: str,
    col: bpy.types.Collection,
) -> bpy.types.Object | None:
    """Move connected face islands matching `pred(mn, mx)` out of `src` into a new mesh object."""
    if src is None or src.type != "MESH" or not src.data.polygons:
        return None
    bm = bmesh.new()
    bm.from_mesh(src.data)
    mw = src.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)
    seen: set[bmesh.types.BMFace] = set()
    keep_idx: set[int] = set()
    bm.faces.ensure_lookup_table()
    for f in bm.faces:
        if f in seen:
            continue
        st = [f]
        seen.add(f)
        comp = []
        while st:
            cur = st.pop()
            comp.append(cur)
            for e in cur.edges:
                for lf in e.link_faces:
                    if lf not in seen:
                        seen.add(lf)
                        st.append(lf)
        vs = [v.co for fc in comp for v in fc.verts]
        mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
        mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
        if pred(mn, mx):
            keep_idx.update(fc.index for fc in comp)
    if not keep_idx:
        bm.free()
        return None

    bm_ext = bmesh.new()
    bm_ext.from_mesh(src.data)
    bm_ext.transform(mw)
    bm_ext.faces.ensure_lookup_table()
    drop_ext = [f for f in bm_ext.faces if f.index not in keep_idx]
    if drop_ext:
        bmesh.ops.delete(bm_ext, geom=drop_ext, context="FACES")
    orph_ext = [v for v in bm_ext.verts if not v.link_faces]
    if orph_ext:
        bmesh.ops.delete(bm_ext, geom=orph_ext, context="VERTS")
    me_ext = bpy.data.meshes.new(new_name)
    bm_ext.to_mesh(me_ext)
    bm_ext.free()
    me_ext.update()
    obj_ext = bpy.data.objects.new(new_name, me_ext)
    col.objects.link(obj_ext)
    for m in src.data.materials:
        obj_ext.data.materials.append(m)
    _ensure_box_uvs(obj_ext)
    set_smooth_shading(obj_ext)

    drop_src = [f for f in bm.faces if f.index in keep_idx]
    bmesh.ops.delete(bm, geom=drop_src, context="FACES")
    orph_src = [v for v in bm.verts if not v.link_faces]
    if orph_src:
        bmesh.ops.delete(bm, geom=orph_src, context="VERTS")
    bm.transform(mwi)
    bm.to_mesh(src.data)
    bm.free()
    src.data.update()
    return obj_ext


def _tube_bm(bm: bmesh.types.BMesh, pts: list[tuple[float, float, float]], r: float, segs: int = 6, closed: bool = False) -> None:
    vecs = [Vector(p) for p in pts]
    if len(vecs) < 2:
        return
    rings = []
    for i, p in enumerate(vecs):
        d = (vecs[1] - vecs[0]) if i == 0 else ((vecs[-1] - vecs[-2]) if i == len(vecs) - 1 else (vecs[i + 1] - vecs[i - 1]))
        n = d.normalized() if d.length > 1e-6 else Vector((0.0, 1.0, 0.0))
        u = n.cross(Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.9 else Vector((1.0, 0.0, 0.0))).normalized()
        v = n.cross(u).normalized()
        rings.append([bm.verts.new(p + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * r) for k in range(segs)])
    count = len(vecs) if closed else len(vecs) - 1
    for i in range(count):
        ni = (i + 1) % len(vecs)
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((rings[i][k], rings[i][kn], rings[ni][kn], rings[ni][k]))
    if not closed:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])


def _cyl_bm(bm: bmesh.types.BMesh, p0: tuple[float, float, float], p1: tuple[float, float, float], r0: float, r1: float, segs: int = 12) -> None:
    a, b = Vector(p0), Vector(p1)
    d = b - a
    if d.length < 1e-6:
        return
    n = d.normalized()
    u = n.cross(Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.9 else Vector((1.0, 0.0, 0.0))).normalized()
    v = n.cross(u).normalized()
    ra = [bm.verts.new(a + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * r0) for k in range(segs)]
    rb = [bm.verts.new(b + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * r1) for k in range(segs)]
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((ra[k], ra[kn], rb[kn], rb[k]))
    bm.faces.new(list(reversed(ra)))
    bm.faces.new(rb)


def _child_empty(
    name: str,
    parent: bpy.types.Object,
    col: bpy.types.Collection,
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.25
    obj.location = (0.0, 0.0, 0.0)
    obj.rotation_euler = rot
    col.objects.link(obj)
    obj.parent = parent
    obj.matrix_parent_inverse = Matrix.Identity(4)
    bpy.context.view_layer.update()
    return obj


def _attach_to_parent_local(obj: bpy.types.Object, parent: bpy.types.Object) -> None:
    """Bake `obj`'s current world geometry into `parent`'s local frame with identity transform."""
    bpy.context.view_layer.update()
    local_xf = parent.matrix_world.inverted() @ obj.matrix_world
    obj.data.transform(local_xf)
    obj.data.update()
    obj.parent = parent
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.location = (0.0, 0.0, 0.0)
    obj.rotation_euler = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()


def _build_wellington_exterior_fn20_tail(
    col_ext: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    tail_bulkhead: bpy.types.Object | None,
) -> None:
    """Build the exterior Frazer-Nash FN.20 quad-.303 tail turret (Spec 0103 / ADR-0054).

    Mounted at exact `gunners.json` pivot Body [-8.65, 0.0, -0.15] -> Blender (0.0, -8.65, +0.15)
    aft of the elliptical Wellington sternpost (`Y = -8.54`), clearing the rudder base (`Z = +0.85`).
    `ExteriorTurretYaw_tail` starts rotated `-180 deg` around `+Z` so local `+Y` points aft (`-Y`).
    """
    pivot = Vector((0.0, -8.65, 0.15))
    hide_cap = empty_node("ExteriorHideCap_tail", pivot, col_ext)
    if tail_bulkhead is not None:
        _attach_to_parent_local(tail_bulkhead, hide_cap)

    yaw_node = _child_empty("ExteriorTurretYaw_tail", hide_cap, col_ext, rot=(0.0, 0.0, -math.pi))
    pitch_node = _child_empty("ExteriorTurretPitch_tail", yaw_node, col_ext, rot=(0.0, 0.0, 0.0))

    # 1. Curved cylindrical Frazer-Nash FN.20 Perspex cupola matching AP 1480A A.L. 87 silhouette
    #    (local +Y = aft, y = -0.11..+0.58 -> world Y = -8.54..-9.23; world Z = -0.74..+0.825)
    n_seg = 24
    cupola_stations = (
        (-0.11, -0.11, 0.49, 0.785),
        (0.06,  -0.11, 0.48, 0.790),
        (0.24,  -0.11, 0.46, 0.785),
        (0.42,  -0.11, 0.41, 0.765),
        (0.50,  -0.11, 0.30, 0.715),
        (0.55,  -0.11, 0.16, 0.460),
        (0.58,  -0.11, 0.03, 0.120),
    )
    rings = [
        [(rx * math.cos(math.tau * k / n_seg), ly, zc + rz * math.sin(math.tau * k / n_seg)) for k in range(n_seg)]
        for ly, zc, rx, rz in cupola_stations
    ]
    glass_obj = loft(
        "TailTurretGlass", rings, col_ext, mats["glass"],
        cap_start=False, cap_end=True, smooth=True, split_angle_deg=50.0,
    )
    bm_g = bmesh.new()
    bm_g.from_mesh(glass_obj.data)
    bm_g.normal_update()
    for f in bm_g.faces:
        c = f.calc_center_median()
        if f.normal.dot(Vector((c.x, c.y + 0.14, c.z + 0.08))) < 0.0:
            f.normal_flip()
    bm_g.to_mesh(glass_obj.data)
    bm_g.free()
    _ensure_box_uvs(glass_obj)
    glass_obj.parent = yaw_node
    glass_obj.matrix_parent_inverse = Matrix.Identity(4)

    # 2. Structural Perspex mullions, gun-slot fairings, armoured shadow cradle & rear gunner silhouette
    bm_f = bmesh.new()
    _tube_bm(bm_f, rings[0], 0.022, segs=6, closed=True)
    _tube_bm(bm_f, rings[2], 0.015, segs=6, closed=True)
    _tube_bm(bm_f, rings[4], 0.012, segs=6, closed=True)
    for idx in (0, 3, 6, 9, 12, 15, 18, 21):
        _tube_bm(bm_f, [ring[idx] for ring in rings], 0.014, segs=6, closed=False)
    for sx in (-0.24, 0.24):
        bmesh.ops.create_cube(
            bm_f, size=1.0,
            matrix=Matrix.Translation((sx, 0.14, 0.0)) @ Matrix.Diagonal((0.18, 0.34, 0.10, 1.0)),
        )
    bmesh.ops.create_cube(
        bm_f, size=1.0,
        matrix=Matrix.Translation((0.0, 0.06, -0.18)) @ Matrix.Diagonal((0.40, 0.32, 0.50, 1.0)),
    )
    _cyl_bm(bm_f, (0.0, 0.02, 0.16), (0.0, 0.02, 0.34), 0.088, 0.082, segs=12)
    bmesh.ops.recalc_face_normals(bm_f, faces=bm_f.faces)
    me_f = bpy.data.meshes.new("TailTurretFrame")
    bm_f.to_mesh(me_f)
    bm_f.free()
    frame_obj = bpy.data.objects.new("TailTurretFrame", me_f)
    col_ext.objects.link(frame_obj)
    apply_material(frame_obj, mats["cockpit_dark"])
    _ensure_box_uvs(frame_obj)
    set_smooth_shading(frame_obj)
    frame_obj.parent = yaw_node
    frame_obj.matrix_parent_inverse = Matrix.Identity(4)

    # 3. Cast metallic mounting collar ring mating flush into sternpost (ly = -0.10 -> world Y = -8.55)
    bm_c = bmesh.new()
    collar_ring = [(0.51 * math.cos(math.tau * k / n_seg), -0.10, -0.11 + 0.795 * math.sin(math.tau * k / n_seg)) for k in range(n_seg)]
    _tube_bm(bm_c, collar_ring, 0.032, segs=8, closed=True)
    bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
    me_c = bpy.data.meshes.new("TailTurretCollar")
    bm_c.to_mesh(me_c)
    bm_c.free()
    collar_obj = bpy.data.objects.new("TailTurretCollar", me_c)
    col_ext.objects.link(collar_obj)
    apply_material(collar_obj, mats["metal_strut"])
    _ensure_box_uvs(collar_obj)
    set_smooth_shading(collar_obj)
    collar_obj.parent = yaw_node
    collar_obj.matrix_parent_inverse = Matrix.Identity(4)

    # 4. 4x .303 Browning Mk II guns under ExteriorTurretPitch_tail (exact gunners.json offsets & 0.66 m len!)
    bm_g4 = bmesh.new()
    for gx in (-0.30, -0.18, 0.18, 0.30):
        _cyl_bm(bm_g4, (gx, -0.08, 0.0), (gx, 0.14, 0.0), 0.028, 0.026, segs=8)
        _cyl_bm(bm_g4, (gx, 0.14, 0.0), (gx, 0.44, 0.0), 0.021, 0.019, segs=8)
        _cyl_bm(bm_g4, (gx, 0.44, 0.0), (gx, 0.61, 0.0), 0.012, 0.011, segs=8)
        _cyl_bm(bm_g4, (gx, 0.61, 0.0), (gx, 0.66, 0.0), 0.011, 0.018, segs=8)
    bmesh.ops.recalc_face_normals(bm_g4, faces=bm_g4.faces)
    me_g4 = bpy.data.meshes.new("TailTurretGuns")
    bm_g4.to_mesh(me_g4)
    bm_g4.free()
    guns_obj = bpy.data.objects.new("TailTurretGuns", me_g4)
    col_ext.objects.link(guns_obj)
    apply_material(guns_obj, mats["gun_metal"])
    _ensure_box_uvs(guns_obj)
    set_smooth_shading(guns_obj)
    guns_obj.parent = pitch_node
    guns_obj.matrix_parent_inverse = Matrix.Identity(4)


def articulate_exterior_turrets(col_ext: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> None:
    """Split Wellington exterior FN.5 nose turret & chin blocker into Spec 0095 contract nodes
    and build the complete exterior Frazer-Nash FN.20 quad-.303 tail turret (Spec 0103).
    """
    t_glass = bpy.data.objects.get("TurretGlass")
    hw_mesh = bpy.data.objects.get("ExteriorHardware")
    tb_obj = bpy.data.objects.get("TurretBulkheads")

    # 1. Articulated FN.5 nose turret (pivot Body [8.50, 0.0, 0.22] -> Blender (0.0, 8.50, -0.22))
    nose_piv = Vector((0.0, 8.50, -0.22))
    hide_nose = empty_node("ExteriorHideCap_nose", nose_piv, col_ext)
    yaw_nose = _child_empty("ExteriorTurretYaw_nose", hide_nose, col_ext)
    pitch_nose = _child_empty("ExteriorTurretPitch_nose", yaw_nose, col_ext)

    nose_glass = _extract_islands_by_bbox(
        t_glass, lambda mn, mx: mx.y > 7.90 and mn.z > -0.60, "NoseTurretGlass", col_ext,
    )
    if nose_glass is not None:
        # Trim slightly oversized source FN.5 nose dome crown (+6.5 cm) to match AP 1480A (+0.16 m)
        for v in nose_glass.data.vertices:
            wp = nose_glass.matrix_world @ v.co
            if wp.z > -0.15:
                wp.z = -0.15 + (wp.z + 0.15) * 0.84
                v.co = nose_glass.matrix_world.inverted() @ wp
        nose_glass.data.update()
        _attach_to_parent_local(nose_glass, yaw_nose)

    nose_guns = _extract_islands_by_bbox(
        hw_mesh, lambda mn, mx: mx.y > 8.95, "NoseTurretGuns", col_ext,
    )
    if nose_guns is not None:
        _attach_to_parent_local(nose_guns, pitch_nose)

    nose_frame = _extract_islands_by_bbox(
        hw_mesh, lambda mn, mx: mx.y > 7.90 and mn.z >= -0.60, "NoseTurretFrame", col_ext,
    )
    if nose_frame is not None:
        for v in nose_frame.data.vertices:
            wp = nose_frame.matrix_world @ v.co
            if wp.z > -0.15:
                wp.z = -0.15 + (wp.z + 0.15) * 0.84
                v.co = nose_frame.matrix_world.inverted() @ wp
        nose_frame.data.update()
        _attach_to_parent_local(nose_frame, yaw_nose)

    # 2. ExteriorHideCap_bombardier (lower chin exterior frame grid + nose aft bulkhead)
    bomb_piv = Vector((0.0, 7.72, -0.66))
    hide_bomb = empty_node("ExteriorHideCap_bombardier", bomb_piv, col_ext)
    chin_frame = _extract_islands_by_bbox(
        hw_mesh, lambda mn, mx: mx.y > 7.90 and mn.z < -0.60, "NoseChinFrame", col_ext,
    )
    if chin_frame is not None:
        for v in chin_frame.data.vertices:
            wp = chin_frame.matrix_world @ v.co
            wp.z += _nose_chin_profile_dz(wp.y, wp.z)
            v.co = chin_frame.matrix_world.inverted() @ wp
        chin_frame.data.update()
        _attach_to_parent_local(chin_frame, hide_bomb)
    nose_bulk = _extract_islands_by_bbox(
        tb_obj, lambda mn, mx: mx.y > 6.50, "NoseTurretBulkhead", col_ext,
    )
    if nose_bulk is not None:
        _attach_to_parent_local(nose_bulk, hide_bomb)

    # 3. CRITICAL Spec 0103 fix: build complete exterior FN.20 quad-.303 tail turret!
    tail_bulk = _extract_islands_by_bbox(
        tb_obj, lambda mn, mx: mn.y < -7.50, "TailTurretBulkhead", col_ext,
    )
    _build_wellington_exterior_fn20_tail(col_ext, mats, tail_bulk)


def update_turrets_from_blend() -> None:
    """Update saved `wellington-bx.blend` with articulated FN.5 nose & new FN.20 tail turret,
    preserving the shipped airframe UVs & baked textures, and export `wellington-bx_lod0.glb`.
    """
    bpy.ops.wm.open_mainfile(filepath=OUT_BLEND)
    # Ensure external skin textures resolve to this workspace's TEX_DIR before export
    for img in bpy.data.images:
        if img.name.startswith("wellington_bx_"):
            cand = os.path.join(TEX_DIR, img.name)
            if os.path.exists(cand):
                img.filepath = cand
                img.reload()
    col_ext = bpy.data.collections.get("Exterior") or bpy.context.scene.collection
    fallback_mats = create_common_materials(TEX_DIR, "wellington_bx", load_airframe=False)
    mats = {
        "glass": bpy.data.materials.get("glass") or fallback_mats["glass"],
        "cockpit_dark": bpy.data.materials.get("cockpit_dark") or fallback_mats["cockpit_dark"],
        "metal_strut": bpy.data.materials.get("metal_strut") or fallback_mats["metal_strut"],
        "gun_metal": bpy.data.materials.get("gun_metal") or fallback_mats["gun_metal"],
    }
    if bpy.data.objects.get("ExteriorHideCap_tail") is None:
        articulate_exterior_turrets(col_ext, mats)
    close_skin()  # spec 0119: nothing see-through where the game culls back faces
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    export_aircraft_glb(OUT_GLB)
    tris = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(f"[wellington-bx] updated turrets from blend -> {OUT_GLB} ({tris} polys)")


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)

    # Rotate 180 deg Z (nose -Y -> +Y), level -8.0 deg about X, shift CoG to (0, 0, 0)
    rot_z = Matrix.Rotation(math.pi, 4, "Z")
    rot_x = Matrix.Rotation(math.radians(-8.0), 4, "X")
    base_xform = Matrix.Translation((0.0, 0.0, -2.55)) @ rot_x @ rot_z

    meshes = [o for o in list(bpy.data.objects) if o.type == "MESH"]
    by_name = {o.name: o for o in meshes}

    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(base_xform @ mw)
        o.data.update()
        o.data.materials.clear()
        set_smooth_shading(o)

    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    col_env = bpy.data.collections.new("TmpEnv")
    bpy.context.scene.collection.children.link(col_ext)
    bpy.context.scene.collection.children.link(col_cock)
    bpy.context.scene.collection.children.link(col_env)

    mats = create_common_materials(TEX_DIR, "wellington_bx", load_airframe=False)

    # Separate stray nacelle rings (|x| > 1.2) from Object_8/9/10 before joining fuselage!
    f8_body, f8_nac = split_wide_nacelle_rings(by_name["Object_8"], col_ext)
    f9_body, f9_nac = split_wide_nacelle_rings(by_name["Object_9"], col_ext)
    f10_body, f10_nac = split_wide_nacelle_rings(by_name["Object_10"], col_ext)
    for old_nm in ("Object_8", "Object_9", "Object_10"):
        bpy.data.objects.remove(by_name[old_nm], do_unlink=True)

    # 1. Fuselage: join & weld split shells, round slab sides into authentic Barnes Wallis
    #    deep-oval geodetic cross-section BEFORE building belly & decimating!
    fuse_all = join_objects([f8_body, f9_body, f10_body], "FuseAll", col_ext)
    weld_and_orient(fuse_all, dist=0.0025)
    fuse_prof = _build_fuselage_envelope_profile(fuse_all)
    round_fuselage_geodetic_oval(fuse_all, fuse_prof)
    fair_fuselage_side_profile(fuse_all)
    smooth_fin_top_arch(fuse_all)
    belly_skin = build_closed_belly_panel(fuse_all, col_ext, mats["airframe"])
    fuse_all = join_objects([fuse_all, belly_skin], "FuseAll", col_ext)
    weld_and_orient(fuse_all, dist=0.004)
    # Keep undecimated rounded fuselage+belly as pristine normal & fin-raycast envelope!
    fuse_env = duplicate_mesh(fuse_all, "FuseEnv", col_env)
    # Preserve smoothed convex fin top arch during decimation so check_fin_tip stays <= 2 mm across LOD0-2!
    bpy.context.view_layer.update()
    vg_fin_top = fuse_all.vertex_groups.new(name="KeepFinTop")
    mw_ft = fuse_all.matrix_world
    fin_top_idxs = [v.index for v in fuse_all.data.vertices if (mw_ft @ v.co).y < -7.05 and (mw_ft @ v.co).z > 3.30]
    if fin_top_idxs:
        vg_fin_top.add(fin_top_idxs, 1.0, "REPLACE")
    bpy.ops.object.select_all(action="DESELECT")
    fuse_all.select_set(True)
    bpy.context.view_layer.objects.active = fuse_all
    mod_fd = fuse_all.modifiers.new("Dec", "DECIMATE")
    mod_fd.ratio = 0.23
    mod_fd.vertex_group = "KeepFinTop"
    mod_fd.invert_vertex_group = True
    bpy.ops.object.modifier_apply(modifier=mod_fd.name)
    fuse_all.vertex_groups.clear()
    set_smooth_shading(fuse_all)
    # Strip internal horizontal fin-base floor sheet (z ~ 0.72..0.78 inside fin root) and
    # orient every fuselage/fin face strictly outward (fixes fin top cap & turret rim flips).
    bm_fo = bmesh.new()
    bm_fo.from_mesh(fuse_all.data)
    bm_fo.normal_update()
    fin_floor = [
        f for f in bm_fo.faces
        if abs(f.calc_center_median().x) < 0.17
        and f.calc_center_median().y < -5.80
        and 0.70 < f.calc_center_median().z < 0.80
        and abs(f.normal.z) > 0.88
    ]
    if fin_floor:
        bmesh.ops.delete(bm_fo, geom=fin_floor, context="FACES")
        orphan_fo = [v for v in bm_fo.verts if not v.link_faces]
        if orphan_fo:
            bmesh.ops.delete(bm_fo, geom=orphan_fo, context="VERTS")
    bm_fo.normal_update()
    for f in bm_fo.faces:
        c = f.calc_center_median()
        if c.z > 3.70 and c.y < -5.20 and abs(f.normal.z) > 0.5:
            # Flat top cap of vertical fin must point strictly upward (+Z)
            if f.normal.z < 0.0:
                f.normal_flip()
        elif c.z > 0.70 and c.y < -5.20:
            # Tall vertical fin walls: outward is +/-X
            if abs(c.x) > 0.01 and f.normal.x * c.x < 0.0:
                f.normal_flip()
        else:
            radial = Vector((c.x, 0.0, c.z + 0.45))
            if radial.length > 0.05 and f.normal.dot(radial) < -0.15:
                f.normal_flip()
    bm_fo.normal_update()
    bm_fo.to_mesh(fuse_all.data)
    bm_fo.free()
    fuse_all.data.update()

    f_front, fuse_mid_aft = bisect_split(
        fuse_all, "FuselageFront", "FuseMidAft", (0.0, 5.10, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    f_center, fuse_aft_all = bisect_split(
        fuse_mid_aft, "FuselageCenter", "FuseAftAll", (0.0, 1.50, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    bpy.data.objects.remove(fuse_all, do_unlink=True)
    bpy.data.objects.remove(fuse_mid_aft, do_unlink=True)

    # Split tall Fin (z >= 0.84 and y <= -5.20) cleanly from FuselageRear
    fin_upper, fuse_rear_low = bisect_split(
        fuse_aft_all, "FinCand", "FuseRearLow", (0.0, 0.0, 0.84), (0.0, 0.0, 1.0), col_ext, keep_normals_from=fuse_env
    )
    # Any faces in FinCand forward of y = -5.20 belong to FuselageRear dorsal spine
    rear_spine_hi, fin_obj = bisect_split(
        fin_upper, "RearSpineHi", "Fin", (0.0, -5.20, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=None
    )
    set_smooth_shading(fin_obj)
    f_rear = join_objects([fuse_rear_low, rear_spine_hi], "FuselageRear", col_ext)
    bpy.data.objects.remove(fuse_aft_all, do_unlink=True)
    bpy.data.objects.remove(fin_upper, do_unlink=True)

    rudder, fin_cove, rudder_axis, rudder_piv = rebuild_vertical_rudder(
        fin_obj, fuse_env, col_ext, mats["airframe"],
        z_bot=0.84, z_top=3.855, hinge_y_bot=-7.45, rake_deg=4.17, gap=0.007, n_span=24, n_chord=8,
    )
    fin_obj = join_objects([fin_obj, fin_cove], "Fin", col_ext)

    # 2. Wing + Tailplane: retract both drooped flap bays into exact uncut wing contour,
    #    strip ALL internal X-ribs & hinge walls, keep undecimated envelope for cuts & normals!
    wt_all = repair_stowed_wing_and_tailplane(by_name["Object_17"], by_name["Object_18"], col_ext, mats["airframe"])
    wt_env = duplicate_mesh(wt_all, "WingTailEnv", col_env)
    wing_env, tail_env = bisect_split(wt_env, "WingEnv", "TailEnv", (0.0, -3.50, 0.0), (0.0, 1.0, 0.0), col_env)
    bpy.data.objects.remove(wt_env, do_unlink=True)

    decimate(wt_all, 0.22)
    wing_main, stab = bisect_split(
        wt_all, "WingMain", "Tailplane", (0.0, -3.50, 0.0), (0.0, 1.0, 0.0), col_ext
    )
    bpy.data.objects.remove(wt_all, do_unlink=True)
    # Split L/R halves before swept bisection so left-side aft-swept cuts can never clip starboard skin!
    wing_r, wing_l = bisect_split(wing_main, "WingR", "WingL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    stab_r, stab_l = bisect_split(stab, "StabR", "StabL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    bpy.data.objects.remove(wing_main, do_unlink=True)
    bpy.data.objects.remove(stab, do_unlink=True)

    # 2a. Ailerons (Frise ailerons |x| = 7.74..12.30 m matching drawing/source split, fixed rounded tip!)
    # Exact hinge slope matches ProfileWellingtonBx.aileronLeft (0.9910, -0.0472, 0.1249)
    ail_hy_root, ail_hy_tip = 1.280, 1.825
    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1.0, 7.74, 12.30, ail_hy_root, ail_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=16, n_chord=8, te_fit_degree=None,
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1.0, 7.74, 12.30, ail_hy_root, ail_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=16, n_chord=8, te_fit_degree=None,
    )

    # 2b. Flaps (two-segment split around Hercules nacelles, stowed flush in wing, ONE straight axis!)
    flp_l, flp_coves_l, flp_axis_l, flp_piv_l = build_two_segment_flap(
        -1.0, "L", wing_l, wing_env, col_ext, mats["airframe"]
    )
    flp_r, flp_coves_r, flp_axis_r, flp_piv_r = build_two_segment_flap(
        +1.0, "R", wing_r, wing_env, col_ext, mats["airframe"]
    )

    # 2c. Elevators (|x| = 0.34..4.42 m, clearing tail turret sternpost & keeping rounded tailplane tips!)
    el_hy_root_l, el_hy_tip_l = chord_fraction_hinge([tail_env], -1.0, 0.34, 4.42, 0.60, y_probe=-7.4)
    el_hy_root_r, el_hy_tip_r = chord_fraction_hinge([tail_env], +1.0, 0.34, 4.42, 0.60, y_probe=-7.4)
    el_hy_root = 0.5 * (el_hy_root_l + el_hy_root_r)
    el_hy_tip = 0.5 * (el_hy_tip_l + el_hy_tip_r)
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.34, 4.42, el_hy_root, el_hy_tip,
        [stab_l], [tail_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=12, n_chord=8, te_fit_degree=None,
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.34, 4.42, el_hy_root, el_hy_tip,
        [stab_r], [tail_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=12, n_chord=8, te_fit_degree=None,
    )

    ail_l, ail_r = surf_ail_l.obj, surf_ail_r.obj
    elev_l, elev_r = surf_el_l.obj, surf_el_r.obj

    # Keep clean native smooth normals on rib-free thin wing/tailplane shells (blind nearest-point
    # DATA_TRANSFER across thin 8-10 cm airfoils copies lower-skin normals onto upper-skin vertices!)
    for s_obj in (wing_l, wing_r, stab_l, stab_r):
        set_smooth_shading(s_obj)

    # Clean up temporary envelopes
    for o in list(col_env.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_env)

    # Tuck control-surface coves (built from undecimated envelopes) cleanly inside the
    # decimated host wing/tailplane skins so downward-facing cove ceilings never poke above upper skin.
    def tuck_cove_inside_skin(cove: bpy.types.Object, host: bpy.types.Object, inset: float = 0.010) -> None:
        if cove is None or host is None or len(cove.data.vertices) == 0:
            return
        hv = [host.matrix_world @ v.co for v in host.data.vertices]
        hp = [list(p.vertices) for p in host.data.polygons]
        hbvh = BVHTree.FromPolygons(hv, hp)
        mw_c = cove.matrix_world
        mwi_c = mw_c.inverted()
        for v in cove.data.vertices:
            wp = mw_c @ v.co
            hi = lo = None
            for dy_probe in (0.0, 0.035, 0.08):
                hi = hbvh.ray_cast(Vector((wp.x, wp.y + dy_probe, wp.z + 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)[0]
                lo = hbvh.ray_cast(Vector((wp.x, wp.y + dy_probe, wp.z - 2.0)), Vector((0.0, 0.0, 1.0)), 4.0)[0]
                if hi is not None and lo is not None:
                    break
            if hi is not None and lo is not None and hi.z > lo.z + 2.0 * inset:
                new_z = max(lo.z + inset, min(hi.z - inset, wp.z))
                if new_z != wp.z:
                    wp.z = new_z
                    v.co = mwi_c @ wp
        cove.data.update()

    tuck_cove_inside_skin(surf_ail_l.cove, wing_l, inset=0.016)
    tuck_cove_inside_skin(surf_ail_r.cove, wing_r, inset=0.016)
    for fc in flp_coves_l:
        tuck_cove_inside_skin(fc, wing_l, inset=0.010)
    for fc in flp_coves_r:
        tuck_cove_inside_skin(fc, wing_r, inset=0.010)
    tuck_cove_inside_skin(surf_el_l.cove, stab_l, inset=0.008)
    tuck_cove_inside_skin(surf_el_r.cove, stab_r, inset=0.008)

    # Merge coves into their static hosts BEFORE tagging/joining
    wing_main = join_objects([wing_l, wing_r, surf_ail_l.cove, surf_ail_r.cove, *flp_coves_l, *flp_coves_r], "WingMain", col_ext)
    stab = join_objects([stab_l, stab_r, surf_el_l.cove, surf_el_r.cove], "Tailplane", col_ext)

    # 3. Nacelles & Bristol Hercules Cowlings — shorten aft tailcones flush with wing TE,
    #    weld top/side/bottom BEFORE decimation, tag `part_tag = 5` (SMOOTH SHEET METAL!)
    nacelles = join_objects(
        [by_name["Object_13"], by_name["Object_14"], by_name["Object_15"],
         by_name["Object_12"], by_name["Object_24"], f8_nac, f9_nac, f10_nac],
        "Nacelles", col_ext,
    )
    weld_and_orient(nacelles, dist=0.0025)
    shorten_nacelle_tails(nacelles, y_anchor=1.00, y_new_end=-0.26)
    decimate(nacelles, 0.24)
    set_smooth_shading(nacelles)
    decimate(by_name["Object_6"], 0.28)   # glazing

    # Keep fuselage-side cabin windows / frames glued flush to the rounded oval fuselage,
    # and shorten outboard Hercules nacelle exhaust pipes cleanly along with the nacelle tailcone!
    for side_obj in (by_name["Object_4"], by_name["Object_6"]):
        mw_s = side_obj.matrix_world
        mwi_s = mw_s.inverted()
        for v in side_obj.data.vertices:
            p = mw_s @ v.co
            if 0.55 < abs(p.x) < 0.94 and -1.80 < p.y < 4.60 and -0.45 < p.z < 0.45:
                p.x *= _fuselage_oval_x_scale(p, fuse_prof)
                v.co = mwi_s @ p
            elif side_obj is by_name["Object_4"] and 2.15 < abs(p.x) < 3.70 and p.y < 1.00 and -1.25 < p.z < 0.15:
                v.co = mwi_s @ _shorten_nacelle_point(p, y_old_end=-1.005, y_anchor=1.00, y_new_end=-0.26)
        side_obj.data.update()

    # Tag part_tag BEFORE joining nacelles into ExteriorStatic so vertex attributes survive join!
    set_tag_attribute(wing_main, 1)
    set_tag_attribute(stab, 2)
    set_tag_attribute(nacelles, 5)  # 5 = smooth aluminum sheet-metal cowlings & nacelles!
    set_tag_attribute(by_name["Object_20"], 5)
    set_tag_attribute(by_name["Object_22"], 5)
    ext_static = join_objects(
        [wing_main, stab, nacelles, by_name["Object_20"], by_name["Object_22"]],
        "ExteriorStatic", col_ext,
    )

    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ail_l, 1), (ail_r, 1), (flp_l, 1), (flp_r, 1),
        (elev_l, 2), (elev_r, 2), (rudder, 7), (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    # 4. Glass split: separate loose glazing islands first so pilot greenhouse is exact
    glz = by_name["Object_6"]
    bpy.ops.object.select_all(action="DESELECT")
    glz.select_set(True)
    bpy.context.view_layer.objects.active = glz
    bpy.ops.mesh.separate(type="LOOSE")
    glz_parts = [o for o in bpy.data.objects if o.name.startswith("Object_6")]
    pilot_glz_parts, turret_glz_parts = [], []
    for o in glz_parts:
        mn, mx = obj_bbox(o)
        if mx.y > 5.0 and mn.y < 7.0 and mx.z > 0.25:
            pilot_glz_parts.append(o)
        else:
            turret_glz_parts.append(o)
    pilot_glz = join_objects(pilot_glz_parts, "PilotGlazingAll", col_ext)
    turret_glass = join_objects(turret_glz_parts, "TurretGlass", col_ext)
    # Apply matching AP 1480A pilot greenhouse fairing to pilot canopy glass BEFORE BVH / frame split!
    for v in pilot_glz.data.vertices:
        wp = pilot_glz.matrix_world @ v.co
        dz_c = _canopy_profile_dz(wp.y, wp.z)
        if dz_c:
            wp.z += dz_c
            v.co = pilot_glz.matrix_world.inverted() @ wp
    pilot_glz.data.update()
    # Apply matching AP 1480A greenhouse fairing to Object_4 canopy frame bars so BVH proximity matches!
    for v in by_name["Object_4"].data.vertices:
        wp = by_name["Object_4"].matrix_world @ v.co
        if abs(wp.x) < 0.65 and 5.15 < wp.y < 6.75 and wp.z > 0.20:
            dz_c = _canopy_profile_dz(wp.y, wp.z)
            if dz_c:
                wp.z += dz_c
                v.co = by_name["Object_4"].matrix_world.inverted() @ wp
    by_name["Object_4"].data.update()

    # Build BVH of pilot canopy glass to distinguish exterior canopy frames from interior junk in Object_4!
    pg_verts = [pilot_glz.matrix_world @ v.co for v in pilot_glz.data.vertices]
    pg_polys = [list(p.vertices) for p in pilot_glz.data.polygons]
    pilot_glass_bvh = BVHTree.FromPolygons(pg_verts, pg_polys)

    # Split pilot glazing cleanly at Y = 6.26 into Canopy (front windscreen) & CanopyHoodGlass (aft greenhouse)
    canopy_glass, canopy_hood = bisect_split(
        pilot_glz, "Canopy", "CanopyHoodGlass", (0.0, 6.26, 0.0), (0.0, 1.0, 0.0), col_ext
    )
    bpy.data.objects.remove(pilot_glz, do_unlink=True)

    # 5. Object_4: extract props, circular main/tail wheels (+ alloy hubs), struts/forks,
    #    canopy frames (`WindscreenFrame`/`CanopyHoodFrame`), and strip low-poly interior junk!
    o4 = by_name["Object_4"]
    bpy.ops.object.select_all(action="DESELECT")
    o4.select_set(True)
    bpy.context.view_layer.objects.active = o4
    bpy.ops.mesh.separate(type="LOOSE")
    o4_parts = [o for o in bpy.data.objects if o.name.startswith("Object_4")]

    prop_l_parts, prop_r_parts = [], []
    tyre_l_parts, tyre_r_parts = [], []
    hub_l_parts, hub_r_parts = [], []
    tw_tyre_parts, tw_hub_parts, tw_fork_parts = [], [], []
    strut_l_parts, strut_r_parts = [], []
    ws_frame_parts, hood_frame_parts = [], []
    hw_parts = []
    stripped_interior = 0

    for o in o4_parts:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z

        # Twin Hercules propellers
        if c.y > 5.65 and 1.2 < abs(c.x) < 5.5 and mx.y < 6.80:
            (prop_l_parts if c.x < 0 else prop_r_parts).append(o)
            continue

        # Skip ALL static open bomb bay doors & bay sidewalls baked into reference display mesh
        # across the full 8.74 m bomb bay (y in [-2.50, +6.45], eliminating hanging fore/aft doors!).
        if abs(c.x) < 0.90 and -2.50 < c.y < 6.45 and mn.z < -1.38:
            bpy.data.objects.remove(o, do_unlink=True)
            continue

        # Skip source museum cutaway/inspection patch plastered across the fin/rudder root seam
        if abs(c.x) < 0.22 and -7.80 < c.y < -7.00 and 0.85 < c.z < 1.65:
            bpy.data.objects.remove(o, do_unlink=True)
            continue

        # Skip source museum circular ribbed waist cutaway hatch smudging rear 'Y' squadron code
        if 0.65 < abs(c.x) < 0.90 and -3.95 < c.y < -2.90 and -0.65 < c.z < 0.35:
            bpy.data.objects.remove(o, do_unlink=True)
            continue

        # Cockpit zone (Y = 5.20..6.78, |X| < 0.60, Z = -0.50..0.75):
        # separate exterior canopy frames vs low-poly interior junk!
        if abs(c.x) < 0.60 and 5.20 < c.y < 6.78 and mn.z > -0.50 and mx.z < 0.74:
            # Check distance of part vertices to pilot glass surface
            verts_list = list(o.data.vertices)
            step = max(1, len(verts_list) // 16)
            sample_vs = [o.matrix_world @ v.co for v in verts_list[::step]]
            dists = [pilot_glass_bvh.find_nearest(v)[3] for v in sample_vs]
            max_d = max(dists) if dists else 9.0
            mean_d = sum(dists) / len(dists) if dists else 9.0
            if mean_d < 0.045 and max_d < 0.085 and mn.z > 0.12:
                # Genuine exterior greenhouse mullion/bow frame bar!
                (ws_frame_parts if c.y >= 6.58 else hood_frame_parts).append(o)
            else:
                # Source low-poly seat / stick / panel junk inside cockpit — discard!
                bpy.data.objects.remove(o, do_unlink=True)
                stripped_interior += 1
            continue

        # Main undercarriage (tyre + concentric circular hub vs static struts)
        if 2.4 < abs(c.x) < 4.2 and 1.5 < c.y < 4.4 and mn.z < -1.6:
            is_left = c.x < 0
            # Main tyre: dy ~ 1.30, dz ~ 1.30, dx ~ 0.42
            if dy > 1.10 and dz > 1.10 and abs(dy - dz) < 0.05:
                (tyre_l_parts if is_left else tyre_r_parts).append(o)
            # Main circular alloy hub/rim: dy ~ 0.632, dz ~ 0.632, centered near (2.93, 3.055, -2.323)
            elif 0.55 < dy < 0.72 and 0.55 < dz < 0.72 and abs(dy - dz) < 0.03:
                (hub_l_parts if is_left else hub_r_parts).append(o)
            else:
                (strut_l_parts if is_left else strut_r_parts).append(o)
            continue

        # Tail undercarriage: strictly separate circular tyre & circular hub from static fork/axle!
        if abs(c.x) < 0.45 and -7.40 < c.y < -6.50 and mn.z < -0.80:
            # Circular tailwheel tyre: dy ~ 0.521, dz ~ 0.520, dx ~ 0.180
            if 0.45 < dy < 0.60 and 0.45 < dz < 0.60 and abs(dy - dz) < 0.03:
                tw_tyre_parts.append(o)
            # Circular tailwheel alloy hub: dy ~ 0.306, dz ~ 0.305
            elif 0.25 < dy < 0.36 and 0.25 < dz < 0.36 and abs(dy - dz) < 0.02:
                tw_hub_parts.append(o)
            else:
                tw_fork_parts.append(o)
            continue

        hw_parts.append(o)

    print(
        f"[wellington-bx] o4: propL={len(prop_l_parts)} propR={len(prop_r_parts)} "
        f"tyreL={len(tyre_l_parts)}+{len(hub_l_parts)}hub tyreR={len(tyre_r_parts)}+{len(hub_r_parts)}hub "
        f"strutL={len(strut_l_parts)} strutR={len(strut_r_parts)} "
        f"tw={len(tw_tyre_parts)}+{len(tw_hub_parts)}hub+{len(tw_fork_parts)}fork "
        f"wsFrm={len(ws_frame_parts)} hoodFrm={len(hood_frame_parts)} "
        f"stripped_cockpit_junk={stripped_interior} hw={len(hw_parts)}"
    )

    prop_l_mesh = join_objects(prop_l_parts, "PropBladesL", col_ext) if prop_l_parts else None
    prop_r_mesh = join_objects(prop_r_parts, "PropBladesR", col_ext) if prop_r_parts else None
    tyre_l_mesh = join_objects(tyre_l_parts, "TyreMeshL", col_ext) if tyre_l_parts else None
    tyre_r_mesh = join_objects(tyre_r_parts, "TyreMeshR", col_ext) if tyre_r_parts else None
    hub_l_mesh = join_objects(hub_l_parts, "HubMeshL", col_ext) if hub_l_parts else None
    hub_r_mesh = join_objects(hub_r_parts, "HubMeshR", col_ext) if hub_r_parts else None
    strut_l_mesh = join_objects(strut_l_parts, "StrutMeshL", col_ext) if strut_l_parts else None
    strut_r_mesh = join_objects(strut_r_parts, "StrutMeshR", col_ext) if strut_r_parts else None
    tw_tyre_mesh = join_objects(tw_tyre_parts, "TailWheelMesh", col_ext) if tw_tyre_parts else None
    tw_hub_mesh = join_objects(tw_hub_parts, "TailWheelHubMesh", col_ext) if tw_hub_parts else None
    tw_fork_mesh = join_objects(tw_fork_parts, "TailGearForkMesh", col_ext) if tw_fork_parts else None
    ws_frame_mesh = join_objects(ws_frame_parts, "WindscreenFrame", col_ext) if ws_frame_parts else None
    hood_frame_mesh = join_objects(hood_frame_parts, "CanopyHoodFrame", col_ext) if hood_frame_parts else None
    hw_mesh = join_objects(hw_parts, "ExteriorHardware", col_ext) if hw_parts else None

    # Keep wheels smooth (0.32), trim frame/hw to stay well under 60k LOD0 tri budget
    for m, r in (
        (prop_l_mesh, 0.22), (prop_r_mesh, 0.22),
        (tyre_l_mesh, 0.32), (tyre_r_mesh, 0.32), (tw_tyre_mesh, 0.32),
        (ws_frame_mesh, 0.45), (hood_frame_mesh, 0.45),
        (hw_mesh, 0.18),
    ):
        if m is not None:
            decimate(m, r)

    # 6. Pack shared UV atlas, bake buffers + Cycles AO, synthesize Bomber Command Night PBR skin
    painted = [f_front, f_center, f_rear, ext_static, fin_obj, ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder]
    pack_shared_uv_atlas(painted, margin=0.004)
    bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "wellington_bx", size=2048, ao_size=1024, ao_samples=24)
    subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
    mats = create_common_materials(TEX_DIR, "wellington_bx", load_airframe=True)

    for o in painted:
        apply_material(o, mats["airframe"])
    apply_material(canopy_glass, mats["glass"])
    apply_material(canopy_hood, mats["glass"])
    apply_material(turret_glass, mats["glass"])
    if ws_frame_mesh:
        apply_material(ws_frame_mesh, mats["cockpit_dark"])
    if hood_frame_mesh:
        apply_material(hood_frame_mesh, mats["cockpit_dark"])
    if hw_mesh:
        apply_material(hw_mesh, mats["hot_steel"])
    for o in (prop_l_mesh, prop_r_mesh):
        if o:
            apply_material(o, mats["prop_blade"])
    for o in (tyre_l_mesh, tyre_r_mesh, tw_tyre_mesh):
        if o:
            apply_material(o, mats["tyre"])
    for o in (hub_l_mesh, hub_r_mesh, tw_hub_mesh):
        if o:
            apply_material(o, mats["metal_hub"])
    for o in (strut_l_mesh, strut_r_mesh, tw_fork_mesh):
        if o:
            apply_material(o, mats["metal_strut"])

    # 7. Twin propeller hierarchies aligned cleanly to symmetric Hercules nacelle centerlines
    prop_y = 0.5 * (obj_center(prop_l_mesh).y + obj_center(prop_r_mesh).y) if (prop_l_mesh and prop_r_mesh) else 5.75
    prop_z = 0.5 * (obj_center(prop_l_mesh).z + obj_center(prop_r_mesh).z) if (prop_l_mesh and prop_r_mesh) else -0.37
    for side, pmesh, sx in (("L", prop_l_mesh, -2.93), ("R", prop_r_mesh, 2.93)):
        piv = Vector((sx, prop_y, prop_z))
        emp = empty_node(f"Propeller{side}", piv, col_ext)
        if pmesh:
            pmesh.name = f"PropellerBlades{side}"
            repivot_and_parent(pmesh, piv, emp)

    # Note: Control surfaces (AileronL/R, FlapL/R, ElevatorL/R, Rudder) ALREADY have their exact
    # origins placed directly on their fitted straight hinge axes by rebuild_trailing_surface /
    # rebuild_vertical_rudder — NEVER overwrite their pivots with bounding-box mx.y!

    # 8. Canopy hood hierarchy (with POPULATED CanopyHoodFrame & WindscreenFrame!)
    hood_piv = obj_center(canopy_hood) if len(canopy_hood.data.vertices) else Vector((0.0, 5.85, 0.50))
    ch = empty_node("CanopyHood", hood_piv, col_ext)
    if hood_frame_mesh:
        repivot_and_parent(hood_frame_mesh, hood_piv, ch)
    else:
        empty_node("CanopyHoodFrame", hood_piv, col_ext, parent=ch)
    repivot_and_parent(canopy_hood, hood_piv, ch)
    if not ws_frame_mesh:
        empty_node("WindscreenFrame", (0.0, 6.45, 0.45), col_ext)

    # 9. Landing gear hierarchies (circular tyres + hubs spinning concentrically; forks/struts static!)
    wheel_report = {}
    for side, tyre, hub, strut, sx in (
        ("L", tyre_l_mesh, hub_l_mesh, strut_l_mesh, -2.93),
        ("R", tyre_r_mesh, hub_r_mesh, strut_r_mesh, 2.93),
    ):
        wh_piv = obj_center(tyre) if tyre else Vector((sx, 3.055, -2.323))
        top_piv = Vector((wh_piv.x, wh_piv.y, -0.35))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        mg = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=mg)
        pi = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=ol)
        wh = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=pi)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wh)
        if strut:
            repivot_and_parent(strut, top_piv, mg)
        if tyre:
            mn, mx = obj_bbox(tyre)
            wheel_report[f"main_{side}"] = {
                "center_B": [round(v, 4) for v in wh_piv],
                "ry": round(0.5 * (mx.y - mn.y), 4),
                "rz": round(0.5 * (mx.z - mn.z), 4),
            }
            repivot_and_parent(tyre, wh_piv, th)
        if hub:
            repivot_and_parent(hub, wh_piv, th)

    tw_piv = obj_center(tw_tyre_mesh) if tw_tyre_mesh else Vector((0.0, -6.979, -1.278))
    tw_top = Vector((0.0, -6.72, -0.88))
    twa = empty_node("GearAssemblyTail", tw_top, col_ext)
    twm = empty_node("GearTail", tw_top, col_ext, parent=twa)
    tww = empty_node("GearWheelTail", tw_piv, col_ext, parent=twm)
    twh = empty_node("GearTyreHubTail", tw_piv, col_ext, parent=tww)
    if tw_fork_mesh:
        repivot_and_parent(tw_fork_mesh, tw_top, twm)
    if tw_tyre_mesh:
        mn, mx = obj_bbox(tw_tyre_mesh)
        wheel_report["tail"] = {
            "center_B": [round(v, 4) for v in tw_piv],
            "ry": round(0.5 * (mx.y - mn.y), 4),
            "rz": round(0.5 * (mx.z - mn.z), 4),
        }
        repivot_and_parent(tw_tyre_mesh, tw_piv, twh)
    if tw_hub_mesh:
        repivot_and_parent(tw_hub_mesh, tw_piv, twh)

    # 10. Dark matte hull-conforming elliptical interior bulkheads recessed strictly inside the
    #     fuselage envelope (zero protrusion past FuselageFront/FuselageRear, >=15 cm outside
    #     cockpit intrusion_box) so open sternpost / transparent glazing never show hollow backfaces.
    hull_verts: list[Vector] = []
    hull_polys: list[list[int]] = []
    for fo in (f_front, f_center, f_rear):
        base_i = len(hull_verts)
        mw_f = fo.matrix_world
        hull_verts.extend(mw_f @ v.co for v in fo.data.vertices)
        hull_polys.extend([vi + base_i for vi in p.vertices] for p in fo.data.polygons)
    hull_bvh = BVHTree.FromPolygons(hull_verts, hull_polys)

    tb_bm = bmesh.new()
    n_seg = 24
    for y_ctr, z_ctr, inset_scale, half_thick, z_lo_cap, z_hi_cap in (
        (5.05, -0.35, 0.90, 0.025, -1.60, 0.56),   # Aft cockpit bulkhead (15 cm aft of intrusion_box y=5.20)
        (7.45, -0.55, 0.88, 0.025, -1.35, 0.06),   # Frazer-Nash FN.5 nose turret aft bulkhead
        (-8.54, -0.02, 0.96, 0.025, -0.75, 0.78),  # Recessed elliptical tail-turret bay bulkhead (8 cm fwd of y=-8.62 lip)
    ):
        ring_pts: list[tuple[float, float]] = []
        origin = Vector((0.0, y_ctr, z_ctr))
        for k in range(n_seg):
            ang = math.tau * k / n_seg
            d = Vector((math.cos(ang), 0.0, math.sin(ang)))
            hit = hull_bvh.ray_cast(origin, d, 2.5)[0]
            if hit is None:
                # Fallback radial probe inward from outside
                hit = hull_bvh.ray_cast(origin + d * 2.5, -d, 2.5)[0]
            r = min((hit - origin).length if hit is not None else 0.40, 1.25) * inset_scale
            px = d.x * r
            pz = max(z_lo_cap, min(z_hi_cap, z_ctr + d.z * r))
            ring_pts.append((px, pz))
        fwd_v = [tb_bm.verts.new((px, y_ctr + half_thick, pz)) for px, pz in ring_pts]
        aft_v = [tb_bm.verts.new((px, y_ctr - half_thick, pz)) for px, pz in ring_pts]
        tb_bm.faces.new(fwd_v)
        tb_bm.faces.new(list(reversed(aft_v)))
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            tb_bm.faces.new((fwd_v[k], fwd_v[kn], aft_v[kn], aft_v[k]))
    bmesh.ops.recalc_face_normals(tb_bm, faces=tb_bm.faces)
    tb_me = bpy.data.meshes.new("TurretBulkheads")
    tb_bm.to_mesh(tb_me)
    tb_bm.free()
    uv_layer = tb_me.uv_layers.new(name="UVMap")
    for poly in tb_me.polygons:
        for li in poly.loop_indices:
            co = tb_me.vertices[tb_me.loops[li].vertex_index].co
            uv_layer.data[li].uv = (co.x * 0.5 + 0.5, co.z * 0.5 + 0.5)
    tb_me.update()
    tb_mat = bpy.data.materials.new("turret_bay")
    tb_mat.use_nodes = True
    bsdf = tb_mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (0.012, 0.012, 0.014, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.96
        bsdf.inputs["Metallic"].default_value = 0.0
    tb_obj = bpy.data.objects.new("TurretBulkheads", tb_me)
    col_ext.objects.link(tb_obj)
    apply_material(tb_obj, tb_mat)

    # 10b. Articulated exterior FN.5 nose turret, chin bombardier hide cap, and FN.20 quad tail turret
    articulate_exterior_turrets(col_ext, mats)

    # 11. Cockpit & contract stubs (placed cleanly inside cockpit well)
    empty_node("CockpitInterior", (0.0, 5.92, 0.45), col_cock)
    empty_node("CockpitStatic", (0.0, 5.92, 0.45), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 2.0, 0.1), col_ext)
    add_fallback_floor(col_cock, mats, center=(0.0, 5.92, -0.46), size=(0.80, 0.90, 0.03))
    add_needle_stubs(col_cock, mats, origin=(0.0, 6.40, 0.18))

    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    close_skin()  # spec 0119: nothing see-through where the game culls back faces
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    export_aircraft_glb(OUT_GLB)

    kinematics_summary = {
        "AileronL": {"godot_axis": godot_axis(surf_ail_l.axis), "pivot_B": [round(v, 4) for v in surf_ail_l.pivot]},
        "AileronR": {"godot_axis": godot_axis(surf_ail_r.axis), "pivot_B": [round(v, 4) for v in surf_ail_r.pivot]},
        "FlapL": {"godot_axis": godot_axis(flp_axis_l), "pivot_B": [round(v, 4) for v in flp_piv_l]},
        "FlapR": {"godot_axis": godot_axis(flp_axis_r), "pivot_B": [round(v, 4) for v in flp_piv_r]},
        "ElevatorL": {"godot_axis": godot_axis(surf_el_l.axis), "pivot_B": [round(v, 4) for v in surf_el_l.pivot]},
        "ElevatorR": {"godot_axis": godot_axis(surf_el_r.axis), "pivot_B": [round(v, 4) for v in surf_el_r.pivot]},
        "Rudder": {"godot_axis": godot_axis(rudder_axis), "pivot_B": [round(v, 4) for v in rudder_piv]},
        "wheels": wheel_report,
    }
    print("[wellington-bx] KINEMATICS=" + json.dumps(kinematics_summary))

    mn_all = Vector((1e9, 1e9, 1e9))
    mx_all = Vector((-1e9, -1e9, -1e9))
    for o in bpy.data.objects:
        if o.type == "MESH" and len(o.data.vertices) > 0:
            mn, mx = obj_bbox(o)
            for i in range(3):
                mn_all[i] = min(mn_all[i], mn[i])
                mx_all[i] = max(mx_all[i], mx[i])
    tris = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(
        f"[wellington-bx] tris={tris} min={tuple(round(x, 3) for x in mn_all)} "
        f"max={tuple(round(x, 3) for x in mx_all)} "
        f"size={tuple(round(mx_all[i] - mn_all[i], 3) for i in range(3))}"
    )


if __name__ == "__main__":
    cli_args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--update-turrets-from-blend" in cli_args:
        update_turrets_from_blend()
    else:
        main()
