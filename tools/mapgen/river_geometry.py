"""Topology and channel profiles in the theatre's projected metre frame."""
from collections import defaultdict
from heapq import heapify, heappop, heappush
import re
from statistics import median

from shapely import LineString

# Untagged channels: conservative rendering defaults, not observations. OSM's
# river/canal tags specify function, not width; see the width key for overrides.
# https://wiki.openstreetmap.org/wiki/Key:width
FALLBACK_WIDTH = {"river": 24.0, "canal": 12.0}


def channel_width(tags):
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(m|ft|'|feet)?\s*", tags.get("width", ""))
    if match:
        width = float(match[1]) * (0.3048 if match[2] in ("ft", "'", "feet") else 1)
        if 0 < width <= 1500:
            return width
    return FALLBACK_WIDTH[tags["waterway"]]


def merge_ways(ways):
    """Split at shared OSM nodes, then join directed, compatible degree-2 ends."""
    degree = defaultdict(int)
    split = []
    for nodes, _, _ in ways:
        for a, b in zip(nodes, nodes[1:]):
            degree[a] += 1
            degree[b] += 1
    for nodes, name, width in ways:
        start = 0
        for i in range(1, len(nodes)):
            if i == len(nodes) - 1 or degree[nodes[i]] != 2:
                split.append((nodes[start:i + 1], name, width))
                start = i
    incoming = defaultdict(list)
    outgoing = defaultdict(list)
    for i, (nodes, name, width) in enumerate(split):
        incoming[nodes[-1]].append(i)
        outgoing[nodes[0]].append(i)
    next_way = {}
    for node, source in incoming.items():
        target = outgoing[node]
        if (degree[node] == 2 and len(source) == len(target) == 1
                and split[source[0]][1:] == split[target[0]][1:]):
            next_way[source[0]] = target[0]
    has_previous = set(next_way.values())
    visited = set()
    result = []
    for i in sorted(range(len(split)), key=lambda index: index in has_previous):
        if i in visited:
            continue
        nodes, name, width = split[i]
        chain = list(nodes)
        visited.add(i)
        while i in next_way and next_way[i] not in visited:
            i = next_way[i]
            visited.add(i)
            chain.extend(split[i][0][1:])
        result.append((chain, name, width))
    return result


def smooth_line(points, width, tolerance=12.0, station=40.0):
    """Densify before corner cutting, preserving shared junction endpoints."""
    # A narrow river would move outside its own channel at the full tolerance.
    simplified = LineString(points).simplify(min(tolerance, width / 4))
    if simplified.length == 0:
        return []
    # Bound corner displacement independently of the original segment length.
    step = min(40, max(4, width / 2))
    dense = list(simplified.segmentize(step).coords)
    rounded = [dense[0]]
    for a, b in zip(dense, dense[1:]):
        rounded.extend(((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]),
                        (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1])))
    rounded.append(dense[-1])
    return list(LineString(rounded).simplify(min(1.0, width / 10)).segmentize(station).coords)


def smooth_profile(samples):
    """Reject single-station DEM spikes, then fit a non-increasing PAVA profile."""
    filtered = [median(samples[max(0, i - 2):i + 3]) for i in range(len(samples))]
    blocks = []
    for value in filtered:
        blocks.append((value, 1))
        while len(blocks) > 1:
            b, n = blocks[-1]
            a, m = blocks[-2]
            if a / m >= b / n:
                break
            blocks[-2:] = [(a + b, m + n)]
    return [total / count for total, count in blocks for _ in range(count)]


def network_profile(heights, edges):
    """Raise upstream stations only as needed to share confluence/lake heights."""
    upstream = defaultdict(list)
    for a, b in edges:
        upstream[b].append(a)
    queue = [(-height, i) for i, height in enumerate(heights)]
    heapify(queue)
    while queue:
        neg, node = heappop(queue)
        if heights[node] != -neg:
            continue
        for parent in upstream[node]:
            if heights[parent] < -neg:
                heights[parent] = -neg
                heappush(queue, (neg, parent))
    return heights


def segment_height(point, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy)
    return a[2] + (b[2] - a[2]) * min(1.0, max(0.0, t))
