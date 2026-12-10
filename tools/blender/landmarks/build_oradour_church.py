"""Eglise Saint-Martin d'Oradour-sur-Glane: the roofless ruin of June 1944.

way/176596588 in the pinned France extract (building=church, name "Eglise
Saint-Martin", wikidata Q53864877), the old village church in the martyr
village.  On 10 June 1944 the Waffen-SS locked the women and children inside,
set the church alight and machine-gunned those who tried to escape; the nave
was left roofless, its vault partly collapsed in the following weeks, and the
16th-century fortified bell tower was reduced to a stump.  The model is that
ruin from late June 1944 onward: standing scorched walls with window voids,
broken wall heads, the open nave, the round corner stair turret and the tower
stump.  The post-war new village church (`way/109157180`, 1953) is not this
building, and no post-war roof is modelled.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 19.56 deg along the nave axis; +Y is the south-east side).  The
mapped ring is 19.04 x 22.60 m.  Footings 2 m below grade; the earth floor is
inside the walls.  9 m is the highest surviving nave wall head and 19.4 m the
tower stump apex, both estimated from the public-domain 2004 photographs of the
ruin (Dennis Nilsson, PD); no exact survey was found.

Round 43P (model-only polish): every wall face is laid in proud Limousin
granite rubble courses with tonal variation, the heads are broken into ragged
steps with a soot band, the openings carry dressed voussoirs, the corners carry
stepped buttresses and the tower keeps its charred belfry voids.  Applied
detail sits on a depth ladder wider than the audited coplanar tolerance, so no
two same-facing faces share a plane.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
from landmark_mesh import export, material

SIZE = (19.041, 22.602)
BASE = -2.0

# way/176596588 in the model frame (rounded 0.1 m).
RING = [(9.52, 6.4), (4.06, 6.39), (4.1, 11.3), (-5.03, 11.3),
        (-5.09, 7.61), (-9.52, 7.42), (-9.2, -6.2), (-4.14, -6.09),
        (-3.88, -11.3), (9.13, -11.3)]

# Per-edge surviving wall head (the ruin's broken top), metres above grade.
TOPS = [7.0, 9.0, 3.2, 8.0, 6.0, 8.5, 7.2, 5.8, 8.8, 6.6]

# The martyr village around the church: 17 OSM ways tagged `historic=ruins`
# within 85 m, in the same model frame.
RUINS = [
    ("712161594", "", [
        (-5.1, 7.6), (-5.0, 11.3), (1.1, 24.8), (-6.1, 32.0), (-18.9, 11.7),
        (-9.5, 7.4),
    ]),
    ("1139564849", "Presbytere", [
        (-9.2, -6.2), (-4.1, -6.1), (-3.9, -11.3), (-5.3, -15.5), (-20.7, -25.5),
        (-26.1, -16.5), (-13.4, -8.2),
    ]),
    ("712161608", "", [
        (34.5, 24.7), (30.7, 28.5), (29.4, 27.4), (26.0, 31.0), (24.3, 29.5),
        (21.4, 32.6), (19.9, 31.7), (12.2, 39.1), (10.4, 37.8), (8.8, 39.5),
        (3.2, 33.6), (6.4, 30.5), (4.0, 25.2), (5.9, 20.3), (12.3, 14.6),
        (16.2, 19.1), (10.2, 24.1), (12.0, 26.1), (17.0, 21.9), (19.9, 24.4),
        (23.4, 23.0), (17.9, 18.0), (20.0, 15.8), (21.3, 16.5), (23.6, 14.0),
    ]),
    ("1159267071", "Halles", [
        (28.3, 9.9), (31.3, 6.1), (42.1, 14.6), (39.1, 18.4),
    ]),
    ("225101121", "", [
        (-47.2, -8.9), (-37.8, -14.3), (-27.8, 3.5), (-24.0, 2.0), (-23.6, 3.0),
        (-29.2, 5.9), (-38.5, -9.6), (-44.9, -5.3),
    ]),
    ("1139564844", "", [
        (-28.7, 16.7), (-35.6, 10.6), (-45.3, 19.9), (-39.2, 25.5),
    ]),
    ("1139564845", "", [
        (-47.5, 14.9), (-41.5, 11.6), (-43.1, 6.5), (-45.1, 4.3), (-51.5, 9.2),
    ]),
    ("225101120", "", [
        (-56.4, -3.0), (-49.2, 7.5), (-45.1, 4.3), (-43.1, 6.5), (-39.3, 3.5),
        (-47.2, -8.9),
    ]),
    ("712161580", "", [
        (18.7, 42.5), (22.1, 47.0), (29.9, 41.3), (26.6, 37.2),
    ]),
    ("1139564826", "", [
        (38.4, -17.5), (43.9, -8.0), (55.8, -15.0), (51.5, -24.7),
    ]),
    ("1139564827", "", [
        (43.9, -8.0), (52.8, 3.1), (63.2, -4.3), (55.8, -15.0),
    ]),
    ("712161595", "", [
        (61.1, 45.5), (58.6, 55.9), (40.8, 39.7), (42.6, 38.3), (38.7, 34.6),
        (34.5, 37.6), (30.1, 34.2), (43.2, 25.4),
    ]),
    ("271770013", "Grange Milord", [
        (49.8, 32.8), (56.0, 39.7), (48.8, 47.0), (40.8, 39.7),
    ]),
    ("712325202", "", [
        (51.4, 51.6), (42.8, 62.4), (32.9, 56.2), (37.6, 50.4), (43.8, 45.1),
    ]),
    ("1159267068", "Grange Bouchoule", [
        (14.6, -65.8), (19.2, -75.6), (34.4, -64.9), (28.4, -58.8),
    ]),
    ("712161579", "", [
        (-17.2, 73.7), (-19.2, 63.0), (-23.2, 63.9), (-21.1, 74.5),
    ]),
    ("712325197", "", [
        (31.0, 75.2), (29.8, 78.5), (17.3, 73.2), (22.4, 63.8), (30.3, 67.3),
        (28.9, 70.6), (26.0, 69.3), (24.5, 72.3),
    ]),
]

# Deterministic broken wall heads for the village shells, metres above grade.
RUIN_TOPS = (2.2, 1.3, 2.8, 1.7, 2.5, 1.1, 2.0, 1.5)

# Deterministic broken-masonry profile: each edge is split into segments whose
# heads step up and down around the edge's mean top.
STEPS = (-0.0, -0.9, 0.35, -0.45, 0.75, -0.25, 0.15, -1.15, 0.5, -0.6)

# Applied-detail depth ladder (metres above the wall plane); every rung is
# wider than the 0.03 m coplanar tolerance used by the audit.
P_STONE = .080
P_PANEL = .130
P_DRESS = .180
P_SOOT = .235
P_RAG = .290
P_TRIM = .290


def _hash(*key):
    h = 2166136261
    for value in key:
        h = ((h ^ (value & 0xffffffff)) * 16777619) & 0xffffffff
    return h


def signed_area(ring):
    return sum(ring[i][0] * ring[(i + 1) % len(ring)][1]
               - ring[(i + 1) % len(ring)][0] * ring[i][1]
               for i in range(len(ring)))


def orient(ring):
    """Return the ring counter-clockwise in the model (x, y) plane."""
    return list(ring) if signed_area(ring) > 0 else list(reversed(ring))


def plan_prism(m, plan, z0, z1, mat, *, bottom=True, top=True):
    """Extrude a plan ring along +Z with outward normals whatever its order.

    ``bottom=False`` leaves the lower cap open: below-grade masses do not need
    one and open caps cannot z-fight with each other.
    """
    ring = orient(plan)
    n = len(ring)
    lo = [(x, y, z0) for x, y in ring]
    hi = [(x, y, z1) for x, y in ring]
    faces = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    if top:
        faces.append(tuple(range(n, 2 * n)))
    if bottom:
        faces.append(tuple(reversed(range(n))))
    m.add([*lo, *hi], faces, mat)


def edge_frame(a, b):
    ux, uy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(ux, uy) or 1.0
    return ux / length, uy / length, length


def window_profile(w, h):
    """Two-centred pointed head over rectangular jambs, from the sill."""
    r = w / 2
    rise = min(r * 1.10, h * .58)
    spring = h - rise
    c = (rise * rise - r * r) / w
    rad = c + r
    th = math.atan2(rise, c)
    left = [(c + rad * math.cos(math.pi - th * i / 6),
             rad * math.sin(math.pi - th * i / 6)) for i in range(7)]
    arch = left + [(-u, z) for u, z in reversed(left[:-1])]
    return [(-r, 0.0), (r, 0.0), (r, spring)] \
        + [(u, spring + z) for u, z in arch[-2:0:-1]] + [(-r, spring)]


def round_profile(w, h):
    """Semicircular head over rectangular jambs, from the sill."""
    r = w / 2
    rise = min(r, h * .55)
    spring = h - rise
    pts = [(r * math.cos(math.pi * i / 6),
            rise * math.sin(math.pi * i / 6)) for i in range(7)]
    return [(-r, 0.0), (r, 0.0), (r, spring)] \
        + [(u, spring + z) for u, z in pts[1:-1]] + [(-r, spring)]


def void(m, f, u, z, w, h, mats, *, pointed=True, lod=0, sill=True):
    """Dark scorched opening with a dressed voussoir surround."""
    prof = (window_profile if pointed else round_profile)(w, h)
    m.add([f(u + uu, z + zz, P_PANEL) for uu, zz in prof],
          [tuple(range(len(prof)))], mats["void"])
    if lod == 2:
        return
    r = w / 2
    n = len(prof)
    band = []
    for i in range(n):
        a, b = prof[i], prof[(i + 1) % n]
        du, dz = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(du, dz) or 1.0
        nu, nz = dz / ln, -du / ln
        if a[1] < 1e-6 and b[1] < 1e-6:
            continue                      # sill edge closes with the sill
        band.append((a, b, (a[0] + nu * .22, a[1] + nz * .22),
                     (b[0] + nu * .22, b[1] + nz * .22)))
    for a, b, ao, bo in band:
        m.add([f(u + a[0], z + a[1], P_DRESS), f(u + b[0], z + b[1], P_DRESS),
               f(u + bo[0], z + bo[1], P_DRESS), f(u + ao[0], z + ao[1], P_DRESS)],
              [(0, 1, 2, 3)], mats["dress"])
    if sill:
        m.beam(f(u - r - .34, z - .06, P_TRIM), f(u + r + .34, z - .06, P_TRIM),
               .24, mats["dress"], depth=.14)


def stone_face(m, f, u0, u1, z0, z1, mats, seed, *, ch=.44, plen=1.12,
               prow=P_STONE, tones=("granite", "granite_lt", "granite_dk")):
    """Proud Limousin granite rubble courses with a running ragged bond."""
    length = u1 - u0
    rows = int((z1 - z0) / ch)
    for row in range(rows):
        z = z0 + row * ch
        t = (-.5 * plen if row % 2 else 0.0) + .04
        k = 0
        while t < length - .12:
            span = plen * (.62 + .30 * ((_hash(seed, row, k) % 100) / 100.0))
            a, b = u0 + max(t, 0.0), u0 + min(t + span, length)
            if b - a > .30:
                tone = tones[_hash(seed, row, k, 7) % len(tones)]
                _tile(m, f, a, b, z, z + ch * .90, prow, mats[tone],
                      p0=-.22)
            t += span + .05
            k += 1


def _fplate(m, f, prof, depth, mat, *, back=-.03):
    """Open-backed plate on a wall face (no buried back face, no top cap)."""
    n = len(prof)
    m.add([f(u, z, back) for u, z in prof] + [f(u, z, depth) for u, z in prof],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(range(n, 2 * n))], mat)


def _tile(m, f, u0, u1, z0, z1, p1, mat, p0=-.03):
    """Face + two jambs only: a rubble stone with no head or sole plane."""
    m.add([f(u0, z0, p0), f(u1, z0, p0), f(u1, z1, p0), f(u0, z1, p0),
           f(u0, z0, p1), f(u1, z0, p1), f(u1, z1, p1), f(u0, z1, p1)],
          [(4, 5, 6, 7), (3, 0, 4, 7), (1, 2, 6, 5)], mat)


def _box(m, f, u0, u1, z0, z1, p1, mat, p0=-.03):
    n = 4
    m.add([f(u0, z0, p0), f(u1, z0, p0), f(u1, z1, p0), f(u0, z1, p0),
           f(u0, z0, p1), f(u1, z0, p1), f(u1, z1, p1), f(u0, z1, p1)],
          [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6),
           (3, 0, 4, 7)], mat)


def wall_run(m, a, b, nx, ny, top, mats, seed, lod, *, thick=.8, soot_h=.85,
             stones=True, foot=BASE, caps=True, out=0.0):
    """One broken wall segment: rubble face, dark joint backing and soot head.

    The wall is a shell, not a solid: proud stones with a dark backing plane
    behind them (0.28 m) and a second plane closing the inner face.  Nothing in
    the shell can be within the coplanar tolerance of the stones, and the head
    band buries the top of the backing, so neighbouring segments cannot meet in
    a shared plane.
    """
    f = face(a[0], a[1], 0, nx, ny)
    _, _, length = edge_frame(a, b)
    body = max(foot + .5, top - soot_h)
    if out:
        f = face(a[0] + nx * out, a[1] + ny * out, 0, nx, ny)
    # Dark joint backing behind the stones, and the inner face of the wall.
    m.add([f(0.0, foot, -.22), f(length, foot, -.22), f(length, top, -.22),
           f(0.0, top, -.22)], [(0, 1, 2, 3)], mats["granite_dk"])
    m.add([f(0.0, foot, -thick), f(0.0, top, -thick),
           f(length, top, -thick), f(length, foot, -thick)],
          [(0, 1, 2, 3)], mats["granite_dk"])
    if stones and lod < 2:
        stone_face(m, f, 0.0, length, max(.15, foot + 1.4),
                   max(.5, body - .05), mats, seed, ch=(.48, .62)[lod],
                   plen=(1.30, 1.7)[lod])
    # Charred head band over the whole thickness, proud of the stone face.
    if soot_h > 0:
        _tile(m, f, .02, length - .02, body, top, P_SOOT, mats["soot"],
              p0=-thick + .04)
    # A few ragged blocks on the broken head, each below its own cap.
    if lod == 0:
        for i in range(2):
            h = .22 + .18 * ((_hash(seed, i) % 100) / 100.0)
            u = (.2 + .55 * i) * length
            _box(m, f, u, u + .48, top + .01, top + .01 + h, P_RAG,
                 mats["granite_dk"], p0=-thick + .04)


def buttress(m, x, y, nx, ny, top, mats, seed, lod):
    """Stepped corner buttress, battered in three stages."""
    tx, ty = -ny, nx
    stages = ((1.55, .62, .34), (1.28, .44, .66), (1.02, .26, .94))
    for i, (w, proj, frac) in enumerate(stages if lod < 2 else stages[:2]):
        z1 = min(top - .35, max(1.4, top * frac))
        z0 = 0.0 if i == 0 else min(top - .45, max(1.0, top * stages[i - 1][2]))
        if z1 - z0 < .35:
            continue
        back = .04 + .07 * i
        plan = [(x + tx * w / 2 - nx * back, y + ty * w / 2 - ny * back),
                (x - tx * w / 2 - nx * back, y - ty * w / 2 - ny * back),
                (x - tx * w / 2 + nx * proj, y - ty * w / 2 + ny * proj),
                (x + tx * w / 2 + nx * proj, y + ty * w / 2 + ny * proj)]
        plan_prism(m, plan, z0 - .06 * (seed % 3), z1, mats["granite"],
                   bottom=False)
        if lod == 0:
            cap = [(px + nx * .09, py + ny * .09) for px, py in plan]
            plan_prism(m, cap, z1 + .02, z1 + .24, mats["dress"])


def collinear_overlap(a, b, seen, tol=.16):
    """True when a-b lies on an already built wall line (nested OSM ruins)."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(ux, uy) or 1.0
    for c, d in seen:
        vx, vy = d[0] - c[0], d[1] - c[1]
        lv = math.hypot(vx, vy) or 1.0
        if abs((ux * vx + uy * vy) / (ln * lv)) < .999:
            continue
        for px, py in (a, b):
            dist = abs((px - c[0]) * vy - (py - c[1]) * vx) / lv
            if dist > tol:
                break
        else:
            return True
    return False


