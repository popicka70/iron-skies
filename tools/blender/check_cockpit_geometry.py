"""Measured cockpit geometry gate for Blender-authored GLBs.

The wrapper only imports and serialises evaluated meshes. Every measurement is
implemented in ``tools/cockpit_geometry`` so it can be tested without Blender.
"""

from __future__ import annotations

import argparse
from bpy_extras.object_utils import world_to_camera_view
from pathlib import Path
import json
import os
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from check_cockpit_parts import geometry_hash  # noqa: E402
from cockpit_geometry.checks import check_geometry  # noqa: E402
from cockpit_geometry.config import load_config  # noqa: E402
from cockpit_geometry.mesh import Mesh, authored_parts  # noqa: E402
from cockpit_geometry import bar_ends, layout, see_through, sight_view  # noqa: E402
from cockpit_geometry.report import print_table, ranked_defects, write_json  # noqa: E402


AIRCRAFT = (
    "il2m3", "me163-b1a", "ho229-v3", "wellington-bx", "pe2", "il4", "hurricane-mk2b", "yak1", "yak9", "spitfire-mk2a", "spitfire-mk9", "spitfire-mk14", "tempest-v", "bf109-f2", "bf109-g6", "bf109-k4",
    "fw190-a8", "fw190-d9", "p51d-25", "p47b", "p47d-25", "typhoon-1b",
    "me262-a1a",
    "p38j",
    "p39q",
    "mosquito-fb6",
    "bf110-g4",
    "ar234-b2",
    "a20g",
    "ju87d",
    "ju88-a4",
    "b25j",
    "b26b",
    "he111-h16",
    "c47",
    "b17g",
    "b24j",
    "lancaster-b1",
    "halifax-b3",
    "ju52-3m",
    "la5fn",
    "la7",
    "yak3",
    "tu2",
    "i16",
    "hs129",
    "po2",
    "fokker-dr1",
    "albatros-dva",
    "nieuport-17",
    "sopwith-triplane",
    "sopwith-camel",
    "a6m2",
    "a6m5",
    "he177",
    "d3a1",
    "g4m1",
    "ki43",
    "mc202",
    "sm79",
    "cr42",
)


class BlenderBVH:
    """mathutils BVH adapter for the pure core's hot real-mesh queries."""

    def __init__(self, meshes: Mesh | list[Mesh]) -> None:
        values = [meshes] if isinstance(meshes, Mesh) else meshes
        vertices = []
        polygons = []
        offset = 0
        for mesh in values:
            vertices.extend(tuple(point) for point in mesh.vertices)
            polygons.extend(tuple(index + offset for index in triangle)
                            for triangle in mesh.triangles)
            offset += len(mesh.vertices)
        self.tree = BVHTree.FromPolygons(vertices, polygons, all_triangles=True)

    def nearest(self, point, exclude_identifier=None):
        location, normal, index, distance = self.tree.find_nearest(tuple(point))
        return (float("inf"), None) if location is None else (float(distance), int(index))

    def distances(self, points, exclude_identifier=None):
        return np.asarray([self.nearest(point)[0] for point in points])

    def signed_distance(self, point):
        location, normal, _, distance = self.tree.find_nearest(tuple(point))
        if location is None:
            return float("inf")
        point_vector = Vector(tuple(point))
        sign = 1.0 if (point_vector - location).dot(normal) >= 0.0 else -1.0
        return sign * float(distance)

    def ray_distance(self, origin, direction):
        hit, _, _, distance = self.tree.ray_cast(
            Vector(tuple(origin)), Vector(tuple(direction)).normalized())
        return float("inf") if hit is None else float(distance)

    def inside(self, point) -> bool:
        direction = Vector((1.0, 0.371, 0.157)).normalized()
        origin = Vector(tuple(point))
        count = 0
        for _ in range(256):
            location, _, _, _ = self.tree.ray_cast(origin, direction)
            if location is None:
                break
            count += 1
            origin = location + direction * 1e-5
        return count % 2 == 1


