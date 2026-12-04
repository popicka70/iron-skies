"""Small numpy-only triangle mesh and BVH primitives."""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np


@dataclass
class Mesh:
    name: str
    vertices: np.ndarray
    triangles: np.ndarray
    materials: tuple[str, ...] = ()
    material_indices: np.ndarray | None = None
    normals: np.ndarray | None = None
    vertex_part_ids: np.ndarray | None = None

    def __post_init__(self) -> None:
        self.vertices = np.asarray(self.vertices, dtype=np.float64).reshape((-1, 3))
        self.triangles = np.asarray(self.triangles, dtype=np.int64).reshape((-1, 3))
        if self.material_indices is None:
            self.material_indices = np.zeros(len(self.triangles), dtype=np.int64)
        else:
            self.material_indices = np.asarray(self.material_indices, dtype=np.int64)
        if self.normals is not None:
            self.normals = np.asarray(self.normals, dtype=np.float64).reshape((-1, 3))
        if self.vertex_part_ids is not None:
            self.vertex_part_ids = np.asarray(self.vertex_part_ids, dtype=np.int64)

    @property
    def material_names(self) -> tuple[str, ...]:
        if not self.materials:
            return ("",)
        return tuple(self.materials[index] for index in self.material_indices)

    @property
    def triangle_vertices(self) -> np.ndarray:
        return self.vertices[self.triangles]

    @property
    def centroid(self) -> np.ndarray:
        return self.vertices.mean(axis=0) if len(self.vertices) else np.zeros(3)


def connected_islands(mesh: Mesh, prefix: str | None = None) -> list[Mesh]:
    """Split a mesh by face topology, preserving per-face materials and normals."""
    if not len(mesh.triangles):
        return []
    parents = list(range(len(mesh.vertices)))

    def find(item: int) -> int:
        while parents[item] != item:
            parents[item] = parents[parents[item]]
            item = parents[item]
        return item

    def union(left: int, right: int) -> None:
        a, b = find(left), find(right)
        if a != b:
            parents[b] = a

    for a, b, c in mesh.triangles:
        union(int(a), int(b))
        union(int(b), int(c))

    groups: dict[int, list[int]] = {}
    for face_index, face in enumerate(mesh.triangles):
        groups.setdefault(find(int(face[0])), []).append(face_index)

    islands = []
    stem = prefix or mesh.name
    for number, face_indices in enumerate(groups.values()):
        old_vertices = np.unique(mesh.triangles[face_indices])
        mapping = np.full(len(mesh.vertices), -1, dtype=np.int64)
        mapping[old_vertices] = np.arange(len(old_vertices))
        triangles = mapping[mesh.triangles[face_indices]]
        material_indices = mesh.material_indices[face_indices]
        normals = mesh.normals[face_indices] if mesh.normals is not None else None
        islands.append(Mesh(
            f"{stem}#{number + 1:04d}",
            mesh.vertices[old_vertices],
            triangles,
            mesh.materials,
            material_indices,
            normals,
        ))
    islands.sort(key=lambda island: tuple(island.centroid.tolist()))
    return islands


def authored_parts(meshes: list[Mesh], registry: dict[int, str]) -> list[Mesh]:
    """Partition joined export nodes by their stable pre-join provenance IDs."""
    parts = []
    for mesh in meshes:
        if mesh.vertex_part_ids is None or not len(mesh.vertex_part_ids):
            parts.append(mesh)
            continue
        triangle_ids = mesh.vertex_part_ids[mesh.triangles]
        face_ids = np.median(triangle_ids, axis=1).astype(np.int64)
        for part_id in np.unique(face_ids):
            face_indices = np.flatnonzero(face_ids == part_id)
            old_vertices = np.unique(mesh.triangles[face_indices])
            remap = np.full(len(mesh.vertices), -1, dtype=np.int64)
            remap[old_vertices] = np.arange(len(old_vertices))
            parts.append(Mesh(
                registry.get(int(part_id), f"part-{part_id}"),
                mesh.vertices[old_vertices],
                remap[mesh.triangles[face_indices]],
                mesh.materials,
                mesh.material_indices[face_indices],
                mesh.normals[face_indices] if mesh.normals is not None else None,
                np.full(len(old_vertices), int(part_id), dtype=np.int64),
            ))
    return parts


