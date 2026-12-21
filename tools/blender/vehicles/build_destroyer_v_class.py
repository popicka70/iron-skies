"""Build a 100% original Admiralty V-class Destroyer (Protected ADR-0015).

Zero third-party geometry, textures, or ripped game assets are used. All dimensions
follow published Admiralty V & W-class specifications:
  - Length overall (LOA):  95.1 m  (312 ft)
  - Beam:                   9.0 m  (29 ft 6 in)
  - Draft:                  3.4 m  (11 ft)
  - Waist freeboard:        3.6 m
  - Raised forecastle:      5.05 m (rising to ~6.13 m sheer at bow stem)
  - Armament: 4x QF 4-inch Mk V single shielded mounts (A, B, X, Y),
              2x triple 21-inch torpedo tube mounts, 2-pdr pom-pom bandstand,
              44-inch searchlight tower, 20 mm Oerlikon mounts, stern depth-charge
              racks & throwers.

Blender frame: +Y bow, +X starboard, +Z up, waterline Z = 0.0.
glTF Y-up export maps this cleanly to Godot (-Z bow, +X starboard, +Y up, waterline Y = 0.0).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/vehicles/build_destroyer_v_class.py

Outputs:
    game/assets/vehicles/vessels/destroyer-v-class.glb
    art/vehicles/destroyer-v-class.blend
"""

from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

ROOT = Path(__file__).resolve().parents[3]
OUT_GLB = ROOT / "game" / "assets" / "vehicles" / "vessels" / "destroyer-v-class.glb"
OUT_BLEND = ROOT / "art" / "vehicles" / "destroyer-v-class.blend"

HALF_LOA = 47.55
HALF_BEAM = 4.50
DRAFT = 3.40
WAIST_FB = 3.60
FCASTLE_FB = 5.05
FCASTLE_BREAK_Y = 14.50

# Royal Navy Home Fleet 1941-1944 weathered Admiralty palette (AP 507A/507B/507C)
# MaritimeVesselRenderer.ModelLoader reads per-material BaseMaterial3D AlbedoColor/Roughness/Metallic.
PALETTE = {
    "HullUpperGrey": ((0.34, 0.37, 0.40), 0.74, 0.24),       # AP 507B Home Fleet medium grey
    "HullSheerDark": ((0.27, 0.30, 0.33), 0.78, 0.26),       # AP 507A weathered bulwarks / trim
    "HullBootTop": ((0.065, 0.072, 0.082), 0.62, 0.16),      # Black waterline boot-top
    "HullLowerRed": ((0.35, 0.095, 0.078), 0.78, 0.10),      # Admiralty oxide anti-fouling red
    "DeckCorticine": ((0.165, 0.18, 0.19), 0.86, 0.12),      # Dark non-slip corticine outer deck
    "DeckCorticineWorn": ((0.22, 0.235, 0.245), 0.88, 0.10), # Salt-worn centerline working deck
    "DeckWood": ((0.34, 0.27, 0.19), 0.88, 0.04),            # Weathered teak bridge/boat wood
    "SuperMid": ((0.38, 0.41, 0.44), 0.72, 0.24),            # Mid-grey deckhouses & funnels
    "SuperLight": ((0.46, 0.49, 0.52), 0.68, 0.24),          # AP 507C light grey bridge & shields
    "FunnelCap": ((0.062, 0.065, 0.072), 0.85, 0.20),        # Soot-black funnel caps & roofs
    "Gunmetal": ((0.14, 0.155, 0.175), 0.44, 0.80),          # Oiled steel ordnance & fittings
    "Bronze": ((0.66, 0.47, 0.18), 0.30, 0.90),              # Manganese bronze propellers
    "BoatWhite": ((0.74, 0.73, 0.69), 0.72, 0.05),           # Naval off-white clinker boats
    "BoatGunwale": ((0.20, 0.14, 0.09), 0.66, 0.05),         # Varnished hardwood rubbing strakes
    "BridgeGlass": ((0.08, 0.13, 0.18), 0.14, 0.68),         # Tinted armoured bridge glazing
    "SearchlightLens": ((0.72, 0.78, 0.84), 0.10, 0.85),     # Reflective parabolic mirror lens
    "Canvas": ((0.55, 0.52, 0.44), 0.92, 0.02),              # Weathered khaki dodgers & Carley floats
    "MastSteel": ((0.26, 0.29, 0.32), 0.64, 0.48),           # Painted steel masts, davits, rails
    "DepthCharge": ((0.19, 0.22, 0.20), 0.62, 0.55),         # Olive-grey naval depth charges
}


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_materials() -> dict[str, bpy.types.Material]:
    mats: dict[str, bpy.types.Material] = {}
    for name, (rgb, rough, metal) in PALETTE.items():
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        mats[name] = mat
    return mats


def new_mesh_obj(name: str, bm: bmesh.types.BMesh, mat: bpy.types.Material,
                 smooth: bool = False) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = smooth
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def add_box(bm: bmesh.types.BMesh, center: tuple[float, float, float],
            size: tuple[float, float, float],
            rot_xyz: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> None:
    xform = Matrix.Translation(center) @ Euler(rot_xyz, "XYZ").to_matrix().to_4x4()
    xform = xform @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=xform)


def add_beveled_box(bm: bmesh.types.BMesh, center: tuple[float, float, float],
                    size: tuple[float, float, float],
                    bevel: float = 0.06,
                    rot_xyz: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> None:
    """Create a 1-segment chamfered box in local space, then transform into bm."""
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
    max_bev = min(size[0], size[1], size[2]) * 0.25
    b = min(bevel, max_bev)
    if b > 1e-4:
        bmesh.ops.bevel(
            tmp,
            geom=list(tmp.edges),
            offset=b,
            offset_type="OFFSET",
            segments=1,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
    xform = Matrix.Translation(center) @ Euler(rot_xyz, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(tmp, matrix=xform, verts=tmp.verts)
    vmap = [bm.verts.new(v.co) for v in tmp.verts]
    for f in tmp.faces:
        bm.faces.new([vmap[v.index] for v in f.verts])
    tmp.free()


def add_cyl(bm: bmesh.types.BMesh, p0: tuple[float, float, float],
            p1: tuple[float, float, float], r0: float, r1: float | None = None,
            segs: int = 12, cap: bool = True) -> None:
    if r1 is None:
        r1 = r0
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return
    mid = (v0 + v1) * 0.5
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized())
    mat = Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
    bmesh.ops.create_cone(
        bm, cap_ends=cap, cap_tris=False, segments=segs,
        radius1=r0, radius2=r1, depth=length, matrix=mat,
    )


def add_tube_polyline(bm: bmesh.types.BMesh, pts: list[tuple[float, float, float]],
                      radii: list[float], segs: int = 8, cap_ends: bool = True) -> None:
    """Sweep a smooth, manifold outward-facing tube along a 3D polyline."""
    assert len(pts) >= 2 and len(pts) == len(radii)
    vecs = [Vector(p) for p in pts]
    rings = []
    prev_up = Vector((0.0, 1.0, 0.0))

    for i, p in enumerate(vecs):
        if i == 0:
            tangent = (vecs[1] - vecs[0]).normalized()
        elif i == len(vecs) - 1:
            tangent = (vecs[-1] - vecs[-2]).normalized()
        else:
            t0 = (vecs[i] - vecs[i - 1]).normalized()
            t1 = (vecs[i + 1] - vecs[i]).normalized()
            tangent = (t0 + t1)
            if tangent.length < 1e-5:
                tangent = t0
            else:
                tangent.normalize()

        # Parallel-transport orthonormal frame
        ref = prev_up
        if abs(tangent.dot(ref)) > 0.95:
            ref = Vector((1.0, 0.0, 0.0))
        binorm = tangent.cross(ref).normalized()
        norm = binorm.cross(tangent).normalized()
        prev_up = norm

        r = radii[i]
        ring = []
        for k in range(segs):
            a = (k / segs) * math.tau
            offset = (norm * math.cos(a) + binorm * math.sin(a)) * r
            ring.append(bm.verts.new(p + offset))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            # Cross((r1[k]-r0[k]), (r0[kn]-r0[k])) -> tangent x (+theta) = -radial?
            # Verify: norm x binorm = tangent, so (+theta = binorm) x tangent = norm (outward)!
            # (r0[k], r0[kn], r1[kn], r1[k]) has B-A = +theta, D-A = +tangent -> (+theta) x (+tangent) = +radial!
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))

    if cap_ends:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])


def add_oval_prism(bm: bmesh.types.BMesh, center_xy: tuple[float, float],
                   z0: float, z1: float, rx: float, ry: float,
                   rake_dy: float = 0.0, segs: int = 20, cap: bool = True) -> None:
    cx, cy = center_xy
    ring0 = []
    ring1 = []
    for i in range(segs):
        a = (i / segs) * math.tau
        dx = math.cos(a) * rx
        dy = math.sin(a) * ry
        ring0.append(bm.verts.new((cx + dx, cy + dy, z0)))
        ring1.append(bm.verts.new((cx + dx, cy + dy + rake_dy, z1)))
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
    if cap:
        bm.faces.new(list(reversed(ring0)))
        bm.faces.new(ring1)


