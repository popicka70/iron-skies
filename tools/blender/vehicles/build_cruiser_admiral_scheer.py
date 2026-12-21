"""Build a 100% original Deutschland-class heavy cruiser Admiral Scheer (Protected ADR-0015).

Zero third-party geometry, textures, or ripped game assets are used. All dimensions
follow published historical specifications for Admiral Scheer (1940-1944 refit with
Atlantic clipper bow and tubular command tower mast):
  - Length overall (LOA):  186.0 m
  - Beam:                   21.65 m
  - Draft:                   7.25 m
  - Freeboard (midships):    6.20 m (Atlantic sheer rising to ~8.95 m at bow stem)
  - Armament: 2x triple 28 cm SK C/28 main turrets (Anton fore, Bruno aft),
              8x single 15 cm SK C/28 shielded secondary mounts (4 per broadside),
              3x twin 10.5 cm SK C/33 heavy AA mounts, twin 37 mm AA mounts,
              amidships revolving catapult + twin heavy cranes + Ar 196 silhouette.
  - Markings: neutral Kriegsmarine Hellgrau 50 / Dunkelgrau 51 hull and superstructure
              palette with weathered teak deck. ZERO swastikas or regime insignia.

Blender frame: +Y bow, +X starboard, +Z up, waterline Z = 0.0, midships at (0, 0).
glTF Y-up export maps cleanly to Godot (-Z bow, +X starboard, +Y up, waterline Y = 0.0).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/vehicles/build_cruiser_admiral_scheer.py

Outputs:
    game/assets/vehicles/vessels/cruiser-admiral-scheer.glb
    art/vehicles/cruiser-admiral-scheer.blend
"""

from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

ROOT = Path(__file__).resolve().parents[3]
OUT_GLB = ROOT / "game" / "assets" / "vehicles" / "vessels" / "cruiser-admiral-scheer.glb"
OUT_BLEND = ROOT / "art" / "vehicles" / "cruiser-admiral-scheer.blend"

HALF_LOA = 93.00      # 186.00 m LOA
HALF_BEAM = 10.825    # 21.65 m beam
DRAFT = 7.25          # 7.25 m draft
MAIN_FB = 6.20        # 6.20 m midships freeboard
UPPER_DECK_Z = 8.65   # Aufbaudeck (shelter deck) elevation

# Kriegsmarine Hellgrau 50 / Dunkelgrau 51 colour-only PBR palette (zero embedded textures)
PALETTE = {
    "HullUpperGrey": ((0.44, 0.46, 0.48), 0.72, 0.24),      # Hellgrau 50 upper hull
    "HullSheerDark": ((0.24, 0.26, 0.28), 0.76, 0.26),      # Dunkelgrau 51 bulwarks/belt trim
    "HullBootTop": ((0.055, 0.060, 0.068), 0.62, 0.16),     # Black waterline boot-top
    "HullLowerRed": ((0.36, 0.085, 0.068), 0.78, 0.10),     # Schiffsbodenfarbe III red-oxide
    "DeckTeak": ((0.35, 0.27, 0.18), 0.86, 0.04),           # Weathered teak main deck
    "DeckTeakWorn": ((0.40, 0.32, 0.22), 0.88, 0.03),       # Sun-bleached teak centerline
    "DeckSteelDark": ((0.18, 0.195, 0.21), 0.80, 0.24),     # Steel waterways / dark deck tops
    "SuperLight": ((0.48, 0.50, 0.52), 0.70, 0.24),         # Hellgrau 50 bridge & tower
    "SuperMid": ((0.33, 0.35, 0.38), 0.74, 0.26),           # Dunkelgrau 51 deckhouses & funnel
    "TurretRoofDark": ((0.17, 0.185, 0.205), 0.78, 0.30),   # Dark grey turret tops & roofs
    "FunnelCap": ((0.055, 0.058, 0.065), 0.84, 0.22),       # Soot-black funnel cap
    "FunnelBand": ((0.64, 0.66, 0.68), 0.45, 0.60),         # Aluminium-grey funnel rim band
    "Gunmetal": ((0.13, 0.145, 0.165), 0.42, 0.82),         # Oiled steel barrels & fittings
    "BlastBag": ((0.52, 0.49, 0.42), 0.92, 0.02),           # Canvas gun blast bags
    "Bronze": ((0.66, 0.47, 0.18), 0.30, 0.90),             # Manganese bronze propellers
    "BoatWhite": ((0.76, 0.74, 0.70), 0.72, 0.05),          # Ship's boat hulls
    "BoatGunwale": ((0.20, 0.14, 0.09), 0.66, 0.05),        # Varnished wood gunwales
    "BridgeGlass": ((0.07, 0.11, 0.16), 0.14, 0.72),        # Dark armoured bridge glazing
    "SearchlightLens": ((0.76, 0.82, 0.88), 0.08, 0.88),    # Parabolic mirror lens
    "MastSteel": ((0.26, 0.28, 0.31), 0.62, 0.50),          # Masts, cranes, rails, catapult
    "FloatplaneGrey": ((0.30, 0.34, 0.32), 0.66, 0.30),     # Neutral RLM-inspired maritime grey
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
                    bevel: float = 0.08,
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
                   rake_dy: float = 0.0, segs: int = 20, cap: bool = True) -> None:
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
        ring = []
        for k in range(segs):
            a = (k / segs) * math.tau
            ring.append(bm.verts.new(p + (norm * math.cos(a) + binorm * math.sin(a)) * r))
        rings.append(ring)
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
                         segs: int = 14) -> None:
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


def add_hull_loft_section(bm: bmesh.types.BMesh, x_vals: list[float],
                          z_bot: float, z_top: float, y_pairs: list[tuple[float, float]]) -> None:
    """Extrude a symmetric chamfered superstructure block in XY plane."""
    # y_pairs: ordered list of (x, y) around perimeter (CCW viewed from +Z)
    r0 = [bm.verts.new((x, y, z_bot)) for x, y in y_pairs]
    r1 = [bm.verts.new((x, y, z_top)) for x, y in y_pairs]
    n = len(y_pairs)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    bm.faces.new(list(reversed(r0)))
    bm.faces.new(r1)


def add_poly_prism(bm: bmesh.types.BMesh, pts_xy: list[tuple[float, float]],
                   z0: float, z1: float, top_scale: tuple[float, float] = (1.0, 1.0),
                   top_offset: tuple[float, float] = (0.0, 0.0)) -> None:
    """Create a closed manifold prism from a CCW 2D polygon with optional taper."""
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


# ---------------------------------------------------------------------------
# Hull geometry stations (Deutschland-class w/ 1940 Atlantic clipper bow)
# ---------------------------------------------------------------------------

def hull_half_beam(y: float) -> tuple[float, float, float, float]:
    """Return (deck_hb, waterline_hb, bilge_hb, keel_z) at station y in [-93, +93]."""
    t = max(0.0, min(1.0, (y + HALF_LOA) / (2.0 * HALF_LOA)))

    if t < 0.05:
        u = t / 0.05
        s = math.sin(u * math.pi * 0.5)
        deck = 3.10 + 3.00 * s
        wl = 1.95 + 3.25 * s
        bilge = 1.10 + 2.40 * u
        keel = -3.40 - 1.85 * u
    elif t < 0.30:
        u = (t - 0.05) / 0.25
        s = math.sin(u * math.pi * 0.5)
        deck = 6.10 + 4.725 * s
        wl = 5.20 + 5.625 * s
        bilge = 3.50 + 6.45 * s
        keel = -5.25 - 2.00 * s
    elif t < 0.65:
        deck = HALF_BEAM
        wl = HALF_BEAM
        bilge = 9.95
        keel = -DRAFT
    else:
        u = (t - 0.65) / 0.35
        fine = max(0.0, 1.0 - u)
        # Flared Atlantic bow: waterline fines faster than upper deck
        wl = HALF_BEAM * (fine ** 1.48)
        deck = HALF_BEAM * (fine ** 1.02)
        bilge = 9.95 * (fine ** 1.72)
        keel = -DRAFT * (0.28 + 0.72 * (fine ** 0.52))

    return deck, wl, bilge, keel


