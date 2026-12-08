"""Grossmuenster, Zurich — mid-1944 intact exterior.

Author: Iron Skies contributors
Anchor: OSM way/36916418 (Grossmuenster, OBB 56.241 x 28.782 m, heading 117 deg).
Derived from pinned OSM building:part ways:
  - Twin Romanesque west towers (Karlsturm S way/237486663+237489664 and
    Glockenturm N way/237487584+237489662): 46.5 m sandstone shafts with
    corbel stringcourses + 1787 octagonal Haggenmacher crowns and bulbous
    cupolas to 62.0 m.
  - Central Romanesque basilica nave & east choir (way/237488763, ridge 35 m),
    west portal bay (way/237488762), lean-to south aisle (way/237488764) with
    SE apse turret (way/237489985), north aisle & porch (way/237489663).
  - Slender 1849 red-clad choir ridge fleche (way/237489851, 56.0 m).
Intact neutral mid-1944 state: plain architectural exterior, no banners.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_mesh as lm  # noqa: E402

SIZE = (56.241, 28.782)
# Polygon centroid -> OBB center shift (main ring OBB spans [-28.12..+28.12] x [-14.39..+14.39]).
OBB_SHIFT = (-2.460, -1.650)
GRADE = (5.0 + OBB_SHIFT[0], 5.0 + OBB_SHIFT[1])
BASE = -15.5


def _octagon_ring(cx: float, cy: float, r: float, z: float,
                  rot_deg: float = 22.5) -> list[tuple[float, float, float]]:
    pts = []
    for i in range(8):
        a = math.radians(rot_deg + i * 45.0)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a), z))
    return pts


def _face_basis(axis: str, sign: int):
    if axis == "x":
        return ((sign, 0.0, 0.0), (0.0, sign, 0.0), (0.0, 0.0, 1.0))
    return ((0.0, sign, 0.0), (-sign, 0.0, 0.0), (0.0, 0.0, 1.0))


def _plane(mesh: lm.Mesh, origin, u, v, points, mat) -> None:
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
         u[0] * v[1] - u[1] * v[0])
    verts = [(origin[0] + a * u[0] + b * v[0],
              origin[1] + a * u[1] + b * v[1],
              origin[2] + a * u[2] + b * v[2]) for a, b in points]
    for i in range(len(verts) - 2):
        p0, p1, p2 = verts[i], verts[i + 1], verts[i + 2]
        cx = ((p1[1] - p0[1]) * (p2[2] - p0[2]) -
              (p1[2] - p0[2]) * (p2[1] - p0[1]))
        cy = ((p1[2] - p0[2]) * (p2[0] - p0[0]) -
              (p1[0] - p0[0]) * (p2[2] - p0[2]))
        cz = ((p1[0] - p0[0]) * (p2[1] - p0[1]) -
              (p1[1] - p0[1]) * (p2[0] - p0[0]))
        if cx * n[0] + cy * n[1] + cz * n[2] > 1e-12:
            break
    else:
        raise ValueError("inward winding on a wall plane")
    start = len(mesh.verts)
    mesh.verts.extend(verts)
    mesh.add_faces(start, [tuple(range(len(verts)))], mat)


def _arch_panel(mesh: lm.Mesh, axis: str, sign: int, face: float, cu: float,
                z0: float, width: float, height: float, mat, *,
                depth: float = 0.01, segs: int = 6) -> None:
    n, u, v = _face_basis(axis, sign)
    origin = ((face + sign * depth, cu, 0.0) if axis == "x"
              else (cu, face + sign * depth, 0.0))
    r = width * 0.5
    h = height - r
    pts = [(-r, z0), (r, z0), (r, z0 + h)]
    for i in range(1, segs):
        a = math.pi * i / segs
        pts.append((r * math.cos(a), z0 + h + r * math.sin(a)))
    pts += [(-r, z0 + h), (-r, z0)]
    _plane(mesh, origin, u, v, pts, mat)


def _arch_trim(mesh: lm.Mesh, axis: str, sign: int, face: float, cu: float,
               z0: float, width: float, height: float, mat, *,
               projection: float = 0.04, segs: int = 6) -> None:
    r = width * 0.5
    h = height - r
    for side in (-1.0, 1.0):
        u = cu + side * r
        if axis == "x":
            mesh.block(face + sign * projection * 0.5, u, z0,
                       projection, 0.12, h, mat)
        else:
            mesh.block(u, face + sign * projection * 0.5, z0,
                       0.12, projection, h, mat)
    for i in range(segs):
        a0 = math.pi - math.pi * i / segs
        a1 = math.pi - math.pi * (i + 1) / segs
        p0 = (cu + r * math.cos(a0), z0 + h + r * math.sin(a0))
        p1 = (cu + r * math.cos(a1), z0 + h + r * math.sin(a1))
        if axis == "x":
            mesh.beam((face + sign * projection * 0.5, p0[0], p0[1]),
                      (face + sign * projection * 0.5, p1[0], p1[1]),
                      0.10, mat, depth=projection, sides=4)
        else:
            mesh.beam((p0[0], face + sign * projection * 0.5, p0[1]),
                      (p1[0], face + sign * projection * 0.5, p1[1]),
                      0.10, mat, depth=projection, sides=4)


def _blind_arcade(mesh: lm.Mesh, axis: str, sign: int, face: float,
                  centres: list[float], z0: float, width: float,
                  height: float, mats: dict, lod: int) -> None:
    if lod != 0:
        return
    for cu in centres:
        _arch_panel(mesh, axis, sign, face, cu, z0, width, height,
                    mats["stone_shadow"], depth=0.010, segs=5)
        _arch_trim(mesh, axis, sign, face, cu, z0, width, height,
                   mats["stone_light"], projection=0.025, segs=5)


def _louvre_row(mesh: lm.Mesh, axis: str, sign: int, face: float, cu: float,
                z0: float, z1: float, length: float, mats: dict,
                lod: int) -> None:
    if lod == 2:
        return
    n = 6 if lod == 0 else 4
    for i in range(n):
        z = z0 + (z1 - z0) * (i + 0.5) / n
        if axis == "x":
            mesh.block(face + sign * 0.18, cu, z - 0.045,
                       0.055, length, 0.09, mats["stone_light"])
        else:
            mesh.block(cu, face + sign * 0.18, z - 0.045,
                       length, 0.055, 0.09, mats["stone_light"])


def _gable(mesh: lm.Mesh, axis: str, sign: int, face: float, cu: float,
           z0: float, half: float, apex: float, mat) -> None:
    n, u, v = _face_basis(axis, sign)
    origin = ((face + sign * 0.02, cu, 0.0) if axis == "x"
              else (cu, face + sign * 0.02, 0.0))
    pts = [(-half, z0), (half, z0), (0.0, apex)]
    _plane(mesh, origin, u, v, pts, mat)


def _rose_window(mesh: lm.Mesh, axis: str, sign: int, face: float, cu: float,
                 cz: float, radius: float, mats: dict, lod: int) -> None:
    n, u, v = _face_basis(axis, sign)
    origin = ((face + sign * 0.02, cu, 0.0) if axis == "x"
              else (cu, face + sign * 0.02, 0.0))
    segs = 16 if lod == 0 else 8
    ring = [(radius * math.cos(math.tau * i / segs),
             cz + radius * math.sin(math.tau * i / segs))
            for i in range(segs)]
    _plane(mesh, origin, u, v, ring, mats["dark"])
    if lod == 0:
        # Two concentric stone rings and eight spokes.
        for rr, wd in ((radius * 0.92, 0.06), (radius * 0.55, 0.05)):
            for i in range(segs):
                a0 = math.tau * i / segs
                a1 = math.tau * (i + 1) / segs
                p0 = (cu + rr * math.cos(a0), cz + rr * math.sin(a0))
                p1 = (cu + rr * math.cos(a1), cz + rr * math.sin(a1))
                if axis == "x":
                    mesh.beam((face + sign * 0.035, p0[0], p0[1]),
                              (face + sign * 0.035, p1[0], p1[1]), wd,
                              mats["stone_light"], depth=0.035, sides=4)
                else:
                    mesh.beam((p0[0], face + sign * 0.035, p0[1]),
                              (p1[0], face + sign * 0.035, p1[1]), wd,
                              mats["stone_light"], depth=0.035, sides=4)
        for i in range(8):
            a = math.tau * i / 8.0
            p0 = (cu, cz)
            p1 = (cu + radius * 0.90 * math.cos(a),
                  cz + radius * 0.90 * math.sin(a))
            if axis == "x":
                mesh.beam((face + sign * 0.035, p0[0], p0[1]),
                          (face + sign * 0.035, p1[0], p1[1]), 0.055,
                          mats["stone_light"], depth=0.030, sides=4)
            else:
                mesh.beam((p0[0], face + sign * 0.035, p0[1]),
                          (p1[0], face + sign * 0.035, p1[1]), 0.055,
                          mats["stone_light"], depth=0.030, sides=4)


def _build_tower(mesh: lm.Mesh, mats: dict, x0: float, x1: float,
                 y0: float, y1: float, lod: int) -> None:
    stone = mats["stone"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    zinc = mats["zinc"]
    gold = mats["gold"]
    dark = mats["dark"]

    cx = 0.5 * (x0 + x1)
    cy = 0.5 * (y0 + y1)
    w = x1 - x0
    l = y1 - y0

    # Retaining plinth (-15.5..0.0) and 4 Romanesque tower stages (0.0..46.5 m).
    mesh.block(cx, cy, BASE, w, l, -BASE, plinth)
    mesh.block(cx, cy, 0.0, w, l, 46.4, stone)

    # Horizontal Romanesque corbel stringcourses
    for sz in (12.2, 22.4, 34.0, 45.8):
        mesh.block(cx, cy, sz, w + 0.45, l + 0.45, 0.75, trim)

    # Top open-work Neo-Gothic balustrade parapet (46.5..47.8)
    mesh.block(cx, cy, 46.5, w + 0.6, l + 0.6, 1.3, trim)

    if lod <= 1:
        # Romanesque blind-arcade friezes under the mid and upper windows.
        faces = (("x", 1, cx + w * 0.5, cy, l), ("x", -1, cx - w * 0.5, cy, l),
                 ("y", 1, cy + l * 0.5, cx, w), ("y", -1, cy - l * 0.5, cx, w))
        for axis, sign, face, centre, length in faces:
            centres = [centre + length * t
                       for t in (-0.32, -0.107, 0.107, 0.32)]
            _blind_arcade(mesh, axis, sign, face, centres, 23.30, 0.90, 1.05,
                          mats, lod)
            _blind_arcade(mesh, axis, sign, face, centres, 34.90, 0.90, 1.05,
                          mats, lod)
        # Upper belfry Gothic arched windows (35.8..43.6) and mid blind windows.
        for z_a, z_b in ((24.6, 31.4), (36.0, 43.4)):
            for dx in (-w * 0.5, w * 0.5):
                mesh.block(cx + dx, cy, z_a, 0.32, 1.75, z_b - z_a, dark)
                if z_a > 30:
                    sign = 1 if dx > 0 else -1
                    _louvre_row(mesh, "x", sign, cx + dx, cy, z_a + 0.6,
                                z_b - 0.6, 1.75, mats, lod)
                    _gable(mesh, "x", sign, cx + dx, cy, z_b + 0.18, 1.15,
                           z_b + 1.70, trim)
            for dy in (-l * 0.5, l * 0.5):
                mesh.block(cx, cy + dy, z_a, 1.75, 0.32, z_b - z_a, dark)
                if z_a > 30:
                    sign = 1 if dy > 0 else -1
                    _louvre_row(mesh, "y", sign, cy + dy, cx, z_a + 0.6,
                                z_b - 0.6, 1.75, mats, lod)
                    _gable(mesh, "y", sign, cy + dy, cx, z_b + 0.18, 1.15,
                           z_b + 1.70, trim)
        if lod == 0:
            # Lower slit lancets on lower stages
            for z_a, z_b in ((4.0, 9.0), (14.2, 20.0)):
                mesh.block(x0, cy, z_a, 0.3, 1.0, z_b - z_a, dark)
                for dy in (-l * 0.5, l * 0.5):
                    mesh.block(cx, cy + dy, z_a, 1.0, 0.3, z_b - z_a, dark)

    # 1787 Haggenmacher Octagonal Drum (z=47.8..55.6 m)
    r_oct = min(w, l) * 0.44
    mesh.prism(_octagon_ring(cx, cy, r_oct, 47.8),
               _octagon_ring(cx, cy, r_oct * 0.96, 55.2), trim)
    mesh.prism(_octagon_ring(cx, cy, r_oct * 1.04, 55.2),
               _octagon_ring(cx, cy, r_oct * 1.04, 55.9), trim)
    if lod <= 1:
        for i in range(8):
            a = math.radians(i * 45.0)
            wx = cx + r_oct * 0.94 * math.cos(a)
            wy = cy + r_oct * 0.94 * math.sin(a)
            mesh.block(wx, wy, 48.8, 0.95 if abs(math.sin(a)) > 0.5 else 0.45,
                       0.95 if abs(math.cos(a)) > 0.5 else 0.45, 5.2, dark)
        # Octagonal cupola balustrade with posts, rail and small pinnacles.
        r_bal = r_oct * 1.07
        for px, py, _ in _octagon_ring(cx, cy, r_bal, 55.20):
            mesh.block(px, py, 55.20, 0.16, 0.16, 0.70, trim)
            mesh.block(px, py, 55.90, 0.12, 0.12, 0.42, trim)
        mesh.prism(_octagon_ring(cx, cy, r_bal, 55.80),
                   _octagon_ring(cx, cy, r_bal, 55.94), trim)

    # Bulbous octagonal zinc/stone cupola dome (z=55.9..60.8 m) + cupola lantern to 62.0 m
    dome_tiers = [
        (55.9, r_oct * 0.98),
        (57.4, r_oct * 0.88),
        (59.0, r_oct * 0.62),
        (60.4, r_oct * 0.28),
    ]
    if lod == 2:
        dome_tiers = [dome_tiers[0], dome_tiers[2], dome_tiers[3]]
    for (za, ra), (zb, rb) in zip(dome_tiers, dome_tiers[1:]):
        mesh.prism(_octagon_ring(cx, cy, ra, za),
                   _octagon_ring(cx, cy, rb, zb), zinc)
    # Finial lantern & golden orb (60.4..62.0 m)
    mesh.prism(_octagon_ring(cx, cy, 0.65, 60.3),
               _octagon_ring(cx, cy, 0.55, 61.3), trim)
    mesh.prism(_octagon_ring(cx, cy, 0.30, 61.3),
               _octagon_ring(cx, cy, 0.06, 62.0), gold)


def build(mesh: lm.Mesh, lod: int) -> None:
    mats = {
        # Warm Zurich Molasse sandstone, closer to the terracotta old town than
        # the previous cool grey; trim and blind-arcade panels stay in the same
        # hue family.
        "stone": lm.material("RorschachSandstone", (0.395, 0.345, 0.255), 0.88),
        "trim": lm.material("SandstoneTrim", (0.445, 0.395, 0.300), 0.85),
        "stone_light": lm.material("SandstoneLight", (0.455, 0.405, 0.310), 0.84),
        "stone_shadow": lm.material("BlindArcadeShadow", (0.275, 0.235, 0.175), 0.94),
        "plinth": lm.material("ZurichPlinth", (0.305, 0.278, 0.215), 0.92),
        "tile": lm.material("TerracottaRoof", (0.20, 0.08, 0.055), 0.80),
        "spire": lm.material("FlecheCopperRed", (0.26, 0.095, 0.065), 0.62, metallic=0.10),
        "zinc": lm.material("CupolaZincGrey", (0.17, 0.19, 0.20), 0.52, metallic=0.30),
        "gold": lm.material("FinialGold", (0.52, 0.40, 0.14), 0.38, metallic=0.75),
        "dark": lm.material("WindowRecess", (0.045, 0.045, 0.05), 0.95),
    }
    stone = mats["stone"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    tile = mats["tile"]
    spire = mats["spire"]
    gold = mats["gold"]
    dark = mats["dark"]

    # 1. Twin West Towers (way/237486663+237489664 South, way/237487584+237489662 North)
    _build_tower(mesh, mats, -25.66, -17.66, -12.72, -4.97, lod)
    _build_tower(mesh, mats, -25.12, -17.74, 6.04, 13.97, lod)

    # 2. Central Nave, West Portal Bay & East Choir (way/237488762 + way/237488763)
    # West portal bay between towers: X=[-25.35..-17.70], Y=[-5.16..5.40]
    mesh.block(-21.52, 0.12, BASE, 7.65, 10.56, -BASE, plinth)
    mesh.block(-21.52, 0.12, 0.0, 7.65, 10.56, 27.2, stone)
    # Main nave + east choir: X=[-17.75..30.35], Y=[-5.16..5.40] (choir narrows slightly on N to +5.32)
    mesh.block(6.30, 0.12, BASE, 48.10, 10.56, -BASE, plinth)
    mesh.block(6.30, 0.12, 0.0, 48.10, 10.56, 28.0, stone)
    mesh.block(6.30, 0.12, 27.4, 48.50, 10.96, 0.8, trim)
    # Nave pitched terracotta roof (eave 28.2 -> ridge 35.0)
    nave_lower = [(-25.2, -5.25, 28.0), (30.45, -5.25, 28.0),
                  (30.45, 5.50, 28.0), (-25.2, 5.50, 28.0)]
    nave_upper = [(-18.5, -0.3, 35.0), (28.5, -0.3, 35.0),
                  (28.5, 0.5, 35.0), (-18.5, 0.5, 35.0)]
    mesh.prism(nave_lower, nave_upper, tile)
    # West gable wall between towers rising into roof (z=27.2..33.0)
    mesh.prism([(-25.35, -5.1, 27.2), (-17.7, -5.1, 27.2), (-17.7, 5.4, 27.2), (-25.35, 5.4, 27.2)],
               [(-25.35, -0.3, 33.2), (-17.7, -0.3, 33.2), (-17.7, 0.5, 33.2), (-25.35, 0.5, 33.2)],
               stone)

    # 3. South Aisle (way/237488764: X=[-17.91..25.57], Y=[-12.74..-5.02])
    mesh.block(3.83, -8.88, BASE, 43.48, 7.72, -BASE, plinth)
    mesh.block(3.83, -8.88, 0.0, 43.48, 7.72, 18.8, stone)
    mesh.block(3.83, -8.98, 18.4, 43.80, 7.90, 0.65, trim)
    # Lean-to south aisle roof (Y=-12.85 eave 19.0 -> Y=-5.0 inner 23.8)
    mesh.prism([(-18.0, -12.85, 19.0), (25.65, -12.85, 19.0),
                (25.65, -5.0, 23.8), (-18.0, -5.0, 23.8)],
               [(-18.0, -5.0, 23.8), (25.65, -5.0, 23.8),
                (25.65, -5.0, 24.0), (-18.0, -5.0, 24.0)], tile)

    # 4. South-East Apse Turret (way/237489985: X=[25.14..28.10], Y=[-11.32..-5.02])
    apse_cx, apse_cy, apse_rx, apse_ry = 25.14, -8.17, 2.96, 3.15
    segs = 10 if lod <= 1 else 6
    a_lo = [(apse_cx, apse_cy - apse_ry, BASE)]
    a_hi = [(apse_cx, apse_cy - apse_ry, 9.6)]
    for i in range(1, segs):
        ang = -math.pi * 0.5 + math.pi * i / segs
        px = apse_cx + apse_rx * math.cos(ang)
        py = apse_cy + apse_ry * math.sin(ang)
        a_lo.append((px, py, BASE))
        a_hi.append((px, py, 9.6))
    a_lo.append((apse_cx, apse_cy + apse_ry, BASE))
    a_hi.append((apse_cx, apse_cy + apse_ry, 9.6))
    mesh.prism(a_lo, a_hi, stone)
    a_roof_top = [(apse_cx, apse_cy, 12.2)] * len(a_hi)
    # Conical half-roof via fan prism slightly offset at apex
    mesh.prism(a_hi, [(apse_cx + 0.15, apse_cy - 0.15, 12.2) if i == 0 else
                      (apse_cx + 0.15, apse_cy + 0.15, 12.2) for i in range(len(a_hi))], tile)

    # 5. North Aisle & North Porch (way/237489663)
    # Main part X=[-17.85..21.34], Y=[5.40..13.80], stepping in on E: X=[4.7..21.3] tapers Y=[13.8->10.5]
    na_pts = [(-17.85, 5.40), (21.34, 5.40), (21.32, 6.88), (19.88, 6.88),
              (19.90, 10.32), (4.66, 11.20), (5.07, 13.78), (-17.85, 13.86)]
    mesh.prism([(x, y, BASE) for x, y in na_pts], [(x, y, 0.0) for x, y in na_pts], plinth)
    mesh.prism([(x, y, 0.0) for x, y in na_pts], [(x, y, 18.8) for x, y in na_pts], stone)
    # North aisle lean-to roof sloping up toward nave wall (Y=5.4)
    na_roof_top = [(-17.85, 5.40, 23.8), (21.34, 5.40, 23.8), (21.32, 5.45, 23.8),
                   (19.88, 5.45, 23.8), (19.90, 5.60, 23.5), (4.66, 5.60, 23.5),
                   (5.07, 5.55, 23.6), (-17.85, 5.45, 23.8)]
    mesh.prism([(x, y, 18.8) for x, y in na_pts], na_roof_top, tile)
    # North projecting transept porch (X=[-15.14..-2.99], Y=[13.61..16.06])
    mesh.block(-9.06, 14.83, BASE, 12.15, 2.45, -BASE + 15.2, stone)
    mesh.prism([(-15.2, 13.6, 15.2), (-2.9, 13.6, 15.2), (-2.9, 16.1, 15.2), (-15.2, 16.1, 15.2)],
               [(-13.8, 13.6, 18.0), (-4.3, 13.6, 18.0), (-4.3, 14.8, 18.0), (-13.8, 14.8, 18.0)], tile)

    # 6. Clerestory & Aisle Romanesque Arched Windows + West Portal
    if lod <= 1:
        # Romanesque blind-arcade friezes on the nave and aisle walls.
        _blind_arcade(mesh, "y", -1, -5.22,
                      [-14.2 + i * 3.5 for i in range(12)], 22.70, 1.0, 1.20,
                      mats, lod)
        _blind_arcade(mesh, "y", 1, 5.46,
                      [-14.2 + i * 3.5 for i in range(12)], 22.70, 1.0, 1.20,
                      mats, lod)
        _blind_arcade(mesh, "y", -1, -12.80,
                      [-14.2 + i * 4.5 for i in range(9)], 17.00, 1.0, 1.20,
                      mats, lod)
        _blind_arcade(mesh, "y", 1, 13.88,
                      [-14.2 + i * 3.5 for i in range(6)], 17.00, 1.0, 1.20,
                      mats, lod)
        _blind_arcade(mesh, "y", 1, 10.95,
                      [7.8 + i * 4.4 for i in range(3)], 17.00, 1.0, 1.20,
                      mats, lod)
        # Clerestory windows (z=24.2..27.0) on nave walls Y=-5.16 and Y=+5.40
        cl_xs = [-14.2, -9.8, -5.4, -1.0, 3.4, 7.8, 12.2, 16.6, 21.0, 25.4]
        for wx in cl_xs:
            mesh.block(wx, -5.22, 24.3, 1.35, 0.3, 2.5, dark)
            mesh.block(wx, 5.46, 24.3, 1.35, 0.3, 2.5, dark)
        # South aisle 2-tier Romanesque windows (Y=-12.74)
        for wx in [-14.2, -9.8, -5.4, -1.0, 3.4, 7.8, 12.2, 16.6, 21.0]:
            mesh.block(wx, -12.80, 12.0, 1.5, 0.3, 4.2, dark)
            if lod == 0:
                mesh.block(wx, -12.80, 4.5, 1.4, 0.3, 3.8, dark)
        # North aisle windows (Y=+13.86 on west half, Y=+10.7 on east half)
        for wx in [-14.2, -9.8, -5.4, -1.0, 3.4]:
            mesh.block(wx, 13.88, 12.0, 1.4, 0.3, 4.0, dark)
        for wx in [7.8, 12.2, 16.6]:
            mesh.block(wx, 10.95, 12.0, 1.4, 0.3, 4.0, dark)
        # Arched west portal with three nested archivolts and a traceried rose.
        _arch_panel(mesh, "x", -1, -25.42, 0.12, 0.9, 3.6, 5.2,
                    mats["dark"], depth=0.015, segs=8)
        for wd, ht in ((3.9, 5.5), (4.4, 5.9), (4.9, 6.3)):
            _arch_trim(mesh, "x", -1, -25.42, 0.12, 0.8, wd, ht,
                       mats["stone_light"], projection=0.05, segs=8)
        _rose_window(mesh, "x", -1, -25.42, 0.12, 18.7, 1.8, mats, lod)
        # East choir tall Gothic lancets with stone mullions and a transom.
        for wy in (-2.4, 0.0, 2.4):
            mesh.block(30.46, wy, 10.5, 0.3, 1.4, 10.5, dark)
        for wy in (-1.2, 1.2):
            mesh.block(30.62, wy, 10.5, 0.06, 0.12, 10.5, stone)
        mesh.block(30.62, 0.0, 15.3, 0.06, 3.9, 0.15, stone)

    # 7. Slender Red Choir Ridge Fleche (way/237489851 at (26.41, 0.36), height 56.0 m)
    fx, fy = 26.41, 0.36
    mesh.block(fx, fy, 32.0, 2.9, 2.7, 5.6, trim)
    mesh.prism(_octagon_ring(fx, fy, 1.55, 37.6),
               _octagon_ring(fx, fy, 1.40, 41.2), trim)
    if lod <= 1:
        for i in range(4):
            a = math.radians(i * 90.0)
            mesh.block(fx + 1.42 * math.cos(a), fy + 1.42 * math.sin(a),
                       38.0, 0.65, 0.65, 2.6, dark)
    mesh.prism(_octagon_ring(fx, fy, 1.52, 41.2),
               _octagon_ring(fx, fy, 0.14, 55.2), spire)
    mesh.prism(_octagon_ring(fx, fy, 0.18, 55.2),
               _octagon_ring(fx, fy, 0.04, 56.2), gold)

    sx, sy = OBB_SHIFT
    mesh.verts = [(x + sx, y + sy, z) for x, y, z in mesh.verts]


if __name__ == "__main__":
    lm.export("grossmunster", SIZE, build, grade=GRADE)
