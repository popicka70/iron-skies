"""Matthias Church and the Fishermen's Bastion, Budapest (spec 0010 R24).

Two structures on the Buda castle ridge read as one skyline ensemble: Schulek
Frigyes' neo-Gothic rebuild of the Matthias Church (1874-96, way/37135081 in
the pinned Hungary extract; the 63.2 x 41.8 m oriented envelope bears 51.9 deg,
+X towards the apse) with its 76.6 m spired tower (OSM ways/1456696049,
1547492585/86 height tags 60/76.57/65) and the glazed Zsolnai diamond roof;
and behind it, over the slope to the Danube, the neo-Romanesque Fishermen's
Bastion terrace (1895-1902) with its white arcades and conical turrets.  The
Bastion is not mapped as a building in the pinned extract (only its steps and
retaining walls are), so its footprint is authored from the checked photographs
and the step/way traces; the toml ring is the church way and the fit is
reported with that explanation.

Checked photographs (docs/art/landmark-references.md): Perituss CC0
"Matthias Church 2014 01/02" (tower stage profile, pale stone, green-gold
diamond roof), Christo CC0 "Budapest, Budai Vár, Mátyás-templom, 2/5/8"
(nave and aisle roofs, ridge spirelets), Alex Proimos CC BY 2.0 (diamond tile
pattern, gable pinnacles), Nemethy 1876 PD plan (hall-church plan with side
chapel range); Klösz PD fortepan 82649 and Perituss CC0 "Fisherman's Bastion
2014" (arcade band, conical turrets, gate tower pair), Brian Adamson CC BY 2.0
(turret cone profile).  Heights: tower apex 76.57 m (OSM height tag); nave
ridge 27 m and aisle eaves 11 m read off the plan and the OSM building:part
height tags (20-24 m parts, 35 m pyramidal part over the choir).

Ground: the sampled terrain (tools/mapgen HeightSource, hungary-slovakia-1944)
falls from +2 m at the tower end to -11 m at the apse and to -15..-27 m under
the Bastion slope, so the church seats on footings 14 m below its centre grade
and the Bastion on a rock-coloured podium skirt below its own sampled ground
(Krumlov round-2 solution).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face, pinnacle
from landmark_mesh import export, material
from masonry import silhouette_spire

SIZE = (63.2, 41.8)          # the church ring's oriented envelope (model_placement)
BASE = -14.0                 # footings below grade; sampled ground +2..-11 m
                             # over the ring (HeightSource sample, 20 m grid)

# way/37135081 in the ring's oriented-envelope frame (origin = envelope centre,
# +X along the long edge towards the apse, bearing 51.9 deg), metres, rounded.
RING = [(-21.9, 15.7), (-21.9, 20.9), (-18.3, 20.9), (2.2, 20.8), (11.7, 20.9),
        (17.7, 20.8), (26.5, 20.9), (28.5, 19.2), (28.5, 16.2), (26.6, 14.5),
        (25.0, 14.5), (25.1, 6.2), (27.4, 5.6), (29.6, 4.3), (31.0, 2.2),
        (31.6, -0.4), (31.0, -2.9), (29.6, -5.0), (27.5, -6.5), (25.0, -7.0),
        (18.9, -7.1), (18.9, -13.5), (12.9, -13.5), (12.9, -14.4),
        (-14.7, -14.4), (-14.6, -20.1), (-14.6, -20.9), (-18.4, -20.8),
        (-22.1, -20.8), (-22.1, -14.3), (-24.3, -14.9), (-28.4, -14.9),
        (-31.6, -14.9), (-31.5, -11.9), (-31.4, -7.7), (-31.2, -1.0),
        (-31.2, 3.5), (-31.3, 14.0), (-26.1, 14.0), (-26.1, 15.6),
        (-25.0, 16.7), (-23.0, 16.7)]

AISLE_EAVE = 11.0
NAVE_EAVE = 19.0
NAVE_PEAK = 27.0
TOWER = (-26.7, -10.3)
TOWER_APEX = 76.6

# The Bastion terrace, authored from the photographs and the pinned OSM step
# and retaining-wall traces (frame: metres from the church envelope centre,
# +X towards the apse): the terrace rectangle spans x 74..126, y -12..60
# (retaining walls 1308611889-92, 1465718349/50, 352827461; the Schulék steps
# climb its south end and the statue of St George stands at its south-west
# corner).  The sampled ground under it falls from -15 m at its west edge to
# -27 m at the river side, so the terrace is a built podium: deck at -13 m and
# a rock skirt to -30 m, buried below the slope on every side.
BASTION = dict(x0=74.0, x1=126.0, y0=-12.0, y1=60.0, deck=-13.0,
               parapet=-7.5, turrets=7)


def church(m, lod, c):
    """The hall church: ring band, nave and aisle roofs, tower, apse."""
    ring = RING[::-1]          # Mesh.prism caps assume counter-clockwise
    m.prism([(x, y, BASE) for x, y in ring],
            [(x, y, AISLE_EAVE) for x, y in ring], c.wall)
    if lod < 2:
        # cornice course under the nave roof
        m.block(2.0, 4.0, AISLE_EAVE - .6, 40.0, 24.0, .5, c.trim)

    # Nave core: hall-church block between the aisles, gable along +X.
    c.gable(-16.0, 24.0, 4.0, 22.0, AISLE_EAVE, NAVE_PEAK, hips=5.0,
            mat=c.tile)
    # Aisle roofs: low gables along the north and south bands.
    c.gable(-18.0, 26.0, 17.7, 6.4, AISLE_EAVE, 14.6, hips=3.0,
            mat=c.tile)
    c.gable(-14.0, 12.5, -10.8, 7.2, AISLE_EAVE, 14.6, hips=3.0,
            mat=c.tile)
    # South-west chapel range (around the tower) gets its own gable.
    c.gable(-22.0, -14.6, -17.6, 6.4, AISLE_EAVE, 14.6, hips=2.5,
            mat=c.tile)

    if lod < 2:
        # Buttress pilasters on the aisle walls between the window bays.
        for x in range(-16, 26, 6):
            m.block(float(x), 21.2, BASE, 1.3, .9, AISLE_EAVE + 1.5 - BASE,
                    c.trim)
        for x in range(-12, 13, 5):
            m.block(float(x), -14.8, BASE, 1.3, .9, AISLE_EAVE + 1.5 - BASE,
                    c.trim)
        # Clerestory and aisle lancets (Proimos: tall lancet windows both sides).
        for sign, ywall in ((1, 20.9), (-1, -14.4)):
            f = face(0.0, ywall, 0, 0, sign)
            for i in range(7):
                u = -15.0 + i*5.6
                c.window(f, u, 3.0, 1.7, 6.0)
        fn = face(0.0, 15.0, 0, 0, 1)
        fs = face(0.0, -7.0, 0, 0, -1)
        for i in range(6):
            u = -12.0 + i*6.0
            c.window(fn, u, 15.2, 1.5, 4.6)
            c.window(fs, u, 15.2, 1.5, 4.6)
        # Ridge spirelets and gable pinnacles (Proimos/Nemethy photos).
        for x in (-14.0, -2.0, 10.0, 20.0):
            pinnacle(m, x, 4.0, NAVE_PEAK - .3, 1.7, 4.6, c.trim, lod,
                     ornate=False)
        for x, y in ((-18.0, 20.9), (26.5, 20.9), (-14.0, -14.4), (12.9, -14.4)):
            pinnacle(m, x, y, AISLE_EAVE, 1.4, 4.0, c.trim, lod, ornate=False)

    # Apse: polygonal wall band already extruded; cap the rounded east end with
    # its own half-cone (separate roof, no folded band - Hluboka lesson).
    apse = [(25.1, 6.2), (27.4, 5.6), (29.6, 4.3), (31.0, 2.2), (31.6, -0.4),
            (31.0, -2.9), (29.6, -5.0), (27.5, -6.5), (25.0, -7.0)][::-1]
    m.prism([(x, y, AISLE_EAVE) for x, y in apse],
            [(x, y, 16.0) for x, y in apse], c.wall)
    sides = (12, 8, 6)[lod]
    c.round_stage(26.5, -0.4, [(15.0, 6.4), (19.0, 4.8), (23.5, 1.0)],
                  c.tile, sides)

    # West front: tall portal recess and rose disc on the tower end.
    f = face(-31.6, -1.0, 0, -1, 0)
    if lod < 2:
        c.arch(f, 0.0, 0.0, 4.2, 9.5, pane=c.dark)
        c.window(f, 0.0, 13.0, 3.4, 3.4, lights=1, pane=c.dark)

    tower(m, lod, c)


def tower(m, lod, c):
    """The 76.6 m spired tower: square stage, octagonal belfry, openwork spire."""
    x, y = TOWER
    w = 9.9
    c.stage(x, y, w, w, BASE, 30.0, window=(20.0, 3.0, 2), bands=(14.0,))
    if lod == 2:
        silhouette_spire(m, x, y, 30.0, TOWER_APEX, w*.46, w*.16, c.roof)
        return
    # Belfry stage: octagonal with tall lancet openings.
    c.round_stage(x, y, [(30.0, w*.46), (34.0, w*.44), (46.0, w*.40)],
                  c.wall, 8)
    for i in range(8):
        a = math.tau*i/8 + math.pi/8
        f = face(x + math.cos(a)*w*.42, y + math.sin(a)*w*.42, 0,
                 math.cos(a), math.sin(a))
        c.arch(f, 0.0, 34.0, 2.6, 9.0, pane=c.dark)
    # Corner pinnacles at the belfry shoulder.
    for i in (-1, 1):
        for j in (-1, 1):
            pinnacle(m, x + i*w*.52, y + j*w*.52, 29.0, 1.5, 9.0, c.trim, lod)
    # Spire: octagonal pyramid with a concave step, finial to 76.6 m.
    c.round_stage(x, y, [(46.0, w*.44), (50.0, w*.40), (58.0, w*.26),
                         (68.0, w*.12), (TOWER_APEX - 1.0, .18)], c.roof, 8)
    if lod == 0:
        for i in range(4):
            a = math.tau*i/4 + math.pi/4
            m.beam((x + math.cos(a)*w*.40, y + math.sin(a)*w*.40, 46.5),
                   (x + math.cos(a)*w*.10, y + math.sin(a)*w*.10, 66.0),
                   .5, c.trim, sides=4)


def bastion(m, lod, c):
    """The neo-Romanesque terrace: arcade wall, seven turrets, gate towers."""
    b = BASTION
    x0, x1, y0, y1 = b["x0"], b["x1"], b["y0"], b["y1"]
    deck, top = b["deck"], b["parapet"]
    sides = (12, 8, 6)[lod]

    # Rock-coloured podium skirt below the sampled slope (hidden by terrain).
    m.block((x0 + x1)/2, (y0 + y1)/2, -30.0, x1 - x0 + 4, y1 - y0 + 4,
            30.0 + deck, c.rock)
    # Paved terrace floor (photos show paved walks, not an open pit).
    m.block((x0 + x1)/2, (y0 + y1)/2, deck, x1 - x0, y1 - y0, .3, c.pave)
    # River-side (east) arcade wall with parapet; projecting piers and dark
    # arch recesses between them carry the arcade rhythm (Kloesz/Perituss).
    m.block(x1 - 1.2, (y0 + y1)/2, deck, 2.4, y1 - y0, top - deck, c.plaster)
    m.block(x1 - 1.3, (y0 + y1)/2, top, 2.8, y1 - y0, .9, c.trim)
    if lod < 2:
        fe = face(x1, (y0 + y1)/2, 0, 1, 0)
        for i in range(9):
            y = y0 + 3 + (y1 - y0 - 6)*i/8
            m.block(x1 + .1, y, deck, 1.0, 1.0, top - deck, c.trim)
            if i < 8:
                c.arch(fe, y - (y0 + y1)/2, deck + .2, 3.6,
                       top - deck - 1.0, pane=c.dark)
    # North, south and (gated) west terrace walls.
    m.block((x0 + x1)/2, y1 - 1.2, deck, x1 - x0, 2.4, top - deck + .5, c.plaster)
    m.block((x0 + x1)/2, y0 + 1.2, deck, x1 - x0, 2.4, top - deck + .5, c.plaster)
    for ya, yb in ((y0, 6.0), (16.0, y1)):
        m.block(x0 + 1.2, (ya + yb)/2, deck, 2.4, yb - ya, top - deck, c.plaster)

    # Seven conical turrets on the river-side edge (brief: seven turrets).
    # Every photograph shows the Bastion in white stone, cones included.
    for i in range(b["turrets"]):
        y = y0 + 6 + (y1 - y0 - 12)*i/(b["turrets"] - 1)
        tx, ty = x1 + .6, y
        h = deck + 11.0 + 2.0*(i % 3)
        c.round_stage(tx, ty, [(deck, 2.6), (h, 2.4), (h + 1.0, 2.6)],
                      c.plaster, sides)
        c.round_stage(tx, ty, [(h + 1.0, 2.9), (h + 7.0, .2)], c.shade, sides)

    # Gate tower pair at the south end, flanking the stair from the square.
    for gx in (x0 + 26.0, x0 + 38.0):
        c.round_stage(gx, y0 + 1.0, [(deck, 2.2), (deck + 14.0, 2.0)],
                      c.plaster, sides)
        c.round_stage(gx, y0 + 1.0, [(deck + 14.0, 2.4), (deck + 20.0, .2)],
                      c.shade, sides)


def build(mesh, lod):
    c = Church(mesh, lod, stone=(.58, .545, .46), trim=(.70, .66, .56),
               roof=(.055, .16, .115), base=BASE)
    c.tile = material("Zsolnai diamond tile", (.075, .21, .14), .55, .10)
    # The Bastion is whitewashed neo-Romanesque: plaster walls, stone cones.
    c.plaster = material("Bastion plaster", (.74, .72, .67), .90)
    c.shade = material("Bastion cone stone", (.60, .575, .52), .88)
    c.pave = material("Bastion paving", (.50, .47, .42), .94)
    c.rock = material("Hill rock", (.34, .31, .25), .96)
    church(mesh, lod, c)
    bastion(mesh, lod, c)


if __name__ == "__main__":
    export("matthias-bastion", SIZE, build)