def ruin_shell(m, ring, seed, lod, mats, seen):
    """A roofless wall stump on a mapped `historic=ruins` footprint.

    ``seen`` holds the edges already built: neighbouring `historic=ruins`
    polygons in OSM share party walls, and drawing one twice would double the
    same planes.
    """
    if lod >= 2 or len(ring) < 4:
        return
    ring = orient(list(ring))
    n = len(ring)
    # The yard slab is sunk just under the terrain: the ruin's floor is the
    # streamed ground, and each slab is inset and dropped on its own plane so
    # party walls of neighbouring shells never share a face.
    fx, fy = sum(p[0] for p in ring) / n, sum(p[1] for p in ring) / n
    inset = -(0.03 + .04 * (seed % 4))
    slab = []
    for x, y in ring:
        dx, dy = fx - x, fy - y
        dl = math.hypot(dx, dy) or 1.0
        slab.append((x + dx / dl * inset, y + dy / dl * inset))
    plan_prism(m, slab, -1.10 - .05 * seed, -0.06 - .05 * seed,
               mats["ruin_floor"])
    cx, cy = sum(p[0] for p in ring) / n, sum(p[1] for p in ring) / n
    segs = 1
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        ux, uy, length = edge_frame(a, b)
        nx, ny = uy, -ux
        if collinear_overlap(a, b, seen):
            continue
        seen.append((a, b))
        top = RUIN_TOPS[(seed + i) % len(RUIN_TOPS)] + .06 * (seed % 4)
        # Ends are pulled in a little so neighbouring `historic=ruins`
        # polygons never share an end plane at a common OSM vertex.
        e0, e1 = .03 + .03 * (seed % 3), .03 + .02 * (i % 3)
        e0, e1 = min(e0, length * .2), min(e1, length * .2)
        for k in range(segs):
            t0, t1 = k / segs, (k + 1) / segs
            p = (a[0] + ux * (e0 + (length - e0 - e1) * t0),
                 a[1] + uy * (e0 + (length - e0 - e1) * t0))
            q = (a[0] + ux * (e0 + (length - e0 - e1) * t1),
                 a[1] + uy * (e0 + (length - e0 - e1) * t1))
            h = top + STEPS[(i * 3 + k + seed) % len(STEPS)] * .45
            wall_run(m, p, q, nx, ny, max(0.8, h), mats, seed * 7 + i + k,
                     lod, thick=.50 + .03 * (seed % 4), soot_h=.55,
                     stones=False, caps=False)


