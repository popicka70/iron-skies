"""Measured cockpit geometry gates. All dimensions are metres internally."""

from __future__ import annotations

import fnmatch
import math
import time
from typing import Iterable

import numpy as np

from .mesh import (
    BoxBVH,
    Mesh,
    TriangleBVH,
    authored_parts,
    section_dimensions,
    sample_surfaces,
    sample_vertices,
    triangle_normals,
)


THRESHOLDS = {
    "glazing_mm": 10.0,
    "mount_gap_mm": 5.0,
    "frame_glass_mm": 10.0,
    "frame_width_mm": 45.0,
    "frame_depth_mm": 35.0,
    "floating_mm": 5.0,
    "skin_mm": 5.0,
    "head_clearance_mm": 80.0,
    "sight_lateral_mm": 15.0,
    "sight_vertical_mm": 25.0,
    "panel_angle_deg": 25.0,
    "eye_clearance_mm": 100.0,
    "symmetry_mm": 10.0,
}


def game_eye_to_blender(aft_m: float, eye_height_m: float) -> np.ndarray:
    """Convert Main.cs's Godot `(right, up, aft)` eye to Blender `(X, Y, Z)`."""
    return np.array((0.0, -float(aft_m), float(eye_height_m)))


def _matches(name: str, patterns: Iterable[str]) -> bool:
    lowered = name.lower()
    return any(fnmatch.fnmatch(lowered, pattern.lower()) for pattern in patterns)


def _selected(meshes: list[Mesh], patterns: Iterable[str]) -> list[Mesh]:
    return [mesh for mesh in meshes if _matches(mesh.name, patterns)]


def _result(name: str, failures: list[dict], details: dict, passed: bool | None = None) -> dict:
    return {
        "name": name,
        "pass": not failures if passed is None else passed,
        "failures": failures,
        "details": details,
    }


def _stats(values: np.ndarray) -> dict:
    if not len(values):
        return {"count": 0, "min_mm": None, "mean_mm": None, "p95_mm": None, "max_mm": None}
    mm = np.asarray(values, dtype=np.float64) * 1000.0
    return {
        "count": int(len(mm)),
        "min_mm": float(mm.min()),
        "mean_mm": float(mm.mean()),
        "p95_mm": float(np.percentile(mm, 95)),
        "max_mm": float(mm.max()),
    }


def check_glazing(cockpit: list[Mesh], canopy: list[Mesh], config: dict,
                  bvh_factory=TriangleBVH) -> dict:
    patterns = config.get("glazing", {}).get("objects", ["HoodPane", "ArmourPane", "QuarterPanes"])
    internal_patterns = config.get("glazing", {}).get("internal_objects", [])
    mount_patterns = config.get("glazing", {}).get("mount_objects", [])
    limit = float(config.get("thresholds", {}).get("glazing_mm", THRESHOLDS["glazing_mm"])) / 1000.0
    selected = _selected(cockpit, patterns)
    internal = _selected(cockpit, internal_patterns)
    tree = bvh_factory(canopy)
    mount_tree = bvh_factory(_selected(cockpit, mount_patterns)) if mount_patterns else None
    failures, objects = [], []
    for mesh in selected:
        is_internal = _matches(mesh.name, internal_patterns)
        mesh_tree = mount_tree if is_internal and mount_tree is not None else tree
        if is_internal and mesh_tree is None:
            failures.append({"part": mesh.name,
                             "message": "internal glazing has no authored mount classification"})
            continue
        distances = mesh_tree.distances(sample_vertices(mesh, 4096))
        stats = _stats(distances)
        objects.append({
            "name": mesh.name,
            "target": "mount" if is_internal else "exterior_canopy",
            "centroid_m": mesh.centroid.tolist(),
            **stats,
        })
        if stats["max_mm"] is not None and float(distances.max()) > limit:
            failures.append({
                "part": mesh.name,
                "measured_mm": stats["max_mm"],
                "threshold_mm": limit * 1000.0,
                "message": "glazing vertex is outside the exterior canopy surface",
            })
    mount_gaps = []
    for left_pattern, right_pattern in config.get("glazing", {}).get("mount_pairs", []):
        left = _selected(selected, [left_pattern])
        right = _selected(selected, [right_pattern])
        if not left or not right:
            failures.append({"part": f"{left_pattern} / {right_pattern}",
                             "message": "windscreen mount pair is not classified"})
            continue
        left_tree, right_tree = bvh_factory(left), bvh_factory(right)
        forward = left_tree.distances(np.concatenate([mesh.vertices for mesh in right])).min()
        backward = right_tree.distances(np.concatenate([mesh.vertices for mesh in left])).min()
        gap = float(max(forward, backward) * 1000.0)
        mount_gaps.append({"left": left_pattern, "right": right_pattern, "gap_mm": gap})
        gap_limit = float(config.get("thresholds", {}).get(
            "mount_gap_mm", 5.0))
        if gap > gap_limit:
            failures.append({"part": f"{left_pattern} / {right_pattern}",
                             "measured_mm": gap, "threshold_mm": gap_limit,
                             "message": "windscreen glazing mount gap exceeds 5 mm"})
    if not selected:
        failures.append({"part": "<none>", "message": "no exterior-meeting glazing classified"})
    return _result("glazing_fit", failures, {"objects": objects, "mount_gaps": mount_gaps})


