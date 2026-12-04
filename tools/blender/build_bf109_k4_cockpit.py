"""Build the separate Bf 109 K-4 Erla cockpit; see spec 0016."""

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aircraft_common import join_cockpit_meshes
from build_bf109_k4 import CANOPY_REAR_S, FUSELAGE_TOP, SILL_Z, WINDSCREEN_S, _y, canopy_profile, canopy_ring
from fighter_cockpit_geometry import Cockpit


def section(y, samples=41):
    return canopy_ring(y, *canopy_profile(y), min(FUSELAGE_TOP(y), SILL_Z+.02)-.03, count=samples)


def ring_z(y, x, samples=41):
    """Z of the exterior canopy ring at a given x (the frame edge, not a chord)."""
    return min(section(y, samples=samples), key=lambda p: abs(p[0]-x))[2]


def placard(c, key, x, y, z, w, h):
    c.badge(key, [(x-w/2, y, z-h/2), (x+w/2, y, z-h/2),
                  (x+w/2, y, z+h/2), (x-w/2, y, z+h/2)])


def canopy(c):
    # Same sill and crown stations as LOD0, with planar sides and roof instead
    # of its silhouette loft. The armour top is the middle of the forward bow.
    front, rear = _y(WINDSCREEN_S+.32), _y(CANOPY_REAR_S)
    fw, _, fz = section(front)[0]
    rw, _, rz = section(rear)[0]
    ft, rt = canopy_profile(front)[1], canopy_profile(rear)[1]
    # The bows follow the exterior canopy ring so every frame member sits on the
    # same glazing edge as the LOD0 hood (the D-9 cockpit gate: <= 1 cm). A flat
    # four-point trapezoid left the roof corners 10 cm above the curved hood.
    fore_bow = [tuple(p) for p in section(front, samples=19)]
    rear_bow = [tuple(p) for p in section(rear, samples=19)]
    glazing = [c.skin("Erla glazing", [rear_bow, fore_bow], "glass", smooth=False)]
    shadows = []
    for bow, width, screws in ((fore_bow, .026, (.16, .40, .64, .86)),
                               (rear_bow, .016, (.25, .75))):
        for a,b in zip(bow, bow[1:]):
            c.strip("Straight Erla bow", a, b, width, .027, "frame")
            shadows.append(c.rod("Bow shadow", a, b, width*.42, "frame", 6))
            c.rod("Bow seal", (a[0], a[1]+.01, a[2]), (b[0], b[1]+.01, b[2]), .004, "rubber")
            for t in screws:
                x, y, z = (p+(q-p)*t for p,q in zip(a,b))
                c.screw((x, y-.015, z), .0031)
    for i in (0, 18):
        a, b = rear_bow[i], fore_bow[i]
        c.strip("Erla sill rail", a, b, .032, .020, "frame")

    corners = [(-.142, .641, ring_z(.641, -.142)), (.142, .641, ring_z(.641, .142)),
               (.116, front, ring_z(front, .116)), (-.116, front, ring_z(front, -.116))]
    c.pane("ArmourPane", corners)
    for i, a in enumerate(corners):
        b = corners[(i+1) % 4]
        c.strip("Windscreen armour channel", a, b, .026, .031, "frame")
        for t in (.18, .39, .61, .82):
            x, y, z = [p+(q-p)*t for p, q in zip(a, b)]
            c.screw((x, y-.013, z), .0031)
    for side in (-1, 1):
        # The quarter pane must use the sill and outer point on its own side;
        # the first pass paired the starboard foot with the port sill (and the
        # port outer with the starboard ring), which crossed the two base
        # channels into a false X-brace behind the windscreen.
        foot = corners[1 if side > 0 else 0]
        shoulder = corners[2 if side > 0 else 3]
        sill = fore_bow[0 if side > 0 else -1]
        outer = fore_bow[1 if side > 0 else -2]
        glazing.append(c.mesh("Flat windscreen quarter", [foot, sill, outer, shoulder],
                              [(0, 1, 2), (0, 2, 3)], "glass"))
        c.strip("Windscreen quarter base", foot, sill, .020, .025, "frame")
    c.live.append(join_cockpit_meshes("HoodPane", glazing, c.group))
    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))
    back = [(-.125, -.486, .637), (.125, -.486, .637),
            (.098, -.523, .817), (-.098, -.523, .817)]
    c.pane("RearArmourPane", back)
    for i in range(4):
        c.strip("Rear armour carrier", back[i], back[(i+1) % 4], .027, .023, "frame")
    c.plate("Rear head-plate", [(-.183, .378), (.183, .378), (.163, .645), (-.163, .645)],
            -.52, .028, "frame", .008)
    c.box("Headrest", (0, -.484, .614), (.148, .049, .072), "leather", .019)
    for y in (-.43, -.17, .095):
        x, _, z = section(y)[0]
        c.rod("Starboard hinge bearing", (x-.012, y-.026, z+.010), (x-.012, y+.026, z+.010),
              .013, "frame", 32)
        c.rod("Hinge pin", (x-.012, y-.033, z+.010), (x-.012, y+.033, z+.010), .005, "steel")
    c.strip("Hood latch", (-.319, -.033, .449), (-.279, .056, .480), .018, .020, "red")


