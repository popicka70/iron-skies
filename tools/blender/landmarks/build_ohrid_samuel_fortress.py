"""Samuel's Fortress (Ohrid citadel) — mid-1944 ruin (spec 0010, R28).

The citadel of Tsar Samuel's fortress on the Ohrid hill. The mapped citadel
(OSM way/34093752) is an oriented envelope of 169.90 x 129.63 m; its preserved
walls were recorded at 10-18 m high with 18 defence towers and four gates
(Ohrid UNESCO volume; muzejohrid.mk). The 2000-2003 campaign "completely
restored" the walls and added entirely new battlements where none had survived
(muzejohrid.mk; Wikipedia). The mid-1944 state is therefore the pre-restoration
ruin: broken, uneven wall heads, open tower stumps, no reconstructed
crenellations. Modelled plain, no flags.

Colour reference (PD, shape only): "Ohrid Fortress 1918 Foto.jpg" (1918,
public domain). The post-2002 CC BY photographs were consulted for the wall
line only, not for the reconstructed battlements. Model and precinct are
protected project assets (ADR-0015).

Coordinate frame (model_heading_deg = 353.8936):
  +X  bears 353.9 deg (N), +Y bears 83.9 deg (E), +Z up from Grade.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_ohrid_samuel_fortress.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (169.90, 129.63)

RING = [[-37.74, 64.82], [-43.91, 62.17], [-41.56, 56.63], [-49.99, 51.59], [-51.66, 50.4], [-53.17, 48.55], [-63.03, 34.73], [-65.96, 37.15], [-68.21, 34.42], [-65.28, 31.99], [-70.97, 24.38], [-75.54, 17.32], [-80.56, 9.1], [-84.16, 9.78], [-84.95, 5.56], [-81.34, 4.88], [-82.04, 0.32], [-82.04, -3.98], [-81.39, -9.54], [-80.32, -14.98], [-79.26, -18.98], [-77.31, -22.86], [-82.93, -26.44], [-82.57, -29.3], [-80.39, -30.93], [-78.61, -29.81], [-76.85, -32.6], [-75.11, -35.33], [-76.87, -36.46], [-76.34, -39.14], [-73.9, -40.68], [-68.29, -37.1], [-63.87, -42.04], [-60.82, -44.9], [-56.78, -48.16], [-53.39, -50.24], [-49.11, -52.17], [-51.0, -55.88], [-47.21, -57.81], [-45.32, -54.1], [-36.46, -55.94], [-25.23, -57.58], [-16.46, -58.09], [-15.24, -62.32], [-10.39, -60.91], [-11.62, -56.68], [-6.06, -53.02], [1.21, -47.11], [21.15, -54.12], [27.9, -56.85], [26.84, -57.94], [26.22, -59.33], [26.1, -60.84], [26.5, -62.31], [27.39, -63.55], [28.63, -64.42], [30.1, -64.82], [31.6, -64.68], [32.98, -64.05], [33.98, -63.09], [34.63, -61.86], [34.87, -60.5], [34.67, -59.13], [41.66, -59.69], [57.29, -59.03], [63.8, -58.65], [78.18, -57.82], [83.28, -57.56], [84.95, -52.29], [80.88, -48.74], [76.26, -50.82], [73.49, -45.15], [63.4, -24.33], [55.8, -16.59], [38.01, -0.71], [32.8, 3.87], [32.19, 4.42], [30.89, 6.41], [29.82, 9.22], [28.87, 13.54], [28.1, 18.48], [27.61, 24.28], [27.54, 29.24], [29.52, 61.31], [17.09, 63.6], [3.91, 64.82], [-9.78, 64.52], [-19.23, 64.07], [-25.64, 63.3], [-35.38, 59.26], [-37.74, 64.82]]
FILL = [[[-43.91, 62.17], [-41.56, 56.63], [-35.38, 59.26]], [[-43.91, 62.17], [-35.38, 59.26], [-37.74, 64.82]], [[3.91, 64.82], [-9.78, 64.52], [27.54, 29.24]], [[3.91, 64.82], [27.54, 29.24], [17.09, 63.6]], [[17.09, 63.6], [27.54, 29.24], [29.52, 61.31]], [[84.95, -52.29], [80.88, -48.74], [78.18, -57.82]], [[84.95, -52.29], [78.18, -57.82], [83.28, -57.56]], [[31.6, -64.68], [32.98, -64.05], [33.98, -63.09]], [[31.6, -64.68], [33.98, -63.09], [34.63, -61.86]], [[31.6, -64.68], [34.63, -61.86], [27.39, -63.55]], [[31.6, -64.68], [27.39, -63.55], [28.63, -64.42]], [[31.6, -64.68], [28.63, -64.42], [30.1, -64.82]], [[-15.24, -62.32], [-10.39, -60.91], [-16.46, -58.09]], [[-47.21, -57.81], [-45.32, -54.1], [-49.11, -52.17]], [[-47.21, -57.81], [-49.11, -52.17], [-51.0, -55.88]], [[-76.34, -39.14], [-73.9, -40.68], [-75.11, -35.33]], [[-76.34, -39.14], [-75.11, -35.33], [-76.87, -36.46]], [[-82.57, -29.3], [-80.39, -30.93], [-78.61, -29.81]], [[-82.57, -29.3], [-78.61, -29.81], [-82.93, -26.44]], [[-82.93, -26.44], [-78.61, -29.81], [-77.31, -22.86]], [[-84.95, 5.56], [-81.34, 4.88], [-80.56, 9.1]], [[-84.95, 5.56], [-80.56, 9.1], [-84.16, 9.78]], [[-68.21, 34.42], [-65.28, 31.99], [-63.03, 34.73]], [[-68.21, 34.42], [-63.03, 34.73], [-65.96, 37.15]], [[-51.66, 50.4], [-53.17, 48.55], [-49.99, 51.59]], [[-49.99, 51.59], [-53.17, 48.55], [-41.56, 56.63]], [[-41.56, 56.63], [-53.17, 48.55], [-63.03, 34.73]], [[-41.56, 56.63], [-63.03, 34.73], [28.1, 18.48]], [[-41.56, 56.63], [28.1, 18.48], [-35.38, 59.26]], [[-35.38, 59.26], [28.1, 18.48], [27.61, 24.28]], [[-35.38, 59.26], [27.61, 24.28], [-19.23, 64.07]], [[-35.38, 59.26], [-19.23, 64.07], [-25.64, 63.3]], [[-19.23, 64.07], [27.61, 24.28], [-9.78, 64.52]], [[-9.78, 64.52], [27.61, 24.28], [27.54, 29.24]], [[55.8, -16.59], [38.01, -0.71], [21.15, -54.12]], [[55.8, -16.59], [21.15, -54.12], [27.9, -56.85]], [[55.8, -16.59], [27.9, -56.85], [34.67, -59.13]], [[55.8, -16.59], [34.67, -59.13], [41.66, -59.69]], [[55.8, -16.59], [41.66, -59.69], [63.4, -24.33]], [[63.4, -24.33], [41.66, -59.69], [57.29, -59.03]], [[63.4, -24.33], [57.29, -59.03], [73.49, -45.15]], [[80.88, -48.74], [76.26, -50.82], [78.18, -57.82]], [[78.18, -57.82], [76.26, -50.82], [63.8, -58.65]], [[63.8, -58.65], [76.26, -50.82], [73.49, -45.15]], [[63.8, -58.65], [73.49, -45.15], [57.29, -59.03]], [[34.63, -61.86], [34.87, -60.5], [34.67, -59.13]], [[34.63, -61.86], [34.67, -59.13], [27.39, -63.55]], [[27.39, -63.55], [34.67, -59.13], [26.22, -59.33]], [[27.39, -63.55], [26.22, -59.33], [26.1, -60.84]], [[27.39, -63.55], [26.1, -60.84], [26.5, -62.31]], [[-10.39, -60.91], [-11.62, -56.68], [-16.46, -58.09]], [[-16.46, -58.09], [-11.62, -56.68], [-6.06, -53.02]], [[-16.46, -58.09], [-6.06, -53.02], [-25.23, -57.58]], [[-25.23, -57.58], [-6.06, -53.02], [1.21, -47.11]], [[-25.23, -57.58], [1.21, -47.11], [-36.46, -55.94]], [[-36.46, -55.94], [1.21, -47.11], [-63.87, -42.04]], [[-36.46, -55.94], [-63.87, -42.04], [-49.11, -52.17]], [[-36.46, -55.94], [-49.11, -52.17], [-45.32, -54.1]], [[-49.11, -52.17], [-63.87, -42.04], [-60.82, -44.9]], [[-49.11, -52.17], [-60.82, -44.9], [-56.78, -48.16]], [[-49.11, -52.17], [-56.78, -48.16], [-53.39, -50.24]], [[-73.9, -40.68], [-68.29, -37.1], [-75.11, -35.33]], [[-75.11, -35.33], [-68.29, -37.1], [-76.85, -32.6]], [[-78.61, -29.81], [-76.85, -32.6], [-77.31, -22.86]], [[-77.31, -22.86], [-76.85, -32.6], [-68.29, -37.1]], [[-77.31, -22.86], [-68.29, -37.1], [-70.97, 24.38]], [[-77.31, -22.86], [-70.97, 24.38], [-75.54, 17.32]], [[-77.31, -22.86], [-75.54, 17.32], [-81.39, -9.54]], [[-77.31, -22.86], [-81.39, -9.54], [-80.32, -14.98]], [[-77.31, -22.86], [-80.32, -14.98], [-79.26, -18.98]], [[-81.39, -9.54], [-75.54, 17.32], [-82.04, -3.98]], [[-82.04, -3.98], [-75.54, 17.32], [-81.34, 4.88]], [[-82.04, -3.98], [-81.34, 4.88], [-82.04, 0.32]], [[-81.34, 4.88], [-75.54, 17.32], [-80.56, 9.1]], [[-70.97, 24.38], [-68.29, -37.1], [1.21, -47.11]], [[-70.97, 24.38], [1.21, -47.11], [-65.28, 31.99]], [[-65.28, 31.99], [1.21, -47.11], [-63.03, 34.73]], [[-63.03, 34.73], [1.21, -47.11], [28.87, 13.54]], [[-63.03, 34.73], [28.87, 13.54], [28.1, 18.48]], [[38.01, -0.71], [32.8, 3.87], [1.21, -47.11]], [[38.01, -0.71], [1.21, -47.11], [21.15, -54.12]], [[1.21, -47.11], [32.8, 3.87], [32.19, 4.42]], [[1.21, -47.11], [32.19, 4.42], [30.89, 6.41]], [[1.21, -47.11], [30.89, 6.41], [29.82, 9.22]], [[1.21, -47.11], [29.82, 9.22], [28.87, 13.54]], [[1.21, -47.11], [-68.29, -37.1], [-63.87, -42.04]], [[27.9, -56.85], [26.84, -57.94], [26.22, -59.33]], [[27.9, -56.85], [26.22, -59.33], [34.67, -59.13]]]


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _cyl(m, cx, cy, r, z0, z1, segs, mat):
    lo = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _quad(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)



def _cylin(m, cx, cy, r, z0, z1, segs, mat):
    _cyl(m, cx, cy, r, z0, z1, segs, mat)


def _arch(m, x0, y0, x1, y1, z0, r, mat, lod, *, span=2.4):
    """A broken semicircular voussoir arch standing in the gate face."""
    n = 5 if lod == 0 else 3
    for i in range(n):
        a0 = math.pi * i / n
        a1 = math.pi * (i + 1) / n
        p0 = (x0 + span * 0.5 * math.cos(a0), z0 + r * math.sin(a0))
        p1 = (x0 + span * 0.5 * math.cos(a1), z0 + r * math.sin(a1))
        m.beam((x0 + (p0[0] - x0), y0, p0[1]), (x0 + (p1[0] - x0), y0, p1[1]),
               0.30, mat)
    # Jambs.
    m.beam((x0 - span * 0.5, y0, z0), (x0 - span * 0.5, y0, z0 - 3.0), 0.30, mat)
    m.beam((x0 + span * 0.5, y0, z0), (x0 + span * 0.5, y0, z0 - 3.0), 0.30, mat)


def _ruin_stub(m, x0, y0, x1, y1, z0, h, thick, mat, lod, *, jag=0.35):
    """A ground-attached low ruined wall/foundation stub inside the citadel."""
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 0.5:
        return
    ux, uy = dx / length, dy / length
    nx, ny = -uy * thick * 0.5, ux * thick * 0.5
    n = max(1, int(length / 2.2)) if lod < 2 else 1
    for k in range(n):
        t0, t1 = k / n, (k + 1) / n
        ax, ay = x0 + dx * t0, y0 + dy * t0
        bx, by = x0 + dx * t1, y0 + dy * t1
        zz = h + (jag if (k * 3 + int(length)) % 4 == 0 else 0.0)
        m.prism([(ax - nx, ay - ny, z0), (bx - nx, by - ny, z0),
                 (bx + nx, by + ny, z0), (ax + nx, ay + ny, z0)],
                [(ax - nx, ay - ny, zz), (bx - nx, by - ny, zz),
                 (bx + nx, by + ny, zz), (ax + nx, ay + ny, zz)], mat)


def build(m, lod):
    # Weathered grey-ochre Byzantine/Bulgarian limestone with flat-brick bands.
    stone = material("Weathered grey-ochre limestone", (0.225, 0.195, 0.145), 0.94)
    stone_light = material("Sun-bleached limestone", (0.286, 0.250, 0.184), 0.93)
    stone_dark = material("Shadowed rubble stone", (0.150, 0.130, 0.102), 0.96)
    brick = material("Flat Byzantine brick band", (0.268, 0.148, 0.098), 0.95)
    rubble = material("Rubble core", (0.176, 0.154, 0.118), 0.96)
    earth = material("Citadel earth and scree", (0.158, 0.142, 0.100), 0.98)
    void = material("Gate void", (0.040, 0.040, 0.037), 0.96)
    z_base = -25.0

    # Hidden fit fill, buried far below the hill (keeps the plan comparison honest).
    for tri in FILL:
        base = len(m.verts)
        m.verts.extend([(x, y, -28.0) for x, y in tri])
        m.add_faces(base, [(0, 1, 2)], stone_dark)

    area2 = sum((RING[i][0] * RING[i + 1][1] - RING[i + 1][0] * RING[i][1])
                for i in range(len(RING) - 1))
    sign = 1.0 if area2 > 0 else -1.0
    # Broken pre-2002 wall heads: deterministic irregular heights per edge.
    heights = [11.0, 14.0, 9.0, 12.5, 15.5, 8.0, 13.0, 16.0, 10.5, 7.0,
               12.0, 14.5, 9.5, 11.5, 13.5, 8.5]
    for i in range(len(RING) - 1):
        (x0, y0), (x1, y1) = RING[i], RING[i + 1]
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length < 1.0:
            continue
        ux, uy = dx / length, dy / length
        nx, ny = -uy * sign, ux * sign      # inward
        ox, oy = -nx, -ny                  # outward
        depth = 3.0
        # Leave two breaches in the circuit (the 1944 ruin).
        if i in (17, 43):
            if lod < 2:
                # Fallen rubble at the breach feet.
                mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
                for k in range(5):
                    m.block(mx + (k - 2) * 1.1, my + (k % 2) * 0.6 - 0.3,
                            z_base, 2.0, 1.8, 26.0 + (k % 3) * 0.6, rubble,
                            top=(1.5, 1.3))
            continue
        z_top = heights[i % len(heights)]
        if length < 4.0:
            z_top = min(z_top, 6.5)
        quad = [(x0, y0), (x1, y1),
                (x1 + nx * depth, y1 + ny * depth),
                (x0 + nx * depth, y0 + ny * depth)]
        _quad(m, quad, z_base, z_top, stone)
        # Inner battered face / walk, and a darker broken top band.
        if lod <= 1:
            _quad(m, [(x0 + nx * depth, y0 + ny * depth),
                      (x1 + nx * depth, y1 + ny * depth),
                      (x1 + nx * (depth + 1.2), y1 + ny * (depth + 1.2)),
                      (x0 + nx * (depth + 1.2), y0 + ny * (depth + 1.2))],
                  z_base, max(z_base + 1.0, z_top - 2.0), rubble)
        # Multi-course jagged / stepped ruined wall heads.
        if lod < 2:
            pieces = max(2, int(length / 2.6))
            for k in range(pieces):
                t0, t1 = k / pieces, (k + 1) / pieces
                ax, ay = x0 + dx * t0, y0 + dy * t0
                bx, by = x0 + dx * t1, y0 + dy * t1
                delta = ((k * 7 + i * 5) % 4) * 0.22 - 0.18
                mat = stone_dark if (k + i) % 3 == 0 else stone
                zt = min(16.2, z_top + delta)
                m.prism([(ax, ay, z_top - 1.4), (bx, by, z_top - 1.4),
                         (bx + nx * depth, by + ny * depth, z_top - 1.4),
                         (ax + nx * depth, ay + ny * depth, z_top - 1.4)],
                        [(ax, ay, zt), (bx, by, zt),
                         (bx + nx * depth, by + ny * depth, zt),
                         (ax + nx * depth, ay + ny * depth, zt)], mat)
            # Coursed face bands: pale limestone with flat-brick banded courses.
            band_i = 0
            for z in (2.4, 4.8, 7.2, 9.6, 12.0):
                if z > z_top - 0.6:
                    break
                band = brick if band_i % 3 == 1 else stone_light
                m.beam((x0 + ox * 0.0, y0 + oy * 0.0, z),
                       (x1 + ox * 0.0, y1 + oy * 0.0, z),
                       0.56, band, depth=0.18)
                band_i += 1
            # Occasional proud weathered course block.
            if lod == 0 and length > 10.0 and i % 4 == 1:
                t = 0.42
                cx, cy = x0 + dx * t, y0 + dy * t
                m.block(cx + ox * 0.20, cy + oy * 0.20,
                        z_top * 0.55 + (i % 3) * 0.06,
                        1.2, 0.7, 0.55, stone_dark)
        # Foundation bedrock outcrops on the downslope flanks.
        if lod == 0 and i % 5 == 0 and length > 8.0:
            mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            _cyl(m, mx + ox * 0.9, my + oy * 0.9, 1.9, -10.0, 1.4,
                 (7, 5, 4)[lod], stone_dark)

    # Ruined tower stumps at sharp corners: open, jagged crowns, no battlements.
    towers = [(0, 63), (3, 52), (13, -55), (26, 28), (57, -58), (80, 30)]
    for idx, _ in towers:
        x, y = RING[idx]
        r = 4.2
        segs = (14, 10, 6)[lod]
        z_top = 13.5 + (idx % 3)
        _cyl(m, x, y, r, z_base, z_top, segs, stone)
        if lod < 2:
            # Dressed string course and flat-brick bands.
            _cyl(m, x, y, r + 0.30, z_top - 1.35, z_top - 1.05, segs, stone_light)
            for z in (3.0, 6.0, 9.0, 12.0):
                if z < z_top - 0.8:
                    _cyl(m, x, y, r + 0.30, z, z + 0.16, segs,
                         brick if z in (6.0, 12.0) else stone_light)
            # Broken, jagged crown teeth around a dark hollow interior.
            teeth = 10 if lod == 0 else 6
            for k in range(teeth):
                a = math.tau * k / teeth
                tx = x + (r - 0.55) * math.cos(a)
                ty = y + (r - 0.55) * math.sin(a)
                delta = 0.55 if k % 3 == 0 else 0.25
                zz = min(16.15, z_top + delta)
                m.block(tx, ty, z_top - 0.35, 1.05, 0.95, zz - (z_top - 0.35),
                        stone if k % 2 else stone_dark)
            _cyl(m, x, y, r - 1.35, z_top - 0.30, z_top + 0.03,
                 max(6, segs // 2), void)
            # One surviving broken fang keeps the original 16.2 m tower envelope.
            fang_h = min(16.2, z_top + 0.9)
            m.block(x + (r - 0.75), y - 0.35, z_top - 0.35, 0.72, 0.72,
                    fang_h - (z_top - 0.35), stone)
            # Beam-socket / putlog holes on the outer shell.
            if lod == 0:
                for z in (5.0, 8.5, 11.8):
                    for k in range(4):
                        a = math.tau * (k + 0.5) / 4
                        m.block(x + (r + 0.02) * math.cos(a),
                                y + (r + 0.02) * math.sin(a), z,
                                0.30, 0.30, 0.38, void)
                # Fallen rubble apron at the foot.
                for k in range(4):
                    a = math.tau * (k + 0.25) / 4
                    m.block(x + (r + 0.8) * math.cos(a),
                            y + (r + 0.8) * math.sin(a), z_base,
                            1.5, 1.3, 24.2 + 0.5 * (k % 2), rubble,
                            top=(1.1, 0.9))

    # Ruined gatehouse: two semicircular towers with a broken arch between them.
    gx = 30.0
    for gy in (-60.0, -50.0):
        _cyl(m, gx, gy, 3.2, z_base, 14.0, (16, 11, 7)[lod], stone)
        if lod < 2:
            _cyl(m, gx, gy, 3.5, 13.15, 13.45, (16, 11, 7)[lod], stone_light)
            for k in range(8 if lod == 0 else 5):
                a = math.tau * k / (8 if lod == 0 else 5)
                m.block(gx + 2.7 * math.cos(a), gy + 2.7 * math.sin(a),
                        13.45, 0.9, 0.8, 0.55 + 0.25 * (k % 2),
                        stone if k % 2 else stone_dark)
            _cyl(m, gx, gy, 1.9, 13.35, 13.70, max(6, (16, 11, 7)[lod] // 2), void)
    _box(m, gx - 3.0, gx + 3.0, -60.0, -50.0, z_base, 9.5, stone)
    _box(m, gx - 0.9, gx + 0.9, -56.5, -53.5, z_base, 6.5, void)
    if lod < 2:
        # Recessed arched portals on both gate faces with broken crowns.
        for yy in (-59.9, -50.1):
            _box(m, gx - 1.7, gx + 1.7, yy - 0.18, yy + 0.18, 0.0, 4.6, void)
            _arch(m, gx, yy, gx, yy, 4.6, 1.7, stone_light, lod, span=3.4)
        add = 0.45
        for k in range(3):
            m.block(gx - 2.0 + k * 2.0, -55.0, 9.5, 1.6, 6.0, add, stone_dark)
        # Rubble spilled through the passage.
        for k in range(5):
            m.block(gx - 2.0 + k * 1.0, -55.0 + (k % 2) * 1.2, -0.1,
                    1.4, 1.2, 1.5 + 0.3 * (k % 2), rubble)

    # Subtle inner ruin wall / foundation stubs on the citadel earth floor.
    if lod < 2:
        stub_mat = stone_dark if lod == 0 else stone
        # A small ruined chapel/foundation near the centre.
        _ruin_stub(m, 4.0, 5.0, 17.0, 5.0, -0.2, 1.35, 0.9, stub_mat, lod)
        _ruin_stub(m, 4.0, 13.0, 17.0, 13.0, -0.2, 1.1, 0.9, stub_mat, lod)
        _ruin_stub(m, 4.0, 5.0, 4.0, 13.0, -0.2, 0.95, 0.9, stub_mat, lod)
        _ruin_stub(m, 17.0, 5.0, 17.0, 13.0, -0.2, 1.6, 0.9, stone, lod)
        _ruin_stub(m, 17.0, 8.5, 21.0, 6.5, -0.2, 1.2, 0.9, stub_mat, lod)
        _ruin_stub(m, 17.0, 10.5, 21.0, 12.0, -0.2, 0.9, 0.9, stub_mat, lod)
        # Scattered cross-wall stubs and yard walls.
        for x0, y0, x1, y1, h in ((-26.0, -2.0, -14.0, -4.0, 0.95),
                                  (-30.0, 18.0, -22.0, 24.0, 0.80),
                                  (22.0, -18.0, 30.0, -13.0, 1.10),
                                  (34.0, 8.0, 41.0, 12.0, 0.90),
                                  (-8.0, -26.0, 4.0, -22.0, 0.75)):
            _ruin_stub(m, x0, y0, x1, y1, -0.2, h, 0.8, stub_mat, lod)
        if lod == 0:
            # Low earth/scree mounds and fallen ashlar blocks.
            for k in range(7):
                px = -32.0 + k * 9.0
                py = -8.0 + (k % 3) * 7.0
                m.block(px, py, -0.25, 1.8, 1.3, 0.55, earth,
                        top=(1.3, 0.9))
            for k in range(6):
                px = -20.0 + k * 7.0
                py = 2.0 - (k % 2) * 4.0
                m.block(px, py, -0.15, 0.9, 0.7, 0.65, stone_dark,
                        top=(0.6, 0.5))


if __name__ == "__main__":
    export("ohrid-samuel-fortress", SIZE, build, grade=(0.0, 0.0))
