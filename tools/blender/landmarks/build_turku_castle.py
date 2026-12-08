"""Turku Castle, the roofless ruin of 1944 (spec 0010 R29, Finland batch).

way/466736288 in the pinned Finland extract (historic=castle,
castle_type=fortress, start_date 1280s): a 144 x 67 m complex bearing
65.9 deg -- the west main block, a gate bay on the south face, the low
eastern ranges and a round tower lobe at the east end.  The two
``historic=castle_section`` ways (Paaelinna, Esilinna) are internal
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

Round 4 (model-only polish, wave 14A): the chalky white shell is replaced
by weathered grey medieval granite/brick with a dark damp plinth, stacked
stone courses (a recessed field between proud course bands, so the plan is
unchanged), deep shadowed splayed embrasure voids with sills and broken
lintels, jagged wall-head crests with taller surviving fangs, courtyard
ruin stubs, a doorway and string courses on the round-tower shell, and
coping on the standing west gable.  The ear-clipped footing caps keep the
mapped OSM ring as the measured plan.

Ground: the castle rock rises above the Aura river; the walls seat on
footings 3 m below the sampled terrace grade.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from concave_cap import prism_ring
from build_bratislava_ruin import (_hash, _nearest_on_ring, court_floor)
from build_hluboka_castle import (convex_hull, dedupe, offset_ring,
                                  smooth_loop)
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

TOWER = (60.3, -21.3, 11.3)   # round tower lobe: centre and radius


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


def gable_wall(m, x0, x1, y0, y1, top, peak, mat, dress, lod):
    """A standing gable end: wall with a triangular head and coping."""
    ym = (y0 + y1) / 2
    prof = [(y0, 0.0), (y1, 0.0), (y1, top), (ym, peak), (y0, top)]
    m.prism([(x0, y, z) for y, z in prof],
            [(x1, y, z) for y, z in prof], mat)
    m.beam((x0, y0, top), (x0, ym, peak), .30, dress)
    m.beam((x0, ym, peak), (x0, y1, top), .30, dress)
    m.beam((x1, y0, top), (x1, ym, peak), .30, dress)
    m.beam((x1, ym, peak), (x1, y1, top), .30, dress)
    if lod == 0:
        for z in (5.0, 9.5):
            m.beam((x0, y0 + 1.0, z), (x0, y1 - 1.0, z), .26, dress)


def crest_wall(m, outer, inner, z_top, shell, damp, dress, brick, joint,
               lod, seed=0):
    """A roofless wall band with jagged head, stacked courses and a damp foot.

    The course bands stand proud of a field recessed 0.09 m, so the wall
    reads as masonry without projecting past the mapped ring (a vertical
    strip has no plan area, so the measured footprint is unchanged).
    """
    n = len(outer)
    field = offset_ring(outer, -.09)

    def top_at(i):
        base = z_top + (1.7 * _hash(i * 7 + seed) - .6)
        if _hash(i * 11 + seed) < .11:          # a bay lost its head
            base -= 2.6 + 1.9 * _hash(i * 5 + seed)
        if _hash(i * 13 + seed) < .11:          # a surviving fang
            base += 1.8 + 2.4 * _hash(i * 3 + seed)
        return max(1.2, base)

    tops = [top_at(i) for i in range(n)]
    v, f = [], []

    def quad(a, b, c, d):
        base = len(v)
        v.extend([a, b, c, d])
        f.append((base, base + 1, base + 2, base + 3))

    def face(loop, top, up):
        nn = len(loop)
        for i in range(nn):
            j = (i + 1) % nn
            p, q = loop[i], loop[j]
            if up:
                quad((p[0], p[1], BASE), (q[0], q[1], BASE),
                     (q[0], q[1], top[j]), (p[0], p[1], top[i]))
            else:
                quad((q[0], q[1], BASE), (p[0], p[1], BASE),
                     (p[0], p[1], top[i]), (q[0], q[1], top[j]))

    face(field, tops, True)
    face(inner, tops, False)
    for i in range(n):                          # top cap across the thickness
        j = (i + 1) % n
        quad((outer[i][0], outer[i][1], tops[i]),
             (outer[j][0], outer[j][1], tops[j]),
             (inner[j][0], inner[j][1], tops[j]),
             (inner[i][0], inner[i][1], tops[i]))
    m.add(v, f, shell)
    # damp granite plinth, alternating brick/stone courses and cordons
    band(m, outer, inner, BASE, 1.7, damp)
    z = 1.7
    course = 0
    while z < z_top - 1.2:
        h = 1.55 if course % 3 == 0 else 1.0
        h = min(h, z_top - 1.2 - z)
        if h > .05:
            band(m, outer if course % 2 == 0 else field, inner, z, z + h,
                 shell if course % 3 else brick)
        z += h
        course += 1
    for zc in (1.7, 4.25, 7.85, 11.4):
        if zc < z_top - 1.0:
            band(m, outer, inner, zc, zc + .40, dress)
    if lod == 0:
        z = 2.6
        while z < z_top - 3.0:
            band(m, field, inner, z, z + .08, joint)
            z += .95


def band(m, outer, inner, z0, z1, mat, *, out=0.0):
    """A thin proud course or plinth strip on the wall's outer face."""
    o = offset_ring(outer, out) if out else outer
    n = len(o)
    v, f = [], []

    def quad(a, b, c, d):
        base = len(v)
        v.extend([a, b, c, d])
        f.append((base, base + 1, base + 2, base + 3))

    for i in range(n):
        j = (i + 1) % n
        quad((o[i][0], o[i][1], z0), (o[j][0], o[j][1], z0),
             (o[j][0], o[j][1], z1), (o[i][0], o[i][1], z1))
    m.add(v, f, mat)


