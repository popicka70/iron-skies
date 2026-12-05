"""Spilberk's pale barracks and brick bastions, grounded on separate terraces."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry, rotated
from landmark_mesh import export, material


SIZE = (289.167, 160.624)


def build(m, lod):
    a = CzechMasonry(m, lod, base=-36, stone=(.295, .245, .190),
                     trim=(.482, .384, .273))
    cream = material("Weathered ivory barracks", (.51, .442, .324), .95)
    for x, y, length, width, angle, floor, eave, roof in (
            (-35,-24,110,14,-5,-6,9,17), (-78,2,46,13,87,-8,8,15),
            (-34,23,86,14,-3,-5,10,18), (15,-8,66,13,88,-4,11,19),
            (32,16,23,11,89,-4,10,17), (64,25,62,12,90,-11,3,10),
            (74,-33,34,17,92,-13,0,7), (72,3,15,10,90,-9,3,8),
            (-14,68,56,6,-7,-13,-6,-2), (-85,59,12,9,-5,-14,-3,3)):
        start = len(m.verts)
        a.range(0,0,length,width,floor,eave,roof,cream,basement=13)
        rotated(m,start,x,y,angle)
    a.stage(28.2, 19.1, 7.1, 6.0, -13, 16.2, window=(9.1,4.1,1),
            bands=(4,), corners=False, stone=cream)
    a.gable(24.5,31.9,19.1,6.6,16.2,23.8,hips=3.2,mat=a.tile)
    a.onion(-73,-24,15.3,23.6,2.4)
    a.wall = material("Old rampart brick", (.265, .136, .084), .95)
    for path in (
            [(-144,-55,-21),(-105,-55,-15),(-97,-46,-12),(-51,-57,-10),
             (-52,-71,-15),(-35,-79,-14),(-15,-75,-12),(-12,-60,-9),
             (45,-62,-11),(48,-70,-13),(74,-69,-15),(75,-50,-12),
             (95,-49,-15),(100,-35,-16),(116,-34,-17),(143,-10,-20)],
            [(143,-9,-20),(143,-3,-19),(97,33,-12),(110,78,-16),
             (68,79,-14),(65,75,-12),(5,75,-11),(-79,79,-13),
             (-80,63,-11.1),(-88,70,-13),(-111,74,-15),(-111,40,-13)],
            [(-111,40,-13),(-104,33,-12),(-104,-17,-10),
             (-126,-15,-16),(-144,-55,-21)]):
        a.precinct_wall(path,bottom=-36,width=2.35)
    for side in (-1,1):
        a.precinct_wall([(-82,side*39,-5),(-43,side*44,-4),(14,side*43,-4),
                         (52,side*41,-8)],bottom=-23,width=1.55)


if __name__ == "__main__":
    export("spilberk-castle", SIZE, build)
