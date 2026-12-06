"""Esztergom Basilica on Castle Hill (spec 0010 R24).

The Hungarian primatial see church (way/77102132 in the pinned Hungary
extract): a 120 x 45 m classicist bar (Wikipedia infobox: 118 m long,
49 m wide, built 1822-1869 by Kuehnel/Packh/Hild) with transept arms and
two annex tabs mapped in the OSM ring, a 33.5 m domed crossing, the
columned portico and the two side towers with small domes at the
east-northeast facade (Wikipedia: "main facade faces east"), and the
castle-hill enclosure wall zigzagging below the apse end as context.
Heights: dome cross 100 m above the outside (Wikipedia/VisitEsztergom),
side-tower domes read from photograph proportions (estimated ~36 m).
1944 state: the intact 1869 form; the bombing damage Wikipedia records
for the colonnade and cupola was repaired in the post-war restoration,
so the 1944 silhouette equals the modelled one (Fortepan 132050, 1940).

Ground: the sampled terrain (HeightSource, hungary-slovakia-1944) is flat
(+/-3 m) under the bar and falls to -15 m west under the hill slope, so
the church seats on footings 12 m below its centre grade and the context
wall follows the fitted west-slope plane z = 0.35x + 9.8.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face
from landmark_mesh import export, material
from masonry import column, dome, pediment

SIZE = (120.1, 97.3)         # the ring's oriented envelope (model_placement)
BASE = -12.0                 # footings; ground -4..+3 m under the bar
EAVE = 12.0

# way/77102132 in the ring's oriented-envelope frame (origin = envelope
# centre, +X towards the ENE facade, bearing 45.1 deg), metres.
RING = [(-60.0, 21.7), (-60.0, -23.3), (21.7, -23.2), (21.7, -26.7),
        (21.7, -33.7), (21.7, -36.7), (20.4, -38.2), (20.9, -47.5),
        (22.6, -48.7), (32.1, -48.4), (33.9, -46.4), (33.8, -37.5),
        (32.4, -36.7), (32.4, -33.8), (32.4, -26.8), (32.4, -23.2),
        (60.0, -23.3), (60.0, -14.0), (60.0, 1.5), (60.0, 21.8),
        (32.2, 21.9), (32.1, 24.8), (32.2, 32.0), (32.2, 35.5),
        (33.8, 36.9), (34.0, 46.8), (31.5, 48.7), (21.6, 48.5),
        (19.7, 46.6), (19.7, 37.2), (21.0, 35.5), (21.2, 32.2),
        (21.1, 25.0), (21.0, 21.5)]

DOME_X = 27.0                # crossing centre (transept tabs span x 20..34)
DRUM_R = 16.75               # Wikipedia: dome diameter 33.5 m outer
DRUM_TOP = 78.0
APEX = 100.0                 # cross above the dome sphere (Wikipedia)


def central_dome(m, lod, c):
    """Tall drum, hemispherical dome, lantern and cross to 100 m."""
    sides = (20, 12, 8)[lod]
    c.round_stage(DOME_X, 0.0, [(18.0, DRUM_R + 1.2), (24.0, DRUM_R)],
                  c.plaster, sides)
    c.round_stage(DOME_X, 0.0, [(24.0, DRUM_R), (DRUM_TOP, DRUM_R)],
                  c.plaster, sides)
    if lod < 2:
        # Drum pilasters and the window band under the cornice.
        for i in range(16 if lod == 0 else 8):
            a = math.tau*i/(16 if lod == 0 else 8)
            px, py = DOME_X + math.cos(a)*(DRUM_R + .2), math.sin(a)*(DRUM_R + .2)
            m.block(px, py, 26.0, .9, .9, 44.0, c.trim)
        for i in range(12):
            a = math.tau*i/12
            fi = face(DOME_X + math.cos(a)*(DRUM_R + .1),
                      math.sin(a)*(DRUM_R + .1), 0, math.cos(a), math.sin(a))
            c.window(fi, 0.0, 58.0, 2.6, 12.0, pane=c.dark)
    c.round_stage(DOME_X, 0.0, [(DRUM_TOP - 1.0, DRUM_R + 1.4),
                                (DRUM_TOP + 1.0, DRUM_R + 1.4)], c.trim, sides)
    dome(m, DOME_X, 0.0, DRUM_TOP, DRUM_R, 16.75, c.lead, c.trim, lod,
         ribs=16)
    top = DRUM_TOP + 16.75
    c.round_stage(DOME_X, 0.0, [(top - .5, 2.2), (top + 2.5, 1.6)], c.plaster, 8)
    m.beam((DOME_X, 0.0, top + 2.0), (DOME_X, 0.0, APEX), .35, c.trim, sides=6)


def facade(m, lod, c):
    """Columned portico with pediment and the two side-tower domes."""
    if lod < 2:
        # Podium, six-column porch in front of the facade plane (x = 60).
        m.block(64.0, 0.0, -6.0, 8.0, 20.0, 6.0, c.trim)
        for i in range(6):
            y = -7.5 + i*3.0
            column(m, 66.0, y, 0.0, 10.5, .75, c.trim, c.trim, lod)
        m.block(63.5, 0.0, 10.5, 7.0, 19.0, 2.5, c.trim)      # entablature
        # Pediment: triangular prism over the porch, facing +X.
        f = face(60.0, 0.0, 13.0, 1, 0)
        pediment(m, f, 9.5, 0.0, 4.0, c.trim, c.trim, 7.0)
        # Steps down to the terrace.
        for i in range(1, 4):
            m.block(68.0 + i*1.2, 0.0, -1.2*i, 2.4, 16.0, 1.2, c.trim)
    # Side towers: square bodies at the facade corners, small domes on top.
    for sy in (-1, 1):
        x, y = 55.0, sy*17.0
        c.stage(x, y, 10.0, 10.0, BASE, 28.0, corners=False)
        c.round_stage(x, y, [(28.0, 5.6), (30.5, 5.2)], c.trim, (12, 8, 6)[lod])
        dome(m, x, y, 30.5, 5.2, 5.0, c.lead, c.trim, lod, ribs=8)
        m.beam((x, y, 35.0), (x, y, 38.0), .22, c.trim, sides=6)


def hill_walls(m, lod, c):
    """The castle-hill enclosure zigzag below the apse end (context)."""
    pts = [(-56.0, -24.0), (-62.0, -12.0), (-60.0, 0.0),
           (-64.0, 12.0), (-62.0, 24.0)]
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        mx, my = (xa + xb)/2, (ya + yb)/2
        ang = math.atan2(yb - ya, xb - xa)
        ca, sa = math.cos(ang), math.sin(ang)
        length = math.hypot(xb - xa, yb - ya) + 1.5
        ground = 0.35*mx + 9.8          # fitted west-slope plane
        plan = [(mx + dx*ca - dy*sa, my + dx*sa + dy*ca) for dx, dy in
                ((-length/2, -1.3), (length/2, -1.3),
                 (length/2, 1.3), (-length/2, 1.3))]
        m.prism([(x, y, ground - 7.0) for x, y in plan],
                [(x, y, ground + 5.5) for x, y in plan], c.rock)


def basilica(m, lod, c):
    ring = RING[::-1]          # Mesh.prism caps assume counter-clockwise
    m.prism([(x, y, BASE) for x, y in ring],
            [(x, y, EAVE) for x, y in ring], c.wall)
    if lod < 2:
        # Classical pilaster strips and arched windows on both long walls.
        for sy in (1, -1):
            f = face(0.0, sy*22.9, 0, 0, sy)
            for i in range(11):
                u = -55.0 + i*10.5
                if 18.0 < u < 36.0:
                    continue           # transept arms interrupt the wall
                c.window(f, u, 3.0, 2.2, 6.5, pane=c.dark)
                m.block(u, sy*23.1, 2.0, 1.1, .6, 10.0, c.trim)
    # Roofs: shallow nave and choir gables along +X, higher transept gable.
    c.gable(-58.0, 19.0, 0.0, 44.0, EAVE, 17.0, hips=2.0, mat=c.lead)
    c.gable(35.0, 58.0, 0.0, 44.0, EAVE, 17.0, hips=2.0, mat=c.lead)
    c.gable(-48.7, 48.7, 27.0, 16.0, EAVE, 20.0, hips=2.0, mat=c.lead,
            cross=True)
    central_dome(m, lod, c)
    facade(m, lod, c)


def build(mesh, lod):
    c = Church(mesh, lod, stone=(.66, .64, .58), trim=(.76, .74, .68),
               roof=(.30, .31, .32), base=BASE)
    c.plaster = material("Basilica plaster", (.78, .76, .70), .88)
    c.lead = material("Grey dome lead", (.42, .45, .45), .70, .10)
    c.rock = material("Hill rock", (.40, .37, .30), .96)
    basilica(mesh, lod, c)
    hill_walls(mesh, lod, c)


if __name__ == "__main__":
    export("esztergom-basilica", SIZE, build)