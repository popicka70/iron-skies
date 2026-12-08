"""Rila Monastery — mid-1944 state (spec 0010, R28).

The monastery of St Ivan of Rila in the Rila mountains (1,147 m): an irregular
pentagon of 22-24 m stone walls enclosing 8,800 m2, a 3,200 m2 courtyard, the
four-storey residential ranges (300 chambers), the five-domed church of the
Nativity of the Virgin (Pavel Ioanov, 1834-1837) and the 23 m Hrelyo tower
(1334-1335) with its 1844 belfry (UNESCO; bulgariamonasteries.com;
visitbulgaria.com). The pinned OSM way/432365600 is the walled complex: an
oriented envelope of 167.53 x 131.42 m at a long-edge bearing of 215.30 deg.

Mid-1944: the monastery stood intact and active throughout the war; the model
is the standing National-Revival complex with its red-and-white banded church,
green copper domes, red-tile residential roofs and the Hrelyo tower. Plain
monastic exterior, no regime insignia.

Colour references (CC0 and PD, shape/colour only): "Rila Monastry at Sunset in
the Summer.jpg" (CC0) and "Le monastere de Rila (Bulgarie) (Baumfeld) -
btv1b53251509k.jpg" (BnF, public domain). Model and precinct are protected
project assets (ADR-0015).

Coordinate frame (model_heading_deg = 215.3028):
  +X  bears 215.3 deg (SW, along the OSM long edge)
  +Y  bears 125.3 deg (SE)
  +Z  up from Grade (valley floor, GLO-90 ~1,147 m MSL)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_rila_monastery.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (167.53, 131.42)

# Outer wall outline in the OBB frame (OSM way/432365600, metres).
RING = [[83.77, 34.84], [67.52, 65.11], [4.84, 65.59], [-4.22, 65.71],
        [-4.29, 63.31], [-53.61, 62.6], [-74.76, 62.71], [-74.51, 65.24],
        [-83.71, 65.71], [-83.77, 49.9], [-77.16, 49.61], [-79.72, -16.46],
        [-77.61, -16.6], [-81.37, -56.06], [-83.08, -55.9], [-83.46, -59.68],
        [-62.49, -62.33], [-62.45, -65.71], [-55.17, -65.6], [-55.04, -59.98],
        [-0.25, -33.74], [0.91, -36.12], [10.83, -30.75], [9.46, -28.69],
        [44.72, -6.83], [60.61, 17.98], [69.11, 27.74], [83.77, 34.84]]
# Delaunay triangulation of RING (fills the walled plan for the fit check).
FILL = [[[-83.71, 65.71], [-83.77, 49.9], [-74.76, 62.71]],
        [[-83.71, 65.71], [-74.76, 62.71], [-74.51, 65.24]],
        [[-4.22, 65.71], [-4.29, 63.31], [4.84, 65.59]],
        [[67.52, 65.11], [4.84, 65.59], [60.61, 17.98]],
        [[67.52, 65.11], [60.61, 17.98], [69.11, 27.74]],
        [[67.52, 65.11], [69.11, 27.74], [83.77, 34.84]],
        [[44.72, -6.83], [60.61, 17.98], [4.84, 65.59]],
        [[44.72, -6.83], [4.84, 65.59], [-4.29, 63.31]],
        [[44.72, -6.83], [-4.29, 63.31], [9.46, -28.69]],
        [[10.83, -30.75], [9.46, -28.69], [0.91, -36.12]],
        [[0.91, -36.12], [9.46, -28.69], [-0.25, -33.74]],
        [[-55.17, -65.6], [-55.04, -59.98], [-62.49, -62.33]],
        [[-55.17, -65.6], [-62.49, -62.33], [-62.45, -65.71]],
        [[-83.46, -59.68], [-62.49, -62.33], [-81.37, -56.06]],
        [[-83.46, -59.68], [-81.37, -56.06], [-83.08, -55.9]],
        [[-83.77, 49.9], [-77.16, 49.61], [-74.76, 62.71]],
        [[-74.76, 62.71], [-77.16, 49.61], [-53.61, 62.6]],
        [[-53.61, 62.6], [-77.16, 49.61], [-77.61, -16.6]],
        [[-53.61, 62.6], [-77.61, -16.6], [-0.25, -33.74]],
        [[-53.61, 62.6], [-0.25, -33.74], [-4.29, 63.31]],
        [[-4.29, 63.31], [-0.25, -33.74], [9.46, -28.69]],
        [[-0.25, -33.74], [-77.61, -16.6], [-55.04, -59.98]],
        [[-55.04, -59.98], [-77.61, -16.6], [-81.37, -56.06]],
        [[-55.04, -59.98], [-81.37, -56.06], [-62.49, -62.33]],
        [[-79.72, -16.46], [-77.61, -16.6], [-77.16, 49.61]]]

OUTLINE = RING[:-1]
N = len(OUTLINE)


def _inside_outline(x, y, margin=0.12):
    """Point-in-polygon with a small boundary margin (roof containment)."""
    inside = False
    nearest = math.inf
    for i in range(N):
        x1, y1 = OUTLINE[i]
        x2, y2 = OUTLINE[(i + 1) % N]
        if (y1 > y) != (y2 > y):
            if x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy
        t = 0.0 if length2 == 0.0 else max(
            0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / length2))
        nearest = min(nearest, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
    return inside and nearest >= margin


def _unit_edge(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    return (dx / length, dy / length), (-dy / length, dx / length), length


def _point_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0.0 else max(
        0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _miter_point(i, roof):
    p0, p1, p2 = OUTLINE[(i - 1) % N], OUTLINE[i], OUTLINE[(i + 1) % N]
    e1, n1, _ = _unit_edge(p0, p1)
    e2, n2, _ = _unit_edge(p1, p2)
    a1 = (p1[0] + n1[0] * roof, p1[1] + n1[1] * roof)
    a2 = (p1[0] + n2[0] * roof, p1[1] + n2[1] * roof)
    det = e1[0] * (-e2[1]) - e1[1] * (-e2[0])
    if abs(det) < 1e-9:
        miter = (0.5 * (a1[0] + a2[0]), 0.5 * (a1[1] + a2[1]))
    else:
        bx, by = a2[0] - a1[0], a2[1] - a1[1]
        t = (bx * (-e2[1]) - by * (-e2[0])) / det
        miter = (a1[0] + t * e1[0], a1[1] + t * e1[1])
    dx, dy = miter[0] - p1[0], miter[1] - p1[1]
    length = math.hypot(dx, dy)
    limit = 2.2 * roof
    if length > limit:
        miter = (p1[0] + dx / length * limit, p1[1] + dy / length * limit)
        length = limit
    for frac in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.12,
                 0.06, 0.03):
        qx = p1[0] + (miter[0] - p1[0]) * frac
        qy = p1[1] + (miter[1] - p1[1]) * frac
        if _inside_outline(qx, qy):
            return qx, qy, min(1.0, length * frac / roof)
    return p1[0], p1[1], 0.0


def _concave_point(i, roof):
    p0, p1, p2 = OUTLINE[(i - 1) % N], OUTLINE[i], OUTLINE[(i + 1) % N]
    _, n1, _ = _unit_edge(p0, p1)
    _, n2, _ = _unit_edge(p1, p2)
    bx, by = n1[0] + n2[0], n1[1] + n2[1]
    length = math.hypot(bx, by)
    if length < 1e-9:
        return p1[0], p1[1], 0.0
    bx, by = bx / length, by / length
    for distance in (roof, 0.7 * roof, 0.4 * roof, 0.2 * roof, 0.3, 0.15):
        for direction in (1.0, -1.0):
            qx = p1[0] + direction * bx * distance
            qy = p1[1] + direction * by * distance
            if _inside_outline(qx, qy, 0.1):
                return qx, qy, min(1.0, distance / roof)
    return p1[0], p1[1], 0.0


def _roof_inner_ring():
    """Continuous inset ridge, kept inside the walled ring.

    The plain 8.5 m offset folds through the narrow gate-wing recesses and
    lifts the tiled roof outside the curtain corners (round-1 flaps). The
    offset is capped by each vertex's clearance to a non-adjacent edge, then
    mitred (convex) or stepped inward along the interior bisector (concave).
    """
    roof = 8.5
    inner = []
    for i in range(N):
        clearance = min(_point_segment(OUTLINE[i], OUTLINE[j],
                                      OUTLINE[(j + 1) % N])
                        for j in range(N)
                        if j not in ((i - 1) % N, i))
        offset = min(roof, 0.55 * clearance)
        ax, ay = OUTLINE[(i - 1) % N]
        bx, by = OUTLINE[i]
        cx, cy = OUTLINE[(i + 1) % N]
        convex = (bx - ax) * (cy - by) - (by - ay) * (cx - bx) > 0.0
        if convex:
            inner.append(_miter_point(i, offset))
        else:
            inner.append(_concave_point(i, offset))
    return inner


ROOF_INNER = _roof_inner_ring()


def _quad(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0,
            mat, top=top)


def _cyl(m, cx, cy, r, z0, z1, segs, mat):
    lo = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _dome(m, cx, cy, r, z0, height, segs, rings, mat):
    levels = []
    for k in range(rings + 1):
        phi = 0.5 * math.pi * k / rings
        levels.append((z0 + height * math.sin(phi), max(0.05, r * math.cos(phi))))
    levels.append((z0 + height, 0.05))
    rings_v = [[(cx + r2 * math.cos(math.tau * i / segs),
                 cy + r2 * math.sin(math.tau * i / segs), z)
                for i in range(segs)] for z, r2 in levels]
    start = len(m.verts)
    for ring in rings_v:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings_v) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j,
                          (k + 1) * segs + i))
    faces.append(tuple(reversed(range(segs))))
    top = (len(rings_v) - 1) * segs
    faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=True)


AREA2 = sum(RING[i][0] * RING[i + 1][1] - RING[i + 1][0] * RING[i][1]
            for i in range(len(RING) - 1))
SIGN = 1.0 if AREA2 > 0 else -1.0


def _edge_frame(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    nx, ny = -uy * SIGN, ux * SIGN  # inward
    return ux, uy, nx, ny, length


def _edge_box(m, a, b, t0, t1, in0, in1, z0, z1, mat, *,
              top0=None, top1=None):
    """Oriented box hugging an edge; ``in*`` are inward offsets from the ring."""
    ux, uy, nx, ny, length = _edge_frame(a, b)
    ox, oy = a

    def pt(t, ins):
        return (ox + ux * t + nx * ins, oy + uy * t + ny * ins)

    t0, t1 = max(0.0, min(length, t0)), max(0.0, min(length, t1))
    if t1 - t0 < 0.05:
        return
    lo = [pt(t0, in0), pt(t1, in0), pt(t1, in1), pt(t0, in1)]
    hi = [pt(t0, top0 if top0 is not None else in0),
          pt(t1, top0 if top0 is not None else in0),
          pt(t1, top1 if top1 is not None else in1),
          pt(t0, top1 if top1 is not None else in1)]
    m.prism([(x, y, z0) for x, y in lo], [(x, y, z1) for x, y in hi], mat)


def _arched_panel(m, cx, cy, ux, uy, nx, ny, width, z0, z_spring,
                  proj0, proj1, mat, segs=6):
    """Rectangular panel with a semicircular head, extruded from proj0 to proj1."""
    hw = 0.5 * width
    outline = [(-hw, z0), (hw, z0), (hw, z_spring)]
    for i in range(1, segs):
        a = math.pi * i / segs
        outline.append((hw * math.cos(a), z_spring + hw * math.sin(a)))
    outline.append((-hw, z_spring))
    outline.reverse()

    def layer(proj):
        return [(cx + ux * u + nx * proj, cy + uy * u + ny * proj, z)
                for u, z in outline]

    m.prism(layer(proj0), layer(proj1), mat)


def build(m, lod):
    stone = material("Warm monastery stone", (0.26, 0.24, 0.20), 0.92)
    stone_dark = material("Weathered footing stone", (0.19, 0.175, 0.15), 0.94)
    stone_light = material("Dressed course stone", (0.34, 0.315, 0.27), 0.88)
    whitewash = material("Whitewashed plaster", (0.52, 0.50, 0.45), 0.86)
    brick = material("Red-brown brick band", (0.17, 0.06, 0.04), 0.88)
    tile = material("Deep red tile roof", (0.16, 0.055, 0.036), 0.84)
    copper = material("Weathered copper dome", (0.11, 0.27, 0.20), 0.72)
    timber = material("Dark timber gallery", (0.20, 0.12, 0.07), 0.86)
    shutter = material("Painted wood shutter", (0.14, 0.085, 0.05), 0.88)
    void = material("Window void", (0.035, 0.035, 0.04), 0.95)

    z_base = -8.0
    z_wall = -50.0   # the walled close is rigid on the valley slope
    # Hidden fit fill (buried in the valley floor; not a visible apron).
    for tri in FILL:
        base = len(m.verts)
        m.verts.extend([(x, y, -30.0) for x, y in tri])
        m.add_faces(base, [(0, 1, 2)], stone)

    # ---- 1. Perimeter wall/ranges: courses, pilasters, bay windows ----
    edge_count = len(RING) - 1
    wall_in = 0.30          # structural wall face sits just inside the OSM ring
    depth = 7.6             # residential range depth (keeps concave corners tight)
    for i in range(edge_count):
        a, b = RING[i], RING[i + 1]
        ux, uy, nx, ny, length = _edge_frame(a, b)
        if length < 0.5:
            continue
        # Stepped stone-course plinth, flush at the ring at the bottom.
        _edge_box(m, a, b, 0.0, length, 0.0, wall_in + depth, z_wall, 0.55,
                  stone_dark)
        _edge_box(m, a, b, 0.0, length, 0.10, wall_in + depth, 0.55, 0.98,
                  stone)
        _edge_box(m, a, b, 0.0, length, 0.20, wall_in + depth, 0.98, 1.38,
                  stone_light)
        # Main residential range wall, recessed behind the pilaster plane.
        _edge_box(m, a, b, 0.0, length, wall_in, wall_in + depth, 1.38, 19.5,
                  stone)
        # Pitched red-tile roof, rising inward from the wall head. The inner
        # ridge is precomputed inside the ring, so it cannot lift outside the
        # fortification corner wings (the round-1 mitre protrusions).
        x0, y0 = a
        x1, y1 = b
        ia = ROOF_INNER[i]
        ib = ROOF_INNER[(i + 1) % edge_count]
        za = 19.5 + 2.5 * ia[2]
        zb = 19.5 + 2.5 * ib[2]
        base = len(m.verts)
        m.verts.extend([(x0, y0, 19.5), (x1, y1, 19.5),
                        (ib[0], ib[1], zb), (ia[0], ia[1], za)])
        m.add_faces(base, [(0, 1, 2), (0, 2, 3)], tile)

        if lod == 1 and length > 10.0:
            nwin = max(1, int(length // 5))
            for k in range(nwin):
                t = length * (k + 0.5) / nwin
                _edge_box(m, a, b, t - 0.55, t + 0.55, 0.04, 0.14,
                          8.1, 9.5, void)

        if lod == 0 and length > 8.0:
            nseg = max(1, int(round(length / 8.6)))
            # Vertical bay pilasters / buttresses, flush with the ring.
            for k in range(nseg + 1):
                t = min(max(length * k / nseg, 0.55), length - 0.55)
                _edge_box(m, a, b, t - 0.45, t + 0.45, 0.0, 0.55,
                          1.38, 18.1, stone_light)
                _edge_box(m, a, b, t - 0.62, t + 0.62, 0.0, 0.60,
                          18.1, 19.35, whitewash)
            # Four tiers of projecting window bays with sills and shutters.
            for k in range(nseg):
                t = length * (k + 0.5) / nseg
                if t < 1.45 or t > length - 1.45:
                    continue
                for z0, z1 in ((3.1, 5.3), (7.1, 9.3), (11.1, 13.3),
                               (15.1, 17.1)):
                    _edge_box(m, a, b, t - 1.0, t + 1.0, 0.06, wall_in + 0.06,
                              z0, z1, whitewash)
                    _edge_box(m, a, b, t - 1.12, t + 1.12, 0.0, wall_in + 0.08,
                              z0 - 0.16, z0, stone_light)
                    _edge_box(m, a, b, t - 1.12, t + 1.12, 0.0, wall_in + 0.08,
                              z1, z1 + 0.16, stone_light)
                    # Arched recessed pane on the bay face.
                    wx = x0 + ux * t + nx * wall_in
                    wy = y0 + uy * t + ny * wall_in
                    _arched_panel(m, wx, wy, ux, uy, -nx, -ny, 1.16,
                                  z0 + 0.28, z1 - 0.20, 0.20, 0.255,
                                  void, 5)
                    # Paired painted shutters framing the pane.
                    for s in (-1.0, 1.0):
                        _edge_box(m, a, b, t + s * 0.82 - 0.21,
                                  t + s * 0.82 + 0.21, 0.03, 0.11,
                                  z0 + 0.24, z1 - 0.18, shutter)
            # Tall articulated stone chimneys rising from the roof.
            if length > 15.0:
                for frac, rise in ((0.32, 22.8), (0.70, 24.4)):
                    t = length * frac
                    cxx = x0 + ux * t + nx * 4.6
                    cyy = y0 + uy * t + ny * 4.6
                    m.block(cxx, cyy, 16.0, 1.05, 1.05, rise - 16.0, stone)
                    m.block(cxx, cyy, rise, 1.35, 1.35, 0.42, whitewash)
                    m.block(cxx, cyy, rise + 0.42, 0.55, 0.55, 0.20, void)

    # ---- 2. Inner courtyard gallery: piers, arches, two timber galleries ----
    if lod == 0:
        for i in range(edge_count):
            a, b = RING[i], RING[i + 1]
            ux, uy, nx, ny, length = _edge_frame(a, b)
            if length < 12.0:
                continue
            n = max(2, int(length / 5.4))
            for k in range(n + 1):
                t = min(max(length * k / n, 0.4), length - 0.4)
                px = a[0] + ux * t + nx * (wall_in + depth)
                py = a[1] + uy * t + ny * (wall_in + depth)
                m.block(px, py, 1.0, 0.66, 0.66, 6.6, whitewash)
                m.block(px, py, 7.6, 0.86, 0.86, 0.30, stone_light)
            # Arched openings between the piers on the courtyard face.
            for k in range(n):
                t = length * (k + 0.5) / n
                px = a[0] + ux * t + nx * (wall_in + depth)
                py = a[1] + uy * t + ny * (wall_in + depth)
                _arched_panel(m, px, py, ux, uy, nx, ny, 2.6, 1.15, 3.9,
                              0.0, 0.045, void, 6)
                _arched_panel(m, px, py, ux, uy, nx, ny, 2.6, 5.0, 7.0,
                              0.0, 0.045, void, 6)
            for gz in (7.95, 11.35):
                m.beam((a[0] + nx * (wall_in + depth + 0.35),
                        a[1] + ny * (wall_in + depth + 0.35), gz),
                       (b[0] + nx * (wall_in + depth + 0.35),
                        b[1] + ny * (wall_in + depth + 0.35), gz),
                       0.42, timber, depth=0.55)
            # Second-floor gallery balusters.
            nb = max(2, int(length / 1.6))
            for k in range(nb):
                t = length * (k + 0.5) / nb
                px = a[0] + ux * t + nx * (wall_in + depth + 0.55)
                py = a[1] + uy * t + ny * (wall_in + depth + 0.55)
                m.block(px, py, 8.15, 0.14, 0.14, 0.40, timber)

    # ---- 3. Five-domed Church of the Nativity (banded red/white walls) ----
    cx, cy = 4.0, 8.0
    bw, bl = 20.0, 13.0
    # banded body: alternate 0.9 m stone/white and brick courses to 13 m
    z = 0.0
    band = 0
    while z < 13.0:
        h = min(0.9, 13.0 - z)
        mat = brick if band % 2 == 0 else whitewash
        _box(m, cx - bw / 2, cx + bw / 2, cy - bl / 2, cy + bl / 2, z, z + h, mat)
        z += h
        band += 1
    _box(m, cx - bw / 2 - 0.4, cx + bw / 2 + 0.4, cy - bl / 2 - 0.4,
         cy + bl / 2 + 0.4, 13.0, 13.8, whitewash)
    if lod == 0:
        # Corner pilasters and shallow wall pilasters (articulated masonry).
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                m.block(cx + sx * bw / 2, cy + sy * bl / 2, 0.0,
                        0.72, 0.72, 13.4, whitewash)
        for side in (-1.0, 1.0):
            for k in range(5):
                px = cx - bw / 2 + 2.5 + k * 3.75
                m.block(px, cy + side * (bl / 2 + 0.06), 0.0, 0.42, 0.24,
                        13.1, whitewash)
        # Two rows of arched windows on the long faces.
        for side in (-1.0, 1.0):
            for k in range(4):
                px = cx - 6.6 + k * 4.4
                _arched_panel(m, px, cy + side * (bl / 2 + 0.02), 1.0, 0.0,
                              0.0, side, 1.10, 4.2, 5.2, 0.0, 0.07, void, 5)
                _arched_panel(m, px, cy + side * (bl / 2 + 0.02), 1.0, 0.0,
                              0.0, side, 1.10, 8.1, 9.1, 0.0, 0.07, void, 5)
        # Three eastern apses with copper half-domes.
        for ay in (-4.4, 0.0, 4.4):
            _cyl(m, cx + bw / 2 + 1.35, cy + ay, 2.35, 0.0, 10.4,
                 13 if lod == 0 else 8, whitewash)
            _dome(m, cx + bw / 2 + 1.35, cy + ay, 2.35, 10.4, 2.4,
                  13 if lod == 0 else 8, 4, copper)
            for k in range(3):
                ang = -0.5 + k * 0.5
                axx = cx + bw / 2 + 1.35 + 2.37 * math.cos(ang)
                ayy = cy + ay + 2.37 * math.sin(ang)
                _box(m, axx - 0.22, axx + 0.22, ayy - 0.22, ayy + 0.22,
                     4.0, 7.6, void)
        # Western porch with three arched openings and a ribbed gable.
        px0, px1 = cx - bw / 2 - 3.2, cx - bw / 2 - 0.2
        _box(m, px0, px1, cy - 4.6, cy + 4.6, 0.0, 9.2, whitewash)
        m.prism([(px0, cy - 4.6, 9.2), (px1, cy - 4.6, 9.2),
                 (px1, cy + 4.6, 9.2), (px0, cy + 4.6, 9.2)],
                [(px0, cy, 11.6), (px1, cy, 11.6),
                 (px1, cy, 11.6), (px0, cy, 11.6)], tile)
        for oy in (-2.9, 0.0, 2.9):
            _arched_panel(m, px0 - 0.02, cy + oy, 0.0, 1.0, -1.0, 0.0,
                          1.55, 0.3, 4.2, 0.0, 0.08, void, 5)
        # Ribs across the porch gable.
        for k in range(5):
            m.beam((px0 + 0.3 + k * 0.6, cy - 4.6, 9.3),
                   (px0 + 0.3 + k * 0.6, cy, 11.5), 0.12, stone_light,
                   depth=0.12, sides=4)
    # five domes: central + four corner drums
    _cyl(m, cx, cy, 4.84, 13.8, 14.5, 24 if lod == 0 else 14, whitewash)
    _cyl(m, cx, cy, 4.6, 14.5, 20.5, 24 if lod == 0 else 14, whitewash)
    _cyl(m, cx, cy, 4.9, 20.5, 20.9, 24 if lod == 0 else 14, stone_light)
    _cyl(m, cx, cy, 4.9, 21.0, 21.8, 24 if lod == 0 else 14, brick)
    _dome(m, cx, cy, 4.6, 21.8, 6.2, 24 if lod == 0 else 14,
          8 if lod == 0 else 5, copper)
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8
            wx, wy = cx + 4.58 * math.cos(a), cy + 4.58 * math.sin(a)
            # Pilaster strips between the arched drum windows.
            pa = a + math.pi / 8
            pxx, pyy = cx + 4.62 * math.cos(pa), cy + 4.62 * math.sin(pa)
            m.block(pxx, pyy, 14.6, 0.34, 0.34, 5.7, whitewash)
            tx, ty = -math.sin(a), math.cos(a)
            _arched_panel(m, wx, wy, tx, ty, math.cos(a), math.sin(a), 1.15,
                          15.6, 18.5, 0.0, 0.055, void, 5)
    for sx, sy in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
        dx, dy = cx + sx * 8.0, cy + sy * 4.0
        _cyl(m, dx, dy, 2.44, 13.8, 14.4, 16 if lod == 0 else 10, whitewash)
        _cyl(m, dx, dy, 2.3, 14.4, 18.6, 16 if lod == 0 else 10, whitewash)
        if lod == 0:
            for k in range(6):
                a = math.tau * k / 6
                m.block(dx + 2.36 * math.cos(a), dy + 2.36 * math.sin(a),
                        15.0, 0.24, 0.24, 3.2, whitewash)
                _arched_panel(m, dx + 2.32 * math.cos(a),
                              dy + 2.32 * math.sin(a),
                              -math.sin(a), math.cos(a),
                              math.cos(a), math.sin(a), 0.66, 15.3, 17.4,
                              0.0, 0.045, void, 4)
        _dome(m, dx, dy, 2.3, 18.6, 3.2, 16 if lod == 0 else 10,
              5 if lod == 0 else 4, copper)

    # ---- 4. Hrelyo tower and 1844 belfry ----
    tx, ty = cx - 15.0, cy + 9.0
    _box(m, tx - 4.0, tx + 4.0, ty - 4.0, ty + 4.0, z_base, 18.4, stone)
    _box(m, tx - 4.15, tx + 4.15, ty - 4.15, ty + 4.15, 10.4, 10.9, stone_light)
    _box(m, tx - 4.15, tx + 4.15, ty - 4.15, ty + 4.15, 17.6, 18.1, stone_light)
    # Corbelled machicolation ring and crenellated parapet.
    if lod == 0:
        for k in range(7):
            off = -3.6 + k * 1.2
            for sx, sy in ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)):
                m.block(tx + sx * 3.9 + (off if sy else 0.0),
                        ty + sy * 3.9 + (off if sx else 0.0), 17.9,
                        0.65 if sy else 0.9, 0.9 if sy else 0.65, 0.75, stone)
        _box(m, tx - 4.45, tx + 4.45, ty - 4.45, ty + 4.45, 18.65, 19.9, stone)
        for k in range(7):
            off = -3.9 + k * 1.3
            for sx, sy in ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)):
                m.block(tx + sx * 4.36 + (off if sy else 0.0),
                        ty + sy * 4.36 + (off if sx else 0.0), 19.9,
                        0.55 if sy else 0.75, 0.75 if sy else 0.55, 0.9, stone)
    else:
        _box(m, tx - 4.3, tx + 4.3, ty - 4.3, ty + 4.3, 17.9, 19.9, stone)
    # Arched belfry stage and conical copper cap.
    _box(m, tx - 3.6, tx + 3.6, ty - 3.6, ty + 3.6, 19.9, 23.4, whitewash)
    if lod == 0:
        for ox in (-2.1, 2.1):
            _arched_panel(m, tx + ox, ty - 3.62, 1.0, 0.0, 0.0, -1.0, 1.35,
                          20.2, 22.0, 0.0, 0.07, void, 5)
            _arched_panel(m, tx + ox, ty + 3.62, 1.0, 0.0, 0.0, 1.0, 1.35,
                          20.2, 22.0, 0.0, 0.07, void, 5)
            _arched_panel(m, tx - 3.62, ty + ox, 0.0, 1.0, -1.0, 0.0, 1.35,
                          20.2, 22.0, 0.0, 0.07, void, 5)
            _arched_panel(m, tx + 3.62, ty + ox, 0.0, 1.0, 1.0, 0.0, 1.35,
                          20.2, 22.0, 0.0, 0.07, void, 5)
    _box(m, tx - 3.9, tx + 3.9, ty - 3.9, ty + 3.9, 23.3, 23.7, stone_light)
    _cyl(m, tx, ty, 2.35, 23.7, 24.3, 12 if lod == 0 else 8, whitewash)
    _dome(m, tx, ty, 2.2, 24.3, 3.0, 12 if lod == 0 else 8,
          5 if lod == 0 else 3, copper)
    # 1844 belfry attached to the tower's west side.
    bx0, bx1 = tx - 7.0, tx - 4.0
    _box(m, bx0, bx1, ty - 2.35, ty + 2.35, z_base, 19.0, whitewash)
    _box(m, bx0 - 0.2, bx1 + 0.2, ty - 2.55, ty + 2.55, 19.0, 19.5,
         stone_light)
    _box(m, bx0 + 0.2, bx1 - 0.2, ty - 2.15, ty + 2.15, 19.5, 25.0, whitewash)
    if lod == 0:
        for oy in (-1.15, 1.15):
            _arched_panel(m, bx0 + 0.18, ty + oy, 0.0, 1.0, -1.0, 0.0, 1.15,
                          20.0, 22.6, 0.0, 0.07, void, 5)
        _box(m, bx0 + 0.35, bx1 - 0.35, ty - 2.35, ty + 2.35, 24.9, 25.2,
             stone_light)
    _dome(m, 0.5 * (bx0 + bx1), ty, 1.65, 25.0, 2.3, 10 if lod == 0 else 6,
          4 if lod == 0 else 3, copper)

    # ---- 5. Gate porches on the north wall (kept inside the ring) ----
    _box(m, -4.05, 4.05, 61.0, 65.35, z_wall, 18.0, stone)
    _box(m, -4.35, 4.35, 60.6, 65.5, 17.3, 18.3, whitewash)
    if lod == 0:
        _arched_panel(m, 0.0, 65.35, 1.0, 0.0, 0.0, 1.0, 4.6, 0.0, 5.4,
                      -0.06, 0.02, void, 6)
        _box(m, -4.15, 4.15, 60.7, 65.3, 18.3, 20.2, tile)
        _box(m, -4.4, -3.9, 60.7, 65.4, 18.0, 18.4, stone_light)
        _box(m, 3.9, 4.4, 60.7, 65.4, 18.0, 18.4, stone_light)


if __name__ == "__main__":
    export("rila-monastery", SIZE, build, grade=(0.0, 0.0))
