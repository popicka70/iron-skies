"""Build the FB VI two-seat interior against its shipped fighter canopy."""

import argparse
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aircraft_common import material
from build_mosquito_fb6 import y
from fighter_cockpit_geometry import Cockpit
from twin_cockpit_geometry import (console_switches, dashboard, finish, flight_instruments,
                                  gear_lamps, pedals, plaque, quadrant, seat, sight, sweep, trim)


PILOT_X = -.238
FLOOR = -.264
PANEL_Y = 1.523
BOARD = [(-.402,.394),(.390,.394),(.356,.603),(.331,.684),(.254,.793),
         (-.215,.795),(-.343,.734),(-.399,.639)]
CANOPY = [
    (1.34, [(-.39,.47),(-.24,.60),(.24,.60),(.39,.47)]),
    (1.92, [(-.545,.56),(-.27,.975),(.27,.975),(.545,.56)]),
    (2.11, [(-.552,.57),(-.29,.993),(.29,.993),(.552,.57)]),
    (2.84, [(-.555,.64),(-.27,.956),(.27,.956),(.555,.64)]),
    (3.21, [(-.508,.65),(-.22,.892),(.22,.892),(.508,.65)]),
    (3.61, [(-.255,.73),(-.13,.822),(.13,.822),(.255,.73)]),
]


def glazing(c):
    rings = [[(x,y(station),z) for x,z in ring] for station,ring in CANOPY]
    vertices = [p for ring in rings for p in ring]
    faces = []
    for j in range(len(rings)-1):
        for i in range(3):
            quad = (j*4+i,j*4+i+1,(j+1)*4+i+1,(j+1)*4+i)
            if j == 0 and i == 1:
                c.pane("ArmourPane",[vertices[k] for k in quad])
            elif j == 2 and i != 1:
                centre = [sum(vertices[k][axis] for k in quad)/4 for axis in range(3)]
                centre[0] += -.095 if i == 0 else .095
                tip = len(vertices)
                vertices.append(centre)
                faces.extend((quad[k],quad[(k+1)%4],tip) for k in range(4))
            else:
                faces.append(quad)
    c.live.append(c.mesh("HoodPane",vertices,faces,"glass"))
    for name,j,radius in (("Windscreen",1,.012),("Side-light front",2,.009),
                          ("Side-light aft",3,.010),("Rear",4,.011)):
        sweep(c,"Inner "+name+" bow",rings[j],radius)
    sweep(c,"Inner windscreen foot",rings[0][1:3],.010)
    for i in range(4):
        sweep(c,"Inner "+("sill" if i in (0,3) else "roof rail"),
              [ring[i] for ring in rings],.010)
    for side,j in ((-1,1),(1,2)):
        points = [rings[k][j] for k in (2,3)]
        for x,yy,z in points:
            c.rod("Perspex stop fitting",(x-side*.017,yy-.012,z-.012),
                  (x-side*.017,yy+.012,z-.012),.007,"steel",22)


