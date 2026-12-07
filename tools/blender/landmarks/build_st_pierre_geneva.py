"""St. Pierre Cathedral (Cathedrale Saint-Pierre), Geneva — mid-1944 intact exterior.

Author: Iron Skies contributors
Anchor: OSM way/397737238 (Cathedrale Saint-Pierre, OBB 73.935 x 44.412 m,
        heading 106 deg, OBB frame).
Derived from pinned OSM way/397737238 + 10 building:part ways:
  - 1752-56 Neoclassical west portico (way/206261037): 6 Corinthian columns,
    triangular pediment, and behind-pediment hemispherical saucer dome.
  - 12th-13th c. Romanesque-Gothic nave & aisles (way/79211032, 206261033,
    206261034) with terracotta nave roof and dark slate aisle roofs.
  - Projecting SW Chapel of the Maccabees (way/206261038) with steep slate
    gable roof and corner pinnacle turret.
  - Twin square transept/choir towers: Tour Nord (way/206261036, steep
    pyramidal roof & 4 pinnacles to 46 m) and Tour Sud (way/206261035, 43.5 m).
  - Central 1895 Gothic green-copper crossing fleche spire to 71.0 m.
  - Polygonal east choir apse with radiating buttresses & side chapels
    (way/206261031, 206261032).
Intact neutral mid-1944 state: plain architectural exterior.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_mesh as lm  # noqa: E402

SIZE = (73.935, 44.412)
GRADE = (0.0, -10.0)
BASE = -8.5


def _oct_ring(cx: float, cy: float, r: float, z: float,
              rot_deg: float = 22.5) -> list[tuple[float, float, float]]:
    return [(cx + r * math.cos(math.radians(rot_deg + i * 45.0)),
             cy + r * math.sin(math.radians(rot_deg + i * 45.0)), z)
            for i in range(8)]


def _cyl(mesh: lm.Mesh, cx: float, cy: float, z0: float, z1: float,
         r0: float, r1: float, segs: int, mat) -> None:
    lo, hi = [], []
    for i in range(segs):
        a = math.tau * i / segs
        lo.append((cx + r0 * math.cos(a), cy + r0 * math.sin(a), z0))
        hi.append((cx + r1 * math.cos(a), cy + r1 * math.sin(a), z1))
    mesh.prism(lo, hi, mat)


def _build_portico(mesh: lm.Mesh, mats: dict, lod: int) -> None:
    """1752-56 Neoclassical west portico + behind-pediment saucer dome (way/206261037)."""
    stone = mats["stone"]
    trim = mats["trim"]
    slate = mats["slate"]
    dark = mats["dark"]

    # Stepped stylobate plinth (X=[-37.0..-22.1], Y=[-11.8..+15.1])
    mesh.block(-29.5, 1.6, BASE, 14.8, 26.8, -BASE + 1.4, mats["plinth"])
    # Recessed back cella wall & dark main portals (X=[-29.5..-22.1])
    mesh.block(-25.8, 1.6, 1.4, 7.4, 24.4, 15.2, stone)
    if lod <= 1:
        for py in (-7.2, 1.6, 10.4):
            mesh.block(-29.6, py, 1.5, 0.35, 2.8 if py == 1.6 else 1.8, 6.2, dark)

    # 6 giant Corinthian columns along X=-35.4, Y=[-9.2..+12.4]
    col_segs = 10 if lod == 0 else 6
    for cy in (-9.2, -4.9, -0.6, 3.7, 8.0, 12.3):
        _cyl(mesh, -35.4, cy, 1.4, 15.2, 0.72, 0.62, col_segs, trim)
        mesh.block(-35.4, cy, 15.2, 1.5, 1.5, 0.8, trim)
    # Outer pilasters on north/south portico wings
    for sy in (-11.0, 14.2):
        mesh.block(-35.0, sy, 1.4, 1.8, 1.8, 14.6, trim)

    # Entablature & classical triangular pediment (X=[-36.5..-28.5], Y=[-11.8..+15.0])
    mesh.block(-32.5, 1.6, 16.0, 8.2, 26.8, 1.8, trim)
    mesh.prism([(-36.5, -11.8, 17.8), (-28.5, -11.8, 17.8),
                (-28.5, 15.0, 17.8), (-36.5, 15.0, 17.8)],
               [(-36.4, 1.3, 22.8), (-28.6, 1.3, 22.8),
                (-28.6, 1.9, 22.8), (-36.4, 1.9, 22.8)], trim)

    # Low hemispherical saucer dome behind pediment (ref1 & ref3, X=-25.5, Y=1.6)
    dcx, dcy = -25.6, 1.6
    d_segs = 12 if lod <= 1 else 8
    _cyl(mesh, dcx, dcy, 17.5, 20.4, 7.0, 6.8, d_segs, trim)
    for (za, ra), (zb, rb) in (((20.4, 6.6), (22.6, 5.5)), ((22.6, 5.5), (24.4, 3.3)),
                                ((24.4, 3.3), (25.4, 0.6))):
        _cyl(mesh, dcx, dcy, za, zb, ra, rb, d_segs, slate)


def _build_tower(mesh: lm.Mesh, mats: dict, x0: float, x1: float,
                 y0: float, y1: float, eave_z: float, apex_z: float,
                 has_pinnacles: bool, lod: int) -> None:
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    w, l = x1 - x0, y1 - y0
    mesh.block(cx, cy, BASE, w, l, -BASE + eave_z, mats["stone"])
    mesh.block(cx, cy, eave_z - 0.5, w + 0.5, l + 0.5, 0.8, mats["trim"])
    if lod <= 1:
        for dx in (-w * 0.5, w * 0.5):
            mesh.block(cx + dx, cy, 23.0, 0.32, 3.2, 6.8, mats["dark"])
        for dy in (-l * 0.5, l * 0.5):
            mesh.block(cx, cy + dy, 23.0, 3.2, 0.32, 6.8, mats["dark"])
    # Steep pyramidal slate roof + optional 4 corner pinnacles (Tour Nord ref4)
    mesh.prism([(x0 - 0.2, y0 - 0.2, eave_z + 0.3), (x1 + 0.2, y0 - 0.2, eave_z + 0.3),
                (x1 + 0.2, y1 + 0.2, eave_z + 0.3), (x0 - 0.2, y1 + 0.2, eave_z + 0.3)],
               [(cx - 0.3, cy - 0.3, apex_z), (cx + 0.3, cy - 0.3, apex_z),
                (cx + 0.3, cy + 0.3, apex_z), (cx - 0.3, cy + 0.3, apex_z)], mats["slate"])
    if has_pinnacles and lod == 0:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                px, py = cx + sx * (w * 0.44), cy + sy * (l * 0.44)
                mesh.prism(_oct_ring(px, py, 0.55, eave_z + 0.2),
                           _oct_ring(px, py, 0.12, eave_z + 5.2), mats["trim"])


def build(mesh: lm.Mesh, lod: int) -> None:
    mats = {
        "stone": lm.material("GenevaMolasse", (0.41, 0.38, 0.32), 0.88),
        "trim": lm.material("GenevaTrimStone", (0.48, 0.45, 0.38), 0.85),
        "plinth": lm.material("GenevaPlinth", (0.31, 0.29, 0.25), 0.92),
        "tile": lm.material("GenevaTerracotta", (0.27, 0.13, 0.09), 0.82),
        "slate": lm.material("GenevaSlateRoof", (0.14, 0.145, 0.16), 0.78),
        "copper": lm.material("GenevaFlecheCopper", (0.13, 0.33, 0.25), 0.56, metallic=0.18),
        "gold": lm.material("FinialGold", (0.52, 0.40, 0.14), 0.38, metallic=0.75),
        "dark": lm.material("WindowRecess", (0.045, 0.045, 0.05), 0.95),
    }

    # 1. Neoclassical West Portico & Saucer Dome (way/206261037)
    _build_portico(mesh, mats, lod)

    # 2. Central Nave, Crossing & East Choir Spine (way/79211032, X=[-22.5..+31.0], Y=[-7.0..+7.0])
    mesh.block(4.2, 0.0, BASE, 53.6, 13.8, -BASE + 20.8, mats["stone"])
    mesh.block(4.2, 0.0, 20.4, 54.0, 14.2, 0.7, mats["trim"])
    # Pitched terracotta nave & choir roof (eave 21.1 -> ridge 28.8)
    mesh.prism([(-23.0, -7.2, 21.1), (31.2, -7.2, 21.1), (31.2, 7.2, 21.1), (-23.0, 7.2, 21.1)],
               [(-22.5, -0.3, 28.8), (27.5, -0.3, 28.8), (27.5, 0.3, 28.8), (-22.5, 0.3, 28.8)],
               mats["tile"])

    # 3. North & South Side Aisles (way/206261034 N, way/206261033 S)
    mesh.block(-6.4, 10.1, BASE, 34.4, 6.6, -BASE + 12.6, mats["stone"])
    mesh.block(-7.0, -9.8, BASE, 35.0, 6.2, -BASE + 12.6, mats["stone"])
    mesh.prism([(-23.7, 13.4, 12.6), (10.9, 13.4, 12.6), (10.9, 6.8, 16.8), (-23.7, 6.8, 16.8)],
               [(-23.7, 6.8, 16.8), (10.9, 6.8, 16.8), (10.9, 6.8, 17.0), (-23.7, 6.8, 17.0)],
               mats["slate"])
    mesh.prism([(-24.6, -13.0, 12.6), (10.6, -13.0, 12.6), (10.6, -6.8, 16.8), (-24.6, -6.8, 16.8)],
               [(-24.6, -6.8, 16.8), (10.6, -6.8, 16.8), (10.6, -6.8, 17.0), (-24.6, -6.8, 17.0)],
               mats["slate"])

    # 4. SW Chapel of the Maccabees (way/206261038, X=[-36.2..-13.0], Y=[-22.0..-9.0])
    mesh.block(-24.6, -15.5, BASE, 23.2, 11.8, -BASE + 14.5, mats["stone"])
    mesh.prism([(-36.2, -21.5, 14.5), (-13.0, -21.5, 14.5), (-13.0, -9.5, 14.5), (-36.2, -9.5, 14.5)],
               [(-35.8, -15.7, 21.5), (-13.2, -15.7, 21.5), (-13.2, -15.3, 21.5), (-35.8, -15.3, 21.5)],
               mats["slate"])
    if lod <= 1:
        # Octagonal corner pinnacle turret at (-17.5, -19.8, ref1)
        mesh.prism(_oct_ring(-17.5, -20.0, 1.35, 0.0), _oct_ring(-17.5, -20.0, 1.25, 21.0), mats["trim"])
        mesh.prism(_oct_ring(-17.5, -20.0, 1.4, 21.0), _oct_ring(-17.5, -20.0, 0.1, 26.2), mats["slate"])

    # 5. Twin Transept/Choir Towers (way/206261036 North, way/206261035 South)
    _build_tower(mesh, mats, 8.71, 24.19, 10.20, 22.09, 34.0, 46.2, True, lod)    # Tour Nord
    _build_tower(mesh, mats, 8.02, 22.90, -22.37, -10.07, 34.5, 43.5, False, lod) # Tour Sud

    # 6. Polygonal East Choir Apse & Side Chapels (X=[+22.5..+36.8], Y=[-20.2..+20.3])
    choir_pts = [(29.5, -6.6), (33.5, -5.0), (35.4, -2.0), (35.4, 2.0), (33.5, 5.0), (29.5, 6.6)]
    mesh.prism([(x, y, BASE) for x, y in choir_pts], [(x, y, 20.6) for x, y in choir_pts], mats["stone"])
    mesh.prism([(x, y, 20.6) for x, y in choir_pts],
               [(27.5, -0.3, 27.6), (29.5, -0.2, 27.6), (30.5, 0.0, 27.6),
                (30.5, 0.2, 27.6), (29.5, 0.3, 27.6), (27.5, 0.3, 27.6)], mats["tile"])
    # North & South flanking choir chapels (206261032, 206261031) with slate lean-to roofs
    mesh.block(26.5, 11.4, BASE, 8.0, 10.4, -BASE + 12.2, mats["stone"])
    mesh.block(23.7, -11.4, BASE, 4.2, 10.2, -BASE + 12.2, mats["stone"])
    mesh.prism([(22.5, 16.6, 12.2), (30.5, 16.6, 12.2), (30.5, 6.2, 15.6), (22.5, 6.2, 15.6)],
               [(22.5, 6.2, 15.6), (30.5, 6.2, 15.6), (30.5, 6.2, 15.8), (22.5, 6.2, 15.8)], mats["slate"])
    mesh.prism([(21.6, -16.5, 12.2), (25.8, -16.5, 12.2), (25.8, -6.3, 15.6), (21.6, -6.3, 15.6)],
               [(21.6, -6.3, 15.6), (25.8, -6.3, 15.6), (25.8, -6.3, 15.8), (21.6, -6.3, 15.8)], mats["slate"])

    # 7. Central 1895 Green-Copper Gothic Crossing Fleche Spire (71.0 m, ref1 & ref4)
    fx, fy = 15.5, 0.0
    mesh.prism(_oct_ring(fx, fy, 3.6, 26.5), _oct_ring(fx, fy, 3.2, 34.5), mats["stone"])
    mesh.prism(_oct_ring(fx, fy, 3.0, 34.5), _oct_ring(fx, fy, 2.6, 41.5), mats["copper"])
    if lod <= 1:
        for i in range(8):
            a = math.radians(i * 45.0)
            mesh.block(fx + 2.75 * math.cos(a), fy + 2.75 * math.sin(a),
                       35.0, 0.55, 0.55, 5.2, mats["dark"])
        if lod == 0:
            for i in range(4):
                a = math.radians(45.0 + i * 90.0)
                px, py = fx + 3.4 * math.cos(a), fy + 3.4 * math.sin(a)
                mesh.prism(_oct_ring(px, py, 0.48, 33.5), _oct_ring(px, py, 0.1, 40.5), mats["trim"])
    mesh.prism(_oct_ring(fx, fy, 2.55, 41.5), _oct_ring(fx, fy, 0.16, 69.2), mats["copper"])
    mesh.prism(_oct_ring(fx, fy, 0.22, 69.2), _oct_ring(fx, fy, 0.04, 71.0), mats["gold"])

    # 8. Buttress Piers & Clerestory/Aisle Windows
    if lod <= 1:
        for bx in (-16.1, -13.1, -6.1, -4.3, 2.8, 4.7):
            mesh.block(bx, 14.4, BASE, 1.5, 2.2, -BASE + 14.5, mats["trim"])
        # Maccabees Chapel west window & south lancets
        mesh.block(-36.25, -15.5, 4.5, 0.35, 3.2, 7.2, mats["dark"])
        for mx in (-31.0, -25.0, -19.0):
            mesh.block(mx, -21.6, 5.2, 1.5, 0.32, 6.2, mats["dark"])
        for bx in (-22.0, -17.5, -13.0, -8.5, -4.0, 1.0):
            mesh.block(bx, 7.1, 17.5, 1.3, 0.28, 2.6, mats["dark"])
            mesh.block(bx, -7.1, 17.5, 1.3, 0.28, 2.6, mats["dark"])
        # Radiating east choir buttresses (X=34..37)
        for by, ang in ((4.8, 35.0), (1.4, 12.0), (-2.2, -14.0), (-5.5, -38.0)):
            mesh.block(34.8, by, BASE, 3.6, 1.1, -BASE + 16.5, mats["trim"])


if __name__ == "__main__":
    lm.export("st-pierre-geneva", SIZE, build, grade=GRADE)
