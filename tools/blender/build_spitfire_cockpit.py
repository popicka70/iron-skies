"""Build the separate LF IX cockpit GLB. See aircraft playbook section 7."""

import argparse
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import (
    box, cylinder, cylinder_between, export_glb, image_material, join_meshes,
    material, mesh_object, new_collection, reset_scene, tube_from_points,
)
from build_spitfire import HOOD_REAR_S, WINDSCREEN_S, _y, canopy_profile, canopy_ring, FUSELAGE_TOP
from spitfire_dial_atlas import CELL, COLS, SIZE, SLOTS


def bake_contact_ao(obj):
    """Pack short-range hemisphere visibility in UV2.x, independent of atlas UVs."""
    data = obj.data
    data.calc_loop_triangles()
    bvh = BVHTree.FromPolygons([v.co for v in data.vertices],
                               [t.vertices for t in data.loop_triangles], all_triangles=True)
    samples = []
    for i in range(12):
        z = math.sqrt((i+.5)/12)
        r = math.sqrt(1-z*z)
        phi = i * 2.39996323
        samples.append((r*math.cos(phi), r*math.sin(phi), z))
    values = []
    for v in data.vertices:
        normal = v.normal
        if normal.length_squared < 1e-8:
            values.append(1)
            continue
        tangent = normal.cross(Vector((0, 0, 1) if abs(normal.z) < .8 else (0, 1, 0))).normalized()
        bitangent = normal.cross(tangent)
        origin = v.co + normal*.0015
        obscured = 0.0
        for x, y, z in samples:
            _, _, _, distance = bvh.ray_cast(origin, x*tangent+y*bitangent+z*normal, .105)
            if distance is not None:
                obscured += 1-distance/.105
        values.append(1-.55*obscured/len(samples))
    uv = data.uv_layers.new(name="ContactAO", do_init=False).data
    for loop in data.loops:
        uv[loop.index].uv = (values[loop.vertex_index], .5)