def build(mesh, lod):
    mats = {
        "granite": material("Oradour scorched granite", (.168, .142, .114), .96),
        "granite_lt": material("Oradour sunlit granite", (.208, .180, .146), .95),
        "granite_dk": material("Oradour burnt granite", (.112, .094, .076), .97),
        "soot": material("Oradour soot", (.048, .041, .035), .98),
        "soot_lt": material("Oradour soot streak", (.082, .066, .052), .97),
        "void": material("Oradour window voids", (.019, .019, .023), .98,
                         double_sided=True),
        "earth": material("Oradour earth floor", (.092, .078, .060), .98),
        "rubble": material("Oradour rubble", (.122, .108, .092), .97),
        "dress": material("Oradour dressed granite", (.236, .208, .168), .93),
        "ruin_floor": material("Oradour village rubble floor", (.108, .094, .076),
                               .98, double_sided=True),
        "ruin_stone": material("Oradour village stone", (.152, .132, .110), .96),
        "char": material("Oradour charred timber", (.055, .042, .034), .97),
    }
    m = mesh
    ring = orient(RING)
    n = len(ring)

    # Earth floor and fallen vault inside the roofless walls.  The slab is
    # inset slightly so its edge faces stay inside the wall cores.
    cx0 = sum(p[0] for p in ring) / n
    cy0 = sum(p[1] for p in ring) / n
    floor = []
    for x, y in ring:
        dx, dy = cx0 - x, cy0 - y
        ln = math.hypot(dx, dy) or 1.0
        floor.append((x + dx / ln * .07, y + dy / ln * .07))
    m.add([(x, y, -0.5) for x, y in floor] + [(x, y, 0.0) for x, y in floor],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2 * n))], mats["earth"])

    # Wall band: each edge is broken into stepped segments with its own head.
    segs = (3, 2, 1)[lod]
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        ux, uy, length = edge_frame(a, b)
        nx, ny = uy, -ux
        top = TOPS[i] if lod < 2 else 6.5
        for k in range(segs):
            t0, t1 = k / segs, (k + 1) / segs
            p = (a[0] + ux * length * t0, a[1] + uy * length * t0)
            q = (a[0] + ux * length * t1, a[1] + uy * length * t1)
            h = top + STEPS[(i * segs + k) % len(STEPS)]
            wall_run(m, p, q, nx, ny, max(2.0, h), mats, i * 5 + k, lod)

    # Stepped corner buttresses on the outside of the ring corners.
    for i in range(n):
        a = ring[i]
        p0, p1 = ring[i - 1], ring[(i + 1) % n]
        u0 = (a[0] - p0[0], a[1] - p0[1])
        u1 = (p1[0] - a[0], p1[1] - a[1])
        l0 = math.hypot(*u0) or 1.0
        l1 = math.hypot(*u1) or 1.0
        nx, ny = (u0[1] / l0 + u1[1] / l1, -u0[0] / l0 - u1[0] / l1)
        ln = math.hypot(nx, ny) or 1.0
        nx, ny = nx / ln, ny / ln
        if abs(a[0] + 6.8) < 3.2 and abs(a[1] + 8.6) < 3.2:
            continue
        buttress(m, a[0], a[1], nx, ny, max(2.4, TOPS[i] * .92), mats, i, lod)

    # Window voids with dressed voussoirs, plus a sill and a soot plume.
    voids = [
        (2.0, -11.30, 0, -1, 2.80, 6.00, True, 1.20),
        (-6.0, -11.30, 0, -1, 1.60, 4.20, True, 1.50),
        (6.0, 6.40, 0, 1, 1.80, 4.60, True, 1.50),
        (-7.0, 7.42, 0, 1, 1.70, 4.00, True, 1.40),
        (-1.0, 11.30, 0, 1, 2.00, 4.50, True, 1.00),
        (9.13, 2.2, 1, 0, 1.70, 4.60, False, 1.50),
    ]
    for u, v, nx, ny, w, h, pointed, z0 in voids:
        f = face(u, v, 0, nx, ny)
        void(m, f, 0.0, z0, w, h, mats, pointed=pointed, lod=lod)

    # Fallen vault: rib stubs still keyed into the wall heads, and loose rib
    # segments lying on the nave floor.
    if lod < 2:
        for rx, wall_y, sgn in ((2.4, -11.3, 1), (-3.6, -11.3, 1),
                                (5.4, 6.4, -1), (-2.6, 7.42, -1)):
            m.beam((rx - .95, wall_y + sgn * 2.40, .12),
                   (rx - .95, wall_y + sgn * .12, 4.90), .44,
                   mats["granite_dk"], depth=.34)
            m.beam((rx + .35, wall_y + sgn * 2.40, .12),
                   (rx + .35, wall_y + sgn * .12, 4.55), .44,
                   mats["granite_dk"], depth=.34)
            m.beam((rx - .35, wall_y + sgn * 2.45, .05),
                   (rx - .35, wall_y + sgn * .20, 5.05), .24,
                   mats["char"], depth=.20)
        for i in range(6):
            x = -4.0 + (_hash(i, 3) % 100) / 100.0 * 10.0
            y = -8.5 + (_hash(i, 5) % 100) / 100.0 * 13.0
            m.beam((x, y, .44), (x + 1.1 + .3 * (i % 3), y + .35, .60), .42,
                   mats["granite_dk"], depth=.30)

    # The 16th-century fortified bell-tower stump, roofless and charred.
    tx, ty, half = -6.8, -8.6, 2.7
    box_top = 18.0 if lod < 2 else 15.0
    # The tower block is set back so the rubble courses form its surface.
    core = half - .13
    plan_prism(m, [(tx - core, ty - core), (tx + core, ty - core),
                   (tx + core, ty + core), (tx - core, ty + core)],
               BASE, box_top, mats["granite_dk"], bottom=False)
    if lod < 2:
        for nx, ny in ((-1, 0), (0, -1), (1, 0), (0, 1)):
            f = face(tx + nx * half, ty + ny * half, 0, nx, ny)
            z0 = 8.9 if (nx > 0 or ny > 0) else 1.2
            stone_face(m, f, -half, half, z0, box_top - 1.2, mats,
                       40 + nx * 3 + ny, ch=(.50, .66)[lod],
                       plen=(1.35, 1.8)[lod])
        # Dressed angle quoins on the tower corners: alternating long and
        # short stones wrapping both faces, each on its own face frame.
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            fq = face(tx + nx * half, ty + ny * half, 0, nx, ny)
            z = 1.15
            k = 0
            while z < box_top - 2.0:
                u = -half + .34 if k % 2 == 0 else half - .34
                w = .30 if k % 3 else .44
                _tile(m, fq, u - w, u + w, z, z + .46, P_DRESS, mats["dress"])
                z += 1.05
                k += 1
    # Round stair turret on the south-west corner.
    cx2, cy2, r = tx - half + .3, ty - half + .3, 1.35
    sides = (12, 8, 6)[lod]
    turret = [(cx2 + r * math.cos(math.tau * i / sides),
               cy2 + r * math.sin(math.tau * i / sides)) for i in range(sides)]
    plan_prism(m, turret, BASE, box_top - 2.0, mats["granite"], bottom=False)
    if lod == 0:
        for i in range(sides):
            a0 = math.tau * i / sides
            a1 = math.tau * (i + 1) / sides
            zh = box_top - 2.0 + .18 * ((_hash(i, 9) % 100) / 100.0)
            plan_prism(m, [(cx2 + r * .92 * math.cos(a0), cy2 + r * .92 * math.sin(a0)),
                           (cx2 + r * .92 * math.cos(a1), cy2 + r * .92 * math.sin(a1)),
                           (cx2 + r * 1.04 * math.cos(a1), cy2 + r * 1.04 * math.sin(a1)),
                           (cx2 + r * 1.04 * math.cos(a0), cy2 + r * 1.04 * math.sin(a0))],
                       box_top - 2.0, zh, mats["dress"])
    # Jagged crown of the stump, each merlon below the broken coping line.
    if lod == 0:
        for i in range(10):
            a = math.tau * i / 10
            bx, by = tx + 2.86 * math.cos(a), ty + 2.86 * math.sin(a)
            m.block(bx, by, box_top - .45, .92, .92,
                    1.40 + .55 * ((_hash(i, 11) % 3) / 2.0), mats["soot"])
        for i in range(4):
            a = math.tau * (i + .5) / 4
            m.block(tx + 2.2 * math.cos(a), ty + 2.2 * math.sin(a),
                    box_top - .40, 1.10, 1.10, .46, mats["granite_dk"])
    # Charred belfry voids: a twin opening on the south face and one on the west.
    for nx, ny, u in ((0, -1, 0.0), (-1, 0, 0.0)):
        f = face(tx + nx * half, ty + ny * half, 0, nx, ny)
        void(m, f, -1.20, 11.2, 1.55, 5.10, mats, pointed=False, lod=lod,
             sill=False)
        void(m, f, 1.20, 11.2, 1.55, 5.10, mats, pointed=False, lod=lod,
             sill=False)
    # One tall void into the nave on the tower's east side (above the wall).
    if lod < 2:
        void(m, face(tx + half, ty, 0, 1, 0), 0.0, 9.6, 1.8, 4.6, mats,
             pointed=True, lod=lod, sill=False)

    if lod == 0:
        # Fallen vault and roof rubble on the nave floor, deterministic.
        for i in range(26):
            rx = -4.5 + ((i * 37) % 100) / 100.0 * 11.0
            ry = -8.5 + ((i * 61) % 100) / 100.0 * 16.5
            if math.hypot(rx - tx, ry - ty) < 4.0:
                continue
            w = .8 + ((i * 13) % 100) / 100.0 * 1.5
            d = .6 + ((i * 29) % 100) / 100.0 * 1.2
            h = .25 + ((i * 17) % 100) / 100.0 * .9
            m.block(rx, ry, -.06 * (i % 3), w, d, h, mats["rubble"])

    # The burned-out houses of the village street around the church.
    seen = []
    for seed, (_osm_id, _name, ruin) in enumerate(RUINS):
        ruin_shell(m, ruin, seed, lod, mats, seen)


if __name__ == "__main__":
    export("oradour-church", SIZE, build)
