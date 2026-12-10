"""Zamosc town hall: rose Mannerist block, 52 m tower, fan-shaped double stair.

The plan is the pinned OSM ring way/684368527 ("Ratusz", Zamosc) transcribed
into the oriented-envelope model frame (scratch/ring_to_model.py, heading
82.3 deg): a 34 x 24 m two-storey block on the north side of the Great Market
Square with a narrow neck and a curved fan-stair band in front of it.  Model
axes: +X along the market front; the front and the stair face -Y (the square,
confirmed by the Rynek Wielki ring way/1135994986 lying at -Y).

Facts (docs/art/landmark-references.md): the town hall was begun in 1591 to
Bernardo Morando's designs; the Mannerist-Baroque rebuild of 1639-51
(Jaroszewicz/Wolff) added a storey and raised the tower; the guardroom (1758)
and the fan-shaped double stair (1767-70) stand in front of the first-floor
portal; the slender lantern dome above the belfry dates to 1770.  The tower is
52 m: four-sided lower stage, eight-sided upper stage (square-below/octagon-
above split read off the checked close-up photo).  Zamosc's old town survived
1944, so the 1944 exterior is the standing appearance.  Colours read off the
checked photos: dusty rose plaster, white trim, stair and arcade, verdigris
copper domes.

Round 43S (wave 43S, model-only): all plaster/stone/copper channels are capped
at 0.43 linear RGB; the block gains a real 1.8 m pier-and-coping attic parapet
with scrolled Mannerist cresting and corner obelisk finials, the market front
a recessed arched ground arcade and framed pedimented window bays, the tower
a pilastered octagonal clock stage with four recessed clock faces, a
cantilevered observation gallery with a stone balustrade and the multi-tiered
verdigris onion crown; the fan stair is rebuilt as two sweeping flights with
stone balustrades over its unchanged OSM outline.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_zamosc_town_hall.py
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import prism_ring
from czech_masonry import PragueMasonry
from gothic import face
from landmark_mesh import export, material

SIZE = (34.0, 43.8)
BASE = -6
EAVE = 11.6          # main-block eaves: two storeys under the attic band
PARAPET = 13.4

# Pinned OSM ring way/684368527, model-frame metres (origin at the oriented
# envelope centre, +X along the market front, stair/square towards -Y).
BLOCK = [(-17.0, -2.0), (17.0, -2.0), (17.0, 22.0), (-17.0, 22.0)]
STAIR = [
    (-4.2, -2.0), (-4.2, -4.1), (-1.9, -4.0), (-1.8, -8.4), (-1.7, -14.5),
    (-3.8, -14.5), (-5.8, -14.5), (-6.9, -14.5), (-9.5, -14.5),
    (-10.6, -14.7), (-11.5, -15.2), (-12.4, -15.8), (-13.2, -16.4),
    (-13.9, -17.3), (-14.4, -18.1), (-14.9, -19.1), (-15.2, -20.2),
    (-15.3, -21.2), (-15.3, -21.9), (-14.5, -21.9), (-13.7, -21.9),
    (-12.0, -21.9), (-12.0, -21.1), (-11.9, -20.3), (-11.6, -19.5),
    (-11.1, -18.9), (-10.6, -18.4), (-9.8, -17.9), (-8.9, -17.6),
    (-8.0, -17.5), (-6.9, -17.5), (-5.8, -17.5), (-3.8, -17.5),
    (-1.8, -17.5), (0.3, -17.6), (2.4, -17.6), (4.2, -17.6), (6.3, -17.6),
    (7.7, -17.7), (9.9, -17.7), (10.9, -17.9), (11.6, -18.3), (12.4, -18.8),
    (12.9, -19.5), (13.3, -20.2), (13.4, -20.9), (13.5, -21.9),
    (15.0, -21.9), (16.9, -21.9), (16.8, -20.8), (16.5, -19.6),
    (16.1, -18.7), (15.6, -17.8), (15.1, -17.1), (14.5, -16.6),
    (13.9, -16.1), (13.1, -15.7), (12.4, -15.4), (11.6, -15.1),
    (10.8, -14.9), (7.8, -14.8), (6.4, -14.7), (4.3, -14.6), (2.4, -14.6),
    (2.3, -8.4), (2.3, -4.0), (5.0, -4.0), (5.0, -1.9),
]
# Index ranges of the fan-stair outline: outer left arm + tip face, outer
# right arm + tip face, and the inner sweep between the two arms.
STAIR_OUT_L = range(9, 22)
STAIR_OUT_R = range(46, 60)
STAIR_TOP = 4.2      # first-floor portal level the fan stair lands on


def band_ring(m, ring, z0, z1, mat):
    """Open cornice band: side quads only, no caps (a capped prism would
    lid the whole block with a white plate)."""
    v, f = [], []
    n = len(ring)
    for i in range(n):
        j = (i + 1) % n
        (x0, y0), (x1, y1) = ring[i], ring[j]
        base = len(v)
        v.extend([(x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1)])
        f.append((base, base + 1, base + 2, base + 3))
    m.add(v, f, mat)


def grow(ring, fx, fy):
    return [(x * fx, y * fy) for x, y in ring]


def vertical_disk(m, cx, cz, r, y0, y1, mat, n=12):
    """Flat n-gon disk in a vertical plane (legacy helper, axis along Y)."""
    ring = [(cx + r * math.cos(math.tau * i / n), cz + r * math.sin(math.tau * i / n))
            for i in range(n)]
    m.prism([(x, y0, z) for x, z in ring], [(x, y1, z) for x, z in ring], mat)


def wall_box(m, f, u0, u1, v0, v1, p0, p1, mat):
    lo = [f(u0, v0, p0), f(u1, v0, p0), f(u1, v1, p0), f(u0, v1, p0)]
    hi = [f(u0, v0, p1), f(u1, v0, p1), f(u1, v1, p1), f(u0, v1, p1)]
    m.prism(lo, hi, mat)


def clock_face(m, cx, cy, cz, nx, ny, r, rim, pane, hands):
    """Recessed clock dial: proud annulus, dark face set behind it, hands."""
    f = face(cx, cy, 0, nx, ny)
    n = 16
    outer = [(r * math.cos(math.tau * i / n), cz + r * math.sin(math.tau * i / n))
             for i in range(n)]
    inner = [(r * .80 * math.cos(math.tau * i / n),
              cz + r * .80 * math.sin(math.tau * i / n)) for i in range(n)]
    # flat annulus at p=0.10
    for i in range(n):
        j = (i + 1) % n
        m.add([f(outer[i][0], outer[i][1], .10), f(outer[j][0], outer[j][1], .10),
               f(inner[j][0], inner[j][1], .10), f(inner[i][0], inner[i][1], .10)],
              [(0, 1, 2, 3)], rim)
    # dark dial behind the annulus
    m.add([f(u, v, .035) for u, v in inner], [tuple(range(n))], pane)
    # hands in front of the dial but inside the ring
    m.beam(f(0, cz, .12), f(0, cz + r * .62, .12), .13, hands, sides=4)
    m.beam(f(0, cz, .12), f(r * .50, cz + r * .14, .12), .11, hands, sides=4)
    m.block(cx + nx * .12, cy + ny * .12, cz - .10, .16, .16, .20, hands)


def onion_crown(a, tx, ty, z0, apex, r, lod):
    """Multi-tier patinated copper Baroque onion helmet and lantern."""
    h = apex - z0
    sides = (16, 12, 8)[lod]
    a.round_stage(tx, ty, [(z0, r * .93), (z0 + h * .06, r),
                           (z0 + h * .16, r * .97), (z0 + h * .30, r * .72),
                           (z0 + h * .40, r * .46)], a.copper, sides)
    a.round_stage(tx, ty, [(z0 + h * .40, r * .40), (z0 + h * .46, r * .40)],
                  a.trim, sides)
    a.round_stage(tx, ty, [(z0 + h * .46, r * .50), (z0 + h * .56, r * .55),
                           (z0 + h * .68, r * .40), (z0 + h * .77, r * .18)],
                  a.copper, sides)
    a.round_stage(tx, ty, [(z0 + h * .77, r * .28), (z0 + h * .80, r * .28)],
                  a.trim, sides)
    a.round_stage(tx, ty, [(z0 + h * .80, r * .26), (z0 + h * .90, r * .13),
                           (apex - .55, r * .035)], a.copper, sides)
    # gilded finial and cross above the helmet
    a.m.beam((tx, ty, apex - .55), (tx, ty, apex), .09, a.metal, sides=6)
    if lod < 2:
        a.cross(tx, ty, apex - .35, .75)


def tower(m, a, lod, tx, ty):
    white, glass, dark = a.trim, a.glass, a.dark
    # ---- square lower stage ------------------------------------------------
    m.block(tx, ty, BASE, 9.6, 9.6, 25.6 - BASE, a.shell)
    if lod < 2:
        # battered corner buttresses with two weathering stages
        for i, j in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            m.block(tx + i * 4.7, ty + j * 4.7, BASE, 1.5, 1.5, 25.6 - BASE,
                    white, top=(1.05, 1.05))
            m.block(tx + i * 4.85, ty + j * 4.85, 14.8, 1.05, 1.05, .45, white)
            m.block(tx + i * 4.85, ty + j * 4.85, 21.6, 1.05, 1.05, .45, white)
        # string courses
        for z in (7.5, 15.0):
            m.block(tx, ty, z, 10.0, 10.0, .5, white)
        # corner quoins on the lower stage
        if lod == 0:
            for i, j in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                for k in range(9):
                    z = BASE + 1.0 + k * 2.4
                    m.block(tx + i * 4.78, ty + j * 4.78, z,
                            .62 if k % 2 else .84, .62 if k % 2 else .84,
                            .34, white)
    # lower-stage windows
    if lod < 2:
        f = face(tx, ty - 4.85, 0, 0, -1)
        for z in (9.0, 16.5):
            for u in (-2.4, 2.4):
                a.recessed_window(f, u, z, 1.35, 2.5,
                                  pediment_kind=("tri", "seg")[int(u > 0)],
                                  mullions=False, sill=True, keystone=(lod == 0))
        for sx in (-1, 1):
            f = face(tx + sx * 4.85, ty, 0, sx, 0)
            for u in (-2.4, 2.4):
                for z in (9.0, 16.5):
                    a.recessed_window(f, u, z, 1.35, 2.5, mullions=False,
                                      sill=True)
    m.block(tx, ty, 25.2, 10.15, 10.15, .8, white)        # main cornice
    # ---- octagonal clock stage --------------------------------------------
    a.round_stage(tx, ty, [(26.0, 4.6), (36.0, 4.6)], a.shell, 8, math.pi / 8)
    face_r = 4.6 * math.cos(math.pi / 8)
    if lod < 2:
        for i in range(8):
            ang = math.pi / 8 + math.tau * i / 8
            u, v = math.cos(ang), math.sin(ang)
            # corner pilasters with bases and capitals
            m.block(tx + 4.58 * u, ty + 4.58 * v, 26.0, .36, .36, 9.6, white)
            m.block(tx + 4.66 * u, ty + 4.66 * v, 26.0, .50, .50, .34, white)
            m.block(tx + 4.66 * u, ty + 4.66 * v, 35.3, .50, .50, .34, white)
            if i % 2 == 0:
                f = face(tx + face_r * u, ty + face_r * v, 0, u, v)
                a.recessed_window(f, 0, 27.8, 1.55, 2.6, pediment_kind="seg",
                                  mullions=False, sill=True)
        # four recessed clock dials on the cardinal octagon faces
        for k in range(4):
            ang = k * math.pi / 2
            u, v = math.cos(ang), math.sin(ang)
            clock_face(m, tx + face_r * u, ty + face_r * v,
                       31.1, u, v, 1.65, white, dark, a.metal)
    a.round_stage(tx, ty, [(35.8, 4.9), (36.3, 4.9)], white, 8, math.pi / 8)
    # ---- belfry stage ------------------------------------------------------
    a.round_stage(tx, ty, [(36.3, 4.1), (43.0, 4.1)], a.shell, 8, math.pi / 8)
    belfry_r = 4.1 * math.cos(math.pi / 8)
    if lod < 2:
        for i in range(8):
            ang = math.pi / 8 + math.tau * i / 8
            u, v = math.cos(ang), math.sin(ang)
            f = face(tx + belfry_r * u, ty + belfry_r * v, 0, u, v)
            # tall louvered bell opening
            pts = [(-1.05, 37.4), (1.05, 37.4), (1.05, 40.9), (0.0, 42.1),
                   (-1.05, 40.9)]
            m.add([f(w, h, .05) for w, h in pts], [(0, 1, 2, 3, 4)], dark)
            for k in range(3):
                z = 37.9 + k * 1.05
                wall_box(m, f, -1.05, 1.05, z, z + .10, .08, .16, white)
            # corner pilasters between the bays
            m.block(tx + 4.05 * u, ty + 4.05 * v, 36.3, .34, .34, 6.7, white)
    a.round_stage(tx, ty, [(42.6, 4.4), (43.0, 4.4)], white, 8, math.pi / 8)
    # ---- observation gallery with stone balustrade ------------------------
    a.round_stage(tx, ty, [(43.0, 5.35), (43.45, 5.35)], white, 16, math.pi / 8)
    if lod < 2:
        n_bal = (16, 12)[lod]
        for i in range(n_bal):
            ang = math.tau * i / n_bal
            m.block(tx + 5.0 * math.cos(ang), ty + 5.0 * math.sin(ang),
                    43.45, .34, .34, .78, white)
        a.round_stage(tx, ty, [(44.16, 5.10), (44.32, 5.10)], white, 16,
                      math.pi / 8)
    # ---- multi-tier verdigris crown to 52.3 m -----------------------------
    onion_crown(a, tx, ty, 43.3, 52.3, 4.35, lod)


def fan_flight(m, chain, pivot, z0, z1, trim, lod):
    """One sweeping staircase arm: radial treads plus a stone balustrade."""
    n = len(chain)
    for k in range(n - 1):
        (x0, y0), (x1, y1) = chain[k], chain[k + 1]
        ta = z0 + (z1 - z0) * (k / max(1, n - 2))
        tb = z0 + (z1 - z0) * ((k + 1) / max(1, n - 2))
        # inward direction toward the fan pivot
        def inner(px, py, depth=2.35):
            dx, dy = pivot[0] - px, pivot[1] - py
            ll = math.hypot(dx, dy) or 1.0
            return px + dx / ll * depth, py + dy / ll * depth
        ia = inner(x0, y0)
        ib = inner(x1, y1)
        m.prism([(x0, y0, ta - .28), (x1, y1, tb - .28),
                 (ib[0], ib[1], tb - .28), (ia[0], ia[1], ta - .28)],
                [(x0, y0, ta), (x1, y1, tb),
                 (ib[0], ib[1], tb), (ia[0], ia[1], ta)], trim)
        if lod < 2 and k % 2 == 0:
            # newel posts and a continuous handrail on the outer edge
            m.block(x0, y0, ta, .24, .24, 1.05, trim)
        if lod < 2 and k < n - 2:
            m.beam((x0, y0, ta + .95), (x1, y1, tb + .95), .15, trim,
                   depth=.34, sides=4)


def build(m, lod):
    a = PragueMasonry(m, lod, base=BASE,
                      stone=(.420, .302, .258), trim=(.430, .414, .376),
                      roof=(.160, .190, .200))
    a.copper = material("Verdigris copper domes", (.205, .380, .335), .62, .12,
                        double_sided=True)
    a.shell = material("Zamosc rose plaster", (.420, .298, .246), .93,
                       double_sided=True)
    white = a.trim
    dark = material("Open shutters and reveals", (.100, .085, .075), .95,
                    double_sided=True)
    glass = a.glass

    # ---- main block: rose walls, white banding, attic with oval niches ------
    prism_ring(m, BLOCK, BASE, EAVE, a.shell)
    # cornice under the parapet
    band_ring(m, grow(BLOCK, 1.02, 1.06), EAVE - .55, EAVE - .10, white)
    # real pier-and-coping parapet (0.40 m thick), not a zero-thickness band
    t = .40
    x0, y0, x1, y1 = -17.0, -2.0, 17.0, 22.0
    for bx0, bx1, by0, by1 in ((x0 - t, x1 + t, y0 - t, y0 + t),
                               (x0 - t, x1 + t, y1 - t, y1 + t),
                               (x0 - t, x0 + t, y0 + t, y1 - t),
                               (x1 - t, x1 + t, y0 + t, y1 - t)):
        m.block((bx0 + bx1) / 2, (by0 + by1) / 2, EAVE, bx1 - bx0,
                by1 - by0, PARAPET - EAVE, a.shell)
    # coping ring, 0.06 m proud
    t2 = .48
    for bx0, bx1, by0, by1 in ((x0 - t2, x1 + t2, y0 - t2, y0 + t2),
                               (x0 - t2, x1 + t2, y1 - t2, y1 + t2),
                               (x0 - t2, x0 + t2, y0 + t2, y1 - t2),
                               (x1 - t2, x1 + t2, y0 + t2, y1 - t2)):
        m.block((bx0 + bx1) / 2, (by0 + by1) / 2, PARAPET - .26,
                bx1 - bx0, by1 - by0, .26, white)
    if lod < 2:
        # Mannerist scrolled cresting along the market front
        step = 3.0 if lod == 0 else 4.5
        n = int(30 / step)
        for k in range(n + 1):
            cx = -15.0 + k * step
            m.block(cx, y0, PARAPET, 1.55, .46, .22, white)
            m.block(cx - .48, y0, PARAPET + .22, .42, .42,
                    .55 if lod == 0 else .36, white, top=(.30, .30))
            m.block(cx + .48, y0, PARAPET + .22, .42, .42,
                    .55 if lod == 0 else .36, white, top=(.30, .30))
            m.block(cx, y0, PARAPET + .62, 1.35, .34, .20, white)
        # corner obelisk finials
        for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
            m.block(cx, cy, PARAPET, .70, .70, .30, white)
            m.block(cx, cy, PARAPET + .30, .46, .46, 1.30, white,
                    top=(.18, .18))

    if lod < 2:
        # attic oval niches and pedimented window bays on the market front
        f = face(0, -2.0, 0, 0, -1)
        bays = [-14.6, -10.5, -6.5, 6.5, 10.5, 14.6] if lod == 0 else \
               [-13.0, -7.5, 7.5, 13.0]
        for u in bays:
            # attic oval niche
            for t in range(8):
                a0, a1 = math.tau * t / 8, math.tau * (t + 1) / 8
                m.beam(f(u + .70 * math.cos(a0), 12.35 + .55 * math.sin(a0), .10),
                       f(u + .70 * math.cos(a1), 12.35 + .55 * math.sin(a1), .10),
                       .12, white)
            # first-floor pedimented window
            a.recessed_window(f, u, 6.6, 1.55, 2.6,
                              pediment_kind=("tri", "seg")[int(u > 0)],
                              mullions=False, sill=True, keystone=(lod == 0))
            if lod == 0:
                # second window over the arcade, simple framed bay
                a.recessed_window(f, u, 2.7, 1.35, 2.1, mullions=False, sill=True)
        # recessed arched ground-floor arcade under the first storey
        n_arc = (7, 5)[lod]
        for u in ([-14.6, -10.5, -6.5, 6.5, 10.5, 14.6] if lod == 0 else
                  [-13.0, -7.5, 7.5, 13.0]):
            a.arched_opening(f, u, .65, 2.15 if lod == 0 else 2.55, 3.5,
                             trim=white, pane=dark, depth=.30,
                             n_seg=n_arc, keystone=(lod == 0))
        # side elevations: regular framed Classical bays
        for sx in (-1, 1):
            f = face(sx * 17.0, 10.0, 0, sx, 0)
            for u in range(-8, 13, 4 if lod == 0 else 6):
                for z in (2.2, 6.4):
                    a.recessed_window(f, u, z, 1.35, 2.5, mullions=False,
                                      sill=True, keystone=(lod == 0 and z > 5))

    # shallow hipped roof behind the parapet
    m.block(0, 10.0, EAVE - .4, 32.0, 20.0, 1.6, a.roof, top=(24.0, 10.0))

    # ---- corner pinnacles: slim octagonal drums with verdigris spires -------
    for cx, cy in ((-16.4, -1.4), (16.4, -1.4), (-16.4, 21.4), (16.4, 21.4)):
        a.round_stage(cx, cy, [(PARAPET - .4, 1.2), (PARAPET + 2.2, 1.2)],
                      white, 8)
        a.round_stage(cx, cy, [(PARAPET + 2.2, 1.4), (PARAPET + 2.8, 1.4)],
                      white, 8)
        a.round_stage(cx, cy, [(PARAPET + 2.8, 1.0), (PARAPET + 5.6, .10)],
                      a.copper, 8)

    # ---- the 52 m tower on the front axis ----------------------------------
    tx, ty = 0.2, 2.5
    tower(m, a, lod, tx, ty)

    # ---- fan-shaped double stair (1767-70): two sweeping flights -----------
    # The fan outline (STAIR indices 4..64) stays the podium; each arm is a
    # real flight of radial treads rising from the square to the portal.
    fan = STAIR
    neck = [(-1.9, -4.1), (2.3, -4.1), (2.3, -2.0), (-1.9, -2.0)]
    pivot = (0.2, -2.0)
    treads = [(1.00, BASE, 1.15), (0.80, 1.15, 2.30),
              (0.62, 2.30, 3.35), (0.45, 3.35, STAIR_TOP)]
    for fx, z0, z1 in treads:
        ring = [(pivot[0] + (x - pivot[0]) * fx, pivot[1] + (y - pivot[1]) * fx)
                for x, y in fan]
        prism_ring(m, ring, z0, z1, white)
    prism_ring(m, neck, BASE, STAIR_TOP, white)
    # left arm climbs from its tip (index 21) to the neck (index 9); right
    # arm from its tip (index 59) back to index 46.
    fan_flight(m, [STAIR[i] for i in range(21, 8, -1)], pivot,
               BASE + .55, STAIR_TOP, white, lod)
    fan_flight(m, [STAIR[i] for i in range(59, 45, -1)], pivot,
               BASE + .55, STAIR_TOP, white, lod)
    if lod < 2:
        # central landing rail across the neck sides
        for sx in (-1, 1):
            x = pivot[0] + sx * 2.1
            m.beam((x, -4.1, STAIR_TOP + .95), (x, -14.4, STAIR_TOP + .95),
                   .16, white, depth=.42)
            for k in range(6 if lod == 0 else 4):
                y = -4.3 - k * (1.9 if lod == 0 else 2.6)
                m.block(x, y, STAIR_TOP, .24, .24, 1.05, white)
        # portal in the tower front and the coat of arms above it
        pf = face(tx, ty - 4.85, 0, 0, -1)
        a.arched_opening(pf, 0, 4.8, 2.6, 3.4, trim=white, pane=dark,
                         depth=.32, n_seg=5 if lod == 0 else 3,
                         keystone=(lod == 0))
        m.beam(pf(-1.45, 8.2, .12), pf(0, 9.6, .12), .20, white)
        m.beam(pf(0, 9.6, .12), pf(1.45, 8.2, .12), .20, white)
        m.block(tx, ty - 4.9, 12.4, 2.6, .4, 2.6, white)      # coat-of-arms slab
        m.block(tx, ty - 5.0, 12.8, 1.8, .3, 1.8, dark)


if __name__ == "__main__":
    export("zamosc-town-hall", SIZE, build, grade=(0, -12))
