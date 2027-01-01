"""Upgrade all 5 Wave 1 WW1 fighters with hero 3D weapons, selectable sights & flyscreens (Spec 0188).

Protected project-original Blender pipeline script (ADR-0015). All rights reserved — never
label CC BY.

Operates cleanly on each shipped `art/aircraft/<id>/<id>.blend`, preserving 100% of the
painted 4K `airframe` meshes, UVs, AO/ORM/normal maps, spinning rotary engines, hinged
control surfaces, and undercarriage while:
  1. Stripping low-poly donor gun meshes, donor mounts, donor opaque Aldis tubes, Nieuport's
     empty donor overwing rail, and clipping 3-panel brass box windscreens.
  2. Installing hero procedural ADR-0015 3D weapons from `ww1_weapons_kit.py`:
     - `fokker-dr1` & `albatros-dva`: twin 7.92 mm lMG 08/15 ("Spandau") with open-slotted
       jackets exposing inner blued barrels, brass feedways/chutes & Stoßpolster pads.
     - `nieuport-17`: toggleable contract nodes `OptionalVickersGun` (fluted Vickers Mk I)
       and `OptionalLewisFoster` (overwing .303 Lewis Mk II + 97-rd pan + curved Foster rail).
     - `sopwith-triplane`: fluted .303 Vickers Mk I + Hazelton booster + C.C. hydraulic gear.
     - `sopwith-camel`: twin Class C 3x8 louvred Vickers Mk I + Hazelton + C.C. gear +
       sculpted varnished mahogany humped breech fairing & stitched leather cockpit lip.
  3. Installing harmonized selectable 3D gunsight contract nodes (`SightOpticalTube`,
     `SightIronRing`, `SightIronBackup`, `SightIronMinimal`) aligned to exact pilot eye Z.
  4. Installing sleek low non-clipping WW1 mica/Triplex flyscreens (`Canopy` + slim frames).
  5. Saving the updated `.blend` and exporting `<id>_lod0.glb`.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/upgrade_ww1_weapons_and_sights.py
"""

from __future__ import annotations

import argparse
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_common import collection_objects, export_glb, join_meshes  # noqa: E402
from ww1_weapons_kit import (  # noqa: E402
    build_camel_mahogany_hump,
    build_iron_minimal_sight,
    build_iron_ring_sight,
    build_lewis_foster,
    build_lmg0815,
    build_optical_tube_sight,
    build_vickers_aero,
    build_ww1_flyscreen_exterior,
    ensure_ww1_weapon_materials,
)

# Single-source harmonized coordinates (Blender frame: +X stbd, +Y nose, +Z up, metres)
# MUST stay synced with `build_<id>_cockpit.py` and `art/aircraft/<id>/cockpit_geometry.toml`!
WW1_UPGRADE_SPECS: dict[str, dict] = {
    "fokker-dr1": {
        "eye_z": 0.720,
        "deck_z": 0.520,
        "guns": ("lmg0815_twin", ((-0.135, 0.702, 0.603, -1.0), (+0.135, 0.702, 0.603, +1.0))),
        "optical": ("oigee-1x", -0.315, -0.050),
        "iron": ("kreiskorn", -0.320, 0.520, +0.054),
        "ws": (0.545, 0.702, 0.114, 0.102, -0.382, -0.452, 0.205, 0.180, -0.500, -0.555),
    },
    "albatros-dva": {
        "eye_z": 0.775,
        "deck_z": 0.635,
        "guns": ("lmg0815_twin", ((-0.115, 0.653, 0.718, -1.0), (+0.115, 0.653, 0.718, +1.0))),
        "optical": ("oigee-1x", -0.365, -0.100),
        "iron": ("kreiskorn", -0.370, 0.500, +0.052),
        "ws": (0.630, 0.758, 0.116, 0.104, -0.435, -0.505, 0.208, 0.184, -0.555, -0.610),
    },
    "nieuport-17": {
        "eye_z": 0.715,
        "deck_z": 0.515,
        "guns": ("nieuport_optional", (0.000, 1.064, 0.595)),
        "lewis": (1.120, 1.240, 0.922),  # y_muzzle, z_bore (clears R=1.187m prop + 53 mm!), z_wing_top
        "optical": ("chretien-1x", 0.025, 0.253),
        "iron": ("ring-bead", 0.020, 0.860, +0.052),
        "ws": (0.535, 0.695, 0.110, 0.098, -0.040, -0.110, 0.198, 0.175, -0.165, -0.220),
    },
    "sopwith-triplane": {
        "eye_z": 0.675,
        "deck_z": 0.500,
        "guns": ("vickers_single", (0.000, 0.936, 0.586)),
        "optical": ("aldis-1x", -0.135, 0.425),
        "iron": ("ring-bead", -0.115, 0.760, +0.062),
        "ws": (0.505, 0.646, 0.114, 0.102, -0.160, -0.230, 0.204, 0.180, -0.270, -0.325),
    },
    "sopwith-camel": {
        "eye_z": 0.770,
        "deck_z": 0.555,
        "guns": ("vickers_camel_twin", ((-0.150, 1.032, 0.630), (+0.150, 1.032, 0.630))),
        "hump": (0.340, -0.042, 0.575, 0.150, 0.630),  # y_front, y_rear, z_deck, gun_x_abs, z_bore
        "optical": ("aldis-1x", -0.065, 0.535),
        "iron": ("ring-bead", -0.045, 0.850, +0.062),
        "ws": (0.600, 0.740, 0.116, 0.104, -0.072, -0.145, 0.208, 0.184, -0.185, -0.240),
    },
}

