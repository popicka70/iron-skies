"""Citadelle de Besançon — the Vauban fortress above the Doubs loop, June 1944.

way/678700046 in the pinned France extract (historic=castle,
castle_type=citadel, heritage=2, wikidata Q1329976) is the mapped enceinte.
The citadel covers 11 ha on the summit of mont Saint-Étienne, about 130 m
above the Doubs; its ramparts reach 15-20 m high and 5-6 m thick (fr.wikipedia
"Citadelle de Besançon").  Vauban's 1668-1711 works, the Front Royal, the
bastioned fronts, the chapel Saint-Étienne and the barracks stood in 1944
(the site was a military prison and depot).

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 321.63 deg along the ridge).  The mapped ring's oriented envelope is
652.22 x 288.30 m; the authored model is the wall band along the ring (a
bastioned scarp with a coping and wall-walk), the Front Royal gatehouse, the
chapel, two barracks ranges and the parade ground on the high western half.
The ring samples 315-365 m MSL, so the walls are carried down 100 m and the
plan slab sits below the lowest interior ground; the landmark uses the single
contact at the highest ring point (no max_skirt), which lets the terrain hide
the lower scarp exactly as the rock does.

Colours are an interpretation of the weathered Vauban limestone, dark slate
and the turf parade ground; no third-party art is embedded.

Round 3 (wave 13A) keeps the exact ring, 100 m scarp, Front Royal gatehouse,
chapel and barracks.  The upper 15-20 m of rampart is rebuilt as varied
weathered masonry with battered counterforts, arched casemate embrasures and
stone cordon courses along the curtain and the five bastions, and the parade
ground gains period terraced walkways with raised curbs, steps and a central
cistern wellhead inside the mapped footprint.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import prism_ring
from landmark_mesh import export, material

SIZE = (652.222, 288.297)
BASE = -100.0
WALL_TOP = 18.0
RECESS = 0.55          # curtain set back from the ring, counterforts project

OFF_E, OFF_N = -2.71, -21.719
_A = math.radians(90 - 321.6336)
OX = OFF_E * math.cos(_A) + OFF_N * math.sin(_A)
OY = -OFF_E * math.sin(_A) + OFF_N * math.cos(_A)

RING_L = [
    (220.4, -123.0), (232.9, -128.5), (235.4, -124.9), (242.1, -39.1),
    (243.0, -26.8), (304.0, -0.7), (263.2, 52.4), (260.9, 60.7),
    (310.8, 159.8), (298.3, 155.4), (276.9, 149.2), (253.8, 141.7),
    (242.4, 151.9), (231.7, 137.4), (200.1, 130.5), (192.9, 122.9),
    (170.5, 125.9), (156.1, 122.6), (121.0, 97.1), (98.4, 93.7),
    (69.1, 77.2), (32.2, 64.0), (8.5, 65.0), (-4.6, 49.5),
    (-20.4, 43.3), (-31.8, 42.0), (-39.6, 39.7), (-43.5, 45.9),
    (-49.8, 39.0), (-65.4, 41.1), (-71.9, 42.5), (-74.4, 43.2),
    (-101.4, 50.1), (-103.9, 50.7), (-118.0, 40.0), (-139.2, 45.1),
    (-148.4, 52.1), (-155.5, 52.3), (-164.1, 52.7), (-164.7, 57.2),
    (-183.4, 60.8), (-190.0, 65.3), (-191.6, 63.1), (-210.7, 74.5),
    (-229.8, 84.7), (-233.3, 93.5), (-267.6, 117.9), (-273.6, 117.7),
    (-285.3, 122.6), (-289.4, 127.1), (-296.8, 127.8), (-313.6, 139.9),
    (-314.6, 143.9), (-318.7, 147.9), (-335.3, 159.8), (-333.4, 153.9),
    (-329.5, 139.0), (-326.8, 123.5), (-318.4, 124.5), (-312.3, 66.6),
    (-311.4, 51.5), (-324.0, 49.9), (-341.5, 24.3), (-329.1, 16.3),
    (-323.1, 10.6), (-312.4, -2.4), (-284.0, -28.5), (-279.4, -29.2),
    (-282.5, -39.7), (-283.0, -41.6), (-285.6, -43.5), (-290.3, -37.7),
    (-292.0, -38.1), (-294.6, -40.0), (-296.5, -42.6), (-295.9, -58.9),
    (-291.5, -98.2), (-289.5, -100.0), (-283.7, -105.1), (-278.3, -103.5),
    (-255.9, -96.7), (-245.8, -94.5), (-242.0, -92.0), (-224.7, -89.8),
    (-220.8, -92.1), (-208.5, -89.0), (-185.1, -83.2), (-176.0, -81.0),
    (-170.5, -76.6), (-153.2, -77.0), (-148.1, -77.1), (-133.1, -85.1),
    (-123.4, -87.2), (-91.4, -82.4), (-62.3, -92.5), (-54.1, -94.9),
    (-39.0, -102.0), (-24.5, -114.8), (-24.3, -120.1), (-11.8, -120.5),
    (-12.6, -113.7), (-5.8, -112.7), (12.0, -105.4), (18.9, -102.5),
    (21.8, -102.4), (22.8, -104.1), (27.7, -103.6), (28.7, -105.6),
    (49.6, -106.4), (55.7, -103.1), (81.6, -103.5), (93.1, -107.5),
    (94.8, -115.9), (133.8, -116.4), (135.9, -116.4), (141.5, -118.5),
    (146.5, -111.5), (158.1, -112.6), (202.1, -116.7), (207.7, -117.2),
]
RING = [(x - OX, y - OY) for x, y in RING_L]


def signed_area(poly):
    return 0.5 * sum(a[0]*b[1] - b[0]*a[1]
                     for a, b in zip(poly, poly[1:] + poly[:1]))


def prism_auto(m, poly, z0, z1, mat):
    poly = list(poly)
    if signed_area(poly) < 0:
        poly = list(reversed(poly))
    m.prism([(x, y, z0) for x, y in poly],
            [(x, y, z1) for x, y in poly], mat)


def prism8_auto(m, low, high, mat):
    if signed_area([(x, y) for x, y, _ in low]) < 0:
        low, high = list(reversed(low)), list(reversed(high))
    m.add([*low, *high],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7), (3, 2, 1, 0)], mat)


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


def face_out(m, a, b, z0, z1, nx, ny, off, mat):
    m.add([(a[0] + nx*off, a[1] + ny*off, z0),
           (b[0] + nx*off, b[1] + ny*off, z0),
           (b[0] + nx*off, b[1] + ny*off, z1),
           (a[0] + nx*off, a[1] + ny*off, z1)], [(0, 1, 2, 3)], mat)


def cordon_edge(m, a, b, nx, ny, z, out, mat):
    poly = [(a[0], a[1]), (b[0], b[1]),
            (b[0] + nx*out, b[1] + ny*out),
            (a[0] + nx*out, a[1] + ny*out)]
    prism_auto(m, poly, z, z + .36, mat)


def flat_cordon(m, a, b, nx, ny, z, stone, dark):
    """A flush string course drawn on the face (keeps the plan envelope)."""
    m.add([(a[0] + nx*.008, a[1] + ny*.008, z),
           (b[0] + nx*.008, b[1] + ny*.008, z),
           (b[0] + nx*.008, b[1] + ny*.008, z + .34),
           (a[0] + nx*.008, a[1] + ny*.008, z + .34)],
          [(0, 1, 2, 3)], stone)
    m.add([(a[0] + nx*.012, a[1] + ny*.012, z - .08),
           (b[0] + nx*.012, b[1] + ny*.012, z - .08),
           (b[0] + nx*.012, b[1] + ny*.012, z),
           (a[0] + nx*.012, a[1] + ny*.012, z)],
          [(0, 1, 2, 3)], dark)


def arch_bay(m, cx, cy, z, w, h, nx, ny, stone, dress, dark, lod):
    tx, ty = -ny, nx
    r = w / 2
    spring = h - r
    outline = [(-r, 0.0), (r, 0.0), (r, spring), (0.0, h), (-r, spring)]
    o = 0.012

    def at(u, v, out=o):
        return (cx + tx*u + nx*out, cy + ty*u + ny*out, z + v)

    m.add([at(u, v) for u, v in outline], [tuple(range(len(outline)))], dark)
    if lod == 0:
        # Flat projecting voussoir band and jambs (cheap, single-sided).
        inner = [(-r, 0.0), (r, 0.0), (r, spring)]
        inner += [(r*math.cos(math.pi*i/8), spring + r*math.sin(math.pi*i/8))
                  for i in range(1, 8)]
        inner += [(-r, spring)]
        outer = [(-r - .17, 0.0), (r + .17, 0.0), (r + .17, spring)]
        outer += [((r + .17)*math.cos(math.pi*i/8),
                   spring + (r + .17)*math.sin(math.pi*i/8))
                  for i in range(1, 8)]
        outer += [(-r - .17, spring)]
        v = [at(u, v, .012) for u, v in inner] + [at(u, v, .012)
                                                 for u, v in outer]
        n = len(inner)
        m.add(v, [(i, (i + 1) % n, n + (i + 1) % n, n + i)
                  for i in range(n)], dress)
        m.add([at(-r - .2, 0.0, .03), at(r + .2, 0.0, .03),
               at(r + .2, .16, .03), at(-r - .2, .16, .03)],
              [(0, 1, 2, 3)], stone)


def wall_band(m, ring, stone, light, mid, dark, dress, lod):
    """Recessed curtain between battered counterforts and casemate bays."""
    n = len(ring)
    bands = ((-100.0, -55.0, dark), (-55.0, -28.0, mid),
             (-28.0, -6.0, stone), (-6.0, 7.0, light),
             (7.0, 13.0, stone), (13.0, 17.3, mid))
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < .5:
            continue
        nx, ny = dy / length, -dx / length      # outward for a CCW ring
        face = (a[0] - nx*RECESS, a[1] - ny*RECESS)
        face_b = (b[0] - nx*RECESS, b[1] - ny*RECESS)
        if lod == 2:
            # far LOD: one plain band, no counterforts, merlons or bays
            face_out(m, face, face_b, -100.0, 17.3, nx, ny, 0.0, stone)
            continue
        for z0, z1, mat in bands:
            face_out(m, face, face_b, z0, z1, nx, ny, 0.0, mat)
        # counterforts, battered back to the ring at the base
        count = max(1, round(length / (9.0 if lod == 0 else 14.0)))
        for k in range(count):
            t = (k + .5) / count
            cx, cy = a[0] + dx*t, a[1] + dy*t
            ux, uy = dx / length, dy / length
            low = [(cx - ux*.7, cy - uy*.7), (cx + ux*.7, cy + uy*.7),
                   (cx + ux*.7 - nx*RECESS, cy + uy*.7 - ny*RECESS),
                   (cx - ux*.7 - nx*RECESS, cy - uy*.7 - ny*RECESS)]
            top = [(cx - ux*.7 - nx*.22, cy - uy*.7 - ny*.22),
                   (cx + ux*.7 - nx*.22, cy + uy*.7 - ny*.22),
                   (cx + ux*.7 - nx*RECESS, cy + uy*.7 - ny*RECESS),
                   (cx - ux*.7 - nx*RECESS, cy - uy*.7 - ny*RECESS)]
            prism8_auto(m, [(x, y, -100.0) for x, y in low],
                        [(x, y, 16.6) for x, y in top], stone)
            if lod == 0 and k % 2 == 0:
                prism_auto(m, [(x, y) for x, y in top], 16.6, 16.95, dress)
        # string courses, all kept flush with the ring line
        for zz, out in ((5.2, .40), (16.9, .55)) if lod == 0 else ((16.9, .55),):
            cordon_edge(m, face, face_b, nx, ny, zz, out, dress)
        if lod == 0 and i % 3 == 0:
            count2 = max(1, round(length / 8.0))
            for k in range(count2):
                t = (k + .5) / count2
                cx = face[0] + (face_b[0] - face[0]) * t
                cy = face[1] + (face_b[1] - face[1]) * t
                arch_bay(m, cx, cy, 10.1, 2.3, 3.7, nx, ny, stone, dress,
                         dark, lod)
        # top walk coping, the walk surface and the yard-side inner face
        m.add([(a[0], a[1], 17.3), (b[0], b[1], 17.3),
               (face_b[0], face_b[1], 17.3), (face[0], face[1], 17.3)],
              [(0, 1, 2, 3)], dress)
        ix, iy = a[0] - nx*5.0, a[1] - ny*5.0
        jx, jy = b[0] - nx*5.0, b[1] - ny*5.0
        m.add([(face[0], face[1], 17.3),
               (face_b[0], face_b[1], 17.3), (jx, jy, 17.3),
               (ix, iy, 17.3)], [(0, 1, 2, 3)], mid)
        m.add([(ix, iy, 0.0), (ix, iy, 17.3), (jx, jy, 17.3),
               (jx, jy, 0.0)], [(0, 1, 2, 3)], mid)
        m.add([(ix, iy, 17.3), (ix, iy, 17.85), (jx, jy, 17.85),
               (jx, jy, 17.3)], [(0, 1, 2, 3)], dress)
        # set-back merlons on the outer edge of the walk, one battered block
        pitch = 5.2 if lod == 0 else 9.0
        count3 = max(1, round(length / pitch))
        ux, uy = dx / length, dy / length
        for k in range(count3):
            t = (k + .5) / count3
            px = a[0] + dx*t
            py = a[1] + dy*t
            x0, y0 = px - ux*.62 - nx*.18, py - uy*.62 - ny*.18
            x1, y1 = px + ux*.62 - nx*.18, py + uy*.62 - ny*.18
            x2, y2 = x1 - nx*.58, y1 - ny*.58
            x3, y3 = x0 - nx*.58, y0 - ny*.58
            prism8_auto(m, [(x0, y0, 17.3), (x1, y1, 17.3),
                            (x2, y2, 17.3), (x3, y3, 17.3)],
                        [(x0 - nx*.05, y0 - ny*.05, 18.55),
                         (x1 - nx*.05, y1 - ny*.05, 18.55),
                         (x2 - nx*.05, y2 - ny*.05, 18.55),
                         (x3 - nx*.05, y3 - ny*.05, 18.55)], stone)


def offset_poly(poly, d):
    """Miter-offset a CCW polygon inward by d metres (equal vertex count)."""
    n = len(poly)
    out = []
    for i in range(n):
        ax, ay = poly[i - 1]
        px, py = poly[i]
        bx, by = poly[(i + 1) % n]
        e1x, e1y = px - ax, py - ay
        e2x, e2y = bx - px, by - py
        l1, l2 = math.hypot(e1x, e1y), math.hypot(e2x, e2y)
        if l1 < 1e-6 or l2 < 1e-6:
            out.append((px, py))
            continue
        n1x, n1y = -e1y / l1, e1x / l1
        n2x, n2y = -e2y / l2, e2x / l2
        den = max(.35, 1 + n1x * n2x + n1y * n2y)
        out.append((px + d * (n1x + n2x) / den,
                    py + d * (n1y + n2y) / den))
    return out


def shrink_poly(poly, f):
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    return [(cx + (x - cx) * (1 - f), cy + (y - cy) * (1 - f))
            for x, y in poly]


def outward_bastion(m, ring, index, depth, z0, z1, stone, mid, light, dress,
                    dark, lod):
    """A triangular bastion projecting outside the ring at one vertex."""
    n = len(ring)
    ax, ay = ring[index - 1]
    vx, vy = ring[index]
    bx, by = ring[(index + 1) % n]
    dx1, dy1 = vx - ax, vy - ay
    dx2, dy2 = bx - vx, by - vy
    l1, l2 = math.hypot(dx1, dy1), math.hypot(dx2, dy2)
    if l1 < .5 or l2 < .5:
        return
    n1x, n1y = -dy1 / l1, dx1 / l1
    n2x, n2y = -dy2 / l2, dx2 / l2
    p1 = (vx - n1x * depth, vy - n1y * depth)
    p2 = (vx - n2x * depth, vy - n2y * depth)
    peak = (vx - (n1x + n2x) * .35 * depth, vy - (n1y + n2y) * .35 * depth)
    poly = offset_poly([(ax, ay), p1, peak, p2, (bx, by)], .06)
    ax, ay = poly[0]
    p1, peak, p2, (bx, by) = poly[1], poly[2], poly[3], poly[4]
    flanks = [((ax, ay), p1), (p1, peak), (peak, p2), (p2, (bx, by))]
    # battered mass in three weathered bands
    for zz0, zz1, mat in ((-100.0, -40.0, dark), (-40.0, 4.0, mid),
                          (4.0, 12.0, stone), (12.0, z1, light)):
        prism_auto(m, poly, zz0, zz1, mat)
    top = shrink_poly(poly, .06)
    prism_auto(m, top, z1, z1 + .6, dress)
    # cordons and casemate bays on the two outward faces
    if lod < 2:
        for zz, out in (((4.0, .45), (12.0, .45)) if lod == 0
                         else ((4.0, .45),)):
            for a, b in flanks:
                dx, dy = b[0] - a[0], b[1] - a[1]
                ln = math.hypot(dx, dy)
                if ln < 1.5:
                    continue
                nx, ny = dy / ln, -dx / ln
                flat_cordon(m, a, b, nx, ny, zz, dress, dark)
    if lod == 0:
        for a, b in flanks:
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy)
            if ln < 5.0:
                continue
            nx, ny = dy / ln, -dx / ln
            count = max(1, round(ln / 9.0))
            for k in range(count):
                t = (k + .5) / count
                cx, cy = a[0] + dx*t, a[1] + dy*t
                for zz in (5.4, 13.6):
                    arch_bay(m, cx, cy, zz, 2.1, 3.3, nx, ny, stone, dress,
                             dark, lod)
    if lod < 2:
        # parapet along the outer faces
        for a, b in flanks:
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy)
            if ln < 1.0:
                continue
            nx, ny = dy / ln, -dx / ln
            m.add([(a[0] - nx*.2, a[1] - ny*.2, z1 + .6),
                   (b[0] - nx*.2, b[1] - ny*.2, z1 + .6),
                   (b[0] - nx*.2, b[1] - ny*.2, z1 + 1.5),
                   (a[0] - nx*.2, a[1] - ny*.2, z1 + 1.5)],
                  [(0, 1, 2, 3)], light)


def tower(m, cx, cy, r, z0, top, roof_z, stone, mid, dress, dark, roof_mat,
          lod, *, sides=8):
    ring = [(cx + r * math.cos(math.tau * i / sides + math.pi / sides),
             cy + r * math.sin(math.tau * i / sides + math.pi / sides))
            for i in range(sides)]
    m.prism([(x, y, z0) for x, y in ring], [(x, y, top) for x, y in ring],
            stone)
    # battered plinth and cordons
    m.prism([(cx + r*1.006*math.cos(math.tau*i/sides + math.pi/sides),
              cy + r*1.006*math.sin(math.tau*i/sides + math.pi/sides), z0)
             for i in range(sides)],
            [(cx + r*1.006*math.cos(math.tau*i/sides + math.pi/sides),
              cy + r*1.006*math.sin(math.tau*i/sides + math.pi/sides), z0+8)
             for i in range(sides)], mid)
    for zz in (top - 2.2,):
        m.prism([(cx + r*1.006*math.cos(math.tau*i/sides + math.pi/sides),
                  cy + r*1.006*math.sin(math.tau*i/sides + math.pi/sides), zz)
                 for i in range(sides)],
                [(cx + r*1.006*math.cos(math.tau*i/sides + math.pi/sides),
                  cy + r*1.006*math.sin(math.tau*i/sides + math.pi/sides),
                  zz+.30) for i in range(sides)], dress)
    m.add([(x, y, top) for x, y in ring] + [(cx, cy, top + .8)],
          [(i, (i + 1) % sides, sides) for i in range(sides)], dress)
    m.add([(x, y, top + .8) for x, y in ring] + [(cx, cy, roof_z)],
          [(i, (i + 1) % sides, sides) for i in range(sides)], roof_mat)


def build(mesh, lod):
    stone = material("Vauban limestone", (.145, .135, .115), .94)
    light = material("Sunlit cut limestone", (.185, .172, .147), .92)
    mid = material("Weathered limestone", (.112, .104, .089), .95)
    dark = material("Damp and soot-dark masonry", (.070, .065, .056), .96)
    dress = material("Cut stone dressings", (.205, .190, .162), .90)
    roof = material("Dark slate", (.045, .050, .058), .84)
    recess = material("Recesses", (.012, .012, .012), .98)
    turf = material("Parade ground turf", (.195, .245, .118), .97)
    gravel = material("Gravel walk", (.235, .215, .175), .96)
    wood = material("Well head timber", (.085, .062, .042), .93)
    m = mesh

    prism_ring(m, RING, BASE, BASE + .1, turf)

    # Rampart band: 5 m thick, carrying 100 m of scarp.
    wall_band(m, RING, stone, light, mid, dark, dress, lod)

    # Vauban bastions projecting from the curtain on the long fronts.
    for index in (8, 33, 56, 88, 108):
        outward_bastion(m, RING, index, 14.0, BASE, WALL_TOP, stone, mid,
                        light, dress, dark, lod)

    # Three bastion towers on the salients (silhouette markers).
    for cx, cy, r, roof_h in ((-305.0, 130.0, 9.0, 24.0),
                              (-300.0, -60.0, 8.0, 22.0),
                              (250.0, 50.0, 10.0, 26.0)):
        tower(m, cx, cy, r, BASE, WALL_TOP + 4.0, roof_h, stone, mid, dress,
              recess, roof, lod, sides=8)

    # Front Royal gatehouse on the east front.
    gx, gy = 278.0, -6.0
    box(m, gx - 14, gy - 9, gx + 14, gy + 9, BASE, 24.0, stone)
    for zz in (5.0, 15.0, 22.6):
        box(m, gx - 14.35, gy - 9.35, gx + 14.35, gy + 9.35, zz, zz + .38,
            dress)
    box(m, gx - 14.5, gy - 9.5, gx + 14.5, gy + 9.5, 22.6, 24.0, dress)
    for sy in (-1, 1):
        tower(m, gx + 10, gy + sy * 7, 3.4, BASE, 26.0, 31.0, stone, mid,
              dress, recess, roof, lod, sides=6)
    if lod < 2:
        arch_bay(m, gx, gy + 9.15, 0.2, 7.0, 9.5, 0, 1, stone, dress,
                 recess, lod)
        # machicolation corbels under the cornice
        for x in range(-12, 13, 3):
            box(m, gx + x - .32, gy + 9.45, gx + x + .32, gy + 9.95,
                21.7, 22.6, dress)
        box(m, gx - 5, gy + 9.5, gx + 5, gy + 9.9, 12.0, 12.3, dress)

    # Chapel Saint-Étienne and its bell tower on the high western half.
    cx, cy = -215.0, 5.0
    box(m, cx - 16, cy - 8, cx + 16, cy + 8, -25.0, 13.0, stone)
    gable_x(m, cx - 16.4, cx + 16.4, cy - 8.4, cy + 8.4, 13.0, 18.0, roof)
    for zz in (4.0, 9.5):
        box(m, cx - 16.2, cy - 8.2, cx + 16.2, cy + 8.2, zz, zz + .30,
            dress)
    for x in (cx - 13.0, cx - 5.5, cx + 2.0):
        for sy in (-1, 1):
            box(m, x - .7, cy + sy*8.1 - .3, x + .7, cy + sy*8.1 + .3, -2.0,
                10.5, mid)
    tower(m, cx + 12, cy, 4.2, -25.0, 26.0, 31.0, stone, mid, dress, recess,
          roof, lod, sides=8)
    if lod < 2:
        for x in (cx - 10, cx - 2, cx + 6):
            for sy in (-1, 1):
                arch_bay(m, x, cy + sy * 8.05, 4.0, 1.8, 4.2, 0, sy, stone,
                         dress, recess, lod)
        for face, (nx, ny) in (("S", (0, -1)), ("N", (0, 1))):
            arch_bay(m, cx, cy + ny*8.05, 5.0, 3.2, 5.5, 0, ny, stone,
                     dress, recess, lod)

    # Two barracks ranges and the officers' pavilion.
    for x0, x1, y0, y1, top in ((-190.0, -130.0, -52.0, -38.0, 13.0),
                                (-190.0, -130.0, 40.0, 54.0, 13.0),
                                (-120.0, -96.0, -8.0, 8.0, 15.0)):
        box(m, x0, y0, x1, y1, -25.0, top, stone)
        gable_x(m, x0 - .3, x1 + .3, y0 - .3, y1 + .3, top, top + 4.2, roof)
        for zz in (3.0, 7.0, top - 1.0):
            box(m, x0 - .15, y0 - .15, x1 + .15, y1 + .15, zz, zz + .28,
                dress)
        for qx in (x0, x1):
            for qy in (y0, y1):
                box(m, qx - .45, qy - .45, qx + .45, qy + .45, 0.0, top + .2,
                    dress)
        if lod < 2:
            for x in range(round(x0 + 4), round(x1 - 2), 6):
                for sy in (-1, 1):
                    yy = y0 if sy < 0 else y1
                    arch_bay(m, x, yy + sy * .04, 1.6, 1.5, 3.6, 0, sy, stone,
                             dress, recess, lod)

    # Parade ground: graded turf with raised period walkways, curbs, steps
    # and the central cistern wellhead, all inside the mapped ring.
    box(m, -275.0, -30.0, -140.0, 32.0, -10.0, 0.0, turf)
    if lod < 2:
        # east-west walk south of the chapel
        box(m, -272.0, -12.0, -142.0, -8.5, 0.0, .22, gravel)
        box(m, -272.0, -12.3, -142.0, -12.0, .22, .40, dress)
        box(m, -272.0, -8.5, -142.0, -8.2, .22, .40, dress)
        # north-south walk east of the chapel
        box(m, -164.0, -27.0, -159.5, 29.0, 0.0, .22, gravel)
        box(m, -164.3, -27.0, -164.0, 29.0, .22, .40, dress)
        box(m, -159.5, -27.0, -159.2, 29.0, .22, .40, dress)
        # steps at the walk ends
        for k in range(3):
            box(m, -272.0 + k*.9, -12.3, -271.1 + k*.9, -8.2, 0.0,
                .22 - k*.07, dress)
            box(m, -164.3, -27.0 + k*.9, -159.2, -26.1 + k*.9, 0.0,
                .22 - k*.07, dress)
    if lod == 0:
        # paved central plaza and the cistern wellhead
        prism_auto(m, [(cx + 9.0*math.cos(math.pi/8 + math.tau*i/8),
                        -10.5 + 9.0*math.sin(math.pi/8 + math.tau*i/8))
                       for i in range(8)], 0.0, .16, gravel)
        for i in range(8):
            a = math.pi/8 + math.tau*i/8
            b = math.pi/8 + math.tau*(i+1)/8
            m.beam((cx + 9.0*math.cos(a), -10.5 + 9.0*math.sin(a), .16),
                   (cx + 9.0*math.cos(b), -10.5 + 9.0*math.sin(b), .16),
                   .28, dress)
        well_x, well_y = cx, -10.5
        ring = [(well_x + 2.35*math.cos(math.pi/8 + math.tau*i/8),
                 well_y + 2.35*math.sin(math.pi/8 + math.tau*i/8))
                for i in range(8)]
        m.prism([(x, y, 0.16) for x, y in ring],
                [(x, y, 1.15) for x, y in ring], stone)
        m.prism([(x, y, 1.15) for x, y in ring],
                [(x, y, 1.30) for x, y in ring], dress)
        m.prism([(well_x + 1.55*math.cos(math.pi/8 + math.tau*i/8),
                  well_y + 1.55*math.sin(math.pi/8 + math.tau*i/8), 1.31)
                 for i in range(8)],
                [(well_x + 1.55*math.cos(math.pi/8 + math.tau*i/8),
                  well_y + 1.55*math.sin(math.pi/8 + math.tau*i/8), 1.33)
                 for i in range(8)], recess)
        if lod == 0:
            for sx in (-1.7, 1.7):
                box(m, well_x + sx - .11, well_y - .11, well_x + sx + .11,
                    well_y + .11, 1.3, 3.3, wood)
            box(m, well_x - 1.85, well_y - .12, well_x + 1.85, well_y + .12,
                3.25, 3.45, wood)
            m.beam((well_x, well_y, 3.3), (well_x, well_y, 1.45), .08, wood)


if __name__ == "__main__":
    export("besancon-citadelle", SIZE, build, grade=(-205.4, -107.7))
