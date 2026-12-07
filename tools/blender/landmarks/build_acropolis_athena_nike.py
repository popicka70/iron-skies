"""Temple of Athena Nike & Pyrgos Bastion, Acropolis — mid-1944 state (spec 0010 R26, greece-1944).

Callicrates, c. 427-424 BC (Pentelic marble Ionic amphiprostyle tetrastyle
temple, 8.27 x 5.44 m stylobate, 4.07 m Ionic columns, perched atop the
monumental ~8 m battered limestone Pyrgos bastion overlooking the western
approach to the Propylaia). Dismantled and rebuilt on its reinforced bastion by
Nikolaos Balanos & Anastasios Orlandos in 1935-1940, so standing intact in 1944.

OSM anchor: relation/12352554 in pinned greece-261204.osm.pbf (9.08 x 6.03 m
envelope, bearing 257.61 deg: +X WSW overlooking Philopappos/ramp, -X ENE
facing Propylaia).
Height source: europe-geodetic-1944 (Copernicus DEM GLO-90; H_c = 128.29 m,
H_ring = 126.64..129.99 m, span 3.36 m) -> placed with ground_fit = "max_skirt".
The Pyrgos bastion rises from z = -12.0 m footing to z = +7.8 m (+7.8 m above
the ~130 m local GLO-90 slope), seating the temple at ~137.8 m MSL right beside
the Propylaia SW wing (matching historical photographs).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (9.08, 6.03)
BASE = -12.0


def make_materials():
    return {
        "marble": material("NikeMarble", (0.40, 0.305, 0.18), 0.84),
        "marble_hi": material("NikeLight", (0.47, 0.365, 0.225), 0.82),
        "marble_dk": material("NikeWeathered", (0.28, 0.21, 0.125), 0.88),
        "bastion": material("PyrgosLimestone", (0.27, 0.21, 0.135), 0.92),
        "bastion_dk": material("PyrgosFoot", (0.21, 0.165, 0.105), 0.95),
    }


def add_ionic_col(m, cx, cy, z0, h, r, mats, lod):
    segs = (12, 8, 6)[lod]
    m.block(cx, cy, z0, r * 2.6, r * 2.6, 0.18, mats["marble_hi"])
    section(m, cx, cy, [
        (z0 + 0.18, r * 1.24),
        (z0 + 0.38, r),
        (z0 + h - 0.34, r * 0.84),
        (z0 + h - 0.16, r * 1.12),
    ], mats["marble"], segs)
    m.block(cx, cy, z0 + h - 0.16, r * 2.9, r * 2.0, 0.16, mats["marble_hi"])


def build(m, lod):
    mats = make_materials()

    # --- 1. Monumental Battered Limestone Pyrgos Bastion (z = -12.0 .. +13.8 m) ---
    # At base = 130.0 m MSL, +13.8 m seats the Nike terrace at ~143.8 m MSL right
    # beside the Propylaia SW terrace and proudly above the stepped SW wall parapet.
    z_bast = 13.80
    m.block(0.0, 0.0, BASE, 9.05, 6.00, -BASE + z_bast - 0.60, mats["bastion_dk"], top=(8.96, 5.96))
    # Dressed upper bastion ashlar parapet course + projecting coping cornice
    m.block(0.0, 0.0, z_bast - 0.60, 8.96, 5.96, 0.40, mats["bastion"])
    m.block(0.0, 0.0, z_bast - 0.20, 9.08, 6.03, 0.22, mats["marble_dk"])

    # --- 2. Three-step Pentelic Marble Crepidoma (stylobate 8.27 x 5.44 m) ---
    m.block(0.0, 0.0, z_bast + 0.02, 8.85, 5.82, 0.24, mats["marble_dk"])
    m.block(0.0, 0.0, z_bast + 0.26, 8.56, 5.63, 0.24, mats["marble"])
    m.block(0.0, 0.0, z_bast + 0.50, 8.27, 5.44, 0.24, mats["marble_hi"])
    z_sty = z_bast + 0.74

    # --- 3. Solid Ashlar Marble Cella (4.0 x 4.2 m, open east entrance) ---
    h_col = 4.07
    m.block(0.0, +1.85, z_sty, 4.10, 0.56, h_col, mats["marble"])      # South wall
    m.block(0.0, -1.85, z_sty, 4.10, 0.56, h_col, mats["marble"])      # North wall
    m.block(+1.75, 0.0, z_sty, 0.56, 3.80, h_col, mats["marble"])      # West rear wall
    # East anta piers + 2 slender pillars framing the cella entrance (-X)
    m.block(-1.75, +1.65, z_sty, 0.56, 0.90, h_col, mats["marble"])
    m.block(-1.75, -1.65, z_sty, 0.56, 0.90, h_col, mats["marble"])
    m.block(-1.75, +0.55, z_sty, 0.36, 0.36, h_col, mats["marble_hi"])
    m.block(-1.75, -0.55, z_sty, 0.36, 0.36, h_col, mats["marble_hi"])

    # --- 4. Amphiprostyle Tetrastyle Ionic Porticos (4 columns West +X and 4 columns East -X) ---
    ys = [-2.22, -0.74, +0.74, +2.22]
    for sx in (-3.62, +3.62):
        for cy in ys:
            add_ionic_col(m, sx, cy, z_sty, h_col, 0.26, mats, lod)

    # --- 5. Continuous Ionic Entablature, Frieze & Geison Cornice (z = 12.61 .. 13.85 m) ---
    z_ent = z_sty + h_col
    # Hollow perimeter architrave + sculpted frieze + projecting cornice
    for x, y, w, l in [
        (0.0, +2.22, 8.05, 0.68),
        (0.0, -2.22, 8.05, 0.68),
        (+3.62, 0.0, 0.68, 5.10),
        (-3.62, 0.0, 0.68, 5.10),
    ]:
        m.block(x, y, z_ent, w, l, 0.44, mats["marble"])
        m.block(x, y, z_ent + 0.44, w * 0.98, l * 0.98, 0.46, mats["marble_dk"])
        m.block(x, y, z_ent + 0.90, w + 0.24, l + 0.24, 0.32, mats["marble_hi"])


if __name__ == "__main__":
    # Grade at highest east ring vertex (-4.54, -3.01 m -> 129.99 m MSL).
    export("acropolis-athena-nike", SIZE, build, grade=(-4.54, -3.01))