def check_frames(islands: list[Mesh], canopy: list[Mesh], config: dict,
                 bvh_factory=TriangleBVH) -> dict:
    settings = config.get("frames", {})
    materials = settings.get("materials", ["*Frame*", "*Frame*"])
    objects = settings.get("objects", [])
    excluded = settings.get("excluded_objects", [])
    pane_patterns = config.get("glazing", {}).get("objects", ["HoodPane", "ArmourPane", "QuarterPanes"])
    limit = float(config.get("thresholds", {}).get(
        "frame_glass_mm", THRESHOLDS["frame_glass_mm"])) / 1000.0
    width_limit = float(config.get("thresholds", {}).get(
        "frame_width_mm", THRESHOLDS["frame_width_mm"])) / 1000.0
    depth_limit = float(config.get("thresholds", {}).get(
        "frame_depth_mm", THRESHOLDS["frame_depth_mm"])) / 1000.0
    documented = settings.get("documented_sections", {})
    internal_mounts = settings.get("internal_mounts", {})
    tree = bvh_factory(canopy)
    pane_box = np.array([np.array(m.vertices).min(axis=0) for m in canopy]).min(axis=0), np.array(
        [np.array(m.vertices).max(axis=0) for m in canopy]).max(axis=0)
    members, failures = [], []
    for island in islands:
        if _matches(island.name, excluded):
            continue
        if objects and not _matches(island.name, objects):
            continue
        materials_here = " ".join(island.material_names)
        if not objects and not _matches(materials_here, materials):
            continue
        width, depth = section_dimensions(island)
        target_pattern = next((
            pane_pattern for frame_pattern, pane_pattern in internal_mounts.items()
            if _matches(island.name, [frame_pattern])
        ), None)
        target_tree = (
            bvh_factory(_selected(islands, [target_pattern]))
            if target_pattern else tree
        )
        distances = target_tree.distances(sample_vertices(island, 128))
        near_glass = float(distances.min())
        mean_distance = float(distances.mean())
        p95_distance = float(np.percentile(distances, 95))
        centroid = island.centroid
        span = float(np.linalg.norm(island.vertices.max(axis=0) - island.vertices.min(axis=0)))
        inside_canopy_region = np.all(centroid >= pane_box[0] - 0.05) and np.all(
            centroid <= pane_box[1] + 0.05)
        if (span < 0.030 or not inside_canopy_region or near_glass > 0.12
                or (mean_distance > 0.035 and p95_distance > 0.050)):
            continue
        item = {
            "name": island.name,
            "materials": sorted(set(island.material_names)),
            "gap_mm": near_glass * 1000.0,
            "mean_glass_mm": mean_distance * 1000.0,
            "p95_glass_mm": p95_distance * 1000.0,
            "width_mm": width * 1000.0,
            "depth_mm": depth * 1000.0,
            "centroid_m": centroid.tolist(),
        }
        members.append(item)
        override = next((value for pattern, value in documented.items()
                         if _matches(island.name, [pattern])), None)
        allowed_width = float(override.get("width_mm", width_limit * 1000.0)) / 1000.0 \
            if override else width_limit
        allowed_depth = float(override.get("depth_mm", depth_limit * 1000.0)) / 1000.0 \
            if override else depth_limit
        if near_glass > limit:
            failures.append({"part": island.name, "measured_mm": near_glass * 1000.0,
                             "threshold_mm": limit * 1000.0,
                             "message": "frame inner face floats off the canopy"})
        if width > allowed_width:
            failures.append({"part": island.name, "measured_mm": width * 1000.0,
                             "threshold_mm": allowed_width * 1000.0,
                             "message": "frame section width exceeds its allowance"})
        if depth > allowed_depth:
            failures.append({"part": island.name, "measured_mm": depth * 1000.0,
                             "threshold_mm": allowed_depth * 1000.0,
                             "message": "frame section depth exceeds its allowance"})
    if not members:
        failures.append({"part": "<none>", "message": "no frame members classified near glazing"})
    return _result("frames_hug_glass", failures, {"members": members})


