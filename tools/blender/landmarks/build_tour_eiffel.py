"""Tour Eiffel, wartime silhouette. See docs/art/landmark-references.md."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material


# Leg centre and square truss width at successive panel stations.
PIERS = (
    (1.8, 49.75, 12.6), (9, 46, 12.5), (18, 41.9, 12.0),
    (29, 37.7, 11.6), (41, 33.5, 11.4), (54.5, 29.0, 11.2),
    (61, 27.1, 10.8), (75, 24.2, 10.2), (89, 21.3, 10.0),
    (102, 18.6, 9.8), (115, 15.1, 9.5),
)

# Upper shaft half-width and height, retaining the curve at all three LODs.
SHAFT = (
    (115, 19.85), (126, 16.9), (139, 14.2), (153, 12.0), (167, 10.2),
    (181, 8.95), (195, 7.8), (209, 6.95), (224, 6.15), (238, 5.55),
    (252, 5.0), (264, 4.65), (276, 4.4),
)
FACES = ((1, 1), (-1, 1), (-1, -1), (1, -1))


def panel(m, rings, chord, web, gusset, lod, *, upper=False):
    for a, b in zip(rings, rings[1:]):
        for i in range(4):
            m.beam(a[i], b[i], chord, web[0])
            j = (i+1) % 4
            m.beam(a[i], a[j], chord*.65, web[1])
            m.beam(a[i], b[j], chord*(.43 if lod == 0 else .55), web[1])
            m.beam(a[j], b[i], chord*(.43 if lod == 0 else .55), web[2])
            if lod != 0:
                continue
            mid = [tuple((a[k][d]+b[k][d])/2 for d in range(3)) for k in (i, j)]
            m.beam(*mid, chord*.22, web[1])
            for k, point in zip((i,j), mid):
                m.beam(a[k], mid[1 if k == i else 0], chord*.17, web[2])
                m.beam(point, b[j if k == i else i], chord*.17, web[1])
            x, y, z = a[i]
            m.block(x, y, z-.38, chord*1.35, chord*1.35, .76, gusset)
            if not upper:
                # Raised joint/fastener heads along the outer edges of the main chord.
                for sign in (-1, 1):
                    m.beam((x+sign*.45, y-.62, z-.12), (x+sign*.45, y-.51, z-.12),
                           .16, gusset, sides=6)


def build(m, lod):
    paint = material("Yellow-brown paint", (.14,.085,.032) if lod == 2 else (.24,.154,.064),
                     .61, .26)
    light = material("Weathered ochre", (.19,.118,.049) if lod == 2 else (.31,.209,.101),
                     .68, .18)
    dark = material("Shadowed iron", (.079,.045,.02) if lod == 2 else (.135,.080,.037), .7, .23)
    joint = material("Iron connection plates", (.195,.122,.052), .64, .22)
    stone = material("Pale limestone", (.48,.42,.33), .89)
    cap = material("Limestone coping", (.64,.57,.45), .87)
    zinc = material("Grey zinc", (.17,.178,.174), .56, .48)
    glass = material("Dark pavilion glazing", (.046,.071,.074), .28, .22)
    trim = material("Pavilion glazing bars", (.57,.48,.30), .73)
    steel = (paint, light, dark)

    if lod == 2:
        # Lattice samples leave holes larger than their sub-pixel chords. Keep
        # open air between the legs, but represent each truss as a closed mass.
        silhouette = material("Distant iron silhouette", (.072,.041,.019), .94)
        stations = [(-3, 49.75, 17), *PIERS[::2]]
        for sx, sy in FACES:
            rings = [[(sx*c+dx*max(16,w)/2, sy*c+dy*max(16,w)/2, z)
                      for dx,dy in FACES] for z,c,w in stations]
            for a,b in zip(rings, rings[1:]):
                m.prism(a, b, silhouette)
        rings = [[(dx*max(9.5,r),dy*max(9.5,r),z) for dx,dy in FACES]
                 for z,r in SHAFT[::2]]
        for a,b in zip(rings, rings[1:]):
            m.prism(a,b,silhouette)
        for z,w,h in ((53,72,6),(112,41,6),(275,19,10)):
            m.block(0,0,z,w,w,h,silhouette)
        m.block(0,0,284,19,19,15,silhouette,top=(15,15))
        m.block(0,0,299,15,15,13,silhouette,top=(6,6))
        return

    stride = 2 if lod == 2 else 1
    for sx, sy in FACES:
        x, y = sx*49.75, sy*49.75
        m.block(x, y, -12, 25.5, 25.5, 13.4, stone, top=(23.8,23.8))
        m.block(x, y, 1.4, 23.8, 23.8, .45, cap)
        m.block(x, y, 1.85, 17.4, 17.4, 1.05, joint, top=(13.5,13.5))
        if lod == 0:
            for dx, dy in FACES:
                for row in range(5):
                    m.block(x+dx*(10.95-row*1.58), y+dy*11.74, -.12,
                            .035, .12, 1.35, cap)
        stations = PIERS[::stride]
        rings = [[(sx*c+dx*w/2, sy*c+dy*w/2, z) for dx,dy in FACES]
                 for z,c,w in stations]
        panel(m, rings, (1.12,1.30,1.65)[lod], steel, joint, lod)
        if lod < 2:
            for side in (-1,1):
                rail = [(sx*c+side*.65, sy*c, z) for z,c,_ in PIERS[:7]]
                for a,b in zip(rail, rail[1:]):
                    m.beam(a, b, .34, dark)
            m.block(sx*36.6, sy*37, 28.7, 3.2, 4.0, 2.8, glass)
            m.block(sx*36.6, sy*37, 31.5, 3.35, 4.15, .45, joint)

    # Four non-load-bearing great arches, with curved chords and open spandrels.
    steps = (32, 16, 8)[lod]
    for face in range(4):
        def p(x, y, z):
            return ((x,y,z), (-y,x,z), (-x,-y,z), (y,-x,z))[face]

        def arch(i, top):
            t = -1+2*i/steps
            return p(t*48.5, 33.5+17*t*t, 5+49*(1-t*t)**.84+(1.6 if top else 0))

        for i in range(steps):
            a,b,c,d = arch(i,False),arch(i+1,False),arch(i,True),arch(i+1,True)
            m.beam(a,b, (1.45,1.6,2.1)[lod], paint, depth=.8)
            m.beam(c,d, (1.0,1.2,1.55)[lod], light, depth=.65)
            m.beam(a,d, .37 if lod == 0 else .65, dark)
            if lod == 0:
                m.beam(a,c,.28,light)
                m.beam(b,c,.27,joint)
            if lod < 2 and i%2 == 0 and abs(c[face%2]) < 32 and c[2] < 51:
                m.beam(c, p((-1+2*i/steps)*48.5, 33.9, 54.7), .48, dark)

    panel(m, [[(dx*r,dy*r,z) for dx,dy in FACES] for z,r in SHAFT[::stride]],
          (1.06,1.24,1.92)[lod], steel, joint, lod, upper=True)

    # Stacked platforms with open perimeter trusses, Cornice and glazed pavilions.
    for z, half, depth in ((57,35.35,3.8),(115,20.2,3.0),(276,8.35,2.1)):
        m.block(0,0,z-.55,half*2,half*2,.55,dark)
        m.block(0,0,z,half*2+.45,half*2+.45,.39,paint)
        for i in range(4):
            def at(x, y, zz):
                return ((x,y,zz),(-y,x,zz),(-x,-y,zz),(y,-x,zz))[i]

            m.beam(at(-half,half,z-depth),at(half,half,z-depth), .83,paint)
            m.beam(at(-half,half,z+.55),at(half,half,z+.55), .46,light)
            bays = (max(8,int(half/1.5)), max(4,int(half/3)), 4)[lod]
            for k in range(bays):
                a,b = -half+2*half*k/bays,-half+2*half*(k+1)/bays
                m.beam(at(a,half,z-depth),at(b,half,z-.35),.47,light)
                m.beam(at(a,half,z-depth),at(a,half,z+1.55),.28,joint)
                if lod == 0:
                    m.beam(at(a,half,z-.35),at(b,half,z-depth),.27,dark)
                    m.beam(at(a,half,z+1.55),at(b,half,z+1.55),.20,light)
        if z == 276:
            continue
        for flip in (-1,1):
            cy = flip*(half-5)
            width, length, h = half*1.48, (8 if z == 57 else 5.2), (5.0 if z == 57 else 3.1)
            m.block(0,cy,z+.4,width,length,h,glass)
            m.block(0,cy,z+.4,width+.12,length+.12,.8,stone)
            m.block(0,cy,z+h+.4,width+1,length+1,1.75,zinc,
                    top=(width+.4,length*.42))
            if lod < 2:
                for i in range(int(width/1.65)+1):
                    x = (i/int(width/1.65)-.5)*width
                    for side in (-1,1):
                        m.block(x,cy+side*length/2,z+1.2,.23,.17,h-.8,trim)
                for side in (-1,1):
                    m.block(0,cy+side*length/2,z+2.55,width,.16,.22,trim)

    # The upper observation room, campanile and pre-TV beacon/mast.
    m.block(0,0,276.39,13,13,5.5,glass)
    m.block(0,0,281.89,14.4,14.4,1.5,zinc,top=(11.5,11.5))
    for sx,sy in FACES:
        m.beam((sx*6.6,sy*6.6,276.3),(sx*5.7,sy*5.7,283.4),.68,paint)
        m.beam((sx*5.45,sy*5.45,283.3),(sx*2.35,sy*2.35,294.5),.67,paint)
        m.beam((sx*4.4,sy*4.4,286),(sx*2.35,sy*2.35,294.5),.35,joint)
    for z,w,h,top,mat in ((285,8.2,.8,8.2,paint),(291,6.1,2.1,6.1,glass),
                         (294.3,5.9,3.7,3.3,zinc),(298,3.1,2.0,2.3,paint)):
        m.block(0,0,z,w,w,h,mat,top=(top,top))
    m.beam((0,0,299),(0,0,312),(.38,.48,.66)[lod],dark,sides=8,end_width=.18)


if __name__ == "__main__":
    export("tour-eiffel", (125, 125), build)
