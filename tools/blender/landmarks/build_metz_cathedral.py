"""Saint-Étienne de Metz, with the Mutte and Chapitre straddling the nave."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face, pinnacle
from landmark_mesh import export
from masonry import pediment, silhouette_spire


SIZE = (137.826,57.731)
GRADE = (-69,0)


def build(m, lod):
    a = Church(m,lod,(.321,.231,.107),(.407,.309,.156),(.077,.102,.100),base=-9)
    a.body(-59,43,-.15,32.7,21.4)
    a.body(-68,48,-.33,16.75,44.7)
    a.gable(-68,49,-.33,17.0,44.6,58.6)
    a.body(-61,-52,12.6,10.4,21.4)
    a.body(-51,-39,-18.7,14.6,20.5)
    a.apse(44,-.7,23.4,17.3,21.4,31)
    a.apse(45,-.33,16.6,8.3,44.7,58.6,bottom=19)
    for side in (-1,1):
        a.gable(-58,42,side*12.3,8.15,21.4,28.2)
    a.bays((-53,-44,-34,-26,-10,-1,8,35,41),(-16.5,16.3),8.36,44.7,
           aisle=21.4,window=4.5,tall=True)
    a.body(15,41,-.5,50,21.6)
    a.body(16,34,-1,49,44.2)
    a.gable(-24.9,24.3,25,18.1,44.2,58.4,cross=True)
    for s in (-1,1):
        y = 24.7*s
        f = face(25,y,0,0,s)
        a.portal(f,0,6.6,11.6)
        a.window(f,0,17,12.8,25.3,lights=6,pane=a.blue)
        for x in (16.9,33.7):
            m.block(x,y,a.base,2.4,3.0,47-a.base,a.wall,top=(1.3,1.45))
            pinnacle(m,x,y,45,2,7,a.trim,lod)
    for x,y,top,shaft in ((-18.2,-22.2,88,68),(-22.8,12.2,69,55)):
        a.stage(x,y,10.8,11.7,a.base,44,window=(27,13,1),bands=(5,20,33))
        a.stage(x,y,10.05,10.65,44,shaft,window=(47,shaft-49,2),bands=(51,))
        a.parapet(x,y,10.6,11.1,shaft-1.15)
        for dx in (-4,4):
            for dy in (-4.3,4.3):
                pinnacle(m,x+dx,y+dy,shaft-3,1.65,6.8,a.trim,lod)
        if y > 0:
            a.stage(x,y,7.2,7.7,shaft,top-1.6,window=(57.5,7.1,2))
            a.parapet(x,y,7.75,8.2,top-1.5)
        elif lod == 2:
            silhouette_spire(m,x,y,shaft,top,4.05,2.05,a.roof)
        else:
            a.round_stage(x,y,[(shaft,4.55),(shaft+2,3.8),(top-1,.25)],a.trim)
            a.cross(x,y,top-1,1)
    f = face(-68,0,0,-1,0)
    a.portal(f,0,7.4,14)
    a.rose(f,0,32.1,6.65)
    pediment(m,f,8.5,44.7,13.9,a.wall,a.trim,.46)
    a.precinct_wall([(-66,22,1),(-51,27,-1),(-31,27,-1.7),(-10,26,-1),(7,26,0)],
                    bottom=-12)


if __name__ == "__main__":
    export("metz-cathedral",SIZE,build,grade=GRADE)
