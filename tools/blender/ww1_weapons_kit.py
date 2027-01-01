"""Shared procedural 3D WW1 weapons, selectable gunsights, and flyscreen kit (Spec 0188).

Protected project-original Blender builder module (ADR-0015). All rights reserved — never
label CC BY.

Provides museum-grade, millimeter-proportioned procedural 3D assemblies in Blender aircraft
root coordinates (+X starboard, +Y nose, +Z up, metres, origin at CoG):
  - `build_lmg0815`: 7.92 mm Spandau lMG 08/15 (92.5 mm OD open-slotted air-cooled jacket
    exposing inner blued barrel, recoil booster cone, stepped Maxim receiver, ribbed hinged
    top cover, fusee box, brass feedway + chutes, extended cocking lever, ammo counter,
    stitched cowhide Stoßpolster crash pad).
  - `build_vickers_aero`: .303 / 7.7 mm Vickers Mk I Aero (`fluted` jacket for Nieuport 17
    & Sopwith Triplane; Class C `louvred` 3x8 hood jacket for Sopwith Camel; standard or
    Hazelton funnel booster; chamfered inverted-toggle receiver, fusee box, forged crank
    handle + roller, brass feed block + chutes, C.C. hydraulic trigger motor + copper pipe).
  - `build_camel_mahogany_hump`: sculpted varnished mahogany breech fairing arching over
    twin Camel Vickers receivers with forward jacket collars and stitched leather rear lip.
  - `build_lewis_foster`: .303 Lewis Mk II Aero (stripped radiator barrel, gas cylinder,
    corrugated 97-round double-layer pan drum, clockwork mainspring drum, walnut spade grip,
    Bowden cable, Norman Vane + rear ring) mounted on a curved Foster I-beam overwing rail.
  - `build_optical_tube_sight`: hollow open-ended thin-walled Aldis Mk II/III 1x, Oigee 1x,
    or Chrétien 1x optical tube with internal ultra-matte baffles, sun hood, brow pad & claws.
  - `build_iron_ring_sight`: fine-wire 3D parallax spider Kreiskorn / RFC Ring & Bead sight
    (centreline primary OR laterally offset backup alongside optical tubes).
  - `build_iron_minimal_sight`: uncluttered open V-notch & brass blade iron sight.
  - `build_ww1_flyscreen_exterior`: sleek low non-clipping 3-panel mica/Triplex flyscreen.
"""

from __future__ import annotations

import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_common import (  # noqa: E402
    box,
    cylinder,
    cylinder_between,
    join_meshes,
    material,
    mesh_object,
    tube_from_points,
)


def ensure_ww1_weapon_materials(existing: dict[str, bpy.types.Material] | None = None) -> dict[str, bpy.types.Material]:
    """Create or reuse consistent multi-material PBR slots routed through Spec 0186 shaders."""
    mats = dict(existing or {})

    def _get(name: str, color: tuple[float, float, float], rough: float, metal: float, alpha: float = 1.0):
        m = bpy.data.materials.get(name)
        if m is None:
            m = material(name, color, roughness=rough, metallic=metal, alpha=alpha)
        return m

    mats["blued"] = _get("gun_blued_steel", (0.048, 0.055, 0.066), 0.34, 0.88)
    mats["worn"] = _get("gun_worn_steel", (0.26, 0.27, 0.29), 0.28, 0.92)
    mats["brass"] = _get("gun_brass", (0.54, 0.37, 0.11), 0.28, 0.88)
    mats["copper"] = _get("gun_copper", (0.58, 0.27, 0.11), 0.30, 0.90)
    mats["optics"] = _get("gun_optics_black", (0.024, 0.025, 0.028), 0.36, 0.72)
    mats["baffle"] = _get("dark_metal", (0.008, 0.008, 0.009), 0.92, 0.04)
    mats["leather"] = _get("leather", (0.14, 0.068, 0.036), 0.62, 0.02)
    mats["mahogany"] = _get("varnished_mahogany", (0.24, 0.10, 0.042), 0.32, 0.04)
    mats["ws_frame"] = _get("windscreen_brass_dark", (0.18, 0.14, 0.075), 0.38, 0.78)
    mats["glass"] = _get("glass", (0.76, 0.86, 0.88), 0.06, 0.0, alpha=0.22)
    return mats


def _assign_cubic_uvs(obj: bpy.types.Object) -> None:
    mesh = obj.data
    uv_layer = mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")
    mesh.uv_layers.active = uv_layer
    uv_data = uv_layer.data
    for poly in mesh.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            v = mesh.vertices[mesh.loops[li].vertex_index].co
            uv_data[li].uv = (v.x * 4.0, v.y * 4.0) if (az >= ax and az >= ay) else (
                (v.y * 4.0, v.z * 4.0) if ax >= ay else (v.x * 4.0, v.z * 4.0)
            )


def _hollow_cylinder_y(
    name: str,
    x: float,
    y0: float,
    y1: float,
    z: float,
    r_out: float,
    r_in: float,
    col: bpy.types.Collection,
    mat_out: bpy.types.Material,
    mat_in: bpy.types.Material | None = None,
    segs: int = 24,
) -> bpy.types.Object:
    """Build a genuine open-ended hollow cylindrical tube along +Y with bevelled lips."""
    verts: list[tuple[float, float, float]] = []
    # Rings: 0=outer y0, 1=outer y1, 2=inner y1, 3=inner y0
    for r, yy in ((r_out, y0), (r_out, y1), (r_in, y1), (r_in, y0)):
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((x + r * math.cos(a), yy, z + r * math.sin(a)))

    faces: list[tuple[int, int, int, int]] = []
    face_mats: list[int] = []
    for i in range(segs):
        j = (i + 1) % segs
        # Outer wall (outward normal)
        faces.append((i, j, segs + j, segs + i))
        face_mats.append(0)
        # Front lip at y1 (+Y normal)
        faces.append((segs + i, segs + j, 2 * segs + j, 2 * segs + i))
        face_mats.append(0)
        # Inner wall (inward normal toward centerline)
        faces.append((2 * segs + i, 2 * segs + j, 3 * segs + j, 3 * segs + i))
        face_mats.append(1 if mat_in is not None else 0)
        # Rear lip at y0 (-Y normal)
        faces.append((3 * segs + i, 3 * segs + j, j, i))
        face_mats.append(0)

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat_out)
    if mat_in is not None:
        mesh.materials.append(mat_in)
    for idx, poly in enumerate(mesh.polygons):
        poly.material_index = face_mats[idx]
        poly.use_smooth = True
    mesh.update()

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def _frustum_y(
    name: str,
    x: float,
    y0: float,
    y1: float,
    z: float,
    r0: float,
    r1: float,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
    segs: int = 20,
    hollow_r: float = 0.0,
) -> bpy.types.Object:
    """Build a tapered cone/frustum along +Y, optionally hollow through the bore."""
    if hollow_r > 0.0:
        verts = []
        for r, yy in ((r0, y0), (r1, y1), (hollow_r, y1), (hollow_r, y0)):
            for i in range(segs):
                a = math.tau * i / segs
                verts.append((x + r * math.cos(a), yy, z + r * math.sin(a)))
        faces = []
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((i, j, segs + j, segs + i))
            faces.append((segs + i, segs + j, 2 * segs + j, 2 * segs + i))
            faces.append((2 * segs + i, 2 * segs + j, 3 * segs + j, 3 * segs + i))
            faces.append((3 * segs + i, 3 * segs + j, j, i))
        return mesh_object(name, verts, faces, col, mat, smooth=True, split_angle_deg=38.0)

    verts = []
    for r, yy in ((r0, y0), (r1, y1)):
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((x + r * math.cos(a), yy, z + r * math.sin(a)))
    faces = [(i, (i + 1) % segs, segs + (i + 1) % segs, segs + i) for i in range(segs)]
    faces.append(tuple(range(segs - 1, -1, -1)))
    faces.append(tuple(range(segs, 2 * segs)))
    return mesh_object(name, verts, faces, col, mat, smooth=True, split_angle_deg=38.0)


