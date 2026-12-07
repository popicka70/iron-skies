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
MOUTH_H = 8.6
MOUTH_SILL = 0.35
MOUTH_DEPTH = 5.0
REAR_SPLIT = 5.0         # depth where the roof steps down, +Y from centre


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def face(m, a, b, c, d, mat):
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


def build(mesh, lod):
    concrete = material("Bordeaux bunker concrete", (.065, .063, .060), .96)
    concrete_dark = material("Bordeaux bunker dark concrete", (.042, .040, .037), .97)
    mouth = material("Bordeaux pen mouths", (.018, .019, .020), .99)
    wet = material("Bordeaux waterline", (.030, .029, .027), .96)
    deck = material("Bordeaux rear deck", (.052, .050, .047), .96)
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
    # real recesses, not painted panels.
    pitch = LENGTH / PENS
    pier = pitch - MOUTH_W
    mouth_back = front + MOUTH_DEPTH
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
        box(m, x0, front, x1, mouth_back, MOUTH_SILL + MOUTH_H, HEIGHT,
            concrete)
        # sill below the mouth
        box(m, x0, front, x1, mouth_back, 0.0, MOUTH_SILL, wet)
        # recess back and floor
        face(m, (x1, mouth_back, MOUTH_SILL),
             (x1, mouth_back, MOUTH_SILL + MOUTH_H),
             (x0, mouth_back, MOUTH_SILL + MOUTH_H),
             (x0, mouth_back, MOUTH_SILL), mouth)
        face(m, (x0, front, MOUTH_SILL),
             (x1, front, MOUTH_SILL),
             (x1, mouth_back, MOUTH_SILL),
             (x0, mouth_back, MOUTH_SILL), mouth)
        if lod < 2:
            # A dark soffit under the lintel deepens the opening at close range.
            face(m, (x0, mouth_back, MOUTH_SILL + MOUTH_H),
                 (x1, mouth_back, MOUTH_SILL + MOUTH_H),
                 (x1, front, MOUTH_SILL + MOUTH_H),
                 (x0, front, MOUTH_SILL + MOUTH_H), mouth)

    # Transverse roof beams: the stepped Fangrost grid read from the air and
    # at 300 m.
    if lod == 0:
        for i in range(PENS + 1):
            x = -half_x + min(LENGTH, max(0.0, pitch * i))
            beam_w = 1.1
            box(m, min(x, LENGTH / 2 - beam_w), front + 0.4,
                min(x + beam_w, half_x), split, HEIGHT, HEIGHT + 0.55,
                concrete_dark)
        # roof vents and stair housings on the rear deck
        for x, y, w, d, h in ((-70.0, 55.0, 5.0, 4.0, 1.6),
                              (12.0, 60.0, 6.0, 4.5, 1.9),
                              (92.0, 52.0, 4.4, 4.0, 1.4)):
            box(m, x - w / 2, y - d / 2, x + w / 2, y + d / 2,
                REAR_HEIGHT, REAR_HEIGHT + h, concrete_dark)
    elif lod == 1:
        for i in (0, PENS // 2, PENS):
            x = -half_x + min(LENGTH, max(0.0, pitch * i))
            box(m, min(x, half_x - 1.2), front + 0.5, min(x + 1.2, half_x),
                split, HEIGHT, HEIGHT + 0.5, concrete_dark)

    # Wet band at the waterline: the sill course on the basin face and the two
    # short ends (not across the pen mouths).
    face(m, (-half_x, front - 0.06, 0.0), (half_x, front - 0.06, 0.0),
         (half_x, front - 0.06, MOUTH_SILL),
         (-half_x, front - 0.06, MOUTH_SILL), wet)
    face(m, (-half_x - 0.06, front, 0.0), (-half_x - 0.06, front, 2.4),
         (-half_x - 0.06, split, 2.4), (-half_x - 0.06, split, 0.0), wet)
    face(m, (half_x + 0.06, front, 0.0), (half_x + 0.06, split, 0.0),
         (half_x + 0.06, split, 2.4), (half_x + 0.06, front, 2.4), wet)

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
