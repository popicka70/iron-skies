"""Build the late Lightning cockpit in the shipped AN 01-75FF-2 airframe datum."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_p38j import CANOPY_TOP_S, CANOPY_WIDTH, FUSELAGE_TOP, _interp, canopy_ring, y, z
from aircraft_common import material
from fighter_cockpit_geometry import Cockpit
from twin_cockpit_geometry import (console_switches, dashboard, finish, flight_instruments,
                                  gear_lamps, pedals, plaque, quadrant, seat, sight, sweep, trim)


FLOOR = -.244
PANEL_Y = .552
BOARD = [(-.308,.244),(.308,.244),(.267,.525),(.304,.601),(.238,.672),
         (-.238,.672),(-.304,.622),(-.284,.540)]


def glazing(c):
    stations = [2.45 + (4.80-2.45)*i/22 for i in range(23)]
    rings = []
    for station in stations:
        top = z(_interp(CANOPY_TOP_S, station))
        rings.append(canopy_ring(y(station), _interp(CANOPY_WIDTH, station),
                                top, max(FUSELAGE_TOP(y(station)), top-.62)))
    # Use a subset of the same tessellated outer skin for the thicker centre
    # lights, not a second glass pass laid over the same polygons.
    glass, fixed = [], []
    for i in range(len(rings)-1):
        for j in range(20):
            faces = fixed if 2 <= i < 7 and 7 <= j < 13 else glass
            faces.append((i*21+j,i*21+j+1,(i+1)*21+j+1,(i+1)*21+j))
    vertices = [p for ring in rings for p in ring]
    for name, faces in (("HoodPane",glass),("ArmourPane",fixed)):
        used = sorted({i for face in faces for i in face})
        index = {old:new for new,old in enumerate(used)}
        c.live.append(c.mesh(name,[vertices[i] for i in used],
                             [tuple(index[i] for i in face) for face in faces],"glass",True))
    for name, row in (("Screen bow",7),("Rear hood hinge bow",17)):
        sweep(c,"Inner "+name,rings[row],.011)
    for j in (0,5,15,20):
        points = [ring[j] for ring in rings[(0 if j in (0,20) else 7):]]
        sweep(c,"Inner "+("window sill" if j in (0,20) else "hood crown rail"),points,.009)
    for j in (7,13):
        sweep(c,"Inner windscreen mullion",[r[j] for r in rings[2:8]],.010)
    sweep(c,"Inner screen lower rebate",rings[2][7:14],.009)
    for k in (5,8,12,15):
        x,yy,zz = rings[17][k]
        c.rod("Aft hood hinge",(x-.014,yy+.004,zz-.020),(x+.014,yy+.004,zz-.020),.007,"steel",18)


def build_cabin(c):
    tub = [(-.233,.411),(-.305,.306),(-.337,.072),(-.275,FLOOR),
           (.275,FLOOR),(.337,.072),(.305,.306),(.233,.411)]
    ys = (-.56,-.43,-.24,-.05,.14,.32,.50,.69)
    def section(yy, inset=0):
        scale = 1-.045*abs(yy-.07)
        return [(x*scale*(1-inset),yy,h) for x,h in tub]

    c.skin("Central nacelle liner", [section(yy) for yy in ys],"paint",.010)
    c.plate("Nacelle pressure-side closeout",
            [(-.228,.411),(-.273,FLOOR),(.273,FLOOR),(.228,.411),
             (.151,.683),(-.151,.683)],ys[0],.023,"paint",.006)
    c.plate("Forward pedal bulkhead",[(x,h) for x,_,h in section(ys[-1])],
            ys[-1]-.008,.024,"paint",.006)
    for yy in ys[1::2]:
        points = section(yy,.013)
        c.tube("Pressed nacelle former",points,.012,"paint",3)
        for x,_,h in points:
            c.screw((x*.981,yy,h+.009),.0033,(-x,0,.4))
    for s in (-1,1):
        c.tube("Sill facing",[(s*.228,yy,.404) for yy in ys[:5]],.012,"paint",2)
        outside = (.277,.315,.325,.325,.325,.325,.315)
        c.skin("Formed window well",
               [[(s*.230,yy,.409),(s*.245,yy,.442),(s*(x-.024),yy,.502),
                 (s*x,yy,.528),(s*x,yy,.538)] for yy,x in zip(ys,outside)],
               "paint",.006)
        c.tube("Rolled window well edge",[(s*x,yy,.538) for yy,x in zip(ys,outside)],
               .007,"rubber",2)
        v = s*.224
        c.box("Window winding gear casing",(v,-.23,.377),(.064,.195,.096),"paint",.012)
        c.disk("Window crank journal",(v-s*.035,-.232,.397),.021,.018,"steel",24,(1,0,0))
        c.tube("Window crank",[(v-s*.043,-.232,.397),(v-s*.048,-.284,.367),
                              (v-s*.064,-.284,.367)],.0075,"steel",2)
        c.rod("Window crank knob",(v-s*.052,-.284,.367),
              (v-s*.083,-.284,.367),.013,"black",20)
    seat(c,"Pilot",0,-.379,FLOOR,.393,.60)
    c.box("Pilot armour mounting bar",(0,-.531,.510),(.375,.046,.079),"paint",.01)
    c.box("Pilot head cushion",(0,-.498,.566),(.176,.062,.091),"leather",.022)
    pedals(c,0,.622,FLOOR)
    c.box("Footwell deck",(0,.29,FLOOR-.010),(.491,.679,.027),"paint",.005)
    for s in (-1,1):
        for j in range(10):
            c.box("Heel tray rib",(s*.116,.03+j*.041,FLOOR+.007),
                  (.156,.014,.014),"steel",.003)
    c.live.append(c.skin("CabinShadowTub",[section(yy) for yy in ys[::2]],
                         "paint",smooth=False))
    c.live.append(c.plate("CabinShadowHeadPlate",[(-.354,.515),(-.245,FLOOR),
                         (.245,FLOOR),(.354,.515),(.237,.650),(-.237,.650)],
                        -.547,.008,"paint",0))


def panel(c):
    dashboard(c,BOARD,PANEL_Y)
    flight_instruments(c,PANEL_Y,(-.094,.575,.049),(-.221,.574,.043),
                       (-.107,.447,.042),(-.221,.447,.037),(.016,.584,.041),
                       (-.198,.344,.026))
    for side,x in (("Left",.126),("Right",.220)):
        for key,h,radius in (("Rpm",.566,.044),("Boost",.454,.042),
                             ("Coolant",.355,.035),("OilTemp",.275,.025)):
            fit_x = x-.029 if side == "Right" and key == "Boost" else x
            fit_r = .028 if key == "Boost" else radius*.94
            c.instrument(key+side,fit_x,PANEL_Y,h,fit_r,"needle")
    for x in (-.110,.012):
        c.instrument("OilPressure",x,PANEL_Y,.344,.034)
    gear_lamps(c,-.222,PANEL_Y,.283)
    console_switches(c,"Main switch box",.028,.675,.157,.393,8,2)
    for x in (-.33,.33):
        c.box("Instrument board mounting angle",(x*.77,.589,.330),(.051,.070,.184),"paint",.005)
    sight(c,"N-3B",0,.636,.698,PANEL_Y,.665,.088)
    c.live.append(c.plate("CabinShadowPanel",BOARD,PANEL_Y+.008,.008,"paint",0))


def controls(c):
    c.box("Throttle stand",(-.248,.193,.125),(.126,.284,.282),"paint",.011)
    quadrant(c,-.244,.188,.268,
             (("Throttle","black"),("Propeller","blue"),("Mixture","red")),.165)
    trim(c,"Pitch",-.300,-.009,.119,.039)
    c.box("Pitch trim mounting angle",(-.316,.024,.120),(.105,.047,.177),"paint",.005)
    c.box("Right side valve stand",(.291,.105,.219),(.083,.396,.264),"paint",.010)
    trim(c,"Yaw",.291,-.104,.244,.031)
    trim(c,"Roll",.286,.287,.232,.031)
    console_switches(c,"Starboard breaker column",.286,.364,.136,.073,3,4)
    c.box("Control column pivot",(0,.418,FLOOR+.055),(.120,.133,.109),"paint",.016)
    c.tube("Lightning control column",[(0,.418,FLOOR+.065),(0,.412,.073),
           (0,.377,.225),(0,.329,.408)],.023,"steel",3)
    c.box("Lightning control wheel boss",(0,.316,.403),(.137,.069,.088),"black",.022)
    outline = [(.171,.390),(.179,.350),(.172,.306),(.143,.267),(.096,.240),
               (0,.228),(-.096,.240),(-.143,.267),(-.172,.306),(-.179,.350),(-.171,.390)]
    c.tube("Open control wheel rim",[(x,.314,h+.055) for x,h in outline],.018,"black",4)
    for s in (-1,1):
        c.tube("Control wheel cast spoke",[(s*.020,.314,.399),(s*.092,.314,.388),
                                          (s*.177,.314,.393)],.014,"black",3)
    c.disk("Dive recovery flap switch bezel",(-.138,.295,.392),.014,.009,"steel",22)
    c.rod("Dive recovery flap switch",(-.138,.290,.392),(-.138,.277,.401),.0049,"black",16)
    plaque(c,"Dive",-.057,.280,.407,.061,.025)
    c.disk("Wheel grip insert",(-.169,.313,.445),.014,.025,"rubber",24,(0,0,1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", required=True)
    parser.add_argument("--output",type=Path,
                        default=Path("game/assets/aircraft/p38j/model/p38j_cockpit.glb"))
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    c = Cockpit("p38j",args.atlas)
    finish(c,"USInteriorGreen",(.125,.171,.079),(.093,.127,.062))
    c.mat["green"] = material("CockpitGreenLamp",(.063,.198,.084),.33)
    glazing(c)
    build_cabin(c)
    panel(c)
    controls(c)
    c.export(args.output)
