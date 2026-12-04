"""The abbey, rock and walled village; see docs/art/landmark-references.md."""

import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet, pinnacle
from landmark_mesh import export, material
from masonry import figure, panel, pediment, section


SIZE = (64.236, 42.003)  # Fit frame of the abbey church, not the entire island.
GRADE = (-163, -126)
GRADE_MSL = .16
CHURCH = 78.60


def build(m, lod):
    granite = material("Mont granite ashlar", (.235, .204, .169), .94)
    trim = material("Pale granite dressings", (.322, .272, .217), .92)
    substructure = material("Dark footings and ramparts", (.168, .143, .116), .97)
    slate = material("Normandy blue-grey slate", (.052, .063, .073), .86)
    tile = material("Mottled reddish clay tile", (.175, .080, .050), .94)
    plaster = material("Limewashed village plaster", (.385, .328, .245), .94)
    lead = material("Weathered lead of the Petitgrand spire", (.082, .092, .086), .77, .23)
    gilding = material("Weathered gilded Saint Michael", (.526, .372, .130), .62, .55)
    recess = material("Darkened architectural recesses", (.048, .052, .043), .79,
                      double_sided=True)
    glass = material("Dark stained glazing", (.057, .078, .090), .38, .08,
                     double_sided=True)
    rocks = [material(f"Granite exposure {i}", color, .98) for i, color in enumerate(
        ((.107, .095, .081), (.119, .108, .094), (.134, .119, .102),
         (.154, .139, .120), (.124, .113, .102)))]
    foliage = [material("Woodland shadow", (.029, .042, .022), .99),
               material("Woodland crown", (.050, .070, .030), .98)]

    def gabled(a, b, y, w, low, high, roof=slate, *, rolls=False):
        def end(x):
            return [(x, y-w/2, low), (x, y+w/2, low), (x, y, high)]

        m.prism(end(a), end(b), roof)
        if rolls:
            m.beam((a, y, high), (b, y, high), .23, lead)
            if lod < 2:
                for x in range(math.ceil(a+1), math.floor(b), (2, 5)[lod]):
                    for s in (-1, 1):
                        m.beam((x, y+s*w/2, low+.08), (x, y, high+.08), .09, lead)

    def wall(x, y, z, w, d, h, stone=granite):
        m.block(x, y, z, w, d, h, stone)
        m.block(x, y, z+h-.62, w+.40, d+.40, .52, trim)

    def arched(f, w, h, *, gothic=False, glazing=glass):
        if gothic:
            lancet(m, f, w, h, glazing, trim, lod, lights=2)
        else:
            panel(m, f, w, 0, h, glazing, trim, lod)

    # A narrow, jointed summit with steep shoulders and a buried tidal skirt.
    rings = []
    n = (64, 40, 24)[lod]
    profile = ((1.08, -3.1), (.98, 9.5), (.88, 23), (.72, 39),
               (.57, 55), (.45, 70), (.34, 79), (.23, 85), (.09, 91.5))

    def shore(t):
        return 1+.08*math.cos(3*t-.2)+.052*math.sin(5*t+.9)

    for j, (r, z) in enumerate(profile):
        ring = []
        for i in range(n):
            t = math.tau*(i+.22*(j%2))/n
            grain = 1+.058*math.sin(11*t+j*.68)+.037*math.cos(17*t-j*.54)
            rr = r*shore(t)*grain
            x, y = 135*rr*math.cos(t), 128*rr*math.sin(t)
            wobble = 0 if j == 0 else r*(3.3*math.sin(6*t+.9*j)+2.4*math.cos(11*t-j))
            # The nave occupies a cut platform; the higher natural core is inside
            # the abbey fabric, not a second peak showing through the nave.
            if j >= 6 and abs(y) > 8:
                wobble -= (z-77)*min(1, (abs(y)-8)/11)
            ring.append((x, y, z+wobble))
        rings.append(ring)
    start = len(m.verts)
    m.verts.extend(point for ring in rings for point in ring)
    for j in range(len(rings)-1):
        for i in range(n):
            k = (i+1)%n
            t = math.tau*i/n
            shade = (j*7+(i*24)//n+int(8*math.sin(7*t)))%len(rocks)
            a,b,c,d = j*n+i,j*n+k,(j+1)*n+k,(j+1)*n+i
            m.add_faces(start, [(a,b,c),(a,c,d)] if (i+j)%2 else [(a,b,d),(b,c,d)],
                        rocks[shade])
    m.add(rings[-1], [tuple(range(n))], rocks[0])

    def ground(x, y):
        t = math.atan2(y/128, x/135)
        r = math.hypot(x/135, y/128)/shore(t)
        for (r1, z1), (r2, z2) in zip(profile, profile[1:]):
            if r >= r2:
                return z1+(z2-z1)*min(1, (r1-r)/(r1-r2))
        return CHURCH

    def curtain(path, width, height):
        for a, b in zip(path, path[1:]):
            za, zb = ground(*a)+height, ground(*b)+height
            dx, dy = b[0]-a[0], b[1]-a[1]
            length = math.hypot(dx, dy)
            u, v = -dy*width/(2*length), dx*width/(2*length)
            cap = [(a[0]+u, a[1]+v, za), (a[0]-u, a[1]-v, za),
                   (b[0]-u, b[1]-v, zb), (b[0]+u, b[1]+v, zb)]
            m.prism([(x, y, z-height-6) for x, y, z in cap], cap, substructure)
            m.beam((*a, za), (*b, zb), width+.25, trim, depth=.36)
            count = max(1, round(length/(2.35, 3.5, 6)[lod]))
            for i in range(count):
                t = (i+.65)/count
                x, y = a[0]+t*dx, a[1]+t*dy
                m.block(x+u*.82, y+v*.82, za+t*(zb-za), .85, .85, .95, granite)

    def round_tower(x, y, r, h, covered):
        z = ground(x, y)
        n_sides = (24, 16, 10)[lod]
        section(m, x, y, [(z-8, r*1.13), (z+2, r*1.02), (z+h-1, r),
                          (z+h-.65, r*1.12), (z+h, r*1.12)], granite, n_sides)
        if covered:
            section(m, x, y, [(z+h, r*1.1), (z+h+1.6, r*.82), (z+h+4.4, .11)],
                    slate, n_sides)
        for i in range((12, 8, 6)[lod]):
            a = i*math.tau/(12, 8, 6)[lod]
            nx, ny = math.cos(a), math.sin(a)
            if not covered:
                m.block(x+r*nx, y+r*ny, z+h, .86, .86, 1.1, trim)
            if lod < 2 and i%2 == 0:
                arched(face(x+(r+.045)*nx, y+(r+.045)*ny, z+h-3.85, nx, ny),
                       .61, 1.3, glazing=recess)

    curtain([(-59, -100), (-37, -114), (-8, -119), (25, -108), (57, -92), (88, -71),
             (110, -42), (125, -17), (119, 17), (116, 48), (101, 65)], 4.0, 8.0)
    for x, y, r, h, covered in ((-10, -118, 5.2, 9.1, True), (37, -102, 4.65, 9.0, False),
                                 (78, -78, 4.7, 8.6, False), (113, -38, 5.15, 11.1, True),
                                 (125, -12, 5.9, 10.3, False), (117, 43, 4.91, 8.1, False)):
        round_tower(x, y, r, h, covered)
    curtain([(74, 47), (52, 48), (33, 39), (16, 35)], 3.1, 5.2)

    # Terraced village streets wrap the southeast slope below the abbey.
    rows = ([(-47,-88),(-21,-98),(5,-103),(33,-91),(65,-74),(89,-55),(107,-30),(111,-4),(108,34)],
            [(-51,-65),(-26,-74),(4,-78),(26,-74),(52,-59),(73,-43),(88,-18),(94,8),(92,30)],
            [(-47,-47),(-20,-53),(5,-55),(25,-48),(47,-35),(62,-19),(71,1),(73,23)],
            [(-41,-33),(-19,-38),(4,-39),(29,-33),(47,-21),(53,0),(57,21)])
    rng = random.Random(78)
    for row in rows:
        for a, b in zip(row, row[1:]):
            d = math.dist(a, b)
            dx, dy = (b[0]-a[0])/d, (b[1]-a[1])/d
            count = max(2, round(d/(6.1 if lod < 2 else 7.2)))
            for i in range(count):
                t = (i+.47)*d/count
                x, y = a[0]+dx*t, a[1]+dy*t
                w, dep = rng.uniform(4.5, 7.6), rng.uniform(5.2, 9.7)
                z = ground(x, y)-.65
                h = rng.uniform(8.7, 13.2)
                mat = plaster if rng.randrange(3) == 0 else granite
                roof = tile if rng.randrange(8) == 0 else slate
                start = len(m.verts)
                wall(0, 0, z-8, w, dep, h+8, mat)
                gabled(-w*.54, w*.54, 0, dep+.54, z+h, z+h+dep*.48, roof=roof)
                if lod < 2:
                    m.block(-w*.27, .6, z+h+dep*.24, .69, .76, 2.95, trim)
                    for u in (-w*.27, w*.26):
                        for level in (.48, .73):
                            f = face(0, -dep/2-.021, z+h*level, 0, -1)
                            panel(m, lambda a, b, p: f(a+u, b, p), .8, 0, 1.14,
                                  recess, trim, lod, arched=False)
                for j in range(start, len(m.verts)):
                    p, q, zz = m.verts[j]
                    m.verts[j] = (x+dx*p-dy*q, y+dy*p+dx*q, zz)

    # Western terrace and uphill ranges: compact construction, not a second church.
    wall(-35, -8, 55, 24, 25, CHURCH-55, substructure)
    wall(-39, -13, CHURCH-.61, 23, 23, .79, trim)
    for x, y, z, w, d, h in ((-49,-11,48,20,24,24),(-42,-25,54,23,17,25),
                              (-28,-22,61,18,17,24), (-12,-25,56,21,15,25),
                              (12,-24,56,19,15,23), (29,-14,49,18,17,32),
                              (36,16,56,17,15,26), (-29,18,63,20,16,19),
                              (-59,5,39,19,17,21),(-29,-42,44,21,14,21),
                              (-7,-45,42,19,15,25),(13,-39,48,19,14,24)):
        wall(x, y, z-9, w, d, h+9, substructure)
        gabled(x-w*.52, x+w*.52, y, d+.4, z+h, z+h+d*.49)
        for i in range(2 if lod < 2 else 1):
            for u in (-w*.29, 0, w*.29):
                arched(face(x+u, y-d/2-.025, z+h-5-5*i, 0, -1),
                       1.45, 2.21, glazing=recess)

    # La Merveille: a sheer north elevation with two ranges and three levels.
    for x, w, y, top in ((-14.4, 29.0, 37.5, 88.0), (15.5, 30.8, 39.1, 89.2)):
        wall(x, y, 42, w, 22.0, top-42)
        gabled(x-w*.51, x+w*.51, y, 22.45, top-.1, top+7.35, rolls=True)
        for i in range(8):
            u = w*((i+.5)/8-.5)
            px = x+u
            m.block(px, y+11.85, 46, 1.47, 3.8, top-46.4,
                    substructure, top=(.95, 1.45))
        for i in range(7):
            u = w*((i+1)/8-.5)
            for z, h in ((55.0, 4.2), (65.5, 7.0), (77.4, 8.35)):
                arched(face(x+u, y+11.035, z, 0, 1), 2.42, h, gothic=True)
        for zz in (63, 75, top-.65):
            m.block(x, y+11.13, zz, w, .46, .26, trim)
        section(m, x+w*.44, y-6.15, [(62, 1.69), (top+3.1, 1.65),
                                      (top+5.25, 1.64), (top+8.1, .13)], granite, 8)

    rng = random.Random(19)
    for _ in range((38, 22, 13)[lod]):
        x, y = rng.uniform(-92, -38), rng.uniform(27, 74)
        z = ground(x, y)
        if not 19 < z < 64:
            continue
        h = rng.uniform(4.1, 8.3)
        m.beam((x,y,z-4),(x,y,z+h*.7),.38,substructure,sides=5)
        section(m,x,y,[(z+h*.34,h*.24),(z+h*.65,h*.45),
                        (z+h*.95,h*.30),(z+h*1.15,.2)],foliage[rng.randrange(2)],7)

    # Church coordinates follow the axis through the angled OSM envelope.
    start = len(m.verts)
    c = CHURCH
    wall(-15.7, 0, c-9.2, 28.4, 17, 26.1)
    wall(-14.6, 0, c+13.8, 28.4, 10, 10.0)
    gabled(-30, 2.5, 0, 10.64, c+23.65, c+28.6, rolls=True)
    for sign in (-1, 1):
        gabled(-29.95, -.25, sign*6.65, 4.03, c+16.7, c+20.1)
        for x in (-24.5, -18.2, -11.9, -5.3):
            arched(face(x, sign*5.03, c+14.9, 0, sign), 1.92, 6.08)
            arched(face(x, sign*8.53, c+4.3, 0, sign), 1.53, 5.23)
            m.block(x+2.25, sign*8.42, c-5.0, 1.15, 1.7, 18.9, trim,
                    top=(.81, .81))
    west = face(-30.02, 0, c, -1, 0)
    pediment(m, west, 8.6, 16.8, 7.1, granite, trim, .78)
    arched(west, 3.81, 9.65, glazing=recess)
    for u in (-5.3, 5.3):
        arched(lambda a, b, p: west(a+u, b+5.1, p), 1.85, 6.3, glazing=recess)

    wall(1.5, 0, c-9.1, 11.9, 32.2, 32.8)
    for sign in (-1, 1):
        f = face(1.5, sign*16.13, c, 0, sign)
        pediment(m, f, 6.0, 23.6, 6.0, granite, trim)
        arched(lambda a, b, p: f(a, b+8, p), 5.21, 14.0, gothic=True)
    gabled(2, 25, 0, 12.4, c+23.6, c+28.4, rolls=True)
    wall(15.15, 0, c-10.0, 25, 23.4, 25.8)
    wall(15.1, 0, c+15.35, 24, 12.05, 8.7)
    for i in range(-2, 3):
        a = i*.57
        nx, ny = math.cos(a), math.sin(a)
        x, y = 23.0+7.6*nx, 10.36*ny
        section(m, x, y, [(c-9, 3.9), (c+14.6, 3.72), (c+17.9, 1.59)],
                granite, 8, a+math.pi/8)
        arched(face(x+3.64*nx, y+3.64*ny, c+1.7, nx, ny), 2.2, 11.42, gothic=True)
        px, py = x+3.3*nx, y+3.3*ny
        m.block(px, py, c-10, 1.57, 1.63, 23.4, substructure)
        pinnacle(m, px, py, c+13.4, 1.3, 4.3, trim, lod)
        m.beam((px, py, c+12.1), (22+5.5*nx, 5.5*ny, c+23.5), 1.01, granite)
    for sign in (-1, 1):
        for x in (9.5, 15.3, 21.1):
            arched(face(x, sign*6.05, c+16.21, 0, sign), 2.5, 6.52, gothic=True)

    # Petitgrand's narrow lead needle and the gilded winged silhouette.
    x, y = 1.45, 0
    wall(x, y, c+24.2, 9.10, 9.55, 10.5)
    for nx, ny in ((0,1), (1,0), (0,-1), (-1,0)):
        for u in (-1.6, 1.6):
            f = face(x+nx*4.58, y+ny*4.8, c+25.8, nx, ny)
            arched(lambda a, b, p: f(a+u, b, p), 2.3, 7.34, gothic=True, glazing=recess)
    for dx in (-1, 1):
        for dy in (-1, 1):
            pinnacle(m, x+4.16*dx, y+4.21*dy, c+33.65, 1.72, 10.2, trim, lod)
    section(m, x, y, [(c+34.65, 4.21), (c+38.5, 3.85), (c+43.1, 3.2),
                       (c+71.5, .47), (c+74.5, .23)], lead, 8, math.pi/8)
    for i in range(8):
        a = i*math.tau/8+math.pi/8
        nx, ny = math.cos(a), math.sin(a)
        m.beam((x+3.88*nx, y+3.88*ny, c+38.4), (x+.27*nx, y+.27*ny, c+74.5),
               .25, trim)
        if lod < 2:
            for p in range(44, 71, 3):
                r = 3.2+(p-43.1)*(.47-3.2)/(71.5-43.1)
                m.beam((x+r*nx, y+r*ny, c+p),
                       (x+(r+.33)*nx, y+(r+.33)*ny, c+p+.49), .21, lead, sides=5)
    f = face(x, y, c+74.5, 1, 0)
    figure(m, f, 0, 0, 3.26, gilding, lod)
    for sign in (-1, 1):
        m.beam(f(.25*sign, 1.92, -.28), f(1.49*sign, 3.77, -.46), .61, gilding,
               sides=6, end_width=.16)
    m.beam(f(.65, 1.92, .16), f(1.14, 4.0, .11), .10, gilding, sides=6)

    theta = math.radians(19)
    cos, sin = math.cos(theta), math.sin(theta)
    for j, (x, y, z) in enumerate(m.verts):
        if j >= start:
            x, y = cos*x-sin*y, sin*x+cos*y+1.2
        m.verts[j] = x, y, z-GRADE_MSL


if __name__ == "__main__":
    export("mont-saint-michel-abbey", SIZE, build, grade=GRADE)
