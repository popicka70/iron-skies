"""Build the photoreal Albatros D.Va fighter exterior from the CC0 mgg8 base mesh (Spec 0176).

100% original pipeline, articulated balanced upper ailerons / split elevators / rudder,
exposed 6-cylinder water-cooled Mercedes D.IIIaü inline engine + starboard collector
exhaust + Teeves & Braun upper-wing radiator, compact open-cockpit aero windscreen, and
4K PBR varnished birch-plywood & mauve/green camouflage skin (Protected ADR-0015; base
airframe geometry adapted from CC0 1.0 Public Domain mesh by `mgg8` / "airmuseums",
Sketchfab `c95f7c7f571345248ee3b2b2ef3917aa`, raw SHA-256 `b6dcdf6e224193e0`).

Strips 100% of bundled source materials, textures, UVs, and all 97 floating 3D Iron Cross,
fuselage band, fin serial, and weight-stencil polygons BEFORE skinning.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_albatros_dva.py

Outputs:
    game/assets/aircraft/albatros-dva/model/albatros-dva_lod0.glb
    art/aircraft/albatros-dva/albatros-dva.blend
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
    split_elevator_x_halves,
)

AIRCRAFT_ID = "albatros-dva"
SPAN = 9.05
LENGTH = 7.33

DEFAULT_SOURCE_GLB = os.path.expanduser(
    "~/.cache/iron-skies/ww1-donors/albatros-d-va_unpacked.glb"
)

# Exact ground-pitch alignment (prop plane 12.97 deg, tailplane 12.92 deg) & CoG shift:
# Thrust axis Z = 0.000 m, nose spinner tip Y = +2.067 m, elevator TE Y = -5.263 m (7.330 m),
# upper span +/-4.524 m (9.049 m), main tyres bottom Z = -1.641 m (x = +/-0.863, y = +0.446),
# tail skid bottom Z = -0.538 m (y = -4.28 m -> exact 13.1 deg 3-point stance).
MGG8_PITCH_DEG = 13.0
SHIFT = Vector((0.0, -1.85, -1.1290))
THRUST_Z = 0.0

FUSELAGE_CUT_FRONT_Y = -0.28
FUSELAGE_CUT_REAR_Y = -1.26

# Compact WW1 3-panel triplex aero windscreen (exact match to build_albatros_dva_cockpit.py!)
WS_BOT_Z = 0.655
WS_TOP_Z = 0.878
WS_CTR_HW_BOT = 0.120
WS_CTR_HW_TOP = 0.108
WS_CTR_Y_BOT = -0.320
WS_CTR_Y_TOP = -0.415
WS_SIDE_HW_BOT = 0.215
WS_SIDE_HW_TOP = 0.190
WS_SIDE_Y_BOT = -0.465
WS_SIDE_Y_TOP = -0.535

DECAL_RGBS = frozenset({(242, 236, 233), (23, 19, 18)})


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

    upper_tail_isls = extract_islands(bpy.data.objects["ailerons"], m_align, weld_dist=0.0005)
    lower_wing_isls = extract_islands(bpy.data.objects["lw_root_fairing_1"], m_align, weld_dist=0.0005)
    fin_side_isls = extract_islands(bpy.data.objects["fin"], m_align, weld_dist=0.0005)
    fuse_tb_isls = extract_islands(bpy.data.objects["fuselage"], m_align, weld_dist=0.0005)
    axle_skid_isls = extract_islands(bpy.data.objects["axle_fairing"], m_align, weld_dist=0.0005)
    prop_isls = extract_islands(bpy.data.objects["prop_blade_0"], m_align, weld_dist=0.0005)
    spinner_isls = extract_islands(bpy.data.objects["spinner"], m_align, weld_dist=0.0005)
    detail_isls = extract_islands(
        bpy.data.objects["ail_cable_1_1"], m_align, weld_dist=0.0005, sample_palette_rgb=True
    )

    reset_scene()

    # 2. Combine top/bottom + port/starboard fuselage shells into ONE seamless closed shell,
    #    and separate dorsal/ventral fins + rudder!
    fuse_isls = list(fuse_tb_isls)
    fin_isls: list[dict] = []
    rudder_isls: list[dict] = []
    for isl in fin_side_isls:
        if isl["size"].y > 4.0:
            fuse_isls.append(isl)
        elif isl["min"].y < -4.60:
            rudder_isls.append(isl)
        else:
            fin_isls.append(isl)
    assert len(fuse_isls) == 3 and len(fin_isls) == 2 and len(rudder_isls) == 1

    # 3. Classify upper wing, balanced upper ailerons (main + tip horn), tailplane & elevator
    w_grp: dict[str, list[dict]] = {
        "upper_wing": [], "aileron_l": [], "aileron_r": [],
        "tailplane": [], "elevator": [],
    }
    for isl in upper_tail_isls:
        mn, mx, ctr = isl["min"], isl["max"], isl["ctr"]
        if mx.y < -2.5:
            if mn.y < -4.90:
                w_grp["elevator"].append(isl)
            else:
                w_grp["tailplane"].append(isl)
        else:
            # Upper wing pieces have Y_max ~ +0.677; ailerons & balanced tip horns have Y_max < -0.35
            if mx.y > 0.0:
                w_grp["upper_wing"].append(isl)
            else:
                w_grp["aileron_l" if ctr.x < 0 else "aileron_r"].append(isl)

    assert len(w_grp["upper_wing"]) == 3 and len(w_grp["aileron_l"]) == 2 and len(w_grp["aileron_r"]) == 2
    assert len(w_grp["tailplane"]) == 1 and len(w_grp["elevator"]) == 1

    # Axle fairing & wooden tail skid from axle_fairing object
    axle_isls = [i for i in axle_skid_isls if i["ctr"].y > 0.0]
    tail_skid_isls = [i for i in axle_skid_isls if i["ctr"].y <= 0.0]

    # 4. Classify all 286 detail islands — strip 100% of floating 3D Iron Crosses, bands & serials!
    stripped_decals = 0
    d_grp: dict[str, list[dict]] = {
        "engine_cyls": [], "engine_dark": [], "exhaust": [], "plugs": [],
        "radiator": [], "brass_pipes": [], "spinner_back": [],
        "guns": [], "gun_dark": [],
        "tyre_l": [], "tyre_r": [], "wheel_cover_l": [], "wheel_cover_r": [],
        "wheel_hub_l": [], "wheel_hub_r": [],
        "gear_strut_l": [], "gear_strut_r": [],
        "v_struts": [], "cabane_struts": [], "wires_horns": [],
        "cockpit_coaming": [], "cockpit_tub": [], "cockpit_interior": [],
    }
    for isl in detail_isls:
        rgb = isl["rgb"]
        mn, mx, ctr, nf = isl["min"], isl["max"], isl["ctr"], isl["n_faces"]
        ax = abs(ctr.x)

        if rgb in DECAL_RGBS:
            stripped_decals += 1
            continue

        # Spinner backplate disc (Y ~ 1.74, rotates with Propeller!)
        if rgb == (17, 14, 17):
            d_grp["spinner_back"].append(isl)
            continue

        # Main tyres, fabric wheel covers & hubs
        if 0.68 < ax < 0.98 and mx.z < -0.90:
            side = "l" if ctr.x < 0 else "r"
            if rgb == (28, 28, 28):
                d_grp[f"tyre_{side}"].append(isl)
            elif rgb in ((218, 212, 175), (220, 208, 182)):
                d_grp[f"wheel_cover_{side}"].append(isl)
            else:
                d_grp[f"wheel_hub_{side}"].append(isl)
            continue

        # Varnished/painted struts (V-interplane, cabane, gear V-struts)
        if rgb == (218, 212, 175):
            if mx.z < -0.30:
                d_grp["gear_strut_l" if ctr.x < 0 else "gear_strut_r"].append(isl)
            elif ax > 2.0:
                d_grp["v_struts"].append(isl)
            else:
                d_grp["cabane_struts"].append(isl)
            continue

        # Exposed 6-cylinder Mercedes D.IIIaü inline engine, exhaust manifold & Teeves & Braun radiator
        if rgb == (86, 87, 91):
            d_grp["engine_cyls"].append(isl)
            continue
        if rgb == (29, 31, 30):
            d_grp["engine_dark"].append(isl)
            continue
        if rgb == (71, 52, 45):
            d_grp["exhaust"].append(isl)
            continue
        if rgb == (236, 239, 236):
            d_grp["plugs"].append(isl)
            continue
        if rgb == (54, 52, 39):
            d_grp["radiator"].append(isl)
            continue
        if rgb == (170, 144, 67):
            d_grp["brass_pipes"].append(isl)
            continue

        # Twin synchronized 7.92 mm lMG 08/15 Spandaus
        if rgb == (41, 43, 47):
            d_grp["guns"].append(isl)
            continue
        if rgb == (20, 19, 24):
            if ctr.z > 0.45 and ctr.y > -0.40:
                d_grp["gun_dark"].append(isl)
            else:
                d_grp["cockpit_interior"].append(isl)
            continue

        # Exterior cockpit leather coaming, wooden tub & interior details (hidden in hero view)
        if rgb == (74, 41, 32) and nf > 1000:
            d_grp["cockpit_coaming"].append(isl)
            continue
        if rgb == (166, 122, 73):
            d_grp["cockpit_tub"].append(isl)
            continue
        if rgb in ((74, 41, 32), (222, 216, 197)) or (
            -1.35 < ctr.y < -0.20 and ax < 0.42 and -0.60 < ctr.z < 0.75
        ):
            d_grp["cockpit_interior"].append(isl)
            continue

        # Rigging wires, control horns, metal strut fittings, engine manifold bracket
        d_grp["wires_horns"].append(isl)

    print(f"[{AIRCRAFT_ID}] Stripped {stripped_decals} floating 3D decal islands")
    assert stripped_decals == 97, f"Expected 97 stripped decals, got {stripped_decals}"

    # Measure twin lMG 08/15 muzzle coordinates in Blender & Sim Body frames!
    for side_lbl, sgn in (("L", -1.0), ("R", 1.0)):
        gpts = [p for isl in d_grp["guns"] + d_grp["gun_dark"] for p in isl["coords"] if p.x * sgn > 0.04 and p.y > 0.25]
        if gpts:
            y_m = max(p.y for p in gpts)
            tip = [p for p in gpts if p.y >= y_m - 0.04]
            mx_c = sum(p.x for p in tip) / len(tip)
            mz_c = sum(p.z for p in tip) / len(tip)
            print(f"[{AIRCRAFT_ID}] lMG 08/15 {side_lbl} muzzle: Blender=({mx_c:+.4f}, {y_m:+.4f}, {mz_c:+.4f}) "
                  f"SimBody=[{y_m:+.4f}, {mx_c:+.4f}, {-mz_c:+.4f}]")

    # 5. Collections and clean original ADR-0015 PBR materials
    exterior = new_collection("Exterior")
    cockpit = new_collection("Cockpit")

    albedo_path = os.path.join(texture_dir, f"{AIRCRAFT_ID}_paint_albedo.png")
    normal_path = os.path.join(texture_dir, f"{AIRCRAFT_ID}_camo_normal.png")
    orm_path = os.path.join(texture_dir, f"{AIRCRAFT_ID}_camo_orm.png")
    ao_path = os.path.join(texture_dir, f"{AIRCRAFT_ID}_camo_ao.png")

    ensure_placeholder_png(albedo_path, (0.58, 0.42, 0.22, 1.0))
    ensure_placeholder_png(normal_path, (0.5, 0.5, 1.0, 1.0))
    ensure_placeholder_png(orm_path, (1.0, 0.62, 0.04, 1.0))

    mats = {
        "airframe": image_material(
            "airframe", albedo_path, roughness=0.64, metallic=0.04,
            normal_path=normal_path, orm_path=orm_path,
        ),
        "dark": material("dark_metal", (0.07, 0.075, 0.08), roughness=0.46, metallic=0.76),
        "gun_metal": material("gun_metal", (0.09, 0.10, 0.11), roughness=0.38, metallic=0.86),
        "engine_steel": material("mercedes_steel", (0.24, 0.25, 0.26), roughness=0.42, metallic=0.84),
        "exhaust_iron": material("exhaust_iron", (0.22, 0.14, 0.10), roughness=0.64, metallic=0.72),
        "porcelain": material("spark_plug", (0.78, 0.78, 0.76), roughness=0.25, metallic=0.05),
        "brass": material("brass_radiator", (0.52, 0.36, 0.12), roughness=0.32, metallic=0.86),
        "radiator_core": material("radiator_core", (0.14, 0.13, 0.10), roughness=0.68, metallic=0.55),
        "prop_wood": material("prop_wood", (0.22, 0.11, 0.045), roughness=0.26, metallic=0.04),
        "spinner_paint": material("spinner_paint", (0.12, 0.14, 0.12), roughness=0.38, metallic=0.35),
        "tyre": material("tyre", (0.050, 0.050, 0.048), roughness=0.88, metallic=0.02),
        "wheel_linen": material("wheel_linen", (0.56, 0.52, 0.40), roughness=0.74, metallic=0.02),
        "metal_hub": material("metal_hub", (0.40, 0.42, 0.42), roughness=0.40, metallic=0.80),
        "wire": material("rigging_wire", (0.18, 0.19, 0.20), roughness=0.36, metallic=0.86),
        "wood_skid": material("wood_skid", (0.30, 0.19, 0.095), roughness=0.68, metallic=0.04),
        "glass": material("glass", (0.76, 0.86, 0.88), roughness=0.06, metallic=0.0, alpha=0.22),
        "cockpit_dark": material("cockpit_dark", (0.28, 0.18, 0.09), roughness=0.66, metallic=0.05),
        "leather": material("leather", (0.18, 0.088, 0.048), roughness=0.70, metallic=0.02),
    }

    # 6. Fuselage seamless closed shell -> bisect into FuselageFront / FuselageCenter / FuselageRear
    fuse_intact = make_mesh_from_islands(
        "FuselageIntactRef", fuse_isls, exterior, mats["airframe"],
        decimate_ratio=0.40, split_angle_deg=180.0, weld_dist=0.0020, part_tag=0,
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

    build_hinged("AileronL", w_grp["aileron_l"], 0.36, ptag=4)
    build_hinged("AileronR", w_grp["aileron_r"], 0.36, ptag=4)

    # Bisect single-piece Albatros elevator cleanly at X=0 into ElevatorL / ElevatorR on exact hinge!
    el_piv, el_axis = fit_control_surface_hinge(w_grp["elevator"])
    el_tmp = make_mesh_from_islands(
        "ElevatorTmp", w_grp["elevator"], exterior, mats["airframe"],
        decimate_ratio=0.22, split_angle_deg=40.0, weld_dist=0.0015, part_tag=2,
    )
    el_l, el_r = split_elevator_x_halves(el_tmp, exterior, mats["airframe"], hinge_y=el_piv.y, hinge_z=el_piv.z, part_tag=2)
    bpy.data.objects.remove(el_tmp, do_unlink=True)
    for eo in (el_l, el_r):
        kinematics_report[eo.name] = {
            "pivot_blender": [round(eo.location.x, 4), round(eo.location.y, 4), round(eo.location.z, 4)],
            "axis_godot": [1.0, 0.0, 0.0],
        }

    # Vertical rudder pivoting on fin sternpost
    rud_pts = [p for isl in rudder_isls for p in isl["coords"]]
    rud_y = max(p.y for p in rud_pts) - 0.020
    rudder_piv = Vector((0.0, rud_y, 0.5 * (min(p.z for p in rud_pts) + max(p.z for p in rud_pts))))
    kinematics_report["Rudder"] = {
        "pivot_blender": [round(rudder_piv.x, 4), round(rudder_piv.y, 4), round(rudder_piv.z, 4)],
        "axis_godot": [0.0, 1.0, 0.0],
    }
    make_mesh_from_islands(
        "Rudder", rudder_isls, exterior, mats["airframe"],
        pivot=rudder_piv, decimate_ratio=0.30, split_angle_deg=44.0, weld_dist=0.0015, part_tag=3,
    )
    empty("FlapL", (-1.40, -0.55, -0.42), exterior)
    empty("FlapR", (1.40, -0.55, -0.42), exterior)

    print(f"[{AIRCRAFT_ID}] Measured control-surface hinges:")
    for k, v in kinematics_report.items():
        print(f"  {k:12s}: pivot_bl={v['pivot_blender']} axis_godot={v['axis_godot']}")

    # 8. Static painted biplane airframe (`ExteriorStatic`: upper/lower wings, tailplane, fins, struts, axle fairing)
    static_painted = [
        make_mesh_from_islands("UpperWing", w_grp["upper_wing"], exterior, mats["airframe"], decimate_ratio=0.45, split_angle_deg=44.0, part_tag=1),
        make_mesh_from_islands("LowerWing", lower_wing_isls, exterior, mats["airframe"], decimate_ratio=0.48, split_angle_deg=44.0, part_tag=1),
        make_mesh_from_islands("Tailplane", w_grp["tailplane"], exterior, mats["airframe"], decimate_ratio=0.14, split_angle_deg=44.0, part_tag=2),
        make_mesh_from_islands("VerticalFins", fin_isls, exterior, mats["airframe"], decimate_ratio=0.30, split_angle_deg=44.0, part_tag=3),
        make_mesh_from_islands("VInterplaneStruts", d_grp["v_struts"], exterior, mats["airframe"], split_angle_deg=42.0, part_tag=5),
        make_mesh_from_islands("CabaneStruts", d_grp["cabane_struts"], exterior, mats["airframe"], split_angle_deg=42.0, part_tag=5),
        make_mesh_from_islands("AxleFairing", axle_isls, exterior, mats["airframe"], decimate_ratio=0.45, split_angle_deg=42.0, part_tag=5),
    ]
    join_meshes("ExteriorStatic", static_painted, exterior)

    # 9. Static unpainted hardware (Mercedes D.IIIaü 6-cyl inline, exhaust, Teeves & Braun radiator, Spandaus, wires)
    hw_parts = [
        make_mesh_from_islands("MercedesCyls", d_grp["engine_cyls"], exterior, mats["engine_steel"], decimate_ratio=0.65, split_angle_deg=45.0),
        make_mesh_from_islands("MercedesRockers", d_grp["engine_dark"], exterior, mats["dark"], decimate_ratio=0.70, split_angle_deg=45.0),
        make_mesh_from_islands("MercedesExhaust", d_grp["exhaust"], exterior, mats["exhaust_iron"], split_angle_deg=45.0),
        make_mesh_from_islands("SparkPlugs", d_grp["plugs"], exterior, mats["porcelain"], split_angle_deg=45.0),
        make_mesh_from_islands("WingRadiator", d_grp["radiator"], exterior, mats["radiator_core"], decimate_ratio=0.50, split_angle_deg=45.0),
        make_mesh_from_islands("BrassWaterPipes", d_grp["brass_pipes"], exterior, mats["brass"], split_angle_deg=45.0),
        make_mesh_from_islands("SpandauGuns", d_grp["guns"], exterior, mats["gun_metal"], decimate_ratio=0.65, split_angle_deg=45.0),
        make_mesh_from_islands("SpandauMounts", d_grp["gun_dark"], exterior, mats["dark"], decimate_ratio=0.70, split_angle_deg=45.0),
        make_mesh_from_islands("RiggingAndHorns", d_grp["wires_horns"], exterior, mats["wire"], split_angle_deg=55.0),
    ]
    join_meshes("ExteriorHardware", hw_parts, exterior)

    # 10. Spinning Propeller + iconic Albatros D.Va conical spinner!
    prop_pts = [p for isl in prop_isls for p in isl["coords"]]
    prop_pivot = Vector((0.0, sum(p.y for p in prop_pts) / len(prop_pts), THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)
    parent_keep(
        make_mesh_from_islands("PropBlades", prop_isls, exterior, mats["prop_wood"], pivot=prop_pivot, decimate_ratio=0.38, split_angle_deg=40.0),
        prop_empty,
    )
    spin_parts = [
        make_mesh_from_islands("PropSpinner", spinner_isls, exterior, mats["spinner_paint"], pivot=prop_pivot, decimate_ratio=0.65, split_angle_deg=42.0),
    ]
    if d_grp["spinner_back"]:
        spin_parts.append(make_mesh_from_islands("SpinnerBackplate", d_grp["spinner_back"], exterior, mats["dark"], pivot=prop_pivot, split_angle_deg=42.0))
    parent_keep(join_meshes("PropSpinnerAssembly", spin_parts, exterior), prop_empty)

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

    # 12. Fixed brakeless main undercarriage (`GearMainL/R`) & ash tail skid (`GearTail`)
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
        parent_keep(
            make_mesh_from_islands(f"GearStruts{suffix}", strut_isls, exterior, mats["airframe"], pivot=gear_pivot, split_angle_deg=42.0, part_tag=5),
            gear_empty,
        )

        oleo_empty = empty(f"GearOleo{suffix}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        wheel_empty = empty(f"GearWheel{suffix}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)

        wheel_parts = [
            make_mesh_from_islands(f"Tyre{suffix}", d_grp[f"tyre_{side}"], exterior, mats["tyre"], pivot=wheel_center, decimate_ratio=0.28, split_angle_deg=45.0),
            make_mesh_from_islands(f"Cover{suffix}", d_grp[f"wheel_cover_{side}"], exterior, mats["wheel_linen"], pivot=wheel_center, decimate_ratio=0.45, split_angle_deg=42.0),
            make_mesh_from_islands(f"Hub{suffix}", d_grp[f"wheel_hub_{side}"], exterior, mats["metal_hub"], pivot=wheel_center, decimate_ratio=0.55, split_angle_deg=42.0),
        ]
        parent_keep(join_meshes(f"GearTyreHub{suffix}", wheel_parts, exterior), wheel_empty)

    skid_pts = [p for isl in tail_skid_isls for p in isl["coords"]]
    tail_pivot = Vector((0.0, 0.5 * (min(p.y for p in skid_pts) + max(p.y for p in skid_pts)), max(p.z for p in skid_pts)))
    print(f"[{AIRCRAFT_ID}] GearTail skid pivot=({tail_pivot.x:+.4f}, {tail_pivot.y:+.4f}, {tail_pivot.z:+.4f}) "
          f"bottom_z={min(p.z for p in skid_pts):+.4f} min_y={min(p.y for p in skid_pts):+.4f}")
    tail_empty = empty("GearTail", tail_pivot, exterior)
    parent_keep(
        make_mesh_from_islands("GearTailSkid", tail_skid_isls, exterior, mats["wood_skid"], pivot=tail_pivot, split_angle_deg=45.0),
        tail_empty,
    )

    # 13. Legacy fallback cockpit + DamageSmokeAnchor
    build_legacy_cockpit_fallback(cockpit, mats, center_y=-0.78, floor_z=-0.46, panel_y=-0.38, panel_z=0.38)
    empty("DamageSmokeAnchor", (0.0, 1.35, THRUST_Z + 0.35), exterior)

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

    # 15. Bake 2K Cycles AO + 4K geometry buffers and synthesize 4K PBR birch-plywood & camo skin
    if not fast:
        cache_dir = os.path.expanduser(f"~/.cache/iron-skies/{AIRCRAFT_ID}/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, tag_prefix=AIRCRAFT_ID, size=4096)

        subprocess.run(
            ["python3", os.path.join(os.path.dirname(__file__), "build_albatros_dva_skin.py"), cache_dir, texture_dir],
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
    scene["display_name"] = "Albatros D.Va"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "Albatros D.Va (varnished birch plywood / mauve-green camo, CC0 mgg8 base)"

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
