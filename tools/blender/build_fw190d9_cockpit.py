"""Build the separate Fw 190 D-9 late blown-hood cockpit; see spec 0016.

Forked from the A-8 fit (`build_fw190_cockpit.py`): the D-9's cockpit is the
same Erla/Revi 16 B installation moved 0.10 m aft relative to the fixed cockpit
eye, because the Jumo nose pushes the windscreen from y +0.75 (A-8) to +0.63
(D-9). Everything that comes from the *canopy section* - the hood skin, the
windscreen/canopy perimeter flanges, the sill rails and tracks - is built from
`build_fw190d`'s own `section()`/`canopy_ring()`, so those frames land exactly
on the exterior glazing edges (measured in validation.md). The interior (dash,
tub, consoles, shadow) is the A-8 layout shifted by `DY`.
"""

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_fw190d import CANOPY_REAR_S, FUSELAGE_TOP, SILL_Z, WINDSCREEN_S, _y, canopy_profile, canopy_ring
from fighter_cockpit_geometry import Cockpit

# A-8 windscreen base y +0.75, D-9 +0.63: the interior moves aft by this much.
DY = -0.10


class D9Cockpit(Cockpit):
    """The A-8 cockpit with a D-9 interior offset; canopy parts opt out."""

    shift = True

    def _p(self, p):
        return (p[0], p[1] + (DY if self.shift else 0.0), p[2])

    def _ps(self, points):
        return [self._p(p) for p in points]

    def box(self, name, xyz, size, mat, edge=.003, rotation=(0, 0, 0)):
        return super().box(name, self._p(xyz), size, mat, edge, rotation)

    def tube(self, name, points, radius, mat, resolution=2):
        return super().tube(name, self._ps(points), radius, mat, resolution)

    def rod(self, name, start, end, r, mat, n=24):
        return super().rod(name, self._p(start), self._p(end), r, mat, n)

    def disk(self, name, xyz, r, depth, mat, n=32, axis=(0, 1, 0)):
        return super().disk(name, self._p(xyz), r, depth, mat, n, axis)

    def plate(self, name, xz, y, depth, mat, edge=.003):
        return super().plate(name, xz, y + (DY if self.shift else 0.0), depth, mat, edge)

    def strip(self, name, a, b, width, depth, mat):
        return super().strip(name, a, b, width, depth, mat)

    def skin(self, name, rings, mat, thickness=0, smooth=True):
        return super().skin(name, [self._ps(r) for r in rings], mat, thickness, smooth)

    def pane(self, name, corners):
        return super().pane(name, self._ps(corners))

    def badge(self, name, corners):
        return super().badge(name, self._ps(corners))

    def face(self, name, xyz, r, tile=None):
        return super().face(name, self._p(xyz), r, tile)

    def needle(self, name, xyz, r, width=.0017):
        return super().needle(name, self._p(xyz), r, width)

    def instrument(self, name, x, y, z, r, action=None):
        shifted = self.shift
        self.shift = False
        try:
            return super().instrument(name, x, y + (DY if shifted else 0.0),
                                      z, r, action)
        finally:
            self.shift = shifted

    def screw(self, p, r=.0038, axis=(0, -1, 0), mat="zinc"):
        return super().screw(p, r, axis, mat)


def section(y, count=37):
    return canopy_ring(y, *canopy_profile(y), min(FUSELAGE_TOP(y), SILL_Z+.02)-.03, count=count)


def label(c, key, x, y, z, w, h):
    c.badge(key, [(x-w/2,y,z-h/2), (x+w/2,y,z-h/2), (x+w/2,y,z+h/2), (x-w/2,y,z+h/2)])


def console_label(c, key, x, y, z, w, h):
    c.badge(key, [(x-w/2,y-h/2,z), (x+w/2,y-h/2,z), (x+w/2,y+h/2,z), (x-w/2,y+h/2,z)])


ARMOUR = [(-.225,.435), (.225,.435), (.193,.693), (.133,.777), (-.133,.777), (-.193,.693)]
BROW = [(-.296,.405), (.296,.405), (.271,.583), (.196,.679),
        (.103,.696), (-.103,.696), (-.196,.679), (-.271,.583)]


