"""Build the separate early-bubble P-47D-25 cockpit; see spec 0016."""

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_p47d import CANOPY_REAR_S, FUSELAGE_TOP, SILL_Z, WINDSCREEN_S, _y, canopy_profile, canopy_ring
from fighter_cockpit_geometry import Cockpit


PANEL = [(-.343,.245),(.342,.245),(.351,.454),(.303,.558),(.224,.646),
         (.098,.671),(-.099,.671),(-.226,.644),(-.308,.560),(-.351,.449)]
ARMOUR = [(-.221,.220),(.221,.220),(.202,.465),(.130,.608),(-.130,.608),(-.202,.465)]
DASH_OFFSET = (-.12, -.25)


def section(y,n=37):
    return canopy_ring(y,*canopy_profile(y),min(FUSELAGE_TOP(y),SILL_Z+.02)-.03,count=n)


def label(c,key,x,y,z,w,h,top=False):
    if top:
        corners = [(x-w/2,y-h/2,z),(x+w/2,y-h/2,z),(x+w/2,y+h/2,z),(x-w/2,y+h/2,z)]
    else:
        corners = [(x-w/2,y,z-h/2),(x+w/2,y,z-h/2),(x+w/2,y,z+h/2),(x-w/2,y,z+h/2)]
    c.badge(key,corners)


def hood(c):
    rear,front = _y(CANOPY_REAR_S),_y(WINDSCREEN_S)
    rings = [section(rear+(front-rear)*i/48) for i in range(49)]
    c.live.append(c.skin("HoodPane",rings,"glass"))
    for s in (WINDSCREEN_S+.02,WINDSCREEN_S+.30,CANOPY_REAR_S-.02):
        y = _y(s)
        edge = [(x*.958,y-.012,z-.012) for x,y,z in section(y)]
        c.tube("Inner flange",edge,.012,"frame",3)
        c.tube("Glazing seal",[(x*.980,y-.013,z-.008) for x,y,z in edge],.004,"rubber")
        for x,y,z in edge[2:-2:3]:
            c.screw((x,y-.012,z),.0029)
    for side in (-1,1):
        edge = [ring[0 if side > 0 else -1] for ring in rings]
        inner = [(x*.90,y,z-.030) for x,y,z in edge]
        c.skin("Canopy rail inner face",list(zip(edge,inner)),"frame",.007)
        c.tube("Sliding track",[(x*.982,y,z+.003) for x,y,z in edge],.007,"steel")
        c.tube("Rolled inside edge",inner,.009,"paint",3)
        for x,y,z in inner[2:-2:4]:
            c.screw((x,y,z+.007),.0033,(0,0,1))
    bow_y = _y(WINDSCREEN_S+.30)
    x,_,z = min(section(bow_y),key=lambda p: abs(p[0]-.135))
    # Keep the upper corners seated inside the shipped bow.
    foot_y = .855
    _,_,foot_z = min(section(foot_y),key=lambda p: abs(p[0]-.129))
    corners = [(-.129,foot_y,foot_z),(.129,foot_y,foot_z),
               (x*.958,bow_y-.012,z-.012),(-x*.958,bow_y-.012,z-.012)]
    c.pane("ArmourPane",corners)
    for a,b in zip(corners,corners[1:]+corners[:1]):
        c.strip("Windscreen armour rebate",a,b,.020,.019,"frame")
        for t in (.20,.40,.60,.80):
            c.screw(tuple(p+(q-p)*t+off for p,q,off in zip(a,b,(0,-.011,0))),.0031)
    c.plate("Pilot armour backplate",ARMOUR,-.517,.025,"frame",.007)
    c.box("Headrest", (0,-.476,.538),(.173,.062,.105),"leather",.029)
    for side in (-1,1):
        c.strip("Armour side strut",(side*.174,-.502,.437),(side*.262,-.843,.266),.027,.023,"steel")
        for z in (.342,.405,.462):
            c.screw((side*.173,-.489,z),.005,(0,1,0))