def deck_z_at(y: float) -> float:
    """Continuous main weather deck sheer with dramatic Atlantic bow rise."""
    if y > 36.0:
        u = (y - 36.0) / (HALF_LOA - 36.0)
        return MAIN_FB + 2.75 * (u ** 1.80)
    if y < -36.0:
        u_aft = (-y - 36.0) / (HALF_LOA - 36.0)
        return MAIN_FB + 0.36 * (u_aft ** 1.50)
    return MAIN_FB


def y_shift(y: float, z: float) -> float:
    """Atlantic clipper bow rake & cruiser stern counter keeping LOA strictly 186.00 m."""
    if y > 68.0:
        u = (y - 68.0) / (HALF_LOA - 68.0)
        z_ref = deck_z_at(y)
        return y - u * max(0.0, z_ref - z) * 0.78
    if y < -82.0 and z < -0.6:
        u = (-y - 82.0) / (HALF_LOA - 82.0)
        return y + u * min(7.5, (-z - 0.6) * 1.15)
    return y


def build_hull(mats: dict[str, bpy.types.Material]) -> None:
    ys_full = [
        -93.0, -92.3, -91.2, -89.6, -87.4, -84.6, -81.0, -76.5, -71.0, -64.5,
        -57.5, -50.0, -42.0, -34.0, -25.0, -16.0, -7.0, 2.0, 11.0, 20.0,
        29.0, 37.0, 44.5, 51.5, 58.0, 64.0, 69.5, 74.5, 79.0, 83.0,
        86.5, 89.2, 91.2, 92.3, 93.0,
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

        # Stern cap (-Y) and bow cap (+Y)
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

    # Red-oxide lower hull (keel -> -0.95 m)
    def lower_prof(y, dk, wl, bg, kl, dz):
        z_top = -0.95
        z_mid = z_top + (kl - z_top) * 0.48
        w_top = max(0.08, wl * 0.96)
        w_bg = max(0.06, min(bg, w_top * 0.95))
        return [(-w_top, z_top), (-w_bg, z_mid), (0.0, kl), (w_bg, z_mid), (w_top, z_top)]

    # Black waterline boot-top (-0.95 m -> +0.85 m)
    def boot_prof(y, dk, wl, bg, kl, dz):
        w0 = max(0.08, wl * 0.96)
        w1 = max(0.10, wl * 1.005)
        return [(-w1, 0.85), (-w0, -0.95), (w0, -0.95), (w1, 0.85)]

    # Flared Hellgrau 50 upper hull (+0.85 m -> main deck sheer)
    def upper_prof(y, dk, wl, bg, kl, dz):
        w_bot = max(0.10, wl * 1.005)
        w_mid = max(0.11, 0.56 * dk + 0.44 * wl)
        w_mid2 = max(0.12, 0.84 * dk + 0.16 * wl)
        w_top = max(0.12, dk)
        z1 = 0.85 + (dz - 0.85) * 0.38
        z2 = 0.85 + (dz - 0.85) * 0.72
        return [
            (-w_top, dz), (-w_mid2, z2), (-w_mid, z1), (-w_bot, 0.85),
            (w_bot, 0.85), (w_mid, z1), (w_mid2, z2), (w_top, dz),
        ]

    build_band(bm_lower, lower_prof, skip_mid_bridge=False)
    build_band(bm_boot, boot_prof, skip_mid_bridge=True)
    build_band(bm_upper, upper_prof, skip_mid_bridge=True)

    # Bilge keels along parallel body
    bk_ys = [-30.0, -26.0, 22.0, 26.0]
    for s in (-1.0, 1.0):
        sec_rings = []
        for idx, yy in enumerate(bk_ys):
            proj = 0.06 if idx in (0, 3) else 0.72
            pts_sec = [
                (s * 7.20, yy, -4.35),
                (s * (7.35 + proj), yy, -4.65 - proj * 0.35),
                (s * (7.22 + proj), yy, -4.90 - proj * 0.35),
                (s * 6.95, yy, -5.05),
            ]
            if s < 0:
                pts_sec = list(reversed(pts_sec))
            sec_rings.append([bm_bilge.verts.new(p) for p in pts_sec])
        for i in range(len(sec_rings) - 1):
            r0, r1 = sec_rings[i], sec_rings[i + 1]
            for k in range(3):
                bm_bilge.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))

    # Weathered teak main deck with dark steel outer waterways and sun-bleached centerline
    prev_w = prev_t = prev_c = None
    for y in ys_full:
        dk, _, _, _ = hull_half_beam(y)
        dz = deck_z_at(y)
        yy = y_shift(y, dz)
        hw = max(0.12, dk)
        hw_ww = max(0.08, hw - 0.65)
        hw_in = hw_ww * 0.56

        vw = (
            bm_waterway.verts.new((-hw, yy, dz)),
            bm_waterway.verts.new((-hw_ww, yy, dz + 0.025)),
            bm_waterway.verts.new((hw_ww, yy, dz + 0.025)),
            bm_waterway.verts.new((hw, yy, dz)),
        )
        if prev_w is not None:
            bm_waterway.faces.new((prev_w[0], prev_w[1], vw[1], vw[0]))
            bm_waterway.faces.new((prev_w[2], prev_w[3], vw[3], vw[2]))
        prev_w = vw

        vt = (
            bm_deck.verts.new((-hw_ww, yy, dz + 0.025)),
            bm_deck.verts.new((-hw_in, yy, dz + 0.08)),
            bm_deck.verts.new((hw_in, yy, dz + 0.08)),
            bm_deck.verts.new((hw_ww, yy, dz + 0.025)),
        )
        if prev_t is not None:
            bm_deck.faces.new((prev_t[0], prev_t[1], vt[1], vt[0]))
            bm_deck.faces.new((prev_t[2], prev_t[3], vt[3], vt[2]))
        prev_t = vt

        vc = (
            bm_deck_worn.verts.new((-hw_in, yy, dz + 0.08)),
            bm_deck_worn.verts.new((0.0, yy, dz + 0.14)),
            bm_deck_worn.verts.new((hw_in, yy, dz + 0.08)),
        )
        if prev_c is not None:
            bm_deck_worn.faces.new((prev_c[0], prev_c[1], vc[1], vc[0]))
            bm_deck_worn.faces.new((prev_c[1], prev_c[2], vc[2], vc[1]))
        prev_c = vc

    new_mesh_obj("HullLowerRed", bm_lower, mats["HullLowerRed"], smooth=True)
    new_mesh_obj("BilgeKeels", bm_bilge, mats["HullLowerRed"], smooth=False)
    new_mesh_obj("HullBootTop", bm_boot, mats["HullBootTop"], smooth=True)
    new_mesh_obj("HullUpperGrey", bm_upper, mats["HullUpperGrey"], smooth=True)
    new_mesh_obj("DeckWaterways", bm_waterway, mats["DeckSteelDark"], smooth=False)
    new_mesh_obj("DeckTeak", bm_deck, mats["DeckTeak"], smooth=False)
    new_mesh_obj("DeckTeakWorn", bm_deck_worn, mats["DeckTeakWorn"], smooth=False)


