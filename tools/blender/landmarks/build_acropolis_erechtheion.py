"""Erechtheion, Acropolis of Athens — mid-1944 state (spec 0010 R26, greece-1944).

Mnesikles / Philokles, 421-406 BC (Pentelic marble Ionic temple with dark
Eleusinian limestone frieze band; restored by Nikolaos Balanos 1902-1909, so
standing in its iconic restored form throughout mid-1944).

Features matching OSM way/910010334 (29.68 x 25.71 m, bearing 68.60 deg):
  - Main rectangular Ionic temple body (x in [-10.5 .. +14.8], y in [-8.6 .. +5.4],
    roofless open ashlar interior, walls rising to ~8.3 m above east stylobate):
    - East hexastyle Ionic portico (+X, 6 slender Ionic columns, h = 6.58 m);
    - West facade (-X, tall closed podium carrying 4 engaged Ionic half-columns
      framing 3 open window bays, matching CC BY ref 20240531_1308_9630.jpg).
  - North Tetrastyle Ionic Porch (+Y, x in [-14.8 .. -1.0], y in [+2.7 .. +12.9]):
    seated ~2.6 m lower on the north terrace with 4+2 tall Ionic columns
    (h = 7.63 m) carrying a coffered flat marble roof slab.
  - South Porch of the Caryatids (-Y, x in [-10.8 .. -3.3], y in [-12.8 .. -8.6]):
    raised marble podium (z = 0..2.75 m), 6 sculpted Caryatid maiden supports
    (4 south front, 2 returns) carrying the flat Ionic entablature roof.
  - Deep -14.0 m Acropolis limestone foundation skirt for ground_fit = "max_skirt"
    (GLO-90 H_c = 138.42 m, H_ring = 133.73..142.11 m, span 8.38 m).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (29.68, 25.71)
BASE = -14.0


def make_materials():
    return {
        "marble": material("ErechMarble", (0.39, 0.295, 0.175), 0.85),
        "marble_hi": material("ErechLight", (0.46, 0.355, 0.22), 0.82),
        "marble_dk": material("ErechWeathered", (0.28, 0.21, 0.12), 0.89),
        "frieze": material("EleusinianStone", (0.14, 0.135, 0.13), 0.90),
        "stone": material("AcropolisLimestone", (0.26, 0.20, 0.125), 0.93),
        "stone_dk": material("AcropolisFoundation", (0.20, 0.155, 0.095), 0.95),
    }


def add_ionic_column(m, cx, cy, z0, h, r, mats, lod):
    """Slender Attic-Ionic column with moulded torus base and volute capital."""
    segs = (12, 8, 6)[lod]
    # Plinth + Attic torus base
    m.block(cx, cy, z0, r * 2.7, r * 2.7, 0.26, mats["marble_hi"])
    section(m, cx, cy, [
        (z0 + 0.26, r * 1.28),
        (z0 + 0.56, r * 1.00),
        (z0 + h - 0.58, r * 0.84),
        (z0 + h - 0.25, r * 1.15),
    ], mats["marble"], segs)
    # Ionic volute cushion & abacus
    m.block(cx, cy, z0 + h - 0.28, r * 3.1, r * 2.1, 0.28, mats["marble_hi"])


def add_caryatid(m, cx, cy, z0, h, mats, lod):
    """Tapered classical draped maiden support (original geometric silhouette)."""
    segs = (10, 6, 4)[lod]
    # Draped lower chiton skirt, waist, torso, head/basket capital (kalathos)
    section(m, cx, cy, [
        (z0, 0.33),
        (z0 + h * 0.45, 0.30),
        (z0 + h * 0.62, 0.24),
        (z0 + h * 0.78, 0.31),
        (z0 + h * 0.84, 0.18),
        (z0 + h * 0.92, 0.22),
        (z0 + h, 0.36),
    ], mats["marble_hi"], segs)
    m.block(cx, cy, z0 + h - 0.14, 0.78, 0.78, 0.16, mats["marble_hi"])


def build(m, lod):
    mats = make_materials()

    # --- 1. Main Body Footprint & Deep Limestone Foundation (x in [-10.5..14.8], y in [-8.6..5.4]) ---
    m.block(2.15, -1.60, BASE, 25.30, 14.00, -BASE + 0.6, mats["stone_dk"])
    # Stepped marble crepidoma for main temple (z = 0.6 .. 1.4)
    m.block(2.15, -1.60, 0.60, 25.10, 13.80, 0.80, mats["marble_dk"])
    z_fl = 1.40

    # Hollow roofless cella walls (x in [-10.2 .. +11.6], y in [-8.2 .. +5.0], wall thickness 1.0 m)
    wall_h = 6.90  # top at z = 8.30 m
    # North cella wall (y = +4.55)
    m.block(0.70, +4.55, z_fl, 21.8, 1.0, wall_h, mats["marble"])
    # South cella wall (y = -7.75)
    m.block(0.70, -7.75, z_fl, 21.8, 1.0, wall_h, mats["marble"])
    # East cella wall (x = +10.8, behind east portico) with central doorway gap
    m.block(10.8, -5.0, z_fl, 1.0, 5.4, wall_h - 0.6, mats["marble"])
    m.block(10.8, +2.2, z_fl, 1.0, 5.4, wall_h - 0.6, mats["marble"])
    # Internal cross-wall stub
    m.block(1.2, -1.60, z_fl, 0.95, 11.4, 3.2, mats["marble_dk"])

    # West facade (x = -9.95): high closed lower podium wall + 4 engaged Ionic half-columns & 3 open bays
    m.block(-9.95, -1.60, z_fl, 1.15, 13.3, 3.1, mats["marble"])
    # Corner anta piers at north/south ends of west facade
    m.block(-9.95, -7.70, z_fl + 3.1, 1.15, 1.4, wall_h - 3.1, mats["marble"])
    m.block(-9.95, +4.50, z_fl + 3.1, 1.15, 1.4, wall_h - 3.1, mats["marble"])
    # 4 engaged Ionic columns along the west upper wall
    for k in range(4):
        wy = -5.5 + k * (7.8 / 3.0)
        add_ionic_column(m, -9.95, wy, z_fl + 3.1, wall_h - 3.1, 0.34, mats, lod)

    # Dark Eleusinian limestone frieze + marble cornice running around the main body top
    z_top = z_fl + wall_h
    for sx, sy, sw, sl in [
        (0.70, +4.55, 22.0, 1.15),
        (0.70, -7.75, 22.0, 1.15),
        (-9.95, -1.60, 1.25, 13.5),
    ]:
        m.block(sx, sy, z_top, sw, sl, 0.58, mats["frieze"])
        m.block(sx, sy, z_top + 0.58, sw + 0.25, sl + 0.25, 0.42, mats["marble_hi"])
    # Weathered partial west pediment corner stub (seen in CC BY photo)
    m.block(-9.95, +2.6, z_top + 1.0, 1.2, 4.2, 1.1, mats["marble_hi"], top=(1.0, 1.4))

    # --- 2. East Hexastyle Ionic Portico (+X, x = +14.0, y in [-7.8 .. +4.6]) ---
    for k in range(6):
        ey = -7.65 + k * (12.10 / 5.0)
        add_ionic_column(m, 14.05, ey, z_fl, 6.58, 0.38, mats, lod)
    # East architrave, Eleusinian frieze & cornice connecting back to cella walls
    z_ea = z_fl + 6.58
    m.block(14.05, -1.60, z_ea, 1.10, 13.4, 0.55, mats["marble"])
    m.block(14.05, -1.60, z_ea + 0.55, 1.08, 13.3, 0.55, mats["frieze"])
    m.block(14.05, -1.60, z_ea + 1.10, 1.35, 13.7, 0.40, mats["marble_hi"])
    # Return entablature beams linking East portico to cella corners
    for ry in (-7.75, +4.55):
        m.block(12.5, ry, z_ea, 3.6, 1.05, 0.55, mats["marble"])
        m.block(12.5, ry, z_ea + 0.55, 3.6, 1.02, 0.55, mats["frieze"])
        m.block(12.5, ry, z_ea + 1.10, 3.8, 1.28, 0.40, mats["marble_hi"])

    # --- 3. North Tetrastyle Ionic Porch (+Y, x in [-14.8 .. -1.0], y in [+2.7 .. +12.85]) ---
    # Sits lower on the north slope (stylobate at z = -0.8 m, tall 7.63 m columns!)
    m.block(-7.90, +7.80, BASE, 13.80, 10.10, -BASE - 0.80, mats["stone_dk"])
    m.block(-7.90, +7.80, -1.40, 13.50, 9.80, 0.60, mats["marble_dk"])
    z_np = -0.80
    h_np = 7.63
    # 4 front columns along y = +12.15 + 2 return columns at y = +8.65
    nx_cols = [-14.0, -9.9, -5.8, -1.7]
    for nx in nx_cols:
        add_ionic_column(m, nx, 12.15, z_np, h_np, 0.44, mats, lod)
    add_ionic_column(m, -14.0, 8.65, z_np, h_np, 0.44, mats, lod)
    add_ionic_column(m, -1.7, 8.65, z_np, h_np, 0.44, mats, lod)
    # Full Ionic entablature + Eleusinian frieze + flat coffered marble roof over North Porch
    z_nt = z_np + h_np  # 6.83 m
    m.block(-7.85, 8.85, z_nt, 13.5, 7.8, 0.60, mats["marble"])
    m.block(-7.85, 8.85, z_nt + 0.60, 13.4, 7.7, 0.58, mats["frieze"])
    m.block(-7.85, 8.85, z_nt + 1.18, 13.9, 8.2, 0.46, mats["marble_hi"])

    # --- 4. South Porch of the Caryatids (-Y, x in [-10.75 .. -3.30], y in [-12.85 .. -8.55]) ---
    m.block(-7.02, -10.70, BASE, 7.45, 4.30, -BASE + 1.40, mats["stone_dk"])
    # High solid Pentelic marble podium (z = 1.40 .. 3.95)
    m.block(-7.02, -10.70, z_fl, 7.20, 4.10, 2.35, mats["marble"])
    m.block(-7.02, -10.70, z_fl + 2.35, 7.45, 4.30, 0.24, mats["marble_hi"])
    z_cp = z_fl + 2.59  # 3.99 m
    # 6 Caryatid maidens (4 along south front y = -12.35, 2 returns at y = -10.25)
    cx_list = [-10.1, -8.05, -6.0, -3.95]
    for cx in cx_list:
        add_caryatid(m, cx, -12.35, z_cp, 2.30, mats, lod)
    add_caryatid(m, -10.1, -10.25, z_cp, 2.30, mats, lod)
    add_caryatid(m, -3.95, -10.25, z_cp, 2.30, mats, lod)
    # Iconic flat Ionic entablature & coffered roof over the Caryatids (z = 6.29 .. 7.40)
    z_ct = z_cp + 2.30
    m.block(-7.02, -10.70, z_ct, 7.35, 4.35, 0.68, mats["marble"])
    m.block(-7.02, -10.70, z_ct + 0.68, 7.65, 4.65, 0.40, mats["marble_hi"])


if __name__ == "__main__":
    # Grade at highest uphill SE GLO-90 point (14.84, -12.86 m -> 143.33 m MSL).
    export("acropolis-erechtheion", SIZE, build, grade=(14.84, -12.86))