def instruments(c):
    cabin_objects = set(c.group.objects)
    c.plate("Forged instrument support",PANEL,.679,.033,"blind",.006)
    c.tube("Laminated padded brow",[(x,.666,z) for x,z in PANEL[2:]+PANEL[:1]],.011,"black",4)
    c.skin("Upper deck under windscreen",[[(x,.681,z+.008),(x,.806,min(z+.011,.644))]
                                         for x,z in PANEL[2:9]],"panel",.008)
    main = [(-.284,.311),(.291,.311),(.294,.524),(.218,.529),(.168,.633),
            (.084,.633),(.068,.519),(-.079,.519),(-.099,.632),(-.198,.632),(-.236,.519),(-.284,.517)]
    c.plate("Shock-mounted stepped instrument panel",main,.652,.021,"panel",.006)
    for x,z in ((-.267,.320),(.277,.320),(.275,.516),(-.267,.503),(-.103,.598),(.088,.610)):
        c.disk("Resilient mount washer",(x,.651,z),.008,.010,"rubber",18)
        c.screw((x,.644,z),.0038)
    data = (
        ("Clock",-.268,.585,.031,None),("Airspeed",-.291,.504,.043,"needle"),
        ("Amps",-.301,.416,.025,None),("Direction",-.155,.573,.042,"card"),
        ("Horizon",.133,.574,.048,"horizon"),("Carb",.235,.596,.027,None),
        ("Turbo",.275,.527,.032,None),("Altitude",-.223,.426,.042,"needle"),
        ("Turn",-.125,.426,.034,"needle"),("Climb",-.038,.426,.037,"needle"),
        ("Compass",.041,.426,.031,None),("Boost",.117,.426,.038,"needle"),
        ("Rpm",.207,.428,.038,"needle"),("OilTemp",.289,.435,.032,"needle"),
        ("Load",-.116,.338,.036,"needle"),("Suction",-.035,.342,.027,None),
        ("Water",.037,.339,.027,None),("Fuel",.114,.333,.028,"needle"),
        ("HeadTemp",.271,.338,.030,None),("Oxygen",.252,.259,.025,None),
        ("Hydraulic",.181,.259,.025,None),
    )
    for name,x,z,r,action in data:
        y = .645
        if name in {"Amps","Clock","Airspeed","Turbo","Carb","OilTemp"}:
            y = .668
        c.instrument(name,x,y,z,r,action)
    c.face("Altimeter thousands inset",(-.223,.635,.407),.013,"AltitudeThousands")
    c.needle("NeedleAltitudeThousands",(-.223,.631,.407),.013,.0008)
    c.live.append(c.face("CompassCard",(.041,.637,.426),.025,"Compass"))
    c.live.append(c.disk("SlipBall",(-.125,.632,.410),.004,.005,"ink",20))
    for tile,x in (("FuelPressure",.267),("OilPressure",.309)):
        c.face(tile+" subscale",(x,.655,.416),.010,tile)
    c.box("Gear lights",(-.233,.654,.638),(.120,.031,.040),"black",.005)
    for x,name,mat in ((-.268,"GearDownLeft","blue"),(-.234,"GearUp","red"),(-.200,"GearDownRight","blue")):
        c.live.append(c.disk(name,(x,.634,.638),.007,.007,mat,20))
        c.disk("Lamp rim",(x,.636,.638),.010,.004,"steel",20)
    c.plate("Right oxygen and pressure carrier",[(.146,.225),(.292,.225),(.286,.293),(.149,.293)],
            .654,.025,"frame",.005)
    c.box("Panel lower mounting box",(0,.652,.242),(.227,.082,.141),"frame",.009)
    label(c,"FuelSelector",0,.607,.267,.100,.025)
    c.disk("Fuel selector handle",(0,.603,.230),.023,.024,"black",24)
    c.rod("Fuel selector lever",(-.025,.587,.222),(.025,.587,.238),.0055,"steel",18)
    for x,y,z,mat in ((-.259,.634,.336,"red"),(-.221,.634,.315,"black"),
                      (.191,.633,.331,"black"),(.311,.651,.296,"yellow"),(.321,.651,.507,"red")):
        c.disk("Panel switch bezel",(x,y,z),.010,.012,"steel",18)
        c.rod("Panel switch knob",(x,y-.010,z),(x,y-.029,z+.005),.007,mat,18)
    c.box("N-9 mounting bracket",(.059,.656,.643),(.094,.087,.024),"frame",.008)
    c.disk("N-9 fixed reflector body",(.061,.624,.665),.034,.095,"black",36)
    c.disk("Optics housing end",(.061,.575,.665),.028,.013,"steel",32)
    c.disk("Projection lens",(.061,.636,.693),.026,.007,"blue",32,(0,0,1))
    label(c,"Sight",.059,.566,.665,.050,.023)
    pane = [(-.072,.596,.696),(.096,.596,.696),(.096,.656,.783),(-.072,.656,.783)]
    c.pane("ReflectorPane",pane)
    for i in (0,1):
        c.strip("N-9 glass support",pane[i],pane[3-i],.010,.010,"frame")
    for obj in c.group.objects:
        if obj not in cabin_objects:
            obj.location.y += DASH_OFFSET[0]
            obj.location.z += DASH_OFFSET[1]