MANAGED_CONTRACT_NODES = (
    "OptionalVickersGun",
    "OptionalLewisFoster",
    "SightOpticalTube",
    "SightIronRing",
    "SightIronBackup",
    "SightIronMinimal",
)


def _strip_components(
    obj: bpy.types.Object,
    predicate,
) -> int:
    """Delete connected-component mesh islands whose `(mat_name, lo, hi, n_faces)` matches predicate."""
    mats = [m.name if m else "" for m in obj.data.materials]
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    mw = obj.matrix_world
    bm.faces.ensure_lookup_table()
    visited: set[int] = set()
    to_delete: list[bmesh.types.BMFace] = []
    removed_islands = 0

    for f0 in bm.faces:
        if f0.index in visited:
            continue
        mn = mats[f0.material_index] if f0.material_index < len(mats) else ""
        stack = [f0]
        visited.add(f0.index)
        comp: list[bmesh.types.BMFace] = []
        while stack:
            f = stack.pop()
            comp.append(f)
            for e in f.edges:
                for lf in e.link_faces:
                    if lf.index not in visited:
                        lmn = mats[lf.material_index] if lf.material_index < len(mats) else ""
                        if lmn == mn:
                            visited.add(lf.index)
                            stack.append(lf)

        pts = [mw @ v.co for f in comp for v in f.verts]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        if predicate(mn, lo, hi, len(comp)):
            to_delete.extend(comp)
            removed_islands += 1

    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="FACES")
        orphan = [v for v in bm.verts if not v.link_faces]
        if orphan:
            bmesh.ops.delete(bm, geom=orphan, context="VERTS")
        bm.to_mesh(obj.data)
        obj.data.update()
    bm.free()
    return removed_islands


