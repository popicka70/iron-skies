"""Mdina Walled Hill City Fortifications, Malta — mid-1944 state (spec 0010, med-islands-1944).

Medieval Arab/Norman and 16th-18th century Knights of St John hilltop bastion circuit
crowning Malta's central limestone escarpment (~178..198 m MSL; 'Citta Vecchia'):
- Complete 1,446 m battered golden globigerina-limestone perimeter tracing all 63
  verified OSM vertices of way/15801416 (St John's Bastion, St Peter's Bastion,
  Central Bastion, D'Homedes Bastion, De Redin Bastion, Magazine Curtain, Vilhena
  Palace ramparts).
- Baroque Mdina Main Gate (Vilhena Gate, 1724, Francois de Mondion) with rusticated
  pilasters, a carved Baroque portal pediment, and a stone ditch bridge on the south
  approach (piers, arches and parapets).
- Mid-1944 state: stood intact as a wartime refuge above the Maltese plains.

Round 43D model-only polish (wave 43D): inside the unchanged 389.608 x 342.785 m
frame, identical heading (109.3681 deg), identical 63-vertex ring and identical
per-vertex -24 m battered footings (base -43.79 m), the circuit gains coursed
ashlar relief bands, a projecting stone cordon (torus) with a second string course,
crenellated parapet walks with paving joints, recessed splayed gun embrasures,
stepped buttress pilasters and corner echaugette sentry boxes (gardjoli), and the
Vilhena Gate is rebuilt as a true arched portal with rusticated pilasters, a broken
Baroque pediment with inscription panel and volutes, and a three-pier, two-arch
ditch bridge with parapets, coping and voussoirs.

OSM anchor: way/15801416 ('Mdina', barrier=city_wall, historic=citywalls) in
malta-261204.osm.pbf (389.608 x 342.785 m, bearing 109.3681 deg, replace_generic = false
so all interior Mdina historic townhouses remain intact).
Height source: europe-30m-tiles-1944 (177.84..197.63 m MSL, 19.79 m hill-crest relief;
ground_fit = "max_skirt" with per-vertex exact dz offsets and -24 m battered footings
hugging the steep Mdina escarpment so nothing floats or buries).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 4 --python-exit-code 1 \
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


def _rbox(m, cx, cy, yaw_deg, w, l, z0, z1, mat, top=None):
    tx, ty = top or (w, l)
    lo = [(*_rot(cx, cy, yaw_deg, dx * w * 0.5, dy * l * 0.5), z0)
          for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    hi = [(*_rot(cx, cy, yaw_deg, dx * tx * 0.5, dy * ty * 0.5), z1)
          for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.prism(lo, hi, mat)


def _panel(m, cx, cy, tx, ty, nx, ny, pts, d0, d1, mat):
    """Vertical panel of (u, z) outline between normal offsets d0 (outer) and d1."""
    lo = [(cx + tx * u + nx * d0, cy + ty * u + ny * d0, z) for u, z in pts]
    hi = [(cx + tx * u + nx * d1, cy + ty * u + ny * d1, z) for u, z in pts]
    m.prism(lo, hi, mat)


def _arch_outline(width, z0, z_spring, segs=7):
    r = width * 0.5
    pts = [(-r, z0), (r, z0)]
    for i in range(1, segs):
        a = math.pi * i / segs
        pts.append((r * math.cos(a), z_spring + r * math.sin(a)))
    pts.append((-r, z_spring))
    return pts


def _sentry_box(m, wall_x, wall_y, nx, ny, tx, ty, yaw_deg, z_walk, apex_cap,
                body_mat, roof_mat, dark):
    """Corbelled corner echaugette (gardjolo) set on the rampart walk."""
    # Three stepped corbels: they start inside the wall face and project out.
    for out, drop, width, depth in ((0.30, -0.35, 3.20, 1.70),
                                    (0.55, -0.85, 3.00, 2.00),
                                    (0.75, -1.35, 2.75, 2.30)):
        cx = wall_x + nx * out
        cy = wall_y + ny * out
        _rbox(m, cx, cy, yaw_deg, width, depth, z_walk + drop - 0.42,
              z_walk + drop + 0.10, body_mat)
    # Box body, inner face sunk 0.2 m into the wall line.
    cx = wall_x + nx * 1.0
    cy = wall_y + ny * 1.0
    z_box = z_walk - 0.55
    z_roof = z_walk + 2.35
    _rbox(m, cx, cy, yaw_deg, 3.00, 2.40, z_box, z_roof, body_mat)
    # Window slits on the exposed front and returns.
    for u in (-1.02, 0.0, 1.02):
        _rbox(m, cx + tx * u + nx * 1.22, cy + ty * u + ny * 1.22, yaw_deg,
              0.34, 0.18, z_walk + 0.55, z_walk + 1.75, dark)
    for s in (-1.0, 1.0):
        _rbox(m, cx + tx * s * 1.52, cy + ty * s * 1.52, yaw_deg,
              0.18, 0.70, z_walk + 0.55, z_walk + 1.75, dark)
    # Shallow hipped stone cap, capped to the model apex.
    z_top = min(z_roof + 0.85, apex_cap)
    _rbox(m, cx, cy, yaw_deg, 3.25, 2.60, z_roof - 0.30, z_top, roof_mat,
          top=(0.55, 0.45))


def build(mesh, lod):
    # Warm weathered Maltese globigerina limestone calibrated in linear RGB for noon sun
    stone = material("Mdina bastion limestone", (0.40, 0.30, 0.165), 0.90)
    stone_mid = material("Mdina coursed ashlar", (0.355, 0.26, 0.14), 0.91)
    stone_dark = material("Weathered hill scarp limestone", (0.265, 0.195, 0.105), 0.93)
    trim = material("Dressed limestone cordon", (0.465, 0.355, 0.195), 0.86)
    earth = material("Bastion walk limestone", (0.315, 0.24, 0.135), 0.95)
    damp = material("Damp footing stone", (0.205, 0.16, 0.095), 0.95)
    void = material("Gate and embrasure recess", (0.055, 0.050, 0.045), 0.96,
                    double_sided=True)
    roof_stone = material("Gardjolo cap stone", (0.385, 0.30, 0.17), 0.9)

    # Verify winding (area2 > 0 => CCW => right normal (+dy, -dx) is outward downhill!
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

    # Per-segment wall bodies, courses, cordons, parapet walks and embrasures.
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

        # 1a. Battered scarp as one prism with a dark damp-stained base skin.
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
        mesh.prism(lo, hi, stone_mid)

        # Dark damp skin on the lower 4 m of the outer face (a thin overlaid band).
        if lod < 2:
            skin_h = 4.0
            sk = batter * (1.0 - skin_h / (scarp_h + footing))
            lo_s = [
                (ax + ox * batter, ay + oy * batter, zb0),
                (bx + ox * batter, by + oy * batter, zb1),
                (bx + ox * (sk + 0.02), by + oy * (sk + 0.02), zb1 + skin_h),
                (ax + ox * (sk + 0.02), ay + oy * (sk + 0.02), zb0 + skin_h),
            ]
            hi_s = [
                (ax + ox * (batter + 0.05), ay + oy * (batter + 0.05), zb0),
                (bx + ox * (batter + 0.05), by + oy * (batter + 0.05), zb1),
                (bx + ox * (sk + 0.07), by + oy * (sk + 0.07), zb1 + skin_h),
                (ax + ox * (sk + 0.07), ay + oy * (sk + 0.07), zb0 + skin_h),
            ]
            if out_sign < 0:
                lo_s.reverse()
                hi_s.reverse()
            mesh.prism(lo_s, hi_s, damp)

        # 1c. Coursed ashlar relief: horizontal string ledges up the batter.
        if lod < 2:
            courses = (0.22, 0.40, 0.58, 0.76) if lod == 0 else (0.32, 0.62)
            for frac in courses:
                zz0 = z0 - footing + (scarp_h + footing) * frac
                zz1 = z1 - footing + (scarp_h + footing) * frac
                off = batter * (1.0 - frac)
                mesh.beam((ax + ox * (off + 0.10), ay + oy * (off + 0.10), zz0),
                          (bx + ox * (off + 0.10), by + oy * (off + 0.10), zz1),
                          0.26, stone, depth=0.10, sides=4)

        # 1d. Stone cordon (torus) at the rampart lip, with a second string course.
        if seg_len > 5.0:
            mesh.beam(
                (x0 + ox * 0.28, y0 + oy * 0.28, zc0),
                (x1 + ox * 0.28, y1 + oy * 0.28, zc1),
                0.65, trim, depth=0.60, sides=4,
            )
            if lod == 0 and seg_len > 9.0:
                mesh.beam(
                    (x0 + ox * 0.18, y0 + oy * 0.18, zc0 - 2.6),
                    (x1 + ox * 0.18, y1 + oy * 0.18, zc1 - 2.6),
                    0.24, stone, depth=0.16, sides=4,
                )

        # 1e. Parapet wall with slight batter and a crenellated top.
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

        if lod == 0:
            # Merlon blocks with embrasure gaps along the parapet walk.
            bays = max(1, int(seg_len // 2.7))
            for k in range(bays):
                t = (k + 0.5) / bays
                mx, my = x0 + dx * t, y0 + dy * t
                mz = zp0 + (zp1 - zp0) * t           # parapet top
                # alternating raised merlon every other bay
                if k % 2 == 0:
                    _rbox(mesh, mx + ix * 0.80, my + iy * 0.80,
                          math.degrees(math.atan2(dy, dx)), 1.35, 0.9,
                          mz - 0.12, min(mz + 0.70, 11.0), stone)
                else:
                    _rbox(mesh, mx + ix * 0.80, my + iy * 0.80,
                          math.degrees(math.atan2(dy, dx)), 1.2, 0.75,
                          mz - 0.12, mz + 0.12, earth)

        if lod < 2:
            # Inner rampart walk strip with paving joints.
            lo_e = [
                (ax + ix * (wall_in - 0.04), ay + iy * (wall_in - 0.04), zc0 - 0.5),
                (bx + ix * (wall_in - 0.04), by + iy * (wall_in - 0.04), zc1 - 0.5),
                (bx + ix * p_in,    by + iy * p_in,    zc1 - 0.5),
                (ax + ix * p_in,    ay + iy * p_in,    zc0 - 0.5),
            ]
            hi_e = [
                (ax + ix * (wall_in - 0.04), ay + iy * (wall_in - 0.04), zc0 + 0.15),
                (bx + ix * (wall_in - 0.04), by + iy * (wall_in - 0.04), zc1 + 0.15),
                (bx + ix * p_in,    by + iy * p_in,    zc1 + 0.15),
                (ax + ix * p_in,    ay + iy * p_in,    zc0 + 0.15),
            ]
            if out_sign < 0:
                lo_e.reverse()
                hi_e.reverse()
            mesh.prism(lo_e, hi_e, earth)
            if lod == 0 and seg_len > 7.0:
                joints = int(seg_len // 3.2)
                for k in range(1, joints):
                    t = k / joints
                    jx = x0 + dx * t
                    jy = y0 + dy * t
                    jz = z0 + (z1 - z0) * t + scarp_h + 0.15
                    _rbox(mesh, jx + ix * 3.0, jy + iy * 3.0,
                          math.degrees(math.atan2(dy, dx)), 2.4, 0.10,
                          jz, jz + 0.03, stone_dark)

        # 1f. Recessed splayed gun embrasures on selected scarp faces.
        if lod == 0 and seg_len > 16.0:
            for t in (0.28, 0.72):
                ex = x0 + dx * t
                ey = y0 + dy * t
                ez = z0 + (z1 - z0) * t + 3.6
                off = batter * (1.0 - (footing + 3.6) / (scarp_h + footing))
                # recessed dark slot
                _panel(mesh, ex + ox * (off - 0.10), ey + oy * (off - 0.10),
                       tx, ty, ox, oy,
                       [(-1.0, ez), (1.0, ez), (0.55, ez + 0.55), (-0.55, ez + 0.55)],
                       -0.65, 0.02, void)
                # stone jambs and lintel
                for s in (-1.0, 1.0):
                    _panel(mesh, ex + ox * (off + 0.02), ey + oy * (off + 0.02),
                           tx, ty, ox, oy,
                           [(s * 1.05 - 0.14, ez), (s * 1.05 + 0.14, ez),
                            (s * 1.05 + 0.14, ez + 0.85), (s * 1.05 - 0.14, ez + 0.85)],
                           -0.22, 0.10, trim)
                _panel(mesh, ex + ox * (off + 0.02), ey + oy * (off + 0.02),
                       tx, ty, ox, oy,
                       [(-1.2, ez + 0.82), (1.2, ez + 0.82),
                        (1.2, ez + 1.02), (-1.2, ez + 1.02)],
                       -0.24, 0.10, trim)

        # 1g. Stepped outer buttress pilasters on the longest bastion faces.
        if lod == 0 and seg_len > 18.0:
            for t in (0.33, 0.67):
                bx_p = x0 + dx * t + ox * 0.35
                by_p = y0 + dy * t + oy * 0.35
                bz_p = z0 + (z1 - z0) * t
                _rbox(mesh, bx_p, by_p, math.degrees(math.atan2(dy, dx)),
                      1.5, 1.2, bz_p - footing * 0.55, bz_p + scarp_h, stone_dark)
                _rbox(mesh, bx_p + ox * 0.12, by_p + oy * 0.12,
                      math.degrees(math.atan2(dy, dx)),
                      1.1, 1.0, bz_p + scarp_h - 0.9, bz_p + scarp_h + 0.1, stone)

    # 2. Corner echaugette sentry boxes (gardjoli) on selected convex bastion angles.
    if lod == 0:
        sentry_vertices = (3, 8, 13, 21, 27, 31, 37, 47, 51, 59)
        for idx in sentry_vertices:
            i0 = idx % m_n
            xp, yp, zp = pts[i0]
            if zp + 11.8 > 11.0:
                continue
            xa, ya, _ = pts[(i0 - 1) % m_n]
            xb, yb, _ = pts[(i0 + 1) % m_n]
            d0x, d0y = xp - xa, yp - ya
            d1x, d1y = xb - xp, yb - yp
            l0 = math.hypot(d0x, d0y) or 1.0
            l1 = math.hypot(d1x, d1y) or 1.0
            n0x, n0y = out_sign * d0y / l0, -out_sign * d0x / l0
            n1x, n1y = out_sign * d1y / l1, -out_sign * d1x / l1
            nx, ny = n0x + n1x, n0y + n1y
            ln = math.hypot(nx, ny) or 1.0
            nx, ny = nx / ln, ny / ln
            tx, ty = -ny, nx
            _sentry_box(mesh, xp, yp, nx, ny, tx, ty,
                        math.degrees(math.atan2(ty, tx)), zp + scarp_h, 11.0,
                        stone, roof_stone, void)

    # 3. Baroque Mdina Main Gate (Vilhena Gate, 1724) on the SE curtain.
    #    Centre (74.0, -99.5), local ground dz -3.2; the portal opens south
    #    (model +normal) onto the ditch bridge.
    gx, gy, gz = 74.0, -99.5, -3.2
    gate_yaw = 2.0
    gtx, gty = _rot(0, 0, gate_yaw, 1, 0)          # tangent (east)
    gnx, gny = _rot(0, 0, gate_yaw, 0, -1)         # normal, toward the ditch

    def gate_pt(u, v, z):
        return (gx + gtx * u + gnx * v, gy + gty * u + gny * v, z)

    def gbox(u, v, w, d, z0, z1, mat, top=None):
        x, y = gate_pt(u, v, 0)[:2]
        _rbox(mesh, x, y, gate_yaw, w, d, z0, z1, mat, top=top)

    # 3a. Two rusticated piers framing a 5.8 m arched opening.
    for s in (-1.0, 1.0):
        u0, u1 = sorted((s * 2.9, s * 9.2))
        lo = [gate_pt(u0, -4.3, gz - 8.0), gate_pt(u1, -4.3, gz - 8.0),
              gate_pt(u1, 4.3, gz - 8.0), gate_pt(u0, 4.3, gz - 8.0)]
        hi = [gate_pt(u0, -4.3, gz + 9.2), gate_pt(u1, -4.3, gz + 9.2),
              gate_pt(u1, 4.3, gz + 9.2), gate_pt(u0, 4.3, gz + 9.2)]
        mesh.prism(lo, hi, stone)
        # rusticated pilaster stacks on the approach face
        for k, zz in enumerate((-7.6, -3.4, 0.8, 5.0)):
            gbox(s * 6.05, 4.48, 1.05, 0.42, gz + zz,
                 gz + zz + (2.9 if k < 3 else 2.2), trim)
            gbox(s * 6.05, 4.70, 1.32, 0.20, gz + zz + 0.10,
                 gz + zz + (0.55 if k < 3 else 0.45), stone_dark)
        # pier cornice
        gbox(s * 6.05, 4.52, 1.55, 0.65, gz + 8.75, gz + 9.25, trim)
        # recessed niche between the pilaster and the pier edge
        _panel(mesh, *gate_pt(s * 7.85, 4.30, 0)[:2], gtx, gty, gnx, gny,
               [(-0.45, gz + 1.4), (0.45, gz + 1.4),
                (0.45, gz + 3.4), (-0.45, gz + 3.4)],
               0.02, -0.20, void)

    # 3b. Voussoir ring and the dark recessed opening (1.7 m behind the facade).
    arch_w, spring = 5.8, gz + 4.4
    _panel(mesh, gx, gy, gtx, gty, gnx, gny,
           _arch_outline(arch_w - 0.30, gz - 0.2, spring, 9), 2.20, 1.20, void)
    for i in range(11):
        a = math.pi * i / 10
        u = arch_w * 0.5 * math.cos(a)
        zz = spring + arch_w * 0.5 * math.sin(a)
        gbox(u, 4.34, 0.62, 0.50, zz - 0.30, zz + 0.30, trim)

    # 3c. Wall above the arch, cornice, tall attic, inscription and broken pediment.
    gbox(0.0, 0.0, 18.4, 8.6, gz + 7.5, gz + 9.40, stone)
    gbox(0.0, 0.0, 18.7, 8.7, gz + 9.20, gz + 9.55, trim)
    gbox(0.0, 0.0, 13.0, 6.4, gz + 9.55, gz + 12.20, stone)
    _panel(mesh, *gate_pt(0, 3.20, 0)[:2], gtx, gty, gnx, gny,
           [(-2.2, gz + 10.05), (2.2, gz + 10.05),
            (2.2, gz + 10.95), (-2.2, gz + 10.95)], 0.02, -0.16, void)
    gbox(0.0, 3.24, 5.0, 0.22, gz + 10.97, gz + 11.10, trim)
    gbox(0.0, 3.24, 4.4, 0.22, gz + 9.90, gz + 10.02, trim)
    # scrolled volutes flanking the attic
    for s in (-1.0, 1.0):
        gbox(s * 5.7, 2.6, 2.9, 1.9, gz + 11.75, gz + 12.25, trim)
        gbox(s * 6.9, 2.6, 1.5, 1.5, gz + 12.25, gz + 12.62, trim)
    # segmental pediment; the model apex stays at exactly +11.0 m.
    lo_pd = [gate_pt(-6.2, -2.6, gz + 12.45), gate_pt(6.2, -2.6, gz + 12.45),
             gate_pt(6.2, 3.1, gz + 12.45), gate_pt(-6.2, 3.1, gz + 12.45)]
    hi_pd = [gate_pt(-2.4, 0.2, gz + 14.2), gate_pt(2.4, 0.2, gz + 14.2),
             gate_pt(2.4, 1.5, gz + 14.2), gate_pt(-2.4, 1.5, gz + 14.2)]
    mesh.prism(lo_pd, hi_pd, stone)

    # 3d. Ditch bridge: three piers, two arches, deck, parapets and coping.
    bridge_len = 22.0
    by0 = 4.36
    by1 = by0 + bridge_len
    bz_deck = gz + 1.7
    lo_b = [gate_pt(-3.6, by0, bz_deck - 0.55), gate_pt(3.6, by0, bz_deck - 0.55),
            gate_pt(3.6, by1, bz_deck - 0.55), gate_pt(-3.6, by1, bz_deck - 0.55)]
    hi_b = [gate_pt(-3.6, by0, bz_deck), gate_pt(3.6, by0, bz_deck),
            gate_pt(3.6, by1, bz_deck), gate_pt(-3.6, by1, bz_deck)]
    mesh.prism(lo_b, hi_b, stone_mid)
    piers = (8.0, 14.0, 20.0)
    for pv in piers:
        gbox(0.0, pv, 6.0, 2.2, gz - 13.0, bz_deck - 0.5, stone_dark)
        gbox(0.0, pv, 6.6, 2.7, bz_deck - 1.35, bz_deck - 1.0, trim)
    for a0, a1 in ((8.0, 14.0), (14.0, 20.0)):
        mid = (a0 + a1) * 0.5
        span = abs(a1 - a0) - 2.2
        for side in (-1.0, 1.0):
            outline = [(u + mid, z) for u, z in
                       _arch_outline(span, gz - 4.5, bz_deck - 2.4, 7)]
            _panel(mesh, gx, gy, gnx, gny, gtx * side, gty * side,
                   outline, 3.60, 3.05, void)
    # parapet walls with coping on both deck edges
    for side in (-1.0, 1.0):
        u = side * 3.45
        lo_r = [gate_pt(u - 0.35, by0, bz_deck), gate_pt(u + 0.35, by0, bz_deck),
                gate_pt(u + 0.35, by1, bz_deck), gate_pt(u - 0.35, by1, bz_deck)]
        hi_r = [gate_pt(u - 0.28, by0, bz_deck + 1.05),
                gate_pt(u + 0.28, by0, bz_deck + 1.05),
                gate_pt(u + 0.28, by1, bz_deck + 1.05),
                gate_pt(u - 0.28, by1, bz_deck + 1.05)]
        mesh.prism(lo_r, hi_r, stone)
        gbox(u, (by0 + by1) * 0.5, 0.72, bridge_len + 0.3,
             bz_deck + 1.05, bz_deck + 1.22, trim)
    # end landing / abutment
    gbox(0.0, by1 + 0.9, 7.6, 2.0, gz - 6.0, bz_deck + 0.10, stone_mid)


if __name__ == "__main__":
    export("mdina-walls", SIZE, build, grade=(26.27, -101.88))
