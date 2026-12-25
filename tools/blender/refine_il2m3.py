"""Il-2M3 refine stage: corrections IL1..IL9 of spec 0118 on the frozen base scene.

    flock /tmp/iron-skies-blender.lock blender -b --python tools/blender/refine_il2m3.py [-- --fast --shots ...]

Original Iron Skies artwork (Protected, ADR-0015) on CC0 1.0 base geometry by mgg8.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vvs_refine import *  # noqa: E402,F403


def close_rear_fuselage() -> None:
    """IL2: the builder's rib filter (side-facing polygons near |x| = 0.25 m) also removed the skin
    below the tailplane, where the fuselage is exactly that wide."""
    with world_bmesh(obj("FuselageRear")) as bm:
        filled = 0
        for loop in boundary_loops(bm):
            ys = [v.co.y for v in loop]
            if min(ys) > -7.1 and max(ys) < -6.1 and len(loop) > 20:
                edges = [e for v in loop for e in v.link_edges if e.is_boundary]
                res = bmesh.ops.triangle_fill(bm, edges=list(set(edges)), use_beauty=True)
                new = [f for f in res["geom"] if isinstance(f, bmesh.types.BMFace)]
                for f in new:
                    f.smooth = True
                    if f.normal.x * f.calc_center_median().x < 0:
                        f.normal_flip()
                filled += len(new)
        print(f"[il2m3] rear fuselage closed with {filled} faces")


def extend_stabiliser_to_elevator() -> None:
    """IL3: carry the stabiliser skins aft to the cove rim. They stopped up to 0.23 m short at the tip."""
    with world_bmesh(obj("ExteriorStatic")) as bm:
        rim: dict[tuple[int, int], list[Vector]] = {}
        isl = islands(bm)
        for comp in isl:
            vs = {v for f in comp for v in f.verts}
            xs, ys = [v.co.x for v in vs], [v.co.y for v in vs]
            side = 1 if min(xs) > 0 else -1
            if 0.27 < min(map(abs, xs)) and 2.3 < max(map(abs, xs)) < 2.39 and max(ys) < -6.7 and len(comp) > 40:
                for x in sorted({round(v.co.x, 3) for v in vs}):
                    ring = [v.co.copy() for v in vs if abs(v.co.x - x) < 2e-3]
                    aft = min(p.y for p in ring)
                    ends = [p for p in ring if p.y < aft + 1e-3]
                    rim.setdefault((side, 1), []).append(max(ends, key=lambda p: p.z))
                    rim.setdefault((side, -1), []).append(min(ends, key=lambda p: p.z))

        def at(side: int, upper: int, x: float) -> Vector:
            pts = sorted(rim[(side, upper)], key=lambda p: p.x)
            for a, b in zip(pts, pts[1:]):
                if a.x <= x <= b.x:
                    return a.lerp(b, (x - a.x) / max(b.x - a.x, 1e-9))
            return (pts[0] if x < pts[0].x else pts[-1]).copy()

        edges = []
        for comp in isl:
            vs = [v.co for f in comp for v in f.verts]
            if min(p.y for p in vs) < -6.97 or max(p.y for p in vs) > -5.0 or len(comp) < 500:
                continue  # only the two stabiliser halves
            edges += [e for e in {e for f in comp for e in f.edges} if e.is_boundary and all(
                0.279 < abs(v.co.x) < 2.381 and v.co.y < -6.6 for v in e.verts)]
        res = bmesh.ops.extrude_edge_only(bm, edges=edges)
        moved = [v for v in res["geom"] if isinstance(v, bmesh.types.BMVert)]
        for v in moved:
            side = 1 if v.co.x > 0 else -1
            mid = 0.5 * (at(side, 1, v.co.x).z + at(side, -1, v.co.x).z)
            t = at(side, 1 if v.co.z > mid else -1, v.co.x)
            v.co.y, v.co.z = t.y, t.z
        for f in res["geom"]:
            if isinstance(f, bmesh.types.BMFace):
                f.smooth = True
        bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=bm.edges[:])
        print(f"[il2m3] stabiliser skins extended at {len(moved)} points")


def main() -> None:
    args = parse_args()
    open_base("il2m3")
    close_rear_fuselage()
    extend_stabiliser_to_elevator()
    # IL7: the inlet pipe exists on the starboard wing root only.
    n = delete_faces(obj("ExteriorStatic"), lambda f: -0.95 < f.calc_center_median().x < -0.70
                     and 0.80 < f.calc_center_median().y < 1.65 and f.calc_center_median().z < -0.26
                     and all(-0.90 < v.co.x < -0.71 for v in f.verts))
    print(f"[il2m3] port inlet pipe removed: {n} faces")
    # IL1: wingtip cap wound inside out (and any other reversed shell).
    print(f"[il2m3] re-oriented {orient_outward(obj('ExteriorStatic'))} faces")
    finish("il2m3", args)


if __name__ == "__main__":
    main()
