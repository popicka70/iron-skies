"""Notre-Dame de Bayeux with the Romanesque westwork and copper cupola."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face, pinnacle
from landmark_mesh import export, material
from masonry import silhouette_spire


SIZE = (104.604,57.215)
GRADE = (-52,-8)


def build(m,lod):
    a = Church(m,lod,(.273,.226,.166),(.35,.295,.22),(.077,.093,.092),base=-11)
    copper = material("Weathered copper cupola",(.117,.186,.158),.8,.24)
    y = -7.5
    a.body(-49,31,-7.65,34,17.8)
    a.body(-49,35,y,15.5,28.5)
    a.gable(-50,35,y,15.9,28.5,38.3)
    a.apse(32.4,y,17.3,16.5,17.8,25)
    a.apse(33.9,y,9.85,7.8,28.5,38.3,bottom=15)
    a.bays((-34,-28,-22,-16,-10,11,17,23,29),(-24.45,9.3),7.75,28.5,
           aisle=17.8,window=3.0,centre=y)
    a.body(-13.6,4.2,1.0,53.8,17.8)
    a.body(-12,3,1.0,53.8,28.0)
    a.gable(-25.9,27.9,-4.5,15,28,37.9,cross=True)
    for yy in (-25.9,27.9):
        a.front(yy,-4.5,15,28,37.9,cross=True,rose=(22.5,3.6))
    a.hip_range([(-47.5,9),(-37.8,9),(-37.5,22.6),(-46.9,22.8)],14,19)
    a.body(4,21,10.8,5.2,16.2)

    for ty,top in ((-18.0,76.6),(1.6,74.6)):
        x = -46
        a.stage(x,ty,11.1,11.1,a.base,29,window=(15,10,1),bands=(1.5,10,25))
        a.stage(x,ty,10.0,9.9,29,47,window=(33,11,2),bands=(39,))
        a.parapet(x,ty,10.3,10.3,46.6,merlons=False)
        if lod == 2:
            silhouette_spire(m,x,ty,46.8,top,5.45,2.9,a.roof)
        else:
            a.round_stage(x,ty,[(46.6,5.54),(52,4.35),(top-.85,.20)],a.roof)
            a.cross(x,ty,top-.85,.85)
        for dx in (-4.4,4.4):
            for dy in (-4.4,4.4):
                pinnacle(m,x+dx,ty+dy,46.7,1.32,7.5,a.trim,lod)
    f = face(-51.5,-8,0,-1,0)
    for u in (-9.8,0,9.8):
        a.portal(f,u,4.65,9.5 if u else 11)
    a.window(f,0,15,7.1,11.9,lights=4)

    x = -4.5
    a.stage(x,y,14,14,31,41,window=(34,5.7,2))
    a.round_stage(x,y,[(40,7.5),(42.3,7.85),(56,7.13)],a.wall)
    a.round_stage(x,y,[(55.7,7.58),(58,7.58),(62,6.62),(66,5.04),
                       (68.5,2.56),(71.1,1.63)],copper)
    a.round_stage(x,y,[(70.7,1.85),(73.5,1.6),(74.2,.39)],a.trim)
    a.cross(x,y,74.1,.9)


if __name__ == "__main__":
    export("bayeux-cathedral",SIZE,build,grade=GRADE)
