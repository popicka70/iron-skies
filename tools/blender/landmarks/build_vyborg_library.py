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

Round 42 (wave 42A, model-only polish) keeps the exact relation/2144530 plan,
8.4212 deg heading, 11.55 m Reading Hall / 7.1 m Lecture Hall envelopes and
-2.2 m concrete plinth, and enriches the surface inside that frame: segmented
crisp coping stones with a parapet shadow reveal, a recessed vertical staircase
curtain wall with fine steel mullions, transoms and dark interior stair flights,
a recessed Lecture Hall panoramic ribbon with vertical mullion frames and sill,
rooftop parapet drains, skylight rims/glazing sleeves and courtyard granite
retaining kerbs. The stucco is a non-glaring warm off-white; the five wartime
darkened/boarded skylights stay and no modern signage is added.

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


def _coping(mesh, x0, x1, y0, y1, z0, z1, mat, step=1.55, out=0.11):
    """Segmented crisp coping stones along the four edges of a parapet."""
    if step <= 0:
        return
    def run(a, b, fixed, axis):
        t = a
        while t < b - 1e-3:
            u = min(t + step, b)
            if axis == "x":
                _box_xy(mesh, t, u, fixed - out, fixed + out, z0, z1, mat)
            else:
                _box_xy(mesh, fixed - out, fixed + out, t, u, z0, z1, mat)
            t = u
    # long edges (x runs)
    run(x0, x1, y0, "x")
    run(x0, x1, y1, "x")
    # short edges (y runs), inset to avoid double corners
    run(y0 + step, y1 - step, x0, "y")
    run(y0 + step, y1 - step, x1, "y")


def _reveal(mesh, x0, x1, y0, y1, z0, z1, mat, out=0.055):
    """Thin dark shadow band just below a projecting coping."""
    _box_xy(mesh, x0 - out, x0 + out, y0 - out, y0 + out, z0, z1, mat)
    _box_xy(mesh, x1 - out, x1 + out, y0 - out, y0 + out, z0, z1, mat)
    _box_xy(mesh, x0 - out, x1 + out, y0 - out, y0 + out, z0, z1, mat)
    _box_xy(mesh, x0 - out, x1 + out, y1 - out, y1 + out, z0, z1, mat)


def _window_grid(mesh, x0, x1, y0, y1, z0, z1, glass, frame, lod, *, axis="x",
                 step=1.15, transom=()):
    """Steel mullion/transom grid over an already-modelled glazing bay."""
    if axis == "x":
        yf = y1
        t = x0 + step
        while t < x1 - 0.05:
            _box_xy(mesh, t - 0.045, t + 0.045, yf - 0.03, yf + 0.075, z0, z1, frame)
            t += step
        for zt in transom:
            _box_xy(mesh, x0, x1, yf - 0.03, yf + 0.075, zt - 0.04, zt + 0.04, frame)
    else:
        xf = x1
        t = y0 + step
        while t < y1 - 0.05:
            _box_xy(mesh, xf - 0.03, xf + 0.075, t - 0.045, t + 0.045, z0, z1, frame)
            t += step
        for zt in transom:
            _box_xy(mesh, xf - 0.03, xf + 0.075, y0, y1, zt - 0.04, zt + 0.04, frame)


