"""Yak-9D refine stage: corrections Y9-1..Y9-6 of spec 0119 on the frozen base scene.

    flock /tmp/iron-skies-blender.lock blender -b --python tools/blender/refine_yak9.py [-- --fast --shots ...]

Original Iron Skies artwork (Protected, ADR-0015) on CC BY 4.0 base geometry by Starpovich.
"""

from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vvs_refine import *  # noqa: E402,F403
from gear_doors import (  # noqa: E402
    Fold, fit_error, main_doors, near, rim_lid, skin_over, skin_tree, well_rows)
from refine_yak1 import drop_islands, empty_at, move_origin, pchip, split_off  # noqa: E402
from build_yak9 import (  # noqa: E402
    CANOPY_ARMOUR_BOT_X, CANOPY_ARMOUR_BOT_Z, CANOPY_ARMOUR_TOP_X, CANOPY_ARMOUR_TOP_Z, CANOPY_SILL_Z_MID,
    CANOPY_WS_BOW_Y, CANOPY_WS_FOOT_Y, canopy_arch_points,
)
from yak9_canopy_shape import rear_armour_corners, rear_foot_curve, rear_rings, rear_section  # noqa: E402
from yak9_exterior_detail import (  # noqa: E402
    aerial_mast_single_wire,
    cooler_cores_and_intakes,
    exhausts_1221_tucked,
    propeller_all_black,
    rear_bay_authentic,
    round_hstab_tips,
    rudder_heel_and_tail_lamp,
    seal_spinner_collar,
    slender_pitot_and_lenses,
    smooth_cowl_flank_pocket,
    spinner_aperture_and_guns,
    tighten_control_end_gaps,
)

FUSELAGE = ("FuselageFront", "FuselageCenter", "FuselageRear")


# --- small helpers --------------------------------------------------------------------------------

