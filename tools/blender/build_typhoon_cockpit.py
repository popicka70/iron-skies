"""Build the late sliding-hood Typhoon Mk Ib interior; see spec 0016."""

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aircraft_common import join_meshes, material
from build_typhoon import CANOPY_REAR_S, FUSELAGE_TOP, SILL_Z, WINDSCREEN_S, _y, canopy_profile, canopy_ring
from fighter_cockpit_geometry import Cockpit


PANEL = [(-.288,.199), (.282,.199), (.296,.359), (.251,.502), (.167,.571),
         (.065,.603), (-.069,.603), (-.182,.564), (-.247,.504), (-.302,.361)]
ARMOUR = [(-.231,.160), (.231,.160), (.206,.649), (.132,.765), (-.132,.765), (-.206,.649)]


def section(y, n=33):
    base = min(FUSELAGE_TOP(y), SILL_Z+.02)-.03
    return canopy_ring(y, *canopy_profile(y), base, count=n)


def exterior_rings():
    front, rear = _y(WINDSCREEN_S), _y(CANOPY_REAR_S)
    return [section(rear+(front-rear)*i/19, n=25) for i in range(20)]


def ring_point(y, x):
    return min(section(y, n=25), key=lambda point: abs(point[0]-x))


def label(c, key, x, y, z, w, h, top=False):
    if top:
        points = [(x-w/2,y-h/2,z), (x+w/2,y-h/2,z), (x+w/2,y+h/2,z), (x-w/2,y+h/2,z)]
    else:
        points = [(x-w/2,y,z-h/2), (x+w/2,y,z-h/2), (x+w/2,y,z+h/2), (x-w/2,y,z+h/2)]
    c.badge(key, points)


def hood(c):
    front, rear = _y(WINDSCREEN_S), _y(CANOPY_REAR_S)
    rings = exterior_rings()
    c.live.append(c.skin("HoodPane", rings, "glass"))
    for s in (WINDSCREEN_S+.02, WINDSCREEN_S+.28, CANOPY_REAR_S-.02):
        y = _y(s)
        edge = [(x*.971,y+.008,z-.009) for x,y,z in section(y, n=25)]
        c.tube("Glazing flange", edge, .011, "black", 3)
        c.tube("Compression seal", [(x*.976,y,z-.007) for x,y,z in edge], .004, "rubber")
        for x,y,z in edge[2:-2:4]:
            c.screw((x,y-.011,z), .003)
    for side in (-1,1):
        rail = [ring[0 if side > 0 else -1] for ring in rings[7:]]
        web = [(x*.985,y+.008,z-.008) for x,y,z in rail]
        c.tube("Sliding rail web", web, .008, "frame", 3)
        for x,y,z in web[2:-2:4]:
            c.screw((x,y,z+.002), .0035, (0,0,1))
    bow = _y(WINDSCREEN_S+.28)
    left_front = ring_point(front, -.125)
    right_front = ring_point(front, .125)
    left_bow = ring_point(bow, -.135)
    right_bow = ring_point(bow, .135)
    pane = [left_front, right_front, right_bow, left_bow]
    c.pane("ArmourPane", pane)
    for a,b in zip(pane, pane[1:]+pane[:1]):
        c.strip("Windscreen armour rebate", a, b, .019, .018, "frame")
        for t in (.23,.50,.77):
            c.screw(tuple(p+(q-p)*t+d for p,q,d in zip(a,b,(0,-.011,0))), .003)
    c.plate("Seat and head armour", ARMOUR, -.671, .023, "frame", .007)
    c.box("Leather head pad", (0,-.612,.678), (.174,.083,.109), "leather", .024)
    for side in (-1,1):
        c.strip("Armour attachment brace", (side*.177,-.645,.620), (side*.261,-.877,.187), .026,.022,"steel")
        for z in (.338,.444,.548):
            c.screw((side*.191,-.642,z), .0045, (0,1,0))


