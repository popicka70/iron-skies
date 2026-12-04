"""Dover Castle above the Channel; see docs/art/landmark-references.md."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
from landmark_mesh import export, material
from masonry import panel, section


SIZE = (388.915, 692.057)
GRADE = (-82, 78)
DATUM = 109.76
# Local metre coordinates; the third column is the continental 30 m DEM at
# the wall turns, not a single level imposed across the chalk headland.
OUTER = [
    (-155,179,89.65), (-180,115,93.90), (-165,103,98.36), (-169,54,91.89), (-149,-39,83.91),
    (-167,-104,75.41), (-178,-202,71.24), (-170,-261,64.79), (-155,-287,63.03),
    (-103,-303,64.96), (-53,-308,68.66), (0,-312,69.64), (49,-323,58.52),
    (102,-308,73.68), (135,-284,91.27), (152,-227,99.71), (169,-173,100.98),
    (177,-116,102.13), (176,-76,99.48), (144,-30,94.50), (119,14,91.21),
    (128,47,85.88), (106,56,85.13), (23,130,88.26), (-45,217,93.74),
    (-130,321,97.35), (-136,246,92.29),
]
INNER = [
    (-141,132,98.71), (-112,151,101.14), (-79,150,103.80), (-43,129,103.74),
    (-27,96,106.57), (-27,59,111.42), (-50,30,111.91), (-82,16,107.19),
    (-111,25,102.35), (-138,44,97.75), (-150,81,99.87),
]


def build(m, lod):
    wall = material("Weathered Kentish ragstone rubble", (.188, .167, .124), .96)
    keep = material("Dover ragstone ashlar", (.234, .204, .155), .94)
    trim = material("Caen stone dressings", (.393, .337, .254), .91)
    shade = material("Unlit masonry apertures", (.025, .025, .022), .90, double_sided=True)
    slate = material("Weathered slate and lead", (.075, .089, .098), .82, .13)
    flint = material("St Mary flint rubble", (.126, .124, .110), .97)
    brick = material("Pharos Roman tile courses", (.274, .125, .074), .95)
    earth = material("Rampart earth and short grass", (.080, .099, .047), .99)

    def crenels(a, b, d, *, tops=1.30):
        x, y, z = a
        dx, dy, dz = (b[i]-a[i] for i in range(3))
        length = math.hypot(dx, dy)
        c, s = dx/length, dy/length
        count = max(1, round(length/(2.4, 3.9, 6.6)[lod]))
        for i in range(count):
            t = (i+.53)/count
            p = (x+dx*t, y+dy*t, z+dz*t+tops*.5)
            qs = [(p[0]+c*a, p[1]+s*a, p[2]) for a in (-.6,.6)]
            m.beam(*qs, d, wall, depth=tops)
            if lod == 0:
                m.beam((qs[0][0], qs[0][1], p[2]+tops*.50),
                       (qs[1][0], qs[1][1], p[2]+tops*.50), d+.12, trim, depth=.19)

    def curtain(a, b, w, h, *, bank=False):
        x, y, za = a
        xx, yy, zb = b
        d = math.hypot(xx-x, yy-y)
        u, v = (y-yy)*w/(2*d), (xx-x)*w/(2*d)
        # The visible coping follows each surveyed wall segment; a buried
        # footing bridges terrain bowing between those control points.
        top = [(x+u,y+v,za+h), (x-u,y-v,za+h), (xx-u,yy-v,zb+h), (xx+u,yy+v,zb+h)]
        m.prism([(ax, ay, gz-h-13) for ax, ay, gz in top], top, wall)
        if bank:
            dx, dy = -u*2/w, -v*2/w
            for p, q in zip((1.45, 6.3, 12.0), (6.3, 12.0, 17.0)):
                high = max(-8, 3.8-(p-1.45)*.70)
                low = max(-8, 3.8-(q-1.45)*.70)
                m.add([(x+p*dx,y+p*dy,za+high),(x+q*dx,y+q*dy,za+low),
                       (xx+q*dx,yy+q*dy,zb+low),(xx+p*dx,yy+p*dy,zb+high)],
                      [(0,1,2,3)], earth)
        m.beam((x,y,za+h-.16), (xx,yy,zb+h-.16), w+.30, trim, depth=.34)
        crenels((x+u*.70,y+v*.70,za+h), (xx+u*.70,yy+v*.70,zb+h), .78)
        if lod < 2:
            crenels((x-u*.70,y-v*.70,za+h), (xx-u*.70,yy-v*.70,zb+h), .69, tops=.96)

    def turret(x, y, z, r, h, *, covered=False):
        n = (28, 16, 10)[lod]
        section(m, x,y, [(z-12,r*1.12),(z+2,r*1.08),(z+4.0,r), (z+h-.9,r),
                          (z+h-.68,r*1.09),(z+h,r*1.09)], wall,n)
        section(m, x,y, [(z+h-.28,r*1.11),(z+h+.13,r*1.11)], trim,n)
        if covered:
            section(m,x,y,[(z+h,r*1.07),(z+h+1.9,r*.83),(z+h+4.6,.12)],slate,n)
        else:
            for i in range((14, 8, 6)[lod]):
                t = i*math.tau/(14,8,6)[lod]
                dx,dy = math.cos(t),math.sin(t)
                m.block(x+1.01*r*dx, y+1.01*r*dy, z+h, .86, .86, 1.36, wall)
                if lod == 0 and i%2==0:
                    f = face(x+(r+.045)*dx,y+(r+.045)*dy,z+h-4.1,dx,dy)
                    panel(m,f,.69,0,1.77,shade,trim,lod,arched=False)

    def square_tower(x,y,z,w,d,h):
        m.block(x,y,z-12,w,d,12+h,wall,top=(w*.91,d*.92))
        m.block(x,y,z+h-.45,w,d,.58,keep)
        for nx,ny in ((-1,0),(1,0),(0,-1),(0,1)):
            half=(d if nx else w)/2
            f=face(x+nx*w*.466,y+ny*d*.468,z,nx,ny)
            crenels(f(-half+.34,h+.1,.12),f(half-.34,h+.1,.12),1.02)
            if lod < 2:
                panel(m,f,.56,h-4.1,h-2.0,shade,trim,lod)

    def gate(x,y,z,angle,outer):
        n,t = math.cos(angle),math.sin(angle)
        f = face(x,y,z,n,t)
        start = len(m.verts)
        width, depth = (24,16) if outer else (20,13)
        # Two projecting towers bound the passage. Build the arch ring around
        # the void rather than painting a doorway on a filled curtain.
        for side in (-1,1):
            u=side*width*.36
            if outer:
                turret(u,4,z,4.35,16.3)
            else:
                square_tower(u,3,z,7.2,12.4,12.6)
            top = z+(13.8 if outer else 10.7)
            m.block(side*(width*.24+1.225),0,z-11,width*.48-2.45,depth,top-z+11,keep)
        r, spring, top = 2.45, z+3.1, z+(13.8 if outer else 10.7)
        steps = (14,10,6)[lod]
        for i in range(steps):
            a,b = (j*math.pi/steps for j in (i,i+1))
            u,v = r*math.cos(a),r*math.cos(b)
            za,zb = spring+r*math.sin(a),spring+r*math.sin(b)
            outline = [(v,-depth/2,zb),(v,-depth/2,top),(u,-depth/2,top),(u,-depth/2,za)]
            m.prism(outline,[(p,depth/2,h) for p,_,h in outline],keep)
            m.beam((u,depth/2+.1,za),(v,depth/2+.1,zb),.43,trim)
        bridge_y=13.0 if outer else 9.0
        m.block(0,bridge_y,z-.35,4.55,13 if outer else 8,.42,keep)
        m.block(0,0,top-.24,width*.78,depth+.38,.42,trim)
        for v in (-depth/2,depth/2):
            crenels((-width*.35,v,top),(width*.35,v,top),.88)
        for i in range(start,len(m.verts)):
            u,v,h=m.verts[i]
            m.verts[i]=f(-u,h-z,v)

    def approach(a,b,w,h,opening):
        length=math.dist(a[:2],b[:2])
        if length > opening:
            end=tuple(a[k]+(b[k]-a[k])*opening/length for k in range(3))
            curtain(end,b,w,h)

    for outline, w, h in ((OUTER, 3.1, 7.4), (INNER, 3.85, 10.1)):
        gate_index = 2 if outline is OUTER else 1
        objective = outline[gate_index]
        # Gate gaps leave the masonry passage open in both curtains.
        for i, (a, b) in enumerate(zip(outline, outline[1:]+outline[:1])):
            height = h-(1.4 if outline is OUTER and 7 <= i <= 13 else 0)
            if a == objective or b == objective:
                approach(objective,b if a == objective else a,w,height,7)
            else:
                curtain(a,b,w,height,bank=outline is OUTER)
            if i == gate_index:
                continue
            if outline is INNER:
                square_tower(*a,8.7,8.8,height+2.35)
                if i in (2,4,7,9):
                    mid=tuple((a[k]+b[k])/2 for k in range(3))
                    square_tower(*mid,7.6,7.4,height+1.9)
            elif i in (0,1,3,5,6,8,11,13,15,17,19,21,23,25):
                turret(*a,4.12,height+2.35,covered=i in (0,19,23))
        before,after=outline[gate_index-1],outline[gate_index+1]
        angle=math.atan2(before[0]-after[0],after[1]-before[1])
        if outline is INNER:
            angle+=math.pi
        gate(*objective,angle,outline is OUTER)

    # The five exposed faces of Avranches project over the eastern ditch.
    x,y,z = 106,56,85.13
    angles = [(i+.5)*math.pi/4 for i in range(-3,3)]
    def avranches_outline(r,h):
        return [(x+r*math.cos(a),y+r*math.sin(a),z+h) for a in angles]
    for r1,h1,r2,h2 in ((6.2,-11,6.2,2),(6.2,2,5.65,2.4),
                         (5.65,2.4,5.65,10.15),(5.65,10.15,5.9,10.5),
                         (5.9,10.5,5.85,12.2)):
        m.prism(avranches_outline(r1,h1),avranches_outline(r2,h2),keep)
    section(m,x-3.1,y+4.15,[(z-8,2.0),(z+12.2,1.8),(z+14.2,1.8)],wall,8)
    top_edge = avranches_outline(5.85,12.2)
    for i,(a,b) in enumerate(zip(top_edge,top_edge[1:])):
        crenels(a,b,.72,tops=.92)
        nx,ny=math.cos((i-2)*math.pi/4),math.sin((i-2)*math.pi/4)
        f=face(x+5.23*nx,y+5.23*ny,z,nx,ny)
        panel(m,f,.57,3.05+i*.13,6.1+i*.13,shade,trim,lod)
        panel(m,f,.52,7.36,9.98,shade,trim,lod)

    def gabled(a,b,y,w,z,peak,roof=slate):
        m.prism([(a,y-w/2,z),(a,y+w/2,z),(a,y,peak)],
                [(b,y-w/2,z),(b,y+w/2,z),(b,y,peak)],roof)
        if lod < 2:
            m.beam((a,y,peak),(b,y,peak),.25,trim)

    # Square Norman Great Tower, clasping buttresses and two-storey forebuilding.
    x, y, z = *GRADE, DATUM
    m.block(x,y,z-8,30.05,29.9,29.25,keep)
    for b in (1.25,6.53,13.43,19.36,20.78):
        m.block(x,y,z+b,30.67,30.51,.49,trim)
    m.block(x,y,z+20.81,30.34,30.1,.64,trim)
    m.block(x,y,z+20.63,27.7,27.7,.67,slate)
    for dx in (-1,1):
        for dy in (-1,1):
            px,py=x+dx*14.15,y+dy*14.04
            m.block(px,py,z-8,4.14,4.2,32.15,keep,top=(3.79,3.83))
            m.block(px,py,z+23.55,4.31,4.39,.47,trim)
            for bx in (-1,1):
                for by in (-1,1):
                    m.block(px+bx*1.45,py+by*1.46,z+23.92,1.13,1.13,1.38,keep)
    for nx,ny in ((-1,0),(1,0),(0,-1),(0,1)):
        f=face(x+nx*15.05,y+ny*15.00,z,nx,ny)
        m.block(x+nx*14.96,y+ny*14.96,z-6,1.33 if nx else 2.98, 1.33 if ny else 2.98,26.9,trim)
        crenels(f(-14.53,21.43,.05), f(14.53,21.43,.05), .96, tops=1.83)
        for k in (3.4,8.1,12.8,17.4):
            m.beam(f(-14.65,k,-.08),f(14.65,k,-.08),.37,trim,depth=.34)
        for u in (-9.8,-4.05,4.05,9.8):
            for zz,h,w in ((3.14,1.42,.51),(9.11,2.98,1.48),(15.58,3.32,1.63)):
                if lod == 2 and zz < 9:
                    continue
                p=lambda a,b,c: f(u+a,zz+b,c)
                panel(m,p,w,0,h,shade,trim,lod)
                if lod == 0 and zz>8:
                    m.beam(p(0,0,.2),p(0,h-.23,.2),.23,trim)
            if lod == 0:
                for i in range(2,20,2):
                    m.beam(f(u-1.6,i,.03),f(u+1.65,i,.03),.095,wall,depth=.07)
    for xx,yy,w,d,h in ((x+12.6,y-19.85,10.4,11.75,11.2),
                        (x+20.76,y-11.19,10.3,17.1,14.2),
                        (x+19.65,y+1.2,8.35,8.94,15.4)):
        m.block(xx,yy,z-7,w,d,h+7,keep)
        gabled(xx-w*.522,xx+w*.522,yy,d+.33,z+h,z+h+2.35)
        for u in (-w*.27,0,w*.27):
            panel(m,face(xx+u,yy-d/2-.022,z+4.8,0,-1),1.7,0,4.1,shade,trim,lod)
    for i in range(15):
        m.block(x+19.2+i*.33,y-29.0+i*.96,z-2.6,3.3,1.09,2.95+i*.49,keep)
    for xx,yy,h in ((x+11,y-25,9.1),(x+26,y-19,13.2),(x+25,y-4,15.1)):
        square_tower(xx,yy,z,3.8,4.0,h)

    # St Mary in Castro and the ruined octagonal Roman lighthouse next to it.
    for xx,yy,zz,w,d,h in ((6,-100,112.82,24.4,8.9,9.3), (6.6,-100,112.82,8.0,12.4,16.3),
                            (21.5,-100,112.12,10.2,6.66,8.3)):
        m.block(xx,yy,zz-8,w,d,h+8,flint)
        if h < 15:
            gabled(xx-w*.51,xx+w*.51,yy,d+.3,zz+h,zz+h+d*.43)
        else:
            m.block(xx,yy,zz+h-.3,w+.66,d+.70,.37,trim)
            m.block(xx,yy,zz+h,w+.38,d+.43,1.05,flint)
            for s in (-1,1):
                crenels((xx-w*.52,yy+s*d*.51,zz+h+.8),
                        (xx+w*.52,yy+s*d*.51,zz+h+.8),.64,tops=.68)
        for s in (-1,1):
            m.block(xx,yy+s*d/2,zz+1,w+.17,.24,.41,trim)
            for u in (-w*.32,0,w*.32):
                panel(m,face(xx+u,yy+s*(d/2+.033),zz+3,0,s),1.24,0,3.44,shade,trim,lod)
    x,y,z=-12,-98,111.25
    phase=math.pi/8
    section(m,x,y,[(z-7,4.6),(z+3.1,4.45),(z+6.6,4.04),(z+10.1,3.84),
                   (z+13.8,3.55),(z+17.6,3.43),(z+18.6,3.38)],flint,8,phase)
    for zz,r in ((3.12,4.45),(5.4,4.21),(7.63,4.03),(10.1,3.84),(13.8,3.55)):
        section(m,x,y,[(z+zz,r+.06),(z+zz+.36,r+.055)],brick,8,phase)
    for i in range(8):
        angle=i*math.tau/8
        c,s=math.cos(angle),math.sin(angle)
        m.block(x+3.01*c,y+3.01*s,z+18.4,.89,.89,.60+(i%3)*.16,flint)
        for zz,r in ((2,4.32),(7.8,3.73),(13.9,3.26)):
            panel(m,face(x+r*c,y+r*s,z+zz,c,s),.97,0,2.38,shade,trim,lod)

    # One low courtyard range, and the long southern service ranges flanking the bluff.
    for x,y,z,w,d,h in ((-41,95,109.15,15,34,8.9),(-120,51,102.48,24,10.5,9.4),
                        (76,-245,96.05,44,14.4,10.6),(99,-206,97.29,32,14.6,11.1),
                        (-91,-204,85.67,44,11.7,8.9)):
        m.block(x,y,z-9,w,d,h+9,wall)
        gabled(x-w*.51,x+w*.51,y,d+.65,z+h,z+h+d*.43)
        for step in range((8,5,3)[lod]):
            u=x+w*((step+.5)/(8,5,3)[lod]-.5)
            for side in (-1,1):
                panel(m,face(u,y+side*(d/2+.02),z+2,0,side),1.29,0,3.9,
                      shade,trim,lod,arched=False)

    for i, (x, y, z) in enumerate(m.verts):
        m.verts[i] = x, y, z-DATUM


if __name__ == "__main__":
    export("dover-castle", SIZE, build, grade=GRADE)
