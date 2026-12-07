"""Uspenski Cathedral (spec 0010 R29, Finland batch).

Aleksei Gornostayev's Russian-revival cathedral on the Katajanokka hill,
consecrated 25 October 1868 (parish hos.fi: central cupola 33 m high,
thirteen gilded domes; OSM way/15242921: brick, copper roof, start_date
1868). The pinned ring is an irregular 890 m2 footprint (44.8 x 34.7 m
oriented envelope): the square nave with its trefoil apse lobes on +Y, the
low annex wing on +X and buttress tabs on the -X/-Y walls. The model
extrudes the ring itself so the fitted plan keeps its IoU, and adds the
signature skyline read from the CC0/CC BY photographs: central brick drum
under a verdigris octagonal tent with a gilded onion to 33.5 m, four corner
brick turrets with green spires and gilded onions, two gilded cupolas over
the side apse lobes, the two-arch porch on granite columns with a gabled
brick front and oculus, round-arched windows with grey stone surrounds and
blind medallions (the 2026 winter view confirms the silhouette is unchanged
in the 1944 state).

Frame: the ring in model_placement's oriented-envelope frame (origin =
envelope centroid, +X at bearing 151.4 deg, +Y at bearing 61.4 deg), so the
extruded plan round-trips through check_fit. Ground: the Katajanokka rock
terrace is taken as z=0; the granite plinth runs 4 m below it. The separate
bell tower is another OSM object and is not part of this model.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from gothic import face
from landmark_mesh import export, material
from masonry import section

SIZE = (44.838, 34.743)  # the ring's oriented envelope (model_placement)
BASE = -4.0              # granite plinth on the Katajanokka rock
EAVE = 12.5              # main nave cornice (well above the porch gable)
Nave_C = (-8.55, -2.75)  # centre of the square nave (crossing)

# way/15242921 about the envelope centroid in the placement frame
# (+X bearing 151.4 deg towards the annex, +Y bearing 61.4 deg apse side).
RING = [
    (-12.6, 12.2), (-12.2, 13.9), (-11.4, 15.3), (-10.2, 16.4),
    (-8.8, 17.1), (-7.2, 17.4), (-5.6, 17.1), (-4.2, 16.4),
    (-3.0, 15.3), (-2.2, 14.0), (-1.8, 12.3), (-1.0, 13.0),
    (0.0, 13.5), (1.1, 13.6), (2.1, 13.4), (3.1, 12.9),
    (3.9, 12.2), (4.4, 11.3), (4.6, 10.2), (4.6, 10.0),
    (5.3, 10.0), (5.3, 7.1), (5.0, 7.1), (4.5, 5.6),
    (7.3, 5.5), (7.2, 2.6), (5.6, 2.7), (5.6, -0.8),
    (6.6, -0.8), (6.6, -0.5), (10.8, -0.5), (10.8, -0.8),
    (12.5, -0.8), (12.5, -1.1), (15.2, -1.1), (15.2, -0.8),
    (16.3, -0.8), (16.3, -0.0), (21.8, -0.1), (21.8, -0.8),
    (22.4, -0.8), (22.4, -1.6), (21.8, -1.6), (21.8, -3.2),
    (21.8, -4.8), (22.4, -4.8), (22.4, -5.7), (21.8, -5.7),
    (21.8, -6.3), (16.2, -6.3), (16.2, -5.7), (15.2, -5.7),
    (15.2, -5.3), (12.5, -5.3), (12.5, -5.7), (10.8, -5.7),
    (10.8, -6.2), (8.8, -6.2), (6.6, -6.2), (6.6, -5.7),
    (5.6, -5.7), (5.6, -8.0), (7.4, -8.1), (7.3, -11.1),
    (5.0, -11.0), (5.0, -13.8), (5.3, -13.8), (5.3, -15.8),
    (3.2, -15.8), (3.3, -15.4), (1.0, -15.5), (1.1, -17.2),
    (-2.0, -17.2), (-2.0, -15.6), (-5.3, -15.5), (-6.8, -15.5),
    (-8.5, -15.5), (-13.0, -15.5), (-13.0, -17.4), (-15.9, -17.4),
    (-15.9, -15.4), (-17.9, -15.4), (-17.9, -15.8), (-20.5, -15.8),
    (-20.5, -13.7), (-20.1, -13.7), (-20.0, -11.0), (-22.4, -10.9),
    (-22.3, -8.0), (-20.9, -8.0), (-20.8, 3.0), (-22.4, 3.0),
    (-22.3, 6.0), (-20.2, 5.9), (-20.2, 7.5), (-20.6, 7.5),
    (-20.5, 9.3), (-20.5, 10.3), (-19.0, 10.2), (-18.8, 11.3),
    (-18.2, 12.2), (-17.5, 13.0), (-16.5, 13.5), (-15.4, 13.6),
    (-14.4, 13.4), (-13.4, 13.0),
]

TURRETS = [(-19.6, -13.2), (2.9, -13.2), (-19.6, 7.6), (2.9, 7.6)]
APSES = [(-15.4, 10.0), (1.1, 10.0)]   # side lobes carry gilded cupolas
MAIN_LOBE = (-7.2, 12.0)              # central lobe: plain verdigris hood


def onion(m, x, y, z, h, r, mat, lod):
    """Gilded onion dome: bulged profile on a short neck."""
    levels = [(z - .3, .30*r), (z, .45*r), (z + .22*h, r),
              (z + .50*h, .92*r), (z + .78*h, .50*r), (z + h, .12*r)]
    section(m, x, y, levels, mat, (12, 8, 6)[lod])


def tent(m, x, y, z, h, r, mat, lod, sides=8):
    """Verdigris tent roof with a slightly concave profile."""
    levels = [(z, r), (z + .45*h, .62*r), (z + .80*h, .30*r), (z + h, .05)]
    section(m, x, y, levels, mat, (sides, max(sides - 2, 4), 4)[lod])


def nave_roof(m, c, eave, peak, mat, seam, trim):
    """Hip roof over the nave ring corners (ring walls carry the eave)."""
    top = [(x, y, eave) for x, y in c]
    ends = [tuple((a+b)/2 for a, b in zip(c[i], c[j]))
            for i, j in ((0, 3), (1, 2))]
    ridge = [(x*.96+xx*.04, y*.96+yy*.04, peak)
             for (x, y), (xx, yy) in zip(ends, ends[::-1])]
    m.add([*top, *ridge], [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], mat)
    m.beam(*ridge, .16, seam)
    for i in range(4):
        m.beam(top[i], top[(i+1) % 4], .26, trim)


def turret(m, lod, c, x, y):
    m.block(x, y, 0.0, 3.6, 3.6, 17.0, c.brick)
    m.block(x, y, 16.2, 4.2, 4.2, .8, c.trim)
    tent(m, x, y, 17.0, 5.0, 2.6, c.verdigris, lod)
    onion(m, x, y, 21.7, 2.6, 1.0, c.gold, lod)
    c.cross(x, y, 24.3, 1.5, c.gold)


def apse_dome(m, lod, c, x, y):
    """Side-lobe cupola: brick drum, verdigris tent, gilded onion."""
    c.round_stage(x, y, [(EAVE, 2.3), (EAVE + 2.1, 2.1)], c.brick,
                  (10, 8, 6)[lod], phase=math.pi/10)
    tent(m, x, y, EAVE + 2.1, 4.4, 2.5, c.verdigris, lod)
    onion(m, x, y, EAVE + 6.2, 2.6, .85, c.gold, lod)
    c.cross(x, y, EAVE + 8.8, 1.3, c.gold)


def central(m, lod, c):
    """Square transition, octagonal drum, tent and gilded cupola to 33.5 m."""
    x, y = Nave_C
    m.block(x, y, EAVE - 1.0, 9.0, 9.0, 5.5, c.brick)
    if lod < 2:
        for dx in (-4.5, 4.5):
            for dy in (-4.5, 4.5):
                m.block(x+dx, y+dy, EAVE - 1.0, 1.0, 1.0, 5.5, c.trim)
    c.round_stage(x, y, [(17.0, 4.5), (23.5, 4.1)], c.brick,
                  (8, 6, 6)[lod], phase=math.pi/8)
    if lod < 2:
        for i in range(8):
            a = math.pi/8 + math.tau*i/8
            fi = face(x + math.cos(a)*4.2, y + math.sin(a)*4.2, 0,
                      math.cos(a), math.sin(a))
            c.arch(fi, 0.0, 18.6, 1.3, 3.6, pane=c.dark)
    c.round_stage(x, y, [(23.1, 4.7), (24.1, 4.7)], c.trim,
                  (8, 6, 6)[lod], phase=math.pi/8)
    tent(m, x, y, 24.1, 4.8, 4.5, c.verdigris, lod)
    onion(m, x, y, 28.5, 3.4, 1.5, c.gold, lod)
    c.cross(x, y, 31.9, 1.6, c.gold)


def porch(m, lod, c):
    """West-southwest entrance: two round arches on granite columns."""
    m.block(-3.0, -15.85, 0.0, 7.0, 2.7, 8.4, c.brick)
    m.block(-3.0, -15.85, 8.4, 7.4, 3.0, .5, c.trim)
    f = face(-3.0, -17.2, 0, 0, -1)
    for u in (-1.6, 1.6):
        c.arch(f, u, 0.3, 2.4, 5.0, pane=c.dark)
    c.rose(f, 0.0, 7.2, .7)
    for x in (-6.1, -3.0, 0.1):
        m.block(x, -17.5, 0.0, 1.4, 1.4, .7, c.granite)
        m.beam((x, -17.5, .7), (x, -17.5, 6.0), 1.0, c.granite, sides=12)
        m.block(x, -17.5, 6.0, 1.5, 1.5, .5, c.trim)
    # pediment across the porch: ridge perpendicular to the facade
    c.gable(-17.6, -14.6, -3.0, 7.4, 8.9, 11.4, cross=True, mat=c.verdigris)
    # buttress tab on the same wall (ring tab at x -15.9..-13.0)
    m.block(-14.45, -16.2, 0.0, 2.9, 2.4, 12.5, c.brick)
    m.block(-14.45, -16.2, 12.5, 3.2, 2.7, .4, c.trim)


def brick_details(m, lod, c):
    """Round-arched windows and blind medallions on the main walls."""
    fs = face(0.0, -15.5, 0, 0, -1)      # u = +x
    for u in (-19.5, -11.5):
        c.arch(fs, u, 2.6, 2.0, 5.4, pane=c.dark)
    if lod == 0:
        for u in (-15.5, -8.9):
            c.rose(fs, u, 10.6, .85)
    fw = face(-20.8, 0.0, 0, -1, 0)      # u = -y
    for u in (-8.0, -2.0, 4.0):
        c.arch(fw, u, 2.6, 2.0, 5.4, pane=c.dark)
    fe = face(5.3, 0.0, 0, 1, 0)         # u = +y
    for u in (-12.5, 2.5):
        c.arch(fe, u, 2.6, 2.0, 5.4, pane=c.dark)
    if lod < 2:  # corbel band under the eave, three walls
        m.block(-8.55, -15.35, EAVE - .6, 27.9, .35, .6, c.trim)
        m.block(-22.25, -2.75, EAVE - .6, .35, 25.5, .6, c.trim)
        m.block(5.15, -2.75, EAVE - .6, .35, 25.5, .6, c.trim)


def annex(m, lod, c):
    """Low wing on +X (walls come from the ring stage) with a green gable."""
    c.gable(5.6, 22.4, -3.4, 6.2, 7.0, 9.4, mat=c.verdigris)
    fs = face(14.0, -6.3, 0, 0, -1)
    for u in (-6.0, 0.0, 6.0):
        c.arch(fs, u, 2.2, 1.6, 3.6, pane=c.dark)


def build(mesh, lod):
    # Deep weathered rusty red-brown Finnish brick + patinated verdigris copper
    # (CC BY 2.0 Uspenski Cathedral in Katajanokka, Helsinki, Finland, 2024 June.jpg;
    # de-blued so Godot noon sun reads warm russet-brown brick, never pink).
    c = Masonry(mesh, lod, stone=(.175, .064, .032), trim=(.32, .305, .285),
                roof=(.14, .25, .21), base=BASE)
    c.brick = material("Uspenski red brick", (.175, .064, .032), .94)
    c.trim = material("Grey stone dressings", (.32, .305, .285), .90)
    c.granite = material("Porch granite", (.28, .265, .245), .92)
    c.verdigris = material("Verdigris tents", (.13, .24, .20), .62, .15)
    c.gold = material("Gilded domes", (.80, .62, .22), .35, .85)

    m = mesh
    m.prism([(x, y, BASE) for x, y in RING],
            [(x, y, 0.0) for x, y in RING], c.granite)
    # stage 1: whole footprint (nave + low annex wing) to the annex eave
    m.prism([(x, y, 0.0) for x, y in RING],
            [(x, y, 7.0) for x, y in RING], c.brick)
    # stage 2: the nave itself (ring clamped at the annex wall) to full eave
    nave = []
    for x, y in RING:
        p = (min(x, 5.6), y)
        if not nave or p != nave[-1]:
            nave.append(p)
    m.prism([(x, y, 7.0) for x, y in nave],
            [(x, y, EAVE) for x, y in nave], c.brick)
    band = [(x*1.015, y*1.015) for x, y in nave]
    m.prism([(x, y, EAVE) for x, y in nave],
            [(x, y, EAVE + .6) for x, y in band], c.trim)
    nave_roof(m, [(-20.9, -13.4), (5.6, -13.4), (5.6, 9.8), (-20.9, 9.8)],
              EAVE, 15.5, c.verdigris, c.seam, c.trim)
    tent(m, *MAIN_LOBE, 10.5, 4.6, 3.2, c.verdigris, lod, sides=10)
    for x, y in APSES:
        apse_dome(m, lod, c, x, y)
    for x, y in TURRETS:
        turret(m, lod, c, x, y)
    central(m, lod, c)
    porch(m, lod, c)
    annex(m, lod, c)
    brick_details(m, lod, c)


if __name__ == "__main__":
    export("uspenski-cathedral", SIZE, build)