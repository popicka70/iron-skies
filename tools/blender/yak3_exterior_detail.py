"""Modular exterior fidelity refinements for the Yakovlev Yak-3 (Spec 0151).

Called by `refine_yak3.py` on the frozen `yak3_base.blend` scene to eliminate baseline
hallucinated artefacts and match genuine surviving wartime Yak-3 airframes (Le Bourget
c/n 2530, Belgrade #52, Zadorozhny/Golovaty #2, UMMC, Moscow Poklonnaya Gora) and FM 30-30:
- EXT-01: Flush recessed cowling exhaust trough hugging the fuselage skin + 6 sleek
          flattened-oval aft-swept VK-105PF2 ejector stubs per side (replaces protruding
          boxy donor plank and bulbous bullet pellets).
- EXT-02: Sleek flush aerodynamic upper-cowl twin 12.7 mm Berezin UBS blast troughs
          (replaces boxy raised slabs and floating external pipe barrels).
- EXT-03: Authentic fuller blunt-ogive VISh-105SV spinner with flush recessed 20 mm ShVAK
          hub cannon aperture and zero spinner-to-cowling gap.
- EXT-08: Refined exterior-only `CanopyFrameLegacy` (arched transparent rear armour frame
          and muted olive-tan pilot scarf replacing blocky grey slab & stark white collar).
- EXT-11: Welded/cleaned control surfaces with tightened end gaps to eliminate top-view
          daylight slits and UV-island camo breaks.

100% original geometry & materials (Protected ADR-0015).
"""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from vvs_refine import add_loft, add_tube, box_uvs, islands, make_material, obj, set_tag_attribute, world_bmesh


