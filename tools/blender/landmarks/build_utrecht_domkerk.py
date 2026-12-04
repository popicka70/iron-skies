"""The detached Utrecht Domkerk choir, transept and cloister ranges."""

import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face, pinnacle
from landmark_mesh import export


SIZE = (65.146,57.297)
GRADE = (-19,-1)


def build(m,lod):
    a = Church(m,lod,(.25,.211,.165),(.349,.287,.222),(.102,.098,.093),
               base=-10,brick=(.235,.142,.102))
    a.body(-21,17,2,43.0,17.2,mat=a.brick)
    a.body(-19,15,2,16.8,30.1)
    a.gable(-19,17,2,17,30.1,40.5)
    a.apse(15,2,16.9,17.5,17.2,25.9,mat=a.brick)
    a.apse(15,2,13.2,8.4,30.1,40.5,bottom=15)
    a.bays((-8,-2,4,10,16),(-20,23.5),8.4,30.1,centre=2,aisle=17.2)
    a.body(-22,-7,-.5,50,18.3)
    a.body(-20,-8,-.4,46,30)
    a.gable(-23.4,22.6,-14,12,30,40,cross=True)
    for y in (-23.4,22.6):
        a.front(y,-14,12,30,40,cross=True,rose=(22.5,3.3))
    f = face(-20,2,0,-1,0)
    a.window(f,0,12,7.2,15.1,lights=4)
    a.portal(f,0,4.4,6.4)
    a.hip_range([(-31.8,-23.8),(-17,-23.0),(-17,-12),(-32,-12)],8.7,12.4,mat=a.brick)
    a.hip_range([(-21.8,22),(18.1,23),(17.9,28.6),(-22,27.2)],9.4,14,mat=a.brick)
    a.hip_range([(12.4,12.3),(18.9,12.8),(18.5,23),(12,23)],9.4,13.8,mat=a.brick)
    for s in (-1,1):
        pinnacle(m,-19,s*19.7,28,1.5,4.1,a.trim,lod)
    a.round_stage(1.3,2,[(39,1.52),(43.5,1.53),(49,.15)],a.roof)
    a.cross(1.3,2,49,.8)


if __name__ == "__main__":
    export("utrecht-domkerk",SIZE,build,grade=GRADE)