def bvh_of(*names: str) -> BVHTree:
    verts, polys = [], []
    for name in names:
        o = obj(name)
        base = len(verts)
        verts += [o.matrix_world @ v.co for v in o.data.vertices]
        polys += [[base + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(verts, polys)


def replace_mesh(name: str, bm: bmesh.types.BMesh, mat: str, tag: int | None, smooth_deg: float = 35.0) -> None:
    """New world-space shape under an existing contract node."""
    o = obj(name)
    tmp = new_object(name + "_new", bm, mat, tag=tag, smooth_deg=smooth_deg)
    tmp.data.transform(o.matrix_world.inverted())
    o.data = tmp.data
    bpy.data.objects.remove(tmp)


def merge_into(name: str, parts: list[bpy.types.Object]) -> None:
    """Join new parts into an existing object, which keeps its name, parent and origin."""
    target = obj(name)
    with bpy.context.temp_override(active_object=target, object=target, selected_objects=[target, *parts],
                                   selected_editable_objects=[target, *parts]):
        bpy.ops.object.join()


def add_strip(bm: bmesh.types.BMesh, left: list[Vector], right: list[Vector], centre: Vector,
              out: float, inn: float) -> None:
    """Flat bar between two edge lines: ``out`` proud of them (away from ``centre``), ``inn`` below."""
    rings = []
    for i, (a, b) in enumerate(zip(left, right)):
        j, k = max(i - 1, 0), min(i + 1, len(left) - 1)
        along = (left[k] + right[k]) - (left[j] + right[j])
        n = along.cross(b - a).normalized()
        if n.dot((a + b) / 2 - centre) < 0:
            n = -n
        rings.append([a + n * out, b + n * out, b - n * inn, a - n * inn])
    add_loft(bm, rings)


def smoothstep(a: float, b: float, v: float) -> float:
    t = max(0.0, min(1.0, (v - a) / (b - a)))
    return t * t * (3 - 2 * t)


def cut_polygon(bm: bmesh.types.BMesh, poly: list[tuple[float, float]], axes: tuple[int, int],
                near) -> int:
    """Remove the skin inside a convex polygon in the plane of ``axes``; ``near`` picks the faces to cut."""
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    planes = []
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        n = [0.0, 0.0, 0.0]
        n[axes[0]], n[axes[1]] = by - ay, ax - bx
        co = [0.0, 0.0, 0.0]
        co[axes[0]], co[axes[1]] = ax, ay
        n, co = Vector(n).normalized(), Vector(co)
        mid = [0.0, 0.0, 0.0]
        mid[axes[0]], mid[axes[1]] = cx, cy
        if (Vector(mid) - co).dot(n) > 0:
            n = -n
        planes.append((co, n))
    for co, n in planes:
        faces = [f for f in bm.faces if near(f) and all((f.calc_center_median() - c).dot(m) < 0.12 for c, m in planes)]
        geom = list({v for f in faces for v in f.verts}) + list({e for f in faces for e in f.edges}) + faces
        bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=co, plane_no=n)
    drop = [f for f in bm.faces if near(f) and all((f.calc_center_median() - c).dot(n) < 0 for c, n in planes)]
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    return len(drop)


# --- spec 0140: side profile & fuselage depth/width/tail crown ------------------------------------

# Exact straight rudder hinge line matching FleetExteriorKinematicsModel.Wave3.cs ProfileYak9
# rudderLeftOrSingle = H(0.0, 0.9917, -0.1284) -> dy/dz = +0.12947 through pivot (0, -4.719, 0.636).
Y9_RUDDER_PIVOT_Y, Y9_RUDDER_PIVOT_Z, Y9_RUDDER_SLOPE = -4.719, 0.636, 0.1284 / 0.9917
Y9_RAD_DZ = pchip([(-1.33, 0.0), (-1.16, -0.072), (-0.90, -0.095), (-0.65, -0.095),
                   (-0.36, -0.082), (-0.10, -0.068), (0.12, -0.022), (0.25, 0.0)])
Y9_REAR_TOP_DZ = pchip([(-3.40, 0.0), (-3.10, 0.025), (-2.45, 0.048), (-1.75, 0.052),
                        (-1.50, 0.033), (-1.36, 0.0)])
Y9_REAR_BOT_DZ = pchip([(-4.82, -0.028), (-4.68, -0.030), (-4.20, -0.045), (-3.55, -0.036),
                        (-2.55, -0.042), (-1.75, -0.026), (-1.36, 0.0)])
Y9_REAR_X_SCALE = pchip([(-3.40, 1.0), (-3.05, 1.06), (-2.50, 1.148), (-1.85, 1.09), (-1.36, 1.0)])


def _yak9_hinge_y(z: float) -> float:
    return Y9_RUDDER_PIVOT_Y + Y9_RUDDER_SLOPE * (z - Y9_RUDDER_PIVOT_Z)


def reshape_profile() -> None:
    """Spec 0140 corrections from calibrated OKB Museum Moscow Yak-9 broadside & FM 30-30 planform:
    deeper chin oil cooler and ventral radiator bath, fuller rear fuselage depth/width, taller rounded fin crown.
    All fuselage seams (y=+0.275, y=-1.345), canopy, main wheel wells (y<=1.10) and rudder hinge line stay intact.
    """
    def chin_dz(p: Vector) -> float:
        if abs(p.x) > 0.36 or p.z > -0.34 or not (1.12 < p.y < 2.34):
            return 0.0
        wy = smoothstep(1.12, 1.42, p.y) * (1.0 - smoothstep(2.12, 2.34, p.y))
        wz = smoothstep(0.34, 0.54, -p.z)
        wx = 1.0 - smoothstep(0.24, 0.36, abs(p.x))
        return -0.062 * wy * wz * wx

    def rad_dz(p: Vector) -> float:
        if abs(p.x) > 0.44 or p.z > -0.56 or not (-1.33 < p.y < 0.25):
            return 0.0
        wz = smoothstep(0.56, 0.72, -p.z)
        wx = 1.0 - smoothstep(0.32, 0.44, abs(p.x))
        return Y9_RAD_DZ(p.y) * wz * wx

    with world_bmesh(obj("FuselageFront")) as bm:
        for v in bm.verts:
            v.co.z += chin_dz(v.co)

    with world_bmesh(obj("FuselageCenter")) as bm:
        for v in bm.verts:
            v.co.z += rad_dz(v.co)

    # Move RadiatorFlap and its hinge origin cleanly with the deepened radiator bath.
    flap = obj("RadiatorFlap")
    flap_pivot = flap.matrix_world.translation.copy()
    flap_dz = Y9_RAD_DZ(flap_pivot.y)
    with world_bmesh(flap) as bm:
        for v in bm.verts:
            v.co.z += Y9_RAD_DZ(v.co.y) * smoothstep(0.56, 0.70, -v.co.z)
    move_origin("RadiatorFlap", Vector((flap_pivot.x, flap_pivot.y, flap_pivot.z + flap_dz)))

    # Shift internal chin oil-cooler & radiator matrix hardware inside ExteriorHardware to follow ducts.
    with world_bmesh(obj("ExteriorHardware")) as bm:
        for v in bm.verts:
            dz_c = chin_dz(v.co)
            dz_r = rad_dz(v.co)
            if dz_c != 0.0:
                v.co.z += dz_c
            elif dz_r != 0.0:
                v.co.z += dz_r

    # Rear fuselage depth (dorsal spine behind rear glazing + rear belly) & half-width.
    # Also move the paired rear-fuselage side fairing patches in ExteriorStatic (y in [-4.35, -3.38], z < 0.18)
    # in lockstep with the belly warp so the fuselage/fairing seam stays 100% watertight.
    def rear_bot_dz(p: Vector) -> float:
        return Y9_REAR_BOT_DZ(p.y) * smoothstep(-0.08, 0.20, -p.z)

    with world_bmesh(obj("FuselageRear")) as bm:
        for v in bm.verts:
            p = v.co
            if p.y >= -1.35:
                continue
            sx = Y9_REAR_X_SCALE(p.y)
            dz_top = Y9_REAR_TOP_DZ(p.y) * smoothstep(0.10, 0.45, p.z)
            v.co = Vector((p.x * sx, p.y, p.z + dz_top + rear_bot_dz(p)))

    with world_bmesh(obj("ExteriorStatic")) as bm:
        for v in bm.verts:
            p = v.co
            if -4.40 < p.y < -3.35 and 0.132 < abs(p.x) < 0.26 and p.z < 0.18:
                v.co.z += rear_bot_dz(p)

    # Fin + Rudder crown along the exact straight rudder hinge line (zero gap/bind, zero kinematics change).
    def tail_warp(p: Vector) -> Vector:
        dz = 0.056 * smoothstep(0.88, 1.48, p.z)
        z1 = p.z + dz
        yh0, yh1 = _yak9_hinge_y(p.z), _yak9_hinge_y(z1)
        d = p.y - yh0
        if d >= 0.0:
            # Smoothly round overly blocky upper fin LE into authentic Yakovlev crown
            scale = 1.0 - 0.08 * smoothstep(0.80, 1.24, p.z) - 0.14 * smoothstep(1.24, 1.50, p.z)
        else:
            scale = 1.0 - 0.25 * smoothstep(1.06, 1.46, p.z)
        return Vector((p.x, yh1 + d * scale, z1))

    for name in ("Fin", "Rudder"):
        with world_bmesh(obj(name)) as bm:
            for v in bm.verts:
                v.co = tail_warp(v.co)
    print("[yak9] spec 0140 profile reshape applied (chin, radiator, rear fuselage, fin/rudder crown)")


# --- Y9-1 -----------------------------------------------------------------------------------------

def aerial_mast() -> None:
    """Y9-1: upright mast right behind the glazing, wires to the fin top and to the fin leading edge."""
    def old(f: bmesh.types.BMFace) -> bool:
        c = f.calc_center_median()
        return -3.10 < c.y < -2.60 and abs(c.x) < 0.05 and c.z > 0.565
    n = delete_faces(obj("ExteriorStatic"), old)

    deck, fin = bvh_of("FuselageRear", "FuselageCenter"), bvh_of("Fin")
    y0 = -1.425
    z0 = deck.ray_cast(Vector((0, y0, 1.5)), Vector((0, 0, -1)))[0].z
    top = Vector((0, y0 + 0.012, z0 + 0.675))

    def section(z: float, chord: float, thick: float, y: float) -> list[tuple[float, float, float]]:
        return [(thick / 2 * math.sin(t), y + chord / 2 * math.cos(t), z) for t in (math.tau * i / 12 for i in range(12))]
    bm = bmesh.new()
    add_loft(bm, [section(z0 - 0.02, .074, .052, y0), section(z0 + .006, .070, .048, y0), section(z0 + .030, .044, .027, y0),
                  section(z0 + .20, .038, .022, y0 + .003), section(top.z, .020, .013, top.y)])
    mast = new_object("AerialMast", bm, "airframe", tag=7, smooth_deg=50)
    merge_into("ExteriorStatic", [mast])

    fin_top = fin.ray_cast(Vector((0, -4.50, 2.0)), Vector((0, 0, -1)))[0]
    fin_le = fin.ray_cast(Vector((0, -2.0, 1.36)), Vector((0, -1, 0)))[0]
    bm = bmesh.new()
    post = fin_top + Vector((0, 0, .075))
    add_tube(bm, [fin_top - Vector((0, 0, .02)), post], [.008, .005], 8)
    a = top - Vector((0, .008, .012))
    for end, bead in ((post - Vector((0, 0, .006)), .30), (fin_le - Vector((0, .01, 0)), .16)):
        d = (end - a).normalized()
        sag = [a.lerp(end, t) - Vector((0, 0, .03 * 4 * t * (1 - t))) for t in (0, .25, .5, .75, 1)]
        add_tube(bm, sag, .0024, 5)
        b = end - d * bead
        rot = d.to_track_quat("Z", "Y").to_matrix()
        add_ball(bm, b, (.0085, .0085, .019), 8, 6, rot)
    merge_into("ExteriorHardware", [new_object("AerialWire", bm, "dark", smooth_deg=60)])
    print(f"[yak9] Y9-1 mast y {y0} z {z0:.3f}..{top.z:.3f}, {n} old faces removed")


# --- Y9-2 -----------------------------------------------------------------------------------------

def quarter_pane(sign: float, th: float, tv: float) -> Vector:
    """Curved side pane of the windscreen, as in ``build_yak9.build_yak9_canopy``."""
    sx = sign * (CANOPY_ARMOUR_BOT_X + (0.342 - CANOPY_ARMOUR_BOT_X) * th ** 0.70)
    sy = CANOPY_WS_FOOT_Y + (CANOPY_WS_BOW_Y - CANOPY_WS_FOOT_Y) * th
    sz = CANOPY_ARMOUR_BOT_Z + (CANOPY_SILL_Z_MID - CANOPY_ARMOUR_BOT_Z) * th ** 0.85
    tx = sign * CANOPY_ARMOUR_TOP_X
    return Vector((sx + (tx - sx) * tv ** 1.25 + sign * math.sin(math.pi * tv) * 0.024 * th,
                   sy + (CANOPY_WS_BOW_Y - sy) * tv, sz + (CANOPY_ARMOUR_TOP_Z - sz) * tv))


def up_section(sec: list[Vector], side: int, dist: float) -> Vector:
    """Point ``dist`` along the glass from its foot (side -1 port, +1 starboard)."""
    pts = sec if side < 0 else sec[::-1]
    for a, b in zip(pts, pts[1:]):
        step = (b - a).length
        if dist <= step:
            return a.lerp(b, dist / max(step, 1e-9))
        dist -= step
    return pts[-1]


def windscreen_frame() -> None:
    """Y9-2: flat strips on the windscreen edges instead of 26 mm tubes."""
    ref = Vector((0, -0.40, 0.42))
    bl, br = (Vector((s * CANOPY_ARMOUR_BOT_X, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z)) for s in (-1, 1))
    tl, tr = (Vector((s * CANOPY_ARMOUR_TOP_X, CANOPY_WS_BOW_Y, CANOPY_ARMOUR_TOP_Z)) for s in (-1, 1))
    up = (tl + tr - bl - br).normalized()
    bm = bmesh.new()
    add_strip(bm, [bl - up * .010, br - up * .010], [bl + up * .020, br + up * .020], ref, .004, .008)
    add_strip(bm, [tl - up * .024, tr - up * .024], [tl + up * .002, tr + up * .002], ref, .004, .008)
    for s, b, t in ((-1, bl, tl), (1, br, tr)):
        inward = Vector((-s * .015, 0, 0))
        tvs = [i / 6 for i in range(7)]
        flat = [b.lerp(t, v) + inward for v in tvs]
        side = [quarter_pane(s, .10, v) for v in tvs]
        edge = [b.lerp(t, v) for v in tvs]
        side = [e + (q - e).normalized() * min(.015, (q - e).length) for e, q in zip(edge, side)]
        add_strip(bm, flat, edge, ref, .005, .008)
        add_strip(bm, edge, side, ref, .005, .008)
        bow = [quarter_pane(s, 1.0, v) for v in tvs]
        fwd = [quarter_pane(s, .70, v) for v in tvs]
        fwd = [a + (q - a).normalized() * min(.022, (q - a).length) for a, q in zip(bow, fwd)]
        add_strip(bm, bow, fwd, ref, .005, .008)
        ths = [i / 8 for i in range(9)]
        low = [quarter_pane(s, h, 0) + Vector((s * .004, 0, -.014)) for h in ths]
        high = [quarter_pane(s, h, .075) for h in ths]
        add_strip(bm, low, high, ref, .004, .008)
    replace_mesh("WindscreenFrame", bm, "airframe", 4)


def hood_frame() -> None:
    """Y9-2: the hood keeps its two end bows and sill strips; the longitudinal stringers go."""
    bm = bmesh.new()

    def arch(y0: float, y1: float) -> None:
        a, b = canopy_arch_points(y0, 27), canopy_arch_points(y1, 27)
        add_strip(bm, a, b, Vector((0, (y0 + y1) / 2, .55)), .0045, .004)
    arch(-0.041, -0.078)
    arch(-0.664, -0.700)
    ys = [-0.041 - i * (0.659 / 12) for i in range(13)]
    for s in (-1, 1):
        low, high = [], []
        for y in ys:
            sec = canopy_arch_points(y, 27)
            low.append(up_section(sec, s, 0) + Vector((s * .002, 0, -.022)))
            high.append(up_section(sec, s, .032))
        c = [Vector((0, y, .55)) for y in ys]
        rings = []
        for a, b, m in zip(low, high, c):
            n = Vector((0, 1, 0)).cross(b - a).normalized()
            n = n if n.dot((a + b) / 2 - m) > 0 else -n
            rings.append([a + n * .0045, b + n * .0045, b - n * .004, a - n * .004])
        add_loft(bm, rings)
        # rounded inner corners of the clear pane
        for y_edge, dy in ((-0.078, -1), (-0.664, 1)):
            r = .055
            corner_y, corner_d = y_edge, .032
            arc = [(corner_y + dy * r * (1 - math.sin(t)), corner_d + r * (1 - math.cos(t)))
                   for t in (math.pi / 2 * i / 6 for i in range(7))]

            def at(y: float, d: float, off: float) -> Vector:
                p = up_section(canopy_arch_points(y, 27), s, d)
                q = up_section(canopy_arch_points(y, 27), s, d + .004)
                n = Vector((0, 1, 0)).cross(q - p).normalized()
                n = n if n.x * s > 0 else -n
                return p + n * off
            ring = [(corner_y, corner_d), *arc]
            for off in (.0045, -.004):
                f = bm.faces.new([bm.verts.new(at(y, d, off)) for y, d in ring])
                f.normal_update()
                if f.normal.x * s * off < 0:
                    f.normal_flip()
    replace_mesh("CanopyHoodFrame", bm, "airframe", 4)


def rear_glazing() -> None:
    """Y9-2: one clear rear pane with a U-shaped end, only a collar round its foot (yak9d-1, -4, -6, -8)."""
    skin = bvh_of("FuselageCenter", "FuselageRear")
    rings = rear_rings(23)
    end = rear_foot_curve()[len(rear_foot_curve()) // 2]
    bm = bmesh.new()
    vs = [[bm.verts.new(p) for p in ring] for ring in rings]
    for a, b in zip(vs, vs[1:]):
        for i in range(len(a) - 1):
            bm.faces.new((a[i], a[i + 1], b[i + 1], b[i]))
    tip = bm.verts.new(end)
    for i in range(len(vs[-1]) - 1):
        bm.faces.new((vs[-1][i], vs[-1][i + 1], tip))
    bm.normal_update()
    up = sum(f.normal.z * f.calc_area() for f in bm.faces)
    if up < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    glass = BVHTree.FromBMesh(bm)
    replace_mesh("RearCanopyGlass", bm, "glass", None, 180.0)

    bm = bmesh.new()
    a, b = rear_section(-0.679, 27), rear_section(-0.702, 27)
    add_strip(bm, a, b, Vector((0, -0.69, .55)), .002, .006)
    foot = rear_foot_curve()
    loop = []
    for i, p in enumerate(foot):
        j, k = max(i - 1, 0), min(i + 1, len(foot) - 1)
        t = foot[k] - foot[j]
        n = Vector((t.y, -t.x, 0)).normalized()
        if n.dot(Vector((p.x, p.y + 0.9, 0))) < 0:
            n = -n
        aft = abs(n.y) ** 1.5
        # Look at the skin sideways along the sill and from above behind the U, turning gradually.
        guess = p + n * (.012 + .052 * aft) + Vector((0, 0, -.034 + .030 * aft))
        look = (-n * (1 - aft) - Vector((0, 0, .15 + aft))).normalized()
        hit, hn, _, _ = skin.ray_cast(guess - look * .10, look, .25)
        hn = hn if hn.dot(look) < 0 else -hn
        lip, gn, _, _ = glass.find_nearest(p - n * (.004 + .020 * aft) + Vector((0, 0, .026 - .012 * aft)))
        gn = gn if gn.dot(n + Vector((0, 0, .5))) > 0 else -gn
        mid = p + (n + Vector((0, 0, .4))).normalized() * .0055
        edge = hit + hn * .0035
        ride = []
        for k in (.25, .5, .75):  # over the rim of the opening, which has corners of its own
            c = mid.lerp(edge, k)
            on, _, _, _ = skin.ray_cast(c - look * .10, look, .25)
            lift = max(0.0, (c - on).dot(look) + .0035) if on else 0.0
            ride.append(c - look * min(lift, .05))
        loop.append([lip + gn * .004, mid, *ride, edge, hit - hn * .010, p - n * .004 - Vector((0, 0, .010)), lip - gn * .004])
    add_loft(bm, loop)
    replace_mesh("RearCanopyFrame", bm, "airframe", 4)


def rear_bay() -> None:
    """Y9-2: armoured glass behind the headrest at its photographed place, radio shelf under the pane."""
    o = obj("CanopyFrameLegacy")
    glass_idx = [i for i, m in enumerate(o.data.materials) if m.name == "glass"]
    with world_bmesh(o) as bm:
        old = [f for f in bm.faces if f.material_index in glass_idx]
        print("[yak9] Y9-2 old rear armour glass faces", len(old))
        bmesh.ops.delete(bm, geom=old, context="FACES")
    c = rear_armour_corners()
    n = (c[1] - c[0]).cross(c[3] - c[0]).normalized()
    n = n if n.y < 0 else -n  # aft
    parts = []
    bm = bmesh.new()
    add_loft(bm, [c, [p + n * .060 for p in c]])
    parts.append(new_object("RearArmourSlab", bm, "glass", smooth_deg=20))
    bm = bmesh.new()
    up = (c[3] + c[2] - c[0] - c[1]).normalized()
    rings = []
    for p, sx, su in zip(c, (-1, 1, 1, -1), (-1, -1, 1, 1)):
        rings.append([p + Vector((sx * w, 0, 0)) + up * su * w + n * d for w, d in ((-.006, -.006), (.010, -.006), (.010, .066), (-.006, .066))])
    add_loft(bm, [*rings, rings[0]], cap_start=False, cap_end=False)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
    parts.append(new_object("RearArmourFrame", bm, "cockpit_dark", smooth_deg=20))
    foot = [p for p in rear_foot_curve()]
    bm = bmesh.new()
    shelf = [bm.verts.new((p.x * .97, -0.70 + (p.y + 0.70) * .985, .512 + .06 * max(0.0, (-1.05 - p.y) / .3)))
             for p in foot]
    k = len(shelf)
    for i in range(k // 2):
        q = [shelf[i], shelf[i + 1], shelf[k - 2 - i], shelf[k - 1 - i]]
        q = list(dict.fromkeys(q))
        if len(q) > 2:
            f = bm.faces.new(q)
            f.normal_update()
            if f.normal.z < 0:
                f.normal_flip()
    add_box(bm, (0, -0.70, .40), (.62, .012, .22))
    parts.append(new_object("RearShelf", bm, "interior", smooth_deg=20))
    bm = bmesh.new()
    add_box(bm, (0, -1.075, .556), (.23, .17, .085))
    add_box(bm, (.0, -0.983, .556), (.19, .014, .060))
    parts.append(new_object("RadioSet", bm, "cockpit_dark", smooth_deg=20))
    merge_into("CanopyFrameLegacy", parts)


# --- Y9-3 -----------------------------------------------------------------------------------------

SLOT_Z, SLOT_H = 0.2055, 0.037
SLOT_AFT_Y, SLOT_FRONT_Y = 1.024, 2.336
# exit y, forward end y, half-height, half-depth of the opening
OUTLETS = ((2.085, 2.168, .030, .030), (1.736, 1.992, .034, .040), (1.388, 1.649, .034, .040), (1.137, 1.280, .030, .030))


def slot_polygon(grow: float = 0.0) -> list[tuple[float, float]]:
    h = SLOT_H + grow
    yc = SLOT_FRONT_Y + grow - h
    arc = [(yc + h * math.cos(t), SLOT_Z + h * math.sin(t)) for t in (math.pi / 2 - math.pi * i / 8 for i in range(9))]
    return [(SLOT_AFT_Y, SLOT_Z + h), *arc, (SLOT_AFT_Y, SLOT_Z - h)]


def exhausts() -> None:
    """Y9-3: four grouped outlets per side (narrow, wide, wide, narrow) in one railed slot."""
    def fairing(f: bmesh.types.BMFace) -> bool:
        return f in shells
    with world_bmesh(obj("ExteriorStatic")) as bm:
        shells = {f for comp in islands(bm) if len(comp) == 114 for f in comp
                  if 0.78 < f.calc_center_median().y < 2.32 and 0.28 < abs(f.calc_center_median().x) < 0.45}
        n_shell = len(shells)
        bmesh.ops.delete(bm, geom=list(shells), context="FACES")
    hot = [i for i, m in enumerate(obj("ExteriorHardware").data.materials) if m.name in ("hot_steel", "exhaust_bore")]
    n_stub = delete_faces(obj("ExteriorHardware"), lambda f: f.material_index in hot and 0.98 < f.calc_center_median().y < 2.05
                          and abs(f.calc_center_median().x) > 0.33)

    # The base cowling carries a raised band where the old fairing sat: put it back on the cowling curve.
    skin = bvh_of("FuselageFront")

    def side_x(bvh: BVHTree, s: int, y: float, z: float) -> float | None:
        h = bvh.ray_cast(Vector((s * 1.2, y, z)), Vector((-s, 0, 0)), 1.2)[0]
        return abs(h.x) if h else None

    fits: dict[tuple[int, int], list[float]] = {}

    def curve(s: int, y: float, z: float) -> float:
        key = (s, round(y * 200))
        if key not in fits:
            zs = (.345, .325, .305, .045, .025, .005)
            xs = [side_x(skin, s, key[1] / 200, q) for q in zs]
            pts = [(q - .175, x) for q, x in zip(zs, xs) if x is not None]
            import numpy as np
            fits[key] = list(np.polyfit([p[0] for p in pts], [p[1] for p in pts], 3))
        c = fits[key]
        d = z - .175
        return ((c[0] * d + c[1]) * d + c[2]) * d + c[3]

    moved = 0.0
    with world_bmesh(obj("FuselageFront")) as bm:
        for v in bm.verts:
            x, y, z = v.co
            if abs(x) < 0.25 or not (0.03 < z < 0.32 and 0.86 < y < 2.42):
                continue
            s = 1 if x > 0 else -1
            w = (smoothstep(.03, .055, z) * (1 - smoothstep(.285, .32, z))
                 * smoothstep(.86, 1.0, y) * (1 - smoothstep(2.30, 2.42, y)))
            t = curve(s, y, z)
            moved = max(moved, abs(abs(x) - t) * w)
            v.co.x = s * (abs(x) + (t - abs(x)) * w)

    clean = bvh_of("FuselageFront")
    with world_bmesh(obj("FuselageFront")) as bm:
        cut = sum(cut_polygon(bm, slot_polygon(), (1, 2), lambda f, s=s: f.calc_center_median().x * s > 0.25
                              and f.normal.x * s > 0.3) for s in (-1, 1))
    print(f"[yak9] Y9-3 fairing {n_shell}, stubs {n_stub}, band flattened by up to {moved * 1000:.0f} mm, slot {cut} faces")

    recess, rails, pipes, bores = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
    for s in (-1, 1):
        def on_skin(y: float, z: float, off: float = 0.0) -> Vector:
            return Vector((s * (side_x(clean, s, y, z) + off), y, z))

        def dense(poly: list[tuple[float, float]]) -> list[tuple[float, float]]:
            aft_top, front, aft_bot = poly[0], poly[1:-1], poly[-1]
            top = [(aft_top[0] + (front[0][0] - aft_top[0]) * i / 14, aft_top[1]) for i in range(14)]
            bot = [(front[-1][0] + (aft_bot[0] - front[-1][0]) * i / 14, aft_bot[1]) for i in range(1, 15)]
            return [*top, *front, *bot]
        ring = dense(slot_polygon())
        outer = [recess.verts.new(on_skin(y, z, .001)) for y, z in ring]
        inner = [recess.verts.new(on_skin(y, z, -.055)) for y, z in ring]
        n = len(ring)
        for i in range(n):
            k = (i + 1) % n
            f = recess.faces.new((outer[i], outer[k], inner[k], inner[i]))
            f.normal_update()
            c = f.calc_center_median()
            if f.normal.dot(Vector((0, max(1.05, min(2.28, c.y)) - c.y, SLOT_Z - c.z))) < 0:
                f.normal_flip()
        for i in range(n // 2):
            q = list(dict.fromkeys([inner[i], inner[i + 1], inner[n - 2 - i], inner[n - 1 - i]]))
            if len(q) > 2:
                f = recess.faces.new(q)
                f.normal_update()
                if f.normal.x * s < 0:
                    f.normal_flip()
        a, b = dense(slot_polygon()), dense(slot_polygon(.017))
        rings = []
        for (y0, z0), (y1, z1) in zip(a, b):
            rings.append([on_skin(y0, z0, -.004), on_skin(y0, z0, .0035), on_skin((y0 + y1) / 2, (z0 + z1) / 2, .006),
                          on_skin(y1, z1, .0035), on_skin(y1, z1, -.004)])
        add_loft(rails, rings)

        for y_exit, y_front, hh, hd in OUTLETS:
            x0 = side_x(clean, s, (y_exit + y_front) / 2, SLOT_Z)
            x1 = side_x(clean, s, y_exit, SLOT_Z)
            steps = 7
            path = []
            for i in range(steps):
                t = i / (steps - 1)
                path.append(Vector((s * ((x0 - .032) * (1 - t) + (x1 - .032) * t + .088 * t ** 1.25),
                                    y_front + (y_exit - y_front) * t, SLOT_Z)))
            rings = []
            for i, p in enumerate(path):
                d = (path[min(i + 1, steps - 1)] - path[max(i - 1, 0)]).normalized()
                side = Vector((0, 0, 1)).cross(d).normalized()
                g = .55 + .45 * smoothstep(0, .55, i / (steps - 1))
                rings.append([p + side * hd * g * math.copysign(abs(math.cos(a)) ** .8, math.cos(a))
                              + Vector((0, 0, 1)) * hh * g * math.copysign(abs(math.sin(a)) ** .8, math.sin(a))
                              for a in (math.tau * j / 16 for j in range(16))])
            last, d = rings[-1], (path[-1] - path[-2]).normalized()
            c = path[-1]
            collar = [[c + (q - c) * k + d * o for q in last] for k, o in ((1.0, -.018), (1.10, -.014), (1.10, .0), (.86, .0), (.80, -.05))]
            add_loft(pipes, [*rings[:-1], *collar], cap_end=False)
            f = bores.faces.new([bores.verts.new(c + (q - c) * .80 + d * -.048) for q in last])
            f.normal_update()
            if f.normal.dot(d) < 0:
                f.normal_flip()
    parts = [new_object("ExhaustSlot", recess, "exhaust_bore", smooth_deg=30), new_object("ExhaustPipes", pipes, "hot_steel", smooth_deg=40),
             new_object("ExhaustBores", bores, "exhaust_bore", smooth_deg=30)]
    merge_into("ExteriorHardware", parts)
    merge_into("ExteriorStatic", [new_object("ExhaustRails", rails, "airframe", tag=0, smooth_deg=50)])


# --- Y9-4 -----------------------------------------------------------------------------------------

LENS_X, LENS_Y = 4.812, 0.425


def wingtip_lamps() -> None:
    """Y9-4: the notch in the tip is closed on the wing section; the lamp is a flush glass in that corner."""
    lens = [i for i, m in enumerate(obj("ExteriorHardware").data.materials) if "_lens" in m.name]
    n_lens = delete_faces(obj("ExteriorHardware"), lambda f: f.material_index in lens and abs(f.calc_center_median().x) > 4.6)
    skins, glasses = [], []
    with world_bmesh(obj("ExteriorStatic")) as bm:
        base = {f for comp in islands(bm) if len(comp) == 72 for f in comp
                if abs(f.calc_center_median().x) > 4.69 and 0.31 < f.calc_center_median().y < 0.46}
        n_base = len(base)
        bmesh.ops.delete(bm, geom=list(base), context="FACES")
        for s in (-1, 1):
            walls = [f for f in bm.faces if f.calc_center_median().x * s > 4.70 and (
                (f.normal.y > .995 and abs(f.calc_center_median().y - .313) < .004)
                or (f.normal.x * s > .99 and f.calc_center_median().y > .314 and f.calc_center_median().x * s < 4.75))]
            edge = {v for f in walls for v in f.verts}
            bmesh.ops.delete(bm, geom=walls, context="FACES")
            rim = [v.co.copy() for v in edge if v.is_valid and any(e.is_boundary for e in v.link_edges)]
            # Two section curves: A along the inboard wall (chordwise), B along the aft wall (spanwise).
            wall_a = [Vector((p.x * s, p.y, p.z)) for p in rim if p.y > .3135]
            wall_b = [Vector((p.x * s, p.y, p.z)) for p in rim if p.y <= .3165]
            le = max(wall_a, key=lambda p: p.y)
            tip = max(wall_b, key=lambda p: p.x)
            corner = [min((p for p in wall_b if (p.z > tip.z) == up), key=lambda p: p.x) for up in (True, False)]

            def profile(pts: list[Vector], key: int, end: Vector, start: Vector, up: bool, zmid: float) -> list[tuple[float, float]]:
                span = end[key] - start[key]
                got = sorted({(round((p[key] - start[key]) / span, 4), p.z) for p in pts
                              if (p.z >= zmid) == up and p[key] > start[key] - 1e-4})
                return [(0.0, start.z), *[g for g in got if .001 < g[0] < .999], (1.0, end.z)]

            def look(prof: list[tuple[float, float]], t: float) -> float:
                for (a, za), (b, zb) in zip(prof, prof[1:]):
                    if a <= t <= b:
                        return za + (zb - za) * (t - a) / max(b - a, 1e-9)
                return prof[-1][1]
            # Tip outline: leaves the leading edge along its sweep, meets the aft outline along its own.
            p0, p3 = Vector((le.x, le.y, 0)), Vector((tip.x, tip.y, 0))
            p1, p2 = p0 + Vector((.085, -.0125, 0)), p3 + Vector((.006, .125, 0))
            nth, nr = 14, 9
            radii = [math.sin(math.pi / 2 * i / nr) for i in range(nr + 1)]
            grids = []
            for up, c in zip((True, False), corner):
                pa, pb = (profile(wall_a, 1, le, c, up, le.z), profile(wall_b, 0, tip, c, up, tip.z))
                grid = []
                for i in range(nth + 1):
                    t = i / nth
                    out = p0 * (1 - t) ** 3 + p1 * 3 * t * (1 - t) ** 2 + p2 * 3 * t * t * (1 - t) + p3 * t ** 3
                    row = []
                    for r in radii:
                        z = look(pa, r) * (1 - t) + look(pb, r) * t
                        row.append(Vector((s * (c.x + (out.x - c.x) * r), c.y + (out.y - c.y) * r, z)))
                    grid.append(row)
                grids.append(grid)
            patch = bmesh.new()
            for up, grid in zip((True, False), grids):
                vs = [[patch.verts.new(p) for p in row] for row in grid[1:-1]]
                faces = [(a[j], a[j + 1], b[j + 1], b[j]) for a, b in zip(vs, vs[1:]) for j in range(nr)]
                # The outer columns run through the wing's own rim points, so the seam has no cracks.
                c = corner[0 if up else 1]
                for col, wall, key, zmid, last in ((vs[0], wall_a, 1, le.z, le), (vs[-1], wall_b, 0, tip.z, tip)):
                    own = sorted({tuple(p) for p in wall if (p.z >= zmid) == up or p is last}, key=lambda p: p[key])
                    own = [p for p in own if p[key] >= c[key] - 1e-4]
                    span = own[-1][key] - own[0][key]
                    line = [((p[key] - own[0][key]) / span, patch.verts.new((s * p[0], p[1], p[2]))) for p in own]
                    grid_line = list(zip(radii, col))
                    i = j = 0
                    while i < len(line) - 1 or j < len(grid_line) - 1:
                        if j == len(grid_line) - 1 or (i < len(line) - 1 and line[i + 1][0] <= grid_line[j + 1][0]):
                            faces.append((line[i][1], line[i + 1][1], grid_line[j][1]))
                            i += 1
                        else:
                            faces.append((line[i][1], grid_line[j + 1][1], grid_line[j][1]))
                            j += 1
                for q in faces:
                    f = patch.faces.new(q)
                    f.normal_update()
                    if (f.normal.z > 0) != up and f.calc_area() > 1e-9:
                        f.normal_flip()
            bmesh.ops.remove_doubles(patch, verts=patch.verts[:], dist=2e-4)
            for co, no in ((Vector((s * LENS_X, 0, 0)), Vector((1, 0, 0))), (Vector((0, LENS_Y, 0)), Vector((0, 1, 0)))):
                bmesh.ops.bisect_plane(patch, geom=patch.verts[:] + patch.edges[:] + patch.faces[:], dist=1e-5, plane_co=co, plane_no=no)
            glass = patch.copy()

            def in_lens(f: bmesh.types.BMFace) -> bool:
                c = f.calc_center_median()
                return abs(c.x) > LENS_X and c.y > LENS_Y
            bmesh.ops.delete(patch, geom=[f for f in patch.faces if in_lens(f)], context="FACES")
            bmesh.ops.delete(glass, geom=[f for f in glass.faces if not in_lens(f)], context="FACES")
            print(f"[yak9] Y9-4 side {s}: rim {len(rim)} pts, le {tuple(round(c, 3) for c in le)}, tip {tuple(round(c, 3) for c in tip)}")
            skins.append(new_object(f"Tip{s}", patch, "airframe", tag=1, smooth_deg=60))
            glasses.append(new_object(f"Lens{s}", glass, "port_lens.001" if s < 0 else "starboard_lens.001", smooth_deg=60))
    merge_into("ExteriorStatic", skins)
    with world_bmesh(obj("ExteriorStatic")) as bm:
        near = [v for v in bm.verts if abs(v.co.x) > 4.70 and v.co.y > .29]
        bmesh.ops.remove_doubles(bm, verts=near, dist=4e-4)
    merge_into("ExteriorHardware", glasses)
    print(f"[yak9] Y9-4 removed {n_lens} lens and {n_base} lamp base faces")


# --- Y9-5 -----------------------------------------------------------------------------------------

def propeller_tips() -> None:
    """Y9-5: the tip paint ends on a line across the blade, not along polygon edges."""
    o = obj("PropellerBlades")
    white = next(i for i, m in enumerate(o.data.materials) if m.name == "tip_white")
    black = next(i for i, m in enumerate(o.data.materials) if m.name == "prop_blade")
    hub = o.matrix_world.translation.copy()
    with world_bmesh(o) as bm:
        for comp in islands(bm):
            c = sum((f.calc_center_median() for f in comp), Vector()) / len(comp) - hub
            axis = Vector((c.x, 0, c.z)).normalized()
            cut = max((v.co - hub).dot(axis) for f in comp for v in f.verts) - 0.095
            verts, edges = {v for f in comp for v in f.verts}, {e for f in comp for e in f.edges}
            bmesh.ops.bisect_plane(bm, geom=[*verts, *edges, *comp], dist=1e-5, plane_co=hub + axis * cut, plane_no=axis)
            for f in next(i for i in islands(bm) if any(v.is_valid and v in verts for v in i[0].verts)):
                f.material_index = white if (f.calc_center_median() - hub).dot(axis) > cut else black


# --- Y9-6 -----------------------------------------------------------------------------------------

MAIN_DY, MAIN_DZ = 0.161, 0.300
TAIL_SHIFT = Vector((0, -0.355, 0.045))


def move_empties(shifts: dict[str, Vector]) -> None:
    """Move nodes in world space while everything below them that is not listed keeps its place."""
    world = {o.name: o.matrix_world.copy() for o in bpy.data.objects}
    order = sorted(bpy.data.objects, key=lambda o: len(list(_parents(o))))
    for o in order:
        target = world[o.name].copy()
        if o.name in shifts:
            target.translation += shifts[o.name]
        if o.name in shifts or any(p.name in shifts for p in _parents(o)):
            o.matrix_world = target
            bpy.context.view_layer.update()


def _parents(o: bpy.types.Object):
    while o.parent:
        o = o.parent
        yield o


def main_gear() -> None:
    """Y9-6: main legs 0.30 m shorter with the wheel 0.16 m further forward (drawing side and front views;
    photo yak9d-4 solved for its camera and yak9d-1 scaled on the 3.0 m propeller give the same length)."""
    def leg(p: Vector) -> Vector:
        t = max(0.0, min(1.0, (-0.45 - p.z) / 0.995))
        return Vector((p.x, p.y + MAIN_DY * t, p.z + MAIN_DZ * t))
    for side in "LR":
        o = obj(f"GearStrutMesh{side}")
        with world_bmesh(o) as bm:
            # A dark gland with a chrome rod hung beside the real leg, joined to nothing.
            loose = []
            for comp in islands(bm):
                zs = [v.co.z for f in comp for v in f.verts]
                if o.data.materials[comp[0].material_index].name in ("dark", "chrome") and max(zs) < -1.0:
                    loose += comp
            bmesh.ops.delete(bm, geom=loose, context="FACES")
            for v in bm.verts:
                if abs(v.co.x) > 1.0:
                    v.co = leg(v.co)
        with world_bmesh(obj(f"GearDoors{side}")) as bm:
            for v in bm.verts:
                if abs(v.co.x) > 1.0:
                    v.co = leg(v.co)
        d = Vector((0, MAIN_DY, MAIN_DZ))
        move_empties({n + side: d for n in ("GearOleoPiston", "GearWheel", "GearTyreHub", "GearTyreMesh", "GearHubMesh")})
        print(f"[yak9] Y9-6 {side}: floating gland faces {len(loose)}, wheel at {tuple(round(c, 3) for c in obj('GearWheel' + side).matrix_world.translation)}")


def tail_gear() -> None:
    """Y9-6: tailwheel, its leg, doors and bay 0.355 m further aft (drawing 0.36 m, photos 0.2 to 0.4 m)."""
    with world_bmesh(obj("FuselageRear")) as bm:
        def inside(f: bmesh.types.BMFace) -> bool:
            c, n = f.calc_center_median(), f.normal
            return (-4.40 < c.y < -3.825 and abs(c.x) < .068 and c.z < .06 and n.z > -.96 + (.05 if c.z > -.1 else 0)
                    and n.x * (1 if c.x > 0 else -1) < .5) or (-4.36 < c.y < -3.87 and abs(c.x) < .045 and -.12 < c.z < .06)
        old = [f for f in bm.faces if inside(f)]
        bmesh.ops.delete(bm, geom=old, context="FACES")
        filled = []
        for loop in boundary_loops(bm):
            ys, xs = [v.co.y for v in loop], [abs(v.co.x) for v in loop]
            if len(loop) > 8 and min(ys) > -4.45 and max(ys) < -3.80 and max(xs) < .08:
                es = list({e for v in loop for e in v.link_edges if e.is_boundary})
                got = bmesh.ops.triangle_fill(bm, edges=es, use_beauty=True)
                filled += [f for f in got["geom"] if isinstance(f, bmesh.types.BMFace)]
        for f in filled:
            f.smooth = True
            f.normal_update()
            if f.normal.z > 0:
                f.normal_flip()
        bm.normal_update()
        w = .037
        rect = [(-w, -4.715), (w, -4.715), (w, -4.200), (-w, -4.200)]
        cut = cut_polygon(bm, rect, (0, 1), lambda f: f.normal.z < -.25 and -4.95 < f.calc_center_median().y < -4.0
                          and f.calc_center_median().z < 0 and abs(f.calc_center_median().x) < .12)
        rim = [v.co.copy() for loop in boundary_loops(bm) for v in loop if -4.72 < v.co.y < -4.19 and abs(v.co.x) < .04]
        print(f"[yak9] Y9-6 old bay {len(old)} faces, closed with {len(filled)}, new bay {cut} faces, rim z "
              f"{min(p.z for p in rim):.3f}..{max(p.z for p in rim):.3f}")
    bay = bmesh.new()
    a = [Vector((x, y, -.270 - (y + 4.2) * .138 + .004)) for x, y in ((-w, -4.200), (w, -4.200), (w, -4.715), (-w, -4.715))]
    b = [Vector((p.x * .9, p.y, p.z + .13)) for p in a]
    va, vb = [bay.verts.new(p) for p in a], [bay.verts.new(p) for p in b]
    mid = sum(a + b, Vector()) / 8
    for q in (*[(va[i], va[(i + 1) % 4], vb[(i + 1) % 4], vb[i]) for i in range(4)], tuple(vb)):
        f = bay.faces.new(q)
        f.normal_update()
        if f.normal.dot(mid - f.calc_center_median()) < 0:
            f.normal_flip()
    merge_into("ExteriorHardware", [new_object("TailBay", bay, "cockpit_dark", smooth_deg=20)])

    with world_bmesh(obj("ExteriorStatic")) as bm:
        for comp in islands(bm):
            vs = {v for f in comp for v in f.verts}
            ys, xs = [v.co.y for v in vs], [v.co.x for v in vs]
            if min(ys) > -4.42 and max(ys) < -3.80 and max(map(abs, xs)) < .13:
                door = len(comp) == 32
                for v in vs:
                    v.co += TAIL_SHIFT
                    if door:
                        v.co.x -= .012 * (1 if v.co.x > 0 else -1)
    with world_bmesh(obj("GearTailForkMesh")) as bm:  # hinge bolts of the doors
        for comp in islands(bm):
            if len(comp) == 20:
                for v in {v for f in comp for v in f.verts}:
                    v.co.x -= .012 * (1 if v.co.x > 0 else -1)
    names = ("GearAssemblyTail", "GearTail", "GearWheelTail", "GearTyreHubTail", "GearTailMesh", "GearTailForkMesh")
    move_empties({n: TAIL_SHIFT for n in names})


# --- undercarriage that folds into the wells ------------------------------------------------------

# The same numbers are in FleetExteriorKinematicsModel.ResolveGearKinematics("yak9").
FOLD = Fold(pivot=(1.700, .600, -.430), deg=77.0, yaw_aft=16.0, out=-.150, up=.000, inner_deg=80.0)
# Rim of the tail wheel bay on the starboard side: y, x, z.
TAIL_RIM = ((-3.828, .073, -.315), (-3.90, .070, -.302), (-4.00, .065, -.291), (-4.10, .059, -.276), (-4.20, .054, -.262),
            (-4.30, .049, -.250), (-4.34, .046, -.244), (-4.36, .034, -.242), (-4.38, .014, -.240))
BRACE_PIVOT = Vector((1.110, .680, -.480))
DOOR_SPLIT = .640


def folding_gear() -> None:
    """Doors that close flush, and separate nodes for inner door and side brace. The wells stay as they are."""
    skin = skin_tree([obj(n) for n in ("ExteriorStatic", "FuselageFront", "FuselageCenter")])
    middle = lambda x: .72 if x < 1.0 else .60 - .136 * (x - 1.1)
    for side, s in (("L", -1), ("R", 1)):
        flip = lambda v: Vector((s * v[0], v[1], v[2]))
        wheel, leg = near([(s * x, y) for x, y in ((.335, .46), (.75, .34), (1.09, .55), (1.09, .90), (.75, 1.09), (.335, .98))], .012), near([(s * x, y) for x, y in ((.95, .44), (1.78, .38), (1.78, .64), (.95, .78))], .012)
        x0, x1 = sorted((s * .26, s * 1.95))
        z_at = skin_over(skin, (x0, x1, .22, 1.16), lambda x, y: wheel(x, y) or leg(x, y), (-.72, -.40))
        rows = well_rows(skin, z_at, s, (.30, 1.80), 1.06, (.2, 1.2), middle)
        door, inner, hinge = main_doors(s, FOLD, rows, z_at, DOOR_SPLIT)
        print(f"[yak9] {side}: door {rows[0][0]:.3f}..{rows[-1][0]:.3f}, step to the skin {fit_error(skin, rows, z_at, 0) * 1e3:.1f} mm")

        shift = flip(FOLD.pivot) - obj(f"GearMain{side}").matrix_world.translation
        move_empties({f"GearAssembly{side}": shift, f"GearMain{side}": shift})
        strut = f"GearStrutMesh{side}"
        drop_islands(strut, lambda lo, hi, m, n: max(abs(lo.x), abs(hi.x)) < .70 or min(abs(lo.x), abs(hi.x)) > 1.745)
        split_off(strut, f"GearBraceMesh{side}", f"GearBrace{side}", flip(BRACE_PIVOT), f"GearAssembly{side}",
                  lambda lo, hi, m, n: min(abs(lo.x), abs(hi.x)) < 1.47 and max(abs(lo.x), abs(hi.x)) < 1.60 and lo.z > -.72)
        replace_mesh(f"GearDoors{side}", door, "airframe", 6)
        node = empty_at(f"GearInnerDoor{side}", hinge, f"GearAssembly{side}")
        new_object(f"GearInnerDoorMesh{side}", inner, "airframe", node, tag=6)

    at = obj("GearTail").matrix_world.translation.copy()
    split_off("ExteriorStatic", "TailWheelDoors", "GearTailDoors", at, "GearTail",
              lambda lo, hi, m, n: lo.y > -4.80 and hi.y < -4.15 and max(abs(lo.x), abs(hi.x)) < .13 and hi.z < .05)
    lid = rim_lid(TAIL_RIM, lambda y: -.316 + (-3.828 - y) * .1385, 3.0, 2)
    new_object("TailWheelDoorsClosed", lid, "airframe", empty_at("GearStowedTail", at, None), tag=6)


# --- rudder and shading ---------------------------------------------------------------------------

def rudder_tab() -> None:
    """Skin check: the trim tab was one flat sheet at x = 0, inside out from starboard. Now a thin tab
    with two sides on the trailing edge, 26 mm wide as drawn."""
    with world_bmesh(obj("Rudder")) as bm:
        flat = [f for f in bm.faces if all(abs(v.co.x) < 2e-4 for v in f.verts)]
        area = sum(f.calc_area() for f in flat) * 1e4
        bmesh.ops.delete(bm, geom=flat, context="FACES")
        cut = [(e.verts[0].co.copy(), e.verts[1].co.copy()) for e in bm.edges]

    def edge_y(z: float) -> float:
        return min(a.lerp(b, (z - a.z) / (b.z - a.z)).y for a, b in cut if (a.z - z) * (b.z - z) < 0)
    zs = [.4703, .478, .490, .53, .58, .63, .68, .73, .770, .782, .7897]
    bm = bmesh.new()
    rings = []
    for i, z in enumerate(zs):
        y = edge_y(z)
        wide = .026 * math.sqrt(max(.12, 1 - max(0.0, abs(z - .63) - .135) ** 2 / .025 ** 2))
        rings.append([(-.0035, y + .012, z), (-.0014, y - wide, z), (.0014, y - wide, z), (.0035, y + .012, z)])
    add_loft(bm, rings)
    merge_into("Rudder", [new_object("RudderTab", bm, "airframe", tag=2, smooth_deg=30)])
    print(f"[yak9] rudder: {len(flat)} flat faces, {area:.0f} cm2, replaced by a two-sided tab")


def tail_lamp() -> None:
    """The lamp on the rudder becomes its own mesh. Unwrapping left its 16 faces the size of the whole
    atlas; baked after most other parts, they would write the lamp over all of their paint."""
    rudder = obj("Rudder")
    lens = [i for i, m in enumerate(rudder.data.materials) if m.name == "tail_lens"]
    with world_bmesh(rudder) as bm:
        lamp = bm.copy()
        for b, keep in ((bm, False), (lamp, True)):
            bmesh.ops.delete(b, geom=[f for f in b.faces if (f.material_index in lens) != keep], context="FACES")
    for f in lamp.faces:
        f.material_index = 0
    n = len(lamp.faces)
    new_object("RudderTailLamp", lamp, "tail_lens", parent=rudder, smooth_deg=40)
    rudder.data.materials.pop(index=lens[0])
    print(f"[yak9] tail lamp: {n} faces moved out of the painted rudder")


def hinge_noses(names: Sequence[str] = ("Rudder", "ElevatorL", "ElevatorR")) -> None:
    """Y9-5: the round noses kept one thickness over the whole hinge and stuck out of the tapered skin
    near the tips. Each end of a nose is now 3 mm thinner than the skin around it."""
    for name in names:
        span, thick = (2, 0) if name == "Rudder" else (0, 2)
        with world_bmesh(obj(name)) as bm:
            parts = sorted(islands(bm), key=len, reverse=True)
            skin_edges = {e for f in parts[0] for e in f.edges}
            nose = {v for f in next(c for c in parts[1:] if 30 <= len(c) and max(v.co.y for g in c for v in g.verts)
                                    > max(v.co.y for g in parts[0] for v in g.verts) - .03) for v in f.verts}

            def skin_at(s: float) -> tuple[float, float]:
                cut = []
                for e in skin_edges:
                    a, b = e.verts[0].co, e.verts[1].co
                    if (a[span] - s) * (b[span] - s) < 0:
                        cut.append(a.lerp(b, (s - a[span]) / (b[span] - a[span])))
                front = max(p.y for p in cut)
                near = [p[thick] for p in cut if p.y > front - .02]
                return min(near), max(near)
            lo, hi = min(v.co[span] for v in nose), max(v.co[span] for v in nose)
            for end, inward in ((lo, .03), (hi, -.03)):
                ring = [v for v in nose if abs(v.co[span] - end) < .06]
                z0, z1 = min(v.co[thick] for v in ring), max(v.co[thick] for v in ring)
                s0, s1 = skin_at(end + inward)
                k = min(1.0, ((s1 - s0) / 2 - .003) / ((z1 - z0) / 2))
                for v in ring:
                    v.co[thick] = (s0 + s1) / 2 + (v.co[thick] - (z0 + z1) / 2) * k
                print(f"[yak9] {name} nose at {end:.2f}: thickness {(z1 - z0) * 1e3:.0f} -> {(z1 - z0) * k * 1e3:.0f} mm")


def clear_normals(names: Sequence[str], angle: float) -> None:
    """The transferred normals left dents along hinges and the cockpit sill: shade from the shape itself."""
    for name in names:
        me = obj(name).data
        attr = me.attributes.get("custom_normal")
        if attr:
            me.attributes.remove(attr)
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        me.set_sharp_from_angle(angle=math.radians(angle))
        me.update()


def fuselage_normals(angle: float = 32.0) -> None:
    """One continuous shading over the three fuselage sections, so their joints do not show."""
    clear_normals(FUSELAGE, angle)
    border: dict[tuple[int, int, int], Vector] = {}

    def key(p: Vector) -> tuple[int, int, int]:
        return tuple(round(c * 2000) for c in p)
    for name in FUSELAGE:
        with world_bmesh(obj(name)) as bm:
            for v in bm.verts:
                if v.is_boundary and min(abs(v.co.y - .275), abs(v.co.y + 1.345)) < 2e-3:
                    n = Vector()
                    for f in v.link_faces:
                        n += f.normal * f.calc_area()
                    border[key(v.co)] = border.get(key(v.co), Vector()) + n
    for name in FUSELAGE:
        me = obj(name).data
        normals = [Vector(c.vector) for c in me.corner_normals]
        hits = 0
        for li, loop in enumerate(me.loops):
            n = border.get(key(me.vertices[loop.vertex_index].co))
            if n is not None and n.length > 0 and n.normalized().dot(normals[li]) > .8:
                normals[li] = n.normalized()
                hits += 1
        me.normals_split_custom_set(normals)
        print(f"[yak9] {name}: {hits} joint corners share one normal")


def main() -> None:
    args = parse_args()
    open_base("yak9")
    reshape_profile()
    aerial_mast_single_wire()
    windscreen_frame()
    hood_frame()
    rear_glazing()
    rear_bay_authentic()
    exhausts_1221_tucked(cut_polygon)
    smooth_cowl_flank_pocket()
    cooler_cores_and_intakes()
    spinner_aperture_and_guns()
    seal_spinner_collar()
    wingtip_lamps()
    slender_pitot_and_lenses()
    propeller_all_black()
    main_gear()
    tail_gear()
    folding_gear()
    rudder_tab()
    tail_lamp()
    rudder_heel_and_tail_lamp()
    round_hstab_tips()
    hinge_noses()
    tighten_control_end_gaps()
    clear_normals(("Rudder", "ElevatorL", "ElevatorR", "Fin", "AileronL", "AileronR", "FlapL", "FlapR"), 28.0)
    clear_normals(("ExteriorStatic", "GearDoorsL", "GearDoorsR", "RadiatorFlap"), 35.0)
    fuselage_normals()
    finish("yak9", args, size=4096, ao_size=2048)


if __name__ == "__main__":
    main()