def build(atlas: str, output: Path):
    reset_scene()
    collection = new_collection("HeroCockpit")
    panel = material("CockpitCrackle", (.039, .046, .039), .66)
    paint = material("CockpitPaint", (.144, .182, .095), .56, .12)
    rail = material("CockpitFrame", (.101, .132, .080), .47, .28)
    black = material("CockpitBakelite", (.035, .028, .022), .47)
    steel = material("CockpitSteel", (.30, .32, .29), .36, .70)
    silver = material("CockpitFasteners", (.24, .25, .22), .45, .55)
    brass = material("CockpitBrass", (.31, .19, .070), .45, .64)
    red = material("CockpitRed", (.32, .029, .016), .47)
    seat = material("CockpitResin", (.155, .065, .035), .51)
    pad = material("CockpitLeather", (.060, .048, .034), .86)
    webbing = material("CockpitWebbing", (.32, .26, .135), .91, double_sided=True)
    rubber = material("CockpitRubber", (.034, .036, .029), .83)
    ink = material("CockpitNeedle", (.76, .71, .54), .61)
    buff = material("CockpitBall", (.72, .63, .42), .47)
    glass = material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True)
    dial = image_material("CockpitDialAtlas", atlas, roughness=.73)
    live = []

    def mesh(name, verts, faces, mat, smooth=False):
        return mesh_object(name, verts, faces, collection, mat, smooth=smooth)

    def bevel(obj, width, segments=2):
        mod = obj.modifiers.new("Machined edges", "BEVEL")
        mod.width, mod.segments = width, segments
        return obj

    def block(name, pos, size, mat, edge=.003, rotation=(0, 0, 0)):
        return bevel(box(name, pos, size, collection, mat, rotation), edge)

    def pipe(name, points, radius, mat, resolution=1):
        return tube_from_points(name, points, radius, collection, mat, resolution)

    def rod(name, a, b, radius, mat, sides=12):
        return cylinder_between(name, a, b, radius, collection, mat, vertices=sides)

    def disk(name, x, y, z, r, depth, mat, n=24):
        return cylinder(name, (x, y, z), r, depth, collection, mat, axis=(0, 1, 0), vertices=n)

    def plate(name, xz, y, thickness, mat):
        n = len(xz)
        obj = mesh(name, [(x, y + off, z) for off in (0, thickness) for x, z in xz],
                   [tuple(range(n)), tuple(range(2*n-1, n-1, -1))] +
                   [(i, n+i, n+(i+1) % n, (i+1) % n) for i in range(n)], mat)
        return bevel(obj, .003)

    def circular(r, y, n=48):
        return [(r*math.cos(math.tau*i/n), y, r*math.sin(math.tau*i/n)) for i in range(n)]

    def atlas_uv(slot, u, v):
        tile = CELL - 4
        return (((slot % COLS) * CELL + 2 + tile*u) / SIZE,
                1 - ((slot // COLS) * CELL + 2 + tile*(1-v)) / SIZE)

    def rim(name, x, y, z, r):
        profile = [(1.07, .010), (1.07, -.003), (1.026, -.009), (1, -.011),
                   (.89, -.008), (.86, .002)]
        n = 48
        verts = [(x+vx, yy, z+vz) for rr, off in profile for vx, yy, vz in circular(rr*r, y+off, n)]
        obj = mesh(name, verts,
             [(i*n+j, i*n+(j+1) % n, (i+1)*n+(j+1) % n, (i+1)*n+j)
              for i in range(len(profile)-1) for j in range(n)], black, smooth=True)
        obj.data.materials.append(steel)
        for poly in list(obj.data.polygons)[2*n:3*n]:
            poly.material_index = 1

    def face(name, x, y, z, r, slot=None):
        verts = circular(r, 0)
        obj = mesh(name, verts, [tuple(range(len(verts)))], dial if slot is not None else panel)
        obj.location = x, y, z
        uv = obj.data.uv_layers.new().data
        for loop in obj.data.loops:
            vx, _, vz = verts[loop.vertex_index]
            u, v = .5 + .5*vx/r, .5 + .5*vz/r
            uv[loop.index].uv = (u, v) if slot is None else atlas_uv(slot, u, v)
        return obj

    def placard(key, x, y, z, width, height):
        block(key+" plate", (x,y+.002,z), (width+.005,.004,height+.004), steel, .001)
        obj = mesh(key, [(x-width/2,y,z-height/2), (x+width/2,y,z-height/2),
                         (x+width/2,y,z+height/2), (x-width/2,y,z+height/2)], [(0,1,2,3)], dial)
        uv = obj.data.uv_layers.new().data
        for i, (u, v) in enumerate(((0,0),(1,0),(1,1),(0,1))):
            uv[i].uv = atlas_uv(SLOTS[key], u, v)

    def needle(name, x, y, z, r, wide=.002):
        outline = [(-wide, -.21*r), (wide, -.21*r), (wide, .54*r), (0, .90*r), (-wide, .54*r)]
        obj = mesh(name, [(a, 0, b) for a, b in outline], [tuple(range(len(outline)))], ink)
        obj.location = x, y, z
        live.append(obj)
        return obj

    def screw(x, y, z, r=.0038):
        disk("Screw", x, y, z, r, .0025, silver, 10)
        block("Screw slot", (x, y-.0015, z), (1.25*r, .0007, .00065), black, edge=.0002,
              rotation=(0, x*83+z*37, 0))

    # AP 1565 Part V fig. 1: the six instruments sit on their own shock-mounted plate.
    arch = [(-.397, .197), (.397, .197), (.390, .381), (.345, .502), (.282, .559),
            (.193, .596), (.100, .611), (0, .614), (-.100, .611), (-.193, .596),
            (-.282, .559), (-.345, .502), (-.390, .381)]
    plate("Instrument bulkhead", arch, .583, .030, panel)
    plate("Blind flying panel", [(-.191, .246), (.191, .246), (.196, .498), (-.196, .498)],
          .565, .018, panel)
    pipe("Rolled coaming", [(x, .578, z+.006) for x, z in arch[2:]+arch[:1]], .010, rail)
    for x in (-.175, .175):
        for z in (.260, .486):
            disk("Isolation mount", x, .558, z, .011, .009, rubber)
            screw(x, .552, z, .005)
    gauges = (
        ("Airspeed", -.123, .431, .049), ("Horizon", 0, .431, .049), ("Climb", .123, .431, .049),
        ("Altitude", -.123, .308, .047), ("Direction", 0, .308, .041), ("Turn", .123, .308, .047),
        ("Rpm", .257, .482, .048), ("Boost", .317, .397, .035),
        ("Coolant", .317, .307, .032), ("OilTemp", .238, .307, .032),
        ("Fuel", .300, .233, .032), ("OilPressure", .217, .220, .026),
        ("FuelPressure", .265, .362, .022), ("Brakes", -.297, .243, .034),
        ("Oxygen", -.305, .426, .039),
    )
    for name, x, z, r in gauges:
        y = .558 if abs(x) < .20 else .576
        rim("Bezel", x, y, z, r)
        face("Dial", x, y-.003, z, .91*r, SLOTS[name])
        for dx in (-.74, .74):
            screw(x+dx*r, y-.004, z-.78*r, .0027)
        if name == "Horizon":
            live.append(face("HorizonBall", x, y-.006, z, .70*r))
        elif name == "Direction":
            live.append(face("DirectionCard", x, y-.006, z, .72*r, SLOTS["Compass"]))
            block("Lubber line", (x, y-.009, z+r*.54), (.002, .002, .013), ink, .0005)
        elif name != "Oxygen":
            obj = needle("Needle"+name, x, y-.006, z, .86*r)
            disk("Needle boss", x, y-.008, z, .0045, .003, ink, 12)
            if name in {"OilPressure", "FuelPressure", "Brakes"}:
                obj.rotation_euler.y = math.radians(-135)
                live.remove(obj)
            if name == "Brakes":
                for j, offset in enumerate((-.008, .008)):
                    parked = needle(f"BrakeParked{j}", x+offset, y-.007, z-.004, .40*r, .0011)
                    parked.rotation_euler.y = math.radians(-95 - 22*j)
                    live.remove(parked)
            if name == "Altitude":
                needle("NeedleAltitudeThousands", x, y-.009, z, .57*r, .003)
            if name == "Turn":
                ball = disk("SlipBall", x, y-.007, z-.36*r, .0038, .004, buff, 16)
                live.append(ball)

    # Controls, identification plates and warning lamps surrounding the six-pack.
    for x, z in ((-.341, .311), (-.255, .365), (-.230, .484), (.240, .397), (.347, .234)):
        block("Switch plate", (x, .577, z), (.030, .012, .038), black)
        disk("Panel collar", x, .566, z, .008, .005, steel)
        rod("Toggle", (x, .564, z), (x, .552, z+.010), .0027, silver)
    for x, z in ((-.248, .335), (-.275, .335), (.270, .421), (.345, .272)):
        disk("Lamp socket", x, .574, z, .008, .012, black)
        disk("Lamp lens", x, .566, z, .005, .006, red)
    for x in (-.129, -.065, .064, .123):
        disk("Pushbutton housing", x, .576, .221, .011, .017, silver)
        disk("Pushbutton", x, .563, .221, .008, .015, black)
    for key, x, z, width, height in (
        ("Flaps", -.257,.514,.064,.021), ("Ignition", -.305,.318,.053,.019),
        ("Gear", -.310,.367,.074,.022), ("FuelLamp", .341,.250,.058,.018),
        ("Cooling", .254,.422,.056,.018), ("Starting", -.096,.206,.110,.015),
        ("Trim", -.242,.252,.047,.015), ("Quadrant", -.308,.464,.080,.018),
    ):
        placard(key,x,.579,z,width,height)
    block("Flap selector gate", (-.245,.576,.478), (.044,.012,.033), black)
    disk("Flap lever base", -.245,.565,.480,.008,.014,steel)
    rod("Flap lever", (-.245,.558,.478), (-.256,.548,.498), .004, silver)
    block("Flap handle", (-.257,.546,.499), (.020,.012,.013), black)
    block("Undercarriage indicator housing", (-.304,.574,.345), (.066,.013,.024), black)
    for dx, mat in ((-.015, red), (.015, paint)):
        disk("Undercarriage jewel socket", -.304+dx,.564,.345,.007,.008,steel)
        disk("Undercarriage jewel", -.304+dx,.558,.345,.0045,.006,mat)

    # Compass below the panel, tilt the mounting bracket toward the pilot.
    x, y, z = 0, .493, .189
    block("Compass bracket", (0, .536, .193), (.121, .100, .035), rail)
    rim("Compass case", x, y, z, .049)
    live.append(face("CompassCard", x, y-.006, z, .043, SLOTS["Compass"]))
    block("Compass lubber", (0, y-.012, z+.031), (.002, .002, .013), ink, .0005)

    # Pressed skins, footboards and side-frame members, not a closed tub.
    for s in (-1, 1):
        mesh("Side skin", [(s*a, b, c) for a, b, c in ((.35,-.67,-.10),(.36,.63,-.10),
             (.393,.67,.40),(.332,-.55,.47),(.392,-.15,.49),(.402,.35,.49))],
             [(0,1,2,5,4,3) if s < 0 else (3,4,5,2,1,0)], paint)
        block("Footboard", (s*.173, .222, -.080), (.193, .827, .025), rail)
        for i in range(8):
            block("Anti-slip tread", (s*.173, .392+i*.022, -.065), (.166, .009, .004), rubber, .001)
        for y in (-.54, -.28, .04, .35, .59):
            pipe("Formed frame", [(s*.337, y, -.12), (s*.363, y, .013),
                                 (s*.383, y, .23), (s*.390, y, .437)], .013, rail)
            for z in (.06, .16, .26, .37):
                rod("Frame fastener", (s*.368,y,z), (s*.357,y,z), .004, silver, 8)
        for z in (.05, .25, .425):
            pipe("Longeron", [(s*.33,-.60,z), (s*.382,-.20,z), (s*.39,.56,z)], .012, paint)
        pipe("Cockpit sill", [(s*.337,-.52,.47), (s*.386,-.19,.490),
                             (s*.392,.31,.492), (s*.355,.54,.508)], .016, rail)
        for i in range(15):
            y = -.20+i*.046
            rod("Sill rivet", (s*.389,y,.498), (s*.389,y,.506), .0033, silver, 8)
        for i in range(4):
            zz = .111+i*.011
            pipe("Clipped loom", [(s*.364,-.53,zz), (s*.367,.19,zz),
                                  (s*.359,.43,zz+.038), (s*.345,.59,zz+.11)],
                 .0035, rubber if i % 2 else brass)
        rod("Rudder linkage", (s*.178,.25,-.052), (s*.178,.55,-.024), .013, steel)
        block("Pedal tread", (s*.178,.565,-.010), (.145,.026,.057), silver, .007)
        pipe("Pedal stirrup", [(s*.238,.546,-.03),(s*.232,.542,.056),
             (s*.205,.538,.074),(s*.150,.538,.074),(s*.125,.542,.056),(s*.119,.546,-.03)], .009, steel)
        for i in range(7):
            block("Pedal knurl", (s*.178-.057+i*.019,.548,-.009), (.005,.006,.040), rubber, .001)

    # Port throttle/propeller quadrant and trim wheels; starboard gear gate and map case.
    for idx, x in enumerate((-.334, -.310, -.286)):
        y, z = .289, .288
        outline = [(y+.100*math.cos(a), z+.088*math.sin(a))
                   for a in (math.pi*i/20 for i in range(21))] + [(y-.100,z-.029),(y+.100,z-.029)]
        obj = mesh("Throttle quadrant cheek", [(x, yy, zz) for yy,zz in outline],
                   [tuple(range(len(outline)))], rail)
        mod = obj.modifiers.new("Plate thickness", "SOLIDIFY")
        mod.thickness = .004
        y_tip = .336-idx*.037
        rod("Engine control lever", (x,y,z), (x,y_tip,.411-idx*.014), .006, steel)
        block("Engine control grip", (x,y_tip,.414-idx*.014), (.021,.045,.024),
              black if idx == 0 else (red if idx == 2 else silver), .007)
    for y, z, r in ((.083,.251,.064), (-.071,.212,.037)):
        x = -.337
        pipe("Trim wheel", [(x, y+a, z+b) for a,_,b in circular(r, 0)]+[(x,y+r,z)], .008, black)
        rod("Trim axle", (x-.028,y,z), (x+.014,y,z), .016, rail)
        for i in range(4):
            a = math.tau*i/4
            rod("Trim wheel spoke", (x,y,z), (x,y+r*math.cos(a),z+r*math.sin(a)), .0047, steel)
        for i in range(24):
            a = math.tau*i/24
            rod("Trim wheel serration", (x-.007,y+r*math.cos(a),z+r*math.sin(a)),
                (x+.008,y+r*math.cos(a),z+r*math.sin(a)), .003, black, 8)
    block("Door latch housing", (-.373,-.171,.416), (.028,.172,.037), paint)
    rod("Door release handle", (-.353,-.231,.420), (-.351,-.089,.432), .010, steel)
    block("Gear control gate", (.344,.387,.255), (.065,.184,.128), black, .015)
    block("Gear gate inset", (.306,.387,.255), (.007,.130,.077), rail)
    rod("Gear lever", (.306,.401,.262), (.268,.447,.321), .007, silver)
    disk("Gear lever knob", .264,.441,.322,.016,.028,black)
    block("Map pocket back", (.360,-.248,.200), (.025,.236,.145), paint, .011)
    block("Map pocket rim", (.344,-.248,.271), (.034,.245,.023), rail, .006)
    block("Oxygen regulator case", (.335,.052,.245), (.060,.112,.119), rail, .010)
    pipe("Oxygen line", [(.312,.08,.28),(.302,.128,.26),(.310,.14,.12),(.325,.04,.05)], .006, brass)

    block("Seat pan", (0,-.331,.011), (.365,.347,.061), seat, .027)
    block("Seat back", (0,-.490,.177), (.361,.039,.330), seat, .016,
          (math.radians(9),0,0))
    block("Seat pad", (0,-.331,.054), (.318,.272,.038), pad, .017)
    block("Seat armour", (0,-.551,.302), (.382,.037,.530), rail, .022)
    block("Head pad", (0,-.512,.546), (.169,.081,.099), pad, .022)
    for s in (-1,1):
        block("Seat bucket flange", (s*.181,-.323,.062), (.038,.322,.113), seat, .017)
        pipe("Seat height rail", [(s*.195,-.566,.439),(s*.195,-.551,.099),(s*.195,-.296,-.032)], .013, steel)
        w = s*.095
        path = [(w,-.555,.488), (w,-.455,.443), (w+s*.017,-.451,.199),
                (w+s*.033,-.373,.105), (w+s*.032,-.274,.077)]
        verts = [(xx+off, yy, zz) for xx,yy,zz in path for off in (-.020,.020)]
        mesh("Sutton shoulder strap", verts,
             [(i,i+1,i+3,i+2) for i in range(0,len(verts)-2,2)], webbing)
        block("Sutton buckle", (w+s*.019,-.443,.197), (.046,.009,.027), steel)
    rod("Control column", (0,.266,-.054), (0,.217,.254), .024, steel, 24)
    block("Column boot", (0,.266,-.045), (.128,.127,.067), rubber, .021)
    grip_y, grip_z = .204, .319
    pipe("Spade grip casting", [(x,grip_y,z+grip_z) for x,_,z in circular(.069,0)] +
         [(.069,grip_y,grip_z)], .012, black, 2)
    rod("Spade grip web", (0,grip_y,.253), (0,grip_y,.349), .011, rail)
    disk("Spade grip centre", 0, grip_y-.013, .346, .023, .017, black)
    disk("Grip button guard", 0, grip_y-.025, .346, .014, .012, steel)
    disk("Grip button", 0, grip_y-.034, .346, .009, .011, red)
    rod("Brake hand lever", (-.047,grip_y-.022,.295), (.031,grip_y-.031,.316), .006, silver)

    # Mk II reflector housing, with a separate optical aperture and armoured windscreen.
    block("Sight deck", (0,.583,.626), (.168,.085,.026), rail, .006)
    rod("Sight mounting pedestal", (0,.567,.630), (0,.531,.656), .026, steel)
    block("Reflector casting", (0,.504,.654), (.109,.136,.060), black, .014)
    block("Reflector casting seam", (0,.503,.673), (.113,.137,.010), rail, .004)
    placard("Sight", 0,.435,.650,.065,.028)
    cylinder("Projector lens barrel", (0,.471,.691), .034,.022,collection,black,vertices=40)
    cylinder("Projector lens", (0,.471,.704), .027,.005,collection,glass,vertices=40)
    for x in (-.052,.052):
        rod("Reflector bracket", (x,.517,.670), (x,.529,.760), .0055, steel)
        disk("Reflector adjustment", x,.507,.690,.011,.014,black)
        rod("Sight rib", (x,.488,.650), (x,.514,.659), .0045, steel)
    for i in range(24):
        a = i*math.tau/24
        x, y = .034*math.cos(a), .471+.034*math.sin(a)
        rod("Sight focus knurl", (x,y,.686),(x,y,.700),.0014,black,8)

    def pane(name, corners):
        obj = mesh(name, corners, [(0,1,2,3)], glass)
        uv = obj.data.uv_layers.new().data
        for i, coord in enumerate(((0,0),(1,0),(1,1),(0,1))):
            uv[i].uv = coord
        live.append(obj)
        return obj

    pane("ReflectorPane", [(-.054,.459,.694),(.054,.459,.694),(.054,.536,.762),(-.054,.536,.762)])
    corners = [(-.176,.699,.616),(.176,.699,.616),(.130,.379,.849),(-.130,.379,.849)]
    pane("ArmourPane", corners)
    for i in range(4):
        rod("Armour glazing channel", corners[i], corners[(i+1) % 4], .007, rail, 16)
        a, b = corners[i], corners[(i+1) % 4]
        for f in (.13,.36,.64,.87):
            x, y, z = (p+f*(q-p) for p,q in zip(a,b))
            screw(x,y-.007,z,.0026)
    for x in (-.150,.150):
        for s in (-1,1):
            rod("Armour mount bolt", (x,.682,.629+s*.008),(x,.669,.629+s*.008),.0042,silver,10)
    ys = [_y(HOOD_REAR_S)+(i/32)*(_y(WINDSCREEN_S)-_y(HOOD_REAR_S)) for i in range(33)]
    rings = [canopy_ring(y, *canopy_profile(y), base=FUSELAGE_TOP(y)-.03, count=25) for y in ys]
    live.append(mesh("HoodPane", [v for ring in rings for v in ring],
                     [(i*25+j,i*25+j+1,(i+1)*25+j+1,(i+1)*25+j)
                      for i in range(len(rings)-1) for j in range(24)], glass, smooth=True))

    # Bake edge geometry before batching; preserve each moving part's pivot.
    for obj in list(collection.objects):
        bpy.context.view_layer.objects.active = obj
        for mod in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
    static = [obj for obj in collection.objects if obj not in live]
    structure = join_meshes("CockpitStructure", static, collection)
    bake_contact_ao(structure)
    output.parent.mkdir(parents=True, exist_ok=True)
    export_glb(str(output), list(collection.objects))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", required=True)
    parser.add_argument("--output", type=Path, default=Path(
        "game/assets/aircraft/spitfire-mk9/model/spitfire-mk9_cockpit.glb"))
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    build(args.atlas, args.output)