def panel(c):
    arch = [(-.323, .195), (.325, .195), (.329, .377), (.282, .499), (.202, .576),
            (.108, .617), (.025, .627), (-.095, .617), (-.197, .566), (-.285, .482), (-.327, .387)]
    c.plate("Main instrument panel", arch, .595, .025, "panel")
    c.tube("Rolled panel brow", [(x, .578, z) for x, z in arch[2:]+arch[:1]], .010, "frame")
    ft = [(-.187, .300), (.053, .300), (.067, .383), (.068, .548),
          (.032, .564), (-.183, .554), (-.197, .528)]
    c.plate("FT instruments carrier", ft, .568, .027, "blind")
    for x, z in ((-.170, .313), (-.177, .539), (.048, .542), (.042, .312)):
        c.disk("Resilient mount", (x, .559, z), .010, .015, "rubber")
        c.screw((x, .548, z), .0045)
    instruments = (
        ("Direction", -.133, .489, .043, "card"), ("Horizon", -.013, .490, .048, "horizon"),
        ("Altitude", -.130, .369, .042, None), ("Airspeed", -.015, .363, .043, "needle"),
        ("Boost", .133, .487, .041, "needle"), ("Turn", .219, .463, .028, "needle"),
        ("MW50", -.265, .455, .022, None),
        ("Rpm", .116, .367, .042, "needle"), ("Climb", .211, .367, .030, "needle"),
        ("Coolant", .201, .286, .027, "needle"), ("OilTemp", .135, .266, .026, "needle"),
        ("Fuel", .203, .219, .028, "needle"), ("OilPressure", .149, .183, .024, None),
        ("FuelPressure", .094, .213, .023, None), ("Clock", -.230, .406, .028, None),
        ("Oxygen", .159, .122, .025, None),
    )
    for i, (name, x, z, radius, action) in enumerate(instruments):
        y = .558 if i < 4 else .586
        mat = "oxide" if name in {"Altitude", "Airspeed", "Boost"} else "frame"
        c.box("Instrument square flange", (x,y+.003,z), (radius*2.15,.012,radius*2.14), mat,
              min(.010,radius*.21))
        for dx in (-.90, .90):
            c.screw((x+dx*radius,y-.005,z+radius*.85), .0027)
        c.instrument(name, x, y, z, radius, action)
    # K-4 MW 50 pressure gauge: the handbook puts it on the instrument panel
    # frame (upper right); the surviving panel and the modern manuals show it on
    # the left, where this panel mounts it. No MW 50 feed pressure is simulated,
    # so the needle is parked at the 0.7 kg/cm2 normal reading (INOP).
    c.needle("NeedleMW50", (-.265, .577, .455), .020)
    c.live[-1].rotation_euler = (0, math.radians(45), 0)
    c.face("Altimeter inner kilometre scale", (-.130,.552,.354), .013, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.130,.548,.354), .012, .0008)
    c.needle("NeedleAltitude", (-.130,.545,.369), .038)
    c.disk("Altimeter pivot pin", (-.130,.543,.369), .0038, .002, "black", 14)
    c.live.append(c.face("CompassCard", (-.236,.555,.516), .026, "Compass"))
    c.disk("Direct compass shell", (-.236,.574,.516), .032, .029, "frame")
    c.box("Compass witness line", (-.236,.551,.538), (.002, .003, .010), "ink", .0004)
    c.live.append(c.disk("SlipBall", (.219,.571,.448), .0044, .008, "ink", 28))

    c.box("SZKK box", (-.095, .573, .580), (.153, .051, .067), "frame", .007)
    placard(c, "Szkk", -.095, .546, .600, .135, .021)
    for x in (-.147, -.104, -.062):
        c.box("Ammunition counter window", (x, .546, .573), (.032, .011, .018), "black", .004)
        c.box("Parked mechanical scale", (x, .539, .573), (.016, .003, .007), "ink", .0008)
    for x in (-.168, -.022):
        c.screw((x, .544, .581), .003)
    c.box("Undercarriage indicator housing", (-.25, .559, .358), (.093, .032, .050), "frame")
    placard(c, "Gear", -.25, .542, .370, .080, .019)
    for x, name, mat in ((-.273, "GearDownLeft", "blue"), (-.243, "GearUp", "red"),
                         (-.213, "GearDownRight", "blue")):
        lens = c.disk(name, (x, .535, .345), .0075, .006, mat)
        c.live.append(lens)
        c.disk("Gear lamp rim", (x, .538, .345), .010, .004, "steel")
    for x in (-.252, -.21, -.172, .173, .216, .267):
        c.screw((x, .580, .199), .004)
    c.box("Panel junction and magneto selector", (-.198, .579, .195), (.102, .066, .073), "black", .008)
    c.disk("Magneto rotary knob", (-.198, .537, .192), .017, .024, "red")
    c.box("Ignition grip", (-.198, .522, .192), (.034, .012, .009), "black", .0025)

    c.box("Revi foot", (0, .548, .619), (.081, .114, .026), "frame", .009)
    c.box("Revi 16 B casting", (0, .495, .661), (.079, .102, .079), "black", .014,
          (math.radians(-18), 0, 0))
    placard(c, "Sight", 0, .435, .653, .054, .023)
    c.disk("Collimator rim", (0, .497, .699), .031, .012, "steel", 40, (0, 0, 1))
    c.disk("Collimator lens", (0, .497, .707), .025, .007, "blue", 40, (0, 0, 1))
    reflector = [(-.075, .483, .705), (.075, .483, .705),
                 (.075, .541, .774), (-.075, .541, .774)]
    c.pane("ReflectorPane", reflector)
    for i in (0, 1):
        c.strip("Revi glass clamp", reflector[i], reflector[3-i], .009, .009, "frame")


