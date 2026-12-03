"""Arc de Triomphe de l'Étoile, 1836 masonry and sculptural program."""

import math
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import figure


WIDTH, DEPTH, HEIGHT = 44.82, 22.21, 49.54


def build(m, lod):
    wall = material("Warm dressed limestone",(.54,.473,.389),.9)
    pale = material("Limestone mouldings",(.64,.565,.469),.86)
    vault = material("Sheltered limestone",(.40,.346,.28),.92)
    carving = material("Sculpture in limestone",(.69,.61,.523),.89)
    brass = material("Dark bronze",(.125,.101,.063),.72,.38)
    n = (36,18,8)[lod]
    a,b = WIDTH/2,DEPTH/2
    r,spring = 7.31,22.11
    side_r,side_spring = 4.22,14.46

    def carved_figure(frame, u, z, h, depth, pose):
        lean = (.09 if pose % 2 else -.10)
        gesture = (-1 if pose % 2 else 1)

        def at(x, y, p):
            return frame(u+x*h,z+y*h,depth+p*h)

        def volume(levels, *, folds=0):
            n = 12
            rings = []
            for x,y,p,rx,rp in levels:
                ring = []
                for i in range(n):
                    a=i*math.tau/n
                    ripple=1+folds*math.cos(5*a+3*y)
                    ring.append(at(x+rx*ripple*math.cos(a),y,p-rp*ripple*math.sin(a)))
                rings.append(ring)
            for a,b in zip(rings,rings[1:]):
                m.prism(a,b,carving)

        volume(((0,.28,.05,.18,.074),(.02,.42,.09,.16,.098),
                (lean*.38,.53,.105,.114,.092),(lean*.75,.67,.118,.165,.099),
                (lean,.756,.116,.147,.079),(lean,.79,.112,.054,.047)),folds=.09)
        volume(((lean,.76,.116,.048,.045),(lean,.80,.123,.062,.060),
                (lean,.825,.142,.085,.075),(lean,.87,.157,.091,.077),
                (lean,.929,.144,.082,.062),(lean,.958,.14,.038,.036)))
        m.beam(at(lean,.862,.22),at(lean,.835,.242),h*.042,carving,sides=8)
        for side in (-1,1):
            knee=(side*.066+gesture*.065,.219,.12)
            foot=(side*.125+gesture*.054,.048,.08)
            hip=(side*.087,.431,.073)
            m.beam(at(*hip),at(*knee),h*.143,carving,sides=10,end_width=h*.104)
            m.beam(at(*knee),at(*foot),h*.106,carving,sides=10,end_width=h*.060)
            m.beam(at(*foot),at(foot[0]+side*.044,.043,.144),h*.079,carving,sides=8)
            shoulder=(lean+side*.126,.711,.11)
            elbow=(lean+side*.251,.647+.134*(side==gesture),.17)
            palm=(lean+side*.313,.607+.304*(side==gesture),.19)
            m.beam(at(*shoulder),at(*elbow),h*.111,carving,sides=10,end_width=h*.073)
            m.beam(at(*elbow),at(*palm),h*.079,carving,sides=10,end_width=h*.046)
            m.beam(at(*palm),at(palm[0]+side*.035,palm[1]+.012,.194),h*.058,carving,sides=8)
        for pleat in (-.115,-.06,.02,.08,.134):
            mid=at(pleat+lean*.48,.474,.196-abs(pleat)*.29)
            m.beam(at(pleat+lean,.67,.195-abs(pleat)*.34),
                   mid,h*.029,carving,sides=6)
            m.beam(mid,at(pleat*1.52-lean*.22,.28,.119),h*.031,carving,sides=6)

    def lintel(frame, radius, base, peak, ztop, mat, *, trim=False):
        arch = [(radius*math.cos(i*math.pi/n),base+radius*math.sin(i*math.pi/n))
                for i in range(n+1)]
        for i,((x,z),(xx,zz)) in enumerate(zip(arch,arch[1:])):
            m.prism([frame(x,z,0),frame(xx,zz,0),frame(xx,ztop,0),frame(x,ztop,0)],
                    [frame(x,z,peak),frame(xx,zz,peak),frame(xx,ztop,peak),frame(x,ztop,peak)],
                    mat)
            if trim:
                for face in (0,peak):
                    m.beam(frame(x,z+.30,face),frame(xx,zz+.30,face),.43,pale)

    lintel(lambda u,z,p:(u,-b+p,z),r,spring,DEPTH,40.5,wall,trim=True)
    for sign in (-1,1):
        x = sign*(a+r)/2
        w = a-r
        for y in (-1,1):
            yc = y*(b+side_r)/2
            m.block(x,yc,-3,w,b-side_r,43.5,wall)
            for z,h,delta in ((0,1.05,.26),(1.05,.42,.18),(20.8,.47,.12),
                              (22.0,.38,.16),(38.6,.68,.26),(39.28,1.20,.42)):
                m.block(x,yc,z,w+delta,b-side_r+delta,h,pale)
        lintel(lambda u,z,p:(x+w/2-p,u,z),side_r,side_spring,w,40.5,wall)
        for y in (-1,1):
            m.beam((sign*r,y*(b+.07),.1),(sign*r,y*(b+.07),spring),.47,pale,
                   depth=.33)

    # Coffers follow the curve, dark recesses with four mitred borders.
    angles = (13,9,5)[lod]
    columns = (8,4,0)[lod]
    for i in range(angles):
        t = math.pi*(i+.5)/angles
        c,s = math.cos(t),math.sin(t)
        for j in range(columns):
            y = (j+.5-columns/2)*DEPTH/(columns+.65)
            def at(u,v,p):
                a2 = t+u/r
                return ((r-p)*math.cos(a2),y+v,spring+(r-p)*math.sin(a2))
            u,v = math.pi*r/angles*.37,DEPTH/(columns+.65)*.37
            pts = [at(-u,-v,.065),at(u,-v,.065),at(u,v,.065),at(-u,v,.065)]
            m.add(pts,[(0,1,2,3)],vault)
            for pa,pb in zip(pts,pts[1:]+pts[:1]):
                m.beam(pa,pb,.14,pale)
            if lod == 0:
                m.beam(at(0,0,.03),at(0,0,.16),.32,carving,sides=8)

    # Continuous sculptured frieze, attic shields and projecting cornice.
    for z,h,dx,dy,mat in ((40.5,.4,.5,.5,pale),(40.9,1.75,.65,.65,wall),
                         (42.65,.45,1.45,1.45,pale),(43.10,.83,2.1,2.1,pale),
                         (43.93,4.0,.08,.08,wall),(47.93,.55,.75,.75,pale),
                         (48.48,.61,1.35,1.35,pale),(49.09,.45,.6,.6,wall)):
        m.block(0,0,z,WIDTH+dx,DEPTH+dy,h,mat)
    for side in (-1,1):
        def wide_face(u,z,p):
            return -side*u,side*(b+p),z

        if lod < 2:
            for sign in (-1,1):
                def spandrel(u,z,p):
                    return wide_face(sign*(9.6+u),z,p)
                figure(m,spandrel,0,26.8,4.4,carving,lod,sign,depth=.17)
                for wing in (-1,1):
                    points = [spandrel(0,29.3,.46),spandrel(wing*1.41,31.8,.34),
                              spandrel(wing*3.1,33.2,.19),spandrel(wing*2.08,30.3,.28)]
                    m.add(points,[tuple(range(4)) if wing == 1 else (3,2,1,0)],carving)
                    for j in range(5 if lod == 0 else 3):
                        u = wing*(1.13+j*.29)
                        m.beam(spandrel(u,31.1+j*.35,.43),
                               spandrel(u*.73,29.89+j*.26,.48),.10,pale,sides=5)
        for axis in (0,1):
            half,edge = (b,a) if axis else (a,b)
            def face(u,z,p):
                return ((side*(edge+p),side*u,z) if axis else
                        (-side*u,side*(edge+p),z))
            for i in range(5 if axis else 10):
                u = (2*(i+.5)/(5 if axis else 10)-1)*(half-2.0)
                m.beam(face(u,44.55,.18),face(u,47.55,.18),2.33,carving,
                       sides=(12,8,6)[lod],depth=.45)
                if lod < 2:
                    m.beam(face(u-.54,45.68,.37),face(u+.54,46.84,.37),.19,pale)
            if lod < 2:
                count = (29 if axis else 55) if lod == 0 else (12 if axis else 23)
                for i in range(count):
                    u = (2*(i+.5)/count-1)*(half-.95)
                    figure(m,face,u,41.05,1.48,carving,lod,i,depth=.46)
                for i in range(int(half*2)-1):
                    u = i-half+1
                    p = face(u,43.2,.7)
                    m.block(*p,.34,.34,.38,pale)

        # Champs-Élysées: Departure and Triumph; avenue de la Grande-Armée:
        # Resistance and Peace.
        for sign in (-1,1):
            c = sign*15.25
            def scene(u,z,p):
                return (c-side*u,side*(b+p),z)
            m.block(c,side*(b+.24),3.7,8.65,.55,.79,pale)
            m.block(c,side*(b+.13),4.49,8.03,.36,14.5,wall)
            group = (side,sign)
            winged = group in ((1,-1),(-1,1))
            for i,(u,z,h,p) in enumerate((
                (-2.24,5.1,5.25,.28), (2.18,5.38,5.69,.30),
                (-.55,5.48,6.65,.54), (1.63,8.11,5.62,.37),
                (-2.02,9.35,5.06,.41), (.28,11.29 if winged else 10.02,6.32,.56))):
                if lod == 2 and i%2 == 0:
                    continue
                pose=i+(group[0]*group[1]>0)
                if lod == 0:
                    carved_figure(scene,u,z,h,p,pose)
                else:
                    figure(m,scene,u,z,h,carving,lod,pose,p)
            if winged:
                for wing in (-1,1):
                    pts = [scene(0,15,.9),scene(wing*1.5,18.1,.69),
                           scene(wing*4.17,19.1,.46),scene(wing*2.7,16,.48)]
                    m.add(pts,[tuple(range(4)) if wing < 0 else (3,2,1,0)],carving)
                    if lod < 2:
                        for k in range(8 if lod == 0 else 4):
                            t = k/(8 if lod == 0 else 4)
                            m.beam(scene(wing*(1.15+t*2.62),17.85+t*.96,.67),
                                   scene(wing*(.7+t*2),15.15+t*.76,.69),.14,carving)
            else:
                m.beam(scene(-2.8,11,.85),scene(-2.4,18.3,.77),.16,carving)
                m.beam(scene(1.7,14,.80),scene(3.66,17.4,.62),.13,carving)
            for u in (-2.4,0,2.4):
                figure(m,scene,u,33.15,3.8,carving,lod,sign,depth=.21)

    m.block(0,0,.09,2.2,4.2,.15,brass)
    m.beam((0,-1.34,.23),(0,-1.34,.47),.39,brass,sides=8)


if __name__ == "__main__":
    # OSM also includes the apron; do not inflate the masonry to its extent.
    export("arc-de-triomphe",(50.47,28.19),build,grade=(0,0))