def reset() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_glb(path: Path) -> set[str]:
    before = set(bpy.data.objects)
    result = bpy.ops.import_scene.gltf(filepath=str(path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"could not import {path}: {result}")
    return {obj.name for obj in set(bpy.data.objects) - before}


def extract(names: set[str]) -> list[Mesh]:
    meshes = []
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for name in sorted(names):
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != "MESH":
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh(preserve_all_data_layers=True)
        temporary = mesh is not None
        if mesh is None:
            mesh = evaluated.data.copy()
        try:
            mesh.calc_loop_triangles()
            vertices = np.asarray([
                tuple(evaluated.matrix_world @ vertex.co) for vertex in mesh.vertices
            ], dtype=np.float64)
            triangles = np.asarray([
                tuple(triangle.vertices) for triangle in mesh.loop_triangles
            ], dtype=np.int64).reshape((-1, 3))
            material_indices = np.asarray([
                mesh.polygons[triangle.polygon_index].material_index
                for triangle in mesh.loop_triangles
            ], dtype=np.int64)
            normals = np.asarray([
                tuple(triangle.normal) for triangle in mesh.loop_triangles
            ], dtype=np.float64).reshape((-1, 3))
            materials = tuple(material.name for material in evaluated.data.materials
                              if material is not None)
            # Material slots may be sparse; keep the slot order expected by indices.
            if len(materials) < len(evaluated.data.materials):
                materials = tuple(material.name if material else "" for material in evaluated.data.materials)
            part_ids = None
            if "_PART_ID" in mesh.attributes:
                attribute = mesh.attributes["_PART_ID"]
                part_ids = np.empty(len(attribute.data), dtype=np.int64)
                attribute.data.foreach_get("value", part_ids)
            meshes.append(Mesh(
                name, vertices, triangles, materials, material_indices, normals, part_ids))
        finally:
            if temporary:
                evaluated.to_mesh_clear()
            else:
                bpy.data.meshes.remove(mesh)
    return meshes


def output_paths(aircraft: str, output: Path | None) -> tuple[Path, Path]:
    json_path = (output or ROOT / "build/cockpit_geometry" / f"{aircraft}.json").resolve()
    render_dir = json_path.parent / f"{aircraft}_diagnostics"
    return json_path, render_dir


def make_material(name: str, colour: tuple[float, float, float], emission: float = 0.0):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*colour, 1.0)
    material.use_nodes = True
    principled = material.node_tree.nodes.get("Principled BSDF")
    principled.inputs["Base Color"].default_value = (*colour, 1.0)
    principled.inputs["Emission Color"].default_value = (*colour, 1.0)
    principled.inputs["Emission Strength"].default_value = emission
    return material


def add_overlay(mesh: Mesh, material, collection) -> bpy.types.Object:
    data = bpy.data.meshes.new(f"Diagnostic {mesh.name}")
    data.from_pydata(mesh.vertices.tolist(), [], mesh.triangles.tolist())
    data.materials.append(material)
    obj = bpy.data.objects.new(f"Diagnostic {mesh.name}", data)
    collection.objects.link(obj)
    return obj


def point_camera(name: str, location, target) -> bpy.types.Object:
    data = bpy.data.cameras.new(name)
    camera = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(camera)
    camera.location = location
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
    data.lens = 28.0
    return camera


