"""Build the photoreal Sopwith F.1 Camel fighter exterior from the CC0 mgg8 base mesh (Spec 0177).

100% original pipeline, spinning 9-cylinder Clerget 9B rotary engine block parented to
`Propeller`, ALL FOUR articulated ailerons (`AileronL/R`, `AileronLowerL/R`), split
elevators, balanced rudder, twin synchronized .303 Vickers Mk I + Aldis optical sight
under the iconic humped breech fairing, compact open-cockpit aero windscreen, and 4K PBR
RFC PC10 olive-drab / varnished mahogany deck / brushed aluminum cowling skin
(Protected ADR-0015; base airframe geometry adapted from CC0 1.0 Public Domain mesh by
`mgg8` / "airmuseums", Sketchfab `03f6c7c691544d55a54968f7e4151842`, raw SHA-256
`1681d8b55c0afd5e`).

Strips 100% of bundled source materials, textures, UVs, and all floating 3D roundel,
squadron-stripe & serial-number polygons BEFORE skinning.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_sopwith_camel.py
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

AIRCRAFT_ID = "sopwith-camel"
SPAN = 8.54
LENGTH = 5.57

DEFAULT_SOURCE_GLB = os.path.expanduser(
    "~/.cache/iron-skies/ww1-donors/sopwith-camel_unpacked.glb"
)

# Exact ground-pitch alignment (15.2 deg) & CoG shift:
# Thrust axis Z = 0.000 m, prop tip Y = +1.360 m, rudder TE Y = -4.207 m (5.567 m),
# span +/-4.269 m (8.538 m), main tyres bottom Z = -1.563 m (x = +/-0.690, y = +0.433),
# tail skid bottom Z = -0.451 m (y = -3.818 m -> exact 14.7 deg 3-point stance).
MGG8_PITCH_DEG = 15.2
SHIFT = Vector((0.0, -1.6901, -1.0172))
THRUST_Z = 0.0

FUSELAGE_CUT_FRONT_Y = 0.05
FUSELAGE_CUT_REAR_Y = -0.60

# Compact WW1 3-panel triplex aero windscreen (exact match to build_sopwith_camel_cockpit.py!)
WS_BOT_Z = 0.605
WS_TOP_Z = 0.825
WS_CTR_HW_BOT = 0.120
WS_CTR_HW_TOP = 0.108
WS_CTR_Y_BOT = 0.005
WS_CTR_Y_TOP = -0.090
WS_SIDE_HW_BOT = 0.215
WS_SIDE_HW_TOP = 0.190
WS_SIDE_Y_BOT = -0.140
WS_SIDE_Y_TOP = -0.210

# Floating 3D white roundels / squadron bands / serials and RAF blue wing roundels to strip
DECAL_RGBS = ((238, 233, 221), (35, 44, 100))


def _rgb_near(rgb: tuple[int, int, int], target: tuple[int, int, int], tol: int = 3) -> bool:
    return (
        abs(rgb[0] - target[0]) <= tol
        and abs(rgb[1] - target[1]) <= tol
        and abs(rgb[2] - target[2]) <= tol
    )


def _rgb_any(rgb: tuple[int, int, int], targets: tuple[tuple[int, int, int], ...], tol: int = 3) -> bool:
    return any(_rgb_near(rgb, t, tol) for t in targets)


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=DEFAULT_SOURCE_GLB)
    return parser.parse_args(argv)


def _join_named(names: list[str]) -> bpy.types.Object:
    bpy.ops.object.select_all(action="DESELECT")
    objs = [bpy.data.objects[n] for n in names]
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    return objs[0]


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

    # 1. Import CC0 mgg8 GLB, extract aligned islands with 0.1mm wing weld so all 4 ailerons & 2 elevators stay separate
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=args.source)
    m_align = (
        Matrix.Translation(SHIFT)
        @ Matrix.Rotation(math.radians(-MGG8_PITCH_DEG), 4, "X")
        @ Matrix.Rotation(math.pi, 4, "Z")
    )

    fuse_obj = _join_named(["fin", "fuselage"])
    wing_isls = extract_islands(bpy.data.objects["elevator"], m_align, weld_dist=0.0001)
    fuse_raw_isls = extract_islands(fuse_obj, m_align, weld_dist=0.001)
    strut_isls = extract_islands(bpy.data.objects["cabane_f_1"], m_align, weld_dist=0.0005)
    prop_isls = extract_islands(bpy.data.objects["prop_blade_0"], m_align, weld_dist=0.0005)
    detail_isls = extract_islands(
        bpy.data.objects["axle_cup_1"], m_align, weld_dist=0.0005, sample_palette_rgb=True
    )

    reset_scene()

    # 2. Classify fuselage, dorsal fin & balanced rudder
    fuse_isls = [i for i in fuse_raw_isls if i["max"].y > -1.0]
    fin_isls = [i for i in fuse_raw_isls if i["max"].y <= -1.0 and i["min"].y > -3.80]
    rudder_isls = [i for i in fuse_raw_isls if i["min"].y <= -3.80]
    assert len(fuse_isls) == 1 and len(fin_isls) == 1 and len(rudder_isls) == 1, (
        f"Unexpected Camel fuse/fin/rudder: {len(fuse_isls)}/{len(fin_isls)}/{len(rudder_isls)}"
    )

    # 3. Classify biplane wings, ALL FOUR ailerons (upper & lower L/R), tailplane & split elevators
    w_grp: dict[str, list[dict]] = {
        "upper_wing": [], "lower_wing": [],
        "tailplane": [], "elevator_l": [], "elevator_r": [],
        "aileron_l": [], "aileron_r": [],
        "aileron_lower_l": [], "aileron_lower_r": [],
    }
    for isl in wing_isls:
        mn, mx, ctr = isl["min"], isl["max"], isl["ctr"]
        if mx.y < -2.0:
            if mn.y < -3.8:
                w_grp["elevator_l" if ctr.x < 0 else "elevator_r"].append(isl)
            else:
                w_grp["tailplane"].append(isl)
        elif ctr.z > 0.50:
            # Upper wing center + outer LE vs upper ailerons (|X| > 2.5, mx.y < 0.05)
            if abs(ctr.x) > 2.5 and mx.y < 0.05:
                w_grp["aileron_l" if ctr.x < 0 else "aileron_r"].append(isl)
            else:
                w_grp["upper_wing"].append(isl)
        else:
            # Lower wing center + outer LE vs lower ailerons (|X| > 2.5, mx.y < -0.40)
            if abs(ctr.x) > 2.5 and mx.y < -0.40:
                w_grp["aileron_lower_l" if ctr.x < 0 else "aileron_lower_r"].append(isl)
            else:
                w_grp["lower_wing"].append(isl)

    assert len(w_grp["aileron_l"]) == 1 and len(w_grp["aileron_r"]) == 1
    assert len(w_grp["aileron_lower_l"]) == 1 and len(w_grp["aileron_lower_r"]) == 1
    assert len(w_grp["elevator_l"]) == 1 and len(w_grp["elevator_r"]) == 1
    assert len(w_grp["tailplane"]) == 1

    # 4. Classify all detail islands — strip 100% of floating 3D roundels, stripes & serials!
    stripped_decals = 0
    d_grp: dict[str, list[dict]] = {
        "cowling": [], "cowling_inner": [], "firewall": [], "mahogany_deck": [],
        "rotary_cyls": [], "rotary_metal": [], "rotary_copper": [],
        "guns": [], "tyre_l": [], "tyre_r": [], "wheel_cover_l": [], "wheel_cover_r": [],
        "wheel_rim_l": [], "wheel_rim_r": [],
        "gear_strut_l": [], "gear_strut_r": [], "gear_axle": [], "tail_skid": [],
        "wingtip_skids": [], "rudder_post": [], "wires_horns": [],
        "cockpit_coaming": [], "cockpit_interior": [],
    }
    for isl in detail_isls:
        rgb = isl["rgb"]
        mn, mx, ctr, nf = isl["min"], isl["max"], isl["ctr"], isl["n_faces"]
        ax = abs(ctr.x)

        if _rgb_any(rgb, DECAL_RGBS):
            stripped_decals += 1
            continue

        # Cowling outer/inner & nose metal panels vs axle/hubs
        if _rgb_near(rgb, (186, 187, 191)):
            if mx.z < -0.60:
                if mn.x < -0.15 and mx.x > 0.15:
                    d_grp["gear_axle"].append(isl)
                else:
                    d_grp["wheel_rim_l" if ctr.x < 0 else "wheel_rim_r"].append(isl)
            else:
                d_grp["cowling"].append(isl)
            continue
        if _rgb_near(rgb, (110, 112, 114)):
            d_grp["cowling_inner"].append(isl)
            continue
        if _rgb_near(rgb, (12, 14, 16)):
            d_grp["firewall"].append(isl)
            continue

        # Spinning 9-cyl Clerget 9B rotary block + crankcase + copper intakes
        if _rgb_near(rgb, (61, 63, 65)):
            d_grp["rotary_cyls"].append(isl)
            continue
        if _rgb_near(rgb, (158, 105, 57)):
            d_grp["rotary_copper"].append(isl)
            continue
        if _rgb_near(rgb, (86, 88, 89)) or (_rgb_near(rgb, (22, 23, 27)) and ctr.y > 1.05):
            d_grp["rotary_metal"].append(isl)
            continue

        # Donor solid-capped opaque Aldis sight tube -> exterior-only CanopyFrameLegacy (clear hero cockpit view!)
        if _rgb_near(rgb, (22, 23, 27)) and ctr.z > 0.60 and mx.y < 0.25:
            d_grp["cockpit_interior"].append(isl)
            continue

        # Twin synchronized .303 Vickers Mk I + iron front sight
        if (_rgb_near(rgb, (37, 38, 44)) and ctr.z > 0.35) or (_rgb_near(rgb, (22, 23, 27)) and ctr.z > 0.50 and ctr.y > -0.25):
            d_grp["guns"].append(isl)
            continue

        # Forward varnished mahogany breech/deck fairing (`Camel hump`, rgb 82,73,44)
        if _rgb_near(rgb, (82, 73, 44)) and ctr.z > 0.20:
            d_grp["mahogany_deck"].append(isl)
            continue

        # Main tyres & PC10 wheel covers
        if _rgb_near(rgb, (35, 31, 25)) and mx.z < -0.80:
            d_grp["tyre_l" if ctr.x < 0 else "tyre_r"].append(isl)
            continue
        if _rgb_near(rgb, (63, 63, 33)) and mx.z < -0.85:
            d_grp["wheel_cover_l" if ctr.x < 0 else "wheel_cover_r"].append(isl)
            continue

        # Main undercarriage V-struts & spreader axle
        if mx.z < -0.35 and ctr.y > -0.40 and _rgb_any(rgb, ((22, 23, 27), (82, 73, 44), (142, 143, 147), (154, 156, 160))):
            if mn.x < -0.15 and mx.x > 0.15:
                d_grp["gear_axle"].append(isl)
            else:
                d_grp["gear_strut_l" if ctr.x < 0 else "gear_strut_r"].append(isl)
            continue

        # Wooden ash tail skid, rudder post & wingtip skids
        if _rgb_any(rgb, ((157, 115, 70), (201, 193, 175))):
            if ax > 2.5:
                d_grp["wingtip_skids"].append(isl)
            elif mn.z < -0.20:
                d_grp["tail_skid"].append(isl)
            else:
                d_grp["rudder_post"].append(isl)
            continue

        # Exterior cockpit rim/interior (hidden in hero cockpit view)
        if _rgb_near(rgb, (75, 50, 36)) and nf > 1000:
            d_grp["cockpit_coaming"].append(isl)
            continue
        if _rgb_any(rgb, ((75, 50, 36), (171, 118, 66), (143, 105, 58), (221, 216, 190))) or (
            -0.65 < ctr.y < 0.15 and ax < 0.40 and -0.48 < ctr.z < 0.60 and _rgb_near(rgb, (22, 23, 27))
        ):
            d_grp["cockpit_interior"].append(isl)
            continue

        d_grp["wires_horns"].append(isl)

    print(f"[{AIRCRAFT_ID}] Stripped {stripped_decals} floating 3D decal islands")
    assert stripped_decals >= 30, f"Expected >=30 stripped decals, got {stripped_decals}"

    for side_lbl, sgn in (("L", -1.0), ("R", 1.0)):
        gpts = [p for isl in d_grp["guns"] for p in isl["coords"] if p.x * sgn > 0.06 and p.y > 0.30]
        if gpts:
            y_m = max(p.y for p in gpts)
            tip = [p for p in gpts if p.y >= y_m - 0.05]
            mx_c = sum(p.x for p in tip) / len(tip)
            mz_c = sum(p.z for p in tip) / len(tip)
            print(f"[{AIRCRAFT_ID}] .303 Vickers {side_lbl} muzzle: Blender=({mx_c:+.4f}, {y_m:+.4f}, {mz_c:+.4f}) "
                  f"SimBody=[{y_m:+.4f}, {mx_c:+.4f}, {-mz_c:+.4f}]")

    # 5. Collections & original ADR-0015 PBR materials
    exterior = new_collection("Exterior")
    cockpit = new_collection("Cockpit")

    albedo_path = os.path.join(texture_dir, f"{AIRCRAFT_ID}_paint_albedo.png")
    normal_path = os.path.join(texture_dir, f"{AIRCRAFT_ID}_camo_normal.png")
    orm_path = os.path.join(texture_dir, f"{AIRCRAFT_ID}_camo_orm.png")
    ao_path = os.path.join(texture_dir, f"{AIRCRAFT_ID}_camo_ao.png")

    ensure_placeholder_png(albedo_path, (0.24, 0.22, 0.14, 1.0))
    ensure_placeholder_png(normal_path, (0.5, 0.5, 1.0, 1.0))
    ensure_placeholder_png(orm_path, (1.0, 0.72, 0.04, 1.0))

    mats = {
        "airframe": image_material(
            "airframe", albedo_path, roughness=0.72, metallic=0.04,
            normal_path=normal_path, orm_path=orm_path,
        ),
        "dark": material("dark_metal", (0.07, 0.075, 0.08), roughness=0.48, metallic=0.74),
        "gun_metal": material("gun_metal", (0.09, 0.10, 0.11), roughness=0.38, metallic=0.86),
        "cyl_steel": material("rotary_steel", (0.16, 0.165, 0.17), roughness=0.44, metallic=0.84),
        "crankcase": material("rotary_crankcase", (0.46, 0.47, 0.48), roughness=0.36, metallic=0.86),
        "copper": material("copper_pipe", (0.56, 0.28, 0.12), roughness=0.34, metallic=0.88),
        "cowl_inner": material("cowl_inner", (0.26, 0.27, 0.28), roughness=0.52, metallic=0.76),
        "mahogany": material("varnished_mahogany", (0.24, 0.10, 0.042), roughness=0.32, metallic=0.04),
        "brass": material("brass_frame", (0.48, 0.34, 0.11), roughness=0.34, metallic=0.84),
        "prop_wood": material("prop_wood", (0.20, 0.095, 0.038), roughness=0.28, metallic=0.04),
        "tyre": material("tyre", (0.052, 0.052, 0.050), roughness=0.88, metallic=0.02),
        "wheel_pc10": material("wheel_pc10", (0.22, 0.20, 0.13), roughness=0.72, metallic=0.02),
        "metal_hub": material("metal_hub", (0.40, 0.41, 0.42), roughness=0.40, metallic=0.80),
        "wire": material("rigging_wire", (0.16, 0.17, 0.18), roughness=0.36, metallic=0.86),
        "wood_strut": material("wood_strut", (0.34, 0.20, 0.090), roughness=0.42, metallic=0.04),
        "wood_skid": material("wood_skid", (0.30, 0.20, 0.10), roughness=0.68, metallic=0.04),
        "glass": material("glass", (0.76, 0.86, 0.88), roughness=0.06, metallic=0.0, alpha=0.22),
        "cockpit_dark": material("cockpit_dark", (0.12, 0.115, 0.10), roughness=0.76, metallic=0.08),
        "leather": material("leather", (0.16, 0.085, 0.042), roughness=0.70, metallic=0.02),
    }

    # 6. Fuselage segments
    fuse_intact = make_mesh_from_islands(
        "FuselageIntactRef", fuse_isls, exterior, mats["airframe"],
        decimate_ratio=0.30, split_angle_deg=180.0, weld_dist=0.0015, part_tag=0,
    )
    bisect_y_segment(fuse_intact, fuse_intact, "FuselageFront", FUSELAGE_CUT_FRONT_Y, None, exterior, mats["airframe"], part_tag=0)
    bisect_y_segment(fuse_intact, fuse_intact, "FuselageCenter", FUSELAGE_CUT_REAR_Y, FUSELAGE_CUT_FRONT_Y, exterior, mats["airframe"], part_tag=0)
    bisect_y_segment(fuse_intact, fuse_intact, "FuselageRear", None, FUSELAGE_CUT_REAR_Y, exterior, mats["airframe"], part_tag=0)
    bpy.data.objects.remove(fuse_intact, do_unlink=True)

    # 7. Hinged control surfaces (ALL 4 ailerons + 2 elevators + rudder!)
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
            pivot=piv, decimate_ratio=decimate, split_angle_deg=38.0, weld_dist=0.001, part_tag=ptag,
        )

    build_hinged("AileronL", w_grp["aileron_l"], 0.22, ptag=4)
    build_hinged("AileronR", w_grp["aileron_r"], 0.22, ptag=4)
    build_hinged("AileronLowerL", w_grp["aileron_lower_l"], 0.22, ptag=4)
    build_hinged("AileronLowerR", w_grp["aileron_lower_r"], 0.22, ptag=4)
    build_hinged("ElevatorL", w_grp["elevator_l"], 0.24, ptag=2)
    build_hinged("ElevatorR", w_grp["elevator_r"], 0.24, ptag=2)

    rud_pts = [p for isl in rudder_isls for p in isl["coords"]]
    rudder_piv = Vector((0.0, -3.652, 0.5 * (min(p.z for p in rud_pts) + max(p.z for p in rud_pts))))
    kinematics_report["Rudder"] = {
        "pivot_blender": [round(rudder_piv.x, 4), round(rudder_piv.y, 4), round(rudder_piv.z, 4)],
        "axis_godot": [0.0, 1.0, 0.0],
    }
    make_mesh_from_islands(
        "Rudder", rudder_isls, exterior, mats["airframe"],
        pivot=rudder_piv, decimate_ratio=0.32, split_angle_deg=44.0, weld_dist=0.001, part_tag=3,
    )
    empty("FlapL", (-1.15, -0.70, -0.25), exterior)
    empty("FlapR", (1.15, -0.70, -0.25), exterior)

    print(f"[{AIRCRAFT_ID}] Measured control-surface hinges:")
    for k, v in kinematics_report.items():
        print(f"  {k:14s}: pivot_bl={v['pivot_blender']} axis_godot={v['axis_godot']}")

    # 8. Static painted airframe (`ExteriorStatic`: upper/lower wings, tailplane, fin, cowling)
    static_painted = [
        make_mesh_from_islands("UpperWing", w_grp["upper_wing"], exterior, mats["airframe"], decimate_ratio=0.22, split_angle_deg=44.0, part_tag=1),
        make_mesh_from_islands("LowerWing", w_grp["lower_wing"], exterior, mats["airframe"], decimate_ratio=0.22, split_angle_deg=44.0, part_tag=1),
        make_mesh_from_islands("Tailplane", w_grp["tailplane"], exterior, mats["airframe"], decimate_ratio=0.24, split_angle_deg=44.0, part_tag=2),
        make_mesh_from_islands("VerticalFin", fin_isls, exterior, mats["airframe"], decimate_ratio=0.35, split_angle_deg=44.0, part_tag=3),
        make_mesh_from_islands("EngineCowling", d_grp["cowling"], exterior, mats["airframe"], decimate_ratio=0.14, split_angle_deg=42.0, part_tag=6),
    ]
    join_meshes("ExteriorStatic", static_painted, exterior)

    # 9. Static unpainted hardware
    hw_parts = [
        make_mesh_from_islands("InterplaneAndCabaneStruts", strut_isls, exterior, mats["wood_strut"], split_angle_deg=42.0),
        make_mesh_from_islands("CowlingInner", d_grp["cowling_inner"], exterior, mats["cowl_inner"], decimate_ratio=0.20, split_angle_deg=45.0),
        make_mesh_from_islands("Firewall", d_grp["firewall"], exterior, mats["dark"], split_angle_deg=45.0),
        make_mesh_from_islands("TwinVickersAndAldis", d_grp["guns"], exterior, mats["gun_metal"], decimate_ratio=0.70, split_angle_deg=45.0),
        make_mesh_from_islands("WiresAndHorns", d_grp["wires_horns"], exterior, mats["wire"], decimate_ratio=0.60, split_angle_deg=55.0),
    ]
    if d_grp["mahogany_deck"]:
        hw_parts.append(make_mesh_from_islands("CamelMahoganyDeck", d_grp["mahogany_deck"], exterior, mats["mahogany"], split_angle_deg=42.0))
    if d_grp["gear_axle"]:
        hw_parts.append(make_mesh_from_islands("GearAxle", d_grp["gear_axle"], exterior, mats["metal_hub"], split_angle_deg=45.0))
    if d_grp["wingtip_skids"]:
        hw_parts.append(make_mesh_from_islands("WingtipSkids", d_grp["wingtip_skids"], exterior, mats["wood_skid"], split_angle_deg=45.0))
    if d_grp["rudder_post"]:
        hw_parts.append(make_mesh_from_islands("RudderPost", d_grp["rudder_post"], exterior, mats["wood_skid"], split_angle_deg=45.0))
    join_meshes("ExteriorHardware", hw_parts, exterior)

    # 10. Spinning Propeller + ENTIRE 9-cylinder Clerget 9B rotary engine block!
    prop_pts = [p for isl in prop_isls for p in isl["coords"]]
    prop_pivot = Vector((0.0, sum(p.y for p in prop_pts) / len(prop_pts), THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)
    prop_blade_isls = [i for i in prop_isls if i["n_faces"] > 120]
    prop_hub_isls = [i for i in prop_isls if i["n_faces"] <= 120]

    parent_keep(
        make_mesh_from_islands("PropBlades", prop_blade_isls, exterior, mats["prop_wood"], pivot=prop_pivot, decimate_ratio=0.38, split_angle_deg=40.0),
        prop_empty,
    )
    rotary_children = [
        make_mesh_from_islands("ClergetCyls", d_grp["rotary_cyls"], exterior, mats["cyl_steel"], pivot=prop_pivot, decimate_ratio=0.16, split_angle_deg=45.0),
        make_mesh_from_islands("ClergetCrankcase", d_grp["rotary_metal"], exterior, mats["crankcase"], pivot=prop_pivot, decimate_ratio=0.45, split_angle_deg=45.0),
        make_mesh_from_islands("ClergetIntakes", d_grp["rotary_copper"], exterior, mats["copper"], pivot=prop_pivot, decimate_ratio=0.55, split_angle_deg=45.0),
    ]
    if prop_hub_isls:
        rotary_children.append(make_mesh_from_islands("PropHub", prop_hub_isls, exterior, mats["metal_hub"], pivot=prop_pivot, split_angle_deg=42.0))
    parent_keep(join_meshes("ClergetRotaryBlock", rotary_children, exterior), prop_empty)

    # 11. Open-cockpit windscreen (`Canopy`) + exterior cockpit rim/interior (`CanopyFrameLegacy`)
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
    if d_grp["cockpit_interior"]:
        legacy_parts.append(make_mesh_from_islands("ExtCockpitDetails", d_grp["cockpit_interior"], exterior, mats["cockpit_dark"], decimate_ratio=0.45, split_angle_deg=45.0))
    join_meshes("CanopyFrameLegacy", legacy_parts, exterior)

    # 12. Fixed brakeless main undercarriage & ash tail skid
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

        strut_list = d_grp[f"gear_strut_{side}"]
        if strut_list:
            strut_pts = [p for isl in strut_list for p in isl["coords"]]
            gear_pivot = Vector((wheel_center.x, wheel_center.y, max(p.z for p in strut_pts)))
        else:
            gear_pivot = Vector((wheel_center.x, wheel_center.y, -0.35))
        gear_empty = empty(f"GearMain{suffix}", gear_pivot, exterior)
        if strut_list:
            parent_keep(
                make_mesh_from_islands(f"GearStruts{suffix}", strut_list, exterior, mats["wood_strut"], pivot=gear_pivot, split_angle_deg=42.0),
                gear_empty,
            )

        oleo_empty = empty(f"GearOleo{suffix}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        wheel_empty = empty(f"GearWheel{suffix}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)

        wheel_parts = [
            make_mesh_from_islands(f"Tyre{suffix}", d_grp[f"tyre_{side}"], exterior, mats["tyre"], pivot=wheel_center, decimate_ratio=0.28, split_angle_deg=45.0),
            make_mesh_from_islands(f"Cover{suffix}", d_grp[f"wheel_cover_{side}"], exterior, mats["wheel_pc10"], pivot=wheel_center, decimate_ratio=0.45, split_angle_deg=42.0),
        ]
        if d_grp[f"wheel_rim_{side}"]:
            wheel_parts.append(make_mesh_from_islands(f"Rim{suffix}", d_grp[f"wheel_rim_{side}"], exterior, mats["metal_hub"], pivot=wheel_center, decimate_ratio=0.45, split_angle_deg=42.0))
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
    build_legacy_cockpit_fallback(cockpit, mats, center_y=-0.26, floor_z=-0.14, panel_y=0.02, panel_z=0.38)
    empty("DamageSmokeAnchor", (0.0, 0.95, THRUST_Z + 0.02), exterior)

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

    # 15. Bake 2K Cycles AO + 4K geometry buffers and synthesize 4K PBR RFC PC10 Camel skin
    if not fast:
        cache_dir = os.path.expanduser(f"~/.cache/iron-skies/{AIRCRAFT_ID}/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, tag_prefix=AIRCRAFT_ID, size=4096)

        subprocess.run(
            ["python3", os.path.join(os.path.dirname(__file__), "build_sopwith_camel_skin.py"), cache_dir, texture_dir],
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
    scene["display_name"] = "Sopwith F.1 Camel"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "Sopwith F.1 Camel (RFC/RAF PC10 olive & mahogany 1917, CC0 mgg8 base)"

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
