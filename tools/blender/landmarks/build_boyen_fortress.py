"""Author Boyen Fortress (Twierdza Boyen), Gizycko (mid-June 1944 intact state).

Wave 43G (model-only): inside the unchanged OSM Carnot-wall ring way/175612582,
the baked 25 m geodetic seating, single-contact origin and 662.97 x 627.332 m
frame the six-bastion star fortress gains loopholed brick Carnot walls with
shallow buttresses, bastion watchrooms and moat caponiers with artillery
embrasures, a raised turf parapet with traverses on the terreplein, two arched
brick gatehouses (the mapped Gizycko gate and an estimated Ketrzyn gate on the
south-west curtain), and the 18 interior barracks/arsenal/granaries/halls/
shelters with multi-pane windows, pale stone lintels and sills, brick cornices,
chimneys and pitched clay-tile roofs. All masonry is seated on the baked
terrain grid so nothing floats.
"""

from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import concave_cap
from landmark_mesh import Mesh, export, material

GRID_MIN = -350
GRID_STEP = 25
BOYEN_GRID = [[14.7, 14.53, 14.94, 15.96, 16.75, 16.77, 16.79, 16.81, 16.83, 16.72, 16.54, 16.29, 15.96, 15.52, 14.73, 13.93, 13.36, 12.81, 13.27, 14.18, 14.5, 14.1, 13.21, 10.41, 7.58, 6.54, 5.6, 3.82, 1.65], [14.53, 14.47, 15.01, 16.26, 17.27, 17.29, 17.31, 17.33, 17.36, 17.09, 16.68, 16.25, 15.81, 15.26, 14.36, 13.45, 12.91, 12.37, 13.0, 14.18, 14.63, 14.11, 13.17, 10.18, 7.22, 6.33, 5.66, 4.11, 2.11], [15.4, 15.47, 15.86, 16.66, 17.23, 16.97, 16.68, 16.53, 16.39, 16.08, 15.69, 15.36, 15.11, 14.78, 13.87, 12.96, 12.1, 11.21, 11.43, 12.26, 12.56, 12.04, 11.25, 8.72, 6.23, 5.71, 5.51, 4.41, 2.75], [17.23, 17.3, 17.31, 17.18, 16.93, 16.32, 15.69, 15.39, 15.13, 14.86, 14.59, 14.41, 14.39, 14.29, 13.38, 12.47, 11.31, 10.08, 9.88, 10.37, 10.49, 9.97, 9.3, 7.23, 5.2, 5.06, 5.32, 4.67, 3.37], [19.05, 19.13, 18.83, 17.77, 16.66, 15.71, 14.72, 14.25, 13.88, 13.63, 13.47, 13.44, 13.65, 13.8, 12.89, 11.99, 10.55, 8.97, 8.36, 8.5, 8.42, 7.89, 7.31, 5.71, 4.14, 4.38, 5.1, 4.91, 3.95], [20.88, 20.95, 20.42, 18.44, 16.42, 15.12, 13.79, 13.13, 12.65, 12.46, 12.48, 12.6, 12.93, 13.16, 12.14, 11.09, 9.44, 7.63, 6.78, 6.81, 6.74, 6.37, 6.0, 4.84, 3.71, 3.94, 4.57, 4.55, 3.91], [22.95, 22.78, 21.95, 19.32, 16.65, 15.44, 14.23, 13.61, 13.19, 12.99, 13.01, 12.91, 12.43, 11.88, 10.52, 9.13, 7.5, 5.81, 5.06, 5.32, 5.5, 5.36, 5.23, 4.44, 3.66, 3.67, 3.95, 3.95, 3.66], [25.14, 24.62, 23.49, 20.28, 17.02, 15.86, 14.76, 14.15, 13.73, 13.51, 13.53, 13.29, 11.99, 10.64, 8.94, 7.2, 5.56, 3.98, 3.32, 3.81, 4.24, 4.33, 4.44, 4.01, 3.58, 3.42, 3.36, 3.32, 3.38], [27.36, 26.5, 25.07, 21.29, 17.45, 16.27, 15.29, 14.69, 14.27, 14.03, 14.05, 13.72, 11.62, 9.45, 7.38, 5.29, 3.6, 2.14, 1.56, 2.29, 2.97, 3.29, 3.63, 3.56, 3.47, 3.19, 2.79, 2.67, 3.07], [29.61, 28.4, 26.7, 22.34, 17.89, 16.6, 15.72, 15.1, 14.6, 14.2, 13.92, 13.27, 10.62, 7.99, 5.77, 3.64, 2.12, 1.0, 0.6, 1.4, 2.18, 2.76, 3.36, 3.82, 4.3, 4.44, 4.35, 4.5, 5.02], [28.19, 26.88, 25.26, 20.98, 16.72, 15.72, 15.31, 14.72, 13.99, 13.1, 11.9, 10.53, 8.22, 5.94, 4.06, 2.27, 1.13, 0.46, 0.27, 0.96, 1.65, 2.46, 3.29, 4.28, 5.33, 5.94, 6.21, 6.57, 7.09], [26.19, 25.0, 23.61, 19.57, 15.54, 14.81, 14.86, 14.36, 13.4, 12.08, 9.95, 7.76, 5.8, 3.87, 2.31, 0.87, 0.1, -0.1, -0.06, 0.52, 1.1, 2.15, 3.21, 4.69, 6.32, 7.42, 8.04, 8.64, 9.17], [24.17, 23.1, 21.95, 18.13, 14.33, 13.86, 14.37, 14.01, 12.82, 11.13, 8.07, 4.97, 3.35, 1.76, 0.54, -0.55, -0.96, -0.7, -0.37, 0.09, 0.54, 1.81, 3.11, 5.06, 7.27, 8.88, 9.8, 10.65, 11.13], [22.12, 21.17, 20.27, 16.82, 13.43, 13.24, 14.18, 14.06, 12.8, 11.03, 7.52, 4.01, 2.5, 1.01, -0.14, -1.17, -1.56, -1.21, -0.76, 0.12, 1.04, 2.48, 3.94, 5.74, 7.66, 9.31, 10.7, 11.91, 12.28], [19.16, 18.91, 18.7, 16.27, 13.8, 13.8, 14.86, 14.94, 13.8, 12.21, 8.7, 5.2, 3.28, 1.44, 0.0, -1.26, -1.88, -1.65, -1.21, 0.24, 1.74, 3.31, 4.89, 6.48, 8.05, 9.71, 11.56, 13.19, 13.44], [16.15, 16.59, 17.08, 15.65, 14.1, 14.36, 15.54, 15.82, 14.79, 13.39, 9.89, 6.38, 4.08, 1.89, 0.16, -1.33, -2.2, -2.08, -1.71, 0.32, 2.4, 4.14, 5.84, 7.25, 8.47, 10.07, 12.39, 14.47, 14.61], [13.09, 14.22, 15.41, 14.95, 14.33, 14.91, 16.2, 16.68, 15.77, 14.58, 11.07, 7.56, 4.91, 2.38, 0.34, -1.38, -2.5, -2.5, -2.26, 0.35, 3.01, 4.98, 6.82, 8.12, 9.02, 10.46, 12.98, 15.24, 15.11], [10.81, 12.54, 14.24, 14.56, 14.61, 15.4, 16.7, 17.35, 16.72, 15.95, 13.14, 10.43, 7.89, 5.38, 3.37, 1.75, 0.59, 0.43, 0.41, 2.98, 5.52, 7.24, 8.74, 9.72, 10.28, 11.17, 12.88, 14.44, 13.97], [11.77, 13.16, 14.51, 14.91, 15.08, 15.81, 16.99, 17.77, 17.6, 17.41, 15.76, 14.2, 11.91, 9.4, 7.36, 5.73, 4.42, 3.92, 3.45, 5.78, 8.1, 9.54, 10.69, 11.36, 11.56, 11.94, 12.84, 13.68, 12.85], [12.76, 13.8, 14.8, 15.25, 15.54, 16.23, 17.29, 18.15, 18.45, 18.78, 18.29, 17.88, 15.93, 13.42, 11.34, 9.72, 8.28, 7.43, 6.56, 8.6, 10.69, 11.85, 12.66, 13.01, 12.88, 12.78, 12.87, 12.89, 11.76], [13.75, 14.46, 15.12, 15.59, 15.99, 16.66, 17.61, 18.5, 19.26, 20.05, 20.72, 21.48, 19.95, 17.44, 15.33, 13.7, 12.17, 10.92, 9.67, 11.36, 13.24, 14.18, 14.68, 14.75, 14.24, 13.71, 13.21, 12.7, 11.45], [14.95, 15.55, 16.12, 16.72, 17.37, 17.97, 18.44, 18.88, 19.47, 20.02, 20.78, 21.55, 20.47, 18.51, 16.85, 15.57, 14.32, 13.07, 11.81, 13.48, 15.48, 16.44, 16.83, 16.68, 15.71, 14.74, 14.02, 13.27, 12.03], [16.48, 17.21, 17.88, 18.68, 19.56, 19.98, 19.64, 19.32, 19.44, 19.53, 20.12, 20.78, 20.27, 19.12, 18.12, 17.3, 16.46, 15.21, 13.96, 15.6, 17.71, 18.7, 18.98, 18.65, 17.21, 15.79, 14.83, 13.86, 12.6], [18.02, 18.85, 19.64, 20.62, 21.72, 22.06, 20.92, 19.79, 19.45, 19.08, 19.48, 20.01, 20.01, 19.67, 19.35, 18.99, 18.6, 17.35, 16.1, 17.71, 19.93, 20.98, 21.14, 20.65, 18.75, 16.86, 15.67, 14.47, 13.17], [19.56, 20.48, 21.39, 22.54, 23.88, 24.21, 22.25, 20.3, 19.5, 18.66, 18.84, 19.26, 19.68, 20.11, 20.4, 20.38, 20.3, 19.07, 17.89, 19.1, 20.86, 21.51, 21.22, 20.41, 18.34, 16.34, 15.05, 13.79, 12.49], [19.59, 20.42, 21.34, 22.65, 24.36, 25.05, 22.94, 20.85, 19.99, 19.12, 19.1, 19.34, 19.55, 19.74, 19.87, 19.85, 19.83, 19.18, 18.57, 18.77, 19.14, 18.93, 18.19, 17.23, 15.74, 14.3, 13.24, 12.21, 11.05], [18.38, 19.17, 20.19, 21.82, 24.11, 25.42, 23.42, 21.43, 20.54, 19.68, 19.45, 19.45, 19.43, 19.4, 19.35, 19.33, 19.31, 19.24, 19.21, 18.55, 17.54, 16.4, 15.19, 14.0, 13.09, 12.23, 11.41, 10.6, 9.61], [17.2, 17.9, 19.04, 20.95, 23.82, 25.79, 23.9, 22.03, 21.1, 20.23, 19.81, 19.58, 19.33, 19.06, 18.83, 18.81, 18.79, 19.25, 19.8, 18.44, 16.03, 13.9, 12.22, 10.73, 10.4, 10.12, 9.56, 8.99, 8.16], [16.06, 16.63, 17.89, 20.03, 23.48, 26.14, 24.37, 22.61, 21.59, 20.67, 20.07, 19.64, 19.2, 18.69, 18.22, 18.01, 17.76, 18.13, 18.52, 16.68, 13.59, 11.04, 9.34, 7.88, 8.01, 8.16, 8.1, 8.04, 7.65]]

