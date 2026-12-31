"""Build the photoreal Fokker Dr.I Triplane exterior from the CC0 mgg8 base mesh (Spec 0176).

100% original pipeline, spinning 9-cylinder Oberursel Ur.II rotary engine block parented
to `Propeller`, articulated horn-balanced upper ailerons / split elevators / finless
comma rudder, compact open-cockpit aero windscreen, and 4K PBR Jasta 11 crimson skin
(Protected ADR-0015; base airframe geometry adapted from CC0 1.0 Public Domain mesh by
`mgg8` / "airmuseums", Sketchfab `cff6dcbb130d48149f658751637bf83d`, raw SHA-256
`9c9578e93c740447`).

Strips 100% of bundled source materials, textures, UVs, and all 42 floating 3D Iron Cross
and fuselage serial-number polygons BEFORE skinning.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_fokker_dr1.py

Outputs:
    game/assets/aircraft/fokker-dr1/model/fokker-dr1_lod0.glb
    art/aircraft/fokker-dr1/fokker-dr1.blend
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_common import (  # noqa: E402
    attach_occlusion,
    collection_objects,
    export_glb,
    image_material,
    join_meshes,
    material,
    new_collection,
    reset_scene,
    uv_unwrap_all,
)
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    textured_objects,
)
from ww1_builder_common import (  # noqa: E402
    bake_geometry_buffers,
    bisect_y_segment,
    build_legacy_cockpit_fallback,
    build_ww1_windscreen,
    empty,
    ensure_placeholder_png,
    extract_islands,
    fit_control_surface_hinge,
    make_mesh_from_islands,
    parent_keep,
    set_part_tag,
)

AIRCRAFT_ID = "fokker-dr1"
SPAN = 7.19
LENGTH = 5.77

DEFAULT_SOURCE_GLB = os.path.expanduser(
    "~/.cache/iron-skies/ww1-donors/fokker-dr-i_unpacked.glb"
)

# Exact ground-pitch alignment (prop plane 18.03 deg, tailplane 18.01 deg) & CoG shift:
# Thrust axis Z = 0.000 m, nose prop tip Y = +1.477 m, rudder TE Y = -4.293 m (5.770 m),
# upper span +/-3.595 m (7.190 m), main tyres bottom Z = -1.573 m (x = +/-0.835, y = +0.603),
# tail skid bottom Z = -0.213 m (y = -3.45 m -> exact 18.2 deg 3-point stance).
MGG8_PITCH_DEG = 18.0
SHIFT = Vector((0.0, -1.72, -0.8434))
THRUST_Z = 0.0

FUSELAGE_CUT_FRONT_Y = -0.28
FUSELAGE_CUT_REAR_Y = -0.96

# Compact WW1 3-panel triplex aero windscreen (exact match to build_fokker_dr1_cockpit.py!)
WS_BOT_Z = 0.562
WS_TOP_Z = 0.785
WS_CTR_HW_BOT = 0.118
WS_CTR_HW_TOP = 0.106
WS_CTR_Y_BOT = -0.240
WS_CTR_Y_TOP = -0.335
WS_SIDE_HW_BOT = 0.210
WS_SIDE_HW_TOP = 0.186
WS_SIDE_Y_BOT = -0.385
WS_SIDE_Y_TOP = -0.455

DECAL_RGBS = frozenset({(23, 20, 23), (232, 232, 220)})


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=DEFAULT_SOURCE_GLB)
    return parser.parse_args(argv)


def main() -> None:
    args = parse_args()
    fast = os.environ.get("AIRCRAFT_FAST", "0") == "1"

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", AIRCRAFT_ID, "model")
    texture_dir = os.path.join(model_dir, "textures")
    source_dir = os.path.join(root, "art", "aircraft", AIRCRAFT_ID)
    os.makedirs(texture_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    if not os.path.isfile(args.source):
        raise FileNotFoundError(f"Source CC0 GLB not found: {args.source}")

    # 1. Import CC0 mgg8 GLB, extract aligned islands, then completely purge source materials/UVs
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=args.source)
    m_align = (
        Matrix.Translation(SHIFT)
        @ Matrix.Rotation(math.radians(-MGG8_PITCH_DEG), 4, "X")
        @ Matrix.Rotation(math.pi, 4, "Z")
    )

    wing_isls = extract_islands(bpy.data.objects["aileron_L"], m_align, weld_dist=0.0005)
    fuse_raw_isls = extract_islands(bpy.data.objects["fuselage"], m_align, weld_dist=0.0005)
    cowl_isls = extract_islands(bpy.data.objects["cowl_bead_0"], m_align, weld_dist=0.0005)
    prop_isls = extract_islands(bpy.data.objects["prop_blade_0"], m_align, weld_dist=0.0005)
    detail_isls = extract_islands(
        bpy.data.objects["ail_horn_-1"], m_align, weld_dist=0.0005, sample_palette_rgb=True
    )

    reset_scene()

    # 2. Classify fuselage & finless balanced comma rudder
    fuse_isls = [i for i in fuse_raw_isls if i["max"].y > -1.0]
    rudder_isls = [i for i in fuse_raw_isls if i["max"].y <= -1.0]
    assert len(fuse_isls) == 1 and len(rudder_isls) == 1, f"Unexpected Dr.I fuse/rudder: {len(fuse_isls)}/{len(rudder_isls)}"

    # 3. Classify triplane wings, axle sub-wing, tailplane, split elevators & upper ailerons
    w_grp: dict[str, list[dict]] = {
        "upper_wing": [], "mid_wing": [], "lower_wing": [], "axle_wing": [],
        "tailplane": [], "elevator_l": [], "elevator_r": [],
        "aileron_l": [], "aileron_r": [],
    }
    for isl in wing_isls:
        mn, mx, ctr = isl["min"], isl["max"], isl["ctr"]
        if mx.y < -1.5:
            if mn.y < -3.6:
                w_grp["elevator_l" if ctr.x < 0 else "elevator_r"].append(isl)
            else:
                w_grp["tailplane"].append(isl)
        elif mx.z < -0.5:
            w_grp["axle_wing"].append(isl)
        elif mn.z > 1.10:
            if (mx.x - mn.x) > 5.0:
                w_grp["upper_wing"].append(isl)
            else:
                w_grp["aileron_l" if ctr.x < 0 else "aileron_r"].append(isl)
        elif mn.z > 0.25:
            w_grp["mid_wing"].append(isl)
        else:
            w_grp["lower_wing"].append(isl)

    assert len(w_grp["upper_wing"]) == 1 and len(w_grp["mid_wing"]) == 2 and len(w_grp["lower_wing"]) == 1
    assert len(w_grp["aileron_l"]) == 1 and len(w_grp["aileron_r"]) == 1
    assert len(w_grp["elevator_l"]) == 1 and len(w_grp["elevator_r"]) == 1
    assert len(w_grp["tailplane"]) == 1 and len(w_grp["axle_wing"]) == 1

    # 4. Classify all 260 detail islands — strip 100% of floating 3D Iron Crosses & serials!
    stripped_decals = 0
    d_grp: dict[str, list[dict]] = {
        "rotary_cyls": [], "rotary_metal": [], "rotary_copper": [], "rotary_plugs": [],
        "firewall": [], "guns": [], "gun_dark": [],
        "tyre_l": [], "tyre_r": [], "wheel_cover_l": [], "wheel_cover_r": [],
        "wheel_rim_l": [], "wheel_rim_r": [],
        "gear_strut_l": [], "gear_strut_r": [], "tail_skid": [],
        "interplane_struts": [], "cabane_struts": [], "rudder_post": [],
        "wires_horns": [], "wingtip_skids": [],
        "cockpit_coaming": [], "cockpit_tub": [], "cockpit_interior": [],
    }
    for isl in detail_isls:
        rgb = isl["rgb"]
        mn, mx, ctr, nf = isl["min"], isl["max"], isl["ctr"], isl["n_faces"]
        ax = abs(ctr.x)

        if rgb in DECAL_RGBS:
            stripped_decals += 1
            continue

        # Spinning 9-cyl Oberursel Ur.II rotary engine + hub bolts (Y > 0.93, clear of firewall Y=0.917)
        if ctr.y > 0.93 and ax < 0.55 and mn.z > -0.55:
            if rgb == (76, 74, 70):
                d_grp["rotary_cyls"].append(isl)
            elif rgb == (175, 113, 59):
                d_grp["rotary_copper"].append(isl)
            elif rgb == (238, 238, 236):
                d_grp["rotary_plugs"].append(isl)
            else:
                d_grp["rotary_metal"].append(isl)
            continue

        # Static firewall disc behind rotary engine
        if rgb == (16, 14, 12):
            d_grp["firewall"].append(isl)
            continue

        # Main tyres, wheel covers & rims
        if 0.70 < ax < 0.96 and mx.z < -0.80:
            side = "l" if ctr.x < 0 else "r"
            if rgb == (49, 47, 48):
                d_grp[f"tyre_{side}"].append(isl)
            elif rgb == (145, 24, 28):
                d_grp[f"wheel_cover_{side}"].append(isl)
            else:
                d_grp[f"wheel_rim_{side}"].append(isl)
            continue

        # Painted red struts (interplane, cabane, gear V-struts, rudder post)
        if rgb == (142, 25, 28):
            if mx.y < -3.0:
                d_grp["rudder_post"].append(isl)
            elif mx.z < -0.20:
                d_grp["gear_strut_l" if ctr.x < 0 else "gear_strut_r"].append(isl)
            elif ax > 1.8:
                d_grp["interplane_struts"].append(isl)
            else:
                d_grp["cabane_struts"].append(isl)
            continue

        # Wooden tail skid & bamboo wingtip skids
        if rgb == (151, 119, 73) or rgb == (204, 191, 175):
            if mx.y < -2.8:
                d_grp["tail_skid"].append(isl)
            elif ax > 2.2:
                d_grp["wingtip_skids"].append(isl)
            else:
                d_grp["cockpit_interior"].append(isl)
            continue

        # Twin synchronized 7.92 mm lMG 08/15 Spandaus on upper forward nose deck
        if rgb == (43, 45, 44):
            d_grp["guns"].append(isl)
            continue
        if rgb == (14, 21, 19):
            if ctr.z > 0.35 and ctr.y > -0.35:
                d_grp["gun_dark"].append(isl)
            else:
                d_grp["cockpit_interior"].append(isl)
            continue

        # Exterior open-cockpit coaming, tub, seat & framing (hidden in hero cockpit view)
        if rgb == (78, 47, 25) and nf > 1000:
            d_grp["cockpit_coaming"].append(isl)
            continue
        if rgb == (124, 122, 109):
            d_grp["cockpit_tub"].append(isl)
            continue
        if rgb in ((78, 47, 25), (89, 96, 78), (223, 215, 195), (183, 136, 88)) or (
            -1.05 < ctr.y < -0.15 and ax < 0.38 and -0.45 < ctr.z < 0.60
        ):
            d_grp["cockpit_interior"].append(isl)
            continue

        # Control horns, cabane wires, strut fittings & miscellaneous metal hardware
        d_grp["wires_horns"].append(isl)

    print(f"[{AIRCRAFT_ID}] Stripped {stripped_decals} floating 3D decal islands")
    assert stripped_decals == 42, f"Expected 42 stripped decals, got {stripped_decals}"

    # Measure twin lMG 08/15 muzzle coordinates in Blender & Sim Body frames!
    for side_lbl, sgn in (("L", -1.0), ("R", 1.0)):
        gpts = [p for isl in d_grp["guns"] + d_grp["gun_dark"] for p in isl["coords"] if p.x * sgn > 0.04 and p.y > 0.30]
        if gpts:
            y_m = max(p.y for p in gpts)
            tip = [p for p in gpts if p.y >= y_m - 0.04]
            mx_c = sum(p.x for p in tip) / len(tip)
            mz_c = sum(p.z for p in tip) / len(tip)
            print(f"[{AIRCRAFT_ID}] lMG 08/15 {side_lbl} muzzle: Blender=({mx_c:+.4f}, {y_m:+.4f}, {mz_c:+.4f}) "
                  f"SimBody=[{y_m:+.4f}, {mx_c:+.4f}, {-mz_c:+.4f}]")

    # 5. Collections and original ADR-0015 PBR materials
    exterior = new_collection("Exterior")
    cockpit = new_collection("Cockpit")

    albedo_path = os.path.join(texture_dir, f"{AIRCRAFT_ID}_paint_albedo.png")
    normal_path = os.path.join(texture_dir, f"{AIRCRAFT_ID}_camo_normal.png")
    orm_path = os.path.join(texture_dir, f"{AIRCRAFT_ID}_camo_orm.png")
    ao_path = os.path.join(texture_dir, f"{AIRCRAFT_ID}_camo_ao.png")

    ensure_placeholder_png(albedo_path, (0.55, 0.08, 0.07, 1.0))
    ensure_placeholder_png(normal_path, (0.5, 0.5, 1.0, 1.0))
    ensure_placeholder_png(orm_path, (1.0, 0.72, 0.03, 1.0))

    mats = {
        "airframe": image_material(
            "airframe", albedo_path, roughness=0.72, metallic=0.03,
            normal_path=normal_path, orm_path=orm_path,
        ),
        "dark": material("dark_metal", (0.07, 0.075, 0.08), roughness=0.48, metallic=0.74),
        "gun_metal": material("gun_metal", (0.09, 0.10, 0.11), roughness=0.38, metallic=0.86),
        "cyl_steel": material("rotary_steel", (0.16, 0.165, 0.17), roughness=0.44, metallic=0.84),
        "crankcase": material("rotary_crankcase", (0.44, 0.45, 0.46), roughness=0.36, metallic=0.86),
        "copper": material("copper_pipe", (0.56, 0.28, 0.12), roughness=0.34, metallic=0.88),
        "porcelain": material("spark_plug", (0.78, 0.78, 0.76), roughness=0.25, metallic=0.05),
        "brass": material("brass_frame", (0.48, 0.34, 0.11), roughness=0.34, metallic=0.84),
        "prop_wood": material("prop_wood", (0.20, 0.10, 0.042), roughness=0.28, metallic=0.04),
        "tyre": material("tyre", (0.052, 0.052, 0.050), roughness=0.88, metallic=0.02),
        "wheel_red": material("wheel_red", (0.42, 0.045, 0.042), roughness=0.66, metallic=0.02),
        "metal_hub": material("metal_hub", (0.38, 0.39, 0.40), roughness=0.42, metallic=0.78),
        "wire": material("rigging_wire", (0.16, 0.17, 0.18), roughness=0.36, metallic=0.86),
        "wood_skid": material("wood_skid", (0.30, 0.20, 0.10), roughness=0.68, metallic=0.04),
        "glass": material("glass", (0.76, 0.86, 0.88), roughness=0.06, metallic=0.0, alpha=0.22),
        "cockpit_dark": material("cockpit_dark", (0.12, 0.115, 0.10), roughness=0.76, metallic=0.08),
        "leather": material("leather", (0.17, 0.085, 0.045), roughness=0.70, metallic=0.02),
    }

    # 6. Fuselage intact reference -> bisect into FuselageFront / FuselageCenter / FuselageRear
    fuse_intact = make_mesh_from_islands(
        "FuselageIntactRef", fuse_isls, exterior, mats["airframe"],
        decimate_ratio=0.28, split_angle_deg=180.0, weld_dist=0.0015, part_tag=0,
    )
    bisect_y_segment(fuse_intact, fuse_intact, "FuselageFront", FUSELAGE_CUT_FRONT_Y, None, exterior, mats["airframe"], part_tag=0)
    bisect_y_segment(fuse_intact, fuse_intact, "FuselageCenter", FUSELAGE_CUT_REAR_Y, FUSELAGE_CUT_FRONT_Y, exterior, mats["airframe"], part_tag=0)
    bisect_y_segment(fuse_intact, fuse_intact, "FuselageRear", None, FUSELAGE_CUT_REAR_Y, exterior, mats["airframe"], part_tag=0)
    bpy.data.objects.remove(fuse_intact, do_unlink=True)

    # 7. Hinged control surfaces with exact leading-edge pivots (Pivot = Vec3F.Zero in C#!)
    kinematics_report: dict[str, dict] = {}

    def build_hinged(name: str, isls: list[dict], decimate: float, ptag: int) -> bpy.types.Object:
        piv, axis = fit_control_surface_hinge(isls)
        godot_axis = (round(axis.x, 4), round(axis.z, 4), round(-axis.y, 4))
        kinematics_report[name] = {
            "pivot_blender": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
            "axis_godot": list(godot_axis),
        }
        return make_mesh_from_islands(
            name, isls, exterior, mats["airframe"],
            pivot=piv, decimate_ratio=decimate, split_angle_deg=38.0, weld_dist=0.0015, part_tag=ptag,
        )

    build_hinged("AileronL", w_grp["aileron_l"], 0.18, ptag=4)
    build_hinged("AileronR", w_grp["aileron_r"], 0.18, ptag=4)
    build_hinged("ElevatorL", w_grp["elevator_l"], 0.20, ptag=2)
    build_hinged("ElevatorR", w_grp["elevator_r"], 0.20, ptag=2)

    # Finless balanced comma rudder pivoting on vertical sternpost (y = -3.475)
    rud_pts = [p for isl in rudder_isls for p in isl["coords"]]
    rudder_piv = Vector((0.0, -3.475, 0.5 * (min(p.z for p in rud_pts) + max(p.z for p in rud_pts))))
    kinematics_report["Rudder"] = {
        "pivot_blender": [round(rudder_piv.x, 4), round(rudder_piv.y, 4), round(rudder_piv.z, 4)],
        "axis_godot": [0.0, 1.0, 0.0],
    }
    make_mesh_from_islands(
        "Rudder", rudder_isls, exterior, mats["airframe"],
        pivot=rudder_piv, decimate_ratio=0.30, split_angle_deg=44.0, weld_dist=0.0015, part_tag=3,
    )
    # Zero-deflection FlapL/FlapR contract empties (Fokker Dr.I had no flaps)
    empty("FlapL", (-1.10, -0.50, -0.35), exterior)
    empty("FlapR", (1.10, -0.50, -0.35), exterior)

    print(f"[{AIRCRAFT_ID}] Measured control-surface hinges:")
    for k, v in kinematics_report.items():
        print(f"  {k:12s}: pivot_bl={v['pivot_blender']} axis_godot={v['axis_godot']}")

    # 8. Static painted triplane airframe (`ExteriorStatic`: 3 wings, tailplane, cowling, axle sub-wing, struts)
    cowl_obj = make_mesh_from_islands("EngineCowling", cowl_isls, exterior, mats["airframe"], decimate_ratio=0.14, split_angle_deg=42.0, part_tag=6)
    # Give open sheet-metal horseshoe cowling a clean 4 mm inner wall so it never shows backface holes
    bpy.ops.object.select_all(action="DESELECT")
    cowl_obj.select_set(True)
    bpy.context.view_layer.objects.active = cowl_obj
    sol = cowl_obj.modifiers.new("CowlThickness", "SOLIDIFY")
    sol.thickness = 0.004
    sol.offset = -1.0
    bpy.ops.object.modifier_apply(modifier=sol.name)
    set_part_tag(cowl_obj, 6)

    static_painted = [
        make_mesh_from_islands("UpperWing", w_grp["upper_wing"], exterior, mats["airframe"], decimate_ratio=0.18, split_angle_deg=44.0, part_tag=1),
        make_mesh_from_islands("MidWing", w_grp["mid_wing"], exterior, mats["airframe"], decimate_ratio=0.20, split_angle_deg=44.0, part_tag=1),
        make_mesh_from_islands("LowerWing", w_grp["lower_wing"], exterior, mats["airframe"], decimate_ratio=0.20, split_angle_deg=44.0, part_tag=1),
        make_mesh_from_islands("Tailplane", w_grp["tailplane"], exterior, mats["airframe"], decimate_ratio=0.20, split_angle_deg=44.0, part_tag=2),
        make_mesh_from_islands("AxleSubWing", w_grp["axle_wing"], exterior, mats["airframe"], decimate_ratio=0.30, split_angle_deg=44.0, part_tag=5),
        cowl_obj,
        make_mesh_from_islands("InterplaneStruts", d_grp["interplane_struts"], exterior, mats["airframe"], split_angle_deg=42.0, part_tag=5),
        make_mesh_from_islands("CabaneStruts", d_grp["cabane_struts"], exterior, mats["airframe"], split_angle_deg=42.0, part_tag=5),
        make_mesh_from_islands("RudderPost", d_grp["rudder_post"], exterior, mats["airframe"], split_angle_deg=42.0, part_tag=5),
    ]
    join_meshes("ExteriorStatic", static_painted, exterior)

    # 9. Static unpainted hardware (twin lMG 08/15 Spandaus, firewall, wires, control horns, bamboo wingtip skids)
    hw_parts = [
        make_mesh_from_islands("Firewall", d_grp["firewall"], exterior, mats["dark"], split_angle_deg=45.0),
        make_mesh_from_islands("SpandauGuns", d_grp["guns"], exterior, mats["gun_metal"], decimate_ratio=0.65, split_angle_deg=45.0),
        make_mesh_from_islands("SpandauMounts", d_grp["gun_dark"], exterior, mats["dark"], decimate_ratio=0.70, split_angle_deg=45.0),
        make_mesh_from_islands("WiresAndHorns", d_grp["wires_horns"], exterior, mats["wire"], split_angle_deg=55.0),
        make_mesh_from_islands("WingtipSkids", d_grp["wingtip_skids"], exterior, mats["wood_skid"], split_angle_deg=45.0),
    ]
    join_meshes("ExteriorHardware", hw_parts, exterior)

    # 10. Spinning Propeller + ENTIRE 9-cylinder Oberursel Ur.II rotary engine block!
    prop_pts = [p for isl in prop_isls for p in isl["coords"]]
    prop_pivot = Vector((0.0, sum(p.y for p in prop_pts) / len(prop_pts), THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)
    prop_blade_isls = [i for i in prop_isls if i["n_faces"] > 500]
    prop_hub_isls = [i for i in prop_isls if i["n_faces"] <= 500]

    parent_keep(
        make_mesh_from_islands("PropBlades", prop_blade_isls, exterior, mats["prop_wood"], pivot=prop_pivot, decimate_ratio=0.36, split_angle_deg=40.0),
        prop_empty,
    )
    rotary_children = [
        make_mesh_from_islands("PropHub", prop_hub_isls, exterior, mats["metal_hub"], pivot=prop_pivot, split_angle_deg=42.0),
        make_mesh_from_islands("OberurselCyls", d_grp["rotary_cyls"], exterior, mats["cyl_steel"], pivot=prop_pivot, decimate_ratio=0.17, split_angle_deg=45.0),
        make_mesh_from_islands("OberurselCrankcase", d_grp["rotary_metal"], exterior, mats["crankcase"], pivot=prop_pivot, decimate_ratio=0.45, split_angle_deg=45.0),
        make_mesh_from_islands("OberurselIntakes", d_grp["rotary_copper"], exterior, mats["copper"], pivot=prop_pivot, decimate_ratio=0.55, split_angle_deg=45.0),
        make_mesh_from_islands("OberurselPlugs", d_grp["rotary_plugs"], exterior, mats["porcelain"], pivot=prop_pivot, split_angle_deg=45.0),
    ]
    rotary_joined = join_meshes("OberurselRotaryBlock", rotary_children, exterior)
    parent_keep(rotary_joined, prop_empty)

    # 11. Open-cockpit windscreen (`Canopy`) + exterior cockpit rim/tub (`CanopyFrameLegacy`)
    ws_glass, ws_frames = build_ww1_windscreen(
        exterior, mats,
        WS_BOT_Z, WS_TOP_Z,
        WS_CTR_HW_BOT, WS_CTR_HW_TOP, WS_CTR_Y_BOT, WS_CTR_Y_TOP,
        WS_SIDE_HW_BOT, WS_SIDE_HW_TOP, WS_SIDE_Y_BOT, WS_SIDE_Y_TOP,
        frame_mat_key="brass",
    )
    assert ws_glass.name == "Canopy"
    legacy_parts = list(ws_frames)
    if d_grp["cockpit_coaming"]:
        legacy_parts.append(make_mesh_from_islands("ExtCoaming", d_grp["cockpit_coaming"], exterior, mats["leather"], decimate_ratio=0.28, split_angle_deg=45.0))
    if d_grp["cockpit_tub"]:
        legacy_parts.append(make_mesh_from_islands("ExtCockpitTub", d_grp["cockpit_tub"], exterior, mats["cockpit_dark"], decimate_ratio=0.35, split_angle_deg=45.0))
    if d_grp["cockpit_interior"]:
        legacy_parts.append(make_mesh_from_islands("ExtCockpitDetails", d_grp["cockpit_interior"], exterior, mats["cockpit_dark"], decimate_ratio=0.50, split_angle_deg=45.0))
    join_meshes("CanopyFrameLegacy", legacy_parts, exterior)

    # 12. Fixed brakeless main undercarriage (`GearMainL/R` -> `GearOleoL/R` -> `GearWheelL/R`) & ash tail skid (`GearTail`)
    for side, suffix in (("l", "L"), ("r", "R")):
        tyre_pts = [p for isl in d_grp[f"tyre_{side}"] for p in isl["coords"]]
        wheel_center = Vector((
            0.5 * (min(p.x for p in tyre_pts) + max(p.x for p in tyre_pts)),
            0.5 * (min(p.y for p in tyre_pts) + max(p.y for p in tyre_pts)),
            0.5 * (min(p.z for p in tyre_pts) + max(p.z for p in tyre_pts)),
        ))
        wheel_r = 0.5 * (max(p.z for p in tyre_pts) - min(p.z for p in tyre_pts))
        print(f"[{AIRCRAFT_ID}] GearMain{suffix} center=({wheel_center.x:+.4f}, {wheel_center.y:+.4f}, {wheel_center.z:+.4f}) "
              f"R={wheel_r:.4f} bottom_z={min(p.z for p in tyre_pts):+.4f}")

        strut_isls = d_grp[f"gear_strut_{side}"]
        strut_pts = [p for isl in strut_isls for p in isl["coords"]]
        gear_pivot = Vector((wheel_center.x, wheel_center.y, max(p.z for p in strut_pts)))
        gear_empty = empty(f"GearMain{suffix}", gear_pivot, exterior)

        strut_obj = make_mesh_from_islands(
            f"GearStruts{suffix}", strut_isls, exterior, mats["airframe"],
            pivot=gear_pivot, split_angle_deg=42.0, part_tag=5,
        )
        parent_keep(strut_obj, gear_empty)

        oleo_empty = empty(f"GearOleo{suffix}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        wheel_empty = empty(f"GearWheel{suffix}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)

        wheel_parts = [
            make_mesh_from_islands(f"Tyre{suffix}", d_grp[f"tyre_{side}"], exterior, mats["tyre"], pivot=wheel_center, decimate_ratio=0.28, split_angle_deg=45.0),
            make_mesh_from_islands(f"Cover{suffix}", d_grp[f"wheel_cover_{side}"], exterior, mats["wheel_red"], pivot=wheel_center, decimate_ratio=0.45, split_angle_deg=42.0),
            make_mesh_from_islands(f"Rim{suffix}", d_grp[f"wheel_rim_{side}"], exterior, mats["metal_hub"], pivot=wheel_center, decimate_ratio=0.45, split_angle_deg=42.0),
        ]
        parent_keep(join_meshes(f"GearTyreHub{suffix}", wheel_parts, exterior), wheel_empty)

    skid_pts = [p for isl in d_grp["tail_skid"] for p in isl["coords"]]
    tail_pivot = Vector((0.0, 0.5 * (min(p.y for p in skid_pts) + max(p.y for p in skid_pts)), max(p.z for p in skid_pts)))
    print(f"[{AIRCRAFT_ID}] GearTail skid pivot=({tail_pivot.x:+.4f}, {tail_pivot.y:+.4f}, {tail_pivot.z:+.4f}) "
          f"bottom_z={min(p.z for p in skid_pts):+.4f} min_y={min(p.y for p in skid_pts):+.4f}")
    tail_empty = empty("GearTail", tail_pivot, exterior)
    parent_keep(
        make_mesh_from_islands("GearTailSkid", d_grp["tail_skid"], exterior, mats["wood_skid"], pivot=tail_pivot, split_angle_deg=45.0),
        tail_empty,
    )

    # 13. Legacy fallback cockpit + DamageSmokeAnchor
    build_legacy_cockpit_fallback(cockpit, mats, center_y=-0.62, floor_z=-0.38, panel_y=-0.30, panel_z=0.34)
    empty("DamageSmokeAnchor", (0.0, 1.05, THRUST_Z + 0.02), exterior)

    # 14. Apply scale/rotation & pack unified 4K UVMap
    all_meshes = [o for o in collection_objects(exterior) + collection_objects(cockpit) if o.type == "MESH"]
    for obj in all_meshes:
        if obj.scale != Vector((1.0, 1.0, 1.0)) or obj.rotation_euler != Vector((0.0, 0.0, 0.0)):
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    painted = textured_objects(collection_objects(exterior), "airframe")
    atlas_unwrap(painted, margin=0.0024)
    uv_unwrap_all([obj for obj in all_meshes if obj not in painted])
    for obj in all_meshes:
        if obj.data.uv_layers:
            obj.data.uv_layers[0].name = "UVMap"

    # 15. Bake 2K Cycles AO + 4K geometry buffers and synthesize 4K PBR Jasta 11 crimson skin
    if not fast:
        cache_dir = os.path.expanduser(f"~/.cache/iron-skies/{AIRCRAFT_ID}/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, tag_prefix=AIRCRAFT_ID, size=4096)

        subprocess.run(
            ["python3", os.path.join(os.path.dirname(__file__), "build_fokker_dr1_skin.py"), cache_dir, texture_dir],
            check=True,
        )

    if os.path.exists(ao_path):
        attach_occlusion(mats["airframe"], ao_path)
    for img in list(bpy.data.images):
        if img.filepath and os.path.exists(bpy.path.abspath(img.filepath)):
            try:
                img.unpack(method="REMOVE")
            except RuntimeError:
                pass
            img.reload()
            img.pack()

    for obj in all_meshes:
        attr = obj.data.color_attributes.get("part_tag")
        if attr is not None:
            obj.data.color_attributes.remove(attr)

    # 16. Save .blend and export LOD0 GLB
    scene = bpy.context.scene
    scene["aircraft_id"] = AIRCRAFT_ID
    scene["display_name"] = "Fokker Dr.I"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "Fokker Dr.I Triplane (Jasta 11 crimson 1918, CC0 mgg8 base)"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, f"{AIRCRAFT_ID}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, f"{AIRCRAFT_ID}_lod0.glb")
    export_objs = collection_objects(exterior) + collection_objects(cockpit)
    export_glb(glb_path, export_objs)

    total_tris = 0
    for obj in export_objs:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris} tris)")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
