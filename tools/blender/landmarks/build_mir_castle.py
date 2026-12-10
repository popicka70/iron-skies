"""Mir Castle (spec 0010, Belarus batch) — 1944 state, round 43V.

The 1522-founded Radziwill palace-castle: a square court of about 75 m with
five corner and gate towers of dark red brick with white plaster dressings,
and the three-storey Renaissance palace wings standing inside the north and
east curtain walls, taller than the wall walk.

1944 state (see docs/art/landmark-references.md, Belarus R30): the masonry
stands complete but the castle was long neglected — the palace ranges read as
empty window grids with jagged wall tops, the north range roofless, the east
range carrying the 1922-38 restoration roof, and the towers as square lower
storeys with blind-arcade bands turning into octagonal upper tiers crowned by
weathered tile caps.

Round 43V architectural polish (model-only; the placement frame, origins,
Grade and height envelope are unchanged):
* coursed dressed-stone plinth and coping round the whole curtain and the
  tower feet, with double plaster string courses;
* a whitewashed blind-arcade frieze band and a corbelled machicolation frieze
  under the wall walk, with narrow loopholes and Flemish course lines;
* the five square-to-octagonal towers gain three tiers of recessed
  whitewashed arched/rectangular niches per face, chamfered stone quoins, a
  corbelled machicolation frieze at both storey transitions, and steeply
  pitched eight-sided tiled pyramids with tile courses, hip ribs and a brick
  finial (apex unchanged: gate 30.0 m, corners 27.5 m);
* the courtyard faces gain a two-tier arched loggia gallery, plastered
  window surrounds with sills and hood moulds, a stone cornice, and jagged
  roofless wall tops on the north range beside the roofed east range with
  tile courses, ridge and gabled dormers.

Colour is texture-free PBR: warm terracotta brick, cream plaster, weathered
ceramic tile, all capped at or below 0.425 linear RGB (wave 43V cap 0.43).

Massing from the OSM tower ways (229530949-52/55, circle fits about the way
centres, r 5.75-6.46 m): the square lower storeys are inscribed in those
circles, the octagonal upper tiers at r*0.95.

Frame: the model is authored in the placement frame of the manual toml
rectangle (heading 100.86 deg, 83.213 x 75.818 m); +X runs along the north
wall NW->NE, origin at the plan bbox centre. Tower centres and the wall lines
come from mir_frame.py (shapely circle fits of the OSM rings). Ground: the
castle hill is taken by the terrain; footings seat 2.5 m below the sampled
grade and the 16th-century earth rampart stays a grade berm.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_bratislava_ruin import court_floor
from build_hluboka_castle import dedupe, offset_ring
from landmark_mesh import export, material

SIZE = (83.213, 75.818)     # the manual ring's oriented envelope
BASE = -6.0                 # continuous footings below the sampled grade
WALL_TOP = 11.5             # curtain walk (sources: walls 10-12 m)
PAL_TOP = 13.6              # palace wings: three storeys, above the walk

# Outward offsets for applied detail.  Two parallel same-facing planes closer
# than 0.03 m read as z-fighting at range, so every applied layer sits on this
# ladder (0.05 m steps) and proud faces are never duplicated.
L1, L2, L3, L4 = 0.05, 0.10, 0.16, 0.22

# OSM circle fits about the way centroids, in the placement frame:
# centre, radius.
TOWERS = {
    "gate": ((-33.01, 0.28), 6.29),
    "se": ((31.64, -30.95), 6.36),
    "ne": ((34.55, 30.85), 6.46),
    "nw": ((-29.37, 30.56), 5.90),
    "sw": ((-35.26, -30.63), 5.75),
}
TOWER_APEX = {"gate": 30.0}      # corners: 27.5 m (mirzamak.by, measured)
CORNER_APEX = 27.5

# Curtain wall centre lines between tower centres (gate mid-west).
WALLS = [("sw", "se"), ("se", "ne"), ("ne", "nw"), ("nw", "gate"),
         ("gate", "sw")]
WALL_OUT, WALL_IN = 1.0, 2.0    # faces outside/inside the centre line

# Palace wings (court-face line, extent along it, depth behind it).
# North wing face at y = 20.8 against the curtain inner face; east wing
# face at x = 23.5; the two shells overlap at the north-east corner.
PALACE_N = ((-29.37, 20.8), (34.55, 20.8), 7.8)
PALACE_E = ((23.5, -30.95), (23.5, 30.85), 7.5)
EAVE_HALF_ROOF_Y = -2.0       # east wing: roof over the south half only

# Upper-storey window rows on the palace court faces: (z sill, height).
ROWS = [(5.2, 2.2), (8.8, 2.2)]
PITCH = 3.4


def circle(cx, cy, r, segs, phase=0.0):
    return [(cx + math.cos(phase + math.tau * i / segs) * r,
             cy + math.sin(phase + math.tau * i / segs) * r)
            for i in range(segs)]


def cone(m, cx, cy, z, r, h, mat, segs):
    verts = [(cx + math.cos(math.tau * i / segs) * r,
              cy + math.sin(math.tau * i / segs) * r, z)
             for i in range(segs)] + [(cx, cy, z + h)]
    m.add(verts, [[i, (i + 1) % segs, segs] for i in range(segs)], mat)


def prism(m, ring, z0, z1, mat, cap_top=True):
    n = len(ring)
    v = [(x, y, z0) for x, y in ring] + [(x, y, z1) for x, y in ring]
    f = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    if cap_top:
        f.append(tuple(range(n, 2 * n)))
    m.add(v, f, mat)


def square(m, cx, cy, half, z0, z1, mat):
    prism(m, [(cx - half, cy - half), (cx + half, cy - half),
              (cx + half, cy + half), (cx - half, cy + half)], z0, z1, mat)


def sloped(m, cx, cy, levels, segs, mat, phase=0.0, cap_top=True):
    """Faceted revolve from (z, r) levels; no bottom cap (it is buried)."""
    v = []
    for z, r in levels:
        for i in range(segs):
            a = phase + math.tau * i / segs
            v.append((cx + math.cos(a) * r, cy + math.sin(a) * r, z))
    f = []
    for k in range(len(levels) - 1):
        b0, b1 = k * segs, (k + 1) * segs
        f.extend((b0 + i, b0 + (i + 1) % segs, b1 + (i + 1) % segs, b1 + i)
                 for i in range(segs))
    if cap_top:
        f.append(tuple(range((len(levels) - 1) * segs, len(levels) * segs)))
    m.add(v, f, mat)


def tiled_pyramid(m, cx, cy, z0, z1, r, segs, tile, rib, lod, phase=0.0):
    """Eight-sided tiled pyramid with tile courses, hip ribs and a finial."""
    h = z1 - z0
    levels = [(z0 + h * t, max(.035, r * (1 - t))) for t in
              (0.0, .36, .64, .85, 1.0)]
    sloped(m, cx, cy, levels, segs, tile, phase)
    if lod == 0:
        for t in (.16, .40, .62, .82):
            rr = r * (1 - t)
            sloped(m, cx, cy, [(z0 + h * t, rr + .07), (z0 + h * t + .11, rr + .05)],
                   segs, tile, phase, cap_top=False)
    for i in range(segs):
        a = phase + math.tau * i / segs
        m.beam((cx + math.cos(a) * (r * 1.02), cy + math.sin(a) * (r * 1.02), z0 + .04),
               (cx + math.cos(a) * .22, cy + math.sin(a) * .22, z1 - .24),
               .15 if lod == 0 else .18, rib, depth=.11, sides=4)
    # Brick finial closing the apex (never above the authored envelope).
    m.block(cx, cy, z1 - .48, .40, .40, .48, rib, top=(.20, .20))


def wall_band(m, a, b, z0, z1, mat):
    """Straight curtain segment from tower centre a to b (ends buried)."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    l = math.hypot(ux, uy)
    ux, uy = ux / l, uy / l
    nx, ny = uy, -ux
    ext = 1.5   # run the ends into the towers
    ax, ay = a[0] - ux * ext, a[1] - uy * ext
    bx, by = b[0] + ux * ext, b[1] + uy * ext

    def quad(p, q, w, flip):
        ox, oy = nx * w, ny * w
        if flip:
            m.add([(q[0] + ox, q[1] + oy, z0), (p[0] + ox, p[1] + oy, z0),
                   (p[0] + ox, p[1] + oy, z1), (q[0] + ox, q[1] + oy, z1)],
                  [(0, 1, 2, 3)], mat)
        else:
            m.add([(p[0] + ox, p[1] + oy, z0), (q[0] + ox, q[1] + oy, z0),
                   (q[0] + ox, q[1] + oy, z1), (p[0] + ox, p[1] + oy, z1)],
                  [(0, 1, 2, 3)], mat)
    quad((ax, ay), (bx, by), WALL_OUT, False)
    quad((ax, ay), (bx, by), -WALL_IN, True)
    # walk cap
    m.add([(ax + nx * WALL_OUT, ay + ny * WALL_OUT, z1),
           (bx + nx * WALL_OUT, by + ny * WALL_OUT, z1),
           (bx - nx * WALL_IN, by - ny * WALL_IN, z1),
           (ax - nx * WALL_IN, ay - ny * WALL_IN, z1)],
          [(0, 1, 2, 3)], mat)


