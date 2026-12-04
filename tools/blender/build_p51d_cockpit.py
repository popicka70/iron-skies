"""Build the separate late P-51D-25 cockpit; see spec 0016."""

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_p51d import CANOPY_END_S, HOOD_FRONT_S, WINDSCREEN_S, _y, canopy_profile, canopy_ring, sill_z
from fighter_cockpit_geometry import Cockpit


PANEL = [(-.350,.257),(.352,.257),(.359,.499),(.320,.576),(.233,.657),
         (.154,.675),(-.156,.675),(-.234,.657),(-.320,.582),(-.359,.494)]
ARMOUR = [(-.204,.302),(.204,.302),(.172,.638),(.111,.761),(-.111,.761),(-.172,.638)]


def section(y, n=37):
    return canopy_ring(y, *canopy_profile(y), base=sill_z(y)-.03, count=n)


def ring_point(y, x, n=21):
    return min(section(y, n), key=lambda point: abs(point[0]-x))


def tag(c, key, xyz, wh, top=False):
    x,y,z = xyz
    w,h = wh
    corners = [(x-w/2,y-h/2,z),(x+w/2,y-h/2,z),(x+w/2,y+h/2,z),(x-w/2,y+h/2,z)] if top else [
        (x-w/2,y,z-h/2),(x+w/2,y,z-h/2),(x+w/2,y,z+h/2),(x-w/2,y,z+h/2)]
    c.badge(key, corners)


def canopy(c):
    rear,front = _y(CANOPY_END_S),_y(WINDSCREEN_S)
    rings = [section(rear+(front-rear)*i/17, 21) for i in range(18)]
    c.live.append(c.skin("HoodPane",rings,"glass"))
    for y in (_y(WINDSCREEN_S+.04),_y(HOOD_FRONT_S)):
        edge = [(x*.970,y-.011,z-.008) for x,y,z in section(y)]
        c.tube("Windscreen inner extrusion",edge,.009,"frame",3)
        c.tube("Windscreen rubber seal",[(x*.985,y,z+.008) for x,y,z in edge[2:-2]],.004,"rubber")
        for x,y,z in edge[2:-2:3]:
            c.screw((x,y-.012,z),.0026)
    for side in (-1,1):
        edge = [ring[0 if side > 0 else -1] for ring in rings[9:]]
        inside = [(x*.985,y,z+.004) for x,y,z in edge]
        c.tube("Canopy rail inner face",inside,.009,"frame",4)
        c.tube("Sliding track",[(x*.995,y,z+.006) for x,y,z in edge],.006,"steel")
        for x,y,z in inside[2:-2:4]:
            c.screw((x,y,z+.008),.0032,(0,0,1))
    bow_y = _y(HOOD_FRONT_S)
    foot_y = _y(WINDSCREEN_S+.01)
    lower_l = ring_point(foot_y, -.164)
    lower_r = ring_point(foot_y, .164)
    upper_l = ring_point(bow_y, -.154)
    upper_r = ring_point(bow_y, .154)
    corners = [lower_l, lower_r, upper_r, upper_l]
    c.pane("ArmourPane",corners)
    for a,b in zip(corners,corners[1:]+corners[:1]):
        c.strip("Flat windscreen channel",a,b,.019,.017,"frame")
        for i in range(1,5):
            c.screw(tuple(p+(q-p)*i/5+off for p,q,off in zip(a,b,(0,-.011,0))),.003)
    c.plate("Seat armour plate",ARMOUR,-.548,.025,"frame",.007)
    c.box("Headrest pad",(0,-.506,.661),(.180,.051,.110),"leather",.029)
    for side in (-1,1):
        c.strip("Seat armour brace",(side*.133,-.527,.618),(side*.278,-.856,.369),.025,.019,"paint")
        for z in (.447,.539,.628):
            c.screw((side*.142,-.516,z),.0046,(0,1,0))


DASH_SETBACK = .18


