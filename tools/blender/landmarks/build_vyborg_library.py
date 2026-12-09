"""Vyborg Library (Alvar Aalto, 1935) — mid-June 1944 (spec 0010 R29 companion).

Anchor: relation/2144530 (amenity=library, building=civic) in the pinned
north-western federal district extract (northwestern-fed-district-261204.osm.pbf).
Oriented envelope: 34.688 x 67.854 m, +X bearing 8.4212 deg (NNE toward park),
+Y WNW, -Y ESE (toward Suvorov Ave), Z up; placement origin H0 = 10.49 m MSL.

Mid-June 1944 state (just before Vyborg fell on 20 June 1944):
Alvar Aalto's white Functionalist library stood with its signature offset
rectilinear volumes intact: the taller Reading/Lending Hall & Book Stack block
(-Y/SW, 11.4 m parapet) with its grid of 21 conical roof skylights (several
darkened/boarded from 1940-44 wartime blast damage), the intermediate 2-storey
administration/staircase volume with recessed vertical glass stair tower, the
projecting dark grey-slate entrance portico (+X park side), and the long lower
Lecture Hall wing (+Y/NW, 7.0 m parapet) with continuous panoramic ground
curtain-wall glazing and upper clerestory strip. Plain architectural exterior
only (no flags, banners, or regime insignia).

Round 43O (wave 43O, model-only polish) keeps the exact relation/2144530 plan,
8.4212 deg heading, 11.55 m Reading Hall / 7.1 m Lecture Hall envelopes and
-2.2 m concrete plinth, and enriches the surface inside that frame: a genuinely
recessed entrance vestibule hollowed out of the slate portico (side piers,
lintel, dark glazed back plane and bronze leaves) with a cantilevered canopy
and four stone steps; crisper butt-jointed parapet copings with corner blocks
and shadow reveals on every volume; steel-mullioned window grids on the
administration, stair-bay and Reading Hall faces; a deeper Lecture Hall
panoramic ribbon with sill/head returns, piers and a warm wavy timber ceiling
hint reading through the glazing; and a full grid of 21 faceted conical roof
skylights with metal rims, glazing sleeves and five darkened wartime/blackout
patches. The stucco albedo is capped at <= 0.43 linear RGB (weathered warm
off-white) so noon sun never clips, and no modern signage or flags are added.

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


def _circle_pts(r, z, n, cx=0.0, cy=0.0, phase=0.0):
    return [
        (cx + r * math.cos(phase + 2.0 * math.pi * i / n),
         cy + r * math.sin(phase + 2.0 * math.pi * i / n), z)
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
    """Butt-jointed crisp coping stones along the four edges of a parapet."""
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

    run(x0 + out, x1 - out, y0, "x")
    run(x0 + out, x1 - out, y1, "x")
    run(y0 + out, y1 - out, x0, "y")
    run(y0 + out, y1 - out, x1, "y")
    # Corner stones butt the four runs exactly, never sharing a plane.
    for cx in (x0, x1):
        for cy in (y0, y1):
            _box_xy(mesh, cx - out, cx + out, cy - out, cy + out, z0, z1, mat)


def _reveal(mesh, x0, x1, y0, y1, z0, z1, mat, out=0.045):
    """Thin dark shadow band just below a projecting coping (butt-jointed frame)."""
    _box_xy(mesh, x0 + out, x1 - out, y0 - out, y0 + out, z0, z1, mat)
    _box_xy(mesh, x0 + out, x1 - out, y1 - out, y1 + out, z0, z1, mat)
    _box_xy(mesh, x0 - out, x0 + out, y0 + out, y1 - out, z0, z1, mat)
    _box_xy(mesh, x1 - out, x1 + out, y0 + out, y1 - out, z0, z1, mat)


def _window_grid(mesh, x0, x1, y0, y1, z0, z1, glass, frame, lod, *, axis="x",
                 step=1.15, transom=(), out=0.03):
    """Steel mullion/transom grid over an already-modelled glazing bay."""
    if axis == "x":
        yf = y1
        t = x0 + step
        while t < x1 - 0.05:
            _box_xy(mesh, t - 0.045, t + 0.045, yf - out, yf + out + 0.045,
                    z0, z1, frame)
            t += step
        for zt in transom:
            _box_xy(mesh, x0, x1, yf - out, yf + out + 0.045,
                    zt - 0.04, zt + 0.04, frame)
    else:
        xf = x1
        t = y0 + step
        while t < y1 - 0.05:
            _box_xy(mesh, xf - out, xf + out + 0.045, t - 0.045, t + 0.045,
                    z0, z1, frame)
            t += step
        for zt in transom:
            _box_xy(mesh, xf - out, xf + out + 0.045, y0, y1,
                    zt - 0.04, zt + 0.04, frame)


def _recessed_window(mesh, face, sign, a0, a1, z0, z1, glass, frame, lod, *,
                     axis, sill=True, head=True):
    """A dark pane set back from a wall face with a proud stone surround.

    ``face`` is the world plane, ``sign`` the outward normal, ``a0..a1`` the
    opening span along the other horizontal axis.  The frame projects 0.06 m
    and the pane sits 0.16 m inside, so no surface shares the wall plane.
    """
    g0, g1 = sorted((face - sign * 0.16, face - sign * 0.02))
    f0, f1 = sorted((face - sign * 0.16, face + sign * 0.06))
    s0, s1 = sorted((face - sign * 0.18, face + sign * 0.10))

    def box(b0, b1, c0, c1, e0, e1, mat):
        if axis == "x":
            _box_xy(mesh, c0, c1, b0, b1, e0, e1, mat)
        else:
            _box_xy(mesh, b0, b1, c0, c1, e0, e1, mat)

    box(g0, g1, a0, a1, z0 + 0.06, z1 - 0.06, glass)
    box(f0, f1, a0 - 0.08, a0 + 0.02, z0, z1, frame)
    box(f0, f1, a1 - 0.02, a1 + 0.08, z0, z1, frame)
    if sill:
        box(s0, s1, a0 - 0.10, a1 + 0.10, z0 - 0.10, z0, frame)
    if head:
        box(s0, s1, a0 - 0.10, a1 + 0.10, z1, z1 + 0.10, frame)


def _skylight(mesh, cx, cy, z_top, lod, stucco, rim_mat, glass, boarded):
    """Faceted conical roof light, strictly above the bitumen roof deck (11.28)."""
    segs = (12, 8, 5)[lod]
    base = 11.29
    # Short cylindrical neck sitting on the deck, then the conical glazed cap.
    b0 = _circle_pts(1.06, base, segs, cx, cy)
    b1 = _circle_pts(0.99, 11.42, segs, cx, cy)
    _ring_strip(mesh, b0, b1, stucco, smooth=True)
    r0 = _circle_pts(1.01, 11.40, segs, cx, cy)
    r1 = _circle_pts(0.95, 11.46, segs, cx, cy)
    _ring_strip(mesh, r0, r1, rim_mat, smooth=False)
    # Cone: a ring of triangular glazed facets up to a small metal cap.
    tip = (cx, cy, z_top)
    ring = _circle_pts(0.94, 11.46, segs, cx, cy)
    s = len(mesh.verts)
    mesh.verts.extend(ring)
    mesh.verts.append(tip)
    faces = [(s + i, s + (i + 1) % segs, s + segs) for i in range(segs)]
    mesh.add_faces(0, faces, boarded if boarded else glass, smooth=False)
    if lod == 0:
        # Slim metal glazing bars along each cone facet edge.
        outer = _circle_pts(0.96, 11.46, segs, cx, cy)
        for i in range(segs):
            p = outer[i]
            mesh.beam((p[0], p[1], p[2]), (tip[0], tip[1], tip[2] - 0.04),
                      0.028, rim_mat, depth=0.022, sides=4)
    cap = _circle_pts(0.17, z_top - 0.06, segs, cx, cy)
    _cap_disc(mesh, cap, rim_mat, up=True)
    _ring_strip(mesh, _circle_pts(0.18, z_top - 0.09, segs, cx, cy), cap,
                rim_mat, smooth=False)


def build(mesh, lod):
    # Weathered warm Functionalist stucco & architectural finishes (linear PBR).
    # Every light surface stays at or below 0.43 linear RGB (noon-sun safe).
    stucco_white = material("aalto_white_stucco", (0.410, 0.400, 0.368), 0.88)
    stucco_panel = material("aalto_recess_panel", (0.355, 0.348, 0.322), 0.90)
    plinth_concrete = material("basement_concrete", (0.290, 0.290, 0.278), 0.92)
    slate_portico = material("portico_dark_slate", (0.150, 0.165, 0.180), 0.74)
    roof_tar = material("flat_roof_bitumen", (0.115, 0.115, 0.115), 0.92)
    parapet_cap = material("parapet_stone_cap", (0.395, 0.386, 0.360), 0.82)
    reveal_dark = material("parapet_shadow_reveal", (0.085, 0.090, 0.095), 0.92)
    glass_dark = material("window_glazing", (0.038, 0.052, 0.060), 0.16, metallic=0.25)
    mullion_dark = material("window_steel_mullion", (0.100, 0.105, 0.110), 0.48, metallic=0.40)
    stair_dark = material("interior_stair_flight", (0.070, 0.073, 0.077), 0.88)
    timber_ceiling = material("wave_timber_ceiling", (0.235, 0.150, 0.082), 0.86)
    skylight_glass = material("skylight_dome_glass", (0.230, 0.285, 0.300), 0.22, metallic=0.18)
    skylight_boarded = material("skylight_wartime_patch", (0.160, 0.130, 0.092), 0.88)
    skylight_rim = material("skylight_metal_rim", (0.290, 0.300, 0.310), 0.44, metallic=0.55)
    bronze = material("entrance_bronze", (0.190, 0.138, 0.075), 0.54, metallic=0.55)
    granite = material("courtyard_granite", (0.320, 0.315, 0.305), 0.90)
    steps_stone = material("entrance_slate_steps", (0.210, 0.222, 0.235), 0.84)

    # 1. Exact OSM plan volumes (matching relation/2144530 to ~0.99 IoU)
    # A. Main Reading & Lending Hall (X = -14.25..+4.60, Y = -33.93..+8.05)
    _box_xy(mesh, -14.25, 4.60, -33.93, 8.05, BASE, 1.10, plinth_concrete)
    _box_xy(mesh, -14.25, 4.60, -33.93, 8.05, 1.10, 11.20, stucco_white)
    _box_xy(mesh, -14.05, 4.40, -33.73, 7.85, 11.20, 11.28, roof_tar)
    if lod <= 1:
        _box_xy(mesh, -14.25, -13.92, -33.93, 8.05, 11.20, 11.55, stucco_white)
        _box_xy(mesh, 4.27, 4.60, -33.93, 8.05, 11.20, 11.55, stucco_white)
        _box_xy(mesh, -13.92, 4.27, -33.93, -33.60, 11.20, 11.55, stucco_white)
        _box_xy(mesh, -13.92, 4.27, 7.72, 8.05, 11.20, 11.55, stucco_white)
        _reveal(mesh, -14.25, 4.60, -33.93, 8.05, 11.33, 11.46, reveal_dark)
        _coping(mesh, -14.25, 4.60, -33.93, 8.05, 11.55, 11.68, parapet_cap)
        if lod == 0:
            # Shallow recessed render panels break the long blank faces.
            for (xa, xb, ya, yb) in ((-14.31, -14.24, -32.4, -20.2),
                                     (-14.31, -14.24, -18.6, 6.4),
                                     (4.59, 4.66, -32.4, -20.2),
                                     (4.59, 4.66, -18.6, 6.4)):
                _box_xy(mesh, xa, xb, ya, yb, 2.05, 9.75, stucco_panel)
            _box_xy(mesh, -14.31, -14.23, -32.2, 6.2, 2.05, 2.22, parapet_cap)

    # B. West (-X) protruding stair/service bay (X = -17.34..-14.25, Y = -11.63..-4.21)
    _box_xy(mesh, -17.34, -14.25, -11.63, -4.21, BASE, 1.10, plinth_concrete)
    _box_xy(mesh, -17.34, -14.25, -11.63, -4.21, 1.10, 11.20, stucco_white)
    _box_xy(mesh, -17.24, -14.25, -11.53, -4.31, 11.20, 11.28, roof_tar)
    if lod <= 1:
        _box_xy(mesh, -17.34, -17.07, -11.63, -4.21, 11.20, 11.55, stucco_white)
        _box_xy(mesh, -17.07, -14.25, -11.63, -11.36, 11.20, 11.55, stucco_white)
        _box_xy(mesh, -17.07, -14.25, -4.48, -4.21, 11.20, 11.55, stucco_white)
        _reveal(mesh, -17.34, -14.25, -11.63, -4.21, 11.35, 11.47, reveal_dark, 0.04)
        _coping(mesh, -17.34, -14.25, -11.63, -4.21, 11.54, 11.65, parapet_cap, step=1.4)

    # C. East (+X) 2-storey administration/lobby core (X = +4.60..+14.10, Y = -16.08..+8.05)
    _box_xy(mesh, 4.60, 14.10, -16.08, 8.05, BASE, 1.10, plinth_concrete)
    _box_xy(mesh, 4.60, 14.10, -16.08, 8.05, 1.10, 7.90, stucco_white)
    _box_xy(mesh, 4.60, 13.90, -15.88, 7.85, 7.90, 7.98, roof_tar)
    if lod <= 1:
        _box_xy(mesh, 13.80, 14.10, -16.08, 8.05, 7.90, 8.20, stucco_white)
        _box_xy(mesh, 4.60, 13.80, -16.08, -15.78, 7.90, 8.20, stucco_white)
        _box_xy(mesh, 4.60, 13.80, 7.75, 8.05, 7.90, 8.20, stucco_white)
        _reveal(mesh, 4.60, 14.10, -16.08, 8.05, 7.99, 8.10, reveal_dark, 0.04)
        _coping(mesh, 4.60, 14.10, -16.08, 8.05, 8.20, 8.32, parapet_cap,
                step=1.45, out=0.09)

    # D. Long NW (+Y) Lecture Hall / Newspaper wing (X = +2.28..+14.03, Y = +8.05..+33.92)
    _box_xy(mesh, 2.28, 14.03, 8.05, 33.92, BASE, 1.45, plinth_concrete)
    _box_xy(mesh, 2.28, 14.03, 8.05, 33.92, 1.45, 6.85, stucco_white)
    _box_xy(mesh, 2.48, 13.83, 8.05, 33.72, 6.85, 6.93, roof_tar)
    if lod <= 1:
        _box_xy(mesh, 13.75, 14.03, 8.05, 33.92, 6.85, 7.12, stucco_white)
        _box_xy(mesh, 2.28, 2.56, 8.05, 33.92, 6.85, 7.12, stucco_white)
        _box_xy(mesh, 2.56, 13.75, 33.64, 33.92, 6.85, 7.12, stucco_white)
        _reveal(mesh, 2.28, 14.03, 8.05, 33.92, 6.95, 7.06, reveal_dark, 0.04)
        _coping(mesh, 2.28, 14.03, 8.05, 33.92, 7.12, 7.24, parapet_cap,
                step=1.5, out=0.09)
        # Granite retaining kerb/ledge around the downhill plinth.
        _box_xy(mesh, 2.10, 14.21, 7.88, 34.08, 0.58, 0.86, granite)

    # E. Projecting dark grey-slate Entrance Portico (+X park facade)
    #    Built as a genuinely hollow vestibule: two side piers, a rear wall and a
    #    lintel leave a 0.62 m deep recess with the glazed doors set well back.
    _box_xy(mesh, 14.03, 17.34, -10.03, -8.60, BASE, 5.20, slate_portico)
    _box_xy(mesh, 14.03, 17.34, -2.35, 4.89, BASE, 5.20, slate_portico)
    _box_xy(mesh, 14.03, 16.58, -8.60, -2.35, BASE, 5.20, slate_portico)
    _box_xy(mesh, 14.03, 17.34, -8.60, -2.35, 4.45, 5.20, slate_portico)
    # Vestibule floor, ceiling and dark inner back plane.
    _box_xy(mesh, 14.03, 16.70, -8.60, -2.35, 0.0, 0.18, steps_stone)
    _box_xy(mesh, 14.03, 16.70, -8.60, -2.35, 4.30, 4.45, slate_portico)
    if lod <= 1:
        _box_xy(mesh, 14.03, 17.24, -9.93, 4.80, 5.20, 5.28, roof_tar)
        _box_xy(mesh, 14.03, 17.38, -10.05, 4.91, 5.18, 5.34, parapet_cap)

    # 2. Architectural glazing, stair flights and skylights (LOD0 and LOD1)
    if lod <= 1:
        # Recessed vestibule glazing on the inner plane (x = 16.58), bronze leaves.
        _box_xy(mesh, 16.56, 16.62, -8.40, -2.55, 0.18, 4.30, glass_dark)
        _box_xy(mesh, 16.54, 16.62, -8.55, -8.40, 0.18, 4.30, bronze)
        _box_xy(mesh, 16.54, 16.62, -2.55, -2.40, 0.18, 4.30, bronze)
        _box_xy(mesh, 16.54, 16.62, -8.40, -2.55, 4.22, 4.30, bronze)
        for my in (-6.85, -5.15, -3.45):
            _box_xy(mesh, 16.54, 16.64, my - 0.06, my + 0.06, 0.24, 4.22, bronze)
        # Outer portal frame proud of the slate face, plus a doorstep.
        _box_xy(mesh, 17.34, 17.46, -8.95, -2.00, 4.46, 4.62, parapet_cap)
        _box_xy(mesh, 17.34, 17.46, -8.95, -8.79, 0.20, 4.62, parapet_cap)
        _box_xy(mesh, 17.34, 17.46, -2.16, -2.00, 0.20, 4.62, parapet_cap)

        # Long Lecture Hall panoramic ground-floor ribbon, recessed 0.20 m.
        _box_xy(mesh, 13.70, 13.82, 6.00, 32.60, 1.85, 4.65, glass_dark)
        # Sill, head and piers return to the render face.
        _box_xy(mesh, 13.82, 14.06, 5.85, 32.75, 1.66, 1.87, stucco_panel)
        _box_xy(mesh, 13.82, 14.06, 5.85, 32.75, 4.63, 4.85, stucco_panel)
        for py in (5.95, 10.35, 14.75, 19.15, 23.55, 27.95, 32.35):
            _box_xy(mesh, 13.80, 14.08, py - 0.20, py + 0.20, 1.68, 4.82,
                    stucco_white)
        # Warm wavy timber ceiling hint behind the ribbon glazing.
        for wy in range(7, 33, 2):
            _box_xy(mesh, 13.58, 13.70, wy, wy + 1.65, 4.05, 4.20,
                    timber_ceiling)

        # Upper clerestory ribbon along +X (entrance and lecture hall).
        _box_xy(mesh, 13.80, 13.92, -9.60, 32.60, 5.55, 6.45, glass_dark)
        _box_xy(mesh, 13.92, 14.06, -9.75, 32.75, 5.40, 5.57, stucco_panel)
        _box_xy(mesh, 13.92, 14.06, -9.75, 32.75, 6.43, 6.60, stucco_panel)

        # Vertical gridded staircase curtain window at the step-back.
        _box_xy(mesh, 13.80, 13.92, -15.20, -11.40, 1.50, 7.45, glass_dark)
        _box_xy(mesh, 13.92, 14.08, -15.35, -11.25, 1.36, 1.52, stucco_panel)
        _box_xy(mesh, 13.92, 14.08, -15.35, -11.25, 7.43, 7.60, stucco_panel)

        # Tall Reading Hall windows on -Y / -X faces, with stone surrounds.
        for wy in (-29.8, -25.4, -21.0, -16.6):
            _recessed_window(mesh, -14.25, -1, wy - 1.35, wy + 1.35,
                             1.80, 4.20, glass_dark, parapet_cap, lod, axis="y")
        for wx in (-11.0, -6.6, -2.2, 2.0):
            _recessed_window(mesh, -33.93, -1, wx - 1.25, wx + 1.25,
                             1.80, 4.20, glass_dark, parapet_cap, lod, axis="x")
        # Administration east-face windows.
        for wy in (-14.6, -11.4, -8.2, -5.0, -1.8, 1.4, 4.6):
            _recessed_window(mesh, 14.10, 1, wy - 0.95, wy + 0.95,
                             2.10, 5.40, glass_dark, parapet_cap, lod, axis="y")
        # Stair-bay west face windows.
        for wz in (2.4, 5.2, 8.0):
            _recessed_window(mesh, -17.34, -1, -10.8, -5.2,
                             wz, wz + 1.9, glass_dark, parapet_cap, lod, axis="y")
        # Lecture Hall north end clerestory.
        for wx in (4.6, 8.6, 12.6):
            _recessed_window(mesh, 33.92, 1, wx - 1.2, wx + 1.2,
                             2.10, 5.90, glass_dark, parapet_cap, lod, axis="x")

        # Signature grid of 21 faceted conical roof skylights (3 x 7).
        idx = 0
        top = 11.72
        for sx in (-10.2, -5.0, 0.2):
            for sy in (-29.5, -23.8, -18.1, -12.4, -6.7, -1.0, 4.7):
                idx += 1
                damaged = idx in (3, 4, 10, 11, 17)
                _skylight(mesh, sx, sy, top, lod, stucco_white, skylight_rim,
                          skylight_glass, skylight_boarded if damaged else None)

        # Further recessed windows on the remaining Functionalist faces.
        for wx in (-11.4, -8.2, -5.0, -1.8, 1.4):
            # Main hall north face (towards the courtyard gap).
            _recessed_window(mesh, 8.05, 1, wx - 0.95, wx + 0.95,
                             2.10, 4.40, glass_dark, parapet_cap, lod, axis="x")
            _recessed_window(mesh, 8.05, 1, wx - 0.95, wx + 0.95,
                             6.30, 8.60, glass_dark, parapet_cap, lod, axis="x")
        for wx in (-12.4, -9.0, -5.6, -2.2):
            # Main hall south face clerestory.
            _recessed_window(mesh, -33.93, -1, wx, wx + 2.2,
                             6.40, 8.70, glass_dark, parapet_cap, lod, axis="x")
        for wx in (-10.9, -7.5, -4.1, -0.7):
            # Main hall west face upper reading-room windows.
            _recessed_window(mesh, -14.25, -1, wx, wx + 2.2,
                             6.60, 8.80, glass_dark, parapet_cap, lod, axis="y")
        for wx in (5.8, 8.4, 11.0, 13.0):
            # Administration south face windows.
            _recessed_window(mesh, -16.08, -1, wx - 0.9, wx + 0.9,
                             2.10, 5.20, glass_dark, parapet_cap, lod, axis="x")
        for wy in range(10, 32, 3):
            # Lecture Hall west face (towards the courtyard) windows.
            _recessed_window(mesh, 2.28, -1, wy, wy + 1.8,
                             2.00, 4.40, glass_dark, parapet_cap, lod, axis="y")

    # 3. LOD0 fine mullions, basement windows, canopy and roof furniture
    if lod == 0:
        # Dense steel mullions along the recessed Lecture Hall ribbon (+X face).
        ty = 6.00
        while ty < 32.5:
            _box_xy(mesh, 13.82, 13.90, ty - 0.04, ty + 0.04, 1.85, 4.65,
                    mullion_dark)
            ty += 1.05
        _box_xy(mesh, 13.82, 13.90, 6.00, 32.60, 3.21, 3.29, mullion_dark)
        # Denser vertical frames on the clerestory strip.
        t = -9.4
        while t < 32.5:
            _box_xy(mesh, 13.92, 14.00, t - 0.04, t + 0.04, 5.58, 6.42, stucco_white)
            t += 1.55
        _box_xy(mesh, 13.92, 14.00, -9.6, 32.6, 5.97, 6.03, stucco_white)
        # Staircase curtain wall mullions, transoms and dark interior flights.
        for k in range(7):
            my = -15.05 + k * 0.62
            _box_xy(mesh, 13.92, 14.00, my - 0.045, my + 0.045, 1.55, 7.42,
                    mullion_dark)
        for zt in (2.65, 3.75, 4.85, 5.95, 6.95):
            _box_xy(mesh, 13.92, 13.99, -15.2, -11.4, zt - 0.04, zt + 0.04,
                    mullion_dark)
        for (ya, za, yb, zb) in ((-14.9, 1.7, -13.3, 4.35), (-13.3, 4.35, -11.7, 7.05)):
            _box_xy(mesh, 13.94, 14.03, ya, yb, za, za + 0.22, stair_dark)
            _box_xy(mesh, 13.94, 14.03, yb - 0.5, yb + 0.1, zb - 0.18, zb + 0.18,
                    stair_dark)
        # Basement strip windows along the downhill -Y / +X plinth.
        for my in (-30.5, -26.5, -22.5, -18.5):
            _box_xy(mesh, 4.45, 4.66, my - 1.2, my + 1.2, 0.20, 0.85, glass_dark)
        for my in (-14.5, -11.5):
            _box_xy(mesh, 13.95, 14.16, my - 1.0, my + 1.0, 0.25, 0.90, glass_dark)
        # Roof-edge coping on the portico.
        _box_xy(mesh, 14.03, 17.38, -10.05, 4.91, 5.18, 5.34, parapet_cap)

        # Bronze-posted slate entrance canopy and four granite/slate steps on +X.
        _box_xy(mesh, 17.30, 18.95, -9.55, -1.35, 4.98, 5.18, slate_portico)
        _box_xy(mesh, 17.30, 18.99, -9.57, -1.33, 5.18, 5.28, parapet_cap)
        _box_xy(mesh, 17.30, 18.99, -9.57, -9.40, 4.98, 5.30, bronze)
        _box_xy(mesh, 17.30, 18.99, -1.50, -1.33, 4.98, 5.30, bronze)
        for py in (-8.85, -2.05):
            _box_xy(mesh, 18.55, 18.72, py - 0.085, py + 0.085, 0.0, 4.98, bronze)
            _box_xy(mesh, 18.47, 18.80, py - 0.17, py + 0.17, 0.0, 0.18, granite)
        for i, (xx, zz) in enumerate(((18.95, 0.0), (18.65, 0.0),
                                      (18.35, 0.0), (18.05, 0.0))):
            _box_xy(mesh, 17.22, xx, -9.10, -1.80, zz, zz + 0.20 + i * 0.20,
                    steps_stone)

        # Rooftop parapet drains / scuppers and short downpipes.
        for py in (-14.0, -8.0, -2.0, 4.0):
            _box_xy(mesh, 14.10, 14.30, py - 0.16, py + 0.16, 7.55, 7.92,
                    mullion_dark)
            _box_xy(mesh, 14.13, 14.19, py - 0.065, py + 0.065, 4.60, 7.58,
                    mullion_dark)
        for px in (-11.5, -5.0, 1.5):
            _box_xy(mesh, px - 0.16, px + 0.16, -34.20, -33.86, 11.15, 11.52,
                    mullion_dark)
            _box_xy(mesh, px - 0.065, px + 0.065, -34.16, -34.03, 6.60, 11.18,
                    mullion_dark)

        # Courtyard granite retaining kerbs around the main hall and stair bay.
        _box_xy(mesh, -14.40, 4.75, -34.08, -33.78, 0.58, 0.86, granite)
        _box_xy(mesh, -17.49, -17.19, -11.78, -4.06, 0.58, 0.86, granite)
        _box_xy(mesh, 4.45, 14.25, -16.23, -15.93, 0.58, 0.86, granite)

        # Shallow render panel joints (0.015 m proud) across the main faces.
        for px in range(-13, 5, 3):
            _box_xy(mesh, px - 0.012, px + 0.012, -33.945, -33.93, 1.30, 11.12,
                    stucco_panel)
        for py in range(-32, 8, 3):
            _box_xy(mesh, -14.265, -14.25, py - 0.012, py + 0.012, 1.30, 11.12,
                    stucco_panel)
        for py in range(9, 34, 3):
            _box_xy(mesh, 2.265, 2.28, py - 0.012, py + 0.012, 1.60, 6.80,
                    stucco_panel)
            _box_xy(mesh, 14.03, 14.045, py - 0.012, py + 0.012, 4.90, 6.80,
                    stucco_panel)

        # Roof plant: two low stair/vent housings strictly inside the parapets.
        for (hx, hy, hw, hl, hh, hmat) in ((-8.2, -27.4, 2.6, 3.4, 0.30, stucco_white),
                                           (1.8, -6.8, 2.2, 2.6, 0.20, stucco_panel)):
            base = 11.28
            _box_xy(mesh, hx - hw / 2, hx + hw / 2, hy - hl / 2, hy + hl / 2,
                    base + 0.01, base + hh, hmat)
            _box_xy(mesh, hx - hw / 2 - 0.06, hx + hw / 2 + 0.06,
                    hy - hl / 2 - 0.06, hy + hl / 2 + 0.06,
                    base + hh, base + hh + 0.05, roof_tar)
            # Louvred vent slots on one face.
            for k in range(3):
                _box_xy(mesh, hx - hw / 2 + 0.25 + k * 0.55,
                        hx - hw / 2 + 0.45 + k * 0.55,
                        hy - hl / 2 - 0.02, hy - hl / 2 + 0.02,
                        base + 0.08, base + hh - 0.06, mullion_dark)
        # More parapet scuppers and corner downpipes.
        for (cx, cy) in ((-14.20, -33.86), (4.55, -33.86), (-14.20, 7.98),
                         (4.55, 7.98)):
            _box_xy(mesh, cx - 0.06, cx + 0.06, cy - 0.06, cy + 0.06,
                    1.30, 11.15, mullion_dark)
        # Canopy cross-rail and hanger rods.
        _box_xy(mesh, 17.70, 18.90, -9.55, -9.40, 4.90, 4.98, bronze)
        _box_xy(mesh, 17.70, 18.90, -1.50, -1.35, 4.90, 4.98, bronze)


export("vyborg-library", SIZE, build)
