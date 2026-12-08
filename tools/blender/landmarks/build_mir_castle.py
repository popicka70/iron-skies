"""Mir Castle (spec 0010, Belarus batch) — 1944 state, round 2.

The 1522-founded Radziwill palace-castle: a square court of about 75 m with
five corner and gate towers of dark red brick with white plaster dressings,
and the three-storey Renaissance palace wings standing inside the north and
east curtain walls, taller than the wall walk.

Round-2 changes (orchestrator review of round 1): the round-1 model was a
plain white rectangle with smooth cylinders and salmon cones. The pre-war
public-domain photographs (IS PAN 1901-39, Wikimedia Commons; mir_pre0..5 in
the review scratch) show instead:

* **red brick with white plaster** — the walls read as brick with patches of
  plaster surviving over it (mir_pre0, mir_pre3, mir_pre4); the restored
  castle's brick-and-white contrast is the same reading. Brick is the dark
  brownish red of the Uspenski fix, plaster the window surrounds, friezes and
  tower bands the brief asks for.
* **stepped towers** — a square lower storey with blind-arcade bands turning
  into an octagonal upper tier with blind arches and slit openings (mir_pre0
  tall tower, mir_pre3 centre tower), crowned by a LOW polygonal cap, not a
  tall tent: the pre-war caps stand low and weathered (mir_pre0/2/3/4), i.e.
  the tall 19th-century-style helmets were gone by 1944 while the low caps
  remained.
* **palace wings inside the curtain** on the north and east faces, three
  storeys with their tops above the 11.5 m wall walk, roofless: the pre-war
  views show the ranges as empty window grids with jagged wall tops (mir_pre2
  centre, mir_pre3 left), while one range still carries a gabled roof in
  mir_pre1 (the east wing repaired by the 1922-38 restoration) — so the north
  wing is modelled fully roofless and the east wing half-roofed. A roofless
  range shows its narrow brick wall tops and a dark interior, not a flat lid.
* Crenellation or machicolation: none of the consulted photographs shows
  crenellated or machicolated wall tops, so none is modelled (stated in the
  report).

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

# OSM circle fits about the way centroids, in the placement frame:
# centre, radius.
TOWERS = {
    "gate": ((-33.01, 0.28), 6.29),
    "se": ((31.64, -30.95), 6.36),
    "ne": ((34.55, 30.85), 6.46),
    "nw": ((-29.37, 30.56), 5.90),
    "sw": ((-35.26, -30.63), 5.75),
}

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

# Window rows on the palace court faces: (z sill, height), pitch metres.
ROWS = [(1.8, 2.2), (5.4, 2.2), (9.0, 2.2)]
PITCH = 3.4


def circle(cx, cy, r, segs):
    return [(cx + math.cos(math.tau * i / segs) * r,
              cy + math.sin(math.tau * i / segs) * r)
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
                  depth=.14, lod=0):
    """Dark void with white plaster sill and lintel bands (the surrounds)."""
    dark_quad(m, cx, cy, ux, uy, nx, ny, z, w, h, void, depth)
    if lod == 0:
        for zs, zh in ((z - .22, .22), (z + h, .22)):
            band_quad_line(m, cx, cy, ux, uy, nx, ny, zs, w * 1.5, zh,
                           plaster)


def band_quad_line(m, cx, cy, ux, uy, nx, ny, z, length, h, mat):
    """A plaster band strip centred on a point on a flat face."""
    ox, oy = nx * .02, ny * .02
    a = (cx - ux * length / 2 + ox, cy - uy * length / 2 + oy)
    b = (cx + ux * length / 2 + ox, cy + uy * length / 2 + oy)
    m.add([(a[0], a[1], z), (b[0], b[1], z), (b[0], b[1], z + h),
           (a[0], a[1], z + h)], [(0, 1, 2, 3)], mat)


def blind_arcade(m, cx, cy, nx, ny, z, w, h, pitch, count, void, plaster,
                 lod=0):
    """Row of recessed blind arches on a face (tower storey dressings)."""
    tx, ty = -ny, nx          # tangent along the face
    for i in range(count):
        t = (i - (count - 1) / 2) * pitch
        px, py = cx + tx * t, cy + ty * t
        dark_quad(m, px, py, tx, ty, nx, ny, z, w, h, void, .12)
    if lod == 0:
        # plaster sill and lintel bands across the whole arcade
        band_quad_line(m, cx, cy, tx, ty, nx, ny, z - .25,
                       count * pitch + .6, .25, plaster)
        band_quad_line(m, cx, cy, tx, ty, nx, ny, z + h, .25,
                       count * pitch + .6, plaster)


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
                *, off=0.02):
    pts2 = _arch_pts(z0, w, h, (8, 5, 3)[lod]) if arched else \
        [(-w / 2, z0), (w / 2, z0), (w / 2, z0 + h), (-w / 2, z0 + h)]
    pts = [(cx + ux * u + nx * off, cy + uy * u + ny * off, z) for u, z in pts2]
    m.add(pts, [tuple(range(len(pts)))], mat)


def plaster_niche(m, cx, cy, ux, uy, nx, ny, z0, w, h, plaster, void, lod,
                  *, arched=True):
    """Recessed whitewashed lime-plaster Belarusian Gothic niche."""
    _face_panel(m, cx, cy, ux, uy, nx, ny, z0, w, h, plaster, arched, lod,
                off=0.02)
    _face_panel(m, cx, cy, ux, uy, nx, ny, z0 + 0.35, w * 0.58, h * 0.72,
                void, arched, lod, off=0.04)


def corner_quoins(m, cx, cy, half, z0, z1, stone, lod, *, width=0.7,
                  height=0.65):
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
                w = width if i % 2 == 0 else width * 0.65
                _rbox_xy(m, cx + sx * half, cy + sy * half, 0.0, w, w, z,
                         z + height * 0.9, stone)


def _rbox_xy(m, cx, cy, yaw, w, l, z0, z1, mat):
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    hw, hl = w / 2, l / 2
    lo = [(cx + dx * hw * c - dy * hl * s, cy + dx * hw * s + dy * hl * c, z0)
          for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    hi = [(cx + dx * hw * c - dy * hl * s, cy + dx * hw * s + dy * hl * c, z1)
          for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.prism(lo, hi, mat)


def loggia(m, x0, y0, x1, y1, nx, ny, z0, z1, stone, plaster, void, lod):
    """Renaissance ground-floor arcade loggia along a court face."""
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 3.0:
        return
    ux, uy = dx / L, dy / L
    yaw = math.degrees(math.atan2(dy, dx))
    n = max(2, int(L // 3.2))
    bay = L / n
    off = 0.02
    for i in range(n):
        t = (i + 0.5) / n
        px, py = x0 + dx * t, y0 + dy * t
        _face_panel(m, px, py, ux, uy, nx, ny, z0 + 0.35, bay * 0.62,
                    z1 - z0 - 0.8, void, True, lod, off=off)
        if lod < 2:
            # white plaster arch surround
            _face_panel(m, px, py, ux, uy, nx, ny, z0 + 0.30, bay * 0.78,
                        z1 - z0 - 0.65, plaster, True, lod, off=off + 0.01)
            _face_panel(m, px, py, ux, uy, nx, ny, z0 + 0.43, bay * 0.58,
                        z1 - z0 - 0.95, void, True, lod, off=off + 0.03)
    if lod < 2:
        # piers between the arches and a string course above
        for i in range(n + 1):
            t = i / n
            px, py = x0 + dx * t, y0 + dy * t
            _rbox_xy(m, px + nx * 0.12, py + ny * 0.12, yaw, 0.55, 0.42, z0,
                     z1 - 0.2, plaster)
        _rbox_xy(m, (x0 + x1) / 2 + nx * 0.14, (y0 + y1) / 2 + ny * 0.14, yaw,
                 L, 0.42, z1 - 0.45, z1 - 0.05, stone)


def tower(m, name, lod, mats):
    """Stepped tower: square lower storey, octagonal upper tier, low cap."""
    brick, plaster, cap, void = mats["brick"], mats["plaster"], \
        mats["cap"], mats["void"]
    stone, tile = mats["stone"], mats["tile"]
    (cx, cy), r = TOWERS[name]
    gate = name == "gate"
    low_top = 16.4 if gate else 13.2
    up_top = 25.4 if gate else 20.0
    cap_top = 29.6 if gate else 25.8
    apex = 30.0 if gate else 27.5
    half = r * .72                       # square storey inscribed in the ring
    segs = {0: 8, 1: 8, 2: 8}[lod]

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
                       plaster)
    else:
        square(m, cx, cy, half, BASE, low_top, brick)

    # chamfered dressed-stone quoins on the square storey
    corner_quoins(m, cx, cy, half + 0.12, BASE + 0.6, low_top - 0.5, stone, lod,
                  width=0.75, height=0.7)

    # plaster transition band between the storeys + wall-top frieze
    square(m, cx, cy, half + .28, low_top - .7, low_top + .1, plaster)
    # recessed whitewashed plaster niches + defensive loopholes on the square storey
    if lod < 2:
        for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            if gate and ny == 0:
                continue        # passage faces stay plain
            px, py = cx + nx * (half + .04), cy + ny * (half + .04)
            tx, ty = -ny, nx
            plaster_niche(m, px, py, tx, ty, nx, ny, low_top - 4.2, 1.9, 2.9,
                          plaster, void, lod, arched=True)
            plaster_niche(m, px, py, tx, ty, nx, ny, low_top - 7.0, 1.4, 1.8,
                          plaster, void, lod, arched=False)
            # narrow defensive loophole between the niches
            _face_panel(m, px, py, tx, ty, nx, ny, 6.0, 0.28, 1.7, void, True,
                        lod, off=0.09)

    # octagonal upper tier with white plaster niches and slit openings
    ring = circle(cx, cy, r * .95, segs)
    prism(m, ring, low_top + .1, up_top, brick)
    if lod < 2:
        prism(m, circle(cx, cy, r * .95 + .2, segs), up_top - 3.9,
              up_top - 3.6, plaster)
        for i in range(segs):
            a, b = ring[i], ring[(i + 1) % segs]
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            ux, uy = b[0] - a[0], b[1] - a[1]
            l = math.hypot(ux, uy) or 1.0
            nx, ny = uy / l, -ux / l
            if nx * (mx - cx) + ny * (my - cy) < 0:
                nx, ny = -nx, -ny
            # recessed white arched niche + narrow slit above
            plaster_niche(m, mx, my, ux / l, uy / l, nx, ny, up_top - 5.4,
                          1.35, 2.5, plaster, void, lod, arched=True)
            _face_panel(m, mx, my, ux / l, uy / l, nx, ny, up_top - 2.2, 0.26,
                        1.5, void, True, lod, off=0.09)
        # chamfered stone string course at the storey change
        prism(m, circle(cx, cy, r * .95 + .22, segs), low_top + .35,
              low_top + .7, stone)
        prism(m, circle(cx, cy, r * .95 + .24, segs), up_top - .5,
              up_top + .2, plaster)
    # tile eave overhang
    if lod < 2:
        prism(m, circle(cx, cy, r * .95 + .55, segs), up_top + .05,
              up_top + .30, tile)
    cone(m, cx, cy, up_top + .25, r * 1.08, cap_top - up_top - .25, tile,
         {0: 8, 1: 8, 2: 8}[lod])
    m.block(cx, cy, cap_top - .2, .5, .5, apex - cap_top + .2, tile)


def build(mesh, lod):
    # Round 3: the round-2 linear (.36,.15,.11) read salmon-pink in game
    # (sRGB ~.63/.42/.37 under the sun); a weathered 1944 brick is a dark
    # brown-red, so the albedo drops to sRGB ~.38/.24/.21 before lighting.
    brick = material("Mir brick", (.12, .05, .035), .95)
    plaster = material("Mir plaster", (.84, .82, .76), .9, double_sided=True)
    cap = material("Mir caps", (.20, .18, .15), .85)
    void = material("Window void", (.06, .05, .045), .98, double_sided=True)
    stone = material("Mir dressed stone", (.52, .50, .45), .9,
                     double_sided=True)
    tile = material("Mir weathered clay tile", (.24, .095, .060), .9,
                    double_sided=True)
    earth = material("Mir rampart earth", (.27, .245, .18), .98)
    ditch = material("Mir ditch shadow", (.17, .155, .12), .99)
    court = material("Court earth", (.40, .36, .29), .97)
    m = mesh
    mats = {"brick": brick, "plaster": plaster, "cap": cap, "void": void,
            "stone": stone, "tile": tile}

    # curtain wall segments (brick), plaster frieze under the walk
    for ka, kb in WALLS:
        a, b = TOWERS[ka][0], TOWERS[kb][0]
        wall_band(m, a, b, BASE, WALL_TOP, brick)
        ux, uy = b[0] - a[0], b[1] - a[1]
        l = math.hypot(ux, uy)
        ux, uy = ux / l, uy / l
        nx, ny = uy, -ux
        if lod < 2:
            band_quad(m, a, b, nx, ny, WALL_OUT + .04, WALL_TOP - 1.0,
                      WALL_TOP, plaster)
            band_quad(m, a, b, -nx, -ny, WALL_IN + .04, WALL_TOP - 1.0,
                      WALL_TOP, plaster)
            band_quad(m, a, b, nx, ny, WALL_OUT + .03, 5.9, 6.3, plaster)
            # blind-arcade row on the outer face (mir_pre0 wall bays)
            l = math.hypot(b[0] - a[0], b[1] - a[1])
            cnt = max(int(l // 6.0), 2)
            for i in range(cnt):
                tt = (i + .5) / cnt
                px, py = a[0] + (b[0] - a[0]) * tt, a[1] + (b[1] - a[1]) * tt
                dark_quad(m, px + nx * (WALL_OUT + .02), py + ny * (WALL_OUT + .02),
                          ux, uy, nx, ny, 7.0, 1.3, 2.4, void, .10)

            # Flemish brick course lines, machicolated corbel belt and loopholes
            yaw = math.degrees(math.atan2(uy, ux))
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            for zc in (4.2, 8.2):
                _rbox_xy(m, mx + nx * (WALL_OUT + .035),
                         my + ny * (WALL_OUT + .035), yaw, l, 0.10, zc,
                         zc + 0.07, stone)
            nc = max(2, int(l // 1.25))
            for i in range(nc):
                tt = (i + .5) / nc
                px, py = a[0] + (b[0] - a[0]) * tt, a[1] + (b[1] - a[1]) * tt
                _rbox_xy(m, px + nx * (WALL_OUT + .22), py + ny * (WALL_OUT + .22),
                         yaw, 0.26, 0.55, WALL_TOP - 1.25, WALL_TOP - 0.75, stone)
            _rbox_xy(m, mx + nx * (WALL_OUT + .12), my + ny * (WALL_OUT + .12),
                     yaw, l, 0.62, WALL_TOP - 0.75, WALL_TOP + 0.10, stone)
            _rbox_xy(m, mx + nx * (WALL_OUT + .16), my + ny * (WALL_OUT + .16),
                     yaw, l, 0.72, WALL_TOP + 0.10, WALL_TOP + 0.35, brick)
            for i in range(cnt):
                tt = (i + .35) / cnt
                px, py = a[0] + (b[0] - a[0]) * tt, a[1] + (b[1] - a[1]) * tt
                _face_panel(m, px + nx * (WALL_OUT + .04),
                            py + ny * (WALL_OUT + .04), ux, uy, nx, ny, 4.9,
                            0.26, 1.1, void, True, lod, off=0.02)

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
        # plaster cornice under the rim + string courses + window rows
        if lod < 2:
            if x0 == x1:
                band_quad_line(m, x0 - .05, (y0 + y1) / 2, 0, 1, -1, 0,
                               PAL_TOP - .8, y1 - y0, .8, plaster)
            else:
                band_quad_line(m, (x0 + x1) / 2, y0 - .05, 1, 0, 0, -1,
                               PAL_TOP - .8, x1 - x0, .8, plaster)
            for zs in (4.6, 8.2):
                if x0 == x1:
                    band_quad_line(m, x0 - .06, (y0 + y1) / 2, 0, 1, -1, 0,
                                   zs, y1 - y0, .3, plaster)
                else:
                    band_quad_line(m, (x0 + x1) / 2, y0 - .06, 1, 0, 0, -1,
                                   zs, x1 - x0, .3, plaster)
            length = math.hypot(x1 - x0, y1 - y0)
            n = int(length // PITCH)
            for zh, wh in ROWS:
                for i in range(1, n):
                    tt = i / n
                    wx, wy = x0 + (x1 - x0) * tt, y0 + (y1 - y0) * tt
                    framed_window(m, wx, wy, ux, uy, nx, ny, zh, 1.4, wh,
                                  void, plaster, .14 if lod == 0 else .08,
                                  lod)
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
                        True, lod, off=0.02)

    # east wing: gable roof over the south half (the 1922-38 repaired range,
    # mir_pre1), north half left roofless
    if lod < 2:
        ry = EAVE_HALF_ROOF_Y
        rx = 23.5 + 7.5 / 2
        rz = PAL_TOP + 3.4
        m.add([(23.2, y0e := -30.95, PAL_TOP + .1), (23.2, ry, PAL_TOP + .1),
               (rx, ry, rz), (rx, y0e, rz)], [(0, 1, 2, 3)], cap)
        m.add([(31.3, y0e, PAL_TOP + .1), (31.3, ry, PAL_TOP + .1),
               (rx, ry, rz), (rx, y0e, rz)], [(1, 0, 3, 2)], cap)
        # gable end wall of the roofed half
        m.add([(23.5, y0e, PAL_TOP), (31.0, y0e, PAL_TOP),
               (rx, y0e, rz)], [(0, 1, 2)], brick)
    # chimney stacks standing on the wall tops
    if lod < 2:
        for cxq, cyq in ((-24.0, 21.05), (26.0, 21.05), (23.75, 20.0)):
            m.block(cxq, cyq, PAL_TOP - .5, 1.0, 1.0, 2.6, brick)

    # courtyard floor at grade over the whole square
    inner = [(-33.16, -28.64), (-30.42, -0.22), (-27.65, 28.56),
             (32.45, 28.84), (29.73, -28.94)]
    court_floor(m, dedupe(inner), court)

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


def square_box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


if __name__ == "__main__":
    export("mir-castle", SIZE, build)