"""Chapel of St George (Agios Georgios), Mount Lycabettus, Athens — mid-1944 state.

19th-century Greek Orthodox summit chapel crowning the 277 m limestone cone of
Mount Lycabettus (standing intact throughout mid-1944; plain historic exterior
with no post-war radio masts, floodlights, funicular station or flags).

Round 41 (wave 41A) built the irregular polygonal Attic limestone retaining
bastion, the whitewashed barrel-vaulted chapel, twin domes and the detached
kampanario.

Round 43R (wave 43R, model-only architectural polish) keeps the exact SIZE
frame (11.204 x 9.800 m), the 236.104 deg heading, the Grade marker at
(5.60, 4.82), the -12.0 m footing and the 14.13 m bell-tower apex, and rebuilds
the monument as a crisp Cycladic ensemble:
  - limestone terrace retaining walls with coursed weathered bands, a rock
    plinth and a parapet with coping stones;
  - a stepped approach (three granite steps with parapet cheeks and coping)
    up to the chapel podium;
  - a whitewashed chapel whose walls are a real panel skin with deep recessed
    window reveals (dark glass set 0.20 m behind the face) and projecting
    arched voussoir surrounds, a three-arch barrel-vaulted nave with tile ribs,
    a semicircular east apse and an arched west portal;
  - twin drums with blue-slate cornice bands, arched clerestory lights and
    terracotta ribbed dome caps with iron crosses;
  - an open arched bell-cote with capitals, a yoke and a dark bronze bell;
  - every material capped at 0.43 linear RGB (Greek whitewash reads sunlit
    white, never a blown-out glare) and every relief face on a >=0.04 m depth
    ladder so no two same-facing surfaces share a plane.

OSM anchor: way/391814751 in pinned greece-261204.osm.pbf (11.20 x 9.80 m
envelope, bearing 236.10 deg).

Protected project asset (ADR-0015).  Photos consulted (none embedded):
  - File:Lascar St George church at the top of Mount Lycabettus (4519076418).jpg (CC BY 2.0)
  - File:Acropolis View of Mount Lycabettus & Chapel of St. George (27826939504).jpg (CC0)
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (11.204, 9.800)
BASE = -12.0
Z_T = 2.93
PODIUM = 0.44            # chapel podium above the terrace
EAVE = Z_T + 3.95        # chapel eaves above the podium
APEX = 14.13             # bell-tower cross (unchanged)

# Irregular polygonal retaining ring, inscribed in the 11.204 x 9.800 m envelope.
RING = [
    (-5.58, -4.00), (-4.90, -4.84), (2.90, -4.89), (5.58, -4.78),
    (5.60, -2.00), (5.60, 1.80), (5.35, 4.60), (2.00, 4.88),
    (-2.00, 4.88), (-5.30, 4.65), (-5.60, 2.00), (-5.58, -1.50),
]

# Chapel core (inside the panel skin): x -4.99..3.89, y -1.94..4.04.
CH_X0, CH_X1 = -5.35, 4.25
CH_Y0, CH_Y1 = -2.30, 4.40
SKIN = 0.30

# Depth ladder (metres outside the wall plane).  Same-facing parallel faces are
# always separated by at least 0.04 m.
D_BAND = 0.045
D_BAND2 = 0.090
D_SILL = 0.055
D_FRAME = 0.100
D_COPING = 0.050


def make_materials():
    return {
        "white": material("LycWhitewash", (0.420, 0.402, 0.360), 0.88),
        "white_warm": material("LycWhitewashWarm", (0.398, 0.372, 0.322), 0.90),
        "plaster": material("LycPlasterCore", (0.380, 0.362, 0.322), 0.92),
        "stone": material("LycLimestoneWall", (0.300, 0.262, 0.192), 0.94),
        "stone_lt": material("LycLimestoneCourse", (0.360, 0.316, 0.236), 0.92),
        "stone_dk": material("LycLimestoneBed", (0.232, 0.198, 0.144), 0.95),
        "rock": material("LycRock", (0.255, 0.212, 0.154), 0.96),
        "rock_dk": material("LycRockShade", (0.178, 0.146, 0.104), 0.97),
        "ochre": material("LycBellStone", (0.372, 0.296, 0.190), 0.90),
        "ochre_dk": material("LycBellTrim", (0.300, 0.232, 0.142), 0.92),
        "terracotta": material("LycTerracotta", (0.424, 0.232, 0.128), 0.90),
        "terracotta_dk": material("LycTerracottaRib", (0.336, 0.168, 0.094), 0.92),
        "slate_blue": material("LycBlueSlate", (0.146, 0.184, 0.242), 0.84),
        "timber": material("LycOak", (0.148, 0.096, 0.056), 0.90),
        "bronze": material("LycBronzeBell", (0.238, 0.176, 0.078), 0.46, metallic=0.70),
        "glass": material("LycWindowVoid", (0.036, 0.038, 0.046), 0.88),
        "metal": material("LycIron", (0.105, 0.104, 0.108), 0.55, metallic=0.65),
    }


# ------------------------------------------------------------------ shapes --
def ccw(ring):
    a2 = sum(ring[i][0] * ring[(i + 1) % len(ring)][1]
             - ring[(i + 1) % len(ring)][0] * ring[i][1] for i in range(len(ring)))
    return ring if a2 > 0 else list(reversed(ring))


def poly_shell(m, ring, levels, mat, *, cap_top=False, cap_bottom=False):
    """Stacked scaled copies of a plan ring (levels = [(z, scale)])."""
    n = len(ring)
    verts = []
    for z, s in levels:
        verts.extend([(x * s, y * s, z) for x, y in ring])
    faces = []
    for k in range(len(levels) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
    if cap_bottom:
        faces.append(tuple(reversed(range(n))))
    if cap_top:
        top = (len(levels) - 1) * n
        faces.append(tuple(top + i for i in range(n)))
    m.add(verts, faces, mat)


def poly_band(m, ring, z0, z1, s_in, s_out, mat):
    poly_shell(m, ring, [(z0, s_in), (z0 + 0.02, s_out),
                         (z1 - 0.02, s_out), (z1, s_in)], mat)


def face_of(ring, i):
    p0, p1 = ring[i], ring[(i + 1) % len(ring)]
    mx, my = (p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    nx, ny = dy / length, -dx / length
    if nx * mx + ny * my < 0:
        nx, ny = -nx, -ny
    return mx, my, nx, ny, -ny, nx, length


def add_cross(m, cx, cy, z0, h, mat, lod, *, arm=0.62):
    m.block(cx, cy, z0, 0.13, 0.13, h, mat)
    m.block(cx, cy, z0 + h * 0.62, arm, 0.10, 0.095, mat)
    if lod == 0:
        m.block(cx, cy, z0 + h * 0.80, arm * 0.62, 0.085, 0.080, mat)
        m.block(cx, cy, z0 + h * 0.36, 0.30, 0.09, 0.085, mat)


def dome_cap(m, cx, cy, z0, r, h, mat, rib_mat, lod):
    """Smooth terracotta dome (never folds at the apex) with tile ribs."""
    segs = (20, 14, 9)[lod]
    rings = (7, 5, 3)[lod]
    levels = []
    for k in range(rings + 1):
        t = (math.pi * 0.5) * (k / rings)
        levels.append((z0 + h * math.sin(t), max(0.055, r * math.cos(t))))
    verts = []
    for zz, rr in levels:
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(levels) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    top = (len(levels) - 1) * segs
    faces.append(tuple(range(top, top + segs)))
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, faces, mat, smooth=True)
    if lod < 2:
        ribs = (8, 5, 0)[lod]
        for k in range(ribs):
            a = math.tau * (k + 0.5) / ribs
            path = [(cx + rr * math.cos(a) * 1.012, cy + rr * math.sin(a) * 1.012, zz)
                    for zz, rr in levels[:-1]]
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.085 if lod == 0 else 0.11, rib_mat, depth=0.055, sides=4)


def arch_ring(m, cx, cy, cz, w, h, nx, ny, tx, ty, d0, d1, t, mat, lod):
    """A single continuous projecting stone frame around an arched opening.

    Built as one closed ring solid (front/back rings plus inner and outer
    reveals), so neighbouring arch segments share edges instead of overlapping
    box faces.
    """
    r = w * 0.5
    spring = h - min(r, h * 0.56)
    segs = (10, 6, 4)[lod]
    pts = [(-r, 0.0)]
    for i in range(segs + 1):
        a = math.pi * (1.0 - i / segs)
        pts.append((r * math.cos(a), spring + r * math.sin(a)))
    pts.append((r, 0.0))
    n = len(pts)
    normals = []
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        e0 = (p1[0] - p0[0], p1[1] - p0[1])
        e1 = (p2[0] - p1[0], p2[1] - p1[1])
        l0, l1 = math.hypot(*e0) or 1.0, math.hypot(*e1) or 1.0
        n0, n1 = (e0[1] / l0, -e0[0] / l0), (e1[1] / l1, -e1[0] / l1)
        sx, sy = n0[0] + n1[0], n0[1] + n1[1]
        sl = math.hypot(sx, sy) or 1.0
        normals.append((sx / sl, sy / sl))
    outer = [(p[0] + t * q[0], p[1] + t * q[1]) for p, q in zip(pts, normals)]

    def W(u, v, d):
        return (cx + tx * u + nx * d, cy + ty * u + ny * d, cz + v)

    verts = []
    for d in (d0, d1):
        for p in pts:
            verts.append(W(p[0], p[1], d))
        for p in outer:
            verts.append(W(p[0], p[1], d))
    # index helpers: base + ring(0 inner/1 outer) * n + i, depth 0 = d0
    def idx(depth, ring, i):
        return depth * 2 * n + ring * n + i

    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces.append((idx(1, 0, i), idx(1, 1, i), idx(1, 1, j), idx(1, 0, j)))
        faces.append((idx(0, 0, j), idx(0, 1, j), idx(0, 1, i), idx(0, 0, i)))
        faces.append((idx(0, 0, i), idx(1, 0, i), idx(1, 0, j), idx(0, 0, j)))
        faces.append((idx(0, 1, j), idx(1, 1, j), idx(1, 1, i), idx(0, 1, i)))
    m.add(verts, faces, mat)


def box_ring(m, x0, x1, y0, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5),
           (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def wall_skin(m, axis, sign, a0, a1, z0, z1, openings, core_face, mat_skin,
              mat_void, lod):
    """A 0.30 m panel skin with rectangular window holes along one wall.

    axis 'x': wall runs along x, the face is at y = core_face, outward = sign*Y.
    axis 'y': wall runs along y, the face is at x = core_face, outward = sign*X.
    openings: (a0, a1, sill, head) in the wall's running coordinate.
    """
    t = SKIN
    if axis == "x":
        def slab(a, b, za, zb, depth0, depth1, mat):
            box_ring(m, a, b, core_face, core_face + sign * depth1,
                     za, zb, mat) if sign > 0 else \
                box_ring(m, a, b, core_face - depth1, core_face, za, zb, mat)
    else:
        def slab(a, b, za, zb, depth0, depth1, mat):
            box_ring(m, core_face, core_face + sign * depth1, a, b,
                     za, zb, mat) if sign > 0 else \
                box_ring(m, core_face - depth1, core_face, a, b, za, zb, mat)

    if not openings:
        slab(a0, a1, z0, z1, 0, t, mat_skin)
        return
    ops = sorted(openings)
    sill_lo = min(o[2] for o in ops)
    head_hi = max(o[3] for o in ops)
    if sill_lo - z0 > 0.05:
        slab(a0, a1, z0, sill_lo, 0, t, mat_skin)
    if z1 - head_hi > 0.05:
        slab(a0, a1, head_hi, z1, 0, t, mat_skin)
    cursor = a0
    for oa, ob, sill, head in ops:
        if oa - cursor > 0.05:
            slab(cursor, oa, sill, head, 0, t, mat_skin)
        cursor = ob
    if a1 - cursor > 0.05:
        slab(cursor, a1, sill_lo, head_hi, 0, t, mat_skin)
    # glass plates set 0.20 m deep in the reveal
    for oa, ob, sill, head in ops:
        d0, d1 = 0.06, 0.12
        cx, cz = (oa + ob) / 2, sill
        w, h = ob - oa, head - sill
        if axis == "x":
            box_ring(m, oa, ob, core_face + sign * d0,
                     core_face + sign * d1, sill, head, mat_void) if sign > 0 else \
                box_ring(m, oa, ob, core_face - d1, core_face - d0,
                         sill, head, mat_void)
        else:
            box_ring(m, core_face + sign * d0, core_face + sign * d1,
                     oa, ob, sill, head, mat_void) if sign > 0 else \
                box_ring(m, core_face - d1, core_face - d0, oa, ob,
                         sill, head, mat_void)


def build(m, lod):
    mats = make_materials()
    white = mats["white"]
    white_warm = mats["white_warm"]
    plaster = mats["plaster"]
    stone = mats["stone"]
    stone_lt = mats["stone_lt"]
    stone_dk = mats["stone_dk"]
    rock = mats["rock"]
    rock_dk = mats["rock_dk"]
    ochre = mats["ochre"]
    ochre_dk = mats["ochre_dk"]
    terracotta = mats["terracotta"]
    terracotta_dk = mats["terracotta_dk"]
    slate_blue = mats["slate_blue"]
    timber = mats["timber"]
    bronze = mats["bronze"]
    glass = mats["glass"]
    metal = mats["metal"]

    ring = ccw(RING)

    # --- 1. Limestone summit bastion: rock plinth + coursed retaining wall ---
    rock_levels = [(BASE, 1.000), (BASE + 1.6, 0.998), (-6.2, 0.994)]
    if lod < 2:
        rock_levels.append((2.16, 0.994))
    poly_shell(m, ring, rock_levels, rock_dk if lod >= 2 else rock)
    if lod < 2:
        # Coursed retaining wall: weathered limestone bands every 1.10 m.
        z = -6.2
        course = 0
        while z < 2.16:
            z1 = min(z + 1.10, 2.16)
            poly_band(m, ring, z, z1, 0.994, 0.994 + 0.009,
                      stone_lt if course % 3 else stone)
            z = z1
            course += 1
    else:
        poly_shell(m, ring, [(-6.2, 0.994), (2.16, 0.986)], stone)

    # Dressed terrace slab, flagstone forecourt and parapet coping.
    poly_shell(m, ring, [(2.16, 0.974), (Z_T, 0.974)], stone, cap_top=True)
    if lod < 2:
        for i in range(12):
            mx, my, nx, ny, tx, ty, length = face_of(ring, i)
            step = 0.58 if lod == 0 else 1.20
            n = max(1, int(length / step))
            for k in range(n):
                t = (k + 0.5) / n - 0.5
                cx = (mx + tx * t * length) * 0.932
                cy = (my + ty * t * length) * 0.932
                if (-5.55 < cx < 4.55 and -2.55 < cy < 4.72) or (
                        2.20 < cx < 5.45 and -4.95 < cy < -1.75) or (
                        -1.80 < cx < 2.10 and -4.95 < cy < -3.10):
                    continue
                m.block(cx, cy, Z_T - 0.035, 0.50, 0.50, 0.075,
                        stone if (i + k) % 3 else stone_lt)
    # Parapet: a low wall with a proud coping course (0.05 m relief).
    poly_shell(m, ring, [(Z_T, 0.966), (Z_T + 0.40, 0.966)], stone_lt)
    poly_band(m, ring, Z_T + 0.40, Z_T + 0.56, 0.958, 0.976, stone)
    if lod < 2:
        for i in range(12):
            mx, my, nx, ny, tx, ty, length = face_of(ring, i)
            for t in (-0.30, 0.16):
                cx = (mx + tx * t * length) * 0.962
                cy = (my + ty * t * length) * 0.962
                m.block(cx, cy, Z_T + 0.40, 0.30, 0.30, 0.44, stone_lt)
                m.block(cx, cy, Z_T + 0.84, 0.36, 0.36, 0.075, stone)

    # --- 2. Stepped approach to the chapel podium -------------------------
    pod_x0, pod_x1 = CH_X0 - 0.06, CH_X1 + 0.06
    pod_y0, pod_y1 = CH_Y0 - 0.06, CH_Y1 + 0.06
    box_ring(m, pod_x0, pod_x1, pod_y0, pod_y1, Z_T - 0.06, Z_T + PODIUM, stone)
    # Three granite steps on the south side, with parapet cheeks and copings.
    steps = 3 if lod < 2 else 2
    for k in range(steps):
        z = Z_T + PODIUM * (k + 1) / (steps + 1)
        y = pod_y0 - 0.30 * (steps - k)
        box_ring(m, pod_x0 + 1.16, pod_x1 - 1.76, y - 0.30, y + 0.34,
                 Z_T - 0.10 - 0.04 * k, z + 0.14,
                 stone_lt if k % 2 else stone)
    for sx in (pod_x0 + 1.16, pod_x1 - 1.76):
        box_ring(m, sx - 0.16, sx + 0.16, pod_y0 - 0.30 * steps - 0.36,
                 pod_y0 + 0.10, Z_T - 0.08, Z_T + PODIUM + 0.62, stone)
        box_ring(m, sx - 0.18, sx + 0.18, pod_y0 - 0.30 * steps - 0.40,
                 pod_y0 + 0.10, Z_T + PODIUM + 0.62, Z_T + PODIUM + 0.72, stone_lt)
    box_ring(m, pod_x0 + 1.22, pod_x1 - 1.82, pod_y0 - 0.30, pod_y0 + 0.04,
             Z_T + PODIUM - 0.06, Z_T + PODIUM, stone_lt)

    # --- 3. Whitewashed chapel: core, panel skin, recessed windows --------
    z0 = Z_T + PODIUM
    z1 = z0 + (EAVE - Z_T)
    # wall core (inset by the panel skin)
    box_ring(m, CH_X0 + SKIN, CH_X1 - SKIN, CH_Y0 + SKIN, CH_Y1 - SKIN,
             z0 - 0.16, z1 - 0.10, plaster)
    # plinth course, sunk 0.06 m into the podium so nothing shares the podium
    # top plane, with a projecting ochre necking above it.
    box_ring(m, CH_X0 - 0.045, CH_X1 + 0.045, CH_Y0 - 0.045, CH_Y1 + 0.045,
             z0 - 0.06, z0 + 0.40, stone)
    box_ring(m, CH_X0 - 0.075, CH_X1 + 0.075, CH_Y0 - 0.075, CH_Y1 + 0.075,
             z0 + 0.40, z0 + 0.50, ochre_dk)
    # eaves stringcourse: two stepped courses, the upper one 0.06 m prouder
    box_ring(m, CH_X0 - 0.045, CH_X1 + 0.045, CH_Y0 - 0.045, CH_Y1 + 0.045,
             z1 - 0.54, z1 - 0.36, ochre)
    box_ring(m, CH_X0 - 0.085, CH_X1 + 0.085, CH_Y0 - 0.085, CH_Y1 + 0.085,
             z1 - 0.36, z1 - 0.18, ochre_dk)
    box_ring(m, CH_X0 - 0.055, CH_X1 + 0.055, CH_Y0 - 0.055, CH_Y1 + 0.055,
             z1 - 0.18, z1, ochre)

    # window openings (sill, head) on the long (y) walls; panels with real holes
    sills = z0 + 1.55
    head = z0 + 3.05
    south_ops = [(-2.35, -1.45, sills, head), (0.10, 1.00, sills, head),
                 (2.20, 3.10, sills, head), (-4.90, -3.60, z0 + 0.08, z0 + 2.35)]
    north_ops = [(-3.20, -2.30, sills, head), (0.20, 1.10, sills, head)]
    wall_skin(m, "x", -1, CH_X0 + SKIN, CH_X1 - SKIN, z0 - 0.10, z1 - 0.02, south_ops,
              CH_Y0 + SKIN, white, glass, lod)
    wall_skin(m, "x", +1, CH_X0 + SKIN, CH_X1 - SKIN, z0 - 0.10, z1 - 0.02, north_ops,
              CH_Y1 - SKIN, white_warm, glass, lod)
    # east wall: the entrance portal opening
    door_w, door_h = 1.30, 2.30
    door_ops = [(0.20, 0.20 + door_w, z0 + 0.08, z0 + door_h)]
    wall_skin(m, "y", +1, CH_Y0, CH_Y1, z0 - 0.10, z1 - 0.02, door_ops, CH_X1 - SKIN, white,
              glass, lod)
    wall_skin(m, "y", -1, CH_Y0, CH_Y1, z0 - 0.10, z1 - 0.02, [], CH_X0 + SKIN, white, glass, lod)
    # continuous arched stone frames around the south and north windows
    if lod < 2:
        for oa, ob, sill, hd in south_ops:
            arch_ring(m, (oa + ob) / 2, CH_Y0, sill + 0.06, ob - oa, hd - sill - 0.06,
                      0.0, -1.0, 1.0, 0.0, 0.0, 0.12, 0.16, ochre, lod)
            if hd - sill > 2.0:
                continue
            box_ring(m, oa - 0.16, ob + 0.16, CH_Y0 - 0.10, CH_Y0 + 0.02,
                     sill - 0.12, sill, stone_lt)
        for oa, ob, sill, hd in north_ops:
            arch_ring(m, (oa + ob) / 2, CH_Y1, sill + 0.06, ob - oa, hd - sill - 0.06,
                      0.0, 1.0, 1.0, 0.0, 0.0, 0.12, 0.16, ochre, lod)
            box_ring(m, oa - 0.16, ob + 0.16, CH_Y1 - 0.02, CH_Y1 + 0.10,
                     sill - 0.12, sill, stone_lt)

    # East entrance: a real opening in the panel skin with a timber door set
    # back in the reveal, an arched stone frame and a stone threshold.
    ex = CH_X1
    for k in range(2):
        box_ring(m, ex - 0.10, ex - 0.04,
                 0.20 + 0.04 + k * (door_w / 2), 0.20 + (door_w / 2) - 0.04
                 + k * (door_w / 2), z0 + 0.11, z0 + door_h - 0.06, timber)
        if lod == 0:
            for zz in (z0 + 0.45, z0 + 1.75):
                box_ring(m, ex - 0.14, ex - 0.10,
                         0.26 + k * (door_w / 2), 0.26 + k * (door_w / 2) + 0.42,
                         zz, zz + 0.07, metal)
    arch_ring(m, ex, 0.20 + door_w / 2, z0 + 0.10, door_w, door_h - 0.10,
              1.0, 0.0, 0.0, 1.0, 0.0, 0.14, 0.20, ochre, lod)
    box_ring(m, ex - 0.18, ex + 0.06, 0.20 - 0.18, 0.20 + door_w + 0.18,
             z0 - 0.04, z0 + 0.08, stone_lt)
    # A small blind window with a projecting stone frame above the portal.
    if lod < 2:
        box_ring(m, ex + 0.02, ex + 0.07, 0.62, 1.32, z0 + 2.70, z0 + 3.20,
                 glass)
        arch_ring(m, ex + 0.07, 0.97, z0 + 2.70, 0.70, 0.50,
                  1.0, 0.0, 0.0, 1.0, 0.0, 0.09, 0.12, ochre, lod)

    # South-west entrance porch: two stone piers, a tiled pent roof and an oak
    # double door set 0.20 m back in the wall reveal.
    ppx = -4.25
    for px_ in (ppx - 0.85, ppx + 0.85):
        box_ring(m, px_ - 0.20, px_ + 0.20, CH_Y0 - 1.05, CH_Y0 - 0.62,
                 z0 - 0.06, z0 + 2.52, stone)
        box_ring(m, px_ - 0.26, px_ + 0.26, CH_Y0 - 1.10, CH_Y0 - 0.58,
                 z0 + 2.52, z0 + 2.72, stone_lt)
        box_ring(m, px_ - 0.24, px_ + 0.24, CH_Y0 - 1.04, CH_Y0 - 0.64,
                 z0 + 0.02, z0 + 0.28, stone_lt)
    box_ring(m, ppx - 1.22, ppx + 1.22, CH_Y0 - 1.40, CH_Y0 - 0.42,
             z0 + 2.72, z0 + 2.94, stone_lt)
    if lod < 2:
        box_ring(m, ppx - 1.34, ppx + 1.34, CH_Y0 - 1.52, CH_Y0 - 0.38,
                 z0 + 2.94, z0 + 3.12, ochre_dk)
        box_ring(m, ppx - 1.02, ppx + 1.02, CH_Y0 - 1.24, CH_Y0 - 0.66,
                 z0 + 3.12, z0 + 3.34, terracotta)
        box_ring(m, ppx - 2 * 0.0 - 1.34, ppx + 1.34, CH_Y0 - 1.50,
                 CH_Y0 - 0.40, z0 + 3.34, z0 + 3.40, terracotta_dk)
        # oak double leaves set back in the wall reveal
        for k in range(2):
            box_ring(m, ppx - 0.62 + k * 0.63, ppx - 0.01 + k * 0.63,
                     CH_Y0 + 0.16, CH_Y0 + 0.22, z0 + 0.11, z0 + 2.28, timber)
        for zz in (z0 + 0.5, z0 + 1.75):
            box_ring(m, ppx - 0.56, ppx + 0.56, CH_Y0 + 0.12, CH_Y0 + 0.16,
                     zz, zz + 0.06, metal)
    if lod < 2:
        # corner quoins on the chapel walls (0.06 m proud on both faces)
        for cxx, sxx in ((CH_X0, -1), (CH_X1, 1)):
            for cyy, syy in ((CH_Y0, -1), (CH_Y1, 1)):
                qx0, qx1 = ((cxx - 0.06, cxx + 0.36) if sxx < 0
                            else (cxx - 0.36, cxx + 0.06))
                qy0, qy1 = ((cyy - 0.06, cyy + 0.36) if syy < 0
                            else (cyy - 0.36, cyy + 0.06))
                for k in range(4 if lod == 0 else 2):
                    z = z0 + 0.66 + k * 0.58
                    box_ring(m, qx0, qx1, qy0, qy1, z, z + 0.40,
                             ochre if k % 2 else ochre_dk)

    # --- 4. Three-arch barrel-vaulted nave with tile ribs -----------------
    vy0, vy1 = CH_Y0, CH_Y1
    vcy = (vy0 + vy1) / 2
    vr = (vy1 - vy0) / 2
    rise = 1.32
    segs_v = (14, 9, 5)[lod]
    arc = [(vcy + vr * math.cos(math.pi * k / segs_v),
            z1 + rise * math.sin(math.pi * k / segs_v))
           for k in range(segs_v + 1)]
    m.prism([(CH_X0 + 0.03, y, z) for y, z in arc],
            [(CH_X1 - 0.03, y, z) for y, z in arc], terracotta)
    if lod < 2:
        # transverse arch bands (0.045 proud of the vault shell)
        for k, x in enumerate((
                CH_X0 + 0.55, CH_X0 + 3.2, -0.4, 1.9, CH_X1 - 0.75)):
            m.prism([(x, y, z + 0.055) for y, z in arc],
                    [(x + 0.11, y, z + 0.055) for y, z in arc], terracotta_dk)
        # tile ribs running along the vault
        for k in range(1, segs_v):
            y, z = vcy + vr * math.cos(math.pi * k / segs_v), \
                z1 + rise * math.sin(math.pi * k / segs_v)
            m.block((CH_X0 + CH_X1) / 2, y, z + 0.055, CH_X1 - CH_X0 - 0.12, 0.10, 0.075,
                    terracotta_dk)

    # --- 5. Semicircular east apse with a tiled semi-dome -----------------
    ax, ay = CH_X0 + 0.86, vcy
    section(m, ax, ay, [(z0, 1.34), (z1 - 0.30, 1.34)], white,
            (18, 12, 7)[lod])
    section(m, ax, ay, [(z1 - 0.30, 1.34), (z1 + 0.05, 1.44)], ochre_dk,
            (18, 12, 7)[lod])
    section(m, ax, ay, [(z1 + 0.05, 1.40), (z1 + 0.72, 0.98), (z1 + rise * 0.92, 0.30)],
            terracotta, (18, 12, 7)[lod])
    # corbel bracket under the apse overhang
    box_ring(m, ax - 1.40, ax - 0.30, ay - 0.50, ay + 0.50, Z_T - 0.09,
             z0 + 0.10, stone)
    if lod < 2:
        for k in range(7):
            a = math.tau * (k + 0.5) / 7
            m.beam((ax + 1.42 * math.cos(a), ay + 1.42 * math.sin(a), z1 + 0.04),
                   (ax + 1.00 * math.cos(a), ay + 1.00 * math.sin(a), z1 + 0.74),
                   0.09, terracotta_dk, depth=0.07)
        # apse window: a dark lancet standing 0.05 m proud of the curved shell
        # with a projecting voussoir surround (no coplanar shared plane).
        box_ring(m, ax - 1.42, ax - 1.36, ay - 0.34, ay + 0.34, z0 + 1.35,
                 z0 + 2.90, glass)
        arch_ring(m, ax - 1.34, ay, z0 + 1.35, 0.68, 1.55, -1.0, 0.0, 0.0, 1.0,
                  0.08, 0.18, 0.15, ochre, lod)

    # --- 6. Twin drums, blue-slate cornice bands and terracotta caps -------
    def drum_dome(cx, cy, zd, r, drum_h, dome_h, nlights):
        n = (18, 12, 8)[lod]
        m.prism(circle(cx, cy, r * 1.04, zd, n),
                circle(cx, cy, r * 1.04, zd + 0.16, n), ochre_dk)
        # whitewashed drum
        m.prism(circle(cx, cy, r, zd + 0.16, n),
                circle(cx, cy, r, zd + drum_h - 0.34, n), white)
        # arched clerestory lights around the drum
        if lod < 2:
            ap = r * math.cos(math.pi / (18, 12, 8)[lod])
            for i in range(nlights):
                a = math.tau * (i + 0.5) / nlights
                nx, ny = math.cos(a), math.sin(a)
                tx, ty = -ny, nx
                wx = cx + nx * ap
                wy = cy + ny * ap
                m.add([(wx - tx * 0.17, wy - ty * 0.17, zd + 0.75),
                       (wx + tx * 0.17, wy + ty * 0.17, zd + 0.75),
                       (wx + tx * 0.17, wy + ty * 0.17, zd + drum_h - 1.05),
                       (wx - tx * 0.17, wy - ty * 0.17, zd + drum_h - 1.05)],
                      [(0, 1, 2, 3)], glass)
        # blue-slate cornice band, 0.045 m proud
        m.prism(circle(cx, cy, r + 0.045, zd + drum_h - 0.34, (18, 12, 8)[lod]),
                circle(cx, cy, r + 0.045, zd + drum_h - 0.06, (18, 12, 8)[lod]),
                slate_blue)
        m.prism(circle(cx, cy, r + 0.06, zd + drum_h - 0.06, (18, 12, 8)[lod]),
                circle(cx, cy, r + 0.10, zd + drum_h + 0.06, (18, 12, 8)[lod]),
                ochre_dk)
        dome_cap(m, cx, cy, zd + drum_h + 0.06, r * 1.02, dome_h, terracotta,
                 terracotta_dk, lod)
        return zd + drum_h + 0.06 + dome_h

    def circle(cx, cy, r, z, n):
        return [(cx + r * math.cos(math.tau * i / n),
                 cy + r * math.sin(math.tau * i / n), z) for i in range(n)]

    zd0 = z1 + rise - 0.18
    top0 = drum_dome(-0.80, vcy, zd0, 1.24, 1.55, 1.02, 8)
    add_cross(m, -0.80, vcy, top0 - 0.05, 1.15, metal, lod, arm=0.74)
    top1 = drum_dome(1.95, vcy, zd0 + 0.05, 0.86, 1.75, 0.74, 6)
    add_cross(m, 1.95, vcy, top1 - 0.05, 0.95, metal, lod, arm=0.60)

    # --- 7. Detached banded kampanario with an open arched bell-cote -------
    bx, by = 3.80, -3.28
    # podium: base course, then a 0.05 m proud capping course
    box_ring(m, bx - 1.50, bx + 1.50, by - 1.50, by + 1.50, Z_T - 0.10,
             Z_T + 0.31, stone)
    box_ring(m, bx - 1.56, bx + 1.56, by - 1.56, by + 1.56, Z_T + 0.31,
             Z_T + 0.37, stone_lt)
    zb = Z_T + 0.31
    m.block(bx, by, zb, 2.92, 2.92, 0.24, ochre_dk)
    courses = 9 if lod == 0 else 6
    y0 = zb + 0.24
    for k in range(courses):
        z = y0 + k * 3.76 / courses
        m.block(bx, by, z, 2.72 if k % 2 else 2.64,
                2.72 if k % 2 else 2.64, 3.76 / courses,
                ochre_dk if k % 2 else ochre)
    m.block(bx, by, y0 + 3.76, 2.86, 2.86, 0.20, ochre_dk)
    if lod < 2:
        # dressed quoins, 0.08 m proud of the widest shaft course
        for sx in (-1, 1):
            for sy in (-1, 1):
                for k in range(6 if lod == 0 else 3):
                    m.block(bx + sx * 1.29, by + sy * 1.29,
                            y0 + 0.58 + k * 0.60, 0.26, 0.26, 0.44,
                            ochre if k % 2 else ochre_dk)
        # string courses, 0.05 m proud of the shaft
        for z in (y0 + 1.30, y0 + 2.66):
            box_ring(m, bx - 1.46, bx + 1.46, by - 1.46, by + 1.46,
                     z, z + 0.14, ochre_dk)
    # open belfry stage: base, four piers, arched frames on every face
    pz0 = y0 + 3.96
    m.block(bx, by, pz0, 2.96, 2.96, 0.26, ochre_dk)
    pz1 = pz0 + 1.99
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.block(bx + sx * 1.08, by + sy * 1.08, pz0 + 0.26, 0.56, 0.56,
                    pz1 - pz0 - 0.26, ochre if lod < 2 else ochre_dk)
            if lod < 2:
                m.block(bx + sx * 1.08, by + sy * 1.08, pz1 - 0.40, 0.62, 0.62,
                        0.24, ochre_dk)
                m.block(bx + sx * 1.08, by + sy * 1.08, pz0 + 0.26, 0.64, 0.64,
                        0.18, stone_lt)
    if lod < 2:
        for side in range(4):
            ang = side * math.pi / 2.0
            nx, ny = math.cos(ang), math.sin(ang)
            tx, ty = -ny, nx
            arch_ring(m, bx + nx * 0.0, by + ny * 0.0, pz0 + 0.26, 1.52,
                      pz1 - pz0 - 0.52, nx, ny, tx, ty, 1.36, 1.48, 0.56,
                      ochre_dk, lod)
        # yoke beam and suspended dark bronze bell
        m.block(bx, by, pz1 - 0.98, 2.12, 0.22, 0.22, timber)
        m.block(bx, by, pz1 - 0.82, 0.16, 0.16, 0.12, metal)
        section(m, bx, by, [(pz1 - 1.62, 0.26), (pz1 - 1.50, 0.46),
                            (pz1 - 1.14, 0.54), (pz1 - 0.84, 0.44),
                            (pz1 - 0.76, 0.28), (pz1 - 0.72, 0.10)], bronze, 12)
        m.block(bx, by, pz1 - 1.66, 0.10, 0.10, 0.16, metal)
    # cornice, dome neck, whitewashed dome cap and iron cross to 14.13 m
    m.block(bx, by, pz1, 2.86, 2.86, 0.30, ochre_dk)
    m.block(bx, by, pz1 + 0.30, 2.64, 2.64, 0.18, ochre)
    dome_base = pz1 + 0.48
    dome_cap(m, bx, by, dome_base, 1.16, 1.26, white, ochre_dk, lod)
    add_cross(m, bx, by, dome_base + 1.26 - 0.04,
              APEX - (dome_base + 1.26 - 0.04), metal, lod, arm=0.80)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8 + math.pi / 8
            m.block(bx + 1.12 * math.cos(a), by + 1.12 * math.sin(a),
                    dome_base, 0.11, 0.11, 0.78, glass)


if __name__ == "__main__":
    # Grade at highest GLO-90 peak vertex (5.60, 4.82 m -> 252.91 m MSL).
    export("lycabettus-st-george", SIZE, build, grade=(5.60, 4.82))
