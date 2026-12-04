"""Build the separate Tempest V cockpit GLB. See aircraft playbook section 7."""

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
    box, cylinder, cylinder_between, export_glb, image_material, join_cockpit_meshes, join_meshes,
    material, mesh_object, new_collection, reset_scene, tube_from_points,
)
from build_tempest import WINDSCREEN_S, CANOPY_REAR_S, FUSELAGE_TOP, SILL_Z, _y, canopy_profile, canopy_ring
from tempest_dial_atlas import CELL, COLS, SIZE, SLOTS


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
    panel = material("CockpitCrackle", (.026, .027, .025), .66)
    panel_face = material("CockpitPanelFace", (.026, .027, .025), .66)
    blind = material("CockpitBlind", (.014, .015, .014), .72)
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
    gauge_glass = material("CockpitGaugeGlass", (.60, .70, .69), .23, alpha=.065, double_sided=True)
    dial = image_material("CockpitDialAtlas", atlas, roughness=.73)
    live = []

    def mesh(name, verts, faces, mat, smooth=False):
        return mesh_object(name, verts, faces, collection, mat, smooth=smooth)

    def bevel(obj, width, segments=3):
        mod = obj.modifiers.new("Machined edges", "BEVEL")
        mod.width, mod.segments = width, segments
        return obj

    def skin_thickness(obj, thickness):
        mod = obj.modifiers.new("Skin thickness", "SOLIDIFY")
        mod.thickness = thickness
        mod.offset = 0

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
        block(key+" plate", (x,y+.003,z), (width+.005,.004,height+.004), steel, .001)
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
        bevel(disk("Screw", x, y, z, r, .0025, silver, 16), .00055, 2)
        block("Screw slot", (x, y-.0015, z), (1.25*r, .0007, .00065), black, edge=.0002,
              rotation=(0, x*83+z*37, 0))

    def rivet(name, p, normal, radius, mat):
        x, y, z = p
        axis = Vector(normal).normalized()
        u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < .9 else Vector((1, 0, 0))).normalized()
        v = axis.cross(u)
        rings = [(1.0, 0), (1.0, .13), (.83, .35), (.51, .49), (.16, .54)]
        n = 16
        verts = [Vector((x,y,z)) + radius*(h*axis + r*(math.cos(a)*u+math.sin(a)*v))
                 for r,h in rings for a in (math.tau*i/n for i in range(n))]
        mesh(name, verts, [(i*n+j, i*n+(j+1)%n, (i+1)*n+(j+1)%n, (i+1)*n+j)
                          for i in range(len(rings)-1) for j in range(n)]
             + [tuple((len(rings)-1)*n+i for i in range(n))], mat, smooth=True)

    def strip(name, ends, width, height, mat):
        a,b = map(Vector, ends)
        obj = block(name, (a+b)/2, (width,(b-a).length,height), mat, min(width,height)*.23)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b-a).to_track_quat("Y","Z")
        return obj

    # A.P. 2458C-P.N. fig. 1: a low central cluster, a separate upper ledge
    # and a stepped right-hand engine and fuel group.
    arch = [(-.351,.253), (-.209,.253), (-.209,.188), (.196,.188), (.196,.235),
            (.351,.235), (.359,.455), (.307,.533), (.210,.596), (.108,.623),
            (-.066,.621), (-.228,.591), (-.314,.533), (-.354,.455)]
    plate("Instrument bulkhead", arch, .583, .030, panel)
    mesh("Instrument panel face", [(x,.580,z) for x,z in arch],
         [tuple(range(len(arch)))], panel_face)
    blind_outline = [(-.176,.276), (.174,.276), (.178,.459), (.161,.493),
                     (-.163,.493), (-.178,.458)]
    plate("Hawker blind-flying panel", blind_outline, .553, .029, blind)
    plate("Upper service ledge", [(-.178,.498), (.178,.498), (.164,.579), (-.161,.579)],
          .567,.021, blind)
    strip("Instrument shelf edge", [(-.178,.556,.492), (.177,.556,.492)], .013,.013,rail)
    pipe("Padded coaming edge", [(x,.575,z+.006) for x,z in arch[5:]+arch[:1]], .010, black, 3)
    for x,z in ((-.162,.291), (.160,.291), (-.157,.480), (.156,.481)):
        disk("Isolation mount", x, .549, z, .010, .009, rubber)
        screw(x, .543, z, .0045)
    gauges = (
        ("Airspeed", -.113,.436,.045), ("Horizon", 0,.437,.046), ("Climb", .112,.435,.043),
        ("Altitude", -.114,.329,.043), ("Direction", 0,.329,.047), ("Turn", .112,.328,.043),
        ("Rpm", .211,.528,.043), ("Boost", .300,.505,.032),
        ("Coolant", .231,.436,.033), ("OilTemp", .233,.271,.032), ("OilPressure", -.257,.368,.029),
        ("Fuel", .238,.357,.039), ("Brakes", -.198,.255,.030), ("Clock", -.231,.516,.030),
        ("Oxygen", -.296,.367,.032),
    )
    glazing = []
    for name, x, z, r in gauges:
        y = .548 if abs(x) < .15 else .566
        rim("Bezel", x, y, z, r)
        face("Dial", x, y-.003, z, .91*r, SLOTS[name])
        circle = circular(.866*r, y-.010, 48)
        glazing.append(mesh("Gauge cover", circle, [tuple(range(len(circle)))], gauge_glass))
        for dx in (-.74, .74):
            screw(x+dx*r, y-.004, z-.78*r, .0027)
        if name == "Horizon":
            live.append(face("HorizonBall", x, y-.006, z, .70*r))
        elif name == "Direction":
            live.append(face("DirectionCard", x, y-.006, z, .72*r, SLOTS["Compass"]))
            block("Lubber line", (x, y-.009, z+r*.54), (.002, .002, .013), ink, .0005)
        elif name not in {"Oxygen", "Clock"}:
            obj = needle("Needle"+name, x, y-.006, z, .86*r)
            disk("Needle boss", x, y-.008, z, .0045, .003, ink, 12)
            if name in {"OilPressure", "Brakes"}:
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
    for x, z in ((-.317,.262), (-.278,.380), (-.244,.548), (.299,.458), (.315,.259)):
        block("Switch plate", (x, .577, z), (.030, .012, .038), black)
        disk("Panel collar", x, .566, z, .008, .005, steel)
        rod("Toggle", (x, .564, z), (x, .552, z+.010), .0027, silver)
    for x, z in ((-.317,.379), (-.335,.379), (.292,.394), (.278,.266)):
        disk("Lamp socket", x, .574, z, .008, .012, black)
        disk("Lamp lens", x, .566, z, .005, .006, red)
    for x in (-.129, -.065, .064, .123):
        disk("Pushbutton housing", x, .576, .221, .011, .017, silver)
        disk("Pushbutton", x, .563, .221, .008, .015, black)
    for key, x, z, width, height in (
        ("Flaps", -.244,.592,.059,.017), ("Ignition", -.294,.266,.051,.017),
        ("Gear", -.293,.502,.083,.017), ("FuelLamp", .272,.248,.057,.015),
        ("Cooling", .298,.478,.060,.015), ("Starting", -.011,.203,.110,.015),
        ("Trim", -.252,.267,.047,.015),
    ):
        placard(key,x,.579,z,width,height)
    block("Flap selector gate", (-.251,.576,.566), (.044,.012,.033), black)
    disk("Flap lever base", -.251,.565,.566,.008,.014,steel)
    rod("Flap lever", (-.251,.558,.566), (-.260,.548,.581), .004, silver)
    block("Flap handle", (-.260,.546,.581), (.020,.012,.013), black)
    block("Undercarriage indicator housing", (0,.554,.528), (.100,.017,.024), black)
    for x, mat in ((-.031,paint), (0,red), (.031,paint)):
        disk("Undercarriage jewel socket", x,.541,.528,.009,.009,steel)
        disk("Undercarriage jewel", x,.535,.528,.006,.006,mat)
    block("Auxiliary fuel gauge casing", (.304,.573,.418), (.084,.030,.058), rail,.006)
    placard("WingFuel", .304,.556,.418,.078,.050)
    for x in (-.313,-.278):
        pipe("Magneto guard", [(x-.008,.575,.281),(x-.008,.552,.281),
                             (x+.008,.552,.294),(x+.008,.575,.294)], .0018, steel)
        disk("Magneto switch", x,.569,.286,.005,.008,black,20)
        rod("Magneto toggle", (x,.566,.286),(x,.553,.292),.0019,silver)

    # Compass below the panel, tilt the mounting bracket toward the pilot.
    x, y, z = 0, .493, .189
    block("Compass bracket", (0, .551, .173), (.121, .098, .035), rail)
    rim("Compass case", x, y, z, .049)
    live.append(face("CompassCard", x, y-.006, z, .043, SLOTS["Compass"]))
    block("Compass lubber", (0, y-.012, z+.031), (.002, .002, .013), ink, .0005)

    # Transverse channel frames, riveted lap skin and longerons.
    def wall_x(y,z):
        return .406 - .045*((z-.43)/.60)**2 - .079*max(0, -.10-y) - .075*max(0,y-.30)

    block("Lower fuselage skin", (0, -.013, -.120), (.748, 1.75, .025), paint, .011)
    block("Forward footwell bulkhead", (0, .700, .193), (.736, .023, .619), paint, .009)
    for s in (-1, 1):
        ny,nz = 39,23
        verts = [(s*wall_x(y,z),y,z) for y in (-.69+i*1.35/(ny-1) for i in range(ny))
                 for z in (-.13+i*.625/(nz-1) for i in range(nz))]
        faces = [(i*nz+j, i*nz+j+1, (i+1)*nz+j+1, (i+1)*nz+j)
                 for i in range(ny-1) for j in range(nz-1)]
        skin_thickness(mesh("Rolled side skin", verts, faces if s > 0 else [f[::-1] for f in faces],
                            paint, True), .004)
        block("Footboard", (s*.173, .222, -.080), (.193, .827, .025), rail)
        for i in range(8):
            block("Anti-slip tread", (s*.173, .392+i*.022, -.065), (.166, .009, .004), rubber, .001)
        for y in (-.56, -.32, -.08, .155, .39, .595):
            def section(z):
                x = wall_x(y,z)
                return [(s*(x-depth),y+offset,z) for depth,offset in
                        ((.001,-.017),(.007,-.017),(.008,-.007),(.025,-.006),
                         (.029,-.004),(.029,.006),(.023,.011),(.002,.012))]
            chain = [p for i in range(22) for p in section(-.11+i*.027)]
            mesh("Pressed frame channel", chain,
                 [tuple(reversed(f)) if s < 0 else f for i in range(21) for j in range(7)
                  for f in [(i*8+j,(i+1)*8+j,(i+1)*8+j+1,i*8+j+1)]], rail, True)
            for i in range(17):
                z = -.07+i*.030
                rivet("Frame flange rivet", (s*(wall_x(y,z)-.008),y-.012,z), (-s,0,0), .0027,
                      silver if i % 4 == 1 else paint)
        for z in (.055,.164,.275,.388,.448):
            ys = [-.59+i*.0375 for i in range(33)]
            for a,b in zip(ys[::4], ys[4::4]):
                strip("Lapped longitudinal stiffener",
                      [(s*(wall_x(y,z)-.008),y,z) for y in (a,b)], .012,.015,rail)
            for i,y in enumerate(ys):
                rivet("Skin lap rivet", (s*(wall_x(y,z)-.0015),y,z-.015), (-s,0,0), .00225,
                      silver if i % 9 == 0 else paint)
        pipe("Cockpit sill", [(s*.337,-.52,.43), (s*.386,-.19,.45),
                             (s*.392,.31,.45), (s*.355,.54,.47)], .016, rail)
        for i in range(15):
            y = -.20+i*.046
            rod("Sill rivet", (s*.389,y,.498), (s*.389,y,.506), .0033, silver, 8)
        for i in range(4):
            zz = .111+i*.011
            pipe("Clipped loom", [(s*.364,-.53,zz), (s*.367,.19,zz),
                                  (s*.359,.43,zz+.038), (s*.345,.59,zz+.11)],
                 .0035, rubber if i % 2 else brass)
        for y in (-.54,-.27,.015,.25,.415,.55):
            block("Loom saddle", (s*(wall_x(y,.132)-.025),y,.142), (.011,.017,.065), steel)
            for z in (.110,.168):
                rivet("Clip screw", (s*(wall_x(y,z)-.031),y,z), (-s,0,0), .003,silver)
        for i in range(15):
            y = -.07+i*.036
            rivet("Footboard fastener", (s*.249,y,-.066), (0,0,1), .0032, silver)
        rod("Rudder linkage", (s*.178,.25,-.052), (s*.178,.55,-.024), .013, steel)
        block("Pedal tread", (s*.178,.565,-.010), (.145,.026,.057), silver, .007)
        pipe("Pedal stirrup", [(s*.238,.546,-.03),(s*.232,.542,.056),
             (s*.205,.538,.074),(s*.150,.538,.074),(s*.125,.542,.056),(s*.119,.546,-.03)], .009, steel)
        for i in range(7):
            block("Pedal knurl", (s*.178-.057+i*.019,.548,-.009), (.005,.006,.040), rubber, .001)
        for i in range(5):
            disk("Pedal fastener", s*.178+(i-2)*.025,.549,-.025,.003,.006,steel)
    rod("Rudder pedal crossbar", (-.254,.583,-.038), (.254,.583,-.038), .018, steel, 32)
    for s in (-1,1):
        rod("Rudder crossbar clevis", (s*.178,.550,-.024),
            (s*.254,.583,-.038), .012, steel, 20)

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
    block("Port access door pressing", (-.374,-.176,.352), (.016,.348,.179), paint,.008)
    pipe("Crowbar", [(-.350,-.341,.361),(-.350,-.323,.382),(-.350,-.279,.390),
                    (-.350,-.074,.391),(-.346,-.041,.407)], .007, black, 2)
    for y in (-.284,-.085):
        block("Crowbar retaining clip", (-.350,y,.390), (.025,.021,.022),rail,.004)
    rod("Quadrant friction spindle", (-.324,.286,.275),(-.254,.286,.275),.008,steel,28)
    bevel(rod("Knurled quadrant friction knob", (-.267,.286,.275),(-.245,.286,.275),
              .021,black,48),.0025)
    for i in range(32):
        a=i*math.tau/32
        y,z=.286+.019*math.cos(a),.275+.019*math.sin(a)
        rod("Friction knob knurl", (-.266,y,z),(-.246,y,z),.0024,black,10)
    block("Gear control gate", (.344,.387,.255), (.065,.184,.128), black, .015)
    block("Gear gate inset", (.306,.387,.255), (.007,.130,.077), rail)
    rod("Gear lever", (.306,.401,.262), (.268,.447,.321), .007, silver)
    disk("Gear lever knob", .264,.441,.322,.016,.028,black)
    block("Map pocket back", (.360,-.248,.200), (.025,.236,.145), paint, .011)
    block("Map pocket rim", (.344,-.248,.271), (.034,.245,.023), rail, .006)
    block("Oxygen regulator case", (.335,.052,.245), (.060,.112,.119), rail, .010)
    pipe("Oxygen line", [(.312,.08,.28),(.302,.128,.26),(.310,.14,.12),(.325,.04,.05)], .006, brass)
    block("TR radio control box", (.338,-.115,.353), (.086,.126,.112), black,.012)
    block("Radio face", (.291,-.115,.353), (.012,.111,.095), panel,.003)
    for i in range(5):
        y = -.156+i*.020
        rod("Radio preset collar", (.290,y,.364),(.278,y,.364),.0075,steel,16)
        rod("Radio preset", (.278,y,.364),(.270,y,.364),.005,black,16)
    for y in (-.157,-.076):
        lead = pipe("Braided radio lead", [(.287,y,.306),(.307,y,.281),(.318,y+.015,.250),
                                         (.356,y+.045,.223),(.376,y+.14,.200)],.0045,rubber,2)
        saddle = block("Radio lead saddle", (.291,y,.306), (.016,.022,.030), steel, .004)
        join_meshes("Braided radio lead",[lead,saddle],collection)
    rod("Signal pistol port collar", (.331,-.340,.374),(.371,-.340,.374),.034,steel,40)
    rod("Signal pistol port plug", (.326,-.340,.374),(.335,-.340,.374),.025,black,32)
    block("Pump bracket", (.347,.255,.125), (.07,.131,.062), rail,.008)
    rod("Hand pump cylinder", (.331,.193,.139),(.331,.369,.156),.018,steel,36)
    pipe("Hand pump lever", [(.326,.213,.141),(.294,.199,.195),(.282,.143,.230),
                             (.285,.105,.226)],.008,steel,2)
    rod("Pump lever grip", (.282,.095,.225),(.283,.144,.231),.012,black,24)
    for y in (.212,.332):
        pipe("Pump delivery line", [(.345,y,.148),(.369,y,.181),(.372,y-.020,.220),
                                   (.365,y+.10,.249)],.004,brass,2)

    block("Seat pan", (0,-.331,.011), (.365,.347,.061), seat, .027)
    block("Seat back", (0,-.490,.177), (.361,.039,.330), seat, .016,
          (math.radians(9),0,0))
    block("Seat pad", (0,-.331,.054), (.318,.272,.038), pad, .017)
    block("Seat armour", (0,-.551,.302), (.382,.037,.530), rail, .022)
    block("Head pad", (0,-.512,.546), (.169,.081,.099), pad, .022)
    for s in (-1,1):
        block("Seat bucket flange", (s*.181,-.323,.062), (.038,.322,.113), seat, .017)
        anchor = rod("Sutton lower anchor", (s*.127,-.274,.077),
                     (s*.181,-.274,.062), .008, steel, 16)
        pipe("Seat height rail", [(s*.195,-.566,.439),(s*.195,-.551,.099),(s*.195,-.296,-.032)], .013, steel)
        w = s*.095
        path = [(w,-.555,.488), (w,-.455,.443), (w+s*.017,-.451,.199),
                (w+s*.033,-.373,.105), (w+s*.032,-.274,.077)]
        verts = [(xx+off, yy, zz) for xx,yy,zz in path for off in (-.020,.020)]
        strap = mesh("Sutton shoulder strap", verts,
                     [(i,i+1,i+3,i+2) for i in range(0,len(verts)-2,2)], webbing)
        join_meshes("Sutton shoulder strap",[strap,anchor],collection)
        for a,b in zip(path,path[1:]):
            for off in (-.016,.016):
                line = [(a[0]+off+f*(b[0]-a[0]),a[1]+.001+f*(b[1]-a[1]),
                         a[2]+.001+f*(b[2]-a[2])) for f in (0,1)]
                strip("Sutton folded seam", line, .0022,.0023,pad)
                steps = max(1,int(math.dist(a,b)/.007))
                for i in range(steps):
                    f = (i+.5)/steps
                    p = tuple(u+f*(v-u) for u,v in zip(*line))
                    rivet("Harness stitch",p,(0,1,0),.00115,webbing)
        block("Sutton buckle", (w+s*.019,-.443,.197), (.046,.009,.027), steel)
    rod("Control column", (0,.266,-.054), (0,.217,.254), .024, steel, 24)
    block("Column boot", (0,.266,-.045), (.128,.127,.067), rubber, .021)
    block("Column boot flange", (0,.266,-.083), (.170,.150,.018), rail, .004)
    grip_y, grip_z = .204, .319
    pipe("Spade grip casting", [(x,grip_y,z+grip_z) for x,_,z in circular(.069,0)] +
         [(.069,grip_y,grip_z)], .012, black, 2)
    rod("Spade grip web", (0,grip_y,.253), (0,grip_y,.349), .011, rail)
    disk("Spade grip centre", 0, grip_y-.013, .346, .023, .017, black)
    disk("Grip button guard", 0, grip_y-.025, .346, .014, .012, steel)
    disk("Grip button", 0, grip_y-.034, .346, .009, .011, red)
    rod("Brake hand lever", (-.047,grip_y,.295), (.031,grip_y,.316), .006, silver)

    # Gyro Gunsight Mk II: a deeper sight body and a rectangular collimated
    # reflector, the Tempest V's 1944 fit.
    block("Sight deck", (0,.583,.626), (.192,.100,.026), rail, .006)
    rod("Sight mounting pedestal", (0,.567,.630), (0,.531,.656), .030, steel)
    block("Gyro sight body", (0,.492,.636), (.150,.182,.108), black, .016)
    block("Gyro sight body seam", (0,.491,.673), (.154,.183,.010), rail, .004)
    block("Gyro sight range drum", (.061,.492,.636), (.028,.052,.052), steel, .006,
          rotation=(0, 0, math.radians(90)))
    placard("Sight", 0,.398,.638,.080,.030)
    cylinder("Gyro projector barrel", (0,.452,.700), .030,.025,collection,black,vertices=36)
    cylinder("Gyro projector lens", (0,.452,.714), .024,.005,collection,glass,vertices=36)
    for x in (-.060,.060):
        rod("Gyro reflector bracket", (x,.410,.672), (x,.430,.770), .0060, steel)
        disk("Gyro reflector adjustment", x,.398,.690,.012,.015,black)
    for i in range(24):
        a = i*math.tau/24
        x, y = .030*math.cos(a), .452+.030*math.sin(a)
        rod("Gyro focus knurl", (x,y,.695),(x,y,.710),.0014,black,8)
    def pane(name, corners):
        obj = mesh(name, corners, [(0,1,2,3)], glass)
        uv = obj.data.uv_layers.new().data
        for i, coord in enumerate(((0,0),(1,0),(1,1),(0,1))):
            uv[i].uv = coord
        live.append(obj)
        return obj

    sight = [(-.066,.402,.683),(.066,.402,.683),(.066,.438,.791),(-.066,.438,.791)]
    pane("ReflectorPane", sight)
    for i in (0,1):
        strip("Gyro reflector side clip", [sight[i], sight[3-i]], .007,.010,black)
    block("Gyro lower shade", (0,.403,.689), (.141,.027,.014), black, .004)
    front, bow, rear = _y(WINDSCREEN_S), _y(WINDSCREEN_S+.28), _y(CANOPY_REAR_S)
    def section_at(y):
        base = min(FUSELAGE_TOP(y),SILL_Z+.02)-.03
        return canopy_ring(y,*canopy_profile(y),base,count=97)

    def ring_point(y, x):
        return min(section_at(y),key=lambda p: abs(p[0]-x))

    corners = [ring_point(front,-.154),ring_point(front,.154),
               ring_point(bow,.113),ring_point(bow,-.113)]
    pane("ArmourPane", corners)
    offset = Vector((0,.004,.005))
    inner = [Vector(v) - offset for v in corners]
    armour_edge = material("CockpitArmourEdge", (.072,.17,.13),.18,alpha=.39,double_sided=True)
    mesh("Armour polished edges", [*corners,*inner],
         [(i,(i+1)%4,(i+1)%4+4,i+4) for i in range(4)], armour_edge)
    for i in range(4):
        strip("Windscreen armour extrusion", [inner[i],inner[(i+1)%4]], .009,.010,black)
        strip("Windscreen sealing strip", [corners[i],corners[(i+1)%4]], .006,.006,rubber)
        a, b = corners[i], corners[(i+1) % 4]
        for f in (.13,.36,.64,.87):
            x, y, z = (p+f*(q-p) for p,q in zip(a,b))
            screw(x,y-.007,z,.0026)
    for x in (-.150,.150):
        for s in (-1,1):
            rod("Armour mount bolt", (x,front-.010,.654+s*.008),
                (x,front-.022,.654+s*.008),.0042,silver,10)
    rod("Mirror mounting stem", (0,bow-.009,.846),(0,bow-.017,.877),.008,steel,28)
    block("Mirror casting", (0,bow-.017,.878), (.115,.029,.048),black,.015)
    reflector_metal = material("CockpitMirror", (.35,.39,.39),.11,.94)
    block("Mirror silvered face", (0,bow-.034,.879), (.102,.010,.036),reflector_metal,.011)

    def skin(name, rings):
        n = len(rings[0])
        return mesh(name, [v for ring in rings for v in ring],
                    [(i*n+j,i*n+j+1,(i+1)*n+j+1,(i+1)*n+j)
                     for i in range(len(rings)-1) for j in range(n-1)],glass,True)

    ys = [rear+i/64*(bow-rear) for i in range(65)]
    rings = [canopy_ring(y, *canopy_profile(y), base=min(FUSELAGE_TOP(y), SILL_Z+.02)-.03, count=97)
             for y in ys]
    live.append(skin("HoodPane", rings))
    for section in (rings[0], rings[-1]):
        pipe("Hood slim alloy bow", section,.009,black,3)
        for i in range(3,len(section)-3,7):
            x,y,z=section[i]
            rivet("Hood bow fastening",(x,y-.008,z),(0,-1,0),.0025,silver)

    quarters = []
    for s in (-1,1):
        top = Vector(corners[2 if s > 0 else 3])
        foot = Vector(corners[1 if s > 0 else 0])
        ribs = []
        for k in range(17):
            t = k/16
            y = foot.y + (top.y-foot.y)*t
            width, crown = canopy_profile(y)
            base = min(FUSELAGE_TOP(y),SILL_Z+.02)-.03
            edge_x = foot.x + (top.x-foot.x)*t
            shoulder = math.acos(min(1.0,(abs(edge_x)/width)**(2.1/2.0)))
            start = shoulder if s > 0 else math.pi-shoulder
            end = 0.0 if s > 0 else math.pi
            power = 2.0/2.1
            ribs.append([
                Vector((
                    width*math.copysign(abs(math.cos(start+(end-start)*i/32))**power,
                                        math.cos(start+(end-start)*i/32)),
                    y,
                    base+(crown-base)*abs(math.sin(start+(end-start)*i/32))**power,
                ))
                for i in range(33)
            ])
        quarters.append(skin("Perspex quarter",ribs))
        pipe("Windscreen quarter sill", [row[-1] for row in ribs], .008,black,3)
        pipe("Windscreen quarter shoulder", [row[0] for row in ribs], .005,black,3)
        track = [ring[0 if s > 0 else -1] for ring in rings]
        pipe("Canopy slide track", track, .010,black,3)
        base = [row[-1] for row in ribs]
        wall_top = [(s*wall_x(p.y,.486), min(p.y,.66), .486) for p in base]
        skin_thickness(mesh("Windscreen sill fairing", [*base, *wall_top],
                            [(i, i+1, len(base)+i+1, len(base)+i)
                             for i in range(len(base)-1)], rail, True), .004)
    live.append(join_cockpit_meshes("QuarterPanes", quarters, collection))
    live.append(join_cockpit_meshes("GaugeGlazing", glazing, collection))

    shadow = [plate("Panel shadow", arch, .584, .015, panel),
              box("Armour shadow", (0,-.55,.31), (.38,.03,.49), collection, rail)]
    shadow.append(mesh("Tub shadow", [(s*wall_x(y,z), y, z)
                                      for y in (-.57,.14,.56) for s,z in
                                      ((-1,.53),(-1,.11),(1,.11),(1,.53))],
                       [(i+j,i+j+1,i+j+5,i+j+4) for i in (0,4) for j in range(3)], rail))
    shadow.append(pipe("Windscreen bow shadow", rings[-1][::8], .010,black,0))
    live.append(join_cockpit_meshes("CabinShadow", shadow, collection))

    # Bake edge geometry before batching; preserve each moving part's pivot.
    for obj in list(collection.objects):
        bpy.context.view_layer.objects.active = obj
        for mod in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
    static = [obj for obj in collection.objects if obj not in live]
    structure = join_cockpit_meshes("CockpitStructure", static, collection)
    bake_contact_ao(structure)
    for obj in collection.objects:
        obj.data.calc_loop_triangles()
    print(f"Cockpit geometry: {sum(len(obj.data.loop_triangles) for obj in collection.objects):,} triangles")
    output.parent.mkdir(parents=True, exist_ok=True)
    export_glb(str(output), list(collection.objects))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", required=True)
    parser.add_argument("--output", type=Path, default=Path(
        "game/assets/aircraft/tempest-v/model/tempest-v_cockpit.glb"))
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    build(args.atlas, args.output)