def band_quad(m, a, b, nx, ny, w, z0, z1, mat, ext=1.5):
    """One plaster band strip along a wall line offset w from the centre."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    l = math.hypot(ux, uy)
    ux, uy = ux / l, uy / l
    ox, oy = nx * w, ny * w
    p = (a[0] - ux * ext + ox, a[1] - uy * ext + oy)
    q = (b[0] + ux * ext + ox, b[1] + uy * ext + oy)
    m.add([(p[0], p[1], z0), (q[0], q[1], z0), (q[0], q[1], z1),
           (p[0], p[1], z1)], [(0, 1, 2, 3)], mat)


def dark_quad(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10):
    """One dark window panel straddling a flat face."""
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] +
          [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def framed_window(m, cx, cy, ux, uy, nx, ny, z, w, h, void, plaster,
                  depth=.16, lod=0):
    """Dark void with white plaster sill and lintel bands (the surrounds)."""
    dark_quad(m, cx, cy, ux, uy, nx, ny, z, w, h, void, depth)
    if lod < 2:
        for zs, zh in ((z - .22, .20), (z + h, .16)):
            band_quad_line(m, cx, cy, ux, uy, nx, ny, zs, w * 1.55, zh,
                           plaster, off=L1)


def band_quad_line(m, cx, cy, ux, uy, nx, ny, z, length, h, mat, *, off=L1):
    """A plaster band strip centred on a point on a flat face."""
    ox, oy = nx * off, ny * off
    a = (cx - ux * length / 2 + ox, cy - uy * length / 2 + oy)
    b = (cx + ux * length / 2 + ox, cy + uy * length / 2 + oy)
    m.add([(a[0], a[1], z), (b[0], b[1], z), (b[0], b[1], z + h),
           (a[0], a[1], z + h)], [(0, 1, 2, 3)], mat)


def _arch_pts(z0, w, h, n):
    hw = w * 0.5
    r = hw
    spring = z0 + max(0.2, h - r)
    pts = [(-hw, z0), (hw, z0), (hw, spring)]
    for i in range(1, n):
        a = math.pi * i / n
        pts.append((r * math.cos(a), spring + r * math.sin(a)))
    pts.append((-hw, spring))
    return pts


def _face_panel(m, cx, cy, ux, uy, nx, ny, z0, w, h, mat, arched, lod,
                *, off=L1):
    pts2 = _arch_pts(z0, w, h, (10, 6, 3)[lod]) if arched else \
        [(-w / 2, z0), (w / 2, z0), (w / 2, z0 + h), (-w / 2, z0 + h)]
    pts = [(cx + ux * u + nx * off, cy + uy * u + ny * off, z) for u, z in pts2]
    m.add(pts, [tuple(range(len(pts)))], mat)


def plaster_niche(m, cx, cy, ux, uy, nx, ny, z0, w, h, plaster, void, lod,
                  *, arched=True):
    """Recessed whitewashed lime-plaster Belarusian Gothic niche."""
    _face_panel(m, cx, cy, ux, uy, nx, ny, z0, w, h, plaster, arched, lod,
                off=L1)
    _face_panel(m, cx, cy, ux, uy, nx, ny, z0 + 0.30, w * 0.58, h * 0.70,
                void, arched, lod, off=L2)


def corner_quoins(m, cx, cy, half, z0, z1, stone, lod, *, width=0.74,
                  height=0.66):
    """Alternating dressed stone quoins on the four corners of a square storey."""
    if lod >= 2:
        return
    n = max(2, int((z1 - z0) / height))
    for i in range(n):
        z = z0 + i * height
        if z + height > z1:
            break
        for sx in (-1, 1):
            for sy in (-1, 1):
                w = width if i % 2 == 0 else width * 0.62
                _rbox_xy(m, cx + sx * half, cy + sy * half, 0.0, w, w, z,
                         z + height * 0.88, stone)


def _rbox_xy(m, cx, cy, yaw, w, l, z0, z1, mat, *, top=None):
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    hw, hl = w / 2, l / 2
    tw, tl = (top or (w, l))
    tw, tl = tw / 2, tl / 2

    def ring(dx_off, dy_off, z, a, b):
        return [(cx + dx * a * c - dy * b * s, cy + dx * a * s + dy * b * c, z)
                for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.prism(ring(0, 0, z0, hw, hl), ring(0, 0, z1, tw, tl), mat)


def machicolation(m, a, b, nx, ny, z, stone, brick, lod, *, pitch=1.75,
                  proj=0.56, h=1.34):
    """Corbelled machicolation frieze band: brackets, floor slab, parapet."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    l = math.hypot(ux, uy)
    ux, uy = ux / l, uy / l
    yaw = math.degrees(math.atan2(uy, ux))
    ext = 0.55
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    n = max(2, int(l / pitch))
    if lod == 0:
        for i in range(n):
            t = (i + 0.5) / n
            px, py = a[0] + ux * l * t + nx * (WALL_OUT + .19), \
                a[1] + uy * l * t + ny * (WALL_OUT + .19)
            _rbox_xy(m, px, py, yaw, pitch * .42, .52, z - .58, z, stone,
                     top=(pitch * .34, .40))
    # overhanging machicolation floor slab
    _rbox_xy(m, mx + nx * (WALL_OUT + .20), my + ny * (WALL_OUT + .20), yaw,
             l + ext, .74, z, z + .30, stone)
    # parapet band with a plaster face and a brick coping
    _rbox_xy(m, mx + nx * (WALL_OUT + .10), my + ny * (WALL_OUT + .10), yaw,
             l + ext, .42, z + .30, z + h - .18, brick)
    if lod == 0:
        _rbox_xy(m, mx + nx * (WALL_OUT + .13), my + ny * (WALL_OUT + .13), yaw,
                 l + ext + .06, .08, z + h - .34, z + h - .22, stone)
    _rbox_xy(m, mx + nx * (WALL_OUT + .12), my + ny * (WALL_OUT + .12), yaw,
             l + ext + .10, .10, z + h - .18, z + h, brick)


