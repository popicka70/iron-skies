"""Modular exterior fidelity refinements for the Lavochkin La-7 (Spec 0146).

Called by `refine_la7.py` on the frozen `la7_base.blend` scene to eliminate baseline
hallucinated artefacts and match surviving Monino White 27 / Prague Kbely White 77
and 1945 Oborongiz factory manual references:
- EXT-01: Flush recessed rounded-rectangular wing-root leading-edge intakes (replaces
          protruding solid light-grey bricks).
- EXT-02: Single smooth curved flush-contoured side cowl cooling flap per side (replaces
          jagged 4-box stair-stepped gills and protruding black plenum bricks).
- EXT-04: 18 crisp trapezoidal radial front cowling shutter vanes inside nose throat.
- EXT-05: Flush recessed aerodynamic upper-nose ShVAK blast troughs (no protruding pipes).
- EXT-06: Authentic exterior canopy framing (narrow rounded-top armored windscreen frame,
          horizontal side reinforcing bars on windscreen & sliding hood, single rear arch,
          ZERO hallucinated centerline top spine bar).
- EXT-08/10: Fuller VISh-105V rounded ogive spinner, yellow-tipped propeller blades,
          brushed-steel cowl clamping rings, and light silver-grey wheel hubs.

100% original geometry & materials (Protected ADR-0015).
"""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from vvs_refine import add_loft, add_tube, islands, make_material, obj, world_bmesh


def _ensure_mat(o: bpy.types.Object, name: str, color: tuple[float, float, float],
                metallic: float = 0.0, roughness: float = 0.5) -> int:
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = make_material(name, color, metallic=metallic, roughness=roughness)
    for i, m in enumerate(o.data.materials):
        if m and m.name == mat.name:
            return i
    o.data.materials.append(mat)
    return len(o.data.materials) - 1


