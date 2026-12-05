"""Build the W.Nr. 500071 Me 262 A-1a hero interior in the exterior datum."""

import argparse
import math
from pathlib import Path
import sys

import bmesh
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_me262 import REAR_BOW, WINDSCREEN_BOW, canopy_faces, canopy_members, canopy_sections
from fighter_cockpit_geometry import Cockpit


PANEL_Y = .103
PANEL = [(-.320,.266),(.320,.266),(.297,.510),(.268,.582),
         (.095,.606),(-.024,.665),(-.224,.665),(-.265,.612),(-.300,.531)]
BLIND = [(-.300,.413),(.061,.413),(.087,.451),(.079,.596),
         (.050,.630),(-.014,.648),(-.224,.649),(-.262,.620),(-.292,.576)]
REAR = [(-.275,-.155),(.275,-.155),(.305,.571),(.241,.685),
        (.156,.748),(-.156,.748),(-.241,.685),(-.305,.571)]


def label(c, key, x, y, z, width, height, horizontal=False):
    axes = ((1, 0, 0), (0, 1, 0) if horizontal else (0, 0, 1))
    p, u, v = Vector((x, y, z)), Vector(axes[0]) * width/2, Vector(axes[1]) * height/2
    c.badge(key, [p-u-v, p+u-v, p+u+v, p-u+v])


def supported_pane(c, name, corners):
    c.pane(name, corners)
    data = c.live[-1].data
    mesh = bmesh.new()
    mesh.from_mesh(data)
    bmesh.ops.subdivide_edges(mesh, edges=list(mesh.edges), cuts=4, use_grid_fill=True)
    mesh.to_mesh(data)
    mesh.free()


def canopy(c, sections):
    # Use the exact exterior stations, omitting the outer face of the thick
    # windscreen so the player does not see two overlapping full glass passes.
    glass = c.mesh("HoodPane", [p for ring in sections for p in ring],
                   [face for i, face in enumerate(canopy_faces(len(sections))) if i != 2], "glass")
    c.live.append(glass)
    for name, points, radius in canopy_members(sections):
        c.tube("Inner " + name, points, radius, "frame", 3)
        for a, b in zip(points, points[1:]):
            length = (Vector(b)-Vector(a)).length
            for i in range(1, max(2, round(length / .058))):
                p = Vector(a).lerp(Vector(b), i/max(2, round(length/.058)))
                c.screw((p.x*.977,p.y,p.z-.008), .0026, (0,-.5,-1))

    front, bow = sections[0], sections[WINDSCREEN_BOW]
    outer = [Vector(p) for p in (front[2], front[3], bow[3], bow[2])]
    inward = (outer[1]-outer[0]).cross(outer[2]-outer[1]).normalized()
    inner = [p + inward*.090 for p in outer]
    c.pane("ArmourPane", inner)
    c.tube("Armour rebate", inner + [inner[0]], .010, "frame", 3)
    for j in (0, 1):
        # The parallel glass faces are 90 mm apart; the deep side casing is
        # separate from the narrow rebate measured as a frame member.
        c.skin("Armour edge casing", [(outer[j],inner[j]), (outer[3-j],inner[3-j])],
               "paint", .004, smooth=False)
    c.live.append(c.skin("ArmourEdge", [(outer[2],inner[2]), (outer[3],inner[3])],
                         "glass", smooth=False))

    for s in (-1, 1):
        for index in (2, 4):
            x,y,z = sections[index][5 if s > 0 else 0]
            name = "Starboard hinge" if s > 0 else "Port latch"
            c.box(name + " bracket", (x-s*.043,y,z+.011), (.062,.072,.022), "paint", .006)
            c.rod(name + " pin", (x-s*.039,y-.040,z+.024),
                  (x-s*.039,y+.040,z+.024), .008, "steel", 20)
    c.box("Canopy latch escutcheon", (-.309,-.470,.607), (.027,.11,.034), "paint")
    c.tube("Canopy lock handle", [(-.312,-.505,.607),(-.291,-.486,.607),
                                (-.291,-.432,.607),(-.312,-.420,.607)], .008, "black", 3)
    label(c, "Lock", -.290,-.470,.625,.051,.023, horizontal=True)


