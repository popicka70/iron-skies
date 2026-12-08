"""Chateau de Chillon, Veytaux (Lake Geneva) — mid-1944 intact exterior.

Author: Iron Skies contributors
Anchor: OSM relation/6501627 (Donjon / central keep way/134933836, OBB
        16.218 x 10.552 m, heading 61 deg). Models the complete 23-way island
        fortress complex (keep, covered wooden entry bridge on stone piers
        way/636353874, gatehouse, three semi-cylindrical Savoyard curtain
        towers, east hoarding gallery, lakeward Grand Hall / Camera Domini
        ranges, SW Duke's tower, outer rampart, and echauguette watchtower),
        with all 22 flanking OSM building records suppressed via precincts.tres.
Intact neutral mid-1944 state: plain medieval stone and timber exterior,
no flags or banners.

Round 12 (model-only polish, wave 22A): the boxy submerged masonry plinth is
replaced by a stepped, naturally contoured Veytaux bedrock reef that tapers
inward with depth (widest at the waterline, shelves below), every wall and
tower carries a battered rock footing, the lakeward Palas ranges gain
overhanging timber hourds (corbelled galleries with posts and pent roofs),
the towers and curtains gain loophole embrasures, the conical tower roofs
gain shingle collar courses and finials, and the entry-bridge piers gain
stepped stone footings. Footprint, heading, pivot, `size_m` and the 23-part
layout are unchanged.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_mesh as lm  # noqa: E402

SIZE = (16.218, 10.552)
GRADE = (0.0, 0.0)
BASE = -16.0  # Plunges cleanly beneath Lake Geneva shoreline/bed (~368..372 m MSL).
WATERLINE = -8.3  # Lake surface 372 m MSL against the grade at 380.31 m MSL.

# Overhang / depth tuning kept conservative so the fitted LOD0 plan union never
# grows past the round-11 measurement (the plan IoU must not regress).
ROOF_OVER = 1.03
CONE_OVER = 1.03
HOURD_DEPTH = 0.50


def _ccw(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    area2 = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        area2 += x0 * y1 - x1 * y0
    return pts if area2 >= 0.0 else list(reversed(pts))


def _centroid(pts: list[tuple[float, float]]) -> tuple[float, float]:
    n = len(pts)
    return (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n)


def _scale_about(pts: list[tuple[float, float]], cx: float, cy: float,
                 sx: float, sy: float | None = None) -> list[tuple[float, float]]:
    if sy is None:
        sy = sx
    return [(cx + (x - cx) * sx, cy + (y - cy) * sy) for x, y in pts]


def _extrude(mesh: lm.Mesh, ring: list[tuple[float, float]],
             z0: float, z1: float, mat) -> list[tuple[float, float]]:
    r = _ccw(ring)
    mesh.prism([(x, y, z0) for x, y in r], [(x, y, z1) for x, y in r], mat)
    return r


def _loft(mesh: lm.Mesh, rings: list[tuple[float, list[tuple[float, float]]]],
          mat) -> None:
    """One continuous shell through rings (z, ring); all rings CCW, equal count."""
    r0 = _ccw(rings[0][1])
    n = len(r0)
    verts = []
    for z, ring in rings:
        r = _ccw(ring)
        if len(r) != n:
            raise ValueError("loft rings must share a vertex count")
        verts.extend((x, y, z) for x, y in r)
    faces = [tuple(reversed(range(n)))]
    for k in range(len(rings) - 1):
        a, b = k * n, (k + 1) * n
        faces.extend((a + i, a + (i + 1) % n, b + (i + 1) % n, b + i)
                     for i in range(n))
    top = (len(rings) - 1) * n
    faces.append(tuple(top + i for i in range(n)))
    mesh.add(verts, faces, mat)


def _footing(mesh: lm.Mesh, ring: list[tuple[float, float]], mats: dict,
             *, z_top: float = 0.0, top: float = 0.90) -> list[tuple[float, float]]:
    """Battered rock footing: full plan at the wall base, tapering inward below."""
    r = _ccw(ring)
    cx, cy = _centroid(r)
    rings = [(BASE, _scale_about(r, cx, cy, top)),
             (0.5 * (BASE + z_top), _scale_about(r, cx, cy, 0.5 * (top + 0.985))),
             (z_top, _scale_about(r, cx, cy, 0.985))]
    _loft(mesh, rings, mats["rock"])
    return r


def _conical_cap(mesh: lm.Mesh, ring: list[tuple[float, float]],
                 z_eave: float, z_apex: float, mat, *,
                 overhang: float = CONE_OVER, mats: dict | None = None) -> None:
    r = _ccw(ring)
    cx, cy = _centroid(r)
    base = _scale_about(r, cx, cy, overhang)
    apex = _scale_about(r, cx, cy, 0.05)
    mesh.prism([(x, y, z_eave) for x, y in base],
               [(x, y, z_apex) for x, y in apex], mat)
    if mats is not None:
        # Shingle collar courses up the cone and a small carved finial.
        for t in (0.22, 0.48, 0.72):
            z = z_eave + (z_apex - z_eave) * t
            f = overhang * (1.0 - t) + 0.05 * t
            collar = _scale_about(r, cx, cy, f * 1.035)
            _extrude(mesh, collar, z - 0.16, z + 0.16, mats["shingle"])
        h = (z_apex - z_eave) * 0.07
        _extrude(mesh, _scale_about(r, cx, cy, 0.045), z_apex - 0.1,
                 z_apex + max(0.5, h), mats["trim"])


def _ridge_cap(mesh: lm.Mesh, ring: list[tuple[float, float]],
               z_eave: float, z_ridge: float, mat, *,
               ridge_ratio: float = 0.55) -> None:
    """Hipped/ridged roof over a polygon along its principal OBB axis."""
    r = _ccw(ring)
    cx, cy = _centroid(r)
    # Find longest edge direction for ridge orientation
    best_len = -1.0
    ux, uy = 1.0, 0.0
    for i in range(len(r)):
        dx = r[(i + 1) % len(r)][0] - r[i][0]
        dy = r[(i + 1) % len(r)][1] - r[i][1]
        l = math.hypot(dx, dy)
        if l > best_len:
            best_len = l
            ux, uy = dx / l, dy / l
    vx, vy = -uy, ux
    base = _scale_about(r, cx, cy, ROOF_OVER)
    top = []
    for x, y in r:
        dx, dy = x - cx, y - cy
        along = dx * ux + dy * uy
        across = dx * vx + dy * vy
        na = along * ridge_ratio
        nc = across * 0.06
        top.append((cx + na * ux + nc * vx, cy + na * uy + nc * vy, z_ridge))
    mesh.prism([(x, y, z_eave) for x, y in base], top, mat)


def _slit(mesh: lm.Mesh, x: float, y: float, ang: float,
          z: float, height: float, mat, *, width: float = 0.28,
          depth: float = 0.16, proud: float = 0.03) -> None:
    """A shallow loophole panel on a wall face at (x, y), oriented by outward angle."""
    nx, ny = math.cos(ang), math.sin(ang)
    tx, ty = -ny, nx
    quad = [(x + nx * proud + tx * u, y + ny * proud + ty * u)
            for u in (-width * 0.5, width * 0.5)]
    quad += [(x - nx * (depth - proud) + tx * u, y - ny * (depth - proud) + ty * u)
             for u in (width * 0.5, -width * 0.5)]
    quad = _ccw(quad)
    mesh.prism([(px, py, z) for px, py in quad],
               [(px, py, z + height) for px, py in quad], mat)


def _edge_slits(mesh: lm.Mesh, ring: list[tuple[float, float]], rows: tuple[float, ...],
                mats: dict, *, min_len: float = 3.0, step: float = 3.6,
                facing: tuple[float, float] | None = None) -> None:
    """Loopholes along long polygon edges (skipping the courtyard-facing ones)."""
    r = _ccw(ring)
    cx, cy = _centroid(r)
    for i in range(len(r)):
        a, b = r[i], r[(i + 1) % len(r)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < min_len:
            continue
        nx, ny = dy / length, -dx / length  # outward normal of a CCW ring
        mx, my = 0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])
        if nx * (mx - cx) + ny * (my - cy) <= 0.0:
            continue
        if facing is not None and nx * facing[0] + ny * facing[1] < 0.2:
            continue
        n = max(1, int(length / step))
        for k in range(n):
            t = (k + 0.5) / n
            px, py = a[0] + dx * t, a[1] + dy * t
            for z in rows:
                _slit(mesh, px, py, math.atan2(ny, nx), z, 1.35,
                      mats["dark"], width=0.26, depth=0.06)


def _hourds(mesh: lm.Mesh, ring: list[tuple[float, float]], z_eave: float,
            mats: dict, *, depth: float = HOURD_DEPTH,
            lake: tuple[float, float] = (-0.95, -0.31)) -> None:
    """Overhanging timber gallery (hourds) on long walls facing `lake`."""
    r = _ccw(ring)
    n = len(r)
    for i in range(n):
        a, b = r[i], r[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < 4.5:
            continue
        nx, ny = dy / length, -dx / length  # outward
        if nx * lake[0] + ny * lake[1] < 0.45:
            continue
        out = depth
        plan = [(a[0], a[1]), (b[0], b[1]),
                (b[0] + nx * out, b[1] + ny * out),
                (a[0] + nx * out, a[1] + ny * out)]
        plan = _ccw(plan)
        # Gallery floor (timber), just below the wall head.
        _extrude(mesh, plan, z_eave - 0.35, z_eave - 0.15, mats["wood"])
        # Shadowed opening band set into the wall plane.
        inner = _scale_about(plan, 0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]),
                             0.94, 0.94)
        _extrude(mesh, inner, z_eave - 0.15, z_eave + 1.35, mats["gallery_shadow"])
        # Posts along the outer edge and corbel brackets under the floor.
        steps = max(2, int(length / 2.6))
        for k in range(steps + 1):
            t = k / steps
            px = a[0] + dx * t + nx * (out - 0.10)
            py = a[1] + dy * t + ny * (out - 0.10)
            mesh.block(px, py, z_eave - 0.15, 0.16, 0.16, 1.5, mats["wood"])
            if k < steps:
                qx = a[0] + dx * (t + 0.5 / steps) + nx * (out - 0.25)
                qy = a[1] + dy * (t + 0.5 / steps) + ny * (out - 0.25)
                mesh.beam((qx, qy, z_eave - 0.35),
                          (qx + nx * 0.35, qy + ny * 0.35, z_eave - 0.95),
                          0.14, mats["wood"], depth=0.16)
        # Pent roof, higher at the wall and lower at the outer edge.
        hi0 = [(a[0], a[1], z_eave + 1.55), (b[0], b[1], z_eave + 1.55),
               (b[0] + nx * out, b[1] + ny * out, z_eave + 1.10),
               (a[0] + nx * out, a[1] + ny * out, z_eave + 1.10)]
        hi1 = [(x, y, z + 0.16) for x, y, z in hi0]
        mesh.prism(hi0, hi1, mats["roof"])


def _round_tower(mesh: lm.Mesh, ring: list[tuple[float, float]],
                 z_eave: float, z_apex: float, mats: dict, lod: int) -> None:
    r = _footing(mesh, ring, mats)
    _extrude(mesh, r, 0.0, z_eave - 1.2, mats["stone"])
    cx, cy = _centroid(r)
    # Corbelled Savoyard machicolation parapet
    corbel = _scale_about(r, cx, cy, 1.08)
    _extrude(mesh, corbel, z_eave - 1.2, z_eave, mats["trim"])
    _conical_cap(mesh, corbel, z_eave, z_apex, mats["roof"], mats=mats)
    if lod <= 1:
        _extrude(mesh, _scale_about(r, cx, cy, 0.05), z_apex - 0.1, z_apex + 1.4,
                 mats["trim"])
        _edge_slits(mesh, r, (z_eave - 8.0, z_eave - 4.0), mats,
                    min_len=2.5, step=3.2)


def _block_wing(mesh: lm.Mesh, ring: list[tuple[float, float]],
                z_eave: float, z_ridge: float | None, mats: dict,
                ridge_ratio: float = 0.65, *, hourds: bool = False,
                slits: bool = False, gallery: tuple[float, float] | None = None,
                gallery_depth: float = HOURD_DEPTH) -> None:
    r = _footing(mesh, ring, mats)
    _extrude(mesh, r, 0.0, z_eave, mats["stone"])
    if slits:
        _edge_slits(mesh, r, (z_eave - 9.0, z_eave - 4.5), mats,
                    min_len=4.0, step=4.2, facing=(-0.35, 0.0))
    if hourds:
        _hourds(mesh, r, z_eave, mats)
    if gallery is not None:
        _hourds(mesh, r, z_eave, mats, depth=gallery_depth, lake=gallery)
    if z_ridge is not None:
        _ridge_cap(mesh, r, z_eave, z_ridge, mats["roof"], ridge_ratio=ridge_ratio)


def _build_entry_bridge(mesh: lm.Mesh, mats: dict, lod: int) -> None:
    """Covered wooden entry bridge on tapered stone piers (way/636353874, ref6)."""
    # Bridge runs from shore (27.8, -40.2) to gatehouse (11.2, -39.5)
    ax, ay = 27.6, -40.2
    bx, by = 11.2, -39.5
    ang = math.degrees(math.atan2(by - ay, bx - ax))
    rad = math.radians(ang)
    c, s = math.cos(rad), math.sin(rad)
    length = math.hypot(bx - ax, by - ay)
    mx, my = 0.5 * (ax + bx), 0.5 * (ay + by)

    def b_box(u0: float, u1: float, v0: float, v1: float, z0: float, z1: float, mat, inset: float = 0.0) -> None:
        lo = [(mx + u * c - v * s, my + u * s + v * c, z0)
              for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
        hi = [(mx + u * c - v * s, my + u * s + v * c, z1)
              for u, v in ((u0 + inset, v0 + inset), (u1 - inset, v0 + inset),
                           (u1 - inset, v1 - inset), (u0 + inset, v1 - inset))]
        mesh.prism(lo, hi, mat)

    def b_prism(plan_uv: list[tuple[float, float]], z0: float, z1: float, mat) -> None:
        plan = _ccw(plan_uv)
        lo = [(mx + u * c - v * s, my + u * s + v * c, z0) for u, v in plan]
        hi = [(mx + u * c - v * s, my + u * s + v * c, z1) for u, v in plan]
        mesh.prism(lo, hi, mat)

    hw = length * 0.5
    # 5 tapered stone piers rising out of water moat (BASE..3.8 m)
    n_piers = 5 if lod <= 1 else 3
    for i in range(n_piers):
        pu = -hw + 2.0 + i * (length - 4.0) / max(1, n_piers - 1)
        # Stepped stone footings: broad submerged base, set-back shaft.
        b_prism([(pu - 0.98, -2.42), (pu + 0.98, -2.42),
                 (pu + 0.98, 2.42), (pu - 0.98, 2.42)], BASE, -5.2, mats["plinth"])
        b_box(pu - 0.82, pu + 0.82, -2.35, 2.35, -5.2, -1.0, mats["plinth"], inset=0.06)
        b_box(pu - 0.65, pu + 0.65, -2.35, 2.35, -1.0, 3.8, mats["plinth"], inset=0.18)
        if lod == 0:
            # Cutwater nosing on the upstream face, kept inside the deck plan.
            b_prism([(pu - 0.55, -2.35), (pu + 0.55, -2.35),
                     (pu, -1.55)], BASE, -1.0, mats["plinth"])
            b_prism([(pu - 0.55, 2.35), (pu + 0.55, 2.35),
                     (pu, 1.55)], BASE, -1.0, mats["plinth"])

    # Timber deck (3.8..4.8 m) + covered timber roof (7.0..9.2 m) + posts
    b_box(-hw, hw, -2.5, 2.5, 3.8, 4.8, mats["wood"])
    if lod <= 1:
        for i in range(6):
            pu = -hw + 0.6 + i * (length - 1.2) / 5.0
            b_box(pu - 0.16, pu + 0.16, -2.3, -1.95, 4.8, 7.0, mats["wood"])
            b_box(pu - 0.16, pu + 0.16, 1.95, 2.3, 4.8, 7.0, mats["wood"])
    # Gabled wood/tile roof over bridge
    r_lo = [(mx + u * c - v * s, my + u * s + v * c, 7.0)
            for u, v in ((-hw - 0.2, -2.8), (hw + 0.2, -2.8), (hw + 0.2, 2.8), (-hw - 0.2, 2.8))]
    r_hi = [(mx + u * c - v * s, my + u * s + v * c, 9.2)
            for u, v in ((-hw, -0.15), (hw, -0.15), (hw, 0.15), (-hw, 0.15))]
    mesh.prism(r_lo, r_hi, mats["roof"])
    # North-side covered entry vestibule spur (X=[17.4..21.8], Y=[-36.7..-33.1])
    _extrude(mesh, [(17.44, -33.1), (21.76, -33.36), (21.43, -36.74), (17.26, -36.52)],
             BASE, 5.2, mats["plinth"])


ISLET = [(-18.0, -34.0), (11.0, -34.0), (12.0, 22.0), (-18.0, 26.0)]


def _subdivide(ring: list[tuple[float, float]], per_edge: int) -> list[tuple[float, float]]:
    out = []
    n = len(ring)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        for k in range(per_edge):
            t = k / per_edge
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def _bedrock(mesh: lm.Mesh, mats: dict) -> None:
    """Stepped Veytaux bedrock reef/shoal: widest at the waterline, tapering down."""
    top = _ccw(ISLET)
    ccx, ccy = _centroid(top)
    # Contract toward a point slightly inland (NE) so the reef keeps its
    # lakeward shelf while the plan centroid does not drift toward the lake.
    cx, cy = ccx + 1.5, ccy + 1.5
    detailed = _subdivide(top, 3)
    # (z_top, z_bottom, plan factor at top, plan factor at bottom)
    tiers = [(-0.2, -2.4, 0.960, 0.947),
             (-2.4, -5.6, 0.915, 0.868),
             (-5.6, -9.0, 0.820, 0.748),
             (-9.0, -12.6, 0.695, 0.614),
             (-12.6, -16.0, 0.555, 0.483)]
    for k, (zt, zb, ft, fb) in enumerate(tiers):
        mat = mats["rock"] if zt > WATERLINE else mats["rock_wet"]
        rings = []
        for z, f in ((zb, fb), (zt, ft)):
            pts = []
            for i, (x, y) in enumerate(detailed):
                # Deterministic radial roughness, scaled down toward the rim.
                rough = 0.016 * math.sin(7.0 * i + 2.1 * k) * (1.0 - f)
                px = cx + (x - cx) * (f + rough) + 0.25
                py = cy + (y - cy) * (f + rough) + 0.25
                pts.append((px, py))
            rings.append((z, pts))
        _loft(mesh, rings, mat)


def build(mesh: lm.Mesh, lod: int) -> None:
    mats = {
        "stone": lm.material("ChillonLimestone", (0.30, 0.285, 0.245), 0.90),
        "trim": lm.material("ChillonCorbelStone", (0.34, 0.32, 0.275), 0.87),
        "plinth": lm.material("ChillonMoatStone", (0.23, 0.22, 0.195), 0.93),
        "wood": lm.material("ChillonTimber", (0.16, 0.11, 0.075), 0.86),
        "roof": lm.material("ChillonClayRoof", (0.175, 0.075, 0.05), 0.82),
        "dark": lm.material("ArrowLoopDark", (0.045, 0.045, 0.05), 0.95),
        "rock": lm.material("VeytauxBedrock", (0.155, 0.148, 0.130), 0.94),
        "rock_wet": lm.material("VeytauxShoal", (0.080, 0.086, 0.080), 0.95),
        "shingle": lm.material("ChillonShingle", (0.135, 0.092, 0.060), 0.88),
        "gallery_shadow": lm.material("HourdShadow", (0.070, 0.054, 0.040), 0.92),
    }

    # 1. Central Donjon Keep (way/134933836, height ~32.0 m)
    keep_ring = [(8.09, -5.31), (-8.13, -5.24), (-8.06, 5.31), (8.08, 5.19)]
    _footing(mesh, keep_ring, mats)
    _extrude(mesh, keep_ring, 0.0, 23.0, mats["stone"])
    # Subtle projecting timber/corbel top gallery (23.0..25.0) + pyramidal roof (25.0..32.0)
    k_over = _scale_about(keep_ring, 0.0, 0.0, 1.05)
    _extrude(mesh, k_over, 23.0, 25.0, mats["wood"])
    _conical_cap(mesh, k_over, 25.0, 32.0, mats["roof"], overhang=CONE_OVER, mats=mats)
    if lod <= 1:
        _edge_slits(mesh, keep_ring, (6.0, 12.0, 18.0), mats, min_len=6.0, step=5.0)

    # 2. East Landward Semi-Cylindrical Savoyard Curtain Towers + N Watchtower
    _round_tower(mesh, [(11.0, -27.28), (15.43, -29.51), (16.21, -30.58), (16.82, -32.74),
                        (16.56, -34.33), (15.88, -35.5), (14.93, -36.43), (12.88, -37.28),
                        (7.5, -35.27)], 18.2, 24.5, mats, lod)  # way/987352933 (South)
    _round_tower(mesh, [(14.95, -0.92), (20.25, -1.74), (21.67, -2.55), (22.99, -4.92),
                        (22.58, -7.36), (21.89, -8.46), (19.67, -9.78), (13.88, -9.32)],
                 18.5, 25.0, mats, lod)  # way/987352931 (Middle)
    _round_tower(mesh, [(13.64, 26.41), (18.84, 26.54), (20.29, 25.87), (21.32, 24.79),
                        (21.74, 21.98), (21.32, 20.75), (20.21, 19.46), (14.5, 18.33)],
                 18.2, 24.5, mats, lod)  # way/987352932 (North)
    _round_tower(mesh, [(1.46, 49.97), (5.2, 51.12), (7.55, 50.7), (9.65, 49.67),
                        (10.95, 48.25), (11.5, 46.25), (11.28, 44.1), (10.26, 42.46),
                        (8.84, 41.47), (4.78, 40.55)], 16.5, 22.8, mats, lod)  # way/987379770 (Nmost)

    # 3. SW Echauguette Turret (way/987360351) & Gatehouse (way/987354384, 987354386)
    _round_tower(mesh, [(-9.93, -58.39), (-10.06, -57.46), (-9.59, -56.65), (-8.71, -56.31),
                        (-7.51, -56.91), (-7.25, -57.79), (-7.91, -58.93), (-9.23, -59.03)],
                 13.5, 19.5, mats, lod)
    _block_wing(mesh, [(8.51, -35.71), (11.87, -37.15), (10.52, -42.67), (6.34, -41.14)],
                15.0, 19.2, mats, ridge_ratio=0.45, slits=True)  # 987354384 Gatehouse tower
    _block_wing(mesh, [(10.52, -42.67), (7.8, -52.85), (-4.67, -49.33), (-1.28, -38.4)],
                12.8, 17.2, mats, ridge_ratio=0.55, slits=True)  # 987354386 South gatehouse wing

    # 4. East Landward Curtain Wall & Inner Gallery (way/987379776 split cleanly, 987379777)
    _block_wing(mesh, [(14.09, 22.25), (15.77, 7.94), (13.88, -9.32), (10.8, -9.0),
                       (12.85, 8.04), (11.05, 21.94)], 14.5, 17.2, mats, ridge_ratio=0.90,
                slits=True, gallery=(0.95, 0.31), gallery_depth=0.90)
    _block_wing(mesh, [(13.88, -9.32), (12.7, -26.07), (11.99, -27.74), (10.27, -28.96),
                       (7.03, -27.59), (9.87, -20.59), (10.8, -9.0)], 14.5, 17.2, mats,
                ridge_ratio=0.85, slits=True)
    _block_wing(mesh, [(4.67, 21.28), (8.01, 21.62), (9.58, 8.17), (9.54, -2.31),
                       (6.21, 5.23), (6.12, 9.55)], 10.5, 13.8, mats, ridge_ratio=0.80)

    # 5. Lakeward West Palas Ranges (Aula Nova, Chapel, Camera Domini: 987379767..987361889)
    _block_wing(mesh, [(-30.52, 5.68), (-28.34, 14.85), (-13.72, 39.83), (-3.29, 32.5),
                       (-2.42, 29.11), (-16.63, 4.87)], 14.5, 21.8, mats, ridge_ratio=0.78,
                hourds=True)  # 987379767
    _block_wing(mesh, [(-13.72, 39.83), (-14.66, 41.11), (-8.78, 45.57), (1.46, 49.97),
                       (4.78, 40.55), (5.94, 38.46), (-5.36, 38.17), (-8.47, 36.13)],
                14.0, 20.5, mats, ridge_ratio=0.65, hourds=True)  # 987379768
    _block_wing(mesh, [(-2.42, 29.11), (-3.29, 32.5), (-8.47, 36.13), (-5.36, 38.17),
                       (5.94, 38.46), (7.5, 26.96), (4.23, 26.59)],
                13.5, 18.8, mats, ridge_ratio=0.60)  # 987379769
    _block_wing(mesh, [(11.28, 44.1), (13.0, 31.92), (9.83, 31.59), (8.84, 41.47),
                       (10.26, 42.46)], 12.2, 16.0, mats, ridge_ratio=0.75)  # 987379771
    _block_wing(mesh, [(7.14, 31.22), (13.0, 31.92), (14.09, 22.25), (4.67, 21.28),
                       (4.23, 26.59), (7.5, 26.96)], 11.8, 15.8, mats, ridge_ratio=0.65)  # 987379772
    _block_wing(mesh, [(-30.52, 5.68), (-16.63, 4.87), (-16.91, -4.27), (-31.09, -3.5)],
                14.2, 20.2, mats, ridge_ratio=0.60, hourds=True)  # 987361890
    _block_wing(mesh, [(-31.09, -3.5), (-16.91, -4.27), (-17.52, -27.71), (-28.84, -32.1),
                       (-28.75, -29.81), (-31.45, -29.75)], 14.0, 20.2, mats,
                ridge_ratio=0.72, hourds=True)  # 987361889

    # 6. SW Duke's Square Tower, Outer Ramparts & Courtyard Wings
    _block_wing(mesh, [(-28.84, -32.1), (-17.52, -27.71), (-14.98, -25.83), (-10.9, -31.79),
                       (-15.69, -36.09), (-25.84, -40.38)], 18.8, 25.0, mats,
                ridge_ratio=0.25, slits=True)  # 987357292 Duke Tower
    _block_wing(mesh, [(-15.69, -36.09), (-10.47, -42.37), (-16.58, -48.75), (-25.84, -40.38)],
                13.5, 18.2, mats, ridge_ratio=0.55)  # 987357291
    _block_wing(mesh, [(-16.58, -48.75), (-11.14, -42.96), (-4.67, -49.33), (-8.99, -55.56)],
                11.5, 15.6, mats, ridge_ratio=0.55)  # 987357290
    # Outer SW lakeside terrace/rampart walk (987357289)
    _footing(mesh, [(-4.67, -49.33), (-2.17, -50.08), (-7.31, -57.33), (-10.07, -57.94),
                    (-23.49, -45.8), (-27.01, -44.37), (-31.49, -32.92), (-31.45, -29.75),
                    (-28.84, -32.1), (-25.84, -40.38), (-8.99, -55.56)], mats)
    _extrude(mesh, [(-4.67, -49.33), (-2.17, -50.08), (-7.31, -57.33), (-10.07, -57.94),
                    (-23.49, -45.8), (-27.01, -44.37), (-31.49, -32.92), (-31.45, -29.75),
                    (-28.84, -32.1), (-25.84, -40.38), (-8.99, -55.56)], 0.0, 6.2,
             mats["plinth"])
    # Inner courtyard wing (987379773) split cleanly into convex segments + courtyard floor
    _block_wing(mesh, [(-13.4, -34.05), (-9.58, -33.2), (-2.36, -23.45), (-4.07, -27.84)],
                10.5, 13.4, mats, ridge_ratio=0.50)
    _block_wing(mesh, [(-4.07, -27.84), (-2.36, -23.45), (4.92, -5.3), (8.09, -5.31), (0.29, -24.76)],
                10.5, 13.4, mats, ridge_ratio=0.55)
    _block_wing(mesh, [(0.29, -24.76), (10.27, -28.96), (8.53, -32.93), (-4.07, -27.84)],
                10.5, 13.4, mats, ridge_ratio=0.55)

    # 7. Stepped Veytaux bedrock reef + courtyard rock pavement.
    _bedrock(mesh, mats)

    # 8. Covered Wooden Entry Bridge (way/636353874)
    _build_entry_bridge(mesh, mats, lod)

    # 9. Keep & Lakeward Windows + Chimneys
    if lod <= 1:
        # Keep arrow slits / upper watch windows
        for wx, wy in ((0.0, -5.35), (0.0, 5.25)):
            mesh.block(wx - 2.5, wy, 19.5, 1.0, 0.3, 1.8, mats["dark"])
            mesh.block(wx + 2.5, wy, 19.5, 1.0, 0.3, 1.8, mats["dark"])
        for wx in (-8.15, 8.15):
            mesh.block(wx, 0.0, 19.5, 0.3, 1.1, 1.8, mats["dark"])
        # Lake-facing Grand Hall & Camera Domini windows along west wall
        for wx, wy, zh in ((-29.8, -18.0, 3.4), (-29.5, -9.0, 3.4), (-28.8, 1.0, 3.6),
                           (-26.5, 12.0, 3.8), (-22.0, 20.0, 3.8), (-17.5, 27.5, 3.8),
                           (-13.5, 34.5, 3.6)):
            mesh.block(wx, wy, 8.2, 1.1, 1.1, zh, mats["dark"])
            if lod == 0:
                mesh.block(wx, wy, 3.5, 0.9, 0.9, 2.4, mats["dark"])
        if lod == 0:
            # Stone chimneys along Grand Hall roof
            for cx, cy in ((-21.5, 14.5), (-14.5, 26.5), (-23.5, -14.0)):
                mesh.block(cx, cy, 19.5, 1.1, 1.1, 4.8, mats["trim"])


if __name__ == "__main__":
    lm.export("chillon-castle", SIZE, build, grade=GRADE)