def deep_void(m, cx, cy, ux, uy, nx, ny, z, w, h, dark, trim, depth=.55,
              *, sill=True, lintel=True):
    """A splayed embrasure void: dark back, jambs, sill and lintel."""
    def at(t, e, zz):
        return (cx + ux * t + nx * e, cy + uy * t + ny * e, zz)

    o = (-w / 2, w / 2)
    i = (-w * .38, w * .38)
    m.add([at(i[0], -depth, z), at(i[1], -depth, z),
           at(i[1], -depth, z + h), at(i[0], -depth, z + h)],
          [(0, 1, 2, 3)], dark)
    for a, b in ((-1, 1), (1, -1)):
        m.add([at(a * w / 2, 0, z), at(a * w / 2, 0, z + h),
               at(b * w * .38, -depth, z + h), at(b * w * .38, -depth, z)],
              [(0, 1, 2, 3)], dark)
    m.add([at(o[0], 0, z + h), at(o[1], 0, z + h),
           at(i[1], -depth, z + h), at(i[0], -depth, z + h)],
          [(0, 1, 2, 3)], dark)
    if sill:
        m.beam(at(-w / 2 - .3, .05, z - .12), at(w / 2 + .3, .05, z - .12),
               .30, trim, depth=.55)
    if lintel:
        m.beam(at(-w / 2 - .25, .05, z + h), at(w / 2 + .25, .05, z + h),
               .24, trim, depth=.40)


def void_rows(m, lod, ring, rows, w, h, pitch, dark, trim, *, depth=.55,
              flip=False):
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
            nx, ny = (uy, -ux) if flip else (-uy, ux)
            for r, z in enumerate(rows):
                broken = _hash(i * 17 + k * 7 + r * 3) < .26
                hh = h + (.5 + .9 * _hash(i * 5 + k * 11)) if broken else h
                deep_void(m, qx, qy, ux, uy, nx, ny, z, w, hh, dark, trim,
                          depth, lintel=not broken)
                if lod == 0 and not broken:
                    # a stone transom splitting the opening
                    m.beam((qx - ux * w / 2, qy - uy * w / 2, z + h * .5),
                           (qx + ux * w / 2, qy + uy * w / 2, z + h * .5),
                           .14, trim)
            if lod == 0:  # pilaster rib between the bays
                tb = (k + 1) / count
                if tb <= .94:
                    rx, ry = ax + dx * tb, ay + dy * tb
                    px2, py2, ux2, uy2 = _nearest_on_ring(ring, rx, ry)
                    m.beam((px2, py2, rows[-1] + h + 1.2),
                           (px2, py2, rows[0] - .9), .26, trim, depth=.28)