def cabin(c):
    side = ((.310,.548),(.403,.491),(.460,.413),(.509,.315),
            (.488,.043),(.415,-.162),(.382,FLOOR))
    stations = (.305,.478,.632,.813,.992,1.169,1.343,1.502,1.675)

    def section(yy, inset=0):
        scale = 1-.035*abs(yy-.72)
        half = [(x*scale*(1-inset),yy,z) for x,z in side]
        return [(-x,t,z) for x,t,z in half]+half[::-1]

    c.skin("Moulded plywood lining",[section(yy) for yy in stations],"paint",.010)
    aft = [(-.309,.551),(-.383,FLOOR),(.383,FLOOR),(.309,.551),(.243,.702),
           (.105,.726),(-.105,.726),(-.243,.702)]
    c.plate("Cabin aft frame and bulkhead",aft,stations[0],.025,"paint",.008)
    c.plate("Plywood pedal bulkhead",[(x,z) for x,_,z in section(stations[-1])],
            stations[-1],.025,"paint",.006)
    for yy in stations[1::2]:
        points = section(yy,.015)
        c.tube("Laminated cabin rib",points,.012,"paint",3)
        for x,_,z in points[1:-1:2]:
            c.screw((x*.981,yy,z+.010),.0034,(-x,0,.40))
    for s in (-1,1):
        c.tube("Rolled plywood sill padded edge",[(s*.310,t,.546) for t in stations],.010,"rubber",3)
        outer = (.33,.335,.332,.315,.313,.313,.313,.313,.313)
        c.skin("Upper plywood wall and sill",
               [[(s*.310,t,.548),(s*x,t,.567),(s*(x+.024),t,.557)]
                for t,x in zip(stations,outer)],"paint",.010)
        c.box("Side wall wiring saddle",(s*.440,1.134,.396),(.048,.241,.051),"paint",.010)
        c.tube("Sill conduit",[(s*.434,.457,.431),(s*.440,.783,.427),
               (s*.440,1.145,.417),(s*.432,1.406,.409)],.009,"rubber",3)
    c.box("Cockpit floorboard",(0,1.012,FLOOR-.012),(.742,1.298,.029),"paint",.007)
    seat(c,"Pilot",PILOT_X,.790,FLOOR,.372,.655)
    seat(c,"Navigator",.234,.707,FLOOR,.377,.568,"canvas")
    pedals(c,PILOT_X,1.566,FLOOR)
    for j in range(8):
        c.box("Pilot heel mat rib",(PILOT_X,1.258+j*.036,FLOOR+.007),
              (.285,.013,.016),"rubber",.002)
    c.live.append(c.skin("CabinShadowTub",[section(t) for t in stations[::2]],
                         "paint",smooth=False))
    c.live.append(c.plate("CabinShadowHeadPlate",aft,stations[0]+.009,.006,"paint",0))


def panel(c):
    dashboard(c,BOARD,PANEL_Y)
    flight_instruments(c,PANEL_Y,(-.029,.731,.044),(-.135,.729,.041),
                       (.090,.623,.036),(-.115,.622,.038),(.074,.730,.037),
                       (.217,.719,.029))
    for side,x in (("Left",-.345),("Right",-.268)):
        for key,h,radius in (("Rpm",.692,.031),("Boost",.601,.032),
                             ("Coolant",.510,.031),("OilTemp",.431,.025)):
            fit_x = x + ({"Boost": .021, "Coolant": .058, "OilTemp": .075}.get(key, 0)
                         if side == "Left" else {"Coolant": .060, "OilTemp": .071}.get(key, 0))
            c.instrument(key+side,fit_x,PANEL_Y,h,radius,"needle")
    for x in (-.112,-.021):
        c.instrument("OilPressure",x,PANEL_Y,.512,.030)
    gear_lamps(c,-.059,PANEL_Y,.467)
    console_switches(c,"Starter and ancillary switches",.206,PANEL_Y-.020,.573,.153,4,3)
    c.box("Panel services face",(.301,PANEL_Y-.020,.540),(.103,.041,.247),"black",.012)
    plaque(c,"Selector",.301,PANEL_Y-.042,.628,.087,.028)
    for t in (.496,.563):
        c.disk("Services selector bezel",(.301,PANEL_Y-.042,t),.019,.008,"steel",24)
        c.rod("Services selector grip",(.287,PANEL_Y-.050,t),(.315,PANEL_Y-.050,t),
              .007,"black",20)
    for x in (-.337,.337):
        c.box("Panel support angle",(x,1.615,.450),(.078,.143,.15),"paint",.007)
    sight(c,"Mk II",PILOT_X,1.518,.806,PANEL_Y,.785,.081)
    c.live.append(c.plate("CabinShadowPanel",BOARD,PANEL_Y+.008,.008,"paint",0))


