"""Build a 100% original Bismarck-class Battleship (Protected ADR-0015).

Zero third-party geometry, textures, or ripped game assets are used. All dimensions
follow published historical specifications for KMS Bismarck (1941):
  - Length overall (LOA):  251.0 m
  - Beam:                   36.0 m
  - Draft:                   9.3 m
  - Freeboard (midships):    8.0 m (Atlantic sheer rising to ~11.85 m at bow stem)
  - Armament: 4x twin 38 cm SK C/34 main turrets (Anton, Bruno superfiring fore;
              Caesar, Dora superfiring aft), 6x twin 15 cm SK C/28 secondary turrets
              (3 per broadside), 8x twin 10.5 cm SK C/33 heavy AA mounts, light Flak tubs,
              amidships transverse catapult + twin heavy cranes + Ar 196 silhouette,
              subtle stern aircraft/handling rail, twin rudders, triple screws.
  - Markings: Kriegsmarine Hellgrau 50 / Dunkelgrau 51 with subtle diagonal neutral
              grey/off-white Baltic camouflage stripes bisected cleanly onto the hull
              (zero z-fighting). ZERO swastikas, zero red deck flags, zero regime insignia.

Blender frame: +Y bow, +X starboard, +Z up, waterline Z = 0.0, midships at (0, 0).
glTF Y-up export maps cleanly to Godot (-Z bow, +X starboard, +Y up, waterline Y = 0.0).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/vehicles/build_battleship_bismarck.py

Outputs:
    game/assets/vehicles/vessels/battleship-bismarck.glb
    art/vehicles/battleship-bismarck.blend
"""

from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

ROOT = Path(__file__).resolve().parents[3]
OUT_GLB = ROOT / "game" / "assets" / "vehicles" / "vessels" / "battleship-bismarck.glb"
OUT_BLEND = ROOT / "art" / "vehicles" / "battleship-bismarck.blend"

HALF_LOA = 125.50     # 251.00 m LOA
HALF_BEAM = 18.00     # 36.00 m beam
DRAFT = 9.30          # 9.30 m draft
MAIN_FB = 8.00        # 8.00 m midships freeboard
UPPER_DECK_Z = 11.60  # Aufbaudeck (citadel upper deck) elevation

# Kriegsmarine Dunkelgrau 51 / Hellgrau 50 colour-only PBR palette (zero embedded textures)
PALETTE = {
    "HullUpperGrey": ((0.44, 0.46, 0.49), 0.72, 0.24),      # Hellgrau 50 upper hull
    "HullCamoDark": ((0.19, 0.21, 0.23), 0.76, 0.26),       # Subtle dark Baltic stripe (Dunkelgrau)
    "HullCamoLight": ((0.64, 0.66, 0.67), 0.70, 0.20),      # Subtle off-white/grey Baltic stripe
    "HullSheerDark": ((0.24, 0.26, 0.29), 0.76, 0.26),      # Dunkelgrau 51 bulwarks/trim
    "HullBootTop": ((0.055, 0.060, 0.068), 0.62, 0.16),     # Black waterline boot-top
    "HullLowerRed": ((0.36, 0.085, 0.068), 0.78, 0.10),     # Schiffsbodenfarbe III red-oxide
    "DeckTeak": ((0.36, 0.28, 0.19), 0.86, 0.04),           # Weathered teak main deck
    "DeckTeakWorn": ((0.41, 0.33, 0.23), 0.88, 0.03),       # Sun-bleached teak centerline
    "DeckSteelDark": ((0.17, 0.185, 0.20), 0.80, 0.24),     # Steel waterways / walkways
    "SuperLight": ((0.48, 0.50, 0.53), 0.70, 0.24),         # Hellgrau 50 forward tower & turrets
    "SuperMid": ((0.32, 0.34, 0.37), 0.74, 0.26),           # Dunkelgrau 51 citadel & funnel
    "TurretRoofDark": ((0.15, 0.165, 0.185), 0.78, 0.32),   # Dark grey turret roofs & tops
    "FunnelCap": ((0.052, 0.055, 0.062), 0.84, 0.22),       # Soot-black funnel cap
    "FunnelSilver": ((0.68, 0.70, 0.72), 0.38, 0.68),       # Classic Bismarck silver funnel collar
    "Gunmetal": ((0.13, 0.145, 0.165), 0.42, 0.82),         # Oiled steel ordnance & barrels
    "BlastBag": ((0.52, 0.49, 0.42), 0.92, 0.02),           # Canvas gun blast bags
    "Bronze": ((0.66, 0.47, 0.18), 0.30, 0.90),             # Manganese bronze propellers
    "BoatWhite": ((0.76, 0.74, 0.70), 0.72, 0.05),          # Ship's boat hulls
    "BoatGunwale": ((0.20, 0.14, 0.09), 0.66, 0.05),        # Varnished wood gunwales
    "BridgeGlass": ((0.07, 0.11, 0.16), 0.14, 0.72),        # Dark armoured bridge glazing
    "SearchlightLens": ((0.76, 0.82, 0.88), 0.08, 0.88),    # Reflective mirror lens
    "MastSteel": ((0.25, 0.27, 0.30), 0.62, 0.50),          # Masts, cranes, rails, catapult
    "FloatplaneGrey": ((0.30, 0.34, 0.32), 0.66, 0.30),     # Maritime grey floatplane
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
                    bevel: float = 0.10,
                    rot_xyz: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> None:
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
    b = min(bevel, min(size) * 0.25)
    if b > 1e-4:
        bmesh.ops.bevel(
            tmp, geom=list(tmp.edges), offset=b, offset_type="OFFSET",
            segments=1, profile=0.5, affect="EDGES", clamp_overlap=True,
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
    v0, v1 = Vector(p0), Vector(p1)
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


def add_oval_prism(bm: bmesh.types.BMesh, center_xy: tuple[float, float],
                   z0: float, z1: float, rx0: float, ry0: float,
                   rx1: float | None = None, ry1: float | None = None,
                   rake_dy: float = 0.0, segs: int = 22, cap: bool = True) -> None:
    if rx1 is None:
        rx1 = rx0
    if ry1 is None:
        ry1 = ry0
    cx, cy = center_xy
    r0, r1 = [], []
    for i in range(segs):
        a = (i / segs) * math.tau
        ca, sa = math.cos(a), math.sin(a)
        r0.append(bm.verts.new((cx + ca * rx0, cy + sa * ry0, z0)))
        r1.append(bm.verts.new((cx + ca * rx1, cy + sa * ry1 + rake_dy, z1)))
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    if cap:
        bm.faces.new(list(reversed(r0)))
        bm.faces.new(r1)


def add_poly_prism(bm: bmesh.types.BMesh, pts_xy: list[tuple[float, float]],
                   z0: float, z1: float, top_scale: tuple[float, float] = (1.0, 1.0),
                   top_offset: tuple[float, float] = (0.0, 0.0)) -> None:
    cx = sum(p[0] for p in pts_xy) / len(pts_xy)
    cy = sum(p[1] for p in pts_xy) / len(pts_xy)
    sx, sy = top_scale
    ox, oy = top_offset
    r0 = [bm.verts.new((x, y, z0)) for x, y in pts_xy]
    r1 = [bm.verts.new((cx + (x - cx) * sx + ox, cy + (y - cy) * sy + oy, z1)) for x, y in pts_xy]
    n = len(pts_xy)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    bm.faces.new(list(reversed(r0)))
    bm.faces.new(r1)


def add_tube_polyline(bm: bmesh.types.BMesh, pts: list[tuple[float, float, float]],
                      radii: list[float], segs: int = 8, cap_ends: bool = True) -> None:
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
            tangent = t0 + t1
            tangent = t0 if tangent.length < 1e-5 else tangent.normalized()
        ref = prev_up if abs(tangent.dot(prev_up)) <= 0.95 else Vector((1.0, 0.0, 0.0))
        binorm = tangent.cross(ref).normalized()
        norm = binorm.cross(tangent).normalized()
        prev_up = norm
        r = radii[i]
        rings.append([
            bm.verts.new(p + (norm * math.cos((k / segs) * math.tau)
                              + binorm * math.sin((k / segs) * math.tau)) * r)
            for k in range(segs)
        ])
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    if cap_ends:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])


def add_hollow_ring_wall(bm: bmesh.types.BMesh, center_xy: tuple[float, float],
                         z0: float, z1: float, r_in: float, r_out: float,
                         segs: int = 12) -> None:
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
        bm.faces.new((o0[k], o0[kn], o1[kn], o1[k]))
        bm.faces.new((i0[kn], i0[k], i1[k], i1[kn]))
        bm.faces.new((o1[k], o1[kn], i1[kn], i1[k]))
        bm.faces.new((i0[k], i0[kn], o0[kn], o0[k]))


# ---------------------------------------------------------------------------
# Hull geometry stations (Bismarck: wide beamy armoured hull, Atlantic bow)
# ---------------------------------------------------------------------------

