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
    "sight_armour_penetration_mm": 1.5,
    "bridging_anchor_mm": 15.0,
    "max_skin_penetration_exceptions": 8,
    "bezel_overlap_mm": 1.5,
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


GLAZING_NODE_PATTERNS = ("HoodPane*", "QuarterPane*", "ArmourPane*")


def check_glazing(cockpit: list[Mesh], canopy: list[Mesh], config: dict,
                  bvh_factory=TriangleBVH,
                  raw_cockpit: list[Mesh] | None = None,
                  part_registry: dict[int, str] | None = None) -> dict:
    patterns = config.get("glazing", {}).get("objects", ["HoodPane", "ArmourPane", "QuarterPanes"])
    internal_patterns = config.get("glazing", {}).get("internal_objects", [])
    mount_patterns = config.get("glazing", {}).get("mount_objects", [])
    limit = float(config.get("thresholds", {}).get("glazing_mm", THRESHOLDS["glazing_mm"])) / 1000.0
    selected = _selected(cockpit, patterns)
    internal = _selected(cockpit, internal_patterns)
    tree = bvh_factory(canopy)
    mount_meshes = _selected(cockpit, mount_patterns) if mount_patterns else []
    mount_tree = bvh_factory(mount_meshes) if mount_meshes else None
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
    skipped_objects = []
    if raw_cockpit is not None:
        registry = part_registry or {}
        for raw_mesh in raw_cockpit:
            if not _matches(raw_mesh.name, GLAZING_NODE_PATTERNS):
                continue
            if raw_mesh.vertex_part_ids is not None and len(raw_mesh.vertex_part_ids):
                for sub in authored_parts([raw_mesh], registry):
                    if _matches(sub.name, patterns):
                        continue
                    distances = tree.distances(sample_vertices(sub, 4096))
                    stats = _stats(distances)
                    skipped_objects.append({
                        "name": sub.name,
                        "node": raw_mesh.name,
                        "centroid_m": sub.centroid.tolist(),
                        **stats,
                    })
                    failures.append({
                        "part": sub.name,
                        "node": raw_mesh.name,
                        "measured_mm": stats["max_mm"] if stats["max_mm"] is not None else 0.0,
                        "threshold_mm": limit * 1000.0,
                        "message": f"joined glazing part inside {raw_mesh.name} is absent from [glazing].objects",
                    })
                continue
            if not _matches(raw_mesh.name, patterns):
                distances = tree.distances(sample_vertices(raw_mesh, 4096))
                stats = _stats(distances)
                skipped_objects.append({
                    "name": raw_mesh.name,
                    "node": raw_mesh.name,
                    "centroid_m": raw_mesh.centroid.tolist(),
                    **stats,
                })
                failures.append({
                    "part": raw_mesh.name,
                    "message": f"{raw_mesh.name} present in cockpit GLB but absent from [glazing].objects",
                })
    return _result("glazing_fit", failures, {
        "objects": objects,
        "mount_gaps": mount_gaps,
        "skipped_objects": skipped_objects,
    })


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
            samples = sample_surfaces(source, 24)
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

    bridging_patterns = config.get("floating", {}).get(
        "bridging_objects", ["*gusset*", "*mullion*", "*hoop*", "*bow*", "*pillar*", "*strut*", "*brace*"])
    cantilever_patterns = config.get("floating", {}).get("cantilever_objects", [])
    anchor_limit = float(config.get("thresholds", {}).get(
        "bridging_anchor_mm", THRESHOLDS["bridging_anchor_mm"])) / 1000.0
    bridging_checked = 0
    for index, island in enumerate(islands):
        if _matches(island.name, detail_patterns):
            continue
        if cantilever_patterns and _matches(island.name, cantilever_patterns):
            continue
        if any(_matches(island.name, [pattern]) for pattern in whitelist):
            continue
        if not _matches(island.name, bridging_patterns):
            continue
        span = float(np.linalg.norm(
            island.vertices.max(axis=0) - island.vertices.min(axis=0)))
        if span < 0.05 or len(island.vertices) < 3:
            continue
        bridging_checked += 1
        pts = island.vertices
        centred = pts - island.centroid
        _, vecs = np.linalg.eigh(centred.T @ centred / len(centred))
        proj0 = centred @ vecs[:, 2]
        v_min = pts[int(np.argmin(proj0))]
        v_max = pts[int(np.argmax(proj0))]
        anchors = [v_min, v_max]
        if "gusset" in island.name.lower():
            line = v_max - v_min
            line_len = float(np.linalg.norm(line))
            if line_len > 1e-9:
                unit = line / line_len
                perp_dists = np.linalg.norm(np.cross(pts - v_min, unit), axis=1)
                anchors.append(pts[int(np.argmax(perp_dists))])
        worst_gap = 0.0
        worst_point = anchors[0]
        base_name = island.name.split(".")[0].lower()
        for pt in anchors:
            best = float(skin.nearest(pt)[0])
            for candidate in boxes.overlaps(pt - anchor_limit, pt + anchor_limit, index):
                cand_name = islands[candidate].name
                if _matches(cand_name, detail_patterns):
                    continue
                if _matches(cand_name, ["*flange bead*", "*hole flange*", "*hole bore*"]):
                    continue
                cand_base = cand_name.split(".")[0].lower()
                if cand_base.startswith(base_name + " ") or base_name.startswith(cand_base + " "):
                    continue
                target = islands[candidate]
                tree = large_trees.get(candidate)
                if tree is None:
                    tree = bvh_factory(target)
                    if len(target.triangles) > 256:
                        large_trees[candidate] = tree
                best = min(best, float(tree.nearest(pt)[0]))
            if best > worst_gap:
                worst_gap = best
                worst_point = pt
        if worst_gap > anchor_limit:
            offenders.append({
                "name": island.name,
                "centroid_m": worst_point.tolist(),
                "gap_mm": worst_gap * 1000.0,
                "nearest_cockpit_mm": worst_gap * 1000.0,
                "nearest_skin_mm": worst_gap * 1000.0,
            })
            failures.append({
                "part": island.name,
                "measured_mm": worst_gap * 1000.0,
                "threshold_mm": anchor_limit * 1000.0,
                "centroid_m": worst_point.tolist(),
                "message": "bridging frame/gusset has an unanchored free end",
            })

    offenders.sort(key=lambda offender: offender["gap_mm"], reverse=True)
    return _result("floating_parts", failures, {"offenders": offenders,
                                                "island_count": len(islands),
                                                "ignored_detail_count": ignored_details,
                                                "whitelisted_count": len(whitelist),
                                                "bridging_checked": bridging_checked})