def _build_bvh(o: bpy.types.Object) -> BVHTree:
    o.data.calc_loop_triangles()
    mw = o.matrix_world
    verts = [mw @ v.co for v in o.data.vertices]
    tris = [(t.vertices[0], t.vertices[1], t.vertices[2]) for t in o.data.loop_triangles]
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def _add_box_bm(bm: bmesh.types.BMesh, center: tuple[float, float, float],
                size: tuple[float, float, float], rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> list[bmesh.types.BMFace]:
    prev = set(bm.faces)
    mat = Matrix.Translation(center) @ Matrix.Rotation(rot_euler[2], 4, "Z") @ Matrix.Rotation(rot_euler[1], 4, "Y") @ Matrix.Rotation(rot_euler[0], 4, "X")
    bmesh.ops.create_cube(bm, size=1.0, matrix=mat @ Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
    return [f for f in bm.faces if f not in prev]


def _sweep_frame_strip(bm: bmesh.types.BMesh, pts: list[Vector], half_w: float, half_t: float,
                       out_fn) -> list[bmesh.types.BMFace]:
    """Sweep a rectangular frame bar along *pts* hugging the outer canopy glass."""
    if len(pts) < 2:
        return []
    rings = []
    n_pts = len(pts)
    for i, p in enumerate(pts):
        if i == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif i == n_pts - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            tang = (pts[i + 1] - pts[i - 1]).normalized()
        out = out_fn(p)
        out = out - tang * out.dot(tang)
        if out.length < 1e-6:
            out = Vector((0.0, 0.0, 1.0))
        else:
            out.normalize()
        side = tang.cross(out).normalized()
        out = side.cross(tang).normalized()
        # 4-point beveled-look frame cross-section sitting slightly proud of glass
        ring = [
            p - side * half_w - out * (half_t * 0.45),
            p + side * half_w - out * (half_t * 0.45),
            p + side * (half_w * 0.88) + out * half_t,
            p - side * (half_w * 0.88) + out * half_t,
        ]
        rings.append([(q.x, q.y, q.z) for q in ring])
    prev = set(bm.faces)
    add_loft(bm, rings, closed=True, cap_start=True, cap_end=True)
    return [f for f in bm.faces if f not in prev]


def rebuild_wing_root_intakes() -> None:
    """EXT-01: Remove protruding solid grey bricks and build flush recessed wing-root intakes."""
    # 1. Remove raw protruding intake blocks from ExteriorStatic (ES isl 22..25)
    es = obj("ExteriorStatic")
    with world_bmesh(es) as bm:
        drop = []
        for comp in islands(bm):
            vs = [v.co for f in comp for v in f.verts]
            ax_min = min(abs(p.x) for p in vs)
            ax_max = max(abs(p.x) for p in vs)
            y_min = min(p.y for p in vs)
            y_max = max(p.y for p in vs)
            z_min = min(p.z for p in vs)
            z_max = max(p.z for p in vs)
            if len(comp) <= 220 and 0.60 < ax_min and ax_max < 0.98 and 0.72 < y_min and y_max < 0.95 and -0.44 < z_min and z_max < -0.26:
                drop.extend(comp)
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")

    wing_bvh = _build_bvh(es)
    hw = obj("ExteriorHardware")
    bore_idx = _ensure_mat(hw, "exhaust_bore", (0.015, 0.015, 0.017), metallic=0.15, roughness=0.90)
    bezel_idx = _ensure_mat(hw, "intake_bezel", (0.14, 0.16, 0.18), metallic=0.35, roughness=0.48)
    vane_idx = _ensure_mat(hw, "metal_strut", (0.48, 0.50, 0.52), metallic=0.72, roughness=0.38)

    with world_bmesh(hw) as bm:
        # Remove old buried intake boxes & vanes (HW isl 89..92)
        drop = []
        for comp in islands(bm):
            vs = [v.co for f in comp for v in f.verts]
            ax_min = min(abs(p.x) for p in vs)
            ax_max = max(abs(p.x) for p in vs)
            y_min = min(p.y for p in vs)
            y_max = max(p.y for p in vs)
            z_min = min(p.z for p in vs)
            z_max = max(p.z for p in vs)
            if len(comp) <= 24 and 0.64 < ax_min and ax_max < 0.96 and 0.76 < y_min and y_max < 0.92 and -0.42 < z_min and z_max < -0.28:
                drop.extend(comp)
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")

        # Sculpt sleek flush rounded-rectangular leading-edge intake bezels + dark recessed throats
        # Matches Kbely la7_kbely_nose_cowling.jpg & Monino la7_monino_front_3q_left.jpg
        n_seg = 24
        for sign in (-1.0, 1.0):
            cx = sign * 0.785
            hw_x = 0.095   # 19 cm total width
            hh_z = 0.028   # 5.6 cm total height (crisp oval-rect slot)
            cz = -0.352

            # Sample wing leading-edge Y right at this station so bezel hugs the wing flush!
            def _le_y(x_pos: float) -> float:
                hit = wing_bvh.ray_cast(Vector((x_pos, 1.40, cz)), Vector((0.0, -1.0, 0.0)), 1.2)[0]
                return float(hit.y) if hit is not None else 0.842

            def _superellipse_pt(ang: float, rx: float, rz: float) -> tuple[float, float]:
                ca, sa = math.cos(ang), math.sin(ang)
                sx = math.copysign(abs(ca) ** 0.45, ca)
                sz = math.copysign(abs(sa) ** 0.45, sa)
                return cx + rx * sx, cz + rz * sz

            # Outer bezel shroud blending back into leading edge, lip sits only +12 mm proud of LE
            outer_rings = []
            for dy_off, scale_x, scale_z in ((-0.036, 1.08, 1.12), (-0.008, 1.05, 1.08), (0.011, 1.02, 1.04), (0.013, 0.94, 0.92), (-0.030, 0.90, 0.86)):
                ring = []
                for k in range(n_seg):
                    ang = math.tau * k / n_seg
                    px, pz = _superellipse_pt(ang, hw_x * scale_x, hh_z * scale_z)
                    py = _le_y(px) + dy_off
                    ring.append((px, py, pz))
                outer_rings.append(ring)
            prev = set(bm.faces)
            add_loft(bm, outer_rings, closed=True, cap_start=False, cap_end=False)
            bezel_faces = [f for f in bm.faces if f not in prev]
            for f in bezel_faces:
                f.material_index = bezel_idx
                f.smooth = True

            # Dark recessed intake throat backing (sits 15 mm recessed behind the lip!)
            y_mid = _le_y(cx)
            throat_rings = []
            for dy_off, sc in ((0.006, 0.92), (-0.024, 0.84)):
                ring = []
                for k in range(n_seg):
                    ang = math.tau * k / n_seg
                    px, pz = _superellipse_pt(ang, hw_x * sc, hh_z * sc)
                    ring.append((px, _le_y(px) + dy_off, pz))
                throat_rings.append(ring)
            prev = set(bm.faces)
            add_loft(bm, throat_rings, closed=True, cap_start=False, cap_end=True)
            throat_faces = [f for f in bm.faces if f not in prev]
            for f in throat_faces:
                f.material_index = bore_idx
                f.smooth = False

            # Recessed dark backing plate + subtle recessed mesh vane
            prev = set(bm.faces)
            vf = _add_box_bm(bm, (cx, y_mid - 0.006, cz), (0.005, 0.024, hh_z * 1.65))
            for f in vf:
                f.material_index = vane_idx

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


def rebuild_cowl_side_flaps_and_shutters() -> None:
    """EXT-02/04/05/08: Replace jagged side cowl gills, black shutters, protruding gun pipes & dark clamp rings."""
    fuse_bvh = _build_bvh(obj("FuselageFront"))
    hw = obj("ExteriorHardware")
    mats = [m.name if m else "" for m in hw.data.materials]

    shutter_idx = _ensure_mat(hw, "cowl_shutter", (0.20, 0.21, 0.23), metallic=0.72, roughness=0.40)
    clamp_idx = _ensure_mat(hw, "cowl_clamp_steel", (0.62, 0.64, 0.66), metallic=0.88, roughness=0.28)
    flap_idx = _ensure_mat(hw, "cowl_flap_metal", (0.17, 0.19, 0.21), metallic=0.22, roughness=0.48)
    bore_idx = _ensure_mat(hw, "exhaust_bore", (0.015, 0.015, 0.017), metallic=0.15, roughness=0.90)
    gun_idx = _ensure_mat(hw, "gun_metal", (0.08, 0.085, 0.092), metallic=0.78, roughness=0.38)

    with world_bmesh(hw) as bm:
        drop = []
        clamp_faces = []
        for comp in islands(bm):
            vs = [v.co for f in comp for v in f.verts]
            ax_min = min(abs(p.x) for p in vs)
            ax_max = max(abs(p.x) for p in vs)
            y_min = min(p.y for p in vs)
            y_max = max(p.y for p in vs)
            z_min = min(p.z for p in vs)
            z_max = max(p.z for p in vs)
            mset = {mats[f.material_index] if f.material_index < len(mats) else "" for f in comp}

            # 1. Remove jagged 4-box side cowl gills + protruding black plenum bricks (EXT-02)
            if ax_min > 0.50 and 0.70 < y_min and y_max < 0.98 and ("cowl_gill" in mset or "exhaust_bore" in mset):
                drop.extend(comp)
                continue
            # 2. Remove old invisible dark front cowl shutter boxes (EXT-04)
            if len(comp) <= 12 and 2.13 < y_min and y_max < 2.20 and ax_max < 0.52 and "dark" in mset:
                drop.extend(comp)
                continue
            # 3. Remove protruding upper-nose ShVAK gun pipes & flat black boxes (EXT-05)
            if ax_max < 0.20 and y_min > 1.78 and z_min > 0.36 and ({"gun_metal", "exhaust_bore", "dark"} & mset):
                drop.extend(comp)
                continue
            # 4. Upgrade the two circumferential metal cowl clamping rings to brushed steel (EXT-08)
            if len(comp) >= 100 and ax_max > 0.60 and (y_max - y_min) < 0.05 and (0.72 < y_min < 1.66):
                clamp_faces.extend(comp)

        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")

        for f in clamp_faces:
            if f.is_valid:
                f.material_index = clamp_idx
                f.smooth = True

        # --- EXT-02: Sleek single curved sheet-metal side cowl cooling flap per side ---
        # Conforms cleanly to FuselageFront cylinder (y = 0.775..0.955, theta = -22..+22 deg)
        # Matches la7_kbely_front_3q_left.jpg & la7_monino_front_3q_left.jpg!
        n_ang = 12
        for sign in (-1.0, 1.0):
            # Subtle dark shadow recess strictly tucked inside trailing lip
            sh_rings = []
            for y_s, dr in ((0.774, -0.002), (0.810, -0.004)):
                ring = []
                for k in range(n_ang):
                    ang = math.radians(-21.0 + 42.0 * k / (n_ang - 1))
                    ca, sa = math.cos(ang), math.sin(ang)
                    hit = fuse_bvh.ray_cast(Vector((sign * 1.2 * ca, y_s, 1.2 * sa)), Vector((-sign * ca, 0.0, -sa)), 1.5)[0]
                    r = math.hypot(hit.x, hit.z) if hit is not None else 0.625
                    ring.append((sign * (r + dr) * ca, y_s, (r + dr) * sa))
                sh_rings.append(ring)
            # Thin curved sheet-metal flap with front hinge flush at y=0.955 and subtle +7 mm open rear lip at y=0.775
            flap_rings = []
            for y_s, dr_out, dr_in in (
                (0.955, 0.003, -0.002),
                (0.895, 0.005, 0.000),
                (0.835, 0.007, 0.002),
                (0.775, 0.010, 0.004),
            ):
                pts_out, pts_in = [], []
                for k in range(n_ang):
                    ang = math.radians(-22.0 + 44.0 * k / (n_ang - 1))
                    ca, sa = math.cos(ang), math.sin(ang)
                    hit = fuse_bvh.ray_cast(Vector((sign * 1.2 * ca, y_s, 1.2 * sa)), Vector((-sign * ca, 0.0, -sa)), 1.5)[0]
                    r = math.hypot(hit.x, hit.z) if hit is not None else 0.625
                    pts_out.append((sign * (r + dr_out) * ca, y_s, (r + dr_out) * sa))
                    pts_in.append((sign * (r + dr_in) * ca, y_s, (r + dr_in) * sa))
                ring = pts_out + list(reversed(pts_in))
                if sign < 0:
                    ring = list(reversed(ring))
                flap_rings.append(ring)
            prev = set(bm.faces)
            add_loft(bm, flap_rings, closed=True, cap_start=True, cap_end=True)
            for f in bm.faces:
                if f not in prev:
                    f.material_index = flap_idx
                    f.smooth = True

            # Dark shadow strip tucked inside rear exit slit of the side cowl flap
            prev = set(bm.faces)
            slit_rings = []
            for y_s in (0.774, 0.788):
                pts_a, pts_b = [], []
                for k in range(n_ang):
                    ang = math.radians(-21.0 + 42.0 * k / (n_ang - 1))
                    ca, sa = math.cos(ang), math.sin(ang)
                    hit = fuse_bvh.ray_cast(Vector((sign * 1.2 * ca, y_s, 1.2 * sa)), Vector((-sign * ca, 0.0, -sa)), 1.5)[0]
                    r = math.hypot(hit.x, hit.z) if hit is not None else 0.625
                    pts_a.append((sign * (r + 0.004) * ca, y_s, (r + 0.004) * sa))
                    pts_b.append((sign * (r - 0.002) * ca, y_s, (r - 0.002) * sa))
                ring = pts_a + list(reversed(pts_b))
                if sign < 0:
                    ring = list(reversed(ring))
                slit_rings.append(ring)
            add_loft(bm, slit_rings, closed=True, cap_start=True, cap_end=True)
            for f in bm.faces:
                if f not in prev:
                    f.material_index = bore_idx

        # --- EXT-04: 18 crisp trapezoidal radial fan-blade front cowling cooling shutters ---
        # Directly matches details/la7_kbely_nose_cowling.jpg!
        n_vanes = 18
        r_in, r_out = 0.255, 0.482
        y_sh = 2.192
        for k in range(n_vanes):
            ang = math.tau * k / n_vanes
            da_in = math.radians(6.2)
            da_out = math.radians(7.2)
            # Pitched radial blade (leading edge forward +9 mm, trailing edge aft -9 mm)
            dy_f, dy_b = +0.009, -0.009
            thick = 0.004
            p0 = Vector((r_in * math.cos(ang - da_in), y_sh + dy_f, r_in * math.sin(ang - da_in)))
            p1 = Vector((r_out * math.cos(ang - da_out), y_sh + dy_f, r_out * math.sin(ang - da_out)))
            p2 = Vector((r_out * math.cos(ang + da_out), y_sh + dy_b, r_out * math.sin(ang + da_out)))
            p3 = Vector((r_in * math.cos(ang + da_in), y_sh + dy_b, r_in * math.sin(ang + da_in)))
            n_v = (p1 - p0).cross(p3 - p0).normalized() * thick
            ring_f = [(p.x, p.y, p.z) for p in (p0, p1, p2, p3)]
            ring_b = [(p.x - n_v.x, p.y - n_v.y, p.z - n_v.z) for p in (p0, p1, p2, p3)]
            prev = set(bm.faces)
            add_loft(bm, [ring_f, ring_b], closed=True, cap_start=True, cap_end=True)
            for f in bm.faces:
                if f not in prev:
                    f.material_index = shutter_idx
                    f.smooth = False

        # --- EXT-05: Flush recessed upper-nose ShVAK 20 mm blast troughs (no protruding pipes) ---
        for sign in (-1.0, 1.0):
            gx = sign * 0.130
            # Sample cowl top height along y = 1.88..2.22 so trough conforms cleanly to cowl curvature
            trough_rings = []
            for ys, hw, dz_top, dz_bot in (
                (1.88, 0.014, 0.002, -0.006),
                (2.02, 0.022, 0.006, -0.010),
                (2.14, 0.024, 0.010, -0.014),
                (2.225, 0.021, 0.006, -0.018),
            ):
                hit = fuse_bvh.ray_cast(Vector((gx, ys, 1.2)), Vector((0.0, 0.0, -1.0)), 1.5)[0]
                zc = float(hit.z) if hit is not None else 0.45
                ring = [
                    (gx - hw, ys, zc + dz_bot),
                    (gx + hw, ys, zc + dz_bot),
                    (gx + hw * 0.78, ys, zc + dz_top),
                    (gx - hw * 0.78, ys, zc + dz_top),
                ]
                trough_rings.append(ring)
            prev = set(bm.faces)
            add_loft(bm, trough_rings, closed=True, cap_start=True, cap_end=True)
            for f in bm.faces:
                if f not in prev:
                    f.material_index = bore_idx
                    f.smooth = True

            # Flush recessed ShVAK barrel tip tucked inside the blast trough mouth (ends at y=2.238)
            hit_m = fuse_bvh.ray_cast(Vector((gx, 2.20, 1.2)), Vector((0.0, 0.0, -1.0)), 1.5)[0]
            zm = (float(hit_m.z) - 0.010) if hit_m is not None else 0.431
            prev = set(bm.faces)
            add_tube(bm, [(gx, 2.02, zm + 0.004), (gx, 2.236, zm)], 0.014, segs=12)
            for f in bm.faces:
                if f not in prev:
                    f.material_index = gun_idx
                    f.smooth = True
            prev = set(bm.faces)
            add_tube(bm, [(gx, 2.230, zm), (gx, 2.239, zm)], 0.009, segs=10)
            for f in bm.faces:
                if f not in prev:
                    f.material_index = bore_idx

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


def rebuild_exterior_canopy_frames() -> None:
    """EXT-06: Rebuild exterior WindscreenFrame, CanopyHoodFrame, and RearCanopyFrame to real La-7 spec.

    Eliminates the hallucinated centerline top longitudinal spine bar and adds the iconic
    narrow rounded-top armored windscreen frame, horizontal side reinforcing bars across
    windscreen and sliding hood, and single intermediate rear canopy arch.
    """
    ws_glass = obj("Canopy")
    hood_glass = obj("CanopyHoodGlass")
    rear_glass = obj("RearCanopyGlass")
    fuse_c = obj("FuselageCenter")

    ws_bvh = _build_bvh(ws_glass)
    hood_bvh = _build_bvh(hood_glass)
    rear_bvh = _build_bvh(rear_glass)
    all_bvh = _build_bvh(ws_glass)

    def _snap(bvh: BVHTree, pt: Vector) -> Vector:
        loc, _, _, _ = bvh.find_nearest(pt)
        return Vector(loc) if loc is not None else pt

    def _sill_pt(bvh: BVHTree, y: float, sign: float) -> Vector:
        best = None
        for k in range(55):
            z = 0.70 - k * 0.005
            h = bvh.ray_cast(Vector((sign * 0.9, y, z)), Vector((-sign, 0.0, 0.0)), 1.0)[0]
            if h is not None and abs(h.x) > 0.05:
                best = Vector((sign * abs(h.x), y, z))
        return best if best is not None else Vector((sign * 0.32, y, 0.48))

    def _arch_pts(bvh: BVHTree, y: float, n: int = 33) -> list[Vector]:
        sl = _sill_pt(bvh, y, -1.0)
        sr = _sill_pt(bvh, y, +1.0)
        z0 = 0.5 * (sl.z + sr.z)
        ctr = Vector((0.0, y, z0))
        pts = []
        for i in range(n):
            th = math.pi * i / (n - 1)
            d = Vector((math.cos(th), 0.0, math.sin(th))).normalized()
            h = bvh.ray_cast(ctr, d, 0.8)[0]
            if h is not None:
                p = Vector((h.x, y, h.z))
            else:
                p = _snap(bvh, ctr + d * 0.36)
                p.y = y
            pts.append(p)
        # Enforce strict L/R symmetry
        half = n // 2
        for i in range(half):
            a, b = pts[i], pts[n - 1 - i]
            ax = 0.5 * (abs(a.x) + abs(b.x))
            az = 0.5 * (a.z + b.z)
            pts[i] = Vector((+ax, y, az))
            pts[n - 1 - i] = Vector((-ax, y, az))
        pts[half] = Vector((0.0, y, pts[half].z))
        return pts

    def _out_canopy(p: Vector) -> Vector:
        return Vector((p.x, 0.0, max(0.05, p.z - 0.46))).normalized()

    def _write_frame(name: str, build_fn) -> None:
        o = obj(name)
        with world_bmesh(o) as bm:
            bm.clear()
            tag = bm.verts.layers.float.new("part_tag")
            build_fn(bm)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            for v in bm.verts:
                v[tag] = 4.0  # tag 4 = Canopy framing
            for f in bm.faces:
                f.smooth = True
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
        o.data.set_sharp_from_angle(angle=math.radians(38.0))

    y_foot = -0.285
    y_bow = -0.686
    y_hood_aft = -1.482
    y_rear_end = -2.225
    z_hbar = 0.725  # Signature La-7 horizontal side reinforcing bar height

    # 1. WindscreenFrame: aft bow, sill perimeter, narrow rounded-top armored front pane frame,
    #    and horizontal side reinforcing bars!
    def _build_ws(bm: bmesh.types.BMesh) -> None:
        # Aft windscreen bow (at y_bow)
        bow = _arch_pts(ws_bvh, y_bow, n=35)
        _sweep_frame_strip(bm, bow, 0.015, 0.011, _out_canopy)

        # Forward foot perimeter rim + side sills
        for sign in (-1.0, 1.0):
            sill = [_sill_pt(ws_bvh, y_bow + (y_foot - y_bow) * i / 10.0, sign) for i in range(11)]
            _sweep_frame_strip(bm, sill, 0.012, 0.010, lambda p, s=sign: Vector((s * 0.85, 0.0, 0.45)).normalized())
        foot = _arch_pts(ws_bvh, y_foot + 0.005, n=21)
        _sweep_frame_strip(bm, foot, 0.011, 0.009, lambda p: Vector((p.x * 0.5, 0.7, 0.6)).normalized())

        # Narrow rounded-top flat bulletproof center pane pillars & upper arch
        # Matches la7_monino_canopy_close.jpg & sim_dcs_la7_pilot_eye_gunsight.jpg
        post_l, post_r = [], []
        for k in range(11):
            t = k / 10.0
            yp = -0.305 + (-0.615 - (-0.305)) * t
            xp = 0.128 * (1.0 - t) + 0.106 * t
            h = ws_bvh.ray_cast(Vector((xp, yp, 1.3)), Vector((0.0, 0.0, -1.0)), 1.5)[0]
            zp = float(h.z) if h is not None else (0.625 + 0.245 * t)
            post_r.append(Vector((+xp, yp, zp)))
            post_l.append(Vector((-xp, yp, zp)))
        _sweep_frame_strip(bm, post_r, 0.015, 0.011, _out_canopy)
        _sweep_frame_strip(bm, post_l, 0.015, 0.011, _out_canopy)

        # Curved top arch bridging left/right bulletproof pillars (rounded crown!)
        top_arch = []
        for k in range(11):
            th = math.pi * k / 10.0
            x_a = 0.106 * math.cos(th)
            y_a = -0.615 - 0.042 * math.sin(th)
            h = ws_bvh.ray_cast(Vector((x_a, y_a, 1.3)), Vector((0.0, 0.0, -1.0)), 1.5)[0]
            z_a = float(h.z) if h is not None else (0.865 + 0.035 * math.sin(th))
            top_arch.append(Vector((x_a, y_a, z_a)))
        _sweep_frame_strip(bm, top_arch, 0.015, 0.011, _out_canopy)

        # Signature horizontal side reinforcing bars bisecting windscreen side panes!
        for sign in (-1.0, 1.0):
            # Start on bulletproof pillar at z ~ z_hbar (t ~ 0.42 -> y ~ -0.435)
            hbar = []
            for k in range(9):
                t = k / 8.0
                yh = -0.435 + (y_bow - (-0.435)) * t
                h = ws_bvh.ray_cast(Vector((sign * 0.9, yh, z_hbar)), Vector((-sign, 0.0, 0.0)), 1.0)[0]
                if h is not None:
                    hbar.append(Vector((sign * abs(h.x), yh, z_hbar)))
            if len(hbar) >= 2:
                # Ensure front endpoint joins the armored pillar cleanly
                p_join = min(post_r if sign > 0 else post_l, key=lambda p: abs(p.z - z_hbar))
                hbar[0] = p_join
                _sweep_frame_strip(bm, hbar, 0.011, 0.009, _out_canopy)

    # 2. CanopyHoodFrame: front sliding bow, rear sliding bow, straight bottom sliding rails,
    #    and matching horizontal side reinforcing bars! ZERO top centerline spine!
    def _build_hood(bm: bmesh.types.BMesh) -> None:
        fwd_bow = _arch_pts(hood_bvh, y_bow - 0.008, n=35)
        aft_bow = _arch_pts(hood_bvh, y_hood_aft + 0.008, n=35)
        _sweep_frame_strip(bm, fwd_bow, 0.014, 0.011, _out_canopy)
        _sweep_frame_strip(bm, aft_bow, 0.015, 0.011, _out_canopy)
        for sign in (-1.0, 1.0):
            sill = [_sill_pt(hood_bvh, y_bow + (y_hood_aft - y_bow) * i / 12.0, sign) for i in range(13)]
            _sweep_frame_strip(bm, sill, 0.013, 0.010, lambda p, s=sign: Vector((s * 0.85, 0.0, 0.40)).normalized())
            # Matching horizontal side bar across sliding hood side glass
            hbar = []
            for k in range(13):
                t = k / 12.0
                yh = y_bow + (y_hood_aft - y_bow) * t
                zh = z_hbar - 0.012 * t
                h = hood_bvh.ray_cast(Vector((sign * 0.9, yh, zh)), Vector((-sign, 0.0, 0.0)), 1.0)[0]
                if h is not None:
                    hbar.append(Vector((sign * abs(h.x), yh, zh)))
            if len(hbar) >= 2:
                _sweep_frame_strip(bm, hbar, 0.011, 0.009, _out_canopy)

    # 3. RearCanopyFrame: front/mid curved arch + smooth teardrop rear rim & bottom sills! ZERO top spine!
    def _build_rear(bm: bmesh.types.BMesh) -> None:
        fwd_bow = _arch_pts(rear_bvh, y_hood_aft - 0.006, n=33)
        mid_bow = _arch_pts(rear_bvh, -1.820, n=31)
        _sweep_frame_strip(bm, fwd_bow, 0.012, 0.010, _out_canopy)
        _sweep_frame_strip(bm, mid_bow, 0.011, 0.009, _out_canopy)
        # Rear teardrop perimeter seam where rear glass meets fuselage spine near dorsal mast
        rear_rim = _arch_pts(rear_bvh, y_rear_end, n=25)
        _sweep_frame_strip(bm, rear_rim, 0.011, 0.009, _out_canopy)
        for sign in (-1.0, 1.0):
            sill = [_sill_pt(rear_bvh, y_hood_aft + (y_rear_end - y_hood_aft) * i / 12.0, sign) for i in range(13)]
            _sweep_frame_strip(bm, sill, 0.012, 0.010, lambda p, s=sign: Vector((s * 0.85, 0.0, 0.40)).normalized())

    _write_frame("WindscreenFrame", _build_ws)
    _write_frame("CanopyHoodFrame", _build_hood)
    _write_frame("RearCanopyFrame", _build_rear)


def refine_spinner_prop_and_hubs() -> None:
    """EXT-08/10: Fuller rounded VISh-105V spinner ogive, yellow prop tips & silver-grey wheel hubs."""
    # 1. Fuller rounded VISh-105V ogive spinner (y_base ~ 2.265, y_tip = 2.791 preserved exact!)
    spin = obj("Spinner")
    with world_bmesh(spin) as bm:
        y_base = 2.265
        y_tip = 2.791
        for v in bm.verts:
            if v.co.y > y_base + 0.02:
                t = max(0.0, min(1.0, (v.co.y - y_base) / (y_tip - y_base)))
                # Gently bloat the conical nose (t in 0.25..0.95) toward authentic blunt ogive
                r_cur = math.hypot(v.co.x, v.co.z)
                if r_cur > 1e-4:
                    boost = 1.0 + 0.16 * math.sin(math.pi * (t ** 0.85)) * (t ** 0.45)
                    v.co.x *= boost
                    v.co.z *= boost
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    spin.data.polygons.foreach_set("use_smooth", [True] * len(spin.data.polygons))

    # 2. Clean straight-edged yellow painted blade tips on VISh-105V PropellerBlades (r > 1.430 m)
    #    Bisect each blade cleanly perpendicular to its radial axis so the paint edge is razor-sharp!
    pb = obj("PropellerBlades")
    tip_idx = _ensure_mat(pb, "prop_tip_yellow", (0.78, 0.56, 0.04), metallic=0.05, roughness=0.42)
    with world_bmesh(pb) as bm:
        # Find each blade island's radial unit vector in the XZ plane and bisect cleanly at r = 1.430 m
        blade_dirs = []
        for comp in islands(bm):
            vs = [v.co for f in comp for v in f.verts]
            far = max(vs, key=lambda p: math.hypot(p.x, p.z))
            r_far = math.hypot(far.x, far.z)
            if r_far > 1.2:
                blade_dirs.append(Vector((far.x / r_far, 0.0, far.z / r_far)))
        for d in blade_dirs:
            # Select only faces/edges/verts belonging to this blade (dot > 0.5)
            b_verts = [v for v in bm.verts if (v.co.x * d.x + v.co.z * d.z) > 1.0]
            b_vset = set(b_verts)
            b_edges = [e for e in bm.edges if e.verts[0] in b_vset and e.verts[1] in b_vset]
            b_faces = [f for f in bm.faces if all(v in b_vset for v in f.verts)]
            if b_faces:
                bmesh.ops.bisect_plane(
                    bm,
                    geom=b_verts + b_edges + b_faces,
                    plane_co=(d.x * 1.430, 0.0, d.z * 1.430),
                    plane_no=(d.x, 0.0, d.z),
                )
        for f in bm.faces:
            c = f.calc_center_median()
            if math.hypot(c.x, c.z) > 1.430:
                f.material_index = tip_idx
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

    # 3. Drop legacy FallbackFloor below hero cockpit wooden floor (z=-0.055) so it never pokes through!
    fb = bpy.data.objects.get("FallbackFloor")
    if fb is not None and fb.type == "MESH":
        with world_bmesh(fb) as bm:
            for v in bm.verts:
                v.co.z -= 0.085

    # 4. Light silver-grey main & tail wheel hubs matching Monino #27 & Kbely #77
    hub_mat = bpy.data.materials.get("metal_hub")
    if hub_mat is not None and hub_mat.use_nodes:
        bsdf = next((n for n in hub_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = (0.44, 0.47, 0.49, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.52
            bsdf.inputs["Roughness"].default_value = 0.42


def seal_wheel_well_keel_and_cooler_mouth() -> None:
    """Reviewer #1 & #4: Add central keel septum sealing side silhouette hole & crisp belly oil cooler mouth."""
    # 1. Central keel bulkhead inside FuselageFront separating port/starboard wheel wells
    #    Eliminates daylight see-through hole in orthographic side silhouette (la7_before-side.png).
    ff = obj("FuselageFront")
    with world_bmesh(ff) as bm:
        tag = bm.verts.layers.float.get("part_tag") or bm.verts.layers.float.new("part_tag")
        prev = set(bm.verts)
        keel_faces = _add_box_bm(bm, (0.0, 0.36, -0.44), (0.036, 0.96, 0.38))
        for v in bm.verts:
            if v not in prev:
                v[tag] = 0.0
        bmesh.ops.recalc_face_normals(bm, faces=keel_faces)

    # 2. Crisp open dark mouth + horizontal cooler louvers on ventral mid-belly oil cooler
    hw = obj("ExteriorHardware")
    bore_idx = _ensure_mat(hw, "exhaust_bore", (0.015, 0.015, 0.017), metallic=0.15, roughness=0.90)
    bezel_idx = _ensure_mat(hw, "intake_bezel", (0.14, 0.16, 0.18), metallic=0.35, roughness=0.48)
    vane_idx = _ensure_mat(hw, "metal_strut", (0.48, 0.50, 0.52), metallic=0.72, roughness=0.38)
    with world_bmesh(hw) as bm:
        # Remove old recessed cooler core & vanes (y in [-1.42, -1.18], z < -0.60)
        drop = []
        for comp in islands(bm):
            vs = [v.co for f in comp for v in f.verts]
            if min(p.y for p in vs) > -1.44 and max(p.y for p in vs) < -1.15 and max(abs(p.x) for p in vs) < 0.24 and min(p.z for p in vs) < -0.60:
                drop.extend(comp)
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")

        # Sleek open oval-rect scoop lip + dark recessed cooler matrix + 3 horizontal guide vanes
        n_seg = 24
        cz_c, hw_x, hh_z = -0.666, 0.148, 0.042
        lip_rings = []
        for y_s, sx, sz in ((-1.33, 1.06, 1.08), (-1.275, 1.02, 1.04), (-1.268, 0.94, 0.92), (-1.33, 0.90, 0.86)):
            ring = []
            for k in range(n_seg):
                a = math.tau * k / n_seg
                ca, sa = math.cos(a), math.sin(a)
                px = hw_x * sx * math.copysign(abs(ca) ** 0.55, ca)
                pz = cz_c + hh_z * sz * math.copysign(abs(sa) ** 0.55, sa)
                ring.append((px, y_s, pz))
            lip_rings.append(ring)
        prev = set(bm.faces)
        add_loft(bm, lip_rings, closed=True, cap_start=False, cap_end=False)
        for f in bm.faces:
            if f not in prev:
                f.material_index = bezel_idx
                f.smooth = True

        # Dark recessed radiator core face + horizontal vanes
        for f in _add_box_bm(bm, (0.0, -1.315, cz_c), (hw_x * 1.82, 0.036, hh_z * 1.72)):
            f.material_index = bore_idx
        for dz in (-0.018, 0.0, +0.018):
            for f in _add_box_bm(bm, (0.0, -1.288, cz_c + dz), (hw_x * 1.74, 0.032, 0.005)):
                f.material_index = vane_idx

        # Straighten dorsal aerial mast from ~16 deg forward lean to authentic ~5.5 deg forward rake (Reviewer #3)
        for comp in islands(bm):
            vs = list({v for f in comp for v in f.verts})
            ys = [v.co.y for v in vs]
            zs = [v.co.z for v in vs]
            xs = [abs(v.co.x) for v in vs]
            if max(xs) < 0.04 and min(ys) > -2.55 and max(ys) < -2.15 and min(zs) > 0.65 and max(zs) > 1.15:
                z_base = min(zs)
                y_base = sum(v.co.y for v in vs if v.co.z < z_base + 0.05) / max(1, sum(1 for v in vs if v.co.z < z_base + 0.05))
                for v in vs:
                    dz_m = max(0.0, v.co.z - z_base)
                    # Authentic ~5.5 deg forward lean instead of excessive ~16 deg lean
                    y_old_c = y_base + dz_m * 0.24
                    y_new_c = y_base + dz_m * 0.095
                    v.co.y += (y_new_c - y_old_c)

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


def refine_wingtips_and_flat_windscreen() -> None:
    """Reviewer #3 & #5: Smooth semi-elliptical wingtips & flat central armored windscreen pane."""
    # 1. Semi-elliptical wingtip rounding on outer 28 cm (|x| in [4.62, 4.90], exact 9.800 m span preserved!)
    es = obj("ExteriorStatic")
    with world_bmesh(es) as bm:
        for v in bm.verts:
            ax = abs(v.co.x)
            if ax > 4.62 and -0.80 < v.co.y < 0.55:
                t = min(1.0, max(0.0, (ax - 4.62) / (4.90 - 4.62)))
                y_mid = 0.04 - 0.14 * t
                # Gently pinch LE/TE chord near the outer tip corners into smooth semi-ellipse
                pinch = 1.0 - 0.22 * (t ** 2.4)
                v.co.y = y_mid + (v.co.y - y_mid) * pinch
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

    # 2. Close white daylight hinge slits on AileronL/R, FlapL/R, and ElevatorL/R (Reviewer #5)
    #    Weld duplicate verts so UV unwrap produces ONE clean smooth island (fixes blocky camo squares!),
    #    force strictly outward normals BEFORE Cycles pos/nrm/AO baking, and gently tuck leading edge!
    for cname in ("AileronL", "AileronR", "FlapL", "FlapR", "ElevatorL", "ElevatorR"):
        co = bpy.data.objects.get(cname)
        if co is None or co.type != "MESH":
            continue
        with world_bmesh(co) as bm:
            if not bm.verts:
                continue
            bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=2e-4)
            y_hi = max(v.co.y for v in bm.verts)
            y_lo = min(v.co.y for v in bm.verts)
            chord = max(0.05, y_hi - y_lo)
            for v in bm.verts:
                u = (v.co.y - y_lo) / chord
                if u > 0.80:
                    w = (u - 0.80) / 0.20
                    v.co.y += 0.008 * (w * w)
                    nbrs = [e.other_vert(v).co.z for e in v.link_edges]
                    if nbrs:
                        z_avg = sum(nbrs) / len(nbrs)
                        v.co.z = v.co.z * (1.0 - 0.20 * w) + z_avg * (0.20 * w)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            # Verify upper-surface normals point +Z (open control-surface shells can invert on recalc!)
            zs = [v.co.z for v in bm.verts]
            z_mid = 0.5 * (min(zs) + max(zs))
            up_nz = [f.normal.z for f in bm.faces if f.calc_center_median().z > z_mid and abs(f.normal.z) > 0.3]
            if up_nz and sum(up_nz) < 0.0:
                bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
            for f in bm.faces:
                f.smooth = True
        if "custom_normal" in co.data.attributes:
            co.data.attributes.remove(co.data.attributes["custom_normal"])
        co.data.polygons.foreach_set("use_smooth", [True] * len(co.data.polygons))
        co.data.set_sharp_from_angle(angle=math.radians(42.0))

    # 3. Extend RearCanopyGlass teardrop aft from y=-1.978 to y=-2.24 (within ~9 cm of dorsal mast!)
    #    and softly recess the FuselageRear dorsal turtledeck directly beneath the new rear glass overlap
    #    so the glass tapers smoothly into the dorsal spine matching Monino #27 & Kbely #77 (Reviewer #3)!
    rcg = obj("RearCanopyGlass")
    with world_bmesh(rcg) as bm:
        y_start = -1.482
        y_old_end = -1.978
        y_new_end = -2.238
        scale_y = (y_new_end - y_start) / (y_old_end - y_start)
        for v in bm.verts:
            if v.co.y < y_start - 1e-4:
                t = max(0.0, min(1.0, (y_start - v.co.y) / (y_start - y_old_end)))
                v.co.y = y_start + (v.co.y - y_start) * scale_y
                # Smooth aerodynamic teardrop taper down toward dorsal spine z ~ 0.745 at y=-2.238
                # Preserves side_profile.toml [-1.85, 0.855] & [-2.10, 0.800] cleanly!
                if v.co.z > 0.56:
                    dz_drop = 0.058 * (t ** 1.65)
                    v.co.z = max(0.54, v.co.z - dz_drop)
                # Gentle aft width taper into spine fairing
                v.co.x *= (1.0 - 0.16 * (t ** 1.5))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    rcg.data.polygons.foreach_set("use_smooth", [True] * len(rcg.data.polygons))

    # Gently lower the old metal hump on FuselageRear directly under the extended rear glazing
    # (y in [-2.28, -2.01], z > 0.68) so the extended RearCanopyGlass sits proud above the deck cleanly
    fr = obj("FuselageRear")
    with world_bmesh(fr) as bm:
        for v in bm.verts:
            if -2.30 < v.co.y < -2.00 and v.co.z > 0.64 and abs(v.co.x) < 0.28:
                wy = max(0.0, min(1.0, (v.co.y - (-2.30)) / 0.24))
                wz = max(0.0, min(1.0, (v.co.z - 0.64) / 0.14))
                v.co.z -= 0.030 * wy * wz
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

    # 4. Flatten central armored windscreen front pane of Canopy (|x| < 0.115, y in [-0.62, -0.29])
    ws = obj("Canopy")
    p_bot = Vector((0.0, -0.300, 0.622))
    p_top = Vector((0.0, -0.625, 0.865))
    plane_n = Vector((0.0, p_top.z - p_bot.z, -(p_top.y - p_bot.y))).normalized()
    if plane_n.y < 0:
        plane_n = -plane_n
    with world_bmesh(ws) as bm:
        for v in bm.verts:
            ax = abs(v.co.x)
            if ax < 0.135 and -0.635 < v.co.y < -0.285 and v.co.z > 0.600:
                w = max(0.0, min(1.0, (0.135 - ax) / 0.035))
                w = w * w * (3.0 - 2.0 * w)
                dist = (v.co - p_bot).dot(plane_n)
                v.co -= plane_n * (dist * w * 0.85)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


def apply_all_exterior_details() -> None:
    seal_wheel_well_keel_and_cooler_mouth()
    refine_wingtips_and_flat_windscreen()
    rebuild_wing_root_intakes()
    rebuild_cowl_side_flaps_and_shutters()
    rebuild_exterior_canopy_frames()
    refine_spinner_prop_and_hubs()
    print("[la7] applied Spec 0146 exterior detail overhaul (keel, cooler, tips, flat ws, intakes, side flaps, shutters, troughs, canopy, prop/spinner/hubs)")
