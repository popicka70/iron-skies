"""Schweinfurt Ball-Bearing Works (FAG Kugelfischer main plant) — mid-1944 state (spec 0010 R10, germany-south-austria-1944).

Primary Allied strategic bombing target of Operation Pointblank (Kugelfischer
Georg Schaefer & Co., adjacent to Schweinfurt Hauptbahnhof and VKF/SKF plants).
Anchored on the comb-shaped 249 x 103 m industrial production hall footprint
way/31133512 (Georg-Schaefer-Strasse, verified against the USAAF 14 October 1943
annotated reconnaissance photograph, NARA PD).

Mid-1944 state:
- Heavily bombed on 17 August 1943 (Mission 84), 14 October 1943 ('Black
  Thursday', ~67% production capacity temporarily knocked out), February 1944
  ('Big Week') and April 1944. Modelled as a recognisable industrial bombing
  target from 3-6 km: soot-darkened red-brick and concrete production halls,
  10-bay north-light sawtooth (Sheddach) roof ranges, projecting transverse
  machine/heat-treatment finger wings, three tall tapered brick smokestacks
  (62 m, 56 m, 46 m), boiler house, industrial water tower, and two breached/
  collapsed sawtooth roof sections exposing scorched steel truss ribs and
  rubble alongside dark emergency roof patching. Architectural reconstruction
  grounded in the verified OSM plant footprint and 14 Oct 1943 USAAF recon.

OSM anchor: way/31133512 in bayern-261201.osm.pbf (18,026.2 m2, oriented
envelope 249.160 x 102.538 m, +X bearing 45.1710 deg NE along the main
production spine).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_origin 236.79 m
MSL, footprint span 5.18 m from 228.73 to 233.90 m). Deep -10.0 m foundations.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (249.160, 102.538)
BASE = -10.0


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat, top=top)


def _sawtooth_bay_x(m, x0, x1, y0, y1, z_eave, z_peak, mat_roof, mat_glass, mat_wall):
    """One north-light Sheddach sawtooth roof bay spanning Y with ridge along Y."""
    xm = x0 + (x1 - x0) * 0.24  # steep glazed north-light face on -X side, gentler tar-roof slope on +X
    verts = [
        (x0, y0, z_eave), (x1, y0, z_eave), (xm, y0, z_peak),
        (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1, z_peak),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 1, 2), (3, 5, 4)], mat_wall)
    m.add_faces(st, [(0, 2, 5, 3)], mat_glass)  # steep skylight face
    m.add_faces(st, [(2, 1, 4, 5)], mat_roof)   # gentle dark tar-felt slope


def _gable_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_wall):
    xm = 0.5 * (x0 + x1)
    verts = [
        (x0, y0, z_eave), (x1, y0, z_eave), (xm, y0, z_ridge),
        (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 1, 2), (3, 5, 4)], mat_wall)
    m.add_faces(st, [(0, 2, 5, 3), (2, 1, 4, 5), (1, 0, 3, 4)], mat_roof)


def _chimney(m, cx, cy, z0, height, r_base, r_top, mats, lod):
    n = (14, 10, 6)[lod]
    # Square brick pedestal + tall tapered industrial smokestack with soot-blackened crown
    _box(m, cx - r_base * 1.35, cx + r_base * 1.35, cy - r_base * 1.35, cy + r_base * 1.35, BASE, z0 + 6.0, mats["brick_dark"])
    section(m, cx, cy, [
        (z0 + 5.5, r_base),
        (z0 + height * 0.72, r_base * 0.66),
        (z0 + height * 0.88, r_top * 1.12),
    ], mats["brick"], n)
    section(m, cx, cy, [
        (z0 + height * 0.88, r_top * 1.12),
        (z0 + height - 1.2, r_top),
        (z0 + height, r_top * 1.16),
    ], mats["soot"], n)


def build(m, lod):
    # Calibrated dark industrial palette (soot-stained Bavarian red brick, weathered
    # industrial concrete, dark tar-felt sawtooth roofs, dusty skylights, charred bomb scars)
    mats = {
        "brick": material("SchweinfurtFactoryBrick", (0.22, 0.075, 0.028), 0.92),
        "brick_dark": material("SchweinfurtSootBrick", (0.14, 0.05, 0.022), 0.95),
        "concrete": material("SchweinfurtConcrete", (0.18, 0.17, 0.16), 0.93),
        "roof": material("SchweinfurtTarRoof", (0.085, 0.085, 0.092), 0.90),
        "roof_patch": material("SchweinfurtPatchRoof", (0.16, 0.13, 0.10), 0.92),
        "glass": material("SchweinfurtSkylight", (0.09, 0.12, 0.14), 0.45, metallic=0.25),
        "soot": material("SchweinfurtCharSoot", (0.06, 0.06, 0.06), 0.96),
        "rubble": material("SchweinfurtRubble", (0.17, 0.15, 0.13), 0.96),
        "steel": material("SchweinfurtSteelTruss", (0.11, 0.11, 0.12), 0.65, metallic=0.60),
    }
    brick = mats["brick"]
    brick_d = mats["brick_dark"]
    conc = mats["concrete"]
    roof = mats["roof"]
    glass = mats["glass"]
    soot = mats["soot"]

    # --- 1. Main 249 x 62 m Ball-Bearing Machine Hall Spine (x = -124.2..+124.4, y = -27.4..+34.9) ---
    # Deep foundation & soot-darkened industrial brick/concrete perimeter walls (z = BASE..13.5 m)
    _box(m, -124.2, 124.4, -27.4, 34.9, BASE, 12.2, brick)
    # Continuous factory clerestory window bands on long south & north walls
    if lod < 2:
        for yw, ny in ((-27.4, -1), (34.9, 1)):
            for bx in range(-116, 120, 14):
                m.add([
                    (bx - 4.8, yw + 0.09 * ny, 4.5), (bx + 4.8, yw + 0.09 * ny, 4.5),
                    (bx + 4.8, yw + 0.09 * ny, 10.0), (bx - 4.8, yw + 0.09 * ny, 10.0),
                ], [(0, 1, 2, 3) if ny < 0 else (1, 0, 3, 2)], glass)
        # End-wall industrial clerestory window strips on SW (-124.2) & NE (+124.4) facades
        for xw, nx in ((-124.2, -1), (124.4, 1)):
            for by in (-18.0, -4.0, 10.0, 24.0):
                m.add([
                    (xw + 0.09 * nx, by - 5.2, 4.2), (xw + 0.09 * nx, by + 5.2, 4.2),
                    (xw + 0.09 * nx, by + 5.2, 10.0), (xw + 0.09 * nx, by - 5.2, 10.0),
                ], [(0, 1, 2, 3) if nx > 0 else (1, 0, 3, 2)], glass)

    # 12 Sawtooth (Sheddach) Production Bays spanning the 249 m main hall!
    # Bays 3 and 8 are heavily bomb-damaged (1943/44 raids): collapsed roof exposing scorched interior,
    # broken steel roof trusses and rubble heaps; bay 5 carries a weathered timber/tar emergency patch!
    n_bays = 12
    bay_w = (124.2 - (-124.0)) / n_bays
    for k in range(n_bays):
        bx0 = -124.0 + k * bay_w
        bx1 = bx0 + bay_w
        if k in (3, 8):
            # Bomb-breached sawtooth bay (Oct 1943 / Feb 1944 raids): charred floor + collapsed rubble + bent trusses
            _box(m, bx0 + 0.4, bx1 - 0.4, -26.8, 34.2, 12.0, 12.4, soot)
            # Tumbled brick/concrete rubble mounds inside breached bay
            _box(m, bx0 + 2.5, bx1 - 3.5, -18.0, 10.0, 12.2, 14.2, mats["rubble"],
                 top=((bx1 - bx0) * 0.45, 16.0))
            if lod < 2:
                # Surviving exposed steel roof trusses spanning the bombed bay
                for ty in (-18.0, -4.0, 10.0, 24.0):
                    m.beam((bx0 + 0.6, ty, 12.2), (bx0 + bay_w * 0.3, ty, 16.8), 0.35, mats["steel"], sides=4)
                    m.beam((bx0 + bay_w * 0.3, ty, 16.8), (bx1 - 0.6, ty, 12.2), 0.35, mats["steel"], sides=4)
        else:
            rmat = mats["roof_patch"] if k == 5 else roof
            _sawtooth_bay_x(m, bx0, bx1, -27.5, 35.0, 12.2, 17.6, rmat, glass, conc)

    # --- 2. Projecting Transverse Machine & Heat-Treatment Finger Wings (matching exact OSM way/31133512!) ---
    # South projecting wings (y = -27.4 down to -39.5 / -51.2)
    south_wings = [
        (-106.8, -90.8, -38.5, -27.2, 11.8, 15.6),
        (-43.9, -27.9, -51.2, -27.2, 13.5, 18.2),  # Taller central heat-treatment / boiler wing!
        (15.8, 32.0, -38.8, -27.1, 11.8, 15.6),
        (77.1, 93.0, -39.7, -27.0, 11.8, 15.6),
    ]
    for x0, x1, y0, y1, ze, zr in south_wings:
        _box(m, x0, x1, y0, y1, BASE, ze, conc)
        _gable_y(m, x0 - 0.2, x1 + 0.2, y0 - 0.2, y1 + 0.2, ze, zr, roof, conc)

    # North projecting wings matching OSM north comb (y = +34.9 up to +51.2)
    north_wings = [
        (-106.5, -90.5, 34.7, 51.0, 11.6, 15.4),
        (-44.0, -28.0, 34.7, 51.0, 12.2, 16.2),
        (-18.0, 14.0, 34.7, 51.0, 13.8, 18.6),     # Large northern administration / multi-storey press shop
        (16.0, 34.0, 34.7, 51.0, 11.8, 15.6),
        (77.0, 93.0, 34.7, 51.0, 11.6, 15.4),
        (93.0, 124.2, 34.7, 42.5, 10.5, 13.8),
    ]
    for x0, x1, y0, y1, ze, zr in north_wings:
        _box(m, x0, x1, y0, y1, BASE, ze, brick_d)
        _gable_y(m, x0 - 0.2, x1 + 0.2, y0 - 0.2, y1 + 0.2, ze, zr, roof, brick_d)

    # --- 3. Iconic Industrial Skyline Markers (readable from 3-6 km!) ---
    # Three tall tapered red-brick factory smokestacks (62 m, 56 m, 46 m)
    _chimney(m, -36.0, -44.0, 0.0, 62.0, 3.2, 1.5, mats, lod)
    _chimney(m, -21.0, -35.0, 0.0, 56.0, 2.8, 1.35, mats, lod)
    _chimney(m, 85.0, -34.0, 0.0, 46.0, 2.4, 1.2, mats, lod)

    # Elevated industrial steel-and-brick cooling/water tower (z = 32 m) near the central boiler house
    _box(m, -52.0, -44.5, -35.5, -28.0, BASE, 22.0, brick_d)
    section(m, -48.25, -31.75, [(22.0, 4.6), (29.5, 4.6), (32.5, 0.4)], mats["steel"], (12, 8, 6)[lod])


export("schweinfurt-kugelfischer", SIZE, build, grade=(0.0, 0.0))
