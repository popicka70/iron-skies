"""Acropolis Fortification Walls (Kimonian & Themistoclean Circuit), Athens (spec 0010 R26, greece-1944).

Massive classical & medieval battered limestone retaining walls encircling the
Acropolis rock (~760 m perimeter; south Kimonian wall with tapered diagonal
buttresses, north Themistoclean wall, eastern Belvedere bastion, and western
Beule Gate approach framing the Propylaia and Temple of Athena Nike). Standing
intact throughout mid-1944 (interior left completely open so the terrain rock
and the four separately placed Acropolis temples sit naturally inside).

OSM anchor: relation/4423249 ("Acropolis", 34,612 m2 plateau circuit,
361.55 x 144.98 m envelope, bearing 77.74 deg: +X ENE Belvedere end, -X WSW
Beule Gate / Propylaia approach, +Y NNW Themistoclean north cliff, -Y SSE
Kimonian south cliff below the Parthenon).
Height source: europe-geodetic-1944 (Copernicus DEM GLO-90; H_ref at origin =
152.01 m MSL; perimeter cliff vertices sampled individually at GLO-90
dh = -35.14..-13.67 m below H_ref). Each wall segment extends -14.0 m below
local GLO-90 ground and rises +11.5 m above the slope (+6.5 m at the western
Beule Gate approach) with zero flat plateau apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (361.55, 144.98)

# Simplified 50-vertex perimeter of relation/4423249 in OBB-centred metres,
# with exact local GLO-90 terrain offset dh = h(x,y) - H_ref (H_ref = 152.01 m).
WALL_PTS = [
    (167.89, -38.22, -33.19),
    (169.44, -43.03, -34.62),
    (165.36, -44.33, -33.94),
    (163.82, -39.54, -32.48),
    (146.09, -43.29, -29.06),
    (143.11, -48.15, -29.67),
    (142.24, -44.12, -28.35),
    (135.62, -45.59, -27.15),
    (136.35, -49.01, -28.33),
    (132.56, -46.27, -26.61),
    (115.48, -50.06, -23.67),
    (115.78, -53.47, -24.90),
    (113.38, -50.52, -23.32),
    (103.34, -55.81, -22.89),
    (93.05, -54.99, -21.84),
    (93.72, -58.07, -23.05),
    (77.81, -58.22, -21.98),
    (78.65, -63.14, -23.90),
    (74.89, -58.77, -21.98),
    (25.69, -72.44, -23.74),
    (25.08, -69.23, -22.50),
    (3.07, -72.49, -24.14),
    (-128.91, -41.50, -23.25),
    (-149.63, -41.59, -26.67),
    (-149.54, -30.73, -23.92),
    (-173.71, -37.73, -30.31),
    (-172.65, -21.34, -26.85),
    (-178.09, -22.96, -28.44),
    (-180.78, -13.91, -29.91),
    (-161.84, -6.76, -26.47),
    (-164.20, 7.66, -30.20),
    (-148.39, 11.65, -27.51),
    (-146.39, 19.79, -29.09),
    (-126.68, 28.30, -27.40),
    (-121.29, 37.02, -28.74),
    (-118.73, 33.65, -27.34),
    (-95.90, 43.18, -25.64),
    (-86.87, 49.07, -25.58),
    (-86.10, 58.09, -27.99),
    (-14.96, 72.49, -22.03),
    (-3.35, 63.22, -18.04),
    (37.71, 72.49, -19.29),
    (47.77, 60.78, -16.16),
    (66.60, 50.72, -13.67),
    (92.97, 50.56, -14.28),
    (111.53, 36.57, -14.15),
    (147.64, 34.36, -23.19),
    (150.31, 29.78, -22.77),
    (146.08, 27.33, -20.95),
    (180.65, -32.05, -35.14),
]


def make_materials():
    # Warm buff-ochre Acropolis limestone calibrated against in-game noon sky
    # (prevents flat concrete-grey appearance in Mediterranean daylight).
    return {
        "wall": material("AcropolisWall", (0.26, 0.20, 0.125), 0.93),
        "wall_dk": material("AcropolisWallBase", (0.20, 0.155, 0.095), 0.95),
        "coping": material("AcropolisCoping", (0.32, 0.245, 0.155), 0.90),
        "buttress": material("AcropolisButtress", (0.22, 0.17, 0.105), 0.94),
    }


def _signed_area(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i][0], pts[i][1]
        x1, y1 = pts[(i + 1) % n][0], pts[(i + 1) % n][1]
        a += x0 * y1 - x1 * y0
    return 0.5 * a


def _wall_top_z(x, y, dh):
    """Parapet height above H_ref: ~11-13 m retaining wall; stepped lower at west approach."""
    if x < -155.0:
        # Outer Beule Gate lower western bastion & approach terrace (~127..132 m MSL)
        return dh + 5.5
    if x < -120.0:
        # West transition beside Pyrgos bastion & Pinakotheke (~138..140 m MSL,
        # safely below the 143.8 m Athena Nike terrace and 144.5 m Propylaia portico)
        return min(max(dh + 9.5, -13.5), -11.5)
    # South Kimonian wall rises boldly toward the Parthenon plateau level
    if y < -20.0:
        return max(dh + 13.5, -9.0)
    return max(dh + 11.5, -10.5)


def build(m, lod):
    mats = make_materials()
    # Ensure CCW winding so right-hand normal (+dy, -dx) points OUTWARD
    pts = list(WALL_PTS)
    if _signed_area(pts) < 0:
        pts.reverse()

    # Subsample slightly at LOD2 for clean triangle reduction
    if lod == 2:
        pts = pts[::2]

    n = len(pts)
    wall_t_top = 4.2
    wall_t_bot = 6.2  # Battered outward face

    # Compute outward unit normal at each vertex (average of adjacent edge normals)
    normals = []
    for i in range(n):
        p_prev = pts[(i - 1) % n]
        p_curr = pts[i]
        p_next = pts[(i + 1) % n]
        dx1, dy1 = p_curr[0] - p_prev[0], p_curr[1] - p_prev[1]
        l1 = max(1e-4, math.hypot(dx1, dy1))
        n1x, n1y = dy1 / l1, -dx1 / l1
        dx2, dy2 = p_next[0] - p_curr[0], p_next[1] - p_curr[1]
        l2 = max(1e-4, math.hypot(dx2, dy2))
        n2x, n2y = dy2 / l2, -dx2 / l2
        nx, ny = n1x + n2x, n1y + n2y
        ln = max(1e-4, math.hypot(nx, ny))
        normals.append((nx / ln, ny / ln))

    # Build continuous battered perimeter wall ring segment by segment
    for i in range(n):
        j = (i + 1) % n
        x0, y0, dh0 = pts[i]
        x1, y1, dh1 = pts[j]
        nx0, ny0 = normals[i]
        nx1, ny1 = normals[j]

        zt0 = _wall_top_z(x0, y0, dh0)
        zt1 = _wall_top_z(x1, y1, dh1)
        zb0 = dh0 - 14.0
        zb1 = dh1 - 14.0

        # Outer battered face sits at vertex; inner face steps inward by wall thickness
        lo = [
            (x0 + nx0 * 1.4, y0 + ny0 * 1.4, zb0),
            (x1 + nx1 * 1.4, y1 + ny1 * 1.4, zb1),
            (x1 - nx1 * (wall_t_bot - 1.4), y1 - ny1 * (wall_t_bot - 1.4), zb1),
            (x0 - nx0 * (wall_t_bot - 1.4), y0 - ny0 * (wall_t_bot - 1.4), zb0),
        ]
        hi = [
            (x0, y0, zt0),
            (x1, y1, zt1),
            (x1 - nx1 * wall_t_top, y1 - ny1 * wall_t_top, zt1),
            (x0 - nx0 * wall_t_top, y0 - ny0 * wall_t_top, zt0),
        ]
        m.prism(lo, hi, mats["wall"])

        # Coping parapet course along top of wall (LOD0/1)
        if lod < 2:
            hi2 = [(px, py, pz + 0.85) for px, py, pz in hi]
            m.prism(hi, hi2, mats["coping"])

        # Add tapered diagonal Kimonian buttresses along long south/east cliff runs (LOD0)
        if lod == 0:
            seg_len = math.hypot(x1 - x0, y1 - y0)
            mid_y = 0.5 * (y0 + y1)
            mid_x = 0.5 * (x0 + x1)
            if (mid_y < -25.0 or mid_x > 135.0) and seg_len >= 16.0:
                ex, ey = (x1 - x0) / seg_len, (y1 - y0) / seg_len
                onx, ony = ey, -ex  # outward edge normal
                n_but = max(1, int(seg_len // 22.0))
                for k in range(n_but):
                    t = (k + 0.5) / n_but
                    bx = x0 + (x1 - x0) * t
                    by = y0 + (y1 - y0) * t
                    zt = zt0 + (zt1 - zt0) * t
                    zb = zb0 + (zb1 - zb0) * t
                    bw = 2.4
                    proj_bot = 5.2
                    proj_top = 1.0
                    b_lo = [
                        (bx - ex * bw, by - ey * bw, zb),
                        (bx + ex * bw, by + ey * bw, zb),
                        (bx + ex * bw + onx * proj_bot, by + ey * bw + ony * proj_bot, zb),
                        (bx - ex * bw + onx * proj_bot, by - ey * bw + ony * proj_bot, zb),
                    ]
                    b_hi = [
                        (bx - ex * bw * 0.75, by - ey * bw * 0.75, zt - 1.2),
                        (bx + ex * bw * 0.75, by + ey * bw * 0.75, zt - 1.2),
                        (bx + ex * bw * 0.75 + onx * proj_top, by + ey * bw * 0.75 + ony * proj_top, zt - 1.2),
                        (bx - ex * bw * 0.75 + onx * proj_top, by - ey * bw * 0.75 + ony * proj_top, zt - 1.2),
                    ]
                    m.prism(b_lo, b_hi, mats["buttress"])


if __name__ == "__main__":
    export("acropolis-walls", SIZE, build)
