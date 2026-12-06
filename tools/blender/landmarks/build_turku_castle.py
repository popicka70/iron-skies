"""Turku Castle, the roofless ruin of 1944 (spec 0010 R29, Finland batch).

way/466736288 in the pinned Finland extract (historic=castle,
castle_type=fortress, start_date 1280s): a 144 x 67 m complex bearing
65.9 deg -- the west main block, a gate bay on the south face, the low
eastern ranges and a round tower lobe at the east end.  The two
``historic=castle_section`` ways (Päälinna, Esilinna) are internal
divisions of the same footprint and are not separate models.

1944 state: Soviet incendiary bombs set the castle alight on 3 July 1941
and the roofs burned away; the walls stood roofless until the 1946-61
restoration.  The PD Commons set "Turku castle after Soviet bombing 1941"
and the CC BY 4.0 "Turku Castle Eastern Facade (1946)" show exactly that:
standing pale-stone walls with empty window voids, intact gable ends, no
roofs and restoration scaffolding.  The model is therefore the ruin:
wall bands with open courts, window voids instead of floors, broken
parapets, the standing west gable and the round tower shell -- no roofs.
The pre-fire form (white walls, dark conical tower roofs, per the CC BY
2019 photograph and the Knutson plate) is NOT modelled; the cone roofs
were timber and burned with the rest.

Ground: the castle rock rises above the Aura river; the walls seat on
footings 3 m below the sampled terrace grade.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from build_bratislava_ruin import (_hash, _nearest_on_ring, _void,
                                   court_floor)
from build_hluboka_castle import (band_walls, convex_hull, dedupe,
                                  offset_ring, smooth_loop)
from gothic import face
from landmark_mesh import export, material

SIZE = (144.044, 67.394)   # the ring's oriented envelope (model_placement)
BASE = -3.0                # footings on the castle rock
WEST_TOP = 16.0            # main block wall head (1946 photo read)
EAST_TOP = 8.5             # eastern range walls
TOWER_TOP = 14.0           # round tower shell, cone lost in the 1941 fire
GABLE_PEAK = 24.0

# way/466736288 about the envelope centroid in the placement frame
# (+X bearing 65.9 deg along the long axis, +Y 90 deg left of it).
RING = [
    (51.5, 32.7), (51.5, 25.4), (48.8, 23.1), (51.6, 11.5),
    (52.0, 10.1), (52.7, 7.7), (53.6, 4.4), (54.0, 2.9),
    (57.3, -9.9), (60.8, -9.6), (64.1, -10.4), (67.2, -12.0),
    (69.6, -14.4), (71.3, -17.5), (72.0, -20.8), (71.8, -24.3),
    (70.5, -27.7), (68.2, -30.6), (65.1, -32.7), (61.6, -33.7),
    (57.9, -33.7), (54.4, -32.5), (51.4, -30.3), (49.2, -27.4),
    (48.0, -23.9), (46.9, -24.1), (31.7, -28.0), (30.5, -32.0),
    (23.5, -33.4), (20.6, -29.8), (13.8, -29.9), (7.7, -30.8),
    (5.4, -31.1), (5.6, -33.3), (4.7, -33.4), (3.4, -33.7),
    (3.0, -31.6), (2.6, -31.7), (0.2, -32.1), (-0.4, -28.5),
    (1.7, -28.0), (1.1, -23.8), (-0.7, -24.0), (-1.4, -20.4),
    (-3.7, -20.7), (-4.0, -18.9), (-7.8, -19.4), (-6.9, -24.9),
    (-15.9, -25.5), (-16.1, -20.8), (-19.9, -21.4), (-32.8, -22.1),
    (-60.4, -24.4), (-63.1, -16.3), (-67.8, -17.8), (-69.9, -11.6),
    (-70.3, -10.3), (-70.6, -9.3), (-71.9, -5.6), (-69.9, -4.9),
    (-67.5, -4.1), (-72.0, 10.7), (-68.0, 11.8), (-57.5, 14.3),
    (-51.7, 15.7), (-47.9, 16.4), (-40.6, 17.2), (-35.4, 17.4),
    (-29.0, 17.6), (-21.4, 17.7), (-8.5, 17.5), (-5.8, 17.5),
    (-6.7, 33.7), (36.8, 32.9),
]

TOWER = (60.3, -21.3, 11.7)   # round tower lobe: centre and radius


def split_at_x(ring, x, keep_left):
    """The ring cut at a vertical line, closed along it (clamp edges)."""
    out = []

    def keep(p):
        return p[0] <= x if keep_left else p[0] >= x

    n = len(ring)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        if keep(a):
            if not out or out[-1] != a:
                out.append(a)
        if keep(a) != keep(b):
            t = (x - a[0]) / (b[0] - a[0])
            out.append((x, a[1] + (b[1] - a[1]) * t))
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return dedupe(out)


def gable_wall(m, x0, x1, y0, y1, top, peak, mat):
    """A standing gable end: wall with a triangular head, extruded in x."""
    ym = (y0 + y1) / 2
    prof = [(y0, 0.0), (y1, 0.0), (y1, top), (ym, peak), (y0, top)]
    m.prism([(x0, y, z) for y, z in prof],
            [(x1, y, z) for y, z in prof], mat)


def void_rows(m, lod, ring, rows, w, h, pitch, dark, trim):
    """Window voids projected onto the wall faces along the hull edges."""
    hull = convex_hull(ring)
    for i in range(len(hull)):
        ax, ay = hull[i]
        bx, by = hull[(i + 1) % len(hull)]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < 7.0:
            continue
        count = max(1, round(length / pitch))
        for k in range(count):
            t = (k + .5) / count
            if t < .08 or t > .92:
                continue
            px, py = ax + dx * t, ay + dy * t
            qx, qy, ux, uy = _nearest_on_ring(ring, px, py)
            nx, ny = -uy, ux
            for z in rows:
                _void(m, qx, qy, ux, uy, nx, ny, z, w, h, dark)
                if lod == 0:
                    _void(m, qx, qy, ux, uy, nx, ny, z + h, w + .6, .4,
                          trim, depth=.2)
            if lod == 0:  # pilaster rib between the bays
                tb = (k + 1) / count
                if tb <= .94:
                    rx, ry = ax + dx * tb, ay + dy * tb
                    px2, py2, ux2, uy2 = _nearest_on_ring(ring, rx, ry)
                    _void(m, px2, py2, ux2, uy2, -uy2, ux2, 1.0, 1.0,
                          rows[-1] + h + 1.6, trim, depth=.20)


def broken_parapet(m, ring, top, shell):
    """Irregular chunks standing on the wall head, missing over some bays."""
    nd = len(ring)
    for i in range(nd):
        ax, ay = ring[i]
        bx, by = ring[(i + 1) % nd]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < 4.0 or _hash(i * 3 + 1) < .30:
            continue
        ux, uy = dx / length, dy / length
        nx, ny = -uy, ux
        cut = .30 + .40 * _hash(i * 7 + 2)
        rise = 1.0 + 2.0 * _hash(i * 5 + 3)
        t0, t1 = (1 - cut) / 2, (1 + cut) / 2
        lower = [(ax + ux * length * t + nx * .10,
                  ay + uy * length * t + ny * .10, top - .3)
                 for t in (t0, t1, t1, t0)]
        upper = [(x + nx * e * .9, y + ny * e * .9,
                  top + rise * (.6 + .5 * _hash(i * 11 + int(e + 1))))
                 for (x, y, _), e in zip(lower, (-1, -1, 1, 1))]
        m.prism(lower, upper, shell)


def rubble(m, lod, rock, court):
    """Fallen masonry scattered in the west court (deterministic)."""
    if lod >= 2:
        return
    cx = sum(p[0] for p in court) / len(court)
    cy = sum(p[1] for p in court) / len(court)
    for i in range(10):
        x = cx - 22 + 44 * _hash(i * 11 + 5)
        y = cy - 8 + 16 * _hash(i * 13 + 7)
        w, l = 1.2 + 2.2 * _hash(i * 17 + 3), 1.0 + 1.8 * _hash(i * 19 + 9)
        m.block(x, y, 0.0, w, l, .6 + 1.2 * _hash(i * 23 + 1), rock)


def build(mesh, lod):
    shell = material("Turku ruin stone", (.56, .53, .48), .95)
    trim = material("Brick dressings", (.47, .32, .25), .93)
    dark = material("Open window voids", (.05, .045, .04), .98,
                    double_sided=True)
    court = material("Court earth", (.38, .35, .29), .97)
    rock = material("Fallen masonry", (.45, .43, .40), .96)
    m = mesh

    west = split_at_x(RING, -4.0, True)
    east = split_at_x(RING, -4.0, False)
    w_in = smooth_loop(offset_ring(smooth_loop(west, 4, .35), -3.0), 3, .5)
    e_in = smooth_loop(offset_ring(smooth_loop(east, 4, .35), -2.5), 3, .5)

    # footings and wall bands
    m.prism([(x, y, BASE) for x, y in west],
            [(x, y, 0.0) for x, y in west], rock)
    m.prism([(x, y, BASE) for x, y in east],
            [(x, y, 0.0) for x, y in east], rock)
    band_walls(m, west, w_in, BASE, WEST_TOP, shell)
    band_walls(m, east, e_in, BASE, EAST_TOP, shell)
    court_floor(m, w_in, court)
    court_floor(m, e_in, court)

    # round tower shell at the east lobe, open top
    tx, ty, tr = TOWER
    outer = [(tx + math.cos(t) * tr, ty + math.sin(t) * tr)
             for t in (math.tau * i / 16 for i in range(16))]
    inner = [(tx + math.cos(t) * (tr - 2.5), ty + math.sin(t) * (tr - 2.5))
             for t in (math.tau * i / 16 for i in range(16))]
    band_walls(m, outer, inner, BASE, TOWER_TOP, shell)
    if lod < 2:
        band_walls(m, offset_ring(outer, .15), offset_ring(outer, -.10),
                   TOWER_TOP - .7, TOWER_TOP, trim)
        void_rows(m, lod, outer, (6.0, 10.5), 1.0, 1.8, 6.0, dark, trim)

    # standing west gable end
    gable_wall(m, -67.0, -63.5, -16.0, 16.0, WEST_TOP, GABLE_PEAK, shell)

    if lod >= 2:
        return

    # window voids: three rows on the main block, one on the east ranges
    void_rows(m, lod, west, (5.0, 9.2, 13.0), 1.4, 2.6, 6.5, dark, trim)
    void_rows(m, lod, east, (3.6,), 1.2, 2.0, 8.0, dark, trim)
    if lod == 0:  # string courses between the main block window rows
        for z in (8.2, 12.4):
            band_walls(m, offset_ring(west, .12), offset_ring(west, -.05),
                       z, z + .5, trim)
    # gate bay portal on the south face of the tab
    c = Masonry(mesh, lod, stone=(.56, .53, .48), trim=(.47, .32, .25),
                roof=(.3, .3, .3), base=BASE)
    f = face(1.0, -32.4, 0, 0, -1)
    c.arch(f, 0.0, 0.2, 3.2, 4.6, pane=dark)
    broken_parapet(m, west, WEST_TOP, shell)
    broken_parapet(m, east, EAST_TOP, shell)
    rubble(m, lod, rock, w_in)
    rubble(m, lod, rock, e_in)


if __name__ == "__main__":
    export("turku-castle", SIZE, build)