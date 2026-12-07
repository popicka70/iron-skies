"""Vyborg Library (Alvar Aalto, 1935) — mid-June 1944 (spec 0010 R29 companion).

Anchor: relation/2144530 (amenity=library, building=civic) in the pinned
north-western federal district extract (northwestern-fed-district-261204.osm.pbf).
Oriented envelope: 34.688 x 67.854 m, +X bearing 8.4212 deg (NNE toward park),
+Y WNW, -Y ESE (toward Suvorov Ave), Z up; placement origin H0 = 10.49 m MSL.

Mid-June 1944 state (just before Vyborg fell on 20 June 1944):
Alvar Aalto's white Functionalist library stood with its signature offset
rectilinear volumes intact: the taller Reading/Lending Hall & Book Stack block
(-Y/SW, 11.4 m parapet) with its grid of conical roof skylights (several
darkened/boarded from 1940-44 wartime blast damage), the intermediate 2-storey
administration/staircase volume with recessed vertical glass stair tower, the
projecting dark grey-slate entrance portico (+X park side), and the long lower
Lecture Hall wing (+Y/NW, 7.0 m parapet) with continuous panoramic ground
curtain-wall glazing and upper clerestory strip. Plain architectural exterior
only (no flags, banners, or regime insignia).

Ground: park slope ring_h spans 8.87..11.87 m MSL (dz = -1.62..+1.38 m from H0).
Basement/plinth walls descend continuously to BASE = -2.2 m so the downhill
Suvorov Ave end sits firmly grounded while uphill NW windows stay clear.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (34.688, 67.854)
BASE = -2.2


def _circle_pts(r, z, n, cx=0.0, cy=0.0):
    return [
        (cx + r * math.cos(2.0 * math.pi * i / n), cy + r * math.sin(2.0 * math.pi * i / n), z)
        for i in range(n)
    ]


def _ring_strip(mesh, r0, r1, mat, *, smooth=True):
    n = len(r0)
    s = len(mesh.verts)
    mesh.verts.extend(r0)
    mesh.verts.extend(r1)
    faces = [
        (s + i, s + (i + 1) % n, s + n + (i + 1) % n, s + n + i)
        for i in range(n)
    ]
    mesh.add_faces(0, faces, mat, smooth=smooth)


def _cap_disc(mesh, pts, mat, *, up=True):
    n = len(pts)
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    cz = sum(p[2] for p in pts) / n
    ci = len(mesh.verts)
    mesh.verts.append((cx, cy, cz))
    s = len(mesh.verts)
    mesh.verts.extend(pts)
    faces = [
        (ci, s + i, s + (i + 1) % n) if up else (ci, s + (i + 1) % n, s + i)
        for i in range(n)
    ]
    mesh.add_faces(0, faces, mat, smooth=False)


def _box_xy(mesh, x0, x1, y0, y1, z0, z1, mat):
    """Axis-aligned prism matching exact footprint bounds [x0..x1, y0..y1, z0..z1]."""
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    mesh.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def build(mesh, lod):
    # Weathered warm Functionalist stucco & architectural finishes (linear PBR)
    stucco_white = material("aalto_white_stucco", (0.74, 0.73, 0.70), 0.85)
    plinth_concrete = material("basement_concrete", (0.34, 0.34, 0.33), 0.90)
    slate_portico = material("portico_dark_slate", (0.20, 0.22, 0.24), 0.72)
    roof_tar = material("flat_roof_bitumen", (0.14, 0.14, 0.14), 0.90)
    parapet_cap = material("parapet_metal_cap", (0.38, 0.39, 0.40), 0.62, metallic=0.25)
    glass_dark = material("window_glazing", (0.05, 0.07, 0.08), 0.16, metallic=0.25)
    mullion_dark = material("window_mullion", (0.13, 0.13, 0.13), 0.50, metallic=0.35)
    skylight_glass = material("skylight_dome_glass", (0.28, 0.34, 0.36), 0.22, metallic=0.15)
    skylight_boarded = material("skylight_wartime_patch", (0.18, 0.15, 0.11), 0.88)

    # 1. Exact OSM plan volumes (matching relation/2144530 [0..23] to ~0.99 IoU)
    # A. Main Reading & Lending Hall volume (X = -14.25..+4.60, Y = -33.93..+8.05)
    # Basement concrete plinth (-2.2..1.1 m) + upper white stucco box (1.1..11.2 m)
    _box_xy(mesh, -14.25, 4.60, -33.93, 8.05, BASE, 1.10, plinth_concrete)
    _box_xy(mesh, -14.25, 4.60, -33.93, 8.05, 1.10, 11.20, stucco_white)
    # Recessed dark bitumen roof deck inside shallow parapet (z = 11.20..11.55)
    _box_xy(mesh, -14.05, 4.40, -33.73, 7.85, 11.20, 11.28, roof_tar)
    if lod <= 1:
        # Crisp parapet walls around main hall roof
        _box_xy(mesh, -14.25, -13.92, -33.93, 8.05, 11.20, 11.55, stucco_white)
        _box_xy(mesh, 4.27, 4.60, -33.93, 8.05, 11.20, 11.55, stucco_white)
        _box_xy(mesh, -13.92, 4.27, -33.93, -33.60, 11.20, 11.55, stucco_white)
        _box_xy(mesh, -13.92, 4.27, 7.72, 8.05, 11.20, 11.55, stucco_white)

    # B. West (-X) protruding stair/service bay (X = -17.34..-14.25, Y = -11.63..-4.21)
    _box_xy(mesh, -17.34, -14.25, -11.63, -4.21, BASE, 1.10, plinth_concrete)
    _box_xy(mesh, -17.34, -14.25, -11.63, -4.21, 1.10, 11.20, stucco_white)
    _box_xy(mesh, -17.24, -14.25, -11.53, -4.31, 11.20, 11.28, roof_tar)

    # C. East (+X) 2-storey administration/lobby core (X = +4.60..+14.10, Y = -16.08..+8.05)
    _box_xy(mesh, 4.60, 14.10, -16.08, 8.05, BASE, 1.10, plinth_concrete)
    _box_xy(mesh, 4.60, 14.10, -16.08, 8.05, 1.10, 7.90, stucco_white)
    _box_xy(mesh, 4.60, 13.90, -15.88, 7.85, 7.90, 7.98, roof_tar)
    if lod <= 1:
        _box_xy(mesh, 13.80, 14.10, -16.08, 8.05, 7.90, 8.20, stucco_white)
        _box_xy(mesh, 4.60, 13.80, -16.08, -15.78, 7.90, 8.20, stucco_white)

    # D. Long NW (+Y) Lecture Hall / Newspaper wing (X = +2.28..+14.03, Y = +8.05..+33.92)
    _box_xy(mesh, 2.28, 14.03, 8.05, 33.92, BASE, 1.45, plinth_concrete)
    _box_xy(mesh, 2.28, 14.03, 8.05, 33.92, 1.45, 6.85, stucco_white)
    _box_xy(mesh, 2.48, 13.83, 8.05, 33.72, 6.85, 6.93, roof_tar)
    if lod <= 1:
        _box_xy(mesh, 13.75, 14.03, 8.05, 33.92, 6.85, 7.12, stucco_white)
        _box_xy(mesh, 2.28, 2.56, 8.05, 33.92, 6.85, 7.12, stucco_white)
        _box_xy(mesh, 2.56, 13.75, 33.64, 33.92, 6.85, 7.12, stucco_white)

    # E. Projecting dark grey-slate Entrance Portico on +X park facade (X = +14.03..+17.34, Y = -10.03..+4.89)
    _box_xy(mesh, 14.03, 17.34, -10.03, 4.89, BASE, 5.20, slate_portico)
    _box_xy(mesh, 14.03, 17.24, -9.93, 4.79, 5.20, 5.28, roof_tar)

    # 2. Architectural Glazing & Curtain Walls (LOD0 and LOD1)
    if lod <= 1:
        # Entrance portico recessed glass double doors (on +X face, left half Y = -8.6..-2.4)
        _box_xy(mesh, 17.18, 17.39, -8.55, -2.35, 0.85, 4.45, glass_dark)
        _box_xy(mesh, 17.34, 17.75, -8.85, -2.05, BASE, 0.85, plinth_concrete)

        # Long Lecture Hall ground-floor panoramic window band along +X facade (Y = +6.0..+32.6)
        _box_xy(mesh, 13.94, 14.16, 6.00, 32.60, 1.85, 4.65, glass_dark)
        # Upper clerestory ribbon above entrance & lecture hall along +X (Y = -9.6..+32.6)
        _box_xy(mesh, 13.96, 14.16, -9.60, 32.60, 5.55, 6.45, glass_dark)

        # Vertical gridded staircase curtain window at the step-back near Y = -15.9..-11.2, X = +14.0
        _box_xy(mesh, 13.96, 14.16, -15.20, -11.40, 1.50, 7.45, glass_dark)

        # Tall Reading Hall horizontal row of 4 ground windows on -Y / -X park-street faces
        for wy in (-29.8, -25.4, -21.0, -16.6):
            _box_xy(mesh, -14.32, -14.10, wy - 1.35, wy + 1.35, 1.80, 4.20, glass_dark)
        # Suvorov Ave (-Y) end ground windows
        for wx in (-11.0, -6.6, -2.2, 2.0):
            _box_xy(mesh, wx - 1.25, wx + 1.25, -34.00, -33.80, 1.80, 4.20, glass_dark)

        # Signature grid of conical roof skylights over the Reading/Lending Hall (z = 11.28..11.88 m)
        # 3 columns (X) x 7 rows (Y) = 21 cylindrical skylights; 5 darkened/boarded for 1944 wartime state
        sk_segs = 10 if lod == 0 else 6
        idx = 0
        for sx in (-10.2, -5.0, 0.2):
            for sy in (-29.5, -23.8, -18.1, -12.4, -6.7, -1.0, 4.7):
                idx += 1
                curb_b = _circle_pts(1.05, 11.26, sk_segs, cx=sx, cy=sy)
                curb_t = _circle_pts(0.95, 11.72, sk_segs, cx=sx, cy=sy)
                _ring_strip(mesh, curb_b, curb_t, stucco_white, smooth=True)
                # Patch 5 skylights with dark timber boarding (1940-44 wartime roof repairs)
                damaged = idx in (3, 4, 10, 11, 17)
                _cap_disc(mesh, curb_t, skylight_boarded if damaged else skylight_glass, up=True)

    # 3. LOD0 fine window mullions, basement strip windows & roof coping
    if lod == 0:
        # Vertical window mullions along the Lecture Hall panoramic window (every 3.3 m)
        for my in (6.1, 9.4, 12.7, 16.0, 19.3, 22.6, 25.9, 29.2, 32.5):
            _box_xy(mesh, 14.02, 14.22, my - 0.09, my + 0.09, 1.82, 4.68, mullion_dark)
        # Mullions across clerestory strip
        for my in (-9.5, -5.8, -2.1, 1.6, 5.3, 9.0, 12.7, 16.4, 20.1, 23.8, 27.5, 31.2):
            _box_xy(mesh, 14.04, 14.21, my - 0.14, my + 0.14, 5.52, 6.48, stucco_white)
        # Portico entrance bronze/dark vertical door frames
        for my in (-8.5, -6.5, -4.5, -2.4):
            _box_xy(mesh, 17.24, 17.43, my - 0.07, my + 0.07, 0.85, 4.45, mullion_dark)
        # Basement strip windows along downhill -Y / +X plinth
        for my in (-30.5, -26.5, -22.5, -18.5):
            _box_xy(mesh, 4.45, 4.66, my - 1.2, my + 1.2, 0.20, 0.85, glass_dark)
        for my in (-14.5, -11.5):
            _box_xy(mesh, 13.95, 14.16, my - 1.0, my + 1.0, 0.25, 0.90, glass_dark)
        # Roof edge coping on portico
        _box_xy(mesh, 14.03, 17.36, -10.05, 4.91, 5.18, 5.32, parapet_cap)


export("vyborg-library", SIZE, build)