def stations(c):
    c.box("Port throttle pedestal",(-.399,1.172,.278),(.154,.362,.214),"paint",.012)
    quadrant(c,-.395,1.162,.391,(("Throttle","black"),("Propeller","steel")),.163)
    trim(c,"Pitch",-.312,.940,.341,.033)
    c.box("Elevator trim bracket",(-.375,.976,.343),(.162,.042,.167),"paint",.008)
    trim(c,"Yaw",.073,1.500,.760,.023)
    c.box("Rudder trim bracket",(.073,1.552,.755),(.068,.075,.093),"paint",.006)
    trim(c,"Roll",.091,1.492,.401,.028)
    c.box("Aileron trim lower bracket",(.091,1.531,.410),(.091,.049,.103),"paint",.006)
    c.box("Control column pivot",(PILOT_X,1.238,FLOOR+.065),(.123,.137,.131),"paint",.015)
    c.tube("Curved control column",[(PILOT_X,1.243,FLOOR+.131),(PILOT_X,1.237,.052),
              (PILOT_X,1.213,.280),(PILOT_X,1.186,.395)],.022,"steel",3)
    ring = [(PILOT_X+.078*math.cos(math.tau*i/40),1.186,
             .464+.078*math.sin(math.tau*i/40)) for i in range(41)]
    c.tube("Spade grip",ring,.013,"black",3)
    c.box("Spade grip switch casting",(PILOT_X,1.181,.446),(.084,.042,.063),"black",.013)
    c.rod("Grip switch plate arm",(PILOT_X,1.182,.386),(PILOT_X,1.182,.436),.011,"steel",20)
    for dx,colour in ((-.020,"red"),(.020,"black")):
        c.disk("Grip button bezel",(PILOT_X+dx,1.158,.453),.011,.008,"steel",20)
        c.disk("Inert grip button",(PILOT_X+dx,1.151,.453),.007,.008,colour,20)

    c.box("Navigator desk bracket",(.317,1.145,.204),(.198,.226,.416),"paint",.008)
    c.box("Navigator chart board",(.226,1.175,.420),(.325,.295,.030),"black",.010)
    c.box("Navigator chart pad",(.231,1.179,.440),(.242,.201,.012),"paper",.004)
    for i in range(5):
        c.rod("Chart grid line",(.121,1.103+i*.035,.446),(.343,1.103+i*.035,.446),
              .0007,"steel",8)
    for i in range(6):
        x = .134+i*.038
        c.rod("Chart grid line",(x,1.087,.446),(x,1.272,.446),.0007,"steel",8)
    c.box("Map retaining clip",(.218,1.084,.450),(.095,.025,.013),"steel",.004)
    plaque(c,"Navigator",.220,1.294,.437,.188,.036,horizontal=True)
    c.box("Navigator audio box",(.422,.985,.426),(.092,.134,.111),"black",.008)
    plaque(c,"Intercom",.421,.916,.455,.073,.023)
    for x in (.400,.444):
        c.disk("Audio switch", (x,.912,.413), .009,.013,"steel",20)
    c.box("Navigator wireless shelf",(.310,.466,.412),(.290,.228,.026),"paint",.008)
    c.box("Navigator wireless case",(.312,.478,.490),(.250,.181,.142),"black",.014)
    plaque(c,"Radio",.312,.385,.531,.153,.030)
    for x in (.239,.312,.385):
        c.disk("Wireless selector bezel",(x,.385,.461),.018,.008,"steel",24)
        c.disk("Wireless selector", (x,.377,.461), .012,.019,"black",20)
    c.box("Navigator door hinge plate",(.448,.746,.338),(.055,.234,.103),"paint",.008)
    c.tube("Access door grip",[(.429,.687,.350),(.396,.706,.350),
           (.396,.788,.350),(.434,.811,.350)],.010,"steel",3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", required=True)
    parser.add_argument("--output",type=Path,default=Path(
        "game/assets/aircraft/mosquito-fb6/model/mosquito-fb6_cockpit.glb"))
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    c = Cockpit("mosquito-fb6",args.atlas)
    finish(c,"RAFInteriorGreen",(.133,.164,.110),(.097,.130,.081))
    c.mat["green"] = material("CockpitGreenLamp",(.063,.198,.084),.33)
    c.mat["canvas"] = material("CockpitKhakiCanvas",(.153,.130,.071),.94)
    c.mat["paper"] = material("CockpitChartPaper",(.55,.52,.37),.89)
    glazing(c)
    cabin(c)
    panel(c)
    stations(c)
    c.export(args.output)