def broken_parapet(m, ring, top, shell, trim, lod):
    """Irregular chunks and fallen merlons standing on the wall head."""
    nd = len(ring)
    for i in range(nd):
        ax, ay = ring[i]
        bx, by = ring[(i + 1) % nd]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < 3.0 or _hash(i * 3 + 1) < .36:
            continue
        ux, uy = dx / length, dy / length
        nx, ny = -uy, ux
        cut = .26 + .44 * _hash(i * 7 + 2)
        rise = .8 + 2.4 * _hash(i * 5 + 3)
        t0, t1 = (1 - cut) / 2, (1 + cut) / 2
        lower = [(ax + ux * length * t + nx * .02,
                  ay + uy * length * t + ny * .02, top - .4)
                 for t in (t0, t1, t1, t0)]
        upper = [(x + nx * (e - 1) * .45, y + ny * (e - 1) * .45,
                  top + rise * (.5 + .6 * _hash(i * 11 + int(e + 1))))
                 for (x, y, _), e in zip(lower, (-1, -1, 1, 1))]
        m.prism(lower, upper, shell)
        if lod == 0:
            m.beam((upper[0][0], upper[0][1], upper[0][2]),
                   (upper[1][0], upper[1][1], upper[1][2]), .22, trim)


def _edge_frame(ring, i, off):
    """Point on a clockwise court ring, offset inward, plus its tangent."""
    n = len(ring)
    ax, ay = ring[i - 1]
    bx, by = ring[(i + 1) % n]
    ux, uy = bx - ax, by - ay
    length = math.hypot(ux, uy) or 1.0
    ux, uy = ux / length, uy / length
    nx, ny = uy, -ux                      # inward for a clockwise ring
    px, py = ring[i]
    return px + nx * off, py + ny * off, ux, uy, nx, ny


def _inside(poly, x, y):
    """Ray-cast point-in-polygon (the court keeps its authored detail inside)."""
    inside = False
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        if (ay > y) != (by > y):
            t = (y - ay) / (by - ay)
            if x < ax + t * (bx - ax):
                inside = not inside
    return inside


def _corners_inside(poly, cx, cy, ux, uy, nx, ny, hl, hw):
    for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        if not _inside(poly, cx + ux * s * hl + nx * e * hw,
                       cy + uy * s * hl + ny * e * hw):
            return False
    return True


def _box_inside(poly, cx, cy, w, l):
    for dx, dy in ((-w / 2, -l / 2), (w / 2, -l / 2),
                   (w / 2, l / 2), (-w / 2, l / 2)):
        if not _inside(poly, cx + dx, cy + dy):
            return False
    return True


def _safe_edge(ring, frac, min_len=9.0):
    n = len(ring)
    target = int(n * frac)
    for d in range(n):
        i = (target + d) % n
        ax, ay = ring[i - 1]
        bx, by = ring[(i + 1) % n]
        if math.hypot(bx - ax, by - ay) >= min_len:
            return i
    return target


def masonry_rubble(m, lod, inner, outer, rock, brick, trim, dark, seed):
    """Ruined floor masonry mounds and tumbled brickwork in a court."""
    n = len(inner)
    for k in range(6):
        i = int(n * (k + .5) / 6)
        px, py, ux, uy, nx, ny = _edge_frame(
            inner, i, 3.0 + 3.5 * _hash(seed + k * 9 + 1))
        for j in range(8):
            ox = (2.0 * _hash(seed + k * 13 + j * 7) - 1.0) * 3.4
            oy = (2.0 * _hash(seed + k * 17 + j * 11) - 1.0) * 2.2
            w = 1.0 + 2.0 * _hash(seed + k * 19 + j * 5)
            l = .9 + 1.8 * _hash(seed + k * 23 + j * 3)
            h = .35 + 1.75 * _hash(seed + k * 29 + j * 2)
            cx, cy = px + ux * ox + nx * oy, py + uy * ox + ny * oy
            if _box_inside(outer, cx, cy, w, l):
                m.block(cx, cy, 0.0, w, l, h,
                        rock if j % 3 else trim)
        # tumbled brick courses sliding off the mound
        for j in range(6):
            ox = (2.0 * _hash(seed + k * 31 + j * 13) - 1.0) * 4.0
            oy = (2.0 * _hash(seed + k * 37 + j * 17) - 1.0) * 3.0
            cx, cy = px + ux * ox + nx * oy, py + uy * ox + ny * oy
            w = 1.0 + .8 * _hash(seed + k * 41 + j)
            l = .34 + .20 * _hash(seed + k * 43 + j)
            if _box_inside(outer, cx, cy, w, l):
                m.block(cx, cy, 0.0, w, l,
                        .18 + .30 * _hash(seed + k * 47 + j), brick)
        if lod == 0:
            # a dark collapsed cellar/culvert mouth under the heap edge
            if _box_inside(outer, px + nx * .6, py + ny * .6, 1.1, .9):
                m.block(px + nx * .6, py + ny * .6, 0.0, 1.1, .9, .55, dark)


