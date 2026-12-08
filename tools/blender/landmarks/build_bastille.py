"""Fort de la Bastille, Grenoble — the 19th-century cliff fort in June 1944.

The fort occupies the glacial shoulder above Grenoble, 264 m above the Isère
and about 476-491 m MSL (fr.wikipedia "Bastille (Grenoble)"); the first
bastille of 1592 was replaced by the 19th-century fort (barracks 1827-1838,
powder magazine 1836), and the 1934 cable car reaches the upper station on the
plateau.  The OSM relation/6842208 ("Ouvrages militaires de la Bastille
(ensemble)", heritage=3) is a site relation of the mapped walls and the
Cavalier du Donjon; there is no closed fort polygon, so this landmark uses a
measured manual box over the upper plateau: 160 x 80 m at 50 deg, centre
45.198820, 5.724920 (the cable-car station and the cavalier are both inside).

Frame: the manual box's own frame (origin = box centre, +X bearing 50 deg
towards the north-east cavalier, +Y towards the south-east cliff).  The model
is the paved terrace, its retaining walls and ramparts, the Cavalier du
Donjon, the barracks, the powder magazine, the gatehouse and the 1934 cable-car
station.  The 30 m tile set samples about 435-489 m across the box, so the
landmark opts into max_skirt; the retaining wall is carried 60 m down so the
terrain hides the lower courses.

June 1944: the fort was a military establishment; the cable car (1934) was
running and its upper station stood.  No regime flags or insignia are modelled.
Colours are an interpretation of the grey limestone, dark roofs and the
paved terrace; no third-party art is embedded.

Round 3 (wave 13A) keeps the exact manual box, heading and pivot.  The plain
rectangular platform is broken up inside that envelope: the lower scarp is a
recessed curtain between battered counterfort piers, with arched blind
casemate bays, string courses and weathered stone courses; angular corner
bastions are clipped to the box and carry barbettes; mid-side salients with
barbettes stand on the lower terrace; the upper ramparts are stepped walks
with low crenellated parapets, and the interior gains a raised central
terrace with stone steps and curbs.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (160.0, 80.0)
LAT, LON, HEADING = 45.198820, 5.724920, 50.0

BOX_X, BOX_Y = 80.35, 40.35


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def gable_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    ym = (y0 + y1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (x1, ym, z_ridge),
           (x0, ym, z_ridge), (x0, y1, z_eave), (x1, y1, z_eave)],
          [(0, 1, 2, 3), (3, 2, 5, 4), (0, 3, 4), (1, 2, 5)], mat)


def prism8(m, low, high, mat):
    """Vertical prism with independent bottom/top corners (batter)."""
    m.add([*low, *high],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7), (3, 2, 1, 0)], mat)


def arch_bay(m, cx, cy, z, w, h, nx, ny, stone, dress, dark, lod):
    """A blind casemate bay: dark arched recess with a stone surround."""
    tx, ty = -ny, nx
    r = w / 2
    spring = h - r
    outline = [(-r, 0.0), (r, 0.0), (r, spring), (0.0, h), (-r, spring)]
    o = 0.035

    def at(u, v, out=o):
        return (cx + tx * u + nx * out, cy + ty * u + ny * out, z + v)

    m.add([at(u, v) for u, v in outline], [tuple(range(len(outline)))],
          dark)
    if lod < 2:
        ring = [(-r - .16, 0.0), (r + .16, 0.0), (r + .16, spring)]
        ring += [(r * math.cos(math.pi * i / 8),
                  spring + r * math.sin(math.pi * i / 8)) for i in range(1, 8)]
        ring += [(-r - .16, spring)]
        for a, b in zip(ring, ring[1:] + ring[:1]):
            m.beam(at(*a, .09), at(*b, .09), .17, dress, depth=.17)
        # sill and keystone
        m.beam(at(-r - .2, .06, .13), at(r + .2, .06, .13), .28, stone,
               depth=.28)
        m.beam(at(0.0, spring - .1, .13), at(0.0, h - .15, .13), .30, dress,
               depth=.30)


def cordon(m, axis, fixed, lo, hi, z, out, mat):
    """A projecting stone string course along one straight wall face."""
    if axis == "x":
        y0, y1 = sorted((fixed, fixed + out))
        box(m, lo, y0, hi, y1, z, z + .34, mat)
    else:
        x0, x1 = sorted((fixed, fixed + out))
        box(m, x0, lo, x1, hi, z, z + .34, mat)


def corner_bastion(m, cx, cy, r, stone, stone_dark, dress, dark, lod):
    """An angular bastion clipped exactly to the 160 x 80 m envelope."""
    n = 8
    ring = []
    for i in range(n):
        a = math.tau * i / n + math.pi / 8
        x = cx + r * math.cos(a)
        y = cy + r * math.sin(a)
        ring.append((max(-BOX_X, min(BOX_X, x)),
                     max(-BOX_Y, min(BOX_Y, y))))
    # de-duplicate clamped corners
    clean = []
    for p in ring:
        if not clean or math.dist(p, clean[-1]) > .05:
            clean.append(p)
    ring = clean
    # Weathered lower courses, then the dry upper masonry.
    m.prism([(x, y, -60.0) for x, y in ring],
            [(x, y, -32.0) for x, y in ring], stone_dark)
    m.prism([(x, y, -32.0) for x, y in ring],
            [(x, y, 6.4) for x, y in ring], stone)
    m.prism([(x, y, 6.4) for x, y in ring],
            [(x, y, 7.0) for x, y in ring], dress)
    m.prism([(x, y, 7.0) for x, y in ring],
            [(x, y, 7.6) for x, y in ring], stone)
    # Barbette: raised platform, low parapet and three embrasures.
    barbette(m, cx, cy, 7.6, 3.7, stone, dress, dark, lod)


def barbette(m, cx, cy, z, r, stone, dress, dark, lod, sides=6):
    ring = [(cx + r * math.cos(math.tau * i / sides + math.pi / sides),
             cy + r * math.sin(math.tau * i / sides + math.pi / sides))
            for i in range(sides)]
    m.prism([(x, y, z) for x, y in ring], [(x, y, z + .7) for x, y in ring],
            stone)
    m.prism([(x, y, z + .7) for x, y in ring],
            [(x, y, z + 1.0) for x, y in ring], dress)
    if lod == 0:
        for i in range(sides):
            j = (i + 1) % sides
            ax, ay = ring[i]
            bx, by = ring[j]
            px, py = (ax + bx) / 2, (ay + by) / 2
            nx, ny = px - cx, py - cy
            ln = math.hypot(nx, ny) or 1.0
            nx, ny = nx / ln, ny / ln
            m.beam((cx + nx * r * .98, cy + ny * r * .98, z + .35),
                   (cx + nx * r * .98, cy + ny * r * .98, z + .8), .55,
                   dark, depth=.55)


def scarp_side(m, axis, fixed, lo, hi, out, stone, stone_dark, dress, dark,
               lod, *, piers=8):
    """Recessed scarp curtain between battered counterfort piers."""
    inner = fixed - out * 1.55
    face = fixed - out * .30
    # curtain, split into a damp lower band and a drier upper band
    bands = ((-60.0, -31.0, stone_dark), (-31.0, -15.2, stone),
             (-15.2, -9.6, stone_dark), (-9.6, -2.0, stone),
             (-2.0, 0.50, stone))
    for z0, z1, mat in bands:
        if axis == "x":
            box(m, lo, min(face, inner), hi, max(face, inner), z0, z1, mat)
        else:
            box(m, min(face, inner), lo, max(face, inner), hi, z0, z1, mat)
    # counterfort piers, battered to the box edge
    count = max(2, round((hi - lo) / piers))
    step = (hi - lo) / count
    for k in range(count + 1):
        c = lo + k * step
        a, b = max(lo, c - .95), min(hi, c + .95)
        if b - a < .4:
            continue
        if axis == "x":
            y_out, y_in = fixed, inner
            low = [(a, y_out, -60.0), (b, y_out, -60.0),
                   (b, y_in, -60.0), (a, y_in, -60.0)]
            top_y = fixed - out * .10
            high = [(a, top_y, -7.6), (b, top_y, -7.6),
                    (b, y_in, -7.6), (a, y_in, -7.6)]
        else:
            x_out, x_in = fixed, inner
            low = [(x_out, a, -60.0), (x_out, b, -60.0),
                   (x_in, b, -60.0), (x_in, a, -60.0)]
            top_x = fixed - out * .10
            high = [(top_x, a, -7.6), (top_x, b, -7.6),
                    (x_in, b, -7.6), (x_in, a, -7.6)]
        prism8(m, low, high, stone)
        # pier cap
        if axis == "x":
            box(m, a, fixed, b, inner, -7.85, -7.45, dress)
        else:
            box(m, fixed, a, inner, b, -7.85, -7.45, dress)
    # cornice / coping at the old terrace head and at the rampart top
    if axis == "x":
        box(m, lo, fixed, hi, inner, -8.35, -7.9, dress)
        box(m, lo, min(face, inner), hi, max(face, inner), -8.55, -8.35,
            dark)
        box(m, lo, fixed - out*.20, hi, inner, 0.50, 0.78, dress)
    else:
        box(m, fixed, lo, inner, hi, -8.35, -7.9, dress)
        box(m, min(face, inner), lo, max(face, inner), hi, -8.55, -8.35, dark)
        box(m, fixed - out*.20, lo, inner, hi, 0.50, 0.78, dress)
    # cordons break the long curtain into readable courses
    for zz, o in ((-30.6, .22), (-15.0, .20), (-9.4, .18)):
        if axis == "x":
            cordon(m, axis, face - out * .02, lo, hi, zz, out * o, dress)
        else:
            cordon(m, axis, face - out * .02, lo, hi, zz, out * o, dress)
    if lod == 0:
        # arched blind casemates on the visible upper scarps
        gap = (hi - lo) / max(2, round((hi - lo) / piers))
        for k in range(max(2, round((hi - lo) / piers))):
            c = lo + (k + .5) * gap
            if axis == "x":
                arch_bay(m, c, face - out * .02, -15.5, 2.4, 3.3,
                         0, out, stone, dress, dark, lod)
            else:
                arch_bay(m, face - out * .02, c, -15.5, 2.4, 3.3,
                         out, 0, stone, dress, dark, lod)
    if lod == 0:
        # damp streaks and weathered blocks under the coping
        for k in range(8):
            c = lo + (k + .35) * (hi - lo) / 8
            if axis == "x":
                box(m, c - .35, face - out * .01, c + .35,
                    face + out * .09, -12.0, -8.4, dark)
            else:
                box(m, face - out * .01, c - .35, face + out * .09,
                    c + .35, -12.0, -8.4, dark)


def stepped_parapet(m, x0, y0, x1, y1, z, mat, dress, dark, lod):
    """Inset wall-walk step, low parapet and spaced merlons."""
    box(m, x0, y0, x1, y1, z, z + .55, mat)
    long_x = (x1 - x0) > (y1 - y0)
    # coping
    box(m, x0, y0, x1, y1, z + .55, z + .75, dress)
    if lod < 2:
        n = max(2, int(((x1 - x0) if long_x else (y1 - y0)) / 2.8))
        for i in range(n):
            t = (i + .32) / n
            if long_x:
                px = x0 + (x1 - x0) * t
                box(m, px - .55, y0, px + .55, y1, z + .75, z + 1.55, mat)
                if i % 2 == 0:
                    box(m, px - .22, (y0 + y1) / 2 - .22,
                        px + .22, (y0 + y1) / 2 + .22, z + .78, z + 1.15,
                        dark)
            else:
                py = y0 + (y1 - y0) * t
                box(m, x0, py - .55, x1, py + .55, z + .75, z + 1.55, mat)
                if i % 2 == 0:
                    box(m, (x0 + x1) / 2 - .22, py - .22,
                        (x0 + x1) / 2 + .22, py + .22, z + .78, z + 1.15,
                        dark)


def upper_wall(m, axis, fixed, lo, hi, out, stone, stone_dark, dress, dark,
               lod):
    """The 8 m upper-tier retaining wall with bays and cordons."""
    face = fixed + out * .45
    inner = fixed
    if axis == "x":
        box(m, lo, min(face, inner), hi, max(face, inner), -8.2, 0.0, stone)
        box(m, lo, min(face, inner), hi, max(face, inner), 0.0, .55, dress)
    else:
        box(m, min(face, inner), lo, max(face, inner), hi, -8.2, 0.0, stone)
        box(m, min(face, inner), lo, max(face, inner), hi, 0.0, .55, dress)
    if lod == 0:
        count = max(2, round((hi - lo) / 6.0))
        for k in range(count):
            c = lo + (k + .5) * (hi - lo) / count
            if axis == "x":
                arch_bay(m, c, face + out * .02, -5.8, 2.2, 3.2,
                         0, out, stone, dress, dark, lod)
            else:
                arch_bay(m, face + out * .02, c, -5.8, 2.2, 3.2,
                         out, 0, stone, dress, dark, lod)
    for zz in (-6.2, -3.4, -1.0):
        if axis == "x":
            cordon(m, axis, face - out * .02, lo, hi, zz, out * .16, stone_dark)
        else:
            cordon(m, axis, face - out * .02, lo, hi, zz, out * .16, stone_dark)


def build(mesh, lod):
    stone = material("Bastille limestone", (.17, .158, .134), .94)
    stone_dark = material("Weathered damp limestone", (.105, .098, .085), .95)
    dress = material("Cut stone dressings", (.235, .220, .188), .90)
    roof = material("Dark slate", (.055, .060, .068), .84)
    dark = material("Casemate recesses", (.012, .012, .012), .98)
    turf = material("Terrace paving", (.31, .30, .26), .96)
    metal = material("1934 station steel", (.28, .30, .32), .55, .30)
    m = mesh

    # Two paved tiers fill the manual box, so the plan check is honest.
    box(m, -80.0, -40.0, 80.0, 40.0, -9.0, -8.0, turf)
    box(m, -70.0, -32.0, 70.0, 32.0, -8.0, 0.0, turf)

    # Lower scarp: recessed curtain, battered piers, blind casemates.
    scarp_side(m, "x", -40.35, -80.35, 80.35, -1, stone, stone_dark, dress,
               dark, lod)
    scarp_side(m, "x", 40.35, -80.35, 80.35, 1, stone, stone_dark, dress,
               dark, lod)
    scarp_side(m, "y", -80.35, -40.35, 40.35, -1, stone, stone_dark, dress,
               dark, lod)
    scarp_side(m, "y", 80.35, -40.35, 40.35, 1, stone, stone_dark, dress,
               dark, lod)
    # corner bastions clip to the box and carry barbettes; corners closed.
    for cx in (-76.0, 76.0):
        for cy in (-36.0, 36.0):
            corner_bastion(m, cx, cy, 6.6, stone, stone_dark, dress, dark, lod)

    # The 8 m upper-terrace retaining wall, articulated.
    upper_wall(m, "x", -32.0, -70.0, 70.0, -1, stone, stone_dark, dress,
               dark, lod)
    upper_wall(m, "x", 32.0, -70.0, 70.0, 1, stone, stone_dark, dress, dark,
               lod)
    upper_wall(m, "y", -70.0, -32.0, 32.0, -1, stone, stone_dark, dress,
               dark, lod)
    upper_wall(m, "y", 70.0, -32.0, 32.0, 1, stone, stone_dark, dress, dark,
               lod)

    # Mid-side salients on the lower terrace: angular bastions with
    # barbettes, kept inside the 160 x 80 m envelope.  The outer face is the
    # box edge; the cheeks angle into the terrace and read as a bastion.
    for x in (-40.0, 0.0, 40.0):
        for sy in (-1, 1):
            y_edge, y_apex = sy * 39.4, sy * 32.8
            poly = [(x - 7.0, y_edge), (x, y_apex), (x + 7.0, y_edge)]
            m.prism([(a, b, -8.0) for a, b in poly],
                    [(a, b, 1.6) for a, b in poly], stone)
            m.prism([(a, b, 1.6) for a, b in poly],
                    [(a, b, 1.95) for a, b in poly], dress)
            barbette(m, x, sy * 36.0, 1.95, 2.6, stone, dress, dark, lod)
    for y in (0.0,):
        for sx in (-1, 1):
            x_edge, x_apex = sx * 79.4, sx * 69.0
            poly = [(x_edge, y - 7.0), (x_apex, y), (x_edge, y + 7.0)]
            m.prism([(a, b, -8.0) for a, b in poly],
                    [(a, b, 1.6) for a, b in poly], stone)
            m.prism([(a, b, 1.6) for a, b in poly],
                    [(a, b, 1.95) for a, b in poly], dress)
            barbette(m, sx * 75.0, y, 1.95, 2.6, stone, dress, dark, lod)

    # Upper rampart walk and its stepped, crenellated parapet.
    stepped_parapet(m, -68.0, 27.0, 68.0, 30.0, 0.0, stone, dress, dark, lod)
    stepped_parapet(m, -68.0, -30.0, 68.0, -27.0, 0.0, stone, dress, dark, lod)
    stepped_parapet(m, -68.0, -27.0, -65.0, 27.0, 0.0, stone, dress, dark, lod)
    stepped_parapet(m, 65.0, -27.0, 68.0, 27.0, 0.0, stone, dress, dark, lod)
    # inner wall-walk kerb
    if lod < 2:
        for x0, y0, x1, y1 in ((-64.5, 23.5, 64.5, 24.1),
                               (-64.5, -24.1, 64.5, -23.5),
                               (-64.1, -23.5, -63.5, 23.5),
                               (63.5, -23.5, 64.1, 23.5)):
            box(m, x0, y0, x1, y1, 0.0, .28, dress)

    # Cavalier du Donjon: a raised gun platform on the north-east crest.
    box(m, 18.0, -12.0, 46.0, 12.0, -2.0, 8.6, stone)
    box(m, 17.6, -12.4, 46.4, 12.4, 8.0, 8.8, dress)
    for x0, y0, x1, y1 in ((17.8, -12.2, 46.2, -11.6),
                           (17.8, 11.6, 46.2, 12.2),
                           (17.8, -11.6, 18.4, 11.6),
                           (45.6, -11.6, 46.2, 11.6)):
        box(m, x0, y0, x1, y1, 8.8, 10.0, stone)
    if lod == 0:
        for x in (23, 31, 39):
            for sy in (-1, 1):
                arch_bay(m, x, sy * 12.2, 0.4, 2.0, 3.2, 0, sy, stone, dress,
                         dark, lod)
        for i, x in enumerate((22.0, 30.0, 38.0)):
            box(m, x - .9, 12.4, x + .9, 12.8, 11.6, 12.4, stone)
    # powder magazine on the cavalier
    box(m, 34.0, -6.0, 44.0, 4.0, 8.8, 13.0, stone)
    gable_x(m, 33.7, 44.3, -6.3, 4.3, 13.0, 15.0, roof)
    if lod < 2:
        box(m, 33.75, -6.05, 44.25, 4.25, 13.0, 13.3, dress)

    # Barracks range along the south rampart, with quoins and a string course.
    box(m, -30.0, -32.0, 20.0, -20.0, -2.0, 8.0, stone)
    gable_x(m, -30.3, 20.3, -32.3, -19.7, 8.0, 12.0, roof)
    for zz in (2.4, 6.0):
        box(m, -30.2, -32.2, 20.2, -31.8, zz, zz + .28, dress)
    for cx, cy in ((-30.0, -32.0), (20.0, -32.0), (-30.0, -20.0),
                   (20.0, -20.0)):
        box(m, cx - .55, cy - .55, cx + .55, cy + .55, 0.0, 8.2, dress)
    if lod == 0:
        for x in (-26, -18, -10, -2, 6, 14):
            arch_bay(m, x, -32.05, 2.0, 1.7, 3.6, 0, -1, stone, dress, dark,
                     lod)

    # 1934 cable-car upper station at the south-west end.
    box(m, -66.0, -14.0, -44.0, 14.0, 0.0, 7.0, stone)
    box(m, -66.4, -14.4, -43.6, 14.4, 7.0, 8.0, metal)
    box(m, -66.5, -14.5, -43.5, 14.5, 7.9, 8.2, roof)
    if lod < 2:
        for sy in (-1, 1):
            box(m, -66.2, sy * 14.0 - .3, -43.8, sy * 14.0 + .3, 2.0, 6.2,
                dark)
        box(m, -66.2, -10.0, -65.8, 10.0, 2.0, 6.2, dark)
        box(m, -66.15, -14.2, -43.85, -14.0, 7.0, 7.6, dress)

    # Gatehouse and ramp at the south-west corner.
    box(m, -68.0, -20.0, -58.0, -8.0, 0.0, 9.0, stone)
    box(m, -68.4, -20.4, -57.6, -7.6, 8.4, 9.2, dress)
    for zz in (3.0, 6.0):
        box(m, -68.45, -20.45, -57.55, -20.1, zz, zz + .3, dress)
    if lod < 2:
        m.add([(-64.6, -20.55, 0.2), (-61.4, -20.55, 0.2),
               (-61.4, -20.55, 4.2), (-63.0, -20.55, 6.4),
               (-64.6, -20.55, 4.2)],
              [(0, 1, 2, 3, 4)], dark)
        for a, b in (((-65.0, 0.2), (-65.0, 6.0)),
                     ((-61.0, 0.2), (-61.0, 6.0))):
            m.beam((-64.6, -20.6, a[1]), (-61.4, -20.6, a[1]), .26, dress,
                   depth=.26)

    # Terrace furniture: the belvedere parapet on the north-west crest and
    # a small powder magazine near the west wall.
    stepped_parapet(m, -60.0, 26.0, -30.0, 28.0, 0.0, stone, dress, dark, lod)
    box(m, -58.0, -2.0, -48.0, 8.0, 0.0, 5.0, stone)
    gable_x(m, -58.3, -47.7, -2.3, 8.3, 5.0, 7.0, roof)

    # Raised central terrace with a stone curb, steps and a gravel border.
    if lod < 2:
        box(m, -22.0, -9.0, 8.0, 9.0, 0.0, .38, turf)
        for x0, y0, x1, y1 in ((-22.0, -9.0, 8.0, -8.7),
                               (-22.0, 8.7, 8.0, 9.0),
                               (-22.0, -8.7, -21.7, 8.7),
                               (7.7, -8.7, 8.0, 8.7)):
            box(m, x0, y0, x1, y1, .38, .62, dress)
        for k in range(3):
            box(m, -24.4 + k * .8, -2.0, -23.6 + k * .8, 2.0,
                .0, .14 + k * .12, dress)
        # gravel path across the lower terrace
        box(m, -30.0, 14.0, 30.0, 17.0, -8.0, -7.78, turf)


if __name__ == "__main__":
    export("bastille", SIZE, build)
