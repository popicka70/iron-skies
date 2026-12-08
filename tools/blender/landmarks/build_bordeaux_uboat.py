"""Base sous-marine de Bordeaux: the 1941-43 U-boat bunker block.

The landmark is the measured 245 x 162 m pen block (see
`theatres/france-southwest-1944/landmarks.toml`), not the OSM way that also
covers the adjacent 28 x 73 m building.  It was built September 1941 - summer
1943: 11 pens and eight dry docks behind a 5.6 m thick burster-layer roof,
19 m to the top over the pens and 3.6 m lower over the rear servicing area
(uboat.net; BETASOM; battlefieldsww2.com; bunkersite.com).  The 1944 state is
the completed, undamaged block.

Frame: the manual box's model_placement frame (origin = box centre, +X bearing
315.30 deg along the basin, +Y inland).  The pen mouths face -Y, i.e. 225 deg
compass, onto the Bassin a flot at Bordeaux-Bacalan.

Round 2 (orchestrator review): the shared `pen` recipe rendered as a pale
hangar with white doors.  This authored shell is the concrete mass: dark
weathered grey-brown concrete (judged in the game capture), 11 recessed dark
pen mouths on the basin face, the stepped roof over pens and rear servicing
area, transverse roof beams and a wet waterline band.

Round 3 (model-only polish, wave 12A): the mouths are deeper (7 m) with dark
splayed jambs, soffits and floors so they read as real openings; the concrete
piers carry vertical construction joints and a shadowed lintel course; the
Fangrost beams are a two-chord truss with posts instead of flat rails; the
3.6 m step to the rear servicing deck gets a parapet and a dark shadow face;
staining, drip streaks and expansion joints break the monolithic albedo
without lifting it (still inside the 245 x 162 m box).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (245.0, 162.0)
LENGTH = 245.0
DEPTH = 162.0
HEIGHT = 19.0
REAR_HEIGHT = 15.4       # 3.6 m lower than the pens' roof
PENS = 11
MOUTH_W = 13.0
MOUTH_H = 9.3
MOUTH_SILL = 0.25
MOUTH_DEPTH = 7.0
REAR_SPLIT = 5.0         # depth where the roof steps down, +Y from centre


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def face(m, a, b, c, d, mat):
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


def build(mesh, lod):
    concrete = material("Bordeaux bunker concrete", (.056, .054, .051), .97)
    concrete_mid = material("Bordeaux weathered concrete", (.046, .044, .041), .97)
    concrete_dark = material("Bordeaux bunker dark concrete", (.033, .031, .029), .98)
    stain = material("Bordeaux damp staining", (.028, .027, .025), .98)
    mouth = material("Bordeaux pen mouths", (.012, .013, .014), .99,
                     double_sided=True)
    wet = material("Bordeaux waterline", (.026, .025, .023), .98)
    deck = material("Bordeaux rear deck", (.042, .040, .038), .97)
    m = mesh

    half_x, half_y = LENGTH / 2, DEPTH / 2
    front = -half_y            # basin face
    split = REAR_SPLIT
    back = half_y

    # Main block over the pens (behind the mouth recesses) and the lower rear
    # servicing block.
    box(m, -half_x, front + MOUTH_DEPTH + .12, half_x, split, 0.0, HEIGHT,
        concrete)
    box(m, -half_x, split, half_x, back, 0.0, REAR_HEIGHT, concrete)
    # Rear roof deck, slightly darker weathered concrete.
    face(m, (-half_x, split, REAR_HEIGHT), (half_x, split, REAR_HEIGHT),
         (half_x, back, REAR_HEIGHT), (-half_x, back, REAR_HEIGHT), deck)
    # Roof over the pens (5.6 m burster layer, read as the top slab).
    face(m, (-half_x, front, HEIGHT), (half_x, front, HEIGHT),
         (half_x, split, HEIGHT), (-half_x, split, HEIGHT), concrete)

    # Pen mouths on the basin face: 11 recessed dark openings between concrete
    # piers.  The front wall is built as piers + lintels so the openings are
    # real 7 m deep recesses, not painted panels.
    pitch = LENGTH / PENS
    pier = pitch - MOUTH_W
    mouth_back = front + MOUTH_DEPTH
    lintel = MOUTH_SILL + MOUTH_H
    for i in range(PENS):
        cx = -half_x + pitch * (i + 0.5)
        x0, x1 = cx - MOUTH_W / 2, cx + MOUTH_W / 2
        # left/right piers (the first pier starts at -half_x)
        px0 = x0 - pier if i else -half_x
        if i == 0:
            px0 = -half_x
        box(m, px0, front, x0, mouth_back, 0.0, HEIGHT, concrete)
        if i == PENS - 1:
            box(m, x1, front, half_x, mouth_back, 0.0, HEIGHT, concrete)
        # lintel above the mouth
        box(m, x0, front, x1, mouth_back, lintel, HEIGHT, concrete)
        # sill below the mouth
        box(m, x0, front, x1, mouth_back, 0.0, MOUTH_SILL, wet)
        # recess back, side reveals, ceiling and wet floor
        face(m, (x1, mouth_back, MOUTH_SILL),
             (x1, mouth_back, lintel),
             (x0, mouth_back, lintel),
             (x0, mouth_back, MOUTH_SILL), mouth)
        face(m, (x0, front, MOUTH_SILL),
             (x1, front, MOUTH_SILL),
             (x1, mouth_back, MOUTH_SILL),
             (x0, mouth_back, MOUTH_SILL), mouth)
        face(m, (x0 + .02, mouth_back, MOUTH_SILL),
             (x0 + .02, front, MOUTH_SILL),
             (x0 + .02, front, lintel),
             (x0 + .02, mouth_back, lintel), mouth)
        face(m, (x1 - .02, front, MOUTH_SILL),
             (x1 - .02, mouth_back, MOUTH_SILL),
             (x1 - .02, mouth_back, lintel),
             (x1 - .02, front, lintel), mouth)
        if lod < 2:
            # A dark soffit under the lintel deepens the opening at close range.
            face(m, (x0, mouth_back, lintel),
                 (x1, mouth_back, lintel),
                 (x1, front, lintel),
                 (x0, front, lintel), mouth)
            # shadow of the deep reveal on the pier cheek, and a drip groove at
            # the mouth head
            face(m, (x0 - .55, front - .0, MOUTH_SILL),
                 (x0, front - .0, MOUTH_SILL),
                 (x0, front - .0, lintel),
                 (x0 - .55, front - .0, lintel), concrete_dark)
            face(m, (x1, front - .0, MOUTH_SILL),
                 (x1 + .55, front - .0, MOUTH_SILL),
                 (x1 + .55, front - .0, lintel),
                 (x1, front - .0, lintel), concrete_dark)
            face(m, (x0, front - .0, lintel - .30),
                 (x1, front - .0, lintel - .30),
                 (x1, front - .0, lintel),
                 (x0, front - .0, lintel), stain)

    # Concrete pier dividers: vertical construction joints and a shadowed
    # lintel/drip course break the monolithic 407 m basin face.
    if lod == 0:
        for i in range(PENS + 1):
            jx = -half_x + pitch * i
            jx = min(max(jx, -half_x + .25), half_x - .25)
            face(m, (jx - .05, front - .0, .3),
                 (jx + .05, front - .0, .3),
                 (jx + .05, front - .0, HEIGHT - .35),
                 (jx - .05, front - .0, HEIGHT - .35), stain)
        for z in (6.1, 12.6):
            face(m, (-half_x, front - .0, z), (half_x, front - .0, z),
                 (half_x, front - .0, z + .07),
                 (-half_x, front - .0, z + .07), stain)
    # A continuous weathering band at the top of the basin wall.
    face(m, (-half_x, front - .0, HEIGHT - .55),
         (half_x, front - .0, HEIGHT - .55),
         (half_x, front - .0, HEIGHT - .10),
         (-half_x, front - .0, HEIGHT - .10), concrete_mid)

    # Transverse Fangrost roof beams: a two-chord truss with posts over the
    # pens, so the roof reads as the deep stepped grid of the aerial photo
    # rather than a row of flat rails.
    if lod == 0:
        y_beam0, y_beam1 = front + .8, split - .6
        for i in range(PENS + 1):
            x = -half_x + min(LENGTH, max(0.0, pitch * i))
            x = min(max(x, -half_x + .55), half_x - .55)
            bw = .9
            box(m, x - bw / 2, y_beam0, x + bw / 2, y_beam1, HEIGHT,
                HEIGHT + .30, concrete_dark)
            box(m, x - .30, y_beam0, x + .30, y_beam1, HEIGHT + .95,
                HEIGHT + 1.25, concrete_dark)
            n_posts = 7
            for k in range(n_posts):
                py = y_beam0 + (y_beam1 - y_beam0) * (k + .5) / n_posts
                box(m, x - .16, py - .16, x + .16, py + .16, HEIGHT + .30,
                    HEIGHT + .95, concrete_dark)
        # two longitudinal chords tying the truss row together
        for y in (y_beam0 + .30, y_beam1 - .30):
            box(m, -half_x, y - .28, half_x, y + .28, HEIGHT + .95,
                HEIGHT + 1.25, concrete_dark)
        # roof vents and stair housings on the rear deck
        for x, y, w, d, h in ((-70.0, 55.0, 5.0, 4.0, 1.6),
                              (12.0, 60.0, 6.0, 4.5, 1.9),
                              (92.0, 52.0, 4.4, 4.0, 1.4)):
            box(m, x - w / 2, y - d / 2, x + w / 2, y + d / 2,
                REAR_HEIGHT, REAR_HEIGHT + h, concrete_dark)
    elif lod == 1:
        for i in (0, PENS // 2, PENS):
            x = -half_x + min(LENGTH, max(0.0, pitch * i))
            x = min(max(x, -half_x + .6), half_x - .6)
            box(m, x - .6, front + .8, x + .6, split - .6, HEIGHT,
                HEIGHT + .55, concrete_dark)

    # The 3.6 m step to the rear servicing roof: a dark shadow face, a low
    # parapet on the deck and the water streak under the front roof edge.
    face(m, (-half_x, split + .02, REAR_HEIGHT),
         (half_x, split + .02, REAR_HEIGHT),
         (half_x, split + .02, HEIGHT),
         (-half_x, split + .02, HEIGHT), concrete_dark)
    box(m, -half_x, split, half_x, split + 1.0, REAR_HEIGHT,
        REAR_HEIGHT + 1.1, concrete)
    if lod == 0:
        # rear-deck expansion joints and a drainage channel
        for x in (-90.0, -45.0, 0.0, 45.0, 90.0):
            face(m, (x - .07, split + 1.2, REAR_HEIGHT + .01),
                 (x + .07, split + 1.2, REAR_HEIGHT + .01),
                 (x + .07, back - 1.0, REAR_HEIGHT + .01),
                 (x - .07, back - 1.0, REAR_HEIGHT + .01), stain)
        face(m, (-half_x + 1.0, 40.0, REAR_HEIGHT + .01),
             (half_x - 1.0, 40.0, REAR_HEIGHT + .01),
             (half_x - 1.0, 40.7, REAR_HEIGHT + .01),
             (-half_x + 1.0, 40.7, REAR_HEIGHT + .01), stain)

    # Wet band at the waterline: the sill course on the basin face and the two
    # short ends (not across the pen mouths).
    face(m, (-half_x, front - .06, 0.0), (half_x, front - .06, 0.0),
         (half_x, front - .06, MOUTH_SILL),
         (-half_x, front - .06, MOUTH_SILL), wet)
    face(m, (-half_x - .06, front, 0.0), (-half_x - .06, front, 2.4),
         (-half_x - .06, split, 2.4), (-half_x - .06, split, 0.0), wet)
    face(m, (half_x + .06, front, 0.0), (half_x + .06, split, 0.0),
         (half_x + .06, split, 2.4), (half_x + .06, front, 2.4), wet)

    # Damp streaks below the roof edge on the basin face and the two short
    # ends: vertical stains that keep the concrete from reading as a clean
    # extruded slab.
    if lod == 0:
        for k in range(16):
            x = -half_x + 8.0 + k * 15.1
            if any(abs(x - (-half_x + pitch * (i + .5))) < MOUTH_W / 2 + 1.0
                   for i in range(PENS)):
                continue
            face(m, (x - .35, front - .01, HEIGHT - 3.6),
                 (x + .35, front - .01, HEIGHT - 3.6),
                 (x + .35, front - .01, HEIGHT - .6),
                 (x - .35, front - .01, HEIGHT - .6), concrete_mid)
        for sx in (-1, 1):
            for k in range(5):
                y = -60.0 + k * 28.0
                face(m, (sx * (half_x + .01), y - .35, 2.4),
                     (sx * (half_x + .01), y + .35, 2.4),
                     (sx * (half_x + .01), y + .35, REAR_HEIGHT - .8),
                     (sx * (half_x + .01), y - .35, REAR_HEIGHT - .8),
                     concrete_mid)

    # A narrow roof parapet along the basin edge, as on the photographs.
    if lod < 2:
        box(m, -half_x, front, half_x, front + 0.8, HEIGHT, HEIGHT + 0.9,
            concrete)

    # The authoring frame puts the basin face on -Y, but Blender's +Y is the
    # runtime's "front" side (glTF -Z under model_placement's rotation).  Mirror
    # the whole model in Y and reverse the winding so the pen mouths face the
    # Bassin a flot, not the town.
    m.verts[:] = [(x, -y, z) for x, y, z in m.verts]
    m.faces[:] = [tuple(reversed(f)) for f in m.faces]


if __name__ == "__main__":
    export("bordeaux-uboat-base", SIZE, build, grade=(0.0, 0.0))
