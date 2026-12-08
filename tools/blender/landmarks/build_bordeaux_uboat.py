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

Round 16 (model-only polish, wave 26A): the Fangrost roof becomes the full
intersecting concrete bomb-bursting grid (transverse primary girders plus
longitudinal secondary struts and node blocks, so the aerial view reads as an
open grid, not parallel ridges); each pen recess gains visible dry-dock side
walls, two crane rails, keel-block cradles and jamb fenders; and the roof
gains two armoured flak casemates, a round AA parapet, articulated ventilator
housings and rear blast doors.  Footprint, heading, pivot and dark weathered
concrete palette are unchanged.

Round 17 (model-only polish, wave 26B): the front face and pen piers used to
stop at z = 0, so over the sloping Bassin a flot quay (dh_min = -20.22 m across
the 245 x 162 m footprint) the basin face hung above the ground with a
detached shadow gap underneath.  The main slab, the rear servicing slab, the
side perimeter walls, the pen pier footings and the wet sill/apron between the
mouths now continue as a dark masonry skirt down to z = -22 m, inside the
unchanged 245 x 162 m plan (base -22.0, apex +22.25 m).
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
FOUNDATION = -22.0       # dark masonry skirt down into the sloping quay (dh_min = -20.22 m)


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def face(m, a, b, c, d, mat):
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


def oct_ring(cx, cy, r, z, n=8, rot=math.pi / 8):
    return [(cx + r * math.cos(rot + math.tau * i / n),
             cy + r * math.sin(rot + math.tau * i / n), z) for i in range(n)]


def casemate(m, cx, cy, r, h, concrete, dark):
    """An armoured flak/ventilator casemate with a battered head."""
    lo = oct_ring(cx, cy, r, HEIGHT)
    hi = oct_ring(cx, cy, r * 0.92, HEIGHT + h * 0.62)
    top = oct_ring(cx, cy, r * 0.60, HEIGHT + h)
    m.prism(lo, hi, concrete)
    m.prism(hi, top, concrete, )
    # dark embrasure slots on four cardinal faces
    for a in (0.0, .5 * math.pi, math.pi, 1.5 * math.pi):
        fx, fy = math.cos(a), math.sin(a)
        m.block(cx + fx * (r * 0.93), cy + fy * (r * 0.93),
                HEIGHT + h * 0.42, 1.5, 1.5, 0.62, dark)
    # roof hatch
    m.block(cx, cy, HEIGHT + h, 1.6, 1.6, 0.35, concrete)


def vent_housing(m, x, y, w, d, h, concrete, dark):
    """A rooftop ventilator: square housing, louvres and a mushroom cap."""
    box(m, x - w / 2, y - d / 2, x + w / 2, y + d / 2,
        REAR_HEIGHT, REAR_HEIGHT + h, concrete)
    for side in (-1, 1):
        for k in range(3):
            z = REAR_HEIGHT + .35 + k * (h - .7) / 3
            box(m, x - w / 2 - .04, y + side * (d / 2 - .5),
                x + w / 2 + .04, y + side * (d / 2 + .04),
                z, z + .18, dark)
    m.prism(oct_ring(x, y, max(w, d) * 0.62, REAR_HEIGHT + h, 8, 0.0),
            oct_ring(x, y, max(w, d) * 0.46, REAR_HEIGHT + h + .45, 8, 0.0),
            concrete)
    m.prism(oct_ring(x, y, max(w, d) * 0.50, REAR_HEIGHT + h + .45, 8, 0.0),
            oct_ring(x, y, max(w, d) * 0.50, REAR_HEIGHT + h + .62, 8, 0.0),
            dark)