def stair_flight(m, ring, outer, frac, shell, trim, dark, lod):
    """A broken stone stair flight climbing the inner wall face from grade."""
    i = _safe_edge(ring, frac)
    px, py, ux, uy, nx, ny = _edge_frame(ring, i, 0.0)
    for s in range(5):
        h = .42 * (s + 1)
        off = .55 * (s + .5)
        cx, cy = px + nx * off, py + ny * off
        if not _corners_inside(outer, cx, cy, ux, uy, nx, ny,
                               1.35 + .31, .31):
            return
        m.beam((cx - ux * 1.35, cy - uy * 1.35, h * .5),
               (cx + ux * 1.35, cy + uy * 1.35, h * .5),
               .62, trim if s < 4 else shell, depth=h, sides=4)
        if lod == 0:
            m.beam((cx - ux * 1.35, cy - uy * 1.35, h - .06),
                   (cx + ux * 1.35, cy + uy * 1.35, h - .06),
                   .70, trim, depth=.12, sides=4)
    # a fallen tread and a dark under-stair opening at grade
    fx, fy = px + nx * 3.4, py + ny * 3.4
    if _box_inside(outer, fx, fy, 1.5, .55):
        m.block(fx, fy, 0.0, 1.5, .55, .34, shell)
    if _box_inside(outer, px + nx * .55, py + ny * .55, 1.3, .80):
        m.block(px + nx * .55, py + ny * .55, 0.0, 1.3, .80, .70, dark)


def vault_springers(m, ring, outer, z, trim, shell, lod):
    """Corbelled vault springers projecting from a bare inner wall face."""
    n = len(ring)
    for k in range(6):
        i = _safe_edge(ring, (k + .5) / 6)
        px, py, ux, uy, nx, ny = _edge_frame(ring, i, .55)
        if not _corners_inside(outer, px, py, ux, uy, nx, ny, 1.25, .68):
            continue
        m.beam((px - ux * .95, py - uy * .95, z),
               (px + ux * .95, py + uy * .95, z),
               1.30, shell, depth=.70, sides=4)
        m.beam((px - ux * .75, py - uy * .75, z + .62),
               (px + ux * .75, py + uy * .75, z + .62),
               .85, trim, depth=.42, sides=4)
        if lod == 0:
            m.beam((px - ux * .55, py - uy * .55, z + .95),
                   (px + ux * .55, py + uy * .55, z + .95),
                   .45, trim, depth=.28, sides=4)


def rubble(m, lod, rock, court):
    """Fallen masonry scattered in the courts (deterministic)."""
    if lod >= 2:
        return
    cx = sum(p[0] for p in court) / len(court)
    cy = sum(p[1] for p in court) / len(court)
    for i in range(14):
        x = cx - 24 + 48 * _hash(i * 11 + 5)
        y = cy - 9 + 18 * _hash(i * 13 + 7)
        w, l = 1.0 + 2.4 * _hash(i * 17 + 3), .9 + 1.9 * _hash(i * 19 + 9)
        m.block(x, y, 0.0, w, l, .5 + 1.3 * _hash(i * 23 + 1), rock)



