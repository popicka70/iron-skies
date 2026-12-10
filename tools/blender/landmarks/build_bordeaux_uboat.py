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

Round 2 replaced the pale `pen` recipe with the authored concrete mass.  Round
3 (wave 12A) added the 7 m mouths and the Fangrost truss.  Round 16 (wave 26A)
added the intersecting roof grid, dry-dock interiors and roof casemates.

Round 43R (wave 43R, model-only architectural polish) keeps the exact SIZE
frame, heading, origin, Grade (0, 0), -22 m footing and 22.25 m apex, and
rebuilds the interior of the pen block as real architecture:
  - 20.2 m deep wet-dock bays behind every one of the 11 mouths, with a dark
    water channel, concrete side walls, overhead crane rails and a gantry
    beam, keel-block cradles, timber jamb fenders and a steel blast shutter
    set back in the bay;
  - chamfered concrete dividing piers (a real 45 deg chamfer on each mouth
    corner), board-formed weathered concrete with horizontal formwork bands
    and vertical pour joints, and a waterline band;
  - the stepped Fangrost bomb-deflection roof grid: two-chord primary girders
    with a chamfered cap, longitudinal secondary struts, node blocks and
    diagonal bracing;
  - rooftop AA/flak parapets with embrasures, vent stacks and rear blast doors.