def render_diagnostics(
    report: dict,
    cockpit: list[Mesh],
    exterior_names: set[str],
    cockpit_names: set[str],
    config: dict,
    render_dir: Path,
    registry: dict[int, str],
) -> list[Path]:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    diagnostics = bpy.data.collections.new("Geometry diagnostics")
    scene.collection.children.link(diagnostics)
    red = make_material("Geometry offender", (0.95, 0.02, 0.02), 0.25)
    green = make_material("Frame <= 5 mm", (0.05, 0.85, 0.20), 0.15)
    amber = make_material("Frame 5-10 mm", (1.0, 0.55, 0.02), 0.15)
    hot = make_material("Frame > 10 mm", (1.0, 0.02, 0.0), 0.2)
    offenders = {defect["part"] for defect in report.get("ranked_defects", [])}
    for part in authored_parts(cockpit, registry):
        if part.name in offenders:
            add_overlay(part, red, diagnostics)

    bounds = np.concatenate([mesh.vertices for mesh in cockpit])
    lower, upper = bounds.min(axis=0), bounds.max(axis=0)
    centre = (lower + upper) * 0.5
    span = float(np.linalg.norm(upper - lower))
    eye = np.asarray(config["pilot"]["eye_m"], dtype=float)
    eye_target = eye + np.array((0.0, 2.0, 0.0))
    cameras = {
        "pilot": point_camera("Geometry pilot eye", eye, eye_target),
        "pilot_aft": point_camera("Geometry pilot eye aft", eye, eye - np.array((0.0, 2.0, 0.0))),
        "top": point_camera("Geometry top", (centre[0], centre[1], upper[2] + span * 0.9), centre),
        "side": point_camera("Geometry side", (lower[0] - span * 0.9, centre[1], centre[2]), centre),
    }
    bpy.context.view_layer.update()
    parts = authored_parts(cockpit, registry)
    by_name = {part.name: part for part in parts}
    for defect in report.get("ranked_defects", []):
        centroid = defect.get("centroid_m")
        if centroid is None and " / " in defect["part"]:
            names = [name.strip() for name in defect["part"].split(" / ")]
            positions = [by_name[name].centroid for name in names if name in by_name]
            if positions:
                centroid = np.mean(positions, axis=0).tolist()
        if centroid is None and defect["part"] in by_name:
            centroid = by_name[defect["part"]].centroid.tolist()
        if centroid is None:
            continue
        defect["centroid_m"] = centroid
        defect["projections"] = {}
        part_names = [name.strip() for name in defect["part"].split(" / ")]
        members = [by_name[name] for name in part_names if name in by_name]
        if defect["part"] in by_name:
            members = [by_name[defect["part"]]]
        vertices = np.concatenate([part.vertices for part in members]) if members else None
        crop_view = "pilot_aft" if centroid[1] < eye[1] - 0.05 else "pilot"
        defect["crop_view"] = crop_view
        defect["bounds"] = {}
        for view, camera in cameras.items():
            projected = world_to_camera_view(scene, camera, Vector(centroid))
            x = float(projected.x * scene.render.resolution_x)
            y = float((1.0 - projected.y) * scene.render.resolution_y)
            defect["projections"][view] = [x, y]
            if vertices is None:
                continue
            lower_point, upper_point = vertices.min(axis=0), vertices.max(axis=0)
            projected_corners = [
                world_to_camera_view(scene, camera, Vector((
                    upper_point[0] if x_index else lower_point[0],
                    upper_point[1] if y_index else lower_point[1],
                    upper_point[2] if z_index else lower_point[2],
                )))
                for x_index in (0, 1) for y_index in (0, 1) for z_index in (0, 1)
            ]
            xs = [point.x * scene.render.resolution_x for point in projected_corners]
            ys = [(1.0 - point.y) * scene.render.resolution_y for point in projected_corners]
            defect["bounds"][view] = [
                float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))
            ]
    paths = []
    original_visibility = {
        name: bpy.data.objects[name].hide_render
        for name in exterior_names | cockpit_names
        if bpy.data.objects.get(name) is not None
    }
    for view, camera in cameras.items():
        scene.camera = camera
        for name in original_visibility:
            if view in {"pilot", "pilot_aft"}:
                bpy.data.objects[name].hide_render = original_visibility[name]
            else:
                bpy.data.objects[name].hide_render = (
                    original_visibility[name] or name in exterior_names
                )
        path = render_dir / f"{view}.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        paths.append(path)
    for name, visible in original_visibility.items():
        bpy.data.objects[name].hide_render = visible
    return paths