def point_triangle_distance(point: np.ndarray, triangle: np.ndarray) -> float:
    """Closest distance to a filled 3-D triangle (Real-Time Collision Detection)."""
    a, b, c = triangle
    ab, ac, ap = b - a, c - a, point - a
    if np.linalg.norm(np.cross(ab, ac)) <= 1e-20:
        distances = []
        for start, end in ((a, b), (b, c), (c, a)):
            edge = end - start
            denominator = float(np.dot(edge, edge))
            t = 0.0 if denominator == 0.0 else float(np.dot(point - start, edge) / denominator)
            distances.append(float(np.linalg.norm(point - (start + np.clip(t, 0.0, 1.0) * edge))))
        return min(distances)
    d1, d2 = np.dot(ab, ap), np.dot(ac, ap)
    if d1 <= 0.0 and d2 <= 0.0:
        return float(np.linalg.norm(ap))

    bp = point - b
    d3, d4 = np.dot(ab, bp), np.dot(ac, bp)
    if d3 >= 0.0 and d4 <= d3:
        return float(np.linalg.norm(bp))

    vc = d1 * d4 - d3 * d2
    if vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
        v = 0.0 if d1 == d3 else d1 / (d1 - d3)
        return float(np.linalg.norm(point - (a + v * ab)))

    cp = point - c
    d5, d6 = np.dot(ab, cp), np.dot(ac, cp)
    if d6 >= 0.0 and d5 <= d6:
        return float(np.linalg.norm(cp))

    vb = d5 * d2 - d1 * d6
    if vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
        w = 0.0 if d2 == d6 else d2 / (d2 - d6)
        return float(np.linalg.norm(point - (a + w * ac)))

    va = d3 * d6 - d5 * d4
    if va <= 0.0 and d4 - d3 >= 0.0 and d5 - d6 >= 0.0:
        w = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        return float(np.linalg.norm(point - (b + w * (c - b))))

    denom = 1.0 / (va + vb + vc)
    v, w = vb * denom, vc * denom
    return float(np.linalg.norm(point - (a + ab * v + ac * w)))