def build_bulwarks_propulsion_and_fittings(mats: dict[str, bpy.types.Material]) -> None:
    bm_bulw = bmesh.new()
    bm_rails = bmesh.new()
    bm_bronze = bmesh.new()
    bm_gun = bmesh.new()

    # Flared steel bow bulwarks (y = 66 .. 92.8)
    bow_ys = [66.0, 72.0, 78.0, 83.5, 88.0, 91.0, 92.8]
    thick = 0.18
    for s in (-1.0, 1.0):
        rings = []
        for y in bow_ys:
            dk, _, _, _ = hull_half_beam(y)
            dz = deck_z_at(y)
            u = (y - 66.0) / 26.8
            h = 0.45 + 0.55 * (u ** 1.3)
            xo = max(0.16, dk)
            xi = max(0.02, xo - thick)
            yy = y_shift(y, dz)
            pts = [(s * xo, yy, dz - 0.06), (s * (xo + 0.08 * u), yy, dz + h),
                   (s * max(0.02, xo + 0.08 * u - thick), yy, dz + h), (s * xi, yy, dz - 0.06)]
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

    # Stanchioned guardrails along exposed main deck edges (-91.5 .. 65.5)
    n_spans = 24
    y0, y1 = -91.5, 65.5
    ys_r = [y0 + (y1 - y0) * (i / n_spans) for i in range(n_spans + 1)]
    for s in (-1.0, 1.0):
        top_pts, mid_pts = [], []
        for y in ys_r:
            dk, _, _, _ = hull_half_beam(y)
            dz = deck_z_at(y)
            rx = s * (dk - 0.16)
            add_cyl(bm_rails, (rx, y, dz - 0.02), (rx, y, dz + 1.08), 0.045, 0.040, segs=4, cap=False)
            top_pts.append((rx, y, dz + 1.05))
            mid_pts.append((rx, y, dz + 0.56))
        for i in range(len(top_pts) - 1):
            add_cyl(bm_rails, top_pts[i], top_pts[i + 1], 0.038, 0.038, segs=4, cap=False)
            add_cyl(bm_rails, mid_pts[i], mid_pts[i + 1], 0.028, 0.028, segs=4, cap=False)

    # Central balanced rudder + twin propeller shafts, A-brackets & 3-blade bronze screws
    add_beveled_box(bm_bulw, (0.0, -85.8, -3.55), (0.62, 4.90, 4.65), bevel=0.10)
    for s in (-1.0, 1.0):
        px = s * 4.45
        add_cyl(bm_gun, (s * 3.15, -60.0, -3.20), (px, -80.2, -4.65), 0.36, 0.28, segs=8, cap=False)
        add_cyl(bm_gun, (s * 1.95, -77.0, -2.55), (px, -77.0, -4.45), 0.20, 0.16, segs=6, cap=False)
        add_cyl(bm_gun, (s * 5.65, -77.0, -2.40), (px, -77.0, -4.45), 0.18, 0.16, segs=6, cap=False)
        add_cyl(bm_bronze, (px, -79.4, -4.65), (px, -81.8, -4.65), 0.54, 0.22, segs=10)
        for b in range(3):
            ang = b * (math.tau / 3.0) + (0.4 if s > 0 else 0.0)
            bx = px + math.cos(ang) * 1.48
            bz = -4.65 + math.sin(ang) * 1.48
            add_box(bm_bronze, (bx, -80.6, bz), (0.24, 0.72, 2.05), (0.48 * s, ang - math.pi * 0.5, 0.0))

    # V-shaped steel breakwater forward of Anton
    yb_f, yb_a = 72.5, 67.2
    dk_b, _, _, _ = hull_half_beam(yb_a)
    bw_x = max(1.8, dk_b - 0.55)
    bw_len = math.hypot(bw_x, yb_f - yb_a)
    bw_ang = math.atan2(yb_f - yb_a, bw_x)
    z_bw = 0.5 * (deck_z_at(yb_f) + deck_z_at(yb_a))
    for s in (-1.0, 1.0):
        add_beveled_box(
            bm_bulw, (s * bw_x * 0.5, 0.5 * (yb_f + yb_a), z_bw + 0.65),
            (bw_len, 0.34, 1.32), bevel=0.05, rot_xyz=(0.0, 0.0, -s * bw_ang),
        )

    # Bow anchors, hawsepipe bolsters, anchor chains, capstans & mooring bollards
    for s in (-1.0, 1.0):
        ya = 83.2
        dk_a, wl_a, _, _ = hull_half_beam(ya)
        z_anc = deck_z_at(ya) - 2.35
        y_anc = y_shift(ya, z_anc)
        ax = s * (0.64 * dk_a + 0.36 * wl_a)
        add_box(bm_gun, (ax, y_anc, z_anc), (0.55, 1.05, 2.55), (0.0, s * 0.16, s * 0.25))
        add_cyl(bm_gun, (s * (dk_a - 0.32), y_shift(ya, z_anc + 1.0), z_anc + 1.0),
                (s * (dk_a + 0.08), y_shift(ya, z_anc + 0.9), z_anc + 0.9), 0.44, 0.48, segs=8)
        add_cyl(bm_gun, (s * 1.45, 74.5, deck_z_at(74.5) + 0.18),
                (s * 1.15, 81.8, deck_z_at(81.8) + 0.18), 0.14, 0.14, segs=6)
        # Heavy capstan drum
        z_cap = deck_z_at(74.5)
        add_cyl(bm_gun, (s * 1.45, 74.5, z_cap + 0.02), (s * 1.45, 74.5, z_cap + 0.92), 0.56, 0.46, segs=10)
        add_cyl(bm_gun, (s * 1.45, 74.5, z_cap + 0.92), (s * 1.45, 74.5, z_cap + 1.12), 0.64, 0.64, segs=10)

    for by in (76.0, 60.0, 42.0, -45.0, -68.0, -82.0):
        dk_m, _, _, _ = hull_half_beam(by)
        dz_m = deck_z_at(by)
        for s in (-1.0, 1.0):
            bx = s * (dk_m - 0.85)
            add_box(bm_gun, (bx, by, dz_m + 0.10), (0.48, 1.25, 0.18))
            for dy in (-0.36, 0.36):
                add_cyl(bm_gun, (bx, by + dy, dz_m + 0.16), (bx, by + dy, dz_m + 0.78), 0.15, 0.17, segs=6)

    new_mesh_obj("BulwarksAndRudder", bm_bulw, mats["HullSheerDark"], smooth=False)
    new_mesh_obj("GuardrailsAndStanchions", bm_rails, mats["MastSteel"], smooth=True)
    new_mesh_obj("PropellersBronze", bm_bronze, mats["Bronze"], smooth=True)
    new_mesh_obj("UnderwaterAndAnchors", bm_gun, mats["Gunmetal"], smooth=True)


# ---------------------------------------------------------------------------
# Armament builders (28 cm triple, 15 cm single, 10.5 cm twin AA, 37 mm Flak)
# ---------------------------------------------------------------------------