def panel(c):
    authored = set(c.group.objects)
    c.plate("Plywood main panel 262.904-001", PANEL, PANEL_Y, .016, "paint", .004)
    c.mesh("Main panel face", [(x,PANEL_Y-.001,z) for x,z in PANEL],
           [tuple(range(len(PANEL)))], "panel")
    c.plate("Blind-flight board Fl 22000", BLIND, .091, .012, "paint", .003)
    c.mesh("Blind-flight face", [(x,.090,z) for x,z in BLIND],
           [tuple(range(len(BLIND)))], "blind")
    brow = PANEL[2:]
    c.skin("Formed panel coaming", [[(x,.083,z+.014),(x*.86,.203,min(z+.006,.648))]
                                   for x,z in brow], "black", .008)
    c.tube("Rolled coaming lip", [(x,.083,z+.012) for x,z in brow], .008,"rubber",3)
    for x,z in ((-.289,.453),(.045,.445),(-.279,.605),(.042,.610)):
        c.screw((x,.090,z), .0043)
    for x in (-.282,.282):
        for z in (.294,.510):
            c.box("Panel attachment angle", (x,.121,z), (.066,.036,.030), "paint", .004)
            c.screw((x,.102,z), .0042)

    for name,x,z,r,action in (
        ("Airspeed",-.232,.565,.040,"needle"), ("Horizon",-.133,.565,.047,"horizon"),
        ("Climb",-.021,.561,.038,"needle"), ("Altitude",-.246,.460,.039,"needle"),
        ("Direction",-.132,.468,.042,"card"), ("Homing",-.020,.466,.032,None),
        ("Clock",-.259,.343,.031,None),
    ):
        c.instrument(name,x,.091 if name != "Clock" else PANEL_Y,z,r,action)
    c.face("Altitude km inset", (-.246,.083,.447), .013, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.246,.080,.447), .011, .0009)
    c.live.append(c.disk("SlipBall",(-.133,.077,.530),.0038,.005,"ink",20))
    for name,x,z,r,action in (
        ("RpmLeft",.143,.535,.041,"needle"), ("RpmRight",.245,.535,.041,"needle"),
        ("GasTempLeft",.143,.445,.032,"needle"), ("GasTempRight",.245,.445,.032,"needle"),
        ("OilPressure",.071,.364,.028,None), ("OilPressure",.296,.364,.024,None),
        ("FuelPressure",.143,.364,.030,None), ("FuelPressure",.245,.364,.030,None),
        ("FuelFront",.143,.291,.026,"needle"), ("FuelRear",.245,.291,.026,"needle"),
    ):
        c.instrument(name,x,PANEL_Y,z,r,action)
    label(c,"FuelLegend",.195,.100,.250,.114,.021)
    c.box("Fuel legend backing", (.195,.105,.250), (.121,.009,.023), "steel", .002)
    label(c,"PressureLegend",.195,.100,.407,.104,.017)

    c.box("Guns charging and counter unit", (-.121,.089,.341), (.075,.038,.112), "black", .005)
    label(c, "Charging", -.121,.068,.377,.058,.024)
    for x in (-.143,-.099):
        c.box("Counter window", (x,.068,.347), (.021,.010,.035), "paint", .002)
        for z in (.340,.351):
            c.box("Counter index", (x,.061,z), (.013,.003,.0025), "ink", .0005)
        c.disk("Charging handle", (x,.063,.310), .010,.018,"red",20)
    c.box("R4M auxiliary board mount", (0,.106,.257), (.108,.030,.063), "paint")
    c.box("R4M sequencer housing", (0,.089,.209), (.105,.044,.106), "black", .008)
    label(c, "Rocket", 0,.065,.205,.069,.031)
    for x in (-.041,.041):
        toggle(c, "R4M control", x,.062,.246)
    for name,x,z,mat in (("GearUp",-.221,.282,"red"),("GearDownLeft",-.193,.282,"blue"),
                         ("GearDownRight",-.165,.282,"blue")):
        c.disk("Gear indicator rim", (x,.100,z), .010,.008,"steel",24)
        c.live.append(c.disk(name, (x,.095,z), .007,.007,mat,20))

    c.box("Revi mounting bridge", (0,-.063,.650), (.077,.350,.026), "paint", .007)
    c.box("Revi 16 B cast housing", (0,-.199,.684), (.079,.076,.057), "black", .010)
    label(c,"Sight",0,-.239,.687,.066,.024)
    c.disk("Collimator ferrule",(0,-.199,.716), .028,.012,"steel",36,(0,0,1))
    c.disk("Collimator lens",(0,-.199,.722), .024,.003,"black",32,(0,0,1))
    reflector = [(-.044,-.231,.719),(.044,-.231,.719),(.044,-.186,.780),(-.044,-.186,.780)]
    supported_pane(c,"ReflectorPane", reflector)
    c.rod("Reflector lower cradle", (-.046,-.231,.717), (.046,-.231,.717), .004,"steel",24)
    for s in (-1,1):
        c.tube("Revi reflector upright", [(s*.033,-.212,.688),(s*.044,-.231,.719),
                                         (s*.044,-.186,.780)], .0048, "steel", 3)
    c.disk("Sight dimmer", (.043,-.199,.690), .012,.014,"black",24,(1,0,0))
    for obj in set(c.group.objects)-authored:
        if obj.name.startswith(("Revi ", "Sight", "Collimator", "Reflector")):
            continue
        obj.location.y -= .100
        obj.location.z -= .028