def check_floating(islands: list[Mesh], exterior: list[Mesh], config: dict,
                   bvh_factory=TriangleBVH) -> dict:
    limit = float(config.get("thresholds", {}).get(
        "floating_mm", THRESHOLDS["floating_mm"])) / 1000.0
    whitelist = config.get("floating", {}).get("whitelist", {})
    detail_patterns = config.get("floating", {}).get("detail_objects", [])
    minimum_span = float(config.get("floating", {}).get(
        "minimum_part_span_mm", 30.0)) / 1000.0
    skin = bvh_factory(exterior)
    lower = np.asarray([island.vertices.min(axis=0) for island in islands])
    upper = np.asarray([island.vertices.max(axis=0) for island in islands])
    boxes = BoxBVH(lower, upper)
    nearest_cockpit = [math.inf] * len(islands)
    nearest_skin = [math.inf] * len(islands)
    parents = list(range(len(islands)))
    large_trees = {}

    def find(item: int) -> int:
        while parents[item] != item:
            parents[item] = parents[parents[item]]
            item = parents[item]
        return item

    def union(left: int, right: int) -> None:
        a, b = find(left), find(right)
        if a != b:
            parents[b] = a

    for index, island in enumerate(islands):
        if _matches(island.name, detail_patterns):
            continue
        span = float(np.linalg.norm(
            island.vertices.max(axis=0) - island.vertices.min(axis=0)))
        if span < minimum_span:
            continue
        candidates = boxes.overlaps(lower[index] - limit, upper[index] + limit, index)
        for candidate in candidates:
            if find(index) == find(candidate):
                continue
            if len(island.vertices) <= len(islands[candidate].vertices):
                source, target = island, islands[candidate]
                target_index = candidate
            else:
                source, target = islands[candidate], island
                target_index = index
            tree = large_trees.get(target_index)
            if tree is None:
                tree = bvh_factory(target)
                if len(target.triangles) > 256:
                    large_trees[target_index] = tree
            samples = (
                source.centroid[None, :]
                if len(source.vertices) <= 16
                else sample_surfaces(source, 8)
            )
            gap = float(tree.distances(samples).min())
            nearest_cockpit[index] = min(nearest_cockpit[index], gap)
            nearest_cockpit[candidate] = min(nearest_cockpit[candidate], gap)
            if gap <= limit:
                union(index, candidate)

    component_counts = {}
    component_members = {}
    for index in range(len(islands)):
        root = find(index)
        component_counts[root] = component_counts.get(root, 0) + 1
        component_members.setdefault(root, []).append(index)
    supported_roots = {root for root, count in component_counts.items() if count > 1}
    for root, members in component_members.items():
        if root in supported_roots:
            continue
        representative = min(members, key=lambda index: len(islands[index].vertices))
        nearest_skin[root] = float(
            skin.distances(sample_surfaces(islands[representative], 8)).min())
        if nearest_skin[root] <= limit:
            supported_roots.add(root)
    supported = [find(index) in supported_roots for index in range(len(islands))]

    failures, offenders = [], []
    ignored_details = 0
    for index, island in enumerate(islands):
        if _matches(island.name, detail_patterns):
            ignored_details += 1
            continue
        span = float(np.linalg.norm(
            island.vertices.max(axis=0) - island.vertices.min(axis=0)))
        if span < minimum_span:
            ignored_details += 1
            continue
        skin_gap = nearest_skin[find(index)]
        gap = min(nearest_cockpit[index], skin_gap)
        whitelisted = next((reason for pattern, reason in whitelist.items()
                            if _matches(island.name, [pattern])), None)
        if gap > limit and not whitelisted and not supported[index]:
            offender = {
                "name": island.name,
                "centroid_m": island.centroid.tolist(),
                "gap_mm": gap * 1000.0,
                "nearest_cockpit_mm": nearest_cockpit[index] * 1000.0,
                "nearest_skin_mm": skin_gap * 1000.0,
            }
            offenders.append(offender)
            failures.append({"part": island.name, "measured_mm": gap * 1000.0,
                             "threshold_mm": limit * 1000.0,
                             "message": "connected island is unsupported"})
    offenders.sort(key=lambda offender: offender["gap_mm"], reverse=True)
    return _result("floating_parts", failures, {"offenders": offenders,
                                                "island_count": len(islands),
                                                "ignored_detail_count": ignored_details,
                                                "whitelisted_count": len(whitelist)})