def add_28cm_triple_turret(bm_body: bmesh.types.BMesh, bm_roof: bmesh.types.BMesh,
                           bm_gun: bmesh.types.BMesh, bm_bag: bmesh.types.BMesh,
                           bm_glass: bmesh.types.BMesh, center: tuple[float, float, float],
                           yaw: float = 0.0, elev: float = 0.12) -> None:
    """Drh LC/28 triple 28 cm SK C/28 turret (Anton fore, Bruno aft)."""
    cx, cy, cz = center
    rot = Matrix.Translation((cx, cy, cz)) @ Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4()

    def xform_tmp(bm, tmp, loc_mat=Matrix.Identity(4)):
        bmesh.ops.transform(tmp, matrix=rot @ loc_mat, verts=tmp.verts)
        vmap = [bm.verts.new(v.co) for v in tmp.verts]
        for f in tmp.faces:
            bm.faces.new([vmap[v.index] for v in f.verts])
        tmp.free()

    # Armoured barbette seated deeply into main deck
    add_cyl(bm_body, (cx, cy, cz - 0.35), (cx, cy, cz + 1.85), 4.40, 4.32, segs=18)
    add_cyl(bm_roof, (cx, cy, cz + 1.72), (cx, cy, cz + 1.92), 4.48, 4.42, segs=18)

    # Wide trapezoidal faceted turret house (German low-profile silhouette)
    z0, z1 = 1.88, 4.95
    turret_xy = [
        (-3.20, 4.65), (3.20, 4.65), (4.65, 2.35), (4.70, -4.15),
        (3.45, -5.65), (-3.45, -5.65), (-4.70, -4.15), (-4.65, 2.35),
    ]
    tmp = bmesh.new()
    add_poly_prism(tmp, turret_xy, z0, z1, top_scale=(0.86, 0.84), top_offset=(0.0, -0.35))
    xform_tmp(bm_body, tmp)

    # Dark-grey armoured turret roof plate
    tmp_r = bmesh.new()
    roof_xy = [(x * 0.865, (y - 0.35) * 0.845 - 0.05) for x, y in turret_xy]
    add_poly_prism(tmp_r, roof_xy, z1 - 0.02, z1 + 0.16)
    xform_tmp(bm_roof, tmp_r)

    # Rangefinder ears projecting from rear flanks + optical lens caps
    for s in (-1.0, 1.0):
        p0 = rot @ Vector((s * 4.10, -2.55, 3.85))
        p1 = rot @ Vector((s * 5.65, -2.55, 3.85))
        add_cyl(bm_body, tuple(p0), tuple(p1), 0.62, 0.56, segs=10)
        p2 = rot @ Vector((s * 5.68, -2.55, 3.85))
        add_cyl(bm_glass, tuple(p1), tuple(p2), 0.42, 0.42, segs=8)

    # Sight hoods on turret roof
    for sx in (-1.85, 1.85):
        tmp_s = bmesh.new()
        add_beveled_box(tmp_s, (sx, 0.85, z1 + 0.36), (0.95, 1.25, 0.52), bevel=0.06)
        xform_tmp(bm_roof, tmp_s)

    # 3x independently sleeved 28 cm L/52 barrels (~14.5 m total, ~11.2 m outside mantlet)
    for bx in (-1.95, 0.0, 1.95):
        # Canvas blast bag at glacis embrasure
        p_bag0 = rot @ Vector((bx, 3.85, 3.40))
        p_bag1 = rot @ Vector((bx, 4.95, 3.40 + 1.10 * math.sin(elev)))
        add_cyl(bm_bag, tuple(p_bag0), tuple(p_bag1), 0.68, 0.42, segs=8)

        d_y = math.cos(elev)
        d_z = math.sin(elev)
        p_m0 = rot @ Vector((bx, 4.30, 3.40))
        p_mid = rot @ Vector((bx, 4.30 + d_y * 4.4, 3.40 + d_z * 4.4))
        p_tip = rot @ Vector((bx, 4.30 + d_y * 10.6, 3.40 + d_z * 10.6))
        p_sw = rot @ Vector((bx, 4.30 + d_y * 11.15, 3.40 + d_z * 11.15))
        add_cyl(bm_gun, tuple(p_m0), tuple(p_mid), 0.34, 0.25, segs=8)
        add_cyl(bm_gun, tuple(p_mid), tuple(p_tip), 0.24, 0.18, segs=8)
        add_cyl(bm_gun, tuple(p_tip), tuple(p_sw), 0.20, 0.21, segs=8)


def add_15cm_single_mount(bm_shield: bmesh.types.BMesh, bm_roof: bmesh.types.BMesh,
                          bm_gun: bmesh.types.BMesh, center: tuple[float, float, float],
                          yaw: float = 0.0, elev: float = 0.16) -> None:
    """15 cm SK C/28 single shielded casemate/pedestal mount (8 total, 4 per broadside)."""
    cx, cy, cz = center
    rot = Matrix.Translation((cx, cy, cz)) @ Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4()

    def local_box(bm, pos, sz, bevel=0.05, r=(0.0, 0.0, 0.0)):
        tmp = bmesh.new()
        add_beveled_box(tmp, (0.0, 0.0, 0.0), sz, bevel=bevel)
        xf = rot @ Matrix.Translation(pos) @ Euler(r, "XYZ").to_matrix().to_4x4()
        bmesh.ops.transform(tmp, matrix=xf, verts=tmp.verts)
        vmap = [bm.verts.new(v.co) for v in tmp.verts]
        for f in tmp.faces:
            bm.faces.new([vmap[v.index] for v in f.verts])
        tmp.free()

    # Armoured sponson pedestal grounded flush into main deck
    add_cyl(bm_shield, (cx, cy, cz - 0.15), (cx, cy, cz + 1.05), 1.48, 1.38, segs=12)
    # Enclosed faceted German shield turret house
    local_box(bm_shield, (0.0, -0.05, 1.95), (2.55, 3.05, 1.78), bevel=0.14)
    local_box(bm_shield, (0.0, 1.38, 1.90), (2.15, 0.52, 1.66), bevel=0.08, r=(-0.22, 0.0, 0.0))
    local_box(bm_roof, (0.0, -0.02, 2.86), (2.42, 2.92, 0.16), bevel=0.05)

    # 15 cm L/55 tapered barrel (~6.5 m projecting past shield face)
    dy, dz = math.cos(elev), math.sin(elev)
    p0 = rot @ Vector((0.0, 1.25, 2.02))
    pm = rot @ Vector((0.0, 1.25 + dy * 2.5, 2.02 + dz * 2.5))
    p1 = rot @ Vector((0.0, 1.25 + dy * 6.4, 2.02 + dz * 6.4))
    p2 = rot @ Vector((0.0, 1.25 + dy * 6.75, 2.02 + dz * 6.75))
    add_cyl(bm_gun, tuple(p0), tuple(pm), 0.18, 0.135, segs=7)
    add_cyl(bm_gun, tuple(pm), tuple(p1), 0.13, 0.095, segs=7)
    add_cyl(bm_gun, tuple(p1), tuple(p2), 0.11, 0.115, segs=7)


def add_105mm_twin_aa(bm_shield: bmesh.types.BMesh, bm_gun: bmesh.types.BMesh,
                      center: tuple[float, float, float], yaw: float = 0.0,
                      elev: float = 0.58) -> None:
    """Twin 10.5 cm SK C/33 heavy AA mount with curved splinter shield."""
    cx, cy, cz = center
    rot = Matrix.Translation((cx, cy, cz)) @ Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4()
    add_cyl(bm_shield, (cx, cy, cz - 0.10), (cx, cy, cz + 1.05), 1.38, 1.28, segs=12)
    add_cyl(bm_gun, (cx, cy, cz + 0.95), (cx, cy, cz + 1.78), 0.72, 0.60, segs=8)
    # Angled side/front shield
    tmp = bmesh.new()
    add_beveled_box(tmp, (0.0, 0.72, 1.85), (2.25, 0.24, 1.48), bevel=0.05, rot_xyz=(-0.22, 0.0, 0.0))
    for s in (-1.0, 1.0):
        add_beveled_box(tmp, (s * 1.10, -0.10, 1.82), (0.20, 1.55, 1.40), bevel=0.05)
    bmesh.ops.transform(tmp, matrix=rot, verts=tmp.verts)
    vmap = [bm_shield.verts.new(v.co) for v in tmp.verts]
    for f in tmp.faces:
        bm_shield.faces.new([vmap[v.index] for v in f.verts])
    tmp.free()

    dy, dz = math.cos(elev), math.sin(elev)
    for sx in (-0.36, 0.36):
        p0 = rot @ Vector((sx, 0.25, 1.82))
        p1 = rot @ Vector((sx, 0.25 + dy * 4.4, 1.82 + dz * 4.4))
        add_cyl(bm_gun, tuple(p0), tuple(p1), 0.125, 0.075, segs=6)


