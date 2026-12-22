"""Build a 100% original Kriegsmarine Type VIIC U-Boat (Protected ADR-0015).

Zero third-party geometry, textures, or ripped game assets are used. All dimensions
follow published historical Type VIIC submarine specifications (matching vessels.json):
  - Length overall (LOA):  67.10 m
  - Beam overall:           6.20 m  (including external saddle tanks)
  - Draft (surfaced):       4.70 m
  - Casing freeboard:       1.85 m midships (rising to ~2.70 m at Atlantic clipper bow)
  - Conning tower + bridge: streamlined Type VIIC Turm + stepped aft Wintergarten AA deck
  - Armament: 8.8 cm SK C/35 foredeck gun, 2 cm Flak C/38 on Wintergarten platform,
              twin periscopes (attack + observation), RDF loop, bow/stern hydroplanes,
              twin bronze propellers & rudders, bow-to-stern jump wires.
  - Markings: weathered Kriegsmarine Dunkelgrau 51 / Hellgrau 50 / Schiffsboden dark
              anti-fouling palette. ZERO swastikas or regime insignia.

Blender frame: +Y bow, +X starboard, +Z up, waterline Z = 0.0, midships at (0, 0).
glTF Y-up export maps this cleanly to Godot (-Z bow, +X starboard, +Y up, waterline Y = 0.0).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/vehicles/build_uboat_viic.py

Outputs:
    game/assets/vehicles/vessels/type-viic-uboat.glb
    art/vehicles/type-viic-uboat.blend
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

ROOT = Path(__file__).resolve().parents[3]
OUT_GLB = ROOT / "game" / "assets" / "vehicles" / "vessels" / "type-viic-uboat.glb"
OUT_BLEND = ROOT / "art" / "vehicles" / "type-viic-uboat.blend"

HALF_LOA = 33.55   # 67.10 m LOA
HALF_BEAM = 3.10   # 6.20 m beam over saddle tanks
DRAFT = 4.70       # 4.70 m draft

# Kriegsmarine U-boat weathered slate-grey colour-only PBR palette (zero embedded textures).
# MaritimeVesselRenderer.ModelLoader reads per-material BaseMaterial3D AlbedoColor/Roughness/Metallic
# and applies SrgbToLinear() during flattening.
PALETTE = {
    "HullUpperGrey": ((0.35, 0.38, 0.41), 0.74, 0.24),      # Hellgrau 50 / weathered light slate
    "HullSaddleMid": ((0.27, 0.30, 0.33), 0.76, 0.26),      # Mid-slate external saddle tanks
    "HullLowerDark": ((0.13, 0.145, 0.16), 0.72, 0.22),     # Schiffsbodenfarbe dark charcoal lower hull
    "HullBootTop": ((0.065, 0.072, 0.082), 0.62, 0.18),     # Wet black waterline band
    "DeckCasingDark": ((0.15, 0.165, 0.18), 0.84, 0.22),    # Dark slatted steel/teak casing deck
    "DeckWalkway": ((0.22, 0.20, 0.17), 0.88, 0.08),        # Salt-worn centerline wood planking
    "FloodSlot": ((0.038, 0.042, 0.048), 0.90, 0.15),       # Recessed dark limber-hole flood slots
    "TowerLight": ((0.42, 0.45, 0.48), 0.70, 0.24),         # Conning tower upper fairing (Hellgrau)
    "TowerMid": ((0.30, 0.33, 0.36), 0.74, 0.26),           # Conning tower lower & Wintergarten walls
    "TowerInterior": ((0.18, 0.20, 0.22), 0.82, 0.24),      # Recessed bridge deck & coaming interior
    "Gunmetal": ((0.12, 0.135, 0.155), 0.42, 0.82),         # Oiled steel 88 mm / 20 mm barrels & mounts
    "PeriscopeSteel": ((0.52, 0.56, 0.60), 0.26, 0.88),     # Machined steel periscope tubes
    "OpticGlass": ((0.07, 0.12, 0.17), 0.12, 0.74),         # Dark periscope & UZO lenses
    "Bronze": ((0.64, 0.46, 0.18), 0.32, 0.88),             # Manganese bronze twin propellers
    "WireSteel": ((0.16, 0.18, 0.20), 0.55, 0.65),          # Jump wires, rails, stanchions, guards
    "InsulatorWhite": ((0.76, 0.74, 0.69), 0.55, 0.05),     # Ceramic aerial insulators
}


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_materials() -> dict[str, bpy.types.Material]:
    mats: dict[str, bpy.types.Material] = {}
    for name, (rgb, rough, metal) in PALETTE.items():
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        mat.diffuse_color = (rgb[0], rgb[1], rgb[2], 1.0)
        mat.roughness = rough
        mat.metallic = metal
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
                    bevel: float = 0.05,
                    rot_xyz: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> None:
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
    b = min(bevel, min(size) * 0.25)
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


def add_hollow_profile_wall(bm: bmesh.types.BMesh, profile_2d: list[tuple[float, float]],
                            z0: float, z1: float, thickness: float) -> None:
    """Build a closed manifold hollow parapet wall around a symmetric 2D half-profile."""
    outer_pts = list(profile_2d) + [(-x, y) for x, y in reversed(profile_2d[1:-1])]
    n = len(outer_pts)
    cx = 0.0
    cy = sum(p[1] for p in outer_pts) / n

    inner_pts = []
    for x, y in outer_pts:
        dx = x - cx
        dy = y - cy
        d = math.hypot(dx, dy)
        if d > 1e-4:
            shrink = max(0.25, (d - thickness) / d)
            inner_pts.append((cx + dx * shrink, cy + dy * shrink))
        else:
            inner_pts.append((x, y))

    o0 = [bm.verts.new((x, y, z0)) for x, y in outer_pts]
    o1 = [bm.verts.new((x, y, z1)) for x, y in outer_pts]
    i0 = [bm.verts.new((x, y, z0)) for x, y in inner_pts]
    i1 = [bm.verts.new((x, y, z1)) for x, y in inner_pts]

    for k in range(n):
        kn = (k + 1) % n
        bm.faces.new((o0[k], o0[kn], o1[kn], o1[k]))
        bm.faces.new((i0[kn], i0[k], i1[k], i1[kn]))
        bm.faces.new((o1[k], o1[kn], i1[kn], i1[k]))
        bm.faces.new((i0[k], i0[kn], o0[kn], o0[k]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)


def add_loft_rings(bm: bmesh.types.BMesh, rings_xyz: list[list[tuple[float, float, float]]],
                   cap_start: bool = True, cap_end: bool = True) -> None:
    """Loft a closed tube through ordered rings; outward normals are enforced via recalc_face_normals."""
    vrings: list[list[bmesh.types.BMVert]] = []
    for ring in rings_xyz:
        vrings.append([bm.verts.new(p) for p in ring])

    n_seg = len(vrings[0])
    for i in range(len(vrings) - 1):
        r0 = vrings[i]
        r1 = vrings[i + 1]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            try:
                bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            except ValueError:
                pass

    if cap_start and len(vrings[0]) >= 3:
        try:
            bm.faces.new(list(reversed(vrings[0])))
        except ValueError:
            pass
    if cap_end and len(vrings[-1]) >= 3:
        try:
            bm.faces.new(vrings[-1])
        except ValueError:
            pass

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge1 <= edge0:
        return 1.0 if x >= edge1 else 0.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


# ---------------------------------------------------------------------------
# Type VIIC hull profile functions (y in [-33.55, +33.55], +Y = bow)
# ---------------------------------------------------------------------------

def deck_z_at(y: float) -> float:
    """Casing deck height along the hull: gentle sheer rising forward to Atlantic bow, sloping aft."""
    s = y / HALF_LOA  # -1 stern .. +1 bow
    if s >= 0.0:
        # Midships 1.85 m -> rises smoothly from s=0.45 to 2.75 m at clipper bow
        bow_sheer = 0.90 * (smoothstep(0.32, 1.0, s) ** 1.35)
        return 1.85 + bow_sheer
    else:
        # Slopes gently down toward stern deck (1.85 m -> 1.15 m)
        stern_drop = 0.70 * (smoothstep(0.18, 1.0, -s) ** 1.25)
        return 1.85 - stern_drop


def keel_z_at(y: float) -> float:
    """Keel depth along the hull: full 4.70 m draft midships, rising at bow and stern skeg."""
    s = y / HALF_LOA
    if s >= 0.0:
        # Full draft to s=0.68, then curves smoothly up to bow stem
        rise = smoothstep(0.66, 1.0, s) ** 1.55
        return -DRAFT * (1.0 - 0.84 * rise)
    else:
        # Stern rises from s=-0.58 toward propeller skeg
        rise = smoothstep(0.55, 1.0, -s) ** 1.35
        return -DRAFT * (1.0 - 0.66 * rise)


def casing_half_beam(y: float) -> float:
    """Upper casing half-width (narrower than saddle tanks: ~2.18 m midships, fine pointed bow/stern)."""
    s = y / HALF_LOA
    if s >= 0.0:
        t = 1.0 - s  # 0 at bow, 1 midships
        return max(0.14, 2.18 * (1.0 - (s ** 2.15)) ** 0.78) if t > 0.01 else 0.14
    else:
        a = -s
        return max(0.16, 2.18 * (1.0 - (a ** 1.85)) ** 0.85)


def pressure_half_beam(y: float) -> float:
    """Main pressure hull half-beam (~2.35 m midships, tapering toward bow/stern)."""
    s = y / HALF_LOA
    if s >= 0.0:
        return max(0.16, 2.35 * (1.0 - (s ** 2.05)) ** 0.74)
    else:
        a = -s
        return max(0.18, 2.35 * (1.0 - (a ** 1.75)) ** 0.80)


def saddle_bulge_at(y: float) -> float:
    """Iconic Type VIIC external saddle tank flare (reaches full 3.10 m half-beam midships)."""
    # Saddle tanks run from y = -19.5 m to y = +18.0 m with smooth tapered noses
    if y < -19.5 or y > 18.0:
        return 0.0
    front = 1.0 - smoothstep(10.5, 18.0, y)
    back = smoothstep(-19.5, -11.5, y)
    env = front * back
    return 0.75 * env


def hull_section_points(y: float, n_half: int = 10) -> list[tuple[float, float, float]]:
    """Return a closed clockwise cross-section ring (2*n_half vertices) at station y.

    Cross-section goes from centerline deck top (+Z), down starboard side (+X) with
    tumblehome casing -> external saddle tank shoulder -> rounded bilge -> keel bottom,
    then mirrors up port side (-X) back to deck.
    """
    z_top = deck_z_at(y)
    z_bot = keel_z_at(y)
    wb_deck = casing_half_beam(y)
    wb_hull = pressure_half_beam(y)
    saddle = saddle_bulge_at(y)
    wb_max = min(HALF_BEAM, wb_hull + saddle)

    # Profile stations along starboard half (from deck centerline to keel centerline)
    # (x_frac_desc, z)
    deck_edge_z = z_top - 0.10
    saddle_top_z = max(z_bot + 0.5, min(deck_edge_z - 0.25, 0.85))
    saddle_mid_z = 0.05
    saddle_bot_z = max(z_bot + 0.35, -1.55)
    bilge_z = z_bot + (saddle_bot_z - z_bot) * 0.42

    stbd = [
        (0.0, z_top),                                           # 0: centerline deck crown
        (wb_deck * 0.86, z_top - 0.03),                         # 1: deck shoulder
        (wb_deck, deck_edge_z),                                 # 2: casing gunwale
        (wb_deck * 1.03 + saddle * 0.45, saddle_top_z),         # 3: upper saddle tank slope
        (wb_max, saddle_mid_z),                                 # 4: waterline max beam (saddle apex)
        (wb_hull + saddle * 0.65, saddle_bot_z),                # 5: lower saddle tank tuck
        (wb_hull * 0.88, bilge_z),                              # 6: lower bilge
        (wb_hull * 0.50, z_bot + 0.32),                         # 7: turn of bilge
        (wb_hull * 0.16, z_bot + 0.06),                         # 8: keel garboard
        (0.0, z_bot),                                           # 9: keel centerline
    ]

    # Build closed ring: stbd[0..9], then port mirror stbd[8..1]
    ring: list[tuple[float, float, float]] = []
    for x, z in stbd:
        ring.append((x, y, z))
    for x, z in reversed(stbd[1:-1]):
        ring.append((-x, y, z))
    return ring


def build_hull(mats: dict[str, bpy.types.Material]) -> None:
    """Loft the Type VIIC outer hull and assign per-zone Kriegsmarine materials."""
    # Dense stations near bow, stern, and saddle tank transitions
    ys = [
        -33.55, -33.20, -32.20, -30.50, -28.00, -25.00, -22.00, -19.50,
        -17.00, -14.50, -11.50, -8.00, -4.00, 0.00, 4.00, 8.00,
        10.50, 13.50, 16.00, 18.00, 20.50, 23.50, 26.50, 29.00,
        31.00, 32.35, 33.15, 33.55,
    ]

    bm = bmesh.new()
    rings = [hull_section_points(y) for y in ys]

    # Slight bow rake on top nose & stern pinch
    # Point the extreme bow stem (last ring) cleanly forward at y = +33.55
    bow_ring = rings[-1]
    z_bow_top = deck_z_at(HALF_LOA)
    z_bow_bot = keel_z_at(HALF_LOA)
    rings[-1] = [
        (p[0] * 0.25, p[1] + (0.0 if p[2] >= 0.4 else -0.65 * (0.4 - p[2]) / max(0.5, 0.4 - z_bow_bot)), p[2])
        for p in bow_ring
    ]
    # Extreme stern taper
    stern_ring = rings[0]
    rings[0] = [(p[0] * 0.28, p[1], p[2]) for p in stern_ring]

    add_loft_rings(bm, rings, cap_start=True, cap_end=True)

    # Create single multi-material hull mesh with clean zone colouring
    mesh = bpy.data.meshes.new("UBoatHull")
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    mat_order = [
        "HullUpperGrey",   # 0
        "HullSaddleMid",   # 1
        "HullBootTop",     # 2
        "HullLowerDark",   # 3
        "DeckCasingDark",  # 4
    ]
    for mname in mat_order:
        mesh.materials.append(mats[mname])

    for poly in mesh.polygons:
        c = poly.center
        n = poly.normal
        # Top deck faces
        if n.z > 0.62 and c.z > 0.75:
            poly.material_index = 4  # DeckCasingDark
            poly.use_smooth = False
        elif c.z < -0.58:
            poly.material_index = 3  # HullLowerDark
            poly.use_smooth = True
        elif c.z < 0.22:
            poly.material_index = 2  # HullBootTop
            poly.use_smooth = True
        elif abs(c.x) > casing_half_beam(c.y) * 0.96 and -19.5 <= c.y <= 18.0 and c.z < 1.15:
            poly.material_index = 1  # HullSaddleMid (external saddle tanks)
            poly.use_smooth = True
        else:
            poly.material_index = 0  # HullUpperGrey
            poly.use_smooth = True

    obj = bpy.data.objects.new("UBoatHull", mesh)
    bpy.context.collection.objects.link(obj)


def build_casing_details(mats: dict[str, bpy.types.Material]) -> None:
    """Centerline wooden walkway, dark limber-hole flooding vent strips, hatches, bollards, bow bullnose."""
    # 1. Centerline salt-worn deck walkway plank strip + bow/stern gratings
    bm_walk = bmesh.new()
    walk_spans = [
        (-28.0, -8.5, 1.05),   # Aft deck walkway
        (8.2, 27.5, 1.15),     # Foredeck walkway
    ]
    for y0, y1, w in walk_spans:
        steps = 8
        for i in range(steps):
            ya = y0 + (y1 - y0) * (i / steps)
            yb = y0 + (y1 - y0) * ((i + 1) / steps)
            ym = 0.5 * (ya + yb)
            za = deck_z_at(ya) + 0.04
            zb = deck_z_at(yb) + 0.04
            zm = 0.5 * (za + zb)
            pitch = math.atan2(zb - za, yb - ya)
            wb = min(w, casing_half_beam(ym) * 1.25)
            add_box(bm_walk, (0.0, ym, zm), (wb, (yb - ya) + 0.05, 0.06), rot_xyz=(pitch, 0.0, 0.0))
    new_mesh_obj("DeckWalkway", bm_walk, mats["DeckWalkway"], smooth=False)

    # 2. Iconic dark limber-hole flooding vent strips flush along both upper casing flanks
    bm_slots = bmesh.new()
    for y in range(-25, 29, 2):
        z_top = deck_z_at(y)
        wb_deck = casing_half_beam(y)
        if wb_deck < 0.55:
            continue
        deck_edge_z = z_top - 0.10
        saddle_top_z = max(keel_z_at(y) + 0.5, min(deck_edge_z - 0.25, 0.85))
        z_slot = deck_edge_z - 0.26
        t_z = max(0.0, min(1.0, (deck_edge_z - z_slot) / max(0.15, deck_edge_z - saddle_top_z)))
        x_top = wb_deck
        x_low = wb_deck * 1.03 + saddle_bulge_at(y) * 0.45
        x_surf = x_top + (x_low - x_top) * t_z
        for side in (-1.0, 1.0):
            add_box(bm_slots, (side * (x_surf + 0.03), y, z_slot), (0.10, 1.18, 0.22))
    # Forward torpedo tube shutter doors & anchor hawse recess
    for side in (-1.0, 1.0):
        add_box(bm_slots, (side * 0.42, 32.85, 0.45), (0.14, 0.90, 0.42))
        add_box(bm_slots, (side * 0.42, 32.75, -0.35), (0.14, 0.90, 0.42))
        add_box(bm_slots, (side * 1.38, 26.2, deck_z_at(26.2) - 0.55), (0.14, 0.85, 0.55))
    new_mesh_obj("FloodSlots", bm_slots, mats["FloodSlot"], smooth=False)

    # 3. Torpedo loading hatches, escape hatches, bollards, and bow net-cutter bar
    bm_fit = bmesh.new()
    # Forward & aft circular hatches
    for hy, hr in ((21.5, 0.62), (17.2, 0.55), (-14.0, 0.58), (-20.5, 0.52)):
        hz = deck_z_at(hy)
        add_cyl(bm_fit, (0.0, hy, hz), (0.0, hy, hz + 0.26), hr, hr * 0.92, segs=12)
        add_cyl(bm_fit, (0.0, hy, hz + 0.26), (0.0, hy, hz + 0.34), hr * 0.72, hr * 0.65, segs=12)
    # Deck bollards along fore/aft casing edges
    for by in (-24.0, -16.0, 16.0, 24.5):
        bz = deck_z_at(by)
        wb = casing_half_beam(by) * 0.76
        for side in (-1.0, 1.0):
            add_cyl(bm_fit, (side * wb, by, bz), (side * wb, by, bz + 0.38), 0.11, 0.13, segs=8)
    # Bow net-cutter tooth & capstan
    z_bow = deck_z_at(33.2)
    add_box(bm_fit, (0.0, 33.42, z_bow - 0.10), (0.16, 0.65, 0.95), rot_xyz=(-0.38, 0.0, 0.0))
    add_cyl(bm_fit, (0.0, 29.2, deck_z_at(29.2)), (0.0, 29.2, deck_z_at(29.2) + 0.55), 0.34, 0.30, segs=10)
    new_mesh_obj("DeckFittings", bm_fit, mats["HullUpperGrey"], smooth=False)


def build_conning_tower_and_wintergarten(mats: dict[str, bpy.types.Material]) -> None:
    """Streamlined Type VIIC conning tower (Turm), recessed bridge, splash lip, and aft Wintergarten AA deck."""
    # 1. Main streamlined Type VIIC conning tower fairing (y in [-1.6, +7.6], z in [1.65, 5.45])
    # Cross-section is a sleek boat/teardrop outline: rounded pointed bow (+Y), fuller waist, tapered stern (-Y).
    tower_profile_2d = [
        (0.00, 7.65),    # 0: rounded front stem
        (0.62, 7.15),    # 1
        (1.06, 5.95),    # 2
        (1.22, 4.10),    # 3: widest waist
        (1.18, 1.70),    # 4
        (1.02, -0.35),   # 5
        (0.76, -1.65),   # 6: aft bulkhead corner
        (0.00, -1.85),   # 7: aft centerline
    ]

    def make_tower_ring(z: float, scale_x: float, scale_y_front: float, scale_y_back: float) -> list[tuple[float, float, float]]:
        pts = []
        for x, y in tower_profile_2d:
            ny = y * scale_y_front if y >= 2.5 else (2.5 + (y - 2.5) * scale_y_back)
            pts.append((x * scale_x, ny, z))
        for x, y in reversed(tower_profile_2d[1:-1]):
            ny = y * scale_y_front if y >= 2.5 else (2.5 + (y - 2.5) * scale_y_back)
            pts.append((-x * scale_x, ny, z))
        return pts

    # Lower skirt (TowerMid): z = 1.65 -> 3.55
    bm_tmid = bmesh.new()
    rings_low = [
        make_tower_ring(1.60, 1.06, 1.03, 1.03),
        make_tower_ring(2.40, 1.02, 1.01, 1.01),
        make_tower_ring(3.55, 0.99, 1.00, 1.00),
    ]
    add_loft_rings(bm_tmid, rings_low, cap_start=True, cap_end=True)

    # Stepped aft Wintergarten lower gun tub pedestal (y in [-7.6, -1.3], z in [1.65, 3.85])
    wg_profile = [
        (0.00, -1.25),
        (1.02, -1.35),
        (1.16, -3.20),
        (1.14, -5.40),
        (0.84, -6.95),
        (0.00, -7.45),
    ]

    def make_wg_ring(z: float, sx: float, sy_off: float = 0.0) -> list[tuple[float, float, float]]:
        pts = [(x * sx, y + sy_off, z) for x, y in wg_profile]
        for x, y in reversed(wg_profile[1:-1]):
            pts.append((-x * sx, y + sy_off, z))
        return pts

    rings_wg_base = [
        make_wg_ring(1.55, 1.04, 0.0),
        make_wg_ring(2.70, 1.00, 0.0),
        make_wg_ring(3.85, 0.98, 0.0),
    ]
    add_loft_rings(bm_tmid, rings_wg_base, cap_start=True, cap_end=True)

    # Forward flared base fillet blending tower into deck
    add_beveled_box(bm_tmid, (0.0, 7.65, 2.25), (1.10, 1.40, 1.15), bevel=0.14)
    # Port & starboard bridge navigation-light wing housings
    for side in (-1.0, 1.0):
        add_beveled_box(bm_tmid, (side * 1.32, 5.40, 4.45), (0.42, 0.95, 0.52), bevel=0.06)
    new_mesh_obj("ConningTowerLower", bm_tmid, mats["TowerMid"], smooth=False)

    # Upper conning tower fairing (TowerLight): solid up to bridge deck z=4.65, then hollow open parapet up to z=5.55
    bm_tlight = bmesh.new()
    rings_hi = [
        make_tower_ring(3.55, 0.99, 1.00, 1.00),
        make_tower_ring(4.65, 0.97, 0.99, 0.99),
    ]
    add_loft_rings(bm_tlight, rings_hi, cap_start=True, cap_end=True)

    # Hollow open bridge parapet wall (z = 4.60 -> 5.55) + flared spray-deflector collar lip
    bridge_prof = [(x * 0.97, y) for x, y in tower_profile_2d]
    add_hollow_profile_wall(bm_tlight, bridge_prof, 4.60, 5.52, thickness=0.22)
    collar_prof = [(x * 1.06, y * 1.015 if y > 2.5 else y) for x, y in tower_profile_2d]
    add_hollow_profile_wall(bm_tlight, collar_prof, 5.18, 5.38, thickness=0.14)

    # Hollow Wintergarten armoured gun-tub parapet wall (z = 3.80 -> 4.78)
    wg_wall_prof = [(x * 1.00, y) for x, y in wg_profile]
    add_hollow_profile_wall(bm_tlight, wg_wall_prof, 3.80, 4.78, thickness=0.20)
    new_mesh_obj("ConningTowerUpper", bm_tlight, mats["TowerLight"], smooth=False)

    # Recessed dark bridge floor (z=4.68) + Wintergarten deck floor (z=3.88) inside the open parapets!
    bm_int = bmesh.new()
    rings_br_floor = [
        make_tower_ring(4.62, 0.88, 0.96, 0.96),
        make_tower_ring(4.72, 0.88, 0.96, 0.96),
    ]
    add_loft_rings(bm_int, rings_br_floor, cap_start=False, cap_end=True)
    rings_wg_floor = [
        make_wg_ring(3.82, 0.88, 0.0),
        make_wg_ring(3.92, 0.88, 0.0),
    ]
    add_loft_rings(bm_int, rings_wg_floor, cap_start=False, cap_end=True)
    # Bridge access hatch coaming & UZO column pedestal rising inside the open bridge
    add_cyl(bm_int, (0.0, 2.35, 4.70), (0.0, 2.35, 5.30), 0.44, 0.42, segs=12)
    add_cyl(bm_int, (0.0, 5.65, 4.70), (0.0, 5.65, 6.08), 0.16, 0.13, segs=10)
    add_box(bm_int, (0.0, 5.65, 6.18), (0.34, 0.42, 0.24))  # UZO binoculars housing
    # Ready-use 20 mm ammo lockers inside Wintergarten flanks
    for side in (-1.0, 1.0):
        add_box(bm_int, (side * 0.68, -2.50, 4.25), (0.34, 0.95, 0.62))
    new_mesh_obj("BridgeInterior", bm_int, mats["TowerInterior"], smooth=False)

    # Periscopes, sky-scope, radio aerial mast, and RDF loop
    bm_peri = bmesh.new()
    # Forward attack periscope standard (tall, tapered stepped chrome-steel barrel)
    add_cyl(bm_peri, (0.0, 4.10, 5.40), (0.0, 4.10, 6.90), 0.16, 0.13, segs=10)
    add_cyl(bm_peri, (0.0, 4.10, 6.90), (0.0, 4.10, 8.15), 0.10, 0.075, segs=10)
    add_box(bm_peri, (0.0, 4.22, 8.18), (0.16, 0.34, 0.20))  # Optical head hood
    # Aft observation / sky periscope standard
    add_cyl(bm_peri, (0.0, 0.75, 5.40), (0.0, 0.75, 6.65), 0.18, 0.14, segs=10)
    add_cyl(bm_peri, (0.0, 0.75, 6.65), (0.0, 0.75, 7.55), 0.11, 0.09, segs=10)
    add_box(bm_peri, (0.0, 0.86, 7.58), (0.18, 0.34, 0.22))
    # Retractable radio mast on starboard side of tower
    add_cyl(bm_peri, (0.62, 1.55, 5.40), (0.62, 1.55, 7.35), 0.055, 0.035, segs=8)
    # Iconic circular RDF (Radio Direction Finder) loop forward on port side
    rdf_center = Vector((-0.55, 4.75, 6.45))
    add_cyl(bm_peri, (-0.55, 4.75, 5.40), (-0.55, 4.75, 6.10), 0.06, 0.05, segs=8)
    r_loop = 0.36
    n_loop = 12
    for i in range(n_loop):
        a0 = (i / n_loop) * math.tau
        a1 = ((i + 1) / n_loop) * math.tau
        p0 = (rdf_center.x, rdf_center.y + math.cos(a0) * r_loop, rdf_center.z + math.sin(a0) * r_loop)
        p1 = (rdf_center.x, rdf_center.y + math.cos(a1) * r_loop, rdf_center.z + math.sin(a1) * r_loop)
        add_cyl(bm_peri, p0, p1, 0.038, 0.038, segs=6, cap=False)
    new_mesh_obj("Periscopes", bm_peri, mats["PeriscopeSteel"], smooth=True)

    # Dark optical lenses on periscopes and UZO
    bm_opt = bmesh.new()
    add_box(bm_opt, (0.0, 4.38, 8.18), (0.12, 0.06, 0.14))
    add_box(bm_opt, (0.0, 1.02, 7.58), (0.14, 0.06, 0.16))
    add_box(bm_opt, (0.0, 5.86, 6.18), (0.28, 0.06, 0.16))
    new_mesh_obj("Optics", bm_opt, mats["OpticGlass"], smooth=False)


def build_deck_armament(mats: dict[str, bpy.types.Material]) -> None:
    """8.8 cm SK C/35 foredeck gun and 2 cm Flak C/38 twin/single mount on the Wintergarten."""
    bm_gun = bmesh.new()
    bm_shield = bmesh.new()

    # 1. 8.8 cm SK C/35 L/45 foredeck gun at y = +13.0 m
    gy = 13.0
    gz = deck_z_at(gy)
    # Flanged cylindrical pedestal mount
    add_cyl(bm_gun, (0.0, gy, gz - 0.04), (0.0, gy, gz + 0.16), 0.72, 0.64, segs=14)
    add_cyl(bm_gun, (0.0, gy, gz + 0.16), (0.0, gy, gz + 1.18), 0.42, 0.34, segs=12)
    # Trunnion carriage & elevation cheek plates
    add_beveled_box(bm_gun, (0.0, gy, gz + 1.38), (0.68, 0.96, 0.52), bevel=0.04)
    # Breech block + recoil cradle + upper/lower recuperator cylinders
    add_beveled_box(bm_gun, (0.0, gy - 0.62, gz + 1.56), (0.38, 0.92, 0.40), bevel=0.04)
    add_cyl(bm_gun, (0.0, gy - 0.20, gz + 1.78), (0.0, gy + 1.35, gz + 1.88), 0.11, 0.10, segs=10)
    add_cyl(bm_gun, (0.0, gy - 0.20, gz + 1.36), (0.0, gy + 1.30, gz + 1.46), 0.11, 0.10, segs=10)
    # Long 4.0 m tapered 88 mm barrel slightly elevated (+4 deg)
    add_cyl(bm_gun, (0.0, gy - 0.25, gz + 1.56), (0.0, gy + 3.85, gz + 1.85), 0.135, 0.082, segs=12)
    # Gunner seats & handwheels
    for side in (-1.0, 1.0):
        add_box(bm_gun, (side * 0.56, gy - 0.35, gz + 1.12), (0.34, 0.38, 0.08))
        add_cyl(bm_gun, (side * 0.42, gy - 0.05, gz + 1.42), (side * 0.52, gy - 0.05, gz + 1.42), 0.16, 0.16, segs=10)

    # 2. 2 cm Flak C/38 mount seated inside the recessed aft Wintergarten tub (y = -4.95 m, deck z = 3.92 m)
    fy = -4.95
    fz = 3.92
    add_cyl(bm_gun, (0.0, fy, fz - 0.04), (0.0, fy, fz + 1.28), 0.30, 0.22, segs=10)
    add_beveled_box(bm_gun, (0.0, fy, fz + 1.46), (0.48, 0.64, 0.34), bevel=0.03)
    # Twin 20 mm barrels elevated aft (+18 deg) clearing the parapet cleanly
    for side in (-0.14, 0.14):
        add_cyl(bm_gun, (side, fy + 0.15, fz + 1.50), (side, fy - 1.95, fz + 2.18), 0.048, 0.030, segs=8)
    # Sloped armoured gun shield facing aft
    add_beveled_box(bm_shield, (0.0, fy - 0.44, fz + 1.62), (1.00, 0.08, 0.92), bevel=0.02, rot_xyz=(-0.22, 0.0, 0.0))

    new_mesh_obj("DeckGuns", bm_gun, mats["Gunmetal"], smooth=True)
    new_mesh_obj("FlakShield", bm_shield, mats["TowerMid"], smooth=False)


def build_hydroplanes_and_propulsion(mats: dict[str, bpy.types.Material]) -> None:
    """Bow & stern hydroplanes, twin bronze propellers on shaft brackets, twin rudders & prop guards."""
    bm_planes = bmesh.new()
    bm_props = bmesh.new()
    bm_guards = bmesh.new()

    # 1. Bow hydroplanes (extended at y = +25.0 m, z = -0.55 m)
    for side in (-1.0, 1.0):
        bx = side * (pressure_half_beam(25.0) + 0.68)
        add_beveled_box(bm_planes, (bx, 25.0, -0.55), (1.45, 1.10, 0.14), bevel=0.04)

    # 2. Stern hydroplanes & horizontal stabilizer skegs (y = -31.0 m, z = -1.55 m)
    for side in (-1.0, 1.0):
        sx = side * 1.45
        add_beveled_box(bm_planes, (sx, -31.0, -1.55), (1.85, 1.35, 0.16), bevel=0.04)

    # 3. Twin rudders behind propellers (y = -31.6 m, x = ±1.05 m) + centerline stern fin
    for side in (-1.0, 1.0):
        add_beveled_box(bm_planes, (side * 1.05, -31.65, -2.05), (0.14, 1.35, 2.05), bevel=0.03)
    add_beveled_box(bm_planes, (0.0, -31.20, -2.45), (0.24, 3.60, 1.65), bevel=0.05)

    # 4. Twin propeller shafts, A-brackets, hubs & 3-blade bronze propellers (y = -29.2 m)
    for side in (-1.0, 1.0):
        px = side * 1.05
        py = -29.15
        pz = -2.10
        # Shaft emerging from hull
        add_cyl(bm_guards, (side * 0.85, -25.2, -1.95), (px, py, pz), 0.14, 0.12, segs=8)
        # Strut bracket
        add_cyl(bm_guards, (side * 0.45, -28.6, -1.05), (px, py + 0.4, pz), 0.08, 0.07, segs=6)
        # Propeller guard hoop above/outside prop
        add_cyl(bm_guards, (side * 0.55, -27.5, -1.35), (side * 1.95, -29.2, -1.55), 0.055, 0.055, segs=6)
        add_cyl(bm_guards, (side * 1.95, -29.2, -1.55), (side * 0.55, -30.9, -1.55), 0.055, 0.055, segs=6)
        # Bronze hub + 3 blades
        add_cyl(bm_props, (px, py + 0.22, pz), (px, py - 0.34, pz), 0.22, 0.08, segs=10)
        for b in range(3):
            ang = b * (math.tau / 3.0) + (0.4 if side > 0 else 0.0)
            bx = px + math.cos(ang) * 0.52
            bz = pz + math.sin(ang) * 0.52
            add_box(bm_props, (bx, py, bz), (0.22, 0.08, 0.62), rot_xyz=(0.35 * side, ang - math.pi * 0.5, 0.0))

    new_mesh_obj("HydroplanesAndRudders", bm_planes, mats["HullLowerDark"], smooth=False)
    new_mesh_obj("Propellers", bm_props, mats["Bronze"], smooth=True)
    new_mesh_obj("PropShaftsAndGuards", bm_guards, mats["WireSteel"], smooth=True)


def build_jump_wires_and_rails(mats: dict[str, bpy.types.Material]) -> None:
    """Iconic bow-to-tower and tower-to-stern anti-net jump wires + Wintergarten handrail & aerial insulators."""
    bm_wire = bmesh.new()
    bm_ins = bmesh.new()

    # Forward twin jump wires from bow net-cutter up to conning tower forward brow
    z_bow = deck_z_at(33.1) + 0.35
    for side in (-1.0, 1.0):
        p_bow = (side * 0.14, 33.10, z_bow)
        p_tow = (side * 0.82, 7.05, 5.42)
        add_cyl(bm_wire, p_bow, p_tow, 0.045, 0.045, segs=6)
        # Mid-span spreader stanchion & insulators
        for frac in (0.35, 0.68):
            ix = p_bow[0] + (p_tow[0] - p_bow[0]) * frac
            iy = p_bow[1] + (p_tow[1] - p_bow[1]) * frac
            iz = p_bow[2] + (p_tow[2] - p_bow[2]) * frac
            add_cyl(bm_ins, (ix, iy - 0.18, iz - 0.02), (ix, iy + 0.18, iz + 0.02), 0.085, 0.085, segs=8)

    # Aft twin jump wires from Wintergarten corners down to stern casing
    z_stern = deck_z_at(-31.8) + 0.25
    for side in (-1.0, 1.0):
        p_wg = (side * 0.96, -5.60, 4.78)
        p_st = (side * 0.22, -31.80, z_stern)
        add_cyl(bm_wire, p_wg, p_st, 0.045, 0.045, segs=6)
        for frac in (0.32, 0.66):
            ix = p_wg[0] + (p_st[0] - p_wg[0]) * frac
            iy = p_wg[1] + (p_st[1] - p_wg[1]) * frac
            iz = p_wg[2] + (p_st[2] - p_wg[2]) * frac
            add_cyl(bm_ins, (ix, iy - 0.18, iz + 0.02), (ix, iy + 0.18, iz - 0.02), 0.085, 0.085, segs=8)

    # Cable guard stanchions along foredeck around 88 mm gun & conning tower grab rails
    for side in (-1.0, 1.0):
        add_cyl(bm_wire, (side * 1.18, 6.2, 4.95), (side * 1.18, -1.2, 4.95), 0.035, 0.035, segs=6)
        add_cyl(bm_wire, (side * 1.18, -1.5, 4.86), (side * 0.92, -6.6, 4.86), 0.035, 0.035, segs=6)

    new_mesh_obj("JumpWires", bm_wire, mats["WireSteel"], smooth=False)
    new_mesh_obj("AerialInsulators", bm_ins, mats["InsulatorWhite"], smooth=True)


def verify_hull_normals_and_bounds() -> None:
    """Assert bounding dimensions match Type VIIC spec (67.1 m LOA, 6.2 m beam, 4.7 m draft)."""
    min_co = Vector((1e9, 1e9, 1e9))
    max_co = Vector((-1e9, -1e9, -1e9))
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        for v in obj.data.vertices:
            w = obj.matrix_world @ v.co
            min_co.x = min(min_co.x, w.x)
            min_co.y = min(min_co.y, w.y)
            min_co.z = min(min_co.z, w.z)
            max_co.x = max(max_co.x, w.x)
            max_co.y = max(max_co.y, w.y)
            max_co.z = max(max_co.z, w.z)

    beam = max_co.x - min_co.x
    loa = max_co.y - min_co.y
    height = max_co.z - min_co.z
    print(
        f"[build_uboat_viic] bounds X=[{min_co.x:.2f},{max_co.x:.2f}] (beam={beam:.2f}m) "
        f"Y=[{min_co.y:.2f},{max_co.y:.2f}] (LOA={loa:.2f}m) "
        f"Z=[{min_co.z:.2f},{max_co.z:.2f}] (height={height:.2f}m)"
    )
    assert abs(loa - 67.10) < 0.6, f"Expected LOA ~67.1 m, got {loa:.2f} m"
    assert abs(beam - 6.20) < 0.8, f"Expected beam ~6.2 m, got {beam:.2f} m"
    assert abs(min_co.z - (-DRAFT)) < 0.3, f"Expected draft ~-{DRAFT} m, got {min_co.z:.2f} m"

    hull = bpy.data.objects["UBoatHull"]
    inward = 0
    for poly in hull.data.polygons:
        radial = Vector((poly.center.x, 0.0, poly.center.z + 1.2))
        if radial.length > 0.2 and poly.normal.dot(radial) < -0.5:
            inward += 1
    assert inward == 0, f"Detected {inward} inward-facing hull polygons!"


def render_preview(out_png: Path) -> None:
    """Render a quick 2x2 multi-angle studio preview (<= 1200 px wide) with EEVEE/Workbench."""
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_specular_highlight = True
    scene.world = bpy.data.worlds.new("PreviewWorld")
    scene.world.color = (0.14, 0.23, 0.34)
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 675
    scene.render.image_settings.file_format = "PNG"

    # Add a translucent waterline sea plane just for preview (removed before GLB export or rendered after export)
    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.lens = 45.0
    cam_obj = bpy.data.objects.new("PreviewCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # 3/4 bow-starboard aerial hero angle showing full 67.1 m hull from clipper bow to stern
    cam_pos = Vector((36.0, 40.0, 21.0))
    target = Vector((0.0, 1.0, 1.2))
    cam_obj.location = cam_pos
    cam_obj.rotation_euler = (target - cam_pos).to_track_quat("-Z", "Y").to_euler()

    # Temporary waterline reference disc
    bm_sea = bmesh.new()
    bmesh.ops.create_grid(bm_sea, x_segments=1, y_segments=1, size=90.0)
    sea_mat = bpy.data.materials.new("PreviewSea")
    sea_mat.diffuse_color = (0.05, 0.14, 0.24, 1.0)
    sea_obj = new_mesh_obj("PreviewSea", bm_sea, sea_mat, smooth=False)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)

    # Cleanup preview-only objects
    bpy.data.objects.remove(sea_obj, do_unlink=True)
    bpy.data.objects.remove(cam_obj, do_unlink=True)


def main() -> None:
    preview_path: Path | None = None
    if "--preview" in sys.argv:
        idx = sys.argv.index("--preview")
        if idx + 1 < len(sys.argv):
            preview_path = Path(sys.argv[idx + 1])

    reset_scene()
    mats = make_materials()
    build_hull(mats)
    build_casing_details(mats)
    build_conning_tower_and_wintergarten(mats)
    build_deck_armament(mats)
    build_hydroplanes_and_propulsion(mats)
    build_jump_wires_and_rails(mats)

    total_tris = 0
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            nt = len(obj.data.loop_triangles)
            total_tris += nt
            print(f"  [mesh] {obj.name:26s}: {nt:5d} tris")
    print(f"[build_uboat_viic] authored Type VIIC U-Boat: {total_tris} triangles")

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
    print(f"[build_uboat_viic] wrote {OUT_GLB} ({OUT_GLB.stat().st_size} bytes)")

    if preview_path is not None:
        render_preview(preview_path)
        print(f"[build_uboat_viic] wrote preview {preview_path}")


if __name__ == "__main__":
    main()