class TriangleBVH:
    """Median-split surface BVH with optional per-triangle identities."""

    def __init__(
        self,
        meshes: Mesh | list[Mesh],
        identifiers: np.ndarray | list[int] | None = None,
        leaf_size: int = 8,
    ) -> None:
        mesh_list = [meshes] if isinstance(meshes, Mesh) else meshes
        triangle_chunks = [mesh.triangle_vertices for mesh in mesh_list]
        self.triangles = np.concatenate(triangle_chunks) if triangle_chunks else np.empty((0, 3, 3))
        if identifiers is None:
            self.identifiers = np.concatenate([
                np.full(len(chunk), index, dtype=np.int64)
                for index, chunk in enumerate(triangle_chunks)
            ]) if triangle_chunks else np.empty(0, dtype=np.int64)
        else:
            self.identifiers = np.asarray(identifiers, dtype=np.int64)
        self.minimum = self.triangles.min(axis=1)
        self.maximum = self.triangles.max(axis=1)
        self.leaf_size = leaf_size
        self.nodes: list[tuple[np.ndarray, np.ndarray, np.ndarray | None, int | None, int | None]] = []
        indices = np.arange(len(self.triangles), dtype=np.int64)
        self.root = self._build(indices)

    def _build(self, indices: np.ndarray) -> int | None:
        if not len(indices):
            return None
        lower = self.minimum[indices].min(axis=0)
        upper = self.maximum[indices].max(axis=0)
        node = len(self.nodes)
        self.nodes.append((lower, upper, None, None, None))
        if len(indices) <= self.leaf_size:
            self.nodes[node] = (lower, upper, indices, None, None)
            return node
        extent = upper - lower
        axis = int(np.argmax(extent))
        centres = (self.minimum[indices, axis] + self.maximum[indices, axis]) * 0.5
        order = np.argsort(centres)
        middle = len(order) // 2
        left = self._build(indices[order[:middle]])
        right = self._build(indices[order[middle:]])
        self.nodes[node] = (lower, upper, None, left, right)
        return node

    @staticmethod
    def _box_distance(point: np.ndarray, lower: np.ndarray, upper: np.ndarray) -> float:
        delta = np.maximum(np.maximum(lower - point, point - upper), 0.0)
        return float(np.dot(delta, delta))

    def nearest(self, point: np.ndarray, exclude_identifier: int | None = None) -> tuple[float, int | None]:
        if self.root is None:
            return math.inf, None
        point = np.asarray(point, dtype=np.float64)
        best = math.inf
        best_index = None
        stack = [self.root]
        while stack:
            node = stack.pop()
            lower, upper, leaves, left, right = self.nodes[node]
            if self._box_distance(point, lower, upper) > best * best:
                continue
            if leaves is not None:
                for triangle_index in leaves:
                    if exclude_identifier is not None and self.identifiers[triangle_index] == exclude_identifier:
                        continue
                    distance = point_triangle_distance(point, self.triangles[triangle_index])
                    if distance < best:
                        best = distance
                        best_index = int(triangle_index)
                continue
            children = [left, right]
            children = sorted(
                (child for child in children if child is not None),
                key=lambda child: self._box_distance(
                    point, self.nodes[child][0], self.nodes[child][1]),
                reverse=True,
            )
            stack.extend(children)
        return best, best_index

    def signed_distance(self, point: np.ndarray) -> float:
        distance, triangle_index = self.nearest(point)
        if triangle_index is None:
            return math.inf
        triangle = self.triangles[triangle_index]
        normal = np.cross(triangle[1] - triangle[0], triangle[2] - triangle[0])
        length = float(np.linalg.norm(normal))
        if length == 0.0:
            return distance
        normal /= length
        projection = float(np.dot(np.asarray(point) - triangle[0], normal))
        return abs(projection) if projection >= 0.0 else -distance

    def distances(self, points: np.ndarray, exclude_identifier: int | None = None) -> np.ndarray:
        return np.asarray([
            self.nearest(point, exclude_identifier)[0] for point in np.asarray(points)
        ])

    def ray_intersections(self, origin: np.ndarray) -> int:
        """Count distinct intersections for an oblique ray (inside/outside parity)."""
        direction = np.array((1.0, 0.371, 0.157))
        direction /= np.linalg.norm(direction)
        origin = np.asarray(origin, dtype=np.float64)
        intersections = []

        def hits_box(lower: np.ndarray, upper: np.ndarray) -> bool:
            inverse = np.divide(
                1.0, direction, out=np.full(3, np.inf), where=direction != 0.0)
            near = (lower - origin) * inverse
            far = (upper - origin) * inverse
            enter = np.minimum(near, far).max()
            leave = np.maximum(near, far).min()
            return leave >= max(enter, 1e-9)

        candidates = []
        stack = [self.root] if self.root is not None else []
        while stack:
            node = stack.pop()
            lower, upper, leaves, left, right = self.nodes[node]
            if not hits_box(lower, upper):
                continue
            if leaves is not None:
                candidates.extend(leaves)
            else:
                if left is not None:
                    stack.append(left)
                if right is not None:
                    stack.append(right)
        for index in candidates:
            triangle = self.triangles[index]
            edge1, edge2 = triangle[1] - triangle[0], triangle[2] - triangle[0]
            cross = np.cross(direction, edge2)
            determinant = np.dot(edge1, cross)
            if abs(determinant) < 1e-12:
                continue
            inverse = 1.0 / determinant
            offset = origin - triangle[0]
            u = inverse * np.dot(offset, cross)
            if u < 0.0 or u > 1.0:
                continue
            q = np.cross(offset, edge1)
            v = inverse * np.dot(direction, q)
            if v < 0.0 or u + v > 1.0:
                continue
            distance = inverse * np.dot(edge2, q)
            if distance > 1e-9:
                intersections.append(round(float(distance), 7))
        return len(set(intersections))

    def inside(self, point: np.ndarray) -> bool:
        return self.ray_intersections(point) % 2 == 1

    def ray_distance(self, origin: np.ndarray, direction: np.ndarray) -> float:
        direction = np.asarray(direction, dtype=np.float64)
        length = float(np.linalg.norm(direction))
        if length == 0.0:
            return math.inf
        direction /= length
        origin = np.asarray(origin, dtype=np.float64)
        nearest = math.inf
        for triangle in self.triangles:
            edge1, edge2 = triangle[1] - triangle[0], triangle[2] - triangle[0]
            cross = np.cross(direction, edge2)
            determinant = np.dot(edge1, cross)
            if abs(determinant) < 1e-12:
                continue
            inverse = 1.0 / determinant
            offset = origin - triangle[0]
            u = inverse * np.dot(offset, cross)
            if u < 0.0 or u > 1.0:
                continue
            q = np.cross(offset, edge1)
            v = inverse * np.dot(direction, q)
            if v < 0.0 or u + v > 1.0:
                continue
            distance = inverse * np.dot(edge2, q)
            if distance > 1e-7:
                nearest = min(nearest, float(distance))
        return nearest