def canopy(c):
    # Section-built parts already sit on the D-9's own canopy rings.
    c.shift = False
    rear, front = _y(CANOPY_REAR_S), _y(WINDSCREEN_S)
    rings = [section(rear+(front-rear)*i/15, count=21) for i in range(16)]
    c.live.append(c.skin("HoodPane", rings, "glass"))
    frame_rings = [section(rear+(front-rear)*i/40) for i in range(41)]
    for s in (WINDSCREEN_S+.02, WINDSCREEN_S+.26, CANOPY_REAR_S-.02):
        y = _y(s)
        edge = [(x*.995,y-.004,z-.010) for x,y,z in section(y)]
        c.tube("Inner perimeter flange", edge, .012, "frame", 3)
        c.tube("Canopy felt seal", [(x*.997,y-.006,z-.014) for x,y,z in edge], .004, "rubber")
        for x,y,z in edge[2:-2:3]:
            c.screw((x,y-.012,z), .0027)
    for side in (-1, 1):
        edge = [ring[0 if side > 0 else -1] for ring in frame_rings]
        inner = [(x*.955,y,z-.022) for x,y,z in edge]
        c.skin("Sliding canopy sill", list(zip(edge,inner)), "frame", .007)
        c.tube("Canopy track", [(x*.997,y,z+.002) for x,y,z in edge], .007, "steel")
        c.tube("Sill bead", inner, .010, "paint")
        for x,y,z in inner[2:-2:4]:
            c.screw((x,y,z+.007), .0036, (0,0,1))
    c.shift = False
    corners = [(-.136,.607,.619), (.136,.607,.619), (.136,.372,.838), (-.136,.372,.838)]
    c.pane("ArmourPane", corners)
    for a,b in zip(corners, corners[1:]+corners[:1]):
        c.strip("Windscreen armour rebate", a, b, .019, .018, "frame")
        for i in (1, 2, 3):
            c.screw(tuple(p+(q-p)*i/4+off for p,q,off in zip(a,b,(0,-.010,0))), .003)
    keepers = (
        ((.136, .4895, .7285), (.0453, .528667, .692)),
        ((-.136, .4895, .7285), (-.0453, .450333, .765)),
    )
    for a, b in keepers:
        c.mesh("Armour retainer strap",
               [(a[0],a[1]-.002,a[2]-.002),
                (a[0],a[1]+.002,a[2]+.002),
                (b[0],b[1]+.002,b[2]+.002),
                (b[0],b[1]-.002,b[2]-.002)],
               [(0,1,2),(0,2,3)], "steel")
    for side in (-1,1):
        shoulder = min(section(.49), key=lambda p: abs(p[0]-side*.15))
        c.strip("Windscreen shoulder", (side*.135,.372,.838), shoulder, .018, .020, "frame")
    c.shift = True
    c.plate("Head armour", ARMOUR, -.461, .025, "frame", .008)
    c.plate("Armour reinforcing pad", [(-.161,.573), (.161,.573), (.115,.756),(-.115,.756)],
            -.432, .012, "paint", .006)
    c.box("Leather headrest", (0,-.409,.688), (.143,.055,.091), "leather", .024)
    for x in (-.181,.181):
        c.strip("Armour bracing arm", (x,-.454,.482), (x*1.14,-.592,.591), .025,.019,"steel")
        for z in (.466,.522,.617):
            c.screw((x,-.429,z), .005, (0,1,0))