def add_hollow_ring_wall(bm: bmesh.types.BMesh, center_xy: tuple[float, float],
                         z0: float, z1: float, r_in: float, r_out: float,
                         segs: int = 16) -> None:
    """Closed manifold hollow cylindrical parapet wall (e.g. AA gun tub)."""
    cx, cy = center_xy
    o0, o1, i0, i1 = [], [], [], []
    for k in range(segs):
        a = (k / segs) * math.tau
        ca, sa = math.cos(a), math.sin(a)
        o0.append(bm.verts.new((cx + ca * r_out, cy + sa * r_out, z0)))
        o1.append(bm.verts.new((cx + ca * r_out, cy + sa * r_out, z1)))
        i0.append(bm.verts.new((cx + ca * r_in, cy + sa * r_in, z0)))
        i1.append(bm.verts.new((cx + ca * r_in, cy + sa * r_in, z1)))
    for k in range(segs):
        kn = (k + 1) % segs
        # Outer wall (+radial)
        bm.faces.new((o0[k], o0[kn], o1[kn], o1[k]))
        # Inner wall (-radial)
        bm.faces.new((i0[kn], i0[k], i1[k], i1[kn]))
        # Top rim (+Z)
        bm.faces.new((o1[k], o1[kn], i1[kn], i1[k]))
        # Bottom rim (-Z)
        bm.faces.new((i0[k], i0[kn], o0[kn], o0[k]))


# ---------------------------------------------------------------------------
# Hull geometry stations (Admiralty V-class: fine flared bow, raised forecastle)
# ---------------------------------------------------------------------------

def hull_half_beam(y: float) -> tuple[float, float, float, float]:
    """Return (deck_hb, waterline_hb, bilge_hb, keel_z) at longitudinal station y."""
    t = (y + HALF_LOA) / (2.0 * HALF_LOA)
    t = max(0.0, min(1.0, t))

    if t < 0.04:
        u = t / 0.04
        wl = 2.10 + 1.30 * math.sin(u * math.pi * 0.5)
        deck = 2.55 + 1.15 * math.sin(u * math.pi * 0.5)
        bilge = 1.40 + 1.10 * u
        keel = -1.65 - 0.85 * u
    elif t < 0.30:
        u = (t - 0.04) / 0.26
        s = math.sin(u * math.pi * 0.5)
        wl = 3.40 + 1.08 * s
        deck = 3.70 + 0.80 * s
        bilge = 2.50 + 1.55 * s
        keel = -2.50 - 0.90 * s
    elif t < 0.62:
        wl = HALF_BEAM
        deck = HALF_BEAM
        bilge = 4.05
        keel = -DRAFT
    else:
        u = (t - 0.62) / 0.38
        fine = max(0.0, 1.0 - u)
        wl = HALF_BEAM * (fine ** 1.35)
        deck = HALF_BEAM * (fine ** 0.95)
        bilge = 4.05 * (fine ** 1.55)
        keel = -DRAFT * (0.28 + 0.72 * (fine ** 0.55))

    return deck, wl, bilge, keel


def deck_z_at(y: float) -> float:
    """Sheer & forecastle step height."""
    if y >= FCASTLE_BREAK_Y:
        u = (y - FCASTLE_BREAK_Y) / (HALF_LOA - FCASTLE_BREAK_Y)
        return FCASTLE_FB + 1.08 * (u ** 1.75)
    u_aft = max(0.0, (-y - 10.0) / 37.55)
    return WAIST_FB + 0.22 * (u_aft ** 1.6)


def y_shift(y: float, z: float) -> float:
    """Clipper bow rake & stern counter rake keeping overall LOA strictly 95.10 m.

    The extreme bow stem tip at deck sheer stays at y = +HALF_LOA (+47.55 m),
    while the waterline and forefoot rake aft beneath it. The stern deck transom
    stays at y = -HALF_LOA (-47.55 m) with lower counter raking forward.
    """
    if y > 36.0:
        u = (y - 36.0) / (HALF_LOA - 36.0)
        z_ref = deck_z_at(y)
        return y - u * max(0.0, z_ref - z) * 0.30
    if y < -45.0 and z < -0.5:
        return y + (-z - 0.5) * 0.65
    return y


