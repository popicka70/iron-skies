#!/usr/bin/env python3
"""Bake a landmark's ring, OSM sub-features and ground into its envelope frame.

Authored landmark builders (tools/blender/landmarks/build_*.py) loft their model in the
ring's oriented-envelope frame (origin = envelope centre, +X at the chosen long-edge bearing,
+Y = bearing - 90 deg, the same frame ``model_placement`` in landmarks.py fits).  This helper
resolves the landmark's OSM way and any further OSM ways (castle walls, gates, towers, ...)
from the pinned extract, projects them into that frame and samples the installed height
stack on a regular grid, then writes a small importable Python module so a Blender build
needs neither the PBF nor the terrain.

Usage::

    python3 tools/mapgen/bake_landmark_frame_data.py --theatre hungary-slovakia-1944 \\
        --osm way/219698596 --heading 14 --grade 60,10 \\
        --dem -300,300,-150,150,10 --ways 1559841230 112672659 ... \\
        --out tools/blender/landmarks/spis_castle_data.py

Everything written is derived from OpenStreetMap (ODbL, (c) OpenStreetMap contributors) and
the project's height stack; no photographs or third-party models are read.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import landmarks as L  # noqa: E402
from height_source import HeightSource  # noqa: E402
from structures_common import load_theatre, pbf_paths  # noqa: E402


def frame_of(ring, heading_deg):
    from shapely.geometry import Polygon

    envelope = Polygon(ring).minimum_rotated_rectangle
    pts = list(envelope.exterior.coords)
    axes = []
    for a, b in zip(pts, pts[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        axes.append((dx / length, dy / length))
    hint = (math.sin(math.radians(heading_deg)), math.cos(math.radians(heading_deg)))
    east, north = max(axes, key=lambda a: a[0] * hint[0] + a[1] * hint[1])
    c = envelope.centroid
    xs = [(e - c.x) * east + (n - c.y) * north for e, n in pts]
    ys = [-(e - c.x) * north + (n - c.y) * east for e, n in pts]
    size = (max(xs) - min(xs), max(ys) - min(ys))
    return (east, north), (c.x, c.y), size


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--theatre", required=True)
    ap.add_argument("--osm", required=True, help="way/<id> of the landmark ring")
    ap.add_argument("--heading", type=float, required=True)
    ap.add_argument("--grade", required=True, help="x,y in the frame (model z = 0 there)")
    ap.add_argument("--dem", required=True, help="x0,x1,y0,y1,step in the frame")
    ap.add_argument("--ways", nargs="*", type=int, default=[])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--pbf", type=Path, required=True)
    args = ap.parse_args()

    theatre = load_theatre(args.theatre)
    ring_id = int(args.osm.split("/")[1])
    ids = {ring_id, *args.ways}
    _, ways, _ = L.read_landmark_shapes([args.pbf], set(), ids, set())
    missing = sorted(ids - set(ways))
    if missing:
        raise SystemExit(f"ways not in {args.pbf}: {missing}")

    def project(points):
        xs, ys = L._project(theatre, [p[0] for p in points], [p[1] for p in points])
        return list(zip(map(float, xs), map(float, ys)))

    ring_world = project(ways[ring_id])
    (east, north), (cx, cy), size = frame_of(ring_world[:-1], args.heading)

    def to_frame(p):
        return ((p[0] - cx) * east + (p[1] - cy) * north,
                -(p[0] - cx) * north + (p[1] - cy) * east)

    def to_world(x, y):
        return (cx + east * x - north * y, cy + north * x + east * y)

    hs = HeightSource(args.theatre)
    gx, gy = (float(v) for v in args.grade.split(","))
    grade_msl = hs(*to_world(gx, gy))
    x0, x1, y0, y1, step = (float(v) for v in args.dem.split(","))
    nx, ny = int(round((x1 - x0) / step)) + 1, int(round((y1 - y0) / step)) + 1

    lines = [f'"""Baked frame data for {args.osm} ({args.theatre}); see '
             'tools/mapgen/bake_landmark_frame_data.py.',
             '',
             'Derived from OpenStreetMap (ODbL, (c) OpenStreetMap contributors) and the project',
             'height stack.  Metres in the ring\'s oriented-envelope frame (origin = envelope',
             'centre, +X at the chosen bearing, +Y = bearing - 90 deg); DEM rows are the sampled',
             'ground minus the grade, one row per Y, one column per X."""',
             '',
             f'SIZE = ({size[0]:.1f}, {size[1]:.1f})',
             f'HEADING_DEG = {math.degrees(math.atan2(east, north)) % 360:.4f}',
             f'GRADE = ({gx:g}, {gy:g})',
             f'GRADE_MSL = {grade_msl:.1f}',
             f'DEM_X0, DEM_Y0, DEM_STEP = {x0:g}, {y0:g}, {step:g}',
             'DEM = (']
    for j in range(ny):
        row = [hs(*to_world(x0 + i * step, y0 + j * step)) - grade_msl for i in range(nx)]
        lines.append("    (" + ", ".join(f"{v:.1f}" for v in row) + "),")
    lines.append(")")
    ring = [to_frame(p) for p in ring_world[:-1]]
    lines.append("RING = [" + ", ".join(f"[{x:.1f}, {y:.1f}]" for x, y in ring) + "]")
    lines.append("")
    lines.append("# way id -> frame polyline (closed ways repeat nothing; the last point joins the first)")
    lines.append("WAYS = {")
    for wid in sorted(args.ways):
        pts = project(ways[wid])
        closed = ways[wid][0] == ways[wid][-1]
        pts = pts[:-1] if closed else pts
        fp = [to_frame(p) for p in pts]
        lines.append(f"    {wid}: ({closed}, [" + ", ".join(f"[{x:.1f}, {y:.1f}]" for x, y in fp) + "]),")
    lines.append("}")
    args.out.write_text("\n".join(lines) + "\n")
    print(f"{args.out}: size {size[0]:.1f} x {size[1]:.1f}, grade {grade_msl:.1f} m MSL, "
          f"DEM {nx}x{ny}, {len(args.ways)} ways")


if __name__ == "__main__":
    main()