def _ensure_mat(
    o: bpy.types.Object,
    name: str,
    color: tuple[float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.5,
) -> int:
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = make_material(name, color, roughness=roughness, metallic=metallic)
    for idx, m in enumerate(o.data.materials):
        if m == mat or (m is not None and m.name.split(".")[0] == name):
            return idx
    o.data.materials.append(mat)
    return len(o.data.materials) - 1


def _fuselage_front_bvh() -> BVHTree:
    bm = bmesh.new()
    for name in ("FuselageFront", "FuselageCenter"):
        o = bpy.data.objects.get(name)
        if o is None or o.type != "MESH":
            continue
        tmp = bmesh.new()
        tmp.from_mesh(o.data)
        tmp.transform(o.matrix_world)
        vmap = {v: bm.verts.new(v.co) for v in tmp.verts}
        for f in tmp.faces:
            try:
                bm.faces.new([vmap[v] for v in f.verts])
            except ValueError:
                pass
        tmp.free()
    bvh = BVHTree.FromBMesh(bm)
    bm.free()
    return bvh


def _skin_x(bvh: BVHTree, side: int, y: float, z: float) -> float:
    hit = bvh.ray_cast(Vector((side * 1.2, y, z)), Vector((-side, 0.0, 0.0)), 1.5)[0]
    if hit is not None and 0.10 < abs(hit.x) < 0.60:
        return abs(hit.x)
    return 0.415


def _skin_z_top(bvh: BVHTree, x: float, y: float) -> float:
    hit = bvh.ray_cast(Vector((x, y, 1.5)), Vector((0.0, 0.0, -1.0)), 2.0)[0]
    if hit is not None and 0.25 < hit.z < 0.70:
        return hit.z
    return 0.505


def _append_loft_mat(
    bm: bmesh.types.BMesh,
    rings: list[list[tuple[float, float, float] | Vector]],
    mat_idx: int,
    closed: bool = True,
    cap_start: bool = True,
    cap_end: bool = True,
) -> list[bmesh.types.BMFace]:
    faces = add_loft(bm, rings, closed=closed, cap_start=cap_start, cap_end=cap_end)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    return faces


def rebuild_exhausts_and_guns() -> None:
    """EXT-01/02/03: Replace protruding exhaust plank/pellets, boxy UBS bars, and protruding ShVAK peg."""
    hw = obj("ExteriorHardware")
    fuse_bvh = _fuselage_front_bvh()

    # 1. Strip donor exhaust plank, bulbous stubs, bores, raised UBS gun troughs/barrels, and ShVAK nose peg
    stripped = 0
    with world_bmesh(hw) as bm:
        for isl in islands(bm):
            vs = {v for f in isl for v in f.verts}
            lo = Vector([min(v.co[i] for v in vs) for i in range(3)])
            hi = Vector([max(v.co[i] for v in vs) for i in range(3)])
            mat_name = hw.data.materials[isl[0].material_index].name.split(".")[0] if hw.data.materials else ""
            is_exhaust = (
                mat_name in ("hot_steel", "exhaust_bore", "dark")
                and 1.05 < lo.y and hi.y < 2.55
                and max(abs(lo.x), abs(hi.x)) > 0.30
                and 0.05 < lo.z and hi.z < 0.28
            )
            is_ubs = (
                mat_name in ("gun_metal", "dark")
                and max(abs(lo.x), abs(hi.x)) < 0.20
                and 1.55 < lo.y and hi.y < 2.35
                and lo.z > 0.44
            )
            is_shvak = (
                mat_name in ("gun_metal", "exhaust_bore")
                and max(abs(lo.x), abs(hi.x)) < 0.06
                and lo.y > 3.10
            )
            is_nav = mat_name in ("port_lens", "starboard_lens")
            if is_exhaust or is_ubs or is_shvak or is_nav:
                bmesh.ops.delete(bm, geom=isl, context="FACES")
                stripped += 1
    print(f"[yak3-detail] stripped {stripped} donor exhaust/gun/nav islands from ExteriorHardware")

    # EXT-14: Strip the two raised donor lower-cowl blister strips from FuselageFront (lo.y~1.67..2.02, z~-0.21..-0.17)
    ff = obj("FuselageFront")
    stripped_ff = 0
    with world_bmesh(ff) as bm_ff:
        for isl in islands(bm_ff):
            if len(isl) < 300:
                vs = {v for f in isl for v in f.verts}
                lo = Vector([min(v.co[i] for v in vs) for i in range(3)])
                hi = Vector([max(v.co[i] for v in vs) for i in range(3)])
                if 1.55 < lo.y and hi.y < 2.15 and lo.z > -0.26 and hi.z < -0.10:
                    bmesh.ops.delete(bm_ff, geom=isl, context="FACES")
                    stripped_ff += 1
    if stripped_ff:
        print(f"[yak3-detail] stripped {stripped_ff} protruding lower-cowl ridge islands from FuselageFront")

    # Ensure crisp weathered materials
    idx_dark = _ensure_mat(hw, "dark", (0.045, 0.048, 0.052), metallic=0.20, roughness=0.72)
    idx_steel = _ensure_mat(hw, "hot_steel", (0.145, 0.112, 0.092), metallic=0.62, roughness=0.52)
    idx_bore = _ensure_mat(hw, "exhaust_bore", (0.015, 0.014, 0.014), metallic=0.05, roughness=0.92)
    idx_gun = _ensure_mat(hw, "gun_metal", (0.110, 0.116, 0.124), metallic=0.68, roughness=0.42)

    # Retune existing hot_steel material so stubs look authentic burnt exhaust iron, not bright bronze
    m_hot = bpy.data.materials.get("hot_steel")
    if m_hot and m_hot.use_nodes:
        bsdf = next((n for n in m_hot.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.135, 0.102, 0.084, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.58
            bsdf.inputs["Roughness"].default_value = 0.54

    with world_bmesh(hw) as bm:
        # 2. EXT-01: Contoured flush recessed dark exhaust channel + 6 sleek aft-swept flattened-oval stubs/side
        # Aligned with FleetExhaustAndPropModel.Wave3.cs (y_B = 1.441 .. 2.401, z_B ~ 0.165..0.178)
        stub_ys = (2.375, 2.192, 2.008, 1.825, 1.642, 1.458)
        z_exh = 0.172
        for side in (-1, 1):
            # Contoured curved dark backing strip flush against FuselageFront (only 2.5 mm proud, tapered at ends)
            chan_ys = (2.46, 2.41, 2.25, 2.05, 1.85, 1.65, 1.45, 1.37, 1.31)
            chan_rings = []
            for yi in chan_ys:
                end_t = 0.25 if yi in (2.46, 1.31) else (0.75 if yi in (2.41, 1.37) else 1.0)
                hz = 0.032 * end_t
                lip = 0.0030 * end_t
                x_top = _skin_x(fuse_bvh, side, yi, z_exh + hz)
                x_mid = _skin_x(fuse_bvh, side, yi, z_exh)
                x_bot = _skin_x(fuse_bvh, side, yi, z_exh - hz)
                chan_rings.append([
                    Vector((side * (x_top - 0.008), yi, z_exh + hz + 0.004)),
                    Vector((side * (x_top + lip), yi, z_exh + hz)),
                    Vector((side * (x_mid + lip * 0.6), yi, z_exh)),
                    Vector((side * (x_bot + lip), yi, z_exh - hz)),
                    Vector((side * (x_bot - 0.008), yi, z_exh - hz - 0.004)),
                ])
            faces_c = _append_loft_mat(bm, chan_rings, idx_dark, closed=True, cap_start=True, cap_end=True)
            for f in faces_c:
                f.smooth = False

            # 6 sleek flattened-oval aft-swept ejector stubs per bank (max protrusion 2.4 cm past skin!)
            n_seg = 12
            for ys in stub_ys:
                x0 = _skin_x(fuse_bvh, side, ys, z_exh)
                # Swept centerline: emerges inside trough, angles aft ~34 deg, projects only 2.3 cm outboard
                stations = (
                    (x0 - 0.014, ys + 0.014, 0.019, 0.022),
                    (x0 + 0.002, ys + 0.002, 0.018, 0.023),
                    (x0 + 0.016, ys - 0.024, 0.014, 0.021),
                    (x0 + 0.023, ys - 0.056, 0.010, 0.019),
                )
                s_rings = []
                for sx, sy, ry_ax, rz_ax in stations:
                    ring = []
                    for k in range(n_seg):
                        ang = math.tau * k / n_seg
                        # Local tangent approx (-side*0.42, 0.90, 0) -> cross section in (normal, Z)
                        ca, sa = math.cos(ang), math.sin(ang)
                        px = side * (sx + 0.007 * ca)
                        py = sy + ry_ax * ca
                        pz = z_exh + rz_ax * sa
                        ring.append(Vector((px, py, pz)))
                    s_rings.append(ring)
                _append_loft_mat(bm, s_rings, idx_steel, closed=True, cap_start=True, cap_end=True)

                # Recessed dark exhaust bore disc facing aft-outboard at stub mouth
                bx, by, bry, brz = stations[-1]
                bore_rings = []
                for dr, dy_b in ((0.76, 0.003), (0.68, -0.006)):
                    ring = []
                    for k in range(n_seg):
                        ang = math.tau * k / n_seg
                        ca, sa = math.cos(ang), math.sin(ang)
                        ring.append(Vector((
                            side * (bx + 0.007 * ca * dr + (0.0015 if dy_b < 0 else -0.001)),
                            by + bry * ca * dr + dy_b,
                            z_exh + brz * sa * dr,
                        )))
                    bore_rings.append(ring)
                _append_loft_mat(bm, bore_rings, idx_bore, closed=True, cap_start=False, cap_end=True)

        # 3. EXT-02: Sleek flush aerodynamic upper-cowl twin 12.7 mm Berezin UBS blast troughs
        # Aligned with aircraft.json muzzles: y = 2.110, x = +-0.115, z = +0.499
        for side in (-1, 1):
            gx = side * 0.115
            # Low-profile faired tear-drop shroud over breech/muzzle (y = 1.72..2.115), blending smoothly into skin
            shroud_stations = (
                (1.72, 0.008, 0.001),
                (1.80, 0.015, 0.006),
                (1.94, 0.016, 0.009),
                (2.08, 0.015, 0.009),
                (2.112, 0.014, 0.008),
            )
            sh_rings = []
            for sy, hw_x, hh_z in shroud_stations:
                zs = _skin_z_top(fuse_bvh, gx, sy)
                ring = [
                    Vector((gx - hw_x, sy, zs - 0.004)),
                    Vector((gx - hw_x * 0.85, sy, zs + hh_z * 0.65)),
                    Vector((gx - hw_x * 0.40, sy, zs + hh_z)),
                    Vector((gx + hw_x * 0.40, sy, zs + hh_z)),
                    Vector((gx + hw_x * 0.85, sy, zs + hh_z * 0.65)),
                    Vector((gx + hw_x, sy, zs - 0.004)),
                ]
                sh_rings.append(ring)
            _append_loft_mat(bm, sh_rings, idx_gun, closed=True, cap_start=True, cap_end=True)

            # Dark recessed blast-channel trough ahead of muzzle (y = 2.105..2.36), flush with cowling skin
            tr_rings = []
            for sy, hw_x, hh_z in ((2.105, 0.012, 0.003), (2.22, 0.011, 0.002), (2.34, 0.007, 0.001), (2.38, 0.003, 0.0005)):
                zs = _skin_z_top(fuse_bvh, gx, sy)
                tr_rings.append([
                    Vector((gx - hw_x, sy, zs - 0.003)),
                    Vector((gx - hw_x * 0.7, sy, zs + hh_z)),
                    Vector((gx + hw_x * 0.7, sy, zs + hh_z)),
                    Vector((gx + hw_x, sy, zs - 0.003)),
                ])
            _append_loft_mat(bm, tr_rings, idx_dark, closed=True, cap_start=True, cap_end=True)

            # Recessed dark muzzle bore right at y = 2.110
            zm = _skin_z_top(fuse_bvh, gx, 2.110) + 0.002
            m_rings = []
            for my, mr in ((2.085, 0.007), (2.114, 0.0075)):
                m_rings.append([
                    Vector((gx + mr * math.cos(math.tau * k / 10), my, zm + mr * math.sin(math.tau * k / 10)))
                    for k in range(10)
                ])
            _append_loft_mat(bm, m_rings, idx_bore, closed=True, cap_start=False, cap_end=True)

        # 4. EXT-03: Static recessed 20 mm ShVAK hub cannon barrel/bore seated flush inside spinner nose (y=3.376)
        shvak_rings = []
        for sy, sr in ((3.20, 0.016), (3.376, 0.0155)):
            shvak_rings.append([
                Vector((sr * math.cos(math.tau * k / 14), sy, 0.095 + sr * math.sin(math.tau * k / 14)))
                for k in range(14)
            ])
        _append_loft_mat(bm, shvak_rings, idx_bore, closed=True, cap_start=True, cap_end=True)
        # Subtle dark steel muzzle collar right inside the spinner aperture
        col_rings = []
        for sy, sr in ((3.350, 0.020), (3.378, 0.0195)):
            col_rings.append([
                Vector((sr * math.cos(math.tau * k / 14), sy, 0.095 + sr * math.sin(math.tau * k / 14)))
                for k in range(14)
            ])
        _append_loft_mat(bm, col_rings, idx_gun, closed=True, cap_start=False, cap_end=False)

        # 5. EXT-13: Small flush teardrop wingtip nav-light lenses recessed into wingtip LE
        idx_port = _ensure_mat(hw, "port_lens", (0.52, 0.04, 0.03), metallic=0.05, roughness=0.18)
        idx_stbd = _ensure_mat(hw, "starboard_lens", (0.04, 0.40, 0.14), metallic=0.05, roughness=0.18)
        for side, idx_l in ((-1, idx_port), (1, idx_stbd)):
            cx, cy, cz = side * 4.592, 0.360, 0.013
            # Tiny dark metallic bezel seated flush inside the rounded wingtip fairing
            bz_rings = []
            for dy, rx, rz in ((-0.036, 0.003, 0.003), (-0.016, 0.0068, 0.0062), (0.002, 0.0068, 0.0062)):
                bz_rings.append([
                    Vector((cx + rx * math.cos(math.tau * k / 8), cy + dy, cz + rz * math.sin(math.tau * k / 8)))
                    for k in range(8)
                ])
            _append_loft_mat(bm, bz_rings, idx_dark, closed=True, cap_start=True, cap_end=True)
            # Sleek teardrop glass lens tucked neatly into the forward wingtip edge
            l_rings = []
            for dy, rx, rz in ((-0.010, 0.0062, 0.0056), (0.006, 0.0066, 0.0058), (0.020, 0.0052, 0.0046), (0.028, 0.0025, 0.0025)):
                l_rings.append([
                    Vector((cx + rx * math.cos(math.tau * k / 8), cy + dy, cz + rz * math.sin(math.tau * k / 8)))
                    for k in range(8)
                ])
            _append_loft_mat(bm, l_rings, idx_l, closed=True, cap_start=True, cap_end=True)

    # EXT-16: Seat TailNavLight cleanly in a compact recessed fairing on rudder TE & ensure matte black prop blades
    tn = bpy.data.objects.get("TailNavLight")
    if tn is not None and tn.type == "MESH":
        idx_tn_lens = 0
        idx_tn_dark = _ensure_mat(tn, "dark", (0.045, 0.048, 0.052), metallic=0.20, roughness=0.72)
        bm_tn = bmesh.new()
        # Flush dark fairing sleeve anchoring cleanly into the rudder trailing edge (dy > 0 is forward into rudder)
        h_rings = []
        for dy, rx, rz in ((0.020, 0.0025, 0.004), (0.010, 0.0055, 0.0075), (0.000, 0.0052, 0.0070)):
            h_rings.append([
                Vector((rx * math.cos(math.tau * k / 10), dy, rz * math.sin(math.tau * k / 10)))
                for k in range(10)
            ])
        _append_loft_mat(bm_tn, h_rings, idx_tn_dark, closed=True, cap_start=True, cap_end=True)
        # Compact warm-white rear lens dome nested directly in the fairing
        t_rings = []
        for dy, rx, rz in ((0.002, 0.0044, 0.0062), (-0.003, 0.0042, 0.0058), (-0.007, 0.0022, 0.0032)):
            t_rings.append([
                Vector((rx * math.cos(math.tau * k / 10), dy, rz * math.sin(math.tau * k / 10)))
                for k in range(10)
            ])
        _append_loft_mat(bm_tn, t_rings, idx_tn_lens, closed=True, cap_start=True, cap_end=True)
        bm_tn.to_mesh(tn.data)
        bm_tn.free()
        tn.data.update()
        tn.data.polygons.foreach_set("use_smooth", [True] * len(tn.data.polygons))
        box_uvs(tn)
    m_pb = bpy.data.materials.get("prop_blade")
    if m_pb and m_pb.use_nodes:
        bsdf = next((n for n in m_pb.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.022, 0.024, 0.026, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.04
            bsdf.inputs["Roughness"].default_value = 0.56


def rebuild_spinner() -> None:
    """EXT-03: Authentic fuller blunt-ogive VISh-105SV spinner with flush ShVAK opening & zero cowling gap."""
    spin = obj("Spinner")
    z_ctr = 0.095
    # Fitted to side_profile.toml ([2.90, 0.380/-0.195], [3.20, 0.270/-0.075], tip y=3.378)
    # and Le Bourget / UMMC / Belgrade blunt-ogive spinner photos; starts at y=2.812 to seal nose seam.
    profile = (
        (2.812, 0.300),
        (2.835, 0.299),
        (2.900, 0.289),
        (2.975, 0.270),
        (3.050, 0.246),
        (3.125, 0.215),
        (3.200, 0.178),
        (3.265, 0.140),
        (3.315, 0.104),
        (3.348, 0.075),
        (3.368, 0.050),
        (3.376, 0.032),
        (3.378, 0.022),
        # Turn cleanly inward into the 20 mm ShVAK cannon aperture lip!
        (3.374, 0.018),
        (3.340, 0.018),
    )
    n_seg = 32
    bm = bmesh.new()
    rings = []
    for sy, sr in profile:
        rings.append([
            Vector((sr * math.cos(math.tau * k / n_seg), sy, z_ctr + sr * math.sin(math.tau * k / n_seg)))
            for k in range(n_seg)
        ])
    add_loft(bm, rings, closed=True, cap_start=True, cap_end=False)
    bm.normal_update()
    # Keep outward normals on outer ogive, inward normals on inner cannon lip
    for f in bm.faces:
        c = f.calc_center_median()
        if c.y < 2.816:
            if f.normal.y > 0:
                f.normal_flip()
        else:
            radial = Vector((c.x, 0.0, c.z - z_ctr))
            if radial.length > 0.021:
                if f.normal.dot(radial) < 0:
                    f.normal_flip()

    # Transform world-space bmesh into Spinner's local frame so Propeller parent pivot stays exact
    bm.transform(spin.matrix_world.inverted())
    me = bpy.data.meshes.new("Spinner")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(bpy.data.materials["airframe"])
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(52))
    spin.data = me
    box_uvs(spin)
    set_tag_attribute(spin, 3)


def refine_exterior_cockpit_and_pilot() -> None:
    """EXT-08 / R1-06: Mute stark exterior pilot scarf & lower bulky rear bulkhead/seat slabs inside canopy."""
    # Tone down pilot_scarf.001 so it doesn't glow stark white inside exterior canopy
    for m in bpy.data.materials:
        if m.name.startswith("pilot_scarf") and m.use_nodes:
            bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf:
                bsdf.inputs["Base Color"].default_value = (0.34, 0.30, 0.24, 1.0)
                bsdf.inputs["Roughness"].default_value = 0.85
    # Replace bulky square rear bulkhead & high seat slab in CanopyFrameLegacy with a sleek low shoulder plate
    # so the pilot silhouette through the Yak-3 bubble canopy is clean (R1-06).
    o = bpy.data.objects.get("CanopyFrameLegacy")
    if o is not None and o.type == "MESH":
        with world_bmesh(o) as bm:
            for isl in islands(bm):
                vs = {v for f in isl for v in f.verts}
                lo = Vector([min(v.co[i] for v in vs) for i in range(3)])
                hi = Vector([max(v.co[i] for v in vs) for i in range(3)])
                # Rear vertical bulkhead slab at y ~ -0.813..-0.778 (z up to 0.55) & seat slabs at y ~ -0.65..-0.54
                if -0.85 < lo.y < -0.52 and hi.z > 0.43 and lo.z < 0.25:
                    for v in vs:
                        if v.co.z > 0.415:
                            v.co.z = 0.415
                            v.co.x *= 0.84
    # Tone down bright grey interior_a14.001 slightly to authentic matte A-14 steel-grey for exterior canopy views
    for m in bpy.data.materials:
        if m.name.startswith("interior_a14") and m.use_nodes:
            bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf:
                bsdf.inputs["Base Color"].default_value = (0.16, 0.185, 0.20, 1.0)
                bsdf.inputs["Roughness"].default_value = 0.78


def clean_control_surfaces_and_gaps() -> None:
    """EXT-11 / R1-05 / R1-10: Close top-view aileron/elevator end slits & smooth rudder lower heel step."""
    # Expand end-cap vertices along span cleanly to seal ALL top-view daylight slits to 0 px (R1-05 / R2-02)
    for name, exp_min, exp_max in (
        ("AileronL", 0.016, 0.026), ("AileronR", 0.026, 0.016),
        ("FlapL", 0.018, 0.014), ("FlapR", 0.014, 0.018),
        ("ElevatorL", 0.036, 0.014), ("ElevatorR", 0.014, 0.036),
    ):
        o = bpy.data.objects.get(name)
        if o is None or o.type != "MESH":
            continue
        with world_bmesh(o) as bm:
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=5e-4)
            xs = [v.co.x for v in bm.verts]
            x_min, x_max = min(xs), max(xs)
            for v in bm.verts:
                # Expand outer/inner end caps cleanly (leave Elevator inboard near rudder clear)
                if abs(v.co.x - x_min) < 0.022:
                    if not (name == "ElevatorR" and abs(x_min) < 0.24):
                        v.co.x -= exp_min
                elif abs(v.co.x - x_max) < 0.022:
                    if not (name == "ElevatorL" and abs(x_max) < 0.24):
                        v.co.x += exp_max
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = o.data
        if "custom_normal" in me.attributes:
            me.attributes.remove(me.attributes["custom_normal"])
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        me.set_sharp_from_angle(angle=math.radians(32))

    # R2-02: Close the 6.2 mm vertical daylight slit inside ExteriorStatic horizontal-tailplane tip (x=±1.4595..±1.4657)
    es = bpy.data.objects.get("ExteriorStatic")
    if es is not None and es.type == "MESH":
        with world_bmesh(es) as bm_es:
            for v in bm_es.verts:
                if v.co.y < -4.24 and 1.454 <= abs(v.co.x) <= 1.462:
                    v.co.x += math.copysign(0.012, v.co.x)
            bmesh.ops.recalc_face_normals(bm_es, faces=bm_es.faces)

    # R1-10: Smooth lower tailcone heel into rudder lower edge (z = -0.183) with zero square step notch
    fr = bpy.data.objects.get("FuselageRear")
    if fr is not None and fr.type == "MESH":
        with world_bmesh(fr) as bm_fr:
            for v in bm_fr.verts:
                if v.co.y < -4.35 and v.co.z < -0.180:
                    t = min(1.0, max(0.0, (-4.35 - v.co.y) / 0.21))
                    z_floor = -0.214 + 0.030 * t
                    if v.co.z < z_floor:
                        v.co.z = z_floor
            bmesh.ops.recalc_face_normals(bm_fr, faces=bm_fr.faces)
