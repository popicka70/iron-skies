"""Fittings shared by the two inline-engine hero cockpits."""

import math

import bmesh
from mathutils import Vector

from aircraft_common import material


def sweep(c, name, path, radius, material="frame"):
    points = [Vector(p) for p in path]
    samples = []
    for a,b in zip(points,points[1:]):
        steps = max(1, math.ceil((b-a).length/.018))
        samples.extend(a.lerp(b,i/steps) for i in range(steps))
    return c.tube(name,samples+[points[-1]],radius,material,2)


def finish(c, name, paint, frame):
    c.mat["paint"] = material("Cockpit" + name, paint, .61, .18)
    c.mat["frame"] = material("Cockpit" + name + "Frame", frame, .57, .21)


def plaque(c, name, x, y, z, width, height, horizontal=False):
    corners = [(x + u*width/2, y + (v*height/2 if horizontal else 0),
                z + (0 if horizontal else v*height/2))
               for u, v in ((-1,-1), (1,-1), (1,1), (-1,1))]
    c.badge(name, corners)


def dashboard(c, outline, y):
    c.plate("Instrument board backing", outline, y, .022, "paint", .004)
    face = c.mesh("Instrument board face", [(x,y-.003,z) for x,z in outline],
                  [tuple(range(len(outline)))], "panel")
    if face.data.polygons[0].normal.y > 0:
        face.data.flip_normals()
    upper = outline[2:]
    c.skin("Formed metal coaming", [[(x,y-.013,z),(x*.93,y+.12,z+.012)]
                                  for x,z in upper], "black", .008)
    c.tube("Padded coaming roll", [(x,y-.014,z) for x,z in upper], .009, "rubber", 3)
    for x,z in outline:
        c.screw((x*.967,y-.002,z*.94+.03), .0036)


def flight_instruments(c, y, horizon, airspeed, climb, altimeter, direction, clock):
    for name, dimensions, action in (
        ("Horizon", horizon, "horizon"), ("Airspeed", airspeed, "needle"),
        ("Climb", climb, "needle"), ("Altitude", altimeter, "needle"),
        ("Direction", direction, "card"), ("Clock", clock, None),
    ):
        x,z,r = dimensions
        c.instrument(name,x,y,z,r,action)
    x,z,r = altimeter
    c.face("Altimeter inset dial", (x,y-.007,z-r*.29), r*.29, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (x,y-.010,z-r*.29), r*.26, .0008)
    x,z,r = horizon
    c.live.append(c.disk("SlipBall", (x,y-.016,z-r*.76), .0034,.004,"ink",16))


def trim(c, axis, x, y, z, r):
    c.box(axis + " trim gearbox", (x,y+.014,z), (r*2.15,.046,r*2.15), "paint", .005)
    c.disk(axis + " trim hub", (x,y-.016,z), r*.38,.035,"steel",22)
    ring = [(x+a, y-.028, z+b) for a,_,b in c.circle(r, segments=32)]
    c.tube(axis + " trim handwheel", ring+[ring[0]], r*.14,"black",2)
    for i in (0, 11, 21):
        c.rod(axis + " trim spoke", (x,y-.028,z), ring[i], r*.095,"black",14)
    c.instrument(axis + "Trim",x,y+.012,z+r*1.55,r*.48,"needle")
    c.box(axis + " trim scale mount", (x,y+.030,z+r*1.55),
          (r*1.13,.038,r*1.12),"paint",.004)


def sight(c, key, x, y, z, panel_y, panel_top, width):
    c.tube(key + " mounting bracket", [(x,panel_y+.042,panel_top-.028),
             (x,panel_y+.042,z-.068),(x,y,z-.068)], .013,"steel",3)
    c.box(key + " mount flange", (x,y,z-.065), (width*.74,.064,.021),"paint",.006)
    c.box(key + " housing", (x,y,z-.038), (width*.82,.062,.047),"black",.011)
    c.disk("Collimator ferrule",(x,y,z-.008), width*.25,.018,"steel",28,(0,0,1))
    c.disk("Collimator lens",(x,y,z+.002), width*.21,.004,"black",28,(0,0,1))
    plaque(c,"Sight",x,y-.032,z-.040,width*.65,.023)
    corners = [(x-width/2,y-.037,z+.005),(x+width/2,y-.037,z+.005),
               (x+width/2,y+.004,z+.079),(x-width/2,y+.004,z+.079)]
    c.pane("ReflectorPane",corners)
    # Give the mounted pane enough surface samples to include its supported edges.
    glass = c.live[-1].data
    mesh = bmesh.new()
    mesh.from_mesh(glass)
    bmesh.ops.subdivide_edges(mesh, edges=list(mesh.edges), cuts=4, use_grid_fill=True)
    mesh.to_mesh(glass)
    mesh.free()
    c.rod("Reflector lower cradle", corners[0],corners[1],.0045,"steel")
    for s in (0,1):
        c.tube("Reflector support", [(corners[s][0]*.94+x*.06,y,z-.04),
               corners[s],corners[3-s]],.004,"steel",2)


