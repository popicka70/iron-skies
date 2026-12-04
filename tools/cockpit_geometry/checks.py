"""Measured cockpit geometry gates. All dimensions are metres internally."""

from __future__ import annotations

import fnmatch
import math
from typing import Iterable

import numpy as np

from .mesh import (
    Mesh,
    TriangleBVH,
    connected_islands,
    oriented_extents,
    sample_surfaces,
    sample_vertices,
    triangle_normals,
)


THRESHOLDS = {
    "glazing_mm": 10.0,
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


def _islands(meshes: list[Mesh]) -> list[Mesh]:
    result = []
    for mesh in meshes:
        result.extend(connected_islands(mesh))
    return result


def check_glazing(cockpit: list[Mesh], canopy: list[Mesh], config: dict) -> dict:
    patterns = config.get("glazing", {}).get("objects", ["HoodPane", "ArmourPane", "QuarterPanes"])
    limit = float(config.get("thresholds", {}).get("glazing_mm", THRESHOLDS["glazing_mm"])) / 1000.0
    selected = _selected(cockpit, patterns)
    tree = TriangleBVH(canopy)
    failures, objects = [], []
    for mesh in selected:
        distances = tree.distances(sample_vertices(mesh, 4096))
        stats = _stats(distances)
        objects.append({"name": mesh.name, **stats})
        if stats["max_mm"] is not None and float(distances.max()) > limit:
            failures.append({
                "part": mesh.name,
                "measured_mm": stats["max_mm"],
                "threshold_mm": limit * 1000.0,
                "message": "glazing vertex is outside the exterior canopy surface",
            })
    if not selected:
        failures.append({"part": "<none>", "message": "no exterior-meeting glazing classified"})
    return _result("glazing_fit", failures, {"objects": objects})


def check_frames(islands: list[Mesh], canopy: list[Mesh], config: dict) -> dict:
    settings = config.get("frames", {})
    materials = settings.get("materials", ["*Frame*", "*Frame*"])
    pane_patterns = config.get("glazing", {}).get("objects", ["HoodPane", "ArmourPane", "QuarterPanes"])
    limit = float(config.get("thresholds", {}).get(
        "frame_glass_mm", THRESHOLDS["frame_glass_mm"])) / 1000.0
    width_limit = float(config.get("thresholds", {}).get(
        "frame_width_mm", THRESHOLDS["frame_width_mm"])) / 1000.0
    depth_limit = float(config.get("thresholds", {}).get(
        "frame_depth_mm", THRESHOLDS["frame_depth_mm"])) / 1000.0
    documented = settings.get("documented_sections", {})
    tree = TriangleBVH(canopy)
    pane_box = np.array([np.array(m.vertices).min(axis=0) for m in canopy]).min(axis=0), np.array(
        [np.array(m.vertices).max(axis=0) for m in canopy]).max(axis=0)
    members, failures = [], []
    for island in islands:
        materials_here = " ".join(island.material_names)
        if not _matches(materials_here, materials):
            continue
        extents = oriented_extents(island)
        width, depth = float(extents[1]), float(extents[0])
        distances = tree.distances(sample_vertices(island, 128))
        near_glass = float(distances.min())
        centroid = island.centroid
        inside_canopy_region = np.all(centroid >= pane_box[0] - 0.05) and np.all(
            centroid <= pane_box[1] + 0.05)
        if not inside_canopy_region or near_glass > 0.12:
            continue
        item = {
            "name": island.name,
            "materials": sorted(set(island.material_names)),
            "gap_mm": near_glass * 1000.0,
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


def check_floating(islands: list[Mesh], exterior: list[Mesh], config: dict) -> dict:
    limit = float(config.get("thresholds", {}).get(
        "floating_mm", THRESHOLDS["floating_mm"])) / 1000.0
    whitelist = config.get("floating", {}).get("whitelist", {})
    identifiers = np.concatenate([np.full(len(island.triangles), index)
                                  for index, island in enumerate(islands)])
    tree = TriangleBVH(islands, identifiers)
    skin = TriangleBVH(exterior)
    nearest_cockpit = []
    nearest_skin = []
    parents = list(range(len(islands)))
    exterior_supported = set()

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
        samples = sample_surfaces(island, 96)
        island_gap = math.inf
        skin_gap = float(skin.distances(samples).min())
        for point in samples:
            distance, triangle_index = tree.nearest(point, exclude_identifier=index)
            island_gap = min(island_gap, distance)
            if distance <= limit and triangle_index is not None:
                union(index, int(tree.identifiers[triangle_index]))
        nearest_cockpit.append(island_gap)
        nearest_skin.append(skin_gap)
        if skin_gap <= limit:
            exterior_supported.add(index)

    anchored_roots = {find(index) for index in exterior_supported}
    component_counts = {}
    for index in range(len(islands)):
        root = find(index)
        component_counts[root] = component_counts.get(root, 0) + 1
    supported = [
        find(index) in anchored_roots or component_counts[find(index)] > 1
        for index in range(len(islands))
    ]

    failures, offenders = [], []
    for index, island in enumerate(islands):
        gap = min(nearest_cockpit[index], nearest_skin[index])
        whitelisted = next((reason for pattern, reason in whitelist.items()
                            if _matches(island.name, [pattern])), None)
        if gap > limit and not whitelisted and not supported[index]:
            offender = {
                "name": island.name,
                "centroid_m": island.centroid.tolist(),
                "gap_mm": gap * 1000.0,
                "nearest_cockpit_mm": nearest_cockpit[index] * 1000.0,
                "nearest_skin_mm": nearest_skin[index] * 1000.0,
            }
            offenders.append(offender)
            failures.append({"part": island.name, "measured_mm": gap * 1000.0,
                             "threshold_mm": limit * 1000.0,
                             "message": "connected island is unsupported"})
    offenders.sort(key=lambda offender: offender["gap_mm"], reverse=True)
    return _result("floating_parts", failures, {"offenders": offenders,
                                                "island_count": len(islands),
                                                "whitelisted_count": len(whitelist)})


def check_skin(cockpit: list[Mesh], exterior: list[Mesh], islands: list[Mesh],
               config: dict) -> dict:
    limit = float(config.get("thresholds", {}).get(
        "skin_mm", THRESHOLDS["skin_mm"])) / 1000.0
    hull = TriangleBVH(exterior)
    failures, penetrations = [], []
    exempt = config.get("skin", {}).get("penetration_exceptions", {})
    for island in islands:
        if any(_matches(island.name, [pattern]) for pattern in exempt):
            continue
        samples = sample_vertices(island, 96)
        outside = np.array([not hull.inside(point) for point in samples], dtype=bool)
        if outside.any():
            distances = hull.distances(samples[outside])
            maximum = float(distances.max())
            if maximum > limit:
                item = {
                    "name": island.name,
                    "centroid_m": island.centroid.tolist(),
                    "penetration_mm": maximum * 1000.0,
                }
                penetrations.append(item)
                failures.append({"part": island.name, "measured_mm": maximum * 1000.0,
                                 "threshold_mm": limit * 1000.0,
                                 "message": "cockpit geometry lies outside the exterior skin"})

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
    })