# Pinned OSM Carnot wall polygon way/175612582 (CCW in model frame, metres).
STAR_RING = [(265.79, 123.79), (271.14, 220.85), (184.53, 218.17), (184.41, 233.67), (182.65, 239.77), (178.1, 242.35), (173.38, 241.72), (158.13, 234.43), (121.67, 313.67), (53.69, 260.65), (44.3, 275.23), (40.78, 278.33), (36.28, 279.89), (31.61, 278.09), (18.61, 259.1), (-51.83, 301.05), (-121.29, 167.3), (-104.88, 139.91), (-133.06, 106.98), (-132.19, 103.42), (-138.78, 96.1), (-143.7, 88.61), (-148.51, 88.44), (-177.27, 54.55), (-205.84, 68.3), (-331.49, -18.45), (-248.09, -106.65), (-216.48, -104.3), (-199.45, -143.08), (-186.79, -170.91), (-207.94, -191.01), (-194.02, -313.67), (-70.51, -283.07), (-63.43, -264.55), (-53.23, -264.6), (-50.14, -255.67), (-42.68, -256.21), (-38.94, -263.65), (29.7, -262.21), (38.52, -282.73), (48.57, -284.64), (201.91, -313.67), (209.52, -259.66), (217.79, -196.84), (194.8, -174.46), (210.36, -138.3), (209.01, -135.25), (209.96, -132.89), (210.75, -130.92), (214.47, -129.14), (216.25, -124.96), (231.38, -87.91), (261.57, -90.76), (328.08, -1.97), (331.49, 2.57), (279.26, 78.61), (277.17, 81.64), (272.62, 96.88), (271.28, 96.45), (269.34, 102.86), (267.72, 109.0), (269.39, 109.58)]

