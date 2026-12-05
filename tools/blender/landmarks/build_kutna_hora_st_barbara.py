"""The 1905-completed St Barbara's with three curved tent roofs and open flyers."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry
from gothic import face, pinnacle
from landmark_mesh import export


SIZE = (70.593, 46.147)


def tent(a, x, y, z, width, depth, apex):
    m = a.m
    def outline(level, scale):
        return [(x+u*width*scale, y+v*depth*scale, level) for u, v in
                ((-.5,-.5),(0,-.47),(.5,-.5),(.47,0),(.5,.5),
                 (0,.47),(-.5,.5),(-.47,0))]

    h = apex-z
    levels = [(z, 1), (z+h*.26, .69), (z+h*.51, .35),
              (z+h*.73, .20), (apex-1.2, .047)]
    if a.lod == 2:
        levels = [(z, 1), (z+h*.46, .45), (z+h*.77, .23), (apex-.9, .087)]
    for (bottom, scale), (top, end) in zip(levels, levels[1:]):
        lo, hi = outline(bottom, scale), outline(top, end)
        m.add(lo+hi, [(i,(i+1)%8,(i+1)%8+8,i+8) for i in range(8)], a.roof)
        if a.lod < 2:
            for i in (0, 2, 4, 6):
                m.beam(lo[i], hi[i], .14, a.seam)
    if a.lod == 2:
        m.block(x, y, apex-1, .55, .55, 1, a.roof, top=(.14,.14))
    else:
        a.cross(x, y, apex-1.2, 1.2)


def build(m, lod):
    a = CzechMasonry(m, lod, base=-10, stone=(.335, .296, .231),
                     trim=(.428, .377, .291), roof=(.070, .078, .075))
    a.body(-29.5, 15.6, 0, 42.2, 16.7)
    a.body(-29.5, 21.4, 0, 23.4, 28.6)
    a.apse(14.9, 0, 20.4, 14.7, 16.7, 23.9)
    a.apse(19.8, 0, 13.6, 9.1, 28.6, 31.7, bottom=16.7)
    for x, peak, w in ((-21.0,43.5,18), (-3.9,44.8,18), (13.6,44,17.9)):
        tent(a, x, 0, 28.1, w, 24.25, peak)
    a.bays((-26, -20.5, -15.1, -9.7, -4.2, 1.4, 7.0, 12.3),
           (-21.1,21.1), 11.7, 28.6, aisle=16.7, window=3.15)
    for side in (-1, 1):
        a.gable(-28.9, 15.2, side*16.55, 9.3, 16.7, 21.5, mat=a.copper)
        for x, y in ((21.6,12.9),(26.1,10.3),(31.5,6.0)):
            a.flyers((x-3, side*y*.55),(x,side*y),17, h1=20.7, h2=27.1,width=1.4)
    a.front(-29.63, 0, 15.8, 27.5, 36.4, rose=(20.2, 3.25))
    for y in (-12.1, 12.1):
        a.portal(face(-29.63, y, 0, -1, 0), 0, 3.34, 7.1)
        pinnacle(m, -28.9, y, 25.5, 2.0, 10.1, a.trim, lod)
    a.body(-33.8, -29.4, 0, 10.4, 8.8, mat=a.trim)
    a.portal(face(-34.03, 0, 0, -1, 0), 0, 4.3, 8.1)


if __name__ == "__main__":
    export("kutna-hora-st-barbara", SIZE, build, grade=(-34, 0))