def dash(c):
    c.plate("Pressed upper instrument panel", BROW, .545, .025, "panel", .005)
    c.tube("Rolled edge under the glareshield", [(x,.534,z) for x,z in BROW[1:]+BROW[:1]],
           .012, "frame", 3)
    c.skin("Glareshield", [[(x,.548,z+.009),(x,.663,min(z+.004,.699))]
                          for x,z in BROW[2:-1]], "black", .010)
    lower = [(-.291,.383), (-.176,.384), (-.130,.405), (.130,.405), (.164,.380),
             (.292,.381), (.266,.268), (.118,.268), (.092,.294), (-.090,.294),
             (-.123,.266),(-.268,.265)]
    c.plate("Separate lower service panel", lower, .581, .023, "frame", .004)
    c.box("Lower centre switch pedestal", (0,.572,.233), (.137,.057,.161), "panel", .009)
    for x in (-.241,-.201,.202,.240):
        for z in (.419,.387,.284):
            c.screw((x,.532 if z > .4 else .572,z), .0038)
    instruments = (
        ("Airspeed",-.187,.550,.035,"needle"), ("Horizon",-.096,.564,.047,"horizon"),
        ("Climb",.012,.560,.040,"needle"), ("Direction",.110,.554,.044,"card"),
        ("Boost",.203,.538,.036,"needle"), ("Altitude",-.229,.454,.037,"needle"),
        ("Rpm",.232,.451,.038,"needle"),
        ("Pressure",-.120,.348,.028,None), ("OilTemp",-.054,.345,.027,"needle"),
        ("Fuel",.055,.349,.029,"needle"), ("PropPitch",.124,.345,.026,None),
        ("Oxygen",.225,.322,.026,None),
    )
    for i,(name,x,z,r,action) in enumerate(instruments):
        y = .538 if i < 7 else .571
        c.box("Instrument shock mount", (x,y+.006,z), (r*2.15,.016,r*2.14), "frame", .007)
        c.instrument(name,x,y,z,r,action)
    c.face("Kilometre inset", (-.229,.531,.441), .013, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.229,.529,.441), .012, .0008)
    c.live.append(c.disk("SlipBall", (-.096,.525,.528), .0038,.007,"ink",20))
    c.box("SZKK display housing", (-.079,.535,.655), (.177,.049,.067), "frame", .006)
    label(c,"Szkk",-.083,.508,.679,.117,.012)
    for i in range(4):
        x = -.139+i*.037
        c.box("Counter aperture", (x,.506,.651), (.026,.010,.030), "black", .003)
        c.box("Counter scale strip", (x,.499,.651), (.005,.005,.023), "ink", .0008)
        c.disk("Counter lamp housing", (x,.503,.631), .005,.005,"black",16)
    c.box("AFN-2 housing", (.135,.533,.645), (.070,.045,.066), "black", .008)
    label(c,"Homing",.135,.509,.646,.054,.047)
    for x,z in ((-.043,.259),(.040,.259),(-.042,.213),(.035,.209),(.205,.355),(-.214,.357)):
        y=.538 if abs(x)<.1 else .565
        c.disk("Switch nut", (x,y,z), .008,.006,"steel",16)
        c.rod("Switch toggle", (x,y-.004,z),(x,y-.022,z+.005), .0032,"black",14)
    label(c,"Tank",.170,.570,.319,.053,.019)
    c.strip("Tank selector", (.171,.575,.348),(.149,.556,.371), .010,.010,"yellow")
    c.rod("Tank selector stem", (.171,.591,.348),(.171,.569,.348), .005, "steel")

    c.box("Revi mounting shoe", (0,.524,.674), (.090,.103,.023), "frame", .007)
    c.box("Revi 16 B casting", (0,.508,.690), (.078,.093,.049), "black", .011, (.10,0,0))
    label(c,"Sight",0,.459,.686,.054,.018)
    c.disk("Collimator rim", (0,.507,.715), .028,.009,"steel",32,(0,0,1))
    reflector = [(-.078,.490,.699),(.078,.490,.699),(.078,.552,.776),(-.078,.552,.776)]
    c.pane("ReflectorPane", reflector)
    for i in (0,1):
        c.strip("Reflector glass support", reflector[i],reflector[3-i], .009,.009,"frame")


def tub_ring(y, count):
    w,_,sill = section(max(_y(CANOPY_REAR_S),min(_y(WINDSCREEN_S)+.07,y)), 3)[0]
    w = max(w, .245)
    return [(w*math.cos(a)*(1-.05*math.sin(a)),y,sill-(sill+.125)*math.sin(a)**.42)
            for a in (math.pi*i/(count-1) for i in range(count))]