# Six sharp bastion apices (indices in STAR_RING) -> corner guardhouses (Narozniki).
BASTION_TIPS = (8, 15, 25, 31, 41, 54)
# Six curtain inflection notches -> arched brick caponiers (Kaponiery).
CAPONIER_IDX = (4, 12, 20, 35, 47, 58)

# All 18 pinned OSM interior buildings (barracks, arsenal, granaries, workshops, casemates, gate).
BUILDINGS = [('way/244325967', 'barracks', [(273.6, 2.52), (248.97, 40.76), (238.56, 56.92), (219.89, 44.93), (254.93, -9.48)]), ('way/244325978', 'arsenal', [(-27.76, -44.31), (-23.82, -28.36), (-102.94, -8.62), (-106.89, -24.58)]), ('way/244325966', 'barracks', [(115.47, 224.37), (92.78, 230.21), (76.97, 168.19), (99.68, 162.36)]), ('way/244325973', 'barracks', [(-160.1, -43.78), (-158.06, -21.42), (-194.82, -17.99), (-194.47, -14.1), (-200.95, -13.49), (-201.37, -18.08), (-246.06, -13.9), (-247.79, -32.76), (-245.27, -32.99), (-245.53, -35.79)]), ('way/601390594', 'shelter', [(-5.33, -132.75), (-5.16, -144.41), (-18.57, -144.57), (-18.72, -133.56), (-33.3, -133.76), (-32.88, -162.22), (-17.14, -162.02), (-17.29, -151.33), (-5.12, -151.18), (-4.96, -162.1), (10.31, -161.91), (9.87, -132.57)]), ('way/601390597', 'shelter', [(156.38, -259.25), (159.43, -266.91), (171.99, -260.31), (179.92, -251.22), (183.41, -244.08), (184.82, -234.47), (183.84, -227.49), (179.5, -218.16), (174.13, -212.13), (169.12, -217.66), (173.71, -223.79), (174.73, -227.78), (175.94, -232.08), (175.85, -235.99), (174.75, -242.3), (171.75, -247.57), (169.2, -250.87), (165.05, -254.28)]), ('way/601390578', 'shelter', [(-64.57, -236.28), (-63.85, -249.87), (-53.19, -249.34), (32.76, -245.0), (36.57, -244.8), (35.85, -231.21), (24.63, -231.78), (-51.12, -235.6)]), ('way/601390592', 'shelter', [(-37.92, -211.82), (-37.27, -228.08), (17.12, -226.03), (16.47, -209.76)]), ('way/601390593', 'shelter', [(29.7, -262.21), (38.52, -282.73), (48.57, -284.64), (47.16, -274.1), (40.0, -259.21)]), ('way/244325970', 'hall', [(-20.17, 50.91), (-34.59, 54.52), (-45.97, 8.62), (-31.54, 5.01)]), ('way/244325968', 'hall', [(1.63, 69.94), (25.27, 63.77), (28.44, 76.03), (4.8, 82.2)]), ('way/244325972', 'hall', [(-66.33, 13.58), (-55.15, 56.9), (-63.58, 59.1), (-74.76, 15.77)]), ('way/244325975', 'granary', [(115.03, -56.2), (123.84, -61.99), (136.73, -42.38), (127.92, -36.58)]), ('way/256784580', 'hall', [(-37.18, 69.28), (-43.73, 76.88), (-56.29, 66.04), (-49.74, 58.45)]), ('way/692610138', 'granary', [(137.18, -78.81), (122.53, -72.74), (114.94, -91.11), (129.59, -97.19)]), ('way/692610142', 'gate', [(286.79, 114.88), (282.11, 113.91), (269.39, 109.58), (267.72, 109.0), (269.34, 102.86), (271.28, 96.45), (272.62, 96.88), (276.97, 98.27), (288.75, 101.7), (291.07, 103.28), (291.73, 104.7), (292.5, 106.02), (292.98, 108.07), (292.73, 110.04), (292.15, 111.5), (290.56, 113.21), (289.04, 114.19)]), ('way/244325979', 'hall', [(-163.68, -10.95), (-117.72, 18.58), (-124.69, 29.41), (-127.5, 27.6), (-129.28, 30.37), (-172.44, 2.63)]), ('way/1175287866', 'hall', [(28.79, -156.09), (34.38, -138.1), (27.17, -135.83), (21.64, -153.88)])]




