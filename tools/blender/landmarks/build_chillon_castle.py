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


def _conical_cap(mesh: lm.Mesh, ring: list[tuple[float, float]],
                 z_eave: float, z_apex: float, mat, *,
                 overhang: float = 1.04) -> None:
    r = _ccw(ring)
    cx, cy = _centroid(r)
    base = _scale_about(r, cx, cy, overhang)
    apex = _scale_about(r, cx, cy, 0.05)
    mesh.prism([(x, y, z_eave) for x, y in base],
               [(x, y, z_apex) for x, y in apex], mat)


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
    base = _scale_about(r, cx, cy, 1.03)
    top = []
    for x, y in r:
        dx, dy = x - cx, y - cy
        along = dx * ux + dy * uy
        across = dx * vx + dy * vy
        na = along * ridge_ratio
        nc = across * 0.06
        top.append((cx + na * ux + nc * vx, cy + na * uy + nc * vy, z_ridge))
    mesh.prism([(x, y, z_eave) for x, y in base], top, mat)


def _round_tower(mesh: lm.Mesh, ring: list[tuple[float, float]],
                 z_eave: float, z_apex: float, mats: dict, lod: int) -> None:
    r = _extrude(mesh, ring, BASE, 0.0, mats["plinth"])
    _extrude(mesh, r, 0.0, z_eave - 1.2, mats["stone"])
    cx, cy = _centroid(r)
    # Corbelled Savoyard machicolation parapet
    corbel = _scale_about(r, cx, cy, 1.08)
    _extrude(mesh, corbel, z_eave - 1.2, z_eave, mats["trim"])
    _conical_cap(mesh, corbel, z_eave, z_apex, mats["roof"], overhang=1.05)
    if lod <= 1:
        _extrude(mesh, _scale_about(r, cx, cy, 0.05), z_apex - 0.1, z_apex + 1.4, mats["trim"])


def _block_wing(mesh: lm.Mesh, ring: list[tuple[float, float]],
                z_eave: float, z_ridge: float | None, mats: dict,
                ridge_ratio: float = 0.65) -> None:
    r = _extrude(mesh, ring, BASE, 0.0, mats["plinth"])
    _extrude(mesh, r, 0.0, z_eave, mats["stone"])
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

    hw = length * 0.5
    # 5 tapered stone piers rising out of water moat (BASE..3.8 m)
    n_piers = 5 if lod <= 1 else 3
    for i in range(n_piers):
        pu = -hw + 2.0 + i * (length - 4.0) / max(1, n_piers - 1)
        b_box(pu - 0.65, pu + 0.65, -2.5, 2.5, BASE, 3.8, mats["plinth"], inset=0.18)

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