def tub(c):
    ys = [-.67+1.40*i/32 for i in range(33)]
    c.skin("Continuous formed cockpit liner", [tub_ring(y,37) for y in ys], "paint", .007)
    for y in (ys[0],ys[-1]):
        c.plate("Cabin bulkhead", [(x,z) for x,_,z in reversed(tub_ring(y,23))],
                y,.014,"paint")
    for side in (-1,1):
        for y in (-.55,-.39,-.24,-.08,.09,.26,.44,.60):
            ring = tub_ring(y,37)
            edge = ring[:10] if side > 0 else ring[-10:]
            c.tube("Pressed frame lip", [(x*.965,y,z+.006) for x,y,z in edge],
                   .008,"frame",3)
            for x,y,z in edge[2::3]:
                c.screw((x*.925,y,z+.015), .0036, (-side,0,.4))
        for j in range(3):
            c.tube("Loom behind console", [(side*.271,.51,.223+j*.015),
                                          (side*.295,.20,(.300+j*.015) if side > 0
                                                        else (.168+j*.016)),
                                          (side*.302,-.23,.145+j*.014),
                                          (side*.232,-.54,.146+j*.014)], .004,"rubber")
        x = .149*side
        c.strip("Pedal linkage", (x,.239,-.045),(x,.511,.188), .027,.025,"steel")
        c.plate("Rudder pedal shoe", [(x-.046,.140),(x+.046,.140),(x+.048,.241),
                                    (x+.032,.264),(x-.032,.264),(x-.048,.241)],
                .461,.021,"frame",.007)
        for i in range(7):
            c.box("Tread serration", (x,.448,.157+i*.013), (.078,.012,.005),"steel",.0018)
        c.tube("Pedal stirrup", [(x-.044,.463,.224),(x-.033,.420,.227),
                                (x+.033,.420,.227),(x+.044,.463,.224)],.006,"steel",3)
        c.box("Seat support track", (side*.176,-.167,-.036), (.039,.55,.043),"frame",.007)
        for i in range(7):
            c.screw((side*.176,-.400+.071*i,-.012), .0045,(0,0,1))
    c.box("Heelboard", (0,.275,-.081), (.448,.57,.035),"frame",.008)
    for x in (-.128,.128):
        for i in range(9):
            c.box("Stamped heel strip", (x,.039+i*.054,-.057), (.147,.021,.010),"paint",.004)
    c.box("Seat bucket", (0,-.222,.040), (.414,.350,.080),"frame",.032)
    c.box("Seat cushion", (0,-.203,.090), (.329,.273,.072),"leather",.029)
    c.box("Seat back", (0,-.388,.230), (.374,.050,.358),"paint",.023,(.13,0,0))
    for side in (-1,1):
        c.box("Seat side pressing", (side*.180,-.210,.117), (.052,.303,.121),"frame",.020)
        web = [(side*(.096+.045*t),-.379+.305*t,.421-.291*t-.038*math.sin(math.pi*t))
               for t in (i/20 for i in range(21))]
        c.skin("Harness webbing", [[(x-.020,y,z),(x,y,z+.006),(x+.020,y,z)]
                                   for x,y,z in web],"webbing",.003)
        x,y,z = web[-5]
        c.tube("Harness adjustment buckle", [(x-.024,y,z),(x+.024,y,z),(x+.024,y+.028,z),
                                             (x-.024,y+.028,z),(x-.024,y,z)], .0045,"steel",3)
    c.box("Control mixer housing",(0,.112,-.013),(.149,.153,.083),"frame",.016)
    for i in range(6):
        c.disk("Column gaiter fold",(0,.119,.039+i*.009),.045-i*.004,.009,"rubber",32,(0,0,1))
    c.tube("Bent control column",[(0,.119,.072),(0,.111,.166),(-.017,.082,.268),
                                  (-.018,.092,.335)],.017,"steel",4)
    c.box("Control grip",(-.018,.091,.357),(.057,.061,.118),"black",.021,(.12,0,-.15))
    c.box("Grip switch head",(-.012,.093,.414),(.067,.058,.040),"frame",.010)
    c.disk("Grip red button",(-.027,.061,.391),.010,.010,"red")
    c.rod("Grip guard",(-.002,.070,.350),(.015,.056,.398),.0045,"steel")


