"""Stonework and timber-roof profiles shared by the Czech landmarks."""

import math

from batch5_masonry import Church
from gothic import face, pinnacle
from landmark_mesh import material
from masonry import silhouette_spire


class CzechMasonry(Church):
    def __init__(self, mesh, lod, *, base=-8, stone=(.29, .258, .211),
                 trim=(.37, .328, .264), roof=(.061, .075, .075)):
        super().__init__(mesh, lod, stone, trim, roof, base=base)
        self.tile = material("Weathered red clay tile", (.245, .083, .039), .92)
        self.copper = material("Patinated copper", (.083, .188, .142), .79, .16)

    def spired_tower(self, x, y, w, d, shoulder, apex, *, bottom=None):
        bottom = self.base if bottom is None else bottom
        self.stage(x, y, w, d, bottom, shoulder*.66,
                   window=(shoulder*.34, shoulder*.24, 1), bands=(shoulder*.30,))
        self.stage(x, y, w*.94, d*.94, shoulder*.66, shoulder,
                   window=(shoulder*.72, shoulder*.21, 2))
        for i in (-1, 1):
            for j in (-1, 1):
                pinnacle(self.m, x+i*w*.401, y+j*d*.401, shoulder-1,
                         min(w, d)*.19, min(9, (apex-shoulder)*.39), self.trim, self.lod)
        radius = min(w, d)*.47
        if self.lod == 2:
            silhouette_spire(self.m, x, y, shoulder, apex, radius, radius*.42, self.roof)
        else:
            self.round_stage(x, y, [(shoulder, radius),
                                     (shoulder+4, radius*.74),
                                     (apex-1.2, .17)], self.roof)
            self.cross(x, y, apex-1.2, 1.2)

    def range(self, x, y, length, width, z, eave, ridge, plaster, *, cross=False,
              roof=None, basement=0, bay_pitch=5.7):
        """One plastered courtyard wing, with evenly spaced window bays."""
        m = self.m
        w, d = (width, length) if cross else (length, width)
        m.block(x, y, z-basement, w, d, eave-z+basement, plaster)
        m.block(x, y, eave-.52, w+.42, d+.42, .44, self.trim)
        long, across = (y, x) if cross else (x, y)
        self.gable(long-length/2-.2, long+length/2+.2, across, width+.6, eave, ridge,
                   cross=cross, hips=min(width*.42, length*.35), mat=roof or self.tile,
                   rolls=length < 40)
        if self.lod == 2 or bay_pitch is None:
            return
        floors = max(1, round((eave-z)/4.7))
        for sign in (-1, 1):
            nx, ny = (sign, 0) if cross else (0, sign)
            f = face(x+nx*w/2, y+ny*d/2, 0, nx, ny)
            bays = max(2, round(length/(bay_pitch if self.lod == 0 else bay_pitch*1.4)))
            for bay in range(bays):
                u = length*.90*((bay+.5)/bays-.5)
                for floor in range(floors):
                    lo = z+1.1+(eave-z)*floor/floors
                    if self.lod == 0:
                        self.arch(f, u, lo, 1.28, 2.0, flat=True)
                    else:
                        m.add([f(u+dx, lo+dz, .06) for dx, dz in
                               ((-.64, 0), (.64, 0), (.64, 2), (-.64, 2))],
                              [(0, 1, 2, 3)], self.glass)

    def onion(self, x, y, start, apex, radius, *, roof=None):
        roof = roof or self.copper
        h = apex-start
        self.round_stage(x, y, [(start, radius*.91), (start+h*.13, radius),
                                 (start+h*.28, radius*.9), (start+h*.44, radius*.53),
                                 (start+h*.64, radius*.26)], roof, (16, 12, 8)[self.lod])
        self.round_stage(x, y, [(start+h*.64, radius*.26), (start+h*.72, radius*.32),
                                 (start+h*.82, radius*.32)], self.dark)
        self.round_stage(x, y, [(start+h*.82, radius*.38), (start+h*.90, radius*.29),
                                 (apex, .10)], roof)


def rotated(mesh, start, x, y, degrees, *, z=0):
    """Place a subassembly drawn around its own plan origin."""
    co, si = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    mesh.verts[start:] = [(x+u*co-v*si, y+u*si+v*co, h+z)
                          for u, v, h in mesh.verts[start:]]