def build_hull(mats: dict[str, bpy.types.Material]) -> None:
    ys_full = [
        -47.55, -46.8, -45.5, -43.5, -40.5, -36.5, -32.0, -26.5, -20.5, -14.0,
        -7.0, 0.0, 7.0, 13.0, 14.50, 18.0, 22.0, 26.0, 30.0, 34.0,
        38.0, 41.5, 44.5, 46.5, 47.55,
    ]
    ys_waist = [y for y in ys_full if y <= FCASTLE_BREAK_Y]
    ys_fcastle = [y for y in ys_full if y >= FCASTLE_BREAK_Y]

    bm_lower = bmesh.new()
    bm_bilge = bmesh.new()
    bm_boot = bmesh.new()
    bm_upper = bmesh.new()
    bm_deck = bmesh.new()
    bm_deck_worn = bmesh.new()

    def build_band(bm: bmesh.types.BMesh, y_list: list[float], fn_profile,
                   skip_mid_bridge: bool = False, cap_stern: bool = True,
                   cap_bow: bool = True, force_fcastle: bool | None = None) -> None:
        rings = []
        for y in y_list:
            dk, wl, bg, kl = hull_half_beam(y)
            if force_fcastle is False:
                u_aft = max(0.0, (-y - 10.0) / 37.55)
                dz = WAIST_FB + 0.22 * (u_aft ** 1.6)
            elif force_fcastle is True:
                u = max(0.0, (y - FCASTLE_BREAK_Y) / (HALF_LOA - FCASTLE_BREAK_Y))
                dz = FCASTLE_FB + 1.08 * (u ** 1.75)
            else:
                dz = deck_z_at(y)
            pts = fn_profile(y, dk, wl, bg, kl, dz)
            ring = [bm.verts.new((px, y_shift(y, pz), pz)) for px, pz in pts]
            rings.append(ring)

        n = len(rings[0])
        mid_bridge_k = (n // 2 - 1) if skip_mid_bridge else -1

        for i in range(len(rings) - 1):
            r0, r1 = rings[i], rings[i + 1]
            for k in range(n - 1):
                if k == mid_bridge_k:
                    # Do NOT create internal cross-hull floor faces across the interior!
                    continue
                # Outward winding: (r0[k], r1[k], r1[k+1], r0[k+1])
                bm.faces.new((r0[k], r1[k], r1[k + 1], r0[k + 1]))

        if cap_stern:
            r_s = rings[0]
            for k in range(len(r_s) // 2):
                j = len(r_s) - 1 - k
                if j > k + 2:
                    bm.faces.new((r_s[k], r_s[k + 1], r_s[j - 1], r_s[j]))
                elif j == k + 2:
                    bm.faces.new((r_s[k], r_s[k + 1], r_s[j]))

        if cap_bow:
            r_b = rings[-1]
            for k in range(len(r_b) // 2):
                j = len(r_b) - 1 - k
                if j > k + 2:
                    bm.faces.new((r_b[j], r_b[j - 1], r_b[k + 1], r_b[k]))
                elif j == k + 2:
                    bm.faces.new((r_b[j], r_b[k + 1], r_b[k]))

    # Anti-fouling red lower hull (keel -> -0.55 m)
    def lower_prof(y, dk, wl, bg, kl, dz):
        z_top = -0.55
        z_mid = z_top + (kl - z_top) * 0.45
        w_top = max(0.06, wl * 0.96)
        w_bg = max(0.04, min(bg, w_top * 0.96))
        return [(-w_top, z_top), (-w_bg, z_mid), (0.0, kl), (w_bg, z_mid), (w_top, z_top)]

    # Black waterline boot-top (-0.55 m -> +0.42 m), open across interior (no internal z=-0.55 floor)
    def boot_prof(y, dk, wl, bg, kl, dz):
        w0 = max(0.06, wl * 0.96)
        w1 = max(0.07, wl * 1.005)
        return [(-w1, 0.42), (-w0, -0.55), (w0, -0.55), (w1, 0.42)]

    # Admiralty grey upper hull (+0.42 m -> deck sheer), open across interior (no internal z=+0.42 floor)
    def upper_prof(y, dk, wl, bg, kl, dz):
        w_bot = max(0.07, wl * 1.005)
        w_mid = max(0.08, 0.55 * dk + 0.45 * wl)
        w_top = max(0.09, dk)
        z_mid = 0.42 + (dz - 0.42) * 0.55
        return [(-w_top, dz), (-w_mid, z_mid), (-w_bot, 0.42), (w_bot, 0.42), (w_mid, z_mid), (w_top, dz)]

    build_band(bm_lower, ys_full, lower_prof, skip_mid_bridge=False)
    build_band(bm_boot, ys_full, boot_prof, skip_mid_bridge=True)
    # Split upper hull cleanly at forecastle break (Y = 14.50) to eliminate twisted step quads!
    build_band(bm_upper, ys_waist, upper_prof, skip_mid_bridge=True, cap_stern=True, cap_bow=False, force_fcastle=False)
    build_band(bm_upper, ys_fcastle, upper_prof, skip_mid_bridge=True, cap_stern=False, cap_bow=True, force_fcastle=True)

    # Bilge keels along the parallel middle-body bilge turn (open-rooted outward-facing fins so
    # 100% of HullLowerRed faces point strictly outward!)
    bk_ys = [-13.0, -11.0, 11.0, 13.0]
    for s in (-1.0, 1.0):
        # At parallel body, lower_prof line runs from (4.05, -1.428) to (0, -3.40).
        # At z = -2.05, hull x = 2.77. Root fin into hull at x = 2.70, project outboard & down.
        sec_rings = []
        for idx, yy in enumerate(bk_ys):
            proj = 0.04 if idx in (0, 3) else 0.44
            # 4 points ordered so winding matches outward normal
            p_top = (s * 2.66, yy, -1.86)
            p_out_t = (s * (2.76 + proj), yy, -2.02 - proj * 0.35)
            p_out_b = (s * (2.70 + proj), yy, -2.14 - proj * 0.35)
            p_bot = (s * 2.52, yy, -2.20)
            pts_sec = [p_top, p_out_t, p_out_b, p_bot]
            if s < 0:
                pts_sec = list(reversed(pts_sec))
            sec_rings.append([bm_bilge.verts.new(p) for p in pts_sec])
        for i in range(len(sec_rings) - 1):
            r0, r1 = sec_rings[i], sec_rings[i + 1]
            for k in range(3):
                # For s>0: k goes top->out_t->out_b->bot (-Z), i goes +Y.
                # (r0[k], r0[k+1], r1[k+1], r1[k]) -> (-Z) x (+Y) = (+X outward)!
                bm_bilge.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))

    # Corticine decks with subtle two-tone variation: darker outer waterways + worn working centerline
    def build_deck_strip(y_slice: list[float], force_fcastle: bool) -> None:
        prev_out = None
        prev_in = None
        for y in y_slice:
            dk, _, _, _ = hull_half_beam(y)
            if force_fcastle:
                u = max(0.0, (y - FCASTLE_BREAK_Y) / (HALF_LOA - FCASTLE_BREAK_Y))
                dz = FCASTLE_FB + 1.08 * (u ** 1.75)
            else:
                u_aft = max(0.0, (-y - 10.0) / 37.55)
                dz = WAIST_FB + 0.22 * (u_aft ** 1.6)
            hw = max(0.09, dk)
            hw_in = hw * 0.56
            yy = y_shift(y, dz)
            vl = bm_deck.verts.new((-hw, yy, dz))
            vli = bm_deck.verts.new((-hw_in, yy, dz + 0.045))
            vri = bm_deck.verts.new((hw_in, yy, dz + 0.045))
            vr = bm_deck.verts.new((hw, yy, dz))
            cur_out = (vl, vli, vri, vr)
            if prev_out is not None:
                bm_deck.faces.new((prev_out[0], prev_out[1], cur_out[1], cur_out[0]))
                bm_deck.faces.new((prev_out[2], prev_out[3], cur_out[3], cur_out[2]))
            prev_out = cur_out

            wl_v = bm_deck_worn.verts.new((-hw_in, yy, dz + 0.045))
            wc_v = bm_deck_worn.verts.new((0.0, yy, dz + 0.08))
            wr_v = bm_deck_worn.verts.new((hw_in, yy, dz + 0.045))
            cur_in = (wl_v, wc_v, wr_v)
            if prev_in is not None:
                bm_deck_worn.faces.new((prev_in[0], prev_in[1], cur_in[1], cur_in[0]))
                bm_deck_worn.faces.new((prev_in[1], prev_in[2], cur_in[2], cur_in[1]))
            prev_in = cur_in

    build_deck_strip(ys_waist, force_fcastle=False)
    build_deck_strip(ys_fcastle, force_fcastle=True)

    new_mesh_obj("HullLowerRed", bm_lower, mats["HullLowerRed"], smooth=True)
    new_mesh_obj("BilgeKeels", bm_bilge, mats["HullLowerRed"], smooth=False)
    new_mesh_obj("HullBootTop", bm_boot, mats["HullBootTop"], smooth=True)
    new_mesh_obj("HullUpperGrey", bm_upper, mats["HullUpperGrey"], smooth=True)
    new_mesh_obj("DeckCorticine", bm_deck, mats["DeckCorticine"], smooth=False)
    new_mesh_obj("DeckCorticineWorn", bm_deck_worn, mats["DeckCorticineWorn"], smooth=False)


def build_bulwarks_and_rails(mats: dict[str, bpy.types.Material]) -> None:
    """Solid steel forecastle bulwarks + forecastle break bulkhead + stanchioned waist guardrails."""
    bm_bulwark = bmesh.new()
    bm_rails = bmesh.new()

    # Forecastle break vertical bulkhead sealing the waist -> forecastle deck step
    dk_b, _, _, _ = hull_half_beam(FCASTLE_BREAK_Y)
    add_box(
        bm_bulwark,
        (0.0, FCASTLE_BREAK_Y + 0.15, 0.5 * (WAIST_FB + FCASTLE_FB)),
        (dk_b * 1.99, 0.30, FCASTLE_FB - WAIST_FB + 0.06),
    )

    # Solid steel flared forecastle bulwark plating (Y = 14.50 .. 47.45) seated flush into deck
    fc_ys = [14.50, 18.0, 22.0, 26.0, 30.0, 34.0, 38.0, 41.5, 44.5, 46.5, 47.45]
    thick = 0.11
    for s in (-1.0, 1.0):
        # Cross-section loop per station: [out_bot, out_top, in_top, in_bot]
        rings = []
        for y in fc_ys:
            dk, _, _, _ = hull_half_beam(y)
            dz = deck_z_at(y)
            u = (y - 14.50) / (47.45 - 14.50)
            h = 0.62 + 0.22 * (u ** 1.3)  # taller flared bulwark toward the bow stem
            x_out = max(0.09, dk)
            x_in = max(0.01, x_out - thick)
            yy = y_shift(y, dz)
            x_top_out = x_out + 0.04 * u
            x_top_in = max(0.01, x_top_out - thick)
            pts = [
                (s * x_out, yy, dz - 0.05),
                (s * x_top_out, yy, dz + h),
                (s * x_top_in, yy, dz + h),
                (s * x_in, yy, dz - 0.05),
            ]
            if s < 0:
                pts = list(reversed(pts))
            rings.append([bm_bulwark.verts.new(p) for p in pts])

        for i in range(len(rings) - 1):
            r0, r1 = rings[i], rings[i + 1]
            for k in range(4):
                kn = (k + 1) % 4
                bm_bulwark.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
        # Cap aft end (-Y) and bow end (+Y) with strict outward winding for both sides
        if s > 0:
            bm_bulwark.faces.new((rings[0][0], rings[0][1], rings[0][2], rings[0][3]))
            bm_bulwark.faces.new((rings[-1][3], rings[-1][2], rings[-1][1], rings[-1][0]))
        else:
            bm_bulwark.faces.new((rings[0][3], rings[0][2], rings[0][1], rings[0][0]))
            bm_bulwark.faces.new((rings[-1][0], rings[-1][1], rings[-1][2], rings[-1][3]))

    # Low continuous steel toe-rail / waterway coaming along waist & quarterdeck edges (-47.35 .. 14.48)
    waist_coam_ys = [
        -47.35, -45.5, -43.0, -39.5, -35.0, -30.0, -24.0, -18.0, -12.0, -6.0, 0.0, 6.0, 12.0, 14.48,
    ]
    for s in (-1.0, 1.0):
        rings = []
        for y in waist_coam_ys:
            dk, _, _, _ = hull_half_beam(y)
            dz = deck_z_at(y)
            x_out = dk - 0.02
            x_in = x_out - 0.10
            pts = [
                (s * x_out, y, dz - 0.04),
                (s * x_out, y, dz + 0.15),
                (s * x_in, y, dz + 0.15),
                (s * x_in, y, dz - 0.04),
            ]
            if s < 0:
                pts = list(reversed(pts))
            rings.append([bm_bulwark.verts.new(p) for p in pts])
        for i in range(len(rings) - 1):
            r0, r1 = rings[i], rings[i + 1]
            for k in range(4):
                kn = (k + 1) % 4
                bm_bulwark.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
        if s > 0:
            bm_bulwark.faces.new((rings[0][0], rings[0][1], rings[0][2], rings[0][3]))
            bm_bulwark.faces.new((rings[-1][3], rings[-1][2], rings[-1][1], rings[-1][0]))
        else:
            bm_bulwark.faces.new((rings[0][3], rings[0][2], rings[0][1], rings[0][0]))
            bm_bulwark.faces.new((rings[-1][0], rings[-1][1], rings[-1][2], rings[-1][3]))

    # Stanchion-supported waist & quarterdeck handrails (every ~2.55 m, zero floating cylinders!)
    n_spans = 24
    y_start, y_end = -47.25, 14.30
    stanchion_ys = [y_start + (y_end - y_start) * (i / n_spans) for i in range(n_spans + 1)]
    rail_h_top = 0.92
    rail_h_mid = 0.50

    for s in (-1.0, 1.0):
        top_pts = []
        mid_pts = []
        for y in stanchion_ys:
            dk, _, _, _ = hull_half_beam(y)
            dz = deck_z_at(y)
            rx = s * (dk - 0.08)
            # Vertical stanchion post rooted into the deck/toe-rail
            add_cyl(bm_rails, (rx, y, dz - 0.02), (rx, y, dz + rail_h_top + 0.02), 0.032, 0.028, segs=5, cap=False)
            top_pts.append((rx, y, dz + rail_h_top))
            mid_pts.append((rx, y, dz + rail_h_mid))

        # Connect consecutive stanchions with continuous top and middle handrails
        for i in range(len(top_pts) - 1):
            add_cyl(bm_rails, top_pts[i], top_pts[i + 1], 0.028, 0.028, segs=4, cap=False)
            add_cyl(bm_rails, mid_pts[i], mid_pts[i + 1], 0.020, 0.020, segs=4, cap=False)

    # Stern transom stanchions & closing handrails
    dk_st, _, _, _ = hull_half_beam(y_start)
    dz_st = deck_z_at(y_start)
    stern_xs = [-(dk_st - 0.08), -0.95, 0.0, 0.95, (dk_st - 0.08)]
    for x in stern_xs[1:-1]:
        add_cyl(bm_rails, (x, y_start, dz_st - 0.02), (x, y_start, dz_st + rail_h_top + 0.02), 0.032, 0.028, segs=5, cap=False)
    for i in range(len(stern_xs) - 1):
        add_cyl(
            bm_rails,
            (stern_xs[i], y_start, dz_st + rail_h_top),
            (stern_xs[i + 1], y_start, dz_st + rail_h_top),
            0.028, 0.028, segs=4, cap=False,
        )
        add_cyl(
            bm_rails,
            (stern_xs[i], y_start, dz_st + rail_h_mid),
            (stern_xs[i + 1], y_start, dz_st + rail_h_mid),
            0.020, 0.020, segs=4, cap=False,
        )

    new_mesh_obj("BulwarksSteel", bm_bulwark, mats["HullSheerDark"], smooth=False)
    new_mesh_obj("GuardrailsAndStanchions", bm_rails, mats["MastSteel"], smooth=True)


def build_propulsion_and_anchors(mats: dict[str, bpy.types.Material]) -> None:
    bm_bronze = bmesh.new()
    bm_gun = bmesh.new()
    bm_hull = bmesh.new()

    # Balanced naval rudder
    add_beveled_box(bm_hull, (0.0, -44.2, -1.65), (0.28, 2.35, 2.15), bevel=0.05)

    # Twin propeller shafts, A-brackets, 3-blade manganese bronze propellers
    for s in (-1.0, 1.0):
        px = s * 1.95
        add_cyl(bm_gun, (s * 1.45, -31.5, -1.55), (px, -41.8, -2.18), 0.17, 0.14, segs=6, cap=False)
        add_cyl(bm_gun, (s * 0.90, -40.2, -1.20), (px, -40.2, -2.10), 0.10, 0.08, segs=5, cap=False)
        add_cyl(bm_gun, (s * 2.55, -40.2, -1.10), (px, -40.2, -2.10), 0.09, 0.08, segs=5, cap=False)
        add_cyl(bm_bronze, (px, -41.4, -2.18), (px, -42.5, -2.18), 0.24, 0.10, segs=8)
        for b in range(3):
            ang = b * (math.tau / 3.0) + (0.35 if s > 0 else 0.0)
            bx = px + math.cos(ang) * 0.68
            bz = -2.18 + math.sin(ang) * 0.68
            add_box(bm_bronze, (bx, -41.95, bz), (0.12, 0.36, 0.95), (0.45 * s, ang - math.pi * 0.5, 0.0))

    # Anchors nestled flush in bow hawsepipes, anchor chains & windlass
    for s in (-1.0, 1.0):
        ya = 42.2
        dk_a, wl_a, _, _ = hull_half_beam(ya)
        z_anc = deck_z_at(ya) - 1.35
        y_anc = y_shift(ya, z_anc)
        ax = s * (0.55 * dk_a + 0.45 * wl_a - 0.04)
        add_box(bm_gun, (ax, y_anc, z_anc), (0.28, 0.48, 1.15), (0.0, s * 0.16, s * 0.22))
        # Hawsepipe bolster collar
        add_cyl(bm_gun, (s * (dk_a - 0.18), y_shift(ya, z_anc + 0.55), z_anc + 0.55),
                (s * (dk_a + 0.02), y_shift(ya, z_anc + 0.50), z_anc + 0.50), 0.20, 0.22, segs=8)
        # Anchor cable chain from capstan windlass forward to hawsepipe
        add_cyl(bm_gun, (s * 0.55, 36.6, deck_z_at(36.6) + 0.09),
                (s * 0.42, 41.4, deck_z_at(41.4) + 0.09), 0.075, 0.075, segs=6)

    # Capstan / anchor windlass drum
    z_wl = deck_z_at(36.6)
    add_cyl(bm_gun, (-0.72, 36.6, z_wl + 0.50), (0.72, 36.6, z_wl + 0.50), 0.32, 0.32, segs=10)
    for s in (-1.0, 1.0):
        add_box(bm_gun, (s * 0.55, 36.6, z_wl + 0.24), (0.22, 0.50, 0.50))

    # V-shaped steel breakwater ahead of A-gun, strictly bounded inside forecastle bulwarks
    y_bw_fwd = 35.6
    y_bw_aft = 34.0
    dk_bw, _, _, _ = hull_half_beam(y_bw_aft)
    bw_x_end = max(0.5, dk_bw - 0.20)
    bw_dx = bw_x_end
    bw_dy = y_bw_fwd - y_bw_aft
    bw_len = math.hypot(bw_dx, bw_dy)
    bw_ang = math.atan2(bw_dy, bw_dx)
    z_bw = 0.5 * (deck_z_at(y_bw_fwd) + deck_z_at(y_bw_aft))
    for s in (-1.0, 1.0):
        add_beveled_box(
            bm_hull,
            (s * bw_dx * 0.5, 0.5 * (y_bw_fwd + y_bw_aft), z_bw + 0.40),
            (bw_len, 0.18, 0.82),
            bevel=0.03,
            rot_xyz=(0.0, 0.0, -s * bw_ang),
        )

    # Mooring bollards along forecastle and quarterdeck (grounded on deck)
    for by in (39.0, 27.0, -31.5, -40.0):
        dk_m, _, _, _ = hull_half_beam(by)
        dz_m = deck_z_at(by)
        for s in (-1.0, 1.0):
            bx = s * (dk_m - 0.42)
            add_box(bm_gun, (bx, by, dz_m + 0.06), (0.24, 0.62, 0.10))
            for dy in (-0.18, 0.18):
                add_cyl(bm_gun, (bx, by + dy, dz_m + 0.08), (bx, by + dy, dz_m + 0.42), 0.075, 0.085, segs=6)

    new_mesh_obj("PropellersBronze", bm_bronze, mats["Bronze"], smooth=True)
    new_mesh_obj("UnderwaterAndAnchors", bm_gun, mats["Gunmetal"], smooth=True)
    new_mesh_obj("RudderAndBreakwater", bm_hull, mats["HullSheerDark"], smooth=False)


def add_4in_mount(bm_shield: bmesh.types.BMesh, bm_gun: bmesh.types.BMesh,
                  center: tuple[float, float, float], yaw: float = 0.0,
                  elev: float = 0.14) -> None:
    """QF 4-inch (102 mm) Mk V single mount with chamfered/beveled Admiralty CP Mk II shield."""
    cx, cy, cz = center
    rot = Matrix.Translation((cx, cy, cz)) @ Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4()

    def local_bev_box(bm, pos, sz, bevel=0.04, r=(0.0, 0.0, 0.0)):
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((sz[0], sz[1], sz[2], 1.0)))
        b = min(bevel, min(sz) * 0.28)
        if b > 1e-4:
            bmesh.ops.bevel(
                tmp, geom=list(tmp.edges), offset=b, offset_type="OFFSET",
                segments=1, profile=0.5, affect="EDGES", clamp_overlap=True,
            )
        xf = rot @ Matrix.Translation(pos) @ Euler(r, "XYZ").to_matrix().to_4x4()
        bmesh.ops.transform(tmp, matrix=xf, verts=tmp.verts)
        vmap = [bm.verts.new(v.co) for v in tmp.verts]
        for f in tmp.faces:
            bm.faces.new([vmap[v.index] for v in f.verts])
        tmp.free()

    def local_cyl(bm, p0, p1, r0, r1, segs=10):
        v0 = rot @ Vector(p0)
        v1 = rot @ Vector(p1)
        add_cyl(bm, tuple(v0), tuple(v1), r0, r1, segs=segs)

    # Base flange + tapered pedestal seated flush into deck
    local_cyl(bm_gun, (0.0, 0.0, -0.04), (0.0, 0.0, 0.16), 0.88, 0.82, segs=8)
    local_cyl(bm_gun, (0.0, 0.0, 0.14), (0.0, 0.0, 0.96), 0.68, 0.56, segs=8)
    # Trunnion carriage cheeks
    for s in (-1.0, 1.0):
        local_bev_box(bm_gun, (s * 0.24, 0.0, 1.12), (0.14, 0.62, 0.46), bevel=0.02)

    # Sloped, chamfered open-backed Admiralty gun shield:
    # Center sloped front glacis plate
    local_bev_box(bm_shield, (0.0, 0.90, 1.38), (1.36, 0.14, 1.24), bevel=0.04, r=(-0.26, 0.0, 0.0))
    # 45-deg chamfered front corner cheeks seamlessly bridging front plate to side plates
    for s in (-1.0, 1.0):
        local_bev_box(
            bm_shield,
            (s * 0.74, 0.72, 1.38),
            (0.46, 0.13, 1.24),
            bevel=0.035,
            r=(-0.18, 0.0, -s * 0.72),
        )
        # Side splinter shields
        local_bev_box(bm_shield, (s * 0.88, 0.18, 1.37), (0.12, 0.98, 1.24), bevel=0.035)
    # Beveled sloped roof overhang plate
    local_bev_box(bm_shield, (0.0, 0.46, 1.98), (1.76, 0.88, 0.12), bevel=0.035, r=(-0.10, 0.0, 0.0))
    # Mantlet collar around barrel embrasure
    local_bev_box(bm_gun, (0.0, 0.96, 1.36), (0.42, 0.24, 0.44), bevel=0.03, r=(-0.26, 0.0, 0.0))

    # Breech, cradle & stepped 4.57 m tapered barrel
    p_breech = (0.0, -0.52, 1.28)
    dy_tip = math.cos(elev) * 4.57
    dz_tip = math.sin(elev) * 4.57
    p_mid = (0.0, 1.35, 1.28 + 1.87 * math.sin(elev))
    p_tip = (0.0, -0.52 + dy_tip, 1.28 + dz_tip)
    local_cyl(bm_gun, p_breech, p_mid, 0.19, 0.135, segs=7)
    local_cyl(bm_gun, p_mid, p_tip, 0.125, 0.082, segs=7)
    # Muzzle swell ring
    local_cyl(
        bm_gun,
        (0.0, -0.52 + dy_tip * 0.96, 1.28 + dz_tip * 0.96),
        p_tip,
        0.095, 0.095, segs=7,
    )
    # Recoil recuperator cylinder above barrel
    local_cyl(
        bm_gun,
        (0.0, 0.0, 1.54),
        (0.0, 1.48, 1.54 + 1.48 * math.sin(elev)),
        0.095, 0.082, segs=6,
    )


