"""Propylaia, Acropolis of Athens — mid-1944 state (spec 0010 R26, greece-1944).

Mnesikles, 437-432 BC (Pentelic marble monumental Doric/Ionic entrance complex
of the Acropolis; central hall ceiling beams and east portico restored by
Nikolaos Balanos in 1909-1917, standing in this form throughout mid-1944).

OSM anchor: relation/12352555 in pinned greece-261204.osm.pbf (49.91 x 33.77 m
envelope, bearing 150.20 deg: +X SSE toward Temple of Athena Nike, -X NNW
toward Pinakotheke wing, +Y ENE into the Acropolis plateau, -Y WSW down the
western approach ramp).
Plan geometry matches the surveyed OSM outer ring:
  - Pinakotheke (NW wing): x in [-24.96..-8.20], y in [-16.88..-3.55]
  - Flanking west anta walls framing the open central stair court:
    north anta x in [-6.53..-4.91], south anta x in [+14.26..+15.84], y in [-9.18..+3.92]
  - Central Gateway Hall (west portico y ~ +3.8, central Ionic hall, 5-gate
    cross-wall y ~ +9.8, east portico y ~ +16.0): x in [-7.38..+15.89], y in [+3.21..+16.88]
  - SW wing (next to Athena Nike): x in [+17.51..+24.96], y in [-14.36..-3.72]

Height source: europe-geodetic-1944 (Copernicus DEM GLO-90; H_c = 134.75 m,
H_ring = 124.08..140.01 m, span 15.93 m) -> placed with ground_fit = "max_skirt"
and a -20.0 m stepped limestone retaining foundation.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (49.913, 33.768)
BASE = -20.0


def make_materials():
    return {
        "marble": material("PropMarble", (0.38, 0.285, 0.165), 0.85),
        "marble_hi": material("PropLight", (0.45, 0.345, 0.21), 0.83),
        "marble_dk": material("PropWeathered", (0.27, 0.20, 0.115), 0.89),
        "stone": material("AcropolisLimestone", (0.26, 0.20, 0.125), 0.93),
        "stone_dk": material("AcropolisFoundation", (0.20, 0.155, 0.095), 0.95),
    }


def add_doric_col(m, cx, cy, z0, h, r, mats, lod):
    segs = (12, 8, 6)[lod]
    section(m, cx, cy, [
        (z0, r),
        (z0 + h - 0.72, r * 0.78),
        (z0 + h - 0.34, r * 1.04),
    ], mats["marble"], segs)
    m.block(cx, cy, z0 + h - 0.34, r * 2.15, r * 2.15, 0.34, mats["marble_hi"])


def add_ionic_col(m, cx, cy, z0, h, r, mats, lod):
    segs = (12, 8, 6)[lod]
    m.block(cx, cy, z0, r * 2.5, r * 2.5, 0.26, mats["marble_hi"])
    section(m, cx, cy, [
        (z0 + 0.26, r * 1.22),
        (z0 + 0.54, r),
        (z0 + h - 0.48, r * 0.84),
        (z0 + h - 0.22, r * 1.12),
    ], mats["marble"], segs)
    m.block(cx, cy, z0 + h - 0.22, r * 2.8, r * 2.0, 0.22, mats["marble_hi"])


def build(m, lod):
    mats = make_materials()

    # --- 1. Pinakotheke (NW Wing: x in [-24.95..-8.20], y in [-16.85..-3.58]) ---
    m.block(-16.58, -10.22, BASE, 16.70, 13.25, -BASE + 1.0, mats["stone_dk"])
    m.block(-16.58, -10.22, 1.0, 16.50, 13.05, 0.70, mats["marble_dk"])
    z_pin = 1.70
    h_pin = 8.40
    m.block(-24.25, -10.22, z_pin, 1.10, 12.80, h_pin, mats["marble"])      # NW outer wall
    m.block(-16.58, -16.20, z_pin, 16.30, 1.10, h_pin, mats["marble"])      # SW outer wall
    m.block(-16.58, -4.22, z_pin, 16.30, 1.10, h_pin, mats["marble"])       # NE wall
    m.block(-14.10, -13.6, z_pin, 0.95, 4.4, h_pin - 0.5, mats["marble_dk"])
    m.block(-14.10, -6.8, z_pin, 0.95, 4.4, h_pin - 0.5, mats["marble_dk"])
    for py in (-13.2, -10.2, -7.2):
        add_doric_col(m, -8.85, py, z_pin, 5.95, 0.55, mats, lod)
    m.block(-8.85, -10.22, z_pin + 5.95, 1.15, 12.6, 1.15, mats["marble"])
    m.block(-8.85, -10.22, z_pin + 7.10, 1.35, 12.9, 0.45, mats["marble_hi"])
    m.block(-24.25, -10.22, z_pin + h_pin, 1.35, 13.0, 0.48, mats["marble_hi"])
    m.block(-16.58, -16.20, z_pin + h_pin, 16.5, 1.35, 0.48, mats["marble_hi"])
    m.block(-16.58, -4.22, z_pin + h_pin, 16.5, 1.35, 0.48, mats["marble_hi"])

    # --- 2. Flanking West Anta Walls & Wings Bridging to Central Hall ---
    # North anta wall (x in [-6.53..-4.91], y in [-9.18..+3.92]) + bridge to Pinakotheke
    m.block(-5.72, -2.63, BASE, 1.62, 13.10, -BASE + 1.5, mats["stone_dk"])
    m.block(-5.72, -2.63, 1.50, 1.50, 13.00, 8.80, mats["marble"])
    m.block(-5.72, -2.63, 10.30, 1.75, 13.20, 0.50, mats["marble_hi"])
    m.block(-7.36, -4.06, BASE, 1.68, 0.92, -BASE + 9.2, mats["marble_dk"])

    # South anta wall (x in [+14.26..+15.84], y in [-9.18..+6.60]) + bridge to SW wing
    m.block(15.05, -1.30, BASE, 1.58, 15.75, -BASE + 1.5, mats["stone_dk"])
    m.block(15.05, -1.30, 1.50, 1.48, 15.65, 8.80, mats["marble"])
    m.block(15.05, -1.30, 10.30, 1.72, 15.85, 0.50, mats["marble_hi"])
    m.block(16.68, -4.16, BASE, 1.68, 0.92, -BASE + 8.6, mats["marble_dk"])

    # --- 3. Central Propylaia Gateway Hall (x in [-7.35..+15.85], y in [+3.21..+16.88]) ---
    # Exact surveyed footprint matching the north & east wings and open west stair recess!
    # West/north block (x in [-7.35..+8.05], y in [+3.21..+16.88])
    m.block(0.35, 10.04, BASE, 15.40, 13.65, -BASE + 1.5, mats["stone_dk"])
    m.block(0.35, 10.04, 1.50, 15.20, 13.45, 0.70, mats["marble_dk"])
    # East/south block (x in [+7.64..+15.85], y in [+7.10..+16.20])
    m.block(11.75, 11.65, BASE, 8.20, 9.10, -BASE + 1.5, mats["stone_dk"])
    m.block(11.75, 11.65, 1.50, 8.10, 8.95, 0.90, mats["marble_dk"])

    z_wh = 2.20
    z_eh = 2.50
    # Flanking ashlar side walls of Central Hall (x = -6.70 and x = +15.10)
    m.block(-6.70, 10.04, z_wh, 1.20, 13.40, 9.2, mats["marble"])
    m.block(15.10, 11.65, z_wh, 1.20, 9.00, 9.2, mats["marble"])

    # Five-gateway cross-wall at y = 9.4 (separating west Ionic hall from east portico)
    for px0, px1 in [(-6.2, -3.8), (-2.1, -0.5), (1.3, 2.0), (5.9, 6.6), (8.4, 10.0), (11.7, 14.5)]:
        m.block(0.5 * (px0 + px1), 9.40, z_wh, px1 - px0, 1.30, 9.0, mats["marble"])
    m.block(4.20, 9.40, z_wh + 7.8, 21.6, 1.40, 1.4, mats["marble_hi"])

    # West Hexastyle Doric Portico along y = +3.90 (4 west-center + 2 south cols spanning antae)
    wx_cols = [-5.4, -1.8, 1.6, 5.8, 9.4, 13.2]
    for wx in wx_cols:
        # Columns sit on the surveyed portico line (south 2 step back along the recess at y=7.6)
        cy = 3.95 if wx < 7.8 else 7.65
        add_doric_col(m, wx, cy, z_wh, 8.60, 0.76, mats, lod)
    # West architrave & partial frieze over the 4 north-west portico columns
    m.block(0.35, 3.95, z_wh + 8.60, 14.6, 1.45, 1.15, mats["marble"])
    m.block(0.35, 3.95, z_wh + 9.75, 14.4, 1.35, 1.00, mats["marble_dk"])

    # Central Hall Interior Ionic Colonnade + Balanos 1909-17 coffered marble ceiling beams
    for ix in (1.5, 6.2):
        for iy in (5.6, 7.6):
            add_ionic_col(m, ix, iy, z_wh, 9.50, 0.50, mats, lod)
        m.block(ix, 6.6, z_wh + 9.50, 1.00, 6.2, 0.90, mats["marble_hi"])
    if lod < 2:
        for iy in (5.2, 7.4):
            m.block(-2.6, iy, z_wh + 10.25, 8.4, 0.78, 0.52, mats["marble"])

    # East Hexastyle Doric Portico (y = +15.80, facing Parthenon): 6 Doric cols + pediment stub
    for wx in wx_cols:
        add_doric_col(m, wx, 15.80, z_eh, 8.40, 0.74, mats, lod)
    z_ea = z_eh + 8.40
    m.block(4.20, 15.80, z_ea, 21.6, 1.50, 1.15, mats["marble"])
    m.block(4.20, 15.80, z_ea + 1.15, 21.4, 1.40, 1.00, mats["marble_dk"])
    m.block(4.20, 15.80, z_ea + 2.15, 22.0, 1.85, 0.48, mats["marble_hi"])
    m.block(4.20, 15.80, z_ea + 2.63, 15.6, 1.05, 1.50, mats["marble_dk"], top=(5.8, 0.85))

    # --- 4. South-West Wing (+X side: x in [+17.51..+24.95], y in [-14.35..-3.75]) ---
    m.block(21.23, -9.05, BASE, 7.42, 10.60, -BASE + 1.2, mats["stone_dk"])
    m.block(21.23, -9.05, 1.20, 7.25, 10.40, 0.55, mats["marble_dk"])
    m.block(24.30, -9.05, 1.75, 1.10, 10.20, 7.60, mats["marble"])
    m.block(21.23, -4.30, 1.75, 7.10, 1.10, 7.60, mats["marble"])
    for sy in (-13.1, -10.1, -7.1):
        add_doric_col(m, 18.20, sy, 1.75, 5.95, 0.54, mats, lod)
    m.block(18.20, -10.1, 7.70, 1.10, 7.4, 1.10, mats["marble"])


if __name__ == "__main__":
    # Grade at highest uphill east portico point (15.24, 16.20 m -> 140.01 m MSL).
    export("acropolis-propylaia", SIZE, build, grade=(15.24, 16.20))