def _fluted_cylinder_y(
    name: str,
    x: float,
    y0: float,
    y1: float,
    z: float,
    r_base: float,
    flute_amp: float,
    flutes: int,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Build a corrugated/fluted Vickers Mk I jacket along +Y."""
    segs = flutes * 4
    verts = []
    for yy in (y0, y1):
        for i in range(segs):
            a = math.tau * i / segs
            r = r_base + flute_amp * math.cos(flutes * a)
            verts.append((x + r * math.cos(a), yy, z + r * math.sin(a)))
    faces = [(i, (i + 1) % segs, segs + (i + 1) % segs, segs + i) for i in range(segs)]
    faces.append(tuple(range(segs - 1, -1, -1)))
    faces.append(tuple(range(segs, 2 * segs)))
    return mesh_object(name, verts, faces, col, mat, smooth=True, split_angle_deg=44.0)


def _corrugated_drum_z(
    name: str,
    cx: float,
    cy: float,
    z0: float,
    z1: float,
    r_base: float,
    amp: float,
    flutes: int,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Build a vertical corrugated Lewis 97-round double-layer pan magazine."""
    segs = flutes * 3
    verts = []
    for zz in (z0, z1):
        for i in range(segs):
            a = math.tau * i / segs
            r = r_base + amp * math.cos(flutes * a)
            verts.append((cx + r * math.cos(a), cy + r * math.sin(a), zz))
    faces = [(i, (i + 1) % segs, segs + (i + 1) % segs, segs + i) for i in range(segs)]
    faces.append(tuple(range(segs - 1, -1, -1)))
    faces.append(tuple(range(segs, 2 * segs)))
    return mesh_object(name, verts, faces, col, mat, smooth=True, split_angle_deg=44.0)


def _finish_assembly(name: str, parts: list[bpy.types.Object], col: bpy.types.Collection) -> bpy.types.Object:
    obj = join_meshes(name, parts, col)
    _assign_cubic_uvs(obj)
    return obj


# ---------------------------------------------------------------------------
# 1. German 7.92 mm lMG 08/15 ("Spandau")
# ---------------------------------------------------------------------------

def build_lmg0815(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    x: float,
    y_muzzle: float,
    z_bore: float,
    deck_z: float,
    side_sign: float = 1.0,
    name: str = "SpandauGun",
) -> bpy.types.Object:
    """Build a hero 1:1 7.92 mm lMG 08/15 Spandau with open cooling slots & Stoßpolster."""
    parts: list[bpy.types.Object] = []
    r_jac = 0.0445  # ~89-92.5 mm OD air-cooled jacket
    r_jac_in = 0.0395

    # 1. Flared muzzle recoil booster (Rückstoßverstärker) + hollow bore
    y_boost0 = y_muzzle - 0.072
    parts.append(_frustum_y("BoosterCone", x, y_boost0, y_muzzle, z_bore, 0.017, 0.022, col, mats["blued"], segs=18, hollow_r=0.008))
    parts.append(cylinder("BoosterCollar", (x, y_boost0 - 0.010, z_bore), 0.024, 0.022, col, mats["worn"], axis=(0, 1, 0), vertices=16))

    # 2. Inner blued barrel visible straight through the open cooling slots!
    y_jac1 = y_boost0 - 0.012
    y_jac0 = y_jac1 - 0.615
    parts.append(cylinder("InnerBarrel", (x, 0.5 * (y_jac0 + y_muzzle - 0.04), z_bore), 0.0135, (y_muzzle - 0.04) - y_jac0, col, mats["blued"], axis=(0, 1, 0), vertices=14))

    # 3. Slotted air-cooled jacket: solid front/rear collars + 3 reinforcing rings + 8 axial bridge ribs
    y_front_solid = y_jac1 - 0.048
    y_rear_solid = y_jac0 + 0.125
    parts.append(_hollow_cylinder_y("JacketFrontCollar", x, y_front_solid, y_jac1, z_bore, r_jac, r_jac_in, col, mats["blued"], mats["baffle"], segs=22))
    parts.append(_hollow_cylinder_y("JacketRearCollar", x, y_jac0, y_rear_solid, z_bore, r_jac, r_jac_in, col, mats["blued"], mats["baffle"], segs=22))
    # Front end-cap ring closing the jacket nose neatly around the barrel bushing
    parts.append(_hollow_cylinder_y("JacketEndCap", x, y_jac1 - 0.008, y_jac1 + 0.002, z_bore, r_jac, 0.020, col, mats["blued"], None, segs=22))

    # 3 intermediate structural bands dividing the open slots into 4 crisp axial bays
    slot_span = y_front_solid - y_rear_solid
    for k in (1, 2, 3):
        yb = y_rear_solid + slot_span * (k / 4.0)
        parts.append(_hollow_cylinder_y(f"JacketBand{k}", x, yb - 0.010, yb + 0.010, z_bore, r_jac + 0.0012, r_jac_in, col, mats["blued"], mats["baffle"], segs=22))

    # 8 longitudinal jacket ribs leaving 32 true open rectangular cooling slots!
    rib_len = slot_span + 0.016
    rib_yc = 0.5 * (y_rear_solid + y_front_solid)
    for k in range(8):
        ang = math.tau * k / 8.0 + math.pi / 8.0
        rm = 0.5 * (r_jac + r_jac_in)
        rx = x + rm * math.cos(ang)
        rz = z_bore + rm * math.sin(ang)
        parts.append(box(f"JacketRib{k}", (rx, rib_yc, rz), (0.011, rib_len, 0.0055), col, mats["blued"], rotation=(0.0, -ang + math.pi * 0.5, 0.0)))

    # 4. Stepped Maxim receiver + ribbed hinged top cover + latch
    y_rec1 = y_jac0 + 0.006
    y_rec0 = y_rec1 - 0.315
    rec_yc = 0.5 * (y_rec0 + y_rec1)
    rec_len = y_rec1 - y_rec0
    parts.append(box("ReceiverBody", (x, rec_yc, z_bore - 0.010), (0.064, rec_len, 0.104), col, mats["blued"]))
    # Stepped lower breech block
    parts.append(box("ReceiverLower", (x, rec_yc + 0.025, z_bore - 0.068), (0.056, rec_len * 0.78, 0.024), col, mats["blued"]))
    # Ribbed hinged top cover & rear catch
    parts.append(box("TopCover", (x, rec_yc - 0.008, z_bore + 0.047), (0.060, rec_len * 0.90, 0.012), col, mats["blued"]))
    for rx_off in (-0.018, 0.0, 0.018):
        parts.append(box("CoverRib", (x + rx_off, rec_yc - 0.008, z_bore + 0.054), (0.0045, rec_len * 0.80, 0.004), col, mats["worn"]))
    parts.append(box("CoverLatch", (x, y_rec0 + 0.016, z_bore + 0.056), (0.026, 0.022, 0.014), col, mats["worn"]))

    # 5. Fusee spring box (port/outboard) & machined brass feedblock + twin curved chutes
    fusee_sgn = -1.0 if side_sign <= 0 else 1.0
    parts.append(box("FuseeBox", (x - 0.038 * (1.0 if side_sign >= 0 else -1.0), y_rec1 - 0.11, z_bore - 0.006), (0.018, 0.135, 0.048), col, mats["blued"]))
    # Machined brass feedway sitting squarely across forward receiver top
    parts.append(box("BrassFeedblock", (x, y_rec1 - 0.042, z_bore + 0.022), (0.076, 0.058, 0.036), col, mats["brass"]))
    # Twin curved metal ammo feed & link-ejection chutes dropping into cowling deck
    for csgn in (-1.0, 1.0):
        ch_x0 = x + csgn * 0.044
        ch_pts = [
            (ch_x0, y_rec1 - 0.042, z_bore + 0.016),
            (ch_x0 + csgn * 0.016, y_rec1 - 0.042, z_bore - 0.035),
            (ch_x0 + csgn * 0.006, y_rec1 - 0.042, deck_z - 0.015),
        ]
        parts.append(tube_from_points("AmmoChute", ch_pts, 0.013, col, mats["brass"] if csgn > 0 else mats["blued"], resolution=2))

    # 6. Extended Durchladehebel cocking lever (cockpit-facing side) + ammo counter dial
    lever_s = 1.0 if side_sign >= 0 else -1.0
    parts.append(cylinder_between(
        "CockingArm",
        (x + lever_s * 0.034, y_rec0 + 0.105, z_bore + 0.002),
        (x + lever_s * 0.052, y_rec0 - 0.018, z_bore + 0.036),
        0.0065, col, mats["worn"], vertices=10,
    ))
    parts.append(cylinder(
        "CockingKnob",
        (x + lever_s * 0.064, y_rec0 - 0.022, z_bore + 0.038),
        0.010, 0.026, col, mats["worn"], axis=(1, 0, 0), vertices=12,
    ))
    # Brass Schußzähler (rounds remaining counter) dial facing the pilot
    parts.append(cylinder(
        "AmmoCounter",
        (x - lever_s * 0.024, y_rec0 + 0.004, z_bore + 0.032),
        0.015, 0.014, col, mats["brass"], axis=(0, 1, 0), vertices=16,
    ))

    # 7. Stitched cowhide leather Stoßpolster crash pad on the aft receiver backplate!
    parts.append(cylinder("CrashPadBase", (x, y_rec0 - 0.008, z_bore - 0.004), 0.029, 0.014, col, mats["blued"], axis=(0, 1, 0), vertices=16))
    parts.append(cylinder("CrashPadLeather", (x, y_rec0 - 0.030, z_bore - 0.004), 0.031, 0.036, col, mats["leather"], axis=(0, 1, 0), vertices=18))
    # Rounded rear cap on leather crash pad
    parts.append(_frustum_y("CrashPadDome", x, y_rec0 - 0.054, y_rec0 - 0.046, z_bore - 0.004, 0.018, 0.031, col, mats["leather"], segs=18))

    # 8. Front & rear mounting stanchions seating cleanly into cowling deck
    for ys in (y_jac1 - 0.14, y_rec1 - 0.04, y_rec0 + 0.04):
        z_top_m = z_bore - (r_jac * 0.85 if ys > y_rec1 else 0.052)
        if z_top_m > deck_z - 0.01:
            parts.append(box("GunMountFoot", (x, ys, 0.5 * (z_top_m + deck_z - 0.015)), (0.026, 0.024, max(0.020, z_top_m - (deck_z - 0.015))), col, mats["blued"]))

    _ = fusee_sgn
    return _finish_assembly(name, parts, col)


# ---------------------------------------------------------------------------
# 2. Entente .303 / 7.7 mm Vickers Mk I Aero (Fluted & Class C Louvred)
# ---------------------------------------------------------------------------

def build_vickers_aero(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    x: float,
    y_muzzle: float,
    z_bore: float,
    deck_z: float,
    variant: str = "fluted",
    hazelton: bool = True,
    cc_gear: bool = True,
    name: str = "VickersGun",
) -> bpy.types.Object:
    """Build a hero 1:1 Vickers Mk I Aero machine gun (fluted or Class C 3x8 louvred)."""
    parts: list[bpy.types.Object] = []
    r_jac = 0.0425  # ~85 mm OD Vickers aero jacket

    # 1. Muzzle booster (Hazelton funnel or standard Vickers cup) + hollow dark bore
    if hazelton:
        y_b0 = y_muzzle - 0.088
        parts.append(_frustum_y("HazeltonFunnel", x, y_b0 + 0.024, y_muzzle, z_bore, 0.014, 0.023, col, mats["blued"], segs=18, hollow_r=0.008))
        parts.append(cylinder("HazeltonNeck", (x, y_b0 + 0.012, z_bore), 0.020, 0.026, col, mats["worn"], axis=(0, 1, 0), vertices=16))
    else:
        y_b0 = y_muzzle - 0.064
        parts.append(_hollow_cylinder_y("VickersBooster", x, y_b0, y_muzzle, z_bore, 0.018, 0.008, col, mats["blued"], mats["baffle"], segs=18))
        parts.append(cylinder("BoosterNut", (x, y_b0 + 0.010, z_bore), 0.022, 0.016, col, mats["worn"], axis=(0, 1, 0), vertices=14))

    # 2. Air-cooled barrel jacket (625 mm long)
    y_jac1 = y_b0 - 0.004
    y_jac0 = y_jac1 - 0.625
    parts.append(cylinder("VickersFrontCap", (x, y_jac1 - 0.012, z_bore), r_jac + 0.002, 0.024, col, mats["brass"], axis=(0, 1, 0), vertices=22))
    parts.append(cylinder("VickersRearCap", (x, y_jac0 + 0.014, z_bore), r_jac + 0.0025, 0.028, col, mats["brass"], axis=(0, 1, 0), vertices=22))

    if variant == "louvred":
        # Class C Sopwith Camel smooth jacket + 3 axial rings x 8 stamped cooling louvres + forward vent slots
        parts.append(_hollow_cylinder_y("ClassCJacket", x, y_jac0 + 0.026, y_jac1 - 0.022, z_bore, r_jac, r_jac - 0.004, col, mats["blued"], mats["baffle"], segs=24))
        parts.append(cylinder("InnerBarrelV", (x, 0.5 * (y_jac0 + y_jac1), z_bore), 0.013, y_jac1 - y_jac0, col, mats["blued"], axis=(0, 1, 0), vertices=12))
        for ring_t in (0.26, 0.52, 0.78):
            yl = y_jac0 + (y_jac1 - y_jac0) * ring_t
            for k in range(8):
                ang = math.tau * k / 8.0
                lx = x + (r_jac + 0.0035) * math.cos(ang)
                lz = z_bore + (r_jac + 0.0035) * math.sin(ang)
                parts.append(box(
                    f"LouvreHood",
                    (lx, yl, lz),
                    (0.011, 0.052, 0.007),
                    col, mats["blued"],
                    rotation=(0.0, -ang + math.pi * 0.5, 0.0),
                ))
        # Clamp straps around jacket
        for ct in (0.14, 0.65):
            parts.append(cylinder("JacketStrap", (x, y_jac0 + (y_jac1 - y_jac0) * ct, z_bore), r_jac + 0.003, 0.014, col, mats["worn"], axis=(0, 1, 0), vertices=22))
    else:
        # Fluted corrugated Vickers Mk I Aero jacket (Nieuport 17 / Sopwith Triplane)
        parts.append(_fluted_cylinder_y("FlutedJacket", x, y_jac0 + 0.024, y_jac1 - 0.020, z_bore, r_jac - 0.0015, 0.0032, 12, col, mats["blued"]))
        # Steam-plug brass boss on top-front + mid mounting collar
        parts.append(cylinder("SteamBoss", (x, y_jac1 - 0.058, z_bore + r_jac + 0.004), 0.009, 0.014, col, mats["brass"], axis=(0, 0, 1), vertices=12))
        parts.append(cylinder("MidCollar", (x, 0.5 * (y_jac0 + y_jac1), z_bore), r_jac + 0.0035, 0.016, col, mats["worn"], axis=(0, 1, 0), vertices=22))

    # 3. Chamfered inverted-toggle Vickers receiver + hinged top cover
    y_rec1 = y_jac0 + 0.004
    y_rec0 = y_rec1 - 0.340
    rec_yc = 0.5 * (y_rec0 + y_rec1)
    rec_len = y_rec1 - y_rec0
    parts.append(box("VickersReceiver", (x, rec_yc, z_bore - 0.006), (0.062, rec_len, 0.112), col, mats["blued"]))
    # Classic chamfered upper receiver rear deck & hinged lid
    parts.append(box("VickersTopLid", (x, rec_yc + 0.010, z_bore + 0.054), (0.056, rec_len * 0.84, 0.012), col, mats["blued"]))
    parts.append(cylinder("RearLidCatch", (x, y_rec0 + 0.018, z_bore + 0.060), 0.008, 0.024, col, mats["worn"], axis=(1, 0, 0), vertices=10))
    # Rear twin-spade backplate boss (adapted for aircraft firing)
    parts.append(box("VickersBackplate", (x, y_rec0 - 0.008, z_bore - 0.008), (0.058, 0.018, 0.098), col, mats["worn"]))

    # 4. Port fusee spring box, starboard forged crank handle + bright roller, brass feedblock
    parts.append(box("VickersFusee", (x - 0.039, y_rec1 - 0.125, z_bore - 0.008), (0.018, 0.150, 0.044), col, mats["blued"]))
    # Starboard crank handle sweeping up/aft with bright roller
    parts.append(cylinder_between(
        "CrankArm",
        (x + 0.034, y_rec0 + 0.125, z_bore + 0.002),
        (x + 0.056, y_rec0 + 0.048, z_bore + 0.042),
        0.007, col, mats["blued"], vertices=10,
    ))
    parts.append(cylinder("CrankRoller", (x + 0.068, y_rec0 + 0.046, z_bore + 0.044), 0.011, 0.024, col, mats["worn"], axis=(1, 0, 0), vertices=12))
    # Machined brass feedblock & curved belt chutes
    parts.append(box("VickersFeedblock", (x, y_rec1 - 0.045, z_bore + 0.026), (0.078, 0.060, 0.036), col, mats["brass"]))
    for csgn in (-1.0, 1.0):
        ch_x0 = x + csgn * 0.044
        pts = [
            (ch_x0, y_rec1 - 0.045, z_bore + 0.018),
            (ch_x0 + csgn * 0.015, y_rec1 - 0.045, z_bore - 0.036),
            (ch_x0 + csgn * 0.004, y_rec1 - 0.045, deck_z - 0.012),
        ]
        parts.append(tube_from_points("VickersChute", pts, 0.012, col, mats["brass"] if csgn > 0 else mats["blued"], resolution=2))

    # 5. Constantinesco-Colley (C.C.) hydraulic trigger motor + drawn copper pulse pipe
    if cc_gear:
        parts.append(cylinder("CCTriggerMotor", (x + 0.024, y_rec0 + 0.075, z_bore - 0.062), 0.014, 0.076, col, mats["brass"], axis=(0, 1, 0), vertices=14))
        pipe_pts = [
            (x + 0.024, y_rec0 + 0.110, z_bore - 0.062),
            (x + 0.032, y_rec1 - 0.020, z_bore - 0.068),
            (x + 0.026, y_jac0 + 0.20, deck_z + 0.008),
            (x + 0.018, y_jac1 - 0.05, deck_z - 0.012),
        ]
        parts.append(tube_from_points("CCCopperPipe", pipe_pts, 0.0042, col, mats["copper"], resolution=2))

    # 6. Deck mounting brackets
    for ys in (y_jac1 - 0.15, y_rec1 - 0.03, y_rec0 + 0.04):
        z_top_m = z_bore - (r_jac * 0.85 if ys > y_rec1 else 0.056)
        if z_top_m > deck_z - 0.01:
            parts.append(box("VickersMount", (x, ys, 0.5 * (z_top_m + deck_z - 0.015)), (0.026, 0.024, max(0.020, z_top_m - (deck_z - 0.015))), col, mats["blued"]))

    return _finish_assembly(name, parts, col)


# ---------------------------------------------------------------------------
# 3. Sopwith Camel Humped Varnished Mahogany Breech Fairing
# ---------------------------------------------------------------------------

def build_camel_mahogany_hump(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    y_front: float,
    y_rear: float,
    z_deck: float,
    gun_x_abs: float,
    z_bore: float,
    name: str = "CamelMahoganyHump",
) -> bpy.types.Object:
    """Build the iconic Sopwith Camel humped varnished mahogany breech cover & leather lip."""
    parts: list[bpy.types.Object] = []
    # Smooth arched mahogany hump housing enclosing the rear half of both Vickers receivers
    # while leaving a crisp recessed saddle along X=0 for the Aldis 1x optical tube!
    n_y = 6
    n_x = 13
    xs = [(-0.225 + 0.450 * i / (n_x - 1)) for i in range(n_x)]
    ys = [y_rear + (y_front - y_rear) * j / (n_y - 1) for j in range(n_y)]
    verts: list[tuple[float, float, float]] = []
    for j, yy in enumerate(ys):
        ty = j / (n_y - 1)  # 0 at cockpit rear, 1 at forward end near jacket exit
        for xv in xs:
            ax = abs(xv)
            # Twin humps peaking over the twin Vickers receivers (|X| = gun_x_abs), shallow central saddle!
            lobe_l = math.exp(-((xv + gun_x_abs) / 0.088) ** 2)
            lobe_r = math.exp(-((xv - gun_x_abs) / 0.088) ** 2)
            edge_drop = max(0.0, 1.0 - (ax / 0.235) ** 2.6)
            hump_h = (0.048 + 0.082 * max(lobe_l, lobe_r) + 0.030 * math.exp(-(ax / 0.09) ** 2)) * edge_drop
            fore_taper = 1.0 - 0.14 * (ty ** 2)
            zz = z_deck + hump_h * fore_taper
            verts.append((xv, yy, zz))

    faces: list[tuple[int, int, int, int]] = []
    for j in range(n_y - 1):
        for i in range(n_x - 1):
            a = j * n_x + i
            b = a + 1
            c = (j + 1) * n_x + i + 1
            d = (j + 1) * n_x + i
            faces.append((a, b, c, d))

    shell = mesh_object("HumpShell", verts, faces, col, mats["mahogany"], smooth=True, split_angle_deg=44.0)
    # Give mahogany fairing real 8 mm thickness so edges are solid from cockpit & exterior views
    sol = shell.modifiers.new("HumpSolid", "SOLIDIFY")
    sol.thickness = 0.008
    sol.offset = -1.0
    bpy.ops.object.select_all(action="DESELECT")
    shell.select_set(True)
    bpy.context.view_layer.objects.active = shell
    bpy.ops.object.modifier_apply(modifier=sol.name)
    parts.append(shell)

    # Twin forward brass/blued bezel collars where the Vickers Class C jackets emerge from the hump
    for sgn in (-1.0, 1.0):
        parts.append(_hollow_cylinder_y(
            "HumpCollar", sgn * gun_x_abs, y_front - 0.015, y_front + 0.012, z_bore,
            0.050, 0.044, col, mats["brass"], mats["baffle"], segs=20,
        ))

    # Stitched padded brown leather crash lip along the rear cockpit-facing arch of the hump!
    lip_pts = []
    for i in range(n_x):
        vx, vy, vz = verts[i]
        lip_pts.append((vx, vy - 0.005, vz + 0.002))
    parts.append(tube_from_points("HumpLeatherLip", lip_pts, 0.0125, col, mats["leather"], resolution=3))

    return _finish_assembly(name, parts, col)


# ---------------------------------------------------------------------------
# 4. Overwing .303 Lewis Mk II Aero on Curved Foster I-Beam Rail (Nieuport 17)
# ---------------------------------------------------------------------------

def build_lewis_foster(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    y_muzzle: float,
    z_bore: float,
    z_wing_top: float,
    name: str = "OptionalLewisFoster",
) -> bpy.types.Object:
    """Build a complete overwing .303 Lewis Mk II Aero + 97-rd pan drum + curved Foster rail."""
    parts: list[bpy.types.Object] = []

    # 1. Stripped-radiator aero barrel (660 mm) + muzzle collar + underslung gas cylinder tube
    y_rec1 = y_muzzle - 0.595
    y_rec0 = y_rec1 - 0.345
    parts.append(_hollow_cylinder_y("LewisMuzzle", 0.0, y_muzzle - 0.032, y_muzzle, z_bore, 0.016, 0.007, col, mats["blued"], mats["baffle"], segs=16))
    parts.append(cylinder("LewisBarrel", (0.0, 0.5 * (y_rec1 + y_muzzle - 0.02), z_bore), 0.0125, (y_muzzle - 0.02) - y_rec1, col, mats["blued"], axis=(0, 1, 0), vertices=14))
    # Underslung gas piston cylinder + regulator block + barrel clamp
    parts.append(cylinder("LewisGasTube", (0.0, 0.5 * (y_rec1 + y_muzzle - 0.11), z_bore - 0.024), 0.0095, (y_muzzle - 0.11) - y_rec1, col, mats["blued"], axis=(0, 1, 0), vertices=12))
    parts.append(box("LewisGasBlock", (0.0, y_muzzle - 0.115, z_bore - 0.014), (0.022, 0.032, 0.038), col, mats["worn"]))
    parts.append(box("LewisMidClamp", (0.0, y_muzzle - 0.340, z_bore - 0.012), (0.024, 0.018, 0.036), col, mats["blued"]))

    # 2. Lewis receiver, clockwork mainspring drum below breech & walnut spade pistol grip
    rec_yc = 0.5 * (y_rec0 + y_rec1)
    parts.append(box("LewisReceiver", (0.0, rec_yc, z_bore - 0.004), (0.052, y_rec1 - y_rec0, 0.068), col, mats["blued"]))
    # Signature circular clockwork mainspring drum housing hanging under mid-receiver
    parts.append(cylinder("MainspringDrum", (0.0, y_rec1 - 0.105, z_bore - 0.044), 0.034, 0.036, col, mats["blued"], axis=(1, 0, 0), vertices=18))
    parts.append(cylinder("MainspringCap", (0.0, y_rec1 - 0.105, z_bore - 0.044), 0.024, 0.042, col, mats["brass"], axis=(1, 0, 0), vertices=14))
    # Rear spade grip + trigger guard + pull-down handle
    parts.append(box("SpadeGripWood", (0.0, y_rec0 - 0.034, z_bore - 0.052), (0.032, 0.044, 0.092), col, mats["mahogany"], rotation=(-0.28, 0.0, 0.0)))
    parts.append(box("RearButtCap", (0.0, y_rec0 - 0.028, z_bore + 0.002), (0.042, 0.056, 0.044), col, mats["blued"]))
    parts.append(tube_from_points(
        "TriggerGuard",
        [(0.0, y_rec0 + 0.035, z_bore - 0.038), (0.0, y_rec0 + 0.010, z_bore - 0.072), (0.0, y_rec0 - 0.025, z_bore - 0.065)],
        0.0038, col, mats["blued"], resolution=2,
    ))
    # Side charging handle
    parts.append(cylinder("LewisCockingKnob", (0.042, y_rec0 + 0.12, z_bore + 0.004), 0.0085, 0.036, col, mats["worn"], axis=(1, 0, 0), vertices=10))

    # 3. Iconic 97-round double-layer corrugated circular pan magazine (Ø235 mm x 72 mm tall!)
    y_pan = y_rec1 - 0.115
    z_pan0 = z_bore + 0.032
    z_pan1 = z_pan0 + 0.070
    parts.append(_corrugated_drum_z("LewisPan97", 0.0, y_pan, z_pan0, z_pan1, 0.116, 0.0055, 24, col, mats["blued"]))
    parts.append(cylinder("PanTopRim", (0.0, y_pan, z_pan1 - 0.004), 0.110, 0.010, col, mats["worn"], axis=(0, 0, 1), vertices=24))
    parts.append(cylinder("PanSpindle", (0.0, y_pan, z_pan1 + 0.008), 0.024, 0.022, col, mats["brass"], axis=(0, 0, 1), vertices=16))
    parts.append(box("PanLatch", (0.0, y_pan - 0.026, z_pan1 + 0.016), (0.016, 0.034, 0.012), col, mats["worn"]))

    # 4. Norman Vane front sight & rear folding ring sight atop Lewis
    parts.append(cylinder_between("NormanPost", (0.0, y_muzzle - 0.055, z_bore + 0.012), (0.0, y_muzzle - 0.055, z_bore + 0.058), 0.0022, col, mats["brass"], vertices=8))
    parts.append(box("NormanVane", (0.0, y_muzzle - 0.055, z_bore + 0.058), (0.026, 0.004, 0.003), col, mats["brass"]))
    ring_pts = [(0.015 * math.cos(math.tau * k / 18), y_rec0 + 0.025, z_bore + 0.056 + 0.015 * math.sin(math.tau * k / 18)) for k in range(19)]
    parts.append(tube_from_points("LewisRearRing", ring_pts, 0.0018, col, mats["blued"], resolution=2))

    # 5. Curved Foster I-Beam Quadrant Rail + wing-spar pedestal clamps!
    z_rail_top = z_bore - 0.058
    rail_pts: list[tuple[float, float, float]] = []
    # Forward flat-to-gently-arched track over upper wing + rear arc curving down toward cockpit
    for i in range(11):
        t = i / 10.0
        yr = (y_muzzle - 0.24) - t * 1.18  # spans y ≈ +0.88 aft to y ≈ -0.30
        if t < 0.62:
            zr = z_rail_top - 0.028 * (t / 0.62) ** 2
        else:
            u = (t - 0.62) / 0.38
            zr = (z_rail_top - 0.028) - 0.205 * (u ** 1.75)
        rail_pts.append((0.0, yr, zr))

    # I-beam web + upper & lower flanges along the curved Foster track
    parts.append(tube_from_points("FosterWeb", rail_pts, 0.0075, col, mats["blued"], resolution=2))
    parts.append(tube_from_points("FosterTopFlange", [(p[0], p[1], p[2] + 0.012) for p in rail_pts], 0.0055, col, mats["worn"], resolution=2))
    parts.append(tube_from_points("FosterBotFlange", [(p[0], p[1], p[2] - 0.012) for p in rail_pts], 0.0055, col, mats["blued"], resolution=2))

    # Sliding gun carriage cradle & front barrel-support fork connecting gun to Foster rail
    parts.append(box("FosterCarriage", (0.0, rec_yc + 0.02, z_rail_top + 0.016), (0.048, 0.145, 0.036), col, mats["worn"]))
    parts.append(cylinder_between("FosterFrontForkL", (-0.014, y_muzzle - 0.34, z_bore - 0.018), (-0.008, y_muzzle - 0.34, z_rail_top), 0.0055, col, mats["blued"], vertices=8))
    parts.append(cylinder_between("FosterFrontForkR", (0.014, y_muzzle - 0.34, z_bore - 0.018), (0.008, y_muzzle - 0.34, z_rail_top), 0.0055, col, mats["blued"], vertices=8))

    # Front & rear A-frame pedestal struts clamping the Foster rail squarely onto the upper wing spars!
    for y_st, z_st_top, spread_x in ((y_muzzle - 0.30, z_rail_top - 0.010, 0.105), (y_rec1 - 0.20, z_rail_top - 0.024, 0.105)):
        for sgn in (-1.0, 1.0):
            parts.append(cylinder_between(
                "FosterWingLeg",
                (sgn * 0.014, y_st, z_st_top),
                (sgn * spread_x, y_st, z_wing_top - 0.012),
                0.0075, col, mats["blued"], vertices=10,
            ))
            # Wing-top clamping saddle plate
            parts.append(box("FosterWingPad", (sgn * spread_x, y_st, z_wing_top - 0.006), (0.032, 0.044, 0.010), col, mats["worn"]))
        # Cross-brace bar
        parts.append(cylinder_between("FosterCrossbar", (-spread_x * 0.72, y_st, 0.5 * (z_st_top + z_wing_top)), (spread_x * 0.72, y_st, 0.5 * (z_st_top + z_wing_top)), 0.0048, col, mats["blued"], vertices=8))

    # Curved Bowden firing cable clamped cleanly down onto upper-wing rear spar boss
    bowden = [
        (0.0, y_rec0 - 0.018, z_bore - 0.056),
        (-0.045, y_rec0 - 0.024, 0.5 * (z_bore - 0.056 + z_wing_top)),
        (-0.095, y_rec1 - 0.20, z_wing_top - 0.008),
    ]
    parts.append(tube_from_points("LewisBowden", bowden, 0.0032, col, mats["leather"], resolution=2))

    return _finish_assembly(name, parts, col)


# ---------------------------------------------------------------------------
# 5. Selectable 3D WW1 Gunsights (Hollow Optical Tubes & Fine-Wire Iron)
# ---------------------------------------------------------------------------

def build_optical_tube_sight(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    style: str,
    y_rear: float,
    y_front: float,
    z_axis: float,
    deck_z: float,
    name: str = "SightOpticalTube",
) -> bpy.types.Object:
    """Build a genuine HOLLOW open-ended WW1 optical tube sight (Aldis / Oigee / Chrétien).

    Never caps the front or rear apertures: pilot looks directly through the baffled tube
    onto the hero cockpit `ReflectorPane` circular infinity-collimated exit-pupil lens.
    """
    parts: list[bpy.types.Object] = []
    if style == "aldis-1x":
        r_out, r_in = 0.0254, 0.0226  # 50.8 mm OD Aldis Mk II/III
        collar_mat = mats["brass"]
    elif style == "oigee-1x":
        r_out, r_in = 0.0160, 0.0138  # 32.0 mm OD Oigee 1x
        collar_mat = mats["brass"]
    else:  # chretien-1x
        r_out, r_in = 0.0127, 0.0108  # 25.4 mm OD Chrétien 1x
        collar_mat = mats["brass"]

    # Main hollow blackened-brass optical barrel with ultra-matte interior wall
    parts.append(_hollow_cylinder_y("OpticsBarrel", 0.0, y_rear, y_front, z_axis, r_out, r_in, col, mats["optics"], mats["baffle"], segs=24))
    # Forward brass objective bevel collar & flared sun hood
    parts.append(_hollow_cylinder_y("ObjCollar", 0.0, y_front - 0.022, y_front + 0.004, z_axis, r_out + 0.0022, r_in, col, collar_mat, mats["baffle"], segs=24))
    parts.append(_frustum_y("SunHood", 0.0, y_front, y_front + 0.024, z_axis, r_out + 0.001, r_out + 0.0038, col, mats["optics"], segs=24, hollow_r=r_in))
    # Rear brass eyepiece collar + soft rubber/leather brow cup
    parts.append(_hollow_cylinder_y("EyeCollar", 0.0, y_rear - 0.004, y_rear + 0.020, z_axis, r_out + 0.0022, r_in, col, collar_mat, mats["baffle"], segs=24))
    parts.append(_hollow_cylinder_y("BrowCup", 0.0, y_rear - 0.018, y_rear - 0.002, z_axis, r_out + 0.0035, r_in - 0.0004, col, mats["leather"], mats["baffle"], segs=24))

    # 3 subtle internal matte-black anti-glare baffle rings inside the hollow bore
    length = y_front - y_rear
    for t in (0.30, 0.55, 0.78):
        yb = y_rear + length * t
        parts.append(_hollow_cylinder_y(f"Baffle{int(t*100)}", 0.0, yb - 0.003, yb + 0.003, z_axis, r_in + 0.0004, r_in - 0.0014, col, mats["baffle"], mats["baffle"], segs=20))

    # Split-ring brass mounting clamps & vertical/A-frame stanchions anchoring cleanly to deck
    for t in (0.24, 0.78):
        ym = y_rear + length * t
        parts.append(_hollow_cylinder_y("MountRing", 0.0, ym - 0.010, ym + 0.010, z_axis, r_out + 0.0042, r_out - 0.0005, col, collar_mat, None, segs=22))
        z_bot = deck_z - 0.010
        for sgn in (-1.0, 1.0):
            parts.append(cylinder_between(
                "MountLeg",
                (sgn * (r_out * 0.65), ym, z_axis - r_out * 0.85),
                (sgn * (r_out * 1.15 + 0.016), ym, z_bot),
                0.0042, col, mats["blued"], vertices=8,
            ))

    return _finish_assembly(name, parts, col)


def build_iron_ring_sight(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    style: str,
    y_rear: float,
    y_front: float,
    z_axis: float,
    deck_z: float,
    x_offset: float = 0.0,
    name: str = "SightIronRing",
) -> bpy.types.Object:
    """Build a crisp fine-wire 3D parallax Kreiskorn or RFC Ring & Bead spider sight.

    Wire gauge is ~0.9 mm radius so rings look razor-sharp from pilot eye with zero blobbiness.
    """
    parts: list[bpy.types.Object] = []
    r_outer = 0.022 if style == "kreiskorn" else 0.021
    r_inner = r_outer * 0.50
    w_r = 0.00105  # fine 2.1 mm diameter dark wire
    w_hair = 0.00075

    is_front_ring = (style == "kreiskorn")
    y_ring = y_front if is_front_ring else y_rear
    y_bead = y_rear if is_front_ring else y_front

    # Outer & inner concentric spider deflection hoops
    outer_pts = [(x_offset + r_outer * math.cos(math.tau * k / 28), y_ring, z_axis + r_outer * math.sin(math.tau * k / 28)) for k in range(29)]
    inner_pts = [(x_offset + r_inner * math.cos(math.tau * k / 24), y_ring, z_axis + r_inner * math.sin(math.tau * k / 24)) for k in range(25)]
    parts.append(tube_from_points("SpiderOuter", outer_pts, w_r, col, mats["optics"], resolution=2))
    parts.append(tube_from_points("SpiderInner", inner_pts, w_hair, col, mats["optics"], resolution=2))

    # 4 delicate radial crosshair spider wires (leaving central 4 mm eye window crystal-clear!)
    r_clear = 0.0022 if is_front_ring else 0.0030
    for k in range(4):
        ang = math.pi * 0.5 * k
        ca, sa = math.cos(ang), math.sin(ang)
        parts.append(cylinder_between(
            f"SpiderWire{k}",
            (x_offset + r_clear * ca, y_ring, z_axis + r_clear * sa),
            (x_offset + r_outer * ca, y_ring, z_axis + r_outer * sa),
            w_hair, col, mats["optics"], vertices=6,
        ))
    # Tiny central brass pip inside Kreiskorn front spider (or bead at y_bead for Ring & Bead)
    if is_front_ring:
        parts.append(cylinder("KreisCenterPip", (x_offset, y_ring, z_axis), 0.0018, 0.003, col, mats["brass"], axis=(0, 1, 0), vertices=10))
        # Rear V-notch / peep post at y_bead
        parts.append(cylinder_between("RearPeepStem", (x_offset, y_bead, deck_z - 0.010), (x_offset, y_bead, z_axis - 0.0055), 0.0026, col, mats["blued"], vertices=8))
        peep_pts = [(x_offset + 0.0055 * math.cos(math.tau * k / 16), y_bead, z_axis + 0.0055 * math.sin(math.tau * k / 16)) for k in range(17)]
        parts.append(tube_from_points("RearPeepAperture", peep_pts, 0.0012, col, mats["blued"], resolution=2))
    else:
        # Front vertical blade + gleaming brass foresight bead at exact (x_offset, y_bead, z_axis)
        parts.append(cylinder_between("FrontBeadStem", (x_offset, y_bead, deck_z - 0.010), (x_offset, y_bead, z_axis - 0.0025), 0.0024, col, mats["blued"], vertices=8))
        parts.append(cylinder("FrontBrassBead", (x_offset, y_bead, z_axis), 0.0024, 0.0048, col, mats["brass"], axis=(0, 1, 0), vertices=12))

    # Spider ring stanchion & base clamp seating cleanly into deck
    parts.append(cylinder_between("RingStem", (x_offset, y_ring, deck_z - 0.010), (x_offset, y_ring, z_axis - r_outer), 0.0032, col, mats["blued"], vertices=8))
    parts.append(box("RingBasePad", (x_offset, y_ring, deck_z - 0.004), (0.018, 0.022, 0.008), col, mats["brass"]))
    parts.append(box("BeadBasePad", (x_offset, y_bead, deck_z - 0.004), (0.014, 0.018, 0.008), col, mats["brass"]))

    return _finish_assembly(name, parts, col)


def build_iron_minimal_sight(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    y_rear: float,
    y_front: float,
    z_axis: float,
    deck_z: float,
    name: str = "SightIronMinimal",
) -> bpy.types.Object:
    """Build an unobstructed open V-notch & brass blade iron sight."""
    parts: list[bpy.types.Object] = []
    # Rear twin-ear V-notch plate centered just below z_axis so the notch vertex sits at z_axis
    parts.append(cylinder_between("MinRearStem", (0.0, y_rear, deck_z - 0.010), (0.0, y_rear, z_axis - 0.004), 0.0026, col, mats["blued"], vertices=8))
    for sgn in (-1.0, 1.0):
        parts.append(box("MinNotchEar", (sgn * 0.0055, y_rear, z_axis - 0.001), (0.0055, 0.0026, 0.0075), col, mats["blued"], rotation=(0.0, sgn * 0.25, 0.0)))
    # Front slim brass blade tip at exact z_axis
    parts.append(cylinder_between("MinFrontStem", (0.0, y_front, deck_z - 0.010), (0.0, y_front, z_axis - 0.003), 0.0024, col, mats["blued"], vertices=8))
    parts.append(box("MinFrontBlade", (0.0, y_front, z_axis - 0.002), (0.0018, 0.008, 0.009), col, mats["brass"]))
    parts.append(box("MinFrontBase", (0.0, y_front, deck_z - 0.004), (0.014, 0.018, 0.008), col, mats["brass"]))
    return _finish_assembly(name, parts, col)


# ---------------------------------------------------------------------------
# 6. Authentic Low Non-Clipping WW1 Mica/Triplex Flyscreen (Exterior)
# ---------------------------------------------------------------------------

def build_ww1_flyscreen_exterior(
    exterior: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    ws_bot_z: float,
    ws_top_z: float,
    ctr_hw_bot: float,
    ctr_hw_top: float,
    ctr_y_bot: float,
    ctr_y_top: float,
    side_hw_bot: float,
    side_hw_top: float,
    side_y_bot: float,
    side_y_top: float,
) -> tuple[bpy.types.Object, list[bpy.types.Object]]:
    """Build sleek, authentic low WW1 3-panel mica/Triplex flyscreen (zero gun clipping!)."""
    bl = (-side_hw_bot, side_y_bot, ws_bot_z)
    fl = (-ctr_hw_bot, ctr_y_bot, ws_bot_z)
    fr = (ctr_hw_bot, ctr_y_bot, ws_bot_z)
    br = (side_hw_bot, side_y_bot, ws_bot_z)

    tl = (-side_hw_top, side_y_top, ws_top_z)
    ufl = (-ctr_hw_top, ctr_y_top, ws_top_z)
    ufr = (ctr_hw_top, ctr_y_top, ws_top_z)
    tr = (side_hw_top, side_y_top, ws_top_z)

    verts = [bl, fl, fr, br, tl, ufl, ufr, tr]
    faces = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6)]
    glass = mesh_object("Canopy", verts, faces, exterior, mats["glass"], smooth=False)
    bm = bmesh.new()
    bm.from_mesh(glass.data)
    y_ref = side_y_bot - 0.25
    z_ref = ws_bot_z - 0.08
    for f in bm.faces:
        ctr = f.calc_center_median()
        out_hint = Vector((ctr.x, ctr.y - y_ref, ctr.z - z_ref))
        if f.normal.dot(out_hint) < 0.0:
            f.normal_flip()
    bm.to_mesh(glass.data)
    bm.free()
    _assign_cubic_uvs(glass)

    fmat = mats["ws_frame"]
    r_f = 0.0042  # slim dark oxidized brass/enamel U-channel (no bulky golden box!)
    frames: list[bpy.types.Object] = [
        tube_from_points("WS_TopRail", [tl, ufl, ufr, tr], r_f, exterior, fmat, resolution=2),
        tube_from_points("WS_SillRail", [bl, fl, fr, br], r_f * 1.15, exterior, fmat, resolution=2),
        cylinder_between("WS_PostOL", bl, tl, r_f, exterior, fmat, vertices=10),
        cylinder_between("WS_PostIL", fl, ufl, r_f * 0.85, exterior, fmat, vertices=10),
        cylinder_between("WS_PostIR", fr, ufr, r_f * 0.85, exterior, fmat, vertices=10),
        cylinder_between("WS_PostOR", br, tr, r_f, exterior, fmat, vertices=10),
    ]
    return glass, frames
