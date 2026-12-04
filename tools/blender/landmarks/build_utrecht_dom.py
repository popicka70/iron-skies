"""Domtoren as restored in 1930; its former nave is intentionally absent."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face, pinnacle
from landmark_mesh import export
from masonry import silhouette_spire


SIZE = (19.555,19.536)


def build(m,lod):
    a = Church(m,lod,(.235,.190,.155),(.35,.293,.229),(.069,.084,.085),
               base=-3,brick=(.222,.124,.090))
    for s in (-1,1):
        m.block(0,s*6.96,a.base,19.25,5.47,14-a.base,a.brick)
    a.barrel(0,0,19.25,8.48,5,4.6,14)
    a.stage(0,0,19.25,19.3,14,39,window=(17,17,1),bands=(23,34.2),stone=a.brick)
    a.stage(0,0,16.3,16.28,39,69,window=(47,16.8,2),bands=(44,60,67))
    a.parapet(0,0,17.1,17.1,67.6,merlons=False)
    a.round_stage(0,0,[(68.7,8.4),(72.3,8.2),(91.7,7.8)],a.wall)
    a.cage(0,0,[(71.2,8.4,.63),(84,8.1,.52),(92.3,8,.50)],brace=False)
    for i in range(8):
        t = i*math.tau/8+math.pi/4
        u,v = math.cos(t),math.sin(t)
        f = face(7.46*u,7.46*v,0,u,v)
        for offset in (-1.35,1.35):
            a.window(f,offset,74,2.24,14.2,lights=2,pane=a.dark)
        if lod < 2:
            pinnacle(m,7.8*u,7.8*v,91,1.28,5.1,a.trim,lod)
    a.round_stage(0,0,[(91.5,8.25),(94.1,8.16),(94.6,7.7)],a.trim)
    if lod == 2:
        silhouette_spire(m,0,0,94.3,112.32,7.25,2.3,a.roof)
    else:
        a.round_stage(0,0,[(94.2,7.6),(98,6.12),(103,3.8),(111.1,.29)],a.roof)
        a.cross(0,0,111.1,1.22)


if __name__ == "__main__":
    export("utrecht-dom",SIZE,build,grade=(0,0))