def add_twin_flak_tub(bm_super: bmesh.types.BMesh, bm_gun: bmesh.types.BMesh,
                      center: tuple[float, float, float], yaw: float = 0.0) -> None:
    cx, cy, cz = center
    add_hollow_ring_wall(bm_super, (cx, cy), cz, cz + 0.95, 1.05, 1.24, segs=10)
    add_cyl(bm_gun, (cx, cy, cz), (cx, cy, cz + 0.92), 0.34, 0.28, segs=6)
    rot = Matrix.Translation((cx, cy, cz + 1.02)) @ Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4()
    for sx in (-0.18, 0.18):
        p0 = rot @ Vector((sx, -0.10, 0.05))
        p1 = rot @ Vector((sx, 1.85, 1.15))
        add_cyl(bm_gun, tuple(p0), tuple(p1), 0.065, 0.042, segs=5)


def add_ships_boat(bm_white: bmesh.types.BMesh, bm_gunwale: bmesh.types.BMesh,
                   cx: float, cy: float, z_keel: float, blen: float, bw: float) -> None:
    """Crisp double-walled pointed ship's boat seated on deck cradles."""
    n_st = 9
    depth = 1.15
    z_gun = z_keel + depth
    wall_t = 0.09
    rings_o, rings_i, gp, gs = [], [], [], []
    for i in range(n_st):
        u = i / (n_st - 1)
        y = cy + (u - 0.5) * blen
        wf = max(0.04, math.sin(u * math.pi) ** 0.72)
        hb = bw * 0.5 * wf
        hbi = max(0.015, hb - wall_t)
        zg = z_gun + 0.22 * ((2.0 * u - 1.0) ** 2)
        zk = z_keel + 0.18 * ((2.0 * u - 1.0) ** 4)
        zki = zk + wall_t
        po = [
            (cx - hb, y, zg), (cx - hb * 0.92, y, zk + (zg - zk) * 0.55),
            (cx, y, zk), (cx + hb * 0.92, y, zk + (zg - zk) * 0.55), (cx + hb, y, zg),
        ]
        pi = [
            (cx - hbi, y, zg), (cx - hbi * 0.92, y, zki + (zg - zki) * 0.55),
            (cx, y, zki), (cx + hbi * 0.92, y, zki + (zg - zki) * 0.55), (cx + hbi, y, zg),
        ]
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
    add_tube_polyline(bm_gunwale, gp, [0.065] * len(gp), segs=4)
    add_tube_polyline(bm_gunwale, gs, [0.065] * len(gs), segs=4)
    # Boat cradles & wooden thwarts/floorboard inside double-walled clinker hull
    for dy in (-blen * 0.25, blen * 0.25):
        add_box(bm_gunwale, (cx, cy + dy, z_keel - 0.18), (bw * 0.72, 0.28, 0.42))
    add_box(bm_gunwale, (cx, cy, z_keel + 0.46), (bw * 0.46, blen * 0.56, 0.08))
    for frac in (-0.24, -0.08, 0.08, 0.24):
        wf = max(0.25, math.sin((0.5 + frac) * math.pi) ** 0.72)
        add_box(bm_gunwale, (cx, cy + frac * blen, z_gun - 0.18), ((bw * wf - 2.0 * wall_t) * 0.84, 0.34, 0.07))


def add_ar196_silhouette(bm_plane: bmesh.types.BMesh, bm_glass: bmesh.types.BMesh,
                         center: tuple[float, float, float]) -> None:
    """Simple crisp Arado Ar 196A floatplane silhouette on transverse catapult (nose +X)."""
    cx, cy, cz = center
    # Fuselage (length ~11.0 m along X)
    add_cyl(bm_plane, (cx - 4.8, cy, cz + 1.55), (cx + 1.8, cy, cz + 1.65), 0.36, 0.72, segs=8)
    add_cyl(bm_plane, (cx + 1.8, cy, cz + 1.65), (cx + 3.6, cy, cz + 1.65), 0.72, 0.78, segs=10)
    add_cyl(bm_plane, (cx + 3.6, cy, cz + 1.65), (cx + 4.1, cy, cz + 1.65), 0.78, 0.56, segs=10)
    # Prop spinner & crossed blades
    add_cyl(bm_plane, (cx + 4.1, cy, cz + 1.65), (cx + 4.45, cy, cz + 1.65), 0.20, 0.06, segs=6)
    add_box(bm_plane, (cx + 4.18, cy, cz + 1.65), (0.08, 2.75, 0.18))
    # Greenhouse canopy
    add_cyl(bm_glass, (cx - 1.35, cy, cz + 2.15), (cx + 1.35, cy, cz + 2.22), 0.36, 0.44, segs=7)
    # Low monoplane wings (12.4 m span along Y)
    add_box(bm_plane, (cx + 1.05, cy, cz + 1.48), (2.20, 12.40, 0.26))
    # Tailplane & vertical fin
    add_box(bm_plane, (cx - 4.35, cy, cz + 1.72), (1.15, 3.80, 0.14))
    add_box(bm_plane, (cx - 4.30, cy, cz + 2.55), (1.35, 0.16, 1.70))
    # Twin floats & struts down to catapult trolley
    for sy in (-1.45, 1.45):
        add_cyl(bm_plane, (cx - 2.6, cy + sy, cz + 0.18), (cx + 3.4, cy + sy, cz + 0.24), 0.28, 0.34, segs=8)
        add_cyl(bm_plane, (cx + 3.4, cy + sy, cz + 0.24), (cx + 4.05, cy + sy, cz + 0.38), 0.34, 0.08, segs=8)
        for sx in (-0.35, 1.85):
            add_cyl(bm_plane, (cx + sx, cy + sy, cz + 0.30), (cx + sx, cy + sy * 0.42, cz + 1.45), 0.06, 0.06, segs=5)