def ring(y,n):
    w,_,z = section(y,3)[0]
    return [(w*math.cos(a)*(1-.05*math.sin(a)),y,z-(z+.226)*math.sin(a)**.46)
            for a in (math.pi*i/(n-1) for i in range(n))]


def cabin(c):
    ys = [-.91+1.77*i/40 for i in range(41)]
    c.skin("Deep contoured fuselage liner",[ring(y,41) for y in ys],"paint",.007)
    for y in (ys[0],ys[-1]):
        c.plate("Cockpit closure",[(x,z) for x,_,z in reversed(ring(y,29))],y,.013,"paint")
    c.box("Deep heelboard",(0,.194,-.172),(.491,1.14,.046),"panel",.008)
    c.box("Pilot bucket",(0,-.322,.066),(.446,.409,.098),"frame",.034)
    c.box("Cushion",(0,-.302,.115),(.357,.318,.074),"leather",.028)
    c.box("Pilot seat back",(0,-.489,.254),(.392,.057,.342),"paint",.023,(.13,0,0))
    for side in (-1,1):
        for y in (-.81,-.65,-.48,-.30,-.11,.10,.31,.52,.73):
            r = ring(y,37)
            edge = r[:12] if side > 0 else r[-12:]
            c.tube("Stiffening frame",[(x*.960,y,z+.009) for x,y,z in edge],.008,"frame",3)
            for x,y,z in edge[2::3]:
                c.screw((x*.928,y,z+.015),.0036,(-side,0,.4))
        c.box("Bucket side flange",(side*.182,-.341,.152),(.071,.355,.129),"frame",.024)
        strap = [(side*(.097+.045*t),-.465+.30*t,.454-.301*t-.038*math.sin(math.pi*t))
                 for t in (i/20 for i in range(21))]
        c.skin("Harness webbing",[[(x-.023,y,z),(x,y,z+.005),(x+.023,y,z)] for x,y,z in strap],
               "webbing",.003)
        x,y,z = strap[-5]
        c.tube("Harness adjustment buckle",[(x-.027,y,z),(x+.027,y,z),(x+.027,y+.027,z),
                                             (x-.027,y+.027,z),(x-.027,y,z)],.0046,"steel",3)
        x=side*.144
        c.strip("Rudder pedal load rod",(x,.251,-.131),(x,.487,.074),.027,.021,"steel")
        c.plate("Rounded ribbed rudder pedal",[(x-.047,.014),(x+.047,.014),(x+.051,.101),
                                               (x+.035,.146),(x-.035,.146),(x-.051,.101)],
                .476,.020,"frame",.006)
        for i in range(9):
            c.box("Pedal grip ridge",(x,.462,.028+i*.012),(.085,.012,.005),"steel",.002)
        c.tube("Toe brake frame",[(x-.043,.477,.105),(x-.036,.440,.098),
                                  (x+.035,.440,.098),(x+.042,.477,.105)],.006,"steel",3)
        for i in range(7):
            y=-.363+.13*i
            c.box("Floor seam clip",(side*.213,y,-.145),(.046,.025,.014),"frame",.004)
            c.screw((side*.213,y,-.138),.0041,(0,0,1))
    c.box("Column gimbal",(0,.112,-.084),(.132,.151,.093),"frame",.014)
    for i in range(6):
        c.disk("Column boot pleat",(0,.112,-.033+i*.008),.044-i*.004,.009,"rubber",32,(0,0,1))
    c.tube("Gently cranked control column",[(0,.111,.008),(0,.111,.061),(-.012,.084,.137),
                                           (-.013,.099,.210)],.018,"steel",4)
    c.box("Control hand grip",(-.011,.088,.244),(.059,.067,.117),"black",.023,(.21,0,-.07))
    c.box("Stick head",(-.009,.095,.297),(.063,.063,.034),"frame",.010)
    c.disk("Stick button",(-.019,.063,.289),.010,.009,"red")
    c.rod("Stick guard",(.012,.061,.236),(.022,.067,.279),.0048,"steel")