def build(mesh, lod):
    concrete = material("Bordeaux bunker concrete", (.056, .054, .051), .97)
    concrete_mid = material("Bordeaux weathered concrete", (.046, .044, .041), .97)
    concrete_dark = material("Bordeaux bunker dark concrete", (.033, .031, .029), .98)
    stain = material("Bordeaux damp staining", (.028, .027, .025), .98)
    mouth = material("Bordeaux pen mouths", (.012, .013, .014), .99,
                     double_sided=True)
    wet = material("Bordeaux waterline", (.026, .025, .023), .98)
    deck = material("Bordeaux rear deck", (.042, .040, .038), .97)
    steel = material("Bordeaux steel fittings", (.020, .021, .022), .62,
                     metallic=.35)
    timber = material("Bordeaux dock fenders", (.045, .036, .026), .93)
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
    # Foundation: the block stands on the sloping Bassin a flot quay, so the
    # main slab, the rear servicing slab and the side perimeter walls continue
    # as a dark masonry skirt down to -22 m instead of ending in mid-air over
    # the falling ground.  Every footing stays inside the 245 x 162 m plan
    # envelope (same plan as the mass above).
    box(m, -half_x, front + MOUTH_DEPTH + .12, half_x, split, FOUNDATION, 0.0,
        concrete_dark)
    box(m, -half_x, split, half_x, back, FOUNDATION, 0.0, concrete_dark)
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
        # pier footing carried down into the quay
        box(m, px0, front, x0, mouth_back, FOUNDATION, 0.0, concrete_dark)
        if i == PENS - 1:
            box(m, x1, front, half_x, mouth_back, 0.0, HEIGHT, concrete)
            box(m, x1, front, half_x, mouth_back, FOUNDATION, 0.0,
                concrete_dark)
        # lintel above the mouth
        box(m, x0, front, x1, mouth_back, lintel, HEIGHT, concrete)
        # sill below the mouth, with its wet apron footing down to the bed
        box(m, x0, front, x1, mouth_back, 0.0, MOUTH_SILL, wet)
        box(m, x0, front, x1, mouth_back, FOUNDATION, 0.0, wet)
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

            # Dry-dock interior: real concrete side walls, two crane rails,
            # keel-block cradles and jamb fenders inside the 7 m recess.
            wy0, wy1 = front + .18, mouth_back - .30
            for sx0, sx1 in ((x0 + .18, x0 + .82), (x1 - .82, x1 - .18)):
                box(m, sx0, wy0, sx1, wy1, MOUTH_SILL, lintel - .25,
                    concrete_mid)
                # a darker wall foot and a top ledge
                box(m, sx0 - .02, wy0, sx1 + .02, wy1, MOUTH_SILL,
                    MOUTH_SILL + .55, concrete_dark)
                box(m, sx0 - .04, wy0, sx1 + .04, wy1, lintel - .55,
                    lintel - .35, concrete_dark)
            # crane rails either side of the keel line
            for rx in (cx - 3.9, cx + 3.9):
                box(m, rx - .09, wy0, rx + .09, wy1, MOUTH_SILL + .04,
                    MOUTH_SILL + .17, steel)
                for k in range(4):
                    ry = wy0 + (wy1 - wy0) * (k + .5) / 4
                    box(m, rx - .24, ry - .22, rx + .24, ry + .22,
                        MOUTH_SILL, MOUTH_SILL + .07, concrete_dark)
            # keel-block cradles
            for k, ky in enumerate((front + 1.5, front + 3.5, front + 5.4)):
                kl = 1.15 - k * .12
                kw = 2.5 - k * .35
                box(m, cx - kw / 2, ky - kl / 2, cx + kw / 2, ky + kl / 2,
                    MOUTH_SILL + .05, MOUTH_SILL + .55, concrete_dark)
                box(m, cx - kw * .30, ky - kl * .30, cx + kw * .30,
                    ky + kl * .30, MOUTH_SILL + .55, MOUTH_SILL + .95,
                    steel)
                if lod == 0:
                    box(m, cx - kw / 2 - .12, ky - .10, cx + kw / 2 + .12,
                        ky + .10, MOUTH_SILL + .05, MOUTH_SILL + .42,
                        concrete_mid)
            # timber fenders on the jambs
            for fx in (x0 + .14, x1 - .14):
                for fy in (front + .55, mouth_back - .75):
                    box(m, fx - .16, fy - .24, fx + .16, fy + .24,
                        MOUTH_SILL + .55, MOUTH_SILL + 3.1, timber)
            if lod == 0:
                # a ceiling crane beam across the recess and its end brackets
                box(m, x0 + .35, front + 2.4, x1 - .35, front + 2.75,
                    lintel - 1.15, lintel - .85, steel)
                for bx in (x0 + .35, x1 - .35):
                    box(m, bx - .12, front + 2.3, bx + .12, front + 2.85,
                        lintel - 1.2, lintel - .55, concrete_dark)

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

    # Fangrost roof: the intersecting concrete bomb-bursting grid over the
    # pens.  Transverse primary girders carry two chords with posts; six
    # longitudinal secondary struts with nodes make the aerial view read as a
    # true open grid rather than a row of parallel ridges.
    y_beam0, y_beam1 = front + .8, split - .6
    xs = []
    for i in range(PENS + 1):
        x = -half_x + min(LENGTH, max(0.0, pitch * i))
        x = min(max(x, -half_x + .55), half_x - .55)
        xs.append(x)
    if lod == 0:
        n_sec = 6
        sec_ys = [y_beam0 + (y_beam1 - y_beam0) * (k + .5) / n_sec
                  for k in range(n_sec)]
        for x in xs:
            # primary lower/upper chords
            box(m, x - .55, y_beam0, x + .55, y_beam1, HEIGHT,
                HEIGHT + .34, concrete_dark)
            box(m, x - .30, y_beam0, x + .30, y_beam1, HEIGHT + .92,
                HEIGHT + 1.22, concrete_dark)
            for k in range(7):
                py = y_beam0 + (y_beam1 - y_beam0) * (k + .5) / 7
                box(m, x - .16, py - .16, x + .16, py + .16, HEIGHT + .34,
                    HEIGHT + .92, concrete_dark)
        # longitudinal secondary struts and their posts
        for y in sec_ys:
            box(m, -half_x + .55, y - .28, half_x - .55, y + .28, HEIGHT,
                HEIGHT + .30, concrete_dark)
            box(m, -half_x + .55, y - .19, half_x - .55, y + .19, HEIGHT + .86,
                HEIGHT + 1.12, concrete_dark)
            for k in range(PENS):
                px = xs[k] + (xs[k + 1] - xs[k]) * .5
                box(m, px - .14, y - .14, px + .14, y + .14, HEIGHT + .30,
                    HEIGHT + .86, concrete_dark)
        # node blocks at every primary/secondary crossing (kept inside the box)
        for x in xs:
            for y in sec_ys:
                box(m, max(x - .72, -half_x), y - .72,
                    min(x + .72, half_x), y + .72, HEIGHT + .84,
                    HEIGHT + 1.30, concrete_mid)
        # diagonal bracing in alternating bays of the outer rows
        for k in range(0, PENS, 2):
            xa, xb = xs[k], xs[k + 1]
            ya, yb = sec_ys[0], sec_ys[1]
            m.beam((xa + .4, ya, HEIGHT + .55), (xb - .4, yb, HEIGHT + .55),
                   .20, concrete_dark, sides=4)
        for y in (y_beam0 + .35, y_beam1 - .35):
            box(m, -half_x, y - .20, half_x, y + .20, HEIGHT + .86,
                HEIGHT + 1.16, concrete_dark)

        # Armoured rooftop casemates / flak bunkers: two octagonal blocks with
        # battered heads and dark embrasures, plus a round AA parapet.
        casemate(m, -78.0, -26.0, 3.4, 2.9, concrete, mouth)
        casemate(m, 64.0, -34.0, 3.0, 2.6, concrete, mouth)
        ax, ay, ar = -8.0, -20.0, 3.6
        ring_lo = oct_ring(ax, ay, ar, HEIGHT, 10, 0.0)
        ring_hi = oct_ring(ax, ay, ar, HEIGHT + 1.05, 10, 0.0)
        m.prism(ring_lo, ring_hi, concrete)
        m.prism(oct_ring(ax, ay, ar, HEIGHT + 1.05, 10, 0.0),
                oct_ring(ax, ay, ar * .72, HEIGHT + 1.15, 10, 0.0), concrete)
        for k in range(10):
            if k % 2:
                continue
            a0 = math.tau * k / 10
            px = ax + math.cos(a0) * (ar - .3)
            py = ay + math.sin(a0) * (ar - .3)
            m.block(px, py, HEIGHT + .45, .55, .55, .45, mouth)
        m.prism(oct_ring(ax, ay, .55, HEIGHT + .35, 8, 0.0),
                oct_ring(ax, ay, .28, HEIGHT + 1.9, 8, 0.0), steel)

        # Rear-deck ventilator housings / stair bunkers.
        for x, y, w, d, h in ((-70.0, 55.0, 5.0, 4.0, 1.6),
                              (12.0, 60.0, 6.0, 4.5, 1.9),
                              (92.0, 52.0, 4.4, 4.0, 1.4),
                              (-24.0, 48.0, 3.6, 3.4, 1.25),
                              (48.0, 46.0, 4.2, 3.6, 1.5)):
            vent_housing(m, x, y, w, d, h, concrete, mouth)

        # Rear blast doors recessed into the inland face, in flush concrete
        # frames (nothing projects past the 162 m box).
        for bx in (-74.0, -12.0, 54.0):
            box(m, bx - 2.7, back - .55, bx + 2.7, back, 0.0, 5.6,
                concrete_mid)
            box(m, bx - 2.15, back - .55, bx + 2.15, back - .34, .1, 5.1,
                steel)
            for k in range(4):
                box(m, bx - 2.0, back - .34, bx + 2.0, back - .27,
                    .7 + k * 1.05, .78 + k * 1.05, mouth)
            box(m, bx - .07, back - .40, bx + .07, back - .26, .1, 5.1, mouth)
    elif lod == 1:
        for x in xs[::5]:
            box(m, x - .6, y_beam0, x + .6, y_beam1, HEIGHT,
                HEIGHT + .55, concrete_dark)
        for y in (y_beam0 + (y_beam1 - y_beam0) / 3,
                  y_beam0 + 2 * (y_beam1 - y_beam0) / 3):
            box(m, -half_x, y - .35, half_x, y + .35, HEIGHT + .30,
                HEIGHT + .60, concrete_dark)
        for x, y, w, d, h in ((-70.0, 55.0, 5.0, 4.0, 1.6),
                              (12.0, 60.0, 6.0, 4.5, 1.9),
                              (92.0, 52.0, 4.4, 4.0, 1.4)):
            box(m, x - w / 2, y - d / 2, x + w / 2, y + d / 2,
                REAR_HEIGHT, REAR_HEIGHT + h, concrete_dark)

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
        # damp streaks below the rear-deck parapet, worked into the face
        # between the blast-door frames
        for k in range(4):
            x = -half_x + 26.0 + k * 41.0
            face(m, (x - .40, back - .001, 1.1),
                 (x + .40, back - .001, 1.1),
                 (x + .40, back - .001, 5.0),
                 (x - .40, back - .001, 5.0), concrete_mid)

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
