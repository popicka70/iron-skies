"""Basel Muenster (Basler Muenster), Basel — mid-1944 intact exterior.

Author: Iron Skies contributors
Anchor: OSM way/137472252 (Basler Muenster, OBB 74.347 x 45.354 m, heading
        46 deg, OBB frame).
Derived from pinned OSM way/137472252 + building:parts way/407464919
(Georgsturm, 64.2 m N) & way/407464920 (Martinsturm, 62.7 m S):
  - Rich red Vosges/Buntsandstein sandstone double-aisled Gothic basilica
    with flying buttresses, patinated green copper aisle roofs, north & south
    transepts, and 5/8 polygonal east choir with radiating buttresses over the
    Pfalz Rhine terrace.
  - Iconic patterned glazed tile roof (green, gold-ochre, terracotta diamond
    bands along the nave, transept, and choir roofs).
  - Twin unequal openwork Gothic spires: Georgsturm (N, 64.2 m) and
    Martinsturm (S, 62.7 m) with square lower stages, two balustrade galleries,
    octagonal belfry lanterns with 4 corner pinnacles, and slender stone spires,
    plus the east choir ridge fleche (~42 m).
Intact neutral mid-1944 state: plain architectural exterior.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_mesh as lm  # noqa: E402

SIZE = (74.347, 45.354)
GRADE = (-10.0, 0.0)
BASE = -11.0


def _oct_ring(cx: float, cy: float, r: float, z: float,
              rot_deg: float = 22.5) -> list[tuple[float, float, float]]:
    return [(cx + r * math.cos(math.radians(rot_deg + i * 45.0)),
             cy + r * math.sin(math.radians(rot_deg + i * 45.0)), z)
            for i in range(8)]


def _build_spire_tower(mesh: lm.Mesh, mats: dict, x0: float, x1: float,
                       y0: float, y1: float, apex_h: float, lod: int) -> None:
    red = mats["red"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    dark = mats["dark"]

    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    w, l = x1 - x0, y1 - y0
    belfry_z = 34.4
    oct_top = apex_h - 17.5

    # Retaining base + 3 square red sandstone tower stages
    mesh.block(cx, cy, BASE, w, l, -BASE, plinth)
    mesh.block(cx, cy, 0.0, w, l, belfry_z, red)

    # Two bold overhanging balustrade galleries (z=19.2 and z=34.2)
    for gz in (19.2, belfry_z - 0.2):
        mesh.block(cx, cy, gz, w + 0.75, l + 0.75, 1.0, trim)

    if lod <= 1:
        # Twin Gothic pointed lancet openings on stages 2 & 3
        for z_a, z_b in ((21.0, 26.5), (27.8, 33.4)):
            for dx in (-w * 0.5, w * 0.5):
                mesh.block(cx + dx, cy, z_a, 0.3, 1.8, z_b - z_a, dark)
            for dy in (-l * 0.5, l * 0.5):
                mesh.block(cx, cy + dy, z_a, 1.8, 0.3, z_b - z_a, dark)

    # Octagonal Gothic belfry lantern (34.4..oct_top) + 4 corner pinnacles
    r_oct = min(w, l) * 0.43
    mesh.prism(_oct_ring(cx, cy, r_oct, belfry_z + 0.8),
               _oct_ring(cx, cy, r_oct * 0.94, oct_top), red)
    mesh.prism(_oct_ring(cx, cy, r_oct * 1.04, oct_top),
               _oct_ring(cx, cy, r_oct * 1.04, oct_top + 0.8), trim)
    if lod <= 1:
        for i in range(8):
            a = math.radians(i * 45.0)
            wx, wy = cx + r_oct * 0.92 * math.cos(a), cy + r_oct * 0.92 * math.sin(a)
            mesh.block(wx, wy, belfry_z + 2.0,
                       0.85 if abs(math.sin(a)) > 0.5 else 0.4,
                       0.85 if abs(math.cos(a)) > 0.5 else 0.4,
                       oct_top - belfry_z - 3.2, dark)
        if lod == 0:
            for sx in (-1.0, 1.0):
                for sy in (-1.0, 1.0):
                    px, py = cx + sx * (w * 0.40), cy + sy * (l * 0.40)
                    mesh.prism(_oct_ring(px, py, 0.48, belfry_z + 0.8),
                               _oct_ring(px, py, 0.12, oct_top + 3.2), trim)

    # Slender octagonal perforated stone Gothic spire to apex_h
    mesh.prism(_oct_ring(cx, cy, r_oct * 0.92, oct_top + 0.8),
               _oct_ring(cx, cy, 0.18, apex_h - 0.8), red)
    mesh.prism(_oct_ring(cx, cy, 0.25, apex_h - 0.8),
               _oct_ring(cx, cy, 0.05, apex_h), trim)


def _patterned_pitched_roof(mesh: lm.Mesh, x0: float, x1: float, y0: float, y1: float,
                            z_eave: float, z_ridge: float, mats: dict, lod: int,
                            *, n_bands: int = 10, hip_east: float = 0.0) -> None:
    """Steep pitched roof with patterned green/gold/terracotta glazed tile stripes."""
    yc = 0.5 * (y0 + y1)
    mesh.prism([(x0, y0, z_eave), (x1, y0, z_eave), (x1, y1, z_eave), (x0, y1, z_eave)],
               [(x0, yc - 0.2, z_ridge), (x1 - hip_east, yc - 0.2, z_ridge),
                (x1 - hip_east, yc + 0.2, z_ridge), (x0, yc + 0.2, z_ridge)],
               mats["tile_red"])
    if lod <= 1:
        # Raised mosaic chevron/diamond bands along roof slopes (green & ochre glazed tiles)
        bands = n_bands if lod == 0 else max(4, n_bands // 2)
        span = (x1 - hip_east - x0 - 1.5)
        bw = span / (bands * 2.0)
        for i in range(bands):
            bx = x0 + 0.8 + i * (span / bands)
            mat = mats["tile_green"] if i % 2 == 0 else mats["tile_gold"]
            for sy in (-1.0, 1.0):
                ye = y0 if sy < 0 else y1
                pts_lo = [(bx, ye - sy * 0.15, z_eave + 0.1),
                          (bx + bw, ye - sy * 0.15, z_eave + 0.1),
                          (bx + bw, yc + sy * 0.22, z_ridge + 0.05),
                          (bx, yc + sy * 0.22, z_ridge + 0.05)]
                pts_hi = [(p[0], p[1] + sy * 0.06, p[2] + 0.06) for p in pts_lo]
                mesh.prism(pts_lo, pts_hi, mat)


def build(mesh: lm.Mesh, lod: int) -> None:
    mats = {
        "red": lm.material("VosgesRedSandstone", (0.41, 0.24, 0.19), 0.88),
        "trim": lm.material("SandstoneTrimLight", (0.48, 0.29, 0.23), 0.85),
        "plinth": lm.material("PfalzBaseStone", (0.29, 0.18, 0.15), 0.92),
        "tile_red": lm.material("GlazedTileRed", (0.31, 0.14, 0.10), 0.72),
        "tile_green": lm.material("GlazedTileGreen", (0.14, 0.29, 0.17), 0.65),
        "tile_gold": lm.material("GlazedTileOchre", (0.45, 0.35, 0.15), 0.65),
        "copper": lm.material("AisleCopperGreen", (0.15, 0.31, 0.24), 0.60, metallic=0.15),
        "dark": lm.material("GothicLancetDark", (0.045, 0.045, 0.05), 0.95),
    }

    # 1. Twin Unequal West Spires (way/407464919 Georgsturm N, way/407464920 Martinsturm S)
    _build_spire_tower(mesh, mats, -35.87, -28.62, 7.12, 14.32, 64.2, lod)   # Georgsturm N
    _build_spire_tower(mesh, mats, -35.98, -29.02, -11.64, -4.19, 62.7, lod) # Martinsturm S

    # 2. Central Basilica Nave & West Portal Bay (X=[-35.95..+21.0], Y=[-4.5..+7.3])
    mesh.block(-32.45, 1.4, BASE, 7.1, 11.4, -BASE + 22.8, mats["red"])
    mesh.block(-3.9, 1.4, BASE, 50.0, 12.2, -BASE + 22.8, mats["red"])
    mesh.block(-3.9, 1.4, 22.4, 50.4, 12.6, 0.7, mats["trim"])
    _patterned_pitched_roof(mesh, -35.6, 21.1, -4.8, 7.6, 23.0, 32.2, mats, lod, n_bands=11)

    # 3. Inner & Outer North Aisles (X=[-35.8..+21.0], Y=[+7.2..+20.3])
    mesh.block(-7.4, 13.8, BASE, 56.8, 13.1, -BASE + 12.8, mats["red"])
    # Copper lean-to aisle roof (Y=20.4 eave 12.8 -> Y=7.2 inner 18.2)
    mesh.prism([(-35.9, 20.4, 12.8), (21.1, 20.4, 12.8), (21.1, 7.2, 18.2), (-35.9, 7.2, 18.2)],
               [(-35.9, 7.2, 18.2), (21.1, 7.2, 18.2), (21.1, 7.2, 18.4), (-35.9, 7.2, 18.4)],
               mats["copper"])

    # 4. Inner & Outer South Aisles (X=[-35.8..+15.6], Y=[-17.2..-4.5])
    mesh.block(-10.1, -10.85, BASE, 51.4, 12.7, -BASE + 12.8, mats["red"])
    mesh.prism([(-35.9, -17.3, 12.8), (15.7, -17.3, 12.8), (15.7, -4.5, 18.2), (-35.9, -4.5, 18.2)],
               [(-35.9, -4.5, 18.2), (15.7, -4.5, 18.2), (15.7, -4.5, 18.4), (-35.9, -4.5, 18.4)],
               mats["copper"])

    # 5. North & South Transepts + Cloister Wing Projection
    # North transept (X=[+2.5..+16.5], Y=[+7.2..+20.3]) + gable
    mesh.block(9.5, 13.8, BASE, 13.8, 12.6, -BASE + 22.4, mats["red"])
    _patterned_pitched_roof(mesh, 2.5, 16.5, 7.2, 20.0, 22.4, 30.8, mats, lod, n_bands=4)
    # South transept & cloister wing (X=[+2.6..+15.5], Y=[-21.9..-4.5])
    mesh.block(9.05, -13.2, BASE, 12.9, 17.4, -BASE + 22.4, mats["red"])
    mesh.prism([(2.6, -21.9, 22.4), (15.5, -21.9, 22.4), (15.5, -4.5, 22.4), (2.6, -4.5, 22.4)],
               [(8.8, -21.5, 30.8), (9.3, -21.5, 30.8), (9.3, -4.5, 30.8), (8.8, -4.5, 30.8)],
               mats["tile_red"])
    if lod <= 1:
        for i, y_band in enumerate((-19.5, -15.5, -11.5, -7.5)):
            mat = mats["tile_green"] if i % 2 == 0 else mats["tile_gold"]
            for sx in (-1.0, 1.0):
                xe = 2.6 if sx < 0 else 15.5
                xr = 8.8 if sx < 0 else 9.3
                mesh.prism([(xe, y_band, 22.5), (xe, y_band + 1.8, 22.5),
                            (xr, y_band + 1.8, 30.85), (xr, y_band, 30.85)],
                           [(xe - sx * 0.06, y_band, 22.56), (xe - sx * 0.06, y_band + 1.8, 22.56),
                            (xr - sx * 0.06, y_band + 1.8, 30.91), (xr - sx * 0.06, y_band, 30.91)],
                           mat)

    # 6. Polygonal 5/8 East Choir & Ambulatory over Pfalz Terrace (X=[+20.5..+33.5])
    choir_pts = [(20.5, -12.0), (27.4, -10.1), (32.5, -4.4), (33.4, -3.2),
                 (33.5, 6.0), (32.5, 6.8), (27.4, 12.3), (20.5, 14.3)]
    mesh.prism([(x, y, BASE) for x, y in choir_pts], [(x, y, 0.0) for x, y in choir_pts], mats["plinth"])
    mesh.prism([(x, y, 0.0) for x, y in choir_pts], [(x, y, 22.4) for x, y in choir_pts], mats["red"])
    # Hipped/conical patterned choir roof (22.4 -> 31.8)
    c_top = [(21.0, -0.2, 31.8), (24.5, -0.2, 31.8), (27.2, -0.2, 31.8), (27.8, 0.0, 31.8),
             (27.8, 2.2, 31.8), (27.2, 2.4, 31.8), (24.5, 2.4, 31.8), (21.0, 2.4, 31.8)]
    mesh.prism([(x, y, 22.4) for x, y in choir_pts], c_top, mats["tile_red"])
    # Slender east choir ridge fleche (ref3_wehrli_pd, ~42.5 m)
    mesh.prism(_oct_ring(25.0, 1.1, 1.3, 30.5), _oct_ring(25.0, 1.1, 1.15, 34.5), mats["trim"])
    mesh.prism(_oct_ring(25.0, 1.1, 1.25, 34.5), _oct_ring(25.0, 1.1, 0.12, 42.5), mats["copper"])

    # Radiating east buttress piers & flying buttresses along N/S walls
    if lod <= 1:
        # Two radiating NE & SE polygonal choir buttress spurs connected cleanly into apse
        mesh.block(33.8, 6.9, BASE, 6.2, 1.2, -BASE + 19.5, mats["trim"])
        mesh.block(33.8, -4.3, BASE, 6.2, 1.2, -BASE + 19.5, mats["trim"])
        # Side chapel buttress piers along N (Y=20.6) & S (Y=-17.6)
        for bx in (-27.8, -22.0, -16.3, -12.0, -6.3, -2.0):
            mesh.block(bx, 20.7, BASE, 0.9, 1.2, -BASE + 14.5, mats["trim"])
            mesh.block(bx, -17.7, BASE, 0.9, 1.2, -BASE + 14.5, mats["trim"])
            if lod == 0:
                # Pinnacles & flyers
                mesh.block(bx, 20.6, 14.5, 0.7, 0.8, 3.2, mats["trim"])
                mesh.block(bx, -17.6, 14.5, 0.7, 0.8, 3.2, mats["trim"])
        # Clerestory & aisle lancets + west rose/portal
        for wx in (-24.5, -19.0, -13.5, -8.0, -2.5, 3.0):
            mesh.block(wx, 7.6, 19.2, 1.2, 0.3, 2.6, mats["dark"])
            mesh.block(wx, -4.6, 19.2, 1.2, 0.3, 2.6, mats["dark"])
        for wx in (-25.0, -19.2, -14.2, -9.2, -4.2):
            mesh.block(wx, 20.4, 4.2, 1.4, 0.3, 5.8, mats["dark"])
            mesh.block(wx, -17.3, 4.2, 1.4, 0.3, 5.8, mats["dark"])
        # West main portal & central rose window (X=-35.9)
        mesh.block(-36.0, 1.4, 0.8, 0.35, 3.6, 6.2, mats["dark"])
        mesh.block(-36.0, 1.4, 14.8, 0.35, 4.4, 4.4, mats["dark"])
        # East apse lancets
        mesh.block(33.5, 1.4, 8.5, 0.35, 2.0, 10.5, mats["dark"])


if __name__ == "__main__":
    lm.export("basel-munster", SIZE, build, grade=GRADE)