def add_triple_torpedo_tubes(bm_hull: bmesh.types.BMesh, bm_gun: bmesh.types.BMesh,
                             y_center: float, z_deck: float, yaw: float = 0.0) -> None:
    """21-inch triple torpedo tube launcher mount (5.8 m tubes, zero clipping)."""
    rot = Matrix.Translation((0.0, y_center, z_deck)) @ Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4()
    add_cyl(bm_gun, (0.0, y_center, z_deck - 0.04), (0.0, y_center, z_deck + 0.65), 1.42, 1.30, segs=10)
    for tx in (-0.70, 0.0, 0.70):
        p0 = rot @ Vector((tx, -2.90, 1.05))
        p1 = rot @ Vector((tx, 2.90, 1.05))
        add_cyl(bm_hull, tuple(p0), tuple(p1), 0.30, 0.30, segs=8)
        p_cap = rot @ Vector((tx, 3.02, 1.05))
        add_cyl(bm_gun, tuple(p1), tuple(p_cap), 0.32, 0.27, segs=8)
        # Breech impulse cap
        p_br = rot @ Vector((tx, -3.00, 1.05))
        add_cyl(bm_gun, tuple(p_br), tuple(p0), 0.27, 0.31, segs=8)
    # Saddle bands tying the 3 tubes together
    for ty in (-1.2, 1.2):
        xf = rot @ Matrix.Translation((0.0, ty, 0.85)) @ Matrix.Diagonal((2.05, 0.24, 0.38, 1.0))
        bmesh.ops.create_cube(bm_gun, size=1.0, matrix=xf)
    # Beveled operator control cab offset to one side
    cab_pos = rot @ Vector((1.16, -0.35, 1.35))
    add_beveled_box(bm_hull, tuple(cab_pos), (0.64, 1.38, 1.12), bevel=0.05, rot_xyz=(0.0, 0.0, yaw))


