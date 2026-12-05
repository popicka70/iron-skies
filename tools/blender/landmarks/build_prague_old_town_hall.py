"""Old Town Hall before the loss of the Gothic Revival wing in May 1945."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry, rotated
from gothic import face, pinnacle
from landmark_mesh import export, material
from masonry import pediment


SIZE = (69.188, 30.627)


def build(m, lod):
    a = CzechMasonry(m, lod, base=-6, stone=(.316, .261, .194))
    plasters = [material("Limewash "+name, rgb, .93) for name, rgb in (
        ("ochre", (.491, .329, .187)), ("warm white", (.55, .472, .355)),
        ("rosy", (.422, .277, .214)), ("sandstone", (.362, .291, .208)))]
    for x, y, length, width, eave, ridge, plaster in (
            (-27.5, -3.9, 12.4, 20.4, 16.2, 24.6, 0),
            (-15.4, -3.6, 12, 20.2, 17.6, 25.5, 1),
            (-2.1, -3.2, 14.8, 20.3, 18.1, 25.0, 2),
            (9.8, -2.5, 12.1, 20.2, 16.7, 23.6, 1)):
        a.range(x, y, length, width, 0, eave, ridge, plasters[plaster], basement=6)
    x, y, w, d = 15.8, -.9, 12.7, 17.6
    a.stage(x, y, w, d, a.base, 40.4, window=(32.1, 4.5, 1),
            bands=(4.4, 15.3, 28.1, 38.8))
    a.stage(x, y, w+.75, d+.75, 40.4, 46.8, window=(41.6, 3.8, 3), corners=False)
    a.gable(x-w/2-.55, x+w/2+.55, y, d+1.2, 46.8, 67.7, cross=False,
            hips=w*.46, mat=a.roof)
    a.cross(x, y, 67.7, 1.8)
    for dx in (-.41, .41):
        for dy in (-.42, .42):
            a.round_stage(x+w*dx, y+d*dy, [(39.0, .76), (41.5, 1.54),
                                           (48.2, 1.5)], a.wall)
            pinnacle(m, x+w*dx, y+d*dy, 48.2, 3.0, 9.6, a.roof, lod)
    for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        f = face(x+nx*w/2, y+ny*d/2, 0, nx, ny)
        m.beam(f(-2.95, 35.7, .12), f(2.95, 35.7, .12), 5.9, a.trim, depth=.24)
        for i in range(16):
            p, q = (math.tau*j/16 for j in (i, i+1))
            c = lambda u, radius: f(math.cos(u)*radius, 35.7+math.sin(u)*radius, .27)
            m.add([f(0, 35.7, .22), c(p, 2.6), c(q, 2.6)], [(0, 1, 2)], a.dark)
            if lod < 2:
                m.beam(c(p, 2.42), c(q, 2.42), .13, a.trim)
        m.beam(f(0, 35.7, .31), f(.62, 37.2, .31), .17, a.trim)
        m.beam(f(0, 35.7, .31), f(-.93, 35.0, .31), .17, a.trim)
    # The astronomical dial and calendar face the lane on the tower's south side.
    brass = material("Clock brass", (.44, .278, .069), .55, .38)
    clock = face(x, y-d/2, 0, 0, -1)
    for z, r in ((6.3, 1.6), (10.7, 1.75)):
        for i in range(24):
            p, q = (math.tau*j/24 for j in (i, i+1))
            c = lambda u, radius: clock(math.cos(u)*radius, z+math.sin(u)*radius, .16)
            m.add([clock(0, z, .11), c(p, r), c(q, r)], [(0, 1, 2)], a.dark)
            m.beam(c(p, r*.88), c(q, r*.88), .11, brass)
            if lod == 0 and i % 2 == 0:
                m.beam(c(p, r*.68), c(p, r*.84), .09, brass)
    a.body(20, 30.8, 2.25, 7.5, 18.2, bottom=6)
    a.apse(29, 2.25, 5.5, 4.4, 18.2, 22.2, bottom=6)
    for u in (22.7, 26.1, 29):
        a.window(face(u, 6., 0, 0, 1), 0, 9.4, 2.55, 7.1, lights=2)
    # The square-facing Revival range is absent from the present-day OSM ring.
    start = len(m.verts)
    a.range(0, 0, 48.5, 13.8, 0, 18.4, 26.4, plasters[3], basement=6)
    for u in (-20, -10, 0, 10, 20):
        f = face(u, 7.06, 0, 0, 1)
        pediment(m, f, 3.6, 18.1, 6.0, a.wall, a.trim, .5)
        a.window(f, 0, 12.1, 3.5, 5.0, lights=3)
        pinnacle(m, u, 7, 24.2, .72, 2.3, a.trim, lod)
    rotated(m, start, 32.1, 23.5, 61)


if __name__ == "__main__":
    export("prague-old-town-hall", SIZE, build, grade=(15, -10))