def consoles(c):
    c.box("Curved power quadrant",(-.298,.287,.226),(.153,.297,.174),"frame",.019)
    c.box("Power gate cover",(-.297,.291,.312),(.144,.277,.026),"black",.009)
    label(c,"Power",-.299,.206,.327,.132,.065,True)
    for i,(x,y,z,mat) in enumerate(((-.350,.226,.412,"black"),(-.313,.254,.365,"steel"),
                                    (-.272,.292,.388,"black"),(-.239,.306,.354,"red"))):
        c.box("Lever slot",(x,.320,.328),(.012,.174,.008),"black",.002)
        c.tube("Offset quadrant lever",[(x,.330,.327),(x,.304,.345),(x,y,z)],.008,"steel",3)
        c.rod("Quadrant handle",(x-.013,y,z),(x+.017,y,z),.017-i*.0016,mat,28)
    c.box("Turbo INOP plaque block",(-.260,.167,.267),(.132,.017,.041),"frame",.005)
    label(c,"TurboControl",-.261,.157,.269,.111,.027)
    c.box("Left trim console",(-.287,-.045,.187),(.146,.285,.115),"frame",.015)
    label(c,"Trim",-.288,-.002,.249,.127,.030,True)
    for x,y,r in ((-.292,-.043,.036),(-.288,-.126,.034)):
        c.disk("Top trim control",(x,y,.250),r,.022,"black",40,(0,0,1))
        for i in range(12):
            a=math.tau*i/12
            c.disk("Rim flute",(x+r*.94*math.cos(a),y+r*.94*math.sin(a),.252),.0042,.018,"black",8,(0,0,1))
    c.disk("Trim side wheel",(-.213,-.048,.184),.050,.019,"black",40,(1,0,0))
    c.box("Port equipment case",(-.300,-.260,.168),(.116,.139,.149),"leather",.016)
    for y,z in ((.086,.164),(.121,.203)):
        c.strip("Gear or flap selector",(-.298,y+.044,.100),(-.209,y,z),.014,.016,"steel")
        c.rod("Selector knob",(-.226,y,z),(-.194,y,z),.012,"black",20)

    c.box("Right cooling control console",(.290,.305,.212),(.149,.256,.139),"frame",.015)
    label(c,"Cooling",.290,.349,.286,.122,.056,True)
    for x,mat in ((.257,"black"),(.315,"red")):
        c.box("Cooling gate",(x,.285,.288),(.014,.092,.008),"black",.003)
        c.strip("Cooling selector arm",(x,.298,.287),(x+.006,.263,.326),.011,.012,"steel")
        c.disk("Cooling control cap",(x+.007,.262,.333),.010,.020,mat,24,(0,0,1))
    c.box("Starboard switch box",(.289,.031,.196),(.126,.220,.125),"black",.012)
    label(c,"Electrical",.288,.097,.261,.109,.034,True)
    for i in range(10):
        x,y = .253+(i%3)*.035,.051-(i//3)*.041
        c.disk("Switch ring",(x,y,.262),.008,.007,"steel",18,(0,0,1))
        c.rod("Toggle switch",(x,y,.267),(x,y-.008,.284),.0035,"red" if i==0 else "black",14)
    c.box("Radio channel switch box",(.293,-.194,.197),(.114,.129,.125),"frame",.011)
    label(c,"Radio",.294,-.184,.263,.094,.049,True)
    for i in range(4):
        c.disk("Radio preset",(.261+.022*i,-.229,.265),.008,.013,"black",20,(0,0,1))
    c.disk("Oxygen regulator",(.278,.471,.219),.045,.029,"blue",36,(1,0,0))
    c.tube("Oxygen hose",[(.254,.467,.186),(.279,.392,.136),(.286,.105,.120),
                          (.282,-.141,.121),(.261,-.316,.177)],.008,"blue",3)
    for side in (-1,1):
        for i in range(3):
            c.tube("Braced lower wiring",[(side*.265,-.595,.067+i*.019),(side*.287,-.244,.027+i*.019),
                                          (side*.300,.202,.048+i*.019),(side*.266,.581,.132+i*.019)],
                   .0043,"rubber")


def shadow(c):
    c.live.append(c.skin("CabinShadowTub",[ring(y,9) for y in (-.89,-.52,-.15,.22,.52,.84)],
                         "frame",smooth=False))
    c.live.append(c.plate("CabinShadowPanel",[(x,z+DASH_OFFSET[1]) for x,z in PANEL],
                          .690+DASH_OFFSET[0],.011,"frame",0))
    c.live.append(c.plate("CabinShadowHeadPlate",ARMOUR,-.505,.011,"frame",0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", required=True)
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/p47d-25/model/p47d-25_cockpit.glb"))
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    cockpit = Cockpit("p47d-25",args.atlas)
    for material,finish,colour in (("paint","CockpitPaint",(.16,.19,.09)),("frame","CockpitFrame",(.12,.15,.07))):
        cockpit.mat[material].name=finish
        cockpit.mat[material].diffuse_color=(*colour,1)
    hood(cockpit)
    cabin(cockpit)
    instruments(cockpit)
    consoles(cockpit)
    shadow(cockpit)
    cockpit.export(args.output)
