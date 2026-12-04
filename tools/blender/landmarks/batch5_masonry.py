"""Masonry details for the batch-five towers and churches."""

import math

from batch4_masonry import Masonry
from gothic import face, pinnacle
from masonry import pediment


class Church(Masonry):
    def bays(self, positions, aisle_edges, nave_half, eave, *, aisle=17,
             window=3.7, sill=4, tall=False, centre=0):
        for side, edge in zip((-1, 1), aisle_edges):
            for x in positions:
                outer = face(x, edge, 0, 0, side)
                self.window(outer, 0, sill, window, aisle-sill-2, lights=3)
                inner = face(x, centre+side*nave_half, 0, 0, side)
                start = aisle+3 if not tall else aisle+1.5
                self.window(inner, 0, start, window*1.23, eave-start-1.6,
                            lights=4, pane=self.blue)
                pier = x+2.7
                if self.lod < 2:
                    self.flyers((pier, centre+side*nave_half), (pier, edge+side*.4),
                                aisle+1, h1=aisle+4, h2=eave-1.8, width=1.5)
                else:
                    self.m.block(pier, edge, self.base, 1.4, 1.75, aisle+2-self.base,
                                 self.wall)

    def front(self, x, y, width, eave, top, *, cross=False, rose=None):
        f = face(y, x, 0, 0, math.copysign(1, x)) if cross else face(x, y, 0, -1, 0)
        self.portal(f, 0, min(6.6, width*.38), min(10.3, eave*.42))
        if rose:
            self.rose(f, 0, rose[0], rose[1])
        pediment(self.m, f, width*.5, eave, top-eave, self.wall, self.trim, .45)

    def stage(self, x, y, width, depth, bottom, top, *, window=None, bands=(),
              corners=True, stone=None):
        m = self.m
        stone = stone or self.wall
        m.block(x, y, bottom, width, depth, top-bottom, stone)
        for z in (*bands, top-.65):
            m.block(x, y, z, width+.56, depth+.56, .61, self.trim)
        if corners:
            for i in (-1, 1):
                for j in (-1, 1):
                    m.block(x+i*(width/2-.56), y+j*(depth/2-.56), bottom,
                            1.39, 1.39, top-bottom, self.trim, top=(.98,.98))
        if window:
            sill, height, count = window
            for nx, ny in ((1,0),(-1,0),(0,1),(0,-1)):
                span = depth if nx else width
                f = face(x+nx*width/2, y+ny*depth/2, 0, nx, ny)
                for i in range(count):
                    u = span*.71*((i+.5)/count-.5)
                    self.window(f, u, sill, span*.63/count, height,
                                lights=2 if count == 1 else 1, pane=self.dark)

    def parapet(self, x, y, w, d, z, *, merlons=True):
        m = self.m
        for s in (-1, 1):
            m.block(x+s*(w/2-.31), y, z, .62, d, .86, self.wall)
            m.block(x, y+s*(d/2-.31), z, w, .62, .86, self.wall)
            if merlons:
                for xx in range(1, max(2, round(w/1.85))):
                    u = xx/max(2, round(w/1.85))-.5
                    m.block(x+u*w, y+s*(d/2-.31), z+.84, .71,.74,.66,self.trim)
                for yy in range(1, max(2, round(d/1.85))):
                    u = yy/max(2, round(d/1.85))-.5
                    m.block(x+s*(w/2-.31), y+u*d, z+.84, .74,.71,.66,self.trim)

    def flat_tower(self, x, y, w, d, top, *, brick=None):
        self.stage(x,y,w,d,self.base,top*.49,window=(8,top*.28,1),
                   bands=(2.3,top*.27),stone=brick)
        self.stage(x,y,w*.94,d*.94,top*.49,top*.76,
                   window=(top*.53,top*.19,2),bands=(top*.65,),stone=brick)
        self.stage(x,y,w*.88,d*.88,top*.76,top-1.5,
                   window=(top*.78,top*.16,2),stone=brick)
        self.parapet(x,y,w*.91,d*.91,top-1.5)
        for i in (-1,1):
            for j in (-1,1):
                pinnacle(self.m,x+i*w*.397,y+j*d*.397,top-5,1.08,5,
                         self.trim,self.lod)

    def precinct_wall(self, points, *, bottom=-15, width=1.2):
        for p,q in zip(points,points[1:]):
            x,y,z = p
            u,v,t = q
            dx,dy = u-x,v-y
            k = width/2/math.hypot(dx,dy)
            nx,ny = -dy*k,dx*k
            outline = [(x-nx,y-ny),(u-nx,v-ny),(u+nx,v+ny),(x+nx,y+ny)]
            self.m.prism([(a,b,bottom) for a,b in outline],
                         [(a,b,ht) for (a,b),ht in zip(outline,(z,t,t,z))], self.wall)
            self.m.beam(p,q,width+.3,self.trim,depth=.34)

    def barrel(self, x, y, depth, width, spring, rise, top, *, cross=False):
        """Solid spandrel above an unobstructed tunnel, axis along local X by default."""
        n = (18, 12, 8)[self.lod]
        def place(long, u, z):
            return (y+u,x+long,z) if cross else (x+long,y+u,z)

        rim = [(width/2*math.cos(math.pi*i/n), spring+rise*math.sin(math.pi*i/n))
               for i in range(n+1)]
        for (u,z),(v,t) in zip(rim,rim[1:]):
            lo = [place(dx,w,h) for dx,w,h in ((-depth/2,v,t),(depth/2,v,t),
                                                (depth/2,u,z),(-depth/2,u,z))]
            if cross:
                lo.reverse()
            self.m.prism(lo,[(px,py,top) for px,py,_ in lo],self.wall)
        if self.lod < 2:
            for dx in (-depth/2,depth/2):
                for (u,z),(v,t) in zip(rim,rim[1:]):
                    self.m.beam(place(dx,u,z),place(dx,v,t),.28,self.trim,depth=.4)
