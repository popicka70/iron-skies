"""Gjirokaster Castle — mid-1944 state (spec 0010, R28).

Ali Pasha's castle on the long rocky ridge above Gjirokaster: about 500 m long
and 75 m wide, walls up to 15-20 m with five large towers/bastions, the 1811-12
clock tower on the eastern prow, and King Zog's 1932 prison in the northern
wing, used by the Italian and German occupiers in 1944 (Wikipedia
"Gjirokaster Fortress"; iett.al; Komata 1988; castlesofalbania.com). The pinned
OSM way/468404999 is the walled castle: an oriented envelope of 527.15 x 86.15
m at a long-edge bearing of 27.93 deg. The 1971 National Arms Museum and the
1983 festival stage inside the walls are deliberately NOT modelled; the mid-1944
state is the standing fortress with its prison block. Plain exterior, no flags.

Colour references (CC BY 2.0/3.0 and PD, shape/colour only): "Girokaster
(53103014396).jpg" (CC BY 2.0), "Der Burgfelsen von Gjirokastra (Kalaja) ist
seit der Antike bewohnt. - panoramio.jpg" (CC BY 3.0), "Gjirokastra 2.jpg" (PD)
and "Fortress of Ali Pasha at Argyro-Castro - Hughes Thomas Smart - 1820.jpg"
(PD). Model and precinct are protected project assets (ADR-0015).

Coordinate frame (model_heading_deg = 27.9330):
  +X  bears 27.9 deg (NNE, along the ridge), +Y bears 117.9 deg (ESE),
  +Z up from Grade (ridge crest, GLO-90 ~336 m MSL).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_gjirokaster_castle.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (527.15, 86.15)

RING = [[-261.24, 7.46], [-263.57, 1.06], [-260.14, -3.28], [-241.57, -11.82], [-164.29, -10.64], [-160.69, -6.64], [-145.21, -11.28], [-142.33, -15.91], [-119.5, -21.74], [-105.01, -25.83], [-103.8, -20.15], [-102.68, -16.25], [-44.9, -29.97], [-44.66, -28.74], [-37.93, -30.4], [-38.31, -32.08], [-37.85, -34.88], [-36.35, -37.3], [-34.04, -38.96], [-31.28, -39.61], [-28.48, -39.15], [-26.08, -37.66], [-24.43, -35.36], [-23.78, -32.6], [-17.15, -33.17], [54.33, -37.84], [59.09, -43.08], [70.72, -42.34], [73.41, -30.91], [76.01, -31.41], [136.17, -31.31], [139.21, -34.53], [150.29, -34.96], [150.88, -36.71], [161.0, -36.74], [211.47, -37.76], [215.15, -41.14], [222.88, -41.68], [224.51, -40.8], [227.42, -36.71], [253.21, -27.46], [255.41, -25.08], [256.76, -22.59], [261.97, -20.65], [263.57, -17.89], [262.91, -15.54], [261.22, -13.84], [257.86, -13.53], [256.78, -15.47], [254.5, -16.72], [251.28, -16.61], [248.0, -14.89], [241.56, 5.79], [241.66, 7.69], [241.59, 9.78], [239.94, 12.82], [238.0, 14.37], [234.92, 15.27], [231.96, 15.19], [223.04, 7.77], [207.45, 15.24], [201.48, 12.25], [200.57, 10.97], [165.87, 27.04], [161.84, 26.78], [148.75, 31.09], [149.05, 35.65], [131.87, 37.33], [130.05, 34.47], [119.2, 35.52], [115.99, 32.83], [106.24, 30.8], [95.91, 32.19], [95.36, 33.73], [93.41, 33.79], [85.41, 37.05], [71.19, 39.95], [71.56, 41.29], [68.56, 43.08], [66.81, 40.85], [59.61, 42.47], [56.4, 42.56], [56.6, 40.74], [-21.65, 43.08], [-29.94, 42.04], [-49.83, 39.57], [-49.5, 27.47], [-86.15, 19.32], [-101.12, 15.83], [-101.9, 19.48], [-113.95, 21.7], [-117.47, 11.22], [-118.96, 11.35], [-135.99, 12.81], [-136.28, 11.34], [-154.67, 13.89], [-159.45, 5.0], [-170.19, 9.99], [-219.75, 12.39], [-221.57, 18.25], [-226.45, 19.41], [-231.45, 16.18], [-243.57, 21.64], [-250.84, 16.03], [-248.75, 10.84], [-250.54, 7.0], [-255.68, 4.62], [-261.24, 7.46]]
FILL = [[[-261.24, 7.46], [-263.57, 1.06], [-255.68, 4.62]], [[-250.84, 16.03], [-248.75, 10.84], [-243.57, 21.64]], [[-243.57, 21.64], [-248.75, 10.84], [-231.45, 16.18]], [[-21.65, 43.08], [-29.94, 42.04], [-49.5, 27.47]], [[-21.65, 43.08], [-49.5, 27.47], [-23.78, -32.6]], [[-21.65, 43.08], [-23.78, -32.6], [-17.15, -33.17]], [[-21.65, 43.08], [-17.15, -33.17], [56.6, 40.74]], [[68.56, 43.08], [66.81, 40.85], [71.19, 39.95]], [[68.56, 43.08], [71.19, 39.95], [71.56, 41.29]], [[131.87, 37.33], [130.05, 34.47], [148.75, 31.09]], [[131.87, 37.33], [148.75, 31.09], [149.05, 35.65]], [[234.92, 15.27], [231.96, 15.19], [241.66, 7.69]], [[234.92, 15.27], [241.66, 7.69], [238.0, 14.37]], [[238.0, 14.37], [241.66, 7.69], [239.94, 12.82]], [[239.94, 12.82], [241.66, 7.69], [241.59, 9.78]], [[262.91, -15.54], [261.22, -13.84], [256.78, -15.47]], [[262.91, -15.54], [256.78, -15.47], [261.97, -20.65]], [[262.91, -15.54], [261.97, -20.65], [263.57, -17.89]], [[261.97, -20.65], [256.78, -15.47], [256.76, -22.59]], [[253.21, -27.46], [255.41, -25.08], [251.28, -16.61]], [[253.21, -27.46], [251.28, -16.61], [248.0, -14.89]], [[253.21, -27.46], [248.0, -14.89], [227.42, -36.71]], [[222.88, -41.68], [224.51, -40.8], [227.42, -36.71]], [[222.88, -41.68], [227.42, -36.71], [215.15, -41.14]], [[59.09, -43.08], [70.72, -42.34], [73.41, -30.91]], [[59.09, -43.08], [73.41, -30.91], [54.33, -37.84]], [[-31.28, -39.61], [-28.48, -39.15], [-37.93, -30.4]], [[-31.28, -39.61], [-37.93, -30.4], [-34.04, -38.96]], [[-241.57, -11.82], [-164.29, -10.64], [-219.75, 12.39]], [[-241.57, -11.82], [-219.75, 12.39], [-231.45, 16.18]], [[-241.57, -11.82], [-231.45, 16.18], [-250.54, 7.0]], [[-241.57, -11.82], [-250.54, 7.0], [-255.68, 4.62]], [[-241.57, -11.82], [-255.68, 4.62], [-260.14, -3.28]], [[-260.14, -3.28], [-255.68, 4.62], [-263.57, 1.06]], [[-250.54, 7.0], [-231.45, 16.18], [-248.75, 10.84]], [[-231.45, 16.18], [-219.75, 12.39], [-226.45, 19.41]], [[-226.45, 19.41], [-219.75, 12.39], [-221.57, 18.25]], [[-49.83, 39.57], [-49.5, 27.47], [-29.94, 42.04]], [[-49.5, 27.47], [-86.15, 19.32], [-44.66, -28.74]], [[-49.5, 27.47], [-44.66, -28.74], [-37.93, -30.4]], [[-49.5, 27.47], [-37.93, -30.4], [-23.78, -32.6]], [[-23.78, -32.6], [-37.93, -30.4], [-24.43, -35.36]], [[-28.48, -39.15], [-26.08, -37.66], [-37.93, -30.4]], [[-37.93, -30.4], [-26.08, -37.66], [-24.43, -35.36]], [[-37.93, -30.4], [-38.31, -32.08], [-37.85, -34.88]], [[-37.93, -30.4], [-37.85, -34.88], [-36.35, -37.3]], [[-37.93, -30.4], [-36.35, -37.3], [-34.04, -38.96]], [[-105.01, -25.83], [-103.8, -20.15], [-119.5, -21.74]], [[-119.5, -21.74], [-103.8, -20.15], [-102.68, -16.25]], [[-119.5, -21.74], [-102.68, -16.25], [-117.47, 11.22]], [[-119.5, -21.74], [-117.47, 11.22], [-118.96, 11.35]], [[-119.5, -21.74], [-118.96, 11.35], [-142.33, -15.91]], [[-142.33, -15.91], [-118.96, 11.35], [-136.28, 11.34]], [[-142.33, -15.91], [-136.28, 11.34], [-145.21, -11.28]], [[-164.29, -10.64], [-160.69, -6.64], [-170.19, 9.99]], [[-164.29, -10.64], [-170.19, 9.99], [-219.75, 12.39]], [[-113.95, 21.7], [-117.47, 11.22], [-101.12, 15.83]], [[-113.95, 21.7], [-101.12, 15.83], [-101.9, 19.48]], [[-86.15, 19.32], [-101.12, 15.83], [-102.68, -16.25]], [[-86.15, 19.32], [-102.68, -16.25], [-44.66, -28.74]], [[-44.66, -28.74], [-102.68, -16.25], [-44.9, -29.97]], [[-102.68, -16.25], [-101.12, 15.83], [-117.47, 11.22]], [[-118.96, 11.35], [-135.99, 12.81], [-136.28, 11.34]], [[-136.28, 11.34], [-154.67, 13.89], [-159.45, 5.0]], [[-136.28, 11.34], [-159.45, 5.0], [-145.21, -11.28]], [[-145.21, -11.28], [-159.45, 5.0], [-160.69, -6.64]], [[-160.69, -6.64], [-159.45, 5.0], [-170.19, 9.99]], [[-17.15, -33.17], [54.33, -37.84], [56.6, 40.74]], [[56.6, 40.74], [54.33, -37.84], [73.41, -30.91]], [[56.6, 40.74], [73.41, -30.91], [71.19, 39.95]], [[56.6, 40.74], [71.19, 39.95], [66.81, 40.85]], [[56.6, 40.74], [66.81, 40.85], [59.61, 42.47]], [[56.6, 40.74], [59.61, 42.47], [56.4, 42.56]], [[71.19, 39.95], [73.41, -30.91], [85.41, 37.05]], [[85.41, 37.05], [73.41, -30.91], [95.91, 32.19]], [[85.41, 37.05], [95.91, 32.19], [93.41, 33.79]], [[119.2, 35.52], [115.99, 32.83], [130.05, 34.47]], [[130.05, 34.47], [115.99, 32.83], [136.17, -31.31]], [[130.05, 34.47], [136.17, -31.31], [148.75, 31.09]], [[148.75, 31.09], [136.17, -31.31], [161.84, 26.78]], [[161.84, 26.78], [136.17, -31.31], [150.29, -34.96]], [[161.84, 26.78], [150.29, -34.96], [161.0, -36.74]], [[161.84, 26.78], [161.0, -36.74], [165.87, 27.04]], [[165.87, 27.04], [161.0, -36.74], [200.57, 10.97]], [[231.96, 15.19], [223.04, 7.77], [241.56, 5.79]], [[231.96, 15.19], [241.56, 5.79], [241.66, 7.69]], [[261.22, -13.84], [257.86, -13.53], [256.78, -15.47]], [[256.78, -15.47], [254.5, -16.72], [256.76, -22.59]], [[256.76, -22.59], [254.5, -16.72], [251.28, -16.61]], [[256.76, -22.59], [251.28, -16.61], [255.41, -25.08]], [[248.0, -14.89], [241.56, 5.79], [223.04, 7.77]], [[248.0, -14.89], [223.04, 7.77], [227.42, -36.71]], [[227.42, -36.71], [223.04, 7.77], [211.47, -37.76]], [[227.42, -36.71], [211.47, -37.76], [215.15, -41.14]], [[73.41, -30.91], [76.01, -31.41], [95.91, 32.19]], [[95.91, 32.19], [76.01, -31.41], [106.24, 30.8]], [[95.91, 32.19], [95.36, 33.73], [93.41, 33.79]], [[106.24, 30.8], [76.01, -31.41], [136.17, -31.31]], [[106.24, 30.8], [136.17, -31.31], [115.99, 32.83]], [[136.17, -31.31], [139.21, -34.53], [150.29, -34.96]], [[150.29, -34.96], [150.88, -36.71], [161.0, -36.74]], [[161.0, -36.74], [211.47, -37.76], [200.57, 10.97]], [[200.57, 10.97], [211.47, -37.76], [223.04, 7.77]], [[200.57, 10.97], [223.04, 7.77], [207.45, 15.24]], [[200.57, 10.97], [207.45, 15.24], [201.48, 12.25]]]


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0,
            mat, top=top)


def _cyl(m, cx, cy, r, z0, z1, segs, mat, *, r_top=None):
    rt = r if r_top is None else r_top
    lo = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + rt * math.cos(math.tau * i / segs),
           cy + rt * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _quad(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _skirt_band(m, x0, y0, x1, y1, ux, uy, ox, oy, ztop, otop, zbot,
                obot, ext, mat):
    """One battered skirt band outside a ring edge.

    `ox, oy` is the outward normal. The band leans out from `otop` at
    `ztop` to `obot` at `zbot`; both ends run `ext` past the ring vertices
    at the bottom so adjacent bands overlap at corners instead of opening
    a seam for the runtime earth curtain to show through.
    """
    top = [(x0 + ox * otop, y0 + oy * otop, ztop),
           (x1 + ox * otop, y1 + oy * otop, ztop),
           (x1, y1, ztop), (x0, y0, ztop)]
    bottom = [(x0 - ux * ext + ox * obot, y0 - uy * ext + oy * obot, zbot),
              (x1 + ux * ext + ox * obot, y1 + uy * ext + oy * obot, zbot),
              (x1, y1, zbot), (x0, y0, zbot)]
    m.prism(bottom, top, mat)


def _panel(m, cx, cy, ux, uy, ox, oy, z, w, h, mat, *, off=0.03):
    a = (cx - ux * w * .5 + ox * off, cy - uy * w * .5 + oy * off)
    b = (cx + ux * w * .5 + ox * off, cy + uy * w * .5 + oy * off)
    m.add([(b[0], b[1], z), (a[0], a[1], z),
           (a[0], a[1], z + h), (b[0], b[1], z + h)],
          [(0, 1, 2, 3)], mat)


def _arch_panel(m, cx, cy, ux, uy, ox, oy, z, w, h, void, dress, lod):
    """Round-headed opening: dark reveal plus a stone archivolt."""
    n = (8, 5, 3)[lod]
    r = w * .5
    prof = [(-r, 0.0), (r, 0.0), (r, h - r)]
    prof += [(r * math.cos(math.pi * i / n),
              h - r + r * math.sin(math.pi * i / n)) for i in range(1, n)]
    prof += [(-r, h - r)]
    m.add([(cx + ux * u + ox * .05, cy + uy * u + oy * .05, z + v)
           for u, v in prof], [tuple(range(len(prof)))], void)
    for a, b in zip(prof, prof[1:] + prof[:1]):
        m.beam((cx + ux * a[0] + ox * .10, cy + uy * a[0] + oy * .10,
                z + a[1]),
               (cx + ux * b[0] + ox * .10, cy + uy * b[0] + oy * .10,
                z + b[1]), .30, dress)


def _ring_edges():
    sgn = 1.0 if sum(RING[i][0] * RING[i + 1][1] -
                     RING[i + 1][0] * RING[i][1]
                     for i in range(len(RING) - 1)) > 0 else -1.0
    for i in range(len(RING) - 1):
        (x0, y0), (x1, y1) = RING[i], RING[i + 1]
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        if ln < 0.5:
            continue
        ux, uy = dx / ln, dy / ln
        yield x0, y0, x1, y1, ux, uy, sgn * uy, -sgn * ux, ln, i


def _wall_band(m, z0, z1, depth, mat):
    for x0, y0, x1, y1, ux, uy, ox, oy, ln, _ in _ring_edges():
        ring = [(x0, y0, z0), (x1, y1, z0),
                (x1 + ox * depth, y1 + oy * depth, z0),
                (x0 + ox * depth, y0 + oy * depth, z0)]
        m.prism(ring, [(x, y, z1) for x, y, _ in ring], mat)


def _quoins(m, stone, stone_dark, lod):
    """Dressed alternating corner quoins at every ring vertex."""
    if lod == 2:
        return
    seen = set()
    for x, y in RING:
        key = (round(x, 1), round(y, 1))
        if key in seen:
            continue
        seen.add(key)
        for k in range(6 if lod == 0 else 3):
            z = 1.4 + k * 1.65
            off = 0.10 if k % 2 else 0.16
            mat = stone_dark if k % 2 else stone
            _box(m, x - .42 - off, x + .42 + off, y - .42 - off,
                 y + .42 + off, z, z + 1.55, mat)


def _arcade(m, x0, x1, y, thick, z0, z1, bays, stone, stone_dark, void, dress,
            lod, *, facing=-1):
    """Low ruined gallery arcade: piers with round-headed openings."""
    if lod == 2:
        return
    n = max(1, bays)
    bw = (x1 - x0) / n
    nx, ny = 0.0, facing
    for k in range(n + 1):
        px = x0 + bw * k
        m.prism([(px - .38, y - thick / 2, z0), (px + .38, y - thick / 2, z0),
                 (px + .38, y + thick / 2, z0), (px - .38, y + thick / 2, z0)],
                [(px - .38, y - thick / 2, z1), (px + .38, y - thick / 2, z1),
                 (px + .38, y + thick / 2, z1), (px - .38, y + thick / 2, z1)],
                stone)
    for k in range(n):
        cx = x0 + bw * (k + .5)
        _arch_panel(m, cx, y + ny * thick / 2, 1, 0, 0, ny,
                    z0 + .6, bw * .58, z1 - z0 - 1.2, void, dress, lod)
        _box(m, cx - bw * .30, cx + bw * .30, y - thick / 2 - .10,
             y + thick / 2 + .10, z0 + .5, z0 + .8, dress)


def _clock_belfry(m, tx, ty, stone, stone_dark, void, dress, lod):
    """Open arched belfry stage on the 1811-12 clock tower."""
    if lod == 2:
        return
    px, py = 2.2, 2.2
    for sx in (-1, 1):
        for sy in (-1, 1):
            _box(m, tx + sx * px - .55, tx + sx * px + .55,
                 ty + sy * py - .55, ty + sy * py + .55, 19.4, 23.0, stone)
    for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        cx = tx + ox * 1.72
        cy = ty + oy * 1.72
        ux, uy = -oy, ox
        _arch_panel(m, cx, cy, ux, uy, ox, oy, 19.8, 1.35, 2.8,
                    void, dress, lod)
    _box(m, tx - 2.35, tx + 2.35, ty - 2.35, ty + 2.35, 22.6, 23.6, stone_dark,
         top=(2.0, 2.0))


def build(m, lod):
    stone = material("Grey limestone", (0.31, 0.29, 0.25), 0.93)
    stone_dark = material("Weathered limestone", (0.24, 0.22, 0.19), 0.95)
    rubble = material("Rubble core", (0.21, 0.19, 0.16), 0.96)
    dress = material("Dressed limestone", (0.36, 0.34, 0.295), 0.90)
    water = material("Cistern water", (0.035, 0.045, 0.050), 0.55)
    # Authored battered ridge skirt: it stands in front of the runtime
    # max_skirt earth curtain (which is coplanar with the wall face) and
    # reaches below the lowest ring sample (-44 m on the local GLO-90 ridge),
    # so no black curtain or detached wall base shows on the downhill side.
    rock = material("Ridge limestone skirt", (0.265, 0.235, 0.19), 0.97)
    rock_dark = material("Shadowed ridge rock", (0.195, 0.17, 0.135), 0.98)
    tile = material("Red tile roof", (0.20, 0.075, 0.05), 0.86)
    void = material("Gate / window void", (0.05, 0.05, 0.048), 0.96)
    z_base = -62.0

    # Hidden fit fill, buried far below the ridge.
    for tri in FILL:
        base = len(m.verts)
        m.verts.extend([(x, y, -80.0) for x, y in tri])
        m.add_faces(base, [(0, 1, 2)], stone_dark)

    area2 = sum((RING[i][0] * RING[i + 1][1] - RING[i + 1][0] * RING[i][1])
                for i in range(len(RING) - 1))
    sign = 1.0 if area2 > 0 else -1.0
    segs = 12 if lod == 0 else (8 if lod == 1 else 6)
    for i in range(len(RING) - 1):
        (x0, y0), (x1, y1) = RING[i], RING[i + 1]
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length < 1.0:
            continue
        ux, uy = dx / length, dy / length
        nx, ny = -uy * sign, ux * sign
        depth = 4.0
        z_top = 15.0 + 2.0 * ((i * 7) % 5) / 4.0
        quad = [(x0, y0), (x1, y1),
                (x1 + nx * depth, y1 + ny * depth),
                (x0 + nx * depth, y0 + ny * depth)]
        _quad(m, quad, z_base, z_top, stone)
        # Battered rock skirt, outside the ring and below the lowest ridge
        # sample. Two bands give a rock-to-shadow transition on the slope.
        # Short ring edges get a proportionally shorter end overlap so their
        # quads cannot fold through each other.
        ext_top = min(0.30, 0.45 * length)
        ext_bottom = min(1.20, 0.45 * length)
        _skirt_band(m, x0, y0, x1, y1, ux, uy, -nx, -ny,
                    0.8, 0.03, -20.0, 0.45, ext_top, rock)
        _skirt_band(m, x0, y0, x1, y1, ux, uy, -nx, -ny,
                    -20.0, 0.45, z_base, 0.95, ext_bottom, rock_dark)

    # --- Outer-wall relief (round 13) -------------------------------------
    # Weathered ashlar course strips, cordon string-courses and dressed
    # corner quoins break up the flat battered faces.
    if lod < 2:
        for k, zz in enumerate((3.2, 7.2, 11.2, 14.0)):
            if lod == 1 and k % 2:
                continue
            for x0, y0, x1, y1, ux, uy, ox, oy, ln, _ in _ring_edges():
                _panel(m, (x0 + x1) * .5, (y0 + y1) * .5, ux, uy, ox, oy,
                       zz, max(.4, ln - .25), .22,
                       stone_dark if k % 2 else rubble, off=.02)
        _wall_band(m, 6.2, 6.55, 0.05, dress)
        _wall_band(m, 12.2, 12.55, 0.05, dress)
    _quoins(m, stone, stone_dark, lod)
    if lod < 2:
        for x0, y0, x1, y1, ux, uy, ox, oy, ln, _ in _ring_edges():
            n = max(1, int(ln / 9.0))
            for k in range(n):
                t = (k + .5) / n
                cx, cy = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                _panel(m, cx, cy, ux, uy, ox, oy, 7.6, .7, 1.45, void)

    # Five large towers/bastions around the circuit (open tops).
    for idx, rr in [(4, 6.0), (22, 7.0), (46, 6.5), (62, 7.5), (88, 6.0),
                    (100, 5.5)]:
        x, y = RING[idx]
        _cyl(m, x, y, rr, z_base, 18.0, segs, stone)
        _cyl(m, x, y, rr - 1.0, 18.0, 19.0, segs, rubble)
        if lod < 2:
            for zz in (6.2, 12.2):
                _cyl(m, x, y, rr + .07, zz, zz + .32, segs, dress)
            for a in (0.0, math.pi * .5, math.pi, math.pi * 1.5):
                dx, dy = math.cos(a), math.sin(a)
                _panel(m, x + (rr + .02) * dx, y + (rr + .02) * dy,
                       -dy, dx, dx, dy, 8.4, 1.4, 1.15, void)
                _panel(m, x + (rr + .02) * dx, y + (rr + .02) * dy,
                       -dy, dx, dx, dy, 14.6, 1.1, .9, void)
        if lod == 0:
            # dressed quoin blocks up the bastion flanks
            for a in (math.pi * .25, math.pi * .75, math.pi * 1.25,
                      math.pi * 1.75):
                bx = x + (rr - .15) * math.cos(a)
                by = y + (rr - .15) * math.sin(a)
                for k in range(3):
                    mat = stone_dark if k % 2 else dress
                    _box(m, bx - .40, bx + .40, by - .40, by + .40,
                         2.0 + k * 3.0, 4.3 + k * 3.0, mat)

    # --- Interior: ruined artillery casemates and gallery arcades --------
    if lod < 2:
        # low casemate arcade along the inner north curtain
        _arcade(m, -118.0, -82.0, 7.0, 1.3, 0.0, 6.2, 4, stone, stone_dark,
                void, dress, lod)
        _arcade(m, 176.0, 216.0, 10.0, 1.1, 0.0, 5.4, 4, stone, stone_dark,
                void, dress, lod)
        # rubble-filled casemate stubs in the south ward
        for cx in (-60.0, -30.0, 0.0, 30.0):
            _box(m, cx, cx + 10.0, -20.0, -16.0, 0.0, 3.6, rubble)
            _box(m, cx + .4, cx + 9.6, -19.6, -16.4, 3.6, 4.1, stone_dark)
        # stone cistern wellhead and parapet inside the ward
        _cyl(m, -18.0, 14.0, 3.1, 0.0, 1.15, 16, stone)
        _cyl(m, -18.0, 14.0, 2.65, 1.05, 1.10, 16, water)
        for sx in (-1, 1):
            _box(m, -18.0 + sx * 2.2 - .25, -18.0 + sx * 2.2 + .25,
                 14.0 - .25, 14.0 + .25, 1.1, 3.4, dress)
        _box(m, -20.6, -15.4, 13.75, 14.25, 3.2, 3.6, dress)
        # ruined period magazine vault ribs in the western ward
        for k in range(3):
            _box(m, -180.0 + k * 12.0, -178.6 + k * 12.0, 0.0, 12.0,
                 0.0, 4.6, stone)
            _box(m, -180.0 + k * 12.0, -164.0 + k * 12.0, 0.0, 1.4,
                 4.6, 5.2, stone_dark)

    # 1932 prison block in the northern wing (rectangle inside the walls).
    _box(m, 120.0, 160.0, -22.0, 8.0, z_base, 11.0, stone)
    _box(m, 118.5, 161.5, -23.5, 9.5, 10.6, 12.2, tile, top=(30.0, 18.0))
    if lod <= 1:
        for k in range(6):
            _box(m, 124.0 + k * 6.0, 126.0 + k * 6.0, 8.2, 8.5, 4.0, 8.0, void)
        for k in range(4):
            _box(m, 126.0 + k * 8.0, 127.6 + k * 8.0, -23.8, -23.2,
                 4.0, 8.0, void)

    # 1811-12 clock tower on the eastern prow with an open belfry stage.
    tx, ty = 250.0, 0.0
    _box(m, tx - 3.0, tx + 3.0, ty - 3.0, ty + 3.0, z_base, 19.0, stone)
    _box(m, tx - 3.4, tx + 3.4, ty - 3.4, ty + 3.4, 18.4, 19.4, stone_dark)
    if lod < 2:
        _clock_belfry(m, tx, ty, stone, stone_dark, void, dress, lod)
    else:
        _box(m, tx - 2.2, tx + 2.2, ty - 2.2, ty + 2.2, 19.4, 23.0, stone)
        _box(m, tx - 2.5, tx + 2.5, ty - 2.5, ty + 2.5, 22.6, 23.6, tile)


if __name__ == "__main__":
    export("gjirokaster-castle", SIZE, build, grade=(0.0, 0.0))
