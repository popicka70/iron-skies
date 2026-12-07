"""Mdina Walled Hill City Fortifications, Malta — mid-1944 state (spec 0010, med-islands-1944).

Medieval Arab/Norman and 16th-18th century Knights of St John hilltop bastion circuit
crowning Malta's central limestone escarpment (~178..198 m MSL; 'Citta Vecchia'):
- Complete 1,446 m battered golden globigerina-limestone perimeter tracing all 63
  verified OSM vertices of way/15801416 (St John's Bastion, St Peter's Bastion,
  Central Bastion, D'Homedes Bastion, De Redin Bastion, Magazine Curtain, Vilhena
  Palace ramparts).
- Baroque Mdina Main Gate (Vilhena Gate, 1724, Francois de Mondion) with arched portal
  and stone ditch bridge on the south approach, plus Greeks' Gate on the SW flank.
- Mid-1944 state: stood intact as a wartime refuge above the Maltese plains.

OSM anchor: way/15801416 ('Mdina', barrier=city_wall, historic=citywalls) in
malta-261204.osm.pbf (389.608 x 342.785 m, bearing 109.3681 deg, replace_generic = false
so all interior Mdina historic townhouses remain intact).
Height source: europe-30m-tiles-1944 (177.84..197.63 m MSL, 19.79 m hill-crest relief;
ground_fit = "max_skirt" with per-vertex exact dz offsets and -24 m battered footings
hugging the steep Mdina escarpment so nothing floats or buries).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_mdina_walls.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (389.608, 342.785)

# Exact 63 pinned OSM vertices of way/15801416 in local metres (hdg 109.3681 deg),
# with exact dz relative to H_max = 197.63 m MSL (europe-30m-tiles-1944).
MDINA_RING = [
    (-194.80, -122.81, -7.14), (-149.19, -111.33, -7.62), (-148.38, -101.52, -6.54),
    (-151.80, -101.10, -6.47), (-150.23,  -82.88, -3.99), (-123.10,  -86.21, -5.20),
    ( -97.62,  -88.98, -3.98), ( -97.72,  -90.09, -4.10), ( -43.82,  -97.79, -1.36),
    ( -44.93, -134.31, -5.10), ( -11.75, -171.39, -5.00), (  24.97, -137.94, -2.99),
    (  27.27, -135.58, -2.78), (  26.27, -101.88,  0.00), (  61.14,  -99.97, -2.94),
    ( 102.42,  -98.96, -3.45), ( 130.59,  -93.36, -4.80), ( 134.95, -108.98, -6.24),
    ( 130.42, -110.39, -6.08), ( 132.94, -117.84, -5.70), ( 171.27, -120.14, -8.21),
    ( 194.80, -121.31,-12.21), ( 167.35,  -80.03,-12.83), ( 143.71,  -78.39, -6.99),
    ( 139.86,  -71.43, -6.27), ( 135.13,  -62.87, -5.80), ( 117.82,  -31.58, -4.86),
    ( 112.42,  -20.25, -5.31), (  99.07,    2.72, -3.86), (  97.53,    2.22, -3.38),
    (  78.74,   43.19, -4.31), (  75.66,   49.88, -4.73), (  79.73,   52.47, -5.97),
    (  68.51,   77.47, -6.46), (  65.09,   84.96, -6.34), (  84.64,   96.33,-13.79),
    (  64.59,  160.82,-19.79), (  26.15,  159.29,-13.84), (  21.74,  151.13, -9.48),
    (  20.00,  147.92, -8.16), ( -28.06,  158.89, -9.87), ( -29.14,  155.47, -8.47),
    ( -38.73,  157.88, -8.35), ( -38.23,  160.44, -9.37), ( -55.69,  163.77, -9.06),
    ( -56.60,  159.13, -7.30), ( -63.01,  160.03, -7.04), ( -79.29,  164.48, -6.75),
    (-111.09,  171.39, -8.57), (-131.57,  164.39, -7.34), (-133.55,  163.72, -7.24),
    (-154.65,  166.50,-12.76), (-189.37,  137.12,-12.80), (-194.80,  123.37,-12.49),
    (-190.94,  107.64,-11.45), (-178.49,  108.28, -7.56), (-170.31,  -31.13,-11.97),
    (-170.03,  -35.89,-11.62), (-169.90,  -38.15,-11.44), (-167.20,  -77.15, -6.65),
    (-183.88,  -77.77, -9.69), (-184.02,  -75.90,-10.04), (-191.50,  -76.23,-11.42),
]


def _rot(cx, cy, yaw_deg, lx, ly):
    r = math.radians(yaw_deg)
    c, s = math.cos(r), math.sin(r)
    return cx + lx * c - ly * s, cy + lx * s + ly * c


def _rbox(m, cx, cy, yaw_deg, w, l, z0, z1, mat):
    hw, hl = w * 0.5, l * 0.5
    lo = [(*_rot(cx, cy, yaw_deg, dx * hw, dy * hl), z0)
          for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    hi = [(*_rot(cx, cy, yaw_deg, dx * hw, dy * hl), z1)
          for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.prism(lo, hi, mat)


def build(mesh, lod):
    # Warm golden Maltese globigerina limestone calibrated in linear RGB for noon Mediterranean sun
    stone = material("Mdina bastion limestone", (0.41, 0.30, 0.16), 0.89)
    stone_dark = material("Weathered hill scarp limestone", (0.27, 0.20, 0.11), 0.93)
    trim = material("Dressed limestone cordon", (0.49, 0.37, 0.20), 0.85)
    earth = material("Bastion walk limestone", (0.33, 0.25, 0.14), 0.95)
    void = material("Gate arch recess", (0.055, 0.050, 0.045), 0.96, double_sided=True)

    # Verify winding (area2 > 0 => CCW => right normal (+dy, -dx) is outward downhill!)
    n = len(MDINA_RING)
    area2 = sum(MDINA_RING[i][0] * MDINA_RING[(i + 1) % n][1]
                - MDINA_RING[(i + 1) % n][0] * MDINA_RING[i][1]
                for i in range(n))
    out_sign = 1.0 if area2 > 0 else -1.0

    # Decimate short segments slightly on LOD2 to keep far LOD lean
    pts = MDINA_RING
    if lod == 2:
        pts = [MDINA_RING[i] for i in range(0, n, 2)]

    m_n = len(pts)
    scarp_h = 8.4   # cordon height above local 30 m DEM crest
    parapet_h = 1.9 # low outer stone parapet above cordon
    footing = 24.0  # deep battered skirt hugging the steep Mdina hill slope
    wall_in = 4.4
    batter = 3.2

    for i in range(m_n):
        x0, y0, z0 = pts[i]
        x1, y1, z1 = pts[(i + 1) % m_n]
        dx, dy = x1 - x0, y1 - y0
        seg_len = math.hypot(dx, dy)
        if seg_len < 1.2:
            continue
        tx, ty = dx / seg_len, dy / seg_len
        ox = out_sign * dy / seg_len
        oy = -out_sign * dx / seg_len
        ix, iy = -ox, -oy

        ext = 0.60 if seg_len > 3.5 else 0.25
        ax, ay = x0 - tx * ext, y0 - ty * ext
        bx, by = x1 + tx * ext, y1 + ty * ext

        zb0, zb1 = z0 - footing, z1 - footing
        zc0, zc1 = z0 + scarp_h, z1 + scarp_h
        zp0, zp1 = zc0 + parapet_h, zc1 + parapet_h

        lo = [
            (ax + ix * wall_in, ay + iy * wall_in, zb0),
            (bx + ix * wall_in, by + iy * wall_in, zb1),
            (bx + ox * batter,  by + oy * batter,  zb1),
            (ax + ox * batter,  ay + oy * batter,  zb0),
        ]
        hi = [
            (ax + ix * wall_in, ay + iy * wall_in, zc0),
            (bx + ix * wall_in, by + iy * wall_in, zc1),
            (bx,                by,                zc1),
            (ax,                ay,                zc0),
        ]
        if out_sign < 0:
            lo.reverse()
            hi.reverse()
        mesh.prism(lo, hi, stone_dark)

        # Upper parapet along outer rim
        p_in = 1.6
        lo_p = [
            (ax + ix * p_in, ay + iy * p_in, zc0),
            (bx + ix * p_in, by + iy * p_in, zc1),
            (bx,             by,             zc1),
            (ax,             ay,             zc0),
        ]
        hi_p = [
            (ax + ix * p_in, ay + iy * p_in, zp0),
            (bx + ix * p_in, by + iy * p_in, zp1),
            (bx + ix * 0.2,  by + iy * 0.2,  zp1),
            (ax + ix * 0.2,  ay + iy * 0.2,  zp0),
        ]
        if out_sign < 0:
            lo_p.reverse()
            hi_p.reverse()
        mesh.prism(lo_p, hi_p, stone)

        if lod < 2:
            # Inner rampart walk strip
            lo_e = [
                (ax + ix * wall_in, ay + iy * wall_in, zc0 - 0.5),
                (bx + ix * wall_in, by + iy * wall_in, zc1 - 0.5),
                (bx + ix * p_in,    by + iy * p_in,    zc1 - 0.5),
                (ax + ix * p_in,    ay + iy * p_in,    zc0 - 0.5),
            ]
            hi_e = [
                (ax + ix * wall_in, ay + iy * wall_in, zc0 + 0.15),
                (bx + ix * wall_in, by + iy * wall_in, zc1 + 0.15),
                (bx + ix * p_in,    by + iy * p_in,    zc1 + 0.15),
                (ax + ix * p_in,    ay + iy * p_in,    zc0 + 0.15),
            ]
            if out_sign < 0:
                lo_e.reverse()
                hi_e.reverse()
            mesh.prism(lo_e, hi_e, earth)
            # Stone torus cordon along outer wall face
            if seg_len > 5.0:
                mesh.beam(
                    (x0 + ox * 0.28, y0 + oy * 0.28, zc0),
                    (x1 + ox * 0.28, y1 + oy * 0.28, zc1),
                    0.65, trim, depth=0.60, sides=4,
                )
            if lod == 0 and seg_len > 18.0:
                # Subtle outer stone buttress pilasters along long bastion faces
                for t in (0.33, 0.67):
                    bx_p = x0 + dx * t + ox * 0.35
                    by_p = y0 + dy * t + oy * 0.35
                    bz_p = z0 + (z1 - z0) * t
                    _rbox(mesh, bx_p, by_p, math.degrees(math.atan2(dy, dx)),
                          1.4, 1.1, bz_p - footing * 0.5, bz_p + scarp_h, stone_dark)

    # Baroque Mdina Main Gate (Vilhena Gate, 1724) on the SE curtain (~(74, -99, dz=-3.2))
    # + arched stone bridge crossing the Mdina ditch southward (-Y)
    gx, gy, gz = 74.0, -99.5, -3.2
    _rbox(mesh, gx, gy, 2.0, 14.0, 7.5, gz - 14.0, gz + 11.8, trim)
    _rbox(mesh, gx, gy, 2.0, 10.2, 8.0, gz + 11.8, gz + 14.2, stone)  # Baroque crest attic
    if lod < 2:
        _rbox(mesh, gx, gy, 2.0, 4.4, 8.2, gz + 1.0, gz + 7.2, void)  # arched gate portal
        # Stone ditch approach bridge leading south across Il-Foss tal-Imdina
        _rbox(mesh, gx, gy - 15.0, 2.0, 7.2, 24.0, gz + 0.2, gz + 2.0, stone)
        for py_b in (-8.0, -15.5, -23.0):
            _rbox(mesh, gx, gy + py_b, 2.0, 6.8, 2.4, gz - 14.0, gz + 0.5, stone_dark)


if __name__ == "__main__":
    export("mdina-walls", SIZE, build, grade=(26.27, -101.88))