def hull_half_beam(y: float) -> tuple[float, float, float, float]:
    """Return (deck_hb, waterline_hb, bilge_hb, keel_z) at station y in [-125.5, +125.5]."""
    t = max(0.0, min(1.0, (y + HALF_LOA) / (2.0 * HALF_LOA)))

    if t < 0.055:
        u = t / 0.055
        s = math.sin(u * math.pi * 0.5)
        deck = 5.40 + 4.80 * s
        wl = 3.20 + 5.80 * s
        bilge = 1.60 + 4.20 * u
        keel = -4.20 - 2.60 * u
    elif t < 0.29:
        u = (t - 0.055) / 0.235
        s = math.sin(u * math.pi * 0.5)
        deck = 10.20 + 7.80 * s
        wl = 9.00 + 9.00 * s
        bilge = 5.80 + 10.65 * s
        keel = -6.80 - 2.50 * s
    elif t < 0.63:
        deck = HALF_BEAM
        wl = HALF_BEAM
        bilge = 16.45
        keel = -DRAFT
    else:
        u = (t - 0.63) / 0.37
        fine = max(0.0, 1.0 - u)
        # Flared Atlantic bow over wide armoured midbody
        wl = HALF_BEAM * (fine ** 1.44)
        deck = HALF_BEAM * (fine ** 1.00)
        bilge = 16.45 * (fine ** 1.68)
        keel = -DRAFT * (0.28 + 0.72 * (fine ** 0.54))

    return deck, wl, bilge, keel


def deck_z_at(y: float) -> float:
    """Flush sweeping weather deck with iconic Bismarck Atlantic bow sheer."""
    if y > 45.0:
        u = (y - 45.0) / (HALF_LOA - 45.0)
        return MAIN_FB + 3.85 * (u ** 1.82)
    if y < -55.0:
        u_aft = (-y - 55.0) / (HALF_LOA - 55.0)
        return MAIN_FB + 0.32 * (u_aft ** 1.40)
    return MAIN_FB


def y_shift(y: float, z: float) -> float:
    """Atlantic raked bow stem & rounded cruiser stern keeping LOA strictly 251.00 m."""
    if y > 92.0:
        u = (y - 92.0) / (HALF_LOA - 92.0)
        z_ref = deck_z_at(y)
        return y - u * max(0.0, z_ref - z) * 0.72
    if y < -112.0 and z < -0.8:
        u = (-y - 112.0) / (HALF_LOA - 112.0)
        return y + u * min(9.5, (-z - 0.8) * 1.10)
    return y


def extract_submesh_by_predicate(src_bm: bmesh.types.BMesh, pred) -> bmesh.types.BMesh:
    """Copy faces satisfying pred(face) into a fresh standalone BMesh (clean outward normals)."""
    dst = bmesh.new()
    vmap: dict[int, bmesh.types.BMVert] = {}
    for f in src_bm.faces:
        if pred(f):
            verts = []
            for v in f.verts:
                nv = vmap.get(v.index)
                if nv is None:
                    nv = dst.verts.new(v.co)
                    vmap[v.index] = nv
                verts.append(nv)
            dst.faces.new(verts)
    return dst


