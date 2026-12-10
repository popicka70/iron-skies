"""Uspenski Cathedral (spec 0010 R29, Finland batch).

Aleksei Gornostayev's Russian-revival cathedral on the Katajanokka hill,
consecrated 25 October 1868 (parish hos.fi: central cupola 33 m high,
thirteen gilded domes; OSM way/15242921: brick, copper roof, start_date
1868). The pinned ring is an irregular 890 m2 footprint (44.8 x 34.7 m
oriented envelope): the square nave with its trefoil apse lobes on +Y, the
low annex wing on +X and buttress tabs on the -X/-Y walls. The model
extrudes the ring itself so the fitted plan keeps its IoU, and adds the
signature skyline read from the CC0/CC BY photographs: central brick drum
under a verdigris octagonal tent with a gilded onion to 33.5 m, four corner
brick turrets with green spires and gilded onions, two gilded cupolas over
the side apse lobes, the two-arch porch on granite columns with a gabled
brick front and oculus, round-arched windows with grey stone surrounds and
blind medallions (the 2026 winter view confirms the silhouette is unchanged
in the 1944 state).

Frame: the ring in model_placement's oriented-envelope frame (origin =
envelope centroid, +X at bearing 151.4 deg, +Y at bearing 61.4 deg), so the
extruded plan round-trips through check_fit. Ground: the Katajanokka rock
terrace is taken as z=0; the granite plinth runs 4 m below it. The separate
bell tower is another OSM object and is not part of this model.

Wave 43W (model-only polish, no placement change): the walls are a deep
weathered russet brick over a dressed granite ashlar plinth with a chamfered
cap, limestone plinth band, belt courses and pilasters; the eaves carry a
two-tier stepped Byzantine-Revival kokoshnik frieze; the central lantern drum
is faceted octagonal with arched belfry windows, stone sills and louvre
mullions, and the four corner turrets gain an octagonal belfry stage with
arched openings under their tents; the gilded onions are a muted warm gilt
(<= 0.43 linear RGB) crowned with Orthodox crosses and every window pane now
sits on its wall plane. Apex 33.5 m and the -4.0 m plinth are unchanged.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from concave_cap import prism_ring
from gothic import face
from landmark_mesh import export, material
from masonry import section

SIZE = (44.838, 34.743)  # the ring's oriented envelope (model_placement)
BASE = -4.0              # granite plinth on the Katajanokka rock
EAVE = 12.5              # main nave cornice (well above the porch gable)
Nave_C = (-8.55, -2.75)  # centre of the square nave (crossing)
INSET = 0.20             # authored brick walls sit this far inside the ring

# way/15242921 about the envelope centroid in the placement frame
# (+X bearing 151.4 deg towards the annex, +Y bearing 61.4 deg apse side).
RING = [
    (-12.6, 12.2), (-12.2, 13.9), (-11.4, 15.3), (-10.2, 16.4),
    (-8.8, 17.1), (-7.2, 17.4), (-5.6, 17.1), (-4.2, 16.4),
    (-3.0, 15.3), (-2.2, 14.0), (-1.8, 12.3), (-1.0, 13.0),
    (0.0, 13.5), (1.1, 13.6), (2.1, 13.4), (3.1, 12.9),
    (3.9, 12.2), (4.4, 11.3), (4.6, 10.2), (4.6, 10.0),
    (5.3, 10.0), (5.3, 7.1), (5.0, 7.1), (4.5, 5.6),
    (7.3, 5.5), (7.2, 2.6), (5.6, 2.7), (5.6, -0.8),
    (6.6, -0.8), (6.6, -0.5), (10.8, -0.5), (10.8, -0.8),
    (12.5, -0.8), (12.5, -1.1), (15.2, -1.1), (15.2, -0.8),
    (16.3, -0.8), (16.3, -0.0), (21.8, -0.1), (21.8, -0.8),
    (22.4, -0.8), (22.4, -1.6), (21.8, -1.6), (21.8, -3.2),
    (21.8, -4.8), (22.4, -4.8), (22.4, -5.7), (21.8, -5.7),
    (21.8, -6.3), (16.2, -6.3), (16.2, -5.7), (15.2, -5.7),
    (15.2, -5.3), (12.5, -5.3), (12.5, -5.7), (10.8, -5.7),
    (10.8, -6.2), (8.8, -6.2), (6.6, -6.2), (6.6, -5.7),
    (5.6, -5.7), (5.6, -8.0), (7.4, -8.1), (7.3, -11.1),
    (5.0, -11.0), (5.0, -13.8), (5.3, -13.8), (5.3, -15.8),
    (3.2, -15.8), (3.3, -15.4), (1.0, -15.5), (1.1, -17.2),
    (-2.0, -17.2), (-2.0, -15.6), (-5.3, -15.5), (-6.8, -15.5),
    (-8.5, -15.5), (-13.0, -15.5), (-13.0, -17.4), (-15.9, -17.4),
    (-15.9, -15.4), (-17.9, -15.4), (-17.9, -15.8), (-20.5, -15.8),
    (-20.5, -13.7), (-20.1, -13.7), (-20.0, -11.0), (-22.4, -10.9),
    (-22.3, -8.0), (-20.9, -8.0), (-20.8, 3.0), (-22.4, 3.0),
    (-22.3, 6.0), (-20.2, 5.9), (-20.2, 7.5), (-20.6, 7.5),
    (-20.5, 9.3), (-20.5, 10.3), (-19.0, 10.2), (-18.8, 11.3),
    (-18.2, 12.2), (-17.5, 13.0), (-16.5, 13.5), (-15.4, 13.6),
    (-14.4, 13.4), (-13.4, 13.0),
]

TURRETS = [(-18.8, -13.2), (2.9, -13.2), (-18.8, 7.6), (2.9, 7.6)]
APSES = [(-15.4, 10.0), (1.1, 10.0)]   # side lobes carry gilded cupolas
MAIN_LOBE = (-7.2, 12.0)              # central lobe: plain verdigris hood

# Straight exterior wall runs of the pinned ring (x0, x1, ring y) on the south
# side and (y0, y1, ring x) on the flanks. Windows and friezes are placed on
# these runs only, on the inset brick plane, so no detail floats over a jog.
SOUTH_RUNS = [(-20.5, -17.9, -15.8), (-17.9, -15.9, -15.4),
              (-13.0, -5.3, -15.5)]
ANNEX_RUNS = [(6.6, 10.8, -6.2), (16.2, 21.8, -6.3)]
WEST_RUN = (-8.0, 3.0, -20.8)
NAVE_EAST_X = 5.4                     # stage-2 nave wall (clamped in build)


def south_plane(y_ring):
    return y_ring + INSET


def west_plane(x_ring):
    return x_ring + INSET


def south_face(y_ring):
    return face(0.0, south_plane(y_ring), 0, 0, -1)     # u = x


def west_face(x_ring):
    return face(west_plane(x_ring), 0.0, 0, -1, 0)      # u = y


def east_face(x_plane):
    return face(x_plane, 0.0, 0, 1, 0)                  # u = -y


def signed_area(ring):
    return sum(ring[i][0] * ring[(i + 1) % len(ring)][1]
               - ring[(i + 1) % len(ring)][0] * ring[i][1]
               for i in range(len(ring))) * .5


def inset_ring(ring, d):
    """Miter-offset a closed ring inward by d metres (either winding)."""
    s = 1.0 if signed_area(ring) > 0 else -1.0
    out = []
    n = len(ring)
    for i in range(n):
        ax, ay = ring[i - 1]
        px, py = ring[i]
        bx, by = ring[(i + 1) % n]
        e1x, e1y = px - ax, py - ay
        e2x, e2y = bx - px, by - py
        l1, l2 = math.hypot(e1x, e1y), math.hypot(e2x, e2y)
        n1x, n1y = s * e1y / l1, -s * e1x / l1
        n2x, n2y = s * e2y / l2, -s * e2x / l2
        den = max(.3, 1 + n1x * n2x + n1y * n2y)
        out.append((px - d * (n1x + n2x) / den,
                    py - d * (n1y + n2y) / den))
    return out


def kokoshnik(m, f, u, z, w, h, brick, trim, *, step=0.0):
    """A keeled Russian-Revival hood: brick plate with a stone rim.

    `step` raises a smaller second hood inside the first so a frieze reads as
    the stepped Byzantine gable band, not a single scallop row.
    """
    prof = [(-w / 2, 0), (w / 2, 0), (w / 2, h * .48), (0, h),
            (-w / 2, h * .48)]
    m.add([f(u + du, z + dz, .02) for du, dz in prof] +
          [f(u + du, z + dz, .30) for du, dz in prof],
          [(0, 1, 2, 3, 4), (9, 8, 7, 6, 5),
           (0, 5, 6, 1), (1, 6, 7, 2), (2, 7, 8, 3), (3, 8, 9, 4),
           (4, 9, 5, 0)], brick)
    for a, b in zip(prof, prof[1:] + prof[:1]):
        m.beam(f(u + a[0], z + a[1], .31), f(u + b[0], z + b[1], .31),
               .16, trim)
    if step > 0.0:
        sw, sh = w * .58, h * .62
        prof2 = [(-sw / 2, 0), (sw / 2, 0), (sw / 2, sh * .48), (0, sh),
                 (-sw / 2, sh * .48)]
        m.add([f(u + du, z + dz + step * h, .31) for du, dz in prof2] +
              [f(u + du, z + dz + step * h, .50) for du, dz in prof2],
              [(0, 1, 2, 3, 4), (9, 8, 7, 6, 5),
               (0, 5, 6, 1), (1, 6, 7, 2), (2, 7, 8, 3), (3, 8, 9, 4),
               (4, 9, 5, 0)], brick)
        for a, b in zip(prof2, prof2[1:] + prof2[:1]):
            m.beam(f(u + a[0], z + a[1] + step * h, .51),
                   f(u + b[0], z + b[1] + step * h, .51), .15, trim)


def course(m, f, u, z, w, mat, h=.32, p=.10):
    """A short horizontal stone course on a face frame."""
    m.beam(f(u - w / 2, z, p), f(u + w / 2, z, p), h, mat)


def quoins(m, x, y, z0, z1, mat):
    """Alternating corner stones on a vertical arris."""
    z = z0
    i = 0
    while z < z1:
        w = .85 if i % 2 == 0 else .55
        m.block(x, y, z, w, w, min(.62, z1 - z), mat)
        z += .62
        i += 1


def ring_band(m, ring, z0, z1, out, mat):
    """A proud horizontal course strip on a closed wall ring."""
    o = inset_ring(ring, -out)
    n = len(ring)
    v = [(x, y, z0) for x, y in o] + [(x, y, z1) for x, y in o]
    f = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    m.add(v, f, mat)


def frieze(m, f, us, z, w, h, brick, trim, *, step=0.0):
    for u in us:
        kokoshnik(m, f, u, z, w, h, brick, trim, step=step)


def pilaster(m, f, u, z0, z1, mat, cap, *, w=.34, d=.30):
    """A limestone pilaster strip with a moulded capital and base."""
    x, y, _ = f(u, (z0 + z1) / 2, d / 2)
    nx = f(u, 0, 1)[0] - f(u, 0, 0)[0]
    ny = f(u, 0, 1)[1] - f(u, 0, 0)[1]
    if abs(nx) > abs(ny):
        m.block(x, y, z0, d, w, z1 - z0, mat)
    else:
        m.block(x, y, z0, w, d, z1 - z0, mat)
    m.beam(f(u, z1 - .06, d / 2), f(u, z1 - .06, d / 2 + .10), w + .12, cap)
    m.beam(f(u, z0 + .12, d / 2), f(u, z0 + .12, d / 2 + .08), w + .08, cap)


def onion(m, x, y, z, h, r, mat, lod):
    """Gilded onion dome: bulged profile on a short neck."""
    levels = [(z - .3, .30*r), (z, .45*r), (z + .22*h, r),
              (z + .50*h, .92*r), (z + .78*h, .50*r), (z + h, .12*r)]
    section(m, x, y, levels, mat, (12, 8, 6)[lod])


def tent(m, x, y, z, h, r, mat, lod, sides=8):
    """Verdigris tent roof with a slightly concave profile."""
    levels = [(z, r), (z + .45*h, .62*r), (z + .80*h, .30*r), (z + h, .05)]
    section(m, x, y, levels, mat, (sides, max(sides - 2, 4), 4)[lod])


def nave_roof(m, c, eave, peak, mat, seam, trim):
    """Hip roof over the nave ring corners (ring walls carry the eave)."""
    top = [(x, y, eave) for x, y in c]
    ends = [tuple((a+b)/2 for a, b in zip(c[i], c[j]))
            for i, j in ((0, 3), (1, 2))]
    ridge = [(x*.96+xx*.04, y*.96+yy*.04, peak)
             for (x, y), (xx, yy) in zip(ends, ends[::-1])]
    m.add([*top, *ridge], [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], mat)
    m.beam(*ridge, .16, seam)
    for i in range(4):
        m.beam(top[i], top[(i+1) % 4], .26, trim)


def turret(m, lod, c, x, y):
    m.block(x, y, 0.0, 3.4, 3.4, 17.0, c.brick)
    m.block(x, y, 16.2, 4.0, 4.0, .8, c.trim)
    if lod == 0:
        for sx in (-1, 1):
            for sy in (-1, 1):
                z = 1.2
                while z < 16.0:
                    w = .85 if int(z) % 2 else .55
                    m.block(x + sx * 1.55, y + sy * 1.55, z, w, w,
                            min(1.25, 16.0 - z), c.trim)
                    z += 1.35
        for z in (5.0, 9.4, 13.6):
            m.block(x, y, z, 3.66, 3.66, .34, c.trim)
    if lod < 2:
        for s in (-1, 1):
            f = face(x, y + s * 1.70, 0, 0, s)
            kokoshnik(m, f, 0.0, 14.0, 2.4, 1.5, c.brick, c.trim)
            f2 = face(x + s * 1.70, y, 0, s, 0)
            kokoshnik(m, f2, 0.0, 14.0, 2.6, 1.5, c.brick, c.trim)
    if lod < 2:
        # Faceted octagonal belfry stage with arched openings in each face.
        c.round_stage(x, y, [(15.1, 1.95), (16.55, 1.93)], c.brick,
                      (8, 6, 4)[lod])
        if lod == 0:
            for i in range(0, 8, 2):
                a = math.tau * i / 8
                fi = face(x + math.cos(a) * 1.80, y + math.sin(a) * 1.80, 0,
                          math.cos(a), math.sin(a))
                c.arch(fi, 0.0, 15.35, .70, 1.10, pane=c.dark)
                m.beam(fi(0, 15.35, .15), fi(0, 16.35, .15), .10, c.trim)
        c.round_stage(x, y, [(16.55, 1.91), (16.90, 2.02)], c.trim,
                      (8, 6, 4)[lod])
    tent(m, x, y, 17.0, 5.0, 2.6, c.verdigris, lod)
    if lod == 0:
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            m.beam((x + 2.6 * math.cos(a), y + 2.6 * math.sin(a), 17.0),
                   (x + .12 * math.cos(a), y + .12 * math.sin(a), 22.0),
                   .16, c.trim)
    onion(m, x, y, 21.7, 2.6, 1.0, c.gold, lod)
    c.cross(x, y, 24.3, 1.5, c.gold)


def apse_dome(m, lod, c, x, y):
    """Side-lobe cupola: brick drum, verdigris tent, gilded onion."""
    c.round_stage(x, y, [(EAVE, 2.3), (EAVE + 2.1, 2.1)], c.brick,
                  (10, 8, 6)[lod], phase=math.pi/10)
    if lod == 0:
        for i in range(10):
            a = math.pi / 10 + math.tau * i / 10
            f = face(x + 2.3 * math.cos(a), y + 2.3 * math.sin(a), 0,
                     math.cos(a), math.sin(a))
            kokoshnik(m, f, 0.0, EAVE + .2, 1.05, .85, c.brick, c.trim)
    if lod < 2:
        c.round_stage(x, y, [(EAVE + 2.1, 2.35), (EAVE + 2.35, 2.35)],
                      c.trim, (10, 8, 6)[lod], phase=math.pi/10)
    tent(m, x, y, EAVE + 2.35, 4.2, 2.5, c.verdigris, lod)
    onion(m, x, y, EAVE + 6.2, 2.6, .85, c.gold, lod)
    c.cross(x, y, EAVE + 8.8, 1.3, c.gold)


def central(m, lod, c):
    """Square transition, octagonal drum, tent and gilded cupola to 33.5 m."""
    x, y = Nave_C
    m.block(x, y, EAVE - 1.0, 9.0, 9.0, 5.5, c.brick)
    if lod < 2:
        for dx in (-4.5, 4.5):
            for dy in (-4.5, 4.5):
                m.block(x+dx, y+dy, EAVE - 1.0, 1.0, 1.0, 5.5, c.trim)
    c.round_stage(x, y, [(17.0, 4.5), (23.5, 4.1)], c.brick,
                  (8, 6, 6)[lod], phase=math.pi/8)
    if lod < 2:
        for i in range(8):
            a = math.pi/8 + math.tau*i/8
            fi = face(x + math.cos(a)*4.2, y + math.sin(a)*4.2, 0,
                      math.cos(a), math.sin(a))
            c.arch(fi, 0.0, 18.4, 1.3, 3.9, pane=c.dark)
            # arched belfry windows: stone sill, louvre mullion and hood
            m.beam(fi(-.68, 18.30, .10), fi(.68, 18.30, .10), .22, c.trim)
            m.beam(fi(0, 18.4, .15), fi(0, 21.6, .15), .11, c.trim)
            m.beam(fi(-1.45, 22.20, .12), fi(1.45, 22.20, .12), .20, c.trim)
            if lod == 0:
                for u in (-.42, .42):
                    m.beam(fi(u, 18.5, .15), fi(u, 21.5, .15), .07, c.trim)
        # drum pilasters with capitals, corbel table and kokoshnik hoods
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            px, py = x + math.cos(a) * 4.55, y + math.sin(a) * 4.55
            m.block(px, py, 17.0, .34, .34, 5.7, c.trim)
            m.block(px, py, 22.35, .48, .48, .28, c.trim)
        if lod == 0:
            for i in range(8):
                a = math.pi / 8 + math.tau * i / 8
                px, py = x + math.cos(a) * 4.36, y + math.sin(a) * 4.36
                m.block(px, py, 22.75, .46, .46, .46, c.trim)
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            f = face(x + math.cos(a) * 4.3, y + math.sin(a) * 4.3, 0,
                     math.cos(a), math.sin(a))
            kokoshnik(m, f, 0.0, 22.0, 1.5, 1.15, c.brick, c.trim)
    c.round_stage(x, y, [(23.1, 4.7), (24.1, 4.7)], c.trim,
                  (8, 6, 6)[lod], phase=math.pi/8)
    c.round_stage(x, y, [(24.1, 4.55), (24.55, 4.55)], c.patina,
                  (8, 6, 6)[lod], phase=math.pi/8)
    tent(m, x, y, 24.55, 4.35, 4.5, c.verdigris, lod)
    onion(m, x, y, 28.5, 3.4, 1.5, c.gold, lod)
    c.cross(x, y, 31.9, 1.6, c.gold)


def porch(m, lod, c):
    """West-southwest entrance: two round arches on granite columns."""
    m.block(-3.0, -14.9, 0.0, 7.0, 2.7, 8.4, c.brick)
    m.block(-3.0, -14.9, 8.4, 7.4, 3.0, .5, c.trim)
    f = face(-3.0, -16.24, 0, 0, -1)
    for u in (-1.6, 1.6):
        c.arch(f, u, 0.3, 2.4, 5.0, pane=c.dark)
    if lod == 0:
        c.rose(f, 0.0, 7.2, .7)
    for x in (-6.1, -3.0, 0.1):
        m.block(x, -16.5, 0.0, 1.4, 1.4, .7, c.granite)
        m.beam((x, -16.5, .7), (x, -16.5, 6.0), 1.0, c.granite, sides=12)
        m.block(x, -16.5, 6.0, 1.5, 1.5, .5, c.trim)
    # pediment across the porch: ridge perpendicular to the facade
    c.gable(-16.6, -13.6, -3.0, 7.4, 8.9, 11.4, cross=True, mat=c.verdigris)
    if lod < 2:
        fp = face(-3.0, -16.42, 0, 0, -1)
        frieze(m, fp, (-2.4, 0.0, 2.4), 8.5, 1.3, .9, c.brick, c.trim,
               step=.45)
    # buttress tab on the same wall (ring tab at x -15.9..-13.0)
    m.block(-14.45, -16.2, 0.0, 2.9, 2.4, 12.5, c.brick)
    m.block(-14.45, -16.2, 12.5, 3.2, 2.7, .4, c.trim)


def wall_window(m, lod, f, u, w, h, c, *, sill=True, z0=2.35):
    """Round-arched window with a dressed sill and jambs, seated on `f`."""
    c.arch(f, u, z0, w, h, pane=c.dark)
    if lod < 2 and sill:
        x, y, _ = f(u, 0, .14)
        nx = f(u, 0, 1)[0] - f(u, 0, 0)[0]
        ny = f(u, 0, 1)[1] - f(u, 0, 0)[1]
        if abs(nx) > abs(ny):
            m.block(x, y, z0 - .24, .30, w + .34, .24, c.granite)
        else:
            m.block(x, y, z0 - .24, w + .34, .30, .24, c.granite)
        for s in (-1, 1):
            bx, by, _ = f(u + s * (w / 2 + .09), 0, .11)
            m.block(bx, by, z0, .22, .22, h - .28, c.trim)


def brick_details(m, lod, c):
    """Round-arched windows, pilasters, belt courses and kokoshnik friezes on
    the measured straight wall runs (never across a ring jog)."""
    # --- nave south wall, x -13.0..-5.3 at ring y -15.5 -------------------
    fs = south_face(-15.5)
    for u in (-11.6, -6.8):
        wall_window(m, lod, fs, u, 1.9, 5.3, c)
        # upper round-arched clerestory window with a stone hood
        wall_window(m, lod, fs, u, 1.15, 2.5, c, sill=False, z0=8.25)
        if lod < 2:
            m.beam(fs(u - .85, 11.05, .14), fs(u + .85, 11.05, .14),
                   .18, c.trim)
    if lod == 0:
        for u in (-9.2,):
            c.rose(fs, u, 10.6, .85)
    if lod < 2:
        frieze(m, fs, (-11.6, -8.6, -6.1), EAVE - 2.9, 2.2, 1.45,
               c.brick, c.trim, step=(.42 if lod == 0 else 0.0))
        if lod == 0:
            for u in (-12.6, -10.2, -7.8, -5.8):
                pilaster(m, fs, u, 1.35, EAVE - 1.1, c.trim, c.granite)
        m.block(-9.15, south_plane(-15.5) + .05, 9.7, 7.5, .22, .34,
                c.trim)
        m.block(-9.15, south_plane(-15.5) + .05, EAVE - .6, 7.5, .30, .55,
                c.trim)

    # --- south-west run, x -20.5..-17.9 at ring y -15.8 ------------------
    fsw = south_face(-15.8)
    wall_window(m, lod, fsw, -19.2, 1.7, 4.6, c)
    if lod < 2:
        frieze(m, fsw, (-19.2,), EAVE - 2.9, 1.9, 1.35, c.brick, c.trim,
               step=.42)
        m.block(-19.2, south_plane(-15.8) + .05, 9.7, 2.6, .22, .34, c.trim)

    # --- south projection, x -17.9..-15.9 at ring y -15.4 ----------------
    fsp = south_face(-15.4)
    if lod < 2:
        frieze(m, fsp, (-16.9,), EAVE - 2.9, 1.8, 1.3, c.brick, c.trim,
               step=.42)

    # --- west wall, y -8.0..3.0 at ring x -20.8 ---------------------------
    fw = west_face(-20.8)
    for u in (-6.4, -1.6):
        wall_window(m, lod, fw, u, 1.9, 5.3, c)
        wall_window(m, lod, fw, u, 1.15, 2.4, c, sill=False, z0=8.3)
    if lod < 2:
        frieze(m, fw, (-6.4, -3.4, -.4, 2.0), EAVE - 2.9, 2.0, 1.35,
               c.brick, c.trim)
        if lod == 0:
            for u in (-7.4, -4.8, -2.2, .4, 2.6):
                pilaster(m, fw, u, 1.35, EAVE - 1.1, c.trim, c.granite)
        m.block(-20.55, -2.5, 9.7, .22, 10.5, .34, c.trim)

    # --- nave east wall above the annex (clamped plane x = 5.4) ----------
    fe = east_face(NAVE_EAST_X)
    if lod < 2:
        for u in (-11.2, -3.2):
            wall_window(m, lod, fe, u, 1.7, 3.4, c, sill=False, z0=7.4)
        frieze(m, fe, (-6.4, -3.0), EAVE - 2.9, 2.0, 1.3, c.brick, c.trim)

    # --- annex south walls -------------------------------------------------
    for x0, x1, yr in ANNEX_RUNS:
        fa = south_face(yr)
        mid = (x0 + x1) / 2
        wall_window(m, lod, fa, mid, 1.5, 3.4, c)
        if lod < 2:
            frieze(m, fa, (mid,), 6.4, 1.6, 1.0, c.brick, c.trim)
            m.block(mid, south_plane(yr) + .05, 6.15, (x1 - x0) - .3,
                    .22, .30, c.trim)


def annex(m, lod, c):
    """Low wing on +X (walls come from the ring stage) with a green gable."""
    c.gable(5.6, 22.4, -3.2, 5.9, 7.0, 9.4, mat=c.verdigris)
    if lod == 0:
        for x in range(7, 23, 4):
            m.beam((x, -6.1, 7.05), (x, -3.2, 9.35), .08, c.patina)
            m.beam((x, -0.3, 7.05), (x, -3.2, 9.35), .08, c.patina)
    # small round-arched window on the annex's east wall (ring x 21.8)
    fe = face(21.8 - INSET, 0.0, 0, 1, 0)
    if lod < 2:
        c.arch(fe, -2.9, 2.4, 1.3, 3.2, pane=c.dark)


def build(mesh, lod):
    # Deep weathered rusty red-brown Finnish brick + patinated verdigris copper
    # (CC BY 2.0 Uspenski Cathedral in Katajanokka, Helsinki, Finland, 2024 June.jpg;
    # de-blued so Godot noon sun reads warm russet-brown brick, never pink).
    c = Masonry(mesh, lod, stone=(.155, .052, .028), trim=(.335, .315, .285),
                roof=(.115, .21, .175), base=BASE)
    c.brick = material("Uspenski red brick", (.155, .052, .028), .94)
    c.header = material("Darker header brick", (.108, .033, .020), .95)
    c.trim = material("Weathered grey stone", (.205, .192, .170), .91)
    c.granite = material("Weathered granite plinth", (.155, .146, .132), .94)
    c.damp = material("Damp granite base", (.125, .12, .11), .96)
    c.verdigris = material("Verdigris tents", (.105, .195, .165), .60, .18)
    c.patina = material("Dark copper patina", (.072, .145, .125), .68, .12)
    # Muted warm gilt: weathered leaf over copper, not bright gold (max 0.40).
    c.gold = material("Gilded domes", (.40, .285, .075), .40, .68)

    m = mesh
    # Weathered granite plinth, proud of the inset brick walls, with an
    # ear-clipped cap so the plan check keeps the true OSM ring.
    ccw = list(reversed(RING))
    prism_ring(m, ccw, BASE, .65, c.damp)
    prism_ring(m, ccw, .65, 1.0, c.granite)
    # dressed ashlar plinth: proud face course with a chamfered cap
    ring_band(m, ccw, .28, .40, .06, c.granite)
    ring_band(m, ccw, .98, 1.12, .10, c.granite)
    walls = inset_ring(ccw, INSET)
    if lod == 0:
        for i in range(0, len(ccw), 2):
            x, y = ccw[i]
            m.block(x, y, .40, .52, .52, .58, c.granite)
    # stage 1: whole footprint (nave + low annex wing) to the annex eave
    prism_ring(m, walls, .95, 7.0, c.brick)
    # stage 2: the nave itself (ring clamped at the annex wall) to full eave
    nave = []
    for x, y in walls:
        p = (min(x, 5.4), y)
        if not nave or p != nave[-1]:
            nave.append(p)
    prism_ring(m, nave, 7.0, EAVE, c.brick)
    if lod == 0:
        ring_band(m, nave, EAVE - .2, EAVE + .55, .10, c.trim)
        ring_band(m, nave, EAVE - .75, EAVE - .35, .14, c.patina)
    nave_roof(m, [(-20.9, -13.4), (5.6, -13.4), (5.6, 9.8), (-20.9, 9.8)],
              EAVE, 15.5, c.verdigris, c.seam, c.trim)
    if lod == 0:
        for x in range(-19, 6, 4):
            m.beam((x, -13.35, 12.6), (x, -1.8, 15.45), .09, c.patina)
            m.beam((x, 9.75, 12.6), (x, -1.8, 15.45), .09, c.patina)
    tent(m, *MAIN_LOBE, 10.5, 4.6, 3.2, c.verdigris, lod, sides=10)
    if lod == 0:
        for i in range(10):
            a = math.pi / 10 + math.tau * i / 10
            m.beam((MAIN_LOBE[0] + 3.15 * math.cos(a),
                    MAIN_LOBE[1] + 3.15 * math.sin(a), 10.6),
                   (MAIN_LOBE[0], MAIN_LOBE[1], 15.0), .18, c.patina)
    for x, y in APSES:
        apse_dome(m, lod, c, x, y)
    for x, y in TURRETS:
        turret(m, lod, c, x, y)
    central(m, lod, c)
    porch(m, lod, c)
    annex(m, lod, c)
    brick_details(m, lod, c)


if __name__ == "__main__":
    export("uspenski-cathedral", SIZE, build)
