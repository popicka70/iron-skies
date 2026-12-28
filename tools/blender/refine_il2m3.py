"""Il-2M3 refine stage: corrections IL1..IL9 of spec 0119 on the frozen base scene.

    flock /tmp/iron-skies-blender.lock blender -b --python tools/blender/refine_il2m3.py [-- --fast --shots ...]

Original Iron Skies artwork (Protected, ADR-0015) on CC0 1.0 base geometry by mgg8.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from il2m3_canopy import build_canopy, build_crew_and_tub, build_mast  # noqa: E402
from vvs_refine import *  # noqa: E402,F403


def _smooth(a: float, b: float, x: float) -> float:
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def close_rear_fuselage() -> None:
    """IL2: the builder's rib filter (side-facing polygons near |x| = 0.25 m) also removed the skin
    below the tailplane, where the fuselage is exactly that wide."""
    with world_bmesh(obj("FuselageRear")) as bm:
        filled = 0
        for loop in boundary_loops(bm):
            ys = [v.co.y for v in loop]
            if min(ys) > -7.1 and max(ys) < -6.1 and len(loop) > 20:
                edges = [e for v in loop for e in v.link_edges if e.is_boundary]
                res = bmesh.ops.triangle_fill(bm, edges=list(set(edges)), use_beauty=True)
                new = [f for f in res["geom"] if isinstance(f, bmesh.types.BMFace)]
                for f in new:
                    f.smooth = True
                    if f.normal.x * f.calc_center_median().x < 0:
                        f.normal_flip()
                filled += len(new)
        print(f"[il2m3] rear fuselage closed with {filled} faces")


def extend_stabiliser_to_elevator() -> None:
    """IL3: carry the stabiliser skins aft to the cove rim. They stopped up to 0.23 m short at the tip."""
    with world_bmesh(obj("ExteriorStatic")) as bm:
        rim: dict[tuple[int, int], list[Vector]] = {}
        isl = islands(bm)
        for comp in isl:
            vs = {v for f in comp for v in f.verts}
            xs, ys = [v.co.x for v in vs], [v.co.y for v in vs]
            side = 1 if min(xs) > 0 else -1
            if 0.27 < min(map(abs, xs)) and 2.3 < max(map(abs, xs)) < 2.39 and max(ys) < -6.7 and len(comp) > 40:
                for x in sorted({round(v.co.x, 3) for v in vs}):
                    ring = [v.co.copy() for v in vs if abs(v.co.x - x) < 2e-3]
                    aft = min(p.y for p in ring)
                    ends = [p for p in ring if p.y < aft + 1e-3]
                    rim.setdefault((side, 1), []).append(max(ends, key=lambda p: p.z))
                    rim.setdefault((side, -1), []).append(min(ends, key=lambda p: p.z))

        def at(side: int, upper: int, x: float) -> Vector:
            pts = sorted(rim[(side, upper)], key=lambda p: p.x)
            for a, b in zip(pts, pts[1:]):
                if a.x <= x <= b.x:
                    return a.lerp(b, (x - a.x) / max(b.x - a.x, 1e-9))
            return (pts[0] if x < pts[0].x else pts[-1]).copy()

        edges = []
        for comp in isl:
            vs = [v.co for f in comp for v in f.verts]
            if min(p.y for p in vs) < -6.97 or max(p.y for p in vs) > -5.0 or len(comp) < 500:
                continue  # only the two stabiliser halves
            edges += [e for e in {e for f in comp for e in f.edges} if e.is_boundary and all(
                0.279 < abs(v.co.x) < 2.381 and v.co.y < -6.6 for v in e.verts)]
        res = bmesh.ops.extrude_edge_only(bm, edges=edges)
        moved = [v for v in res["geom"] if isinstance(v, bmesh.types.BMVert)]
        for v in moved:
            side = 1 if v.co.x > 0 else -1
            mid = 0.5 * (at(side, 1, v.co.x).z + at(side, -1, v.co.x).z)
            t = at(side, 1 if v.co.z > mid else -1, v.co.x)
            v.co.y, v.co.z = t.y, t.z
        for f in res["geom"]:
            if isinstance(f, bmesh.types.BMFace):
                f.smooth = True
        bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=bm.edges[:])
        print(f"[il2m3] stabiliser skins extended at {len(moved)} points")


def open_top_intake() -> None:
    """IL6: the coolant air intake is a wide mouth in the top of the cowl above the last exhaust stubs.
    The shipped cowl had only a bump there. The skin ahead sinks under a new lip."""
    lip_y, end_y, half = 1.470, 1.215, .372
    cowl = obj("FuselageFront")
    with world_bmesh(cowl) as bm:
        for y in (end_y, lip_y + .004, 1.36, 1.62, 1.75, 1.88):
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, y, 0), plane_no=(0, 1, 0))
        bvh = BVHTree.FromBMesh(bm)

        def skin(x: float, y: float) -> float:
            return bvh.ray_cast(Vector((x, y, 2.0)), Vector((0, 0, -1)))[0].z

        for v in bm.verts:
            x, y, z = abs(v.co.x), v.co.y, v.co.z
            if x < .345 and end_y + 1e-3 < y < 1.90 and z > .25:
                line = skin(v.co.x, 1.68) + .165 * (1.68 - y) if y < 1.68 else z
                sunk = line - .052 * _smooth(1.90, 1.52, y)
                v.co.z = min(z, z + (sunk - z) * (1.0 - _smooth(.255, .335, x)))
        for e in bm.edges:
            if all(abs(v.co.y - end_y) < 1e-4 and v.co.z > .3 for v in e.verts):
                e.smooth = False
        # Lip and roof of the duct.
        lip = bmesh.new()
        xs = [half * math.sin(math.pi / 2 * i / 14) for i in range(-14, 15)]
        rows = []
        for y in (end_y - .030, end_y, 1.30, 1.40, 1.458, lip_y):
            row = []
            for x in xs:
                w = 1.0 - _smooth(.265, .350, abs(x))
                roof = skin(x, min(y, end_y)) - .055 * max(0.0, y - end_y) + .0015
                edge = -.004 if y == lip_y else 0.0
                row.append(Vector((x, y, skin(x, y) + .001 + w * max(0.0, roof - skin(x, y)) + edge)))
            rows.append(row)
        for a, b in zip(rows, rows[1:]):
            for i in range(len(xs) - 1):
                q = [lip.verts.new(p) for p in (a[i], b[i], b[i + 1], a[i + 1])]
                lip.faces.new(q)
        bmesh.ops.remove_doubles(lip, verts=lip.verts[:], dist=1e-5)
        lip.normal_update()
        if sum(f.normal.z for f in lip.faces) < 0:
            bmesh.ops.reverse_faces(lip, faces=lip.faces[:])
        bmesh.ops.solidify(lip, geom=lip.faces[:], thickness=.009)
        bmesh.ops.recalc_face_normals(lip, faces=lip.faces[:])
        back = [Vector((x, 1.285, skin(x, end_y) - .003)) for x in xs if abs(x) < .325]
    new_object("CowlIntake", lip, "airframe", tag=0, smooth_deg=50)
    dark = bmesh.new()
    top = [dark.verts.new(p) for p in back]
    low = [dark.verts.new((p.x, 1.285, p.z - .16)) for p in back]
    for i in range(len(back) - 1):
        dark.faces.new((top[i], top[i + 1], low[i + 1], low[i]))
    add_box(dark, (0, 1.375, .585), (.008, .17, .13))
    new_object("CowlIntakeDuct", dark, "cockpit_dark", smooth_deg=None)


def fair_gear_pods() -> None:
    """IL8: the front of each undercarriage pod is a rounded nose filleted into the wing leading edge.
    The shipped pod was a ball with a crease between it and the wing."""
    seam_z, back_y, height = -.420, .970, .325
    caps = bmesh.new()
    with world_bmesh(obj("ExteriorStatic")) as bm:
        comps = sorted(islands(bm), key=len, reverse=True)
        wing = bmesh.new()
        for f in comps[0]:
            wing.faces.new([wing.verts.new(v.co) for v in f.verts])
        leading = BVHTree.FromBMesh(wing)
        wing.free()
        for comp in [c for c in comps if 1700 < len(c) < 1900 and 1.3 < abs(c[0].calc_center_median().x) < 2.1]:
            xc = 1.7035 if comp[0].calc_center_median().x > 0 else -1.7035
            for co, no in (((0, 0, seam_z), (0, 0, 1)), ((0, back_y, 0), (0, 1, 0))):
                fs = [f for f in comp if f.is_valid]
                geom = list({v for f in fs for v in f.verts} | {e for f in fs for e in f.edges}) + fs
                res = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no)
                comp = [g for g in res["geom"] if isinstance(g, bmesh.types.BMFace)]
            drop = [f for f in comp if f.calc_center_median().z > seam_z and f.calc_center_median().y > back_y]
            verts = {v for f in drop for v in f.verts}
            bmesh.ops.delete(bm, geom=drop, context="FACES")
            rim = sorted(((v.co.x - xc, v.co.y) for v in verts if v.is_valid and abs(v.co.z - seam_z) < 1e-4))
            tip = max(y for _, y in rim)

            def outline(dx: float) -> float:
                for (a, ya), (b, yb) in zip(rim, rim[1:]):
                    if a <= dx <= b:
                        return ya + (yb - ya) * (dx - a) / max(b - a, 1e-9)
                return -9.0

            def front(dx: float, z: float) -> tuple[float, float]:
                h = (z - seam_z) / height
                pod = -9.0
                if h < .999:
                    crown = back_y - .17 + (tip - back_y + .17) * (1 - h ** 1.6) ** .625
                    pod = crown - tip + outline(dx / math.sqrt(1 - h * h))
                hit = leading.ray_cast(Vector((xc + dx, 2.0, z)), Vector((0, -1, 0)))[0]
                edge = hit.y if hit else -9.0
                return max(pod, edge), edge

            floor = back_y - .25
            half = max(-rim[0][0], rim[-1][0])
            step = .022
            cols, rows = int(1.45 * half / step), 18
            dxs = [step * c for c in range(-cols, cols + 1)]
            zs = [seam_z + step * r for r in range(rows)]
            raw = [[front(dx, z) for dx in dxs] for z in zs]
            edge = [[max(e, floor) for _, e in row] for row in raw]
            y0 = [[max(y, floor) for y, _ in row] for row in raw]
            y1 = [row[:] for row in y0]
            for _ in range(10):                              # let the corner flow into a fillet
                y1 = [[y1[r][c] if r in (0, rows - 1) or c in (0, 2 * cols) else
                       .25 * (y1[r - 1][c] + y1[r + 1][c] + y1[r][c - 1] + y1[r][c + 1])
                       for c in range(2 * cols + 1)] for r in range(rows)]
            on_pod = [(r, c) for r in range(rows) for c in range(2 * cols + 1) if y0[r][c] > edge[r][c] + 1e-4]
            grid = []
            for r in range(rows):
                w, line = _smooth(0, 4, r), []
                for c in range(2 * cols + 1):
                    near = 1 - _smooth(1.0, 4.2, min(math.hypot(r - a, c - b) for a, b in on_pod))
                    if edge[r][c] < back_y - .05 and y0[r][c] <= edge[r][c] + 1e-4:
                        near = 0.0                   # below the wing the old pod side is still there
                    y = (1 - w) * y0[r][c] + w * max(y0[r][c] - .035, y1[r][c])
                    line.append(edge[r][c] + near * max(0.0, y - edge[r][c]))
                grid.append(line)
            pts = [[caps.verts.new((xc + dx, y - .0015, z)) for dx, y in zip(dxs, row)] for z, row in zip(zs, grid)]
            for r in range(rows - 1):
                for c in range(2 * cols):
                    cell = [(a, b) for a, b in ((r, c), (r, c + 1), (r + 1, c + 1), (r + 1, c))]
                    if all(grid[a][b] - edge[a][b] < .001 for a, b in cell):
                        continue
                    f = caps.faces.new([pts[a][b] for a, b in cell])
                    f.normal_update()
                    if f.normal.y < 0:
                        f.normal_flip()
            # The rest of the old top lies inside the wing.
            inside = [f for f in bm.faces if f.is_valid and abs(f.calc_center_median().x - xc) < .33
                      and -.32 < f.calc_center_median().z < -.13 and -.75 < f.calc_center_median().y < back_y - .06
                      and len(f.verts) <= 4 and f.calc_area() < .004 and f in set(comp)]
            bmesh.ops.delete(bm, geom=inside, context="FACES")
    bmesh.ops.delete(caps, geom=[v for v in caps.verts if not v.link_faces], context="VERTS")
    new_object("GearPodCaps", caps, "airframe", tag=4, smooth_deg=70)


def close_elevator_ends() -> None:
    """A 25 mm strip of the tailplane was missing between the elevator and the tip."""
    section = [(-6.700, .1785, .2165), (-6.766, .1770, .2198), (-6.823, .1760, .2194), (-6.896, .1775, .2170),
               (-6.981, .1820, .2130), (-7.028, .1850, .2095), (-7.084, .1890, .2060), (-7.147, .1940, .2013), (-7.191, .1968, .1974)]
    loop = [(y, hi) for y, _, hi in section] + [(y, lo) for y, lo, _ in reversed(section)]
    ribs = bmesh.new()
    for side in (1, -1):
        add_loft(ribs, [[Vector((side * x, y, z)) for y, z in loop] for x in (2.3765, 2.4058)])
    new_object("TailTipRibs", ribs, "airframe", tag=2, smooth_deg=30)


def close_tail_tip() -> None:
    """Remove a flat sheet that bridged the curved trailing edge of the rudder, and close the tail cone."""
    with world_bmesh(obj("Rudder")) as bm:
        sheet = [f for f in bm.faces if all(abs(v.co.x) < 2e-4 for v in f.verts)]
        bmesh.ops.delete(bm, geom=sheet, context="FACES")
    with world_bmesh(obj("FuselageRear")) as bm:
        edges = [e for e in bm.edges if e.is_boundary and all(v.co.y < -7.95 for v in e.verts)]
        res = bmesh.ops.holes_fill(bm, edges=edges, sides=0)
        for f in res["faces"]:
            f.normal_update()
            if f.normal.dot(f.calc_center_median() - Vector((0, -7.9, .11))) < 0:
                f.normal_flip()
    print(f"[il2m3] rudder sheet: {len(sheet)} faces removed; tail cone: {len(res['faces'])} holes closed")


def close_flap_roots() -> None:
    """The wing skin beside each flap root ended in a saw edge with holes; lay a flush strip behind it."""
    strips = bmesh.new()
    with world_bmesh(obj("ExteriorStatic")) as a, world_bmesh(obj("FlapL")) as b, world_bmesh(obj("FlapR")) as c:
        skin, flaps = BVHTree.FromBMesh(a), {-1: BVHTree.FromBMesh(b), 1: BVHTree.FromBMesh(c)}
        for side in (1, -1):
            for up in (1, -1):
                rows = []
                for k in range(15):
                    y = -1.80 - .74 * k / 14
                    ends = [t.ray_cast(Vector((side * x, y, up * 1.2)), Vector((0, 0, -up)))[0]
                            for t, x in ((skin, .555), (flaps[side], .715))]
                    if ends[0] is None:
                        continue
                    ends[1] = ends[1] or Vector((side * .715, y, rows[-1][2].z))
                    rows.append([ends[0].lerp(ends[1], t) - Vector((0, 0, up * .0015)) for t in (0, .5, .82)])
                for p, q in zip(rows, rows[1:]):
                    for i in range(2):
                        f = strips.faces.new([strips.verts.new(v) for v in (p[i], p[i + 1], q[i + 1], q[i])])
                        f.normal_update()
                        if f.normal.z * up < 0:
                            f.normal_flip()
    bmesh.ops.remove_doubles(strips, verts=strips.verts[:], dist=1e-5)
    new_object("FlapRootStrips", strips, "airframe", tag=1, smooth_deg=40)


def crease_tail_hinges() -> None:
    """Smooth shading ran round the corner into the hinge coves and drew dents along the hinge."""
    for name in ("Fin", "Rudder", "ElevatorL", "ElevatorR", "FlapL", "FlapR", "AileronL", "AileronR"):
        o = obj(name)
        bpy.context.view_layer.objects.active = o
        if o.data.has_custom_normals:
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
        o.data.set_sharp_from_angle(angle=math.radians(28))


def lift_rear_belly() -> None:
    """Spec 0140: lift the saggy rear ventral fuselage keel (y = -3.0..-7.2) by +6..7 cm to match
    FM 30-30 (1954), PD 2-view Il-2M3, and FHC c/n 305401 photos without moving the tailplane,
    fin, wing root, or fixed tailwheel strut."""
    with world_bmesh(obj("FuselageRear")) as bm:
        moved = 0
        for v in bm.verts:
            y, z = v.co.y, v.co.z
            if -7.40 < y < -2.65 and z < 0.08:
                wy_fwd = 1.0 - _smooth(-3.55, -2.65, y)
                wy_aft = _smooth(-7.38, -6.55, y)
                wy = wy_fwd * wy_aft
                wz = 1.0 - _smooth(-0.12, 0.08, z)
                # Slightly stronger lift around y = -6.2 where keel sag peaked at 7.7 cm
                bump = 0.010 * math.exp(-((y + 6.20) / 0.55) ** 2)
                dz = (0.062 + bump) * wy * wz
                if dz > 1e-5:
                    v.co.z += dz
                    moved += 1
        print(f"[il2m3] lifted rear ventral keel: {moved} verts")


def widen_fin_and_rudder() -> None:
    """Spec 0140: broaden vertical fin leading edge (+4.8 cm) and rudder trailing edge (-3.4 cm)
    to match FM 30-30 (1954), keeping the hinge cove (y = -6.86), fin root fillet, and crown fixed."""
    with world_bmesh(obj("Fin")) as bm:
        fm = 0
        for v in bm.verts:
            y, z = v.co.y, v.co.z
            if y > -6.84 and z > 0.95:
                wh = _smooth(-6.84, -6.50, y)
                wz = _smooth(0.95, 1.55, z) * (1.0 - _smooth(1.88, 2.04, z))
                dy = 0.042 * wh * wz
                if dy > 1e-5:
                    v.co.y += dy
                    fm += 1
    with world_bmesh(obj("Rudder")) as bm:
        rm = 0
        for v in bm.verts:
            y, z = v.co.y, v.co.z
            if y < -6.88 and z > 0.25:
                wh = 1.0 - _smooth(-7.28, -6.88, y)
                wz = _smooth(0.25, 0.58, z)
                dy = -0.034 * wh * wz
                if dy < -1e-5:
                    v.co.y += dy
                    rm += 1
    print(f"[il2m3] broadened fin LE ({fm} verts) and rudder TE ({rm} verts)")


def main() -> None:
    args = parse_args()
    open_base("il2m3")
    close_rear_fuselage()
    lift_rear_belly()
    widen_fin_and_rudder()
    extend_stabiliser_to_elevator()
    # IL7: the inlet pipe exists on the starboard wing root only.
    n = delete_faces(obj("ExteriorStatic"), lambda f: -0.95 < f.calc_center_median().x < -0.70
                     and 0.80 < f.calc_center_median().y < 1.65 and f.calc_center_median().z < -0.26
                     and all(-0.90 < v.co.x < -0.71 for v in f.verts))
    print(f"[il2m3] port inlet pipe removed: {n} faces")
    open_top_intake()
    fair_gear_pods()
    close_elevator_ends()
    close_flap_roots()
    crease_tail_hinges()
    build_canopy()
    build_crew_and_tub()
    build_mast()
    # IL1: wingtip cap wound inside out (and any other reversed shell).
    print(f"[il2m3] re-oriented {orient_outward(obj('ExteriorStatic'))} faces")
    close_tail_tip()
    finish("il2m3", args)


if __name__ == "__main__":
    main()