def _terr(x: float, y: float) -> float:
    """Bilinear terrain elevation relative to fortress centre (origin_h = 121.56 m)."""
    n = len(BOYEN_GRID) - 1
    fx = max(0.0, min(float(n) - 1e-4, (x - GRID_MIN) / GRID_STEP))
    fy = max(0.0, min(float(n) - 1e-4, (y - GRID_MIN) / GRID_STEP))
    ix, iy = int(fx), int(fy)
    tx, ty = fx - ix, fy - iy
    g = BOYEN_GRID
    h00 = g[iy][ix]
    h10 = g[iy][ix + 1]
    h01 = g[iy + 1][ix]
    h11 = g[iy + 1][ix + 1]
    return (h00 * (1.0 - tx) + h10 * tx) * (1.0 - ty) + (h01 * (1.0 - tx) + h11 * tx) * ty


def _inward_offsets(ring: list[tuple[float, float]]) -> list[tuple[float, float, float]]:
    """Return clamped inward unit miter (mx, my, scale) at each CCW ring vertex."""
    n = len(ring)
    out: list[tuple[float, float, float]] = []
    for i in range(n):
        x0, y0 = ring[(i - 1) % n]
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        dx0, dy0 = x1 - x0, y1 - y0
        dx1, dy1 = x2 - x1, y2 - y1
        l0 = math.hypot(dx0, dy0) or 1.0
        l1 = math.hypot(dx1, dy1) or 1.0
        n0x, n0y = -dy0 / l0, dx0 / l0
        n1x, n1y = -dy1 / l1, dx1 / l1
        mx, my = n0x + n1x, n0y + n1y
        ml = math.hypot(mx, my)
        if ml < 1e-4:
            out.append((n1x, n1y, 1.0))
        else:
            mx, my = mx / ml, my / ml
            dot = max(0.45, mx * n1x + my * n1y)
            out.append((mx, my, min(2.2, 1.0 / dot)))
    return out


