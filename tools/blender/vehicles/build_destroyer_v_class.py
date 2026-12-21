"""Build a 100% original Admiralty V-class Destroyer (Protected ADR-0015).

Zero third-party geometry, textures, or ripped game assets are used. All dimensions
follow published Admiralty V & W-class specifications:
  - Length overall (LOA):  95.1 m  (312 ft)
  - Beam:                   9.0 m  (29 ft 6 in)
  - Draft:                  3.4 m  (11 ft)
  - Waist freeboard:        3.6 m
  - Raised forecastle:      5.0 m  (rising to ~6.1 m sheer at bow stem)
  - Armament: 4x QF 4-inch Mk V single shielded mounts (A, B, X, Y),
              2x triple 21-inch torpedo tube mounts, 2-pdr pom-pom,
              20 mm Oerlikon mounts, stern depth-charge racks & throwers.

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
import os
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

# Admiralty Home Fleet 1941-1944 palette (linear/sRGB balanced for Godot spatial shader)
PALETTE = {
    "HullUpperGrey": ((0.35, 0.38, 0.41), 0.72, 0.25),
    "HullBootTop": ((0.07, 0.075, 0.085), 0.60, 0.18),
    "HullLowerRed": ((0.36, 0.10, 0.08), 0.78, 0.10),
    "DeckCorticine": ((0.18, 0.19, 0.20), 0.85, 0.12),
    "DeckWood": ((0.31, 0.25, 0.18), 0.88, 0.05),
    "SuperLight": ((0.47, 0.50, 0.53), 0.68, 0.25),
    "FunnelCap": ((0.06, 0.062, 0.068), 0.84, 0.22),
    "Gunmetal": ((0.15, 0.16, 0.18), 0.46, 0.78),
    "Bronze": ((0.68, 0.49, 0.19), 0.32, 0.90),
    "BoatWhite": ((0.76, 0.75, 0.71), 0.70, 0.05),
    "BridgeGlass": ((0.09, 0.14, 0.19), 0.16, 0.65),
    "Canvas": ((0.58, 0.54, 0.45), 0.92, 0.02),
    "MastSteel": ((0.30, 0.33, 0.36), 0.65, 0.45),
    "DepthCharge": ((0.20, 0.23, 0.21), 0.62, 0.55),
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


# ---------------------------------------------------------------------------
# Hull geometry stations (Admiralty V-class: fine flared bow, raised forecastle)
# ---------------------------------------------------------------------------

def hull_half_beam(y: float) -> tuple[float, float, float, float]:
    """Return (deck_hb, waterline_hb, bilge_hb, keel_z) at longitudinal station y."""
    # Normalized position: 0.0 = stern (-47.55), 1.0 = bow (+47.55)
    t = (y + HALF_LOA) / (2.0 * HALF_LOA)
    t = max(0.0, min(1.0, t))

    if t < 0.04:
        # Rounded stern transom taper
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
        # Parallel middle body
        wl = HALF_BEAM
        deck = HALF_BEAM
        bilge = 4.05
        keel = -DRAFT
    else:
        # Fine destroyer bow entrance with strong flare above waterline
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
    # Waist slight sheer aft
    u_aft = max(0.0, (-y - 10.0) / 37.55)
    return WAIST_FB + 0.22 * (u_aft ** 1.6)


def build_hull(mats: dict[str, bpy.types.Material]) -> None:
    ys = [
        -47.55, -46.8, -45.5, -43.5, -40.5, -36.5, -32.0, -26.5, -20.5, -14.0,
        -7.0, 0.0, 7.0, 13.0, 14.48, 14.52, 18.0, 22.0, 26.0, 30.0, 34.0,
        38.0, 41.5, 44.5, 46.5, 47.55,
    ]
    # Add bow rake forward at the deck/stem
    def y_shift(y: float, z: float) -> float:
        if y > 38.0 and z > 0.0:
            u = (y - 38.0) / (HALF_LOA - 38.0)
            return y + u * z * 0.34
        if y < -45.0 and z < -0.5:
            return y + (-z - 0.5) * 0.65
        return y

    bm_lower = bmesh.new()
    bm_boot = bmesh.new()
    bm_upper = bmesh.new()
    bm_deck = bmesh.new()

    def build_band(bm: bmesh.types.BMesh, fn_profile) -> None:
        rings = []
        for y in ys:
            dk, wl, bg, kl = hull_half_beam(y)
            dz = deck_z_at(y)
            pts = fn_profile(y, dk, wl, bg, kl, dz)
            ring = [bm.verts.new((px, y_shift(y, pz), pz)) for px, pz in pts]
            rings.append(ring)
        for i in range(len(rings) - 1):
            r0, r1 = rings[i], rings[i + 1]
            n = len(r0)
            for k in range(n - 1):
                bm.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))
        # Cap stern & bow faces if thick enough
        r_s = rings[0]
        for k in range(len(r_s) // 2):
            j = len(r_s) - 1 - k
            if j > k + 1:
                try:
                    bm.faces.new((r_s[k], r_s[k + 1], r_s[j - 1], r_s[j]))
                except ValueError:
                    pass
        r_b = rings[-1]
        for k in range(len(r_b) // 2):
            j = len(r_b) - 1 - k
            if j > k + 1:
                try:
                    bm.faces.new((r_b[j], r_b[j - 1], r_b[k + 1], r_b[k]))
                except ValueError:
                    pass

    # Anti-fouling red lower hull (keel -> -0.55 m)
    def lower_prof(y, dk, wl, bg, kl, dz):
        z_mid = kl * 0.42
        z_top = -0.55
        w_top = max(0.06, wl * 0.96)
        w_bg = max(0.04, bg)
        return [(-w_top, z_top), (-w_bg, z_mid), (0.0, kl), (w_bg, z_mid), (w_top, z_top)]

    # Black waterline boot-top (-0.55 m -> +0.42 m)
    def boot_prof(y, dk, wl, bg, kl, dz):
        w0 = max(0.06, wl * 0.96)
        w1 = max(0.07, wl * 1.005)
        return [(-w1, 0.42), (-w0, -0.55), (w0, -0.55), (w1, 0.42)]

    # Admiralty grey upper hull (+0.42 m -> deck sheer)
    def upper_prof(y, dk, wl, bg, kl, dz):
        w_bot = max(0.07, wl * 1.005)
        w_mid = max(0.08, 0.55 * dk + 0.45 * wl)
        w_top = max(0.09, dk)
        z_mid = 0.42 + (dz - 0.42) * 0.55
        return [(-w_top, dz), (-w_mid, z_mid), (-w_bot, 0.42), (w_bot, 0.42), (w_mid, z_mid), (w_top, dz)]

    build_band(bm_lower, lower_prof)
    build_band(bm_boot, boot_prof)
    build_band(bm_upper, upper_prof)

    # Flat corticine deck strips (waist & forecastle separately for crisp break wall!)
    def build_deck_strip(y_slice: list[float]) -> None:
        prev = None
        for y in y_slice:
            dk, wl, bg, kl = hull_half_beam(y)
            dz = deck_z_at(y)
            hw = max(0.09, dk)
            v_l = bm_deck.verts.new((-hw, y_shift(y, dz), dz))
            v_c = bm_deck.verts.new((0.0, y_shift(y, dz), dz + 0.08))
            v_r = bm_deck.verts.new((hw, y_shift(y, dz), dz))
            cur = (v_l, v_c, v_r)
            if prev is not None:
                bm_deck.faces.new((prev[0], prev[1], cur[1], cur[0]))
                bm_deck.faces.new((prev[1], prev[2], cur[2], cur[1]))
            prev = cur

    build_deck_strip([y for y in ys if y <= 14.49])
    build_deck_strip([y for y in ys if y >= 14.51])

    # Forecastle break vertical bulkhead wall sealing only the raised deck step (waist -> forecastle)
    dk_b, _, _, _ = hull_half_beam(FCASTLE_BREAK_Y)
    add_box(bm_upper, (0.0, FCASTLE_BREAK_Y + 0.08, 0.5 * (WAIST_FB + FCASTLE_FB)),
            (dk_b * 1.92, 0.45, FCASTLE_FB - WAIST_FB + 0.04))

    # Bilge keels seated flush along the parallel middle-body bilge turn
    for s in (-1.0, 1.0):
        add_box(bm_lower, (s * 3.12, 0.0, -2.05), (0.36, 26.0, 0.24), (0.0, -s * 0.35, 0.0))

    # Low waist bulwarks / forecastle guardrails (solid low gunwale strips read cleanly from air)
    for y0, y1 in ((15.0, 44.5), (-45.5, 14.0)):
        nseg = 6
        for i in range(nseg):
            ya = y0 + (y1 - y0) * (i / nseg)
            yb = y0 + (y1 - y0) * ((i + 1) / nseg)
            ym = 0.5 * (ya + yb)
            da, _, _, _ = hull_half_beam(ya)
            db, _, _, _ = hull_half_beam(yb)
            za = deck_z_at(ya)
            zb = deck_z_at(yb)
            for s in (-1.0, 1.0):
                p0 = (s * (da - 0.12), y_shift(ya, za), za + 0.38)
                p1 = (s * (db - 0.12), y_shift(yb, zb), zb + 0.38)
                add_cyl(bm_upper, p0, p1, 0.08, 0.08, segs=6)

    new_mesh_obj("HullLowerRed", bm_lower, mats["HullLowerRed"], smooth=True)
    new_mesh_obj("HullBootTop", bm_boot, mats["HullBootTop"], smooth=True)
    new_mesh_obj("HullUpperGrey", bm_upper, mats["HullUpperGrey"], smooth=True)
    new_mesh_obj("DeckCorticine", bm_deck, mats["DeckCorticine"], smooth=False)


def build_propulsion_and_anchors(mats: dict[str, bpy.types.Material]) -> None:
    bm_bronze = bmesh.new()
    bm_gun = bmesh.new()
    bm_hull = bmesh.new()

    # Balanced rudder
    add_box(bm_hull, (0.0, -44.2, -1.65), (0.28, 2.35, 2.15))

    # Twin shafts, A-brackets, 3-blade bronze propellers
    for s in (-1.0, 1.0):
        px = s * 1.95
        add_cyl(bm_gun, (s * 1.45, -31.5, -1.55), (px, -41.8, -2.18), 0.17, 0.14, segs=8)
        add_cyl(bm_gun, (s * 0.90, -40.2, -1.20), (px, -40.2, -2.10), 0.10, 0.08, segs=6)
        add_cyl(bm_gun, (s * 2.55, -40.2, -1.10), (px, -40.2, -2.10), 0.09, 0.08, segs=6)
        # Hub & 3 blades
        add_cyl(bm_bronze, (px, -41.4, -2.18), (px, -42.5, -2.18), 0.24, 0.10, segs=10)
        for b in range(3):
            ang = b * (math.tau / 3.0) + (0.35 if s > 0 else 0.0)
            bx = px + math.cos(ang) * 0.68
            bz = -2.18 + math.sin(ang) * 0.68
            add_box(bm_bronze, (bx, -41.95, bz), (0.12, 0.36, 0.95), (0.45 * s, ang - math.pi * 0.5, 0.0))

    # Anchors nestled flush in hawsepipes, windlass, breakwater V-shield
    for s in (-1.0, 1.0):
        dk_a, wl_a, _, _ = hull_half_beam(42.6)
        ax = s * (0.55 * dk_a + 0.45 * wl_a - 0.06)
        add_box(bm_gun, (ax, 42.6, deck_z_at(42.6) - 1.35), (0.32, 0.52, 1.25), (0.0, s * 0.18, s * 0.22))
        add_cyl(bm_gun, (s * 0.65, 36.2, deck_z_at(36.2) + 0.08),
                (s * 0.65, 41.2, deck_z_at(41.2) + 0.08), 0.08, 0.08, segs=6)
    add_cyl(bm_gun, (-0.75, 36.2, deck_z_at(36.2) + 0.55), (0.75, 36.2, deck_z_at(36.2) + 0.55), 0.34, 0.34, segs=10)
    # Breakwater ahead of A-gun
    for s in (-1.0, 1.0):
        add_box(bm_hull, (s * 1.45, 34.4, deck_z_at(34.4) + 0.42), (3.10, 0.22, 0.85), (0.0, 0.0, -s * 0.40))

    new_mesh_obj("PropellersBronze", bm_bronze, mats["Bronze"], smooth=True)
    new_mesh_obj("UnderwaterAndAnchors", bm_gun, mats["Gunmetal"], smooth=True)
    new_mesh_obj("RudderAndBreakwater", bm_hull, mats["HullUpperGrey"], smooth=False)


def add_4in_mount(bm_shield: bmesh.types.BMesh, bm_gun: bmesh.types.BMesh,
                  center: tuple[float, float, float], yaw: float = 0.0,
                  elev: float = 0.14) -> None:
    """QF 4-inch (102 mm) Mk V single shielded naval gun."""
    cx, cy, cz = center
    rot = Matrix.Translation((cx, cy, cz)) @ Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4()

    def local_box(pos, sz, r=(0.0, 0.0, 0.0)):
        xf = rot @ Matrix.Translation(pos) @ Euler(r, "XYZ").to_matrix().to_4x4()
        xf = xf @ Matrix.Diagonal((sz[0], sz[1], sz[2], 1.0))
        bmesh.ops.create_cube(bm_shield, size=1.0, matrix=xf)

    def local_cyl(bm, p0, p1, r0, r1, segs=10):
        v0 = rot @ Vector(p0)
        v1 = rot @ Vector(p1)
        add_cyl(bm, tuple(v0), tuple(v1), r0, r1, segs=segs)

    # Pedestal ring
    local_cyl(bm_gun, (0.0, 0.0, 0.0), (0.0, 0.0, 0.92), 0.72, 0.62, segs=10)
    # Angled open-back gun shield
    local_box((0.0, 0.88, 1.38), (1.72, 0.16, 1.28), (-0.24, 0.0, 0.0))
    local_box((0.0, 0.56, 1.98), (1.72, 0.76, 0.12), (-0.08, 0.0, 0.0))
    for s in (-1.0, 1.0):
        local_box((s * 0.86, 0.28, 1.36), (0.14, 1.18, 1.26))
    # Cradle + tapered 4.57 m barrel
    p_breech = (0.0, -0.45, 1.28)
    dy_tip = math.cos(elev) * 4.57
    dz_tip = math.sin(elev) * 4.57
    local_cyl(bm_gun, p_breech, (0.0, 1.35, 1.28 + 1.80 * math.sin(elev)), 0.19, 0.14, segs=10)
    local_cyl(bm_gun, (0.0, 1.35, 1.28 + 1.80 * math.sin(elev)),
              (0.0, -0.45 + dy_tip, 1.28 + dz_tip), 0.13, 0.085, segs=10)
    # Recoil recuperator cylinder above barrel
    local_cyl(bm_gun, (0.0, 0.05, 1.54), (0.0, 1.45, 1.54 + 1.40 * math.sin(elev)), 0.10, 0.085, segs=8)


def add_triple_torpedo_tubes(bm_hull: bmesh.types.BMesh, bm_gun: bmesh.types.BMesh,
                             y_center: float, z_deck: float, yaw: float = 0.0) -> None:
    """21-inch triple torpedo tube launcher mount."""
    rot = Matrix.Translation((0.0, y_center, z_deck)) @ Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4()
    add_cyl(bm_gun, (0.0, y_center, z_deck), (0.0, y_center, z_deck + 0.65), 1.42, 1.32, segs=12)
    for tx in (-0.72, 0.0, 0.72):
        p0 = rot @ Vector((tx, -3.20, 1.05))
        p1 = rot @ Vector((tx, 3.20, 1.05))
        add_cyl(bm_hull, tuple(p0), tuple(p1), 0.31, 0.31, segs=10)
        # Tube cap ring
        p_cap = rot @ Vector((tx, 3.32, 1.05))
        add_cyl(bm_gun, tuple(p1), tuple(p_cap), 0.33, 0.28, segs=10)
    # Operator control cab offset to one side
    cab_xf = rot @ Matrix.Translation((1.18, -0.35, 1.35)) @ Matrix.Diagonal((0.68, 1.45, 1.15, 1.0))
    bmesh.ops.create_cube(bm_hull, size=1.0, matrix=cab_xf)


def build_superstructure_and_armaments(mats: dict[str, bpy.types.Material]) -> None:
    bm_super = bmesh.new()
    bm_light = bmesh.new()
    bm_dark = bmesh.new()
    bm_gun = bmesh.new()
    bm_glass = bmesh.new()
    bm_canvas = bmesh.new()
    bm_mast = bmesh.new()
    bm_white = bmesh.new()
    bm_dc = bmesh.new()

    # Forward deckhouse supporting B-gun (superfiring)
    add_box(bm_super, (0.0, 21.0, FCASTLE_FB + 1.15), (4.60, 7.60, 2.30))
    add_box(bm_dark, (0.0, 21.0, FCASTLE_FB + 2.32), (4.68, 7.70, 0.12))

    # Tiered Admiralty V-class bridge block (wheelhouse + open compass platform + wings)
    add_box(bm_super, (0.0, 14.8, FCASTLE_FB + 1.85), (5.40, 6.20, 3.70))
    add_box(bm_light, (0.0, 15.2, FCASTLE_FB + 4.45), (5.65, 5.20, 1.95))
    # Bridge wings extending out to beam edge
    add_box(bm_light, (0.0, 15.6, FCASTLE_FB + 4.95), (8.90, 2.55, 0.45))
    # Canvas dodgers wrapping open compass platform
    add_box(bm_canvas, (0.0, 17.85, FCASTLE_FB + 5.75), (6.00, 0.18, 1.10))
    for s in (-1.0, 1.0):
        add_box(bm_canvas, (s * 4.40, 15.6, FCASTLE_FB + 5.65), (0.18, 2.55, 1.05))
        add_box(bm_canvas, (s * 3.75, 16.85, FCASTLE_FB + 5.65), (1.35, 0.18, 1.05))
    # Glazed bridge windows strip
    add_box(bm_glass, (0.0, 17.82, FCASTLE_FB + 4.82), (4.10, 0.12, 0.62))
    for s in (-1.0, 1.0):
        add_box(bm_glass, (s * 2.83, 16.25, FCASTLE_FB + 4.82), (0.10, 2.25, 0.62))

    # Director control tower & 12-ft rangefinder bar atop bridge
    add_box(bm_light, (0.0, 14.9, FCASTLE_FB + 6.45), (1.85, 1.95, 1.65))
    add_cyl(bm_gun, (-1.95, 15.0, FCASTLE_FB + 7.45), (1.95, 15.0, FCASTLE_FB + 7.45), 0.22, 0.22, segs=10)
    add_box(bm_light, (0.0, 15.0, FCASTLE_FB + 7.45), (1.40, 0.85, 0.68))

    # Tripod foremast grounded solidly inside bridge/casing deckhouse (zero floating legs!)
    add_cyl(bm_mast, (0.0, 12.1, WAIST_FB + 0.5), (0.0, 10.6, 21.8), 0.28, 0.10, segs=10)
    for s in (-1.0, 1.0):
        add_cyl(bm_mast, (s * 1.85, 8.8, WAIST_FB + 1.65), (0.0, 11.1, 16.4), 0.17, 0.12, segs=8)
    # Wireless aerial stays connecting foremast yardarm to mainmast and bow jackstaff
    add_cyl(bm_mast, (0.0, 10.85, 19.0), (0.0, -29.4, 13.6), 0.035, 0.035, segs=5)
    add_cyl(bm_mast, (-2.1, 10.85, 19.0), (-2.1, -29.4, 12.6), 0.025, 0.025, segs=5)
    add_cyl(bm_mast, (2.1, 10.85, 19.0), (2.1, -29.4, 12.6), 0.025, 0.025, segs=5)
    add_cyl(bm_mast, (0.0, 11.1, 16.5), (0.0, 46.8, deck_z_at(46.8) + 2.2), 0.03, 0.03, segs=5)
    # Bow jackstaff & stern ensign staff
    add_cyl(bm_mast, (0.0, 46.8, deck_z_at(46.8)), (0.0, 47.0, deck_z_at(46.8) + 2.6), 0.06, 0.04, segs=6)
    add_cyl(bm_mast, (0.0, -46.8, deck_z_at(-46.8)), (0.0, -47.2, deck_z_at(-46.8) + 3.2), 0.06, 0.04, segs=6)
    # Crow's nest / lookout platform & RDF lantern
    add_cyl(bm_mast, (0.0, 11.18, 15.8), (0.0, 11.18, 16.8), 0.95, 1.02, segs=12)
    add_cyl(bm_mast, (0.0, 11.10, 17.5), (0.0, 11.10, 18.2), 0.55, 0.55, segs=10)
    # Fore yardarm & radar aerial frame
    add_cyl(bm_mast, (-4.10, 10.85, 19.0), (4.10, 10.85, 19.0), 0.08, 0.06, segs=8)
    add_cyl(bm_mast, (-1.85, 10.65, 21.2), (1.85, 10.65, 21.2), 0.06, 0.06, segs=6)
    add_box(bm_mast, (0.0, 10.65, 21.2), (2.20, 0.14, 0.85))
    # Gaff angled aft
    add_cyl(bm_mast, (0.0, 11.1, 16.5), (0.0, 7.6, 19.3), 0.07, 0.04, segs=6)

    # Casing deckhouse between funnels
    add_box(bm_super, (0.0, 0.8, WAIST_FB + 0.90), (4.85, 18.5, 1.80))
    add_box(bm_dark, (0.0, 0.8, WAIST_FB + 1.84), (4.95, 18.6, 0.12))

    # TWO signature raked oval Admiralty funnels (taller fore funnel, shorter aft funnel)
    add_oval_prism(bm_super, (0.0, 6.2), WAIST_FB + 1.8, 11.4, 1.48, 2.35, rake_dy=-1.20)
    add_oval_prism(bm_dark, (0.0, 5.0), 11.4, 12.6, 1.50, 2.38, rake_dy=-0.16)
    add_oval_prism(bm_super, (0.0, -4.4), WAIST_FB + 1.8, 9.8, 1.28, 2.05, rake_dy=-1.02)
    add_oval_prism(bm_dark, (0.0, -5.42), 9.8, 10.9, 1.30, 2.08, rake_dy=-0.14)
    # Funnel steam pipes
    add_cyl(bm_gun, (0.0, 8.72, WAIST_FB + 2.0), (0.0, 7.60, 11.2), 0.14, 0.13, segs=8)
    add_cyl(bm_gun, (0.0, -2.20, WAIST_FB + 2.0), (0.0, -3.15, 9.6), 0.12, 0.11, segs=8)

    # Midships searchlight platform & 2-pdr pom-pom AA mount between funnels
    add_cyl(bm_light, (0.0, 0.4, WAIST_FB + 1.8), (0.0, 0.4, WAIST_FB + 3.4), 1.75, 1.85, segs=12)
    add_cyl(bm_gun, (0.0, 0.4, WAIST_FB + 3.4), (0.0, 0.4, WAIST_FB + 4.35), 0.65, 0.55, segs=10)
    add_cyl(bm_gun, (-0.30, 0.4, WAIST_FB + 4.35), (-0.30, 1.65, WAIST_FB + 4.85), 0.08, 0.06, segs=8)
    add_cyl(bm_gun, (0.30, 0.4, WAIST_FB + 4.35), (0.30, 1.65, WAIST_FB + 4.85), 0.08, 0.06, segs=8)
    # 44-inch searchlight drum
    add_cyl(bm_super, (0.0, 0.2, WAIST_FB + 4.0), (0.0, 1.25, WAIST_FB + 4.0), 0.56, 0.56, segs=12)

    # Ship's boats (27 ft whaler port, 14 ft dinghy/motor boat stbd) on curved davits
    for s, blen, bw in ((-1.0, 8.2, 1.85), (1.0, 6.4, 1.65)):
        bx = s * 3.55
        by = 1.6
        bz = WAIST_FB + 2.45
        add_oval_prism(bm_white, (bx, by), bz - 0.55, bz + 0.15, bw * 0.48, blen * 0.5, segs=14)
        add_box(bm_dark, (bx, by, bz + 0.16), (bw * 0.72, blen * 0.76, 0.10))
        for dy in (-blen * 0.36, blen * 0.36):
            add_cyl(bm_mast, (s * 4.25, by + dy, WAIST_FB), (s * 3.75, by + dy, bz + 1.05), 0.08, 0.06, segs=6)
    # Carley life rafts flanking bridge & aft casing
    for s in (-1.0, 1.0):
        add_box(bm_canvas, (s * 3.15, 11.4, FCASTLE_FB + 0.45), (0.42, 2.25, 1.35))
        add_box(bm_canvas, (s * 2.55, -21.5, WAIST_FB + 1.15), (0.40, 2.05, 1.25))

    # Port & starboard 20 mm Oerlikon AA pedestals on bridge wings
    for s in (-1.0, 1.0):
        add_cyl(bm_gun, (s * 3.90, 15.2, FCASTLE_FB + 5.15), (s * 3.90, 15.2, FCASTLE_FB + 6.10), 0.24, 0.16, segs=8)
        add_cyl(bm_gun, (s * 3.90, 15.2, FCASTLE_FB + 6.15), (s * 3.90, 16.5, FCASTLE_FB + 6.65), 0.055, 0.04, segs=6)

    # 2x triple 21-inch torpedo tube mounts amidships
    add_triple_torpedo_tubes(bm_light, bm_gun, -10.5, WAIST_FB, yaw=0.0)
    add_triple_torpedo_tubes(bm_light, bm_gun, -17.8, WAIST_FB, yaw=math.pi)

    # Aft deckhouse supporting X-gun + emergency steering + pole mainmast
    add_box(bm_super, (0.0, -24.5, WAIST_FB + 0.95), (4.65, 8.80, 1.90))
    add_box(bm_dark, (0.0, -24.5, WAIST_FB + 1.92), (4.75, 8.90, 0.12))
    add_cyl(bm_mast, (0.0, -28.8, WAIST_FB + 1.85), (0.0, -29.8, 15.2), 0.22, 0.08, segs=8)
    add_cyl(bm_mast, (-2.60, -29.4, 12.6), (2.60, -29.4, 12.6), 0.06, 0.05, segs=6)

    # 4x QF 4-inch (102 mm) Mk V single shielded mounts (A, B, X, Y)
    add_4in_mount(bm_light, bm_gun, (0.0, 30.8, deck_z_at(30.8)), yaw=0.0, elev=0.12)
    add_4in_mount(bm_light, bm_gun, (0.0, 21.8, FCASTLE_FB + 2.38), yaw=0.0, elev=0.14)
    add_4in_mount(bm_light, bm_gun, (0.0, -22.8, WAIST_FB + 1.98), yaw=math.pi, elev=0.14)
    add_4in_mount(bm_light, bm_gun, (0.0, -34.5, deck_z_at(-34.5)), yaw=math.pi, elev=0.12)

    # Stern ASW depth-charge racks & port/starboard throwers
    z_stern = deck_z_at(-43.0)
    for s in (-1.0, 1.0):
        add_box(bm_gun, (s * 1.45, -43.5, z_stern + 0.42), (0.85, 5.20, 0.25))
        for k in range(5):
            dy = -41.4 - k * 1.02
            add_cyl(bm_dc, (s * 1.45 - 0.36, dy, z_stern + 0.85),
                    (s * 1.45 + 0.36, dy, z_stern + 0.85), 0.26, 0.26, segs=10)
        # Depth charge thrower mortar flanking Y gun
        add_cyl(bm_gun, (s * 2.85, -36.5, deck_z_at(-36.5) + 0.15),
                (s * 3.35, -36.5, deck_z_at(-36.5) + 1.15), 0.28, 0.24, segs=8)

    new_mesh_obj("SuperstructureGrey", bm_super, mats["HullUpperGrey"], smooth=False)
    new_mesh_obj("SuperstructureLight", bm_light, mats["SuperLight"], smooth=False)
    new_mesh_obj("FunnelCapsAndDecks", bm_dark, mats["FunnelCap"], smooth=False)
    new_mesh_obj("NavalWeaponsGunmetal", bm_gun, mats["Gunmetal"], smooth=True)
    new_mesh_obj("BridgeWindows", bm_glass, mats["BridgeGlass"], smooth=False)
    new_mesh_obj("BridgeDodgersAndRafts", bm_canvas, mats["Canvas"], smooth=False)
    new_mesh_obj("MastsAndDavits", bm_mast, mats["MastSteel"], smooth=True)
    new_mesh_obj("ShipsBoats", bm_white, mats["BoatWhite"], smooth=True)
    new_mesh_obj("DepthCharges", bm_dc, mats["DepthCharge"], smooth=True)


def main() -> None:
    reset_scene()
    mats = make_materials()
    build_hull(mats)
    build_propulsion_and_anchors(mats)
    build_superstructure_and_armaments(mats)

    total_tris = 0
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"[build_destroyer_v_class] authored Admiralty V-class Destroyer: {total_tris} triangles")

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
