"""Great Tower, Marian Tower and the stepped Imperial Palace of Karlstejn."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry, rotated
from gothic import face, pinnacle
from landmark_mesh import export


SIZE = (26.848, 17.037)


def build(m, lod):
    a = CzechMasonry(m, lod, stone=(.341, .299, .235), trim=(.422, .369, .283))
    for x, y, size, z, eave, apex, yaw in (
            (0, 0, (26.0, 16.5), 0, 39.5, 60, 0),
            (47.1, -.8, (24, 17.5), -3, 22.8, 39, 3.5),
            (74.5, 3.8, (48, 12), -12, 12.9, 22.1, 102.3),
            (58.0, 20.5, (17.1, 10.4), -10, 12.6, 20.0, 12.5),
            (96.9, -49.6, (42.5, 9.2), -21, -5.5, -.4, 93.5)):
        start = len(m.verts)
        a.range(0, 0, *size, z, eave, apex, a.wall, roof=a.roof, basement=13)
        if x in (0, 47.1):
            a.parapet(0, 0, size[0]+.6, size[1]+.6, eave-.8, merlons=lod < 2)
        rotated(m, start, x, y, yaw)
    a.round_stage(71, 26, [(-24,4.4),(12.6,4.4),(14.3,4.6)], a.wall, 10)
    pinnacle(m, 71, 26, 14.3, 8.7, 10.2, a.roof, lod)
    a.stage(69,-38,6.5,7.4,-26,-.6, window=(-8,4,1), bands=(-11,), corners=False)
    a.gable(65.5,72.6,-38,7.9,-.6,7.3, hips=2.7, mat=a.roof)
    a.round_stage(88, -112, [(-55,5.2),(-35,5.2),(-31.5,4.95)], a.wall, 12)
    pinnacle(m, 88, -112, -31.5, 10.1, 8.2, a.roof, lod)
    for path in (
            [(-14,-9,3),(-9,-16,2),(10,-16,2),(32,-11,.5),(36,-10,.6)],
            [(-14,9,3),(9,12,2),(31,13,-1),(39,10,-2)],
            [(58,-9,-1),(60,-22,-6),(67,-35,-6),(88,-32,-11),(100,-39,-14)],
            [(99,-65,-16),(95,-86,-24),(92,-102,-32),(88,-111,-33)]):
        a.precinct_wall(path, bottom=-54, width=1.55)
    for u in (-7.5, 0, 7.5):
        a.arch(face(0, -8.25, 0, 0, -1), u, 21.0, 1.65, 4.65)


if __name__ == "__main__":
    export("karlstejn-castle", SIZE, build)