def _offset_pt(ring, miters, i: int, dist: float) -> tuple[float, float]:
    x, y = ring[i]
    mx, my, sc = miters[i]
    return x + mx * sc * dist, y + my * sc * dist


def _strip_quad(m: Mesh, pts_a, pts_b, mat) -> None:
    n = len(pts_a)
    for i in range(n):
        j = (i + 1) % n
        m.add([pts_a[i], pts_a[j], pts_b[j], pts_b[i]], [(0, 1, 2, 3)], mat)


def _extrude_wall_loop(m: Mesh, outer, inner, z_lo, z_hi, mat) -> None:
    n = len(outer)
    for i in range(n):
        j = (i + 1) % n
        lo = [(outer[i][0], outer[i][1], z_lo[i]),
              (outer[j][0], outer[j][1], z_lo[j]),
              (inner[j][0], inner[j][1], z_lo[j]),
              (inner[i][0], inner[i][1], z_lo[i])]
        hi = [(outer[i][0], outer[i][1], z_hi[i]),
              (outer[j][0], outer[j][1], z_hi[j]),
              (inner[j][0], inner[j][1], z_hi[j]),
              (inner[i][0], inner[i][1], z_hi[i])]
        m.prism(lo, hi, mat)


def _ring_ccw(ring) -> bool:
    area = 0.0
    for i in range(len(ring)):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % len(ring)]
        area += x0 * y1 - x1 * y0
    return area > 0


def _edge_outward(p0, p1, ccw):
    ux, uy = p1[0] - p0[0], p1[1] - p0[1]
    ll = math.hypot(ux, uy) or 1.0
    ux, uy = ux / ll, uy / ll
    if ccw:
        return ux, uy, uy, -ux
    return ux, uy, -uy, ux