def check_skin(cockpit: list[Mesh], exterior: list[Mesh], islands: list[Mesh],
               config: dict, bvh_factory=TriangleBVH) -> dict:
    limit = float(config.get("thresholds", {}).get(
        "skin_mm", THRESHOLDS["skin_mm"])) / 1000.0
    canopy_patterns = config.get("exterior", {}).get("canopy_objects", ["Canopy"])
    canopy_meshes = [mesh for mesh in exterior if _matches(mesh.name, canopy_patterns)]
    shell_meshes = [mesh for mesh in exterior if not _matches(mesh.name, canopy_patterns)]
    canopy = bvh_factory(canopy_meshes) if canopy_meshes else None
    shell = bvh_factory(shell_meshes if shell_meshes else exterior)
    hull = bvh_factory(exterior)
    viewpoints = config.get("skin", {}).get("viewpoints", [])
    if not viewpoints:
        bounds = np.concatenate([mesh.vertices for mesh in exterior])
        centre = (bounds.min(axis=0) + bounds.max(axis=0)) * 0.5
        radius = float(max(bounds.max(axis=0) - bounds.min(axis=0))) * 1.5
        viewpoints = []
        for azimuth in range(0, 360, 30):
            angle = math.radians(azimuth)
            for elevation in (-12.0, 28.0):
                direction = np.array((
                    math.cos(angle),
                    math.sin(angle),
                    math.sin(math.radians(elevation)),
                ))
                direction[:2] /= np.linalg.norm(direction[:2])
                viewpoints.append((centre + direction * radius).tolist())
    failures, penetrations = [], []
    exempt = dict(config.get("skin", {}).get("penetration_exceptions", {}))
    volume = config.get("skin", {}).get("intrusion_box")
    volume_min = np.asarray(volume["min_m"], dtype=np.float64) if volume else None
    volume_max = np.asarray(volume["max_m"], dtype=np.float64) if volume else None
    detail_patterns = config.get("floating", {}).get("detail_objects", [])
    for pattern in config.get("glazing", {}).get("objects", []):
        exempt.setdefault(f"{pattern}*", "external glazing is measured by the glazing-fit gate")
    for pattern in config.get("frames", {}).get("objects", []):
        exempt.setdefault(pattern, "canopy frame fit is measured by the frame gate")
    for island in islands:
        if any(_matches(island.name, [pattern]) for pattern in exempt):
            continue
        span = float(np.linalg.norm(
            island.vertices.max(axis=0) - island.vertices.min(axis=0)))
        if span < 0.03:
            continue
        if _matches(island.name, detail_patterns):
            continue
        samples = sample_vertices(island, 6)
        visible = []
        for point in samples:
            if (volume_min is not None
                    and np.all(point >= volume_min) and np.all(point <= volume_max)):
                continue
            if canopy is not None and canopy.inside(point):
                continue
            clearance = float(hull.nearest(point)[0])
            if clearance <= limit:
                continue
            for viewpoint in viewpoints:
                origin = np.asarray(viewpoint, dtype=np.float64)
                direction = point - origin
                distance = float(np.linalg.norm(direction))
                direction /= distance
                shell_hit = shell.ray_distance(origin, direction)
                canopy_hit = canopy.ray_distance(origin, direction) if canopy else math.inf
                if canopy_hit < distance - limit:
                    continue
                if shell_hit < distance - limit:
                    continue
                visible.append((clearance, point, np.asarray(viewpoint)))
        if visible:
            maximum, point, viewpoint = max(visible, key=lambda item: item[0])
            item = {
                "name": island.name,
                "centroid_m": island.centroid.tolist(),
                "penetration_mm": maximum * 1000.0,
                "visible_views": len(visible),
                "point_m": point.tolist(),
                "viewpoint_m": viewpoint.tolist(),
            }
            penetrations.append(item)
            failures.append({"part": island.name, "measured_mm": maximum * 1000.0,
                             "threshold_mm": limit * 1000.0,
                             "viewpoint_m": viewpoint.tolist(),
                             "message": "cockpit part is visible outside the exterior skin"})

    intrusion_failures = []
    intrusion_box = config.get("skin", {}).get("intrusion_box")
    intrusion_patterns = config.get("skin", {}).get("intrusion_objects", [])
    if intrusion_box is not None and intrusion_patterns:
        lower = np.asarray(intrusion_box["min_m"], dtype=np.float64)
        upper = np.asarray(intrusion_box["max_m"], dtype=np.float64)
        for mesh in _selected(exterior, intrusion_patterns):
            inside = np.all((mesh.vertices >= lower) & (mesh.vertices <= upper), axis=1)
            if inside.any():
                intrusion = {
                    "name": mesh.name,
                    "points": int(np.count_nonzero(inside)),
                    "centroid_m": mesh.vertices[inside].mean(axis=0).tolist(),
                }
                intrusion_failures.append(intrusion)
                failures.append({"part": mesh.name, "measured_mm": 0.0,
                                 "threshold_mm": limit * 1000.0,
                                 "message": "exterior geometry intrudes into the cockpit volume"})
    penetrations.sort(key=lambda item: item["penetration_mm"], reverse=True)
    return _result("skin_penetration", failures, {
        "cockpit_penetrations": penetrations,
        "exterior_intrusions": intrusion_failures,
        "viewpoint_count": len(viewpoints),
    })