def build(mesh, lod):
    # Weathered warm Functionalist stucco & architectural finishes (linear PBR)
    stucco_white = material("aalto_white_stucco", (0.70, 0.69, 0.65), 0.86)
    stucco_panel = material("aalto_recess_panel", (0.63, 0.62, 0.585), 0.88)
    plinth_concrete = material("basement_concrete", (0.32, 0.32, 0.31), 0.90)
    slate_portico = material("portico_dark_slate", (0.19, 0.21, 0.23), 0.72)
    roof_tar = material("flat_roof_bitumen", (0.13, 0.13, 0.13), 0.90)
    parapet_cap = material("parapet_stone_cap", (0.55, 0.54, 0.51), 0.78)
    reveal_dark = material("parapet_shadow_reveal", (0.095, 0.10, 0.105), 0.92)
    glass_dark = material("window_glazing", (0.040, 0.055, 0.065), 0.14, metallic=0.25)
    mullion_dark = material("window_steel_mullion", (0.105, 0.11, 0.115), 0.46, metallic=0.40)
    stair_dark = material("interior_stair_flight", (0.075, 0.078, 0.082), 0.88)
    skylight_glass = material("skylight_dome_glass", (0.24, 0.30, 0.32), 0.20, metallic=0.18)
    skylight_boarded = material("skylight_wartime_patch", (0.17, 0.14, 0.10), 0.88)
    skylight_rim = material("skylight_metal_rim", (0.30, 0.31, 0.32), 0.42, metallic=0.55)
    bronze = material("entrance_bronze", (0.20, 0.145, 0.080), 0.52, metallic=0.55)
    granite = material("courtyard_granite", (0.34, 0.335, 0.325), 0.90)
    steps_stone = material("entrance_slate_steps", (0.22, 0.235, 0.25), 0.82)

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
        _reveal(mesh, -14.25, 4.60, -33.93, 8.05, 11.33, 11.48, reveal_dark)
        _coping(mesh, -14.25, 4.60, -33.93, 8.05, 11.55, 11.68, parapet_cap)
        # A recessed stucco panel field on the long west park face
        if lod == 0:
            _box_xy(mesh, -14.33, -14.20, -32.6, 6.8, 2.05, 2.30, stucco_panel)

    # B. West (-X) protruding stair/service bay (X = -17.34..-14.25, Y = -11.63..-4.21)
    _box_xy(mesh, -17.34, -14.25, -11.63, -4.21, BASE, 1.10, plinth_concrete)
    _box_xy(mesh, -17.34, -14.25, -11.63, -4.21, 1.10, 11.20, stucco_white)
    _box_xy(mesh, -17.24, -14.25, -11.53, -4.31, 11.20, 11.28, roof_tar)
    if lod <= 1:
        _box_xy(mesh, -17.34, -17.07, -11.63, -4.21, 11.20, 11.55, stucco_white)
        _box_xy(mesh, -17.07, -14.25, -11.63, -11.36, 11.20, 11.55, stucco_white)
        _box_xy(mesh, -17.07, -14.25, -4.48, -4.21, 11.20, 11.55, stucco_white)
        _coping(mesh, -17.34, -14.25, -11.63, -4.21, 11.55, 11.66, parapet_cap, step=1.4)

    # C. East (+X) 2-storey administration/lobby core (X = +4.60..+14.10, Y = -16.08..+8.05)
    _box_xy(mesh, 4.60, 14.10, -16.08, 8.05, BASE, 1.10, plinth_concrete)
    _box_xy(mesh, 4.60, 14.10, -16.08, 8.05, 1.10, 7.90, stucco_white)
    _box_xy(mesh, 4.60, 13.90, -15.88, 7.85, 7.90, 7.98, roof_tar)
    if lod <= 1:
        _box_xy(mesh, 13.80, 14.10, -16.08, 8.05, 7.90, 8.20, stucco_white)
        _box_xy(mesh, 4.60, 13.80, -16.08, -15.78, 7.90, 8.20, stucco_white)
        _reveal(mesh, 4.60, 14.10, -16.08, 8.05, 7.96, 8.10, reveal_dark, 0.045)
        _coping(mesh, 4.60, 14.10, -16.08, 8.05, 8.20, 8.32, parapet_cap, step=1.45, out=0.09)

    # D. Long NW (+Y) Lecture Hall / Newspaper wing (X = +2.28..+14.03, Y = +8.05..+33.92)
    _box_xy(mesh, 2.28, 14.03, 8.05, 33.92, BASE, 1.45, plinth_concrete)
    _box_xy(mesh, 2.28, 14.03, 8.05, 33.92, 1.45, 6.85, stucco_white)
    _box_xy(mesh, 2.48, 13.83, 8.05, 33.72, 6.85, 6.93, roof_tar)
    if lod <= 1:
        _box_xy(mesh, 13.75, 14.03, 8.05, 33.92, 6.85, 7.12, stucco_white)
        _box_xy(mesh, 2.28, 2.56, 8.05, 33.92, 6.85, 7.12, stucco_white)
        _box_xy(mesh, 2.56, 13.75, 33.64, 33.92, 6.85, 7.12, stucco_white)
        _reveal(mesh, 2.28, 14.03, 8.05, 33.92, 6.95, 7.07, reveal_dark, 0.045)
        _coping(mesh, 2.28, 14.03, 8.05, 33.92, 7.12, 7.24, parapet_cap, step=1.5, out=0.09)
        # Granite retaining kerb/ledge around the downhill plinth
        _box_xy(mesh, 2.10, 14.21, 7.88, 34.08, 0.58, 0.86, granite)

    # E. Projecting dark grey-slate Entrance Portico on +X park facade (X = +14.03..+17.34, Y = -10.03..+4.89)
    _box_xy(mesh, 14.03, 17.34, -10.03, 4.89, BASE, 5.20, slate_portico)
    _box_xy(mesh, 14.03, 17.24, -9.93, 4.80, 5.20, 5.28, roof_tar)
    if lod <= 1:
        _box_xy(mesh, 14.03, 17.38, -10.05, 4.91, 5.18, 5.34, parapet_cap)

    # 2. Architectural Glazing & Curtain Walls (LOD0 and LOD1)
    if lod <= 1:
        # Entrance portico recessed glass double doors (on +X face, left half Y = -8.6..-2.4)
        _box_xy(mesh, 17.18, 17.39, -8.55, -2.35, 0.85, 4.45, glass_dark)
        _box_xy(mesh, 17.28, 17.75, -8.85, -2.05, BASE, 0.85, plinth_concrete)
        # Recessed door frame and bronze leaf divisions
        _box_xy(mesh, 17.36, 17.45, -8.70, -2.20, 4.45, 4.62, slate_portico)
        _box_xy(mesh, 17.36, 17.45, -8.70, -8.55, 0.85, 4.62, slate_portico)
        _box_xy(mesh, 17.36, 17.45, -2.35, -2.20, 0.85, 4.62, slate_portico)
        for my in (-6.7, -4.8, -2.9):
            _box_xy(mesh, 17.39, 17.48, my - 0.06, my + 0.06, 0.90, 4.45, bronze)

        # Long Lecture Hall ground-floor panoramic window band along +X facade (Y = +6.0..+32.6)
        _box_xy(mesh, 13.94, 14.16, 6.00, 32.60, 1.85, 4.65, glass_dark)
        # Recessed ribbon frame: sill, head and piers
        _box_xy(mesh, 13.90, 14.22, 5.85, 32.75, 1.66, 1.87, stucco_panel)
        _box_xy(mesh, 13.90, 14.22, 5.85, 32.75, 4.63, 4.85, stucco_panel)
        for py in (5.95, 10.35, 14.75, 19.15, 23.55, 27.95, 32.35):
            _box_xy(mesh, 13.92, 14.23, py - 0.18, py + 0.18, 1.68, 4.82, stucco_white)
        # Upper clerestory ribbon above entrance & lecture hall along +X (Y = -9.6..+32.6)
        _box_xy(mesh, 13.96, 14.16, -9.60, 32.60, 5.55, 6.45, glass_dark)
        _box_xy(mesh, 13.91, 14.22, -9.75, 32.75, 5.40, 5.57, stucco_panel)
        _box_xy(mesh, 13.91, 14.22, -9.75, 32.75, 6.43, 6.60, stucco_panel)

        # Vertical gridded staircase curtain window at the step-back near Y = -15.9..-11.2, X = +14.0
        _box_xy(mesh, 13.96, 14.16, -15.20, -11.40, 1.50, 7.45, glass_dark)
        _box_xy(mesh, 13.93, 14.22, -15.35, -11.25, 1.36, 1.52, stucco_panel)
        _box_xy(mesh, 13.93, 14.22, -15.35, -11.25, 7.43, 7.60, stucco_panel)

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
                curb_b = _circle_pts(1.07, 11.24, sk_segs, cx=sx, cy=sy)
                curb_t = _circle_pts(0.97, 11.70, sk_segs, cx=sx, cy=sy)
                _ring_strip(mesh, curb_b, curb_t, stucco_white, smooth=True)
                # metal glazing rim and lower base sleeve
                _ring_strip(mesh, _circle_pts(1.00, 11.68, sk_segs, cx=sx, cy=sy),
                            _circle_pts(1.04, 11.72, sk_segs, cx=sx, cy=sy),
                            skylight_rim)
                _ring_strip(mesh, _circle_pts(1.09, 11.20, sk_segs, cx=sx, cy=sy),
                            _circle_pts(1.10, 11.28, sk_segs, cx=sx, cy=sy),
                            skylight_rim)
                # Patch 5 skylights with dark timber boarding (1940-44 wartime roof repairs)
                damaged = idx in (3, 4, 10, 11, 17)
                _cap_disc(mesh, curb_t, skylight_boarded if damaged else skylight_glass, up=True)

    # 3. LOD0 fine window mullions, basement strip windows & roof coping
    if lod == 0:
        # Fine steel mullions along the Lecture Hall panoramic window (every 1.05 m)
        _window_grid(mesh, 13.94, 14.16, 6.00, 32.60, 1.85, 4.65, glass_dark,
                     mullion_dark, lod, axis="x", step=1.05, transom=(3.25,))
        # Denser vertical frames on the clerestory strip
        t = -9.4
        while t < 32.5:
            _box_xy(mesh, 14.03, 14.20, t - 0.04, t + 0.04, 5.58, 6.42, stucco_white)
            t += 1.55
        _box_xy(mesh, 14.00, 14.21, -9.6, 32.6, 5.97, 6.03, stucco_white)
        # Portico entrance bronze/dark vertical door frames
        for my in (-8.5, -6.5, -4.5, -2.4):
            _box_xy(mesh, 17.39, 17.50, my - 0.07, my + 0.07, 0.85, 4.45, bronze)
        # Staircase curtain wall: steel mullions, transoms and dark interior flights
        for k in range(7):
            my = -15.05 + k * 0.62
            _box_xy(mesh, 14.17, 14.25, my - 0.045, my + 0.045, 1.55, 7.42, mullion_dark)
        for zt in (2.65, 3.75, 4.85, 5.95, 6.95):
            _box_xy(mesh, 14.17, 14.24, -15.2, -11.4, zt - 0.04, zt + 0.04, mullion_dark)
        # Two zig-zag stair flights reading through the dark glazing
        for (ya, za, yb, zb) in ((-14.9, 1.7, -13.3, 4.35), (-13.3, 4.35, -11.7, 7.05)):
            _box_xy(mesh, 14.19, 14.28, ya, yb, za, za + 0.22, stair_dark)
            _box_xy(mesh, 14.19, 14.28, yb - 0.5, yb + 0.1, zb - 0.18, zb + 0.18, stair_dark)
        # Basement strip windows along downhill -Y / +X plinth
        for my in (-30.5, -26.5, -22.5, -18.5):
            _box_xy(mesh, 4.45, 4.66, my - 1.2, my + 1.2, 0.20, 0.85, glass_dark)
        for my in (-14.5, -11.5):
            _box_xy(mesh, 13.95, 14.16, my - 1.0, my + 1.0, 0.25, 0.90, glass_dark)
        # Roof edge coping on portico
        _box_xy(mesh, 14.03, 17.38, -10.05, 4.91, 5.18, 5.34, parapet_cap)

        # Bronze-posted slate entrance canopy and granite/slate steps on +X
        _box_xy(mesh, 17.30, 18.95, -9.55, -1.35, 4.98, 5.24, slate_portico)
        _box_xy(mesh, 17.30, 18.99, -9.57, -1.33, 5.24, 5.31, parapet_cap)
        for py in (-8.85, -2.05):
            _box_xy(mesh, 18.55, 18.72, py - 0.085, py + 0.085, 0.0, 4.98, bronze)
            _box_xy(mesh, 18.47, 18.80, py - 0.17, py + 0.17, 0.0, 0.18, granite)
        for i, (xx, zz) in enumerate(((18.85, 0.0), (18.55, 0.0), (18.25, 0.0))):
            _box_xy(mesh, 17.22, xx, -9.10, -1.80, zz, zz + 0.28 + i * 0.25, steps_stone)

        # Rooftop parapet drains / scuppers and short downpipes on +X and -Y
        for py in (-14.0, -8.0, -2.0, 4.0):
            _box_xy(mesh, 14.10, 14.30, py - 0.16, py + 0.16, 7.55, 7.92, mullion_dark)
            _box_xy(mesh, 14.13, 14.19, py - 0.065, py + 0.065, 4.60, 7.58, mullion_dark)
        for px in (-11.5, -5.0, 1.5):
            _box_xy(mesh, px - 0.16, px + 0.16, -34.20, -33.86, 11.15, 11.52, mullion_dark)
            _box_xy(mesh, px - 0.065, px + 0.065, -34.16, -34.03, 6.60, 11.18, mullion_dark)

        # Courtyard granite retaining kerbs around the main hall and stair bay
        _box_xy(mesh, -14.40, 4.75, -34.08, -33.78, 0.58, 0.86, granite)
        _box_xy(mesh, -17.49, -17.19, -11.78, -4.06, 0.58, 0.86, granite)
        _box_xy(mesh, 4.45, 14.25, -16.23, -15.93, 0.58, 0.86, granite)


export("vyborg-library", SIZE, build)