def add_lattice_crane(bm_mast: bmesh.types.BMesh, bm_gun: bmesh.types.BMesh,
                      base_xy: tuple[float, float], z_deck: float,
                      side: float, boom_len: float = 15.5, elev_deg: float = 34.0,
                      yaw_deg: float = -152.0) -> None:
    """Heavy Kriegsmarine aircraft/boat crane with angled twin-chord boom & hook cable."""
    bx, by = base_xy
    add_cyl(bm_mast, (bx, by, z_deck - 0.10), (bx, by, z_deck + 3.90), 0.92, 0.78, segs=10)
    add_beveled_box(bm_mast, (bx, by, z_deck + 4.45), (1.55, 2.05, 1.35), bevel=0.08,
                    rot_xyz=(0.0, 0.0, math.radians(yaw_deg)))
    rot = (
        Matrix.Translation((bx, by, z_deck + 4.30))
        @ Euler((0.0, 0.0, math.radians(yaw_deg)), "XYZ").to_matrix().to_4x4()
    )
    el = math.radians(elev_deg)
    tip_local = Vector((0.0, math.cos(el) * boom_len, math.sin(el) * boom_len))
    for sx in (-0.42, 0.42):
        p0 = rot @ Vector((sx, 0.55, 0.0))
        p1 = rot @ Vector((sx * 0.45, tip_local.y, tip_local.z))
        add_cyl(bm_mast, tuple(p0), tuple(p1), 0.16, 0.10, segs=6)
    # Cross-brace struts along boom
    for frac in (0.28, 0.55, 0.80):
        py = tip_local.y * frac + 0.55 * (1.0 - frac)
        pz = tip_local.z * frac
        hw = 0.42 * (1.0 - frac) + 0.42 * 0.45 * frac
        pa = rot @ Vector((-hw, py, pz))
        pb = rot @ Vector((hw, py, pz))
        add_cyl(bm_mast, tuple(pa), tuple(pb), 0.08, 0.08, segs=5)
    # Topping wire from gantry post to boom tip + vertical hoist cable
    p_top = rot @ Vector((0.0, -0.55, 2.85))
    add_cyl(bm_mast, tuple(rot @ Vector((0.0, -0.55, 0.0))), tuple(p_top), 0.16, 0.12, segs=6)
    p_tip = rot @ tip_local
    add_cyl(bm_gun, tuple(p_top), tuple(p_tip), 0.05, 0.05, segs=4, cap=False)
    add_cyl(bm_gun, tuple(p_tip), (p_tip.x, p_tip.y, p_tip.z - 4.8), 0.045, 0.045, segs=4, cap=False)
    add_box(bm_gun, (p_tip.x, p_tip.y, p_tip.z - 4.95), (0.35, 0.42, 0.48))


# ---------------------------------------------------------------------------
# Superstructure, tubular tower mast, funnel, catapult & armament assembly
# ---------------------------------------------------------------------------