def instruments(c):
    c.plate("Instrument panel carrier", PANEL, .330, .029, "panel", .005)
    c.mat["panel_face"] = material("CockpitPanelFace", (.029,.032,.030), .67)
    c.mesh("Instrument panel face",[(x,.328,z) for x,z in PANEL],
           [tuple(range(len(PANEL)))],"panel_face")
    brow = [(x,.322,z+.004) for x,z in PANEL[2:]]
    c.tube("Padded rolled brow", brow, .010, "black", 4)
    c.skin("Dished coaming", [[(x,y+.01,z),(x*.70,.450,min(z-.12,.403))]
                            for x,y,z in brow], "blind", .006)
    blind = [(-.194,.270),(.095,.270),(.095,.524),(.069,.555),
             (-.133,.555),(-.191,.507)]
    c.plate("Shock-mounted blind-flying panel", blind, .311, .016, "blind", .006)
    for x,z in ((-.174,.289),(.077,.289),(.076,.526),(-.166,.510)):
        c.disk("Resilient mounting washer",(x,.308,z),.008,.007,"rubber",18)
        c.screw((x,.301,z),.0038)
    for name,x,z,r,action in (
        ("Airspeed",-.132,.460,.043,"needle"), ("Horizon",-.035,.484,.046,"horizon"),
        ("Climb",.058,.465,.038,"needle"), ("Altitude",-.131,.353,.041,"needle"),
        ("Direction",-.033,.365,.044,"card"), ("Turn",.057,.353,.036,"needle"),
        ("Rpm",.147,.505,.037,"needle"), ("Boost",.228,.452,.035,"needle"),
        ("Coolant",.152,.416,.037,"needle"), ("OilPressure",.242,.359,.032,None),
        ("Fuel",.149,.328,.034,"needle"), ("OilTemp",.218,.278,.032,"needle"),
        ("Flap",-.229,.405,.029,"needle"), ("Clock",-.244,.320,.030,None),
        ("AirPressure",-.170,.238,.027,None), ("Volts",.265,.232,.021,None),
    ):
        c.instrument(name,x,.307 if -.194 < x < .097 else .326,z,r,action)
    c.face("Altimeter thousands inset",(-.131,.297,.337),.013,"AltitudeThousands")
    c.needle("NeedleAltitudeThousands",(-.131,.293,.337),.013,.0008)
    c.live.append(c.disk("SlipBall",(.057,.294,.335),.004,.005,"ink",20))
    c.box("Undercarriage indicator housing",(-.201,.316,.514),(.095,.023,.042),"black",.005)
    for x,name,mat in ((-.232,"GearDownLeft","blue"),(-.202,"GearUp","red"),(-.172,"GearDownRight","blue")):
        c.live.append(c.disk(name,(x,.301,.515),.006,.007,mat,20))
        c.disk("Lamp rim",(x,.303,.515),.009,.004,"steel",20)
    label(c,"Gear",-.201,.302,.501,.089,.015)
    c.box("Tank selector backing",(.135,.314,.244),(.109,.033,.066),"frame",.005)
    label(c,"Tank",.133,.295,.259,.095,.023)
    c.disk("Tank selector",(.136,.293,.228),.018,.021,"black",22)
    c.rod("Tank selector pointer",(.117,.280,.221),(.153,.280,.235),.004,"steel",16)
    c.box("Compass suspension",(0,.271,.236),(.105,.080,.025),"frame",.008)
    c.disk("P-type compass bowl",(0,.236,.214),.051,.045,"black",36)
    c.live.append(c.face("CompassCard",(0,.211,.214),.040,"Compass"))
    c.strip("Compass lubber index",(0,.210,.242),(0,.210,.253),.0025,.0025,"ink")
    c.box("Reflector bracket",(.026,.287,.591),(.105,.061,.025),"frame",.006)
    c.rod("Reflector pedestal",(.026,.372,.571),(.026,.255,.591),.009,"frame",20)
    c.disk("RAF Mk II reflector body",(.027,.271,.602),.040,.072,"black",36,(0,0,1))
    c.disk("Projector lens",(.027,.271,.637),.030,.007,"blue",36,(0,0,1))
    label(c,"Sight",.028,.229,.601,.062,.025)
    pane = [(-.073,.219,.631),(.082,.219,.631),(.082,.247,.698),(-.073,.247,.698)]
    c.pane("ReflectorPane",pane)
    for i in (0,1):
        c.strip("Reflector glass support",pane[i],pane[3-i],.008,.009,"black")


