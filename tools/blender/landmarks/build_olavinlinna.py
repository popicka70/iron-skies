"""Olavinlinna (Olaf Castle), Savonlinna (spec 0010 R29, Finland batch).

relation/11335890 in the pinned Finland extract: the 1475-founded
island fortress (start_date 1475 on the relation; the present form dates
from the 1890s restoration under C.L. Engel and nothing in the
photograph record shows it damaged in the 1918 civil war or 1939-44, so
the 1944 state is the standing form).  The ring is the whole island
footprint, 168.9 x 91.4 m bearing 43.7 deg, with six inner holes (the
keep yard, the church yard, the outer bailey and the minor courts); the
bundle places the model on the outer ring only, so the courts are
floored and the plan still round-trips.

Massing read from the museum plan (Olavinlinna_pohjapiorros_EN) and the
CC BY 2025 aerial photograph: a pale granite curtain band along the ring
with the bastion bulges, the three round towers of the north (lake) face
-- Church, Bell and Kijl's tower, circle fits from the ring arcs give
centres (-52.6, 32.8), (-21.3, 32.1), (49.6, 36.8) at r ~9 -- with dark
verdigris cones; the gabled keep block in the west yard, the gabled
church with its slender spire in the church yard, low ranges in the
south and east courts, the gate house at the west curtain and the stump
of collapsed Saint Erik's tower in the inner court.  Wall walk ~9.5 m,
tower shafts ~2x the wall, cones read dark verdigris copper (2025 photo).

Ground: the fortress rock rises straight out of Lake Saimaa; a rock
shelf and footings seat the walls 6 m below the sampled island grade.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from build_bratislava_ruin import court_floor
from build_hluboka_castle import band_walls, dedupe, offset_ring, smooth_loop
from gothic import face
from landmark_mesh import export, material

SIZE = (168.850, 91.363)   # the ring's oriented envelope (model_placement)
BASE = -6.0                # fortress rock footings
WALL_TOP = 9.5             # curtain-wall walk (2025 aerial read)

# The three round curtain-wall towers, west to east: centre, radius,
# shaft top, cone height (circle fits of the north-face ring arcs).
TOWERS = [((-52.6, 32.8), 8.8, 17.5, 7.0),
          ((-21.3, 32.1), 9.2, 19.0, 7.5),
          ((49.6, 36.8), 8.9, 20.5, 8.0)]

# relation/11335890 outer ring about the envelope centroid in the
# placement frame, clockwise like the other landmark rings.
RING = [
    (-84.4, 38.3), (-80.5, 31.3), (-79.7, 29.9), (-75.5, 30.6),
    (-75.2, 25.7), (-75.1, 23.6), (-75.0, 23.2), (-69.2, 10.1),
    (-75.8, 4.5), (-75.9, -16.8), (-49.2, -16.3), (-37.8, -6.5),
    (-31.5, -13.6), (-14.4, -18.2), (-11.8, -27.0), (-0.7, -45.7),
    (11.7, -35.7), (14.4, -33.4), (19.5, -27.8), (24.2, -29.3),
    (32.5, -20.6), (43.4, -28.9), (65.5, -22.5), (64.7, -12.2),
    (70.4, -11.9), (72.4, -11.8), (83.1, -10.9), (84.4, 4.2),
    (77.3, 6.3), (72.2, 37.0), (63.6, 39.1), (58.0, 40.4),
    (56.5, 42.3), (54.8, 43.9), (52.4, 45.1), (49.9, 45.7),
    (47.3, 45.4), (45.1, 44.6), (44.0, 43.7), (43.0, 42.9),
    (41.9, 40.7), (-13.3, 37.0), (-15.0, 38.8), (-16.7, 40.2),
    (-18.9, 40.9), (-21.2, 41.3), (-23.7, 41.1), (-26.1, 40.2),
    (-28.1, 38.5), (-29.3, 36.4), (-44.6, 36.5), (-45.9, 38.6),
    (-47.8, 40.4), (-50.5, 41.4), (-53.3, 41.6), (-55.5, 41.1),
    (-57.5, 40.1), (-58.9, 39.1), (-59.9, 37.8), (-78.4, 45.7),
]


def clamp_offset(base, off, limit):
    """Pull miter-offset vertices back when a reflex corner explodes them.

    offset_ring clamps the miter denominator at .3, which still throws
    9-13 m spikes at the ring's sharp concave corners; those read as
    twisted sails in the band.  Cap the displacement at `limit` metres.
    """
    out = []
    for (bx, by), (x, y) in zip(base, off):
        dx, dy = x - bx, y - by
        d = math.hypot(dx, dy)
        if d > limit:
            x, y = bx + dx * limit / d, by + dy * limit / d
        out.append((x, y))
    return out


def cap_band(m, outer, inner, z, mat):
    """Close a band_walls tube with a flat walk cap at z.

    band_walls builds the two face strips only; from above the open slot
    between them reads as a sail at the sharp curtain ends.  Both loops
    have one vertex per ring point, so the cap is a quad strip.
    """
    v, f = [], []
    n = len(outer)
    for i in range(n):
        a, b = outer[i], outer[(i + 1) % n]
        c, d = inner[(i + 1) % n], inner[i]
        base = len(v)
        v.extend([(a[0], a[1], z), (b[0], b[1], z),
                  (c[0], c[1], z), (d[0], d[1], z)])
        f.append((base, base + 1, base + 2, base + 3))
    m.add(v, f, mat)


def gable_block(c, a, b, y, w, top, peak):
    """A gabled yard building: wall body plus pitched roof (Masonry)."""
    c.body(a, b, y, w, top)
    c.gable(a, b, y, w, top, peak)


def cone(m, cx, cy, z, r, h, mat, segs=12):
    verts = [(cx + math.cos(math.tau * i / segs) * r,
              cy + math.sin(math.tau * i / segs) * r, z)
             for i in range(segs)] + [(cx, cy, z + h)]
    m.add(verts, [[i, (i + 1) % segs, segs] for i in range(segs)], mat)


def build(mesh, lod):
    granite = material("Olavinlinna granite", (.62, .60, .55), .92)
    trim = material("Granite dressings", (.55, .52, .47), .9)
    rock = material("Fortress rock", (.42, .40, .37), .96)
    roof = material("Verdigris copper", (.16, .31, .28), .62)
    dark = material("Gate void", (.05, .045, .04), .98, double_sided=True)
    court = material("Court earth", (.38, .35, .29), .97)
    m = mesh

    ring = dedupe(RING)
    # The mapped ring carries ~8 m stitching jags on the south face; the
    # museum plan and the 2025 aerial show a smooth curtain, so the wall
    # band runs on a smoothed copy while rock and court floor keep the
    # mapped ring (the fit target).  Reversed to clockwise, the winding
    # band_walls and offset_ring expect (negative offset = inward).
    wall_ring = list(reversed(smooth_loop(ring, 9, .5)))
    pre = smooth_loop(wall_ring, 4, .35)
    inner = smooth_loop(clamp_offset(pre, offset_ring(pre, -4.0), 4.6), 6, .5)

    # rock shelf (beach ring) and island mass below the sampled grade
    shelf = offset_ring(wall_ring, 2.5)
    m.prism([(x, y, BASE) for x, y in shelf],
            [(x, y, -2.0) for x, y in shelf], rock)
    m.prism([(x, y, -2.0) for x, y in wall_ring],
            [(x, y, 0.0) for x, y in wall_ring], court)

    # curtain band with the walk cornice
    band_walls(m, wall_ring, inner, 0.0, WALL_TOP, granite)
    cap_band(m, wall_ring, inner, WALL_TOP, granite)
    if lod < 2:
        band_walls(m, offset_ring(wall_ring, .12), offset_ring(wall_ring, -.05),
                   WALL_TOP - .6, WALL_TOP, trim)

    # courtyard floor over the whole ring (the holes are open courts)
    court_floor(m, wall_ring, court)

    # the three round lake-face towers with verdigris cones
    for (tx, ty), tr, top, ch in TOWERS:
        outer = [(tx + math.cos(t) * (tr + .3), ty + math.sin(t) * (tr + .3))
                 for t in (math.tau * i / 16 for i in range(16))][::-1]
        inner_t = [(tx + math.cos(t) * (tr - 2.0), ty + math.sin(t) * (tr - 2.0))
                   for t in (math.tau * i / 16 for i in range(16))][::-1]
        band_walls(m, outer, inner_t, 0.0, top, granite)
        cap_band(m, outer, inner_t, top, granite)
        if lod < 2:
            band_walls(m, offset_ring(outer, .15), offset_ring(outer, -.10),
                       top - .8, top, trim)
        if lod == 0:
            cone(m, tx, ty, top, tr + .6, ch, roof, segs=16)
        else:
            cone(m, tx, ty, top, tr + .6, ch, roof, segs=8)

    # Saint Erik's tower stump in the inner court (collapsed 16th c.)
    stump = [(-19 + math.cos(t) * 3.5, -4 + math.sin(t) * 3.5)
             for t in (math.tau * i / 8 for i in range(8))][::-1]
    band_walls(m, stump, offset_ring(stump, -1.2), 0.0, 6.5, granite)

    if lod >= 2:
        return

    # gate house at the west curtain: face frame runs u along y, depth -x
    c = Masonry(mesh, lod, stone=(.62, .60, .55), trim=(.55, .52, .47),
                roof=(.16, .31, .28), base=0.0)
    f = face(-83.0, 0.0, 0.0, -1, 0)
    c.arch(f, 0.0, 0.0, 3.4, 5.0, pane=dark)
    gable_block(c, -83.0, -76.0, 0.0, 12.0, 11.0, 14.0)

    # keep block in the west yard
    gable_block(c, -64.0, -50.0, 0.0, 12.0, 12.0, 16.0)
    # church with slender spire in the church yard
    gable_block(c, -42.0, -33.0, 11.0, 10.0, 10.0, 13.5)
    shaft = [(-37.5 + math.cos(t) * 2.6, 11.0 + math.sin(t) * 2.6)
             for t in (math.tau * i / 8 for i in range(8))]
    m.prism([(x, y, 0.0) for x, y in shaft],
            [(x, y, 15.0) for x, y in shaft], granite)
    cone(m, -37.5, 11.0, 15.0, 3.0, 8.0, roof, segs=8)
    # low ranges in the south and east courts
    gable_block(c, -20.0, 6.0, -21.0, 6.0, 7.0, 9.5)
    gable_block(c, 20.0, 44.0, -11.0, 6.0, 7.0, 9.5)
    gable_block(c, 55.0, 70.0, 12.0, 8.0, 7.5, 10.0)


if __name__ == "__main__":
    export("olavinlinna", SIZE, build)