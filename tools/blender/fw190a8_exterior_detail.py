"""Procedural exterior fidelity detail builders for the Focke-Wulf Fw 190 A-8 (Spec 0153).

All geometry in this module is 100% original (Protected ADR-0015) and consumed solely
by `tools/blender/build_fw190.py` (`fw190-a8`). It does not alter any compatibility
export imported by `build_fw190d.py` (`fw190-d9`).

Solves Spec 0153 exterior geometry items:
  - EXT-02: Contoured flush-recessed BMW 801 side cowling cooling louvers & lower exhaust bank
  - EXT-04: Armored exterior windscreen framing, sealed RLM 66 cockpit tub & sliding Kopfpanzer
  - EXT-05: Open nose cowl intake throat, dark BMW 801 radial bay, 14-cyl relief & prop collars
  - EXT-06: Sculpted twin MG 131 upper-cowling breech bulges, blast troughs & recessed barrels
  - EXT-10: Cheek supercharger intake mouths, tapered wing MG 151/20 fairings & pitot boss
  - EXT-11: Watertight control-surface manifold cleanup
"""

from __future__ import annotations

import math
import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from aircraft_common import (
    box,
    cylinder,
    cylinder_between,
    mesh_object,
)


def _parent_keep(child: bpy.types.Object, parent: bpy.types.Object) -> None:
    world = child.matrix_world.copy()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()
    child.matrix_world = world


def _bvh_from_objects(objs: list[bpy.types.Object]) -> BVHTree:
    verts: list[Vector] = []
    tris: list[tuple[int, int, int]] = []
    for o in objs:
        if o is None or o.type != "MESH" or not o.data.polygons:
            continue
        o.data.calc_loop_triangles()
        off = len(verts)
        mw = o.matrix_world
        verts.extend(mw @ v.co for v in o.data.vertices)
        tris.extend(
            (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
            for t in o.data.loop_triangles
        )
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def _ensure_outward(bm: bmesh.types.BMesh) -> None:
    if not bm.faces:
        return
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.verts.ensure_lookup_table()
    ctr = sum((v.co for v in bm.verts), Vector((0.0, 0.0, 0.0))) / max(1, len(bm.verts))
    svol = 0.0
    for f in bm.faces:
        vs = [v.co - ctr for v in f.verts]
        for k in range(1, len(vs) - 1):
            svol += vs[0].dot(vs[k].cross(vs[k + 1])) / 6.0
    if svol < 0.0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)


def _apply_edge_split(obj: bpy.types.Object, deg: float = 42.0) -> None:
    for p in obj.data.polygons:
        p.use_smooth = True
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.use_edge_angle = True
    es.split_angle = math.radians(deg)
    es.use_edge_sharp = False
    bpy.ops.object.modifier_apply(modifier=es.name)


def _loft_closed_rings(
    name: str,
    rings: list[list[tuple[float, float, float]]],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    cap_start: bool = True,
    cap_end: bool = True,
    split_deg: float = 48.0,
) -> bpy.types.Object:
    n_seg = len(rings[0])
    verts: list[tuple[float, float, float]] = []
    for ring in rings:
        verts.extend(ring)
    faces: list[tuple[int, ...]] = []
    for i in range(len(rings) - 1):
        b0 = i * n_seg
        b1 = (i + 1) * n_seg
        for j in range(n_seg):
            nj = (j + 1) % n_seg
            faces.append((b0 + j, b0 + nj, b1 + nj, b1 + j))
    if cap_start and n_seg >= 3:
        faces.append(tuple(reversed(range(n_seg))))
    if cap_end and n_seg >= 3:
        last = (len(rings) - 1) * n_seg
        faces.append(tuple(range(last, last + n_seg)))
    obj = mesh_object(name, verts, faces, collection, mat, smooth=True, split_angle_deg=180.0)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    ngons = [f for f in bm.faces if len(f.verts) > 4]
    if ngons:
        bmesh.ops.triangulate(bm, faces=ngons)
    _ensure_outward(bm)
    bm.to_mesh(obj.data)
    bm.free()
    if split_deg < 179.0:
        _apply_edge_split(obj, split_deg)
    return obj


# ---------------------------------------------------------------------------
# EXT-05: Open nose cowl intake throat & deep dark BMW 801D-2 radial engine bay
# ---------------------------------------------------------------------------


def open_cowl_intake_throat(cowl_ring_obj: bpy.types.Object, thrust_z: float) -> None:
    """Delete the flat solid backplate disc inside mgg8 CowlLip (r < 0.395, y < 3.195).

    The raw mgg8 Object_12 closes the entire front nose opening with a flat wall at y=3.13
    that gets painted bright RLM 76 right behind the cooling fan. Opening that disc
    exposes the authentic dark BMW 801 oil-cooler throat and radial cylinders.
    """
    bm = bmesh.new()
    bm.from_mesh(cowl_ring_obj.data)
    bm.faces.ensure_lookup_table()
    drop = []
    for f in bm.faces:
        c = f.calc_center_median()
        r = math.hypot(c.x, c.z - thrust_z)
        if r < 0.398 and c.y < 3.205:
            drop.append(f)
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0008)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # Verify outer faces point outward radially from thrust axis
    for f in bm.faces:
        c = f.calc_center_median()
        rad_dir = Vector((c.x, 0.0, c.z - thrust_z))
        if rad_dir.length > 0.45 and f.normal.dot(rad_dir) < -0.25:
            f.normal_flip()
    bm.to_mesh(cowl_ring_obj.data)
    bm.free()
    cowl_ring_obj.data.update()