def check_pilot(cockpit: list[Mesh], islands: list[Mesh], canopy: list[Mesh],
                config: dict, bvh_factory=TriangleBVH) -> dict:
    settings = config["pilot"]
    eye = np.asarray(settings["eye_m"], dtype=np.float64)
    frame_tree = bvh_factory([
        island for island in islands
        if _matches(" ".join(island.material_names), settings.get("frame_materials", ["*Frame*"]))
    ])
    canopy_tree = bvh_factory(canopy)
    cockpit_tree = bvh_factory(cockpit)
    failures, measurements = [], {}
    inside = canopy_tree.inside(eye)
    measurements["eye_inside_hood"] = inside
    if not inside:
        failures.append({"part": "pilot_eye", "message": "eye point is outside the hood volume"})

    canopy_clearance = float(canopy_tree.nearest(eye)[0])
    frame_clearance = float(frame_tree.nearest(eye)[0])
    measurements["head_clearance_mm"] = min(canopy_clearance, frame_clearance) * 1000.0
    if min(canopy_clearance, frame_clearance) * 1000.0 < THRESHOLDS["head_clearance_mm"]:
        failures.append({"part": "pilot_eye",
                         "measured_mm": min(canopy_clearance, frame_clearance) * 1000.0,
                         "threshold_mm": THRESHOLDS["head_clearance_mm"],
                         "message": "head clearance is below 80 mm"})

    reflector = _selected(cockpit, settings.get("reflector_objects", ["ReflectorPane"]))
    if not reflector:
        failures.append({"part": "ReflectorPane", "message": "reflector glazing is not classified"})
    else:
        centre = np.concatenate([mesh.vertices for mesh in reflector]).mean(axis=0)
        lateral = abs(float(centre[0] - eye[0])) * 1000.0
        vertical = abs(float(centre[2] - eye[2])) * 1000.0
        measurements["sight_lateral_mm"] = lateral
        measurements["sight_vertical_mm"] = vertical
        if lateral > THRESHOLDS["sight_lateral_mm"] or vertical > THRESHOLDS["sight_vertical_mm"]:
            failures.append({"part": "ReflectorPane", "measured_mm": max(lateral, vertical),
                             "threshold_mm": THRESHOLDS["sight_vertical_mm"],
                             "message": "reflector centre is not on the eye line"})

    panels = [
        island for island in islands
        if _matches(" ".join(island.material_names), settings.get("panel_materials", ["*Crackle*", "*Blind*"]))
    ]
    if not panels:
        failures.append({"part": "instrument_panel", "message": "instrument panel is not classified"})
    else:
        panel_vertices = np.concatenate([mesh.vertices for mesh in panels])
        panel_centre = panel_vertices.mean(axis=0)
        normals = np.concatenate([triangle_normals(mesh) for mesh in panels])
        dominant = np.sum(normals, axis=0)
        dominant /= max(float(np.linalg.norm(dominant)), 1e-12)
        to_eye = eye - panel_centre
        to_eye /= max(float(np.linalg.norm(to_eye)), 1e-12)
        dot = abs(float(np.dot(dominant, to_eye)))
        angle = math.degrees(math.acos(min(1.0, dot)))
        measurements["panel_face_angle_deg"] = angle
        measurements["panel_top_m"] = float(panel_vertices[:, 2].max())
        bow_z = float(settings["windscreen_bow_z_m"])
        measurements["windscreen_bow_z_m"] = bow_z
        if angle > THRESHOLDS["panel_angle_deg"]:
            failures.append({"part": "instrument_panel", "measured_deg": angle,
                             "threshold_deg": THRESHOLDS["panel_angle_deg"],
                             "message": "panel normal does not face the eye"})
        if panel_vertices[:, 2].max() > bow_z:
            failures.append({"part": "instrument_panel",
                             "measured_m": float(panel_vertices[:, 2].max()),
                             "threshold_m": bow_z,
                             "message": "panel crosses above the windscreen bow"})

    eye_clearance = float(cockpit_tree.nearest(eye)[0]) * 1000.0
    measurements["eye_clearance_mm"] = eye_clearance
    if eye_clearance < THRESHOLDS["eye_clearance_mm"]:
        failures.append({"part": "pilot_eye", "measured_mm": eye_clearance,
                         "threshold_mm": THRESHOLDS["eye_clearance_mm"],
                         "message": "cockpit geometry encroaches on the eye"})
    return _result("pilot_clearance_view", failures, measurements)