def cabin_ring(y, n):
    w,_,z = section(y,3)[0]
    return [(w*math.cos(a),y,z-(z+.270)*math.sin(a)**.46)
            for a in (math.pi*i/(n-1) for i in range(n))]


def cabin(c):
    ys = [-1.12,-.91,-.70,-.47,-.25,0,.24,.42,.50]
    c.skin("Formed lower cabin liner",[cabin_ring(y,21) for y in ys],"paint",.007)
    c.live.append(c.skin("CabinShadowTub",[cabin_ring(y,9) for y in ys[::2]],"frame",smooth=False))
    c.live.append(c.plate("CabinShadowPanel",PANEL,.345,.010,"frame",0))
    c.live.append(c.plate("CabinShadowHeadPlate",ARMOUR,-.679,.011,"frame",0))
    for y in ys[1:-1]:
        r = cabin_ring(y,21)
        c.tube("Side and floor former",r,.009,"frame",3)
        for x,y,z in r[2:-2:4]:
            c.screw((x,y-.008,z+.006),.0034)
    c.box("Floor heel board",(0,.020,-.226),(.423,.650,.041),"frame",.010)
    c.box("Seat pan",(0,-.421,-.135),(.396,.332,.062),"oxide",.028)
    c.box("Seat back",(0,-.603,.087),(.363,.064,.412),"oxide",.029,(.13,0,0))
    c.box("Seat cushion",(0,-.420,-.089),(.344,.280,.050),"leather",.020)
    for side in (-1,1):
        c.strip("Sutton shoulder webbing",(side*.079,-.578,.343),(side*.130,-.526,.004),.032,.006,"webbing")
        c.box("Harness adjuster",(side*.111,-.541,.135),(.038,.017,.031),"steel",.004)
        x = side*.110
        c.strip("Rudder bar link",(x,.041,-.183),(x,.260,-.090),.023,.019,"steel")
        c.box("Two-position rudder pedal",(x,.243,-.064),(.086,.024,.098),"frame",.012)
        for z in (-.099,-.078,-.057,-.036):
            c.box("Cast pedal rib",(x,.227,z),(.068,.010,.006),"steel",.002)
    c.disk("Rudder reach adjuster",(0,.237,-.121),.033,.013,"black",26)
    c.rod("Rudder adjuster spindle",(0,.237,-.121),(0,.237,-.210),.011,"steel",20)
    c.tube("Bent control column",[(0,-.020,-.198),(0,-.020,-.093),(.011,.013,.081),(0,.015,.176)],
           .017,"steel",4)
    c.box("Column base",(0,-.020,-.202),(.170,.160,.006),"frame",.001)
    grip = [(math.sin(a)*.066,.013,.221+math.cos(a)*.062) for a in (math.tau*i/32 for i in range(33))]
    c.tube("Spade grip",grip,.012,"black",4)
    c.disk("Grip button flange",(-.028,.004,.248),.012,.013,"steel",22)
    c.disk("Grip pushbutton",(-.028,-.005,.248),.008,.008,"red",20)
    c.rod("Grip cross brace",(-.050,.013,.205),(.050,.013,.205),.009,"frame")


