"""The masonry gate towers on Charles Bridge, independent of the network deck."""

from czech_masonry import CzechMasonry
from gothic import face, pinnacle
from landmark_mesh import material


def gate_tower(m, lod, *, old_town):
    a = CzechMasonry(m, lod, base=-9, stone=(.228, .194, .149),
                     trim=(.347, .285, .210), roof=(.070, .078, .079))
    x, y = (0, 1.32) if old_town else (0, .1)
    depth, width, shoulder, apex = (11, 11.35, 32, 47) if old_town else (11.4, 10.1, 30, 45)
    opening = 4.75 if old_town else 4.55
    passage = 8 if old_town else 6.9
    if old_town:
        for s in (-1, 1):
            pier = (width-opening)/2
            m.block(x, y+s*(opening/2+pier/2), a.base, depth, pier, passage-a.base, a.wall)
        a.barrel(x, y, depth, opening, passage, opening*.47, 12.1)
    else:
        m.block(x, y, a.base, depth, width, 12.1-a.base, a.wall)
    a.stage(x, y, depth, width, 12.1, shoulder, window=(23.2, 4.7, 2),
            bands=(12.4, 18.4, shoulder-2.6))
    a.gable(-depth/2-.35, depth/2+.35, y, width+1.07, shoulder, apex,
            hips=depth*.43, mat=a.roof)
    for dx in (-.41, .41):
        for dy in (-.41, .41):
            u, v = x+dx*depth, y+dy*width
            a.round_stage(u, v, [(shoulder-3.0, .64), (shoulder-1.35, .93),
                                  (shoulder+1.25, .95)], a.wall)
            pinnacle(m, u, v, shoulder+1.25, 1.8, 3.6, a.roof, lod)
    f = face(depth/2+.015, y, 0, 1, 0)
    if old_town:
        f = face(-depth/2-.015, y, 0, -1, 0)
        m.block(0, -5.49, a.base, 2.65, 3.05, 14-a.base, a.wall)
        for u in (-3.45, 0, 3.45):
            a.window(f, u, 13.6, 1.8, 4.4, lights=1, pane=a.dark)
            m.beam(f(u, 13.55, .23), f(u, 16.25, .4), .7, a.trim, depth=.4)
            m.beam(f(u, 16.35, .4), f(u, 16.85, .4), .38, a.trim)
    else:
        # Judith's earlier tower and the lower linking gate are south of the main tower.
        jx, jy = .15, -18.55
        a.stage(jx, jy, 10.1, 11.5, a.base, 17.4, window=(10.7, 3.4, 1),
                bands=(7.2, 15.1), corners=False)
        a.gable(jx-5.3, jx+5.3, jy, 12.0, 17.4, 25.4, hips=4.7, mat=a.tile)
        gap = -8.75
        a.barrel(0, gap, 4.15, 6.8, 4.05, 3.1, 10.5)
        m.block(0, gap-3.48, a.base, 4.15, .55, 10.5-a.base, a.wall)
        m.block(0, gap+3.48, a.base, 4.15, .55, 10.5-a.base, a.wall)
        for i in range(5):
            m.block(0, gap+1.35*(i-2), 10.5, 4.26, .69, .91, a.trim)
    shield = material("Weathered heraldic stone", (.294, .206, .107), .92)
    for u in (-2.6, -1.3, 0, 1.3, 2.6):
        m.add([f(u-.41, 20.6, .2), f(u+.41, 20.6, .2), f(u+.41, 19.89, .2),
               f(u, 19.54, .2), f(u-.41, 19.89, .2)], [(0, 1, 2, 3, 4)], shield)