def toggle(c, name, x, y, z):
    c.disk(name + " bezel", (x,y,z), .008,.007,"steel",16)
    c.rod(name, (x,y-.003,z),(x,y-.018,z+.005), .0034,"black",14)


def cabin_ring(y):
    width = .329-.105*max(0,min(1,(y+.27)/.43))
    return [(width*math.cos(a),y,.577-.750*math.sin(a)**.37)
            for a in (math.pi*i/40 for i in range(41))]


def cabin(c):
    ys = [-.863+1.03*i/30 for i in range(31)]
    c.skin("Formed cabin shell", [cabin_ring(y) for y in ys], "paint", .008)
    c.plate("Aft cabin bulkhead", REAR, ys[0], .016,"paint", .007)
    front = [(x,z) for x,_,z in cabin_ring(.085)]
    c.plate("Forward footwell closure", front, .085, .017,"paint", .004)
    for s in (-1,1):
        for yy in (-.767,-.586,-.380,-.184,.018,.152):
            ring = cabin_ring(yy)
            points = ring[:12] if s > 0 else ring[-12:]
            c.tube("Pressed fuselage former", [(x*.988,y,z+.006) for x,y,z in points],
                   .009,"paint",3)
            for x,y,z in points[1::3]:
                c.screw((x*.963,y,z+.005),.0035,(-s,0,.15))
        c.tube("Sill inner ledge", [(s*.309,-.843,.569),(s*.302,-.495,.569),
                                    (s*.284,-.204,.569),(s*.240,.032,.560)], .014,"paint",3)
        c.box("Console mount", (s*.267,-.379,.438), (.134,.714,.132), "paint", .012)
        c.box("Plywood console cap", (s*.255,-.379,.504), (.148,.700,.022), "black", .005)
        for j in range(9):
            for x in (s*.194,s*.310):
                c.screw((x,-.683+j*.077,.516),.0036,(0,0,1))
        for j in range(3):
            x=s*(.292+j*.009)
            zz=.393-j*.023
            c.tube("Console supply conduit", [(x,-.720,zz),(x,-.650,zz-.005),
                                               (x,-.415,zz-.008),(x,-.170,zz+.002),
                                               (x,.096,zz+.011)],
                   .005,"rubber",2)
        for yy in (-.650,-.415,-.170):
            c.box("Conduit saddle", (s*.305,yy,.381), (.049,.026,.081),"paint",.006)
        for j in range(3):
            c.rod("Conduit ferrule", (s*(.292+j*.009),-.663,.388-j*.023),
                  (s*(.292+j*.009),-.637,.388-j*.023), .009,"steel",20)
        c.box("Seat adjustment channel", (s*.137,-.519,-.134), (.038,.552,.074),"steel", .008)
        c.box("Seat carriage", (s*.137,-.602,-.051), (.050,.237,.114),"paint", .010)
        c.rod("Rudder pedal linkage", (s*.128,.057,-.126),(s*.128,.117,.119), .013,"steel")
        c.box("Rudder pedal footplate", (s*.128,.105,.082), (.103,.036,.103),"paint", .011)
        for i in range(5):
            c.box("Pedal tread", (s*.128,.084,.048+i*.017), (.080,.007,.007),"steel", .002)
    c.box("Stiffened floor", (0,-.310,-.143), (.427,.875,.038), "paint", .013)
    for s in (-1,1):
        for i in range(11):
            c.box("Heelboard fluting", (s*.117,-.310+i*.039,-.124),
                  (.135,.016,.008),"steel", .0025)
    c.box("Pressed seat pan", (0,-.611,-.001), (.391,.309,.087), "paint", .019)
    c.box("Seat pad", (0,-.598,.049), (.332,.260,.061), "leather", .027)
    c.box("Seat shell", (0,-.736,.265), (.398,.045,.550), "paint", .018, (.14,0,0))
    c.box("Back pad", (0,-.696,.263), (.347,.053,.494), "leather", .023, (.14,0,0))
    c.box("Head armour bracket", (0,-.799,.613), (.288,.118,.220), "paint", .010)
    c.box("Headrest pad", (0,-.731,.642), (.149,.049,.099), "leather", .022)
    for x in (-.116,.116):
        c.skin("Harness shoulder strap", [[(x-.023,yy,zz),(x+.023,yy,zz)] for yy,zz in
              ((-.813,.547),(-.704,.535),(-.696,.468),(-.683,.341),
               (-.668,.232),(-.651,.115),(-.551,.079),(-.499,.078))], "webbing", .003)
        c.box("Harness anchor", (x,-.815,.547), (.060,.045,.021),"steel",.004)
        for yy,zz in ((-.683,.341),(-.651,.115)):
            c.box("Harness slide", (x,yy-.004,zz), (.054,.012,.029),"steel",.004)
    c.skin("Harness lap strap", [[(x,y-.021,z),(x,y+.021,z)] for x,y,z in
           ((-.190,-.552,.033),(-.155,-.552,.080),(0,-.544,.083),
            (.155,-.552,.080),(.190,-.552,.033))], "webbing", .003)
    c.box("Harness buckle", (0,-.545,.090), (.066,.050,.023), "steel", .009)

    c.box("Control column pivot", (0,-.210,-.091), (.112,.117,.111), "paint", .014)
    c.disk("Control column boot flange", (0,-.210,-.034), .037,.021,"rubber",32,(0,0,1))
    c.tube("Bent control column", [(0,-.210,-.035),(0,-.238,.006),
                                  (0,-.254,.120),(0,-.290,.201)], .021,"paint",3)
    c.rod("KG 13 B grip", (0,-.289,.187),(.015,-.319,.310), .026,"black",32)
    c.box("Grip top", (.015,-.321,.311), (.065,.071,.043), "black", .015)
    c.disk("Covered grip button", (.029,-.325,.336), .010,.011,"red",20,(0,0,1))
    c.rod("Finger guard", (.020,-.280,.208),(.022,-.280,.289), .007,"steel",20)