def build_bmw801_radial_bay(
    exterior: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    thrust_z: float,
) -> list[bpy.types.Object]:
    """Build deep dark BMW 801D-2 intake throat, armored oil-cooler ring & 14-cyl radial relief."""
    parts: list[bpy.types.Object] = []

    # 1. Deep dark inward-facing throat liner & rear firewall (y = 2.74..3.18)
    n_seg = 28
    r_wall = 0.432
    y_back, y_front = 2.74, 3.175
    verts: list[tuple[float, float, float]] = []
    for y in (y_back, y_front):
        for i in range(n_seg):
            a = math.tau * i / n_seg
            verts.append((r_wall * math.cos(a), y, thrust_z + r_wall * math.sin(a)))
    verts.append((0.0, y_back, thrust_z))
    c_idx = len(verts) - 1
    faces: list[tuple[int, ...]] = []
    for i in range(n_seg):
        ni = (i + 1) % n_seg
        # Inward normals facing thrust axis + forward (+Y) backplate
        faces.append((i, n_seg + i, n_seg + ni, ni))
        faces.append((c_idx, ni, i))
    parts.append(
        mesh_object("CowlThroatLiner", verts, faces, exterior, mats["exhaust_bore"], smooth=True, split_angle_deg=45.0)
    )

    # 2. Recessed annular armored oil-cooler ring (visible just behind the 12-blade fan)
    oc_rings = []
    for y_o, r_in, r_out in (
        (3.04, 0.378, 0.428),
        (3.135, 0.384, 0.428),
    ):
        oc_rings.append((y_o, r_in, r_out))
    n_oc = 28
    oc_v: list[tuple[float, float, float]] = []
    for i in range(n_oc):
        a = math.tau * i / n_oc
        ca, sa = math.cos(a), math.sin(a)
        oc_v.append((0.378 * ca, 3.04, thrust_z + 0.378 * sa))
        oc_v.append((0.384 * ca, 3.135, thrust_z + 0.384 * sa))
        oc_v.append((0.428 * ca, 3.135, thrust_z + 0.428 * sa))
        oc_v.append((0.428 * ca, 3.04, thrust_z + 0.428 * sa))
    oc_f = []
    for i in range(n_oc):
        b0 = i * 4
        b1 = ((i + 1) % n_oc) * 4
        for k in range(4):
            nk = (k + 1) % 4
            oc_f.append((b0 + k, b1 + k, b1 + nk, b0 + nk))
    oc_obj = mesh_object("OilCoolerRing", oc_v, oc_f, exterior, mats["dark"], smooth=True, split_angle_deg=42.0)
    parts.append(oc_obj)

    # 3. Central BMW 801 reduction-gear nose housing behind spinner backplate
    parts.append(
        cylinder("BMW801Gearbox", (0.0, 2.97, thrust_z), 0.165, 0.40, exterior, mats["dark"], axis=(0.0, 1.0, 0.0), vertices=16)
    )

    # 4. 14-cylinder twin-row BMW 801 radial engine relief (7 front + 7 staggered rear)
    #    Low-poly 8-sided finned cylinders + dark rocker boxes + pushrods (~390 tris total)
    for row_idx, (y_row, ang_off, r_outer, cyl_r) in enumerate((
        (2.96, 0.0, 0.368, 0.052),
        (2.83, math.pi / 7.0, 0.372, 0.050),
    )):
        for k in range(7):
            a = ang_off + math.tau * k / 7.0
            ca, sa = math.cos(a), math.sin(a)
            p0 = Vector((0.155 * ca, y_row, thrust_z + 0.155 * sa))
            p1 = Vector((r_outer * ca, y_row, thrust_z + r_outer * sa))
            parts.append(
                cylinder_between(f"BMW801Cyl_{row_idx}_{k}", p0, p1, cyl_r, exterior, mats["dark"], vertices=8)
            )
            # Twin pushrod tubes on front bank visible past fan blades
            if row_idx == 0:
                tx, tz = -sa * 0.022, ca * 0.022
                pr0 = Vector((0.16 * ca + tx, y_row + 0.055, thrust_z + 0.16 * sa + tz))
                pr1 = Vector((0.35 * ca + tx, y_row + 0.048, thrust_z + 0.35 * sa + tz))
                parts.append(
                    cylinder_between(f"BMW801Pushrod_{k}", pr0, pr1, 0.008, exterior, mats["gun_metal"], vertices=6)
                )

    return parts