def check_symmetry(islands: list[Mesh], config: dict) -> dict:
    pairs = config.get("symmetry", {}).get("pairs", [])
    if not pairs:
        return _result("symmetry", [], {"enabled": False, "pairs": []})
    limit = float(config.get("thresholds", {}).get(
        "symmetry_mm", THRESHOLDS["symmetry_mm"])) / 1000.0
    failures, results = [], []
    by_name = {island.name: island for island in islands}
    for pair in pairs:
        left = next((mesh for name, mesh in by_name.items() if _matches(name, [pair["left"]])), None)
        right = next((mesh for name, mesh in by_name.items() if _matches(name, [pair["right"]])), None)
        if left is None or right is None:
            failures.append({"part": f"{pair['left']} / {pair['right']}",
                             "message": "symmetry pair did not resolve"})
            continue
        mirror = right.centroid * np.array((-1.0, 1.0, 1.0))
        error = float(np.linalg.norm(left.centroid - mirror))
        results.append({"left": left.name, "right": right.name, "error_mm": error * 1000.0})
        if error > limit:
            failures.append({"part": f"{left.name} / {right.name}",
                             "measured_mm": error * 1000.0,
                             "threshold_mm": limit * 1000.0,
                             "message": "mirrored components do not match"})
    return _result("symmetry", failures, {"enabled": True, "pairs": results})


def check_geometry(exterior: list[Mesh], cockpit: list[Mesh], config: dict,
                   bvh_factory=TriangleBVH,
                   part_registry: dict[int, str] | None = None) -> dict:
    started = time.perf_counter()
    canopy_patterns = config.get("exterior", {}).get("canopy_objects", ["Canopy"])
    hull_patterns = config.get("exterior", {}).get(
        "hull_objects", ["FuselageFront", "FuselageCenter", "FuselageRear", "Canopy"])
    canopy = _selected(exterior, canopy_patterns)
    hull = _selected(exterior, hull_patterns)
    print(f"cockpit-geometry: splitting {sum(len(mesh.triangles) for mesh in cockpit):,} triangles", flush=True)
    islands = authored_parts(cockpit, part_registry or {})
    print(f"cockpit-geometry: {len(islands)} authored parts ({time.perf_counter()-started:.2f}s)", flush=True)
    checks = []
    for function, args in (
        (check_glazing, (islands, canopy, config, bvh_factory)),
        (check_frames, (islands, canopy, config, bvh_factory)),
        (check_floating, (islands, hull, config, bvh_factory)),
        (check_skin, (cockpit, hull, islands, config, bvh_factory)),
        (check_pilot, (islands, islands, canopy, config, bvh_factory)),
        (check_symmetry, (islands, config)),
    ):
        check_started = time.perf_counter()
        check = function(*args)
        checks.append(check)
        check["duration_s"] = time.perf_counter() - check_started
        print(f"cockpit-geometry: {check['name']} {check['duration_s']:.2f}s", flush=True)
    failures = sum(len(check["failures"]) for check in checks)
    return {
        "aircraft": config.get("aircraft"),
        "pass": failures == 0,
        "failure_count": failures,
        "duration_s": time.perf_counter() - started,
        "thresholds": {**THRESHOLDS, **config.get("thresholds", {})},
        "checks": checks,
    }