def dash(c):
    preexisting = set(c.group.objects)
    c.plate("Black instrument panel",PANEL,.793,.024,"panel",.005)
    c.tube("Padded instrument coaming",[(x,.784,z) for x,z in PANEL[2:]+PANEL[:1]],.011,"black",4)
    c.skin("Instrument visor", [[(x,.799,z+.008),(x,.84+DASH_SETBACK,min(z+.018,.665))]
                                for x,z in PANEL[2:9]],"panel",.011)
    c.plate("Blind flying mount",[(-.280,.297),(.128,.297),(.128,.558),(-.280,.558)],.774,.013,"blind",.006)
    for x,z in ((-.273,.307),(-.272,.548),(.115,.308),(.114,.547),(-.080,.305),(-.080,.548)):
        c.disk("Resilient mount",(x,.769,z),.008,.011,"rubber",18)
        c.screw((x,.762,z),.0035)
    instruments = (
        ("Compass",-.222,.604,.044,None),("Clock",-.124,.609,.030,None),
        ("Suction",.116,.608,.030,None),("Boost",.203,.603,.043,"needle"),
        ("Airspeed",-.239,.500,.043,"needle"),("Direction",-.118,.498,.041,"card"),
        ("Horizon",.018,.502,.051,"horizon"),("Coolant",.169,.513,.032,"needle"),
        ("Rpm",.279,.490,.044,"needle"),
        ("Altitude",-.235,.380,.044,"needle"),("Turn",-.117,.361,.042,"needle"),
        ("Climb",.018,.360,.042,"needle"),("Carb",.169,.426,.031,None),
        ("OilTemp",.271,.370,.043,"needle"),("Oxygen",.263,.283,.025,None),
        ("Hydraulic",.050,.188,.027,None),
    )
    for name,x,z,r,action in instruments:
        y = .765 if name in {"Airspeed","Direction","Horizon","Altitude","Turn","Climb"} else .782
        c.box("Individual dial mounting plate",(x,y+.004,z),(r*2.15,.011,r*2.14),"frame",.007)
        c.instrument(name,x,y,z,r,action)
    c.live.append(c.face("CompassCard",(-.222,.774,.604),.034,"Compass"))
    c.face("Thousands inset",(-.235,.758,.363),.014,"AltitudeThousands")
    c.needle("NeedleAltitudeThousands",(-.235,.756,.363),.014,.0008)
    c.live.append(c.disk("SlipBall",(-.117,.752,.342),.004,.006,"ink",20))
    for tile,x in (("FuelPressure",.237),("OilPressure",.299)):
        c.face(tile+" subscale",(x,.766,.337),.012,tile)
    c.plate("Below-panel switch strip",[(-.317,.217),(.212,.217),(.237,.266),(-.310,.266)],
            .768,.028,"black",.004)
    for i in range(9):
        x=-.294+i*.049
        c.disk("Panel switch collar",(x,.762,.243),.008,.006,"steel",20)
        c.rod("Panel switch toggle",(x,.757,.243),(x+.002,.745,.249),.003,"black",16)
    c.box("Hydraulic subpanel",(.044,.780,.181),(.142,.044,.074),"frame",.007)
    c.box("Gear lamp housing",(-.225,.756,.281),(.124,.032,.031),"black",.005)
    for x,name,mat in ((-.265,"GearDownLeft","blue"),(-.225,"GearUp","red"),(-.185,"GearDownRight","blue")):
        c.live.append(c.disk(name,(x,.737,.281),.007,.006,mat,20))
        c.disk("Lamp rim",(x,.740,.281),.010,.004,"steel",20)
    for side in (-1,1):
        c.rod("Fluorescent housing",(side*.303,.718,.534),(side*.304,.735,.613),.014,"black")
        c.rod("Fluorescent tube",(side*.303,.714,.542),(side*.304,.731,.603),.007,"ink")
    c.box("K-14A bracket",(.054,.766,.641),(.124,.122,.025),"frame",.009)
    c.box("Gyro sight cast body",(.061,.737,.666),(.125,.130,.061),"black",.013)
    c.disk("Sight rotor cover",(.061,.665,.666),.023,.022,"frame",28)
    c.disk("Sight projection lens",(.067,.750,.697),.027,.007,"blue",32,(0,0,1))
    tag(c,"Sight",(.105,.670,.664),(.042,.027))
    pane = [(-.083,.698,.690),(.103,.698,.690),(.103,.753,.801),(-.083,.753,.801)]
    c.pane("ReflectorPane",pane)
    for i in (0,1):
        c.strip("K-14 glass clamp",pane[i],pane[3-i],.010,.011,"frame")
    for obj in c.group.objects:
        if obj not in preexisting:
            obj.location.y -= DASH_SETBACK