def consoles(c):
    for side in (-1,1):
        c.box("Pressed console trunk",(side*.251,.013,.365),(.139,.689,.143),"frame",.015)
        c.box("Console top sheet",(side*.251,.015,.437),(.133,.671,.014),"panel",.004)
        for x in (side*.192,side*.305):
            for i in range(10):
                c.screw((x,-.304+i*.069,.446), .0032,(0,0,1))
    c.box("Kommandogeraet throttle quadrant",(-.260,.237,.463),(.083,.193,.054),"frame",.013)
    c.box("Single lever gate",(-.249,.243,.492),(.013,.149,.007),"black",.002)
    c.tube("Single engine power lever",[(-.248,.242,.489),(-.246,.212,.541),(-.229,.177,.564)],
           .011,"steel",3)
    c.rod("Throttle grip",(-.274,.174,.569),(-.203,.174,.569),.017,"black",32)
    c.box("Grip rocker",(-.204,.174,.574),(.014,.019,.016),"steel",.004)
    console_label(c,"Power",-.250,.103,.453,.111,.025)
    for key,y,cols in (("Gear",.047,("blue","red")),("Flap",-.042,("black","yellow","blue")),
                       ("Trim",-.131,("black","black"))):
        c.box("Recessed push-button plate",(-.252,y,.448),(.116,.073,.014),"frame",.005)
        console_label(c,key,-.251,y+.021,.456,.101,.024)
        for i,mat in enumerate(cols):
            x=-.252+(i-(len(cols)-1)/2)*.034
            c.disk("Push-button ring",(x,y-.015,.459),.012,.008,"steel",20,(0,0,1))
            c.disk("Electric control button",(x,y-.015,.465),.008,.012,mat,20,(0,0,1))
    c.box("Gear and flap indicator housing",(-.194,.485,.391),(.086,.042,.071),"black",.009)
    for x,z,name,mat in ((-.215,.403,"GearDownLeft","blue"),(-.174,.403,"GearDownRight","blue"),
                         (-.194,.416,"GearUp","red"),(-.215,.379,"FlapRetracted","blue"),
                         (-.194,.379,"FlapTakeoff","yellow"),(-.173,.379,"FlapLanding","blue")):
        c.live.append(c.disk(name,(x,.461,z),.0062,.006,mat,20))
        c.disk("Annunciator rim",(x,.463,z),.0082,.004,"steel",20)
    c.box("FuG switch enclosure",(-.249,-.245,.456),(.110,.126,.041),"frame",.008)
    console_label(c,"Radio",-.250,-.213,.479,.092,.026)
    for i in range(3):
        c.disk("Radio selector",(-.284+.033*i,-.259,.480),.012,.014,"black",20,(0,0,1))

    c.box("Breaker enclosure",(.250,.065,.456),(.119,.278,.043),"black",.010)
    console_label(c,"Electrical",.250,.166,.480,.099,.037)
    for col in range(3):
        for row in range(5):
            x,y = .213+col*.036,.117-row*.043
            c.disk("Breaker rim",(x,y,.480),.011,.008,"steel",20,(0,0,1))
            c.disk("Breaker cap",(x,y,.489),.0076,.014,"red" if (col,row)==(0,1) else "black",20,(0,0,1))
    c.instrument("Clock",.247,.354,.474,.026)
    c.disk("Oxygen regulator body",(.246,-.182,.458),.046,.026,"blue",36,(0,0,1))
    c.disk("Oxygen selector cap",(.245,-.182,.480),.023,.024,"black",28,(0,0,1))
    c.tube("Oxygen feed tube",[(.278,-.199,.463),(.305,-.166,.404),(.301,.17,.338),
                              (.252,.416,.341),(.225,.565,.300)],.0052,"blue",3)
    x,y,z = .263,-.279,.477
    c.disk("Sliding hood drive wheel",(x,y,z),.036,.013,"steel",40,(0,0,1))
    c.rod("Hood drive crank",(x,y,z),(x+.023,y-.024,z+.022),.005,"steel")
    c.disk("Hood crank grip",(x+.023,y-.024,z+.028),.008,.019,"black",20,(0,0,1))
    for side in (-1,1):
        conduit = [(side*.190,-.442,.035),(side*.191,-.136,-.005),
                   (side*.202,.040,-.036),(side*.192,.233,-.015),
                   (side*.190,.538,.135)]
        c.tube("Seat rail hydraulic conduit", conduit, .007, "steel")
        for i in range(8):
            y = -.396+i*.10
            for a, b in zip(conduit, conduit[1:]):
                if a[1] <= y <= b[1]:
                    t = (y-a[1])/(b[1]-a[1])
                    x = a[0]+(b[0]-a[0])*t
                    z = a[2]+(b[2]-a[2])*t
                    break
            c.box("Cable saddle",(x,y,z),(.030,.016,.010),"paint",.004)
            c.rod("Cable saddle clamp", (x-.020,y,z), (x+.020,y,z),
                  .0028, "steel")


def shadow(c):
    c.live.append(c.skin("CabinShadowTub",[tub_ring(y,9) for y in (-.64,-.39,-.10,.22,.46,.70)],
                         "frame",smooth=False))
    c.live.append(c.plate("CabinShadowPanel",BROW,.555,.008,"frame",0))
    c.live.append(c.plate("CabinShadowHeadPlate",ARMOUR,-.453,.009,"frame",0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", required=True)
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/fw190-d9/model/fw190-d9_cockpit.glb"))
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    cockpit = D9Cockpit("fw190-d9", args.atlas)
    canopy(cockpit)
    tub(cockpit)
    dash(cockpit)
    consoles(cockpit)
    shadow(cockpit)
    cockpit.export(args.output)