def ruin_stubs(m, lod, inner, shell, brick, dress, joint, dark):
    """Collapsed cross-wall runs standing on the courtyard floor."""
    if lod >= 2:
        return
    n = len(inner)
    for k in range(8):
        i = int(n * (k + .5) / 8)
        ax, ay = inner[i - 1]
        bx, by = inner[(i + 1) % n]
        ux, uy = bx - ax, by - ay
        L = math.hypot(ux, uy) or 1.0
        ux, uy = ux / L, uy / L
        nx, ny = uy, -ux          # inward from the clockwise court ring
        px, py = inner[i]
        px, py = px + nx * (2.0 + 4.0 * _hash(k * 9 + 1)), \
            py + ny * (2.0 + 4.0 * _hash(k * 9 + 1))
        w = 4.0 + 4.5 * _hash(k * 7 + 4)
        h = 1.2 + 3.6 * _hash(k * 5 + 2)
        lo = [(px + ux * s * w / 2 + nx * e * .40,
               py + uy * s * w / 2 + ny * e * .40, 0.0)
              for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        hi = [(x, y, h * (1.0 - .30 * _hash(k * 13 + j))) for j, (x, y, _)
              in enumerate(lo)]
        m.prism(lo, hi, shell)
        # a bonded, stepped continuation standing on part of the stub
        if lod < 2:
            s0, s1 = -.30, .34
            w2 = w * (s1 - s0)
            cx2 = px + ux * w * (s0 + s1) * .5
            cy2 = py + uy * w * (s0 + s1) * .5
            h2 = h * (.55 + .32 * _hash(k * 23 + 5))
            lo2 = [(cx2 + ux * s * w2 / 2 + nx * e * .34,
                    cy2 + uy * s * w2 / 2 + ny * e * .34, h * .55)
                   for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            hi2 = [(x, y, h + h2 * (1.0 - .45 * _hash(k * 29 + j)))
                   for j, (x, y, _) in enumerate(lo2)]
            m.prism(lo2, hi2, shell)
            if lod == 0:
                m.beam((lo2[0][0], lo2[0][1], h + .25),
                       (lo2[1][0], lo2[1][1], h + .25), .26, dress)
        # a brick lift and a dark door/lancet void in the stub
        if lod == 0:
            m.beam((lo[0][0], lo[0][1], h * .55),
                   (lo[1][0], lo[1][1], h * .55), .34, brick)
            m.beam((hi[0][0], hi[0][1], hi[0][2]),
                   (hi[1][0], hi[1][1], hi[1][2]), .20, dress)
            for zc in (.95,):
                if zc < h - .35:
                    m.beam((lo[0][0], lo[0][1], zc),
                           (lo[1][0], lo[1][1], zc), .22, brick)
        if _hash(k * 17 + 3) < .7:
            cxx = px + nx * .42
            cyy = py + ny * .42
            deep_void(m, cxx, cyy, ux, uy, nx, ny, .3,
                      1.2 + .6 * _hash(k * 3), min(h - .6, 2.4), dark, dress,
                      .55)
            if lod == 0 and h > 3.6:
                deep_void(m, cxx, cyy, ux, uy, nx, ny, 2.9,
                          .95, min(h - 3.2, 1.5), dark, dress, .45)


def build(mesh, lod):
    shell = material("Weathered Turku granite", (.175, .158, .132), .95)
    brick = material("Medieval brick banding", (.185, .080, .056), .94)
    trim = material("Weathered dressings", (.255, .232, .196), .92)
    joint = material("Recessed mortar joint", (.096, .088, .078), .97)
    damp = material("Damp plinth", (.062, .059, .055), .96)
    dark = material("Deep embrasure void", (.024, .021, .019), .98,
                    double_sided=True)
    court = material("Court earth and rubble", (.155, .140, .116), .97)
    rock = material("Fallen masonry", (.195, .178, .152), .96)
    m = mesh

    west = split_at_x(RING, -4.0, True)
    east = split_at_x(RING, -4.0, False)
    w_in = smooth_loop(offset_ring(smooth_loop(west, 4, .35), -3.0), 3, .5)
    e_in = smooth_loop(offset_ring(smooth_loop(east, 4, .35), -2.5), 3, .5)

    # Footings: ear-clipped caps keep the measured plan on the true ring.
    prism_ring(m, list(reversed(west)), BASE, 0.0, rock)
    prism_ring(m, list(reversed(east)), BASE, 0.0, rock)

    # Jagged, roofless wall bands with stacked courses.
    crest_wall(m, west, w_in, WEST_TOP, shell, damp, trim, brick, joint,
               lod, seed=3)
    crest_wall(m, east, e_in, EAST_TOP, shell, damp, trim, brick, joint,
               lod, seed=9)
    court_floor(m, w_in, court)
    court_floor(m, e_in, court)

    # Round tower shell at the east lobe: courses, embrasures, broken top.
    tx, ty, tr = TOWER
    outer = [(tx + math.cos(t) * tr, ty + math.sin(t) * tr)
             for t in (math.tau * i / 24 for i in range(24))]
    inner = [(tx + math.cos(t) * (tr - 2.6), ty + math.sin(t) * (tr - 2.6))
             for t in (math.tau * i / 24 for i in range(24))]
    crest_wall(m, outer, inner, TOWER_TOP, shell, damp, trim, brick,
               joint, lod, seed=21)
    if lod < 2:
        for z in (4.6, 8.6, 12.2):
            band(m, outer, inner, z, z + .36, trim, out=.06)
        # a dark arched doorway at the court-side foot of the tower
        f = face(tx, ty + tr + .06, 0, 0, 1)
        c = Masonry(mesh, lod, stone=(.30, .28, .245), trim=(.36, .335, .295),
                    roof=(.3, .3, .3), base=BASE)
        c.arch(f, 0.0, .4, 2.6, 4.2, pane=dark)
        void_rows(m, lod, outer, (6.2, 10.4), 1.1, 2.0, 6.2, dark, trim,
                  depth=1.0, flip=True)
        void_rows(m, lod, outer, (3.0, 8.6), .45, 1.4, 3.4, dark, trim,
                  depth=1.15, flip=True)
        broken_parapet(m, outer, TOWER_TOP, shell, trim, lod)

    # Standing west gable end with coping.
    gable_wall(m, -67.0, -63.5, -16.0, 16.0, WEST_TOP, GABLE_PEAK, shell,
               trim, lod)

    if lod >= 2:
        return

    # window voids: three rows on the main block, one on the east ranges
    void_rows(m, lod, west, (5.2, 9.4, 13.2), 1.5, 2.7, 6.5, dark, trim,
              depth=.85)
    void_rows(m, lod, east, (3.8,), 1.2, 2.1, 8.0, dark, trim, depth=.70)
    if lod == 0:  # string courses between the main block window rows
        for z in (8.4, 12.6):
            band(m, offset_ring(west, -.02), w_in, z, z + .5, trim)
    # gate bay portal on the south face of the tab
    f = face(1.0, -32.4, 0, 0, -1)
    c = Masonry(mesh, lod, stone=(.30, .28, .245), trim=(.36, .335, .295),
                roof=(.3, .3, .3), base=BASE)
    c.arch(f, 0.0, 0.2, 3.4, 5.0, pane=dark)
    broken_parapet(m, west, WEST_TOP, shell, trim, lod)
    broken_parapet(m, east, EAST_TOP, shell, trim, lod)
    ruin_stubs(m, lod, w_in, shell, brick, trim, joint, dark)
    ruin_stubs(m, lod, e_in, shell, brick, trim, joint, dark)
    rubble(m, lod, rock, w_in)
    rubble(m, lod, rock, e_in)
    # Floor rubble mounds, tumbled brickwork, broken stairs and vault
    # springers inside the bare open courts (all seated on the court floor).
    masonry_rubble(m, lod, w_in, west, rock, brick, trim, dark, seed=31)
    masonry_rubble(m, lod, e_in, east, rock, brick, trim, dark, seed=67)
    if lod == 0:
        for frac in (.28, .72):
            stair_flight(m, w_in, west, frac, shell, trim, dark, lod)
        stair_flight(m, e_in, east, .55, shell, trim, dark, lod)
        vault_springers(m, w_in, west, 6.6, trim, shell, lod)
        vault_springers(m, e_in, east, 4.4, trim, shell, lod)


if __name__ == "__main__":
    export("turku-castle", SIZE, build)