def cabin_ring(y,n):
    width,_,z = section(y,3)[0]
    return [(width*math.cos(a),y,z-(z+.105)*math.sin(a)**.44)
            for a in (math.pi*i/(n-1) for i in range(n))]


def cabin(c):
    ys = [-.91+1.98*i/38 for i in range(39)]
    c.skin("Cockpit inner pressing",[cabin_ring(y,41) for y in ys],"paint",.007)
    for y in (ys[0],ys[-1]):
        c.plate("Cabin closure",[(x,z) for x,_,z in reversed(cabin_ring(y,33))],y,.012,"paint")
    c.box("Black finished plywood floor",(0,.185,-.067),(.548,1.288,.039),"blind",.009)
    c.box("Forward kick panel",(0,.720,.037),(.497,.031,.209),"paint",.009)
    c.box("Pilot bucket",(0,-.366,.122),(.455,.409,.103),"frame",.035)
    c.box("Seat cushion",(0,-.351,.177),(.364,.309,.077),"leather",.026)
    c.box("Seat back",(0,-.515,.292),(.393,.061,.335),"paint",.024,(.16,0,0))
    for side in (-1,1):
        for y in (-.77,-.61,-.44,-.26,-.04,.17,.39,.61,.834):
            ring = cabin_ring(y,37)
            edge = ring[:11] if side > 0 else ring[-11:]
            c.tube("Sidewall former",[(x*.968,y,z+.008) for x,y,z in edge],.008,"frame",3)
            for x,y,z in edge[1::3]:
                c.screw((x*.936,y,z+.016),.0034,(-side,0,.4))
        c.box("Seat side pan",(side*.190,-.373,.190),(.069,.350,.114),"frame",.024)
        strap = [(side*(.097+.056*t),-.516+.327*t,.485-.291*t-.046*math.sin(math.pi*t))
                 for t in (i/20 for i in range(21))]
        c.skin("Harness webbing",[[(x-.022,y,z),(x,y,z+.006),(x+.022,y,z)] for x,y,z in strap],
               "webbing",.003)
        x,y,z = strap[-5]
        c.tube("Harness adjustment buckle",[(x-.026,y,z),(x+.026,y,z),(x+.026,y+.029,z),
                                             (x-.026,y+.029,z),(x-.026,y,z)],.0046,"steel",3)
        x=side*.144
        c.strip("Flight pedal linkage",(x,.329,-.039),(x,.638,.203),.027,.021,"steel")
        c.plate("Cast rudder pedal",[(x-.047,.170),(x+.047,.170),(x+.051,.253),(x+.037,.299),
                                     (x-.037,.299),(x-.051,.253)],.622,.021,"frame",.007)
        for i in range(8):
            c.box("Rudder pedal rib",(x,.614,.184+i*.013),(.084,.024,.005),"steel",.002)
        c.tube("Rudder pedal loop",[(x-.045,.621,.243),(x-.035,.584,.243),
                                   (x+.035,.584,.243),(x+.045,.621,.243)],.006,"steel",3)
        c.tube("Brake pipe",[(side*.234,-.394,-.025),(side*.233,.069,-.027),
                              (side*.230,.364,-.019),(side*.208,.666,.119)],.005,"steel")
        for i in range(9):
            y=-.381+.100*i
            c.box("Floor seam and clip",(side*.223,y,-.041),(.051,.022,.012),"frame",.004)
            c.screw((side*.223,y,-.033),.004,(0,0,1))
    c.box("Stick socket",(0,.140,-.025),(.147,.153,.052),"frame",.014)
    for i in range(6):
        c.disk("Stick boot fold",(0,.140,.009+i*.009),.045-i*.004,.009,"rubber",32,(0,0,1))
    c.tube("Stick column",[(0,.140,.042),(0,.148,.150),(0,.107,.298),(.009,.087,.371)],.017,"steel",4)
    c.box("Moulded pistol grip",(.009,.083,.391),(.056,.067,.111),"black",.023,(.24,0,-.05))
    c.box("Grip switch block",(.009,.095,.437),(.058,.059,.038),"frame",.012)
    c.disk("Grip switch cap",(.007,.062,.432),.011,.010,"red")
    c.rod("Grip guard",(.031,.053,.364),(.032,.057,.424),.0045,"steel")
    for i,x in enumerate((-.256,.255)):
        c.instrument("Fuel",x,.489,.092,.032,"needle")
        obj=c.live[-1]
        obj.name="NeedleFuel" if i == 0 else "NeedleFuelRight"
    c.instrument("FuelRear",.056,.657,.108,.029)