def tub(c):
    ys = [-.62+i*1.274/36 for i in range(37)]
    rings = []
    for y in ys:
        x, _, z = section(max(_y(CANOPY_REAR_S), min(_y(WINDSCREEN_S), y)))[0]
        vertices = []
        for i in range(49):
            a = math.pi*i/48
            vertices.append((x*math.cos(a)*(1-.095*math.sin(a)), y, z-(z+.047)*math.sin(a)**.54))
        rings.append(vertices)
    c.skin("Continuous inner fuselage shell", rings, "paint", .007)
    for ring, y in ((rings[0], ys[0]), (rings[-1], ys[-1])):
        c.plate("Tub closure", [(p[0], p[2]) for p in reversed(ring)], y, .012, "paint")
    c.plate("Forward footwell firewall", [(-.27, .16), (.27, .16), (.24, .526), (-.24, .526)],
            .633, .015, "frame")
    c.box("Rudder heelboard", (0, .344, .019), (.43, .46, .040), "frame", .012)
    for side in (-1, 1):
        for y in (-.526, -.382, -.228, -.067, .104, .268, .423):
            ring = rings[min(range(len(ys)), key=lambda i: abs(ys[i]-y))]
            half = ring[:13] if side > 0 else ring[-13:]
            c.tube("Formed wall stiffener", [(x*.967, y, z+.002) for x, _, z in half], .010, "frame", 3)
            for x, _, z in half[1::4]:
                c.screw((x*.925, y+.012, z+.014), .0037, (-side, 0, .3))
        for z, frac in ((.387, .95), (.299, .913), (.175, .84)):
            edge = [(side*section(y)[0][0]*frac, y, z) for y in ys[2:-2:2]]
            c.tube("Wall longeron edge", edge, .0065, "frame", 3)
            for i, (x, y, z) in enumerate(edge):
                c.screw((x-side*.007, y, z+.008), .0029+(.0004 if i % 4 == 0 else 0), (-side, 0, 0))
        x = side*.139
        c.strip("Pedal pushrod", (x, .243, .087), (x, .504, .258), .026, .021, "steel")
        c.plate("Scalloped pedal", [(x-.046,.139), (x+.046,.139), (x+.053,.164),
                                    (x+.036,.272), (x-.036,.272), (x-.053,.164)],
                .458, .017, "steel", .007)
        for i in range(8):
            c.box("Pedal anti-slip rib", (x, .449, .161+i*.012), (.069, .013, .005), "frame", .002)
        c.tube("Pedal stirrup", [(x-.042,.465,.235), (x-.035,.416,.223), (x+.035,.416,.223),
                                (x+.042,.465,.235)], .006, "steel", 3)
    c.box("Seat bucket", (0, -.242, .132), (.408, .354, .088), "frame", .029)
    c.box("Seat back", (0, -.384, .269), (.378, .047, .320), "paint", .021, (.19, 0, 0))
    for x in (-.174, .174):
        c.box("Pressed seat lip", (x, -.242, .199), (.057, .32, .114), "frame", .020)
    for i in range(8):
        c.box("Seat pan pressing", (0, -.341+i*.031, .182), (.272, .015, .015), "paint", .006)
    for side in (-1, 1):
        belt = [(side*(.107+.027*math.sin(math.pi*i/24)), -.346+.259*i/24,
                 .458-.274*i/24-.040*math.sin(math.pi*i/24)) for i in range(25)]
        c.skin("Harness webbing", [[(x-.020,y,z), (x,y+.004,z+.005), (x+.020,y,z)]
                                   for x, y, z in belt], "webbing", .003)
        for x, y, z in belt:
            for off in (-.015, .015):
                c.rod("Harness thread", (x+off, y, z+.005), (x+off, y+.008, z-.004),
                      .00056, "leather", 8)
        x, y, z = belt[-7]
        c.tube("Harness adjuster", [(x-.025,y,z), (x+.025,y,z), (x+.025,y+.028,z),
                                   (x-.025,y+.028,z), (x-.025,y,z)], .0045, "steel", 3)
    c.box("Column gimbal", (0, .153, .038), (.156, .131, .069), "frame", .014)
    c.tube("Control column", [(0,.164,.062), (0,.145,.143), (-.011,.126,.246),
                              (-.014,.120,.304)], .017, "steel", 4)
    for i in range(7):
        c.disk("Gaiter pleat", (0,.155,.065+i*.007), .046-i*.0043, .009, "leather", 44, (0,0,1))
    c.box("KG 13 grip casting", (-.014,.112,.352), (.057,.058,.118), "black", .021, (.19,0,-.12))
    c.box("Grip palm heel", (-.023,.098,.304), (.071,.043,.027), "black", .010)
    c.box("Grip switch housing", (-.011,.115,.405), (.063,.052,.034), "frame", .011)
    c.disk("Grip button cap", (-.027,.089,.393), .011, .010, "red")
    c.rod("Grip guard", (.017,.095,.349), (.017,.094,.395), .005, "steel")