def add_carley_raft(bm_canvas: bmesh.types.BMesh, bm_wood: bmesh.types.BMesh,
                    bm_steel: bmesh.types.BMesh, wall_x: float, side: float,
                    cy: float, cz: float, length: float = 2.15, height: float = 1.25) -> None:
    """Sculpted oval Carley float life raft mounted flush onto a superstructure wall with brackets."""
    # Oval ring sweeps around the vertical YZ plane at X = side * (wall_x + tube_r + 0.01)
    tube_r = 0.16
    x_ctr = side * (wall_x + tube_r - 0.01)  # inner face kisses wall at wall_x - 0.01 (zero air gap!)
    ry = length * 0.5 - tube_r
    rz = height * 0.5 - tube_r

    n_loop = 12
    n_prof = 6
    rings = []
    for i in range(n_loop):
        th = (i / n_loop) * math.tau
        # Stadium-like flattened oval
        ct, st = math.cos(th), math.sin(th)
        py = cy + ct * ry
        pz = cz + st * rz
        # Outward normal in YZ plane
        ny = ct / max(0.01, ry)
        nz = st / max(0.01, rz)
        nlen = math.hypot(ny, nz)
        ny /= nlen
        nz /= nlen
        ring = []
        for k in range(n_prof):
            ph = (k / n_prof) * math.tau
            cp, sp = math.cos(ph), math.sin(ph)
            vx = x_ctr + sp * tube_r
            vy = py + ny * cp * tube_r
            vz = pz + nz * cp * tube_r
            ring.append(bm_canvas.verts.new((vx, vy, vz)))
        rings.append(ring)

    for i in range(n_loop):
        inext = (i + 1) % n_loop
        r0, r1 = rings[i], rings[inext]
        for k in range(n_prof):
            kn = (k + 1) % n_prof
            # Winding: verify outward normal on torus
            # i goes CCW in YZ (t = (-sin, cos)); k goes from outward (+radial) toward +X
            # (r0[k], r1[k], r1[kn], r0[kn]) -> t x (+X) = +radial?
            # t = (0, -sin, cos), u = (1, 0, 0): t x u = (0, cos, sin) = +radial! Outward!
            bm_canvas.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

    # Recessed slatted wooden oval floor snugly filling the Carley float interior (zero corner slits)
    add_box(bm_wood, (x_ctr - side * 0.03, cy, cz), (0.06, length * 0.78, height * 0.68))

    # Two heavy steel mounting brackets anchored directly into the superstructure wall
    for dy in (-length * 0.28, length * 0.28):
        # Bracket penetrates 0.14 m into the wall and cradles the bottom & top of the Carley float
        add_box(
            bm_steel,
            (side * (wall_x + tube_r * 0.55), cy + dy, cz - height * 0.50),
            (tube_r * 2.2 + 0.14, 0.10, 0.08),
        )
        add_box(
            bm_steel,
            (side * (wall_x + tube_r * 0.55), cy + dy, cz + height * 0.50),
            (tube_r * 2.2 + 0.14, 0.10, 0.08),
        )