def _box_leaves_hull(shell, low: np.ndarray, high: np.ndarray) -> list[float] | None:
    """First point on a side of the box that has no hull outboard of it (5 cm steps), or None."""
    for y in np.linspace(low[1], high[1], max(2, int((high[1] - low[1]) / 0.05) + 1)):
        for z in np.linspace(low[2], high[2], max(2, int((high[2] - low[2]) / 0.05) + 1)):
            for x, side in ((low[0], -1.0), (high[0], 1.0)):
                if not math.isfinite(shell.ray_distance(np.array((x, y, z)), np.array((side, 0.0, 0.0)))):
                    return [float(x), float(y), float(z)]
    return None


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
    user_exceptions = config.get("skin", {}).get("penetration_exceptions", {})
    max_exceptions = int(config.get("thresholds", {}).get(
        "max_skin_penetration_exceptions", THRESHOLDS["max_skin_penetration_exceptions"]))
    if len(user_exceptions) > max_exceptions:
        failures.append({
            "part": "skin.penetration_exceptions",
            "measured_count": len(user_exceptions),
            "threshold_count": max_exceptions,
            "message": f"penetration_exceptions ({len(user_exceptions)}) exceeds cap ({max_exceptions})",
        })
    exempt = dict(user_exceptions)
    volume = config.get("skin", {}).get("intrusion_box")
    volume_min = np.asarray(volume["min_m"], dtype=np.float64) if volume else None
    volume_max = np.asarray(volume["max_m"], dtype=np.float64) if volume else None
    # Boxes inside the hull: a part in them shows only through an opening such as a wheel bay, where the
    # cockpit floor and bulkheads (not known to this check) are in the way. A box that leaves the hull fails.
    inside = []
    for box in config.get("skin", {}).get("inside_boxes", []):
        low, high = np.asarray(box["min_m"], dtype=np.float64), np.asarray(box["max_m"], dtype=np.float64)
        outside = _box_leaves_hull(shell, low, high)
        if outside is None:
            inside.append((low, high))
        else:
            failures.append({"part": "skin.inside_boxes", "point_m": outside, "message": "inside box leaves the hull"})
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
            if any(np.all(point >= low) and np.all(point <= high) for low, high in inside):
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
        "penetration_exception_count": len(user_exceptions),
        "max_penetration_exceptions": max_exceptions,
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
    open_cockpit = bool(settings.get("open_cockpit", False))
    inside = canopy_tree.inside(eye)
    measurements["eye_inside_hood"] = inside
    if open_cockpit:
        measurements["open_cockpit"] = True
    elif not inside:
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
        angle_limit = float(config.get("thresholds", {}).get("panel_angle_deg", THRESHOLDS["panel_angle_deg"]))
        if angle > angle_limit:
            failures.append({"part": "instrument_panel", "measured_deg": angle,
                             "threshold_deg": angle_limit,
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


def _ray_y_hits(points: np.ndarray, tris: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Intersect line `p + t*(0,1,0)` against triangles; return `(t_min, t_max)` per point."""
    t_min = np.full(len(points), math.inf, dtype=np.float64)
    t_max = np.full(len(points), -math.inf, dtype=np.float64)
    if not len(points) or not len(tris):
        return t_min, t_max
    v0 = tris[:, 0]
    e1 = tris[:, 1] - v0
    e2 = tris[:, 2] - v0
    direction = np.array((0.0, 1.0, 0.0), dtype=np.float64)
    p = np.cross(direction, e2)
    det = np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-12
    inv = np.zeros_like(det)
    inv[ok] = 1.0 / det[ok]
    for idx, pt in enumerate(points):
        s = pt - v0
        u = np.einsum("ij,ij->i", s, p) * inv
        q = np.cross(s, e1)
        v = (q @ direction) * inv
        t = np.einsum("ij,ij->i", e2, q) * inv
        hit = ok & (u >= 0.0) & (v >= 0.0) & (u + v <= 1.0) & (t > -1.0) & (t < 2.0)
        if hit.any():
            t_min[idx] = float(t[hit].min())
            t_max[idx] = float(t[hit].max())
    return t_min, t_max


def check_sight_armour_clearance(cockpit: list[Mesh], islands: list[Mesh], config: dict) -> dict:
    """Fail when ReflectorPane or sight hardware pokes forward through ArmourPane."""
    armour_patterns = config.get("glazing", {}).get("armour_objects", ["ArmourPane"])
    armour_meshes = _selected(cockpit, armour_patterns) or _selected(islands, armour_patterns)
    if not armour_meshes:
        return _result("sight_armour_clearance", [], {"checked": False, "penetrations": []})

    armour_tris = np.concatenate([mesh.triangle_vertices for mesh in armour_meshes])
    if not len(armour_tris):
        return _result("sight_armour_clearance", [], {"checked": False, "penetrations": []})

    tol_mm = float(config.get("thresholds", {}).get(
        "sight_armour_penetration_mm", THRESHOLDS["sight_armour_penetration_mm"]))
    tol = tol_mm / 1000.0
    pilot_cfg = config.get("pilot", {})
    reflector_patterns = pilot_cfg.get("reflector_objects", ["ReflectorPane"])
    sight_patterns = pilot_cfg.get("sight_objects", [
        "*K-14*", "*Revi*", "*EZ 42*", "*Mk II*", "*Gunsight*",
        "*gunsight*", "*Sight body*", "*Sight head*", "*Collimator*",
    ])
    skip_patterns = [*armour_patterns, "HoodPane", "QuarterPanes", "CabinShadow*", *reflector_patterns]

    candidates: list[tuple[Mesh, bool]] = []
    for mesh in _selected(cockpit, reflector_patterns) or _selected(islands, reflector_patterns):
        candidates.append((mesh, True))
    for island in islands:
        if _matches(island.name, skip_patterns):
            continue
        if _matches(island.name, sight_patterns):
            candidates.append((island, False))

    failures, penetrations = [], []
    for mesh, is_reflector in candidates:
        if not len(mesh.vertices):
            continue
        t_min, t_max = _ray_y_hits(mesh.vertices, armour_tris)
        hit_min = t_min[np.isfinite(t_min)]
        if not len(hit_min):
            continue
        span = float(np.linalg.norm(mesh.vertices.max(axis=0) - mesh.vertices.min(axis=0)))
        if is_reflector and span < 0.025:
            # Tiny hidden unarmed-bomber reference quad: check against outer glass surface.
            hit_max = t_max[np.isfinite(t_max)]
            pen_m = float((-hit_max).max()) if len(hit_max) else 0.0
            limit_m = max(tol, 0.002)
        else:
            pen_m = float((-hit_min).max())
            limit_m = tol if is_reflector else max(tol, 0.002)
        if pen_m > limit_m:
            pen_mm = pen_m * 1000.0
            limit_mm = limit_m * 1000.0
            penetrations.append({
                "name": mesh.name,
                "penetration_mm": pen_mm,
                "centroid_m": mesh.centroid.tolist(),
            })
            failures.append({
                "part": mesh.name,
                "measured_mm": pen_mm,
                "threshold_mm": limit_mm,
                "centroid_m": mesh.centroid.tolist(),
                "message": "sight/reflector penetrates ArmourPane",
            })
    penetrations.sort(key=lambda item: item["penetration_mm"], reverse=True)
    return _result("sight_armour_clearance", failures, {"checked": True, "penetrations": penetrations})


def check_bezel_overlaps(islands: list[Mesh], config: dict) -> dict:
    """Detect coplanar instrument dial bezels that physically intersect."""
    panel_cfg = config.get("panel", {})
    bezel_patterns = panel_cfg.get("bezel_patterns", ["* bezel", "Bezel", "Bezel.*"])
    bezel_exclude = panel_cfg.get(
        "bezel_exclude", ["*colour bezel*", "*color bezel*", "*mirror bezel*", "*valve bezel*", "*ammunition*"])
    limit = float(config.get("thresholds", {}).get(
        "bezel_overlap_mm", THRESHOLDS["bezel_overlap_mm"])) / 1000.0

    parsed = []
    for island in islands:
        if not _matches(island.name, bezel_patterns) or _matches(island.name, bezel_exclude):
            continue
        if len(island.vertices) < 6:
            continue
        centre = island.centroid
        pts = island.vertices - centre
        _, vecs = np.linalg.eigh(pts.T @ pts / len(pts))
        normal = vecs[:, 0]
        axial = pts @ normal
        thickness = float(axial.max() - axial.min())
        in_plane = pts - np.outer(axial, normal)
        radius = float(np.percentile(np.linalg.norm(in_plane, axis=1), 98))
        if 0.014 <= radius <= 0.065 and thickness <= 0.045:
            token = island.name.split()[0].split(".")[0].lower()
            parsed.append((island, centre, normal, radius, token))

    failures, overlaps = [], []
    for i in range(len(parsed)):
        left, c1, n1, r1, tok1 = parsed[i]
        for j in range(i + 1, len(parsed)):
            right, c2, n2, r2, tok2 = parsed[j]
            delta = c2 - c1
            dist3 = float(np.linalg.norm(delta))
            if dist3 < 0.008 or (tok1 == tok2 and tok1 != "bezel" and dist3 < 0.015):
                continue
            if abs(float(np.dot(n1, n2))) <= 0.90:
                continue
            if abs(float(np.dot(delta, n1))) >= 0.025:
                continue
            d_plane = float(np.linalg.norm(delta - np.dot(delta, n1) * n1))
            overlap = (r1 + r2) - d_plane
            if overlap > limit:
                mid = ((c1 + c2) * 0.5).tolist()
                item = {
                    "name": f"{left.name} / {right.name}",
                    "overlap_mm": overlap * 1000.0,
                    "centroid_m": mid,
                }
                overlaps.append(item)
                failures.append({
                    "part": item["name"],
                    "measured_mm": overlap * 1000.0,
                    "threshold_mm": limit * 1000.0,
                    "centroid_m": mid,
                    "message": "dial bezels overlap",
                })
    overlaps.sort(key=lambda item: item["overlap_mm"], reverse=True)
    return _result("bezel_overlaps", failures, {"bezel_count": len(parsed), "overlaps": overlaps})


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
        (check_glazing, (islands, canopy, config, bvh_factory, cockpit, part_registry)),
        (check_frames, (islands, canopy, config, bvh_factory)),
        (check_floating, (islands, hull, config, bvh_factory)),
        (check_skin, (cockpit, hull, islands, config, bvh_factory)),
        (check_pilot, (islands, islands, canopy, config, bvh_factory)),
        (check_symmetry, (islands, config)),
        (check_sight_armour_clearance, (cockpit, islands, config)),
        (check_bezel_overlaps, (islands, config)),
    ):
        check_started = time.perf_counter()
        check = function(*args)
        checks.append(check)
        check["duration_s"] = time.perf_counter() - check_started
        print(f"cockpit-geometry: {check['name']} {check['duration_s']:.2f}s", flush=True)

    column_patterns = config.get("controls", {}).get("column_objects", ["ControlColumn"])
    has_control_column = bool(_selected(cockpit, column_patterns))
    warnings = []
    if not has_control_column:
        warnings.append("ControlColumn node not exported (stick/yoke is static inside CockpitStructure)")
        if config.get("controls", {}).get("require_control_column", False):
            checks.append(_result(
                "control_column_rig",
                [{"part": "ControlColumn", "message": "ControlColumn node not exported"}],
                {"exported": False},
            ))
    failures = sum(len(check["failures"]) for check in checks)
    return {
        "aircraft": config.get("aircraft"),
        "pass": failures == 0,
        "failure_count": failures,
        "duration_s": time.perf_counter() - started,
        "thresholds": {**THRESHOLDS, **config.get("thresholds", {})},
        "control_column_exported": has_control_column,
        "warnings": warnings,
        "checks": checks,
    }