def main() -> None:
    arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aircraft", required=True, choices=AIRCRAFT)
    parser.add_argument("--exterior", type=Path)
    parser.add_argument("--cockpit", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--strict-controls", action="store_true",
                        help="fail if ControlColumn is not exported as an independent node")
    parser.add_argument("--strict-bar-ends", action="store_true",
                        help="fail on [bar_ends] free ends even when [bar_ends].gate = false")
    parser.add_argument("--require-extended-see-through", action="store_true",
                        help="include extended forward/upward head positions in see_through.area_deg2")
    parser.add_argument("--max-mm", type=float, help=argparse.SUPPRESS)
    parser.add_argument("--gap-mm", type=float, help=argparse.SUPPRESS)
    options = parser.parse_args(arguments)
    aircraft = options.aircraft
    model = ROOT / "game/assets/aircraft" / aircraft / "model"
    exterior_path = options.exterior or model / f"{aircraft}_lod0.glb"
    # The shipped cockpit GLB carries no _PART_ID. The gate reads the gate-only
    # copy under build/cockpit_parts/ (which keeps the attribute) and cross-checks
    # that it describes exactly the same POSITION/index geometry as the shipped
    # player GLB, so every measurement below applies to what players load.
    cockpit_path = options.cockpit or ROOT / "build/cockpit_parts" / f"{aircraft}_cockpit.glb"
    shipped_path = model / f"{aircraft}_cockpit.glb"
    config_path = options.config or ROOT / "art/aircraft" / aircraft / "cockpit_geometry.toml"
    for path in (exterior_path, cockpit_path, shipped_path, config_path):
        if not path.is_file():
            raise SystemExit(f"missing {path}")
    gate_hash, _ = geometry_hash(cockpit_path)
    shipped_hash, _ = geometry_hash(shipped_path)
    if gate_hash != shipped_hash:
        raise SystemExit(
            f"{aircraft}: gate copy geometry != shipped GLB "
            f"({gate_hash} != {shipped_hash}); rebuild the cockpit first"
        )
    config = load_config(config_path)
    if options.strict_controls:
        config.setdefault("controls", {})["require_control_column"] = True
    if options.require_extended_see_through:
        config.setdefault("see_through", {})["require_extended_heads"] = True
    if options.max_mm is not None:
        config.setdefault("thresholds", {})["glazing_mm"] = options.max_mm
    if options.gap_mm is not None:
        config.setdefault("thresholds", {})["floating_mm"] = options.gap_mm
    if config.get("aircraft") != aircraft:
        raise SystemExit(f"{config_path}: aircraft does not match {aircraft}")

    reset()
    exterior_names = import_glb(exterior_path)
    exterior = extract(exterior_names)
    cockpit_names = import_glb(cockpit_path)
    cockpit = extract(cockpit_names)
    parts_path = shipped_path.with_name(
        shipped_path.name.replace(".glb", "_parts.json"))
    registry = {}
    if parts_path.is_file():
        with parts_path.open("r", encoding="utf-8") as stream:
            parts = json.load(stream)
        registry = {int(key): value for key, value in parts.get("parts", {}).items()}
    else:
        raise SystemExit(f"missing durable part provenance sidecar {parts_path}")
    report = check_geometry(exterior, cockpit, config, BlenderBVH, registry)
    report["ranked_defects"] = ranked_defects(report)
    report["defect_count"] = len(ranked_defects(report, limit=100_000))
    if "see_through" in config:  # reported for the loop cockpit-see-through, not a pass/fail check yet
        report["see_through"] = see_through.measure(
            cockpit, exterior, authored_parts(cockpit, registry), config, BlenderBVH)
        st = report["see_through"]
        ext_txt = f" (extended fwd/up: {st['extended_area_deg2']} deg2)" if "extended_area_deg2" in st else ""
        print(f"see-through: {st.get('area_deg2', st.get('reason'))} deg2{ext_txt}")
    if "sight_view" in config:  # for the loop cockpit-sight-view
        report["sight_view"] = sight_view.measure(authored_parts(cockpit, registry), exterior, config, BlenderBVH)
        print(f"sight view: {report['sight_view']}")
    if "bar_ends" in config:  # pass/fail unless [bar_ends].gate = false (report-only rollout)
        report["bar_ends"] = bar_ends.measure(authored_parts(cockpit, registry), config, BlenderBVH)
        bar_gated = bool(config["bar_ends"].get("gate", True)) or options.strict_bar_ends
        report["bar_ends"]["gated"] = bar_gated
        problems = report["bar_ends"].get("problems", 1)  # a config that matches no part is a failure too
        if bar_gated:
            report["failure_count"] += problems
            report["pass"] = report["pass"] and not problems
        print(f"bar ends ({'gated' if bar_gated else 'report-only'}): {report['bar_ends']}")
    if "layout" in config:  # pass/fail, and the metric of the loop cockpit-layout
        report["layout"] = layout.measure(authored_parts(cockpit, registry), config)
        report["failure_count"] += report["layout"]["problems"]
        report["pass"] = report["pass"] and not report["layout"]["problems"]
        print(f"layout: {report['layout']['problems']} of {report['layout']['values']} values off, "
              f"{report['layout']['excess_mm']} mm in total")
        for row in report["layout"]["off"]:
            print(f"  {row['item']} {row['key']}: {row['value']}, expected {row['expected']} (off {row['off_mm']} mm)")
    report["files"] = {
        "exterior": str(exterior_path.relative_to(ROOT)) if exterior_path.is_relative_to(ROOT)
        else str(exterior_path),
        "cockpit": str(cockpit_path.relative_to(ROOT)) if cockpit_path.is_relative_to(ROOT)
        else str(cockpit_path),
        "config": str(config_path.relative_to(ROOT)) if config_path.is_relative_to(ROOT)
        else str(config_path),
        "parts": str(parts_path.relative_to(ROOT)) if parts_path.is_relative_to(ROOT)
        else str(parts_path),
    }
    print_table(report)
    json_path, render_dir = output_paths(aircraft, options.output)
    if not options.no_render:
        renders = render_diagnostics(
            report, cockpit, exterior_names, cockpit_names, config, render_dir, registry)
        report["renders"] = [
            str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
            for path in renders
        ]
    write_json(report, json_path)
    if not options.no_render:
        import subprocess
        subprocess.run([
            "python3", str(ROOT / "tools/cockpit_geometry/crops.py"), str(json_path)
        ], check=True, env={"PATH": os.environ["PATH"]})
    print(f"wrote {json_path}")
    if not report["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