def consoles(c):
    c.box("Twin throttle quadrant", (-.251,-.280,.531), (.119,.229,.045),"paint", .010)
    for x in (-.278,-.223):
        c.box("Throttle gate", (x,-.280,.555), (.018,.196,.010),"black", .003)
        c.tube("Throttle arm", [(x,-.319,.551),(x,-.320,.585),(x,-.289,.608)],
               .009,"steel",3)
        c.rod("Throttle grip", (x-.019,-.289,.608),(x+.024,-.289,.608), .016,"black",28)
        c.disk("Starter grip button", (x+.026,-.288,.608), .007,.008,"red",18,(1,0,0))
        c.disk("Starter pull rod bushing", (x,-.441,.522), .012,.016,"steel",20,(0,0,1))
        c.rod("Starter pull rod", (x,-.441,.523),(x,-.441,.551), .005,"steel",16)
        c.rod("Starter pull T handle", (x-.017,-.441,.551),(x+.017,-.441,.551),
              .007,"black",20)
    label(c,"Power",-.251,-.190,.554,.091,.031, horizontal=True)
    label(c,"Starter",-.250,-.487,.516,.122,.030, horizontal=True)
    c.box("Electric stabiliser trim lever base", (-.257,-.563,.527), (.092,.092,.025),"paint",.006)
    c.tube("Electric stabiliser trim lever", [(-.252,-.560,.533),(-.252,-.555,.555),
                                              (-.252,-.538,.574)],.007,"steel",3)
    c.rod("Stabiliser lever knob", (-.269,-.538,.574),(-.235,-.538,.574),.010,"black",20)
    label(c,"Trim",-.257,-.596,.541,.082,.021, horizontal=True)
    c.box("Trim indicator mount", (-.248,-.145,.532), (.121,.064,.064),"paint",.008)
    c.instrument("Stabiliser",-.248,-.178,.538,.029,"needle")
    c.box("Rudder trim control housing", (-.247,-.662,.528), (.108,.094,.031),"paint",.007)
    c.disk("Rudder trim actuator wheel", (-.251,-.670,.555), .030,.025,"black",28,(0,0,1))
    c.instrument("RudderTrim",-.249,-.714,.527,.022,"needle")

    for yy, color in ((-.070,"blue"),(-.112,"red")):
        c.disk("Emergency valve mount", (-.253,yy,.524), .017,.019,"steel",24,(0,0,1))
        c.rod("Emergency valve paddle", (-.281,yy,.539),(-.228,yy,.539), .009,color,20)
    c.box("Electrical service panel", (.251,-.339,.525), (.131,.320,.025),"paint",.006)
    label(c,"Electrical",.250,-.216,.540,.108,.038, horizontal=True)
    for i in range(5):
        for x in (.216,.253,.290):
            yy = -.271-i*.046
            c.disk("Breaker bush", (x,yy,.541), .010,.007,"steel",18,(0,0,1))
            c.disk("Breaker button", (x,yy,.549), .007,.013,
                   "red" if x == .216 and i == 0 else "black",18,(0,0,1))
    c.box("Radio selector pedestal", (.255,-.606,.527), (.132,.172,.032),"black",.009)
    for yy in (-.554,-.616,-.657):
        c.disk("Radio selector ring", (.251,yy,.537), .018,.010,"steel",24,(0,0,1))
        c.disk("Radio selector", (.251,yy,.549), .014,.021,"black",24,(0,0,1))
    c.box("Oxygen instrument mounting angle",(-.241,-.102,.546), (.087,.045,.063),"paint",.008)
    c.instrument("Oxygen",-.241,-.126,.559,.027)
    c.tube("Oxygen supply tube", [(-.255,-.100,.525),(-.306,-.130,.463),
                                 (-.310,-.433,.421),(-.313,-.729,.423)], .007,"blue",3)
    c.box("Oxygen line clamp", (-.300,-.710,.423), (.044,.026,.032),"paint",.005)


def shadow(c):
    c.live.append(c.skin("CabinShadowTub", [cabin_ring(y) for y in (-.863,-.45,-.14,.167)],
                         "paint",smooth=False))
    c.live.append(c.plate("CabinShadowPanel",[(x,z-.028) for x,z in PANEL],
                          PANEL_Y-.092,.008,"paint",0))
    c.live.append(c.plate("CabinShadowHeadPlate",REAR,-.858,.009,"paint",0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", required=True)
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/me262-a1a/model/me262-a1a_cockpit.glb"))
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    c = Cockpit("me262-a1a", args.atlas)
    canopy(c, canopy_sections())
    cabin(c)
    panel(c)
    consoles(c)
    shadow(c)
    c.export(args.output)