def upgrade_aircraft(aircraft_id: str, root: str) -> None:
    spec = WW1_UPGRADE_SPECS[aircraft_id]
    blend_path = os.path.join(root, "art", "aircraft", aircraft_id, f"{aircraft_id}.blend")
    glb_path = os.path.join(root, "game", "assets", "aircraft", aircraft_id, "model", f"{aircraft_id}_lod0.glb")

    bpy.ops.wm.open_mainfile(filepath=blend_path)
    exterior = bpy.data.collections.get("Exterior")
    cockpit = bpy.data.collections.get("Cockpit")
    assert exterior is not None, f"{aircraft_id}: missing Exterior collection"

    # Remove any previous Spec 0188 managed nodes (idempotent re-runs!)
    for node_name in MANAGED_CONTRACT_NODES:
        old = bpy.data.objects.get(node_name)
        if old is not None:
            bpy.data.objects.remove(old, do_unlink=True)

    mats = ensure_ww1_weapon_materials()

    # 1. Strip low-poly donor guns, mounts, donor empty Foster rail, and old windscreen frames
    ext_hw = bpy.data.objects["ExteriorHardware"]
    legacy = bpy.data.objects["CanopyFrameLegacy"]

    def hw_strip_pred(mn: str, lo: Vector, hi: Vector, _nf: int) -> bool:
        if mn in ("gun_metal", "gun_blued_steel", "gun_worn_steel", "gun_brass", "gun_copper", "gun_optics_black"):
            return True
        if aircraft_id == "fokker-dr1" and mn == "dark_metal" and hi.y < 0.85 and hi.z > 0.48:
            return True
        if aircraft_id == "albatros-dva" and mn == "dark_metal" and hi.z >= 0.670:
            return True
        if aircraft_id == "nieuport-17":
            # Strip donor empty Foster rail + upper-wing transverse crossbar
            if mn == "rigging_wire" and hi.z > 0.875 and max(abs(lo.x), abs(hi.x)) < 0.25:
                return True
            if hi.z > 0.94 and lo.z > 0.94 and max(abs(lo.x), abs(hi.x)) < 0.36 and lo.y > 0.0 and hi.y < 1.1:
                return True
            # Strip donor Vickers cowl pedestals & pushrod so Lewis-only cowling is 100% clean
            if lo.z >= 0.500 and hi.z <= 0.585 and max(abs(lo.x), abs(hi.x)) <= 0.065 and lo.y >= 0.01 and hi.y <= 0.72:
                return True
        return False

    def legacy_strip_pred(mn: str, _lo: Vector, hi: Vector, _nf: int) -> bool:
        # Remove old brass box windscreen frames (keep leather coaming + exterior cockpit tub)
        if mn in ("brass_frame", "brass_radiator", "windscreen_brass_dark"):
            return True
        # Strip donor solid-capped opaque Aldis tubes routed into CanopyFrameLegacy on Camel & Triplane
        if aircraft_id == "sopwith-triplane" and mn == "cockpit_dark" and hi.z > 0.56:
            return True
        if aircraft_id == "sopwith-camel" and mn == "cockpit_dark" and hi.z > 0.64:
            return True
        return False

    n_hw = _strip_components(ext_hw, hw_strip_pred)
    n_leg = _strip_components(legacy, legacy_strip_pred)
    print(f"[{aircraft_id}] Stripped {n_hw} donor weapon/rail islands and {n_leg} old windscreen/Aldis islands")

    # 2. Build new sleek non-clipping WW1 flyscreen (`Canopy` + slim oxidized-brass frames in `CanopyFrameLegacy`)
    old_canopy = bpy.data.objects.get("Canopy")
    if old_canopy is not None:
        bpy.data.objects.remove(old_canopy, do_unlink=True)

    ws_glass, ws_frames = build_ww1_flyscreen_exterior(exterior, mats, *spec["ws"])
    assert ws_glass.name == "Canopy"
    # Merge slim windscreen frames cleanly back into CanopyFrameLegacy
    legacy = join_meshes("CanopyFrameLegacy", [legacy, *ws_frames], exterior)

    # 3. Build hero 3D procedural weapons!
    gun_kind, gun_data = spec["guns"]
    hw_additions: list[bpy.types.Object] = []

    if gun_kind == "lmg0815_twin":
        for idx, (gx, gy, gz, sgn) in enumerate(gun_data):
            hw_additions.append(
                build_lmg0815(exterior, mats, gx, gy, gz, spec["deck_z"], side_sign=sgn, name=f"Spandau_{idx}")
            )
    elif gun_kind == "vickers_single":
        gx, gy, gz = gun_data
        hw_additions.append(
            build_vickers_aero(exterior, mats, gx, gy, gz, spec["deck_z"], variant="fluted", hazelton=True, cc_gear=True, name="VickersSingle")
        )
    elif gun_kind == "vickers_camel_twin":
        for idx, (gx, gy, gz) in enumerate(gun_data):
            hw_additions.append(
                build_vickers_aero(exterior, mats, gx, gy, gz, spec["deck_z"], variant="louvred", hazelton=True, cc_gear=True, name=f"VickersCamel_{idx}")
            )
        hw_additions.append(build_camel_mahogany_hump(exterior, mats, *spec["hump"], name="CamelMahoganyHump"))
    elif gun_kind == "nieuport_optional":
        # Toggleable standalone contract nodes on Nieuport 17 (`HullSkinModel.ContractNodes`)!
        gx, gy, gz = gun_data
        build_vickers_aero(
            exterior, mats, gx, gy, gz, spec["deck_z"],
            variant="fluted", hazelton=False, cc_gear=True, name="OptionalVickersGun",
        )
        ly_muz, lz_bore, lz_wing = spec["lewis"]
        build_lewis_foster(exterior, mats, ly_muz, lz_bore, lz_wing, name="OptionalLewisFoster")

    if hw_additions:
        ext_hw = join_meshes("ExteriorHardware", [ext_hw, *hw_additions], exterior)

    # 4. Build harmonized selectable 3D gunsight contract nodes (exact eye Z alignment!)
    eye_z = spec["eye_z"]
    deck_z = spec["deck_z"]
    opt_style, opt_y0, opt_y1 = spec["optical"]
    iron_style, ir_y0, ir_y1, backup_x = spec["iron"]

    build_optical_tube_sight(exterior, mats, opt_style, opt_y0, opt_y1, eye_z, deck_z, name="SightOpticalTube")
    build_iron_ring_sight(exterior, mats, iron_style, ir_y0, ir_y1, eye_z, deck_z, x_offset=0.0, name="SightIronRing")
    build_iron_ring_sight(exterior, mats, iron_style, ir_y0, ir_y1, eye_z, deck_z, x_offset=backup_x, name="SightIronBackup")
    build_iron_minimal_sight(exterior, mats, ir_y0, ir_y1, eye_z, deck_z, name="SightIronMinimal")

    # 5. Ensure every mesh has unified `UVMap` active & clean transforms
    export_objs = collection_objects(exterior) + (collection_objects(cockpit) if cockpit else [])
    for obj in export_objs:
        if obj.type == "MESH" and obj.data.uv_layers:
            obj.data.uv_layers[0].name = "UVMap"
            obj.data.uv_layers.active = obj.data.uv_layers[0]

    # 6. Save updated `.blend` and export `_lod0.glb`
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    export_glb(glb_path, export_objs)

    total_tris = 0
    for obj in export_objs:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"[{aircraft_id}] Upgraded & exported {glb_path} ({total_tris:,} tris)")


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aircraft", action="append", default=[])
    args = parser.parse_args(argv)

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    selected = args.aircraft or list(WW1_UPGRADE_SPECS.keys())
    for ac in selected:
        upgrade_aircraft(ac, root)


if __name__ == "__main__":
    main()
