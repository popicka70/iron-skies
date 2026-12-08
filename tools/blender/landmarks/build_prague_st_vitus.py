"""The 1929-completed St Vitus Cathedral: 82 m twin west spires, chevet choir & 96.6 m Great South Tower."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import PragueMasonry, _open_box, _strip
from gothic import face
from landmark_mesh import export, material


SIZE = (127.786, 60.560)
GRADE = (-63, 3.4)


def _west_tower(a, x, y, w, d, shoulder, apex):
    m, lod = a.m, a.lod
    # Lower & belfry stages with stepped corner buttresses
    m.block(x, y, a.base, w, d, 37.0 - a.base, a.wall)
    m.block(x, y, 37.0, w * .94, d * .94, shoulder - 37.0, a.wall)
    for z, span_w, span_d in ((10.5, w + .5, d + .5), (23.0, w + .5, d + .5),
                              (36.6, w + .7, d + .7), (54.2, w * .94 + .7, d * .94 + .7)):
        m.block(x, y, z, span_w, span_d, .55, a.trim)

    # Corner stepped buttress piers
    for i in (-1, 1):
        for j in (-1, 1):
            bx, by = x + i * (w / 2 - .1), y + j * (d / 2 - .1)
            m.block(bx, by, a.base, 2.2, 2.2, 37.0 - a.base, a.trim, top=(1.65, 1.65))
            m.block(bx * .99 + x * .01, by * .99 + y * .01, 37.0, 1.65, 1.65, shoulder - 37.0,
                    a.trim, top=(1.2, 1.2))
            a.lean_pinnacle(x + i * w * .41, y + j * d * .41, shoulder - .8, 2.1, 11.5,
                            ornate=(lod == 0))

    if lod < 2:
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            tw = d * .94 if nx else w * .94
            f = face(x + nx * tw / 2, y + ny * tw / 2, 0, nx, ny)
            a.lean_lancet(f, 0, 24.5, tw * .42, 10.5, lights=2, pane=a.dark)
            a.lean_lancet(f, 0, 39.2, tw * .48, 12.0, lights=3, pane=a.dark)
            if lod == 0:
                for lz in (41.4, 43.8, 46.2):
                    _open_box(m, f, -tw * .23, tw * .23, lz, lz + .24, .03, .14, a.trim)
            # Openwork triangular gablets over belfry faces
            a.pediment_cap(f, 0, shoulder - .4, tw * .62, 5.0, .38, a.trim, style="tri")

    rad = min(w, d) * .45
    if lod == 2:
        a.round_stage(x, y, [(shoulder, rad), (shoulder + 6.5, rad * .76),
                             (apex - 1.5, .28)], a.roof, sides=8, phase=math.pi / 8)
    else:
        # Octagonal drum + tall ribbed/crocketed spire
        a.round_stage(x, y, [(shoulder, rad), (shoulder + 6.4, rad * .84)], a.wall, sides=8, phase=math.pi / 8)
        a.round_stage(x, y, [(shoulder + 6.4, rad * .86), (shoulder + 7.0, rad * .90),
                             (apex - 1.4, .18)], a.roof, sides=8, phase=math.pi / 8)
        if lod == 0:
            for k in range(8):
                ang = math.pi / 8 + math.tau * k / 8
                ux, uy = math.cos(ang), math.sin(ang)
                p0 = (x + ux * rad * .88, y + uy * rad * .88, shoulder + 6.8)
                p1 = (x + ux * .22, y + uy * .22, apex - 1.5)
                m.beam(p0, p1, .20, a.trim, sides=4)
                for frac in (.22, .42, .62):
                    cz = shoulder + 6.8 + (apex - 8.3 - shoulder) * frac
                    cr = rad * .86 * (1.0 - frac) + .22 * frac
                    m.block(x + ux * cr, y + uy * cr, cz, .42, .42, .48, a.trim, top=(.12, .12))
    a.cross(x, y, apex - 1.4, 1.4)


def _clock_dial(a, f, u, z, r):
    m, lod = a.m, a.lod
    n = (16, 8, 6)[lod]
    pts = [f(u + r * math.cos(math.tau * i / n), z + r * math.sin(math.tau * i / n), .05) for i in range(n)]
    m.add([f(u, z, .05), *pts], [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)], a.dark)
    if lod == 0:
        p0, p1 = f(0, 0, 0), f(0, 0, 1)
        n_dir = (p1[0] - p0[0], p1[1] - p0[1])
        for i in range(n):
            _strip(m, pts[i], pts[(i + 1) % n], n_dir, .12, .12, a.gold)
        _strip(m, f(u, z, .07), f(u, z + r * .72, .07), n_dir, .08, .08, a.gold)
        _strip(m, f(u, z, .07), f(u + r * .55, z + r * .25, .07), n_dir, .08, .08, a.gold)


def _south_tower(a, x, y):
    m, lod = a.m, a.lod
    w, d = 15.4, 17.5
    # Gothic shaft (-11..49.7 m)
    m.block(x, y, a.base, w, d, 49.7 - a.base, a.wall)
    for z in (9.1, 22.1, 39.6, 49.1):
        m.block(x, y, z, w + .65, d + .65, .58, a.trim)
    for i in (-1, 1):
        for j in (-1, 1):
            m.block(x + i * (w / 2 - .15), y + j * (d / 2 - .15), a.base, 2.1, 2.1, 49.7 - a.base,
                    a.trim, top=(1.45, 1.45))

    # Renaissance upper belfry stage (49.7..67.7 m)
    rw, rd = 14.0, 15.6
    m.block(x, y, 49.7, rw, rd, 67.7 - 49.7, a.wall)
    for z in (56.3, 62.8, 67.1):
        m.block(x, y, z, rw + .62, rd + .62, .56, a.trim)
    a.parapet(x, y, 15.0, 16.4, 67.2, merlons=False)
    for dx in (-6.4, 6.4):
        for dy in (-7.0, 7.0):
            a.lean_pinnacle(x + dx, y + dy, 65.5, 1.85, 7.8, ornate=(lod == 0))

    if lod < 2:
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            tw = d if nx else w
            f = face(x + nx * w / 2, y + ny * d / 2, 0, nx, ny)
            for u in (-tw * .20, tw * .20):
                a.lean_lancet(f, u, 26.5, tw * .28, 12.2, lights=1, pane=a.dark)
            _clock_dial(a, f, 0, 44.2, 2.35)
            rf = face(x + nx * rw / 2, y + ny * rd / 2, 0, nx, ny)
            rspan = rd if nx else rw
            for u in (-rspan * .21, rspan * .21):
                a.lean_lancet(rf, u, 50.8, rspan * .29, 5.2, lights=1, pane=a.dark)
                a.lean_lancet(rf, u, 57.6, rspan * .29, 4.8, lights=1, pane=a.dark)
                a.lean_lancet(rf, u, 63.4, rspan * .27, 3.2, lights=1, pane=a.dark)

    # Octagonal Baroque drum + copper double-bulb onion cupola to exact 96.6 m apex
    a.round_stage(x, y, [(67.8, 6.3), (73.5, 5.5), (76.0, 5.2)], a.trim, sides=(12, 8, 8)[lod])
    a.onion(x, y, 76.0, 95.2, 6.4, roof=a.copper)
    a.cross(x, y, 95.2, 1.4, mat=a.gold)


def build(m, lod):
    a = PragueMasonry(m, lod, base=-11, stone=(.277, .238, .184),
                      trim=(.355, .307, .237), roof=(.061, .075, .081))

    # Main nave, aisles & steep Gothic roof
    a.body(-61.8, 45.0, 3.2, 43.8, 19.5)
    a.body(-62.9, 45.4, 3.7, 16.7, 36.8)
    a.hip_or_mansard_roof(-8.5, 3.7, 109.0, 17.4, 36.8, 47.1, a.roof, style="gable")
    if lod == 0:
        for x in range(-58, 45, 4):
            m.block(x, 3.7, 47.1, .35, .18, .95, a.seam, top=(.06, .06))

    # Chevet choir polygonal apse + radiating chapels
    a.apse(44.5, 3.5, 18.2, 21.4, 19.5, 27.0)
    a.apse(45.0, 3.7, 13.6, 8.5, 36.8, 47.1, bottom=19.0)
    for ang_deg in (-65, -32, 0, 32, 65):
        rad = math.radians(ang_deg)
        cx = 46.5 + 18.0 * math.cos(rad)
        cy = 3.5 + 21.0 * math.sin(rad)
        a.round_stage(cx, cy, [(a.base, 4.4), (19.5, 4.2)], a.wall, sides=(8, 6, 4)[lod])
        a.round_stage(cx, cy, [(19.5, 4.3), (24.5, .15)], a.roof, sides=(8, 6, 4)[lod])
        if lod < 2:
            a.lean_pinnacle(46.5 + 19.5 * math.cos(rad), 3.5 + 22.8 * math.sin(rad), 19.5, 1.5, 6.8,
                            ornate=(lod == 0))

    # Side aisle lean-to roofs
    for side in (-1, 1):
        a.hip_or_mansard_roof(-1.9, 3.3 + side * 15.1, 93.8, 13.7, 19.5, 24.1, a.roof, style="hip")

    # Nave & choir bays: lean Gothic lancets + double-tier flying buttresses
    for x in (-45, -36, -26.6, -18, 15.1, 23.4, 31.2, 39.5):
        for side, edge in zip((-1, 1), (-18.8, 25.1)):
            outer = face(x, edge, 0, 0, side)
            a.lean_lancet(outer, 0, 4.2, 3.9, 13.0, lights=3, pane=a.glass)
            inner = face(x, 3.6 + side * 8.4, 0, 0, side)
            a.lean_lancet(inner, 0, 22.5, 4.7, 12.2, lights=4, pane=a.blue)
            pier = x + 2.7
            if lod < 2:
                a.lean_flyers((pier, 3.6 + side * 8.4), (pier, edge + side * .4),
                              19.5 + 1.0, h1=23.5, h2=35.0, width=1.6)
            else:
                m.block(pier, edge, a.base, 1.4, 1.7, 21.5 - a.base, a.wall)

    # Transept & Golden Gate (Zlatá brána) + St Wenceslas Chapel
    a.body(-10, 6.8, 0, 58, 21.7)
    a.body(-9.2, 5.6, 3, 52.9, 35.7, bottom=19)
    # Cross transept gable
    for side in (-1, 1):
        f = face(-1.8, side * 29.0, 0, 0, side)
        a.lean_lancet(f, 0, 5.2, 6.6, 10.2, lights=3, pane=a.dark)
        a.lean_lancet(f, 0, 19.5, 9.2, 13.2, lights=5, pane=a.blue)
        a.pediment_cap(f, 0, 35.7, 15.4, 11.1, .45, a.wall, style="tri")
        for x in (-8.5, 5.1):
            a.lean_pinnacle(x, side * 28.5, 33.0, 1.7, 8.6, ornate=(lod == 0))
    # Transept roof
    m.block(-1.8, 3.0, 35.7, 15.0, 53.6, 11.1, a.roof, top=(.25, 53.2))

    # Crossing ridge flèche (Sanktusová věžička)
    a.round_stage(-1.8, 3.6, [(46.2, 1.9), (51.5, 1.6)], a.copper, sides=(8, 6, 4)[lod])
    a.round_stage(-1.8, 3.6, [(51.5, 1.75), (62.8, .12)], a.copper, sides=(8, 6, 4)[lod])
    a.cross(-1.8, 3.6, 62.8, 1.1, mat=a.gold)

    # Golden Gate triple-arch portico + gilded Last Judgment mosaic field
    mosaic = material("Golden Gate Last Judgment mosaic", (.340, .210, .052), .72, .18)
    gate = face(8.2, -24.4, 0, 0, -1)
    for u in (-4.4, 0, 4.4):
        a.lean_lancet(gate, u, 2.0, 3.7, 8.6, lights=1, pane=a.dark)
        a.lean_lancet(gate, u, 11.2, 3.7, 3.2, lights=1, pane=mosaic)
    if lod < 2:
        _open_box(m, gate, -5.9, 5.9, 10.9, 11.3, -0.01, .22, a.trim)
        a.pediment_cap(gate, 0, 15.0, 11.8, 5.0, .42, a.wall, style="tri")
    m.block(10.4, -20.5, 16.0, 9.2, 8.5, 5.0, a.copper, top=(9.0, .2))

    # Twin 82 m West Spires + West Front + West Rose Window
    for y in (-12.1, 17.4):
        _west_tower(a, -55.9, y, 14.0, 14.5, 54.8, 82.0)
    west = face(-63.05, 3.0, 0, -1, 0)
    a.lean_lancet(west, 0, 0.2, 6.4, 13.5, lights=1, pane=a.dark)
    a.pediment_cap(west, 0, 14.0, 8.0, 6.5, .5, a.trim, style="tri")
    for u in (-10.3, 10.3):
        a.lean_lancet(west, u, .2, 4.8, 9.2, lights=1, pane=a.dark)
        a.pediment_cap(west, u, 9.6, 5.8, 4.2, .4, a.trim, style="tri")
    a.lean_rose(west, 0, 27.8, 4.9)
    a.pediment_cap(west, 0, 37.0, 18.8, 11.0, .48, a.wall, style="tri")
    if lod < 2:
        for u, h_nic in ((-4.2, 4.0), (0.0, 6.8), (4.2, 4.0)):
            a.lean_lancet(west, u, 37.6, 2.0, h_nic, lights=1, pane=a.dark)
        m.beam(west(-9.4, 37.0, .52), west(0, 48.0, .52), .48, a.trim)
        m.beam(west(9.4, 37.0, .52), west(0, 48.0, .52), .48, a.trim)
        a.cross(-63.3, 3.0, 48.0, 1.5, mat=a.trim)

    for x, y in ((-28, -22), (-18.6, -23.4), (27, -18.3), (43, -15.4),
                 (49.8, 18), (37, 24.1), (23.5, 24.8), (-22.8, 24.4)):
        a.lean_pinnacle(x, y, 22.0, 1.7, 7.2, ornate=(lod == 0))

    # 96.6 m Great South Tower
    _south_tower(a, -16.7, -21.3)


if __name__ == "__main__":
    export("prague-st-vitus", SIZE, build, grade=GRADE)