def build_superstructure_and_armaments(mats: dict[str, bpy.types.Material]) -> None:
    bm_light = bmesh.new()
    bm_mid = bmesh.new()
    bm_roof = bmesh.new()
    bm_dark = bmesh.new()
    bm_band = bmesh.new()
    bm_gun = bmesh.new()
    bm_bag = bmesh.new()
    bm_glass = bmesh.new()
    bm_lens = bmesh.new()
    bm_mast = bmesh.new()
    bm_white = bmesh.new()
    bm_gunwale = bmesh.new()
    bm_plane = bmesh.new()
    bm_teak = bmesh.new()

    # 1. Long midships Aufbaudeck (shelter deckhouse, y = -36.0 .. +37.5)
    upper_xy = [
        (-4.60, 37.5), (4.60, 37.5), (6.15, 31.0), (6.20, -29.0),
        (4.65, -36.0), (-4.65, -36.0), (-6.20, -29.0), (-6.15, 31.0),
    ]
    add_poly_prism(bm_mid, upper_xy, MAIN_FB - 0.12, UPPER_DECK_Z)
    add_poly_prism(bm_teak, [(x * 0.99, y * 0.995) for x, y in upper_xy], UPPER_DECK_Z - 0.02, UPPER_DECK_Z + 0.08)

    # Side portholes along Aufbaudeck and main hull flanks + upper deck stanchioned guardrails
    for py in (-24.0, -18.0, -12.0, -6.0, 0.0, 6.0, 12.0, 18.0, 24.0, 30.0):
        for s in (-1.0, 1.0):
            add_cyl(bm_glass, (s * 6.14, py, MAIN_FB + 1.45), (s * 6.26, py, MAIN_FB + 1.45), 0.24, 0.24, segs=8)
    for py in (-50.0, -40.0, -30.0, -20.0, -10.0, 0.0, 10.0, 20.0, 30.0, 40.0, 50.0):
        dk_p, _, _, _ = hull_half_beam(py)
        z_p = deck_z_at(py) - 1.55
        for s in (-1.0, 1.0):
            add_cyl(bm_glass, (s * (dk_p - 0.16), py, z_p), (s * (dk_p + 0.06), py, z_p), 0.24, 0.24, segs=7)
    for s in (-1.0, 1.0):
        u_pts = [(-28.0 + i * 5.6) for i in range(11)]
        for i, ry in enumerate(u_pts):
            add_cyl(bm_mast, (s * 6.08, ry, UPPER_DECK_Z + 0.04), (s * 6.08, ry, UPPER_DECK_Z + 1.02),
                    0.040, 0.036, segs=4, cap=False)
            if i < len(u_pts) - 1:
                ny = u_pts[i + 1]
                add_cyl(bm_mast, (s * 6.08, ry, UPPER_DECK_Z + 1.00), (s * 6.08, ny, UPPER_DECK_Z + 1.00),
                        0.032, 0.032, segs=4, cap=False)
                add_cyl(bm_mast, (s * 6.08, ry, UPPER_DECK_Z + 0.54), (s * 6.08, ny, UPPER_DECK_Z + 0.54),
                        0.024, 0.024, segs=4, cap=False)

    # 2. Forward armoured conning tower + iconic 1940 tubular command tower mast
    # Lower forward superstructure block
    fwd_xy = [(-4.10, 33.8), (4.10, 33.8), (5.20, 28.5), (5.20, 17.5), (-5.20, 17.5), (-5.20, 28.5)]
    add_poly_prism(bm_light, fwd_xy, UPPER_DECK_Z - 0.05, 11.40)
    add_poly_prism(bm_roof, [(x * 1.01, y * 1.005) for x, y in fwd_xy], 11.40, 11.58)

    # Low rounded armoured conning tower ahead of tubular mast
    add_oval_prism(bm_light, (0.0, 29.8), 11.50, 14.55, 2.55, 3.10, 2.35, 2.85, segs=16)
    add_oval_prism(bm_roof, (0.0, 29.8), 14.55, 14.78, 2.48, 2.98, segs=16)
    add_oval_prism(bm_glass, (0.0, 30.15), 13.75, 14.12, 2.35, 2.75, segs=12)

    # Admiral Scheer's distinctive tapered tubular command tower mast (y = +23.2)
    add_oval_prism(bm_light, (0.0, 23.2), 11.45, 26.80, 2.85, 3.35, 1.55, 1.90, rake_dy=-0.45, segs=18)

    # Cantilevered horseshoe bridge levels wrapping the tubular mast
    bridge_levels = [
        (14.8, 16.5, 4.90, 4.30, 0.55),   # Admiral's bridge
        (17.6, 19.3, 6.20, 4.70, 0.70),   # Main navigation bridge & wings (12.4 m span)
        (20.6, 22.1, 4.40, 3.80, 0.35),   # Signal / lookout gallery
        (23.5, 24.8, 3.25, 2.95, 0.10),   # Crow's nest / upper Flak spotting deck
    ]
    for z0, z1, rx, ry, dy_off in bridge_levels:
        add_oval_prism(bm_light, (0.0, 23.2 + dy_off), z0, z1, rx, ry, rx * 1.03, ry * 1.03, segs=18)
        add_oval_prism(bm_roof, (0.0, 23.2 + dy_off), z1, z1 + 0.20, rx * 1.04, ry * 1.04, segs=18)
        # Dark armoured bridge window strips + vertical steel mullions around forward arc
        add_oval_prism(bm_glass, (0.0, 23.2 + dy_off + 0.28), z1 - 0.58, z1 - 0.20,
                       rx * 0.99, ry * 0.99, segs=16)
        for ang_deg in (-55, -28, 0, 28, 55):
            ar = math.radians(ang_deg)
            mx = math.sin(ar) * (rx * 1.01)
            my = 23.2 + dy_off + 0.28 + math.cos(ar) * (ry * 1.01)
            add_box(bm_light, (mx, my, z1 - 0.39), (0.14, 0.14, 0.48), (0.0, 0.0, -ar))
    # Diagonal structural support struts under the widest navigation bridge wings
    for s in (-1.0, 1.0):
        for dy_st in (-1.2, 1.6):
            add_cyl(bm_mast, (s * 2.55, 23.2 + dy_st, 16.45), (s * 5.85, 23.9 + dy_st, 17.65),
                    0.12, 0.10, segs=6, cap=False)

    # Top armoured optical rangefinder hood (dark roof cap) & FuMO radar mattress
    add_oval_prism(bm_light, (0.0, 22.75), 26.75, 28.45, 2.10, 2.40, 1.85, 2.05, segs=16)
    add_oval_prism(bm_roof, (0.0, 22.75), 28.45, 28.68, 1.90, 2.10, segs=16)
    add_cyl(bm_gun, (-5.25, 22.75, 27.65), (5.25, 22.75, 27.65), 0.38, 0.38, segs=10)
    add_cyl(bm_glass, (-5.30, 22.75, 27.65), (5.30, 22.75, 27.65), 0.24, 0.24, segs=8)
    # Rotating radar antenna mattress ahead of fore rangefinder
    add_box(bm_mast, (0.0, 25.05, 28.35), (3.85, 0.18, 1.65))
    # Fore topmast pole & yardarms (rising to z = 39.0 m)
    add_cyl(bm_mast, (0.0, 22.4, 28.30), (0.0, 21.1, 39.0), 0.32, 0.11, segs=8)
    add_cyl(bm_mast, (-5.4, 21.75, 32.8), (5.4, 21.75, 32.8), 0.10, 0.08, segs=6)
    add_cyl(bm_mast, (-3.6, 21.42, 36.2), (3.6, 21.42, 36.2), 0.08, 0.06, segs=6)

    # 3. Single amidships raked funnel with soot-black cap & searchlight platforms
    # Boiler intake casing
    add_beveled_box(bm_mid, (0.0, 6.2, UPPER_DECK_Z + 1.55), (7.20, 12.60, 3.20), bevel=0.20)
    add_box(bm_roof, (0.0, 6.2, UPPER_DECK_Z + 3.16), (7.30, 12.70, 0.16))
    # Tall raked oval funnel
    add_oval_prism(bm_mid, (0.0, 5.6), UPPER_DECK_Z + 3.10, 19.65, 2.75, 4.45, 2.55, 4.10, rake_dy=-1.45, segs=22)
    add_oval_prism(bm_band, (0.0, 4.15), 19.65, 20.15, 2.62, 4.18, 2.60, 4.16, rake_dy=-0.07, segs=22)
    add_oval_prism(bm_dark, (0.0, 4.08), 20.15, 22.25, 2.62, 4.18, 2.56, 4.08, rake_dy=-0.26, segs=22)
    # Forward steam pipes & inner exhaust trunk rim
    add_cyl(bm_gun, (0.0, 10.10, UPPER_DECK_Z + 3.20), (0.0, 8.20, 19.95), 0.24, 0.22, segs=8)
    for sx in (-0.85, 0.85):
        add_cyl(bm_gun, (sx, 9.75, UPPER_DECK_Z + 3.20), (sx, 7.95, 19.45), 0.16, 0.15, segs=6)

    # Port & starboard searchlight platforms flanking the funnel
    for s in (-1.0, 1.0):
        for py, pz in ((7.2, 15.6), (3.4, 15.6), (5.3, 17.8)):
            add_cyl(bm_light, (s * 3.10, py, pz - 0.18), (s * 3.10, py, pz), 1.32, 1.36, segs=10)
            add_hollow_ring_wall(bm_light, (s * 3.10, py), pz, pz + 0.85, 1.24, 1.36, segs=10)
            # Bracket strut into funnel waist
            add_box(bm_mast, (s * 2.20, py, pz - 0.45), (2.20, 0.45, 0.55))
            # Searchlight drum & reflective lens
            add_cyl(bm_light, (s * 3.10, py, pz + 0.02), (s * 3.10, py, pz + 0.92), 0.34, 0.28, segs=8)
            add_cyl(bm_gun, (s * 3.10 - s * 0.42, py, pz + 1.15), (s * 3.10 + s * 0.45, py, pz + 1.15), 0.56, 0.56, segs=10)
            add_cyl(bm_lens, (s * 3.10 + s * 0.45, py, pz + 1.15), (s * 3.10 + s * 0.52, py, pz + 1.15), 0.48, 0.48, segs=10)

    # 4. Amidships transverse aircraft catapult (open steel truss), Ar 196 silhouette & twin heavy cranes
    add_beveled_box(bm_mid, (0.0, -9.0, UPPER_DECK_Z + 0.85), (10.20, 3.60, 1.80), bevel=0.10)
    # Open lattice catapult girder spanning across the shelter deck (x = -9.6 .. +9.6)
    z_cb, z_ct = UPPER_DECK_Z + 1.76, UPPER_DECK_Z + 2.34
    for sy in (-0.96, 0.96):
        add_box(bm_mast, (0.0, -9.0 + sy, z_cb), (19.20, 0.16, 0.16))
        add_box(bm_mast, (0.0, -9.0 + sy, z_ct), (19.20, 0.20, 0.18))
        for kx in range(-9, 9, 2):
            add_cyl(bm_mast, (kx, -9.0 + sy, z_cb), (kx, -9.0 + sy, z_ct), 0.06, 0.06, segs=4, cap=False)
            add_cyl(bm_mast, (kx, -9.0 + sy, z_cb), (kx + 2.0, -9.0 + sy, z_ct), 0.05, 0.05, segs=4, cap=False)
    for kx in range(-9, 10, 2):
        add_box(bm_mast, (kx, -9.0, z_ct - 0.04), (0.14, 1.98, 0.12))
    add_ar196_silhouette(bm_plane, bm_glass, (0.2, -9.0, UPPER_DECK_Z + 2.40))

    # Twin heavy lattice cranes flanking aft of funnel (port & starboard)
    add_lattice_crane(bm_mast, bm_gun, (-5.65, -0.6), UPPER_DECK_Z, -1.0, boom_len=14.8, elev_deg=35.0, yaw_deg=148.0)
    add_lattice_crane(bm_mast, bm_gun, (5.65, -0.6), UPPER_DECK_Z, 1.0, boom_len=14.8, elev_deg=35.0, yaw_deg=-148.0)

    # 5. Tiered aft control tower (stepped director platforms, dark roofs & glazing), deckhouse & pole mainmast
    aft_xy = [(-4.20, -18.5), (4.20, -18.5), (4.85, -24.5), (4.10, -33.5), (-4.10, -33.5), (-4.85, -24.5)]
    add_poly_prism(bm_light, aft_xy, UPPER_DECK_Z - 0.05, 11.45)
    add_poly_prism(bm_roof, [(x * 1.01, y * 1.005) for x, y in aft_xy], 11.45, 11.62)
    # Lower stepped armoured aft director house + dark platform collar
    add_oval_prism(bm_light, (0.0, -24.2), 11.55, 14.35, 3.05, 3.45, 2.70, 3.05, rake_dy=0.20, segs=16)
    add_oval_prism(bm_roof, (0.0, -24.0), 14.35, 14.55, 3.25, 3.60, segs=16)
    add_hollow_ring_wall(bm_light, (0.0, -24.0), 14.55, 15.10, 3.05, 3.25, segs=16)
    # Upper control tower shaft with observation slit band & collar
    add_oval_prism(bm_light, (0.0, -24.0), 14.45, 16.55, 2.25, 2.55, 2.05, 2.30, segs=16)
    add_oval_prism(bm_glass, (0.0, -24.18), 15.75, 16.12, 2.12, 2.38, segs=14)
    add_oval_prism(bm_roof, (0.0, -24.0), 16.55, 16.75, 2.55, 2.80, segs=16)
    # Top rotating aft optical rangefinder hood & dark roof cap
    add_oval_prism(bm_light, (0.0, -23.95), 16.70, 18.25, 1.95, 2.20, 1.75, 1.95, segs=14)
    add_oval_prism(bm_roof, (0.0, -23.95), 18.25, 18.46, 1.80, 2.02, segs=14)
    add_cyl(bm_gun, (-4.35, -23.95, 17.48), (4.35, -23.95, 17.48), 0.34, 0.34, segs=10)
    add_cyl(bm_glass, (-4.42, -23.95, 17.48), (4.42, -23.95, 17.48), 0.22, 0.22, segs=8)

    # Slender raked pole mainmast, yardarms, gaff & wireless stays
    add_cyl(bm_mast, (0.0, -20.2, 11.50), (0.0, -22.2, 31.2), 0.34, 0.11, segs=8)
    add_cyl(bm_mast, (-4.6, -21.7, 26.2), (4.6, -21.7, 26.2), 0.09, 0.07, segs=6)
    add_cyl(bm_mast, (0.0, -21.5, 24.0), (0.0, -27.5, 28.2), 0.10, 0.06, segs=5)
    # Wireless aerial stays linking foremast -> funnel -> mainmast
    add_cyl(bm_mast, (0.0, 21.75, 32.8), (0.0, -21.7, 26.2), 0.055, 0.055, segs=4, cap=False)
    for s in (-1.0, 1.0):
        add_cyl(bm_mast, (s * 4.2, 21.75, 32.8), (s * 3.8, -21.7, 26.2), 0.042, 0.042, segs=4, cap=False)

    # Bow jackstaff & stern ensign staff (strictly inside [-93, +93])
    z_js = deck_z_at(92.0)
    add_cyl(bm_mast, (0.0, 92.0, z_js - 0.05), (0.0, 92.35, z_js + 4.8), 0.09, 0.055, segs=5)
    z_es = deck_z_at(-91.8)
    add_cyl(bm_mast, (0.0, -91.8, z_es - 0.05), (0.0, -92.3, z_es + 5.2), 0.09, 0.055, segs=5)

    # 6. Ship's boats stowed on Aufbaudeck flanks beside funnel & bridge
    for s in (-1.0, 1.0):
        add_ships_boat(bm_white, bm_gunwale, s * 5.00, 13.8, UPPER_DECK_Z + 0.55, 9.2, 2.25)
        add_ships_boat(bm_white, bm_gunwale, s * 5.05, 4.2, UPPER_DECK_Z + 0.55, 10.4, 2.50)

    # 7. Main Armament: 2x Triple 28 cm SK C/28 (Anton fore, Bruno aft)
    add_28cm_triple_turret(bm_light, bm_roof, bm_gun, bm_bag, bm_glass,
                           (0.0, 54.0, deck_z_at(54.0)), yaw=0.0, elev=0.11)
    add_28cm_triple_turret(bm_light, bm_roof, bm_gun, bm_bag, bm_glass,
                           (0.0, -55.0, deck_z_at(-55.0)), yaw=math.pi, elev=0.11)

    # 8. Secondary Armament: 8x Single 15 cm SK C/28 shielded mounts (4 per broadside, trained cruising fore/aft)
    sec_specs = (
        (25.5, 0.30, False),   # fwd pair trained fwd-outboard
        (8.5, 0.52, False),    # mid-fwd pair trained fwd-outboard
        (-8.5, 0.52, True),    # mid-aft pair trained aft-outboard
        (-25.5, 0.30, True),   # aft pair trained aft-outboard
    )
    for y_sec, splay, is_aft in sec_specs:
        z_m = deck_z_at(y_sec)
        yaw_p = (math.pi - splay) if is_aft else splay
        yaw_s = (-math.pi + splay) if is_aft else -splay
        add_15cm_single_mount(bm_light, bm_roof, bm_gun, (-8.35, y_sec, z_m), yaw=yaw_p, elev=0.14)
        add_15cm_single_mount(bm_light, bm_roof, bm_gun, (8.35, y_sec, z_m), yaw=yaw_s, elev=0.14)

    # 9. Heavy & Light AA: 3x twin 10.5 cm SK C/33 + twin 37 mm Flak tubs
    add_105mm_twin_aa(bm_light, bm_gun, (-4.30, 17.5, 11.55), yaw=math.pi * 0.42, elev=0.58)
    add_105mm_twin_aa(bm_light, bm_gun, (4.30, 17.5, 11.55), yaw=-math.pi * 0.42, elev=0.58)
    add_105mm_twin_aa(bm_light, bm_gun, (0.0, -31.8, 11.55), yaw=math.pi, elev=0.52)

    for s in (-1.0, 1.0):
        add_twin_flak_tub(bm_light, bm_gun, (s * 4.55, 29.8, 11.55), yaw=-s * 0.55)
        add_twin_flak_tub(bm_light, bm_gun, (s * 3.85, -19.8, 11.55), yaw=-s * 2.40)

    new_mesh_obj("SuperstructureLight", bm_light, mats["SuperLight"], smooth=False)
    new_mesh_obj("SuperstructureMid", bm_mid, mats["SuperMid"], smooth=False)
    new_mesh_obj("TurretAndDeckRoofs", bm_roof, mats["TurretRoofDark"], smooth=False)
    new_mesh_obj("FunnelCap", bm_dark, mats["FunnelCap"], smooth=False)
    new_mesh_obj("FunnelBand", bm_band, mats["FunnelBand"], smooth=True)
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
    for name, ref_z in (("HullLowerRed", -0.50), ("HullBootTop", None), ("HullUpperGrey", None)):
        obj = bpy.data.objects.get(name)
        assert obj is not None, f"Missing {name}"
        mesh = obj.data
        outward = 0
        total = len(mesh.polygons)
        for poly in mesh.polygons:
            c, n = poly.center, poly.normal
            ref = Vector((0.0, c.y, c.z if ref_z is None else ref_z))
            if c.y < -HALF_LOA + 6.0 and n.y < -0.45:
                is_out = True
            elif c.y > HALF_LOA - 10.0 and n.y > 0.45:
                is_out = True
            else:
                is_out = n.dot(c - ref) > 0.0
            if is_out:
                outward += 1
        pct = 100.0 * outward / max(1, total)
        print(f"[verify] {name}: {outward}/{total} outward ({pct:.2f}%)")
        assert pct >= 99.0, f"{name} outward normals {pct:.2f}% < 99.0%!"

    hxs = []
    for name in ("HullLowerRed", "HullBootTop", "HullUpperGrey"):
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
    assert abs(loa - 186.0) < 0.5, f"LOA {loa:.3f} deviates from 186.0 m"
    assert abs(hull_beam - 21.65) < 0.5, f"HullBeam {hull_beam:.3f} deviates from 21.65 m"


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
    print(f"[build_cruiser_admiral_scheer] total triangles: {total_tris}")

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
    print(f"[build_cruiser_admiral_scheer] wrote {OUT_GLB} ({OUT_GLB.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