def sidewalls(c):
    c.box("Port quadrant casting",(-.274,.095,.132),(.129,.229,.136),"frame",.015,(.07,0,0))
    label(c,"Power",-.272,.110,.204,.114,.046,True)
    for x,z,y,mat in ((-.310,.298,.065,"black"),(-.275,.273,.086,"steel"),
                      (-.246,.239,.052,"red"),(-.216,.230,.135,"black")):
        c.box("Power gate",(x,.096,.204),(.012,.116,.008),"black",.004)
        c.tube("Power control lever",[(x,.121,.160),(x,.108,.223),(x,y,z)],.0078,"steel",3)
        c.rod("Lever handle",(x-.028,y,z),(x+.028,y,z),.014,mat,20)
        c.disk("Lever spindle",(x,y,z),.014,.025,"steel",22)
    c.box("Sloping hydraulic selector bank",(-.258,.274,.101),(.094,.144,.082),"black",.010)
    label(c,"Hydraulic",-.258,.294,.144,.085,.043,True)
    for y,mat in ((.224,"red"),(.261,"black"),(.309,"steel")):
        c.strip("Hydraulic selector",(-.272,y,.137),(-.223,y-.017,.181),.012,.010,"steel")
        c.rod("Selector knob",(-.231,y-.017,.182),(-.209,y-.017,.182),.010,mat,20)
    c.rod("Emergency hydraulic pump",(-.315,-.178,-.114),(-.296,-.106,.151),.011,"steel")
    c.rod("Handpump grip",(-.296,-.106,.150),(-.238,-.112,.185),.013,"black")
    c.box("Trim mounting plate",(-.291,-.171,.104),(.083,.202,.078),"frame",.012)
    label(c,"Trim",-.288,-.156,.146,.069,.037,True)
    for y,r in ((-.211,.041),(-.117,.027)):
        c.disk("Scalloped trim wheel",(-.244,y,.123),r,.019,"black",28,(1,0,0))
        c.disk("Trim wheel boss",(-.232,y,.123),.010,.012,"steel",22,(1,0,0))
    c.box("Remote radio case",(-.302,-.336,.106),(.091,.133,.085),"black",.011)
    label(c,"Radio",-.299,-.306,.151,.078,.036,True)
    for y in (-.351,-.364,-.377,-.390):
        c.disk("Radio preset",(-.280,y,.151),.0048,.009,"steel",16,(0,0,1))

    c.box("Starboard electrical and heat box",(.268,.096,.077),(.122,.251,.129),"black",.010)
    label(c,"Electrical",.264,.173,.144,.109,.037,True)
    for i in range(8):
        x,y = .232+(i%2)*.054,.129-(i//2)*.044
        c.disk("Switch ring",(x,y,.144),.008,.005,"steel",16,(0,0,1))
        c.rod("Switch toggle",(x,y,.147),(x,y-.009,.167),.0036,"red" if i==0 else "black",14)
    c.box("Oxygen regulator body",(.286,.287,.124),(.099,.099,.100),"frame",.014)
    label(c,"Oxygen",.281,.233,.122,.079,.048)
    c.disk("Oxygen shutoff",(.274,.272,.181),.019,.015,"blue",22,(0,0,1))
    c.tube("Oxygen hose",[(.278,.273,.116),(.268,.191,.011),(.277,-.024,-.029),
                          (.309,-.286,.008),(.318,-.489,.083)],.009,"rubber",3)
    c.rod("Starboard priming pump",(.291,.181,-.126),(.272,.221,.067),.010,"steel")
    c.disk("Primer handle",(.272,.219,.068),.015,.012,"black",22,(0,0,1))
    c.box("Hood latch bracket",(.324,-.138,.102),(.071,.125,.042),"frame",.007)
    c.strip("Sliding hood catch",(.304,-.128,.117),(.276,-.207,.163),.016,.013,"steel")
    c.rod("Hood latch grip",(.279,-.202,.157),(.249,-.222,.177),.011,"red",20)
    for side in (-1,1):
        for i in range(3):
            line = c.tube("Clipped control and fluid line",
                          [(side*.296,-.625,-.020+i*.024),
                           (side*.298,-.374,-.063+i*.024),
                           (side*.279,.118,-.098+i*.024),
                           (side*.238,.367,-.052+i*.024)],
                          .0045,"steel" if i==0 else "rubber",3)
            foot = c.rod("Line retainer foot",(side*.279,.118,-.098+i*.024),
                         min(cabin_ring(.118,21),
                             key=lambda p: abs(p[0]-side*.279)+abs(p[2]-(-.098+i*.024))),
                         .009,"frame",20)
            join_meshes("Clipped control and fluid line",[line,foot],c.group)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", required=True)
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/typhoon-1b/model/typhoon-1b_cockpit.glb"))
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    cockpit = Cockpit("typhoon-1b",args.atlas)
    for key,name,colour in (("paint","CockpitPaint",(.115,.145,.096)),
                            ("frame","CockpitFrame",(.088,.110,.075))):
        cockpit.mat[key].name = name
        cockpit.mat[key].diffuse_color = (*colour,1)
    hood(cockpit)
    cabin(cockpit)
    instruments(cockpit)
    sidewalls(cockpit)
    cockpit.export(args.output)
