"""Fraumuenster, Zurich — mid-1944 intact exterior.

Author: Iron Skies contributors
Anchor: OSM way/89967877 (Fraumuenster, OBB 62.308 x 31.297 m, heading 87 deg,
        OBB frame).
Derived from pinned OSM way/89967877 + building:part way/1181160880:
  - Gothic three-aisled basilica nave (X=[-30.5..+0.6]) with stepped aisle
    buttresses, clerestory lancets, and pitched dark weathered tile roof.
  - North & South Transepts (X=[+0.6..+19.4], Y=[-15.5..+14.3]) with tall
    traceried transept windows.
  - Flat-ended Romanesque East Choir (X=[+19.3..+30.3]) with three tall
    round-arched east lancet windows and hipped roof overlooking the Limmat.
  - Square North Choir/Transept Tower (way/1181160880, X=[12.16..19.38],
    Y=[6.94..14.42]): 39.5 m sandstone shaft, four steep clock gables with
    1732 dark/gold clock faces, and slender 85.0 m green copper spire.
Intact neutral mid-1944 state: plain architectural exterior, no banners.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_mesh as lm  # noqa: E402

SIZE = (62.308, 31.297)
GRADE = (0.0, -10.0)
BASE = -9.0


def _oct_ring(cx: float, cy: float, r: float, z: float,
              rot_deg: float = 22.5) -> list[tuple[float, float, float]]:
    return [(cx + r * math.cos(math.radians(rot_deg + i * 45.0)),
             cy + r * math.sin(math.radians(rot_deg + i * 45.0)), z)
            for i in range(8)]


def _build_gable_pyramid(mesh: lm.Mesh, cx: float, cy: float, hw: float,
                         z0: float, z1: float, mat) -> None:
    """Four steep triangular clock gables at tower crown (X and Y faces)."""
    # N/S gables
    for sy in (-1.0, 1.0):
        pts = [
            (cx - hw, cy + sy * hw, z0),
            (cx + hw, cy + sy * hw, z0),
            (cx, cy + sy * hw, z1),
            (cx, cy, z1),
        ]
        s = len(mesh.verts)
        mesh.verts.extend(pts)
        faces = [(0, 1, 2), (0, 2, 3), (1, 3, 2)] if sy < 0 else [(0, 2, 1), (0, 3, 2), (1, 2, 3)]
        mesh.add_faces(s, faces, mat)
    # E/W gables
    for sx in (-1.0, 1.0):
        pts = [
            (cx + sx * hw, cy - hw, z0),
            (cx + sx * hw, cy + hw, z0),
            (cx + sx * hw, cy, z1),
            (cx, cy, z1),
        ]
        s = len(mesh.verts)
        mesh.verts.extend(pts)
        faces = [(0, 2, 1), (0, 3, 2), (1, 2, 3)] if sx < 0 else [(0, 1, 2), (0, 2, 3), (1, 3, 2)]
        mesh.add_faces(s, faces, mat)


def _add_clock_disc(mesh: lm.Mesh, cx: float, cy: float, r: float, zc: float,
                    axis: str, sign: float, mat_face, mat_rim, segs: int = 12) -> None:
    pts_rim = []
    pts_in = []
    for i in range(segs):
        a = math.tau * i / segs
        ca, sa = math.cos(a), math.sin(a)
        if axis == "x":
            pts_rim.append((cx + sign * 0.14, cy + r * ca, zc + r * sa))
            pts_in.append((cx + sign * 0.22, cy + r * 0.82 * ca, zc + r * 0.82 * sa))
        else:
            pts_rim.append((cx + r * ca, cy + sign * 0.14, zc + r * sa))
            pts_in.append((cx + r * 0.82 * ca, cy + sign * 0.22, zc + r * 0.82 * sa))
    flip = (sign < 0) ^ (axis == "y")
    order = tuple(reversed(range(segs))) if flip else tuple(range(segs))
    s = len(mesh.verts)
    mesh.verts.extend(pts_rim)
    mesh.add_faces(s, [order], mat_rim)
    s2 = len(mesh.verts)
    mesh.verts.extend(pts_in)
    mesh.add_faces(s2, [order], mat_face)


def build(mesh: lm.Mesh, lod: int) -> None:
    stone = lm.material("FraumunsterSandstone", (0.31, 0.29, 0.245), 0.88)
    trim = lm.material("FraumunsterTrim", (0.36, 0.335, 0.285), 0.85)
    plinth = lm.material("FraumunsterPlinth", (0.24, 0.23, 0.20), 0.92)
    tile = lm.material("WeatheredTileRoof", (0.17, 0.11, 0.085), 0.82)
    copper = lm.material("FraumunsterCopper", (0.12, 0.34, 0.26), 0.56, metallic=0.18)
    gold = lm.material("ClockAndFinialGold", (0.54, 0.42, 0.14), 0.36, metallic=0.75)
    dark = lm.material("GothicWindowDark", (0.045, 0.045, 0.05), 0.95)

    # 1. Central Basilica Nave & Crossing (X=[-30.5..+19.3], Y=[-5.6..+4.8])
    mesh.block(-5.6, -0.4, BASE, 49.8, 10.4, -BASE + 21.0, stone)
    mesh.block(-5.6, -0.4, 20.6, 50.2, 10.8, 0.7, trim)
    # Nave & crossing pitched roof (eave 21.3 -> ridge 29.8)
    mesh.prism([(-30.6, -5.8, 21.3), (19.4, -5.8, 21.3), (19.4, 5.0, 21.3), (-30.6, 5.0, 21.3)],
               [(-29.2, -0.4, 29.8), (19.3, -0.4, 29.8), (19.3, -0.2, 29.8), (-29.2, -0.2, 29.8)],
               tile)
    # West portal / stair projection (X=[-31.2..-29.5], Y=[-7.6..+5.6])
    mesh.block(-30.3, -1.0, BASE, 1.6, 13.0, -BASE + 12.0, plinth)

    # 2. North & South Side Aisles (X=[-29.6..+1.0], Y=[+4.8..+10.5] and [-12.0..-5.6])
    mesh.block(-14.3, 7.65, BASE, 30.6, 5.7, -BASE + 13.8, stone)
    mesh.block(-14.0, -8.8, BASE, 30.4, 6.4, -BASE + 13.8, stone)
    # Lean-to aisle roofs
    mesh.prism([(-29.7, 10.6, 13.8), (1.0, 10.6, 13.8), (1.0, 4.7, 17.6), (-29.7, 4.7, 17.6)],
               [(-29.7, 4.7, 17.6), (1.0, 4.7, 17.6), (1.0, 4.7, 17.8), (-29.7, 4.7, 17.8)], tile)
    mesh.prism([(-29.3, -12.1, 13.8), (1.3, -12.1, 13.8), (1.3, -5.5, 17.6), (-29.3, -5.5, 17.6)],
               [(-29.3, -5.5, 17.6), (1.3, -5.5, 17.6), (1.3, -5.5, 17.8), (-29.3, -5.5, 17.8)], tile)

    # Stepped Gothic aisle buttresses along N (Y=+10.3..11.8) & S (Y=-12.2..-11.0)
    if lod <= 1:
        for bx in (-28.8, -22.8, -18.1, -13.4, -8.7, -4.0):
            mesh.block(bx, 11.0, BASE, 1.25, 1.5, -BASE + 13.4, trim)
            mesh.block(bx, -12.1, BASE, 1.25, 1.3, -BASE + 13.4, trim)

    # 3. North & South Transepts (X=[+0.6..+19.3])
    # North transept (X=[+0.6..+12.2], Y=[+4.8..+14.3], north gable)
    mesh.block(6.4, 9.55, BASE, 11.6, 9.5, -BASE + 21.0, stone)
    mesh.prism([(0.5, 4.8, 21.0), (12.3, 4.8, 21.0), (12.3, 14.3, 21.0), (0.5, 14.3, 21.0)],
               [(6.2, 4.8, 28.8), (6.6, 4.8, 28.8), (6.6, 13.8, 28.8), (6.2, 13.8, 28.8)], tile)
    # South transept (X=[+1.3..+19.4], Y=[-14.1..-5.6]) + buttress piers to Y=-15.5
    mesh.block(10.35, -9.85, BASE, 18.1, 8.5, -BASE + 21.0, stone)
    mesh.prism([(1.2, -14.2, 21.0), (19.5, -14.2, 21.0), (19.5, -5.5, 21.0), (1.2, -5.5, 21.0)],
               [(10.1, -13.6, 28.8), (10.6, -13.6, 28.8), (10.6, -5.5, 28.8), (10.1, -5.5, 28.8)], tile)
    if lod <= 1:
        for bx in (12.2, 19.9):
            mesh.block(bx, -14.4, BASE, 2.2, 2.2, -BASE + 16.5, trim)

    # 4. Flat-Ended East Choir (X=[+19.3..+30.3], Y=[-7.4..+8.6])
    mesh.block(24.8, 0.3, BASE, 11.0, 15.2, -BASE + 21.2, stone)
    mesh.block(28.0, 8.2, BASE, 5.2, 2.8, -BASE + 16.0, trim)
    mesh.block(29.8, -7.1, BASE, 2.8, 2.6, -BASE + 16.0, trim)
    # Hipped choir roof (21.2 -> 28.8) matching ref3_limmat_view & ref4_spire
    mesh.prism([(19.2, -7.5, 21.2), (30.5, -7.5, 21.2), (30.5, 8.2, 21.2), (19.2, 8.2, 21.2)],
               [(19.4, -0.4, 28.8), (27.4, -0.4, 28.8), (27.4, 0.6, 28.8), (19.4, 0.6, 28.8)], tile)

    # 5. Gothic Lancet & Clerestory Windows
    if lod <= 1:
        # North & South Clerestory bays
        for wx in (-25.5, -20.5, -15.8, -11.0, -6.3, -1.6):
            mesh.block(wx, 4.9, 18.2, 1.3, 0.28, 2.4, dark)
            mesh.block(wx, -5.7, 18.2, 1.3, 0.28, 2.4, dark)
        # Aisle tall Gothic lancets
        for wx in (-25.8, -20.5, -15.8, -11.0, -6.3, -1.6):
            mesh.block(wx, 10.6, 4.2, 1.4, 0.3, 6.4, dark)
            if lod == 0:
                mesh.block(wx, -12.1, 4.2, 1.4, 0.3, 6.4, dark)
        # Tall North Transept window facing Munsterhof (X=6.4, Y=14.3, ref2)
        mesh.block(6.4, 14.4, 7.5, 2.8, 0.35, 11.2, dark)
        mesh.block(6.4, -14.2, 7.5, 2.6, 0.35, 10.5, dark)
        # Three tall East Choir Romanesque lancets facing Limmat (X=30.3, ref3/ref4)
        for wy, zh in ((-3.2, 9.5), (0.3, 11.5), (3.8, 9.5)):
            mesh.block(30.36, wy, 5.5, 0.35, 1.45, zh, dark)
        # West large traceried window
        mesh.block(-30.65, -0.4, 8.5, 0.35, 3.4, 9.5, dark)

    # 6. North Choir/Transept Tower & 85 m Slender Green Copper Spire
    # way/1181160880: X=[12.16..19.38], Y=[6.94..14.42]
    tcx, tcy = 15.77, 10.68
    tw, tl = 7.22, 7.48
    hw = 3.60
    mesh.block(tcx, tcy, BASE, tw, tl, -BASE + 39.5, stone)
    for sz in (22.0, 29.8, 39.2):
        mesh.block(tcx, tcy, sz, tw + 0.4, tl + 0.4, 0.6, trim)
    if lod <= 1:
        # Belfry arched windows below clock gables (z=31.2..37.2)
        for dx in (-hw, hw):
            mesh.block(tcx + dx, tcy, 31.2, 0.32, 1.8, 5.8, dark)
        for dy in (-tl * 0.5, tl * 0.5):
            mesh.block(tcx, tcy + dy, 31.2, 1.8, 0.32, 5.8, dark)

    # Four steep clock gables (z=39.5..46.8) + 1732 dark/gold clock faces
    _build_gable_pyramid(mesh, tcx, tcy, hw, 39.5, 46.8, trim)
    if lod <= 1:
        segs = 12 if lod == 0 else 8
        for ax, sgn in (("x", -1.0), ("x", 1.0), ("y", -1.0), ("y", 1.0)):
            fx = tcx + (sgn * hw if ax == "x" else 0.0)
            fy = tcy + (sgn * hw if ax == "y" else 0.0)
            _add_clock_disc(mesh, fx, fy, 1.95, 41.8, ax, sgn, dark, gold, segs)

    # Corner copper turret pinnacles at gable valleys (ref4_spire)
    if lod == 0:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                px, py = tcx + sx * (hw - 0.35), tcy + sy * (hw - 0.35)
                mesh.prism(_oct_ring(px, py, 0.45, 40.5),
                           _oct_ring(px, py, 0.08, 45.2), copper)

    # Slender octagonal patinated green copper spire (z=42.2..83.4 m) + finial to 85.0 m
    mesh.prism(_oct_ring(tcx, tcy, 3.25, 42.2),
               _oct_ring(tcx, tcy, 1.85, 56.0), copper)
    mesh.prism(_oct_ring(tcx, tcy, 1.85, 56.0),
               _oct_ring(tcx, tcy, 0.14, 83.4), copper)
    mesh.prism(_oct_ring(tcx, tcy, 0.20, 83.4),
               _oct_ring(tcx, tcy, 0.04, 85.0), gold)


if __name__ == "__main__":
    lm.export("fraumunster", SIZE, build, grade=GRADE)