def build_hull(mats: dict[str, bpy.types.Material]) -> None:
    ys_full = [
        -125.5, -124.6, -123.2, -121.0, -118.0, -114.0, -109.0, -103.0, -96.0, -88.0,
        -79.5, -70.5, -61.0, -51.0, -40.5, -29.5, -18.5, -7.5, 3.5, 14.5,
        25.5, 36.5, 47.0, 57.0, 66.5, 75.5, 84.0, 92.0, 99.0, 105.5,
        111.0, 115.8, 119.8, 122.7, 124.5, 125.5,
    ]

    bm_lower = bmesh.new()
    bm_bilge = bmesh.new()
    bm_boot = bmesh.new()
    bm_upper = bmesh.new()
    bm_deck = bmesh.new()
    bm_deck_worn = bmesh.new()
    bm_waterway = bmesh.new()

    def build_band(bm: bmesh.types.BMesh, fn_profile, skip_mid_bridge: bool = False) -> None:
        rings = []
        for y in ys_full:
            dk, wl, bg, kl = hull_half_beam(y)
            dz = deck_z_at(y)
            pts = fn_profile(y, dk, wl, bg, kl, dz)
            rings.append([bm.verts.new((px, y_shift(y, pz), pz)) for px, pz in pts])
        n = len(rings[0])
        mid_k = (n // 2 - 1) if skip_mid_bridge else -1
        for i in range(len(rings) - 1):
            r0, r1 = rings[i], rings[i + 1]
            for k in range(n - 1):
                if k == mid_k:
                    continue
                bm.faces.new((r0[k], r1[k], r1[k + 1], r0[k + 1]))
        rs = rings[0]
        for k in range(len(rs) // 2):
            j = len(rs) - 1 - k
            if j > k + 2:
                bm.faces.new((rs[k], rs[k + 1], rs[j - 1], rs[j]))
            elif j == k + 2:
                bm.faces.new((rs[k], rs[k + 1], rs[j]))
        rb = rings[-1]
        for k in range(len(rb) // 2):
            j = len(rb) - 1 - k
            if j > k + 2:
                bm.faces.new((rb[j], rb[j - 1], rb[k + 1], rb[k]))
            elif j == k + 2:
                bm.faces.new((rb[j], rb[k + 1], rb[k]))

    # Red-oxide lower hull (keel -> -1.20 m)
    def lower_prof(y, dk, wl, bg, kl, dz):
        z_top = -1.20
        z_mid = z_top + (kl - z_top) * 0.46
        w_top = max(0.10, wl * 0.96)
        w_bg = max(0.08, min(bg, w_top * 0.96))
        return [(-w_top, z_top), (-w_bg, z_mid), (0.0, kl), (w_bg, z_mid), (w_top, z_top)]

    # Black waterline boot-top (-1.20 m -> +1.10 m)
    def boot_prof(y, dk, wl, bg, kl, dz):
        w0 = max(0.10, wl * 0.96)
        w1 = max(0.12, wl * 1.005)
        return [(-w1, 1.10), (-w0, -1.20), (w0, -1.20), (w1, 1.10)]

    # Wide flared upper hull (+1.10 m -> main deck sheer)
    def upper_prof(y, dk, wl, bg, kl, dz):
        w_bot = max(0.12, wl * 1.005)
        w_mid = max(0.14, 0.56 * dk + 0.44 * wl)
        w_mid2 = max(0.15, 0.85 * dk + 0.15 * wl)
        w_top = max(0.15, dk)
        z1 = 1.10 + (dz - 1.10) * 0.36
        z2 = 1.10 + (dz - 1.10) * 0.72
        return [
            (-w_top, dz), (-w_mid2, z2), (-w_mid, z1), (-w_bot, 1.10),
            (w_bot, 1.10), (w_mid, z1), (w_mid2, z2), (w_top, dz),
        ]

    build_band(bm_lower, lower_prof, skip_mid_bridge=False)
    build_band(bm_boot, boot_prof, skip_mid_bridge=True)
    build_band(bm_upper, upper_prof, skip_mid_bridge=True)

    # Cleanly bisect diagonal neutral grey/off-white Baltic camouflage stripes onto upper hull!
    # Three subtle forward-leaning stripes: plane normal (0.0, 0.78, -0.625) -> y*0.78 - z*0.625 = d
    n_stripe = Vector((0.0, 0.78, -0.625)).normalized()
    stripe_bounds = [
        (-42.0, -30.0), (-24.0, -14.0),   # Aft dark / light Baltic bands
        (14.0, 26.0), (32.0, 42.0),       # Forward light / dark Baltic bands
    ]
    cuts = sorted({d for pair in stripe_bounds for d in pair})
    for d in cuts:
        geom = list(bm_upper.verts) + list(bm_upper.edges) + list(bm_upper.faces)
        bmesh.ops.bisect_plane(
            bm_upper, geom=geom, dist=1e-4,
            plane_co=n_stripe * d, plane_no=n_stripe,
            clear_inner=False, clear_outer=False,
        )
    bm_upper.normal_update()

    def classify_hull(f: bmesh.types.BMFace) -> str:
        c = f.calc_center_median()
        if abs(c.x) < 2.0 or abs(c.y) > 95.0:
            return "HullUpperGrey"
        d = c.dot(n_stripe)
        if (-42.0 < d < -30.0) or (32.0 < d < 42.0):
            return "HullCamoDark"
        if (-24.0 < d < -14.0) or (14.0 < d < 26.0):
            return "HullCamoLight"
        return "HullUpperGrey"

    # Reassign into three clean zero-overlap objects (zero z-fighting!)
    bm_upper_grey = extract_submesh_by_predicate(bm_upper, lambda f: classify_hull(f) == "HullUpperGrey")
    bm_upper_dark = extract_submesh_by_predicate(bm_upper, lambda f: classify_hull(f) == "HullCamoDark")
    bm_upper_light = extract_submesh_by_predicate(bm_upper, lambda f: classify_hull(f) == "HullCamoLight")
    bm_upper.free()

    # Bilge keels along parallel body
    bk_ys = [-44.0, -39.0, 29.0, 34.0]
    for s in (-1.0, 1.0):
        sec_rings = []
        for idx, yy in enumerate(bk_ys):
            proj = 0.08 if idx in (0, 3) else 0.95
            pts_sec = [
                (s * 12.10, yy, -5.85),
                (s * (12.28 + proj), yy, -6.20 - proj * 0.35),
                (s * (12.10 + proj), yy, -6.52 - proj * 0.35),
                (s * 11.75, yy, -6.70),
            ]
            if s < 0:
                pts_sec = list(reversed(pts_sec))
            sec_rings.append([bm_bilge.verts.new(p) for p in pts_sec])
        for i in range(len(sec_rings) - 1):
            r0, r1 = sec_rings[i], sec_rings[i + 1]
            for k in range(3):
                bm_bilge.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))

    # Broad weathered teak main deck with steel waterways & sun-bleached centerline
    prev_w = prev_t = prev_c = None
    for y in ys_full:
        dk, _, _, _ = hull_half_beam(y)
        dz = deck_z_at(y)
        yy = y_shift(y, dz)
        hw = max(0.15, dk)
        hw_ww = max(0.10, hw - 1.05)
        hw_in = hw_ww * 0.56

        vw = (
            bm_waterway.verts.new((-hw, yy, dz)),
            bm_waterway.verts.new((-hw_ww, yy, dz + 0.03)),
            bm_waterway.verts.new((hw_ww, yy, dz + 0.03)),
            bm_waterway.verts.new((hw, yy, dz)),
        )
        if prev_w is not None:
            bm_waterway.faces.new((prev_w[0], prev_w[1], vw[1], vw[0]))
            bm_waterway.faces.new((prev_w[2], prev_w[3], vw[3], vw[2]))
        prev_w = vw

        vt = (
            bm_deck.verts.new((-hw_ww, yy, dz + 0.03)),
            bm_deck.verts.new((-hw_in, yy, dz + 0.10)),
            bm_deck.verts.new((hw_in, yy, dz + 0.10)),
            bm_deck.verts.new((hw_ww, yy, dz + 0.03)),
        )
        if prev_t is not None:
            bm_deck.faces.new((prev_t[0], prev_t[1], vt[1], vt[0]))
            bm_deck.faces.new((prev_t[2], prev_t[3], vt[3], vt[2]))
        prev_t = vt

        vc = (
            bm_deck_worn.verts.new((-hw_in, yy, dz + 0.10)),
            bm_deck_worn.verts.new((0.0, yy, dz + 0.18)),
            bm_deck_worn.verts.new((hw_in, yy, dz + 0.10)),
        )
        if prev_c is not None:
            bm_deck_worn.faces.new((prev_c[0], prev_c[1], vc[1], vc[0]))
            bm_deck_worn.faces.new((prev_c[1], prev_c[2], vc[2], vc[1]))
        prev_c = vc

    new_mesh_obj("HullLowerRed", bm_lower, mats["HullLowerRed"], smooth=True)
    new_mesh_obj("BilgeKeels", bm_bilge, mats["HullLowerRed"], smooth=False)
    new_mesh_obj("HullBootTop", bm_boot, mats["HullBootTop"], smooth=True)
    new_mesh_obj("HullUpperGrey", bm_upper_grey, mats["HullUpperGrey"], smooth=True)
    new_mesh_obj("HullCamoDark", bm_upper_dark, mats["HullCamoDark"], smooth=True)
    new_mesh_obj("HullCamoLight", bm_upper_light, mats["HullCamoLight"], smooth=True)
    new_mesh_obj("DeckWaterways", bm_waterway, mats["DeckSteelDark"], smooth=False)
    new_mesh_obj("DeckTeak", bm_deck, mats["DeckTeak"], smooth=False)
    new_mesh_obj("DeckTeakWorn", bm_deck_worn, mats["DeckTeakWorn"], smooth=False)


def build_bulwarks_propulsion_and_fittings(mats: dict[str, bpy.types.Material]) -> None:
    bm_bulw = bmesh.new()
    bm_rails = bmesh.new()
    bm_bronze = bmesh.new()
    bm_gun = bmesh.new()
    bm_mast = bmesh.new()

    # Flared Atlantic bow bulwarks (y = 92 .. 125.2)
    bow_ys = [92.0, 99.0, 106.0, 112.5, 118.0, 122.5, 125.2]
    thick = 0.24
    for s in (-1.0, 1.0):
        rings = []
        for y in bow_ys:
            dk, _, _, _ = hull_half_beam(y)
            dz = deck_z_at(y)
            u = (y - 92.0) / 33.2
            h = 0.55 + 0.65 * (u ** 1.3)
            xo = max(0.22, dk)
            xi = max(0.03, xo - thick)
            yy = y_shift(y, dz)
            pts = [(s * xo, yy, dz - 0.08), (s * (xo + 0.12 * u), yy, dz + h),
                   (s * max(0.03, xo + 0.12 * u - thick), yy, dz + h), (s * xi, yy, dz - 0.08)]
            if s < 0:
                pts = list(reversed(pts))
            rings.append([bm_bulw.verts.new(p) for p in pts])
        for i in range(len(rings) - 1):
            r0, r1 = rings[i], rings[i + 1]
            for k in range(4):
                kn = (k + 1) % 4
                bm_bulw.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
        if s > 0:
            bm_bulw.faces.new((rings[0][0], rings[0][1], rings[0][2], rings[0][3]))
            bm_bulw.faces.new((rings[-1][3], rings[-1][2], rings[-1][1], rings[-1][0]))
        else:
            bm_bulw.faces.new((rings[0][3], rings[0][2], rings[0][1], rings[0][0]))
            bm_bulw.faces.new((rings[-1][0], rings[-1][1], rings[-1][2], rings[-1][3]))

    # Stanchioned guardrails along exposed main deck edges (-123.5 .. 91.5)
    n_spans = 28
    y0, y1 = -123.5, 91.5
    ys_r = [y0 + (y1 - y0) * (i / n_spans) for i in range(n_spans + 1)]
    for s in (-1.0, 1.0):
        top_pts, mid_pts = [], []
        for y in ys_r:
            dk, _, _, _ = hull_half_beam(y)
            dz = deck_z_at(y)
            rx = s * (dk - 0.24)
            add_cyl(bm_rails, (rx, y, dz - 0.02), (rx, y, dz + 1.15), 0.055, 0.048, segs=4, cap=False)
            top_pts.append((rx, y, dz + 1.12))
            mid_pts.append((rx, y, dz + 0.60))
        for i in range(len(top_pts) - 1):
            add_cyl(bm_rails, top_pts[i], top_pts[i + 1], 0.045, 0.045, segs=4, cap=False)
            add_cyl(bm_rails, mid_pts[i], mid_pts[i + 1], 0.032, 0.032, segs=4, cap=False)

    # Iconic Bismarck TWIN rudders & TRIPLE screws!
    for s in (-1.0, 1.0):
        add_beveled_box(bm_bulw, (s * 4.20, -114.8, -4.40), (0.72, 5.80, 5.40), bevel=0.12,
                        rot_xyz=(0.0, 0.0, -s * 0.08))
    screw_specs = [
        (0.0, -108.5, -5.85, 2.35, 0.0),     # Centerline propeller
        (-6.25, -105.5, -5.45, 2.25, -1.0),  # Port wing propeller
        (6.25, -105.5, -5.45, 2.25, 1.0),    # Starboard wing propeller
    ]
    for px, py, pz, r_blade, side in screw_specs:
        if abs(side) > 0.5:
            add_cyl(bm_gun, (side * 4.65, -78.0, -4.05), (px, py + 1.8, pz), 0.44, 0.36, segs=8, cap=False)
            add_cyl(bm_gun, (side * 3.10, -100.5, -3.10), (px, py + 4.5, pz + 0.15), 0.24, 0.20, segs=6, cap=False)
            add_cyl(bm_gun, (side * 7.80, -100.5, -2.95), (px, py + 4.5, pz + 0.15), 0.22, 0.20, segs=6, cap=False)
        else:
            add_cyl(bm_gun, (0.0, -92.0, -5.10), (0.0, py + 1.6, pz), 0.48, 0.40, segs=8, cap=False)
        add_cyl(bm_bronze, (px, py + 1.3, pz), (px, py - 1.6, pz), 0.68, 0.28, segs=10)
        for b in range(3):
            ang = b * (math.tau / 3.0) + (0.35 if side > 0 else 0.0)
            bx = px + math.cos(ang) * (r_blade * 0.72)
            bz = pz + math.sin(ang) * (r_blade * 0.72)
            add_box(bm_bronze, (bx, py, bz), (0.28, 0.85, r_blade * 1.15),
                    (0.45 * (side if side != 0 else 1.0), ang - math.pi * 0.5, 0.0))

    # V-shaped steel breakwater forward of Anton
    yb_f, yb_a = 104.5, 98.2
    dk_b, _, _, _ = hull_half_beam(yb_a)
    bw_x = max(2.8, dk_b - 0.85)
    bw_len = math.hypot(bw_x, yb_f - yb_a)
    bw_ang = math.atan2(yb_f - yb_a, bw_x)
    z_bw = 0.5 * (deck_z_at(yb_f) + deck_z_at(yb_a))
    for s in (-1.0, 1.0):
        add_beveled_box(
            bm_bulw, (s * bw_x * 0.5, 0.5 * (yb_f + yb_a), z_bw + 0.85),
            (bw_len, 0.42, 1.68), bevel=0.06, rot_xyz=(0.0, 0.0, -s * bw_ang),
        )

    # Bow anchors, hawsepipes, anchor chains & heavy capstans
    for s in (-1.0, 1.0):
        ya = 112.5
        dk_a, wl_a, _, _ = hull_half_beam(ya)
        z_anc = deck_z_at(ya) - 2.95
        y_anc = y_shift(ya, z_anc)
        ax = s * (0.64 * dk_a + 0.36 * wl_a)
        add_box(bm_gun, (ax, y_anc, z_anc), (0.72, 1.35, 3.25), (0.0, s * 0.16, s * 0.25))
        add_cyl(bm_gun, (s * (dk_a - 0.42), y_shift(ya, z_anc + 1.3), z_anc + 1.3),
                (s * (dk_a + 0.12), y_shift(ya, z_anc + 1.15), z_anc + 1.15), 0.56, 0.62, segs=8)
        add_cyl(bm_gun, (s * 1.95, 102.5, deck_z_at(102.5) + 0.22),
                (s * 1.55, 111.0, deck_z_at(111.0) + 0.22), 0.18, 0.18, segs=6)
        z_cap = deck_z_at(102.5)
        add_cyl(bm_gun, (s * 1.95, 102.5, z_cap + 0.02), (s * 1.95, 102.5, z_cap + 1.15), 0.72, 0.58, segs=10)
        add_cyl(bm_gun, (s * 1.95, 102.5, z_cap + 1.15), (s * 1.95, 102.5, z_cap + 1.38), 0.82, 0.82, segs=10)

    # Subtle centerline stern catapult/handling rail behind Dora (y = -104 .. -120)
    z_sr = deck_z_at(-112.0) + 0.16
    add_box(bm_mast, (0.0, -112.0, z_sr + 0.35), (1.85, 15.8, 0.42))
    for sx in (-0.82, 0.82):
        add_box(bm_mast, (sx, -112.0, z_sr + 0.62), (0.16, 15.8, 0.18))
    add_box(bm_gun, (0.0, -119.2, z_sr + 0.65), (1.45, 0.95, 0.65))

    # Mooring bollards along forecastle and quarterdeck
    for by in (106.0, 90.0, 68.0, -72.0, -96.0, -112.0):
        dk_m, _, _, _ = hull_half_beam(by)
        dz_m = deck_z_at(by)
        for s in (-1.0, 1.0):
            bx = s * (dk_m - 1.25)
            add_box(bm_gun, (bx, by, dz_m + 0.14), (0.62, 1.65, 0.24))
            for dy in (-0.48, 0.48):
                add_cyl(bm_gun, (bx, by + dy, dz_m + 0.22), (bx, by + dy, dz_m + 0.98), 0.20, 0.22, segs=6)

    new_mesh_obj("BulwarksAndRudders", bm_bulw, mats["HullSheerDark"], smooth=False)
    new_mesh_obj("GuardrailsAndStanchions", bm_rails, mats["MastSteel"], smooth=True)
    new_mesh_obj("PropellersBronze", bm_bronze, mats["Bronze"], smooth=True)
    new_mesh_obj("UnderwaterAndAnchors", bm_gun, mats["Gunmetal"], smooth=True)
    new_mesh_obj("SternCatapultRail", bm_mast, mats["MastSteel"], smooth=False)


# ---------------------------------------------------------------------------
# Armament builders (38 cm twin, 15 cm twin, 10.5 cm twin AA, 37 mm Flak)
# ---------------------------------------------------------------------------

def add_38cm_twin_turret(bm_body: bmesh.types.BMesh, bm_roof: bmesh.types.BMesh,
                         bm_gun: bmesh.types.BMesh, bm_bag: bmesh.types.BMesh,
                         bm_glass: bmesh.types.BMesh, center: tuple[float, float, float],
                         barbette_h: float, yaw: float = 0.0, elev: float = 0.13) -> None:
    """Drh LC/34 twin 38 cm SK C/34 turret (Anton, Bruno, Caesar, Dora)."""
    cx, cy, cz = center
    rot = Matrix.Translation((cx, cy, cz + barbette_h)) @ Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4()

    def xform_tmp(bm, tmp):
        bmesh.ops.transform(tmp, matrix=rot, verts=tmp.verts)
        vmap = [bm.verts.new(v.co) for v in tmp.verts]
        for f in tmp.faces:
            bm.faces.new([vmap[v.index] for v in f.verts])
        tmp.free()

    # Armoured barbette grounded firmly into main/upper deck
    add_cyl(bm_body, (cx, cy, cz - 0.50), (cx, cy, cz + barbette_h + 0.05), 5.85, 5.75, segs=20)
    add_cyl(bm_roof, (cx, cy, cz + barbette_h - 0.12), (cx, cy, cz + barbette_h + 0.16), 5.95, 5.88, segs=20)

    # Faceted sloped Bismarck turret house (wide armoured cheek glacis, sloping rear)
    z0, z1 = 0.10, 4.15
    turret_xy = [
        (-4.05, 5.65), (4.05, 5.65), (5.85, 2.75), (5.85, -5.20),
        (4.35, -7.25), (-4.35, -7.25), (-5.85, -5.20), (-5.85, 2.75),
    ]
    tmp = bmesh.new()
    add_poly_prism(tmp, turret_xy, z0, z1, top_scale=(0.84, 0.82), top_offset=(0.0, -0.45))
    xform_tmp(bm_body, tmp)

    # Dark-grey armoured turret roof
    tmp_r = bmesh.new()
    roof_xy = [(x * 0.845, (y - 0.45) * 0.825 - 0.08) for x, y in turret_xy]
    add_poly_prism(tmp_r, roof_xy, z1 - 0.02, z1 + 0.22)
    xform_tmp(bm_roof, tmp_r)

    # Prominent armoured rear optical rangefinder ears with lens ports
    for s in (-1.0, 1.0):
        p0 = rot @ Vector((s * 5.00, -3.15, 2.75))
        p1 = rot @ Vector((s * 7.25, -3.15, 2.75))
        add_cyl(bm_body, tuple(p0), tuple(p1), 0.78, 0.70, segs=10)
        p2 = rot @ Vector((s * 7.30, -3.15, 2.75))
        add_cyl(bm_glass, tuple(p1), tuple(p2), 0.50, 0.50, segs=8)

    # Sight hoods on turret roof
    for sx in (-2.15, 2.15):
        tmp_s = bmesh.new()
        add_beveled_box(tmp_s, (sx, 1.05, z1 + 0.46), (1.15, 1.45, 0.62), bevel=0.07)
        xform_tmp(bm_roof, tmp_s)

    # Twin 38 cm L/52 barrels (~14.8 m projecting outside mantlet face)
    dy, dz = math.cos(elev), math.sin(elev)
    for bx in (-1.85, 1.85):
        pb0 = rot @ Vector((bx, 4.75, 2.08))
        pb1 = rot @ Vector((bx, 6.25, 2.08 + 1.50 * dz))
        add_cyl(bm_bag, tuple(pb0), tuple(pb1), 0.88, 0.55, segs=8)
        p_m0 = rot @ Vector((bx, 5.15, 2.08))
        p_mid = rot @ Vector((bx, 5.15 + dy * 6.0, 2.08 + dz * 6.0))
        p_tip = rot @ Vector((bx, 5.15 + dy * 14.2, 2.08 + dz * 14.2))
        p_sw = rot @ Vector((bx, 5.15 + dy * 14.95, 2.08 + dz * 14.95))
        add_cyl(bm_gun, tuple(p_m0), tuple(p_mid), 0.45, 0.34, segs=9)
        add_cyl(bm_gun, tuple(p_mid), tuple(p_tip), 0.32, 0.23, segs=9)
        add_cyl(bm_gun, tuple(p_tip), tuple(p_sw), 0.26, 0.28, segs=9)


def add_15cm_twin_turret(bm_body: bmesh.types.BMesh, bm_roof: bmesh.types.BMesh,
                         bm_gun: bmesh.types.BMesh, center: tuple[float, float, float],
                         yaw: float = 0.0, elev: float = 0.14) -> None:
    """Twin 15 cm SK C/28 secondary turret (6 total, 3 per broadside)."""
    cx, cy, cz = center
    rot = Matrix.Translation((cx, cy, cz)) @ Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4()
    add_cyl(bm_body, (cx, cy, cz - 0.30), (cx, cy, cz + 1.45), 2.55, 2.48, segs=14)
    tmp = bmesh.new()
    pts_xy = [(-1.85, 2.55), (1.85, 2.55), (2.45, 1.05), (2.45, -2.15), (-2.45, -2.15), (-2.45, 1.05)]
    add_poly_prism(tmp, pts_xy, 1.42, 3.65, top_scale=(0.86, 0.85), top_offset=(0.0, -0.22))
    bmesh.ops.transform(tmp, matrix=rot, verts=tmp.verts)
    vmap = [bm_body.verts.new(v.co) for v in tmp.verts]
    for f in tmp.faces:
        bm_body.faces.new([vmap[v.index] for v in f.verts])
    tmp.free()

    tmp_r = bmesh.new()
    add_poly_prism(tmp_r, [(x * 0.865, (y - 0.22) * 0.855 - 0.04) for x, y in pts_xy], 3.62, 3.82)
    bmesh.ops.transform(tmp_r, matrix=rot, verts=tmp_r.verts)
    vmap = [bm_roof.verts.new(v.co) for v in tmp_r.verts]
    for f in tmp_r.faces:
        bm_roof.faces.new([vmap[v.index] for v in f.verts])
    tmp_r.free()

    dy, dz = math.cos(elev), math.sin(elev)
    for bx in (-0.82, 0.82):
        p0 = rot @ Vector((bx, 2.15, 2.55))
        pm = rot @ Vector((bx, 2.15 + dy * 3.0, 2.55 + dz * 3.0))
        p1 = rot @ Vector((bx, 2.15 + dy * 7.2, 2.55 + dz * 7.2))
        add_cyl(bm_gun, tuple(p0), tuple(pm), 0.20, 0.15, segs=7)
        add_cyl(bm_gun, tuple(pm), tuple(p1), 0.14, 0.10, segs=7)


def add_105mm_twin_aa(bm_shield: bmesh.types.BMesh, bm_gun: bmesh.types.BMesh,
                      center: tuple[float, float, float], yaw: float = 0.0,
                      elev: float = 0.62) -> None:
    """Twin 10.5 cm SK C/33 heavy AA mount on elevated pedestal."""
    cx, cy, cz = center
    rot = Matrix.Translation((cx, cy, cz)) @ Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4()
    add_cyl(bm_shield, (cx, cy, cz - 0.15), (cx, cy, cz + 1.25), 1.68, 1.56, segs=12)
    add_cyl(bm_gun, (cx, cy, cz + 1.15), (cx, cy, cz + 2.05), 0.86, 0.72, segs=8)
    tmp = bmesh.new()
    add_beveled_box(tmp, (0.0, 0.85, 2.15), (2.75, 0.28, 1.72), bevel=0.06, rot_xyz=(-0.22, 0.0, 0.0))
    for s in (-1.0, 1.0):
        add_beveled_box(tmp, (s * 1.32, -0.10, 2.10), (0.24, 1.85, 1.62), bevel=0.06)
    bmesh.ops.transform(tmp, matrix=rot, verts=tmp.verts)
    vmap = [bm_shield.verts.new(v.co) for v in tmp.verts]
    for f in tmp.faces:
        bm_shield.faces.new([vmap[v.index] for v in f.verts])
    tmp.free()

    dy, dz = math.cos(elev), math.sin(elev)
    for sx in (-0.42, 0.42):
        p0 = rot @ Vector((sx, 0.30, 2.12))
        p1 = rot @ Vector((sx, 0.30 + dy * 5.1, 2.12 + dz * 5.1))
        add_cyl(bm_gun, tuple(p0), tuple(p1), 0.145, 0.085, segs=6)


def add_twin_flak_tub(bm_super: bmesh.types.BMesh, bm_gun: bmesh.types.BMesh,
                      center: tuple[float, float, float], yaw: float = 0.0) -> None:
    cx, cy, cz = center
    add_hollow_ring_wall(bm_super, (cx, cy), cz, cz + 1.12, 1.25, 1.48, segs=10)
    add_cyl(bm_gun, (cx, cy, cz), (cx, cy, cz + 1.08), 0.40, 0.32, segs=6)
    rot = Matrix.Translation((cx, cy, cz + 1.20)) @ Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4()
    for sx in (-0.22, 0.22):
        add_cyl(bm_gun, tuple(rot @ Vector((sx, -0.12, 0.06))), tuple(rot @ Vector((sx, 2.15, 1.32))),
                0.075, 0.048, segs=5)


def add_ships_boat(bm_white: bmesh.types.BMesh, bm_gunwale: bmesh.types.BMesh,
                   cx: float, cy: float, z_keel: float, blen: float, bw: float) -> None:
    n_st = 9
    depth = 1.35
    z_gun = z_keel + depth
    wall_t = 0.11
    rings_o, rings_i, gp, gs = [], [], [], []
    for i in range(n_st):
        u = i / (n_st - 1)
        y = cy + (u - 0.5) * blen
        wf = max(0.04, math.sin(u * math.pi) ** 0.72)
        hb = bw * 0.5 * wf
        hbi = max(0.02, hb - wall_t)
        zg = z_gun + 0.26 * ((2.0 * u - 1.0) ** 2)
        zk = z_keel + 0.22 * ((2.0 * u - 1.0) ** 4)
        zki = zk + wall_t
        po = [(cx - hb, y, zg), (cx - hb * 0.92, y, zk + (zg - zk) * 0.55),
              (cx, y, zk), (cx + hb * 0.92, y, zk + (zg - zk) * 0.55), (cx + hb, y, zg)]
        pi = [(cx - hbi, y, zg), (cx - hbi * 0.92, y, zki + (zg - zki) * 0.55),
              (cx, y, zki), (cx + hbi * 0.92, y, zki + (zg - zki) * 0.55), (cx + hbi, y, zg)]
        rings_o.append([bm_white.verts.new(p) for p in po])
        rings_i.append([bm_white.verts.new(p) for p in pi])
        gp.append((cx - hb, y, zg))
        gs.append((cx + hb, y, zg))
    for i in range(n_st - 1):
        ro0, ro1 = rings_o[i], rings_o[i + 1]
        ri0, ri1 = rings_i[i], rings_i[i + 1]
        for k in range(len(ro0) - 1):
            bm_white.faces.new((ro0[k], ro1[k], ro1[k + 1], ro0[k + 1]))
            bm_white.faces.new((ri0[k], ri0[k + 1], ri1[k + 1], ri1[k]))
        bm_white.faces.new((ro0[0], ri0[0], ri1[0], ro1[0]))
        bm_white.faces.new((ri0[-1], ro0[-1], ro1[-1], ri1[-1]))
    add_tube_polyline(bm_gunwale, gp, [0.075] * len(gp), segs=4)
    add_tube_polyline(bm_gunwale, gs, [0.075] * len(gs), segs=4)
    for dy in (-blen * 0.26, blen * 0.26):
        add_box(bm_gunwale, (cx, cy + dy, z_keel - 0.22), (bw * 0.72, 0.34, 0.48))
    add_box(bm_gunwale, (cx, cy, z_keel + 0.56), (bw * 0.46, blen * 0.56, 0.09))
    for frac in (-0.24, -0.08, 0.08, 0.24):
        wf = max(0.25, math.sin((0.5 + frac) * math.pi) ** 0.72)
        add_box(bm_gunwale, (cx, cy + frac * blen, z_gun - 0.20), ((bw * wf - 2.0 * wall_t) * 0.84, 0.40, 0.08))


def add_ar196_silhouette(bm_plane: bmesh.types.BMesh, bm_glass: bmesh.types.BMesh,
                         center: tuple[float, float, float]) -> None:
    cx, cy, cz = center
    add_cyl(bm_plane, (cx - 4.8, cy, cz + 1.55), (cx + 1.8, cy, cz + 1.65), 0.36, 0.72, segs=8)
    add_cyl(bm_plane, (cx + 1.8, cy, cz + 1.65), (cx + 3.6, cy, cz + 1.65), 0.72, 0.78, segs=10)
    add_cyl(bm_plane, (cx + 3.6, cy, cz + 1.65), (cx + 4.1, cy, cz + 1.65), 0.78, 0.56, segs=10)
    add_cyl(bm_plane, (cx + 4.1, cy, cz + 1.65), (cx + 4.45, cy, cz + 1.65), 0.20, 0.06, segs=6)
    add_box(bm_plane, (cx + 4.18, cy, cz + 1.65), (0.08, 2.75, 0.18))
    add_cyl(bm_glass, (cx - 1.35, cy, cz + 2.15), (cx + 1.35, cy, cz + 2.22), 0.36, 0.44, segs=7)
    add_box(bm_plane, (cx + 1.05, cy, cz + 1.48), (2.20, 12.40, 0.26))
    add_box(bm_plane, (cx - 4.35, cy, cz + 1.72), (1.15, 3.80, 0.14))
    add_box(bm_plane, (cx - 4.30, cy, cz + 2.55), (1.35, 0.16, 1.70))
    for sy in (-1.45, 1.45):
        add_cyl(bm_plane, (cx - 2.6, cy + sy, cz + 0.18), (cx + 3.4, cy + sy, cz + 0.24), 0.28, 0.34, segs=8)
        add_cyl(bm_plane, (cx + 3.4, cy + sy, cz + 0.24), (cx + 4.05, cy + sy, cz + 0.38), 0.34, 0.08, segs=8)
        for sx in (-0.35, 1.85):
            add_cyl(bm_plane, (cx + sx, cy + sy, cz + 0.30), (cx + sx, cy + sy * 0.42, cz + 1.45), 0.06, 0.06, segs=5)


def add_heavy_crane(bm_mast: bmesh.types.BMesh, bm_gun: bmesh.types.BMesh,
                    base_xy: tuple[float, float], z_deck: float,
                    boom_len: float = 21.0, elev_deg: float = 38.0, yaw_deg: float = -152.0) -> None:
    bx, by = base_xy
    add_cyl(bm_mast, (bx, by, z_deck - 0.15), (bx, by, z_deck + 6.20), 1.38, 1.15, segs=12)
    add_beveled_box(bm_mast, (bx, by, z_deck + 6.95), (2.25, 2.95, 1.85), bevel=0.10,
                    rot_xyz=(0.0, 0.0, math.radians(yaw_deg)))
    rot = (
        Matrix.Translation((bx, by, z_deck + 6.75))
        @ Euler((0.0, 0.0, math.radians(yaw_deg)), "XYZ").to_matrix().to_4x4()
    )
    el = math.radians(elev_deg)
    tip_local = Vector((0.0, math.cos(el) * boom_len, math.sin(el) * boom_len))
    for sx in (-0.62, 0.62):
        p0 = rot @ Vector((sx, 0.85, 0.0))
        p1 = rot @ Vector((sx * 0.42, tip_local.y, tip_local.z))
        add_cyl(bm_mast, tuple(p0), tuple(p1), 0.24, 0.14, segs=6)
    for frac in (0.25, 0.50, 0.75):
        py = tip_local.y * frac + 0.85 * (1.0 - frac)
        pz = tip_local.z * frac
        hw = 0.62 * (1.0 - frac) + 0.62 * 0.42 * frac
        add_cyl(bm_mast, tuple(rot @ Vector((-hw, py, pz))), tuple(rot @ Vector((hw, py, pz))),
                0.11, 0.11, segs=5)
    p_top = rot @ Vector((0.0, -0.78, 3.85))
    add_cyl(bm_mast, tuple(rot @ Vector((0.0, -0.78, 0.0))), tuple(p_top), 0.22, 0.17, segs=6)
    p_tip = rot @ tip_local
    add_cyl(bm_gun, tuple(p_top), tuple(p_tip), 0.065, 0.065, segs=4, cap=False)
    add_cyl(bm_gun, tuple(p_tip), (p_tip.x, p_tip.y, p_tip.z - 6.8), 0.060, 0.060, segs=4, cap=False)
    add_box(bm_gun, (p_tip.x, p_tip.y, p_tip.z - 7.05), (0.50, 0.62, 0.72))


# ---------------------------------------------------------------------------
# Superstructure, Admiral's bridge, funnel, cranes, hangar & armament assembly
# ---------------------------------------------------------------------------

def build_superstructure_and_armaments(mats: dict[str, bpy.types.Material]) -> None:
    bm_light = bmesh.new()
    bm_mid = bmesh.new()
    bm_roof = bmesh.new()
    bm_dark = bmesh.new()
    bm_silver = bmesh.new()
    bm_gun = bmesh.new()
    bm_bag = bmesh.new()
    bm_glass = bmesh.new()
    bm_lens = bmesh.new()
    bm_mast = bmesh.new()
    bm_white = bmesh.new()
    bm_gunwale = bmesh.new()
    bm_plane = bmesh.new()
    bm_teak = bmesh.new()

    # 1. Broad armoured citadel Aufbaudeck (y = -50 .. +50) + organic superfiring barbette deckhouses
    cit_xy = [
        (-7.40, 49.5), (7.40, 49.5), (12.80, 36.5), (13.30, 18.0),
        (13.30, -28.0), (11.60, -40.5), (7.20, -49.5), (-7.20, -49.5),
        (-11.60, -40.5), (-13.30, -28.0), (-13.30, 18.0), (-12.80, 36.5),
    ]
    add_poly_prism(bm_mid, cit_xy, MAIN_FB - 0.15, UPPER_DECK_Z)
    add_poly_prism(bm_teak, [(x * 0.992, y * 0.996) for x, y in cit_xy], UPPER_DECK_Z - 0.02, UPPER_DECK_Z + 0.10)

    # Rounded forward/aft barbette deckhouses seamlessly tying Bruno (+62.5) and Caesar (-62.5) to citadel
    bruno_xy = [
        (-4.9, 68.4), (4.9, 68.4), (6.5, 64.5), (7.2, 48.8),
        (-7.2, 48.8), (-6.5, 64.5),
    ]
    add_poly_prism(bm_mid, bruno_xy, MAIN_FB - 0.12, deck_z_at(62.5) + 5.95)
    add_poly_prism(bm_roof, [(x * 1.01, y * 1.004) for x, y in bruno_xy],
                   deck_z_at(62.5) + 5.95, deck_z_at(62.5) + 6.18)

    caesar_xy = [
        (-7.1, -48.8), (7.1, -48.8), (6.4, -64.5), (4.8, -68.4),
        (-4.8, -68.4), (-6.4, -64.5),
    ]
    add_poly_prism(bm_mid, caesar_xy, MAIN_FB - 0.12, deck_z_at(-62.5) + 5.65)
    add_poly_prism(bm_roof, [(x * 1.01, y * 1.004) for x, y in caesar_xy],
                   deck_z_at(-62.5) + 5.65, deck_z_at(-62.5) + 5.88)

    # Side scuttles / portholes along armoured citadel deckhouse, main hull & upper deck guardrails
    for py in (-40.0, -32.0, -24.0, -16.0, -8.0, 0.0, 8.0, 16.0, 24.0, 32.0):
        for s in (-1.0, 1.0):
            add_cyl(bm_glass, (s * 13.18, py, MAIN_FB + 1.95), (s * 13.36, py, MAIN_FB + 1.95), 0.30, 0.30, segs=8)
    for py in (-72.0, -60.0, -48.0, -36.0, -24.0, -12.0, 0.0, 12.0, 24.0, 36.0, 48.0, 60.0, 72.0):
        dk_p, _, _, _ = hull_half_beam(py)
        z_p = deck_z_at(py) - 1.90
        for s in (-1.0, 1.0):
            add_cyl(bm_glass, (s * (dk_p - 0.22), py, z_p), (s * (dk_p + 0.08), py, z_p), 0.30, 0.30, segs=8)
    for s in (-1.0, 1.0):
        u_pts = [(-26.0 + i * 4.8) for i in range(13)]
        for i, ry in enumerate(u_pts):
            add_cyl(bm_mast, (s * 13.12, ry, UPPER_DECK_Z + 0.05), (s * 13.12, ry, UPPER_DECK_Z + 1.15),
                    0.048, 0.042, segs=4, cap=False)
            if i < len(u_pts) - 1:
                ny = u_pts[i + 1]
                add_cyl(bm_mast, (s * 13.12, ry, UPPER_DECK_Z + 1.12), (s * 13.12, ny, UPPER_DECK_Z + 1.12),
                        0.038, 0.038, segs=4, cap=False)
                add_cyl(bm_mast, (s * 13.12, ry, UPPER_DECK_Z + 0.60), (s * 13.12, ny, UPPER_DECK_Z + 0.60),
                        0.028, 0.028, segs=4, cap=False)

    # 2. Massive forward armoured superstructure, Admiral's bridge & conning tower
    # Tier 1: Wide forward citadel deckhouse (z = 11.6 .. 15.8)
    t1_xy = [(-6.8, 46.2), (6.8, 46.2), (9.6, 36.0), (9.8, 18.5), (-9.8, 18.5), (-9.6, 36.0)]
    add_poly_prism(bm_light, t1_xy, UPPER_DECK_Z - 0.05, 15.80)
    add_poly_prism(bm_roof, [(x * 1.01, y * 1.005) for x, y in t1_xy], 15.80, 16.05)

    # Tier 2: Armoured battle deckhouse & Admiral's quarters (z = 15.8 .. 19.9)
    t2_xy = [(-5.4, 42.5), (5.4, 42.5), (8.2, 33.5), (8.0, 21.0), (-8.0, 21.0), (-8.2, 33.5)]
    add_poly_prism(bm_light, t2_xy, 15.95, 19.95)
    add_poly_prism(bm_roof, [(x * 1.01, y * 1.005) for x, y in t2_xy], 19.95, 20.18)

    # Iconic rounded armoured conning tower (Kommandoturm) forward of Admiral's bridge
    add_oval_prism(bm_light, (0.0, 39.2), 15.95, 23.60, 3.65, 4.25, 3.25, 3.85, segs=18)
    add_oval_prism(bm_roof, (0.0, 39.2), 23.60, 23.90, 3.35, 3.92, segs=18)
    add_oval_prism(bm_glass, (0.0, 39.65), 22.35, 22.85, 3.22, 3.72, segs=14)

    # Tier 3: Admiral's Bridge & Battle Bridge Wings (wide dramatic wings + mullions + knee struts)
    add_beveled_box(bm_light, (0.0, 32.8, 22.10), (16.40, 8.80, 4.05), bevel=0.35)
    add_box(bm_roof, (0.0, 32.8, 24.16), (16.58, 8.95, 0.22))
    add_box(bm_glass, (0.0, 37.24, 23.15), (12.20, 0.16, 0.72))
    for mx in (-4.8, -2.4, 0.0, 2.4, 4.8):
        add_box(bm_light, (mx, 37.30, 23.15), (0.20, 0.16, 0.86))
    for s in (-1.0, 1.0):
        add_box(bm_glass, (s * 8.22, 34.4, 23.15), (0.16, 4.80, 0.72))
        for ky in (30.8, 35.0):
            add_cyl(bm_mast, (s * 5.20, ky, 19.85), (s * 8.05, ky, 20.55), 0.18, 0.14, segs=6, cap=False)
        # Flanking SL-8 stabilized AA director domes on forward superstructure wings
        add_oval_prism(bm_light, (s * 8.40, 28.5), 20.10, 22.65, 1.85, 2.05, 1.55, 1.75, segs=12)
        add_oval_prism(bm_roof, (s * 8.40, 28.5), 22.65, 22.84, 1.60, 1.80, segs=12)
        add_cyl(bm_gun, (s * 6.50, 28.5, 21.85), (s * 10.30, 28.5, 21.85), 0.28, 0.28, segs=8)

    # Tier 4 & 5: Pyramidal armoured fore-tower mast soaring to z = 36.8 m!
    add_oval_prism(bm_light, (0.0, 31.8), 24.10, 30.80, 4.65, 5.20, 3.10, 3.55, rake_dy=-0.75, segs=18)
    add_oval_prism(bm_light, (0.0, 31.05), 30.80, 36.60, 2.95, 3.30, 2.25, 2.55, rake_dy=-0.55, segs=18)
    # Gallery platforms on fore-tower
    for pz, rx, ry, dy_o in ((26.8, 5.85, 5.40, 0.25), (30.5, 4.55, 4.35, -0.25), (34.0, 3.65, 3.50, -0.60)):
        add_oval_prism(bm_light, (0.0, 31.2 + dy_o), pz - 0.55, pz + 0.55, rx, ry, rx * 1.03, ry * 1.03, segs=18)
        add_oval_prism(bm_roof, (0.0, 31.2 + dy_o), pz + 0.55, pz + 0.72, rx * 1.04, ry * 1.04, segs=18)
        add_oval_prism(bm_glass, (0.0, 31.2 + dy_o + 0.35), pz - 0.15, pz + 0.28, rx * 0.99, ry * 0.99, segs=14)

    # Huge 10.5 m armoured optical rangefinder hood (dark roof cap) & FuMO 23 radar mattress atop fore-tower
    add_oval_prism(bm_light, (0.0, 30.45), 36.50, 38.85, 2.85, 3.20, 2.45, 2.75, segs=16)
    add_oval_prism(bm_roof, (0.0, 30.45), 38.85, 39.12, 2.52, 2.82, segs=16)
    add_cyl(bm_gun, (-6.85, 30.45, 37.75), (6.85, 30.45, 37.75), 0.48, 0.48, segs=10)
    add_cyl(bm_glass, (-6.92, 30.45, 37.75), (6.92, 30.45, 37.75), 0.30, 0.30, segs=8)
    add_box(bm_mast, (0.0, 33.45, 38.65), (4.65, 0.22, 2.05))
    # Fore topmast pole & yardarms (rising to z = 51.0 m)
    add_cyl(bm_mast, (0.0, 29.8, 38.75), (0.0, 28.0, 51.0), 0.42, 0.14, segs=8)
    add_cyl(bm_mast, (-7.2, 28.8, 43.2), (7.2, 28.8, 43.2), 0.12, 0.10, segs=6)
    add_cyl(bm_mast, (-4.8, 28.35, 47.4), (4.8, 28.35, 47.4), 0.10, 0.08, segs=6)

    # 3. Massive single raked funnel with silver collar band, soot-black cap & searchlight platforms
    add_beveled_box(bm_mid, (0.0, 5.2, UPPER_DECK_Z + 2.10), (12.20, 19.60, 4.30), bevel=0.30)
    add_box(bm_roof, (0.0, 5.2, UPPER_DECK_Z + 4.26), (12.35, 19.75, 0.22))
    add_oval_prism(bm_mid, (0.0, 4.5), UPPER_DECK_Z + 4.15, 26.85, 4.85, 7.65, 4.35, 6.85, rake_dy=-1.85, segs=24)
    # Classic Bismarck silver funnel rim collar + soot-black cap
    add_oval_prism(bm_silver, (0.0, 2.65), 26.85, 27.95, 4.46, 6.98, 4.42, 6.92, rake_dy=-0.12, segs=24)
    add_oval_prism(bm_dark, (0.0, 2.53), 27.95, 31.15, 4.46, 6.98, 4.32, 6.75, rake_dy=-0.38, segs=24)
    # Exhaust steam pipes along funnel forward face
    add_cyl(bm_gun, (0.0, 12.25, UPPER_DECK_Z + 4.30), (0.0, 9.85, 27.20), 0.34, 0.30, segs=8)
    for sx in (-1.25, 1.25):
        add_cyl(bm_gun, (sx, 11.75, UPPER_DECK_Z + 4.30), (sx, 9.45, 26.40), 0.22, 0.20, segs=6)

    # Prominent wrap-around searchlight platforms flanking funnel
    for s in (-1.0, 1.0):
        for py, pz in ((7.8, 20.6), (2.2, 20.6), (5.0, 23.4)):
            add_cyl(bm_light, (s * 5.20, py, pz - 0.24), (s * 5.20, py, pz), 1.65, 1.72, segs=12)
            add_hollow_ring_wall(bm_light, (s * 5.20, py), pz, pz + 1.05, 1.56, 1.72, segs=12)
            add_box(bm_mast, (s * 3.85, py, pz - 0.58), (3.10, 0.62, 0.72))
            add_cyl(bm_light, (s * 5.20, py, pz + 0.02), (s * 5.20, py, pz + 1.18), 0.42, 0.34, segs=8)
            add_cyl(bm_gun, (s * 5.20 - s * 0.52, py, pz + 1.48), (s * 5.20 + s * 0.58, py, pz + 1.48), 0.72, 0.72, segs=10)
            add_cyl(bm_lens, (s * 5.20 + s * 0.58, py, pz + 1.48), (s * 5.20 + s * 0.66, py, pz + 1.48), 0.62, 0.62, segs=10)

    # 4. Amidships aircraft hangar, open lattice transverse catapult, Ar 196 & twin heavy cranes
    add_beveled_box(bm_mid, (0.0, -21.5, UPPER_DECK_Z + 2.25), (14.60, 11.20, 4.60), bevel=0.22)
    add_box(bm_roof, (0.0, -21.5, UPPER_DECK_Z + 4.58), (14.75, 11.35, 0.20))
    # Open lattice double-ended transverse catapult spanning full beam (x = -17.4 .. +17.4)
    z_cb, z_ct = UPPER_DECK_Z + 1.62, UPPER_DECK_Z + 2.34
    for sy in (-1.18, 1.18):
        add_box(bm_mast, (0.0, -11.5 + sy, z_cb), (34.80, 0.20, 0.20))
        add_box(bm_mast, (0.0, -11.5 + sy, z_ct), (34.80, 0.24, 0.22))
        for kx in range(-16, 16, 2):
            add_cyl(bm_mast, (kx, -11.5 + sy, z_cb), (kx, -11.5 + sy, z_ct), 0.075, 0.075, segs=4, cap=False)
            add_cyl(bm_mast, (kx, -11.5 + sy, z_cb), (kx + 2.0, -11.5 + sy, z_ct), 0.060, 0.060, segs=4, cap=False)
    for kx in range(-16, 17, 2):
        add_box(bm_mast, (kx, -11.5, z_ct - 0.06), (0.18, 2.40, 0.14))
    add_ar196_silhouette(bm_plane, bm_glass, (0.6, -11.5, UPPER_DECK_Z + 2.42))

    # Twin massive Kriegsmarine heavy cranes flanking midships (x = ±10.8, y = -4.2)
    add_heavy_crane(bm_mast, bm_gun, (-10.8, -4.2), UPPER_DECK_Z, boom_len=20.8, elev_deg=38.0, yaw_deg=150.0)
    add_heavy_crane(bm_mast, bm_gun, (10.8, -4.2), UPPER_DECK_Z, boom_len=20.8, elev_deg=38.0, yaw_deg=-150.0)

    # 5. Tiered aft control tower (stepped director galleries, dark roofs & AA director domes), mainmast
    aft_xy = [(-6.8, -27.0), (6.8, -27.0), (7.4, -34.5), (6.2, -46.5), (-6.2, -46.5), (-7.4, -34.5)]
    add_poly_prism(bm_light, aft_xy, UPPER_DECK_Z - 0.05, 16.05)
    add_poly_prism(bm_roof, [(x * 1.01, y * 1.005) for x, y in aft_xy], 16.05, 16.28)
    # Flanking aft SL-8 AA director pods on tier roof
    for s in (-1.0, 1.0):
        add_oval_prism(bm_light, (s * 4.85, -39.5), 16.20, 18.65, 1.55, 1.75, 1.32, 1.48, segs=12)
        add_oval_prism(bm_roof, (s * 4.85, -39.5), 18.65, 18.85, 1.38, 1.54, segs=12)
        add_cyl(bm_gun, (s * 3.30, -39.5, 17.85), (s * 6.40, -39.5, 17.85), 0.24, 0.24, segs=8)
    # Stepped armoured aft control tower shaft + observation slit gallery collars
    add_oval_prism(bm_light, (0.0, -33.2), 16.15, 20.55, 4.25, 4.75, 3.65, 4.10, rake_dy=0.22, segs=18)
    add_oval_prism(bm_roof, (0.0, -33.0), 20.55, 20.82, 4.45, 4.85, segs=18)
    add_hollow_ring_wall(bm_light, (0.0, -33.0), 20.82, 21.55, 4.20, 4.45, segs=18)
    add_oval_prism(bm_light, (0.0, -32.95), 20.75, 24.45, 3.25, 3.60, 2.85, 3.15, rake_dy=0.20, segs=18)
    add_oval_prism(bm_glass, (0.0, -33.15), 23.25, 23.72, 2.98, 3.32, segs=14)
    add_oval_prism(bm_roof, (0.0, -32.78), 24.45, 24.72, 3.45, 3.78, segs=18)
    # Top aft 10.5 m armoured optical rangefinder hood & dark roof cap
    add_oval_prism(bm_light, (0.0, -32.75), 24.65, 26.95, 2.75, 3.05, 2.40, 2.65, segs=16)
    add_oval_prism(bm_roof, (0.0, -32.75), 26.95, 27.22, 2.48, 2.72, segs=16)
    add_cyl(bm_gun, (-6.25, -32.75, 25.85), (6.25, -32.75, 25.85), 0.44, 0.44, segs=10)
    add_cyl(bm_glass, (-6.32, -32.75, 25.85), (6.32, -32.75, 25.85), 0.28, 0.28, segs=8)

    # Tall raked pole mainmast rising aft of hangar to z = 45.8 m
    add_cyl(bm_mast, (0.0, -25.2, 16.10), (0.0, -27.8, 45.8), 0.44, 0.14, segs=8)
    add_cyl(bm_mast, (-6.4, -27.0, 38.2), (6.4, -27.0, 38.2), 0.12, 0.10, segs=6)
    add_cyl(bm_mast, (0.0, -26.8, 34.5), (0.0, -35.8, 40.5), 0.14, 0.08, segs=5)
    # Wireless aerial stays linking foremast -> mainmast
    add_cyl(bm_mast, (0.0, 28.8, 43.2), (0.0, -27.0, 38.2), 0.075, 0.075, segs=4, cap=False)
    for s in (-1.0, 1.0):
        add_cyl(bm_mast, (s * 5.6, 28.8, 43.2), (s * 5.0, -27.0, 38.2), 0.055, 0.055, segs=4, cap=False)

    # Bow jackstaff & stern ensign staff (strictly inside [-125.5, +125.5])
    z_js = deck_z_at(124.2)
    add_cyl(bm_mast, (0.0, 124.2, z_js - 0.05), (0.0, 124.6, z_js + 5.8), 0.12, 0.07, segs=5)
    z_es = deck_z_at(-124.0)
    add_cyl(bm_mast, (0.0, -124.0, z_es - 0.05), (0.0, -124.6, z_es + 6.4), 0.12, 0.07, segs=5)

    # 6. Ship's boats stacked neatly flanking funnel & hangar deck
    for s in (-1.0, 1.0):
        add_ships_boat(bm_white, bm_gunwale, s * 8.45, 13.8, UPPER_DECK_Z + 0.65, 11.8, 3.05)
        add_ships_boat(bm_white, bm_gunwale, s * 8.45, 1.8, UPPER_DECK_Z + 0.65, 10.6, 2.75)

    # 7. Main Armament: 4x Twin 38 cm SK C/34 (Anton, Bruno superfiring fore; Caesar, Dora aft)
    add_38cm_twin_turret(bm_light, bm_roof, bm_gun, bm_bag, bm_glass,
                         (0.0, 82.0, deck_z_at(82.0)), barbette_h=2.45, yaw=0.0, elev=0.11)
    add_38cm_twin_turret(bm_light, bm_roof, bm_gun, bm_bag, bm_glass,
                         (0.0, 62.5, deck_z_at(62.5)), barbette_h=6.15, yaw=0.0, elev=0.16)
    add_38cm_twin_turret(bm_light, bm_roof, bm_gun, bm_bag, bm_glass,
                         (0.0, -62.5, deck_z_at(-62.5)), barbette_h=5.85, yaw=math.pi, elev=0.16)
    add_38cm_twin_turret(bm_light, bm_roof, bm_gun, bm_bag, bm_glass,
                         (0.0, -82.0, deck_z_at(-82.0)), barbette_h=2.25, yaw=math.pi, elev=0.11)

    # 8. Secondary Armament: 6x Twin 15 cm SK C/28 turrets (3 per broadside, trained cruising fore/aft)
    for y_sec, splay, is_aft in ((28.5, 0.25, False), (4.5, 0.45, False), (-21.5, 0.28, True)):
        yaw_p = (math.pi - splay) if is_aft else splay
        yaw_s = (-math.pi + splay) if is_aft else -splay
        add_15cm_twin_turret(bm_light, bm_roof, bm_gun, (-12.55, y_sec, UPPER_DECK_Z),
                             yaw=yaw_p, elev=0.13)
        add_15cm_twin_turret(bm_light, bm_roof, bm_gun, (12.55, y_sec, UPPER_DECK_Z),
                             yaw=yaw_s, elev=0.13)

    # 9. Heavy AA: 8x Twin 10.5 cm SK C/33 mounts (4 per broadside) + light Flak tubs
    for y_aa, splay, x_aa in ((38.5, 0.35, 9.65), (17.5, 0.55, 9.45), (-15.0, 0.55, 9.65), (-35.5, 0.40, 10.05)):
        is_aft = y_aa < 0
        yaw_p = (math.pi - splay) if is_aft else splay
        yaw_s = (-math.pi + splay) if is_aft else -splay
        add_105mm_twin_aa(bm_light, bm_gun, (-x_aa, y_aa, UPPER_DECK_Z), yaw=yaw_p, elev=0.60)
        add_105mm_twin_aa(bm_light, bm_gun, (x_aa, y_aa, UPPER_DECK_Z), yaw=yaw_s, elev=0.60)

    for s in (-1.0, 1.0):
        add_twin_flak_tub(bm_light, bm_gun, (s * 6.85, 38.8, 16.02), yaw=-s * 0.55)
        add_twin_flak_tub(bm_light, bm_gun, (s * 4.95, -43.5, 16.25), yaw=-s * 2.55)
        add_twin_flak_tub(bm_light, bm_gun, (s * 5.65, 23.0, 20.15), yaw=-s * 1.15)
        add_twin_flak_tub(bm_light, bm_gun, (s * 6.10, -17.5, UPPER_DECK_Z + 4.75), yaw=-s * 1.85)

    new_mesh_obj("SuperstructureLight", bm_light, mats["SuperLight"], smooth=False)
    new_mesh_obj("SuperstructureMid", bm_mid, mats["SuperMid"], smooth=False)
    new_mesh_obj("TurretAndDeckRoofs", bm_roof, mats["TurretRoofDark"], smooth=False)
    new_mesh_obj("FunnelCap", bm_dark, mats["FunnelCap"], smooth=False)
    new_mesh_obj("FunnelSilverBand", bm_silver, mats["FunnelSilver"], smooth=True)
    new_mesh_obj("NavalWeaponsGunmetal", bm_gun, mats["Gunmetal"], smooth=True)
    new_mesh_obj("BlastBags", bm_bag, mats["BlastBag"], smooth=True)
    new_mesh_obj("BridgeAndOpticsGlass", bm_glass, mats["BridgeGlass"], smooth=False)
    new_mesh_obj("SearchlightLenses", bm_lens, mats["SearchlightLens"], smooth=True)
    new_mesh_obj("MastsCranesCatapult", bm_mast, mats["MastSteel"], smooth=True)
    new_mesh_obj("ShipsBoats", bm_white, mats["BoatWhite"], smooth=True)
    new_mesh_obj("BoatGunwales", bm_gunwale, mats["BoatGunwale"], smooth=True)
    new_mesh_obj("FloatplaneAr196", bm_plane, mats["FloatplaneGrey"], smooth=True)
    new_mesh_obj("UpperDeckTeak", bm_teak, mats["DeckTeak"], smooth=False)


def verify_hull_normals_and_bounds() -> None:
    for name, ref_z in (
        ("HullLowerRed", -0.60), ("HullBootTop", None),
        ("HullUpperGrey", None), ("HullCamoDark", None), ("HullCamoLight", None),
    ):
        obj = bpy.data.objects.get(name)
        assert obj is not None, f"Missing {name}"
        mesh = obj.data
        outward = 0
        total = len(mesh.polygons)
        for poly in mesh.polygons:
            c, n = poly.center, poly.normal
            ref = Vector((0.0, c.y, c.z if ref_z is None else ref_z))
            if c.y < -HALF_LOA + 8.0 and n.y < -0.45:
                is_out = True
            elif c.y > HALF_LOA - 12.0 and n.y > 0.45:
                is_out = True
            else:
                is_out = n.dot(c - ref) > 0.0
            if is_out:
                outward += 1
        pct = 100.0 * outward / max(1, total)
        print(f"[verify] {name}: {outward}/{total} outward ({pct:.2f}%)")
        assert pct >= 99.0, f"{name} outward normals {pct:.2f}% < 99.0%!"

    hxs = []
    for name in ("HullLowerRed", "HullBootTop", "HullUpperGrey", "HullCamoDark", "HullCamoLight"):
        obj = bpy.data.objects[name]
        for v in obj.data.vertices:
            hxs.append((obj.matrix_world @ v.co).x)
    hull_beam = max(hxs) - min(hxs)

    xs, ys, zs = [], [], []
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH":
            for v in obj.data.vertices:
                co = obj.matrix_world @ v.co
                xs.append(co.x)
                ys.append(co.y)
                zs.append(co.z)
    beam, loa, height = max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)
    print(f"[verify] Bounds: LOA={loa:.3f} m (Y={min(ys):.3f}..{max(ys):.3f}), "
          f"HullBeam={hull_beam:.3f} m, TotalBeam={beam:.3f} m, "
          f"Z={min(zs):.3f}..{max(zs):.3f} (H={height:.3f} m)")
    assert abs(loa - 251.0) < 0.6, f"LOA {loa:.3f} deviates from 251.0 m"
    assert abs(hull_beam - 36.0) < 0.6, f"HullBeam {hull_beam:.3f} deviates from 36.0 m"


def main() -> None:
    reset_scene()
    mats = make_materials()
    build_hull(mats)
    build_bulwarks_propulsion_and_fittings(mats)
    build_superstructure_and_armaments(mats)

    total_tris = 0
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            nt = len(obj.data.loop_triangles)
            total_tris += nt
            print(f"  [mesh] {obj.name:28s}: {nt:5d} tris")
    print(f"[build_battleship_bismarck] total triangles: {total_tris}")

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
    print(f"[build_battleship_bismarck] wrote {OUT_GLB} ({OUT_GLB.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