def blind_frieze(m, a, b, nx, ny, z0, h, plaster, void, lod, *, pitch=2.15):
    """Whitewashed blind-arcade frieze band along the outer wall face."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    l = math.hypot(ux, uy)
    ux, uy = ux / l, uy / l
    n = max(2, int(l / pitch))
    for i in range(n):
        t = (i + 0.5) / n
        px = a[0] + ux * l * t + nx * (WALL_OUT + .01)
        py = a[1] + uy * l * t + ny * (WALL_OUT + .01)
        plaster_niche(m, px, py, ux, uy, nx, ny, z0, pitch * .60, h - .22,
                      plaster, void, lod, arched=True)
    band_quad_line(m, a[0] + ux * l / 2, a[1] + uy * l / 2, ux, uy, nx, ny,
                   z0 - .22, l - .3, .22, plaster, off=L1)
    band_quad_line(m, a[0] + ux * l / 2, a[1] + uy * l / 2, ux, uy, nx, ny,
                   z0 + h - .02, l - .3, .18, plaster, off=L1)


def loggia(m, x0, y0, x1, y1, nx, ny, z0, z1, stone, plaster, void, lod):
    """Two-tier Renaissance arcade loggia along a court face."""
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 3.0:
        return
    ux, uy = dx / L, dy / L
    yaw = math.degrees(math.atan2(dy, dx))
    n = max(2, int(L // 3.2))
    bay = L / n
    # ground floor: deep shadowed arcade with a white plaster surround
    for i in range(n):
        t = (i + 0.5) / n
        px, py = x0 + dx * t, y0 + dy * t
        _face_panel(m, px + nx * .06, py + ny * .06, ux, uy, nx, ny, z0 + .45,
                    bay * .66, z1 - z0 - 1.05, plaster, True, lod, off=L2)
        _face_panel(m, px + nx * .06, py + ny * .06, ux, uy, nx, ny, z0 + .58,
                    bay * .50, z1 - z0 - 1.30, void, True, lod, off=L2 + .07)
    if lod < 2:
        # upper gallery: smaller arched openings over a projecting string course
        mid = z0 + (z1 - z0) * .52
        band_quad_line(m, (x0 + x1) / 2 + nx * .04, (y0 + y1) / 2 + ny * .04,
                       ux, uy, nx, ny, mid, L, .26, stone)
        for i in range(n):
            t = (i + 0.5) / n
            px, py = x0 + dx * t, y0 + dy * t
            _face_panel(m, px + nx * .06, py + ny * .06, ux, uy, nx, ny,
                        mid + .36, bay * .52, (z1 - mid) - .78, plaster, True,
                        lod, off=L2)
            _face_panel(m, px + nx * .06, py + ny * .06, ux, uy, nx, ny,
                        mid + .44, bay * .38, (z1 - mid) - .96, void, True,
                        lod, off=L2 + .07)
        # piers between the bays and a cornice above
        for i in range(n + 1):
            t = i / n
            px, py = x0 + dx * t, y0 + dy * t
            _rbox_xy(m, px + nx * .12, py + ny * .12, yaw, .52, .38, z0,
                     z1 - .42, plaster)
        _rbox_xy(m, (x0 + x1) / 2 + nx * .15, (y0 + y1) / 2 + ny * .15, yaw,
                 L, .44, z1 - .42, z1 - .06, stone)


def tower(m, name, lod, mats):
    """Stepped tower: square lower storey, octagonal upper tier, tiled pyramid."""
    brick, plaster, cap, void = mats["brick"], mats["plaster"], \
        mats["cap"], mats["void"]
    stone, tile, rib = mats["stone"], mats["tile"], mats["rib"]
    (cx, cy), r = TOWERS[name]
    gate = name == "gate"
    low_top = 16.4 if gate else 13.2
    up_top = 24.2 if gate else 19.2
    apex = TOWER_APEX.get(name, CORNER_APEX)
    half = r * .72                       # square storey inscribed in the ring
    segs = {0: 8, 1: 8, 2: 8}[lod]

    # dressed-stone plinth course round the tower foot
    square(m, cx, cy, half + .26, -0.2, 1.10, stone)
    square(m, cx, cy, half + .20, 1.10, 1.34, plaster)

    if gate and lod < 2:
        # west-east passage: side boxes + lintel, dark faces inside
        pw = 1.8
        prism(m, [(cx - half, cy - half), (cx + half, cy - half),
                  (cx + half, cy - pw), (cx - half, cy - pw)],
              BASE, low_top, brick)
        prism(m, [(cx - half, cy + pw), (cx + half, cy + pw),
                  (cx + half, cy + half), (cx - half, cy + half)],
              BASE, low_top, brick)
        prism(m, [(cx - half, cy - pw), (cx + half, cy - pw),
                  (cx + half, cy + pw), (cx - half, cy + pw)],
              5.0, low_top, brick)
        # dark passage roof line + faces
        m.add([(cx - half, cy - pw, BASE), (cx + half, cy - pw, BASE),
               (cx + half, cy - pw, 5.0), (cx - half, cy - pw, 5.0)],
              [(0, 1, 2, 3)], void)
        m.add([(cx - half, cy + pw, BASE), (cx + half, cy + pw, BASE),
               (cx + half, cy + pw, 5.0), (cx - half, cy + pw, 5.0)],
              [(1, 0, 3, 2)], void)
        # pale arch surround on the west face
        band_quad_line(m, cx - half - .05, cy, 0, 1, -1, 0, 4.8, 4.6, .4,
                       plaster, off=L1)
    else:
        square(m, cx, cy, half, BASE, low_top, brick)

    # chamfered dressed-stone quoins on the square storey
    corner_quoins(m, cx, cy, half + 0.10, 1.5, low_top - 0.5, stone, lod,
                  width=0.78, height=0.72)

    # plaster string course and corbelled machicolation frieze at the change
    square(m, cx, cy, half + .18, low_top - 1.35, low_top - 1.05, stone)
    for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
        if gate and ny == 0:
            continue
        ux, uy = -ny, nx
        machicolation(m, (cx + ux * (half + .1), cy + uy * (half + .1)),
                      (cx - ux * (half + .1), cy - uy * (half + .1)),
                      nx, ny, low_top - 1.05, stone, brick, lod, pitch=1.9,
                      proj=.48, h=1.05)

    # three tiers of recessed whitewashed niches + loopholes on square storey
    if lod < 2:
        for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            if gate and ny == 0:
                continue        # passage faces stay plain
            px, py = cx + nx * (half + .01), cy + ny * (half + .01)
            tx, ty = -ny, nx
            plaster_niche(m, px, py, tx, ty, nx, ny, low_top - 6.9, 2.05, 2.75,
                          plaster, void, lod, arched=True)
            plaster_niche(m, px, py, tx, ty, nx, ny, low_top - 9.9, 1.45, 1.85,
                          plaster, void, lod, arched=True)
            _face_panel(m, px, py, tx, ty, nx, ny, 3.4, 0.30, 2.0, void, True,
                        lod, off=L2)
            _face_panel(m, px, py, tx, ty, nx, ny, 7.0, 0.26, 1.7, void, True,
                        lod, off=L2)

    # octagonal upper tier: brick shaft, stone and plaster string courses
    ring = circle(cx, cy, r * .95, segs)
    prism(m, ring, low_top + .10, up_top, brick)
    prism(m, circle(cx, cy, r * .95 + .20, segs), low_top + .35, low_top + .72,
          stone)
    prism(m, circle(cx, cy, r * .95 + .22, segs), up_top - .52, up_top + .10,
          plaster)
    if lod < 2:
        for i in range(segs):
            a, b = ring[i], ring[(i + 1) % segs]
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            ux, uy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(ux, uy) or 1.0
            nx, ny = uy / ln, -ux / ln
            if nx * (mx - cx) + ny * (my - cy) < 0:
                nx, ny = -nx, -ny
            plaster_niche(m, mx + nx * .01, my + ny * .01, ux / ln, uy / ln,
                          nx, ny, up_top - 5.3, 1.45, 2.55, plaster, void, lod,
                          arched=True)
            _face_panel(m, mx + nx * .01, my + ny * .01, ux / ln, uy / ln,
                        nx, ny, up_top - 2.35, 0.28, 1.65, void, True, lod,
                        off=L2)
            # corbelled machicolation brackets under the tile eave
            if lod == 0:
                _rbox_xy(m, mx + nx * .16, my + ny * .16,
                         math.degrees(math.atan2(uy, ux)), .38, .42,
                         up_top - 1.05, up_top - .52, stone,
                         top=(.30, .34))
        # plaster crown band above the niches
        prism(m, circle(cx, cy, r * .95 + .26, segs), up_top - 1.15,
              up_top - .95, stone)

    # tile eave fascia and steeply pitched eight-sided tiled pyramid
    roof_z = up_top + .30
    roof_r = r * .95 + .50
    prism(m, circle(cx, cy, roof_r, segs), up_top + .02, roof_z, tile)
    tiled_pyramid(m, cx, cy, roof_z, apex, roof_r, segs, tile, rib, lod,
                  phase=math.pi / 8.0)


def build(mesh, lod):
    # Palette capped at <= 0.425 linear RGB (wave 43V). Warm terracotta brick,
    # cream lime plaster, weathered ceramic tile and a dressed-stone plinth.
    brick = material("Mir warm terracotta brick", (.235, .082, .056), .95)
    plaster = material("Mir cream lime plaster", (.423, .404, .364), .9,
                       double_sided=True)
    cap = material("Mir roof ridge and finial", (.240, .210, .175), .88)
    void = material("Window void", (.055, .048, .042), .98, double_sided=True)
    stone = material("Mir dressed stone plinth", (.318, .298, .258), .92,
                     double_sided=True)
    tile = material("Mir weathered ceramic tile", (.278, .110, .072), .9,
                    double_sided=True)
    rib = material("Mir tile hip ribs", (.232, .092, .060), .92)
    earth = material("Mir rampart earth", (.27, .245, .18), .98)
    ditch = material("Mir ditch shadow", (.17, .155, .12), .99)
    court = material("Court earth", (.392, .352, .284), .97)
    m = mesh
    mats = {"brick": brick, "plaster": plaster, "cap": cap, "void": void,
            "stone": stone, "tile": tile, "rib": rib}

    # curtain wall segments: brick core, stone plinth, plaster bands,
    # blind-arcade frieze, loopholes and a machicolation frieze under the walk
    for ka, kb in WALLS:
        a, b = TOWERS[ka][0], TOWERS[kb][0]
        wall_band(m, a, b, BASE, WALL_TOP, brick)
        ux, uy = b[0] - a[0], b[1] - a[1]
        l = math.hypot(ux, uy)
        ux, uy = ux / l, uy / l
        nx, ny = uy, -ux
        yaw = math.degrees(math.atan2(uy, ux))
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2

        # dressed-stone plinth and cap (proud of the outer face)
        _rbox_xy(m, mx + nx * (WALL_OUT - .11), my + ny * (WALL_OUT - .11), yaw,
                 l + 3.0, .50, -0.3, 1.10, stone, top=(l + 3.0, .42))
        _rbox_xy(m, mx + nx * (WALL_OUT - .06), my + ny * (WALL_OUT - .06), yaw,
                 l + 3.0, .34, 1.10, 1.36, plaster)

        # plaster string courses and Flemish brick course lines
        for zc, matc, hh in ((4.55, stone, .09), (8.05, stone, .09),
                             (WALL_TOP - 2.35, plaster, .34)):
            _rbox_xy(m, mx + nx * (WALL_OUT + .02), my + ny * (WALL_OUT + .02),
                     yaw, l + 2.4, .16, zc, zc + hh, matc)
        if lod == 0:
            # narrow defensive loopholes between the frieze bays
            cnt = max(2, int(l // 5.6))
            for i in range(cnt):
                tt = (i + .45) / cnt
                px = a[0] + (b[0] - a[0]) * tt
                py = a[1] + (b[1] - a[1]) * tt
                _face_panel(m, px + nx * .01, py + ny * .01, ux, uy, nx, ny,
                            4.9, 0.28, 1.35, void, True, lod, off=L2)

        # whitewashed blind-arcade frieze band and corbelled machicolation
        blind_frieze(m, a, b, nx, ny, 2.35, 1.55, plaster, void, lod,
                     pitch=2.15)
        machicolation(m, a, b, nx, ny, WALL_TOP - .10, stone, brick, lod)

    # five stepped towers
    for name in ("sw", "nw", "ne", "se", "gate"):
        tower(m, name, lod, mats)

    # palace wings inside the curtain: north fully roofless, east half-roofed
    for (x0, y0), (x1, y1), depth in (PALACE_N, PALACE_E):
        if x0 == x1:   # east wing, court face normal -X
            ux, uy, nx, ny = 0.0, 1.0, -1.0, 0.0
        else:          # north wing, court face normal -Y
            ux, uy, nx, ny = 1.0, 0.0, 0.0, -1.0
        # court face: thin brick box (its top reads as the wall-top rim)
        t = .55
        if x0 == x1:
            box_x0, box_x1 = x0, x0 + t
            box_y0, box_y1 = y0, y1
        else:
            box_x0, box_x1 = x0, x1
            box_y0, box_y1 = y0, y0 + t
        square_box(m, box_x0, box_y0, box_x1, box_y1, BASE, PAL_TOP, brick)
        # back wall and end returns
        bx0, by0 = box_x0 - nx * depth, box_y0 - ny * depth
        bx1, by1 = box_x1 - nx * depth, box_y1 - ny * depth
        if x0 == x1:
            square_box(m, bx0, box_y0, bx0 + t, box_y1, BASE, PAL_TOP, brick)
            square_box(m, box_x0, box_y0 - t, bx0 + t, box_y0, BASE, PAL_TOP,
                       brick)
            square_box(m, box_x0, box_y1, bx0 + t, box_y1 + t, BASE, PAL_TOP,
                       brick)
        else:
            square_box(m, box_x0, by0, box_x1, by0 + t, BASE, PAL_TOP, brick)
            square_box(m, box_x0 - t, box_y0, box_x0, by0 + t, BASE, PAL_TOP,
                       brick)
            square_box(m, box_x1, box_y0, box_x1 + t, by0 + t, BASE, PAL_TOP,
                       brick)
        # dark interior: inset box whose top sits below the wall-top rim
        ix0, iy0 = box_x0 - nx * .8, box_y0 - ny * .8
        ix1, iy1 = box_x1 - nx * (depth - .8), box_y1 - ny * (depth - .8)
        square_box(m, ix0, iy0, ix1, iy1, BASE, PAL_TOP - .7, void)
        # plaster cornice, string courses, dressed window surrounds
        if lod < 2:
            cxl, cyl = ((x0 - .02, (y0 + y1) / 2) if x0 == x1
                        else ((x0 + x1) / 2, y0 - .02))
            band_quad_line(m, cxl, cyl, ux, uy, nx, ny, PAL_TOP - 1.05,
                           (y1 - y0 if x0 == x1 else x1 - x0), .85, plaster)
            band_quad_line(m, cxl, cyl, ux, uy, nx, ny, PAL_TOP - .30,
                           (y1 - y0 if x0 == x1 else x1 - x0), .34, stone)
            for zs in (4.5, 8.1):
                band_quad_line(m, cxl, cyl, ux, uy, nx, ny, zs,
                               (y1 - y0 if x0 == x1 else x1 - x0), .28, stone)
            length = math.hypot(x1 - x0, y1 - y0)
            n = int(length // PITCH)
            for zh, wh in ROWS:
                for i in range(1, n):
                    tt = i / n
                    wx, wy = x0 + (x1 - x0) * tt, y0 + (y1 - y0) * tt
                    framed_window(m, wx, wy, ux, uy, nx, ny, zh, 1.5, wh,
                                  void, plaster, .16 if lod == 0 else .10,
                                  lod)
            # jagged roofless wall top on the north range (1944 state)
            if x0 != x1 and lod == 0:
                nteeth = int(length // 2.3)
                for i in range(nteeth):
                    tt = (i + .5) / nteeth
                    wx = x0 + (x1 - x0) * tt
                    hh = (0.55, 1.05, 0.35, 0.85, 0.45)[i % 5]
                    m.block(wx, y0 - .12, PAL_TOP - .1, 1.05, .55, hh, brick)
    # Renaissance arcade loggias along the courtyard faces
    if lod < 2:
        loggia(m, -29.37, 20.8, 34.55, 20.8, 0, -1, 0.2, 4.4, stone, plaster,
               void, lod)
        loggia(m, 23.5, -30.95, 23.5, 30.85, -1, 0, 0.2, 4.4, stone, plaster,
               void, lod)
        # gabled dormers on the repaired east roof (south half)
        for dy in (-8.0, -18.0):
            xd = 25.2
            zr = PAL_TOP + (27.25 - xd) / (27.25 - 23.2) * 3.4
            m.block(xd, dy, zr - 0.3, 1.3, 1.5, 1.6, brick)
            m.add([(xd - 0.75, dy - 0.85, zr + 1.3),
                   (xd + 0.75, dy - 0.85, zr + 1.3),
                   (xd, dy, zr + 2.2)], [(0, 1, 2)], tile)
            m.add([(xd - 0.75, dy + 0.85, zr + 1.3),
                   (xd + 0.75, dy + 0.85, zr + 1.3),
                   (xd, dy, zr + 2.2)], [(1, 0, 2)], tile)
            _face_panel(m, xd + 0.66, dy, 0, 1, 1, 0, zr + 0.2, 0.8, 0.9, void,
                        True, lod, off=L2)

    # east wing: tile roof over the south half (the 1922-38 repaired range,
    # mir_pre1), north half left roofless
    if lod < 2:
        ry = EAVE_HALF_ROOF_Y
        rx = 23.5 + 7.5 / 2
        rz = PAL_TOP + 3.4
        y0e = -30.95
        m.add([(23.2, y0e, PAL_TOP + .1), (23.2, ry, PAL_TOP + .1),
               (rx, ry, rz), (rx, y0e, rz)], [(0, 1, 2, 3)], tile)
        m.add([(31.3, y0e, PAL_TOP + .1), (31.3, ry, PAL_TOP + .1),
               (rx, ry, rz), (rx, y0e, rz)], [(1, 0, 3, 2)], tile)
        # tile courses and ridge beam on the repaired slope
        if lod == 0:
            for u in (24.0, 26.0, 28.0, 30.0):
                zz = PAL_TOP + .1 + (27.25 - u) / (27.25 - 23.2) * 3.4
                m.beam((u, y0e + .2, zz + .10), (u, ry - .2, zz + .10), .12,
                       rib, depth=.10, sides=4)
            m.beam((rx, ry - .1, rz + .12), (rx, y0e + .2, rz + .12), .30, rib,
                   depth=.22, sides=4)
        # gable end wall of the roofed half
        m.add([(23.5, y0e, PAL_TOP), (31.0, y0e, PAL_TOP),
               (rx, y0e, rz)], [(0, 1, 2)], brick)
    # chimney stacks standing on the wall tops
    if lod < 2:
        for cxq, cyq in ((-24.0, 21.05), (26.0, 21.05), (23.75, 20.0)):
            m.block(cxq, cyq, PAL_TOP - .5, 1.0, 1.0, 2.6, brick)
            m.block(cxq, cyq, PAL_TOP + 2.1, 1.24, 1.24, .26, stone)

    # courtyard floor at grade over the whole square
    inner = [(-33.16, -28.64), (-30.42, -0.22), (-27.65, 28.56),
             (32.45, 28.84), (29.73, -28.94)]
    court_floor(m, dedupe(inner), court, base=BASE)

    # the 16th-century earth rampart: a weathered bank and shallow ditch around
    # the curtain (UNESCO/mirzamak.by: irregular quadrilateral of earthworks with
    # small bastions at the corners).  The crest stays low so the terrain does
    # not swallow it but it reads as an earthwork rather than a terrace.
    poly = [TOWERS[k][0] for k in ("sw", "gate", "nw", "ne", "se")]
    toe = offset_ring(poly, 7.2)
    crest = offset_ring(poly, 5.0)
    ditch_ring = offset_ring(poly, 2.4)
    inner = offset_ring(poly, 1.0)

    def ramp_band(ring_a, za, ring_b, zb, mat):
        v, f = [], []
        n = len(ring_a)
        for i in range(n):
            j = (i + 1) % n
            base = len(v)
            v.extend([(ring_a[i][0], ring_a[i][1], za),
                      (ring_a[j][0], ring_a[j][1], za),
                      (ring_b[j][0], ring_b[j][1], zb),
                      (ring_b[i][0], ring_b[i][1], zb)])
            f.append((base, base + 1, base + 2, base + 3))
        m.add(v, f, mat)

    ramp_band(toe, -2.0, crest, 1.15, earth)
    ramp_band(crest, 1.15, ditch_ring, -0.55, earth)
    ramp_band(ditch_ring, -0.55, inner, 0.45, ditch)
    if lod < 2:
        # small corner bastions on the earthwork
        for cx, cy in crest:
            m.block(cx, cy, 0.0, 5.0, 5.0, 1.4, earth)
            m.block(cx, cy, 1.4, 3.2, 3.2, .55, earth)


def square_box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


if __name__ == "__main__":
    export("mir-castle", SIZE, build)
