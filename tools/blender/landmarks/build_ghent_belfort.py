"""Ghent's Belfort, Lakenhalle and dragon finial."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face, pinnacle
from landmark_mesh import export, material
from masonry import pediment, silhouette_spire


SIZE = (12.072,15.703)


def build(m,lod):
    a = Church(m,lod,(.246,.212,.165),(.331,.286,.232),(.077,.092,.084),base=-6)
    a.stage(0,0,11.86,15.35,a.base,34,window=(13,16,1),bands=(2,10,25))
    a.stage(0,0,10.8,13.2,34,56,window=(38,15,2),bands=(43,52))
    a.stage(0,0,9.3,10.0,56,68,window=(57.7,7.2,2),bands=(64,))
    a.parapet(0,0,11,11.5,65.6)
    for x in (-4.65,4.65):
        for y in (-4.68,4.68):
            a.round_stage(x,y,[(53,1.54),(63,1.42),(70,1.32)],a.wall,6)
            pinnacle(m,x,y,69.5,2.15,7.0,a.roof,lod)
    if lod == 2:
        silhouette_spire(m,0,0,67,89.7,4.9,2.55,a.roof)
    else:
        a.round_stage(0,0,[(67,4.98),(72,4.43),(77,3.38),(86,1.27),
                           (89.7,.26)],a.roof)
        for i in range(4):
            q = math.pi*i/2
            x,y = 3.9*math.cos(q),3.9*math.sin(q)
            pinnacle(m,x,y,71.5,1.52,6.7,a.roof,lod)
    m.beam((0,0,89),(0,0,91),.22,a.metal,sides=6)
    m.beam((-1.15,0,90.23),(.86,0,90.35),.25,a.metal,sides=6)
    wings = material("Copper dragon wings",(.23,.18,.105),.7,.58,double_sided=True)
    m.add([(0,0,90.2),(-.58,.81,90.95),(.64,.26,90.42),
           (-.58,-.81,90.95)],[(0,1,2),(0,2,3)],wings)

    m.block(12.45,13.4,a.base,12.8,42.4,16-a.base,a.wall)
    a.gable(-7.8,34.6,12.45,13.0,16,24.5,cross=True)
    for side in (-1,1):
        x = 12.45+6.43*side
        for i in range(11):
            y = -5.85+3.85*i
            f = face(x,y,0,side,0)
            a.window(f,0,6.1,2.62,8.2,lights=3)
            pediment(m,f,1.71,15.95,4.15,a.wall,a.trim,.60)
            if lod < 2:
                a.window(f,0,16.4,1.14,2.38,lights=1)
    for y in (-7.82,34.62):
        f = face(12.45,y,0,0,-1 if y < 0 else 1)
        a.window(f,0,7,5.3,9.7)
        pediment(m,f,6.4,16,8.4,a.wall,a.trim,.55)


if __name__ == "__main__":
    export("ghent-belfort",SIZE,build)