def _oriented_box(m, cx, cy, ux, uy, ox, oy, z0, h, width, depth, mat):
    """Box with `width` along the edge tangent and `depth` along the outward normal."""
    def ring(z):
        return [(cx + ux * a * width / 2 + ox * b * depth / 2,
                 cy + uy * a * width / 2 + oy * b * depth / 2, z)
                for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.prism(ring(z0), ring(z0 + h), mat)


def _flat_quad(m, px, py, ux, uy, ox, oy, z0, z1, w, mat, off=0.06):
    """Outward-facing applied plate (normal = outward) at an offset off."""
    ax = px + ox * off
    ay = py + oy * off
    hw = w / 2
    m.add([(ax - ux * hw, ay - uy * hw, z0),
           (ax - ux * hw, ay - uy * hw, z1),
           (ax + ux * hw, ay + uy * hw, z1),
           (ax + ux * hw, ay + uy * hw, z0)],
          [(0, 1, 2, 3)], mat)


def _wall_embrasures(m, outer_ring, ccw, terrains, levels, sill, dark, trim):
    """Loopholes distributed along the Carnot wall's outer face."""
    n = len(outer_ring)
    for i in range(n):
        j = (i + 1) % n
        p0, p1 = outer_ring[i], outer_ring[j]
        ux, uy, ox, oy = _edge_outward(p0, p1, ccw)
        L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        count = max(1, int(L / 10.0))
        for k in range(count):
            t = (k + 0.5) / count
            px = p0[0] + (p1[0] - p0[0]) * t
            py = p0[1] + (p1[1] - p0[1]) * t
            tz = terrains[i] * (1.0 - t) + terrains[j] * t
            z0 = tz + levels[0]
            z1 = tz + levels[1]
            _flat_quad(m, px, py, ux, uy, ox, oy, z0, z1, 0.85, dark)
            _oriented_box(m, px - ox * 0.02, py - oy * 0.02, ux, uy, ox, oy,
                          z0 - sill, sill, 1.15, 0.24, trim)


def _parapet(m, base_ring, miters, terrains, turf, traverse):
    """Raised turf parapet on the terreplein crest with periodic traverses."""
    n = len(base_ring)
    inner_base = [(*_offset_pt(base_ring, miters, i, 12.1), terrains[i] + 8.58)
                  for i in range(n)]
    crest = [(*_offset_pt(base_ring, miters, i, 11.4), terrains[i] + 9.55)
             for i in range(n)]
    outer_base = [(*_offset_pt(base_ring, miters, i, 10.45), terrains[i] + 8.58)
                  for i in range(n)]
    _strip_quad(m, inner_base, crest, turf)
    _strip_quad(m, crest, outer_base, turf)
    # traverses (cross banks) every fifth ring vertex
    for i in range(0, n, 5):
        if miters[i][2] > 1.08:
            continue
        j = (i + 1) % n
        p0, p1 = base_ring[i], base_ring[j]
        ux, uy, ox, oy = _edge_outward(p0, p1, True)
        cx, cy = _offset_pt(base_ring, miters, i, 12.5)
        tz = terrains[i]
        _oriented_box(m, cx, cy, ux, uy, ox, oy, tz + 8.55, 0.75, 1.8, 3.4,
                      traverse)


def _window_row(m, pts, z_levels, dark, trim, ccw, *, spacing=3.6, w=1.05,
                h=1.65):
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        p0, p1 = pts[i], pts[j]
        ux, uy, ox, oy = _edge_outward(p0, p1, ccw)
        L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        if L < 2.6:
            continue
        count = max(1, int(L / spacing))
        for k in range(count):
            t = (k + 0.55) / count
            px = p0[0] + (p1[0] - p0[0]) * t
            py = p0[1] + (p1[1] - p0[1]) * t
            for z0 in z_levels:
                _flat_quad(m, px, py, ux, uy, ox, oy, z0, z0 + h, w, dark,
                           0.10)
                _oriented_box(m, px + ox * 0.04, py + oy * 0.04, ux, uy, ox, oy,
                              z0 - 0.18, 0.18, w + 0.36, 0.18, trim)
                _oriented_box(m, px + ox * 0.04, py + oy * 0.04, ux, uy, ox, oy,
                              z0 + h, 0.16, w + 0.30, 0.16, trim)


def _build_perimeter(m: Mesh, lod: int, stone, brick, brick_d, tile, turf,
                     trim, dark) -> None:
    miters = _inward_offsets(STAR_RING)
    n = len(STAR_RING)
    tz = [_terr(x, y) for x, y in STAR_RING]
    ccw = _ring_ccw(STAR_RING)

    # 1. Fieldstone foundation plinth + Prussian red-brick Carnot wall + coping.
    p_out = [_offset_pt(STAR_RING, miters, i, -1.2) for i in range(n)]
    p_in = [_offset_pt(STAR_RING, miters, i, 0.9) for i in range(n)]
    _extrude_wall_loop(m, p_out, p_in, [z - 8.0 for z in tz],
                       [z + 1.8 for z in tz], stone)

    w_out = [_offset_pt(STAR_RING, miters, i, -0.95) for i in range(n)]
    w_in = [_offset_pt(STAR_RING, miters, i, 0.75) for i in range(n)]
    _extrude_wall_loop(m, w_out, w_in, [z + 1.8 for z in tz],
                       [z + 5.8 for z in tz], brick)

    # shallow brick buttresses on the outer face
    for i in range(0, n, 3):
        j = (i + 1) % n
        p0, p1 = STAR_RING[i], STAR_RING[j]
        ux, uy, ox, oy = _edge_outward(p0, p1, ccw)
        bx, by = _offset_pt(STAR_RING, miters, i, -1.05)
        _oriented_box(m, bx, by, ux, uy, ox, oy, tz[i] + 1.6, 3.9, 1.15, 0.55,
                      brick)
        _oriented_box(m, bx - ox * 0.02, by - oy * 0.02, ux, uy, ox, oy,
                      tz[i] + 5.45, 0.30, 1.35, 0.72, trim)

    if lod == 0:
        c_out = [_offset_pt(STAR_RING, miters, i, -1.1) for i in range(n)]
        c_in = [_offset_pt(STAR_RING, miters, i, 0.9) for i in range(n)]
        _extrude_wall_loop(m, c_out, c_in, [z + 5.8 for z in tz],
                           [z + 6.25 for z in tz], tile)
    # loopholes along the brick face
    if lod == 0:
        _wall_embrasures(m, w_out, ccw, tz, (4.15, 4.95), 0.16, dark, trim)

    # 2. Continuous green earthen rampart & chemin-de-ronde berm inside the wall.
    r0 = [(*_offset_pt(STAR_RING, miters, i, 0.7), tz[i] + 1.2) for i in range(n)]
    r1 = [(*_offset_pt(STAR_RING, miters, i, 4.2), tz[i] + 1.2) for i in range(n)]
    r2 = [(*_offset_pt(STAR_RING, miters, i, 10.5), tz[i] + 8.6) for i in range(n)]
    r3 = [(*_offset_pt(STAR_RING, miters, i, 15.2), tz[i] + 8.6) for i in range(n)]
    r4 = [(*_offset_pt(STAR_RING, miters, i, 24.5), tz[i] - 3.0) for i in range(n)]
    if lod < 2:
        _strip_quad(m, r0, r1, turf)
        _strip_quad(m, r1, r2, turf)
        _strip_quad(m, r2, r3, turf)
        _strip_quad(m, r3, r4, turf)
    else:
        _strip_quad(m, r0, r2, turf)
        _strip_quad(m, r2, r4, turf)
    if lod == 0:
        _parapet(m, STAR_RING, miters, tz, turf, turf)

    # 3. Six bastion corner watchrooms (Narozniki) and six moat caponiers.
    if lod == 0:
        for idx in BASTION_TIPS:
            vx, vy = _offset_pt(STAR_RING, miters, idx, 3.2)
            vz = _terr(vx, vy)
            m.block(vx, vy, vz - 3.0, 9.5, 9.5, 9.8, brick)
            m.block(vx, vy, vz + 6.8, 10.0, 10.0, 1.4, turf, top=(6.0, 6.0))
            m.block(vx, vy, vz + 6.55, 10.3, 10.3, 0.30, trim)
            for sx in (-1, 1):
                m.block(vx + sx * 4.78, vy, vz + 4.4, 0.14, 3.4, 0.9, dark)
                m.block(vx, vy + sx * 4.78, vz + 4.4, 3.4, 0.14, 0.9, dark)
        for idx in CAPONIER_IDX:
            vx, vy = _offset_pt(STAR_RING, miters, idx, -3.5)
            vz = _terr(vx, vy)
            m.block(vx, vy, vz - 4.0, 8.5, 8.5, 9.2, brick)
            m.block(vx, vy, vz + 5.2, 8.8, 8.8, 1.2, turf, top=(5.5, 5.5))
            m.block(vx, vy, vz + 5.05, 9.3, 9.3, 0.25, trim)
            for sx in (-1, 1):
                m.block(vx + sx * 4.28, vy, vz + 2.9, 0.14, 3.6, 0.8, dark)
                m.block(vx, vy + sx * 4.28, vz + 2.9, 3.6, 0.14, 0.8, dark)


def _build_gatehouses(m: Mesh, lod: int, brick, brick_d, tile, trim, dark) -> None:
    """Two arched brick gatehouses: the mapped Gizycko gate and a SW Ketrzyn gate."""
    miters = _inward_offsets(STAR_RING)
    ccw = _ring_ccw(STAR_RING)
    idx = 28
    j = (idx + 1) % len(STAR_RING)
    p0, p1 = STAR_RING[idx], STAR_RING[j]
    ux, uy, ox, oy = _edge_outward(p0, p1, ccw)
    cx = p0[0] + (p1[0] - p0[0]) * 0.5
    cy = p0[1] + (p1[1] - p0[1]) * 0.5
    gz = _terr(cx, cy)
    bcx, bcy = cx + ox * 3.0, cy + oy * 3.0
    # solid brick gate block straddling the Carnot wall and rampart
    _oriented_box(m, bcx, bcy, ux, uy, ox, oy, gz - 3.0, 12.0, 12.0, 9.0, brick)
    _oriented_box(m, bcx, bcy, ux, uy, ox, oy, gz + 9.0, 0.42, 12.6, 9.6, trim)
    # stepped gable rising over the block
    _oriented_box(m, bcx, bcy, ux, uy, ox, oy, gz + 9.42, 1.15, 11.6, 8.6,
                  brick)
    _oriented_box(m, bcx, bcy, ux, uy, ox, oy, gz + 10.57, 1.0, 9.4, 6.8,
                  brick)
    _oriented_box(m, bcx, bcy, ux, uy, ox, oy, gz + 11.57, 0.85, 6.2, 4.8,
                  brick)
    _oriented_box(m, bcx, bcy, ux, uy, ox, oy, gz + 12.42, 0.55, 2.8, 3.0,
                  tile)
    # arched passage on the outer (-o) and inner (+o) faces
    for out, face in (((-ox, -oy), -1.5), ((ox, oy), 7.5)):
        fx = cx + ox * face
        fy = cy + oy * face
        _flat_quad(m, fx, fy, ux, uy, out[0], out[1], gz + 0.55, gz + 4.3,
                   3.4, dark, 0.08)
        _flat_quad(m, fx + ux * 1.55, fy + uy * 1.55, ux, uy, out[0], out[1],
                   gz + 4.3, gz + 5.5, 0.62, dark, 0.08)
        _flat_quad(m, fx - ux * 1.55, fy - uy * 1.55, ux, uy, out[0], out[1],
                   gz + 4.3, gz + 5.5, 0.62, dark, 0.08)
        _oriented_box(m, fx - ux * 2.0, fy - uy * 2.0, ux, uy, out[0], out[1],
                      gz + 0.45, 3.90, 0.50, 0.30, trim)
        _oriented_box(m, fx + ux * 2.0, fy + uy * 2.0, ux, uy, out[0], out[1],
                      gz + 0.45, 3.90, 0.50, 0.30, trim)
        _oriented_box(m, fx, fy, ux, uy, out[0], out[1], gz + 4.35, 0.35,
                      4.2, 0.35, trim)


def _build_interiors(m: Mesh, lod: int, brick, brick_d, tile, turf, trim,
                     dark) -> None:
    """All 18 pinned OSM interior barracks, arsenal, granaries, workshops & casemates."""
    heights = {
        "barracks": (11.5, 4.6, "tile", 2),
        "arsenal": (9.0, 3.8, "tile", 2),
        "granary": (8.5, 3.6, "tile", 2),
        "hall": (6.2, 2.8, "tile", 1),
        "gate": (8.6, 2.2, "tile", 1),
        "shelter": (4.8, 1.4, "turf", 0),
    }
    for _wid, kind, pts in BUILDINGS:
        wall_h, roof_h, rmat_kind, levels = heights[kind]
        zs = [_terr(x, y) for x, y in pts]
        z_bot = min(zs) - 8.0
        z_eave = max(zs) + wall_h
        concave_cap.prism_ring(m, pts, z_bot, z_eave, brick)
        rmat = tile if rmat_kind == "tile" else turf
        if len(pts) <= 6:
            inner = concave_cap.shrink(pts, 0.86 if kind in (
                "barracks", "arsenal", "granary") else 0.92)
            concave_cap.hip_ring(m, pts, inner, z_eave + 0.12,
                                 z_eave + roof_h + 0.12, rmat)
        else:
            concave_cap.prism_ring(m, pts, z_eave + 0.12, z_eave + roof_h + 0.12,
                                   rmat)
        if lod == 0 and levels:
            ccw = _ring_ccw(pts)
            lv = ((z_eave - 6.4, z_eave - 3.6) if levels == 2
                  else (z_eave - 3.2,))
            _window_row(m, pts, lv, dark, trim, ccw,
                        spacing=4.2 if levels == 2 else 5.0)
            # pale masonry eave cornice
            cornice = []
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            for x, y in pts:
                dx, dy = x - cx, y - cy
                ll = max(1.0, math.hypot(dx, dy))
                cornice.append((x + dx / ll * 0.22, y + dy / ll * 0.22))
            concave_cap.prism_ring(m, cornice, z_eave - 0.55, z_eave + 0.10,
                                   trim)
            # chimneys on the ridge line of the main buildings
            if kind in ("barracks", "arsenal", "granary") and len(pts) == 4:
                best = 0
                bd = (0.0, 0.0)
                for k in range(4):
                    a, b = pts[k], pts[(k + 1) % 4]
                    d = math.hypot(b[0] - a[0], b[1] - a[1])
                    if d > best:
                        best = d
                        bd = ((b[0] - a[0]) / d, (b[1] - a[1]) / d)
                gx = sum(p[0] for p in pts) / 4.0
                gy = sum(p[1] for p in pts) / 4.0
                for t in (-0.24, 0.24):
                    chx = gx + bd[0] * best * t
                    chy = gy + bd[1] * best * t
                    m.block(chx, chy, z_eave + roof_h - 0.5, 0.85, 0.85, 1.9,
                            brick_d)
                    m.block(chx, chy, z_eave + roof_h + 1.35, 1.05, 1.05,
                            0.22, trim)


def build(m: Mesh, lod: int) -> None:
    stone = material("Boyen Granite Plinth", (.42, .40, .36), .95)
    brick = material("Prussian Red Brick", (.27, .102, .066), .92)
    brick_d = material("Boyen Dark Brick", (.21, .082, .055), .93)
    tile = material("Weathered Clay Tile", (.24, .092, .062), .88)
    turf = material("Masurian Rampart Turf", (.125, .175, .095), .96)
    trim = material("Limestone Dressings", (.425, .405, .365), .90)
    dark = material("Window and Loophole Void", (.045, .043, .040), .65)

    _build_perimeter(m, lod, stone, brick, brick_d, tile, turf, trim, dark)
    _build_interiors(m, lod, brick, brick_d, tile, turf, trim, dark)
    _build_gatehouses(m, lod, brick, brick_d, tile, trim, dark)


if __name__ == "__main__":
    export("boyen-fortress", (662.97, 627.332), build)