def add_ships_boat(bm_white: bmesh.types.BMesh, bm_gunwale: bmesh.types.BMesh,
                   bm_wood: bmesh.types.BMesh, cx: float, cy: float, z_keel: float,
                   blen: float, bw: float, double_ended: bool = True) -> float:
    """Build a solid, double-walled pointed clinker naval ship's boat with recessed thwarts.

    Uses both outer clinker hull skin and inner cockpit lining (0 backfaces visible from above).
    Returns the gunwale Z elevation at midships.
    """
    n_st = 9
    depth = 0.72
    z_gun = z_keel + depth
    wall_t = 0.055

    def width_factor(u: float) -> float:
        if double_ended:
            return max(0.03, math.sin(u * math.pi) ** 0.72)
        if u < 0.18:
            return 0.34 + 0.66 * math.sin((u / 0.18) * math.pi * 0.5) * 0.55
        return max(0.03, math.sin(min(1.0, (u - 0.05) / 0.95) * math.pi) ** 0.68)

    rings_out = []
    rings_in = []
    gun_port = []
    gun_stbd = []

    for i in range(n_st):
        u = i / (n_st - 1)
        y = cy + (u - 0.5) * blen
        hb = bw * 0.5 * width_factor(u)
        hb_in = max(0.01, hb - wall_t)
        sheer = 0.16 * ((2.0 * u - 1.0) ** 2)
        zg = z_gun + sheer
        zk = z_keel + 0.14 * ((2.0 * u - 1.0) ** 4)
        zk_in = zk + wall_t

        pts_o = [
            (cx - hb, y, zg),
            (cx - hb * 0.94, y, zk + (zg - zk) * 0.58),
            (cx - hb * 0.66, y, zk + (zg - zk) * 0.22),
            (cx, y, zk),
            (cx + hb * 0.66, y, zk + (zg - zk) * 0.22),
            (cx + hb * 0.94, y, zk + (zg - zk) * 0.58),
            (cx + hb, y, zg),
        ]
        pts_i = [
            (cx - hb_in, y, zg),
            (cx - hb_in * 0.94, y, zk_in + (zg - zk_in) * 0.58),
            (cx - hb_in * 0.66, y, zk_in + (zg - zk_in) * 0.22),
            (cx, y, zk_in),
            (cx + hb_in * 0.66, y, zk_in + (zg - zk_in) * 0.22),
            (cx + hb_in * 0.94, y, zk_in + (zg - zk_in) * 0.58),
            (cx + hb_in, y, zg),
        ]
        rings_out.append([bm_white.verts.new(p) for p in pts_o])
        rings_in.append([bm_white.verts.new(p) for p in pts_i])
        gun_port.append((cx - hb, y, zg))
        gun_stbd.append((cx + hb, y, zg))

    # Outer clinker skin (outward normals) + Inner cockpit lining (inward-into-cockpit normals, zero backfaces!)
    for i in range(n_st - 1):
        ro0, ro1 = rings_out[i], rings_out[i + 1]
        ri0, ri1 = rings_in[i], rings_in[i + 1]
        for k in range(len(ro0) - 1):
            bm_white.faces.new((ro0[k], ro1[k], ro1[k + 1], ro0[k + 1]))
            bm_white.faces.new((ri0[k], ri0[k + 1], ri1[k + 1], ri1[k]))
        # Top gunwale rim bridging outer and inner walls (+Z normal)
        bm_white.faces.new((ro0[0], ri0[0], ri1[0], ro1[0]))
        bm_white.faces.new((ri0[-1], ro0[-1], ro1[-1], ri1[-1]))

    # Cap stern & bow outer faces cleanly
    rs = rings_out[0]
    for k in range(len(rs) // 2):
        j = len(rs) - 1 - k
        if j > k + 2:
            bm_white.faces.new((rs[k], rs[k + 1], rs[j - 1], rs[j]))
        elif j == k + 2:
            bm_white.faces.new((rs[k], rs[k + 1], rs[j]))
    rb = rings_out[-1]
    for k in range(len(rb) // 2):
        j = len(rb) - 1 - k
        if j > k + 2:
            bm_white.faces.new((rb[j], rb[j - 1], rb[k + 1], rb[k]))
        elif j == k + 2:
            bm_white.faces.new((rb[j], rb[k + 1], rb[k]))

    # Recessed wooden floorboards strictly inside the hull
    add_box(bm_wood, (cx, cy, z_keel + 0.34), (bw * 0.50, blen * 0.56, 0.06))
    # 4 transverse wooden rowing thwarts sized strictly inside inner hull width (zero poke-through!)
    for frac in (-0.26, -0.09, 0.09, 0.26):
        ty = cy + frac * blen
        u = 0.5 + frac
        wf = width_factor(u)
        tw = max(0.28, (bw * wf - 2.0 * wall_t) * 0.86)
        add_box(bm_wood, (cx, ty, z_gun - 0.11), (tw, 0.24, 0.05))

    # Varnished hardwood gunwale rubbing strakes & hull-hugging keel timber
    add_tube_polyline(bm_gunwale, gun_port, [0.045] * len(gun_port), segs=4, cap_ends=True)
    add_tube_polyline(bm_gunwale, gun_stbd, [0.045] * len(gun_stbd), segs=4, cap_ends=True)
    add_box(bm_gunwale, (cx, cy, z_keel + 0.01), (0.09, blen * 0.60, 0.08))

    return z_gun


def add_curved_davit(bm_mast: bmesh.types.BMesh, bm_gun: bmesh.types.BMesh,
                     side: float, y_pos: float, z_deck: float,
                     boat_cx: float, boat_gunwale_z: float) -> None:
    """Properly curved C-shaped gooseneck radial davit rising outboard of boat and arching overhead.

    Zero geometry intersects the ship's boat; a thin vertical tackle fall connects the
    overhead davit head down to the boat's lifting hook.
    """
    x_base = side * 4.35  # Strictly outboard of boat (max boat outer edge <= 4.28 m)
    z_top = boat_gunwale_z + 1.15
    pts = [
        (x_base, y_pos, z_deck - 0.04),
        (x_base, y_pos, boat_gunwale_z + 0.25),
        (x_base, y_pos, boat_gunwale_z + 0.62),
        (side * 4.24, y_pos, boat_gunwale_z + 0.94),
        (side * 3.98, y_pos, z_top),
        (side * 3.68, y_pos, z_top + 0.02),
        (boat_cx, y_pos, boat_gunwale_z + 1.06),
    ]
    radii = [0.085, 0.078, 0.072, 0.066, 0.060, 0.054, 0.048]
    add_tube_polyline(bm_mast, pts, radii, segs=6, cap_ends=True)

    # Heavy deck socket flange collar
    add_cyl(bm_gun, (x_base, y_pos, z_deck - 0.02), (x_base, y_pos, z_deck + 0.34), 0.14, 0.11, segs=6)
    # Pulley block at davit tip
    add_box(bm_gun, (boat_cx, y_pos, boat_gunwale_z + 0.96), (0.10, 0.14, 0.18))
    # Vertical hoisting fall wire down to boat's lifting hook inside the bow/stern
    add_cyl(
        bm_gun,
        (boat_cx, y_pos, boat_gunwale_z + 0.92),
        (boat_cx, y_pos, boat_gunwale_z - 0.06),
        0.020, 0.020, segs=4, cap=False,
    )


def build_superstructure_and_armaments(mats: dict[str, bpy.types.Material]) -> None:
    bm_super = bmesh.new()
    bm_light = bmesh.new()
    bm_dark = bmesh.new()
    bm_gun = bmesh.new()
    bm_glass = bmesh.new()
    bm_lens = bmesh.new()
    bm_canvas = bmesh.new()
    bm_mast = bmesh.new()
    bm_white = bmesh.new()
    bm_gunwale = bmesh.new()
    bm_wood = bmesh.new()
    bm_dc = bmesh.new()

    # ------------------------------------------------------------------
    # 1. Forward deckhouse supporting superfiring B-gun
    # ------------------------------------------------------------------
    add_beveled_box(bm_super, (0.0, 21.0, FCASTLE_FB + 1.12), (4.60, 7.60, 2.38), bevel=0.06)
    add_box(bm_dark, (0.0, 21.0, FCASTLE_FB + 2.34), (4.66, 7.68, 0.10))

    # ------------------------------------------------------------------
    # 2. Tiered Admiralty V-class bridge block (solidly grounded to waist & forecastle!)
    # ------------------------------------------------------------------
    # Lower bridge trunk extends down to WAIST_FB - 0.04 so aft portion (Y=11.5..14.5) never hovers
    z_br_bot = WAIST_FB - 0.04
    z_br_top = FCASTLE_FB + 3.70
    add_beveled_box(
        bm_super,
        (0.0, 14.7, 0.5 * (z_br_bot + z_br_top)),
        (5.40, 6.40, z_br_top - z_br_bot),
        bevel=0.07,
    )

    # Upper wheelhouse & chartroom block
    add_beveled_box(bm_light, (0.0, 15.2, FCASTLE_FB + 4.45), (5.65, 5.20, 1.95), bevel=0.06)
    # Teak open compass platform deck floor
    add_box(bm_wood, (0.0, 15.2, FCASTLE_FB + 5.44), (5.50, 5.05, 0.06))

    # Bridge wings (width 8.80 m <= 9.0 m beam) + diagonal structural support knee brackets underneath
    add_beveled_box(bm_light, (0.0, 15.6, FCASTLE_FB + 4.95), (8.80, 2.55, 0.44), bevel=0.04)
    add_box(bm_wood, (0.0, 15.6, FCASTLE_FB + 5.18), (8.64, 2.38, 0.05))
    for s in (-1.0, 1.0):
        for ky in (14.65, 16.55):
            add_cyl(
                bm_mast,
                (s * 2.68, ky, FCASTLE_FB + 3.55),
                (s * 4.22, ky, FCASTLE_FB + 4.76),
                0.08, 0.07, segs=6,
            )

    # Canvas wind dodgers wrapping open compass platform & bridge wings
    add_box(bm_canvas, (0.0, 17.84, FCASTLE_FB + 5.82), (5.88, 0.16, 1.08))
    for s in (-1.0, 1.0):
        add_box(bm_canvas, (s * 4.35, 15.6, FCASTLE_FB + 5.68), (0.16, 2.52, 1.02))
        add_box(bm_canvas, (s * 3.66, 16.84, FCASTLE_FB + 5.68), (1.42, 0.16, 1.02))
        add_box(bm_canvas, (s * 3.66, 14.36, FCASTLE_FB + 5.68), (1.42, 0.16, 1.02))

    # Glazed wheelhouse windows + vertical steel mullions
    add_box(bm_glass, (0.0, 17.81, FCASTLE_FB + 4.82), (4.10, 0.10, 0.62))
    for mx in (-1.35, 0.0, 1.35):
        add_box(bm_light, (mx, 17.85, FCASTLE_FB + 4.82), (0.10, 0.08, 0.66))
    for s in (-1.0, 1.0):
        add_box(bm_glass, (s * 2.83, 16.25, FCASTLE_FB + 4.82), (0.09, 2.25, 0.62))
        add_box(bm_light, (s * 2.86, 16.25, FCASTLE_FB + 4.82), (0.08, 0.10, 0.66))

    # Side scuttles / portholes along lower bridge & forward deckhouse
    for py in (13.2, 15.0, 16.8):
        for s in (-1.0, 1.0):
            add_cyl(bm_glass, (s * 2.66, py, FCASTLE_FB + 2.55), (s * 2.75, py, FCASTLE_FB + 2.55), 0.18, 0.18, segs=10)
    for py in (18.8, 21.0, 23.2):
        for s in (-1.0, 1.0):
            add_cyl(bm_glass, (s * 2.26, py, FCASTLE_FB + 1.35), (s * 2.34, py, FCASTLE_FB + 1.35), 0.16, 0.16, segs=10)

    # Director control tower & 12-ft stereoscopic rangefinder bar atop bridge
    add_beveled_box(bm_light, (0.0, 14.9, FCASTLE_FB + 6.42), (1.85, 1.95, 1.68), bevel=0.05)
    add_cyl(bm_gun, (-1.95, 15.0, FCASTLE_FB + 7.45), (1.95, 15.0, FCASTLE_FB + 7.45), 0.22, 0.22, segs=10)
    add_beveled_box(bm_light, (0.0, 15.0, FCASTLE_FB + 7.45), (1.40, 0.85, 0.68), bevel=0.04)

    # Port & starboard 20 mm Oerlikon AA mounts on bridge wings (with gun shields)
    for s in (-1.0, 1.0):
        ox, oy, oz = s * 3.85, 15.5, FCASTLE_FB + 5.18
        add_cyl(bm_gun, (ox, oy, oz), (ox, oy, oz + 0.96), 0.22, 0.15, segs=8)
        add_box(bm_light, (ox, oy + 0.22, oz + 1.02), (0.52, 0.06, 0.56), (-0.20, 0.0, 0.0))
        add_cyl(bm_gun, (ox, oy - 0.15, oz + 0.98), (ox, oy + 1.30, oz + 1.52), 0.050, 0.036, segs=6)

    # ------------------------------------------------------------------
    # 3. Tripod foremast, yardarms, wireless aerials, jackstaff & ensign staff
    # ------------------------------------------------------------------
    add_cyl(bm_mast, (0.0, 12.1, WAIST_FB + 0.5), (0.0, 10.6, 21.8), 0.28, 0.10, segs=10)
    for s in (-1.0, 1.0):
        add_cyl(bm_mast, (s * 1.85, 8.8, WAIST_FB + 1.75), (0.0, 11.1, 16.4), 0.17, 0.12, segs=8)

    # Pole mainmast on aft deckhouse
    add_cyl(bm_mast, (0.0, -28.6, WAIST_FB + 1.85), (0.0, -29.6, 15.2), 0.22, 0.08, segs=8)
    add_cyl(bm_mast, (-2.60, -29.4, 12.6), (2.60, -29.4, 12.6), 0.06, 0.05, segs=6)

    # Wireless aerial stays with exact mast/yardarm endpoints
    # Mainmast at z=13.6 has y = -28.6 - 1.0*(13.6-5.45)/(15.2-5.45) = -29.44
    add_cyl(bm_mast, (0.0, 10.85, 19.0), (0.0, -29.44, 13.6), 0.032, 0.032, segs=4, cap=False)
    add_cyl(bm_mast, (-2.1, 10.85, 19.0), (-2.1, -29.4, 12.6), 0.024, 0.024, segs=4, cap=False)
    add_cyl(bm_mast, (2.1, 10.85, 19.0), (2.1, -29.4, 12.6), 0.024, 0.024, segs=4, cap=False)

    # Bow jackstaff & stern ensign staff (strictly inside [-47.55, +47.55] LOA!)
    z_js = deck_z_at(46.9)
    add_cyl(bm_mast, (0.0, 46.9, z_js - 0.05), (0.0, 47.15, z_js + 2.55), 0.055, 0.035, segs=5)
    add_cyl(bm_mast, (0.0, 11.1, 16.5), (0.0, 47.12, z_js + 2.25), 0.028, 0.028, segs=4, cap=False)
    z_es = deck_z_at(-46.8)
    add_cyl(bm_mast, (0.0, -46.8, z_es - 0.05), (0.0, -47.25, z_es + 3.10), 0.055, 0.035, segs=5)

    # Crow's nest / lookout platform & RDF lantern
    add_cyl(bm_mast, (0.0, 11.18, 15.8), (0.0, 11.18, 16.8), 0.95, 1.02, segs=10)
    add_cyl(bm_mast, (0.0, 11.10, 17.5), (0.0, 11.10, 18.2), 0.55, 0.55, segs=8)
    # Fore yardarm, Type 286/291 radar aerial frame & gaff
    add_cyl(bm_mast, (-4.10, 10.85, 19.0), (4.10, 10.85, 19.0), 0.08, 0.06, segs=6)
    add_cyl(bm_mast, (-1.85, 10.65, 21.2), (1.85, 10.65, 21.2), 0.06, 0.06, segs=5)
    add_box(bm_mast, (0.0, 10.65, 21.2), (2.20, 0.14, 0.85))
    add_cyl(bm_mast, (0.0, 11.1, 16.5), (0.0, 7.6, 19.3), 0.07, 0.04, segs=5)

    # ------------------------------------------------------------------
    # 4. Midships boiler casing & two raked Admiralty oval funnels
    #    Single continuous casing Y = [-7.2, +11.6] meeting lower bridge trunk seamlessly (0 z-fighting!)
    # ------------------------------------------------------------------
    add_beveled_box(bm_super, (0.0, 2.2, WAIST_FB + 0.88), (4.84, 18.8, 1.84), bevel=0.05)
    add_box(bm_dark, (0.0, 2.2, WAIST_FB + 1.84), (4.92, 18.88, 0.10))

    # Fore funnel (taller, centered at Y = +6.4, aft base edge at +4.28)
    add_oval_prism(bm_super, (0.0, 6.4), WAIST_FB + 1.80, 11.4, 1.42, 2.12, rake_dy=-1.10, segs=18)
    add_oval_prism(bm_dark, (0.0, 5.30), 11.4, 12.6, 1.45, 2.16, rake_dy=-0.16, segs=18)
    # Aft funnel (shorter, centered at Y = -4.8, fore base edge at -2.92, aft base edge at -6.68)
    add_oval_prism(bm_super, (0.0, -4.8), WAIST_FB + 1.80, 9.8, 1.24, 1.88, rake_dy=-0.95, segs=18)
    add_oval_prism(bm_dark, (0.0, -5.75), 9.8, 10.9, 1.27, 1.92, rake_dy=-0.14, segs=18)

    # Funnel steam pipes + mounting collar bands
    add_cyl(bm_gun, (0.0, 8.66, WAIST_FB + 1.85), (0.0, 7.62, 11.2), 0.13, 0.12, segs=8)
    add_cyl(bm_gun, (0.0, -2.78, WAIST_FB + 1.85), (0.0, -3.68, 9.6), 0.11, 0.10, segs=8)

    # Boiler room cowl vents flanking fore funnel
    for s in (-1.0, 1.0):
        add_cyl(bm_light, (s * 1.95, 6.2, WAIST_FB + 1.84), (s * 1.95, 6.2, WAIST_FB + 3.05), 0.22, 0.22, segs=8)
        add_cyl(bm_light, (s * 1.95, 6.1, WAIST_FB + 3.08), (s * 1.95, 6.52, WAIST_FB + 3.12), 0.24, 0.34, segs=8)

    # ------------------------------------------------------------------
    # 5. SEPARATED Midships 2-pdr Pom-Pom Bandstand (Y = +1.75)
    #    & Elevated 44-inch Searchlight Tower Platform (Y = -1.35)
    #    Horizontal gap = 0.82 m, vertical step = 1.05 m — ZERO intersection!
    # ------------------------------------------------------------------
    z_casing_top = WAIST_FB + 1.84  # 5.44 m

    # Station A: 2-pdr QF Pom-Pom AA bandstand at Y = +1.75 (Y in [+0.47, +3.03], clear of fore funnel +4.28)
    y_pp = 1.75
    z_pp_deck = z_casing_top + 1.22  # 6.66 m
    add_cyl(bm_light, (0.0, y_pp, z_casing_top - 0.02), (0.0, y_pp, z_pp_deck), 1.22, 1.28, segs=12)
    add_cyl(bm_dark, (0.0, y_pp, z_pp_deck - 0.02), (0.0, y_pp, z_pp_deck + 0.04), 1.22, 1.22, segs=12)
    # Hollow splinter-shield parapet wall around the pom-pom gun tub
    add_hollow_ring_wall(bm_light, (0.0, y_pp), z_pp_deck, z_pp_deck + 0.78, 1.16, 1.28, segs=12)
    # Pom-pom pedestal, receiver housing, ammo hoppers, and twin water-cooled barrels aimed fwd-stbd-up
    add_cyl(bm_gun, (0.0, y_pp, z_pp_deck), (0.0, y_pp, z_pp_deck + 0.92), 0.42, 0.34, segs=8)
    pp_rot = Matrix.Translation((0.0, y_pp, z_pp_deck + 0.98)) @ Euler((0.0, 0.0, -0.32), "XYZ").to_matrix().to_4x4()
    pp_breech = pp_rot @ Vector((0.0, -0.05, 0.08))
    add_beveled_box(bm_gun, tuple(pp_breech), (0.68, 0.86, 0.48), bevel=0.04, rot_xyz=(0.0, 0.0, -0.32))
    for sx in (-0.20, 0.20):
        p0 = pp_rot @ Vector((sx, 0.25, 0.14))
        p1 = pp_rot @ Vector((sx, 1.55, 0.78))
        add_cyl(bm_gun, tuple(p0), tuple(p1), 0.072, 0.055, segs=6)
        # Flash hider cone
        p2 = pp_rot @ Vector((sx, 1.66, 0.83))
        add_cyl(bm_gun, tuple(p1), tuple(p2), 0.055, 0.075, segs=6)

    # Station B: Elevated 44-inch Searchlight Tower Platform at Y = -1.35 (Y in [-2.35, -0.35])
    # Clear of pom-pom (+0.47) by 0.82 m and clear of aft funnel (-2.92) by 0.57 m!
    y_sl = -1.35
    z_sl_deck = z_casing_top + 2.26  # 7.70 m (1.04 m higher than pom-pom deck!)
    # Central structural steel support column + 4 angled support struts
    add_cyl(bm_super, (0.0, y_sl, z_casing_top - 0.02), (0.0, y_sl, z_sl_deck), 0.56, 0.52, segs=10)
    for k in range(4):
        a = (k + 0.5) * (math.pi * 0.5)
        add_cyl(
            bm_mast,
            (math.cos(a) * 0.50, y_sl + math.sin(a) * 0.50, z_casing_top + 1.15),
            (math.cos(a) * 0.92, y_sl + math.sin(a) * 0.92, z_sl_deck - 0.05),
            0.055, 0.050, segs=5, cap=False,
        )
    # Circular elevated searchlight platform deck + safety stanchions & circular handrail
    add_cyl(bm_light, (0.0, y_sl, z_sl_deck - 0.14), (0.0, y_sl, z_sl_deck), 1.00, 1.00, segs=12)
    add_cyl(bm_dark, (0.0, y_sl, z_sl_deck), (0.0, y_sl, z_sl_deck + 0.04), 0.96, 0.96, segs=12)
    n_sl_st = 8
    sl_rail_r = 0.94
    sl_st_pts = []
    for k in range(n_sl_st):
        a = (k / n_sl_st) * math.tau
        px = math.cos(a) * sl_rail_r
        py = y_sl + math.sin(a) * sl_rail_r
        add_cyl(bm_mast, (px, py, z_sl_deck), (px, py, z_sl_deck + 0.86), 0.026, 0.024, segs=4, cap=False)
        sl_st_pts.append((px, py, z_sl_deck + 0.84))
    for k in range(n_sl_st):
        add_cyl(bm_mast, sl_st_pts[k], sl_st_pts[(k + 1) % n_sl_st], 0.024, 0.024, segs=4, cap=False)

    # Searchlight pedestal, U-shaped yoke arms & 44-inch projector drum with reflective lens
    sl_yaw = 2.45  # aimed aft-port cleanly away from both funnels and pom-pom
    sl_elev = 0.18
    sl_rot = Matrix.Translation((0.0, y_sl, z_sl_deck + 0.04)) @ Euler((0.0, 0.0, sl_yaw), "XYZ").to_matrix().to_4x4()
    add_cyl(bm_gun, (0.0, y_sl, z_sl_deck + 0.02), (0.0, y_sl, z_sl_deck + 0.56), 0.30, 0.24, segs=10)
    # U-yoke base & trunnion arms
    yoke_base = sl_rot @ Vector((0.0, 0.0, 0.56))
    add_box(bm_mast, tuple(yoke_base), (1.16, 0.18, 0.12), (0.0, 0.0, sl_yaw))
    for s in (-1.0, 1.0):
        a0 = sl_rot @ Vector((s * 0.54, 0.0, 0.58))
        a1 = sl_rot @ Vector((s * 0.54, 0.0, 1.18))
        add_cyl(bm_mast, tuple(a0), tuple(a1), 0.055, 0.050, segs=6)
    # 44-inch cylindrical drum (radius 0.50 m, length 0.86 m) + bright glass front lens
    drum_rot = sl_rot @ Matrix.Translation((0.0, 0.0, 1.15)) @ Euler((sl_elev, 0.0, 0.0), "XYZ").to_matrix().to_4x4()
    d0 = drum_rot @ Vector((0.0, -0.44, 0.0))
    d1 = drum_rot @ Vector((0.0, 0.40, 0.0))
    d_lens = drum_rot @ Vector((0.0, 0.44, 0.0))
    add_cyl(bm_light, tuple(d0), tuple(d1), 0.50, 0.50, segs=12)
    add_cyl(bm_lens, tuple(d1), tuple(d_lens), 0.44, 0.44, segs=12)
    # Rear cooling lamp housing
    d_back = drum_rot @ Vector((0.0, -0.58, 0.0))
    add_cyl(bm_gun, tuple(d_back), tuple(d0), 0.26, 0.34, segs=8)

    # ------------------------------------------------------------------
    # 6. Pointed Clinker Ship's Boats & Properly Curved C-Shaped Davits
    # ------------------------------------------------------------------
    boat_specs = [
        (-1.0, 7.6, 1.65, True),   # Port: 27 ft double-ended naval whaler
        (1.0, 6.2, 1.55, False),   # Starboard: 20 ft naval motor cutter
    ]
    for s, blen, bw, dbl in boat_specs:
        bx = s * 3.45  # Centered cleanly between casing (2.42) and hull edge (4.50)
        by = 0.8
        bz_keel = WAIST_FB + 1.55
        z_gun = add_ships_boat(bm_white, bm_gunwale, bm_wood, bx, by, bz_keel, blen, bw, double_ended=dbl)
        dy_dav = blen * 0.43
        for yd in (by - dy_dav, by + dy_dav):
            add_curved_davit(bm_mast, bm_gun, s, yd, WAIST_FB, bx, z_gun)
        # Outboard griping spar linking the two davit posts outside the boat hull
        add_cyl(
            bm_mast,
            (s * 4.30, by - dy_dav, z_gun - 0.16),
            (s * 4.30, by + dy_dav, z_gun - 0.16),
            0.042, 0.042, segs=6,
        )

    # ------------------------------------------------------------------
    # 7. Flush-Mounted Oval Carley Life Rafts (Bridge walls & Aft deckhouse walls)
    # ------------------------------------------------------------------
    for s in (-1.0, 1.0):
        # Mounted flush onto lower bridge side walls (X = ±2.70, Y in [11.5, 17.9], Z in [3.56, 8.75])
        add_carley_raft(bm_canvas, bm_wood, bm_mast, 2.70, s, 14.5, FCASTLE_FB + 1.35, length=2.20, height=1.28)
        # Mounted flush onto aft deckhouse side walls (X = ±2.325, Y in [-29.2, -21.0], Z in [3.60, 5.50])
        add_carley_raft(bm_canvas, bm_wood, bm_mast, 2.325, s, -22.8, WAIST_FB + 1.02, length=2.05, height=1.22)

    # ------------------------------------------------------------------
    # 8. Twin Triple 21-inch Torpedo Tube Mounts (clear of casing & aft deckhouse!)
    # ------------------------------------------------------------------
    add_triple_torpedo_tubes(bm_light, bm_gun, -10.7, WAIST_FB, yaw=0.0)
    add_triple_torpedo_tubes(bm_light, bm_gun, -17.3, WAIST_FB, yaw=math.pi)

    # ------------------------------------------------------------------
    # 9. Aft Deckhouse supporting X-gun & emergency steering (Y = [-29.2, -21.0])
    # ------------------------------------------------------------------
    add_beveled_box(bm_super, (0.0, -25.1, WAIST_FB + 0.94), (4.65, 8.20, 1.94), bevel=0.06)
    add_box(bm_dark, (0.0, -25.1, WAIST_FB + 1.94), (4.72, 8.28, 0.10))
    for py in (-27.0, -25.0):
        for s in (-1.0, 1.0):
            add_cyl(bm_glass, (s * 2.28, py, WAIST_FB + 1.15), (s * 2.36, py, WAIST_FB + 1.15), 0.15, 0.15, segs=8)

    # ------------------------------------------------------------------
    # 10. 4x QF 4-inch (102 mm) Mk V Single Shielded Mounts (A, B, X, Y)
    # ------------------------------------------------------------------
    add_4in_mount(bm_light, bm_gun, (0.0, 30.8, deck_z_at(30.8)), yaw=0.0, elev=0.12)
    add_4in_mount(bm_light, bm_gun, (0.0, 21.8, FCASTLE_FB + 2.38), yaw=0.0, elev=0.14)
    add_4in_mount(bm_light, bm_gun, (0.0, -23.0, WAIST_FB + 1.98), yaw=math.pi, elev=0.14)
    add_4in_mount(bm_light, bm_gun, (0.0, -34.5, deck_z_at(-34.5)), yaw=math.pi, elev=0.12)

    # ------------------------------------------------------------------
    # 11. Stern ASW Depth-Charge Racks & Port/Starboard Throwers
    # ------------------------------------------------------------------
    z_stern = deck_z_at(-43.0)
    for s in (-1.0, 1.0):
        add_box(bm_gun, (s * 1.45, -43.5, z_stern + 0.42), (0.85, 5.20, 0.22))
        # Rack support legs down to quarterdeck
        for ly in (-41.2, -43.5, -45.8):
            add_box(bm_gun, (s * 1.45, ly, z_stern + 0.18), (0.82, 0.12, 0.42))
        for k in range(5):
            dy = -41.4 - k * 1.02
            add_cyl(bm_dc, (s * 1.45 - 0.36, dy, z_stern + 0.80),
                    (s * 1.45 + 0.36, dy, z_stern + 0.80), 0.25, 0.25, segs=6)
        # Depth charge thrower mortar flanking Y-gun
        add_cyl(bm_gun, (s * 2.85, -36.5, deck_z_at(-36.5) + 0.08),
                (s * 3.35, -36.5, deck_z_at(-36.5) + 1.15), 0.28, 0.24, segs=8)

    new_mesh_obj("SuperstructureMid", bm_super, mats["SuperMid"], smooth=False)
    new_mesh_obj("SuperstructureLight", bm_light, mats["SuperLight"], smooth=False)
    new_mesh_obj("FunnelCapsAndDecks", bm_dark, mats["FunnelCap"], smooth=False)
    new_mesh_obj("NavalWeaponsGunmetal", bm_gun, mats["Gunmetal"], smooth=True)
    new_mesh_obj("BridgeWindows", bm_glass, mats["BridgeGlass"], smooth=False)
    new_mesh_obj("SearchlightLens", bm_lens, mats["SearchlightLens"], smooth=True)
    new_mesh_obj("BridgeDodgersAndRafts", bm_canvas, mats["Canvas"], smooth=False)
    new_mesh_obj("MastsAndDavits", bm_mast, mats["MastSteel"], smooth=True)
    new_mesh_obj("ShipsBoats", bm_white, mats["BoatWhite"], smooth=True)
    new_mesh_obj("BoatGunwales", bm_gunwale, mats["BoatGunwale"], smooth=True)
    new_mesh_obj("DeckWoodTrim", bm_wood, mats["DeckWood"], smooth=False)
    new_mesh_obj("DepthCharges", bm_dc, mats["DepthCharge"], smooth=True)


def verify_hull_normals_and_bounds() -> None:
    """Programmatic QA gate: >= 99% outward normals on hull meshes + LOA ~95.1 m."""
    hull_names = ("HullLowerRed", "HullBootTop", "HullUpperGrey")
    for name in hull_names:
        obj = bpy.data.objects.get(name)
        assert obj is not None, f"Missing hull object {name}"
        mesh = obj.data
        outward = 0
        total = len(mesh.polygons)
        for poly in mesh.polygons:
            c = poly.center
            n = poly.normal
            # Reference interior point inside the ship at the same longitudinal Y station
            if name == "HullLowerRed":
                ref = Vector((0.0, c.y, -0.20))
            elif name == "HullBootTop":
                ref = Vector((0.0, c.y, -0.05))
            else:
                ref = Vector((0.0, c.y, 2.00))

            # Stern transom & bow stem caps point along -Y / +Y respectively
            if abs(c.y + HALF_LOA) < 0.8 and n.y < -0.5:
                is_out = True
            elif abs(c.y - HALF_LOA) < 2.6 and n.y > 0.5:
                is_out = True
            else:
                out_vec = c - ref
                is_out = n.dot(out_vec) > 0.0
            if is_out:
                outward += 1

        pct = 100.0 * outward / max(1, total)
        print(f"[verify] {name}: {outward}/{total} outward ({pct:.2f}%)")
        assert pct >= 99.0, f"{name} outward normals {pct:.2f}% < 99.0%!"

    # Overall scene bounding box
    xs, ys, zs = [], [], []
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH":
            for v in obj.data.vertices:
                co = obj.matrix_world @ v.co
                xs.append(co.x)
                ys.append(co.y)
                zs.append(co.z)
    beam = max(xs) - min(xs)
    loa = max(ys) - min(ys)
    height = max(zs) - min(zs)
    print(f"[verify] Bounds: LOA={loa:.3f} m (Y={min(ys):.3f}..{max(ys):.3f}), "
          f"Beam={beam:.3f} m, Height={height:.3f} m")
    assert abs(loa - 95.1) < 0.25, f"LOA {loa:.3f} m deviates from 95.1 m!"


def main() -> None:
    reset_scene()
    mats = make_materials()
    build_hull(mats)
    build_bulwarks_and_rails(mats)
    build_propulsion_and_anchors(mats)
    build_superstructure_and_armaments(mats)

    total_tris = 0
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            nt = len(obj.data.loop_triangles)
            total_tris += nt
            print(f"  [mesh] {obj.name:26s}: {nt:5d} tris")
    print(f"[build_destroyer_v_class] authored Admiralty V-class Destroyer: {total_tris} triangles")

    verify_hull_normals_and_bounds()

    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    OUT_GLB.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))

    bpy.ops.export_scene.gltf(
        filepath=str(OUT_GLB),
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_materials="EXPORT",
    )
    print(f"[build_destroyer_v_class] wrote {OUT_GLB} ({OUT_GLB.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
