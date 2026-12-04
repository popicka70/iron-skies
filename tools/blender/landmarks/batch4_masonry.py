"""Architectural details shared by the Picardy, Brabant and Normandy builders."""

import math

from gothic import face, lancet, pinnacle
from landmark_mesh import material
from masonry import figure, pediment, section


class Masonry:
    def __init__(self, mesh, lod, stone, trim, roof, *, base=-8, brick=None):
        self.m = mesh
        self.lod = lod
        self.base = base
        self.wall = material("Weathered masonry", stone, .93)
        self.trim = material("Carved masonry", trim, .88)
        self.dark = material("Deep reveals", (.067, .055, .043), .98, double_sided=True)
        self.glass = material("Unlit glazing", (.055, .069, .074), .47, double_sided=True)
        self.blue = material("Blue-grey stained glass", (.037, .058, .079), .45, double_sided=True)
        self.roof = material("Weathered roof", roof, .84, .08)
        self.seam = material("Ridge and seams", tuple(x*1.22 for x in roof), .87, .08)
        self.brick = material("Fired brick", brick, .95) if brick else self.wall
        self.metal = material("Oxidized finials", (.185, .229, .195), .78, .35)

    def body(self, a, b, y, w, top, *, bottom=None, mat=None):
        bottom = self.base if bottom is None else bottom
        m = self.m
        m.block((a+b)/2, y, bottom, b-a, w, top-bottom, mat or self.wall)
        m.block((a+b)/2, y, top-.67, b-a+.25, w+.29, .49, self.trim)

    def gable(self, a, b, y, w, z, peak, *, cross=False, mat=None, hips=0, rolls=True):
        def place(x, u, v):
            return (u, x, v) if cross else (x, u, v)

        lo = [place(x, y+s*w/2, z) for x, s in ((a,-1),(b,-1),(b,1),(a,1))]
        ra, rb = place(a+hips, y, peak), place(b-hips, y, peak)
        faces = [(0,1,5,4),(1,2,5),(2,3,4,5),(3,0,4)]
        if cross:
            faces = [f[::-1] for f in faces]
        vertices = [*lo,ra,rb]
        self.m.add(vertices, (faces[0],faces[2]), mat or self.roof)
        self.m.add(vertices, (faces[1],faces[3]), (mat or self.roof) if hips else self.wall)
        self.m.beam(ra, rb, .20, self.seam)
        if self.lod < 2 and rolls:
            n = max(1, int((b-a)/(1.65, 5)[self.lod]))
            for i in range(1, n):
                t = i/n
                x = a+(b-a)*t
                for s in (-1, 1):
                    self.m.beam(place(x,y+s*w/2,z+.02),
                                place(x+hips*(1-2*t),y,peak+.03), .074, self.seam)

    def hip_range(self, corners, eave, peak, *, mat=None):
        m = self.m
        top = [(x,y,eave) for x,y in corners]
        m.prism([(x,y,self.base) for x,y in corners],top,mat or self.wall)
        ends = [tuple((a+b)/2 for a,b in zip(corners[i],corners[j]))
                for i,j in ((0,3),(1,2))]
        ridge = [(x*.96+xx*.04,y*.96+yy*.04,peak)
                 for (x,y),(xx,yy) in zip(ends,ends[::-1])]
        m.add([*top,*ridge],[(0,1,5,4),(1,2,5),(2,3,4,5),(3,0,4)],self.roof)
        m.beam(*ridge,.16,self.seam)
        for i in range(4):
            m.beam(top[i],top[(i+1)%4],.26,self.trim)

    def window(self, f, u, z, w, h, *, lights=3, pane=None):
        lancet(self.m, lambda v,t,p: f(u+v,z+t,p), w,h,
               pane or self.glass, self.trim, self.lod, lights=lights)

    def arch(self, f, u, z, w, h, *, flat=False, pane=None):
        m, lod = self.m, self.lod
        r = w/2
        n = (12, 8, 4)[lod]
        if flat:
            points = [(-r,0),(r,0),(r,h),(-r,h)]
        else:
            points = [(-r,0),(r,0)] + [(r*math.cos(i*math.pi/n),
                       h-r+r*math.sin(i*math.pi/n)) for i in range(n+1)]
        m.add([f(u+x,z+y,.056) for x,y in points], [tuple(range(len(points)))],
              pane or self.glass)
        for (x,y),(xx,yy) in zip(points,points[1:]+points[:1]):
            m.beam(f(u+x,z+y,.13), f(u+xx,z+yy,.13), max(.10,w*.084), self.trim)
        if lod < 2 and h > 2:
            m.beam(f(u,z,.15), f(u,z+h-.2,.15), .10, self.trim)
            m.beam(f(u-r,z+h*.45,.15),f(u+r,z+h*.45,.15),.12,self.trim)

    def rose(self, f, u, z, r):
        m, lod = self.m, self.lod
        n = (48, 24, 12)[lod]
        def p(radius, i, depth):
            a = math.tau*i/n
            return f(u+radius*math.cos(a), z+radius*math.sin(a), depth)
        for i in range(n):
            m.add([f(u,z,.06),p(r,i,.06),p(r,i+1,.06)],[(0,1,2)],
                  self.blue if (i//2)%3 else self.glass)
            for t in (1,.82,.50,.22)[:(4,3,2)[lod]]:
                m.beam(p(t*r,i,.19),p(t*r,i+1,.19),.043*r,self.trim)
            if i%(4 if lod == 0 else 2) == 0:
                m.beam(p(r*.19,i,.21),p(r*.94,i,.21),.041*r,self.trim)
                if lod == 0:
                    for j in (-1,1):
                        m.beam(p(r*.49,i,.22),p(r*.82,i+j,.22),.037*r,self.trim)

    def portal(self, f, u, w, h):
        for i in reversed(range((4,2,1)[self.lod])):
            a = lambda v,z,p: f(v,z,p+i*.23+.12)
            self.window(a,u,.15,w+i*.64,h+i*.57,lights=1,pane=self.dark)
        a = lambda v,z,p: f(u+v,z,p+.30)
        pediment(self.m,a,w*.62,h*.72,h*.72,self.wall,self.trim,.68)
        if self.lod < 2:
            for i in range((5,3)[self.lod]):
                t = (i+.5)/(5,3)[self.lod]-.5
                figure(self.m,a,t*w, h*.71, 1.43, self.trim, self.lod, i, depth=.43)

    def flyers(self, start, end, outer, *, h1, h2, width=2.5):
        m, lod = self.m, self.lod
        x,y = end
        m.block(x,y,self.base,width,width*1.26,outer-self.base,self.wall,
                top=(width*.72,width*.80))
        m.block(x,y,outer-.56,width*.84,width*.94,.68,self.trim)
        pinnacle(m,x,y,outer,width*.73,5.1,self.trim,lod)
        for low,high in ((outer*.62,h1),(outer-.9,h2)):
            n = (11,6,3)[lod]
            pts = [(x+(start[0]-x)*t,y+(start[1]-y)*t,low+(high-low)*t**.63)
                   for t in (i/n for i in range(n+1))]
            for a,b in zip(pts,pts[1:]):
                m.beam(a,b,width*.39,self.wall,depth=1.47)
                if lod < 2:
                    m.beam((a[0],a[1],a[2]+.57),(b[0],b[1],b[2]+.57),
                           width*.43,self.trim,depth=.34)

    def apse(self, x, y, rx, ry, eave, peak, *, bottom=None, mat=None):
        bottom = self.base if bottom is None else bottom
        n = (24,16,10)[self.lod]
        arc = [(x+rx*math.cos(a), y+ry*math.sin(a))
               for a in (math.pi*(i/n-.5) for i in range(n+1))]
        top = [(u,v,eave) for u,v in arc]
        self.m.prism([(u,v,bottom) for u,v in arc],top,mat or self.wall)
        self.m.add([*top,(x,y,peak)],[(i,i+1,n+1) for i in range(n)],self.roof)
        if self.lod < 2:
            for i in range(0,n+1,(1,2)[self.lod]):
                u,v = arc[i]
                self.m.beam((u,v,eave),(x,y,peak),.08,self.seam)

    def round_stage(self, x, y, levels, mat, sides=8, phase=math.pi/8):
        section(self.m,x,y,levels,mat,sides,phase)

    def cage(self, x, y, levels, *, n=8, phase=math.pi/8, brace=True, mat=None):
        m,lod = self.m,self.lod
        mat = mat or self.trim
        def p(i,r,z):
            angle = phase+math.tau*i/n
            return x+r*math.cos(angle),y+r*math.sin(angle),z
        for stage,((z,r,w),(top,rr,ww)) in enumerate(zip(levels,levels[1:])):
            for i in range(n):
                m.beam(p(i,r,z),p(i,rr,top),w,mat,
                       sides=(8,6,4)[lod],end_width=ww)
                m.beam(p(i,r,z),p(i+1,r,z),w*.75,mat)
                if brace and (lod < 2 or stage == 0):
                    for j in (-1,1):
                        m.beam(p(i,r,z+(top-z)*.11),p(i+j*.50,(r+rr)/2,z+(top-z)*.63),
                               w*.45,mat,end_width=ww*.57)
                    if lod == 0 and stage < 3:
                        for k in (.24,.47,.70):
                            ht, rad = z+(top-z)*k, r+(rr-r)*k
                            m.beam(p(i,rad,ht),p(i,rad+w*.52,ht+w*.7),
                                   w*.47,mat,sides=5,end_width=w*.23)

    def cross(self, x, y, z, h, mat=None):
        mat = mat or self.metal
        self.m.beam((x,y,z),(x,y,z+h),.095*h,mat,sides=6)
        for a,b in ((1,0),(0,1)):
            self.m.beam((x-a*h*.28,y-b*h*.28,z+h*.63),
                        (x+a*h*.28,y+b*h*.28,z+h*.63),.081*h,mat)