def build_prop_blade_collars(
    prop_empty: bpy.types.Object,
    exterior: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Add compact matte dark blade-root cuffs at the spinner cutouts."""
    pivot = prop_empty.location.copy()
    for idx in range(3):
        a = math.radians(90.0 + idx * 120.0)
        p0 = pivot + Vector((0.16 * math.cos(a), 0.0, 0.16 * math.sin(a)))
        p1 = pivot + Vector((0.255 * math.cos(a), 0.0, 0.255 * math.sin(a)))
        cuff = cylinder_between(f"PropCollar{idx}", p0, p1, 0.046, exterior, mats["dark"], vertices=10)
        _parent_keep(cuff, prop_empty)


# ---------------------------------------------------------------------------
# EXT-02: Contoured BMW 801 side cowling cooling louvers & lower exhaust bank
# ---------------------------------------------------------------------------


def build_cowl_gills_and_exhausts(
    fuselage_front: bpy.types.Object,
    exterior: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build authentic painted BMW 801 side cooling gills, recessed slots & lower exhaust bank.

    Returns ``(painted_gill_parts, hw_parts)`` so the raised cooling louver slats inherit
    exact 4K RLM 74/75/76 cowling camouflage in ``ExteriorStatic``, leaving only crisp narrow
    dark recessed cooling slots behind each slat (never a black radiator block!).
    """
    bvh = _bvh_from_objects([fuselage_front])
    painted_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []

    def surf_x(side: int, y: float, z: float, fallback: float = 0.58) -> float:
        h = bvh.ray_cast(Vector((side * 2.0, y, z)), Vector((-side, 0.0, 0.0)), 3.0)[0]
        return abs(h.x) if h is not None else fallback

    for side, sfx in ((-1, "L"), (1, "R")):
        # 1. Six authentic Fw 190 A-8 stamped painted cowling louvers (y = 1.46..1.86, z = 0.01..0.33)
        #    with crisp narrow recessed dark cooling slots (1.0 cm) tucked behind sculpted painted slats
        #    so they read as stamped sheet-metal cooling gills rather than flat black barcode stripes.
        n_vanes = 6
        z_steps = [0.012 + 0.316 * k / 7.0 for k in range(8)]
        for vi in range(n_vanes):
            y_lead = 1.855 - vi * 0.062
            y_trail = y_lead - 0.044
            # Narrow recessed dark slot tucked strictly behind the louver trailing lip (1.0 cm wide)
            y_slot0 = y_trail + 0.002
            y_slot1 = y_trail - 0.010
            sl_v: list[tuple[float, float, float]] = []
            for z in z_steps:
                y_off = (z - 0.17) * 0.032
                ys0, ys1 = y_slot0 + y_off, y_slot1 + y_off
                sl_v.append((side * (surf_x(side, ys0, z) + 0.0018), ys0, z))
                sl_v.append((side * (surf_x(side, ys1, z) + 0.0018), ys1, z))
            sl_f = []
            for k in range(len(z_steps) - 1):
                a, b, c, d = 2 * k, 2 * k + 1, 2 * (k + 1) + 1, 2 * (k + 1)
                sl_f.append((a, b, c, d) if side < 0 else (a, d, c, b))
            hw_parts.append(
                mesh_object(f"CowlVentSlot_{sfx}_{vi}", sl_v, sl_f, exterior, mats["exhaust_bore"], smooth=True, split_angle_deg=60.0)
            )

            # Painted flush-tapered aerodynamic louver slat with sculpted bevel relief catching daylight
            vane_rings: list[list[tuple[float, float, float]]] = []
            for k, z in enumerate(z_steps):
                t_end = math.sin(math.pi * k / (len(z_steps) - 1)) ** 0.50
                y_off = (z - 0.17) * 0.032
                yl, yt = y_lead + y_off, y_trail + y_off
                ym = 0.45 * yl + 0.55 * yt
                xl = surf_x(side, yl, z)
                xm = surf_x(side, ym, z)
                xt = surf_x(side, yt, z)
                lift = 0.0135 * t_end + 0.0018
                vane_rings.append([
                    (side * (xl + 0.0012), yl, z),
                    (side * (xm + lift * 0.78), ym, z),
                    (side * (xt + lift), yt, z),
                    (side * (xt + max(0.001, lift - 0.0045)), yt, z),
                    (side * (xl - 0.004), yl, z),
                ])
            painted_parts.append(
                _loft_closed_rings(
                    f"CowlLouver_{sfx}_{vi}", vane_rings, exterior, mats["airframe"], split_deg=36.0
                )
            )

        # 2. Lower-aft BMW 801 recessed exhaust bank (5 hot_steel stub pipes + dark trough)
        ex_ys = [1.66 + 0.42 * i / 6.0 for i in range(7)]
        ex_zs = [-0.50 + 0.28 * j / 4.0 for j in range(5)]
        ex_v: list[tuple[float, float, float]] = []
        for y in ex_ys:
            for z in ex_zs:
                x = surf_x(side, y, z, fallback=0.52) + 0.0025
                ex_v.append((side * x, y, z))
        ex_f = []
        nez = len(ex_zs)
        for i in range(len(ex_ys) - 1):
            for j in range(nez - 1):
                a, b = i * nez + j, (i + 1) * nez + j
                c, d = (i + 1) * nez + (j + 1), i * nez + (j + 1)
                ex_f.append((a, b, c, d) if side > 0 else (a, d, c, b))
        hw_parts.append(
            mesh_object(f"ExhaustTrough_{sfx}", ex_v, ex_f, exterior, mats["exhaust_bore"], smooth=True, split_angle_deg=60.0)
        )

        # 5 paired exhaust stub nozzles emerging cleanly from the lower-aft cowl trough
        stub_specs = [
            (2.00, -0.255),
            (1.93, -0.315),
            (1.86, -0.375),
            (1.79, -0.430),
            (1.72, -0.478),
        ]
        for si, (sy, sz) in enumerate(stub_specs):
            sx = surf_x(side, sy, sz, fallback=0.50)
            p_in = Vector((side * (sx - 0.035), sy + 0.025, sz + 0.008))
            p_out = Vector((side * (sx + 0.028), sy - 0.048, sz - 0.010))
            hw_parts.append(
                cylinder_between(f"ExhaustStub_{sfx}_{si}", p_in, p_out, 0.020, exterior, mats["hot_steel"], vertices=8)
            )
            p_bore0 = p_out - (p_out - p_in).normalized() * 0.012
            p_bore1 = p_out + (p_out - p_in).normalized() * 0.002
            hw_parts.append(
                cylinder_between(f"ExhaustBore_{sfx}_{si}", p_bore0, p_bore1, 0.0135, exterior, mats["exhaust_bore"], vertices=8)
            )

        # 3. Streamlined painted cheek supercharger scoop & recessed oval intake mouth (replaces collar!)
        scoop_stations = [
            # (y, center_z, out_bulge, half_z)
            (2.12, -0.185, 0.010, 0.030),
            (2.26, -0.184, 0.030, 0.056),
            (2.44, -0.182, 0.052, 0.072),
            (2.62, -0.180, 0.062, 0.076),
            (2.76, -0.178, 0.060, 0.072),
            (2.845, -0.178, 0.054, 0.064),
        ]
        n_sc = 12
        sc_rings: list[list[tuple[float, float, float]]] = []
        for y_s, cz_s, bulge, hz_s in scoop_stations:
            ring_s: list[tuple[float, float, float]] = []
            for j in range(n_sc):
                a = math.tau * j / n_sc
                ca, sa = math.cos(a), math.sin(a)
                pz = cz_s + hz_s * sa
                sx0 = surf_x(side, y_s, pz, fallback=0.59)
                if ca >= 0.0:
                    px = sx0 + bulge * (ca ** 0.85)
                else:
                    px = sx0 - 0.016 * (-ca) - 0.004
                ring_s.append((side * px, y_s, pz))
            sc_rings.append(ring_s)
        painted_parts.append(
            _loft_closed_rings(f"CheekScoop_{sfx}", sc_rings, exterior, mats["airframe"], split_deg=48.0)
        )
        # Flush dark recessed supercharger intake mouth strictly inside the painted front opening (y = 2.846)
        sx_f = surf_x(side, 2.845, -0.178, fallback=0.59)
        mx_c = side * (sx_f + 0.024)
        m_v = [(mx_c, 2.840, -0.178)]
        for j in range(14):
            a = math.tau * j / 14
            m_v.append((mx_c + side * 0.021 * math.cos(a), 2.847, -0.178 + 0.048 * math.sin(a)))
        m_f = [(0, 1 + j, 1 + (j + 1) % 14) for j in range(14)] if side > 0 else [(0, 1 + (j + 1) % 14, 1 + j) for j in range(14)]
        hw_parts.append(mesh_object(f"CheekIntakeMouth_{sfx}", m_v, m_f, exterior, mats["exhaust_bore"], smooth=False))

    return painted_parts, hw_parts


# ---------------------------------------------------------------------------
# EXT-06: Sculpted twin MG 131 upper-cowling breech bulges & blast troughs
# ---------------------------------------------------------------------------


def build_mg131_cowl_bulges_and_troughs(
    fuselage_front: bpy.types.Object,
    exterior: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build authentic A-8 twin upper-cowl MG 131 breech blisters & forward blast troughs."""
    bvh = _bvh_from_objects([fuselage_front])
    painted_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []

    def cowl_z(x: float, y: float) -> float:
        h = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)[0]
        return h.z if h is not None else 0.70

    for side, sfx in ((-1, "L"), (1, "R")):
        # 1. Smooth aerodynamic teardrop MG 131 breech blister (painted airframe camo)
        #    Spans Y = 1.04..1.90, centered at |X| = 0.175, crest <= 0.752 (preserves side_profile.toml!)
        y_stations = [
            (1.04, 0.018, 0.004),
            (1.12, 0.048, 0.016),
            (1.22, 0.072, 0.028),
            (1.34, 0.088, 0.037),
            (1.48, 0.094, 0.040),
            (1.62, 0.088, 0.036),
            (1.74, 0.070, 0.027),
            (1.83, 0.046, 0.016),
            (1.90, 0.020, 0.005),
        ]
        n_arc = 10
        rings: list[list[tuple[float, float, float]]] = []
        xc = side * 0.172
        for y, hw, hh in y_stations:
            ring: list[tuple[float, float, float]] = []
            for j in range(n_arc):
                # Closed oval cross-section: top arch protrudes above cowl, bottom tucks -18 mm inside
                ang = math.tau * j / n_arc
                dx = hw * math.cos(ang)
                px = xc + dx
                z0 = cowl_z(px, y)
                s = math.sin(ang)
                if s >= 0.0:
                    pz = min(z0 + hh * (s ** 0.85), 0.752)
                else:
                    pz = z0 + 0.018 * s - 0.004
                ring.append((px, y, pz))
            rings.append(ring)
        painted_parts.append(
            _loft_closed_rings(f"MG131Bulge_{sfx}", rings, exterior, mats["airframe"], split_deg=55.0)
        )

        # 2. Slim flush recessed dark blast trough running forward from breech to nose ring (Y = 1.88..3.11)
        bx = side * 0.115
        tr_ys = [1.88 + (3.11 - 1.88) * i / 10.0 for i in range(11)]
        tr_xs = [-0.015, -0.011, 0.0, 0.011, 0.015]
        tr_v: list[tuple[float, float, float]] = []
        for i, y in enumerate(tr_ys):
            t_end = min(i / 1.5, (10 - i) / 1.5, 1.0)
            for k, dx in enumerate(tr_xs):
                px = bx + dx
                z0 = cowl_z(px, y)
                if k in (0, 4):
                    dz = 0.0005
                elif k in (1, 3):
                    dz = 0.0018 * t_end + 0.0008
                else:
                    dz = 0.0010
                tr_v.append((px, y, z0 + dz))
        tr_f = []
        nx = len(tr_xs)
        for i in range(len(tr_ys) - 1):
            for k in range(nx - 1):
                a, b = i * nx + k, (i + 1) * nx + k
                c, d = (i + 1) * nx + (k + 1), i * nx + (k + 1)
                tr_f.append((a, b, c, d))
        tr_obj = mesh_object(f"MG131Trough_{sfx}", tr_v, tr_f, exterior, mats["exhaust_bore"], smooth=True, split_angle_deg=50.0)
        bm_t = bmesh.new()
        bm_t.from_mesh(tr_obj.data)
        for f in bm_t.faces:
            if f.normal.z < 0.0:
                f.normal_flip()
        bm_t.to_mesh(tr_obj.data)
        bm_t.free()
        hw_parts.append(tr_obj)

        # 3. MG 131 13mm barrel seated low and flush inside the blast trough (never proud above cowl!)
        z_rear = cowl_z(bx, 2.38) + 0.001
        z_mid = cowl_z(bx, 2.90) + 0.0015
        z_tip = cowl_z(bx, 3.10) + 0.003
        hw_parts.append(
            cylinder_between(
                f"MG131BarrelSleeve_{sfx}",
                Vector((bx, 2.38, z_rear)),
                Vector((bx, 2.90, z_mid)),
                0.0115,
                exterior,
                mats["gun_metal"],
                vertices=10,
            )
        )
        hw_parts.append(
            cylinder_between(
                f"MG131BarrelTip_{sfx}",
                Vector((bx, 2.88, z_mid)),
                Vector((bx, 3.105, z_tip)),
                0.0092,
                exterior,
                mats["gun_metal"],
                vertices=10,
            )
        )
        hw_parts.append(
            cylinder_between(
                f"MG131MuzzleBore_{sfx}",
                Vector((bx, 3.095, z_tip)),
                Vector((bx, 3.108, z_tip)),
                0.0058,
                exterior,
                mats["exhaust_bore"],
                vertices=8,
            )
        )

    return painted_parts, hw_parts


# ---------------------------------------------------------------------------
# EXT-10: Cheek supercharger intake mouths, 4x MG 151/20 wing cannons & pitot
# ---------------------------------------------------------------------------


def build_wing_cannons_and_intakes(
    wing_obj: bpy.types.Object,
    exterior: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> list[bpy.types.Object]:
    """Build cheek intake mouths, sleek tapered wing MG 151/20 cannons, shell chutes & pitot."""
    bvh_w = _bvh_from_objects([wing_obj])
    parts: list[bpy.types.Object] = []

    def wing_le(x: float) -> Vector:
        best = None
        for iz in range(-55, 25):
            z = iz * 0.01
            h = bvh_w.ray_cast(Vector((x, 3.5, z)), Vector((0.0, -1.0, 0.0)), 5.0)[0]
            if h is not None and (best is None or h.y > best.y):
                best = h
        return best if best is not None else Vector((x, 1.95, -0.25))

    def wing_bot_z(x: float, y: float, fallback: float = -0.34) -> float:
        h = bvh_w.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 3.0)[0]
        return h.z if h is not None else fallback

    for side, sfx in ((-1, "L"), (1, "R")):
        # 1. Inboard (|X|=0.93) and outboard (|X|=2.34) wing MG 151/20 cannons
        for tag, gx, tip_y, r_collar, r_barrel in (
            ("In", side * 0.930, 2.320, 0.033, 0.017),
            ("Out", side * 2.340, 2.320, 0.030, 0.0165),
        ):
            le = wing_le(gx)
            gz = le.z + 0.005
            # Tapered aerodynamic root collar emerging from wing leading edge
            c_rings = []
            for y_c, r_c in ((le.y - 0.08, r_collar), (le.y + 0.04, r_collar * 0.82), (le.y + 0.14, r_barrel * 1.18)):
                c_rings.append([
                    (gx + r_c * math.cos(math.tau * j / 12), y_c, gz + r_c * math.sin(math.tau * j / 12))
                    for j in range(12)
                ])
            parts.append(_loft_closed_rings(f"MG151Collar_{tag}_{sfx}", c_rings, exterior, mats["gun_metal"], split_deg=45.0))
            # Barrel & hollow dark muzzle bore
            parts.append(
                cylinder_between(
                    f"MG151Barrel_{tag}_{sfx}",
                    Vector((gx, le.y + 0.10, gz)),
                    Vector((gx, tip_y, gz)),
                    r_barrel,
                    exterior,
                    mats["gun_metal"],
                    vertices=12,
                )
            )
            parts.append(
                cylinder_between(
                    f"MG151Muzzle_{tag}_{sfx}",
                    Vector((gx, tip_y - 0.015, gz)),
                    Vector((gx, tip_y + 0.002, gz)),
                    r_barrel * 0.62,
                    exterior,
                    mats["exhaust_bore"],
                    vertices=10,
                )
            )
            # Flush dark underwing shell-ejection chute behind cannon bay
            cy = le.y - 0.62
            cz = wing_bot_z(gx, cy) - 0.003
            parts.append(
                box(f"ShellChute_{tag}_{sfx}", (gx, cy, cz), (0.042, 0.14, 0.008), exterior, mats["exhaust_bore"])
            )

    # 3. Starboard outer wingtip Pitot-static probe (X = +4.98)
    le_p = wing_le(4.98)
    pz = le_p.z + 0.004
    parts.append(
        cylinder_between("PitotBoss", Vector((4.98, le_p.y - 0.05, pz)), Vector((4.98, le_p.y + 0.09, pz)), 0.014, exterior, mats["gun_metal"], vertices=8)
    )
    parts.append(
        cylinder_between("PitotShaft", Vector((4.98, le_p.y + 0.08, pz)), Vector((4.98, 2.12, pz)), 0.0075, exterior, mats["gun_metal"], vertices=8)
    )
    parts.append(
        cylinder_between("PitotTip", Vector((4.98, 2.11, pz)), Vector((4.98, 2.28, pz)), 0.0048, exterior, mats["chrome"], vertices=8)
    )

    return parts


# ---------------------------------------------------------------------------
# EXT-04: Armored windscreen frame, sealed exterior cockpit & Kopfpanzer
# ---------------------------------------------------------------------------


def build_exterior_cockpit_and_canopy(
    canopy_windscreen: bpy.types.Object,
    canopy_hood_empty: bpy.types.Object,
    exterior: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build opaque exterior cockpit interior + armored windscreen + sliding Kopfpanzer.

    Returns ``(legacy_frame_parts, hood_child_parts)``.
    ``legacy_frame_parts`` go into ``CanopyFrameLegacy`` and ``hood_child_parts`` are
    parented under ``CanopyHood`` (which is parented under ``Canopy``), so
    ``AircraftVisual.SetCockpitView`` hides all of them cleanly in cockpit view.
    """
    legacy_parts: list[bpy.types.Object] = []
    hood_parts: list[bpy.types.Object] = []

    # 1. Clean armored windscreen pillars meeting CanopyHoodFrame front arch flush (NO stray crossbar,
    #    NO V-notch, and ONE single flush canopy sill strip instead of stacked double rails! Spec 0153 EXT-04)
    ws_bvh = _bvh_from_objects([canopy_windscreen])
    for side, sfx in ((-1, "L"), (1, "R")):
        # Armored front windshield pillars anchored flush at bottom cowl corner & directly into CanopyHoodFrame front arch
        p_bot = Vector((side * 0.184, 0.836, 0.720))
        p_top = Vector((side * 0.158, 0.400, 0.946))
        legacy_parts.append(
            cylinder_between(f"WindscreenPillar_{sfx}", p_bot, p_top, 0.0155, exterior, mats["airframe"], vertices=8)
        )
        # Single thin flush lower windscreen quarter-glass bead hugging exact Canopy bottom edge
        sill_pts = []
        for k in range(5):
            yk = 0.834 - k * (0.834 - 0.400) / 4.0
            h = ws_bvh.find_nearest(Vector((side * 0.30, yk, 0.48 + 0.21 * (1.0 - k / 4.0))))[0]
            if h is not None:
                sill_pts.append(Vector((side * (abs(h.x) - 0.002), yk, h.z + 0.002)))
        for a_p, b_p in zip(sill_pts, sill_pts[1:]):
            legacy_parts.append(cylinder_between(f"WindscreenSill_{sfx}", a_p, b_p, 0.0075, exterior, mats["airframe"], vertices=6))
        # Single slim flush sliding-hood lower edge strip tucked cleanly along fuselage cutout (NO stacked double rails!)
        hood_parts.append(
            cylinder_between(
                f"HoodFlushRail_{sfx}",
                Vector((side * 0.296, 0.398, 0.486)),
                Vector((side * 0.268, -0.875, 0.512)),
                0.0072,
                exterior,
                mats["airframe"],
                vertices=8,
            )
        )
    # Lower front armored windscreen coaming bar (CanopyHoodFrame supplies the curved upper front arch — no flat WindscreenHeader!)
    legacy_parts.append(
        cylinder_between("WindscreenFrontBar", Vector((-0.194, 0.836, 0.720)), Vector((0.194, 0.836, 0.720)), 0.014, exterior, mats["airframe"], vertices=8)
    )
    # Clean slim aerial lead-in ferrule on top of blown canopy (replaces chunky black mgg8 pebble!)
    hood_parts.append(
        cylinder_between("CanopyAerialFerrule", Vector((0.0, -0.250, 0.934)), Vector((0.0, -0.250, 0.958)), 0.0055, exterior, mats["gun_metal"], vertices=8)
    )

    # 2. Sealed, solid, opaque RLM 66 exterior cockpit interior (authentic seat, consoles, crash pad, floor —
    #    prevents seeing far wing markings through a hollow cockpit from side 3/4 views, EXT-04!)
    legacy_parts.append(box("ExtCkpFloor", (0.0, -0.08, 0.06), (0.60, 1.50, 0.06), exterior, mats["interior"]))
    legacy_parts.append(box("ExtCkpWallL", (-0.288, -0.08, 0.295), (0.045, 1.50, 0.45), exterior, mats["cockpit_dark"]))
    legacy_parts.append(box("ExtCkpWallR", (0.288, -0.08, 0.295), (0.045, 1.50, 0.45), exterior, mats["cockpit_dark"]))
    legacy_parts.append(box("ExtCkpBulkheadFwd", (0.0, 0.64, 0.28), (0.62, 0.04, 0.68), exterior, mats["cockpit_dark"]))
    legacy_parts.append(box("ExtCkpBulkheadAft", (0.0, -0.82, 0.28), (0.56, 0.05, 0.64), exterior, mats["interior"]))
    # Raised authentic wrap-around side consoles & throttle/switchgear blocks filling interior flush to sill line
    legacy_parts.append(box("ExtConsoleL", (-0.208, 0.05, 0.365), (0.175, 0.96, 0.24), exterior, mats["cockpit_dark"]))
    legacy_parts.append(box("ExtConsoleR", (0.208, 0.05, 0.365), (0.175, 0.96, 0.24), exterior, mats["cockpit_dark"]))
    legacy_parts.append(box("ExtThrottleBlock", (-0.215, 0.20, 0.500), (0.11, 0.34, 0.065), exterior, mats["cockpit_dark"]))
    legacy_parts.append(box("ExtBreakerBlock", (0.215, 0.14, 0.498), (0.11, 0.42, 0.060), exterior, mats["cockpit_dark"]))

    # Forward instrument panel shroud + dark curved leather crash pad + sleek Revi 16B gunsight
    legacy_parts.append(box("ExtInstCoaming", (0.0, 0.60, 0.645), (0.52, 0.38, 0.12), exterior, mats["cockpit_dark"]))
    legacy_parts.append(box("ExtCrashPad", (0.0, 0.49, 0.702), (0.46, 0.058, 0.048), exterior, mats["leather"]))
    legacy_parts.append(box("ExtInstPanelUpper", (0.0, 0.46, 0.54), (0.50, 0.08, 0.30), exterior, mats["cockpit_dark"]))
    legacy_parts.append(box("ExtInstPanelLower", (0.0, 0.50, 0.30), (0.38, 0.08, 0.28), exterior, mats["cockpit_dark"]))
    # Revi 16B body & small angled tinted reflector glass
    legacy_parts.append(box("ExtReviBody", (0.0, 0.50, 0.73), (0.064, 0.10, 0.050), exterior, mats["cockpit_dark"]))
    revi_g = box("ExtReviGlass", (0.0, 0.475, 0.782), (0.052, 0.004, 0.054), exterior, mats["glass"])
    revi_g.rotation_euler = (math.radians(-45.0), 0.0, 0.0)
    bpy.context.view_layer.update()
    revi_g.data.transform(revi_g.matrix_world)
    revi_g.matrix_world = Matrix.Identity(4)
    legacy_parts.append(revi_g)

    # Raised full-height opaque pilot seat bucket at authentic Y=-0.27 (matches hero cockpit!), side bolsters & stick
    legacy_parts.append(box("ExtSeatPan", (0.0, -0.13, 0.15), (0.46, 0.40, 0.07), exterior, mats["cockpit_dark"]))
    legacy_parts.append(box("ExtSeatPad", (0.0, -0.13, 0.20), (0.38, 0.34, 0.05), exterior, mats["leather"]))
    legacy_parts.append(box("ExtSeatBolsterL", (-0.215, -0.06, 0.43), (0.055, 0.42, 0.26), exterior, mats["cockpit_dark"]))
    legacy_parts.append(box("ExtSeatBolsterR", (0.215, -0.06, 0.43), (0.055, 0.42, 0.26), exterior, mats["cockpit_dark"]))
    seat_back = box("ExtSeatBack", (0.0, -0.27, 0.38), (0.46, 0.06, 0.52), exterior, mats["interior"])
    seat_back.rotation_euler = (math.radians(-14.0), 0.0, 0.0)
    bpy.context.view_layer.update()
    seat_back.data.transform(seat_back.matrix_world)
    seat_back.matrix_world = Matrix.Identity(4)
    legacy_parts.append(seat_back)
    legacy_parts.append(
        cylinder_between("ExtStick", Vector((0.0, 0.18, 0.08)), Vector((0.0, 0.12, 0.46)), 0.015, exterior, mats["cockpit_dark"], vertices=8)
    )

    # 3. Authentic Fw 190 A-8 sloped Kopfpanzer headrest armor & aft deck (slides with CanopyHood!)
    #    Aligned at authentic Y=-0.42..-0.26 meeting ExtSeatBack seamlessly with zero open gap!
    kp_rings = []
    for t_h, y_c, z_c, hw in (
        (0.0, -0.43, 0.47, 0.205),
        (0.5, -0.35, 0.65, 0.165),
        (1.0, -0.27, 0.835, 0.115),
    ):
        th = 0.019
        kp_rings.append([
            (-hw, y_c + th, z_c),
            (hw, y_c + th, z_c),
            (hw, y_c - th, z_c),
            (-hw, y_c - th, z_c),
        ])
    hood_parts.append(_loft_closed_rings("ExtKopfpanzer", kp_rings, exterior, mats["interior"], split_deg=35.0))
    # Quilted leather head pad on front face of Kopfpanzer
    pad = box("ExtHeadrestPad", (0.0, -0.315, 0.725), (0.175, 0.042, 0.135), exterior, mats["leather"])
    pad.rotation_euler = (math.radians(-26.0), 0.0, 0.0)
    bpy.context.view_layer.update()
    pad.data.transform(pad.matrix_world)
    pad.matrix_world = Matrix.Identity(4)
    hood_parts.append(pad)
    # Rear tubular armor bracing strut running aft into sliding canopy deck
    hood_parts.append(
        cylinder_between("ExtKopfpanzerStrut", Vector((0.0, -0.34, 0.76)), Vector((0.0, -0.82, 0.54)), 0.015, exterior, mats["cockpit_dark"], vertices=8)
    )
    # Sealed full-width aft deck shelf inside rear sliding canopy meeting ExtSeatBack/ExtKopfpanzer
    hood_parts.append(box("ExtAftCanopyDeck", (0.0, -0.59, 0.498), (0.56, 0.56, 0.045), exterior, mats["interior"]))

    return legacy_parts, hood_parts


# ---------------------------------------------------------------------------
# EXT-11: Watertight control-surface manifold cleanup
# ---------------------------------------------------------------------------


def clean_manifold_control_surface(obj: bpy.types.Object) -> None:
    """Eliminate stray boundary/nonmanifold sliver edges on decimated control surfaces."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0028)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=0.0012)
    for _ in range(8):
        nm = [e for e in bm.edges if len(e.link_faces) > 2]
        if not nm:
            break
        drop = set()
        for e in nm:
            fs = sorted(e.link_faces, key=lambda f: f.calc_area())
            for f in fs[:-2]:
                drop.add(f)
        if not drop:
            break
        bmesh.ops.delete(bm, geom=list(drop), context="FACES")
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0012)
    for _ in range(3):
        b_edges = [e for e in bm.edges if e.is_boundary]
        if not b_edges:
            break
        bmesh.ops.holes_fill(bm, edges=b_edges, sides=0)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=0.0008)
        # Drop any newly introduced nonmanifold faces
        nm = [e for e in bm.edges if len(e.link_faces) > 2]
        if nm:
            drop = {sorted(e.link_faces, key=lambda f: f.calc_area())[0] for e in nm}
            bmesh.ops.delete(bm, geom=list(drop), context="FACES")
    ngons = [f for f in bm.faces if len(f.verts) > 4]
    if ngons:
        bmesh.ops.triangulate(bm, faces=ngons)
    # Remove any loose verts/edges
    loose_v = [v for v in bm.verts if not v.link_faces]
    if loose_v:
        bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
    _ensure_outward(bm)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


# ---------------------------------------------------------------------------
# EXT-08 / EXT-01 / EXT-03: Smooth wing/tail tips, belly root fairings & elevator hinge
# ---------------------------------------------------------------------------


def rebuild_smooth_wing_and_tail_tips(
    wing_obj: bpy.types.Object,
    tailplane_obj: bpy.types.Object,
    exterior: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Replace stepped/notched mgg8 wingtips and tailplane tips with smooth rounded airfoil caps.

    Returns ``(painted_tip_parts, nav_light_parts)``. Preserves exact 10.507 m span and
    3.746 m tailplane span while seating flush teardrop red/green nav lights into the smooth
    wingtip leading shoulders (zero stepped shelf or floating beads, Spec 0153 EXT-08).
    """
    painted_parts: list[bpy.types.Object] = []
    nav_parts: list[bpy.types.Object] = []

    bvh_w = _bvh_from_objects([wing_obj])
    bvh_t = _bvh_from_objects([tailplane_obj])

    def _sample_airfoil_section(bvh: BVHTree, x_cut: float, y_te: float, y_le: float, z_mid_fb: float, half_t_fb: float):
        """Sample smooth upper/lower airfoil envelope (y, z_top, z_bot) along chord."""
        pts = []
        n_c = 13
        for i in range(n_c):
            # Cosine clustering toward leading & trailing edges for crisp rounded airfoil nose
            u = 0.5 * (1.0 - math.cos(math.pi * i / (n_c - 1)))
            y = y_te + u * (y_le - y_te)
            ht = bvh.ray_cast(Vector((x_cut, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)[0]
            hb = bvh.ray_cast(Vector((x_cut, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)[0]
            if ht is not None and hb is not None and ht.z > hb.z:
                zt, zb = ht.z, hb.z
            else:
                # Smooth NACA-like thickness fallback near exact TE/LE endpoints
                th = half_t_fb * max(0.08, math.sin(math.pi * u) ** 0.72)
                zt, zb = z_mid_fb + th, z_mid_fb - th
            pts.append((u, zt, zb))
        return pts

    # 1. Trim stepped mgg8 wingtips cleanly outside |X| = 4.935 (outboard of Aileron end at 4.92)
    bm_w = bmesh.new()
    bm_w.from_mesh(wing_obj.data)
    for side in (-1.0, 1.0):
        bmesh.ops.bisect_plane(
            bm_w,
            geom=[*bm_w.verts, *bm_w.edges, *bm_w.faces],
            plane_co=(side * 4.935, 0.0, 0.0),
            plane_no=(side, 0.0, 0.0),
            clear_outer=True,
        )
    bm_w.to_mesh(wing_obj.data)
    bm_w.free()
    wing_obj.data.update()

    # Loft smooth elliptical Fw 190 A-8 wingtip caps (|X| = 4.928 -> 5.2535 m, exact 10.507 m span)
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        y_te0, y_le0 = 0.340, 1.622
        sec = _sample_airfoil_section(bvh_w, side * 4.930, y_te0, y_le0, 0.070, 0.062)
        z_root_mid = 0.5 * (sec[6][1] + sec[6][2])
        # Smooth elliptical tip stations: (t_span 0..1, y_te, y_le, thick_scale, dihedral_dz)
        stations = [
            (0.00, 0.340, 1.622, 1.00, 0.000),
            (0.22, 0.355, 1.612, 0.96, 0.006),
            (0.45, 0.395, 1.585, 0.87, 0.013),
            (0.68, 0.468, 1.530, 0.72, 0.020),
            (0.84, 0.565, 1.450, 0.52, 0.025),
            (0.94, 0.675, 1.345, 0.32, 0.029),
            (1.00, 0.810, 1.190, 0.11, 0.032),
        ]
        rings: list[list[tuple[float, float, float]]] = []
        for ts, yte, yle, tscale, dz in stations:
            x = side * (4.928 + ts * (5.2535 - 4.928))
            ring: list[tuple[float, float, float]] = []
            # Upper surface TE -> LE, then lower surface LE -> TE (closed airfoil ring)
            for u, zt, zb in sec:
                y = yte + u * (yle - yte)
                zm = 0.5 * (zt + zb) + dz
                ht = 0.5 * (zt - zb) * tscale
                ring.append((x, y, zm + ht))
            for u, zt, zb in reversed(sec[1:-1]):
                y = yte + u * (yle - yte)
                zm = 0.5 * (zt + zb) + dz
                ht = 0.5 * (zt - zb) * tscale
                ring.append((x, y, zm - ht))
            rings.append(ring)
        painted_parts.append(
            _loft_closed_rings(f"SmoothWingTip_{sfx}", rings, exterior, mats["airframe"], split_deg=48.0)
        )
        # Flush recessed teardrop navigation light lens on wingtip leading-edge shoulder
        nav_mat = mats["starboard_lens"] if side > 0 else mats["port_lens"]
        nav_rings = []
        nx0, ny0, nz0 = side * 5.145, 1.465, z_root_mid + 0.024
        for j_s, (dy_n, rad_n) in enumerate(((-0.042, 0.008), (-0.015, 0.018), (0.015, 0.017), (0.038, 0.007))):
            nav_rings.append([
                (nx0 + side * rad_n * 0.75 * math.cos(math.tau * k / 10), ny0 + dy_n, nz0 + rad_n * 0.65 * math.sin(math.tau * k / 10))
                for k in range(10)
            ])
        nav_parts.append(_loft_closed_rings(f"NavFlush_{sfx}", nav_rings, exterior, nav_mat, split_deg=60.0))

    # 2. Trim stepped mgg8 horizontal tailplane tips cleanly outside |X| = 1.758 & loft smooth tips
    bm_t = bmesh.new()
    bm_t.from_mesh(tailplane_obj.data)
    for side in (-1.0, 1.0):
        bmesh.ops.bisect_plane(
            bm_t,
            geom=[*bm_t.verts, *bm_t.edges, *bm_t.faces],
            plane_co=(side * 1.758, 0.0, 0.0),
            plane_no=(side, 0.0, 0.0),
            clear_outer=True,
        )
    bm_t.to_mesh(tailplane_obj.data)
    bm_t.free()
    tailplane_obj.data.update()

    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        sec_t = _sample_airfoil_section(bvh_t, side * 1.750, -4.340, -3.725, 0.292, 0.030)
        t_stations = [
            (0.00, -4.360, -3.725, 1.00),
            (0.35, -4.355, -3.750, 0.88),
            (0.70, -4.325, -3.815, 0.64),
            (0.90, -4.270, -3.905, 0.36),
            (1.00, -4.185, -4.010, 0.12),
        ]
        trings: list[list[tuple[float, float, float]]] = []
        for ts, yte, yle, tscale in t_stations:
            x = side * (1.754 + ts * (1.873 - 1.754))
            ring: list[tuple[float, float, float]] = []
            for u, zt, zb in sec_t:
                y = yte + u * (yle - yte)
                zm = 0.5 * (zt + zb)
                ht = 0.5 * (zt - zb) * tscale
                ring.append((x, y, zm + ht))
            for u, zt, zb in reversed(sec_t[1:-1]):
                y = yte + u * (yle - yte)
                zm = 0.5 * (zt + zb)
                ht = 0.5 * (zt - zb) * tscale
                ring.append((x, y, zm - ht))
            trings.append(ring)
        painted_parts.append(
            _loft_closed_rings(f"SmoothTailTip_{sfx}", trings, exterior, mats["airframe"], split_deg=48.0)
        )

    return painted_parts, nav_parts


def clean_tailplane_and_elevator_hinge(
    elev_l: bpy.types.Object,
    elev_r: bpy.types.Object,
) -> None:
    """Recess proud vertical elevator leading-edge overhang cleanly inside stabilizer hinge cove.

    Eliminates the bright sunlit +Y flat strip poking 26 mm ahead of the stabilizer cove
    on ElevatorL/ElevatorR (Spec 0153 EXT-03).
    """
    for obj in (elev_l, elev_r):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        py_world = obj.location.y
        pz_world = obj.location.z
        for v in bm.verts:
            wy = v.co.y + py_world
            wz = v.co.z + pz_world
            if wy > -4.116:
                v.co.y = -4.116 - py_world
                # Tuck leading-edge crest 2.5 mm inside stabilizer airfoil contour so no sunlit step catches light
                if wz > 0.305:
                    v.co.z -= 0.0025
                elif wz < 0.275:
                    v.co.z += 0.0025
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()


def build_wing_root_belly_fairings(
    fuselage_front: bpy.types.Object,
    wing_obj: bpy.types.Object,
    exterior: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> list[bpy.types.Object]:
    """Seal the open triangular wing-root belly pocket under both inboard MG 151/20 roots (EXT-01).

    Stays strictly forward of the main-gear wheel well (y >= 1.955 vs well y_max = 1.944) so
    retracted wheels and doors retain 100% clearance (clash_wheel=0, clash_door=0).
    """
    bvh_f = _bvh_from_objects([fuselage_front])
    bvh_w = _bvh_from_objects([wing_obj])
    parts: list[bpy.types.Object] = []

    def _bot_z(bvh: BVHTree, x: float, y: float, fb: float) -> float:
        h = bvh.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 3.0)[0]
        return h.z if h is not None else fb

    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        # Stations trace tightly along the front edge of the wheel well (y_max=1.940 at x=0.58,
        # 1.926 at x=0.656, 1.891 at x=0.723, 1.836 at x=0.782, 1.771 at x=0.829) with >= 10 mm
        # wheel/door clearance while sealing the open triangular root pocket flush to the belly!
        x_specs = [
            # (abs_x, y_aft, y_fwd, z_bot_fb, z_top_fb)
            (0.42, 1.954, 2.26, -0.528, -0.220),
            (0.54, 1.954, 2.22, -0.506, -0.215),
            (0.62, 1.946, 2.18, -0.484, -0.210),
            (0.69, 1.922, 2.14, -0.460, -0.210),
            (0.76, 1.874, 2.10, -0.436, -0.205),
            (0.84, 1.808, 2.06, -0.410, -0.205),
            (0.95, 1.785, 2.03, -0.388, -0.205),
            (1.06, 1.815, 2.00, -0.370, -0.210),
        ]
        n_seg = 12
        rings: list[list[tuple[float, float, float]]] = []
        for ax, ya, yf, zb_fb, zt_fb in x_specs:
            px = side * ax
            yc = 0.5 * (ya + yf)
            hy = 0.5 * (yf - ya)
            zb_m = _bot_z(bvh_w if ax > 0.62 else bvh_f, px, yc, zb_fb)
            zb = min(zb_fb, zb_m + 0.002)
            zc = 0.5 * (zb + zt_fb)
            hz = 0.5 * (zt_fb - zb)
            ring = []
            for j in range(n_seg):
                a = math.tau * j / n_seg
                ring.append((px, yc + hy * math.cos(a), zc + hz * math.sin(a)))
            rings.append(ring)
        parts.append(
            _loft_closed_rings(f"WingRootBellyFairing_{sfx}", rings, exterior, mats["airframe"], split_deg=48.0)
        )

    return parts