class BoxBVH:
    """BVH for broad-phase intersection of mesh bounding boxes."""

    def __init__(self, lower: np.ndarray, upper: np.ndarray, leaf_size: int = 12) -> None:
        self.lower = np.asarray(lower, dtype=np.float64)
        self.upper = np.asarray(upper, dtype=np.float64)
        self.leaf_size = leaf_size
        self.nodes: list[tuple[np.ndarray, np.ndarray, np.ndarray | None, int | None, int | None]] = []
        self.root = self._build(np.arange(len(lower), dtype=np.int64))

    def _build(self, indices: np.ndarray) -> int | None:
        if not len(indices):
            return None
        lower = self.lower[indices].min(axis=0)
        upper = self.upper[indices].max(axis=0)
        node = len(self.nodes)
        self.nodes.append((lower, upper, None, None, None))
        if len(indices) <= self.leaf_size:
            self.nodes[node] = (lower, upper, indices, None, None)
            return node
        axis = int(np.argmax(upper - lower))
        centres = (self.lower[indices, axis] + self.upper[indices, axis]) * 0.5
        order = np.argsort(centres)
        middle = len(order) // 2
        left = self._build(indices[order[:middle]])
        right = self._build(indices[order[middle:]])
        self.nodes[node] = (lower, upper, None, left, right)
        return node

    def overlaps(self, query_lower: np.ndarray, query_upper: np.ndarray,
                 exclude: int | None = None) -> list[int]:
        if self.root is None:
            return []
        found = []
        stack = [self.root]
        while stack:
            node = stack.pop()
            lower, upper, leaves, left, right = self.nodes[node]
            if np.any(upper < query_lower) or np.any(lower > query_upper):
                continue
            if leaves is not None:
                found.extend(int(index) for index in leaves
                             if index != exclude
                             and np.all(self.upper[index] >= query_lower)
                             and np.all(self.lower[index] <= query_upper))
            else:
                if left is not None:
                    stack.append(left)
                if right is not None:
                    stack.append(right)
        return found


def sample_vertices(mesh: Mesh, maximum: int = 128) -> np.ndarray:
    vertices = mesh.vertices
    if len(vertices) <= maximum:
        return vertices
    indices = np.linspace(0, len(vertices) - 1, maximum, dtype=np.int64)
    return vertices[np.unique(indices)]


def sample_surfaces(mesh: Mesh, maximum: int = 128) -> np.ndarray:
    """Uniformly sample vertices and triangle centroids to capture face contacts."""
    triangles = mesh.triangle_vertices
    if len(triangles):
        centres = triangles.mean(axis=1)
        samples = np.concatenate((mesh.vertices, centres))
    else:
        samples = mesh.vertices
    if len(samples) <= maximum:
        return samples
    indices = np.linspace(0, len(samples) - 1, maximum, dtype=np.int64)
    return samples[np.unique(indices)]


def triangle_normals(mesh: Mesh) -> np.ndarray:
    if mesh.normals is not None and len(mesh.normals) == len(mesh.triangles):
        return mesh.normals
    triangles = mesh.triangle_vertices
    normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    lengths = np.linalg.norm(normals, axis=1)
    return np.divide(normals, lengths[:, None], out=np.zeros_like(normals), where=lengths[:, None] > 0)


def oriented_extents(mesh: Mesh) -> np.ndarray:
    centred = mesh.vertices - mesh.centroid
    if len(centred) < 2 or not np.any(centred):
        return np.zeros(3)
    covariance = centred.T @ centred / len(centred)
    _, axes = np.linalg.eigh(covariance)
    projected = centred @ axes
    return np.sort(projected.max(axis=0) - projected.min(axis=0))


def section_dimensions(mesh: Mesh) -> tuple[float, float]:
    """Estimate local rectangular/tube section from short mesh edges."""
    edges = {
        (min(int(a), int(b)), max(int(a), int(b)))
        for triangle in mesh.triangles for a, b in
        ((triangle[0], triangle[1]), (triangle[1], triangle[2]), (triangle[2], triangle[0]))
    }
    lengths = sorted(
        float(np.linalg.norm(mesh.vertices[b] - mesh.vertices[a]))
        for a, b in edges if np.any(mesh.vertices[b] != mesh.vertices[a])
    )
    if len(lengths) < 2:
        extents = oriented_extents(mesh)
        return float(extents[0]), float(extents[1])
    width = float(np.percentile(lengths, 10))
    depth = float(np.percentile(lengths, 30))
    return min(width, depth), max(width, depth)