def check_pilot(cockpit: list[Mesh], islands: list[Mesh], canopy: list[Mesh],
                config: dict) -> dict:
    settings = config["pilot"]
    eye = np.asarray(settings["eye_m"], dtype=np.float64)
    frame_tree = TriangleBVH([
        island for island in islands
        if _matches(" ".join(island.material_names), settings.get("frame_materials", ["*Frame*"]))
    ])
    canopy_tree = TriangleBVH(canopy)
    cockpit_tree = TriangleBVH(cockpit)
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


def check_geometry(exterior: list[Mesh], cockpit: list[Mesh], config: dict) -> dict:
    canopy_patterns = config.get("exterior", {}).get("canopy_objects", ["Canopy"])
    hull_patterns = config.get("exterior", {}).get(
        "hull_objects", ["FuselageFront", "FuselageCenter", "FuselageRear", "Canopy"])
    canopy = _selected(exterior, canopy_patterns)
    hull = _selected(exterior, hull_patterns)
    islands = _islands(cockpit)
    checks = [
        check_glazing(cockpit, canopy, config),
        check_frames(islands, canopy, config),
        check_floating(islands, hull, config),
        check_skin(cockpit, hull, islands, config),
        check_pilot(cockpit, islands, canopy, config),
        check_symmetry(islands, config),
    ]
    failures = sum(len(check["failures"]) for check in checks)
    return {
        "aircraft": config.get("aircraft"),
        "pass": failures == 0,
        "failure_count": failures,
        "thresholds": {**THRESHOLDS, **config.get("thresholds", {})},
        "checks": checks,
    }