def sidewalls(c):
    for idx, (x, r, label) in enumerate(((-.244, .119, "Trim"), (-.278, .131, "Flap"))):
        y, z = -.127+idx*.017, .254-idx*.015
        points = [(x, y+r*math.cos(math.tau*i/96), z+r*math.sin(math.tau*i/96)) for i in range(97)]
        c.tube(f"{label} handwheel rim", points, .009, "black", 4)
        c.tube("Handwheel index stripe", [(x+.007, a, b) for _, a, b in points], .0024,
               "red" if idx == 0 else "steel")
        c.rod("Handwheel hub", (x-.023,y,z), (x+.019,y,z), .031, "frame", 48)
        for i in range(5):
            a = math.tau*i/5
            c.strip("Pressed handwheel spoke", (x,y,z),
                    (x,y+r*.96*math.cos(a),z+r*.96*math.sin(a)), .020, .013, "steel")
        for i in range(32):
            a, b, d = points[3*i]
            c.disk("Grip flute", (a,b,d), .0041, .014, "rubber", 12, (1,0,0))
        placard(c, label, -.252+idx*.059, .019, .373, .101, .025)

    c.box("Throttle quadrant casing", (-.275,.221,.313), (.109,.221,.104), "frame", .021)
    placard(c, "Power", -.268,.102,.302,.093,.027)
    for y in (.163,.221,.282):
        c.screw((-.218,y,.327),.005,(1,0,0))
    c.tube("Throttle lever", [(-.265,.221,.345), (-.258,.201,.406), (-.250,.170,.463)],
           .012, "steel", 4)
    c.rod("Throttle grip", (-.288,.170,.468), (-.218,.170,.468), .020, "black", 44)
    c.rod("Pitch-control cap", (-.217,.170,.468), (-.207,.170,.468), .010, "yellow")
    c.strip("Radiator lever", (-.269,.409,.285), (-.233,.378,.333), .019,.013,"steel")
    c.rod("Radiator lever tip", (-.255,.378,.333), (-.213,.378,.333), .008,"red")
    for i in range(4):
        c.tube("Port wiring looms", [(-.290,.491,.254+i*.013), (-.290,.308,.181+i*.013),
                                    (-.323,.030,.140+i*.013), (-.290,-.43,.154+i*.013)],
               .0042, "black")

    c.box("Electrical breaker housing", (.282,.195,.276), (.064,.292,.191), "frame", .013)
    c.box("Breaker Bakelite face", (.247,.195,.277), (.016,.257,.152), "black", .008)
    c.badge("Electrical", [(.235,.307,.328), (.235,.083,.328), (.235,.083,.353), (.235,.307,.353)])
    for i in range(12):
        y, z = .110+.034*(i%6), .239+.053*(i//6)
        c.disk("Breaker collar", (.235,y,z), .012,.008,"steel",28,(1,0,0))
        c.disk("Breaker cap", (.225,y,z), .008,.015,"black",24,(1,0,0))
        c.disk("Breaker head", (.217,y,z), .0053,.003,"red" if i in (2,7) else "ink",20,(1,0,0))
    c.box("FuG control box", (.263,-.152,.304), (.097,.179,.104), "frame", .015)
    c.badge("Radio", [(.213,-.069,.329),(.213,-.234,.329),(.213,-.234,.351),(.213,-.069,.351)])
    for i, y in enumerate((-.206,-.160,-.112)):
        c.disk("Radio knob", (.208,y,.298), .013,.013, "black", 32,(1,0,0))
        c.screw((.207,y,.268),.0027,(-1,0,0))
    fuel = [( .266,.561,.389),(.303,.381,.420),(.303,.253,.428),(.309,.077,.408),
            (.310,-.040,.391),(.272,-.252,.284),(.261,-.390,.201)]
    c.tube("Yellow fuel line", fuel, .009,"yellow",4)
    for p in fuel[1:-1]:
        c.rod("Fuel line ferrule", (p[0],p[1]-.010,p[2]), (p[0],p[1]+.010,p[2]), .012,"steel")
    c.disk("Oxygen regulator", (.261,-.126,.175), .049,.037,"blue",48,(1,0,0))
    c.disk("Oxygen valve cover", (.236,-.126,.175), .031,.019,"blue",40,(1,0,0))
    for i in range(3):
        c.tube("Oxygen plumbing", [(.248,-.127+i*.016,.154),(.263,-.089+i*.024,.117),
                                  (.239,-.026+i*.023,.087),(.214,.142+i*.024,.081)], .005,"blue")
    for i in range(5):
        c.tube("Starboard cable loom", [(.272,.509,.202+i*.018),(.280,.350,.165+i*.011),
                                       (.294,.159,.125+i*.012),(.246,-.42,.090+i*.015)], .0044,"rubber")
    for side in (-1, 1):
        x = side*.200
        c.tube("Heelboard equipment conduit", [(x,-.35,.055),(x,.215,.055),
                                               (x,.376,.052),(x,.550,.104)], .009,"frame",3)
        for y in (-.299,-.206,-.104,.020,.126,.220,.315,.411):
            c.box("Conduit saddle", (x, y, .055), (.043,.018,.018), "steel", .005)
            for dx in (-.015,.015):
                c.screw((x+dx,y,.066), .0039, (0,0,1))
            c.box("Floor cover seam", (side*.132,y,.043), (.123,.004,.006), "rubber", .001)
        for i in range(9):
            y = -.371+i*.061
            c.box("Fluted seat rail reinforcement", (side*.212,y,.113), (.026,.044,.039), "frame", .007)
            c.screw((side*.214,y,.135), .0037, (0,0,1))
        plate = [(side*.223,-.538,.427), (side*.303,-.303,.442),
                 (side*.302,-.298,.408), (side*.218,-.536,.392)]
        for i in range(len(plate)):
            c.strip("Aft shoulder gusset", plate[i], plate[(i+1) % len(plate)], .012, .012, "frame")
        for i in range(8):
            x = side*(.226+i*.010)
            y = -.53+i*.030
            c.screw((x,y,.427), .0035, (-side,0,1))
            c.screw((x,y,.395), .0035, (-side,0,1))
        for dy in (-.446, -.366):
            c.disk("Rear cable roller", (side*.243,dy,.362), .027,.018,"steel",40,(1,0,0))
            c.disk("Cable roller bearing", (side*.231,dy,.362), .011,.011,"black",32,(1,0,0))
            for dz in (-.023,.022):
                c.screw((side*.232,dy+.025,.362+dz), .0038, (-side,0,0))
    for x in (-.065,.059):
        y = .603
        c.tube("Panel cable run", [(x,.605,.183),(x,.611,.120),(x,.591,.071),
                                   (x,.490,.060),(x,.348,.052)], .009,"rubber")
        for z in (.105,.127,.149,.171):
            c.disk("Cable gland", (x,y,z), .013,.013, "frame", 32, (0,0,1))
    c.badge("FuelLine", [(.248,.330,.320),(.248,.210,.320),
                         (.248,.210,.345),(.248,.330,.345)])


def shadow_proxy(c):
    # Coarse continuous surfaces occlude the sun without shadowing every fitting.
    rings = []
    for y in (-.58, -.35, -.10, .15, .41, .615):
        x, _, z = section(y)[0]
        rings.append([(x, y, z), (.90*x, y, .15), (.48*x, y, -.043),
                      (-.48*x, y, -.043), (-.90*x, y, .15), (-x, y, z)])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [(-.29,.19),(.29,.19),(.31,.38),(.23,.52),
                                              (.11,.607),(-.11,.607),(-.23,.52),(-.31,.38)],
                          .607, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [(-.177,.39),(.177,.39),(.156,.642),(-.156,.642)],
                          -.51, .012, "frame", 0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", required=True)
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/bf109-k4/model/bf109-k4_cockpit.glb"))
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    cockpit = Cockpit("bf109-k4", args.atlas)
    tub(cockpit)
    canopy(cockpit)
    panel(cockpit)
    sidewalls(cockpit)
    shadow_proxy(cockpit)
    cockpit.export(args.output)