def sides(c):
    c.box("Quarter-circle throttle assembly",(-.310,.410,.300),(.133,.294,.164),"frame",.019)
    c.plate("Quadrant cheek",[(-.359,.284),(-.247,.284),(-.255,.373),(-.358,.373)],.256,.026,"black",.008)
    tag(c,"Power",(-.306,.407,.387),(.112,.100),True)
    for i,(x,y,z,mat) in enumerate(((-.338,.363,.482,"black"),(-.299,.401,.450,"steel"),
                                    (-.262,.435,.428,"red"))):
        c.box("Curved lever gate",(x,.426,.386),(.014,.226,.007),"black",.003)
        c.tube("Quadrant lever",[(x,.448,.376),(x,.405,.414),(x,y,z)],.008,"steel",3)
        c.rod("Quadrant lever spindle",(x-.021,y,z),(x+.021,y,z),.014,"steel",20)
        c.rod("Quadrant control knob",(x-.013,y,z),(x+.016,y,z),.016-i*.002,mat,28)
    c.box("Port trim box",(-.281,.026,.228),(.166,.316,.134),"frame",.016)
    tag(c,"Trim",(-.280,.081,.301),(.133,.033),True)
    for x,y,r in ((-.289,.012,.034),(-.282,-.083,.039)):
        c.disk("Horizontal trim handwheel",(x,y,.304),r,.022,"black",36,(0,0,1))
        for i in range(16):
            a=math.tau*i/16
            c.disk("Trim rim flute",(x+r*.94*math.cos(a),y+r*.94*math.sin(a),.304),
                   .0043,.019,"black",8,(0,0,1))
    c.disk("Elevator trim handwheel",(-.211,.035,.224),.053,.022,"black",40,(1,0,0))
    c.rod("Elevator wheel grip",(-.212,.070,.191),(-.182,.070,.191),.008,"steel",20)
    for y,z,mat in ((.167,.220,"black"),(.211,.177,"yellow"),(-.137,.196,"black")):
        c.strip("Undercarriage or flap lever",(-.297,y+.034,.132),(-.207,y,z),.013,.014,"steel")
        c.rod("Lever knob",(-.221,y,z),(-.189,y,z),.010,mat,20)
    c.box("Map case",(-.321,-.254,.202),(.077,.197,.183),"leather",.020)
    c.box("Retaining strap",(-.277,-.247,.217),(.016,.043,.144),"webbing",.004)

    c.box("Angled electrical switch box",(.305,.264,.245),(.127,.312,.130),"frame",.011,(-.09,0,0))
    tag(c,"Electrical",(.306,.313,.316),(.100,.081),True)
    for col in range(3):
        for row in range(4):
            x,y=.269+.035*col,.257-.030*row
            c.disk("Switch backing nut",(x,y,.319),.008,.006,"steel",18,(0,0,1))
            c.rod("Electrical panel switch",(x,y,.322),(x,y+.007,.340),.0036,
                  "red" if (col,row)==(0,0) else "black",14)
    c.box("SCR-522-A selector unit",(.308,-.032,.230),(.106,.152,.118),"black",.011)
    tag(c,"Radio",(.306,-.010,.292),(.085,.062),True)
    for i in range(4):
        c.disk("Channel selector button",(.274+.022*i,-.069,.294),.0077,.013,"steel",18,(0,0,1))
    c.rod("Hood handcrank base",(.352,.080,.365),(.318,.080,.365),.025,"frame",32)
    c.strip("Hood handcrank arm",(.317,.080,.365),(.317,.021,.375),.011,.014,"steel")
    c.rod("Hood handcrank handle",(.319,.021,.375),(.286,.021,.375),.010,"black",20)
    tag(c,"Release",(.325,.502,.375),(.083,.051),True)
    c.strip("Emergency hood release",(.339,.558,.374),(.317,.512,.392),.013,.015,"red")
    c.box("Hood release mounting boss",(.325,.520,.375),(.026,.072,.026),"frame",.004)
    c.rod("Release badge pin",(.325,.502,.350),(.325,.502,.400),.0035,"steel",18)
    c.rod("Release link",(.317,.512,.392),(.325,.520,.375),.005,"steel",18)
    hose = [(.306,-.285,.188),(.280,-.168,.167),(.276,.083,.155),
            (.295,.268,.150),(.292,.505,.205),(.278,.729,.263)]
    c.tube("Oxygen hose",hose,.008,"blue",3)
    c.box("Oxygen hose saddle",(.306,.083,.153),(.060,.026,.024),"frame",.004)
    c.rod("Oxygen hose saddle pin",(.276,.070,.155),(.276,.096,.155),.010,"steel",20)
    for side in (-1,1):
        for j in range(3):
            wire = [(side*.324,-.528,.116+j*.019),
                    (side*.350,-.208,.103+j*.015),
                    (side*.334,.205,.117+j*.019),
                    (side*.304,.545,.120+j*.022)]
            c.tube("Console wire bundle",wire,.0042,"rubber")
            anchor = wire[2]
            c.box("Console wire saddle",(side*.353,anchor[1],anchor[2]),(.044,.020,.018),
                  "frame",.003)
            c.rod("Console wire clamp",(side*.331,anchor[1],anchor[2]),
                  (side*.375,anchor[1],anchor[2]),.003,"steel",16)


def shadow(c):
    c.live.append(c.skin("CabinShadowTub",[cabin_ring(y,9) for y in (-.89,-.53,-.18,.19,.56,1.03)],
                         "frame",smooth=False))
    c.live.append(c.plate("CabinShadowPanel",PANEL,.804-DASH_SETBACK,.009,"frame",0))
    c.live.append(c.plate("CabinShadowHeadPlate",ARMOUR,-.537,.012,"frame",0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", required=True)
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/p51d-25/model/p51d-25_cockpit.glb"))
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    cockpit = Cockpit("p51d-25",args.atlas)
    for material,finish,colour in (("paint","CockpitPaint",(.16,.19,.09)),("frame","CockpitFrame",(.12,.15,.07))):
        cockpit.mat[material].name=finish
        cockpit.mat[material].diffuse_color=(*colour,1)
    canopy(cockpit)
    cabin(cockpit)
    dash(cockpit)
    sides(cockpit)
    shadow(cockpit)
    cockpit.export(args.output)