def build(mesh: lm.Mesh, lod: int) -> None:
    mats = {
        "stone": lm.material("ChillonLimestone", (0.30, 0.285, 0.245), 0.90),
        "trim": lm.material("ChillonCorbelStone", (0.34, 0.32, 0.275), 0.87),
        "plinth": lm.material("ChillonMoatStone", (0.23, 0.22, 0.195), 0.93),
        "wood": lm.material("ChillonTimber", (0.16, 0.11, 0.075), 0.86),
        "roof": lm.material("ChillonClayRoof", (0.175, 0.075, 0.05), 0.82),
        "dark": lm.material("ArrowLoopDark", (0.045, 0.045, 0.05), 0.95),
    }

    # 1. Central Donjon Keep (way/134933836, height ~32.0 m)
    keep_ring = [(8.09, -5.31), (-8.13, -5.24), (-8.06, 5.31), (8.08, 5.19)]
    _extrude(mesh, keep_ring, BASE, 0.0, mats["plinth"])
    _extrude(mesh, keep_ring, 0.0, 23.0, mats["stone"])
    # Subtle projecting timber/corbel top gallery (23.0..25.0) + pyramidal roof (25.0..32.0)
    k_over = _scale_about(keep_ring, 0.0, 0.0, 1.05)
    _extrude(mesh, k_over, 23.0, 25.0, mats["wood"])
    _conical_cap(mesh, k_over, 25.0, 32.0, mats["roof"], overhang=1.04)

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
                15.0, 19.2, mats, ridge_ratio=0.45)  # 987354384 Gatehouse tower
    _block_wing(mesh, [(10.52, -42.67), (7.8, -52.85), (-4.67, -49.33), (-1.28, -38.4)],
                12.8, 17.2, mats, ridge_ratio=0.55)  # 987354386 South gatehouse wing

    # 4. East Landward Curtain Wall & Inner Gallery (way/987379776 split cleanly, 987379777)
    _block_wing(mesh, [(14.09, 22.25), (15.77, 7.94), (13.88, -9.32), (10.8, -9.0),
                       (12.85, 8.04), (11.05, 21.94)], 14.5, 17.2, mats, ridge_ratio=0.90)
    _block_wing(mesh, [(13.88, -9.32), (12.7, -26.07), (11.99, -27.74), (10.27, -28.96),
                       (7.03, -27.59), (9.87, -20.59), (10.8, -9.0)], 14.5, 17.2, mats, ridge_ratio=0.85)
    _block_wing(mesh, [(4.67, 21.28), (8.01, 21.62), (9.58, 8.17), (9.54, -2.31),
                       (6.21, 5.23), (6.12, 9.55)], 10.5, 13.8, mats, ridge_ratio=0.80)

    # 5. Lakeward West Palas Ranges (Aula Nova, Chapel, Camera Domini: 987379767..987361889)
    _block_wing(mesh, [(-30.52, 5.68), (-28.34, 14.85), (-13.72, 39.83), (-3.29, 32.5),
                       (-2.42, 29.11), (-16.63, 4.87)], 14.5, 21.8, mats, ridge_ratio=0.78)  # 987379767
    _block_wing(mesh, [(-13.72, 39.83), (-14.66, 41.11), (-8.78, 45.57), (1.46, 49.97),
                       (4.78, 40.55), (5.94, 38.46), (-5.36, 38.17), (-8.47, 36.13)],
                14.0, 20.5, mats, ridge_ratio=0.65)  # 987379768
    _block_wing(mesh, [(-2.42, 29.11), (-3.29, 32.5), (-8.47, 36.13), (-5.36, 38.17),
                       (5.94, 38.46), (7.5, 26.96), (4.23, 26.59)],
                13.5, 18.8, mats, ridge_ratio=0.60)  # 987379769
    _block_wing(mesh, [(11.28, 44.1), (13.0, 31.92), (9.83, 31.59), (8.84, 41.47),
                       (10.26, 42.46)], 12.2, 16.0, mats, ridge_ratio=0.75)  # 987379771
    _block_wing(mesh, [(7.14, 31.22), (13.0, 31.92), (14.09, 22.25), (4.67, 21.28),
                       (4.23, 26.59), (7.5, 26.96)], 11.8, 15.8, mats, ridge_ratio=0.65)  # 987379772
    _block_wing(mesh, [(-30.52, 5.68), (-16.63, 4.87), (-16.91, -4.27), (-31.09, -3.5)],
                14.2, 20.2, mats, ridge_ratio=0.60)  # 987361890
    _block_wing(mesh, [(-31.09, -3.5), (-16.91, -4.27), (-17.52, -27.71), (-28.84, -32.1),
                       (-28.75, -29.81), (-31.45, -29.75)], 14.0, 20.2, mats, ridge_ratio=0.72)  # 987361889

    # 6. SW Duke's Square Tower, Outer Ramparts & Courtyard Wings
    _block_wing(mesh, [(-28.84, -32.1), (-17.52, -27.71), (-14.98, -25.83), (-10.9, -31.79),
                       (-15.69, -36.09), (-25.84, -40.38)], 18.8, 25.0, mats, ridge_ratio=0.25)  # 987357292 Duke Tower
    _block_wing(mesh, [(-15.69, -36.09), (-10.47, -42.37), (-16.58, -48.75), (-25.84, -40.38)],
                13.5, 18.2, mats, ridge_ratio=0.55)  # 987357291
    _block_wing(mesh, [(-16.58, -48.75), (-11.14, -42.96), (-4.67, -49.33), (-8.99, -55.56)],
                11.5, 15.6, mats, ridge_ratio=0.55)  # 987357290
    # Outer SW lakeside terrace/rampart walk (987357289)
    _extrude(mesh, [(-4.67, -49.33), (-2.17, -50.08), (-7.31, -57.33), (-10.07, -57.94),
                    (-23.49, -45.8), (-27.01, -44.37), (-31.49, -32.92), (-31.45, -29.75),
                    (-28.84, -32.1), (-25.84, -40.38), (-8.99, -55.56)], BASE, 6.2, mats["plinth"])
    # Inner courtyard wing (987379773) split cleanly into convex segments + courtyard floor
    _block_wing(mesh, [(-13.4, -34.05), (-9.58, -33.2), (-2.36, -23.45), (-4.07, -27.84)],
                10.5, 13.4, mats, ridge_ratio=0.50)
    _block_wing(mesh, [(-4.07, -27.84), (-2.36, -23.45), (4.92, -5.3), (8.09, -5.31), (0.29, -24.76)],
                10.5, 13.4, mats, ridge_ratio=0.55)
    _block_wing(mesh, [(0.29, -24.76), (10.27, -28.96), (8.53, -32.93), (-4.07, -27.84)],
                10.5, 13.4, mats, ridge_ratio=0.55)
    # Castle rocky islet / courtyard stone pavement (-16.0..-0.2 m)
    _extrude(mesh, [(-18.0, -34.0), (11.0, -34.0), (12.0, 22.0), (-18.0, 26.0)],
             BASE, -0.2, mats["plinth"])

    # 7. Covered Wooden Entry Bridge (way/636353874)
    _build_entry_bridge(mesh, mats, lod)

    # 8. Keep & Lakeward Windows + Chimneys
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
