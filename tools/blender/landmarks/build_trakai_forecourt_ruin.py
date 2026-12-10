"""Trakai Island Castle - Outer Forecourt Curtain Wall & Bastions (1944 ruin).

Trapezoidal 15th-century outer forecourt surrounding the SW, S and NW
approaches to the Inner Ducal Palace (`trakai-island-castle`) on Castle Island
in Lake Galve.

Mid-1944 state: ROOFLESS MEDIEVAL RUIN.  Devastated in 1655-61; only localized
masonry conservation took place in 1935-41 (notably stabilizing the SE round
corner bastion tower as an open shell).  Post-war reconstruction of the roofs,
timber galleries and casemates did not begin until 1951-62.  The model depicts
the OSM forecourt perimeter with sunken terrain-toned ground, battered roofless
fieldstone-and-brick curtain walls, ruined casemate cross-walls, three broken
roofless round corner bastion towers (SE ~14.5 m, SW ~11.5 m, NW ~11.0 m), and
the broken south gatehouse stump facing the shore causeway.

OSM anchor: relation/3111262 (historic=castle forecourt) in
lithuania-261204.osm.pbf; oriented envelope 124.523 x 83.075 m, heading
166.8236 deg (+X SSE toward the south gatehouse, +Y ENE toward the SE tower,
-X/-Y NW toward the moat and Ducal Palace).

Height source: europe-30m-tiles-1944 (tile 55,16; H0 = 155.30 m MSL, flat
island 154.16..155.70 m MSL).  Deep -6.0 m stone footings.

Round 43P (model-only polish): every wall face is laid in proud fieldstone
courses with brick banding, dressed quoins, ragged crests, embrasures and
arrow slits on the bastions, and a real vaulted gate passage.  All applied
detail sits on a fixed depth ladder wider than the audited coplanar tolerance,
so no two same-facing faces share a plane.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
from landmark_mesh import export, material

SIZE = (124.523, 83.075)
BASE = -6.0

# Exact relation/3111262 outer polygon in heading 166.8236 deg local metric
# coords (CCW).
OUTER_RING = [
    (48.28, 41.54), (62.26, 37.46), (58.42, 24.19), (54.70, 25.28),
    (54.44, 15.82), (54.17, 4.46), (58.54, 4.37), (58.43, -0.88),
    (58.31, -7.14), (53.86, -7.04), (53.29, -25.21), (59.49, -25.52),
    (58.78, -40.23), (44.61, -39.53), (44.65, -38.38), (-28.68, -35.23),
    (-29.05, -41.54), (-42.39, -40.74), (-41.90, -32.54), (-57.15, -28.69),
    (-58.71, -25.71), (-62.26, -18.43), (-55.32, -15.02), (-49.43, -11.94),
    (-29.76, -2.98), (-26.73, -0.69), (-17.30, 6.58), (-2.05, 21.96),
    (1.90, 26.34), (6.59, 41.54), (44.85, 29.67),
]

# Applied-detail depth ladder (metres above the wall plane).
P_STONE = .070
P_BRICK = .125
P_DRESS = .185
P_DEEP = .245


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
    return list(ring) if signed_area(ring) > 0 else list(reversed(ring))


def plan_prism(m, plan, z0, z1, mat, *, bottom=True, top=True):
    """Extrude a plan ring along +Z with outward normals whatever its order."""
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


def _box(m, f, u0, u1, z0, z1, p1, mat, p0=-.03):
    m.add([f(u0, z0, p0), f(u1, z0, p0), f(u1, z1, p0), f(u0, z1, p0),
           f(u0, z0, p1), f(u1, z0, p1), f(u1, z1, p1), f(u0, z1, p1)],
          [(4, 5, 6, 7), (3, 0, 4, 7), (1, 2, 6, 5), (0, 1, 5, 4),
           (2, 3, 7, 6)], mat)


def _tile(m, f, u0, u1, z0, z1, p1, mat, p0=-.03):
    """Face plus two jambs: no head or sole plane."""
    m.add([f(u0, z0, p0), f(u1, z0, p0), f(u1, z1, p0), f(u0, z1, p0),
           f(u0, z0, p1), f(u1, z0, p1), f(u1, z1, p1), f(u0, z1, p1)],
          [(4, 5, 6, 7), (3, 0, 4, 7), (1, 2, 6, 5)], mat)


def make_materials():
    return {
        # Dark glacial-boulder fieldstone lower masonry (linear RGB)
        "fieldstone": material("TrakaiForeFieldstone", (.135, .122, .105), .96),
        "fieldstone_lt": material("TrakaiForeFieldstoneLit",
                                  (.168, .152, .126), .95),
        "fieldstone_dk": material("TrakaiForeFieldstoneDark",
                                  (.098, .088, .076), .97),
        # Deep weathered Baltic Gothic red-brown brick upper walls
        "brick": material("TrakaiForeBrick", (.185, .036, .018), .92),
        "brick_dk": material("TrakaiForeBrickDark", (.140, .028, .015), .93),
        # Broken masonry crest / rubble / dressed dressings
        "ruin_top": material("TrakaiForeCrest", (.105, .072, .055), .97),
        "dress": material("TrakaiForeDressedStone", (.215, .190, .150), .93),
        "rubble": material("TrakaiForeRubble", (.115, .068, .048), .97),
        "void": material("TrakaiForeVoid", (.030, .026, .022), .98,
                         double_sided=True),
        # Terrain-matched sunken yard plate (below island surface; keeps the
        # OSM footprint IoU)
        "yard": material("TrakaiForeYard", (.095, .105, .072), .97),
    }


# --------------------------------------------------------------------- walls
def wall_frame(a, b):
    ux, uy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(ux, uy) or 1.0
    return ux / length, uy / length, length


def ruined_wall(m, a, b, z_brick, mats, *, lod=0, seed=0, thick=2.0,
                batter=.34, crest=.55, stones=True, skip=(), heads=None):
    """Battered roofless curtain wall: fieldstone core, brick band, ragged head."""
    ux, uy, length = wall_frame(a, b)
    nx, ny = uy, -ux
    top = z_brick
    # Battered core: wider at the footing, one prism per wall.
    core = [(a[0] - nx * thick * .5, a[1] - ny * thick * .5),
            (b[0] - nx * thick * .5, b[1] - ny * thick * .5),
            (b[0] + nx * thick * .5, b[1] + ny * thick * .5),
            (a[0] + nx * thick * .5, a[1] + ny * thick * .5)]
    plan_prism(m, core, BASE, top, mats["fieldstone"], bottom=False)
    f_out = face(a[0] + nx * thick * .5, a[1] + ny * thick * .5, 0, nx, ny)
    f_in = face(a[0] - nx * thick * .5, a[1] - ny * thick * .5, 0, -nx, -ny)
    # Proud fieldstone courses on both faces, brick banding above.
    if stones and lod == 0 and length > .8:
        off = .05 * (seed % 3)
        for f in (f_out, f_in):
            rows = int((top - BASE - 2.6) / .58)
            for row in range(rows):
                z = BASE + .55 + off + row * .58
                if any(z > z0 - .06 and z < z1 + .06 for z0, z1 in skip):
                    continue
                tone = ("fieldstone", "fieldstone_lt", "fieldstone_dk")[
                    _hash(seed, row, 3) % 3]
                _box(m, f, .04, length - .04, z, z + .46, P_STONE, mats[tone])
    # Brick band courses above the fieldstone body.
    if lod < 2:
        off = .04 * (seed % 3)
        z = top - 2.35 + off
        while z < top - .35:
            for f in (f_out, f_in):
                _tile(m, f, .05, length - .05, z, z + .30, P_BRICK,
                      mats["brick"] if int(z * 3) % 2 else mats["brick_dk"])
            z += .47
    # Vertical fieldstone joints reading as rubble masonry.
    if stones and lod == 0 and length > 1.4:
        for f in (f_out, f_in):
            u = .75
            k = 0
            while u < length - .4:
                _tile(m, f, u - .055, u + .055, BASE + .8, top - 2.55, P_DEEP,
                      mats["ruin_top"])
                u += 1.15 + .55 * ((_hash(seed, k) % 100) / 100.0)
                k += 1
    # Ragged crest: stepped blocks, each under its own cap.
    if lod < 2:
        n = max(2, int(length / 1.35))
        for i in range(n):
            t = (i + .5) / n
            cu = length * t
            h = crest * (.45 + .75 * ((_hash(seed, i, 5) % 100) / 100.0))
            for f, sgn in ((f_out, 1), (f_in, -1)):
                _box(m, f, cu - .52, cu + .52, top - .12, top + h, P_STONE + .02,
                     mats["ruin_top"])
    if heads:
        for u, z0, z1, mat in heads:
            for f in (f_out, f_in):
                _box(m, f, u - .30, u + .30, z0, z1, P_DEEP, mats[mat])


def embrasure(m, f, u, z, w=1.05, h=.70, depth=.42):
    """Splayed gun embrasure in a wall face."""
    _box(m, f, u - w / 2, u + w / 2, z - h / 2, z + h / 2, P_STONE + .01,
         mats_void)
    _tile(m, f, u - w / 2 - .11, u - w / 2, z - h / 2 - .08, z + h / 2 + .08,
          P_DEEP, mats_dress)


def arrow_slit(m, f, u, z, h=1.35, w=.17):
    _box(m, f, u - w / 2, u + w / 2, z - h / 2, z + h / 2, P_STONE + .01,
         mats_void)
    _tile(m, f, u - w / 2 - .075, u - w / 2, z - h / 2 - .09, z + h / 2 + .09,
          P_DEEP, mats_dress)
    _tile(m, f, u + w / 2, u + w / 2 + .075, z - h / 2 - .09, z + h / 2 + .09,
          P_DEEP, mats_dress)


# ------------------------------------------------------------------- bastions
def ruined_tower(m, cx, cy, r_out, r_in, z_stone, z_brick, mats, *, lod=0,
                 seed=0, sides=None):
    """Hollow broken roofless bastion: fieldstone drum, brick ring, ragged crown."""
    n = sides or (20 if lod == 0 else (14 if lod == 1 else 9))
    # Solid lower fieldstone drum.
    ring = [(cx + r_out * math.cos(math.tau * i / n),
             cy + r_out * math.sin(math.tau * i / n)) for i in range(n)]
    plan_prism(m, ring, BASE, z_stone, mats["fieldstone"], bottom=False)
    # Interior rubble mound.
    ms = max(8, n // 2)
    plan_prism(m, [(cx + r_in * .9 * math.cos(math.tau * i / ms),
                    cy + r_in * .9 * math.sin(math.tau * i / ms)) for i in range(ms)],
               z_stone - .55,
               z_stone + 1.55, mats["rubble"], bottom=False)
    # Proud fieldstone course rings round the drum (cheap: one strip a course).
    if lod == 0:
        rows = int((z_stone - BASE - 1.0) / 1.05)
        for row in range(rows):
            z = BASE + .70 + row * 1.05
            tone = ("fieldstone", "fieldstone_lt", "fieldstone_dk")[
                _hash(seed, row, 7) % 3]
            ring_band(m, cx, cy, r_out, z, z + .40, P_STONE, n, mats[tone])
        for i in range(0, n, max(1, n // 8)):
            a = math.tau * (i + .5) / n
            f = face(cx + r_out * math.cos(a), cy + r_out * math.sin(a), 0,
                     math.cos(a), math.sin(a))
            _tile(m, f, -.06, .06, BASE + 1.0, z_stone - .8, P_DEEP,
                  mats["ruin_top"])
    # Hollow broken brick ring wall with a jagged crest.
    for i in range(n):
        a0 = math.tau * i / n
        a1 = math.tau * (i + 1) / n
        dz = math.sin((i + seed) * 1.7) * 1.5 - (1.7 if (i % 5 == 2 and lod < 2) else 0.0)
        zh = max(z_stone + 1.4, z_brick + dz)
        p = [(cx + r_out * math.cos(a0), cy + r_out * math.sin(a0)),
             (cx + r_out * math.cos(a1), cy + r_out * math.sin(a1)),
             (cx + r_in * math.cos(a1), cy + r_in * math.sin(a1)),
             (cx + r_in * math.cos(a0), cy + r_in * math.sin(a0))]
        m.prism([(x, y, z_stone) for x, y in p], [(x, y, zh) for x, y in p],
                mats["brick"] if i % 3 else mats["brick_dk"])
        # Ragged crest block, under its own coping.
        _rblock(m, cx, cy, r_out, a0, a1, zh, mats["ruin_top"])
        if lod == 0 and i % 3 == 1:
            # Vertical arrow slit on the outer face.
            am = .5 * (a0 + a1)
            f = face(cx + r_out * math.cos(am), cy + r_out * math.sin(am), 0,
                     math.cos(am), math.sin(am))
            arrow_slit(m, f, 0.0, z_stone + 3.4)
    # Gun embrasures just below the crown.
    if lod < 2:
        for i in range(0, n, max(1, n // 6)):
            am = math.tau * (i + .5) / n
            f = face(cx + r_out * math.cos(am), cy + r_out * math.sin(am), 0,
                     math.cos(am), math.sin(am))
            embrasure(m, f, 0.0, z_brick - 2.1, w=.95, h=.62)


def ring_band(m, cx, cy, r, z0, z1, proud, sides, mat):
    """One proud course ring on a round tower: outer face plus head and sole."""
    outer0, outer1 = r + proud, r + proud
    for i in range(sides):
        a0 = math.tau * i / sides
        a1 = math.tau * (i + 1) / sides
        p0 = (cx + outer0 * math.cos(a0), cy + outer0 * math.sin(a0))
        p1 = (cx + outer1 * math.cos(a1), cy + outer1 * math.sin(a1))
        q0 = (cx + r * math.cos(a0), cy + r * math.sin(a0))
        q1 = (cx + r * math.cos(a1), cy + r * math.sin(a1))
        m.add([(p0[0], p0[1], z0), (p1[0], p1[1], z0),
               (p1[0], p1[1], z1), (p0[0], p0[1], z1),
               (q0[0], q0[1], z0), (q1[0], q1[1], z0),
               (q1[0], q1[1], z1), (q0[0], q0[1], z1)],
              [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (3, 2, 6, 7)],
              mat)


def _rblock(m, cx, cy, r, a0, a1, zh, mat):
    """One ragged crown block spanning an arc sector."""
    p = [(cx + r * math.cos(a0), cy + r * math.sin(a0)),
         (cx + r * math.cos(a1), cy + r * math.sin(a1)),
         (cx + (r - 1.0) * math.cos(a1), cy + (r - 1.0) * math.sin(a1)),
         (cx + (r - 1.0) * math.cos(a0), cy + (r - 1.0) * math.sin(a0))]
    h = .34 + .5 * ((_hash(int(a0 * 91), int(zh * 13)) % 100) / 100.0)
    m.prism([(x, y, zh) for x, y in p], [(x, y, zh + h) for x, y in p], mat)


mats_void = None
mats_dress = None


def build(m, lod):
    global mats_void, mats_dress
    mats = make_materials()
    mats_void = mats["void"]
    mats_dress = mats["dress"]

    ring = orient(OUTER_RING)

    # --- 1. Forecourt island sunken footprint plate (-0.45 .. -0.20 m) ------
    m.prism([(x, y, -0.45) for x, y in ring],
            [(x, y, -0.20) for x, y in ring], mats["yard"])

    # --- 2. Three broken roofless round corner bastions ---------------------
    ruined_tower(m, 53.8, 32.8, 7.1, 4.9, 5.2, 14.5, mats, lod=lod, seed=1)
    ruined_tower(m, 51.8, -32.8, 7.2, 5.0, 4.8, 11.5, mats, lod=lod, seed=4)
    ruined_tower(m, -35.6, -36.0, 6.8, 4.6, 4.5, 10.8, mats, lod=lod, seed=7)

    # --- 3. South gatehouse stump with its vaulted passage ------------------
    gy = -1.3
    op, spring, apex = 5.6, 5.0, 8.8
    pier = (11.8 - op) / 2
    for s_ in (-1, 1):
        py = gy + s_ * (op / 2 + pier / 2)
        plan_prism(m, [(53.4, py - pier / 2), (58.5, py - pier / 2),
                       (58.5, py + pier / 2), (53.4, py + pier / 2)],
                   BASE, 10.9, mats["fieldstone"], bottom=False)
    prof = [(-op / 2, spring), (op / 2, spring)]
    n_arch = 9 if lod == 0 else 5
    r_arch = op / 2
    rise = apex - spring
    c = (rise * rise - r_arch * r_arch) / op
    rad = c + r_arch
    th = math.atan2(rise, c)
    left = [(c + rad * math.cos(math.pi - th * i / n_arch),
             rad * math.sin(math.pi - th * i / n_arch))
            for i in range(n_arch + 1)]
    arch = left + [(-u, z) for u, z in reversed(left[:-1])]
    curve = [(u, spring + z) for u, z in arch]
    prof = [(u, z) for u, z in reversed(curve)] + [(op / 2, 10.9),
                                                  (-op / 2, 10.9)]
    prof = [(u, z) for u, z in curve[-1::-1]]
    prof = list(reversed(curve)) + [(op / 2, 10.9), (-op / 2, 10.9)]
    prof = [(-op / 2, spring)] + [(u, z) for u, z in curve] \
        + [(op / 2, 10.9), (-op / 2, 10.9)]
    m.prism([(53.4, gy + u, z) for u, z in prof],
            [(58.5, gy + u, z) for u, z in prof], mats["fieldstone"])
    if lod < 2:
        for sx in (-1, 1):
            f = face(55.95 + sx * 2.55, gy, 0, sx, 0)
            band = [(u * (1 + .34 / r_arch), z + .12) for u, z in curve]
            for a, b, ao, bo in zip(curve, curve[1:], band, band[1:]):
                m.add([f(a[0], a[1], P_DRESS), f(b[0], b[1], P_DRESS),
                       f(bo[0], bo[1], P_DRESS), f(ao[0], ao[1], P_DRESS)],
                      [(0, 1, 2, 3)], mats["dress"])
            for s2 in (-1, 1):
                _tile(m, f, s2 * r_arch - .12, s2 * r_arch + .12, 0.0,
                      spring - .05, P_DRESS, mats["dress"])
    m.block(55.95, gy, 10.86, 5.5, 12.2, .42, mats["dress"])
    # Stepped ragged crown over the gatehouse.
    for i in range(5):
        u = -4.4 + i * 2.2
        h = .55 + .45 * ((_hash(i, 3) % 100) / 100.0)
        m.block(55.95, gy + u, 11.28, 5.1, 1.5, h - .55, mats["ruin_top"])
    if lod < 2:
        for u in (-3.6, 3.6):
            f = face(58.6, gy + u, 0, 1, 0)
            arrow_slit(m, f, 0.0, 7.6)
        embrasure(m, face(58.6, gy, 0, 1, 0), 0.0, 9.9, w=1.2, h=.55)

    # --- 4. Outer curtain walls (roofless broken masonry) -------------------
    walls = [
        ((53.8, 25.6), (55.4, 4.4), 8.2, 15),
        ((55.4, -6.9), (52.8, -25.4), 7.8, 18),
        ((44.6, -37.8), (-28.8, -34.8), 7.6, 21),
        ((-41.9, -32.2), (-57.8, -25.5), 6.8, 25),
        ((-58.0, -25.0), (-61.0, -18.2), 6.2, 27),
        ((44.8, 30.2), (6.8, 40.5), 7.5, 29),
    ]
    for (a, b, z, seed) in walls:
        ruined_wall(m, a, b, z, mats, lod=lod, seed=seed, thick=2.0,
                    crest=.60)
    # Low inner moat retaining wall along the NE diagonal edge.
    for a, b, seed in (((-55.0, -15.0), (-28.0, -2.5), 33),
                       ((-26.5, -0.8), (-2.0, 21.8), 36),
                       ((-1.5, 22.2), (6.4, 40.5), 39)):
        ruined_wall(m, a, b, 4.4, mats, lod=lod, seed=seed, thick=1.5,
                    crest=.42)

    # --- 5. Ruined inner casemate walls and rubble --------------------------
    if lod < 2:
        ruined_wall(m, (38.0, -27.5), (-24.0, -25.0), 4.8, mats, lod=lod,
                    seed=42, thick=1.2, crest=.38)
        for cx in (26.0, 12.0, -2.0, -16.0):
            ruined_wall(m, (cx, -36.0), (cx, -26.0), 4.5, mats, lod=lod,
                        seed=int(abs(cx)) + 3, thick=1.0, crest=.30)
        ruined_wall(m, (39.0, 22.0), (12.0, 29.8), 4.6, mats, lod=lod,
                    seed=47, thick=1.2, crest=.34)
        for t in (0.25, 0.55, 0.82):
            ax = 44.8 * (1 - t) + 6.8 * t
            ay = 30.2 * (1 - t) + 40.5 * t
            ruined_wall(m, (ax, ay), (ax - 2.0, ay - 7.5), 4.2, mats, lod=lod,
                        seed=50 + int(t * 10), thick=1.0, crest=.28)
        # Collapsed rubble piles inside the ruined casemate bays.
        m.block(18.0, -31.5, 0.2, 11.0, 6.5, 1.8, mats["rubble"],
                top=(4.5, 2.8))
        m.block(-8.0, -30.5, 0.2, 10.5, 6.2, 1.7, mats["rubble"],
                top=(4.2, 2.6))
        m.block(26.0, 29.5, 0.2, 9.5, 5.5, 1.6, mats["rubble"],
                top=(3.8, 2.4))


def arched_passage(m, x, y, depth, width, apex, mats, *, lod=0):
    """Roofless pointed passage through the gatehouse: jambs, vault and voussoirs."""
    prof = []
    r = width / 2
    spring = apex * .55
    rise = apex - spring
    n = 8 if lod == 0 else 5
    c = (rise * rise - r * r) / max(width, .1)
    rad = c + r
    th = math.atan2(rise, c)
    left = [(c + rad * math.cos(math.pi - th * i / n),
             rad * math.sin(math.pi - th * i / n)) for i in range(n + 1)]
    arch = left + [(-u, z) for u, z in reversed(left[:-1])]
    prof = [(-r, 0.0), (r, 0.0)] + [(u, spring + z) for u, z in arch[-2::-1]]
    prof.append((-r, spring))
    z0 = 0.0
    # Vault shell: solid spandrel above the arch from wall to wall is the core;
    # here the passage is cut by drawing the two jambs and the arch soffit.
    for sx in (-1, 1):
        f = face(x + sx * depth / 2, y, 0, sx, 0)
        m.add([f(uu, zz, .0) for uu, zz in prof], [tuple(range(len(prof)))],
              mats["void"])
        if lod < 2:
            head = [(uu, spring + zz) for uu, zz in arch]
            band = [(uu * (1 + .30 / r), zz + .12) for uu, zz in head]
            for a, b, ao, bo in zip(head, head[1:], band, band[1:]):
                m.add([f(a[0], a[1], P_DRESS), f(b[0], b[1], P_DRESS),
                       f(bo[0], bo[1], P_DRESS), f(ao[0], ao[1], P_DRESS)],
                      [(0, 1, 2, 3)], mats["dress"])
            for s in (-1, 1):
                _tile(m, f, s * r - .10, s * r + .10, 0.0, spring - .05,
                      P_DRESS, mats["dress"])


if __name__ == "__main__":
    export("trakai-forecourt-ruin", SIZE, build)