def seat(c, name, x, y, floor, width, back_height, upholstery="leather"):
    for s in (-1,1):
        xx = x+s*width*.29
        c.box(name + " seat rail", (xx,y,floor+.014), (.045,.42,.035),"steel",.004)
        c.box(name + " seat pedestal", (xx,y-.028,floor+.072), (.05,.27,.112),"paint",.008)
    c.box(name + " seat pan", (x,y,floor+.143), (width,.326,.058),"paint",.020)
    c.box(name + " seat cushion", (x,y+.012,floor+.18), (width*.89,.292,.040),upholstery,.018)
    c.box(name + " back shell", (x,y-.149,floor+.158+back_height/2),
          (width,.046,back_height),"paint",.016,(.08,0,0))
    c.box(name + " back pad", (x,y-.115,floor+.17+back_height/2),
          (width*.87,.048,back_height*.95),upholstery,.019,(.08,0,0))
    for s in (-1,1):
        u = x+s*width*.27
        c.skin(name + " shoulder belt", [[(u-.021,yy,zz),(u+.021,yy,zz)]
            for yy,zz in ((y-.158,floor+.16+back_height),
                          (y-.104,floor+.155+back_height),
                          (y-.087,floor+.15+back_height*.69),
                          (y-.076,floor+.15+back_height*.39),
                          (y+.039,floor+.201),(y+.111,floor+.201))], "webbing",.0027)
        c.box(name + " harness adjuster", (u,y-.071,floor+.15+back_height*.39),
              (.049,.017,.027),"steel",.004)
    c.skin(name + " lap belt", [[(xx,y-.012,zz),(xx,y+.031,zz)]
           for xx,zz in ((x-width*.48,floor+.147),(x-width*.39,floor+.201),
                          (x+width*.39,floor+.201),(x+width*.48,floor+.147))],"webbing",.003)
    c.box(name + " buckle", (x,y+.012,floor+.214), (.058,.048,.023),"steel",.007)


def console_switches(c, name, x, y, z, width, columns, rows):
    c.box(name, (x,y,z), (width,.040,rows*.038+.057),"black",.008)
    for row in range(rows):
        for col in range(columns):
            px = x + width*.75*((col+.5)/columns-.5)
            zz = z + .012 + ((rows-1)/2-row)*.038
            c.disk("Switch bushing",(px,y-.020,zz),.008,.008,"steel",16)
            c.rod("Switch lever",(px,y-.023,zz),(px,y-.036,zz+.007),.0038,"black",12)
    plaque(c,"Electrical",x,y-.021,z-(rows*.038+.021)/2,width*.77,.022)


def pedals(c, x, y, floor):
    for s in (-1,1):
        xx = x+s*.114
        c.rod("Rudder pedal arm",(xx,y+.064,floor+.015),(xx,y,floor+.131),.013,"steel")
        c.box("Rudder pedal casting",(xx,y,floor+.149),(.107,.034,.103),"paint",.013)
        for i in range(4):
            c.box("Rudder pedal tread",(xx,y-.018,floor+.12+i*.019),
                  (.084,.008,.006),"steel",.002)


def gear_lamps(c, x, y, z):
    for i, name in enumerate(("GearDownLeft", "GearUp", "GearDownRight")):
        xx = x + (i-1)*.027
        c.disk("Undercarriage lamp bezel",(xx,y,z),.010,.009,"steel",20)
        c.live.append(c.disk(name,(xx,y-.007,z),.007,.007,
                             "red" if i == 1 else "green",20))


def quadrant(c, x, y, z, groups, width):
    c.box("Engine control box",(x,y,z-.075),(width,.299,.154),"black",.013)
    c.box("Quadrant cover",(x,y,z+.005),(width*.94,.280,.024),"steel",.006)
    for j, (name, colour) in enumerate(groups):
        for k in (-.5,.5):
            xx = x+width*.81*((j+.5+k*.80)/len(groups)-.5)
            c.box(name+" gate",(xx,y-.013,z+.019),(.014,.181,.008),"black",.003)
            yy = y+.015-j*.036
            c.tube(name+" lever",[(xx,yy,z+.018),(xx,yy-.017,z+.056),
                                  (xx,yy-.007,z+.100)],.006,"steel",2)
            c.rod(name+" grip",(xx-.012,yy-.007,z+.090),(xx+.012,yy-.007,z+.090),
                  .012,colour,20)
    plaque(c,"Power",x,y+.103,z+.018,width*.90,.055,horizontal=True)