Materials are linear-RGB concrete between 0.14 and 0.26 (was 0.056, crushed
near-black); only the open mouths, water and steel are darker.  Every applied
relief face is on a >=0.04 m depth ladder.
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
ROOF_BASE = 13.4         # 5.6 m burster layer under the 19 m top
PENS = 11
MOUTH_W = 13.0
MOUTH_H = 9.3
MOUTH_SILL = 0.25
MOUTH_DEPTH = 20.2       # deep wet-dock pen bays
REAR_SPLIT = 5.0         # depth where the roof steps down, +Y from centre
FOUNDATION = -22.0       # masonry skirt down into the sloping quay (dh_min = -20.22)


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5),
           (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def face(m, a, b, c, d, mat):
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


def plan_prism(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def oct_ring(cx, cy, r, z, n=8, rot=math.pi / 8):
    return [(cx + r * math.cos(rot + math.tau * i / n),
             cy + r * math.sin(rot + math.tau * i / n), z) for i in range(n)]


def casemate(m, cx, cy, r, h, concrete, dark):
    """A rooftop AA/flak casemate with a battered head and embrasures."""
    lo = oct_ring(cx, cy, r, HEIGHT)
    hi = oct_ring(cx, cy, r * 0.92, HEIGHT + h * 0.62)
    top = oct_ring(cx, cy, r * 0.60, HEIGHT + h)
    m.prism(lo, hi, concrete)
    m.prism(hi, top, concrete)
    for a in (0.0, .5 * math.pi, math.pi, 1.5 * math.pi):
        fx, fy = math.cos(a), math.sin(a)
        m.block(cx + fx * (r * 0.93), cy + fy * (r * 0.93),
                HEIGHT + h * 0.42, 1.5, 1.5, 0.62, dark)
    m.block(cx, cy, HEIGHT + h, 1.6, 1.6, 0.35, concrete)


def aa_parapet(m, cx, cy, r, h, concrete, dark):
    """Open round flak emplacement: parapet ring, plinth and embrasures."""
    n = 10
    lo = oct_ring(cx, cy, r, HEIGHT, n, 0.0)
    hi = oct_ring(cx, cy, r, HEIGHT + h, n, 0.0)
    m.prism(lo, hi, concrete)
    m.prism(oct_ring(cx, cy, r + 0.05, HEIGHT + h, n, 0.0),
            oct_ring(cx, cy, r - 0.30, HEIGHT + h + 0.10, n, 0.0), concrete)
    for k in range(n):
        if k % 2:
            continue
        a = math.tau * k / n
        m.block(cx + (r - 0.20) * math.cos(a), cy + (r - 0.20) * math.sin(a),
                HEIGHT + h * 0.42, 0.60, 0.60, 0.52, dark)


def vent_stack(m, x, y, w, d, h, concrete, dark):
    """A rooftop ventilator: board-formed housing, louvres and a mushroom cap."""
    box(m, x - w / 2, y - d / 2, x + w / 2, y + d / 2,
        REAR_HEIGHT + 0.04, REAR_HEIGHT + h, concrete)
    for side in (-1, 1):
        for k in range(3):
            z = REAR_HEIGHT + .35 + k * (h - .7) / 3
            box(m, x - w / 2 - .05, y + side * (d / 2 - .5),
                x + w / 2 + .05, y + side * (d / 2 + .05),
                z, z + .18, dark)
    m.prism(oct_ring(x, y, max(w, d) * 0.62, REAR_HEIGHT + h, 8, 0.0),
            oct_ring(x, y, max(w, d) * 0.46, REAR_HEIGHT + h + .45, 8, 0.0),
            concrete)


def build(mesh, lod):
    # Linear RGB: board-formed weathered bunker concrete, never crushed black.
    concrete = material("Bordeaux bunker concrete", (.238, .232, .220), .96)
    concrete_mid = material("Bordeaux board-formed concrete", (.196, .190, .178), .96)
    concrete_dark = material("Bordeaux weathered concrete", (.158, .152, .142), .97)
    stain = material("Bordeaux damp staining", (.132, .127, .118), .98)
    mouth = material("Bordeaux pen mouth shadow", (.040, .042, .045), .99,
                     double_sided=True)
    water = material("Bordeaux wet dock water", (.058, .066, .070), .72)
    deck = material("Bordeaux rear deck", (.176, .170, .158), .96)
    steel = material("Bordeaux steel fittings", (.092, .094, .098), .58,
                     metallic=.42)
    timber = material("Bordeaux dock fenders", (.128, .092, .058), .93)
    m = mesh

    half_x, half_y = LENGTH / 2, DEPTH / 2
    front = -half_y            # basin face
    split = REAR_SPLIT
    back = half_y
    bay_back = front + MOUTH_DEPTH

    # --- solid mass: rear servicing block, burster roof, back wall ---------
    box(m, -half_x, split, half_x, back, 0.0, REAR_HEIGHT, concrete)
    # 5.6 m burster layer over the pens and the whole pen block
    box(m, -half_x, front, half_x, split, ROOF_BASE, HEIGHT, concrete)
    # mass behind the 20.2 m deep bays
    box(m, -half_x, bay_back, half_x, split, 0.0, ROOF_BASE, concrete)
    # foundation skirt into the sloping quay
    box(m, -half_x, front, half_x, split, FOUNDATION, 0.0, concrete_dark)
    box(m, -half_x, split, half_x, back, FOUNDATION, 0.0, concrete_dark)

    # --- 11 wet-dock pen bays ---------------------------------------------
    pitch = LENGTH / PENS
    pier = pitch - MOUTH_W
    lintel = MOUTH_SILL + MOUTH_H
    for i in range(PENS):
        cx = -half_x + pitch * (i + 0.5)
        x0, x1 = cx - MOUTH_W / 2, cx + MOUTH_W / 2
        # chamfered dividing piers (45 deg on the mouth corners)
        ch = 0.65
        px0 = x0 - pier if i else -half_x
        px1 = x1 + pier if i == PENS - 1 else x1 + pier
        px1 = min(px1, half_x)
        for a0, a1 in ((px0, x0), (x1, px1)):
            plan_prism(m, [(a0 + ch, front), (a1 - ch, front),
                           (a1, front + ch), (a1, bay_back), (a0, bay_back),
                           (a0, front + ch)], 0.0, ROOF_BASE, concrete)
            # footing carried down into the quay
            plan_prism(m, [(a0 + ch, front), (a1 - ch, front),
                           (a1, front + ch), (a1, bay_back), (a0, bay_back),
                           (a0, front + ch)], FOUNDATION, -0.05,
                          concrete_dark)
        # lintel above the mouth
        box(m, x0, front, x1, bay_back, lintel, ROOF_BASE, concrete)
        # wet sill and the recessed water channel
        box(m, x0, front, x1, bay_back, 0.0, MOUTH_SILL, concrete_dark)
        box(m, x0 + 0.55, front + 0.20, x1 - 0.55, bay_back - 0.10,
            MOUTH_SILL + 0.02, MOUTH_SILL + 0.10, water)
        # steel blast shutter set into the concrete back wall
        box(m, x0 + 0.55, bay_back - 0.24, x1 - 0.55, bay_back - 0.04,
            MOUTH_SILL + 0.10, lintel - 0.55, steel)
        for k in range(4):
            box(m, x0 + 0.75, bay_back - 0.30, x1 - 0.75, bay_back - 0.22,
                MOUTH_SILL + 0.55 + k * 2.0, MOUTH_SILL + 0.68 + k * 2.0,
                concrete_mid)
        if lod < 2:
            # overhead crane rails and the gantry beam across the bay
            for rx in (cx - 4.2, cx + 4.2):
                box(m, rx - 0.10, front + 0.25, rx + 0.10, bay_back - 0.30,
                    ROOF_BASE - 0.42, ROOF_BASE - 0.28, steel)
                for k in range(5):
                    ry = front + 1.6 + k * 3.9
                    box(m, rx - 0.26, ry - 0.26, rx + 0.26, ry + 0.26,
                        ROOF_BASE - 0.55, ROOF_BASE - 0.40, concrete_mid)
            box(m, x0 + 0.40, front + 2.1, x1 - 0.40, front + 2.55,
                ROOF_BASE - 1.05, ROOF_BASE - 0.72, steel)
            # keel-block cradles along the water channel
            for k, ky in enumerate((front + 4.2, front + 9.0, front + 14.0,
                                    front + 18.2)):
                kl = 1.55 - k * 0.10
                kw = 2.7 - k * 0.30
                box(m, cx - kw / 2, ky - kl / 2, cx + kw / 2, ky + kl / 2,
                    MOUTH_SILL + 0.12, MOUTH_SILL + 0.66, concrete_dark)
                box(m, cx - kw * .30, ky - kl * .30, cx + kw * .30,
                    ky + kl * .30, MOUTH_SILL + 0.66, MOUTH_SILL + 1.02,
                    steel)
            # timber jamb fenders
            for fx in (x0 + 0.15, x1 - 0.15):
                for fy in (front + 0.70, front + 3.4, bay_back - 1.2):
                    box(m, fx - 0.16, fy - 0.24, fx + 0.16, fy + 0.24,
                        MOUTH_SILL + 0.55, MOUTH_SILL + 3.1, timber)
        if lod == 0:
            # a ceiling crane beam across the mouth and its brackets
            box(m, x0 + 0.35, front + 2.4, x1 - 0.35, front + 2.75,
                lintel - 1.15, lintel - .85, steel)

    # --- board-formed concrete: formwork bands and pour joints ------------
    if lod < 2:
        # horizontal form bands across the basin wall (0.05 m proud)
        z = 0.55
        k = 0
        while z < ROOF_BASE - 0.4:
            band = 0.10 if k % 2 else 0.07
            face(m, (-half_x, front - band, z), (half_x, front - band, z),
                 (half_x, front - band, z + 0.055),
                 (-half_x, front - band, z + 0.055),
                 concrete_mid if k % 3 else stain)
            z += 1.45
            k += 1
        # vertical pour joints on the piers, 0.05 m proud
        for i in range(PENS + 1):
            jx = -half_x + pitch * i
            jx = min(max(jx, -half_x + .55), half_x - .55)
            face(m, (jx - .045, front - 0.06, 0.45),
                 (jx + .045, front - 0.06, 0.45),
                 (jx + .045, front - 0.06, ROOF_BASE - .55),
                 (jx - .045, front - 0.06, ROOF_BASE - .55), stain)
        # top weathering band under the roof edge
        face(m, (-half_x, front - 0.06, HEIGHT - 0.62),
             (half_x, front - 0.06, HEIGHT - 0.62),
             (half_x, front - 0.06, HEIGHT - 0.14),
             (-half_x, front - 0.06, HEIGHT - 0.14), concrete_mid)

    # --- stepped Fangrost bomb-deflection roof grid -----------------------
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
            # stepped primary girder: wide base course and a narrower cap
            box(m, x - .62, y_beam0, x + .62, y_beam1, HEIGHT, HEIGHT + .30,
                concrete_dark)
            box(m, x - .44, y_beam0, x + .44, y_beam1, HEIGHT + .30,
                HEIGHT + .78, concrete_mid)
            box(m, x - .30, y_beam0, x + .30, y_beam1, HEIGHT + .78,
                HEIGHT + 1.02, concrete_dark)
            for k in range(7):
                py = y_beam0 + (y_beam1 - y_beam0) * (k + .5) / 7
                box(m, x - .16, py - .16, x + .16, py + .16, HEIGHT + .30,
                    HEIGHT + .78, concrete_dark)
        # longitudinal secondary struts
        for y in sec_ys:
            box(m, -half_x + .55, y - .30, half_x - .55, y + .30, HEIGHT,
                HEIGHT + .26, concrete_dark)
            box(m, -half_x + .55, y - .21, half_x - .55, y + .21, HEIGHT + .70,
                HEIGHT + .92, concrete_dark)
            for k in range(PENS):
                px = xs[k] + (xs[k + 1] - xs[k]) * .5
                box(m, px - .14, y - .14, px + .14, y + .14, HEIGHT + .26,
                    HEIGHT + .70, concrete_dark)
        for x in xs:
            for y in sec_ys:
                box(m, max(x - .68, -half_x), y - .68,
                    min(x + .68, half_x), y + .68, HEIGHT + .86,
                    HEIGHT + 1.18, concrete_mid)
        # diagonal bracing in alternating bays of the outer rows
        for k in range(0, PENS, 2):
            xa, xb = xs[k], xs[k + 1]
            ya, yb = sec_ys[0], sec_ys[1]
            m.beam((xa + .4, ya, HEIGHT + .55), (xb - .4, yb, HEIGHT + .55),
                   .20, concrete_dark, sides=4)
    elif lod == 1:
        for x in xs[::5]:
            box(m, x - .62, y_beam0, x + .62, y_beam1, HEIGHT,
                HEIGHT + .70, concrete_dark)
        for y in (y_beam0 + (y_beam1 - y_beam0) / 3,
                  y_beam0 + 2 * (y_beam1 - y_beam0) / 3):
            box(m, -half_x, y - .35, half_x, y + .35, HEIGHT + .30,
                HEIGHT + .66, concrete_dark)

    # --- rooftop AA/flak work, casemates and vent stacks ------------------
    if lod < 2:
        casemate(m, -78.0, -26.0, 3.4, 2.9, concrete, mouth)
        casemate(m, 64.0, -34.0, 3.0, 2.6, concrete, mouth)
        aa_parapet(m, -8.0, -20.0, 3.6, 1.15, concrete, mouth)
        aa_parapet(m, 96.0, -8.0, 2.9, 1.00, concrete, mouth)
    if lod == 0:
        for x, y, w, d, h in ((-70.0, 55.0, 5.0, 4.0, 1.6),
                              (12.0, 60.0, 6.0, 4.5, 1.9),
                              (92.0, 52.0, 4.4, 4.0, 1.4),
                              (-24.0, 48.0, 3.6, 3.4, 1.25),
                              (48.0, 46.0, 4.2, 3.6, 1.5)):
            vent_stack(m, x, y, w, d, h, concrete, mouth)
        # two tall concrete ventilation shafts on the pen roof
        for x, y in ((-46.0, -12.0), (28.0, -18.0)):
            box(m, x - 1.6, y - 1.6, x + 1.6, y + 1.6, HEIGHT, HEIGHT + 2.4,
                concrete)
            box(m, x - 1.9, y - 1.9, x + 1.9, y + 1.9, HEIGHT + 2.4,
                HEIGHT + 2.7, concrete_dark)
        # rear blast doors recessed into the inland face
        for bx in (-74.0, -12.0, 54.0):
            box(m, bx - 2.7, back - .55, bx + 2.7, back, 0.0, 5.6,
                concrete_mid)
            box(m, bx - 2.15, back - .58, bx + 2.15, back - .38, .1, 5.1,
                steel)
            for k in range(4):
                box(m, bx - 2.0, back - .38, bx + 2.0, back - .31,
                    .7 + k * 1.05, .78 + k * 1.05, mouth)

    # --- rear deck: shadow step, parapet and drainage channel -------------
    face(m, (-half_x, split + .02, REAR_HEIGHT),
         (half_x, split + .02, REAR_HEIGHT),
         (half_x, split + .02, HEIGHT),
         (-half_x, split + .02, HEIGHT), concrete_dark)
    box(m, -half_x, split, half_x, split + 1.0, REAR_HEIGHT,
        REAR_HEIGHT + 1.1, concrete)
    if lod == 0:
        for x in (-90.0, -45.0, 0.0, 45.0, 90.0):
            face(m, (x - .07, split + 1.2, REAR_HEIGHT + .02),
                 (x + .07, split + 1.2, REAR_HEIGHT + .02),
                 (x + .07, back - 1.0, REAR_HEIGHT + .02),
                 (x - .07, back - 1.0, REAR_HEIGHT + .02), stain)
        face(m, (-half_x + 1.0, 40.0, REAR_HEIGHT + .02),
             (half_x - 1.0, 40.0, REAR_HEIGHT + .02),
             (half_x - 1.0, 40.7, REAR_HEIGHT + .02),
             (-half_x + 1.0, 40.7, REAR_HEIGHT + .02), stain)

    # --- waterline band and damp streaks ----------------------------------
    face(m, (-half_x, front - .10, 0.0), (half_x, front - .10, 0.0),
         (half_x, front - .10, MOUTH_SILL + 0.55),
         (-half_x, front - .10, MOUTH_SILL + 0.55), water)
    face(m, (-half_x - .10, front, 0.0), (-half_x - .10, front, 2.4),
         (-half_x - .10, split, 2.4), (-half_x - .10, split, 0.0), water)
    face(m, (half_x + .10, front, 0.0), (half_x + .10, front, 2.4),
         (half_x + .10, split, 2.4), (half_x + .10, split, 0.0), water)
    if lod == 0:
        for k in range(16):
            x = -half_x + 8.0 + k * 15.1
            if any(abs(x - (-half_x + pitch * (i + .5))) < MOUTH_W / 2 + 1.0
                   for i in range(PENS)):
                continue
            face(m, (x - .35, front - .06, ROOF_BASE - 3.6),
                 (x + .35, front - .06, ROOF_BASE - 3.6),
                 (x + .35, front - .06, ROOF_BASE - .6),
                 (x - .35, front - .06, ROOF_BASE - .6), concrete_mid)
        for sx in (-1, 1):
            for k in range(5):
                y = -60.0 + k * 28.0
                face(m, (sx * (half_x + .06), y - .35, 2.4),
                     (sx * (half_x + .06), y + .35, 2.4),
                     (sx * (half_x + .06), y + .35, REAR_HEIGHT - .8),
                     (sx * (half_x + .06), y - .35, REAR_HEIGHT - .8),
                     concrete_mid)

    # narrow roof parapet along the basin edge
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
